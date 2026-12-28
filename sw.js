/* Copia para usar el buscador sin internet. Primero se pide la versión en línea y se guarda; la copia
   solo se usa si no hay conexión o si el sitio tarda más de 2.5 segundos; la versión en
   línea se guarda en cuanto llega. No guarda documentos oficiales ni nada de lo que se escribe. */
const COPIA = 'guias-2';
// El índice de palabras va aparte: cada archivo lleva su huella en el nombre, así que una vez guardado no se vuelve a pedir.
const CAJON = 'guias-idx';
const BASE = ['./', 'guias.json', 'contenido.json', 'historial.json', 'fechas.json', 'resumenes.json', 'enlaces.json', 'revisados.json', 'escalas.json',
  'versiones.json', 'sistema.json', 'complementos.json', 'cambios_guias.json', 'internacional.json', 'claves.json', 'comparadas.json', 'herramientas.json', 'antiguas.json', 'idx/_.json', 'idx/ref.json', 'idx/palabras.json', 'manifest.webmanifest', 'icono-192.png', 'letra.woff2'];
// Sin lo que va después del «?», para guardar una sola copia de cada archivo.
const clave = u => { const x = new URL(u, self.registration.scope); return x.origin + x.pathname; };
// Si no se puede guardar, por ejemplo porque ya no hay espacio, de todos modos se usa lo que contestó el sitio.
// Lo que se pide con «?t=» solo sirve para saber si hay una versión más nueva, y no se guarda.
const guardar = async (u, r) => { if (r.ok && r.type == 'basic' && !u.includes('?t=')) try { await (await caches.open(COPIA)).put(clave(u), r.clone()); } catch {} return r; };

// Cada archivo se pide con la versión de la página, y así su copia dice de cuál es.
const instalar = async () => {
  const pide = u => fetch(u, {cache: 'no-cache'}).then(r => guardar(u, r));
  const v = await pide('./').then(r => r.text()).then(t => t.match(/const VERSION='([\d.]+)'/)[1]).catch(() => '');
  await Promise.allSettled(BASE.slice(1).map(u => pide(v ? u + '?v=' + v : u)));
  await self.skipWaiting();
};
self.addEventListener('install', e => e.waitUntil(instalar()));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(l => Promise.all(l.filter(k => k.startsWith('guias-') && k != COPIA && k != CAJON).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method != 'GET' || u.origin != location.origin || !u.href.startsWith(self.registration.scope)) return;
  if (/\/idx\/[\w-]+\.bin$/.test(u.pathname)) {
    return e.respondWith(caches.open(CAJON).then(async c => {
      const hay = await c.match(clave(e.request.url));
      if (hay) return hay;
      const r = await fetch(e.request);
      if (r.ok) await c.put(clave(e.request.url), r.clone()).catch(() => {});
      return r;
    }));
  }
  const red = fetch(e.request).then(r => guardar(e.request.url, r));
  const copia = () => caches.open(COPIA).then(c => c.match(clave(e.request.url)));
  // Si la página pide datos de otra versión, o pregunta si hay una más nueva (?t=), la copia solo sirve si el sitio no contesta.
  const v = u.searchParams.get('v'), sirve = r => r && !u.searchParams.has('t') && (!v || v == new URL(r.url).searchParams.get('v'));
  const tarde = new Promise(s => setTimeout(s, 2500)).then(copia).then(r => sirve(r) ? r : red);
  e.respondWith(Promise.race([red, tarde]).catch(() => copia().then(r => r || Response.error())));
  e.waitUntil(red.catch(() => {}));
});
