# App `Celda de cajas` (FlexPendant del GoFa)

App web de OmniCore (App SDK 1.6.0, copiado de la práctica de Robótica Industrial) para llevar la celda de cajas desde el FlexPendant. Habla con `MOD_CajaPinza` por RWS: lee sus PERS `hmi*` y las de la tanda y escribe las órdenes y los ajustes.

## Qué hace
| Zona | Contenido |
|---|---|
| Cabecera | Estado del programa, PC y modo, y **ABORTAR** (Stop + PP a Main por RWS, con confirmación; no es un paro de emergencia). |
| Momento | En qué fase está la celda (tabla `FASE_*` de `MOD_CajaPinza.mod`), caja en curso, progreso y los pasos numerados de una caja. Al acabar la tanda (o al abortarla o parar por error), el **resumen**: resultado, cajas colocadas, duración, tiempo medio por caja, veces que se cerró y abrió la pinza e incidencias. |
| Acciones | **INICIAR TANDA** y **CAJA EN POSICIÓN**, fijos al pie de la pantalla: se ven aunque la pantalla sea pequeña. |
| Pinza | Tarjeta con el estado de la pinza según las señales: **ABIERTA**, **CERRADA**, CERRANDO…/ABRIENDO… y SIN CONFIRMACIÓN (más de 3 s sin que `PinzaCerrada` siga a la orden, lo mismo que espera RAPID). Dos luces, `PinzaCerrar` (orden) y `PinzaCerrada` (confirmación), y cuántas órdenes de cerrar y abrir se han visto en la tanda, con la última y la caja. Si no lee las señales dice SIN LECTURA (suelen faltar `Access Level = All`). Botones **Cerrar** y **Abrir** (con «Se moverá la pinza: manos fuera») que escriben la salida por RWS (`setSignalValue`: 1 cierra, 0 abre) y miden lo que tarda la confirmación («Confirmada en 0,8 s») o dicen «SIN CONFIRMACIÓN» pasado `tMaxPinza`; con `confirmarPinza = FALSE` no esperan. Se apagan con la tanda en marcha, con el motivo, y valen con el mismo criterio que los ajustes (RAPID parado o esperando INICIAR). **Señales…** deja cambiar el nombre de la salida de cerrar, de una segunda salida de abrir (vacía = una sola) y de la confirmación; se guardan en el navegador del FlexPendant. |
| Ajustes de la tanda | Cajas (1–100), Simulación o Real, giro al azar (con «Nueva secuencia») o fijo. Además, si se espera el botón en cada caja y si los avisos de RAPID salen también en el FlexPendant. Solo se editan antes de iniciar o al terminar; el interruptor del botón vale también durante la tanda (desde la caja siguiente). En Real, la cabecera y esta columna se pintan en ámbar con «MODO REAL». |
| Pestaña Mesa de depósito | Zona de la mesa (esquina, largo, ancho, **altura de −500 a 800 mm**, hueco para las mordazas, **giro** y **junta**), caja de referencia (la mayor caja, y si en simulación las cajas miden distinto), y un dibujo de la mesa con los sitios y, en rojo, lo que el robot no alcanza. Estima cuántas caben y, si la tanda no cabe (cajas iguales), avisa pero deja iniciar igualmente (la estimación de la app es solo una estimación; el PC comprueba cada caja). Arriba, la convención de ejes (x delante, y a la izquierda, z arriba desde el plano de la base, primera esquina = x e y menores, giro antihorario). **Tomar posición del robot → esquina y altura** lee dónde está el TCP y rellena la esquina y la altura. Por defecto, la mesa de la simulación. |
| Pestaña Parámetros (el botón ⓘ de cada sección explica para qué sirve) | Ajustes de puesta en marcha en seis secciones: **Recogida** (posición fija o de cámara y zona permitida, corrección de la cámara, altura de la cinta), **Cámara** (solo Real: la carpeta de fotos de ensayo que lee el PC, elegida entre las que da el PC, con el número de fotos y el estado; no entra en el CSV, y «Valores por defecto» la deja en la cámara de la celda), **Pinza y agarre** (giro, altura de agarre por **porcentaje, desde la tapa o por la cuerda** —en Cuerda, «Cuerda sobre la tapa» son los mm de la cuerda por encima de la tapa y el solape y la apertura no cuentan—, mínimo, alto mínimo, apertura y grosor del dedo, largo de la pinza, margen, **holgura al soltar** y si se espera la confirmación `PinzaCerrada`), **Carga de la pinza** (masa y centro de gravedad que RAPID carga en `herrPinza`), **Tiempos** (pausas y esperas máximas) y **Movimiento y seguridad** (velocidad, suelo, punto de espera, límite del EGM). Las secciones Recogida y Movimiento tienen **Tomar posición del robot**: lee dónde está el TCP (RWS, `tool0` más el largo `tcpZ` de la app) y, tras confirmar, rellena Recogida X/Y y altura de la cinta, o el punto de espera; solo con RAPID parado, y no escribe nada si algún valor no cabe en su campo. Los protegidos piden confirmación; durante la tanda, todo bloqueado. El PC los lee de RAPID: no hay que tocar el JSON. Botones **Valores de la visita** (cinco ajustes: modo Real, 1 caja, velocidad 30 mm/s, recogida con la cámara y holgura al soltar 10 mm; nada más, el agarre por cuerda se elige aparte), **Valores por defecto** (con confirmación), **Guardar en fichero** y **Cargar de fichero**: CSV `parametro;valor;unidad;descripcion` en `$HOME/parametros/<nombre>.csv` del controlador, con el nombre que se teclea; al cargar se ve qué cambia y se ignoran las líneas que no valen. |
| Orientación de la caja | Dibujo desde arriba (giro antihorario, x a la derecha, y hacia arriba, la cinta avanza en +y), el giro que puso RAPID, el que lee el PC y si coinciden, la lista de giros de la tanda y las señales (sensor, cinta, orden de cerrar y pinza cerrada). |

