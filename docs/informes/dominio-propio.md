# Dominio propio: agendabotxera.eus

**Fecha:** 15-12-2026. **Estado:** en curso.

- **Hecho el 15-12-2026:** M0 a M2 (sin sitio de usuario, dominio verificado en la cuenta, DNS creado), M3 (PR #38, el puente, fusionado) y M5 (dominio puesto en Pages, «DNS check successful»). **No se esperaron las 2-4 semanas de M4** porque la web aún no tenía usuarios (decisión de DeBilbao).
- **Pendiente:** el certificado HTTPS de GitHub y «Enforce HTTPS» (M5.3 y M5.4), el resto de M6 y M7 a M9. Las URL nuevas van en el PR de la parte 2, «Publica la web en agendabotxera.eus», que solo se fusiona con el certificado emitido y «Enforce HTTPS» marcado.

## 1. Qué cambia

La web pasa de `https://debilbao.github.io/agenda-botxera/` a `https://agendabotxera.eus/`, en la raíz del dominio. Se espera que la dirección vieja redirija a la nueva con un 301 de GitHub Pages; se comprueba en M6, porque la documentación de GitHub no lo dice expresamente.

Se hace en **dos PR separados por 2-4 semanas**:

| Parte | Rama | Cuándo se fusiona | Qué hace |
|---|---|---|---|
| 1 | `fix/puente-dominio` | Ya, antes de tocar GitHub Pages | Puente para mudar a quien ya usa la web, y este informe |
| 2 | `fase-9-dominio-propio` | Después de M6, con el dominio ya en HTTPS | URL absolutas nuevas, `robots.txt`, `sitemap.xml`, alerta de datos caducados y documentación |

## 2. Por qué la web funciona en la raíz sin cambios

- **No hay build** ni `base` ni `publicPath`: «Publicar» sube `site/` tal cual.
- **Todas las rutas son relativas:** CSS, JS, fuentes, iconos, datos, `import`, `fetch`, i18n, planes y los `url(` del CSS (ninguno empieza por `/`).
- **Manifest:** `start_url` y `scope` son `./`, y los iconos son relativos.
- **Service worker:** se registra como `sw.js`, con `SHELL` relativa, y la navegación usa `new URL('index.html', self.registration.scope)`. Su ámbito pasa solo de `/agenda-botxera/` a `/`.
- **Enlaces internos, historial y enlaces para compartir** se construyen con `location.origin` y `location.pathname`.
- **`.ics`:** el `URL` es la ficha oficial del evento y el `UID` es `…@agenda-bilbao`. Ninguno depende del dominio. **El `UID` no se cambia**: duplicaría los eventos ya añadidos a calendarios.
- **`boot.js` y la CSP** usan `location.origin` y `'self'`, que pasan a ser el dominio nuevo.
- **El User-Agent del pipeline y de `wikimedia.py`, y la tarea del Mac,** apuntan al repositorio, que no cambia.

## 3. Qué depende del dominio (parte 2)

| Fichero | Qué tiene hoy | Cambio |
|---|---|---|
| `site/index.html` | `hreflang` es, eu y x-default, `og:url` y `og:image`, con `debilbao.github.io/agenda-botxera/`, y el comentario de encima | `https://agendabotxera.eus/…` |
| `pipeline/health.py` | `PAGES_URL` | `https://agendabotxera.eus/data/agenda.json` |
| `.github/workflows/salud.yml` | `default:` de `inputs.url` | Igual que arriba |
| `pipeline/tests/test_health.py` | La expresión regular de la URL | Dominio nuevo |
| `scripts/actualizar.sh` | `SITE_URL` | `https://agendabotxera.eus/` |
| `README.md` | Enlace de la web y de la captura, «Dominio propio (opcional)», paso 4 de la guía | Dominio nuevo y sección reescrita |
| `AGENTS.md` | URL de Pages | Dominio nuevo |
| `SPECS.md` | §2, §4.6, §7, §8 y §12 | Dominio nuevo y decisiones |

Se crean `site/robots.txt` y `site/sitemap.xml`, que en `debilbao.github.io/agenda-botxera/` no servían, porque un `robots.txt` solo vale en la raíz del dominio. **No se añade `canonical`**: la misma página sirve `?lang=es` y `?lang=eu`, y un `canonical` único le diría a los buscadores que ignoren la versión en euskera. Esa función ya la cumplen los `hreflang`.

## 4. El problema del service worker y cómo lo resuelve el puente

Hoy, quien ha visitado la web tiene un service worker en `debilbao.github.io/agenda-botxera/` que sirve la app desde la caché. Cuando Pages redirija al dominio propio:

- El navegador intenta actualizar `sw.js`, recibe la redirección y **descarta la actualización**. El service worker viejo seguiría sirviendo la app de su caché, sin fin.
- El `localStorage`, con el idioma y el tema, se queda en el origen viejo: el nuevo empieza vacío.
- Quien tiene la app en la pantalla de inicio sigue abriendo la dirección vieja.

El **puente** (`checkMoved()` en `site/js/app.js`) se publica **antes** del cambio. Corre al terminar de cargar la página, antes de registrar el service worker:

1. Si la página ya está en `https://agendabotxera.eus`, no hace nada.
2. **Sonda:** `fetch('./?mudanza=<marca>', { redirect: 'manual', cache: 'no-store' })`. `sw.js` deja pasar `?mudanza` a la red. **Solo una redirección (`opaqueredirect`) cuenta como mudanza.** Un 200 o un 404 no, porque el 404 puede ser un fallo pasajero de Pages. Si no hay conexión, tampoco.
3. **Comprobación del destino:** `fetch('https://agendabotxera.eus/manifest.webmanifest?mudanza=<marca>', { mode: 'no-cors', cache: 'no-store' })`. Si falla por DNS o por el certificado HTTPS, todavía no se muda a nadie, y se vuelve a intentar en la siguiente visita. La CSP permite esa petición: `connect-src 'self' https://agendabotxera.eus`.
4. **Destino:** la misma ruta sin `/agenda-botxera`, con los mismos parámetros y el mismo `#`, más estos:
   - `lang`, el guardado, si la URL no lo trae;
   - `tema`, el guardado (`light` o `dark`);
   - `desde=github`;
   - `app=1` si se abrió como app instalada (`display-mode: standalone` o `navigator.standalone`).
5. **Desmontar:** da de baja el service worker de este origen y borra sus cachés `agenda-*`. **El `localStorage` no se borra**: si hubiera que volver atrás, la persona recupera ahí su idioma y su tema.
6. `location.replace(destino)`.

Todo va dentro de `try/catch`: un fallo del puente no rompe la app.

**Llegada al dominio nuevo.** Es el mismo código:

- `theme-init.js` guarda y aplica `tema` si no hay tema guardado, antes de pintar, para que no parpadee.
- `lang` lo guarda `loadLang()`, como siempre.
- `app.js` enseña un aviso con `role="status"` y el botón «Entendido», que también se cierra con Escape. Con `app=1` dice «La app se ha mudado a agendabotxera.eus. Si la tenías en la pantalla de inicio, bórrala y vuelve a añadirla desde aquí.»; sin él, «Nueva dirección: agendabotxera.eus. Actualiza tus marcadores.».
- `desde`, `tema` y `app` desaparecen de la URL con la primera escritura del estado (`writeState`), porque no son parte de él. `lang`, `vista` y el `#` se conservan.

**Coste mientras no hay mudanza:** una petición más por visita, sin caché, a `./?mudanza=…`. Es `index.html`, unos 12 KB sin comprimir. En el dominio nuevo no hay sonda.

## 5. Pasos manuales (DeBilbao, en este orden)

Todo se hace **lejos de las horas de la tarea del Mac** (7:30, 10:30 y 13:30) y de las comprobaciones (11:17 y 15:17). Lo mejor es **por la noche, a partir de las 22:00**, con tiempo para esperar. Los comandos se ejecutan en el Terminal del Mac, que trae `dig` y `curl`.

### Antes de nada (no afecta a la web)

**M0. Comprobar que no hay un sitio de usuario.** Si existiera el repositorio `DeBilbao/DeBilbao.github.io` con un dominio propio, ese dominio se aplicaría a todos los proyectos. `curl -sI https://debilbao.github.io/ | head -1` debería dar `404`.

**M1. Verificar el dominio en la cuenta de GitHub.** Así nadie más puede usarlo en su Pages.
1. GitHub → foto de perfil → **Settings** → **Pages** (en «Code, planning, and automation») → **Add a domain** → `agendabotxera.eus`.
2. GitHub da un registro **TXT**, con nombre `_github-pages-challenge-DeBilbao` y un valor. Créalo en el panel DNS del registrador.
3. Cuando `dig +short TXT _github-pages-challenge-DeBilbao.agendabotxera.eus` devuelva el valor, pulsa **Verify**.

**M2. Registros DNS**, con TTL corto (300 s o el mínimo) para poder corregir rápido:

| Tipo | Nombre | Valor |
|---|---|---|
| A | `@` | `185.199.108.153` |
| A | `@` | `185.199.109.153` |
| A | `@` | `185.199.110.153` |
| A | `@` | `185.199.111.153` |
| AAAA | `@` | `2606:50c0:8000::153` |
| AAAA | `@` | `2606:50c0:8001::153` |
| AAAA | `@` | `2606:50c0:8002::153` |
| AAAA | `@` | `2606:50c0:8003::153` |
| CNAME | `www` | `debilbao.github.io` |

- Antes, borra cualquier registro A, AAAA o CNAME de `@` o `www` que haya puesto el registrador, como una página de aparcamiento. **Nunca** pongas un comodín `*`.
- Si el registrador ofrece ALIAS o ANAME, no hace falta: valen los A y AAAA.
- GitHub pide añadir el dominio en Pages antes que el DNS, para que nadie más lo use. Con el dominio **ya verificado (M1)** ese riesgo no existe, y este orden evita que la web se caiga mientras el DNS se propaga.
- Comprueba que `dig +short agendabotxera.eus A`, `dig +short agendabotxera.eus AAAA` y `dig +short www.agendabotxera.eus` dan esos valores. Hasta M5, `agendabotxera.eus` da un 404 de GitHub: es normal.

### Puente

**M3. Fusionar el PR del puente** y esperar a que «Publicar» salga en verde (`gh run list --limit 3`). Recarga dos veces la web vieja en el Mac y en el iPhone (en el iPhone, cierra y reabre la pestaña o la app), para tener ya el puente.

**M4. Esperar 2-4 semanas**, para que quien usa la web la abra al menos una vez y reciba el puente.

### El cambio (una noche)

**M5. Poner el dominio en Pages.**
1. Repositorio **DeBilbao/agenda-botxera** → **Settings** → **Pages** → **Custom domain** → `agendabotxera.eus` → **Save**. Como se publica con GitHub Actions, **no hace falta un fichero `CNAME`** en el repositorio: GitHub lo ignora.
2. Espera a que diga «DNS check successful».
3. GitHub emite el certificado HTTPS (Let's Encrypt). Suele tardar minutos; GitHub dice que **hasta 24 h**. Mientras tanto, el puente **no muda a nadie**, porque el destino no responde por HTTPS, y quien abra la app instalada sigue con su copia en caché.
4. Cuando se pueda, marca **Enforce HTTPS**.

**M6. Comprobar:**

```bash
curl -sI https://agendabotxera.eus/ | head -1                      # 200
curl -sI https://www.agendabotxera.eus/ | grep -i '^location'       # → https://agendabotxera.eus/
curl -sI https://debilbao.github.io/agenda-botxera/ | grep -iE '^(HTTP|location)'   # 301 → https://agendabotxera.eus/
curl -sI 'https://debilbao.github.io/agenda-botxera/?lang=eu' | grep -i '^location' # conserva ?lang=eu
curl -s https://agendabotxera.eus/data/agenda.json | head -c 200
```

Después, en el navegador, abre la **dirección vieja** en Safari del Mac y en el iPhone. Tiene que acabar en `agendabotxera.eus`, con el mismo idioma y tema, y con el aviso de mudanza.

- **Si `debilbao.github.io/agenda-botxera/` no redirige** (da 200 o 404), para y avisa antes de seguir. El puente no hará nada y habrá que buscar otra salida.

**Ya comprobado (15-12-2026):** `https://debilbao.github.io/agenda-botxera/` responde con un **301** y conserva la consulta (`?lang=eu`). Mientras no hay certificado, la redirección va a `http://agendabotxera.eus/`; cuando se marque «Enforce HTTPS», irá a `https://`. En ese rato el puente no muda a nadie, porque su comprobación del destino va por `https://`.

**M7. Fusionar el PR de la parte 2**, que se prepara después de M6, y esperar a «Publicar». Luego, **Actions → Comprobar datos publicados → Run workflow**, sin URL, y comprobar que sale en verde.

**M8. App en el iPhone o el iPad:** borra el icono viejo de la pantalla de inicio y vuelve a añadirlo desde `https://agendabotxera.eus/` (Compartir → Añadir a pantalla de inicio). Quien la tuviera instalada lo verá en el aviso de mudanza.

**M9. Después:** cambia la URL en la descripción del repositorio («About» → Website) y en los sitios donde se haya compartido. Sube el TTL del DNS a 3600 s cuando todo lleve una semana bien.

## 6. Vuelta atrás y riesgos

**Antes de M5**, con solo el puente publicado, no hay nada que deshacer: el puente no hace nada mientras github.io sirva la web. Si diera problemas, se revierte con `git revert -m 1 <merge>` en una rama `fix/…` y un PR.

**Durante o después de M5** (el certificado no llega en 24 h, falla el DNS…):
1. **Settings → Pages → Custom domain → Remove.** En unos minutos, `debilbao.github.io/agenda-botxera/` vuelve a servir la web sin redirección. Es inmediato y no toca el repositorio.
2. El puente deja de mudar a nadie, porque la sonda vuelve a dar 200. Quien ya se mudó y vuelve a la dirección vieja recupera allí su idioma y su tema, y el service worker se vuelve a registrar solo.
3. Si ya se fusionó la parte 2, se revierte con un PR (`git revert -m 1 <merge>`), porque la alerta de `salud.yml` comprobaría un dominio que ya no sirve. Hasta fusionar el revert, que la alerta falle es lo esperado.
4. **Deja la verificación del dominio como está.** Los registros A, AAAA y CNAME se pueden borrar, pero con el dominio verificado nadie más puede usarlo en Pages.
5. Lo que no tiene vuelta atrás fácil: quien instaló la app desde `agendabotxera.eus` la tendrá rota mientras el dominio no sirva. Por eso M8 va al final, con todo comprobado.

**Riesgos que se aceptan:**

- **Quien no abra la web durante las semanas de M4** se queda con la app vieja en caché. Según el navegador, verá los datos al día (si el navegador sigue la redirección para `agenda.json`) o congelados. Se arregla abriendo `agendabotxera.eus` o borrando los datos del sitio.
- **El permiso de ubicación** («Cerca de mí») es por dominio: se vuelve a pedir una vez.
- **La ventana del certificado** en M5: quien entre por primera vez a la dirección vieja en ese rato puede ver un error de certificado. Por eso se hace de noche y se comprueba en M6.
- **La redirección de github.io** al dominio propio no está escrita en la documentación de GitHub. Se comprueba en M6 y, si no ocurre, se para.
- **Mientras el destino no responde**, cada visita a la dirección vieja deja en la consola un error de red del navegador por la comprobación del destino. El código no lo puede evitar, y desaparece cuando el destino responde.

## 7. Cuándo quitar el puente

En **junio de 2027** (SPECS §8), a la vez que las migraciones del cambio de nombre si coincide. Hay que quitar:

- `checkMoved()`, `NEW_ORIGIN`, el aviso y `savedPreference()` en `app.js`;
- `?mudanza` en `sw.js`;
- `tema` en `theme-init.js`;
- `.moved` en el CSS y `#moved-notice` en `index.html`;
- las claves `mudanza.*` de i18n;
- `https://agendabotxera.eus` en `connect-src`;
- `pipeline/tests/test_mudanza.py`.

## Fuentes

- GitHub Docs, «Managing a custom domain for your GitHub Pages site»: <https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site>
- GitHub Docs, «Verifying your custom domain for GitHub Pages»: <https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages>
- GitHub Docs, «About custom domains and GitHub Pages»: <https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/about-custom-domains-and-github-pages>
