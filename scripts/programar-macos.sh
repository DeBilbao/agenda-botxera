#!/usr/bin/env bash
# Programa la actualización diaria de la agenda en un Mac que esté siempre encendido.
# Instala un LaunchAgent que ejecuta scripts/actualizar.sh a las 7:30, 10:30 y 13:30.
# Las dos primeras son reintentos (no hacen nada si ya se actualizó hoy); la de las
# 13:30 usa --forzar para recoger los eventos que el Ayuntamiento añade por la mañana.
# launchd no admite argumentos distintos por hora: lo decide --ejecutar según la hora.
# Si a esa hora el Mac está dormido, launchd lo ejecuta al despertar.
#
# Instala también un segundo LaunchAgent, el de la cola de lugares, que ejecuta
# scripts/actualizar.sh --solo-cola cada hora en punto de 8:00 a 23:00. Si la cola está
# vacía, solo pide la cola a GitHub y deja una línea en el registro.
#
# Tiene que ejecutarse desde un clon dedicado solo a esto, fuera de Documentos,
# Escritorio, Descargas e iCloud (launchd no puede leer esas carpetas). Por ejemplo:
#
#   git clone https://github.com/DeBilbao/agenda-botxera.git ~/Servicios/agenda-botxera
#   ~/Servicios/agenda-botxera/scripts/programar-macos.sh
#
# Uso:  scripts/programar-macos.sh               # instala (o reinstala) las dos tareas
#       scripts/programar-macos.sh --solo-cola   # deja solo la de la cola y quita la de la agenda
#       scripts/programar-macos.sh --probar      # lanza ahora la de la agenda y enseña el registro
#       scripts/programar-macos.sh --quitar      # quita las dos (el registro se conserva)
#
# --solo-cola es para cuando la agenda la descarga otro equipo (una Raspberry Pi con
# scripts/programar-linux.sh; SPECS §4.6): la cola sigue aquí porque usa sips.
#
# Registro: ~/Library/Logs/agenda-botxera.log
#
# Al instalar o quitar, también quita la tarea con el nombre anterior (bilbao-agenda), y al
# instalar junta su registro con el nuevo.

set -euo pipefail

LABEL="io.github.debilbao.agenda-botxera"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/agenda-botxera.log"
LOG_MAX_LINES=5000
HOURS=("7:30" "10:30" "13:30")
FORCE_FROM="13:30" # desde esta hora (la del Mac), la pasada usa --forzar
QUEUE_LABEL="$LABEL.cola"
QUEUE_PLIST="$HOME/Library/LaunchAgents/$QUEUE_LABEL.plist"
QUEUE_HOURS=(8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23) # a en punto
SUGGESTED="$HOME/Servicios/agenda-botxera"
# Nombres anteriores al 13-12-2026: install() y --quitar quitan esa tarea; install() junta su registro.
OLD_LABEL="io.github.debilbao.bilbao-agenda"
OLD_PLIST="$HOME/Library/LaunchAgents/$OLD_LABEL.plist"
OLD_LOG="$HOME/Library/Logs/bilbao-agenda.log"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
SELF="$ROOT/scripts/programar-macos.sh"
DOMAIN="gui/$(id -u)"

say() { printf '▶ %s\n' "$*"; }
ok() { printf '  ✔ %s\n' "$*"; }
fail() { printf '✖ %s\n' "$*" >&2; exit 1; }

usage() { echo "Uso: $0 [--solo-cola | --probar | --quitar]" >&2; exit 2; }

is_loaded() { launchctl print "$DOMAIN/${1:-$LABEL}" >/dev/null 2>&1; }

# ¿Toca pasada forzada? Compara HHMM (sin ceros a la izquierda: 0930 → 930).
is_force_time() { [ "$((10#$(date +%H%M)))" -ge "$((10#${FORCE_FROM/:/}))" ]; }

# ---------- Ejecución programada (la lanza launchd, no se usa a mano) ----------

