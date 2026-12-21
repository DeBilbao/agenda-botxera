// Punto de entrada: carga datos e idioma, conecta eventos y pinta.

import { detectLang, loadLang, t, plural, pick, LANGS, hourText } from './i18n.js?v=53';
import { madridNow, madridParts, addDays, formatLong, formatShort } from './dates.js?v=53';
import { readState, writeState, clearFilters, VIEWS } from './state.js?v=53';
import {
  prepareEvents, buildView, categoryCounts, districts, viewCandidates, matches,
} from './filters.js?v=53';
import {
  renderList, renderError, renderResults, renderFilterPanel, renderQuickFilters, syncFilterControls, NEAR_DEFAULT,
} from './render.js?v=53';
import { geolocationAvailable, createLocator } from './locate.js?v=53';
import { distanceMeters, inBilbaoArea, formatDistance } from './geo.js?v=53';
import { renderDetail, fillDetail } from './detail.js?v=53';
import {
  loadPlans, visiblePlans, drawnPlans, stagesOf, renderPlanList, renderPlanLoading, renderPlanFilters, renderPlanCategories, renderPlanDetail,
  fillPlanDetail, loadPlanFicha, cachedPlanFicha, activeCategories, orderPlans, plansIntro, EVENT_LINK_DAYS_AHEAD,
} from './planes.js?v=53';
import { citasToday, citasSoon } from './citas.js?v=53';
import { h, append } from './dom.js?v=53';
import { buildIcs, icsFilename, downloadIcs } from './ics.js?v=53';
import { enableDragScroll, trackHeight } from './dragscroll.js?v=53';
import { countView } from './stats.js?v=53';
import { loadWeather, usableWeather, renderWeatherChip, renderWeatherPage } from './tiempo.js?v=53';

const $ = (selector) => document.querySelector(selector);

const els = {
  list: $('#list'),
  results: $('#results'),
  status: $('#status'),
  search: $('#search'),
  searchClear: $('#search-clear'),
  quick: $('#quick-filters'),
  planFilters: $('#plan-filters'),
  planCats: $('#plan-cats'),
  sheet: $('#filters-sheet'),
  sheetPanel: $('#filters-sheet-panel'),
  sheetShow: $('#filters-show'),
  filtersBadge: $('#filters-badge'),
  detail: $('#detail'),
  detailBody: $('#detail-body'),
  mapPanel: $('#map-panel'),
  map: $('#map'),
  mapNote: $('#map-note'),
  mapPerm: $('#map-perm'),
  mapPermInput: $('[data-map-perm]'),
  weatherChip: $('#weather-chip'),
  langMenu: $('[data-lang-menu]'),
  langButton: $('[data-action="toggle-lang"]'),
  langList: $('#lang-list'),
};

// A partir de 1024 px, lista y mapa a la vez (SPECS §5.2).
const splitLayout = window.matchMedia('(min-width: 64em)');
let quickRow = null;

let state = readState();
let data = null;
let events = [];
let detailPushed = false;
let lastDetail = null; // { kind: 'event' | 'plan', id }
let plans = null; // planes/planes.json, al entrar en «Planes»
let plansFailed = false;
let plansPending = null;
let mapItems = [];
let mapCtl = null;
let mapLoading = null;
let dataFromCache = false;
let agendaFailed = false;
let weather = null; // data/tiempo.json (js/tiempo.js); null si no hay o aún no ha llegado
let weatherLoaded = false;
let weatherAt = 0; // última carga con datos de data/tiempo.json (ms)
let weatherPending = false;
const WEATHER_RELOAD_MS = 30 * 60 * 1000; // al volver a la pestaña, se vuelve a pedir si tiene más

// El push del Mac de las 7:30 sí es fiable; se deja un margen de 15 min para «Publicar» y Pages.
// El cron horario de GitHub puede retrasarse, así que desde las 8:00 no se promete otra hora.
const FIRST_RELIABLE_UPDATE = '7:45';
const STALE_EARLY_END_MIN = 8 * 60;

// Última forma de interactuar: 'pointer' (ratón o dedo) o 'keyboard'. No se usa click,
// porque Intro sobre un botón también lo genera.
// «Dónde estoy» y «Cerca de mí» (SPECS §4.5, §5.3). Todo en memoria: ni URL ni localStorage.
// Solo se ofrecen con Geolocation y contexto seguro (HTTPS o localhost).
const geoOn = geolocationAvailable();
const RECALC_M = 100; // la lista solo se recalcula si la posición se mueve más que esto
let you = null; // última lectura: { pos: [lat, lon], accuracy }
let anchor = null; // posición con la que se calcularon la lista y las distancias
let nearRadius = 0; // 0 = «Cerca de mí» apagado
let locateBusy = false;
let pendingCenter = false; // centrar el mapa una vez, al activar

let lastInput = 'pointer';
document.addEventListener('pointerdown', () => { lastInput = 'pointer'; }, true);
document.addEventListener('keydown', () => { lastInput = 'keyboard'; }, true);

// ---------- Textos estáticos ----------

function renderStaticTexts() {
  document.documentElement.lang = state.lang;
  document.title = t('app.title');
  $('meta[name="description"]').setAttribute('content', t('app.description'));
  for (const el of document.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of document.querySelectorAll('[data-i18n-aria]')) el.setAttribute('aria-label', t(el.dataset.i18nAria));
  for (const el of document.querySelectorAll('[data-i18n-placeholder]')) el.setAttribute('placeholder', t(el.dataset.i18nPlaceholder));
  renderLangMenu();
  renderWeather();
}

// ---------- Idioma: botón con el código del activo que despliega la lista (SPECS §5.6) ----------

function renderLangMenu() {
  const active = els.langList.querySelector(`[data-lang="${state.lang}"]`);
  for (const option of els.langList.querySelectorAll('[data-lang]')) {
    if (option === active) option.setAttribute('aria-current', 'true');
    else option.removeAttribute('aria-current');
  }
  if (!active) return;
  els.langMenu.querySelector('[data-lang-code]').textContent = active.dataset.code;
  els.langButton.setAttribute('aria-label', t('lang.current', { idioma: active.textContent.replace(active.dataset.code, '').trim(), codigo: active.dataset.code }));
}

