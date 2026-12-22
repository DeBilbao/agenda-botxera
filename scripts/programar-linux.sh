#!/usr/bin/env bash
# Programa la descarga diaria de la agenda municipal en un equipo Linux siempre encendido con
# systemd (una Raspberry Pi con Debian, por ejemplo). Es el equivalente de programar-macos.sh,
# pero solo para la agenda: la cola de lugares sigue en el Mac, porque usa sips.
#
# Instala un servicio y un temporizador de systemd de usuario que ejecutan
# scripts/actualizar.sh --sin-cola a las 7:30, 10:30 y 13:30 (hora de Europe/Madrid, sea cual
# sea la zona del equipo). Las dos primeras son reintentos (no hacen nada si ya se descargó
# hoy); la de las 13:30 usa --forzar. Como un temporizador no pasa argumentos distintos por
# hora, lo decide --ejecutar según la hora de Madrid. Con Persistent=true, si a esa hora el
# equipo estaba apagado, la pasada se hace al arrancar.
#
# Tiene que ejecutarse desde un clon dedicado solo a esto, en main, con la identidad de git
# del clon y con un push que no pida credenciales (una deploy key con escritura; SPECS §4.6):
#
#   git clone git@github.com:DeBilbao/agenda-botxera.git ~/Servicios/agenda-botxera
#   ~/Servicios/agenda-botxera/scripts/programar-linux.sh
#
# Uso:  scripts/programar-linux.sh                # instala (o reinstala) la tarea
#       scripts/programar-linux.sh --aviso ORDEN  # … con otra orden de aviso (o «ninguno»)
#       scripts/programar-linux.sh --probar       # la lanza ahora y enseña el registro
#       scripts/programar-linux.sh --quitar       # la quita
#
# Registro: journald (journalctl --user -u agenda-botxera.service).
#
# Aviso: si una pasada falla, se ejecuta ORDEN "mensaje" "título". Por defecto,
# /usr/local/bin/avisar, si existe y es ejecutable. Que falte o falle el aviso no cambia el
# resultado de la pasada.

set -euo pipefail

NAME="agenda-botxera"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE="$UNIT_DIR/$NAME.service"
TIMER="$UNIT_DIR/$NAME.timer"
TZ_AGENDA="Europe/Madrid"
HOURS=("07:30" "10:30" "13:30")
FORCE_FROM="13:30" # desde esta hora (de Madrid), la pasada usa --forzar
DEFAULT_NOTIFY="/usr/local/bin/avisar"
SUGGESTED="$HOME/Servicios/agenda-botxera"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
SELF="$ROOT/scripts/programar-linux.sh"

say() { printf '▶ %s\n' "$*"; }
ok() { printf '  ✔ %s\n' "$*"; }
fail() { printf '✖ %s\n' "$*" >&2; exit 1; }

usage() { echo "Uso: $0 [--aviso ORDEN | --probar | --quitar]" >&2; exit 2; }

# ¿Toca pasada forzada? Compara HHMM de Madrid (sin ceros a la izquierda: 0930 → 930).
is_force_time() { [ "$((10#$(TZ="$TZ_AGENDA" date +%H%M)))" -ge "$((10#${FORCE_FROM/:/}))" ]; }

# La orden de SSH de la tarea: la del clon (core.sshCommand, si la deploy key se configura
# así), siempre sin preguntar nada.
ssh_command() {
  local configured
  configured="$(git -C "$ROOT" config --get core.sshCommand 2>/dev/null || true)"
  echo "${configured:-ssh} -o BatchMode=yes"
}

# ---------- Ejecución programada (la lanza systemd, no se usa a mano) ----------

