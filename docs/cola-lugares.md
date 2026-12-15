# Cola de lugares: apuntar un sitio desde el móvil

Para añadir, cambiar o quitar un bar, un restaurante, un sitio de copas o un Imprescindible de «Planes» sin abrir el editor del Mac, con fotos tuyas si quieres. Decidido con DeBilbao el 15-12-2026 (SPECS §12).

## Cómo funciona

1. Desde el móvil se abre una **incidencia** (issue) de GitHub con el formulario **«Nuevo lugar»**: el enlace de compartir del mapa, la categoría y, si quieres, la web oficial, la Wikipedia y una nota («Por qué ir»).
2. El Mac la procesa en su siguiente pasada: **cada hora en punto, de 8:00 a 23:00**, y también en las pasadas de la agenda (7:30, 10:30 y 13:30). Para no esperar, doble clic en `scripts/procesar-cola.command` (abajo).
3. La pasada saca el punto del enlace y completa el lugar con OpenStreetMap (dirección con el número del portal si se puede, web, horario, teléfono, cocina, terraza y accesibilidad) y, si hay elemento de Wikidata, con Wikipedia y Commons (como los Imprescindibles). Las fotos adjuntas se descargan, se giran, se reducen y se publican sin metadatos. Hace commit y push a `main`, con `Closes #N` en el mensaje: **GitHub cierra la incidencia** al llegar el commit.
4. «Publicar» saca la web en un par de minutos. El lugar sale sin subir `VERSION`: `planes/imprescindibles.json` se pide a la red primero.

Si algo falla (enlace raro, fuera de Bilbao, sin red), la incidencia **se queda abierta**, el motivo sale en el registro (`~/Library/Logs/agenda-botxera.log`) y se reintenta en la pasada siguiente. Para descartarla, ciérrala a mano.

**Solo cuentan las incidencias de DeBilbao.** El repositorio es público y cualquiera puede usar el formulario, así que:

- Cuenta el **autor de la incidencia por su id numérico** (33664199, fijado en `AUTHOR_IDS` de `pipeline/tools/cola_lugares.py`), no por el login, que se puede cambiar y otra persona lo puede ocupar; y además tiene que ser **OWNER** del repositorio (`author_association`).
- La etiqueta `lugar-nuevo` no da confianza (el formulario se la pone a cualquiera): solo sirve para pedir la cola.
- **Nunca se leen los comentarios**, sean de quien sean: solo el cuerpo de la incidencia. Para corregir algo, edita el cuerpo.
- Las incidencias ajenas **no se tocan** (ni se cierran ni se comentan): solo salen en el registro con su número. Ciérralas a mano si quieres.
- Como mucho, **10 lugares por pasada**, los más antiguos primero; el resto espera a la siguiente y el registro lo dice.
- Sin token: la cola está en este repositorio público y se lee sin credenciales.

## Añadir, cambiar o quitar

El desplegable **«Qué hacer»** del formulario tiene dos opciones:

- **Añadir o actualizar** (la de siempre). Si el lugar ya está, se cambia; si no, se añade (y entonces hace falta la categoría). «Ya está» quiere decir:
  1. que es el mismo objeto de OpenStreetMap, o, si no,
  2. que hay uno del mismo tipo (Comer y beber o Imprescindible) a **25 m** como mucho. Un lugar de la cola con otro objeto de OSM es otro sitio, aunque esté pegado (dos bares vecinos).

  Si hay más de uno, la incidencia **se queda abierta** con el motivo. Al cambiar, **solo cambia lo que rellenes** (frase, frase en euskera, web, categoría, fotos, nombre en el título); lo que dejes vacío no se borra. El identificador no cambia, así que los enlaces `#/plan/<id>` siguen valiendo.
- **Quitar.** Pega el enlace del lugar. Se borran la entrada, sus fotos y su ficha. Solo los lugares que entraron por la cola: los 40 Imprescindibles del Ayuntamiento no se quitan por aquí (la incidencia se queda abierta con el motivo).

En los **Imprescindibles del Ayuntamiento** solo se pueden cambiar la frase, la web y las fotos; el nombre, el punto y la categoría, no (si los cambias, el registro dice que se ignoran).

## Fotos

