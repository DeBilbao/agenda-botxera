# Lugares de interés turístico de Bilbao: informe de la fuente

**Fecha:** 13-12-2026. **Encargo:** fase 8, «Imprescindibles» (SPECS §7.3). Este informe no cambia la web ni `data/lugares.json`.

**Fuente:** Ayuntamiento de Bilbao, Open Data. Ficha en datos.gob.es: <https://datos.gob.es/es/catalogo/l01480209-lugares-de-interes-turistico>. Licencia según la ficha: CC BY 3.0 ES (no se ha vuelto a comprobar en esta descarga; el RDF no trae licencia).

**Descarga:** una sola vez, desde el Mac, con el User-Agent del proyecto y una petición por fichero. Los ficheros se guardaron fuera del repositorio y **no se versionan**.

| Fichero | URL | Respuesta |
|---|---|---|
| CSV | `…/od_dataset.jsp?idioma=&formato=csv&dataset=LugaresInteresTuristico` | **302**, sin cuerpo (no se siguió la redirección) |
| CSV ES | `…/od_dataset.jsp?idioma=es&formato=csv&dataset=LugaresInteresTuristico` | 200, `text/html;charset=ISO-8859-1`, **1 byte** (un salto de línea) |
| CSV EU | `…/od_dataset.jsp?idioma=eu&formato=csv&dataset=LugaresInteresTuristico` | 200, `text/html;charset=ISO-8859-1`, **1 byte** (un salto de línea) |
| RDF | `https://www.bilbao.eus/bilbaoopendata/turismo/lugares_interes_turistico.rdf` | 200, `application/rdf+xml`, 89 786 bytes |

(`…` = `https://www.bilbao.eus/aytoonline/jsp`.)

**Conclusión corta:** el **CSV no sirve hoy: llega vacío**. El **RDF sí**: 102 lugares con nombre en castellano y en euskera, dirección, tipo y coordenadas. Pero las coordenadas están en **UTM ED50 con los ejes cambiados de nombre**, y hay que transformarlas. Además, el conjunto está **desactualizado** (hay una «Temporada de ópera 2014-2015»), no trae descripción, enlaces, horarios ni imágenes, y los nombres van en mayúsculas. Sirve como **lista de partida para curar a mano** los Imprescindibles, no como fuente automática.

## 1. Registros, campos, categorías y formato

**El CSV no se ha podido analizar:** las tres variantes de la URL devuelven un cuerpo vacío (arriba). No hay registros, separador ni codificación que medir. La cabecera dice ISO-8859-1.

**RDF:**

- **Formato:** RDF/XML en **UTF-8**, con `xml:base="http://namespace/"`.
- **Contenido:** 220 `rdf:Description`:
  - **102 lugares** (`place/<NOMBRE>_<n>_<n>`);
  - **102 coordenadas** (`coordinates/<NOMBRE>_<n>_<n>`), una por lugar;
  - 16 descripciones del vocabulario (clases y propiedades).
- **Vocabularios:**
  - `geonames:name`, con `xml:lang` `es` y `eu`;
  - `xpb:address`, de la ontología de MORElab (Universidad de Deusto);
  - `rdf:type`;
  - `loc:utmCoordinates`, `loc:northing` y `loc:easting`, del W3C UWA.

**Campos de cada lugar:**

| Campo | Presencia | Notas |
|---|---|---|
| Nombre ES (`geonames:name@es`) | 102/102 | En mayúsculas (101 de 102). 4 con espacios sobrantes (`'BIZKAIA ARETOA '`, `'SEDE DE EDP'`…) |
| Nombre EU (`geonames:name@eu`) | 102/102 | 18 iguales al castellano (nombres propios: «PUPPY», «BILBAO ARENA», «ALHÓNDIGA BILBAO»…) |
| Dirección (`xpb:address`) | 102/102 | Formato del callejero municipal, en mayúsculas y con la vía invertida: «CALLE GUIARD TEOFILO 1», «GRAN VIA LOPEZ DE HARO D. DIEGO 58» |
| Tipo (`rdf:type`) | 102/102 | Uno por lugar, salvo el Museo Marítimo (`Museum` y `Building`) |
| Coordenadas | 102/102 | Ver §2 |
| Descripción, web, teléfono, horario, imagen | **0/102** | No existen en el fichero |