function placeLangList() {
  // La cabecera recorta lo que sobresale (overflow: hidden, por el dibujo de la ría): la lista va
  // con position: fixed, debajo del botón y alineada a su borde derecho.
  const rect = els.langButton.getBoundingClientRect();
  els.langList.style.top = `${Math.round(rect.bottom + 4)}px`;
  els.langList.style.right = `${Math.max(8, Math.round(document.documentElement.clientWidth - rect.right))}px`;
}

function setLangMenu(open, { focusButton = false } = {}) {
  if (open === !els.langList.hidden) {
    if (!open && focusButton) els.langButton.focus();
    return;
  }
  els.langButton.setAttribute('aria-expanded', String(open));
  els.langList.hidden = !open;
  if (open) placeLangList();
  if (!open && focusButton) els.langButton.focus();
}

// ---------- El tiempo (js/tiempo.js) ----------

function renderWeather() {
  els.weatherChip.href = `?${new URLSearchParams({ ...(state.lang ? { lang: state.lang } : {}), vista: 'tiempo' })}`;
  renderWeatherChip(els.weatherChip, usableWeather(weather, madridNow(state.ahora)));
}

function renderTiempo() {
  els.status.replaceChildren();
  mapItems = [];
  els.list.removeAttribute('aria-busy');
  return renderWeatherPage(els.list, weather, madridNow(state.ahora), { loading: !weatherLoaded });
}

async function startWeather() {
  if (weatherPending) return;
  weatherPending = true;
  try {
    const loaded = await loadWeather();
    // Si la recarga falla y ya había un dato, se conserva: usableWeather() decide si aún sirve.
    if (loaded) {
      weather = loaded;
      weatherAt = Date.now();
    }
    weatherLoaded = true;
  } finally {
    weatherPending = false;
  }
  renderWeather();
  if (state.vista === 'tiempo') render();
}

function toMinutes(hhmm) {
  const [h, m] = hhmm.split(':').map(Number);
  return h * 60 + m;
}

// Datos de ayer: antes de las 8:00 se anuncia la publicación fiable de la mañana. Desde las
// 8:00, y con datos de antes de ayer, el texto neutro no promete una hora que el cron puede no cumplir.
function staleStatus(feedDay, today, time) {
  if (feedDay < addDays(today, -1) || toMinutes(time) >= STALE_EARLY_END_MIN) {
    return { key: 'status.stale', hora: null };
  }
  return { key: 'status.staleEarly', hora: FIRST_RELIABLE_UPDATE };
}

function renderStatus(today, time) {
  const el = els.status;
  el.replaceChildren();
  if (!data) return;
  const fecha = formatShort(data.fecha_feed);
  if (!navigator.onLine) {
    el.append(h('span', { class: 'status--stale' }, t('status.offline', { fecha })));
    return;
  }
  if (dataFromCache) {
    el.append(h('span', { class: 'status--stale' }, t('status.cached', { fecha })));
    return;
  }
  if (data.fecha_feed < today) {
    const { key, hora } = staleStatus(data.fecha_feed, today, time);
    const vars = key === 'status.stale' ? { fecha } : { fecha, hora };
    el.append(h('span', { class: 'status--stale' }, t(key, vars)));
    return;
  }
  const generated = madridParts(new Date(data.generado));
  el.append(h('time', { datetime: data.generado, title: formatLong(generated.date) },
    t('status.updated', { fecha: formatShort(generated.date), hora: generated.time })));
}

// ---------- Pintado principal ----------

function renderTabs() {
  for (const link of document.querySelectorAll('[data-view]')) {
    if (!link.closest('#tabs')) continue;
    if (link.dataset.view === state.vista) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
    link.href = `?${new URLSearchParams({ ...(state.lang ? { lang: state.lang } : {}), ...(link.dataset.view !== 'hoy' ? { vista: link.dataset.view } : {}) })}`;
  }
  // El logo enlaza a la portada, como «Hoy» (para abrirlo en otra pestaña).
  for (const link of document.querySelectorAll('[data-action="home"]')) {
    link.href = `?${new URLSearchParams(state.lang ? { lang: state.lang } : {})}`;
  }
}

function viewKey(s) {
  return JSON.stringify([s.vista, s.cats, s.gratis, s.ninos, s.idiomas, s.distritos, s.q, s.ahora, s.modo, s.perm, s.tipos, s.pcats]);
}

function activeFilterCount() {
  return state.cats.length + state.idiomas.length + state.distritos.length + (state.gratis ? 1 : 0) + (state.ninos ? 1 : 0) + (nearParam() ? 1 : 0);
}

// ---------- «Dónde estoy» y «Cerca de mí» ----------

const anchorInArea = () => Boolean(anchor && inBilbaoArea(anchor));

// Filtro «Cerca de mí»: con radio, posición conocida en Bilbao y fuera de «Planes».
function nearParam() {
  return nearRadius && anchorInArea() && state.vista !== 'planes' ? { pos: anchor, radius: nearRadius } : null;
}

// Distancia a un evento con coordenadas, si se conoce la posición (en Bilbao).
function distanceTo(event) {
  return anchorInArea() && event?.coords ? distanceMeters(anchor, event.coords) : null;
}

function youForMap() {
  return you ? { pos: you.pos, accuracy: you.accuracy, radius: nearParam() ? nearRadius : 0 } : null;
}

// Punto en el mapa (sin repintar la lista) y, la primera vez tras activar, centrado.
function syncYouOnMap() {
  if (!mapCtl || els.mapPanel.hidden) return;
  const center = pendingCenter && Boolean(you);
  if (center) pendingCenter = false;
  mapCtl.setYou(youForMap(), { center });
}

