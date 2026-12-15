// Pestaña «Planes» (SPECS §5.2): planes para cualquier día (SPECS §4.4).
// - Paseos (planes/planes.json): el Anillo Verde y sus dos etapas, con su trazado.
// - Imprescindibles (planes/imprescindibles.json): museos, iglesias y arquitectura; un punto.
//   Los que tienen `ficha` traen aparte (planes/fichas/<id>.json) foto, texto de Wikipedia y más.

import { h, icon, clear } from './dom.js?v=30';
import { t, pick, getLang } from './i18n.js?v=30';
import { directionsUrl, externalLink } from './detail.js?v=30';
import { distanceToRoute, distanceMeters, formatDistance } from './geo.js?v=30';
import { distanceTag } from './render.js?v=30';

// Lo más importante primero: los Imprescindibles, luego los paseos (chips y lista sin chips).
export const PLAN_TYPES = ['imprescindible', 'paseo'];
// Categorías de los Imprescindibles, en el orden de CATEGORIES del importador.
export const PLACE_CATEGORIES = ['museo', 'iglesia', 'arquitectura'];
// ?v= con el que se ha cargado este módulo: las fotos se piden con él, como las fichas.
const ASSET_QUERY = new URL(import.meta.url).search;
const TYPE_ICON = { paseo: 'i-planes', imprescindible: 'i-landmark' };
// En el orden de PLAN_TYPES: sin chips marcados, la lista sale en este orden.
const FILES = ['planes/imprescindibles.json?v=30', 'planes/planes.json?v=30'];

// Un plan de un solo punto (imprescindible) frente a un recorrido (paseo).
export const isPlace = (plan) => !plan.trazado;

async function fetchPlans(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return (await res.json()).planes || [];
}
const LICENSE_URL = 'https://creativecommons.org/licenses/by/3.0/es/';
// Textos de Wikipedia (extractos del resumen de cada artículo).
const TEXT_LICENSE_URL = 'https://creativecommons.org/licenses/by-sa/4.0/deed.es';

let loading = null;

// Se pide una vez, al entrar en la vista o abrir un plan; si falla, se puede reintentar.
export function loadPlans() {
  if (!loading) {
    loading = Promise.all(FILES.map(fetchPlans))
      .then((lists) => lists.flat())
      .catch((error) => {
        loading = null;
        throw error;
      });
  }
  return loading;
}

// Etapas de un plan (el completo del Anillo Verde es la suma de sus dos etapas).
export function stagesOf(plan, plans) {
  if (isPlace(plan)) return [];
  return plans.filter((p) => p.id.startsWith(`${plan.id}-etapa-`));
}

// Recorridos que se dibujan en el mapa: los que no se componen de otros.
export function drawnPlans(plans) {
  return plans.filter((p) => !stagesOf(p, plans).length);
}

// Tipos marcados (sin marcar, todos) y, con «Imprescindibles» marcado, sus categorías marcadas
// (sin marcar, todas). Las categorías no afectan a los paseos.
export function visiblePlans(plans, state) {
  const byType = state.tipos.length ? plans.filter((p) => state.tipos.includes(p.tipo)) : plans;
  const cats = state.tipos.includes('imprescindible') ? state.pcats || [] : [];
  return cats.length ? byType.filter((p) => p.tipo !== 'imprescindible' || cats.includes(p.categoria)) : byType;
}

