#!/usr/bin/env python3
"""Clasifica los registros de la capa Eventos de GeoBilbao (SPECS §2.4).

Herramienta de exploración: **el pipeline no la usa todavía**. Es la base de la futura
capa «En la calle» (SPECS §8), que publicaría los actos abiertos al público que solo
están en GeoBilbao.

Dos clasificaciones, por título (`Nombre`):

- `REFERENCIA`: la clasificación a mano de la exploración del 13-12-2026 (fixture
  `pipeline/tests/fixtures/geobilbao/Eventos.json`), comparada con KulturKlik y con el
  XML municipal de ese día. Clases: `kulturklik`, `xml`, `nuevo`, `dudoso` y `no_evento`.
- `clasificar()`: una regla general por palabras clave, sin depender de las otras fuentes:
  `no_evento`, `dudoso` o `evento`. En la fixture coincide con la referencia (lo comprueba
  `pipeline/tests/test_geobilbao.py`) salvo en dos permisos de «ampliación» de exposiciones
  que ya publican KulturKlik y el XML (Raíces del océano y la Gabarra del Athletic): la regla
  los descarta, y para «En la calle», que solo publicaría lo nuevo, da igual.

Uso:
  python3 pipeline/tools/clasificar_geobilbao.py [capa.json]   # por defecto, la fixture
"""

from __future__ import annotations

import collections
import json
import re
import sys
import unicodedata
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "geobilbao" / "Eventos.json"


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).casefold().split())


# --- Regla general ------------------------------------------------------------------

# Permisos que no son actos: instalaciones, rodajes, obras, usos escolares, puestos informativos
NO_EVENTO = [
    r"\brodaje", r"\brodar\b", r"\biluminacion", r"\balumbrado", r"\bluces\b", r"\binstalacion\b",
    r"\bcolocacion\b", r"\bdecoracion\b", r"\bvallado\b", r"\bremolque\b", r"\bcontenedor", r"\bpantallas?\b",
    r"\bampliacion\b", r"\bentrenamientos\b",
    r"\bkantxa\b", r"\bmesa informativa\b", r"\bcampana\b", r"\bcarpa preventiva\b", r"\breparto\b",
    r"\bwc\b", r"\bcomercios virtuales\b", r"\barboles navidenos\b", r"\bfiguras 3d\b", r"\bsocios\b",
    r"\begutegiak\b", r"\bde febrero a diciembre 2025\b",
]
# Permisos de uso, que nunca son un acto: se miran antes que la duda («Deustuko ikastola … baimena»)
PERMISOS = [r"\bpermiso\b", r"\bbaimen", r"\buso de la plaza\b", r"\berabil"]
# Actos que pueden no ser abiertos al público (colegios) o no son un acto en sí
DUDOSO = [
    r"\bceip\b", r"\beskola\b", r"\bikastola\b", r"\baniversario del ensanche\b", r"\bespana en libertad\b",
    r"\bkapsula kuantikoa\b", r"\binaguracion\b", r"\bformula student\b", r"\bdinamizacion\b",
]
_NO_EVENTO = [re.compile(p) for p in NO_EVENTO]
_PERMISOS = [re.compile(p) for p in PERMISOS]
_DUDOSO = [re.compile(p) for p in DUDOSO]


def clasificar(nombre: str) -> str:
    """`no_evento`, `dudoso` o `evento`. Primero los permisos de uso; luego la duda, antes que el
    resto de exclusiones: «Instalación de la iluminación e inauguración» es dudoso."""
    text = _fold(nombre)
    if any(p.search(text) for p in _PERMISOS):
        return "no_evento"
    if any(p.search(text) for p in _DUDOSO):
        return "dudoso"
    if any(p.search(text) for p in _NO_EVENTO):
        return "no_evento"
    return "evento"


# --- Referencia: la clasificación a mano del 13-12-2026 -----------------------------

REFERENCIA = {
    "kulturklik": ["RAÍCES DEL OCÉANO", "DANTZA PLAZETAN", "FESTIVAL ITURFES", "MUSIKA BERRIAREN", "PANPIN DANTZA",
                   "SANTO TOMAS 2026: CASETAS", "NEGUKO AZOKA SANTO TOMAS", "GABONAK PISTA DE HIELO"],
    "xml": ["GABARRA DEL ATHLETIC"],
    "nuevo": ["500 ANIVERSARIO", "ALARDE DE EUSKAL", "BILBAO ALTXATUZ", "AIZKORA", "COMIDA POPULAR",
              "VIRGINA Y LOS MACHINES", "BANDAS DE LA ESCUELA", "CUENTA CUENTOS", "EITB MARATOIA", "ERROMERIAK",
              "OBRAS FOTOGRÁFICAS", "GURE LURREKO MERKATUA. SE", "MERCADILLO SOLIDARIO", "MERCADO NAVIDEÑO 2026",
              "MERCADO PERIÓDICO", "PIN 2026 REKALDE", "OLENTZERO ZUNBARANBARRI", "12º PIN", "ÁRBOL DE LOS DESEOS",
              "BASURTO-KALEJIRA", "CABALGATA OLENTZERO", "FLASH MOB", "CONCENTRACIÓN 60", "CONCIERTOS DE BOLSILLO",
              "CÁNTICOS DE VILLANCICOS", "GABONAK SAN FRANCISCO", "GABONETAKO JAIA", "MERCADO NAVIDEÑO DE DEUSTO",
              "ONGI ETORRIA SOLOKOETXE", "OLENTZERO IRALA", "OLENTZERO SANTUTXU", "OLENTZERO Y MARI DOMINGI OTXARKOAGA",
              "OLENTZERO ZABALA", "PIN SANTUTXU", "OLENTZERO LA PEÑA", "ROSCÓN SOLIDARIO", "SAN INAZIO AUZOAN",
              "TREN TXU TXU", "URIBARRIKO OLENTZERO", "NEW YORK CHRISTMAS", "PASEO SALUDABLE", "QUEDADA CLUB RUNNING",
              "RASTRO SEGUNDA MANO", "ROMERIA POPULAR", "SOLOKO AZOKA", "TALLER RCP", "TRANSKABLE", "GABONART",
              "KULTUR PROPOSAMENAK"],
    "dudoso": ["150 ANIVERSARIO", "ESPAÑA EN LIBERTAD", "KAPSULA KUANTIKOA", "DINAMIZACION NAVIDEÑA SAN IGNACIO",
               "CEIP SAN IGNACIO", "URIBARRI ESKOLA", "KIRIKIÑO IKASTOLA", "OLENTZERO MUJIKA ESKOLA", "CEIP ARANGOITI",
               "E INAGURACIÓN SANTUTXU", "FÓRMULA STUDENT"],
}


def referencia(nombre: str) -> str:
    """Clase a mano del 13-12-2026; `no_evento` si el título no está en ninguna lista."""
    for clase, partes in REFERENCIA.items():
        if any(parte in nombre for parte in partes):
            return clase
    return "no_evento"


def titulos(path: Path) -> dict[str, int]:
    """Título → número de registros. Solo se lee `Nombre`."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return collections.Counter(f["properties"]["Nombre"].strip() for f in data["features"])


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else FIXTURE
    names = titulos(path)
    for label, fn in (("Referencia (13-12-2026)", referencia), ("Regla general", clasificar)):
        by_class: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
        for name, count in names.items():
            by_class[fn(name)][0] += 1
            by_class[fn(name)][1] += count
        print(f"{label}: " + " · ".join(f"{c} {t} títulos ({r} registros)" for c, (t, r) in sorted(by_class.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
