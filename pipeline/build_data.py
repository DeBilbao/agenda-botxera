#!/usr/bin/env python3
"""Genera site/data/agenda.json a partir de KulturKlik y de los feeds del Ayuntamiento de Bilbao.

Uso (SPECS §4.2):
  python3 pipeline/build_data.py --es <url|fichero> --eu <url|fichero>
      [--json <url|fichero>] [--json-eu <url|fichero>]
      [--ayuntamiento data/ayuntamiento]   # en vez de los cuatro anteriores: lo que sube el Mac
      [--kulturklik api|<directorio>|'']
      [--geobilbao <url|fichero>|'']   # capa Eventos de GeoBilbao, solo para ubicar (SPECS §4.5)
      [--correcciones data/correcciones.json]   # lugar corregido a mano por evento (SPECS §4.5)
      [--destacados data/destacados.json]       # grandes citas para «Destacado hoy» (SPECS §3.8)
      [--respaldo https://agendabotxera.eus/data/agenda.json]
      --out site/data/agenda.json [--offline] [--today AAAA-MM-DD]

«Publicar» (GitHub Actions) lo lanza en cada ejecución con --ayuntamiento, --offline y
--respaldo. Con --ayuntamiento, los ficheros municipales solo se usan si descarga.json
tiene 7 días o menos; `fecha_ayuntamiento` es el día de esa descarga.

Si falla KulturKlik, no se escribe nada y se sale con código 1, para que la web
siga mostrando los últimos datos buenos (SPECS §4.3). Con --respaldo, en ese caso
(y en cualquier otro en que no se pueda generar) se vuelve a escribir la agenda
publicada, con sus fichas, y se sale con código 0; si tampoco se puede, código 1.

Si falla el feed ES, o no trae eventos, se publica igualmente con KulturKlik y
con los eventos municipales de la última publicación que siguen vigentes, si
esa publicación es de hace 7 días o menos; si no, solo con KulturKlik. La raíz
guarda la fecha de esos datos municipales en `fecha_ayuntamiento` (SPECS §12,
11-12-2026). Sin KulturKlik (--kulturklik ''), un fallo del feed ES también
sale con código 1.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

from corrections import CorrectionsError, PlaceCorrection, load_corrections  # noqa: E402
import featured  # noqa: E402
import geobilbao  # noqa: E402
from geocode import Geocoder, deduce_place, in_bilbao, load_cache, load_places  # noqa: E402
import kulturklik  # noqa: E402
from match import match_events, match_sources  # noqa: E402
from normalize import (  # noqa: E402
    ALL_CATEGORIES,
    FALLBACK_CATEGORY,
    category_slug,
    clean_address,
    clean_district,
    clean_kk_title,
    clean_text,
    clean_title,
    extract_phones,
    fold,
    html_to_text,
    is_for_children,
    is_parade_title,
    is_program_title,
    is_route_title,
    KIDS_REASON_CATEGORY,
    KIDS_REASON_CORRECTION,
    KIDS_REASON_DESCRIPTION,
    KIDS_REASON_PROGRAMS,
    KIDS_REASON_TITLE,
    kk_category,
    kk_free,
    kk_language,
    merge_status,
    observations_html,
    parse_date,
    parse_day_hours,
    parse_free,
    parse_hours,
    parse_language,
    repair_url,
    sanitize_html,
    split_sold_out,
    title_from_json,
)
from sources import (  # noqa: E402
    MUNICIPAL_FILES,
    MUNICIPAL_SOURCES,
    SourceError,
    download_moment,
    parse_json_extras,
    parse_xml_events,
    read_source,
    valid_event_id,
)

TZ = ZoneInfo("Europe/Madrid")
PERMANENT_MIN_DAYS = 30  # SPECS §3.6: permanente si fin - inicio > 30 días
SCHEMA_VERSION = 2  # 2: índice + una ficha por evento (SPECS §4.4, fase 6)

DEFAULT_SOURCES = MUNICIPAL_SOURCES
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PLACES = REPO_ROOT / "data" / "lugares.json"
DEFAULT_GEOCACHE = REPO_ROOT / "data" / "geocache.json"
DEFAULT_CORRECTIONS = REPO_ROOT / "data" / "correcciones.json"
DEFAULT_CON_NINOS = REPO_ROOT / "data" / "con_ninos.json"
DEFAULT_DESTACADOS = REPO_ROOT / "data" / "destacados.json"

SOURCE_INFO = {
    "nombre": "Ayuntamiento de Bilbao — Open Data",
    "url": "https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural",
    "licencia": "CC BY 3.0 ES",
}
KK_SOURCE_INFO = {
    "nombre": "Kulturklik — Gobierno Vasco",
    "url": "https://opendata.euskadi.eus/api-culture/?api=culture_events",
    "licencia": "CC BY 4.0",
}
# Las imágenes solo se enlazan desde este dominio (excepción de la CSP, SPECS §2.2 y §6)
KK_IMAGE_PREFIX = "https://opendata.euskadi.eus/"


@dataclass
class Report:
    """Resumen de la ejecución para el log y $GITHUB_STEP_SUMMARY."""

    total_es: int = 0
    published: int = 0
    without_eu: list[str] = field(default_factory=list)
    unknown_categories: set[str] = field(default_factory=set)
    invalid_dates: list[str] = field(default_factory=list)
    expired: int = 0
    duplicates: int = 0
    with_coords: int = 0
    without_coords: list[str] = field(default_factory=list)
    nominatim_requests: int = 0
    kk_in_window: int | None = None  # None = KulturKlik no se ha usado
    kk_published: int = 0
    matches: list[tuple[str, list[str]]] = field(default_factory=list)  # título XML → títulos KulturKlik
    municipal_only: list[str] = field(default_factory=list)
    multi_venue: int = 0
    deduced: list[tuple[str, str]] = field(default_factory=list)  # título → lugar deducido del texto
    geobilbao_permits: int | None = None  # None = capa Eventos de GeoBilbao no usada
    geobilbao_placed: list[tuple[str, str]] = field(default_factory=list)  # título → espacio de GeoBilbao
    geobilbao_multi: list[str] = field(default_factory=list)
    geobilbao_ambiguous: list[str] = field(default_factory=list)
    corrections_loaded: bool = False  # hay data/correcciones.json
    corrections_applied: list[tuple[str, str]] = field(default_factory=list)  # título → lugar (o «sin lugar»)
    corrections_stale: list[tuple[str, str]] = field(default_factory=list)  # (id, título) que ya no salen
    kids_marked: int = 0
    kids_reasons: dict[str, int] = field(default_factory=dict)
    kids_by_description: list[str] = field(default_factory=list)
    kids_by_programs: list[str] = field(default_factory=list)
    kids_corrections_applied: list[tuple[str, bool]] = field(default_factory=list)
    kids_corrections_stale: list[tuple[str, str]] = field(default_factory=list)
    featured: list[tuple[str, str]] = field(default_factory=list)  # (cita, id del evento destacado)
    featured_corrections_applied: list[str] = field(default_factory=list)  # títulos con destacado: false
    featured_corrections_stale: list[tuple[str, str]] = field(default_factory=list)
    saved_municipal: tuple[str, int, int] | None = None  # feed ES caído: (fecha, reutilizados, terminados)
    warnings: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [
            f"- Eventos en el feed ES: {self.total_es}",
            f"- Eventos publicados: {self.published}",
            f"- Sin pareja en EU (textos en castellano): {len(self.without_eu)}",
            f"- Duplicados descartados: {self.duplicates}",
            f"- Terminados descartados: {self.expired}",
            f"- Con fechas no válidas (descartados): {len(self.invalid_dates)}",
            f"- Con coordenadas: {self.with_coords} · peticiones a Nominatim: {self.nominatim_requests}",
        ]
        if self.without_coords:
            out.append(f"- Lugares sin coordenadas ({len(self.without_coords)}): {'; '.join(self.without_coords)}")
        if self.unknown_categories:
            out.append(f"- Categorías desconocidas: {', '.join(sorted(self.unknown_categories))}")
        if self.kk_in_window is not None:
            out.append(f"- KulturKlik: {self.kk_in_window} eventos de hoy a {kulturklik.WINDOW_DAYS} días, "
                       f"{self.kk_published} publicados")
            out.append(f"- Emparejados: {len(self.matches)} eventos del XML ↔ "
                       f"{sum(len(k) for _, k in self.matches)} de KulturKlik (gana KulturKlik)")
            out += [f"  - «{m}» → {' · '.join(f'«{k}»' for k in kk)}" for m, kk in self.matches]
            out.append(f"- Solo en el XML (se publican tal cual): {len(self.municipal_only)}")
            out += [f"  - «{m}»" for m in self.municipal_only]
            out.append(f"- En varios lugares (programas e itinerantes): {self.multi_venue}")
            out.append(f"- Lugar deducido del título o la descripción: {len(self.deduced)}")
            out += [f"  - «{t}» → {p}" for t, p in self.deduced]
        if self.corrections_loaded:
            out.append(f"- Correcciones: {len(self.corrections_applied)} aplicadas")
            out += [f"  - «{t}» → {p}" for t, p in self.corrections_applied]
            if self.corrections_stale:
                out.append(f"- Correcciones caducadas (el evento ya no sale; bórralas a mano de data/correcciones.json): "
                           f"{len(self.corrections_stale)}")
                out += [f"  - {i} «{t}»" for i, t in self.corrections_stale]
        reasons = self.kids_reasons
        out.append(
            f"- Con niños: {self.kids_marked} eventos "
            f"(título {reasons.get(KIDS_REASON_TITLE, 0)}, "
            f"descripción {reasons.get(KIDS_REASON_DESCRIPTION, 0)}, "
            f"categoría {reasons.get(KIDS_REASON_CATEGORY, 0)}, "
            f"programas {reasons.get(KIDS_REASON_PROGRAMS, 0)}, "
            f"correcciones {reasons.get(KIDS_REASON_CORRECTION, 0)})"
        )
        if self.kids_by_description:
            out.append(f"- Con niños por la descripción (los más dudosos): {len(self.kids_by_description)}")
            out += [f"  - «{t}»" for t in self.kids_by_description]
        if self.kids_by_programs:
            out.append(f"- Con niños por programas: {len(self.kids_by_programs)}")
            out += [f"  - «{t}»" for t in self.kids_by_programs]
        if self.kids_corrections_applied:
            out.append(f"- Correcciones «con_ninos»: {len(self.kids_corrections_applied)} aplicadas")
            out += [f"  - «{t}» → {'con niños' if v else 'sin niños'}" for t, v in self.kids_corrections_applied]
        if self.kids_corrections_stale:
            out.append("- Correcciones «con_ninos» caducadas (el evento ya no sale; bórralas a mano de "
                       f"data/correcciones.json): {len(self.kids_corrections_stale)}")
            out += [f"  - {i} «{t}»" for i, t in self.kids_corrections_stale]
        out.append(f"- Destacados: {len(self.featured)}"
                   + (f" ({', '.join(f'{c} → {i}' for c, i in self.featured)})" if self.featured else ""))
        if self.featured_corrections_applied:
            out.append(f"- Correcciones «destacado»: {len(self.featured_corrections_applied)} aplicadas")
            out += [f"  - «{t}» → sin destacar" for t in self.featured_corrections_applied]
        if self.featured_corrections_stale:
            out.append("- Correcciones «destacado» caducadas (el evento ya no sale; bórralas a mano de "
                       f"data/correcciones.json): {len(self.featured_corrections_stale)}")
            out += [f"  - {i} «{t}»" for i, t in self.featured_corrections_stale]
        if self.geobilbao_permits is not None:
            out.append(f"- GeoBilbao (capa Eventos, {self.geobilbao_permits} permisos): "
                       f"{len(self.geobilbao_placed)} ubicados, {len(self.geobilbao_multi)} en varios lugares, "
                       f"{len(self.geobilbao_ambiguous)} ambiguos (sin ubicación)")
            out += [f"  - «{t}» → {p}" for t, p in self.geobilbao_placed]
            out += [f"  - «{t}» → varios lugares" for t in self.geobilbao_multi]
            out += [f"  - «{t}» → ambiguo" for t in self.geobilbao_ambiguous]
        if self.saved_municipal:
            day, kept, expired = self.saved_municipal
            out.append(f"- ⚠️ Sin feed municipal: se reutilizan {kept} eventos municipales de la publicación "
                       f"del {day} ({expired} terminados descartados)")
        out += [f"- ⚠️ {w}" for w in self.warnings]
        return out


def _bilingual(es: str | None, eu: str | None) -> dict[str, str] | None:
    if not es and not eu:
        return None
    return {"es": es or eu, "eu": eu or es}


def _description(event: dict, json_extra: dict) -> tuple[str | None, list[dict[str, str]]]:
    """Observaciones (validadas contra el JSON) + info, saneadas."""
    obs_html, obs_links = sanitize_html(observations_html(event.get("observaciones"), json_extra.get("observaciones")))
    info_html, info_links = sanitize_html(event.get("info"))
    combined = (obs_html or "") + (info_html or "")
    links: list[dict[str, str]] = []
    for link in obs_links + info_links:
        if all(link["url"] != known["url"] for known in links):
            links.append(link)
    return combined or None, links


# Campos añadidos en la fase 6 (SPECS §4.4). Los eventos municipales los llevan vacíos.
_EXTRA_FIELDS_DEFAULT = {"estado": None, "precio": None, "entradas_url": None, "web_url": None, "imagenes": []}
# Los calcula locate_events: varios lugares (sin lugar único) y lugar deducido del texto.
_PLACE_FLAGS_DEFAULT = {"varios_lugares": False, "lugar_deducido": False}


def build_event(es: dict, eu: dict | None, extras_es: dict, extras_eu: dict, report: Report) -> dict | None:
    """Normaliza un evento ES (y su pareja EU) al modelo de SPECS §4.4."""
    start, end = parse_date(es["fechaDesde"]), parse_date(es["fechaHasta"])
    if start is None and end is None:
        report.invalid_dates.append(es["id"])
        return None
    start, end = start or end, end or start
    if end < start:
        start, end = end, start

    category = category_slug(es["tipo"])
    if category is None:
        report.unknown_categories.add(clean_text(es["tipo"]) or "(vacía)")
        category = FALLBACK_CATEGORY

    eu = eu or {}
    json_es = extras_es.get(es["id"], {})
    json_eu = extras_eu.get(eu.get("id", ""), {})
    place_es, place_eu = clean_text(es["lugar"]), clean_text(eu.get("lugar"))
    title_es = clean_title(title_from_json(es["titulo"], json_es.get("titulo")), place_es)
    title_eu = clean_title(title_from_json(eu.get("titulo"), json_eu.get("titulo")), place_eu or place_es)

    desc_es, links_es = _description(es, json_es)
    desc_eu, links_eu = _description(eu, json_eu)

    phones = extract_phones(" ".join([html_to_text(desc_es), html_to_text(desc_eu)]))

    hour_text = clean_text(es["hora"])
    hour_start, hour_end = parse_hours(hour_text)
    district = next((d for d in (clean_district(x) for x in es["distritos"]) if d), None)

    return {
        "id": es["id"],
        "id_eu": eu.get("id") or None,
        "categoria": category,
        "titulo": _bilingual(title_es, title_eu),
        "lugar": _bilingual(place_es, place_eu),
        "direccion": _bilingual(clean_address(es["direccion"]), clean_address(eu.get("direccion"))),
        "distrito": district,
        "coords": None,  # lo rellena geocode.Geocoder
        "inicio": start.isoformat(),
        "fin": end.isoformat(),
        "permanente": (end - start).days > PERMANENT_MIN_DAYS,
        "hora_texto": hour_text,
        "hora_texto_eu": None,
        "hora_inicio": hour_start,
        "hora_fin": hour_end,
        "horas_dia": parse_day_hours(hour_text, start, end),
        "gratuito": parse_free(es["leyenda_tipo"]),
        "idioma": parse_language(es["leyenda_idioma"]),
        "con_ninos": False,
        "descripcion_html": _bilingual(desc_es, desc_eu),
        "enlaces": {"es": links_es or links_eu, "eu": links_eu or links_es},
        "telefonos": phones,
        "organiza": _bilingual(clean_text(es["organiza"]), clean_text(eu.get("organiza"))),
        "programa_url": repair_url(es["programa"]),
        "ficha_url": _bilingual(repair_url(es["parametros"]), repair_url(eu.get("parametros"))),
        **_EXTRA_FIELDS_DEFAULT,
        **_PLACE_FLAGS_DEFAULT,
        "fuente": "ayuntamiento",
    }



def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def build_kk_event(item: dict, report: Report) -> dict | None:
    """Normaliza un evento de KulturKlik al modelo de SPECS §4.4 (+ campos de la fase 6)."""
    dates = kulturklik.event_dates(item)
    if dates is None:
        report.invalid_dates.append(str(item.get("id")))
        return None
    start, end = (date.fromisoformat(d) for d in dates)

    place_es, place_eu = clean_text(item.get("establishmentEs")), clean_text(item.get("establishmentEu"))
    title_es, status_es = clean_kk_title(item.get("nameEs"), place_es)
    title_eu, status_eu = clean_kk_title(item.get("nameEu"), place_eu or place_es)
    if not title_es and not title_eu:
        return None

    category = kk_category(_int(item.get("type")), item.get("nameEs"), place_es)

    desc_es, links_es = sanitize_html(item.get("descriptionEs"))
    desc_eu, links_eu = sanitize_html(item.get("descriptionEu"))
    for links, url, name in ((links_es, item.get("urlEventEs"), item.get("urlNameEs")),
                             (links_eu, item.get("urlEventEu"), item.get("urlNameEu"))):
        url = repair_url(url)
        if url and all(url != known["url"] for known in links):
            links.append({"url": url, "texto": clean_text(name) or url})

    hour_text = clean_text(item.get("openingHoursEs"))
    hour_text_eu = clean_text(item.get("openingHoursEu"))
    if not hour_text_eu or hour_text_eu == hour_text:
        hour_text_eu = None
    hour_start, hour_end = parse_hours(hour_text)
    # «15 € (AGOTADAS)»: la marca pasa al estado. Un pase agotado de varios («viernes AGOTADAS») no.
    price_es, sold_out_es = split_sold_out(item.get("priceEs"))
    price_eu, sold_out_eu = split_sold_out(item.get("priceEu"))
    images = [img.get("imageUrl") for img in item.get("images") or [] if isinstance(img, dict)]

    return {
        "id": str(item["id"]),
        "id_eu": None,
        "categoria": category,
        "titulo": _bilingual(title_es, title_eu),
        "lugar": _bilingual(place_es, place_eu),
        "direccion": None,  # KulturKlik no trae dirección; sus coordenadas son las del municipio y no se usan
        "distrito": None,
        "coords": None,
        "inicio": start.isoformat(),
        "fin": end.isoformat(),
        "permanente": (end - start).days > PERMANENT_MIN_DAYS,
        "hora_texto": hour_text,
        "hora_texto_eu": hour_text_eu,
        "hora_inicio": hour_start,
        "hora_fin": hour_end,
        "horas_dia": None,
        "gratuito": kk_free(price_es),
        "idioma": kk_language(item.get("language")),
        "con_ninos": False,
        "descripcion_html": _bilingual(desc_es, desc_eu),
        "enlaces": {"es": links_es or links_eu, "eu": links_eu or links_es},
        "telefonos": extract_phones(" ".join([html_to_text(desc_es), html_to_text(desc_eu)])),
        "organiza": _bilingual(clean_text(item.get("companyEs")), clean_text(item.get("companyEu"))),
        "programa_url": None,
        "ficha_url": None,  # se rellena con la ficha municipal si el evento empareja con el XML
        **_PLACE_FLAGS_DEFAULT,
        "fuente": "kulturklik",
        "estado": merge_status(status_es, status_eu, "agotado" if sold_out_es or sold_out_eu else None),
        "precio": _bilingual(price_es, price_eu),
        "entradas_url": _bilingual(repair_url(item.get("purchaseUrlEs")), repair_url(item.get("purchaseUrlEu"))),
        "web_url": _bilingual(repair_url(item.get("sourceUrlEs")), repair_url(item.get("sourceUrlEu"))),
        "imagenes": [url for url in images if isinstance(url, str) and url.startswith(KK_IMAGE_PREFIX)],
    }


def merge_sources(municipal: list[dict], kk_events: list[dict], report: Report) -> list[dict]:
    """Fusión (SPECS §4): si un evento del XML empareja, gana KulturKlik y se le añade
    la ficha municipal; si no, el evento del XML se publica tal cual."""
    matches = match_sources(municipal, kk_events)
    by_id = {e["id"]: e for e in kk_events}
    merged: list[dict] = []
    for event in municipal:
        found = matches.get(event["id"], [])
        partners = [by_id[i] for i, _ in found]
        if not partners:
            report.municipal_only.append(event["titulo"]["es"])
            merged.append(event)
            continue
        report.matches.append((event["titulo"]["es"], [
            by_id[i]["titulo"]["es"] + (" (⚠️ solo por lugar, día y hora)" if reason == "lugar, día y hora" else "")
            for i, reason in found]))
        for kk in partners:
            kk["ficha_url"] = event["ficha_url"]
            # Datos que KulturKlik no tiene y el XML sí, del mismo evento
            kk["direccion"] = kk["direccion"] or event["direccion"]
            kk["lugar"] = kk["lugar"] or event["lugar"]
            kk["distrito"] = kk["distrito"] or event["distrito"]
    report.kk_published = len(kk_events)
    return merged + kk_events


# --- Respaldo si el feed municipal no responde (SPECS §12) ---------------------

MAX_SAVED_DAYS = 7  # más antiguos, los eventos municipales guardados no se reutilizan
_MUNICIPAL_EXTRAS = ("ficha_url", "direccion", "lugar", "distrito")


@dataclass
class SavedMunicipal:
    """Lo que aportó el XML municipal en la última publicación."""
    day: str                       # fecha del feed municipal de esa publicación
    events: list[dict]             # eventos solo municipales, sin los terminados
    extras: dict[str, dict]        # id KulturKlik → datos que le añadió el XML (ficha, lugar…)


def saved_municipal(out: Path, today: date, report: Report) -> SavedMunicipal | None:
    """Recupera los eventos municipales de la publicación anterior, si es reciente."""
    try:
        previous = load_agenda(out)
        day = previous.get("fecha_ayuntamiento", previous["fecha_feed"])
        age = (today - date.fromisoformat(day)).days if day else None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report.warnings.append(f"No se pueden reutilizar los eventos municipales anteriores ({exc}): solo KulturKlik")
        return None
    if age is None or age > MAX_SAVED_DAYS:
        report.warnings.append(f"Los eventos municipales guardados son del {day}, de hace más de "
                               f"{MAX_SAVED_DAYS} días: solo KulturKlik")
        return None
    municipal = [e for e in previous["eventos"] if e.get("fuente") == "ayuntamiento"]
    events = [e for e in municipal if e["fin"] >= today.isoformat()]
    # Un lugar deducido del texto no lo aportó el XML: se vuelve a deducir en cada ejecución.
    extras = {e["id"]: {k: None if k == "lugar" and e.get("lugar_deducido") else e.get(k) for k in _MUNICIPAL_EXTRAS}
              for e in previous["eventos"] if e.get("fuente") == "kulturklik" and e.get("ficha_url")}
    report.saved_municipal = (day, len(events), len(municipal) - len(events))
    return SavedMunicipal(day, events, extras)


@dataclass
class MunicipalFolder:
    """Los ficheros municipales en bruto que sube el Mac (data/ayuntamiento/, SPECS §4.6)."""
    day: date                      # día de la descarga, en Europe/Madrid
    sources: dict[str, str]        # es, eu, json, json_eu → ruta del fichero


def municipal_folder(folder: Path, today: date, report: Report) -> MunicipalFolder | None:
    """Los ficheros de `folder` si su descarga tiene MAX_SAVED_DAYS días o menos; si no, None
    (se publica solo con KulturKlik, como cuando el feed municipal no responde)."""
    try:
        day = download_moment(folder).astimezone(TZ).date()
    except SourceError as exc:
        report.warnings.append(f"Ficheros municipales: {exc}. Solo KulturKlik")
        return None
    age = (today - day).days
    if age > MAX_SAVED_DAYS:
        report.warnings.append(f"Ficheros municipales descargados el {day.isoformat()}, hace más de "
                               f"{MAX_SAVED_DAYS} días: solo KulturKlik")
        return None
    if age < 0:
        report.warnings.append(f"Ficheros municipales con fecha de descarga futura ({day.isoformat()}): solo KulturKlik")
        return None
    if age > 0:
        report.warnings.append(f"Ficheros municipales del {day.isoformat()} (el Mac no los ha subido hoy)")
    return MunicipalFolder(day, {key: str(folder / name) for key, name in MUNICIPAL_FILES.items()})


def load_children_programs(path: Path) -> tuple[str, ...]:
    """Nombres de programas o ciclos infantiles de data/con_ninos.json (SPECS §3.7)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"con_ninos.json no es JSON válido: {exc}") from exc
    items = data.get("programas") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(x, str) and x.strip() for x in items):
        raise ValueError("con_ninos.json: «programas» debe ser una lista de nombres")
    return tuple(dict.fromkeys(x.strip() for x in items))


