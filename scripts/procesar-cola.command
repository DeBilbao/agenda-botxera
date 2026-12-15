#!/usr/bin/env bash
# Doble clic en el Finder (o desde una sesión remota al Mac): procesa ya la cola de lugares,
# sin esperar a la pasada de cada hora. Úsalo desde el clon de la tarea (~/Servicios/agenda-botxera).
# Lo que hace queda también en el registro de la tarea.
cd "$(dirname "$0")/.." || exit 1
LOG="$HOME/Library/Logs/agenda-botxera.log"
mkdir -p "$(dirname "$LOG")"
printf '\n===== %s · cola de lugares (a mano) =====\n' "$(TZ=Europe/Madrid date '+%F %T %Z')" >>"$LOG"
scripts/actualizar.sh --solo-cola 2>&1 | tee -a "$LOG"
status=${PIPESTATUS[0]}
printf '===== fin (código %s) =====\n' "$status" >>"$LOG"
echo
echo "Final del registro ($LOG):"
tail -n 12 "$LOG"
echo
read -r -p "Pulsa Intro para cerrar esta ventana… " _
exit "$status"
