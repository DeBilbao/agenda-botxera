// Pintado de la lista, las tarjetas, los filtros y los estados (SPECS §5.2–5.4, §5.7).

import { h, icon, clear, append, joinParts } from './dom.js?v=51';
import { t, list, plural, pickLang, langIfOther, hourText } from './i18n.js?v=51';
import { formatLong, formatUntil, capitalize, weekday } from './dates.js?v=51';
import { CATEGORIES, QUICK_ORDER, EVENT_LANGS, dayTimes } from './filters.js?v=51';
import { hasFilters } from './state.js?v=51';
import { formatDistance } from './geo.js?v=51';

export const NEAR_RADII = [500, 1000, 2000];
export const NEAR_DEFAULT = 1000;

// ---------- Tarjeta ----------

// Solo se omite la hora repetida al final de una fecha. Los horarios con varios pases se conservan.
function timeNote(text, time) {
  const match = text?.match(/^([^:]+)[,:]\s*(\d{1,2}:\d{2})\s*$/);
  return match && match[2].padStart(5, '0') === time ? match[1] : text;
}

function cardTime(event, day) {
  const { times, exact } = dayTimes(event, day);
  if (!times.length) {
    return h('p', { class: 'card__time card__time--variable' }, t('time.variable'));
  }
  const main = event.hora_fin && !event.horas_dia
    ? [h('span', {}, `${times[0]}–${event.hora_fin}`)]
    : times.map((time) => h('span', {}, time));
  const hour = hourText(event);
  const note = exact ? null : timeNote(hour?.text, times[0]);
  return h('p', { class: 'card__time' }, h('time', {}, main), note ? h('span', { class: 'card__time-note', lang: langIfOther(hour.lang) }, note) : null);
}

// Precio breve para la tarjeta: solo un importe en euros corto («15 €», «15 / 18 €»).
// Los textos largos o sin importe («Consultar», «Tarifas del museo») se ven en la ficha.
export function shortPrice(event) {
  const price = pickLang(event.precio);
  if (!price || event.gratuito === true) return null;
  return price.text.length <= 14 && /\d/.test(price.text) && price.text.includes('€') ? price : null;
}

export function badges(event, day, { withPrice = true } = {}) {
  const items = [];
  if (event.estado) items.push(h('li', { class: `badge badge--status badge--${event.estado}` }, t(`estado.${event.estado}`)));
  if (event.gratuito === true) items.push(h('li', { class: 'badge badge--free' }, t('badge.free')));
  const price = withPrice ? shortPrice(event) : null;
  if (price) items.push(h('li', { class: 'badge badge--price' }, h('span', { class: 'sr-only' }, `${t('detail.price')}: `), h('span', { lang: langIfOther(price.lang) }, price.text)));
  if (event.idioma) items.push(h('li', { class: 'badge badge--lang' }, t(`idioma.${event.idioma}`)));
  if (day && !event.permanente && event.fin > day) items.push(h('li', { class: 'badge badge--until' }, formatUntil(event.fin)));
  return items.length ? h('ul', { class: 'badges' }, items) : null;
}

// Distancia al final de la línea del lugar: «Teatro Arriaga · Ibaiondo · 350 m».
export function distanceTag(meters) {
  return [h('span', { class: 'sr-only' }, `${t('near.distanceSr')} `), h('strong', { class: 'distance' }, formatDistance(meters))];
}

function placeLine(event, distance) {
  // Programas e itinerantes: no tienen un lugar único y no es un fallo de los datos.
  if (event.varios_lugares && !event.lugar) {
    return h('p', { class: 'card__place' }, icon('i-route', 'icon icon--sm'), h('span', {}, t('place.various')));
  }
  const lugar = pickLang(event.lugar);
  const distrito = event.distrito ? { text: event.distrito, lang: 'es' } : null;
  const parts = [];
  if (lugar) parts.push(h('span', { lang: langIfOther(lugar.lang) }, lugar.text));
  if (distrito) parts.push(h('span', { lang: langIfOther(distrito.lang) }, distrito.text));
  const noMap = event.coords ? null : h('span', { class: 'card__nomap' }, t('map.noLocation'));
  if (!parts.length) {
    return h('p', { class: 'card__place' }, icon('i-pin-off', 'icon icon--sm'), noMap);
  }
  const meters = event.coords && distance ? distance(event) : null;
  return h('p', { class: 'card__place' }, icon(event.coords ? 'i-pin' : 'i-pin-off', 'icon icon--sm'),
    h('span', {}, joinParts(parts), noMap ? [' · ', noMap] : null, meters != null ? [' · ', distanceTag(meters)] : null));
}

