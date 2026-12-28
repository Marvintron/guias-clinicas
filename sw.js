/* Copia para usar el buscador sin internet. Primero se pide la versión en línea y se guarda; la copia
   solo se usa si no hay conexión o si el sitio tarda más de 8 segundos. No guarda documentos oficiales
   ni nada de lo que se escribe. */
const COPIA = 'guias-2';
// El índice de palabras va aparte: cada archivo lleva su huella en el nombre, así que una vez guardado no se vuelve a pedir.
const CAJON = 'guias-idx';
const BASE = ['./', 'guias.json', 'contenido.json', 'historial.json', 'fechas.json', 'resumenes.json', 'enlaces.json', 'revisados.json', 'escalas.json',
  'versiones.json', 'sistema.json', 'complementos.json', 'cambios_guias.json', 'internacional.json', 'claves.json', 'comparadas.json', 'herramientas.json', 'antiguas.json', 'idx/_.json', 'idx/ref.json', 'idx/palabras.json', 'manifest.webmanifest', 'icono-192.png', 'letra.woff2'];
// Sin lo que va después del «?», para guardar una sola copia de cada archivo.
const clave = u => { const x = new URL(u, self.registration.scope); return x.origin + x.pathname; };
const guardar = async (u, r) => { if (r.ok && r.type == 'basic') await (await caches.open(COPIA)).put(clave(u), r.clone()); return r; };

self.addEventListener('install', e => e.waitUntil(Promise.allSettled(BASE.map(u => fetch(u, {cache: 'no-cache'}).then(r => guardar(u, r)))).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(l => Promise.all(l.filter(k => k.startsWith('guias-') && k != COPIA && k != CAJON).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method != 'GET' || u.origin != location.origin || !u.href.startsWith(self.registration.scope)) return;
  if (/\/idx\/[\w-]+\.bin$/.test(u.pathname)) {
    return e.respondWith(caches.open(CAJON).then(async c => {
      const hay = await c.match(clave(e.request.url));
      if (hay) return hay;
      const r = await fetch(e.request);
      if (r.ok) await c.put(clave(e.request.url), r.clone());
      return r;
    }));
  }
  const red = fetch(e.request).then(r => guardar(e.request.url, r));
  const copia = () => caches.open(COPIA).then(c => c.match(clave(e.request.url)));
  const tarde = new Promise(s => setTimeout(s, 8000)).then(copia).then(r => r || red);
  e.respondWith(Promise.race([red, tarde]).catch(() => copia().then(r => r || Response.error())));
  e.waitUntil(red.catch(() => {}));
});
