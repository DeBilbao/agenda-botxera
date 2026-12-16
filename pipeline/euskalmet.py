"""Cliente de la API de Euskalmet (SPECS §2.5): firma del JWT y peticiones.

La API pide en cada petición un JWT firmado con RS256 con la clave privada de
DeBilbao. Python no trae RSA, pero la firma PKCS#1 v1.5 con SHA-256 es corta:
se lee el PEM (PKCS#8 o PKCS#1) con un lector ASN.1 mínimo y se firma con
pow(m, d, n). Así no hace falta ni una dependencia ni openssl.

La clave y la huella nunca se escriben en ningún sitio: ni en el log ni en los
errores (que tampoco muestran el contenido del PEM).
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

BASE = "https://api.euskadi.eus"
LOCATION = "/euskalmet/weather/regions/basque_country/zones/great_bilbao/locations/bilbao"
MAX_REQUESTS = 8
TIMEOUT = 30
JWT_LIFETIME = 3600

# Reclamaciones fijas del JWT, según la documentación del gestor de claves (16-12-2026).
# «iss» es el id de la API Key (no un nombre nuestro): en eso manda el gestor sobre
# «How to use Meteo Rest Services», que pone de ejemplo un nombre de empresa.
AUDIENCE = "met01.apikey"
ISSUER = "od00"
VERSION = "1.0.0"

RSA_OID = bytes.fromhex("2a864886f70d010101")  # 1.2.840.113549.1.1.1 (rsaEncryption)
# Prefijo DigestInfo de SHA-256 (RFC 8017, §9.2, nota 1).
SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


class EuskalmetError(Exception):
    """Fallo de la API, de la red o de la clave. Nunca lleva la clave ni la huella."""


class KeyFormatError(EuskalmetError):
    pass


@dataclass(frozen=True)
class RsaKey:
    n: int
    e: int
    d: int

    @property
    def size(self) -> int:
        return (self.n.bit_length() + 7) // 8

    def __repr__(self) -> str:  # que un print o un traceback no la enseñen
        return f"RsaKey({self.n.bit_length()} bits)"


# --- ASN.1 / DER mínimo -------------------------------------------------------

def _der(data: bytes, pos: int = 0) -> tuple[int, bytes, int]:
    """Lee un elemento DER: (etiqueta, contenido, posición siguiente)."""
    try:
        tag = data[pos]
        length = data[pos + 1]
        pos += 2
        if length & 0x80:
            count = length & 0x7F
            if not 1 <= count <= 4:
                raise KeyFormatError("longitud DER no admitida")
            length = int.from_bytes(data[pos:pos + count], "big")
            pos += count
    except IndexError:
        raise KeyFormatError("la clave está cortada") from None
    end = pos + length
    if end > len(data):
        raise KeyFormatError("la clave está cortada")
    return tag, data[pos:end], end


def _sequence(data: bytes) -> list[tuple[int, bytes]]:
    tag, body, _ = _der(data)
    if tag != 0x30:
        raise KeyFormatError("se esperaba una secuencia ASN.1")
    items, pos = [], 0
    while pos < len(body):
        item_tag, value, pos = _der(body, pos)
        items.append((item_tag, value))
    return items


def _rsa_private_key(der: bytes) -> RsaKey:
    """RSAPrivateKey de PKCS#1: version, n, e, d, p, q, dp, dq, qi."""
    items = _sequence(der)
    if len(items) < 4 or any(tag != 0x02 for tag, _ in items[:4]):
        raise KeyFormatError("no es una clave privada RSA")
    version, n, e, d = (int.from_bytes(value, "big") for _, value in items[:4])
    if version != 0 or n < 2 ** 1023 or not 1 < d < n:
        raise KeyFormatError("clave RSA no admitida (multiprimo o de menos de 1024 bits)")
    return RsaKey(n=n, e=e, d=d)


def _pkcs8(der: bytes) -> RsaKey:
    """PrivateKeyInfo de PKCS#8: version, algoritmo, OCTET STRING con la RSAPrivateKey."""
    items = _sequence(der)
    if len(items) < 3 or items[1][0] != 0x30 or items[2][0] != 0x04:
        raise KeyFormatError("PKCS#8 con un formato inesperado")
    oid_tag, oid, _ = _der(items[1][1])
    if (oid_tag, oid) != (0x06, RSA_OID):
        raise KeyFormatError("la clave no es RSA")
    return _rsa_private_key(items[2][1])


PEM_RE = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----(.*?)-----END \1-----", re.S)


def parse_private_key(pem: str) -> RsaKey:
    """Lee una clave privada RSA en PEM (PKCS#8 «PRIVATE KEY» o PKCS#1 «RSA PRIVATE KEY»)."""
    match = PEM_RE.search(pem or "")
    if not match:
        raise KeyFormatError("no se encuentra un bloque PEM")
    kind, body = match.group(1), match.group(2)
    if "ENCRYPTED" in kind or "Proc-Type:" in body:
        raise KeyFormatError("la clave está cifrada con contraseña; hace falta sin cifrar")
    try:
        der = base64.b64decode("".join(body.split()), validate=True)
    except ValueError:
        raise KeyFormatError("el bloque PEM no es base64 válido") from None
    if kind == "PRIVATE KEY":
        return _pkcs8(der)
    if kind == "RSA PRIVATE KEY":
        return _rsa_private_key(der)
    raise KeyFormatError(f"tipo de clave no admitido: {kind}")


# --- RS256 y JWT --------------------------------------------------------------

