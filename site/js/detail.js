// Ficha de detalle de un evento (SPECS §5.5).
// Se pinta en dos tiempos: al abrirla, con lo que trae el índice (título, fechas,
// lugar, mapa); cuando llega la ficha (data/eventos/<id>.json), se rellena la zona
// .detail__more con las acciones, la descripción y los enlaces.

import { h, icon, clear } from './dom.js?v=51';
import { t, pick, pickLang, getLang, langIfOther, contentLangs, hourText } from './i18n.js?v=51';
import { formatLong, formatShort, formatShortYear, isLongRunning, capitalize } from './dates.js?v=51';
import { badges, distanceTag } from './render.js?v=51';

// El minimapa se carga aparte para no traer Leaflet si no hace falta.
async function miniMap(container, event) {
  try {
    const { renderMiniMap } = await import('./map.js?v=51');
    await renderMiniMap(container, event);
  } catch (error) {
    console.warn(error);
    container.remove();
  }
}

export function externalLink(href, label, iconName, className = 'button button--ghost', lang = null) {
  return h('a', { class: className, href, target: '_blank', rel: 'noopener noreferrer' },
    icon(iconName, 'icon icon--sm'), h('span', { lang: langIfOther(lang) }, label), h('span', { class: 'sr-only' }, ` ${t('detail.opensNew')}`));
}

function formatPhone(tel) {
  return tel.length === 9 ? tel.replace(/(\d{3})(\d{2})(\d{2})(\d{2})/, '$1 $2 $3 $4') : tel;
}

function dates(event) {
  if (isLongRunning(event)) {
    return t(event.categoria === 'exposiciones' ? 'detail.permanentExhibition' : 'detail.permanent');
  }
  if (event.inicio === event.fin) return capitalize(formatLong(event.inicio));
  if (event.inicio.slice(0, 4) !== event.fin.slice(0, 4)) {
    return t('detail.range', { desde: formatShortYear(event.inicio), hasta: formatShortYear(event.fin) });
  }
  return t('detail.range', { desde: formatShort(event.inicio), hasta: formatShort(event.fin) });
}

function row(label, ...content) {
  return [h('dt', {}, label), h('dd', {}, content)];
}

function place(event, distance) {
  const lugar = pickLang(event.lugar);
  const direccion = pickLang(event.direccion);
  const distrito = event.distrito ? { text: event.distrito, lang: 'es' } : null;
  if (event.varios_lugares && !lugar && !direccion) return h('span', {}, t('place.various'));
  if (!lugar && !direccion && !distrito) return h('span', { class: 'muted' }, t('detail.noPlace'));
  return [
    lugar ? h('span', { class: 'detail__strong', lang: langIfOther(lugar.lang) }, lugar.text) : null,
    direccion && direccion.text !== lugar?.text ? h('span', { lang: langIfOther(direccion.lang) }, direccion.text) : null,
    distrito ? h('span', { class: 'muted', lang: langIfOther(distrito.lang) }, distrito.text) : null,
    distance != null ? h('span', {}, distanceTag(distance)) : null,
  ];
}