run_scheduled() {
  # El registro no crece sin límite: se quedan las últimas líneas.
  trim_log
  local args=() mode="reintento"
  if is_force_time; then
    args=(--forzar); mode="forzada"
  fi
  {
    printf '\n===== %s · pasada %s =====\n' "$(TZ=Europe/Madrid date '+%F %T %Z')" "$mode"
    status=0
    cd "$ROOT" && GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" scripts/actualizar.sh ${args[@]+"${args[@]}"} || status=$?
    printf '===== fin (código %s) =====\n' "$status"
  } >>"$LOG" 2>&1
  exit "${status:-0}"
}

trim_log() {
  mkdir -p "$(dirname "$LOG")"
  if [ -f "$LOG" ] && [ "$(wc -l <"$LOG")" -gt "$LOG_MAX_LINES" ]; then
    tail -n "$LOG_MAX_LINES" "$LOG" >"$LOG.tmp" && mv "$LOG.tmp" "$LOG"
  fi
}

# Cola de lugares: con la cola vacía (una línea de salida), una sola línea en el registro.
run_queue() {
  trim_log
  local out status=0
  out="$(cd "$ROOT" && GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" scripts/actualizar.sh --solo-cola 2>&1)" || status=$?
  if [ "$status" -eq 0 ] && [ "$(printf '%s\n' "$out" | wc -l)" -le 1 ]; then
    printf '%s · %s\n' "$(TZ=Europe/Madrid date '+%F %T %Z')" "$out" >>"$LOG"
  else
    {
      printf '\n===== %s · cola de lugares =====\n' "$(TZ=Europe/Madrid date '+%F %T %Z')"
      printf '%s\n' "$out"
      printf '===== fin (código %s) =====\n' "$status"
    } >>"$LOG"
  fi
  exit "$status"
}

# ---------- Comprobaciones ----------

check_location() {
  case "$ROOT/" in
    "$HOME/Documents/"*|"$HOME/Desktop/"*|"$HOME/Downloads/"*|"$HOME/Library/Mobile Documents/"*|"$HOME/Library/CloudStorage/"*)
      fail "El clon está en $ROOT, y launchd no puede leer esa carpeta. Clona el repositorio en una carpeta dedicada:
    git clone $(git -C "$ROOT" remote get-url origin) $SUGGESTED
    $SUGGESTED/scripts/programar-macos.sh" ;;
  esac
  ok "Clon fuera de las carpetas protegidas: $ROOT"
  [ "$ROOT" = "$SUGGESTED" ] || echo "    (Se recomienda $SUGGESTED, pero vale cualquier carpeta fuera de las protegidas.)"
}

check_repo() {
  [ "$(git -C "$ROOT" branch --show-current)" = "main" ] \
    || fail "El clon está en la rama «$(git -C "$ROOT" branch --show-current)». Este clon es solo para la actualización: debe estar en main (git switch main)."
  ok "El clon está en main."
  git -C "$ROOT" config --local user.name >/dev/null && git -C "$ROOT" config --local user.email >/dev/null \
    || fail "El clon no tiene identidad de git propia y usaría la global. Configúrala en el clon:
    git -C \"$ROOT\" config user.name \"DeBilbao\"
    git -C \"$ROOT\" config user.email \"33664199+DeBilbao@users.noreply.github.com\""
  ok "Identidad de git del clon: $(git -C "$ROOT" config --local user.name)."
}

# PATH con el que correrá la tarea: el de launchd es mínimo y no incluye Homebrew.
# Va primero el python3 que se usa en la terminal (el de /usr/bin suele ser antiguo).
agent_path() {
  local dirs=() tool dir
  for tool in python3 git gh; do
    if dir="$(dirname "$(command -v "$tool" 2>/dev/null)")" && [ "$dir" != "." ]; then
      case " ${dirs[*]-} /usr/bin /bin /usr/sbin /sbin " in *" $dir "*) ;; *) dirs+=("$dir") ;; esac
    fi
  done
  local path
  path="$(IFS=:; echo "${dirs[*]-}")"
  echo "${path:+$path:}/usr/bin:/bin:/usr/sbin:/sbin"
}

check_tools() {
  command -v git >/dev/null || fail "Falta git."
  command -v python3 >/dev/null || fail "Falta python3."
  env -i HOME="$HOME" PATH="$AGENT_PATH" python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
    || fail "La tarea usaría $(env -i PATH="$AGENT_PATH" /bin/sh -c 'command -v python3; python3 --version' 2>&1 | paste -sd' ' -), y hace falta Python ≥ 3.11."
  ok "python3 ≥ 3.11 y git disponibles para la tarea."
}