**Categorías (tipo de la ontología `xpb`):**

| Tipo | Lugares | Ejemplos | Qué es en la práctica |
|---|---|---|---|
| `EmblematicBuilding` | 36 | Casa Anduiza, Casa Lezama Leguizamón, Palacio Arana, La Equitativa, Edificio Correos | Edificios singulares |
| `Exhibition` | 25 | Puppy, Mamá, Tulipanes, Lugar de encuentro IV, la grúa Carola, Miguel Unamuno | **Arte público** y esculturas, no exposiciones |
| `Building` | 17 | Biblioteca Deusto, Universidad de Deusto, Alhóndiga Bilbao, Mercado de la Ribera, un hotel, un centro comercial | Edificios de uso público |
| `Museum` | 11 | Guggenheim, Bellas Artes, Museo Vasco, Arqueológico, Diocesano, Taurino | Museos |
| `Religious_Monument` | 9 | Catedral de Santiago, Basílica de Begoña, San Antón, San Nicolás, San Vicente | Iglesias |
| `Classical` | 5 | «MUSIKA-MÚSICA», «365 JAZZ BILBAO», «LA FORZA DEL DESTINO», «TEMPORADA DE ÓPERA 2014-2015», «GABONAK ARTE» | **Eventos pasados**, no lugares |

La ontología declara también `Commerce`, `Dig`, `Flat` y `Hotel`, pero ningún lugar las usa.

## 2. Coordenadas

- **Sistema:** UTM huso 30 N, **datum ED50**, no ETRS89. Se ha comprobado así:
  - Convertidas como si fueran ETRS89, los diez lugares que se cruzan por nombre con `lugares.json` quedan a **223–376 m** de su posición en OSM, todos desplazados en la misma dirección.
  - Convertidas como ED50, con el elipsoide internacional de 1924 y una transformación de tres parámetros a WGS84 (−87, −98, −121 m), quedan a **9–59 m**, salvo Bilbao Arena (162 m).
  - El desfase de unos 230 m es el típico entre ED50 y ETRS89 en el norte de la Península.
- **Ejes cambiados de nombre:** `loc:northing` trae la **X** (503 856–507 094) y `loc:easting`, la **Y** (4 788 591–4 791 059). Hay que leerlas al revés.
- **Cobertura:** 102 de 102 lugares tienen coordenadas, sin ceros y sin referencias rotas.
- **Dentro de Bilbao:** las 102 caen en el municipio (lat 43,248–43,270; lon −2,954 a −2,914). Es el centro: Abando, Casco Viejo, Indautxu, Deusto, Begoña.
- **Conversión sin dependencias:** se puede hacer con la librería estándar, como en el script de este análisis:
  1. UTM inversa con el elipsoide internacional;
  2. paso a cartesianas;
  3. traslación de tres parámetros;
  4. vuelta a geográficas en GRS80.

  La precisión es de unos 10–25 m. La transformación oficial (rejilla NTv2 del IGN) daría precisión métrica, pero exige el fichero de la rejilla.
- **Puntos compartidos:** 8 grupos de lugares comparten exactamente el mismo punto, porque la coordenada es la del **portal de la dirección**, no la del objeto. Los casos más claros:
  - **9 lugares** en el punto del Guggenheim: Puppy, Mamá, Tulipanes, «El gran árbol y el ojo», «Fuente de fuego», «Niebla», «Musika-Música», «Temporada de ópera 2014-2015» y el propio museo;
  - **4** en el del Bellas Artes: Lugar de encuentro IV, Fanal, Musa de Arriaga y el museo;
  - la grúa Carola y el Museo Marítimo.

  Para el arte urbano, la posición no sirve: Puppy, Mamá y los Tulipanes están en sitios distintos alrededor del museo.

## 3. Idiomas, y CSV frente a RDF

- El **RDF es bilingüe**: los 102 lugares tienen nombre ES y EU. La dirección va en un único idioma (castellano y en el formato del callejero).
- **CSV frente a RDF:** no se pueden comparar, porque el CSV llega vacío en las tres variantes. Habrá que repetir la descarga más adelante (una petición) o preguntar a Open Data Bilbao.