const locator = geoOn ? createLocator({
  onBusy(busy) {
    locateBusy = busy;
    mapCtl?.setLocateState({ pressed: locator.active, busy });
    if (data) render();
  },
  onPosition({ pos, accuracy, first }) {
    you = { pos, accuracy };
    const inArea = inBilbaoArea(pos);
    if (first) {
      // Fuera de Bilbao: punto, pero sin centrar ni filtrar.
      if (!inArea) {
        toast(t('locate.outside'));
        nearRadius = 0;
      } else if (accuracy > 1000) {
        toast(t('locate.imprecise', { d: formatDistance(accuracy) }));
      }
      pendingCenter = inArea;
    }
    if (!anchor || distanceMeters(anchor, pos) > RECALC_M) {
      anchor = pos;
      render();
      if (els.detail.open && (state.evento || state.plan)) syncDetail();
    } else {
      syncYouOnMap();
    }
  },
  onError(code) {
    forgetPosition();
    toast(t(code === 1 ? 'locate.denied' : 'locate.unavailable'));
    render();
  },
}) : null;

function forgetPosition() {
  you = null;
  anchor = null;
  nearRadius = 0;
  pendingCenter = false;
  mapCtl?.setYou(null);
  mapCtl?.setLocateState({ pressed: false, busy: false });
}

function startLocate() {
  if (!locator || locator.active) return;
  locator.start();
  mapCtl?.setLocateState({ pressed: true, busy: locateBusy });
}

// Pulsar «Dónde estoy»: enciende o apaga (y con él «Cerca de mí», que se queda sin posición).
function toggleLocate() {
  if (locator?.active) {
    locator.stop();
    forgetPosition();
    render();
  } else {
    startLocate();
  }
}

// Radio de «Cerca de mí» (0 = apagado). Activarlo pide la ubicación si hace falta.
function setNear(radius) {
  nearRadius = radius;
  if (radius && you && !inBilbaoArea(you.pos)) {
    toast(t('locate.outside'));
    nearRadius = 0;
  }
  if (nearRadius) startLocate();
  render();
}

function render() {
  const now = madridNow(state.ahora);
  renderTabs();
  trackView();
  const planes = state.vista === 'planes';
  const tiempo = state.vista === 'tiempo';
  document.body.classList.toggle('is-planes', planes);
  document.body.classList.toggle('is-tiempo', tiempo);
  renderWeather();
  if (tiempo) {
    els.planFilters.hidden = true;
    els.planFilters.replaceChildren();
    els.planCats.replaceChildren();
    els.planCats.hidden = true;
    renderTiempo();
    syncMap();
    return;
  }
  els.planFilters.hidden = !planes;
  if (!planes) {
    // Sus chips no se quedan en el DOM de las vistas de eventos; renderPlanes() los vuelve a pintar.
    els.planFilters.replaceChildren();
    els.planCats.replaceChildren();
    els.planCats.hidden = true;
  }
  if (planes) {
    renderPlanes();
    return;
  }
  renderStatus(now.date, now.time);
  if (!data) {
    // Si la agenda falló mientras se veía «Planes» o el tiempo, el error sale al volver.
    if (agendaFailed) renderAgendaError();
    return;
  }
  const view = buildView(events, state, now.date, now.time, state.lang, nearParam());
  renderList(els.list, view, state, anchorInArea() ? distanceTo : null);
  renderResults(els.results, view.total, state, Boolean(view.near));
  // El mapa antes que los controles: si algo falla después, no se queda con la vista anterior.
  mapItems = mapEvents(view, now.date);
  syncMap();
  syncFilterControls(document, state, categoryCounts(view.candidates, state, view.near), { radius: nearRadius, busy: locateBusy && nearRadius > 0 });
  quickRow?.updateFades();
  const active = activeFilterCount();
  els.filtersBadge.textContent = active || '';
  els.filtersBadge.hidden = !active;
  els.sheetShow.textContent = t(view.total === 1 ? 'filters.show.one' : 'filters.show.other', { n: view.total });
  if (els.search.value !== state.q && document.activeElement !== els.search) els.search.value = state.q;
  els.searchClear.hidden = !els.search.value;
}

// ---------- Planes ----------

// Los filtros de eventos (cat, q…) se quedan en el estado y no se aplican aquí.
function renderPlanes() {
  els.status.replaceChildren();
  mapItems = [];
  if (!plans) {
    ensurePlans();
    if (plansFailed) {
      renderError(els.list, () => {
        plansFailed = false;
        render();
      }, 'plan.loadError');
    } else {
      renderPlanLoading(els.list);
    }
    els.planFilters.replaceChildren();
    els.planCats.hidden = true;
    syncMap();
    return;
  }
  const today = madridNow(state.ahora).date;
  // El texto de entrada de los Destacados, solo con su chip marcado.
  const intro = state.tipos.includes('destacado') ? plansIntro() : null;
  renderPlanList(els.list, orderPlans(visiblePlans(plans, state), today), anchorInArea() ? anchor : null, citasToday(events, today), intro);
  renderPlanFilters(els.planFilters, plans, state);
  renderPlanCategories(els.planCats, plans, state);
  syncMap();
}

function ensurePlans() {
  if (plans || plansPending || plansFailed) return;
  plansPending = loadPlans()
    .then((list) => { plans = list; })
    .catch((error) => {
      console.error(error);
      plansFailed = true;
    })
    .finally(() => {
      plansPending = null;
      if (state.vista === 'planes') render();
      if (state.plan) syncDetail();
    });
}

function findPlan(id) {
  return plans?.find((p) => p.id === id) || null;
}

// ---------- Mapa ----------

// Lo mismo que la lista y, si se pide, también «Siempre disponible».
function mapEvents(view, today) {
  const items = new Map();
  for (const { event } of view.featured || []) items.set(event.id, event);
  for (const section of view.sections) for (const e of section.items) items.set(e.id, e);
  if (state.perm && state.vista !== 'siempre') {
    for (const e of viewCandidates(events, 'siempre', today)) if (matches(e, state, { near: view.near })) items.set(e.id, e);
  }
  return [...items.values()];
}

