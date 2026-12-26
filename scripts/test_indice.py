import json
import pathlib
import random
import tempfile
import unittest

import indice as x


class Indice(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.idx = pathlib.Path(t.name)
        x.construir(self.idx, [(0, 0, 3, ['Asma grave', 'Uso de ICS en el asma', 'Bibliografía. Asma']), (0, 1, 0, ['Asma']), (1, 0, 0, ['Dengue'])])

    def test_ida_y_vuelta(self):
        random.seed(3)
        datos = [(f'p{i:03}', [(d, sorted(random.sample(range(1, 900), 5))) for d in sorted(random.sample(range(1200), 4))]) for i in range(50)]
        self.assertEqual(list(x.decodificar(x.codificar(datos))), datos)

    def test_guarda_todas_las_paginas_de_todos_los_archivos(self):
        self.assertEqual(x.donde(self.idx, 'asma'), {(0, 0): [1, 2, 3], (0, 1): [1]})
        self.assertEqual(x.donde(self.idx, 'ics'), {(0, 0): [2]})
        self.assertEqual(json.loads((self.idx / '_.json').read_text())['docs'], [[0, 0, 3, 3], [0, 1, 0, 1], [1, 0, 0, 1]])

    def test_agregar_no_toca_los_cubos_y_repetir_no_duplica(self):
        antes = {f.name for f in self.idx.glob('*.bin')}
        for _ in range(3):
            x.agregar(self.idx, 2, [(0, 0, ['Asma infantil', 'Dengue'])])
        self.assertEqual(x.donde(self.idx, 'dengue'), {(1, 0): [1], (2, 0): [2]})
        self.assertTrue(antes < {f.name for f in self.idx.glob('*.bin')})
        self.assertEqual(len(list(self.idx.glob('*.bin'))), len(antes) + 1)

    def test_cambiar_una_guia_quita_lo_anterior(self):
        x.agregar(self.idx, 0, [(0, 0, ['Asma leve'])])
        self.assertEqual(x.donde(self.idx, 'asma'), {(0, 0): [1]})
        self.assertEqual(x.donde(self.idx, 'grave'), {})
        x.compactar(self.idx)
        g = json.loads((self.idx / '_.json').read_text())
        self.assertEqual((len(g['docs']), g['mas']), (2, []))
        self.assertEqual((x.donde(self.idx, 'asma'), x.donde(self.idx, 'dengue')), ({(0, 0): [1]}, {(1, 0): [1]}))

    def test_muchas_agregadas_se_juntan(self):
        for i in range(2, x.TOPE + 3):
            x.agregar(self.idx, i, [(0, 0, [f'Tema numero{"abcdefghijklmnopq"[i]}'])])
        g = json.loads((self.idx / '_.json').read_text())
        self.assertLess(len(g['mas']), x.TOPE)
        self.assertEqual(len(x.donde(self.idx, 'tema')), x.TOPE + 1)

    def test_los_dos_indices_no_se_borran_entre_si(self):
        x.construir(self.idx, [('SSA-1', 0, 0, ['Asma antigua'])], 'ant')
        x.agregar(self.idx, 5, [(0, 0, ['Asma'])])
        self.assertEqual(x.donde(self.idx, 'antigua', 'ant'), {('SSA-1', 0): [1]})
        self.assertEqual(len(x.donde(self.idx, 'asma')), 3)
        self.assertTrue(all(n.startswith('a-') for _, n in json.loads((self.idx / 'ant.json').read_text())['cubos']))


if __name__ == '__main__':
    unittest.main()