function card(event, day, distance) {
  const title = pickLang(event.titulo);
  return h('li', { class: 'card', 'data-cat': event.categoria, 'data-id': event.id, 'data-estado': event.estado || null },
    cardTime(event, day),
    h('div', { class: 'card__body' },
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/evento/${event.id}`, 'data-event': event.id, lang: langIfOther(title?.lang) }, title?.text ?? '')),
      placeLine(event, distance),
      h('div', { class: 'card__meta' },
        h('p', { class: 'card__cat' }, icon(`cat-${event.categoria}`, 'icon icon--sm'), t(`cat.${event.categoria}`)),
        badges(event, day),
      ),
    ),
  );
}

// ---------- Destacado hoy (SPECS §5.2) ----------

// Las imágenes solo se enlazan desde KulturKlik (CSP, SPECS §6).
const IMAGE_ORIGIN = 'https://opendata.euskadi.eus/';

function featuredTitle(vista) {
  if (vista === 'manana') return t('featured.tomorrow');
  if (vista === 'finde') return t('featured.weekend');
  return t('featured.today');
}

// «Hoy en Bilbao», «Mañana en Bilbao» o «Sábado en Bilbao».
function featuredWhen(vista, day) {
  if (vista === 'manana') return t('featured.whenTomorrow');
  if (vista === 'finde') return t('featured.whenDay', { dia: capitalize(list('date.days')[weekday(day)] ?? '') });
  return t('featured.whenToday');
}

// Hora y lugar, solo de los datos: «Horario variable · Arenal · Ibaiondo».
function featuredFacts(event, day, distance) {
  const { times } = dayTimes(event, day);
  const time = !times.length ? t('time.variable')
    : event.hora_fin && !event.horas_dia ? `${times[0]}–${event.hora_fin}` : times.join(' · ');
  const parts = [h('span', { class: 'card__facts-time' }, time)];
  if (event.varios_lugares && !event.lugar) {
    parts.push(h('span', {}, t('place.various')));
  } else {
    const lugar = pickLang(event.lugar);
    if (lugar) parts.push(h('span', { lang: langIfOther(lugar.lang) }, lugar.text));
    if (event.distrito) parts.push(h('span', { lang: langIfOther('es') }, event.distrito));
    if (!event.coords) parts.push(h('span', { class: 'card__nomap' }, t('map.noLocation')));
  }
  const meters = event.coords && distance ? distance(event) : null;
  return h('p', { class: 'card__facts' }, joinParts(parts), meters != null ? [' · ', distanceTag(meters)] : null);
}

function featuredCard({ event, day }, vista, distance) {
  const title = pickLang(event.titulo);
  const name = pickLang(event.destacado?.nombre);
  const src = typeof event.imagen === 'string' && event.imagen.startsWith(IMAGE_ORIGIN) ? event.imagen : null;
  // Decorativa (alt vacío): el título ya lo dice. Si falla, se quita y la tarjeta queda solo con texto.
  const photo = src ? h('img', {
    class: 'card__photo', src, alt: '', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer',
    onerror: (ev) => ev.currentTarget.remove(),
  }) : null;
  return h('li', { class: 'card card--featured', 'data-cat': event.categoria, 'data-id': event.id, 'data-estado': event.estado || null },
    photo,
    h('div', { class: 'card__body' },
      h('p', { class: 'card__kicker' }, icon(`cat-${event.categoria}`, 'icon icon--sm'),
        h('span', {}, featuredWhen(vista, day), name ? [' · ', h('span', { lang: langIfOther(name.lang) }, name.text)] : null)),
      h('h3', { class: 'card__title' },
        h('a', { class: 'card__link', href: `#/evento/${event.id}`, 'data-event': event.id, lang: langIfOther(title?.lang) }, title?.text ?? '')),
      featuredFacts(event, day, distance),
    ),
  );
}

function renderFeatured(featured, vista, distance) {
  const title = featuredTitle(vista);
  return h('section', { class: 'section section--featured', 'aria-label': title },
    h('h2', { class: 'section__title' }, title),
    h('ul', { class: 'cards', role: 'list' }, featured.map((f) => featuredCard(f, vista, distance))));
}

