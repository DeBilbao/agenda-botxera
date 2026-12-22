# AGENTS.md — Agenda Botxera

Instrucciones técnicas para cualquier agente de IA que trabaje en este repositorio, y útiles también para personas. **Qué es el proyecto, su estado y lo que queda por hacer están en [`SPECS.md`](SPECS.md)**: plan en §7, pendientes en §8 y registro de decisiones en §12.

## Qué es este proyecto

Una web estática con interfaz en castellano, euskera, inglés y francés y contenidos en castellano y euskera, con la agenda cultural de Bilbao. Está pensada para el móvil, la tablet y el ordenador, y el foco es la experiencia de usuario. El objetivo a medio plazo es una guía de la ciudad (SPECS §1). Se publica en GitHub Pages con dominio propio: <https://agendabotxera.eus/> (la dirección vieja, `https://debilbao.github.io/agenda-botxera/`, redirige ahí).

## Arquitectura en una vista

```
Raspberry Pi (systemd → scripts/actualizar.sh --sin-cola): XML Agenda Municipal ES/EU (+ JSON para formato)
  de www.bilbao.eus, que da 403 a la nube → data/ayuntamiento/ en bruto + descarga.json → commit y push a main
Mac (launchd → actualizar.sh --solo-cola, cada hora): la cola de lugares, incidencias «Nuevo lugar»:
  enlace del mapa → OSM → Wikimedia → data/imprescindibles.json → commit y push a main
        │
        ▼
GitHub Actions «Publicar» (cada hora, minuto 20 UTC, y en cada push a main): tests →
  pipeline/ (Python, solo librería estándar), build_data.py --ayuntamiento data/ayuntamiento --offline
    KulturKlik (API de Open Data Euskadi; fuente principal, de hoy a 30 días)
    + los ficheros municipales si tienen 7 días o menos (complemento: permanentes y programas)
    + capa Eventos de GeoBilbao (permisos de uso de la vía pública; solo para ubicar)
    normaliza → empareja ES/EU → fusiona XML y KulturKlik
    → ubica: data/lugares.json (OSM, GeoBilbao, confirmados por el usuario) → caché (sin Nominatim)
    → eventos de KulturKlik sin lugar: lugar deducido del texto → capa Eventos de GeoBilbao
    → valida → site/data/agenda.json (índice) + site/data/eventos/<id>.json (fichas), sin versionar
    (si no puede generarla: vuelve a publicar la de la web, con sus fichas)
  → el tiempo (Euskalmet → site/data/tiempo.json, sin versionar) → site/ a GitHub Pages
        │  (dos veces al día, «Comprobar datos publicados» avisa por email si la agenda publicada no se regenera)
        ▼
Navegador: site/ estático (HTML, CSS y JS vanilla, módulos ES, sin build) + Leaflet

Importaciones a mano, desde el Mac: Anillo Verde (GPX → site/planes/planes.json), Lugares de interés
turístico (RDF + data/imprescindibles.json → site/planes/imprescindibles.json), Destacados
(data/destacados.json → site/planes/destacados.json) y, con --wikimedia, Wikidata, Wikipedia y Commons
(→ site/planes/fichas/ y site/planes/fotos/; la web no llama a Wikimedia).
```

El detalle está en SPECS §2 (fuentes), §3 (normalización) y §4 (arquitectura y modelo de datos). El diagrama completo está en [`docs/arquitectura.md`](docs/arquitectura.md).

## Reglas de oro

1. **Encargos acotados.** Cada encargo va en su rama y su PR (CLAUDE.md). Al terminar, para, resume y espera al usuario. Cualquier PR necesita la aprobación de @DeBilbao (CODEOWNERS). Nadie fusiona salvo él. Con más de una persona, mira «Colaboradores».
2. **Si algo no está en SPECS o es ambiguo, pregunta** antes de decidir. Las decisiones nuevas se anotan en SPECS §12.
3. **UX primero.** Ante la duda, elige lo que haga la web más rápida, clara y accesible en el móvil.
4. **Sin dependencias nuevas sin permiso.** El pipeline usa solo la librería estándar de Python. El frontend es HTML, CSS y JS vanilla (módulos ES), sin bundler ni npm. La única excepción aprobada es **Leaflet**, copiado en `site/vendor/`.
5. **Nada de terceros en tiempo de ejecución:** sin CDNs, Google Fonts, analítica con cookies ni cookies. Solo hay tres excepciones, y las tres están en la CSP (`site/index.html`):
   - las teselas de OpenStreetMap;
   - las imágenes de los eventos de KulturKlik, solo desde `https://opendata.euskadi.eus`;
   - el recuento de visitas en `https://zenbat.agendabotxera.eus/count` (subdominio nuestro que apunta a GoatCounter), sin script de terceros (`js/stats.js`). Solo envía la vista o la ficha, nunca la búsqueda, los filtros ni la ubicación (SPECS §12, 15-12-2026 y 20-12-2026).
