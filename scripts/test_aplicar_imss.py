import unittest

import aplicar_imss as a

ANTES = {'docs': {'1': {'t': 'Uno', 'f': {'1GER.pdf': 10}, 'c': ['Pediatría']}, '2': {'t': 'Dos', 'f': {}, 'c': ['Urología']}}, 'secs': ['Pediatría', 'Urología']}


def lectura(**x):
    return {'fin': 'completa', 'ok': {}, 'mal': [], 'add': {}, 'mod': {}, 'del': [], 'secs': ['Pediatría', 'Urología'], 'lista': 2, **x}


class Imss(unittest.TestCase):
    def test_sin_cambios(self):
        self.assertEqual(a.lista_leida(lectura(), ANTES)['docs'], ANTES['docs'])

    def test_diferencias(self):
        r = lectura(add={'3': {'t': 'Tres', 'f': {}}}, mod={'1': {'t': 'Uno', 'f': {'1GER.pdf': 12}}}, **{'del': ['2']})
        self.assertEqual(a.lista_leida(r, ANTES)['docs'], {
            '1': {'t': 'Uno', 'f': {'1GER.pdf': 12}, 'c': ['Pediatría']}, '3': {'t': 'Tres', 'f': {}, 'c': []}})

    def test_lista_incompleta(self):
        self.assertIsNone(a.lista_leida(lectura(lista=0), ANTES))
        self.assertIsNone(a.lista_leida(lectura(secs=None), ANTES))
        self.assertIsNone(a.lista_leida(lectura(lista=7), ANTES))

    def test_estado(self):
        self.assertEqual(a.enlaces_leidos(lectura(fin='detenida: respondió 403'))['estado'], 'rechazado')
        self.assertEqual(a.enlaces_leidos(lectura(fin='detenida: rechazo: desvió la consulta'))['estado'], 'rechazado')
        self.assertEqual(a.enlaces_leidos(lectura(fin='detenida: respondió 503'))['estado'], 'sin respuesta')
        self.assertEqual(a.enlaces_leidos(lectura())['estado'], 'completa')


if __name__ == '__main__':
    unittest.main()
