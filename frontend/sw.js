/* Service Worker der Drucker-Cloud: macht die Oberfläche installierbar und lädt die Programmdateien schnell.
   Daten (/v1, /api) gehen NIE durch den Zwischenspeicher, damit du nie veraltete Druckerstände siehst. */
const CACHE = 'drucker-cloud-v3';
const SHELL = ['/', '/index.html', '/style.css', '/app.js', '/preview3d.js', '/manifest.webmanifest', '/icons/icon-192.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/v1') || u.pathname.startsWith('/api') || u.pathname === '/health') return;
  // Erst das Netz (immer aktuell), nur ohne Verbindung die gespeicherte Kopie.
  e.respondWith(fetch(e.request).then((r) => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); } return r; }).catch(() => caches.match(e.request).then((m) => m || caches.match('/'))));
});
