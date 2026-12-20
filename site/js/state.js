// Estado de la interfaz, reflejado en la URL (SPECS §5.3):
//   ?lang=eu&vista=finde&cat=musica,teatro-danza&gratis=1&ninos=1&idioma=eu&distrito=Deusto&q=jazz&modo=mapa&perm=1#/evento/123
// modo=mapa: mapa en lugar de lista (móvil y tablet). perm=1: el mapa incluye «Siempre disponible».
// Planes: ?vista=planes&tipo=imprescindible,comer&pcat=museo,bar#/plan/guggenheim (tipo: chips de tipo
// de plan; pcat: categorías de los lugares, solo con «Imprescindibles» o «Comer y beber» marcado; cat
// es de eventos).
// Las vistas y la ficha añaden una entrada al historial; los filtros y la búsqueda la sustituyen.

// «tiempo» es una página sin pestaña: se llega desde el indicador de la cabecera (SPECS §5.2).
export const VIEWS = ['hoy', 'manana', 'finde', 'siempre', 'planes', 'tiempo'];
const EVENT_HASH = /^#\/evento\/([\w-]+)$/;
const PLAN_HASH = /^#\/plan\/([\w-]+)$/;

function splitList(value) {
  return value ? value.split(',').map((x) => x.trim()).filter(Boolean) : [];
}

export function readState(location = window.location) {
  const params = new URLSearchParams(location.search);
  const vista = params.get('vista');
  const match = EVENT_HASH.exec(location.hash);
  const planMatch = PLAN_HASH.exec(location.hash);
  return {
    lang: params.get('lang'),
    vista: VIEWS.includes(vista) ? vista : 'hoy',
    cats: splitList(params.get('cat')),
    gratis: params.get('gratis') === '1',
    ninos: params.get('ninos') === '1',
    idiomas: splitList(params.get('idioma')),
    distritos: splitList(params.get('distrito')),
    q: params.get('q') || '',
    modo: params.get('modo') === 'mapa' ? 'mapa' : 'lista',
    perm: params.get('perm') === '1',
    evento: match ? match[1] : null,
    plan: planMatch ? planMatch[1] : null,
    tipos: splitList(params.get('tipo')),
    pcats: splitList(params.get('pcat')),
    ahora: params.get('ahora'),
  };
}

export function stateToUrl(state) {
  const params = new URLSearchParams();
  if (state.lang) params.set('lang', state.lang);
  if (state.vista !== 'hoy') params.set('vista', state.vista);
  if (state.cats.length) params.set('cat', state.cats.join(','));
  if (state.gratis) params.set('gratis', '1');
  if (state.ninos) params.set('ninos', '1');
  if (state.idiomas.length) params.set('idioma', state.idiomas.join(','));
  if (state.distritos.length) params.set('distrito', state.distritos.join(','));
  if (state.q.trim()) params.set('q', state.q.trim());
  if (state.modo === 'mapa') params.set('modo', 'mapa');
  if (state.perm) params.set('perm', '1');
  if (state.tipos?.length) params.set('tipo', state.tipos.join(','));
  if (state.pcats?.length && state.tipos?.some((type) => type === 'imprescindible' || type === 'comer')) params.set('pcat', state.pcats.join(','));
  if (state.ahora) params.set('ahora', state.ahora);
  const query = params.toString().replace(/%2C/g, ',');
  const hash = state.evento ? `#/evento/${state.evento}` : state.plan ? `#/plan/${state.plan}` : '';
  return `${window.location.pathname}${query ? `?${query}` : ''}${hash}`;
}

export function writeState(state, { push = false } = {}) {
  const url = stateToUrl(state);
  if (url === `${window.location.pathname}${window.location.search}${window.location.hash}`) return;
  history[push ? 'pushState' : 'replaceState']({ agenda: true }, '', url);
}

export function hasFilters(state) {
  return Boolean(state.cats.length || state.gratis || state.ninos || state.idiomas.length || state.distritos.length || state.q.trim());
}

export function clearFilters(state) {
  return { ...state, cats: [], gratis: false, ninos: false, idiomas: [], distritos: [], q: '' };
}