// Cómo llegar: con coordenadas o, si no, con la dirección postal. En Android, geo: abre la app de mapas.
export function directionsUrl(event, userAgent = navigator.userAgent) {
  if (event.coords) {
    const [lat, lon] = event.coords;
    if (/Android/i.test(userAgent)) {
      return `geo:${lat},${lon}?q=${lat},${lon}(${encodeURIComponent(pick(event.lugar) || '')})`;
    }
    return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`;
  }
  const address = pick(event.direccion);
  return address ? `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(address)}` : null;
}

// Primero el enlace de la lengua de la interfaz; si no, el de la otra.
function localized(value) {
  return value?.[getLang()] || pick(value);
}

// Misma página aunque cambien el esquema, la barra final o las mayúsculas del dominio.
function sameUrl(a, b) {
  const norm = (url) => url.trim().replace(/^https?:\/\//i, '').replace(/^([^/]+)/, (host) => host.toLowerCase()).replace(/\/+$/, '');
  return norm(a) === norm(b);
}

function actions(event) {
  const lang = getLang();
  const tickets = event.estado === 'cancelado' ? null : localized(event.entradas_url);
  const soldOut = event.estado === 'agotado';
  // Página del evento en la web de origen, tras las entradas; si es la misma URL que la compra, sobra.
  const web = localized(event.web_url);
  const items = [
    tickets && soldOut ? externalLink(tickets, t('detail.soldOut'), 'i-ticket') : null,
    tickets && !soldOut ? externalLink(tickets, t('detail.tickets'), 'i-ticket', 'button') : null,
    web && !(tickets && sameUrl(web, tickets)) ? externalLink(web, t('detail.web'), 'i-external') : null,
    isLongRunning(event) ? null : h('button', { class: tickets && !soldOut ? 'button button--ghost' : 'button', type: 'button', 'data-action': 'calendar' }, icon('i-calendar-plus', 'icon icon--sm'), h('span', {}, t('detail.calendar'))),
    h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'share' }, icon('i-share', 'icon icon--sm'), h('span', {}, t('detail.share'))),
  ];
  const directions = directionsUrl(event);
  if (directions?.startsWith('geo:')) {
    items.push(h('a', { class: 'button button--ghost', href: directions }, icon('i-route', 'icon icon--sm'), h('span', {}, t('detail.directions'))));
  } else if (directions) {
    items.push(externalLink(directions, t('detail.directions'), 'i-route'));
  }
  const ficha = event.ficha_url?.[lang] || pick(event.ficha_url);
  if (ficha) items.push(externalLink(ficha, t('detail.official'), 'i-external'));
  if (event.programa_url) items.push(externalLink(event.programa_url, t('detail.program'), 'i-file'));
  for (const tel of event.telefonos || []) {
    items.push(h('a', { class: 'button button--ghost', href: `tel:${tel}` },
      icon('i-phone', 'icon icon--sm'), h('span', {}, t('detail.call', { tel: formatPhone(tel) }))));
  }
  return h('div', { class: 'detail__actions' }, items.filter(Boolean));
}

function links(event) {
  const entry = contentLangs()
    .map((lang) => ({ lang, list: event.enlaces?.[lang] || [] }))
    .find((item) => item.list.length);
  if (!entry) return null;
  return h('section', { class: 'detail__section' },
    h('h3', { class: 'detail__heading' }, t('detail.links')),
    h('ul', { class: 'detail__links', role: 'list' }, entry.list.map((l) =>
      h('li', {}, externalLink(l.url, l.texto || l.url, 'i-external', 'detail__link', entry.lang)))));
}

// Aviso de traducir: solo en la ficha, en inglés o francés y si el texto principal está en otro
// idioma. Una línea corta, sin icono ni recuadro, debajo del título.
export function translateHintTextForLang(lang) {
  const ui = getLang();
  if (ui === 'es' || ui === 'eu' || !lang || lang === ui) return null;
  return t('content.translateHint');
}

export function translateHintText(field) {
  return translateHintTextForLang(pickLang(field)?.lang);
}

export function translateHint(field) {
  const text = translateHintText(field);
  return text ? h('p', { class: 'detail__source detail__translate-hint' }, text) : null;
}

// Título de la ficha con el aviso debajo, si lo hay. Así el aviso sale al abrir la ficha, sin
// esperar a que llegue la descripción o la ficha ampliada.
export function hintElement(text) {
  return h('p', { class: 'detail__source detail__translate-hint' }, text);
}

export function titleBlock(title, hint = null) {
  return h('div', { class: 'detail__title-block' },
    h('h2', { class: 'detail__title', id: 'detail-title', tabindex: '-1', lang: langIfOther(title?.lang) }, title?.text ?? ''),
    hint);
}

// Imagen de KulturKlik (SPECS §5.5): solo de opendata.euskadi.eus, con carga diferida.
// Si no carga, se quita la figura entera para no dejar un hueco roto.
const IMAGE_ORIGIN = 'https://opendata.euskadi.eus/';
function image(event) {
  const src = (event.imagenes || []).find((url) => url.startsWith(IMAGE_ORIGIN));
  if (!src) return null;
  const figure = h('figure', { class: 'detail__image' });
  // Decorativa (alt vacío): KulturKlik no describe la imagen y el título ya está en la ficha.
  const img = h('img', { src, alt: '', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
  img.addEventListener('error', () => figure.remove(), { once: true });
  img.addEventListener('load', () => figure.classList.add('is-loaded'), { once: true });
  figure.append(img);
  return figure;
}

function statusNotice(event) {
  // Agotadas no lleva aviso: ya lo dicen la etiqueta y el botón de entradas.
  if (!event.estado || event.estado === 'agotado') return null;
  return h('p', { class: `detail__notice detail__notice--${event.estado}`, role: 'note' },
    icon('i-alert', 'icon icon--sm'), h('span', {}, t(`estado.${event.estado}.notice`)));
}

// Zona que depende de la ficha. `details`: undefined = cargando, null = no se ha podido cargar.
export function fillDetail(container, event, details) {
  const more = container.querySelector('.detail__more');
  if (!more) return;
  // Si el foco está dentro, se devuelve al mismo botón después de repintar.
  const focused = more.contains(document.activeElement) ? document.activeElement.dataset.action : null;
  clear(more);
  more.removeAttribute('aria-busy');
  const organiza = pickLang(event.organiza);
  const organizer = organiza
    ? h('section', { class: 'detail__section' }, h('h3', { class: 'detail__heading' }, t('detail.organizer')), h('p', { lang: langIfOther(organiza.lang) }, organiza.text))
    : null;

  if (details === undefined) {
    more.setAttribute('aria-busy', 'true');
    more.append(...[actions(event), h('p', { class: 'muted detail__status', role: 'status' }, t('detail.loading')), organizer].filter(Boolean));
  } else if (details === null) {
    more.append(...[actions(event),
      h('div', { class: 'detail__status detail__status--error', role: 'status' },
        h('p', {}, t('detail.loadError')),
        h('button', { class: 'button button--ghost', type: 'button', 'data-action': 'retry-detail' }, t('error.retry'))),
      organizer].filter(Boolean));
  } else {
    const full = { ...event, ...details };
    const description = pickLang(full.descripcion_html);
    const descriptionEl = description?.text ? h('div', { class: 'detail__description prose', lang: langIfOther(description.lang) }) : null;
    // Única inserción de HTML: descripcion_html llega saneado del pipeline (SPECS §6).
    if (descriptionEl) descriptionEl.innerHTML = description.text;
    // append() escribiría «null» como texto: se quitan las partes que no hay.
    more.append(...[
      actions(full),
      image(full),
      descriptionEl ? h('section', { class: 'detail__section' }, h('h3', { class: 'detail__heading' }, t('detail.description')), descriptionEl) : null,
      organizer,
      links(full),
    ].filter(Boolean));
  }
  if (focused) more.querySelector(`[data-action="${focused}"]`)?.focus();
}

// `distance`: metros hasta la persona (con «Dónde estoy» o «Cerca de mí»), o null.
export function renderDetail(container, event, details, distance = null) {
  clear(container);
  const close = h('button', { class: 'icon-button detail__close', type: 'button', 'data-action': 'close-detail', 'aria-label': t('detail.close') }, icon('i-close'));

  if (!event) {
    container.removeAttribute('data-cat');
    container.append(h('header', { class: 'detail__header' }, close),
      h('div', { class: 'detail__content' }, h('h2', { class: 'detail__title', id: 'detail-title', tabindex: '-1' }, t('detail.notFound'))));
    return;
  }

  container.dataset.cat = event.categoria;
  const mapBox = event.coords ? h('div', { class: 'detail__map', 'aria-hidden': 'true' }) : null;
  const title = pickLang(event.titulo);
  const price = pickLang(event.precio);
  const hour = hourText(event);

  container.append(
    h('header', { class: 'detail__header' },
      h('p', { class: 'detail__cat' }, icon(`cat-${event.categoria}`, 'icon icon--sm'), t(`cat.${event.categoria}`)),
      close),
    h('div', { class: 'detail__content' },
      titleBlock(title, translateHint(event.titulo)),
      statusNotice(event),
      badges(event, null, { withPrice: false }),
      h('dl', { class: 'detail__facts' },
        row(t('detail.when'), dates(event)),
        row(t('detail.schedule'), hour
          ? h('span', { lang: langIfOther(hour.lang) }, hour.text)
          : h('span', { class: 'muted' }, t('time.variable'))),
        price ? row(t('detail.price'), h('span', { lang: langIfOther(price.lang) }, price.text)) : null,
        row(t('detail.where'), place(event, distance))),
      mapBox,
      h('div', { class: 'detail__more' }),
    ),
  );
  fillDetail(container, event, details);
  if (mapBox) miniMap(mapBox, event);
}
