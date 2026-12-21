// Mapa con Leaflet (SPECS §4.5). Se carga de forma diferida: solo cuando se
// muestra el mapa o una ficha con coordenadas.

import { h, icon } from './dom.js?v=53';
import { t, pick, pickLang, plural, langIfOther } from './i18n.js?v=53';

const LEAFLET_JS = 'vendor/leaflet/leaflet.js?v=53';
const LEAFLET_CSS = 'vendor/leaflet/leaflet.css?v=53';
const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const BILBAO = [43.2603, -2.9334];

let leafletPromise = null;

function loadLeaflet() {
  if (!leafletPromise) {
    leafletPromise = new Promise((resolve, reject) => {
      const css = document.createElement('link');
      css.rel = 'stylesheet';
      css.href = LEAFLET_CSS;
      document.head.append(css);
      const script = document.createElement('script');
      script.src = LEAFLET_JS;
      script.onload = () => resolve(window.L);
      script.onerror = () => {
        leafletPromise = null;
        reject(new Error('No se ha podido cargar Leaflet'));
      };
      document.head.append(script);
    });
  }
  return leafletPromise;
}

// Atribución de OSM y, como el pie no se ve en el modo mapa del móvil, también de las dos fuentes
// de datos, abreviadas para que no tapen el mapa (los nombres completos están en el pie).
const EXT = 'target="_blank" rel="noopener noreferrer"';
const nowrap = (text) => text.replaceAll(' ', '\u00a0');
function attribution() {
  return `<a href="https://www.openstreetmap.org/copyright" ${EXT}>${t('map.attribution')}</a>`
    + ` · ${t('footer.data')} <a href="https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural" ${EXT}>${t('map.sourceBilbao')}</a> (${nowrap(t('footer.license'))}),`
    + ` <a href="https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/" ${EXT}>${t('map.sourceKulturklik')}</a> (${nowrap(t('footer.licenseKulturklik'))})`;
}

// Solo las teselas: para los lugares propios, cuyos datos (selección y OSM) se citan en su ficha.
function tilesAttribution() {
  return `<a href="https://www.openstreetmap.org/copyright" ${EXT}>${t('map.attribution')}</a>`;
}

// En «Planes»: OSM y el Ayuntamiento, cuyos datos abiertos dan los recorridos (CC BY 3.0 ES).
function planAttribution(sourceUrl) {
  return `<a href="https://www.openstreetmap.org/copyright" ${EXT}>${t('map.attribution')}</a>`
    + ` · ${t('footer.data')} <a href="${sourceUrl}" ${EXT}>${t('footer.source')}</a> (${nowrap(t('footer.license'))})`;
}

// Los minimapas son decorativos: sus enlaces siguen siendo pulsables, pero no entran en la tabulación.
function removeAttributionTabStops(map) {
  const container = map.attributionControl.getContainer();
  for (const link of container.querySelectorAll('a')) link.setAttribute('tabindex', '-1');
}

// En el mapa de «Planes» hay datos de varios conjuntos del Ayuntamiento (Anillo Verde, Lugares de
// interés turístico): se enlaza su catálogo en datos.gob.es; cada ficha enlaza el suyo.
const PLAN_SOURCE = 'https://datos.gob.es/es/catalogo?publisher_display_name=Ayuntamiento+de+Bilbao';

function tileLayer(L) {
  return L.tileLayer(TILES, { maxZoom: 19 });
}

const coordKey = (coords) => coords.join(',');

function groupByCoords(events) {
  const groups = new Map();
  for (const event of events) {
    if (!event.coords) continue;
    const key = coordKey(event.coords);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(event);
  }
  return groups;
}

function markerElement(group) {
  const cats = new Set(group.map((e) => e.categoria));
  const el = h('span', { class: 'marker', 'data-cat': cats.size === 1 ? group[0].categoria : 'otros' },
    group.length > 1 ? h('span', { class: 'marker__count' }, group.length) : icon(`cat-${group[0].categoria}`, 'icon marker__icon'));
  return el;
}

