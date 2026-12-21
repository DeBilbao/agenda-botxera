// Pestaña «Planes» (SPECS §5.2): planes para cualquier día (SPECS §4.4).
// - Paseos (planes/planes.json): el Anillo Verde y sus dos etapas, con su trazado.
// - Imprescindibles y «Comer y beber» (planes/imprescindibles.json): lugares de un punto.
//   Los que tienen `ficha` traen aparte (planes/fichas/<id>.json) foto, texto de Wikipedia y más.
//   imprescindibles.json no lleva ?v=: crece con la cola de lugares y el service worker lo pide
//   a la red primero (SPECS §12, 15-12-2026).
// - Destacados (planes/destacados.json): las grandes citas del año, con cuándo caen (sin año), sus
//   apartados («Cuándo y dónde», «Qué encontrarás»…), sus enlaces y, si tienen un sitio principal,
//   su punto; arriba, el texto de entrada de la categoría (`intro`). Textos en es, eu, en y fr; si
//   falta el idioma de la interfaz, el castellano con lang="es". Ids `cita-<id>`; la foto de
//   Commons, si la hay, en planes/fichas/cita-<id>.json. Si hoy la cita está en la agenda
//   (`destacado.cita`, SPECS §3.8), la tarjeta dice «Hoy» y la ficha enlaza el evento.

import { h, icon, clear } from './dom.js?v=54';
import { t, pickLang, getLang, langIfOther } from './i18n.js?v=54';
import { directionsUrl, externalLink, hintElement, titleBlock, translateHintText, translateHintTextForLang } from './detail.js?v=54';
import { distanceToRoute, distanceMeters, formatDistance } from './geo.js?v=54';
import { distanceTag } from './render.js?v=54';
import { byNext } from './citas.js?v=54';
import { formatLong } from './dates.js?v=54';

// Primero las grandes citas, luego ver lugares, comer y tomar algo y después un paseo (chips y
// lista sin chips). Un tipo sin planes no tiene chip («Comer y beber», mientras no haya ninguno).
export const PLAN_TYPES = ['destacado', 'imprescindible', 'comer', 'paseo'];
// Categorías de cada tipo de lugar, en el orden de CATEGORIES del importador (subselector `pcat`).
export const PLACE_CATEGORIES = {
  imprescindible: ['museo', 'iglesia', 'arquitectura'],
  comer: ['bar', 'restaurante', 'copas'],
};
// ?v= con el que se ha cargado este módulo: las fotos se piden con él, como las fichas.
const ASSET_QUERY = new URL(import.meta.url).search;
export const TYPE_ICON = { destacado: 'i-cita', paseo: 'i-planes', imprescindible: 'i-landmark', comer: 'i-comer' };
const FILES = ['planes/destacados.json?v=54', 'planes/imprescindibles.json', 'planes/planes.json?v=54'];
const typeOrder = (plan) => PLAN_TYPES.indexOf(plan.tipo);
// Días antes de la cita en que la ficha ya enlaza su evento de la agenda («En la agenda: …»).
// 0: solo el mismo día («Hoy en la agenda: …»), como decidió DeBilbao (SPECS §12, 21-12-2026).
export const EVENT_LINK_DAYS_AHEAD = 0;

// Una gran cita (Destacados): puede no tener punto (sin `coords`, «Varios lugares»).
export const isCita = (plan) => plan.tipo === 'destacado';
// Un plan de un solo punto (imprescindible) frente a un recorrido (paseo).
export const isPlace = (plan) => !plan.trazado && !isCita(plan);

// Texto de entrada de los Destacados («Cómo elegir según el plan»), de planes/destacados.json.
let citasIntro = null;
export const plansIntro = () => citasIntro;

