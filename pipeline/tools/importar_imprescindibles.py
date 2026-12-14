"""Importa los «Imprescindibles» para la pestaña «Planes» (SPECS §2, §4.4, §7.3).

Se ejecuta a mano y rara vez (el conjunto apenas cambia), no desde actualizar.sh:

    python3 pipeline/tools/importar_imprescindibles.py                  # descarga y escribe
    python3 pipeline/tools/importar_imprescindibles.py --rdf FICHERO    # con un RDF ya descargado
    python3 pipeline/tools/importar_imprescindibles.py --wikimedia      # y las fichas ampliadas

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

Tras volver a importar, sube VERSION en site/sw.js: imprescindibles.json va en la caché de la app,
y las fichas y las fotos se renuevan con ella.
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

CATEGORIES = ("museo", "iglesia", "arquitectura")
# Recuadro de validación de coordenadas (SPECS §4.5).
BOX = {"lat": (43.21, 43.30), "lon": (-3.02, -2.87)}
# Por encima de esta distancia entre el RDF y lugares.json, se avisa en el resumen.
WARN_M = 50

QID_RE = re.compile(r"^Q[1-9]\d*$")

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


def build(rdf: bytes, selection: dict, places: dict, now: datetime) -> tuple[dict, list[str]]:
    """Devuelve (imprescindibles.json, líneas del resumen). Lanza ImportError_ si algo no cuadra."""
    rdf_places = parse_rdf(rdf)
    known = {p["id"]: p for p in places["lugares"]}
    items, summary, seen, qids = [], [], set(), {}
    for entry in selection["imprescindibles"]:
        pid = entry["id"]
        if pid in seen:
            raise ImportError_(f"Id repetido en la selección: {pid}")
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
        if not entry["titulo"].get("es") or not entry["titulo"].get("eu") or not entry.get("direccion"):
            raise ImportError_(f"{pid}: falta el nombre ES/EU o la dirección")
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
            "tipo": "imprescindible",
            "categoria": entry["categoria"],
            "titulo": entry["titulo"],
            "direccion": entry["direccion"],
            "coords": list(point),
            "coords_origen": origin,
            "fuente": FUENTE,
            "fuente_url": FUENTE_URL,
            "licencia": LICENCIA,
            "actualizado_fuente": ACTUALIZADO_FUENTE,
        })
    counts = {c: sum(1 for i in items if i["categoria"] == c) for c in CATEGORIES}
    from_places = sum(1 for i in items if i["coords_origen"] != "rdf-ed50")
    summary.insert(0, f"{len(items)} imprescindibles de {len(rdf_places)} lugares del RDF: "
                      + ", ".join(f"{n} {c}" for c, n in counts.items())
                      + f". Coordenadas: {from_places} de lugares.json, {len(items) - from_places} del RDF (ED50).")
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


def write_wikimedia(fichas: dict, photos: dict, fichas_dir: Path, fotos_dir: Path) -> None:
    """Escribe las fichas y las fotos, y borra las que ya no se usan."""
    fichas_dir.mkdir(parents=True, exist_ok=True)
    fotos_dir.mkdir(parents=True, exist_ok=True)
    keep_fichas = {f"{pid}.json" for pid in fichas}
    keep_fotos = {f"{pid}.{ext}" for pid, (_, ext, _, _) in photos.items()}
    for pid, ficha in fichas.items():
        (fichas_dir / f"{pid}.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for pid, (raw, ext, _, _) in photos.items():
        (fotos_dir / f"{pid}.{ext}").write_bytes(raw)
    for path in fichas_dir.glob("*.json"):
        if path.name not in keep_fichas:
            path.unlink()
    for path in fotos_dir.iterdir():
        if path.is_file() and path.name not in keep_fotos:
            path.unlink()


def serialize(data: dict) -> str:
    # Una línea por lugar: legible en los diffs.
    head = json.dumps({"generado": data["generado"]}, ensure_ascii=False)[:-1]
    rows = ",\n".join("  " + json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in data["planes"])
    return f'{head}, "planes": [\n{rows}\n]}}\n'


def main(argv: list[str] | None = None, client: wikimedia.Client | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importa los Imprescindibles a site/planes/imprescindibles.json.")
    parser.add_argument("--rdf", type=Path, help="leer el RDF de este fichero en vez de descargarlo")
    parser.add_argument("--guardar", type=Path, help="guardar el RDF descargado en este fichero")
    parser.add_argument("--out", type=Path, default=OUT, help=f"fichero de salida (por defecto {OUT.relative_to(ROOT)})")
    parser.add_argument("--wikimedia", action="store_true",
                        help="descargar también las fichas ampliadas (Wikidata, Wikipedia y Commons)")
    parser.add_argument("--fichas", type=Path, default=FICHAS, help=argparse.SUPPRESS)
    parser.add_argument("--fotos", type=Path, default=FOTOS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        raw = args.rdf.read_bytes() if args.rdf else read_source(RDF_URL)
        if args.guardar and not args.rdf:
            args.guardar.write_bytes(raw)
        selection = json.loads(SELECTION.read_text(encoding="utf-8"))
        places = json.loads(PLACES.read_text(encoding="utf-8"))
        now = datetime.now(ZoneInfo("Europe/Madrid"))
        data, summary = build(raw, selection, places, now)
        if args.wikimedia:
            fichas, photos, lines = collect_wikimedia(data, selection, client or wikimedia.Client(), now.date().isoformat())
            summary += lines
        else:
            summary += mark_existing_fichas(data, selection, args.fichas)
    except (ImportError_, SourceError, wikimedia.WikimediaError, OSError, ValueError, KeyError, ET.ParseError) as exc:
        print(f"✖ No se escribe nada. {exc}", file=sys.stderr)
        return 1
    if args.wikimedia:
        write_wikimedia(fichas, photos, args.fichas, args.fotos)
        size = sum(len(raw) for raw, *_ in photos.values())
        summary.append(f"Fichas: {len(fichas)} · fotos: {len(photos)} ({size / 1048576:.1f} MB)")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(serialize(data), encoding="utf-8")
    print("\n".join(summary))
    print(f"Escrito {args.out}")
    return 0


def collect_wikimedia(data: dict, selection: dict, client: wikimedia.Client, today: str) -> tuple[dict, dict, list[str]]:
    """Fichas y fotos de los lugares con QID; marca `"ficha": true` en el índice."""
    entries = {e["id"]: e for e in selection["imprescindibles"]}
    places = [{"id": p["id"], "coords": p["coords"], "qid": entries[p["id"]].get("qid"),
               **({"foto": entries[p["id"]]["foto"]} if "foto" in entries[p["id"]] else {})} for p in data["planes"]]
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
