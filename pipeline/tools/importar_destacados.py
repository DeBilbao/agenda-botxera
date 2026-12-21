"""Importa los «Destacados» (grandes citas del año) para la pestaña «Planes» (SPECS §4.4, §5.2, §12).

Se ejecuta a mano, después de cambiar data/destacados.json:

    python3 pipeline/tools/importar_destacados.py               # escribe site/planes/destacados.json
    python3 pipeline/tools/importar_destacados.py --wikimedia   # y las fotos de Commons de las citas con QID

Lee data/destacados.json (la misma lista que usa «Destacado hoy», §3.8) y data/lugares.json, y
escribe site/planes/destacados.json con un plan de tipo `destacado` por cita y el texto de entrada
de la categoría (`intro`). Los campos de Planes (`cuando_texto`, `apartados`, `enlaces`, `lugar`,
`qid`, `foto`, y `en` y `fr` de `nombre`) los ignora el pipeline de la agenda.

- Textos en cuatro idiomas ({es, eu, en, fr}): falta `es` → error; falta `eu`, `en` o `fr` → aviso
  (la web pone el castellano con lang="es").
- Las fichas no caducan: ni años ni precios ni nada de una edición concreta (se rechaza un año,
  «€» o «Quitado» en los textos). La fecha exacta del año la da «Destacado hoy» cuando llega el día.
- `apartados`: {clave, texto}, con `clave` de APARTADOS. `enlaces`: {texto, url}, solo https.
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
# Lo que delata un texto que caduca o una nota de revisión que no se publica.
EXPIRING = (("€", "un precio"), ("Quitado", "la nota «Quitado», que no se publica"))
LANGS = ("es", "eu", "en", "fr")
REVIEW_LANGS = ("eu", "en", "fr")
# Tipos de apartado de las fichas; el título de cada uno sale de i18n (plan.apartado.<clave>).
APARTADOS = ("cuando_donde", "que_encontraras", "que_hacer", "acceso", "acceso_visita", "acceso_accesibilidad",
             "acceso_recepcion", "entradas", "entradas_idiomas", "entradas_logistica", "inscripcion_dorsal")
SHORT_MAX = 400   # nombre, cuándo, textos de enlace, etiquetas
TEXT_MAX = 1200   # apartados y puntos de la introducción
# Recuadro de validación de coordenadas (SPECS §4.5), como en importar_imprescindibles.py.
BOX = {"lat": (43.21, 43.30), "lon": (-3.02, -2.87)}


class ImportError_(Exception):
    pass


def plan_id(cita_id: str) -> str:
    return f"{PREFIX}{cita_id}"


def _texts(where: str, value, warnings: list[str], limit: int = SHORT_MAX) -> dict[str, str]:
    """Texto {es, eu, en, fr}: `es` obligatorio; si falta otro idioma, aviso en `warnings`."""
    if not isinstance(value, dict):
        raise ImportError_(f"{where}: falta el texto {{es, eu, en, fr}}")
    extra = sorted(set(value) - set(LANGS))
    if extra:
        raise ImportError_(f"{where}: idioma desconocido {', '.join(extra)}")
    out = {}
    for lang in LANGS:
        text = value.get(lang)
        if text is None or (isinstance(text, str) and not text.strip()):
            if lang == "es":
                raise ImportError_(f"{where}: falta el texto en es")
            warnings.append(f"{where}: falta {lang} (la web pondrá el castellano)")
            continue
        if not isinstance(text, str):
            raise ImportError_(f"{where}: el texto en {lang} no es texto")
        text = text.strip()
        if len(text) > limit:
            raise ImportError_(f"{where}: el texto en {lang} pasa de {limit} caracteres")
        if YEAR_RE.search(text):
            raise ImportError_(f"{where}: el texto en {lang} lleva un año («{YEAR_RE.search(text)[0]}»): la ficha no debe caducar")
        for mark, what in EXPIRING:
            if mark in text:
                raise ImportError_(f"{where}: el texto en {lang} lleva {what}: la ficha no debe caducar")
        out[lang] = text
    return out


def _url(where: str, url) -> str:
    if not (isinstance(url, str) and url.startswith("https://") and len(url) > len("https://")
            and not any(c.isspace() for c in url)):
        raise ImportError_(f"{where}: la URL debe ser https («{url}»)")
    return url


def _apartados(cid: str, value, warnings: list[str]) -> list[dict]:
    if not isinstance(value, list) or not value:
        raise ImportError_(f"{cid}: «apartados» debe ser una lista con al menos un apartado")
    out = []
    for n, item in enumerate(value, 1):
        if not isinstance(item, dict) or set(item) != {"clave", "texto"}:
            raise ImportError_(f"{cid}: el apartado {n} debe ser {{clave, texto}}")
        if item["clave"] not in APARTADOS:
            raise ImportError_(f"{cid}: clave de apartado desconocida «{item['clave']}» (una de: {', '.join(APARTADOS)})")
        out.append({"clave": item["clave"],
                    "texto": _texts(f"{cid}: apartado «{item['clave']}»", item["texto"], warnings, TEXT_MAX)})
    return out


def _enlaces(cid: str, value, warnings: list[str]) -> list[dict]:
    if not isinstance(value, list):
        raise ImportError_(f"{cid}: «enlaces» debe ser una lista (vacía si no hay)")
    out = []
    for n, item in enumerate(value, 1):
        if not isinstance(item, dict) or set(item) != {"texto", "url"}:
            raise ImportError_(f"{cid}: el enlace {n} debe ser {{texto, url}}")
        out.append({"texto": _texts(f"{cid}: enlace {n}", item["texto"], warnings),
                    "url": _url(f"{cid}: enlace {n}", item["url"])})
    return out


def _revisar(where: str, value) -> None:
    if value is not None and not (isinstance(value, list) and all(v in REVIEW_LANGS for v in value)):
        raise ImportError_(f"{where}: «revisar» debe ser una lista de idiomas ({', '.join(REVIEW_LANGS)})")


def _intro(value, warnings: list[str]) -> dict | None:
    """«Cómo elegir según el plan»: título y puntos {etiqueta, texto}."""
    if value is None:
        return None
    if not isinstance(value, dict) or not isinstance(value.get("puntos"), list) or not value["puntos"]:
        raise ImportError_("intro: debe ser {titulo, puntos: [{etiqueta, texto}, …]}")
    _revisar("intro", value.get("revisar"))
    puntos = []
    for n, item in enumerate(value["puntos"], 1):
        if not isinstance(item, dict) or set(item) != {"etiqueta", "texto"}:
            raise ImportError_(f"intro: el punto {n} debe ser {{etiqueta, texto}}")
        puntos.append({"etiqueta": _texts(f"intro: punto {n}", item["etiqueta"], warnings),
                       "texto": _texts(f"intro: punto {n}", item["texto"], warnings, TEXT_MAX)})
    return {"titulo": _texts("intro: titulo", value.get("titulo"), warnings), "puntos": puntos}


def in_box(point: list[float]) -> bool:
    return BOX["lat"][0] <= point[0] <= BOX["lat"][1] and BOX["lon"][0] <= point[1] <= BOX["lon"][1]


def build(raw: str, places: dict, now: datetime, taken: set[str] = frozenset()) -> tuple[dict, list[str]]:
    """(destacados.json, resumen). `taken`: ids de los demás planes, con los que no puede chocar.
    Lanza ImportError_ si algo no cuadra."""
    try:
        citas = featured.parse_citas(raw)  # id, nombre y ventanas «cuando», como «Destacado hoy»
    except ValueError as exc:
        raise ImportError_(str(exc)) from exc
    doc = json.loads(raw)
    items_raw = {i["id"]: i for i in doc["citas"]}
    warnings: list[str] = []
    intro = _intro(doc.get("intro"), warnings)
    known = {p["id"]: p for p in places["lugares"]}
    # Ningún otro plan usa el prefijo: así los ids de las citas no pueden chocar con ninguno.
    clash = sorted(i for i in taken if i.startswith(PREFIX))
    if clash:
        raise ImportError_(f"Otros planes usan el prefijo «{PREFIX}»: {', '.join(clash)}")
    plans, qids, without_place = [], {}, []
    for cita in citas:
        item = items_raw[cita.id]
        pid = plan_id(cita.id)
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
        if "web" in item or "descripcion" in item:
            raise ImportError_(f"{cita.id}: «web» y «descripcion» ya no se usan: van en «enlaces» y «apartados»")
        _revisar(cita.id, item.get("revisar"))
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
            "titulo": _texts(f"{cita.id}: nombre", item.get("nombre"), warnings),
            "cuando": [{"desde": f"{w.desde[0]:02d}-{w.desde[1]:02d}", "hasta": f"{w.hasta[0]:02d}-{w.hasta[1]:02d}"}
                       for w in cita.cuando],
            "cuando_texto": _texts(f"{cita.id}: cuando_texto", item.get("cuando_texto"), warnings),
            "apartados": _apartados(cita.id, item.get("apartados"), warnings),
            "enlaces": _enlaces(cita.id, item.get("enlaces"), warnings),
            "coords": coords,
        }
        if coords is not None:
            place = known[lugar]
            plan["coords_origen"] = f"lugares.json:{lugar}"
            plan["lugar_nombre"] = {"es": place["nombre"], **({"eu": place["nombre_eu"]} if place.get("nombre_eu") else {})}
        plans.append(plan)
    summary = [f"{len(plans)} citas: {len(plans) - len(without_place)} con lugar, {len(without_place)} sin lugar"
               f" («Varios lugares»: {', '.join(without_place) or '—'}); {sum(1 for p in plans if p['enlaces'])} con enlaces;"
               f" {len(qids)} con QID; {'con' if intro else 'sin'} introducción"]
    summary += [f"  ⚠ {w}" for w in warnings]
    data = {"generado": now.isoformat(timespec="seconds")}
    if intro:
        data["intro"] = intro
    data["planes"] = plans
    return data, summary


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
    head = json.dumps({k: v for k, v in data.items() if k != "planes"}, ensure_ascii=False)[:-1]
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