function number(value, digits = 0) {
  return new Intl.NumberFormat(getLang(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
}

function km(plan) {
  return t('plan.km', { km: number(plan.distancia_km, 1) });
}

export function summary(plan) {
  const route = plan.circular || !plan.llegada
    ? t('plan.circular')
    : `${pick(plan.salida.nombre)} → ${pick(plan.llegada.nombre)}`;
  const climb = plan.desnivel_m != null ? t('plan.climb', { m: number(plan.desnivel_m) }) : null;
  return [route, km(plan), climb].filter(Boolean).join(' · ');
}

// ---------- Lista ----------

// Texto con la distancia en negrita donde va {d} («Recorrido a **600 m**»).
function withDistance(key, meters) {
  const [before, after = ''] = t(key, { d: '\u0000' }).split('\u0000');
  return [before, h('strong', { class: 'distance' }, formatDistance(meters)), after];
}

// Imprescindible: categoría, nombre y dirección; con la posición, la distancia al final.
function placeCard(plan, pos) {
  const distance = pos ? distanceMeters(pos, plan.coords) : null;
  return h('li', { class: 'card card--plan', 'data-cat': plan.tipo, 'data-id': plan.id },
    h('p', { class: 'card__lead', 'aria-hidden': 'true' }, icon(TYPE_ICON[plan.tipo], 'icon card__lead-icon')),
    h('div', { class: 'card__body' },
      h('p', { class: 'card__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'), t(`plan.cat.${plan.categoria}`)),
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/plan/${plan.id}`, 'data-plan': plan.id }, pick(plan.titulo))),
      h('p', { class: 'card__place' }, icon('i-pin', 'icon icon--sm'),
        h('span', {}, plan.direccion, distance != null ? [' · ', distanceTag(distance)] : null)),
    ),
  );
}

// `pos`: posición de la persona ([lat, lon]) o null. Con ella, distancia al punto más cercano
// del recorrido (o al lugar); no filtra ni reordena.
function card(plan, pos) {
  if (isPlace(plan)) return placeCard(plan, pos);
  const near = pos ? distanceToRoute(pos, plan.trazado) : null;
  return h('li', { class: 'card card--plan', 'data-cat': plan.tipo, 'data-id': plan.id },
    h('p', { class: 'card__lead', 'aria-hidden': 'true' }, icon(TYPE_ICON[plan.tipo], 'icon card__lead-icon')),
    h('div', { class: 'card__body' },
      h('p', { class: 'card__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'), t(`plan.kind.${plan.tipo}`)),
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/plan/${plan.id}`, 'data-plan': plan.id }, pick(plan.titulo))),
      h('p', { class: 'card__summary' }, summary(plan)),
      h('p', { class: 'card__place' }, icon('i-pin', 'icon icon--sm'), h('span', {}, t('plan.startAt', { lugar: pick(plan.salida.nombre) }))),
      near != null ? h('p', { class: 'card__place' }, icon('i-locate', 'icon icon--sm'),
        h('span', {}, withDistance('plan.near', near))) : null,
    ),
  );
}

export function renderPlanList(container, plans, pos = null) {
  clear(container);
  container.removeAttribute('aria-busy');
  container.append(h('ul', { class: 'cards', role: 'list' }, plans.map((plan) => card(plan, pos))));
}

export function renderPlanLoading(container) {
  clear(container);
  container.setAttribute('aria-busy', 'true');
  for (let i = 0; i < 3; i += 1) container.append(h('div', { class: 'skeleton', 'aria-hidden': 'true' }));
}

// Repinta una fila de chips y devuelve el foco al mismo chip si lo tenía (teclado).
function keepFocus(container, paint) {
  const focused = container.contains(document.activeElement) ? document.activeElement : null;
  const key = focused?.dataset.filter ? [focused.dataset.filter, focused.value] : null;
  clear(container);
  paint();
  if (key) container.querySelector(`input[data-filter="${key[0]}"][value="${key[1]}"]`)?.focus();
}

function chip(filter, value, checked, cat, label, count, iconName = null) {
  const input = h('input', { class: 'chip__input', type: 'checkbox', 'data-filter': filter, value });
  input.checked = checked;
  return h('label', { class: 'chip', 'data-cat': cat },
    input, iconName ? icon(iconName, 'icon icon--sm') : null, h('span', {}, label),
    h('span', { class: 'chip__count' }, count));
}

// Chips de tipo («Paseos», «Imprescindibles»), con su contador. Sin marcar, se ven todos.
export function renderPlanFilters(container, plans, state) {
  keepFocus(container, () => {
    for (const type of PLAN_TYPES) {
      const count = plans.filter((p) => p.tipo === type).length;
      if (count) container.append(chip('tipo', type, state.tipos.includes(type), type, t(`plan.type.${type}`), count, TYPE_ICON[type]));
    }
  });
}

// Subselector de los Imprescindibles (Museos, Iglesias, Arquitectura): solo con su chip marcado.
export function renderPlanCategories(container, plans, state) {
  const show = state.tipos.includes('imprescindible');
  container.hidden = !show;
  if (!show) {
    clear(container);
    return;
  }
  const places = plans.filter((p) => p.tipo === 'imprescindible');
  keepFocus(container, () => {
    for (const cat of PLACE_CATEGORIES) {
      const count = places.filter((p) => p.categoria === cat).length;
      if (count) container.append(chip('pcat', cat, (state.pcats || []).includes(cat), 'imprescindible', t(`plan.cats.${cat}`), count));
    }
  });
}

// ---------- Ficha ----------

function row(label, ...content) {
  return [h('dt', {}, label), h('dd', {}, content)];
}

function paragraphs(text) {
  return text.split(/\n\s*\n|\n/).filter((p) => p.trim()).map((p) => h('p', {}, p));
}

function link(href, text, rel = 'noopener noreferrer') {
  return h('a', { href, target: '_blank', rel }, text);
}

