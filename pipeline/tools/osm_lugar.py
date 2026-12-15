"""Completa un lugar de la cola con OpenStreetMap (Nominatim), desde el Mac (SPECS §4.4, §12).

Una búsqueda por nombre limitada a un recuadro de ~150 m alrededor del punto (`extratags`,
`namedetails`). Si hay un objeto con un nombre parecido a menos de MATCH_M, de él salen la
dirección, el objeto (`osm`), la distancia, el nombre en euskera, la web, el QID de Wikidata, el
horario (solo si viene en el formato simple), el teléfono, la cocina (solo valores de CUISINES), la
terraza y la accesibilidad. Si no, se queda el punto de la persona y la dirección de la búsqueda
inversa. Si la dirección no trae número, una búsqueda inversa más, de direcciones (`layer=address`),
da el del portal solo si es de la misma calle y está a PORTAL_M como mucho: mejor sin número que con
uno equivocado. Con caché, 1 petición por segundo y un tope por ejecución.
"""

from __future__ import annotations

import json
import math
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

USER_AGENT = "AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)"
BASE = "https://nominatim.openstreetmap.org"
TIMEOUT_S = 30
MIN_INTERVAL_S = 1.1
MAX_REQUESTS_PER_RUN = 30
BOX_M = 150          # medio lado del recuadro de búsqueda
MATCH_M = 100        # distancia máxima al objeto de OSM
PORTAL_M = 25        # distancia máxima al portal cuyo número se toma
# Cocinas de OSM (`cuisine`) que la web sabe nombrar (plan.cuisine.<valor> en site/i18n/); las demás se omiten.
CUISINES = ("pintxos", "tapas", "basque", "spanish", "regional", "seafood", "steak_house", "burger", "pizza",
            "italian", "japanese", "vegetarian", "vegan")
CUISINE_ALIASES = {"pinchos": "pintxos", "fish": "seafood", "steak": "steak_house"}
QID_RE = re.compile(r"^Q[1-9]\d*$")

# Palabras que no distinguen un local de otro al comparar nombres.
GENERIC = {"bar", "taberna", "tasca", "restaurante", "jatetxea", "cafe", "cafeteria", "kafetegia", "pub",
           "cerveceria", "the", "el", "la", "los", "las", "de", "del", "y", "eta", "bilbao", "bilbo",
           "sociedad", "limitada", "sl", "s", "l"}

Point = tuple[float, float]


class OsmError(Exception):
    """Fallo de red o tope de peticiones: la incidencia se queda abierta y se reintenta."""


def haversine_m(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def name_tokens(text: str | None) -> set[str]:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z0-9]+", plain) if w not in GENERIC}


def similar(a: str | None, b: str | None) -> bool:
    """Nombres parecidos: comparten alguna palabra que no sea genérica («Bar Mugi» ~ «Mugi»)."""
    return bool(name_tokens(a) & name_tokens(b))


# Horario de OSM en formato simple: «Mo-Fr 09:00-14:00,17:00-20:00; Sa 10:00-14:00; Su off».
_DAY = r"(?:Mo|Tu|We|Th|Fr|Sa|Su)"
_DAYS = rf"{_DAY}(?:-{_DAY})?(?:,{_DAY}(?:-{_DAY})?)*"
_SPAN = r"(?:[01]\d|2[0-4]):[0-5]\d-(?:[01]\d|2[0-9]):[0-5]\d"
_RULE = re.compile(rf"^{_DAYS} (?:{_SPAN}(?:,{_SPAN})*|off)$")


def simple_hours(value: str | None) -> str | None:
    """El horario si es simple (días y horas); si no, None (la web lo omite)."""
    if not value:
        return None
    rules = [r.strip() for r in value.strip().rstrip(";").split(";")]
    return "; ".join(rules) if rules and all(_RULE.match(r) for r in rules) else None


def road_of(result: dict) -> str | None:
    address = result.get("address") or {}
    return address.get("road") or address.get("pedestrian") or address.get("square") or None


def address_of(result: dict) -> str | None:
    road = road_of(result)
    if not road:
        return None
    number = (result.get("address") or {}).get("house_number")
    return f"{road}, {number}" if number else road


ROAD_WORDS = {"calle", "kalea", "kale", "c", "de", "del", "la", "el", "los", "las"}


