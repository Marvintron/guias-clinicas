import unittest

import revisar_textos as t

GUIAS = [{'id': 'n7', 's': 'n', 't': 'Guía uno'}, {'id': 'n8', 's': 'n', 't': 'Vieja', 'rep': 'n7'}]
CONTENIDO = {'7': {'sec': [['Evidencias', [['Tamizaje', 11, 12, 0, 13, 'x'], ['Tratamiento', 0, 14, 0, 0, 'x']]]]},
             '8': {'sec': [['Evidencias', [['Otra', 99, 0, 0, 0, 'x']]]]}}
P = '<h2>Título de la pregunta</h2><p>Se recomienda {} a todas las personas adultas.</p>'


class Textos(unittest.TestCase):
    def dia(self, textos, hoy, **distintas):
        leer = lambda n: distintas.get('s' + n) or P.format('la prueba ' + n)
        return t.revisar(t.secciones(CONTENIDO, GUIAS), textos, hoy, abrir=leer, dormir=lambda s: None)

    def test_solo_guias_vigentes(self):
        self.assertEqual(sorted(t.secciones(CONTENIDO, GUIAS)), ['11', '12', '13', '14'])

    def test_un_cambio_se_confirma_al_dia_siguiente(self):
        x = {}
        self.assertEqual(self.dia(x, '2027-01-01'), {})
        otro = P.format('otra cosa')
        self.assertEqual(self.dia(x, '2027-01-02', s12=otro), {})
        c = t.anotar(self.dia(x, '2027-01-03', s12=otro))
        self.assertEqual([(i['g'], i['secs'], i['det']) for i in c], [('n7', [12], 'cambió la redacción en Tamizaje (recomendaciones)')])
        self.assertEqual(self.dia(x, '2027-01-04', s12=otro), {})

    def test_una_respuesta_rara_de_un_dia_no_cuenta(self):
        x = {}
        self.dia(x, '2027-01-01')
        self.dia(x, '2027-01-02', s12=P.format('error'))
        self.assertEqual(self.dia(x, '2027-01-03'), {})
        self.assertEqual(len(x['12']), 2)

    def test_el_diseno_no_cuenta(self):
        self.assertEqual(t.firma('<p>Se recomienda  tamizaje anual&#243;</p>'), t.firma('<div><b>Se recomienda</b> tamizaje anualó</div>'))
        self.assertEqual(t.firma('<p></p>'), '')

    def test_un_rechazo_detiene(self):
        n = []

        def no(s):
            n.append(s)
            raise t.Rechazo('403')
        t.revisar(t.secciones(CONTENIDO, GUIAS), {}, 'd', abrir=no, dormir=lambda s: None)
        self.assertEqual(len(n), 1)

    def test_solo_tres_fallas_seguidas_detienen(self):
        def correr(malas):
            n = []

            def leer(s):
                n.append(s)
                if len(n) in malas:
                    raise t.SinRespuesta('certificado vencido')
                return P.format(s)
            todas = {str(k): (GUIAS[0], 'x', 'evidencias') for k in range(20)}
            t.revisar(todas, {}, '2027-01-01', abrir=leer, dormir=lambda s: None)
            return len(n)
        self.assertEqual(correr({2, 4, 6, 8, 9}), 20)
        self.assertEqual(correr({2, 4, 5, 6}), 6)

    def test_primero_las_atrasadas(self):
        n = []
        x = {'11': ['a', '2027-01-05'], '12': ['a', '2027-01-01'], '13': ['a', '2027-01-04'], '14': ['a', '2027-01-05', 'b']}
        t.revisar(t.secciones(CONTENIDO, GUIAS), x, 'd', abrir=lambda s: n.append(s) or '', dormir=lambda s: None, tope=2)
        self.assertEqual(n, ['14', '12'])


if __name__ == '__main__':
    unittest.main()