// Fuentes: el Ayuntamiento (y su licencia) y, con ficha ampliada, Wikidata.
function attribution(plan, ficha) {
  return h('p', { class: 'detail__source' },
    `${t('footer.data')} `,
    link(plan.fuente_url, t('footer.source')),
    ' (', link(LICENSE_URL, plan.licencia, 'license noopener noreferrer'), ')',
    ' · ',
    link(plan.fuente_url, t('plan.dataSheet')),
    ficha?.wikidata_url ? [' · ', link(ficha.wikidata_url, t('plan.wikidata'))] : null);
}

function actions(plan, ficha = null) {
  const place = isPlace(plan);
  const target = place ? { coords: plan.coords, lugar: plan.titulo } : { coords: plan.salida.coords, lugar: plan.salida.nombre };
  const directions = directionsUrl(target);
  const label = t(place ? 'detail.directions' : 'plan.directions');
  return h('div', { class: 'detail__actions' },
    directions.startsWith('geo:')
      ? h('a', { class: 'button', href: directions }, icon('i-route', 'icon icon--sm'), h('span', {}, label))
      : externalLink(directions, label, 'i-route', 'button'),
    place ? null : externalLink(plan.gpx_url, t('plan.gpx'), 'i-file'),
    ficha?.web ? externalLink(ficha.web, t('plan.web'), 'i-external') : null,
    h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'share' }, icon('i-share', 'icon icon--sm'), h('span', {}, t('detail.share'))));
}

async function routeMap(container, plan, plans) {
  try {
    const { renderRouteMap, renderPlaceMap } = await import('./map.js?v=30');
    if (isPlace(plan)) await renderPlaceMap(container, plan);
    else await renderRouteMap(container, plan, stagesOf(plan, plans));
  } catch (error) {
    console.warn(error);
    container.remove();
  }
}

function closeButton() {
  return h('button', { class: 'icon-button detail__close', type: 'button', 'data-action': 'close-detail', 'aria-label': t('detail.close') }, icon('i-close'));
}

// Dónde (y distancia) y, si la ficha ampliada los trae, el año y quién lo proyectó.
function placeFacts(plan, pos, ficha) {
  const distance = pos ? distanceMeters(pos, plan.coords) : null;
  const authors = (ficha?.arquitectos || []).map((a) => pick(a)).filter(Boolean);
  return h('dl', { class: 'detail__facts' },
    row(t('detail.where'), h('span', {}, plan.direccion), distance != null ? h('span', {}, distanceTag(distance)) : null),
    ficha?.anio ? row(t('plan.year'), String(ficha.anio)) : null,
    authors.length ? row(t('plan.by'), new Intl.ListFormat(getLang(), { type: 'conjunction' }).format(authors)) : null);
}

// Foto de Commons copiada en la web: decorativa (alt vacío, como en los eventos), con su autor,
// su licencia y el enlace al fichero. Si no carga, se quita con su pie.
function photo(foto) {
  if (!foto) return null;
  const figure = h('figure', { class: 'detail__image detail__photo' });
  const img = h('img', { src: `${foto.src}${ASSET_QUERY}`, alt: '', width: foto.ancho, height: foto.alto, loading: 'lazy', decoding: 'async' });
  img.addEventListener('error', () => figure.remove(), { once: true });
  figure.append(img, h('figcaption', { class: 'detail__source' },
    `${t('plan.photo')}: ${foto.autor} · `,
    foto.licencia_url ? link(foto.licencia_url, foto.licencia, 'license noopener noreferrer') : foto.licencia,
    ' · ', link(foto.fuente_url, t('plan.commons'))));
  return figure;
}

// Texto de Wikipedia en el idioma de la web o, si no hay, en el otro (con su `lang`).
function wikiText(texto) {
  if (!texto) return null;
  const lang = getLang();
  const other = lang === 'es' ? 'eu' : 'es';
  const textLang = texto[lang] ? lang : texto[other] ? other : null;
  if (!textLang) return null;
  const text = texto[textLang];
  return h('section', { class: 'detail__section' },
    h('h3', { class: 'detail__heading' }, t('detail.description')),
    h('div', { class: 'detail__description prose', lang: textLang === lang ? null : textLang }, paragraphs(text.extracto)),
    h('p', { class: 'detail__source' },
      `${t('plan.text')}: ${t('plan.wikipedia')} (`, link(TEXT_LICENSE_URL, 'CC BY-SA 4.0', 'license noopener noreferrer'), ')',
      text.recortado ? ` · ${t('plan.fragment')}` : '',
      ' · ', link(text.url, t('plan.readMore'))));
}

