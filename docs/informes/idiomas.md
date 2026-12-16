# Idiomas (fase 1): interfaz en inglés y francés

> Pendiente de copiar el análisis completo desde `/mnt/project-files/idiomas/analisis-idiomas.md` (sin la sección «Preguntas para DeBilbao»): ese fichero no estaba disponible en el entorno de este encargo.

Resumen de lo implementado en la fase 1 (§5.6 y §12 de `SPECS.md`):

- **Interfaz en cuatro idiomas** (`es`, `eu`, `en`, `fr`) en `site/i18n/`, con `LANGS` como única lista en `site/js/i18n.js` y `boot.js`.
- **Detección del idioma:** `?lang=`, `localStorage`, `navigator.languages` (si aparece `eu`, euskera; si no, el primer subtag principal de `LANGS`) y, por defecto, castellano.
- **Selector desplegable** con las opciones ES, EUS, EN y FR.
- **Contenidos sin traducción automática:** en `en`/`fr` se muestran en castellano con su `lang="es"` y, en la ficha, con el aviso discreto `content.translateHint`.
- **Reserva de contenidos:** en `es`/`eu`, el otro idioma; en `en`/`fr`, primero castellano y luego euskera.
- **Texto nuevo en euskera, inglés y francés** marcado con `"_revisar": true` hasta que lo revise una persona; las listas de fechas y el aviso de arranque de `boot.js` no admiten la marca y también quedan pendientes de revisión (§8).
- **Fases siguientes:** contenidos fijos y filtro de eventos en inglés y francés (fase 2), italiano y alemán (fase 3) y traducción automática de eventos (fase 4, decisión aparte, no aprobada).