6. **No te hagas pasar por nadie.** No uses el escudo, el logo ni la marca del Ayuntamiento de Bilbao ni del Gobierno Vasco. Cita siempre las dos fuentes con su licencia (KulturKlik, CC BY 4.0; Ayuntamiento, CC BY 3.0 ES) e indica «Web no oficial».
7. **Sé respetuoso con los servicios externos.** Pide cada feed o página una sola vez por ejecución. Con Nominatim, como máximo 1 petición por segundo y siempre con caché. Usa un `User-Agent` con el nombre del proyecto y la URL del repositorio, **nunca datos personales** (ni emails ni nombres). Excepciones: a la API de KulturKlik no se le envía, porque la rechaza (SPECS §12, 13-12-2026), ni a la de Euskalmet, que va por el mismo `api.euskadi.eus`. `tiempo.py` sí lo usa al leer el `tiempo.json` publicado.
8. **No hagas push a `main`, no publiques y no cambies la configuración de GitHub** sin que el usuario lo pida expresamente. No hagas commit de secretos.

## Si no eres Claude Code

`CLAUDE.md` está escrito para Claude Code, pero estos apartados **se aplican a cualquier agente**:
«Antes de empezar» (rama desde `main` actualizado, identidad de git del repositorio, nunca la
global), «Flujo de git» (nombres de rama, commits en castellano, nada de `site/data/` en las ramas,
PR sin fusionar, conflictos de §12 y `VERSION`), «Verificación estándar», «Textos y decisiones» y
«Comunicación» (responder en castellano e informar en cuatro puntos). Léelo antes del primer encargo.

## Colaboradores

El repositorio tiene colaboradores con rol Write. Con más de una persona:

- **Todo entra por un PR**, desde una rama del propio repositorio creada desde `main` actualizado (nombres en CLAUDE.md).
- **Aprueba y fusiona DeBilbao.** CODEOWNERS (`* @DeBilbao`) le pide la revisión en cada PR; la aprobación es `gh pr review N --approve` y la fusión, `gh pr merge N --merge --delete-branch`. El ruleset de `main` exige PR, 1 aprobación de Code Owners y los tests en verde. Sus excepciones son DeBilbao y el actor «Deploy keys», para la deploy key con escritura de la Raspberry Pi, que debe ser la única (SPECS §4.6).
- **Dos PR que suben `VERSION` y `?v=`:** el que se fusiona en segundo lugar pone su rama al día con `main` (merge, no rebase), sube `VERSION` y todos los `?v=` con `subir_version.py --a <mayor que los dos>` y pasa `test_versions.py`. Los conflictos de SPECS §12 se resuelven igual: se conservan las filas de los dos lados.
- **Los agentes de los colaboradores siguen las mismas reglas:** no fusionan, no hacen push a `main` y no cambian la configuración de GitHub (regla 8). Cada persona hace commit con su propia identidad noreply de GitHub, nunca con un email personal.

## Reglas de datos aprendidas

Están documentadas en SPECS §3 y §12. Estas son las que más fácil se rompen:

- **Fechas de KulturKlik:** llegan como `AAAA-MM-DDT00:00:00Z`. Se lee la parte `AAAA-MM-DD` como **fecha local, sin convertir de zona**.
- **Coordenadas de KulturKlik:** `municipalityLatitude/Longitude` son las **del municipio**. **Nunca** se usan como ubicación de un evento.
- **Fechas del XML municipal:** se toman **siempre del feed ES**. El EU tiene ids distintos y fechas a veces corruptas.
- **JSON municipal:** nunca se usa sin validarlo contra el XML, porque arrastra la descripción del evento anterior. Solo sirve para recuperar formato.
- **Lugar deducido** (`lugar_deducido`): a un evento de KulturKlik sin lugar se le asigna el de `lugares.json` que nombren su título o su descripción, **solo si nombran exactamente uno**.
  - Nunca se eligen los lugares con `"deducir": false`: el Ayuntamiento y El Arenal.
  - Nunca se deduce en festivales, desfiles, recorridos, kalejiras ni rutas, porque su texto nombra sitios de paso. Excepción: la «Ruta de los Belenes», donde cada entrada es un solo belén.
