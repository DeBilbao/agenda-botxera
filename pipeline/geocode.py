"""Geocodificación de lugares (SPECS §4.5).

Orden de búsqueda: data/lugares.json (curado) → data/geocache.json → Nominatim.

Política de uso de Nominatim: como máximo 1 petición por segundo, User-Agent
del proyecto sin datos personales, todas las respuestas (también las vacías)
se guardan en caché y nunca se repite una consulta que ya está en ella.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sources import USER_AGENT

# Recuadro de Bilbao: (lat_min, lat_max, lon_min, lon_max)
BILBAO_BBOX = (43.21, 43.30, -3.02, -2.87)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
MIN_INTERVAL_S = 1.1
MAX_REQUESTS_PER_RUN = 30
TIMEOUT_S = 20

Coords = list[float]


def place_key(text: str | None) -> str:
    """Clave de comparación: minúsculas, sin acentos ni signos, espacios simples."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9ñ]+", " ", text).split())


def in_bilbao(lat: float, lon: float) -> bool:
    lat_min, lat_max, lon_min, lon_max = BILBAO_BBOX
    return lat_min <= lat <= lat_max and lon_min <= lon <= lon_max


def _valid_coords(coords) -> bool:
    try:
        return coords is None or (isinstance(coords, list) and len(coords) == 2 and in_bilbao(*coords))
    except TypeError:
        return False


def load_places(path: Path) -> dict[str, dict]:
    """Índice alias → lugar a partir de lugares.json, incluido nombre_eu."""
    data = json.loads(path.read_text(encoding="utf-8"))
    places = data.get("lugares") if isinstance(data, dict) else None
    if not isinstance(places, list):
        raise ValueError("lugares.json: «lugares» debe ser una lista")
    index: dict[str, dict] = {}
    for place in places:
        if not isinstance(place, dict):
            raise ValueError("lugares.json: cada lugar debe ser un objeto")
        coords = place.get("coords")
        if not _valid_coords(coords):
            raise ValueError(f"lugares.json: coordenadas no válidas en «{place.get('id')}»")
        aliases = place.get("alias", [])
        if not isinstance(aliases, list):
            raise ValueError(f"lugares.json: «alias» debe ser una lista en «{place.get('id')}»")
        names = [place.get("nombre"), place.get("nombre_eu"), *aliases]
        if any(name is not None and not isinstance(name, str) for name in names):
            raise ValueError(f"lugares.json: nombre o alias no válido en «{place.get('id')}»")
        for alias in names:
            key = place_key(alias)
            if key:
                index[key] = place
    return index