notify() {
  local command="${AVISO-$DEFAULT_NOTIFY}"
  case "$command" in ""|ninguno) return 0 ;; esac
  if [ ! -x "$command" ]; then
    [ "$command" = "$DEFAULT_NOTIFY" ] || echo "(Aviso no enviado: $command no existe o no es ejecutable.)"
    return 0
  fi
  local status=0
  if command -v timeout >/dev/null; then timeout 60 "$command" "$1" "$2" || status=$?; else "$command" "$1" "$2" || status=$?; fi
  [ "$status" -eq 0 ] || echo "(La orden de aviso ha fallado con código $status; la pasada conserva el suyo.)"
}

# systemd de usuario no tiene network-online.target: al arrancar (Persistent=true), la pasada
# puede llegar antes que la red. Se espera hasta 2 minutos a que se resuelva GitHub.
wait_for_network() {
  case "$(git remote get-url origin 2>/dev/null)" in *github.com*) ;; *) return 0 ;; esac
  local waited=0
  until getent hosts github.com >/dev/null 2>&1; do
    [ "$waited" -lt 120 ] || { echo "(Sin red tras 2 minutos; se intenta igualmente.)"; return 0; }
    sleep 5
    waited=$((waited + 5))
  done
}

run_scheduled() {
  local args=(--sin-cola) mode="reintento" status=0
  if is_force_time; then
    args+=(--forzar); mode="forzada"
  fi
  printf '===== %s · pasada %s =====\n' "$(TZ="$TZ_AGENDA" date '+%F %T %Z')" "$mode"
  cd "$ROOT"
  wait_for_network
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="$(ssh_command)" scripts/actualizar.sh "${args[@]}" || status=$?
  printf '===== fin (código %s) =====\n' "$status"
  if [ "$status" -ne 0 ]; then
    notify "La descarga de la agenda municipal ha fallado (código $status). Mira: journalctl --user -u $NAME.service -n 80" \
      "Agenda Botxera" || true
  fi
  exit "$status"
}

# ---------- Comprobaciones ----------

check_system() {
  [ "$(uname -s)" = "Linux" ] || fail "Este script es solo para Linux (en macOS, scripts/programar-macos.sh)."
  command -v systemctl >/dev/null || fail "Falta systemd (systemctl)."
  systemctl --user show-environment >/dev/null 2>&1 \
    || fail "No hay sesión de systemd de usuario. Entra por SSH o en una consola con tu usuario (no con sudo) y vuelve a ejecutarlo."
  ok "systemd de usuario disponible."
}

check_linger() {
  local linger
  linger="$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null || true)"
  if [ "$linger" = "yes" ]; then
    ok "linger activo: la tarea corre aunque no haya ninguna sesión abierta."
  else
    echo "  ⚠ linger no está activo: la tarea solo correría con una sesión abierta. Actívalo con:"
    echo "      sudo loginctl enable-linger $(id -un)"
    LINGER_MISSING=1
  fi
}

check_repo() {
  [ "$(git -C "$ROOT" branch --show-current)" = "main" ] \
    || fail "El clon está en la rama «$(git -C "$ROOT" branch --show-current)». Este clon es solo para la actualización: debe estar en main (git switch main)."
  ok "El clon está en main: $ROOT"
  [ "$ROOT" = "$SUGGESTED" ] || echo "    (Se recomienda $SUGGESTED, pero vale cualquier carpeta dedicada.)"
  git -C "$ROOT" config --local user.name >/dev/null && git -C "$ROOT" config --local user.email >/dev/null \
    || fail "El clon no tiene identidad de git propia y usaría la global. Configúrala en el clon:
    git -C \"$ROOT\" config user.name \"DeBilbao\"
    git -C \"$ROOT\" config user.email \"33664199+DeBilbao@users.noreply.github.com\""
  ok "Identidad de git del clon: $(git -C "$ROOT" config --local user.name)."
}