- **«Varios lugares»** (`varios_lugares`): solo en eventos **sin lugar ni dirección**, y en estos casos:
  - los de categoría festival;
  - los desfiles, recorridos y kalejiras;
  - los programas municipales (categoría `programas` del XML).
  - los de KulturKlik con «programa», «egitaraua», «temporada», «denboraldia» o «Expodistrito» en cualquier posición del título, si el texto no nombra exactamente un lugar conocido.
- **Lugar de GeoBilbao:** a un evento corto de KulturKlik que sigue sin lugar se le da el espacio, el centroide y, a veces, la hora del permiso de la capa Eventos de GeoBilbao, solo con mismo día, hora compatible y dos palabras del título en común. Un espacio → lugar deducido; espacios distintos en días distintos → «Varios lugares»; a la vez → sin ubicación (SPECS §4.5). **De la capa no se publica nunca nada más:** ni el solicitante (puede ser una persona), ni el expediente, ni el nombre del permiso.
- **Correcciones a mano** (`data/correcciones.json`): por id exacto de evento, van antes que todo y mandan sobre alias, deducción y GeoBilbao. `lugar` es un id de `lugares.json`, o `null` para quitar un lugar equivocado. Solo con el lugar comprobado por una persona en otra fuente, anotada en `fuente`. La lista `con_ninos` (`true` o `false`, booleano obligatorio) manda sobre la regla de «Con niños». La lista `destacado` solo admite `false` y quita un falso positivo de «Destacado hoy». Las caducadas salen en el log y se borran a mano (SPECS §4.5).
- **«Con niños»** (`con_ninos`, SPECS §3.7): marca aparte booleana en cada evento, que se combina con las categorías como «Gratis», no una categoría nueva. Se marca por categoría `infantiles`, marcas del título, frases explícitas o franjas de edad (tope 12 años) en la descripción, o programas de `data/con_ninos.json`; **nunca** si el título es `premio`, `concurso`, `sariak` o `lehiaketa`, ni con corrección `con_ninos: false`. **Mejor no marcar que marcar mal:** no se usan «a partir de N años», «en familia», «todos los públicos», «infantil» suelto ni «mago/magia».
- **«Destacado hoy»** (`data/destacados.json`, `pipeline/featured.py`, SPECS §3.8): las grandes citas se destacan **solo el mismo día**, nunca antes, y **solo si ya vienen en las fuentes: nunca se crea un evento**. Título ES o EU por palabras completas, ventana `MM-DD` sin año, un solo evento por cita y día (programa > más días > título más corto > id menor); ni permanentes, ni aplazados ni cancelados. `destacado: false` en `data/correcciones.json` quita un falso positivo. **Mejor no destacar que destacar mal.**
- **Cola de lugares** (`pipeline/tools/cola_lugares.py`): solo incidencias cuyo autor tiene un id de `AUTHOR_IDS` (33664199, DeBilbao; **por id numérico, nunca por login**) y `author_association` OWNER; la etiqueta solo filtra la consulta. **Nunca se leen los comentarios**, solo el cuerpo, que es texto no fiable: se parsea en Python y nunca pasa por la shell. Las ajenas no se tocan (solo su número en el registro). Como mucho 10 por pasada. Sin token. De Google y Apple solo el punto (el pin `!3d!4d`, nunca el centro `@` si hay pin) y el nombre como pista; nada más. El QID, solo de la etiqueta `wikidata` de OSM o de un enlace de Wikidata o Wikipedia que pegue DeBilbao, **nunca por búsqueda de nombre**. El número del portal, solo si es de la misma calle y está a ≤ 25 m. Para editar o quitar, el lugar se reconoce por su objeto de OSM o a ≤ 25 m con el mismo tipo; con dos candidatos, se queda abierta. Los del RDF no se quitan y solo cambian frase, web y fotos. **Fotos:** solo adjuntos de GitHub (`fotos_propias.py`), sin token, y siempre sin metadatos (`strip_metadata`, sin GPS) antes de publicarlas; CC BY 4.0, «Agenda Botxera». Lo que no se resuelve se queda abierto y se reintenta (SPECS §4.4, §12).
- **Mejor sin ubicación que en el sitio equivocado.** Las coordenadas que se añadan a `lugares.json` deben estar verificadas (en OSM o en GeoBilbao) o confirmadas por el usuario, y anotadas con su origen.
- **Estado:** «(APLAZADO)» y «(CANCELADO)», y sus formas en euskera, se quitan del título y pasan al campo `estado`. Las entradas agotadas («AGOTADAS», «SOLD OUT», «AGORTUTA»…) también, pero solo si la marca va sola: «(viernes AGOTADAS)» es un pase de varios y no marca el evento.
- **El tiempo (Euskalmet):**
  - **La clave nunca** en la web, en el repositorio, en un log, en un PR ni en el chat. Vive en los secretos del entorno `github-pages` (`EUSKALMET_CLAVE_PRIVADA`, `EUSKALMET_HUELLA`) y, en el Mac, en `~/.config/agenda-botxera/`. Un agente no lee ni imprime esos ficheros: las órdenes que los usan las lanza DeBilbao. `*.pem` está en `.gitignore`. Ni la clave ni la huella salen en `tiempo.json` ni en el log (test).
  - **Nunca tumba la publicación:** si falla, se queda el `tiempo.json` publicado (o ninguno), con `::warning::` y código 0.
  - El texto de la previsión, solo el de Euskalmet; **nunca traducido a máquina**. El cielo sale del nombre en castellano del símbolo; uno desconocido es `desconocido`, con aviso.
  - El «ahora» es la previsión de la hora en curso: las lecturas de hoy de la estación de Deusto (C039) dan 404 (SPECS §2.5, §8).
