"""Lugar y hora de eventos de KulturKlik sin lugar, a partir de la capa Eventos de GeoBilbao (SPECS §2.4, §4.5).

La capa (WFS `OyS_UsoEspacioPublico:Eventos`) son las autorizaciones de uso del espacio
público: no es una agenda. Solo se usa para ubicar eventos de KulturKlik que llegan sin
lugar, y solo con una coincidencia exigente:

- mismo día: algún día del evento cae dentro del intervalo del permiso (en hora de Madrid);
- hora compatible: si el evento tiene hora de inicio, cae dentro del intervalo del permiso;
- título: al menos dos palabras significativas en común (sin mayúsculas ni acentos; una
  palabra que empieza por otra cuenta, por las declinaciones: «berria» ~ «berriaren»).

Si todas las coincidencias son del mismo espacio, el evento toma ese espacio como lugar y el
centroide del polígono como coordenadas. Si son de espacios distintos en momentos distintos,
es de «Varios lugares». Si coinciden espacios distintos a la vez, es ambiguo y se queda sin
ubicación. Un permiso que ya explica un evento con lugar conocido (mismo nombre o a menos de
MAX_EXPLAINED_M) no se usa para otro.

De la capa solo se publican el lugar, las coordenadas y la hora. Nunca la entidad
solicitante, el expediente ni ningún otro campo: ni siquiera se leen.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from normalize import fold
from sources import SourceError

TZ = ZoneInfo("Europe/Madrid")
URL = ("https://www.geobilbao.eus/geobilbao/Main?gsservice=ls&gsrequest=WFS&idservice=OyS_UsoEspacioPublico"
       "&service=WFS&version=2.0.0&request=GetFeature&typeNames=OyS_UsoEspacioPublico:Eventos"
       "&outputFormat=application/json&srsName=EPSG:4326")

MIN_SHARED_WORDS = 2
MIN_WORD_LEN = 4
MIN_PREFIX_LEN = 5       # «iturfes» ~ «iturfest», «berria» ~ «berriaren»
EARLY_TOLERANCE = timedelta(minutes=30)  # el evento puede empezar un poco antes que el permiso
MAX_HOURS_FOR_TIME = 6   # solo se toma la hora de un permiso corto: los largos incluyen montaje o son de varios días
MAX_EXPLAINED_M = 250
MAX_EVENT_DAYS = 7       # solo eventos cortos: en uno de meses, «mismo día» no distingue nada

# Palabras que no distinguen un acto de otro
STOPWORDS = frozenset(fold(w) for w in """
    2025 2026 2027 2028 bilbao bilbon bilboko bilbo navidad gabonak gabon gabonetako programa egitaraua
    concierto conciertos kontzertua kontzertuak para desde hasta este esta como entre sobre
    plaza calle espacio polivalente evento eventos ekitaldia municipal udal temporada denboraldia