function placeName(group) {
  const first = group[0];
  return pick(first.lugar) || pick(first.direccion) || '';
}

function popupContent(group) {
  const first = group[0];
  const place = pickLang(first.lugar) || pickLang(first.direccion);
  return h('div', { class: 'popup' },
    h('p', { class: 'popup__place', lang: langIfOther(place?.lang) }, place?.text ?? ''),
    h('ul', { class: 'popup__list', role: 'list' }, group.map((event) => {
      const title = pickLang(event.titulo);
      return h('li', { 'data-cat': event.categoria },
        h('a', { class: 'popup__link', href: `#/evento/${event.id}`, 'data-event': event.id },
          h('span', { class: 'popup__cat' }, icon(`cat-${event.categoria}`, 'icon icon--sm'), t(`cat.${event.categoria}`)),
          h('span', { class: 'popup__title', lang: langIfOther(title?.lang) }, title?.text ?? '')));
    })));
}

// Salida de un recorrido: marcador del tipo de plan.
function startElement(plan) {
  return h('span', { class: 'marker', 'data-cat': plan.tipo }, icon('i-planes', 'icon marker__icon'));
}

// Lugar (Imprescindible, «Comer y beber» o una gran cita con punto): marcador más pequeño, porque
// en el centro hay muchos juntos.
const PLACE_ICON = { comer: 'i-comer', destacado: 'i-cita' };
function placeElement(plan, small = true) {
  return h('span', { class: small ? 'marker marker--sm' : 'marker', 'data-cat': plan.tipo },
    icon(PLACE_ICON[plan.tipo] || 'i-landmark', 'icon marker__icon'));
}

const placeIcon = (L, plan) => L.divIcon({ html: placeElement(plan), className: 'marker-wrap', iconSize: [28, 28], iconAnchor: [14, 14] });

function routeLine(L, plan, index, extra = {}) {
  return L.polyline(plan.trazado, {
    className: `route route--${index % 2 ? 'b' : 'a'}`,
    weight: 5,
    opacity: 1,
    lineJoin: 'round',
    ...extra,
  });
}

// Control «Dónde estoy»: un botón en una .leaflet-bar, debajo del zoom.
function locateControl(L, onClick) {
  const Control = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const bar = h('div', { class: 'leaflet-bar leaflet-control locate-control' });
      const button = h('button', { class: 'locate-button', type: 'button', 'aria-pressed': 'false', 'aria-label': t('locate.button'), title: t('locate.button') },
        icon('i-locate', 'icon locate-button__icon'));
      button.addEventListener('click', onClick);
      bar.append(button);
      L.DomEvent.disableClickPropagation(bar);
      L.DomEvent.disableScrollPropagation(bar);
      this.button = button;
      return bar;
    },
  });
  return new Control();
}

/**
 * Mapa principal. `onHighlight(ids)` se llama al pasar el ratón o el foco por un marcador.
 * `onLocate()`: se ha pulsado «Dónde estoy» (si no se pasa, el control no se pinta).
 */
