#!/usr/bin/env python3
"""Compara las listas oficiales de guías con la última que se guardó.

  python3 scripts/revisar_listas.py                    PRONAM, catálogo nacional e IMSS-Bienestar
  python3 scripts/revisar_listas.py --lectura f.json   aplica una lista leída aparte (la del IMSS, que rechaza a GitHub)
  python3 scripts/revisar_listas.py --base             guarda lo leído como punto de partida, sin anotar cambios

Escribe:
  listas.json     última lista conocida de cada fuente: documentos y secciones
  historial.json  cambios encontrados y fecha de la última lectura completa de cada fuente

Una lectura que falla o que llega incompleta no cambia nada de lo que se sabía. Un
documento se da por retirado solo si falta en dos lecturas completas de días distintos.
"""
import argparse
import html
import html.parser
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

import historial as H

AGENTE = 'revision-de-enlaces-de-guias/1.0'
PRO = 'https://pronamsalud.csg.gob.mx/'
NAC = 'https://gpc.salud.gob.mx/DDIMBE'
BIE = 'https://imssbienestar.gob.mx/05_atencion_salud.html'
RUTA_BIE = 'assets/doc/transparencia/coordinaciones/'
# De IMSS-Bienestar solo entran al buscador los documentos que orientan la atención.
CLINICO = re.compile(r'\b(guia|lineamientos?|protocolo|procedimiento|mecanismo)\b')
NO_CLINICO = re.compile(r'\b(uniforme|indumentaria|capacitacion|citas|telemedicina|subcomite|documentos normativos|laboratorio|criaderos|red social|polivalente)\b')


class SinLectura(Exception):
    """La lista no se pudo leer o llegó incompleta."""


def plano(t):
    t = ''.join(c for c in unicodedata.normalize('NFD', t.lower()) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def texto(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def pedir(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENTE}), timeout=60) as r:
            return r.read().decode('utf-8', 'replace')
    except OSError as e:
        raise SinLectura(str(getattr(e, 'reason', e))) from e


def leer_pronam(pedir=pedir):
    # La página se arma con JavaScript: la lista está en su archivo principal, por temas.
    m = re.search(r'src="/(assets/index-[^"]+\.js)"', pedir(PRO))
    if not m:
        raise SinLectura('la página cambió de estructura')
    docs, secciones = {}, []
    for tema, sub, archivos in re.findall(r'\{title:"([^"]*)",subtitle:"([^"]*)",image:"[^"]*",files:\[(.*?)\]\}', pedir(PRO + m[1]), re.S):
        tema = texto(tema)
        secciones.append(tema)
        for t, f in re.findall(r'title:"([^"]*)",fileName:"([^"]+)"', archivos):
            d = docs.setdefault(f.lstrip('/'), {'t': texto(t), 'c': []})
            if tema not in d['c']:
                d['c'].append(tema)
    return {'docs': docs, 'secs': secciones}


def leer_catalogo(pedir=pedir):
    h, docs = pedir(NAC), {}
    for parte in re.split(r'(?=<h3 class="card-title)', h)[1:]:
        i = re.search(r'DocumentoID=(\d+)', parte)
        if not i:
            continue
        t = texto(parte.split('</h3>')[0])
        r = texto(parte)
        campo = lambda patron: (re.search(patron, r) or [None, ''])[1].strip()
        docs[i[1]] = {
            't': t,
            'k': campo(r'Clave de Catálogo Maestro:\s*([A-Z]+-\d+-\d+)'),
            'c': [x.strip() for x in campo(r'Especialidad médica:\s*(.*?)\s*Nivel de Atención:').split(',') if x.strip()],
            'lv': ''.join(re.findall(r'Nivel (\d)', campo(r'Nivel de Atención:\s*(.*?)\s*Año de publicación:'))),
            'y': int(campo(r'Año de publicación:\s*(\d{4})') or 0),
        }
    return {'docs': docs, 'secs': [texto(x) for x in re.findall(r'name="EspecialidadMedica"[^>]*>([^<]+)', h)]}


