#!/usr/bin/env bash
# Actualiza la agenda a mano: descarga los feeds del Ayuntamiento desde este
# ordenador, regenera site/data/agenda.json y hace push a main. El push lanza el
# workflow, que publica la web en un par de minutos.
#
# Si los datos ya se han generado hoy (fecha_feed = hoy en Europe/Madrid), no hace
# nada: el primero que lo ejecuta actualiza la agenda para todos.
#
# Uso:  scripts/actualizar.sh            # actualiza si hace falta
#       scripts/actualizar.sh --forzar   # regenera aunque ya se haya hecho hoy
#
# ¿Por qué no desde GitHub Actions? El servidor del Ayuntamiento devuelve 403 a
# las IPs de los runners (ver SPECS §12).

set -euo pipefail

FORCE=0
case "${1:-}" in
  --forzar) FORCE=1 ;;
  "") ;;
  *) echo "Uso: $0 [--forzar]" >&2; exit 2 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
DATA_DIR=site/data            # índice (agenda.json) + fichas (eventos/<id>.json)
DATA=$DATA_DIR/agenda.json
CACHE=data/geocache.json
SITE_URL="https://debilbao.github.io/agenda-botxera/"

say() { printf '\n▶ %s\n' "$*"; }
fail() { printf '\n✖ %s\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || fail "Falta python3."
command -v git >/dev/null || fail "Falta git."

branch="$(git branch --show-current)"
[ "$branch" = "main" ] || fail "Estás en la rama «${branch}». Cambia a main (git switch main) y vuelve a ejecutarlo."
git diff --quiet -- "$DATA_DIR" "$CACHE" && git diff --cached --quiet -- "$DATA_DIR" "$CACHE" \
  && [ -z "$(git ls-files --others --exclude-standard -- "$DATA_DIR")" ] \
  || fail "Hay cambios sin guardar en $DATA_DIR o $CACHE. Revísalos antes de actualizar."

say "Trayendo la última versión del repositorio…"
git pull --ff-only --quiet || fail "No se ha podido hacer git pull. Resuelve el estado del repo y vuelve a intentarlo."

today="$(TZ=Europe/Madrid date +%F)"
# Fecha de los datos y del XML municipal usado (si hoy no respondió, la de una publicación anterior)
read -r current municipal < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("fecha_feed",""), d.get("fecha_ayuntamiento", d.get("fecha_feed")) or "-")' "$DATA" 2>/dev/null) || true
if [ "$current" = "$today" ] && [ "$municipal" != "$today" ] && [ "$FORCE" -eq 0 ]; then
  say "Hoy se publicó sin el feed del Ayuntamiento (datos municipales del ${municipal}): se vuelve a intentar."
elif [ "$current" = "$today" ] && [ "$FORCE" -eq 0 ]; then
  say "La agenda ya está actualizada hoy (${today}). No hace falta hacer nada."
  echo "  (Si el Ayuntamiento ha añadido eventos más tarde, usa --forzar.)"
  exit 0
fi

say "Pasando los tests del pipeline…"
python3 -m unittest discover -s pipeline/tests >/dev/null 2>&1 || fail "Los tests fallan: no se actualiza. Ejecuta: python3 -m unittest discover -s pipeline/tests -v"

say "Descargando la agenda del Ayuntamiento y KulturKlik y generando los datos…"
# Si falla el feed ES, se publica KulturKlik con los eventos municipales de la última publicación
# (de hace 7 días como mucho). Si falla KulturKlik, el pipeline no toca los datos y sale con error.
python3 pipeline/build_data.py --out "$DATA" || fail "No se han podido generar los datos. La web sigue con los anteriores."

# -A: también las fichas nuevas y las de eventos que ya no están
git add -A -- "$DATA_DIR" "$CACHE"
if git diff --cached --quiet; then
  say "Los datos no han cambiado: no hay nada que publicar."
  exit 0
fi

say "Publicando…"
git commit --quiet -m "Actualiza los datos de la agenda (${today})"
git push --quiet || fail "No se ha podido hacer push. El commit está hecho en local: prueba git pull --rebase && git push."

say "Hecho. La web se publicará en un par de minutos: $SITE_URL"
