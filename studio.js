// PointScroll Studio: guided setup, live view and settings. Talks only to PointScroll on this Mac.
const $ = id => document.getElementById(id);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const store = {
  get(k, d) { try { const v = JSON.parse(localStorage.getItem('ps-' + k)); return v ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('ps-' + k, JSON.stringify(v)); } catch {} },
};
async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  return r.json();
}

// ---------- illustrations ----------
const ARROW = { up: 'M48 70V26M30 44l18-18 18 18', down: 'M48 26v44M30 52l18 18 18-18', left: 'M70 48H26M44 30L26 48l18 18', right: 'M26 48h44M52 30l18 18-18 18' };
const POSE_IMG = { neutral: 'neutral', up: 'up', down: 'down', left: 'left', right: 'right', open: 'open', hand: 'open', rest: 'rest' };
function art(kind) {
  if (mode === 'gun' && POSE_IMG[kind]) return `<img src="/poses/${POSE_IMG[kind]}.png" alt="" width="120" height="120">`;
  const ring = '<circle cx="48" cy="48" r="44" stroke-width="2" opacity=".3"/>';
  let inner;
  if (ARROW[kind]) inner = `<path d="${ARROW[kind]}" stroke-width="6"/>`;
  else if (kind === 'neutral') inner = '<circle cx="48" cy="48" r="20" stroke-width="5"/><circle cx="48" cy="48" r="5" fill="currentColor"/>';
  else if (kind === 'open' || kind === 'hand') inner = '<path d="M30 60V40M39 58V28M48 58V24M57 58V28M66 62l8-12M30 60c0 14 8 20 18 20s18-6 18-18" stroke-width="5"/>';
  else if (kind === 'pinch') inner = '<path d="M30 66c8-22 16-30 22-34M66 66c-2-18-8-28-14-34" stroke-width="5"/><circle cx="52" cy="30" r="5" fill="currentColor"/>';
  else inner = '<path d="M26 56h36a8 8 0 000-16H40" stroke-width="5"/><path d="M34 34l-8 6 8 6" stroke-width="5"/>';
  return `<svg viewBox="0 0 96 96" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ring}${inner}</svg>`;
}

