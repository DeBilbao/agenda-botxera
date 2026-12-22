# Agenda Botxera

Web estática con interfaz en castellano, euskera, inglés y francés y contenidos en castellano y euskera, para decidir rápido **qué hacer en Bilbao**: hoy, mañana, el fin de semana o, con «Planes», cualquier día. Reúne la agenda cultural de **KulturKlik** (Open Data Euskadi, del Gobierno Vasco), que publica los eventos con un mes de antelación, y la **agenda municipal del Ayuntamiento de Bilbao** (Open Data), que aporta la oferta permanente y los programas municipales. Se usa cómodamente en el móvil, la tablet y el ordenador.

**Web:** <https://agendabotxera.eus/>

[![Agenda Botxera: dibujo de la silueta de Bilbao junto a la ría, con el nombre de la web, el lema «Qué hacer en Bilbao» y las fuentes de los datos](docs/captura.png)](https://agendabotxera.eus/)

> Web no oficial, sin relación con el Ayuntamiento de Bilbao ni con el Gobierno Vasco. Datos: [KulturKlik — Gobierno Vasco](https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es)), [Ayuntamiento de Bilbao — Open Data](https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural) ([CC BY 3.0 ES](https://creativecommons.org/licenses/by/3.0/es/)) y, para el tiempo, [Euskalmet — Gobierno Vasco](https://www.euskalmet.euskadi.eus/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es)).

## Índice

- [Qué ofrece](#qué-ofrece)
- [Cómo funciona](#cómo-funciona)
- [Los datos y sus límites](#los-datos-y-sus-límites)
  - [KulturKlik (Gobierno Vasco)](#kulturklik-gobierno-vasco)
  - [Agenda municipal (Ayuntamiento de Bilbao)](#agenda-municipal-ayuntamiento-de-bilbao)
  - [Cómo se juntan las dos fuentes](#cómo-se-juntan-las-dos-fuentes)
  - [De dónde salen las ubicaciones del mapa](#de-dónde-salen-las-ubicaciones-del-mapa)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Desarrollo en local](#desarrollo-en-local)
- [Actualizar la agenda](#actualizar-la-agenda)
  - [Automática, en un Mac](#automática-en-un-mac)
  - [Automática, en Linux (Raspberry Pi)](#automática-en-linux-raspberry-pi)
  - [A mano](#a-mano)
- [Publicación en GitHub Pages](#publicación-en-github-pages)
- [Cómo colaborar](#cómo-colaborar)
- [Documentación del proyecto](#documentación-del-proyecto)
  - [Historia del proyecto](#historia-del-proyecto)
- [Créditos y licencias](#créditos-y-licencias)

## Qué ofrece

- **Vistas de tiempo:** Hoy, Mañana, Fin de semana y Siempre disponible. «Hoy» se agrupa por franjas (mañana, tarde, noche, todo el día), deja las exposiciones en su propia sección y pliega lo que ya ha empezado.
- **Eventos con antelación:** «Mañana» y «Fin de semana» muestran la agenda completa de esos días, porque KulturKlik publica los eventos con hasta un mes de adelanto.
- **Filtros y búsqueda:** categorías (música, teatro y danza, cine, exposiciones, festivales, bertsolarismo…), gratis, idioma del evento y distrito. La búsqueda no distingue mayúsculas ni acentos y mira en los dos idiomas.
- **Barra de filtros cómoda en cualquier pantalla:** en el móvil, las categorías se deslizan con el dedo en la fila rápida; en el ordenador, llevan su icono, se arrastran con el ratón o la rueda y tienen flechas a los lados cuando quedan más.
- **Planes para cualquier día:** la pestaña «Planes» reúne paseos, hoy el **Anillo Verde de Bilbao (GR 228)** completo y en dos etapas, con su trazado en el mapa, distancia, desnivel, cómo llegar a la salida y el GPX oficial, y los **Imprescindibles**: 40 museos, iglesias y edificios de la ciudad, filtrables por categoría, con su sitio en el mapa, cómo llegar y, si tienen elemento en Wikidata, foto de Wikimedia Commons y texto de Wikipedia en castellano y euskera. Y **Comer y beber**: bares, restaurantes y sitios de copas elegidos por DeBilbao, con su «Por qué ir», sus fotos y, de OpenStreetMap, dirección, web, horario, teléfono, cocina, terraza y accesibilidad. **La función está lista, pero todavía no hay lugares de «Comer y beber» publicados.**
- **Mapa** con Leaflet y OpenStreetMap. A partir de 1024 px, lista y mapa se ven a la vez y están sincronizados.
- **«Dónde estoy» y «Cerca de mí»:** el punto azul en el mapa y un filtro de 500 m, 1 km o 2 km que pone primero lo que empieza en la próxima hora y, a igual hora, lo más cercano. La ubicación se pide solo al pulsar y se calcula en el navegador: no se guarda ni se envía.
- **«Varios lugares»:** los festivales, programas y desfiles que se reparten por la ciudad lo dicen en vez de aparecer como «sin ubicación».
- **Ficha de cada evento** con URL propia: imagen del evento, precio, botón para comprar entradas, añadir al calendario (`.ics`), cómo llegar, compartir, llamar y enlace a la ficha oficial.
- **Precio a la vista:** la tarjeta muestra el precio cuando es un importe breve («15 €», «15 / 18 €»); si no, está en la ficha.
- **Avisos de «Aplazado», «Cancelado» y «Agotadas»** en la tarjeta y en la ficha. Un evento cancelado no muestra el botón de entradas, y en uno agotado el botón lleva a la web de venta para comprobarlo.
- **Web del evento:** la ficha enlaza la página del evento en la web del teatro, la sala o el organizador.
- **Interfaz en cuatro idiomas:** castellano, euskera, inglés y francés; el idioma se elige según el del dispositivo o en el selector. Los contenidos de los eventos y planes siguen en castellano y euskera (en inglés y francés se marcan con su `lang` y un aviso discreto sugiere traducirlos con el navegador).
- **Modo claro y oscuro**, que sigue al sistema y se puede cambiar a mano.
- **PWA instalable** que funciona sin conexión tras la primera visita.
- **Estado en la URL:** cualquier vista con filtros se puede compartir y el botón «atrás» funciona.
- **Privacidad:** sin cookies y sin recursos de terceros, salvo las teselas del mapa, las imágenes de los eventos, que se cargan desde Open Data Euskadi solo al abrir una ficha y sin enviar de qué página vienen, y el recuento de visitas con [GoatCounter](https://www.goatcounter.com/) a través de `zenbat.agendabotxera.eus`, sin cookies ni datos personales: solo se envía qué vista o ficha se mira, nunca la búsqueda, los filtros ni la ubicación ([Recuento de visitas](#recuento-de-visitas)).
- **Estilo «botxero»:** rojo La Salve, logo del botxo y skyline de la ría, todo de dibujo propio.

## Cómo funciona

```
Raspberry Pi siempre encendida (systemd, 7:30 · 10:30 · 13:30, hora de Madrid)
  └─ scripts/actualizar.sh --sin-cola: descarga el XML ES + XML EU (+ JSON para recuperar
       formato) del Ayuntamiento → data/ayuntamiento/ en bruto → commit y push a main
Mac siempre encendido (launchd, cada hora de 8:00 a 23:00)
  └─ scripts/actualizar.sh --solo-cola: la cola de lugares → commit y push a main
GitHub Actions «Publicar» (cada hora y en cada push a main)
  └─ pasa los tests → pipeline Python (solo librería estándar)
       ├─ KulturKlik (API de Open Data Euskadi): eventos de hoy a 30 días
       └─ Ayuntamiento: los ficheros que ha subido el Mac, si tienen 7 días o menos
       → normaliza cada fuente
       → fusiona: si un evento está en las dos, se queda el de KulturKlik
         con el enlace a la ficha municipal; si solo está en el XML, se añade
       → ubica los eventos (lugares.json → caché) → valida
       → escribe site/data/ (índice + una ficha por evento), sin versionar
     → el tiempo (Euskalmet) → publica site/ en GitHub Pages
Navegador
  └─ site/ estático (HTML + CSS + JS vanilla, módulos ES, sin build)
       lee data/agenda.json → filtra y pinta → Leaflet para el mapa
       al abrir un evento, lee data/eventos/<id>.json
```

El navegador **nunca** lee las fuentes directamente: solo lee los ficheros que genera el pipeline en `site/data/`.

El XML municipal se descarga desde un ordenador y no desde GitHub Actions porque el servidor del Ayuntamiento bloquea las IPs de GitHub (ver [Actualizar la agenda](#actualizar-la-agenda)). Si ese equipo falla, la agenda sigue al día con KulturKlik.

## Los datos y sus límites

La web junta dos fuentes abiertas. El pie de la web y el mapa citan las dos con su licencia. El detalle completo está en [`SPECS.md`](SPECS.md) §2, §3 y §4.

La pestaña «Planes» usa una tercera fuente, el **Anillo Verde de Bilbao (GR 228)** del Ayuntamiento (GPX y fichas en datos.gob.es, CC BY 3.0 ES). Se importa una vez, a mano, con `pipeline/tools/importar_anillo_verde.py`, porque sus datos son de 2020 y no cambian. Los **Imprescindibles** salen de **Lugares de interés turístico** del Ayuntamiento (RDF, CC BY 3.0 ES): una selección de 40 lugares curada a mano en `data/imprescindibles.json` e importada con `pipeline/tools/importar_imprescindibles.py`. Para cambiar la selección hay un formulario local: `python3 pipeline/tools/editar_imprescindibles.py` abre `http://127.0.0.1:8765/`. Las fichas ampliadas (foto, texto, web, año y arquitectos) salen de **Wikidata, Wikipedia y Wikimedia Commons** a partir de un QID revisado a mano, con `importar_imprescindibles.py --wikimedia`; textos CC BY-SA 4.0 y cada foto con su licencia y su autor, siempre visibles. Se copian a la web: la página no llama a Wikimedia.

Los lugares de **Comer y beber** (y los Imprescindibles que no están en el RDF) se apuntan desde el móvil con una incidencia «Nuevo lugar» de GitHub, y el Mac los procesa en su siguiente pasada: el punto sale del enlace de compartir del mapa y el resto, de **OpenStreetMap** (dirección, web, horario; ODbL) y de Wikimedia. Cómo se usa: [`docs/cola-lugares.md`](docs/cola-lugares.md).

### KulturKlik (Gobierno Vasco)

[KulturKlik — Agenda cultural](https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/), en Open Data Euskadi. Licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). Es la **fuente principal**.

- **Qué aporta:** casi todos los eventos (unos 330 entre hoy y dentro de 30 días), con antelación, en castellano y en euskera, cada uno por separado (un ciclo de conciertos llega como un evento por concierto). También trae precio, entradas, imágenes y si el evento está aplazado o cancelado.
- **Límites:**
  - **No trae las coordenadas del recinto:** sus coordenadas son las del centro del municipio y no se usan nunca. El lugar se ubica por su nombre (ver [más abajo](#de-dónde-salen-las-ubicaciones-del-mapa)).
  - A veces no trae el lugar. Si el título o la descripción nombran **un solo** lugar conocido, se toma ese y se marca como deducido. Si no, se busca en la capa Eventos de GeoBilbao (los permisos para ocupar la calle) un permiso del mismo día y hora con un título parecido. Si nada encaja claramente, el evento se queda sin ubicación: mejor sin ubicación que en el sitio equivocado.
  - Usa códigos de idioma que no están documentados (`VI`, `OO`, `VS`). Esos eventos se publican sin idioma.
- Si KulturKlik falla, no se publica nada y la web sigue con los últimos datos buenos.

### Agenda municipal (Ayuntamiento de Bilbao)

[Agenda Municipal de Bilbao](https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural), en el portal Open Data del Ayuntamiento. Licencia [CC BY 3.0 ES](https://creativecommons.org/licenses/by/3.0/es/). **Complementa** a KulturKlik.

- **Qué aporta:** lo que KulturKlik no tiene, sobre todo la oferta permanente (Gabarra Athletic, funicular, grúa Carola…) y los programas municipales (Red de Caminantes). También el enlace a la ficha municipal de los eventos que están en las dos fuentes.
- **Límites:**
  - **Solo trae lo que está en marcha hoy.** Una actividad municipal de un solo día que no esté en KulturKlik no aparece hasta ese día. Por eso, en «Mañana» y «Fin de semana» la web avisa de que puede haber alguna más.
  - **Bloquea a GitHub Actions:** su servidor responde con un error 403 a las IPs de GitHub, así que se descarga desde un ordenador.
  - El XML en euskera tiene ids distintos y a veces fechas erróneas: las fechas se toman siempre del XML en castellano y los dos se emparejan por contenido.
  - El JSON tiene un error de arrastre (un evento hereda la descripción del anterior). Solo se usa para recuperar formato y siempre comprobado contra el XML.
  - Las descripciones llegan en HTML y se limpian en el pipeline (solo etiquetas permitidas y URLs rotas reparadas).
- Si el feed municipal falla, se publica igualmente con KulturKlik y con los eventos municipales de la última publicación que siguen vigentes (si tiene menos de 7 días).

### Cómo se juntan las dos fuentes

Un mismo concierto puede estar en las dos fuentes con títulos algo distintos («Bajo nieve» / «Rojo Nieve»). El pipeline los empareja por **fecha, hora y lugar** y después por el **parecido del título**. Si un evento está en las dos, se queda el de KulturKlik, que recibe el enlace a la ficha municipal y, si le faltan, el lugar y la dirección del XML. Si solo está en el XML, se publica tal cual. El registro de cada actualización lista los emparejados y los que no.

### De dónde salen las ubicaciones del mapa

0. **`data/correcciones.json`:** correcciones a mano por evento, cuando la fuente no dice el lugar (o lo dice mal) y alguien lo ha comprobado en otra fuente. Van primero y mandan sobre todo lo demás. El registro lista las aplicadas y las caducadas (su evento ya no sale), que se borran a mano.
1. **`data/lugares.json`:** unos 80 lugares revisados a mano, con los textos exactos con los que aparecen en las fuentes (en castellano y en euskera). Cada uno indica de dónde salen sus coordenadas:
   - **OpenStreetMap**, la mayoría, con el elemento de OSM (`osm`).
   - **[GeoBilbao](https://www.geobilbao.eus)**, el geoportal del Ayuntamiento, para bibliotecas y centros municipales que no están en OSM (`fuente`, `capa` e `id_geobilbao`).
   - Algunos los ha **confirmado el usuario**, que conoce la zona (`confirmado_por`).
2. **`data/geocache.json`:** respuestas guardadas de Nominatim.
3. **Nominatim** (el buscador de OpenStreetMap), como último recurso: como mucho una petición por segundo y siempre con caché.

Los festivales, programas y desfiles sin un lugar concreto salen como **«Varios lugares»** y no cuentan como «sin ubicación». Los eventos que quedan sin ubicación se ven en la lista, con su marca, y el mapa dice cuántos son.

Las muestras reales que usan los tests están en `pipeline/tests/fixtures/`: las del Ayuntamiento son del 10-12-2026 y las de KulturKlik, del 11-12-2026. Se guardan byte a byte, con sus `\r\n` originales: no las reformatees.

## Estructura del repositorio

```
├─ README.md  SPECS.md  AGENTS.md  CLAUDE.md
├─ pipeline/                 # Python, solo librería estándar
│   ├─ build_data.py         # CLI de entrada
│   ├─ sources.py            # descarga de los feeds (una petición por feed)
│   ├─ kulturklik.py         # descarga y normalización de KulturKlik
│   ├─ normalize.py          # fechas, horas, títulos, HTML, categorías
│   ├─ match.py              # emparejamiento ES/EU y XML/KulturKlik
│   ├─ geocode.py            # lugares.json → caché → Nominatim
│   ├─ corrections.py        # lee y valida data/correcciones.json
│   ├─ geobilbao.py          # lugar de eventos sin lugar, desde la capa Eventos de GeoBilbao
│   ├─ health.py             # comprueba que la web publicada tiene los datos de hoy
│   ├─ tools/                # exploración e importaciones a mano (no las usa el pipeline): Anillo Verde
│   └─ tests/                # unittest + fixtures reales
├─ data/
│   ├─ lugares.json          # lugares curados a mano (OSM y GeoBilbao)
│   ├─ correcciones.json     # lugar corregido a mano por evento
│   ├─ imprescindibles.json  # lugares de «Planes» (Imprescindibles y Comer y beber), curados
│   ├─ geocache.json         # caché de Nominatim (la genera el pipeline)
│   └─ ayuntamiento/         # XML y JSON municipales en bruto que sube la Raspberry Pi (o el Mac), con descarga.json
├─ scripts/
│   ├─ actualizar.sh         # sube el XML municipal en bruto (y la cola de lugares)
│   ├─ actualizar.command    # lo mismo con doble clic en macOS
│   ├─ procesar-cola.command # procesa ya la cola de lugares (doble clic)
│   ├─ programar-macos.sh    # la programa en un Mac (launchd); --solo-cola, solo la cola
│   └─ programar-linux.sh    # programa la agenda en Linux (systemd de usuario; Raspberry Pi)
├─ docs/captura.png          # captura del README (no se publica)
├─ docs/informes/            # informes de fuentes de datos
├─ docs/cola-lugares.md      # apuntar lugares desde el móvil (formulario y atajo del iPhone)
├─ docs/arquitectura.md      # diagrama de arquitectura (Mermaid)
├─ .github/ISSUE_TEMPLATE/nuevo-lugar.yml # formulario de la cola de lugares
├─ site/                     # lo que se publica en GitHub Pages
│   ├─ index.html  manifest.webmanifest  sw.js
│   ├─ css/  js/  i18n/  icons/  fonts/
│   ├─ vendor/leaflet/       # Leaflet 1.9.4 copiado en local
│   ├─ planes/planes.json    # pestaña «Planes» (Anillo Verde), importado una vez
│   ├─ planes/imprescindibles.json # pestaña «Planes» (Imprescindibles y Comer y beber): a mano o desde la cola
│   ├─ planes/fichas/  planes/fotos/ # fichas ampliadas y fotos de los lugares (--wikimedia)
│   └─ data/                 # lo genera «Publicar» en cada despliegue (no se versiona):
│       ├─ agenda.json       #   índice ligero de todos los eventos
│       ├─ eventos/<id>.json #   ficha de cada evento, se lee al abrirla
│       └─ tiempo.json       #   el tiempo (Euskalmet)
├─ .github/CODEOWNERS       # todo PR pide la revisión de DeBilbao
└─ .github/workflows/
    ├─ update.yml            # «Publicar»: tests + publicación en Pages
    ├─ tests.yml             # «Tests»: tests del pipeline en cada PR
    └─ salud.yml             # «Comprobar datos publicados»: avisa si la web está desfasada
```

## Desarrollo en local

Solo hace falta **Python ≥ 3.11** y un navegador. No hay dependencias que instalar, ni entorno virtual, ni npm.

```bash
# Tests del pipeline
python3 -m unittest discover -s pipeline/tests -v

# Generar los datos a partir de las fixtures (sin red), en una carpeta aparte
python3 pipeline/build_data.py \
  --es pipeline/tests/fixtures/AgendaMunicipal.xml \
  --eu pipeline/tests/fixtures/AgendaMunicipal_eu.xml \
  --json pipeline/tests/fixtures/EventosInfoBilbao.json \
  --json-eu pipeline/tests/fixtures/EventosInfoBilbao_eu.json \
  --kulturklik pipeline/tests/fixtures/kulturklik \
  --geobilbao pipeline/tests/fixtures/geobilbao/Eventos.json \
  --out /tmp/agenda-prueba/agenda.json --offline --today 2026-12-10

# Generar los datos con las fuentes reales (una petición por feed o página; úsalo con moderación)
python3 pipeline/build_data.py --out /tmp/agenda-prueba/agenda.json --offline

# Servir la web
python3 -m http.server 8000 -d site   # → http://localhost:8000
```

`site/data/` no se versiona: los datos publicados los genera «Publicar» en GitHub Actions. Para probar la web en local, genera antes la agenda con `--out site/data/agenda.json`.

Opciones del pipeline (`python3 pipeline/build_data.py --help`):

| Opción | Qué hace |
|---|---|
| `--es`, `--eu` | XML en castellano y en euskera (URL o fichero). Por defecto, los feeds reales |
| `--ayuntamiento` | Carpeta con los cuatro ficheros municipales en bruto y `descarga.json` (`data/ayuntamiento`), en vez de `--es`, `--eu`, `--json` y `--json-eu`. Solo se usan si la descarga tiene 7 días o menos |
| `--respaldo` | URL del `agenda.json` publicado: si no se puede generar la agenda, se vuelve a escribir esa, con sus fichas |
| `--json`, `--json-eu` | JSON para recuperar formato. `''` para omitirlos |
| `--kulturklik` | `api` (por defecto), una carpeta con las páginas guardadas, o `''` para omitirlo |
| `--geobilbao` | La capa Eventos de GeoBilbao (SPECS §2.4). Por defecto, el WFS; un fichero lee una descarga guardada; `''` omite el paso. Solo se usa si hay KulturKlik |
| `--out` | Fichero de salida (por defecto `site/data/agenda.json`) |
| `--correcciones` | Correcciones a mano por evento (por defecto `data/correcciones.json`; si no existe, ninguna) |
| `--offline` | No consulta Nominatim: usa solo `lugares.json` y la caché |
| `--today` | Fecha de referencia `AAAA-MM-DD` (por defecto, hoy en Europe/Madrid) |

Si KulturKlik falla, el pipeline **no sobrescribe** los datos y sale con error; con `--respaldo`, vuelve a escribir la agenda publicada. Si los ficheros municipales tienen más de 7 días, publica solo con KulturKlik (ver [Los datos y sus límites](#agenda-municipal-ayuntamiento-de-bilbao)).

Trucos para probar la web:

- El estado va en la URL: `?lang=eu&vista=finde&cat=musica&gratis=1&q=jazz#/evento/<id>`.
- Para probar con las fixtures a una hora concreta: `?ahora=2026-12-10T19:45`.
- El service worker cachea la app: si cambias JS, CSS o la lista de ficheros, sube `VERSION` en `site/sw.js` y todos los `?v=` (con `python3 pipeline/tools/subir_version.py`; lo exige `pipeline/tests/test_versions.py`). Para ver cambios al momento, usa una ventana privada o «Update on reload» en las DevTools.

## Actualizar la agenda

La agenda la genera el workflow «Publicar» en GitHub Actions **cada hora** y en cada push a `main`, con KulturKlik, la capa Eventos de GeoBilbao y los ficheros municipales de `data/ayuntamiento/`.

El servidor del Ayuntamiento **bloquea las IPs de GitHub Actions** (HTTP 403 en todo el dominio, sea cual sea el User-Agent). No se intenta saltar ese bloqueo, así que su XML se descarga desde un ordenador y se sube en bruto. Lo hace `scripts/actualizar.sh`, que debe ejecutarse desde `main`:

1. Se pone al día con `main` (y sube antes lo que una pasada anterior no pudo subir).
2. Si los ficheros ya se descargaron hoy (hora de Madrid), no hace nada. Así, el primero que lo ejecuta los actualiza para todos.
3. Si no, pasa los tests, descarga los cuatro ficheros (una petición por fichero) a `data/ayuntamiento/`, hace commit y push.
4. El push a `main` lanza «Publicar», que genera la agenda y publica la web en unos minutos.

**Dos equipos publican en `main`**: la Raspberry Pi sube la agenda y el Mac, la cola de lugares. Si el push se rechaza porque `main` ha avanzado, el script hace `git pull --rebase` y lo reintenta una vez; si hay conflicto (los dos han cambiado los mismos ficheros), aborta el rebase y falla con un mensaje claro. El commit que no se ha podido subir no bloquea nada: la pasada siguiente lo pone encima de `main` y lo sube y, si vuelve a chocar y solo toca datos que la tarea vuelve a generar, lo aparta en `refs/agenda-botxera/sin-subir/…` y descarga de nuevo.

Si el XML no se puede descargar, el script no toca los ficheros: «Publicar» sigue usándolos mientras tengan 7 días o menos y, después, publica solo con KulturKlik.

### Automática, en un Mac

Hasta diciembre de 2026 era el modo normal; ahora la agenda la descarga la Raspberry Pi ([Automática, en Linux](#automática-en-linux-raspberry-pi)) y el Mac se queda solo con la cola de lugares (`programar-macos.sh --solo-cola`, más abajo). En un Mac que esté siempre encendido, `scripts/programar-macos.sh` instala una tarea de launchd (el programador de tareas de macOS) que ejecuta `actualizar.sh` todos los días a las **7:30, 10:30 y 13:30** (hora del Mac). Si a esa hora está dormido, launchd lo ejecuta al despertar.

- **7:30 y 10:30:** sin `--forzar`. La de las 10:30 es un reintento: solo trabaja si la de las 7:30 no llegó a descargar el XML municipal.
- **13:30:** con `--forzar`, para recoger los eventos que el Ayuntamiento añade a lo largo de la mañana.

Como launchd no admite argumentos distintos por hora, el script decide según la hora a la que se ejecuta. Si se ejecuta a las 13:30 o más tarde (también con `--probar` o cuando el Mac despierta), la pasada es forzada.

El mismo script instala una **segunda tarea**, `io.github.debilbao.agenda-botxera.cola`, para la **cola de lugares**: cada hora en punto, de 8:00 a 23:00, ejecuta `actualizar.sh --solo-cola`. Con la cola vacía solo hace una petición a la API de GitHub y deja una línea en el registro. Las pasadas de la agenda también procesan la cola. Nunca corren dos a la vez: si ya hay una en marcha, la de la cola sale sin hacer nada y la de la agenda espera. Para procesarla ya, doble clic en `scripts/procesar-cola.command` del clon de la tarea (se puede poner en el Dock). Detalles: [`docs/cola-lugares.md`](docs/cola-lugares.md).

Se ejecuta desde un **clon dedicado** solo a esto, que no se usa para desarrollar. Tiene que estar fuera de Documentos, Escritorio, Descargas e iCloud, porque launchd no puede leer esas carpetas:

```bash
git clone https://github.com/DeBilbao/agenda-botxera.git ~/Servicios/agenda-botxera
cd ~/Servicios/agenda-botxera
git config user.name "DeBilbao"
git config user.email "33664199+DeBilbao@users.noreply.github.com"
scripts/programar-macos.sh              # instala (o reinstala) las dos tareas
scripts/programar-macos.sh --solo-cola  # deja solo la de la cola y quita la de la agenda
scripts/programar-macos.sh --probar     # lanza ahora la de la agenda, como launchd, y enseña el registro
scripts/programar-macos.sh --quitar     # las desinstala
```

Con `--solo-cola`, el Mac solo procesa la cola de lugares (que necesita `sips`, de macOS) y la descarga municipal la hace otro equipo.

Antes de instalar, el script comprueba que:

- El clon no está en una carpeta protegida.
- Está en `main` y tiene su propia identidad de git, para no usar la global.
- La tarea encontrará un `python3` ≥ 3.11. launchd usa un `PATH` mínimo, así que el script guarda en la tarea las carpetas de `python3`, `git` y `gh` que se usan en la terminal.
- `git push` funciona **sin pedir credenciales**. Lo comprueba con un push de prueba (`--dry-run`) en el mismo entorno que tendrá launchd. Si falla, propone `gh auth login` + `gh auth setup-git`, o pasar el remoto a SSH con la clave en el llavero.

El registro de cada ejecución, con fecha, hora, tipo de pasada (reintento o forzada) y código de salida, se guarda en `~/Library/Logs/agenda-botxera.log` (se queda con las últimas 5000 líneas). También se ve en la app Consola.

Como esta tarea hace commits en `main` varias veces al día, antes de trabajar en otro clon haz `git pull`.

### Automática, en Linux (Raspberry Pi)

Es el modo normal desde diciembre de 2026: una Raspberry Pi 4 con Debian 13 (arm64, Python 3.13 y systemd), siempre encendida, descarga la agenda municipal. `scripts/programar-linux.sh` instala un **servicio y un temporizador de systemd de usuario** (`agenda-botxera.service` y `agenda-botxera.timer`) que ejecutan `actualizar.sh --sin-cola`:

- a las **7:30 y 10:30**, sin forzar, y a las **13:30**, con `--forzar` (las tres en hora de **Europe/Madrid**, sea cual sea la zona del equipo);
- con `Persistent=true`: si a esa hora estaba apagada, la pasada se hace al arrancar (y, si es después de las 13:30, es forzada);
- **nunca** procesa la cola de lugares, que sigue en el Mac.

El registro va a **journald**: `journalctl --user -u agenda-botxera.service`. Si una pasada falla, ejecuta una **orden de aviso** opcional, `ORDEN "mensaje" "título"` (por defecto `/usr/local/bin/avisar`, si existe). Que falte o falle el aviso no cambia el resultado de la pasada.

El push se hace con una **deploy key con escritura**, una clave SSH que solo da acceso a este repositorio (ver [La deploy key de la Raspberry Pi](#la-deploy-key-de-la-raspberry-pi)). En la Raspberry Pi, con tu usuario y no con `sudo`:

```bash
ssh-keygen -t ed25519 -N "" -C agenda-botxera -f ~/.ssh/agenda_botxera
# Añade ~/.ssh/agenda_botxera.pub en GitHub (Settings → Deploy keys → Add deploy key, con «Allow write access»)
git clone -c core.sshCommand="ssh -i ~/.ssh/agenda_botxera -o IdentitiesOnly=yes" \
  git@github.com:DeBilbao/agenda-botxera.git ~/Servicios/agenda-botxera
cd ~/Servicios/agenda-botxera
git config user.name "DeBilbao"
git config user.email "33664199+DeBilbao@users.noreply.github.com"
sudo loginctl enable-linger "$USER"     # para que la tarea corra sin sesión abierta
scripts/programar-linux.sh              # instala (o reinstala) la tarea
scripts/programar-linux.sh --probar     # la lanza ahora y enseña el registro
scripts/programar-linux.sh --quitar     # la quita
scripts/programar-linux.sh --aviso /ruta/a/otra-orden   # instala con otra orden de aviso («ninguno», sin aviso)
```

Antes de instalar, el script comprueba que el clon está en `main` y tiene su propia identidad de git, que la tarea encontrará un `python3` ≥ 3.11, que `git push` funciona **sin pedir credenciales** (push de prueba con `--dry-run` y `BatchMode=yes`) y que **linger** está activo; si no lo está, indica la orden. La orden de aviso hay que repetirla con `--aviso` cada vez que se reinstala.

**Para pasar la agenda del Mac a la Raspberry Pi**, seguido y lejos de las 7:30, 10:30 y 13:30: instala y prueba la tarea en la Raspberry Pi y, después, en el Mac, `~/Servicios/agenda-botxera/scripts/programar-macos.sh --solo-cola`.

#### La deploy key de la Raspberry Pi

La Raspberry Pi no tiene la cuenta de DeBilbao, sino una **deploy key con escritura**: una clave SSH ligada solo a este repositorio. Los commits llevan como autor la identidad noreply de DeBilbao (la del clon), pero el push lo hace la clave.

El *ruleset* «Proteger main» exige PR, aprobación y tests, y hasta ahora su única excepción era DeBilbao. Para que la Raspberry Pi pueda hacer push directo a `main`, hay que añadir **«Deploy keys»** a la lista de excepciones (*Bypass list*, «Always allow») del ruleset: **Settings → Rules → Rulesets → Proteger main → Bypass list → Add bypass → Deploy keys**. Así:

- Cualquier deploy key **con escritura** del repositorio se salta el ruleset, así que debe haber **solo una**, la de la Raspberry Pi. Las de solo lectura no pueden hacer push.
- La clave privada vive solo en la Raspberry Pi (`~/.ssh/agenda_botxera`), sin frase, para que la tarea no pida nada. **Nunca** va al repositorio ni a un PR.
- Si la Raspberry Pi se pierde o se reinstala, borra la clave en **Settings → Deploy keys** y crea otra.

### A mano

Si no hay ningún equipo programado, o para repetir una actualización en el momento:

```bash
scripts/actualizar.sh            # o doble clic en scripts/actualizar.command (macOS)
scripts/actualizar.sh --forzar   # descarga aunque ya se haya hecho hoy
scripts/actualizar.sh --sin-cola # la agenda sin la cola de lugares (combinable con --forzar)
scripts/actualizar.sh --solo-cola  # solo la cola de lugares (o doble clic en scripts/procesar-cola.command)
scripts/actualizar.sh --simular  # descarga en una copia temporal y enseña qué subiría, sin commit ni push
```

El Ayuntamiento actualiza su agenda a lo largo de la mañana. Si se ejecuta muy temprano, puede que falten eventos municipales: más tarde se puede repetir con `--forzar`.

Si el Ayuntamiento permite algún día el acceso desde la nube, «Publicar» podría descargar el XML directamente y la Raspberry Pi dejaría de hacer falta.

## Publicación en GitHub Pages

El workflow [`.github/workflows/update.yml`](.github/workflows/update.yml) («Publicar») pasa los tests, genera la agenda y el tiempo y publica `site/` en Pages en cada push a `main` y cada hora. También se puede lanzar a mano desde **Actions → Publicar → Run workflow**. Los PR pasan los tests con el workflow «Tests» ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)), que no publica nada.

Dos veces al día, el workflow «Comprobar datos publicados» ([`.github/workflows/salud.yml`](.github/workflows/salud.yml)) lee el `agenda.json` publicado y falla si no tiene los datos que tocan; GitHub avisa del fallo por email. Para probarlo a mano: `gh workflow run salud.yml` (o con `-f url=<otro agenda.json>`).

### El repositorio tiene que ser público

En una cuenta gratuita de GitHub, Pages solo funciona con repositorios **públicos**. Con un plan de pago (Pro) también funciona con repos privados, pero la web sigue siendo pública: solo se oculta el código. Este proyecto no usa servicios de pago, así que el repo es público.

### Montarlo desde cero (por ejemplo, en un fork)

1. **Repositorio.** Crea un repositorio **público** y sube el código a `main`.
2. **Activar Pages.** En **Settings → Pages → Build and deployment → Source**, elige «GitHub Actions». No hay que elegir rama.
3. **Permisos de Actions.** En **Settings → Actions → General**, comprueba que Actions está permitido. El workflow declara sus propios permisos (`pages: write` e `id-token: write`).
4. **URL pública.** Cambia la URL en `site/index.html` (los `hreflang`, `og:url` y `og:image`), `site/robots.txt`, `site/sitemap.xml`, `pipeline/health.py`, `.github/workflows/salud.yml` y `scripts/actualizar.sh`. En un fork, cambia también la URL del repositorio en el `User-Agent` de `pipeline/sources.py` y `pipeline/tools/wikimedia.py`.
5. **Primera ejecución.** Ve a **Actions → Publicar → Run workflow** (rama `main`). Al terminar, el job `deploy` muestra la URL de la web.
6. **Datos.** «Publicar» genera la agenda cada hora con KulturKlik. Para añadir el XML municipal, programa su descarga en un equipo Linux con `scripts/programar-linux.sh` (ver [Automática, en Linux](#automática-en-linux-raspberry-pi)) o en un Mac con `scripts/programar-macos.sh` (ver [Automática, en un Mac](#automática-en-un-mac)), o ejecuta `scripts/actualizar.sh` cada día.

### Si se renombra el repositorio

Con [dominio propio](#dominio-propio), renombrar el repositorio **ya no cambia la URL pública** de la web: solo cambia la dirección de `debilbao.github.io`, y la vieja deja de redirigir al dominio. Lo que sigue es cómo se hizo antes de tenerlo.

La URL de Pages depende del nombre del repo (`https://<usuario>.github.io/<repo>/`) y **no se redirige**: la antigua da 404. El repo se llamó `bilbao-agenda-claude` y luego `bilbao-agenda` (web en `https://debilbao.github.io/bilbao-agenda/`); hoy es `agenda-botxera`. El último cambio se hizo así:

1. **Preparar el PR** con las URLs nuevas (paso 4 de la guía anterior, más README, SPECS y AGENTS), `VERSION` del service worker subida y, en `site/js/app.js`, la baja del service worker del ámbito viejo: si no, quien vuelva a la dirección antigua sigue viendo la app vieja desde la caché, con los datos congelados, en vez de un 404. Se puede preparar antes de renombrar: GitHub redirige los push del nombre viejo al nuevo.
2. **Renombrar**, lejos de las horas de la descarga municipal (7:30, 10:30 y 13:30): **Settings → General → Repository name** → **Rename**. Desde ese momento la URL antigua da 404 y la web se sirve en la nueva, con los enlaces internos viejos hasta fusionar el PR.
3. **Cambiar el remoto** en cada clon (el de trabajo y `~/Servicios/agenda-botxera`), y también en OpenCode y en la configuración del proyecto de Claude:
   ```bash
   git remote set-url origin https://github.com/DeBilbao/agenda-botxera.git
   git ls-remote origin main
   ```
4. **Fusionar el PR** (`gh pr merge <n> --merge --delete-branch --repo DeBilbao/agenda-botxera`) y hacer `git switch main && git pull --ff-only`.
5. **Comprobar** que **Settings → Pages** sigue en «GitHub Actions», que «Publicar» termina en verde y que la web nueva funciona, también en Safari y en el iPhone.
6. **Tarea del Mac:** la carpeta del clon, la etiqueta del LaunchAgent y el registro siguen el nombre del repositorio. Si cambian, sigue los pasos de [Mover la tarea del Mac a otro nombre](#mover-la-tarea-del-mac-a-otro-nombre).
7. **Avisar** a quien usaba la dirección vieja. El idioma y el tema se conservan (mismo origen, y la app migra las claves de `localStorage` si cambian de nombre), pero quien instaló la app en la pantalla de inicio tiene que borrarla y volver a añadirla desde la dirección nueva.

Ojo:
- Si el nombre nuevo coincide con el **antiguo nombre de otro repo** tuyo, GitHub redirige a ese otro repo hasta que el renombrado se completa. Antes de hacer push, comprueba que `git ls-remote origin` muestra tu `main`.
- Si algún día se crea un repositorio con un **nombre viejo** (`bilbao-agenda`, por ejemplo), GitHub deja de redirigir ese nombre al repo renombrado. Antes, cambia los remotos de todos los clones.

#### Mover la tarea del Mac a otro nombre

Cuando cambian `LABEL`, `LOG` y `SUGGESTED` en `scripts/programar-macos.sh`, el nombre anterior va en `OLD_LABEL` y `OLD_LOG`: al instalar, el script quita la tarea vieja y pone el registro viejo delante del nuevo. Hazlo todo seguido, lejos de las horas de la tarea (7:30, 10:30 y 13:30). Con los nombres del último cambio (`bilbao-agenda` → `agenda-botxera`):

1. Fusiona el PR que cambia los nombres y actualiza el clon de trabajo (`git switch main && git pull --ff-only`).
2. Comprueba que la tarea no está en marcha: `launchctl print gui/$(id -u)/io.github.debilbao.bilbao-agenda | grep state` tiene que decir `state = not running`.
3. Actualiza el clon de la tarea y cámbiale el nombre a la carpeta:
   ```bash
   git -C ~/Servicios/bilbao-agenda pull --ff-only
   mv ~/Servicios/bilbao-agenda ~/Servicios/agenda-botxera
   git -C ~/Servicios/agenda-botxera remote -v
   ```
4. Instala la tarea desde la carpeta nueva y pruébala:
   ```bash
   ~/Servicios/agenda-botxera/scripts/programar-macos.sh
   ~/Servicios/agenda-botxera/scripts/programar-macos.sh --probar
   ```
5. Comprueba que solo queda la nueva: `launchctl list | grep debilbao`, `ls ~/Library/LaunchAgents | grep debilbao` y `ls ~/Library/Logs | grep -i agenda`.

### Dominio propio

La web se sirve en **<https://agendabotxera.eus/>** con GitHub Pages:

- **Dominio verificado** en la cuenta de GitHub (registro `TXT`), para que nadie más pueda usarlo en Pages.
- **DNS:** registros `A` y `AAAA` de la raíz a las IP de Pages, y `www` con un `CNAME` a `debilbao.github.io`.
- **Settings → Pages → Custom domain:** `agendabotxera.eus`, con **Enforce HTTPS**.
- **Sin fichero `CNAME`** en el repositorio: se publica con Actions y el dominio vive en la configuración de Pages.
- `https://debilbao.github.io/agenda-botxera/` **redirige** al dominio con un 301 y conserva la consulta (`?lang=eu`). Para quien tenía la app vieja en caché, `site/js/app.js` hace de puente (`checkMoved()`).

Los pasos, las comprobaciones y la vuelta atrás están en [`docs/informes/dominio-propio.md`](docs/informes/dominio-propio.md).

**¿Ves una versión antigua de la web?** Si usabas la dirección vieja, abre <https://agendabotxera.eus/> directamente o borra los datos del sitio `debilbao.github.io` en tu navegador. Si la tenías instalada en la pantalla de inicio, bórrala y vuelve a añadirla desde la dirección nueva.

### Recuento de visitas

Las visitas se cuentan con [GoatCounter](https://www.goatcounter.com/), sin cookies y con datos agregados. El panel está en <https://agendabotxera.goatcounter.com/>. El recuento va por un subdominio propio (`zenbat`, CNAME a GoatCounter) para que no lo corten los bloqueadores que solo miran el dominio.

- **Sin el script de GoatCounter:** `site/js/stats.js` llama directamente a `https://zenbat.agendabotxera.eus/count`, que es lo único de GoatCounter que admite la CSP.
- **Qué se envía:** la vista (`/`, `/manana`, `/finde`, `/siempre`, `/planes`) o la ficha (`/evento/<id>`, `/plan/<id>`), su título, el ancho de pantalla y, en la primera vista, solo el dominio de la web de la que se llega, si es otra.
- **Qué no se envía nunca:** la búsqueda, los filtros, el modo lista o mapa, el idioma ni nada de «Dónde estoy» o «Cerca de mí».
- **Cuándo no cuenta:** fuera de `agendabotxera.eus` (en local, por ejemplo), en navegadores automatizados (`navigator.webdriver`), con `?ahora=` y en los navegadores excluidos. «No rastrear» y Global Privacy Control no lo impiden: el recuento no usa cookies ni datos personales (SPECS §12). Filtrar, buscar o cambiar de idioma no suma visitas.
- **No contar tus propias visitas:** abre <https://agendabotxera.eus/?contar=no> una vez en cada navegador (se guarda en ese navegador). Para volver a contarlas, <https://agendabotxera.eus/?contar=si>.

## Cómo colaborar

Hay tres formas sencillas de ayudar:

- **Revisar las traducciones.** Las traducciones marcadas con `"_revisar": true` en `site/i18n/eu.json`, `en.json` y `fr.json` necesitan que las revise una persona. Al validar una, quita la marca y deja solo el texto. Las listas de días y meses y los textos del aviso de arranque de `site/js/boot.js` no admiten la marca; también hay que revisarlos. La lista está en [`SPECS.md`](SPECS.md) §8.
- **Curar lugares.** El registro de cada actualización lista los lugares sin coordenadas. Para añadir uno a `data/lugares.json`, verifica sus coordenadas en OpenStreetMap (anota el elemento en `osm`) o en GeoBilbao (anota `fuente`, `capa` e `id_geobilbao`), y pon como `alias` el texto exacto con el que aparece en las fuentes (lugar o dirección, en ES y EU). Si no hay un punto claro, mejor dejarlo fuera. `data/geocache.json` lo genera el pipeline: no lo edites a mano.
- **Avisar de errores** abriendo un issue.

Para cambios de código:

- Lee antes [`SPECS.md`](SPECS.md) (qué se construye y por qué) y [`AGENTS.md`](AGENTS.md) (convenciones).
- **Sin dependencias nuevas:** el pipeline usa solo la librería estándar de Python; el frontend es HTML, CSS y JS vanilla. La única excepción es Leaflet.
- **Nada de terceros en tiempo de ejecución:** sin CDNs, Google Fonts, analítica con cookies ni cookies. Las excepciones son las teselas de OpenStreetMap, las imágenes de KulturKlik y el recuento de visitas (`https://zenbat.agendabotxera.eus/count`, subdominio propio que apunta a GoatCounter, sin su script).
- Los textos de la interfaz van solo en `site/i18n/*.json` (castellano, euskera, inglés y francés), nunca en el código; cada clave nueva va en todos los diccionarios.
- Las fechas se calculan siempre en Europe/Madrid.
- Una rama por cambio (`fase-N-<tema>`, `fix/<tema>` o `docs/<tema>`), creada desde `main` actualizado, y un PR hacia `main`. **Todo PR necesita la aprobación de DeBilbao** (CODEOWNERS), que es quien fusiona. Commits en castellano y en imperativo, con tu identidad noreply de GitHub.
- Los tests (`python3 -m unittest discover -s pipeline/tests`) tienen que pasar antes de cada commit; el workflow «Tests» los repite en cada PR.
- Si tocas JS o CSS, sube `VERSION` y todos los `?v=` (con `python3 pipeline/tools/subir_version.py`). Si otro PR abierto también los sube, el que se fusione en segundo lugar se pone al día con `main` (merge, no rebase) y sube a un número mayor que los dos. El detalle está en [`AGENTS.md`](AGENTS.md), «Colaboradores».
- Los textos nuevos en euskera, inglés y francés llevan `"_revisar": true` hasta que los revise una persona.
- Si tomas una decisión que no estaba en SPECS, anótala en el registro de decisiones (SPECS §12).

## Documentación del proyecto

| Documento | Para qué sirve |
|---|---|
| [`SPECS.md`](SPECS.md) | Misión, fuentes, arquitectura, UX, plan por fases, pendientes y **registro de decisiones** (§12) |
| [docs/arquitectura.md](docs/arquitectura.md) | Diagrama de arquitectura: fuentes, Raspberry Pi, Mac, GitHub, Actions y navegador, y los cinco relojes |
| [`AGENTS.md`](AGENTS.md) | Reglas técnicas para cualquier agente de IA (y útiles para personas): arquitectura, reglas de datos, acceso a las fuentes y actualización |
| [`CLAUDE.md`](CLAUDE.md) | Cómo trabaja Claude Code en el repositorio: encargos, flujo de git y verificación |

### Historia del proyecto

El proyecto se ha desarrollado con agentes de IA siguiendo esas instrucciones:

1. **Fases 1 a 5:** pipeline de datos, frontend, mapa, extras de UX y publicación en GitHub Pages.
2. **Identidad «botxera»** y paso a la actualización desde un ordenador, por el bloqueo del Ayuntamiento a GitHub Actions.
3. **Fase 6, KulturKlik:** pasa a ser la fuente principal y el XML municipal la complementa. Trajo la fusión de las dos fuentes, categorías nuevas (cine, bertsolarismo, fiestas y festivales), el índice ligero con una ficha por evento y unos 40 lugares nuevos.
4. **Arreglos del 12-12-2026:**
   - Barra de filtros en una sola fila y arrastrable en el ordenador.
   - Actualización automática en un Mac con launchd.
   - «Varios lugares» para festivales, programas y desfiles, y lugar deducido del texto.
   - Lugares nuevos de OpenStreetMap, de GeoBilbao y confirmados por el usuario: los eventos de hoy sin ubicación bajaron de 21 a 5.
   - Créditos de las dos fuentes en la web y este README.
5. **Cierre de la fase 6:** precio, entradas, avisos de aplazado o cancelado, imágenes de KulturKlik y sección propia para las exposiciones en «Hoy».
6. **Fases 7 y 8 (13 y 14-12-2026):** la capa Eventos de GeoBilbao para ubicar eventos, el nombre «Agenda Botxera», la alerta de datos caducados, la pestaña «Planes» con el Anillo Verde y los Imprescindibles (con fotos y textos de Wikimedia), «Dónde estoy» y «Cerca de mí», una interfaz más ligera y la llegada del primer colaborador.

El registro detallado de cada decisión está en [`SPECS.md`](SPECS.md) §12.

**Qué viene ahora:** el [plan por fases](SPECS.md#7-plan-del-proyecto) y la [lista de pendientes](SPECS.md#8-pendientes) están en `SPECS.md`.

## Créditos y licencias

- **Código y dibujos propios:** licencia [MIT](LICENSE). No cubre los datos ni los componentes de terceros, que mantienen sus licencias:
- **Datos de eventos:**
  - [KulturKlik — Gobierno Vasco](https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/) (Open Data Euskadi), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es).
  - [Ayuntamiento de Bilbao — Open Data](https://www.bilbao.eus/opendata/es/catalogo/dato-agenda-cultural), [CC BY 3.0 ES](https://creativecommons.org/licenses/by/3.0/es/).
  - La web cita las dos fuentes en el pie y en el mapa.
- **Paseos (pestaña «Planes»):** [Anillo Verde de Bilbao (GR 228)](https://datos.gob.es/es/catalogo/l01480209-anillo-verde-de-bilbao), del Ayuntamiento de Bilbao — Open Data, [CC BY 3.0 ES](https://creativecommons.org/licenses/by/3.0/es/): trazados GPX y descripciones, importados una vez. La ficha de cada paseo y el mapa de la pestaña lo citan.
- **Imprescindibles (pestaña «Planes»):** [Lugares de interés turístico](https://datos.gob.es/es/catalogo/l01480209-lugares-de-interes-turistico) del Ayuntamiento de Bilbao — Open Data, [CC BY 3.0 ES](https://creativecommons.org/licenses/by/3.0/es/). Las fichas ampliadas usan datos de [Wikidata](https://www.wikidata.org) (CC0), textos de [Wikipedia](https://es.wikipedia.org) ([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.es)) y fotos de [Wikimedia Commons](https://commons.wikimedia.org), cada una con su autor y su licencia en la ficha.
- **Comer y beber (pestaña «Planes»):** selección de Agenda Botxera. Dirección, web, horario, teléfono, cocina, terraza y accesibilidad de [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL), citado en cada ficha. Fotos propias de Agenda Botxera, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es), publicadas sin metadatos. De Google Maps y Apple Maps solo se toma el punto del enlace que se comparte, nunca fotos, reseñas, horarios ni textos.
- **El tiempo:** [Euskalmet, Agencia Vasca de Meteorología](https://www.euskalmet.euskadi.eus/) (Gobierno Vasco), API meteorológica de Open Data Euskadi, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). Lo citan la página del tiempo y el pie de la web. Los iconos del cielo son dibujos propios. Se genera cada hora en GitHub Actions con una clave que vive en los secretos del repositorio, nunca en la web.
- **Mapa:** © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL). Geocodificación con [Nominatim](https://nominatim.org/), con caché y como máximo una petición por segundo.
- **Coordenadas de equipamientos municipales:** [GeoBilbao](https://www.geobilbao.eus), el geoportal del Ayuntamiento de Bilbao (capas de bibliotecas y centros municipales), anotadas lugar por lugar en `data/lugares.json`. Su capa Eventos (permisos de uso de la vía pública) ubica algunos eventos de KulturKlik que llegan sin lugar: de ella solo se toman el espacio, sus coordenadas y la hora.
- **[Leaflet](https://leafletjs.com) 1.9.4:** licencia BSD-2-Clause, en `site/vendor/leaflet/LICENSE`.
- **Big Shoulders Display:** SIL Open Font License 1.1, en `site/fonts/OFL.txt`.
- **Logo, iconos y skyline:** dibujos propios (MIT). No se usan el escudo, el logo ni la marca del Ayuntamiento ni del Gobierno Vasco.
