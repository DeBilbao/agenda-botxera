"""Funciones puras de normalización de los campos del feed municipal (SPECS §3)."""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Iterable
from datetime import date, datetime
from html.parser import HTMLParser

# --- Categorías (SPECS §3.4) -------------------------------------------------

CATEGORIES: dict[str, tuple[str, str]] = {
    "musica": ("Música", "Musika"),
    "teatro-danza": ("Teatro y Danza", "Antzerkia eta Dantza"),
    "exposiciones": ("Exposiciones", "Erakusketak"),
    "infantiles": ("Infantiles", "Haurrentzako Ekitaldiak"),
    "cursos-talleres": ("Cursos, Becas, Talleres", "Ikastaroak, Bekak, Tailerrak"),
    "conferencias": ("Jornada, Conferencia, Congreso", "Jardunaldia, Hitzaldia eta Kongresua"),
    "programas": ("Programas", "Programak"),
    "cine": ("Cine", "Zinema"),
}
FALLBACK_CATEGORY = "otros"


def fold(text: str) -> str:
    """Minúsculas sin acentos ni espacios repetidos, para comparar textos."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip().casefold()


_CATEGORY_LOOKUP = {fold(label): slug for slug, labels in CATEGORIES.items() for label in labels}


def category_slug(tipo: str | None) -> str | None:
    """Devuelve el slug de la categoría o None si el valor no es conocido."""
    if not tipo:
        return None
    return _CATEGORY_LOOKUP.get(fold(tipo))


# --- Texto genérico ----------------------------------------------------------

def clean_text(value: str | None) -> str | None:
    """Decodifica entidades, colapsa espacios y convierte cadenas vacías en None."""
    if value is None:
        return None
    value = html.unescape(value).replace("\xa0", " ")
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


# --- Fechas ------------------------------------------------------------------

_DATE_PATTERNS = (
    (re.compile(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$"), ("d", "m", "y")),
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$"), ("y", "m", "d")),
)


def parse_date(value: str | None) -> date | None:
    """Acepta DD-MM-AAAA, DD/MM/AAAA, AAAA-MM-DD y AAAA-MM-DD HH:MM:SS.

    La hora de los timestamps se ignora: es la hora de alta en el gestor de
    contenidos, no la del evento. Devuelve None si el valor no es válido
    (por ejemplo, las fechas corruptas del feed EU, como «2-01-6--20»).
    """
    if not value:
        return None
    value = value.strip()
    for pattern, order in _DATE_PATTERNS:
        match = pattern.match(value)
        if match:
            parts = dict(zip(order, map(int, match.groups())))
            try:
                return date(parts["y"], parts["m"], parts["d"])
            except ValueError:
                return None
    return None


# --- Horas -------------------------------------------------------------------

_TIME_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)")
_RANGE_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)\s*-\s*([01]?\d|2[0-3]):([0-5]\d)(?!\d)")
_DAY_RE = re.compile(r"(?:D[ií]a|Eguna)\s+(\d{1,2})\s*,\s*([^.]*)", re.IGNORECASE)


def _fmt(h: str, m: str) -> str:
    return f"{int(h):02d}:{m}"


def parse_hours(text: str | None) -> tuple[str | None, str | None]:
    """Devuelve (hora_inicio, hora_fin) a partir del texto libre de `hora`.

    hora_inicio es la primera HH:MM. hora_fin solo se da si el texto empieza
    con un rango HH:MM-HH:MM.
    """
    if not text:
        return None, None
    first = _TIME_RE.search(text)
    if not first:
        return None, None
    start = _fmt(*first.groups())
    rng = _RANGE_RE.search(text)
    end = None
    if rng and rng.start() == first.start():
        end = _fmt(rng.group(3), rng.group(4))
    return start, end


def parse_day_hours(text: str | None, start: date, end: date) -> dict[str, list[str]] | None:
    """Interpreta el patrón «Día 10, 20:30. Día 11, 19:30/20:30».

    Devuelve {"AAAA-MM-DD": ["HH:MM", ...]} con los días del rango del evento,
    o None si el texto no sigue ese patrón.
    """
    if not text:
        return None
    result: dict[str, list[str]] = {}
    for day_str, chunk in _DAY_RE.findall(text):
        times = [_fmt(h, m) for h, m in _TIME_RE.findall(chunk)]
        if not times:
            continue
        day_num = int(day_str)
        for offset in range((end - start).days + 1):
            current = date.fromordinal(start.toordinal() + offset)
            if current.day == day_num:
                result[current.isoformat()] = times
                break
    return result or None


# --- Títulos (SPECS §3.3) ----------------------------------------------------

def title_from_json(xml_title: str | None, json_title: str | None) -> str | None:
    """Usa el título del JSON (con sus saltos de línea convertidos en espacios)
    solo si es el mismo texto que el del XML salvo espacios en blanco."""
    if not xml_title or not json_title:
        return xml_title
    squash = lambda s: re.sub(r"\s+", "", html.unescape(s))  # noqa: E731
    if squash(xml_title) != squash(json_title):
        return xml_title
    return re.sub(r"\s*[\r\n]+\s*", " ", json_title)


# No se incluye «”»: el feed lo usa también como comilla de apertura (”Uhinak”)
_GLUED_SENTENCE_RE = re.compile(r"([.!?])(?=[A-ZÁÉÍÓÚÑÜ“\"])")
# Solo barras con espacio a algún lado: «nacidas/os» se respeta
_SLASH_RE = re.compile(r"\s+/\s*|\s*/\s+")


def clean_title(title: str | None, place: str | None = None) -> str | None:
    """Limpia el título y quita el prefijo del lugar si va al principio."""
    title = clean_text(title)
    if not title:
        return None
    title = _GLUED_SENTENCE_RE.sub(r"\1 ", title)
    title = _SLASH_RE.sub(" / ", title)
    title = re.sub(r"(\s*/)+\s*$", "", title)  # barras colgando al final
    title = re.sub(r"\s+", " ", title).strip()
    place = clean_text(place)
    if place:
        prefix = re.match(re.escape(place) + r"[.:!]?\s+", title, re.IGNORECASE)
        if prefix:
            rest = title[prefix.end():].strip()
            if len(rest) >= 3:
                title = rest
    return title


# --- Lugar, dirección, distrito, leyenda ------------------------------------

def clean_address(address: str | None) -> str | None:
    """Solo se considera dirección si contiene algún número (portal o CP)."""
    address = clean_text(address)
    if not address or not re.search(r"\d", address):
        return None
    return address


def clean_district(district: str | None) -> str | None:
    district = clean_text(district)
    if not district or fold(district) == "bilbao":
        return None
    return district


def parse_free(legend_type: str | None) -> bool | None:
    value = fold(legend_type or "")
    if "gratuito" in value or "doako" in value:
        return True
    if "pago" in value or "ordaindu" in value:
        return False
    return None


def parse_language(legend_language: str | None) -> str | None:
    value = fold(legend_language or "")
    if not value:
        return None
    if "biling" in value or "elebidun" in value:
        return "bilingue"
    if "euskera" in value or "euskarazko" in value:
        return "eu"
    if "castellano" in value or "gaztelania" in value:
        return "es"
    return None


# --- HTML de las descripciones (SPECS §3.5) ----------------------------------

_ALLOWED_TAGS = {"p", "ul", "ol", "li", "br", "strong", "em", "a"}
_VOID_TAGS = {"br", "img", "hr", "input", "meta", "link", "wbr", "area", "col", "source", "embed"}
_ALLOWED_SCHEMES = ("http://", "https://", "tel:", "mailto:")
_DROP_CONTENT_TAGS = {"script", "style"}


def repair_url(url: str | None) -> str | None:
    """Repara URLs pegadas como «https://www.bilbao.eushttp://…» y filtra esquemas."""
    if not url:
        return None
    url = html.unescape(url).strip()
    starts = [m.start() for m in re.finditer(r"https?://", url)]
    if len(starts) > 1:
        url = url[starts[-1]:]
    if not url.lower().startswith(_ALLOWED_SCHEMES):
        return None
    return url


