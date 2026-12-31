#!/usr/bin/env python3
"""Incorpora al buscador las guías que detecta la revisión diaria. El procedimiento está en GUIA_NUEVA.md.

  python3 scripts/guia_nueva.py pendientes          qué falta por incorporar
  python3 scripts/guia_nueva.py copias ID           qué archivos hacen falta, para buscarlos primero entre los ya guardados
  python3 scripts/guia_nueva.py traer ID DIR        baja el documento, saca su texto y prepara DIR/ficha.json
  python3 scripts/guia_nueva.py escalas DIR         escalas que menciona y páginas que parecen tener una tabla de puntos
  python3 scripts/guia_nueva.py copia DIR           PDF de una guía del catálogo, que solo existe en línea, para guardarla
  python3 scripts/guia_nueva.py revisar DIR         comprueba DIR/ficha.json sin escribir nada
  python3 scripts/guia_nueva.py incorporar DIR      comprueba y escribe en los datos del buscador

El catálogo nacional y PRONAM se bajan de su sitio oficial. Los PDF del IMSS y de IMSS-Bienestar se
bajan con un navegador y se dejan en DIR/pdf antes de `traer`. Lo que se escribe a mano va en
ficha.json. Un archivo que ya está en DIR no se vuelve a pedir: DIR/pdf es para el documento nuevo y
DIR/antes para el de la guía que se reemplaza, o la versión anterior del mismo. Aquí se comprueba lo que se puede comprobar solo: que cada página y sección citada exista,
que no haya dosis copiadas, y que los renglones y puntos de una escala salgan en su página.
"""
import argparse
import collections
import concurrent.futures
import datetime
import html
import html.parser
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import historial as H
import indice
from claves import claves
from indice import plano, sin_acentos

AGENTE = 'revision-de-enlaces-de-guias/1.0'
PRO = 'https://pronamsalud.csg.gob.mx/'
NAC = 'https://gpc.salud.gob.mx/DDIMBE/'
BIE = 'https://imssbienestar.gob.mx/assets/doc/transparencia/coordinaciones/'
IMSS = 'https://www.imss.gob.mx/sites/all/statics/guiasclinicas/'
BASE = {'p': PRO, 'b': BIE, 'i': IMSS}
PAUSA = 4
SECCIONES = ['Recomendaciones clave', 'Recomendaciones', 'Buena práctica', 'Evidencias']
QUIEN = {'rn', 'ped', 'emb', 'may'}
DOSIS = re.compile(r'\d[\d.,]*\s?(mg|mcg|µg|ug|ml|UI|U/|meq|mmol)\b', re.I)
CIFRA = re.compile(r'\d[\d.,]*\s?(mg|mcg|µg|ug|UI|U/|kcal|g/dl|g/día|mmol|ml\b|mm ?hg|meq|mg/kg|%)', re.I)
RAYA = re.compile(r'[—–→]|->')


class NoSePuede(Exception):
    """Falta algo para seguir. El mensaje dice qué."""


def oracion(t):
    """Los títulos oficiales vienen en mayúsculas."""
    t = re.sub(r'\s+', ' ', html.unescape(t)).strip(' ,.;:')
    return t.capitalize() if t.upper() == t else t


# ---------------------------------------------------------------- qué falta

def pendientes(guias, hist):
    """Guías detectadas que todavía no se incorporan, con lo que hay que hacer en cada una."""
    por_id = {g['id']: g for g in guias}
    todas = {g['id']: g for g in H.con_detectadas(guias, hist)}
    salida = collections.OrderedDict()
    for revision in hist['revisiones']:
        for c in revision['cambios']:
            i = c.get('g') or c.get('e', {}).get('id')
            if not i or i not in todas or c['tipo'] == 'seccion':
                continue
            if c['tipo'] == 'retirada':
                # Ya no está en su lista: el buscador lo avisa solo y no hay documento que leer.
                salida.pop(i, None)
                continue
            g = por_id.get(i)
            if g and g.get('rv', '') >= revision['d']:
                continue
            p = salida.setdefault(i, {'id': i, 'src': todas[i]['s'], 'k': todas[i].get('k', ''), 't': todas[i]['t'], 'desde': revision['d'],
                                      'nueva': g is None, 'que': [], 'sus': [], 'pos': [], 'secs': []})
            p['hasta'] = revision['d']
            p['que'].append(c['tipo'] + (': ' + c['det'] if c.get('det') else ''))
            p['sus'] += [x for x in c.get('sus', []) if x not in p['sus']]
            # Las dudosas y las del mismo tema: hay que leerlas para decidir.
            p['pos'] += [x for x in c.get('pos', []) + c.get('tem', []) if x not in p['pos']]
            p['secs'] += [x for x in c.get('secs', []) if x not in p['secs']]
    return list(salida.values())


def sin_ficha(guias, hist, dias=7):
    """Documentos nuevos de los últimos días que las reglas dejaron fuera del buscador. Se nombran para que alguien decida."""
    desde = (datetime.date.fromisoformat(H.hoy()) - datetime.timedelta(days=dias)).isoformat()
    en = {nombre(f) for g in guias for f in g.get('f', [])}
    return [c for r in hist['revisiones'] if r['d'] >= desde for c in r['cambios']
            if c['tipo'] == 'nueva' and not c.get('g') and not c.get('e') and c['id'] not in en]


# ---------------------------------------------------------------- bajar

def bajar(url, intentos=6, dormir=time.sleep):
    """Bytes de una dirección. Un rechazo detiene todo; una falla de conexión o de certificado se repite."""
    for n in range(intentos):
        dormir(PAUSA)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENTE}), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise NoSePuede(f'{url} respondió {e.code}; no se insiste') from e
        except OSError as e:
            if n == intentos - 1:
                raise NoSePuede(f'{url} no respondió: {getattr(e, "reason", e)}') from e