function highlightCards(ids) {
  for (const card of els.list.querySelectorAll('.card--hl')) card.classList.remove('card--hl');
  for (const id of ids) els.list.querySelector(`.card[data-id="${CSS.escape(id)}"]`)?.classList.add('card--hl');
}

function ensureMap() {
  if (!mapLoading) {
    mapLoading = import('./map.js?v=53')
      .then((module) => module.createMainMap(els.map, { onHighlight: highlightCards, onLocate: geoOn ? toggleLocate : null }))
      .then((ctl) => {
        mapCtl = ctl;
        ctl.setLocateState({ pressed: Boolean(locator?.active), busy: locateBusy });
        return ctl;
      })
      .catch((error) => {
        console.error(error);
        mapLoading = null;
        els.mapNote.textContent = t('error.load');
        return null;
      });
  }
  return mapLoading;
}

// El botón Lista/Mapa nombra la vista a la que lleva (no es un interruptor: sin aria-pressed).
function syncModeButton(mapMode, planes) {
  const button = document.querySelector('[data-action="toggle-mode"]');
  if (!button) return;
  const label = button.querySelector('[data-i18n]');
  const aria = `${mapMode ? 'view.toList' : 'view.toMap'}${planes ? 'Plans' : ''}`;
  label.dataset.i18n = mapMode ? 'view.list' : 'view.map';
  label.textContent = t(label.dataset.i18n);
  button.dataset.i18nAria = aria;
  button.setAttribute('aria-label', t(aria));
  button.querySelector('use').setAttribute('href', `icons/sprite.svg#${mapMode ? 'i-list' : 'i-map'}`);
}

function syncMap() {
  if (state.vista === 'tiempo') {
    // Página sin mapa ni lista de eventos.
    document.body.classList.remove('is-map-mode');
    els.mapPanel.hidden = true;
    return;
  }
  const split = splitLayout.matches;
  const mapMode = !split && state.modo === 'mapa';
  const showMap = split || mapMode;
  document.body.classList.toggle('is-map-mode', mapMode);
  els.mapPanel.hidden = !showMap;
  const planes = state.vista === 'planes';
  syncModeButton(mapMode, planes);
  if (!showMap || (!data && !planes)) return; // «Planes» no depende de la agenda

  els.mapPanel.setAttribute('aria-label', t(planes ? 'plan.mapLabel' : 'map.label'));
  els.mapPerm.hidden = state.vista === 'siempre' || planes;
  els.mapPermInput.checked = state.perm;
  if (planes) {
    els.mapNote.replaceChildren();
    ensureMap().then((ctl) => {
      if (!ctl) return;
      ctl.invalidate();
      ctl.update([]);
      ctl.setMode('planes');
      if (plans) {
        // Solo los tipos marcados en los chips (sin marcar, todos), como la lista.
        ctl.showRoutes(drawnPlans(visiblePlans(plans, state)), {
          parts: (id) => { const plan = findPlan(id); return plan ? stagesOf(plan, plans).map((p) => p.id) : []; },
          onOpen: openPlan,
        });
        // Con un enlace directo, la ficha se abre antes de que el mapa esté listo.
        if (state.plan && els.detail.open) ctl.highlightRoute(state.plan, { fit: true });
      }
      syncYouOnMap();
    });
    return;
  }
  ensureMap().then((ctl) => {
    if (!ctl) return;
    ctl.invalidate();
    ctl.setMode('eventos');
    ctl.showRoutes(null);
    ctl.setYou(youForMap()); // antes de update(): con «Cerca de mí» encuadra el círculo
    ctl.update(mapItems.filter((e) => e.coords));
    syncYouOnMap();
  });
  // Los de «Varios lugares» no cuentan: no les falta nada. La nota no debe tumbar el mapa.
  const missing = mapItems.filter((e) => !e.coords && !e.varios_lugares).length;
  els.mapNote.replaceChildren();
  if (missing) {
    append(els.mapNote, [plural('map.missing', missing)]);
    if (mapMode) {
      append(els.mapNote, [' ', h('button', { class: 'link-button link-button--inline', type: 'button', 'data-mode': 'lista' }, t('map.showList'))]);
    }
  }
}

function renderFilterUIs() {
  const districtList = districts(events);
  renderFilterPanel(els.sheetPanel, districtList, { geo: geoOn });
  renderQuickFilters(els.quick, { geo: geoOn });
}

// ---------- Ficha de detalle ----------

// Al cerrar la ficha con el teclado, el foco vuelve a su tarjeta (o a la lista si ya no está).
// Con el ratón o el dedo vuelve a la lista, sin desplazarla: Safari marca :focus-visible en la
// tarjeta aunque el foco lo mueva el código, y ni focusVisible: false ni ocultarlo con :has()
// lo evitan. La lista (.list:focus) no se dibuja con recuadro en ningún navegador.
function restoreFocus() {
  const last = lastDetail;
  lastDetail = null;
  if (lastInput === 'pointer') {
    els.list.focus({ preventScroll: true });
    return;
  }
  const attr = last?.kind === 'plan' ? 'data-plan' : 'data-event';
  const link = last && document.querySelector(`.card__link[${attr}="${CSS.escape(last.id)}"]`);
  (link || els.list).focus({ preventScroll: Boolean(link) });
}

// Al abrir un diálogo, showModal() da el foco a su primer botón (la X) y Safari lo pinta como
// :focus-visible aunque se haya abierto con el ratón o el dedo. Como en restoreFocus(), en vez de
// pelear con el contorno se elige el destino: con puntero, el título (tabindex="-1", sin
// contorno); con teclado, la X, con su anillo. Si la ficha se repinta abierta y el foco se ha
// quedado fuera (el contenido se ha sustituido), se recoloca igual.
function focusDialogStart(dialog, { opened }) {
  if (!opened && dialog.contains(document.activeElement)) return;
  if (lastInput === 'pointer') {
    dialog.querySelector('#detail-title, #filters-sheet-title')?.focus({ preventScroll: true });
  } else if (!opened) {
    dialog.querySelector('.detail__close')?.focus({ preventScroll: true });
  }
}