def mark_children(events: list[dict], report: Report, corrections=None,
                  programs: tuple[str, ...] = ()) -> None:
    """Marca `con_ninos` y su motivo (SPECS §3.7). Las correcciones a mano mandan sobre la regla."""
    kids_corrections = getattr(corrections, "con_ninos", {}) if corrections is not None else {}
    corrected: set[str] = set()
    report.kids_marked = 0
    report.kids_reasons = {}
    report.kids_by_description = []
    report.kids_by_programs = []
    for event in events:
        titles = event.get("titulo") or {}
        title_es, title_eu = titles.get("es"), titles.get("eu")
        desc = event.get("descripcion_html") or {}
        desc_text = " ".join(text for text in (html_to_text(desc.get(lang)) for lang in ("es", "eu")) if text)
        is_kid, reason = is_for_children(title_es, title_eu, desc_text, event.get("categoria"), programs)
        title = title_es or title_eu or event.get("id", "")
        correction = kids_corrections.get(event.get("id"))
        if correction is not None:
            is_kid = bool(correction.con_ninos)
            reason = KIDS_REASON_CORRECTION if is_kid else None
            corrected.add(event["id"])
            report.kids_corrections_applied.append((title, correction.con_ninos))
        event["con_ninos"] = bool(is_kid)
        if is_kid:
            report.kids_marked += 1
            report.kids_reasons[reason] = report.kids_reasons.get(reason, 0) + 1
            if reason == KIDS_REASON_DESCRIPTION:
                report.kids_by_description.append(title)
            elif reason == KIDS_REASON_PROGRAMS:
                report.kids_by_programs.append(title)
    report.kids_corrections_stale = [(c.evento, c.titulo) for c in kids_corrections.values()
                                     if c.evento not in corrected]


