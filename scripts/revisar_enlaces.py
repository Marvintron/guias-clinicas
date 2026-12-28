#!/usr/bin/env python3
"""Revisa cada día, despacio, que abran los enlaces oficiales de las guías.

  python3 scripts/revisar_enlaces.py                    PRONAM, IMSS-Bienestar, catálogo nacional y guías antiguas
  python3 scripts/revisar_enlaces.py --lectura f.json   aplica una revisión hecha aparte (la del IMSS, que rechaza a GitHub)

Escribe enlaces.json:
  ok       guía -> última fecha en que abrieron todos sus archivos
  mal      guía -> fecha en que el sitio respondió que un archivo ya no existe
  com      complemento (el PDF al que lleva un código QR) -> fecha en que dejó de abrir
  fuentes  resultado de la última revisión de cada sitio
y en listas.json, `firmas`: el tamaño de los archivos de cada guía, o las secciones
que tiene en el catálogo. Si la firma cambia en dos revisiones seguidas, el documento
cambió y queda anotado en historial.json.

El IMSS rechaza a GitHub y se revisa aparte, desde un navegador: aquí no se consulta, para
no insistir ni borrar el resultado de esa otra revisión.

Las guías antiguas, ya no vigentes, abren la copia de la Universidad de Quintana Roo. Su
servidor no manda el certificado intermedio, así que se completa la cadena con el que publica
la autoridad certificadora, y solo si lo firma una raíz en la que ya confía el sistema.
Un archivo antiguo que cambia no va a historial.json: sale en el aviso, para revisarlo a mano.

Si un sitio rechaza la consulta (403 o 429) se deja de consultar y no se vuelve
a intentar hasta que alguien lo pida a mano con --reintentar. Un sitio que falla
nunca cuenta como enlace roto: lo que no se pudo comprobar se queda como estaba.
"""
import argparse
import json
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

import historial as H

AGENTE = 'revision-de-enlaces-de-guias/1.0'
FUENTES = {
    # clave: (nombre, base, pausa en segundos, guías por día)
    'p': ('PRONAM', 'https://pronamsalud.csg.gob.mx/', 5, 13),
    'b': ('IMSS-Bienestar', 'https://imssbienestar.gob.mx/assets/doc/transparencia/coordinaciones/', 10, 22),
    'n': ('Catálogo nacional', 'https://gpc.salud.gob.mx/DDIMBE/DDIMBE/ContenidoGuia?DocumentoID=', 10, 24),
    'i': ('IMSS', 'https://www.imss.gob.mx/sites/all/statics/guiasclinicas/', 10, 35),
    'u': ('Guías antiguas', 'https://dcs.uqroo.mx/paginas/guiasclinicas/gpc/docs/', 10, 28),
}
INTERMEDIO = 'http://crt.sectigo.com/SectigoPublicServerAuthenticationCADVR36.crt'


class Rechazo(Exception):
    """El sitio pidió no seguir."""


class SinRespuesta(Exception):
    """No se pudo comprobar: caída, certificado, tiempo agotado."""


def insistir(url, pdf, intentos=3, dormir=time.sleep):
    """Igual que abrir, pero repite si falla la conexión o el certificado, que en el catálogo va y viene."""
    for n in range(intentos):
        try:
            return abrir(url, pdf)
        except SinRespuesta:
            if n == intentos - 1:
                raise
        dormir(60)


_cadena = []


def contexto(url):
    """Conexión verificada. Solo a la universidad le falta un certificado de la cadena."""
    if not url.startswith(FUENTES['u'][1]):
        return None
    if not _cadena:
        with urllib.request.urlopen(INTERMEDIO, timeout=60) as r:
            pem = ssl.DER_cert_to_PEM_cert(r.read())
        if subprocess.run(['openssl', 'verify'], input=pem, text=True, capture_output=True).returncode:
            raise SinRespuesta('el certificado intermedio no lo firma una autoridad conocida')
        c = ssl.create_default_context()
        c.load_verify_locations(cadata=pem)
        _cadena.append(c)
    return _cadena[0]


def antiguas(sistema):
    """Las guías antiguas con copia, con la forma de las demás. Cada una se abre por su clave."""
    return [{'id': p[4], 's': 'u', 't': f'{p[1]} ({p[0]}, antigua)',
             'f': [['', f'{p[4]}-{x}.pdf'] for x in ('ER', 'RR') if x not in p[5:]]}
            for c in ('per', 'post', 'otras') for p in sistema.get(c, []) if p[4]]


def abrir(url, pdf):
    """Firma del documento si abre, False si el sitio dice que ya no existe."""
    pedido = urllib.request.Request(url, method='HEAD' if pdf else 'GET', headers={'User-Agent': AGENTE})
    try:
        with urllib.request.urlopen(pedido, timeout=60, context=contexto(url)) as r:
            if pdf:
                return 'pdf' in r.headers.get('Content-Type', '').lower() and r.headers.get('Content-Length', '?')
            secciones = re.findall(rb'data-id="(\d+)"', r.read())
            return bool(secciones) and f'{len(secciones)}-{zlib.crc32(b",".join(secciones)):x}'
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return False
        if e.code in (401, 403, 429):
            raise Rechazo(f'respondió {e.code}') from e
        raise SinRespuesta(f'respondió {e.code}') from e
    except OSError as e:
        raise SinRespuesta(str(getattr(e, 'reason', e))) from e


def direcciones(guia):
    base = FUENTES[guia['s']][1]
    if guia['s'] == 'n':
        return [(base + guia['id'][1:], False)]
    return [(base + f[1], True) for f in guia['f']]