# Prueba el push sin terminal y con el mismo entorno que tendrá launchd.
check_push() {
  local out
  # Se compara con el main remoto recién traído, así el push de prueba no tiene nada que
  # subir y solo falla si GitHub no acepta las credenciales.
  git -C "$ROOT" fetch --quiet origin main || fail "No se ha podido hacer git fetch desde $ROOT."
  if out="$(cd "$ROOT" && env -i HOME="$HOME" USER="$USER" LOGNAME="$LOGNAME" PATH="$AGENT_PATH" \
      GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" \
      git push --dry-run --porcelain origin refs/remotes/origin/main:refs/heads/main 2>&1)"; then
    ok "git push funciona sin pedir credenciales."
    return
  fi
  printf '%s\n' "$out" | sed 's/^/    /' >&2
  fail "git push pide credenciales (o falla), y la tarea no podría publicar. Configúralo y vuelve a ejecutar este script:
    · Con GitHub CLI:  gh auth login   y después   gh auth setup-git
    · O por SSH:       git -C \"$ROOT\" remote set-url origin git@github.com:DeBilbao/agenda-botxera.git
                       (con una clave SSH sin frase o guardada en el llavero: ssh-add --apple-use-keychain)"
}

# ---------- Instalar, probar y quitar ----------

# Quita la tarea con el nombre anterior, si sigue instalada.
remove_old_task() {
  local removed=""
  if is_loaded "$OLD_LABEL"; then launchctl bootout "$DOMAIN/$OLD_LABEL" 2>/dev/null || true; removed=1; fi
  if [ -f "$OLD_PLIST" ]; then rm "$OLD_PLIST"; removed=1; fi
  if [ -n "$removed" ]; then ok "Tarea antigua $OLD_LABEL quitada."; fi
}

# Junta el registro anterior con el nuevo: el viejo va delante, porque es anterior.
merge_old_log() {
  [ -f "$OLD_LOG" ] || return 0
  mkdir -p "$(dirname "$LOG")"
  {
    cat "$OLD_LOG"
    if [ -f "$LOG" ]; then cat "$LOG"; fi
  } | tail -n "$LOG_MAX_LINES" >"$LOG.tmp"
  mv "$LOG.tmp" "$LOG"
  rm "$OLD_LOG"
  ok "Registro antiguo ($OLD_LOG) unido a $LOG."
}

# write_plist ETIQUETA FICHERO ORDEN HORA:MINUTO…
write_plist() {
  local label="$1" plist="$2" command="$3" intervals="" h m t
  shift 3
  for t in "$@"; do
    h="${t%%:*}"; m="${t##*:}"
    intervals+="    <dict><key>Hour</key><integer>$h</integer><key>Minute</key><integer>$((10#$m))</integer></dict>
"
  done
  mkdir -p "$(dirname "$plist")" "$(dirname "$LOG")"
  cat >"$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$SELF</string>
    <string>$command</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$AGENT_PATH</string>
    <key>LANG</key><string>es_ES.UTF-8</string>
  </dict>
  <key>StartCalendarInterval</key>
  <array>
$intervals  </array>
  <key>RunAtLoad</key><false/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
  plutil -lint -s "$plist" || fail "El plist generado no es válido: $plist"
}

# Quita la tarea de la agenda (la de la cola se queda).
remove_agenda_task() {
  if is_loaded; then launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true; fi
  if [ -f "$PLIST" ]; then rm "$PLIST"; fi
  ok "Tarea $LABEL (la agenda) quitada: la descarga la hace otro equipo."
}

