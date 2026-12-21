# Visita 1 al laboratorio (martes 15-dic-2026): ver la caja con la webcam y cogerla por la cuerda

**Único objetivo:** el robot real detecta una caja con la webcam, la coge por la cuerda y la deja en la mesa. Una caja, un brazo.
**Manual completo, con los comandos:** [en casa](visita_1_casa.md) y [en el laboratorio](visita_1_lab.md) (empieza por lo que no necesita el robot). Esta es la lista corta.
Sustituye a [guion_V1.md](guion_V1.md) (que era de la visita bimanual con RealSense). Es lo mínimo: si una etapa falla, se para ahí
y se anota qué pasó; no se salta a la siguiente.

## Cómo agarra el programa

- El PC mide la caja con la webcam (centro, giro, largo y ancho) y manda al robot al **centro de la tapa**, que es donde está la cuerda.
- Con el agarre **Cuerda** los dedos cierran a esa altura **sobre la tapa** (no pellizcan paredes). La aproximación baja
  en vertical por encima de la cuerda y la caja cuelga de ella hasta la mesa. Ver `altura_agarre` en `celda/planificacion.py`.
- **Dónde se pone:** en la app, Parámetros → *Pinza y agarre* → Modo de agarre **Cuerda** y «Cuerda sobre la tapa» (mm). RAPID se lo manda al PC
  y la app dibuja y comprueba lo mismo que hará el PC. `celda.cuerda_altura_mm` del JSON (`celda/config_celda_lab.json`) es solo el plan B si la
  app no está en Cuerda; en ese caso el PC lo avisa al arrancar («!!! AVISO … agarreModo no es cuerda»).
- Al soltar, la caja queda `holguraSuelta` mm por encima de la mesa (app → Pinza y agarre); 10 mm es el valor de «Valores de la visita».

## Antes de ir (en casa, lunes)

- [ ] Ensayo con la webcam y **la caja con su cuerda** sobre la mesa de casa: doble clic en `scripts\app_camara.bat` (la ventana de la cámara,
      Prueba 12 de [vision.md](vision.md)). Calibrar «en casa» (pestañas 1 a 3), poner la caja con su cuerda y, en la pestaña **4 Detección**,
      ajustar el color hasta que la máscara sea una mancha blanca limpia: la cuerda no debe cambiar el contorno ni el centro. En la **5**, teclear
      el largo y el ancho reales: el error debe salir en verde (< 10 mm). **Guardar todo** deja `celda\camara_lab.json` y la sección `camara` de
      `celda\config_celda_lab.json` (con copia de lo anterior); la ventana recuerda la cámara y la resolución para el martes.
- [ ] Medir la cuerda: mm que sobresale por encima de la tapa, o a qué altura de la base queda el punto donde cierran los dedos →
      `celda.cuerda_altura_mm` en `celda/config_celda_lab.json` (hoy 40, provisional).
- [ ] Medir la caja: largo, ancho y alto reales (la webcam sin profundidad usa `camara.alto_mm`; hoy 120).
- [ ] Llevar el portátil con `TFM_Windows` al día (`git pull`), el puente compilado y ejecutable, la webcam y su cable, el tablero impreso, un
      cable de red, flexómetro y cinta para marcar dónde va la caja.
