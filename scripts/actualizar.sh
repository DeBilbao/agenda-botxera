#!/usr/bin/env bash
# Sube la agenda municipal en bruto: descarga desde este ordenador el XML ES/EU y el JSON ES/EU
# del Ayuntamiento a data/ayuntamiento/ y hace push a main. El push lanza «Publicar», que genera
# la agenda en GitHub Actions con esos ficheros y KulturKlik y publica la web en unos minutos.
#
# Si ya se han descargado hoy (descarga.json de hoy en Europe/Madrid), no hace nada: el primero
# que lo ejecuta actualiza los ficheros para todos.
#
# Uso:  scripts/actualizar.sh              # descarga si hace falta
#       scripts/actualizar.sh --forzar     # descarga aunque ya se haya hecho hoy
#       scripts/actualizar.sh --sin-cola   # la agenda, sin la cola de lugares (combinable con --forzar)
#       scripts/actualizar.sh --solo-cola  # solo la cola de lugares (incidencias «Nuevo lugar»)
#       scripts/actualizar.sh --simular    # descarga y enseña qué subiría, sin pull, commit, push ni cola
#
# Tras la descarga procesa también la cola de lugares (pipeline/tools/cola_lugares.py) y publica
# los lugares nuevos en el mismo commit, con «Closes #N» para que GitHub cierre cada incidencia.
# Con --solo-cola no toca la agenda; si la cola está vacía, escribe una sola línea. Con --sin-cola
# no la procesa (la Raspberry Pi, que no tiene sips: la cola sigue en el Mac).
#
# Publican dos equipos (la Raspberry Pi, la agenda; el Mac, la cola), así que main puede avanzar
# durante la pasada: si el push se rechaza, git pull --rebase y un reintento; si hay conflicto,
# se aborta el rebase y falla. Un commit que no se llegó a subir se sube al empezar la pasada
# siguiente; si choca con main y solo toca datos que se vuelven a generar, se aparta en
# refs/agenda-botxera/sin-subir/ para que no bloquee nada (SPECS §4.6).
# Una pasada a la vez: si ya hay otra en marcha, la de la cola sale sin hacer nada y la de la
# agenda espera hasta 20 minutos.
#
# ¿Por qué desde el Mac? El servidor del Ayuntamiento devuelve 403 a las IPs de GitHub Actions
# (SPECS §12, 10-12-2026). Todo lo demás (KulturKlik, GeoBilbao, Euskalmet) se descarga en
# Actions; si el Mac no sube los ficheros, la agenda sigue al día con KulturKlik y los municipales
# valen 7 días (SPECS §4.6).

set -euo pipefail

FORCE=0
QUEUE_ONLY=0
NO_QUEUE=0
DRY_RUN=0
usage() { echo "Uso: $0 [--forzar] [--sin-cola] | --solo-cola | --simular" >&2; exit 2; }
for arg in "$@"; do
  case "$arg" in
    --forzar) FORCE=1 ;;
    --sin-cola) NO_QUEUE=1 ;;
    --solo-cola) QUEUE_ONLY=1 ;;
    --simular) DRY_RUN=1; FORCE=1 ;;
    *) usage ;;
  esac
done
# --solo-cola y --simular van solos (--simular nunca procesa la cola).
if [ "$QUEUE_ONLY" -eq 1 ] && [ "$#" -gt 1 ]; then usage; fi
if [ "$DRY_RUN" -eq 1 ] && [ "$#" -gt 1 ]; then usage; fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
MUNICIPAL=data/ayuntamiento   # XML y JSON municipales en bruto + descarga.json
PLACES=(data/imprescindibles.json site/planes)   # lo que escribe la cola de lugares
SITE_URL="https://agendabotxera.eus/"

