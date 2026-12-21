// Textos de la interfaz (SPECS §5.6). Los textos viven en i18n/*.json.

export const LANGS = ['es', 'eu', 'en', 'fr'];
const STORAGE_KEY = 'agenda-botxera:lang';
// Orden de reserva de los contenidos: en es/eu, el otro; en en/fr, primero castellano y luego euskera.
const FALLBACK = {
  es: ['es', 'eu'],
  eu: ['eu', 'es'],
  en: ['en', 'es', 'eu'],
  fr: ['fr', 'es', 'eu'],
};

const dicts = {};
let current = 'es';

export function detectLang(urlLang) {
  if (LANGS.includes(urlLang)) return urlLang;
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (LANGS.includes(saved)) return saved;
  } catch { /* localStorage puede estar bloqueado */ }
  const prefs = navigator.languages || [navigator.language || ''];
  const tags = prefs.map((l) => String(l).toLowerCase());
  if (tags.some((l) => l.startsWith('eu'))) return 'eu';
  for (const tag of tags) {
    const primary = tag.split(/[-_]/)[0];
    if (LANGS.includes(primary)) return primary;
  }
  return 'es';
}

async function fetchDict(lang) {
  if (!dicts[lang]) {
    const res = await fetch(`i18n/${lang}.json?v=54`);
    if (!res.ok) throw new Error(`i18n ${lang}: ${res.status}`);
    dicts[lang] = await res.json();
  }
}

// Devuelve el idioma cargado. Si falla uno que no es es, se usa es, pero sin guardarlo como
// preferencia: el fallo puede ser pasajero.
export async function loadLang(lang) {
  try {
    await fetchDict(lang);
  } catch (error) {
    if (lang === 'es') throw error;
    console.warn(error);
    await fetchDict('es');
    current = 'es';
    return 'es';
  }
  current = lang;
  try { localStorage.setItem(STORAGE_KEY, lang); } catch { /* sin persistencia */ }
  return lang;
}

export function getLang() {
  return current;
}

function raw(key) {
  const value = dicts[current]?.[key] ?? dicts.es?.[key];
  if (value && typeof value === 'object' && !Array.isArray(value)) return value.texto;
  return value;
}

export function t(key, params = {}) {
  const value = raw(key);
  if (typeof value !== 'string') return key;
  return value.replace(/\{(\w+)\}/g, (m, name) => (name in params ? String(params[name]) : m));
}

export function list(key) {
  const value = raw(key);
  return Array.isArray(value) ? value : [];
}

export function plural(base, n) {
  const key = n === 0 && raw(`${base}.zero`) ? 'zero' : n === 1 ? 'one' : 'other';
  return t(`${base}.${key}`, { n });
}

// Orden en el que se buscan los contenidos para el idioma activo.
export function contentLangs() {
  return FALLBACK[current] || [current, ...LANGS];
}

// Campo bilingüe del JSON de datos: el del idioma activo o, si falta, los de reserva.
// Devuelve { text, lang } para poder marcar el elemento con su `lang` cuando no coincide con el de
// la interfaz. `lang` es null si el campo no es un mapa de idiomas.
export function pickLang(field) {
  if (!field) return null;
  if (typeof field === 'string') return { text: field, lang: null };
  for (const lang of contentLangs()) {
    if (field[lang]) return { text: field[lang], lang };
  }
  return null;
}

// Campo bilingüe del JSON de datos (solo el texto).
export function pick(field) {
  return pickLang(field)?.text ?? null;
}

// `lang` para un atributo HTML, o null si coincide con el de la interfaz.
export function langIfOther(lang) {
  return lang && lang !== current ? lang : null;
}

// Horario para mostrar: en euskera, el texto en euskera de KulturKlik; si no, el castellano.
// Devuelve { text, lang } para poner el `lang` que toca, o null si no hay horario.
export function hourText(event) {
  if (getLang() === 'eu' && event.hora_texto_eu) return { text: event.hora_texto_eu, lang: 'eu' };
  if (event.hora_texto) return { text: event.hora_texto, lang: 'es' };
  if (event.hora_texto_eu) return { text: event.hora_texto_eu, lang: 'eu' };
  return null;
}