# PATH con el que correrá la tarea: el de python3 y git que se usan en la terminal, delante.
task_path() {
  local dirs=() tool dir
  for tool in python3 git; do
    if dir="$(dirname "$(command -v "$tool" 2>/dev/null)")" && [ "$dir" != "." ]; then
      case " ${dirs[*]-} /usr/local/bin /usr/bin /bin " in *" $dir "*) ;; *) dirs+=("$dir") ;; esac
    fi
  done
  local path
  path="$(IFS=:; echo "${dirs[*]-}")"
  echo "${path:+$path:}/usr/local/bin:/usr/bin:/bin"
}

check_tools() {
  command -v git >/dev/null || fail "Falta git."
  command -v python3 >/dev/null || fail "Falta python3."
  env -i HOME="$HOME" PATH="$TASK_PATH" python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
    || fail "La tarea usaría $(env -i PATH="$TASK_PATH" /bin/sh -c 'command -v python3; python3 --version' 2>&1 | paste -sd' ' -), y hace falta Python ≥ 3.11."
  ok "python3 ≥ 3.11 y git disponibles para la tarea."
}

# Prueba el push sin terminal y con el mismo entorno que tendrá systemd.
check_push() {
  local out
  # Se compara con el main remoto recién traído: el push de prueba no tiene nada que subir y
  # solo falla si GitHub no acepta la clave.
  git -C "$ROOT" fetch --quiet origin main || fail "No se ha podido hacer git fetch desde $ROOT."
  if out="$(cd "$ROOT" && env -i HOME="$HOME" USER="$(id -un)" PATH="$TASK_PATH" \
      GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="$(ssh_command)" \
      git push --dry-run --porcelain origin refs/remotes/origin/main:refs/heads/main 2>&1)"; then
    ok "git push funciona sin pedir credenciales."
    return
  fi
  printf '%s\n' "$out" | sed 's/^/    /' >&2
  fail "git push pide credenciales (o falla), y la tarea no podría publicar. Con una deploy key (SPECS §4.6):
    ssh-keygen -t ed25519 -N \"\" -C agenda-botxera -f ~/.ssh/agenda_botxera
    (añade ~/.ssh/agenda_botxera.pub en GitHub: Settings → Deploy keys, con «Allow write access»)
    git -C \"$ROOT\" remote set-url origin git@github.com:DeBilbao/agenda-botxera.git
    git -C \"$ROOT\" config core.sshCommand \"ssh -i ~/.ssh/agenda_botxera -o IdentitiesOnly=yes\""
}

# ---------- Instalar, probar y quitar ----------

write_units() {
  local notify_line="" calendar="" hour
  if [ -n "${NOTIFY_SET:-}" ]; then notify_line="Environment=\"AVISO=$NOTIFY\""; fi
  for hour in "${HOURS[@]}"; do calendar+="OnCalendar=*-*-* $hour:00 $TZ_AGENDA
"; done
  mkdir -p "$UNIT_DIR"
  cat >"$SERVICE" <<EOF
[Unit]
Description=Agenda Botxera: descarga la agenda municipal y la sube a main

[Service]
Type=oneshot
WorkingDirectory=$ROOT
ExecStart=/bin/bash $SELF --ejecutar
Environment="PATH=$TASK_PATH"
Environment=LANG=C.UTF-8
$notify_line
SyslogIdentifier=$NAME
TimeoutStartSec=45min
EOF
  cat >"$TIMER" <<EOF
[Unit]
Description=Agenda Botxera: ${HOURS[*]} ($TZ_AGENDA; desde las $FORCE_FROM, forzada)

[Timer]
${calendar}Persistent=true
RandomizedDelaySec=60

[Install]
WantedBy=timers.target
EOF
  if command -v systemd-analyze >/dev/null; then
    systemd-analyze --user verify "$SERVICE" "$TIMER" >"$UNIT_DIR/.verify.log" 2>&1 \
      || { echo "  ⚠ systemd-analyze avisa de esto (revísalo si la tarea no arranca):"; sed 's/^/      /' "$UNIT_DIR/.verify.log"; }
    rm -f "$UNIT_DIR/.verify.log"
  fi
}