async function fetchPlans(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  const data = await res.json();
  if (data.intro) citasIntro = data.intro;
  return data.planes || [];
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

// Lo que se dibuja en el mapa: los recorridos que no se componen de otros, los lugares y las citas
// con punto (sin `coords`, no hay pin).
export function drawnPlans(plans) {
  return plans.filter((p) => (isCita(p) ? Boolean(p.coords) : !stagesOf(p, plans).length));
}

// Orden de la lista: el de PLAN_TYPES y, dentro de los Destacados, por la próxima vez que llega
// cada cita desde `today` (AAAA-MM-DD). Sin cuenta atrás: el orden es lo único que cambia.
export function orderPlans(plans, today) {
  const rank = new Map(byNext(plans.filter(isCita), today).map((plan, i) => [plan.id, i]));
  return [...plans].sort((a, b) => typeOrder(a) - typeOrder(b) || (rank.get(a.id) ?? 0) - (rank.get(b.id) ?? 0));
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

function dataSpan(field, className = null) {
  const picked = pickLang(field);
  if (!picked) return null;
  return h('span', { class: className, lang: langIfOther(picked.lang) }, picked.text);
}

// Texto de interfaz con un campo de datos dentro, con su `lang` si está en otro idioma.
function lineWithData(key, param, field) {
  const picked = pickLang(field);
  const [before, after = ''] = t(key, { [param]: '\u0000' }).split('\u0000');
  return [before, h('span', { lang: langIfOther(picked?.lang) }, picked?.text ?? ''), after];
}

export function summary(plan) {
  const route = plan.circular || !plan.llegada
    ? t('plan.circular')
    : [dataSpan(plan.salida.nombre), ' → ', dataSpan(plan.llegada.nombre)];
  const climb = plan.desnivel_m != null ? t('plan.climb', { m: number(plan.desnivel_m) }) : null;
  return [route, ' · ', km(plan), climb ? [' · ', climb] : null];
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
  const title = pickLang(plan.titulo);
  return h('li', { class: 'card card--plan', 'data-cat': plan.tipo, 'data-id': plan.id },
    h('p', { class: 'card__lead', 'aria-hidden': 'true' }, icon(TYPE_ICON[plan.tipo], 'icon card__lead-icon')),
    h('div', { class: 'card__body' },
      h('p', { class: 'card__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'), t(`plan.cat.${plan.categoria}`)),
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/plan/${plan.id}`, 'data-plan': plan.id, lang: langIfOther(title?.lang) }, title?.text ?? '')),
      h('p', { class: 'card__place' }, icon('i-pin', 'icon icon--sm'),
        h('span', {}, h('span', { lang: langIfOther('es') }, plan.direccion), distance != null ? [' · ', distanceTag(distance)] : null)),
    ),
  );
}

// Gran cita: cuándo cae (sin año) y el nombre; «Hoy» si hoy es la cita destacada de la agenda.
function citaCard(plan, today) {
  const title = pickLang(plan.titulo);
  return h('li', { class: 'card card--plan', 'data-cat': plan.tipo, 'data-id': plan.id },
    h('p', { class: 'card__lead', 'aria-hidden': 'true' }, icon(TYPE_ICON[plan.tipo], 'icon card__lead-icon')),
    h('div', { class: 'card__body' },
      h('p', { class: 'card__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'), dataSpan(plan.cuando_texto)),
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/plan/${plan.id}`, 'data-plan': plan.id, lang: langIfOther(title?.lang) }, title?.text ?? '')),
      today ? h('ul', { class: 'badges' }, h('li', { class: 'badge badge--today' }, t('plan.today'))) : null,
    ),
  );
}