def mark_featured(events: list[dict], report: Report, citas: tuple[featured.Cita, ...], today: date,
                  corrections=None) -> None:
    """«Destacado hoy» (SPECS §3.8): marca un evento por cita y día. Nunca crea eventos.
    Las correcciones `destacado: false` quitan un falso positivo."""
    vetoes = getattr(corrections, "destacado", {}) if corrections is not None else {}
    by_id = {e["id"]: e for e in events}
    report.featured = featured.mark_featured(events, citas, today, frozenset(vetoes))
    report.featured_corrections_applied = [
        (by_id[i]["titulo"] or {}).get("es") or i for i in vetoes if i in by_id]
    report.featured_corrections_stale = [(c.evento, c.titulo) for c in vetoes.values() if c.evento not in by_id]


def _sort_key(event: dict) -> tuple:
    return (event["permanente"], event["hora_inicio"] or "99:99", fold(event["titulo"]["es"] if event["titulo"] else ""), event["id"])


def is_multi_venue(event: dict) -> bool:
    """Sin un lugar único, y no por falta de datos. Solo si no tiene lugar ni dirección:
    los festivales, los desfiles y recorridos («Desfile Olentzero …») y los programas
    municipales (la Red de Caminantes)."""
    if event["lugar"] or event["direccion"]:
        return False
    if any(is_parade_title(t) for t in (event["titulo"] or {}).values()):
        return True
    if event["categoria"] == "festival":
        return True
    return event["fuente"] == "ayuntamiento" and event["categoria"] == "programas"


