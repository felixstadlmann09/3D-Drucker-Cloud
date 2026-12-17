'use strict';
/* Drucker-Cloud Oberfläche. Kein Build-Schritt, keine externen Dateien. Alle Texte deutsch. */
const $ = (s, r = document) => r.querySelector(s);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const S = { me: null, view: 'home', pid: null, d: {}, q: '', filter: 'all', cf: 'all', info: null, look: 'cam', ang: 0.62, scrub: null, camFail: {} };
const ROLE = { admin: 'Admin', operator: 'Bediener', viewer: 'Nur ansehen' };
const VIEW_OK = new Set(['close', 'go', 'printer', 'filter', 'search', 'look', 'live', 'scrub', 'rot', 'copy', 'newjob', 'me_pw']);
const BUSY = ['printing', 'heating', 'paused'];
const STATUS = { printing: ['Druckt', '#1E8E4E'], heating: ['Heizt auf', '#C25E00'], paused: ['Pausiert', '#D08700'], done: ['Fertig', '#0B5FD6'], cancelled: ['Abgebrochen', '#C93C37'], idle: ['Bereit', '#7A848E'], offline: ['Nicht erreichbar', '#C93C37'], error: ['Fehler', '#C93C37'], unknown: ['Ohne Live-Daten', '#7A848E'] };
const LINKS = [['Moonraker', 'Klipper (Moonraker)'], ['OctoPrint', 'OctoPrint'], ['PrusaLink', 'PrusaLink'], ['Datei', 'Nur Dateiweg (ohne Live-Daten)'], ['Duet', 'Duet (RepRapFirmware)'], ['Anycubic', 'Anycubic (alle Modelle, Dateiweg)'], ['Creality', 'Creality (Dateiweg)'], ['SDCP', 'Elegoo (Netzwerk, SDCP)'], ['Elegoo', 'Elegoo (Dateiweg)'], ['Simulator', 'Simulator (zum Ausprobieren)']];
const dur = (s) => { if (s == null) return 'unbekannt'; const m = Math.max(1, Math.round(s / 60)), h = Math.floor(m / 60); return h ? `${h} Std. ${m % 60} Min.` : `${m} Min.`; };
const unit = (x) => (x.kind === 'resin' ? ' ml' : ' g');
const tm = (t) => { if (!t) return '–'; const a = new Date(t * 1000), n = new Date(), z = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()), k = Math.round((z(a) - z(n)) / 864e5), c = a.toLocaleTimeString('de-AT', { hour: '2-digit', minute: '2-digit' }); return k === 0 ? c : k === 1 ? 'morgen, ' + c : k === -1 ? 'gestern, ' + c : a.toLocaleDateString('de-AT', { day: '2-digit', month: '2-digit' }) + ', ' + c; };
const dot = (c) => `<span class="dot" aria-hidden="true" style="background:${c}"></span>`;
const lvl = (l) => ({ red: '#C93C37', amber: '#D08700', green: '#1E8E4E' }[l]);
const pr = (id) => (S.d.printers || []).find((p) => p.id === +id);
const short = (id) => (pr(id) ? pr(id).short : 'Entfernt');
const nm = (n) => n.replace(/\.(gcode|gco|g|bgcode)$/i, '');

function toast(t, err) { const e = $('#toast'); e.innerHTML = `<div class="${err ? 'err' : ''}">${esc(t)}</div>`; clearTimeout(toast.t); toast.t = setTimeout(() => (e.innerHTML = ''), err ? 6000 : 3500); }

async function api(method, path, body, raw) {
  const o = { method, headers: {} };
  if (body instanceof FormData) o.body = body; else if (body !== undefined) { o.body = JSON.stringify(body); o.headers['Content-Type'] = 'application/json'; }
  let r;
  try { r = await fetch('/v1' + path, o); } catch (e) { throw new Error('Der Server antwortet nicht.'); }
  if (r.status === 401 && path !== '/login') { showLogin(); throw new Error('Bitte anmelden.'); }
  const j = r.headers.get('content-type')?.includes('json') ? await r.json() : null;
  if (!r.ok) throw new Error(typeof j?.detail === 'string' ? j.detail : j?.detail?.[0]?.msg ? 'Eingabe ungültig: ' + j.detail[0].msg : 'Fehler ' + r.status);
  return j;
}
const act = async (fn, ok) => { try { const r = await fn(); if (ok) toast(ok); await refresh(true); return r; } catch (e) { toast(e.message, true); } };

/* ───────── Anmeldung ───────── */
function showLogin() { $('#shell').hidden = true; $('#login').hidden = false; $('#nm').value = localStorage.getItem('dc_name') || 'admin'; $('#pw').focus(); }
$('#loginform').onsubmit = async (e) => {
  e.preventDefault();
  try { const nm = $('#nm').value.trim() || 'admin'; await api('POST', '/login', { name: nm, password: $('#pw').value }); localStorage.setItem('dc_name', nm); $('#pw').value = ''; $('#loginerr').textContent = ''; start(); } catch (x) { $('#loginerr').textContent = x.message; }
};
$('#logout').onclick = async () => { await api('POST', '/logout'); showLogin(); };

/* ───────── Daten laden und Seite zeichnen ───────── */
async function load() {
  const need = { printers: '/printers', overview: '/overview' };
  const v = S.view;
  if (v === 'files' || v === 'home') need.files = '/files';
  if (v === 'queue' || v === 'home') need.queue = '/queue';
  if (v === 'prod') { need.batches = '/batches'; need.files = '/files'; }
  if (!S.links) need.links = '/links';
  if (v === 'history') need.history = '/history';
  if (v === 'material') { need.materials = '/materials'; need.dryers = '/dryers'; need.scale = '/scale/last'; }
  if (v === 'care') { need.care = '/care'; need.parts = '/parts'; }
  if (v === 'slicer') need.slicer = '/slicer';
  if (v === 'system' && S.me && S.me.role === 'admin') { need.system = '/system'; need.users = '/users'; need.notify = '/notify'; }
  if (v === 'printer') { need.files = '/files'; need.temps = `/printers/${S.pid}/temps`; }
  const keys = Object.keys(need), res = await Promise.all(keys.map((k) => api('GET', need[k])));
  keys.forEach((k, i) => (S.d[k] = res[i]));
  if (S.d.links) { S.links = S.d.links.map((l) => [l.name, l.label + (l.plugin ? ' (Plugin)' : '')]); delete S.d.links; }
}
let lastHtml = '', lastKey = '';
async function refresh(force) {
  try { await load(); } catch (e) { if (e.message !== 'Bitte anmelden.') $('#main').dataset.err = e.message; return; }
  drawNav();
  const ae = document.activeElement;
  // Nicht neu zeichnen, solange jemand tippt oder einen Regler zieht, und nicht unter einem offenen Dialog.
  if (!force && ((ae && ae.closest('#main') && /INPUT|SELECT/.test(ae.tagName)) || !$('#modal').hidden)) return;
  draw();
}
function drawNav() {
  const d = S.d, items = [['home', 'Übersicht'], ['files', 'Dateien'], ['slicer', 'Slicer'], ['queue', 'Warteschlange'], ['prod', 'Produktion'], ['material', 'Material'], ['care', 'Wartung'], ['history', 'Verlauf']];
  const due = d.overview ? d.overview.due_care : 0, ql = d.overview ? d.overview.queue_len : 0;
  $('#nav').innerHTML = items.map(([v, l]) => `<button class="n ${S.view === v ? 'on' : ''}" data-a="go" data-v="${v}" ${S.view === v ? 'aria-current="page"' : ''}><span class="grow">${l}</span><span class="cnt">${(v === 'queue' ? ql : v === 'care' ? due : 0) || ''}</span></button>`).join('');
  $('#pnav').innerHTML = (d.printers || []).map((p) => { const st = STATUS[p.live.state] || STATUS.offline; return `<button class="n ${S.view === 'printer' && S.pid === p.id ? 'on' : ''}" data-a="printer" data-id="${p.id}">${dot(st[1])}<span class="grow">${esc(p.short)}</span><span class="cnt">${BUSY.includes(p.live.state) ? Math.floor(p.live.progress * 100) + ' %' : ''}</span></button>`; }).join('') +
    `<button class="n" data-a="padd"><span class="grow">+ Drucker hinzufügen</span></button>`;
  const adm = S.me && S.me.role === 'admin', fv = adm ? 'system' : 'account';
  $('#foot').innerHTML = S.me ? `<button class="n ${S.view === 'system' || S.view === 'account' ? 'on' : ''}" data-a="go" data-v="${fv}" aria-label="${adm ? 'Systemeinstellungen' : 'Mein Konto'}, angemeldet als ${esc(S.me.name)}"><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg><span class="grow" style="line-height:1.25">${esc(S.me.name)}<span class="mute" style="display:block;font-weight:400;font-size:13px">${ROLE[S.me.role]}${adm ? ' · System' : ''}</span></span></button>` : '';
  bind($('#nav')); bind($('#pnav')); bind($('#foot'));  // die Seitenleiste wird bei jedem Abruf neu gezeichnet, also neu verdrahten
}
const PAGES = { home: pgHome, printer: pgPrinter, files: pgFiles, slicer: pgSlicer, queue: pgQueue, prod: pgProd, material: pgMaterial, care: pgCare, history: pgHistory, system: pgSystem, account: pgAccount };
function draw() {
  const m = $('#main'); if (!S.d.printers) return;
  if (S.view === 'printer' && !pr(S.pid)) { S.view = 'home'; }
  const key = S.view + ':' + S.pid;
  const html = PAGES[S.view]();
  // Druckerseite: Kamerabereich bleibt stehen, damit der Videostrom nicht neu startet.
  if (S.view === 'printer' && key === lastKey && $('#live')) {
    const t = document.createElement('div'); t.innerHTML = html;
    const nl = $('#live', t); if (nl.innerHTML !== $('#live').innerHTML) $('#live').innerHTML = nl.innerHTML; bind($('#live')); return;
  }
  if (html === lastHtml && key === lastKey) return;
  const y = scrollY; m.innerHTML = html; lastHtml = html; lastKey = key; bind(m); scrollTo(0, y);
  if (S.view === 'printer') mountCam();
  paintAll(performance.now());  // sofort malen, damit die Flächen nicht kurz leer sind
}
function bind(root) {
  root.querySelectorAll('[data-a]').forEach((el) => { el.onclick = (e) => { const f = A[el.dataset.a]; if (f) { e.preventDefault(); if (S.me && S.me.role === 'viewer' && !VIEW_OK.has(el.dataset.a)) { toast('Dein Konto darf nur ansehen.', true); return; } f(el.dataset, el); } }; });
  root.querySelectorAll('[data-chg]').forEach((el) => { el.onchange = () => A[el.dataset.chg](el.dataset, el); });
  root.querySelectorAll('[data-inp]').forEach((el) => { el.oninput = () => A[el.dataset.inp](el.dataset, el); });
}
const head = (title, btns = '') => `<div class="head"><h1>${esc(title)}</h1><div class="row">${btns}</div></div>`;
const seg = (list, cur, a, extra = '') => `<div class="seg" role="group">${list.map(([v, l]) => `<button class="s ${String(cur) === String(v) ? 'on' : ''}" aria-pressed="${String(cur) === String(v)}" data-a="${a}" data-v="${esc(v)}" ${extra}>${esc(l)}</button>`).join('')}</div>`;

