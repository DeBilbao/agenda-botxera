#!/usr/bin/env python3
"""Descarga la agenda municipal en bruto a data/ayuntamiento/ (SPECS §4.6).

Lo lanza el Mac (scripts/actualizar.sh): www.bilbao.eus devuelve 403 a GitHub Actions,
así que el Mac solo descarga los cuatro ficheros y los sube tal cual. La agenda la
genera «Publicar» en Actions (build_data.py --ayuntamiento data/ayuntamiento).

Uso:
    python3 pipeline/tools/descargar_ayuntamiento.py [--dir data/ayuntamiento]

Una petición por fichero (con los reintentos de read_source). Salvaguardas:
- Si el XML ES no se descarga, no se interpreta o no trae eventos, no se toca nada y se
  sale con código 1: los ficheros anteriores siguen valiendo hasta 7 días.
- Si falla uno de los otros tres, se borra el que hubiera, para no emparejar el XML ES de
  hoy con un XML EU o un JSON de otro día; build_data.py sigue sin él.
- Los ficheros se guardan byte a byte (.gitattributes) y descarga.json lleva la fecha y la
  hora de la descarga en Europe/Madrid.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sources import (  # noqa: E402
    DOWNLOAD_INFO,
    MUNICIPAL_FILES,
    MUNICIPAL_SOURCES,
    SourceError,
    parse_json_extras,
    parse_xml_events,
    read_source,
)

MADRID = ZoneInfo("Europe/Madrid")
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "ayuntamiento"
PARSERS = {"es": parse_xml_events, "eu": parse_xml_events, "json": parse_json_extras, "json_eu": parse_json_extras}


def _write_atomic(path: Path, raw: bytes) -> None:
    if path.exists() and path.read_bytes() == raw:
        return
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)


def download(folder: Path, sources: dict[str, str], now: datetime, reader=read_source) -> list[str]:
    """Descarga y valida; escribe en `folder`. Devuelve los avisos. SourceError si falla el XML ES."""
    raw_es = reader(sources["es"])
    events = parse_xml_events(raw_es)
    if not events:
        raise SourceError("el XML ES no trae eventos")
    files = {"es": raw_es}
    warnings: list[str] = []
    for key in ("eu", "json", "json_eu"):
        try:
            raw = reader(sources[key])
            if not PARSERS[key](raw):  # una página de error puede ser XML o JSON válido, pero vacío
                raise SourceError("no trae eventos")
        except SourceError as exc:
            warnings.append(f"{MUNICIPAL_FILES[key]}: {exc}. Se publica sin él.")
            continue
        files[key] = raw

    folder.mkdir(parents=True, exist_ok=True)
    for key, name in MUNICIPAL_FILES.items():
        path = folder / name
        if key in files:
            _write_atomic(path, files[key])
        elif path.exists():
            path.unlink()
    info = {"descargado": now.astimezone(MADRID).isoformat(timespec="seconds"), "eventos_es": len(events)}
    _write_atomic(folder / DOWNLOAD_INFO, (json.dumps(info, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return warnings


def main(argv: list[str] | None = None, *, now: datetime | None = None, reader=read_source) -> int:
    parser = argparse.ArgumentParser(description="Descarga la agenda municipal en bruto a data/ayuntamiento/.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="carpeta de destino")
    for key in MUNICIPAL_FILES:
        parser.add_argument(f"--{key.replace('_', '-')}", dest=key, default=MUNICIPAL_SOURCES[key],
                            help=f"{MUNICIPAL_FILES[key]}: URL o fichero")
    args = parser.parse_args(argv)
    sources = {key: getattr(args, key) for key in MUNICIPAL_FILES}
    try:
        warnings = download(args.dir, sources, now or datetime.now(MADRID), reader)
    except SourceError as exc:
        print(f"✖ Agenda municipal: {exc}. No se toca {args.dir}.", file=sys.stderr)
        return 1
    for warning in warnings:
        print(f"  ⚠️ {warning}")
    info = json.loads((args.dir / DOWNLOAD_INFO).read_text(encoding="utf-8"))
    print(f"Agenda municipal descargada: {info['eventos_es']} eventos en el XML ES ({info['descargado']}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