""".split())

_PREFIXES = ("espacio polivalente ", "direccion postal: ")
_LOWER_WORDS = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "a"}


@dataclass(frozen=True)
class Permit:
    """Lo que se lee de cada registro de la capa: nada más."""
    nombre: str
    lugar: str
    coords: tuple[float, float]  # (lat, lon), centroide del polígono
    inicio: datetime             # hora de Madrid
    fin: datetime


# --- Lectura de la capa -----------------------------------------------------------

def _ring_centroid(ring: list) -> tuple[float, float, float]:
    """(área con signo, x, y) de un anillo (lon, lat), por la fórmula del polígono."""
    area = cx = cy = 0.0
    for (x0, y0, *_), (x1, y1, *_) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area /= 2
    if abs(area) < 1e-14:  # degenerado: media de los vértices
        return 0.0, sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    return area, cx / (6 * area), cy / (6 * area)


def centroid(geometry: dict | None) -> tuple[float, float] | None:
    """Centroide (lat, lon) de un Polygon o MultiPolygon GeoJSON, ponderado por área (anillos exteriores)."""
    if not isinstance(geometry, dict):
        return None
    kind, coords = geometry.get("type"), geometry.get("coordinates")
    polygons = [coords] if kind == "Polygon" else coords if kind == "MultiPolygon" else None
    if not polygons:
        return None
    parts = [_ring_centroid(poly[0]) for poly in polygons if poly and len(poly[0]) >= 3]
    total = sum(abs(a) for a, _, _ in parts)
    if not parts:
        return None
    if total == 0:
        x, y = sum(p[1] for p in parts) / len(parts), sum(p[2] for p in parts) / len(parts)
    else:
        x, y = sum(abs(a) * px for a, px, _ in parts) / total, sum(abs(a) * py for a, _, py in parts) / total
    return round(y, 5), round(x, 5)


def place_name(emplazamiento: str) -> str:
    """«Espacio polivalente MUELLE CAMPA DE LOS INGLESES» → «Muelle Campa de los Ingleses»."""
    text = emplazamiento.strip()
    for prefix in _PREFIXES:
        if fold(text).startswith(prefix):
            text = text[len(prefix):].strip()
            break
    # Callejero: «OTERO BLAS DE, 42» → «BLAS DE OTERO, 42»; «EPALZA VIUDA DE, 6» → «VIUDA DE EPALZA, 6»
    street, sep, number = text.partition(",")
    parts = street.split()
    if len(parts) == 3 and parts[2].lower() == "de":
        text = f"{parts[1]} de {parts[0]}{sep}{number}"
    words = text.lower().split()
    return " ".join(w if i and w.strip(",.") in _LOWER_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words))


def _local(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(TZ)
    except ValueError:
        return None


def parse_permits(raw: bytes, in_area=lambda lat, lon: True) -> list[Permit]:
    """Registros útiles de la respuesta del WFS: con nombre, lugar, polígono y fechas."""
    try:
        data = json.loads(raw.decode("utf-8"))
        features = data["features"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise SourceError(f"GeoJSON no válido: {exc}") from exc
    if not isinstance(features, list):
        raise SourceError("GeoJSON no válido: «features» no es una lista")
    permits = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties")
        if not isinstance(props, dict):
            props = {}
        name, place = props.get("Nombre"), props.get("Emplazamiento")
        start, end = _local(props.get("FechaInicioEvento")), _local(props.get("FechaFinEvento"))
        point = centroid(feature.get("geometry"))
        if not (isinstance(name, str) and isinstance(place, str) and place.strip() and start and end and point):
            continue
        if end < start or not in_area(*point):
            continue
        permits.append(Permit(name.strip(), place_name(place), point, start, end))
    return permits


# --- Coincidencias ----------------------------------------------------------------

def title_words(text: str | None) -> set[str]:
    words = re.findall(r"[a-z0-9ñ]+", fold(text or ""))
    return {w for w in words if len(w) >= MIN_WORD_LEN and w not in STOPWORDS}


def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= MIN_PREFIX_LEN and long_.startswith(short)


def shared_words(a: set[str], b: set[str]) -> int:
    return sum(1 for w in a if any(_same_word(w, v) for v in b))


def _event_words(event: dict) -> set[str]:
    return set().union(*(title_words(t) for t in (event.get("titulo") or {}).values()))


def _hhmm(value: str | None) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", value or "")
    return (int(m[1]), int(m[2])) if m else None


def compatible(event: dict, permit: Permit) -> bool:
    """Mismo día y hora compatible."""
    first, last = date.fromisoformat(event["inicio"]), date.fromisoformat(event["fin"])
    lo, hi = max(first, permit.inicio.date()), min(last, permit.fin.date())
    if lo > hi:
        return False
    hm = _hhmm(event.get("hora_inicio"))
    if hm is None:
        return True
    day = lo
    while day <= hi:  # algún día común en el que la hora caiga dentro del permiso
        moment = datetime(day.year, day.month, day.day, *hm, tzinfo=TZ)
        if permit.inicio - EARLY_TOLERANCE <= moment <= permit.fin:
            return True
        day += timedelta(days=1)
    return False


def matches(event: dict, permit: Permit, words: set[str] | None = None) -> bool:
    words = _event_words(event) if words is None else words
    # Se cuentan las palabras del permiso: «Atxuri» y «Atxuriko» (ES y EU del evento) son una sola
    return shared_words(title_words(permit.nombre), words) >= MIN_SHARED_WORDS and compatible(event, permit)


def _distance_m(a, b) -> float:
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[0] - b[0]) * 111_320, (a[1] - b[1]) * 111_320 * math.cos(lat))


def _explains(event: dict, permit: Permit) -> bool:
    """El permiso corresponde al lugar que el evento ya tiene (por nombre o por cercanía)."""
    names = [fold(v) for v in (event.get("lugar") or {}).values() if v]
    target = fold(permit.lugar)
    if any(n and (n in target or target in n) for n in names):
        return True
    return bool(event.get("coords")) and _distance_m(event["coords"], permit.coords) <= MAX_EXPLAINED_M


def eligible(event: dict) -> bool:
    """Eventos cortos: 7 días naturales o menos (fin − inicio < MAX_EVENT_DAYS)."""
    span = date.fromisoformat(event["fin"]) - date.fromisoformat(event["inicio"])
    return span.days < MAX_EVENT_DAYS


@dataclass
class Result:
    lugar: str | None = None
    coords: tuple[float, float] | None = None
    varios: bool = False
    ambiguo: bool = False
    hora: tuple[str, str] | None = None


def _overlap(a: Permit, b: Permit) -> bool:
    return a.inicio < b.fin and b.inicio < a.fin


def locate(event: dict, permits: list[Permit], others: list[dict]) -> Result | None:
    """Coincidencia de un evento sin lugar. None si no hay ninguna."""
    words = _event_words(event)
    found = [p for p in permits if matches(event, p, words)]
    # Fuera los permisos que ya explica otro evento con lugar conocido
    found = [p for p in found if not any(_explains(o, p) and matches(o, p) for o in others)]
    if not found:
        return None
    places = {p.lugar for p in found}
    if len(places) > 1:
        clash = any(_overlap(a, b) for a in found for b in found if a.lugar != b.lugar)
        return Result(ambiguo=True) if clash else Result(varios=True)
    permit = found[0]
    result = Result(lugar=permit.lugar, coords=permit.coords)
    single_day = event["inicio"] == event["fin"]
    starts = {(p.inicio, p.fin) for p in found if p.inicio.date().isoformat() == event["inicio"]}
    if (single_day and not event.get("hora_inicio") and len(starts) == 1):
        start, end = next(iter(starts))
        if end - start <= timedelta(hours=MAX_HOURS_FOR_TIME):
            result.hora = (start.strftime("%H:%M"), end.strftime("%H:%M"))
    return result