/* ───────── Seiten ───────── */
function actions(p) {
  const s = p.live.state, resin = p.kind === 'resin', b = [];
  if (s === 'printing' || s === 'heating') b.push(`<button class="b" data-a="pause" data-id="${p.id}">Pause</button>`);
  if (s === 'paused') b.push(`<button class="b p" data-a="resume" data-id="${p.id}">Fortsetzen</button>`);
  if (BUSY.includes(s)) b.push(`<button class="b d" data-a="cancel" data-id="${p.id}">Abbrechen</button>`);
  if (['done', 'cancelled', 'error'].includes(s)) b.push(`<button class="b p" data-a="clear" data-id="${p.id}">${resin ? 'Bauplatte ist leer' : 'Druckbett ist leer'}</button>`);
  if (s === 'idle') b.push(p.next ? `<button class="b p" data-a="startnext" data-id="${p.id}">${esc(nm(p.next.name))} starten</button>` : `<button class="b p" data-a="pickfile" data-id="${p.id}">Datei auswählen</button>`);
  return b.join('');
}
function sub(p) {
  const l = p.live, s = l.state;
  if (s === 'done') return p.kind === 'resin' ? 'Teil entnehmen, waschen und nachhärten' : 'Teil entnehmen, dann Druckbett freigeben';
  if (BUSY.includes(s)) return l.remaining != null ? 'noch ' + dur(l.remaining) : 'läuft';
  if (s === 'offline' || s === 'unknown') return l.message || '';
  return p.next ? 'Als Nächstes: ' + nm(p.next.name) : 'Warteschlange leer';
}
function pgHome() {
  const { printers, overview: o, queue = [] } = S.d;
  const cards = printers.map((p) => { const l = p.live, st = STATUS[l.state] || STATUS.offline, busy = BUSY.includes(l.state), pc = Math.floor((l.progress || 0) * 100);
    return `<section class="card" aria-label="${esc(p.name)}"><div class="ch" style="align-items:center"><span style="color:var(--ink);font-weight:600">${esc(p.name)}</span><span class="row"><span class="pill">${dot(st[1])}${st[0]}</span><button class="b q" data-a="printer" data-id="${p.id}">Steuern</button></span></div>
    <div style="position:relative"><canvas class="pv" data-kind="card" data-pid="${p.id}" role="img" aria-label="${S.look === 'cam' ? 'Simuliertes Kamerabild' : '3D-Vorschau'}: ${esc(l.file || 'leerer Drucker')}" style="display:block;width:100%;height:320px;background:#0C0F11"></canvas><div style="position:absolute;right:10px;top:10px">${lookSeg()}</div>${S.look === 'cam' ? '<span class="simtag">Simuliertes Kamerabild</span>' : ''}</div>
    <div class="bar"><i style="width:${busy || l.state === 'done' ? pc : 0}%"></i></div>
    <div class="pad col"><div class="row" style="justify-content:space-between;align-items:flex-end"><div style="min-width:0"><div style="font-weight:500;overflow-wrap:anywhere">${esc(l.file || 'Kein Auftrag geladen')}</div><div class="mute">${esc(sub(p))}</div></div><div style="font-size:24px;font-weight:600">${busy ? pc + ' %' : '–'}</div></div>
    <dl class="facts" style="margin:0">${p.kind === 'fdm' ? `<div><dt>Düse</dt><dd>${Math.round(l.nozzle || 0)} °C</dd></div>` : ''}<div><dt>${p.kind === 'fdm' ? 'Druckbett' : 'Resin'}</dt><dd>${Math.round(l.bed || 0)} °C</dd></div><div><dt>Schicht</dt><dd>${l.layers ? l.layer + ' / ' + l.layers : '–'}</dd></div><div><dt>Fertig um</dt><dd>${busy && l.remaining != null ? tm(Date.now() / 1000 + l.remaining) : '–'}</dd></div></dl>
    <div class="row">${actions(p)}</div></div></section>`; }).join('');
  const up = queue.flatMap((g) => g.items.map((i) => ({ ...i, printer: g.short }))).filter((i) => i.eta).sort((a, b) => a.eta - b.eta).slice(0, 5);
  return head('Übersicht', `<button class="b" data-a="padd">Drucker hinzufügen</button><button class="b p" data-a="newjob">Neuer Druck</button>`) +
    (printers.length ? `<div class="grid">${cards}</div>` : `<section class="card pad"><p style="margin:0">Noch kein Drucker angelegt. Klicke auf „Drucker hinzufügen“. Zum Ausprobieren gibt es die Verbindung „Simulator“.</p></section>`) +
    `<div class="flex"><section class="card" style="flex:1 1 300px"><h2>Zu erledigen</h2><div style="padding:4px 4px 8px">${o.todos.map((t) => `<button class="n" data-a="go" data-v="${t.go}" style="width:100%;padding:8px 12px;align-items:baseline">${dot(lvl(t.level))}<span><span style="display:block;color:var(--ink)">${esc(t.text)}</span><span class="mute">${esc(t.sub)}</span></span></button>`).join('') || '<p class="mute" style="margin:8px 12px">Nichts offen.</p>'}</div></section>
    <section class="card" style="flex:2 1 460px"><h2>Nächste Aufträge</h2><div class="sc"><table class="t" style="min-width:420px"><thead><tr><th>Datei</th><th>Drucker</th><th>Fertig etwa</th></tr></thead><tbody>${up.map((i) => `<tr><th>${esc(i.name)}</th><td>${esc(i.printer)}</td><td>${tm(i.eta)}</td></tr>`).join('')}</tbody></table></div>${up.length ? '' : '<p class="mute" style="margin:4px 16px 18px">Die Warteschlange ist leer.</p>'}</section>
    <section class="card" style="flex:1 1 300px"><h2>Letzte Ereignisse</h2><ul style="margin:0;padding:12px 16px;list-style:none;display:flex;flex-direction:column;gap:10px">${o.events.map((e) => `<li style="display:flex;gap:14px"><span class="mute">${new Date(e.at * 1000).toLocaleTimeString('de-AT', { hour: '2-digit', minute: '2-digit' })}</span><span style="overflow-wrap:anywhere">${esc(e.text)}</span></li>`).join('') || '<li class="mute">Noch nichts passiert.</li>'}</ul></section></div>`;
}
function chart(p) {
  const pts = (S.d.temps || []).filter((t) => t[0] > Date.now() / 1000 - 1200), top = p.kind === 'fdm' ? 300 : 60, t0 = Date.now() / 1000 - 1200;
  const line = (k) => pts.map((t) => `${((t[0] - t0) / 2).toFixed(1)},${(184 - t[k] * 178 / top).toFixed(1)}`).join(' ');
  return `<div style="display:flex;gap:10px"><div aria-hidden="true" style="height:190px;display:flex;flex-direction:column;justify-content:space-between;text-align:right;font-size:13px;line-height:1;color:var(--mute)"><span>${top}°</span><span>${Math.round(top * 2 / 3)}°</span><span>${Math.round(top / 3)}°</span><span>0°</span></div>
  <svg role="img" aria-label="Temperaturen der letzten 20 Minuten" viewBox="0 0 600 190" preserveAspectRatio="none" style="flex:1;min-width:0;height:190px;overflow:visible"><path d="M0 6H600M0 65.3H600M0 124.6H600M0 184H600" stroke="#E1E5EA" vector-effect="non-scaling-stroke"/>${p.kind === 'fdm' ? `<polyline points="${line(1)}" fill="none" stroke="#D9480F" stroke-width="2" vector-effect="non-scaling-stroke"/>` : ''}<polyline points="${line(2)}" fill="none" stroke="#2E7DD7" stroke-width="2" vector-effect="non-scaling-stroke"/></svg></div>
  <div style="display:flex;justify-content:space-between;margin:8px 0 0 42px;font-size:13px;color:var(--mute)"><span>vor 20 Min.</span><span>jetzt</span></div>`;
}
function pgPrinter() {
  const p = pr(S.pid), l = p.live, st = STATUS[l.state] || STATUS.offline, busy = BUSY.includes(l.state), pc = Math.floor((l.progress || 0) * 100), fdm = p.kind === 'fdm';
  const tc = (key, label, cur, tgt, max) => `<div class="row"><span style="flex:1">${label}</span><button class="b" aria-label="${label} 5 Grad kälter" data-a="temp" data-id="${p.id}" data-k="${key}" data-t="${Math.max(0, (tgt || 0) - 5 < 25 ? 0 : tgt - 5)}">−</button><span style="width:90px;text-align:center;font-weight:500">${tgt ? Math.round(tgt) + ' °C' : 'Aus'} <span class="mute">(${Math.round(cur)})</span></span><button class="b" aria-label="${label} 5 Grad wärmer" data-a="temp" data-id="${p.id}" data-k="${key}" data-t="${Math.min(max, (tgt || (key === 'nozzle' ? 195 : fdm ? 55 : 25)) + 5)}">+</button></div>`;
  const live = `<div id="live"><div class="flex" style="align-items:stretch;margin-bottom:20px">
  <section class="card pad col" style="flex:3 1 320px;gap:20px"><div><span class="row" style="gap:8px">${dot(st[1])}${st[0]}</span><div class="big" style="margin-top:10px">${busy || l.state === 'done' ? pc + ' %' : '–'}</div><div style="margin-top:12px;font-weight:500;overflow-wrap:anywhere">${esc(l.file || 'Kein Auftrag geladen')}</div><div class="mute">${esc(sub(p))}</div></div>
  <div class="bar" style="border-radius:2px"><i style="width:${pc}%"></i></div>
  <dl class="facts" style="margin:0;grid-template-columns:repeat(2,minmax(0,1fr))"><div><dt>Druckt seit</dt><dd>${busy && p.started ? tm(p.started) : '–'}</dd></div><div><dt>Noch</dt><dd>${busy && l.remaining != null ? dur(l.remaining) : '–'}</dd></div><div><dt>Fertig voraussichtlich</dt><dd>${busy && l.remaining != null ? tm(Date.now() / 1000 + l.remaining) : '–'}</dd></div><div><dt>Schicht</dt><dd>${l.layers ? l.layer + ' / ' + l.layers : '–'}</dd></div><div><dt>Eingelegt</dt><dd>${p.materials.map((m) => esc(m.material + ' ' + m.color_name)).join(', ') || 'Nichts zugewiesen'}</dd></div><div><dt>Druckstunden</dt><dd>${Math.round(p.hours * 10) / 10} Std.</dd></div></dl>
  <div class="row" style="margin-top:auto">${actions(p)}<button class="b q" data-a="pedit" data-id="${p.id}">Bearbeiten</button></div></section>
  <section class="card pad col" style="flex:3 1 320px"><h2 style="margin:-16px -16px 0;padding:12px 16px;font-size:14px;font-weight:600;border-bottom:1px solid #E1E5EA">Einstellungen</h2>
  ${l.state === 'offline' || l.state === 'unknown' ? `<p class="warn" style="margin:0">${esc(l.message || 'Keine Verbindung.')}</p>` : ''}
  ${fdm ? tc('nozzle', 'Düse', l.nozzle, l.nozzle_target, 300) : ''}${tc('bed', fdm ? 'Druckbett' : 'Resin', l.bed, l.bed_target, fdm ? 120 : 40)}
  ${fdm ? `<div><div class="row" style="justify-content:space-between"><label for="spd">Druckgeschwindigkeit</label><b>${l.speed} %</b></div><input id="spd" type="range" min="50" max="150" step="5" value="${l.speed}" data-chg="speed" data-id="${p.id}"></div><div><div class="row" style="justify-content:space-between"><label for="fan">Bauteillüfter</label><b>${l.fan} %</b></div><input id="fan" type="range" min="0" max="100" step="5" value="${l.fan}" data-chg="fan" data-id="${p.id}"></div>` : ''}</section></div>
  <section class="card"><h2>Temperaturverlauf<span>${fdm ? `<span style="color:#D9480F">■</span> Düse ${Math.round(l.nozzle || 0)} °C &nbsp;` : ''}<span style="color:#2E7DD7">■</span> ${fdm ? 'Druckbett' : 'Resin'} ${Math.round(l.bed || 0)} °C</span></h2><div class="pad">${chart(p)}</div></section></div>`;
  const cam = `<section class="card" style="overflow:hidden"><div id="camwrap"></div></section>`;
  return head(p.name, `<button class="b p" data-a="newjob" data-id="${p.id}">Neuer Druck</button>`) + `<div style="display:flex;flex-direction:column;gap:20px">${cam}${live}</div>`;
}
function pgFiles() {
  const fs = S.d.files.filter((f) => (S.filter === 'all' || String(f.printer_id) === S.filter || !f.printer_id) && f.name.toLowerCase().includes(S.q.toLowerCase()));
  return head('Dateien', `<label class="b" style="flex-direction:row;align-items:center;position:relative;cursor:pointer">Datei hochladen<input type="file" multiple accept=".gcode,.gco,.g,.bgcode,.ctb,.goo,.pwmx,.pwma,.pwms,.pws,.photon,.cbddlp,.sl1,.cws,.phz" data-chg="upload" style="position:absolute;inset:0;opacity:0;cursor:pointer;width:100%"></label>`) +
    `<div class="row"><input type="search" class="f" aria-label="Dateien durchsuchen" placeholder="Dateien durchsuchen" value="${esc(S.q)}" data-chg="search" style="flex:1 1 240px;min-height:48px;width:auto">${seg([['all', 'Alle'], ...S.d.printers.map((p) => [String(p.id), p.short])], S.filter, 'filter')}</div>
    <section class="card"><div class="sc"><table class="t" style="min-width:820px"><thead><tr><th style="width:34%">Datei</th><th>Vorbereitet für</th><th>Material</th><th>Druckzeit</th><th style="width:300px">Aktion</th></tr></thead><tbody>${fs.map((f, i) => `<tr><th><div class="row" style="flex-wrap:nowrap;gap:14px">${i < 12 && f.kind === 'fdm' ? `<canvas class="pv" data-kind="file" data-fid="${f.id}" aria-hidden="true" style="flex:none;width:72px;height:56px;border-radius:2px;background:#0C0F11"></canvas>` : '<span style="flex:none;width:72px"></span>'}<div style="min-width:0;overflow-wrap:anywhere">${esc(f.name)}<div class="mute" style="font-weight:400">${f.layers ? f.layers + ' Schichten' : ''}${f.grams ? ', ' + Math.round(f.grams) + unit(f) : ''}${!f.secs && f.kind === 'resin' ? 'Zeit und Menge nicht aus Resin-Datei lesbar' : ''}</div></div></div></th><td>${f.printer ? esc(f.printer) : '<span class="mute">Nicht erkannt</span>'}</td><td><span class="row" style="gap:8px;flex-wrap:nowrap"><i class="dot" style="width:12px;height:12px;background:${esc(f.color)}"></i>${esc(f.material || (f.kind === 'resin' ? 'Resin' : 'unbekannt'))}</span></td><td>${dur(f.secs)}</td><td><div class="row" style="gap:6px"><button class="b" data-a="print" data-id="${f.id}" aria-label="${esc(f.name)} drucken">Drucken</button><a class="b" style="display:inline-flex;align-items:center;text-decoration:none" href="/v1/files/${f.id}/download" aria-label="${esc(f.name)} herunterladen">Laden</a><button class="b q d" data-a="fdel" data-id="${f.id}" aria-label="${esc(f.name)} löschen">Löschen</button></div></td></tr>`).join('')}</tbody></table></div>${fs.length ? '' : '<p class="mute" style="margin:0;padding:18px 16px">Keine Datei gefunden.</p>'}</section>`;
}
function copy(v) { try { navigator.clipboard.writeText(v).then(() => toast('Kopiert')); } catch (e) { toast('Bitte von Hand kopieren.', true); } }
function pgSlicer() {
  const i = S.d.slicer, base = i.base_url;
  const rows = [['Cloud-Slicer', 'im Browser', i.cloud_slicer ? 'Im Browser' : 'Noch nicht eingerichtet', 'OrcaSlicer ohne Fenster auf dem Server (Etappe 7). Bis dahin: auf dem Computer slicen und Datei hochladen oder direkt senden.'], ['OrcaSlicer', 'Programm auf dem Computer', 'Direkt senden', 'Hosttyp „OctoPrint“, Adresse und API-Schlüssel von oben eintragen. Nach „Hochladen“ liegt die Datei unter „Dateien“.'], ['PrusaSlicer, SuperSlicer, Cura', 'Programme auf dem Computer', 'Direkt senden', 'Wie OrcaSlicer: Hosttyp „OctoPrint“.'], ['Creality Print, Anycubic Slicer Next, Elegoo Slicer', 'bauen auf OrcaSlicer auf', 'Datei hochladen', 'G-Code speichern und unter „Dateien“ hochladen. Direktes Senden gibt es dort nur an Drucker der eigenen Marke.'], ['ChituBox, Lychee Slicer, Photon Workshop', 'für Resin-Drucker', 'Datei hochladen', 'Resin-Datei (.ctb, .goo, .pwmx …) speichern und hochladen. Der Cloud-Slicer ist nur für Filament.'], ['Bambu Studio', 'für Bambu-Lab-Drucker', 'Nicht unterstützt', 'Bambu-Lab-Drucker sind derzeit gesperrt. Eventuell kommt später eine Anbindung, möglicherweise mit monatlicher Lizenz.']];
  const sys = [['Klipper', 'über Moonraker', 'Direkt', 'Gilt für Creality K1 Max (mit Root), Voron, Elegoo-Klipper-Modelle. In der Cloud „Klipper (Moonraker)“ wählen und die Adresse eintragen.'], ['OctoPrint', 'REST-Schnittstelle', 'Direkt', 'Adresse und API-Schlüssel des OctoPrint-Servers eintragen.'], ['PrusaLink', 'Prusa-Drucker', 'Direkt', 'Nach der Dokumentation gebaut, noch nicht an einem echten Prusa getestet.'], ['Anycubic (alle Modelle)', 'je nach Modell', 'Je nach Modell', 'Kobra 2 Pro, Kobra 3, 3 Max, 3 V2, S1, S1 Max: mit der Community-Firmware Rinkhals bieten sie Moonraker an, dann „Klipper (Moonraker)“ wählen. Marlin-Modelle (Vyper, Mega, i3 Mega, Kobra 1/Neo): OctoPrint auf einem Raspberry Pi davor setzen, dann „OctoPrint“ wählen. Photon (Resin) und alles andere: „Anycubic (alle Modelle, Dateiweg)“. Noch an keinem Anycubic getestet.'], ['Duet / RepRapFirmware', 'HTTP-Schnittstelle', 'Direkt', 'Verbindungsart „Duet (RepRapFirmware)“, Adresse eintragen, Passwort nur falls am Duet gesetzt. Nach der Dokumentation gebaut, nur gegen nachgebauten Duet getestet.'], ['Elegoo Centauri Carbon (SDCP)', 'WebSocket, Port 3030', 'Direkt', 'Verbindungsart „Elegoo (Netzwerk, SDCP)“ wählen und die Adresse eintragen. Nach der Spezifikation gebaut, noch nicht an einem echten Elegoo getestet. Temperatur, Lüfter und Tempo lassen sich darüber nicht setzen.'], ['Elegoo Neptune 4 (Klipper)', 'über Moonraker', 'Direkt', '„Klipper (Moonraker)“ wählen. Noch nicht an einem echten Neptune 4 getestet.'], ['Creality, Elegoo (andere)', 'je nach Modell', 'Je nach Modell', 'Klipper-Modelle über Moonraker, alles andere über den Dateiweg.'], ['Bambu Lab', 'alle Modelle', 'Nicht unterstützt', 'Derzeit gesperrt. Beim Hinzufügen kommt eine Meldung. Eventuell später, möglicherweise mit monatlicher Lizenz.']];
  const tbl = (r) => `<div class="sc"><table class="t" style="min-width:720px"><tbody>${r.map(([n, s, w, h]) => `<tr><th style="width:26%">${esc(n)}<div class="mute" style="font-weight:400">${esc(s)}</div></th><td style="width:16%"><span class="pill" ${w === 'Nicht unterstützt' ? 'style="background:#FBE9E7;color:#8C1D18"' : ''}>${esc(w)}</span></td><td>${esc(h)}</td></tr>`).join('')}</tbody></table></div>`;
  return head('Slicer') + `<section class="card"><h2>Slicer verbinden</h2><div class="pad col"><p style="margin:0">Trage in OrcaSlicer, PrusaSlicer oder Cura bei „Physischer Drucker“ den Hosttyp <b>OctoPrint</b> ein, dazu:</p>
  <div class="fields"><div><div class="k">Adresse (Hostname)</div><div class="row"><code>${esc(base)}</code><button class="b" data-a="copy" data-v="${esc(base)}">Kopieren</button></div></div><div><div class="k">API-Schlüssel</div><div class="row"><code>${esc(i.api_key)}</code><button class="b" data-a="copy" data-v="${esc(i.api_key)}">Kopieren</button></div></div></div>
  <p class="mute" style="margin:0">Gesendete Dateien erscheinen unter „Dateien“. Mit „Hochladen und drucken“ wird die Datei nur eingereiht und nie von selbst gestartet, damit niemand auf ein volles Druckbett druckt.</p></div></section>
  <section class="card"><h2>Programme</h2>${tbl(rows)}</section><section class="card"><h2>Unterstützte Drucker-Systeme</h2>${tbl(sys)}</section>`;
}
function pgQueue() {
  return head('Warteschlange', `<button class="b p" data-a="newjob">Neuer Druck</button>`) + S.d.queue.map((g) => `<section class="card"><div class="ch"><span style="color:var(--ink);font-weight:600">${esc(g.name)}</span><span>${BUSY.includes(g.state) ? esc(nm(g.file || '')) + ', noch ' + dur(g.remaining) : g.state === 'done' ? 'Wartet auf leeres Druckbett' : g.state === 'offline' ? 'Nicht erreichbar' : 'Bereit'}</span></div>
  ${g.items.length ? `<div class="sc"><table class="t" style="min-width:680px"><thead><tr><th>Datei</th><th>Material</th><th>Druckzeit</th><th>Fertig etwa</th><th style="width:210px">Reihenfolge</th></tr></thead><tbody>${g.items.map((q, i) => `<tr><th>${esc(q.name)}</th><td>${esc(q.material)}</td><td>${dur(q.secs)}</td><td>${tm(q.eta)}</td><td><div class="row" style="gap:4px"><button class="b q" aria-label="${esc(q.name)} nach vorne" ${i === 0 ? 'disabled' : ''} data-a="qmove" data-id="${q.id}" data-v="-1">↑</button><button class="b q" aria-label="${esc(q.name)} nach hinten" ${i === g.items.length - 1 ? 'disabled' : ''} data-a="qmove" data-id="${q.id}" data-v="1">↓</button><button class="b q d" data-a="qdel" data-id="${q.id}" aria-label="${esc(q.name)} entfernen">Entfernen</button></div></td></tr>`).join('')}</tbody></table></div>` : '<p class="mute" style="margin:0;padding:12px 16px 18px">Keine wartenden Aufträge.</p>'}</section>`).join('') || '<section class="card pad">Noch kein Drucker angelegt.</section>';
}
const BST = { draft: ['Entwurf', '#7A848E'], running: ['Läuft', '#1E8E4E'], paused: ['Pausiert', '#D08700'], stopped: ['Gestoppt', '#C93C37'], done: ['Fertig', '#0B5FD6'] };
function pgProd() {
  const bs = S.d.batches;
  const info = `<section class="card pad"><div style="font-weight:600">So funktioniert die Produktion</div><p class="mute" style="margin:6px 0 0">Lege eine Serie an: welche Datei, wie oft. Mit „Start“ verteilt die Cloud die Stück auf alle freien Drucker der Art und reiht sie ein. Drucker mit <b>Auswurf-Automatik</b> (Bandroboter, Plattenwechsler; im Druckerformular einstellbar) starten das nächste Stück von selbst. Alle anderen warten, bis du das Druckbett leerst und den Druck startest. Fehlgeschlagene Stücke werden nachgedruckt. Reicht das Material nicht, pausiert die Serie.</p></section>`;
  const rows = bs.map((b) => { const st = BST[b.status] || BST.draft, pct = Math.min(100, b.done / b.qty * 100), btn = (a, l, c = '') => `<button class="b ${c}" data-a="bact" data-id="${b.id}" data-v="${a}">${l}</button>`;
    const acts = b.status === 'running' ? btn('pause', 'Pause') + btn('redistribute', 'Neu verteilen') + btn('stop', 'Stopp', 'd') : b.status === 'paused' ? btn('resume', 'Fortsetzen', 'p') + btn('stop', 'Stopp', 'd') : b.status === 'done' ? '' : btn('start', 'Start', 'p');
    return `<tr><th>${esc(b.name)}<div class="mute" style="font-weight:400">${b.files.map((f) => esc(f.name)).join(', ')}</div>${b.note ? `<div style="color:#B3261E;font-weight:400">${esc(b.note)}</div>` : ''}</th><td><div class="col" style="gap:6px"><span>${b.done} von ${b.qty} fertig${b.failed ? ', ' + b.failed + ' fehlgeschlagen' : ''}</span><span aria-hidden="true" style="height:6px;border-radius:3px;background:#DDE1E6;overflow:hidden"><span style="display:block;height:6px;width:${pct}%;background:#1E8E4E"></span></span><span class="mute" style="font-size:13px">${b.running} druckt, ${b.queued} wartet</span></div></td><td><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(st[1])}${st[0]}</span></td><td>${b.status === 'done' ? '–' : dur(b.secs_left) + '<div class="mute" style="font-size:13px">Druckzeit gesamt, ' + b.material_left + ' ' + b.unit + ' Material</div>'}</td><td><div class="row" style="gap:6px">${acts}<button class="b q d" data-a="bdel" data-id="${b.id}" aria-label="${esc(b.name)} löschen">✕</button></div></td></tr>`; }).join('');
  return head('Produktion', `<button class="b p" data-a="badd">Neue Serie</button>`) + info + `<section class="card"><div class="sc"><table class="t" style="min-width:860px"><thead><tr><th>Serie</th><th style="width:26%">Fortschritt</th><th>Status</th><th>Noch offen</th><th style="width:280px">Aktion</th></tr></thead><tbody>${rows}</tbody></table></div>${bs.length ? '' : '<p class="mute" style="margin:0;padding:12px 16px 18px">Noch keine Serie angelegt.</p>'}</section>`;
}
function batchForm() {
  const fs = S.d.files || [];
  if (!fs.length) { toast('Lade zuerst unter „Dateien“ eine Datei hoch.', true); return; }
  modal(`<div><h2>Neue Serie</h2><p>Wähle eine oder mehrere Dateien. Bei mehreren wechseln sie sich ab, je nachdem welcher Drucker zuerst frei wird. Nur Dateien der gleichen Art (Filament oder Resin).</p></div><form id="bf" class="fields" novalidate><label class="wide">Name der Serie<input class="f" name="name" placeholder="z. B. Kabelclips"></label><label>Stückzahl<input class="f" name="qty" type="number" min="1" max="10000" value="10"></label><div class="wide"><div style="margin-bottom:6px">Dateien</div><div class="col" style="gap:6px;max-height:200px;overflow:auto">${fs.map((f) => `<label class="row" style="gap:8px;flex-wrap:nowrap"><input type="checkbox" name="f" value="${f.id}" data-k="${f.kind}"> ${esc(f.name)} <span class="mute">${f.kind === 'resin' ? 'Resin' : 'Filament'}, ${dur(f.secs)}</span></label>`).join('')}</div></div><label class="row wide" style="gap:8px;flex-wrap:nowrap"><input type="checkbox" name="requeue" checked> Fehlgeschlagene Stücke nachdrucken</label><label class="row wide" style="gap:8px;flex-wrap:nowrap"><input type="checkbox" name="auto" checked> Nächstes Stück automatisch starten (nur Drucker mit Auswurf-Automatik)</label></form><p id="ferr" role="alert" style="margin:0;color:#B3261E"></p><div class="row" style="justify-content:flex-end"><button class="b" data-a="close">Schließen</button><button class="b p" id="bok">Serie anlegen</button></div>`);
  $('#bok').onclick = async () => { const f = $('#bf'), ids = [...f.querySelectorAll('input[name=f]:checked')].map((i) => +i.value);
    if (!f.name.value.trim()) { $('#ferr').textContent = 'Name fehlt noch.'; return; } if (!ids.length) { $('#ferr').textContent = 'Wähle mindestens eine Datei.'; return; }
    try { await api('POST', '/batches', { name: f.name.value, qty: +f.qty.value || 1, file_ids: ids, requeue: f.requeue.checked, auto: f.auto.checked }); closeModal(); toast('Serie angelegt. Mit „Start“ geht es los.'); await refresh(true); } catch (e) { $('#ferr').textContent = e.message; } };
}
function spool(m, left) {
  const fr = Math.max(0, Math.min(1, (left ?? m.left) / Math.max(1, m.total)));
  if (m.kind === 'resin') return `<svg role="img" aria-label="${esc(m.material)}, ${Math.round(fr * 100)} Prozent voll" viewBox="0 0 100 100" width="44" height="44" style="flex:none"><rect x="42" y="5" width="16" height="12" rx="2" fill="#8A949E"/><rect x="30" y="17" width="40" height="77" rx="7" fill="#F2F4F7" stroke="#8A949E" stroke-width="1.5"/><rect x="32" y="${92 - 74 * fr}" width="36" height="${74 * fr}" rx="4" fill="${esc(m.color)}"/></svg>`;
  const r = Math.sqrt(22 * 22 + (44 * 44 - 22 * 22) * fr);
  return `<svg role="img" aria-label="${esc(m.material)}, ${Math.round(fr * 100)} Prozent voll" viewBox="0 0 100 100" width="44" height="44" style="flex:none"><circle cx="50" cy="50" r="48" fill="#E6E9ED" stroke="#8A949E" stroke-width="1.5"/><circle cx="50" cy="50" r="${r}" fill="${esc(m.color)}"/><circle cx="50" cy="50" r="22" fill="#fff" stroke="#8A949E" stroke-width="1.5"/><circle cx="50" cy="50" r="9" fill="#EEF1F4"/></svg>`;
}
function where(m) { if (m.at_type === 'printer' && pr(m.at_id)) return ['Im Drucker', pr(m.at_id).short]; const d = (S.d.dryers || []).find((x) => x.id === m.at_id); if (m.at_type === 'dryer' && d) return ['Im Trockner', d.name]; return ['Im Lager', m.place || 'Ort offen']; }
function pgMaterial() {
  const { materials: ms, dryers: ds, scale } = S.d;
  const grp = [['fdm', 'Filament', ' g', 'Spule', 'Spulen', 'kg'], ['resin', 'Resin', ' ml', 'Flasche', 'Flaschen', 'l']].map(([k, name, u, one, many, big]) => { const it = ms.filter((x) => x.kind === k), sum = it.reduce((a, x) => a + x.left, 0);
    return `<section class="card"><div class="ch"><span style="color:var(--ink);font-weight:600">${name}</span><span>${it.length} ${it.length === 1 ? one : many}, ${(sum / 1000).toLocaleString('de-AT', { maximumFractionDigits: 1 })} ${big} insgesamt</span></div><div class="sc"><table class="t" style="min-width:900px"><thead><tr><th style="width:22%">Material</th><th style="width:28%">Rest</th><th>Wo</th><th>Status</th><th style="width:170px">Aktion</th></tr></thead><tbody>${it.map((m) => { const low = m.left <= 150, w = where(m); return `<tr><th><div class="row" style="flex-wrap:nowrap;gap:12px">${spool(m)}<div>${esc(m.material)}<div class="mute" style="font-weight:400">${esc(m.color_name)}${m.brand ? ' · ' + esc(m.brand) : ''}</div></div></div></th><td><div class="row" style="flex-wrap:nowrap;gap:14px"><span style="flex:none;width:132px">${Math.round(m.left)} / ${Math.round(m.total)}${u}<span class="mute" style="display:block;font-weight:400;font-size:13px">${m.weighed ? 'Gewogen, ' + tm(m.weighed) + (m.est ? ', seitdem geschätzt' : '') : 'Geschätzt'}</span></span><span aria-hidden="true" style="flex:1;height:6px;border-radius:3px;background:#DDE1E6;overflow:hidden"><span style="display:block;height:6px;width:${m.left / m.total * 100}%;background:${low ? '#D08700' : '#5B6570'}"></span></span></div></td><td><button class="b" data-a="massign" data-id="${m.id}" aria-label="${esc(m.material + ' ' + m.color_name)}: ${w[0]} ${esc(w[1])}, ändern" style="min-height:44px;padding:4px 12px;text-align:left;white-space:normal"><span class="mute" style="display:block;font-size:13px;font-weight:400">${w[0]}</span>${esc(w[1])}</button></td><td><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(!m.left ? '#C93C37' : low ? '#D08700' : '#1E8E4E')}${!m.left ? 'Leer' : low ? 'Fast leer' : 'Vorhanden'}</span></td><td><div class="row" style="gap:6px"><button class="b" data-a="mweigh" data-id="${m.id}">Wiegen</button><button class="b" data-a="medit" data-id="${m.id}">Ändern</button></div></td></tr>`; }).join('')}</tbody></table></div>${it.length ? '' : '<p class="mute" style="margin:0;padding:12px 16px 18px">Noch nichts erfasst.</p>'}</section>`; }).join('');
  return head('Material', `<button class="b" data-a="dadd">Trockner hinzufügen</button><button class="b p" data-a="madd">Material hinzufügen</button>`) +
    `<section class="card pad row" style="gap:16px 20px"><div style="flex:1 1 260px"><div style="font-weight:600">Spulenwaage</div><div class="mute">${scale.grams != null ? `Letzte Meldung der Waage: ${scale.grams} g, ${tm(scale.at)}. ` : 'Die Waage (ESP32) hat noch nichts gemeldet. '}Sie sendet per HTTP an <code>/v1/scale/reading</code>.</div></div><button class="b p" data-a="mweighpick">Spule wiegen</button></section>` + grp +
    `<section class="card"><div class="ch"><span style="color:var(--ink);font-weight:600">Trockner</span><span>Filament, das trocken bleiben soll</span></div><div class="sc"><table class="t" style="min-width:600px"><thead><tr><th>Trockner</th><th>Zustand</th><th>Darin</th><th style="width:110px">Aktion</th></tr></thead><tbody>${ds.map((d) => { const inn = ms.filter((m) => m.at_type === 'dryer' && m.at_id === d.id); return `<tr><th>${esc(d.name)}</th><td><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(d.temp ? '#D08700' : '#7A848E')}${d.temp ? 'Heizt auf ' + d.temp + ' °C' : 'Ohne Heizung'}</span></td><td><div class="row" style="gap:6px">${inn.map((m) => `<button class="b" style="min-height:36px;padding:0 10px" data-a="massign" data-id="${m.id}"><i class="dot" style="width:14px;height:14px;background:${esc(m.color)};outline:1px solid #8A949E;margin-right:6px"></i>${esc(m.material + ' ' + m.color_name)}</button>`).join('') || '<span class="mute">Leer</span>'}</div></td><td><button class="b" data-a="dedit" data-id="${d.id}">Ändern</button></td></tr>`; }).join('')}</tbody></table></div>${ds.length ? '' : '<p class="mute" style="margin:0;padding:12px 16px 18px">Noch kein Trockner angelegt.</p>'}</section>`;
}
function pgCare() {
  const hs = (n) => (Math.round(n) <= 1 ? '1 Druckstunde' : Math.round(n) + ' Druckstunden');
  const cs = S.d.care.filter((c) => S.cf === 'all' || c.kind === S.cf), ps = S.d.parts;
  return head('Wartung und Ersatzteile', `<button class="b" data-a="padd2">Ersatzteil hinzufügen</button><button class="b p" data-a="cadd">Eintrag hinzufügen</button>`) +
    `<section class="card"><div class="ch" style="padding:0 12px 0 0;align-items:center"><span style="padding:12px 16px;color:var(--ink);font-weight:600">Wartung und Kalibrierung</span>${seg([['all', 'Alle'], ['care', 'Wartung'], ['cal', 'Kalibrierung']], S.cf, 'cf')}</div><div class="sc"><table class="t" style="min-width:820px"><thead><tr><th style="width:34%">Aufgabe</th><th>Drucker</th><th>Zuletzt</th><th style="width:26%">Fällig</th><th style="width:140px">Aktion</th></tr></thead><tbody>${cs.map((c) => { const rest = c.every - c.since, col = rest <= 0 ? '#C93C37' : rest < c.every * 0.1 ? '#D08700' : '#1E8E4E'; return `<tr><th>${esc(c.name)}${c.kind === 'cal' ? '<span class="tag">Kalibrierung</span>' : ''}<div class="mute" style="font-weight:400">alle ${Math.round(c.every)} Druckstunden${c.part_id ? ', braucht: ' + esc((ps.find((p) => p.id === c.part_id) || {}).name || '') : ''}</div></th><td>${esc(c.printer)}</td><td>${new Date(c.last * 1000).toLocaleDateString('de-AT')}</td><td><div class="col" style="gap:6px"><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(col)}${rest <= 0 ? 'Seit ' + hs(-rest) + ' fällig' : 'In ' + hs(rest)}</span><span aria-hidden="true" style="height:5px;border-radius:3px;background:#DDE1E6;overflow:hidden"><span style="display:block;height:5px;width:${Math.min(100, c.since / c.every * 100)}%;background:${col}"></span></span></div></td><td><div class="row" style="gap:4px"><button class="b" data-a="cdone" data-id="${c.id}" aria-label="${esc(c.name)} bei ${esc(c.printer)} erledigt">${c.kind === 'cal' ? 'Kalibriert' : 'Erledigt'}</button><button class="b q d" data-a="cdel" data-id="${c.id}" aria-label="${esc(c.name)} löschen">✕</button></div></td></tr>`; }).join('')}</tbody></table></div></section>
    <section class="card"><h2>Ersatzteile</h2><div class="sc"><table class="t" style="min-width:680px"><thead><tr><th>Teil</th><th>Passt für</th><th>Vorrat</th><th>Mindestens</th><th>Status</th><th style="width:60px"></th></tr></thead><tbody>${ps.map((t) => `<tr><th>${esc(t.name)}</th><td>${t.printer_id ? esc(short(t.printer_id)) : 'Alle'}</td><td><div class="row" style="gap:6px;flex-wrap:nowrap"><button class="b" aria-label="${esc(t.name)} entnehmen" data-a="pn" data-id="${t.id}" data-v="-1">−</button><span style="width:34px;text-align:center;font-weight:500">${t.n}</span><button class="b" aria-label="${esc(t.name)} dazulegen" data-a="pn" data-id="${t.id}" data-v="1">+</button></div></td><td>${t.min_n}</td><td><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(!t.n ? '#C93C37' : t.n <= t.min_n ? '#D08700' : '#1E8E4E')}${!t.n ? 'Fehlt' : t.n <= t.min_n ? 'Nachbestellen' : 'Vorhanden'}</span></td><td><button class="b q d" data-a="pdel" data-id="${t.id}" aria-label="${esc(t.name)} löschen">✕</button></td></tr>`).join('')}</tbody></table></div>${ps.length ? '' : '<p class="mute" style="margin:0;padding:12px 16px 18px">Noch keine Ersatzteile erfasst.</p>'}</section>`;
}
function pgHistory() {
  return head('Verlauf') + `<section class="card"><div class="sc"><table class="t" style="min-width:720px"><thead><tr><th>Datei</th><th>Drucker</th><th>Beendet</th><th>Dauer</th><th>Verbrauch</th><th>Ergebnis</th></tr></thead><tbody>${S.d.history.map((h) => `<tr><th>${esc(h.file_name)}</th><td>${esc(h.printer_name)}</td><td>${tm(h.ended)}</td><td>${dur(h.secs)}</td><td>${h.used ? Math.round(h.used) + ' g' : '–'}</td><td><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(h.ok ? '#1E8E4E' : '#C93C37')}${h.ok ? 'Fertig' : 'Abgebrochen'}</span></td></tr>`).join('')}</tbody></table></div>${S.d.history.length ? '' : '<p class="mute" style="margin:0;padding:12px 16px 18px">Noch keine abgeschlossenen Drucke.</p>'}</section>`;
}

