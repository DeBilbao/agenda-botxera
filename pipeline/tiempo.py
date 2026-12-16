"""El tiempo en Bilbao con Euskalmet → site/data/tiempo.json (SPECS §2.5, §4.4).

Lo lanza «Publicar» (.github/workflows/update.yml) en cada despliegue y cada hora.
Nunca tumba la publicación: si Euskalmet falla, deja el tiempo.json publicado tal
cual (la web decide si aún sirve) o, si tampoco lo hay, no escribe nada; avisa con
una anotación «::warning::» y sale con 0. Solo un error de programación sale con 1.

Uso:
  EUSKALMET_CLAVE_FICHERO=… EUSKALMET_HUELLA_FICHERO=… \\
    python3 pipeline/tiempo.py --out site/data/tiempo.json [--guardar-respuestas DIR]
  python3 pipeline/tiempo.py --respuestas DIR --ahora 2026-12-16T10:20 --out /tmp/tiempo.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import euskalmet  # noqa: E402
from euskalmet import Client, EuskalmetError, NotFound  # noqa: E402
from sources import USER_AGENT  # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
PUBLISHED = "https://agendabotxera.eus/data/tiempo.json"

# Estación de «ahora»: la de Deusto, la más urbana de Bilbao con temperatura (SPECS §2.5).
STATION = None
STATION_NAME = "Deusto"
READING_MAX_AGE = timedelta(minutes=90)

# Bilbao, para saber si es de noche (salida y puesta del sol).
LAT, LON = 43.263, -2.935

SKIES = ("despejado", "poco_nuboso", "nuboso", "cubierto", "llovizna", "lluvia", "chubascos",
         "tormenta", "nieve", "granizo", "niebla", "desconocido")
NIGHT_SKIES = {"despejado", "poco_nuboso", "nuboso", "chubascos"}


class Log:
    def __init__(self, stream=sys.stdout):
        self.stream = stream
        self.github = os.environ.get("GITHUB_ACTIONS") == "true"

    def info(self, text: str) -> None:
        print(text, file=self.stream)

    def warn(self, text: str) -> None:
        print(f"::warning::{text}" if self.github else f"Aviso: {text}", file=self.stream)


# --- Credenciales -------------------------------------------------------------

def _secret(env: dict, value_name: str, file_name: str) -> str:
    if env.get(value_name):
        return env[value_name]
    if env.get(file_name):
        try:
            return Path(env[file_name]).expanduser().read_text(encoding="utf-8")
        except OSError:
            raise EuskalmetError(f"no se puede leer el fichero de {file_name}") from None
    raise EuskalmetError(f"falta {value_name} (o {file_name})")


def token_from_env(env: dict, now: datetime) -> str:
    key = euskalmet.parse_private_key(_secret(env, "EUSKALMET_CLAVE_PRIVADA", "EUSKALMET_CLAVE_FICHERO"))
    fingerprint = _secret(env, "EUSKALMET_HUELLA", "EUSKALMET_HUELLA_FICHERO")
    return euskalmet.make_jwt(key, fingerprint, int(now.timestamp()))


# --- Descarga -----------------------------------------------------------------

def download(client: Client, now: datetime, log: Log, *, station: str | None = STATION) -> dict:
    """Pide lo necesario (6 peticiones como mucho). Devuelve las respuestas en bruto."""
    today = now.date()
    raw: dict = {"emitido_dia": today}
    try:
        raw["diaria"] = client.get(euskalmet.daily_path(today, today))
    except NotFound:
        # De madrugada, la previsión de hoy aún no se ha emitido: vale la de ayer.
        raw["emitido_dia"] = today - timedelta(days=1)
        raw["diaria"] = client.get(euskalmet.daily_path(raw["emitido_dia"], today))
    issued = raw["emitido_dia"]
    raw["tendencia"] = _optional(client, euskalmet.trends_path(issued, today), log)
    raw["horas"] = [_optional(client, euskalmet.hourly_path(issued, today), log)]
    if now.hour >= 12:
        raw["horas"].append(_optional(client, euskalmet.hourly_path(issued, today + timedelta(days=1)), log))
    raw["estacion"] = _optional(client, euskalmet.station_current_path(station), log) if station else None
    return raw


def _optional(client: Client, path: str, log: Log):
    try:
        return client.get(path)
    except EuskalmetError as exc:
        log.warn(f"Euskalmet: {exc}")
        return None


def explore(client: Client, log: Log) -> None:
    """Solo con --guardar-respuestas y sin STATION: guarda la lista de estaciones para elegir."""
    candidates = list(dict.fromkeys(_find_named(client.get("/euskalmet/stations"), "deusto")))
    for station_id, name in candidates:
        log.info(f"Estación candidata: {station_id} ({name})")
    if not candidates:
        log.warn("no aparece ninguna estación con «Deusto» en el nombre")
        return
    station_id = candidates[0][0]
    for path in (f"/euskalmet/stations/{station_id}", euskalmet.station_current_path(station_id)):
        _optional(client, path, log)


def explore_days(client: Client, issued: date, log: Log) -> None:
    """Para ver hasta qué día publica Euskalmet la previsión diaria (con su texto)."""
    for ahead in (1, 2, 3):
        _optional(client, euskalmet.daily_path(issued, issued + timedelta(days=ahead)), log)


def _find_named(data, needle: str):
    if isinstance(data, dict):
        name = next((v for v in data.values() if isinstance(v, str) and needle in v.lower()), None)
        ident = data.get("stationId") or data.get("id") or data.get("key")
        if name and isinstance(ident, str):
            yield ident.rsplit("/", 1)[-1], name
        for value in data.values():
            yield from _find_named(value, needle)
    elif isinstance(data, list):
        for item in data:
            yield from _find_named(item, needle)


# --- Normalización ------------------------------------------------------------

def build(raw: dict, now: datetime, log: Log) -> dict:
    raise NotImplementedError("pendiente de las respuestas reales de Euskalmet")


def is_night(moment: datetime) -> bool:
    """Antes de la salida o después de la puesta del sol en Bilbao (aprox. NOAA, ±2 min)."""
    sunrise, sunset = sun_times(moment.date())
    return not sunrise <= moment.astimezone(MADRID) < sunset


def sun_times(day: date) -> tuple[datetime, datetime]:
    n = day.timetuple().tm_yday
    gamma = 2 * math.pi / 365 * (n - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                       - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
            - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
            - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))
    lat = math.radians(LAT)
    cos_ha = (math.cos(math.radians(90.833)) / (math.cos(lat) * math.cos(decl))
              - math.tan(lat) * math.tan(decl))
    ha = math.degrees(math.acos(max(-1.0, min(1.0, cos_ha))))
    midnight = datetime(day.year, day.month, day.day, tzinfo=ZoneInfo("UTC"))
    rise = midnight + timedelta(minutes=720 - 4 * (LON + ha) - eqtime)
    set_ = midnight + timedelta(minutes=720 - 4 * (LON - ha) - eqtime)
    return rise.astimezone(MADRID), set_.astimezone(MADRID)


# --- Respaldo y salida --------------------------------------------------------

def previous(url: str) -> bytes | None:
    """El tiempo.json publicado, si es un JSON con «generado». Nuestro propio dominio."""
    request = urllib.request.Request(f"{url}?t={int(time.time())}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read(1_000_000)
        data = json.loads(raw)
    except Exception:  # noqa: BLE001 — sin respaldo no pasa nada: la web oculta el tiempo
        return None
    return raw if isinstance(data, dict) and isinstance(data.get("generado"), str) else None


def write_atomic(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)


def parse_now(value: str | None) -> datetime:
    if not value:
        return datetime.now(MADRID)
    moment = datetime.fromisoformat(value)
    return moment.replace(tzinfo=MADRID) if moment.tzinfo is None else moment.astimezone(MADRID)


def main(argv: list[str] | None = None, *, env: dict | None = None, log: Log | None = None,
         fallback=previous) -> int:
    parser = argparse.ArgumentParser(description="El tiempo en Bilbao con Euskalmet → tiempo.json")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--respuestas", type=Path, help="leer las respuestas de este directorio, sin red")
    parser.add_argument("--guardar-respuestas", type=Path, help="guardar aquí las respuestas en bruto")
    parser.add_argument("--ahora", help="hora de referencia ISO (por defecto, ahora en Europe/Madrid)")
    parser.add_argument("--anterior", default=PUBLISHED, help="tiempo.json publicado, para el respaldo")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env
    log = log or Log()
    now = parse_now(args.ahora)

    try:
        if args.respuestas:
            fetch = euskalmet.directory_fetcher(args.respuestas)
        else:
            fetch = euskalmet.http_fetcher(token_from_env(env, now))
        exploring = bool(args.guardar_respuestas) and STATION is None
        client = Client(fetch, save_to=args.guardar_respuestas,
                        limit=euskalmet.MAX_REQUESTS + (6 if exploring else 0))
        if exploring:
            explore(client, log)
        raw = download(client, now, log)
        if exploring:
            explore_days(client, raw["emitido_dia"], log)
            log.info(f"Respuestas guardadas en {args.guardar_respuestas} ({client.requests} peticiones)")
            return 0
        data = build(raw, now, log)
    except EuskalmetError as exc:
        log.warn(f"Euskalmet no responde ({exc}); se mantiene el tiempo publicado")
        old = fallback(args.anterior)
        if old is None:
            log.warn("tampoco hay un tiempo.json publicado: la web no enseñará el tiempo")
        else:
            write_atomic(args.out, old)
        return 0

    write_atomic(args.out, (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    log.info(f"Tiempo: {len(data['horas'])} horas, {len(data['dias'])} días, "
             f"ahora {data['ahora']['origen'] if data.get('ahora') else 'sin dato'}; "
             f"{client.requests} peticiones a Euskalmet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
