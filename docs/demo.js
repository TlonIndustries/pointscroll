// PointScroll demo: a 3D hand performs the gestures while a mock window scrolls in sync.
import * as THREE from './vendor/three.module.min.js';
import { RoundedBoxGeometry } from './vendor/RoundedBoxGeometry.js';

const V = (x, y, z) => new THREE.Vector3(x, y, z).normalize();

// Where the index finger points (world space). The mock screen sits to the viewer's right.
const DIR = {
  ahead: V(0.9, 0.08, 0.42),
  up: V(0.25, 0.85, 0.35),
  down: V(0.3, -0.75, 0.5),
  left: V(-0.7, 0.06, 0.7),
  right: V(1, 0.05, 0.12),
  front: V(0.42, 0.04, 0.9),   // towards the viewer: used for the 'straight ahead' still
};

// Finger curl per joint (radians): [mcp, pip, dip]. Thumb: [spread, mcp, ip].
const CURL = {
  gun:   { thumb: [0.9, 0.05, 0.0], index: [0, 0.02, 0.02], middle: [1.45, 1.7, 0.9], ring: [1.5, 1.7, 0.9], pinky: [1.5, 1.6, 0.9] },
  open:  { thumb: [0.55, 0.1, 0.05], index: [0.03, 0.04, 0.02], middle: [0.02, 0.03, 0.02], ring: [0.05, 0.05, 0.03], pinky: [0.1, 0.06, 0.04] },
  relax: { thumb: [0.2, 0.35, 0.3], index: [0.45, 0.6, 0.35], middle: [0.55, 0.75, 0.4], ring: [0.65, 0.8, 0.45], pinky: [0.75, 0.85, 0.5] },
};

// The demo script: [seconds, label, pose, pointing, scroll(vx, vy) in px/s, toggle state]
export const SCRIPT = [
  { t: 2.6, id: 'on',    pose: 'open',  dir: 'open',  label: 'Open hand, hold 4 s', sub: 'Turns PointScroll on', hold: 'on' },
  { t: 1.1, id: 'ready', pose: 'gun',   dir: 'ahead', label: 'Finger gun, straight ahead', sub: 'Ready. Nothing scrolls yet' },
  { t: 2.2, id: 'down',  pose: 'gun',   dir: 'down',  label: 'Point down', sub: 'Scrolls down', vy: 260 },
  { t: 0.7, id: 'ready', pose: 'gun',   dir: 'ahead', label: 'Back to straight ahead', sub: 'Stops' },
  { t: 2.2, id: 'up',    pose: 'gun',   dir: 'up',    label: 'Point up', sub: 'Scrolls up', vy: -260 },
  { t: 0.7, id: 'ready', pose: 'gun',   dir: 'ahead', label: 'Back to straight ahead', sub: 'Stops' },
  { t: 2.0, id: 'right', pose: 'gun',   dir: 'right', label: 'Point right', sub: 'Scrolls sideways', vx: 240 },
  { t: 0.6, id: 'ready', pose: 'gun',   dir: 'ahead', label: 'Back to straight ahead', sub: 'Stops' },
  { t: 2.0, id: 'left',  pose: 'gun',   dir: 'left',  label: 'Point left', sub: 'Scrolls back', vx: -240 },
  { t: 1.2, id: 'stop',  pose: 'relax', dir: 'rest',  label: 'Drop the gun', sub: 'Scrolling stops' },
  { t: 2.6, id: 'off',   pose: 'open',  dir: 'open',  label: 'Open hand, hold 4 s', sub: 'Turns PointScroll off', hold: 'off' },
];
export const TOTAL = SCRIPT.reduce((a, s) => a + s.t, 0);

function basis(d, upHint) {
  // index along local +Y, thumb along local +X (towards upHint), palm normal local +Z
  const y = d.clone().normalize();
  let x = upHint.clone().sub(y.clone().multiplyScalar(upHint.dot(y)));
  if (x.lengthSq() < 1e-4) x = new THREE.Vector3(0, 0, 1).sub(y.clone().multiplyScalar(y.z));
  x.normalize();
  const z = new THREE.Vector3().crossVectors(x, y).normalize();
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, z));
}

function orientation(name) {
  if (name === 'open') // palm towards the viewer, fingers up
    return new THREE.Quaternion().setFromEuler(new THREE.Euler(-0.15, -0.5, 0.08));
  if (name === 'rest')
    return basis(V(0.55, -0.35, 0.75), V(0.1, 0.95, -0.2));
  const d = DIR[name];
  const hint = (name === 'up' || name === 'down') ? V(-0.2, 0, -1).multiplyScalar(name === 'up' ? 1 : -1).add(V(0, 0.3, 0)) : V(0, 1, 0);
  return basis(d, hint.normalize());
}

