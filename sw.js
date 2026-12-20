// Curiozera: cache para abrir rápido e notificações do vídeo do dia (enviadas pelo server.py do PC).
const CACHE = 'curiozera-v2';
const ASSETS = ['./', 'index.html', 'styles.css', 'app.js', 'config.js', 'sync.js',
  'icon-192.png', 'badge-96.png', 'manifest.webmanifest'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS.map((url) => new Request(url, { cache: 'reload' })))));
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((k) => k.startsWith('curiozera-v') && k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});

// Rede primeiro; vídeos e API nunca vão para o cache
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.includes('/api/')
      || url.pathname.endsWith('.mp4')) return;
  e.respondWith(
    fetch(e.request, { cache: 'no-cache' })
      .then((res) => { const copia = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copia)); return res; })
      .catch(() => caches.match(e.request).then((r) => r || caches.match(e.request, { ignoreSearch: true })))
  );
});

// Push: { title, body, tag, acoes, data }
self.addEventListener('push', (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { d = { body: e.data && e.data.text() }; }
  const actions = d.acoes ? [{ action: 'aprovar', title: '✅ Aprovar' }, { action: 'ver', title: '👀 Ver vídeo' }] : [];
  e.waitUntil((async () => {
    await self.registration.showNotification(d.title || 'Curiozera', {
      body: d.body || '', tag: d.tag || 'curiozera', renotify: true, requireInteraction: Boolean(d.acoes),
      vibrate: [200, 100, 200], icon: 'icon-192.png', badge: 'badge-96.png', actions, data: { data: d.data },
    });
    const abertos = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    abertos.forEach((c) => c.postMessage({ tipo: 'push' }));
  })());
});

// "Aprovar" direto na notificação: grava no Gist com a configuração guardada pelo app
async function aprovarPelaNotificacao(data) {
  const c = await caches.open('curiozera-config');
  const r = await c.match('config');
  if (!r) throw new Error('sem config');
  const { token, gistId } = await r.json();
  const url = `https://api.github.com/gists/${gistId}`;
  const h = { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}` };
  const gist = await (await fetch(url, { headers: h, cache: 'no-store' })).json();
  let dec = {};
  try { dec = JSON.parse(gist.files['decisoes.json']?.content || '{}') || {}; } catch { dec = {}; }
  dec[data] = { acao: 'aprovar', ts: Date.now() };
  const res = await fetch(url, { method: 'PATCH', headers: { ...h, 'Content-Type': 'application/json' },
    body: JSON.stringify({ files: { 'decisoes.json': { content: JSON.stringify(dec, null, 1) } } }) });
  if (!res.ok) throw new Error(`erro ${res.status}`);
}

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const data = e.notification.data?.data;
  e.waitUntil((async () => {
    if (e.action === 'aprovar' && data) {
      try {
        await aprovarPelaNotificacao(data);
        await self.registration.showNotification('👍 Aprovado', { body: 'Vai para o Instagram no horário marcado.',
          tag: 'aprovado', icon: 'icon-192.png', badge: 'badge-96.png' });
        return;
      } catch { /* cai no app */ }
    }
    const escopo = self.registration.scope;
    const abertos = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    const app = abertos.find((c) => c.url.startsWith(escopo));
    if (app) { app.postMessage({ tipo: 'push' }); return app.focus(); }
    return self.clients.openWindow(escopo);
  })());
});