// ---------- Lista ----------

function sectionTitle(section) {
  if (section.dayTitle) return capitalize(formatLong(section.dayTitle));
  return t(section.titleKey);
}

function renderSection(section, distance) {
  const list = h('ul', { class: 'cards', role: 'list' }, section.items.map((e) => card(e, section.day, distance)));
  if (section.collapsed) {
    return h('details', { class: 'section section--started' },
      h('summary', { class: 'section__summary' },
        h('h2', { class: 'section__title' }, `${sectionTitle(section)} (${section.items.length})`),
        icon('i-chevron', 'icon section__chevron')),
      list);
  }
  return h('section', { class: 'section', 'aria-label': sectionTitle(section) },
    h('h2', { class: 'section__title' }, sectionTitle(section)), list);
}

function note(state, view) {
  // «Cerca de mí»: línea recta y cuántos se quedan fuera por no tener ubicación (con 0, solo lo primero).
  if (view.near) return h('p', { class: 'note note--plain' }, plural('near.note', view.excluded));
  if (state.vista === 'manana' || state.vista === 'finde') {
    return h('p', { class: 'note note--plain' }, t('note.limited'));
  }
  if (state.vista === 'siempre') {
    return h('p', { class: 'note note--plain' }, t('note.siempre'));
  }
  return null;
}

function emptyState(state, view) {
  if (view.near) {
    const radius = view.near.radius;
    const wider = NEAR_RADII[NEAR_RADII.length - 1];
    return h('div', { class: 'empty' },
      h('p', {}, t('near.empty', { d: formatDistance(radius) })),
      radius < wider ? h('button', { class: 'button', type: 'button', 'data-action': 'near-widen', value: wider }, t('near.widen', { d: formatDistance(wider) })) : null,
      hasFilters(state) ? h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'clear-filters' }, t('empty.filters.action')) : null);
  }
  if (hasFilters(state)) {
    return h('div', { class: 'empty' },
      h('p', {}, t('empty.filters')),
      h('button', { class: 'button', type: 'button', 'data-action': 'clear-filters' }, t('empty.filters.action')));
  }
  return h('div', { class: 'empty' }, h('p', {}, t(state.vista === 'hoy' ? 'empty.today' : 'empty.day')));
}

// `distance(event)`: metros hasta la persona, o null si no se conoce su posición.
export function renderList(container, view, state, distance = null) {
  clear(container);
  container.removeAttribute('aria-busy');
  container.append(...[note(state, view)].filter(Boolean));
  if (!view.total) {
    container.append(emptyState(state, view));
    return;
  }
  if (view.featured?.length) container.append(renderFeatured(view.featured, state.vista, distance));
  container.append(...view.sections.map((section) => renderSection(section, distance)));
}

export function renderError(container, onRetry, messageKey = 'error.load') {
  clear(container);
  container.removeAttribute('aria-busy');
  container.append(h('div', { class: 'empty empty--error', role: 'alert' },
    h('p', {}, t(messageKey)),
    h('button', { class: 'button', type: 'button', onclick: onRetry }, t('error.retry'))));
}

// ---------- Barra de resultados y estado de los datos ----------

export function renderResults(el, total, state, nearActive = false) {
  clear(el);
  el.append(h('p', { class: 'results__count', 'aria-live': 'polite' }, plural('results', total)));
  if (hasFilters(state) || nearActive) {
    el.append(h('button', { class: 'link-button', type: 'button', 'data-action': 'clear-filters' }, t('filters.clear')));
  }
}

// ---------- Filtros ----------

function chip({ name, value, label, iconName, cat, count, lang = null, hideEmpty = false }) {
  return h('label', { class: 'chip', 'data-cat': cat, 'data-hide-empty': hideEmpty ? '' : null },
    h('input', { class: 'chip__input', type: 'checkbox', 'data-filter': name, value }),
    iconName ? icon(iconName, 'icon icon--sm') : null,
    h('span', { lang: langIfOther(lang) }, label),
    count !== undefined ? h('span', { class: 'chip__count', 'data-count': value }) : null);
}

function categoryChip(cat) {
  return chip({ name: 'cat', value: cat, cat, label: t(`cat.${cat}`), iconName: `cat-${cat}`, count: true });
}

