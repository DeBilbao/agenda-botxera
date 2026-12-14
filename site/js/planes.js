// Pestaña «Planes» (SPECS §5.2): planes para cualquier día (SPECS §4.4).
// - Paseos (planes/planes.json): el Anillo Verde y sus dos etapas, con su trazado.
// - Imprescindibles (planes/imprescindibles.json): museos, iglesias y arquitectura; un punto.

import { h, icon, clear } from './dom.js?v=21';
import { t, pick, getLang } from './i18n.js?v=21';
import { directionsUrl, externalLink } from './detail.js?v=21';
import { distanceToRoute, distanceMeters, formatDistance } from './geo.js?v=21';
import { distanceTag } from './render.js?v=21';

export const PLAN_TYPES = ['paseo', 'imprescindible'];
const TYPE_ICON = { paseo: 'i-planes', imprescindible: 'i-landmark' };
const FILES = ['planes/planes.json?v=21', 'planes/imprescindibles.json?v=21'];

// Un plan de un solo punto (imprescindible) frente a un recorrido (paseo).
export const isPlace = (plan) => !plan.trazado;

async function fetchPlans(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return (await res.json()).planes || [];
}
const LICENSE_URL = 'https://creativecommons.org/licenses/by/3.0/es/';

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

export function visiblePlans(plans, state) {
  return state.tipos.length ? plans.filter((p) => state.tipos.includes(p.tipo)) : plans;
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

// Chips de tipo («Paseos», «Imprescindibles»), con su contador. Sin marcar, se ven todos.
export function renderPlanFilters(container, plans, state) {
  clear(container);
  for (const type of PLAN_TYPES) {
    const count = plans.filter((p) => p.tipo === type).length;
    if (!count) continue;
    const input = h('input', { class: 'chip__input', type: 'checkbox', 'data-filter': 'tipo', value: type });
    input.checked = state.tipos.includes(type);
    container.append(h('label', { class: 'chip', 'data-cat': type },
      input, icon(TYPE_ICON[type], 'icon icon--sm'), h('span', {}, t(`plan.type.${type}`)),
      h('span', { class: 'chip__count' }, count)));
  }
}

// ---------- Ficha ----------

function row(label, ...content) {
  return [h('dt', {}, label), h('dd', {}, content)];
}

function paragraphs(text) {
  return text.split(/\n\s*\n/).map((p) => h('p', {}, p));
}

function attribution(plan) {
  return h('p', { class: 'detail__source' },
    `${t('footer.data')} `,
    h('a', { href: plan.fuente_url, target: '_blank', rel: 'noopener noreferrer' }, t('footer.source')),
    ' (', h('a', { href: LICENSE_URL, target: '_blank', rel: 'license noopener noreferrer' }, plan.licencia), ')',
    ' · ',
    h('a', { href: plan.fuente_url, target: '_blank', rel: 'noopener noreferrer' }, t('plan.dataSheet')));
}

function actions(plan) {
  const place = isPlace(plan);
  const target = place ? { coords: plan.coords, lugar: plan.titulo } : { coords: plan.salida.coords, lugar: plan.salida.nombre };
  const directions = directionsUrl(target);
  const label = t(place ? 'detail.directions' : 'plan.directions');
  return h('div', { class: 'detail__actions' },
    directions.startsWith('geo:')
      ? h('a', { class: 'button', href: directions }, icon('i-route', 'icon icon--sm'), h('span', {}, label))
      : externalLink(directions, label, 'i-route', 'button'),
    place ? null : externalLink(plan.gpx_url, t('plan.gpx'), 'i-file'),
    h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'share' }, icon('i-share', 'icon icon--sm'), h('span', {}, t('detail.share'))));
}

async function routeMap(container, plan, plans) {
  try {
    const { renderRouteMap, renderPlaceMap } = await import('./map.js?v=21');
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

// Ficha de un imprescindible: categoría, nombre, dirección (y distancia), minimapa, «Cómo llegar»,
// «Compartir» y atribución. Sin descripción: la fuente no la trae y no se inventa.
function placeFacts(plan, pos) {
  const distance = pos ? distanceMeters(pos, plan.coords) : null;
  return h('dl', { class: 'detail__facts' },
    row(t('detail.where'), h('span', {}, plan.direccion), distance != null ? h('span', {}, distanceTag(distance)) : null));
}

// `plans`: null si no se han podido cargar (aviso con «Reintentar»). `pos`: posición o null.
export function renderPlanDetail(container, plan, plans, pos = null) {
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
      place ? placeFacts(plan, pos) : h('dl', { class: 'detail__facts' },
        row(t('plan.distance'), plan.circular ? `${km(plan)} · ${t('plan.circular')}` : km(plan)),
        plan.desnivel_m != null ? row(t('plan.climbLabel'), `${number(plan.desnivel_m)} m`) : null,
        plan.altitud_min_m != null && plan.altitud_max_m != null
          ? row(t('plan.altitude'), t('plan.altitudeRange', { min: number(plan.altitud_min_m), max: number(plan.altitud_max_m) }))
          : null,
        row(t('plan.start'), h('span', { class: 'detail__strong' }, pick(plan.salida.nombre))),
        plan.llegada ? row(t('plan.end'), pick(plan.llegada.nombre)) : null),
      mapBox,
      actions(plan),
      description ? h('section', { class: 'detail__section' },
        h('h3', { class: 'detail__heading' }, t('detail.description')),
        h('div', { class: 'detail__description prose' }, paragraphs(description))) : null,
      attribution(plan),
    ),
  );
  routeMap(mapBox, plan, plans);
}