def load_cache(path: Path) -> dict[str, dict]:
    """Consultas de geocache.json; un fichero ausente equivale a una caché vacía."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    queries = data.get("consultas") if isinstance(data, dict) else None
    if not isinstance(queries, dict):
        raise ValueError("geocache.json: «consultas» debe ser un objeto")
    for key, entry in queries.items():
        if not isinstance(key, str) or not isinstance(entry, dict) or "coords" not in entry:
            raise ValueError(f"geocache.json: entrada no válida: «{key}»")
        coords = entry["coords"]
        if not _valid_coords(coords):
            raise ValueError(f"geocache.json: coordenadas no válidas en «{key}»")
    return queries


def _texts(event: dict, name: str) -> list[str]:
    value = event.get(name) or {}
    return [v for v in (value.get("es"), value.get("eu")) if v]


def find_place(event: dict, index: dict[str, dict]) -> dict | None:
    """Busca el lugar curado por dirección y, si no, por nombre del lugar (ES y EU)."""
    for text in _texts(event, "direccion") + _texts(event, "lugar"):
        place = index.get(place_key(text))
        if place:
            return place
    return None


def places_in_text(texts: list[str], index: dict[str, dict]) -> list[dict]:
    """Lugares curados cuyo nombre o alias aparece, como palabras completas, en los textos.

    Si un alias cae dentro de otro más largo («Arriaga» dentro de «Conservatorio … de
    Arriaga»), solo cuenta el largo.
    """
    found: list[dict] = []
    for text in texts:
        key = place_key(text)
        if not key:
            continue
        hits: list[tuple[int, int, dict]] = []
        for alias, place in index.items():
            for match in re.finditer(rf"(?<![a-z0-9ñ]){re.escape(alias)}(?![a-z0-9ñ])", key):
                hits.append((match.start(), match.end(), place))
        for start, end, place in hits:
            inside_longer = any(s <= start and end <= e and e - s > end - start for s, e, _ in hits)
            if not inside_longer and all(place is not other for other in found):
                found.append(place)
    return found


def deduce_place(texts: list[str], index: dict[str, dict]) -> dict | None:
    """El lugar del evento si los textos nombran exactamente uno; si nombran varios o
    ninguno, None. Mejor sin ubicación que en el sitio equivocado.

    Un lugar con "deducir": false (el Ayuntamiento, que suele salir como organizador)
    cuenta al ver si hay varios, pero nunca se elige.
    """
    found = places_in_text(texts, index)
    if len(found) == 1 and found[0].get("deducir") is not False:
        return found[0]
    return None


_POSTCODE_RE = re.compile(r"\b(48\d{3})\b")
# «Muelle Merced de la 1 48003 Bilbao» → «Muelle de la Merced 1, 48003 Bilbao»
_MUNICIPAL_RE = re.compile(
    r"^(?P<type>\S+)\s+(?P<name>.+?)\s+(?P<particle>de la|de las|de los|del|de)\s+(?P<num>\d+\w?)\s+(?P<cp>48\d{3})\s+Bilbao$",
    re.IGNORECASE,
)


def address_queries(address: str) -> list[str]:
    """Variantes de búsqueda de una dirección municipal, empezando por la que lleva el CP."""
    address = " ".join(address.split())
    queries = [address if "bilbao" in address.lower() else f"{address}, Bilbao"]
    match = _MUNICIPAL_RE.match(address)
    if match:
        g = match.groupdict()
        queries.append(f"{g['type']} {g['particle']} {g['name']} {g['num']}, {g['cp']} Bilbao")
    return queries


def postcode_of(address: str) -> str | None:
    match = _POSTCODE_RE.search(address)
    return match.group(1) if match else None


def accept_result(result: dict, expected_postcode: str | None) -> Coords | None:
    """Valida un resultado de Nominatim: dentro de Bilbao y, si se conoce, con el mismo CP."""
    try:
        lat, lon = float(result["lat"]), float(result["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    if not in_bilbao(lat, lon):
        return None
    address = result.get("address")
    found_postcode = address.get("postcode") if isinstance(address, dict) else None
    if expected_postcode and found_postcode != expected_postcode:
        return None
    return [round(lat, 5), round(lon, 5)]


def nominatim_fetch(query: str) -> list[dict]:
    lat_min, lat_max, lon_min, lon_max = BILBAO_BBOX
    params = {
        "q": query, "format": "jsonv2", "addressdetails": 1, "limit": 1, "countrycodes": "es",
        "viewbox": f"{lon_min},{lat_max},{lon_max},{lat_min}", "bounded": 1,
    }
    request = urllib.request.Request(f"{NOMINATIM_URL}?{urllib.parse.urlencode(params)}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


@dataclass
class Geocoder:
    places: dict[str, dict]
    cache: dict[str, dict]
    offline: bool = False
    fetch: Callable[[str], list[dict]] = nominatim_fetch
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    today: str = ""
    max_requests: int = MAX_REQUESTS_PER_RUN
    requests: int = 0
    cache_changed: bool = False
    cache_broken: bool = False  # hay que preservar el fichero roto antes de sustituirlo
    unresolved: list[str] = field(default_factory=list)
    _last_request: float | None = None

    @classmethod
    def from_files(cls, places_path: Path, cache_path: Path, **kwargs) -> "Geocoder":
        return cls(places=load_places(places_path), cache=load_cache(cache_path), **kwargs)

    def save_cache(self, cache_path: Path) -> None:
        if not self.cache_changed:
            return
        if self.cache_broken and cache_path.exists():
            cache_path.replace(cache_path.with_name(f"{cache_path.name}.rota"))
        data = {
            "_info": "Caché automática de Nominatim (SPECS §4.5). La genera el pipeline; no la edites a mano: cura los lugares en lugares.json.",
            "consultas": dict(sorted(self.cache.items())),
        }
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _throttled_fetch(self, query: str) -> list[dict]:
        if self._last_request is not None:
            wait = MIN_INTERVAL_S - (self.clock() - self._last_request)
            if wait > 0:
                self.sleep(wait)
        try:
            return self.fetch(query)
        finally:
            self._last_request = self.clock()
            self.requests += 1

    def _from_nominatim(self, address: str) -> Coords | None:
        key = place_key(address)
        if key in self.cache:
            return self.cache[key]["coords"]
        if self.offline or self.requests >= self.max_requests:
            return None
        expected = postcode_of(address)
        coords = None
        for query in address_queries(address):
            if self.requests >= self.max_requests:
                return None  # sin completar: no se guarda en caché y se reintenta otro día
            try:
                results = self._throttled_fetch(query)
            except Exception:  # noqa: BLE001 — un fallo de red no debe romper la publicación
                return None
            coords = next((c for c in (accept_result(r, expected) for r in results) if c), None)
            if coords:
                break
        self.cache[key] = {"direccion": address, "coords": coords, "fecha": self.today}
        self.cache_changed = True
        return coords

    def locate(self, event: dict) -> tuple[Coords | None, str | None]:
        """Devuelve (coords, distrito) para un evento normalizado."""
        place = find_place(event, self.places)
        if place:
            coords = place.get("coords")
            district = place.get("distrito") if coords else None
            if coords is None:
                self.mark_unresolved(event)
            return coords, district or event.get("distrito")

        address = (event.get("direccion") or {}).get("es")
        coords = self._from_nominatim(address) if address else None
        if coords is None and (event.get("lugar") or event.get("direccion")):
            self.mark_unresolved(event)
        return coords, event.get("distrito")

    def mark_unresolved(self, event: dict) -> None:
        name = (event.get("lugar") or event.get("direccion") or {}).get("es")
        if name and name not in self.unresolved:
            self.unresolved.append(name)
