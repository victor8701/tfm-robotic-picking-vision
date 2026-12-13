"""Textos de ayuda de la ventana de la cámara (`calibracion.app_camara`): qué es y qué se escribe en cada casilla, para quien no sabe nada de visión.

Cada pestaña tiene su ayuda (botón «¿Qué escribo aquí?»). Sin ventana: se prueba con texto. Los números del tablero (columnas, filas, cuadro) son
los de la ventana en ese momento, para que los ejemplos coincidan con lo que se ve en la imagen.
"""
from __future__ import annotations

TITULOS = ("Tablero", "Cámara", "Posición", "Detección", "Probar y guardar")


def _tablero(c: int, f: int, cuadro_mm: float) -> str:
    return f"""TABLERO: qué es y qué escribir

Qué es: una hoja con cuadros blancos y negros, como un tablero de ajedrez, que IMPRIMES. Es la regla de la cámara: como el programa sabe lo que mide cada cuadro, sabe la escala de la imagen.

Qué escribir (3 números):

• COLUMNAS = {c}
  Cuántas ESQUINAS INTERIORES hay en una fila, mirando el tablero en horizontal. Una esquina interior es un punto donde se tocan cuatro cuadros (dos blancos y dos negros). Las esquinas del borde de la hoja NO cuentan.
  Truco: cuenta los cuadros de una fila y réstale 1. Tu tablero tiene {c + 1} cuadros de ancho, así que son {c}.

• FILAS = {f}
  Lo mismo en vertical: {f + 1} cuadros de alto, así que son {f}.

• CUADRO (mm) = {cuadro_mm:g}
  El lado de UN cuadro de la hoja impresa, medido con una regla, en milímetros. Si imprimiste al 100 % saldrán unos 25. Mídelo siempre: si la impresora cambió la escala, vale el número que mides tú, no el que debería salir.

Regla: una de las dos cuentas tiene que ser par y la otra impar (9 y 6 valen; 8 y 6 no, porque el origen quedaría ambiguo).

Después de cambiar un número, pulsa «Aplicar el tablero». «Guardar tablero para imprimir» lo deja en una hoja A4 (o A3 si el cuadro es grande) a escala exacta: imprímela al 100 %, sin «ajustar a la página».

Tablero lejos de la cámara: en la imagen de las pestañas 2 y 3 sale el tamaño de los cuadros en píxeles. Con 20 px o más va sobrado; con menos de 12 px está demasiado lejos (acércalo, imprime uno mayor en A3 con un cuadro de 35 mm o sube la resolución).
"""


def _camara(c: int, f: int, cuadro_mm: float) -> str:
    return f"""CÁMARA: los «intrínsecos» (para qué y qué hacer)

Para qué: toda lente deforma un poco la imagen. Con unas 15 fotos del tablero el programa calcula cuánto (se llama calibrar los intrínsecos). Se hace UNA vez por cámara y resolución.

Qué hacer:
 1. Pon la cámara FIJA donde va a trabajar y a su altura de trabajo.
 2. Pon el tablero ENTERO en la imagen. Cuando lo ve, dibuja sus esquinas y las flechas de las COLUMNAS (naranja) y de las FILAS (magenta), y dice el tamaño de los cuadros.
 3. Pulsa «Guardar foto (Espacio)». Mueve el tablero a otro sitio, inclínalo (como una hoja medio levantada) y repite. Lleva el tablero hacia los bordes y las esquinas de la imagen, y haz también fotos más cerca y más lejos. Hasta 15 fotos.
 4. Pulsa «Calcular los intrínsecos». Dice el error: menos de 0,5 px es bueno; más de 1 px, repite con más variedad.

Los botones:
• AUTOMÁTICO: guarda sola cada foto cuando el tablero se queda quieto.
• QUITAR LA ÚLTIMA / BORRAR TODAS: por si una foto salió mal.
• «Usar los intrínsecos de un camara.json anterior»: si ya calibraste esta MISMA cámara con la MISMA resolución, no repitas las fotos.
• CAMPO DE VISIÓN (°): solo si no haces fotos. Es lo ancha que ve la cámara en horizontal, en grados. Una webcam normal: entre 60 y 70. Un MÓVIL con gran angular: entre 100 y 120. Si no lo sabes (o la caja sale más grande o más pequeña de lo real), escribe en «Altura de la cámara» los mm que hay de la lente al tablero (medidos con una cinta) y pulsa «Calcular el °»: con el tablero a la vista, la ventana deduce el campo de visión. Sale menos preciso que las fotos.

Si cambias de cámara, de resolución o de enfoque, hay que repetirlo.
"""


