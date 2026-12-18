"""Emparejamiento de eventos: feed ES ↔ feed EU (SPECS §3.2) y XML municipal ↔ KulturKlik (§4).

Los dos feeds traen los mismos eventos en el mismo orden, pero con ids
distintos. Se empareja por posición validando cada pareja y, si eso falla,
se busca la mejor candidata entre las EU libres.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from difflib import SequenceMatcher

from normalize import category_slug, clean_text, fold, parse_date


def _compatible(es: dict, eu: dict) -> bool:
    """Una pareja es válida si coinciden la categoría, la hora y las fechas legibles."""
    if category_slug(es["tipo"]) != category_slug(eu["tipo"]):
        return False
    if (clean_text(es["hora"]) or "") != (clean_text(eu["hora"]) or ""):
        return False
    for field in ("fechaDesde", "fechaHasta"):
        eu_date = parse_date(eu[field])
        # Las fechas EU a veces vienen corruptas: solo se comparan si se pueden leer
        if eu_date is not None and eu_date != parse_date(es[field]):
            return False
    return True


def _similarity(es: dict, eu: dict) -> float:
    return SequenceMatcher(None, fold(es["titulo"]), fold(eu["titulo"])).ratio()


def match_events(es_events: list[dict], eu_events: list[dict]) -> list[dict | None]:
    """Devuelve, para cada evento ES, su pareja EU o None."""
    result: list[dict | None] = [None] * len(es_events)
    used: set[int] = set()

    if len(es_events) == len(eu_events):
        for i, (es, eu) in enumerate(zip(es_events, eu_events)):
            if _compatible(es, eu):
                result[i] = eu
                used.add(i)

    for i, es in enumerate(es_events):
        if result[i] is not None:
            continue
        candidates = [
            (j, eu) for j, eu in enumerate(eu_events) if j not in used and _compatible(es, eu)
        ]
        if not candidates:
            continue
        j, best = max(candidates, key=lambda c: _similarity(es, c[1]))
        # Con varias candidatas compatibles, se exige un parecido mínimo en el título
        if len(candidates) > 1 and _similarity(es, best) < 0.5:
            continue
        result[i] = best
        used.add(j)
    return result


# --- XML municipal ↔ KulturKlik (SPECS §4) ------------------------------------
#
# Los títulos no siempre coinciden («Bajo nieve» / «Rojo Nieve», «Etzakit» /
# «Etzatik») y el XML a veces no trae lugar, así que se puntúa el parecido del
# título por palabras y se exige más o menos según lo que confirmen el lugar y
# la hora. Un evento agrupado del XML («… / … / …») puede emparejar con varios
# de KulturKlik.

DATE_TOLERANCE_DAYS = 1
TITLE_ONLY_THRESHOLD = 0.85   # sin lugar que lo confirme
WITH_PLACE_THRESHOLD = 0.6    # mismo lugar
TOKEN_RATIO = 0.8             # dos palabras «son la misma» (erratas: «dak» / «dark»)

# Palabras que no distinguen un evento de otro
_STOPWORDS = {
    "bilbao", "bilbon", "bilboko", "entradas", "sarrerak", "concierto", "conciertos", "kontzertua",
    "kontzertuak", "coral", "corales", "korala", "abesbatza", "teatro", "antzerkia", "ciclo", "zikloa",
    "programa", "exposicion", "erakusketa", "visitas", "visita", "guiadas", "guiada", "bisita", "gidatuak",
    "taller", "talleres", "tailerra", "tailerrak", "presentacion", "aurkezpena", "libro", "liburua",
    "liburuaren", "conferencia", "hitzaldia", "jornada", "jornadas", "navidad", "gabonetako", "gabonak",
    "con", "para", "the", "and", "les", "los", "las", "del", "eta", "por",
}
_QUOTED_RE = re.compile(r"[\"“”«]([^\"“”«»]{2,})[\"“”»]")
_TIME_TOKEN_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)")


def _tokens(text: str | None, min_len: int = 4) -> list[str]:
    words = re.findall(r"[a-z0-9ñ]+", fold(text or ""))
    return [w for w in words if len(w) >= min_len and w not in _STOPWORDS and not w.isdigit()]


def _title_parts(title: str) -> list[str]:
    """Partes de un título de KulturKlik que pueden aparecer solas en el XML:
    lo entrecomillado, lo que va antes de «:» y el título entero."""
    parts = [m.group(1) for m in _QUOTED_RE.finditer(title)]
    if ":" in title:
        parts.append(title.split(":", 1)[0])
    parts.append(title)
    return parts


def _token_score(token: str, haystack: list[str]) -> float:
    best = 0.0
    for other in haystack:
        if token == other or (len(token) >= 5 and token in other):  # «christmas» en «christmastribute»
            return 1.0
        best = max(best, SequenceMatcher(None, token, other).ratio())
    return best if best >= TOKEN_RATIO else best / 2


def title_score(kk_title: str | None, municipal_title: str | None) -> tuple[float, int]:
    """(0–1, nº de palabras): cuánto de la mejor parte del título de KulturKlik aparece en el del XML."""
    haystack = _tokens(municipal_title, min_len=3)
    if not kk_title or not haystack:
        return 0.0, 0
    best = (0.0, 0)
    for part in _title_parts(kk_title):
        tokens = _tokens(part)
        if tokens:
            best = max(best, (sum(_token_score(t, haystack) for t in tokens) / len(tokens), len(tokens)))
    return best


def same_place(a: str | None, b: str | None) -> bool | None:
    """True / False, o None si a alguno le falta el lugar."""
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return None
    small, large = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return all(_token_score(t, list(large)) >= TOKEN_RATIO for t in small)


def _times(text: str | None) -> set[str]:
    return {f"{int(h):02d}:{m}" for h, m in _TIME_TOKEN_RE.findall(text or "")}


def _times_on(event: dict, day: str | None) -> set[str]:
    """Horas del evento el día dado: las de horas_dia de ese día; si no las trae, hora_texto."""
    hours = (event.get("horas_dia") or {}).get(day) if day else None
    return _times(" ".join(hours)) if hours else _times(event.get("hora_texto"))


def hours_match(municipal: dict, kk: dict) -> bool:
    """Alguna hora en común el mismo día, para algún día del evento de KulturKlik (de inicio a fin).

    Solo los días que trae horas_dia (de uno u otro) se comparan aparte; los demás usan
    hora_texto, que es lo mismo para todos ellos.
    """
    start, end = kk["inicio"], kk["fin"]
    days = {d for e in (municipal, kk) for d in (e.get("horas_dia") or {}) if start <= d <= end}
    span = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if len(days) < span and _times_on(municipal, None) & _times_on(kk, None):
        return True
    return any(_times_on(municipal, d) & _times_on(kk, d) for d in days)


def _within(kk: dict, municipal: dict) -> bool:
    """El evento de KulturKlik empieza dentro de las fechas del XML (con un día de margen
    antes del inicio) y no termina más de un día después."""
    tolerance = timedelta(days=DATE_TOLERANCE_DAYS)
    m_start, m_end = date.fromisoformat(municipal["inicio"]), date.fromisoformat(municipal["fin"])
    k_start, k_end = date.fromisoformat(kk["inicio"]), date.fromisoformat(kk["fin"])
    return m_start - tolerance <= k_start <= m_end and k_end <= m_end + tolerance


def _es(event: dict, name: str) -> str | None:
    return (event.get(name) or {}).get("es")


def match_score(municipal: dict, kk: dict, municipal_place: str | None = None) -> tuple[float, str] | None:
    """(puntuación, motivo) de la pareja, o None si no son el mismo evento.

    Motivos: «título», «título y lugar», «lugar, día y hora» (este último, a revisar).
    """
    if not _within(kk, municipal):
        return None
    place = same_place(municipal_place or _es(municipal, "lugar"), _es(kk, "lugar"))
    if place is False:
        return None
    score, n_tokens = title_score(_es(kk, "titulo"), _es(municipal, "titulo"))
    same_hour = hours_match(municipal, kk)
    bonus = (0.2 if place else 0) + (0.1 if same_hour else 0)
    if place and score >= WITH_PLACE_THRESHOLD:
        return score + bonus, "título y lugar"
    if not place and score >= TITLE_ONLY_THRESHOLD and (n_tokens >= 2 or same_hour):
        return score + bonus, "título"
    if place and same_hour and kk["inicio"] == kk["fin"]:
        return score + bonus, "lugar, día y hora"
    return None


def match_sources(municipal_events: list[dict], kk_events: list[dict]) -> dict[str, list[tuple[str, str]]]:
    """Para cada evento del XML, [(id KulturKlik, motivo)] de los que son el mismo evento.

    Cada evento de KulturKlik se asigna como mucho a un evento del XML: al que
    más se parece. Si un evento del XML no trae lugar, en una segunda pasada se
    usa el de sus parejas ya confirmadas (todas en el mismo sitio).
    """
    inferred: dict[str, str] = {}
    while True:
        best: dict[str, tuple[float, str, str]] = {}  # id KulturKlik → (puntuación, id XML, motivo)
        for municipal in municipal_events:
            place = inferred.get(municipal["id"])
            for kk in kk_events:
                found = match_score(municipal, kk, place)
                if found and found[0] > best.get(kk["id"], (0.0, "", ""))[0]:
                    best[kk["id"]] = (found[0], municipal["id"], found[1])
        result: dict[str, list[tuple[str, str]]] = {}
        for kk in kk_events:  # en el orden de KulturKlik, para que la salida sea estable
            if kk["id"] in best:
                _, municipal_id, reason = best[kk["id"]]
                result.setdefault(municipal_id, []).append((kk["id"], reason))

        kk_by_id = {kk["id"]: kk for kk in kk_events}
        new_inferred = dict(inferred)
        for municipal in municipal_events:
            if _es(municipal, "lugar") or municipal["id"] in inferred:
                continue
            places = {_es(kk_by_id[i], "lugar") for i, _ in result.get(municipal["id"], [])}
            if len(places) == 1 and None not in places:
                new_inferred[municipal["id"]] = places.pop()
        if new_inferred == inferred:
            return result
        inferred = new_inferred