## Hasta que no entren, y cajas puestas a mano
- **Cuántas → Hasta que no entren** (por defecto, `modoTanda` = 1): no se dice antes cuántas caben; se colocan según llegan y la tanda acaba con «No entran más cajas». El dibujo de la mesa enseña solo las que hay de verdad. **Número fijo** es la tanda de `nCajas` de antes, con su estimación.
- **Las cajas → Las pongo yo** (solo Simulación): antes de cada caja RAPID espera (`FASE_ESPERA_MANO`); se escriben largo, ancho, alto, giro y **X en la cinta** (a lo ancho, 500–900; 700 = centro) y se pulsa **PONER CAJA**, o **No vienen más**. La caja sale del principio de la cinta y para en el sensor, como las automáticas. Se puede pasar de automáticas a a mano (y al revés) y cambiar **Cuántas** y el número **durante la tanda**: vale desde la siguiente caja.
- **3D:** el complemento CajasVariables estira la caja a sus medidas, la pone en su X de la cinta y dibuja la mesa (`MesaDeposito`, desde `HOME/mesa.csv`) con las medidas de la pestaña Mesa; oculta `mesa_marron`.

## Valores por defecto y qué se guarda
Los ajustes son PERS de `MOD_CajaPinza`, así que siguen ahí al cerrar y volver a abrir la app (que no escribe nada al abrirse). Solo vuelven a los valores del módulo al recargar `MOD_CajaPinza.mod`. Lo que la app escribe aparte va **dentro de su propia carpeta en el controlador**, `HOME/WebApps/CajaPinza/datos/`, para que al traer de vuelta la carpeta de la app viaje todo con ella: `parametros/<nombre>.csv` (los ficheros de «Guardar en fichero»), `parametros/ultimos_ajustes.csv` (se reescribe solo 2 s después de cada cambio de un ajuste: lo último que se usó, aunque no se guardara) y `tandas/historial.csv`, una línea por tanda acabada, abortada o parada por error (fecha, modo, cajas pedidas y colocadas, resultado, duración, tiempo medio por caja, veces que se cerró y abrió la pinza, incidencias y motivo). Separado por `;`, como los parámetros. Si ahí no se puede escribir (sin permiso), usa las carpetas de antes, `$HOME/parametros` y `$HOME/tandas` (y siempre lista también los `.csv` de la de antes), y la pestaña Parámetros lo dice. La carpeta `datos/parametros` del repositorio lleva ya `primer_contacto_posiciones_fijas.csv`.

