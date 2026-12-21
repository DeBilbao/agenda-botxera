"""Datos de Wikidata, Wikipedia y Wikimedia Commons para las fichas de los Imprescindibles (SPECS §2, §4.4).

Lo usa importar_imprescindibles.py --wikimedia, a mano y desde el Mac; la web no llama nunca a
Wikimedia. Las funciones puras (parseo, limpieza del autor, licencias, recorte del texto, medidas
de la foto) están separadas de las descargas, que hace Client: en serie, con una pausa entre
peticiones, maxlag=5 en las API y el User-Agent del proyecto (sin datos personales).

Mejor sin dato que con dato equivocado: el QID lo pone una persona; si las coordenadas de Wikidata
(P625) quedan a más de MAX_GAP_M de las nuestras, el lugar se queda sin ficha; si un artículo no
corresponde al QID, sin ese texto; si una foto no trae autor o una licencia libre conocida, sin foto.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Callable

USER_AGENT = "AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
SUMMARY_URL = "https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}"
LANGS = ("es", "eu")
BATCH = 50              # máximo de ids o títulos por petición en la API de MediaWiki
THUMB_WIDTH = 960       # tamaño estándar de Commons (pedir 800 da 960): nítida en pantallas de alta densidad
MAX_GAP_M = 300         # distancia máxima entre P625 y nuestras coordenadas
EXTRACT_MAX = 900       # caracteres; si pasa, se corta en un final de frase
PAUSE_S = 0.6
TIMEOUT_S = 30

TEXT_LICENSE = "CC BY-SA 4.0"
TEXT_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/deed.es"

# Licencias libres que se aceptan para las fotos: CC BY y CC BY-SA (cualquier versión y
# adaptación), CC0 y dominio público. Cualquier otra, sin foto.
LICENSE_RE = re.compile(r"^(?:CC BY(?:-SA)? \d\.\d(?: [a-z]{2}(?:-[a-z]{2})?)?|CC0(?: 1\.0)?|Public domain)$", re.I)


class WikimediaError(Exception):
    """Fallo de red o respuesta rota: no se escribe nada."""


Point = tuple[float, float]


def haversine_m(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


# ---------- Wikidata ----------

def best_value(claims: dict, prop: str):
    """Valor de la declaración preferida o, si no hay, de la primera normal (nunca las obsoletas)."""
    statements = [s for s in claims.get(prop, []) if s.get("rank") != "deprecated"
                  and s.get("mainsnak", {}).get("snaktype") == "value"]
    if not statements:
        return None
    preferred = [s for s in statements if s.get("rank") == "preferred"]
    return (preferred or statements)[0]["mainsnak"]["datavalue"]["value"]


def all_values(claims: dict, prop: str) -> list:
    return [s["mainsnak"]["datavalue"]["value"] for s in claims.get(prop, [])
            if s.get("rank") != "deprecated" and s.get("mainsnak", {}).get("snaktype") == "value"]


def year_of(time_value: dict | None) -> int | None:
    """Año de un valor de tiempo de Wikidata, solo con precisión de año o mejor (9 = año,
    10 = mes, 11 = día). Con precisión de década o siglo («+1400», precisión 7) no hay año."""
    if not time_value or time_value.get("precision", 0) < 9:
        return None
    match = re.match(r"^([+-])(\d+)-", time_value.get("time", ""))
    if not match or match.group(1) == "-":
        return None
    return int(match.group(2))


def parse_entity(entity: dict) -> dict:
    """Lo que usamos de un elemento de Wikidata (wbgetentities con claims|sitelinks)."""
    if "missing" in entity:
        raise ValueError(f"{entity.get('id')}: no existe en Wikidata")
    claims = entity.get("claims", {})
    sitelinks = entity.get("sitelinks", {})
    coords = best_value(claims, "P625")
    return {
        "qid": entity["id"],
        "articulos": {lang: sitelinks[f"{lang}wiki"]["title"] for lang in LANGS if f"{lang}wiki" in sitelinks},
        "p18": best_value(claims, "P18"),
        "coords": (coords["latitude"], coords["longitude"]) if coords else None,
        "web": best_value(claims, "P856"),
        "anio": year_of(best_value(claims, "P571")),
        "arquitectos": [v["id"] for v in all_values(claims, "P84") if isinstance(v, dict) and "id" in v],
    }


def labels_of(entity: dict) -> dict | None:
    """Nombre es/eu de una persona (arquitecto). Si falta en un idioma, el otro o el «mul»."""
    labels = {k: v["value"] for k, v in entity.get("labels", {}).items()}
    es = labels.get("es") or labels.get("mul") or labels.get("eu")
    eu = labels.get("eu") or labels.get("mul") or labels.get("es")
    return {"es": es, "eu": eu} if es and eu else None


# ---------- Wikipedia ----------

def trim_extract(text: str, limit: int = EXTRACT_MAX) -> tuple[str, bool]:
    """Corta el extracto en el último final de frase antes de `limit` caracteres.
    Devuelve (texto, recortado). Si no hay final de frase, se queda sin texto ("", True)."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    if len(text) <= limit:
        return text, False
    head = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?…](?=\s)", head)]
    if not ends:
        return "", True
    return head[:ends[-1]].rstrip(), True


