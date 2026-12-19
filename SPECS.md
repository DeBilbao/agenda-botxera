# SPECS — Agenda Botxera

> Qué es el proyecto, cómo está hecho, en qué punto está y qué queda por hacer. Antes de trabajar, lee también `AGENTS.md` (reglas técnicas) y `CLAUDE.md` (cómo se trabaja en el repositorio).
> Es un documento vivo y describe el estado actual. La historia de cada decisión está en §12, «Registro de decisiones», que es histórico y no se reescribe.
> Última puesta al día: 19-12-2026.

## Índice

1. [Misión](#1-misión)
2. [Fuentes de datos](#2-fuentes-de-datos): [2.1 Antelación](#21-con-cuánta-antelación-se-conocen-los-eventos) · [2.2 KulturKlik](#22-kulturklik-open-data-euskadi) · [2.3 Agenda municipal](#23-agenda-municipal-del-ayuntamiento-de-bilbao) · [2.4 GeoBilbao](#24-geobilbao) · [2.5 Euskalmet](#25-euskalmet-el-tiempo)
3. [Calidad de los datos](#3-calidad-de-los-datos-qué-viene-y-cómo-normalizarlo)
4. [Arquitectura](#4-arquitectura): [4.1 Estructura](#41-estructura-del-repositorio) · [4.2 CLI](#42-cli-del-pipeline) · [4.3 Salvaguardas](#43-salvaguardas) · [4.4 Modelo de datos](#44-modelo-de-datos-sitedataagendajson--sitedataeventosidjson) · [4.5 Geocodificación y mapa](#45-geocodificación-y-mapa) · [4.6 Despliegue](#46-despliegue-mac--github-actions--pages)
5. [Experiencia de usuario](#5-experiencia-de-usuario)
6. [Requisitos no funcionales](#6-requisitos-no-funcionales)
7. [Plan del proyecto](#7-plan-del-proyecto): [7.1 Fase 6](#71-fase-6-kulturklik) · [7.2 Fase 7](#72-fase-7-geobilbao-festivos-y-capa-práctica) · [7.3 Fase 8](#73-fase-8-planificar-la-visita) · [7.4 Más adelante](#74-más-adelante) · [7.5 Criterios de aceptación](#75-criterios-de-aceptación-con-las-fixtures)
8. [Pendientes](#8-pendientes)
9. [Riesgos conocidos](#9-riesgos-conocidos)
10. [Ideas sin plan](#10-ideas-sin-plan)
11. [Glosario](#11-glosario)
12. [Registro de decisiones](#12-registro-de-decisiones)

---

## 1. Misión

Una **web estática con interfaz en castellano, euskera, inglés y francés y contenidos en castellano y euskera** que empezó como «la agenda de hoy» y va camino de ser un **mapa-guía de Bilbao**. Sirve para tres momentos:

| Momento | Para quién | Qué necesita | Estado |
|---|---|---|---|
| **Ahora** | Vecinos y quien está de paso | Qué hay hoy y cerca, a qué hora y dónde | Hecho: «Hoy», mapa, filtros (fases 1–6) |
| **Estos días** | Quien planea la semana | Mañana, el fin de semana y los próximos días | Hecho en parte: «Mañana» y «Fin de semana» completos gracias a KulturKlik; falta «Próximos días» (§8) |
| **Planificar la visita** | Quien piensa venir a Bilbao | Grandes citas del año, imprescindibles, rutas, cómo llegar y su propio plan | Hecho en parte: pestaña «Planes» con el Anillo Verde y los 40 Imprescindibles, y «Comer y beber» lista pero sin lugares; faltan grandes citas, arte urbano, llegar en coche y «Mi plan» (fase 8, §7.3) |

El foco es la **experiencia de usuario** en el móvil, la tablet y el ordenador. El pipeline y el despliegue están para que la web sea rápida, fiable y esté al día.

- **Público:** residentes y visitantes de Bilbao. La interfaz está en castellano, euskera, inglés y francés; los contenidos, en castellano y euskera (fase 1, §5.6 y §7.3).
- **Publicación:** GitHub Pages con dominio propio (<https://agendabotxera.eus/>); la dirección de GitHub, `https://debilbao.github.io/agenda-botxera/`, redirige ahí. **No se usa Netlify** porque tiene créditos limitados. GitHub Actions genera la agenda cada hora y la publica; un Mac programado con launchd solo aporta el XML municipal en bruto, porque `www.bilbao.eus` bloquea la nube (§4.6).
- **Fuera de alcance:** histórico de eventos pasados en la web, cuentas de usuario, backend propio, analítica con cookies, perfiles o datos personales, comentarios y valoraciones. Sí entra un recuento de visitas anónimo (GoatCounter), sin cookies ni datos personales (§12, 15-12-2026).
- **Nombre:** «Agenda Botxera», igual en castellano y en euskera (decisión en §12).

---

## 2. Fuentes de datos

Inventario de fuentes. «Acceso» indica desde dónde se puede descargar. El detalle de cada fuente en uso está en los apartados siguientes.

| Fuente | Estado | Qué aporta | Licencia | Formato y acceso | Límites |
|---|---|---|---|---|---|
| **KulturKlik** (Open Data Euskadi, Gobierno Vasco) | **En uso, principal** | Agenda cultural de Bilbao (provincia 48, municipio 167) de hoy a 30 días: título, fechas, horario, lugar, precio, entradas, imágenes y descripción ES/EU | CC BY 4.0 | API REST JSON (`api.euskadi.eus`). Accesible desde el Mac y desde GitHub Actions | Coordenadas solo del municipio; códigos de idioma sin documentar; el lugar a veces falta (§2.2) |
| **Agenda Municipal de Bilbao** (Ayuntamiento, Open Data) | **En uso, complemento** | Oferta permanente, programas municipales y la ficha municipal de los eventos que están también en KulturKlik | CC BY 3.0 ES | XML ES/EU y JSON ES/EU (`www.bilbao.eus`). **Solo desde fuera de la nube:** 403 a GitHub Actions | Solo trae lo activo hoy; ids y fechas EU poco fiables; JSON con error de arrastre (§2.3, §3) |
| **GeoBilbao** (geoportal del Ayuntamiento), WFS `BilbaoTik_Geobilbao`, capas `Bibliotecas` y `CentrosCivicos` | **En uso, a mano** | Coordenadas de equipamientos municipales para `data/lugares.json` | Cartografía base: CC BY 4.0 (IGN y Ayuntamiento). Datos de las capas: probablemente CC BY 3.0 ES, vía Bilbao Open Data; **sin comprobar capa por capa** | WFS 2.0, GeoJSON en EPSG:4326 (`www.geobilbao.eus`). Consultado desde el Mac. Desde Actions: HTTP 200 (13-12-2026) | No lo descarga el pipeline: se consulta al curar lugares (§2.4) |
| **OpenStreetMap / Nominatim** | **En uso** | Teselas del mapa y coordenadas de lugares (curadas y caché) | ODbL | Teselas en el navegador. Nominatim desde el pipeline, con caché | 1 petición por segundo y como máximo 30 por ejecución (§4.5) |
| **GeoBilbao, capa Eventos** («Para hoy» y «Próximamente»), WFS `OyS_UsoEspacioPublico` | **En uso, solo para ubicar (fase 7):** lugar, coordenadas y hora de eventos de KulturKlik sin lugar (§4.5). Como fuente de eventos («En la calle»), pendiente (§8) | **No es una agenda:** son las autorizaciones de uso del espacio público (actos en la calle, mercados, rodajes, iluminación navideña…), con fecha y hora exactas y el polígono ocupado | **Sin comprobar:** no aparece en el catálogo de Bilbao Open Data | WFS 2.0, GeoJSON en EPSG:4326. Accesible desde el Mac y desde GitHub Actions. La descarga el pipeline en cada ejecución | Un solo idioma por registro (texto libre), sin descripción, enlace, precio ni categoría; 117 de los 257 registros no son eventos (§2.4) |
| **Calendario laboral de Euskadi 2026** (Gobierno Vasco): <https://datos.gob.es/es/catalogo/a16003011-calendario-laboral-de-euskadi-para-el-2026> | **Prevista (fase 7)** | Festivos por municipio, identificado con el código EUSTAT, para avisar en la agenda | **Sin comprobar** | Excel, XML, CSV, JSON e iCal | Un conjunto por año: habrá que localizar el de cada año. Acceso desde Actions, sin comprobar |
| **Capas prácticas de GeoBilbao**: aseos, fuentes, bancos, parques, WiFi, aparcamientos, puntos de recarga, zonas de acceso regulado, ruta del autobús turístico, arte urbano | **Prevista (fases 7 y 8)** | Capa práctica del mapa y «Llegar en coche» | Como las demás capas de GeoBilbao: probablemente CC BY 3.0 ES, **sin comprobar** | WFS de GeoBilbao | **Arte urbano, comprobado el 13-12-2026:** servicio `BilbaoTik_obrasarte`, capas `ObrasArte` (167 obras, 165 con punto propio de la obra; título, autor, año, técnica, material, emplazamiento, distrito y categoría, solo en castellano y en mayúsculas) y `RutasObrasArte` (6 rutas con su línea y sus paradas). En el árbol de capas están también `ParadasBusTuristico`, `RecorridoBusTuristico` y `Patrimonio`. Las demás, sin comprobar qué capas existen con esos nombres |
| **Anillo Verde de Bilbao (GR 228)** (Ayuntamiento): <https://datos.gob.es/es/catalogo/l01480209-anillo-verde-de-bilbao> y las fichas de sus dos etapas | **En uso (fase 8), importado una vez** | Pestaña «Planes»: el recorrido completo (38,1 km) y sus dos etapas, con trazado, distancia, desnivel, altitudes y descripción ES/EU | CC BY 3.0 ES | GPX en `www.bilbao.eus/anilloverde/gran_recorrido/` y metadatos JSON-LD (ES y EU) en datos.gob.es. Se importa a mano desde el Mac con `pipeline/tools/importar_anillo_verde.py` → `site/planes/planes.json` | Datos de 2020 (`dct:modified` 24-11-2020). El GPX completo trae 12 tracks: las dos etapas, dos tramos sueltos y 8 accesos desde los barrios; el plan completo usa solo las dos etapas |
| **Lugares de interés turístico de Bilbao** (Ayuntamiento): <https://datos.gob.es/es/catalogo/l01480209-lugares-de-interes-turistico> | **En uso (fase 8), importación única y curada** ([informe](docs/informes/lugares-interes-turistico.md); 40 de 102 en `data/imprescindibles.json`) | Imprescindibles: 102 lugares (edificios, arte público, museos, iglesias) con nombre ES/EU, dirección, tipo y coordenadas | CC BY 3.0 ES, según la ficha | **CSV vacío** (las tres variantes de la URL); **RDF** con datos. Se sirve desde `bilbao.eus`, así que se descarga desde el Mac (§2.3) | Coordenadas en **UTM ED50** con los ejes cambiados de nombre (hay que transformarlas); sin descripción, enlaces ni horarios; desactualizado (eventos de 2014-2015); nombres en mayúsculas |
| **Wikidata / Wikipedia / Wikimedia Commons**: API de Wikidata (`wbgetentities`), resumen REST de Wikipedia es/eu (`page/summary`) y API de Commons (`imageinfo`) | **En uso (fase 8), importación única desde el Mac** (`importar_imprescindibles.py --wikimedia`); la web no llama nunca a Wikimedia | Fichas ampliadas de los Imprescindibles a partir de un **QID escrito a mano**: texto (extracto del artículo es/eu), foto (P18 o la elegida), web oficial (P856), año (P571) y arquitectos (P84) | Wikidata **CC0**; textos de Wikipedia **CC BY-SA 4.0**; cada foto, **su licencia** (solo CC BY, CC BY-SA, CC0 y dominio público) | Accesible desde el Mac (14-12-2026). En serie, con 0,6 s entre peticiones, `maxlag=5` y el User-Agent del proyecto (unas 160 peticiones y 2 minutos para 39 lugares) | Hay homónimos (puente, barrio, institución): por eso el QID no se busca solo. `P571` a veces con precisión de siglo (sin año). La miniatura de Commons sale a 960 px (tamaños fijos) |
| **Agenda turística de Euskadi** (Gobierno Vasco): <https://turismo.euskadi.eus/agenda-turistica-de-euskadi/webtur00-recursostop/es/> | **Prevista (fase 8)** | Grandes citas del año, con coordenadas | **Sin comprobar** | API, JSON, GeoJSON, XML y XLSX | Campos, cobertura de Bilbao y acceso desde Actions, sin comprobar |
| **Euskalmet** (Agencia Vasca de Meteorología, Gobierno Vasco), API meteorológica de Open Data Euskadi | **En uso (fase 9):** el tiempo en Bilbao, cabecera y `?vista=tiempo` (§2.5) | Previsión por horas (hoy y, por la tarde, mañana), tendencia de 7 días y texto de 3 días en castellano y euskera | CC BY 4.0 (ficha «Predicción meteorológica actual» del catálogo de Open Data Euskadi, que incluye la API; datos.gob.es dice lo mismo) | API REST JSON en `api.euskadi.eus` con JWT RS256 firmado con una clave propia. **Desde GitHub Actions** (secretos del entorno `github-pages`), nunca en la web | Responde en ISO-8859-1; acceso desde Actions intermitente (16-12-2026: un fallo de conexión y luego bien); las lecturas de hoy de la estación de Deusto dan 404 (§2.5) |
| Agenda deportiva de la Diputación de Bizkaia | **Descartada por ahora** | — | — | — | No hay datos abiertos |
| Open Data Bizkaia | **Descartada por ahora** | — | — | — | No tiene agenda |
| Incidencias de tráfico | **Descartada por ahora** | — | — | — | Cubre carreteras, no la ciudad |

Las fuentes previstas y descartadas salen del análisis hecho en el chat. Las URLs, los formatos y las licencias de las previstas se anotan tal como se conocen, y lo que no se ha verificado lleva «sin comprobar». Lo que se ha comprobado en este repositorio son solo las fuentes en uso. Antes de usar una prevista, hay que comprobar su licencia, su formato y su acceso, y actualizar esta tabla.

### 2.1 Con cuánta antelación se conocen los eventos

- **KulturKlik** publica con antelación (hay meses ya cargados). El pipeline publica **de hoy a 30 días**. Por eso «Hoy», «Mañana» y «Fin de semana» son vistas completas.
- **El XML municipal solo trae lo que está activo hoy** (`fechaDesde ≤ hoy ≤ fechaHasta`; los parámetros de fecha en la URL no tienen efecto). La mayoría de sus eventos culturales también están en KulturKlik, pero **algunas actividades municipales solo se conocen el mismo día**. El Ayuntamiento, además, añade eventos a lo largo de la mañana: por eso la actualización de las 13:30 se fuerza (§4.6).
- La web lo dice con una nota discreta en «Mañana» y «Fin de semana» (`note.limited`): «Aquí está todo lo anunciado hasta hoy. Algunas actividades del Ayuntamiento se publican el mismo día, así que puede haber alguna más.»
- La capa Eventos de GeoBilbao, con «Próximamente», no cubre ese hueco: no es la agenda municipal, sino los permisos de uso del espacio público. De los 27 eventos del XML del 13-12-2026, solo uno (la Gabarra del Athletic) está en ella (§2.4).

### 2.2 KulturKlik (Open Data Euskadi)

- **Documentación:** <https://opendata.euskadi.eus/api-culture/?api=culture_events>. Descriptor (Swagger 2.0): <https://opendata.euskadi.eus/contenidos/recurso_tecnico/data_apirest/es_def/adjuntos/cultural-events.json>. Catálogo: <https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/>.
- **Base:** `https://api.euskadi.eus/culture/events/v1.0`. Bilbao = provincia `48`, municipio `167`.
  - Por mes: `/events/byMonth/{AAAA}/{MM}/byMunicipality/48/167?_elements=N&_page=P`. Es lo que usa el pipeline (`pipeline/kulturklik.py`).
  - Otros: `/events?name=texto&municipalityNoraCode=167`, `/eventType`, `/events/byDate/…`, `/events/upcoming`, `/events/{id}`.
- **Licencia:** CC BY 4.0, con actualización diaria. Se cita «KulturKlik — Gobierno Vasco» en el pie y en el mapa.
- **Descarga:**
  - Se piden los meses que toca la ventana de hoy a 30 días, en páginas de 100, recorriendo `totalPages`. Con `_elements=1000` llegaron 405 eventos en una página, pero el pipeline no depende de ello.
  - Los eventos que cruzan de mes se deduplican por `id`.
  - Un fallo en cualquier página aborta la descarga entera: no hay agenda a medias.
  - **No hay parámetro para elegir campos.** **CORS abierto**, pero el navegador no lo usa (AGENTS regla 5).
  - Las peticiones a la API van **sin el User-Agent del proyecto**, con el de urllib por defecto: desde el 13-12-2026 la API responde 404 a los User-Agent que nos identifican (§12).
- **Volumen** (11-12-2026): 117 eventos ese día, 405 en diciembre y 198 ya publicados para enero.
- **Campos útiles:** `nameEs/Eu`, `type` (1–16) con `typeEs/Eu`, `startDate/endDate`, `openingHoursEs/Eu`, `priceEs/Eu`, `purchaseUrlEs/Eu`, `establishmentEs/Eu`, `companyEs/Eu`, `language`, `images[].imageUrl`, `sourceUrlEs/Eu`, `urlEventEs/Eu`, `online`/`urlOnlineEs`, `descriptionEs/Eu`. Una clave ausente se trata como `null`.
- **Normalización:**
  - **Coordenadas:** `municipalityLatitude/Longitude` (43.256963, -2.923441) son las del municipio y **nunca** se usan. El lugar se ubica por `establishmentEs` (§4.5).
  - **Fechas:** llegan como `2026-12-12T00:00:00Z`. Se lee `AAAA-MM-DD` como **fecha local, sin convertir**.
  - **Títulos:** se quitan el prefijo «Entradas» y los sufijos de fecha y lugar («(10 y 11 de diciembre - Bilbao)»). No pasan por `clean_title`.
  - **Estado:** «(APLAZADO)» / «(ATZERATUTA)» y «(CANCELADO)», «(SUSPENDIDO)» / «(bertan behera)», con mayúsculas variables y como prefijo, se quitan del título y pasan a `estado` (`aplazado` o `cancelado`).
  - **Entradas agotadas:** «AGOTADAS», «AGOTADO», «SOLD OUT» o «AGORTUTA» en el título o en el precio (`normalize.split_sold_out`). Solo cuenta si la marca va sola: todo el texto, o entre paréntesis o corchetes al principio o al final, o separada por un guion. En ese caso se quita (`15 € (AGOTADAS)` → `15 €`; `Agotadas` → precio `null`) y el estado es `agotado`. Si se refiere a un pase de varios (`27 / 32 € (viernes AGOTADAS)`), el evento no se marca y el precio se queda tal cual. Un título que es solo la palabra («Sold Out») se trata como título. Con varios estados gana el más grave: cancelado > aplazado > agotado.
  - **Horarios:** también «19:30 + 20:30 + 21:30» y texto libre.
  - **Idioma:** el descriptor documenta `es, eu, en, fr, de, bl, na`, pero llegan códigos en mayúsculas. `VI`, `OO` y `VS` **no están documentados** y se publican como `idioma: null`.
  - **Tipos:** 16, mapeados a categorías en `normalize.KK_TYPE_CATEGORY` (§3.4).
  - **Entradas paraguas** sin lugar («Programa Gaztejazz Bilbon 2026»): categoría `festival`, salvo las de tipo Fiestas.
  - **Descripciones:** pasan por el saneador (§3.5). Los iframes de YouTube se convierten en un enlace.
  - **Imágenes:** solo se publican las URLs de `https://opendata.euskadi.eus/`.
- **Solapamiento con el XML** (muestra del 11-12-2026):
  - Todos los eventos culturales con fecha del XML estaban en KulturKlik, y separados. Por ejemplo, el ciclo de jazz de la Bilbaina en tres conciertos, o el teatro del Pabellón 6.
  - Los títulos no siempre coinciden: «Bajo nieve» / «Rojo Nieve».
  - Solo en el XML: la Red de Caminantes y la oferta permanente (Gabarra Athletic, grúa Carola, funicular…).
  - La fusión se describe en §4.

### 2.3 Agenda municipal del Ayuntamiento de Bilbao

Open Data del Ayuntamiento de Bilbao, «Agenda Municipal de Bilbao»: <https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural>

- **Licencia:** CC BY 3.0 ES, con cita obligatoria. **Frecuencia:** diaria, con altas a lo largo de la mañana.
- **CORS:** el servidor no envía `Access-Control-Allow-Origin`, y el navegador nunca lee el feed.
- **Acceso:** devuelve 403 a GitHub Actions en todo el dominio, con cualquier User-Agent (cortafuegos F5 Distributed Cloud, 10-12-2026). No se intenta saltar el bloqueo: el Mac descarga los cuatro ficheros y los sube en bruto a `data/ayuntamiento/`, y Actions genera la agenda con ellos (§4.6).

| Feed | URL | Uso |
|---|---|---|
| XML castellano | `https://www.bilbao.eus/cs/Satellite?c=Page&pageid=3000094681&idioma=es&pagename=Bilbaonet/Page/OD_obtenerAgendaMunicipal&formato=XML` | Fuente de verdad del lado municipal: fechas, horas y estructura |
| XML euskera | la misma URL con `idioma=eu` | Textos en euskera |
| JSON castellano (opcional) | `https://www.bilbao.eus/cs/Satellite?c=Page&cid=1272990237857&pageid=1272990237857&idioma=es&pagename=Bilbaonet/Page/BIO_ListadoEventosAppInfoBilbao&todos=si` | Solo para recuperar formato (los espacios de los títulos, §3.3, y el HTML de las observaciones, §3.5), **siempre validado contra el XML** |
| JSON euskera (opcional) | la misma URL con `idioma=eu` | Lo mismo para los textos EU. Sus ids coinciden con los del XML EU |

**Fixtures** en `pipeline/tests/fixtures/`, guardadas byte a byte:

- Muestras municipales del 10-12-2026: `AgendaMunicipal.xml` y `AgendaMunicipal_eu.xml` (29 eventos cada uno), y `EventosInfoBilbao.json` y `EventosInfoBilbao_eu.json` (30 eventos cada uno).
- Páginas de KulturKlik del 11-12-2026 en `kulturklik/`: diciembre en 5 páginas y enero en 2.

### 2.4 GeoBilbao

- **Servicio:** WFS 2.0 en `https://www.geobilbao.eus/geobilbao/Main?gsservice=ls&gsrequest=WFS&idservice=BilbaoTik_Geobilbao&service=WFS`. `GetFeature` admite `outputFormat=application/json` y `srsName=EPSG:4326` (lon/lat).
- **Árbol de capas:** `https://www.geobilbao.eus/geobilbao/api/maps/GEOBILBAO_Map?type=layers`.
- **Capas en uso:**
  - `Bibliotecas`: polígonos de los edificios. Se toma el centroide. Atributos `ID`, `NOMBRE_ES`, `DIRECCION` y `CODIGO_POSTAL`.
  - `CentrosCivicos`: puntos. Atributos `Id` y `Nombre`.
- **En `lugares.json`:** sus lugares llevan `"fuente": "geobilbao"`, `capa` e `id_geobilbao` en lugar de `osm`. Hoy son 6 de los 83 lugares.
- **Licencia:**
  - La cartografía base es CC BY 4.0 (IGN y Ayuntamiento).
  - Los datos de las capas son probablemente CC BY 3.0 ES, a través de Bilbao Open Data. Está **sin comprobar capa por capa**: hay que confirmarlo antes de publicar datos de una capa en la web.
- **Acceso desde GitHub Actions:** HTTP 200 en `BilbaoTik_Geobilbao` y en `OyS_UsoEspacioPublico`, comprobado el 13-12-2026 con un paso temporal en `tests.yml` que ya se ha retirado (PR #11).
- **Capas previstas:** las capas prácticas (fases 7 y 8). Hay que confirmar sus nombres y campos con el árbol de capas.

#### Capa Eventos (explorada el 13-12-2026)

- **Dónde está:** no está en `BilbaoTik_Geobilbao`. En el árbol de capas es Turismo y Ocio → Eventos (`Jazoera` en euskera), una capa WMS del servicio `OyS_UsoEspacioPublico` («uso del espacio público»). «Para hoy» (`Gaurko`) y «Próximamente» (`Laster`) no son capas, sino las dos clases de su leyenda. El mismo servicio publica también un WFS:
  - `GetFeature`: `https://www.geobilbao.eus/geobilbao/Main?gsservice=ls&gsrequest=WFS&idservice=OyS_UsoEspacioPublico&service=WFS&version=2.0.0&request=GetFeature&typeNames=OyS_UsoEspacioPublico:Eventos&outputFormat=application/json&srsName=EPSG:4326`. Sin filtros: lo trae todo de una vez (257 registros, 790 KB).
  - `DescribeFeatureType` con `typeNames=OyS_UsoEspacioPublico:Eventos` da el esquema. Hermanas en el mismo servicio: `MercadosPeriodicos`, `EspaciosPolivalentes`, `Terrazas*`, `Banderolas`…
- **Qué es:** cada registro es **una autorización para ocupar un espacio público**, no un evento de agenda. Hay actos en la calle (Olentzeros de barrio, conciertos, herri kirolak, mercadillos), pero también rodajes, iluminación y árboles de Navidad, remolques de reciclaje, vallados, mesas informativas o el uso de una plaza por un colegio. Un mismo acto se reparte en varios registros, uno por espacio y franja.
- **Campos** (`properties`):
  - `Id` (entero, de 42 a 5317), `Nombre` (texto libre en mayúsculas, en castellano o en euskera según lo escribiera quien lo pide), `Expediente` (número de expediente; a veces `null`) y `Solicitante` (entidad que lo pide). `Solicitante` puede ser una persona: **no se publica nunca**. El 13-12-2026 eran todo entidades.
  - `FechaInicioEvento` y `FechaFinEvento`, y las del montaje y el desmontaje: `AAAA-MM-DDTHH:MM:SSZ` en **UTC de verdad** (17:30Z es la sesión de las 18:30 de Dantza Plazetan en KulturKlik). Los actos largos (mercados de todo el año, exposiciones) dan un solo intervalo, sin el detalle de los días.
  - `Vigente`: 1 si el intervalo está en curso al descargar («Para hoy»: 101) y 0 si empieza más tarde («Próximamente»: 156). `Estado`: 5 u 11, **sin documentar**.
  - `Emplazamiento` («Espacio polivalente PLAZA DEL KARMELO» o «Dirección postal: EPALZA, 2»), `Distrito`, `DistritoCodigo`, `Barrio`, `BarrioCodigo`, `ReservaEstacionamiento` y `Megafonia` (0 o 1).
  - Geometría: el **polígono** del espacio ocupado (`Polygon` o `MultiPolygon`, a veces con z = 0; 2 sin geometría). Para un punto habría que tomar el centroide.
  - **No hay** descripción, versión en euskera, categoría, horario de texto, precio, idioma, imagen ni enlace.
- **Antelación:** 156 registros futuros: 136 empiezan en las dos semanas siguientes, y el más lejano, el 6-6-2027 (una erromeria mensual de Errekalde).
- **Licencia:** **sin comprobar**. La capa no aparece en el catálogo de Bilbao Open Data, y el visor de GeoBilbao no muestra condiciones de uso. El usuario encargó el 13-12-2026 usarla para ubicar eventos (solo el nombre del espacio, el centroide y la hora) con la licencia aún sin comprobar. Hay que confirmarla antes de publicar los eventos de la capa («En la calle», §8).
- **Fixture:** `pipeline/tests/fixtures/geobilbao/Eventos.json`, la respuesta del 13-12-2026 (8:40) byte a byte.
- **Comparación con KulturKlik y con el XML del 13-12-2026** (108 títulos distintos en 257 registros, clasificados a mano):
  - **En KulturKlik:** 8 títulos (33 registros). Dantza Plazetan, Panpin Dantza, Musika Berria, Iturfest, las casetas y la Neguko Azoka de Santo Tomás (dentro del programa), el Mercado de Navidad de Casilda Iturrizar y la exposición «Raíces del océano». Varios de ellos llegan de KulturKlik **sin lugar**, y aquí traen el sitio y la hora exactos: Musika Berria (Campa de los Ingleses), Iturfest (Iturribide 22 y Prim 47), y tres sesiones de Dantza Plazetan (Campa de Basarrate, frontón de Altamira, Blas de Otero 42).
  - **En el XML municipal:** 1 (la Gabarra del Athletic). Los otros 26 eventos del XML (conciertos en salas, teatro, visitas guiadas…) no están, porque no ocupan la vía pública. Los ids no coinciden: GeoBilbao usa enteros pequeños y el XML ids de 13 cifras (`1279…`), y no hay enlaces para emparejarlos.
  - **Nuevos, actos abiertos al público:** 52 títulos (87 registros). Por ejemplo: los Olentzeros de barrio (Otxarkoaga, Zabala, Santutxu, Uribarri, Basurto, San Ignacio…), los Conciertos de bolsillo de Deusto, Bilbao Altxatuz y el campeonato de aizkora, el alarde de euskal dantza de San Ignacio, la feria de artesanía Gabonart, los mercados periódicos del Arenal, el New York Christmas in Bilbao o un taller de RCP de Cruz Roja.
  - **Dudosos:** 11 títulos (19 registros), como actos escolares o campañas de comercio.
  - **No son eventos:** 36 títulos (117 registros): rodajes, iluminación, árboles, remolques, vallados, permisos de colegios, pantallas, mesas informativas.
- **Clasificación guardada:** `pipeline/tools/clasificar_geobilbao.py`. **El pipeline no la usa todavía:** es la base de la futura capa «En la calle» (§8). Tiene dos partes:
  - `REFERENCIA`: la clasificación a mano de esta exploración, por título;
  - `clasificar()`: una regla general por palabras clave (`no_evento`, `dudoso` o `evento`), independiente de las otras fuentes. Primero descarta los permisos de uso («permiso», «baimena», «uso de la plaza»); luego marca como dudosos los actos escolares y algunos casos sueltos; y descarta el resto de no eventos (rodajes, iluminación, instalaciones, vallados, campañas…).
  - En la fixture, la regla coincide con la referencia salvo en dos «ampliaciones» de permiso de exposiciones que ya publican KulturKlik y el XML. Lo comprueba `test_geobilbao.py`. Se ejecuta con `python3 pipeline/tools/clasificar_geobilbao.py [capa.json]`.
- **Uso en el pipeline (vía 2):** solo para dar lugar, coordenadas y, a veces, hora a eventos de KulturKlik sin lugar (`pipeline/geobilbao.py`, §4.5).

### 2.5 Euskalmet (el tiempo)

Comprobado el 16-12-2026 con la clave del proyecto (respuestas guardadas en `pipeline/tests/fixtures/euskalmet/`).

- **Autenticación:** `Authorization: Bearer <JWT>`, RS256 con la clave privada del proyecto. Claims: `aud` `met01.apikey`, `iss` `od00`, `version` `1.0.0`, `iat`, `exp` (+1 h) y `loginId` (la huella de la clave, en lugar del email). Sin token: 403 `NULL_JWT_BEARER`. **Sin User-Agent propio** (como KulturKlik).
- **Especificaciones (Swagger):** `https://opendata.euskadi.eus/contenidos/recurso_tecnico/data_api_meteo/es_def/adjuntos/<nombre>.json` (`weather_region_zone_location`, `stations_station`, `stations_readings`…).
- **Lugar:** `/euskalmet/weather/regions/basque_country/zones/great_bilbao/locations/bilbao`. De ahí cuelgan las tres consultas que usamos (`Y/M/D` es el día de emisión):
  - **Diaria** `…/forecast/at/Y/M/D/for/AAAAMMDD`: `temperatureRange{min,max}` y `forecastText{SPANISH,BASQUE}`. **Hay texto en euskera**, de la propia Euskalmet. Existe para hoy y los dos días siguientes; el cuarto da 404. Si la de hoy aún no está, se usa la emitida ayer.
  - **Tendencia** `…/forecast/trends/at/Y/M/D/for/today`: `trendsByDate.set[]`, **7 días** (hoy y seis más), sin ordenar, con `date` en medianoche UTC (`2026-12-15T23:00:00Z` es el 16 en Bilbao), `weather` (símbolo) y `temperatureRange`. Sin texto.
  - **Por horas** `…/forecast/trends/measures/at/Y/M/D/for/AAAAMMDD`: `trends.set[]`, 24 horas sin ordenar: `range` («LocalTime:[13:00:00:000..13:59:59:999]»), `temperature`, `precipitation` (mm), `windspeed` (m/s), `winddirection.cardinalpoint` (16 rumbos en inglés: `SOUTH_WEST`…) y `symbolSet.weather`.
- **Símbolos:** `id` («00», «01», «12»…), `nameByLang` y una URL de icono que acaba en `d` o `n`. **No hay tabla pública de los ids**, así que el cielo se deduce del nombre en castellano («Despejado», «Poco nuboso», «Chubascos débiles», «Lluvia fuerte»…) con un juego propio de 11 cielos más `desconocido`. Los iconos de Euskalmet no se enlazan ni se copian.
- **Estación de Deusto (C039)**, la meteorológica de Bilbao en la lista pública `https://www.euskalmet.euskadi.eus/vamet/stations/stationList/webmet00-stationList.json` (la otra, Zorrotza, C03A, está en el borde de la ría). `/euskalmet/stations` da solo ids; `/stations/C039/current`, solo metadatos (sensor de temperatura R0GB). **Las lecturas de hoy dan 404** (`readings/aggregated/byDay/…/C039/…` y `readings/forStation/C039/R0GB/…/temperature/at/…/12` y `/13`), así que **el «ahora» es la previsión de la hora en curso** (`origen: prevision`). Pendiente en §8.
- **Peticiones por pasada:** 5 por la mañana (diaria de hoy, +1 y +2, tendencia y horas de hoy) y 6 desde las 12:00 (horas de mañana); 7 si la diaria de hoy aún no está. Límite duro de 8; cada ruta una sola vez y, tras un fallo de red, ninguna más.
- **Codificación:** ISO-8859-1 aunque no lo dice; `decode()` prueba UTF-8 y, si falla, latin-1.
- **Licencia:** CC BY 4.0. Se cita «Euskalmet, Agencia Vasca de Meteorología (Gobierno Vasco)» con enlace a `https://www.euskalmet.euskadi.eus/`, sin logotipos.

---

## 3. Calidad de los datos: qué viene y cómo normalizarlo

Este apartado describe el **XML municipal**, que es el que más normalización necesita. Lo específico de KulturKlik está en §2.2.

### 3.1 Campos del XML

Cada `<evento>` trae: `tipo, titulo, direccion, lugar, organiza, fechaDesde, fechaHasta, hora, programa, id, observaciones, info, leyenda/tipo, leyenda/idioma, parametros, distritos/distrito*`.

| Campo | Situación real | Regla de normalización |
|---|---|---|
| `id` | Único, pero **distinto en ES y EU** para el mismo evento | El id canónico es el de ES. Se guarda `id_eu` aparte |
| `tipo` | 7 valores en ES y sus equivalentes en EU (tabla 3.4) | Se mapea a un `categoria` estable (slug). Un valor desconocido se convierte en `otros` y se registra un aviso en el log |
| `titulo` | Mezcla euskera y castellano. El XML **pierde los saltos de línea**: `"Kafe Antzokia.Kontzertua"`, `"ChristmasTribute"` | Ver 3.3 |
| `fechaDesde/Hasta` | **Dos formatos en ES:** `DD-MM-AAAA` y `AAAA-MM-DD HH:MM:SS`. En EU vienen `AAAA-MM-DD` o **corruptas** (`2-01-6--20`) | Las fechas se toman **siempre del feed ES**. Se normalizan a `AAAA-MM-DD`, ignorando la hora de los timestamps (es la hora de alta en el gestor, no la del evento) |
| `hora` | Texto libre: `21:00`, `20:00/19:00`, `11:00-13:00`, `Día 10, 20:30. Día 11, 19:30/20:30`, `17:00. Larunbatetan / Sábados: 11:30`. Vacía en 8 de 29 | Se conserva `hora_texto` para mostrarlo tal cual. Se extraen `hora_inicio` (el primer `HH:MM`) y `hora_fin` (si hay un rango `HH:MM-HH:MM`). Con el patrón `Día N, HH:MM`, `horas_dia` da las horas de cada día |
| `lugar` / `direccion` | La dirección postal solo viene a veces. Otras veces repite el nombre del lugar, y 4 eventos no traen ninguno de los dos | Solo se considera dirección si contiene algún número (portal o CP); si no, se trata como si no hubiera dirección, y así se descarta la que solo repite el nombre del lugar. No se compara con el lugar: una dirección con número se conserva aunque coincida con él, porque sirve para ubicarlo (caso real: «Alameda Mazarredo, 33»). Ambos campos pueden ser `null` |
| `distritos` | Vacío en 14 de 29. A veces dice «Bilbao» | El valor «Bilbao» o vacío se convierte en `null`. Si hay coordenadas y `data/lugares.json` aporta distrito, se usa ese |
| `leyenda/tipo` | «Evento de pago» / «Evento gratuito» (EU: «Saio ordaindua» / …) | `gratuito: true/false/null` |
| `leyenda/idioma` | Castellano / Euskera / Bilingüe | `idioma: "es" / "eu" / "bilingue" / null` |
| `observaciones` | En el XML llegan **sin HTML**: los párrafos van pegados («10:00.Euskarazko») y se pierden los enlaces | Ver 3.5 |
| `info` | HTML con las comillas escapadas (`href=\"…\"`): `<p>`, `<ul>`, `<a>`, `&nbsp;`, párrafos vacíos y **URLs rotas** como `https://www.bilbao.eushttp://www.bilbao.net/...` | Ver 3.5 |
| `organiza` | Solo en 2 eventos | Texto o `null` |
| `programa` | Solo en 1 evento (un PDF) | `programa_url` o `null` |
| `parametros` | Siempre trae la URL de la ficha oficial | Se guarda como `ficha_url.es` y `ficha_url.eu` |

El XML **no trae imágenes, precios concretos ni coordenadas**. Los eventos que vienen de KulturKlik sí traen precio, entradas e imágenes (§2.2). Para los que solo vienen del XML, el atractivo visual se apoya en el diseño: color e icono por categoría, tipografía y jerarquía.

### 3.2 Emparejar los eventos ES y EU

- Los dos feeds traen los eventos **en el mismo orden** y con el mismo número de elementos, pero con ids distintos.
- **Estrategia:** emparejar por posición y **validar** cada pareja: `hora` igual y, cuando la fecha EU sea parseable, la misma fecha.
- Si el número de eventos no coincide o la validación falla, se usa un emparejamiento de respaldo por `(hora, fechas ES ≈ EU, lugar normalizado)`.
- Si un evento no encuentra pareja, sus textos EU se rellenan con los ES y se marca `eu_fallback: true`, que solo se usa en el log.
- Si el feed EU entero falla, **se publica igualmente** con los textos ES y se emite un aviso.

### 3.3 Limpieza de títulos

1. **Opcional:** si el JSON del mismo idioma está disponible y contiene el mismo `id`, se usa su título, sustituyendo `\r\n` por un espacio, para recuperar los espacios perdidos (`ChristmasTribute`, `Ikasleaketa`). Solo se usa si su texto, sin espacios, es idéntico al del XML.
2. Se inserta un espacio cuando un signo `.` `!` `?` va pegado a una letra mayúscula (`Antzokia.Kontzertua` → `Antzokia. Kontzertua`). No se aplica a `”`, porque el feed lo usa también como comilla de apertura (`”Uhinak”`).
3. Las barras con espacio a un solo lado se normalizan a ` / ` (`Antzerkia /Teatro`). Las barras sin espacios se respetan (`nacidas/os`).
4. Se colapsan los espacios repetidos y se recortan los extremos.
5. Si el título empieza por el nombre del lugar seguido de un punto (`"Kafe Antzokia. Kontzertua…"`), se quita ese prefijo, salvo que el título se quedara vacío.
6. **No se intenta separar** el bilingüismo «euskera / castellano» dentro del título ES. El feed EU ya aporta el título en euskera.

### 3.4 Categorías

| slug | ES (feed municipal) | EU (feed municipal) | Tipos de KulturKlik |
|---|---|---|---|
| `musica` | Música | Musika | 1 Concierto |
| `teatro-danza` | Teatro y Danza | Antzerkia eta Dantza | 2 Teatro, 4 Danza |
| `cine` | Cine | Zinema | 9 Cine y audiovisuales |
| `exposiciones` | Exposiciones | Erakusketak | 3 Exposición |
| `infantiles` | Infantiles | Haurrentzako Ekitaldiak | 14 Actividad infantil |
| `festival` | — | — | 13 Festival, y las entradas paraguas («Programa …» sin lugar) |
| `fiestas` | — | — | 16 Fiestas |
| `cursos-talleres` | Cursos, Becas, Talleres | Ikastaroak, Bekak, Tailerrak | 11 Formación |
| `conferencias` | Jornada, Conferencia, Congreso | Jardunaldia, Hitzaldia eta Kongresua | 5 Presentación, 6 Conferencia, 10 Eventos/jornadas |
| `bertsolarismo` | — | — | 7 Bertsolarismo |
| `programas` | Programas | Programak | — |
| `otros` | (cualquier otro valor) | — | 8 Feria, 12 Concurso, 15 Otro |

El mapeo de KulturKlik está en `normalize.KK_TYPE_CATEGORY`. Cada categoría tiene un color y un icono propios, definidos en el frontend, que pasan el contraste AA en modo claro y en modo oscuro. `test_categories.py` comprueba que cada categoría del pipeline tiene chip, color, icono y textos.

### 3.5 Descripciones (HTML)

**Observaciones del XML.** El XML las trae sin etiquetas y el JSON las trae en HTML, pero con el error de «arrastre» (un evento sin descripción hereda la del anterior). Regla:

- Si el texto del JSON, sin etiquetas ni espacios, es **idéntico** al texto del XML, se usa el HTML del JSON.
- Si no, el texto del XML se divide en párrafos por las frases pegadas.
- Si el XML no trae observaciones, no hay observaciones, aunque el JSON traiga algo. Así el arrastre no puede colarse.

La descripción municipal es: observaciones + `info`. La de KulturKlik es `descriptionEs/Eu`.

Todo el HTML se limpia **en el pipeline** con la librería estándar de Python (`html.parser`):

- **Lista de etiquetas permitidas:** `p, ul, ol, li, br, strong, em, a[href]`. `span.negrita` se convierte en `strong`. Cualquier otra etiqueta se quita y se conserva su texto. Los iframes de YouTube se convierten en un enlace.
- **Enlaces:**
  - Solo se admiten los esquemas `http`, `https`, `tel` y `mailto`.
  - Las URLs rotas `https://www.bilbao.eushttp://…` se reparan: se toma la última URL que contengan.
  - Todos los enlaces llevan `target="_blank" rel="noopener noreferrer"`.
- Se quitan los párrafos vacíos y los `&nbsp;` sueltos, y se decodifican las entidades.
- El texto suelto fuera de párrafos o listas se envuelve en `<p>`.
- Se extraen las listas `enlaces` (url y texto, **por idioma**, porque las URLs cambian: `idioma=c` / `idioma=e`) y `telefonos[]` (patrones españoles: `94 401 00 10`, `944204354`, `010`) para mostrar botones de acción.

### 3.6 Duplicados y eventos permanentes

- **Deduplicación:** se considera duplicado el mismo título normalizado con el mismo lugar y las mismas fechas. Se conserva el primero.
- **Permanente:** un evento es `permanente: true` si `fin - inicio > 30 días`. Estos eventos se muestran en **«Siempre disponible / Beti eskura»** y **no** en Hoy, Mañana o Fin de semana, aunque sí se pueden filtrar y aparecen en el mapa si se activan.
- **Terminados:** el pipeline descarta los eventos con `fin < hoy`, y el cliente también los oculta.

---

## 4. Arquitectura

Diagrama de conjunto: [docs/arquitectura.md](docs/arquitectura.md).

```
Mac siempre encendido (launchd: scripts/programar-macos.sh → scripts/actualizar.sh)
  └─ descarga XML ES + XML EU + JSON ES/EU de www.bilbao.eus (403 a la nube)
       → data/ayuntamiento/ en bruto + descarga.json → commit y push a main
     (y la cola de lugares, cada hora)
GitHub Actions «Publicar» (cada hora, minuto 20 UTC, y en cada push a main)
  └─ tests
     → pipeline Python (solo librería estándar), build_data.py --ayuntamiento data/ayuntamiento --offline
       descarga KulturKlik (API, de hoy a 30 días) + capa Eventos de GeoBilbao (solo para ubicar)
       + los ficheros municipales, si descarga.json tiene 7 días o menos
       → normaliza → empareja ES/EU → fusiona XML y KulturKlik
       → ubica (correcciones a mano → lugares.json → caché), «varios lugares», lugar deducido y GeoBilbao → valida
       → escribe site/data/eventos/<id>.json (fichas) + site/data/agenda.json (índice), sin versionar
       (si no puede: vuelve a escribir la agenda publicada, con sus fichas)
     → el tiempo (Euskalmet) → despliega site/ en GitHub Pages
Navegador
  └─ site/ estático (HTML + CSS + JS vanilla, módulos ES, sin paso de build)
       lee data/agenda.json → filtra y pinta → Leaflet para el mapa; cada ficha, al abrirla
```

**Fusión** (`build_data.merge_sources`):

- Cada evento del XML se compara con los de KulturKlik. Primero se empareja por fecha, hora y lugar, y después por el parecido del título. Los umbrales y casos están en §12, 11-12-2026, paso 2. La hora se compara **el mismo día**: para cada día del evento de KulturKlik, con las horas de ese día en `horas_dia` de cada lado. Si un lado tiene `horas_dia` pero no ese día, no aporta horas; `hora_texto` solo se usa cuando `horas_dia` es `null` (§12, 19-12-2026).
- **Si empareja**, gana KulturKlik: el evento recibe la `ficha_url` municipal y, si le faltan, la dirección, el lugar y el distrito del XML. El evento del XML deja de publicarse.
- Un evento agrupado del XML puede emparejar con varios de KulturKlik.
- **Si no empareja**, el evento del XML se publica tal cual, con `fuente: "ayuntamiento"`.
- El log lista los emparejados (los débiles, con ⚠️) y los no emparejados.

### 4.1 Estructura del repositorio

```
/
├─ AGENTS.md  CLAUDE.md  SPECS.md  README.md  LICENSE
├─ docs/captura.png          # captura del README
├─ docs/arquitectura.md     # diagrama de arquitectura (Mermaid); se actualiza en el mismo PR que la cambie
├─ docs/informes/            # informes de fuentes (p. ej. lugares-interes-turistico.md); no se publican
├─ pipeline/
│   ├─ build_data.py         # CLI: descarga, fusión, ubicación, validación y escritura
│   ├─ sources.py            # lectura de URL o fichero, parseo del XML y del JSON municipal
│   ├─ kulturklik.py         # descarga y normalización de KulturKlik
│   ├─ normalize.py          # fechas, horas, títulos, HTML, categorías, desfiles y rutas
│   ├─ match.py              # emparejamiento ES/EU y XML ↔ KulturKlik
│   ├─ geocode.py            # lugares.json → caché → Nominatim; lugar deducido
│   ├─ corrections.py        # lee y valida data/correcciones.json (lugar corregido a mano por evento)
│   ├─ geobilbao.py          # capa Eventos de GeoBilbao: lugar y hora de eventos de KulturKlik sin lugar
│   ├─ health.py             # comprueba que la web publicada tiene los datos de hoy (workflow «Comprobar datos publicados»)
│   ├─ euskalmet.py          # cliente de Euskalmet: clave PEM, JWT RS256 sin dependencias, peticiones contadas
│   ├─ tiempo.py             # CLI: Euskalmet → site/data/tiempo.json (en «Publicar»; nunca tumba la publicación)
│   ├─ tools/
│   │   ├─ clasificar_geobilbao.py  # clasificación de la capa Eventos; no la usa el pipeline (base de «En la calle»)
│   │   ├─ importar_anillo_verde.py # importa el Anillo Verde a site/planes/planes.json; a mano y una vez
│   │   ├─ importar_imprescindibles.py # importa los lugares de «Planes» (RDF + selección curada) a site/planes/imprescindibles.json; --solo para unas fichas
│   │   ├─ editar_imprescindibles.py   # formulario local (127.0.0.1:8765) para editar data/imprescindibles.json, buscar QID, validar e importar
│   │   ├─ cola_lugares.py            # cola de lugares: incidencias «Nuevo lugar» → data/imprescindibles.json (desde actualizar.sh)
│   │   ├─ descargar_ayuntamiento.py  # el Mac: XML y JSON municipales en bruto → data/ayuntamiento/ (desde actualizar.sh)
│   │   ├─ enlaces_mapas.py           # del enlace de compartir de Google Maps, Apple Maps u OSM al punto
│   │   ├─ osm_lugar.py               # completa un lugar con Nominatim: dirección, web, horario, QID
│   │   ├─ subir_version.py          # sube VERSION de sw.js y todos los ?v= de site/ de una vez; --comprobar, --simular
│   │   └─ wikimedia.py               # fichas ampliadas: Wikidata, Wikipedia y Commons (lo usa importar_imprescindibles.py --wikimedia)
│   └─ tests/
│       ├─ fixtures/         # muestras reales, byte a byte (kulturklik/ y geobilbao/ incluidas); anillo_verde/ son GPX sintéticos
│       └─ test_*.py         # unittest
├─ data/
│   ├─ lugares.json          # curado: alias → nombre, coords, distrito y origen (osm, geobilbao, usuario)
│   ├─ correcciones.json     # curado: lugar corregido a mano por id de evento (o null para quitarlo), §4.5
│   ├─ imprescindibles.json  # curado: lugares de «Planes» (Imprescindibles del RDF y lugares propios de la cola: nombres ES/EU, categoría, dirección, OSM, QID, nota)
│   ├─ geocache.json         # caché automática de Nominatim (se versiona; en Actions solo se lee)
│   ├─ ayuntamiento/         # lo que sube el Mac: agenda_es.xml, agenda_eu.xml, eventos_es.json, eventos_eu.json (byte a byte) y descarga.json
│   └─ osmcache.json         # caché de Nominatim de la cola de lugares (solo en el Mac; no se versiona)
├─ scripts/
│   ├─ actualizar.sh         # descarga el XML municipal en bruto, procesa la cola de lugares, commit y push
│   ├─ actualizar.command    # doble clic en macOS
│   ├─ procesar-cola.command # doble clic: procesa ya la cola de lugares (actualizar.sh --solo-cola)
│   └─ programar-macos.sh    # instala, prueba o quita las tareas de launchd (agenda y cola de lugares)
├─ site/                     # lo que se publica en GitHub Pages
│   ├─ index.html  manifest.webmanifest  sw.js
│   ├─ css/  js/  i18n/es.json  i18n/eu.json  icons/  fonts/
│   ├─ vendor/leaflet/       # Leaflet 1.9.4 copiado en local, sin CDN
│   ├─ planes/planes.json    # pestaña «Planes»; lo escribe importar_anillo_verde.py (se versiona, va en la caché de la app)
│   ├─ planes/imprescindibles.json # pestaña «Planes»: Imprescindibles y «Comer y beber»; lo escribe importar_imprescindibles.py (sin ?v=, network-first)
│   ├─ planes/fichas/<id>.json # fichas ampliadas de los lugares con QID (--wikimedia); se piden al abrir la ficha
│   ├─ planes/fotos/<id>-<hash>.jpg # fotos de Commons copiadas (miniatura de 960 px, sin recodificar); hash corto del contenido
│   └─ data/                 # agenda.json, eventos/<id>.json y tiempo.json: los genera «Publicar» cada hora y **no se versionan** (.gitignore)
├─ .github/CODEOWNERS       # `* @DeBilbao`: todo PR pide la revisión de DeBilbao
├─ .github/ISSUE_TEMPLATE/nuevo-lugar.yml # formulario «Nuevo lugar» de la cola de lugares (docs/cola-lugares.md)
└─ .github/workflows/
    ├─ update.yml            # «Publicar»: tests, la agenda, el tiempo y despliegue en cada push a main y cada hora
    ├─ tests.yml             # «Tests»: tests del pipeline en cada PR
    └─ salud.yml             # «Comprobar datos publicados»: dos veces al día, avisa si la web está desfasada
```

### 4.2 CLI del pipeline

```
python3 pipeline/build_data.py \
  [--es <url|fichero>] [--eu <url|fichero>] [--json <url|fichero>] [--json-eu <url|fichero>] \
  [--ayuntamiento data/ayuntamiento] [--respaldo https://agendabotxera.eus/data/agenda.json] \
  [--kulturklik api|<directorio>|''] [--geobilbao <url|fichero>|''] \
  [--lugares data/lugares.json] [--geocache data/geocache.json] [--correcciones data/correcciones.json] \
  --out site/data/agenda.json [--offline] [--today AAAA-MM-DD]
```

- Sin argumentos de fuente, usa las URLs reales de los cuatro feeds municipales y el API de KulturKlik. Con `--json ''` o `--json-eu ''` se omite esa fuente.
- `--kulturklik`:
  - `api` (por defecto) descarga el API;
  - un directorio lee las páginas en bruto (`kulturklik-AAAA-MM-pN.json`);
  - `''` omite KulturKlik.
- `--geobilbao`: la capa Eventos de GeoBilbao (§2.4). Por defecto, el WFS; un fichero lee una descarga guardada; `''` omite el paso. Solo se usa si hay KulturKlik.
- `--correcciones`: correcciones a mano por evento (§4.5). Si el fichero no existe, no se aplica ninguna; si no es válido, el build falla.
- `--ayuntamiento`: carpeta con los cuatro ficheros municipales en bruto y `descarga.json` (`data/ayuntamiento/`); sustituye a `--es`, `--eu`, `--json` y `--json-eu`. Solo se usan si la descarga tiene **7 días o menos** (en Europe/Madrid); si no, o si falta `descarga.json`, aviso y solo KulturKlik. `fecha_ayuntamiento` es el día de la descarga. Con esta opción no se reutiliza la publicación anterior (§4.3): el respaldo son los propios ficheros.
- `--respaldo`: URL del `agenda.json` publicado. Si la agenda no se puede generar por cualquier motivo, se descargan ese índice y todas sus fichas (con `?t=`, sin la caché de Pages), se validan y se escriben en `--out`, con un `::warning::` y código 0. Si falta algo, `::error::`, código 1 y no se escribe nada.
- `--offline` no hace peticiones de geocodificación: usa solo `lugares.json` y la caché. «Publicar» lo usa siempre: las direcciones nuevas se quedan sin coordenadas hasta que se añadan a `lugares.json` o a la caché, y el log las lista.
- `--today` fija la fecha de referencia para los tests. Por defecto se usa la fecha de hoy en **Europe/Madrid**.
- Antes de parsear se recortan los espacios y saltos iniciales: un feed llegó con líneas en blanco antes de `<?xml`. El parseo tolera errores.

### 4.3 Salvaguardas

- **Si falla KulturKlik** (cualquier página), no se genera nada y se sale con código 1. En «Publicar», con `--respaldo`, se vuelve a escribir la agenda publicada con sus fichas y se despliega con ella; si tampoco se puede leer, el job falla y Pages sigue sirviendo el despliegue anterior. Nunca se despliega una web sin agenda.
- **Si el Mac no sube el XML municipal** (apagado, sin red o el feed caído), «Publicar» sigue usando los ficheros de `data/ayuntamiento/` mientras `descarga.json` tenga 7 días o menos, sin los eventos ya terminados; después, solo KulturKlik. `fecha_ayuntamiento` es el día de la descarga. En el Mac, si el XML ES no se descarga, no se interpreta o trae 0 eventos, `descargar_ayuntamiento.py` no toca nada; si falla el XML EU o un JSON, borra el anterior para no emparejar ficheros de días distintos. `actualizar.sh` vuelve a intentarlo en la siguiente pasada si `descarga.json` no es de hoy.
- **Si falla el XML ES sin `--ayuntamiento`** (a mano, con las URL), o trae 0 eventos, se publica igualmente:
  - con KulturKlik y con los eventos municipales de la última publicación que siguen vigentes, si esa publicación tiene 7 días o menos;
  - si no, solo con KulturKlik.

  Los eventos de KulturKlik conservan la ficha, el lugar y el distrito que les había añadido el XML. La raíz guarda la fecha de esos datos municipales en `fecha_ayuntamiento`.
- **Si fallan el XML EU, el JSON o GeoBilbao**, se publica con aviso. Sin GeoBilbao, los eventos que habría ubicado se quedan sin ubicación.
- **Validación** antes de escribir: categorías conocidas, fechas `AAAA-MM-DD`, campos del modelo (§4.4).
- **Peticiones:** cada feed o página se pide una sola vez por ejecución, con timeout y hasta 2 reintentos con espera.
- **Log de cada ejecución:** número de eventos, emparejados y no emparejados, lugares sin coordenadas, lugares deducidos, eventos ubicados, de varios lugares o ambiguos con GeoBilbao, eventos de varios lugares, categorías desconocidas y avisos. En «Publicar» va al resumen del job; el de la descarga del Mac, a `~/Library/Logs/agenda-botxera.log`.
- **Tests:** `actualizar.sh` los pasa antes de descargar, y «Publicar» antes de generar y desplegar.

### 4.4 Modelo de datos (`site/data/agenda.json` + `site/data/eventos/<id>.json`)

La salida (formato **versión 2**) se parte en dos:

- **`agenda.json` es el índice:** la raíz y, por evento, todo salvo los campos de la ficha. Es lo que usan la lista, los filtros, el mapa y la búsqueda.
- **`eventos/<id>.json` es la ficha** de cada evento: `id` + `descripcion_html`, `enlaces`, `telefonos`, `programa_url`, `ficha_url`, `web_url`, `entradas_url` e `imagenes`. La web la pide al abrir el detalle.

El pipeline escribe primero las fichas, después el índice, y al final borra las fichas que sobran (`build_data.write_agenda`). `build_data.load_agenda` reconstruye el modelo completo.

```jsonc
// agenda.json (índice)
{
  "version": 2,
  "generado": "2026-12-12T13:30:32+01:00",
  "fecha_feed": "2026-12-12",           // fecha de la publicación
  "fecha_ayuntamiento": "2026-12-12",   // día de la descarga del XML municipal usado (descarga.json, §4.3), o null
  "fuente":  { "nombre": "Ayuntamiento de Bilbao — Open Data", "url": "…", "licencia": "CC BY 3.0 ES" },  // del formato 1; el frontend no la lee
  "fuentes": [
    { "nombre": "Kulturklik — Gobierno Vasco", "url": "https://opendata.euskadi.eus/api-culture/?api=culture_events", "licencia": "CC BY 4.0" },
    { "nombre": "Ayuntamiento de Bilbao — Open Data", "url": "https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural", "licencia": "CC BY 3.0 ES" }
  ],
  "eventos": [{
    "id": "1279251721325",              // id de KulturKlik o id ES del XML
    "id_eu": "1279251721850",           // solo XML; o null
    "fuente": "kulturklik",             // kulturklik | ayuntamiento
    "categoria": "musica",              // §3.4
    "titulo":    { "es": "…", "eu": "…" },
    "lugar":     { "es": "Santana 27", "eu": "Santana 27" },                // o null
    "direccion": { "es": "Calle Telleria 27 48004 Bilbao", "eu": "…" },     // o null
    "distrito": null,
    "coords": [43.2563, -2.9100],       // o null; nunca las del municipio
    "varios_lugares": false,            // festival, desfile o programa sin lugar único
    "lugar_deducido": false,            // el lugar sale del título o la descripción, o de GeoBilbao
    "inicio": "2026-12-10",
    "fin": "2026-12-10",
    "permanente": false,
    "hora_texto": "21:00",              // o null
    "hora_texto_eu": null,              // horario en euskera de KulturKlik, si difiere de hora_texto; o null
    "hora_inicio": "21:00",             // o null
    "hora_fin": null,
    "horas_dia": null,                  // o {"2026-12-10": ["20:30"], "2026-12-11": ["19:30", "20:30"]}
    "gratuito": false,                  // o null
    "idioma": "es",                     // es | eu | bilingue | null
    "organiza": { "es": "…", "eu": "…" },  // o null; en el índice porque se busca en él
    "estado": null,                     // aplazado | cancelado | agotado | null
    "precio": { "es": "10 / 12 €", "eu": "10 / 12 €" }   // o null; texto tal cual
  }]
}

// eventos/<id>.json (ficha)
{
  "id": "1279251721325",
  "descripcion_html": { "es": "<p>…</p>", "eu": "<p>…</p>" },   // o null; ya saneado
  "enlaces": { "es": [{ "url": "https://…", "texto": "…" }], "eu": [ … ] },
  "telefonos": ["944010010"],
  "programa_url": null,
  "ficha_url":    { "es": "https://www.bilbao.eus/…", "eu": "…" },  // o null; ficha municipal
  "web_url":      { "es": "https://…", "eu": "…" },                 // o null; página del evento en la web de origen
  "entradas_url": { "es": "https://…", "eu": "…" },                 // o null; compra de entradas
  "imagenes": ["https://opendata.euskadi.eus/…"]                     // solo de ese dominio; o []
}
```

Los eventos municipales llevan `estado`, `precio`, `web_url`, `entradas_url` y `hora_texto_eu` a `null` e `imagenes` a `[]`. El cliente también acepta el formato 1 (todo en `agenda.json`), por si hay uno guardado sin conexión, y una agenda publicada antes de `hora_texto_eu` (sin el campo) se sigue mostrando con `hora_texto` en castellano.

#### `site/planes/planes.json` (pestaña «Planes», fase 8)

No lo genera el pipeline: lo escribe `pipeline/tools/importar_anillo_verde.py`, que se ejecuta a mano. No está en `site/data/` porque no se regenera cada día.

```jsonc
{
  "generado": "2026-12-13T19:08:13+01:00",
  "planes": [{
    "id": "anillo-verde-etapa-1",          // anillo-verde | anillo-verde-etapa-1 | anillo-verde-etapa-2
    "tipo": "paseo",                       // hoy solo «paseo»; los chips de la pestaña salen de aquí
    "titulo": { "es": "Anillo Verde de Bilbao — Etapa 1", "eu": "Bilboko Inguruko Berdegunea — 1. etapa" },
    "descripcion": { "es": "…", "eu": "…" },   // texto plano (párrafos separados por línea en blanco)
    "circular": false,
    "distancia_km": 15.5,                  // 1 decimal, con todos los puntos del GPX
    "desnivel_m": 700,                     // positivo, suavizado (histéresis de 5 m), redondeado a 10 m
    "altitud_min_m": 3, "altitud_max_m": 382,
    "salida":  { "nombre": { "es": "Puente Euskalduna (Deustu)", "eu": "Euskalduna zubia (Deustu)" }, "coords": [43.26782, -2.94944] },
    "llegada": { "nombre": { "es": "Bolueta", "eu": "Bolueta" }, "coords": [43.24639, -2.90958] },   // null si es circular
    "trazado": [[43.26782, -2.94944], …],  // simplificado (Douglas-Peucker, 5 m), 5 decimales
    "gpx_url": "https://www.bilbao.eus/anilloverde/gran_recorrido/gr228_etapa1.gpx",   // fichero oficial
    "fuente_url": "https://datos.gob.es/es/catalogo/l01480209-anillo-verde-de-bilbao-etapa-1",
    "fuente": "Ayuntamiento de Bilbao — Open Data",
    "licencia": "CC BY 3.0 ES",
    "actualizado_fuente": "2020-11-24"     // dct:modified de la ficha
  }]
}
```

Un plan cuyo `id` es prefijo de otros (`anillo-verde` → `anillo-verde-etapa-*`) se compone de ellos: el mapa dibuja solo las etapas y, al resaltar el completo, resalta las dos. No hay duración: depende demasiado de quien camina.

#### `site/planes/imprescindibles.json` (pestaña «Planes», fase 8)

Lo escribe `pipeline/tools/importar_imprescindibles.py` (a mano, desde el editor local o desde la cola de lugares) a partir de la selección curada `data/imprescindibles.json`: las entradas con `rdf` salen del RDF de «Lugares de interés turístico»; las que no lo tienen (**lugares propios**, de la cola) traen sus coordenadas. El cliente lo junta con `planes.json`: son planes de un solo punto, sin `trazado` ni `salida`. **No lleva `?v=`** y el service worker lo pide a la red primero (como `agenda.json`), así que un lugar nuevo sale sin subir `VERSION`.

```jsonc
{
  "generado": "2026-12-13T23:34:36+01:00",
  "planes": [{
    "id": "catedral-santiago",
    "tipo": "imprescindible",
    "categoria": "iglesia",                // museo | iglesia | arquitectura (curada a mano; el tipo del RDF no es fiable)
    "titulo": { "es": "Catedral de Santiago", "eu": "Santiago Katedrala" },   // escritos a mano
    "direccion": "Plazuela de Santiago, 1", // escrita a mano, en castellano
    "coords": [43.25742, -2.92392],
    "coords_origen": "rdf-ed50",           // o «lugares.json:<id>» si el lugar está allí (verificado)
    "fuente": "Ayuntamiento de Bilbao — Open Data",
    "fuente_url": "https://datos.gob.es/es/catalogo/l01480209-lugares-de-interes-turistico",
    "licencia": "CC BY 3.0 ES",
    "actualizado_fuente": "2024-03-17",    // «modified» de la ficha en datos.gob.es
    "ficha": true,                         // solo si hay planes/fichas/<id>.json (con --wikimedia)
    "nota": { "es": "…", "eu": "…" }       // opcional, en cualquier lugar: «Por qué ir» (texto plano, ≤ 400; sin eu, se ve la es)
  }, {
    "id": "mugi",                          // lugar propio (sin rdf): de la cola de lugares
    "tipo": "comer",                       // imprescindible (museo | iglesia | arquitectura) | comer (bar | restaurante | copas)
    "categoria": "bar",
    "titulo": { "es": "Mugi", "eu": "Mugi" },  // en data/, el eu puede ser {"texto", "_revisar": true}; aquí, texto
    "direccion": "Calle Licenciado Poza, 55",  // de OSM (o pista de Apple)
    "direccion_origen": "osm",             // osm | osm-portal-cercano (número del portal a ≤ 25 m, misma calle) | enlace-mapa
    "coords": [43.26229, -2.94265],
    "coords_origen": "osm:node/4757596022",    // o «usuario:enlace-mapa» (el punto del enlace, confirmado por DeBilbao)
    "fuente": "Selección de Agenda Botxera",   // sin fuente_url ni licencia
    "osm": "node/4757596022",              // si los datos salen de OSM: la ficha cita OSM (ODbL)
    "web": "https://barmugi.com/",         // el enlace que pegue DeBilbao (manda) o website de OSM (solo https); manda sobre P856
    "horario": "Mo-Su 08:00-24:00",        // opening_hours de OSM, solo en formato simple (días y horas)
    "telefono": "+34 944 413 016",         // phone o contact:phone de OSM, solo españoles; en la ficha, enlace tel:
    "cocina": ["pintxos", "basque"],       // cuisine de OSM, solo los valores de osm_lugar.CUISINES (texto en plan.cuisine.<valor>)
    "terraza": true,                       // outdoor_seating=yes
    "accesible": "si",                     // wheelchair=yes → si; limited → parcial
    "nota": { "es": "…" },
    "fotos_propias": [{                    // fotos de DeBilbao (también en los del RDF); manda sobre la de Commons
      "src": "planes/fotos/mugi-e931d4b0.jpg", "ancho": 960, "alto": 1280,
      "autor": "Agenda Botxera", "licencia": "CC BY 4.0",
      "licencia_url": "https://creativecommons.org/licenses/by/4.0/deed.es"
    }]
  }]
}
```

Sin `--wikimedia`, el importador no toca las fichas ni las fotos y pone `"ficha": true` donde ya existe la ficha con el mismo QID. Con `--wikimedia --solo <id,…>`, solo pide y escribe las fichas de esos lugares; las demás no se tocan.

En `data/imprescindibles.json`, un lugar propio lleva además `osm_distancia_m`, `qid` (de la etiqueta `wikidata` de OSM o de un enlace de Wikidata o Wikipedia de la incidencia, **nunca por búsqueda de nombre**), `nota_eu` y `fuente_incidencia` (número de la incidencia). Los del RDF pueden llevar `web` y `fotos_propias` (los cambia la cola); cada foto propia lleva su `autor` y su `licencia`, y el índice añade `licencia_url` (la `licencia` del lugar es la de los datos del Ayuntamiento). `write_wikimedia` no borra nunca las fotos propias.

#### Cola de lugares (`pipeline/tools/cola_lugares.py`)

DeBilbao apunta un lugar desde el móvil con una incidencia de GitHub (formulario `.github/ISSUE_TEMPLATE/nuevo-lugar.yml`, etiqueta `lugar-nuevo`; uso en `docs/cola-lugares.md`) y el Mac la procesa (§4.6):

1. **Cola:** una petición sin token a la API de GitHub (`issues?labels=lugar-nuevo&state=open`). Solo cuentan las incidencias cuyo autor tiene un id de `AUTHOR_IDS` (33664199, DeBilbao: por **id numérico**, no por login) y `author_association` **OWNER**; la etiqueta solo filtra la consulta, porque el formulario se la pone a cualquiera. Las ajenas se ignoran sin tocarlas (ni se cierran ni se comentan) y salen en el registro con su número. **Nunca se leen los comentarios**: solo el cuerpo, que se parsea en Python (secciones `### …`), con límites de longitud; nunca pasa por la shell. Como mucho **10 lugares por pasada** (los más antiguos); el resto espera a la siguiente. Sin token: la cola está en este mismo repositorio.
2. **Punto:** hosts permitidos `maps.app.goo.gl`, `goo.gl`, `www.google.com`/`google.es` (`/maps`), `maps.apple`, `maps.apple.com` y `www.openstreetmap.org`. Los enlaces cortos se siguen leyendo solo `Location` (máximo 5 saltos, siempre en esos hosts; la página de consentimiento de Google no se pide, se toma su `continue`). Orden: `!3d!4d` (pin) > `q`/`ll`/`coordinate` > `@lat,lon` (centro). En OSM, `mlat/mlon` o el objeto. Fuera del recuadro de Bilbao, se rechaza. De Google y Apple solo el punto y el nombre como pista.
3. **OSM:** una búsqueda en Nominatim por nombre en un recuadro de ~150 m (`extratags`, `namedetails`); si un objeto con nombre parecido está a menos de 100 m, de él salen coordenadas, dirección, `name:eu`, `website`, `wikidata`, `opening_hours` (solo formato simple), teléfono, cocina, terraza y accesibilidad. Si no, el punto del enlace y la dirección de la búsqueda inversa. Si la dirección no trae número, una búsqueda inversa más **solo de direcciones** (`reverse`, `zoom=18`, `addressdetails=1`, `layer=address`) en el punto: su número se usa solo si la calle es la misma (sin tildes ni «Calle»/«kalea») y está a **≤ 25 m**. Caché en `data/osmcache.json` (no se versiona), 1 petición por segundo, máximo 30 por pasada.
4. **Nombre:** el del título de la incidencia («Lugar: …»), o el de OSM, o el del enlace. En euskera, `name:eu` de OSM o la etiqueta eu de Wikidata; si no, el castellano con `_revisar`.
5. **¿Ya está?** El formulario trae «Qué hacer»: *Añadir o actualizar* o *Quitar*. El lugar existente es el del mismo objeto de OSM o, si no, uno del mismo tipo a **≤ 25 m** (con las coordenadas publicadas, también las de los del RDF); un lugar de la cola con otro objeto de OSM es otro sitio. Con más de un candidato, o con ninguno al quitar, se queda abierta. **Actualizar:** solo cambian los campos que trae la incidencia (frase, frase eu, web, categoría, fotos, nombre del título); lo vacío no borra nada y el `id` no cambia. En los del RDF, solo frase, web y fotos. **Quitar:** solo los de la cola (sin `rdf`), con sus fotos propias y su ficha.
6. **Fotos** (`pipeline/tools/fotos_propias.py`): del campo «Fotos», solo URL `https://github.com/user-attachments/assets/<uuid>` (o `user-images.githubusercontent.com`), sin token, con como mucho 3 redirecciones a `*.githubusercontent.com` o al S3 de GitHub (`github-production-user-asset-6210df.s3.amazonaws.com`); 3 fotos y 15 MB por foto. Formato por los bytes (JPEG, PNG, HEIC); orientación EXIF leída en Python y girada con `sips -r`/`-f`; `sips -Z 1280` (solo si es más grande) a JPEG 80; y `strip_metadata()` quita APP1 (EXIF y XMP), APP13, los comentarios y los demás APPn salvo APP0, el ICC y APP14. `sips` va por `subprocess` con lista de argumentos, nunca con shell. Se guardan como `site/planes/fotos/<id>-<hash8>.jpg`. Una foto que falla se descarta y el lugar sigue. Al actualizar, las fotos nuevas sustituyen a las de antes.
7. **Importación:** se escribe la selección y se importa todo (el RDF una vez por pasada y solo si hay cola; Wikimedia, solo para los nuevos con QID). Si algo falla, no se escribe nada (tampoco las fotos).

Una incidencia que no se puede resolver se queda abierta, sale en el registro y se reintenta en la siguiente pasada. Las hechas (altas, cambios y bajas) se cierran con `Closes #N` en el commit.

#### `site/planes/fichas/<id>.json` (ficha ampliada de un Imprescindible)

La escribe `importar_imprescindibles.py --wikimedia` para cada lugar con `qid` en `data/imprescindibles.json` (y `foto`: fichero de Commons en vez de P18, o `false` para no publicar foto). El cliente la pide al abrir la ficha, como las de los eventos.

```jsonc
{
  "id": "catedral-santiago",
  "qid": "Q2350964",
  "texto": {                                // falta el idioma sin artículo; null si no hay ninguno
    "es": { "extracto": "…", "recortado": false,   // texto plano; >900 caracteres → cortado en un final de frase
            "url": "https://es.wikipedia.org/wiki/Catedral_de_Santiago_(Bilbao)", "revision": "174615291" },
    "eu": { … }
  },
  "foto": {                                 // o null (sin P18, sin autor, licencia no libre o «foto»: false)
    "src": "planes/fotos/catedral-santiago-4b82565d.jpg",  // con un hash corto del contenido: si cambia la foto, cambia la URL
    "ancho": 960, "alto": 1445,             // reales, leídos del JPEG
    "autor": "Patxi952",                    // «Artist» de Commons sin HTML
    "licencia": "CC BY-SA 3.0 es",
    "licencia_url": "https://creativecommons.org/licenses/by-sa/3.0/es/",
    "fuente_url": "https://commons.wikimedia.org/wiki/File:Iglesia_Catedral_de_Santiago.jpg"
  },
  "web": "http://catedraldebilbao.blogspot.com.es/",  // P856 o null
  "anio": null,                             // P571, solo con precisión de año o mejor
  "arquitectos": [],                        // P84: [{ "es": "…", "eu": "…" }]
  "wikidata_url": "https://www.wikidata.org/wiki/Q2350964",
  "consultado": "2026-12-14"
}
```

Salvaguardas: si las coordenadas de Wikidata (P625) quedan a más de 300 m de las nuestras, el lugar se queda sin ficha; si el artículo de Wikipedia es de otro elemento (`wikibase_item`), sin ese texto. Si falla la red o llega algo roto, no se escribe nada; las fichas y fotos que ya no se usan se borran.

#### `site/data/tiempo.json` (el tiempo, fase 9)

Lo escribe `pipeline/tiempo.py` en «Publicar» (§4.6); **no se versiona**. Horas con zona de Madrid; temperaturas con un decimal (la web las redondea).

```jsonc
{
  "generado": "2026-12-16T13:20:00+01:00",   // cuándo se generó; la web decide por el contenido y con más de 24 h no lo usa
  "ahora": {                                 // la hora en curso; puede faltar
    "origen": "prevision",                   // "prevision" (hoy, siempre) o "medida" (estación, si algún día hay lecturas)
    "temperatura": 15.2,
    "cielo": "despejado",                    // juego propio (abajo)
    "noche": false,                          // por la posición del sol en Bilbao, no por el icono de Euskalmet
    "hora": "2026-12-16T13:00:00+01:00",
    "viento_kmh": 26, "viento_dir": "SW"     // rumbo de 16 puntos con letras inglesas (N, NNE… SW); la web lo traduce
    // con "medida": "estacion": "Deusto"
  },
  "horas": [                                 // 24 (48 desde las 12:00: hoy y mañana), ordenadas
    { "hora": "2026-12-16T19:00:00+01:00", "temperatura": 12.4, "cielo": "chubascos", "noche": true,
      "lluvia_mm": 1.0, "viento_kmh": 22, "viento_dir": "SW" }
  ],
  "dias": [                                  // de hoy en adelante (7 con la tendencia)
    { "fecha": "2026-12-16", "min": 9.5, "max": 15.2, "cielo": "chubascos",
      "texto": { "es": "Cielo poco nuboso…", "eu": "Zerua hodei gutxirekin…" } }   // texto, solo los 3 primeros días
  ],
  "emitido": "2026-12-16T11:21:46+01:00"     // emisión de la previsión diaria de Euskalmet
}
```

- **Cielos:** `despejado`, `poco_nuboso`, `nuboso`, `cubierto`, `llovizna`, `lluvia`, `chubascos`, `tormenta`, `nieve`, `granizo`, `niebla` y `desconocido` (un símbolo que no se reconoce: aviso en el log y test). De noche, la web usa la variante `-noche` de `despejado`, `poco_nuboso`, `nuboso` y `chubascos`.
- **`texto`:** solo el que da Euskalmet. `eu` solo si viene de Euskalmet; **nunca traducido a máquina**. Si falta, la web enseña el castellano con `lang="es"`.
- Mínima y máxima de cada día, de la tendencia; si un día solo está en la diaria, de la diaria.
- **Nunca** llevan nada de la clave ni la huella (test).

### 4.5 Geocodificación y mapa

- **Correcciones a mano, lo primero** (`data/correcciones.json`, `pipeline/corrections.py`): dicen «este evento es en este lugar» cuando la fuente no lo dice, o lo dice mal. Se emparejan por el **id exacto** del evento publicado (KulturKlik o municipal) y **mandan sobre todo lo demás**: alias, lugar deducido y GeoBilbao, que no se aplican al evento corregido.
  - `"lugar": "<id de lugares.json>"`: lugar = `nombre` / `nombre_eu` del curado, con sus coordenadas y su distrito (tomados del lugar, no de la dirección del feed, que no se toca), `varios_lugares: false` y `lugar_deducido: false`, porque lo ha confirmado una persona.
  - `"lugar": null`: quita un lugar equivocado; `lugar`, `direccion`, `coords` y `distrito` quedan a `null` («mejor sin lugar que equivocado»).
  - `titulo`, `fuente`, `confirmado_por` y `fecha` son para quien lee el fichero; no se usan para emparejar.
  - **El build falla** con un id de lugar que no existe, un evento repetido o un JSON mal formado. Sin fichero, no pasa nada.
  - **Log:** «Correcciones: N aplicadas» (título → lugar) y, aparte, las **caducadas** (su evento ya no sale), que se borran a mano.
- **Orden de búsqueda** (sin corrección):
  1. `data/lugares.json`: lugares curados, con alias por nombre o dirección en ES y EU. Hoy tiene 88.
  2. `data/geocache.json`.
  3. Nominatim (OpenStreetMap).
- **Lugares obligatorios, caché opcional:** si `lugares.json` falta o no es válido, el build termina con código 1 sin escribir la agenda. Si `geocache.json` falta, se empieza con una caché vacía; si existe pero no es válido, se avisa en el resumen y se continúa con la caché vacía, sin desactivar lugares, deducción, GeoBilbao ni correcciones. Antes de sustituir una caché rota se conserva como `data/geocache.json.rota`, ignorada por git.
- **Origen de cada lugar en `lugares.json`:**
  - `osm`: elemento de OpenStreetMap verificado. Son 77.
  - `"fuente": "geobilbao"`, con `capa` e `id_geobilbao`. Son 6.
  - `"confirmado_por": "usuario"`: once lugares que el usuario conoce o cuya dirección ha dado. Diez tienen coordenadas; en siete se anota además un elemento o portal de OSM, sin sustituir el punto confirmado por el usuario. BBF lo puso DeBilbao a mano el 15-12-2026 sin anotar su origen (§8). URIBITARTE40 aún no tiene.
  - `coords: null`: pendiente de curar. No se consulta a Nominatim. Hoy quedan dos: la parroquia Birjinetxe de Txurdinaga y la sala URIBITARTE40 (Paseo de Uribitarte 40).
- **Campos opcionales de `lugares.json`:** `nombre_eu` (se usa si el lugar se deduce) y `"deducir": false` (el lugar cuenta para ver si hay varios, pero nunca se elige: el Ayuntamiento y El Arenal).
- **Lugar deducido:** a un evento de KulturKlik sin lugar se le asigna el de `lugares.json` que nombren su título o su descripción, en ES o EU, como palabras completas, **si nombran exactamente uno**.
  - Si un alias está dentro de otro más largo, solo cuenta el largo.
  - No se deduce en los eventos de varios lugares ni en las rutas. **Excepción:** la «Ruta de los Belenes» («Bilboko Jaiotzen Ibilbidea»), porque cada entrada es un solo belén; también ahí hace falta que el texto nombre exactamente un lugar.
  - Se recalcula en cada ejecución.
- **Lugar de GeoBilbao** (`pipeline/geobilbao.py`): a un evento de KulturKlik que sigue sin lugar tras la deducción, que no es de varios lugares ni una ruta y que dura 7 días o menos, se le busca su permiso en la capa Eventos (§2.4).
  - **Coincidencia exigente:** algún día del evento cae dentro del permiso (en hora de Madrid; la capa viene en UTC); si el evento tiene hora de inicio, cae dentro del permiso (o hasta 30 minutos antes); y el título comparte al menos **dos palabras** de 4 letras o más con el del permiso, sin mayúsculas ni acentos y sin palabras genéricas (Bilbao, Navidad, 2026, programa, concierto…). Una palabra que empieza por otra de 5 letras o más cuenta («berria» ~ «berriaren»), y se cuentan las palabras del permiso, para que «Atxuri» y «Atxuriko» (ES y EU) sean una sola.
  - **Un permiso que ya explica otro evento con lugar** (el mismo nombre de lugar, o a menos de 250 m de sus coordenadas, y que también coincide con él) no se usa: así se reparten las sesiones simultáneas de Dantza Plazetan.
  - **Resultado:** un solo espacio → lugar = el `Emplazamiento` de GeoBilbao legible («Muelle Campa de los Ingleses», «Blas de Otero, 42») en ES y EU, coordenadas = centroide del polígono, `lugar_deducido: true` y sin distrito. Espacios distintos en momentos distintos → «Varios lugares». Espacios distintos a la vez → ambiguo, sin ubicación.
  - **Hora:** solo si el evento es de un día, no tiene hora y todas las coincidencias empiezan a la misma hora en un permiso de 6 horas o menos (los largos incluyen montaje o son de varios días).
  - **Nunca** se copia otro dato de la capa: ni la entidad solicitante, ni el expediente, ni el nombre del permiso, ni el distrito. Se recalcula en cada ejecución, y el log lista los ubicados, los de varios lugares y los ambiguos.
- **«Varios lugares»:** solo en eventos sin lugar ni dirección, cuando son festival, desfile, recorrido o kalejira, o programa municipal. También los de KulturKlik cuyo título dice «programa», «egitaraua», «temporada», «denboraldia» o «Expodistrito» **en cualquier posición**, si el texto no nombra exactamente un lugar conocido (la deducción va antes). No es un fallo de los datos y no cuenta como «sin ubicación».
- **Dos medidas de «sin ubicación»** (§12, 13-12-2026): la **vista «Hoy»** (sin los permanentes, que es lo que cuenta el aviso del mapa en esa vista) y **todos los activos** de un día (permanentes incluidos). Al informar, hay que decir cuál se usa.
- **Nominatim:**
  - Como máximo 1 petición por segundo y 30 por ejecución.
  - `User-Agent` del proyecto (`AgendaBotxera/1.0 (+https://github.com/DeBilbao/agenda-botxera)`), **sin datos personales**.
  - Se prueba la dirección con CP y, si falla, una variante con las partículas recolocadas. Se exige el mismo CP.
  - Las respuestas, también las fallidas, se guardan en caché y se versionan.
- **Validación:** solo se aceptan coordenadas dentro del recuadro de Bilbao (lat 43.21–43.30, lon -3.02–-2.87).
- **Mapa:**
  - Leaflet 1.9.4 (en `vendor/`), con teselas OSM. Se carga solo al mostrar un mapa.
  - La atribución cita OSM y las dos fuentes de datos, abreviadas, porque en el modo mapa del móvil no se ve el pie.
  - En modo oscuro, las teselas se oscurecen con un filtro CSS.
  - **Agrupación:** los eventos con **exactamente las mismas coordenadas** (las del mismo lugar curado) se agrupan en un único marcador, con el número de eventos y una lista en la ventana emergente. **No hay agrupación por cercanía** (*clustering*): dos lugares a pocos metros salen como marcadores distintos y pueden solaparse al alejar el zoom.
  - Los eventos sin coordenadas aparecen en la lista con la marca «Sin ubicación en el mapa», y el mapa avisa de cuántos son. Los de «varios lugares» llevan su propio icono y no cuentan en ese aviso.
  - **«Dónde estoy»** (fase 8): control propio de Leaflet bajo el zoom (botón con `aria-pressed`, icono `i-locate`; `aria-busy` y una animación suave, sin ella con `prefers-reduced-motion`, mientras se busca). Solo si hay Geolocation y contexto seguro (HTTPS o localhost); si no, no se pinta. Pulsarlo enciende `watchPosition` (`enableHighAccuracy`, 15 s, `maximumAge` 30 s) y lo apaga (y con él «Cerca de mí»). Pinta un punto azul propio (`--you`) con borde blanco y, debajo, el círculo de precisión (no si es peor que 1 km); con «Cerca de mí», también el círculo discontinuo del radio. Nada de eso es interactivo. Se ve en el mapa de eventos y en el de «Planes», no en los minimapas. **El mapa se centra una vez al activar** (zoom 16 o el círculo del radio) y después no persigue a la persona. Con la pestaña oculta se para el seguimiento y se reanuda al volver. Todo se calcula en el navegador: la posición no va a la URL, a `localStorage` ni a ningún servicio. Fuera de Bilbao (este recuadro de validación ampliado ~2 km: ±0,02 de latitud y ±0,025 de longitud) se pinta el punto, pero el mapa no se centra y «Cerca de mí» no se aplica.

### 4.6 Despliegue (Mac + GitHub Actions + Pages)

- **XML municipal: tarea programada en un Mac siempre encendido.** Es lo único que no puede hacer Actions: `www.bilbao.eus` devuelve 403 a la nube (§2.3). Aporta poco (el 19-12-2026, 12 de 307 eventos, casi todos permanentes, y la `ficha_url` municipal de 15), pero los permanentes valen la pena.
  - `scripts/programar-macos.sh` instala el LaunchAgent `io.github.debilbao.agenda-botxera`, que ejecuta `scripts/actualizar.sh` todos los días:
    - a las **7:30** y a las **10:30**, sin forzar (la segunda es un reintento);
    - a las **13:30**, con `--forzar`.

    Como launchd no admite argumentos distintos por hora, el envoltorio `--ejecutar` añade `--forzar` desde las 13:30 (hora del Mac).
  - Se ejecuta desde un clon dedicado, `~/Servicios/agenda-botxera` (fuera de las carpetas protegidas de macOS), en `main` y con la identidad de git local. Antes de instalar, comprueba que el push funciona sin terminal.
  - Instala también `io.github.debilbao.agenda-botxera.cola`, la **cola de lugares** (§4.4): `actualizar.sh --solo-cola` **cada hora en punto, de 8:00 a 23:00**. Con la cola vacía, una sola petición a la API de GitHub y una línea en el registro. `scripts/procesar-cola.command` (doble clic, desde el clon de la tarea) la lanza ya. Sigue en el Mac: usa `sips` y su propia caché de Nominatim.
  - `--probar` lanza ahora la de la agenda y enseña el registro. `--quitar` quita las dos.
  - El registro está en `~/Library/Logs/agenda-botxera.log`, recortado a 5000 líneas.
  - **Una pasada a la vez:** bloqueo en `.git/agenda-botxera.lock` (con el PID; si el proceso ya no existe, se quita). Si hay otra en marcha, la de la cola sale sin hacer nada y la de la agenda espera hasta 20 minutos.
- **`actualizar.sh`:** antes de descargar o procesar nada, rechaza cambios sin commit en `data/ayuntamiento/`, en los ficheros de la cola de lugares y en `pipeline/` y `scripts/`, tanto en el índice como en el árbol de trabajo o en ficheros nuevos no ignorados.
  1. Hace `git pull`.
  2. Si `descarga.json` ya es de hoy, no hace nada, salvo con `--forzar`.
  3. Pasa los tests.
  4. Descarga el XML ES/EU y el JSON ES/EU (una petición por fichero) a `data/ayuntamiento/` con `pipeline/tools/descargar_ayuntamiento.py`, que valida antes de escribir (§4.3) y anota en `descarga.json` la fecha y hora de la descarga. Ya no genera la agenda.
  5. Procesa la cola de lugares (si falla, se suben igualmente los ficheros municipales).
  6. Hace commit de `data/ayuntamiento/` y, si hay lugares nuevos, de `data/imprescindibles.json` y `site/planes/`, con una línea `Closes #N` por incidencia hecha; y hace push a `main`, que lanza «Publicar». Como `descarga.json` cambia en cada descarga, cada pasada hace commit.

  Con `--solo-cola`: mira la cola (una petición) y, si hay algo, `git pull`, tests, procesa, commit («Añade lugares de la cola») y push. No toca la agenda. Con `--simular`: descarga en una copia temporal de `data/ayuntamiento/` y enseña qué cambiaría, sin pull, cola, commit ni push, y en cualquier rama.

  También se puede lanzar a mano desde cualquier ordenador, o con doble clic en `actualizar.command`.
- **La agenda y la publicación: workflow «Publicar» (`.github/workflows/update.yml`).**
  - Se ejecuta en cada push a `main`, con **cron programado cada hora, todo el día** (`20 * * * *`, en UTC: 24 ejecuciones previstas, unas 150 peticiones a Euskalmet, 24 paginaciones de KulturKlik y 24 descargas de la capa Eventos de GeoBilbao) y con `workflow_dispatch`. Desde el 16-12-2026 GitHub solo está disparando el cron cada 4 a 6 horas; no se cambia el cron. La agenda se regenera **en cada ejecución que sí se dispara** (decisión de DeBilbao, §12 19-12-2026): KulturKlik es una sola paginación y el paso tarda unos segundos.
  - Pasos: checkout de la punta de `main` → Python 3.12 → tests → **la agenda** (`python pipeline/build_data.py --ayuntamiento data/ayuntamiento --offline --out site/data/agenda.json --respaldo https://agendabotxera.eus/data/agenda.json`) → **el tiempo** (`python pipeline/tiempo.py --out site/data/tiempo.json`) → `upload-pages-artifact` (`site/`) → `deploy-pages`.
  - **`site/data/` no se versiona.** La agenda y el tiempo solo existen en el despliegue; sus respaldos leen lo publicado.
  - **Respaldo de la agenda:** si no se puede generar, se vuelve a publicar la de la web con sus fichas (§4.2, `--respaldo`); si tampoco, el job falla y no se despliega.
  - **El tiempo nunca tumba la publicación:** si Euskalmet falla o no hay clave, se reutiliza el `tiempo.json` publicado (`https://agendabotxera.eus/data/tiempo.json`) y, si tampoco hay, no se escribe ninguno; sale una anotación `::warning::` y el paso acaba con 0. Solo un error de programación lo hace fallar.
  - **Secretos:** `EUSKALMET_CLAVE_PRIVADA` (PEM) y `EUSKALMET_HUELLA`, **del entorno `github-pages`**, que solo admite `main`. `tiempo.py` lee también `EUSKALMET_CLAVE_FICHERO` y `EUSKALMET_HUELLA_FICHERO` (en el Mac, `~/.config/agenda-botxera/`).
  - **Concurrencia:** grupo `pages`, sin cancelar. Cada ejecución publica la punta de `main` en el momento de empezar, así que un cron no puede publicar un `main` más viejo que el de un push.
  - Job **`prueba`**: solo cuando se lanza a mano en otra rama. Pasa los tests, comprueba que `api.euskadi.eus` responde (403 `NULL_JWT_BEARER` sin token), ejecuta `tiempo.py` sin clave, genera la agenda con las fixtures municipales y KulturKlik real, y prueba el respaldo con la agenda publicada (KulturKlik caído a propósito). No despliega ni ve los secretos.
  - Permisos: `contents: read`, `pages: write`, `id-token: write`.
- **Tests en los PR: workflow «Tests» (`.github/workflows/tests.yml`).** Se ejecuta en cada `pull_request` contra `main` y pasa los tests del pipeline con Python 3.12, como «Publicar». No despliega nada. Los tests corren, por tanto, en cada PR, en el Mac antes de cada actualización y al publicar.
- **Alerta de datos caducados: workflow «Comprobar datos publicados» (`.github/workflows/salud.yml`).**
  - Lee el `data/agenda.json` **publicado en Pages**, en el dominio propio (`https://agendabotxera.eus/data/agenda.json`), con `pipeline/health.py`, así que también detecta que «Publicar» o Pages han fallado. Añade `?t=<marca de tiempo>` para saltarse la caché de unos 10 minutos de Pages.
  - Se ejecuta dos veces al día (cron en UTC, en el minuto 17: 10:17 y 14:17 UTC, las 11:17 y las 15:17 en invierno) y con `workflow_dispatch`, que admite otra `url` para probarlo.
  - **Errores** (email): que `fecha_feed` no sea de hoy, que `generado` tenga **más de 6 horas** (margen por los retrasos de 4 a 6 horas del cron de GitHub; con el respaldo, `generado` es el de la agenda que se vuelve a publicar, así que también salta), que no haya eventos o que falten `fecha_feed` o `generado`.
  - **Aviso** (sin email): que `fecha_ayuntamiento` no sea de hoy, es decir, que el Mac no haya subido hoy el XML municipal. La agenda sigue al día con KulturKlik (§4.3).
  - **El aviso es el email de GitHub** cuando falla un workflow programado: le llega a quien modificó el cron por última vez. Los errores y avisos salen también como anotaciones del workflow, con un resumen de los datos publicados.
  - Permisos: `contents: read`. Sin secretos.
- **Protección de `main`:** el *ruleset* «Proteger main» (29377069, activo en la rama por defecto, comprobado con la API el 16-12-2026) exige PR, 1 aprobación, revisión de Code Owners (descarta aprobaciones viejas al hacer push) y el check `tests` en verde, además de impedir borrar la rama (*deletion*) y el force push (*non_fast_forward*). La única excepción es DeBilbao (id 33664199), siempre; por eso la tarea del Mac, que hace push con su cuenta, puede seguir subiendo el XML municipal y los lugares de la cola a `main`. `.github/CODEOWNERS` (`* @DeBilbao`, PR #32) pide la revisión de DeBilbao en cada PR.
- **Dominio propio: `agendabotxera.eus`**, en la raíz, desde el 15-12-2026.
  - Dominio **verificado en la cuenta** de GitHub (registro `TXT`), para que nadie más lo use en Pages.
  - DNS: `A` y `AAAA` de la raíz a las IP de Pages, y `www` con un `CNAME` a `debilbao.github.io`.
  - **Settings → Pages → Custom domain** con **Enforce HTTPS**. **Sin fichero `CNAME`** en el repositorio: se publica con Actions y el dominio vive en la configuración de Pages.
  - `https://debilbao.github.io/agenda-botxera/` redirige al dominio con un 301 que conserva la consulta; el puente de `app.js` muda a quien tenía la app en caché (§12, 15-12-2026).
  - La URL pública está escrita en `site/index.html` (`hreflang` y Open Graph), `site/robots.txt`, `site/sitemap.xml`, `pipeline/health.py`, `salud.yml` y `actualizar.sh`; `test_dominio.py` comprueba que coinciden. La alerta lee el dominio propio.
  - Pasos y vuelta atrás: `docs/informes/dominio-propio.md`.

---

## 5. Experiencia de usuario

### 5.1 Principios

1. **En 5 segundos sé qué puedo hacer hoy.** La vista inicial es «Hoy», ordenada por hora.
2. **Mobile-first.** Se usa con una mano y los objetivos táctiles miden al menos 44×44 px.
3. **Rápida.** La información aparece casi al instante, incluso con 4G flojo: el índice es ligero y las fichas se piden al abrirlas.
4. **Honesta.** Se muestra cuándo se actualizaron los datos y qué limitaciones tienen (§2.1). Un evento sin ubicación lo dice; uno de varios lugares, también.
5. **Contenidos bilingües de verdad.** Castellano y euskera tienen el mismo nivel; la interfaz añade inglés y francés (§5.6).

### 5.2 Navegación y vistas

- **Pestañas de tiempo:**
  - **Hoy / Gaur**
  - **Mañana / Bihar**
  - **Fin de semana / Asteburua**: el próximo sábado y domingo. Si hoy es sábado o domingo, el fin de semana en curso. Se agrupa por día.
  - **Siempre disponible / Beti eskura**: se agrupa por categoría.
  - **Planes / Planak** (fase 8): planes para cualquier día: los paseos del Anillo Verde, los **Imprescindibles** (40 museos, iglesias y edificios) y **Comer y beber** (bares, restaurantes y copas de la cola de lugares, §4.4). Tiene chips de tipo («Imprescindibles», «Comer y beber» y «Paseos», en ese orden, con contador; la lista y el mapa muestran solo los tipos marcados, o todos si no hay ninguno, en ese mismo orden; no se marca ninguno por defecto; a 390 px la fila pasa a dos líneas) y oculta el buscador, los filtros de eventos, el contador de resultados, la nota de los datos y la opción «Incluir siempre disponible» del mapa; los filtros de eventos se conservan en la URL y vuelven al cambiar de pestaña. `planes.json` se pide al entrar en la vista (con «Reintentar» si falla). Cada plan tiene ficha en el mismo diálogo, con URL `#/plan/<id>`, minimapa, «Cómo llegar a la salida», «Descargar GPX» (el fichero oficial), «Compartir» y la atribución siempre visible. El mapa dibuja las dos etapas en dos tonos del color de paseo, con un marcador en cada salida; pasar por una tarjeta o abrir su ficha resalta el recorrido y encuadra el mapa. **Imprescindibles:** tarjeta con la categoría (Museo, Iglesia, Arquitectura), el nombre y la dirección; ficha corta (dirección, minimapa, «Cómo llegar», «Compartir» y atribución), sin descripción, horario ni web porque la fuente no los trae. En el mapa, un marcador pequeño de color bronce (`--cat-imprescindible`); pasar por la tarjeta lo resalta y abrir la ficha lo centra. Con «Dónde estoy», la tarjeta y la ficha muestran la distancia en línea recta; no se filtra ni se reordena. **Subselector por categoría:** con el chip «Imprescindibles» marcado aparece debajo una fila «Museos · Iglesias · Arquitectura», con contador (selección múltiple; ninguna marcada = todas; no afecta a los paseos; al desmarcar «Imprescindibles» se oculta y se vacía); la lista y el mapa muestran solo lo filtrado. **Ficha ampliada** (§5.5) en los que tienen QID de Wikidata
  - **Próximos días** está pendiente (§8).
- **El tiempo** (fase 9): en la cabecera, a la izquierda del modo oscuro, un **indicador** con el icono del cielo y la temperatura («15°»), con nombre accesible «Tiempo en Bilbao: 15 grados, despejado. Ver la previsión». Su hueco está reservado (sin saltos al cargar) y se queda oculto si no hay datos, si `generado` tiene más de 24 h o si no hay ninguna hora que cubra la hora actual ni el día de hoy. Si no hay hora en curso pero sí el día de hoy, enseña el icono del día y la **máxima de hoy** («12°», nombre accesible «Máxima de hoy: 12 grados, …»). Lleva a **`?vista=tiempo`**, una página sin pestaña (Atrás vuelve, el logo va a la portada; las estadísticas la cuentan como `tiempo`), con tres bloques:
  1. **Ahora:** temperatura grande, icono, cielo, «Previsión para las 13:00» (o «Medido en Deusto a las…» si algún día hay lecturas) y viento. Se oculta si tiene más de 2 h.
  2. **Hoy:** mínima y máxima, el texto de Euskalmet (en el idioma de la web; si falta, en castellano con `lang="es"`) y una franja de horas deslizable (arrastre con ratón, rueda y teclado) desde la hora en curso, con la lluvia en mm solo si la hay.
  3. **Próximos días:** una fila por día con nombre, icono, mínima, una barra en escala común a todos los días y máxima; los que tienen texto se despliegan (`details`).

  Al pie, «Datos: Euskalmet, Agencia Vasca de Meteorología (Gobierno Vasco)» con enlace y «CC BY 4.0», la hora de emisión y «Actualizado a las HH:MM»; si `generado` es de ayer, «Actualizado ayer a las HH:MM» (y si es de otro día, con la fecha). Sin datos, con `generado` de más de 24 h o sin nada vigente para hoy, «La previsión del tiempo no está disponible ahora mismo» y un enlace a Euskalmet. No se enseñan horas ni días pasados. Iconos propios en el sprite (`sky-*`, `currentColor`, `aria-hidden`); temperaturas redondeadas. En escritorio, una sola columna centrada, sin mapa. Al volver a la pestaña visible, si la última carga de `tiempo.json` tiene más de 30 minutos, se vuelve a pedir y se repintan el indicador y, si está abierta, la página; sin temporizadores mientras está oculta.
- La barra inferior del móvil tiene **cinco columnas**. En tablet (768–1023 px) y hasta 1200 px, las pestañas llevan rellenos más estrechos para que quepan con el selector de idioma, sin quitar el lema ni el skyline.
- En el **móvil**, las pestañas van en una barra inferior fija. En **tablet y escritorio**, van en la cabecera.
- **El logo y el nombre llevan a la portada «como al entrar»:** «Hoy», sin filtros de eventos ni búsqueda (como «Borrar filtros»), con «Cerca de mí» apagado, en modo lista y arriba, en una entrada nueva del historial (Atrás vuelve a donde se estaba). Conservan el idioma, el tema, el punto de «Dónde estoy» y los chips de «Planes»; cierran el panel de filtros si está abierto y el foco se queda en el logo. Nombre accesible: «Agenda Botxera, ir a la portada».
- **Lista / Mapa:** por debajo de 1024 px, **un solo botón con icono y texto que nombra la otra vista**: en la lista, «Mapa»; en el mapa, «Lista» (patrón «Mostrar mapa» de las apps de mapas). No es un interruptor, así que no lleva `aria-pressed`: el nombre accesible empieza por el texto visible («Mapa, ver los eventos en el mapa»; en «Planes», «…los planes…») y el foco se queda en el botón al pulsarlo. A partir de 1024 px la vista es **dividida**: lista a la izquierda y mapa a la derecha, sincronizados.
- **«Hoy», en este orden:**
  1. Las franjas: «Por la mañana» (antes de 14:00), «Por la tarde» (14:00–20:00), «Por la noche» (desde 20:00) y «Todo el día / horario variable».
  2. **«Exposiciones»**, en su propia sección y ordenadas por fecha de fin.
  3. «Ya empezados»: grupo plegado con los eventos de horas exactas cuyo último pase ya ha pasado.

  **Con «Cerca de mí»** (§5.3) la regla es: **primero lo que empieza antes; a igual hora, lo más cercano.** En «Hoy» no se pinta «Ya empezados» (ni cuenta en el total) y la primera sección es **«Ahora o en la próxima hora»**: los pases exactos que empiezan en los próximos 60 minutos y los que están en curso con `hora_fin`, ordenados por distancia. Después, las franjas por hora y, a igual hora, por distancia; «Todo el día / horario variable» y «Exposiciones», por distancia. En «Mañana» y «Fin de semana», por hora y luego distancia; en «Siempre disponible», por distancia dentro de cada categoría. La hora sale de `madridNow(?ahora=)`. La vista no se repinta sola al cambiar de minuto: se recalcula al moverse la persona más de 100 m o al tocar cualquier filtro.

  En «Mañana» y «Fin de semana» las exposiciones van en las franjas. Hay que evitar la palabra «mañana» suelta para la franja horaria, porque se confunde con la pestaña.
- Los eventos de varios días que no son permanentes aparecen cada día con la etiqueta «Hasta el 30 dic».
- **Nota de «Mañana» y «Fin de semana»:** la de §2.1, discreta y sin icono.

### 5.3 Filtros y búsqueda

- El botón **«Filtros»** abre el mismo panel en todos los tamaños. Incluye categorías en el orden de `CATEGORIES` (selección múltiple), **Gratis**, **Idioma** (castellano / euskera / bilingüe) y **Distrito** (solo si hay datos). Los recuentos se consultan en el panel.
- **Fila rápida de chips** con desplazamiento horizontal y sin categorías vacías:
  - Por debajo de 576 px se muestran «Cerca de mí» (si hay geolocalización) y «Gratis». «Filtros» lleva icono y texto desde 360 px; por debajo, solo el icono, con el texto oculto pero legible para el lector de pantalla. El contador de filtros activos se ve en todos los anchos. El botón Lista/Mapa siempre lleva texto (§5.2).
  - Desde 576 px se añaden las categorías en el orden de `QUICK_ORDER` de `filters.js`. El tabulador sigue el orden visual.
  - Desde 1024 px el buscador y los filtros ocupan una sola barra fija bajo la cabecera, a lo ancho de la lista y el mapa. Las categorías llevan el icono del panel y, al seleccionarlas, el fondo toma el color de la categoría.
    - La fila se puede recorrer con las flechas de los extremos, la rueda o arrastrando con el ratón (`js/dragscroll.js`, a partir de 6 px se anula el clic). Las flechas y el degradado solo aparecen donde queda contenido.
    - `app.js` mide la cabecera y la barra (`--topbar-h`, `--filterbar-h`) con `ResizeObserver`.
- **Búsqueda:**
  - Busca en título, lugar, dirección, organizador y distrito, en las dos lenguas. Las descripciones no se buscan, porque están en las fichas.
  - No distingue mayúsculas ni acentos y se actualiza mientras se escribe (con debounce).
- **«Cerca de mí»** (fase 8): el primer chip de la fila rápida (un botón con `aria-pressed`, porque puede pedir permiso; activo, «Cerca de mí · 1 km») y el primer grupo del panel completo, con radios **No · 500 m · 1 km · 2 km** (1 km por defecto) y la nota «Tu ubicación se calcula en tu dispositivo y no se guarda.». Activarlo pide la ubicación si hace falta («Dónde estoy», §4.5). Distancia **en línea recta** (haversine). Lo que no tiene coordenadas o es de «Varios lugares» queda fuera y la nota de la lista lo cuenta («Distancias en línea recta. N eventos sin ubicación no se tienen en cuenta.»; con 0, solo la primera frase). Los recuentos de los chips tienen en cuenta el radio. Si no queda nada: «No hay nada a menos de 1 km.» y, si el radio es menor, «Ampliar a 2 km». «Borrar filtros» lo apaga, pero deja el punto de «Dónde estoy». **No va a la URL ni a `localStorage`:** al recargar está apagado y no se pide la ubicación. En «Planes» no hay chip: cada tarjeta muestra la distancia al punto más cercano del recorrido («Recorrido a 600 m»), sin filtrar ni reordenar.
- Se muestra el contador de resultados y un botón «Borrar filtros».
- **Estado en la URL** (query y hash): idioma, vista, modo, filtros, búsqueda y evento abierto. Las pestañas y la ficha añaden una entrada al historial; los filtros y la búsqueda la sustituyen.
- **«Planes»:** `tipo=` (chips de tipo) y `pcat=` (categorías de los lugares: `museo`, `iglesia`, `arquitectura`, `bar`, `restaurante`, `copas`; solo con `tipo` que incluya `imprescindible` o `comer`, y solo cuentan las del tipo marcado; al desmarcar un tipo se quitan las suyas). Con «Imprescindibles» o «Comer y beber» marcado aparece su subselector; con los dos, los dos grupos en la misma fila. No se usa `cat=`, que es de los eventos y se conserva al cambiar de pestaña.

### 5.4 Tarjeta de evento

- Cada tarjeta tiene su propio borde y se separa de la siguiente por 0,75 rem (12 px con el tamaño de letra predeterminado).
- Una franja o acento con el color de la categoría y su icono.
- La **hora destacada**, o «Horario variable» si no hay hora. Si la fecha acaba con la misma hora, se muestra solo la fecha junto a la hora destacada. Se conservan los horarios con varios pases y el texto íntegro en la ficha. La nota del horario usa `hora_texto_eu` con `lang="eu"` si la interfaz está en euskera; en `es`, `en` y `fr`, `hora_texto` con `lang="es"`. Si falta `hora_texto`, se muestra `hora_texto_eu` con `lang="eu"`.
- El título, con un máximo de 3 líneas y elipsis.
- El lugar y el distrito, o «Varios lugares» (icono de ruta), o la marca «Sin ubicación en el mapa».
- **Distancia** (fase 8): con la posición conocida («Dónde estoy» o «Cerca de mí») y coordenadas, al final de la línea del lugar y en negrita («Teatro Arriaga · Ibaiondo · **350 m**»), con «Distancia:» solo para lectores de pantalla. Formato propio en `geo.js`: por debajo de 1 km, múltiplos de 50 m (nunca «0 m»); desde 1 km, un decimal con coma («1,2 km»); desde 10 km, sin decimales. La ficha la muestra también junto al lugar.
- **Etiquetas, en este orden:**
  - **Aplazado / Cancelado / Agotadas**, la primera y con texto, no solo color: aplazado en colores de aviso, cancelado en rojo lleno, agotadas con borde y texto en el color del texto;
  - «Gratis»;
  - **precio**, solo si es un importe breve en euros (hasta 14 caracteres, con cifra y «€») y el evento no es gratis;
  - idioma (por debajo de 576 px se consulta en la ficha),
  - «Hasta el …».
- Toda la tarjeta se puede pulsar y se maneja también con el teclado.

### 5.5 Ficha de detalle

- En el móvil se abre como hoja inferior o pantalla completa; en escritorio, como panel lateral. Tiene URL propia (`#/evento/<id>`).
- **Se pinta en dos tiempos:**
  1. Al abrirla, con los datos del índice.
  2. Al llegar `eventos/<id>.json`, se rellenan las acciones, la imagen, la descripción, el organizador y los enlaces, y se devuelve el foco donde estaba.

  Si la ficha no llega, aparece un aviso con «Reintentar».
- **Contenido:**
  - título, categoría, etiquetas (con el estado) y **aviso de aplazado o cancelado** bajo el título (agotadas no lleva aviso: lo dicen la etiqueta y el botón);
  - fechas y horario (`hora_texto` íntegro, o `hora_texto_eu` si la interfaz está en euskera; en el `.ics` también el horario de la interfaz), **precio** (texto tal cual), lugar y dirección, y un minimapa decorativo; si el evento dura más de un año (`fin − inicio > 366 días`), en lugar del rango dice «Exposición permanente» (categoría exposiciones) o «Permanente», y los rangos que cruzan de año llevan el año;
  - **imagen**: la primera de `imagenes` que empiece por `https://opendata.euskadi.eus/`, entera, con `loading="lazy"` y `referrerpolicy="no-referrer"`. Es **decorativa** (`alt=""`): KulturKlik no la describe y el título ya está en la ficha. Si no carga, se quita la figura;
  - descripción, organizador, enlaces y teléfonos.
- **Acciones:**
  - **Comprar entradas:** el primer botón y el principal, con `entradas_url` en la lengua de la interfaz o, si falta, la otra. No aparece si el evento está cancelado. Si está agotado, pasa a «Agotadas · ver en la web» / «Agortuta · ikusi webgunean», con estilo secundario, y «Añadir al calendario» vuelve a ser el principal.
  - **Web del evento** / «Ekitaldiaren webgunea»: `web_url` (la página del evento en la web de origen: el teatro, la sala, el organizador o la plataforma de venta), justo después de las entradas. Si es la misma URL que la de compra (sin contar el esquema, la barra final ni las mayúsculas del dominio), solo se muestra el botón de entradas. Sin `web_url`, no aparece.
  - **Añadir al calendario:** `.ics` generado en el cliente, con `VTIMEZONE` de Europe/Madrid y `GEO` si hay coordenadas. No aparece en los eventos de más de un año.
    - Un evento de un día con `hora_inicio` se crea con hora. Su duración es `hora_fin` o, si no la hay, 2 h.
    - Si no, se crea un evento de día completo o de un rango de días.
  - **Cómo llegar:** Google Maps en modo ruta, con las coordenadas o con la dirección; `geo:` en Android. No aparece si no hay coordenadas ni dirección.
  - **Compartir:** Web Share API y, si no la hay, «Copiar enlace». Comparte `?lang=xx#/evento/<id>`.
  - **Ficha oficial** (municipal), **programa** y **llamar** (`tel:`), cuando los hay.
- **Ficha ampliada de un Imprescindible** (fase 8): también en dos tiempos. Primero lo del índice (categoría, título, «Dónde» con la distancia, minimapa, «Cómo llegar», «Compartir» y atribución); al llegar `planes/fichas/<id>.json`, «Año» y «Obra de» (si los hay), **Web oficial** (P856), la **foto** (entera, `loading="lazy"`, `width` y `height` reales, decorativa con `alt=""`; pie «Foto: autor · licencia · Wikimedia Commons» con enlaces a la licencia y al fichero; si no carga, se quita con su pie), la **Descripción** (extracto de Wikipedia en texto plano; si falta en el idioma de la interfaz, el del otro con su `lang`), con «Texto: Wikipedia (CC BY-SA 4.0) · Leer más en Wikipedia» (y «fragmento» si se ha recortado), y «Wikidata» en la línea de fuentes. Si la ficha no llega, aviso con «Reintentar» y la ficha corta sigue usable. Sin QID, la ficha corta de siempre.

### 5.6 Idiomas

- **Cuatro idiomas en la interfaz:** castellano (`es`), euskera (`eu`), inglés (`en`) y francés (`fr`). Los códigos internos siguen siendo los mismos (`?lang=eu`, `lang="eu"`, `i18n/eu.json`). Los contenidos de las fuentes (títulos, descripciones, notas de Planes, textos de Wikipedia) se publican en castellano y euskera; no se traducen automáticamente (§12).
- **Selector compacto en la cabecera** (decisión de DeBilbao, 16-12-2026; ampliado a cuatro idiomas en v38): un botón con el código del idioma actual y una flecha («ES ▾», «EUS ▾», «EN ▾», «FR ▾»), de ancho fijo para que el indicador del tiempo no se mueva al cambiar, patrón *disclosure*. Nombre accesible «Idioma de la web: Castellano (ES)» (en cada idioma), `aria-expanded` y `aria-controls`. Abre una lista con cada idioma por su nombre propio («Castellano», «Euskara», «English», «Français»), en orden ES, EUS, EN, FR, con `lang` en cada opción, el código a la derecha y `aria-current` en el actual. Escape cierra y devuelve el foco al botón; un toque fuera o salir con Tab también cierran. Opciones de 44 px. Con una ficha abierta (diálogo modal) el selector queda detrás: se cambia de idioma al cerrarla. Añadir un idioma es añadir su opción en `.lang-menu`, su código a `LANGS` de `i18n.js`, su diccionario `site/i18n/<lang>.json`, su entrada en `SHELL` de `sw.js` y sus `hreflang` en `index.html` y `sitemap.xml`; `test_idiomas.py` comprueba que todo coincide.
- **Elección inicial** (igual en `i18n.js` y `boot.js`): `?lang=` si es uno de `LANGS`; después `localStorage`; después `navigator.languages`: si aparece `eu` en cualquier posición, euskera; si no, el primero cuyo subtag principal esté en `LANGS` (`en-GB` → `en`, `fr-FR` → `fr`, `es-ES` → `es`); por defecto, `es`.
- Se actualiza `<html lang>`.
- Todos los textos de la interfaz están en `site/i18n/es.json`, `eu.json`, `en.json` y `fr.json`. Todas las claves existen en todos los diccionarios, con la misma forma (cadena u objeto `{texto, _revisar}`, listas de la misma longitud) y las mismas variables `{…}`; `test_idiomas.py` lo comprueba.
- **Reserva de contenidos (`pick()` / `pickLang()`):** el campo del idioma activo; si falta, en `en`/`fr` primero el castellano y después el euskera; en `es`/`eu`, el otro idioma.
- **`lang` en los contenidos:** todo elemento cuyo texto viene de los datos y está en un idioma distinto del de la interfaz lleva su `lang` (títulos de tarjetas y fichas, lugar, horario, precio, descripción, organizador, enlaces, títulos y textos de Planes, globos del mapa). Los lectores de pantalla lo leen bien y el traductor del navegador puede traducir esa parte. **No se pone `translate="no"`** en los contenidos; solo en el nombre «Agenda Botxera» y en los códigos del selector.
- **Aviso de traducir (`content.translateHint`):** solo en la ficha (evento y plan), en inglés o francés y si el texto principal se muestra en otro idioma. Va **justo debajo del título**, antes del estado y de las etiquetas, y se pinta al abrir la ficha: en evento, en `renderDetail()` con el idioma del título, sin esperar a que llegue `details`; en plan, también bajo el título y solo si la nota, la descripción o el extracto de Wikipedia se muestran en otro idioma (no en el párrafo de fuentes). Una sola línea corta, en texto pequeño (13 px) y con el color atenuado (`--muted`), con poco margen; sin icono, recuadro, fondo, botón de cerrar ni animación, y nada en la lista ni en el mapa. No es un botón (la web no puede abrir el traductor del navegador) ni enlaza a traductores externos, y no nombra el botón de Safari (cambia según la versión de iOS y no existe en Chrome ni en Android). En castellano y euskera la clave existe pero no se muestra nunca.
- **El tiempo:** las etiquetas (cielo, página, pie, caducidad) son de la interfaz y van traducidas; el texto de Euskalmet, si no está en el idioma de la interfaz, se ve en castellano con `lang="es"`.
- **Extractos de Wikipedia:** hoy se ven en `es` o `eu`; en `en`/`fr` se ve el castellano con su `lang` (los extractos en `en`/`fr` llegarán en la fase 2).
- **Fechas:** con tablas propias de días y meses, porque algunos navegadores no traen todos los datos en `Intl`. Castellano «jueves, 10 de diciembre» / «10 dic»; euskera «abenduaren 10a, osteguna» / «abe. 10»; inglés «Thursday, 10 December» / «10 Dec»; francés «jeudi 10 décembre» / «10 déc.». Las plantillas usan las mismas variables en los cuatro idiomas.
- **Marca `_revisar`:** los textos nuevos sin validar en euskera, inglés y francés llevan `{"texto": "…", "_revisar": true}` hasta que una persona los revise. Las listas (días y meses) no admiten la marca. La lista de los que quedan está en §8.

### 5.7 Estados

- **Carga:** esqueletos (skeleton) sin saltos de maquetación.
- **Vacío:** un mensaje amable y adaptado a la situación, como «No hay nada con estos filtros», con un botón para quitarlos.
- **Error al cargar:** si hay datos guardados por el service worker, se muestran con un aviso.
- **Sin conexión:** aviso discreto con la fecha de los datos. Solo se ven las fichas ya abiertas.
- **Datos antiguos:** si `fecha_feed` es anterior a hoy, el aviso depende de la hora de Bilbao (`now.time` de `madridNow()`, también con `?ahora=`). Con los datos de ayer, antes de las 8:00 dice «Datos del 18 dic. Los de hoy se publican hacia las 7:45.» (`status.staleEarly`, con `FIRST_RELIABLE_UPDATE = '7:45'`): el push del Mac de las 7:30 sí es fiable y se deja un margen de 15 minutos para «Publicar» y Pages. Desde las 8:00 usa el texto neutro (`status.stale`), porque el cron horario de GitHub puede retrasarse 4 a 6 horas y no se debe prometer otra hora. Con datos de antes de ayer, siempre el neutro, «Ojo: estos datos son del 9 dic. …», sin hora. `status.staleNext` deja de usarse y se quita de los cuatro diccionarios. Los casos sin conexión y datos guardados no cambian. Los eventos con `fin < hoy` se ocultan siempre.

### 5.8 Diseño visual

- **Estilo «botxero»:** rojo La Salve `#C0141B` como color principal (oscuro `#FF7A70`), fondo gris neutro y rojo oscuro `#8F0F14` para títulos de sección y «gratis». No hay verde dominante. El detalle está en §12, 10-12-2026.
- **Tipografía:** Big Shoulders Display 800 (OFL), alojada en `site/fonts/`, para la marca, los títulos de sección y las horas. El resto usa las fuentes del sistema. **Nada de Google Fonts ni CDNs.**
- **Logo** propio (el botxo en un círculo) y skyline de la ría como dibujo propio.
- **Cabecera y pie.** Ambos muestran el nombre y el lema («Qué hacer en Bilbao» / «Zer egin Bilbon»), y comparten la panorámica de la ría (`#ria`) al 25 % de opacidad con los bordes difuminados. En la cabecera ocupa todo el ancho en móvil y se ancla a la derecha desde tablet. En el pie ocupa todo el ancho de la ventana. Desde tablet, las pestañas tienen un fondo opaco de bordes difuminados para que el dibujo no dificulte la lectura.
- **No se usan el escudo, el logo ni la marca del Ayuntamiento ni del Gobierno Vasco.**
- **Pie:** «Datos: Ayuntamiento de Bilbao — Open Data (CC BY 3.0 ES) · KulturKlik — Gobierno Vasco (CC BY 4.0)», con enlace a cada catálogo y a cada licencia, y el aviso «Web no oficial, sin relación con el Ayuntamiento de Bilbao ni con el Gobierno Vasco».
- **Mapa:** atribución con OSM y las dos fuentes abreviadas (§4.5).
- **Modo oscuro:** sigue `prefers-color-scheme` y tiene un conmutador manual que se recuerda.
- Se respeta `prefers-reduced-motion`.

---

## 6. Requisitos no funcionales

| Ámbito | Objetivo |
|---|---|
| Rendimiento | Lighthouse móvil ≥ 90 en Performance. JS propio < 60 KB comprimido (sin contar Leaflet). Mapa en diferido (*lazy*). CLS < 0.1. Índice ligero (unos 30 KB con gzip) y fichas bajo demanda |
| Accesibilidad | WCAG 2.2 AA. Lighthouse Accessibility ≥ 95. Se maneja entero con teclado, el foco es visible, los diálogos tienen roles ARIA correctos, el color nunca es el único indicador y la lista es alternativa al mapa |
| Navegadores | Las dos últimas versiones de Chrome, Firefox, Safari y Edge, más Safari iOS 16+ y Chrome Android |
| Responsive | Se comprueba a 390, 1024 o 1280 y 1500 px (CLAUDE.md). Desde 576 px se muestran las categorías rápidas y desde 1024 px se ven la lista y el mapa a la vez bajo la barra de filtros |
| PWA | `manifest` con iconos e instalable. El service worker sirve la estructura de la app desde la caché y la revalida en segundo plano. `agenda.json` y las fichas van primero a la red, con la caché como respaldo. Al cambiar la lista de ficheros sube `VERSION` en `sw.js` (la versión actual está en `site/sw.js`) y, con ella, el `?v=` de las URL de JS, CSS y JSON (§12, 13-12-2026). Si la app no arranca, `js/boot.js` lo avisa |
| Privacidad | Sin cookies ni recursos de terceros, salvo el recuento de visitas (solo `https://agendabotxera.goatcounter.com/count`, sin su script: `js/stats.js` envía la vista o la ficha, su título, el ancho de pantalla y, en la primera vista, solo el dominio de la web de la que se llega, si es otra; nunca la búsqueda, los filtros, el idioma ni la ubicación), las teselas OSM, las imágenes de KulturKlik (solo de `opendata.euskadi.eus`, al abrir una ficha y con `referrerpolicy="no-referrer"`) y los enlaces que abre el usuario. Las fotos y los textos de Wikimedia de los Imprescindibles se copian a la web al importar: la página no llama a Wikimedia, y Wikipedia y Commons solo se abren si el usuario pulsa sus enlaces |
| SEO / compartir | `<title>`, `description`, Open Graph e `hreflang` es/eu/en/fr. El `<title>` no cambia según la vista y no hay páginas por evento (§8) |
| Seguridad | La única inserción de HTML es `descripcion_html`, ya saneado en el pipeline. CSP vía `<meta>`, lo más estricta posible: `img-src` admite solo el propio sitio, las teselas de OSM y `https://opendata.euskadi.eus` |

---

## 7. Plan del proyecto

Cada encargo va en su rama y su PR (CLAUDE.md). Al cerrar una fase se resume lo hecho y se espera el OK del usuario.

Hasta el 11-12-2026, las fases 1 a 4 fueron commits directos, y la 5 y la 6 se fusionaron con PR del repositorio original. Al recrearlo (§9), la numeración de los PR volvió a empezar y esos PR ya no existen en GitHub, así que la referencia es el commit. «PR #n» se refiere siempre a los del repositorio actual.

| Fase | Estado | Referencia | Qué es / criterio de cierre |
|---|---|---|---|
| 1. Pipeline de datos | **Hecha** | `b664f32` | Normalización del XML, emparejamiento ES/EU y `agenda.json`, con tests sobre las fixtures |
| 2. Frontend básico | **Hecha** | `1fac08d` | Vistas de tiempo, tarjetas, ficha, filtros, búsqueda, i18n y estado en la URL |
| 3. Mapa | **Hecha** | `96ebb9c` | `lugares.json`, geocodificación con caché, mapa y vista dividida |
| 4. Extras de UX | **Hecha** | `4a441fa` | `.ics`, compartir, cómo llegar, modo oscuro, PWA y estados |
| 5. Publicación | **Hecha** | `15a0991`, `c82bec6`; bloqueo: `87e8a23` | GitHub Pages; por el bloqueo del Ayuntamiento, datos desde el Mac; estilo «botxero» (`05ee628`) |
| 6. KulturKlik | **Hecha, salvo «Próximos días»** | `5379948`, `ce7e588`, `6d8c980`; PR #1–#7 | KulturKlik como fuente principal, fusión, categorías nuevas, índice y fichas, precio, entradas, estado, imágenes y actualización programada (§7.1) |
| 7. GeoBilbao, festivos y capa práctica | **En curso:** capa Eventos explorada y usada para ubicar eventos de KulturKlik sin lugar | PR #11 y #12 | §7.2 |
| 8. Planificar la visita | **En curso.** Hecho: pestaña «Planes» con el Anillo Verde (PR #26); «Dónde estoy», «Cerca de mí» y botón «EUS» (PR #28); URL versionadas y aviso de arranque (PR #29); Imprescindibles con subselector por categoría y fichas de Wikimedia (PR #30 y #31); interfaz aligerada (PR #33); categorías deslizables en el móvil (PR #35); arreglos del mapa al volver con Atrás y al volver de «Planes» (PR #34 y #36). **Siguiente:** arte urbano de GeoBilbao | PR #26 a #31 y #33 a #36 | §7.3 |
| 9. El tiempo | **Hecha** | PR #46 y #53 | Euskalmet desde Actions, indicador en la cabecera, `?vista=tiempo` y selector de idioma compacto (§2.5, §4.4, §4.6, §5.2, §5.6) |
| 10. La agenda desde Actions | **En revisión** | rama `fase-10-agenda-desde-actions` | «Publicar» genera la agenda cada hora; el Mac solo sube el XML municipal en bruto a `data/ayuntamiento/` (§4.6) |

### 7.1 Fase 6: KulturKlik

**Objetivo:** convertir KulturKlik en la fuente principal para que «Mañana», «Fin de semana» y «Próximos días» sean vistas completas. El XML municipal se queda como complemento. Fuente en §2.2; fusión en §4.

| Paso | Estado | Referencia |
|---|---|---|
| 1. Descarga de KulturKlik, con paginación, de hoy a 30 días y con fixtures reales | Hecho | `9468749` |
| 2. Fusión con el XML municipal | Hecho | `af4ec87` |
| 3. Mapeo de los 16 tipos a categorías, con colores e iconos AA | Hecho | `e3ee374` |
| 4. Frontend, 1.ª tanda: índice y fichas bajo demanda | Hecho | `06701df` |
| 4. Frontend, 2.ª tanda: precio, entradas, aplazado o cancelado, exposiciones en «Hoy» y nota de §2.1 reescrita | Hecho | PR #5 y #6 |
| 4. Frontend: vista **«Próximos días»** | **Pendiente** | §8 |
| 5. Imágenes desde `opendata.euskadi.eus` (CSP, carga diferida) | Hecho | PR #6 |
| 6. Prueba de acceso desde GitHub Actions | Hecho: Actions llega a `api.euskadi.eus`, y el workflow temporal se retiró (PR #2) | §12, 11-12-2026 |
| Fuera del plan: feed municipal caído, lugares de KulturKlik, barra de filtros, tarea del Mac, «varios lugares», lugar deducido, lugares confirmados y créditos | Hecho | `ce7e588`, `6d8c980`, PR #1, #3, #4 y #5 |

**Criterio de cierre:** falta «Próximos días». Aunque Actions llega a KulturKlik, todo se sigue descargando desde el Mac: la variante «Actions descarga KulturKlik y el Mac aporta el XML en bruto» no se implementó entonces, porque el Mac tiene que descargar igualmente el XML. Se implementa el 19-12-2026 (fase 10, §4.6).

### 7.2 Fase 7: GeoBilbao, festivos y capa práctica

1. **Primero, investigar la capa Eventos de GeoBilbao** («Para hoy» y «Próximamente»). **Explorada el 13-12-2026 (§2.4, PR #11):** son permisos de uso del espacio público, no la agenda municipal. **Decisión del usuario:** no sustituye al XML; se usa para ubicar eventos de KulturKlik sin lugar (vía 2, §4.5, hecho); la capa «En la calle» (vía 3) queda pendiente (§8):
   - qué campos trae y en qué formato vienen las fechas y las horas;
   - si es la agenda municipal completa o solo una parte;
   - si trae ids o enlaces que permitan emparejarla con el XML y con KulturKlik;
   - si es accesible desde GitHub Actions.

   Con eso se decide si **sustituye** al XML municipal (que solo trae lo de hoy y está bloqueado para la nube) o lo **complementa**. Se anota en §12 antes de implementar.
2. **Festivos de Euskadi** por municipio: aviso en la agenda («Festivo en Bilbao») y, si hace falta, en «Próximos días».
3. **Capa práctica** del mapa con capas de GeoBilbao: aseos, fuentes, bancos, parques y WiFi, desactivada por defecto y con su leyenda.

**Criterio de cierre:** decisión documentada sobre la capa Eventos; festivos visibles; capa práctica activable sin cargar el mapa por defecto.

### 7.3 Fase 8: Planificar la visita

- **Grandes citas del año:** desde la Agenda turística de Euskadi.
- **Imprescindibles:** lugares turísticos y museos de «Lugares de interés turístico» de Bilbao. Fuente analizada el 13-12-2026: [informe](docs/informes/lugares-interes-turistico.md). **Hecho** (PR #30 y #31): 40 lugares en «Planes», con subselector por categoría y ficha ampliada de Wikimedia en 39 (Bizkaia Aretoa no tiene QID, §8).
- **Comer y beber** y **cola de lugares** (15-12-2026, §4.4 y §4.6): DeBilbao apunta lugares desde el móvil y el Mac los procesa cada hora. **Hecho** (PR #44 y #45); falta la primera carga: todavía no hay ningún lugar de «Comer y beber» publicado (§8, «Primera carga de "Comer y beber"»).
- **Arte urbano** de GeoBilbao: las 167 obras de `ObrasArte` y las 6 rutas de `RutasObrasArte`, como planes. **Siguiente paso de la fase** (§8).
- **Rutas:** el **Anillo Verde (GR 228)**, completo y en dos etapas, en la pestaña «Planes» (hecho), y la ruta del autobús turístico.
- **Llegar en coche:** zona de acceso regulado, aparcamientos y puntos de recarga.
- **«Mi plan»:** favoritos sin cuenta (`localStorage`), exportables a `.ics`.
- **Interfaz en inglés y francés.** **Hecho (fase 1, v38).** Los contenidos siguen en castellano y euskera, porque las fuentes no traen otros idiomas; la web elige el idioma por el del dispositivo, tiene selector de cuatro idiomas y marca los contenidos con su `lang` y el aviso de traducir (§5.6). Análisis: [informe](docs/informes/idiomas.md).
- **Agrupación de puntos en el mapa**, si hace falta. Hoy solo se agrupan los eventos con las mismas coordenadas exactas (§4.5). Con lugares turísticos y capas prácticas habrá muchos puntos cercanos, y quizá haga falta agrupar por cercanía sin dependencias nuevas, o pedir permiso para un plugin.

**Criterio de cierre:** por definir al empezar la fase.

### 7.4 Más adelante

- **El tiempo** (Euskalmet). **Hecha** (fase 9): PR #46, fusionado el 16-12-2026, y mejora de madrugada en PR #53 (17-12-2026). Se genera en GitHub Actions, no en el Mac (§2.5, §4.6).
- **Rutas temáticas propias.**
- **Dominio propio `agendabotxera.eus`**, en la raíz. **Hecho** (15-12-2026): el puente de mudanza (v28, PR #38) y las URL nuevas, con `robots.txt`, `sitemap.xml` y la alerta en el dominio (§4.6). Plan y pasos: [informe](docs/informes/dominio-propio.md).

### 7.5 Criterios de aceptación con las fixtures

Son de las fases 1 a 5 y siguen vigentes. Los marcados con (T) los comprueban los tests del pipeline.

- (T) Con las fixtures municipales y `--today 2026-12-10`, el pipeline produce 29 eventos municipales sin duplicados, todos con categoría conocida y fechas `AAAA-MM-DD`.
- (T) El evento «EUSKAL MUSEOA. Ra Asensi» **no** tiene la descripción de Gabongune, porque el error de arrastre no se reproduce.
- (T) `Kafe Antzokia.Kontzertua` aparece como `Kafe Antzokia. Kontzertua` o sin el prefijo del lugar.
- (T) El enlace `https://www.bilbao.eushttp://www.bilbao.net/...` sale reparado.
- (T) Los eventos de 2026-01-01 a 2026-12-31 son permanentes: aparecen en «Siempre disponible» y no en «Hoy».
- Al cambiar a EU, la interfaz, las categorías, las leyendas y los títulos que tienen versión EU se muestran en euskera.
- Con KulturKlik, «Mañana» muestra la agenda completa del día siguiente y la nota de §2.1.
- Todos los eventos con un lugar curado o una dirección postal válida salen en el mapa. Los que no tienen ubicación están marcados, y los de varios lugares lo dicen.
- El `.ics` de un concierto a las 21:00 se importa bien en Google Calendar y en Apple Calendar.
- Lighthouse móvil: Performance ≥ 90, Accessibility ≥ 95, Best Practices ≥ 95, SEO ≥ 90.
- La web funciona sin conexión tras la primera visita.
- «Publicar» se ejecuta de principio a fin en GitHub y publica en Pages. Si falla KulturKlik, la web anterior sigue en pie.

La marca (T) se ha puesto según los nombres de los tests. La última pasada completa de Lighthouse y de la importación del `.ics` no consta en el repositorio.

---

## 8. Pendientes

Prioridad: **A**, lo siguiente que conviene hacer; **B**, importante sin prisa; **C**, cuando haya ocasión.

| Pendiente | Prioridad | Fase sugerida | Notas |
|---|---|---|---|
| **«Ahora» medido en Deusto** | B | 9 | Las lecturas de hoy de la estación de Deusto (C039, sensor R0GB) dan 404 por la API, tanto agregadas como por hora (16-12-2026), así que el «ahora» es la previsión de la hora en curso. El modelo y la web ya admiten `origen: "medida"` con `estacion`. Hay que averiguar si las lecturas llegan con retraso, con otro método o con otro permiso de la clave, y añadir esa petición (dentro del límite de 8) |
| Vista **«Próximos días»** | A | 6 (la cierra) | Se dejó para un PR propio: una pestaña más cambia la navegación del móvil y merece su propio diseño |
| **Textos en euskera con `_revisar`** | B | — | **Las revisará el colaborador 43curious.** Quedan 202 textos con `_revisar` de 306 en `site/i18n/eu.json` (310 claves contando las cuatro listas; recontados con un script el 19-12-2026): `app.tagline`, `footer.tagline`, `status.stale`, `status.offline`, `status.cached`, `filters.previous`, `filters.next`, `badge.until`, `date.until`, `slot.started`, `empty.day`, `view.label`, `detail.call`, `detail.soldOut`, `detail.web`, `detail.loadError`, `detail.notFound`, `detail.copyFail`, `estado.aplazado.notice`, `estado.cancelado.notice`, `estado.agotado`, `map.noLocation`, `map.missing.one`, `map.missing.other`, `map.includePermanent`, `map.attribution`. **Nuevas en la fase 8 (pestaña «Planes»):** `tabs.label` («Atalak»), `tab.planes`, `tab.planes.short`, `plan.filters.label`, `plan.type.paseo`, `plan.kind.paseo`, `plan.circular`, `plan.climb`, `plan.startAt`, `plan.distance`, `plan.climbLabel`, `plan.altitude`, `plan.altitudeRange`, `plan.start`, `plan.end`, `plan.directions`, `plan.gpx`, `plan.dataSheet`, `plan.notFound`, `plan.loadError`, `plan.mapLabel`. **Nuevas con «Dónde estoy» y «Cerca de mí»:** `locate.button`, `locate.searching`, `locate.denied`, `locate.unavailable`, `locate.imprecise`, `locate.outside`, `locate.you`, `near.chip`, `near.chipRadius`, `near.title`, `near.off`, `near.privacy`, `near.note.zero`, `near.note.one`, `near.note.other`, `near.empty`, `near.widen`, `near.distanceSr`, `slot.soon`, `plan.near`. **Nuevas con los Imprescindibles:** `plan.type.imprescindible`, `plan.cat.museo`, `plan.cat.iglesia`, `plan.cat.arquitectura`; y los 40 nombres en euskera de `data/imprescindibles.json`. **Nuevas con el subselector y las fichas ampliadas:** `plan.cats.label`, `plan.cats.museo`, `plan.cats.iglesia`, `plan.cats.arquitectura`, `plan.web`, `plan.year`, `plan.by`, `plan.photo`, `plan.text`, `plan.readMore`, `plan.fragment`, `plan.loadingMore`, `plan.moreError`, `plan.wikipedia`, `plan.commons`, `plan.wikidata`. **Nuevas con el puente de mudanza:** `mudanza.app`, `mudanza.web`, `mudanza.cerrar`. **Nuevas con la nota de visitas:** `footer.stats`, `footer.statsLink`. **Nuevas con «Comer y beber»:** `plan.type.comer` («Jan-edan»), `plan.kind.comer`, `plan.cat.bar`, `plan.cat.restaurante`, `plan.cat.copas`, `plan.cats.bar`, `plan.cats.restaurante`, `plan.cats.copas`, `plan.why`, `plan.hours`, `plan.closed`, `plan.selection`, los siete días `plan.day.*` (abreviaturas «al.», «ar.», «az.», «og.», «or.», «lr.», «ig.»); `plan.cats.label` cambia a «Lekuen kategoriak»; y los nombres en euskera de los lugares de la cola que no lo traen de OSM ni de Wikidata (`{"texto", "_revisar": true}` en `data/imprescindibles.json`). Los extractos de Wikipedia en euskera no llevan `_revisar`: son textos de Wikipedia. **Nuevas con el tiempo y el selector de idioma (fase 9):** `lang.current`, `footer.sourceEuskalmet`, `footer.licenseEuskalmet`, `weather.title`, `weather.chip`, `weather.now`, `weather.measured`, `weather.forecastAt`, `weather.wind`, `weather.today`, `weather.tomorrow`, `weather.min`, `weather.max`, `weather.minSr`, `weather.maxSr`, `weather.degrees`, `weather.hours`, `weather.rain`, `weather.rainSr`, `weather.next`, `weather.source`, `weather.license`, `weather.issued`, `weather.updated`, `weather.unavailable`, `weather.toEuskalmet`, `weather.loading`, los 12 cielos `weather.sky.*` y los 16 rumbos `weather.wind.*` (con I, E, H y M). Los textos de la previsión no: son de Euskalmet. **Con el lema nuevo:** `app.tagline` y `footer.tagline` («Zer egin Bilbon»), y vuelven a revisión `app.title` y `app.description`; también el `og:description` de `site/index.html`, que no puede llevar la marca. **Con la fase 1 de idiomas (v38):** `content.translateHint`, `lang.en` y `lang.fr`. **Con el tiempo de madrugada (v39):** `weather.chipMax`, `weather.updatedYesterday` y `weather.updatedOn`. **Con el aviso de datos viejos (v42 y v46):** `status.staleEarly`. **Fuera de `eu.json`:** los tres textos del aviso de arranque fallido, escritos en `site/js/boot.js` |
| **Textos en inglés y francés con `_revisar`** | B | 9 | **Falta quién los revise.** Los 306 textos de `site/i18n/en.json` y los 306 de `site/i18n/fr.json` llevan `_revisar`. Las listas de fechas (`date.days`, `date.months`, `date.monthsGen`, `date.monthsShort`) no admiten marca y tampoco se han revisado. Los textos del aviso de arranque fallido en `site/js/boot.js` (inglés y francés) van en el propio fichero y no llevan marca. Revisión por una persona antes de quitar `_revisar` |
| **Fase 2 de idiomas: contenidos fijos en inglés y francés** | B | 9 | Títulos, descripciones, notas de Planes y textos de Wikipedia en inglés y francés cuando las fuentes o la curaduría los traigan; hoy se muestran en castellano con `lang="es"` y el aviso de traducir. Los extractos de Wikipedia en `en`/`fr` y el resto de campos del modelo de datos entran aquí |
| **Fase 2 de idiomas: filtro «Idioma del evento» con inglés y francés** | B | 9 | Añadir `en` y `fr` a `EVENT_LANGS` (`filters.js`), textos `idioma.en` y `idioma.fr` en los cuatro diccionarios y mapear los códigos `EN`/`FR` de KulturKlik al campo `idioma`; el filtro es el idioma del evento, no el de la web |
| **Fase 3 de idiomas: italiano y alemán** | C | 9 | Añadir `it` y `de`: diccionario `site/i18n/it.json` y `de.json`, opción en `.lang-menu`, códigos en `LANGS`, `SHELL`, `hreflang` y `sitemap.xml`, y textos del aviso de arranque en `boot.js`. No requiere cambios de arquitectura (§5.6) |
| **Fase 4 de idiomas: traducción automática de eventos** | C | 9 | **Decisión aparte, no aprobada.** Traducir títulos y descripciones de las fuentes a `en`/`fr` (u otros) con un servicio o modelo tendría coste, dudas de licencia y de privacidad; la web no llama a traductores externos. Solo se hará si se decide expresamente |
| **Recordar el lugar de un evento de KulturKlik** cuando desaparece el evento municipal con el que emparejaba | B | 7 | Hoy el lugar que aporta el XML solo se conserva si el feed municipal entero falla (§4.3). Si el feed responde pero ese evento ya no está (por ejemplo, era de varios días y el XML ya no lo trae), el evento de KulturKlik pierde el lugar |
| **Capa «En la calle»** con los actos de la capa Eventos de GeoBilbao que no están en KulturKlik ni en el XML (vía 3) | B | 7 | **A la espera de confirmar la licencia** de la capa (§2.4). Lo que se sabe: el 13-12-2026 eran 52 títulos nuevos (87 registros) de 108, como los Olentzeros de barrio, Bilbao Altxatuz o los mercados del Arenal. Hay que filtrar los no eventos con `pipeline/tools/clasificar_geobilbao.py` (la regla `clasificar()`), quitar lo que ya está en KulturKlik o en el XML, juntar los registros de un mismo acto y hacer legibles los títulos en mayúsculas. No hay euskera, descripción, enlace, precio ni categoría, y el solicitante no se publica nunca. Encajaría como sección discreta o solo en el mapa |
| **Arte urbano** en «Planes» | A | 8 | **Siguiente paso de la fase 8**, con los Imprescindibles ya hechos: las 167 obras de `ObrasArte` y las 6 rutas de `RutasObrasArte` (GeoBilbao, §2) como planes. Textos solo en castellano y en mayúsculas: hay que decidir cómo se muestran en euskera. Licencia de la capa sin comprobar |
| **Confirmar La Equitativa** (Imprescindibles) | B | 8 | Sus coordenadas, convertidas del RDF, no se han podido contrastar con OSM (los otros 25 lugares sin `lugares.json`, sí: entre 4 y 140 m). Las de Wikidata (P625, Q2917986) quedan a 16 m (importación de prueba del 14-12-2026): ayuda, pero no lo cierra. Pendiente de confirmación del usuario |
| **Bizkaia Aretoa sin QID** | C | 8 | No se ha encontrado su elemento en Wikidata: ficha corta (sigue así el 15-12-2026; los otros 39 tienen QID, ficha y foto) |
| **CRAI de la Universidad de Deusto** en los Imprescindibles | C | 8 | Por añadir con el editor (`pipeline/tools/editar_imprescindibles.py`), con coordenadas verificadas en OSM y su QID si lo tiene |
| **Página con todo ordenado por fecha** (icono de calendario) | C | — | Una vista que liste todos los eventos publicados, día a día, desde un icono de calendario |
| Eventos puntuales **sin ubicación** (CVCEPHOTO…) | C | — | No traen lugar en KulturKlik ni nombran ninguno. Desde el 15-12-2026 se pueden ubicar con una corrección a mano (`data/correcciones.json`, §4.5) si alguien comprueba el lugar en otra fuente. Los cuatro Candlelight del 19 y 20-12 tienen corrección hasta que caduquen; «Plot Twist» ya no sale y su corrección se quitó el 19-12-2026 |
| **Editor local de las correcciones** | C | 8 | Primera pieza de la futura administración: hoy `data/correcciones.json` se edita a mano. Un formulario local como el de los Imprescindibles (`editar_imprescindibles.py`) que busque el evento por título, elija el lugar de `lugares.json`, valide y avise de las caducadas |
| **Primera carga de «Comer y beber»** | A | 8 | El PR de las fichas de lugares (#45) ya está fusionado (fotos, editar y quitar): **volver a ejecutar `scripts/programar-macos.sh` en `~/Servicios/agenda-botxera`** (instala la tarea horaria de la cola) y abrir una incidencia «Nuevo lugar» por cada uno de los 7 lugares (Mugi, Cork, Epelde, Gatz, Taberna Basaras, Bilbao Berria y Residence; enlaces en `pipeline/tests/fixtures/enlaces-mapas.json`) como prueba de punta a punta. Probado el 15-12-2026 en un clon aparte con un remoto local: 6 de 7 emparejados con OSM a 3–6 m; Cork sin objeto en OSM (punto del enlace) |
| **Fotos de la cola con un iPhone de verdad** | B | 8 | Probado el 15-12-2026 con fotos sintéticas (JPEG con GPS y las 8 orientaciones EXIF, PNG y HEIC de `sips`) y con la descarga sin token de un adjunto público de GitHub (redirige al S3 de GitHub). Falta la primera foto real: subirla desde el iPhone en el formulario y comprobar que sale derecha y sin GPS (`exiftool` en `site/planes/fotos/`). Si iOS la sube en HEIC con la orientación solo en `irot`, revisar `exif_orientation` |
| **Enlaces cortos de Apple Maps** | C | 8 | `maps.apple/p/…` redirige, sin navegador, a `maps.apple.com/place?place-id=…` sin coordenadas (la página es HTML y no se lee; comprobado el 15-12-2026). La incidencia se queda abierta con el motivo. Habría que compartir desde Google Maps u OSM, o resolver el `place-id` con otra fuente |
| **Direcciones de la cola sin número** | C | 8 | Si ni el objeto de OSM ni el portal más cercano (misma calle, ≤ 25 m) dan número, la dirección es solo la calle. En la prueba del 15-12-2026, el portal completó los 5 que faltaban (Cork, Epelde, Basaras, Bilbao Berria y Residence), sin comprobarlos a pie de calle. Se puede corregir con el editor local o en OSM |
| **Fotos de los Imprescindibles sin hash** | C | 8 | Las 39 fotos de antes siguen como `planes/fotos/<id>.jpg`; pasan a `<id>-<hash>.jpg` la próxima vez que se importe con `--wikimedia` (sin `--solo`) |
| **Anotar el origen de las coordenadas de BBF** (Bilbao Berrikuntza Faktoria, Paseo Uribitarte 3) | C | 8 | El punto `[43.26469, -2.92681]` lo puso DeBilbao el 15-12-2026 (commit `70ba360`), pero la `nota` del lugar en `data/lugares.json` aún dice «Sin coordenadas» y no dice de dónde sale. AGENTS.md exige que las coordenadas estén verificadas y anotadas con su origen. Falta que DeBilbao diga el origen y que se corrija la nota |
| **Histórico diario de los datos en bruto** | C | 7 | Idea de la revisión inicial, sin hacer. Guardar cada día los XML y las páginas de KulturKlik ayudaría a depurar y a tener fixtures nuevas. **Propuesta, pendiente de que la apruebe el usuario:** guardarlos en una rama aparte, `datos-brutos`, que no se publica. Así no engordan `main` ni la web. «Sin histórico» (§1) se refiere a los eventos pasados en la web, así que no choca con ella |
| **Páginas HTML estáticas** para buscadores y vistas previas al compartir | C | 8 | Sin hacer. Hoy todo es una única página: compartir un evento enseña la vista previa genérica |
| **`<title>` según la vista** (y el evento abierto) | C | 8 | Sin hacer: `app.js` fija siempre `app.title` |
| **Calendario `.ics` suscribible** con todos los eventos | C | 8 | Sin hacer: hoy solo hay `.ics` por evento, generado en el cliente. Uno suscribible lo tendría que generar el pipeline |
| **Quitar las migraciones del cambio de nombre** (marzo de 2027) | C | — | La de las claves `agenda-bilbao:*` en `theme-init.js` y la baja del service worker de `/bilbao-agenda/` en `app.js`. Para entonces casi todos los usuarios habrán abierto la dirección nueva |
| **Quitar el puente de mudanza** (junio de 2027) | C | — | `checkMoved()`, `NEW_ORIGIN`, el aviso y `savedPreference()` en `app.js`; `?mudanza` en `sw.js`; `tema` en `theme-init.js`; `.moved` y `#moved-notice`; las claves `mudanza.*`; `https://agendabotxera.eus` en `connect-src`, y `test_mudanza.py`. A la vez que las migraciones del cambio de nombre, si coincide. Lista en el [informe](docs/informes/dominio-propio.md) §7 |
| **Iframes de YouTube → enlace** | C | — | SPECS §2.2 y §3.5 lo prometen, pero el saneador los quita. O se implementa con un test, o se quita la promesa |
| **`<h1>` en la página** | C | — | No hay ninguno. Detalle de accesibilidad |
| **GeoBilbao desde Actions** (403 desde el 19-12-2026) | A | — | Sin la capa Eventos, «Publicar» deja sin ubicación los eventos que ubicaba (4 el 19-12-2026). Propuesta: que el Mac suba también la capa en bruto a `data/ayuntamiento/` y `build_data.py --ayuntamiento` la lea de ahí, con la misma caducidad. Decide DeBilbao (§12, 19-12-2026) |
| **Aviso local en el Mac** si `actualizar.sh` termina con error | C | — | Una notificación de macOS (por ejemplo, con `osascript`) al fallar la tarea. Complementa la alerta de datos caducados (§4.6), que avisa por email horas después |

**Para el usuario, fuera del código:**

- **Solicitud a Open Data Bilbao:** que la agenda municipal incluya eventos futuros, y que se desbloquee el acceso automatizado (GitHub Actions).
- **Avisar a Open Data Euskadi** (opcional) de que la API de KulturKlik responde 404 a clientes que se identifican con su User-Agent (desde el 13-12-2026), por si no es intencionado.

**Preguntas abiertas:**

- Licencia de cada capa de GeoBilbao (en especial la capa Eventos, que ya se usa para ubicar), del calendario laboral y de la Agenda turística de Euskadi (§2).
- Si se aprueba la rama `datos-brutos` para el histórico de los datos en bruto (§8).
- Significado de los códigos de idioma `VI`, `OO` y `VS` de KulturKlik (§2.2).

---

## 9. Riesgos conocidos

| Riesgo | Mitigación |
|---|---|
| **Dependencia del Mac encendido.** Desde la fase 10, solo para el XML municipal: si el Mac está apagado, sin red o con la sesión cerrada, la agenda sigue al día con KulturKlik | «Publicar» genera la agenda cada hora en Actions y usa los ficheros municipales de `data/ayuntamiento/` hasta 7 días (§4.3). Los reintentos de las 10:30 y las 13:30 recogen las pasadas perdidas, y `actualizar.sh` se puede lanzar a mano desde otro ordenador. «Comprobar datos publicados» (§4.6) avisa por email si la agenda no se regenera y anota sin email que el XML municipal no es de hoy |
| **Bloqueo de `bilbao.eus`** a GitHub Actions y a la nube (403) | El Mac descarga el XML municipal y lo sube en bruto; Actions lo usa si tiene 7 días o menos (§4.3). La solicitud a Open Data Bilbao está pendiente (§8) |
| **Cambios de formato en KulturKlik** (campos, códigos, paginación) | Parseo tolerante, fixtures reales y validación antes de escribir. Si falla la descarga, no se publica y queda la última versión buena. Se pide por páginas de 100 sin depender de un límite. Los códigos desconocidos se publican como `null` |
| **Cambios de formato en el XML municipal** | Parseo tolerante y tests con fixtures. Respaldo con los datos guardados |
| **Incidente del 11-12-2026:** el repositorio se borró y se recreó a las 12:59 (hora de Madrid), con la historia reescrita y los commits sin firmar. La numeración de los PR volvió a empezar | Un clon anterior a esa hora no comparte historia con el actual. Para alinearlo, primero se comprueba que no tiene trabajo sin subir (`git status`, `git log origin/main..`, ramas locales) y después se ejecuta `git fetch && git reset --hard origin/main`. Desde el 12-12-2026, el *ruleset* «Proteger main» impide borrar `main` y hacer force push sobre ella (§4.6) |
| Nominatim no resuelve las direcciones municipales | `lugares.json` curado (OSM, GeoBilbao y lugares confirmados) y lista de lugares sin resolver en el log |
| Un lugar mal deducido o mal ubicado | Reglas estrictas: un único lugar nombrado y nunca en festivales, desfiles ni rutas (§4.5). Mejor sin ubicación que en el sitio equivocado |

---

## 10. Ideas sin plan

Ideas que no están en el plan (§7) ni en los pendientes (§8):

- Separar automáticamente los títulos del XML que agrupan varios eventos («… / …»).
- **Perfil de altitud de los paseos:** el GPX trae la altitud de cada punto; se podría dibujar el perfil en la ficha (SVG propio, sin librerías). Habría que guardar las altitudes en `planes.json`.

---

## 11. Glosario

- **KulturKlik:** agenda cultural de Euskadi del Gobierno Vasco, publicada en Open Data Euskadi. Es la fuente principal.
- **Feed:** cada uno de los ficheros XML o JSON que publica el Ayuntamiento. Por extensión, también las páginas del API de KulturKlik.
- **Fusión:** combinación de KulturKlik y el XML municipal. Si un evento está en los dos, gana KulturKlik y conserva la ficha municipal.
- **Índice y ficha:** `agenda.json`, con lo necesario para la lista y el mapa, y `eventos/<id>.json`, con el detalle, que se pide al abrir el evento.
- **Permanente:** evento que dura más de 30 días. Va en «Siempre disponible».
- **Varios lugares:** evento sin un lugar único (festival, desfile o programa municipal). No es un fallo de los datos.
- **Lugar deducido:** lugar asignado porque el título o la descripción nombran exactamente un lugar conocido.
- **GeoBilbao:** geoportal del Ayuntamiento, con capas WFS.
- **Tarea programada / tarea del Mac:** el LaunchAgent que descarga y sube el XML municipal en bruto y procesa la cola de lugares (§4.6). La agenda la genera «Publicar» en Actions.
- **Fixture:** fichero de muestra real que se usa en los tests.

---

## 12. Registro de decisiones

> Registro histórico: se añaden filas y no se reescriben. Las filas anteriores a la puesta al día del 12-12-2026 citan la numeración antigua de este documento:
> - el antiguo §2.1 («el feed solo trae lo de hoy») es el actual §2.1, reescrito;
> - los antiguos §7.1.1 a §7.1.3 (API, campos y solapamiento de KulturKlik) están ahora en §2.2;
> - el antiguo §7.1.4 («Plan por pasos») es la tabla de §7.1;
> - el antiguo §8 («Criterios de aceptación») es §7.5;
> - «AGENTS.md regla 5» sigue siendo la regla 5.

| Fecha | Decisión |
|---|---|
| 2026-12-10 | Fuente principal: XML ES. Textos EU: XML EU. JSON solo para los títulos, por su error de arrastre |
| 2026-12-10 | Web estática en GitHub Pages con actualización por GitHub Actions. Netlify descartado por el límite de créditos |
| 2026-12-10 | Interfaz bilingüe es/eu |
| 2026-12-10 | Sección «Siempre disponible» para eventos de más de 30 días |
| 2026-12-10 | Vistas Hoy / Mañana / Fin de semana, con nota sobre la limitación del feed |
| 2026-12-10 | Mapa con Leaflet + OSM. Geocodificación con `lugares.json` curado, caché y Nominatim |
| 2026-12-10 | Sin histórico |
| 2026-12-10 | Fase 1: se añade el JSON EU como cuarta fuente opcional. Sus ids coinciden con los del XML EU y recupera los espacios de los títulos en euskera |
| 2026-12-10 | Fase 1: las observaciones del XML vienen sin HTML. Se usa el HTML del JSON solo si su texto coincide exactamente con el del XML. Si no, se usa el texto del XML dividido en párrafos |
| 2026-12-10 | Fase 1: `enlaces` pasa a ser bilingüe `{es, eu}`, porque las URLs cambian según el idioma |
| 2026-12-10 | Fase 1: nuevo campo `horas_dia` para horarios distintos según el día («Día 10, 20:30. Día 11, 19:30/20:30») |
| 2026-12-10 | Fase 1: el pipeline descarta los eventos terminados (`fin < hoy`) y ordena la salida por (permanente, hora, título) para que los cambios diarios se lean bien en git |
| 2026-12-10 | Fase 2: parámetro de depuración `?ahora=AAAA-MM-DD[THH:MM]` para fijar la fecha y la hora del cliente (pruebas con fixtures). No aparece en la interfaz |
| 2026-12-10 | Fase 2: las traducciones dudosas se escriben en i18n como `{ "texto": "…", "_revisar": true }`; el resto, como texto plano |
| 2026-12-10 | Fase 2: «Ya empezados» = eventos con horas exactas (`HH:MM`, `horas_dia` o rango) cuyo último pase, o `hora_fin`, ya ha pasado. Los horarios descriptivos no se pliegan |
| 2026-12-10 | Fase 2: «Fin de semana» se agrupa por día (un evento de sábado y domingo sale en los dos; el contador cuenta eventos únicos). «Siempre disponible» se agrupa por categoría |
| 2026-12-10 | Fase 2: las pestañas y la ficha añaden una entrada al historial; los filtros y la búsqueda la sustituyen, para que «atrás» no recorra cada tecla |
| 2026-12-10 | Fase 2: los chips de categoría muestran cuántos eventos quedan con el resto de filtros. En la fila rápida del móvil se ocultan las categorías sin eventos |
| 2026-12-10 | Fase 2: el modo oscuro automático (`prefers-color-scheme`) ya funciona; el conmutador manual queda para la fase 4. La ficha ya enlaza a la ficha oficial, al programa y a los teléfonos; `.ics`, compartir y cómo llegar, en la fase 4 |
| 2026-12-10 | Fase 3: Leaflet 1.9.4 (la última estable; la 2.0 sigue en beta), copiado sin modificar en `site/vendor/leaflet/` y guardado byte a byte (`-text` en `.gitattributes`). Se carga solo al mostrar un mapa |
| 2026-12-10 | Fase 3: `lugares.json` guarda por lugar `alias`, `coords`, `distrito` y `osm` (el elemento de OSM con el que se verificó). `coords: null` = pendiente de curar: no se consulta a Nominatim. Sin verificar quedan Jazzon Aretoa, Hika Ateneo, ALEA Elkartea y la parroquia Birjinetxe de Txurdinaga |
| 2026-12-10 | Fase 3: Nominatim, como máximo 30 peticiones por ejecución. Se prueba la dirección con CP y, si falla, una variante con las partículas recolocadas («Muelle Merced de la 1» → «Muelle de la Merced 1»). Se exige el mismo CP. Las consultas fallidas también se cachean |
| 2026-12-10 | Fase 3: el mapa muestra lo mismo que la lista. Los permanentes se añaden con la casilla «Incluir lo que está siempre disponible» (`perm=1`). En móvil y tablet, `modo=mapa` cambia la lista por el mapa |
| 2026-12-10 | Fase 3: de 1024 a 1439 px, lista y mapa con los filtros en la fila de chips. A partir de 1440 px, también la barra lateral de filtros |
| 2026-12-10 | Fase 3: la atribución del mapa cita también la fuente de los datos, porque en el modo mapa del móvil no se ve el pie. En modo oscuro, las teselas se oscurecen con un filtro CSS. El minimapa de la ficha es decorativo (`aria-hidden`): la dirección ya va en texto |
| 2026-12-10 | Fase 4: el `.ics` incluye la definición VTIMEZONE de Europe/Madrid y `GEO` si hay coordenadas. Los eventos de varios días se exportan como rango de días completos (DTEND exclusivo) |
| 2026-12-10 | Fase 4: «Cómo llegar» abre Google Maps en modo ruta con las coordenadas o, si no las hay, con la dirección postal. En Android usa `geo:`. Sin coordenadas ni dirección, el botón no aparece (no se busca por el nombre del lugar) |
| 2026-12-10 | Fase 4: «Compartir» comparte `?lang=xx#/evento/<id>`, sin los filtros. Sin Web Share, copia el enlace y avisa con un mensaje breve |
| 2026-12-10 | Fase 4: el conmutador de tema (botón de la luna) alterna entre claro y oscuro y se guarda en `localStorage`. Hasta que se pulsa, se sigue el sistema. Se aplica con `js/theme-init.js` en `<head>`, porque la CSP no permite scripts en línea |
| 2026-12-10 | Fase 4: el service worker sirve la estructura de la app desde la caché y la revalida en segundo plano (un despliegue se ve en la visita siguiente). `agenda.json` va primero a la red y, si falla, sale de la caché marcado con `X-Agenda-Origen: cache`. Las teselas no pasan por el SW. Al cambiar la lista de ficheros hay que subir `VERSION` en `sw.js` |
| 2026-12-10 | Fase 4: iconos de la PWA (192, 512, maskable y apple-touch) generados a partir del favicon SVG |
| 2026-12-10 | Fase 5: si el feed ES falla, el workflow publica igualmente `site/` con los últimos datos buenos (así un push de código a `main` no se queda sin desplegar) y marca la ejecución en rojo con un job final `check-data` |
| 2026-12-10 | Fase 5: la URL pública (`https://debilbao.github.io/bilbao-agenda/`) está fija en `index.html` para los `hreflang` absolutos y Open Graph. Con dominio propio hay que cambiarla allí |
| 2026-12-10 | Fase 5: actions oficiales en su versión mayor actual (checkout v7, setup-python v7, configure-pages v6, upload-pages-artifact v5, deploy-pages v5) |
| 2026-12-10 | Publicación: el servidor del Ayuntamiento devuelve 403 a GitHub Actions en todo el dominio, con cualquier User-Agent (cortafuegos F5 Distributed Cloud). No se intenta saltar el bloqueo. Hasta que se resuelva, **actualización manual** con `scripts/actualizar.sh` desde un ordenador: si `fecha_feed` ya es hoy no hace nada; si no, regenera, hace commit y push a `main`. El workflow pasa a solo tests y publicación (sin cron). La versión programada queda en el commit `15a0991` |
| 2026-12-10 | Descartado un botón de actualización en la propia web: el feed no tiene CORS, un proxy sería un tercero en tiempo de ejecución, y escribir en el repo exigiría publicar un token de GitHub |
| 2026-12-10 | Estilo «botxero», validado con un boceto: rojo La Salve `#C0141B` como color principal (oscuro `#FF7A70`), fondo gris neutro, rojo oscuro `#8F0F14` para títulos de sección y «gratis»; sin verde dominante para no evocar la ikurriña. Música pasa a frambuesa `#AD1457` para no confundirse con la marca |
| 2026-12-10 | Tipografía de títulos Big Shoulders Display 800 (OFL), subconjunto latino woff2 de 14 KB alojado en `site/fonts/`: marca, títulos de sección y horas de las tarjetas. El texto corrido sigue con las fuentes del sistema |
| 2026-12-10 | Logo: el botxo (montes asimétricos y la ría cruzando abajo) dentro de un círculo. La versión con puente y ría horizontal se descartó porque en rojo parecía una cara. Lema «Qué hacer hoy en el botxo» / «Zer egin gaur botxoan» (a revisar), solo en escritorio |
| 2026-12-10 | Skyline de la ría (Carola, Euskalduna, Guggenheim, La Salve, Zubizuri, funicular, Arriaga), dibujo propio en el sprite: en el pie desde tablet; en el móvil, fondo muy tenue de la cabecera. Los textos con humor bilbaíno quedan pendientes de decidir |
| 2026-12-10 | El repositorio pasa de `bilbao-agenda-claude` a `bilbao-agenda`: la web se publica en `https://debilbao.github.io/bilbao-agenda/`. Actualizados `index.html` (hreflang y Open Graph), el `User-Agent` del pipeline, `actualizar.sh` y el README |
| 2026-12-10 | Licencia MIT (a nombre de DeBilbao) para el código y los dibujos propios. No cubre los datos del Ayuntamiento (CC BY 3.0 ES), ni Leaflet (BSD-2) ni la tipografía (OFL), como se indica en `LICENSE` |
| 2026-12-11 | Fase 6: KulturKlik (API de Open Data Euskadi, CC BY 4.0) pasa a ser la fuente principal de la agenda. El XML municipal queda como complemento (permanentes y programas municipales). Plan en §7.1 |
| 2026-12-11 | Fase 6: las coordenadas de KulturKlik son las del municipio y no se usan nunca como ubicación. Los lugares se geocodifican por `establishmentEs` con `lugares.json` y Nominatim |
| 2026-12-11 | Fase 6: las fechas de KulturKlik (`…T00:00:00Z`) se leen como fecha local, sin convertir de zona |
| 2026-12-11 | Fase 6: «(APLAZADO)» y «(CANCELADO)» se quitan del título y pasan a un campo `estado` que la interfaz muestra como aviso |
| 2026-12-11 | Fase 6: fusión con el XML. Se empareja por fecha + hora + lugar y después por el parecido del título. Si empareja, gana KulturKlik y se añade el enlace a la ficha municipal. Un evento agrupado del XML puede emparejar con varios de KulturKlik |
| 2026-12-11 | Fase 6: se descarga el mes actual y el siguiente, en páginas de 100 recorriendo `totalPages`, y se publica de hoy a 30 días. No se observó límite de `_elements` (con 1000 llegaron los 405 eventos de diciembre), pero no se depende de ello |
| 2026-12-11 | Fase 6: los códigos de idioma `VI`, `OO` y `VS` no están documentados en el descriptor. Se publican como `idioma: null` hasta verificarlos |
| 2026-12-11 | Fase 6: imágenes con hotlink desde `opendata.euskadi.eus` como excepción documentada a «nada de terceros en tiempo de ejecución» (CSP `img-src`, carga diferida). AGENTS.md regla 5 se actualizará en el paso 5 |
| 2026-12-11 | Fase 6: workflow temporal para comprobar si GitHub Actions llega a `api.euskadi.eus`. Si llega, Actions descarga KulturKlik a diario y `actualizar.sh` aporta el XML municipal en bruto para recombinar |
| 2026-12-11 | Fase 6, paso 6: GitHub Actions **sí llega** a `api.euskadi.eus` y a `opendata.euskadi.eus` (HTTP 200); el feed municipal sigue dando 403 como control. Se aplica la variante «si llega» de §7.1.4 |
| 2026-12-11 | Fase 6, paso 1: módulo `pipeline/kulturklik.py`. Un fallo en cualquier página aborta la descarga completa (no hay agenda a medias); si `totalItems` no cuadra con lo recibido, solo se avisa. Más de 50 páginas por mes se rechaza. Los eventos que cruzan de mes se deduplican por `id`. Con `--out-dir` guarda las páginas en bruto (`kulturklik-AAAA-MM-pN.json`) con escritura atómica |
| 2026-12-11 | Fase 6, paso 1: fixtures reales del 11-12-2026 en `pipeline/tests/fixtures/kulturklik/` (diciembre 5 páginas, enero 2; 3,2 MB). Con hoy = 11-12: 603 descargados, 68 repetidos entre meses, 190 fuera de ventana, 345 publicables |
| 2026-12-11 | Fase 6, paso 2: si KulturKlik falla, no se publica (código 1) y la web sigue con los últimos datos buenos. Publicar solo el XML dejaría la agenda en una veintena de eventos. Qué hacer si falla el XML y KulturKlik no se decide en el paso 6 |
| 2026-12-11 | Fase 6, paso 2: reglas de emparejamiento. El evento de KulturKlik debe empezar dentro de las fechas del XML (un día de margen antes del inicio y después del fin, nunca pasado el último día). Lugar distinto = no empareja. Se acepta con título ≥ 0,6 y mismo lugar; con título ≥ 0,85 sin lugar (si el título es una sola palabra, además la misma hora); o, como emparejamiento débil marcado ⚠️ en el log, con mismo lugar, mismo día y misma hora aunque el título no se parezca («Etzakit» / «Etzatik»). Si el XML no trae lugar, se toma el de sus parejas ya confirmadas (teatro del Pabellón 6). Se ignoran palabras genéricas (concierto, taller, presentación, libro, Navidad…) |
| 2026-12-11 | Fase 6, paso 2: al emparejar, el evento de KulturKlik recibe la `ficha_url` municipal y, si le faltan, la dirección, el lugar y el distrito del XML (son datos del mismo evento). El evento del XML deja de publicarse |
| 2026-12-11 | Fase 6, paso 2: tipos de KulturKlik mapeados de forma provisional a las categorías actuales (Concierto → música, Teatro y Danza → teatro-danza, etc.; Cine, Bertsolarismo, Feria, Concurso, Festival, Otro y Fiestas → otros) hasta el paso 3 |
| 2026-12-11 | Fase 6, paso 2: los títulos de KulturKlik solo se limpian (estado, «Entradas», sufijo de fecha o de lugar entre paréntesis); no pasan por `clean_title`, que separaría «"…?"». Los idiomas VI, OO y VS se publican como null |
| 2026-12-11 | Fase 6, paso 2: con las fixtures (hoy = 10-12), 12 eventos del XML emparejan con 19 de KulturKlik (2 débiles: Etzatik y la presentación de Bidebarrieta), 17 del XML se publican tal cual y salen 372 eventos. `agenda.json` pasa de 26 KB a 1,96 MB (437 KB con gzip): no se publica hasta partirlo (paso 4). Solo 68 eventos tienen coordenadas: hay que ampliar los alias de `lugares.json` con los lugares de KulturKlik |
| 2026-12-11 | Fase 6, paso 3: mapeo de los 16 tipos de KulturKlik (tabla en §3.4). Feria, Concurso y Otro van a `otros`: la feria de publicaciones BALA no es una fiesta. Las entradas que empiezan por «Programa» / «Egitaraua» y no traen lugar son `festival`, salvo las de tipo Fiestas (Santo Tomás). Con las fixtures, `otros` baja de 75 a 38 eventos |
| 2026-12-11 | Fase 6, paso 3: colores nuevos, con el mismo tono en claro / oscuro: cine sepia `#6b3724` / `#cf9681`, bertsolarismo oliva `#4e6024` / `#d5e3b5`, fiestas dorado `#7b730a` / `#f2e85f`, festival ciruela `#60245a` / `#f25fe3`. Elegidos para maximizar la diferencia con los existentes (ΔE mínimo de la paleta: 24 en claro, 25 en oscuro, igual que antes). Iconos de dibujo propio: película, bocadillo con versos, banderines y carpa |
| 2026-12-11 | Fase 6, paso 3: `test_categories.py` comprueba que cada categoría del pipeline tiene chip, color en los tres bloques del CSS, icono y texto es/eu, y que todos los colores pasan AA: 4,5:1 sobre la tarjeta (texto de categoría, número del marcador) y 3:1 sobre el chip activo (icono y ✓). La validación de `agenda.json` rechaza categorías desconocidas |
| 2026-12-11 | Fase 6, paso 4 (1.ª tanda): `agenda.json` se parte en índice + una ficha por evento (`site/data/eventos/<id>.json`), elegido por el usuario frente a un único fichero de detalles o 16 trozos. Con las fixtures: índice de 246 KB (27 KB con gzip, como el `agenda.json` actual) y fichas de 4,5 KB de media (la mayor, el programa de Navidad, 100 KB). Formato versión 2 |
| 2026-12-11 | Fase 6, paso 4: la búsqueda mira el título, el lugar, la dirección, el organizador y el distrito, en las dos lenguas; ya no las descripciones, que están en las fichas (decisión del usuario). Por eso `organiza` se queda en el índice |
| 2026-12-11 | Fase 6, paso 4: la ficha se pinta en dos tiempos: al abrirla, con los datos del índice; al llegar `eventos/<id>.json`, se rellena la zona `.detail__more` (acciones, descripción, organizador, enlaces) y se devuelve el foco al botón donde estaba. Si falla, aviso con «Reintentar». Si el índice trae las fichas dentro (formato 1, quizá guardado sin conexión), se usan sin descargar |
| 2026-12-11 | Fase 6, paso 4: el service worker (`VERSION` v3) trata las fichas como `agenda.json` (primero la red; sin conexión, la copia guardada). Sin conexión solo se ven las fichas ya abiertas. Al llegar un índice nuevo borra de la caché las fichas de eventos que ya no están. `actualizar.sh` añade `site/data` entero con `git add -A` (fichas nuevas y borradas) |
| 2026-12-11 | `lugares.json` crece con los lugares de KulturKlik: 41 lugares nuevos y alias para Kafe Antzokia, Santana 27 e Itsasmuseum, con las coordenadas que da OpenStreetMap (Nominatim, buscando el nombre del lugar dentro de Bilbao; elemento OSM y dirección en cada entrada). Solo se han añadido los que coinciden sin duda; los que tienen un resultado dudoso o ninguno se quedan sin coordenadas hasta revisarlos a mano. El distrito de Irala es «Rekalde» (no aparecía hasta ahora en el feed) |
| 2026-12-11 | Feed municipal caído (503 durante horas el 11-12) y KulturKlik bien: se publica igualmente, decisión del usuario. Se usan KulturKlik y los eventos municipales de la última publicación, quitando los terminados, y los eventos de KulturKlik conservan la ficha, el lugar y el distrito que les había añadido el XML. Si esa publicación tiene más de 7 días, o no existe, se publica solo KulturKlik. Si falla KulturKlik, no se publica nada, como antes. La raíz guarda `fecha_ayuntamiento`. `actualizar.sh` vuelve a intentarlo, aunque ya se haya publicado hoy, si los datos municipales no son de hoy. Sustituye a la regla del paso 2 de que sin XML no se publica |
| 2026-12-12 | Barra de filtros entre 1024 y 1439 px (con mapa y sin panel lateral): el buscador y los chips van en una sola fila, fija bajo la cabecera, que ocupa lista y mapa (ancho con `100cqw` sobre `.layout`). `app.js` mide las alturas reales de la cabecera y de la barra (`--topbar-h`, `--filterbar-h`) con `ResizeObserver`; el mapa y los títulos de sección se pegan debajo. En el móvil y desde 1440 px la disposición no cambia |
| 2026-12-12 | Orden de la fila de chips, por utilidad y en todos los anchos (móvil, tablet y la barra de 1024–1439 px): Gratis, Música, Teatro y danza, Cine, Exposiciones, Infantiles, Festivales, Fiestas, Cursos y talleres, Conferencias, Bertsolarismo, Programas, Otros (`QUICK_ORDER` en `filters.js`). Se pinta en el DOM en ese orden, no con `order` del CSS, para que el tabulador siga el orden visual. El panel completo sigue el orden de `CATEGORIES`. Desde 1440 px la fila no se ve (los filtros están en el panel lateral) |
| 2026-12-12 | La fila de chips se arrastra con el ratón (`js/dragscroll.js`): a partir de 6 px de movimiento es un arrastre y el clic al soltar se anula; por debajo, es un clic normal. La rueda vertical la desplaza en horizontal y, al llegar al final, deja desplazar la página. En táctil y con el trackpad en horizontal, desplazamiento nativo. Degradado solo en el lado por el que queda contenido. Solo entre 1024 y 1439 px. `sw.js` pasa a `VERSION` v4 por el fichero nuevo |
| 2026-12-12 | Actualización programada en un Mac siempre encendido: `scripts/programar-macos.sh` instala un LaunchAgent (`io.github.debilbao.bilbao-agenda`) que ejecuta `actualizar.sh` a las 7:30, 10:30 y 13:30. Las de las 7:30 y las 10:30 van sin `--forzar` (la segunda es un reintento) y la de las 13:30 con `--forzar`, para recoger los eventos que el Ayuntamiento añade por la mañana (decisión del usuario). Como launchd no admite argumentos distintos por hora, hay un solo LaunchAgent y el envoltorio `--ejecutar` añade `--forzar` desde las 13:30 (hora del Mac). Así, una pasada atrasada por el reposo o un `--probar` después de esa hora también fuerzan. Se ejecuta desde un clon dedicado fuera de las carpetas protegidas por macOS (se recomienda `~/Servicios/bilbao-agenda`), en `main` y con identidad de git local. Antes de instalar, comprueba con `git push --dry-run` que el push funciona sin terminal y con el `PATH` de la tarea. Opciones `--probar` (la lanza con `launchctl kickstart` y enseña el registro) y `--quitar`. Registro en `~/Library/Logs/bilbao-agenda.log`, recortado a 5000 líneas |
| 2026-12-12 | Se borra el workflow temporal «Diagnóstico KulturKlik» (`.github/workflows/diagnostico-kulturklik.yml`), que debía quitarse al cerrar la fase 6. Ya cumplió su función: comprobó en el paso 6 que GitHub Actions llega a `api.euskadi.eus` (§12, 11-12-2026). Queda solo el workflow «Publicar» (`update.yml`) |
| 2026-12-12 | `lugares.json` suma 12 lugares. Seis, verificados en OSM (Nominatim): Hika Ateneo (antes pendiente, ahora con el alias «Hika Ateneo (Bilbao)»), La Esperanza / Zazpikale, El Arenal, Centro Municipal de Santutxu, Centro Municipal de Abando (Barrainkua) y el Institut français de Bilbao (este, para deducir lugares). Otros seis, de GeoBilbao (fila siguiente): Bibliotecas de Begoña, Otxarkoaga y Zurbaranbarri y Centros Municipales de Rekalde, San Francisco y Castaños. Se quedan fuera, por no estar en ninguna de las dos fuentes o tener un resultado dudoso: Plaza Santiago (en OSM solo está la catedral, y hay otra «Santiago plaza» en Atxuri), Salón Indautxu, Galería Marra, Sala Ondare, Museo del Nacionalismo Vasco, SC Gallery y Sala URIBITARTE40. Campo opcional `nombre_eu`, que se usa cuando el lugar se deduce del texto |
| 2026-12-12 | **GeoBilbao** (geoportal del Ayuntamiento) como fuente de coordenadas de equipamientos municipales. Sus capas se sirven por WMS y por **WFS** desde `https://www.geobilbao.eus/geobilbao/Main?gsservice=ls&gsrequest=WFS&idservice=BilbaoTik_Geobilbao&service=WFS` (WFS 2.0; `GetFeature` admite `outputFormat=application/json` y `srsName=EPSG:4326`, con lon/lat). Capas usadas: `Bibliotecas` (Turismo y Ocio → Cultura → Bibliotecas; polígonos de los edificios: se toma el centroide; atributos `ID`, `NOMBRE_ES`, `DIRECCION`, `CODIGO_POSTAL`) y `CentrosCivicos` (Servicios para la ciudadanía → Centros municipales; puntos; atributos `Id`, `Nombre`). El árbol de capas está en `https://www.geobilbao.eus/geobilbao/api/maps/GEOBILBAO_Map?type=layers`. En `lugares.json`, estos lugares llevan `"fuente": "geobilbao"`, `capa` e `id_geobilbao` en vez de `osm`. Como comprobación, los Centros Municipales de Santutxu y Abando, añadidos desde OSM, quedan a 14 m y 7 m de sus puntos de GeoBilbao. Se usará en la fase 7 |
| 2026-12-12 | «Varios lugares» / «Hainbat leku» (`varios_lugares: true`). Solo para eventos sin lugar ni dirección: cualquier evento de categoría festival (decisión del usuario: con la regla tal cual, FAKA también entra); los desfiles, recorridos y kalejiras («Desfile Olentzero y Mari Domingi … (recorrido y recepción)»); y los programas municipales (categoría `programas`), como la Red de Caminantes. Las rutas no: cada entrada de la Ruta de los Belenes es una parada con su propio lugar. No es un fallo de los datos: la tarjeta y la ficha lo dicen con el icono de ruta, y no cuentan en el aviso «N eventos no tienen ubicación en el mapa» |
| 2026-12-12 | Lugar deducido (`lugar_deducido: true`): a un evento de KulturKlik sin `establishmentEs` (y sin lugar aportado por el XML) se le asigna el lugar de `lugares.json` que nombren su título o su descripción, en ES o EU, como palabras completas y con los alias, si nombran **exactamente uno**. Con varios o ninguno se queda sin lugar. Si un alias está dentro de otro más largo, solo cuenta el largo. No se deduce en los eventos de varios lugares ni en los desfiles, recorridos y rutas, cuyo texto nombra sitios de paso (el desfile de Olentzero habría caído en el Teatro Arriaga). Los lugares con `"deducir": false` (el Ayuntamiento, que sale como organizador, y El Arenal, que sale como referencia: «la iglesia de San Nicolás, en el Arenal») cuentan para ver si hay varios, pero nunca se eligen. El lugar deducido no se guarda como dato del XML para el respaldo de feed caído. El log lista cada deducción |
| 2026-12-12 | Con los datos reales del 12-12 (61 eventos hoy), los eventos de hoy sin ubicación bajan de 21 a 7. Hay 6 de «Varios lugares» (Red de Caminantes; programas de Mendi Film Festival y Zinetika; Zinetxiki; entrada general de Conciertos Corales; FAKA) y 2 con lugar deducido (sesión Zinekin → Institut français; Peiremans+ → Kafe Antzokia). El resto se resuelve con los lugares nuevos y con datos que KulturKlik ha completado a lo largo del día. Quedan sin ubicación «Plot Twist», dos Candlelight y CVCEPHOTO (sin lugar ni mención), «ZARANDEO» (Galería Marra, sin verificar), Mentalismo (Sala Kontainer) y un concierto coral (parroquia de Otxarkoaga), estos dos últimos con lugares que aún no están en `lugares.json` |
| 2026-12-12 | `lugares.json` suma tres lugares confirmados por el usuario, que conoce la zona (campo `confirmado_por: "usuario"`), con los alias exactos del feed y coordenadas de OSM (Nominatim). **Galería Marra** = Marra Gunea, calle Labayru 19 (`node/13828457375`, coincide con el portal 19). **Sala Kontainer**, calle Jon Arrospide 11, 1.º: la dirección no da un punto claro (el edificio industrial con ese número mide unos 140 × 62 m y el nodo del portal 11 queda unos 50 m fuera de él); el usuario eligió el centro del edificio (`way/112166173`). **Parroquia de los Santos Justo y Pastor** (Otxarkoaga): la iglesia de OSM (`way/298482555`) lleva la dirección Zizeruena 2; la plaza Kepa Enbeita «Urretxindorra» 1, que da el usuario, está al lado (unos 40 m). Con los datos de las 10:50, los eventos de hoy sin ubicación quedan en 5 de 59, los cinco sin lugar en KulturKlik ni ninguno nombrado en el texto. Los eventos de Kontainer y de la parroquia de las 10:36 ya no están en el feed de las 10:50, así que hoy solo se nota el de la Galería Marra |
| 2026-12-12 | Créditos de las dos fuentes en la web. **Pie:** «Datos: Ayuntamiento de Bilbao — Open Data (CC BY 3.0 ES) · KulturKlik — Gobierno Vasco (CC BY 4.0)», con enlace a cada catálogo (KulturKlik: `https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/`) y a cada licencia. Los enlaces de licencia no se parten (`white-space: nowrap`). **Aviso:** «Web no oficial, sin relación con el Ayuntamiento de Bilbao ni con el Gobierno Vasco». **Mapa:** OSM completo y las dos fuentes abreviadas («Ayto. de Bilbao» / «Bilboko Udala», «KulturKlik») con su licencia; la atribución sigue citando los datos porque el pie no se ve en el modo mapa del móvil. A 390 px ocupa dos líneas (33 px, el 7 % del mapa) con letra de 11 px, y las licencias usan espacios no separables para no partirse; a 1280 px, una línea |
| 2026-12-12 | La atribución del mapa usaba el fondo blanco de `leaflet.css` en modo oscuro, con el texto claro del tema: casi no se leía. El selector propio sube de especificidad (`.leaflet-container .leaflet-control-attribution.leaflet-control`) y los enlaces usan `--primary` |
| 2026-12-12 | `app.description` (meta, `manifest.webmanifest`) cita las dos fuentes: «… Datos abiertos de KulturKlik (Gobierno Vasco) y del Ayuntamiento de Bilbao. Web no oficial.» El manifest lleva el texto en castellano, como su `lang` |
| 2026-12-12 | Nota de «Mañana» y «Fin de semana» (`note.limited`): ya no dice que solo se conoce lo de hoy, porque KulturKlik trae 30 días. Pasa a ser una nota discreta (`note--plain`, sin icono ni enlace a «Siempre disponible»): «Aquí está todo lo anunciado hasta hoy. Algunas actividades del Ayuntamiento se publican el mismo día, así que puede haber alguna más.» Se quitan `note.goSiempre` y sus estilos. `sw.js` pasa a `VERSION` v5 |
| 2026-12-12 | README reescrito para las dos fuentes: captura en `docs/captura.png` (fuera de `site/`, 1600 px y paleta de 160 colores: 395 KB), una subsección por fuente, fusión, origen de las coordenadas (OSM, GeoBilbao y lugares confirmados por el usuario) y actualización automática en el Mac. El precio, las entradas, las imágenes y los avisos de aplazado o cancelado figuran como «en camino»: el pipeline los descarga, pero la web aún no los muestra (§7.1.4, pasos 4 y 5) |
| 2026-12-12 | Cierre de la fase 6 (paso 4, 2.ª tanda, y paso 5). «Próximos días» se deja para otro PR (decisión del usuario: una pestaña más cambia la navegación del móvil y merece su propio diseño) |
| 2026-12-12 | **Precio.** En la ficha, fila «Precio» con el texto tal cual (desde el índice, sin esperar a la ficha). En la tarjeta, etiqueta solo si es un importe breve en euros (hasta 14 caracteres, con cifra y «€»: «15 €», «15 / 18 €») y el evento no es gratis, porque «Gratis» ya tiene su etiqueta; «Consultar», «Tarifas del museo» o las tarifas largas solo se ven en la ficha. La etiqueta lleva «Precio:» oculto para lectores de pantalla |
| 2026-12-12 | **Entradas.** Botón «Comprar entradas» / «Erosi sarrerak», el primero de las acciones de la ficha y con el estilo principal (el de «Añadir al calendario» pasa a secundario cuando hay entradas). Usa `entradas_url` de la lengua de la interfaz y, si falta, la otra. Un evento cancelado no muestra el botón |
| 2026-12-12 | **Aplazado / Cancelado.** Etiqueta en la tarjeta y en la ficha, la primera de la fila y con texto (no solo color): aplazado en los colores de aviso (`--warn-*`), cancelado en rojo lleno. La ficha añade un aviso bajo el título: «Evento aplazado. Consulta la nueva fecha en la web del organizador.» / «Evento cancelado.» Icono nuevo `i-alert` (dibujo propio) |
| 2026-12-12 | **Imágenes (paso 5).** La ficha muestra la primera imagen de `imagenes` que empiece por `https://opendata.euskadi.eus/`, tras las acciones y antes de la descripción, entera (`object-fit: contain`, alto máximo 24rem). `loading="lazy"`, `decoding="async"` y `referrerpolicy="no-referrer"`. Texto alternativo «Imagen del evento «título»», porque KulturKlik no da descripción de la imagen. Si no carga, se quita la figura entera. La CSP añade `https://opendata.euskadi.eus` a `img-src`; el service worker no la cachea (solo atiende su propio origen). AGENTS.md regla 5 recoge la excepción |
| 2026-12-12 | **Exposiciones en «Hoy».** Salen de las franjas y van en su propia sección, «Exposiciones» / «Erakusketak», tras las franjas y antes de «Ya empezados», ordenadas por fecha de fin (decisión del usuario). En «Mañana» y «Fin de semana» no cambia nada |
| 2026-12-12 | La ficha escribía «null» como texto cuando faltaban la descripción, el organizador o los enlaces (`Element.append` convierte `null` en texto). Ya pasaba antes; ahora se filtran las partes vacías. `sw.js` pasa a `VERSION` v6. `build_data.py --help` describe el comportamiento actual cuando falla el feed municipal. En `eu.json`, `note.limited` dice «baliteke beste batzuk egotea» y pierden la marca `_revisar` esa clave, `app.description` y `footer.unofficial` (revisadas por el usuario) |
| 2026-12-12 | Nueva captura del README (`docs/captura.png`, de las 11:31): 1600 × 725 px y paleta de 256 colores, 310 KB. Mismo contenido (lista de hoy, barra de filtros y mapa), así que el texto alternativo no cambia |
| 2026-12-12 | Puesta al día de AGENTS.md, CLAUDE.md y SPECS (§1–§11) para retomar el proyecto sin contexto previo. La misión pasa a ser un mapa-guía con tres momentos (Ahora, Estos días, Planificar la visita). §2 recoge el inventario de fuentes (en uso, previstas y descartadas), §7 el plan con las fases 7 y 8, y la nueva §8 los pendientes; los criterios de aceptación pasan a §7.5 y los detalles del API de KulturKlik a §2.2. La verificación estándar pasa a 390, 1024 o 1280 y 1500 px. Encontrado al revisar: la ficha no enlaza `web_url` (anotado en §8) |
| 2026-12-12 | Fuentes previstas con URL, formato y licencia conocidos (calendario laboral de Euskadi, Lugares de interés turístico de Bilbao, Agenda turística de Euskadi); lo no verificado queda como «sin comprobar». GeoBilbao: cartografía base CC BY 4.0 (IGN y Ayuntamiento) y datos de capa probablemente CC BY 3.0 ES, sin comprobar capa por capa. Los comentarios del código que citaban §7.1.x apuntan ya a la numeración nueva. Histórico de datos en bruto: propuesta de rama aparte `datos-brutos`, sin publicar, pendiente de aprobación |
| 2026-12-12 | **Entradas agotadas** como estado `agotado`: «AGOTADAS», «AGOTADO», «SOLD OUT» o «AGORTUTA» en el título o el precio, solo si la marca va sola (todo el texto, entre paréntesis o corchetes al principio o al final, o tras un guion). Se quita del título y del precio (`15 € (AGOTADAS)` → `15 €`). Un pase agotado de varios (`27 / 32 € (viernes AGOTADAS)`, caso real de las fixtures) no marca el evento y deja el precio tal cual. Un título que es solo la palabra («Sold Out») se conserva. Con varios estados gana el más grave (cancelado > aplazado > agotado). Etiqueta «Agotadas» / «Agortuta» con borde y texto en el color del texto; sin aviso bajo el título. El botón de entradas pasa a «Agotadas · ver en la web», secundario, porque la web de venta puede haber liberado entradas. **Web del evento:** la ficha enlaza `web_url` tras las entradas con el texto «Web del evento» / «Ekitaldiaren webgunea», en lugar de «web del organizador», porque la URL de KulturKlik es a veces la del teatro o la sala, la de una plataforma de venta (Fever, reservaentradas) o un PDF. Si coincide con la de compra (pasa en 111 de los 333 eventos con las dos en las fixtures), solo se muestra el botón de entradas. **Imagen** decorativa (`alt=""`); se quita `detail.imageAlt`. Workflow «Tests» (`tests.yml`) en cada PR contra `main`, con Python 3.12 y sin desplegar. `main` protegida desde hoy con el *ruleset* «Proteger main» (*Restrict deletions* y *Block force pushes*, sin exigir PR para no bloquear la tarea del Mac). `sw.js` pasa a `VERSION` v7 |
| 2026-12-13 | **Capa Eventos de GeoBilbao, explorada:** está en el WFS `OyS_UsoEspacioPublico` (no en `BilbaoTik_Geobilbao`), y «Para hoy» y «Próximamente» son las clases de su leyenda (`Vigente` 1 o 0). No es la agenda municipal, sino las autorizaciones de uso del espacio público: 257 registros y 108 títulos, de los que 8 están en KulturKlik, 1 en el XML, 52 son actos nuevos abiertos al público, 11 son dudosos y 36 no son eventos. Sin descripción, euskera, enlace ni categoría; fechas en UTC; polígonos; licencia sin comprobar. Responde desde GitHub Actions (HTTP 200, también `BilbaoTik_Geobilbao`), con un paso temporal ya retirado. `Solicitante` no se publicará nunca. Fixture en `pipeline/tests/fixtures/geobilbao/Eventos.json`. **No sustituye al XML.** Integración sin decidir (§7.2) |
| 2026-12-13 | **Lugar de GeoBilbao (vía 2):** la capa Eventos (`OyS_UsoEspacioPublico`) se descarga en cada ejecución y da lugar, coordenadas (centroide del polígono) y, a veces, hora a los eventos cortos (7 días o menos) de KulturKlik que siguen sin lugar tras la deducción del texto. Coincidencia: mismo día, hora dentro del permiso (30 min de margen) y dos palabras del título en común (normalizadas, sin genéricas; prefijos de 5 letras por las declinaciones). Un permiso que ya explica otro evento con lugar (mismo nombre o < 250 m) no se usa. Un espacio → `lugar_deducido: true`; espacios distintos en momentos distintos → «Varios lugares»; a la vez → ambiguo, sin ubicación. Solo se publican el espacio, el centroide y la hora: nunca el solicitante ni otro campo. Si GeoBilbao no responde, se publica sin este paso (`--geobilbao ''` lo omite). Con los datos reales del 13-12-2026 ubica 4 eventos (3 sesiones de Dantza Plazetan y Musika Berria); los de hoy sin ubicación siguen siendo 23 y el total baja de 56 a 52. **Iturfest** no queda en un solo lugar: es un festival (ya «Varios lugares») y en GeoBilbao ocupa dos espacios en días distintos. Licencia de la capa aún sin comprobar. Clasificación de la exploración guardada en `pipeline/tools/clasificar_geobilbao.py` (no la usa el pipeline). Pendientes nuevos en §8: capa «En la calle» (B, a la espera de la licencia) y página con todo ordenado por fecha (C) |
| 2026-12-13 | **Dos medidas de «sin ubicación».** (1) **Vista «Hoy»**: eventos activos hoy que no son permanentes (más de 30 días). Es la que ve el usuario: el aviso del mapa («N eventos no tienen ubicación en el mapa», `map.missing`) cuenta los eventos de la vista actual con sus filtros, y en «Hoy» no incluye los permanentes salvo que se marque «Incluir lo que está siempre disponible»; en «Siempre disponible» cuenta solo los permanentes. La marca «Sin ubicación en el mapa» va en cada tarjeta. (2) **Todos los activos** de un día, permanentes incluidos: la usan los diagnósticos (PR #12 y #13). Los «5» del 12-12 eran de la medida 1, y los «23» del 13-12, de la 2. Con la misma medida no hubo retroceso (24 → 23 en la 2; 4 → 4 en la 1). El log del pipeline («Lugares sin coordenadas») es una tercera cosa: lista los nombres de lugar sin coordenadas, no los eventos sin lugar. Al informar, se dice siempre qué medida se usa |
| 2026-12-13 | **Programas y temporadas en «Varios lugares»:** a un evento de KulturKlik sin lugar ni dirección cuyo título dice «programa», «egitaraua», «temporada», «denboraldia» o «Expodistrito» en cualquier posición (`normalize.is_program_title`) se le marca `varios_lugares` **solo si la deducción del texto no encuentra exactamente un lugar** (así, una temporada de un solo sitio se ubica). La regla de categoría no cambia: solo las entradas que **empiezan** por «Programa» pasan a `festival`, para no convertir en festival una temporada o Expodistrito. Con los 30 días de datos del 13-12 cambian 5 eventos, los 5 repartidos por la ciudad: Bilbao Gabonak (programa), #GazteKluba Gabonak («en diferentes emplazamientos»), Kultur Gabonak, Expodistrito y la temporada de la Banda de Txistularis (Euskalduna y Campos Elíseos). Ninguno de un solo lugar. **Ruta de los Belenes:** deja de contar como ruta (`is_route_title`), porque cada entrada es un solo belén; se deduce el lugar si el texto nombra exactamente uno. La Casa Misericordia queda ubicada; la Encarnación de Atxuri no, porque su descripción nombra también El Arenal (la feria belenista de San Nicolás) y la regla de «exactamente uno» se mantiene. **lugares.json** suma 6 (83): SC Gallery (Estrauntza 7, relation/7118067), Sala Ondare (María Díaz de Haro 11, 48013, dirección dada por el usuario desde bizkaia.eus; nodo del portal, node/5056379528, porque la sala no está en OSM), Residencia Casa Misericordia (way/108502416; el portal de Sabino Arana 2 que da KulturKlik queda a 36 m) e Iglesia de la Encarnación de Atxuri (way/165888796). Museo del Nacionalismo Vasco (Ibáñez de Bilbao 16, 48001, dirección confirmada por el usuario; nodo del portal, node/5052041762, porque el museo no está en OSM) y sala URIBITARTE40 (Paseo de Uribitarte 40, 48009, dirección confirmada por el usuario; **sin coordenadas**: ni la sala ni el portal 40 están en OSM ni en la capa Edificios_Publicos de GeoBilbao, así que se reconoce el lugar pero no sale en el mapa). Con los datos del 13-12: sin ubicación hoy, 23 → 15 (todos los activos) y 4 → 4 (vista «Hoy»); en los 30 días, 52 → 43 |
| 2026-12-13 | La web pasa a llamarse **«Agenda Botxera»** (el mismo nombre en castellano y en euskera), porque va camino de ser una guía y no solo una agenda (§1). Lema nuevo en el pie, junto al nombre: «Qué hacer hoy en Bilbao» / «Zer egin gaur Bilbon» (pendiente de revisar), para que el nombre de la ciudad siga a la vista; el de la cabecera («Qué hacer hoy en el botxo») se mantiene. `short_name` del manifest: «Botxera». `User-Agent`: `AgendaBotxera/1.0`. **No cambian** el repositorio, la URL de Pages, las claves de `localStorage` (`agenda-bilbao:*`), el `UID` de los `.ics` ni la tarea del Mac. Service worker a v8. Cierra la pregunta abierta del nombre |
| 2026-12-13 | **El service worker descarga la estructura de la app sin pasar por la caché HTTP** (`cache: 'reload'` al instalar). Al probar el paso de v7 a v8, la primera carga mezclaba el `index.html` nuevo con el `es.json` de la versión anterior, que el navegador aún tenía en su caché HTTP (en Pages, `max-age=600`), y el pie mostraba la clave `footer.tagline` en vez del lema. Así, cada versión nueva guarda solo ficheros nuevos. Va en la misma v8 |
| 2026-12-13 | **«Botxo» solo en el nombre.** El lema de la cabecera (`app.tagline`) pasa de «Qué hacer hoy en el botxo» / «Zer egin gaur botxoan» a «Qué hacer hoy en Bilbao» / «Zer egin gaur Bilbon» (pendiente de revisar), el mismo que el del pie. Corrige la fila del 13-12-2026 que mantenía el lema antiguo en la cabecera. Service worker a v9 |
| 2026-12-13 | **Cabecera igual en todos los tamaños.** El lema «Qué hacer hoy en Bilbao» / «Zer egin gaur Bilbon» se ve también en el móvil y en la tablet (antes solo desde 1024 px), para que quien llegue sepa que la web es de Bilbao. El skyline de la ría sale en la cabecera también desde tablet: con el alto de la cabecera, entero, anclado a la derecha y con la misma opacidad tenue. Sustituye a la parte de la fila del 10-12-2026 que lo limitaba al móvil. El del pie se mantiene |
| 2026-12-13 | **Lo que queda fijo bajo la cabecera usa su altura medida** (`--topbar-h`, que mide `app.js`) en vez de `3.5rem` o `4rem` fijos: los títulos de sección (móvil y tablet), el panel del mapa (desde 1024 px) y la barra lateral (desde 1440 px). En el móvil la cabecera mide 63 px y los títulos se quedaban a 56, medio tapados. Service worker a v10 |
| 2026-12-13 | **Foco: solo con teclado.** Con el ratón o el dedo no se ve ningún recuadro de foco (`:focus:not(:focus-visible)` sin contorno, sin el destello de iOS). El buscador, que por norma marca el foco también al hacer clic, lo indica con su borde en el color principal en vez del recuadro azul. Con el teclado el foco se sigue viendo (accesibilidad, WCAG 2.4.7). En el móvil, `scroll-padding-bottom` con el alto de la barra de pestañas, para que el elemento con el foco no quede debajo. Service worker a v11 |
| 2026-12-13 | **Foco al cerrar la ficha en Safari.** Safari marca `:focus-visible` cuando el código devuelve el foco a la tarjeta, aunque se haya cerrado con el ratón o el dedo, y Chromium no. `app.js` recuerda la última forma de interactuar (`pointerdown` o `keydown`). Con puntero, el foco vuelve igualmente a la tarjeta (para no perder el sitio con VoiceOver), pero con `focusVisible: false` y una marca `data-pointer-focus` que oculta el recuadro hasta que la tarjeta pierde el foco o se pulsa una tecla. Con teclado no cambia nada. Service worker a v12 |
| 2026-12-13 | **Foco al cerrar la ficha (2).** La marca `data-pointer-focus` de la fila anterior no evitaba el recuadro en Safari para Mac (probablemente por cómo Safari evalúa `:has()` con `:focus-visible`, o porque su `<dialog>` devuelve el foco por su cuenta). Ahora, si la ficha se cierra con el ratón o el dedo, el foco vuelve a la lista (sin recuadro y sin desplazarla), no a la tarjeta. Con el teclado sigue volviendo a la tarjeta, con recuadro. Service worker a v13 |
| 2026-12-13 | **El repositorio pasa a `agenda-botxera`** y la web, a `https://debilbao.github.io/agenda-botxera/`, a juego con el nombre. **Sin redirección** desde la dirección antigua (decisión del usuario: se avisa a quienes la usaban). La app nueva da de baja el service worker de `/bilbao-agenda/` para que la dirección vieja no siga sirviendo la app y los datos guardados. Se conservan el idioma y el tema (mismo origen, mismas claves de `localStorage`). No cambian la carpeta `~/Servicios/bilbao-agenda`, la etiqueta del LaunchAgent ni el registro del Mac. Quien instaló la app en la pantalla de inicio tiene que volver a instalarla. Service worker a v14 |
| 2026-12-13 | **`agenda-botxera` en todo.** Pasan al nombre nuevo la documentación, la carpeta del Mac (`~/Servicios/agenda-botxera`), la etiqueta del LaunchAgent (`io.github.debilbao.agenda-botxera`), el registro (`~/Library/Logs/agenda-botxera.log`) y las claves de `localStorage` (`agenda-botxera:lang` y `:theme`). `theme-init.js` migra las claves viejas, para no perder el idioma ni el tema, y `programar-macos.sh` quita la tarea vieja y junta los registros al reinstalar. **Excepción:** el `UID` de los `.ics` sigue siendo `<id>@agenda-bilbao`, porque cambiarlo duplicaría los eventos en los calendarios de quien los vuelva a añadir. Las migraciones se pueden quitar en marzo de 2027 (§8). Sustituye a lo que «no cambiaba» en la fila anterior. Service worker a v15 |
| 2026-12-13 | **KulturKlik, sin nuestro User-Agent.** Desde el 13-12-2026 la tarea del Mac fallaba con un 404 de `api.euskadi.eus`: probado con `curl` sobre la página de diciembre, la API responde 200 al User-Agent por defecto de curl y al de urllib (`Python-urllib/3.12`), y 404 a cualquiera que nos identifique (`AgendaBotxera/1.0` con o sin URL, el antiguo con `bilbao-agenda` o uno tipo `Mozilla/5.0 (compatible; agenda-botxera…)`). Es un cambio de la API, no del nombre. `kulturklik.api_reader()` llama a `read_source(..., user_agent=None)` y la petición va con el User-Agent de urllib. Nominatim (su política exige identificarse), `www.bilbao.eus` y GeoBilbao mantienen el nuestro. Si la API vuelve a aceptarlo, se puede restaurar |
| 2026-12-13 | **Auditoría externa** con un segundo modelo (DeepSeek, vía OpenCode), contrastada con `main` (f463ca8) y con SPECS. Se arregla lo cierto y sencillo: **«Cine»/«Zinema» pasa a ser categoría municipal** (el feed la trae ya y acababa en `otros`), y la **fixture de GeoBilbao pierde `Solicitante` y `Expediente`**, que no se usan y no deben estar en un repositorio público. No cambian: los **teléfonos** se siguen extrayendo (son contactos públicos del organizador); **`clean_address`** conserva las direcciones con número aunque repitan el lugar, y se corrige SPECS §3.1 para decirlo; el límite de GeoBilbao es «7 días naturales o menos» y el código ya lo cumple (solo se aclara el docstring); el recuento de **75 lugares con `osm`** (§4.5) es correcto. **Lighthouse y axe** siguen siendo revisión manual, sin añadirlos a CI, para no meter dependencias. Los siguientes pasos van a §8 (alerta de datos caducados, eventos «permanentes», iframes de YouTube, objetivos táctiles de 44 px y `<h1>`) |
| 2026-12-13 | **Alerta de datos caducados.** El 13-12-2026 la pasada de las 13:30 falló (KulturKlik daba 404) y la web siguió unas 10 horas y media con los datos de las 7:30 sin que nadie se enterase: el error solo estaba en el registro del Mac. Nuevo workflow «Comprobar datos publicados» (`salud.yml`, con `pipeline/health.py`) con **dos comprobaciones**: hacia las 11:17 (12:17 en verano), `fecha_feed` tiene que ser de hoy; hacia las 15:17 (16:17 en verano), además, `generado` tiene que ser de hoy a las 13:30 o más tarde. Una sola comprobación por la mañana no habría detectado el fallo del 13-12. Se lee la **web publicada**, no el repositorio, para detectar también fallos de «Publicar» o de Pages. El feed municipal caído (`fecha_ayuntamiento` de otro día) solo da aviso, porque está previsto (§4.3). El aviso es el **email de GitHub** por el fallo de un workflow programado. Sale de §8; queda allí, como C, el aviso local en el Mac |
| 2026-12-13 | **Pestaña «Planes» con el Anillo Verde (GR 228).** Quinta pestaña («Planes» / «Planak»), después de «Siempre disponible», con un chip de tipo («Paseos») preparado para más tipos. Tres planes: el **recorrido completo** (38,1 km, circular) y sus **dos etapas** (Puente Euskalduna → Bolueta, 15,5 km; Bolueta → Puente Euskalduna, 22,6 km). El GPX completo trae 12 tracks (las etapas, dos tramos sueltos y 8 accesos desde los barrios, unos 88 km), así que el completo se forma con los dos tracks de las etapas, elegidos por nombre. **Importación única y a mano** (`pipeline/tools/importar_anillo_verde.py`, no desde `actualizar.sh`): los datos son de 2020 y no cambian. Se guarda en **`site/planes/planes.json`**, no en `site/data/`, porque no se regenera cada día. **Desnivel:** positivo, con todos los puntos del GPX y una histéresis de 5 m contra el ruido de la altitud, redondeado a 10 m. **Sin duración:** depende de quien camina. **«Descargar GPX»** enlaza el fichero oficial del Ayuntamiento, no una copia. **Atribución** siempre visible en la ficha y en el mapa de la pestaña: «Datos: Ayuntamiento de Bilbao — Open Data (CC BY 3.0 ES)», con enlace a la ficha de datos.gob.es y a la licencia. Color de paseo `--cat-paseo` (verde monte; AA en claro y oscuro) y un segundo tono para la otra etapa. Para que quepan cinco pestañas, rellenos más estrechos en 768–1200 px (sin quitar lema ni skyline); `tabs.label` pasa de «Cuándo» a «Secciones». **SW v16** (`js/planes.js` y `planes/planes.json` en la caché): **si se vuelve a importar, hay que subir `VERSION`**. Lugares de interés turístico: analizado en un informe aparte (`docs/informes/`), sin cambios en la web |
| 2026-12-13 | **Foco al abrir la ficha.** En Safari (Mac e iPhone), al abrir una ficha con el ratón o el dedo, la X de cierre salía con el anillo de foco: `showModal()` le da el foco y Safari lo trata como `:focus-visible`. Como en el PR #20, en vez de ocultar el contorno se cambia el destino del foco: con puntero va al título de la ficha (`tabindex="-1"`, sin contorno); con teclado sigue yendo a la X, con anillo. Lo mismo en el panel de filtros (título `#filters-sheet-title`), aplicado sin poder comprobarlo en Safari. Si la ficha se repinta abierta y el foco se queda fuera (p. ej. «Reintentar» en la ficha de un plan, que antes lo dejaba en `body`), vuelve al título con puntero o a la X con teclado. Service worker a v17 |
| 2026-12-13 | **«Dónde estoy» y «Cerca de mí».** Petición del usuario tras usar la web en la calle. La ubicación se pide solo al pulsar, se sigue con `watchPosition` mientras está activa (pausa con la pestaña oculta) y **no va a la URL, a `localStorage` ni a ningún servicio**; al centrar el mapa, OSM recibe las teselas de la zona, como con cualquier zona que se mire. Distancia en línea recta (haversine). Radio 500 m / 1 km / 2 km, 1 km por defecto. Lo que no tiene coordenadas o es de «Varios lugares» queda fuera y se cuenta en una nota (con 0, solo «Distancias en línea recta.», con la clave `near.note.zero`). **Orden con «Cerca de mí»:** sin lo ya pasado; primero «Ahora o en la próxima hora» por distancia; luego las franjas por hora y, a igual hora, por distancia; lo que no tiene hora, por distancia. Se descartó una puntuación que mezclara minutos y distancia porque no se explica en una línea y la lista saltaría al caminar. La lista solo se recalcula si la posición se mueve más de 100 m. Fuera de Bilbao (recuadro de §4.5 ampliado ~2 km) no se aplica, y tampoco se muestran distancias. **Botón de idioma «EUS»** (el código sigue siendo `eu`); cabe sin tocar rellenos. Service worker a v18 |
| 2026-12-13 | **URL versionadas.** En un iPad (iPadOS 26.7.4, Safari y Edge) la web se quedaba en el esqueleto: el Inspector web daba `Importing binding name 'distanceTag' is not found` (y otras veces `weekendDays`), porque le llegaba un `render.js` anterior al PR #28 junto a un `detail.js` nuevo (caché HTTP o CDN de GitHub Pages). Con módulos ES, un solo fichero viejo rompe todo el arranque. Desde ahora todas las URL de JS, CSS y JSON de la app (`index.html`, los `import` y `import()` de `js/`, `i18n/*.json`, `planes/planes.json`, Leaflet y `SHELL`) llevan `?v=<número de VERSION>` escrito a mano (sin build no hay forma más simple); `pipeline/tests/test_versions.py` comprueba que coinciden con `VERSION` de `sw.js` y que todos los JS están en `SHELL`. La revalidación en segundo plano del service worker pide con `cache: 'no-cache'`, para no guardar una copia vieja de la caché HTTP. Los datos no se versionan (ya van primero a la red). Service worker a v19 |
| 2026-12-13 | **Aviso de arranque fallido.** Antes, si fallaba un módulo o `i18n/<lang>.json`, la web se quedaba en el esqueleto sin decir nada. `js/boot.js` (script clásico en `<head>`, antes de los módulos) recoge los errores de `window` en fase de captura (también los `<script>` que no cargan) y los `unhandledrejection`; si a los 8 s `<html>` no tiene `data-ready="1"` (lo pone `app.js` tras pintar los textos), o si `init()` falla y avisa con el evento `agenda:boot-error`, cambia el esqueleto por un aviso con `role="alert"`, hasta 5 mensajes en `<code>` y «Reintentar». **Sus textos van en el propio fichero, en castellano y euskera** (única excepción a la regla de i18n, porque los diccionarios pueden ser justo lo que no ha cargado); el idioma se elige como en `detectLang`. **El euskera está pendiente de revisión** («Agenda ezin izan da abiarazi nabigatzaile honetan.», «Saiatu berriro», «Ez da kargatu:»). Si falla `i18n/eu.json`, se usa el castellano sin guardarlo como preferencia |
| 2026-12-13 | **Imprescindibles en «Planes».** Decidido con el usuario: van en la pestaña «Planes» con su propio chip (sin pestaña nueva); primero los Imprescindibles y en otro PR el arte urbano; selección propuesta por Claude y validada por el usuario en el PR; ficha corta, solo con datos de la fuente. **40 lugares** de «Lugares de interés turístico» (9 museos, 9 iglesias, 22 de arquitectura), curados a mano en `data/imprescindibles.json`: nombres ES/EU reescritos (el euskera, pendiente de revisión), categoría propia (el tipo del RDF no es fiable) y dirección legible. Fuera: los 5 «Classical» (son eventos), el arte público (irá desde GeoBilbao, con la posición de cada obra), hoteles, comercios, sedes de empresas y Goaz Museoa (cerrado por obras según el RDF). **Coordenadas:** las de `lugares.json` si el lugar está allí (14); si no, las del RDF pasadas de ED50 a WGS84 (26), contrastadas una vez con OSM vía Nominatim: 25 a 4–140 m (la Universidad de Deusto, 140 m, es un campus; el resto, por debajo de 70 m), anotadas con `osm` y `osm_distancia_m`; La Equitativa no aparece en OSM y queda pendiente de confirmar (§8). **Importación única y a mano** (`pipeline/tools/importar_imprescindibles.py`), en su propio fichero `site/planes/imprescindibles.json`, para que volver a importar el Anillo Verde no lo pise. Licencia: la API de datos.gob.es no la declara; la ficha dice CC BY 3.0 ES, como el resto de Bilbao Open Data. El CSV sigue vacío (13-12-2026). **El mapa de «Planes» respeta los chips** (antes dibujaba siempre todo; no se notaba con un solo tipo). Color `--cat-imprescindible` bronce (#80590f / #e6be6a, AA). La URL de la ficha es `#/plan/<id>`, como la de los paseos. Service worker a v20 |
| 2026-12-14 | **Editor local de los Imprescindibles.** Petición del usuario: un formulario para actualizar `data/imprescindibles.json` sin tocar el JSON a mano. `pipeline/tools/editar_imprescindibles.py` levanta un servidor con la librería estándar en `127.0.0.1:8765` (solo en local; no se publica ni está en `site/`). Permite editar nombres, categoría, dirección, id, nombre del RDF y lugar de `lugares.json`; añadir lugares del RDF (prerrellena con sus datos y sugiere un lugar de `lugares.json` a menos de 60 m); quitar y reordenar. «Validar», «Guardar» y «Guardar e importar» usan el mismo `build()` del importador, así que no se guarda nada que el importador rechace. Al cambiar el nombre del RDF de un lugar se borra su contraste con OSM, que deja de valer. **Seguridad:** escucha solo en 127.0.0.1, comprueba `Host` (contra *DNS rebinding*) y cada escritura exige una cabecera con un código aleatorio que solo lleva la página servida (contra peticiones de otras webs). El RDF se descarga una vez al arrancar, o se lee con `--rdf`. Va en el PR de los Imprescindibles porque sirve para validar su lista |
| 2026-12-14 | **QID de Wikidata en los Imprescindibles.** Cada lugar puede llevar `qid` (elemento de Wikidata) y `foto` (fichero de Commons que sustituye a P18, o `false` para no publicar foto) en `data/imprescindibles.json`. El QID se escribe y revisa a mano: **no se busca por el nombre de forma automática** (la búsqueda solo propone candidatos en el editor), porque hay muchos homónimos (el puente de San Antón, el monumento del Sagrado Corazón, la Bolsa de valores…). Se proponen 39 QID (búsqueda del 14-12-2026), pendientes de revisión del usuario en el editor; Bizkaia Aretoa queda sin QID. El importador y el editor exigen el formato `Q` + número y que no se repita |
| 2026-12-14 | **Fichas ampliadas de los Imprescindibles con Wikimedia (importación).** Decidido en el encargo: Wikidata a partir de un QID escrito a mano; la web no llama nunca a Wikimedia. **Opción `--wikimedia` del mismo importador** (no una herramienta hermana): una sola orden y una sola selección; el código va en `pipeline/tools/wikimedia.py`, con las funciones puras separadas de las descargas (lo reutilizará el arte urbano). Peticiones en serie, 0,6 s entre ellas, `maxlag=5` y el User-Agent del proyecto, sin datos personales; la importación de prueba del 14-12-2026 hizo unas 160 en 2 minutos. **Mejor sin dato que con dato equivocado:** P625 a más de 300 m de nuestras coordenadas → sin ficha (ninguno en la prueba: 2–104 m); artículo de otro elemento → sin ese texto; foto sin autor o sin licencia libre conocida (CC BY, CC BY-SA, CC0, dominio público) → **sin esa foto y aviso, sin abortar** (confirmado con el usuario; «todo o nada» solo para fallos de red o respuestas rotas); `P571` solo si la precisión es de año o mejor (la catedral trae «+1400» con precisión de siglo y se queda sin año). **Fotos a 960 px** (confirmado con el usuario): Commons sirve tamaños fijos y pedir 800 da 960; el siguiente es 500 px, blando en pantallas de alta densidad. Son **10 MB** las 39 (unos 250 KB cada una), por encima de los 6 MB que fijaba el encargo; solo se descarga la de la ficha que se abre. Se copian sin recodificar; ancho y alto se leen del JPEG. Fichas: 156 KB, 14 KB con gzip. **Extracto** cortado en un final de frase si pasa de 900 caracteres, con `recortado` (ninguno en la prueba). Sin `--wikimedia`, el importador no toca fichas ni fotos y mantiene `"ficha": true` donde la ficha existe con el mismo QID, para que el editor pueda importar sin descargar. **Editor:** QID con enlace a Wikidata, «Buscar en Wikidata» (`wbsearchentities`, 5 candidatos con artículo es/eu, foto y distancia; no rellena nada sin elegir), «Foto» y «Sin foto», «Con Wikimedia» en «Guardar e importar» (si falla, no se guarda nada) y vista previa por lugar (miniatura local, autor, licencia y comienzo de los textos). Las peticiones las hace el servidor local; se mantienen 127.0.0.1, la comprobación de `Host` y el código en la cabecera |
| 2026-12-14 | **Subselector por categoría y ficha ampliada en la web.** Con el chip «Imprescindibles» marcado aparece una fila «Museos · Iglesias · Arquitectura» (grupo con nombre, selección múltiple, ninguna = todas, no afecta a los paseos; al desmarcar «Imprescindibles» se oculta y se vacía). **En la URL va como `pcat=`, no como `cat=`** (decidido con el usuario): `cat=` es de los eventos y se conserva al cambiar de pestaña. Al repintar las filas de chips de «Planes», el foco vuelve al mismo chip: antes se perdía al marcar un chip de tipo con el teclado. Ficha en dos tiempos, como la de los eventos (§5.5): `planes/fichas/<id>.json?v=N` se pide al abrirla, solo si el índice trae `ficha`; si no llega, «Reintentar». **Si falta el artículo en un idioma, el del otro**, con su `lang` (confirmado con el usuario). Foto decorativa con autor, licencia y enlace a Commons; texto con «Texto: Wikipedia (CC BY-SA 4.0)»; «Wikidata» en las fuentes. Las fotos se piden con el `?v=` con el que se cargó `planes.js` (`import.meta.url`), así que siguen a `VERSION` sin una constante más. Fichas y fotos no van en `SHELL`: pasan por cache-first al abrirlas y se renuevan al subir `VERSION`. Sin cambios en la CSP: todo es del propio sitio. **SW v22** |
| 2026-12-14 | Se incorporan colaboradores con rol Write. `main` está protegida con un ruleset: PR obligatorio, 1 aprobación, revisión de Code Owners y tests en verde. Solo DeBilbao puede saltárselo. CODEOWNERS: `* @DeBilbao` |
| 2026-12-14 | **Interfaz simplificada en la rama local.** La lista agrupa los eventos de cada franja y destaca la hora y el título. El botón de filtros abre el mismo panel con categorías y recuentos en todos los tamaños. Por debajo de 576 px se dejan a mano «Cerca de mí» y «Gratis», y el idioma del evento se consulta en la ficha. Desde 1024 px, lista y mapa comparten el ancho a partes iguales bajo la barra de búsqueda y filtros. Se atenúan las teselas para destacar los marcadores. |
| 2026-12-14 | **Colores del mapa.** A petición del usuario, se recupera el aspecto original de OpenStreetMap, sin filtro en modo claro y con el ajuste original de brillo, contraste y saturación en modo oscuro. |
| 2026-12-14 | **Categorías en la barra de escritorio.** Desde 1024 px, cada categoría lleva el mismo icono que en «Filtros». Al seleccionarla, el botón se rellena con su color y conserva el icono en contraste, sin añadir una marca de verificación. |
| 2026-12-14 | **Flechas en los filtros rápidos de escritorio.** Cada extremo muestra una flecha solo si quedan filtros en esa dirección. Al pulsarla se desplaza parte de la fila, respetando la preferencia de movimiento reducido. |
| 2026-12-14 | **Rutas y pie de página.** La pestaña «Planes» pasa a «Rutas» / «Ibilbideak» para describir los recorridos del Anillo Verde. Se conservan las URL y los datos. El pie estrena una panorámica vectorial de la ría a todo el ancho, con el tramo central en móvil, y agrupa cada fuente con su licencia. El dibujo de la cabecera se mantiene. |
| 2026-12-14 | **Misma panorámica en la cabecera y el pie.** Ambos usan el dibujo de la ría con una opacidad del 25 % en los dos temas. Los textos y los enlaces del pie conservan su contraste. |
| 2026-12-14 | **Bordes de la panorámica.** La ría se desvanece en los cuatro bordes de la cabecera y el pie. El fondo del pie cambia gradualmente del color de la página al de la superficie. |
| 2026-12-14 | **Integración con los Imprescindibles (v23).** Se conserva «Planes» / «Planak» porque la pestaña reúne paseos y lugares de interés. «Paseos» sigue como filtro de tipo. En pantallas pequeñas los tipos y las categorías se ajustan a varias líneas para que se lean completos. Los botones de tema, idioma y lista/mapa conservan al menos 44 × 44 px incluso a 320 px de ancho. |
| 2026-12-14 | **Revisión de la interfaz (v24).** A petición del usuario, vuelven las tarjetas independientes con 12 px de separación. En la lista se omite la hora repetida al final de la fecha. Las pestañas superiores llevan un fondo opaco para mantener el contraste. Sin geolocalización se omiten los controles de «Cerca de mí» sin insertar el texto «null». |
| 2026-12-14 | **Móvil: categorías otra vez en la fila rápida deslizable (v26)**; el aligerado de #33 se mantiene en el estilo. Por debajo de 768 px (la barra de pestañas inferior), los chips de categoría vuelven tras «Cerca de mí» y «Gratis», en el orden de escritorio, con icono y texto y sin borde. Al marcarlos se rellenan con su color, como en escritorio. La fila se desliza con el dedo, con `scroll-snap` de proximidad y degradado en el lado donde hay más. El conmutador lista/mapa queda fijo a la derecha. Las categorías sin eventos en la vista se ocultan, como en escritorio. Los recuentos siguen en «Filtros». De 768 a 1023 px no cambia nada. |
| 2026-12-14 | **El mapa de Hoy al volver de Planes (PR #36, v26).** Con «Imprescindibles» marcado, al volver a una vista de eventos el mapa seguía con los marcadores y la atribución de «Planes». La causa estaba en `render.js`: los chips `pcat` seguían en el DOM y `syncFilterControls()` no tenía su clave, así que lanzaba un error y cortaba `render()` antes de llegar a `syncMap()`. El PR #34 arreglaba otro caso real del mapa (las claves vacías tras `relabel()`), pero no llegaba a esta causa. Se arregló en una rama desde `main`: los chips de «Planes» se vacían al salir de la pestaña, `syncFilterControls()` salta los filtros que no conoce y el mapa se sincroniza antes que los controles. `pipeline/tests/test_filter_controls.py` reproduce el fallo: con el código anterior falla por `pcat`. *Esta fila estaba en el PR #36 y se perdió al resolver el conflicto de §12 en el PR #35; se repone en el cierre* |
| 2026-12-14 | **Categorías deslizables en el móvil, publicadas como v27 (PR #35).** La fila anterior («v26») describe el cambio; el PR #35 se fusionó después del #36, que ya usaba la v26, así que se puso al día con `main` y subió a **v27**, por encima de los dos |
| 2026-12-14 | **Flujo con colaboradores.** El primer colaborador (43curious) trabaja en ramas del propio repositorio, no en un fork, y todo entra por un PR que aprueba DeBilbao (CODEOWNERS). Revisión: `gh pr review N --approve`. Fusión, solo DeBilbao: `gh pr merge N --merge --delete-branch`. **Si dos PR suben `VERSION` y `?v=` a la vez**, el que se fusiona en segundo lugar fusiona `main` en su rama (sin rebase) y sube `VERSION` y todos los `?v=` a un número mayor que los dos; `test_versions.py` tiene que pasar (así se hizo en el PR #35, v27). Los agentes de los colaboradores siguen las mismas reglas que los de DeBilbao |
| 2026-12-15 | **Ruleset de `main`, comprobado.** La fila del 14-12 sobre los colaboradores describe un ruleset con PR obligatorio, 1 aprobación, Code Owners y tests, pero la API de GitHub (`rules/branches/main`) solo devuelve *Restrict deletions* y *Block force pushes*, sin excepciones: lo que describe §4.6. CODEOWNERS pide la revisión de DeBilbao, pero hoy nada la exige. Completar el ruleset queda como pendiente para DeBilbao (§8), con la excepción para que la tarea del Mac siga publicando. «Automatically delete head branches» ya está activado (`delete_branch_on_merge`) |
| 2026-12-15 | **Dominio propio `agendabotxera.eus`, en la raíz, en dos PR (puente, v28).** La web funciona en la raíz sin cambios (sin build y con todas las rutas relativas); solo hay URL absolutas escritas a mano en `index.html`, `health.py`, `salud.yml`, `actualizar.sh` y la documentación, que cambian en un segundo PR después del cambio. El riesgo son quienes ya usan la web: cuando Pages redirija la dirección vieja, el navegador descartará el `sw.js` que redirige y el service worker viejo serviría la app de su caché para siempre, con el idioma y el tema en el `localStorage` del origen viejo. **Puente antes del cambio** (`checkMoved()` en `app.js`): **solo se muda con una redirección** (sonda `./?mudanza=…` con `redirect: 'manual'`, que `sw.js` deja ir a la red; un 404 no cuenta, puede ser un fallo pasajero) **y con el destino accesible** (`manifest.webmanifest` del dominio nuevo; si falla el DNS o el certificado, en la siguiente visita). Lleva `lang`, `tema`, `desde=github` y `app=1` (app instalada), da de baja el service worker y borra las cachés `agenda-*`, pero **no borra el `localStorage`**, para poder volver atrás. Al llegar, `theme-init.js` aplica `tema` sin parpadeo, `loadLang()` guarda el idioma y un aviso con `role="status"` (`mudanza.web` o `mudanza.app`, «Entendido» o Escape) dice la dirección nueva; `desde`, `tema` y `app` salen de la URL con la primera escritura del estado. El aviso va entre la cabecera y `.layout`, a lo ancho: dentro de `.main` desplazaba la barra de filtros respecto al mapa de escritorio. **CSP:** `connect-src 'self' https://agendabotxera.eus`; es el dominio propio del proyecto, no un tercero (AGENTS, regla 5). Coste mientras no hay mudanza: una petición sin caché a `index.html` (unos 12 KB) por visita en la dirección vieja. Se quita en junio de 2027 (§8). Plan, pasos manuales M0-M9 y vuelta atrás en `docs/informes/dominio-propio.md` |
| 2026-12-15 | **La web pasa a `https://agendabotxera.eus/` el mismo día del puente, sin esperar las 2-4 semanas de M4, porque la web aún no tenía usuarios** (decisión de DeBilbao). URL absolutas cambiadas en `index.html` (`hreflang`, `og:url`, `og:image`), `health.py`, `salud.yml`, `actualizar.sh` y la documentación; el `User-Agent` (apunta al repositorio, que no cambia), el `UID` de los `.ics` y el puente de `app.js` se quedan como estaban. **`robots.txt` y `sitemap.xml` en la raíz**, que en `github.io/agenda-botxera/` no servían: el mapa lista la raíz, `?lang=es` y `?lang=eu` con los mismos `hreflang` que `index.html`, **sin `lastmod`** (cambiaría cada día con los datos) y fuera de `SHELL`. **Sin `canonical`:** la misma página sirve `?lang=es` y `?lang=eu`, y un `canonical` único a la raíz haría que los buscadores ignorasen la versión en euskera; los `hreflang` ya cumplen esa función. Sin subir `VERSION`: no cambia nada de lo que va en caché. `test_dominio.py` comprueba que todas las URL públicas son del dominio y que `site/` no nombra `debilbao.github.io`. El PR solo se fusiona con el certificado emitido y «Enforce HTTPS» marcado: si no, la alerta fallaría |
| 2026-12-15 | **El logo lleva a la portada limpia, y Filtros y Lista/Mapa recuperan el texto en el móvil; en «Planes», los Imprescindibles primero (v29).** Antes era una pestaña más (`data-view="hoy"`): iba a «Hoy» pero conservaba la búsqueda, las categorías, «Gratis», «Cerca de mí» y el modo mapa, y en «Hoy» solo subía arriba; el usuario esperaba «la portada como al entrar». Ahora (`data-action="home"`) limpia los filtros de eventos como «Borrar filtros», apaga «Cerca de mí» y vuelve a modo lista, con `push` para que Atrás recupere lo anterior. No toca idioma, tema ni los chips de «Planes» (preferencias o estado de otra pestaña). Conserva `href` para abrirlo en otra pestaña. El foco se queda en el logo. `aria-label` «Agenda Botxera, ir a la portada», que empieza por el texto visible. **Botones con texto:** el #33 los dejó solo con icono por debajo de 576 px para ganar aire en la barra; el usuario pidió recuperar el texto. «Filtros» lo recupera desde 360 px (a 360 px en euskera, con «Iragazkiak», el buscador mide 182 px, por encima de los 170 px fijados). Lista y Mapa pasan a **un solo botón que nombra la otra vista**, también entre 576 y 1023 px: recupera el texto sin ocupar más que el par de iconos (unos 87 px) y deja un solo control y menos casos. Sin `aria-pressed`; `view.label` («Mostrar como») se borra. **Imprescindibles primero:** el usuario pidió que en «Planes» saliera primero lo más importante. `PLAN_TYPES` pasa a `['imprescindible', 'paseo']` (orden de los chips) y `FILES` carga primero `imprescindibles.json` (orden de la lista sin chips). Se mantiene «sin marcar, se ven todos»: marcar «Imprescindibles» por defecto escondería los paseos al entrar y cambiaría el significado de `?vista=planes` sin `tipo`. Los marcadores de los Imprescindibles son `L.marker` (panel de marcadores) y siguen por encima de los trazados. `test_interfaz.py` comprueba los tres cambios |
| 2026-12-15 | **Correcciones a mano por evento** (`data/correcciones.json`, `pipeline/corrections.py`, opción `--correcciones`). «Plot Twist» (KulturKlik `2026111600200181`) no trae lugar, dirección ni descripción: ni los alias, ni la deducción ni GeoBilbao (dura más de 7 días) pueden ubicarlo, y DeBilbao comprobó en Eventbrite que es en Bilbao Berrikuntza Faktoria (BBF), Paseo Uribitarte 3, 48001 (no URIBITARTE40, que es el 40 de la misma calle). Hacía falta decir «este evento es en este lugar» cuando la fuente no lo dice. Por id exacto, **antes** de la deducción y de GeoBilbao, y mandan sobre todo lo demás; `null` quita un lugar equivocado. Las coordenadas y el distrito salen **del lugar**, no de `geocoder.locate()`: este busca primero por la dirección del feed, que podría ser de otro lugar y ganar a la corrección. `lugar_deducido: false`, porque lo ha confirmado una persona. El build falla con un lugar inexistente, un evento repetido o un JSON mal formado (mejor no publicar que publicar sin la corrección); las caducadas solo se listan en el log y se borran a mano. **BBF**, lugar nuevo de `lugares.json` con `coords: null`: el portal 3 no está en OSM (Nominatim, una petición, solo da la calle) ni en `Edificios_Publicos` (solo Calle Uribitarte 11, oficinas municipales). Con los datos reales del 15-12-2026, el alias no ubica ningún otro evento (los que dicen «berrikuntza», «innovación» en euskera, no nombran BBF). Primera pieza de la futura administración (editor local, §8) |
| 2026-12-15 | **Recuento de visitas con GoatCounter, sin su script (v30)** (decisión de DeBilbao; cambia §1, §6, AGENTS regla 5 y README, que decían «sin analítica»). GoatCounter: código abierto, sin cookies, datos agregados. **No se usa `count.js`**, ni desde `gc.zgo.at` ni copiado: sería un script de terceros (regla 5), su URL no lleva versión (no admite SRI) y **envía siempre `location.search`** (nuestra búsqueda `?q=`, los filtros y `?ahora=`). En su lugar, `site/js/stats.js` llama a `https://agendabotxera.goatcounter.com/count` con los parámetros que su documentación («Tracking pixel», `/help/pixel`) da por estables: `p` (ruta construida con el estado: `/`, `/manana`, `/finde`, `/siempre`, `/planes`, `/evento/<id>`, `/plan/<id>`), `t` (título de la ficha si ya está cargado; si no, el de la página), `s` (`screen.width`), `r` (solo en la primera vista y solo si es de otro origen) y `rnd`. **Nunca** se envían `q` (búsqueda), los filtros, `modo`, `perm`, `ahora`, el idioma ni nada de «Dónde estoy» / «Cerca de mí». No repite la ruta anterior, así que filtrar, buscar o cambiar de idioma no cuenta. Envío con `navigator.sendBeacon` y, si falla, una imagen 1×1; sin reintentos. **No cuenta** fuera de `agendabotxera.eus`, con `navigator.webdriver`, con `?ahora=`, con «No rastrear» (`doNotTrack`) o Global Privacy Control, ni con `localStorage['agenda-botxera:no-contar']` (`?contar=no` lo guarda, `?contar=si` lo borra; el parámetro se quita de la URL). Si la página arranca oculta o precargada, espera a que se vea. CSP: solo la ruta `/count`, en `connect-src` y `img-src`; `script-src` sigue en `'self'`, así que no hace falta SRI. El service worker no toca otros orígenes. Nota en el pie (`footer.stats`) con enlace a `goatcounter.com/help/gdpr` |
| 2026-12-15 | **Se cuentan también las visitas con «No rastrear» o GPC (v31)**, por decisión de DeBilbao: sin cookies ni datos personales, y solo con la vista o la ficha, el recuento no es seguimiento; GoatCounter tampoco lo respeta por defecto. Detectado porque su Edge envía las dos señales (`navigator.doNotTrack === '1'`, `navigator.globalPrivacyControl === true`) y no se contaba. Se quita la condición de `js/stats.js` y la última frase de la nota del pie (`footer.stats`); `test_estadisticas.py` comprueba que no vuelve |
| 2026-12-15 | **Cola de lugares desde el móvil y «Comer y beber» en «Planes» (v32).** Decidido con DeBilbao: apuntar lugares por la calle (enlace de compartir del mapa) y que el Mac los procese con el circuito de siempre. **La cola son incidencias de GitHub** (formulario «Nuevo lugar», etiqueta `lugar-nuevo`), leídas sin token con una petición por pasada; **solo las de DeBilbao** (`AUTHORS` en `cola_lugares.py`), porque cualquiera puede abrir una. El cuerpo es texto no fiable (se parsea en Python, límites, la nota es texto plano). **De Google y Apple solo el punto** (el pin `!3d!4d`, que en Mugi está a ~200 m del centro `@`) y el nombre como pista; enlaces cortos siguiendo solo `Location`, máximo 5 saltos, dentro de los hosts permitidos (`maps.app.goo.gl`, `goo.gl`, Google `/maps`, `maps.apple`, `maps.apple.com`, OSM). Comprobado desde el Mac el 15-12-2026: Google da una redirección HTTP directa a la URL con el pin; **Apple, sin navegador, redirige a una página sin coordenadas**, así que sus enlaces cortos se quedan abiertos (§8). El punto cuenta como confirmado por el usuario (como BBF). OSM (Nominatim, recuadro de ~150 m, nombre parecido a menos de 100 m) da dirección, web, `name:eu`, QID y horario (solo el formato simple; si no, se omite). **QID nunca por búsqueda de nombre.** Las entradas de `data/imprescindibles.json` pueden no llevar `rdf` (lugares propios, fuente «Selección de Agenda Botxera» y OSM). Nombre en euskera sin fuente: el castellano con `_revisar`. Lo que falla se queda abierto y se reintenta; lo hecho se cierra con `Closes #N`. **Tarea horaria** (`io.github.debilbao.agenda-botxera.cola`, en punto de 8:00 a 23:00, una línea en el registro si no hay nada), `actualizar.sh --solo-cola`, `scripts/procesar-cola.command` y bloqueo para que no se pisen las pasadas. Caché de Nominatim propia (`data/osmcache.json`), **sin versionar** para no hacer commits solo por la caché. **`planes/imprescindibles.json` pasa a network-first y sin `?v=`** (ya no va en `SHELL`): un lugar nuevo sale sin subir `VERSION`. Fichas y fotos siguen cache-first por URL; **el nombre de cada foto lleva un hash corto** de su contenido. `importar_imprescindibles.py --solo <ids>` pide a Wikimedia solo esas fichas. **Web:** tipo `comer` («Comer y beber» / «Jan-edan»), chip entre «Imprescindibles» y «Paseos», sin pestaña nueva; subselector Bares · Restaurantes · Copas en `pcat` (compartido con los Imprescindibles; solo cuentan las categorías del tipo marcado); icono `i-comer` propio y color teja `--cat-comer` (#a2361f claro, 6,3:1; #ff9e85 oscuro, 8,6:1). A 390 px la fila de tipos pasa a dos líneas; se deja con la etiqueta larga. La ficha de un lugar propio: dirección, horario, «Por qué ir», web, cómo llegar y fuente (OSM con ODbL); su minimapa solo cita las teselas. **Orden de los tipos (decisión de DeBilbao): Imprescindibles, Comer y beber, Paseos**, en chips, lista y `PLAN_TYPES`; sin preselección. Los 7 lugares iniciales no van en el PR: entran por la cola una vez fusionado |
| 2026-12-15 | **Ajustes a la cola de lugares, decididos por DeBilbao.** (1) **Orden de los tipos en «Planes»: Imprescindibles, Comer y beber, Paseos** (primero ver lugares, luego comer y tomar algo, y después un paseo), en chips, lista y `PLAN_TYPES`, sin preselección; ya estaba así. (2) **Blindaje**, porque el repositorio es público y cualquiera puede usar el formulario: solo cuenta el autor de la incidencia **por id numérico** (`AUTHOR_IDS = (33664199,)`, fijado en `cola_lugares.py`; el login se puede cambiar y otra persona lo puede ocupar) y con `author_association` **OWNER**; la etiqueta `lugar-nuevo` no da confianza y solo filtra la consulta; **nunca se leen los comentarios**, solo el cuerpo; las incidencias ajenas se ignoran sin tocarlas (ni se cierran ni se comentan) y salen en el registro solo con su número (como mucho 20); **como mucho 10 lugares por pasada**, los más antiguos, y el registro dice cuántos esperan. (3) **La cola se queda en este repositorio**, sin uno privado aparte y **sin token** |
| 2026-12-15 | **Fichas más completas para los lugares de la cola (v33): portal, más OSM, fotos propias, editar y quitar.** Nada de Google ni de Apple salvo su punto. (1) **Número del portal:** si la dirección de OSM no lo trae, una búsqueda inversa más en Nominatim **solo de direcciones** (`layer=address`, además de `zoom=18` y `addressdetails=1`: sin `layer`, la inversa devuelve el propio local, que suele no tener número); se usa solo con la misma calle y a ≤ 25 m; origen en `direccion_origen` (`osm`, `osm-portal-cercano` o `enlace-mapa`), que se publica para que la ficha cite OSM aunque no haya objeto emparejado. (2) **Más OSM:** teléfono (solo españoles, `+34 …`, enlace `tel:`), cocina (lista corta `CUISINES` con texto en i18n; las demás se omiten), `terraza` y `accesible` (si/parcial); en la ficha, como filas «Teléfono», «Cocina» y «Servicios» con los valores separados por «·». **La web que pega DeBilbao manda sobre la de OSM y sobre la P856 de la ficha ampliada.** (3) **Fotos de DeBilbao** desde el formulario: **licencia CC BY 4.0, autor «Agenda Botxera» (decisión de DeBilbao)**, citada debajo de la foto. La licencia y el autor van **en cada foto** (`fotos_propias[].licencia/autor`), no en la entrada, porque en los del RDF la `licencia` de la entrada es la de los datos del Ayuntamiento. Solo adjuntos de GitHub; **en un repositorio público se descargan sin token, pero redirigen al S3 de GitHub (`github-production-user-asset-6210df.s3.amazonaws.com`), no a `*.githubusercontent.com`: DeBilbao aprueba permitir ese host exacto** (sin comodines). Como mucho 3 fotos y 15 MB por foto. En el Mac: formato por los bytes, orientación EXIF leída en Python (en los HEIC, del bloque Exif sin prefijo) y aplicada con `sips -r`/`-f` (**sips no la aplica al convertir, ni en JPEG ni en HEIC**: comprobado con las 8 orientaciones), `-Z 1280` solo si es más grande (si no, sips amplía), JPEG 80 y `strip_metadata()` propio (quita APP1, APP13, comentarios y los demás APPn salvo APP0, ICC y APP14, y lo que va tras EOI). Al actualizar, **las fotos nuevas sustituyen a las de antes** (tope de 3 por lugar). Con foto propia y de Commons, manda la propia. `write_wikimedia` recibe la lista de fotos propias y no las borra nunca. (4) **Editar y quitar** con el desplegable «Qué hacer»: el lugar existente es el del mismo objeto de OSM o uno del mismo tipo a ≤ 25 m (con las coordenadas publicadas); **un lugar de la cola con otro objeto de OSM no cuenta** (dos bares pegados no se confunden), pero en los del RDF no se mira el objeto (puede ser el edificio). Con más de un candidato, abierta. Al cambiar, solo lo que trae la incidencia; en los del RDF, solo frase, web y fotos (nombre y categoría se ignoran con aviso en el registro). Quitar solo los de la cola, con fotos y ficha. La categoría pasa a ser opcional en el formulario (hace falta para añadir). El commit de la cola pasa a «Actualiza los lugares de la cola». (5) El mapa grande de «Planes» cita al Ayuntamiento solo si hay en él algún plan suyo (Imprescindibles del RDF o paseos); OSM, siempre |
| 2026-12-16 | **El tiempo con Euskalmet se genera en GitHub Actions, no en el Mac.** Cambia lo que daba por hecho §7.4. (1) **Dónde:** el «ahora» hay que refrescarlo cada hora; desde el Mac serían unos 16 commits de datos al día en `main`, y `api.euskadi.eus` responde desde Actions. «Publicar» gana un cron horario (`20 6-22 * * *`, minuto 20, lejos del 30 de la agenda y del 0 de la cola) y genera `site/data/tiempo.json` en cada despliegue; **no se versiona** (`.gitignore`), va solo en el artefacto de Pages. (2) **Clave:** la privada (RSA) y la huella (`loginId`, que evita el email) son **secretos del entorno `github-pages`**, no del repositorio: el entorno solo admite `main`, así que una rama de un colaborador no los ve. Los creó DeBilbao. En el Mac, fuera del repositorio (`~/.config/agenda-botxera/`, `chmod 600`); `*.pem` en `.gitignore`. Ni la clave ni la huella salen en `tiempo.json`, en el log ni en los errores. (3) **Firma RS256 sin dependencias** (`pipeline/euskalmet.py`): lector ASN.1 mínimo (PKCS#8 y PKCS#1, sin cifrar), relleno EMSA-PKCS1-v1_5 y `pow(m, d, n)`; probada con el ejemplo de la RFC 7515, A.2. Sin openssl, que sería una herramienta externa más. JWT con `aud` `met01.apikey`, **`iss` `od00`** (id de la API Key, según el gestor de claves; manda sobre «How to use Meteo Rest Services»), `version` 1.0.0, `iat`, `exp` (+1 h) y `loginId`. **Sin User-Agent propio**, como KulturKlik. (4) **Nunca tumba la publicación:** si Euskalmet falla, se deja el `tiempo.json` publicado tal cual (o ninguno), con una anotación `::warning::` y código 0; solo un error de programación falla el paso. (5) **Concurrencia:** el build hace checkout de la punta de `main` al empezar, así que el cron nunca publica un `main` más viejo que el de un push ya publicado. (6) Job `prueba` para lanzar «Publicar» a mano en otra rama: comprueba que Euskalmet responde (403 `NULL_JWT_BEARER` sin token) y no despliega. |
| 2026-12-16 | **El tiempo en la web y el selector de idioma (v34).** (1) **«Ahora» = previsión de la hora en curso**, no medida: la estación de Deusto (C039, la meteorológica de Bilbao; Zorrotza está en el borde de la ría) no da lecturas de hoy por la API (404 agregadas y por hora con la clave del proyecto); la petición se quita y queda en §8. El modelo y la web admiten `origen: "medida"` para cuando las haya. (2) **Cielo por el nombre en castellano** del símbolo, porque Euskalmet no publica la tabla de ids: 11 cielos propios más `desconocido` (aviso en el log, icono con interrogación y «Cielo sin datos»). `noche` por la posición del sol en Bilbao (NOAA), no por la `n` del icono de Euskalmet; variantes nocturnas de despejado, poco nuboso, nuboso y chubascos. **Iconos propios**, en el sprite; los de Euskalmet ni se enlazan ni se copian. (3) **Viento** en km/h (m/s × 3,6) y rumbo de 16 puntos con códigos ingleses en el JSON; la web los traduce (`weather.wind.*`, con I/E/H/M en euskera). (4) **Texto del día** solo de Euskalmet, que lo da en castellano y en euskera los 3 primeros días; nunca traducido a máquina. (5) **Caducidad en la web:** `generado` con más de 6 h → sin indicador y página «no disponible» con enlace a Euskalmet; el «ahora» de una medida con más de 2 h se sustituye por la previsión de la hora en curso (de las horas, no del bloque `ahora`); sin horas ni días pasados. (6) **Página `?vista=tiempo`** sin pestaña: se entra por el indicador; oculta buscador, filtros y mapa, y en escritorio va en una columna. Si la agenda falla, la página del tiempo y «Planes» siguen funcionando. (7) **Selector de idioma compacto** (decisión de DeBilbao, 16-12-2026): botón «ES ▾»/«EUS ▾» con lista desplegable (*disclosure*), nombres propios con `lang`, `aria-current`; clave nueva `lang.current`. No se encontró en el repositorio ni en Descargas `encargo-idiomas-fase-1-ingles-frances.md`, así que se siguió lo que resume el encargo; está hecho para N idiomas. (8) **Cabecera medida** a 320, 360, 390, 1024 y 1500 px en ES y EU, sin solapes ni scroll horizontal: a 390 px cabe; por debajo de 368 px el indicador y el botón de idioma pierden relleno (siguen en 44 px) y el lema se recorta con puntos suspensivos. (9) **Service worker:** `data/tiempo.json` network-first con copia; sin copia, el 404 pasa tal cual (antes se convertía en un error de red). `VERSION` v34 |
| 2026-12-16 | **Foco del titular del tiempo en Safari.** Al abrir `?vista=tiempo`, el titular «El tiempo en Bilbao» (`tabindex="-1"`) recibe el foco para que los lectores de pantalla empiecen por él, y Safari en iPhone le pintaba el recuadro aunque se llegara con el dedo. Como en el PR #20, se decide según la última entrada (`lastInput`): **el foco va siempre al titular**; con puntero lleva `data-pointer-focus` y `.weather__title:focus-visible:not([data-pointer-focus])` no dibuja el recuadro; con teclado, el recuadro se ve. La marca se quita al perder el foco o al pulsar una tecla. A diferencia del #20, la regla va sobre el propio elemento, no con `:has()` en el padre. Comprobado en Edge (con puntero, sin recuadro; con teclado, con él); en Safari, sin comprobar. Sin subir `VERSION` (v34, en el mismo PR) |
| 2026-12-16 | **Lema «Qué hacer en Bilbao» / «Zer egin Bilbon»** (antes «Qué hacer hoy en Bilbao» / «Zer egin gaur Bilbon»). Deja de decir «hoy» porque la web cubre hoy, mañana, el fin de semana y «Planes» (cualquier día). Cambia en la cabecera y el pie (`app.tagline`, `footer.tagline`), el título (`app.title` y `<title>`), la descripción (`app.description`, `meta description`, `manifest.webmanifest`), `og:description` y el README. Las descripciones no repetían el lema, sino «qué hacer hoy, mañana y el fin de semana»; se reescriben con él y nombran los planes. El euskera nuevo va con `_revisar` (también `app.title` y `app.description`, que estaban validados). El principio de §5.1 («En 5 segundos sé qué puedo hacer hoy») no cambia: habla de la vista inicial. `VERSION` v35 |
| 2026-12-16 | **Documentación al día tras la valoración de OpenCode.** El ruleset de `main` ya exige PR, 1 aprobación de Code Owners y el check `tests`, con DeBilbao como única excepción (comprobado con la API el 16-12-2026); las filas del 14-12 y 15-12 quedan como historia. Recuento de `_revisar`: 192 de 300. Por privacidad, en el repositorio solo se nombra a las personas por su usuario de GitHub (DeBilbao, 43curious): se corrigen dos menciones, una de ellas en una fila de §12. |
| 2026-12-16 | **Del referente, solo el dominio (v36)**, por decisión de DeBilbao, a propuesta de la valoración de OpenCode: el referente completo podía llevar la ruta o la búsqueda de la web que enlaza. Matiza la fila del 15-12 (GoatCounter, `r`). |
| 2026-12-16 | **Script para subir `VERSION`** (`pipeline/tools/subir_version.py`), a propuesta de la valoración de OpenCode: cambia `VERSION` de `sw.js` y todos los `?v=` de `site/` (sin `data/`, `vendor/` ni `planes/`) de una vez, guarda una nota en el comentario (las tres últimas versiones) y no escribe nada si encuentra un `?v=` desfasado. `--a N` para dos PR que suben `VERSION` a la vez; `--comprobar` y `--simular` no escriben. Desde ahora no se editan a mano. |
| 2026-12-16 | **«Exposición permanente» en la ficha (v37).** Los eventos de más de un año (`fin − inicio > 366` días; KulturKlik trae fines en 2034, 2050, 2100 y 2206) no muestran el rango en la ficha sino «Exposición permanente» (categoría exposiciones) o «Permanente» (las demás, como un taller hasta 2033), y no ofrecen «Añadir al calendario». Los rangos que cruzan de año muestran el año. Se decide en la web, sin cambiar el modelo de datos ni el pipeline. Se descarta el aviso en el registro por fines lejanos que proponía §8: saldría a diario por los mismos cuatro eventos y no lleva a ninguna acción. |
| 2026-12-16 | **Diagrama de arquitectura en `docs/arquitectura.md`**, en Mermaid (GitHub lo dibuja solo, sin dependencias ni imágenes). Se actualiza en el mismo PR que cambie una fuente, un horario, un workflow o un tercero de la CSP (regla en CLAUDE.md, «Textos y decisiones»). |
| 2026-12-16 | **Interfaz en cuatro idiomas: castellano, euskera, inglés y francés (v38, fase 1 de idiomas).** La interfaz se traduce entera (botones, pestañas, filtros, categorías, fechas, avisos y el tiempo) y se elige por el idioma del dispositivo o en el selector. `LANGS = ['es','eu','en','fr']` es la única lista; `site/i18n/en.json` y `fr.json` tienen todas las claves de `es.json` con la misma forma y variables. La web sigue siendo estática, sin dependencias ni servicios de traducción |
| 2026-12-16 | **Contenidos sin traducción automática (fase 1 de idiomas).** Los títulos, descripciones, notas de Planes y textos de Wikipedia se siguen viendo en castellano y euskera, porque las fuentes no traen inglés ni francés; en `en`/`fr` se muestran en castellano con `lang="es"` y, en la ficha, con un aviso discreto `content.translateHint` junto a la fuente. El aviso no es un botón ni enlaza a traductores externos: una web no puede abrir el traductor del navegador y sacar el texto a un tercero lo sacaría de la web. La traducción automática de eventos queda como decisión aparte, no aprobada (§8) |
| 2026-12-16 | **Reserva de contenidos en inglés y francés: primero castellano y después euskera.** En `es`/`eu` se mantiene el otro idioma como reserva; en `en`/`fr`, `pick()`/`pickLang()` buscan primero el texto activo, luego castellano y luego euskera. `pickLang()` devuelve también el idioma usado para poner `lang` en el elemento cuando no coincide con el de la interfaz; los contenidos pueden traducirse con el navegador (`translate="no"` solo en «Agenda Botxera» y en los códigos del selector) |
| 2026-12-16 | **Selector de idioma con cuatro opciones (ES, EUS, EN, FR).** Se añaden «English» (`lang="en"`) y «Français» (`lang="fr"`) a la lista desplegable del selector compacto de v34, en orden ES, EUS, EN, FR, sin rehacer el patrón *disclosure*. El botón tiene ancho fijo para que el indicador del tiempo no se mueva al cambiar de idioma. `hreflang` y `sitemap.xml` llevan las cuatro URL; `boot.js` detecta y avisa en los cuatro idiomas |
| 2026-12-16 | **La marca `_revisar` se aplica también al inglés y al francés.** Todos los textos nuevos de `en.json` y `fr.json` llevan `{"texto": "…", "_revisar": true}`, como el euskera, hasta que una persona los revise; las listas de fechas no admiten marca. Los textos del aviso de arranque de `boot.js` en inglés y francés también quedan pendientes de revisión (§8) |
| 2026-12-16 | **El aviso de traducir va debajo del título de la ficha (ajuste de v38, sin subir `VERSION`).** Prueba en iPhone del 16-12-2026: Safari ve la ficha como castellana y la traduce desde su menú de página, pero no lo anuncia por su cuenta; el aviso al final de la ficha no se veía y además en evento solo aparecía al llegar `details`. Ahora `renderDetail()` lo pinta con el idioma del título, justo debajo de él y antes del estado y las etiquetas; en plan se pinta también bajo el título, solo si la nota, la descripción o el extracto de Wikipedia se muestran en otro idioma, y sale del párrafo de fuentes. El texto no cambia ni nombra el botón de Safari; sigue discreto, con poco margen. |
| 2026-12-17 | **El tiempo se ve de madrugada y a primera hora (v39).** El 17-12-2026 no salía el indicador antes de las 7:00: «Publicar» no corría de noche (`20 6-22 * * *`, última pasada a las 23:20) y `usableWeather()` descartaba `tiempo.json` con `generado` de más de 6 h, así que desde las 5:20 no se enseñaba nada aunque el fichero de las 23:20 trajera la previsión de hoy. Ahora la web decide por el contenido: hay indicador y página si una hora de `horas` cubre la hora actual o está el día de hoy, con un tope de cordura de 24 h para `generado`. Sin hora en curso pero con el día de hoy, el indicador enseña el icono del día y la máxima (`weather.chipMax`, nombre accesible «Máxima de hoy: …»); el «ahora» sigue siendo la previsión de la hora en curso o la medida reciente. Si `generado` es de otro día, el pie dice «Actualizado ayer a las HH:MM» (o la fecha). El cron de «Publicar» pasa a `20 * * * *` (24 despliegues y unas 150 peticiones a Euskalmet al día) y, al volver a la pestaña visible, si la última carga tiene más de 30 min, se pide otra vez `tiempo.json` y se repintan el indicador y la página, sin temporizadores ocultos. `tiempo.py` no cambia: a las 0:20 ya usa la emisión de ayer y trae las horas de hoy; queda un test. Si la recarga falla, se conserva el dato anterior. |
| 2026-12-17 | **El icono de la pantalla de inicio se llama «Agenda Botxera» (v40).** Decisión de DeBilbao: al añadir la web al iPhone se proponía «Botxera», que salía del `short_name` del manifiesto (13-12-2026). Ahora `short_name` es igual que `name`. iOS y Android pueden recortar el nombre bajo el icono («Agenda Botx…») si no cabe; se acepta. Los iconos que ya están en la pantalla de inicio no cambian de nombre solos: hay que quitarlos y añadirlos otra vez, o renombrarlos a mano en el momento de añadirlos. |
| 2026-12-17 | **El castellano se llama «Español» en la interfaz (v41).** Decisión de DeBilbao: en el selector de idioma (`lang.es` e `index.html`, en los cuatro diccionarios, porque cada idioma se nombra en su propia lengua) y en la etiqueta y el filtro de idioma de los eventos en la interfaz en castellano (`idioma.es` de `es.json`). No cambian el código `es`, la etiqueta «ES» ni `idioma.es` en euskera («Gaztelaniaz»), inglés («Spanish») y francés («Espagnol»). |
| 2026-12-17 | **Nueva captura del README: el pie con el skyline.** Decisión de DeBilbao: `docs/captura.png` pasa a ser el pie de la web (dibujo de Bilbao, nombre, lema y fuentes de los datos) en lugar de la vista de escritorio con la lista y el mapa, porque resume el proyecto sin enseñar la interfaz exacta, que cambia a menudo. Reducida con `sips` de 2966 a 1600 px de ancho (371 KB). Nuevo texto alternativo. No se toca `site/` ni `VERSION` |
| 2026-12-18 | **El aviso de datos viejos dice cuándo llegan los de hoy (v42).** Propuesta de DeBilbao: de madrugada el aviso «Ojo: estos datos son del 17 dic.» parecía un fallo. Antes de las 8:00 dice que los de hoy se publican hacia las 7:30; de 8:00 a 13:59, sin datos nuevos, nombra la siguiente pasada (10:30 o 13:30); desde las 14:00 vuelve al texto neutro, sin prometer nada. Margen de 30 min por lo que tardan la tarea, «Publicar» y Pages. Las horas están en una constante de `app.js`. |
| 2026-12-18 | **El service worker solo guarda HTML como portada (v43).** Revisión externa del 18-12-2026, reproducida en v42: toda navegación pasaba por `cacheFirst()` con la clave de `index.html`, y cualquier respuesta 200 se guardaba ahí, así que abrir una foto de un Imprescindible en otra pestaña («Abrir imagen en otra pestaña» en el móvil), un JSON o `sw.js` y volver a `/` enseñaba ese fichero en lugar de la web (sin red se quedaba así). Ahora solo la portada (la raíz del alcance o `index.html`, con cualquier `?query`) pasa por el service worker (`navigate()`), y solo se guarda bajo `index.html` una respuesta `ok`, `basic` y `text/html`. **Las demás navegaciones del mismo origen no llevan `respondWith`**: van a la red sin tocar la caché y, sin conexión, el navegador da su error normal, no la portada. El `cache.put()` de `cacheFirst()` se espera dentro de la promesa que va a `waitUntil()`, para no perder la copia nueva si el navegador para el service worker antes. No cambian las ramas de datos ni la sonda `?mudanza`. Test estático en `test_sw_navegaciones.py` |
| 2026-12-18 | **Un dato anómalo de una fuente no tumba la publicación.** En KulturKlik, un elemento de `items` que no es objeto se descarta y cuenta como `no_validos`. GeoBilbao exige que `features` sea una lista (`SourceError` si no lo es), omite los `feature` que no son objetos y trata un `properties` no objeto como vacío; también omite geometrías y fechas con tipos inválidos. En Euskalmet, los elementos de los `set` de horas y días que no son objetos se omiten; `trends`, `trendsByDate` y los `set` con tipos incorrectos se tratan como ausentes, y un ayudante `_dict()` evita errores en objetos anidados como `symbolSet`, `nameByLang`, `windspeed` y `winddirection`. Si no queda ninguna previsión reconocible, `build()` lanza `EuskalmetError` y `main()` conserva el `tiempo.json` publicado con código 0. **No se añade un `except Exception` general:** los errores de programación siguen fallando. Tests con `null`, números y cadenas en los tres módulos, incluido `main()` con respuestas mal formadas creadas en una carpeta temporal. |
| 2026-12-18 | **Una caché rota no desactiva los lugares ni las correcciones.** `load_places()` y `load_cache()` se cargan por separado en `main()`: `lugares.json` ausente o inválido aborta con código 1 y sin escribir; `geocache.json` ausente o inválido deja una caché vacía, con aviso en el resumen si existía y estaba rota. El geocodificador se crea siempre con los lugares curados, así que también se aplican la deducción, GeoBilbao y las correcciones. Si hay que escribir una caché nueva, la rota se renombra antes como `geocache.json.rota` (ignorada en `.gitignore`). **CP estricto:** cuando la dirección tiene un CP esperado, `accept_result()` exige que la respuesta de Nominatim traiga exactamente ese CP; uno ausente o distinto se rechaza. La caché actual no conserva el CP de las respuestas originales: tiene 2 entradas aceptadas y solo 1 parte de una dirección con CP esperado, así que no se puede auditar retrospectivamente ese dato. **`nombre_eu` indexado** como un alias más para reconocer y deducir el lugar desde textos en euskera. Con las fixtures no cambia ningún evento: 372 eventos, 299 con coordenadas, y los mismos `lugar_deducido`, `varios_lugares` y coords que en `main`. |
| 2026-12-18 | **IDs seguros y esquema completo antes de escribir.** Todo `id` de evento debe ser una cadena que cumpla `^[A-Za-z0-9_-]{1,64}$`. Se comprueba al leer las dos fuentes: KulturKlik descarta el elemento y suma `no_validos`; `parse_xml_events()` hace lo mismo con un contador opcional y `main()` avisa de los descartes ES/EU. La auditoría previa encontró todos los IDs reales válidos: 29 en cada XML de las fixtures, 603 apariciones (535 únicos) en KulturKlik y 309 en `site/data/agenda.json`. `validate_agenda()` también exige `version == SCHEMA_VERSION`, `generado` legible con `datetime.fromisoformat()` y `fecha_feed` con `date.fromisoformat()`; cualquier error impide publicar. Como defensa en profundidad, `write_agenda()` valida todos los IDs y que cada ruta resuelta de escritura o borrado sea hija directa de `eventos/`, antes de crear o modificar ningún archivo. Las fixtures siguen produciendo los mismos 372 eventos. |
| 2026-12-18 | **XML y KulturKlik comparan la hora del mismo día.** Revisión externa del 18-12-2026: `_times()` juntaba `hora_texto` y todas las horas de `horas_dia`, de todos los días, así que un evento municipal en un teatro con las 18:00 el día 10 y las 20:00 el 11 emparejaba por «lugar, día y hora» con uno de KulturKlik del día 11 a las 18:00, aunque el título no se pareciera, y la fusión le pasaba la ficha municipal equivocada (latente: no se ha visto en los datos publicados). Ahora `match.hours_match()` mira, para cada día del evento de KulturKlik (de `inicio` a `fin`), las horas de ese día en `horas_dia` de cada lado; el lado que no trae ese día usa su `hora_texto`, como antes. KulturKlik llega hoy siempre con `horas_dia: null` (`build_kk_event`), así que de su lado se usa `hora_texto`. Afecta a los dos motivos que usan la hora («lugar, día y hora» y «título» de una palabra) y a la bonificación de 0,1. No cambian los umbrales ni el emparejamiento ES↔EU. Con las fixtures, las 19 parejas son las mismas que antes |
| 2026-12-18 | **Puesta al día de la documentación tras la revisión de Mistral 5 Flash.** Fase 9 cerrada (PR #46 y #53). Prueba con secretos hecha: la ejecución 50408396372 de Actions generó y desplegó `tiempo.json` con `generado` 2026-12-19T00:14:08+01:00, 24 horas y 7 días. El riesgo del Mac ya tiene alerta con «Comprobar datos publicados» (§4.6). «Cerca de mí» sale de ideas (PR #28, §5.3). «Comer y beber» está lista, pero `site/planes/imprescindibles.json` no tiene ningún lugar de `tipo: comer` |
| 2026-12-19 | **«Cerca de mí» filtra también los permanentes del mapa y los minimapas no tienen enlaces tabulables (v44).** `mapEvents()` pasa `view.near` a `matches()` al añadir los permanentes: es el mismo objeto que `buildView()` ya ha completado con `dist`, calculado una sola vez, así que mapa y lista aplican el mismo radio sin duplicar distancias. En `renderMiniMap()`, `renderPlaceMap()` y `renderRouteMap()`, tras añadir la atribución, todos sus enlaces reciben `tabindex="-1"`: siguen visibles y se pueden pulsar, pero no reciben foco dentro de un contenedor `aria-hidden`; el mapa grande no cambia. No hay claves de i18n nuevas. Tests estáticos en `test_mapa.py` y versiones sincronizadas con `test_versions.py`; la comprobación visual y la de Safari quedan pendientes para DeBilbao, porque el agente no dispone de navegador |
| 2026-12-19 | **Puesta al día de SPECS (19-12-2026).** Cinco correcciones de documentación, sin cambios de código. La cabecera pasa a 19-12-2026. BBF tiene coordenadas desde el 15-12-2026, puestas a mano por DeBilbao (`70ba360`); su origen aún no está anotado (§8) y su `nota` en `data/lugares.json` sigue diciendo «Sin coordenadas». §7.3 da por hechos «Comer y beber» y la cola (PR #44 y #45), pero sin primera carga. La misión de «Planificar la visita» pasa a «Hecho en parte». Los recuentos de `_revisar`, contados con un script: `eu` 203 de 307 textos; `en` y `fr` 307 de 307. |
| 2026-12-19 | **Horas parciales, datos inválidos de Euskalmet y árbol sucio en el Mac.** (1) `hours_match()` recorre todos los días del evento de KulturKlik: si un lado tiene `horas_dia` y falta ese día, no aporta horas por ese lado; `hora_texto` solo se usa cuando `horas_dia` es `null`. Se aplica a municipal y KulturKlik, al emparejamiento débil, al título de una palabra y a la bonificación. **Cambia** lo decidido en la fila del 18-12-2026 («el lado que no trae ese día usa su `hora_texto`»); la fila histórica no se reescribe. Con las fixtures se conservan las mismas 19 parejas y los 372 eventos. (2) En Euskalmet, una hora fuera de 0–23 se omite con aviso; también se omiten con aviso números no finitos o no convertibles y fechas que desbordan al convertirlas a Europe/Madrid, incluida la conversión de viento a km/h. Si no queda ninguna previsión, `main()` conserva el `tiempo.json` anterior o no escribe nada, con código 0; los errores de programación siguen fallando y no hay `except Exception` general. (3) `actualizar.sh` rechaza antes de descargar o procesar nada los cambios en índice o árbol y los ficheros nuevos no ignorados en `pipeline/` y `scripts/`, también con `--solo-cola`, y el mensaje indica la carpeta y `git status`. Sin cambios en `site/`, `VERSION` ni los horarios del Mac. |
| 2026-12-19 | **La agenda se genera en GitHub Actions y el Mac solo sube el XML municipal en bruto (fase 10).** Hasta ahora, si el Mac estaba apagado no se actualizaba nada, aunque solo `www.bilbao.eus` necesita el Mac (403 a la nube, §2.3) y el XML aporta poco: el 19-12-2026, 12 de 307 eventos (10 permanentes) y la `ficha_url` de 15. Se invierte la dependencia: (1) `actualizar.sh` descarga los cuatro ficheros con `pipeline/tools/descargar_ayuntamiento.py` a `data/ayuntamiento/` con nombres fijos (`agenda_es.xml`, `agenda_eu.xml`, `eventos_es.json`, `eventos_eu.json`), guardados byte a byte (`.gitattributes`), y `descarga.json` con la fecha y hora; hace commit y push solo de eso (y de la cola de lugares), a las mismas horas. Si el XML ES no se descarga, no se interpreta o trae 0 eventos, no toca nada; si falla el XML EU o un JSON (una página de error puede ser XML o JSON válido pero vacío: también cuenta como fallo), lo borra para no emparejar ficheros de días distintos. Nueva opción `--simular`, que descarga en una copia temporal y enseña qué cambiaría. (2) «Publicar» genera la agenda **en cada ejecución**, cada hora y en cada push (decisión de DeBilbao, frente a solo tras el push del Mac): `build_data.py --ayuntamiento data/ayuntamiento --offline --respaldo …`. En el Mac tarda unos 5 s. `site/data/` deja de versionarse (se quitan del índice sus 308 ficheros). (3) `--ayuntamiento` usa los ficheros solo si `descarga.json` tiene 7 días o menos en Europe/Madrid, como el respaldo de §4.3; si no, o si falta, aviso y solo KulturKlik. `fecha_ayuntamiento` es el día de la descarga. Con `--ayuntamiento` no se reutiliza la publicación anterior (`saved_municipal`): el respaldo son los propios ficheros. (4) `--respaldo`: si la agenda no se puede generar **por cualquier motivo** (no solo KulturKlik: también lugares o correcciones rotos o validación fallida), se descargan el `agenda.json` publicado y sus fichas con `?t=`, se validan y se escriben, con `::warning::`; si falta algo, `::error::`, código 1 y no se escribe nada, así que el job falla y Pages sigue con el despliegue anterior. Probado desde el Mac contra Pages: 307 fichas en 61 s, idénticas byte a byte a las de `main`. La alerta salta igual, porque `generado` envejece. (5) `--offline` en Actions: en las últimas pasadas del Mac había 0 peticiones a Nominatim y `data/geocache.json` no cambia desde el 11-12-2026, así que no hace falta `--solo-cache`; el log ya lista los lugares sin coordenadas (4 el 19-12-2026, los mismos que en el Mac). (6) `health.py`: sin la pasada de las 13:30, la regla de la tarde pasa a ser que `generado` no tenga más de 3 horas (dos ejecuciones perdidas: GitHub retrasa a veces los cron); `fecha_ayuntamiento` sigue como aviso. (7) Aviso de datos viejos (v45): `UPDATE_TIMES` se sustituye por `UPDATE_MINUTE = 20`; con datos de ayer, «Los de hoy se publican hacia las 0:50» antes de las 0:50 y, después, la siguiente ejecución (H:50); con datos de antes de ayer, o desde las 23:50, el texto neutro. Sin textos nuevos. **GeoBilbao da 403 desde Actions** (job `prueba`, 19-12-2026; el 13-12-2026 daba 200, y desde el Mac da 200 el mismo día): «Publicar» sigue sin la capa, con aviso, y pierde los 4 eventos que ubicaba ese día y unos 20 s de reintentos por ejecución. Pendiente decidir si el Mac sube también la capa en bruto (§8). La cola de lugares sigue en el Mac. **Transición:** la primera pasada del Mac tras la fusión ejecuta todavía el `actualizar.sh` viejo, que fallará al hacer `git add` de `site/data/` (ignorado); conviene lanzar `actualizar.sh --forzar` en el clon de la tarea justo después de fusionar. Hasta que el Mac suba `data/ayuntamiento/`, «Publicar» publica solo con KulturKlik |
| 2026-12-19 | **Lugares confirmados y ajustes tras la fase 10 (v46).** `lugares.json` suma Askabide, Iglesia de San Francisco de Asís (Quinta Parroquia), Parroquia de Nuestra Señora del Rosario y Avenida de San Adrián 18 (Panpin Dantza), con los puntos de DeBilbao redondeados a 5 decimales y alias específicos, sin «San Francisco» ni «Rosario» genéricos. OSM documenta el portal de Askabide (`node/5056092759`) y la iglesia (`way/203275368`), pero no sustituye sus puntos; en San Francisco se conserva el distrito Ibaiondo del encargo y se anota que OSM etiqueta Abando. La parroquia del Rosario no aparece en OSM y la consulta inversa sitúa su punto en Rekalde; el portal 18 de San Adrián tampoco aparece y el punto queda en Ibaiondo. Se añaden ocho correcciones por id con las fuentes confirmadas por DeBilbao, se quita la caducada de Plot Twist y TXALAINAK se deja a la deducción por «Askabide». (1) Los tests ya no escriben en `GITHUB_STEP_SUMMARY`: lo retiran en sus helpers y en los pasos de CI, porque cada llamada a `build_data.main()` añadía un resumen falso de las fixtures antes del resumen real. (2) `health.py` pasa de 3 a **6 horas** de margen: desde el 16-12 GitHub solo dispara el cron horario cada 4 a 6 horas y la alerta de las 11:17 podía fallar sin un fallo real; el cron no cambia. (3) El aviso de datos viejos solo promete «hacia las 7:45» antes de las 8:00, por el push fiable del Mac de las 7:30; desde las 8:00 y con datos de antes de ayer usa el texto neutro, y `status.staleNext` se elimina de los cuatro idiomas, para no prometer horas que el cron puede no cumplir |
| 2026-12-19 | **Horario en euskera de KulturKlik y distrito de San Francisco de Asís (v47).** (1) **Horario.** El índice añade `hora_texto_eu` (cadena o `null`): en KulturKlik, `clean_text(openingHoursEu)` solo si existe y difiere de `hora_texto`; si falta `openingHoursEs` pero hay `openingHoursEu`, `hora_texto` sigue en `null` y `hora_inicio`/`hora_fin` salen solo de `hora_texto`. Los eventos municipales lo llevan a `null` (las fechas y horas del XML EU no son fiables); al fusionar se conserva el de KulturKlik, y si GeoBilbao reescribe `hora_texto` se pone a `null`. `match.py` y `filters.js` siguen usando `hora_texto`. En la web, `hourText(event)` de `i18n.js` devuelve `hora_texto_eu` con `lang="eu"` si la interfaz está en euskera, `hora_texto` con `lang="es"` en `es`/`en`/`fr`, y `hora_texto_eu` si falta `hora_texto`; se usa en la nota de la tarjeta (`timeNote()` funciona igual con el texto en euskera), en la fila «Horario» de la ficha y en el `.ics`. Una agenda publicada sin el campo sigue funcionando. **Límite:** los 390 eventos de KulturKlik que traen el mismo texto en castellano en `openingHoursEs` y `openingHoursEu` (de 603 en las fixtures) siguen en castellano con `lang="es"`; no se traduce a máquina. El texto «1 y 15 de diciembre» que vio el usuario ya no está en los datos publicados del 19-12-2026, así que no se pudo ver qué trae su `openingHoursEu`. (2) **Distrito.** `iglesia-san-francisco` pasa de `Ibaiondo` a `Abando`, como dice OSM (`way/203275368`); se reescribe su `nota` para quitar la discrepancia y se conservan coordenadas y `confirmado_por`. `VERSION` v47 |