class Bienestar(html.parser.HTMLParser):
    """Documentos por coordinación. Cada coordinación es un panel con id tabCord-N."""

    def __init__(self):
        super().__init__()
        self.nombres, self.docs, self.panel, self.enlace, self.boton = {}, {}, None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if (a.get('id') or '').startswith('tabCord-'):
            self.panel = a['id']
        if tag == 'button' and (a.get('data-bs-target') or '').startswith('#tabCord-'):
            self.boton = a['data-bs-target'][1:]
            self.nombres.setdefault(self.boton, '')
        if tag == 'a' and 'lista-documentos-enlace' in (a.get('class') or '') and RUTA_BIE in (a.get('href') or ''):
            self.enlace = [a['href'].split(RUTA_BIE)[1], '']

    def handle_data(self, data):
        if self.boton:
            self.nombres[self.boton] += data
        if self.enlace:
            self.enlace[1] += data

    def handle_endtag(self, tag):
        if tag == 'button':
            self.boton = None
        if tag == 'a' and self.enlace:
            ruta, t = urllib.parse.unquote(self.enlace[0]), texto(self.enlace[1])
            d = self.docs.setdefault(ruta.rsplit('/', 1)[-1], {'t': t, 'u': ruta, 'c': []})
            seccion = texto(self.nombres.get(self.panel, ''))
            if len(t) > len(d['t']):
                d['t'] = t
            if seccion and seccion not in d['c']:
                d['c'].append(seccion)
            self.enlace = None


def leer_bienestar(pedir=pedir):
    p = Bienestar()
    p.feed(pedir(BIE))
    return {'docs': p.docs, 'secs': [texto(n) for n in p.nombres.values()]}


def en_el_buscador(src, i, guias):
    """La guía del buscador que corresponde a un documento de la lista."""
    if src in 'in':
        i = 'n' + i if src == 'n' else i
        return next((g for g in guias if g['id'] == i), None)
    # IMSS-Bienestar repite algunos archivos en dos carpetas, así que se compara solo el nombre.
    return next((g for g in guias if g['s'] == src and any(urllib.parse.unquote(f[1]).rsplit('/', 1)[-1] == i for f in g['f'])), None)


def entrada(src, i, doc):
    """Ficha provisional para que la guía nueva aparezca de inmediato, sin resumen."""
    g = {'s': src, 't': doc['t'], 'tp': [], 'p': [], 'c': doc.get('c', [])}
    if src == 'n':
        return {**g, 'id': 'n' + i, 'k': doc['k'], 'y': doc['y'], 'lv': doc['lv'] or '123'}
    if src == 'i':
        m = re.match(r'(?:GPC-)?([A-Z]+-\d+-(\d\d)),?\s*(.+)', doc['t'])
        fs = sorted(doc['f'], key=lambda f: 'GRR' in f.upper())
        return {**g, 'id': i, **({'k': m[1], 'y': 2000 + int(m[2]), 't': m[3]} if m else {}),
                'f': [['GRR' if 'GRR' in f.upper() else 'GER', urllib.parse.quote(f)] for f in fs]}
    if src == 'p':
        m = re.fullmatch(r'(pronam|infografia)-(.+)\.pdf', i)
        if not m or re.search(r'zapoteco|integration-pathway', i):
            return None
        return {**g, 'id': 'p-' + plano(doc['c'][0]).replace(' ', '-'), 't': doc['c'][0],
                'f': [['Protocolo' if m[1] == 'pronam' else 'Infografía', i, '']], 'c': [doc['t']]}
    if not CLINICO.search(plano(doc['t'])) or NO_CLINICO.search(plano(doc['t'])):
        return None
    return {**g, 'id': 'b-' + plano(i.rsplit('.', 1)[0]).replace(' ', '-'),
            'f': [['Documento', urllib.parse.quote(doc['u']), '']], 'c': [doc['c'][0] if doc['c'] else '', doc['t']]}