// `pos`: posición de la persona ([lat, lon]) o null. Con ella, distancia al punto más cercano
// del recorrido (o al lugar); no filtra ni reordena. `today`: evento de hoy por id de cita.
function card(plan, pos, today) {
  if (isCita(plan)) return citaCard(plan, today.get(plan.cita));
  if (isPlace(plan)) return placeCard(plan, pos);
  const near = pos ? distanceToRoute(pos, plan.trazado) : null;
  const title = pickLang(plan.titulo);
  return h('li', { class: 'card card--plan', 'data-cat': plan.tipo, 'data-id': plan.id },
    h('p', { class: 'card__lead', 'aria-hidden': 'true' }, icon(TYPE_ICON[plan.tipo], 'icon card__lead-icon')),
    h('div', { class: 'card__body' },
      h('p', { class: 'card__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'), t(`plan.kind.${plan.tipo}`)),
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/plan/${plan.id}`, 'data-plan': plan.id, lang: langIfOther(title?.lang) }, title?.text ?? '')),
      h('p', { class: 'card__summary' }, summary(plan)),
      h('p', { class: 'card__place' }, icon('i-pin', 'icon icon--sm'),
        h('span', {}, lineWithData('plan.startAt', 'lugar', plan.salida.nombre))),
      near != null ? h('p', { class: 'card__place' }, icon('i-locate', 'icon icon--sm'),
        h('span', {}, withDistance('plan.near', near))) : null,
    ),
  );
}

// Texto de entrada de los Destacados: título y puntos con la etiqueta en negrita. Plegado
// (<details>, cerrado) para no empujar la lista en el móvil.
function citasIntroBlock(intro) {
  const title = pickLang(intro?.titulo);
  if (!title || !intro.puntos?.length) return null;
  return h('details', { class: 'plan-intro' },
    h('summary', { class: 'plan-intro__title' }, h('span', { lang: langIfOther(title.lang) }, title.text)),
    h('ul', { class: 'plan-intro__list', role: 'list' }, intro.puntos.map((point) => {
      const label = pickLang(point.etiqueta);
      const text = pickLang(point.texto);
      return h('li', {},
        h('strong', { lang: langIfOther(label?.lang) }, label?.text ?? ''),
        h('span', { lang: langIfOther(text?.lang) }, text?.text ?? ''));
    })));
}

// `intro`: texto de entrada de los Destacados (solo con su chip marcado) o null.
export function renderPlanList(container, plans, pos = null, today = new Map(), intro = null) {
  // Se conserva abierto o cerrado al repintar (cambio de idioma, posición…).
  const wasOpen = container.querySelector('.plan-intro')?.open;
  clear(container);
  container.removeAttribute('aria-busy');
  const block = intro ? citasIntroBlock(intro) : null;
  if (block && wasOpen) block.open = true;
  if (block) container.append(block);
  container.append(h('ul', { class: 'cards', role: 'list' }, plans.map((plan) => card(plan, pos, today))));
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
  const place = !plan.trazado;
  const target = !plan.coords && place ? null
    : place ? { coords: plan.coords, lugar: plan.lugar_nombre || plan.titulo } : { coords: plan.salida.coords, lugar: plan.salida.nombre };
  const directions = target ? directionsUrl(target) : null;
  const label = t(place ? 'detail.directions' : 'plan.directions');
  return h('div', { class: 'detail__actions' },
    !directions ? null : directions.startsWith('geo:')
      ? h('a', { class: 'button', href: directions }, icon('i-route', 'icon icon--sm'), h('span', {}, label))
      : externalLink(directions, label, 'i-route', 'button'),
    place ? null : externalLink(plan.gpx_url, t('plan.gpx'), 'i-file'),
    // Las citas no llevan web aquí (nunca la de Wikidata): sus enlaces van en «Enlaces».
    // La web que pega DeBilbao (o la de OSM, en los de la cola) manda sobre la de Wikidata.
    plan.web || (!isCita(plan) && ficha?.web) ? externalLink(plan.web || ficha.web, t('plan.web'), 'i-external') : null,
    h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'share' }, icon('i-share', 'icon icon--sm'), h('span', {}, t('detail.share'))));
}

async function routeMap(container, plan, plans) {
  try {
    const { renderRouteMap, renderPlaceMap } = await import('./map.js?v=54');
    if (!plan.trazado) await renderPlaceMap(container, plan);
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
  const authors = (ficha?.arquitectos || []).map((a) => pickLang(a)).filter(Boolean);
  const authorLangs = new Set(authors.map((a) => a.lang));
  const authorLang = authorLangs.size === 1 ? [...authorLangs][0] : null;
  const authorsText = authors.length
    ? new Intl.ListFormat(getLang(), { type: 'conjunction' }).format(authors.map((a) => a.text))
    : null;
  const hours = openingHours(plan.horario);
  const list = (items) => items.join(' · ');
  const cuisine = (plan.cocina || []).map((c) => t(`plan.cuisine.${c}`));
  const services = [plan.terraza ? t('plan.terrace') : null, plan.accesible ? t(`plan.accessible.${plan.accesible}`) : null].filter(Boolean);
  return h('dl', { class: 'detail__facts' },
    row(t('detail.where'), h('span', { lang: langIfOther('es') }, plan.direccion), distance != null ? h('span', {}, distanceTag(distance)) : null),
    hours ? row(t('plan.hours'), hours) : null,
    plan.telefono ? row(t('plan.phone'), h('a', { href: `tel:${plan.telefono.replaceAll(' ', '')}` }, plan.telefono)) : null,
    cuisine.length ? row(t('plan.cuisine'), list(cuisine)) : null,
    services.length ? row(t('plan.services'), list(services)) : null,
    ficha?.anio ? row(t('plan.year'), String(ficha.anio)) : null,
    authors.length ? row(t('plan.by'), h('span', { lang: langIfOther(authorLang) }, authorsText)) : null);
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

// «Por qué ir»: la nota de Agenda Botxera, en texto plano (textContent). Si falta en el idioma
// activo, se usa el de reserva con su `lang`.
function whyGo(plan) {
  const nota = pickLang(plan.nota);
  if (!nota?.text) return null;
  return h('section', { class: 'detail__section' },
    h('h3', { class: 'detail__heading' }, t('plan.why')),
    h('p', { class: 'detail__description prose', lang: langIfOther(nota.lang) }, nota.text));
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

// Texto de Wikipedia en el idioma de la web o, si no hay, en la lengua de reserva (con su `lang`).
function wikiText(texto) {
  if (!texto) return null;
  const picked = pickLang(texto);
  if (!picked?.text) return null;
  const text = picked.text;
  return h('section', { class: 'detail__section' },
    h('h3', { class: 'detail__heading' }, t('detail.description')),
    h('div', { class: 'detail__description prose', lang: langIfOther(picked.lang) }, paragraphs(text.extracto)),
    h('p', { class: 'detail__source' },
      `${t('plan.text')}: ${t('plan.wikipedia')} (`, link(TEXT_LICENSE_URL, 'CC BY-SA 4.0', 'license noopener noreferrer'), ')',
      text.recortado ? ` · ${t('plan.fragment')}` : '',
      ' · ', link(text.url, t('plan.readMore'))));
}

// Aviso de traducir del plan: solo si la nota, la descripción o el extracto de Wikipedia se
// muestran en un idioma distinto del de la interfaz. Mientras llega la ficha, se sabe que un
// lugar con ficha ampliada tendrá extracto (en castellano o euskera).
function planHintText(plan, ficha) {
  const fields = [ficha?.texto, plan.nota, plan.descripcion, ...(plan.apartados || []).map((a) => a.texto)];
  for (const field of fields) {
    const text = translateHintText(field);
    if (text) return text;
  }
  if (ficha === undefined && plan.ficha && !fields.some(Boolean)) return translateHintTextForLang('es');
  return null;
}

function updatePlanHint(container, plan, ficha) {
  const block = container.querySelector('.detail__title-block');
  if (!block) return;
  const existing = block.querySelector('.detail__translate-hint');
  const text = planHintText(plan, ficha);
  if (existing && text) existing.textContent = text;
  else if (existing) existing.remove();
  else if (text) block.append(hintElement(text));
}

// Zona de la ficha de un lugar que depende de la ficha ampliada.
// `ficha`: undefined = cargando, null = no ha llegado (aviso con «Reintentar»), objeto = ya está;
// sin `plan.ficha`, la ficha corta de siempre.
export function fillPlanDetail(container, plan, ficha, pos = null) {
  const more = container.querySelector('.detail__more');
  if (!more) return;
  updatePlanHint(container, plan, ficha);
  if (isCita(plan)) {
    fillCitaDetail(more, plan, ficha);
    return;
  }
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

// ---------- Ficha de una gran cita (Destacados) ----------

// Cuándo (sin año) y dónde: el sitio principal o «Varios lugares».
function citaFacts(plan, pos) {
  const place = pickLang(plan.lugar_nombre);
  const distance = pos && plan.coords ? distanceMeters(pos, plan.coords) : null;
  return h('dl', { class: 'detail__facts' },
    row(t('detail.when'), h('span', { class: 'detail__strong', lang: langIfOther(pickLang(plan.cuando_texto)?.lang) }, pickLang(plan.cuando_texto)?.text ?? '')),
    row(t('detail.where'), place ? h('span', { lang: langIfOther(place.lang) }, place.text) : t('place.various'),
      distance != null ? h('span', {}, distanceTag(distance)) : null));
}

// «Hoy en la agenda: {titulo}», enlazado a la ficha del evento, si hoy es la cita destacada. Con
// EVENT_LINK_DAYS_AHEAD > 0, también antes: «En la agenda: {fecha} · {titulo}» (`soon`: { event, day }).
function todayInAgenda(event, soon = null) {
  const target = event || soon?.event;
  if (!target) return null;
  const title = pickLang(target.titulo);
  const text = event ? t('plan.todayInAgenda', { titulo: '\u0000' })
    : t('plan.inAgenda', { fecha: formatLong(soon.day), titulo: '\u0000' });
  const [before, after = ''] = text.split('\u0000');
  return h('p', { class: 'detail__today' }, icon('i-cita', 'icon icon--sm'),
    h('span', {}, before,
      h('a', { href: `#/evento/${target.id}`, 'data-event': target.id, lang: langIfOther(title?.lang) }, title?.text ?? ''), after));
}

// Apartados de la ficha, en orden: título (plan.apartado.<clave>) y texto en un párrafo.
function citaSections(plan) {
  return (plan.apartados || []).map((section) => {
    const text = pickLang(section.texto);
    if (!text?.text) return null;
    return h('section', { class: 'detail__section' },
      h('h3', { class: 'detail__heading' }, t(`plan.apartado.${section.clave}`)),
      h('p', { class: 'detail__description prose', lang: langIfOther(text.lang) }, text.text));
  });
}

// Enlaces oficiales de la cita, como los «Enlaces» de un evento (se abren en otra pestaña).
function citaLinks(plan) {
  if (!plan.enlaces?.length) return null;
  return h('section', { class: 'detail__section' },
    h('h3', { class: 'detail__heading' }, t('detail.links')),
    h('ul', { class: 'detail__links', role: 'list' }, plan.enlaces.map((link) => {
      const label = pickLang(link.texto);
      return h('li', {}, externalLink(link.url, label?.text || link.url, 'i-external', 'detail__link', label?.lang));
    })));
}

// Apartados y enlaces (los nuestros, nunca los de Wikipedia), foto de Commons si la hay y fuentes.
// `ficha`: undefined mientras llega la foto; null si no hay o no ha llegado (la ficha queda corta).
function fillCitaDetail(more, plan, ficha) {
  const focused = more.contains(document.activeElement) ? document.activeElement.dataset.action : null;
  clear(more);
  const loading = plan.ficha && ficha === undefined;
  if (loading) more.setAttribute('aria-busy', 'true');
  else more.removeAttribute('aria-busy');
  more.append(...[
    actions(plan),
    ...citaSections(plan),
    citaLinks(plan),
    loading ? null : photo(ficha?.foto),
    attribution(plan, ficha || null),
  ].filter(Boolean));
  if (focused) more.querySelector(`[data-action="${focused}"]`)?.focus();
}

function renderCitaDetail(container, plan, pos, ficha, event, soon) {
  const title = pickLang(plan.titulo);
  const hint = planHintText(plan, ficha);
  const mapBox = plan.coords ? h('div', { class: 'detail__map', 'aria-hidden': 'true' }) : null;
  container.append(
    h('header', { class: 'detail__header' },
      h('p', { class: 'detail__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'), t('plan.kind.destacado')),
      closeButton()),
    h('div', { class: 'detail__content' },
      titleBlock(title, hint ? hintElement(hint) : null),
      citaFacts(plan, pos),
      todayInAgenda(event, soon),
      mapBox,
      h('div', { class: 'detail__more' })));
  fillCitaDetail(container.querySelector('.detail__more'), plan, ficha);
  if (mapBox) routeMap(mapBox, plan, []);
}

// Ficha ampliada de un lugar (planes/fichas/<id>.json), una vez por sesión.
const fichas = new Map();
export async function loadPlanFicha(plan) {
  if (fichas.has(plan.id)) return fichas.get(plan.id);
  const res = await fetch(`planes/fichas/${encodeURIComponent(plan.id)}.json?v=54`);
  if (!res.ok) throw new Error(`Ficha ${plan.id}: ${res.status}`);
  const ficha = await res.json();
  fichas.set(plan.id, ficha);
  return ficha;
}
export const cachedPlanFicha = (plan) => fichas.get(plan.id);

// `plans`: null si no se han podido cargar (aviso con «Reintentar»). `pos`: posición o null.
// `ficha` (lugares con ficha ampliada): undefined mientras llega, null si no ha llegado.
// `today`: evento de hoy por id de cita (Destacados); `soon`: { event, day } de los próximos
// EVENT_LINK_DAYS_AHEAD días (vacío con 0).
export function renderPlanDetail(container, plan, plans, pos = null, ficha = undefined, today = new Map(), soon = new Map()) {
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
  if (isCita(plan)) {
    renderCitaDetail(container, plan, pos, ficha, today.get(plan.cita), soon.get(plan.cita));
    return;
  }
  const place = isPlace(plan);
  const mapBox = h('div', { class: `detail__map${place ? '' : ' detail__map--route'}`, 'aria-hidden': 'true' });
  const description = pickLang(plan.descripcion);
  const title = pickLang(plan.titulo);
  const hint = planHintText(plan, ficha);
  const start = plan.salida ? pickLang(plan.salida.nombre) : null;
  const end = plan.llegada ? pickLang(plan.llegada.nombre) : null;
  container.append(
    h('header', { class: 'detail__header' },
      h('p', { class: 'detail__cat' }, icon(TYPE_ICON[plan.tipo], 'icon icon--sm'),
        t(place ? `plan.cat.${plan.categoria}` : `plan.kind.${plan.tipo}`)),
      closeButton()),
    h('div', { class: 'detail__content' },
      titleBlock(title, hint ? hintElement(hint) : null),
      place ? placeFacts(plan, pos, null) : h('dl', { class: 'detail__facts' },
        row(t('plan.distance'), plan.circular ? `${km(plan)} · ${t('plan.circular')}` : km(plan)),
        plan.desnivel_m != null ? row(t('plan.climbLabel'), `${number(plan.desnivel_m)} m`) : null,
        plan.altitud_min_m != null && plan.altitud_max_m != null
          ? row(t('plan.altitude'), t('plan.altitudeRange', { min: number(plan.altitud_min_m), max: number(plan.altitud_max_m) }))
          : null,
        row(t('plan.start'), h('span', { class: 'detail__strong', lang: langIfOther(start?.lang) }, start?.text ?? '')),
        end ? row(t('plan.end'), h('span', { lang: langIfOther(end.lang) }, end.text)) : null),
      mapBox,
      place ? h('div', { class: 'detail__more' }) : [
        actions(plan),
        description?.text ? h('section', { class: 'detail__section' },
          h('h3', { class: 'detail__heading' }, t('detail.description')),
          h('div', { class: 'detail__description prose', lang: langIfOther(description.lang) }, paragraphs(description.text))) : null,
        attribution(plan),
      ],
    ),
  );
  if (place) fillPlanDetail(container, plan, ficha, pos);
  routeMap(mapBox, plan, plans);
}
