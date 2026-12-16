// Aviso de arranque fallido. Script clásico, en <head> y sin defer: así escucha desde antes de
// que se pidan los módulos. Con módulos ES, un solo fichero que no carga (o una copia vieja que no
// exporta lo que se le pide) impide que se ejecute nada y la web se queda en el esqueleto, en
// silencio. Si a los 8 s app.js no ha marcado <html data-ready="1">, o si app.js avisa con el evento
// «agenda:boot-error», se cambia el esqueleto de #list por un aviso con los errores recogidos.
// Los textos van aquí, en los cuatro idiomas de la interfaz, porque los diccionarios (i18n/*.json)
// pueden ser justo lo que no ha cargado (SPECS §12, 13-12-2026). El euskera, el inglés y el francés
// están pendientes de revisión.
(function () {
  var LANGS = ['es', 'eu', 'en', 'fr'];
  var TEXTS = {
    es: { title: 'La agenda no ha podido arrancar en este navegador.', retry: 'Reintentar', failed: 'No ha cargado: ' },
    // Pendiente de revisión (_revisar).
    eu: { title: 'Agenda ezin izan da abiarazi nabigatzaile honetan.', retry: 'Saiatu berriro', failed: 'Ez da kargatu: ' },
    en: { title: 'The agenda could not start in this browser.', retry: 'Try again', failed: 'Failed to load: ' },
    fr: { title: 'L’agenda n’a pas pu démarrer dans ce navigateur.', retry: 'Réessayer', failed: 'Échec du chargement\u00a0: ' },
  };
  var MAX = 5;
  var errors = [];
  var shown = false;

  // Como detectLang de i18n.js: ?lang=, después localStorage y después las preferencias del navegador.
  function lang() {
    var match = /[?&]lang=(es|eu|en|fr)\b/.exec(location.search);
    if (match) return match[1];
    try {
      var saved = localStorage.getItem('agenda-botxera:lang');
      if (LANGS.indexOf(saved) !== -1) return saved;
    } catch (e) { /* localStorage bloqueado */ }
    var prefs = navigator.languages || [navigator.language || ''];
    for (var i = 0; i < prefs.length; i++) if (String(prefs[i]).toLowerCase().indexOf('eu') === 0) return 'eu';
    for (var j = 0; j < prefs.length; j++) {
      var primary = String(prefs[j]).toLowerCase().split(/[-_]/)[0];
      if (LANGS.indexOf(primary) !== -1) return primary;
    }
    return 'es';
  }

  function shortUrl(url) {
    return String(url || '').replace(location.origin, '').replace(/^.*\/(?=[^/]*\/[^/]*$)/, '');
  }

  function add(text) {
    if (text && errors.indexOf(text) === -1) errors.push(text);
  }

  // Fase de captura: recoge también los errores de los <script> y <link> que no cargan, que no
  // llegan a window en burbuja.
  window.addEventListener('error', function (event) {
    var target = event.target;
    if (target && target !== window && (target.src || target.href)) {
      add(TEXTS[lang()].failed + shortUrl(target.src || target.href));
      return;
    }
    var where = event.filename ? ' (' + shortUrl(event.filename) + (event.lineno ? ':' + event.lineno : '') + ')' : '';
    add(String(event.message || event.error || 'Error') + where);
  }, true);

  window.addEventListener('unhandledrejection', function (event) {
    var reason = event.reason;
    add(String(reason && reason.message ? reason.message : reason));
  });

  // Ficheros de la app que han respondido con error (si el navegador da responseStatus).
  function failedResources() {
    if (!window.performance || !performance.getEntriesByType) return;
    var entries = performance.getEntriesByType('resource');
    for (var i = 0; i < entries.length; i++) {
      var status = entries[i].responseStatus;
      if (status >= 400 && entries[i].name.indexOf(location.origin) === 0) {
        add(TEXTS[lang()].failed + shortUrl(entries[i].name) + ' (' + status + ')');
      }
    }
  }

  function show() {
    if (shown) return;
    var list = document.getElementById('list');
    if (!list) return;
    shown = true;
    failedResources();
    var texts = TEXTS[lang()];
    var box = document.createElement('div');
    box.className = 'empty empty--error boot-error';
    box.setAttribute('role', 'alert');
    var title = document.createElement('p');
    title.textContent = texts.title;
    box.appendChild(title);
    if (errors.length) {
      var items = document.createElement('ul');
      items.className = 'boot-error__list';
      for (var i = 0; i < Math.min(errors.length, MAX); i++) {
        var item = document.createElement('li');
        var code = document.createElement('code');
        code.textContent = errors[i];
        item.appendChild(code);
        items.appendChild(item);
      }
      box.appendChild(items);
    }
    var button = document.createElement('button');
    button.className = 'button';
    button.type = 'button';
    button.textContent = texts.retry;
    button.addEventListener('click', function () { location.reload(); });
    box.appendChild(button);
    while (list.firstChild) list.removeChild(list.firstChild);
    list.removeAttribute('aria-busy');
    list.appendChild(box);
  }

  // app.js avisa al fallar init(): se muestra en el momento, sin esperar.
  window.addEventListener('agenda:boot-error', function (event) {
    var error = event.detail;
    add(String(error && error.message ? error.message : error));
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', show);
    else show();
  });

  setTimeout(function () {
    if (document.documentElement.dataset.ready !== '1') show();
  }, 8000);
})();