def _deducible(event: dict) -> bool:
    """Evento de KulturKlik sin lugar al que se le puede deducir uno: no en los de varios
    lugares ni en las rutas, cuyo texto nombra sitios de paso."""
    return (event["fuente"] == "kulturklik" and not event["lugar"] and not event["varios_lugares"]
            and not any(is_route_title(t) for t in (event["titulo"] or {}).values()))


def apply_correction(event: dict, correction: PlaceCorrection, places_by_id: dict[str, dict],
                     geocoder: Geocoder) -> str:
    """Aplica una corrección a mano (SPECS §4.5) y devuelve el nombre del lugar para el log.

    Con lugar: el nombre curado, sus coordenadas y su distrito (la dirección del feed no se
    toca); lo ha confirmado una persona, así que no es deducido. Con null: sin lugar ni ubicación.
    """
    event["varios_lugares"] = False
    event["lugar_deducido"] = False
    if correction.lugar is None:
        event["lugar"] = event["direccion"] = event["coords"] = event["distrito"] = None
        return "sin lugar"
    place = places_by_id[correction.lugar]
    event["lugar"] = _bilingual(place["nombre"], place.get("nombre_eu") or place["nombre"])
    # Directamente del lugar, sin pasar por find_place: la dirección del feed podría ser de otro.
    event["coords"] = place.get("coords")
    if event["coords"] is None:
        geocoder.mark_unresolved(event)
    event["distrito"] = (place.get("distrito") if event["coords"] else None) or event.get("distrito")
    return place["nombre"]


