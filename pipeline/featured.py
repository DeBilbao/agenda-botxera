"""«Destacado hoy»: las grandes citas del año, el mismo día en que se celebran (SPECS §3.8).

`data/destacados.json` dice qué citas hay, cuándo (ventanas MM-DD sin año) y qué textos busca
cada una en el título. Aquí solo se **marca** un evento que ya viene en las fuentes: nunca se
crea uno. Mejor no destacar que destacar mal.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from normalize import fold

PROGRAM_WORDS = ("programa", "egitaraua")
# Un evento aplazado o cancelado no se destaca: sigue en la lista, con su etiqueta.
SKIP_STATES = ("aplazado", "cancelado")


@dataclass(frozen=True)
class Window:
    desde: tuple[int, int]  # (mes, día)
    hasta: tuple[int, int]

    def contains(self, day: date) -> bool:
        md = (day.month, day.day)
        if self.desde <= self.hasta:
            return self.desde <= md <= self.hasta
        return md >= self.desde or md <= self.hasta  # cruza el cambio de año (12-21 → 01-05)


@dataclass(frozen=True)
class Cita:
    id: str
    nombre: dict[str, str]
    cuando: tuple[Window, ...]
    titulos: tuple[str, ...]   # ya normalizados (words())
    excluir: tuple[str, ...] = ()

    def in_window(self, day: date) -> bool:
        return any(w.contains(day) for w in self.cuando)


def words(text: str | None) -> str:
    """Texto comparable por palabras completas: sin acentos ni mayúsculas, y todo lo que no
    sea letra o cifra convertido en un espacio («Musika-Música» → «musika musica»)."""
    return " ".join(re.sub(r"[\W_]+", " ", fold(text or "")).split())


def contains_words(haystack: str, needle: str) -> bool:
    """`needle` (ya con words()) aparece en `haystack` (ya con words()) como palabras completas."""
    return bool(needle) and f" {needle} " in f" {haystack} "


def _parse_md(value, where: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{2})-(\d{2})", value) if isinstance(value, str) else None
    if not match:
        raise ValueError(f"destacados.json: {where}: fecha «{value}» no es MM-DD")
    month, day = int(match[1]), int(match[2])
    try:
        date(2000, month, day)  # año bisiesto: admite 02-29
    except ValueError as exc:
        raise ValueError(f"destacados.json: {where}: fecha «{value}» no existe") from exc
    return month, day


def _texts(item: dict, key: str, cid: str, required: bool) -> tuple[str, ...]:
    values = item.get(key, [] if not required else None)
    if not isinstance(values, list) or not all(isinstance(x, str) and words(x) for x in values) \
            or (required and not values):
        raise ValueError(f"destacados.json: «{cid}»: «{key}» debe ser una lista de textos"
                         + (" (al menos uno)" if required else ""))
    return tuple(dict.fromkeys(words(x) for x in values))


def parse_citas(raw: str) -> tuple[Cita, ...]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"destacados.json no es JSON válido: {exc}") from exc
    items = data.get("citas") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("destacados.json: «citas» debe ser una lista")
    out: list[Cita] = []
    seen: set[str] = set()
    for item in items:
        cid = item.get("id") if isinstance(item, dict) else None
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", cid):
            raise ValueError(f"destacados.json: cita sin «id» válido (slug): {item!r}")
        if cid in seen:
            raise ValueError(f"destacados.json: cita repetida: «{cid}»")
        seen.add(cid)
        name = item.get("nombre")
        # es y eu son obligatorios; en y fr solo los usa Planes (la agenda es bilingüe, §4.4).
        if not (isinstance(name, dict) and {"es", "eu"} <= set(name) <= {"es", "eu", "en", "fr"}
                and all(isinstance(v, str) and v.strip() for v in name.values())):
            raise ValueError(f"destacados.json: «{cid}»: «nombre» debe ser {{es, eu}} (y, si acaso, en y fr) con texto")
        windows = item.get("cuando")
        if not isinstance(windows, list) or not windows:
            raise ValueError(f"destacados.json: «{cid}»: «cuando» debe ser una lista de ventanas")
        parsed = []
        for window in windows:
            if not isinstance(window, dict) or "desde" not in window or "hasta" not in window:
                raise ValueError(f"destacados.json: «{cid}»: cada ventana lleva «desde» y «hasta»")
            parsed.append(Window(_parse_md(window["desde"], cid), _parse_md(window["hasta"], cid)))
        out.append(Cita(cid, {k: name[k].strip() for k in ("es", "eu")}, tuple(parsed),
                        _texts(item, "titulos", cid, True), _texts(item, "excluir", cid, False)))
    return tuple(out)


def load_citas(path: Path) -> tuple[Cita, ...]:
    return parse_citas(path.read_text(encoding="utf-8"))


def _titles(event: dict) -> list[str]:
    return [words(t) for t in (event.get("titulo") or {}).values() if t]


def is_candidate_title(cita: Cita, titles: list[str]) -> bool:
    if not any(contains_words(t, x) for t in titles for x in cita.titulos):
        return False
    return not any(contains_words(t, x) for t in titles for x in cita.excluir)


def active_days(event: dict, cita: Cita, today: date) -> list[date]:
    """Días de la ventana en que el evento está activo, desde hoy. El año es el de cada día."""
    try:
        start, end = date.fromisoformat(event["inicio"]), date.fromisoformat(event["fin"])
    except (KeyError, TypeError, ValueError):
        return []
    day, out = max(start, today), []
    while day <= end:
        if cita.in_window(day):
            out.append(day)
        day += timedelta(days=1)
    return out


def _preference(event: dict) -> tuple:
    """Orden de preferencia entre candidatos del mismo día: «programa»/«egitaraua» en el
    título, más días, título más corto, id menor."""
    titles = _titles(event)
    program = any(contains_words(t, w) for t in titles for w in PROGRAM_WORDS)
    days = (date.fromisoformat(event["fin"]) - date.fromisoformat(event["inicio"])).days
    title = (event.get("titulo") or {}).get("es") or (event.get("titulo") or {}).get("eu") or ""
    return (not program, -days, len(title), event["id"])


def mark_featured(events: list[dict], citas: tuple[Cita, ...], today: date,
                  vetoed: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    """Añade `destacado` (e `imagen`) al evento elegido de cada cita y día. Devuelve
    [(cita, id)] en el orden de las citas. Quita antes cualquier marca anterior (eventos
    reutilizados de otra publicación). `vetoed`: ids con corrección `destacado: false`."""
    for event in events:
        event.pop("destacado", None)
        event.pop("imagen", None)
    chosen: list[tuple[str, str]] = []
    marked: set[str] = set()  # un evento, una sola cita (la primera del fichero)
    for cita in citas:
        per_day: dict[date, list[dict]] = {}
        for event in events:
            # Los permanentes no salen en «Hoy», «Mañana» ni «Fin de semana» (SPECS §5.2).
            if event["id"] in vetoed or event["id"] in marked or event.get("permanente") or event.get("estado") in SKIP_STATES:
                continue
            if not is_candidate_title(cita, _titles(event)):
                continue
            for day in active_days(event, cita, today):
                per_day.setdefault(day, []).append(event)
        days_by_event: dict[str, list[str]] = {}
        winners: dict[str, dict] = {}
        for day in sorted(per_day):
            best = min(per_day[day], key=_preference)
            winners[best["id"]] = best
            days_by_event.setdefault(best["id"], []).append(day.isoformat())
        for eid, event in winners.items():
            event["destacado"] = {"cita": cita.id, "nombre": dict(cita.nombre), "dias": days_by_event[eid]}
            images = event.get("imagenes") or []
            event["imagen"] = images[0] if images else None
            marked.add(eid)
            chosen.append((cita.id, eid))
    return chosen