- **Respaldo:**
  - Si falla KulturKlik (o la agenda no se puede generar por otro motivo), «Publicar» vuelve a publicar la agenda de la web con sus fichas (`--respaldo`). Si tampoco puede leerla, el job falla y Pages sigue con el despliegue anterior: **nunca se despliega una web sin agenda**.
  - Si la Raspberry Pi no sube el XML municipal, «Publicar» usa los ficheros de `data/ayuntamiento/` mientras `descarga.json` tenga 7 días o menos; después, solo KulturKlik. `fecha_ayuntamiento` es el día de la descarga.
  - En el equipo que descarga, si el XML ES no se descarga o trae 0 eventos, no se toca `data/ayuntamiento/`; si falla el XML EU o un JSON, se borra el anterior, para no emparejar ficheros de días distintos.

## Acceso a las fuentes

| Fuente | Desde el Mac | Desde GitHub Actions |
|---|---|---|
| XML y JSON de `www.bilbao.eus` | Sí: `descargar_ayuntamiento.py` los sube en bruto a `data/ayuntamiento/`. Desde diciembre de 2026 lo hace la Raspberry Pi de casa, con el mismo script | **No**: 403 en todo el dominio, con cualquier User-Agent (cortafuegos del Ayuntamiento, 10-12-2026) |
| API de KulturKlik (`api.euskadi.eus`) e imágenes (`opendata.euskadi.eus`) | Sí. Sin nuestro User-Agent: con él, la API responde 404 desde el 13-12-2026 | **Sí**, y es desde donde se usa: una paginación por ejecución de «Publicar» (HTTP 200 comprobado el 11-12-2026). La agenda no la descarga el Mac desde la fase 10 |
| GeoBilbao WFS (`www.geobilbao.eus`) | Sí | **No desde el 19-12-2026**: 403 en el job `prueba` (el 13-12-2026 daba 200; desde el Mac, 200 el mismo día). Sin ella, los eventos que ubicaría (4 el 19-12-2026) se quedan sin ubicación, con aviso. «Publicar» intenta descargar la capa Eventos (`OyS_UsoEspacioPublico`) en cada ejecución; las demás capas se consultan a mano desde el Mac para curar `lugares.json` |
| API meteorológica de Euskalmet (`api.euskadi.eus/euskalmet/…`) | Sí (las capturas de las fixtures se hicieron desde el Mac; DeBilbao lanza las órdenes que usan la clave) | **Sí**, y es desde donde se usa: 403 `NULL_JWT_BEARER` sin token, comprobado el 16-12-2026 con el job `prueba`. Una vez falló la conexión por tiempo y la repetición fue bien. Sin User-Agent propio. Como mucho 8 peticiones por pasada |
| Nominatim | Sí, solo en la cola de lugares: como máximo 30 peticiones por pasada y su propia caché, `data/osmcache.json`, que no se versiona. `build_data.py` sin `--offline`, a mano: con `data/geocache.json` y como máximo 30 | No se usa: «Publicar» genera la agenda con `--offline` (solo `lugares.json` y `data/geocache.json`) |
| API de GitHub (incidencias abiertas con la etiqueta `lugar-nuevo`) | Sí: una petición por pasada, sin token (repositorio público) | No se usa |
| Adjuntos de las incidencias (`github.com/user-attachments/assets/…`) | Sí, sin token: redirigen al almacén S3 de GitHub (`github-production-user-asset-6210df.s3.amazonaws.com`, URL firmada de 5 minutos; comprobado el 15-12-2026). Solo se siguen 3 redirecciones a ese host o a `*.githubusercontent.com`; 3 fotos y 15 MB por lugar | No se usa |
| Enlaces cortos de Google Maps (`maps.app.goo.gl`) y Apple Maps (`maps.apple`) | Sí: solo se lee la cabecera `Location`, nunca la página. Google da una redirección HTTP a la URL con el pin; Apple, a una página sin coordenadas (15-12-2026) | No se usa |