install() {
  say "Comprobando el equipo y el clon…"
  check_system
  check_linger
  check_repo
  TASK_PATH="$(task_path)"
  check_tools
  say "Comprobando que git push no pide credenciales…"
  check_push

  say "Instalando la tarea programada…"
  write_units
  systemctl --user daemon-reload
  systemctl --user enable --now "$NAME.timer" >/dev/null 2>&1 \
    || fail "systemd no ha podido activar $NAME.timer (systemctl --user status $NAME.timer)."
  ok "Tarea $NAME instalada: todos los días a las ${HOURS[*]} ($TZ_AGENDA; desde las $FORCE_FROM, con --forzar), siempre con --sin-cola."
  local notify_now="${NOTIFY-$DEFAULT_NOTIFY}"
  case "$notify_now" in
    ""|ninguno) ok "Sin aviso si falla." ;;
    *) if [ -x "$notify_now" ]; then ok "Aviso si falla: $notify_now"; else echo "  ⚠ Aviso: $notify_now no existe o no es ejecutable; si falla, solo quedará en el registro."; fi ;;
  esac
  ok "Registro: journalctl --user -u $NAME.service"
  systemctl --user list-timers "$NAME.timer" --no-pager 2>/dev/null | sed -n '1,2p' | sed 's/^/    /' || true
  echo
  echo "Para probarla ahora:  $SELF --probar"
  echo "Para quitarla:        $SELF --quitar"
  if [ -n "${LINGER_MISSING:-}" ]; then
    echo
    echo "⚠ Falta activar linger (sudo loginctl enable-linger $(id -un)); sin él, la tarea no corre sin sesión abierta."
  fi
}

probe() {
  [ -f "$SERVICE" ] || fail "La tarea no está instalada. Ejecuta primero: $SELF"
  if is_force_time; then
    say "Lanzando la tarea ahora, como lo haría systemd (son más de las $FORCE_FROM en Madrid: pasada forzada)…"
  else
    say "Lanzando la tarea ahora, como lo haría systemd (antes de las $FORCE_FROM en Madrid: reintento sin forzar)…"
  fi
  local since status=0
  since="$(date '+%Y-%m-%d %H:%M:%S')"
  # Type=oneshot: start espera a que termine.
  systemctl --user start "$NAME.service" || status=$?
  say "Registro de esta ejecución:"
  journalctl --user -u "$NAME.service" --since "$since" --no-pager -o cat 2>/dev/null \
    || echo "  (journalctl no enseña el registro de usuario; prueba: journalctl --user -u $NAME.service)"
  [ "$status" -eq 0 ] || fail "La tarea ha terminado con error (systemctl --user status $NAME.service)."
}

uninstall() {
  systemctl --user disable --now "$NAME.timer" >/dev/null 2>&1 && ok "Temporizador desactivado." || true
  if [ -f "$TIMER" ]; then rm "$TIMER" && ok "Borrado $TIMER."; fi
  if [ -f "$SERVICE" ]; then rm "$SERVICE" && ok "Borrado $SERVICE."; fi
  systemctl --user daemon-reload 2>/dev/null || true
  ok "Tarea quitada. El registro se conserva en journald."
}

case "${1:-}" in
  "") [ "$#" -le 1 ] || usage; install ;;
  --aviso)
    [ "$#" -eq 2 ] || usage
    NOTIFY="$2"; NOTIFY_SET=1
    case "$NOTIFY" in ""|ninguno) NOTIFY="ninguno" ;; /*) ;; *) fail "La orden de aviso tiene que ser una ruta absoluta (o «ninguno»)." ;; esac
    install ;;
  --probar) [ "$#" -eq 1 ] || usage; probe ;;
  --quitar) [ "$#" -eq 1 ] || usage; uninstall ;;
  --ejecutar) run_scheduled ;;
  *) usage ;;
esac
