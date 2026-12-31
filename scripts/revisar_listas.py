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
import urllib.error
import urllib.parse
import urllib.request

import historial as H

AGENTE = 'revision-de-enlaces-de-guias/1.0'
PRO = 'https://pronamsalud.csg.gob.mx/'
NAC = 'https://gpc.salud.gob.mx/DDIMBE'
BIE = 'https://imssbienestar.gob.mx/05_atencion_salud.html'
RUTA_BIE = 'assets/doc/transparencia/coordinaciones/'
# De IMSS-Bienestar solo entran a la búsqueda los documentos que orientan la atención. Los administrativos quedan en
# Cambios con su enlace oficial, para consulta, y `guia_nueva.py pendientes` los nombra por si la regla se equivocó.
CLINICO = re.compile(r'\b(guia|lineamientos?|protocolo|procedimiento|mecanismo)\b')
NO_CLINICO = re.compile(r'\b(uniforme|indumentaria|capacitacion|citas|telemedicina|subcomite|documentos normativos|laboratorio|criaderos|red social|polivalente)\b')


# Palabras que no dicen de qué tema es una guía.
COMUNES = set('abordaje actualizacion adolescente adolescentes adulta adultas adulto adultos anos atencion clinica con cuidados del desde deteccion diagnostico '
              'edad enfermedad enfermedades enfermeria entre evaluacion guia hasta infantil inicial integral intervencion intervenciones las los manejo mayor mayores medica medico '
              'menor menores mexicana multidisciplinario nacional nino ninos nivel niveles oportuna oportuno paciente pacientes para persona personas poblacion por practica '
              'pediatria pediatrico pediatrica prevencion primer primero segundo seguimiento sin sindrome sobre tercer terapia tratamiento una unidad'.split())


class SinLectura(Exception):
    """La lista no se pudo leer o llegó incompleta."""


def plano(t):
    t = ''.join(c for c in unicodedata.normalize('NFD', t.lower()) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def texto(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def pedir(url, intentos=3, dormir=time.sleep):
    """Lee una página. Si falla la conexión o el certificado, espera y repite; si el sitio contesta con un error, no insiste."""
    for n in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENTE}), timeout=60) as r:
                return r.read().decode('utf-8', 'replace')
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) or n == intentos - 1:
                raise SinLectura(str(getattr(e, 'reason', e))) from e
        dormir(60)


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


def del_catalogo(doc):
    """Clave y año. El año es el de la clave; si el catálogo muestra otro, va aparte."""
    y = 2000 + int(doc['k'][-2:]) if re.search(r'-\d\d$', doc['k']) else doc['y']
    return {'k': doc['k'], 'y': y, **({'ay': doc['y']} if doc['y'] and doc['y'] != y else {})}


def entrada(src, i, doc):
    """Ficha provisional para que la guía nueva aparezca de inmediato, sin resumen."""
    g = {'s': src, 't': doc['t'], 'tp': [], 'p': [], 'c': doc.get('c', [])}
    if src == 'n':
        return {**g, 'id': 'n' + i, **del_catalogo(doc), 'lv': doc['lv'] or '123'}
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


def tema(t):
    """Palabras que distinguen el tema de un título, cortadas para que coincidan sus variantes."""
    return {w[:6] for w in plano(t).split() if len(w) > 3 and w not in COMUNES and not w.isdigit()}


def anteriores(ficha, guias):
    """Guías a las que una nueva reemplaza (sus), puede reemplazar (pos) o que tratan del mismo tema (tem).

    El catálogo conserva el número de una guía cuando la actualiza: IMSS-028-22 es la versión
    2022 de IMSS-028-08. Pero a veces usa el mismo número con otro alcance, así que solo se da
    por reemplazada si además coincide el tema. Lo dudoso queda como posible, para revisarlo.
    """
    numero = lambda g: (re.search(r'-(\d+)-\d\d$', g.get('k') or '') or [0, 0])[1]
    a, sus, pos, tem = tema(ficha['t']), [], [], []
    for g in guias:
        if g['id'] == ficha['id'] or g.get('rep'):
            continue
        b = tema(g['t'])
        if numero(ficha):
            if numero(g) and int(numero(g)) == int(numero(ficha)) and (g['y'] < ficha['y'] or g['k'] == ficha['k']):
                (sus if len(a & b) >= .5 * min(len(a), len(b)) > 0 else pos).append(g['id'])
                continue
        elif g['s'] == ficha['s'] and a and a == b:
            pos.append(g['id'])
            continue
        # Del mismo tema con otra clave, como un PRONAM y una guía del IMSS. En una prueba, solo una de cada
        # cuatro tenía que ver, así que no se enseña en la página: es una lista para decidir al incorporarla.
        if a & b and len(a & b) >= .4 * len(a | b) and (g.get('y') or 0) <= (ficha.get('y') or 9999):
            tem.append(g['id'])
    return {k: v for k, v in (('sus', sus), ('pos', pos), ('tem', tem)) if v}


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
            mas = {'g': vecina['id'], 'mas': ficha['f'][0]} if vecina else {'e': ficha, **anteriores(ficha, guias)}
        elif src == 'b' and not en_el_buscador(src, i, guias):
            mas = {'u': urllib.parse.quote(B[i]['u'])}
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
            # Lo que cambió en la ficha, para que el buscador muestre el dato nuevo.
            n = {}
            if src == 'n':
                n = {**({'t': y['t']} if x['t'] != y['t'] else {}), **(del_catalogo(y) if y['k'] and x['k'] != y['k'] else {})}
            elif src == 'i':
                # El IMSS puede cambiar el título, la clave o el nombre de los archivos sin cambiar de página.
                g, e = en_el_buscador(src, i, guias) or {}, entrada(src, i, y)
                if x['t'] != y['t']:
                    n = {k: e[k] for k in ('t', 'k', 'y') if k in e}
                if x['f'].keys() != y['f'].keys():
                    rotulo = {urllib.parse.unquote(f[1]): f[0] for f in g.get('f', [])}
                    n['f'] = [[rotulo.get(urllib.parse.unquote(f[1]), f[0]), f[1]] for f in e['f']]
            anota('actualizada', i, y, '; '.join(d), **({'n': n} if n else {}))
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
    listas, hist, dia = H.leer('listas.json', {}), H.leer('historial.json'), H.hoy()
    guias = H.con_detectadas(H.leer('guias.json'), hist)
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
    H.avisar(todos, guias)
    H.guardar('listas.json', listas)
    H.guardar('historial.json', hist)
    for c in todos:
        print('-', c['tipo'], c['src'], c['t'], c.get('det', ''))


if __name__ == '__main__':
    sys.exit(main())
