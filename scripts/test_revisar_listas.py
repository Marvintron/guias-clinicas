import copy
import unittest
import unittest.mock

import historial as H
import revisar_listas as r

PRONAM = '''const a=[{title:"Dengue",subtitle:"Primer nivel",image:"/i.png",files:[{title:"Infografía Dengue",fileName:"/infografia-dengue.pdf"},{title:"PRONAM Dengue",fileName:"/pronam-dengue.pdf"}]},{title:"Asma",subtitle:"",image:"/j.png",files:[{title:"PRONAM Asma",fileName:"/pronam-asma.pdf"},{title:"Calculadora",fileName:"/calculadora-IMC"}]}]'''
TARJETA = '''<div><h3 class="card-title fw-bold"><a href="/x/ContenidoGuia?DocumentoID=%s">%s</a></h3><p><strong>Clave de Catálogo Maestro: </strong>%s</p>
<p><strong>Especialidad médica: </strong>Pediatr&#xED;a</p><p><strong>Nivel de Atención: </strong>Nivel 1,Nivel 2</p><p><strong>Año de publicación: </strong>2025</p></div>'''
CATALOGO = '<input type="checkbox" name="EspecialidadMedica" value="1">Pediatr&#xED;a\n' + TARJETA % ('7', 'Gu&#xED;a uno', 'IMSS-028-22') + TARJETA % ('8', 'Guía dos', 'SS-001-25')
BIENESTAR = '''<button data-bs-target="#tabCord-0"><p>PRIMER NIVEL</p></button><button data-bs-target="#tabCord-1"><p>CALIDAD</p></button>
<div class="tab-pane" id="tabCord-0"><li><a class="lista-documentos-enlace" href="assets/doc/transparencia/coordinaciones/normatividad/Guía A.pdf">Guía para la atención A</a></li></div>
<div class="tab-pane" id="tabCord-1"><a class="lista-documentos-enlace" href="/assets/doc/transparencia/coordinaciones/primer-nivel/Gu%C3%ADa%20A.pdf">Guía A</a>
<a class="lista-documentos-enlace" href="assets/doc/transparencia/coordinaciones/normatividad/Uniforme.pdf">Guía técnica del uniforme</a></div>'''
GUIAS = [
    {'id': 'n7', 's': 'n', 't': 'Guía uno'},
    {'id': 'p1', 's': 'p', 't': 'Dengue', 'f': [['Protocolo', 'pronam-dengue.pdf', '']]},
    {'id': 'b1', 's': 'b', 't': 'A', 'f': [['Documento', 'normatividad/Gu%C3%ADa%20A.pdf', '']]},
    {'id': '850', 's': 'i', 't': 'Asma', 'k': 'IMSS-009-08', 'f': [['GER', '009GER.pdf']]},
]
IMSS = {'docs': {'850': {'t': 'IMSS-009-08, Asma', 'f': {'009GER.pdf': 10}}}, 'secs': ['Pediatría', 'Neumología']}


def lista(secs=('S1', 'S2'), **docs):
    return {'docs': {i: {'t': t, 'c': ['S1']} for i, t in docs.items()}, 'secs': list(secs)}


class Lectura(unittest.TestCase):
    def test_pronam(self):
        x = r.leer_pronam(lambda u: PRONAM if u.endswith('.js') else '<script src="/assets/index-x1.js"></script>')
        self.assertEqual(x['secs'], ['Dengue', 'Asma'])
        self.assertEqual(x['docs']['pronam-asma.pdf'], {'t': 'PRONAM Asma', 'c': ['Asma']})
        with self.assertRaises(r.SinLectura):
            r.leer_pronam(lambda u: '<html></html>')

    def test_catalogo(self):
        x = r.leer_catalogo(lambda u: CATALOGO)
        self.assertEqual(x['secs'], ['Pediatría'])
        self.assertEqual(x['docs']['7'], {'t': 'Guía uno', 'k': 'IMSS-028-22', 'c': ['Pediatría'], 'lv': '12', 'y': 2025})

    def test_bienestar(self):
        x = r.leer_bienestar(lambda u: BIENESTAR)
        self.assertEqual(x['secs'], ['PRIMER NIVEL', 'CALIDAD'])
        self.assertEqual(x['docs']['Guía A.pdf'], {'t': 'Guía para la atención A', 'u': 'normatividad/Guía A.pdf', 'c': ['PRIMER NIVEL', 'CALIDAD']})


