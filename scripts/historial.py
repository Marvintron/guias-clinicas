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


def con_detectadas(guias, historial):
    """Las guías del buscador más las que se detectaron después y aún no tienen resumen."""
    todas = {g['id']: g for g in guias}
    suyas = set(todas)
    for revision in historial['revisiones']:
        for c in revision['cambios']:
            g = todas.get(c.get('g') or c.get('e', {}).get('id'))
            if c.get('e') and not g:
                g = todas[c['e']['id']] = {**c['e'], 'f': list(c['e'].get('f', []))}
            elif g and g['id'] not in suyas and 'f' in g:
                g['f'] += [f for f in [*c.get('e', {}).get('f', []), *([c['mas']] if c.get('mas') else [])] if f not in g['f']]
    return list(todas.values())


def anotar(historial, cambios, dia):
    """Agrega los cambios a la revisión del día. Nada de lo ya escrito se borra."""
    if not cambios:
        return
    revisiones = historial['revisiones']
    if not revisiones or revisiones[-1]['d'] != dia:
        revisiones.append({'d': dia, 'cambios': []})
    revisiones[-1]['cambios'] += [c for c in cambios if c not in revisiones[-1]['cambios']]


def avisar(cambios, guias=()):
    """Texto del aviso por correo. El flujo de GitHub lo manda si existe el archivo."""
    if not cambios:
        return
    por_id = {g['id']: g for g in guias}
    nombre = lambda i: ', '.join(x for x in (por_id[i].get('k'), por_id[i]['t']) if x)
    with open(RAIZ / 'cambios.txt', 'a', encoding='utf-8') as f:
        for c in cambios:
            f.write(f"- {TIPO[c['tipo']]}, {NOMBRE[c['src']]}: {c['t']}" + (f" ({c['det']})" if c.get('det') else '') + '\n')
            for que, lista in (('Reemplaza a', c.get('sus', [])), ('Puede reemplazar a, falta confirmarlo:', c.get('pos', [])), ('Del mismo tema, hay que ver si la reemplaza:', c.get('tem', []))):
                f.writelines(f'  {que} {nombre(i)}\n' for i in lista if i in por_id)
