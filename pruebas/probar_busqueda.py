"""Prueba el buscador con búsquedas reales, en computadora y en celular.
Uso: python3 pruebas/probar_busqueda.py [carpeta de la página]. Necesita playwright y Chrome."""
import functools, http.server, os, re, sys, threading, unicodedata
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))
SITIO = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(AQUI)
TITULOS = {'nombre', 'siglas', 'comun', 'error', 'acento', 'clave'}


def plano(t):
    return ''.join(c for c in unicodedata.normalize('NFD', t.lower()) if not unicodedata.combining(c))


def casos():
    for linea in open(os.path.join(AQUI, 'busquedas.txt'), encoding='utf-8'):
        if linea.strip() and not linea.startswith('#'):
            tipo, busqueda, esperado = linea.rstrip('\n').split('|', 2)
            yield tipo, busqueda, esperado


def servir():
    manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITIO)
    manejador.func.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), manejador)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


def buscar(pag, texto):
    pag.fill('#q', texto)
    pag.wait_for_timeout(250)
    # Sin wait_for_function: la página prohíbe convertir texto en código, y esa espera lo necesita.
    pag.locator('#main:not(:has-text("Buscando dentro"))').wait_for(timeout=15000)
    return {
        'titulos': [plano(t) for t in pag.locator('.g h3').all_inner_texts()],
        'escalas': ' '.join(pag.locator('.enc').all_inner_texts()),
        'aviso': plano(' '.join(pag.locator('.nota').all_inner_texts())),
        'dentro': [plano(t) for t in pag.locator('.den li b').all_inner_texts()],
        'materiales': [plano(t) for t in pag.locator('.mat li b').all_inner_texts()],
        'antiguas': plano(' '.join(pag.locator('.nota, .vj').all_inner_texts())),
        'ancho': pag.evaluate('document.documentElement.scrollWidth - innerWidth'),
    }


def revisar(tipo, esperado, r):
    if tipo in TITULOS:
        return any(re.search(esperado, t) for t in r['titulos'][:5])
    if tipo == 'escala':
        return bool(re.search(esperado, r['escalas']))
    if tipo == 'aviso':  # el catálogo anterior tenía una guía que ya no está, o es el nombre de una fuente
        return bool(re.search(esperado, r['aviso']))
    if tipo == 'material':  # documento al que lleva un código QR
        return any(re.search(esperado, t) for t in r['materiales'])
    if tipo == 'antigua':  # guía del catálogo anterior, aunque haya otra vigente del tema
        return bool(re.search(esperado, r['antiguas']))
    if tipo == 'dentro':
        return any(re.search(esperado, t) for t in r['dentro'] + r['titulos'])
    return not (r['titulos'] or r['dentro'] or r['escalas'])


def probar(nombre, ancho, alto, lista):
    fallas, errores = [], []
    with sync_playwright() as p:
        nav = p.chromium.launch(channel='chrome', args=['--no-sandbox'])
        pag = nav.new_context(viewport={'width': ancho, 'height': alto}).new_page()
        pag.on('pageerror', lambda e: errores.append(str(e)))
        pag.goto(f'http://127.0.0.1:{servir()}/')
        pag.wait_for_selector('.g')
        for tipo, busqueda, esperado in lista:
            r = buscar(pag, busqueda)
            if not revisar(tipo, esperado, r):
                fallas.append(f"{nombre} | {tipo} | {busqueda} | salió: {r['titulos'][:3] or r['dentro'][:3]} {r['escalas']}")
            if r['ancho'] > 0:
                fallas.append(f'{nombre} | {busqueda} | la página se sale {r["ancho"]} px')
    return fallas + [f'{nombre} | error de la página: {e}' for e in errores]


def main():
    lista = list(casos())
    partes = [(n, w, h, lista[k::4]) for n, w, h in (('computadora', 1366, 768), ('celular', 375, 740)) for k in range(4)]
    with ProcessPoolExecutor(8) as grupo:
        fallas = sum(grupo.map(probar, *zip(*partes)), [])
    total = 2 * len(lista)
    print(f'{total - len(fallas)} de {total} búsquedas correctas')
    print('\n'.join(fallas))
    return 1 if fallas else 0


if __name__ == '__main__':
    sys.exit(main())