def place_from_geobilbao(events: list[dict], permits: list[geobilbao.Permit], report: Report,
                         skip: frozenset[str] = frozenset()) -> None:
    """Lugar, coordenadas y, a veces, hora de la capa Eventos de GeoBilbao para los eventos
    cortos de KulturKlik que siguen sin lugar (SPECS §4.5). Solo se copian el espacio, su
    centroide y la hora: ningún otro dato de la capa."""
    others = [e for e in events if e["lugar"]]
    for event in events:
        if event.get("id") in skip or not (_deducible(event) and geobilbao.eligible(event)):
            continue
        result = geobilbao.locate(event, permits, others)
        title = event["titulo"]["es"] if event["titulo"] else event["id"]
        if result is None:
            continue
        if result.ambiguo:
            report.geobilbao_ambiguous.append(title)
        elif result.varios:
            event["varios_lugares"] = True
            report.geobilbao_multi.append(title)
        else:
            event["lugar"] = _bilingual(result.lugar, result.lugar)
            event["coords"] = list(result.coords)
            event["distrito"] = None
            event["lugar_deducido"] = True
            if result.hora:
                event["hora_inicio"], event["hora_fin"] = result.hora
                event["hora_texto"] = "-".join(result.hora)
                event["hora_texto_eu"] = None
            report.geobilbao_placed.append((title, result.lugar))


def locate_events(events: list[dict], geocoder: Geocoder, report: Report,
                  permits: list[geobilbao.Permit] | None = None,
                  corrections: dict[str, PlaceCorrection] | None = None) -> None:
    """Lugar y coordenadas de cada evento (SPECS §4.5).

    Primero, las correcciones a mano de data/correcciones.json, por id exacto: mandan sobre
    todo lo demás, y el evento corregido no pasa por la deducción ni por GeoBilbao.
    Un evento de KulturKlik sin lugar toma el lugar curado que nombre su título o su
    descripción, si nombran exactamente uno (y queda marcado como deducido). Si no, y es un
    programa o una temporada (`is_program_title`), es de «Varios lugares». Si sigue sin
    lugar, se busca en la capa Eventos de GeoBilbao (place_from_geobilbao).
    """
    corrections = corrections or {}
    places_by_id = {place.get("id"): place for place in geocoder.places.values()}
    corrected: set[str] = set()
    for event in events:
        correction = corrections.get(event.get("id"))
        if correction:
            name = apply_correction(event, correction, places_by_id, geocoder)
            corrected.add(event["id"])
            report.corrections_applied.append((event["titulo"]["es"] if event["titulo"] else event["id"], name))
            continue
        event["varios_lugares"] = is_multi_venue(event)
        if _deducible(event):
            texts = [t for field_ in ("titulo", "descripcion_html") for t in (event[field_] or {}).values() if t]
            place = deduce_place([html_to_text(t) for t in texts], geocoder.places)
            if place:
                event["lugar"] = _bilingual(place["nombre"], place.get("nombre_eu") or place["nombre"])
                event["lugar_deducido"] = True
                report.deduced.append((event["titulo"]["es"] if event["titulo"] else event["id"], place["nombre"]))
            elif not event["direccion"] and any(is_program_title(t) for t in (event["titulo"] or {}).values()):
                # Programa o temporada sin lugar y sin un único lugar en el texto: se reparte por la ciudad
                event["varios_lugares"] = True
        event["coords"], event["distrito"] = geocoder.locate(event)
    report.corrections_stale = [(c.evento, c.titulo) for c in corrections.values() if c.evento not in corrected]
    if permits is not None:
        place_from_geobilbao(events, permits, report, skip=frozenset(corrected))
    report.multi_venue = sum(1 for e in events if e["varios_lugares"])


