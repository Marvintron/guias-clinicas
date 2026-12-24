import unittest

import revisar_enlaces as r

GUIAS = [
    {'id': 'p0', 's': 'p', 't': 'A', 'f': [['Protocolo', 'a.pdf', '']]},
    {'id': 'p1', 's': 'p', 't': 'B', 'f': [['Protocolo', 'b.pdf', '']]},
    {'id': '1', 's': 'i', 't': 'C', 'f': [['Guía', 'c.pdf', '']]},
]


def nuevo():
    return {'ok': {'1': '2026-01-01'}, 'mal': {}, 'fuentes': {}}


class Revision(unittest.TestCase):
    def correr(self, abrir, estado, **k):
        return r.revisar(GUIAS, estado, '2026-01-02', abrir=abrir, dormir=lambda s: None, **k)

    def test_abre_y_roto(self):
        e = nuevo()
        self.assertEqual(self.correr(lambda u, pdf: not u.endswith('b.pdf'), e), ['B'])
        self.assertEqual(e['ok'], {'1': '2026-01-02', 'p0': '2026-01-02'})
        self.assertEqual(e['mal'], {'p1': '2026-01-02'})
        self.assertEqual(self.correr(lambda u, pdf: not u.endswith('b.pdf'), e), [])

    def test_rechazo_se_detiene_y_no_se_repite(self):
        e, pedidas = nuevo(), []

        def abrir(u, pdf):
            pedidas.append(u)
            if 'imss.gob' in u:
                raise r.Rechazo('respondió 403')
            return True
        self.correr(abrir, e)
        self.assertEqual(e['ok']['1'], '2026-01-01')
        self.assertEqual(e['mal'], {})
        self.assertEqual(e['fuentes']['i']['estado'], 'rechazado')
        pedidas.clear()
        self.correr(abrir, e)
        self.assertFalse([u for u in pedidas if 'imss.gob' in u])
        self.correr(abrir, e, reintentar=True)
        self.assertTrue([u for u in pedidas if 'imss.gob' in u])

    def test_caida_no_es_enlace_roto(self):
        e = nuevo()

        def abrir(u, pdf):
            raise r.SinRespuesta('certificado vencido')
        self.assertEqual(self.correr(abrir, e), [])
        self.assertEqual((e['ok'], e['mal']), ({'1': '2026-01-01'}, {}))
        self.assertEqual(e['fuentes']['p']['estado'], 'sin respuesta')


if __name__ == '__main__':
    unittest.main()
