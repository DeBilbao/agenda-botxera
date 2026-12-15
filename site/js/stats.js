// Recuento de visitas con GoatCounter (SPECS §12, 15-12-2026), sin su script (count.js):
// se llama a /count con los parámetros estables de su «Tracking pixel» (goatcounter.com/help/pixel).
// Solo salen la ruta (vista o ficha), el título, el ancho de pantalla y, en la primera vista, el
// referente de otro origen. Nunca la URL real: ni búsqueda, ni filtros, ni idioma, ni ubicación.

const SITE_HOST = 'agendabotxera.eus'; // si cambia el dominio, cámbialo aquí (ver index.html)
const ENDPOINT = 'https://agendabotxera.goatcounter.com/count';
const OPT_OUT_KEY = 'agenda-botxera:no-contar';

// ?contar=no|si: se lee al cargar el módulo; writeState() lo quita después de la URL.
(() => {
  try {
    const value = new URL(window.location.href).searchParams.get('contar');
    if (value === 'no') localStorage.setItem(OPT_OUT_KEY, '1');
    else if (value === 'si') localStorage.removeItem(OPT_OUT_KEY);
  } catch {
    // sin localStorage, no se guarda nada
  }
})();

let lastPath = null;
let firstSent = false;
let pending = null;

function optedOut() {
  try {
    return localStorage.getItem(OPT_OUT_KEY) === '1';
  } catch {
    return false;
  }
}

function shouldCount(state) {
  if (window.location.hostname !== SITE_HOST) return false;
  if (navigator.webdriver) return false;
  if (state.ahora) return false;
  if (navigator.doNotTrack === '1' || window.doNotTrack === '1' || navigator.globalPrivacyControl === true) return false;
  return !optedOut();
}

function pathOf(state) {
  if (state.evento) return `/evento/${state.evento}`;
  if (state.plan) return `/plan/${state.plan}`;
  return state.vista === 'hoy' ? '/' : `/${state.vista}`;
}

function externalReferrer() {
  try {
    const ref = document.referrer;
    return ref && new URL(ref).origin !== window.location.origin ? ref : '';
  } catch {
    return '';
  }
}

function send(path, title) {
  const params = new URLSearchParams({ p: path, t: title || document.title, s: String(window.screen.width) });
  if (!firstSent) {
    const ref = externalReferrer();
    if (ref) params.set('r', ref);
  }
  params.set('rnd', Math.random().toString(36).slice(2));
  firstSent = true;
  lastPath = path;
  const url = `${ENDPOINT}?${params}`;
  if (navigator.sendBeacon && navigator.sendBeacon(url)) return;
  const img = document.createElement('img');
  img.alt = '';
  img.setAttribute('aria-hidden', 'true');
  img.className = 'sr-only'; // fuera del flujo, sin estilos en línea (CSP)
  const remove = () => img.remove();
  img.addEventListener('load', remove);
  img.addEventListener('error', remove);
  img.src = url;
  document.body.append(img);
}

function flushPending() {
  if (document.visibilityState !== 'visible' || !pending) return;
  document.removeEventListener('visibilitychange', flushPending);
  const { path, title } = pending;
  pending = null;
  try {
    if (path !== lastPath) send(path, title);
  } catch {
    // el recuento nunca rompe la app
  }
}

// Cuenta la vista o la ficha del estado, si no es la última contada. Nunca lanza.
export function countView(state, title) {
  try {
    if (!shouldCount(state)) return;
    const path = pathOf(state);
    if (path === lastPath) return;
    // Página precargada o en segundo plano al arrancar: se espera a que se vea, como count.js.
    if (!firstSent && document.visibilityState !== 'visible') {
      if (!pending) document.addEventListener('visibilitychange', flushPending);
      pending = { path, title };
      return;
    }
    send(path, title);
  } catch {
    // el recuento nunca rompe la app
  }
}