## 4. Calidad

- **Duplicados:** no hay nombres repetidos. Sí hay puntos repetidos, que son lugares distintos con la misma dirección (§2).
- **Vacíos:** ninguno en los campos que existen. El problema es lo que falta: descripción, enlace, horario e imagen.
- **Enlaces:** no hay campos de URL. Los `rdf:about` son relativos a `http://namespace/`, no resuelven y no sirven como identificadores estables, porque llevan el nombre y dos números («place/CASA+ANDUIZA_9105_1»).
- **Antigüedad:** está **desactualizado**, aunque la ficha dice actualización trimestral:
  - «TEMPORADA DE ÓPERA 2014-2015»;
  - «ALHÓNDIGA BILBAO», que es Azkuna Zentroa desde 2015;
  - «GOAZ MUSEO, MUSEO NACIONALISMO. Cerrado por obras»;
  - «GABONAK ARTE» y «365 JAZZ BILBAO», que son eventos.
- **Tipos poco fiables:** «Exhibition» es arte público; «Classical» son eventos. Hay que reclasificar a mano.
- **Textos:** mayúsculas, espacios sobrantes y algún nombre poco natural («REPRODUCCIONES ARTÍSTICAS» por el Museo de Reproducciones). Pasarlos a minúsculas automáticamente daría errores («Gran Via Lopez de Haro D. Diego»): conviene escribirlos a mano.

## 5. Cruce con `data/lugares.json`

Se ha cruzado por nombre o alias (normalizados, sin acentos), con las coordenadas del RDF ya pasadas a WGS84 desde ED50. `lugares.json` **no se ha modificado**.

**Coinciden 13 de los 83 lugares de `lugares.json`:**

| `lugares.json` | RDF | Distancia |
|---|---|---|
| `guggenheim` | MUSEO GUGGENHEIM BILBAO | 21 m |
| `bellas-artes` | MUSEO DE BELLAS ARTES | **59 m** |
| `euskal-museoa` | MUSEO VASCO | 26 m |
| `bidebarrieta` | BIDEBARRIETA | 36 m |
| `biblioteca-foral` | BIBLIOTECA FORAL | 27 m |
| `museo-reproducciones` | REPRODUCCIONES ARTÍSTICAS | 10 m |
| `arkeologi-museoa` | MUSEO ARQUEOLÓGICO | 17 m |
| `bilbao-arena` | BILBAO ARENA | **162 m** |
| `museo-diocesano` | MUSEO DIOCESANO ARTE SACRO | 25 m |
| `bizkaia-aretoa` | BIZKAIA ARETOA | 9 m |
| `casa-misericordia` | CASA MISERICORDIA | 39 m |
| `iglesia-encarnacion-atxuri` | IGLESIA DE LA ENCARNACIÓN | 14 m |
| `centro-ibaiondo` (La Bolsa) | LA BOLSA | 5 m |

**Diferencias de más de 50 m:**

- **Bellas Artes (59 m):** el RDF pone el punto en el portal de la plaza del Museo, y `lugares.json`, en el centro del edificio (OSM). Las dos posiciones son razonables.
- **Bilbao Arena (162 m):** el RDF lo sitúa en «CALLE MINA SAN LUIS 10», en la ladera de Miribilla. `lugares.json` usa el polígono de OSM. Habría que revisarlo con GeoBilbao antes de fiarse del RDF.

**Itsasmuseum:** en `lugares.json` coincide con el punto de la grúa Carola y del «MUSEO MARÍTIMO RÍA DE BILBAO» (20 m), pero el nombre no casa: es el mismo museo con su nombre antiguo.

**Falsas coincidencias:** al buscar por cercanía (menos de 40 m) salen pares que **no son el mismo sitio**: el Ayuntamiento junto a «Lucarini y mural de Begoña», el Campos Elíseos junto a «365 Jazz Bilbao», Euskaltzaindia junto a la Plaza Nueva… Por eso el emparejamiento automático por cercanía no sirve.

Los otros 70 lugares de `lugares.json` (salas, centros cívicos, bibliotecas de barrio, teatros…) no están en el RDF, y es lo esperable: son lugares de eventos, no turísticos.

