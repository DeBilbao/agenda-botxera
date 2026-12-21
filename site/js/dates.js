// Fechas en Europe/Madrid. Los nombres de días y meses salen de i18n/*.json
// (no se confía en Intl para el euskera, SPECS §5.6).

import { t, list, getLang } from './i18n.js?v=54';

const TZ = 'Europe/Madrid';

const partsFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

// Fecha y hora actuales en Bilbao: { date: 'AAAA-MM-DD', time: 'HH:MM' }.
export function madridParts(instant = new Date()) {
  const p = Object.fromEntries(partsFormatter.formatToParts(instant).map((x) => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
}

// `override` admite «AAAA-MM-DD» o «AAAA-MM-DDTHH:MM» (parámetro de depuración ?ahora=).
export function madridNow(override) {
  const m = /^(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2}))?$/.exec(override || '');
  if (m) return { date: m[1], time: m[2] || '12:00' };
  return madridParts();
}

function toUTC(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

export function addDays(iso, n) {
  const date = toUTC(iso);
  date.setUTCDate(date.getUTCDate() + n);
  return date.toISOString().slice(0, 10);
}

export function weekday(iso) {
  return toUTC(iso).getUTCDay();
}

// Próximo fin de semana; si hoy es sábado o domingo, el que está en curso (SPECS §5.2).
export function weekendDays(today) {
  const wd = weekday(today);
  if (wd === 6) return [today, addDays(today, 1)];
  if (wd === 0) return [today];
  const saturday = addDays(today, 6 - wd);
  return [saturday, addDays(saturday, 1)];
}

// Sufijo de destino en euskera («-ra» / «-era») según cómo se lee el número.
function basqueAllative(day) {
  const consonant = day === 1 || day === 5 || day === 10 || day === 15 || day === 21 || day === 25 || day === 30;
  return `${day}${consonant ? 'era' : 'ra'}`;
}

// Las plantillas de todos los idiomas usan las mismas variables por clave; el euskera cambia la
// forma de la fecha (mes genitivo, día con sufijo) en los campos que usan las plantillas.
function fields(iso) {
  const date = toUTC(iso);
  const day = date.getUTCDate();
  const month = date.getUTCMonth();
  const basque = getLang() === 'eu';
  return {
    dia: day,
    diaLong: basque ? `${day}a` : day,
    diaUntil: basque ? basqueAllative(day) : day,
    diaAlativo: basqueAllative(day),
    diaSemana: list('date.days')[date.getUTCDay()] ?? '',
    mes: list('date.months')[month] ?? '',
    mesGen: list('date.monthsGen')[month] ?? '',
    mesCorto: list('date.monthsShort')[month] ?? '',
    mesUntil: basque ? list('date.monthsGen')[month] ?? '' : list('date.monthsShort')[month] ?? '',
    anio: date.getUTCFullYear(),
  };
}

// «jueves, 10 de diciembre» / «abenduaren 10a, osteguna»
export function formatLong(iso) {
  return t('date.long', fields(iso));
}

// «10 dic» / «abe. 10»
export function formatShort(iso) {
  return t('date.short', fields(iso));
}

// «10 dic 2026» / «2026ko abe. 10»
export function formatShortYear(iso) {
  return t('date.shortYear', fields(iso));
}

// Texto para «Hasta el …» / «… arte»
export function formatUntil(iso) {
  return t('badge.until', { fecha: t('date.until', fields(iso)) });
}

export function capitalize(text) {
  return text ? text[0].toLocaleUpperCase(getLang()) + text.slice(1) : text;
}

export function daysBetween(fromIso, toIso) {
  return Math.round((toUTC(toIso) - toUTC(fromIso)) / 86400000);
}

// Más de un año (SPECS §8): la ficha no da fechas ni ofrece el calendario.
export function isLongRunning(event) {
  return daysBetween(event.inicio, event.fin) > 366;
}
