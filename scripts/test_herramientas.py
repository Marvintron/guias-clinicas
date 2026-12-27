"""Comprueba herramientas.json: fechas, listas por servicio y unidades."""
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
H = json.loads((RAIZ / 'herramientas.json').read_text(encoding='utf-8'))
GUIAS = {g['id']: g for g in json.loads((RAIZ / 'guias.json').read_text(encoding='utf-8'))}
EDAD = re.compile(r'^(\d+m)?(\d+d)?$')


def dias(e):
    m = re.match(r'(?:(\d+)m)?(?:(\d+)d)?$', e)
    return int(m[1] or 0) * 30.44 + int(m[2] or 0)


class Herramientas(unittest.TestCase):
    def test_fuentes(self):
        fuentes = [f for x in H['emb'] + H['nin'] for f in x[5]] + [f for x in H['emx'] for f in x[2]]
        self.assertTrue(all(x[5] for x in H['emb'] + H['nin']))
        for guia, pagina in fuentes:
            self.assertIn(guia, GUIAS)
            self.assertGreater(pagina, 0)

    def test_semanas(self):
        for _, que, a, z, *_ in H['emb']:
            for s, d in [a] + ([z] if z else []):
                self.assertTrue(0 <= s <= 42 and 0 <= d <= 6, que)
            if z:
                self.assertLess(a, z, que)

    def test_edades(self):
        for _, que, a, z, *_ in H['nin']:
            self.assertTrue(a and EDAD.match(a), que)
            if z:
                self.assertTrue(EDAD.match(z) and dias(a) < dias(z), que)

    def test_listas(self):
        for clave, nombre, ids in H['serv']:
            self.assertRegex(clave, r'^[a-z]+$')
            self.assertEqual(len(ids), len(set(ids)), nombre)
            for i in ids:
                self.assertIn(i, GUIAS, nombre)

    def test_unidades(self):
        for clave, nombre, unidades in H['uni']:
            self.assertGreater(len(unidades), 1, nombre)
            self.assertTrue(all(u[1] > 0 for u in unidades), nombre)


if __name__ == '__main__':
    unittest.main()
