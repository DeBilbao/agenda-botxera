// Selección de eventos por vista, filtros, búsqueda y agrupación (SPECS §5.2–5.3).

import { addDays, weekendDays } from './dates.js';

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

function sortKey(event, day, lang) {
  const { times } = dayTimes(event, day);
  return [times[0] || '99:99', fold(event.titulo?.[lang] || event.titulo?.es)];
}

function sortByTime(events, day, lang) {
  return events
    .map((e) => [sortKey(e, day, lang), e])
    .sort(([a], [b]) => (a[0] === b[0] ? a[1].localeCompare(b[1]) : a[0] < b[0] ? -1 : 1))
    .map(([, e]) => e);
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

export function matches(event, state, { ignoreCats = false } = {}) {
  if (!ignoreCats && state.cats.length && !state.cats.includes(event.categoria)) return false;
  if (state.gratis && event.gratuito !== true) return false;
  if (state.idiomas.length && !state.idiomas.includes(event.idioma)) return false;
  if (state.distritos.length && !state.distritos.includes(event.distrito)) return false;
  const words = fold(state.q).split(/\s+/).filter(Boolean);
  return words.every((w) => event._search.includes(w));
}

// Cuántos eventos de cada categoría quedan con el resto de filtros aplicados.
export function categoryCounts(candidates, state) {
  const counts = Object.fromEntries(CATEGORIES.map((c) => [c, 0]));
  for (const e of candidates) {
    if (matches(e, state, { ignoreCats: true })) counts[e.categoria] = (counts[e.categoria] || 0) + 1;
  }
  return counts;
}

export function districts(events) {
  return [...new Set(events.map((e) => e.distrito).filter(Boolean))].sort((a, b) => a.localeCompare(b));
}

const SLOT_ORDER = ['morning', 'afternoon', 'night', 'variable'];

function groupBySlot(events, day, lang) {
  const sections = SLOT_ORDER.map((slot) => ({ key: slot, titleKey: `slot.${slot}`, day, items: [] }));
  for (const e of sortByTime(events, day, lang)) {
    sections[SLOT_ORDER.indexOf(slotOf(dayTimes(e, day).times))].items.push(e);
  }
  return sections.filter((s) => s.items.length);
}

/**
 * Secciones de la lista para la vista activa.
 * Devuelve { sections: [{ key, titleKey?, day?, items, collapsed? }], total }.
 */
export function buildView(events, state, today, now, lang) {
  const candidates = viewCandidates(events, state.vista, today);
  const filtered = candidates.filter((e) => matches(e, state));
  let sections;

  if (state.vista === 'hoy') {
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
    sections = groupBySlot(filtered, day, lang);
  } else if (state.vista === 'finde') {
    sections = viewDays('finde', today)
      .map((day) => ({ key: day, dayTitle: day, day, items: sortByTime(filtered.filter((e) => isActiveOn(e, day)), day, lang) }))
      .filter((s) => s.items.length);
  } else {
    sections = CATEGORIES.map((cat) => ({
      key: cat,
      titleKey: `cat.${cat}`,
      day: today,
      items: filtered
        .filter((e) => e.categoria === cat)
        .sort((a, b) => fold(a.titulo?.[lang]).localeCompare(fold(b.titulo?.[lang]))),
    })).filter((s) => s.items.length);
  }

  return { sections, total: filtered.length, candidates };
}