## Modo Ir a punto
Es el tercer botón de la fila **Modo** de *Ajustes de la tanda* (**Simulación · Real · Ir a punto**): al elegirlo, la pantalla enseña esto en lugar de lo de la tanda (sin INICIAR TANDA, cajas ni giros) y la cabecera sale en ámbar con «IR A PUNTO». No cambia `modoSimulacion` de RAPID: pulsar Simulación o Real vuelve a la tanda. Se desactiva con la tanda en marcha. Lleva las puntas de los dedos (el TCP de la pinza) a unas coordenadas X, Y, Z del sistema Base del robot; **lo que se deja vacío se queda como está** (la app lee la posición justo al pulsar). Va en línea recta o por articulaciones, a la **Velocidad máxima** de Parámetros (entre 5 y 250 mm/s) y sin cambiar la orientación. Pide confirmación con las coordenadas y la distancia. Solo vale con RAPID en marcha y esperando INICIAR TANDA (tras Play): la app escribe `irX`, `irY`, `irZ`, `irModo` e `irOrden = 1` y RAPID (`IrAPunto`, en `T_ROB1`) contesta `irOrden` 3 (llegado) o 4 (fallo, con `irMensaje`). Necesita el `MOD_CajaPinza` nuevo en `T_ROB1` y `T_COM`: con el antiguo la pestaña lo dice y no deja moverse. Si el punto no se alcanza o un eje llega a su límite, lo para el controlador de ABB (no hay límites propios).

## Sin modo técnico ni código
La app lo enseña todo desde el principio: Tanda, Mesa de depósito y Parámetros, la pinza a mano, «Tomar posición del robot» y «Valores de la visita». No hay contraseña ni vista de operario (se quitaron el 12-dic-2026). Lo que protege es RAPID y el FlexPendant, y la app bloquea los ajustes mientras la tanda está en marcha. Los ajustes protegidos piden confirmación.

| Ajuste | Por defecto |
|---|---|
| Modo | Simulación |
| Giro (simulación) | Al azar |
| Cajas de tamaños distintos (simulación) | Activado |
| Esperar CAJA EN POSICIÓN | Activado |
| Mostrar mensajes de RAPID en el FlexPendant | Apagado |

Al pulsar **Real** se activa esperar CAJA EN POSICIÓN; al pulsar **Simulación**, giro al azar y cajas distintas (`ajustesDeModo` de `logica.js`). Pulsar el modo ya activo no cambia nada, y todo se puede modificar a mano después. `caja.csv` (una línea, la de la caja que sale: largo;ancho;alto;giro;x;y;zCinta;n) lo escribe RAPID antes de cada caja en simulación: no se edita a mano.

Con `CAJA EN POSICIÓN` activado, T_ROB1 no arranca el EGM de cada caja hasta recibirla. Sin él, en simulación arranca al llegar la caja al sensor y en real al activarse `CajaEnRecogida`.

## Ficheros
- `index.html`, `app.css`, `app.js`: la pantalla. `app.js` solo pinta y escribe.
- `logica.js`: toda la lógica (qué botón vale, qué texto, la lista de giros, que es el mismo generador que `MOD_CajaPinza.mod`). Sin DOM ni RWS: se prueba con Node.
- `demo-rws.js`: RWS simulado para ver la pantalla sin controlador (`index.html?demo`) y para las pruebas (señales que se pueden escribir, con `PinzaCerrada` siguiendo a `PinzaCerrar`, y la posición del robot).
- `fp-components/` y `rws-api/`: librerías de ABB (App SDK 1.6.0, licencia MIT), solo lo que usa la app.
- `appinfo.xml`: nombre, icono y página de inicio que lee el controlador.

