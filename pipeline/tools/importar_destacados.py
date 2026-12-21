"""Importa los «Destacados» (grandes citas del año) para la pestaña «Planes» (SPECS §4.4, §5.2, §12).

Se ejecuta a mano, después de cambiar data/destacados.json:

    python3 pipeline/tools/importar_destacados.py               # escribe site/planes/destacados.json
    python3 pipeline/tools/importar_destacados.py --wikimedia   # y las fotos de Commons de las citas con QID

Lee data/destacados.json (la misma lista que usa «Destacado hoy», §3.8) y data/lugares.json, y
escribe site/planes/destacados.json con un plan de tipo `destacado` por cita. Los campos de Planes
(`cuando_texto`, `descripcion`, `web`, `lugar`, `qid`, `foto`) los ignora el pipeline de la agenda.

- Las fichas no caducan: ni años ni nada de una edición concreta (se rechaza un año en los textos).
  La fecha exacta del año la da «Destacado hoy» cuando llega el día.
- Coordenadas: solo las de `lugar` en data/lugares.json; sin `lugar`, no hay pin (la ficha dice
  «Varios lugares»). Nunca las del municipio.
- Ids con el prefijo `cita-`, para que `#/plan/<id>` no choque con los demás planes.
- Con --wikimedia, solo la **foto** (P18 del QID, o `foto` si se fija a mano; `foto: false`, sin
  foto), con su autor, licencia y enlace a Commons, sin metadatos; el texto es el nuestro. Escribe
  site/planes/fichas/cita-<id>.json y la foto en site/planes/fotos/. Los QID los confirma DeBilbao:
  nunca se eligen por búsqueda de nombre. Sin --wikimedia, fichas y fotos no se tocan y el índice
  marca `"ficha": true` en las citas cuya ficha ya existe con el mismo QID.

destacados.json va en la caché de la app (SHELL, con ?v=): después de importar, sube VERSION con
pipeline/tools/subir_version.py. Si algo no cuadra, no escribe nada.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import featured  # noqa: E402
import fotos_propias  # noqa: E402
import wikimedia  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "planes" / "destacados.json"
CITAS = ROOT / "data" / "destacados.json"
PLACES = ROOT / "data" / "lugares.json"
OTHER_PLANS = (ROOT / "site" / "planes" / "planes.json", ROOT / "site" / "planes" / "imprescindibles.json")
SELECTION = ROOT / "data" / "imprescindibles.json"
FICHAS = ROOT / "site" / "planes" / "fichas"
FOTOS = ROOT / "site" / "planes" / "fotos"

PREFIX = "cita-"
QID_RE = re.compile(r"^Q[1-9]\d*$")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
TEXT_MAX = 400
# Recuadro de validación de coordenadas (SPECS §4.5), como en importar_imprescindibles.py.
BOX = {"lat": (43.21, 43.30), "lon": (-3.02, -2.87)}


class ImportError_(Exception):
    pass


def plan_id(cita_id: str) -> str:
    return f"{PREFIX}{cita_id}"


def _texts(cid: str, item: dict, key: str) -> dict[str, str]:
    value = item.get(key)
    if not isinstance(value, dict):
        raise ImportError_(f"{cid}: falta «{key}» {{es, eu}}")
    out = {}
    for lang in ("es", "eu"):
        text = value.get(lang)
        if not isinstance(text, str) or not text.strip():
            raise ImportError_(f"{cid}: falta el texto «{key}» en {lang}")
        text = text.strip()
        if len(text) > TEXT_MAX:
            raise ImportError_(f"{cid}: «{key}» en {lang} pasa de {TEXT_MAX} caracteres")
        if YEAR_RE.search(text):
            raise ImportError_(f"{cid}: «{key}» en {lang} lleva un año («{YEAR_RE.search(text)[0]}»): la ficha no debe caducar")
        out[lang] = text
    return out


def in_box(point: list[float]) -> bool:
    return BOX["lat"][0] <= point[0] <= BOX["lat"][1] and BOX["lon"][0] <= point[1] <= BOX["lon"][1]


def build(raw: str, places: dict, now: datetime, taken: set[str] = frozenset()) -> tuple[dict, list[str]]:
    """(destacados.json, resumen). `taken`: ids de los demás planes, con los que no puede chocar.
    Lanza ImportError_ si algo no cuadra."""
    try:
        citas = featured.parse_citas(raw)  # id, nombre y ventanas «cuando», como «Destacado hoy»
    except ValueError as exc:
        raise ImportError_(str(exc)) from exc
    items_raw = {i["id"]: i for i in json.loads(raw)["citas"]}
    known = {p["id"]: p for p in places["lugares"]}
    # Ningún otro plan usa el prefijo: así los ids de las citas no pueden chocar con ninguno.
    clash = sorted(i for i in taken if i.startswith(PREFIX))
    if clash:
        raise ImportError_(f"Otros planes usan el prefijo «{PREFIX}»: {', '.join(clash)}")
    plans, qids, without_place = [], {}, []
    for cita in citas:
        item = items_raw[cita.id]
        pid = plan_id(cita.id)
        web = item.get("web")
        if web is not None and not (isinstance(web, str) and web.startswith("https://") and " " not in web):
            raise ImportError_(f"{cita.id}: «web» debe ser una URL https o null")
        qid = item.get("qid")
        if qid is not None:
            if not QID_RE.match(str(qid)):
                raise ImportError_(f"{cita.id}: QID de Wikidata mal escrito «{qid}» (debe ser Q y un número)")
            if qid in qids:
                raise ImportError_(f"{cita.id}: el QID {qid} ya lo usa «{qids[qid]}»")
            qids[qid] = cita.id
        if "foto" in item:
            if qid is None:
                raise ImportError_(f"{cita.id}: «foto» va con «qid»")
            if not (item["foto"] is False or (isinstance(item["foto"], str) and item["foto"].strip())):
                raise ImportError_(f"{cita.id}: «foto» debe ser el nombre de un fichero de Commons o false")
        if "revisar_eu" in item and not isinstance(item["revisar_eu"], bool):
            raise ImportError_(f"{cita.id}: «revisar_eu» debe ser true o false")
        coords = None
        lugar = item.get("lugar")
        if lugar is not None:
            place = known.get(lugar)
            if place is None or not place.get("coords"):
                raise ImportError_(f"{cita.id}: el lugar «{lugar}» no está en lugares.json o no tiene coordenadas")
            coords = [float(c) for c in place["coords"]]
            if not in_box(coords):
                raise ImportError_(f"{cita.id}: coordenadas fuera de Bilbao {coords}")
        else:
            without_place.append(cita.id)
        plan = {
            "id": pid,
            "tipo": "destacado",
            "cita": cita.id,
            "titulo": dict(cita.nombre),
            "cuando": [{"desde": f"{w.desde[0]:02d}-{w.desde[1]:02d}", "hasta": f"{w.hasta[0]:02d}-{w.hasta[1]:02d}"}
                       for w in cita.cuando],
            "cuando_texto": _texts(cita.id, item, "cuando_texto"),
            "descripcion": _texts(cita.id, item, "descripcion"),
            "web": web,
            "coords": coords,
        }
        if coords is not None:
            place = known[lugar]
            plan["coords_origen"] = f"lugares.json:{lugar}"
            plan["lugar_nombre"] = {"es": place["nombre"], **({"eu": place["nombre_eu"]} if place.get("nombre_eu") else {})}
        plans.append(plan)
    summary = [f"{len(plans)} citas: {len(plans) - len(without_place)} con lugar, {len(without_place)} sin lugar"
               f" («Varios lugares»: {', '.join(without_place) or '—'}); {sum(1 for p in plans if p['web'])} con web;"
               f" {len(qids)} con QID"]
    return {"generado": now.isoformat(timespec="seconds"), "planes": plans}, summary


def qids_of(raw: str) -> dict[str, dict]:
    """{id del plan: {id, qid, foto?}} de las citas con QID."""
    out = {}
    for item in json.loads(raw)["citas"]:
        if item.get("qid"):
            out[plan_id(item["id"])] = {"id": plan_id(item["id"]), "qid": item["qid"],
                                        **({"foto": item["foto"]} if "foto" in item else {})}
    return out


def mark_existing_fichas(data: dict, raw: str, fichas_dir: Path) -> list[str]:
    """Sin --wikimedia: `"ficha": true` donde ya hay ficha con el mismo QID."""
    qids = qids_of(raw)
    stale = []
    for plan in data["planes"]:
        plan["ficha"] = False
        want = qids.get(plan["id"])
        if not want:
            continue
        try:
            same = json.loads((fichas_dir / f"{plan['id']}.json").read_text(encoding="utf-8")).get("qid") == want["qid"]
        except (OSError, ValueError):
            same = False
        if same:
            plan["ficha"] = True
        else:
            stale.append(plan["id"])
    return [f"  ⚠ {len(stale)} citas con QID sin ficha al día ({', '.join(stale)}): importa con --wikimedia"] if stale else []


def write_wikimedia(fichas: dict, photos: dict, fichas_dir: Path, fotos_dir: Path) -> None:
    """Escribe las fichas y fotos de las citas y borra las de citas (`cita-*`) que ya no se usan.
    Nunca toca las de los demás planes."""
    fichas_dir.mkdir(parents=True, exist_ok=True)
    fotos_dir.mkdir(parents=True, exist_ok=True)
    keep_fichas = {f"{pid}.json" for pid in fichas}
    keep_fotos = {name for _, name, _, _ in photos.values()}
    for pid, ficha in fichas.items():
        (fichas_dir / f"{pid}.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for raw, name, _, _ in photos.values():
        (fotos_dir / name).write_bytes(raw)
    for path in fichas_dir.glob(f"{PREFIX}*.json"):
        if path.name not in keep_fichas:
            path.unlink()
    for path in fotos_dir.glob(f"{PREFIX}*"):
        if path.is_file() and path.name not in keep_fotos:
            path.unlink()


def serialize(data: dict) -> str:
    # Una línea por cita: legible en los diffs.
    head = json.dumps({"generado": data["generado"]}, ensure_ascii=False)[:-1]
    rows = ",\n".join("  " + json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in data["planes"])
    return f'{head}, "planes": [\n{rows}\n]}}\n'


def taken_ids(paths=OTHER_PLANS, selection: Path = SELECTION) -> set[str]:
    """Ids de los demás planes: los publicados y los de la selección de Imprescindibles."""
    ids = set()
    for path in paths:
        if path.exists():
            ids |= {p["id"] for p in json.loads(path.read_text(encoding="utf-8")).get("planes", [])}
    if selection.exists():
        ids |= {e["id"] for e in json.loads(selection.read_text(encoding="utf-8")).get("imprescindibles", [])}
    return ids


def main(argv: list[str] | None = None, client: wikimedia.Client | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importa los Destacados a site/planes/destacados.json.")
    parser.add_argument("--wikimedia", action="store_true", help="descargar también las fotos de Commons de las citas con QID")
    parser.add_argument("--citas", type=Path, default=CITAS, help=argparse.SUPPRESS)
    parser.add_argument("--lugares", type=Path, default=PLACES, help=argparse.SUPPRESS)
    parser.add_argument("--out", type=Path, default=OUT, help=f"fichero de salida (por defecto {OUT.relative_to(ROOT)})")
    parser.add_argument("--fichas", type=Path, default=FICHAS, help=argparse.SUPPRESS)
    parser.add_argument("--fotos", type=Path, default=FOTOS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    try:
        raw = args.citas.read_text(encoding="utf-8")
        places = json.loads(args.lugares.read_text(encoding="utf-8"))
        data, summary = build(raw, places, now, taken_ids())
        fichas = photos = None
        if args.wikimedia:
            fichas, photos, lines = wikimedia.collect_photos(list(qids_of(raw).values()), client or wikimedia.Client(),
                                                             now.date().isoformat(), clean=fotos_propias.strip_metadata)
            for plan in data["planes"]:
                plan["ficha"] = plan["id"] in fichas
            summary += ["Wikimedia (solo fotos):"] + lines
        else:
            summary += mark_existing_fichas(data, raw, args.fichas)
    except (ImportError_, wikimedia.WikimediaError, OSError, ValueError, KeyError) as exc:
        print(f"✖ No se escribe nada. {exc}", file=sys.stderr)
        return 1
    if fichas is not None:
        write_wikimedia(fichas, photos, args.fichas, args.fotos)
        summary.append(f"Fotos: {len(photos)} ({sum(len(r) for r, *_ in photos.values()) / 1048576:.1f} MB)")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(serialize(data), encoding="utf-8")
    print("\n".join(summary))
    print(f"Escrito {args.out}. Sube VERSION: python3 pipeline/tools/subir_version.py --nota \"…\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
