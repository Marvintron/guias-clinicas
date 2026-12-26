/* Revisión diaria del portal del IMSS, que rechaza a GitHub. Se pega en una pestaña de
   https://www.imss.gob.mx/guias_practicaclinica y corre sola, una consulta cada 11 segundos o más.
   Los lunes lee la lista completa (27 páginas) y el menú de categorías; si un lunes no se pudo, la
   lee el primer día que corra con una semana o más desde la última lectura. Los demás días revisa los
   archivos de 12 guías, las que llevan más tiempo sin revisarse, sin descargarlos (HEAD).
   Si el portal rechaza una consulta o la desvía a otra página, se detiene y no vuelve a intentar.
   El avance queda en window.__imss; al final, scripts/aplicar_imss.py guarda el resultado. */
(() => {
  if (window.__imss && window.__imss.fin === '') return 'ya está corriendo';
  const R = window.__imss = {fin: '', paso: '', n: 0, ok: {}, mal: [], add: {}, mod: {}, del: [], secs: null, lista: 0};
  const base = 'https://marvintron.github.io/guias-clinicas/', pdf = 'https://www.imss.gob.mx/sites/all/statics/guiasclinicas/';
  const lista = '/guias_practicaclinica?field_categoria_gs_value=All&page=';
  // El reloj va en un worker: en una pestaña que no está a la vista, Chrome atrasa los de la página.
  const reloj = new Worker(URL.createObjectURL(new Blob(['onmessage = e => setTimeout(() => postMessage(0), e.data)'])));
  const pausa = () => new Promise(r => { reloj.onmessage = r; reloj.postMessage(11000 + Math.random() * 2000); });
  const limpio = s => s.replace(/\s+/g, ' ').trim();
  const pide = async (u, o) => {
    await pausa();
    const r = await fetch(u, {cache: 'no-store', redirect: 'manual', ...o});
    R.n++;
    if (r.ok || r.status == 404 || r.status == 410) return r;
    throw Error(r.type == 'opaqueredirect' ? 'rechazo: desvió la consulta' : 'respondió ' + r.status);
  };
  const leer = f => fetch(base + f + '?t=' + Date.now()).then(r => r.json());
  const leerLista = async antes => {
    const visto = {};
    for (let p = 0, u = 0; p <= u; p++) {
      R.paso = 'lista ' + p;
      const h = await (await pide(lista + p)).text(), d = new DOMParser().parseFromString(h, 'text/html');
      const A = [...d.querySelectorAll('article[id^=node-]')];
      if (!A.length) throw Error('página de lista vacía ' + p);
      if (!p) {
        u = Math.max(...[...h.matchAll(/[?&;]page=(\d+)/g)].map(m => +m[1]));
        R.secs = [...d.querySelector('select[name=field_categoria_gs_value]').options].slice(1).map(o => limpio(o.text));
      }
      for (const a of A) {
        const f = {};
        for (const x of a.querySelectorAll('a[type*=length]')) f[x.getAttribute('href').split('/').pop()] = +x.type.split('length=')[1];
        visto[a.id.slice(5)] = {t: limpio(a.querySelector('h2').textContent), f};
      }
    }
    R.lista = Object.keys(visto).length;
    const cmp = d => JSON.stringify([d.t, Object.entries(d.f).map(([k, v]) => decodeURIComponent(k) + v).sort()]);
    for (const [i, d] of Object.entries(visto)) {
      if (!antes[i]) R.add[i] = d;
      else if (cmp(antes[i]) != cmp(d)) R.mod[i] = d;
    }
    R.del = Object.keys(antes).filter(i => !visto[i]);
  };
  const leerArchivos = async (G, E) => {
    const ult = g => [E.ok[g.id] || '', E.mal[g.id] || ''].sort()[1], dia = Math.floor(Date.now() / 864e5);
    const T = G.filter(g => g.s == 'i').map((g, k) => [ult(g), (k * 7919 + dia) % 523, g]).sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : a[1] - b[1]).slice(0, 12);
    for (const [, , g] of T) {
      R.paso = 'archivos ' + g.id;
      const v = [];
      for (const f of g.f) {
        const r = await pide(pdf + f[1], {method: 'HEAD'});
        v.push(r.ok ? r.headers.get('content-length') || '?' : 0);
      }
      v.every(Boolean) ? R.ok[g.id] = v.join(',') : R.mal.push(g.id);
    }
  };
  // Una vez por semana: el lunes, o en cuanto se pueda si pasó una semana sin leerla.
  const tocaLista = (ultima, hoy = new Date()) => {
    const dias = Math.round((new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) - new Date(ultima + 'T00:00')) / 864e5);
    return !(dias < 7) || hoy.getDay() == 1 && dias > 0;
  };
  (async () => {
    const [G, E, L, H] = await Promise.all(['guias.json', 'enlaces.json', 'listas.json', 'historial.json'].map(leer));
    if (tocaLista(H.fuentes?.i?.d)) await leerLista(L.i.docs);
    else await leerArchivos(G, E);
    R.fin = 'completa';
  })().catch(e => { R.fin = 'detenida: ' + e.message; });
  return 'empezó';
})();
