"""Fotos de DeBilbao para los lugares de la cola (SPECS §4.4, §12): de la incidencia a site/planes/fotos/.

DeBilbao adjunta las fotos en el formulario «Nuevo lugar» y GitHub las deja en el cuerpo como
`![…](https://github.com/user-attachments/assets/<uuid>)`. Solo se descargan esas URL (y las antiguas
de user-images.githubusercontent.com), sin token, siguiendo como mucho MAX_REDIRECTS redirecciones a
*.githubusercontent.com o al almacén S3 de GitHub (S3_HOST, el nombre exacto: es adonde redirige
user-attachments en un repositorio público, comprobado el 15-12-2026). Ninguna otra URL de imagen.
Como mucho MAX_PHOTOS por lugar y MAX_BYTES por foto.

En el Mac, sin dependencias: se reconoce el formato por los bytes (JPEG, PNG o HEIC), se lee aquí la
orientación EXIF y se gira con `sips` (herramienta de macOS, con lista de argumentos y sin shell),
que también la reduce a MAX_SIDE px como mucho y la pasa a JPEG. Después se le quitan todos los
metadatos (EXIF con el GPS, XMP, IPTC, comentarios) con strip_metadata(). Licencia: CC BY 4.0,
autor «Agenda Botxera» (decisión de DeBilbao, 15-12-2026).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import struct
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

USER_AGENT = "AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)"
TIMEOUT_S = 60
MAX_PHOTOS = 3
MAX_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_SIDE = 1280
QUALITY = 80
AUTOR = "Agenda Botxera"
LICENCIA = "CC BY 4.0"
LICENCIA_URL = "https://creativecommons.org/licenses/by/4.0/deed.es"
S3_HOST = "github-production-user-asset-6210df.s3.amazonaws.com"
ATTACHMENT_RE = re.compile(
    r"^https://github\.com/user-attachments/assets/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    r"|^https://user-images\.githubusercontent\.com/\d+/[\w.-]+$")
URL_RE = re.compile(r"https://[^\s<>\"'()\[\]]+")
HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}

# Orientación EXIF → operaciones de sips para dejar la foto derecha (-r gira en el sentido de las agujas).
TURNS = {1: [], 2: [["-f", "horizontal"]], 3: [["-r", "180"]], 4: [["-f", "vertical"]],
         5: [["-r", "90"], ["-f", "horizontal"]], 6: [["-r", "90"]],
         7: [["-r", "270"], ["-f", "horizontal"]], 8: [["-r", "270"]]}


class PhotoError(Exception):
    """Una foto que no se puede usar: se descarta esa foto y el lugar sigue."""


# ---------- Enlaces ----------

def attachment_urls(text: str | None) -> tuple[list[str], int]:
    """Las URL de adjuntos de GitHub del texto, sin repetir, y cuántas otras URL se han descartado."""
    found = [u.rstrip(".,;") for u in URL_RE.findall(text or "")]
    good = list(dict.fromkeys(u for u in found if ATTACHMENT_RE.match(u)))
    return good, len({u for u in found if not ATTACHMENT_RE.match(u)})


def allowed_hop(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    return (parts.scheme == "https" and parts.username is None and parts.port is None
            and (host == S3_HOST or host.endswith(".githubusercontent.com")))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url: str) -> tuple[str | None, bytes | None]:
    """Una petición sin seguir redirecciones: (Location, None) si redirige o (None, cuerpo).
    No lee más de MAX_BYTES + 1 bytes."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=TIMEOUT_S) as response:
            length = response.headers.get("Content-Length")
            if length and length.isdigit() and int(length) > MAX_BYTES:
                raise PhotoError(f"pasa de {MAX_BYTES // 1048576} MB")
            return None, response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400 and exc.headers.get("Location"):
            return exc.headers["Location"], None
        raise PhotoError(f"responde {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise PhotoError(f"sin respuesta ({exc})") from exc


def download(url: str, fetch: Callable[[str], tuple[str | None, bytes | None]] = fetch) -> bytes:
    """Los bytes de un adjunto de GitHub. Lanza PhotoError."""
    if not ATTACHMENT_RE.match(url):
        raise PhotoError("no es un adjunto de GitHub")
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        location, body = fetch(current)
        if body is not None:
            if len(body) > MAX_BYTES:
                raise PhotoError(f"pasa de {MAX_BYTES // 1048576} MB")
            return body
        current = urllib.parse.urljoin(current, location)
        if not allowed_hop(current):
            raise PhotoError(f"redirige fuera de GitHub ({urllib.parse.urlsplit(current).hostname})")
    raise PhotoError(f"más de {MAX_REDIRECTS} redirecciones")


# ---------- Bytes ----------

def sniff(raw: bytes) -> str | None:
    if raw[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if raw[4:8] == b"ftyp" and raw[8:12] in HEIC_BRANDS:
        return "heic"
    return None


def _tiff_orientation(tiff: bytes) -> int:
    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    if not order or len(tiff) < 8:
        return 1
    (ifd,) = struct.unpack(order + "I", tiff[4:8])
    if ifd + 2 > len(tiff):
        return 1
    (count,) = struct.unpack(order + "H", tiff[ifd:ifd + 2])
    for i in range(count):
        at = ifd + 2 + 12 * i
        if at + 12 > len(tiff):
            break
        tag, kind, _, value = struct.unpack(order + "HHI4s", tiff[at:at + 12])
        if tag == 0x0112 and kind == 3:
            (orientation,) = struct.unpack(order + "H", value[:2])
            return orientation if orientation in TURNS else 1
    return 1


TIFF_HEADERS = (b"MM\x00\x2a\x00\x00\x00\x08", b"II\x2a\x00\x08\x00\x00\x00")


def exif_orientation(raw: bytes) -> int:
    """Orientación EXIF (1–8; 1 si no hay) de un JPEG (APP1 «Exif»), un PNG (eXIf) o un HEIC (su
    elemento Exif, a veces sin el prefijo «Exif\\0\\0»: se busca la cabecera TIFF). sips no la aplica
    al pasar a JPEG, ni en los HEIC (comprobado el 15-12-2026): hay que girar a mano."""
    kind = sniff(raw)
    if kind == "jpeg":
        at = raw.find(b"Exif\x00\x00")
        return _tiff_orientation(raw[at + 6:at + 6 + 65536]) if at >= 0 else 1
    if kind == "png":
        at = raw.find(b"eXIf")
        return _tiff_orientation(raw[at + 4:at + 4 + 65536]) if at >= 0 else 1
    if kind == "heic":
        found = [at for at in (raw.find(h) for h in TIFF_HEADERS) if at >= 0]
        return _tiff_orientation(raw[min(found):min(found) + 65536]) if found else 1
    return 1


def _segments(jpeg: bytes):
    """Segmentos de cabecera de un JPEG: (marcador, inicio, fin), hasta SOS incluido."""
    if jpeg[:2] != b"\xff\xd8":
        raise PhotoError("no es un JPEG")
    at = 2
    while at + 4 <= len(jpeg):
        if jpeg[at] != 0xFF:
            raise PhotoError("JPEG roto")
        marker = jpeg[at + 1]
        if marker == 0xFF:  # relleno
            at += 1
            continue
        if marker in (0x01, *range(0xD0, 0xD8)):
            yield marker, at, at + 2
            at += 2
            continue
        (length,) = struct.unpack(">H", jpeg[at + 2:at + 4])
        if length < 2 or at + 2 + length > len(jpeg):
            raise PhotoError("JPEG roto")
        yield marker, at, at + 2 + length
        if marker == 0xDA:  # SOS: lo que sigue son los datos de la imagen
            return
        at += 2 + length
    raise PhotoError("JPEG sin datos de imagen")


SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def jpeg_size(jpeg: bytes) -> tuple[int, int]:
    for marker, start, _ in _segments(jpeg):
        if marker in SOF_MARKERS:
            height, width = struct.unpack(">HH", jpeg[start + 5:start + 9])
            return width, height
    raise PhotoError("JPEG sin tamaño")


def _keep(marker: int, segment: bytes) -> bool:
    if marker == 0xFE:                       # comentario
        return False
    if not 0xE0 <= marker <= 0xEF:           # tablas, cabecera de la imagen…
        return True
    return marker in (0xE0, 0xEE) or (marker == 0xE2 and segment[4:16] == b"ICC_PROFILE\x00")


def strip_metadata(jpeg: bytes) -> bytes:
    """El JPEG sin metadatos: quita APP1 (EXIF y XMP), APP13 (IPTC), los comentarios y cualquier
    otro APPn salvo APP0 (JFIF), el perfil ICC (APP2 «ICC_PROFILE») y APP14 (Adobe, hace falta
    para los colores). Lo que va después del final de la imagen (EOI) también se quita.
    Solo para JPEG de una imagen (los que escribe sips): los datos van de SOS a EOI."""
    out = [b"\xff\xd8"]
    data_start = None
    for marker, start, end in _segments(jpeg):
        segment = jpeg[start:end]
        if _keep(marker, segment):
            out.append(segment)
        if marker == 0xDA:
            data_start = end
    # En los datos comprimidos un 0xFF siempre va seguido de 0x00 o de un marcador: el primer FFD9
    # es el final de la imagen (lo que venga detrás, como las imágenes añadidas de MPF, se quita).
    eoi = jpeg.find(b"\xff\xd9", data_start or 0)
    if data_start is None or eoi < 0:
        raise PhotoError("JPEG sin final")
    return b"".join(out) + jpeg[data_start:eoi + 2]


# ---------- Proceso (sips) ----------

def _sips_size(path: Path, run) -> tuple[int, int]:
    result = run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)], capture_output=True, text=True,
                 timeout=60, check=False)
    width = re.search(r"pixelWidth:\s*(\d+)", result.stdout or "")
    height = re.search(r"pixelHeight:\s*(\d+)", result.stdout or "")
    if result.returncode != 0 or not width or not height:
        raise PhotoError("sips no puede leer la foto")
    return int(width.group(1)), int(height.group(1))