// Zona de la ficha de un lugar que depende de la ficha ampliada.
// `ficha`: undefined = cargando, null = no ha llegado (aviso con «Reintentar»), objeto = ya está;
// sin `plan.ficha`, la ficha corta de siempre.
export function fillPlanDetail(container, plan, ficha, pos = null) {
  const more = container.querySelector('.detail__more');
  if (!more) return;
  const focused = more.contains(document.activeElement) ? document.activeElement.dataset.action : null;
  container.querySelector('.detail__facts')?.replaceWith(placeFacts(plan, pos, ficha || null));
  clear(more);
  more.removeAttribute('aria-busy');
  if (plan.ficha && ficha === undefined) {
    more.setAttribute('aria-busy', 'true');
    more.append(actions(plan), h('p', { class: 'muted detail__status', role: 'status' }, t('plan.loadingMore')), attribution(plan));
  } else if (plan.ficha && ficha === null) {
    more.append(actions(plan),
      h('div', { class: 'detail__status detail__status--error', role: 'status' },
        h('p', {}, t('plan.moreError')),
        h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'retry-plan-ficha' }, t('error.retry'))),
      attribution(plan));
  } else {
    more.append(...[actions(plan, ficha), photo(ficha?.foto), wikiText(ficha?.texto), attribution(plan, ficha)].filter(Boolean));
  }
  if (focused) more.querySelector(`[data-action="${focused}"]`)?.focus();
}

// Ficha ampliada de un lugar (planes/fichas/<id>.json), una vez por sesión.
const fichas = new Map();
export async function loadPlanFicha(plan) {
  if (fichas.has(plan.id)) return fichas.get(plan.id);
  const res = await fetch(`planes/fichas/${encodeURIComponent(plan.id)}.json?v=30`);
  if (!res.ok) throw new Error(`Ficha ${plan.id}: ${res.status}`);
  const ficha = await res.json();
  fichas.set(plan.id, ficha);
  return ficha;
}
export const cachedPlanFicha = (plan) => fichas.get(plan.id);

// `plans`: null si no se han podido cargar (aviso con «Reintentar»). `pos`: posición o null.
// `ficha` (lugares con ficha ampliada): undefined mientras llega, null si no ha llegado.
export function renderPlanDetail(container, plan, plans, pos = null, ficha = undefined) {
  clear(container);
  if (!plan) {
    container.removeAttribute('data-cat');
    const message = plans
      ? h('h2', { class: 'detail__title', id: 'detail-title', tabindex: '-1' }, t('plan.notFound'))
      : h('div', { class: 'detail__status detail__status--error', role: 'status' },
        h('h2', { class: 'detail__title', id: 'detail-title', tabindex: '-1' }, t('plan.loadError')),
        h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'retry-plans' }, t('error.retry')));
    container.append(h('header', { class: 'detail__header' }, closeButton()), h('div', { class: 'detail__content' }, message));
    return;
  }

  container.dataset.cat = plan.tipo;
  const place = isPlace(plan);
  const mapBox = h('div', { class: `detail__map${place ? '' : ' detail__map--route'}`, 'aria-hidden': 'true' });
  const description = pick(plan.descripcion);
  container.append(
    h('header', { class: 'detail__header' },
      h('p', { class: 'detail__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'),
        t(place ? `plan.cat.${plan.categoria}` : `plan.kind.${plan.tipo}`)),
      closeButton()),
    h('div', { class: 'detail__content' },
      h('h2', { class: 'detail__title', id: 'detail-title', tabindex: '-1' }, pick(plan.titulo)),
      place ? placeFacts(plan, pos, null) : h('dl', { class: 'detail__facts' },
        row(t('plan.distance'), plan.circular ? `${km(plan)} · ${t('plan.circular')}` : km(plan)),
        plan.desnivel_m != null ? row(t('plan.climbLabel'), `${number(plan.desnivel_m)} m`) : null,
        plan.altitud_min_m != null && plan.altitud_max_m != null
          ? row(t('plan.altitude'), t('plan.altitudeRange', { min: number(plan.altitud_min_m), max: number(plan.altitud_max_m) }))
          : null,
        row(t('plan.start'), h('span', { class: 'detail__strong' }, pick(plan.salida.nombre))),
        plan.llegada ? row(t('plan.end'), pick(plan.llegada.nombre)) : null),
      mapBox,
      place ? h('div', { class: 'detail__more' }) : [
        actions(plan),
        description ? h('section', { class: 'detail__section' },
          h('h3', { class: 'detail__heading' }, t('detail.description')),
          h('div', { class: 'detail__description prose' }, paragraphs(description))) : null,
        attribution(plan),
      ],
    ),
  );
  if (place) fillPlanDetail(container, plan, ficha, pos);
  routeMap(mapBox, plan, plans);
}
