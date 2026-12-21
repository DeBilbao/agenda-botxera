// El tiempo en Bilbao (SPECS §5.2): indicador de la cabecera y página «?vista=tiempo».
// Los datos (data/tiempo.json) los genera «Publicar» con Euskalmet cada hora (SPECS §2.5).
// Caducidad, aquí en el cliente: se enseña si hay una hora que cubra la hora actual o el día de
// hoy, y «generado» no tiene más de 24 h (tope de cordura); «ahora» medido vale 2 horas y, si no,
// manda la previsión de la hora en curso; ni horas ni días pasados.

import { t, list, getLang } from './i18n.js?v=54';
import { madridParts, formatShort, weekday, addDays, capitalize } from './dates.js?v=54';
import { h, icon } from './dom.js?v=54';
import { enableDragScroll } from './dragscroll.js?v=54';

export const EUSKALMET_URL = 'https://www.euskalmet.euskadi.eus/';
const LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/deed.es';
// Tope de cordura: si «Publicar» lleva un día fallando, el tiempo.json ya no sirve.
const MAX_AGE_HOURS = 24;
const MAX_AGE_MIN = MAX_AGE_HOURS * 60;
const NOW_MAX_AGE_MIN = 2 * 60;
const HOURS_SHOWN = 24;
const SKIES = new Set(['despejado', 'poco_nuboso', 'nuboso', 'cubierto', 'llovizna', 'lluvia', 'chubascos',
  'tormenta', 'nieve', 'granizo', 'niebla']);
const NIGHT_SKIES = new Set(['despejado', 'poco_nuboso', 'nuboso', 'chubascos']);

export async function loadWeather() {
  try {
    const res = await fetch('data/tiempo.json');
    if (!res.ok) return null;
    const data = await res.json();
    return data && typeof data.generado === 'string' ? data : null;
  } catch {
    return null; // sin tiempo, la web sigue igual
  }
}

// Minutos desde 1970 de una hora de Bilbao ({ date, time }), para restar.
function minutes({ date, time }) {
  const [y, m, d] = date.split('-').map(Number);
  const [hh, mm] = time.split(':').map(Number);
  return Date.UTC(y, m - 1, d, hh, mm) / 60000;
}

function local(iso) {
  return madridParts(new Date(iso));
}

// Lo que se puede enseñar a esta hora (now: { date, time } de Bilbao), o null.
export function usableWeather(data, now) {
  if (!data || typeof data.generado !== 'string') return null;
  const nowMin = minutes(now);
  const age = nowMin - minutes(local(data.generado));
  if (Number.isNaN(age) || age > MAX_AGE_MIN || age < -60) return null;
  const horas = (data.horas || []).filter((hour) => minutes(local(hour.hora)) + 60 > nowMin);
  const dias = (data.dias || []).filter((day) => day.fecha >= now.date);
  const current = horas.find((hour) => minutes(local(hour.hora)) <= nowMin) || null;
  const hoy = dias.find((day) => day.fecha === now.date) || null;
  // Algo vigente: una hora que cubra la hora actual o el día de hoy.
  if (!current && !hoy) return null;
  let ahora = null;
  const measured = data.ahora?.origen === 'medida' ? data.ahora : null;
  if (measured && nowMin - minutes(local(measured.hora)) <= NOW_MAX_AGE_MIN) {
    ahora = { ...measured, cielo: measured.cielo || current?.cielo, noche: measured.noche ?? current?.noche };
  } else if (current) {
    ahora = { ...current, origen: 'prevision' };
  }
  return { ...data, ahora, horas, dias, hoy };
}

function skyOf(value) {
  return SKIES.has(value) ? value : 'desconocido';
}

function skyIcon(value, night) {
  const sky = skyOf(value);
  return `sky-${sky}${night && NIGHT_SKIES.has(sky) ? '-noche' : ''}`;
}

function skyName(value) {
  return t(`weather.sky.${skyOf(value)}`);
}

function degrees(value) {
  const n = Math.round(value);
  return Object.is(n, -0) ? 0 : n;
}

function decimal(value) {
  return new Intl.NumberFormat(getLang(), { maximumFractionDigits: 1 }).format(value);
}

// Temperatura con el «°» visible y «N grados» para los lectores de pantalla.
function temperature(value, className) {
  const n = degrees(value);
  return h('span', { class: className },
    h('span', { 'aria-hidden': 'true' }, `${n}°`),
    h('span', { class: 'sr-only' }, t('weather.degrees', { n })));
}