// ---------- the guide, per gesture ----------
const GUN_TIPS = ['Index finger straight out', 'Thumb up', 'Other three fingers curled in'];
const rec = (k, name, h, lead, tips, optional) => ({ kind: 'record', k, name, h, lead, tips, optional });
const GUIDES = {
  gun: [
    { kind: 'welcome', name: 'Welcome' },
    { kind: 'check', name: 'Check' },
    { kind: 'place', name: 'Camera' },
    { kind: 'hand', name: 'Hand' },
    rec('neutral', 'Straight', 'Point straight at your screen', 'This is your “no scroll” position. Hold it still.', GUN_TIPS),
    rec('up', 'Up', 'Point up', 'Tilt the finger gun up, as far as feels natural for scrolling up, and hold it there.', ['Keep the finger-gun shape', 'Small wobbles are fine']),
    rec('down', 'Down', 'Point down', 'Tilt the finger gun down and hold it there.', ['Keep the finger-gun shape', 'Point clearly below “straight ahead”']),
    rec('left', 'Left', 'Point to your left', 'Swing the finger gun to your left and hold. Used for sideways scrolling.', ['Keep the finger-gun shape'], true),
    rec('right', 'Right', 'Point to your right', 'Swing the finger gun to your right and hold.', ['Keep the finger-gun shape'], true),
    rec('open', 'Moving hand', 'Now move normally', 'No finger gun. Type, reach for the mouse, wave, scratch your head, pick something up. PointScroll learns what to ignore.', ['Keep the hand in view', 'Lots of different hand shapes help']),
    rec('rest', 'Resting hand', 'Now rest your hand', 'No finger gun. Let your hand sit the way it does when you read: on the desk, on the mouse, on your chin, loosely in the air.', ['Keep the hand in view', 'Change position a few times']),
    { kind: 'fit', name: 'Test' },
  ],
  pinch: [
    { kind: 'welcome', name: 'Welcome' }, { kind: 'check', name: 'Check' }, { kind: 'hand', name: 'Hand' },
    rec('pinch', 'Pinch', 'Pinch and move', 'Pinch thumb and index together, move your hand slowly up a little, back, down a little, then let go. Repeat.', ['Thumb and index tips touching', 'Small hand movements']),
    rec('open', 'Normal hand', 'Now just be normal', 'No pinching. Type, reach, rest your hand.', ['Keep the hand in view']),
    { kind: 'fit', name: 'Test' },
  ],
  slide: [
    { kind: 'welcome', name: 'Welcome' }, { kind: 'check', name: 'Check' }, { kind: 'hand', name: 'Hand' },
    rec('slide', 'Slide', 'Slide your thumb', 'Loose fist, thumb on the side of your index finger. Slide it toward the fingertip and back, steadily.', ['Thumb side toward the camera', 'About 2–3 cm of travel']),
    rec('rest', 'Resting fist', 'Hold the fist still', 'Same fist, thumb resting on the finger, but don\'t slide.', ['Stay still']),
    rec('open', 'Normal hand', 'Now just be normal', 'Type, reach, rest your hand.', ['Keep the hand in view']),
    { kind: 'fit', name: 'Test' },
  ],
};
const MODE_NAME = { gun: 'Finger gun', pinch: 'Pinch & hold', slide: 'Thumb slide' };
const MODE_NOTE = {
  gun: 'Point up, down, left or right. Best for most setups, and works with the camera across the room.',
  pinch: 'Pinch, then move your hand up or down from where you pinched. Let go to stop.',
  slide: 'Quest-style: slide your thumb along your index finger. Needs the camera close to your hand.',
};
const CHEAT = {
  gun: [['Finger gun', 'Scrolling is active. Pointing straight at the screen does nothing.'], ['Point up / down', 'Scrolls up / down. Further = faster.'], ['Point left / right', 'Scrolls sideways.'], ['Drop the gun', 'Stops at once.']],
  pinch: [['Pinch', 'Sets the zero point.'], ['Move up / down', 'Scrolls. Further from the zero point = faster.'], ['Let go', 'Stops.']],
  slide: [['Loose fist, thumb on index', 'Scrolling is active.'], ['Slide toward fingertip', 'Scrolls down.'], ['Slide toward knuckle', 'Scrolls up.']],
};

// ---------- state ----------
let S = {}, cal = {}, mode = 'gun', steps = GUIDES.gun, step = 0, tab = 'guide';
let phase = 'idle', recStarted = 0, recName = null, results = {}, fitRes = null, handSeen = { label: null, since: 0 };
let handChoices = [], handShown = '';
let view = 'live', hist = [], lastT = 0, lastSeen = Date.now(), online = true, booted = false, synced = false;

function tracked(f) { return (f.hands || []).find(h => h.tracked); }
function handSize(h) { if (!h) return 0; const ys = h.lms.map(p => p[1]), xs = h.lms.map(p => p[0]); return Math.max(Math.max(...ys) - Math.min(...ys), Math.max(...xs) - Math.min(...xs)); }

// ---------- tabs ----------
function setTab(t) {
  tab = t;
  for (const [id, name] of [['Guide', 'guide'], ['Use', 'use'], ['Help', 'help']]) {
    $('tab' + id).setAttribute('aria-selected', String(name === t)); $('panel' + id).hidden = name !== t;
  }
  if (t === 'use') { listRecs(); synced = false; }
}
$('tabGuide').onclick = () => setTab('guide'); $('tabUse').onclick = () => setTab('use'); $('tabHelp').onclick = () => setTab('help');