def cambio(g, firma, firmas):
    """True cuando la firma nueva se ve por segunda vez seguida: una respuesta cortada no cuenta como cambio."""
    if '?' in firma:
        return False
    antes = firmas.setdefault(g['id'], [firma])
    if firma == antes[0]:
        del antes[1:]
        return False
    if antes[1:] != [firma]:
        antes[1:] = [firma]
        return False
    firmas[g['id']] = [firma]
    return True


def anotado(g):
    que = 'cambiaron las secciones de la guía' if g['s'] == 'n' else 'cambió el archivo'
    return {'tipo': 'actualizada', 'src': g['s'], 'id': g['id'], 't': g['t'], 'det': que, 'g': g['id']}


def revisar(guias, estado, hoy, reintentar=False, abrir=insistir, dormir=time.sleep, firmas=None, aparte=()):
    nuevas, cambiadas, firmas = [], [], {} if firmas is None else firmas
    for clave, (nombre, _, pausa, tope) in FUENTES.items():
        if clave in aparte:
            continue
        previo = estado['fuentes'].get(clave, {})
        if previo.get('estado') == 'rechazado' and not reintentar:
            print(f'{nombre}: rechazó la revisión el {previo["d"]}; no se consulta')
            continue
        visto = lambda g: max(estado['ok'].get(g['id'], ''), estado['mal'].get(g['id'], ''))
        turno = sorted((g for g in guias if g['s'] == clave), key=visto)[:tope]
        abiertas, final = 0, 'completa'
        try:
            for g in turno:
                partes = []
                for url, pdf in direcciones(g):
                    partes.append(abrir(url, pdf))
                    dormir(pausa)
                if all(partes):
                    if cambio(g, ','.join(map(str, partes)), firmas):
                        if clave == 'u':
                            nuevas.append(g['t'] + ': abre, pero el archivo cambió')
                        else:
                            cambiadas.append(anotado(g))
                    estado['ok'][g['id']] = hoy
                    estado['mal'].pop(g['id'], None)
                    abiertas += 1
                else:
                    if g['id'] not in estado['mal']:
                        nuevas.append(g['t'])
                    estado['mal'][g['id']] = hoy
        except Rechazo as e:
            final = 'rechazado'
            print(f'{nombre}: {e}; se detiene la revisión de este sitio')
        except SinRespuesta as e:
            final = 'sin respuesta'
            print(f'{nombre}: no se pudo comprobar ({e})')
        estado['fuentes'][clave] = {'d': hoy, 'estado': final, 'n': abiertas}
        print(f'{nombre}: {abiertas} de {len(turno)} guías abrieron')
    return nuevas, cambiadas


def revisar_complementos(docs, estado, hoy, abrir=abrir, dormir=time.sleep):
    """Los PDF de PRONAM a los que llevan los códigos QR de sus documentos."""
    nuevas, mal, (_, base, pausa, _) = [], estado.setdefault('com', {}), FUENTES['p']
    if estado['fuentes'].get('p', {}).get('estado') != 'completa':
        return nuevas
    for titulo, url in [(d[0], d[6]) for d in docs if d[6].startswith(base) and d[6].endswith('.pdf')]:
        try:
            abre = abrir(urllib.parse.quote(url, safe=':/%'), True)
        except (Rechazo, SinRespuesta) as e:
            print(f'Complementos: no se pudo comprobar ({e})')
            break
        if abre:
            mal.pop(url, None)
        else:
            if url not in mal:
                nuevas.append(titulo)
            mal[url] = hoy
        dormir(pausa)
    return nuevas


def aplicar(lectura, guias, estado, hoy, firmas):
    """Revisión hecha aparte: {"src":"i","ok":{guía: firma},"mal":[guía],"estado":"completa"}."""
    por_id, nuevas, cambiadas = {g['id']: g for g in guias}, [], []
    for i, firma in lectura['ok'].items():
        estado['ok'][i] = hoy
        estado['mal'].pop(i, None)
        if cambio(por_id[i], firma, firmas):
            cambiadas.append(anotado(por_id[i]))
    for i in lectura['mal']:
        if i not in estado['mal']:
            nuevas.append(por_id[i]['t'])
        estado['mal'][i] = hoy
    estado['fuentes'][lectura['src']] = {'d': hoy, 'estado': lectura['estado'], 'n': len(lectura['ok'])}
    return nuevas, cambiadas


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--reintentar', action='store_true', help='consulta también los sitios que rechazaron la revisión')
    p.add_argument('--lectura', help='archivo con una revisión hecha aparte')
    args = p.parse_args()
    estado, guias, hoy = H.leer('enlaces.json'), H.leer('guias.json'), H.hoy()
    listas, hist = H.leer('listas.json', {}), H.leer('historial.json')
    guias = H.con_detectadas(guias, hist)
    firmas = listas.setdefault('firmas', {})
    if args.lectura:
        nuevas, cambiadas = aplicar(json.load(open(args.lectura, encoding='utf-8')), guias, estado, hoy, firmas)
    else:
        nuevas, cambiadas = revisar(guias + antiguas(H.leer('sistema.json')), estado, hoy, args.reintentar, firmas=firmas, aparte=() if args.reintentar else ('i',))
        nuevas += revisar_complementos(H.leer('complementos.json', {'d': []})['d'], estado, hoy)
    H.anotar(hist, cambiadas, hoy)
    H.avisar(cambiadas)
    for nombre, datos in (('enlaces.json', estado), ('listas.json', listas), ('historial.json', hist)):
        H.guardar(nombre, datos)
    for c in cambiadas:
        print('Cambió:', c['t'])
    if nuevas:
        (H.RAIZ / 'rotos.txt').write_text('\n'.join(nuevas) + '\n', 'utf-8')
        print('Enlaces que dejaron de abrir:', *nuevas, sep='\n- ')


if __name__ == '__main__':
    sys.exit(main())
