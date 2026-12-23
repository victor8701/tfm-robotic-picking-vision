# Llenar la mesa: medida, reparto tipo tetris y tanda «hasta llenar»

**Estado:** hecho en el PC y en `MOD_CajaPinza`; probado con pruebas y robot simulado. **Sin probar en RobotStudio.** La app la actualiza otro agente.

## Cada caja
1. Llega al final de la cinta (sensor `CajaEnRecogida` o **CAJA EN POSICIÓN**). El EGM está cerrado y el robot quieto.
2. El PC pregunta (`caja`), la mide y le busca sitio.
3. Si cabe, dice `adelante`: RAPID abre el EGM, el PC la lleva y la deja.
4. Si no cabe, dice `llena`: la caja se queda en la cinta y la tanda acaba con «Mesa llena: N cajas». Si algo falla antes, `parar:<motivo>`.

## Medida con cámara (`celda/medida.py`)
- Solo imágenes posteriores al aviso.
- **Viendo** (naranja en la ventana del PC): la ve, pero se mueve. **Midiendo** (azul): quieta, se guardan datos. **Fijada** (verde).
- Resultado: mediana de al menos 3 medidas seguidas durante 1 s; el giro cuenta que 180° (90° si es casi cuadrada) es la misma caja.
- «Quieta» = entre imágenes el centro se mueve menos de 15 mm, el tamaño menos de 30 mm y el giro menos de 6°. Ajustes: `camara.medida` en el JSON (`quieto_mm`, `quieto_grados`, `ventana_s`, `muestras`).
- Con el móvil por internet llega una imagen cada 0,5 a 1 s: 3 medidas necesitan unos 3 s, dentro de `tMaxCamara` (5 s por defecto; sube en la app «Máximo esperando a la cámara» si hace falta).
- Si en `tMaxCamara` no se estabiliza, **avisa y usa la mediana de lo que haya** (con `camara.medida.estricta: true` para y dice «medida inestable», con cuántas imágenes llegaron y qué cambió). Si nunca ve la caja, para. Mientras mide, la ventana no pide imágenes: se las quedaría la medida. Para verlo imagen a imagen, con la caja puesta: `python -m vision.ver_camara --url <la dirección> --calibracion <camara.json> --z 220 --alto <alto> --color <color> --medir`.
- Con una carpeta de fotos, una foto es una caja.

## Reparto (`celda/planificacion.py`, `Reparto`)
- Una capa; cajas alineadas con la mesa o giradas 90°.
- Deja `mesaJunta` entre cajas y con el borde, y `mesaHueco` por fuera de las caras largas para las mordazas (`anchoDedo` de ancho; 0 = toda la cara).
- **Sin orden fijo** (23-dic-2026): cada caja va donde más conviene para que quepan las siguientes, girada si hace falta. A cada sitio se le pone nota por lo que toca (bordes, otras cajas, zona a la que no se llega), por lo lejos que está y por el hueco que deja para cajas de referencia (`PESO_*`, `CAJAS_REFERENCIA`).
- Entra desde arriba, 30 mm por encima de la caja más alta; si a esa altura no llega, a baja altura en recta por un lado libre.
- Medido sin robot con la mesa de la simulación, 120 tandas al azar hasta la primera que no entra: con las cajas automáticas, de 13,4 a 17,5 de media; con medidas muy distintas (100 a 600 mm), de 7,1 a 9,4. Unas 2,4 y 0,6 de esas cajas se deben a subir el techo del puente de 800 a 950 mm.

## Sin frenos propios
RobotStudio y el puente ya protegen al robot, pero **no saben dónde está la caja**: por eso el PC **sí se para** si la cámara pone la caja fuera de la zona permitida de la recogida (`celda.recogida_estricta`, `true` por defecto desde el 22-dic-2026; con `false` solo avisa y va igualmente). Una medida que no se estabiliza sigue sin parar el PC (avisa y sigue; `camara.medida.estricta` lo activa). Lo que sí sigue comprobando es lo que el puente rechazaría igualmente (espacio del puente, alcance, ventana del EGM).

## Tanda
- `modoTanda` 0 = número fijo; 1 = hasta llenar (máximo 100).
- `seguirLlenando`: por defecto se empieza de cero. En TRUE se parte de `celda/estado_mesa.json`; si la mesa ha cambiado de sitio, tamaño o giro, no sigue.

## Si cambia la celda
Mesa, recogida, alturas, pinza, alcance y zona de la base salen de las variables de RAPID (la app). En simulación, además hay que **mover los objetos 3D** de la estación.

## Falta
- Probar en RobotStudio: que las articulaciones lleguen entrando desde arriba y a los bordes.
- Confirmar el alcance con el propio controlador (`CalcJointT`).
- Los límites del espacio (`LIMITE_*_MM`) siguen en `celda/config.py` y en la configuración del puente.
- Medir las mordazas (grosor y ancho) y ponerlos en la app.