// ---------- guide rendering ----------
function goto(i) { step = Math.max(0, Math.min(steps.length - 1, i)); store.set('step-' + mode, step); render(); }
function render() {
  const st = steps[step];
  $('progBar').style.width = (step / (steps.length - 1) * 100) + '%';
  $('stepCount').textContent = `Step ${step + 1} of ${steps.length} · ${MODE_NAME[mode]} · ${st.name}`;
  const back = step > 0 ? '<button class="btn quiet" data-act="back">Back</button>' : '';
  let h = '';
  if (st.kind === 'welcome') {
    h = `<h3>Let's set up ${MODE_NAME[mode].toLowerCase()} scrolling</h3>
      <p class="lead">It takes about five minutes. You'll check the camera, choose your scrolling hand, then record a few 5-second clips so PointScroll learns how <em>your</em> hand looks from where <em>your</em> camera sits.</p>
      <div class="pose">${art(mode === 'gun' ? 'right' : mode === 'pinch' ? 'pinch' : 'slide')}<ul><li>Sit the way you normally do at your desk</li><li>Keep the camera where it will stay</li><li>Each clip: a 3-second countdown, then 5 seconds of recording</li></ul></div>
      <div class="row"><button class="btn solid" data-act="next">Start</button>${S.setup_done ? '<button class="btn quiet" data-act="use">Skip, I\'m already set up</button>' : ''}</div>`;
  } else if (st.kind === 'check') {
    h = `<h3>Quick checks</h3><p class="lead">These update live. All three should turn green.</p>
      <ul class="checks">
        <li id="ckCam"><span class="dot"></span><div><b>Camera picture</b><span></span></div></li>
        <li id="ckHand"><span class="dot"></span><div><b>Hand found</b><span></span></div></li>
        <li id="ckAcc"><span class="dot"></span><div><b>Allowed to scroll</b><span></span></div></li>
      </ul><div class="row"><button class="btn solid" data-act="next" id="ckNext">Next</button>${back}</div>`;
  } else if (st.kind === 'place') {
    h = `<h3>Check the camera's view of your hand</h3><p class="lead">Hold your scrolling hand where you'd naturally point from.</p>
      <ul class="checks">
        <li id="plSize"><span class="dot"></span><div><b>Hand size in the picture</b><span></span></div></li>
        <li class="ok"><span class="dot">i</span><div><b>Light your hand</b><span>A lamp or window in front of you, not behind you.</span></div></li>
        <li class="ok"><span class="dot">i</span><div><b>Leave the camera where it is</b><span>Setup is learned for this camera position. If you move the camera later, run setup again.</span></div></li>
      </ul><div class="row"><button class="btn solid" data-act="next">Next</button>${back}</div>`;
  } else if (st.kind === 'hand') {
    h = `<h3>Pick your scrolling hand</h3><p class="lead">Hold up the hand you'll scroll with, or both hands, and choose.</p>
      <div class="pose">${art('hand')}<div><b id="handNow">Looking for a hand…</b><div class="note">The other hand is always ignored, so you can keep typing or using the mouse with it.</div></div></div>
      <div class="row" id="handBtns"></div><div class="row">${back}</div>`;
    handShown = '';
  } else if (st.kind === 'record') {
    const r = results[st.k];
    h = `<h3>${st.h}</h3><p class="lead">${st.lead}</p>
      <div class="pose">${art(st.k)}<ul>${st.tips.map(t => `<li>${t}</li>`).join('')}</ul></div>
      <div class="result ${r ? (r.good ? 'ok' : 'no') : ''}" id="recRes" ${r ? '' : 'hidden'}>${r ? r.msg : ''}</div>
      <div class="row"><button class="btn ${r && r.good ? '' : 'solid'}" data-act="record">${r ? 'Record again' : 'Record (5 seconds)'}</button>
        ${r && r.good ? '<button class="btn solid" data-act="next">Next</button>' : ''}
        ${st.optional && !(r && r.good) ? '<button class="btn quiet" data-act="next">Skip (no sideways scrolling)</button>' : ''}${back}</div>`;
  } else if (st.kind === 'fit') {
    h = `<h3>Results</h3><div id="fitOut"><p class="lead">Working it out…</p></div>
      <p class="lead">Try it: move the mouse pointer over this box, then ${mode === 'gun' ? 'make the finger gun and point up or down' : mode === 'pinch' ? 'pinch and move your hand up or down' : 'slide your thumb'}.</p>
      <div id="testbox" tabindex="0" aria-label="Scroll test area">${Array.from({ length: 40 }, (_, i) => `<div>${i + 1}. Scroll test line: ${'keep going · '.repeat(12)}</div>`).join('')}</div>
      <div class="row"><button class="btn solid" data-act="finish">Finish</button>${back}</div>`;
  }
  $('stepBody').innerHTML = h;
  if (st.kind === 'fit') doFit();
}
$('stepBody').addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return;
  const act = b.dataset.act;
  if (act === 'next') goto(step + 1);
  else if (act === 'back') goto(step - 1);
  else if (act === 'use') setTab('use');
  else if (act === 'finish') { store.set('step-' + mode, 0); step = 0; setTab('use'); render(); }
  else if (act === 'record') countdownThenRecord(steps[step].k);
  else if (b.dataset.redo) goto(steps.findIndex(s => s.k === b.dataset.redo));
  else if (b.dataset.pick != null) { const c = handChoices[+b.dataset.pick]; if (c) { const r = await post('/pick', c); if (r.ok) goto(step + 1); } }
});
function setCheck(id, ok, text) { const li = $(id); if (!li) return; li.className = ok === null ? '' : ok ? 'ok' : 'no'; li.querySelector('.dot').textContent = ok === null ? '' : ok ? '✓' : '!'; li.querySelector(':scope > div > span').textContent = text; }
function liveGuide(f) {
  const st = steps[step], hs = f.hands || [];
  if (st.kind === 'check') {
    const stale = Date.now() - lastSeen > 800;
    setCheck('ckCam', !f.dark && !stale, f.dark ? 'The picture is black: allow Terminal under System Settings › Privacy & Security › Camera, then restart PointScroll.' : stale ? 'No new frames from the camera.' : `${f.camera || 'Camera'} at ${f.cam || ''}, ${f.fps || 0} frames a second.`);
    setCheck('ckHand', hs.length > 0 ? true : null, hs.length ? 'Your hand is outlined in the picture.' : 'Hold a hand up so the camera can see it.');
    setCheck('ckAcc', f.access === null || f.access === undefined ? null : f.access, f.access === false ? 'Blocked: System Settings › Privacy & Security › Accessibility › turn on Terminal, then restart PointScroll.' : f.access ? 'macOS lets PointScroll send scroll events.' : 'Could not check on this macOS version. If nothing scrolls later, see Help.');
  } else if (st.kind === 'place') {
    const h = tracked(f) || hs[0], size = handSize(h);
    if (!h) setCheck('plSize', null, 'Hold your hand up.');
    else setCheck('plSize', size > 0.07, size > 0.16 ? 'Great: big and clear.' : size > 0.07 ? 'Good. PointScroll zooms in on your hand, so this is enough.' : 'Very small. Move the hand or the camera closer if you can.');
  } else if (st.kind === 'hand' && $('handNow')) {
    // where each hand is: the picture is mirrored, so the hand on the left of the picture is your left hand
    const seen = hs.map(h => { const xs = h.lms.map(p => p[0]), ys = h.lms.map(p => p[1]); return { label: h.label, x: xs.reduce((a, b) => a + b) / xs.length, y: ys.reduce((a, b) => a + b) / ys.length }; })
      .sort((a, b) => b.x - a.x);                      // raw x is not mirrored: larger x = left side of the picture
    handChoices = seen.slice(0, 2);
    const key = String(handChoices.length);
    $('handNow').textContent = !seen.length ? 'Looking for a hand…' : seen.length === 1 ? 'I see one hand.' : 'I see both hands. Which one will you scroll with?';
    if (key !== handShown) {                            // only rebuild the buttons when the number of hands changes
      handShown = key;
      $('handBtns').innerHTML = handChoices.length === 2
        ? '<button class="btn solid" data-pick="0">My left hand<br><small>left side of the picture</small></button><button class="btn solid" data-pick="1">My right hand<br><small>right side of the picture</small></button>'
        : handChoices.length === 1 ? '<button class="btn solid" data-pick="0">Use this hand</button>' : '';
    }
  }
}