const mb = (n) => (n / 1048576).toLocaleString('de-AT', { maximumFractionDigits: 1 }) + ' MB';
function secCard() {
  const c = S.d.system.security, row = (ok, k, v) => `<tr><th><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(ok ? '#1E8E4E' : '#C25E00')}${k}</span></th><td>${v}</td></tr>`;
  return `<section class="card"><div class="ch"><span style="color:var(--ink);font-weight:600">Sicherheit und Verschlüsselung</span><span>${c.tls && c.passwords_ok ? 'Alles aktiv' : 'Bitte prüfen'}</span></div><div class="sc"><table class="t" style="min-width:560px"><tbody>
    ${row(c.passwords_ok, 'Passwörter', esc(c.passwords) + '. Gespeichert wird nur ein Hash, nie das Passwort.')}
    ${row(true, 'Gespeicherte Geheimnisse', esc(c.secrets) + ': Drucker-Schlüssel, Webhooks, Mail-Passwort und API-Schlüssel. Schlüssel aus: ' + esc(c.key_source) + '.')}
    ${row(true, 'Verbindung zur Datenbank', S.d.system.db_tls ? 'PostgreSQL, verschlüsselt und geprüft (' + esc(S.d.system.db_tls) + '). Läuft nur im internen Docker-Netz, nicht nach außen erreichbar.' : 'SQLite: lokale Datei, es gibt keine Netzwerkverbindung zur Datenbank.')}
    ${row(c.tls, 'Verbindung zum Browser', esc(c.tls_text) + (c.fingerprint ? `<div class="mute" style="font-size:13px;font-weight:400;word-break:break-all">Fingerabdruck: ${esc(c.fingerprint)}</div><a href="/v1/system/cert" download>Zertifikat herunterladen</a>` : ''))}
    ${row(c.cookie_secure, 'Anmelde-Cookie', c.cookie_secure ? 'nur über HTTPS, nicht für Skripte lesbar' : 'nicht auf „nur HTTPS“ gesetzt')}
    ${row(true, 'Sitzungen', 'in der Datenbank nur als Hash')}
  </tbody></table></div><p class="mute" style="margin:0;padding:10px 16px 16px">Ehrlich dazu: Die Datenbankdatei selbst ist nicht als Ganzes verschlüsselt, Namen, Verlauf und Material sind lesbar. Für den ganzen Datenträger nutze die Festplattenverschlüsselung des Servers (LUKS, BitLocker). Verbindungen zwischen Cloud und Druckern laufen im Heimnetz meist unverschlüsselt, weil Klipper, OctoPrint und PrusaLink kein HTTPS sprechen.</p></section>`;
}
function meCard() {
  const me = `<section class="card"><div class="ch"><span style="color:var(--ink);font-weight:600">Mein Konto</span><span>${esc(S.me.name)} · ${ROLE[S.me.role]}</span></div><div class="pad row" style="gap:12px"><button class="b" data-a="me_pw">Passwort ändern</button><button class="b" data-a="app_install" id="inst" ${window.dcInstall ? "" : "hidden"}>Als App installieren</button><span class="mute" style="flex:1 1 280px">Auf dem Handy: im Browser-Menü „Zum Startbildschirm hinzufügen“ wählen, dann öffnet sich die Cloud wie eine App.</span></div></section>`;
  return me;
}
function adminCards() {
  if (S.me.role !== 'admin' || !S.d.users) return '';
  const us = S.d.users, ns = S.d.notify;
  const usr = `<section class="card"><div class="ch" style="align-items:center"><span style="color:var(--ink);font-weight:600">Benutzer</span><button class="b p" data-a="uadd">Benutzer hinzufügen</button></div><div class="sc"><table class="t" style="min-width:560px"><thead><tr><th>Name</th><th>Rolle</th><th style="width:200px">Aktion</th></tr></thead><tbody>${us.map((u) => `<tr><th>${esc(u.name)}${u.id === S.me.id ? '<span class="tag">Du</span>' : ''}</th><td>${esc(u.role_text)}</td><td><div class="row" style="gap:6px"><button class="b" data-a="uedit" data-id="${u.id}">Ändern</button>${u.id === S.me.id ? '' : `<button class="b q d" data-a="udel" data-id="${u.id}" aria-label="${esc(u.name)} löschen">✕</button>`}</div></td></tr>`).join('')}</tbody></table></div></section>`;
  const nf = (c) => [c.on_done && 'Fertig', c.on_error && 'Fehler', c.on_low && 'Material knapp'].filter(Boolean).join(', ') || 'nichts';
  const nty = `<section class="card"><div class="ch" style="align-items:center"><span style="color:var(--ink);font-weight:600">Benachrichtigungen</span><button class="b p" data-a="nadd">Kanal hinzufügen</button></div><div class="sc"><table class="t" style="min-width:640px"><thead><tr><th>Kanal</th><th>Meldet</th><th>Status</th><th style="width:240px">Aktion</th></tr></thead><tbody>${ns.channels.map((c) => `<tr><th>${esc(c.name)}<div class="mute" style="font-weight:400">${esc(c.kind_name)}</div></th><td>${nf(c)}</td><td><span class="row" style="gap:8px;flex-wrap:nowrap">${dot(c.enabled ? '#1E8E4E' : '#7A848E')}${c.enabled ? 'Aktiv' : 'Aus'}</span></td><td><div class="row" style="gap:6px"><button class="b" data-a="ntest" data-id="${c.id}">Test senden</button><button class="b" data-a="nedit" data-id="${c.id}">Ändern</button><button class="b q d" data-a="ndel" data-id="${c.id}" aria-label="${esc(c.name)} löschen">✕</button></div></td></tr>`).join('')}</tbody></table></div>${ns.channels.length ? '' : '<p class="mute" style="margin:0;padding:12px 16px 18px">Noch kein Kanal. Du bekommst Nachrichten bei Druckende, Fehlern und knappem Material, zum Beispiel aufs Handy (ntfy), per E-Mail oder in Discord.</p>'}</section>`;
  return usr + nty;
}
function userForm(u) {
  const v = u ? { name: u.name, role: u.role, password: '' } : { name: '', role: 'viewer', password: '' };
  form({ title: u ? 'Benutzer ändern: ' + u.name : 'Benutzer hinzufügen', text: 'Das Passwort braucht mindestens 10 Zeichen. Du gibst es dem Benutzer weiter, es wird nur als Hash gespeichert.', v,
    fields: [...(u ? [] : [{ key: 'name', label: 'Name', need: 1, wide: 1 }]), { key: 'role', label: 'Rolle', wide: 1, opts: [['viewer', 'Nur ansehen'], ['operator', 'Bediener'], ['admin', 'Admin']] }, { key: 'password', label: u ? 'Neues Passwort (leer = behalten)' : 'Passwort', type: 'password', need: !u, wide: 1 }],
    save: async (x) => { if (u) await api('PUT', '/users/' + u.id, { role: x.role, password: x.password || null }); else await api('POST', '/users', { name: x.name.trim(), password: x.password, role: x.role }); toast('Gespeichert'); } });
}
const NF = { discord: [{ key: 'url', label: 'Discord-Webhook-Adresse', secret: 1, hint: 'Servereinstellungen, Integrationen, Webhooks' }], ntfy: [{ key: 'url', label: 'Adresse mit Thema', hint: 'z. B. https://ntfy.sh/mein-geheimes-thema', need: 1 }, { key: 'token', label: 'Zugangstoken (nur wenn dein ntfy es verlangt)', secret: 1 }], webhook: [{ key: 'url', label: 'Adresse', secret: 1, hint: 'Die Cloud schickt dorthin eine JSON-Nachricht' }], email: [{ key: 'host', label: 'Mailserver (SMTP)', need: 1 }, { key: 'port', label: 'Port', hint: 'leer = passend zur Verschlüsselung' }, { key: 'security', label: 'Verschlüsselung', opts: [['starttls', 'STARTTLS (587)'], ['ssl', 'SSL (465)'], ['none', 'Keine']], wide: 1 }, { key: 'user', label: 'Benutzername beim Mailserver' }, { key: 'password', label: 'Passwort', secret: 1 }, { key: 'sender', label: 'Absender', need: 1 }, { key: 'to', label: 'Empfänger', need: 1 }] };
function notifyForm(c) {
  const v = c ? { kind: c.kind, name: c.name, on_done: c.on_done, on_error: c.on_error, on_low: c.on_low, enabled: c.enabled, ...c.cfg } : { kind: 'ntfy', name: '', on_done: true, on_error: true, on_low: true, enabled: true, security: 'starttls' };
  if (c && c.kind === 'email' && !v.security) v.security = 'starttls';
  const yn = (key, label) => ({ key, label, wide: 1, opts: [['true', 'Ja'], ['false', 'Nein']] });
  form({ title: c ? 'Kanal ändern' : 'Kanal hinzufügen', text: 'Die Zugangsdaten bleiben auf deinem Server und gehen nur an diesen Dienst.', v,
    fields: (x) => [...(c ? [] : [{ key: 'kind', label: 'Art', wide: 1, opts: [['ntfy', 'Handy-Push (ntfy)'], ['discord', 'Discord'], ['email', 'E-Mail'], ['webhook', 'Webhook']] }]), { key: 'name', label: 'Name', need: 1, wide: 1 },
      ...NF[x.kind].map((f) => ({ ...f, type: f.secret ? 'password' : undefined, hint: f.secret && c && c.secret_set[f.key] ? 'gespeichert, leer lassen = behalten' : f.hint, wide: f.wide || (x.kind !== 'email') })),
      yn('on_done', 'Bei „Druck fertig“ melden'), yn('on_error', 'Bei Fehler oder Abbruch melden'), yn('on_low', 'Bei knappem Material melden'), yn('enabled', 'Kanal ist aktiv')],
    save: async (x) => { const cfg = {}; NF[x.kind].forEach((f) => { cfg[f.key] = String(x[f.key] ?? ''); }); const b = { kind: x.kind, name: x.name, cfg, on_done: x.on_done === true || x.on_done === 'true', on_error: x.on_error === true || x.on_error === 'true', on_low: x.on_low === true || x.on_low === 'true', enabled: x.enabled === true || x.enabled === 'true' }; c ? await api('PUT', '/notify/' + c.id, b) : await api('POST', '/notify', b); toast('Gespeichert. Mit „Test senden“ prüfst du den Kanal.'); } });
}
function pwForm() {
  const v = { old: '', new: '' };
  form({ title: 'Passwort ändern', text: 'Auf allen anderen Geräten wirst du danach abgemeldet.', v, fields: [{ key: 'old', label: 'Altes Passwort', type: 'password', need: 1, wide: 1 }, { key: 'new', label: 'Neues Passwort (mindestens 10 Zeichen)', type: 'password', need: 1, wide: 1 }], save: async (x) => { await api('POST', '/me/password', { old: x.old, new: x.new }); toast('Passwort geändert'); } });
}
function pgAccount() {
  return head('Mein Konto') + meCard() + `<section class="card"><h2>Über die Drucker-Cloud</h2><div class="pad col" style="gap:8px"><p style="margin:0">Die Drucker-Cloud läuft komplett auf deinem eigenen Server, es geht nichts ins Internet.</p><p style="margin:0"><b>Mit KI gemacht:</b> Diese Software wurde mit Hilfe von künstlicher Intelligenz (Claude von Anthropic) entwickelt. Sie ist getestet, aber noch nicht an vielen echten Druckern erprobt. Prüfe wichtige Einstellungen und beaufsichtige Drucke.</p><p style="margin:0">Fragen, Hilfe und Ideen gibt es auf dem Discord-Server der Drucker-Cloud. Den Einladungslink findest du auf der GitHub-Seite des Projekts.</p></div></section>`;
}
function pgSystem() {
  const y = S.d.system, c = y.counts;
  return head('System', `<button class="b p" data-a="backup">Sicherung jetzt erstellen</button>`) +
    `<div class="flex"><section class="card" style="flex:1 1 320px"><h2>Datenbank</h2><dl class="facts pad" style="margin:0;grid-template-columns:repeat(2,minmax(0,1fr))"><div><dt>Art</dt><dd>${esc(y.database)}</dd></div><div><dt>Größe</dt><dd>${mb(y.db_size)}</dd></div><div><dt>Hochgeladene Dateien</dt><dd>${mb(y.files_size)}</dd></div><div><dt>Version</dt><dd>${esc(y.version)}</dd></div><div><dt>Drucker</dt><dd>${c.printers}</dd></div><div><dt>Dateien</dt><dd>${c.files}</dd></div><div><dt>Material</dt><dd>${c.materials}</dd></div><div><dt>Abgeschlossene Drucke</dt><dd>${c.history}</dd></div></dl></section>
    <section class="card" style="flex:2 1 420px"><div class="ch"><span style="color:var(--ink);font-weight:600">Sicherungen</span><span>${y.last_backup ? 'zuletzt ' + tm(y.last_backup) : 'noch keine'}</span></div><div class="pad col" style="gap:8px"><p class="mute" style="margin:0">Die Datenbank wird jeden Tag automatisch im Hintergrund gesichert. Die letzten 7 Kopien bleiben im Ordner <code>data/backups</code> auf dem Server.</p>
    <div class="sc"><table class="t" style="min-width:380px"><tbody>${y.backups.map((b) => `<tr><th>${esc(b.name)}</th><td>${mb(b.size)}</td><td>${tm(b.at)}</td></tr>`).join('') || '<tr><td class="mute">Noch keine Sicherung.</td></tr>'}</tbody></table></div></div></section></div>
    ${secCard()}${meCard()}${adminCards()}`;
}

