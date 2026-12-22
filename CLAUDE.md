# CLAUDE.md

Las reglas técnicas del proyecto están en `AGENTS.md`, que se importa aquí. Qué es el proyecto, en qué estado está y qué queda por hacer está en `SPECS.md` (plan en §7, pendientes en §8, decisiones en §12).

@AGENTS.md

---

## Cómo trabaja Claude Code en este repositorio

Esto complementa `AGENTS.md`. Si cambia una regla técnica general, edita `AGENTS.md`, no este archivo.

### Reparto del trabajo

- El análisis, la búsqueda de fuentes y el diseño se hacen **en el chat de Claude**, que entrega **encargos** (normalmente, una lista pegada).
- Claude Code **implementa los encargos** en este repositorio. No hay cambios de código fuera de este circuito.
- Si un encargo choca con el código, con el historial de git o con SPECS, **dilo antes de implementarlo**. La fuente de verdad es el repositorio, no el encargo.

### Antes de empezar

1. Cambia a `main` y haz `git pull`. Las tareas programadas de la Raspberry Pi (la agenda municipal) y del Mac (la cola de lugares) hacen commits de datos en `main` varias veces al día.
2. Comprueba la identidad de git **del repositorio**. En un clon nuevo de DeBilbao, configúrala antes del primer commit (un colaborador usa la suya, también noreply de GitHub):
   ```bash
   git config user.name "DeBilbao"
   git config user.email "33664199+DeBilbao@users.noreply.github.com"
   ```
   **No uses nunca la identidad global**: es de trabajo y el repositorio es público.
3. Lee SPECS §7 (plan), §8 (pendientes) y las últimas filas de §12.
4. `~/Servicios/agenda-botxera` es el clon de la tarea programada, en el Mac y en la Raspberry Pi. **No se trabaja en él**, y no se instalan ni se quitan tareas programadas sin que el usuario lo pida.

### Flujo de git

- **Una rama por encargo:** `fase-N-<tema>`, `fix/<tema>` o `docs/<tema>`, creada desde `main` actualizado.
- Commits pequeños, con el **mensaje en castellano** y en imperativo («Añade el precio a la tarjeta»), y con un cuerpo que explique el porqué cuando no sea obvio. Los tests pasan antes de cada commit.
- **`site/data/` no se versiona** (`.gitignore`): la agenda y el tiempo los genera «Publicar» en cada despliegue. Para probar la web en local, genera la agenda en `site/data/` (no se sube) o en otra carpeta. **No hagas commit de `data/ayuntamiento/`** en las ramas: lo sube la tarea programada de la Raspberry Pi.
- Al terminar: push de la rama y **PR con descripción** (`gh pr create`).
- **Nunca fusiones.** Fusiona DeBilbao, con `gh pr merge <n> --merge --delete-branch`.
- **Nunca hagas push directo ni `push --force` a `main`.**
- **Conflictos en SPECS §12 entre PRs:** se resuelven en la rama del PR que se fusione en segundo lugar. Fusiona `main` en esa rama (no hagas rebase), conserva las filas de los dos lados en orden de fecha y haz push. Si los dos suben `VERSION`, súbela por encima de los dos con `pipeline/tools/subir_version.py --a N` (AGENTS.md, «Colaboradores»).

### Verificación estándar

- **Pipeline:** `python3 -m unittest discover -s pipeline/tests -v`.
- **Web:** sírvela con `python3 -m http.server 8000 -d site`, en segundo plano, y al terminar detén solo ese proceso. Revísala con un navegador:
  - a **390 px**, a **1024 o 1280 px** y a **1500 px**;
  - en **ES y EU**, en modo **claro y oscuro**;
  - manejándola con el teclado;
  - con la **consola limpia**.
- **Estados que no salgan en los datos del día** (cancelado, sin imagen, feed caído…): pruébalos en una copia aparte de `site/`, con los datos retocados, sin tocar `site/data/`.
- Si no hay navegador disponible, dilo y deja al usuario una lista breve de lo que tiene que comprobar a mano.
- Informa de los resultados tal cual: qué funciona, qué falla y qué no se ha podido comprobar.

### Textos y decisiones

- Cada clave nueva va en todos los diccionarios de `site/i18n/` (`es`, `eu`, `en`, `fr`), con la misma forma y las mismas variables `{…}`; `test_idiomas.py` lo comprueba.
- Los textos nuevos en euskera, inglés y francés llevan `"_revisar": true` hasta que el usuario o la persona revisora los valide (formato en `AGENTS.md`). Las listas de días y meses no admiten la marca.
- Cada decisión que no estaba en SPECS se anota en SPECS §12 **en el mismo commit**. §12 es histórico: se añaden filas, no se reescriben.
- Si el encargo cambia una fuente, un horario, un workflow o un tercero de la CSP, actualiza `docs/arquitectura.md` en el mismo PR.

### Entorno

- Hoy se trabaja en macOS. Antes se trabajó también en WSL. La descarga municipal corre en una Raspberry Pi con Debian (systemd); los scripts de `scripts/` que corren en los dos equipos tienen que funcionar con el bash 3.2 de macOS y con el de Debian. Usa rutas relativas al repositorio, nunca rutas absolutas de una máquina.
- Los ficheros que el usuario envía en el chat **no llegan solos al ordenador**. Búscalos en `~/Downloads` y en `~/Pictures/Capturas de pantalla`.
- `.gitattributes` normaliza los saltos de línea a LF, salvo en las fixtures y en Leaflet, que se guardan byte a byte. **No reformatees las fixtures.**
- Usa `python3`, sin entornos virtuales.

### Comunicación

- Responde al usuario en **castellano**.
- Al terminar un encargo:
  1. Resume lo hecho.
  2. Indica qué se ha verificado.
  3. Indica qué no coincidía con el encargo.
  4. Indica qué queda abierto.
