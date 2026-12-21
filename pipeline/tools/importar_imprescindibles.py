"""Importa los «Imprescindibles» y «Comer y beber» para la pestaña «Planes» (SPECS §2, §4.4, §7.3).

Se ejecuta a mano, desde el editor local o desde la cola de lugares (cola_lugares.py):

    python3 pipeline/tools/importar_imprescindibles.py                  # descarga y escribe
    python3 pipeline/tools/importar_imprescindibles.py --rdf FICHERO    # con un RDF ya descargado
    python3 pipeline/tools/importar_imprescindibles.py --wikimedia      # y las fichas ampliadas
    python3 pipeline/tools/importar_imprescindibles.py --wikimedia --solo bar-mugi,cork
                                                    # solo esas fichas; las demás no se tocan

Las entradas de la selección con `rdf` salen del RDF del Ayuntamiento (abajo). Las que no lo tienen
(lugares de la cola: bares, restaurantes, sitios de copas o lugares que no están en el RDF) traen
sus propias `coords` y `coords_origen` (`osm:<tipo>/<id>` o `usuario:enlace-mapa`), y su fuente es
«Selección de Agenda Botxera» (con OpenStreetMap si `osm`). Cualquiera puede llevar `nota`
(«Por qué ir») y `nota_eu`, `web` (la que pega DeBilbao manda sobre la de la ficha ampliada) y
`fotos_propias` (fotos de DeBilbao, CC BY 4.0, ya copiadas en site/planes/fotos/ por la cola); las de
la cola, también `horario`, `telefono`, `cocina`, `terraza` y `accesible` (de OSM).

Lee «Lugares de interés turístico» del Ayuntamiento (Open Data Bilbao, CC BY 3.0 ES) en RDF (el
CSV llega vacío) con una sola petición, y se queda con la selección curada a mano de
data/imprescindibles.json: nombres, categoría y dirección salen de ahí, no del RDF (que los trae
en mayúsculas y a veces anticuados). Coordenadas: las de data/lugares.json si el lugar está allí
(verificadas en OSM o GeoBilbao); si no, las del RDF, que vienen en UTM ED50 huso 30 con los ejes
cambiados de nombre (`northing` trae la X y `easting`, la Y) y se pasan a WGS84 aquí
(docs/informes/lugares-interes-turistico.md). Escribe site/planes/imprescindibles.json. Si algo no
cuadra, no escribe nada.

Con --wikimedia, para los lugares con `qid` escribe además la ficha ampliada
(site/planes/fichas/<id>.json: texto de Wikipedia es/eu, foto de Commons, web, año y arquitectos;
ver wikimedia.py) y copia las fotos a site/planes/fotos/. Si falla la red o llega algo roto, no
escribe nada. Sin --wikimedia, fichas y fotos no se tocan y el índice marca `"ficha": true` en los
lugares cuya ficha ya existe con el mismo QID.

imprescindibles.json no lleva ?v= y la web lo pide network-first: no hace falta subir VERSION.
Las fichas y las fotos se guardan cache-first por URL; el nombre de cada foto lleva un hash corto.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fotos_propias  # noqa: E402
import osm_lugar  # noqa: E402
import wikimedia  # noqa: E402
from sources import SourceError, read_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "planes" / "imprescindibles.json"
SELECTION = ROOT / "data" / "imprescindibles.json"
PLACES = ROOT / "data" / "lugares.json"
FICHAS = ROOT / "site" / "planes" / "fichas"
FOTOS = ROOT / "site" / "planes" / "fotos"

RDF_URL = "https://www.bilbao.eus/bilbaoopendata/turismo/lugares_interes_turistico.rdf"
FUENTE = "Ayuntamiento de Bilbao — Open Data"
FUENTE_URL = "https://datos.gob.es/es/catalogo/l01480209-lugares-de-interes-turistico"
LICENCIA = "CC BY 3.0 ES"
ACTUALIZADO_FUENTE = "2024-03-17"  # «modified» de la ficha en datos.gob.es (consultada el 13-12-2026)

CATEGORIES = ("museo", "iglesia", "arquitectura", "bar", "restaurante", "copas")
# Tipo de plan de cada categoría: los Imprescindibles y «Comer y beber».
TYPE_OF = {"museo": "imprescindible", "iglesia": "imprescindible", "arquitectura": "imprescindible",
           "bar": "comer", "restaurante": "comer", "copas": "comer"}
SELECTION_SOURCE = "Selección de Agenda Botxera"
ORIGIN_RE = re.compile(r"^(?:osm:(?:node|way|relation)/\d+|usuario:enlace-mapa)$")
OSM_RE = re.compile(r"^(?:node|way|relation)/\d+$")
NOTE_MAX = 400
PHONE_RE = re.compile(r"^\+34 [6789]\d{2} \d{3} \d{3}$")
ACCESSIBLE = ("si", "parcial")
ADDRESS_ORIGINS = ("osm", "osm-portal-cercano", "enlace-mapa")  # las de OSM se citan en la ficha
# Recuadro de validación de coordenadas (SPECS §4.5).
BOX = {"lat": (43.21, 43.30), "lon": (-3.02, -2.87)}
# Por encima de esta distancia entre el RDF y lugares.json, se avisa en el resumen.
WARN_M = 50

QID_RE = re.compile(r"^Q[1-9]\d*$")
# Las fichas y fotos de los Destacados (importar_destacados.py) comparten carpetas: nunca se tocan aquí.
CITA_PREFIX = "cita-"

RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

Point = tuple[float, float]


class ImportError_(Exception):
    pass


def ed50_utm_to_wgs84(x: float, y: float, zone: int = 30) -> Point:
    """UTM ED50 (elipsoide internacional de 1924) → WGS84, con una traslación de tres parámetros
    (−87, −98, −121 m). Precisión de unos 10–25 m: suficiente para un marcador."""
    a, f, k0 = 6378388.0, 1 / 297.0, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    x -= 500000.0
    lon0 = math.radians(zone * 6 - 183)
    mu = (y / k0) / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p1 = (mu + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
          + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
          + (151 * e1**3 / 96) * math.sin(6 * mu) + (1097 * e1**4 / 512) * math.sin(8 * mu))
    n1 = a / math.sqrt(1 - e2 * math.sin(p1) ** 2)
    t1 = math.tan(p1) ** 2
    c1 = ep2 * math.cos(p1) ** 2
    r1 = a * (1 - e2) / (1 - e2 * math.sin(p1) ** 2) ** 1.5
    d = x / (n1 * k0)
    lat = p1 - (n1 * math.tan(p1) / r1) * (
        d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * ep2) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * ep2 - 3 * c1**2) * d**6 / 720)
    lon = lon0 + (d - (1 + 2 * t1 + c1) * d**3 / 6
                  + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * ep2 + 24 * t1**2) * d**5 / 120) / math.cos(p1)
    # Geográficas ED50 → cartesianas → traslación → geográficas GRS80.
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    cx = n * math.cos(lat) * math.cos(lon) - 87
    cy = n * math.cos(lat) * math.sin(lon) - 98
    cz = n * (1 - e2) * math.sin(lat) - 121
    a2, f2 = 6378137.0, 1 / 298.257222101
    e22 = f2 * (2 - f2)
    p = math.hypot(cx, cy)
    lat2 = math.atan2(cz, p * (1 - e22))
    for _ in range(6):
        n2 = a2 / math.sqrt(1 - e22 * math.sin(lat2) ** 2)
        lat2 = math.atan2(cz + e22 * n2 * math.sin(lat2), p)
    return math.degrees(lat2), math.degrees(math.atan2(cy, cx))


def haversine_m(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def parse_rdf(raw: bytes) -> dict[str, dict]:
    """Lugares del RDF por su nombre en castellano (sin espacios sobrantes): coordenadas (WGS84) y,
    tal como vienen, nombre en euskera, dirección y tipo (para el editor de la selección)."""
    root = ET.fromstring(raw)
    nodes = {d.get(f"{RDF}about"): d for d in root.findall(f"{RDF}Description")}
    places: dict[str, dict] = {}
    for about, node in nodes.items():
        if not about or not about.startswith("place/"):
            continue
        names, coords_ref, address, types = {}, None, "", []
        for child in node:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "name" and child.text:
                names[child.get(XML_LANG)] = child.text.strip()
            elif tag == "utmCoordinates":
                coords_ref = child.get(f"{RDF}resource")
            elif tag == "address" and child.text:
                address = child.text.strip()
            elif tag == "type":
                types.append((child.get(f"{RDF}resource") or "").rsplit("#", 1)[-1])
        coords_node = nodes.get(coords_ref)
        if "es" not in names or coords_node is None:
            raise ImportError_(f"{about}: sin nombre en castellano o sin coordenadas")
        values = {c.tag.rsplit("}", 1)[-1]: float(c.text) for c in coords_node if c.text}
        # Ejes cambiados de nombre: «northing» es la X y «easting», la Y.
        lat, lon = ed50_utm_to_wgs84(values["northing"], values["easting"])
        if names["es"] in places:
            raise ImportError_(f"Nombre repetido en el RDF: {names['es']}")
        places[names["es"]] = {"coords": (lat, lon), "eu": names.get("eu", ""), "direccion": address, "tipo": "/".join(types)}
    return places


def in_box(point: Point) -> bool:
    return BOX["lat"][0] <= point[0] <= BOX["lat"][1] and BOX["lon"][0] <= point[1] <= BOX["lon"][1]


def text_of(value) -> str:
    """Nombre en euskera: texto, o {"texto": …, "_revisar": true} si está pendiente de revisión."""
    if isinstance(value, dict):
        return str(value.get("texto") or "").strip()
    return str(value or "").strip()


def own_point(pid: str, entry: dict) -> tuple[Point, str]:
    """Coordenadas de una entrada sin RDF (cola de lugares)."""
    coords, origin = entry.get("coords"), entry.get("coords_origen", "")
    if not (isinstance(coords, list) and len(coords) == 2 and all(isinstance(c, (int, float)) for c in coords)):
        raise ImportError_(f"{pid}: sin «rdf», hacen falta «coords» [lat, lon]")
    if not ORIGIN_RE.match(str(origin)):
        raise ImportError_(f"{pid}: «coords_origen» debe ser osm:<tipo>/<id> o usuario:enlace-mapa")
    return (float(coords[0]), float(coords[1])), origin


def own_photos(pid: str, entry: dict) -> list[dict]:
    """Fotos de DeBilbao, ya validadas (el fichero lo escribe la cola de lugares)."""
    photos = entry.get("fotos_propias") or []
    if not isinstance(photos, list) or len(photos) > fotos_propias.MAX_PHOTOS:
        raise ImportError_(f"{pid}: «fotos_propias» debe ser una lista de {fotos_propias.MAX_PHOTOS} fotos como mucho")
    out = []
    for photo in photos:
        if not (isinstance(photo, dict) and re.fullmatch(rf"planes/fotos/{re.escape(pid)}-[0-9a-f]{{8}}\.jpg", str(photo.get("src")))
                and all(type(photo.get(k)) is int and 0 < photo[k] <= fotos_propias.MAX_SIDE for k in ("ancho", "alto"))
                and photo.get("autor") == fotos_propias.AUTOR and photo.get("licencia") == fotos_propias.LICENCIA):
            raise ImportError_(f"{pid}: foto propia mal descrita {photo!r}")
        out.append({"src": photo["src"], "ancho": photo["ancho"], "alto": photo["alto"], "autor": photo["autor"],
                    "licencia": photo["licencia"], "licencia_url": fotos_propias.LICENCIA_URL})
    return out


def extras(pid: str, entry: dict, own: bool) -> dict:
    """Nota, web y fotos propias (en todos) y, en los de la cola, horario, objeto de OSM, teléfono,
    cocina, terraza y accesibilidad, ya validados."""
    out = {}
    nota = str(entry.get("nota") or "").strip()
    nota_eu = str(entry.get("nota_eu") or "").strip()
    if len(nota) > NOTE_MAX or len(nota_eu) > NOTE_MAX:
        raise ImportError_(f"{pid}: la nota pasa de {NOTE_MAX} caracteres")
    if nota_eu and not nota:
        raise ImportError_(f"{pid}: hay nota en euskera sin la de castellano")
    if nota:
        out["nota"] = {"es": nota, **({"eu": nota_eu} if nota_eu else {})}
    web = str(entry.get("web") or "").strip()
    if web:
        if not web.startswith("https://"):
            raise ImportError_(f"{pid}: la web debe ser https")
        out["web"] = web
    photos = own_photos(pid, entry)
    if photos:
        out["fotos_propias"] = photos
    if not own:
        return out
    if entry.get("direccion_origen"):
        if entry["direccion_origen"] not in ADDRESS_ORIGINS:
            raise ImportError_(f"{pid}: «direccion_origen» debe ser {', '.join(ADDRESS_ORIGINS)}")
        out["direccion_origen"] = entry["direccion_origen"]
    if entry.get("telefono"):
        if not PHONE_RE.match(str(entry["telefono"])):
            raise ImportError_(f"{pid}: teléfono mal escrito «{entry['telefono']}» (+34 999 999 999)")
        out["telefono"] = entry["telefono"]
    if entry.get("cocina"):
        if not (isinstance(entry["cocina"], list) and set(entry["cocina"]) <= set(osm_lugar.CUISINES)):
            raise ImportError_(f"{pid}: cocina desconocida {entry['cocina']!r}")
        out["cocina"] = list(entry["cocina"])
    if entry.get("terraza") is True:
        out["terraza"] = True
    if entry.get("accesible"):
        if entry["accesible"] not in ACCESSIBLE:
            raise ImportError_(f"{pid}: «accesible» debe ser si o parcial")
        out["accesible"] = entry["accesible"]
    if entry.get("horario"):
        out["horario"] = str(entry["horario"])
    if entry.get("osm"):
        if not OSM_RE.match(str(entry["osm"])):
            raise ImportError_(f"{pid}: «osm» debe ser node/<id>, way/<id> o relation/<id>")
        out["osm"] = entry["osm"]
    return out


def build(rdf: bytes | None, selection: dict, places: dict, now: datetime) -> tuple[dict, list[str]]:
    """Devuelve (imprescindibles.json, líneas del resumen). Lanza ImportError_ si algo no cuadra."""
    rdf_places = parse_rdf(rdf) if rdf else {}
    known = {p["id"]: p for p in places["lugares"]}
    items, summary, seen, qids = [], [], set(), {}
    for entry in selection["imprescindibles"]:
        pid = entry["id"]
        if pid in seen:
            raise ImportError_(f"Id repetido en la selección: {pid}")
        if pid.startswith(CITA_PREFIX):
            raise ImportError_(f"{pid}: el prefijo «{CITA_PREFIX}» es de los Destacados (importar_destacados.py)")
        seen.add(pid)
        qid = entry.get("qid")
        if qid is not None:
            if not QID_RE.match(str(qid)):
                raise ImportError_(f"{pid}: QID de Wikidata mal escrito «{qid}» (debe ser Q y un número)")
            if qid in qids:
                raise ImportError_(f"{pid}: el QID {qid} ya lo usa «{qids[qid]}»")
            qids[qid] = pid
        if "foto" in entry and not (entry["foto"] is False or (isinstance(entry["foto"], str) and entry["foto"].strip())):
            raise ImportError_(f"{pid}: «foto» debe ser el nombre de un fichero de Commons o false")
        if entry["categoria"] not in CATEGORIES:
            raise ImportError_(f"{pid}: categoría desconocida «{entry['categoria']}»")
        title = {"es": text_of(entry["titulo"].get("es")), "eu": text_of(entry["titulo"].get("eu"))}
        if not title["es"] or not title["eu"] or not entry.get("direccion"):
            raise ImportError_(f"{pid}: falta el nombre ES/EU o la dirección")
        own = not entry.get("rdf")
        if own:
            point, origin = own_point(pid, entry)
            if not in_box(point):
                raise ImportError_(f"{pid}: coordenadas fuera de Bilbao {point}")
            items.append({
                "id": pid, "tipo": TYPE_OF[entry["categoria"]], "categoria": entry["categoria"],
                "titulo": title, "direccion": entry["direccion"],
                "coords": [round(point[0], 6), round(point[1], 6)], "coords_origen": origin,
                "fuente": SELECTION_SOURCE, **extras(pid, entry, own=True),
            })
            continue
        if rdf is None:
            raise ImportError_(f"{pid}: hace falta el RDF del Ayuntamiento")
        source = rdf_places.get(entry["rdf"])
        if source is None:
            raise ImportError_(f"{pid}: «{entry['rdf']}» no está en el RDF")
        rdf_point = source["coords"]
        if entry.get("lugar"):
            place = known.get(entry["lugar"])
            if place is None or not place.get("coords"):
                raise ImportError_(f"{pid}: el lugar «{entry['lugar']}» no está en lugares.json o no tiene coordenadas")
            point, origin = tuple(place["coords"]), f"lugares.json:{entry['lugar']}"
            gap = haversine_m(point, rdf_point)
            if gap > WARN_M:
                summary.append(f"  ⚠ {pid}: {gap:.0f} m entre lugares.json y el RDF (se usa lugares.json)")
        else:
            point, origin = (round(rdf_point[0], 5), round(rdf_point[1], 5)), "rdf-ed50"
        if not in_box(point):
            raise ImportError_(f"{pid}: coordenadas fuera de Bilbao {point}")
        items.append({
            "id": pid,
            "tipo": TYPE_OF[entry["categoria"]],
            "categoria": entry["categoria"],
            "titulo": title,
            "direccion": entry["direccion"],
            "coords": list(point),
            "coords_origen": origin,
            "fuente": FUENTE,
            "fuente_url": FUENTE_URL,
            "licencia": LICENCIA,
            "actualizado_fuente": ACTUALIZADO_FUENTE,
            **extras(pid, entry, own=False),
        })
    counts = {c: sum(1 for i in items if i["categoria"] == c) for c in CATEGORIES}
    with_rdf = [i for i in items if i["fuente"] == FUENTE]
    from_places = sum(1 for i in with_rdf if i["coords_origen"] != "rdf-ed50")
    summary.insert(0, f"{len(items)} lugares ({len(with_rdf)} de {len(rdf_places)} del RDF, {len(items) - len(with_rdf)} propios): "
                      + ", ".join(f"{n} {c}" for c, n in counts.items() if n)
                      + f". Coordenadas del RDF: {from_places} de lugares.json, {len(with_rdf) - from_places} del RDF (ED50).")
    return {"generado": now.isoformat(timespec="seconds"), "planes": items}, summary


def mark_existing_fichas(data: dict, selection: dict, fichas_dir: Path) -> list[str]:
    """Sin --wikimedia: `"ficha": true` donde ya hay ficha con el mismo QID."""
    qids = {e["id"]: e.get("qid") for e in selection["imprescindibles"]}
    stale = []
    for item in data["planes"]:
        qid = qids.get(item["id"])
        if not qid:
            continue
        path = fichas_dir / f"{item['id']}.json"
        try:
            same = json.loads(path.read_text(encoding="utf-8")).get("qid") == qid
        except (OSError, ValueError):
            same = False
        if same:
            item["ficha"] = True
        else:
            stale.append(item["id"])
    return [f"  ⚠ {len(stale)} lugares con QID sin ficha al día ({', '.join(stale)}): importa con --wikimedia"] if stale else []


def own_photo_files(data: dict) -> set[str]:
    """Nombres de los ficheros de las fotos propias del índice: write_wikimedia no los borra nunca."""
    return {photo["src"].rsplit("/", 1)[-1] for item in data["planes"] for photo in item.get("fotos_propias", [])}


def write_wikimedia(fichas: dict, photos: dict, fichas_dir: Path, fotos_dir: Path, *, prune: bool = True,
                    only: set[str] | None = None, keep: set[str] = frozenset()) -> None:
    """Escribe las fichas y las fotos. Con `prune`, borra las que ya no se usan; con `only`
    (importación parcial, --solo), solo toca las de esos lugares: borra sus fichas y fotos viejas
    y deja las demás como están. Los ficheros de `keep` (fotos propias) no se borran nunca."""
    fichas_dir.mkdir(parents=True, exist_ok=True)
    fotos_dir.mkdir(parents=True, exist_ok=True)
    keep_fichas = {f"{pid}.json" for pid in fichas}
    keep_fotos = {name for _, name, _, _ in photos.values()} | set(keep)
    for pid, ficha in fichas.items():
        (fichas_dir / f"{pid}.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for raw, name, _, _ in photos.values():
        (fotos_dir / name).write_bytes(raw)
    if only is not None:
        for pid in only:
            ficha = fichas_dir / f"{pid}.json"
            if ficha.name not in keep_fichas and ficha.exists():
                ficha.unlink()
            for path in fotos_dir.glob(f"{pid}*"):
                if path.name not in keep_fotos and re.fullmatch(rf"{re.escape(pid)}(?:-[0-9a-f]{{8}})?\.\w+", path.name):
                    path.unlink()
        return
    if not prune:
        return
    for path in fichas_dir.glob("*.json"):
        if path.name not in keep_fichas and not path.name.startswith(CITA_PREFIX):
            path.unlink()
    for path in fotos_dir.iterdir():
        if path.is_file() and path.name not in keep_fotos and not path.name.startswith(CITA_PREFIX):
            path.unlink()


def serialize(data: dict) -> str:
    # Una línea por lugar: legible en los diffs.
    head = json.dumps({"generado": data["generado"]}, ensure_ascii=False)[:-1]
    rows = ",\n".join("  " + json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in data["planes"])
    return f'{head}, "planes": [\n{rows}\n]}}\n'


def import_selection(rdf: bytes | None, selection: dict, places: dict, now: datetime, *, wikimedia_client=None,
                     solo: set[str] | None = None, fichas_dir: Path = FICHAS) -> tuple[dict, dict | None, dict | None, list[str]]:
    """Lo descarga y lo valida todo sin escribir nada: (índice, fichas, fotos, resumen).
    Con `wikimedia_client`, fichas ampliadas (con `solo`, solo las de esos ids; las demás se marcan
    como ya existentes). Lanza ImportError_ o wikimedia.WikimediaError."""
    data, summary = build(rdf, selection, places, now)
    if solo is not None:
        unknown = solo - {p["id"] for p in data["planes"]}
        if unknown:
            raise ImportError_(f"--solo: no están en la selección: {', '.join(sorted(unknown))}")
    fichas = photos = None
    if wikimedia_client is not None:
        fichas, photos, lines = collect_wikimedia(data, selection, wikimedia_client, now.date().isoformat(), solo)
        summary += lines
        if solo is not None:
            others = {"imprescindibles": [e for e in selection["imprescindibles"] if e["id"] not in solo]}
            summary += mark_existing_fichas(data, others, fichas_dir)
    else:
        summary += mark_existing_fichas(data, selection, fichas_dir)
    return data, fichas, photos, summary


def write_import(data: dict, fichas: dict | None, photos: dict | None, out: Path, fichas_dir: Path, fotos_dir: Path,
                 solo: set[str] | None = None) -> list[str]:
    lines = []
    if fichas is not None:
        write_wikimedia(fichas, photos, fichas_dir, fotos_dir, only=solo, keep=own_photo_files(data))
        size = sum(len(raw) for raw, *_ in photos.values())
        lines.append(f"Fichas: {len(fichas)} · fotos: {len(photos)} ({size / 1048576:.1f} MB)")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(serialize(data), encoding="utf-8")
    return lines


def main(argv: list[str] | None = None, client: wikimedia.Client | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importa los Imprescindibles y «Comer y beber» a site/planes/imprescindibles.json.")
    parser.add_argument("--rdf", type=Path, help="leer el RDF de este fichero en vez de descargarlo")
    parser.add_argument("--guardar", type=Path, help="guardar el RDF descargado en este fichero")
    parser.add_argument("--out", type=Path, default=OUT, help=f"fichero de salida (por defecto {OUT.relative_to(ROOT)})")
    parser.add_argument("--wikimedia", action="store_true",
                        help="descargar también las fichas ampliadas (Wikidata, Wikipedia y Commons)")
    parser.add_argument("--solo", help="con --wikimedia, solo las fichas de estos ids (separados por comas); las demás no se tocan")
    parser.add_argument("--fichas", type=Path, default=FICHAS, help=argparse.SUPPRESS)
    parser.add_argument("--fotos", type=Path, default=FOTOS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    solo = {x.strip() for x in args.solo.split(",") if x.strip()} if args.solo else None
    if solo is not None and not args.wikimedia:
        parser.error("--solo va con --wikimedia")
    try:
        raw = args.rdf.read_bytes() if args.rdf else read_source(RDF_URL)
        if args.guardar and not args.rdf:
            args.guardar.write_bytes(raw)
        selection = json.loads(SELECTION.read_text(encoding="utf-8"))
        places = json.loads(PLACES.read_text(encoding="utf-8"))
        now = datetime.now(ZoneInfo("Europe/Madrid"))
        data, fichas, photos, summary = import_selection(
            raw, selection, places, now, wikimedia_client=(client or wikimedia.Client()) if args.wikimedia else None,
            solo=solo, fichas_dir=args.fichas)
    except (ImportError_, SourceError, wikimedia.WikimediaError, OSError, ValueError, KeyError, ET.ParseError) as exc:
        print(f"✖ No se escribe nada. {exc}", file=sys.stderr)
        return 1
    summary += write_import(data, fichas, photos, args.out, args.fichas, args.fotos, solo)
    print("\n".join(summary))
    print(f"Escrito {args.out}")
    return 0


def collect_wikimedia(data: dict, selection: dict, client: wikimedia.Client, today: str,
                      solo: set[str] | None = None) -> tuple[dict, dict, list[str]]:
    """Fichas y fotos de los lugares con QID (con `solo`, solo de esos); marca `"ficha": true`."""
    entries = {e["id"]: e for e in selection["imprescindibles"]}
    places = [{"id": p["id"], "coords": p["coords"], "qid": entries[p["id"]].get("qid"),
               **({"foto": entries[p["id"]]["foto"]} if "foto" in entries[p["id"]] else {})}
              for p in data["planes"] if solo is None or p["id"] in solo]
    fichas, photos, lines = wikimedia.collect(places, client, today)
    for item in data["planes"]:
        if item["id"] in fichas:
            item["ficha"] = True
    no_qid = [p["id"] for p in places if not p["qid"]]
    if no_qid:
        lines.append(f"  Sin QID (ficha corta): {', '.join(no_qid)}")
    return fichas, photos, ["Wikimedia:"] + lines


if __name__ == "__main__":
    sys.exit(main())