def same_road(a: str | None, b: str | None) -> bool:
    """La misma calle, sin tildes ni «Calle»/«kalea» («Calle Licenciado Poza» = «Licenciado Poza kalea»)."""
    def words(text):
        plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
        return {w for w in re.findall(r"[a-z0-9]+", plain) if w not in ROAD_WORDS}
    return bool(words(a)) and words(a) == words(b)


def portal_number(road: str | None, point: Point, result: dict) -> str | None:
    """El número del portal de la búsqueda inversa de direcciones, si es de la misma calle y está cerca."""
    number = (result.get("address") or {}).get("house_number")
    try:
        coords = (float(result["lat"]), float(result["lon"]))
    except (KeyError, TypeError, ValueError):
        return None
    if number and same_road(road, road_of(result)) and haversine_m(point, coords) <= PORTAL_M:
        return str(number).strip()
    return None


def spanish_phone(value: str | None) -> str | None:
    """El primer teléfono español, como «+34 944 123 456»; si no lo es, None."""
    for part in re.split(r"[;,]", value or ""):
        digits = re.sub(r"[\s().-]", "", part)
        digits = re.sub(r"^(?:\+34|0034)", "", digits)
        if re.fullmatch(r"[6789]\d{8}", digits):
            return f"+34 {digits[:3]} {digits[3:6]} {digits[6:]}"
    return None


def cuisines(value: str | None) -> list[str]:
    out = []
    for part in re.split(r"[;,]", value or ""):
        key = part.strip().lower().replace(" ", "_")
        key = CUISINE_ALIASES.get(key, key)
        if key in CUISINES and key not in out:
            out.append(key)
    return out


def osm_ref(result: dict) -> str | None:
    kind, oid = result.get("osm_type"), result.get("osm_id")
    return f"{kind}/{oid}" if kind in ("node", "way", "relation") and oid else None


@dataclass
class OsmPlace:
    coords: Point
    coords_origen: str                 # osm:<tipo>/<id> | usuario:enlace-mapa
    direccion: str | None
    nombre: str | None = None
    nombre_eu: str | None = None
    osm: str | None = None
    osm_distancia_m: int | None = None
    web: str | None = None
    qid: str | None = None
    horario: str | None = None
    telefono: str | None = None
    cocina: list[str] = field(default_factory=list)
    terraza: bool = False
    accesible: str | None = None       # si | parcial
    calle: str | None = None
    direccion_origen: str | None = None  # osm | osm-portal-cercano


def from_match(result: dict, point: Point) -> OsmPlace:
    coords = (round(float(result["lat"]), 6), round(float(result["lon"]), 6))
    tags = result.get("extratags") or {}
    names = result.get("namedetails") or {}
    web = tags.get("website") or tags.get("contact:website")
    qid = tags.get("wikidata")
    ref = osm_ref(result)
    return OsmPlace(
        coords=coords, coords_origen=f"osm:{ref}", direccion=address_of(result),
        nombre=names.get("name:es") or names.get("name") or result.get("name") or None,
        nombre_eu=names.get("name:eu") or None, osm=ref, osm_distancia_m=round(haversine_m(point, coords)),
        web=web if web and web.startswith("https://") else None,
        qid=qid if qid and QID_RE.match(qid) else None, horario=simple_hours(tags.get("opening_hours")),
        telefono=spanish_phone(tags.get("phone") or tags.get("contact:phone")), cocina=cuisines(tags.get("cuisine")),
        terraza=tags.get("outdoor_seating") == "yes",
        accesible={"yes": "si", "limited": "parcial"}.get(tags.get("wheelchair") or ""),
        calle=road_of(result), direccion_origen="osm" if address_of(result) else None)


