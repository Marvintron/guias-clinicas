# Incorporar una guía nueva

La revisión diaria detecta las guías nuevas, actualizadas o reemplazadas y las enseña ese mismo día con el aviso de que su resumen está pendiente. Este es el procedimiento para completarlas. Lo sigue la tarea diaria, y se puede hacer a mano.

`DIR` es una carpeta de trabajo fuera del repositorio. Ningún PDF se sube aquí.

## 1. Ver qué falta

```
python3 scripts/guia_nueva.py pendientes
```

Si dice «Nada pendiente», no hay más que hacer. Si dice que un documento queda solo en Cambios, leer su título. Los administrativos, como los de uniformes, se quedan ahí con su enlace oficial y no entran a la búsqueda. Si orienta la atención de pacientes, agregarlo. Si hay varias, terminar una antes de empezar la siguiente.

## 2. Reunir los documentos

Primero lo que ya está guardado. Al sitio oficial solo se le pide lo que falte.

```
python3 scripts/guia_nueva.py copias ID
```

Dice qué archivos hacen falta. Buscar cada uno por su nombre entre las copias guardadas y ponerlo donde indica:

- `DIR/pdf`: el documento nuevo. Si la guía ya estaba y cambió su archivo, la copia guardada es la versión anterior y no sirve aquí.
- `DIR/antes`: el documento de la guía que se reemplaza, o la versión anterior de la misma. Con él se compara y se comprueba que existan las páginas que se citan.

Lo que no esté guardado se baja del sitio oficial:

- **Catálogo nacional y PRONAM:** `python3 scripts/guia_nueva.py traer ID DIR`. Una guía del catálogo tarda unos 8 minutos. Si se corta, el mismo comando sigue donde se quedó. `copia DIR` hace un PDF de la guía del catálogo, que solo existe en línea.
- **IMSS e IMSS-Bienestar:** bajar los PDF con el navegador desde su enlace oficial, uno por uno y con 11 segundos o más entre cada uno. Dejarlos en `DIR/pdf` con su nombre original y correr `traer`.

Reglas con los sitios:

- En un PRONAM, `dof` es [ruta, MB, páginas]: compara el PDF del Diario Oficial con el de PRONAM. Pon 0 si el texto es el mismo, o el número de páginas si trae más. Si no se comparó, deja solo dos valores.
- Seguir el `robots.txt` de cada uno. El del IMSS pide 10 segundos entre consultas y permite las páginas de las guías y sus PDF. El del Diario Oficial pide que ningún programa lea sus notas: la fecha se toma del propio documento, y si no la trae se deja vacía.
- Si un sitio rechaza la descarga, parar y avisar. No se insiste, no se cambia el ritmo y no se busca otra forma de entrar.

Las copias nuevas van a la carpeta privada, no al repositorio. Una versión nueva nunca se guarda encima de la anterior: se guarda junto a ella, con la fecha en el nombre.

## 3. Escribir la ficha

`traer` deja `DIR/ficha.json` y el texto de todos los archivos: el principal en `DIR/paginas.json` y los demás, como la guía rápida, en `DIR/otras.json`. `incorporar` agrega todos a la búsqueda por dentro. Leer el documento completo (`DIR/paginas.json`, y la página en imagen cuando haya cuadros o un escaneo) y llenar:

- **entrada:** título en minúsculas, temas (`tp`), pacientes (`p`: `rn`, `ped`, `emb`, `may`), clave, año. `rel` es para guías del mismo tema.
- **resumen:** `de` (de qué trata), `dx` (diagnóstico), `tx` (tratamiento), `ref` (cuándo referir), o `util` si no trata de una enfermedad. Palabras propias, frases cortas con punto final, sin dosis y sin rayas.
- **fechas:** las que dice el documento: `pub`, `act`, y en PRONAM `dof`, `dofa` y `ed`. Si no dice, se deja vacío.
- **contenido** (catálogo): título propio y una línea para cada pregunta, algoritmo, cuadro y tabla de medicamentos. Ver la imagen de cada figura antes de describirla.

## 4. Decidir si reemplaza a otra

`reemplaza` trae las que tienen la misma clave, son anteriores y tratan del mismo tema. `por_confirmar` trae las dudosas y las que solo coinciden en el tema, como un PRONAM y una guía del IMSS con otra clave: comparar el alcance de las dos y ponerlas en `reemplaza` o en `no_reemplaza`.

## 5. Escribir qué cambió

Por cada guía reemplazada, en `cambios`:

```
"85014": {"r": "resumen del cambio", "i": "qué sigue igual",
  "x": [["Diagnóstico", "c", "tema", "antes", "ahora", "en la práctica", [23, 58], [26495, "algoritmo_1"], 1]]}
```

