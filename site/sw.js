// Service worker (SPECS §6):
// - Estructura de la app: cache-first. En segundo plano se revalida, así que
//   un despliegue nuevo se ve en la siguiente visita.
// - data/agenda.json (índice) y data/eventos/<id>.json (fichas): network-first;
//   si no hay red, la última copia guardada, marcada con X-Agenda-Origen: cache.
//   Sin conexión solo están las fichas que ya se han abierto. Al llegar un índice
//   nuevo se borran de la caché las fichas de eventos que ya no están.
// - Fichas y fotos de los Imprescindibles (planes/fichas/<id>.json, planes/fotos/): no van en
//   SHELL; pasan por cache-first al abrirlas y se renuevan al subir VERSION (caché nueva).
// - Teselas de OSM y otros orígenes: no pasan por aquí.
// Sube VERSION al cambiar la lista SHELL o el formato de los datos, y al volver a importar
// planes/planes.json (pipeline/tools/importar_anillo_verde.py) o planes/imprescindibles.json
// (pipeline/tools/importar_imprescindibles.py, también con --wikimedia), que van en la caché de la app.

// Al subirla, cambia también el ?v= de todas las URL de JS, CSS y JSON de la app
// (index.html, los import de js/, i18n.js, planes.js, map.js y SHELL): lo vigila test_versions.py.
const VERSION = 'v31'; // v31: el recuento de visitas no se para con «No rastrear» ni GPC
const SHELL_CACHE = `agenda-shell-${VERSION}`;
const DATA_CACHE = 'agenda-data';
const DATA_PATH = 'data/agenda.json';
const DETAILS_DIR = 'data/eventos/';

const SHELL = [
  './',
  'index.html',
  'manifest.webmanifest',
  'css/main.css?v=31',
  'js/theme-init.js?v=31',
  'js/boot.js?v=31',
  'js/app.js?v=31',
  'js/dates.js?v=31',
  'js/detail.js?v=31',
  'js/dom.js?v=31',
  'js/dragscroll.js?v=31',
  'js/filters.js?v=31',
  'js/i18n.js?v=31',
  'js/ics.js?v=31',
  'js/map.js?v=31',
  'js/geo.js?v=31',
  'js/locate.js?v=31',
  'js/planes.js?v=31',
  'js/render.js?v=31',
  'js/state.js?v=31',
  'js/stats.js?v=31',
  'i18n/es.json?v=31',
  'i18n/eu.json?v=31',
  'planes/planes.json?v=31',
  'planes/imprescindibles.json?v=31',
  'icons/sprite.svg',
  'fonts/big-shoulders-display-800-latin.woff2',
  'icons/favicon.svg',
  'icons/icon-192.png',
];

// cache: 'reload' salta la caché HTTP del navegador: si no, una versión nueva podría
// guardar ficheros de la anterior (p. ej. un index.html nuevo con un es.json viejo).
self.addEventListener('install', (event) => {
  const requests = SHELL.map((path) => new Request(path, { cache: 'reload' }));
  event.waitUntil(caches.open(SHELL_CACHE).then((cache) => cache.addAll(requests)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith('agenda-shell-') && k !== SHELL_CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

// Borra de la caché las fichas de eventos que ya no están en el índice.
async function pruneDetails(cache, index) {
  const ids = new Set((index.eventos || []).map((e) => e.id));
  for (const request of await cache.keys()) {
    const path = new URL(request.url).pathname;
    const at = path.indexOf(`/${DETAILS_DIR}`);
    if (at === -1) continue;
    const id = decodeURIComponent(path.slice(at + DETAILS_DIR.length + 1).replace(/\.json$/, ''));
    if (!ids.has(id)) await cache.delete(request);
  }
}

async function networkFirstData(event, request, cacheKey) {
  const cache = await caches.open(DATA_CACHE);
  try {
    const response = await fetch(request, { cache: 'no-cache' });
    if (response.ok) {
      await cache.put(cacheKey, response.clone());
      if (cacheKey === DATA_PATH) {
        event.waitUntil(response.clone().json().then((index) => pruneDetails(cache, index)).catch(() => {}));
      }
      return response;
    }
    throw new Error(`HTTP ${response.status}`);
  } catch (error) {
    const cached = await cache.match(cacheKey);
    if (!cached) throw error;
    const headers = new Headers(cached.headers);
    headers.set('X-Agenda-Origen', 'cache');
    return new Response(cached.body, { status: 200, statusText: 'OK', headers });
  }
}

async function cacheFirst(event, request, cacheKey = request) {
  const cache = await caches.open(SHELL_CACHE);
  const cached = await cache.match(cacheKey, { ignoreSearch: request.mode === 'navigate' });
  // no-cache: revalida con el servidor, para no guardar aquí una copia vieja de la caché HTTP.
  const refresh = fetch(request, { cache: 'no-cache' }).then((response) => {
    if (response.ok && response.type === 'basic') cache.put(cacheKey, response.clone());
    return response;
  });
  if (cached) {
    event.waitUntil(refresh.catch(() => {}));
    return cached;
  }
  return refresh;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Sonda del puente de mudanza (app.js, checkMoved): siempre a la red, nunca a la caché.
  if (url.searchParams.has('mudanza')) return;

  if (url.pathname.endsWith(`/${DATA_PATH}`)) {
    event.respondWith(networkFirstData(event, request, DATA_PATH));
  } else if (url.pathname.includes(`/${DETAILS_DIR}`)) {
    event.respondWith(networkFirstData(event, request, url.pathname));
  } else if (request.mode === 'navigate') {
    event.respondWith(cacheFirst(event, request, new URL('index.html', self.registration.scope).href));
  } else {
    event.respondWith(cacheFirst(event, request));
  }
});