- Adjúntalas en el campo **«Fotos»** del formulario (como mucho **3**; 15 MB cada una). **Fotos tuyas, sin personas reconocibles.**
- Se publican con licencia **CC BY 4.0**, autor «Agenda Botxera», con el enlace a la licencia debajo de la foto.
- En el Mac, cada foto se descarga de GitHub sin token (solo adjuntos de GitHub: `github.com/user-attachments/…`; ninguna otra URL), se gira según su orientación, se reduce a 1280 px y se pasa a JPEG con `sips`, y se le quitan **todos los metadatos** (EXIF con el **GPS**, XMP, IPTC, comentarios). Vale JPEG, PNG o HEIC.
- Si una foto falla, se descarta esa y el lugar sigue (el registro lo dice).
- Al cambiar un lugar, las fotos nuevas **sustituyen** a las de antes (las viejas se borran).
- En la ficha, la primera foto va grande y las demás, en una fila que se desliza. Si el lugar tiene foto de Commons, manda la tuya.

## Qué enlaces valen

| Enlace | ¿Vale? |
|---|---|
| Google Maps: «Compartir» → `https://maps.app.goo.gl/…` | **Sí.** Se toma el pin del lugar (`!3d…!4d…`), no el centro del mapa. |
| Google Maps en el navegador: `https://www.google.com/maps/place/…` | Sí. |
| OpenStreetMap: `https://www.openstreetmap.org/node/…` o con `?mlat=…&mlon=…` | Sí. |
| Apple Maps: `https://maps.apple/p/…` | **No.** Sin navegador, Apple redirige a una página sin coordenadas (comprobado el 15-12-2026). Comparte desde Google Maps u OSM. |
| Apple Maps con `coordinate=` en la URL (copiada del navegador) | Sí. |

De Google y de Apple solo se toman **el punto y, como pista, el nombre**: ni fotos, ni reseñas, ni horarios, ni textos. El nombre que se ve es el del **título de la incidencia** («Lugar: Mugi»); si lo dejas en «Lugar:», el de OSM o el del enlace.

## El enlace que abre el formulario relleno

```
https://github.com/DeBilbao/agenda-botxera/issues/new?template=nuevo-lugar.yml&enlace=<ENLACE>
```

`<ENLACE>` va codificado como URL. También se puede rellenar `categoria` (`Bar`, `Restaurante`, `Copas`, `Museo`, `Iglesia` o `Arquitectura`) y `title` (`Lugar: Mugi`). Hace falta tener la sesión de GitHub abierta en el navegador del móvil (o la app de GitHub).

## Atajo del iPhone en la hoja de «Compartir»

Con la app **Atajos**:

1. **+** → nombre: «Lugar para Agenda Botxera».
2. Pulsa el icono **ⓘ** (detalles) y activa **Mostrar en la hoja de compartir**. En «Tipos de la hoja de compartir», deja solo **URL** y **Texto**.
3. Añade la acción **Obtener URL de la entrada** (Get URLs from Input), con «Entrada del atajo».
4. Añade **Codificar URL** (URL Encode) con el resultado anterior.
5. Añade **Texto** con: `https://github.com/DeBilbao/agenda-botxera/issues/new?template=nuevo-lugar.yml&enlace=` seguido de la variable «Texto codificado» (el resultado del paso 4).
6. Añade **Abrir URL** con ese texto.

Para usarlo: en Google Maps, abre el sitio → **Compartir** → «Lugar para Agenda Botxera». Se abre el formulario con el enlace puesto: elige la categoría, escribe el nombre en el título y, si quieres, la nota → **Create**.

## Procesar la cola ya, desde el Mac

`scripts/procesar-cola.command` lanza `scripts/actualizar.sh --solo-cola`, enseña el final del registro y espera a que pulses Intro. Úsalo **desde el clon de la tarea**, `~/Servicios/agenda-botxera` (es el que tiene la identidad de git y el push sin contraseña):

- **En el Finder:** `~/Servicios/agenda-botxera/scripts/` → doble clic en `procesar-cola.command`. La primera vez, macOS puede pedir permiso: clic derecho → **Abrir**.
- **En el Dock:** arrastra `procesar-cola.command` a la parte derecha del Dock (junto a la papelera).
- **Desde una sesión remota** (Compartir pantalla o SSH): `~/Servicios/agenda-botxera/scripts/procesar-cola.command`.

Si ya hay una pasada en marcha, sale sin hacer nada.

## La primera carga

Los 7 lugares iniciales de «Comer y beber» (Mugi, Cork, Epelde, Gatz, Taberna Basaras, Bilbao Berria y Residence) entran por la cola, como prueba de punta a punta, una vez fusionado el PR: abre una incidencia por lugar con su enlace de Google Maps (están en `pipeline/tests/fixtures/enlaces-mapas.json`).

También se puede cargar una lista sin incidencias, desde el clon de la tarea:

```bash
python3 pipeline/tools/cola_lugares.py --desde-fichero lugares.json
```

con `lugares.json` así: `[{"enlace": "https://maps.app.goo.gl/…", "categoria": "bar", "titulo": "Mugi", "nota": "…"}]`. Después, commit y push a mano.
