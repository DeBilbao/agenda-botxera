// Textos de la interfaz (SPECS §5.6). Los textos viven en i18n/*.json.

export const LANGS = ['es', 'eu'];
const STORAGE_KEY = 'agenda-botxera:lang';

const dicts = {};
let current = 'es';

export function detectLang(urlLang) {
  if (LANGS.includes(urlLang)) return urlLang;
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (LANGS.includes(saved)) return saved;
  } catch { /* localStorage puede estar bloqueado */ }
  const prefs = navigator.languages || [navigator.language || ''];
  if (prefs.some((l) => l.toLowerCase().startsWith('eu'))) return 'eu';
  return 'es';
}

async function fetchDict(lang) {
  if (!dicts[lang]) {
    const res = await fetch(`i18n/${lang}.json?v=34`);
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

// Campo bilingüe del JSON de datos: el del idioma activo o, si falta, el otro.
export function pick(field) {
  if (!field) return null;
  return field[current] || field[current === 'es' ? 'eu' : 'es'] || null;
}
