# Guías clínicas a la mano

Buscador de guías de práctica clínica mexicanas: las del IMSS, las de IMSS-Bienestar, el catálogo nacional y los protocolos PRONAM.

**Abrir el buscador: https://marvintron.github.io/guias-clinicas/**

- Muestra todas las guías desde el inicio y busca por palabra, tema, paciente o clave.
- Separa las guías vigentes del archivo histórico y muestra las fechas de publicación y actualización que se encontraron en cada documento.
- Los enlaces abren los documentos en sus sitios oficiales. Aquí no hay copias de los PDF.

## Antes de usarlo

**El enlace y el documento oficial siempre tienen prioridad.** El buscador sirve para llegar más rápido a las guías, no para sustituirlas.

Este es un sitio no oficial, sin relación con el IMSS, IMSS-Bienestar ni la Secretaría de Salud. Los resúmenes están hechos con IA, no tienen revisión médica y pueden contener errores. Confirma siempre en el documento oficial y con tu criterio clínico.

## Fuentes

- [Guías de práctica clínica del IMSS](https://www.imss.gob.mx/guias_practicaclinica)
- [IMSS-Bienestar, servicios que ofrecemos](https://imssbienestar.gob.mx/05_atencion_salud.html)
- [Catálogo nacional de guías](https://gpc.salud.gob.mx/DDIMBE)
- [PRONAM, Consejo de Salubridad General](https://pronamsalud.csg.gob.mx/)

Referencias internacionales (pestaña aparte, no son guías mexicanas): American Heart Association, American Diabetes Association, NCCN y ESMO. Se enlaza a sus documentos, sin copiarlos.

Los documentos pertenecen a sus instituciones.

## Revisión de listas y enlaces

`scripts/revisar_listas.py` corre cada día en GitHub Actions. Compara las listas oficiales de PRONAM, del catálogo nacional y de IMSS-Bienestar con la lectura guardada en `listas.json`, y anota en `historial.json` las guías y secciones nuevas, las que cambiaron y las que ya no están. Una guía se da por retirada solo si falta en dos lecturas completas de días distintos. Una guía nueva con el mismo número de clave y el mismo tema que otra la reemplaza, y la anterior pasa al archivo; si solo coincide el número, queda como posible reemplazo por confirmar. Si algo cambió, abre un aviso en Issues. Para revisar en otro momento: Actions, «Revisar enlaces», «Run workflow». La lista del IMSS rechaza a GitHub, así que se lee en un navegador y se aplica con `--lectura`.

`scripts/revisar_enlaces.py` corre cada día en GitHub Actions. Revisa una parte de las guías, con pausas, y guarda en `enlaces.json` la última fecha en que abrió cada una. Si un sitio rechaza la revisión, deja de consultarlo.

Las guías antiguas, ya no vigentes, están en `sistema.json` (`per`, `post` y `otras`) y abren la copia de la Universidad de Quintana Roo, que no es el sitio oficial. `revisar_enlaces.py` revisa una parte cada día. Sus resúmenes, hechos con IA y sin revisión médica, están en `antiguas.json`.

El portal del IMSS rechaza a GitHub. `scripts/revisar_imss.js` lee desde un navegador su lista y sus categorías los lunes, o el primer día que se pueda si pasó una semana sin leerla. Los demás días revisa los archivos de 12 guías, con 11 segundos o más entre consultas y sin descargar los PDF. Se detiene en el primer rechazo. `scripts/aplicar_imss.py` guarda el resultado con las mismas reglas.

Para probar los cambios: `python3 -m unittest discover -s scripts`.

`scripts/revisar_textos.py` revisa cada día 62 secciones del catálogo nacional para notar si cambió su redacción. `textos.json` solo guarda una firma de cada sección, no su texto. Todo el catálogo se recorre en un mes.

`sw.js` guarda en el aparato una copia de la página para usarla sin internet. Siempre se pide primero la versión en línea; si tarda más de 2.5 segundos sale la copia, y la nueva se guarda al llegar. No guarda documentos oficiales.

`pruebas/probar_carga.py` prueba, en un teléfono simulado, que nada salte al cargar, que los datos se pidan pronto y que con mala señal salga la copia guardada. Corre en GitHub junto con la prueba de búsqueda.

`idx/` dice en qué páginas sale cada palabra, en todas las páginas de todos los archivos de cada guía. No guarda frases ni texto. `scripts/indice.py` explica el formato y es lo único que lo escribe. `idx/ant.json` es el índice aparte de las guías antiguas, que solo se buscan si se pide. En «Acerca» se puede guardar el índice completo en el aparato para buscar por dentro sin internet; después solo se bajan los archivos que cambian.

Cada guía detectada aparece ese día sin resumen. `GUIA_NUEVA.md` explica cómo se completa con `scripts/guia_nueva.py`: descarga, resumen, texto para la búsqueda, comparación con la versión anterior y escalas.

## Qué cambió entre versiones

`cambios_guias.json` compara cada guía anterior con la que la sustituye: tema, qué decía, qué dice ahora, por qué importa en la práctica, y la página o sección de cada documento. Las comparaciones están hechas con IA, sin revisión médica, y no copian dosis ni puntos de corte.

## Páginas clave y comparación entre vigentes

`claves.json` dice en qué página empieza el diagnóstico, el tratamiento, la referencia, los algoritmos y los medicamentos de cada documento. Lo calcula `scripts/claves.py` a partir del índice del PDF, y solo guarda una página si el título está de verdad en ella.

`comparadas.json` tiene los temas con dos guías vigentes a la vez y en qué se distinguen, con las páginas de las dos. Las escribe una IA sin revisión médica y no copian dosis ni puntos de corte. Cuando una de las dos se reemplaza o cambia, `guia_nueva.py incorporar` quita la comparación, porque deja de valer.

## Revisión médica de las calculadoras

`#revision` muestra cada tabla junto al enlace a su página original. Lo que el médico marca se guarda solo en su aparato y se envía por un formulario cuando toca «Enviar resultado». Al confirmarse, se agrega `"ok": 1` a la escala en `escalas.json` y deja de decir que no tiene revisión.

## Pruebas de la búsqueda

`pruebas/busquedas.txt` tiene búsquedas reales con lo que debe salir en cada una: nombres, siglas, frases comunes, faltas de ortografía, claves y escalas. `pruebas/probar_busqueda.py` las hace en tamaño de computadora y de celular, y corre en GitHub Actions con cada cambio.

Para probar en tu equipo: `pip install playwright` y `python3 pruebas/probar_busqueda.py` o `python3 pruebas/probar_carga.py`. Necesitan Chrome.

## Copias de respaldo

`copias.bin` relaciona cada enlace oficial con una copia guardada en un Drive privado. Va cifrado y la llave no está en el repositorio. Quien recibe el enlace privado activa las copias en su aparato (`#respaldo`): sus enlaces oficiales pasan por `abrir.html`, que pregunta si el sitio contesta y, si no contesta en 8 segundos, abre la copia. Las copias solo las abre quien además tiene permiso en Drive. A las demás personas no les cambia nada.

## Contador de visitas

Arriba, junto a la versión, salen las visitas y los aparatos. Los suma [Abacus](https://v2.jasoncameron.dev/abacus), un servicio público, con dos contadores en `marvintron.github.io`: `guias-visitas` (una por aparato al día) y `guias-aparatos` (una sola vez por aparato). La página solo envía esa suma. Si el servicio no contesta, el número no aparece y lo demás sigue igual.