Como el XML municipal solo se puede descargar desde fuera de la nube, **la Raspberry Pi lo descarga y lo sube en bruto** (antes, el Mac); todo lo demás de la agenda se descarga en GitHub Actions.

## Actualización de los datos

- **La agenda la genera «Publicar» en GitHub Actions**, en cada ejecución: con cron programado cada hora (minuto 20 UTC; GitHub puede retrasarlo varias horas) y en cada push a `main`. `site/data/` (agenda, fichas y tiempo) **no se versiona**.
- **La Raspberry Pi solo aporta el XML municipal.** Una Raspberry Pi 4 con Debian 13 (arm64, Python 3.13). `scripts/programar-linux.sh` instala el servicio y el temporizador de systemd de usuario `agenda-botxera`, que ejecutan `scripts/actualizar.sh --sin-cola` a estas horas de **Europe/Madrid**, con `Persistent=true`:
  - **7:30 y 10:30**, sin forzar. La segunda es un reintento: no hace nada si `data/ayuntamiento/descarga.json` ya es de hoy.
  - **13:30**, con `--forzar`, para recoger lo que el Ayuntamiento añade por la mañana.
  - Registro en journald (`journalctl --user -u agenda-botxera.service`). Si falla, una orden de aviso opcional (`/usr/local/bin/avisar "mensaje" "título"` por defecto, si existe), que no cambia el resultado. Necesita linger. Push con una **deploy key con escritura**, que es excepción del ruleset «Proteger main» (SPECS §4.6).
- **El Mac solo procesa la cola de lugares** (usa `sips`): `scripts/programar-macos.sh --solo-cola` deja el LaunchAgent de la cola y quita el de la agenda. Sin opciones, instala los dos, como antes.
- **Dos equipos publican en `main`.** Si el push se rechaza, `actualizar.sh` hace `git pull --rebase` y reintenta una vez; con conflicto, aborta el rebase y falla. Un commit sin subir se sube en la pasada siguiente; si choca y solo toca datos de la tarea, se aparta en `refs/agenda-botxera/sin-subir/` y se vuelve a generar.
- **Clon dedicado** en `~/Servicios/agenda-botxera` en cada equipo, en `main` y con la identidad de git local. **No se trabaja en él.**
- **Registro** del Mac en `~/Library/Logs/agenda-botxera.log`, recortado a 5000 líneas. El de la generación de la agenda está en el resumen de cada ejecución de «Publicar».
- **Alerta:** el workflow «Comprobar datos publicados» (`.github/workflows/salud.yml`) lee el `agenda.json` publicado en `https://agendabotxera.eus/` hacia las 11:17 y las 15:17 (una hora más tarde en verano) y falla si `fecha_feed` no es de hoy o si `generado` tiene más de 6 horas (margen por los retrasos de 4 a 6 horas del cron de GitHub). Que `fecha_ayuntamiento` no sea de hoy (la Raspberry Pi no ha subido el XML) es solo un aviso. GitHub avisa del fallo por email (SPECS §4.6).
- **Cola de lugares:** un segundo LaunchAgent, `io.github.debilbao.agenda-botxera.cola`, lanza `actualizar.sh --solo-cola` cada hora en punto de 8:00 a 23:00. Con la cola vacía, una petición a la API de GitHub y una línea en el registro. `scripts/procesar-cola.command` la lanza a mano. Nunca corren dos pasadas a la vez (bloqueo en `.git/agenda-botxera.lock`): la de la cola sale y la de la agenda espera hasta 20 minutos.
- **Opciones:** `programar-linux.sh` y `programar-macos.sh` tienen `--probar` (lanza ahora la de la agenda y enseña el registro) y `--quitar`. `actualizar.sh --sin-cola` no procesa la cola (combinable con `--forzar`). `actualizar.sh --simular` descarga en una copia temporal y enseña qué subiría, sin pull, cola, commit ni push.
- `actualizar.sh` pasa los tests, descarga los cuatro ficheros municipales a `data/ayuntamiento/` (`pipeline/tools/descargar_ayuntamiento.py`), procesa la cola de lugares (salvo con `--sin-cola`), hace commit de `data/ayuntamiento/` y, si hay lugares nuevos, de `data/imprescindibles.json` y `site/planes/` (con `Closes #N` por incidencia), y hace push a `main`. Ese push dispara «Publicar».