def build_agenda(
    es_events: list[dict],
    eu_events: list[dict],
    extras_es: dict[str, dict[str, str]],
    extras_eu: dict[str, dict[str, str]],
    today: date,
    now: datetime,
    report: Report,
    geocoder: Geocoder | None = None,
    kk_items: list[dict] | None = None,
    saved: SavedMunicipal | None = None,
    permits: list[geobilbao.Permit] | None = None,
    corrections: dict[str, PlaceCorrection] | None = None,
    municipal_day: date | None = None,
    children_programs: tuple[str, ...] = (),
    citas: tuple[featured.Cita, ...] = (),
) -> dict:
    """`municipal_day`: día en que se descargó el XML municipal (data/ayuntamiento/descarga.json);
    sin él, se da por descargado hoy."""
    report.total_es = len(es_events)
    pairs = match_events(es_events, eu_events) if eu_events else [None] * len(es_events)

    events: list[dict] = []
    seen: set[tuple] = set()
    for es, eu in zip(es_events, pairs):
        if eu is None:
            report.without_eu.append(es["id"])
        event = build_event(es, eu, extras_es, extras_eu, report)
        if event is None:
            continue
        if event["fin"] < today.isoformat():
            report.expired += 1
            continue
        key = (
            fold(event["titulo"]["es"]) if event["titulo"] else "",
            fold(event["lugar"]["es"]) if event["lugar"] else "",
            event["inicio"],
            event["fin"],
        )
        if key in seen:
            report.duplicates += 1
            continue
        seen.add(key)
        events.append(event)
    if saved:
        events += saved.events

    sources = [SOURCE_INFO]
    if kk_items is not None:
        report.kk_in_window = len(kk_items)
        kk_events = [e for e in (build_kk_event(item, report) for item in kk_items) if e]
        if saved:  # lo que el XML añadió a estos eventos en la publicación anterior
            for kk in kk_events:
                for key, value in saved.extras.get(kk["id"], {}).items():
                    kk[key] = kk[key] or value
        events = merge_sources(events, kk_events, report)
        sources = [KK_SOURCE_INFO, SOURCE_INFO]

    mark_children(events, report, corrections, children_programs)

    if geocoder:
        report.geobilbao_permits = None if permits is None else len(permits)
        locate_events(events, geocoder, report, permits, corrections)

    mark_featured(events, report, citas, today, corrections)

    events.sort(key=_sort_key)
    report.published = len(events)
    report.with_coords = sum(1 for e in events if e["coords"])
    if geocoder:
        report.without_coords = list(geocoder.unresolved)
        report.nominatim_requests = geocoder.requests
    return {
        "version": SCHEMA_VERSION,
        "generado": now.isoformat(timespec="seconds"),
        "fecha_feed": today.isoformat(),
        # Fecha del XML municipal usado: la de su descarga (hoy, si se ha descargado en esta
        # ejecución), la de la publicación anterior si no ha respondido (eventos reutilizados) o
        # null si no hay eventos municipales.
        "fecha_ayuntamiento": saved.day if saved else ((municipal_day or today).isoformat() if es_events else None),
        "fuente": SOURCE_INFO,  # se mantiene por compatibilidad con el frontend actual
        "fuentes": sources,
        "eventos": events,
    }


# --- Validación del modelo (SPECS §4.4) ---------------------------------------

_BILINGUAL_FIELDS = ("titulo", "lugar", "direccion", "descripcion_html", "organiza", "ficha_url",
                     "precio", "entradas_url", "web_url")


def validate_agenda(agenda: dict) -> list[str]:
    """Devuelve la lista de errores de esquema (vacía si todo es correcto)."""
    errors: list[str] = []
    for key in ("version", "generado", "fecha_feed", "fuente", "eventos"):
        if key not in agenda:
            errors.append(f"falta la clave raíz «{key}»")
    if "version" in agenda and agenda["version"] != SCHEMA_VERSION:
        errors.append(f"«version» debe ser {SCHEMA_VERSION}")
    if "generado" in agenda:
        try:
            datetime.fromisoformat(agenda["generado"])
        except (TypeError, ValueError):
            errors.append("«generado» no es una fecha ISO legible")
    if "fecha_feed" in agenda:
        try:
            date.fromisoformat(agenda["fecha_feed"])
        except (TypeError, ValueError):
            errors.append("«fecha_feed» no es AAAA-MM-DD")
    municipal_day = agenda.get("fecha_ayuntamiento")
    if municipal_day is not None:
        try:
            date.fromisoformat(municipal_day)
        except (TypeError, ValueError):
            errors.append("«fecha_ayuntamiento» debe ser null o AAAA-MM-DD")
    ids: set[str] = set()
    for event in agenda.get("eventos", []):
        eid = event.get("id", "?")
        if not valid_event_id(eid):
            errors.append(f"{eid!r}: id no válido; debe cumplir ^[A-Za-z0-9_-]{{1,64}}$")
        else:
            if eid in ids:
                errors.append(f"{eid}: id duplicado")
            ids.add(eid)
        for name in _BILINGUAL_FIELDS:
            value = event.get(name)
            if value is not None and not (isinstance(value, dict) and set(value) == {"es", "eu"}):
                errors.append(f"{eid}: «{name}» debe ser null o {{es, eu}}")
        links = event.get("enlaces")
        if not (isinstance(links, dict) and set(links) == {"es", "eu"}
                and all(isinstance(v, list) and all("url" in x and "texto" in x for x in v) for v in links.values())):
            errors.append(f"{eid}: «enlaces» debe ser {{es: [...], eu: [...]}}")
        if not event.get("titulo"):
            errors.append(f"{eid}: sin título")
        if event.get("categoria") not in ALL_CATEGORIES:
            errors.append(f"{eid}: categoría desconocida «{event.get('categoria')}»")
        for name in ("inicio", "fin"):
            try:
                date.fromisoformat(event.get(name, ""))
            except ValueError:
                errors.append(f"{eid}: «{name}» no es AAAA-MM-DD")
        coords = event.get("coords")
        if coords is not None and not (
            isinstance(coords, list) and len(coords) == 2 and all(isinstance(c, (int, float)) for c in coords)
            and in_bilbao(*coords)
        ):
            errors.append(f"{eid}: «coords» debe ser null o [lat, lon] dentro de Bilbao")
        if event.get("idioma") not in ("es", "eu", "bilingue", None):
            errors.append(f"{eid}: idioma no válido")
        if event.get("gratuito") not in (True, False, None):
            errors.append(f"{eid}: gratuito no válido")
        if "con_ninos" in event and not isinstance(event["con_ninos"], bool):
            errors.append(f"{eid}: «con_ninos» debe ser true o false")
        errors += [f"{eid}: {e}" for e in _featured_errors(event)]
        if event.get("fuente") not in ("ayuntamiento", "kulturklik"):
            errors.append(f"{eid}: fuente no válida")
        for name in _PLACE_FLAGS_DEFAULT:
            if event.get(name, False) not in (True, False):
                errors.append(f"{eid}: «{name}» debe ser true o false")
        if event.get("estado") not in ("aplazado", "cancelado", "agotado", None):
            errors.append(f"{eid}: estado no válido")
        images = event.get("imagenes")
        if not (isinstance(images, list) and all(isinstance(u, str) and u.startswith(KK_IMAGE_PREFIX) for u in images)):
            errors.append(f"{eid}: «imagenes» debe ser una lista de URLs de {KK_IMAGE_PREFIX}")
        for name in ("hora_inicio", "hora_fin"):
            value = event.get(name)
            if value is not None and not (len(value) == 5 and value[2] == ":"):
                errors.append(f"{eid}: «{name}» no es HH:MM")
        for name in ("hora_texto", "hora_texto_eu"):
            value = event.get(name)
            if value is not None and not isinstance(value, str):
                errors.append(f"{eid}: «{name}» debe ser null o cadena")
    return errors


def _featured_errors(event: dict) -> list[str]:
    """`destacado` e `imagen` son opcionales (solo los lleva el evento destacado, SPECS §4.4)."""
    errors: list[str] = []
    if "destacado" in event:
        value = event["destacado"]
        name = value.get("nombre") if isinstance(value, dict) else None
        days = value.get("dias") if isinstance(value, dict) else None
        ok = (isinstance(value, dict) and set(value) == {"cita", "nombre", "dias"}
              and isinstance(value["cita"], str) and value["cita"]
              and isinstance(name, dict) and set(name) == {"es", "eu"}
              and all(isinstance(v, str) and v for v in name.values())
              and isinstance(days, list) and days)
        if ok:
            try:
                ok = all(isinstance(d, str) and date.fromisoformat(d).isoformat() == d for d in days)
            except ValueError:
                ok = False
        if not ok:
            errors.append("«destacado» debe ser {cita, nombre: {es, eu}, dias: [AAAA-MM-DD, …]}")
    if "imagen" in event:
        value = event["imagen"]
        if value is not None and not (isinstance(value, str) and value.startswith(KK_IMAGE_PREFIX)):
            errors.append(f"«imagen» debe ser null o una URL de {KK_IMAGE_PREFIX}")
    return errors


