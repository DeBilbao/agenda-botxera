"""Correcciones a mano por evento (SPECS §4.5): data/correcciones.json.

Dicen «este evento es en este lugar» cuando la fuente no lo dice (o lo dice mal). Se emparejan
por id exacto del evento publicado y mandan sobre todo lo demás: alias, deducción y GeoBilbao.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class CorrectionsError(ValueError):
    """Fichero de correcciones no válido: el build falla, como las demás salvaguardas."""


@dataclass(frozen=True)
class PlaceCorrection:
    evento: str
    lugar: str | None  # id de lugares.json; None = quitar el lugar (sin ubicación)
    titulo: str = ""   # solo para leer el fichero; no se usa para emparejar


def parse_corrections(raw: str, place_ids: set[str]) -> dict[str, PlaceCorrection]:
    """Correcciones de lugar por id de evento. Falla con un id de lugar desconocido,
    un evento repetido o un JSON mal formado."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CorrectionsError(f"correcciones.json no es JSON válido: {exc}") from exc
    items = data.get("lugar", []) if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise CorrectionsError("correcciones.json: «lugar» debe ser una lista")
    out: dict[str, PlaceCorrection] = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("evento"), str) or not item["evento"]:
            raise CorrectionsError(f"correcciones.json: entrada sin «evento»: {item!r}")
        if "lugar" not in item:
            raise CorrectionsError(f"correcciones.json: «{item['evento']}» sin «lugar» (id o null)")
        place = item["lugar"]
        if place is not None and place not in place_ids:
            raise CorrectionsError(f"correcciones.json: «{item['evento']}» apunta a un lugar que no existe: «{place}»")
        if item["evento"] in out:
            raise CorrectionsError(f"correcciones.json: evento repetido: «{item['evento']}»")
        out[item["evento"]] = PlaceCorrection(item["evento"], place, str(item.get("titulo") or ""))
    return out


def load_corrections(path: Path, place_ids: set[str]) -> dict[str, PlaceCorrection] | None:
    """None si no hay fichero (no pasa nada); si lo hay, validado contra los ids de lugares.json."""
    if not path.exists():
        return None
    return parse_corrections(path.read_text(encoding="utf-8"), place_ids)