## Instalación
1. Carpeta `CajaPinza` entera en `$HOME/WebApps/` del controlador (virtual: `...\Virtual Controllers\ControllerTFG_EGM\HOME\WebApps\CajaPinza`).
2. Reiniciar el controlador: OmniCore solo detecta las apps al arrancar.
3. Las señales que muestra la app (`CajaEnRecogida`, `CintaMover`, `PinzaCerrar`, `PinzaCerrada`) tienen `Access Level = All` en `rapid/cfg/EIO/EIO.cfg`; con otro nivel, la app no las lee.
4. `MOD_CajaPinza.mod` actual en `T_ROB1` y `T_COM`. Sin las PERS `hmi*`, la app avisa de cuáles faltan.

Sin la app, `usarHmi := FALSE` en RAPID.

## Pruebas
```
cd robotica
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q tests/test_flexpendant.py
```
- Coherencia con RAPID y EIO.cfg (fases, PERS y su tipo, constantes, señales, generador de giros) y sintaxis básica del módulo: solo Python.
- `tests/js/logica.test.js` y `tests/js/app.test.js` los lanza Node (en WSL se usa el de Windows). La segunda abre la pantalla entera en jsdom contra el RAPID simulado: `npm install` en `tests/js`, o `CAJAPINZA_JSDOM` con una carpeta que tenga `node_modules/jsdom`. Sin jsdom se salta (con jsdom roto, también: comprobar que el resumen de pytest no dice «skipped»).
- Las alturas del agarre por cuerda y del punto de soltar (con la holgura) se comparan con las del PC (`volcar_tablas.js` y `celda/planificacion.py`). **No** se compara el reparto de la mesa: la estimación de la app sigue siendo la de filas (sin giro, junta ni hueco de los dedos), distinta del planificador del PC.

## Sin probar
Probada contra el RAPID simulado (`demo-rws.js`), con las librerías de ABB reales dentro de jsdom y contra el controlador virtual. **Falta el controlador real**: que la suscripción por RWS a las PERS funciona, que `setValue` obtiene la mastership y que RAPID consume las órdenes como espera la app está por comprobar. La app relee todo cada 2 s por si una suscripción no avisa.

Lo añadido para la visita 1 (cuerda, holgura, pinza a mano, tomar posición) está probado en jsdom y, de RWS, solo la lectura `GET /rw/motionsystem/mechunits/ROB_1/robtarget?tool=tool0&wobj=wobj0&coordinate=Base` contra el controlador virtual. Sin comprobar en un FlexPendant: que escribir `PinzaCerrar` por RWS sea posible con el controlador en manual y con las señales reales (la app lo cuenta con el motivo si no), y que la lectura del robtarget la deje hacer el usuario de la app.

## Cámara de ensayo: elegir la carpeta de fotos
En Real y con `camara.raiz_carpetas` en la configuración del PC, la sección **Cámara** de Parámetros deja elegir de qué carpeta del PC lee las fotos (en vez de la cámara). La app no ve el disco del PC: todo va por RAPID.
- El PC, mientras espera a que arranque la tanda, da a RAPID la lista de carpetas (las subcarpetas de `raiz_carpetas` con fotos y su `camara.json`) con `camara_lista:<k>:<nombres separados por ;>` → PERS `camaraLista1..3` (unas 10–12 carpetas con nombres cortos). La app las muestra como botones, con **La del PC** (la que tenga la configuración del PC: una cámara o una carpeta de ejemplo) la primera.
- Al pulsar una, la app escribe `camaraCarpeta`. El PC la pregunta cada segundo (`camara`), abre la carpeta y avisa con `camara_info:<fotos>:<estado>` → `camaraFotos` y `camaraEstado`, que la app muestra («3 fotos», «ok» / «no esta en la lista» / «no tiene camara.json...»).
- Solo en Real y antes de la tanda: durante la tanda los ajustes están bloqueados.
- Si el módulo de RAPID es antiguo (no contesta a estos mensajes), el PC lo avisa y sigue con su cámara.