export async function createMainMap(container, { onHighlight, onLocate = null }) {
  const L = await loadLeaflet();
  const map = L.map(container, { zoomControl: true, attributionControl: true }).setView(BILBAO, 13);
  map.attributionControl.setPrefix(false);
  let currentAttribution = attribution();
  map.attributionControl.addAttribution(currentAttribution);
  tileLayer(L).addTo(map);
  const locate = onLocate ? locateControl(L, onLocate).addTo(map) : null;
  // Punto de la persona, precisión y radio de «Cerca de mí»: no interactivos (no reciben foco).
  const youLayer = L.layerGroup().addTo(map);
  let radiusCircle = null;
  const layer = L.layerGroup().addTo(map);
  let markers = new Map(); // id de evento → marcador
  let lastKey = '';

  function update(events) {
    const groups = groupByCoords(events);
    const key = [...groups.keys()].sort().join('|') + events.map((e) => e.id).join();
    if (key === lastKey) return;
    lastKey = key;
    layer.clearLayers();
    markers = new Map();
    const bounds = [];
    for (const group of groups.values()) {
      const ids = group.map((e) => e.id);
      const title = `${placeName(group)} — ${plural('results', group.length)}`;
      const marker = L.marker(group[0].coords, {
        icon: L.divIcon({ html: markerElement(group), className: 'marker-wrap', iconSize: [36, 36], iconAnchor: [18, 18], popupAnchor: [0, -16] }),
        title,
        alt: title,
        riseOnHover: true,
      });
      marker.bindPopup(() => popupContent(group), { maxWidth: 280, minWidth: 200 });
      marker.on('mouseover', () => onHighlight(ids));
      marker.on('mouseout', () => onHighlight([]));
      marker.addTo(layer);
      // Leaflet no emite focus/blur en los marcadores: se escuchan en el DOM.
      marker.getElement()?.addEventListener('focus', () => onHighlight(ids));
      marker.getElement()?.addEventListener('blur', () => onHighlight([]));
      for (const id of ids) markers.set(id, marker);
      bounds.push(group[0].coords);
    }
    // Con «Cerca de mí», se encuadra el círculo del radio, no solo los marcadores.
    if (radiusCircle) map.fitBounds(radiusCircle.getBounds(), { padding: [16, 16] });
    else if (bounds.length === 1) map.setView(bounds[0], 16);
    else if (bounds.length) map.fitBounds(bounds, { padding: [32, 32], maxZoom: 16 });
    else map.setView(BILBAO, 13);
  }

  // ---------- «Dónde estoy» ----------
  // `you` = { pos, accuracy, radius } o null. El mapa no persigue a la persona: solo se centra
  // cuando se pide (`center`), una vez al activar.
  function setYou(you, { center = false } = {}) {
    youLayer.clearLayers();
    radiusCircle = null;
    if (!you) return;
    if (you.radius) {
      radiusCircle = L.circle(you.pos, { radius: you.radius, className: 'you-radius', interactive: false }).addTo(youLayer);
    }
    // Con más de 1 km de error, el círculo taparía media ciudad.
    if (you.accuracy && you.accuracy <= 1000) {
      L.circle(you.pos, { radius: you.accuracy, className: 'you-accuracy', interactive: false }).addTo(youLayer);
    }
    L.circleMarker(you.pos, { radius: 8, className: 'you-dot', interactive: false }).addTo(youLayer);
    if (center) {
      if (radiusCircle) map.fitBounds(radiusCircle.getBounds(), { padding: [16, 16] });
      else map.setView(you.pos, 16);
    }
  }

  function setLocateState({ pressed, busy }) {
    const button = locate?.button;
    if (!button) return;
    button.setAttribute('aria-pressed', String(pressed));
    if (busy) button.setAttribute('aria-busy', 'true');
    else button.removeAttribute('aria-busy');
  }

  let highlighted = null;
  function highlight(id) {
    const marker = id ? markers.get(id) : null;
    if (marker === highlighted) return;
    highlighted?.getElement()?.classList.remove('marker-wrap--hl');
    highlighted?.setZIndexOffset(0);
    highlighted = marker;
    marker?.getElement()?.classList.add('marker-wrap--hl');
    marker?.setZIndexOffset(1000);
  }

  // ---------- Recorridos («Planes») ----------
  // `drawn`: los que se dibujan (las etapas); `parts(id)`: lo que se resalta para un plan
  // (el completo resalta sus etapas). Al pulsar una línea o una salida, `onOpen(id)`.
  const routes = L.layerGroup().addTo(map);
  let lines = new Map(); // id → { line, marker }
  let routesKey = '';
  let partsOf = () => [];
  let mode = 'eventos';
  // ¿Hay en el mapa algún plan del Ayuntamiento (Imprescindibles del RDF o paseos)? Si solo hay
  // lugares propios («Comer y beber»), se cita solo OSM; sus fichas citan su selección y OSM.
  let cityPlans = true;

  function refreshAttribution() {
    map.attributionControl.removeAttribution(currentAttribution);
    currentAttribution = mode !== 'planes' ? attribution() : cityPlans ? planAttribution(PLAN_SOURCE) : tilesAttribution();
    map.attributionControl.addAttribution(currentAttribution);
  }

  function setMode(next) {
    if (next === mode) return;
    mode = next;
    refreshAttribution();
  }

  function showRoutes(drawn, { parts, onOpen } = {}) {
    const key = drawn ? drawn.map((p) => p.id).join() : '';
    if (key === routesKey) return;
    routesKey = key;
    routes.clearLayers();
    lines = new Map();
    partsOf = parts || (() => []);
    const fromCity = !drawn?.length || drawn.some((plan) => plan.fuente_url);
    if (fromCity !== cityPlans) {
      cityPlans = fromCity;
      refreshAttribution();
    }
    if (!drawn?.length) return;
    const bounds = L.latLngBounds([]);
    let routeIndex = 0;
    drawn.forEach((plan) => {
      const place = !plan.trazado;
      const title = place ? pick(plan.titulo) : `${pick(plan.titulo)} — ${pick(plan.salida.nombre)}`;
      let line = null;
      if (!place) {
        line = routeLine(L, plan, routeIndex).addTo(routes);
        routeIndex += 1;
        line.on('click', () => onOpen(plan.id));
        line.on('mouseover', () => { highlightRoute(plan.id); onHighlight([plan.id]); });
        line.on('mouseout', () => { highlightRoute(null); onHighlight([]); });
      }
      const marker = L.marker(place ? plan.coords : plan.salida.coords, {
        icon: place ? placeIcon(L, plan)
          : L.divIcon({ html: startElement(plan), className: 'marker-wrap', iconSize: [36, 36], iconAnchor: [18, 18] }),
        title,
        alt: title,
        riseOnHover: true,
      }).addTo(routes);
      marker.on('click', () => onOpen(plan.id));
      marker.on('mouseover', () => { highlightRoute(plan.id); onHighlight([plan.id]); });
      marker.on('mouseout', () => { highlightRoute(null); onHighlight([]); });
      // Leaflet solo trata Enter en los marcadores con popup: estos abren la ficha.
      marker.getElement()?.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        onOpen(plan.id);
      });
      marker.getElement()?.addEventListener('focus', () => { highlightRoute(plan.id); onHighlight([plan.id]); });
      marker.getElement()?.addEventListener('blur', () => { highlightRoute(null); onHighlight([]); });
      lines.set(plan.id, { line, marker });
      if (line) bounds.extend(line.getBounds());
      else bounds.extend(marker.getLatLng());
    });
    map.fitBounds(bounds, { padding: [24, 24] });
  }

  // Resalta un plan (o nada, con null). Con `fit`, el mapa se ajusta a él.
  let highlightedRoutes = [];
  function highlightRoute(id, { fit = false } = {}) {
    const ids = id ? (lines.has(id) ? [id] : partsOf(id)) : [];
    for (const item of highlightedRoutes) {
      item.line?.getElement()?.classList.remove('route--hl');
      item.marker.getElement()?.classList.remove('marker-wrap--hl');
    }
    for (const item of lines.values()) item.line?.getElement()?.classList.toggle('route--dim', ids.length > 0 && !ids.some((i) => lines.get(i) === item));
    highlightedRoutes = ids.map((i) => lines.get(i)).filter(Boolean);
    const bounds = L.latLngBounds([]);
    for (const item of highlightedRoutes) {
      item.line?.getElement()?.classList.add('route--hl');
      item.line?.bringToFront();
      item.marker.getElement()?.classList.add('marker-wrap--hl');
      item.marker.setZIndexOffset(1000);
      bounds.extend(item.line ? item.line.getBounds() : item.marker.getLatLng());
    }
    for (const item of lines.values()) if (!highlightedRoutes.includes(item)) item.marker.setZIndexOffset(0);
    if (!fit || !bounds.isValid()) return;
    // Un lugar solo: se centra con un zoom de calle (fitBounds de un punto acercaría al máximo).
    if (highlightedRoutes.length === 1 && !highlightedRoutes[0].line) map.setView(bounds.getCenter(), Math.max(map.getZoom(), 16));
    else map.fitBounds(bounds, { padding: [24, 24] });
  }

  // Tras cambiar de idioma: atribución y títulos de los marcadores.
  function relabel() {
    if (locate?.button) {
      locate.button.setAttribute('aria-label', t('locate.button'));
      locate.button.title = t('locate.button');
    }
    refreshAttribution();
    // null y no '': '' es la clave de «nada que dibujar», y con ella update([]) y
    // showRoutes(null) saldrían sin limpiar los marcadores que siguen en el mapa.
    lastKey = null;
    routesKey = null;
  }

  return {
    update,
    highlight,
    relabel,
    setMode,
    showRoutes,
    highlightRoute,
    setYou,
    setLocateState,
    invalidate: () => map.invalidateSize(),
  };
}