// ---------- recording (the overlay is only ever touched here) ----------
function ov(n, t, isRec) { $('ov').hidden = !(n || t); $('ovN').textContent = n || ''; $('ovT').textContent = t || ''; $('ov').classList.toggle('rec', !!isRec); }
function countdownThenRecord(label) {
  if (phase !== 'idle') return; phase = 'count'; let n = 3; ov(n, 'Get ready');
  const iv = setInterval(async () => {
    n--; if (n > 0) return ov(n, 'Get ready');
    clearInterval(iv);
    try { const r = await post('/record', { label, seconds: 5 }); if (!r.ok) throw 0; recName = r.name; recStarted = Date.now(); phase = 'rec'; ov('●', 'Recording'); }
    catch { phase = 'idle'; ov(); }
  }, 1000);
}
function overlayTick(f) {
  if (phase !== 'rec') return;
  if (f.recording) ov(Math.ceil(f.recording.left), 'Recording: hold it', true);
  else if (Date.now() - recStarted > 800) { phase = 'saved'; ov('✓', 'Saved'); setTimeout(() => { ov(); phase = 'idle'; afterRecord(); }, 900); }
}
async function afterRecord() {
  const st = steps[step]; if (!recName || st.kind !== 'record') return;
  let d; try { d = await (await fetch('/recordings/' + recName)).json(); } catch { return; }
  const n = d.frames.length, seen = d.frames.filter(x => (x.hands || []).some(h => h.tracked)).length, pct = n ? Math.round(seen / n * 100) : 0;
  const good = pct >= 60;
  results[st.k] = { good, msg: good ? `Good: your hand was in view ${pct}% of the time.` : `Your scrolling hand was only in view ${pct}% of the time. Keep it in the picture and record again.` };
  render();
}
async function doFit() {
  const r = await post('/fit', { mode }); fitRes = r; synced = false;
  const out = $('fitOut'); if (!out) return;
  if (r.error) { out.innerHTML = `<div class="result no">${r.error}</div>`; return; }
  let h = `<div class="result ok">Your ${MODE_NAME[mode].toLowerCase()} is recognised ${Math.round((r.slide_hit || 0) * 100)}% of the time. A normal hand was mistaken for it ${r.false_rate == null ? '–' : Math.round(r.false_rate * 100) + '%'} of the time. Measured on ${r.scored_on || 'your clips'}.</div>`;
  if (r.false_rate > 0.15) h += '<div class="result no">That is too many mistakes. Record the two normal-hand steps again with more varied movement, and make the finger gun a clear shape (other three fingers curled in).</div>';
  if (mode === 'gun') {
    h += '<div class="scores">' + ['up', 'down', 'left', 'right'].map(k => {
      const v = r.dir_ok && r.dir_ok[k], note = r.dir_notes && r.dir_notes[k];
      if (v == null && !note) return `<div class="score"><span>${k}</span><span class="note">not recorded (skipped)</span><span></span><button class="btn quiet" data-redo="${k}">Record</button></div>`;
      const pct = Math.round((v || 0) * 100);
      return `<div class="score ${pct < 80 ? 'low' : ''}"><span>${k}</span><div class="bar"><i style="width:${pct}%"></i></div><b>${pct}%</b>${pct < 80 ? `<button class="btn quiet" data-redo="${k}">Redo</button>` : '<span></span>'}</div>${note ? `<div class="note">${k}: ${note}</div>` : ''}`;
    }).join('') + '</div>';
  }
  out.innerHTML = h;
}