// ---------- Fichas (data/eventos/<id>.json) ----------

const details = new Map(); // id → ficha ya descargada

function findEvent(id) {
  return events.find((e) => e.id === id || e.id_eu === id) || null;
}

async function fetchDetail(id) {
  if (details.has(id)) return details.get(id);
  const res = await fetch(`data/eventos/${encodeURIComponent(id)}.json`);
  if (!res.ok) throw new Error(`Ficha ${id}: ${res.status}`);
  const detail = await res.json();
  details.set(id, detail);
  return detail;
}

async function loadDetail(event) {
  let detail = null;
  try {
    detail = await fetchDetail(event.id);
  } catch (error) {
    console.warn(error);
  }
  // Si mientras tanto se ha cerrado o cambiado la ficha, no se toca nada.
  if (els.detail.open && findEvent(state.evento)?.id === event.id) fillDetail(els.detailBody, event, detail);
}

function syncPlanDetail() {
  lastDetail = { kind: 'plan', id: state.plan };
  if (!plans) {
    ensurePlans();
    if (!plansFailed) return; // se abre cuando lleguen los planes
  }
  const plan = findPlan(state.plan);
  // Ficha ampliada (foto y texto): undefined mientras llega; sin `ficha`, la corta.
  const ficha = plan?.ficha ? cachedPlanFicha(plan) : null;
  const today = madridNow(state.ahora).date;
  renderPlanDetail(els.detailBody, plan, plans, anchorInArea() ? anchor : null, ficha, citasToday(events, today),
    citasSoon(events, today, EVENT_LINK_DAYS_AHEAD));
  const opened = !els.detail.open;
  if (opened) els.detail.showModal();
  focusDialogStart(els.detail, { opened });
  els.detailBody.scrollTop = 0;
  if (plan) mapCtl?.highlightRoute(plan.id, { fit: true });
  if (plan?.ficha && ficha === undefined) loadFicha(plan);
}

async function loadFicha(plan) {
  let ficha = null;
  try {
    ficha = await loadPlanFicha(plan);
  } catch (error) {
    console.warn(error);
  }
  // Si mientras tanto se ha cerrado o cambiado la ficha, no se toca nada.
  if (els.detail.open && state.plan === plan.id) fillPlanDetail(els.detailBody, plan, ficha, anchorInArea() ? anchor : null);
}

function syncDetail() {
  trackView();
  if (!state.evento && !state.plan) {
    if (els.detail.open) {
      els.detail.close();
      if (lastDetail?.kind === 'plan') mapCtl?.highlightRoute(null);
      restoreFocus();
    }
    return;
  }
  if (state.plan) {
    syncPlanDetail();
    return;
  }
  lastDetail = { kind: 'event', id: state.evento };
  if (!data) return;
  const event = findEvent(state.evento);
  renderDetail(els.detailBody, event, event ? details.get(event.id) : undefined, distanceTo(event));
  const opened = !els.detail.open;
  if (opened) els.detail.showModal();
  focusDialogStart(els.detail, { opened });
  els.detailBody.scrollTop = 0;
  if (event && !details.has(event.id)) loadDetail(event);
}

// Recuento de visitas (js/stats.js): se le pasa el estado, nunca la URL. Solo cuenta si cambia la
// vista o la ficha, así que filtrar, buscar o cambiar de idioma no suma visitas.
function trackView() {
  const item = state.evento ? (data ? findEvent(state.evento) : null) : state.plan ? findPlan(state.plan) : null;
  countView(state, item ? pick(item.titulo) : '');
}

function openDetail(id) {
  state = { ...state, evento: id, plan: null };
  writeState(state, { push: true });
  detailPushed = true;
  syncDetail();
}

function openPlan(id) {
  state = { ...state, plan: id, evento: null };
  writeState(state, { push: true });
  detailPushed = true;
  syncDetail();
}

function closeDetail() {
  if (detailPushed) {
    detailPushed = false;
    history.back();
    return;
  }
  state = { ...state, evento: null, plan: null };
  writeState(state);
  syncDetail();
}

// ---------- Acciones de la ficha ----------

// Evento abierto, con su ficha si ya ha llegado (para el .ics y compartir).
function currentEvent() {
  const event = findEvent(state.evento);
  return event ? { ...event, ...details.get(event.id) } : null;
}

function eventUrl(event) {
  const url = new URL(window.location.pathname, window.location.origin);
  url.searchParams.set('lang', state.lang);
  url.hash = `#/evento/${event.id}`;
  return url.href;
}

// Aviso breve. Con la ficha abierta, va dentro del diálogo (el resto de la página es inerte).
function toast(message) {
  const host = els.detail.open ? els.detail : document.body;
  let el = host.querySelector(':scope > .toast');
  if (!el) {
    el = h('div', { class: 'toast', role: 'status' });
    host.append(el);
  }
  el.textContent = message;
  el.classList.add('toast--visible');
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.remove('toast--visible'), 3000);
}

function addToCalendar(event) {
  if (!event) return;
  const ficha = event.ficha_url?.[state.lang] || pick(event.ficha_url);
  const hour = hourText(event);
  const description = [
    hour ? t('ics.schedule', { hora: hour.text }) : null,
    ficha ? t('ics.more', { url: ficha }) : null,
  ].filter(Boolean).join('\n');
  const location = [pick(event.lugar), pick(event.direccion)].filter(Boolean)
    .filter((x, i, all) => all.indexOf(x) === i).join(', ');
  const title = pick(event.titulo);
  downloadIcs(buildIcs(event, { title, location, description, url: ficha }), icsFilename(title));
}

function planUrl(plan) {
  const url = new URL(window.location.pathname, window.location.origin);
  url.searchParams.set('lang', state.lang);
  url.searchParams.set('vista', 'planes');
  url.hash = `#/plan/${plan.id}`;
  return url.href;
}

