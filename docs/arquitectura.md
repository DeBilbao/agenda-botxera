# Arquitectura de Agenda Botxera

Estado del 16-12-2026 (`VERSION` v37, PR #50). GitHub dibuja el bloque Mermaid solo, dentro de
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

  subgraph MAC["Mac de casa (launchd)"]
    LA["LaunchAgent agenda<br/>7:30 · 10:30 · 13:30 forzada"]
    ACT["scripts/actualizar.sh<br/>git pull → tests → build_data.py<br/>normaliza → empareja ES/EU → fusiona<br/>→ ubica (correcciones → lugares.json → geocache → Nominatim)<br/>→ deducido · GeoBilbao · varios → valida<br/>→ cola de lugares → commit + push"]
    LC["LaunchAgent cola<br/>cada hora, 8:00–23:00"]
    COLA["cola_lugares.py (--solo-cola)<br/>enlace → OSM → Wikimedia<br/>fotos sin metadatos → «Closes #N»"]
    MANO["A mano, rara vez (rama → PR)<br/>importar_anillo_verde · importar_imprescindibles<br/>editar_imprescindibles"]
  end

  subgraph GH["GitHub · DeBilbao/agenda-botxera"]
    subgraph MAIN["rama main"]
      SITE["site/ · la web (sin build)"]
      DATA["site/data/ · generado<br/>agenda.json + eventos/ID.json"]
      CUR["data/ · curado<br/>lugares · correcciones · geocache · imprescindibles"]
      PLN["site/planes/ · generado<br/>planes · imprescindibles · fichas · fotos"]
    end
    ISS["Incidencias «Nuevo lugar»<br/>solo autor id 33664199"]
    PR["Pull request<br/>«Tests» en verde · fusiona DeBilbao"]
  end

  subgraph ACTIONS["GitHub Actions y Pages"]
    PUB["«Publicar» (update.yml)<br/>cada push a main y cada hora, minuto 20<br/>(7:20–23:20 en invierno)<br/>tests → el tiempo → site/ → Pages"]
    PAGES["GitHub Pages<br/>agendabotxera.eus (github.io → 301)"]
    SALUD["«Comprobar datos publicados» (salud.yml)<br/>11:17 y 15:17 en invierno"]
    TIEMPO["Paso «El tiempo» de «Publicar»<br/>tiempo.py + secretos del entorno github-pages (solo main)<br/>→ data/tiempo.json sin versionar"]
  end

  subgraph WEB["Quien visita la web"]
    NAV["Navegador · es/eu · service worker<br/>lee agenda.json; ficha al abrirla<br/>Leaflet · Planes · sin cookies"]
    CSP["Terceros de la CSP<br/>teselas OSM · imágenes opendata.euskadi.eus · GoatCounter"]
    MAIL["Email de GitHub a DeBilbao"]
    IND["Indicador en la cabecera<br/>y página «Tiempo» (?vista=tiempo)"]
  end

  CHAT(["Chat con Claude → encargo"]) --> CC["Claude Code o colaborador (43curious)<br/>rama → PR"] --> PR -->|fusiona| MAIN

  LA --> ACT
  KK & XML & GEO --> ACT
  ACT <-->|consulta con caché| NOM
  CUR -->|lee| ACT
  ACT -->|commit + push| DATA

  MOV --> ISS -->|lee por la API, sin token| COLA
  LC --> COLA
  WM & MAPS --> COLA
  COLA -->|commit + push| PLN
  PLAN --> MANO -->|PR| PLN

  MAIN -->|cada push| PUB --> PAGES -->|HTTPS| NAV --> CSP
  SALUD -->|lee lo publicado| PAGES
  SALUD -->|si falla| MAIL

  EUSK -->|desde Actions, ≤ 8 peticiones| TIEMPO
  PUB --> TIEMPO -->|en el mismo despliegue| PAGES
  NAV --> IND

  classDef gen fill:#fde3e1,stroke:#333
  classDef alerta stroke:#e8251a,stroke-width:2px
  class DATA,PLN gen
  class XML,MAIL alerta
```

## Los cinco relojes

| Cuándo | Qué | Dónde |
|---|---|---|
| 7:30 · 10:30 · 13:30 (forzada) | Pasada de la agenda | Mac |
| Cada hora, 8:00–23:00 | Cola de lugares | Mac |
| Cada push a `main` | «Publicar»: tests y despliegue | Actions |
| 11:17 · 15:17 (invierno; una hora más en verano) | Alerta de datos caducados | Actions |
| Cada hora, minuto 20 (7:20–23:20 en invierno) | «Publicar» solo para refrescar el tiempo de Euskalmet | Actions |