class _Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str | None] = []  # etiqueta emitida (o None si se descartó)
        self.drop_depth = 0
        self.links: list[dict[str, str]] = []
        self._link_text: list[str] | None = None
        self._link_url: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROP_CONTENT_TAGS:
            self.drop_depth += 1
            return
        if self.drop_depth:
            return
        attr = dict(attrs)
        if tag == "span" and "negrita" in (attr.get("class") or ""):
            tag = "strong"
        if tag == "b":
            tag = "strong"
        if tag == "i":
            tag = "em"
        if tag in _VOID_TAGS:
            if tag == "br":
                self.out.append("<br>")
            return
        if tag not in _ALLOWED_TAGS:
            self.stack.append(None)
            return
        if tag == "a":
            url = repair_url(attr.get("href"))
            if not url:
                self.stack.append(None)
                return
            self.out.append(f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">')
            self._link_url, self._link_text = url, []
        else:
            self.out.append(f"<{tag}>")
        self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br" and not self.drop_depth:
            self.out.append("<br>")

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROP_CONTENT_TAGS:
            self.drop_depth = max(0, self.drop_depth - 1)
            return
        if self.drop_depth or tag in _VOID_TAGS or not self.stack:
            return
        emitted = self.stack.pop()
        if emitted:
            self.out.append(f"</{emitted}>")
            if emitted == "a" and self._link_url is not None:
                text = clean_text("".join(self._link_text or [])) or self._link_url
                self.links.append({"url": self._link_url, "texto": text})
                self._link_url, self._link_text = None, None

    def handle_data(self, data: str) -> None:
        if self.drop_depth:
            return
        if self._link_text is not None:
            self._link_text.append(data)
        self.out.append(html.escape(data, quote=False))

    def result(self) -> str:
        while self.stack:
            emitted = self.stack.pop()
            if emitted:
                self.out.append(f"</{emitted}>")
        return "".join(self.out)


def sanitize_html(raw: str | None) -> tuple[str | None, list[dict[str, str]]]:
    """Sanea el HTML del feed. Devuelve (html_limpio | None, enlaces)."""
    if not raw or not raw.strip():
        return None, []
    raw = raw.replace('\\"', '"').replace("\\'", "'")
    parser = _Sanitizer()
    parser.feed(raw)
    parser.close()
    out = parser.result()
    out = out.replace("\xa0", " ")
    out = re.sub(r"[ \t\r\n]+", " ", out)
    out = re.sub(r"\s*(</?(?:p|ul|ol|li)>)\s*", r"\1", out)
    # Párrafos y elementos vacíos (también los que solo tienen <br> o espacios)
    empty = re.compile(r"<(p|li|strong|em)>(?:\s|<br>)*</\1>")
    while empty.search(out):
        out = empty.sub("", out)
    out = re.sub(r"<(ul|ol)></\1>", "", out).strip()
    if not re.sub(r"<[^>]+>", "", out).strip():
        return None, parser.links
    return _wrap_loose_text(out), parser.links


_BLOCK_RE = re.compile(r"(<(p|ul|ol)>.*?</\2>)", re.DOTALL)


def _wrap_loose_text(fragment: str) -> str:
    """Envuelve en <p> el texto suelto que queda fuera de párrafos y listas."""
    out = []
    for piece in _BLOCK_RE.split(fragment):
        if piece in ("p", "ul", "ol"):
            continue  # grupos capturados por la expresión regular
        if piece.startswith(("<p>", "<ul>", "<ol>")):
            out.append(piece)
        else:
            text = re.sub(r"^(?:\s|<br>)+|(?:\s|<br>)+$", "", piece)
            if text:
                out.append(f"<p>{text}</p>")
    return "".join(out)


def _squash(text: str) -> str:
    """Texto sin etiquetas, sin entidades y sin ningún espacio, para comparar."""
    text = html.unescape(re.sub(r"<[^>]+>", "", text.replace('\\"', '"')))
    return re.sub(r"\s+", "", text.replace("\xa0", " "))


def observations_html(xml_text: str | None, json_html: str | None) -> str | None:
    """Observaciones en HTML.

    El XML trae las observaciones sin etiquetas (párrafos pegados, enlaces
    perdidos). El JSON las trae en HTML, pero con el error de arrastre. Se usa
    el HTML del JSON solo si su texto coincide exactamente con el del XML; si
    no, el texto del XML se divide en párrafos.
    """
    if not xml_text or not xml_text.strip():
        return None
    if json_html and _squash(json_html) == _squash(xml_text):
        return json_html
    return plain_to_html(xml_text)


_PARAGRAPH_BREAK_RE = re.compile(r"(?<=[.!?:])(?=(?:- |-)?[A-ZÁÉÍÓÚÑÜ¿¡“\"])|(?<=\.)(?=-)")


def plain_to_html(text: str) -> str:
    """Convierte texto plano con frases pegadas («10:00.Euskarazko») en párrafos."""
    text = text.replace("\xa0", " ")
    parts = [p.strip() for p in _PARAGRAPH_BREAK_RE.split(text)]
    paragraphs = [p for p in parts if p]
    return "".join(f"<p>{html.escape(p, quote=False)}</p>" for p in paragraphs)


def html_to_text(fragment: str | None) -> str:
    if not fragment:
        return ""
    return clean_text(re.sub(r"<[^>]+>", " ", fragment)) or ""


# --- Teléfonos ----------------------------------------------------------------

_PHONE_RE = re.compile(r"(?<![\d=])(?:\+34[\s.]?)?([69](?:[\s.]?\d){8})(?![\d])")
_SHORT_RE = re.compile(r"(?<![\d.])\b010\b(?![\d.])")


def extract_phones(text: str) -> list[str]:
    """Teléfonos españoles de 9 cifras y el 010 municipal, sin duplicados."""
    phones: list[str] = []
    for match in _PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", match.group(1))
        if digits not in phones:
            phones.append(digits)
    remaining = _PHONE_RE.sub(" ", text)
    if _SHORT_RE.search(remaining) and "010" not in phones:
        phones.append("010")
    return phones


# --- KulturKlik (SPECS §2.2) ---------------------------------------------------

# Categorías nuevas de la fase 6 (solo llegan desde KulturKlik; «cine» llega ya también del feed
# municipal y está en CATEGORIES). Orden de la interfaz en site/js/filters.js.
KK_ONLY_CATEGORIES = ("bertsolarismo", "fiestas", "festival")
ALL_CATEGORIES = (*CATEGORIES, *KK_ONLY_CATEGORIES, FALLBACK_CATEGORY)

# Tipos de KulturKlik (/eventType) → categoría (SPECS §3.4)
KK_TYPE_CATEGORY: dict[int, str] = {
    1: "musica",           # Concierto
    2: "teatro-danza",     # Teatro
    3: "exposiciones",     # Exposición
    4: "teatro-danza",     # Danza
    5: "conferencias",     # Presentación
    6: "conferencias",     # Conferencia
    7: "bertsolarismo",    # Bertsolarismo
    8: "otros",            # Feria (de publicaciones, mercado de Navidad…)
    9: "cine",             # Cine y audiovisuales
    10: "conferencias",    # Eventos/jornadas
    11: "cursos-talleres",  # Formación
    12: "otros",           # Concurso
    13: "festival",        # Festival
    14: "infantiles",      # Actividad infantil
    15: "otros",           # Otro
    16: "fiestas",         # Fiestas
}

_UMBRELLA_RE = re.compile(r"^\s*(programa|egitaraua)\b", re.IGNORECASE)


def is_umbrella_title(title: str | None) -> bool:
    """«Programa …» / «Egitaraua …»: entrada paraguas de un festival o un ciclo."""
    return bool(_UMBRELLA_RE.match(title or ""))


# Programas, temporadas y ciclos repartidos por la ciudad, con la palabra en cualquier posición
# («Bilbao Gabonak 2026-2027: Programa Navidad en Bilbao», «… temporada 2026-2027», «Expodistrito 2026»).
# Sin lugar, son de «Varios lugares» si el texto no nombra exactamente un lugar conocido (SPECS §4.5).
_PROGRAM_RE = re.compile(r"\b(programa|egitaraua|temporada|denboraldi\w*|expodistrito)\b", re.IGNORECASE)


def is_program_title(title: str | None) -> bool:
    """Programa, temporada o ciclo («Expodistrito»), en cualquier posición del título."""
    return bool(_PROGRAM_RE.search(title or ""))


# Desfiles y recorridos: el evento se mueve por la ciudad («Desfile Olentzero … (recorrido y recepción)»).
_PARADE_RE = re.compile(r"\b(desfile\w*|recorridos?|kalejira\w*)\b", re.IGNORECASE)
# Rutas: cada entrada puede ser una parada con su propio lugar («Ruta de los Belenes: La Encarnación»).
_ROUTE_RE = re.compile(r"\b(rutas?|ibilbide\w*)\b", re.IGNORECASE)
# Excepción: cada entrada de la «Ruta de los Belenes» es un solo belén, en un solo sitio
# («Ruta de los Belenes por Bilbao 2026/27: La Encarnación de Atxuri», «Bilboko Jaiotzen Ibilbidea: …»).
_NATIVITY_ROUTE_RE = re.compile(r"\bruta\s+de\s+los\s+belenes\b|\bjaiotzen\s+ibilbide\w*", re.IGNORECASE)


def is_parade_title(title: str | None) -> bool:
    """Desfile, recorrido o kalejira: un evento itinerante, en varios lugares."""
    return bool(_PARADE_RE.search(title or ""))


def is_route_title(title: str | None) -> bool:
    """Desfile, recorrido o ruta: no se deduce su lugar del texto, que nombra sitios de paso."""
    if is_parade_title(title):
        return True
    return bool(_ROUTE_RE.search(title or "")) and not _NATIVITY_ROUTE_RE.search(title or "")


def kk_category(type_code: int | None, title: str | None, place: str | None) -> str:
    """Categoría de un evento de KulturKlik. Las entradas paraguas sin lugar
    («Programa Gaztejazz Bilbon 2026») son un festival, no un evento suelto."""
    category = KK_TYPE_CATEGORY.get(type_code, FALLBACK_CATEGORY) if type_code is not None else FALLBACK_CATEGORY
    if not place and category != "fiestas" and is_umbrella_title(title):
        return "festival"
    return category


_STATUS_RE = re.compile(
    r"^\s*\(\s*(aplazad[oa]|atzeratuta|cancelad[oa]|suspendid[oa]|bertan\s+behera)\s*\)\s*", re.IGNORECASE)
_STATUS_VALUE = {"aplaz": "aplazado", "atzer": "aplazado", "cance": "cancelado", "suspe": "cancelado", "berta": "cancelado"}
_TICKETS_RE = re.compile(r"^\s*(?:entradas|sarrerak)\s+", re.IGNORECASE)
_MONTHS = ("enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre|"
           "urtarril|otsail|martxo|apiril|maiatz|ekain|uztail|abuztu|irail|urri|azaro|abendu")
# «(10 y 11 de diciembre - Bilbao)», «(abenduak 10 - Bilbao)», «(5 de diciembre - Santana 27)»
_DATE_SUFFIX_RE = re.compile(r"\s*\((?=[^()]*\b(?:\d{1,2}\b[^()]*\b(?:" + _MONTHS + r")|(?:" + _MONTHS + r")\w*\s+\d{1,2}))[^()]*\)\s*$",
                             re.IGNORECASE)


def split_status(title: str | None) -> tuple[str | None, str | None]:
    """Separa la marca «(APLAZADO)» / «(CANCELADO)» (y sus formas en euskera) del título."""
    title = clean_text(title)
    if not title:
        return None, None
    match = _STATUS_RE.match(title)
    if not match:
        return title, None
    return title[match.end():].strip() or None, _STATUS_VALUE[fold(match.group(1))[:5]]


# Entradas agotadas: «(AGOTADAS)», «AGOTADO», «SOLD OUT», «(AGORTUTA)». Solo cuenta si la marca va sola
# (todo el texto, o entre paréntesis o corchetes al principio o al final, o separada por un guion);
# «(viernes AGOTADAS)» es un pase agotado de varios y no marca el evento.
_SOLD_OUT = r"(?:agotad[oa]s?|sold[\s-]*out|agortut(?:a|ak))"
_SOLD_OUT_PATTERNS = (
    re.compile(r"^\W*" + _SOLD_OUT + r"\W*$", re.IGNORECASE),
    re.compile(r"^\s*[(\[]\s*¡?" + _SOLD_OUT + r"!?\s*[)\]]\s*", re.IGNORECASE),
    re.compile(r"\s*[(\[]\s*¡?" + _SOLD_OUT + r"!?\s*[)\]]\s*$", re.IGNORECASE),
    re.compile(r"^\s*¡?" + _SOLD_OUT + r"!?\s*[-–—:|]\s+", re.IGNORECASE),
    re.compile(r"\s+[-–—|]\s*¡?" + _SOLD_OUT + r"!?\s*$", re.IGNORECASE),
)


def split_sold_out(text: str | None) -> tuple[str | None, bool]:
    """Separa la marca de entradas agotadas de un título o un precio: (texto sin la marca, agotado)."""
    text = clean_text(text)
    if not text:
        return None, False
    for pattern in _SOLD_OUT_PATTERNS:
        if pattern.search(text):
            return clean_text(pattern.sub(" ", text, count=1)) or None, True
    return text, False


_STATUS_PRIORITY = ("cancelado", "aplazado", "agotado")


def merge_status(*statuses: str | None) -> str | None:
    """El estado más grave de varios (cancelado > aplazado > agotado), o None."""
    return next((s for s in _STATUS_PRIORITY if s in statuses), None)


def _strip_sold_out(title: str | None, status: str | None) -> tuple[str | None, str | None]:
    """Marca de agotadas en un título. Un título que es solo la palabra («Sold Out») es un título, no una marca."""
    stripped, sold_out = split_sold_out(title)
    if not sold_out or not stripped:
        return title, status
    return stripped, merge_status(status, "agotado")


_TRAILING_PAREN_RE = re.compile(r"\s*\(([^()]*)\)\s*$")


def _is_place_suffix(content: str, place: str | None) -> bool:
    content = fold(content)
    if re.fullmatch(r"bi+lbao", content):  # también la errata «Biilbao»
        return True
    place = fold(place or "")
    return bool(place) and len(content) >= 4 and (content in place or place in content)


def clean_kk_title(title: str | None, place: str | None = None) -> tuple[str | None, str | None]:
    """Título de KulturKlik sin ruido: (título, estado). Estado: aplazado | cancelado | agotado | None.

    Quita el prefijo «Entradas», la marca de entradas agotadas y el sufijo entre
    paréntesis con la fecha o con el lugar del evento («(10 y 11 de diciembre - Bilbao)»,
    «(Santana 27)»).
    """
    title, status = split_status(title)
    title, status = _strip_sold_out(title, status)
    if not title:
        return None, status
    title = _TICKETS_RE.sub("", title)
    title = _DATE_SUFFIX_RE.sub("", title).strip()
    suffix = _TRAILING_PAREN_RE.search(title)
    if suffix and suffix.start() > 0 and _is_place_suffix(suffix.group(1), place):
        title = title[:suffix.start()].strip()
    # La marca también puede quedar al final al quitar el sufijo de fecha: «X (AGOTADAS) (5 de diciembre - Bilbao)»
    title, status = _strip_sold_out(title, status)
    # Sin clean_title: los títulos de KulturKlik no traen frases pegadas, y separarlas rompería «"…?"»
    return clean_text(title), status


def kk_language(code: str | None) -> str | None:
    """Solo los códigos documentados y con equivalente en el modelo (VI, OO, VS: sin verificar)."""
    return {"es": "es", "eu": "eu", "bl": "bilingue"}.get((code or "").strip().lower())


def kk_free(price: str | None) -> bool | None:
    value = fold(clean_text(price) or "")
    if not value:
        return None
    if re.search(r"\b(gratis|gratuit[oa]|doan|dohain|sarrera librea|entrada libre)\b", value):
        return True
    if re.search(r"\d", value) and ("€" in value or "eur" in value):
        return False
    return None


# --- Marca «Con niños» (SPECS §3.7) ------------------------------------------

KIDS_REASON_TITLE = "titulo"
KIDS_REASON_DESCRIPTION = "descripcion"
KIDS_REASON_CATEGORY = "categoria"
KIDS_REASON_PROGRAMS = "programas"
KIDS_REASON_CORRECTION = "correcciones"

# Convocatorias, no planes: nunca llevan la marca aunque digan «infantil».
_KIDS_VETO_RE = re.compile(r"\b(?:premio|concurso|sariak|lehiaketa)")

# Raíces que sí son marcas de público infantil (se comparan sobre texto plegado: minúsculas y sin acentos).
_KIDS_TITLE_RE = re.compile(
    r"\b(?:infantil|famili|haur|olentzero|txotxongilo|ipuin[\s-]+kontaket|"
    r"kontu[\s-]?kontari|errege\s+mago)"
    r"|\b(?:ninos?|ninas?|umeentzat|cuentacuentos|titeres?|marionetas?)\b"
    r"|\breyes\s+magos?\b"
    r"|txiki\b"
)

# Franja de edad: «0-3 años», «4-6 urte», «entre 3 y 6 años», «de 4 a 10 años».
_KIDS_AGE_RANGE = r"(\d{1,2})\s*(?:-|–|—|a|y|eta)\s*(\d{1,2})\s*(?:anos?|urte\w*)\b"
_KIDS_TITLE_AGE_RE = re.compile(r"\(\s*" + _KIDS_AGE_RANGE + r"\s*\)")
_KIDS_DESC_AGE_RE = re.compile(r"(?<!\d)" + _KIDS_AGE_RANGE)

# Frases explícitas de público en la descripción. No se usan «en familia», «para toda la
# familia», «todos los públicos», «a partir de N años» ni «infantil» suelto (dan falsos positivos).
_KIDS_DESC_PHRASES_RE = re.compile(
    r"\bpublico\s+(?:infantil|familiar)\b"
    r"|\bactividad(?:es)?\s+familiar(?:es)?\b"
    r"|\bactividad(?:es)?\s+infantiles?\b"
    r"|\bdirigid[oa]s?\s+a\s+(?:ninos?|ninas?|familias?|publico\s+infantil)\b"
    r"|\bdirigid[oa]s?\s+al\s+publico\s+infantil\b"
)


def _age_range_ok(match: re.Match[str]) -> bool:
    start, end = int(match.group(1)), int(match.group(2))
    return start < end and end <= 12


def _kids_program_re(programs: Iterable[str] | None) -> re.Pattern[str] | None:
    names = []
    for name in programs or ():
        folded = fold(str(name))
        if folded and folded not in names:
            names.append(folded)
    if not names:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(name) for name in names) + r")(?!\w)")


