# Incorporar una guía nueva

La revisión diaria detecta las guías nuevas, actualizadas o reemplazadas y las enseña ese mismo día con el aviso de que su resumen está pendiente. Este es el procedimiento para completarlas. Lo sigue la tarea diaria, y se puede hacer a mano.

`DIR` es una carpeta de trabajo fuera del repositorio. Ningún PDF se sube aquí.

## 1. Ver qué falta

```
python3 scripts/guia_nueva.py pendientes
```

Si dice «Nada pendiente», no hay más que hacer. Si hay varias, terminar una antes de empezar la siguiente.

## 2. Bajar el documento

- **Catálogo nacional y PRONAM:** `python3 scripts/guia_nueva.py traer ID DIR`. Una guía del catálogo tarda unos 8 minutos. Si se corta, el mismo comando sigue donde se quedó. `copia DIR` hace un PDF de la guía del catálogo, que solo existe en línea.
- **IMSS e IMSS-Bienestar:** bajar los PDF con el navegador desde su enlace oficial, uno por uno y con 11 segundos o más entre cada uno. Dejarlos en `DIR/pdf` con su nombre original y correr `traer`.
- Si un sitio rechaza la descarga, parar y avisar. No se insiste, no se cambia el ritmo y no se busca otra forma de entrar.

Las copias van a la carpeta privada, no al repositorio.

## 3. Escribir la ficha

`traer` deja `DIR/ficha.json`. Leer el documento completo (`DIR/paginas.json`, y la página en imagen cuando haya cuadros o un escaneo) y llenar:

- **entrada:** título en minúsculas, temas (`tp`), pacientes (`p`: `rn`, `ped`, `emb`, `may`), clave, año. En PRONAM, revisar el Diario Oficial. `rel` es para guías del mismo tema.
- **resumen:** `de` (de qué trata), `dx` (diagnóstico), `tx` (tratamiento), `ref` (cuándo referir), o `util` si no trata de una enfermedad. Palabras propias, frases cortas con punto final, sin dosis y sin rayas.
- **fechas:** las que dice el documento: `pub`, `act`, y en PRONAM `dof`, `dofa` y `ed`. Si no dice, se deja vacío.
- **contenido** (catálogo): título propio y una línea para cada pregunta, algoritmo, cuadro y tabla de medicamentos. Ver la imagen de cada figura antes de describirla.

## 4. Decidir si reemplaza a otra

`reemplaza` trae las que tienen la misma clave, son anteriores y tratan del mismo tema. `por_confirmar` trae las dudosas: comparar el alcance de las dos y ponerlas en `reemplaza` o en `no_reemplaza`.

## 5. Escribir qué cambió

Por cada guía reemplazada, en `cambios`:

```
"85014": {"r": "resumen del cambio", "i": "qué sigue igual",
  "x": [["Diagnóstico", "c", "tema", "antes", "ahora", "en la práctica", [23, 58], [26495, "algoritmo_1"], 1]]}
```

- El tipo es `c` (cambió), `n` (nuevo) o `x` (ya no aparece). El 1 final marca lo más importante.
- Van las páginas del documento anterior y luego las del nuevo. Si es del catálogo, se pone el número de sección o el nombre de la imagen.
- Leer las dos guías. Antes de escribir «nuevo» o «ya no aparece», buscar la palabra y sus sinónimos en los dos textos.
- Si cambió una dosis o un punto de corte, decir que cambió, sin copiar la cifra.

## 6. Escalas

```
python3 scripts/guia_nueva.py escalas DIR
```

- **menciona:** las escalas conocidas que usa la guía, con sus páginas. Quitar las que solo salen en una referencia.
- **tablas:** si la guía trae una tabla de puntos, transcribirla con la imagen de la página a la vista y comparar renglón por renglón: opciones, puntos y niveles. Anotar en `imagen` qué página se comparó. Si la escala ya existe, la versión nueva queda aparte con su año. Nunca se mezclan dos versiones.
- No se copian las escalas con dueño o licencia: solo se enlazan. Ante la duda, no se copia y se explica en `sin_tabla`.
- Si la tabla parece tener una errata, se transcribe como está y se avisa en `av`.
- `leida_a_ojo` es solo para tablas escaneadas en las que el texto no se puede comprobar solo.

## 7. Comprobar, incorporar y publicar

```
python3 scripts/guia_nueva.py revisar DIR
python3 scripts/guia_nueva.py incorporar DIR
python3 -m unittest discover -s scripts
python3 pruebas/probar_busqueda.py
```

`incorporar` no escribe nada si la ficha tiene problemas. Abrir la guía, su comparación y su escala en la página, en computadora y en teléfono. Subir la versión en `index.html` y agregar el renglón en `versiones.json`.

Todo lo que se escribe así aparece como hecho con IA y sin revisión médica. Las calculadoras conservan esa marca hasta que un médico las compare con el documento oficial.