## Stack y estructura

- **Pipeline:** Python ≥ 3.11 (en Actions, 3.12), solo librería estándar: `urllib`, `xml.etree`, `html.parser`, `json`, `zoneinfo`, `unittest`.
- **Frontend:** `site/`, que se sirve tal cual, sin paso de build.
- La estructura de carpetas está en SPECS §4.1. Respétala.

## Comandos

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

# Generar los datos con las fuentes reales (una petición por feed o página; con moderación)
python3 pipeline/build_data.py --out /tmp/agenda-prueba/agenda.json --offline

# Como «Publicar»: con los ficheros municipales que ha subido la Raspberry Pi y el respaldo de lo publicado
python3 pipeline/build_data.py --ayuntamiento data/ayuntamiento --offline \
  --out /tmp/agenda-prueba/agenda.json --respaldo https://agendabotxera.eus/data/agenda.json

# Descargar el XML municipal en bruto (lo hace actualizar.sh en la Raspberry Pi; solo funciona fuera de la nube)
python3 pipeline/tools/descargar_ayuntamiento.py --dir /tmp/agenda-prueba/ayuntamiento

# Volver a importar el Anillo Verde (a mano y rara vez; después, subir VERSION con subir_version.py en site/sw.js)
python3 pipeline/tools/importar_anillo_verde.py

# Volver a importar los Imprescindibles tras cambiar data/imprescindibles.json (después, subir VERSION con subir_version.py)
python3 pipeline/tools/importar_imprescindibles.py
# … y además las fichas ampliadas (texto de Wikipedia, foto de Commons; unas 160 peticiones a Wikimedia, ~2 min)
python3 pipeline/tools/importar_imprescindibles.py --wikimedia
# … o solo las de unos lugares (sin tocar las demás fichas)
python3 pipeline/tools/importar_imprescindibles.py --wikimedia --solo mugi,cork

# Subir VERSION y todos los ?v= (--simular para ver antes; --comprobar para revisar)
python3 pipeline/tools/subir_version.py --nota "qué cambia"

# Cola de lugares (normalmente la procesa el Mac cada hora; docs/cola-lugares.md)
python3 pipeline/tools/cola_lugares.py --pendientes /tmp/cola.json   # solo mira la cola
python3 pipeline/tools/cola_lugares.py                               # la procesa (escribe; sin commit)
scripts/actualizar.sh --solo-cola                                    # la procesa y publica

# Volver a importar los Destacados de «Planes» tras cambiar data/destacados.json (después, subir VERSION con subir_version.py)
python3 pipeline/tools/importar_destacados.py
# … y además las fotos de Commons de las citas con QID confirmado por DeBilbao (solo la foto; desde el Mac)
python3 pipeline/tools/importar_destacados.py --wikimedia

# Editar data/imprescindibles.json con un formulario (http://127.0.0.1:8765/; guarda e importa)
python3 pipeline/tools/editar_imprescindibles.py   # --rdf FICHERO para no descargar el RDF

# Subir el XML municipal a mano (normalmente lo hace la Raspberry Pi; «Publicar» genera la agenda)
scripts/actualizar.sh            # no hace nada si ya se descargó hoy; --forzar para repetir
scripts/actualizar.sh --sin-cola --forzar  # como la Raspberry Pi a las 13:30: sin la cola de lugares
scripts/actualizar.sh --simular  # descarga en una copia temporal y enseña qué subiría