/* ───────── 3D-Vorschau und Kamera ───────── */
const PREV = {};  // Dateinummer -> Vorschau, false = keine, 'loading' = wird geladen
function getPrev(id) {
  if (!id) return null;
  const v = PREV[id];
  if (v === undefined) { PREV[id] = 'loading'; api('GET', `/files/${id}/preview`).then((m) => { PREV[id] = m; }).catch(() => { PREV[id] = false; }); return null; }
  return v === 'loading' || v === false ? null : v;
}
const hasCam = (p) => !!p.cam || ['Moonraker', 'OctoPrint'].includes(p.link);
const lookSeg = () => seg([['cam', 'Kamera'], ['3d', '3D-Vorschau']], S.look, 'look');
function camFail(id) { S.camFail[id] = true; if (S.view === 'printer' && S.pid === id) mountCam(); }
function mountCam() {
  const p = pr(S.pid), box = $('#camwrap'); if (!p || !box) return;
  const sim = S.look === 'cam' && (!hasCam(p) || S.camFail[p.id]), real = S.look === 'cam' && !sim;
  const view = real ? `<img class="view" alt="Live-Kamera von ${esc(p.name)}" src="/v1/printers/${p.id}/camera" style="height:480px;object-fit:contain" onerror="camFail(${p.id})">`
    : `<canvas class="pv" data-kind="big" data-pid="${p.id}" role="img" aria-label="${S.look === 'cam' ? 'Simuliertes Kamerabild' : '3D-Vorschau'} von ${esc(p.name)}" style="display:block;width:100%;height:480px;background:#0C0F11;touch-action:pan-y;cursor:grab"></canvas>`;
  const bar = S.look === 'cam' ? `<span class="mute" style="flex:1 1 200px">${real ? 'Live-Kamera des Druckers.' : 'Simuliertes Kamerabild. Hier erscheint die echte Kamera, sobald eine Kamera-Adresse eingetragen ist und der Drucker sie liefert.'}</span>`
    : `<label for="scrub" id="scrublbl" style="min-width:170px">Schicht</label><input id="scrub" type="range" min="0" max="1000" value="0" data-inp="scrub" style="flex:1 1 160px;width:auto"><button class="b q" data-a="live">Live</button><button class="b q" aria-label="Modell nach links drehen" data-a="rot" data-v="0.35" style="padding:0 12px">↺</button><button class="b q" aria-label="Modell nach rechts drehen" data-a="rot" data-v="-0.35" style="padding:0 12px">↻</button>`;
  box.style.position = 'relative';
  box.innerHTML = `${view}<div style="position:absolute;right:10px;top:10px">${lookSeg()}</div>${sim ? '<span class="simtag">Simulation</span>' : ''}<div style="padding:8px 12px 8px 20px;display:flex;flex-wrap:wrap;align-items:center;gap:4px 16px">${bar}</div>`;
  bind(box);
  const cv = $('canvas.pv', box);
  if (cv) { let x = null; cv.onpointerdown = (e) => { x = e.clientX; try { cv.setPointerCapture(e.pointerId); } catch (_) { /* ohne Capture weiter */ } }; cv.onpointermove = (e) => { if (x !== null) { S.ang -= (e.clientX - x) * 0.01; x = e.clientX; } }; cv.onpointerup = cv.onpointercancel = () => { x = null; }; }
}
function paintOne(el, t) {
  const k = el.dataset.kind; let o;
  if (k === 'file') {
    const f = (S.d.files || []).find((x) => x.id === +el.dataset.fid); if (!f) return;
    const mo = f.kind === 'fdm' ? getPrev(f.id) : null;
    o = { model: mo, frac: 1, color: f.color, ang: 0.62, look: '3d', fid: f.id, msg: '' };
  } else {
    const p = pr(el.dataset.pid); if (!p) return;
    const l = p.live, mo = getPrev(p.file_id), shown = ['printing', 'heating', 'paused', 'done', 'cancelled'].includes(l.state), file = (S.d.files || []).find((x) => x.id === p.file_id);
    let frac = shown ? (l.progress || 0) : 0;
    const big = k === 'big';
    if (big && S.look === '3d' && S.scrub !== null) frac = S.scrub / 1000;
    o = { model: mo, frac, color: file ? file.color : '#9A8CF0', ang: big ? S.ang : 0.62, look: S.look, printing: l.state === 'printing', resin: p.kind === 'resin', fid: p.file_id || 0,
      msg: S.look !== '3d' ? '' : !p.file_id ? 'Kein Auftrag geladen' : p.kind === 'resin' || PREV[p.file_id] === false ? 'Keine Vorschau für diese Datei' : !mo ? 'Lade Vorschau …' : '' };
    if (big && S.look === '3d') {  // Regler und Beschriftung folgen dem Druck, solange niemand zieht
      const sl = $('#scrub'), lb = $('#scrublbl'), N = l.layers || (mo ? mo.count : 0);
      if (sl && S.scrub === null && document.activeElement !== sl) sl.value = Math.round(frac * 1000);
      if (lb) lb.textContent = N ? `Schicht ${Math.round(frac * N)} von ${N}` : 'Keine Schichten';
    }
  }
  drawCanvas(el, o, t);
}
let pvErr = false;
function paintAll(t) { document.querySelectorAll('canvas.pv').forEach((el) => { try { paintOne(el, t); } catch (e) { if (!pvErr) { pvErr = true; console.error('Vorschau:', e); } } }); }
function pvLoop(t) { requestAnimationFrame(pvLoop); if (t - (pvLoop.t || 0) < 70 || document.hidden) return; pvLoop.t = t; paintAll(t); }
requestAnimationFrame(pvLoop);

