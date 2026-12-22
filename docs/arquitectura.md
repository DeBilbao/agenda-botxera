# Arquitectura de Agenda Botxera

Estado del 22-12-2026 (fase 12: la descarga municipal pasa a una Raspberry Pi; la cola de lugares sigue en el Mac). GitHub dibuja el bloque Mermaid solo, dentro de
un `.md`. El detalle está en [`SPECS.md`](../SPECS.md) §2 (fuentes) y §4 (arquitectura), y las
reglas en [`AGENTS.md`](../AGENTS.md).

**Al cambiar una fuente, un horario, un workflow o un tercero de la CSP, actualiza este diagrama
en el mismo PR.**

```mermaid
flowchart LR
  subgraph F["Fuentes de datos (de fuera)"]
    KK["KulturKlik · API Open Data Euskadi<br/>de hoy a 30 días · CC BY 4.0"]
    XML["Agenda municipal ES/EU<br/>XML + JSON · bilbao.eus<br/>(403 desde la nube)"]
    GEO["GeoBilbao · capa Eventos (WFS)<br/>solo para ubicar"]
    NOM["Nominatim / OpenStreetMap<br/>≤ 30 por pasada · 1/s"]
    WM["Wikidata · Wikipedia · Commons"]
    MAPS["Enlaces de Google o Apple Maps<br/>solo la cabecera Location"]
    PLAN["Anillo Verde (GPX) · RDF de lugares turísticos<br/>bilbao.eus"]
    MOV(["DeBilbao desde el móvil<br/>formulario «Nuevo lugar»"])
    EUSK["Euskalmet (API) · CC BY 4.0<br/>previsión de hoy y 7 días"]
  end

  subgraph PI["Raspberry Pi de casa (systemd de usuario)"]
    LA["agenda-botxera.timer<br/>7:30 · 10:30 · 13:30 forzada<br/>Europe/Madrid · Persistent=true"]
    ACT["scripts/actualizar.sh --sin-cola<br/>al día con main → tests → descargar_ayuntamiento.py<br/>(4 ficheros en bruto, validados)<br/>→ commit + push (deploy key)<br/>rechazado: pull --rebase y un reintento"]
    AV["Orden de aviso opcional<br/>si la pasada falla · journald"]
  end

  subgraph MAC["Mac de casa (launchd)"]
    LC["LaunchAgent cola (--solo-cola)<br/>cada hora, 8:00–23:00"]
    COLA["cola_lugares.py (--solo-cola)<br/>enlace → OSM → Wikimedia<br/>fotos sin metadatos → «Closes #N»"]
    MANO["A mano, rara vez (rama → PR)<br/>importar_anillo_verde · importar_imprescindibles<br/>editar_imprescindibles · importar_destacados<br/>(--wikimedia: fotos con QID confirmado)"]
  end

  subgraph GH["GitHub · DeBilbao/agenda-botxera"]
    subgraph MAIN["rama main"]
      SITE["site/ · la web (sin build)"]
      RAW["data/ayuntamiento/ · en bruto<br/>agenda_es/eu.xml · eventos_es/eu.json<br/>descarga.json"]
      CUR["data/ · curado<br/>lugares · correcciones · geocache · imprescindibles<br/>destacados (agenda y Planes)"]
      PLN["site/planes/ · generado<br/>planes · imprescindibles · destacados · fichas · fotos"]
    end
    ISS["Incidencias «Nuevo lugar»<br/>solo autor id 33664199"]
    PR["Pull request<br/>«Tests» en verde · fusiona DeBilbao"]
    RS["Ruleset «Proteger main»<br/>excepciones: DeBilbao y «Deploy keys»"]
  end

  subgraph ACTIONS["GitHub Actions y Pages"]
    PUB["«Publicar» (update.yml)<br/>cada push a main y cron horario, minuto 20<br/>(GitHub puede retrasarlo 4–6 h)<br/>tests → la agenda → el tiempo → site/ → Pages"]
    AGENDA["Paso «La agenda» de «Publicar»<br/>build_data.py --ayuntamiento --offline --respaldo<br/>normaliza → empareja ES/EU → fusiona<br/>→ ubica (correcciones → lugares.json → geocache)<br/>→ deducido · GeoBilbao · varios → valida<br/>→ data/agenda.json + eventos/ID.json sin versionar<br/>(municipales si ≤ 7 días; si falla, la publicada)"]
    PAGES["GitHub Pages<br/>agendabotxera.eus (github.io → 301)"]
    SALUD["«Comprobar datos publicados» (salud.yml)<br/>11:17 y 15:17 en invierno"]
    TIEMPO["Paso «El tiempo» de «Publicar»<br/>tiempo.py + secretos del entorno github-pages (solo main)<br/>→ data/tiempo.json sin versionar"]
  end

  subgraph WEB["Quien visita la web"]
    NAV["Navegador · es/eu · service worker<br/>lee agenda.json; ficha al abrirla<br/>Leaflet · Planes · sin cookies"]
    CSP["Terceros de la CSP<br/>teselas OSM · imágenes opendata.euskadi.eus · GoatCounter vía zenbat.agendabotxera.eus"]
    MAIL["Email de GitHub a DeBilbao"]
    IND["Indicador en la cabecera<br/>y página «Tiempo» (?vista=tiempo)"]
  end

  CHAT(["Chat con Claude → encargo"]) --> CC["Claude Code o colaborador (43curious)<br/>rama → PR"] --> PR -->|fusiona| MAIN

  LA --> ACT
  ACT -.->|si falla| AV
  XML -->|desde la Raspberry Pi, 1 petición por fichero| ACT
  ACT -->|commit + push, excepción del ruleset| RS --> RAW

  KK & GEO -->|desde Actions, una vez por ejecución| AGENDA
  RAW & CUR -->|lee| AGENDA
  PUB --> AGENDA -->|en el mismo despliegue| PAGES
  PAGES -.->|respaldo: agenda y fichas publicadas| AGENDA

  MOV --> ISS -->|lee por la API, sin token| COLA
  LC --> COLA
  WM & MAPS --> COLA
  COLA <-->|consulta con caché| NOM
  COLA -->|commit + push, como DeBilbao| PLN
  PLAN --> MANO -->|PR| PLN
  CUR -->|destacados.json| MANO
  WM -->|solo fotos, con --wikimedia| MANO

  MAIN -->|cada push| PUB --> PAGES -->|HTTPS| NAV --> CSP
  SALUD -->|lee lo publicado| PAGES
  SALUD -->|si falla| MAIL

  EUSK -->|desde Actions, ≤ 8 peticiones| TIEMPO
  PUB --> TIEMPO -->|en el mismo despliegue| PAGES
  NAV --> IND

  classDef gen fill:#fde3e1,stroke:#333
  classDef alerta stroke:#e8251a,stroke-width:2px
  class RAW,PLN gen
  class XML,MAIL alerta
```

## Los cinco relojes

| Cuándo | Qué | Dónde |
|---|---|---|
| 7:30 · 10:30 · 13:30 (forzada), hora de Madrid | Descarga del XML municipal en bruto → `data/ayuntamiento/` | Raspberry Pi (systemd) |
| Cada hora, 8:00–23:00 | Cola de lugares | Mac (launchd) |
| Cada push a `main` | «Publicar»: tests, la agenda, el tiempo y despliegue | Actions |
| Cron programado cada hora, minuto 20 (puede retrasarse 4–6 h) | «Publicar»: la agenda (KulturKlik, GeoBilbao y el XML del Mac si tiene ≤ 7 días) y el tiempo | Actions |
| 11:17 · 15:17 (invierno; una hora más en verano) | Alerta: agenda de hoy y regenerada hace ≤ 6 horas, por los retrasos del cron (el XML municipal viejo, solo aviso) | Actions |