# El tiempo a partir de las fixtures (sin red ni clave)
python3 pipeline/tiempo.py --respuestas pipeline/tests/fixtures/euskalmet \
  --ahora 2026-12-16T13:20 --out /tmp/agenda-prueba/tiempo.json

# Servir la web en local (site/data/ no se versiona: genera antes la agenda con --out site/data/agenda.json)
python3 -m http.server 8000 -d site   # → http://localhost:8000
```

## Convenciones de código

- **Identificadores** en inglés en el código. **Claves del JSON de datos** en castellano, tal como se definen en SPECS §4.4, sin cambiarlas. Comentarios en castellano, breves y solo cuando aporten algo.
- **Textos de la interfaz:** solo en `site/i18n/es.json`, `eu.json`, `en.json` y `fr.json`, nunca escritos en el código. Cada clave nueva va en **todos** los diccionarios, con la misma forma y las mismas variables `{…}`. Los textos nuevos en euskera, inglés y francés sin validar se escriben como `{ "texto": "…", "_revisar": true }` hasta que una persona los revise; las listas de días y meses no admiten la marca. Los contenidos de los datos se marcan con su `lang` si su idioma no coincide con el de la interfaz (SPECS §5.6).
- **JS:**
  - Módulos ES pequeños (`state.js`, `filters.js`, `render.js`, `map.js`, `detail.js`, `i18n.js`, `ics.js`…), sin globals.
  - `textContent` por defecto. `innerHTML` solo para `descripcion_html`, que ya llega saneado.
  - No pases `null` a `Element.append`, porque lo escribe como texto.
  - A `Element.append` y parecidos (`prepend`, `before`, `after`, `replaceChildren`) solo se les pasan nodos; los textos, con `append()` de `dom.js` o `document.createTextNode`. Una extensión de Safari puede sustituir esos métodos y fallar con textos sueltos.
- **Service worker:** al cambiar la lista de ficheros o el comportamiento de la caché, sube `VERSION` en `site/sw.js` con `python3 pipeline/tools/subir_version.py`.
- **URL versionadas:** todas las URL de JS, CSS y JSON de la app llevan `?v=<número de VERSION>` (`VERSION = 'v19'` → `?v=19`): `index.html`, cada `import` de `site/js/`, `i18n.js`, `planes.js`, Leaflet en `map.js` y `SHELL`. Los datos (`data/`) no se versionan. Para subirla, usa `python3 pipeline/tools/subir_version.py --nota "…"`; no los edites a mano. `test_versions.py` lo vigila.
- **`site/js/boot.js`:** script clásico que enseña un aviso si la app no arranca. Es la única excepción a la regla de i18n: sus textos van en el propio fichero, en castellano, euskera, inglés y francés.
- **CSS:** mobile-first, custom properties para los colores de las categorías y los temas claro y oscuro, unidades relativas y `:focus-visible`.
- **Fechas:** se calculan siempre en la zona **Europe/Madrid**, tanto en el pipeline como en el cliente, salvo las de KulturKlik, que se leen sin convertir.
- **Python:** funciones puras en `normalize.py` y `match.py`, fáciles de testear, con type hints.

## Antes de dar una tarea por terminada

1. `python3 -m unittest discover -s pipeline/tests` pasa sin errores.
2. Si se ha tocado el pipeline, regenera los datos a partir de las fixtures en una carpeta aparte y comprueba que cumplen el modelo de SPECS §4.4.
3. Si se ha tocado la web, revísala como indica CLAUDE.md: 390, 1024 o 1280 y 1500 px; ES y EU; claro y oscuro; teclado; consola limpia.
4. Informa de lo que funciona, de lo que falla y de lo que no se ha podido comprobar, **sin maquillar los resultados**.

## Qué no hacer

- No añadas frameworks (React, Vue…), bundlers ni dependencias de npm.
- No guardes histórico de eventos pasados: está fuera de alcance (SPECS §1).
- No uses Netlify ni otros servicios de pago.
- No inventes datos: ni precios, ni imágenes, ni coordenadas sin verificar. Si falta un dato, la interfaz lo dice o lo omite.
- No ignores los fallos de los tests ni desactives salvaguardas para que algo «funcione».
