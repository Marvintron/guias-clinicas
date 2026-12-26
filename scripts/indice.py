"""Índice de palabras de las guías: en qué páginas de cada documento sale cada palabra. No guarda frases ni texto.

idx/_.json (y idx/ant.json, el de las guías anteriores, e idx/ref.json, el de los materiales de referencia) dice qué hay:
  docs   [[guía, archivo, primera página de la bibliografía o 0, páginas], ...]; 0 si ese documento ya se cambió
  cubos  [[primera palabra, archivo], ...]: las palabras en orden alfabético, repartidas en archivos parecidos
  mas    archivos con las guías agregadas después; la búsqueda los lee junto con los cubos
  com    palabras que salen en casi todas las guías
  kb     cuánto ocupan juntos los archivos

Cada archivo es idx/HUELLA.bin, comprimido con gzip. El nombre depende de lo que contiene, así que el aparato lo
guarda una vez y no lo vuelve a pedir. Adentro, por palabra: la palabra, un byte 0, cuántos bytes siguen y, por
documento, cuánto avanza el número de documento, cuántas páginas son y cuánto avanza cada página. Los números usan
siete bits por byte y el octavo dice si sigue otro.
"""
import collections
import gzip
import hashlib
import json
import re
import unicodedata

VACIAS = set('para como este esta estos estas entre desde hasta sobre cuando donde tambien pero sino cada otro otra otros otras mismo misma segun durante dentro ante bajo cual cuales quien sean sera debe deben puede pueden the and for with from that were was are this which have has than not between among study using treatment patients clinical'.split())
CORTAS = {'pie', 'ojo', 'tos', 'voz', 'sed', 'sal', 'luz', 'gen'}
TAMANO = 130_000  # bytes de un cubo sin comprimir; comprimido queda cerca de la mitad
TOPE = 12  # guías agregadas aparte antes de volver a juntar todo


def sin_acentos(t):
    return ''.join(c for c in unicodedata.normalize('NFD', t) if not unicodedata.combining(c))


def plano(t):
    return sin_acentos(t.lower())


def palabras(pags):
    """palabra -> [páginas], en orden."""
    salida = collections.defaultdict(list)
    for n, p in enumerate(pags, 1):
        # Una palabra corta cuenta si es de la lista o si la guía la escribe en mayúsculas, como sigla.
        siglas = {w.lower() for w in re.findall(r'\b[A-ZÁÉÍÓÚÑ][A-Z0-9ÁÉÍÓÚÑ]{2}\b', p)}
        for w in set(re.findall(r'[a-z][a-z0-9]{2,}', re.sub(r'-\n\s*', '', plano(p)))):
            if len(w) < 26 and w not in VACIAS and (len(w) > 3 or w in CORTAS or w in siglas):
                salida[w].append(n)
    return salida


def _numero(x, b):
    while x > 127:
        b.append(x & 127 | 128)
        x >>= 7
    b.append(x)


def codificar(datos):
    """[(palabra, [(documento, [páginas])])] en orden -> bytes."""
    todo = bytearray()
    for w, docs in datos:
        b, antes = bytearray(), 0
        for d, ps in docs:
            _numero(d - antes, b)
            _numero(len(ps), b)
            antes, p0 = d, 0
            for p in ps:
                _numero(p - p0, b)
                p0 = p
        todo += w.encode() + b'\0'
        _numero(len(b), todo)
        todo += b
    return bytes(todo)


def decodificar(b):
    i = 0

    def numero():
        nonlocal i
        x = s = 0
        while True:
            c = b[i]
            i += 1
            x |= (c & 127) << s
            s += 7
            if c < 128:
                return x
    while i < len(b):
        j = b.index(0, i)
        w, i = b[i:j].decode(), j + 1
        fin = numero()
        fin += i
        docs, d = [], 0
        while i < fin:
            d += numero()
            ps, p = [], 0
            for _ in range(numero()):
                p += numero()
                ps.append(p)
            docs.append((d, ps))
        yield w, docs


def _guardar(idx, b, cual='_'):
    # Los de las guías anteriores empiezan con «a-»: no forman parte de la copia para usar sin internet.
    # Los de los materiales de referencia empiezan con «r-» y sí forman parte.
    nombre = {'ant': 'a-', 'ref': 'r-'}.get(cual, '') + hashlib.sha1(b).hexdigest()[:10]
    (idx / f'{nombre}.bin').write_bytes(gzip.compress(b, 9, mtime=0))
    return nombre


