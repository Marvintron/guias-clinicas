#!/usr/bin/env python3
"""Guarda lo que leyó scripts/revisar_imss.js en el portal del IMSS.

  python3 scripts/aplicar_imss.py resultado.json

El resultado trae solo las diferencias con listas.json: guías nuevas (add), con cambios
(mod) y ausentes (del), el menú de categorías (secs) y los archivos revisados (ok, mal).
Con ellas se arma la lectura completa y se aplica con las mismas reglas que las demás
fuentes. Una lista incompleta no se aplica.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

import historial as H

AQUI = pathlib.Path(__file__).resolve().parent


def lista_leida(r, antes):
    """Lista completa del IMSS a partir de la anterior y las diferencias; None si no se terminó de leer."""
    if not r['lista'] or not r['secs']:
        return None
    docs = {i: d for i, d in antes['docs'].items() if i not in r['del']}
    for i, d in {**r['mod'], **r['add']}.items():
        docs[i] = {**docs.get(i, {'c': []}), **d}
    if len(docs) != r['lista']:
        return None
    return {'src': 'i', 'docs': docs, 'secs': r['secs']}


def enlaces_leidos(r):
    estado = 'completa' if r['fin'] == 'completa' else 'rechazado' if 'respondió 4' in r['fin'] or 'rechazo' in r['fin'] else 'sin respuesta'
    return {'src': 'i', 'ok': r['ok'], 'mal': r['mal'], 'estado': estado}


def aplicar(guion, lectura):
    with tempfile.NamedTemporaryFile('w', suffix='.json', encoding='utf-8') as f:
        json.dump(lectura, f, ensure_ascii=False)
        f.flush()
        subprocess.run([sys.executable, AQUI / guion, '--lectura', f.name], check=True)


def main():
    r = json.load(open(sys.argv[1], encoding='utf-8'))
    lista = lista_leida(r, H.leer('listas.json', {})['i'])
    if lista:
        aplicar('revisar_listas.py', lista)
    elif r['secs']:
        print('Lista del IMSS: no se leyó completa; no se aplica')
    # El día de la lista no se revisan archivos.
    if r['ok'] or r['mal'] or r['fin'] != 'completa':
        aplicar('revisar_enlaces.py', enlaces_leidos(r))


if __name__ == '__main__':
    main()
