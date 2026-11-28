"""PointScroll: scroll your Mac by pointing a finger gun at it. Runs fully on your Mac (camera + MediaPipe), no cloud.

  Finger gun (index out, thumb up, other fingers curled): point up/down to scroll, left/right to scroll sideways.
  Hold your hand open and still for 4 s to turn scrolling on or off.
  Setup + live view: http://127.0.0.1:8795   (also: pinch-and-hold and thumb-slide modes)

Copyright (C) 2026 T'lon Industries. Based on ideas from barehands by Jared Rhodenizer
(https://github.com/jaredrhod/barehands). Licensed under AGPL-3.0; see LICENSE.
"""
import argparse, atexit, json, math, re, shutil, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core.base_options import BaseOptions
import Quartz


VERSION = "1.2.0"

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

def notify(msg):
    subprocess.Popen(["osascript", "-e", f'display notification "{msg}" with title "PointScroll"'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

class Euro:
    """One Euro filter for a set of points (smooths jitter, stays quick on real movement)."""
    def __init__(s, mn=1.2, beta=8.0): s.mn, s.beta, s.t, s.x, s.d = mn, beta, None, None, None
    @staticmethod
    def a(cut, dt): r = 2 * math.pi * cut * dt; return r / (r + 1)
    def __call__(s, pts, t):
        if s.t is None or t - s.t > 0.25:
            s.t, s.x, s.d = t, pts.copy(), np.zeros_like(pts); return pts
        dt = max(t - s.t, 1e-3); s.t = t
        s.d += s.a(1.0, dt) * ((pts - s.x) / dt - s.d)
        r = 2 * math.pi * (s.mn + s.beta * np.abs(s.d)) * dt
        s.x += (r / (r + 1)) * (pts - s.x)
        return s.x.copy()

def list_cameras():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""], capture_output=True, text=True).stderr
    vids = out.split("video devices:")[1].split("audio devices:")[0] if "video devices:" in out else ""
    return [m.group(2).strip() for m in re.finditer(r"\[(\d+)\] (.+)", vids) if not m.group(2).startswith("Capture screen")]

def pick_camera(want):
    cams = list_cameras(); log("cameras:", cams)
    if want:
        for c in cams:
            if want.lower() in c.lower(): return c
        log(f"camera {want!r} not found, using the first one")
    for pref in ("iPhone Camera", "FaceTime"):
        for c in cams:
            if c.startswith(pref): return c
    return cams[0] if cams else want

HERE = Path(__file__).resolve().parent
CAL = HERE / "scroll-cal.json"
REC = HERE / "recordings"; REC.mkdir(exist_ok=True)
PAGE = HERE / "studio.html"
DEFAULTS = dict(curl=1.35, contact=0.45, gain=1.0, invert=False, deadzone=0.3, momentum=0.35, track=None, ratchet=0.8, mode="gun", pinch_on=0.35, pinch_off=0.5, jdead=0.15, gcurl=0.75, gext=0.6, nx=0.0, ny=-0.6, gdead=0.35, hscroll=True, gdirs=None, toggle_s=4.0, open_min=1.7)
BONES = [(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),(15,16),(13,17),(17,18),(18,19),(19,20),(0,17)]

def scroll(px):
    if px: Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 1, int(px)))

def scroll2(dy, dx):
    if dy or dx: Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 2, int(dy), int(dx)))

def gun_pose(P, aspect):
    """Finger gun in 3D (x and depth scaled to match y), so pointing at the camera doesn't squash the numbers.
    curl3 = how far the middle/ring/little fingertips are from their knuckles (low = curled),
    ext = index fingertip to knuckle (high = straight), gx/gy = sideways/vertical part of the index direction (unit vector)."""
    Q = P[:, :3] * [aspect, 1.0, aspect]
    palm = float(np.linalg.norm(Q[9] - Q[0])) + 1e-6
    curl3 = float(np.mean([np.linalg.norm(Q[t] - Q[m]) for t, m in ((12, 9), (16, 13), (20, 17))]) / palm)
    v = Q[8] - Q[5]; L = float(np.linalg.norm(v)) + 1e-6
    return curl3, L / palm, float(v[0] / L), float(v[1] / L)

def gun_feats(P, aspect):
    """13 hand-shape measurements (palm lengths, 3D) used to tell a finger gun from any other hand shape."""
    Q = P[:, :3] * [aspect, 1.0, aspect]; palm = float(np.linalg.norm(Q[9] - Q[0])) + 1e-6
    d = lambda a, b: float(np.linalg.norm(Q[a] - Q[b]) / palm)
    def straight(a, b, c):
        u, v = Q[b] - Q[a], Q[c] - Q[b]; return float(u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9))
    return [d(8, 5), d(12, 9), d(16, 13), d(20, 17), d(4, 5), d(8, 12), d(8, 5) - d(12, 9), straight(5, 6, 8), straight(9, 10, 12),
            straight(13, 14, 16), d(4, 9), d(12, 0), d(16, 0)]

def train_gun(Xp, Xn, steps=600, l2=0.02):
    """Small logistic model: finger gun (your direction clips) vs everything else (your normal-hand clips)."""
    X = np.vstack([Xp, Xn]); y = np.r_[np.ones(len(Xp)), np.zeros(len(Xn))]
    mu, sd = X.mean(0), X.std(0) + 1e-6; Z = (X - mu) / sd; w = np.zeros(Z.shape[1]); b = 0.0
    sw = np.where(y == 1, 0.5 / len(Xp), 0.5 / len(Xn))          # both kinds count equally
    for _ in range(steps):
        g = (1 / (1 + np.exp(-(Z @ w + b))) - y) * sw
        w -= 2.0 * (Z.T @ g + l2 * w / len(w)); b -= 2.0 * float(g.sum())
    return dict(mu=mu.tolist(), sd=sd.tolist(), w=w.tolist(), b=float(b))