// ---------- Indicador de la cabecera ----------

export function renderWeatherChip(el, usable) {
  if (!el) return;
  const now = usable?.ahora;
  const today = usable?.hoy;
  if ((!now || typeof now.temperatura !== 'number') && (!today || typeof today.max !== 'number')) {
    el.setAttribute('data-empty', '');
    el.removeAttribute('aria-label');
    return;
  }
  el.removeAttribute('data-empty');
  if (!now || typeof now.temperatura !== 'number') {
    el.querySelector('use').setAttribute('href', `icons/sprite.svg#${skyIcon(today.cielo, false)}`);
    el.querySelector('.weather-chip__temp').textContent = `${degrees(today.max)}°`;
    el.setAttribute('aria-label', t('weather.chipMax', {
      temp: degrees(today.max), cielo: skyName(today.cielo).toLocaleLowerCase(getLang()),
    }));
    return;
  }
  el.querySelector('use').setAttribute('href', `icons/sprite.svg#${skyIcon(now.cielo, now.noche)}`);
  el.querySelector('.weather-chip__temp').textContent = `${degrees(now.temperatura)}°`;
  el.setAttribute('aria-label', t('weather.chip', { temp: degrees(now.temperatura), cielo: skyName(now.cielo).toLocaleLowerCase(getLang()) }));
}

// ---------- Página ----------

// Texto de Euskalmet en el idioma de la interfaz o, si no lo hay, en castellano con lang="es".
// Nunca traducido a máquina.
function forecastText(texts, className) {
  if (!texts) return null;
  const lang = getLang();
  if (texts[lang]) return h('p', { class: className }, texts[lang]);
  if (texts.es) return h('p', { class: className, lang: 'es' }, texts.es);
  return null;
}

function nowSection(now) {
  if (!now) return null;
  const time = local(now.hora).time;
  const note = now.origen === 'medida'
    ? t('weather.measured', { estacion: now.estacion, hora: time })
    : t('weather.forecastAt', { hora: time });
  const wind = now.viento_kmh !== undefined && now.viento_dir
    ? h('p', { class: 'weather__note' }, t('weather.wind', { dir: t(`weather.wind.${now.viento_dir}`), kmh: now.viento_kmh }))
    : null;
  return h('section', { class: 'weather__now', 'aria-labelledby': 'weather-now' },
    h('h2', { id: 'weather-now', class: 'weather__label' }, t('weather.now')),
    h('div', { class: 'weather__now-main' },
      icon(skyIcon(now.cielo, now.noche), 'icon weather__now-icon'),
      temperature(now.temperatura, 'weather__now-temp'),
      h('p', { class: 'weather__now-sky' }, skyName(now.cielo))),
    h('p', { class: 'weather__note' }, note),
    wind);
}

function minMax(day) {
  return h('p', { class: 'weather__range' },
    h('span', {}, `${t('weather.min')} `, temperature(day.min, 'weather__min')),
    h('span', { 'aria-hidden': 'true' }, ' · '),
    h('span', {}, `${t('weather.max')} `, temperature(day.max, 'weather__max')));
}

function hourItem(hour) {
  const rain = hour.lluvia_mm > 0 ? decimal(hour.lluvia_mm) : null;
  return h('li', { class: 'weather__hour' },
    h('span', { class: 'weather__hour-time' }, local(hour.hora).time),
    icon(skyIcon(hour.cielo, hour.noche), 'icon weather__hour-icon'),
    h('span', { class: 'sr-only' }, skyName(hour.cielo)),
    temperature(hour.temperatura, 'weather__hour-temp'),
    rain ? h('span', { class: 'weather__hour-rain' },
      h('span', { 'aria-hidden': 'true' }, t('weather.rain', { mm: rain })),
      h('span', { class: 'sr-only' }, t('weather.rainSr', { mm: rain }))) : null);
}

function todaySection(today, hours) {
  if (!today && !hours.length) return null;
  let strip = null;
  if (hours.length) {
    strip = h('ol', { class: 'weather__hours', tabindex: '0', 'aria-label': t('weather.hours') },
      hours.slice(0, HOURS_SHOWN).map(hourItem));
    enableDragScroll(strip);
  }
  return h('section', { class: 'weather__today', 'aria-labelledby': 'weather-today' },
    h('h2', { id: 'weather-today', class: 'weather__label' }, t('weather.today')),
    today ? minMax(today) : null,
    today ? forecastText(today.texto, 'weather__text') : null,
    strip);
}