def process(raw: bytes, run=subprocess.run) -> tuple[bytes, int, int]:
    """La foto lista para publicar: (JPEG sin metadatos, ancho, alto). Lanza PhotoError."""
    kind = sniff(raw)
    if kind is None:
        raise PhotoError("no es JPEG, PNG ni HEIC")
    if run is subprocess.run and shutil.which("sips") is None:
        raise PhotoError("falta sips (solo hay en macOS)")
    with tempfile.TemporaryDirectory(prefix="agenda-foto-") as tmp:
        source = Path(tmp) / f"entrada.{ {'jpeg': 'jpg', 'png': 'png', 'heic': 'heic'}[kind] }"
        source.write_bytes(raw)
        width, height = _sips_size(source, run)
        steps = TURNS[exif_orientation(raw)]
        current = source
        # Primero se gira (cada operación por separado, para que el orden sea el de TURNS) y en la
        # última pasada se reduce y se pasa a JPEG: una sola compresión con pérdida si no hay volteo.
        for i, step in enumerate(steps[:-1]):
            target = Path(tmp) / f"paso{i}.png"
            _sips(run, [*step, "-s", "format", "png", str(current), "--out", str(target)])
            current = target
        last = steps[-1] if steps else []
        resize = ["-Z", str(MAX_SIDE)] if max(width, height) > MAX_SIDE else []
        out = Path(tmp) / "salida.jpg"
        _sips(run, [*last, *resize, "-s", "format", "jpeg", "-s", "formatOptions", str(QUALITY), str(current),
                    "--out", str(out)])
        jpeg = strip_metadata(out.read_bytes())
    width, height = jpeg_size(jpeg)
    if max(width, height) > MAX_SIDE:
        raise PhotoError("sips no la ha reducido")
    return jpeg, width, height


def _sips(run, args: list[str]) -> None:
    result = run(["sips", *args], capture_output=True, text=True, timeout=120, check=False)
    if result.returncode != 0:
        raise PhotoError(f"sips falla ({(result.stderr or '').strip()[:120]})")


def file_name(pid: str, jpeg: bytes) -> str:
    return f"{pid}-{hashlib.sha1(jpeg).hexdigest()[:8]}.jpg"
