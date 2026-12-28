"""Prueba cómo carga la página en un teléfono: que nada salte, que los datos se pidan pronto y que con mala señal
se use la copia guardada, sin mezclar datos de otra versión.
Uso: python3 pruebas/probar_carga.py [carpeta de la página]. Necesita playwright y Chrome."""
import http.server, os, sys, threading, time
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright

SITIO = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = {'html': 'text/html; charset=utf-8', 'json': 'application/json', 'js': 'text/javascript', 'png': 'image/png', 'woff2': 'font/woff2'}
TELEFONO = dict(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
SALTOS = """window.saltos=0;new PerformanceObserver(l=>{for(const e of l.getEntries())if(!e.hadRecentInput)saltos+=e.value})
.observe({type:'layout-shift',buffered:true})"""


class Sitio:
    """Sirve la carpeta. `espera(archivo)` corre antes de contestar. Con `hasta`, la segunda mitad del HTML no sale
    hasta que se pide ese archivo, y `a_tiempo` dice si se pidió. `cambios` cambia lo que contesta un archivo."""

    def __init__(self, espera=lambda f: None, hasta=None):
        self.espera, self.hasta, self.pedidos, self.pedido = espera, hasta, [], threading.Event()
        self.a_tiempo, self.cambios = False, {}
        sitio = self

        class M(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_GET(self):
                f = self.path.split('?')[0].lstrip('/') or 'index.html'
                sitio.pedidos.append(self.path)
                if f == sitio.hasta:
                    sitio.pedido.set()
                sitio.espera(f)
                ruta = os.path.join(SITIO, f)
                cuerpo = open(ruta, 'rb').read() if os.path.isfile(ruta) else b''
                cuerpo = sitio.cambios.get(f, cuerpo)
                self.send_response(200 if cuerpo else 404)
                self.send_header('Content-Type', TIPOS.get(f.rsplit('.', 1)[-1], 'application/octet-stream'))
                self.send_header('Content-Length', str(len(cuerpo)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                try:
                    if sitio.hasta and f == 'index.html':
                        self.wfile.write(cuerpo[:len(cuerpo) // 2])
                        self.wfile.flush()
                        sitio.a_tiempo = sitio.pedido.wait(4)
                        cuerpo = cuerpo[len(cuerpo) // 2:]
                    self.wfile.write(cuerpo)
                except OSError:
                    pass

        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), M)
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.url = f'http://localhost:{s.server_address[1]}/'


def nada_salta(nav, hash_, listo, ancho=390):
    s = Sitio(espera=lambda f: time.sleep(.6) if f.endswith(('.json', '.woff2')) else None)
    pag = nav.new_context(**{**TELEFONO, 'viewport': {'width': ancho, 'height': 740}}, service_workers='block').new_page()
    pag.add_init_script(SALTOS)
    pag.goto(s.url + hash_)
    pag.locator(listo).first.wait_for()
    pag.wait_for_timeout(1500)
    n = pag.evaluate('saltos')
    return n < .1, f'salto de {n:.2f}, debe ser menor de 0.10'


def datos_pronto(nav, hash_, archivo):
    s = Sitio(hasta=archivo)
    pag = nav.new_context(**TELEFONO, service_workers='block').new_page()
    pag.goto(s.url + hash_)
    pag.locator('#main article, .g').first.wait_for()
    pag.wait_for_timeout(500)
    veces = sum(p.startswith(f'/{archivo}?v=') for p in s.pedidos)
    return s.a_tiempo and veces == 1, f'{archivo} {"se pidió" if s.a_tiempo else "no se pidió"} antes de terminar el HTML, veces: {veces}'


def guardada(nav, s, visitas=2):
    c = nav.new_context(**TELEFONO)
    pag = c.new_page()
    pag.goto(s.url)
    pag.evaluate('navigator.serviceWorker.ready.then(()=>1)')
    pag.locator('.g').first.wait_for()
    pag.wait_for_load_state('networkidle')
    for _ in range(visitas):  # desde la segunda visita ya pasa por sw.js
        pag.reload()
        pag.locator('.g').first.wait_for()
        pag.wait_for_load_state('networkidle')
    return c


def mala_senal(nav):
    s = Sitio()
    c = guardada(nav, s)
    s.espera = lambda f: time.sleep(25)
    pag, a = c.new_page(), time.time()
    pag.goto(s.url, wait_until='commit')
    pag.locator('.g').first.wait_for(timeout=40000)
    t = time.time() - a
    return t < 8, f'la lista guardada tardó {t:.1f} s, debe salir en menos de 8'


def sin_mezclar(nav, visitas):
    """Una página nueva que recibe los datos despacio espera los suyos en vez de usar los de la versión anterior."""
    s = Sitio()
    pag = guardada(nav, s, visitas).pages[0]
    pag.wait_for_timeout(1500)  # que termine de guardar
    s.espera = lambda f: time.sleep(5)
    a = time.time()
    pag.evaluate("fetch('guias.json?v=999.1').then(r=>r.text()).then(t=>t.length)")
    t = time.time() - a
    return t > 4.5, f'contestó en {t:.1f} s: {"esperó los datos nuevos" if t > 4.5 else "usó datos de otra versión"}'


def sin_espacio(nav):
    """Si el aparato ya no tiene espacio para guardar, se usa lo que contestó el sitio, no la copia vieja."""
    s = Sitio()
    c = guardada(nav, s)
    pag = c.new_page()
    pag.goto(s.url)
    pag.wait_for_load_state('networkidle')
    c.new_cdp_session(pag).send('Storage.overrideQuotaForOrigin', {'origin': s.url.rstrip('/'), 'quotaSize': 1})
    s.cambios['guias.json'] = b'["nuevo"]' + b' ' * 200000
    t = pag.evaluate("fetch('guias.json?v=999.2').then(r=>r.text()).then(t=>t.slice(0,9))")
    return t == '["nuevo"]', 'usó lo nuevo' if t == '["nuevo"]' else 'usó la copia vieja'


PRUEBAS = {
    'nada salta al abrir la lista': lambda n: nada_salta(n, '', '.g'),
    'nada salta en un teléfono angosto': lambda n: nada_salta(n, '', '.g', 360),
    'nada salta al abrir una guía compartida': lambda n: nada_salta(n, '#guia-3014', '#main article, #main .g'),
    'nada salta con un enlace que no existe': lambda n: nada_salta(n, '#basura', '.g'),
    'los datos se piden sin esperar al HTML completo': lambda n: datos_pronto(n, '', 'guias.json'),
    'una guía compartida pide su resumen igual de pronto': lambda n: datos_pronto(n, '#guia-3014', 'resumenes.json'),
    'con mala señal sale la copia guardada': mala_senal,
    'no se mezclan datos de otra versión': lambda n: sin_mezclar(n, 2),
    'tampoco tras una sola visita': lambda n: sin_mezclar(n, 0),
    'sin espacio en el aparato se usa lo nuevo': sin_espacio,
}


def correr(nombre):
    with sync_playwright() as p:
        nav = p.chromium.launch(channel='chrome', args=['--no-sandbox'])
        bien, detalle = PRUEBAS[nombre](nav)
        nav.close()
    print('bien ' if bien else 'FALLA', nombre, '|', detalle, flush=True)
    return bien


if __name__ == '__main__':
    with ProcessPoolExecutor(3) as grupo:
        sys.exit(not all(list(grupo.map(correr, PRUEBAS))))
