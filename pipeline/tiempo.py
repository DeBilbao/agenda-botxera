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
import re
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

# Estación de «ahora»: Deusto (C039), la única meteorológica del municipio con nombre de
# barrio céntrico (la otra es Zorrotza, C03A); lista pública de estaciones de Euskalmet,
# 16-12-2026 (SPECS §2.5).
STATION = "C039"
STATION_NAME = "Deusto"
FORECAST_TEXT_DAYS = 3  # la previsión diaria con texto llega a hoy y dos días más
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
    """Pide lo necesario: 8 peticiones como mucho. Devuelve las respuestas en bruto."""
    today = now.date()
    raw: dict = {"emitido_dia": today}
    try:
        first = client.get(euskalmet.daily_path(today, today))
    except NotFound:
        # De madrugada, la previsión de hoy aún no se ha emitido: vale la de ayer.
        raw["emitido_dia"] = today - timedelta(days=1)
        first = client.get(euskalmet.daily_path(raw["emitido_dia"], today))
    issued = raw["emitido_dia"]
    raw["diarias"] = [first] + [
        _optional(client, euskalmet.daily_path(issued, today + timedelta(days=ahead)), log)
        for ahead in range(1, FORECAST_TEXT_DAYS)
    ]
    raw["tendencia"] = _optional(client, euskalmet.trends_path(issued, today), log)
    days = [today] + ([today + timedelta(days=1)] if now.hour >= 12 else [])
    raw["horas"] = [(day, _optional(client, euskalmet.hourly_path(issued, day), log)) for day in days]
    raw["estacion"] = _optional(client, euskalmet.station_readings_path(station, today), log) if station else None
    return raw


def _optional(client: Client, path: str, log: Log):
    try:
        return client.get(path)
    except EuskalmetError as exc:
        log.warn(f"Euskalmet: {exc}")
        return None


# --- Normalización ------------------------------------------------------------

# El cielo se traduce por el nombre en castellano que da Euskalmet, no por su número:
# no publica la tabla de símbolos, y el nombre viene en cada respuesta. En orden: lo
# primero que encaja manda («Chubascos de nieve» es nieve; «Lluvia y niebla», lluvia).
SKY_WORDS = (
    ("tormenta", "tormenta"), ("granizo", "granizo"), ("nieve", "nieve"), ("aguanieve", "nieve"),
    ("chubasco", "chubascos"), ("llovizna", "llovizna"), ("lluvia", "lluvia"),
    ("niebla", "niebla"), ("bruma", "niebla"), ("neblina", "niebla"),
    ("cubierto", "cubierto"), ("muy nuboso", "cubierto"), ("poco nuboso", "poco_nuboso"),
    ("nubes altas", "poco_nuboso"), ("intervalos", "nuboso"), ("nuboso", "nuboso"),
    ("despejado", "despejado"),
)
WIND_POINTS = {
    "NORTH": "N", "NORTH_NORTH_EAST": "NNE", "NORTH_EAST": "NE", "EAST_NORTH_EAST": "ENE",
    "EAST": "E", "EAST_SOUTH_EAST": "ESE", "SOUTH_EAST": "SE", "SOUTH_SOUTH_EAST": "SSE",
    "SOUTH": "S", "SOUTH_SOUTH_WEST": "SSW", "SOUTH_WEST": "SW", "WEST_SOUTH_WEST": "WSW",
    "WEST": "W", "WEST_NORTH_WEST": "WNW", "NORTH_WEST": "NW", "NORTH_NORTH_WEST": "NNW",
}
HOUR_RE = re.compile(r"LocalTime:\[(\d{2}):00")


def sky(weather, log: Log) -> str:
    name = ""
    if isinstance(weather, dict):
        name = ((weather.get("nameByLang") or {}).get("SPANISH") or "").strip()
    lowered = name.lower()
    for word, value in SKY_WORDS:
        if word in lowered:
            return value
    ident = weather.get("id") if isinstance(weather, dict) else None
    log.warn(f"cielo desconocido de Euskalmet: «{name}» (símbolo {ident})")
    return "desconocido"


