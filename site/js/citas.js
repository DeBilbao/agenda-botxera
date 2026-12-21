// Destacados de «Planes» (SPECS §5.2): cuándo vuelve cada gran cita y si hoy está en la agenda.
// Sin dependencias y sin DOM, para poder probarlo fuera del navegador (pipeline/tests/test_citas_js.py).

const DAY_MS = 86400000;

function utc(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

// Días que faltan para la próxima vez que llega la cita, contando desde `today` (AAAA-MM-DD):
// 0 si hoy cae dentro de una de sus ventanas `cuando` (MM-DD, sin año; una con «desde» mayor que
// «hasta» cruza el cambio de año). Solo sirve para ordenar: la web no enseña la cuenta atrás.
export function daysUntil(cuando, today) {
  const now = utc(today);
  const year = Number(today.slice(0, 4));
  let best = Infinity;
  for (const { desde, hasta } of cuando || []) {
    for (const y of [year - 1, year, year + 1]) {
      const start = utc(`${y}-${desde}`);
      const end = utc(`${desde <= hasta ? y : y + 1}-${hasta}`);
      if (start <= now && now <= end) return 0;
      if (start > now) best = Math.min(best, Math.round((start - now) / DAY_MS));
    }
  }
  return best;
}

// Citas por la próxima vez que llegan; a igualdad, en el orden de entrada (sort es estable).
export function byNext(plans, today) {
  return plans
    .map((plan) => ({ plan, days: daysUntil(plan.cuando, today) }))
    .sort((a, b) => a.days - b.days)
    .map(({ plan }) => plan);
}

// Evento de la agenda que es hoy la cita destacada (`destacado.cita` y hoy en `destacado.dias`),
// por id de cita. Lo marca el pipeline (SPECS §3.8): aquí no se busca nada por título.
export function citasToday(events, today) {
  const found = new Map();
  for (const event of events || []) {
    const mark = event.destacado;
    if (mark?.cita && Array.isArray(mark.dias) && mark.dias.includes(today) && !found.has(mark.cita)) found.set(mark.cita, event);
  }
  return found;
}

// Evento de la agenda de cada cita cuyo primer día (`destacado.dias`) llega dentro de
// `daysAhead` días, sin contar hoy (hoy lo da citasToday): { event, day }, por id de cita.
// Con daysAhead 0, ninguno (SPECS §12, 21-12-2026: el enlace sale solo el mismo día).
export function citasSoon(events, today, daysAhead) {
  const found = new Map();
  if (!(daysAhead > 0)) return found;
  const now = utc(today);
  for (const event of events || []) {
    const mark = event.destacado;
    if (!mark?.cita || !Array.isArray(mark.dias) || !mark.dias.length) continue;
    const first = [...mark.dias].sort()[0];
    const days = Math.round((utc(first) - now) / DAY_MS);
    if (days < 1 || days > daysAhead) continue;
    const prev = found.get(mark.cita);
    if (!prev || first < prev.day) found.set(mark.cita, { event, day: first });
  }
  return found;
}