// Marca aparte, como «Gratis»: se combina con las categorías y se oculta si no hay ninguno.
function kidsChip() {
  return chip({ name: 'ninos', value: 'ninos', label: t('filters.kids'), count: true, hideEmpty: true });
}

function group(legend, chips) {
  return h('fieldset', { class: 'filter-group' }, h('legend', { class: 'filter-group__legend' }, legend), h('div', { class: 'chips chips--wrap' }, chips));
}

// «Cerca de mí» en el panel: No · 500 m · 1 km · 2 km.
function nearGroup(name) {
  const options = [0, ...NEAR_RADII].map((radius) => h('label', { class: 'chip chip--near' },
    h('input', { class: 'chip__input', type: 'radio', name, value: radius, 'data-near': '' }),
    h('span', {}, radius ? formatDistance(radius) : t('near.off'))));
  return h('fieldset', { class: 'filter-group' },
    h('legend', { class: 'filter-group__legend' }, t('near.title')),
    h('div', { class: 'chips chips--wrap' }, options),
    h('p', { class: 'filter-group__note' }, t('near.privacy')));
}

// Panel completo de filtros.
export function renderFilterPanel(container, districtList, { geo = false } = {}) {
  clear(container);
  append(container, [
    geo ? nearGroup(`near-${container.id}`) : null,
    group(t('filters.category'), CATEGORIES.map(categoryChip)),
    group(t('filters.price'), [chip({ name: 'gratis', value: '1', label: t('filters.free') })]),
    group(t('filters.who'), [kidsChip()]),
    group(t('filters.language'), EVENT_LANGS.map((l) => chip({ name: 'idioma', value: l, label: t(`idioma.${l}`) }))),
    districtList.length ? group(t('filters.district'), districtList.map((d) => chip({ name: 'distrito', value: d, label: d, lang: 'es' }))) : null,
  ]);
}

// Fila de filtros rápidos.
// El chip «Cerca de mí» es un botón (puede pedir permiso), no una casilla.
export function renderQuickFilters(container, { geo = false } = {}) {
  clear(container);
  append(container, [
    geo ? h('button', { class: 'chip chip--near', type: 'button', 'data-action': 'near-toggle', 'aria-pressed': 'false' },
      icon('i-locate', 'icon icon--sm'), h('span', { class: 'chip__label' }, t('near.chip'))) : null,
    chip({ name: 'gratis', value: '1', label: t('filters.free') }),
    kidsChip(),
    ...QUICK_ORDER.map(categoryChip),
  ]);
}

// Sincroniza todos los controles de filtro con el estado sin repintarlos.
// `near` = { radius, busy }: radio elegido (0 = apagado) y si se está buscando la posición.
export function syncFilterControls(root, state, counts, near = { radius: 0, busy: false }) {
  for (const input of root.querySelectorAll('input[data-near]')) input.checked = Number(input.value) === near.radius;
  for (const button of root.querySelectorAll('[data-action="near-toggle"]')) {
    button.setAttribute('aria-pressed', String(near.radius > 0));
    if (near.busy) button.setAttribute('aria-busy', 'true');
    else button.removeAttribute('aria-busy');
    button.querySelector('.chip__label').textContent = near.radius ? t('near.chipRadius', { d: formatDistance(near.radius) }) : t('near.chip');
  }
  const selected = { cat: state.cats, idioma: state.idiomas, distrito: state.distritos, gratis: state.gratis ? ['1'] : [], ninos: state.ninos ? ['ninos'] : [], tipo: state.tipos, pcat: state.pcats || [] };
  for (const input of root.querySelectorAll('input[data-filter]')) {
    // Un filtro que no está aquí se salta: no debe cortar el repintado (ni dejar el mapa anterior).
    const values = selected[input.dataset.filter];
    if (values) input.checked = values.includes(input.value);
  }
  for (const span of root.querySelectorAll('[data-count]')) {
    const n = counts[span.dataset.count] ?? 0;
    span.textContent = n;
    const label = span.closest('.chip');
    const checked = label.querySelector('input').checked;
    // Las categorías vacías se ocultan de la fila rápida, salvo si están seleccionadas.
    label.classList.toggle('chip--empty', n === 0 && !checked);
    // «Con niños» se oculta entera (también en el panel) si no hay ninguno, salvo si está marcado.
    if (label.hasAttribute('data-hide-empty')) label.hidden = n === 0 && !checked;
  }
}