// ---------- camera picture ----------
let camN = -1, camURL = null, camBusy = false;
async function camLoop() {
  if (view === 'live' && online && !camBusy && S.frame_n != null && S.frame_n !== camN) {
    camBusy = true; camN = S.frame_n;
    try { const b = await (await fetch('/frame.jpg?' + camN)).blob(); const u = URL.createObjectURL(b); $('cam').src = u; if (camURL) URL.revokeObjectURL(camURL); camURL = u; } catch {}
    camBusy = false;
  }
  setTimeout(camLoop, 25);
}

// ---------- details: close-up, trace, meters ----------
const BONES = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
const cv = $('cv'), cx = cv.getContext('2d'), pl = $('plot'), px = pl.getContext('2d');
function drawHand(f) {
  cx.clearRect(0, 0, cv.width, cv.height); const h = tracked(f);
  if (!h) { cx.fillStyle = css('--muted'); cx.font = '16px -apple-system'; cx.fillText('Scrolling hand not in view', 18, 34); return; }
  const xs = h.lms.map(p => 1 - p[0]), ys = h.lms.map(p => p[1]), mnx = Math.min(...xs), mxx = Math.max(...xs), mny = Math.min(...ys), mxy = Math.max(...ys);
  const sc = Math.min((cv.width - 80) / (mxx - mnx || 1), (cv.height - 80) / (mxy - mny || 1)) * 0.9, ox = (cv.width - (mxx - mnx) * sc) / 2, oy = (cv.height - (mxy - mny) * sc) / 2;
  const P = h.lms.map((p, i) => [ox + (xs[i] - mnx) * sc, oy + (ys[i] - mny) * sc]);
  cx.lineCap = 'round'; cx.strokeStyle = css('--ink'); cx.lineWidth = 4;
  for (const [a, b] of BONES) { cx.beginPath(); cx.moveTo(...P[a]); cx.lineTo(...P[b]); cx.stroke(); }
  cx.strokeStyle = f.engaged ? css('--on') : css('--signal'); cx.lineWidth = 9; cx.beginPath(); cx.moveTo(...P[5]); cx.lineTo(...P[6]); cx.lineTo(...P[7]); cx.lineTo(...P[8]); cx.stroke();
  P.forEach(p => { cx.beginPath(); cx.arc(p[0], p[1], 4, 0, 7); cx.fillStyle = css('--signal'); cx.fill(); });
}
function vert(f) { // up/down signal for the trace, roughly -1..1 (up positive)
  if (mode === 'gun') { const g = f.gdev; if (!g) return null; return typeof g[0] === 'string' ? (g[0] === 'up' ? g[1] : g[0] === 'down' ? -g[1] : 0) : -g[1]; }
  if (mode === 'pinch') return f.joy == null ? null : -f.joy;
  return f.s == null ? null : f.s - 0.4;
}
function plot(arr) {
  px.clearRect(0, 0, pl.width, pl.height); if (arr.length < 2) return;
  const t0 = arr[0].t, t1 = arr[arr.length - 1].t, X = t => (t - t0) / Math.max(1e-3, t1 - t0) * pl.width, Y = v => pl.height / 2 - Math.max(-1.4, Math.min(1.4, v)) / 1.4 * (pl.height / 2 - 8);
  px.fillStyle = css('--on'); px.globalAlpha = 0.16; arr.forEach((f, i) => { if (f.engaged && arr[i + 1]) px.fillRect(X(f.t), 0, X(arr[i + 1].t) - X(f.t) + 1, pl.height); }); px.globalAlpha = 1;
  px.strokeStyle = css('--line'); px.lineWidth = 1; px.beginPath(); px.moveTo(0, pl.height / 2); px.lineTo(pl.width, pl.height / 2); px.stroke();
  px.strokeStyle = css('--signal'); px.lineWidth = 2.5; px.beginPath(); let on = false;
  for (const f of arr) { const v = vert(f); if (v == null) { on = false; continue; } const x = X(f.t), y = Y(v); on ? px.lineTo(x, y) : px.moveTo(x, y); on = true; } px.stroke();
}
function meters(f) {
  const lim = cal, setBar = (b, l, v, max, limit) => { $(b).style.width = Math.min(100, Math.max(0, v / max * 100)) + '%'; $(l).style.left = limit == null ? '-10px' : Math.min(100, limit / max * 100) + '%'; };
  if (mode === 'gun') {
    $('lab1').textContent = 'Other fingers curled (lower = more curled)'; $('lab2').textContent = 'How far you are pointing';
    if (f.gcurl == null) { $('mC').textContent = $('mG').textContent = '–'; return; }
    if (f.gprob != null) { $('lab1').textContent = 'Finger-gun match (needs 50% to start)'; setBar('bC', 'lC', f.gprob, 1, 0.5); $('mC').textContent = Math.round(f.gprob * 100) + '%'; }
    else { setBar('bC', 'lC', f.gcurl, 2.2, lim.gcurl); $('mC').textContent = f.gcurl.toFixed(2); }
    const g = f.gdev, named = g && typeof g[0] === 'string', frac = named ? g[1] : 0;
    setBar('bG', 'lG', frac, 1.5, lim.gdead); $('mG').textContent = !g ? 'no finger gun' : !named ? 'finish setup first' : frac < lim.gdead ? 'straight ahead' : `${g[0]} ${Math.round(frac * 100)}%`;
  } else if (mode === 'pinch') {
    $('lab1').textContent = 'Pinch (lower = closed)'; $('lab2').textContent = 'Up / down from where you pinched';
    if (f.pinch == null) { $('mC').textContent = $('mG').textContent = '–'; return; }
    setBar('bC', 'lC', f.pinch, 1.5, lim.pinch_on); $('mC').textContent = f.pinch.toFixed(2);
    const j = f.joy == null ? 0 : f.joy; setBar('bG', 'lG', Math.abs(j), 1.2, lim.jdead); $('mG').textContent = f.joy == null ? 'not pinching' : (j < 0 ? 'up ' : 'down ') + Math.abs(j).toFixed(2);
  } else {
    $('lab1').textContent = 'Fist (lower = more curled)'; $('lab2').textContent = 'Thumb to finger gap';
    if (f.curl == null) { $('mC').textContent = $('mG').textContent = '–'; return; }
    setBar('bC', 'lC', f.curl, 2.2, lim.curl); $('mC').textContent = f.curl.toFixed(2); setBar('bG', 'lG', f.gap, 1.2, lim.contact); $('mG').textContent = f.gap.toFixed(2);
  }
}

