// Selección de eventos por vista, filtros, búsqueda y agrupación (SPECS §5.2–5.3).

import { addDays, weekendDays } from './dates.js?v=53';
import { distanceMeters } from './geo.js?v=53';

export const CATEGORIES = [
  'musica', 'teatro-danza', 'cine', 'exposiciones', 'festival', 'fiestas', 'bertsolarismo',
  'infantiles', 'cursos-talleres', 'conferencias', 'programas', 'otros',
];
// Orden de la fila de chips, por utilidad («Gratis» va siempre delante).
// El panel completo sigue el orden de CATEGORIES.
export const QUICK_ORDER = [
  'musica', 'teatro-danza', 'cine', 'exposiciones', 'infantiles', 'festival', 'fiestas',
  'cursos-talleres', 'conferencias', 'bertsolarismo', 'programas', 'otros',
];
export const EVENT_LANGS = ['es', 'eu', 'bilingue'];

const TIME_RE = /(\d{1,2}):(\d{2})/g;
// «21:00», «20:00/19:00», «19:30 / 20:30»: solo horas, sin más texto.
const ONLY_TIMES_RE = /^\s*\d{1,2}:\d{2}(\s*[/,y]\s*\d{1,2}:\d{2})*\s*$/;

// Minúsculas y sin acentos, para buscar sin distinguir mayúsculas ni tildes.
export function fold(text) {
  return (text || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
}

function both(field) {
  return field ? `${field.es || ''} ${field.eu || ''}` : '';
}

// Añade a cada evento el texto de búsqueda en los dos idiomas. Solo campos del
// índice: las descripciones están en las fichas, que se cargan al abrir el detalle.
export function prepareEvents(events) {
  return events.map((e) => ({
    ...e,
    _search: fold([
      both(e.titulo), both(e.lugar), both(e.direccion), both(e.organiza), e.distrito || '',
    ].join(' ')),
  }));
}

function pad(time) {
  return time.length === 4 ? `0${time}` : time;
}

// Horas de inicio de un evento para un día concreto.
// `exact` indica que sabemos con certeza que son los pases de ese día.
export function dayTimes(event, day) {
  if (event.horas_dia) {
    const times = event.horas_dia[day];
    if (times?.length) return { times: times.map(pad), exact: true };
  }
  if (event.hora_fin && event.hora_inicio) return { times: [pad(event.hora_inicio)], exact: true };
  if (event.hora_texto && ONLY_TIMES_RE.test(event.hora_texto)) {
    const times = [...event.hora_texto.matchAll(TIME_RE)].map((m) => pad(`${m[1]}:${m[2]}`));
    return { times: [...new Set(times)].sort(), exact: true };
  }
  if (event.hora_inicio) return { times: [pad(event.hora_inicio)], exact: false };
  return { times: [], exact: false };
}

// Un evento «ya ha empezado» cuando han pasado todos sus pases (o su hora de fin).
export function hasStarted(event, day, now) {
  const { times, exact } = dayTimes(event, day);
  if (!exact || !times.length) return false;
  if (event.hora_fin && !event.horas_dia) return now >= pad(event.hora_fin);
  return now >= times[times.length - 1];
}

function slotOf(times) {
  if (!times.length) return 'variable';
  const first = times[0];
  if (first < '14:00') return 'morning';
  if (first < '20:00') return 'afternoon';
  return 'night';
}

const isActiveOn = (event, day) => event.inicio <= day && day <= event.fin;

const byTitle = (lang) => (a, b) => fold(a.titulo?.[lang] || a.titulo?.es).localeCompare(fold(b.titulo?.[lang] || b.titulo?.es));

// Por hora y, a igual hora, por título o, con «Cerca de mí» (`dist`), por distancia.
function sortByTime(events, day, lang, dist = null) {
  const tie = dist ? (a, b) => dist(a) - dist(b) : byTitle(lang);
  return events
    .map((e) => [dayTimes(e, day).times[0] || '99:99', e])
    .sort(([ta, a], [tb, b]) => (ta === tb ? tie(a, b) : ta < tb ? -1 : 1))
    .map(([, e]) => e);
}

// «Cerca de mí»: solo cuenta lo que tiene coordenadas propias (no «Varios lugares»).
const locatable = (event) => Boolean(event.coords) && !event.varios_lugares;

// Distancia de cada evento a `near.pos`, calculada una vez.
function distanceFn(near) {
  const cache = new Map();
  return (event) => {
    if (!cache.has(event)) cache.set(event, locatable(event) ? distanceMeters(near.pos, event.coords) : Infinity);
    return cache.get(event);
  };
}

function addMinutes(time, minutes) {
  const [h, m] = time.split(':').map(Number);
  const total = Math.min(h * 60 + m + minutes, 24 * 60 - 1);
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
}

// «Ahora o en la próxima hora»: un pase exacto entre ahora y dentro de 60 minutos, o en curso
// (con hora de fin y ya empezado).
function startsSoon(event, day, now) {
  const { times, exact } = dayTimes(event, day);
  if (!exact || !times.length) return false;
  const limit = addMinutes(now, 60);
  if (times.some((time) => time >= now && time <= limit)) return true;
  return Boolean(event.hora_fin && !event.horas_dia && times[0] <= now && now < pad(event.hora_fin));
}

// Fechas de referencia de cada vista.
export function viewDays(vista, today) {
  if (vista === 'hoy') return [today];
  if (vista === 'manana') return [addDays(today, 1)];
  if (vista === 'finde') return weekendDays(today);
  return [];
}

// Eventos candidatos de una vista, antes de aplicar filtros.
export function viewCandidates(events, vista, today) {
  const alive = events.filter((e) => e.fin >= today);
  if (vista === 'siempre') return alive.filter((e) => e.permanente);
  const days = viewDays(vista, today);
  return alive.filter((e) => !e.permanente && days.some((d) => isActiveOn(e, d)));
}

// `near` = { pos, radius, dist }: «Cerca de mí» (en memoria, no forma parte de `state`).
export function matches(event, state, { ignoreCats = false, ignoreNinos = false, near = null } = {}) {
  if (near && (!locatable(event) || near.dist(event) > near.radius)) return false;
  if (!ignoreCats && state.cats.length && !state.cats.includes(event.categoria)) return false;
  if (state.gratis && event.gratuito !== true) return false;
  if (!ignoreNinos && state.ninos && event.con_ninos !== true) return false;
  if (state.idiomas.length && !state.idiomas.includes(event.idioma)) return false;
  if (state.distritos.length && !state.distritos.includes(event.distrito)) return false;
  const words = fold(state.q).split(/\s+/).filter(Boolean);
  return words.every((w) => event._search.includes(w));
}

// Cuántos eventos de cada categoría y «Con niños» quedan con el resto de filtros aplicados.
export function categoryCounts(candidates, state, near = null) {
  const counts = Object.fromEntries(CATEGORIES.map((c) => [c, 0]));
  counts.ninos = 0;
  for (const e of candidates) {
    if (matches(e, state, { ignoreCats: true, near })) counts[e.categoria] = (counts[e.categoria] || 0) + 1;
    if (e.con_ninos === true && matches(e, state, { ignoreNinos: true, near })) counts.ninos += 1;
  }
  return counts;
}

export function districts(events) {
  return [...new Set(events.map((e) => e.distrito).filter(Boolean))].sort((a, b) => a.localeCompare(b));
}

const SLOT_ORDER = ['morning', 'afternoon', 'night', 'variable'];

function groupBySlot(events, day, lang, dist = null) {
  const sections = SLOT_ORDER.map((slot) => ({ key: slot, titleKey: `slot.${slot}`, day, items: [] }));
  for (const e of sortByTime(events, day, lang, dist)) {
    sections[SLOT_ORDER.indexOf(slotOf(dayTimes(e, day).times))].items.push(e);
  }
  return sections.filter((s) => s.items.length);
}

// «Destacado hoy» (SPECS §5.2): como mucho dos, por orden de `inicio`.
export const FEATURED_MAX = 2;

// Día de la vista en que se destaca el evento, o null.
function featuredDay(event, days) {
  return event.destacado?.dias?.find((d) => days.includes(d)) ?? null;
}

// Saca de las secciones los eventos destacados de la vista (no los ya empezados, que van
// plegados) y los devuelve aparte: [{ event, day }]. Las secciones que se quedan vacías se quitan.
function takeFeatured(sections, vista, today) {
  if (!['hoy', 'manana', 'finde'].includes(vista)) return { sections, featured: [] };
  const days = viewDays(vista, today);
  const found = new Map();
  for (const section of sections) {
    if (section.collapsed) continue;
    for (const e of section.items) {
      const day = featuredDay(e, days);
      if (day && !found.has(e.id)) found.set(e.id, { event: e, day });
    }
  }
  const featured = [...found.values()]
    .sort((a, b) => a.event.inicio.localeCompare(b.event.inicio))
    .slice(0, FEATURED_MAX);
  if (!featured.length) return { sections, featured };
  const ids = new Set(featured.map((f) => f.event.id));
  const rest = sections
    .map((s) => ({ ...s, items: s.items.filter((e) => !ids.has(e.id)) }))
    .filter((s) => s.items.length);
  return { sections: rest, featured };
}

/**
 * Secciones de la lista para la vista activa.
 * Devuelve { sections: [{ key, titleKey?, day?, items, collapsed? }], featured: [{ event, day }],
 * total, candidates, near, excluded }. Los destacados salen de las secciones, pero siguen en el total.
 *
 * `near` = { pos, radius } activa «Cerca de mí» (SPECS §5.2): solo lo que está a menos de
 * `radius` metros y, en «Hoy», sin lo ya pasado y con «Ahora o en la próxima hora» delante.
 * Primero lo que empieza antes; a igual hora, lo más cercano. Sin `near`, nada cambia.
 */
export function buildView(events, state, today, now, lang, near = null) {
  const candidates = viewCandidates(events, state.vista, today);
  if (near) near = { ...near, dist: distanceFn(near) };
  const filtered = candidates.filter((e) => matches(e, state, { near }));
  // Lo que «Cerca de mí» deja fuera por no tener ubicación (para la nota de la lista).
  const excluded = near ? candidates.filter((e) => !locatable(e) && matches(e, state)).length : 0;
  const dist = near?.dist ?? null;
  const byDistance = (a, b) => dist(a) - dist(b);
  let sections;

  if (state.vista === 'hoy' && near) {
    const exhibitions = filtered.filter((e) => e.categoria === 'exposiciones');
    const pending = filtered.filter((e) => e.categoria !== 'exposiciones' && !hasStarted(e, today, now));
    const soon = pending.filter((e) => startsSoon(e, today, now)).sort(byDistance);
    sections = groupBySlot(pending.filter((e) => !soon.includes(e)), today, lang, dist);
    if (soon.length) sections.unshift({ key: 'soon', titleKey: 'slot.soon', day: today, items: soon });
    if (exhibitions.length) {
      sections.push({ key: 'exhibitions', titleKey: 'slot.exhibitions', day: today, items: [...exhibitions].sort(byDistance) });
    }
  } else if (state.vista === 'hoy') {
    // Las exposiciones no tienen pase: van en su propia sección, tras las franjas (SPECS §5.2).
    const exhibitions = filtered.filter((e) => e.categoria === 'exposiciones');
    const rest = filtered.filter((e) => e.categoria !== 'exposiciones');
    const started = rest.filter((e) => hasStarted(e, today, now));
    const pending = rest.filter((e) => !started.includes(e));
    sections = groupBySlot(pending, today, lang);
    if (exhibitions.length) {
      const byEnd = (a, b) => a.fin.localeCompare(b.fin) || fold(a.titulo?.[lang]).localeCompare(fold(b.titulo?.[lang]));
      sections.push({ key: 'exhibitions', titleKey: 'slot.exhibitions', day: today, items: [...exhibitions].sort(byEnd) });
    }
    if (started.length) {
      sections.push({ key: 'started', titleKey: 'slot.started', day: today, items: sortByTime(started, today, lang), collapsed: true });
    }
  } else if (state.vista === 'manana') {
    const [day] = viewDays('manana', today);
    sections = groupBySlot(filtered, day, lang, dist);
  } else if (state.vista === 'finde') {
    sections = viewDays('finde', today)
      .map((day) => ({ key: day, dayTitle: day, day, items: sortByTime(filtered.filter((e) => isActiveOn(e, day)), day, lang, dist) }))
      .filter((s) => s.items.length);
  } else {
    sections = CATEGORIES.map((cat) => ({
      key: cat,
      titleKey: `cat.${cat}`,
      day: today,
      items: filtered
        .filter((e) => e.categoria === cat)
        .sort(dist ? byDistance : (a, b) => fold(a.titulo?.[lang]).localeCompare(fold(b.titulo?.[lang]))),
    })).filter((s) => s.items.length);
  }

  // En «Hoy» con «Cerca de mí», lo ya pasado no se pinta ni se cuenta.
  const total = near && state.vista === 'hoy' ? sections.reduce((n, s) => n + s.items.length, 0) : filtered.length;
  const { sections: rest, featured } = takeFeatured(sections, state.vista, today);
  return { sections: rest, featured, total, candidates, near, excluded };
}