class Indice(html.parser.HTMLParser):
    """Árbol de secciones de una guía del catálogo: [título, número de sección, subsecciones]."""

    def __init__(self):
        super().__init__()
        self.raiz = [None, None, []]
        self.pila, self.divs, self.boton, self.enlace, self.titulo = [self.raiz], [], None, None, ''

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'div':
            nodo = None
            if re.fullmatch(r'collapse-\d+', a.get('id') or ''):
                nodo = [self.titulo, None, []]
                self.pila[-1][2].append(nodo)
                self.pila.append(nodo)
            self.divs.append(nodo)
        elif tag == 'button' and 'accordion-button' in (a.get('class') or ''):
            self.boton = ''
        elif tag == 'a' and 'link-cargar-seccion' in (a.get('class') or ''):
            self.enlace = [int(a['data-id']), '']

    def handle_data(self, data):
        if self.boton is not None:
            self.boton += data
        if self.enlace:
            self.enlace[1] += data

    def handle_endtag(self, tag):
        if tag == 'button' and self.boton is not None:
            self.titulo, self.boton = re.sub(r'\s+', ' ', self.boton).strip(), None
        elif tag == 'a' and self.enlace:
            self.pila[-1][2].append([re.sub(r'\s+', ' ', self.enlace[1]).strip(), self.enlace[0], []])
            self.enlace = None
        elif tag == 'div' and self.divs and self.divs.pop() is not None:
            self.pila.pop()


TIPO = re.compile(r'(EVIDENCIAS?|RECOMENDACI\w+( CLAVES?)?|PUNTOS DE BUENA PR[AÁ]CTICA)$', re.I)
FIGURA = re.compile(r'DIAGRAM|ALGORIT|FLUJOG|FIGURA|CUADRO|TABLA|MEDICAM|IMAGEN', re.I)
AJENO = re.compile(r'ETD|AGREE|ESCALA(S)? (DE GRADACI|GRADE|NICE|SIGN|SHEKELLE)|B[UÚ]SQUEDA|DIRECTORIO|GLOSARIO|BIBLIO|GRUPO|METODOLOG', re.I)


def estructura(pagina):
    """Preguntas y figuras de una guía del catálogo: (secciones, [(clase, título, número de sección)])."""
    p = Indice()
    p.feed(pagina)
    secs, figs = [], []

    def ver(nodos, ruta):
        hojas = [n for n in nodos if n[1]]
        tipos = [n for n in hojas if TIPO.match(n[0])]
        if tipos and not re.search('METODOLOG|ANEXO', ' '.join(ruta), re.I):
            q = [0] * 4
            for t, i, _ in tipos:
                k = 0 if 'CLAVE' in t.upper() else 1 if t.upper().startswith('REC') else 2 if t.upper().startswith('PUN') else 3
                q[k] = q[k] or i
            sec = oracion(ruta[0]) if ruta else 'Contenido'
            if not secs or secs[-1][0] != sec:
                secs.append([sec, []])
            secs[-1][1].append([oracion(ruta[-1]) if ruta else 'Contenido', *q])
        else:
            for t, i, _ in hojas:
                donde = ' '.join([*ruta, t])
                if FIGURA.search(donde) and not AJENO.search(donde):
                    clase = 'med' if 'MEDICAM' in donde.upper() else 'dia' if re.search('DIAGRAM|ALGORIT|FLUJOG', donde, re.I) else 'cua'
                    figs.append((clase, oracion(t), i))
        for n in nodos:
            if not n[1]:
                ver(n[2], [*ruta, n[0]])
    ver(p.raiz[2], [])
    return secs, figs


def imagenes(seccion):
    """Imágenes de una sección con el letrero que las precede."""
    titulo = re.search(r'<h2>(.*?)</h2>', seccion, re.S)
    letrero, salida = oracion(re.sub(r'<[^>]+>', ' ', titulo[1])) if titulo else '', []
    for m in re.finditer(r"<div class=\"separador\">(.*?)</div>|<img src='~?/?(imagenes/[^']+)'", seccion, re.S):
        if m[2]:
            salida.append((letrero, m[2]))
        else:
            letrero = oracion(re.sub(r'<[^>]+>', ' ', m[1])) or letrero
    return salida