def gun_prob(m, feats):
    z = (np.asarray(feats, dtype=float) - m["mu"]) / m["sd"]
    return 1 / (1 + np.exp(-(z @ np.asarray(m["w"]) + m["b"])))

def open_palm(P, aspect, open_min=1.7):
    """The on/off sign: a hand held UP to the camera, flat-on, all five fingers straight and spread.
    A hand resting on the desk, on the mouse or on your face does not count. Returns (is it the sign, wrist position)."""
    Q = P[:, :2] * [aspect, 1.0]; palm = float(np.linalg.norm(Q[9] - Q[0])) + 1e-6
    Q3 = P[:, :3] * [aspect, 1.0, aspect]
    def straight(a, b, c):
        u, v = Q3[b] - Q3[a], Q3[c] - Q3[b]; return float(u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9))
    tips = float(np.mean([np.linalg.norm(Q[t] - Q[0]) for t in (8, 12, 16, 20)]) / palm)
    ok = (tips > open_min                                                             # fingers fully out
          and float(np.linalg.norm(Q[4] - Q[5]) / palm) > 0.55                        # thumb out to the side
          and all(straight(m, m + 1, m + 3) > 0.9 for m in (5, 9, 13, 17))            # every finger straight
          and all((Q[m][1] - Q[m + 3][1]) / palm > 0.45 for m in (5, 9, 13, 17))      # fingertips above the knuckles: hand held upright
          and (Q[0][1] - Q[12][1]) / palm > 1.5                                       # middle fingertip well above the wrist
          and float(np.linalg.norm(Q[5] - Q[17]) / palm) > 0.5                        # flat-on to the camera, not edge-on
          and float(np.linalg.norm(Q[8] - Q[20]) / palm) > 0.9)                       # fingers spread
    return ok, Q[0] / palm

def v2(P, i): return P[i, :2]

def pose(P):
    palm = np.linalg.norm(v2(P, 9) - v2(P, 0)) + 1e-6
    curl = float(np.mean([np.linalg.norm(v2(P, t) - v2(P, 0)) for t in (12, 16, 20)]) / palm)
    a, b = v2(P, 5), v2(P, 7); ax = b - a; L2 = float(ax @ ax) + 1e-9
    s = float((v2(P, 4) - a) @ ax) / L2
    proj = a + max(0.0, min(1.2, s)) * ax
    gap = float(np.linalg.norm(v2(P, 4) - proj) / palm)
    return curl, s, gap

class Scalar:
    def __init__(s, mn=2.0, beta=0.8): s.mn, s.beta, s.t, s.x, s.d = mn, beta, None, None, 0.0
    def reset(s): s.t = None
    def __call__(s, x, t):
        if s.t is None: s.t, s.x, s.d = t, x, 0.0; return x
        dt = max(t - s.t, 1e-3); s.t = t
        a = lambda c: (2 * math.pi * c * dt) / (2 * math.pi * c * dt + 1)
        s.d += a(1.0) * ((x - s.x) / dt - s.d)
        s.x += a(s.mn + s.beta * abs(s.d)) * (x - s.x)
        return s.x

def pinch_pose(P):
    """Pinch openness (thumb tip to index tip, in palm lengths), pinch point height, palm length."""
    palm = float(np.linalg.norm(v2(P, 9) - v2(P, 0))) + 1e-6
    return float(np.linalg.norm(v2(P, 4) - v2(P, 8)) / palm), float((P[4, 1] + P[8, 1]) / 2), palm

def load_cal():
    c = dict(DEFAULTS)
    try: c.update(json.load(open(CAL)))
    except Exception: pass
    return c

def save_cal(c): json.dump(c, open(CAL, "w"), indent=2)

