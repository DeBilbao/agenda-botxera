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
  const theme = localStorage.getItem('agenda-botxera:theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
} catch { /* sin localStorage: se sigue el sistema */ }
