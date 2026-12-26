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
        return r.revisar(GUIAS, estado, '2026-01-02', abrir=abrir, dormir=lambda s: None, **k)[0]

    def test_abre_y_roto(self):
        e = nuevo()
        self.assertEqual(self.correr(lambda u, pdf: not u.endswith('b.pdf'), e), ['B'])
        self.assertEqual(e['ok'], {'1': '2026-01-02', 'p0': '2026-01-02'})
        self.assertEqual(e['mal'], {'p1': '2026-01-02'})
        self.assertEqual(self.correr(lambda u, pdf: not u.endswith('b.pdf'), e), [])

    def test_lo_que_se_revisa_aparte_no_se_consulta(self):
        e, pedidas = nuevo(), []
        e['fuentes']['i'] = {'d': '2026-01-01', 'estado': 'completa', 'n': 1}
        self.correr(lambda u, pdf: pedidas.append(u) or '10', e, aparte=('i',))
        self.assertFalse([u for u in pedidas if 'imss.gob' in u])
        self.assertEqual(e['fuentes']['i'], {'d': '2026-01-01', 'estado': 'completa', 'n': 1})

    def test_rechazo_se_detiene_y_no_se_repite(self):
        e, pedidas = nuevo(), []

        def abrir(u, pdf):
            pedidas.append(u)
            if 'imss.gob' in u:
                raise r.Rechazo('respondió 403')
            return '10'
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

    def test_un_archivo_cambia_cuando_se_ve_dos_veces(self):
        e, firmas, tam = nuevo(), {}, {'a.pdf': '10', 'b.pdf': '20', 'c.pdf': '30'}

        def dia():
            return [c['id'] for c in r.revisar(GUIAS, e, '2026-01-02', abrir=lambda u, pdf: tam[u.rsplit('/', 1)[-1]], dormir=lambda s: None, firmas=firmas)[1]]
        self.assertEqual(dia(), [])
        tam['a.pdf'] = '11'
        self.assertEqual(dia(), [])  # la primera vez solo se apunta
        self.assertEqual(dia(), ['p0'])
        self.assertEqual(dia(), [])
        tam['b.pdf'] = '3'  # respuesta cortada un solo día
        self.assertEqual(dia(), [])
        tam['b.pdf'] = '20'
        self.assertEqual(dia(), [])
        self.assertEqual(firmas['p1'], ['20'])

    def test_revision_hecha_aparte(self):
        e, firmas = nuevo(), {'1': ['30', '31']}
        lectura = {'src': 'i', 'ok': {'1': '31'}, 'mal': [], 'estado': 'completa'}
        nuevas, cambiadas = r.aplicar(lectura, GUIAS, e, '2026-01-02', firmas)
        self.assertEqual((nuevas, [c['id'] for c in cambiadas]), ([], ['1']))
        self.assertEqual((e['ok'], e['fuentes']['i']['n']), ({'1': '2026-01-02'}, 1))
        lectura = {'src': 'i', 'ok': {}, 'mal': ['1'], 'estado': 'completa'}
        self.assertEqual(r.aplicar(lectura, GUIAS, e, '2026-01-03', firmas)[0], ['C'])

    def test_complementos_solo_pdf_de_pronam(self):
        base, e, vistos = r.FUENTES['p'][1], nuevo(), []
        docs = [[t, '', '', '', 0, 0, u, '', ''] for t, u in (('A', base + 'niñas.pdf'), ('B', base + 'video.mp4'), ('C', 'https://otro.org/x.pdf'), ('D', ''))]

        def abrir(u, pdf):
            vistos.append(u)
            return len(vistos) > 2 and '10'
        ver = lambda dia: r.revisar_complementos(docs, e, dia, abrir=abrir, dormir=lambda s: None)
        self.assertEqual(ver('2026-01-01'), [])  # PRONAM no respondió: no se consulta
        e['fuentes']['p'] = {'estado': 'completa'}
        self.assertEqual((ver('2026-01-02'), e['com']), (['A'], {base + 'niñas.pdf': '2026-01-02'}))
        self.assertEqual(ver('2026-01-03'), [])
        self.assertEqual((ver('2026-01-04'), e['com']), ([], {}))
        self.assertEqual(set(vistos), {base + 'ni%C3%B1as.pdf'})


if __name__ == '__main__':
    unittest.main()