def _leer(idx, nombre):
    return decodificar(gzip.decompress((idx / f'{nombre}.bin').read_bytes()))


def _general(idx, cual):
    return json.loads((idx / f'{cual}.json').read_text('utf-8'))


def _archivos(g):
    return [*(x[1] for x in g['cubos']), *g['mas']]


def _poner(idx, cual, g):
    g['kb'] = sum((idx / f'{n}.bin').stat().st_size for n in _archivos(g)) // 1024
    (idx / f'{cual}.json').write_text(json.dumps(g, ensure_ascii=False, separators=(',', ':')), 'utf-8')


def limpiar(idx):
    """Borra los archivos que ningún índice usa."""
    usa = {n for c in ('_', 'ant', 'ref') if (idx / f'{c}.json').exists() for n in _archivos(_general(idx, c))}
    for f in idx.glob('*.bin'):
        if f.stem not in usa:
            f.unlink()


def escribir(idx, docs, datos, cual='_'):
    """Índice completo. datos: {palabra: [(documento, [páginas])]}."""
    guias = [x[0] for x in docs]
    n, com = len(set(guias)), []
    cubos, grupo, tam = [], [], 0
    for w in sorted(datos):
        if len({guias[d] for d, _ in datos[w]}) > n * .62:
            com.append(w)
        x = (w, datos[w])
        largo = len(codificar([x]))
        if grupo and tam + largo > TAMANO:
            cubos.append([grupo[0][0], _guardar(idx, codificar(grupo), cual)])
            grupo, tam = [], 0
        grupo.append(x)
        tam += largo
    if grupo:
        cubos.append([grupo[0][0], _guardar(idx, codificar(grupo), cual)])
    _poner(idx, cual, {'docs': docs, 'cubos': cubos, 'mas': [], 'com': com if n > 20 else []})
    limpiar(idx)


def construir(idx, textos, cual='_'):
    """textos: [(guía, archivo, primera página de la bibliografía o 0, [páginas])]."""
    datos = collections.defaultdict(list)
    for d, (_, _, _, pags) in enumerate(textos):
        for w, ps in palabras(pags).items():
            datos[w].append((d, ps))
    escribir(idx, [[g, a, bib, len(pags)] for g, a, bib, pags in textos], datos, cual)


def compactar(idx, cual='_'):
    """Junta en los cubos las guías agregadas aparte y quita lo que ya no vale."""
    g, datos = _general(idx, cual), collections.defaultdict(list)
    quedan = [d for d, x in enumerate(g['docs']) if x]
    nuevo = {d: i for i, d in enumerate(quedan)}
    for n in _archivos(g):
        for w, docs in _leer(idx, n):
            datos[w] += [(nuevo[d], ps) for d, ps in docs if d in nuevo]
    escribir(idx, [g['docs'][d] for d in quedan], {w: sorted(x) for w, x in datos.items() if x}, cual)


def agregar(idx, guia, textos, cual='_'):
    """Pone o cambia una guía sin tocar los cubos. textos: [(archivo, bibliografía, [páginas])]."""
    g = _general(idx, cual)
    g['docs'] = [0 if x and x[0] == guia else x for x in g['docs']]
    datos = collections.defaultdict(list)
    for a, bib, pags in textos:
        for w, ps in palabras(pags).items():
            datos[w].append((len(g['docs']), ps))
        g['docs'].append([guia, a, bib, len(pags)])
    g['mas'].append(_guardar(idx, codificar(sorted(datos.items())), cual))
    # Los archivos de una guía que se cambió otra vez ya no aportan nada.
    g['mas'] = [n for n in g['mas'] if any(g['docs'][d] for _, docs in _leer(idx, n) for d, _ in docs)]
    _poner(idx, cual, g)
    if len(g['mas']) > TOPE:
        compactar(idx, cual)
    else:
        limpiar(idx)


def donde(idx, palabra, cual='_'):
    """{(guía, archivo): [páginas]}: para pruebas y consultas."""
    g, salida = _general(idx, cual), {}
    cubo = [n for w, n in g['cubos'] if w <= palabra][-1:]
    for n in [*cubo, *g['mas']]:
        for w, docs in _leer(idx, n):
            if w == palabra:
                salida.update({tuple(g['docs'][d][:2]): ps for d, ps in docs if g['docs'][d]})
    return salida