- Si el documento cambió sin cambiar de clave, se compara con su versión anterior guardada: en `cambios` va su propio identificador. La página enseña las páginas de antes sin enlace, porque esa versión ya no está en línea. En el catálogo, `pendientes` dice en `secs` qué secciones cambiaron.
- El tipo es `c` (cambió), `n` (nuevo) o `x` (ya no aparece). El 1 final marca lo más importante.
- Van las páginas del documento anterior y luego las del nuevo. Si es del catálogo, se pone el número de sección o el nombre de la imagen.
- Leer las dos guías. `DIR/antes.json` trae el texto de la anterior por página. Antes de escribir «nuevo» o «ya no aparece», buscar la palabra y sus sinónimos en los dos textos.
- Si cambió una dosis o un punto de corte, decir que cambió, sin copiar la cifra.

## 6. Escalas

```
python3 scripts/guia_nueva.py escalas DIR
```

La segunda lista señala páginas de más a propósito. Hay que ver todas en imagen, y aun así puede faltar alguna: en una prueba con 43 tablas conocidas encontró 41.

- **menciona:** las escalas conocidas que usa la guía, con sus páginas. Quitar las que solo salen en una referencia.
- **tablas:** si la guía trae una tabla de puntos, transcribirla con la imagen de la página a la vista y comparar renglón por renglón: opciones, puntos y niveles. Anotar en `imagen` qué página se comparó. Si la escala ya existe, la versión nueva queda aparte con su año. Nunca se mezclan dos versiones.
- No se copian las escalas con dueño o licencia: solo se enlazan. Ante la duda, no se copia y se explica en `sin_tabla`.
- Si la tabla parece tener una errata, se transcribe como está y se avisa en `av`.
- En `escalas.json`, `ga` dice en qué guías antiguas sale cada escala, con la clave de `sistema.json`. Si `g` está vacío, la escala solo sale en guías antiguas y la página avisa que ya no está vigente. Al incorporar una guía que la usa, `g` se llena y el aviso se quita solo en la lista. Si la guía nueva trae la tabla, transcribirla aparte y ponerla primero.
- `leida_a_ojo` es solo para tablas escaneadas en las que el texto no se puede comprobar solo.

## 7. Comprobar, incorporar y publicar

```
python3 scripts/guia_nueva.py revisar DIR
python3 scripts/guia_nueva.py incorporar DIR
python3 -m unittest discover -s scripts
python3 pruebas/probar_busqueda.py
python3 pruebas/probar_carga.py
```

Si es de PRONAM, leer sus códigos QR con `python3 scripts/leer_qr.py salida.json 'carpeta/*.pdf'`, abrir cada destino, ponerlos en `complementos.json` y agregarlos a `pruebas/codigos_qr.json`. Una prueba comprueba que ninguno se quede sin enlace. El texto de cada material nuevo se agrega a la búsqueda con `indice.agregar(idx, archivo, [(0, 0, [texto de cada página])], 'ref')`. Si está escrito para pacientes, su ficha en `complementos.json` lleva al final un renglón que dice de qué trata.

`incorporar` no escribe nada si la ficha tiene problemas. También recalcula las páginas clave (`claves.json`) y quita de `comparadas.json` las comparaciones de la guía que cambió. Si la nueva convive con otra vigente del mismo tema, se puede escribir otra comparación ahí. Abrir la guía, su comparación y su escala en la página, en computadora y en teléfono. Subir la versión en `index.html` y agregar el renglón en `versiones.json`.

Todo lo que se escribe así aparece como hecho con IA y sin revisión médica. Las calculadoras conservan esa marca hasta que un médico las compare con el documento oficial.

## Si cambia una guía con fechas o una lista por servicio

`herramientas.json` guarda las fechas del embarazo (`emb`, `emx`), el calendario infantil (`nin`), las listas por servicio (`serv`) y los factores de unidades (`uni`).

- Si cambia PRONAM Vacunación (`p4`), PRONAM 1000 días (`p5`), IMSS-028-22 (`n3079`), IMSS-320 (`n3027`) o la guía técnica de IMSS-Bienestar (`b12`), la página avisa sola. Compara cada renglón con la imagen de la página nueva, corrige lo que cambió y el número de página, y pon la fecha de hoy en `d` para quitar el aviso.
- Nunca se infieren semanas ni edades que el documento no diga.
- En `serv`, una guía sustituida se cambia sola por la nueva. Si llega una guía nueva importante para un servicio, agrégala. Revisa el título completo: algunas son solo para menores de 18 años.
