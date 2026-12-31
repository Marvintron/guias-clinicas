import copy
import json
import pathlib
import tempfile
import unittest

import guia_nueva as n
import indice

GUIAS = [
    {'id': '1', 's': 'i', 't': 'Demencia', 'tp': ['cerebro'], 'p': ['may'], 'k': 'IMSS-393-10', 'y': 2010, 'f': [['GER', '393GER.pdf']], 'c': []},
    {'id': '2', 's': 'i', 't': 'Caídas', 'tp': ['lesiones'], 'p': ['may'], 'k': 'IMSS-100-11', 'y': 2011, 'f': [['GER', '100GER.pdf']], 'c': []},
]
PAGS = ['Presentación', 'Riesgo de caídas. Escala de puntos\nCaídas previas    1\nMedicamentos ninguno    0\nSedantes    2\nMarcha insegura    3\nTotal de puntos', 'Tratamiento de la demencia']
TABLA = {'pob': 'Adulto', 'it': [['Caídas previas', [['No', 0], ['Sí', 1]]], ['Medicamentos', [['Ninguno', 0], ['Sedantes', 2]]]],
         'niv': [[0, 1, 'Bajo'], [2, 3, 'Alto']], 'fu': ['3', 0, 2, '']}


def ficha():
    return {'dia': '2026-01-02', 'nueva': True, 'reemplaza': ['1'], 'por_confirmar': ['1'], 'no_reemplaza': [],
            'entrada': {'id': '3', 's': 'i', 't': 'Demencia en el adulto mayor', 'tp': ['cerebro'], 'p': ['may'], 'k': 'IMSS-393-24', 'y': 2024, 'f': [['GRR', '393GRR.pdf'], ['GER', '393GER_1.pdf']], 'c': []},
            'resumen': {'de': 'Detección y tratamiento.', 'dx': ['Prueba de tamizaje.'], 'tx': [], 'ref': []}, 'fechas': {'pub': '2024'},
            'cambios': {'1': {'r': 'Cambia el tamizaje.', 'i': 'El tratamiento.', 'x': [['Detección', 'c', 'Tamizaje', 'Una prueba.', 'Dos pruebas.', '', [4], [2], 1]]}},
            'escalas': {'menciona': {'downton': [2]}, 'sin_tabla': '', 'tablas': [{'id': 'nueva', 'n': 'Nueva', 'm': 'Cuidados', 'imagen': 'Página 2', 'v': copy.deepcopy(TABLA)}]}}


ESCALAS = [{'id': 'downton', 'n': 'Downton', 'm': 'Cuidados', 't': 'P', 'l': 'L', 'g': [['2', [[0, [1]]]]]},
           {'id': 'ajena', 'n': 'Ajena', 'm': 'Mente', 't': 'P', 'l': 'D', 'g': []}]


class SinFicha(unittest.TestCase):
    def test_nombra_lo_que_quedo_fuera(self):
        c = lambda i, **x: {'tipo': 'nueva', 'src': 'b', 'id': i, 't': i, **x}
        hist = {'revisiones': [{'d': '2020-01-01', 'cambios': [c('viejo.pdf')]},
                               {'d': n.H.hoy(), 'cambios': [c('plan.pdf'), c('con ficha.pdf', e={'id': 'b-x'}), c('ya está.pdf')]}]}
        guias = [{'id': 'b1', 'f': [['Documento', 'normatividad/ya%20est%C3%A1.pdf', '']]}]
        self.assertEqual([x['id'] for x in n.sin_ficha(guias, hist)], ['plan.pdf'])