def text_from_summary(summary: dict, qid: str) -> tuple[dict | None, str | None]:
    """(texto, aviso). Solo si el artículo es del mismo elemento de Wikidata."""
    if summary.get("type") != "standard":
        return None, f"artículo de tipo «{summary.get('type')}»"
    if summary.get("wikibase_item") != qid:
        return None, f"el artículo es de {summary.get('wikibase_item')}, no de {qid}"
    extract, cut = trim_extract(summary.get("extract") or "")
    if not extract:
        return None, "artículo sin resumen"
    return {
        "extracto": extract,
        "recortado": cut,
        "url": summary["content_urls"]["desktop"]["page"],
        "revision": str(summary.get("revision", "")),
    }, None


# ---------- Commons ----------

VOID_TAGS = {"area", "br", "col", "hr", "img", "input", "link", "meta", "source", "wbr"}


class _Text(HTMLParser):
    """Texto de un fragmento HTML, sin lo que va en <style>, <script> o elementos «noprint»."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0  # profundidad dentro de un elemento que se descarta

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        if self.skip:
            self.skip += 1
        elif tag in ("style", "script") or "noprint" in (dict(attrs).get("class") or "").split():
            self.skip = 1

    def handle_endtag(self, tag):
        if self.skip and tag not in VOID_TAGS:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def clean_artist(value: str | None) -> str:
    """Autor de Commons (HTML) en texto plano: sin enlaces ni el icono de «editar»."""
    if not value:
        return ""
    parser = _Text()
    parser.feed(value)
    parser.close()
    text = html.unescape("".join(parser.parts))
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip(" ,;")


def license_ok(name: str | None) -> bool:
    return bool(name) and bool(LICENSE_RE.match(name.strip()))


def clean_license_url(url: str | None) -> str | None:
    """Sin el «deed.en» del final: así la página de la licencia se abre en el idioma del navegador."""
    if not url:
        return None
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    return re.sub(r"deed\.[a-z-]+$", "", url)


def photo_from_imageinfo(page: dict) -> tuple[dict | None, str | None]:
    """(datos de la foto, aviso) a partir de una página de prop=imageinfo."""
    if page.get("missing") or not page.get("imageinfo"):
        return None, "el fichero no existe en Commons"
    info = page["imageinfo"][0]
    meta = {k: (v or {}).get("value") for k, v in (info.get("extmetadata") or {}).items()}
    author = clean_artist(meta.get("Artist"))
    license_name = (meta.get("LicenseShortName") or "").strip()
    license_url = clean_license_url(meta.get("LicenseUrl"))
    if not author:
        return None, "Commons no da el autor"
    if not license_ok(license_name):
        return None, f"licencia no aceptada «{license_name or 'sin licencia'}»"
    if license_name.lower().startswith("cc by") and not license_url:
        return None, "licencia sin enlace"
    thumb = info.get("thumburl") or ""
    if not thumb.startswith("https://"):
        return None, "sin miniatura"
    return {
        "thumb": thumb.split("?", 1)[0],
        "autor": author,
        "licencia": license_name,
        "licencia_url": license_url,
        "fuente_url": info.get("descriptionurl"),
    }, None


def image_size(data: bytes) -> tuple[int, int, str]:
    """(ancho, alto, extensión) de un JPEG o PNG, leídos de la cabecera."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", data[16:24])
        return width, height, "png"
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", data[i + 5:i + 9])
                return width, height, "jpg"
            i += 2 + length
    raise ValueError("la foto no es un JPEG ni un PNG")


