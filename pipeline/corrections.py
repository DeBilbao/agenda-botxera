"""Correcciones a mano por evento (SPECS §4.5): data/correcciones.json.

Dicen «este evento es en este lugar» cuando la fuente no lo dice (o lo dice mal), si un
evento es «Con niños» y si un evento no se debe destacar. Se emparejan por id exacto del evento
publicado y mandan sobre todo lo demás: alias, deducción, GeoBilbao, la regla automática de
`con_ninos` y la de «Destacado hoy».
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


@dataclass(frozen=True)
class KidsCorrection:
    evento: str
    con_ninos: bool
    titulo: str = ""


@dataclass(frozen=True)
class FeaturedCorrection:
    evento: str
    titulo: str = ""  # `destacado` solo admite false: quita un falso positivo de «Destacado hoy»


class Corrections(dict[str, PlaceCorrection]):
    """Correcciones de lugar (como un dict, por compatibilidad) y las de «Con niños» aparte."""

    def __init__(
        self,
        lugar: dict[str, PlaceCorrection] | None = None,
        con_ninos: dict[str, KidsCorrection] | None = None,
        destacado: dict[str, FeaturedCorrection] | None = None,
    ) -> None:
        super().__init__(lugar or {})
        self.lugar: dict[str, PlaceCorrection] = dict(self)
        self.con_ninos: dict[str, KidsCorrection] = dict(con_ninos or {})
        self.destacado: dict[str, FeaturedCorrection] = dict(destacado or {})


def parse_corrections(raw: str, place_ids: set[str]) -> Corrections:
    """Correcciones por id de evento: listas «lugar», «con_ninos» y «destacado».

    Falla con un id de lugar desconocido, un evento repetido dentro de una lista, un valor
    que no sea booleano en «con_ninos», un «destacado» que no sea false o un JSON mal formado.
    """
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

    kids_items = data.get("con_ninos", []) if isinstance(data, dict) else []
    if not isinstance(kids_items, list):
        raise CorrectionsError("correcciones.json: «con_ninos» debe ser una lista")
    kids: dict[str, KidsCorrection] = {}
    for item in kids_items:
        if not isinstance(item, dict) or not isinstance(item.get("evento"), str) or not item["evento"]:
            raise CorrectionsError(f"correcciones.json: entrada sin «evento»: {item!r}")
        if "con_ninos" not in item:
            raise CorrectionsError(f"correcciones.json: «{item['evento']}» sin «con_ninos» (true o false)")
        value = item["con_ninos"]
        if not isinstance(value, bool):
            raise CorrectionsError(f"correcciones.json: «{item['evento']}»: «con_ninos» debe ser true o false")
        if item["evento"] in kids:
            raise CorrectionsError(f"correcciones.json: evento repetido en «con_ninos»: «{item['evento']}»")
        kids[item["evento"]] = KidsCorrection(item["evento"], value, str(item.get("titulo") or ""))

    featured_items = data.get("destacado", []) if isinstance(data, dict) else []
    if not isinstance(featured_items, list):
        raise CorrectionsError("correcciones.json: «destacado» debe ser una lista")
    featured: dict[str, FeaturedCorrection] = {}
    for item in featured_items:
        if not isinstance(item, dict) or not isinstance(item.get("evento"), str) or not item["evento"]:
            raise CorrectionsError(f"correcciones.json: entrada sin «evento»: {item!r}")
        if item.get("destacado", None) is not False:
            raise CorrectionsError(f"correcciones.json: «{item['evento']}»: «destacado» solo admite false")
        if item["evento"] in featured:
            raise CorrectionsError(f"correcciones.json: evento repetido en «destacado»: «{item['evento']}»")
        featured[item["evento"]] = FeaturedCorrection(item["evento"], str(item.get("titulo") or ""))
    return Corrections(out, kids, featured)


def load_corrections(path: Path, place_ids: set[str]) -> Corrections | None:
    """None si no hay fichero (no pasa nada); si lo hay, validado contra los ids de lugares.json."""
    if not path.exists():
        return None
    return parse_corrections(path.read_text(encoding="utf-8"), place_ids)
