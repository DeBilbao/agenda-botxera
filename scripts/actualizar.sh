#!/usr/bin/env bash
# Actualiza la agenda a mano: descarga los feeds del Ayuntamiento desde este
# ordenador, regenera site/data/agenda.json y hace push a main. El push lanza el
# workflow, que publica la web en un par de minutos.
#
# Si los datos ya se han generado hoy (fecha_feed = hoy en Europe/Madrid), no hace
# nada: el primero que lo ejecuta actualiza la agenda para todos.
#
# Uso:  scripts/actualizar.sh              # actualiza si hace falta
#       scripts/actualizar.sh --forzar     # regenera aunque ya se haya hecho hoy
#       scripts/actualizar.sh --solo-cola  # solo la cola de lugares (incidencias «Nuevo lugar»)
#
# Tras regenerar la agenda procesa también la cola de lugares (pipeline/tools/cola_lugares.py) y
# publica los lugares nuevos en el mismo commit, con «Closes #N» para que GitHub cierre cada
# incidencia. Con --solo-cola no toca la agenda; si la cola está vacía, escribe una sola línea.
# Una pasada a la vez: si ya hay otra en marcha, la de la cola sale sin hacer nada y la de la
# agenda espera hasta 20 minutos.
#
# ¿Por qué no desde GitHub Actions? El servidor del Ayuntamiento devuelve 403 a
# las IPs de los runners (ver SPECS §12).

set -euo pipefail

FORCE=0
QUEUE_ONLY=0
case "${1:-}" in
  --forzar) FORCE=1 ;;
  --solo-cola) QUEUE_ONLY=1 ;;
  "") ;;
  *) echo "Uso: $0 [--forzar | --solo-cola]" >&2; exit 2 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
DATA_DIR=site/data            # índice (agenda.json) + fichas (eventos/<id>.json)
DATA=$DATA_DIR/agenda.json
CACHE=data/geocache.json
PLACES=(data/imprescindibles.json site/planes)   # lo que escribe la cola de lugares
SITE_URL="https://agendabotxera.eus/"

say() { printf '\n▶ %s\n' "$*"; }
fail() { printf '\n✖ %s\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || fail "Falta python3."
command -v git >/dev/null || fail "Falta git."

branch="$(git branch --show-current)"
[ "$branch" = "main" ] || fail "Estás en la rama «${branch}». Cambia a main (git switch main) y vuelve a ejecutarlo."
git diff --quiet -- "$DATA_DIR" "$CACHE" "${PLACES[@]}" && git diff --cached --quiet -- "$DATA_DIR" "$CACHE" "${PLACES[@]}" \
  && [ -z "$(git ls-files --others --exclude-standard -- "$DATA_DIR" "${PLACES[@]}")" ] \
  || fail "Hay cambios sin guardar en $DATA_DIR, $CACHE o ${PLACES[*]}. Revísalos antes de actualizar."
for folder in pipeline scripts; do
  git diff --quiet -- "$folder" && git diff --cached --quiet -- "$folder" \
    && [ -z "$(git ls-files --others --exclude-standard -- "$folder")" ] \
    || fail "Hay cambios sin guardar en $folder/. Revísalos con «git status -- ${folder}» antes de actualizar."
done

# ---------- Una pasada a la vez ----------
LOCK="$(git rev-parse --git-dir)/agenda-botxera.lock"
TMP="$(mktemp -d)"
cleanup() { rm -rf "$TMP"; if [ -n "${LOCKED:-}" ]; then rm -rf "$LOCK"; fi; }
trap cleanup EXIT
waited=0
until mkdir "$LOCK" 2>/dev/null; do
  holder="$(cat "$LOCK/pid" 2>/dev/null || true)"
  if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then
    rm -rf "$LOCK"   # bloqueo de una pasada que ya no existe
    continue
  fi
  if [ "$QUEUE_ONLY" -eq 1 ]; then echo "Cola de lugares: ya hay otra pasada en marcha; esta no hace nada."; exit 0; fi
  [ "$waited" -lt 1200 ] || fail "Otra pasada lleva más de 20 minutos en marcha. Si no es así, borra $LOCK."
  [ "$waited" -gt 0 ] || say "Hay otra pasada en marcha: se espera a que termine…"
  sleep 10
  waited=$((waited + 10))
done
LOCKED=1
echo $$ >"$LOCK/pid"

# Mensaje del commit para las incidencias hechas: «Closes #N», una por línea.
closes_lines() { [ -s "$1" ] && awk '/^[0-9]+$/ { print "Closes #" $0 }' "$1"; }

if [ "$QUEUE_ONLY" -eq 1 ]; then
  # Una sola petición a la API: si la cola está vacía, una línea y nada más.
  python3 pipeline/tools/cola_lugares.py --pendientes "$TMP/cola.json" >"$TMP/salida" 2>&1 \
    || { cat "$TMP/salida"; exit 1; }
  if grep -q "^Cola de lugares: vacía" "$TMP/salida"; then cat "$TMP/salida"; exit 0; fi
  cat "$TMP/salida"
  say "Trayendo la última versión del repositorio…"
  git pull --ff-only --quiet || fail "No se ha podido hacer git pull. Resuelve el estado del repo y vuelve a intentarlo."
  say "Pasando los tests del pipeline…"
  python3 -m unittest discover -s pipeline/tests >/dev/null 2>&1 || fail "Los tests fallan: no se procesa la cola. Ejecuta: python3 -m unittest discover -s pipeline/tests -v"
  say "Procesando la cola de lugares…"
  python3 pipeline/tools/cola_lugares.py --desde-fichero "$TMP/cola.json" --cerradas "$TMP/cerradas" \
    || fail "No se ha podido procesar la cola."
  git add -A -- "${PLACES[@]}"
  closes="$(closes_lines "$TMP/cerradas" || true)"
  if git diff --cached --quiet && [ -z "$closes" ]; then
    say "Ningún lugar nuevo: las incidencias se quedan abiertas."
    exit 0
  fi
  say "Publicando…"
  git commit --quiet --allow-empty -m "Actualiza los lugares de la cola ($(TZ=Europe/Madrid date +%F))" ${closes:+-m "$closes"}
  git push --quiet || fail "No se ha podido hacer push. El commit está hecho en local: prueba git pull --rebase && git push."
  say "Hecho. La web se publicará en un par de minutos: $SITE_URL"
  exit 0
fi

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

# La cola de lugares, en la misma pasada. Si falla, se publica la agenda igualmente.
say "Procesando la cola de lugares…"
python3 pipeline/tools/cola_lugares.py --cerradas "$TMP/cerradas" || echo "  (La cola no se ha podido procesar: se reintenta en la próxima pasada.)"
closes="$(closes_lines "$TMP/cerradas" || true)"

# -A: también las fichas nuevas y las de eventos que ya no están
git add -A -- "$DATA_DIR" "$CACHE" "${PLACES[@]}"
if git diff --cached --quiet && [ -z "$closes" ]; then
  say "Los datos no han cambiado: no hay nada que publicar."
  exit 0
fi

say "Publicando…"
git commit --quiet --allow-empty -m "Actualiza los datos de la agenda (${today})" ${closes:+-m "Lugares de la cola:" -m "$closes"}
git push --quiet || fail "No se ha podido hacer push. El commit está hecho en local: prueba git pull --rebase && git push."

say "Hecho. La web se publicará en un par de minutos: $SITE_URL"