// Evento o plan abierto.
async function share() {
  const plan = state.plan ? findPlan(state.plan) : null;
  const item = plan || currentEvent();
  if (!item) return;
  const url = plan ? planUrl(plan) : eventUrl(item);
  if (navigator.share) {
    try {
      await navigator.share({ title: pick(item.titulo), url });
      return;
    } catch (error) {
      if (error.name === 'AbortError') return;
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    toast(t('detail.copied'));
  } catch {
    toast(t('detail.copyFail'));
  }
}

// ---------- Tema claro / oscuro ----------

const systemDark = window.matchMedia('(prefers-color-scheme: dark)');
const THEME_KEY = 'agenda-botxera:theme';

function isDark() {
  const theme = document.documentElement.dataset.theme;
  return theme ? theme === 'dark' : systemDark.matches;
}

function syncThemeControls() {
  const dark = isDark();
  for (const button of document.querySelectorAll('[data-action="toggle-theme"]')) {
    button.setAttribute('aria-pressed', String(dark));
  }
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
    if (document.documentElement.dataset.theme) meta.setAttribute('content', dark ? '#161212' : '#c0141b');
  }
}

function toggleTheme() {
  const next = isDark() ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem(THEME_KEY, next); } catch { /* sin persistencia */ }
  syncThemeControls();
}

// ---------- Acciones ----------

function update(patch, { push = false } = {}) {
  state = { ...state, ...patch };
  writeState(state, { push });
  render();
}

function goToView(vista) {
  if (!VIEWS.includes(vista)) return;
  update({ vista, evento: null, plan: null }, { push: true });
  window.scrollTo({ top: 0 });
  // La página del tiempo no tiene pestaña: el foco va a su título, para leerla desde arriba.
  if (vista === 'tiempo') focusWeatherTitle();
}

// Como en restoreFocus() y focusDialogStart(): Safari (Mac e iPhone) pinta :focus-visible en el
// título aunque el foco lo mueva el código tras un toque. El título recibe el foco igual (los
// lectores de pantalla empiezan por él), pero con puntero lleva data-pointer-focus, que oculta el
// recuadro en el propio elemento; con teclado no lo lleva y el recuadro se ve. La marca se quita
// al perder el foco o al pulsar una tecla.
function focusWeatherTitle() {
  const title = $('#weather-title');
  if (!title) return;
  if (lastInput === 'pointer') {
    title.dataset.pointerFocus = '';
    const unmark = () => {
      delete title.dataset.pointerFocus;
      title.removeEventListener('blur', unmark);
      document.removeEventListener('keydown', unmark, true);
    };
    title.addEventListener('blur', unmark);
    document.addEventListener('keydown', unmark, true);
  }
  title.focus({ preventScroll: true });
}

// El logo: la portada como al entrar (Hoy, sin filtros ni «Cerca de mí», en lista y arriba).
// Conserva el idioma, el tema y los chips de «Planes»; el foco se queda en el logo.
function goHome() {
  clearTimeout(searchTimer);
  els.search.value = '';
  nearRadius = 0; // el punto de «Dónde estoy» se queda
  if (els.sheet.open) els.sheet.close();
  update({ ...clearFilters(state), vista: 'hoy', evento: null, plan: null, modo: 'lista' }, { push: true });
  window.scrollTo({ top: 0 });
}

async function setLang(lang) {
  if (!LANGS.includes(lang) || lang === state.lang) return;
  state = { ...state, lang: await loadLang(lang) };
  writeState(state);
  renderStaticTexts();
  if (data) renderFilterUIs();
  mapCtl?.relabel();
  render();
  if (els.detail.open) syncDetail();
}

let searchTimer;
function onSearchInput() {
  els.searchClear.hidden = !els.search.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => update({ q: els.search.value }), 200);
}

function onFilterChange(input) {
  const { filter } = input.dataset;
  if (filter === 'gratis') {
    update({ gratis: input.checked });
    return;
  }
  if (filter === 'ninos') {
    update({ ninos: input.checked });
    return;
  }
  const key = { cat: 'cats', idioma: 'idiomas', distrito: 'distritos', tipo: 'tipos', pcat: 'pcats' }[filter];
  const values = new Set(state[key]);
  if (input.checked) values.add(input.value);
  else values.delete(input.value);
  // Al desmarcar un tipo de lugar se quitan las categorías de su subselector.
  const extra = filter === 'tipo' ? { pcats: activeCategories({ ...state, tipos: [...values] }) } : {};
  update({ [key]: [...values], ...extra });
}