def sign_rs256(key: RsaKey, message: bytes) -> bytes:
    """RSASSA-PKCS1-v1_5 con SHA-256 (RFC 8017, §8.2.1). Determinista."""
    digest = SHA256_PREFIX + hashlib.sha256(message).digest()
    padding = key.size - len(digest) - 3
    if padding < 8:
        raise KeyFormatError("clave demasiado corta")
    encoded = b"\x00\x01" + b"\xff" * padding + b"\x00" + digest
    signature = pow(int.from_bytes(encoded, "big"), key.d, key.n)
    return signature.to_bytes(key.size, "big")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _json_part(value: dict) -> str:
    return b64url(json.dumps(value, separators=(",", ":")).encode("utf-8"))


def make_jwt(key: RsaKey, fingerprint: str, now: int) -> str:
    login_id = "".join(fingerprint.split())
    if not login_id:
        raise KeyFormatError("la huella está vacía")
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "aud": AUDIENCE, "iss": ISSUER, "version": VERSION,
        "iat": now, "exp": now + JWT_LIFETIME, "loginId": login_id,
    }
    signing_input = f"{_json_part(header)}.{_json_part(claims)}"
    return f"{signing_input}.{b64url(sign_rs256(key, signing_input.encode('ascii')))}"


# --- Rutas --------------------------------------------------------------------

def _ymd(day: date) -> str:
    return f"{day:%Y/%m/%d}"


def daily_path(issued: date, day: date) -> str:
    return f"{LOCATION}/forecast/at/{_ymd(issued)}/for/{day:%Y%m%d}"


def trends_path(issued: date, day: date) -> str:
    return f"{LOCATION}/forecast/trends/at/{_ymd(issued)}/for/{day:%Y%m%d}"


def hourly_path(issued: date, day: date) -> str:
    return f"{LOCATION}/forecast/trends/measures/at/{_ymd(issued)}/for/{day:%Y%m%d}"


def station_readings_path(station: str, day: date) -> str:
    """Todas las lecturas del día de la estación, cada 10 minutos (una sola petición).

    «/stations/{id}/current» no sirve: da los datos de la estación, no sus lecturas.
    """
    return f"/euskalmet/readings/aggregated/byDay/forStation/{station}/at/{_ymd(day)}"


def file_name(path: str) -> str:
    """Nombre de fichero de una respuesta guardada: la ruta sin el prefijo y con «_»."""
    return path.removeprefix("/euskalmet/").replace("/", "_") + ".json"


# --- Peticiones ---------------------------------------------------------------

class NotFound(EuskalmetError):
    """404: la previsión o la lectura aún no existe."""


class Unreachable(EuskalmetError):
    """Sin conexión o sin respuesta a tiempo: no se insiste en esta ejecución."""


Fetcher = Callable[[str], bytes]


def http_fetcher(token: str, *, opener: Callable = urllib.request.urlopen) -> Fetcher:
    def fetch(path: str) -> bytes:
        # Sin User-Agent propio: api.euskadi.eus responde 404 a los que nos identifican
        # (SPECS §12, 13-12-2026). Se queda el de urllib, como con KulturKlik.
        request = urllib.request.Request(BASE + path, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json",
        })
        try:
            with opener(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            code = _error_code(exc)
            exc.close()
            if exc.code == 404:
                raise NotFound(f"404 en {path}") from None
            raise EuskalmetError(f"HTTP {exc.code}{code} en {path}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise Unreachable(f"sin respuesta de Euskalmet en {path}: {type(exc).__name__}") from None
    return fetch


def _error_code(exc: urllib.error.HTTPError) -> str:
    """Solo el código de error de la API (p. ej. «NULL_JWT_BEARER»), nunca el cuerpo entero."""
    try:
        code = json.loads(exc.read()[:2000]).get("code")
    except (ValueError, AttributeError, OSError):
        return ""
    return f" ({code})" if isinstance(code, str) and re.fullmatch(r"[A-Z0-9_]{1,60}", code) else ""


def directory_fetcher(directory: Path) -> Fetcher:
    def fetch(path: str) -> bytes:
        target = directory / file_name(path)
        if not target.exists():
            raise NotFound(f"no hay respuesta guardada para {path}")
        return target.read_bytes()
    return fetch


class Client:
    """Hace como mucho MAX_REQUESTS peticiones, cada ruta una sola vez (AGENTS, regla 7).

    Tras un fallo de red no pide nada más: desde Actions, api.euskadi.eus a veces no
    acepta la conexión (16-12-2026: 134 s sin respuesta y, al repetir, bien).
    """

    def __init__(self, fetch: Fetcher, *, save_to: Path | None = None, limit: int = MAX_REQUESTS):
        self._fetch = fetch
        self._save_to = save_to
        self._limit = limit
        self._seen: dict[str, object] = {}
        self.requests = 0
        self._down: Unreachable | None = None

    def get(self, path: str):
        if path in self._seen:
            cached = self._seen[path]
            if isinstance(cached, EuskalmetError):
                raise cached
            return cached
        if self._down is not None:
            raise Unreachable(f"no se pide {path}: Euskalmet no respondía")
        if self.requests >= self._limit:
            raise EuskalmetError(f"tope de {self._limit} peticiones por ejecución")
        self.requests += 1
        try:
            raw = self._fetch(path)
        except EuskalmetError as exc:
            self._seen[path] = exc
            if isinstance(exc, Unreachable):
                self._down = exc
            raise
        if self._save_to is not None:
            self._save_to.mkdir(parents=True, exist_ok=True)
            (self._save_to / file_name(path)).write_bytes(raw)
        data = decode(raw)
        self._seen[path] = data
        return data


def decode(raw: bytes):
    """Euskalmet responde a veces en ISO-8859-1 aunque el JSON debería ir en UTF-8."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        return json.loads(text)
    except ValueError:
        raise EuskalmetError("respuesta que no es JSON") from None