def texto_seccion(h):
    h = re.sub(r'<(?:br|/p|/li|/tr|/div|/h\d)[^>]*>', '\n', h)
    return re.sub(r'\n\s*\n+', '\n', re.sub(r'[ \t\r\xa0]+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h)))).strip()


def leer_imagen(ruta):
    """Texto de una imagen, con tesseract. Sirve para buscar, no para transcribir."""
    from PIL import Image
    im = Image.open(ruta).convert('L')
    k = 2.2 if im.width < 1000 else 1.8
    tmp = str(ruta) + '.png'
    im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS).save(tmp)
    modo = '11' if re.search('alg|diag', str(ruta)) else '6'
    r = subprocess.run(['tesseract', tmp, '-', '-l', 'spa', '--psm', modo], capture_output=True, env={**os.environ, 'OMP_THREAD_LIMIT': '2'})
    os.remove(tmp)
    return r.stdout.decode('utf-8', 'replace')


def traer_catalogo(g, d):
    i = g['id'][1:]
    pagina = d / 'guia.html'
    if not pagina.exists():
        pagina.write_bytes(bajar(NAC + 'DDIMBE/ContenidoGuia?DocumentoID=' + i))
    secs, figs = estructura(pagina.read_text('utf-8'))
    if not secs:
        raise NoSePuede('la guía no trae preguntas con recomendaciones: revisar a mano cómo viene')
    (d / 'sec').mkdir(exist_ok=True)
    (d / 'img').mkdir(exist_ok=True)

    def seccion(n):
        f = d / 'sec' / f'{n}.html'
        if not f.exists():
            f.write_bytes(bajar(f'{NAC}DDIMBE/ObtenerContenidoSeccion?id={n}'))
        return f.read_text('utf-8', 'replace')
    cont = {'sec': [[t, [[*q, ''] for q in qs]] for t, qs in secs]}
    for _, qs in secs:
        for q in qs:
            for n in filter(None, q[1:5]):
                for _, u in imagenes(seccion(n)):
                    f = d / 'img' / u.rsplit('/', 1)[-1]
                    if not f.exists():
                        try:
                            f.write_bytes(bajar(NAC + u))
                        except NoSePuede as e:
                            if ' 404' not in str(e):
                                raise
                            print(f'La página oficial cita una figura que no abre: {u}')
    for clase, t, n in figs:
        ims = imagenes(seccion(n))
        for letrero, u in ims:
            f = d / 'img' / u.rsplit('/', 1)[-1]
            if not f.exists():
                f.write_bytes(bajar(NAC + u))
            cont.setdefault(clase, []).append([letrero or t, u, ''])
        if not ims:
            cont.setdefault(clase, []).append([oracion((re.search(r'<h2>(.*?)</h2>', seccion(n), re.S) or [0, ''])[1]) or t, n, ''])
    return cont


def paginas_catalogo(cont, d):
    """Mismo orden que usa la búsqueda del buscador: por pregunta y luego algoritmos, cuadros y medicamentos."""
    p = []
    sec = lambda n: texto_seccion((d / 'sec' / f'{n}.html').read_text('utf-8', 'replace')) if n else ''

    def leer(f):
        o = f.with_suffix('.txt')
        if not o.exists():
            o.write_text(leer_imagen(f), 'utf-8')
        return o.read_text('utf-8')

    def dibujos(n):
        # Las figuras que van dentro del texto se buscan junto con su sección.
        figuras = [d / 'img' / u.rsplit('/', 1)[-1] for _, u in imagenes((d / 'sec' / f'{n}.html').read_text('utf-8', 'replace'))] if n else []
        return ''.join('\n' + leer(f) for f in figuras if f.exists())
    for _, qs in cont['sec']:
        for q in qs:
            for k in (1, 2, 3, 4):
                p.append(sec(q[k]) + dibujos(q[k]) + (f' {q[0]} {q[5]}' if k == 1 or not any(q[1:k]) else ''))
    for clase in ('dia', 'cua', 'med'):
        for t, u, *x in cont.get(clase, []):
            if isinstance(u, int):
                leido = sec(u)
            else:
                leido = leer(d / 'img' / u.rsplit('/', 1)[-1])
            p.append(f'{t} {" ".join(x)} {leido if clase != "med" else ""}')
    return p


def paginas_pdf(ruta):
    """Texto por página. Las páginas que son una imagen se leen con tesseract."""
    cabeza = ruta.read_bytes()[:5]
    if cabeza != b'%PDF-':
        raise NoSePuede(f'{ruta.name} no es un PDF')
    if b'%%EOF' not in ruta.read_bytes()[-2048:]:
        raise NoSePuede(f'{ruta.name} llegó incompleto: bórralo y bájalo otra vez')
    leido = subprocess.run(['pdftotext', '-layout', str(ruta), '-'], capture_output=True)
    if leido.returncode:
        raise NoSePuede(f'{ruta.name} no se puede leer: ' + leido.stderr.decode('utf-8', 'replace')[:200].strip())
    t = leido.stdout.decode('utf-8', 'replace').split('\f')[:-1]
    # Una página casi sin letras es una imagen: un escaneo, o una hoja con una escala dentro de un PDF normal.
    faltan = [n for n, texto in enumerate(t, 1) if len(re.sub(r'[\W_]+', '', texto)) < 60]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as hilos:
        for n, leido in zip(faltan, hilos.map(lambda n: leer_pagina(ruta, n), faltan)):
            t[n - 1] = max(t[n - 1], leido, key=len)
    return t


def leer_pagina(ruta, n):
    """Texto de una página que es imagen. Se guarda, para seguir donde se quedó si se corta."""
    base = ruta.with_name(f'{ruta.stem}-{n}')
    listo = pathlib.Path(f'{base}.txt')
    if not listo.exists():
        subprocess.run(['pdftoppm', '-r', '150', '-gray', '-png', '-singlefile', '-f', str(n), '-l', str(n), str(ruta), str(base)], check=True)
        r = subprocess.run(['tesseract', f'{base}.png', '-', '-l', 'spa', '--psm', '6'], capture_output=True, env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
        os.remove(f'{base}.png')
        listo.write_text(r.stdout.decode('utf-8', 'replace'), 'utf-8')
    return listo.read_text('utf-8')


def principal(g):
    """Archivo que se lee por dentro: el completo, si hay."""
    return next((k for k, f in enumerate(g['f']) if f[0] == 'GER'), 0)


def al_dia(g, hist):
    """La ficha con lo que cambió en la lista oficial desde la última vez que se leyó el documento."""
    g = {**g, 'f': list(g.get('f', []))}
    for revision in hist['revisiones']:
        for c in revision['cambios']:
            if (c.get('g') or c.get('e', {}).get('id')) == g['id'] and revision['d'] > g.get('rv', ''):
                g.update({k: list(v) if k == 'f' else v for k, v in c.get('n', {}).items()})
                if c.get('f'):
                    g['f'] = [[f[0], c['f'], *f[2:]] if nombre(f) == c['id'] else f for f in g['f']]
                g['f'] += [f for f in [c.get('mas')] if f and f not in g['f']]
    # La página abre el primer archivo: el documento va antes que su infografía.
    g['f'].sort(key=lambda f: f[0] == 'Infografía')
    return g


def nombre(f):
    return urllib.parse.unquote(f[1]).rsplit('/', 1)[-1]


def buscar(i):
    """La guía al día y lo que hay pendiente de ella."""
    guias, hist = H.leer('guias.json'), H.leer('historial.json')
    g = next((g for g in H.con_detectadas(guias, hist) if g['id'] == i), None)
    if not g:
        raise NoSePuede(f'{i} no está entre las guías del buscador ni entre las detectadas')
    p = next((p for p in pendientes(guias, hist) if p['id'] == i), {'sus': [], 'pos': [], 'hasta': H.hoy(), 'nueva': i not in {g['id'] for g in guias}, 'que': []})
    return al_dia(g, hist), p, {x['id']: x for x in guias}


def anteriores(g, p, por_id):
    """Documentos con los que hay que comparar: [(guía, archivo)]. Una guía que cambió en su lugar se compara consigo misma."""
    viejas = [por_id[x] for x in p['sus'] + p['pos'] if x in por_id]
    if not p['nueva']:
        viejas.append(por_id[g['id']])
    return [(v, nombre(v['f'][principal(v)])) for v in viejas if v['s'] != 'n']


def ver_copias(i):
    g, p, por_id = buscar(i)
    print('Primero se busca cada archivo entre las copias guardadas. Solo lo que falte se pide al sitio oficial.')
    if g['s'] != 'n':
        for f in g['f']:
            ya = any(nombre(f) == nombre(x) for x in por_id.get(i, {}).get('f', []))
            nota = 'la copia guardada es la versión anterior: va en DIR/antes, y la nueva se baja' if ya else 'si ya está guardado, no se baja'
            print(f'  DIR/pdf/{nombre(f)}: {nota}. {BASE[g["s"]]}{f[1]}')
    for v, archivo in anteriores(g, p, por_id):
        print(f'  DIR/antes/{archivo}: {v.get("k") or v["t"]}, para comparar. Si no está guardado: {BASE[v["s"]]}{v["f"][principal(v)][1]}')
    for x in p['sus'] + p['pos'] + ([] if p['nueva'] else [i]):
        if x in por_id and por_id[x]['s'] == 'n':
            print(f'  {por_id[x]["k"]} es del catálogo: su versión anterior solo existe en las copias guardadas (secciones y figuras).')


def leer_anteriores(g, p, por_id, d):
    """Texto de los documentos anteriores que haya en DIR/antes, para comparar y comprobar las páginas que se citan."""
    leidos = {}
    for v, archivo in anteriores(g, p, por_id):
        if (d / 'antes' / archivo).exists():
            leidos[v['id']] = paginas_pdf(d / 'antes' / archivo)
        else:
            print(f'Falta el documento anterior: DIR/antes/{archivo}. Primero se busca entre las copias guardadas.')
    (d / 'antes.json').write_text(json.dumps(leidos, ensure_ascii=False), 'utf-8')


def traer(i, d):
    g, p, por_id = buscar(i)
    d.mkdir(parents=True, exist_ok=True)
    cont = None
    if g['s'] == 'n':
        cont = traer_catalogo(g, d)
        pags = paginas_catalogo(cont, d)
    else:
        (d / 'pdf').mkdir(exist_ok=True)
        for f in g['f']:
            q = d / 'pdf' / nombre(f)
            if not q.exists():
                if g['s'] != 'p':
                    raise NoSePuede(f'falta {q}: bájalo con el navegador desde {BASE[g["s"]]}{f[1]}')
                q.write_bytes(bajar(PRO + f[1]))
        pags = paginas_pdf(d / 'pdf' / nombre(g['f'][principal(g)]))
        # La guía rápida y los demás archivos también se buscan por dentro.
        otras = {k: paginas_pdf(d / 'pdf' / nombre(f)) for k, f in enumerate(g['f']) if k != principal(g)}
        (d / 'otras.json').write_text(json.dumps(otras, ensure_ascii=False), 'utf-8')
    leer_anteriores(g, p, por_id, d)
    (d / 'paginas.json').write_text(json.dumps(pags, ensure_ascii=False), 'utf-8')
    ficha = d / 'ficha.json'
    if not ficha.exists():
        e = {k: v for k, v in g.items() if k not in ('rep', 'q', 'rel')}
        antes = H.leer('resumenes.json').get(i)
        base = {'dia': p['hasta'], 'nueva': p['nueva'], 'que': p['que'], 'entrada': e,
                'reemplaza': p['sus'], 'por_confirmar': p['pos'], 'no_reemplaza': [],
                'resumen': {'de': '', 'dx': [], 'tx': [], 'ref': []}, 'fechas': {},
                **({'resumen_de_antes': antes} if antes else {}),
                **({'contenido': cont} if cont else {}), 'cambios': {}, 'escalas': {'menciona': {}, 'tablas': [], 'sin_tabla': ''}}
        ficha.write_text(json.dumps(base, ensure_ascii=False, indent=1), 'utf-8')
    print(f'{g.get("k", "")} {g["t"]}: {len(pags)} páginas o secciones, {sum(map(len, pags))} letras')
    fechas = [re.sub(r'\s+', ' ', x) for x in re.findall(r'(?i)[^\n]{0,40}(?:fecha de|publicaci[oó]n|actualizaci[oó]n|edici[oó]n)[^\n]{0,80}(?:19|20)\d\d[^\n]{0,20}', '\n'.join(pags[:6]))]
    print('fechas que dice el documento:', fechas[:6] or 'ninguna')
    return pags


def cuerpo(h):
    """(pregunta oficial, texto) de una sección, solo con párrafos, listas y el grado de cada recomendación."""
    titulo = re.search(r'<h2>(.*?)</h2>', h, re.S)
    limpio = lambda x: html.escape(re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip())
    partes = []
    for m in re.finditer(r'<div class="separador">(.*?)</div>|<(p|li|a)\b[^>]*>(.*?)(?=</p>|</li>|</a>\s*<|<p\b|<li\b|<div|<hr|$)', h[titulo.end() if titulo else 0:], re.S):
        x = limpio(m[1] or m[3] or '')
        if x:
            partes.append(f'<p class="g">{x}</p>' if m[1] else f'<{m[2]}>{x}</{m[2]}>' if m[2] != 'a' else f'<p>{x}</p>')
    return limpio(re.split(r'<br', titulo[1], flags=re.I)[0]) if titulo else '', ''.join(partes)


def copia(d):
    """Guarda en un PDF las secciones y figuras ya bajadas de una guía del catálogo."""
    f = json.loads((d / 'ficha.json').read_text('utf-8'))
    e, c, h = f['entrada'], f.get('contenido'), html.escape
    if not c:
        raise NoSePuede('esta guía ya es un PDF: está en ' + str(d / 'pdf'))
    leer = lambda n: cuerpo((d / 'sec' / f'{n}.html').read_text('utf-8', 'replace'))
    p = [f'<h1>{h(e["t"])}</h1><p>{h(e["k"])}. Copia de consulta hecha el {H.hoy()} de {NAC}DDIMBE/ContenidoGuia?DocumentoID={e["id"][1:]}. Vale lo que diga la página oficial.</p>']
    for t, qs in c['sec']:
        p.append(f'<h2>{h(t)}</h2>')
        for q in qs:
            partes = [(SECCIONES[k], *leer(n)) for k, n in enumerate(q[1:5]) if n]
            p += [f'<h3>{h(q[0])}</h3><p class="o">{partes[0][1]}</p>', *(f'<h4>{t}</h4>{x}' for t, _, x in partes)]
    for clase, t in (('dia', 'Algoritmos'), ('cua', 'Cuadros y figuras'), ('med', 'Medicamentos')):
        if c.get(clase):
            p.append(f'<h2>{t}</h2>')
        for x in c.get(clase, []):
            p.append(f'<h3>{h(x[0])}</h3>' + (leer(x[1])[1] if isinstance(x[1], int) else f'<img src="img/{h(x[1].rsplit("/", 1)[-1])}">'))
    estilo = 'body{font:11pt sans-serif;line-height:1.4}img{max-width:100%;max-height:24cm}h2:not(:first-of-type){break-before:page}h3,h4,.g{break-after:avoid}.g{font-weight:bold;margin:1em 0 0}.g+p{margin-top:.2em}li{margin-left:1.5em}.o{font-size:9pt;color:#555}'
    pagina, pdf = d / 'copia.html', d / (re.sub(r'[^A-Za-z0-9-]+', '_', e['k'] + ' ' + plano(e['t']))[:90] + '.pdf')
    pagina.write_text(f'<!doctype html><html lang="es"><meta charset="utf-8"><title>{h(e["t"])}</title><style>{estilo}</style><body>{"".join(p)}', 'utf-8')
    chrome = next((x for x in ('google-chrome', 'chromium') if shutil.which(x)), None)
    if not chrome:
        raise NoSePuede('hace falta Chrome para hacer el PDF')
    subprocess.run([chrome, '--headless', '--no-sandbox', '--no-pdf-header-footer', '--generate-pdf-document-outline', f'--print-to-pdf={pdf.resolve()}', pagina.resolve().as_uri()], check=True, capture_output=True, timeout=120)
    print('Copia:', pdf)
    return pdf


# ---------------------------------------------------------------- escalas

def bibliografia(pags):
    """Página donde empieza la bibliografía, o 0."""
    for n in range(len(pags) - 1, int(len(pags) * .6), -1):
        if re.search(r'(?mi)^\s*(\d+[.]?\d*\s*)?(bibliograf[ií]a|referencias bibliogr[aá]ficas)\s*$', pags[n]):
            return n + 1
    return 0


def sin_bibliografia(pags):
    n = bibliografia(pags)
    return pags[:n - 1] if n else pags


def menciones(pags, patrones):
    """Escalas conocidas que nombra el documento, con sus páginas. No cuenta la bibliografía."""
    salida = {}
    for n, p in enumerate(sin_bibliografia(pags), 1):
        t = re.sub(r'\s+', ' ', sin_acentos(p))
        for i, patron in patrones.items():
            if re.search(patron, t, re.I):
                salida.setdefault(i, []).append(n)
    return salida


FILA = re.compile(r'[a-z)][^\n]*?[ \t]{2,}[+-]?\d{1,2}(?:\s*(?:puntos?|pts?))?[ \t]*$|[a-z)] ?[+-]?\d{1,2} puntos?\b', re.M)
COLUMNAS = re.compile(r'^[^\n]{0,60}?(?:\b0\s+1\s+2\b|\b1\s{2,}2\s{2,}3\b|\bcero\s+uno\s+dos\b)', re.M)
TITULO = re.compile(r'^[^\n]{0,40}\b(?:cuadro|tabla|anexo|figura|escala|cuestionario|test|indice)\b[^\n]{0,80}', re.M)
MIDE = re.compile(r'\b(?:escala|indice|puntajes?|puntuacion|score|cuestionario|test|bateria|valoracion|clasificacion)\b')


def tablas_de_puntos(pags):
    """Páginas que parecen traer una escala. Se señalan de más a propósito: cada una se mira en imagen.

    Se señala una página si habla de puntos y tiene renglones que terminan en número, o si tiene el título
    de una escala y además columnas 0, 1, 2, habla de puntos o es un formato para llenar. Los índices del documento no cuentan.
    """
    salida = []
    for n, p in enumerate(sin_bibliografia(pags), 1):
        t = plano(p)
        habla = len(re.findall(r'\b(puntos?|puntajes?|puntuacion|score|escala|total|valoracion)\b', t))
        if habla == 0 and not MIDE.search(t) or len(re.findall(r'\.{5,}', t)) > 4:
            continue
        filas = len(FILA.findall(t))
        titulo = any(MIDE.search(x) for x in TITULO.findall(t))
        if habla >= 2 and filas >= 3 or titulo and (COLUMNAS.search(t) or re.search(r'\b(un punto|puntuacion|puntaje|puntos|curp|expediente)\b', t)):
            salida.append((n, filas, habla))
    return sorted(salida, key=lambda x: (-x[1], -x[2]))


def ver_escalas(d):
    pags = json.loads((d / 'paginas.json').read_text('utf-8'))
    pat = json.loads((pathlib.Path(__file__).parent / 'patrones_escalas.json').read_text('utf-8'))
    E = {e['id']: e for e in H.leer('escalas.json')}
    m = menciones(pags, pat)
    print('Escalas conocidas que menciona:')
    for i, ps in m.items():
        e = E.get(i, {})
        print(f'  {i}: páginas {ps[:12]}; {"con tabla" if e.get("v") else "sin tabla"}{", tiene dueño: no se copia" if e.get("l") == "D" else ""}{"" if e else ", todavía no está en la lista"}')
    print('Páginas que parecen tener una tabla de puntos (ver la imagen de cada una):')
    for n, filas, habla in tablas_de_puntos(pags):
        print(f'  página {n}: {re.sub(chr(92) + "s+", " ", pags[n - 1])[:110].strip()}')
    return m


# ---------------------------------------------------------------- comprobar

def textos(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from textos(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from textos(v)


# En la página suelen ir como < o >.
SIGNOS = {'menos', 'menor', 'mayor', 'entre', 'hasta', 'desde'}


def revisar_escala(e, pags, conocidas):
    """Problemas de una tabla nueva. La comparación con la imagen la hace quien transcribe y se anota en `imagen`."""
    mal, v = [], e['v']
    if e['id'] in conocidas and conocidas[e['id']]['l'] == 'D':
        mal.append('tiene dueño o licencia: no se copia')
    if not e.get('imagen'):
        mal.append('falta «imagen»: qué página se comparó, renglón por renglón')
    p = v['fu'][2]
    if not 1 <= e.get('pagina', p) <= len(pags):
        return [*mal, 'la página de la tabla no existe']
    n0 = e.get('pagina', p)
    t = plano(' '.join(pags[max(0, n0 - 1):n0 + e.get('paginas', 1) - 1]))
    palabras = set(re.findall(r'[a-z0-9]{4,}', t))
    if 'it' in v:
        for renglon, opciones in v['it']:
            todas = [w for w in re.findall(r'[a-z]{5,}', plano(renglon + ' ' + ' '.join(o[0] for o in opciones))) if w not in SIGNOS]
            falta = [w for w in todas if w not in palabras]
            if todas and len(falta) > .4 * len(todas) and not e.get('leida_a_ojo'):
                mal.append(f'«{renglon}» no sale en la página: {falta[:6]}')
            if len({o[0] for o in opciones}) != len(opciones) or len(opciones) < 2:
                mal.append(f'«{renglon}» tiene opciones repetidas o una sola')
            for o in opciones:
                # En una lista de criterios (No o Sí) cada uno cuenta uno y la página no lo escribe.
                criterio = [x[1] for x in opciones] == [0, 1]
                if not criterio and not re.search(rf'(?<!\d){abs(o[1])}(?!\d)', t) and not e.get('leida_a_ojo'):
                    mal.append(f'el valor {o[1]} de «{o[0]}» no sale en la página')
        a, b = sum(min(o[1] for o in x[1]) for x in v['it']), sum(max(o[1] for o in x[1]) for x in v['it'])
        paso, sigue = v.get('paso', 1), a
        for lo, hi, etiqueta in v.get('niv', []):
            if lo > sigue and not v.get('gap'):
                mal.append(f'nadie cubre de {sigue} a {lo - paso} (si la guía lo deja así, explicarlo en «gap»)')
            if lo < sigue and lo != v['niv'][0][0]:
                mal.append(f'«{etiqueta}» se encima con el nivel anterior')
            sigue = hi + paso
        if v.get('niv') and sigue <= b and not v.get('gap'):
            mal.append(f'nadie cubre de {sigue} a {b}')
    elif not all(len(r) == len(v['ch']) for r in v['cl']):
        mal.append('hay renglones con distinto número de columnas')
    return mal


def comprobar(f, pags, guias, escalas, contenido, cambios=None, antes=None):
    """Todos los problemas de una ficha. Vacío si se puede incorporar."""
    mal, e = [], f['entrada']
    por_id = {g['id']: g for g in guias}
    temas = {t for g in guias for t in g['tp']}
    if e['s'] != 'b' and not e['tp']:
        mal.append('falta el tema (tp)')
    mal += [f'tema desconocido: {x}' for x in e['tp'] if x not in temas]
    mal += [f'tipo de paciente desconocido: {x}' for x in e['p'] if x not in QUIEN]
    mal += [f'guía relacionada que no existe: {x}' for x in e.get('rel', []) if x not in por_id]
    if e['t'].upper() == e['t']:
        mal.append('el título está en mayúsculas')
    r = f['resumen']
    if not r.get('de') or not any(r.get(k) for k in ('dx', 'tx', 'util')):
        mal.append('falta el resumen: de, y dx o tx, o util')
    for t in textos([r, f.get('contenido', {}), f['cambios']]):
        if RAYA.search(t):
            mal.append(f'raya o flecha: {t[:70]}')
    for t in textos(r):
        if DOSIS.search(t):
            mal.append(f'parece una dosis: {t[:70]}')
        if len(t) > 220:
            mal.append(f'muy largo ({len(t)}): {t[:60]}')
        if t and t[-1] not in '.)':
            mal.append(f'sin punto final: {t[-60:]}')
    c = f.get('contenido')
    if e['s'] == 'n':
        for _, qs in c['sec']:
            for q in qs:
                if not q[5]:
                    mal.append(f'pregunta sin descripción: {q[0]}')
                if re.fullmatch(r'Pregunta \d+', q[0]):
                    mal.append(f'pregunta sin título propio: {q[0]}')
        mal += [f'figura sin descripción: {x[0]}' for k in ('dia', 'cua', 'med') for x in c.get(k, []) if not x[2]]
        # Si el catálogo cambia una guía, las comparaciones que ya la citan tienen que seguir abriendo.
        hay = {n for _, qs in c['sec'] for q in qs for n in q[1:5]} | {x[1] for k in ('dia', 'cua', 'med') for x in c.get(k, [])}
        for i, x in (cambios or {}).items():
            if (i.startswith(e['id'] + '@') or por_id.get(i, {}).get('rep') == e['id']) and i not in f['cambios']:
                mal += [f'la comparación con {i} cita una sección que ya no existe: {n}' for y in x['x'] for _, n in y[7] if n not in hay]
    dudosas = set(f['por_confirmar']) - set(f['reemplaza']) - set(f['no_reemplaza'])
    if dudosas:
        mal.append(f'falta decidir si reemplaza a {sorted(dudosas)}: ponerlas en reemplaza o en no_reemplaza')
    for i in f['reemplaza']:
        if i not in por_id or i == e['id']:
            mal.append(f'reemplaza a una guía que no existe: {i}')
        elif i not in f['cambios']:
            mal.append(f'falta qué cambió respecto a {i}')
    if not f['nueva'] and (antes or {}).get(e['id']) and e['id'] not in f['cambios']:
        mal.append('hay copia de la versión anterior: falta qué cambió, o quitar DIR/antes si es el mismo documento')
    for i, x in f['cambios'].items():
        if i not in f['reemplaza'] and (i != e['id'] or f['nueva']):
            mal.append(f'cambios de una guía que no se reemplaza: {i}')
            continue
        if not x.get('r') or not x.get('i') or not x.get('x'):
            mal.append(f'cambios de {i}: faltan r (resumen), i (qué sigue igual) o x (renglones)')
        for t in textos([x.get('r', ''), x.get('i', ''), [y[2:6] for y in x.get('x', [])]]):
            if CIFRA.search(t):
                mal.append(f'cifra copiada: {t[:70]}')
            if len(t) > 420:
                mal.append(f'muy largo: {t[:60]}')
        for y in x.get('x', []):
            if y[1] not in 'cnx':
                mal.append(f'{y[2]}: el tipo es c, n o x')
            if y[1] != 'n' and not y[6]:
                mal.append(f'{y[2]}: falta dónde lo decía la anterior')
            if y[1] != 'x' and not y[7]:
                mal.append(f'{y[2]}: falta dónde lo dice la nueva')
            mal += [f'{y[2]}: {m}' for m in referencias(y[7], e, pags, c)[1]]
            mal += [f'{y[2]}: {m}' for m in referencias(y[6], por_id.get(i), (antes or {}).get(i), contenido.get(i[1:]))[1]]
    s = f['escalas']
    conocidas = {x['id']: x for x in escalas}
    for i, ps in s['menciona'].items():
        if i not in conocidas and i not in {x['id'] for x in s['tablas']}:
            mal.append(f'escala desconocida: {i}')
        mal += [f'{i}: la página {p} no existe' for p in ps if not 1 <= p <= len(pags)]
    if tablas_de_puntos(pags) and not s['tablas'] and not s['sin_tabla']:
        mal.append('hay páginas que parecen tener una tabla de puntos: transcribirla en tablas o explicar en sin_tabla por qué no')
    for x in s['tablas']:
        mal += [f'escala {x["id"]}: {m}' for m in revisar_escala(x, pags, conocidas)]
    return mal


def referencias(refs, g, pags, cont):
    """Páginas de un PDF, o secciones e imágenes del catálogo. Devuelve lo que guarda la página y los problemas."""
    salida, mal = [], []
    if g and g['s'] == 'n':
        sec = {n: SECCIONES[k] for _, qs in cont['sec'] for q in qs for k, n in enumerate(q[1:5]) if n}
        fig = {}
        for clase in ('dia', 'cua', 'med'):
            for t, u, *_ in cont.get(clase, []):
                if isinstance(u, int):
                    sec[u] = t
                else:
                    fig[u.rsplit('/', 1)[-1].rsplit('.', 1)[0]] = (t, u)
        for x in refs:
            if x in sec:
                salida.append([sec[x], x])
            elif x in fig:
                salida.append(list(fig[x]))
            else:
                mal.append(f'la sección {x} no existe')
    else:
        for x in refs:
            if not isinstance(x, int) or x < 1 or pags and x > len(pags):
                mal.append(f'la página {x} no existe')
            salida.append(x)
    return salida, mal


# ---------------------------------------------------------------- escribir

def indexar(raiz, k, pags, principal=0, otras=None):
    """Agrega (o cambia) la guía número k de guias.json en el índice de palabras, con todos sus archivos."""
    todas = {principal: pags, **{int(a): p for a, p in (otras or {}).items()}}
    textos = [(a, bibliografia(p), p) for a, p in sorted(todas.items())]
    indice.agregar(raiz / 'idx', k, textos)


def poner_escalas(escalas, f, guias):
    por_id = {g['id']: g for g in guias}
    e, s = f['entrada'], f['escalas']
    conocidas = {x['id']: x for x in escalas}
    for x in s['tablas']:
        v = {**x['v']}
        if 'it' in v and 'mx' not in v:
            v['mx'] = [sum(min(o[1] for o in r[1]) for r in v['it']), sum(max(o[1] for o in r[1]) for r in v['it'])]
        if x['id'] in conocidas:
            # Nunca se juntan dos versiones: la nueva queda aparte, con su año.
            y = conocidas[x['id']]
            previas = y.setdefault('v', [])
            for w in previas:
                w.setdefault('t', str(por_id[w['fu'][0]].get('y') or por_id[w['fu'][0]]['t']))
            v.setdefault('t', str(e.get('y') or e['t']))
            y['v'] = [v, *(w for w in previas if w['fu'][0] != e['id'])]
            y['l'] = 'L'
            y.pop('ok', None)
        else:
            y = conocidas[x['id']] = {'id': x['id'], 'n': x['n'], 'm': x['m'], 't': 'P' if 'it' in v else 'C', 'l': 'L', 'g': [], 'nom': x.get('nom', x['n']), 'v': [v], 'pa': x.get('pa', '')}
            escalas.append(y)
        s['menciona'].setdefault(x['id'], [x.get('pagina', v['fu'][2])])
    for i, ps in s['menciona'].items():
        g = conocidas[i]['g']
        g[:] = [x for x in g if x[0] != e['id']]
        g.append([e['id'], [] if e['s'] == 'n' else [[principal(e), sorted(set(ps))]]])
        g.sort(key=lambda x: (-(por_id[x[0]].get('y') or 0), por_id[x[0]]['t']))
    escalas.sort(key=lambda x: (x['m'], plano(x['n'])))


def incorporar(f, pags, raiz=None, antes=None, otras=None):
    """Escribe la ficha en los datos del buscador. Repetirlo no duplica nada."""
    raiz = raiz or H.RAIZ
    lee = lambda n: json.loads((raiz / n).read_text('utf-8'))
    pon = lambda n, x: (raiz / n).write_text(json.dumps(x, ensure_ascii=False, separators=(',', ':')), 'utf-8')
    guias, escalas, cont = lee('guias.json'), lee('escalas.json'), lee('contenido.json')
    mal = comprobar(f, pags, guias, escalas, cont, lee('cambios_guias.json'), antes)
    if mal:
        raise NoSePuede('la ficha tiene problemas:\n- ' + '\n- '.join(mal))
    por_id = {g['id']: g for g in guias}
    e = {k: v for k, v in f['entrada'].items() if k in ('tp', 'p', 'c') or k != 'nv' and v != []}
    e['rv'] = f['dia']
    if e['id'] in por_id:
        por_id[e['id']].update(e)
        e = por_id[e['id']]
    else:
        # Siempre al final: el índice de palabras usa la posición de cada guía.
        guias.append(e)
        por_id[e['id']] = e
    cambios, viejo = lee('cambios_guias.json'), dict(cont)
    if e['s'] == 'n':
        cont[e['id'][1:]] = f['contenido']
        pon('contenido.json', cont)
    comparada = lambda x, o: {'r': x['r'], 'i': x['i'], 'f': H.hoy(), 'x': [
        [y[2], y[1], y[0], y[3], y[4], y[5], referencias(y[6], o, None, viejo.get(o['id'][1:]))[0], referencias(y[7], e, pags, f.get('contenido'))[0], *([1] if len(y) > 8 and y[8] else [])]
        for y in x['x']]}
    if e['id'] in f['cambios']:
        # El documento cambió en su lugar: se compara con la copia guardada de su versión anterior.
        cambios[f'{e["id"]}@{f["dia"]}'] = comparada(f['cambios'][e['id']], e)
        e['vv'] = [*(v for v in e.get('vv', []) if v[0] != f['dia']), [f['dia'], len(f['cambios'][e['id']]['x'])]]
    for i in f['reemplaza']:
        x, o = f['cambios'][i], por_id[i]
        o['rep'], o['q'] = e['id'], len(x['x'])
        o['rel'] = [r for r in o.get('rel', []) if r != e['id']]
        if not o['rel']:
            del o['rel']
        cambios[i] = comparada(x, o)
    pon('cambios_guias.json', cambios)
    resumenes = lee('resumenes.json')
    resumenes[e['id']] = {k: v for k, v in f['resumen'].items() if v}
    pon('resumenes.json', resumenes)
    fechas = lee('fechas.json')
    if e['s'] != 'n':
        fechas[e['id']] = f['fechas']
    (raiz / 'fechas.json').write_text(json.dumps(fechas, ensure_ascii=False, indent=0), 'utf-8')
    poner_escalas(escalas, f, guias)
    pon('escalas.json', escalas)
    if e['s'] != 'n':
        kp = lee('claves.json')
        kp.pop(e['id'], None)
        if k := claves(pags):
            kp[e['id']] = k
        pon('claves.json', kp)
    # Una comparación entre vigentes deja de valer si uno de los dos documentos cambió o fue reemplazado.
    fuera = set(f['reemplaza']) | ({e['id']} if e['id'] in f['cambios'] else set())
    pon('comparadas.json', [x for x in lee('comparadas.json') if not fuera & {x['a'], x['b']}])
    pon('guias.json', guias)
    indexar(raiz, guias.index(e), pags, principal(e) if e['s'] != 'n' else 0, otras)
    return e


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('orden', choices=['pendientes', 'copias', 'traer', 'escalas', 'copia', 'revisar', 'incorporar'])
    p.add_argument('datos', nargs='*')
    a = p.parse_args()
    try:
        if a.orden == 'pendientes':
            L = pendientes(H.leer('guias.json'), H.leer('historial.json'))
            print(json.dumps(L, ensure_ascii=False, indent=1) if L else 'Nada pendiente.')
            for c in sin_ficha(H.leer('guias.json'), H.leer('historial.json')):
                print(f"Queda solo en Cambios, {H.NOMBRE[c['src']]}: {c['t']}. Si orienta la atención de pacientes, agregarla.")
        elif a.orden == 'copias':
            ver_copias(a.datos[0])
        elif a.orden == 'traer':
            traer(a.datos[0], pathlib.Path(a.datos[1]))
        elif a.orden == 'escalas':
            ver_escalas(pathlib.Path(a.datos[0]))
        elif a.orden == 'copia':
            copia(pathlib.Path(a.datos[0]))
        else:
            d = pathlib.Path(a.datos[0])
            f, pags = json.loads((d / 'ficha.json').read_text('utf-8')), json.loads((d / 'paginas.json').read_text('utf-8'))
            antes = json.loads((d / 'antes.json').read_text('utf-8')) if (d / 'antes.json').exists() else {}
            if f['entrada']['s'] == 'n':
                pags = paginas_catalogo(f['contenido'], d)
            if a.orden == 'revisar':
                mal = comprobar(f, pags, H.leer('guias.json'), H.leer('escalas.json'), H.leer('contenido.json'), H.leer('cambios_guias.json'), antes)
                print('\n'.join('- ' + m for m in mal) or 'Sin problemas.')
                return bool(mal)
            otras = json.loads((d / 'otras.json').read_text('utf-8')) if (d / 'otras.json').exists() else {}
            e = incorporar(f, pags, antes=antes, otras=otras)
            print('Incorporada:', e.get('k', ''), e['t'])
    except NoSePuede as e:
        print('No se puede:', e)
        return 1


if __name__ == '__main__':
    sys.exit(main())