install() {
  local queue_only="${1:-}"
  say "Comprobando el clon…"
  check_location
  check_repo
  AGENT_PATH="$(agent_path)"
  check_tools
  say "Comprobando que git push no pide credenciales…"
  check_push

  say "Instalando la tarea programada…"
  remove_old_task
  merge_old_log
  if [ -n "$queue_only" ]; then
    remove_agenda_task
  else
    write_plist "$LABEL" "$PLIST" --ejecutar "${HOURS[@]}"
    if is_loaded; then launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true; fi
    launchctl bootstrap "$DOMAIN" "$PLIST" || fail "launchctl no ha podido cargar $PLIST"
    launchctl enable "$DOMAIN/$LABEL"
    ok "Tarea $LABEL instalada: todos los días a las ${HOURS[*]} (desde las $FORCE_FROM, con --forzar)."
  fi
  local queue_times=() hour
  for hour in "${QUEUE_HOURS[@]}"; do queue_times+=("$hour:00"); done
  write_plist "$QUEUE_LABEL" "$QUEUE_PLIST" --ejecutar-cola "${queue_times[@]}"
  if is_loaded "$QUEUE_LABEL"; then launchctl bootout "$DOMAIN/$QUEUE_LABEL" 2>/dev/null || true; fi
  launchctl bootstrap "$DOMAIN" "$QUEUE_PLIST" || fail "launchctl no ha podido cargar $QUEUE_PLIST"
  launchctl enable "$DOMAIN/$QUEUE_LABEL"
  ok "Tarea $QUEUE_LABEL instalada: la cola de lugares, cada hora en punto de ${QUEUE_HOURS[0]}:00 a ${QUEUE_HOURS[${#QUEUE_HOURS[@]}-1]}:00."
  ok "Registro: $LOG"
  echo
  if [ -n "$queue_only" ]; then
    echo "Para procesar la cola ahora:  doble clic en $ROOT/scripts/procesar-cola.command"
  else
    echo "Para probarla ahora:  $SELF --probar"
  fi
  echo "Para quitarla:        $SELF --quitar"
}

probe() {
  if ! is_loaded; then
    is_loaded "$QUEUE_LABEL" && fail "Aquí solo está la tarea de la cola (--solo-cola): la agenda la descarga otro equipo. Para la cola, usa scripts/procesar-cola.command."
    fail "La tarea no está instalada. Ejecuta primero: $SELF"
  fi
  mkdir -p "$(dirname "$LOG")"
  touch "$LOG"
  local start
  start=$(($(wc -l <"$LOG") + 1))
  if is_force_time; then
    say "Lanzando la tarea ahora, como lo haría launchd (son más de las $FORCE_FROM: pasada forzada)…"
  else
    say "Lanzando la tarea ahora, como lo haría launchd (antes de las $FORCE_FROM: reintento sin forzar)…"
  fi
  launchctl kickstart "$DOMAIN/$LABEL"
  local waited=0
  sleep 2
  while launchctl print "$DOMAIN/$LABEL" 2>/dev/null | grep -q 'state = running'; do
    if [ "$waited" -ge 600 ]; then
      echo "La tarea sigue en marcha tras 10 minutos. Mira el registro: tail -f \"$LOG\""
      exit 1
    fi
    sleep 2
    waited=$((waited + 2))
  done
  say "Registro de esta ejecución ($LOG):"
  tail -n "+$start" "$LOG"
  local code
  code="$(launchctl print "$DOMAIN/$LABEL" | awk -F' = ' '/last exit code/ {print $2; exit}')"
  case "$code" in ''|0|*[!0-9-]*) ;; *) fail "La tarea ha terminado con código $code." ;; esac
}

uninstall() {
  remove_old_task
  if is_loaded; then launchctl bootout "$DOMAIN/$LABEL" && ok "Tarea descargada."; fi
  if [ -f "$PLIST" ]; then rm "$PLIST" && ok "Borrado $PLIST."; fi
  if is_loaded "$QUEUE_LABEL"; then launchctl bootout "$DOMAIN/$QUEUE_LABEL" && ok "Tarea de la cola descargada."; fi
  if [ -f "$QUEUE_PLIST" ]; then rm "$QUEUE_PLIST" && ok "Borrado $QUEUE_PLIST."; fi
  ok "Tarea quitada. El registro se conserva en $LOG."
}

[ "$(uname -s)" = "Darwin" ] || fail "Este script es solo para macOS."

[ "$#" -le 1 ] || usage
case "${1:-}" in
  "") install ;;
  --solo-cola) install solo-cola ;;
  --probar) probe ;;
  --quitar) uninstall ;;
  --ejecutar) run_scheduled ;;
  --ejecutar-cola) run_queue ;;
  *) usage ;;
esac