// Minimapa de la ficha: estático, decorativo (la dirección ya está en texto).
export async function renderMiniMap(container, event) {
  const L = await loadLeaflet();
  if (!container.isConnected) return;
  const map = L.map(container, {
    zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false,
    boxZoom: false, keyboard: false, touchZoom: false, tap: false,
  }).setView(event.coords, 16);
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution(attribution());
  removeAttributionTabStops(map);
  tileLayer(L).addTo(map);
  L.marker(event.coords, {
    icon: L.divIcon({ html: markerElement([event]), className: 'marker-wrap', iconSize: [36, 36], iconAnchor: [18, 18] }),
    interactive: false,
    keyboard: false,
  }).addTo(map);
}

// Minimapa de la ficha de un lugar: el punto. Estático, decorativo (la dirección está en texto).
// Los lugares propios (sin `fuente_url`) no son del Ayuntamiento: solo la atribución de las teselas.
export async function renderPlaceMap(container, plan) {
  const L = await loadLeaflet();
  if (!container.isConnected) return;
  const map = L.map(container, {
    zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false,
    boxZoom: false, keyboard: false, touchZoom: false, tap: false,
  }).setView(plan.coords, 16);
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution(plan.fuente_url ? planAttribution(plan.fuente_url) : tilesAttribution());
  removeAttributionTabStops(map);
  tileLayer(L).addTo(map);
  L.marker(plan.coords, {
    icon: L.divIcon({ html: placeElement(plan, false), className: 'marker-wrap', iconSize: [36, 36], iconAnchor: [18, 18] }),
    interactive: false,
    keyboard: false,
  }).addTo(map);
}

// Minimapa de la ficha de un plan: el trazado (o sus etapas) y la salida. Estático, decorativo.
export async function renderRouteMap(container, plan, stages = []) {
  const L = await loadLeaflet();
  if (!container.isConnected) return;
  const map = L.map(container, {
    zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false,
    boxZoom: false, keyboard: false, touchZoom: false, tap: false,
  });
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution(planAttribution(plan.fuente_url));
  removeAttributionTabStops(map);
  tileLayer(L).addTo(map);
  const parts = stages.length ? stages : [plan];
  const bounds = L.latLngBounds([]);
  parts.forEach((part, index) => {
    const line = routeLine(L, part, index, { interactive: false }).addTo(map);
    bounds.extend(line.getBounds());
  });
  for (const part of parts) {
    L.marker(part.salida.coords, {
      icon: L.divIcon({ html: startElement(part), className: 'marker-wrap', iconSize: [36, 36], iconAnchor: [18, 18] }),
      interactive: false,
      keyboard: false,
    }).addTo(map);
  }
  map.fitBounds(bounds, { padding: [16, 16] });
}
