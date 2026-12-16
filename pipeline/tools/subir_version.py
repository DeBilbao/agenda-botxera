"""Sube VERSION en site/sw.js y todos los ?v= de site/ de una vez.

Uso:
    python3 pipeline/tools/subir_version.py --nota "texto corto del cambio"   # v36 → v37
    python3 pipeline/tools/subir_version.py --a 40 --nota "…"                  # v36 → v40
    python3 pipeline/tools/subir_version.py --simular --nota "…"               # no escribe
    python3 pipeline/tools/subir_version.py --comprobar                        # solo revisa

Solo mira los *.html y *.js de site/ salvo data/, vendor/ y planes/. No escribe nada si
encuentra un ?v= que no coincida con VERSION. Solo librería estándar.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEFAULT_SITE = Path(__file__).resolve().parents[2] / "site"
EXCLUDED_DIRS = {"data", "vendor", "planes"}
VERSION_RE = re.compile(r"const VERSION = 'v(\d+)';")
URL_VERSION_RE = re.compile(r"\?v=(\d+)(?!\d)")


def site_files(site: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(site.rglob("*")):
        if not path.is_file() or path.suffix not in {".html", ".js"}:
            continue
        parts = path.relative_to(site).parts
        if parts and parts[0] in EXCLUDED_DIRS:
            continue
        files.append(path)
    return files


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def current_version(sw_text: str) -> int | None:
    match = VERSION_RE.search(sw_text)
    return int(match.group(1)) if match else None


def line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def check_site(site: Path, files: list[Path], expected: int) -> tuple[int, int, list[tuple[Path, int, int]]]:
    """Devuelve (URL versionadas, ficheros con URL versionadas, desajustes)."""
    urls = 0
    files_with_urls = 0
    mismatches: list[tuple[Path, int, int]] = []
    for path in files:
        text = read_text(path)
        matches = list(URL_VERSION_RE.finditer(text))
        if matches:
            files_with_urls += 1
        urls += len(matches)
        for match in matches:
            found = int(match.group(1))
            if found != expected:
                mismatches.append((path.relative_to(site), line_number(text, match.start()), found))
    return urls, files_with_urls, mismatches


def report_mismatches(site: Path, expected: int, mismatches: list[tuple[Path, int, int]]) -> None:
    del site  # las rutas ya son relativas
    print(f"Hay ?v= que no coinciden con VERSION v{expected}:", file=sys.stderr)
    for rel, line, found in mismatches:
        print(f"  {rel}:{line}: ?v={found}", file=sys.stderr)


def update_sw(text: str, old: int, new: int, note: str | None) -> str:
    line_match = re.search(rf"(const VERSION = 'v{old}';)([^\n]*)", text)
    if not line_match:
        return text
    head, tail = line_match.group(1), line_match.group(2)
    old_line = head + tail
    new_head = f"const VERSION = 'v{new}';"
    new_tail = tail
    if note is not None and "// " in tail:
        before, comment = tail.split("// ", 1)
        entries = [part.strip() for part in re.split(r"(?= v\d+: )", comment) if part.strip()]
        kept = entries[:2]
        new_comment = f"v{new}: {note}."
        if kept:
            new_comment = f"{new_comment} {' '.join(kept)}".rstrip(".")
        new_tail = f"{before}// {new_comment}"
    return text.replace(old_line, new_head + new_tail, 1)


def replace_urls(text: str, old: int, new: int) -> tuple[str, int]:
    return re.subn(rf"\?v={old}(?!\d)", f"?v={new}", text)


def summary(old: int, new: int, urls: int, files: int) -> str:
    return f"VERSION v{old} → v{new}: {urls} URL en {files} ficheros."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nota", help="texto corto para el comentario de VERSION")
    parser.add_argument("--a", type=int, dest="target", help="versión nueva concreta (mayor que la actual)")
    parser.add_argument("--simular", action="store_true", help="enseña qué cambiaría sin escribir")
    parser.add_argument("--comprobar", action="store_true", help="solo comprueba que todo está en la misma versión")
    parser.add_argument("--site", type=Path, default=DEFAULT_SITE, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.comprobar and (args.target is not None or args.nota is not None or args.simular):
        print("--comprobar no se puede combinar con --a, --nota ni --simular.", file=sys.stderr)
        return 1

    site: Path = args.site
    files = site_files(site)
    sw_path = site / "sw.js"
    if not sw_path.is_file():
        print(f"No se encuentra {sw_path}.", file=sys.stderr)
        return 1
    old = current_version(read_text(sw_path))
    if old is None:
        print("No se encuentra VERSION en sw.js.", file=sys.stderr)
        return 1

    urls, url_files, mismatches = check_site(site, files, old)
    if mismatches:
        report_mismatches(site, old, mismatches)
        return 1

    if args.comprobar:
        print(f"Todo en v{old} ({urls} URL en {url_files} ficheros).")
        return 0

    new = old + 1 if args.target is None else args.target
    if new <= old:
        print(f"La versión nueva (v{new}) no es mayor que la actual (v{old}).", file=sys.stderr)
        return 1
    if args.nota is None:
        print("sin nota: el comentario de VERSION no cambia")

    changes: list[tuple[Path, int, str]] = []
    for path in files:
        text = read_text(path)
        updated = text
        if path == sw_path:
            updated = update_sw(updated, old, new, args.nota)
        updated, count = replace_urls(updated, old, new)
        if updated != text:
            changes.append((path, count, updated))

    updated_texts = {path: updated for path, _, updated in changes}
    new_mismatches: list[tuple[Path, int, int]] = []
    for path in files:
        text = updated_texts.get(path)
        if text is None:
            text = read_text(path)
        for match in URL_VERSION_RE.finditer(text):
            found = int(match.group(1))
            if found != new:
                new_mismatches.append((path.relative_to(site), line_number(text, match.start()), found))
    if new_mismatches:
        report_mismatches(site, new, new_mismatches)
        return 1

    if not args.simular:
        for path, _, updated in changes:
            write_text(path, updated)

    print(summary(old, new, urls, len(changes)))
    for path, count, _ in changes:
        print(f"  {path.relative_to(site)}: {count} URL")
    if args.simular:
        print("(simulación: no se ha escrito nada)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