class Comparacion(unittest.TestCase):
    def dia(self, src, ahora, listas, dia):
        hist = {'revisiones': []}
        return r.aplicar(src, copy.deepcopy(ahora), listas, hist, GUIAS, dia)

    def test_nueva_del_catalogo_entra_al_buscador(self):
        listas = {}
        a = r.leer_catalogo(lambda u: CATALOGO)
        self.assertEqual(self.dia('n', a, listas, '2027-01-01'), [])
        a['docs']['9'] = {'t': 'Guía tres', 'k': 'SS-010-26', 'c': ['Pediatría'], 'lv': '', 'y': 2026}
        a['secs'].append('Psiquiatría')
        c = self.dia('n', a, listas, '2027-01-02')
        self.assertEqual([(x['tipo'], x['t']) for x in c], [('nueva', 'Guía tres'), ('seccion', 'Psiquiatría')])
        self.assertEqual(c[0]['e'], {'id': 'n9', 's': 'n', 't': 'Guía tres', 'k': 'SS-010-26', 'y': 2026, 'lv': '123', 'c': ['Pediatría'], 'tp': [], 'p': []})
        self.assertEqual(self.dia('n', a, listas, '2027-01-03'), [])

    def test_version_nueva_reemplaza_a_la_anterior(self):
        guias = [
            {'id': '1', 's': 'i', 't': 'Rehabilitación Cardiaca', 'k': 'IMSS-429-10', 'y': 2010, 'rep': 'n2'},
            {'id': 'n2', 's': 'n', 't': 'Rehabilitación cardiovascular', 'k': 'IMSS-429-24', 'y': 2024},
            {'id': '3', 's': 'i', 't': 'Tumor pélvico con sospecha de malignidad', 'k': 'IMSS-511-11', 'y': 2011},
            {'id': 'b4', 's': 'b', 't': 'Guía para la atención del dolor 2024', 'f': []},
        ]
        nueva = lambda t, k, y=2026, s='n': r.anteriores({'id': 'x', 's': s, 't': t, 'k': k, 'y': y}, guias)
        self.assertEqual(nueva('Rehabilitación cardiovascular en adultos', 'SS-429-26'), {'sus': ['n2']})  # la ya reemplazada no se repite
        self.assertEqual(nueva('Tumores anexiales benignos', 'SS-511-26'), {'pos': ['3']})  # mismo número, otro alcance
        self.assertEqual(nueva('Rehabilitación cardiovascular', 'SS-430-26'), {'tem': ['n2']})  # otro número: solo mismo tema
        self.assertEqual(nueva('Rehabilitación cardiovascular', 'SS-429-22', 2022), {})  # más antigua
        self.assertEqual(nueva('Guía para la atención del dolor 2026', '', s='b'), {'pos': ['b4']})

    def test_clave_nueva_en_la_misma_ficha(self):
        listas, a = {}, r.leer_catalogo(lambda u: CATALOGO)
        self.dia('n', a, listas, '2027-01-01')
        a['docs']['7'] = {**a['docs']['7'], 'k': 'IMSS-028-26'}
        c = self.dia('n', a, listas, '2027-01-02')
        self.assertEqual((c[0]['tipo'], c[0]['g'], c[0]['n']), ('actualizada', 'n7', {'k': 'IMSS-028-26', 'y': 2026, 'ay': 2025}))

    def test_retirada_solo_en_dos_dias(self):
        listas = {}
        completa = lista(**{f'{k}.pdf': f'Doc {k}' for k in 'abcdefghijkl'})
        sin_a = copy.deepcopy(completa)
        del sin_a['docs']['a.pdf']
        self.dia('b', completa, listas, '2027-01-01')
        self.assertEqual(self.dia('b', sin_a, listas, '2027-01-02'), [])
        self.assertEqual(self.dia('b', sin_a, listas, '2027-01-02'), [])  # mismo día, no cuenta dos veces
        self.assertEqual(self.dia('b', completa, listas, '2027-01-03'), [])  # volvió
        self.assertEqual(self.dia('b', sin_a, listas, '2027-01-04'), [])
        self.assertEqual([(x['tipo'], x['id']) for x in self.dia('b', sin_a, listas, '2027-01-05')], [('retirada', 'a.pdf')])

    def test_lista_incompleta_no_cambia_nada(self):
        listas = {}
        self.dia('b', lista(**{f'{k}.pdf': k for k in 'abcdefghij'}), listas, '2027-01-01')
        antes = copy.deepcopy(listas)
        with self.assertRaises(r.SinLectura):
            self.dia('b', lista(**{'a.pdf': 'a'}), listas, '2027-01-02')
        self.assertEqual(listas, antes)

    def test_mismo_titulo_en_otro_archivo(self):
        listas = {}
        a = r.leer_bienestar(lambda u: BIENESTAR)
        self.dia('b', a, listas, '2027-01-01')
        self.assertEqual(r.en_el_buscador('b', 'Guía A.pdf', GUIAS)['id'], 'b1')
        a['docs']['Guía A 2027.pdf'] = {**a['docs'].pop('Guía A.pdf'), 'u': 'normatividad/Guía A 2027.pdf'}
        c = self.dia('b', a, listas, '2027-01-02')
        self.assertEqual([(x['tipo'], x['g'], x['f']) for x in c], [('actualizada', 'b1', 'normatividad/Gu%C3%ADa%20A%202027.pdf')])

    def test_bienestar_solo_agrega_documentos_clinicos(self):
        listas = {}
        a = r.leer_bienestar(lambda u: BIENESTAR)
        self.dia('b', a, listas, '2027-01-01')
        for t in ('Guía de atención del dolor', 'Guía técnica del uniforme de enfermería', 'Plan anual'):
            a['docs'][t + '.pdf'] = {'t': t, 'u': 'normatividad/' + t + '.pdf', 'c': ['CALIDAD']}
        c = self.dia('b', a, listas, '2027-01-02')
        self.assertEqual({x['t']: 'e' in x for x in c}, {'Guía de atención del dolor': True, 'Guía técnica del uniforme de enfermería': False, 'Plan anual': False})
        # Los que no entran a la búsqueda conservan su enlace en Cambios.
        self.assertEqual([x.get('u') for x in c if 'e' not in x], ['normatividad/Gu%C3%ADa%20t%C3%A9cnica%20del%20uniforme%20de%20enfermer%C3%ADa.pdf', 'normatividad/Plan%20anual.pdf'])

    def test_pronam_tema_nuevo_y_archivo_nuevo(self):
        listas = {}
        a = r.leer_pronam(lambda u: PRONAM if u.endswith('.js') else '<script src="/assets/index-x1.js"></script>')
        self.dia('p', a, listas, '2027-01-01')
        a['docs']['infografia-dengue-2.pdf'] = {'t': 'Infografía 2', 'c': ['Dengue']}
        a['docs']['pronam-lupus.pdf'] = {'t': 'PRONAM Lupus', 'c': ['Lupus']}
        a['docs']['pronam-lupus-zapoteco.pdf'] = {'t': 'PRONAM Lupus', 'c': ['Lupus']}
        a['secs'].append('Lupus')
        c = self.dia('p', a, listas, '2027-01-02')
        self.assertEqual(c[0]['mas'], ['Infografía', 'infografia-dengue-2.pdf', ''])
        self.assertEqual((c[0]['g'], c[1]['e']['id'], c[1]['e']['t']), ('p1', 'p-lupus', 'Lupus'))
        self.assertNotIn('e', c[2])
        self.assertEqual((c[3]['tipo'], c[3]['t']), ('seccion', 'Lupus'))

    def test_imss(self):
        listas = {}
        self.dia('i', IMSS, listas, '2027-01-01')
        b = copy.deepcopy(IMSS)
        b['docs']['850']['f'] = {'009GER.pdf': 12}
        b['docs']['999'] = {'t': 'GPC-IMSS-900-26, Dolor lumbar', 'f': {'900GER.pdf': 5, '900GRR.pdf': 4}, 'c': ['Pediatría']}
        b['secs'] = ['Pediatría', 'Neumología pediátrica']
        c = self.dia('i', b, listas, '2027-01-02')
        self.assertEqual([(x['tipo'], x['t'], x['det']) for x in c], [
            ('nueva', 'GPC-IMSS-900-26, Dolor lumbar', 'Pediatría'),
            ('actualizada', 'IMSS-009-08, Asma', 'cambió el archivo 009GER.pdf'),
            ('seccion', 'Neumología pediátrica', 'antes se llamaba «Neumología»')])
        self.assertEqual(c[0]['e'], {'id': '999', 's': 'i', 'k': 'IMSS-900-26', 'y': 2026, 't': 'Dolor lumbar', 'f': [['GER', '900GER.pdf'], ['GRR', '900GRR.pdf']], 'c': ['Pediatría'], 'tp': [], 'p': []})

    def test_imss_cambia_clave_o_nombre_de_archivo_en_la_misma_pagina(self):
        listas = {}
        self.dia('i', IMSS, listas, '2027-01-01')
        b = copy.deepcopy(IMSS)
        b['docs']['850'] = {'t': 'GPC-IMSS-009-27, Asma en adultos', 'f': {'009GER_1.pdf': 12}}
        c = self.dia('i', b, listas, '2027-01-04')
        self.assertEqual(c[0]['n'], {'t': 'Asma en adultos', 'k': 'IMSS-009-27', 'y': 2027, 'f': [['GER', '009GER_1.pdf']]})


