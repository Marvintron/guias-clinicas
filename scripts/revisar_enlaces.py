#!/usr/bin/env python3
"""Revisa cada día, despacio, que abran los enlaces oficiales de las guías.

Escribe enlaces.json:
  ok       guía -> última fecha en que abrieron todos sus archivos
  mal      guía -> fecha en que el sitio respondió que un archivo ya no existe
  fuentes  resultado de la última revisión de cada sitio

Si un sitio rechaza la consulta (403 o 429) se deja de consultar y no se vuelve
a intentar hasta que alguien lo pida a mano con --reintentar. Un sitio que falla
nunca cuenta como enlace roto: lo que no se pudo comprobar se queda como estaba.
"""
import argparse
import datetime
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
AGENTE = 'revision-de-enlaces-de-guias/1.0'
FUENTES = {
    # clave: (nombre, base, pausa en segundos, guías por día)
    'p': ('PRONAM', 'https://pronamsalud.csg.gob.mx/', 5, 13),
    'b': ('IMSS-Bienestar', 'https://imssbienestar.gob.mx/assets/doc/transparencia/coordinaciones/', 10, 22),
    'n': ('Catálogo nacional', 'https://gpc.salud.gob.mx/DDIMBE/DDIMBE/ContenidoGuia?DocumentoID=', 10, 24),
    'i': ('IMSS', 'https://www.imss.gob.mx/sites/all/statics/guiasclinicas/', 10, 35),
}


class Rechazo(Exception):
    """El sitio pidió no seguir."""


class SinRespuesta(Exception):
    """No se pudo comprobar: caída, certificado, tiempo agotado."""


def abrir(url, pdf):
    """True si abre, False si el sitio dice que ya no existe."""
    pedido = urllib.request.Request(url, method='HEAD' if pdf else 'GET', headers={'User-Agent': AGENTE})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            if pdf:
                return 'pdf' in r.headers.get('Content-Type', '').lower()
            return b'data-id=' in r.read()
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


def revisar(guias, estado, hoy, reintentar=False, abrir=abrir, dormir=time.sleep):
    nuevas = []
    for clave, (nombre, _, pausa, tope) in FUENTES.items():
        previo = estado['fuentes'].get(clave, {})
        if previo.get('estado') == 'rechazado' and not reintentar:
            print(f'{nombre}: rechazó la revisión el {previo["d"]}; no se consulta')
            continue
        visto = lambda g: max(estado['ok'].get(g['id'], ''), estado['mal'].get(g['id'], ''))
        turno = sorted((g for g in guias if g['s'] == clave), key=visto)[:tope]
        abiertas, final = 0, 'completa'
        try:
            for g in turno:
                bien = True
                for url, pdf in direcciones(g):
                    bien = abrir(url, pdf) and bien
                    dormir(pausa)
                if bien:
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
    return nuevas


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--reintentar', action='store_true', help='consulta también los sitios que rechazaron la revisión')
    args = p.parse_args()
    archivo = RAIZ / 'enlaces.json'
    estado = json.loads(archivo.read_text('utf-8'))
    guias = json.loads((RAIZ / 'guias.json').read_text('utf-8'))
    # Fecha del centro de México, UTC-6 todo el año.
    hoy = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=6)).date().isoformat()
    nuevas = revisar(guias, estado, hoy, args.reintentar)
    archivo.write_text(json.dumps(estado, ensure_ascii=False, separators=(',', ':')), 'utf-8')
    if nuevas:
        (RAIZ / 'rotos.txt').write_text('\n'.join(nuevas) + '\n', 'utf-8')
        print('Enlaces que dejaron de abrir:', *nuevas, sep='\n- ')


if __name__ == '__main__':
    sys.exit(main())