/* ───────── Dialoge ───────── */
function modal(html, onkey) {
  const m = $('#modal'); m.hidden = false; m.innerHTML = `<div class="dlg" role="dialog" aria-modal="true">${html}</div>`;
  m.onkeydown = (e) => { if (e.key === 'Escape') closeModal(); else if (e.key === 'Tab') { const b = [...m.querySelectorAll('button:not(:disabled),input,select,a')], i = b.indexOf(document.activeElement); if (e.shiftKey ? i <= 0 : i === b.length - 1) { e.preventDefault(); b[e.shiftKey ? b.length - 1 : 0].focus(); } } };
  bind(m); (m.querySelector('input,select') || m.querySelector('[data-a=close]'))?.focus();
}
function closeModal() { const m = $('#modal'); m.hidden = true; m.innerHTML = ''; }
function confirmBox(title, text, yes, fn) { modal(`<div><h2>${esc(title)}</h2><p>${esc(text)}</p></div><div class="row" style="justify-content:flex-end"><button class="b" data-a="close">Zurück</button><button class="b d" id="cy">${esc(yes)}</button></div>`); $('#cy').onclick = () => { closeModal(); fn(); }; }
/* Allgemeines Formular. fields: {key,label,type,hint,opts,wide,need} */
function form({ title, text, v, fields, yes = 'Speichern', save, del, extra = '', onchange }) {
  const F = () => (typeof fields === 'function' ? fields(v) : fields);
  const draw = () => { $('#modal .dlg')?.remove(); modal(`<div><h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}</div>${typeof extra === 'function' ? extra() : extra}<form id="ff" class="fields" novalidate>${F().map((f) => f.opts ? `<div class="wide"><div style="margin-bottom:6px">${esc(f.label)}</div><div class="seg" role="group" aria-label="${esc(f.label)}">${f.opts.map(([o, l]) => `<button type="button" class="s ${String(v[f.key]) === String(o) ? 'on' : ''}" aria-pressed="${String(v[f.key]) === String(o)}" data-o="${esc(f.key)}" data-v="${esc(o)}">${esc(l)}</button>`).join('')}</div></div>` : `<label class="${f.wide ? 'wide' : ''}">${esc(f.label)}<input class="f" name="${f.key}" type="${f.type || 'text'}" ${f.type === 'number' ? 'min="0" step="any"' : ''} placeholder="${esc(f.hint || '')}" value="${esc(v[f.key] ?? '')}"></label>`).join('')}</form><p id="ferr" role="alert" style="margin:0;color:#B3261E"></p><div class="row" style="justify-content:flex-end">${del ? '<button class="b q d" id="fdl" style="margin-right:auto">Entfernen</button>' : ''}<button class="b" data-a="close">Schließen</button><button class="b p" id="fok">${esc(yes)}</button></div>`);
    const root = $('#modal'), sync = () => root.querySelectorAll('#ff input').forEach((i) => { v[i.name] = i.type === 'number' ? (i.value === '' ? '' : +i.value) : i.value; });
    root.querySelectorAll('[data-o]').forEach((b) => (b.onclick = () => { sync(); v[b.dataset.o] = b.dataset.v === 'true' ? true : b.dataset.v === 'false' ? false : b.dataset.v; onchange && onchange(b.dataset.o, v); draw(); }));
    root.querySelectorAll('#ff input').forEach((i) => (i.oninput = () => { sync(); onchange && onchange(i.name, v, true); }));
    $('#ff').onsubmit = (e) => { e.preventDefault(); $('#fok').click(); };
    $('#fok').onclick = async () => { sync(); const miss = F().find((f) => f.need && !String(v[f.key] ?? '').trim()); if (miss) { $('#ferr').textContent = miss.label + ' fehlt noch.'; return; } try { await save(v); closeModal(); await refresh(true); } catch (e) { $('#ferr').textContent = e.message; } };
    if (del) $('#fdl').onclick = async () => { try { await del(); closeModal(); await refresh(true); } catch (e) { $('#ferr').textContent = e.message; } };
  };
  draw();
}
const PRESETS = [['Orange', '#F0743A'], ['Rot', '#D64545'], ['Gelb', '#E7B93C'], ['Grün', '#55B88A'], ['Blau', '#4C9BE8'], ['Violett', '#8C7BE0'], ['Weiß', '#D3D9DC'], ['Schwarz', '#2A2E31']];
function printerForm(p) {
  const v = p ? { name: p.name, short: p.short, kind: p.kind, link: p.link, addr: p.addr, cam: p.cam, api_key: '', auto_clear: !!p.auto_clear } : { auto_clear: false, name: '', short: '', kind: 'fdm', link: 'Moonraker', addr: '', cam: '', api_key: '' };
  form({ title: p ? 'Drucker bearbeiten' : 'Drucker hinzufügen', text: 'Adresse und Zugangsdaten bleiben auf deinem Server. Bambu-Lab-Drucker sind gesperrt.', v,
    fields: [{ key: 'name', label: 'Name', need: 1, wide: 1 }, ...(p ? [] : [{ key: 'kind', label: 'Art', wide: 1, opts: [['fdm', 'Filament'], ['resin', 'Resin']] }]), { key: 'link', label: 'Verbindung', wide: 1, opts: S.links || LINKS }, { key: 'auto_clear', label: 'Auswurf-Automatik (Bandroboter, Plattenwechsler): nächster Druck startet ohne Bestätigung', wide: 1, opts: [['false', 'Nein, Bett wird von Hand geleert'], ['true', 'Ja, vorhanden']] }, { key: 'addr', label: 'Adresse im Heimnetz', hint: 'z. B. drucker.local oder 192.168.x.x' }, { key: 'cam', label: 'Kamera-Adresse', hint: 'optional, sonst automatisch' }, { key: 'api_key', label: 'API-Schlüssel des Druckers', hint: p && p.has_key ? 'gespeichert, leer lassen = behalten' : 'nur wenn der Drucker einen verlangt', wide: 1 }],
    yes: p ? 'Speichern' : 'Hinzufügen',
    save: async (x) => { const body = { name: x.name, short: x.short || x.name, kind: x.kind, link: x.link, addr: x.addr, cam: x.cam, api_key: x.api_key, auto_clear: x.auto_clear === true || x.auto_clear === 'true' }; if (p) await api('PUT', '/printers/' + p.id, body); else { const n = await api('POST', '/printers', body); S.view = 'printer'; S.pid = n.id; } toast('Gespeichert'); },
    del: p ? async () => { await api('DELETE', '/printers/' + p.id); S.view = 'home'; toast(p.short + ' entfernt'); } : null });
}
function matForm(m) {
  const v = m ? { ...m } : { kind: 'fdm', material: 'PLA', brand: '', color_name: '', color: '#4C9BE8', left: 1000, total: 1000, place: '', tare: 230 };
  let tareSet = !!m;
  const extra = () => `<div class="row" style="gap:14px 20px"><div id="pv">${spool(v, +v.left)}</div><div class="row" role="group" aria-label="Farbe wählen" style="gap:0">${PRESETS.map(([n, c]) => `<button type="button" class="sw" aria-label="${n}" data-sw="${c}" data-n="${n}"><i style="background:${c};outline:${v.color === c ? '2px solid #1B1F24' : '1px solid #8A949E'};outline-offset:2px"></i></button>`).join('')}</div></div>`;
  form({ title: m ? 'Material ändern' : 'Material hinzufügen', text: 'Oben siehst du, wie Spule oder Flasche aussieht.', v, extra,
    onchange: (k, x, live) => { if (k === 'kind' && !tareSet) x.tare = x.kind === 'resin' ? 120 : 230; if (k === 'tare') tareSet = true; if (live) { const p = $('#pv'); if (p) p.innerHTML = spool({ ...x, total: +x.total || 1 }, +x.left); } },
    fields: [...(m ? [] : [{ key: 'kind', label: 'Art', wide: 1, opts: [['fdm', 'Filament'], ['resin', 'Resin']] }]), { key: 'material', label: 'Material oder Resin-Typ', need: 1, hint: 'z. B. PLA, PETG, Standard-Resin' }, { key: 'brand', label: 'Hersteller', hint: 'z. B. Elegoo, Siraya Tech, eSun' }, { key: 'place', label: 'Lagerort' }, { key: 'color_name', label: 'Farbname', need: 1 }, { key: 'color', label: 'Farbe', type: 'color' }, { key: 'left', label: 'Rest in g oder ml', type: 'number' }, { key: 'total', label: 'Voll in g oder ml', type: 'number' }, { key: 'tare', label: 'Leere Spule oder Flasche in g (für die Waage)', type: 'number', wide: 1 }],
    save: async (x) => { const b = { kind: x.kind, material: x.material, brand: x.brand, color_name: x.color_name, color: x.color, left: +x.left || 0, total: +x.total || 1000, tare: +x.tare || 0, place: x.place }; m ? await api('PUT', '/materials/' + m.id, b) : await api('POST', '/materials', b); toast('Gespeichert'); },
    del: m ? () => api('DELETE', '/materials/' + m.id) : null });
  $('#modal').onclick = (e) => { const b = e.target.closest('[data-sw]'); if (!b || !$('#pv')) return; document.querySelector('#ff input[name=color]').value = b.dataset.sw; v.color = b.dataset.sw; if (!v.color_name || PRESETS.some((p) => p[0] === v.color_name)) { v.color_name = b.dataset.n; document.querySelector('#ff input[name=color_name]').value = b.dataset.n; } $('#pv').innerHTML = spool(v, +v.left); };
}
function assignForm(m) {
  const res = m.kind === 'resin', opts = [['', 'Im Lager'], ...S.d.printers.filter((p) => p.kind === m.kind).map((p) => ['p' + p.id, p.short]), ...(res ? [] : (S.d.dryers || []).map((d) => ['d' + d.id, d.name]))];
  const cur = m.at_type === 'printer' ? 'p' + m.at_id : m.at_type === 'dryer' ? 'd' + m.at_id : '';
  form({ title: `${m.material} ${m.color_name} zuweisen`, text: (res ? 'Die Flasche' : 'Die Spule') + ' liegt gerade:', v: { at: cur, place: m.place }, yes: 'Speichern',
    fields: [{ key: 'at', label: 'Wo ist sie?', wide: 1, opts }, { key: 'place', label: 'Lagerort, wenn im Lager', hint: 'z. B. Regal', wide: 1 }],
    save: (x) => api('POST', `/materials/${m.id}/assign`, { at_type: x.at[0] === 'p' ? 'printer' : x.at[0] === 'd' ? 'dryer' : '', at_id: x.at ? +x.at.slice(1) : null, place: x.place }) });
}
function weighForm(m) {
  const s = S.d.scale || {}, res = m.kind === 'resin', u = res ? ' ml' : ' g';
  const v = { gross: s.grams ?? '', tare: m.tare };
  form({ title: `${m.material} ${m.color_name} wiegen`, text: res ? 'Flasche auf die Waage stellen. Resin wird mit 1,1 g pro ml umgerechnet.' : 'Spule samt Halter auf die Waage legen. Die Waage meldet das Gewicht automatisch, du kannst es auch von Hand eintragen.', v, yes: 'Rest übernehmen',
    fields: [{ key: 'gross', label: `Gewicht gesamt in g${s.grams != null ? ' (Waage: ' + s.grams + ' g, ' + tm(s.at) + ')' : ''}`, type: 'number', wide: 1, need: 1 }, { key: 'tare', label: res ? 'Leere Flasche in g' : 'Leere Spule in g', type: 'number', wide: 1 }],
    onchange: (k, x) => { const e = $('#wnet'); if (e) e.textContent = Math.max(0, Math.round((x.gross - x.tare) / (res ? 1.1 : 1))) + u; },
    extra: `<div class="row" style="justify-content:space-between"><span>Bisher gespeichert: <b>${Math.round(m.left)}${u}</b></span><span>Rest laut Waage: <b id="wnet" style="font-size:22px">${v.gross === '' ? '–' : Math.max(0, Math.round((v.gross - v.tare) / (res ? 1.1 : 1))) + u}</b></span></div>`,
    save: (x) => api('POST', `/materials/${m.id}/weigh`, { gross: +x.gross, tare: +x.tare }) });
}
function pickDialog(title, text, items, onPick, footer = '') { modal(`<div><h2>${esc(title)}</h2><p>${esc(text)}</p></div><div class="col" style="gap:8px">${items.map((i, n) => `<button class="b opt" data-pick="${n}">${esc(i[0])}<small>${esc(i[1])}</small></button>`).join('') || '<p class="mute">Nichts vorhanden.</p>'}</div><div class="row" style="justify-content:flex-end"><button class="b" data-a="close">Schließen</button>${footer}</div>`); $('#modal').querySelectorAll('[data-pick]').forEach((b) => (b.onclick = () => onPick(+b.dataset.pick))); }
async function printDialog(f, preferred) {
  let to = f.printer_id || preferred || (S.d.printers.find((p) => p.kind === f.kind) || {}).id, chk = { text: '…', ok: true };
  const draw = () => {
    const p = pr(to), live = p && p.live.state !== 'unknown', free = p && ['idle'].includes(p.live.state);
    modal(`<div><h2>${esc(f.name)}</h2><p>${esc(f.material || '')}${f.secs ? ', ' + dur(f.secs) : ''}${f.grams ? ', ' + Math.round(f.grams) + unit(f) : ''}</p></div><div class="row" style="align-items:baseline;gap:10px;flex-wrap:nowrap">${dot(chk.ok ? '#1E8E4E' : '#D08700')}<span>${esc(chk.text)}</span></div>
    <div class="col" style="gap:8px" role="group" aria-label="Drucker wählen">${S.d.printers.map((x) => { const off = (f.printer_id && f.printer_id !== x.id) || x.kind !== f.kind; return `<button class="b opt ${to === x.id ? 'on' : ''}" ${off ? 'disabled' : ''} aria-pressed="${to === x.id}" data-pk="${x.id}">${esc(x.name)}<small>${off ? (x.kind !== f.kind ? 'Gesperrt: falsche Druckerart' : 'Gesperrt: Datei ist für den ' + esc(f.printer) + ' vorbereitet') : !f.printer_id ? 'Drucker in der Datei nicht erkannt, bitte selbst prüfen' : (STATUS[x.live.state] || STATUS.offline)[0]}</small></button>`; }).join('')}</div>
    <div class="row" style="justify-content:flex-end"><button class="b" data-a="close">Schließen</button>${!p ? '' : !live ? `<a class="b p" style="display:inline-flex;align-items:center;text-decoration:none" href="/v1/files/${f.id}/download">Datei laden</a>` : `<button class="b p" id="go">${free ? 'Jetzt drucken' : 'Einreihen'}</button>`}</div>`);
    $('#modal').querySelectorAll('[data-pk]').forEach((b) => (b.onclick = async () => { to = +b.dataset.pk; chk = await api('GET', `/files/${f.id}/check?printer_id=${to}`); draw(); }));
    const g = $('#go'); if (g) g.onclick = async () => { closeModal(); try { if (free) { await api('POST', `/printers/${to}/start`, { file_id: f.id }); S.view = 'printer'; S.pid = to; toast('Druck gestartet'); } else { await api('POST', '/queue', { file_id: f.id, printer_id: to }); toast('Eingereiht'); } await refresh(true); } catch (e) { toast(e.message, true); } };
  };
  if (to) chk = await api('GET', `/files/${f.id}/check?printer_id=${to}`).catch(() => chk);
  draw();
}

