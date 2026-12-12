# Visita 1 (martes 15-dic): notas del usuario

Lo que **no** es para el programador. El encargo para el programador está en [visita_1_prevenir.md](visita_1_prevenir.md); el orden de la visita, en [visita_1_cuerda.md](visita_1_cuerda.md).

## Preguntar ya al laboratorio

1. RobotWare (≥ 7.12) y opciones: **EGM** y **Multitasking** (T_COM es una segunda tarea).
2. Permisos para cargar módulos y configuración, reiniciar y hacer copia de seguridad.
3. Red: ¿puerto de servicio (`192.168.125.1`) o red del laboratorio? IP del controlador y, en su red, una IP fija para el portátil.
4. Pinza: salidas (¿abrir y cerrar por separado?), entrada que confirma, masa y TCP.
5. Fotos con cinta de las dos mesas: **altura sobre el plano de la base** y hacia dónde apunta X.
6. Dónde fijar la cámara por encima; normas y horario.

## Qué IP poner

La del **portátil**, la que ve el controlador por el cable (no la del robot).
- Cable al **puerto de servicio**: el controlador suele ser `192.168.125.1` y reparte IP por DHCP; el portátil tomará una `192.168.125.x`. Es lo documentado por ABB, sobre todo para IRC5: confirmarlo en el laboratorio ([PC SDK](https://developercenter.robotstudio.com/api/pcsdk/articles/Manual/Installation-and-development-environment/How-to-set-up-your-PC-to-communicate-with-robot.html), [foro de ABB](https://tech-community.robotics.abb.com/t/enabling-and-using-rws-on-a-real-controller/11745)).
- Cable a la **red del laboratorio**: pedir una IP fija para el portátil.
- Se lee con `ipconfig` («Dirección IPv4» del adaptador USB-Ethernet, no la de la Wi-Fi ni la `172.x` de WSL). Se comprueba con `ping <IP del controlador>`.
- Con el script de la tarea 2 basta dar la IP del controlador.

## Controlador ajeno

- Se carga por Ethernet con RobotStudio, como siempre. Pendrive solo como plan B: si el laboratorio no deja conectar el portátil, el FlexPendant carga módulo y configuración desde USB.
- Copia de seguridad del controlador antes de cargar `SYS`, `EIO`, módulo y app (la app aparece tras reiniciar).
- La hoja de visita pide la opción EGM «689-1» (numeración de RobotWare 6); en OmniCore con RobotWare 7 se cita [3124-1](https://flowstate.intrinsic.ai/docs/guides/commission_solution/set_up_robot/abb_rws_egm_setup/). Confirmarlo.
- Sin Multitasking no existe T_COM.

## Soporte de la cámara

El brazo en espera no tapa la caja. Holgura física: la brida espera a 630–690 mm de la base, cerca de la recogida. Cámara y soporte a ≥ 900 mm o fuera de ese recorrido; comprobarlo con el joystick, despacio, antes del primer ciclo.

## Anotado, sin encargar al programador

- **Prueba de alcance.** `MOD_PruebaAlcance.mod` y la rutina `prueba_alcance` de `MOD_CajaPinza.mod` llevan la pinza por puntos fijos de la simulación (espera 600, −6,5, 543; recogida 700, 0; depósito −220, 542). **No ejecutarlas en el laboratorio tal cual**: son puntos sin sentido allí. Idea para más adelante: que los puntos salgan de las medidas reales (recogida, mesa, espera) y probar el centro y las cuatro esquinas de la mesa a altura segura. Mientras tanto, comprobar el alcance con el joystick.
- **Cuerda y pinza.**
  - Asa que se mantenga de pie (≥ 40 mm sobre la tapa) y de otro color que el cartón.
  - `h` = `alto_mm` + `cuerda_altura_mm` (hoy 120 + 40): la webcam no mide altura.
  - RAPID espera `PinzaCerrada` 3 s y para si no llega (una cuerda fina puede no cerrarla).

## Descartado

- Caja manual para probar sin cámara: la caja se identifica solo por cámara.
- Error claro o reescalado si cambia la resolución, foto de fondo con una tecla y enfoque fijo.

## Llevar y reglas del día

Portátil y cargador · webcam, trípode y USB largo activo · adaptador USB-Ethernet y cable · tablero impreso al 100 % · flexómetro y cinta · cartulina lisa · caja y cuerda de repuesto · punta para tocar esquinas · bandeja de ~50×40 cm por si no hay mesa de depósito · pendrive (plan B).

Primer ciclo a 30 mm/s con la mano en el paro. Guarda `registros/puente.csv`, la consola, fotos y vídeo (valen para la memoria). Si una etapa falla, anota y para.