def overlay(img, hands, engaged):
    """Camera image with both hands drawn: tracked hand in colour, other hand grey. Mirrored like a selfie."""
    h, w = img.shape[:2]; out = cv2.flip(img, 1)
    for hd in hands:
        pts = [(int((1 - x) * w), int(y * h)) for x, y, _ in hd["lms"]]
        col = (245, 245, 245) if hd["tracked"] else (140, 140, 140)
        for a, b in BONES: cv2.line(out, pts[a], pts[b], col, 3 if hd["tracked"] else 1, cv2.LINE_AA)
        if hd["tracked"]:
            g = (90, 190, 80) if engaged else (60, 160, 235)
            cv2.line(out, pts[5], pts[6], g, 7, cv2.LINE_AA); cv2.line(out, pts[6], pts[7], g, 7, cv2.LINE_AA)
            cv2.circle(out, pts[4], 9, g, -1, cv2.LINE_AA)
        tag = ("TRACKING " if hd["tracked"] else "not tracked ") + hd["label"].upper()
        x0, y0 = pts[0]
        cv2.putText(out, tag, (max(5, x0 - 70), min(h - 10, y0 + 30)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(out, tag, (max(5, x0 - 70), min(h - 10, y0 + 30)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col if not hd["tracked"] else (90, 220, 120), 2, cv2.LINE_AA)
    return out


class Cam2:
    """iPhone camera through ffmpeg at up to 1920x1440@60. 'passthrough' timing stops ffmpeg flooding repeats of one
    frame (that was the freeze at 1080p); NV12 output keeps the pipe small."""
    def __init__(self, name, modes):
        self.frame = None; self.ok = False; self.proc = None
        for w, h, fps in modes:
            proc = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "avfoundation", "-pixel_format", "nv12",
                                     "-framerate", str(fps), "-video_size", f"{w}x{h}", "-i", f"{name}:none", "-fps_mode", "passthrough",
                                     "-pix_fmt", "nv12", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            n = w * h * 3 // 2; buf = proc.stdout.read(n)
            if len(buf) == n:
                self.proc, self.w, self.h, self.n = proc, w, h, n; self.frame = buf; self.ok = True
                log(f"camera {name!r} {w}x{h}@{fps} (passthrough)")
                threading.Thread(target=self._run, daemon=True).start(); return
            proc.kill(); log(f"camera mode {w}x{h}@{fps} refused")
    def _run(self):
        while True:
            buf = self.proc.stdout.read(self.n)
            if len(buf) < self.n: self.ok = False; return
            self.frame = buf
    def isOpened(self): return self.ok
    def read(self):
        b = self.frame; self.frame = None
        if b is None: time.sleep(0.003); return self.ok, None
        return True, cv2.cvtColor(np.frombuffer(b, np.uint8).reshape(self.h * 3 // 2, self.w), cv2.COLOR_YUV2BGR_NV12)

LOCK = threading.Lock()
LIVE = {}
REC_STATE = {"label": None, "until": 0, "frames": [], "dir": None}
JPEG = {"b": b"", "n": 0}

def fit_pinch(names):
    pin, other = [], []
    for n in names:
        d = json.load(open(REC / n)); fr = [f["pinch"] for f in d["frames"] if f.get("pinch") is not None]
        (pin if d.get("label") == "pinch" else other).extend(fr)
    if len(pin) < 20: return {"error": "Record the pinch step first (your tracked hand must be in view)."}
    q = lambda xs, p: float(np.percentile(xs, p)); c = load_cal()
    on = q(pin, 85) * 1.25
    if other: on = min(on, q(other, 10) * 0.8)
    c["pinch_on"] = round(max(0.12, on), 3); c["pinch_off"] = round(c["pinch_on"] * 1.4, 3)
    c["slide_hit"] = round(sum(1 for x in pin if x < c["pinch_off"]) / len(pin), 3)
    c["false_rate"] = round(sum(1 for x in other if x < c["pinch_on"]) / len(other), 3) if other else None
    if c.get("mode") != "pinch": c["gain"] = 1.0
    c["fitted"] = time.strftime("%Y-%m-%d %H:%M"); c["from"] = names; c["mode"] = "pinch"
    save_cal(c); return c

def fit_gun(names):
    """Clips: neutral (straight ahead), up, down, left, right (each its own 5 s step), open (normal hand)."""
    DIRS = ("up", "down", "left", "right")
    neu, other, dirs = [], [], {k: [] for k in DIRS}
    for n in names:
        d = json.load(open(REC / n)); fr = []
        for f in d["frames"]:
            th = next((h for h in f.get("hands", []) if h.get("tracked")), None)
            if th is None: continue
            P_ = np.array(th["lms"], dtype=float); asp_ = d.get("aspect", 4 / 3)
            gc_, ge_, gx_, gy_ = gun_pose(P_, asp_)
            fr.append(dict(t=f["t"], gcurl=gc_, gext=ge_, gx=gx_, gy=gy_, x=gun_feats(P_, asp_), clip=n))
        if fr and d.get("label") in DIRS: fr = [f for f in fr if f["t"] - fr[0]["t"] > 0.8]     # skip the first moment (moving into position)
        lab = d.get("label")
        if lab == "neutral": neu += fr
        elif lab in DIRS: dirs[lab] += fr
        else: other += fr
    if len(neu) < 15: return {"error": "Record the straight-ahead step first (your tracked hand must be in view)."}
    q = lambda xs, p: float(np.percentile(xs, p)); c = load_cal()
    gun = neu + [f for k in DIRS for f in dirs[k]]
    gc = [f["gcurl"] for f in gun]; ge = [f["gext"] for f in gun]
    c["gcurl"] = round(q(gc, 95) * 1.10, 3)
    oc = [f["gcurl"] for f in other]
    if oc: c["gcurl"] = round(min(c["gcurl"], max(q(gc, 95) * 1.02, q(oc, 10) * 0.95)), 3)
    c["gext"] = round(q(ge, 5) * 0.85, 3)
    c["nx"] = round(float(np.median([f["gx"] for f in neu])), 3); c["ny"] = round(float(np.median([f["gy"] for f in neu])), 3)
    jit = max(q([abs(f["gx"] - c["nx"]) for f in neu], 90), q([abs(f["gy"] - c["ny"]) for f in neu], 90))
    # your own direction for each way you point (vector from straight-ahead), and how far you point
    gd, notes = {}, {}
    for k in DIRS:
        fr = dirs[k]
        if len(fr) < 10: continue
        v = [float(np.median([f["gx"] for f in fr])) - c["nx"], float(np.median([f["gy"] for f in fr])) - c["ny"]]
        L = float(np.hypot(*v))
        if L < 0.15: notes[k] = "too close to straight ahead: point further"; continue
        gd[k] = [round(v[0], 3), round(v[1], 3)]
    c["gdirs"] = gd
    # still zone as a share of your typical point: above the straight-ahead wobble, well below a real point
    shortest = min((float(np.hypot(*v)) for v in gd.values()), default=1.0)
    c["gdead"] = round(min(0.5, max(0.2, (jit * 1.8) / max(0.1, shortest))), 3)
    is_gun = lambda f: f["gcurl"] < c["gcurl"] and f["gext"] > c["gext"]
    c["slide_hit"] = round(sum(1 for f in gun if is_gun(f)) / len(gun), 3)
    c["false_rate"] = round(sum(1 for f in other if is_gun(f)) / len(other), 3) if other else None
    c["gmodel"] = None; c["scored_on"] = "the same clips"
    if len(other) >= 30:
        # learn from the first 70% of every clip, score on the last 30% it has not seen, then keep a model trained on everything
        def split(frames):
            a, b = [], []
            for name in sorted({f["clip"] for f in frames}):
                fs = [f["x"] for f in frames if f["clip"] == name]; k = int(len(fs) * 0.7); a += fs[:k]; b += fs[k:]
            return np.array(a), np.array(b)
        (pa, pb), (na, nb) = split(gun), split(other)
        if len(pb) and len(nb):
            m = train_gun(pa, na)
            c["slide_hit"] = round(float(np.mean(gun_prob(m, pb) > 0.5)), 3)
            c["false_rate"] = round(float(np.mean(gun_prob(m, nb) > 0.5)), 3)
            c["scored_on"] = "a held-back part of your clips"
        c["gmodel"] = train_gun(np.array([f["x"] for f in gun]), np.array([f["x"] for f in other]))
    # check: does each direction clip come out as that direction?
    acc = {}
    for k, fr in dirs.items():
        if k in gd and fr:
            ok = sum(1 for f in fr if gun_dir(f["gx"] - c["nx"], f["gy"] - c["ny"], gd)[0] == k); acc[k] = round(ok / len(fr), 2)
    c["dir_ok"] = acc; c["dir_notes"] = notes
    c["fitted"] = time.strftime("%Y-%m-%d %H:%M"); c["from"] = names; c["mode"] = "gun"
    save_cal(c); return c

def gun_dir(dx, dy, gd):
    """Which of your recorded directions you are pointing in, and how far (1.0 = your recorded point)."""
    best, frac = None, 0.0
    for k, v in gd.items():
        L2 = v[0] * v[0] + v[1] * v[1]
        f = (dx * v[0] + dy * v[1]) / L2
        if f > frac: best, frac = k, f
    return best, frac

def fit(names):
    if any("-neutral" in n for n in names): return fit_gun(names)
    if any("-pinch" in n for n in names): return fit_pinch(names)
    slide, other = [], []
    for n in names:
        d = json.load(open(REC / n))
        fr = [f for f in d["frames"] if f.get("curl") is not None]
        (slide if d.get("label") == "slide" else other).extend(fr)
    if len(slide) < 20: return {"error": "Record the slide step first (your tracked hand must be in view)."}
    q = lambda xs, p: float(np.percentile(xs, p))
    sc = [f["curl"] for f in slide]; sg = [f["gap"] for f in slide]; ss = [f["s"] for f in slide]
    c = load_cal()
    c["curl"] = round(q(sc, 95) * 1.10, 3)
    c["contact"] = round(q(sg, 95) * 1.15, 3)
    oc = [f["curl"] for f in other]
    if oc: c["curl"] = round(min(c["curl"], max(q(sc, 95) * 1.02, q(oc, 10) * 0.95)), 3)
    rng = q(ss, 95) - q(ss, 5)
    if rng > 0.05: c["gain"] = round(min(3.0, max(0.5, 0.6 / rng)), 2)
    # how often the non-scroll clips would have scrolled with these limits (lower = fewer accidents)
    fa = [f for f in other if f["curl"] < c["curl"] and f["gap"] < c["contact"]]
    c["false_rate"] = round(len(fa) / len(other), 3) if other else None
    c["slide_hit"] = round(sum(1 for f in slide if f["curl"] < c["curl"] and f["gap"] < c["contact"]) / len(slide), 3)
    c["fitted"] = time.strftime("%Y-%m-%d %H:%M"); c["from"] = names
    save_cal(c); return c

LABELS = {"neutral", "up", "down", "left", "right", "open", "pinch", "slide", "rest"}
NEEDS = {"gun": ("neutral", "up", "down", "left", "right", "open", "rest"), "pinch": ("pinch", "open"), "slide": ("slide", "rest", "open")}
NUM = {"gain": (0.2, 4), "deadzone": (0, 1), "momentum": (0.05, 1), "ratchet": (0, 2), "jdead": (0, 0.6), "gdead": (0.1, 0.8), "toggle_s": (2, 10)}
PORT = 8795

def latest_clips(mode):
    """Newest recording of each kind this gesture needs (so setup survives a page reload)."""
    out = []
    for lab in NEEDS.get(mode, ()):
        fs = sorted(REC.glob(f"*-{lab}.json"))
        if fs: out.append(fs[-1].name)
    return out

def safe_names(names):
    return [n for n in (Path(str(x)).name for x in names or []) if n.endswith(".json") and (REC / n).is_file()]

def setup_done(c):
    return bool(c.get("gdirs") and "up" in c["gdirs"] and "down" in c["gdirs"]) if c.get("mode") == "gun" else True

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _local(self):
        """Only this Mac's own browser may talk to PointScroll: blocks other websites (cross-site requests, DNS rebinding)."""
        host = (self.headers.get("Host") or "").lower()
        if host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"): return False
        origin = self.headers.get("Origin")
        return origin is None or origin.lower() in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if not self._local(): return self._send(403, {"error": "forbidden"})
        p = self.path.split("?")[0]
        if p in ("/", "/index.html"): return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if p.startswith("/poses/"):
            f = HERE / "poses" / Path(p).name
            return self._send(200, f.read_bytes(), "image/png") if f.suffix == ".png" and f.is_file() else self._send(404, {"error": "not found"})
        if p == "/studio.js": return self._send(200, (HERE / "studio.js").read_bytes(), "text/javascript; charset=utf-8")
        if p == "/state":
            with LOCK: return self._send(200, LIVE)
        if p == "/frame.jpg":
            return self._send(200, JPEG["b"], "image/jpeg")
        if p == "/recordings":
            out = []
            for f in sorted(REC.glob("*.json"), reverse=True)[:60]:
                try: d = json.load(open(f)); out.append({"name": f.name, "label": d.get("label"), "frames": len(d["frames"]), "at": d.get("at"), "hand_seen": d.get("hand_seen")})
                except Exception: pass
            return self._send(200, out)
        if p.startswith("/recordings/"):
            f = REC / Path(p).name
            return self._send(200, f.read_bytes()) if f.suffix == ".json" and f.is_file() else self._send(404, {"error": "not found"})
        if p.startswith("/rec-img/"):
            f = (REC / p[len("/rec-img/"):].lstrip("/")).resolve()
            if not f.is_relative_to(REC.resolve()) or f.suffix != ".jpg" or not f.is_file(): return self._send(404, {"error": "not found"})
            return self._send(200, f.read_bytes(), "image/jpeg")
        if p == "/cal": return self._send(200, load_cal())
        self._send(404, {"error": "not found"})
    def do_POST(self):
        if not self._local() or "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(403, {"error": "forbidden"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
            assert isinstance(body, dict)
        except Exception:
            return self._send(400, {"error": "bad request"})
        p = self.path.split("?")[0]
        if p == "/record":
            lab = body.get("label")
            if lab not in LABELS: return self._send(400, {"error": "unknown step"})
            try: secs = min(15.0, max(1.0, float(body.get("seconds", 5))))
            except Exception: secs = 5.0
            d = time.strftime("%Y%m%d-%H%M%S") + "-" + lab; (REC / d).mkdir(exist_ok=True)
            with LOCK: REC_STATE.update(label=lab, until=time.time() + secs, frames=[], dir=d)
            return self._send(200, {"ok": True, "name": d + ".json"})
        if p == "/fit":
            mode = body.get("mode") if body.get("mode") in NEEDS else load_cal().get("mode", "gun")
            names = safe_names(body.get("names")) or latest_clips(mode)
            try: return self._send(200, fit(names) if names else {"error": "No recordings yet: record the steps first."})
            except Exception as e: log("fit failed", repr(e)); return self._send(200, {"error": "Could not read those recordings. Record the steps again."})
        if p == "/cal":
            c = load_cal()
            for k, v in body.items():
                if k in NUM and isinstance(v, (int, float)): c[k] = float(min(NUM[k][1], max(NUM[k][0], v)))
                elif k in ("invert", "hscroll") and isinstance(v, bool): c[k] = v
                elif k == "mode" and v in NEEDS: c[k] = v
                elif k == "track" and v in ("Left", "Right"): c[k] = v
            save_cal(c); return self._send(200, c)
        if p == "/pick":                       # setup: "use this hand" (its label, and where it is in the picture right now)
            lab = str(body.get("label", "")).rstrip("2")
            try: x, y = float(body["x"]), float(body["y"]); assert 0 <= x <= 1 and 0 <= y <= 1 and lab in ("Left", "Right")
            except Exception: return self._send(400, {"error": "bad hand"})
            c = load_cal(); c["track"] = lab; save_cal(c); CONTROL["pick"] = (x, y)
            return self._send(200, {"ok": True, "track": lab})
        if p == "/enabled":
            v = body.get("on")
            if not isinstance(v, bool): return self._send(400, {"error": "send {\"on\": true or false}"})
            CONTROL["enabled"] = v; return self._send(200, {"ok": True, "enabled": v})
        if p == "/reset":
            try: CAL.unlink()
            except FileNotFoundError: pass
            return self._send(200, load_cal())
        if p == "/recordings/clear":
            n = 0
            for f in list(REC.iterdir()):
                if f.is_dir(): shutil.rmtree(f, ignore_errors=True); n += 1
                elif f.suffix == ".json": f.unlink(missing_ok=True)
            return self._send(200, {"ok": True, "removed": n})
        self._send(404, {"error": "not found"})

CONTROL = {"enabled": None, "pick": None}       # set by POST /enabled; picked up by the main loop

def feedback(on):
    """Sound + notification, so you know it switched even when the Studio page is closed."""
    snd = "/System/Library/Sounds/" + ("Glass" if on else "Pop") + ".aiff"
    if Path(snd).exists(): subprocess.Popen(["afplay", snd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    notify("Scrolling ON" if on else "Scrolling OFF. Hold your hand open 4 s to turn it back on")

def can_post_events():
    """True when macOS lets this app send scroll events (Privacy & Security > Accessibility)."""
    try: return bool(Quartz.CGPreflightPostEventAccess())
    except Exception: return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hand", default="right", choices=["right", "left"], help="used until setup picks a hand")
    ap.add_argument("--camera", default="", help="camera name (part of it is enough); default: iPhone, then FaceTime"); ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--version", action="version", version="PointScroll " + VERSION)
    ap.add_argument("--debug", action="store_true")
    A = ap.parse_args()
    global PORT; PORT = A.port
    if not shutil.which("ffmpeg"): sys.exit("PointScroll needs ffmpeg. Run ./install.sh (or: brew install ffmpeg).")
    if not (HERE / "hand_landmarker.task").is_file(): sys.exit("The hand model is missing. Run ./install.sh to download it.")
    try: srv = ThreadingHTTPServer(("127.0.0.1", A.port), H)
    except OSError: sys.exit(f"PointScroll is already running (port {A.port} is in use). Stop it with ./handsfree.sh off, or open http://127.0.0.1:{A.port}")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # best first; the 30 fps modes are what built-in and most USB cameras offer
    MODES = ((1920, 1440, 60), (1920, 1080, 60), (1280, 720, 60), (1920, 1080, 30), (1280, 720, 30), (640, 480, 30))
    A.camera = pick_camera(A.camera)
    if not A.camera: sys.exit("No camera found. Connect one (or enable iPhone Continuity Camera) and try again.")
    cap = Cam2(A.camera, MODES)
    if not cap.isOpened():
        sys.exit(f"Cannot open the camera {A.camera!r}. Allow Terminal under System Settings > Privacy & Security > Camera, then run this again.")
    atexit.register(lambda: cap.proc and cap.proc.kill())
    try: Quartz.CGRequestPostEventAccess()          # shows the macOS permission prompt the first time
    except Exception: pass
    access = can_post_events(); t_access = 0
    if access is False: log("Scrolling is blocked: allow Terminal under System Settings > Privacy & Security > Accessibility.")
    mk = lambda n: vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(HERE / "hand_landmarker.task")),
        running_mode=vision.RunningMode.VIDEO, num_hands=n,
        min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.5, min_tracking_confidence=0.6))
    lmkB = mk(2); lmkA = mk(1)          # B = whole picture (which hand is which), A = zoom box on the scrolling hand
    roi_c = None; roi_s = 0.0; roi_miss = 0; over = []; zoom_rect = None
    cal = load_cal(); cal_m = CAL.stat().st_mtime if CAL.exists() else 0; t_cal = 0
    eus = {}; sfil = Scalar()
    on_n = off_n = 0; engaged = False; sf_prev = None; vel = 0.0; pxs = 0.0; acc = 0.0
    lock_dir = 0; lock_t = 0.0; lock_peak = 0.0          # ratchet: the direction you are scrolling in
    yfil = Scalar(3.0, 0.5); anchor = None; joy = None   # pinch joystick
    gxf = Scalar(2.5, 0.6); gyf = Scalar(2.5, 0.6); gdev = None; hpx = 0.0; hacc = 0.0   # finger gun
    enabled = True; open_since = None; open_anchor = None; need_release = False         # open hand 4 s = on/off
    t_frame = time.time(); dark_n = 0; gap_logged = 0
    sig_prev = None; t_change = time.time(); restarts = 0; next_reconnect = 0
    frames, t_fps, t0, t_prev, fps, last_dbg = 0, time.time(), time.time(), time.time(), 0, 0
    notify("PointScroll is running. Scrolling ON"); log(f"ready. setup page: http://127.0.0.1:{A.port}")
    while True:
        ok, frame = cap.read()
        if frame is None:
            if not ok: log("camera stopped"); break
            continue
        now = time.time(); dt = min(0.1, max(1e-3, now - t_prev)); t_prev = now
        if now - t_frame > 0.5 and now - gap_logged > 2: log(f"camera paused {now - t_frame:.1f} s (no frames from the iPhone)"); gap_logged = now
        t_frame = now
        # frozen-picture watchdog: the iPhone link sometimes stalls and repeats one frame; reconnect it
        sig = hash(frame[::37, ::37].tobytes())
        if sig != sig_prev: sig_prev = sig; t_change = now
        elif (now - t_change > 1.5 or dark_n > 90) and now >= next_reconnect:
            next_reconnect = now + min(30, 2 ** min(restarts, 5))      # back off if it keeps happening (e.g. lens covered)
            restarts += 1; log(f"camera picture frozen {now - t_change:.1f} s: reconnecting (#{restarts})")
            try: cap.proc.kill()
            except Exception: pass
            time.sleep(0.5); cap = Cam2(A.camera, MODES); t_change = time.time(); dark_n = 0
            atexit.register(lambda c=cap: c.proc and c.proc.kill())
            if not cap.isOpened(): log('camera reconnect failed; retrying'); time.sleep(2); continue
        if frame[::40, ::40].mean() < 8:
            dark_n += 1
            if dark_n == 15: log("camera sending black frames")
        elif dark_n >= 15: log(f"camera picture back after {dark_n} black frames"); dark_n = 0
        else: dark_n = 0
        if now - t_cal > 1:
            t_cal = now; m = CAL.stat().st_mtime if CAL.exists() else 0
            if m != cal_m: cal, cal_m = load_cal(), m; log("settings reloaded")
        if now - t_access > 2: t_access = now; access = can_post_events()
        track = cal.get("track") or ("Right" if A.hand == "right" else "Left")
        sign = -1 if cal["invert"] else 1
        if CONTROL["pick"] is not None:          # the hand chosen in setup: follow it from where it is now
            roi_c = np.array(CONTROL["pick"], dtype=float); roi_s = roi_s or 480.0; roi_miss = 0
            track = cal["track"] = load_cal().get("track") or track; CONTROL["pick"] = None
        Hh, Ww = frame.shape[:2]
        small = cv2.resize(frame, (640, int(640 * Hh / Ww)), interpolation=cv2.INTER_AREA)
        ts = int((now - t0) * 1000)
        if frames % 2 == 0 or roi_c is None:          # overview: every other frame, or while searching
            rb = lmkB.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB)), ts)
            over = []
            for i, lms in enumerate(rb.hand_landmarks):
                lab = rb.handedness[i][0].category_name if rb.handedness and rb.handedness[i] else f"hand{i}"
                if any(h["label"] == lab for h in over): lab += "2"
                over.append({"label": lab, "P": np.array([[p.x, p.y, p.z] for p in lms], dtype=float)})
        # the scrolling hand: label from setup, and when the model gives both hands the same label, the one nearest the zoom box
        near = lambda h: float(np.hypot(*(h["P"][[0, 5, 9], :2].mean(0) - roi_c))) if roi_c is not None else 9.0
        cands = [h for h in over if h["label"].rstrip("2") == track]
        if len(cands) > 1 and roi_c is not None: cands.sort(key=near)
        Tov = cands[0] if cands else None
        if roi_c is not None and over:                 # the model often swaps Left/Right when the palm turns: trust position
            closest = min(over, key=near)
            if near(closest) < 0.12 and (Tov is None or near(Tov) > 0.2): Tov = closest
        for h in over: h["is_track"] = h is Tov
        if Tov is not None:
            c = Tov["P"][[0, 5, 9, 13, 17], :2].mean(0)
            size = float(np.ptp(Tov["P"][:, :2] * [Ww, Hh], axis=0).max())
            want = float(np.clip(size * 2.4, 320, min(Hh, 960)))
            roi_s = want if roi_c is None else 0.85 * roi_s + 0.15 * want
            if roi_c is None or np.hypot(*(c - roi_c)) > 0.15: roi_c = c.copy()
        Pt = None; zoom_rect = None
        if roi_c is not None:
            S = int(min(roi_s, Hh, Ww)); cxp, cyp = int(roi_c[0] * Ww), int(roi_c[1] * Hh)
            x0 = min(max(0, cxp - S // 2), Ww - S); y0 = min(max(0, cyp - S // 2), Hh - S)
            crop = np.ascontiguousarray(cv2.cvtColor(frame[y0:y0 + S, x0:x0 + S], cv2.COLOR_BGR2RGB))
            ra = lmkA.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=crop), ts)
            zoom_rect = (x0 / Ww, y0 / Hh, (x0 + S) / Ww, (y0 + S) / Hh)
            if ra.hand_landmarks:
                q = np.array([[p.x, p.y, p.z] for p in ra.hand_landmarks[0]], dtype=float)
                q[:, 0] = (x0 + q[:, 0] * S) / Ww; q[:, 1] = (y0 + q[:, 1] * S) / Hh
                cq = q[[0, 5, 9, 13, 17], :2].mean(0)
                if Tov is None or np.hypot(*(cq - Tov["P"][[0, 5, 9, 13, 17], :2].mean(0))) < 0.08:   # same hand as the overview says
                    Pt = q; roi_miss = 0; roi_c = 0.7 * roi_c + 0.3 * cq
            if Pt is None:
                roi_miss += 1
                if roi_miss > 20: roi_c = None; roi_miss = 0
        hands = []
        for h in over:
            if h.get("is_track"): continue
            P = eus.setdefault(h["label"], Euro(mn=1.0, beta=4.0))(h["P"], now)
            hands.append({"label": h["label"], "lms": np.round(P, 4).tolist(), "P": P, "tracked": False})
        src = Pt if Pt is not None else (Tov["P"] if Tov is not None else None)
        if src is not None:
            P = eus.setdefault("__tracked", Euro(mn=1.0, beta=4.0))(src, now)
            hands.append({"label": track, "lms": np.round(P, 4).tolist(), "P": P, "tracked": True, "zoom": Pt is not None})
        T = next((h for h in hands if h["tracked"]), None)
        curl = s = gap = sf = pr = py = None; hit = False; palm = 1.0; gcu = gex = gx = gy = None; otips = othumb = owrist = None; gpr = None
        if T is not None:
            curl, s, gap = pose(T["P"])
            pr, py, palm = pinch_pose(T["P"])
            gcu, gex, gx, gy = gun_pose(T["P"], Ww / Hh)
            if cal.get("gmodel"): gpr = float(gun_prob(cal["gmodel"], gun_feats(T["P"], Ww / Hh)))
            hit = curl < cal["curl"] and gap < cal["contact"] and -0.7 < s < 1.5
        if cal.get("mode") == "gun":
            if gpr is not None: held = gpr > (0.25 if engaged else 0.5)          # learned finger-gun match (easier to keep than to start)
            else: held = gcu is not None and gcu < cal["gcurl"] * (1.08 if engaged else 1.0) and gex > cal["gext"] * (0.9 if engaged else 1.0)
            if held: on_n += 1; off_n = 0
            else: off_n += 1; on_n = 0
            if not engaged and on_n >= 3: engaged = True; gxf.reset(); gyf.reset()
            if engaged and off_n >= 5: engaged = False; gdev = None
            if engaged and gx is not None:
                dx = gxf(gx, now) - cal["nx"]; dy = gyf(gy, now) - cal["ny"]
                gdev = (dx, dy)
                vt = ht = 0.0
                if cal.get("gdirs"):
                    k, frac = gun_dir(dx, dy, cal["gdirs"])
                    m = max(0.0, frac - cal["gdead"])                 # past the still zone, in shares of your recorded point
                    sp = 900 * cal["gain"] * m * (1 + 1.5 * m)
                    gdev = (k, round(frac, 2))
                    if m > 0 and k in ("up", "down"): vt = sign * (sp if k == "down" else -sp)
                    elif m > 0 and k in ("left", "right") and cal.get("hscroll", True): ht = sp if k == "right" else -sp
                pxs = 0.8 * pxs + 0.2 * vt; hpx = 0.8 * hpx + 0.2 * ht
            else:
                pxs *= 0.6; hpx *= 0.6
                if abs(pxs) < 25: pxs = 0.0
                if abs(hpx) < 25: hpx = 0.0
        elif cal.get("mode") == "pinch":
            held = pr is not None and pr < (cal["pinch_off"] if engaged else cal["pinch_on"])
            if held: on_n += 1; off_n = 0
            else: off_n += 1; on_n = 0
            if not engaged and on_n >= 2: engaged = True; anchor = None; yfil.reset()
            if engaged and off_n >= 4: engaged = False; joy = None
            if engaged and py is not None:
                yv = yfil(py, now)
                if anchor is None: anchor = yv
                joy = (yv - anchor) / palm                       # how far you moved from where you pinched, in palm lengths
                mag = max(0.0, abs(joy) - cal["jdead"])
                target = sign * math.copysign(1, joy) * 900 * cal["gain"] * mag * (1 + 1.5 * mag) if mag > 0 else 0.0
                pxs = 0.8 * pxs + 0.2 * target
            else:
                pxs *= 0.6
                if abs(pxs) < 25: pxs = 0.0
        else:
            if hit: on_n += 1; off_n = 0
            else: off_n += 1; on_n = 0
            if not engaged and on_n >= 3: engaged = True; sfil.reset(); sf_prev = None; vel = 0.0
            if engaged and off_n >= 6: engaged = False
            if engaged and s is not None:
                sf = sfil(s, now)
                if abs(s - sf) < 0.35 and sf_prev is not None: vel = 0.7 * vel + 0.3 * ((sf - sf_prev) / dt)
                sf_prev = sf
                mag = max(0.0, abs(vel) - cal["deadzone"])
                d = (1 if vel > 0 else -1) if mag > 0 else 0
                if d and cal["ratchet"] > 0:
                    if lock_dir and d != lock_dir and now - lock_t < cal["ratchet"] and abs(vel) < 1.6 * lock_peak:
                        mag = 0.0                                   # return stroke: reset your thumb without scrolling back
                    else:
                        if d != lock_dir: lock_peak = 0.0
                        lock_dir = d; lock_t = now; lock_peak = max(lock_peak * 0.98, abs(vel))
                pxs = sign * math.copysign(1, vel) * 650 * cal["gain"] * mag * (1 + 0.4 * mag) if mag > 0 else 0.0
            else:
                pxs *= math.exp(-dt / max(0.05, cal["momentum"]))
                if abs(pxs) < 25: pxs = 0.0
        best_open = None
        for h in hands:                                 # either hand can switch PointScroll on or off
            ok_, wrist_ = open_palm(h["P"], Ww / Hh, cal["open_min"])
            if ok_ and best_open is None: best_open = (1, wrist_)
        is_open = best_open is not None; owrist = best_open[1] if best_open else None
        if is_open and not need_release:
            if open_since is None or open_anchor is None or np.linalg.norm(owrist - open_anchor) > 0.6:
                open_since = now; open_anchor = owrist                  # restart the timer if the hand moves around (typing, reaching)
            elif now - open_since >= cal["toggle_s"]:
                enabled = not enabled; need_release = True; open_since = None
                feedback(enabled); log("open hand", cal["toggle_s"], "s: scrolling", "ON" if enabled else "OFF")
        elif not is_open:
            open_since = None; need_release = False
        if CONTROL["enabled"] is not None:
            if CONTROL["enabled"] != enabled: enabled = CONTROL["enabled"]; feedback(enabled); log("scrolling", "ON" if enabled else "OFF", "(command)")
            CONTROL["enabled"] = None; open_since = None
        hold = (now - open_since) if open_since is not None else 0.0
        recording = REC_STATE["label"] is not None and now < REC_STATE["until"]
        ready = setup_done(cal)
        if not enabled or not ready:
            engaged = False
        if not enabled or not ready or recording:
            pxs = 0.0; hpx = 0.0; acc = 0.0; hacc = 0.0
        acc += -pxs * dt; whole = int(acc); acc -= whole
        hacc += -hpx * dt; hwhole = int(hacc); hacc -= hwhole
        scroll2(whole, hwhole)
        frames += 1
        if now - t_fps > 2: fps = round(frames / (now - t_fps)); frames, t_fps = 0, now
        img = None
        if recording or frames % 2 == 0:
            sm = small
            if zoom_rect:
                sm = small.copy(); sh, sw = sm.shape[:2]
                cv2.rectangle(sm, (int(zoom_rect[0] * sw), int(zoom_rect[1] * sh)), (int(zoom_rect[2] * sw), int(zoom_rect[3] * sh)), (0, 200, 255), 1, cv2.LINE_AA)
            ov_img = overlay(sm, hands, engaged)
            msg = None
            if open_since is not None and hold > 0.5: msg = f"{'Turning OFF' if enabled else 'Turning ON'}: hold {cal['toggle_s'] - hold:.1f} s"
            elif not enabled: msg = "SCROLL OFF - open hand 4 s to turn on"
            if msg:
                cv2.putText(ov_img, msg, (14, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 5, cv2.LINE_AA)
                cv2.putText(ov_img, msg, (14, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 200, 255) if enabled else (90, 90, 240), 2, cv2.LINE_AA)
            img = cv2.imencode(".jpg", ov_img, [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()
            JPEG["b"] = img; JPEG["n"] += 1
        pub = [{k: h[k] for k in ("label", "lms", "tracked")} for h in hands]
        f = {"t": round(now, 3), "hands": pub, "track": track, "curl": curl, "s": s, "sf": sf, "gap": gap, "engaged": engaged, "speed": round(pxs), "pinch": pr, "joy": joy, "mode": cal.get("mode"), "gcurl": gcu, "gext": gex, "gprob": None if gpr is None else round(gpr, 3), "gx": gx, "gy": gy, "gdev": gdev, "hspeed": round(hpx), "enabled": enabled, "hold": round(hold, 1)}
        with LOCK:
            if recording:
                fn = f"{len(REC_STATE['frames']):04d}.jpg"; open(REC / REC_STATE["dir"] / fn, "wb").write(img)
                REC_STATE["frames"].append(dict(f, img=REC_STATE["dir"] + "/" + fn))
            elif REC_STATE["label"]:
                fr = REC_STATE["frames"]; seen = sorted({h["label"] for x in fr for h in x["hands"]})
                json.dump({"label": REC_STATE["label"], "at": time.strftime("%Y-%m-%d %H:%M:%S"), "track": track, "aspect": Ww / Hh, "hand_seen": seen, "frames": fr},
                          open(REC / (REC_STATE["dir"] + ".json"), "w"))
                log("saved recording", REC_STATE["dir"], len(fr), "frames"); REC_STATE.update(label=None, frames=[])
            LIVE.clear(); LIVE.update(f, fps=fps, cal={k: v for k, v in cal.items() if k != "gmodel"}, version=VERSION, access=access, setup_done=ready, camera=A.camera, zoom=bool(T and T.get("zoom")), cam=f"{cap.w}x{cap.h}", dark=dark_n >= 15, cam_restarts=restarts, frame_n=JPEG["n"], lock=lock_dir,
                recording=({"label": REC_STATE["label"], "left": round(REC_STATE["until"] - now, 1)} if recording else None))
        if A.debug and now - last_dbg > 0.5 and curl is not None:
            last_dbg = now; log(f"{track}: curl {curl:.2f}/{cal['curl']} gap {gap:.2f}/{cal['contact']} pos {s:+.2f} {'ENGAGED' if engaged else '-'} {round(pxs)} px/s {fps} fps")

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: pass
