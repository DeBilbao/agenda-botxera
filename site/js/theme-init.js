// Se carga en <head>, antes de pintar, para aplicar el tema guardado sin parpadeo.
try {
  // Migración del 13-12-2026 (claves agenda-bilbao:*). Se puede quitar a partir de marzo de 2027.
  for (const name of ['lang', 'theme']) {
    const old = localStorage.getItem('agenda-bilbao:' + name);
    if (old !== null && localStorage.getItem('agenda-botxera:' + name) === null) {
      localStorage.setItem('agenda-botxera:' + name, old);
    }
    localStorage.removeItem('agenda-bilbao:' + name);
  }
  // Llegada desde la dirección vieja (puente de mudanza, app.js): ?tema= trae el tema de allí.
  // Solo si aquí no hay uno guardado. Se puede quitar en junio de 2027, con el puente.
  const moved = new URLSearchParams(location.search).get('tema');
  if ((moved === 'light' || moved === 'dark') && localStorage.getItem('agenda-botxera:theme') === null) {
    localStorage.setItem('agenda-botxera:theme', moved);
  }
  const theme = localStorage.getItem('agenda-botxera:theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
} catch { /* sin localStorage: se sigue el sistema */ }