def pick_match(results: list[dict], hints: list[str], point: Point) -> dict | None:
    best = None
    for result in results:
        try:
            coords = (float(result["lat"]), float(result["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        gap = haversine_m(point, coords)
        names = [result.get("name"), *(result.get("namedetails") or {}).values()]
        if gap <= MATCH_M and any(similar(h, n) for h in hints for n in names if n):
            if best is None or gap < best[0]:
                best = (gap, result)
    return best[1] if best else None


def _fetch_json(url: str) -> object:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "es"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


@dataclass
class Nominatim:
    cache: dict = field(default_factory=dict)
    fetch: Callable[[str], object] = _fetch_json
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    max_requests: int = MAX_REQUESTS_PER_RUN
    requests: int = 0
    changed: bool = False
    _last: float | None = None

    @classmethod
    def from_file(cls, path: Path, **kwargs) -> "Nominatim":
        cache = {}
        if path.exists():
            cache = json.loads(path.read_text(encoding="utf-8")).get("consultas", {})
        return cls(cache=cache, **kwargs)

    def save(self, path: Path) -> None:
        if not self.changed:
            return
        data = {"_info": "Caché de Nominatim de la cola de lugares (pipeline/tools/cola_lugares.py). Automática: no la edites.",
                "consultas": dict(sorted(self.cache.items()))}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _get(self, endpoint: str, params: dict) -> object:
        key = f"{endpoint}?{urllib.parse.urlencode(sorted(params.items()))}"
        if key in self.cache:
            return self.cache[key]
        if self.requests >= self.max_requests:
            raise OsmError(f"tope de {self.max_requests} peticiones a Nominatim en esta pasada")
        if self._last is not None:
            wait = MIN_INTERVAL_S - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        try:
            data = self.fetch(f"{BASE}/{endpoint}?{urllib.parse.urlencode(params)}")
        except Exception as exc:  # noqa: BLE001 — cualquier fallo deja la incidencia abierta
            raise OsmError(f"Nominatim: {exc}") from exc
        finally:
            self._last = self.clock()
            self.requests += 1
        self.cache[key] = data
        self.changed = True
        return data

    def search(self, name: str, point: Point) -> list[dict]:
        dlat = BOX_M / 111_320
        dlon = BOX_M / (111_320 * math.cos(math.radians(point[0])))
        lat, lon = round(point[0], 5), round(point[1], 5)
        data = self._get("search", {
            "q": name, "format": "jsonv2", "addressdetails": 1, "extratags": 1, "namedetails": 1, "limit": 5,
            "viewbox": f"{lon - dlon:.5f},{lat + dlat:.5f},{lon + dlon:.5f},{lat - dlat:.5f}", "bounded": 1})
        return data if isinstance(data, list) else []

    def reverse(self, point: Point) -> dict:
        data = self._get("reverse", {"lat": f"{point[0]:.6f}", "lon": f"{point[1]:.6f}", "format": "jsonv2",
                                     "zoom": 18, "addressdetails": 1})
        return data if isinstance(data, dict) else {}

    def portal(self, point: Point) -> dict:
        """Búsqueda inversa solo de direcciones: el portal más cercano al punto."""
        data = self._get("reverse", {"lat": f"{point[0]:.6f}", "lon": f"{point[1]:.6f}", "format": "jsonv2",
                                     "zoom": 18, "addressdetails": 1, "layer": "address"})
        return data if isinstance(data, dict) else {}

    def lookup(self, ref: str) -> dict | None:
        kind, oid = ref.split("/")
        data = self._get("lookup", {"osm_ids": f"{kind[0].upper()}{oid}", "format": "jsonv2", "addressdetails": 1,
                                    "extratags": 1, "namedetails": 1})
        return data[0] if isinstance(data, list) and data else None


def complete(nominatim: Nominatim, point: Point | None, hints: list[str], osm: str | None = None) -> OsmPlace:
    """Datos de OSM para el punto (o el objeto de OSM del enlace). Lanza OsmError."""
    return with_portal(nominatim, _complete(nominatim, point, hints, osm))


def _complete(nominatim: Nominatim, point: Point | None, hints: list[str], osm: str | None) -> OsmPlace:
    if osm:
        result = nominatim.lookup(osm)
        if not result:
            raise OsmError(f"OSM no tiene {osm}")
        place = from_match(result, (float(result["lat"]), float(result["lon"])))
        place.osm_distancia_m = 0
        return place
    hints = [h for h in hints if h]
    for hint in dict.fromkeys(hints):
        match = pick_match(nominatim.search(hint, point), hints, point)
        if match:
            return from_match(match, point)
    reverse = nominatim.reverse(point)
    return OsmPlace(coords=(round(point[0], 6), round(point[1], 6)), coords_origen="usuario:enlace-mapa",
                    direccion=address_of(reverse), calle=road_of(reverse),
                    direccion_origen="osm" if address_of(reverse) else None)


def with_portal(nominatim: Nominatim, place: OsmPlace) -> OsmPlace:
    """Si la dirección es solo la calle, el número del portal más cercano (misma calle, ≤ PORTAL_M)."""
    if not place.calle or place.direccion != place.calle:
        return place
    number = portal_number(place.calle, place.coords, nominatim.portal(place.coords))
    if number:
        place.direccion = f"{place.calle}, {number}"
        place.direccion_origen = "osm-portal-cercano"
    return place