function dayName(fecha, todayIso) {
  if (fecha === addDays(todayIso, 1)) return t('weather.tomorrow');
  return capitalize(list('date.days')[weekday(fecha)] || fecha);
}

function dayRow(day, todayIso, lo, hi) {
  const span = hi - lo || 1;
  const bar = h('span', { class: 'weather__bar', 'aria-hidden': 'true' }, h('span', { class: 'weather__bar-fill' }));
  bar.style.setProperty('--from', `${((day.min - lo) / span) * 100}%`);
  bar.style.setProperty('--to', `${((day.max - lo) / span) * 100}%`);
  return [
    h('span', { class: 'weather__day-name' },
      dayName(day.fecha, todayIso), ' ',
      h('span', { class: 'weather__day-date' }, formatShort(day.fecha))),
    icon(skyIcon(day.cielo, false), 'icon weather__day-icon'),
    h('span', { class: 'sr-only' }, `${skyName(day.cielo)}.`),
    h('span', { class: 'sr-only' }, `${t('weather.minSr')}:`),
    temperature(day.min, 'weather__day-min'),
    bar,
    h('span', { class: 'sr-only' }, `${t('weather.maxSr')}:`),
    temperature(day.max, 'weather__day-max'),
  ];
}

function daysSection(days, todayIso) {
  const next = days.filter((day) => day.fecha > todayIso);
  if (!next.length) return null;
  const lo = Math.min(...next.map((day) => day.min));
  const hi = Math.max(...next.map((day) => day.max));
  const items = next.map((day) => {
    const text = forecastText(day.texto, 'weather__text');
    if (!text) return h('li', { class: 'weather__day' }, h('div', { class: 'weather__day-row' }, dayRow(day, todayIso, lo, hi)));
    return h('li', { class: 'weather__day' },
      h('details', {},
        h('summary', { class: 'weather__day-row' }, dayRow(day, todayIso, lo, hi),
          icon('i-chevron', 'icon icon--sm weather__day-chevron')),
        text));
  });
  return h('section', { class: 'weather__days', 'aria-labelledby': 'weather-days' },
    h('h2', { id: 'weather-days', class: 'weather__label' }, t('weather.next')),
    h('ul', { class: 'weather__day-list' }, items));
}

function updatedText(generated, todayIso) {
  if (generated.date === todayIso) return t('weather.updated', { hora: generated.time });
  if (generated.date === addDays(todayIso, -1)) return t('weather.updatedYesterday', { hora: generated.time });
  return t('weather.updatedOn', { fecha: formatShort(generated.date), hora: generated.time });
}

function credits(usable, todayIso) {
  const issued = usable.emitido ? local(usable.emitido) : null;
  const generated = local(usable.generado);
  return h('footer', { class: 'weather__credits' },
    h('p', {},
      h('a', { href: EUSKALMET_URL, rel: 'noopener' }, t('weather.source')),
      ' (', h('a', { href: LICENSE_URL, rel: 'license noopener' }, t('weather.license')), ')'),
    h('p', {},
      issued ? t('weather.issued', { fecha: formatShort(issued.date), hora: issued.time }) : null,
      issued ? ' ' : null,
      updatedText(generated, todayIso)));
}

function unavailable() {
  return [
    h('p', { class: 'weather__empty' }, t('weather.unavailable')),
    h('p', {}, h('a', { class: 'button button--ghost', href: EUSKALMET_URL, rel: 'noopener' }, t('weather.toEuskalmet'))),
  ];
}

// data: el tiempo.json tal cual (o null); loading: aún no ha llegado.
export function renderWeatherPage(container, data, now, { loading = false } = {}) {
  const title = h('h1', { id: 'weather-title', class: 'weather__title', tabindex: '-1' }, t('weather.title'));
  const page = h('article', { class: 'weather', 'aria-labelledby': 'weather-title' }, title);
  if (loading) {
    page.append(h('p', { class: 'weather__note', role: 'status' }, t('weather.loading')));
  } else {
    const usable = usableWeather(data, now);
    if (!usable) {
      page.append(...unavailable());
    } else {
      const today = usable.dias.find((day) => day.fecha === now.date) || null;
      page.append(...[
        nowSection(usable.ahora),
        todaySection(today, usable.horas),
        daysSection(usable.dias, now.date),
        credits(usable, now.date),
      ].filter(Boolean));
    }
  }
  container.replaceChildren(page);
  return title;
}