- [ ] Probar la red en casa: `scripts\configurar_lab.ps1` ([comandos.md](comandos.md) §0 bis) pone las IP del puente, del PC y del controlador
      en `salida_lab\` sin tocar los originales.
- [ ] Llevar la lista de [configuracion.md](configuracion.md) con las IP en blanco para rellenar.

## Etapa 1: leer el controlador (sin mover nada)

- [ ] Versión de RobotWare del OmniCore (la del virtual es 7.12) y modelo exacto del GoFa.
- [ ] **Opción EGM 689-1 instalada.** Es lo que decide si hay ciclo con EGM o hay que usar el plan B.
- [ ] IP del controlador; ping desde el portátil; que el puerto de servicio o la red del laboratorio llegue al puente.
- [ ] **Cómo se abre y cierra la pinza real**: qué salida digital la gobierna y qué entrada confirma que está cerrada. Hoy el módulo usa las
      señales virtuales `PinzaCerrar` y `PinzaCerrada` (`rapid/cfg/EIO/EIO.cfg`); hay que asignarlas a las reales o cambiar el nombre en el módulo.
      Para saberlo sin escribir RAPID: en la app, tarjeta **Pinza** (pestaña Tanda) → **Cerrar** / **Abrir** (RAPID parado) y mirar si la pinza se
      mueve y cuánto tarda la confirmación; **Señales…** cambia el nombre de la salida, de una segunda salida de abrir (si la pinza tiene dos) y de la
      confirmación. Si la pinza no devuelve confirmación: Parámetros → *Pinza y agarre* → «Confirmación de la pinza» = No esperar (`confirmarPinza = FALSE`).
      Anotar los nombres y si hace falta tocar `EIO.cfg`.

**Seguir si:** hay EGM y se sabe cómo se cierra la pinza. **Si no hay EGM:** parar el ciclo aquí; solo se hace la parte de visión (etapa 3).

## Etapa 2: cargar el programa y medir la celda

- [ ] Cargar `MOD_CajaPinza.mod` y `SYS.cfg`/`EIO.cfg` como se hizo en RobotStudio ([manual_robotstudio_cajapinza.md](manual_robotstudio_cajapinza.md)),
      sin tocar el módulo salvo las señales. Instalar la app `CajaPinza` en el HOME del controlador.
- [ ] Poner **Valores de la visita** (Parámetros): modo Real, 1 caja, velocidad 30, recogida con la cámara y holgura 10 mm. Elegir aparte el agarre **Cuerda**.
- [ ] Medir respecto a la **base del robot**, en mm: superficie donde está la caja (`z_cinta`), superficie donde se deja (`z_mesa`), centro de la
      marca de recogida y esquina de la zona de depósito. Con el robot en manual y la pinza hacia abajo sobre cada punto, el botón **Tomar posición
      del robot** de la app (Recogida, Mesa, Punto de espera; RAPID parado) lee el TCP y lo escribe tras confirmar; antes, comprobar
      que el largo de la pinza (`tcpZ`, Parámetros → Movimiento) es el real. Convención: x delante, y a la izquierda, z arriba desde el plano de la base.
      La mesa puede estar por debajo de la base (z negativa, hasta −500) o muy pegada a ella; si la app avisa de que «no cabe», es una estimación:
      se puede iniciar igualmente y el PC dice la causa de cada rechazo.
- [ ] Comprobar el alcance de la recogida y del depósito con el robot en modo manual (sin EGM), moviendo el TCP con el joystick hasta los dos puntos.
- [ ] Masa y TCP de la pinza real (`herrPinza`); hoy son los provisionales (TCP 0,0,147; 0,5 kg).

**Seguir si:** el TCP llega a los dos puntos con la pinza vertical.

## Etapa 3: la cámara (hazla la primera: no necesita el robot; se puede hacer aunque no haya EGM)

- [ ] Fijar la webcam cenital sobre la marca de recogida, a altura conocida y sin que se mueva (después de calibrar no se toca).
- [ ] Doble clic en `scripts\app_camara.bat` (recuerda la cámara, la resolución y lo del ensayo de casa). Arriba dice si la calibración es
      **APROXIMADA** o **MEDIDA**. Con el tablero tendido en la superficie de recogida, pestaña **3 Posición** → «Con el robot»: tocar esquinas con
      el TCP y escribir sus x, y (la calibración pasa a MEDIDA). Si no se llega a tocar esquinas vale «En casa», pero queda APROXIMADA.
- [ ] Pestaña **4 Detección** con la caja y su cuerda sobre la marca (comprobar con luz del laboratorio: madera, blanco, gris o tubo) y pestaña
      **5** con las medidas reales de la caja: el error tiene que salir en verde (< 10 mm). Comprobar el centro con el flexómetro.
- [ ] **Guardar todo.** Si avisa de que la superficie o el punto de recogida no son los de RAPID, poner los mismos en la app del FlexPendant
      (Parámetros → Recogida) o corregirlos en la ventana.

**Seguir si:** el centro medido coincide con el real a 10 mm o menos.

## Etapa 4: la primera caja

Orden de arranque igual que en [comandos.md](comandos.md) §6: puente → PC → controlador real. Velocidad por defecto 100 mm/s; mano en el paro.

- [ ] `python -m celda.ciclo celda\config_celda_lab.json` con la caja sobre la marca; en la app, **CAJA EN POSICIÓN**.
- [ ] Mirar el primer descenso hasta la cuerda sin cerrar; si los dedos no pasan a ambos lados de la cuerda, corregir `cuerda_altura_mm` o el giro de la pinza.
- [ ] Cerrar, subir 10 cm, comprobar que cuelga bien, llevarla a la mesa, soltar, volver a la espera.

## Qué se anota al final

- RobotWare, opción EGM sí/no, IP, nombre de las señales de la pinza.
- `z_cinta`, `z_mesa`, centro de recogida, zona de depósito, `cuerda_altura_mm` y masa de la pinza que quedaron.
- Error de la cámara medido en la etapa 3 (APROXIMADA o MEDIDA) y el color o los parámetros de detección que quedaron.
- Lo que falló y en qué punto se paró (para el plan de la visita 2).