## 6. Propuesta para «Imprescindibles»

1. **Fuente:** el RDF, no el CSV. Se importaría **una vez y a mano**, como el Anillo Verde (`pipeline/tools/`), no en cada ejecución: el fichero apenas cambia y necesita curación.
2. **Selección curada,** de unos 40 lugares:
   - los 11 museos, actualizando nombres (Itsasmuseum, Goaz Museoa si ha reabierto);
   - las 9 iglesias;
   - una selección de los 36 edificios emblemáticos;
   - de los 17 edificios, solo los turísticos: Azkuna Zentroa, Mercado de la Ribera, Universidad de Deusto, Bizkaia Aretoa.

   **Fuera:** los 5 «Classical», que son eventos, y los hoteles, centros comerciales y sedes de empresas.
3. **Arte urbano,** aparte: los 25 «Exhibition» tienen la posición del portal, no la de la obra. Mejor la **capa de arte urbano de GeoBilbao** (prevista en §7.3), si trae la posición de cada obra, usando el RDF solo para los nombres en euskera.
4. **Coordenadas:**
   - **ED50 → WGS84** en el script de importación, con ejes intercambiados;
   - si el lugar ya está en `lugares.json`, se usan las coordenadas de `lugares.json` (OSM o GeoBilbao, verificadas);
   - si no, la convertida desde ED50, marcada con su origen;
   - las que pasen de 50 m frente a OSM se revisan a mano.
5. **Textos:**
   - nombres ES y EU reescritos a mano, sin mayúsculas, y los EU nuevos con `_revisar`;
   - la dirección, en formato legible.

   Como el RDF no tiene descripción, la ficha de un imprescindible sería corta: nombre, tipo, dirección, mapa y «Cómo llegar». Añadir descripciones sería trabajo propio.
6. **Antes de empezar:**
   - **confirmar la licencia** en la ficha de datos.gob.es;
   - repetir la descarga del CSV, por si vuelve a tener datos;
   - preguntar a Open Data Bilbao por la fecha real de la última actualización.

## Ejemplos de registros (RDF)

Valores tal como vienen. La última columna es la conversión ED50 → WGS84 de este análisis.

| `geonames:name@es` | `@eu` | `rdf:type` | `xpb:address` | `loc:northing` / `loc:easting` | WGS84 (lat, lon) |
|---|---|---|---|---|---|
| MUSEO GUGGENHEIM BILBAO | GUGGENHEIM BILBAO MUSEOA | `Museum` | AVENIDA ABANDOIBARRA 2 | 505438.49 / 4790850.17 | 43.26856, −2.93425 |
| CASA ANDUIZA | ANDUIZA ETXEA | `EmblematicBuilding` | CALLE GUIARD TEOFILO 1 | 505175.21 / 4790433.8 | 43.26481, −2.93749 |
| CATEDRAL SANTIAGO | SANTIAGO KATEDRALA | `Religious_Monument` | PLAZUELA SANTIAGO 1 | 506277.93 / 4789613.79 | 43.25742, −2.92392 |
| LUGAR DE ENCUENTRO IV | ELKARGUNE IV | `Exhibition` | PLAZA MUSEO 2 | 505149.01 / 4790560.78 | 43.26595, −2.93782 |
| BILBAO ARENA | BILBAO ARENA | `Building` | CALLE MINA SAN LUIS 10 | 506075.45 / 4789195.31 | 43.25365, −2.92642 |

Fragmento del RDF (un lugar y sus coordenadas):

```xml
<rdf:Description rdf:about="place/CASA+ANDUIZA_9105_1">
  <loc:utmCoordinates rdf:resource="coordinates/CASA+ANDUIZA_9105_1"/>
  <geonames:name xml:lang="es">CASA ANDUIZA</geonames:name>
  <geonames:name xml:lang="eu">ANDUIZA ETXEA</geonames:name>
  <xpb:address>CALLE GUIARD TEOFILO 1</xpb:address>
  <rdf:type rdf:resource="http://www.morelab.deusto.es/ontologies/xpb#EmblematicBuilding"/>
</rdf:Description>
```