# ---------- Descargas ----------

class Client:
    """Peticiones a Wikimedia, en serie y con pausa. `opener` y `sleep` se pueden sustituir en tests."""

    def __init__(self, opener: Callable[[urllib.request.Request], bytes] | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.opener = opener or self._open
        self.sleep = sleep
        self.requests = 0

    @staticmethod
    def _open(request: urllib.request.Request) -> bytes:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.read()

    def get(self, url: str, *, missing_ok: bool = False) -> bytes | None:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
        last: Exception | None = None
        for wait in (0, 5, 15):
            if wait:
                self.sleep(wait)
            if self.requests:
                self.sleep(PAUSE_S)
            self.requests += 1
            try:
                return self.opener(request)
            except urllib.error.HTTPError as exc:
                if exc.code == 404 and missing_ok:
                    return None
                last = exc
                if exc.code < 500 and exc.code != 429:
                    break
            except Exception as exc:  # noqa: BLE001 — cualquier fallo de red cuenta como intento
                last = exc
        raise WikimediaError(f"No se puede descargar {url}: {last}")

    def api(self, base: str, params: dict) -> dict:
        query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2", "maxlag": "5"})
        for _ in range(3):
            try:
                data = json.loads(self.get(f"{base}?{query}"))
            except json.JSONDecodeError as exc:
                raise WikimediaError(f"Respuesta no válida de {base}: {exc}") from exc
            error = data.get("error")
            if not error:
                return data
            if error.get("code") != "maxlag":
                raise WikimediaError(f"{base}: {error.get('code')} {error.get('info', '')}")
            self.sleep(5)  # servidores cargados: se espera y se repite
        raise WikimediaError(f"{base}: los servidores siguen cargados (maxlag)")

    def entities(self, ids: list[str], props: str, languages: str = "es|eu") -> dict:
        found: dict = {}
        for i in range(0, len(ids), BATCH):
            data = self.api(WIKIDATA_API, {"action": "wbgetentities", "ids": "|".join(ids[i:i + BATCH]),
                                           "props": props, "languages": languages})
            entities = data.get("entities")
            if not isinstance(entities, dict):
                raise WikimediaError("wbgetentities sin «entities»")
            found.update(entities)
        return found

    def summary(self, lang: str, title: str) -> dict | None:
        url = SUMMARY_URL.format(lang=lang, title=urllib.parse.quote(title.replace(" ", "_"), safe=""))
        raw = self.get(url, missing_ok=True)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise WikimediaError(f"Resumen no válido de {url}: {exc}") from exc

    def imageinfo(self, files: list[str]) -> dict[str, dict]:
        """Páginas de Commons por nombre de fichero (tal como se pidió, sin «File:»)."""
        pages: dict[str, dict] = {}
        for i in range(0, len(files), BATCH):
            chunk = files[i:i + BATCH]
            data = self.api(COMMONS_API, {
                "action": "query", "prop": "imageinfo", "titles": "|".join(f"File:{f}" for f in chunk),
                "iiprop": "url|size|extmetadata", "iiurlwidth": str(THUMB_WIDTH),
                "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|AttributionRequired",
            })
            query = data.get("query") or {}
            alias = {n["from"]: n["to"] for n in query.get("normalized", [])}
            by_title = {p["title"]: p for p in query.get("pages", [])}
            for name in chunk:
                title = f"File:{name}"
                pages[name] = by_title.get(alias.get(title, title), {"missing": True})
        return pages

    def search(self, text: str, limit: int = 5) -> list[dict]:
        """Candidatos de Wikidata para un nombre (solo para el editor; no se elige nada solo)."""
        data = self.api(WIKIDATA_API, {"action": "wbsearchentities", "search": text, "language": "es",
                                       "uselang": "es", "type": "item", "limit": str(limit)})
        hits = data.get("search") or []
        if not hits:
            return []
        entities = self.entities([h["id"] for h in hits], "sitelinks|claims")
        result = []
        for hit in hits:
            entity = entities.get(hit["id"], {})
            info = parse_entity(entity) if entity and "missing" not in entity else None
            result.append({
                "qid": hit["id"], "etiqueta": hit.get("label", ""), "descripcion": hit.get("description", ""),
                "es": bool(info and "es" in info["articulos"]), "eu": bool(info and "eu" in info["articulos"]),
                "foto": bool(info and info["p18"]), "coords": list(info["coords"]) if info and info["coords"] else None,
            })
        return result


# ---------- Ficha de un lugar ----------

def collect(places: list[dict], client: Client, today: str) -> tuple[dict, dict, list[str]]:
    """Fichas de los lugares con QID.

    `places`: [{id, qid, coords, foto?}] («foto»: fichero de Commons o False).
    Devuelve (fichas por id, fotos por id: (bytes, fichero, ancho, alto), líneas del resumen).
    El nombre del fichero lleva un hash corto del contenido: si la foto cambia, cambia la URL
    (la web la guarda cache-first por URL).
    Lanza WikimediaError si falla la red o llega algo roto: entonces no se escribe nada.
    """
    lines: list[str] = []
    with_qid = [p for p in places if p.get("qid")]
    if not with_qid:
        return {}, {}, lines
    try:
        entities = client.entities([p["qid"] for p in with_qid], "claims|sitelinks")
        parsed = {p["id"]: parse_entity(entities[p["qid"]]) for p in with_qid}
    except (KeyError, TypeError, ValueError) as exc:
        raise WikimediaError(f"Wikidata: respuesta inesperada ({exc})") from exc

    accepted: dict[str, dict] = {}
    for place in with_qid:
        info = parsed[place["id"]]
        if info["coords"] is None:
            lines.append(f"  ⚠ {place['id']} ({place['qid']}): Wikidata no tiene coordenadas (P625); no se puede comprobar el QID")
            accepted[place["id"]] = info
            continue
        gap = haversine_m(tuple(place["coords"]), info["coords"])
        info["distancia_m"] = round(gap)
        if gap > MAX_GAP_M:
            lines.append(f"  ✖ {place['id']} ({place['qid']}): P625 a {gap:.0f} m de nuestras coordenadas (máximo {MAX_GAP_M}); sin ficha")
            continue
        accepted[place["id"]] = info

    architects = sorted({q for i in accepted.values() for q in i["arquitectos"]})
    names = {}
    if architects:
        try:
            names = {q: labels_of(e) for q, e in client.entities(architects, "labels", "es|eu|mul").items()}
        except (KeyError, TypeError) as exc:
            raise WikimediaError(f"Wikidata (arquitectos): respuesta inesperada ({exc})") from exc

    files = {}
    for place in with_qid:
        if place["id"] not in accepted or place.get("foto") is False:
            continue
        name = place.get("foto") or accepted[place["id"]]["p18"]
        if name:
            files[place["id"]] = name
    try:
        pages = client.imageinfo(sorted(set(files.values()))) if files else {}
    except (KeyError, TypeError) as exc:
        raise WikimediaError(f"Commons: respuesta inesperada ({exc})") from exc

    fichas, photos = {}, {}
    for place in with_qid:
        pid, qid = place["id"], place["qid"]
        info = accepted.get(pid)
        if info is None:
            continue
        notes = []
        texts = {}
        for lang in LANGS:
            title = info["articulos"].get(lang)
            if not title:
                continue
            summary = client.summary(lang, title)
            if summary is None:
                notes.append(f"{lang}: el artículo no existe")
                continue
            try:
                text, warning = text_from_summary(summary, qid)
            except (KeyError, TypeError) as exc:
                raise WikimediaError(f"Wikipedia {lang} «{title}»: respuesta inesperada ({exc})") from exc
            if text:
                texts[lang] = text
            else:
                notes.append(f"{lang}: {warning}")

        photo = None
        if pid in files:
            meta, warning = photo_from_imageinfo(pages.get(files[pid], {"missing": True}))
            if meta:
                data = client.get(meta.pop("thumb"))
                try:
                    width, height, ext = image_size(data)
                except (ValueError, struct.error) as exc:
                    raise WikimediaError(f"{pid}: foto no válida ({exc})") from exc
                name = f"{pid}-{hashlib.sha1(data).hexdigest()[:8]}.{ext}"
                photos[pid] = (data, name, width, height)
                photo = {"src": f"planes/fotos/{name}", "ancho": width, "alto": height, **meta}
            else:
                notes.append(f"foto «{files[pid]}»: {warning}; sin foto")

        fichas[pid] = {
            "id": pid,
            "qid": qid,
            "texto": texts or None,
            "foto": photo,
            "web": info["web"],
            "anio": info["anio"],
            "arquitectos": [names[q] for q in info["arquitectos"] if names.get(q)],
            "wikidata_url": f"https://www.wikidata.org/wiki/{qid}",
            "consultado": today,
        }
        gap = f"{info['distancia_m']} m" if "distancia_m" in info else "sin P625"
        foto = f"{photo['autor']} ({photo['licencia']}, {len(photos[pid][0]) // 1024} KB)" if photo else "—"
        lines.append(f"  {pid} {qid}: texto {'es' if 'es' in texts else '--'}/{'eu' if 'eu' in texts else '--'}"
                     f" · foto {foto} · web {'sí' if info['web'] else 'no'} · {gap}"
                     + (f" · ⚠ {'; '.join(notes)}" if notes else ""))
    return fichas, photos, lines


# ---------- Solo la foto (Destacados de Planes) ----------

def collect_photos(items: list[dict], client: Client, today: str,
                   clean: Callable[[bytes], bytes] | None = None) -> tuple[dict, dict, list[str]]:
    """Solo la foto de Commons (P18, o `foto` si se fija a mano; `foto: False` = sin foto) de cada
    elemento con QID: ni texto de Wikipedia ni web ni coordenadas. Para las citas de «Destacados»,
    cuyo texto es nuestro y que no siempre tienen un punto (no se comprueba P625).

    `items`: [{id, qid, foto?}]. `clean`: limpia los bytes de un JPEG (sin metadatos).
    Devuelve (fichas por id, fotos por id: (bytes, fichero, ancho, alto), líneas del resumen).
    Solo hay ficha si hay foto válida. Lanza WikimediaError si falla la red o llega algo roto."""
    lines: list[str] = []
    with_qid = [i for i in items if i.get("qid")]
    if not with_qid:
        return {}, {}, lines
    try:
        entities = client.entities([i["qid"] for i in with_qid], "claims")
        parsed = {i["id"]: parse_entity(entities[i["qid"]]) for i in with_qid}
    except (KeyError, TypeError, ValueError) as exc:
        raise WikimediaError(f"Wikidata: respuesta inesperada ({exc})") from exc
    files = {}
    for item in with_qid:
        if item.get("foto") is False:
            lines.append(f"  {item['id']} {item['qid']}: «foto»: false; sin foto")
            continue
        name = item.get("foto") or parsed[item["id"]]["p18"]
        if name:
            files[item["id"]] = name
        else:
            lines.append(f"  {item['id']} {item['qid']}: sin P18 en Wikidata; sin foto")
    try:
        pages = client.imageinfo(sorted(set(files.values()))) if files else {}
    except (KeyError, TypeError) as exc:
        raise WikimediaError(f"Commons: respuesta inesperada ({exc})") from exc
    fichas, photos = {}, {}
    for item in with_qid:
        pid, qid = item["id"], item["qid"]
        if pid not in files:
            continue
        meta, warning = photo_from_imageinfo(pages.get(files[pid], {"missing": True}))
        if not meta:
            lines.append(f"  ⚠ {pid} {qid}: foto «{files[pid]}»: {warning}; sin foto")
            continue
        data = client.get(meta.pop("thumb"))
        try:
            width, height, ext = image_size(data)
            if ext == "jpg" and clean is not None:
                data = clean(data)
        except Exception as exc:  # noqa: BLE001 — una foto rota (o que no se puede limpiar) no se publica
            raise WikimediaError(f"{pid}: foto no válida ({exc})") from exc
        name = f"{pid}-{hashlib.sha1(data).hexdigest()[:8]}.{ext}"
        photos[pid] = (data, name, width, height)
        fichas[pid] = {
            "id": pid,
            "qid": qid,
            "texto": None,
            "foto": {"src": f"planes/fotos/{name}", "ancho": width, "alto": height, **meta},
            "web": None,
            "anio": None,
            "arquitectos": [],
            "wikidata_url": f"https://www.wikidata.org/wiki/{qid}",
            "consultado": today,
        }
        lines.append(f"  {pid} {qid}: foto {meta['autor']} ({meta['licencia']}, {len(data) // 1024} KB)")
    return fichas, photos, lines