# --- Salida: índice + fichas (SPECS §4.4) -------------------------------------------
#
# agenda.json lleva lo que necesitan la lista, los filtros, el mapa y la búsqueda.
# Lo pesado (descripción, enlaces…) va en una ficha por evento: eventos/<id>.json,
# que la web pide al abrir el detalle.

DETAIL_FIELDS = ("descripcion_html", "enlaces", "telefonos", "programa_url", "ficha_url",
                 "web_url", "entradas_url", "imagenes")
DETAILS_DIRNAME = "eventos"


def split_agenda(agenda: dict) -> tuple[dict, dict[str, dict]]:
    """(índice, {id: ficha}). La ficha lleva el id y los campos de DETAIL_FIELDS."""
    index_events, details = [], {}
    for event in agenda["eventos"]:
        index_events.append({k: v for k, v in event.items() if k not in DETAIL_FIELDS})
        details[event["id"]] = {"id": event["id"], **{k: event[k] for k in DETAIL_FIELDS if k in event}}
    return {**agenda, "eventos": index_events}, details


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def _write_atomic(path: Path, text: str) -> None:
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return  # sin cambios: no se reescribe
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def details_dir(out: Path) -> Path:
    return out.parent / DETAILS_DIRNAME


def write_agenda(agenda: dict, out: Path) -> None:
    """Escribe las fichas, después el índice y al final borra las fichas que sobran.

    Con ese orden, quien lea el índice (el nuevo o el anterior) encuentra sus fichas.
    """
    index, details = split_agenda(agenda)
    folder = details_dir(out).resolve()
    detail_paths: dict[str, Path] = {}
    for event_id in details:
        if not valid_event_id(event_id):
            raise ValueError(f"ID de evento no seguro: {event_id!r}")
        path = (folder / f"{event_id}.json").resolve()
        if path.parent != folder:
            raise ValueError(f"La ficha de «{event_id}» queda fuera de {folder}")
        detail_paths[event_id] = path
    stale_paths = []
    for path in folder.glob("*.json"):
        if path.resolve().parent != folder:
            raise ValueError(f"La ficha «{path}» queda fuera de {folder}")
        if path.stem not in details:
            stale_paths.append(path)
    folder.mkdir(parents=True, exist_ok=True)
    for event_id, detail in details.items():
        _write_atomic(detail_paths[event_id], _dump(detail))
    _write_atomic(out, _dump(index))
    for path in stale_paths:
        path.unlink()


def load_agenda(out: Path) -> dict:
    """Reconstruye la agenda completa (índice + fichas). Para tests y depuración."""
    index = json.loads(out.read_text(encoding="utf-8"))
    folder = details_dir(out)
    events = [{**event, **{k: v for k, v in json.loads((folder / f"{event['id']}.json").read_text(encoding="utf-8")).items()
                           if k != "id"}} for event in index["eventos"]]
    return {**index, "eventos": events}


# --- Respaldo sin repositorio: la agenda publicada (SPECS §4.3) ---------------------
#
# site/data/ no se versiona: la agenda la genera «Publicar» en cada ejecución. Si no se puede
# generar (KulturKlik caído…), se vuelve a publicar la que ya está en la web, con sus fichas,
# como hace tiempo.py con tiempo.json. Si tampoco se puede leer, el job falla y Pages sigue
# sirviendo el despliegue anterior: nunca se despliega una web sin datos.

PUBLISHED_AGENDA = "https://agendabotxera.eus/data/agenda.json"


def restore_published(url: str, out: Path, reader=read_source) -> dict:
    """Descarga el índice publicado y todas sus fichas, los valida y los escribe en `out`.

    Lanza SourceError, ValueError u OSError si falta algo: o la agenda entera, o nada.
    """
    stamp = f"t={int(time.time())}"  # sin la caché de Pages (unos 10 minutos)
    base = url.rsplit("/", 1)[0]
    index = json.loads(reader(f"{url}{'&' if '?' in url else '?'}{stamp}"))
    if not isinstance(index, dict) or not isinstance(index.get("eventos"), list):
        raise ValueError("el agenda.json publicado no tiene la forma esperada")
    events = []
    for event in index["eventos"]:
        event_id = event.get("id") if isinstance(event, dict) else None
        if not valid_event_id(event_id):
            raise ValueError(f"id de evento no válido en el agenda.json publicado: {event_id!r}")
        detail = json.loads(reader(f"{base}/{DETAILS_DIRNAME}/{event_id}.json?{stamp}"))
        if not isinstance(detail, dict) or detail.get("id") != event_id:
            raise ValueError(f"la ficha publicada de {event_id} no es válida")
        events.append({**event, **{k: v for k, v in detail.items() if k in DETAIL_FIELDS}})
    agenda = {**index, "eventos": events}
    errors = validate_agenda(agenda)
    if errors or not events:
        raise ValueError("la agenda publicada no es válida: " + ("; ".join(errors[:3]) if errors else "sin eventos"))
    write_agenda(agenda, out)
    return agenda


def _fall_back_to_published(url: str, out: Path, reader) -> int:
    try:
        agenda = restore_published(url, out, reader)
    except (SourceError, ValueError, OSError) as exc:
        message = f"No se ha podido generar la agenda ni recuperar la publicada ({url}): {exc}"
        print(f"::error::{message}")
        _append_summary([f"- ❌ {message}"])
        return 1
    message = (f"No se ha podido generar la agenda: se vuelve a publicar la del {agenda.get('generado')} "
               f"({len(agenda['eventos'])} eventos)")
    print(f"::warning::{message}")
    _append_summary([f"- ↩️ {message}"])
    return 0


# --- CLI ------------------------------------------------------------------------

def _load_optional(location: str | None, parser, label: str, report: Report):
    if not location:
        return None
    try:
        return parser(read_source(location))
    except SourceError as exc:
        report.warnings.append(f"{label}: {exc}. Se continúa sin esta fuente.")
        return None


def _write_summary(report: Report, ok: bool) -> None:
    status = "❌ No publicado"
    if ok:
        status = "✅ Publicado" + (" (sin el feed municipal de hoy)" if report.total_es == 0 else "")
    lines = ["## Agenda Botxera — datos", "", status, "", *report.lines()]
    print("\n".join(lines), file=sys.stderr)
    _append_summary(lines)


