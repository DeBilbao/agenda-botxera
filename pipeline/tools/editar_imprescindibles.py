"""Editor local de data/imprescindibles.json (los «Imprescindibles» de la pestaña «Planes»).

    python3 pipeline/tools/editar_imprescindibles.py                 # descarga el RDF una vez
    python3 pipeline/tools/editar_imprescindibles.py --rdf FICHERO   # con un RDF ya descargado

Abre un formulario en http://127.0.0.1:8765/ para cambiar, añadir, quitar y ordenar lugares. Cada
cambio se valida con el mismo código que el importador (importar_imprescindibles.build). «Guardar»
escribe data/imprescindibles.json; «Guardar e importar» escribe además
site/planes/imprescindibles.json y, con «Wikimedia» marcado, las fichas ampliadas y las fotos
(importar_imprescindibles --wikimedia). Después hay que subir VERSION en site/sw.js y el ?v= de las URL con pipeline/tools/subir_version.py.

Cada lugar tiene su QID de Wikidata, con un botón que busca candidatos por el nombre: el editor no
elige ninguno solo. Las peticiones a Wikimedia las hace este servidor, no la página.

Solo librería estándar. Escucha únicamente en 127.0.0.1, comprueba la cabecera Host y exige en
cada escritura un código que solo conoce la página servida (contra peticiones de otras webs).
Se para con Ctrl+C.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import secrets
import sys
import urllib.parse
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import importar_imprescindibles as imp  # noqa: E402
import wikimedia  # noqa: E402
from sources import SourceError, read_source  # noqa: E402

KEY_ORDER = ("id", "rdf", "titulo", "categoria", "direccion", "direccion_origen", "lugar", "coords", "coords_origen", "osm",
             "osm_distancia_m", "qid", "foto", "web", "horario", "telefono", "cocina", "terraza", "accesible", "nota",
             "nota_eu", "fotos_propias", "fuente_incidencia")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


# ---------- Lógica (sin red ni disco: se puede probar) ----------

def clean_entry(raw: dict) -> dict:
    """Entrada de la selección con las claves en su orden y sin campos vacíos."""
    eu = raw.get("titulo", {}).get("eu", "")
    if isinstance(eu, dict):  # nombre en euskera pendiente de revisión (cola de lugares)
        text = str(eu.get("texto") or "").strip()
        eu = {"texto": text, "_revisar": True} if text and eu.get("_revisar") else text
    else:
        eu = str(eu or "").strip()
    entry = {
        "id": str(raw.get("id", "")).strip(),
        "titulo": {"es": str(raw.get("titulo", {}).get("es", "")).strip(), "eu": eu},
        "categoria": str(raw.get("categoria", "")).strip(),
        "direccion": str(raw.get("direccion", "")).strip(),
    }
    # Sin «rdf»: lugar propio (de la cola), con sus coordenadas.
    if str(raw.get("rdf") or "").strip():
        entry["rdf"] = str(raw["rdf"]).strip()
    else:
        coords = raw.get("coords")
        if isinstance(coords, list) and len(coords) == 2 and all(isinstance(c, (int, float)) for c in coords):
            entry["coords"] = coords
        if str(raw.get("coords_origen") or "").strip():
            entry["coords_origen"] = str(raw["coords_origen"]).strip()
        for key in ("direccion_origen", "horario", "telefono", "accesible"):
            if str(raw.get(key) or "").strip():
                entry[key] = str(raw[key]).strip()
        if isinstance(raw.get("cocina"), list) and raw["cocina"]:
            entry["cocina"] = [str(c) for c in raw["cocina"]]
        if raw.get("terraza") is True:
            entry["terraza"] = True
        if isinstance(raw.get("fuente_incidencia"), int):
            entry["fuente_incidencia"] = raw["fuente_incidencia"]
    for key in ("nota", "nota_eu", "web"):
        if str(raw.get(key) or "").strip():
            entry[key] = str(raw[key]).strip()
    # Fotos de DeBilbao (de la cola): el formulario no las edita, solo las conserva.
    if isinstance(raw.get("fotos_propias"), list) and raw["fotos_propias"]:
        entry["fotos_propias"] = raw["fotos_propias"]
    if str(raw.get("lugar") or "").strip():
        entry["lugar"] = str(raw["lugar"]).strip()
    if str(raw.get("osm") or "").strip():
        entry["osm"] = str(raw["osm"]).strip()
        try:
            entry["osm_distancia_m"] = int(raw["osm_distancia_m"])
        except (KeyError, TypeError, ValueError):
            pass  # sin distancia (o no numérica): se queda solo el objeto de OSM
    if str(raw.get("qid") or "").strip():
        entry["qid"] = str(raw["qid"]).strip().upper()
    # «foto»: fichero de Commons en vez de P18, o false para no publicar ninguna.
    if raw.get("foto") is False:
        entry["foto"] = False
    elif str(raw.get("foto") or "").strip():
        entry["foto"] = str(raw["foto"]).strip()
    return {k: entry[k] for k in KEY_ORDER if k in entry}


def validate(selection: list[dict], rdf: bytes, places: dict) -> tuple[list[dict], dict | None, list[str], list[str]]:
    """Devuelve (selección limpia, datos publicables o None, resumen, errores)."""
    entries = [clean_entry(e) for e in selection]
    errors = [f"{e['id'] or '(sin id)'}: el id solo puede llevar minúsculas, números y guiones"
              for e in entries if not ID_RE.match(e["id"])]
    if errors:
        return entries, None, [], errors
    try:
        data, summary = imp.build(rdf, {"imprescindibles": entries}, places, datetime.now(ZoneInfo("Europe/Madrid")))
    except (imp.ImportError_, KeyError, ValueError) as exc:
        return entries, None, [], [str(exc)]
    return entries, data, summary, []


def serialize_selection(comment: str, entries: list[dict]) -> str:
    return json.dumps({"_comentario": comment, "imprescindibles": entries}, ensure_ascii=False, indent=2) + "\n"


# ---------- Servidor ----------

PHOTO_RE = re.compile(r"^/fotos/([a-z0-9-]+\.(?:jpg|png))$")


def ficha_preview(ficha: dict) -> dict:
    """Lo que el editor enseña de una ficha tras importar: foto, autor, licencia y el comienzo de los textos."""
    foto = ficha.get("foto")
    return {
        "qid": ficha["qid"],
        "foto": {"src": "/fotos/" + foto["src"].rsplit("/", 1)[-1], "autor": foto["autor"], "licencia": foto["licencia"],
                 "fuente_url": foto["fuente_url"]} if foto else None,
        "texto": {lang: t["extracto"][:180] + ("…" if len(t["extracto"]) > 180 else "")
                  for lang, t in (ficha.get("texto") or {}).items()},
        "web": ficha.get("web"), "anio": ficha.get("anio"),
    }


class Editor:
    def __init__(self, rdf: bytes, selection_path: Path, places_path: Path, out_path: Path,
                 fichas_dir: Path = imp.FICHAS, fotos_dir: Path = imp.FOTOS, client_factory=wikimedia.Client):
        self.rdf = rdf
        self.selection_path = selection_path
        self.places_path = places_path
        self.out_path = out_path
        self.fichas_dir = fichas_dir
        self.fotos_dir = fotos_dir
        self.client_factory = client_factory
        self.token = secrets.token_urlsafe(24)
        self.rdf_places = imp.parse_rdf(rdf)

    def selection(self) -> dict:
        return json.loads(self.selection_path.read_text(encoding="utf-8"))

    def places(self) -> dict:
        return json.loads(self.places_path.read_text(encoding="utf-8"))

    def initial(self) -> dict:
        places = self.places()
        return {
            "seleccion": self.selection()["imprescindibles"],
            "categorias": list(imp.CATEGORIES),
            "rdf": [{"es": name, "eu": p["eu"], "direccion": p["direccion"], "tipo": p["tipo"],
                     "coords": [round(c, 5) for c in p["coords"]]} for name, p in sorted(self.rdf_places.items())],
            "lugares": [{"id": p["id"], "nombre": p.get("nombre", p["id"]), "coords": p.get("coords")}
                        for p in places["lugares"] if p.get("coords")],
        }

    def check(self, body: dict) -> dict:
        entries, data, summary, errors = validate(body.get("seleccion", []), self.rdf, self.places())
        result = {"ok": not errors, "errores": errors, "resumen": summary}
        if data:
            result["planes"] = {p["id"]: {"coords": p["coords"], "origen": p["coords_origen"]} for p in data["planes"]}
        return result | {"_entries": entries, "_data": data}

    def save(self, body: dict, publish: bool) -> dict:
        result = self.check(body)
        if not result["ok"]:
            return result
        data, selection = result["_data"], {"imprescindibles": result["_entries"]}
        fichas = photos = None
        if publish and body.get("wikimedia"):
            # Primero se descarga todo; si algo falla, no se escribe nada (tampoco la selección).
            try:
                today = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
                fichas, photos, lines = imp.collect_wikimedia(data, selection, self.client_factory(), today)
            except wikimedia.WikimediaError as exc:
                return result | {"ok": False, "errores": [f"Wikimedia: {exc}. No se ha guardado nada."]}
            result["resumen"] = result["resumen"] + lines
        elif publish:
            result["resumen"] = result["resumen"] + imp.mark_existing_fichas(data, selection, self.fichas_dir)
        comment = self.selection().get("_comentario", "")
        self.selection_path.write_text(serialize_selection(comment, result["_entries"]), encoding="utf-8")
        result["guardado"] = str(self.selection_path)
        if publish:
            if fichas is not None:
                imp.write_wikimedia(fichas, photos, self.fichas_dir, self.fotos_dir, keep=imp.own_photo_files(data))
                result["fichas"] = {pid: ficha_preview(f) for pid, f in fichas.items()}
            self.out_path.write_text(imp.serialize(data), encoding="utf-8")
            result["importado"] = str(self.out_path)
        return result

    def search(self, body: dict) -> dict:
        text = str(body.get("q", "")).strip()
        if not text:
            return {"ok": False, "errores": ["Escribe un nombre para buscar"]}
        try:
            return {"ok": True, "candidatos": self.client_factory().search(text)}
        except wikimedia.WikimediaError as exc:
            return {"ok": False, "errores": [str(exc)]}

    def photo(self, name: str) -> bytes | None:
        path = self.fotos_dir / name
        return path.read_bytes() if path.is_file() else None


def make_handler(editor: Editor, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # sin ruido en la terminal
            pass

        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict) -> None:
            clean = {k: v for k, v in payload.items() if not k.startswith("_")}
            self._send(status, json.dumps(clean, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _host_ok(self) -> bool:
            return self.headers.get("Host") in allowed_hosts

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, b"Host no permitido", "text/plain; charset=utf-8")
            path = urllib.parse.urlsplit(self.path).path
            if path == "/favicon.ico":
                return self._send(204, b"", "image/x-icon")
            if path in ("/", "/index.html"):
                page = PAGE.replace("__TOKEN__", editor.token)
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            if path == "/api/datos":
                return self._json(200, editor.initial())
            match = PHOTO_RE.match(path)
            if match and (raw := editor.photo(match.group(1))) is not None:
                return self._send(200, raw, mimetypes.guess_type(match.group(1))[0])
            self._send(404, b"No encontrado", "text/plain; charset=utf-8")

        def do_POST(self):
            if not self._host_ok() or not secrets.compare_digest(self.headers.get("X-Token", ""), editor.token):
                return self._send(403, b"No permitido", "text/plain; charset=utf-8")
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._json(400, {"ok": False, "errores": ["Petición no válida"]})
            routes = {
                "/api/validar": lambda: editor.check(body),
                "/api/guardar": lambda: editor.save(body, publish=False),
                "/api/importar": lambda: editor.save(body, publish=True),
                "/api/buscar": lambda: editor.search(body),
            }
            if self.path not in routes:
                return self._send(404, b"No encontrado", "text/plain; charset=utf-8")
            try:
                self._json(200, routes[self.path]())
            except OSError as exc:
                self._json(500, {"ok": False, "errores": [f"No se ha podido escribir: {exc}"]})

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Editor local de data/imprescindibles.json.")
    parser.add_argument("--rdf", type=Path, help="leer el RDF de este fichero en vez de descargarlo")
    parser.add_argument("--guardar-rdf", type=Path, help="guardar el RDF descargado en este fichero, para la próxima vez")
    parser.add_argument("--puerto", type=int, default=8765)
    parser.add_argument("--no-abrir", action="store_true", help="no abrir el navegador")
    args = parser.parse_args(argv)
    try:
        rdf = args.rdf.read_bytes() if args.rdf else read_source(imp.RDF_URL)
        if args.guardar_rdf and not args.rdf:
            args.guardar_rdf.write_bytes(rdf)
        editor = Editor(rdf, imp.SELECTION, imp.PLACES, imp.OUT)
    except (imp.ImportError_, SourceError, OSError, ValueError) as exc:
        print(f"✖ {exc}", file=sys.stderr)
        return 1
    server = ThreadingHTTPServer(("127.0.0.1", args.puerto), make_handler(editor, args.puerto))
    url = f"http://127.0.0.1:{args.puerto}/"
    print(f"Editor de Imprescindibles en {url} (Ctrl+C para salir)")
    if not args.no_abrir:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nHasta luego.")
    finally:
        server.server_close()
    return 0


PAGE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Editor de Imprescindibles</title>
<style>
  :root { color-scheme: light dark; --bg: #f6f4f2; --card: #fff; --line: #d9d3cf; --text: #1f1a19; --muted: #6b625f;
          --accent: #80590f; --ok: #2e7d32; --err: #b3261e; --focus: #1a73e8; }
  @media (prefers-color-scheme: dark) { :root { --bg: #151211; --card: #1f1a19; --line: #3a3331; --text: #f3eeeb;
          --muted: #b3a9a5; --accent: #e6be6a; --ok: #8fd694; --err: #ffb4ab; --focus: #5c9dff; } }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.45 system-ui, sans-serif; background: var(--bg); color: var(--text); }
  header { position: sticky; top: 0; z-index: 2; display: flex; flex-wrap: wrap; gap: .5rem; align-items: center;
           padding: .75rem 1rem; background: var(--card); border-bottom: 1px solid var(--line); }
  h1 { font-size: 1.1rem; margin: 0 auto 0 0; }
  main { max-width: 72rem; margin: 0 auto; padding: 1rem; }
  button, select, input { font: inherit; color: inherit; }
  button { padding: .45rem .8rem; border: 1px solid var(--line); border-radius: .5rem; background: var(--card); cursor: pointer; }
  button.primary { background: var(--accent); border-color: var(--accent); color: var(--card); font-weight: 600; }
  button:disabled { opacity: .5; cursor: default; }
  :focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
  input, select { width: 100%; padding: .4rem .5rem; border: 1px solid var(--line); border-radius: .4rem; background: var(--bg); }
  label { display: grid; gap: .2rem; font-size: .8rem; color: var(--muted); }
  #status { width: 100%; margin: 0; font-size: .9rem; }
  #status.err { color: var(--err); } #status.ok { color: var(--ok); }
  .toolbar { display: flex; flex-wrap: wrap; gap: .5rem; align-items: end; margin-bottom: 1rem; }
  .toolbar label { min-width: 16rem; flex: 1; }
  ol { list-style: none; margin: 0; padding: 0; display: grid; gap: .75rem; }
  li.item { background: var(--card); border: 1px solid var(--line); border-left: 4px solid var(--accent); border-radius: .6rem; padding: .75rem; }
  li.item.bad { border-left-color: var(--err); }
  .grid { display: grid; gap: .5rem; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); }
  .row { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; justify-content: space-between; margin-top: .5rem; font-size: .85rem; color: var(--muted); }
  .row .actions { display: flex; gap: .35rem; }
  .num { font-weight: 700; color: var(--accent); margin-right: .25rem; }
  .warn { color: var(--err); }
  a { color: var(--focus); }
  .check { display: inline-flex; gap: .35rem; align-items: center; font-size: .85rem; color: var(--text); }
  .check input { width: auto; }
  .qid { display: flex; gap: .35rem; align-items: end; }
  .qid label { flex: 1; }
  .panel { margin-top: .5rem; padding: .5rem .75rem; border: 1px dashed var(--line); border-radius: .5rem; font-size: .85rem; }
  .panel ul { margin: .25rem 0 0; padding: 0; list-style: none; display: grid; gap: .4rem; }
  .panel li { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; justify-content: space-between; }
  .preview { display: grid; grid-template-columns: 7rem 1fr; gap: .75rem; align-items: start; }
  .preview img { width: 7rem; height: auto; border-radius: .35rem; }
  .preview p { margin: 0 0 .25rem; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
</style>
</head>
<body>
<header>
  <h1>Imprescindibles · <span id="count">0</span> lugares</h1>
  <button type="button" id="validate">Validar</button>
  <button type="button" id="save">Guardar</button>
  <label class="check"><input type="checkbox" id="wm" checked> Con Wikimedia (fotos y textos; tarda un par de minutos)</label>
  <button type="button" id="import" class="primary">Guardar e importar</button>
  <p id="status" role="status" aria-live="polite">Cargando…</p>
</header>
<main>
  <div class="toolbar">
    <label>Buscar en la lista<input type="search" id="filter" placeholder="Nombre, id o dirección"></label>
    <label>Añadir un lugar del RDF<select id="add"><option value="">Elige un lugar…</option></select></label>
  </div>
  <datalist id="rdf-names"></datalist>
  <datalist id="place-ids"></datalist>
  <ol id="list"></ol>
</main>
<script>
const TOKEN = '__TOKEN__';
const NAMES = { museo: 'Museo', iglesia: 'Iglesia', arquitectura: 'Arquitectura', bar: 'Bar (Comer y beber)', restaurante: 'Restaurante (Comer y beber)', copas: 'Copas (Comer y beber)' };
let data = null, entries = [], results = {}, previews = {}, searches = {}, dirty = false;
const $ = (s) => document.querySelector(s);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) node.addEventListener(k.slice(2), v); else node.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) if (c != null) node.append(c);
  return node;
}

function status(text, kind = '') { const s = $('#status'); s.textContent = text; s.className = kind; }

function slug(text) {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

function haversine([a, b], [c, d]) {
  const r = (x) => x * Math.PI / 180, h = Math.sin(r(c - a) / 2) ** 2 + Math.cos(r(a)) * Math.cos(r(c)) * Math.sin(r(d - b) / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(h));
}

function guessCategory(type) {
  if (/Museum/.test(type)) return 'museo';
  if (/Religious/.test(type)) return 'iglesia';
  return 'arquitectura';
}

// Lugar de lugares.json a menos de 60 m (para sugerir sus coordenadas verificadas).
function nearPlace(coords) {
  let best = null;
  for (const p of data.lugares) { const d = haversine(coords, p.coords); if (d < 60 && (!best || d < best.d)) best = { id: p.id, d }; }
  return best;
}

function markDirty() { dirty = true; status('Hay cambios sin guardar.'); }

function field(label, input) { return el('label', {}, label, input); }

function input(entry, key, sub, extra = {}) {
  let value = sub ? entry[key]?.[sub] : entry[key];
  if (value && typeof value === 'object') value = value.texto; // nombre en euskera pendiente de revisión
  return el('input', { value: value ?? '', ...extra, oninput: (e) => {
    if (sub) entry[key] = { ...entry[key], [sub]: e.target.value }; else entry[key] = e.target.value;
    if (key === 'rdf') { delete entry.osm; delete entry.osm_distancia_m; }
    markDirty();
  } });
}

function item(entry, index) {
  const res = results[entry.id];
  const rdf = data.rdf.find((r) => r.es === entry.rdf);
  const own = !entry.rdf && entry.coords;
  const coords = res?.coords || rdf?.coords || entry.coords;
  const check = entry.lugar ? `lugares.json (${entry.lugar})`
    : own ? `${entry.coords_origen === 'usuario:enlace-mapa' ? 'punto del enlace (confirmado por DeBilbao)' : `OSM ${entry.osm} a ${entry.osm_distancia_m ?? '?'} m del enlace`}`
    : entry.osm ? `RDF, contrastado con OSM ${entry.osm} a ${entry.osm_distancia_m ?? '?'} m` : null;
  const category = el('select', { onchange: (e) => { entry.categoria = e.target.value; markDirty(); } },
    data.categorias.map((c) => el('option', { value: c, selected: c === entry.categoria }, NAMES[c] || c)));
  return el('li', { class: `item${rdf || own ? '' : ' bad'}`, 'data-id': entry.id },
    el('div', { class: 'grid' },
      field('Nombre (castellano)', input(entry, 'titulo', 'es')),
      field('Nombre (euskera, pendiente de revisión)', input(entry, 'titulo', 'eu')),
      field('Categoría', category),
      field('Dirección (como se verá)', input(entry, 'direccion')),
      field('Id (en la URL: #/plan/<id>)', input(entry, 'id', null, { pattern: '[a-z0-9-]+' })),
      field('Nombre en el RDF (para emparejar)', input(entry, 'rdf', null, { list: 'rdf-names' })),
      field('Lugar de lugares.json (opcional: usa sus coordenadas)', input(entry, 'lugar', null, { list: 'place-ids' })),
      el('div', { class: 'qid' },
        field('QID de Wikidata (sin él, ficha sin foto ni texto)', input(entry, 'qid', null, { pattern: 'Q[1-9][0-9]*', placeholder: 'Q12345' })),
        entry.qid ? el('a', { href: `https://www.wikidata.org/wiki/${encodeURIComponent(entry.qid)}`, target: '_blank', rel: 'noopener' }, 'ver') : null),
      photoField(entry),
      field('Por qué ir (castellano, opcional)', input(entry, 'nota', null, { maxlength: 400 })),
      field('Por qué ir (euskera, opcional)', input(entry, 'nota_eu', null, { maxlength: 400 }))),
    el('div', { class: 'row' },
      el('button', { type: 'button', onclick: () => search(entry) }, 'Buscar en Wikidata'),
      el('span', {}, 'Comprueba el elemento en Wikidata antes de usarlo: hay homónimos (el puente, el barrio, la institución…).')),
    searchPanel(entry, coords),
    previewPanel(entry),
    el('div', { class: 'row' },
      el('span', {}, el('span', { class: 'num' }, `${index + 1}.`),
        rdf ? `RDF: ${rdf.es} · ${rdf.direccion} · ${rdf.tipo}`
          : own ? `Lugar propio${entry.fuente_incidencia ? ` (incidencia #${entry.fuente_incidencia})` : ''}` : el('span', { class: 'warn' }, 'No está en el RDF'),
        ' · ', check || el('span', { class: 'warn' }, 'coordenadas sin contrastar'),
        coords ? [' · ', el('a', { href: `https://www.openstreetmap.org/?mlat=${coords[0]}&mlon=${coords[1]}#map=18/${coords[0]}/${coords[1]}`, target: '_blank', rel: 'noopener' }, 'ver en OSM')] : null),
      el('span', { class: 'actions' },
        el('button', { type: 'button', 'aria-label': `Subir ${entry.titulo.es}`, disabled: index === 0, onclick: () => move(index, -1) }, '↑'),
        el('button', { type: 'button', 'aria-label': `Bajar ${entry.titulo.es}`, disabled: index === entries.length - 1, onclick: () => move(index, 1) }, '↓'),
        el('button', { type: 'button', 'aria-label': `Quitar ${entry.titulo.es}`, onclick: () => remove(index) }, 'Quitar'))));
}

function photoField(entry) {
  const none = entry.foto === false;
  const name = el('input', { value: typeof entry.foto === 'string' ? entry.foto : '', placeholder: 'Por defecto, la de Wikidata (P18)', disabled: none,
    oninput: (e) => { if (e.target.value.trim()) entry.foto = e.target.value; else delete entry.foto; markDirty(); } });
  const box = el('input', { type: 'checkbox', checked: none, onchange: (e) => {
    if (e.target.checked) entry.foto = false; else delete entry.foto;
    markDirty(); render();
  } });
  return el('div', {}, field('Foto (fichero de Commons, sin «File:»)', name), el('label', { class: 'check' }, box, 'Sin foto'));
}

function searchPanel(entry, coords) {
  const found = searches[entry.id];
  if (!found) return null;
  if (found.error) return el('div', { class: 'panel warn' }, found.error);
  if (!found.list) return el('div', { class: 'panel' }, 'Buscando…');
  if (!found.list.length) return el('div', { class: 'panel' }, 'Sin candidatos en Wikidata.');
  return el('div', { class: 'panel' }, el('strong', {}, `Candidatos para «${entry.titulo.es}»:`),
    el('ul', {}, found.list.map((c) => el('li', {},
      el('span', {}, el('a', { href: `https://www.wikidata.org/wiki/${c.qid}`, target: '_blank', rel: 'noopener' }, c.qid), ` ${c.etiqueta}`,
        c.descripcion ? ` — ${c.descripcion}` : '',
        ` · artículo ${c.es ? 'es' : '--'}/${c.eu ? 'eu' : '--'} · ${c.foto ? 'con foto' : 'sin foto'}`,
        c.coords && coords ? ` · a ${Math.round(haversine(coords, c.coords))} m` : ' · sin coordenadas'),
      el('button', { type: 'button', onclick: () => { entry.qid = c.qid; delete searches[entry.id]; markDirty(); render(); } }, 'Usar este')))),
    el('button', { type: 'button', onclick: () => { delete searches[entry.id]; render(); } }, 'Cerrar'));
}

function previewPanel(entry) {
  const p = previews[entry.id];
  if (!p) return null;
  return el('div', { class: 'panel preview' },
    p.foto ? el('img', { src: `${p.foto.src}?t=${Date.now()}`, alt: '' }) : el('span', { class: 'warn' }, 'Sin foto'),
    el('div', {},
      p.foto ? el('p', {}, `Foto: ${p.foto.autor} · ${p.foto.licencia} · `, el('a', { href: p.foto.fuente_url, target: '_blank', rel: 'noopener' }, 'Commons')) : null,
      el('p', {}, `es: ${p.texto.es || '— sin texto'}`),
      el('p', {}, `eu: ${p.texto.eu || '— sin texto'}`),
      el('p', {}, `Año: ${p.anio ?? '—'} · web: ${p.web || '—'}`)));
}

async function search(entry) {
  searches[entry.id] = {};
  render();
  try {
    const r = await post('/api/buscar', { q: entry.titulo.es });
    searches[entry.id] = r.ok ? { list: r.candidatos } : { error: r.errores.join(' · ') };
  } catch (error) {
    searches[entry.id] = { error: error.message };
  }
  render();
}

function render() {
  const q = slug($('#filter').value);
  const list = $('#list');
  list.replaceChildren(...entries.map((e, i) => [e, i])
    .filter(([e]) => !q || slug(`${e.id} ${e.titulo.es} ${e.titulo.eu} ${e.direccion}`).includes(q))
    .map(([e, i]) => item(e, i)));
  $('#count').textContent = entries.length;
  const used = new Set(entries.map((e) => e.rdf));
  $('#add').replaceChildren(el('option', { value: '' }, `Elige un lugar… (${data.rdf.length - used.size} sin usar)`),
    ...data.rdf.filter((r) => !used.has(r.es)).map((r) => el('option', { value: r.es }, `${r.es} — ${r.tipo} — ${r.direccion}`)));
}

function move(index, delta) {
  const [e] = entries.splice(index, 1);
  entries.splice(index + delta, 0, e);
  markDirty(); render();
  document.querySelector(`li[data-id="${CSS.escape(e.id)}"] button[aria-label^="${delta < 0 ? 'Subir' : 'Bajar'}"]`)?.focus();
}

function remove(index) {
  if (!confirm(`¿Quitar «${entries[index].titulo.es}» de la lista?`)) return;
  entries.splice(index, 1);
  markDirty(); render();
}

function add(name) {
  const r = data.rdf.find((x) => x.es === name);
  if (!r) return;
  const near = nearPlace(r.coords);
  const entry = { id: slug(r.es), rdf: r.es, titulo: { es: r.es, eu: r.eu }, categoria: guessCategory(r.tipo), direccion: r.direccion };
  if (near) entry.lugar = near.id;
  entries.push(entry);
  markDirty(); $('#filter').value = ''; render();
  status(`Añadido al final. Escribe bien el nombre y la dirección (el RDF los trae en mayúsculas)${near ? `; usa las coordenadas de «${near.id}», a ${Math.round(near.d)} m` : ''}.`);
  document.querySelector('#list li:last-child input')?.focus();
}

async function post(path, body = { seleccion: entries }) {
  const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN }, body: JSON.stringify(body) });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

async function run(path, okText) {
  for (const b of document.querySelectorAll('header button')) b.disabled = true;
  const wm = path === '/api/importar' && $('#wm').checked;
  if (wm) status('Importando con Wikimedia: puede tardar un par de minutos…');
  try {
    const r = await post(path, { seleccion: entries, wikimedia: wm });
    results = r.planes || {};
    if (r.fichas) previews = r.fichas;
    if (!r.ok) { status(`No se ha guardado nada. ${r.errores.join(' · ')}`, 'err'); return; }
    if (path !== '/api/validar') dirty = false;
    status(`${okText} ${r.resumen.join(' · ')}`, 'ok');
    render();
  } catch (error) {
    status(`Error: ${error.message}`, 'err');
  } finally {
    for (const b of document.querySelectorAll('header button')) b.disabled = false;
  }
}

$('#validate').addEventListener('click', () => run('/api/validar', 'Todo cuadra.'));
$('#save').addEventListener('click', () => run('/api/guardar', 'Guardado en data/imprescindibles.json.'));
$('#import').addEventListener('click', () => run('/api/importar',
  'Guardado e importado a site/planes/imprescindibles.json. Sube VERSION en site/sw.js y el ?v= de las URL con pipeline/tools/subir_version.py (lo exige test_versions).'));
$('#filter').addEventListener('input', render);
$('#add').addEventListener('change', (e) => { add(e.target.value); e.target.value = ''; });
window.addEventListener('beforeunload', (e) => { if (dirty) e.preventDefault(); });

fetch('/api/datos').then((r) => r.json()).then((d) => {
  data = d;
  entries = d.seleccion.map((e) => ({ ...e, titulo: { ...e.titulo } }));
  $('#rdf-names').replaceChildren(...d.rdf.map((r) => el('option', { value: r.es })));
  $('#place-ids').replaceChildren(...d.lugares.map((p) => el('option', { value: p.id }, p.nombre)));
  render();
  status('Listo. Los cambios se comprueban con el importador al validar o guardar.');
}).catch((error) => status(`No se han podido cargar los datos: ${error.message}`, 'err'));
</script>
</body>
</html>
"""


if __name__ == "__main__":
    sys.exit(main())
