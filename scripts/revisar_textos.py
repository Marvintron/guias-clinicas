#!/usr/bin/env python3
"""Revisa si cambió la redacción de las recomendaciones del catálogo nacional.

  python3 scripts/revisar_textos.py             lee las 62 secciones que llevan más tiempo sin revisarse
  python3 scripts/revisar_textos.py --base DIR  toma como punto de partida las secciones ya guardadas en DIR

La revisión de enlaces nota cuando una guía gana o pierde secciones, pero no cuando cambia lo que
dicen. textos.json guarda, por sección, una firma del texto y la fecha en que se leyó; el texto no se
guarda. Un cambio cuenta cuando se ve dos días seguidos, y queda en historial.json con su guía.
Con una consulta cada 10 segundos, todo el catálogo se recorre en un mes.
"""
import argparse
import html
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request
import zlib

import historial as H
from revisar_enlaces import AGENTE, Rechazo, SinRespuesta

SECCION = 'https://gpc.salud.gob.mx/DDIMBE/DDIMBE/ObtenerContenidoSeccion?id='
PAUSA, POR_DIA = 10, 62
NOMBRES = ['recomendaciones clave', 'recomendaciones', 'buena práctica', 'evidencias']


def firma(pagina):
    """Firma del texto que se lee, sin formato: cambiar el diseño no cuenta."""
    t = re.sub(r'\W+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', pagina))).strip().lower()
    return f'{zlib.crc32(t.encode()):x}' if len(t) > 20 else ''


def abrir(seccion):
    pedido = urllib.request.Request(SECCION + str(seccion), headers={'User-Agent': AGENTE})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            raise Rechazo(f'respondió {e.code}') from e
        raise SinRespuesta(f'respondió {e.code}') from e
    except OSError as e:
        raise SinRespuesta(str(getattr(e, 'reason', e))) from e


def secciones(contenido, guias):
    """Número de sección -> (guía, pregunta, qué es), sin las guías ya reemplazadas."""
    vigentes = {g['id'][1:]: g for g in guias if g['s'] == 'n' and not g.get('rep')}
    return {str(n): (vigentes[i], q[0], NOMBRES[k]) for i, c in contenido.items() if i in vigentes
            for _, qs in c['sec'] for q in qs for k, n in enumerate(q[1:5]) if n}


def revisar(todas, textos, hoy, abrir=abrir, dormir=time.sleep, tope=POR_DIA):
    """Actualiza `textos` y devuelve las secciones que cambiaron: {guía: [(sección, pregunta, qué es)]}."""
    for n in [n for n in textos if n not in todas]:
        del textos[n]
    # Primero las que ayer se vieron distintas, para confirmarlas; luego las más atrasadas.
    turno = sorted(todas, key=lambda n: (len(textos.get(n, [])) < 3, textos.get(n, ['', ''])[1], int(n)))[:tope]
    cambios, leidas, fallas = {}, 0, 0
    for n in turno:
        try:
            nueva = firma(abrir(n))
        except Rechazo as e:
            print(f'Textos del catálogo: {e}; se detiene la revisión')
            break
        except SinRespuesta as e:
            print(f'Textos del catálogo: no se pudo leer {n} ({e})')
            fallas += 1  # el certificado del sitio falla a ratos: solo tres seguidas detienen la revisión
            if fallas == 3:
                break
            dormir(60)
            continue
        finally:
            dormir(PAUSA)
        fallas = 0
        if not nueva:
            continue
        leidas += 1
        antes = textos.get(n)
        if not antes or nueva == antes[0]:
            textos[n] = [nueva, hoy]
        elif antes[2:] == [nueva] and antes[1] != hoy:
            textos[n] = [nueva, hoy]
            g, pregunta, que = todas[n]
            cambios.setdefault(g['id'], (g, []))[1].append((int(n), pregunta, que))
        else:
            textos[n] = [antes[0], hoy, nueva]
    print(f'Textos del catálogo: {leidas} de {len(turno)} secciones leídas')
    return cambios


def anotar(cambios):
    """Un renglón de historial por guía, con lo que cambió."""
    salida = []
    for g, partes in cambios.values():
        por_pregunta = {}
        for _, pregunta, que in partes:
            por_pregunta.setdefault(pregunta, []).append(que)
        det = 'cambió la redacción en ' + '; '.join(f'{p} ({", ".join(q)})' for p, q in por_pregunta.items())
        salida.append({'tipo': 'actualizada', 'src': 'n', 'id': g['id'][1:], 't': g['t'], 'det': det, 'g': g['id'], 'secs': [p[0] for p in partes]})
    return salida


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--base', type=pathlib.Path, help='carpeta con las secciones ya guardadas, NUMERO.html')
    a = p.parse_args()
    textos, hist, hoy = H.leer('textos.json', {}), H.leer('historial.json'), H.hoy()
    todas = secciones(H.leer('contenido.json'), H.leer('guias.json'))
    if a.base:
        for f in a.base.glob('*.html'):
            if f.stem in todas and f.stem not in textos and (x := firma(f.read_text('utf-8', 'replace'))):
                textos[f.stem] = [x, H.hoy()]
        print(f'{len(textos)} de {len(todas)} secciones con punto de partida')
    else:
        cambios = anotar(revisar(todas, textos, hoy))
        H.anotar(hist, cambios, hoy)
        H.avisar(cambios)
        H.guardar('historial.json', hist)
        for c in cambios:
            print('-', c['t'] + ':', c['det'])
    H.guardar('textos.json', textos)


if __name__ == '__main__':
    sys.exit(main())