// ---------- status ----------
function status(f) {
  const tog = cal.toggle_s || 4, pill = $('statePill');
  let txt, cls;
  if (!f.setup_done) { txt = 'Needs setup'; cls = 'bad'; }
  else if (f.hold > 0.3) { txt = (f.enabled ? 'Turning off… ' : 'Turning on… ') + Math.max(0, tog - f.hold).toFixed(1) + ' s'; cls = f.enabled ? 'on' : 'off'; }
  else { txt = f.enabled ? 'ON' : 'OFF · hold your palm up ' + tog + ' s'; cls = f.enabled ? 'on' : 'off'; }
  pill.textContent = txt; pill.className = 'pill ' + cls;
  $('eng').textContent = f.engaged ? 'scrolling' : 'not scrolling'; $('eng').className = 'pill' + (f.engaged ? ' on' : '');
  const hs = f.hands || [];
  $('trk').textContent = hs.length ? 'Following your ' + (f.track || '').toLowerCase() + '-labelled hand' + (hs.length > 1 ? ' · other hand ignored' : '') : 'No hand in view';
  $('perf').textContent = f.fps ? `${f.fps} fps · ${f.cam || ''}` : '';
  if (f.version) $('ver').textContent = 'Studio · v' + f.version;
  const stale = Date.now() - lastSeen > 800;
  const m = f.dark ? 'The camera is sending a black picture. See Help › “The picture is black”.' : stale ? 'The camera paused. It reconnects by itself; if it keeps happening, connect the iPhone with a cable.' : f.access === false ? 'macOS is blocking scrolling. See Help › “It sees my hand but nothing scrolls”.' : '';
  $('camMsg').hidden = !m; $('camMsg').textContent = m;
}

