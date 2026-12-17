'use strict';
/* 3D-Vorschau und simulierte Kameraansicht. Gezeichnet wird auf einem Canvas aus den Druckwegen der G-Code-Datei.
   Das Objekt wächst mit dem Fortschritt. Die Kameraansicht zeigt den Bauraum mit Druckkopf (Simulation),
   solange keine echte Kamera verbunden ist. */
const TAU = Math.PI * 2;
const EMPTY = { layers: [], closed: true, cx: 110, cy: 110, diag: 118, h: 50 };

/* Objekt zeichnen. frac = Anteil der fertigen Schichten (0..1). cam = Kameraprojektion (optional). */
function paint(cv, m, frac, hex, ang, cam) {
  const w = cv.width, h = cv.height, g = cv.getContext('2d');
  if (!cam) g.clearRect(0, 0, w, h);
  const H = m.h * 0.86, s = Math.min(w * 0.7 / m.diag, h * 0.78 / (m.diag * 0.5 + H)), ca = Math.cos(ang), sa = Math.sin(ang), ox = w / 2, oy = h / 2 + H * s / 2;
  const P = cam ? cam.P : (x, y, z) => { const u = x - m.cx, v = y - m.cy; return [ox + (u * ca - v * sa) * s, oy + (u * sa + v * ca) * s * 0.5 - z * s * 0.86]; };
  const dim = cam ? cam.dim : 1;
  if (h > 200 && !cam) {
    const G = Math.ceil(m.diag * 0.62 / 10) * 10; g.lineWidth = Math.max(1, h / 500); g.strokeStyle = '#20272B'; g.beginPath();
    for (let k = -G; k <= G; k += 10) { g.moveTo(...P(m.cx + k, m.cy - G, 0)); g.lineTo(...P(m.cx + k, m.cy + G, 0)); g.moveTo(...P(m.cx - G, m.cy + k, 0)); g.lineTo(...P(m.cx + G, m.cy + k, 0)); }
    g.stroke();
  }
  const rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) || 150), col = (f) => 'rgb(' + rgb.map((c) => Math.min(255, Math.round(c * f * dim))).join(',') + ')';
  const N = m.layers.length, n = Math.round(frac * N), lw = cam ? Math.max(1, m.h / Math.max(1, N) * cam.s * 1.25) : Math.max(1, m.h / Math.max(1, N) * s * 0.86 * 1.3);
  const trace = (l) => { g.beginPath(); l.loops.forEach((p) => { p.forEach(([x, y], i) => { const q = P(x, y, l.z); i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); }); if (m.closed) g.closePath(); }); };
  g.lineCap = 'round';
  for (let w0 = 0; w0 < n; w0++) {
    const i = cam && cam.flip ? n - 1 - w0 : w0, l = m.layers[i], top = i === n - 1;
    if (m.closed) { trace(l); g.fillStyle = col(top ? 0.98 : 0.5); g.fill('evenodd'); }
    const B = Array.from({ length: 8 }, () => []);  // Kanten nach Blickrichtung in 8 Helligkeitsstufen sortieren
    l.loops.forEach((p) => { const c = p.length - (m.closed ? 0 : 1); for (let j = 0; j < c; j++) { const a = p[j], b = p[(j + 1) % p.length], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1, nx = (dy * ca + dx * sa) / L, ny = (dy * sa - dx * ca) / L; B[Math.max(0, Math.min(7, Math.floor((0.5 + 0.5 * (nx * -0.55 + ny * 0.83)) * 8)))].push(a, b); } });
    g.lineWidth = lw;
    B.forEach((q, k) => { if (!q.length) return; g.beginPath(); for (let j = 0; j < q.length; j += 2) { g.moveTo(...P(q[j][0], q[j][1], l.z)); g.lineTo(...P(q[j + 1][0], q[j + 1][1], l.z)); } g.strokeStyle = col((0.34 + k * 0.095) * (i % 2 ? 0.9 : 1)); g.stroke(); });
  }
  if (n < N && !cam) { g.lineWidth = Math.max(1, h / 520); g.strokeStyle = 'rgba(190,205,213,0.17)'; const st = Math.max(2, Math.round(N / 16)); for (let i = N - 1; i >= n; i -= st) { trace(m.layers[i]); g.stroke(); } }  // noch nicht gedruckte Schichten als Gitter
  return { P, n };
}

