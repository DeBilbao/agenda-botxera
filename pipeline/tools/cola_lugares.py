"""Cola de lugares: incidencias «Nuevo lugar» de GitHub → data/imprescindibles.json (SPECS §4.4, §4.6).

DeBilbao apunta un lugar desde el móvil con el formulario «Nuevo lugar» (.github/ISSUE_TEMPLATE/
nuevo-lugar.yml) y el Mac lo procesa en su siguiente pasada (scripts/actualizar.sh):

    python3 pipeline/tools/cola_lugares.py                       # lee la cola y procesa
    python3 pipeline/tools/cola_lugares.py --pendientes F        # solo mira la cola y la guarda en F
    python3 pipeline/tools/cola_lugares.py --desde-fichero F     # procesa F (respuesta de la API guardada
                                                                 #  o una lista de lugares) sin pedir la cola

Una sola petición a la API de GitHub por pasada, sin token (el repositorio es público y cualquiera
puede usar el formulario). Solo cuentan las incidencias cuyo autor tiene un id de AUTHOR_IDS (el id
numérico, no el login, que se puede cambiar y ocupar) y author_association OWNER. La etiqueta solo
filtra la consulta: el formulario se la pone a cualquiera. Las ajenas se ignoran sin tocarlas y solo
salen en el registro con su número. Nunca se leen los comentarios, solo el cuerpo, que es texto no
fiable: se parsea aquí, nunca pasa por la shell, y la nota es texto plano con un límite. Como mucho
MAX_PER_RUN lugares por pasada (los más antiguos); el resto espera a la siguiente.

Por incidencia: enlace del mapa → punto (enlaces_mapas.py) → OSM (osm_lugar.py) → QID (de OSM o de
los enlaces que pegue DeBilbao, nunca por búsqueda de nombre) → entrada nueva en la selección. Luego
se importa todo con importar_imprescindibles.py (RDF una vez; Wikimedia solo para los nuevos con QID).
Una incidencia que no se puede resolver se queda abierta, sale en el resumen y se reintenta en la
próxima pasada. Si la importación falla, no se escribe nada.

Con --cerradas F escribe en F los números de las incidencias hechas, una por línea: actualizar.sh
pone «Closes #N» en el commit y GitHub las cierra al llegar a main.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import enlaces_mapas as maps  # noqa: E402
import importar_imprescindibles as imp  # noqa: E402
import osm_lugar  # noqa: E402
import wikimedia  # noqa: E402
from sources import SourceError, read_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OSM_CACHE = ROOT / "data" / "osmcache.json"
REPO = "DeBilbao/agenda-botxera"
LABEL = "lugar-nuevo"
API_URL = f"https://api.github.com/repos/{REPO}/issues?labels={LABEL}&state=open&per_page=100"
USER_AGENT = "AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)"
# Solo estas cuentas pueden añadir lugares, por id numérico (33664199 = DeBilbao) y como OWNER del
# repositorio. Cambiarlo es una decisión (SPECS §12).
AUTHOR_IDS = (33664199,)
AUTHOR_ASSOCIATION = "OWNER"
MAX_PER_RUN = 10

# Etiquetas del formulario (las de .github/ISSUE_TEMPLATE/nuevo-lugar.yml) → campo.
FIELDS = {
    "enlace del mapa": "enlace",
    "otros enlaces": "enlaces",
    "categoria": "categoria",
    "por que ir": "nota",
    "por que ir, en euskera": "nota_eu",
}
CATEGORY_IDS = {"museo": "museo", "iglesia": "iglesia", "arquitectura": "arquitectura",
                "bar": "bar", "restaurante": "restaurante", "copas": "copas"}
LIMITS = {"enlace": 600, "enlaces": 2000, "nota": imp.NOTE_MAX, "nota_eu": imp.NOTE_MAX, "categoria": 60, "titulo": 120}
NO_RESPONSE = "_No response_"
URL_RE = re.compile(r"https?://[^\s<>\"'()]+")
WIKIDATA_RE = re.compile(r"^https://(?:www\.|m\.)?wikidata\.org/(?:wiki|entity)/(Q[1-9]\d*)$")
WIKIPEDIA_RE = re.compile(r"^https://(es|eu)\.(?:m\.)?wikipedia\.org/wiki/([^?#]+)$")
TITLE_PREFIX = re.compile(r"^\s*lugar\s*:\s*", re.I)


class QueueError(ValueError):
    """Incidencia que no se puede procesar: se queda abierta."""


# ---------- Funciones puras ----------

def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()


def clean_text(value: str) -> str:
    """Texto plano en una línea: sin caracteres de control ni espacios de más."""
    value = "".join(ch if ch.isprintable() or ch in "\n\t" else " " for ch in value)
    return re.sub(r"\s+", " ", value).strip()


def parse_body(body: str | None) -> dict[str, str]:
    """Campos del formulario a partir del cuerpo de la incidencia (secciones «### Etiqueta»)."""
    fields: dict[str, str] = {}
    current = None
    lines: list[str] = []

    def flush():
        if current:
            value = "\n".join(lines).strip()
            fields[current] = "" if value == NO_RESPONSE else value

    for line in (body or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("### "):
            flush()
            current = FIELDS.get(plain(line[4:]).rstrip(" ."))
            lines = []
        elif current:
            lines.append(line)
    flush()
    return fields


def check_limits(fields: dict[str, str]) -> None:
    for key, value in fields.items():
        if len(value) > LIMITS.get(key, 600):
            raise QueueError(f"«{key}» pasa de {LIMITS.get(key, 600)} caracteres")


def category_of(value: str) -> str:
    key = plain(value).split(" ")[0] if value else ""
    if key not in CATEGORY_IDS:
        raise QueueError(f"categoría desconocida «{value[:40]}»")
    return CATEGORY_IDS[key]


def urls_in(text: str | None) -> list[str]:
    return [u.rstrip(".,;)") for u in URL_RE.findall(text or "")]


def title_name(title: str | None) -> str | None:
    name = clean_text(TITLE_PREFIX.sub("", title or ""))
    return name[:LIMITS["titulo"]] or None


def is_allowed(issue: dict, author_ids=AUTHOR_IDS) -> bool:
    """De una cuenta autorizada (id numérico y OWNER), con la etiqueta y que no sea un PR. El login no
    cuenta: se puede cambiar y otra persona lo puede ocupar."""
    labels = {(label.get("name") if isinstance(label, dict) else label) for label in issue.get("labels") or []}
    user_id = (issue.get("user") or {}).get("id")
    return (type(user_id) is int and user_id in author_ids
            and issue.get("author_association") == AUTHOR_ASSOCIATION and LABEL in labels
            and "pull_request" not in issue and type(issue.get("number")) is int)


def screen(issues: list[dict], limit: int = MAX_PER_RUN) -> tuple[list[dict], list[str]]:
    """Las incidencias que cuentan (las más antiguas primero, como mucho `limit`) y las notas del registro:
    las ajenas, solo con su número (no se tocan), y las que esperan a la pasada siguiente."""
    allowed = sorted((i for i in issues if is_allowed(i)), key=lambda i: i["number"])
    notes = []
    ignored = [i.get("number") for i in issues if not is_allowed(i)]
    if ignored:  # con un tope, por si alguien llena la cola de incidencias
        shown = ", ".join(f"#{n}" for n in ignored[:20]) + (f" y {len(ignored) - 20} más" if len(ignored) > 20 else "")
        notes.append(f"ignoradas (no son de DeBilbao): {shown}")
    if len(allowed) > limit:
        notes.append(f"{len(allowed) - limit} esperan a la siguiente pasada (máximo {limit} por pasada)")
    return allowed[:limit], notes


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", plain(text)).strip("-")
    return slug[:50].strip("-") or "lugar"


def unique_id(name: str, taken: set[str]) -> str:
    base = slugify(name)
    pid, n = base, 2
    while pid in taken:
        pid, n = f"{base}-{n}", n + 1
    return pid


def wikidata_qid(links: list[str]) -> str | None:
    for link in links:
        match = WIKIDATA_RE.match(link)
        if match:
            return match.group(1)
    return None


def wikipedia_article(links: list[str]) -> tuple[str, str] | None:
    for link in links:
        match = WIKIPEDIA_RE.match(link)
        if match:
            return match.group(1), urllib.parse.unquote(match.group(2)).replace("_", " ")
    return None


def official_web(links: list[str]) -> str | None:
    """El primer enlace https que no es de Wikipedia, Wikidata ni de un mapa."""
    for link in links:
        host = (urllib.parse.urlsplit(link).hostname or "").lower()
        if (link.startswith("https://") and host not in maps.ALLOWED_HOSTS
                and not host.endswith(("wikipedia.org", "wikidata.org"))):
            return link
    return None


def address_hint(value: str | None) -> str | None:
    """De la dirección de Apple («Calle X, 55, 48013 Bilbao, …») se quedan calle y número."""
    if not value:
        return None
    parts = [p.strip() for p in value.split(",")]
    if len(parts) >= 2 and re.fullmatch(r"\d+\s*\w?", parts[1]):
        return f"{parts[0]}, {parts[1]}"
    return parts[0] or None


def entries_from_simple(items: list[dict]) -> list[dict]:
    """Lista de lugares escrita a mano ([{enlace, categoria, titulo?, enlaces?, nota?, nota_eu?}])
    como si fueran incidencias, sin número (para la primera carga con --desde-fichero)."""
    out = []
    for item in items:
        body = "\n\n".join(f"### {label}\n\n{item.get(key) or NO_RESPONSE}" for label, key in
                           (("Enlace del mapa", "enlace"), ("Otros enlaces", "enlaces"), ("Categoría", "categoria"),
                            ("Por qué ir", "nota"), ("Por qué ir, en euskera", "nota_eu")))
        out.append({"number": None, "title": f"Lugar: {item.get('titulo') or ''}", "body": body})
    return out


# ---------- Procesar ----------

@dataclass
class Context:
    selection: dict
    fetch_location: Callable[[str], str | None] = maps.fetch_location
    nominatim: osm_lugar.Nominatim = field(default_factory=osm_lugar.Nominatim)
    wikimedia_client: object | None = None
    log: list[str] = field(default_factory=list)

    def client(self):
        if self.wikimedia_client is None:
            self.wikimedia_client = wikimedia.Client()
        return self.wikimedia_client


def find_qid(ctx: Context, links: list[str], osm_qid: str | None) -> str | None:
    qid = wikidata_qid(links)
    if qid:
        return qid
    article = wikipedia_article(links)
    if article:
        summary = ctx.client().summary(*article)
        item = (summary or {}).get("wikibase_item")
        if not item or not imp.QID_RE.match(item):
            raise QueueError(f"el artículo de Wikipedia «{article[1]}» no existe o no tiene elemento de Wikidata")
        return item
    return osm_qid


def basque_label(ctx: Context, qid: str) -> str | None:
    entity = ctx.client().entities([qid], "labels", "eu").get(qid, {})
    return ((entity.get("labels") or {}).get("eu") or {}).get("value")


def build_entry(ctx: Context, issue: dict, taken: set[str]) -> dict:
    """Entrada de la selección para una incidencia. Lanza QueueError, maps.LinkError,
    osm_lugar.OsmError o wikimedia.WikimediaError (la incidencia se queda abierta)."""
    fields = parse_body(issue.get("body"))
    check_limits(fields)
    links_in_field = urls_in(fields.get("enlace"))
    if not links_in_field:
        raise QueueError("falta el enlace del mapa")
    categoria = category_of(fields.get("categoria", ""))
    final, _ = maps.resolve(links_in_field[0], ctx.fetch_location)
    point = maps.point_from_url(final)
    here = (point.lat, point.lon) if point.lat is not None else None
    if here and not imp.in_box(here):
        raise QueueError(f"el punto {here} está fuera de Bilbao")
    name = title_name(issue.get("title"))
    place = osm_lugar.complete(ctx.nominatim, here, [name, point.nombre], point.osm)
    if not imp.in_box(place.coords):
        raise QueueError(f"el punto {place.coords} está fuera de Bilbao")
    links = urls_in(fields.get("enlaces"))
    qid = find_qid(ctx, links, place.qid)
    nombre = name or place.nombre or point.nombre
    if not nombre:
        raise QueueError("sin nombre: escríbelo en el título («Lugar: …»)")
    direccion = place.direccion or address_hint(point.direccion)
    if not direccion:
        raise QueueError("ni OSM ni el enlace dan una dirección")
    eu = place.nombre_eu or (basque_label(ctx, qid) if qid else None)
    entry = {
        "id": unique_id(nombre, taken),
        "titulo": {"es": nombre, "eu": eu or {"texto": nombre, "_revisar": True}},
        "categoria": categoria,
        "direccion": direccion,
        "coords": list(place.coords),
        "coords_origen": place.coords_origen,
    }
    if place.osm:
        entry["osm"] = place.osm
        entry["osm_distancia_m"] = place.osm_distancia_m
    if qid:
        entry["qid"] = qid
    web = place.web or official_web(links)
    if web:
        entry["web"] = web
    if place.horario:
        entry["horario"] = place.horario
    for key in ("nota", "nota_eu"):
        if fields.get(key):
            entry[key] = clean_text(fields[key])
    if issue.get("number") is not None:
        entry["fuente_incidencia"] = issue["number"]
    return entry


def label(issue: dict) -> str:
    number = issue.get("number")
    return f"#{number}" if number is not None else f"«{title_name(issue.get('title')) or 'sin título'}»"


def process(issues: list[dict], ctx: Context) -> tuple[list[dict], list[int]]:
    """Entradas nuevas y números de incidencias ya hechas (también las que ya estaban en la selección)."""
    entries = ctx.selection["imprescindibles"]
    taken = {e["id"] for e in entries}
    done_before = {e.get("fuente_incidencia") for e in entries if e.get("fuente_incidencia")}
    new, closed = [], []
    for issue in issues:
        if issue.get("number") in done_before:
            ctx.log.append(f"  {label(issue)}: ya estaba en la selección; se cierra")
            closed.append(issue["number"])
            continue
        try:
            entry = build_entry(ctx, issue, taken)
        except (QueueError, maps.LinkError, osm_lugar.OsmError, wikimedia.WikimediaError) as exc:
            ctx.log.append(f"  ✖ {label(issue)}: {exc} (se queda abierta)")
            continue
        taken.add(entry["id"])
        new.append(entry)
        origin = entry["coords_origen"] + (f" a {entry['osm_distancia_m']} m del enlace" if "osm" in entry else "")
        ctx.log.append(f"  ✔ {label(issue)} → {entry['id']} ({entry['categoria']}; {origin}"
                       f"{'; ' + entry['qid'] if 'qid' in entry else ''})")
    return new, closed


def fetch_issues(opener: Callable[[str], bytes] | None = None) -> list[dict]:
    """Una petición a la API de GitHub, sin token."""
    if opener is None:
        def opener(url):
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
    data = json.loads(opener(API_URL))
    if not isinstance(data, list):
        raise ValueError("la API de GitHub no ha devuelto una lista")
    return data


def run(issues: list[dict], ctx: Context, *, rdf_loader: Callable[[], bytes], places: dict, now: datetime,
        out: Path, selection_path: Path, fichas_dir: Path, fotos_dir: Path) -> tuple[list[int], bool]:
    """Procesa la cola y escribe. Devuelve (incidencias hechas, si se ha escrito algo)."""
    new, closed = process(issues, ctx)
    if not new:
        return closed, False
    selection = {**ctx.selection, "imprescindibles": ctx.selection["imprescindibles"] + new}
    with_qid = {e["id"] for e in new if e.get("qid")}
    try:
        data, fichas, photos, summary = imp.import_selection(
            rdf_loader(), selection, places, now, wikimedia_client=ctx.client() if with_qid else None,
            solo=with_qid if with_qid else None, fichas_dir=fichas_dir)
    except (imp.ImportError_, SourceError, wikimedia.WikimediaError, OSError, ValueError, KeyError) as exc:
        ctx.log.append(f"  ✖ No se importa nada ({exc}); las incidencias se quedan abiertas")
        return closed, False
    selection_path.write_text(json.dumps(selection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary += imp.write_import(data, fichas, photos, out, fichas_dir, fotos_dir, with_qid if with_qid else set())
    ctx.log += ["  " + line for line in summary]
    closed += [e["fuente_incidencia"] for e in new if "fuente_incidencia" in e]
    return closed, True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Procesa la cola de lugares (incidencias «Nuevo lugar»).")
    parser.add_argument("--pendientes", type=Path, help="solo mirar la cola: guardarla en este fichero y salir")
    parser.add_argument("--desde-fichero", type=Path, help="procesar este fichero en vez de pedir la cola")
    parser.add_argument("--cerradas", type=Path, help="escribir aquí los números de las incidencias hechas")
    parser.add_argument("--rdf", type=Path, help="leer el RDF del Ayuntamiento de este fichero")
    args = parser.parse_args(argv)
    notes: list[str] = []
    try:
        if args.desde_fichero:
            raw = json.loads(args.desde_fichero.read_text(encoding="utf-8"))
            if raw and "body" in raw[0] and "user" in raw[0]:
                issues, notes = screen(raw)
            else:
                issues = entries_from_simple(raw)[:MAX_PER_RUN]
        else:
            issues, notes = screen(fetch_issues())
    except (OSError, ValueError) as exc:
        print(f"Cola de lugares: no se ha podido leer ({exc})")
        return 1
    # Una sola línea: con la cola vacía, es lo único que queda en el registro.
    status = (f"{len(issues)} pendiente(s)" if issues else "vacía") + "".join(f" · {n}" for n in notes)
    if args.pendientes:
        args.pendientes.write_text(json.dumps(issues, ensure_ascii=False), encoding="utf-8")
        print(f"Cola de lugares: {status}")
        return 0
    if not issues:
        print(f"Cola de lugares: {status}")
        if args.cerradas:
            args.cerradas.write_text("", encoding="utf-8")
        return 0
    selection = json.loads(imp.SELECTION.read_text(encoding="utf-8"))
    places = json.loads(imp.PLACES.read_text(encoding="utf-8"))
    nominatim = osm_lugar.Nominatim.from_file(OSM_CACHE)
    ctx = Context(selection=selection, nominatim=nominatim)
    rdf_loader = (lambda: args.rdf.read_bytes()) if args.rdf else (lambda: read_source(imp.RDF_URL))
    print(f"Cola de lugares: {status}")
    closed, wrote = run(issues, ctx, rdf_loader=rdf_loader, places=places, now=datetime.now(ZoneInfo("Europe/Madrid")),
                        out=imp.OUT, selection_path=imp.SELECTION, fichas_dir=imp.FICHAS, fotos_dir=imp.FOTOS)
    nominatim.save(OSM_CACHE)
    print("\n".join(ctx.log))
    if args.cerradas:
        args.cerradas.write_text("".join(f"{n}\n" for n in closed), encoding="utf-8")
    print(f"Hechas: {', '.join(f'#{n}' for n in closed) or 'ninguna'}" + (" · escrito" if wrote else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