class Conexion(unittest.TestCase):
    def test_un_fallo_pasajero_se_repite_y_un_rechazo_no(self):
        for error, veces in ((r.urllib.error.URLError('certificado vencido'), 3), (r.urllib.error.HTTPError('u', 403, 'no', {}, None), 1)):
            with unittest.mock.patch.object(r.urllib.request, 'urlopen', side_effect=error) as pedido, self.assertRaises(r.SinLectura):
                r.pedir('https://ejemplo.test', dormir=lambda s: None)
            self.assertEqual(pedido.call_count, veces)


class Historial(unittest.TestCase):
    def test_las_detectadas_se_siguen_vigilando(self):
        e = {'id': 'p-lupus', 's': 'p', 't': 'Lupus', 'f': [['Protocolo', 'a.pdf', '']]}
        h = {'revisiones': [{'d': '2027-01-01', 'cambios': [{'e': e}, {'g': 'p-lupus', 'mas': ['Infografía', 'b.pdf', '']}, {'g': 'p1', 'mas': ['Infografía', 'c.pdf', '']}]}]}
        t = H.con_detectadas(GUIAS, h)
        self.assertEqual([len(t), t[-1]['id'], len(t[-1]['f']), len(t[1]['f'])], [5, 'p-lupus', 2, 1])
        self.assertEqual(len(e['f']), 1)

    def test_un_solo_renglon_por_dia_y_nada_se_borra(self):
        h = {'revisiones': [{'d': '2027-01-01', 'cambios': [{'t': 'x'}]}]}
        H.anotar(h, [{'t': 'y'}], '2027-01-01')
        H.anotar(h, [{'t': 'y'}], '2027-01-01')
        H.anotar(h, [], '2027-01-02')
        H.anotar(h, [{'t': 'z'}], '2027-01-03')
        self.assertEqual([(x['d'], len(x['cambios'])) for x in h['revisiones']], [('2027-01-01', 2), ('2027-01-03', 1)])


if __name__ == '__main__':
    unittest.main()
