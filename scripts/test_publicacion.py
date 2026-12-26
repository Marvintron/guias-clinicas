import fnmatch
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class Publicacion(unittest.TestCase):
    def test_se_publica_todo_lo_que_usa_la_pagina(self):
        linea = re.search(r'cp -r (.+) _site/', (REPO / '.github/workflows/pagina.yml').read_text('utf-8'))[1].split()
        pagina = (REPO / 'index.html').read_text('utf-8')
        usa = set(re.findall(r'''(?:href="|register\(')([\w./-]+\.(?:png|js|webmanifest))''', pagina))
        base = re.search(r'const BASE = \[(.+?)\]', (REPO / 'sw.js').read_text('utf-8'), re.S)[1]
        usa |= {f for f in re.findall(r"'([^']+)'", base) if f != './'}
        self.assertIn('sw.js', usa)
        for f in sorted(usa):
            self.assertTrue((REPO / f).exists(), f)
            self.assertTrue(any(fnmatch.fnmatch(f.split('/')[0], p) for p in linea), f'{f} no se publica')


if __name__ == '__main__':
    unittest.main()
