// Fila de chips desplazable con el ratón (arrastrando o con la rueda).
// En táctil no se toca nada: el desplazamiento nativo ya funciona.
// Marca con data-more-start / data-more-end el lado por el que queda contenido,
// para que el CSS muestre el degradado y la flecha solo ahí.

const DRAG_THRESHOLD = 6; // px: por debajo, es un clic normal

export function enableDragScroll(row, { isActive = () => true } = {}) {
  let start = null; // { x, scrollLeft, pointerId }
  let dragging = false;
  let suppressClick = false;

  const updateFades = () => {
    const max = row.scrollWidth - row.clientWidth;
    row.toggleAttribute('data-more-start', row.scrollLeft > 1);
    row.toggleAttribute('data-more-end', row.scrollLeft < max - 1);
  };

  row.addEventListener('pointerdown', (event) => {
    if (event.pointerType !== 'mouse' || event.button !== 0 || !isActive()) return;
    if (row.scrollWidth <= row.clientWidth) return;
    start = { x: event.clientX, scrollLeft: row.scrollLeft, pointerId: event.pointerId };
    dragging = false;
  });

  row.addEventListener('pointermove', (event) => {
    if (!start || event.pointerId !== start.pointerId) return;
    const dx = event.clientX - start.x;
    if (!dragging) {
      if (Math.abs(dx) < DRAG_THRESHOLD) return;
      dragging = true;
      row.setPointerCapture(event.pointerId);
      row.classList.add('is-dragging');
    }
    row.scrollLeft = start.scrollLeft - dx;
  });

  const end = () => {
    if (!start) return;
    if (dragging) {
      // El clic que llega al soltar no debe marcar el chip.
      suppressClick = true;
      setTimeout(() => { suppressClick = false; }, 0);
      row.classList.remove('is-dragging');
    }
    start = null;
    dragging = false;
  };
  row.addEventListener('pointerup', end);
  row.addEventListener('pointercancel', end);
  row.addEventListener('lostpointercapture', end);

  row.addEventListener('click', (event) => {
    if (!suppressClick) return;
    suppressClick = false;
    event.preventDefault();
    event.stopPropagation();
  }, true);

  // Evita que el navegador arrastre los iconos como imágenes.
  row.addEventListener('dragstart', (event) => event.preventDefault());

  // Rueda vertical → desplazamiento horizontal, mientras quede fila por recorrer.
  row.addEventListener('wheel', (event) => {
    if (!isActive() || event.ctrlKey) return;
    if (Math.abs(event.deltaY) <= Math.abs(event.deltaX)) return; // trackpad horizontal: nativo
    const max = row.scrollWidth - row.clientWidth;
    if (max <= 0) return;
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? row.clientWidth : 1;
    const delta = event.deltaY * unit;
    if ((delta < 0 && row.scrollLeft <= 0) || (delta > 0 && row.scrollLeft >= max - 1)) return;
    event.preventDefault();
    row.scrollLeft += delta;
  }, { passive: false });

  // El navegador puede dar el foco a una casilla con parte de la etiqueta fuera de la fila.
  row.addEventListener('focusin', (event) => {
    if (!event.target.matches(':focus-visible')) return; // con el teclado, no al tocar
    event.target.closest('.chip')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
  row.addEventListener('scroll', updateFades, { passive: true });
  new ResizeObserver(updateFades).observe(row);
  updateFades();
  return { updateFades };
}

// Publica en el CSS la altura real de un elemento (--<name>), al vuelo.
export function trackHeight(el, name, target = document.documentElement) {
  const set = () => target.style.setProperty(name, `${el.getBoundingClientRect().height}px`);
  new ResizeObserver(set).observe(el);
  set();
}