// ---------- use & settings ----------
const SLIDERS = ['gain', 'gdead', 'jdead', 'deadzone', 'momentum', 'ratchet', 'toggle_s'];
function syncSettings() {
  if (synced || cal.gain == null) return; synced = true;
  for (const k of SLIDERS) { $(k).value = cal[k]; $(k + 'V').textContent = cal[k]; }
  $('invert').checked = !!cal.invert; $('hscroll').checked = cal.hscroll !== false;
  document.querySelectorAll('label[data-mode]').forEach(l => l.hidden = l.dataset.mode !== mode);
  document.querySelectorAll('[data-setmode]').forEach(b => { const on = b.dataset.setmode === mode; b.classList.toggle('solid', on); b.classList.toggle('quiet', !on); b.setAttribute('aria-pressed', String(on)); });
  $('modeNote').textContent = MODE_NOTE[mode];
  $('cheat').innerHTML = [...CHEAT[mode], ['Palm up to the camera, fingers spread, still, ' + (cal.toggle_s || 4) + ' s', 'Turns PointScroll on or off. A resting hand does not count.']].map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('');
}
for (const k of SLIDERS) { $(k).oninput = e => $(k + 'V').textContent = e.target.value; $(k).onchange = async e => { await post('/cal', { [k]: parseFloat(e.target.value) }); synced = false; }; }
$('invert').onchange = e => post('/cal', { invert: e.target.checked }); $('hscroll').onchange = e => post('/cal', { hscroll: e.target.checked });
document.querySelectorAll('[data-setmode]').forEach(b => b.onclick = async () => { await post('/cal', { mode: b.dataset.setmode }); applyMode(b.dataset.setmode, true); });
$('rerun').onclick = () => { results = {}; setTab('guide'); goto(0); };
function applyMode(m, fresh) {
  mode = GUIDES[m] ? m : 'gun'; steps = GUIDES[mode]; results = {}; hist = []; synced = false;
  step = fresh ? 0 : Math.min(store.get('step-' + mode, 0), steps.length - 1);
  render();
}
async function listRecs() {
  let r = []; try { r = await (await fetch('/recordings')).json(); } catch {}
  $('recs').innerHTML = r.length ? r.map(x => `<tr><td>${x.label}</td><td>${x.at || ''}</td><td>${x.frames} frames</td><td><button class="btn quiet" data-play="${x.name}">Play</button></td></tr>`).join('') : '<tr><td class="note">No recordings.</td></tr>';
  $('clearRecs').disabled = !r.length;
}
$('recs').addEventListener('click', e => { const b = e.target.closest('[data-play]'); if (b) play(b.dataset.play); });
$('clearRecs').onclick = async () => {
  const b = $('clearRecs');
  if (b.dataset.sure !== '1') { b.dataset.sure = '1'; b.textContent = 'Click again to delete them all'; setTimeout(() => { b.dataset.sure = ''; b.textContent = 'Delete all recordings'; }, 4000); return; }
  b.dataset.sure = ''; b.textContent = 'Delete all recordings'; await post('/recordings/clear'); listRecs();
};
async function play(name) {
  let d; try { d = await (await fetch('/recordings/' + name)).json(); } catch { return; }
  if (!d.frames.length) return; view = 'replay'; $('liveBtn').hidden = false;
  const fr = d.frames, st = performance.now(), t0 = fr[0].t; let i = 0; plot(fr);
  (function stepf() {
    if (view !== 'replay') return; const el = (performance.now() - st) / 1000;
    while (i < fr.length - 1 && fr[i + 1].t - t0 <= el) i++;
    if (fr[i].img) $('cam').src = '/rec-img/' + fr[i].img; drawHand(fr[i]);
    if (i < fr.length - 1) requestAnimationFrame(stepf); else setTimeout(() => { if (view === 'replay') play(name); }, 900);
  })();
}
$('liveBtn').onclick = () => { view = 'live'; $('liveBtn').hidden = true; camN = -1; };

// ---------- main loop ----------
async function tick() {
  try {
    const f = await (await fetch('/state')).json();
    if (f.t !== lastT) { lastT = f.t; lastSeen = Date.now(); }
    S = f; cal = f.cal || cal;
    if (!online) { online = true; $('offline').hidden = true; $('main').hidden = false; }
    if (!booted && f.mode) { booted = true; applyMode(f.mode, false); if (f.setup_done && step === 0) setTab('use'); }
    if (f.mode && f.mode !== mode) applyMode(f.mode, true);
    if (view === 'live') { hist.push(f); while (hist.length && hist[0].t < f.t - 10) hist.shift(); if (document.querySelector('details.more').open) { drawHand(f); plot(hist); meters(f); } }
    status(f); syncSettings(); liveGuide(f); overlayTick(f);
  } catch {
    if (online && Date.now() - lastSeen > 2500) { online = false; $('offline').hidden = false; $('main').hidden = true; $('statePill').textContent = 'Not running'; $('statePill').className = 'pill bad'; }
  }
  setTimeout(tick, 40);
}
render(); tick(); camLoop();