def _append_summary(lines: list[str]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None, *, reader=read_source) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ayuntamiento", type=Path,
                        help="carpeta con los ficheros municipales en bruto y descarga.json (data/ayuntamiento); "
                             "sustituye a --es, --eu, --json y --json-eu")
    parser.add_argument("--respaldo",
                        help=f"agenda.json publicado ({PUBLISHED_AGENDA}): si no se puede generar la agenda, "
                             "se vuelve a escribir esa, con sus fichas")
    parser.add_argument("--es", default=DEFAULT_SOURCES["es"], help="XML en castellano (URL o fichero)")
    parser.add_argument("--eu", default=DEFAULT_SOURCES["eu"], help="XML en euskera (URL o fichero)")
    parser.add_argument("--json", default=DEFAULT_SOURCES["json"], help="JSON ES, solo para recuperar formato ('' para omitir)")
    parser.add_argument("--json-eu", default=DEFAULT_SOURCES["json_eu"], help="JSON EU, solo para recuperar formato ('' para omitir)")
    parser.add_argument("--kulturklik", default="api",
                        help="KulturKlik: 'api', un directorio con las páginas en bruto, o '' para omitir")
    parser.add_argument("--out", default="site/data/agenda.json", help="fichero de salida")
    parser.add_argument("--offline", action="store_true", help="sin peticiones a Nominatim: solo lugares.json y la caché")
    parser.add_argument("--lugares", type=Path, default=DEFAULT_PLACES, help="lugares curados (JSON)")
    parser.add_argument("--geocache", type=Path, default=DEFAULT_GEOCACHE, help="caché de Nominatim (JSON)")
    parser.add_argument("--geobilbao", default=geobilbao.URL,
                        help="capa Eventos de GeoBilbao (URL o fichero), para ubicar eventos de KulturKlik sin lugar ('' para omitir)")
    parser.add_argument("--correcciones", type=Path, default=DEFAULT_CORRECTIONS,
                        help="correcciones a mano por evento (JSON); si no existe, no se aplica ninguna")
    parser.add_argument("--con-ninos", dest="con_ninos", type=Path, default=DEFAULT_CON_NINOS,
                        help="programas y ciclos infantiles conocidos (JSON)")
    parser.add_argument("--destacados", type=Path, default=DEFAULT_DESTACADOS,
                        help="grandes citas del año para «Destacado hoy» (JSON)")
    parser.add_argument("--today", type=date.fromisoformat, help="fecha de referencia AAAA-MM-DD (Europe/Madrid por defecto)")
    args = parser.parse_args(argv)

    code = generate(args)
    if code != 0 and args.respaldo:
        return _fall_back_to_published(args.respaldo, Path(args.out), reader)
    return code


def generate(args: argparse.Namespace) -> int:
    report = Report()
    now = datetime.now(TZ)
    today = args.today or now.date()

    municipal: MunicipalFolder | None = None
    locations: dict[str, str] | None = {"es": args.es, "eu": args.eu, "json": args.json, "json_eu": args.json_eu}
    if args.ayuntamiento:
        municipal = municipal_folder(args.ayuntamiento, today, report)
        locations = municipal.sources if municipal else None

    es_stats = {"no_validos": 0}
    try:
        if locations is None:
            raise SourceError("sin ficheros municipales recientes")
        es_events = parse_xml_events(read_source(locations["es"]), stats=es_stats)
        if es_stats["no_validos"]:
            report.warnings.append(f"Feed ES: {es_stats['no_validos']} eventos descartados por ID no válido")
        if not es_events:
            raise SourceError("no trae eventos")
    except SourceError as exc:
        report.warnings.append(f"Feed ES: {exc}")
        if not args.kulturklik:  # sin KulturKlik no hay nada que publicar
            _write_summary(report, ok=False)
            return 1
        es_events = []

    eu_events: list[dict] = []
    extras_es: dict = {}
    extras_eu: dict = {}
    eu_stats = {"no_validos": 0}
    if es_events:
        eu_events = _load_optional(locations["eu"], lambda raw: parse_xml_events(raw, stats=eu_stats), "Feed EU",
                                   report) or []
        if eu_stats["no_validos"]:
            report.warnings.append(f"Feed EU: {eu_stats['no_validos']} eventos descartados por ID no válido")
        extras_es = _load_optional(locations["json"], parse_json_extras, "JSON ES", report) or {}
        extras_eu = _load_optional(locations["json_eu"], parse_json_extras, "JSON EU", report) or {}

    kk_items = None
    if args.kulturklik:
        reader = (kulturklik.api_reader() if args.kulturklik == "api"
                  else kulturklik.directory_reader(Path(args.kulturklik)))
        try:
            fetched = kulturklik.fetch_events(today, reader)
        except SourceError as exc:
            report.warnings.append(f"KulturKlik: {exc}")
            _write_summary(report, ok=False)
            return 1
        kk_items = fetched.events
        report.warnings += [f"KulturKlik: {w}" for w in fetched.warnings]

    try:
        places = load_places(args.lugares)
    except (OSError, ValueError) as exc:  # sin lugares no se pueden aplicar las correcciones
        report.warnings.append(f"Lugares: {exc}")
        _write_summary(report, ok=False)
        return 1

    cache_broken = False
    try:
        cache = load_cache(args.geocache)
    except (OSError, ValueError) as exc:
        report.warnings.append(f"Caché de Nominatim: {exc}. Se continúa con la caché vacía.")
        cache = {}
        cache_broken = True
    geocoder = Geocoder(places=places, cache=cache, offline=args.offline, today=today.isoformat(),
                        cache_broken=cache_broken)

    try:
        corrections = load_corrections(args.correcciones, {p.get("id") for p in geocoder.places.values()} - {None})
    except (OSError, CorrectionsError) as exc:  # mejor no publicar que publicar sin la corrección
        report.warnings.append(f"Correcciones: {exc}")
        _write_summary(report, ok=False)
        return 1
    report.corrections_loaded = corrections is not None

    try:
        children_programs = load_children_programs(args.con_ninos)
    except (OSError, ValueError) as exc:
        report.warnings.append(f"Con niños: {exc}")
        _write_summary(report, ok=False)
        return 1

    try:
        citas = featured.load_citas(args.destacados)
    except (OSError, ValueError) as exc:
        report.warnings.append(f"Destacados: {exc}")
        _write_summary(report, ok=False)
        return 1

    # Feed ES caído (y KulturKlik bien): se reutilizan los eventos municipales de la última publicación.
    # Con --ayuntamiento no: el respaldo son los propios ficheros en bruto, de hasta MAX_SAVED_DAYS días.
    saved = saved_municipal(Path(args.out), today, report) if not es_events and not args.ayuntamiento else None
    # Si GeoBilbao no responde, se publica igual, sin este paso
    permits = None
    if kk_items is not None:
        permits = _load_optional(args.geobilbao, lambda raw: geobilbao.parse_permits(raw, in_bilbao), "GeoBilbao", report)
    agenda = build_agenda(es_events, eu_events, extras_es, extras_eu, today, now, report, geocoder, kk_items, saved,
                          permits, corrections, municipal_day=municipal.day if municipal else None,
                          children_programs=children_programs, citas=citas)
    errors = validate_agenda(agenda)
    if errors or not agenda["eventos"]:
        report.warnings += errors or ["Ningún evento válido tras normalizar"]
        _write_summary(report, ok=False)
        return 1

    out = Path(args.out)
    write_agenda(agenda, out)
    geocoder.save_cache(args.geocache)
    _write_summary(report, ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
