// Seguimiento de la posición para «Dónde estoy» y «Cerca de mí» (SPECS §4.5, §5.3).
// Solo se pide al pulsar. La posición vive en memoria: no va a la URL, a localStorage ni a
// ningún servicio. Con la pestaña oculta se para el seguimiento y se reanuda al volver.

const OPTIONS = { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 };

export const geolocationAvailable = () => 'geolocation' in navigator && window.isSecureContext;

/**
 * `onPosition({ pos: [lat, lon], accuracy, first })`: cada lectura (`first` en la primera de
 * cada activación). `onError(code)`: 1 permiso denegado, 2 sin posición, 3 tiempo agotado; tras
 * un error el seguimiento queda apagado. `onBusy(busy)`: buscando la primera posición.
 */
export function createLocator({ onPosition, onError, onBusy }) {
  let watchId = null;
  let active = false;
  let position = null;
  let first = true;
  let busy = false;

  function setBusy(value) {
    if (value === busy) return;
    busy = value;
    onBusy(value);
  }

  function clear() {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    watchId = null;
  }

  function stop() {
    clear();
    active = false;
    position = null;
    setBusy(false);
  }

  function watch() {
    if (watchId !== null) return;
    if (!position) setBusy(true);
    watchId = navigator.geolocation.watchPosition((p) => {
      position = { pos: [p.coords.latitude, p.coords.longitude], accuracy: p.coords.accuracy };
      setBusy(false);
      const wasFirst = first;
      first = false;
      onPosition({ ...position, first: wasFirst });
    }, (error) => {
      // Con una posición ya conocida, un tiempo agotado no apaga nada: llegará la siguiente.
      if (position && error.code !== 1) return;
      stop();
      onError(error.code);
    }, OPTIONS);
  }

  function start() {
    if (active) return;
    active = true;
    first = true;
    watch();
  }

  document.addEventListener('visibilitychange', () => {
    if (!active) return;
    if (document.visibilityState === 'hidden') clear();
    else watch();
  });

  return {
    start,
    stop,
    get active() { return active; },
    get position() { return position; },
  };
}