/* ───────── Aktionen ───────── */
const A = {
  close: closeModal,
  go: (d) => { S.view = d.v === 'system' && !(S.me && S.me.role === 'admin') ? 'account' : d.v; S.pid = null; refresh(true); scrollTo(0, 0); },
  printer: (d) => { S.view = 'printer'; S.pid = +d.id; S.scrub = null; S.d.temps = []; refresh(true); scrollTo(0, 0); },
  padd: () => printerForm(), pedit: (d) => printerForm(pr(d.id)),
  pause: (d) => act(() => api('POST', `/printers/${d.id}/pause`)),
  resume: (d) => act(() => api('POST', `/printers/${d.id}/resume`)),
  cancel: (d) => confirmBox('Druck wirklich abbrechen?', `Der Druck auf dem ${short(d.id)} lässt sich danach nicht fortsetzen.`, 'Druck abbrechen', () => act(() => api('POST', `/printers/${d.id}/cancel`))),
  clear: (d) => act(() => api('POST', `/printers/${d.id}/clear`)),
  startnext: (d) => act(() => api('POST', `/printers/${d.id}/start-next`), 'Druck gestartet'),
  pickfile: (d) => { S.view = 'files'; S.filter = String(d.id); refresh(true); },
  badd: batchForm, bact: (d) => act(() => api('POST', `/batches/${d.id}/${d.v}`), d.v === 'start' ? 'Serie gestartet' : ''),
  bdel: (d) => confirmBox('Serie löschen?', 'Die wartenden Stücke dieser Serie werden aus der Warteschlange entfernt. Der Verlauf bleibt.', 'Löschen', () => act(() => api('DELETE', '/batches/' + d.id), 'Serie gelöscht')),
  newjob: (d) => { S.view = 'files'; S.filter = d.id ? String(d.id) : 'all'; S.q = ''; refresh(true); },
  temp: (d) => act(() => api('POST', `/printers/${d.id}/temps`, { [d.k]: +d.t })),
  speed: (d, el) => act(() => api('POST', `/printers/${d.id}/speed`, { value: +el.value })),
  fan: (d, el) => act(() => api('POST', `/printers/${d.id}/fan`, { value: +el.value })),
  filter: (d) => { S.filter = d.v; refresh(true); }, cf: (d) => { S.cf = d.v; refresh(true); },
  search: (d, el) => { S.q = el.value; refresh(true); },
  upload: async (d, el) => { const fs = [...el.files]; el.value = ''; for (const f of fs) { const fd = new FormData(); fd.append('file', f); toast('Lade ' + f.name + ' hoch …'); try { await api('POST', '/files', fd); toast(f.name + ' hochgeladen'); } catch (e) { toast(f.name + ': ' + e.message, true); } } S.q = ''; S.filter = 'all'; refresh(true); },
  print: (d) => printDialog(S.d.files.find((f) => f.id === +d.id), S.filter !== 'all' ? +S.filter : null),
  fdel: (d) => confirmBox('Datei löschen?', S.d.files.find((f) => f.id === +d.id).name + ' wird auch aus der Warteschlange entfernt.', 'Löschen', () => act(() => api('DELETE', '/files/' + d.id))),
  qmove: (d) => act(() => api('POST', `/queue/${d.id}/move`, { dir: +d.v })), qdel: (d) => act(() => api('DELETE', '/queue/' + d.id)),
  copy: (d) => copy(d.v),
  look: (d) => { S.look = d.v; S.scrub = null; if (S.view === 'printer') mountCam(); else refresh(true); },
  live: () => { S.scrub = null; },
  scrub: (d, el) => { S.scrub = +el.value; },
  rot: (d) => { S.ang += +d.v; },
  uadd: () => userForm(), uedit: (d) => userForm(S.d.users.find((u) => u.id === +d.id)),
  udel: (d) => confirmBox('Benutzer löschen?', 'Das Konto kann sich danach nicht mehr anmelden.', 'Löschen', () => act(() => api('DELETE', '/users/' + d.id), 'Benutzer gelöscht')),
  nadd: () => notifyForm(), nedit: (d) => notifyForm(S.d.notify.channels.find((c) => c.id === +d.id)),
  ndel: (d) => confirmBox('Kanal löschen?', 'Danach kommen keine Nachrichten mehr dorthin.', 'Löschen', () => act(() => api('DELETE', '/notify/' + d.id), 'Kanal gelöscht')),
  ntest: (d) => act(() => api('POST', `/notify/${d.id}/test`), 'Testnachricht gesendet. Schau auf dem Handy oder im Dienst nach.'),
  me_pw: pwForm,
  app_install: async () => { if (!window.dcInstall) return; window.dcInstall.prompt(); await window.dcInstall.userChoice; window.dcInstall = null; $('#inst') && ($('#inst').hidden = true); },
  backup: () => act(() => api('POST', '/system/backup'), 'Sicherung erstellt'),
  madd: () => matForm(), medit: (d) => matForm(S.d.materials.find((m) => m.id === +d.id)), massign: (d) => assignForm(S.d.materials.find((m) => m.id === +d.id)), mweigh: (d) => weighForm(S.d.materials.find((m) => m.id === +d.id)),
  mweighpick: () => pickDialog('Was liegt auf der Waage?', 'Wähle die Spule oder Flasche. Die Waage kennt nur das Gewicht.', S.d.materials.map((m) => [m.material + ' ' + m.color_name, 'Rest laut Liste: ' + Math.round(m.left) + unit(m) + ', ' + where(m)[1]]), (n) => weighForm(S.d.materials[n]), '<button class="b" data-a="madd2">Material hinzufügen</button>'),
  madd2: () => matForm(),
  dadd: () => dryForm(), dedit: (d) => dryForm(S.d.dryers.find((x) => x.id === +d.id)),
  padd2: () => partForm(), cadd: () => careForm(),
  cdone: (d) => act(() => api('POST', `/care/${d.id}/done`), 'Erledigt'), cdel: (d) => confirmBox('Eintrag löschen?', 'Die Aufgabe wird nicht mehr angezeigt.', 'Löschen', () => act(() => api('DELETE', '/care/' + d.id))),
  pn: (d) => { const t = S.d.parts.find((x) => x.id === +d.id); act(() => api('PUT', '/parts/' + d.id, { name: t.name, printer_id: t.printer_id, n: Math.max(0, t.n + +d.v), min_n: t.min_n })); },
  pdel: (d) => confirmBox('Ersatzteil löschen?', S.d.parts.find((x) => x.id === +d.id).name, 'Löschen', () => act(() => api('DELETE', '/parts/' + d.id))),
};
function dryForm(d) { form({ title: d ? 'Trockner bearbeiten' : 'Trockner hinzufügen', text: 'Hier liegt Filament, das trocken bleiben soll.', v: d ? { ...d } : { name: '', temp: 50 }, fields: [{ key: 'name', label: 'Name', need: 1, wide: 1 }, { key: 'temp', label: 'Temperatur in °C (0 = ohne Heizung)', type: 'number', wide: 1 }], save: async (x) => { const b = { name: x.name, temp: Math.min(90, +x.temp || 0) }; d ? await api('PUT', '/dryers/' + d.id, b) : await api('POST', '/dryers', b); }, del: d ? () => api('DELETE', '/dryers/' + d.id) : null }); }
function partForm() { form({ title: 'Ersatzteil hinzufügen', text: 'Sinkt der Vorrat auf das Minimum, erscheint ein Hinweis.', v: { name: '', printer_id: '', n: 1, min_n: 1 }, fields: [{ key: 'name', label: 'Teil', need: 1, wide: 1 }, { key: 'printer_id', label: 'Passt für', wide: 1, opts: [['', 'Alle'], ...S.d.printers.map((p) => [String(p.id), p.short])] }, { key: 'n', label: 'Vorrat', type: 'number' }, { key: 'min_n', label: 'Mindestens', type: 'number' }], save: (x) => api('POST', '/parts', { name: x.name, printer_id: x.printer_id ? +x.printer_id : null, n: +x.n || 0, min_n: +x.min_n || 0 }) }); }
function careForm() { if (!S.d.printers.length) return toast('Lege zuerst einen Drucker an.', true); form({ title: 'Wartung oder Kalibrierung hinzufügen', text: 'Gezählt werden die Druckstunden des Druckers.', v: { name: '', kind: 'care', printer_id: String(S.d.printers[0].id), every: 100 }, fields: [{ key: 'kind', label: 'Art', wide: 1, opts: [['care', 'Wartung'], ['cal', 'Kalibrierung']] }, { key: 'name', label: 'Aufgabe', need: 1, wide: 1 }, { key: 'printer_id', label: 'Drucker', wide: 1, opts: S.d.printers.map((p) => [String(p.id), p.short]) }, { key: 'every', label: 'Alle wie viele Druckstunden', type: 'number', wide: 1 }], save: (x) => api('POST', '/care', { name: x.name, kind: x.kind, printer_id: +x.printer_id, every: Math.max(1, +x.every || 1) }) }); }

/* ───────── Start ───────── */
async function start() {
  $('#login').hidden = true; $('#shell').hidden = false;
  try { S.me = await api('GET', '/me'); } catch (e) { return; }
  await refresh(true);
  clearInterval(start.t); start.t = setInterval(() => refresh(false), 3000);
}
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); window.dcInstall = e; const b = $('#inst'); if (b) b.hidden = false; });
setInterval(() => { $('#clock').textContent = new Date().toLocaleString('de-AT', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' }); }, 1000);
(async () => { try { const s = await api('GET', '/session'); s.logged_in ? start() : showLogin(); $('#logout').hidden = !s.auth_required; } catch (e) { document.body.innerHTML = '<p style="padding:24px">Der Server antwortet nicht.</p>'; } })();

if ('serviceWorker' in navigator) addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
