"""Lectura de los feeds del Ayuntamiento, desde una URL o un fichero local (SPECS §2, §4.2)."""

from __future__ import annotations

import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

USER_AGENT = "AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)"
TIMEOUT_S = 30
RETRY_WAITS_S = (5, 15)  # una petición + 2 reintentos

XML_FIELDS = (
    "tipo", "titulo", "direccion", "lugar", "organiza", "fechaDesde", "fechaHasta",
    "hora", "programa", "id", "observaciones", "info", "parametros",
)
EVENT_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")

FEED_BASE = "https://www.bilbao.eus/cs/Satellite"
MUNICIPAL_SOURCES = {
    "es": f"{FEED_BASE}?c=Page&pageid=3000094681&idioma=es&pagename=Bilbaonet/Page/OD_obtenerAgendaMunicipal&formato=XML",
    "eu": f"{FEED_BASE}?c=Page&pageid=3000094681&idioma=eu&pagename=Bilbaonet/Page/OD_obtenerAgendaMunicipal&formato=XML",
    "json": f"{FEED_BASE}?c=Page&cid=1272990237857&pageid=1272990237857&idioma=es&pagename=Bilbaonet/Page/BIO_ListadoEventosAppInfoBilbao&todos=si",
    "json_eu": f"{FEED_BASE}?c=Page&cid=1272990237857&pageid=1272990237857&idioma=eu&pagename=Bilbaonet/Page/BIO_ListadoEventosAppInfoBilbao&todos=si",
}
# Los ficheros municipales en bruto que sube el Mac a data/ayuntamiento/ (SPECS §4.6)
MUNICIPAL_FILES = {
    "es": "agenda_es.xml",
    "eu": "agenda_eu.xml",
    "json": "eventos_es.json",
    "json_eu": "eventos_eu.json",
}
DOWNLOAD_INFO = "descarga.json"  # {"descargado": "AAAA-MM-DDTHH:MM:SS+01:00"}


def valid_event_id(value: object) -> bool:
    """ID seguro como clave y como nombre de ficha: ^[A-Za-z0-9_-]{1,64}$."""
    return isinstance(value, str) and EVENT_ID_RE.fullmatch(value) is not None


class SourceError(Exception):
    """El feed no se ha podido descargar o interpretar."""


def read_source(location: str, *, sleep=time.sleep, user_agent: str | None = USER_AGENT) -> bytes:
    """Lee una URL (con reintentos) o un fichero local y devuelve los bytes.

    Con user_agent=None la petición va sin esa cabecera y urllib pone la suya.
    """
    if not re.match(r"^https?://", location, re.IGNORECASE):
        try:
            return Path(location).read_bytes()
        except OSError as exc:
            raise SourceError(f"No se puede leer {location}: {exc}") from exc

    headers = {"User-Agent": user_agent} if user_agent is not None else {}
    request = urllib.request.Request(location, headers=headers)
    last_error: Exception | None = None
    for attempt in range(len(RETRY_WAITS_S) + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 — cualquier fallo de red cuenta como intento
            last_error = exc
            if attempt < len(RETRY_WAITS_S):
                sleep(RETRY_WAITS_S[attempt])
    raise SourceError(f"No se puede descargar {location}: {last_error}")


def download_moment(folder: Path) -> datetime:
    """Fecha y hora (con zona) de la descarga de los ficheros municipales, de descarga.json."""
    try:
        info = json.loads((folder / DOWNLOAD_INFO).read_text(encoding="utf-8"))
        moment = datetime.fromisoformat(info["descargado"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SourceError(f"No se puede leer {folder / DOWNLOAD_INFO}: {exc}") from exc
    if moment.tzinfo is None:
        raise SourceError(f"{folder / DOWNLOAD_INFO}: «descargado» no lleva zona horaria")
    return moment


def _decode(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace")
    # El feed puede traer BOM o líneas en blanco antes de <?xml
    return text.lstrip("﻿ \t\r\n")


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def parse_xml_events(raw: bytes, stats: dict[str, int] | None = None) -> list[dict]:
    """Convierte el XML en diccionarios planos, omitiendo y contando IDs no seguros."""
    text = _decode(raw)
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError:
        try:
            root = ET.fromstring(_CONTROL_CHARS_RE.sub(" ", text).encode("utf-8"))
        except ET.ParseError as exc:
            raise SourceError(f"XML no válido: {exc}") from exc

    events = []
    for node in root.iter("evento"):
        event = {field: (node.findtext(field) or "") for field in XML_FIELDS}
        event["leyenda_tipo"] = node.findtext("leyenda/tipo") or ""
        event["leyenda_idioma"] = node.findtext("leyenda/idioma") or ""
        event["distritos"] = [d.text or "" for d in node.iter("distrito")]
        if not valid_event_id(event["id"]):
            if stats is not None:
                stats["no_validos"] = stats.get("no_validos", 0) + 1
            continue
        events.append(event)
    return events


def parse_json_extras(raw: bytes) -> dict[str, dict[str, str]]:
    """Título y observaciones del JSON, por id.

    No se usan directamente: el JSON tiene un error de «arrastre» en las
    observaciones. Solo sirven para recuperar el formato (saltos de línea del
    título, HTML de las observaciones) cuando su texto coincide con el del XML.
    """
    try:
        data = json.loads(_decode(raw), strict=False)
    except json.JSONDecodeError as exc:
        raise SourceError(f"JSON no válido: {exc}") from exc
    if not isinstance(data, list):
        raise SourceError("JSON inesperado: no es una lista")
    extras: dict[str, dict[str, str]] = {}
    for item in data:
        if isinstance(item, dict) and item.get("id"):
            extras[str(item["id"])] = {
                "titulo": item.get("titulo") if isinstance(item.get("titulo"), str) else "",
                "observaciones": item.get("observaciones") if isinstance(item.get("observaciones"), str) else "",
            }
    return extras