def is_for_children(
    title_es: str | None,
    title_eu: str | None,
    desc_text: str | None,
    category: str | None,
    programs: Iterable[str] = (),
) -> tuple[bool, str | None]:
    """Marca «Con niños» (SPECS §3.7): (lo es, motivo para el log o None).

    Reglas conservadoras, en orden: categoría `infantiles`, marcas del título (ES o EU),
    frases explícitas o franja de edad (tope 12 años) en la descripción, y programas
    conocidos de `data/con_ninos.json`. El título con «premio», «concurso», «sariak» o
    «lehiaketa» nunca se marca. Las correcciones a mano mandan aparte (build_data).
    """
    titles = " | ".join(t for t in (fold(title_es or ""), fold(title_eu or "")) if t)
    if _KIDS_VETO_RE.search(titles):
        return False, None
    if category == "infantiles":
        return True, KIDS_REASON_CATEGORY
    if _KIDS_TITLE_RE.search(titles) or any(_age_range_ok(m) for m in _KIDS_TITLE_AGE_RE.finditer(titles)):
        return True, KIDS_REASON_TITLE
    desc = fold(desc_text or "")
    if _KIDS_DESC_PHRASES_RE.search(desc) or any(_age_range_ok(m) for m in _KIDS_DESC_AGE_RE.finditer(desc)):
        return True, KIDS_REASON_DESCRIPTION
    program_re = _kids_program_re(programs)
    if program_re and program_re.search(titles):
        return True, KIDS_REASON_PROGRAMS
    return False, None
