// Service worker (SPECS §6):
// - Estructura de la app: cache-first. En segundo plano se revalida, así que
//   un despliegue nuevo se ve en la siguiente visita.
// - data/agenda.json (índice) y data/eventos/<id>.json (fichas): network-first;
//   si no hay red, la última copia guardada, marcada con X-Agenda-Origen: cache.
//   Sin conexión solo están las fichas que ya se han abierto. Al llegar un índice
//   nuevo se borran de la caché las fichas de eventos que ya no están.
// - planes/imprescindibles.json (Imprescindibles y «Comer y beber»): network-first, sin ?v=,
//   como el índice de la agenda: crece con la cola de lugares sin subir VERSION (SPECS §12,
//   15-12-2026). Sin red, la última copia.
// - planes/destacados.json (Destacados de «Planes»): en SHELL, con ?v=, como planes.json; se
//   importa a mano (importar_destacados.py) y después se sube VERSION.
// - Fichas y fotos de los lugares y las citas (planes/fichas/<id>.json, planes/fotos/): no van en SHELL;
//   pasan por cache-first al abrirlas. Un lugar nuevo es una URL nueva y el nombre de cada foto
//   lleva un hash de su contenido; las fichas se renuevan al subir VERSION (caché nueva).
// - data/tiempo.json (el tiempo, Euskalmet): network-first, como el índice; sin red, la última
//   copia (la web decide si aún sirve por su «generado», js/tiempo.js).
// - Navegaciones: solo la portada (la raíz del alcance o index.html, con cualquier ?query) va
//   cache-first, y solo se guarda como portada una respuesta text/html. Las demás (una foto
//   abierta en otra pestaña, un JSON, sw.js…) no pasan por aquí: red, sin caché (SPECS §12, 18-12-2026).
// - Teselas de OSM y otros orígenes: no pasan por aquí.
// Sube VERSION al cambiar la lista SHELL o el formato de los datos, y al volver a importar
// planes/planes.json (pipeline/tools/importar_anillo_verde.py), que va en la caché de la app.

// Al subirla, usa pipeline/tools/subir_version.py: cambia VERSION y el ?v= de todas las URL de JS, CSS y JSON de la
// app (index.html, los import de js/, i18n.js, planes.js, map.js y SHELL); lo vigila test_versions.py.
const VERSION = 'v54'; // v54: Destacados en rojo. v53: Fichas completas de Destacados. v52: Destacados en Planes
const SHELL_CACHE = `agenda-shell-${VERSION}`;
const DATA_CACHE = 'agenda-data';
const DATA_PATH = 'data/agenda.json';
const DETAILS_DIR = 'data/eventos/';
const PLACES_PATH = 'planes/imprescindibles.json';
const WEATHER_PATH = 'data/tiempo.json';

const SHELL = [
  './',
  'index.html',
  'manifest.webmanifest',
  'css/main.css?v=54',
  'js/theme-init.js?v=54',
  'js/boot.js?v=54',
  'js/app.js?v=54',
  'js/citas.js?v=54',
  'js/dates.js?v=54',
  'js/detail.js?v=54',
  'js/dom.js?v=54',
  'js/dragscroll.js?v=54',
  'js/filters.js?v=54',
  'js/i18n.js?v=54',
  'js/ics.js?v=54',
  'js/map.js?v=54',
  'js/geo.js?v=54',
  'js/locate.js?v=54',
  'js/planes.js?v=54',
  'js/render.js?v=54',
  'js/state.js?v=54',
  'js/stats.js?v=54',
  'js/tiempo.js?v=54',
  'i18n/es.json?v=54',
  'i18n/eu.json?v=54',
  'i18n/en.json?v=54',
  'i18n/fr.json?v=54',
  'planes/planes.json?v=54',
  'planes/destacados.json?v=54',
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
  let response = null;
  try {
    response = await fetch(request, { cache: 'no-cache' });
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
    // Sin copia: la respuesta tal cual (un 404, p. ej. sin tiempo.json) o el fallo de red.
    if (!cached) {
      if (response) return response;
      throw error;
    }
    const headers = new Headers(cached.headers);
    headers.set('X-Agenda-Origen', 'cache');
    return new Response(cached.body, { status: 200, statusText: 'OK', headers });
  }
}

// canStore decide qué respuestas se guardan bajo cacheKey.
async function cacheFirst(event, request, cacheKey = request, canStore = (response) => response.ok && response.type === 'basic') {
  const cache = await caches.open(SHELL_CACHE);
  const cached = await cache.match(cacheKey);
  // no-cache: revalida con el servidor, para no guardar aquí una copia vieja de la caché HTTP.
  // El put se espera dentro de la promesa que va a waitUntil, para no perder la copia nueva.
  const refresh = fetch(request, { cache: 'no-cache' }).then(async (response) => {
    if (canStore(response)) await cache.put(cacheKey, response.clone());
    return response;
  });
  if (cached) {
    event.waitUntil(refresh.catch(() => {}));
    return cached;
  }
  return refresh;
}

// La portada: la raíz del alcance o index.html, con cualquier ?query (vista, lang…).
function isAppPage(url) {
  const scope = new URL(self.registration.scope).pathname;
  return url.pathname === scope || url.pathname === `${scope}index.html`;
}

// Solo se guarda como portada lo que es HTML: nunca una foto, un JSON o una página de error.
function isAppHtml(response) {
  const type = response.headers.get('Content-Type') || '';
  return response.ok && response.type === 'basic' && type.startsWith('text/html');
}

function navigate(event, request) {
  return cacheFirst(event, request, new URL('index.html', self.registration.scope).href, isAppHtml);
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
  } else if (url.pathname.endsWith(`/${WEATHER_PATH}`)) {
    event.respondWith(networkFirstData(event, request, WEATHER_PATH));
  } else if (url.pathname.endsWith(`/${PLACES_PATH}`)) {
    event.respondWith(networkFirstData(event, request, PLACES_PATH));
  } else if (url.pathname.includes(`/${DETAILS_DIR}`)) {
    event.respondWith(networkFirstData(event, request, url.pathname));
  } else if (request.mode === 'navigate') {
    // Otra navegación (una foto, un JSON…): sin respondWith, el navegador va a la red y, sin
    // conexión, da su error normal en lugar de la portada.
    if (isAppPage(url)) event.respondWith(navigate(event, request));
  } else {
    event.respondWith(cacheFirst(event, request));
  }
});
