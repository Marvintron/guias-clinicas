"""Páginas clave de un PDF: dónde empieza el diagnóstico, el tratamiento, cuándo referir, los algoritmos, los cuadros,
los medicamentos y los días de incapacidad. Salen del índice del documento, y solo cuentan si el título está de
verdad en esa página. Lo que no se puede comprobar no se guarda."""
import collections
import re

from indice import plano

# En orden: cada título del índice va a la primera clase que le quede.
CLASES = [
    ('r', r'\b(contra)?r?referencia\b(?!s)(?!.*bibliogr)|\bcuando referir\b|\bcriterios (tecnico|de envio)|\benvio a\b'),
    ('i', r'\bincapacidad'),
    ('a', r'\balgoritmos?\b|\bdiagramas? de flujo\b|\bflujogramas?\b'),
    ('m', r'^(cuadros?|tablas?|listado|lista)?( de)? ?(los )?(medicamentos|farmacos)\b|\bmedicamentos (indicados|mencionados)|\bcuadro basico'),
    ('c', r'\b(cuadros|tablas)\b|\bescalas\b(?!.*(evidencia|gradacion))|\bclasificacion o escalas\b'),
    ('s', r'\bvigilancia\b|\bseguimiento\b'),
    ('d', r'\bdiagnostic[oa]s?\b|\bdeteccion\b|\btamizaje\b'),
    ('t', r'\btratamiento\b|\bmanejo\b|\bterapeutic[oa]\b|\bterapia\b'),
]
NO = re.compile(r'preguntas|protocolo|busqueda|evidencia|justificacion|proposito|objetivo|antecedentes|definicion|autores|bibliogra|glosario|gradacion|clasificacion$|actualizacion|agradec|comite|abreviatura|conceptos')
RENGLON = re.compile(r'^\s*((?:\d+[.]?)*)\s*(\S.*?)\s*[.…_·\s]{4,}\s*(\d{1,3})\s*$')


def limpio(t):
    return re.sub(r'[^a-z0-9]+', ' ', plano(t)).strip()


def del_indice(pags):
    """[(título, página que dice)] del índice, y la última página que ocupa."""
    salida, ultima = [], 0
    for n, p in enumerate(pags[:14], 1):
        r = [m for m in map(RENGLON.match, p.split('\n')) if m]
        if len(r) >= 5 or salida and ultima == n - 1 and len(r) >= 3:
            salida += [(m[2], int(m[3])) for m in r]
            ultima = n
    return salida, ultima


def esta(titulo, pagina):
    """¿El título encabeza algo en esta página? Tiene que ocupar el principio de un renglón, solo o casi solo."""
    t = limpio(titulo)
    for x in pagina.split('\n'):
        x = re.sub(r'^(\d+ )+', '', limpio(x))
        if x and (x == t or len(t) > 12 and (x.startswith(t) and len(x) < len(t) + 12 or t.startswith(x) and len(x) > max(10, len(t) * .5))):
            return True
    return False


def claves(pags):
    """{clase: página del PDF}"""
    indice, fin = del_indice(pags)
    if not indice:
        return {}
    # El número impreso puede ir corrido respecto al del PDF: se usa la diferencia que cumplen más títulos.
    votos = collections.Counter()
    for t, p in indice:
        for d in range(-6, 13):
            if fin < p + d <= len(pags) and len(limpio(t)) > 5 and esta(t, pags[p + d - 1]):
                votos[d] += 1
    if not votos or votos.most_common(1)[0][1] < 3:
        return {}
    corrido, salida = votos.most_common(1)[0][0], {}
    for t, p in indice:
        n = limpio(t)
        if NO.search(n):
            continue
        clase = next((c for c, r in CLASES if re.search(r, n)), None)
        if not clase or clase in salida:
            continue
        pagina = next((p + corrido + d for d in (0, 1, -1) if fin < p + corrido + d <= len(pags) and esta(t, pags[p + corrido + d - 1])), None)
        if pagina:
            salida[clase] = pagina
    return salida