def _posicion(c: int, f: int, cuadro_mm: float) -> str:
    return f"""POSICIÓN: dónde está la cámara respecto al robot

Para qué: el programa necesita saber en qué punto del mundo del robot está la cámara y hacia dónde mira. Así convierte «la caja está en este píxel» en «el centro de la caja está en X, Y milímetros del robot».

El mundo del robot (todo en milímetros, desde el centro de la base del robot): X hacia delante, Y hacia la izquierda y Z hacia arriba.

Antes de nada: la cámara FIJA (ya no se toca) y el tablero PLANO, tendido sobre la superficie donde irán las cajas, ENTERO en la imagen.

CÓMO SE NUMERAN LAS ESQUINAS DEL TABLERO. Cada esquina interior tiene dos números: (COLUMNA, FILA). La imagen te lo marca:
 • La esquina (0,0) es el ORIGEN: la que tiene fuera el cuadrado NEGRO de la esquina de la hoja. Con la hoja derecha (el texto del pie abajo) es la de arriba a la izquierda; si giras el tablero, la (0,0) se va con él y no cambia de esquina. Sale rotulada «0,0 ORIGEN» en la imagen: fíate de lo que ves rotulado.
 • Las COLUMNAS (flecha naranja) van a lo largo del lado largo del tablero: de 0 a {c - 1}.
 • Las FILAS (flecha magenta) van a lo largo del lado corto: de 0 a {f - 1}.
 • Las otras tres esquinas de las puntas son «{c - 1},0» (al otro extremo de las columnas), «0,{f - 1}» (al otro extremo de las filas) y «{c - 1},{f - 1}» (la opuesta al origen). Con la hoja derecha: arriba a la derecha, abajo a la izquierda y abajo a la derecha.
 Con «Con el robot» marcado, cada una lleva además su número entre corchetes: [1], [2], [3] las que tocas y [v] la que solo comprueba.

OPCIÓN A: «En casa» (sin robot; la calibración sale APROXIMADA)
 Tú decides dónde está el tablero en el mundo del robot:
 • CENTRO X y CENTRO Y: dónde has puesto el CENTRO del tablero, en mm desde la base del robot. Para imitar la recogida, deja 700 y 0.
 • GIRO (°): cuánto está girado el tablero respecto al eje X del robot. 0 si lo pones recto.

OPCIÓN B: «Con el robot» (la buena, la del laboratorio; sale MEDIDA)
 1. Lleva el robot, en manual y despacio, hasta que la punta de la herramienta (el TCP) TOQUE una esquina del tablero.
 2. Lee la posición X, Y del TCP en el FlexPendant (pantalla de posición del movimiento manual, en coordenadas de la «Base» y con el objeto de trabajo wobj0). También la da la app «Celda de cajas» al pulsar «Tomar posición del robot» antes de confirmar (puedes cancelar).
 3. Escribe una línea en el cuadro de esquinas:   columna,fila:x,y
    por ejemplo   0,0:612.5,-103.2   (la esquina origen está en X = 612,5 e Y = -103,2 mm). Usa punto para los decimales.
 4. Haz lo mismo con las esquinas 0,0 · {c - 1},0 · 0,{f - 1} (una línea cada una).
 5. La cuarta, {c - 1},{f - 1}, escríbela con «v » delante (v {c - 1},{f - 1}:x,y): no entra en el cálculo, solo comprueba el resultado.
 6. Las líneas que empiezan por # no cuentan. Si dejas una línea sin números (0,0:) la ventana te avisa en vez de calcular con datos falsos.

ALTURA z (mm), en las dos opciones: la altura de la superficie donde está el tablero, desde el plano de la base del robot. Con el robot, es la z que lee el TCP cuando toca el tablero. En casa, déjala en 220.

Luego pulsa «Calcular la posición de la cámara». En el resultado, «VALIDACIÓN: error…»: menos de 2 mm, muy bien; menos de 5 mm, aceptable; más, repite (la punta no tocaba bien la esquina, o se movió la cámara o el tablero).
"""


