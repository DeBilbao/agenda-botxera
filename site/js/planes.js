// Pestaña «Planes» (SPECS §5.2): planes para cualquier día (SPECS §4.4).
// - Paseos (planes/planes.json): el Anillo Verde y sus dos etapas, con su trazado.
// - Imprescindibles y «Comer y beber» (planes/imprescindibles.json): lugares de un punto.
//   Los que tienen `ficha` traen aparte (planes/fichas/<id>.json) foto, texto de Wikipedia y más.
//   imprescindibles.json no lleva ?v=: crece con la cola de lugares y el service worker lo pide
//   a la red primero (SPECS §12, 15-12-2026).

import { h, icon, clear } from './dom.js?v=35';
import { t, pick, getLang } from './i18n.js?v=35';
import { directionsUrl, externalLink } from './detail.js?v=35';
import { distanceToRoute, distanceMeters, formatDistance } from './geo.js?v=35';
import { distanceTag } from './render.js?v=35';

// Primero ver lugares, luego comer y tomar algo y después un paseo (chips y lista sin chips).
export const PLAN_TYPES = ['imprescindible', 'comer', 'paseo'];
// Categorías de cada tipo de lugar, en el orden de CATEGORIES del importador (subselector `pcat`).
export const PLACE_CATEGORIES = {
  imprescindible: ['museo', 'iglesia', 'arquitectura'],
  comer: ['bar', 'restaurante', 'copas'],
};
// ?v= con el que se ha cargado este módulo: las fotos se piden con él, como las fichas.
const ASSET_QUERY = new URL(import.meta.url).search;
export const TYPE_ICON = { paseo: 'i-planes', imprescindible: 'i-landmark', comer: 'i-comer' };
const FILES = ['planes/imprescindibles.json', 'planes/planes.json?v=35'];
const typeOrder = (plan) => PLAN_TYPES.indexOf(plan.tipo);

// Un plan de un solo punto (imprescindible) frente a un recorrido (paseo).
export const isPlace = (plan) => !plan.trazado;

async function fetchPlans(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return (await res.json()).planes || [];
}
const LICENSE_URL = 'https://creativecommons.org/licenses/by/3.0/es/';
const OSM_LICENSE_URL = 'https://www.openstreetmap.org/copyright';
// Textos de Wikipedia (extractos del resumen de cada artículo).
const TEXT_LICENSE_URL = 'https://creativecommons.org/licenses/by-sa/4.0/deed.es';

let loading = null;