function bindEvents() {
  document.addEventListener('click', (event) => {
    const target = event.target.closest('a, button');
    if (!target) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

    if (target.dataset.event) {
      event.preventDefault();
      openDetail(target.dataset.event);
    } else if (target.dataset.plan) {
      event.preventDefault();
      openPlan(target.dataset.plan);
    } else if (target.dataset.view) {
      event.preventDefault();
      goToView(target.dataset.view);
    } else if (target.dataset.action === 'toggle-mode') {
      update({ modo: state.modo === 'mapa' ? 'lista' : 'mapa' }, { push: true }); // el foco se queda en el botón
    } else if (target.dataset.action === 'home') {
      event.preventDefault();
      goHome();
    } else if (target.dataset.mode) {
      update({ modo: target.dataset.mode }, { push: true });
      if (target.dataset.mode === 'lista') els.list.focus(); // «Ver la lista» de la nota del mapa
    } else if (target.dataset.action === 'toggle-lang') {
      setLangMenu(els.langList.hidden);
    } else if (target.dataset.lang) {
      setLangMenu(false, { focusButton: true });
      setLang(target.dataset.lang);
    } else if (target.dataset.action === 'clear-filters') {
      els.search.value = '';
      nearRadius = 0; // apaga «Cerca de mí»; el punto de «Dónde estoy» se queda
      update(clearFilters(state));
      // El botón desaparece al repintar: el foco pasa a la lista.
      if (!els.sheet.open) els.list.focus();
    } else if (target.dataset.action === 'near-toggle') {
      setNear(nearRadius ? 0 : NEAR_DEFAULT);
    } else if (target.dataset.action === 'near-widen') {
      setNear(Number(target.value));
    } else if (target.dataset.action === 'calendar') {
      addToCalendar(currentEvent());
    } else if (target.dataset.action === 'share') {
      share();
    } else if (target.dataset.action === 'retry-plans') {
      plansFailed = false;
      ensurePlans();
    } else if (target.dataset.action === 'toggle-theme') {
      toggleTheme();
    } else if (target.dataset.action === 'retry-plan-ficha') {
      const current = findPlan(state.plan);
      if (current) {
        fillPlanDetail(els.detailBody, current, undefined, anchorInArea() ? anchor : null);
        loadFicha(current);
      }
    } else if (target.dataset.action === 'retry-detail') {
      const current = findEvent(state.evento);
      if (current) {
        fillDetail(els.detailBody, current, undefined);
        loadDetail(current);
      }
    } else if (target.dataset.action === 'close-detail') {
      closeDetail();
    } else if (target.dataset.scrollFilters) {
      els.quick.scrollBy({
        left: Number(target.dataset.scrollFilters) * els.quick.clientWidth * 0.7,
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
      });
    } else if (target.dataset.action === 'open-filters') {
      els.sheet.showModal();
      focusDialogStart(els.sheet, { opened: true });
    } else if (target.dataset.action === 'close-filters') {
      els.sheet.close();
    } else if (target.dataset.action === 'clear-search') {
      els.search.value = '';
      update({ q: '' });
      els.search.focus();
    }
  });

  // Lista de idiomas: Esc la cierra y devuelve el foco al botón; un toque o el foco fuera, la cierran.
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !els.langList.hidden) {
      event.preventDefault();
      setLangMenu(false, { focusButton: true });
    }
  });
  document.addEventListener('pointerdown', (event) => {
    if (!els.langList.hidden && !els.langMenu.contains(event.target)) setLangMenu(false);
  });
  els.langMenu.addEventListener('focusout', (event) => {
    if (event.relatedTarget && !els.langMenu.contains(event.relatedTarget)) setLangMenu(false);
  });
  window.addEventListener('resize', () => setLangMenu(false));

  document.addEventListener('change', (event) => {
    if (event.target.matches('input[data-filter]')) onFilterChange(event.target);
    if (event.target.matches('input[data-near]')) setNear(Number(event.target.value));
    if (event.target.matches('[data-map-perm]')) update({ perm: event.target.checked });
  });

  // Lista ↔ mapa: resaltar el marcador de la tarjeta bajo el ratón o con el foco.
  // En «Planes», el recorrido (el completo resalta sus dos etapas).
  const cardId = (event) => event.target.closest?.('.card')?.dataset.id || null;
  const highlightOnMap = (id) => {
    if (state.vista === 'planes') {
      if (!els.detail.open) mapCtl?.highlightRoute?.(id);
    } else {
      mapCtl?.highlight(id);
    }
  };
  els.list.addEventListener('pointerover', (event) => highlightOnMap(cardId(event)));
  els.list.addEventListener('pointerleave', () => highlightOnMap(null));
  els.list.addEventListener('focusin', (event) => highlightOnMap(cardId(event)));
  els.list.addEventListener('focusout', () => highlightOnMap(null));
  splitLayout.addEventListener('change', syncMap);
  quickRow = enableDragScroll(els.quick, { isActive: () => splitLayout.matches });
  trackHeight($('.topbar'), '--topbar-h');
  trackHeight($('.toolbar'), '--filterbar-h');
  systemDark.addEventListener('change', syncThemeControls);

  // Sin conexión: aviso discreto. Al volver, si los datos venían de la caché, se recargan.
  window.addEventListener('offline', () => render());
  window.addEventListener('online', () => {
    if (dataFromCache) start();
    else render();
  });

  // El tiempo, al volver a la pestaña: si la última carga tiene más de 30 min, se vuelve a pedir.
  // Sin temporizadores mientras está oculta.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'visible') return;
    if (Date.now() - weatherAt > WEATHER_RELOAD_MS) startWeather();
  });

  els.search.addEventListener('input', onSearchInput);
  els.search.closest('form').addEventListener('submit', (event) => {
    event.preventDefault();
    clearTimeout(searchTimer);
    update({ q: els.search.value });
    els.search.blur();
  });

  // Esc y clic en el fondo cierran los diálogos pasando por el historial.
  els.detail.addEventListener('cancel', (event) => {
    event.preventDefault();
    closeDetail();
  });
  for (const dialog of [els.detail, els.sheet]) {
    dialog.addEventListener('click', (event) => {
      if (event.target !== dialog) return;
      if (dialog === els.detail) closeDetail();
      else dialog.close();
    });
  }

  window.addEventListener('popstate', async () => {
    const next = readState();
    const lang = next.lang && next.lang !== state.lang ? next.lang : state.lang;
    if (!next.evento && !next.plan) detailPushed = false;
    const prev = state;
    state = { ...next, lang };
    const langChanged = lang !== document.documentElement.lang;
    if (langChanged) {
      state.lang = await loadLang(lang);
      renderStaticTexts();
      if (data) renderFilterUIs();
      mapCtl?.relabel();
    }
    // Si solo cambia la ficha abierta, la lista no se repinta (así no se pierde el foco).
    if (langChanged || viewKey(prev) !== viewKey(state)) render();
    syncDetail();
  });
}

// ---------- Arranque ----------

async function loadData() {
  const res = await fetch('data/agenda.json');
  if (!res.ok) throw new Error(`agenda.json: ${res.status}`);
  // El service worker marca la respuesta cuando viene de la caché (SPECS §5.7).
  return { json: await res.json(), cached: res.headers.get('X-Agenda-Origen') === 'cache' };
}

async function start(pending = loadData()) {
  try {
    const loaded = await pending;
    agendaFailed = false;
    data = loaded.json;
    dataFromCache = loaded.cached;
    events = prepareEvents(data.eventos || []);
    // Formato antiguo (versión 1, quizá guardado por el service worker): la ficha viene dentro del índice.
    for (const event of events) if ('enlaces' in event) details.set(event.id, event);
    renderFilterUIs();
    render();
    syncDetail();
  } catch (error) {
    console.error(error);
    agendaFailed = true;
    if (state.vista !== 'planes' && state.vista !== 'tiempo') renderAgendaError();
  }
}