def _deteccion(c: int, f: int, cuadro_mm: float) -> str:
    return """DETECCIÓN: enseñar al programa a reconocer la caja

Para qué: el programa encuentra la caja por su COLOR. Aquí ajustas qué colores cuentan como caja. A la derecha ves la MÁSCARA: lo que el programa toma por caja sale en BLANCO. Buscas una mancha blanca limpia sobre la caja y nada más.

UNA SOLA CAJA. El programa usa una sola caja, igual que la celda: la MAYOR de las que no tocan el borde de la imagen. En la imagen solo se dibuja esa (en amarillo, con sus medidas) y arriba dice «1 caja» y cuántas manchas más ignora. En la máscara, la elegida va con contorno verde y las ignoradas con uno rojo fino. Si elige mal (una mancha que no es la caja), afina el color hasta que solo la caja quede en blanco, o aparta lo que sobra de la imagen. Una caja que toca el borde de la imagen no cuenta: muévela hacia el centro.

IMAGEN FIJA. El botón «Congelar imagen» (debajo de la imagen) la deja quieta: nada baila mientras ajustas el color y la lectura se queda fija. «Volver al vivo» la suelta. Los números que se ven sobre la caja son la MEDIANA de las últimas imágenes, no los de un solo fotograma.

• COLOR DE LA CAJA: «Marrón» y «Negro» traen valores ya preparados. «Otro (a mano)» te deja ajustarlos tú.
• CUENTAGOTAS: pincha con el ratón sobre la caja, en la imagen, y el rango de color se rellena solo. «Deshacer» quita el último pinchazo.
• H, S, V (mín y máx): el rango de color a mano. H es el tono (el color en sí: marrón, rojo…), S la saturación (lo vivo o apagado que es) y V el brillo (lo claro u oscuro). Todo lo que cae entre el mínimo y el máximo de los tres sale en blanco.
• ÁREA MÍN. (px): tamaño mínimo, en píxeles de la imagen, que ha de tener una mancha para contar como caja. Sirve para descartar motas.
• LADO MÍN. (mm): lo mismo en milímetros reales: si el lado más corto de lo detectado es menor, se descarta.
• QUITAR MOTAS (px): borra los puntitos blancos sueltos de la máscara. Más grande, más limpieza.
• CERRAR HUECOS (px): rellena los agujeros dentro de la mancha de la caja (por ejemplo, los que deja una cuerda o un reflejo).
• ALTO CAJA (mm): la altura real de la caja. Una webcam no mide altura: se la dices tú.

Prueba con la caja y su cuerda y con la luz que habrá cuando se use. La cuerda no debe cambiar el contorno ni el centro de la mancha.
"""


def _probar(c: int, f: int, cuadro_mm: float) -> str:
    return """PROBAR Y GUARDAR: comprobar el error y guardar

Para qué: comprobar que el programa mide bien una caja de verdad y guardar la calibración y la detección donde las lee la celda.

• ALTO DE LA CAJA (mm): la altura real de la caja (el mismo número de la pestaña Detección).
• MARCAR CAJAS: dibuja en la imagen la caja que usa el programa (solo una: la mayor que no toque el borde).
• CONGELAR IMAGEN (botón debajo de la imagen): deja la imagen fija y la lectura no cambia, para compararla con la regla con calma. «Volver al vivo» la suelta.
• LARGO y ANCHO (mm): mide con una regla la TAPA de tu caja de prueba y escríbelo. El programa lo compara con lo que mide él y te dice el ERROR en mm. En verde: menos de 10 mm.
• DÓNDE ESTÁ SU CENTRO (opcional) x, y: si pusiste la caja en un punto cuya posición conoces (mm en la base del robot), escríbela y verás cuánto se equivoca el programa al localizarla.
• Pinchar en la imagen: da las coordenadas del punto, en mm.
• GUARDAR EL camara.json EN: dónde se guarda la calibración (ya viene bien puesto).
• GUARDAR TODO: guarda la calibración y los ajustes de detección donde los lee la celda, y deja una copia de lo anterior. Es el botón que importa.
• GUARDAR SOLO LA CALIBRACIÓN: solo el camara.json.

Arriba pone si la calibración es APROXIMADA (tablero «en casa» o solo el campo de visión) o MEDIDA (fotos del tablero y esquinas tocadas con el robot).
"""


_TEXTOS = (_tablero, _camara, _posicion, _deteccion, _probar)


def texto_ayuda(pestana: int, columnas: int = 9, filas: int = 6, cuadro_mm: float = 25.0) -> str:
    """La ayuda de una pestaña (0 Tablero … 4 Probar y guardar), con los números del tablero que hay ahora en la ventana."""
    if not 0 <= pestana < len(_TEXTOS):
        raise ValueError(f"no hay pestaña {pestana}")
    return _TEXTOS[pestana](int(columnas), int(filas), float(cuadro_mm))