say() { printf '\n▶ %s\n' "$*"; }
fail() { printf '\n✖ %s\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || fail "Falta python3."
command -v git >/dev/null || fail "Falta git."

branch="$(git branch --show-current)"
[ "$branch" = "main" ] || [ "$DRY_RUN" -eq 1 ] \
  || fail "Estás en la rama «${branch}». Cambia a main (git switch main) y vuelve a ejecutarlo."
git diff --quiet -- "$MUNICIPAL" "${PLACES[@]}" && git diff --cached --quiet -- "$MUNICIPAL" "${PLACES[@]}" \
  && [ -z "$(git ls-files --others --exclude-standard -- "$MUNICIPAL" "${PLACES[@]}")" ] \
  || fail "Hay cambios sin guardar en $MUNICIPAL o ${PLACES[*]}. Revísalos antes de actualizar."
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

# ---------- Publicar con otro equipo publicando a la vez ----------

# Sube HEAD a main. Si se rechaza porque main ha avanzado, trae lo nuevo con git pull --rebase
# y reintenta una vez. Si el rebase choca, lo aborta y falla: el commit se queda en local y la
# pasada siguiente lo vuelve a intentar (sync_main).
push_main() {
  git push --quiet origin HEAD:main 2>"$TMP/push.err" && return 0
  if ! grep -qE 'rejected|fetch first|non-fast-forward' "$TMP/push.err"; then
    sed 's/^/    /' "$TMP/push.err" >&2
    fail "No se ha podido hacer push. El commit está hecho en local: la próxima pasada lo vuelve a intentar."
  fi
  say "main ha avanzado mientras tanto (lo ha subido otro equipo): git pull --rebase y otro intento…"
  if ! git pull --rebase --quiet origin main >"$TMP/rebase.log" 2>&1; then
    sed 's/^/    /' "$TMP/rebase.log" >&2
    git rebase --abort >/dev/null 2>&1 || true
    fail "Conflicto al poner el commit encima de main: otro equipo ha cambiado los mismos ficheros. Rebase abortado; el commit se queda en local y la próxima pasada lo resuelve (si solo toca datos, lo aparta y vuelve a descargar)."
  fi
  git push --quiet origin HEAD:main 2>"$TMP/push.err" && return 0
  sed 's/^/    /' "$TMP/push.err" >&2
  fail "El push ha vuelto a fallar tras el rebase. El commit está hecho en local: la próxima pasada lo vuelve a intentar."
}

# Pone main al día con origin/main antes de empezar. Si quedan commits de una pasada anterior
# sin subir, los pone encima de main y los sube. Si chocan y solo tocan los ficheros que genera
# esta tarea (que se vuelven a descargar o a procesar), se apartan en una referencia y se sigue
# desde origin/main; si tocan otra cosa, falla para que lo mire una persona.
sync_main() {
  git fetch --quiet origin main || fail "No se ha podido hacer git fetch. Resuelve el estado del repo y vuelve a intentarlo."
  local ahead
  ahead="$(git rev-list --count origin/main..HEAD)"
  if [ "$ahead" -eq 0 ]; then
    git merge --ff-only --quiet origin/main || fail "No se ha podido poner main al día. Resuelve el estado del repo y vuelve a intentarlo."
    return 0
  fi
  say "Hay $ahead commit(s) de una pasada anterior sin subir: se suben ahora…"
  if git rebase --quiet origin/main >"$TMP/rebase.log" 2>&1; then
    push_main
    return 0
  fi
  git rebase --abort >/dev/null 2>&1 || true
  local others
  others="$(git log --format= --name-only origin/main..HEAD -- . ":(exclude)$MUNICIPAL" \
    ":(exclude)${PLACES[0]}" ":(exclude)${PLACES[1]}" | sort -u)"
  if [ -n "$others" ]; then
    printf '    %s\n' $others >&2
    fail "Los commits sin subir chocan con main y tocan otros ficheros además de los datos de la tarea. Revísalos a mano (git log origin/main..HEAD)."
  fi
  local ref
  ref="refs/agenda-botxera/sin-subir/$(date +%Y%m%dT%H%M%S)"
  git update-ref "$ref" HEAD
  git reset --quiet --keep origin/main || fail "No se ha podido volver a origin/main. Revisa el estado del repo."
  echo "  Chocaban con main y solo tocaban datos de la tarea: apartados en $ref; se vuelven a generar en esta pasada."
}

# Mensaje del commit para las incidencias hechas: «Closes #N», una por línea.
closes_lines() { [ -s "$1" ] && awk '/^[0-9]+$/ { print "Closes #" $0 }' "$1"; }

if [ "$QUEUE_ONLY" -eq 1 ]; then
  # Una sola petición a la API: si la cola está vacía, una línea y nada más.
  python3 pipeline/tools/cola_lugares.py --pendientes "$TMP/cola.json" >"$TMP/salida" 2>&1 \
    || { cat "$TMP/salida"; exit 1; }
  if grep -q "^Cola de lugares: vacía" "$TMP/salida"; then cat "$TMP/salida"; exit 0; fi
  cat "$TMP/salida"
  say "Trayendo la última versión del repositorio…"
  sync_main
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
  push_main
  say "Hecho. La web se publicará en un par de minutos: $SITE_URL"
  exit 0
fi

if [ "$DRY_RUN" -eq 0 ]; then
  say "Trayendo la última versión del repositorio…"
  sync_main
fi

today="$(TZ=Europe/Madrid date +%F)"
# Día de la última descarga que llegó a main (descarga.json, en Europe/Madrid)
downloaded="$(python3 -c 'import json,sys; from datetime import datetime; from zoneinfo import ZoneInfo; print(datetime.fromisoformat(json.load(open(sys.argv[1]))["descargado"]).astimezone(ZoneInfo("Europe/Madrid")).date())' "$MUNICIPAL/descarga.json" 2>/dev/null)" || downloaded=""
if [ "$downloaded" = "$today" ] && [ "$FORCE" -eq 0 ]; then
  say "La agenda municipal ya se ha descargado hoy (${today}). No hace falta hacer nada."
  echo "  (Si el Ayuntamiento ha añadido eventos más tarde, usa --forzar.)"
  exit 0
fi

say "Pasando los tests del pipeline…"
python3 -m unittest discover -s pipeline/tests >/dev/null 2>&1 || fail "Los tests fallan: no se actualiza. Ejecuta: python3 -m unittest discover -s pipeline/tests -v"

say "Descargando la agenda del Ayuntamiento…"
# Si el XML ES no responde o no trae eventos, no se toca nada: «Publicar» sigue con los
# ficheros anteriores (hasta 7 días) y KulturKlik. La simulación descarga en una copia temporal.
target="$MUNICIPAL"
if [ "$DRY_RUN" -eq 1 ]; then
  target="$TMP/ayuntamiento"
  mkdir -p "$target"
  if [ -d "$MUNICIPAL" ]; then cp -p "$MUNICIPAL"/* "$target"/ 2>/dev/null || true; fi
fi
python3 pipeline/tools/descargar_ayuntamiento.py --dir "$target" \
  || fail "No se ha podido descargar la agenda municipal. La web sigue al día con KulturKlik y los ficheros anteriores."

if [ "$DRY_RUN" -eq 1 ]; then
  say "Simulación: esto subiría a $MUNICIPAL/ (sin tocarlo; sin cola de lugares, commit ni push)."
  mkdir -p "$TMP/vacia"
  git diff --no-index --stat=100 -- "$( [ -d "$MUNICIPAL" ] && echo "$MUNICIPAL" || echo "$TMP/vacia")" "$target" || true
  exit 0
fi

# La cola de lugares, en la misma pasada (salvo con --sin-cola). Si falla, se suben igualmente
# los ficheros municipales.
closes=""
if [ "$NO_QUEUE" -eq 0 ]; then
  say "Procesando la cola de lugares…"
  python3 pipeline/tools/cola_lugares.py --cerradas "$TMP/cerradas" || echo "  (La cola no se ha podido procesar: se reintenta en la próxima pasada.)"
  closes="$(closes_lines "$TMP/cerradas" || true)"
fi

git add -A -- "$MUNICIPAL" "${PLACES[@]}"
if git diff --cached --quiet && [ -z "$closes" ]; then
  say "Los ficheros no han cambiado: no hay nada que publicar."
  exit 0
fi

say "Publicando…"
git commit --quiet --allow-empty -m "Actualiza la agenda municipal en bruto (${today})" ${closes:+-m "Lugares de la cola:" -m "$closes"}
push_main

say "Hecho. «Publicar» generará la agenda y la publicará en unos minutos: $SITE_URL"
