"""Del enlace de compartir de un mapa a un punto (SPECS §4.4, cola de lugares; §12, 15-12-2026).

De Google y de Apple solo se toman el punto y, como pista, el nombre (y de Apple, la dirección como
pista si OSM no da otra). Nada de fotos, reseñas, horarios ni textos.

Los enlaces cortos se siguen leyendo solo la cabecera `Location` de cada salto, sin descargar
páginas (así no se pasa por la página de consentimiento de Google), como mucho MAX_HOPS saltos y
siempre dentro de los hosts permitidos.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

USER_AGENT = "AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)"
TIMEOUT_S = 20
MAX_HOPS = 5

GOOGLE_HOSTS = {"www.google.com", "google.com", "www.google.es", "google.es"}
SHORT_HOSTS = {"maps.app.goo.gl", "goo.gl"}
APPLE_HOSTS = {"maps.apple", "maps.apple.com"}
OSM_HOSTS = {"www.openstreetmap.org", "openstreetmap.org"}
ALLOWED_HOSTS = GOOGLE_HOSTS | SHORT_HOSTS | APPLE_HOSTS | OSM_HOSTS
# Si Google manda a su página de consentimiento, el destino va en `continue` y no se pide.
CONSENT_HOST = "consent.google.com"

PIN_RE = re.compile(r"!3d(-?\d{1,3}\.\d+)!4d(-?\d{1,3}\.\d+)")
CENTER_RE = re.compile(r"/@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)")
PAIR_RE = re.compile(r"^\s*(-?\d{1,3}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)\s*$")
PLACE_RE = re.compile(r"/maps/place/([^/@?#]+)")
OSM_OBJECT_RE = re.compile(r"^/(node|way|relation)/(\d+)/?$")


class LinkError(ValueError):
    """Enlace que no se puede usar: la incidencia se queda abierta."""


@dataclass(frozen=True)
class MapPoint:
    lat: float | None
    lon: float | None
    nombre: str | None = None        # pista
    direccion: str | None = None     # pista (Apple)
    osm: str | None = None           # «node/123» si el enlace es de un objeto de OSM
    proveedor: str = ""              # google | apple | osm
    exacto: bool = True              # False: centro del mapa (@lat,lon), no el pin


def host_of(url: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise LinkError(f"enlace mal formado: {url[:80]}") from exc
    if parsed.scheme not in ("https", "http"):
        raise LinkError(f"el enlace no es http(s): {url[:80]}")
    return (parsed.hostname or "").lower()


def check_host(url: str) -> str:
    host = host_of(url)
    if host not in ALLOWED_HOSTS:
        raise LinkError(f"host no permitido: {host or '—'}")
    if host in GOOGLE_HOSTS and not urllib.parse.urlsplit(url).path.startswith("/maps"):
        raise LinkError(f"enlace de Google que no es de Maps: {url[:80]}")
    return host


def needs_resolving(url: str) -> bool:
    host = check_host(url)
    return host in SHORT_HOSTS or (host in APPLE_HOSTS and urllib.parse.urlsplit(url).path.startswith("/p/"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def fetch_location(url: str) -> str | None:
    """Pide la URL sin seguir redirecciones y devuelve su `Location` (o None si no redirige).
    No lee el cuerpo de la respuesta."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=TIMEOUT_S):
            return None
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            return exc.headers.get("Location")
        raise LinkError(f"{host_of(url)} responde {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise LinkError(f"sin respuesta de {host_of(url)}: {exc}") from exc


def resolve(url: str, fetch: Callable[[str], str | None] = fetch_location) -> tuple[str, list[str]]:
    """URL final de un enlace corto y los saltos seguidos. Lanza LinkError."""
    hops = [url]
    current = url
    while needs_resolving(current):
        if len(hops) > MAX_HOPS:
            raise LinkError(f"más de {MAX_HOPS} redirecciones")
        location = fetch(current)
        if not location:
            raise LinkError(f"{host_of(current)} no redirige (¿página con JavaScript?)")
        location = urllib.parse.urljoin(current, location)
        if host_of(location) == CONSENT_HOST:
            target = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query).get("continue", [""])[0]
            if not target:
                raise LinkError("página de consentimiento de Google sin destino")
            location = target
        check_host(location)
        hops.append(location)
        current = location
    return current, hops


def _number_pair(lat: str, lon: str) -> tuple[float, float]:
    return float(lat), float(lon)


def _pair(value: str | None) -> tuple[float, float] | None:
    match = PAIR_RE.match(value or "")
    return _number_pair(*match.groups()) if match else None


def _clean_name(value: str | None) -> str | None:
    if not value:
        return None
    text = re.sub(r"\s+", " ", urllib.parse.unquote_plus(value)).strip()
    return text[:120] or None


def point_from_url(url: str) -> MapPoint:
    """Punto de una URL ya resuelta. Orden: pin (!3d!4d) > q/ll/coordinate > centro (@lat,lon);
    en OSM, mlat/mlon o un objeto (node/way/relation). Lanza LinkError si no hay punto."""
    host = check_host(url)
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qs(parts.query)
    first = lambda key: (query.get(key) or [None])[0]  # noqa: E731
    if host in GOOGLE_HOSTS:
        place = PLACE_RE.search(parts.path)
        name = _clean_name(place.group(1)) if place else None
        pin = PIN_RE.search(url)
        if pin:
            return MapPoint(*_number_pair(*pin.groups()), nombre=name, proveedor="google")
        for key in ("q", "ll", "query"):
            pair = _pair(first(key))
            if pair:
                return MapPoint(*pair, nombre=name, proveedor="google")
        center = CENTER_RE.search(parts.path)
        if center:
            return MapPoint(*_number_pair(*center.groups()), nombre=name, proveedor="google", exacto=False)
        raise LinkError("el enlace de Google no trae coordenadas")
    if host in APPLE_HOSTS:
        name, address = _clean_name(first("name")), _clean_name(first("address"))
        for key in ("coordinate", "ll", "q", "sll"):
            pair = _pair(first(key))
            if pair:
                return MapPoint(*pair, nombre=name, direccion=address, proveedor="apple")
        raise LinkError("el enlace de Apple no trae coordenadas")
    if host in OSM_HOSTS:
        mlat, mlon = first("mlat"), first("mlon")
        if mlat and mlon:
            try:
                return MapPoint(float(mlat), float(mlon), proveedor="osm")
            except ValueError as exc:
                raise LinkError("mlat/mlon no son números") from exc
        obj = OSM_OBJECT_RE.match(parts.path)
        if obj:
            return MapPoint(None, None, osm=f"{obj.group(1)}/{obj.group(2)}", proveedor="osm")
        raise LinkError("el enlace de OpenStreetMap no marca un punto ni un objeto")
    raise LinkError(f"enlace que no es de un lugar ({host})")
