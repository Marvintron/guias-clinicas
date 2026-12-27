import json
import pathlib
import re
import unittest

from claves import claves

REPO = pathlib.Path(__file__).resolve().parent.parent
INDICE = '''Índice
1. Preguntas a responder ........ 3
2. Diagnóstico clínico .......... 4
3. Tratamiento farmacológico .... 5
4. Criterios de referencia ...... 6
5. Días de incapacidad .......... 7
6. Algoritmos ................... 8'''


def paginas(corrido):
    cuerpo = ['1. Preguntas a responder', '2. Diagnóstico clínico\nTexto', '3. Tratamiento farmacológico', '4. Criterios de referencia', 'Otra cosa', '6. Algoritmos']
    return ['Portada', INDICE, *['Relleno'] * corrido, *cuerpo]


class Claves(unittest.TestCase):
    def test_solo_guarda_lo_que_esta_en_la_pagina(self):
        # "Días de incapacidad" viene en el índice, pero no en su página.
        self.assertEqual(claves(paginas(0)), {'d': 4, 't': 5, 'r': 6, 'a': 8})

    def test_numeracion_corrida(self):
        self.assertEqual(claves(paginas(2)), {'d': 6, 't': 7, 'r': 8, 'a': 10})

    def test_sin_indice(self):
        self.assertEqual(claves(['Diagnóstico', 'Tratamiento']), {})


class Datos(unittest.TestCase):
    def setUp(self):
        self.lee = lambda n: json.loads((REPO / n).read_text('utf-8'))
        self.guias = {g['id']: g for g in self.lee('guias.json')}

    def test_claves_publicadas(self):
        for i, k in self.lee('claves.json').items():
            self.assertIn(i, self.guias)
            self.assertLessEqual(set(k), set('riamcsdt'), i)
            self.assertTrue(all(isinstance(p, int) and p > 0 for p in k.values()), i)

    def test_comparaciones_publicadas(self):
        for p in self.lee('comparadas.json'):
            for i in (p['a'], p['b']):
                self.assertIn(i, self.guias)
                self.assertNotIn('rep', self.guias[i], p['t'])
            for tema, a, b, practica, ra, rb in p['x']:
                self.assertTrue(tema and a and b, p['t'])
                self.assertFalse(re.search(r'\d\s*(mg|mcg|µg|ml|g|UI)\b', a + b + practica), tema)
                for ref, i in ((ra, p['a']), (rb, p['b'])):
                    catalogo = self.guias[i]['s'] == 'n'
                    self.assertTrue(all(isinstance(r, list) if catalogo else isinstance(r, int) for r in ref), tema)

    def test_cada_codigo_qr_tiene_su_enlace(self):
        q, c = self.lee('pruebas/codigos_qr.json'), self.lee('complementos.json')
        base = 'https://pronamsalud.csg.gob.mx/'
        lugar = {f[1]: (g['id'], i) for g in self.guias.values() if g['s'] == 'p' for i, f in enumerate(g['f'])}
        for archivo, pagina, texto in q['codigos']:
            u = texto.lstrip('\ufeff')
            u = base + q['cortos'][u] if u in q['cortos'] else u if u.startswith('http') else 'https://' + u
            guia, n = lugar[archivo]
            if lugar.get(u.removeprefix(base), ('',))[0] == guia:
                continue  # el código que lleva al protocolo de la misma infografía
            puestos = {c['d'][k][6]: donde for k, donde in c['g'][guia]}
            self.assertIn([n, pagina], puestos.get(u, []), f'{archivo}, página {pagina}: {u}')

    def test_materiales_de_referencia(self):
        c = self.lee('complementos.json')
        base = 'https://pronamsalud.csg.gob.mx/'
        fichas = {d[6].removeprefix(base): d for d in c['d']}
        for archivo, _, _, paginas in self.lee('idx/ref.json')['docs']:
            self.assertIn(archivo, fichas)
            self.assertEqual(paginas, fichas[archivo][4], archivo)
        citados = {k for l in c['g'].values() for k, _ in l}
        for i, d in enumerate(c['d']):
            enlaces = [d[6]] if d[6] else [u for _, u in d[10]] if len(d) > 10 else []
            self.assertTrue(all(u.startswith('https://') for u in enlaces), d[0])
            self.assertIn(i, citados, d[0])
            if len(d) > 9 and d[9]:  # para pacientes: se puede mandar el enlace
                self.assertTrue(enlaces, d[0])
        # Los códigos que vienen dentro de esos materiales también tienen su enlace.
        puestos = {d[6] for d in c['d']}
        for archivo, pagina, u in self.lee('pruebas/codigos_qr.json')['dentro']:
            self.assertIn(u, puestos, f'{archivo}, página {pagina}')
        for guia, lista in c['g'].items():
            self.assertIn(guia, self.guias)
            self.assertEqual(len({k for k, _ in lista}), len(lista), guia)
            for _, donde in lista:
                for lugar in donde if isinstance(donde, list) else []:
                    self.assertEqual(isinstance(lugar[0], str), self.guias[guia]['s'] == 'n', guia)


if __name__ == '__main__':
    unittest.main()
