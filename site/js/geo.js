// Distancias para «Dónde estoy» y «Cerca de mí» (SPECS §5.3). Funciones puras: sin DOM ni Leaflet.
// Posiciones como [lat, lon] en grados.

const EARTH_RADIUS_M = 6371000;
const rad = (deg) => (deg * Math.PI) / 180;

// Distancia en línea recta (haversine), en metros.
export function distanceMeters([lat1, lon1], [lat2, lon2]) {
  const dLat = rad(lat2 - lat1);
  const dLon = rad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(a)));
}

// Distancia mínima de `pos` a un recorrido (puntos y segmentos). A esta escala basta proyectar
// cada segmento en un plano local (equirectangular) centrado en `pos`.
export function distanceToRoute(pos, trazado) {
  if (!trazado?.length) return null;
  if (trazado.length === 1) return distanceMeters(pos, trazado[0]);
  const kx = EARTH_RADIUS_M * rad(1) * Math.cos(rad(pos[0]));
  const ky = EARTH_RADIUS_M * rad(1);
  const xy = ([lat, lon]) => [(lon - pos[1]) * kx, (lat - pos[0]) * ky];
  let best = Infinity;
  let [ax, ay] = xy(trazado[0]);
  for (let i = 1; i < trazado.length; i += 1) {
    const [bx, by] = xy(trazado[i]);
    const dx = bx - ax;
    const dy = by - ay;
    const len2 = dx * dx + dy * dy;
    const k = len2 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / len2)) : 0;
    best = Math.min(best, Math.hypot(ax + k * dx, ay + k * dy));
    [ax, ay] = [bx, by];
  }
  return best;
}

// Recuadro de validación de SPECS §4.5 (lat 43.21–43.30, lon −3.02 a −2.87), ampliado unos 2 km
// por cada lado para que quien está en el borde (Deusto alto, Bolueta, Zorrotza) no quede fuera.
const BILBAO_BOX = { latMin: 43.21, latMax: 43.30, lonMin: -3.02, lonMax: -2.87 };
const MARGIN = { lat: 0.02, lon: 0.025 }; // ≈ 2,2 km y ≈ 2 km a esta latitud

export function inBilbaoArea([lat, lon]) {
  return lat >= BILBAO_BOX.latMin - MARGIN.lat && lat <= BILBAO_BOX.latMax + MARGIN.lat
    && lon >= BILBAO_BOX.lonMin - MARGIN.lon && lon <= BILBAO_BOX.lonMax + MARGIN.lon;
}

// «350 m» (múltiplos de 50, nunca «0 m»), «1,2 km», «12 km». Coma decimal en los dos idiomas;
// se escribe a mano para no depender de Intl con «eu».
export function formatDistance(meters) {
  const rounded = Math.max(50, Math.round(meters / 50) * 50);
  if (rounded < 1000) return `${rounded} m`;
  const tenths = Math.round(meters / 100);
  if (tenths >= 100) return `${Math.round(meters / 1000)} km`;
  return `${String(Math.max(10, tenths) / 10).replace('.', ',')} km`;
}
