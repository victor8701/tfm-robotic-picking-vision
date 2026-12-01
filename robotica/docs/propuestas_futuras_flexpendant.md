# App «Celda de cajas» (FlexPendant): propuestas a futuro

**Estado:** propuestas, nada implementado · **Fecha:** 1 de diciembre de 2026 · **App:** `robotica/flexpendant/CajaPinza/`

## 1. ABORTAR: nombre, sitio y recuperación

**Hoy.** Botón rojo «■ ABORTAR», arriba a la derecha y siempre visible. Para la tanda con Stop y PP a Main (`app.js`, función `alPulsarAbortar`). Su popup aclara que no es una parada de emergencia, pero el operario no suele leer los popups. Si se aborta con una caja en la pinza, la pinza queda cerrada y la pantalla no tiene ningún control para abrirla.

**Propuestas**
- Renombrarlo «PARAR TANDA» y bajarlo al pie de la pantalla, separado de los botones de acción.
- Botón «Abrir pinza» con confirmación, solo con el programa parado.
- Mostrar en la cabecera el estado de la parada de emergencia física, si hay una señal que la app pueda leer (ver 3).

**Pendiente de decidir:** quién libera la caja tras un aborto, el operario desde la app o el técnico con RobotStudio.

## 2. CAJA EN POSICIÓN: confirmación

**Hoy.** Se envía con un toque y sin confirmación (`app.js`, función `alPulsarCaja`). En pantalla táctil, un toque mal dado arranca el EGM.

**Propuestas**
- Mantener pulsado un segundo, en lugar de un toque.
- O un popup de confirmación, como el de INICIAR TANDA.

## 3. Señal de parada de emergencia

**Hoy.** La app no lee la seta de emergencia. Lee `CajaEnRecogida`, `CintaMover`, `PinzaCerrar` y `PinzaCerrada` (`README.md`).

**Pendiente:** comprobar si el controlador o el PLC pueden exponer la seta a RAPID. Si es posible, mostrarla en la cabecera.

## 4. Tetris de cajas

## Pendiente (no es una propuesta)

- Probar la app contra el controlador **real**. El virtual ya está probado (README actualizado, sección «Sin probar»).
- Confirmar la resolución real de la pantalla del FlexPendant. La app está pensada para 1280×800.
