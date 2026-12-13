// Generación de .ics en el cliente (SPECS §5.5, RFC 5545).
// - Un día con hora_inicio → evento con hora en Europe/Madrid (fin: hora_fin o +2 h).
// - Si no → evento de día completo o rango de días (DTEND exclusivo).

const TZID = 'Europe/Madrid';
const DEFAULT_DURATION_MIN = 120;

const VTIMEZONE = [
  'BEGIN:VTIMEZONE',
  `TZID:${TZID}`,
  'BEGIN:DAYLIGHT',
  'TZOFFSETFROM:+0100',
  'TZOFFSETTO:+0200',
  'TZNAME:CEST',
  'DTSTART:19700329T020000',
  'RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU',
  'END:DAYLIGHT',
  'BEGIN:STANDARD',
  'TZOFFSETFROM:+0200',
  'TZOFFSETTO:+0100',
  'TZNAME:CET',
  'DTSTART:19701025T030000',
  'RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU',
  'END:STANDARD',
  'END:VTIMEZONE',
];

export function escapeText(text) {
  return String(text)
    .replace(/\\/g, '\\\\')
    .replace(/;/g, '\\;')
    .replace(/,/g, '\\,')
    .replace(/\r?\n/g, '\\n');
}

// Pliega las líneas a 75 octetos (UTF-8) sin partir caracteres.
export function foldLine(line) {
  const encoder = new TextEncoder();
  const parts = [];
  let current = '';
  let bytes = 0;
  for (const char of line) {
    const size = encoder.encode(char).length;
    const limit = parts.length ? 74 : 75; // las continuaciones empiezan con un espacio
    if (bytes + size > limit) {
      parts.push(current);
      current = '';
      bytes = 0;
    }
    current += char;
    bytes += size;
  }
  parts.push(current);
  return parts.join('\r\n ');
}

const compactDate = (iso) => iso.replaceAll('-', '');

function addDays(iso, n) {
  const [y, m, d] = iso.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1, d + n));
  return date.toISOString().slice(0, 10);
}

function toMinutes(time) {
  const [h, m] = time.split(':').map(Number);
  return h * 60 + m;
}

// Fecha y hora local «AAAAMMDDTHHMMSS» a partir de un día y unos minutos (pueden pasar de 24 h).
function localDateTime(iso, minutes) {
  const day = addDays(iso, Math.floor(minutes / 1440));
  const rest = minutes % 1440;
  const hh = String(Math.floor(rest / 60)).padStart(2, '0');
  const mm = String(rest % 60).padStart(2, '0');
  return `${compactDate(day)}T${hh}${mm}00`;
}

function utcStamp(now) {
  return now.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');
}

/**
 * @param {object} event   evento de agenda.json
 * @param {object} texts   { title, location, description, url } ya en el idioma activo
 * @param {Date}   now     para DTSTAMP
 */
export function buildIcs(event, texts, now = new Date()) {
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Agenda Botxera//ES',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
  ];
  const timed = event.inicio === event.fin && /^\d{1,2}:\d{2}$/.test(event.hora_inicio || '');
  if (timed) lines.push(...VTIMEZONE);

  // El dominio del UID se queda con el nombre antiguo a propósito: si cambia, los calendarios
  // duplican los eventos que ya tenían (SPECS §12).
  lines.push('BEGIN:VEVENT', `UID:${event.id}@agenda-bilbao`, `DTSTAMP:${utcStamp(now)}`);
  if (timed) {
    const start = toMinutes(event.hora_inicio);
    let end = event.hora_fin ? toMinutes(event.hora_fin) : start + DEFAULT_DURATION_MIN;
    if (end <= start) end += 1440; // termina después de medianoche
    lines.push(`DTSTART;TZID=${TZID}:${localDateTime(event.inicio, start)}`);
    lines.push(`DTEND;TZID=${TZID}:${localDateTime(event.inicio, end)}`);
  } else {
    lines.push(`DTSTART;VALUE=DATE:${compactDate(event.inicio)}`);
    lines.push(`DTEND;VALUE=DATE:${compactDate(addDays(event.fin, 1))}`);
  }
  lines.push(`SUMMARY:${escapeText(texts.title)}`);
  if (texts.location) lines.push(`LOCATION:${escapeText(texts.location)}`);
  if (event.coords) lines.push(`GEO:${event.coords[0]};${event.coords[1]}`);
  if (texts.description) lines.push(`DESCRIPTION:${escapeText(texts.description)}`);
  if (texts.url) lines.push(`URL:${texts.url}`);
  lines.push('END:VEVENT', 'END:VCALENDAR');
  return `${lines.map(foldLine).join('\r\n')}\r\n`;
}

export function icsFilename(title) {
  const slug = (title || 'evento')
    .normalize('NFD').replace(/[̀-ͯ]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
    .slice(0, 40).replace(/-$/, '');
  return `${slug || 'evento'}.ics`;
}

export function downloadIcs(content, filename) {
  const blob = new Blob([content], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
