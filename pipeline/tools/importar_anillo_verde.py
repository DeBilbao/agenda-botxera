"""Importa el Anillo Verde de Bilbao (GR 228) para la pestaña «Planes» (SPECS §2, §4.4).

Se ejecuta a mano y una vez (los datos no cambian), no desde actualizar.sh:

    python3 pipeline/tools/importar_anillo_verde.py                 # descarga y escribe
    python3 pipeline/tools/importar_anillo_verde.py --guardar DIR   # además guarda lo descargado
    python3 pipeline/tools/importar_anillo_verde.py --gpx-dir DIR/gpx --meta-dir DIR/meta

Descarga los tres GPX del Ayuntamiento (Open Data Bilbao, CC BY 3.0 ES) y los metadatos de
sus fichas en datos.gob.es (JSON-LD), una petición por fichero. Calcula distancia, desnivel y
altitudes con los puntos originales, comprueba que las cifras cuadran, simplifica el trazado
y escribe site/planes/planes.json. Si algo no cuadra, no escribe nada.

Tras volver a importar, sube VERSION en site/sw.js con pipeline/tools/subir_version.py: planes.json va en la caché de la app.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sources import SourceError, read_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "planes" / "planes.json"

GPX_BASE = "https://www.bilbao.eus/anilloverde/gran_recorrido/"
FICHA_BASE = "https://datos.gob.es/es/catalogo/l01480209-"
FUENTE = "Ayuntamiento de Bilbao — Open Data"
LICENCIA = "CC BY 3.0 ES"

EUSKALDUNA = {"es": "Puente Euskalduna (Deustu)", "eu": "Euskalduna zubia (Deustu)"}
EUSKALDUNA_CORTO = {"es": "Puente Euskalduna", "eu": "Euskalduna zubia"}
BOLUETA = {"es": "Bolueta", "eu": "Bolueta"}

# El GPX del completo trae 12 tracks: las dos etapas del anillo, dos tramos más llamados solo
# «GR 228» y ocho accesos desde los barrios (Zabalburu-Pastorekorta, Errekalde-Arraiz…). El
# anillo de 38,1 km son las dos etapas: se eligen por nombre, y si cambian, el import falla.
RING_TRACKS = ("GR 228 Deustu-Monte Avril-Bolueta", "GR 228 Bolueta-Pagasarri-Deustu")

PLANS = [
    {"id": "anillo-verde", "ficha": "anillo-verde-de-bilbao", "gpx": "gr228.gpx", "tracks": RING_TRACKS,
     "circular": True,
     "salida": {"es": "Puente Euskalduna (Deustu) o Bolueta", "eu": "Euskalduna zubia (Deustu) edo Bolueta"},
     "llegada": None},
    {"id": "anillo-verde-etapa-1", "ficha": "anillo-verde-de-bilbao-etapa-1", "gpx": "gr228_etapa1.gpx",
     "tracks": None, "circular": False, "salida": EUSKALDUNA, "llegada": BOLUETA},
    {"id": "anillo-verde-etapa-2", "ficha": "anillo-verde-de-bilbao-etapa-2", "gpx": "gr228_etapa2.gpx",
     "tracks": None, "circular": False, "salida": BOLUETA, "llegada": EUSKALDUNA_CORTO},
]

RING_KM = 38.1          # según la descripción oficial
TOLERANCE = 0.05        # ± 5 %
JOIN_M = 300            # etapas que se tocan: Bolueta y el puente Euskalduna
CLIMB_STEP_M = 5        # desnivel: un ascenso cuenta cuando supera 5 m sobre el último punto contado
SIMPLIFY_M = 5          # Douglas-Peucker
MAX_BYTES = 60_000

Point = tuple  # (lat, lon, ele | None)


class ImportError_(Exception):
    """Fallo del import: no se escribe nada."""


# ---------- GPX ----------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _point(el: ET.Element) -> Point:
    ele = next((c.text for c in el if _local(c.tag) == "ele"), None)
    try:
        elevation = float(ele) if ele not in (None, "") else None
    except ValueError:
        elevation = None
    return (float(el.get("lat")), float(el.get("lon")), elevation)


def parse_gpx(raw: bytes) -> list[tuple[str, list[Point]]]:
    """Tracks del GPX como (nombre, puntos), con o sin espacio de nombres (GPX 1.0 o 1.1).

    Usa los trkpt; si no hay ninguno, las rutas (rtept). Error si no hay puntos.
    """
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ImportError_(f"GPX no válido: {exc}") from exc
    result = []
    for kind, point_tag in (("trk", "trkpt"), ("rte", "rtept")):
        for item in (el for el in root.iter() if _local(el.tag) == kind):
            name = next((c.text or "" for c in item if _local(c.tag) == "name"), "").strip()
            points = [_point(el) for el in item.iter() if _local(el.tag) == point_tag]
            if points:
                result.append((name, points))
        if result:
            return result
    raise ImportError_("El GPX no trae puntos (ni trkpt ni rtept).")


def select_tracks(tracks: list[tuple[str, list[Point]]], names: tuple[str, ...] | None, label: str) -> list[list[Point]]:
    if names is None:
        if len(tracks) != 1:
            raise ImportError_(f"{label}: se esperaba un track y hay {len(tracks)}: {[n for n, _ in tracks]}")
        return [tracks[0][1]]
    by_name = {}
    for name, points in tracks:
        by_name.setdefault(name, points)
    missing = [n for n in names if n not in by_name]
    if missing:
        raise ImportError_(f"{label}: faltan los tracks {missing}; hay {[n for n, _ in tracks]}")
    return [by_name[n] for n in names]


# ---------- Cálculos ----------

def haversine_m(a: Point, b: Point) -> float:
    r = 6_371_008.8
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def distance_km(points: list[Point]) -> float:
    return sum(haversine_m(points[i], points[i + 1]) for i in range(len(points) - 1)) / 1000


def elevation_gain(points: list[Point], step: float = CLIMB_STEP_M) -> float | None:
    """Desnivel positivo con histéresis para no sumar el ruido de altitud del GPX.

    Se guarda una altitud de referencia. Si un punto la supera en `step` metros o más, se suma
    la diferencia y pasa a ser la referencia; si baja `step` metros o más, también pasa a ser la
    referencia (sin sumar). Las oscilaciones menores que `step` no cuentan.
    """
    elevations = [p[2] for p in points if p[2] is not None]
    if not elevations:
        return None
    gain, ref = 0.0, elevations[0]
    for ele in elevations[1:]:
        if ele - ref >= step:
            gain += ele - ref
            ref = ele
        elif ref - ele >= step:
            ref = ele
    return gain


def simplify(points: list[Point], tolerance_m: float = SIMPLIFY_M) -> list[Point]:
    """Douglas-Peucker en metros (proyección local), sin recursión. Conserva el primero y el último."""
    if len(points) < 3:
        return list(points)
    lat0 = math.radians(sum(p[0] for p in points) / len(points))
    kx, ky = 111_320 * math.cos(lat0), 110_540
    xy = [(p[1] * kx, p[0] * ky) for p in points]

    def dist(i: int, a: int, b: int) -> float:
        (x, y), (x1, y1), (x2, y2) = xy[i], xy[a], xy[b]
        dx, dy = x2 - x1, y2 - y1
        if dx == dy == 0:
            return math.hypot(x - x1, y - y1)
        return abs(dy * x - dx * y + x2 * y1 - y2 * x1) / math.hypot(dx, dy)

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        best, index = 0.0, None
        for i in range(a + 1, b):
            d = dist(i, a, b)
            if d > best:
                best, index = d, i
        if index is not None and best > tolerance_m:
            keep[index] = True
            stack.extend([(a, index), (index, b)])
    return [p for p, k in zip(points, keep) if k]


def stats(segments: list[list[Point]]) -> dict:
    gains = [elevation_gain(s) for s in segments]
    elevations = [p[2] for s in segments for p in s if p[2] is not None]
    return {
        "km": sum(distance_km(s) for s in segments),
        "gain": None if any(g is None for g in gains) else sum(gains),
        "min": min(elevations) if elevations else None,
        "max": max(elevations) if elevations else None,
    }


def round_gain(value: float | None) -> int | None:
    return None if value is None else int(round(value / 10) * 10)


# ---------- Comprobaciones ----------

def check_sanity(ring: list[list[Point]], stage1: list[Point], stage2: list[Point], ring_km: float = RING_KM) -> list[str]:
    """Problemas que impiden escribir: distancias que no cuadran o etapas que no se tocan."""
    problems = []
    full = sum(distance_km(s) for s in ring)
    if abs(full - ring_km) > ring_km * TOLERANCE:
        problems.append(f"El completo mide {full:.1f} km y debería medir {ring_km} km ± {TOLERANCE:.0%}.")
    stages = distance_km(stage1) + distance_km(stage2)
    if abs(stages - full) > full * TOLERANCE:
        problems.append(f"Las etapas suman {stages:.1f} km y el completo mide {full:.1f} km (± {TOLERANCE:.0%}).")
    joins = [
        ("el final de la etapa 1 y el inicio de la etapa 2 (Bolueta)", stage1[-1], stage2[0]),
        ("el final de la etapa 2 y el inicio de la etapa 1 (puente Euskalduna)", stage2[-1], stage1[0]),
    ]
    for label, a, b in joins:
        gap = haversine_m(a, b)
        if gap > JOIN_M:
            problems.append(f"Entre {label} hay {gap:.0f} m (máximo {JOIN_M} m).")
    if problems:
        # ¿Alguna etapa al revés? Se dice, pero no se le da la vuelta.
        for n, stage, other in ((1, stage1, stage2), (2, stage2, stage1)):
            if haversine_m(stage[0], other[0]) <= JOIN_M or haversine_m(stage[-1], other[-1]) <= JOIN_M:
                problems.append(f"La etapa {n} o la otra parece venir al revés (empiezan o terminan en el mismo sitio).")
                break
    return problems


# ---------- Metadatos (JSON-LD de datos.gob.es) ----------

def _by_lang(values) -> dict[str, str]:
    if isinstance(values, dict):
        values = [values]
    out = {}
    for v in values or []:
        if isinstance(v, dict) and v.get("@language") in ("es", "eu") and v.get("@value"):
            out[v["@language"]] = v["@value"]
    return out


def plain_text(value: str) -> str:
    """Texto plano: sin etiquetas HTML, con los párrafos separados por una línea en blanco."""
    text = re.sub(r"(?i)<br\s*/?>", "\n", value)
    text = re.sub(r"(?i)</p\s*>", "\n\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    paragraphs = [re.sub(r"[ \t\r\f\v]+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return "\n\n".join(" ".join(line.strip() for line in p.split("\n") if line.strip()) for p in paragraphs if p)


def short_title(title: str) -> str:
    title = re.sub(r"(?i)^anillo verde", "Anillo Verde", title.strip())
    return re.sub(r"\s+-\s+", " — ", title)


def parse_meta(raw: bytes) -> dict:
    data = json.loads(raw)
    graph = data.get("@graph", [data])
    dataset = next((n for n in graph if n.get("@type") in ("dcat:Dataset", "http://www.w3.org/ns/dcat#Dataset")), None)
    if dataset is None:
        raise ImportError_("Los metadatos no traen un dcat:Dataset.")
    titles = _by_lang(dataset.get("dct:title"))
    descriptions = _by_lang(dataset.get("dct:description"))
    if "es" not in titles or "es" not in descriptions:
        raise ImportError_("Los metadatos no traen el título o la descripción en castellano.")
    modified = (dataset.get("dct:modified") or {}).get("@value", "") if isinstance(dataset.get("dct:modified"), dict) else dataset.get("dct:modified") or ""
    return {
        "titulo": {lang: short_title(titles.get(lang)) if titles.get(lang) else None for lang in ("es", "eu")},
        "descripcion": {lang: plain_text(descriptions[lang]) if descriptions.get(lang) else None for lang in ("es", "eu")},
        "actualizado": modified[:10] or None,
    }


# ---------- Montaje ----------

def coords(point: Point) -> list[float]:
    return [round(point[0], 5), round(point[1], 5)]


def trace(segments: list[list[Point]], tolerance_m: float) -> list[list[float]]:
    out: list[list[float]] = []
    for segment in segments:
        for point in simplify(segment, tolerance_m):
            c = coords(point)
            if not out or out[-1] != c:
                out.append(c)
    return out


def build(gpx: dict[str, bytes], meta: dict[str, bytes], now: datetime, tolerance_m: float = SIMPLIFY_M) -> tuple[dict, list[str]]:
    """Devuelve (planes.json, líneas del resumen). Lanza ImportError_ si algo no cuadra."""
    segments = {}
    originals = {}
    for plan in PLANS:
        tracks = parse_gpx(gpx[plan["gpx"]])
        segments[plan["id"]] = select_tracks(tracks, plan["tracks"], plan["gpx"])
        originals[plan["id"]] = sum(len(points) for _, points in tracks)
    stage1 = segments["anillo-verde-etapa-1"][0]
    stage2 = segments["anillo-verde-etapa-2"][0]
    problems = check_sanity(segments["anillo-verde"], stage1, stage2)
    if problems:
        raise ImportError_("Las cifras no cuadran:\n  - " + "\n  - ".join(problems))

    summary = []
    planes = []
    for plan in PLANS:
        info = parse_meta(meta[plan["ficha"]])
        segs = segments[plan["id"]]
        s = stats(segs)
        trazado = trace(segs, tolerance_m)
        first, last = segs[0][0], segs[-1][-1]
        planes.append({
            "id": plan["id"],
            "tipo": "paseo",
            "titulo": info["titulo"],
            "descripcion": info["descripcion"],
            "circular": plan["circular"],
            "distancia_km": round(s["km"], 1),
            "desnivel_m": round_gain(s["gain"]),
            "altitud_min_m": None if s["min"] is None else int(round(s["min"])),
            "altitud_max_m": None if s["max"] is None else int(round(s["max"])),
            "salida": {"nombre": plan["salida"], "coords": coords(first)},
            "llegada": None if plan["llegada"] is None else {"nombre": plan["llegada"], "coords": coords(last)},
            "trazado": trazado,
            "gpx_url": GPX_BASE + plan["gpx"],
            "fuente_url": FICHA_BASE + plan["ficha"],
            "fuente": FUENTE,
            "licencia": LICENCIA,
            "actualizado_fuente": info["actualizado"],
        })
        used = sum(len(seg) for seg in segs)
        summary.append(
            f"{plan['id']}: {used} puntos usados de {originals[plan['id']]} en el GPX → {len(trazado)} en el trazado; "
            f"{s['km']:.2f} km; desnivel {round_gain(s['gain'])} m (bruto {s['gain']:.0f}); altitud {s['min']}–{s['max']} m; "
            f"inicio {coords(first)}, fin {coords(last)}; "
            f"eu: título {'sí' if info['titulo']['eu'] else 'no'}, descripción {'sí' if info['descripcion']['eu'] else 'no'}; "
            f"actualizado {info['actualizado']}")
    summary.append(f"Etapa 1 fin ↔ etapa 2 inicio: {haversine_m(stage1[-1], stage2[0]):.0f} m; "
                   f"etapa 2 fin ↔ etapa 1 inicio: {haversine_m(stage2[-1], stage1[0]):.0f} m")
    return {"generado": now.isoformat(timespec="seconds"), "planes": planes}, summary


def serialize(data: dict) -> str:
    # Una línea por plan, compacta: legible en los diffs y pequeña.
    head = json.dumps({"generado": data["generado"]}, ensure_ascii=False)[:-1]
    plans = ",\n".join("  " + json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in data["planes"])
    return f'{head}, "planes": [\n{plans}\n]}}\n'


# ---------- Línea de órdenes ----------

def _read(name: str, url: str, directory: str | None, save: Path | None, sub: str) -> bytes:
    if directory:
        return (Path(directory) / name).read_bytes()
    raw = read_source(url)
    if save:
        (save / sub).mkdir(parents=True, exist_ok=True)
        (save / sub / name).write_bytes(raw)
    return raw


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importa el Anillo Verde (GR 228) a site/planes/planes.json.")
    parser.add_argument("--gpx-dir", help="leer los GPX de esta carpeta en vez de descargarlos")
    parser.add_argument("--meta-dir", help="leer los JSON-LD (<ficha>.jsonld) de esta carpeta")
    parser.add_argument("--guardar", type=Path, help="guardar lo descargado en esta carpeta (gpx/ y meta/)")
    parser.add_argument("--out", type=Path, default=OUT, help=f"fichero de salida (por defecto {OUT.relative_to(ROOT)})")
    parser.add_argument("--tolerancia", type=float, default=SIMPLIFY_M, help="tolerancia de la simplificación, en metros")
    args = parser.parse_args(argv)

    try:
        gpx = {p["gpx"]: _read(p["gpx"], GPX_BASE + p["gpx"], args.gpx_dir, args.guardar, "gpx") for p in PLANS}
        meta = {p["ficha"]: _read(f"{p['ficha']}.jsonld", f"{FICHA_BASE}{p['ficha']}.jsonld", args.meta_dir, args.guardar, "meta")
                for p in PLANS}
        data, summary = build(gpx, meta, datetime.now(ZoneInfo("Europe/Madrid")), args.tolerancia)
    except (ImportError_, SourceError, OSError, ValueError, KeyError) as exc:
        print(f"✖ No se escribe nada. {exc}", file=sys.stderr)
        return 1

    text = serialize(data)
    size = len(text.encode("utf-8"))
    if size > MAX_BYTES:
        print(f"✖ planes.json ocuparía {size} bytes (máximo {MAX_BYTES}). Prueba con más --tolerancia.", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print("\n".join(summary))
    print(f"Escrito {args.out} ({size} bytes, tolerancia {args.tolerancia} m)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