def comparar(src, antes, ahora, dia, guias=()):
    """Cambios entre la lista guardada y la nueva. Actualiza `antes`."""
    A, B, cambios = antes['docs'], ahora['docs'], []
    faltan = antes.setdefault('falta', {})

    def anota(tipo, i, doc, det='', **mas):
        g = en_el_buscador(src, i, guias)
        cambios.append({'tipo': tipo, 'src': src, 'id': i, 't': doc['t'], **({'det': det} if det else {}), **({'g': g['id']} if g else {}), **mas})

    nuevos = [i for i in B if i not in A]
    for i in [i for i in A if i not in B]:
        # El mismo título en otro archivo es el mismo documento, con otro enlace.
        j = next((j for j in nuevos if plano(B[j]['t']) == plano(A[i]['t'])), None) if src in 'pb' else None
        if j:
            anota('actualizada', i, B[j], 'cambió el archivo', f=urllib.parse.quote(B[j].get('u', j)))
            nuevos.remove(j)
            del A[i]
            A[j] = B[j]
            faltan.pop(i, None)
        elif faltan.setdefault(i, dia) != dia:
            anota('retirada', i, A[i], A[i].get('k', ''))
            del A[i], faltan[i]
    for i in nuevos:
        mas, ficha = {}, None if en_el_buscador(src, i, guias) else entrada(src, i, B[i])
        if ficha:
            vecina = next((g for j in A if src == 'p' and set(A[j]['c']) & set(B[i]['c']) for g in [en_el_buscador(src, j, guias)] if g), None)
            mas = {'g': vecina['id'], 'mas': ficha['f'][0]} if vecina else {'e': ficha}
        det = ', '.join(x for x in (B[i].get('k'), ', '.join(B[i].get('c', []))) if x)
        anota('nueva', i, B[i], det, **mas)
        A[i] = B[i]
    for i in B:
        faltan.pop(i, None)
        x, y, d = A[i], B[i], []
        if plano(x['t']) != plano(y['t']):
            d.append(f'cambió el título, antes: {x["t"]}')
        if x.get('k') and y.get('k') and x['k'] != y['k']:
            d.append(f'cambió la clave de {x["k"]} a {y["k"]}')
        if x.get('f') and y.get('f') and x['f'] != y['f']:
            d.append('cambió el archivo ' + ', '.join(sorted(f for f in x['f'].keys() | y['f'].keys() if x['f'].get(f) != y['f'].get(f))))
        if d:
            anota('actualizada', i, y, '; '.join(d))
        A[i] = y
    viejas, nuevas = [s for s in antes['secs'] if s not in ahora['secs']], [s for s in ahora['secs'] if s not in antes['secs']]
    for s in viejas:
        # Mismo lugar en la lista y ninguna otra cambió: es la misma sección con otro nombre.
        if len(viejas) == len(nuevas) == 1 and antes['secs'].index(s) == ahora['secs'].index(nuevas[0]):
            cambios.append({'tipo': 'seccion', 'src': src, 't': nuevas[0], 'det': f'antes se llamaba «{s}»'})
            nuevas = []
        else:
            cambios.append({'tipo': 'seccion', 'src': src, 't': s, 'det': 'se retiró'})
    cambios += [{'tipo': 'seccion', 'src': src, 't': s, 'det': 'es nueva'} for s in nuevas]
    antes['secs'] = ahora['secs']
    return cambios


def aplicar(src, ahora, listas, hist, guias, dia, base=False):
    antes = listas.get(src)
    if antes and not base:
        if len(ahora['docs']) < .9 * len(antes['docs']) or len(ahora['secs']) < .7 * len(antes['secs']):
            raise SinLectura(f'llegó incompleta: {len(ahora["docs"])} documentos de {len(antes["docs"])}')
        cambios = comparar(src, antes, ahora, dia, guias)
    else:
        if not ahora['docs']:
            raise SinLectura('llegó vacía')
        listas[src], cambios = {'docs': ahora['docs'], 'secs': ahora['secs'], 'falta': {}}, []
    hist.setdefault('fuentes', {})[src] = {'d': dia, 'n': len(ahora['docs'])}
    return cambios


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--lectura', help='archivo con una lista leída aparte: {"src":"i","docs":{…},"secs":[…]}')
    p.add_argument('--base', action='store_true', help='guarda la lectura como punto de partida')
    args = p.parse_args()
    listas, hist, guias, dia = H.leer('listas.json', {}), H.leer('historial.json'), H.leer('guias.json'), H.hoy()
    if args.lectura:
        leido = json.load(open(args.lectura, encoding='utf-8'))
        lectores = {leido['src']: lambda: leido}
    else:
        lectores = {'p': leer_pronam, 'n': leer_catalogo, 'b': leer_bienestar}
    todos = []
    for src, leer in lectores.items():
        try:
            cambios = aplicar(src, leer(), listas, hist, guias, dia, args.base)
            print(f'{H.NOMBRE[src]}: {hist["fuentes"][src]["n"]} documentos, {len(cambios)} cambios')
            todos += cambios
        except SinLectura as e:
            # Se conserva la fecha de la última lectura completa.
            hist.setdefault('fuentes', {}).setdefault(src, {})['x'] = dia
            print(f'{H.NOMBRE[src]}: no se pudo leer la lista ({e})')
        time.sleep(0 if args.lectura else 5)
    H.anotar(hist, todos, dia)
    H.avisar(todos)
    H.guardar('listas.json', listas)
    H.guardar('historial.json', hist)
    for c in todos:
        print('-', c['tipo'], c['src'], c['t'], c.get('det', ''))


if __name__ == '__main__':
    sys.exit(main())