/* ───── Kameraansicht: Bauraum mit Druckkopf ───── */
function box(g, P, x0, x1, y0, y1, z0, z1, c, dim) {
  const sh = (f) => 'rgb(' + c.map((v) => Math.round(v * f * dim)).join(',') + ')', face = (pts, f) => { g.beginPath(); pts.forEach((p, i) => { const q = P(...p); i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); }); g.closePath(); g.fillStyle = sh(f); g.fill(); };
  face([[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1]], 0.55); face([[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]], 0.78); face([[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], 1);
}
function camBase(w, h, m, res, frac) {
  const a = 0.3, ca = Math.cos(a), sa = Math.sin(a), R = Math.max(62, m.diag * 0.62), hh = Math.max(50, m.h), s = Math.min(w / (R * 3.1), h / (R * 1.05 + hh * (res ? 1.5 : 1.25) + 34)), ox = w / 2, oy = h * (res ? 0.84 : 0.8);
  return { s, dim: 1, R, hh, flip: res, P: (x, y, z) => { const u = x - m.cx, v = y - m.cy; return [ox + (u * ca - v * sa) * s, oy + (u * sa + v * ca) * s * 0.36 - z * s * 0.93]; } };
}
function camBack(g, w, h, c, m, res) {
  const { P, R } = c, bg = g.createLinearGradient(0, 0, 0, h); bg.addColorStop(0, 'rgb(88,94,98)'); bg.addColorStop(0.55, 'rgb(50,54,57)'); bg.addColorStop(1, 'rgb(20,22,24)'); g.fillStyle = bg; g.fillRect(0, 0, w, h);
  const X = m.cx, Y = m.cy, Z = c.hh * 3;
  if (res) { box(g, P, X - 13, X + 13, Y - R - 16, Y - R, 0, Z, [128, 134, 138], 1); box(g, P, X - R * 1.25, X + R * 1.25, Y - R, Y + R, -16, 0, [62, 66, 70], 1); box(g, P, X - R, X + R, Y - R * 0.8, Y + R * 0.8, 0, 8, [104, 110, 114], 1); box(g, P, X - R * 0.92, X + R * 0.92, Y - R * 0.72, Y + R * 0.72, 7.6, 8, [44, 40, 52], 1); return; }
  const wall = (pts, f) => { g.beginPath(); pts.forEach((p, i) => { const q = P(...p); i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); }); g.closePath(); g.fillStyle = `rgb(${76 * f | 0},${81 * f | 0},${85 * f | 0})`; g.fill(); }, W = R * 1.5;
  wall([[X - W, Y - W, -20], [X + W, Y - W, -20], [X + W, Y - W, Z], [X - W, Y - W, Z]], 1); wall([[X - W, Y - W, -20], [X - W, Y + W, -20], [X - W, Y + W, Z], [X - W, Y - W, Z]], 0.72); wall([[X - W, Y - W, -20], [X + W, Y - W, -20], [X + W, Y + W * 2, -20], [X - W, Y + W * 2, -20]], 0.36);
  [[-W * 0.9, 5], [W * 0.82, 5]].forEach(([x, t]) => box(g, P, X + x, X + x + t, Y - W + 3, Y - W + 8, -20, Z, [150, 156, 160], 1));
  box(g, P, X - R, X + R, Y - R, Y + R, -7, -2.5, [82, 86, 90], 1); box(g, P, X - R, X + R, Y - R, Y + R, -2.5, 0, [52, 50, 46], 1);
  g.strokeStyle = 'rgba(255,255,255,0.07)'; g.lineWidth = Math.max(1, h / 480); g.beginPath(); for (let k = -4; k <= 4; k++) { const d = k * R / 5; g.moveTo(...P(X + d, Y - R * 0.92, 0)); g.lineTo(...P(X + d, Y + R * 0.92, 0)); g.moveTo(...P(X - R * 0.92, Y + d, 0)); g.lineTo(...P(X + R * 0.92, Y + d, 0)); } g.stroke();
}
function camHead(g, c, m, x, y, z) {
  const { P, R } = c, k = R / 62, W = R * 1.42, q = P(x, y, z);
  box(g, P, m.cx - W, m.cx + W, y - 15 * k, y - 10 * k, z + 17 * k, z + 23 * k, [142, 148, 152], 1);  // Querträger
  const a = P(x - 2.6 * k, y, z + 6 * k), b = P(x + 2.6 * k, y, z + 6 * k); g.beginPath(); g.moveTo(q[0] - c.s * 0.6, q[1]); g.lineTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.lineTo(q[0] + c.s * 0.6, q[1]); g.closePath(); g.fillStyle = 'rgb(200,158,82)'; g.fill();  // Düse
  box(g, P, x - 6 * k, x + 6 * k, y - 6 * k, y + 5 * k, z + 6 * k, z + 11 * k, [96, 100, 104], 1); box(g, P, x - 12 * k, x + 12 * k, y - 11 * k, y + 9 * k, z + 11 * k, z + 38 * k, [66, 70, 74], 1);
}
function camFinish(g, w, h) {  // Vignette und Zeitstempel wie bei einer echten Kamera
  const v = g.createRadialGradient(w / 2, h * 0.5, h * 0.35, w / 2, h * 0.5, w * 0.68); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,0.6)'); g.fillStyle = v; g.fillRect(0, 0, w, h);
  const r = Math.min(2, window.devicePixelRatio || 1), t = new Date().toLocaleString('de-AT', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  g.font = `500 ${13 * r}px system-ui, sans-serif`; g.textBaseline = 'top'; g.fillStyle = 'rgba(0,0,0,0.55)'; g.fillRect(10 * r, 10 * r, g.measureText(t).width + 16 * r, 25 * r); g.fillStyle = '#fff'; g.fillText(t, 18 * r, 16 * r);
}
const note = (g, w, h, text) => { g.fillStyle = 'rgba(154,164,173,0.95)'; g.font = `${Math.round(Math.max(12, h / 24))}px system-ui, sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, w / 2, h / 2); g.textAlign = 'start'; };

/* Eine Zeichenfläche (Canvas) bedienen. o: {model, frac, color, ang, look, printing, resin, fid, msg} */
function drawCanvas(el, o, t) {
  const r = Math.min(2, window.devicePixelRatio || 1), w = Math.round(el.clientWidth * r), h = Math.round(el.clientHeight * r);
  if (!w || !h) return;
  const mo = o.model || EMPTY, N = mo.layers.length, n = Math.round(o.frac * N);
  if (o.look === 'cam') {
    const sig = ['cam', w, h, o.fid, n, o.resin].join(), c = el._off || (el._off = { c: document.createElement('canvas') });
    if (c.sig !== sig) {
      c.c.width = w; c.c.height = h; const g = c.c.getContext('2d'), cam = c.cam = camBase(w, h, mo, o.resin, n / Math.max(1, N));
      camBack(g, w, h, cam, mo, o.resin);
      if (!o.resin && o.model && n) {
        const a = mo.diag * 0.5, q = cam.P(mo.cx, mo.cy + a * 0.2, 0); g.save(); g.translate(q[0], q[1]); g.scale(1, 0.38);
        const sh = g.createRadialGradient(0, 0, a * cam.s * 0.5, 0, 0, a * cam.s * 1.15); sh.addColorStop(0, 'rgba(0,0,0,0.55)'); sh.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = sh; g.beginPath(); g.arc(0, 0, a * cam.s * 1.15, 0, TAU); g.fill(); g.restore();
        paint(c.c, mo, n / N, o.color, 0.3, cam);
      }
      c.sig = sig; if (el.width !== w || el.height !== h) { el.width = w; el.height = h; }
    }
    const g = el.getContext('2d'), cam = c.cam; g.drawImage(c.c, 0, 0);
    if (!o.resin) {  // Druckkopf fährt auf dem Weg der aktuellen Schicht
      let x = mo.cx - cam.R * 0.8, y = mo.cy - cam.R * 0.8, z = n ? mo.layers[n - 1].z + 12 : 30;
      if (o.printing && N && o.model) { const l = mo.layers[Math.max(0, n - 1)], lp = l.loops[Math.floor(t / 3400) % l.loops.length], u = ((t % 3400) / 3400) * (lp.length - 1), i = Math.floor(u), a = lp[i], b = lp[Math.min(lp.length - 1, i + 1)]; x = a[0] + (b[0] - a[0]) * (u - i); y = a[1] + (b[1] - a[1]) * (u - i); z = l.z; }
      camHead(g, cam, mo, x, y, z);
    }
    camFinish(g, w, h);
    return;
  }
  // 3D-Vorschau: Objekt vorab auf eine versteckte Fläche zeichnen und nur bei Änderung neu berechnen
  const sig = ['3d', w, h, o.fid, n, o.ang, o.color].join(), c = el._off || (el._off = { c: document.createElement('canvas') });
  if (c.sig !== sig) { c.c.width = w; c.c.height = h; c.r = paint(c.c, mo, o.frac, o.color, o.ang); c.sig = sig; if (el.width !== w || el.height !== h) { el.width = w; el.height = h; } }
  const g = el.getContext('2d'); g.clearRect(0, 0, w, h); g.drawImage(c.c, 0, 0);
  if (o.msg) note(g, w, h, o.msg);
  if (o.printing && c.r && o.model && N) {  // Düse als kleines Symbol auf der aktuellen Schicht
    const l = mo.layers[Math.min(N - 1, Math.max(0, c.r.n - 1))], lp = l.loops[Math.floor(t / 2600) % l.loops.length], u = ((t % 2600) / 2600) * (lp.length - 1), i = Math.floor(u), a = lp[i], b = lp[Math.min(lp.length - 1, i + 1)], q = c.r.P(a[0] + (b[0] - a[0]) * (u - i), a[1] + (b[1] - a[1]) * (u - i), l.z), z = h / 270;
    g.fillStyle = '#E9EDEF'; g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(q[0] - 5 * z, q[1] - 8 * z); g.lineTo(q[0] - 5 * z, q[1] - 17 * z); g.lineTo(q[0] + 5 * z, q[1] - 17 * z); g.lineTo(q[0] + 5 * z, q[1] - 8 * z); g.closePath(); g.fill(); g.strokeStyle = '#0C0F11'; g.lineWidth = z; g.stroke();
  }
}
