"""Descarga de la agenda cultural de KulturKlik (Open Data Euskadi) para Bilbao (SPECS §2.2).

Se piden los meses que cubre la ventana de hoy a 30 días (el actual y el
siguiente), en páginas de 100, recorriendo `totalPages`. Cada URL se pide una
sola vez por ejecución. La fuente puede ser el API o un directorio con las
páginas guardadas byte a byte (fixtures o copia en bruto).

Uso para guardar una copia en bruto:
  python3 pipeline/kulturklik.py --out-dir <directorio> [--today AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from sources import SourceError, read_source, valid_event_id

API_BASE = "https://api.euskadi.eus/culture/events/v1.0"
PROVINCE = 48   # Bizkaia
MUNICIPALITY = 167  # Bilbao
PAGE_SIZE = 100
WINDOW_DAYS = 30
MAX_PAGES = 50  # salvaguarda ante una respuesta con totalPages absurdo

# (año, mes, página) → bytes de la respuesta
PageReader = Callable[[int, int, int], bytes]

_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def month_url(year: int, month: int, page: int) -> str:
    return (f"{API_BASE}/events/byMonth/{year}/{month:02d}/byMunicipality/{PROVINCE}/{MUNICIPALITY}"
            f"?_elements={PAGE_SIZE}&_page={page}")


def page_filename(year: int, month: int, page: int) -> str:
    return f"kulturklik-{year}-{month:02d}-p{page}.json"


def months_in_window(today: date, days: int = WINDOW_DAYS) -> list[tuple[int, int]]:
    """Meses (año, mes) que tocan la ventana [today, today + days]."""
    last = today + timedelta(days=days)
    months = []
    year, month = today.year, today.month
    while (year, month) <= (last.year, last.month):
        months.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def parse_page(raw: bytes) -> tuple[list[dict], int, int]:
    """Devuelve (items, totalPages, totalItems) de una página del API."""
    try:
        data = json.loads(raw.decode("utf-8", errors="replace").lstrip("﻿ \t\r\n"), strict=False)
    except json.JSONDecodeError as exc:
        raise SourceError(f"KulturKlik: JSON no válido: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise SourceError("KulturKlik: respuesta inesperada (falta la lista «items»)")
    try:
        total_pages = int(data.get("totalPages", 1))
        total_items = int(data.get("totalItems", len(data["items"])))
    except (TypeError, ValueError) as exc:
        raise SourceError(f"KulturKlik: paginación no válida: {exc}") from exc
    return data["items"], total_pages, total_items


def event_dates(item: dict) -> tuple[str, str] | None:
    """(inicio, fin) en AAAA-MM-DD. La fecha UTC de medianoche se lee como fecha local, sin convertir."""
    start = _DATE_RE.match(str(item.get("startDate") or ""))
    if not start:
        return None
    end = _DATE_RE.match(str(item.get("endDate") or ""))
    start_s = start.group(1)
    end_s = end.group(1) if end else start_s
    try:
        date.fromisoformat(start_s)
        date.fromisoformat(end_s)
    except ValueError:
        return None
    return (start_s, max(start_s, end_s))


def in_window(dates: tuple[str, str], today: date, days: int = WINDOW_DAYS) -> bool:
    start, end = dates
    return start <= (today + timedelta(days=days)).isoformat() and end >= today.isoformat()


@dataclass
class FetchResult:
    events: list[dict]
    pages: dict[str, bytes] = field(default_factory=dict)  # nombre de fichero → bytes tal cual
    stats: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def fetch_events(today: date, read_page: PageReader, days: int = WINDOW_DAYS) -> FetchResult:
    """Descarga los meses de la ventana y devuelve los eventos de hoy a `days` días, sin duplicados.

    Lanza SourceError si una página no se puede descargar o interpretar: no se
    publica una agenda a medias.
    """
    result = FetchResult(events=[])
    seen: set[str] = set()
    stats = {"descargados": 0, "duplicados": 0, "no_validos": 0, "fuera_de_ventana": 0, "paginas": 0}

    for year, month in months_in_window(today, days):
        page, total_pages, expected, received = 1, 1, 0, 0
        while page <= total_pages:
            raw = read_page(year, month, page)
            result.pages[page_filename(year, month, page)] = raw
            items, total_pages, expected = parse_page(raw)
            if total_pages > MAX_PAGES:
                raise SourceError(f"KulturKlik: {total_pages} páginas en {year}-{month:02d}, más que el máximo de {MAX_PAGES}")
            stats["paginas"] += 1
            received += len(items)
            for item in items:
                stats["descargados"] += 1
                if not isinstance(item, dict):
                    stats["no_validos"] += 1
                    continue
                event_id = item.get("id")
                if isinstance(event_id, int) and not isinstance(event_id, bool):
                    event_id = str(event_id)
                    item = {**item, "id": event_id}
                if not valid_event_id(event_id):
                    stats["no_validos"] += 1
                    continue
                dates = event_dates(item)
                if dates is None:
                    stats["no_validos"] += 1
                    continue
                # Un evento que cruza de mes sale en los dos meses
                if event_id in seen:
                    stats["duplicados"] += 1
                    continue
                seen.add(event_id)
                if not in_window(dates, today, days):
                    stats["fuera_de_ventana"] += 1
                    continue
                result.events.append(item)
            page += 1
        if received != expected:
            result.warnings.append(f"{year}-{month:02d}: el API anuncia {expected} eventos y han llegado {received}")

    stats["publicables"] = len(result.events)
    result.stats = stats
    return result


def api_reader(*, sleep=None) -> PageReader:
    kwargs = {"sleep": sleep} if sleep else {}
    # Desde el 13-12-2026, api.euskadi.eus responde 404 a cualquier User-Agent que nos identifique
    # (y 200 al de urllib por defecto). Por eso aquí no se envía USER_AGENT. Nominatim sí lo
    # necesita (su política lo exige).
    return lambda year, month, page: read_source(month_url(year, month, page), user_agent=None, **kwargs)


def directory_reader(directory: Path) -> PageReader:
    return lambda year, month, page: read_source(str(directory / page_filename(year, month, page)))


def today_madrid() -> date:
    return datetime.now(ZoneInfo("Europe/Madrid")).date()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Descarga KulturKlik (Bilbao) y guarda las páginas en bruto.")
    parser.add_argument("--out-dir", required=True, help="directorio donde guardar las páginas, byte a byte")
    parser.add_argument("--today", help="fecha de referencia AAAA-MM-DD (por defecto, hoy en Europe/Madrid)")
    args = parser.parse_args(argv)

    today = date.fromisoformat(args.today) if args.today else today_madrid()
    try:
        result = fetch_events(today, api_reader())
    except SourceError as exc:
        print(f"✖ {exc}", file=sys.stderr)
        return 1

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, raw in result.pages.items():
        tmp = out / f".{name}.tmp"
        tmp.write_bytes(raw)
        tmp.replace(out / name)
    print(f"KulturKlik {today}: {result.stats}")
    for warning in result.warnings:
        print(f"⚠ {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
