"""Historial de cambios de las listas oficiales, compartido por las dos revisiones."""
import datetime
import json
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parent.parent
NOMBRE = {'i': 'IMSS', 'n': 'Catálogo nacional', 'p': 'PRONAM', 'b': 'IMSS-Bienestar'}
TIPO = {'nueva': 'Nueva', 'actualizada': 'Actualizada', 'retirada': 'Ya no está en la lista', 'seccion': 'Sección'}


def hoy():
    """Fecha del centro de México, UTC-6 todo el año."""
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=6)).date().isoformat()


def leer(nombre, vacio=None):
    p = RAIZ / nombre
    return json.loads(p.read_text('utf-8')) if p.exists() else vacio


def guardar(nombre, datos):
    (RAIZ / nombre).write_text(json.dumps(datos, ensure_ascii=False, separators=(',', ':')), 'utf-8')


def anotar(historial, cambios, dia):
    """Agrega los cambios a la revisión del día. Nada de lo ya escrito se borra."""
    if not cambios:
        return
    revisiones = historial['revisiones']
    if not revisiones or revisiones[-1]['d'] != dia:
        revisiones.append({'d': dia, 'cambios': []})
    revisiones[-1]['cambios'] += [c for c in cambios if c not in revisiones[-1]['cambios']]


def avisar(cambios):
    """Texto del aviso por correo. El flujo de GitHub lo manda si existe el archivo."""
    if not cambios:
        return
    with open(RAIZ / 'cambios.txt', 'a', encoding='utf-8') as f:
        for c in cambios:
            f.write(f"- {TIPO[c['tipo']]}, {NOMBRE[c['src']]}: {c['t']}" + (f" ({c['det']})" if c.get('det') else '') + '\n')