class Comprobar(unittest.TestCase):
    def problemas(self, cambia=lambda f: None):
        f = ficha()
        cambia(f)
        return ' '.join(n.comprobar(f, PAGS, GUIAS, ESCALAS, {}))

    def test_ficha_correcta(self):
        self.assertEqual(self.problemas(), '')

    def test_dosis_en_el_resumen(self):
        self.assertIn('dosis', self.problemas(lambda f: f['resumen']['tx'].append('Donepecilo 5 mg cada noche.')))

    def test_cifra_en_la_comparacion(self):
        self.assertIn('cifra copiada', self.problemas(lambda f: f['cambios']['1'].update(r='Ahora son 10 mg.')))

    def test_pagina_que_no_existe(self):
        self.assertIn('página 9 no existe', self.problemas(lambda f: f['cambios']['1']['x'][0].__setitem__(7, [9])))

    def test_pagina_del_documento_anterior(self):
        self.assertIn('página 4 no existe', ' '.join(n.comprobar(ficha(), PAGS, GUIAS, ESCALAS, {}, antes={'1': ['una', 'dos']})))

    def test_reemplazo_dudoso_hay_que_decidirlo(self):
        self.assertIn('falta decidir', self.problemas(lambda f: f['por_confirmar'].append('2')))

    def test_reemplazo_sin_comparacion(self):
        self.assertIn('falta qué cambió', self.problemas(lambda f: f['cambios'].clear()))

    def test_escala_con_dueno(self):
        self.assertIn('tiene dueño', self.problemas(lambda f: f['escalas']['tablas'][0].update(id='ajena')))

    def test_escala_sin_comparar_con_la_imagen(self):
        self.assertIn('falta «imagen»', self.problemas(lambda f: f['escalas']['tablas'][0].pop('imagen')))

    def test_puntos_que_no_estan_en_la_pagina(self):
        self.assertIn('valor 5', self.problemas(lambda f: f['escalas']['tablas'][0]['v']['it'][1][1].__setitem__(1, ['Sedantes', 5])))

    def test_niveles_con_hueco_y_encimados(self):
        self.assertIn('nadie cubre', self.problemas(lambda f: f['escalas']['tablas'][0]['v'].update(niv=[[0, 1, 'Bajo'], [3, 3, 'Alto']])))
        self.assertIn('se encima', self.problemas(lambda f: f['escalas']['tablas'][0]['v'].update(niv=[[0, 2, 'Bajo'], [2, 3, 'Alto']])))

    def test_tabla_de_puntos_sin_atender(self):
        self.assertIn('parecen tener una tabla', self.problemas(lambda f: f['escalas'].update(tablas=[])))


class Tablas(unittest.TestCase):
    def test_formas_de_tabla_que_traen_las_guias(self):
        p = ['Cuadro 1. Clasificación de Child-Pugh\nPuntuación\n   1      2      3\nAscitis  Ninguna  Leve  A tensión',
             'Cuadro 3. Valoración de Apgar\n  Cero   Uno   Dos\nTono  Ausente  Regular  Bueno',
             'Tabla 5. Índice pronóstico\nUn punto por cada una\n1. Edad mayor de 60 años',
             'Anexo 34. Batería corta de desempeño físico\nNombre: CURP: Edad:',
             'Contenido\nEscala de Norton ........ 12\nEscala de Braden ........ 13\nCuadro 3 ........ 14\nCuadro 4 ........ 15\nTotal de puntos ........ 16',
             'El tratamiento se ajusta en cada consulta.']
        self.assertEqual(sorted(x[0] for x in n.tablas_de_puntos(p)), [1, 2, 3, 4])