function renderAgendaError() {
  renderError(els.list, () => {
    els.list.setAttribute('aria-busy', 'true');
    start();
  });
}

async function init() {
  try {
    const pending = loadData();
    pending.catch(() => {}); // el error se trata en start()
    state = { ...state, lang: detectLang(state.lang) };
    state.lang = await loadLang(state.lang);
    writeState(state);
    renderStaticTexts();
    showMovedNotice();
    // boot.js espera esta marca: sin ella a los 8 s, enseña el aviso de arranque fallido.
    document.documentElement.dataset.ready = '1';
    syncThemeControls();
    bindEvents();
    render();
    startWeather(); // petición aparte: no retrasa la agenda
    await start(pending);
  } catch (error) {
    console.error(error);
    window.dispatchEvent(new CustomEvent('agenda:boot-error', { detail: error }));
  }
}

// ---------- Mudanza a agendabotxera.eus (SPECS §12, 15-12-2026; quitar en junio de 2027, §8) ----------
// Puente: mientras la dirección vieja sirva la web, no hace nada. Cuando GitHub Pages la redirija al
// dominio propio, el service worker viejo no se puede actualizar (el navegador descarta un sw.js que
// redirige) y seguiría sirviendo la app desde su caché. Entonces se lleva a la persona al dominio nuevo
// con su idioma y su tema, y se da de baja el service worker de aquí. El localStorage no se borra:
// si hubiera que volver atrás, ahí siguen el idioma y el tema.

const NEW_ORIGIN = 'https://agendabotxera.eus';

// Llegada desde la dirección vieja: se lee antes de que writeState() limpie la URL
// (desde, tema y app no son parte del estado, así que la primera escritura los quita).
const movedKind = (() => {
  const params = new URLSearchParams(window.location.search);
  if (params.get('desde') !== 'github') return null;
  return params.get('app') === '1' ? 'app' : 'web';
})();

function showMovedNotice() {
  const box = document.getElementById('moved-notice');
  if (!movedKind || !box) return;
  const key = movedKind === 'app' ? 'mudanza.app' : 'mudanza.web';
  const close = h('button', { class: 'button button--ghost moved__close', type: 'button', 'data-i18n': 'mudanza.cerrar' }, t('mudanza.cerrar'));
  const dismiss = () => {
    const hadFocus = box.contains(document.activeElement);
    box.replaceChildren();
    box.hidden = true;
    document.removeEventListener('keydown', onKey);
    if (hadFocus) els.list.focus({ preventScroll: true });
  };
  // Escape lo cierra, salvo con una ficha o el panel de filtros abiertos (ahí cierra el diálogo).
  const onKey = (event) => {
    if (event.key === 'Escape' && !document.querySelector('dialog[open]')) dismiss();
  };
  close.addEventListener('click', dismiss);
  document.addEventListener('keydown', onKey);
  box.append(h('p', { class: 'moved__text', 'data-i18n': key }, t(key)), close);
  box.hidden = false;
}

function savedPreference(name, allowed) {
  try {
    const value = localStorage.getItem(`agenda-botxera:${name}`);
    return allowed.includes(value) ? value : null;
  } catch {
    return null;
  }
}

// Devuelve true si se está mudando (la página se va a ir).
async function checkMoved() {
  if (window.location.origin === NEW_ORIGIN) return false;
  try {
    // Sonda: solo una redirección cuenta como mudanza. Un 404 puede ser un fallo pasajero de Pages.
    let probe;
    try {
      probe = await fetch(`./?mudanza=${Date.now()}`, { redirect: 'manual', cache: 'no-store' });
    } catch {
      return false; // sin conexión
    }
    if (probe.type !== 'opaqueredirect') return false;
    // El destino tiene que responder (DNS y certificado HTTPS listos); si no, en la próxima visita.
    try {
      await fetch(`${NEW_ORIGIN}/manifest.webmanifest?mudanza=${Date.now()}`, { mode: 'no-cors', cache: 'no-store' });
    } catch {
      return false;
    }
    const target = new URL(window.location.pathname.replace(/^\/agenda-botxera\//, '/'), NEW_ORIGIN);
    target.search = window.location.search;
    target.hash = window.location.hash;
    const params = target.searchParams;
    if (!LANGS.includes(params.get('lang'))) {
      const lang = savedPreference('lang', LANGS);
      if (lang) params.set('lang', lang);
    }
    const theme = savedPreference('theme', ['light', 'dark']);
    if (theme) params.set('tema', theme);
    params.set('desde', 'github');
    if (window.matchMedia('(display-mode: standalone)').matches || navigator.standalone) params.set('app', '1');
    if ('serviceWorker' in navigator) {
      const registrations = await navigator.serviceWorker.getRegistrations();
      await Promise.all(registrations.map((registration) => registration.unregister()));
    }
    if ('caches' in window) {
      const keys = await caches.keys();
      await Promise.all(keys.filter((key) => key.startsWith('agenda-')).map((key) => caches.delete(key)));
    }
    window.location.replace(target.href);
    return true;
  } catch {
    return false; // el puente nunca rompe la app
  }
}

init();

window.addEventListener('load', async () => {
  if (await checkMoved()) return;
  if (!('serviceWorker' in navigator)) return;
  navigator.serviceWorker.register('sw.js').catch((error) => console.warn('Service worker:', error));
  // La web se publicaba en /bilbao-agenda/. Aquel service worker sigue sirviendo la app vieja
  // desde su caché aunque la dirección dé 404, así que se da de baja (solo ese ámbito).
  // Se puede quitar a partir de marzo de 2027.
  navigator.serviceWorker.getRegistrations()
    .then((registrations) => registrations
      .filter((registration) => registration.scope.endsWith('/bilbao-agenda/'))
      .forEach((registration) => registration.unregister()))
    .catch(() => {});
});