def _number(block, key: str = "value") -> float | None:
    value = block.get(key) if isinstance(block, dict) else None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _madrid(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(MADRID)
    except ValueError:
        return None


def _iso(moment: datetime) -> str:
    return moment.astimezone(MADRID).isoformat(timespec="seconds")


def _round(value: float | None, digits: int = 1):
    return None if value is None else round(value, digits)


def _texts(block) -> dict:
    texts = {}
    for lang, key in (("es", "SPANISH"), ("eu", "BASQUE")):
        value = block.get(key) if isinstance(block, dict) else None
        if isinstance(value, str) and value.strip():
            texts[lang] = " ".join(value.split())
    return texts


def parse_hours(responses, log: Log) -> list[dict]:
    hours = []
    for day, data in responses:
        items = ((data or {}).get("trends") or {}).get("set") if isinstance(data, dict) else None
        for item in items or []:
            match = HOUR_RE.match(str(item.get("range", "")))
            temperature = _number(item.get("temperature"))
            if not match or temperature is None:
                continue
            moment = datetime(day.year, day.month, day.day, int(match.group(1)), tzinfo=MADRID)
            hour = {"hora": _iso(moment), "temperatura": round(temperature, 1),
                    "cielo": sky((item.get("symbolSet") or {}).get("weather"), log),
                    "noche": is_night(moment)}
            rain = _number(item.get("precipitation"))
            if rain is not None:
                hour["lluvia_mm"] = round(rain, 1)
            speed = _number(item.get("windspeed"))
            if speed is not None and (item.get("windspeed") or {}).get("unit") == "METERS_PER_SECOND":
                hour["viento_kmh"] = round(speed * 3.6)
            point = WIND_POINTS.get(str((item.get("winddirection") or {}).get("cardinalpoint", "")))
            if point:
                hour["viento_dir"] = point
            hours.append(hour)
    hours.sort(key=lambda h: h["hora"])
    return hours


def parse_days(trends, dailies, today: date, log: Log) -> list[dict]:
    days: dict[str, dict] = {}
    items = ((trends or {}).get("trendsByDate") or {}).get("set") if isinstance(trends, dict) else None
    for item in items or []:
        moment = _madrid(item.get("date"))
        rng = item.get("temperatureRange")
        low, high = _number(rng, "min"), _number(rng, "max")
        if moment is None or low is None or high is None:
            continue
        days[moment.date().isoformat()] = {
            "fecha": moment.date().isoformat(), "min": round(low, 1), "max": round(high, 1),
            "cielo": sky(item.get("weather"), log),
        }
    for daily in dailies:
        if not isinstance(daily, dict):
            continue
        moment = _madrid(daily.get("for"))
        if moment is None:
            continue
        key = moment.date().isoformat()
        texts = _texts(daily.get("forecastText"))
        rng = daily.get("temperatureRange")
        low, high = _number(rng, "min"), _number(rng, "max")
        if key not in days and low is not None and high is not None:
            days[key] = {"fecha": key, "min": round(low, 1), "max": round(high, 1)}
        if key in days and texts:
            days[key]["texto"] = texts
    return [days[key] for key in sorted(days) if key >= today.isoformat()]


SLOT_RE = re.compile(r"LocalTime:\[(\d{2}):(\d{2})")


def parse_station(data, now: datetime, log: Log) -> dict | None:
    """Última temperatura del aire de la estación; None si no hay una de la última hora y media.

    Cada lectura cubre 10 minutos («LocalTime:[10:00..10:09]»): su hora es la del final del
    tramo (10:10), como en la web de Euskalmet.
    """
    if not isinstance(data, dict):
        return None
    day = _madrid(data.get("date"))
    if day is None:
        return None
    latest: tuple[datetime, float] | None = None
    for item in data.get("items") or []:
        if not isinstance(item, dict) or (item.get("measureType"), item.get("measureId")) != (
                "measuresForAir", "temperature"):
            continue
        for reading in item.get("readings") or []:
            slots, values = reading.get("slots") or [], reading.get("values") or []
            for slot, value in zip(slots, values):
                match = SLOT_RE.match(str((slot or {}).get("range", "")))
                if not match or not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                start = datetime(day.year, day.month, day.day, int(match.group(1)),
                                 int(match.group(2)), tzinfo=MADRID)
                moment = start + timedelta(minutes=10)
                if moment <= now + timedelta(minutes=5) and (latest is None or moment > latest[0]):
                    latest = (moment, float(value))
        break  # solo el primer sensor de temperatura
    if latest is None or now - latest[0] > READING_MAX_AGE:
        log.info("Sin lectura reciente de la estación: «ahora» sale de la previsión")
        return None
    return {"temperatura": round(latest[1], 1), "hora": _iso(latest[0])}


def current(station: dict | None, hours: list[dict], now: datetime) -> dict | None:
    start = now.replace(minute=0, second=0, microsecond=0)
    hour = next((h for h in hours if h["hora"] == _iso(start)), None)
    if station is not None:
        now_data = {"temperatura": station["temperatura"], "origen": "medida",
                    "estacion": STATION_NAME, "hora": station["hora"]}
        if hour:
            now_data.update(cielo=hour["cielo"], noche=hour["noche"])
        return now_data
    if hour is None:
        return None
    now_data = {"temperatura": hour["temperatura"], "cielo": hour["cielo"], "noche": hour["noche"],
                "origen": "prevision", "hora": hour["hora"]}
    for key in ("viento_kmh", "viento_dir"):
        if key in hour:
            now_data[key] = hour[key]
    return now_data


def build(raw: dict, now: datetime, log: Log) -> dict:
    hours = parse_hours(raw.get("horas", []), log)
    days = parse_days(raw.get("tendencia"), raw.get("diarias", []), now.date(), log)
    if not hours and not days:
        raise EuskalmetError("las respuestas no traen ninguna previsión reconocible")
    station = parse_station(raw.get("estacion"), now, log) if raw.get("estacion") else None
    data = {"generado": _iso(now)}
    ahora = current(station, hours, now)
    if ahora:
        data["ahora"] = ahora
    data["horas"] = hours
    data["dias"] = days
    first = next((d for d in raw.get("diarias", []) if isinstance(d, dict)), None)
    issued = _madrid(first.get("at")) if first else None
    if issued:
        data["emitido"] = _iso(issued)
    return data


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
            # El token, siempre con la hora real (--ahora solo cambia qué se pide).
            fetch = euskalmet.http_fetcher(token_from_env(env, datetime.now(MADRID)))
        client = Client(fetch, save_to=args.guardar_respuestas)
        raw = download(client, now, log)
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