class Incorporar(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = pathlib.Path(t.name)
        (self.raiz / 'idx').mkdir()
        for nombre, x in {'guias.json': GUIAS, 'escalas.json': ESCALAS, 'contenido.json': {}, 'cambios_guias.json': {}, 'resumenes.json': {}, 'fechas.json': {},
                          'claves.json': {'3': {'d': 9}}, 'comparadas.json': [{'a': '1', 'b': '2'}, {'a': '2', 'b': '5'}]}.items():
            (self.raiz / nombre).write_text(json.dumps(x), 'utf-8')
        indice.construir(self.raiz / 'idx', [(0, 0, 0, ['Demencia', 'Demencia leve']), (1, 0, 0, ['Caídas'])])

    def lee(self, nombre):
        return json.loads((self.raiz / nombre).read_text('utf-8'))

    def test_escribe_todo_y_repetir_no_duplica(self):
        for _ in range(2):
            n.incorporar(ficha(), PAGS, self.raiz, otras={'0': ['Guía rápida de demencia']})
            g = self.lee('guias.json')
            self.assertEqual([x['id'] for x in g], ['1', '2', '3'])
            self.assertEqual((g[0]['rep'], g[0]['q'], g[2]['rv']), ('3', 1, '2026-01-02'))
            self.assertEqual(self.lee('cambios_guias.json')['1']['x'][0][:3], ['Tamizaje', 'c', 'Detección'])
            e = {x['id']: x for x in self.lee('escalas.json')}
            self.assertEqual([x[0] for x in e['downton']['g']], ['3', '2'])
            self.assertEqual(e['nueva']['v'][0]['mx'], [0, 3])
            self.assertNotIn('ok', e['nueva'])
            self.assertEqual(indice.donde(self.raiz / 'idx', 'demencia'), {(0, 0): [1, 2], (2, 0): [1], (2, 1): [3]})
            # Sin índice no hay páginas clave, y la comparación con la guía reemplazada se quita.
            self.assertEqual(self.lee('claves.json'), {})
            self.assertEqual(self.lee('comparadas.json'), [{'a': '2', 'b': '5'}])

    def test_documento_que_cambio_en_su_lugar(self):
        f = ficha()
        f.update(nueva=False, reemplaza=[], por_confirmar=[], entrada={**GUIAS[0]}, dia='2026-03-01')
        f['cambios'] = {'1': f['cambios']['1']}
        f['escalas'] = {'menciona': {}, 'tablas': [], 'sin_tabla': 'prueba'}
        antes = {'1': ['a', 'b', 'c', 'd']}
        self.assertEqual(n.comprobar(f, PAGS, GUIAS, ESCALAS, {}, antes=antes), [])
        for _ in range(2):
            n.incorporar(copy.deepcopy(f), PAGS, self.raiz, antes)
        self.assertEqual(self.lee('guias.json')[0]['vv'], [['2026-03-01', 1]])
        self.assertNotIn('rep', self.lee('guias.json')[0])
        self.assertEqual(list(self.lee('cambios_guias.json')), ['1@2026-03-01'])
        self.assertEqual(self.lee('comparadas.json'), [{'a': '2', 'b': '5'}])
        f['cambios'] = {}
        self.assertIn('falta qué cambió', ' '.join(n.comprobar(f, PAGS, GUIAS, ESCALAS, {}, antes=antes)))

    def test_con_problemas_no_escribe(self):
        f = ficha()
        f['resumen']['de'] = ''
        with self.assertRaises(n.NoSePuede):
            n.incorporar(f, PAGS, self.raiz)
        self.assertEqual(self.lee('guias.json'), GUIAS)

    def test_segunda_version_de_una_escala_queda_aparte(self):
        e = [{'id': 'nueva', 'n': 'Nueva', 'm': 'Cuidados', 't': 'P', 'l': 'L', 'ok': 1, 'g': [], 'v': [{**TABLA, 'fu': ['2', 0, 1, '']}]}]
        f = ficha()
        f['escalas']['menciona'] = {}
        n.poner_escalas(e, f, [*GUIAS, f['entrada']])
        self.assertEqual([v['t'] for v in e[0]['v']], ['2024', '2011'])
        self.assertNotIn('ok', e[0])


class Pendientes(unittest.TestCase):
    HIST = {'revisiones': [
        {'d': '2026-01-02', 'cambios': [{'tipo': 'nueva', 'e': {'id': '3', 's': 'i', 't': 'X', 'f': [['GER', 'x.pdf']]}, 'sus': ['1']}, {'tipo': 'seccion', 't': 'Otra'}]},
        {'d': '2026-01-05', 'cambios': [{'tipo': 'actualizada', 'g': '2', 'n': {'k': 'IMSS-100-25', 'y': 2025}}]}]}

    def test_nueva_y_actualizada(self):
        p = n.pendientes(GUIAS, self.HIST)
        self.assertEqual([(x['id'], x['nueva'], x['hasta'], x['sus']) for x in p], [('3', True, '2026-01-02', ['1']), ('2', False, '2026-01-05', [])])

    def test_incorporada_ya_no_sale(self):
        g = [GUIAS[0], {**GUIAS[1], 'rv': '2026-01-05'}, {'id': '3', 's': 'i', 't': 'X', 'rv': '2026-01-02'}]
        self.assertEqual(n.pendientes(g, self.HIST), [])

    def test_retirada_no_queda_pendiente(self):
        h = {'revisiones': [*self.HIST['revisiones'], {'d': '2026-01-09', 'cambios': [{'tipo': 'retirada', 'g': '2'}]}]}
        self.assertEqual([x['id'] for x in n.pendientes(GUIAS, h)], ['3'])

    def test_archivo_con_otro_nombre(self):
        h = {'revisiones': [{'d': '2026-01-09', 'cambios': [{'tipo': 'actualizada', 'g': '2', 'id': '100GER.pdf', 'f': '100GER_1.pdf'}]}]}
        self.assertEqual(n.al_dia(GUIAS[1], h)['f'], [['GER', '100GER_1.pdf']])
        self.assertEqual(GUIAS[1]['f'], [['GER', '100GER.pdf']])

    def test_documentos_anteriores(self):
        por_id = {g['id']: g for g in GUIAS}
        nueva = {'nueva': True, 'sus': ['1'], 'pos': []}
        self.assertEqual([(v['id'], a) for v, a in n.anteriores({'id': '3'}, nueva, por_id)], [('1', '393GER.pdf')])
        self.assertEqual([(v['id'], a) for v, a in n.anteriores(GUIAS[1], {'nueva': False, 'sus': [], 'pos': []}, por_id)], [('2', '100GER.pdf')])

    def test_clave_nueva_de_una_actualizada(self):
        self.assertEqual(n.al_dia(GUIAS[1], self.HIST)['k'], 'IMSS-100-25')


class Lectura(unittest.TestCase):
    PAGINA = '''<button class="accordion-button">EVIDENCIAS Y RECOMENDACIONES</button><div id="collapse-1"><div>
      <button class="accordion-button">PREGUNTA 1</button><div id="collapse-2"><a class="link-cargar-seccion" data-id="11">EVIDENCIAS</a>
      <a class="link-cargar-seccion" data-id="12">RECOMENDACIONES CLAVE</a></div></div></div>
      <button class="accordion-button">ANEXOS</button><div id="collapse-3"><button class="accordion-button">DIAGRAMAS DE FLUJO</button>
      <div id="collapse-4"><a class="link-cargar-seccion" data-id="13">ALGORITMO 1</a></div></div>'''

    def test_estructura_del_catalogo(self):
        self.assertEqual(n.estructura(self.PAGINA), ([['Evidencias y recomendaciones', [['Pregunta 1', 12, 0, 0, 11]]]], [('dia', 'Algoritmo 1', 13)]))

    def test_pdf_incompleto_o_que_no_es_pdf(self):
        with tempfile.TemporaryDirectory() as t:
            f = pathlib.Path(t) / 'x.pdf'
            for datos, aviso in ((b'<html>', 'no es un PDF'), (b'%PDF-1.4 cortado', 'incompleto')):
                f.write_bytes(datos)
                with self.assertRaisesRegex(n.NoSePuede, aviso):
                    n.paginas_pdf(f)

    def test_un_rechazo_detiene(self):
        import unittest.mock as m
        import urllib.error
        with m.patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError('u', 403, 'no', {}, None)) as u:
            with self.assertRaises(n.NoSePuede):
                n.bajar('https://ejemplo.mx', dormir=lambda s: None)
        self.assertEqual(u.call_count, 1)


if __name__ == '__main__':
    unittest.main()
