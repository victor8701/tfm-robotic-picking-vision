# Visita 1 al laboratorio (martes 15-dic-2026): ver la caja con la webcam y cogerla por la cuerda

**Único objetivo:** el robot real detecta una caja con la webcam, la coge por la cuerda y la deja en la mesa. Una caja, un brazo.
Sustituye a [guion_V1.md](guion_V1.md) (que era de la visita bimanual con RealSense). Es lo mínimo: si una etapa falla, se para ahí
y se anota qué pasó; no se salta a la siguiente.

## Cómo agarra el programa

- El PC mide la caja con la webcam (centro, giro, largo y ancho) y manda al robot al **centro de la tapa**, que es donde está la cuerda.
- Con `celda.cuerda_altura_mm` en el JSON, los dedos cierran a esa altura **sobre la tapa** (no pellizcan paredes). La aproximación baja
  en vertical por encima de la cuerda y la caja cuelga de ella hasta la mesa. Ver `altura_agarre` en `celda/planificacion.py`.
- Lo lee solo el PC (`celda/config_celda_lab.json`): RAPID y la app no cambian.

## Antes de ir (en casa, lunes)

- [ ] Ensayo con la webcam y **la caja con su cuerda** sobre la mesa de casa: `vision.ver_camara` ([comandos.md](comandos.md) §6). Comprobar
      que la caja se identifica con la cuerda puesta (la cuerda no debe cambiar el contorno ni el centro). Si falla, ajustar el color (Prueba 5
      de [vision.md](vision.md)).
- [ ] Medir la cuerda: mm que sobresale por encima de la tapa, o a qué altura de la base queda el punto donde cierran los dedos →
      `celda.cuerda_altura_mm` en `celda/config_celda_lab.json` (hoy 40, provisional).
- [ ] Medir la caja: largo, ancho y alto reales (la webcam sin profundidad usa `camara.alto_mm`; hoy 120).
- [ ] Llevar el portátil con `TFM_Windows` al día (`git pull`), el puente compilado y ejecutable, la webcam y su cable, el tablero impreso, un
      cable de red, flexómetro y cinta para marcar dónde va la caja.
- [ ] Llevar la lista de [configuracion.md](configuracion.md) con las IP en blanco para rellenar.

## Etapa 1: leer el controlador (sin mover nada)

- [ ] Versión de RobotWare del OmniCore (la del virtual es 7.12) y modelo exacto del GoFa.
- [ ] **Opción EGM 689-1 instalada.** Es lo que decide si hay ciclo con EGM o hay que usar el plan B.
- [ ] IP del controlador; ping desde el portátil; que el puerto de servicio o la red del laboratorio llegue al puente.
- [ ] **Cómo se abre y cierra la pinza real**: qué salida digital la gobierna y qué entrada confirma que está cerrada. Hoy el módulo usa las
      señales virtuales `PinzaCerrar` y `PinzaCerrada` (`rapid/cfg/EIO/EIO.cfg`); hay que asignarlas a las reales o cambiar el nombre en el módulo.

**Seguir si:** hay EGM y se sabe cómo se cierra la pinza. **Si no hay EGM:** parar el ciclo aquí; solo se hace la parte de visión (etapa 3).

## Etapa 2: cargar el programa y medir la celda

- [ ] Cargar `MOD_CajaPinza.mod` y `SYS.cfg`/`EIO.cfg` como se hizo en RobotStudio ([manual_robotstudio_cajapinza.md](manual_robotstudio_cajapinza.md)),
      sin tocar el módulo salvo las señales. Instalar la app `CajaPinza` en el HOME del controlador.
- [ ] Medir respecto a la **base del robot**, en mm: superficie donde está la caja (`z_cinta`), superficie donde se deja (`z_mesa`), centro de la
      marca de recogida y esquina de la zona de depósito. Anotarlos y ponerlos en la pestaña Parámetros de la app.
- [ ] Comprobar el alcance de la recogida y del depósito con el robot en modo manual (sin EGM), moviendo el TCP con el joystick hasta los dos puntos.
- [ ] Masa y TCP de la pinza real (`herrPinza`); hoy son los provisionales (TCP 0,0,147; 0,5 kg).

**Seguir si:** el TCP llega a los dos puntos con la pinza vertical.

## Etapa 3: la cámara (se puede hacer aunque no haya EGM)

- [ ] Fijar la webcam cenital sobre la marca de recogida, a altura conocida y sin que se mueva.
- [ ] Calibrar con el tablero (`calibracion.camara`, Prueba 7 de [vision.md](vision.md)): hace falta que la caja medida caiga donde está de verdad
      (comprobar con el flexómetro: error menor de 10 mm).
- [ ] Con la caja encima de la marca: `vision.ver_camara` muestra contorno y centro correctos.

**Seguir si:** el centro medido coincide con el real a 10 mm o menos.

## Etapa 4: la primera caja

Orden de arranque igual que en [comandos.md](comandos.md) §6: puente → PC → controlador real. Velocidad por defecto 100 mm/s; mano en el paro.

- [ ] `python -m celda.ciclo celda\config_celda_lab.json` con la caja sobre la marca; en la app, **CAJA EN POSICIÓN**.
- [ ] Mirar el primer descenso hasta la cuerda sin cerrar; si los dedos no pasan a ambos lados de la cuerda, corregir `cuerda_altura_mm` o el giro de la pinza.
- [ ] Cerrar, subir 10 cm, comprobar que cuelga bien, llevarla a la mesa, soltar, volver a la espera.

## Qué se anota al final

- RobotWare, opción EGM sí/no, IP, nombre de las señales de la pinza.
- `z_cinta`, `z_mesa`, centro de recogida, zona de depósito, `cuerda_altura_mm` y masa de la pinza que quedaron.
- Error de la cámara medido en la etapa 3 y si hubo que tocar el color.
- Lo que falló y en qué punto se paró (para el plan de la visita 2).
