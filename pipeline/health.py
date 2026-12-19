"""Comprueba que la web publicada tiene los datos que tocan (SPECS §4.6).

Lo lanza el workflow «Comprobar datos publicados» (.github/workflows/salud.yml) dos
veces al día. Lee el agenda.json de Pages, no el del repositorio, para detectar
también que «Publicar» o Pages han fallado. Si hay errores, termina con código 1 y
GitHub avisa por email del fallo del workflow programado.

Uso:  python3 pipeline/health.py [--url <agenda.json>]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time as time_module
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sources import SourceError, read_source

MADRID = ZoneInfo("Europe/Madrid")
PAGES_URL = "https://agendabotxera.eus/data/agenda.json"

# «Publicar» regenera la agenda cada hora (minuto 20 UTC; SPECS §4.6). Más de MAX_AGE sin
# regenerarla son al menos dos ejecuciones perdidas o fallidas: GitHub retrasa a veces los
# cron, así que una sola no basta para avisar.
MAX_AGE = timedelta(hours=3)


def _parse_day(value) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        return None


def _parse_moment(value) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return moment if moment is not None and moment.tzinfo is not None else None


def check(agenda: dict, now: datetime) -> tuple[list[str], list[str]]:
    """Devuelve (errores, avisos) de los datos publicados. `now` va en Europe/Madrid."""
    errors: list[str] = []
    warnings: list[str] = []
    now = now.astimezone(MADRID)
    today = now.date()

    feed_day = _parse_day(agenda.get("fecha_feed"))
    if feed_day is None:
        errors.append(f"Falta «fecha_feed» o no tiene el formato AAAA-MM-DD (vale {agenda.get('fecha_feed')!r}).")
    elif feed_day != today:
        errors.append(f"Los datos publicados son del {feed_day.isoformat()}; hoy es {today.isoformat()}.")

    generated = _parse_moment(agenda.get("generado"))
    if generated is None:
        errors.append(f"Falta «generado» o no es una fecha y hora con zona (vale {agenda.get('generado')!r}).")
    elif now - generated > MAX_AGE:
        generated = generated.astimezone(MADRID)
        when = generated.strftime("a las %H:%M") if generated.date() == today else generated.strftime("el %Y-%m-%d a las %H:%M")
        hours = int(MAX_AGE.total_seconds() // 3600)
        errors.append(f"La última agenda publicada se generó {when}, hace más de {hours} horas: "
                      "«Publicar» no la está regenerando (o no puede y vuelve a publicar la anterior).")

    if not agenda.get("eventos"):
        errors.append("La agenda publicada no tiene eventos.")

    # Solo aviso: sin el Mac, la agenda sigue al día con KulturKlik y los ficheros municipales
    # valen 7 días (SPECS §4.3, §4.6).
    municipal = agenda.get("fecha_ayuntamiento")
    if municipal != today.isoformat():
        warnings.append(f"Los eventos del Ayuntamiento son del {municipal or 'ningún día'}; hoy es {today.isoformat()}. "
                        "El Mac no ha subido hoy el XML municipal (data/ayuntamiento/).")
    return errors, warnings


def _summary(agenda: dict, url: str) -> str:
    rows = [("URL", url), ("generado", agenda.get("generado")), ("fecha_feed", agenda.get("fecha_feed")),
            ("fecha_ayuntamiento", agenda.get("fecha_ayuntamiento")),
            ("eventos", len(agenda.get("eventos") or []))]
    lines = ["### Datos publicados", "", "| Campo | Valor |", "|---|---|"]
    lines += [f"| {name} | `{value}` |" for name, value in rows]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, *, now: datetime | None = None, reader=read_source) -> int:
    parser = argparse.ArgumentParser(description="Comprueba que la web publicada tiene los datos de hoy.")
    parser.add_argument("--url", default=PAGES_URL, help=f"agenda.json que se comprueba (por defecto, {PAGES_URL})")
    args = parser.parse_args(argv)
    url = args.url or PAGES_URL
    now = (now or datetime.now(MADRID)).astimezone(MADRID)

    # Pages cachea unos 10 minutos: un parámetro distinto en cada ejecución lo evita.
    fresh_url = f"{url}{'&' if '?' in url else '?'}t={int(time_module.time())}"
    try:
        agenda = json.loads(reader(fresh_url))
        if not isinstance(agenda, dict):
            raise ValueError("no es un objeto JSON")
    except (SourceError, ValueError) as exc:
        print(f"::error::No se ha podido leer la web publicada ({url}): {exc}")
        return 1

    errors, warnings = check(agenda, now)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write(_summary(agenda, url))
    for message in warnings:
        print(f"::warning::{message}")
    for message in errors:
        print(f"::error::{message}")
    if not errors:
        print(f"Datos publicados al día: generado {agenda.get('generado')}, "
              f"{len(agenda.get('eventos') or [])} eventos (comprobado a las {now.strftime('%Y-%m-%d %H:%M %Z')}).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