// Se pide una vez, al entrar en la vista o abrir un plan; si falla, se puede reintentar.
export function loadPlans() {
  if (!loading) {
    loading = Promise.all(FILES.map(fetchPlans))
      // En el orden de PLAN_TYPES: sin chips marcados, la lista sale así (sort es estable).
      .then((lists) => lists.flat().sort((a, b) => typeOrder(a) - typeOrder(b)))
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

// Categorías marcadas que valen con los tipos marcados (las de un tipo desmarcado no cuentan).
export function activeCategories(state) {
  const allowed = state.tipos.flatMap((type) => PLACE_CATEGORIES[type] || []);
  return (state.pcats || []).filter((cat) => allowed.includes(cat));
}

// Tipos marcados (sin marcar, todos) y, en cada tipo de lugar marcado, sus categorías marcadas
// (sin marcar ninguna de ese tipo, todas). Las categorías no afectan a los paseos.
export function visiblePlans(plans, state) {
  const byType = state.tipos.length ? plans.filter((p) => state.tipos.includes(p.tipo)) : plans;
  const cats = activeCategories(state);
  return byType.filter((p) => {
    const own = (PLACE_CATEGORIES[p.tipo] || []).filter((cat) => cats.includes(cat));
    return !own.length || own.includes(p.categoria);
  });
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

// Subselector de cada tipo de lugar marcado: Museos, Iglesias, Arquitectura (Imprescindibles) y
// Bares, Restaurantes, Copas («Comer y beber»), en el orden de PLAN_TYPES.
export function renderPlanCategories(container, plans, state) {
  const types = PLAN_TYPES.filter((type) => PLACE_CATEGORIES[type] && state.tipos.includes(type));
  container.hidden = !types.length;
  if (!types.length) {
    clear(container);
    return;
  }
  keepFocus(container, () => {
    for (const type of types) {
      const places = plans.filter((p) => p.tipo === type);
      for (const cat of PLACE_CATEGORIES[type]) {
        const count = places.filter((p) => p.categoria === cat).length;
        if (count) container.append(chip('pcat', cat, (state.pcats || []).includes(cat), type, t(`plan.cats.${cat}`), count));
      }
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

// Fuentes: el Ayuntamiento (y su licencia) o, en los lugares propios, «Selección de Agenda Botxera»
// y OpenStreetMap (ODbL) si algo sale de allí (el objeto o, sin él, la dirección); con ficha
// ampliada, también Wikidata.
function attribution(plan, ficha) {
  const wikidata = ficha?.wikidata_url ? [' · ', link(ficha.wikidata_url, t('plan.wikidata'))] : null;
  if (!plan.fuente_url) {
    const osm = plan.osm ? `https://www.openstreetmap.org/${plan.osm}`
      : plan.direccion_origen?.startsWith('osm') ? OSM_LICENSE_URL : null;
    return h('p', { class: 'detail__source' },
      `${t('footer.data')} ${t('plan.selection')}`,
      osm ? [' · ', link(osm, t('plan.osm')), ' (', link(OSM_LICENSE_URL, 'ODbL', 'license noopener noreferrer'), ')'] : null,
      wikidata);
  }
  return h('p', { class: 'detail__source' },
    `${t('footer.data')} `,
    link(plan.fuente_url, t('footer.source')),
    ' (', link(LICENSE_URL, plan.licencia, 'license noopener noreferrer'), ')',
    ' · ',
    link(plan.fuente_url, t('plan.dataSheet')),
    wikidata);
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
    // La web que pega DeBilbao (o la de OSM, en los de la cola) manda sobre la de Wikidata.
    plan.web || ficha?.web ? externalLink(plan.web || ficha?.web, t('plan.web'), 'i-external') : null,
    h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'share' }, icon('i-share', 'icon icon--sm'), h('span', {}, t('detail.share'))));
}

async function routeMap(container, plan, plans) {
  try {
    const { renderRouteMap, renderPlaceMap } = await import('./map.js?v=35');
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

// Dónde (y distancia), horario, teléfono, cocina y servicios (de OSM) y, si la ficha ampliada los
// trae, el año y quién lo proyectó.
function placeFacts(plan, pos, ficha) {
  const distance = pos ? distanceMeters(pos, plan.coords) : null;
  const authors = (ficha?.arquitectos || []).map((a) => pick(a)).filter(Boolean);
  const hours = openingHours(plan.horario);
  const list = (items) => items.join(' · ');
  const cuisine = (plan.cocina || []).map((c) => t(`plan.cuisine.${c}`));
  const services = [plan.terraza ? t('plan.terrace') : null, plan.accesible ? t(`plan.accessible.${plan.accesible}`) : null].filter(Boolean);
  return h('dl', { class: 'detail__facts' },
    row(t('detail.where'), h('span', {}, plan.direccion), distance != null ? h('span', {}, distanceTag(distance)) : null),
    hours ? row(t('plan.hours'), hours) : null,
    plan.telefono ? row(t('plan.phone'), h('a', { href: `tel:${plan.telefono.replaceAll(' ', '')}` }, plan.telefono)) : null,
    cuisine.length ? row(t('plan.cuisine'), list(cuisine)) : null,
    services.length ? row(t('plan.services'), list(services)) : null,
    ficha?.anio ? row(t('plan.year'), String(ficha.anio)) : null,
    authors.length ? row(t('plan.by'), new Intl.ListFormat(getLang(), { type: 'conjunction' }).format(authors)) : null);
}

// Horario de OSM en formato simple («Mo-Fr 09:00-14:00,17:00-20:00; Su off»; el importador ya
// descarta los demás): una línea por regla, con los días en el idioma de la web. Si algo no
// cuadra, nada.
const DAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];
const RULE_RE = /^([A-Za-z,-]+) (off|[\d:,-]+)$/;
function openingHours(value) {
  if (!value) return null;
  const lines = [];
  for (const rule of value.split(';').map((r) => r.trim()).filter(Boolean)) {
    const match = RULE_RE.exec(rule);
    if (!match) return null;
    const days = match[1].split(',').map((range) => range.split('-').map((d) => {
      const i = DAYS.indexOf(d);
      return i < 0 ? null : t(`plan.day.${d}`);
    }));
    if (days.flat().includes(null)) return null;
    const when = days.map((range) => range.join('–')).join(', ');
    const hours = match[2] === 'off' ? t('plan.closed') : match[2].split(',').map((span) => span.replace('-', '–')).join(', ');
    lines.push(h('span', { class: 'detail__line' }, `${when}: ${hours}`));
  }
  return lines.length ? lines : null;
}

// «Por qué ir»: la nota de Agenda Botxera, en texto plano (textContent). En euskera, si no hay
// traducción, la de castellano con su `lang`.
function whyGo(plan) {
  const nota = plan.nota;
  if (!nota?.es) return null;
  const lang = getLang();
  const textLang = nota[lang] ? lang : 'es';
  return h('section', { class: 'detail__section' },
    h('h3', { class: 'detail__heading' }, t('plan.why')),
    h('p', { class: 'detail__description prose', lang: textLang === lang ? null : textLang }, nota[textLang]));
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

// Fotos de DeBilbao (CC BY 4.0, copiadas en la web, sin metadatos): la primera grande, como la de
// Commons, y las demás en una fila deslizable. Decorativas (alt vacío), con su autor y su licencia.
function ownPhotos(photos) {
  if (!photos?.length) return null;
  const image = (foto, cls) => {
    const img = h('img', { src: `${foto.src}${ASSET_QUERY}`, alt: '', width: foto.ancho, height: foto.alto, loading: 'lazy', decoding: 'async', class: cls });
    img.addEventListener('error', () => img.remove(), { once: true });
    return img;
  };
  const [first, ...rest] = photos;
  return h('figure', { class: 'detail__image detail__photo' },
    image(first),
    rest.length ? h('div', { class: 'detail__gallery', role: 'group', 'aria-label': t('plan.morePhotos'), tabindex: '0' },
      rest.map((foto) => image(foto, 'detail__gallery-item'))) : null,
    h('figcaption', { class: 'detail__source' },
      `${t('plan.photo')}: ${first.autor} · `, link(first.licencia_url, first.licencia, 'license noopener noreferrer')));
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
    more.append(...[actions(plan), whyGo(plan), ownPhotos(plan.fotos_propias),
      h('p', { class: 'muted detail__status', role: 'status' }, t('plan.loadingMore')), attribution(plan)].filter(Boolean));
  } else if (plan.ficha && ficha === null) {
    more.append(...[actions(plan), whyGo(plan), ownPhotos(plan.fotos_propias)].filter(Boolean),
      h('div', { class: 'detail__status detail__status--error', role: 'status' },
        h('p', {}, t('plan.moreError')),
        h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'retry-plan-ficha' }, t('error.retry'))),
      attribution(plan));
  } else {
    // Con foto propia y de Commons a la vez, manda la propia.
    const photos = plan.fotos_propias?.length ? ownPhotos(plan.fotos_propias) : photo(ficha?.foto);
    more.append(...[actions(plan, ficha), whyGo(plan), photos, wikiText(ficha?.texto), attribution(plan, ficha)].filter(Boolean));
  }
  if (focused) more.querySelector(`[data-action="${focused}"]`)?.focus();
}

// Ficha ampliada de un lugar (planes/fichas/<id>.json), una vez por sesión.
const fichas = new Map();
export async function loadPlanFicha(plan) {
  if (fichas.has(plan.id)) return fichas.get(plan.id);
  const res = await fetch(`planes/fichas/${encodeURIComponent(plan.id)}.json?v=35`);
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