export function createDemo(stage, { onStep, interactive = true } = {}) {
  const canvas = stage.querySelector('canvas');
  const css = n => getComputedStyle(stage).getPropertyValue(n).trim();
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
  camera.position.set(-1.0, 1.4, 9.2); camera.lookAt(0.2, 0.6, 0);

  scene.add(new THREE.HemisphereLight(0xf3f5ff, 0x6b5a50, 1.25));
  const key = new THREE.DirectionalLight(0xffffff, 1.7); key.position.set(3, 5, 6); scene.add(key);
  const rim = new THREE.DirectionalLight(0x9fb0ff, 1.1); rim.position.set(-5, 2, -4); scene.add(rim);

  const skin = new THREE.MeshStandardMaterial({ color: new THREE.Color(css('--clay') || '#d6a27c'), roughness: 0.62, metalness: 0.0 });
  const dotMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(css('--signal') || '#3d5afe'), depthTest: false, transparent: true, opacity: 0.95 });
  const lineMat = new THREE.LineBasicMaterial({ color: new THREE.Color(css('--signal') || '#3d5afe'), transparent: true, opacity: 0.6, depthTest: false });
  const dotGeo = new THREE.SphereGeometry(0.038, 12, 8);

  // ----- hand -----
  const wrist = new THREE.Group(); wrist.position.set(-0.2, 0.5, 0); scene.add(wrist);
  const palmW = 1.0, palmL = 1.15, palmT = 0.36;
  const palm = new THREE.Mesh(new RoundedBoxGeometry(palmW, palmL, palmT, 4, 0.16), skin);
  palm.position.y = palmL / 2; wrist.add(palm);
  const cuff = new THREE.Mesh(new THREE.CapsuleGeometry(0.33, 0.55, 6, 16), skin);
  cuff.rotation.z = 0; cuff.position.set(0, -0.32, 0); cuff.scale.set(1.25, 1, 0.75); wrist.add(cuff);

  const joints = [];   // world points for the tracking overlay
  const addDot = (parent, y = 0) => { const d = new THREE.Mesh(dotGeo, dotMat); d.renderOrder = 6; d.position.y = y; parent.add(d); joints.push(d); return d; };
  addDot(wrist, 0.02);

  const FINGERS = {
    index:  { x: 0.34, len: [0.48, 0.3, 0.24], r: 0.115 },
    middle: { x: 0.11, len: [0.52, 0.33, 0.25], r: 0.118 },
    ring:   { x: -0.12, len: [0.48, 0.31, 0.24], r: 0.112 },
    pinky:  { x: -0.33, len: [0.38, 0.24, 0.2], r: 0.1 },
  };
  const rig = {};
  for (const [name, f] of Object.entries(FINGERS)) {
    let parent = palm, y0 = palmL / 2 - 0.04; const segs = [];
    for (let i = 0; i < 3; i++) {
      const j = new THREE.Group(); j.position.set(i === 0 ? f.x : 0, i === 0 ? y0 : f.len[i - 1], 0); parent.add(j);
      const r = f.r * (1 - i * 0.08);
      const m = new THREE.Mesh(new THREE.CapsuleGeometry(r, Math.max(0.01, f.len[i] - r * 1.2), 6, 14), skin);
      m.position.y = f.len[i] / 2; j.add(m); addDot(j, 0);
      segs.push(j); parent = j;
    }
    addDot(parent, f.len[2] + 0.02);
    rig[name] = segs;
  }
  // thumb: base on the +X side of the palm, angled out
  {
    const base = new THREE.Group(); base.position.set(palmW / 2 - 0.08, 0.18, 0.08); base.rotation.z = -0.75; palm.add(base);
    const lens = [0.42, 0.36, 0.28]; let parent = base; const segs = [];
    for (let i = 0; i < 3; i++) {
      const j = new THREE.Group(); j.position.y = i === 0 ? 0 : lens[i - 1]; parent.add(j);
      const r = 0.135 - i * 0.012;
      const m = new THREE.Mesh(new THREE.CapsuleGeometry(r, Math.max(0.01, lens[i] - r * 1.2), 6, 14), skin);
      m.position.y = lens[i] / 2; j.add(m); addDot(j, 0); segs.push(j); parent = j;
    }
    addDot(parent, lens[2] + 0.02);
    rig.thumb = segs; rig.thumbBase = base;
  }
  // knuckle line + finger lines as a faint "tracking" overlay
  const BONES = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17]];
  // map our dot order to MediaPipe order: wrist, index(4), middle(4), ring(4), pinky(4), thumb(4)
  const ord = i => i === 0 ? 0 : i <= 4 ? 16 + i : i - 4;  // MediaPipe idx -> our dot idx
  const lineGeo = new THREE.BufferGeometry(); lineGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(BONES.length * 6), 3));
  const lines = new THREE.LineSegments(lineGeo, lineMat); lines.renderOrder = 5; lines.frustumCulled = false; scene.add(lines);

  const dots = on => { joints.forEach(d => d.visible = on); return on; };
  // soft floor shadow
  const sh = document.createElement('canvas'); sh.width = sh.height = 128; const g = sh.getContext('2d');
  const gr = g.createRadialGradient(64, 64, 4, 64, 64, 64); gr.addColorStop(0, 'rgba(20,25,45,0.28)'); gr.addColorStop(1, 'rgba(20,25,45,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 1.6), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sh), transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2; shadow.position.set(-0.3, -1.45, 0); scene.add(shadow);

  // ----- pose blending -----
  const cur = { q: orientation('open'), curl: structuredClone(CURL.open) };
  function setPose(q, curl) {
    wrist.quaternion.copy(q);
    for (const n of ['index', 'middle', 'ring', 'pinky']) rig[n].forEach((j, i) => { j.rotation.x = curl[n][i]; j.rotation.z = 0; });
    rig.thumbBase.rotation.z = -(0.55 + curl.thumb[0] * 0.75);
    rig.thumbBase.rotation.x = 0.25;
    rig.thumb.forEach((j, i) => { j.rotation.x = i === 0 ? 0.1 : curl.thumb[i]; });
  }
  const lerpCurl = (a, b, k) => Object.fromEntries(Object.keys(a).map(n => [n, a[n].map((v, i) => v + (b[n][i] - v) * k)]));
  const ease = k => k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;

  // ----- mock window -----
  const pane = stage.querySelector('.mock-content');
  let sx = 0, sy = 0;
  const ring = stage.querySelector('.hold-ring'), ringArc = ring && ring.querySelector('.arc'), stateEl = stage.querySelector('.state');
  let enabled = false;

  function size() {
    const r = canvas.getBoundingClientRect();
    renderer.setSize(r.width, r.height, false); camera.aspect = r.width / Math.max(1, r.height); camera.updateProjectionMatrix();
  }
  new ResizeObserver(size).observe(canvas); size();

  const tmp = new THREE.Vector3(), pts = [];
  function overlay() {
    pts.length = 0; for (const d of joints) pts.push(d.getWorldPosition(new THREE.Vector3()));
    const a = lineGeo.attributes.position.array;
    BONES.forEach(([p, q], k) => { const A = pts[ord(p)], B = pts[ord(q)]; a.set([A.x, A.y, A.z, B.x, B.y, B.z], k * 6); });
    lineGeo.attributes.position.needsUpdate = true;
  }

  // ----- timeline -----
  let t = 0, last = performance.now(), playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, only = null, prevStep = -1;
  function stepAt(time) { let acc = 0; for (let i = 0; i < SCRIPT.length; i++) { if (time < acc + SCRIPT[i].t) return [i, time - acc]; acc += SCRIPT[i].t; } return [SCRIPT.length - 1, SCRIPT.at(-1).t]; }
  function startOf(i) { return SCRIPT.slice(0, i).reduce((a, s) => a + s.t, 0); }

  function render(time, dt) {
    const [i, local] = stepAt(time % TOTAL);
    const S = SCRIPT[i], P = SCRIPT[(i - 1 + SCRIPT.length) % SCRIPT.length];
    const k = ease(Math.min(1, local / 0.55));
    const qa = orientation(P.dir), qb = orientation(S.dir);
    const q = qa.clone().slerp(qb, k);
    setPose(q, lerpCurl(CURL[P.pose], CURL[S.pose], k));
    // scrolling follows once the hand has arrived
    const go = local > 0.45 ? 1 : 0;
    sx += (S.vx || 0) * go * dt; sy += (S.vy || 0) * go * dt;
    sx = Math.max(0, Math.min(720, sx)); sy = Math.max(0, Math.min(1500, sy));
    if (pane) pane.style.transform = `translate(${-sx}px, ${-sy}px)`;
    // hold-to-toggle ring
    if (ring) {
      const holding = !!S.hold, prog = holding ? Math.min(1, local / (S.t * 0.85)) : 0;
      ring.hidden = !holding; if (ringArc) ringArc.style.strokeDashoffset = String(100 - prog * 100);
      if (holding && prog >= 1) enabled = S.hold === 'on';
      if (i === 1) enabled = true;
      stateEl && (stateEl.textContent = enabled ? 'ON' : 'OFF', stateEl.classList.toggle('on', enabled));
    }
    if (i !== prevStep) { prevStep = i; onStep && onStep(S, i); }
    overlay();
    renderer.render(scene, camera);
  }

  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    if (playing) {
      t += dt;
      if (only != null) { const s0 = startOf(only), end = s0 + SCRIPT[only].t; if (t >= end) { only = null; } }
    }
    render(t, playing ? dt : 0);
    if (!stage.dataset.capture) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  return {
    // a single still pose (used to render the gesture pictures)
    still(dir, pose, opts = {}) {
      stage.dataset.capture = '1'; shadow.visible = false; lines.visible = dots(opts.dots !== false);
      setPose(orientation(dir), CURL[pose]); overlay(); renderer.render(scene, camera);
      return canvas.toDataURL('image/png');
    },
    play() { playing = true; }, pause() { playing = false; }, get playing() { return playing; },
    jump(id) { const i = SCRIPT.findIndex(s => s.id === id); if (i < 0) return; const pre = Math.max(0, i - 1); t = startOf(i) - 0.001; prevStep = -1; if (SCRIPT[pre]) {} only = i; playing = true; },
    seek(time) { t = time; },
    // deterministic rendering for video capture
    renderAt(time, fps) { sx = 0; sy = 0; const dt = 1 / fps; for (let x = 0; x <= time; x += dt) render(x, dt); },
    renderStep(time, dt) { render(time, dt); },
  };
}
