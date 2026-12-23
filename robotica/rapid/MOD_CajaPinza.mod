MODULE MOD_CajaPinza
    ! Celda de cajas con GoFa y pinza. El EGM lleva todo el movimiento de cada caja (una sesion
    ! por caja). RAPID solo hace: posicion segura, colocar la caja (en simulacion), pinza, avisos
    ! y, en simulacion, generar la lista de cajas (caja.csv).
    !
    ! Se carga como modulo normal en las DOS tareas, T_ROB1 y T_COM. En las dos la entrada es
    ! "main", que reparte el trabajo: T_ROB1 (la tarea con robot) hace main_movimiento y T_COM
    ! hace main_pinza. Las PERS de abajo son compartidas entre tareas.
    !
    ! Senales (cfg/EIO/EIO.cfg y conexiones del Station Logic, ver docs/manual_robotstudio_cajapinza.md):
    !   PinzaCerrar (DO)   cierra la pinza. En simulacion, agarra la caja.
    !   PinzaCerrada (DI)  confirmacion de agarre.
    !   CajaEnRecogida (DI) la caja esta lista para pinzar. En el laboratorio se fuerza a mano;
    !                      en simulacion la activa el sensor de final de cinta (FinCinta_2).
    !   CintaMover (DO)    solo simulacion: mueve la cinta (LinearMover).
    !   CajaPos01..12 (DO) solo simulacion: cada una pone la caja al INICIO de la cinta con un giro.
    !   FinCajaEGM (DO)    sin uso: la sesion EGM termina por convergencia (ver ventanaPos). Sigue
    !                      definida en EIO.cfg y se pone a 0 al empezar.
    !
    ! Protocolo por socket: sin separadores, un mensaje por turno (el PC espera la respuesta).
    !   PC -> RAPID: cerrar, abrir, fin_caja, fin_programa, lote, mesa, recogida, agarre, celda, giro:<grados>,
    !                camara, camara_lista:<k>:<nombres>, camara_info:<n>:<estado>
    !   RAPID -> PC: cerrada, abierta, fin_ok, fallo_pinza, fallo_egm, lote:<n>:<sim|real>,
    !                mesa:<x0>:<y0>:<largo>:<ancho>:<z>:<hueco>:<egmMaxPos>:<alcanceMax>, giro_ok, giro_mal,
    !                recogida:<modo>:<x>:<y>:<tolX>:<tolY>:<offX>:<offY>:<offGiro>:<tMaxCamara>,
    !                agarre:<modo>:<porc>:<hund>:<minimo>:<solape>:<apertura>:<grosor>:<giroPinza>,
    !                celda:<zCinta>:<margenAprox>:<tcpZ>:<seguroX>:<seguroY>:<seguroZ>:<velocidad>:<zMinima>:<holguraSuelta>
    ! fin_caja: T_COM espera a que T_ROB1 cierre la sesion EGM (el robot queda convergido en la salida
    ! tiempoConv segundos) y contesta fin_ok; si no se cierra a tiempo, contesta fallo_egm.
    ! lote: el PC pregunta cuantas cajas tiene la tanda y en que modo esta RAPID (los ajusta la app del
    ! FlexPendant), para que el PC no discrepe. mesa: la zona de la mesa donde se dejan las cajas (tambien de
    ! la app) y los limites del robot; con ella el PC reparte las cajas en una cuadricula. recogida, agarre y celda:
    ! los ajustes de puesta en marcha (ventana Parametros de la app, PERS de abajo). giro:<grados>: el PC cuenta el giro de la caja que ha
    ! leido (en simulacion, del CSV; en real, de la camara); la app lo muestra junto al que puso RAPID.
    ! Si SocketReceive dejara algun caracter de mas en el texto, revisar la comparacion
    ! en la primera prueba de socket.
    !
    ! Panel del FlexPendant: la app CajaPinza (robotica/flexpendant/CajaPinza) ajusta la tanda y da la
    ! orden de empezar cada caja a traves de las PERS hmi* de abajo. Con usarHmi := FALSE el modulo
    ! funciona sin ella, como antes.

    ! ---- Configuracion ----
    ! ipPC: la IP del PC con el puente EGM, la que ve el controlador (en el controlador virtual de RobotStudio, el mismo PC:
    ! 127.0.0.1). PERS para poder cambiarla desde el FlexPendant (Datos de programa) sin recargar el modulo; T_COM la lee al
    ! conectar el socket, asi que despues de cambiarla hay que dar Reset y Play. Tiene que ser la misma que la seccion rapid
    ! de la configuracion del puente (rapid.ip). La pone el script robotica/scripts/configurar_lab.ps1.
    PERS string ipPC := "127.0.0.1";
    CONST num puertoPC := 5010;
    CONST string nombreUdp := "EGMsensor";

    ! Caja de referencia, en mm: la mayor caja que se espera (el 3D de la simulacion es un cubo de 200 mm).
    ! En simulacion RAPID escribe solo caja.csv (largo;ancho;alto;giro, una linea por caja; nunca se edita a
    ! mano). Con cajasVariables = TRUE (por defecto) cada caja mide entre el 60 y el 100 % del largo y el
    ! ancho, y entre el 50 y el 100 % del alto; con FALSE todas miden lo que dicen estas tres.
    ! El 3D toma esas medidas con el complemento de RobotStudio CajasVariables (lee caja.csv); sin el, la
    ! caja del 3D sigue siendo de 200 mm. En real no se usan para mover nada:
    ! la app las usa para estimar cuantas cajas caben en la mesa. Siempre largo >= ancho.
    PERS num cajaLargo := 200;
    PERS num cajaAncho := 200;
    PERS num cajaAlto := 200;
    PERS bool cajasVariables := TRUE;
    ! Giros posibles de la caja: 12 posiciones de 15 grados, de -90 a 75. La posicion k
    ! corresponde a la senal CajaPosKK y al Positioner PosCajaKK de la estacion.
    CONST num nGiros := 12;
    ! Entre estas X (base) la caja que va por la cinta pasa por el sensor de final de cinta.
    CONST num cintaXMin := 500;
    CONST num cintaXMax := 900;
    CONST num giroMin := -90;
    CONST num giroPaso := 15;
    ! Maximo de cajas por ejecucion (tamano de la lista indiceGiro).
    CONST num maxCajas := 100;

    ! Fin de la sesion EGM por convergencia. egm_minmax NO limita el movimiento (el TFG, con +-1, movia
    ! 350 mm): es el criterio de convergencia. El robot esta convergido cuando su pose esta dentro de la
    ! ventana respecto a la consigna del PC, y EGMRunPose termina cuando lo esta tiempoConv segundos
    ! seguidos. El PC deja la pinza quieta en la salida de la mesa y pide fin_caja: asi el EGM se cierra
    ! solo al acabar cada caja. (EGMStop desde una interrupcion no lo cerraba: el programa seguia dentro
    ! de EGMRunPose, sin movimiento y con el EGM abierto.)
    ! Posicion (mm): mayor que la tolerancia con la que el PC da por alcanzado un punto (2 mm) y menor
    ! que el retraso del robot en marcha (v x 0,2 s: 20 mm a 100 mm/s), para que la sesion no termine
    ! con el robot en movimiento.
    CONST egm_minmax ventanaPos := [-3, 3];
    ! Rotacion, como MOD_EGM. La unidad de egm_minmax para rotaciones no esta confirmada: en grados
    ! exige +-1 grado en reposo y en radianes no limita; en los dos casos el robot parado la cumple.
    CONST egm_minmax ventanaRot := [-1, 1];
    ! Segundos seguidos dentro de la ventana para cerrar la sesion. Tiene que ser mayor que cualquier
    ! parada con la pinza quieta en mitad de la caja (cerrar y abrir la pinza: en simulacion menos de
    ! 0,5 s); si una parada dura mas, la sesion terminaria antes de tiempo. T_COM espera tiempoConv + 10 s.
    ! La ajusta la app (ventana Parametros, Tiempos). En modo real no baja de tiempoConvReal, porque la pinza
    ! de verdad tarda mas en cerrar y abrir que la simulada.
    PERS num tiempoConv := 1;
    CONST num tiempoConvReal := 1.5;

    ! ---- Compartidas por T_ROB1 y T_COM ----
    PERS num cajaNum := 0;
    PERS num nCajas := 1;
    PERS bool modoSimulacion := TRUE;
    ! T_ROB1 la pone a TRUE cuando ha parado el EGM; T_COM la espera.
    PERS bool egmParado := FALSE;
    ! T_COM la pone a TRUE al recibir fin_caja; T_ROB1 la pone a FALSE al empezar cada sesion EGM. Si la
    ! sesion termina sin ella, el PC no ha dirigido la caja (no esta, o cuenta otras cajas): RAPID se
    ! para en vez de recorrer las cajas sin agarrarlas.
    PERS bool finCajaRecibido := FALSE;
    ! Ayudas de simulacion. indiceFijo: 0 = giros al azar (por defecto); 1..12 = todas las cajas con
    ! ese giro (7 = 0 grados). semillaGiros: cambia la secuencia al azar.
    PERS num indiceFijo := 0;
    PERS num semillaGiros := 1234;

    ! ---- Panel del FlexPendant (app CajaPinza) ----
    ! La app lee y escribe estas PERS por RWS (con nCajas, modoSimulacion, indiceFijo y semillaGiros,
    ! de arriba). Si la app no esta instalada hay que poner usarHmi := FALSE: con TRUE el programa
    ! espera INICIAR para siempre. Con FALSE no espera nada de la app: en simulacion hace una caja
    ! tras otra con el sensor, y en real espera la senal CajaEnRecogida, como antes.
    PERS bool usarHmi := TRUE;
    ! Momento en el que esta la celda (valores FASE_*). T_ROB1 y T_COM lo van poniendo; la app lo muestra.
    PERS num hmiFase := 0;
    ! App -> RAPID. Las pone a TRUE la app; T_ROB1 las devuelve a FALSE en cuanto las usa.
    PERS bool hmiIniciar := FALSE;
    PERS bool hmiCajaEnPosicion := FALSE;
    ! App -> RAPID. TRUE: antes de cada caja espera el boton CAJA EN POSICION (en simulacion, despues de
    ! que el sensor de la cinta la vea). FALSE: sin boton; en simulacion arranca el EGM al llegar la caja
    ! al sensor y en real al activarse CajaEnRecogida.
    PERS bool hmiConfirmar := TRUE;
    ! T_COM -> app: el socket con el PC esta abierto.
    PERS bool hmiPcConectado := FALSE;
    ! Giro (grados) de la caja que RAPID ha puesto en la cinta (solo simulacion) y giro que ha leido el
    ! PC. sinGiro = todavia no se sabe.
    PERS num hmiGiroCaja := 999;
    PERS num hmiGiroPc := 999;
    ! Ultimo aviso (el mismo texto que sale por TPWrite en el FlexPendant, si hmiMensajes lo permite).
    PERS string hmiMensaje := "";
    ! App -> RAPID. TRUE: los avisos de RAPID salen tambien en el FlexPendant (TPWrite); FALSE: solo en la app.
    ! No afecta a los mensajes del sistema (errores y eventos del controlador). Por defecto, apagado.
    PERS bool hmiMensajes := FALSE;
    ! Medidas de la caja en curso (simulacion), para la app.
    PERS string hmiCaja := "";

    ! ---- Camara de ensayo (solo Real): carpeta de fotos que lee el PC en vez de la camara ----
    ! La app elige la carpeta de una lista que da el PC (camaraLista1..3: nombres separados por ';'); el PC la abre, cuenta las fotos y
    ! avisa (camaraFotos y camaraEstado). "" = la camara de la configuracion del PC. Las escribe la app (camaraCarpeta) y T_COM (el resto).
    PERS string camaraCarpeta := "";
    PERS string camaraLista1 := "";
    PERS string camaraLista2 := "";
    PERS string camaraLista3 := "";
    PERS num camaraFotos := 0;
    PERS string camaraEstado := "";

    ! ---- Mesa de deposito (la ajusta la app; el PC la pide con 'mesa') ----
    ! Zona de la mesa donde se dejan las cajas, en mm respecto a la base del robot: (mesaX0, mesaY0) es la
    ! esquina que se mide: mesaLargo (en x) y mesaAncho (en y) dicen cuanto sigue, y su signo hacia donde. mesaZ es la superficie.
    ! mesaHueco separa las cajas entre si y del borde (mayor que el grosor de las mordazas). Por defecto,
    ! la mesa de la simulacion (mesa_marron colocada en x de -900 a 300, y de 150 a 1150, superficie a 320:
    ! Set Position -700, 350, 500 mm en RobotStudio; en la base antigua era -1120, 342). El PC deja
    ! todas las cajas ordenadas en una cuadricula, sin girar, y salta los huecos a los que el robot no llega.
    PERS num mesaX0 := -900;
    PERS num mesaY0 := 150;
    PERS num mesaLargo := 1200;
    PERS num mesaAncho := 1000;
    PERS num mesaZ := 320;
    PERS num mesaHueco := 40;
    ! Limites del robot que el PC aplica a todos los puntos (se cambian en la app: Parametros > Movimiento y seguridad).
    ! egmMaxPos: el controlador para el EGM si la referencia se aleja mas de esto de la posicion de espera
    ! (\MaxPosDeviation de EGMActPose). Con 1000 solo llegan los huecos de la mesa mas cercanos; el valor por
    ! defecto, 1500, da sitio a unas 8 cajas de 200 mm, pero esta sin comprobar que el controlador lo acepta
    ! (si no, ponerlo a 1000 aqui o en la app).
    ! alcanceMax: radio maximo, en horizontal desde el eje de la base, hasta el que el PC deja llevar la pinza.
    ! 790 es lo comodo del GoFa de 0,95 m (comprobado con su cinematica hasta TCP z = 585); con el GoFa de 1,52 m
    ! se sube desde la app (el trabajo de Robotica Industrial llego a 1004 mm). Si es por alcance, que pare ABB.
    PERS num egmMaxPos := 1500;
    PERS num alcanceMax := 790;

    ! ---- Puesta en marcha (ventana Parametros de la app; el PC los pide con 'recogida', 'agarre' y 'celda') ----
    ! Medidas en mm respecto a la base del robot, grados y segundos. Se ajustan antes de INICIAR TANDA.
    ! Recogida. recogidaModo: 0 = fija, 1 = camara (solo real; en simulacion el punto lo da el sensor de la
    ! cinta, que usa recogidaX). Fija: el centro de la caja es (recogidaX, recogidaY) para todas. Camara: el que
    ! mide la camara mas camaraOffsetX/Y, solo si cae a menos de recogidaTolX/Y de (recogidaX, recogidaY); si no,
    ! el PC no se mueve. camaraOffsetGiro se suma al giro que lee la camara. tMaxCamara: espera maxima a una
    ! deteccion. zCinta: altura de la superficie de la cinta.
    PERS num recogidaModo := 0;
    PERS num recogidaX := 700;
    PERS num recogidaY := 0;
    PERS num recogidaTolX := 200;
    PERS num recogidaTolY := 200;
    PERS num camaraOffsetX := 0;
    PERS num camaraOffsetY := 0;
    PERS num camaraOffsetGiro := 0;
    PERS num tMaxCamara := 5;
    PERS num zCinta := 220;
    ! Agarre. Altura h del punto de agarre sobre la base de la caja. agarreModo: 0 = porcentaje (h = alto x
    ! agarrePorcentaje / 100; 50 = el centro), 1 = desde la tapa (h = alto - agarreHundimiento). Despues h no baja de
    ! agarreMinimo (los dedos sobresalen bajo el TCP) y la caja se rechaza si alto < solapeMinimo o si su lado
    ! agarrado (el ancho) es mayor que aperturaPinza. aperturaPinza y grosorDedo: 0 = sin comprobar (grosorDedo
    ! tiene que caber en mesaHueco). giroPinza: giro extra de las mordazas respecto a la caja. tcpZ: distancia de la
    ! brida al punto de agarre (el TCP z de herrPinza). margenAproximacion: altura sobre la caja al acercarse.
    ! agarreModo 2 = por la cuerda: la caja lleva una cuerda en el centro de la tapa y los dedos cierran sobre ella; la altura
    ! (agarreHundimiento) pasa a ser mm de la cuerda SOBRE la tapa (puede ser 0 o negativa) y no cuentan agarrePorcentaje,
    ! solapeMinimo ni aperturaPinza. Con agarreModo 0 o 1 el PC usa lo que diga su configuracion (celda.cuerda_altura_mm).
    PERS num giroPinza := 0;
    PERS num agarreModo := 1;
    PERS num agarrePorcentaje := 50;
    PERS num agarreHundimiento := 30;
    PERS num agarreMinimo := 10;
    PERS num solapeMinimo := 10;
    PERS num aperturaPinza := 0;
    PERS num grosorDedo := 0;
    PERS num tcpZ := 147;
    PERS num margenAproximacion := 65;
    ! holguraSuelta: mm que la caja queda por ENCIMA de la superficie de la mesa al soltarla (0 = apoyada en ella). En el
    ! laboratorio, 10: la pinza no llega a rozar la mesa y la caja cae esos milimetros.
    PERS num holguraSuelta := 0;
    ! Carga de la pinza para el controlador: masa (kg) y centro de gravedad (mm) respecto a la BRIDA. AplicarSeguro los pone en
    ! herrBrida (la herramienta de todo el movimiento y del EGM) y en herrPinza al empezar cada tanda. Los valores por defecto
    ! son provisionales: el laboratorio da los reales (ficha de la pinza, o masa pesada y centro de gravedad estimado).
    PERS num pinzaMasa := 0.5;
    PERS num pinzaCdgX := 0;
    PERS num pinzaCdgY := 0;
    PERS num pinzaCdgZ := 50;
    ! Tiempos (s). tAntesAgarrar: pausa entre CAJA EN POSICION y empezar el movimiento. tAgarre y tSuelta: pausa
    ! despues de que la pinza confirme el cierre o la apertura, antes de que el PC siga. tMaxPinza: espera maxima
    ! a PinzaCerrada. tMaxCaja: espera maxima a CajaEnRecogida (0 = sin limite).
    PERS num tAntesAgarrar := 0;
    PERS num tAgarre := 0;
    PERS num tSuelta := 0;
    PERS num tMaxPinza := 3;
    PERS num tMaxCaja := 40;
    ! confirmarPinza: TRUE = al cerrar y al abrir se espera la entrada PinzaCerrada (hasta tMaxPinza; si no llega, fallo_pinza y
    ! paro). FALSE = la pinza real no da esa confirmacion (o no se fia): se activa o desactiva PinzaCerrar sin mirar PinzaCerrada,
    ! se espera tAgarre (al cerrar) o tSuelta (al abrir), como minimo 0,5 s, y se da por hecho. Nunca contesta fallo_pinza.
    PERS bool confirmarPinza := TRUE;
    ! Movimiento y seguridad. velocidad: mm/s maximos del TCP que manda el PC (100 = el tope del puente, que
    ! es config.celda.json: paso_mm 0.4). zMinima: suelo del TCP (0 = el menor de zCinta y mesaZ). seguroX/Y/Z:
    ! punto de espera (TCP) donde empieza cada sesion EGM y a donde vuelve el robot entre cajas.
    PERS num velocidad := 100;
    PERS num zMinima := 0;
    PERS num seguroX := 600;
    PERS num seguroY := -6.5;
    PERS num seguroZ := 543;

    ! ---- Cajas a mano (solo simulacion; pestana Tanda de la app) ----
    ! cajasAMano = TRUE: RAPID no genera la caja. Antes de cada una espera a que la app escriba sus medidas (mano*, en mm),
    ! su giro (grados) y su posicion a lo ancho de la cinta (manoX, en la base), y ponga hmiManoOrden = 1 (viene esta caja)
    ! o 2 (no vienen mas). La caja sale del principio de la cinta, como las automaticas. Se puede cambiar entre automaticas y
    ! a mano durante la tanda: vale desde la siguiente caja. finTanda: T_ROB1 avisa de que no vienen mas cajas; T_COM se lo
    ! cuenta al PC (caja:fin) y pone pcEnterado cuando el PC cierra.
    PERS bool cajasAMano := FALSE;
    PERS num manoLargo := 200;
    PERS num manoAncho := 200;
    PERS num manoAlto := 200;
    PERS num manoGiro := 0;
    PERS num manoX := 700;
    PERS num hmiManoOrden := 0;
    PERS bool finTanda := FALSE;
    PERS bool pcEnterado := FALSE;

    ! ---- Ir a un punto (pestana "Ir a punto" de la app; solo T_ROB1, mientras espera INICIAR TANDA) ----
    ! irX/irY/irZ: TCP de la pinza (herrPinza) en la base del robot (wobj0), en mm; la orientacion se queda como esta.
    ! irModo: 0 = en linea recta (MoveL), 1 = por articulaciones (MoveJ). Va a la velocidad maxima de la app (velocidad),
    ! entre 5 y 250 mm/s. irOrden: 0 nada; 1 la app la pide; 2 moviendose; 3 llegado; 4 fallo (irMensaje dice cual). Si el
    ! punto no se alcanza o un eje llega a su limite, lo para el controlador de ABB, no este programa.
    PERS num irX := 0;
    PERS num irY := 0;
    PERS num irZ := 0;
    PERS num irModo := 0;
    PERS num irOrden := 0;
    PERS string irMensaje := "";

    ! ---- Modo de tanda y reparto de la mesa (las escribe la app antes de INICIAR) ----
    ! modoTanda: 0 = nCajas cajas; 1 = hasta llenar la mesa (se colocan segun llegan hasta que una no quepa).
    ! seguirLlenando: TRUE = la mesa conserva las cajas de antes (el PC las tiene guardadas); vuelve a FALSE
    ! al empezar cada tanda, asi por defecto se empieza de cero. mesaGiro: grados de la mesa (su largo desde x,
    ! antihorario). mesaJunta: separacion entre cajas. anchoDedo: ancho de cada mordaza (0 = toda la cara;
    ! el sitio por fuera de las caras agarradas es mesaHueco). radioBase: zona de la base que se rodea.
    PERS num modoTanda := 1;
    PERS bool seguirLlenando := FALSE;
    PERS num mesaGiro := 0;
    PERS num mesaJunta := 15;
    PERS num anchoDedo := 0;
    PERS num radioBase := 300;
    ! ---- Lo que el PC cuenta de la caja que ha llegado y de la mesa (las lee la app) ----
    ! medidaEstado: 0 nada, 1 la ve, 2 guardando datos (para la mediana), 3 medida fijada.
    PERS num medidaEstado := 0;
    PERS num medidaMuestras := 0;
    PERS num medidaLargo := 0;
    PERS num medidaAncho := 0;
    PERS num medidaAlto := 0;
    PERS num medidaGiro := 0;
    PERS num medidaX := 0;
    PERS num medidaY := 0;
    PERS num cajasPuestas := 0;
    PERS num ocupacionMesa := 0;
    PERS bool mesaLlena := FALSE;
    ! Las cajas de la mesa, de 1 a cajasPuestas: centro (base), lados, alto y giro del lado largo.
    PERS num puestaX{100} := [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    PERS num puestaY{100} := [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    PERS num puestaLargo{100} := [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    PERS num puestaAncho{100} := [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    PERS num puestaAlto{100} := [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    PERS num puestaGiro{100} := [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];

    ! ---- Entre T_ROB1 y T_COM: la caja que ha llegado ----
    PERS bool cajaLista := FALSE;
    PERS num pcDecision := 0;
    PERS num nTanda := 1;
    CONST num PC_ADELANTE := 1;
    CONST num PC_LLENA := 2;
    CONST num PC_PARAR := 3;
    CONST num TANDA_LLENAR := 1;
    ! Lo que se espera al PC, ademas de tMaxCamara, antes de darlo por perdido. Cuenta desde que T_ROB1 da la caja por lista
    ! (cajaLista) hasta que llega "adelante": en ese tiempo el PC lee los ajustes, mide la caja con la camara y le busca sitio.
    ! 60 s se quedaron cortos el 8-dic con el movil por internet.
    CONST num tMaxPc := 180;

    CONST num sinGiro := 999;
    ! Momentos de la celda. La app (logica.js) lleva la misma tabla: si se cambia aqui, cambiarla alli
    ! (hay una prueba que lo comprueba).
    CONST num FASE_PARADO := 0;
    CONST num FASE_ESPERA_INICIAR := 1;
    CONST num FASE_A_SEGURA := 2;
    CONST num FASE_COLOCANDO := 3;
    CONST num FASE_CINTA := 4;
    CONST num FASE_ESPERA_CAJA := 5;
    CONST num FASE_EGM_ABIERTO := 6;
    CONST num FASE_AGARRADA := 7;
    CONST num FASE_SOLTADA := 8;
    CONST num FASE_CERRANDO_EGM := 9;
    CONST num FASE_VUELTA := 10;
    CONST num FASE_FIN := 11;
    CONST num FASE_MESA_LLENA := 12;
    CONST num FASE_MIDIENDO := 13;
    CONST num FASE_ESPERA_MANO := 14;
    CONST num FASE_ERROR := 99;

    ! ---- Posicion segura y herramienta ----
    ! Punto de espera sobre la cinta: 300 mm mas alto que el pAprox de la prueba de EGM (390 en la
    ! brida), porque a esa altura la pinza quedaba dentro de la caja que llega (16-nov). A 543 mm de TCP
    ! la pinza queda 123 mm sobre el techo de la caja (420). Es donde arranca cada sesion EGM y a donde
    ! vuelve el robot entre cajas. pStart: 740 en la brida, con herrBrida (el TCP en la brida, igual que tool0).
    ! pSeguro: TCP de la pinza (herrPinza), solo para la comprobacion de alcance.
    VAR robtarget pSeguro := [[600,-6.5,543],[0,0,1,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    VAR robtarget pStart := [[600,-6.5,740],[0,0,1,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    ! pSeguroBrida = pSeguro en la brida (543 + 147 mm del TCP de la pinza). pStart, 50 mm mas arriba. Los tres se
    ! recalculan al empezar cada tanda con seguroX/Y/Z y tcpZ (AplicarSeguro).
    VAR robtarget pSeguroBrida := [[600,-6.5,690],[0,0,1,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    PERS tooldata herrPinza := [TRUE,[[0,0,147],[1,0,0,0]],[0.5,[0,0,-97],[1,0,0,0],0,0,0]];
    ! herrBrida: la herramienta de todo el movimiento (MoveJ, MoveAbsJ) y del EGM (\Tool de EGMActPose). Su TCP es la brida
    ! (tframe [0,0,0], como tool0), asi que las coordenadas que manda el PC (de la brida) no cambian; lo unico que anade es la
    ! carga de la pinza (pinzaMasa y pinzaCdgX/Y/Z, ver AplicarSeguro), que tool0 no tiene. El movimiento previo a la sesion EGM y el EGM
    ! tienen que usar LA MISMA herramienta (con dos distintas el brazo se mueve al empezar la sesion).
    PERS tooldata herrBrida := [TRUE,[[0,0,0],[1,0,0,0]],[0.5,[0,0,50],[1,0,0,0],0,0,0]];
    CONST pose pose_cero := [[0,0,0],[1,0,0,0]];

    ! ---- Solo T_ROB1 ----
    VAR egmident egmID;
    ! tiempoConv que se aplica en la sesion en curso (en modo real, al menos tiempoConvReal).
    VAR num esperaConv;
    ! Articulaciones del robot en pSeguroBrida, tomadas tras la primera llegada: a ellas vuelve entre cajas.
    VAR jointtarget jSeguroBrida;
    VAR num indiceGiro{100};
    VAR num dimLargo{100};
    VAR num dimAncho{100};
    VAR num dimAlto{100};

    ! La caja en curso (simulacion) y el generador de las automaticas.
    VAR num giroCaja := 0;
    VAR num semilla := 0;
    ! El usuario ha dicho que no vienen mas cajas.
    VAR bool sinMas := FALSE;
    VAR string mesaEscrita := "";

    ! Entrada de las dos tareas.
    PROC main()
        IF TaskRunRob() THEN
            main_movimiento;
        ELSE
            main_pinza;
        ENDIF
    ENDPROC

    ! ---- T_ROB1: cajas una a una ----
    PROC main_movimiento()
        VAR bool esperaLarga;
        VAR bool sinCaja;
        VAR bool sinPc;

        hmiMensaje := "";
        hmiCaja := "";
        irOrden := 0;
        irMensaje := "";
        hmiGiroCaja := sinGiro;
        hmiGiroPc := sinGiro;
        cajaNum := 0;
        hmiIniciar := FALSE;
        hmiCajaEnPosicion := FALSE;
        finTanda := FALSE;
        hmiFase := FASE_ESPERA_INICIAR;
        IF usarHmi THEN
            ! Aqui la app ajusta la tanda (nCajas, modoSimulacion, giros, hmiConfirmar) y pulsa INICIAR.
            ! Los ajustes se leen despues de esa pulsacion. Mientras espera, atiende "Ir a punto" de la app.
            mesaEscrita := "";
            WHILE NOT hmiIniciar DO
                ! La mesa del 3D sigue a la de la app: se mira una vez por segundo.
                EscribirMesa;
                WaitUntil hmiIniciar OR (irOrden = 1) \MaxTime:=1 \TimeFlag:=esperaLarga;
                IF (irOrden = 1) AND (NOT hmiIniciar) THEN
                    IrAPunto;
                ENDIF
            ENDWHILE
            hmiIniciar := FALSE;
            irOrden := 0;
        ENDIF
        hmiFase := FASE_A_SEGURA;

        sinMas := FALSE;
        hmiManoOrden := 0;
        finTanda := FALSE;
        pcEnterado := FALSE;
        semilla := semillaGiros;
        EscribirMesa;
        ContarCajas;
        cajaLista := FALSE;
        pcDecision := 0;
        mesaLlena := FALSE;
        cajasPuestas := 0;
        ocupacionMesa := 0;
        medidaEstado := 0;
        medidaMuestras := 0;

        IF modoSimulacion THEN
            SetDO CintaMover, 0;
        ENDIF
        SetDO FinCajaEGM, 0;

        cajaNum := 0;
        AplicarSeguro;
        ! Igual que MOD_EGM_prueba: pStart y luego pAprox (pSeguroBrida), con herrBrida (el TCP en la brida, como tool0, y la
        ! carga de la pinza).
        MoveJ pStart, v100, fine, herrBrida;
        MoveJ pSeguroBrida, v100, fine, herrBrida;
        jSeguroBrida := CJointT();

        WHILE HayOtraCaja() DO
            hmiGiroPc := sinGiro;
            IF modoSimulacion THEN
                ! Pone la caja al inicio de la cinta y mueve la cinta hasta que el sensor de final de cinta activa
                ! CajaEnRecogida. El giro exacto y la posicion a lo ancho los ajusta el complemento del 3D (caja.csv).
                hmiGiroCaja := giroCaja;
                hmiCaja := NumToStr(dimLargo{cajaNum + 1}, 0) + " x " + NumToStr(dimAncho{cajaNum + 1}, 0) + " x " + NumToStr(dimAlto{cajaNum + 1}, 0) + " mm";
                hmiFase := FASE_COLOCANDO;
                ColocarCaja indiceGiro{cajaNum + 1};
                hmiFase := FASE_CINTA;
                SetDO CintaMover, 1;
                IF tMaxCaja > 0 THEN
                    WaitDI CajaEnRecogida, 1 \MaxTime:=tMaxCaja \TimeFlag:=sinCaja;
                ELSE
                    WaitDI CajaEnRecogida, 1;
                    sinCaja := FALSE;
                ENDIF
                SetDO CintaMover, 0;
                IF sinCaja THEN
                    hmiFase := FASE_ERROR;
                    Aviso "La caja no ha llegado al sensor de la cinta";
                    Stop;
                ENDIF
            ELSE
                hmiGiroCaja := sinGiro;
            ENDIF

            ! Caja en posicion. Con la app, el EGM no arranca hasta pulsar CAJA EN POSICION (en
            ! simulacion, el boton se espera despues de que el sensor haya visto llegar la caja). Sin boton:
            ! en simulacion basta el sensor, que ya ha actuado, y en real se espera CajaEnRecogida, que en
            ! el laboratorio se fuerza a mano.
            hmiCajaEnPosicion := FALSE;
            hmiFase := FASE_ESPERA_CAJA;
            IF usarHmi AND hmiConfirmar THEN
                WaitUntil hmiCajaEnPosicion;
                hmiCajaEnPosicion := FALSE;
            ELSEIF NOT modoSimulacion THEN
                EsperarCajaReal;
            ENDIF
            IF tAntesAgarrar > 0 THEN
                WaitTime tAntesAgarrar;
            ENDIF

            ! El PC mide la caja y le busca sitio con el robot quieto y el EGM cerrado.
            pcDecision := 0;
            medidaEstado := 0;
            hmiFase := FASE_MIDIENDO;
            cajaLista := TRUE;
            WaitUntil pcDecision <> 0 \MaxTime:=tMaxCamara + tMaxPc \TimeFlag:=sinPc;
            cajaLista := FALSE;
            IF sinPc THEN
                hmiFase := FASE_ERROR;
                Aviso "El PC no ha contestado a la caja " + NumToStr(cajaNum + 1, 0) + ": paro. Revisa el PC.";
                Stop;
            ENDIF
            IF pcDecision = PC_PARAR THEN
                ! El motivo ya esta en hmiMensaje (lo pone T_COM).
                hmiFase := FASE_ERROR;
                Nota hmiMensaje;
                Stop;
            ENDIF

            IF pcDecision = PC_ADELANTE THEN
                EGMReset egmID;
                EGMGetId egmID;
                EGMSetupUC ROB_1, egmID, "default", nombreUdp \Pose;
                ! \Tool:=herrBrida: la misma herramienta que el MoveJ de antes (TCP en la brida) y con la carga de la pinza. Si esta
                ! linea no compilara en tu version de RobotWare, quita " \Tool:=herrBrida" (el EGM vuelve a usar tool0) y avisa.
                EGMActPose egmID \Tool:=herrBrida, pose_cero, EGM_FRAME_BASE, pose_cero, EGM_FRAME_BASE
                    \x:=ventanaPos \y:=ventanaPos \z:=ventanaPos
                    \Rx:=ventanaRot \Ry:=ventanaRot \Rz:=ventanaRot
                    \LpFilter:=20, \SampleRate:=4, \MaxPosDeviation:=egmMaxPos, \MaxSpeedDeviation:=1000;

                ! La sesion dura hasta que el robot queda convergido en la consigna del PC durante tiempoConv
                ! segundos seguidos (ver ventanaPos). En marcha no lo esta (va retrasado), asi que solo ocurre
                ! cuando el PC deja la pinza quieta en la salida y pide fin_caja. Despues se cierra con
                ! EGMReset y se avisa a T_COM (egmParado).
                egmParado := FALSE;
                finCajaRecibido := FALSE;
                hmiFase := FASE_EGM_ABIERTO;
                esperaConv := tiempoConv;
                IF (NOT modoSimulacion) AND (esperaConv < tiempoConvReal) THEN
                    esperaConv := tiempoConvReal;
                ENDIF
                EGMRunPose egmID, EGM_STOP_HOLD \x \y \z \Rx \Ry \Rz \CondTime:=esperaConv \RampInTime:=0.05;
                EGMReset egmID;
                egmParado := TRUE;
                Nota "EGM cerrado (caja " + NumToStr(cajaNum + 1, 0) + ")";
                IF NOT finCajaRecibido THEN
                    ! El EGM termino solo (robot quieto tiempoConv s) sin que el PC pidiera fin_caja.
                    hmiFase := FASE_ERROR;
                    Aviso "El PC no ha dirigido la caja " + NumToStr(cajaNum + 1, 0) + ": paro. Revisa el PC.";
                    Stop;
                ENDIF

                ! Vuelta a pSeguroBrida entre cajas, por articulaciones a las que tenia al empezar: el brazo
                ! recupera su configuracion. Con MoveJ y ConfJ Off el controlador elegia otra configuracion
                ! del brazo y acababa con "Joint Out of Range" (15-nov). El PC ya ha subido la pinza por
                ! encima de la caja, y el barrido articular pasa a mas de 48 mm sobre ella.
                hmiFase := FASE_VUELTA;
                MoveAbsJ jSeguroBrida, v300, fine, herrBrida;
                cajaNum := cajaNum + 1;
            ENDIF
        ENDWHILE
        ! Fin de la tanda. Sin Stop, en modo continuo el programa arrancaria otra tanda de cajas.
        IF modoSimulacion THEN
            ! El PC tiene que enterarse antes del Stop: pregunta por la caja, recibe caja:fin y cierra.
            finTanda := TRUE;
            IF hmiPcConectado THEN
                WaitUntil pcEnterado \MaxTime:=10 \TimeFlag:=esperaLarga;
            ENDIF
        ENDIF
        IF mesaLlena THEN
            hmiFase := FASE_MESA_LLENA;
            Aviso "No entran mas cajas: " + NumToStr(cajasPuestas, 0) + " en la mesa. La ultima se queda fuera.";
        ELSE
            hmiFase := FASE_FIN;
            IF sinMas THEN
                Aviso "No vienen mas cajas: " + NumToStr(cajasPuestas, 0) + " en la mesa.";
            ELSE
                Aviso "Todas las cajas hechas. EGM cerrado.";
            ENDIF
        ENDIF
        MarcarFinTanda;
        Stop;
    ENDPROC

    ! Cuantas cajas tiene la tanda: nCajas, o las que entren en la mesa (modoTanda), como mucho maxCajas.
    PROC ContarCajas()
        IF nCajas < 1 THEN
            nCajas := 1;
        ENDIF
        IF nCajas > maxCajas THEN
            nCajas := maxCajas;
        ENDIF
        IF modoTanda = TANDA_LLENAR THEN
            nTanda := maxCajas;
        ELSE
            nTanda := nCajas;
        ENDIF
    ENDPROC

    ! TRUE mientras la tanda sigue. En simulacion deja preparada la caja que viene: la genera RAPID o, con las cajas a mano,
    ! espera a que la app la mande o diga que no vienen mas. El numero de cajas y quien las pone se miran en cada caja.
    FUNC bool HayOtraCaja()
        VAR bool sinOrden;

        IF modoSimulacion THEN
            ContarCajas;
            ! El tamano de la mesa tambien se puede cambiar durante la tanda: el 3D lo redibuja.
            EscribirMesa;
        ENDIF
        IF cajaNum >= nTanda OR mesaLlena THEN
            RETURN FALSE;
        ENDIF
        IF NOT modoSimulacion THEN
            RETURN TRUE;
        ENDIF
        WHILE cajasAMano AND usarHmi DO
            hmiFase := FASE_ESPERA_MANO;
            IF hmiManoOrden = 1 THEN
                hmiManoOrden := 0;
                PrepararCajaMano cajaNum + 1;
                RETURN TRUE;
            ELSEIF hmiManoOrden = 2 THEN
                hmiManoOrden := 0;
                sinMas := TRUE;
                RETURN FALSE;
            ENDIF
            WaitUntil hmiManoOrden <> 0 OR (NOT cajasAMano) \MaxTime:=0.5 \TimeFlag:=sinOrden;
            ContarCajas;
            EscribirMesa;
            IF cajaNum >= nTanda THEN
                RETURN FALSE;
            ENDIF
        ENDWHILE
        PrepararCajaAuto cajaNum + 1;
        RETURN TRUE;
    ENDFUNC

    ! La caja n que genera RAPID. Generador lineal congruente: x := (1021 x + 11) mod 8192. Periodo completo y cuentas
    ! exactas en num. No se usa Rand porque no consta que exista en RW 7.12.
    PROC PrepararCajaAuto(num n)
        VAR num k;
        VAR num largo;
        VAR num ancho;
        VAR num alto;
        VAR num cambio;

        semilla := (semilla * 1021 + 11) MOD 8192;
        IF indiceFijo >= 1 AND indiceFijo <= nGiros THEN
            k := indiceFijo;
        ELSE
            k := ((semilla DIV 16) MOD nGiros) + 1;
        ENDIF
        IF cajasVariables THEN
            ! Medidas distintas en cada caja, del mismo generador (otros digitos de la semilla).
            largo := cajaLargo * (60 + 10 * (semilla MOD 5)) / 100;
            ancho := cajaAncho * (60 + 10 * ((semilla DIV 5) MOD 5)) / 100;
            alto := cajaAlto * (50 + 10 * ((semilla DIV 25) MOD 6)) / 100;
        ELSE
            largo := cajaLargo;
            ancho := cajaAncho;
            alto := cajaAlto;
        ENDIF
        IF ancho > largo THEN
            ! El lado largo va siempre como largo (el giro es el del lado largo).
            cambio := largo;
            largo := ancho;
            ancho := cambio;
        ENDIF
        indiceGiro{n} := k;
        dimLargo{n} := largo;
        dimAncho{n} := ancho;
        dimAlto{n} := alto;
        giroCaja := giroMin + (k - 1) * giroPaso;
        EscribirCaja n, recogidaX;
    ENDPROC

    ! La caja n de la app: el lado largo como largo y el giro entre -90 y 90.
    PROC PrepararCajaMano(num n)
        VAR num largo;
        VAR num ancho;
        VAR num k;

        largo := manoLargo;
        ancho := manoAncho;
        giroCaja := manoGiro;
        IF ancho > largo THEN
            largo := manoAncho;
            ancho := manoLargo;
            giroCaja := giroCaja + 90;
        ENDIF
        WHILE giroCaja >= 90 DO
            giroCaja := giroCaja - 180;
        ENDWHILE
        WHILE giroCaja < -90 DO
            giroCaja := giroCaja + 180;
        ENDWHILE
        dimLargo{n} := largo;
        dimAncho{n} := ancho;
        dimAlto{n} := manoAlto;
        ! El Positioner del giro mas parecido la pone al principio de la cinta; el complemento del 3D pone el giro exacto.
        k := Round((giroCaja - giroMin) / giroPaso) + 1;
        IF k < 1 OR k > nGiros THEN
            k := 1;
        ENDIF
        indiceGiro{n} := k;
        EscribirCaja n, manoX;
    ENDPROC

    ! caja.csv: una sola linea, la de la caja que sale ahora: largo;ancho;alto;giro;x;y;zCinta;n (y no se usa: la caja para
    ! en el sensor). La leen el PC y el complemento del 3D. x se deja donde el sensor la ve.
    PROC EscribirCaja(num n, num x)
        VAR iodev fichero;
        VAR num xCinta;

        xCinta := x;
        IF xCinta < cintaXMin THEN
            xCinta := cintaXMin;
        ENDIF
        IF xCinta > cintaXMax THEN
            xCinta := cintaXMax;
        ENDIF
        Open "HOME:/caja.csv", fichero \Write;
        Write fichero, NumToStr(dimLargo{n}, 1) + ";" + NumToStr(dimAncho{n}, 1) + ";" + NumToStr(dimAlto{n}, 1) + ";" + NumToStr(giroCaja, 1) \NoNewLine;
        Write fichero, ";" + NumToStr(xCinta, 1) + ";0;" + NumToStr(zCinta, 1) + ";" + NumToStr(n, 0);
        Close fichero;
    ENDPROC

    ! Solo simulacion: la zona de la mesa en HOME:/mesa.csv, para que el complemento ponga la mesa del 3D igual.
    PROC EscribirMesa()
        VAR iodev fichero;
        VAR string texto;

        IF NOT modoSimulacion THEN
            RETURN;
        ENDIF
        texto := NumToStr(mesaX0, 1) + ";" + NumToStr(mesaY0, 1) + ";" + NumToStr(mesaLargo, 1);
        texto := texto + ";" + NumToStr(mesaAncho, 1) + ";" + NumToStr(mesaZ, 1) + ";" + NumToStr(mesaGiro, 1);
        IF texto <> mesaEscrita THEN
            Open "HOME:/mesa.csv", fichero \Write;
            Write fichero, texto;
            Close fichero;
            mesaEscrita := texto;
        ENDIF
    ENDPROC

    ! TRUE si el mensaje del PC es uno de los que solo traen datos: medida, puesta, ocupacion o parar.
    FUNC bool EsDato(string texto)
        VAR num dos;
        VAR string nombre;

        dos := StrFind(texto, 1, ":");
        IF dos <= 1 OR dos > StrLen(texto) THEN
            RETURN FALSE;
        ENDIF
        nombre := StrPart(texto, 1, dos - 1);
        RETURN nombre = "medida" OR nombre = "puesta" OR nombre = "ocupacion" OR nombre = "parar";
    ENDFUNC

    ! medida:<estado>:<n>:<largo>:<ancho>:<alto>:<giro>:<x>:<y>   puesta:<k>:<x>:<y>:<largo>:<ancho>:<alto>:<giro>
    ! ocupacion:<cajas>:<porcentaje>                               parar:<motivo>
    PROC GuardarDato(string texto)
        VAR num dos;
        VAR string nombre;
        VAR num k;

        dos := StrFind(texto, 1, ":");
        nombre := StrPart(texto, 1, dos - 1);
        IF nombre = "medida" THEN
            medidaEstado := Campo(texto, 1);
            medidaMuestras := Campo(texto, 2);
            medidaLargo := Campo(texto, 3);
            medidaAncho := Campo(texto, 4);
            medidaAlto := Campo(texto, 5);
            medidaGiro := Campo(texto, 6);
            medidaX := Campo(texto, 7);
            medidaY := Campo(texto, 8);
        ELSEIF nombre = "puesta" THEN
            k := Campo(texto, 1);
            IF k >= 1 AND k <= maxCajas THEN
                puestaX{k} := Campo(texto, 2);
                puestaY{k} := Campo(texto, 3);
                puestaLargo{k} := Campo(texto, 4);
                puestaAncho{k} := Campo(texto, 5);
                puestaAlto{k} := Campo(texto, 6);
                puestaGiro{k} := Campo(texto, 7);
            ENDIF
        ELSEIF nombre = "ocupacion" THEN
            cajasPuestas := Campo(texto, 1);
            ocupacionMesa := Campo(texto, 2);
        ELSE
            IF dos < StrLen(texto) THEN
                hmiMensaje := StrPart(texto, dos + 1, StrLen(texto) - dos);
            ENDIF
            pcDecision := PC_PARAR;
        ENDIF
    ENDPROC

    ! El campo numero k (desde 1) de un mensaje "nombre:v1:v2:..."; 0 si falta o no es un numero.
    FUNC num Campo(string texto, num k)
        VAR num ini := 1;
        VAR num fin;
        VAR num signo := 1;
        VAR num valor := 0;
        VAR string parte;

        FOR i FROM 1 TO k DO
            IF ini > StrLen(texto) THEN
                RETURN 0;
            ENDIF
            ini := StrFind(texto, ini, ":") + 1;
        ENDFOR
        IF ini > StrLen(texto) THEN
            RETURN 0;
        ENDIF
        fin := StrFind(texto, ini, ":");
        IF fin <= ini THEN
            RETURN 0;
        ENDIF
        parte := StrPart(texto, ini, fin - ini);
        ! El signo, aparte (como en el giro).
        IF StrPart(parte, 1, 1) = "-" THEN
            IF StrLen(parte) < 2 THEN
                RETURN 0;
            ENDIF
            signo := -1;
            parte := StrPart(parte, 2, StrLen(parte) - 1);
        ENDIF
        IF StrToVal(parte, valor) THEN
            RETURN signo * valor;
        ENDIF
        RETURN 0;
    ENDFUNC

    ! Avisa al complemento de RobotStudio CajasVariables de que la tanda ha terminado: escribe HOME:/fin_tanda.txt (junto a
    ! caja.csv) y el complemento quita las cajas de la mesa. Solo en simulacion (en real no hay cajas en el 3D).
    PROC MarcarFinTanda()
        VAR iodev marca;

        IF modoSimulacion THEN
            Open "HOME:/fin_tanda.txt", marca \Write;
            Write marca, "fin de la tanda de " + NumToStr(cajaNum, 0) + " cajas a las " + CTime();
            Close marca;
        ENDIF
    ENDPROC

    ! Punto de espera segun la app: seguroX/Y/Z (TCP) y tcpZ (brida - TCP). Se llama al empezar cada tanda, antes de
    ! moverse. herrPinza lleva el mismo tcpZ.
    PROC AplicarSeguro()
        pSeguro.trans := [seguroX, seguroY, seguroZ];
        pSeguroBrida.trans := [seguroX, seguroY, seguroZ + tcpZ];
        pStart.trans := [seguroX, seguroY, seguroZ + tcpZ + 50];
        herrPinza.tframe.trans.z := tcpZ;
        ! La carga de la pinza: la misma masa en las dos herramientas. El centro de gravedad se da respecto a la brida; en herrPinza
        ! (cuyo origen es el TCP, tcpZ mas abajo) es el mismo punto visto desde ahi.
        herrBrida.tload.mass := pinzaMasa;
        herrBrida.tload.cog := [pinzaCdgX, pinzaCdgY, pinzaCdgZ];
        herrPinza.tload.mass := pinzaMasa;
        herrPinza.tload.cog := [pinzaCdgX, pinzaCdgY, pinzaCdgZ - tcpZ];
    ENDPROC

    ! Lleva el TCP de la pinza a (irX, irY, irZ) con la orientacion de ahora, a la velocidad de la app. La pide la pestana
    ! "Ir a punto" (irOrden = 1). Con las configuraciones de ejes de ahora: no cambia de codo ni de muneca.
    PROC IrAPunto()
        VAR robtarget destino;
        VAR speeddata vIr := [50, 500, 5000, 1000];
        VAR num v;

        irMensaje := "";
        irOrden := 2;
        AplicarSeguro;
        ! Los traslados largos cambian de cuadrante: sin esto MoveL falla por configuracion de ejes
        ConfL \Off;
        v := velocidad;
        IF v < 5 THEN
            v := 5;
        ENDIF
        IF v > 250 THEN
            v := 250;
        ENDIF
        vIr.v_tcp := v;
        destino := CRobT(\Tool:=herrPinza \WObj:=wobj0);
        destino.trans := [irX, irY, irZ];
        IF irModo = 1 THEN
            MoveJ destino, vIr, fine, herrPinza \WObj:=wobj0;
        ELSE
            MoveL destino, vIr, fine, herrPinza \WObj:=wobj0;
        ENDIF
        ConfL \On;
        irOrden := 3;
        RETURN;
    ERROR
        ConfL \On;
        irMensaje := "Error " + NumToStr(ERRNO, 0) + " al mover: mira el Event Log";
        irOrden := 4;
        RETURN;
    ENDPROC

    ! Modo real sin boton: espera CajaEnRecogida, como mucho tMaxCaja s (0 = sin limite).
    PROC EsperarCajaReal()
        VAR bool sinCaja;
        IF tMaxCaja > 0 THEN
            WaitDI CajaEnRecogida, 1 \MaxTime:=tMaxCaja \TimeFlag:=sinCaja;
            IF sinCaja THEN
                hmiFase := FASE_ERROR;
                Aviso "La caja no ha llegado (CajaEnRecogida)";
                Stop;
            ENDIF
        ELSE
            WaitDI CajaEnRecogida, 1;
        ENDIF
    ENDPROC

    ! Aviso en la app (hmiMensaje) y, si hmiMensajes es TRUE, tambien en el FlexPendant (TPWrite). Texto de
    ! 80 caracteres como maximo.
    PROC Aviso(string texto)
        hmiMensaje := texto;
        Nota texto;
    ENDPROC

    ! Solo en el FlexPendant, y solo si la app lo permite (hmiMensajes).
    PROC Nota(string texto)
        IF hmiMensajes THEN
            TPWrite texto;
        ENDIF
    ENDPROC

    ! Solo simulacion: pone la caja del 3D al inicio de la cinta con el giro numero k (1..12).
    PROC ColocarCaja(num k)
        TEST k
        CASE 1:
            PulseDO \PLength:=0.2, CajaPos01;
        CASE 2:
            PulseDO \PLength:=0.2, CajaPos02;
        CASE 3:
            PulseDO \PLength:=0.2, CajaPos03;
        CASE 4:
            PulseDO \PLength:=0.2, CajaPos04;
        CASE 5:
            PulseDO \PLength:=0.2, CajaPos05;
        CASE 6:
            PulseDO \PLength:=0.2, CajaPos06;
        CASE 7:
            PulseDO \PLength:=0.2, CajaPos07;
        CASE 8:
            PulseDO \PLength:=0.2, CajaPos08;
        CASE 9:
            PulseDO \PLength:=0.2, CajaPos09;
        CASE 10:
            PulseDO \PLength:=0.2, CajaPos10;
        CASE 11:
            PulseDO \PLength:=0.2, CajaPos11;
        CASE 12:
            PulseDO \PLength:=0.2, CajaPos12;
        DEFAULT:
            Nota "ColocarCaja: giro no valido " + NumToStr(k, 0);
            Stop;
        ENDTEST
        ! Margen para que RobotStudio mueva la caja. Solo simulacion, no entra en la secuencia real.
        WaitTime 0.5;
    ENDPROC

    ! ---- T_COM: pinza y avisos al PC ----
    PROC main_pinza()
        VAR socketdev sock;
        VAR string orden;
        VAR bool fallo;
        VAR bool salir := FALSE;
        VAR num giroLeido;
        VAR num signoGiro;
        VAR string textoGiro;
        VAR string textoMesa;
        VAR string textoAjustes;
        VAR num esperaPinza;
        VAR string textoCamara;
        VAR num posCamara;
        VAR num fotosLeidas;

        hmiPcConectado := FALSE;
        SocketCreate sock;
        SocketConnect sock, ipPC, puertoPC;
        hmiPcConectado := TRUE;
        WHILE NOT salir DO
            SocketReceive sock \Str:=orden \Time:=WAIT_MAX;
            IF orden = "cerrar" THEN
                esperaPinza := tMaxPinza;
                IF esperaPinza < 0.5 THEN
                    esperaPinza := 0.5;
                ENDIF
                SetDO PinzaCerrar, 1;
                IF confirmarPinza THEN
                    WaitDI PinzaCerrada, 1 \MaxTime:=esperaPinza \TimeFlag:=fallo;
                ELSE
                    ! Sin confirmacion (confirmarPinza = FALSE): se espera tAgarre, como minimo 0,5 s, y se da por cerrada.
                    fallo := FALSE;
                    esperaPinza := tAgarre;
                    IF esperaPinza < 0.5 THEN
                        esperaPinza := 0.5;
                    ENDIF
                    WaitTime esperaPinza;
                ENDIF
                IF fallo THEN
                    hmiFase := FASE_ERROR;
                    Aviso "La pinza no ha confirmado el agarre";
                    SocketSend sock \Str:="fallo_pinza";
                    salir := TRUE;
                ELSE
                    hmiFase := FASE_AGARRADA;
                    ! Pausa para que la pinza apriete antes de que el PC suba la caja (con confirmacion; sin ella ya se ha esperado).
                    IF confirmarPinza AND tAgarre > 0 THEN
                        WaitTime tAgarre;
                    ENDIF
                    SocketSend sock \Str:="cerrada";
                ENDIF
            ELSEIF orden = "abrir" THEN
                esperaPinza := tMaxPinza;
                IF esperaPinza < 0.5 THEN
                    esperaPinza := 0.5;
                ENDIF
                SetDO PinzaCerrar, 0;
                ! Igual que al cerrar: se espera la confirmacion (PinzaCerrada vuelve a 0). En simulacion la baja
                ! el SmartComponent VacuumPen_SComp al soltar la caja.
                IF confirmarPinza THEN
                    WaitDI PinzaCerrada, 0 \MaxTime:=esperaPinza \TimeFlag:=fallo;
                ELSE
                    ! Sin confirmacion (confirmarPinza = FALSE): se espera tSuelta, como minimo 0,5 s, y se da por abierta.
                    fallo := FALSE;
                    esperaPinza := tSuelta;
                    IF esperaPinza < 0.5 THEN
                        esperaPinza := 0.5;
                    ENDIF
                    WaitTime esperaPinza;
                ENDIF
                IF fallo THEN
                    hmiFase := FASE_ERROR;
                    Aviso "La pinza no ha confirmado la apertura";
                    SocketSend sock \Str:="fallo_pinza";
                    salir := TRUE;
                ELSE
                    hmiFase := FASE_SOLTADA;
                    ! Pausa para que la caja se asiente antes de que el PC se vaya (con confirmacion; sin ella ya se ha esperado).
                    IF confirmarPinza AND tSuelta > 0 THEN
                        WaitTime tSuelta;
                    ENDIF
                    SocketSend sock \Str:="abierta";
                ENDIF
            ELSEIF orden = "fin_caja" THEN
                ! T_ROB1 tiene el EGM y lo cierra solo cuando el robot queda convergido en la salida
                ! (tiempoConv segundos): aqui se espera a que lo haya hecho.
                finCajaRecibido := TRUE;
                hmiFase := FASE_CERRANDO_EGM;
                WaitUntil egmParado \MaxTime:=tiempoConv + 10 \TimeFlag:=fallo;
                IF fallo THEN
                    hmiFase := FASE_ERROR;
                    Aviso "T_ROB1 no ha cerrado el EGM a tiempo";
                    SocketSend sock \Str:="fallo_egm";
                    salir := TRUE;
                ELSE
                    SocketSend sock \Str:="fin_ok";
                ENDIF
            ELSEIF orden = "fin_programa" THEN
                pcEnterado := TRUE;
                salir := TRUE;
            ELSEIF orden = "lote" THEN
                ! El PC pregunta cuantas cajas tiene la tanda y en que modo esta RAPID: los pone la app.
                IF modoSimulacion THEN
                    SocketSend sock \Str:="lote:" + NumToStr(nTanda, 0) + ":sim";
                ELSE
                    SocketSend sock \Str:="lote:" + NumToStr(nTanda, 0) + ":real";
                ENDIF
            ELSEIF orden = "mesa" THEN
                ! La zona de la mesa y los limites del robot, en una sola respuesta (maximo 80 caracteres).
                textoMesa := "mesa:" + NumToStr(mesaX0, 1) + ":" + NumToStr(mesaY0, 1);
                textoMesa := textoMesa + ":" + NumToStr(mesaLargo, 1) + ":" + NumToStr(mesaAncho, 1);
                textoMesa := textoMesa + ":" + NumToStr(mesaZ, 1) + ":" + NumToStr(mesaHueco, 1);
                textoMesa := textoMesa + ":" + NumToStr(egmMaxPos, 0) + ":" + NumToStr(alcanceMax, 0);
                SocketSend sock \Str:=textoMesa;
            ELSEIF orden = "recogida" THEN
                ! Ajustes de puesta en marcha (ventana Parametros de la app), en tres mensajes de 80 caracteres como
                ! maximo: recogida, agarre y celda.
                textoAjustes := "recogida:" + NumToStr(recogidaModo, 0) + ":" + NumToStr(recogidaX, 1) + ":" + NumToStr(recogidaY, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(recogidaTolX, 1) + ":" + NumToStr(recogidaTolY, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(camaraOffsetX, 1) + ":" + NumToStr(camaraOffsetY, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(camaraOffsetGiro, 1) + ":" + NumToStr(tMaxCamara, 1);
                SocketSend sock \Str:=textoAjustes;
            ELSEIF orden = "agarre" THEN
                textoAjustes := "agarre:" + NumToStr(agarreModo, 0) + ":" + NumToStr(agarrePorcentaje, 1) + ":" + NumToStr(agarreHundimiento, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(agarreMinimo, 1) + ":" + NumToStr(solapeMinimo, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(aperturaPinza, 1) + ":" + NumToStr(grosorDedo, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(giroPinza, 1);
                SocketSend sock \Str:=textoAjustes;
            ELSEIF orden = "celda" THEN
                textoAjustes := "celda:" + NumToStr(zCinta, 1) + ":" + NumToStr(margenAproximacion, 1) + ":" + NumToStr(tcpZ, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(seguroX, 1) + ":" + NumToStr(seguroY, 1) + ":" + NumToStr(seguroZ, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(velocidad, 1) + ":" + NumToStr(zMinima, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(holguraSuelta, 1);
                SocketSend sock \Str:=textoAjustes;
            ELSEIF orden = "camara" THEN
                ! La carpeta de fotos que ha elegido la app ("" = la camara de la configuracion del PC).
                IF StrLen(camaraCarpeta) > 70 THEN
                    SocketSend sock \Str:="camara:" + StrPart(camaraCarpeta, 1, 70);
                ELSE
                    SocketSend sock \Str:="camara:" + camaraCarpeta;
                ENDIF
            ELSEIF orden = "caja" THEN
                ! El PC pregunta si ha llegado una caja y esta sin decidir.
                IF finTanda THEN
                    SocketSend sock \Str:="caja:fin";
                ELSEIF cajaLista AND (pcDecision = 0) THEN
                    SocketSend sock \Str:="caja:si:" + NumToStr(cajaNum + 1, 0);
                ELSE
                    SocketSend sock \Str:="caja:no";
                ENDIF
            ELSEIF orden = "tanda" THEN
                IF seguirLlenando THEN
                    SocketSend sock \Str:="tanda:" + NumToStr(modoTanda, 0) + ":1";
                ELSE
                    SocketSend sock \Str:="tanda:" + NumToStr(modoTanda, 0) + ":0";
                ENDIF
                ! Por defecto cada tanda empieza de cero: hay que pedirlo cada vez.
                seguirLlenando := FALSE;
            ELSEIF orden = "reparto" THEN
                textoAjustes := "reparto:" + NumToStr(mesaGiro, 1) + ":" + NumToStr(mesaJunta, 1);
                textoAjustes := textoAjustes + ":" + NumToStr(anchoDedo, 1) + ":" + NumToStr(radioBase, 1);
                SocketSend sock \Str:=textoAjustes;
            ELSEIF orden = "adelante" THEN
                pcDecision := PC_ADELANTE;
                SocketSend sock \Str:="ok";
            ELSEIF orden = "llena" THEN
                mesaLlena := TRUE;
                pcDecision := PC_LLENA;
                SocketSend sock \Str:="ok";
            ELSEIF EsDato(orden) THEN
                GuardarDato orden;
                SocketSend sock \Str:="ok";
            ELSEIF StrLen(orden) > 5 THEN
                ! giro:<grados>. El PC cuenta el giro de la caja que ha leido (en simulacion, del CSV).
                ! El signo se trata aparte para no depender de como StrToVal lee los negativos.
                IF StrPart(orden, 1, 5) = "giro:" THEN
                    IF StrPart(orden, 6, 1) = "-" THEN
                        signoGiro := -1;
                        textoGiro := StrPart(orden, 7, StrLen(orden) - 6);
                    ELSE
                        signoGiro := 1;
                        textoGiro := StrPart(orden, 6, StrLen(orden) - 5);
                    ENDIF
                    IF StrToVal(textoGiro, giroLeido) THEN
                        hmiGiroPc := signoGiro * giroLeido;
                        SocketSend sock \Str:="giro_ok";
                    ELSE
                        SocketSend sock \Str:="giro_mal";
                    ENDIF
                ENDIF
                ! Avisos del PC sobre la camara de ensayo. Siempre se contesta (si no, el PC espera hasta agotar su tiempo).
                IF StrLen(orden) > 12 THEN
                    IF StrPart(orden, 1, 12) = "camara_info:" THEN
                        ! camara_info:<fotos>:<estado>
                        posCamara := StrFind(orden, 13, ":");
                        IF posCamara > 13 AND posCamara <= StrLen(orden) THEN
                            IF StrToVal(StrPart(orden, 13, posCamara - 13), fotosLeidas) THEN
                                camaraFotos := fotosLeidas;
                                IF posCamara < StrLen(orden) THEN
                                    camaraEstado := StrPart(orden, posCamara + 1, StrLen(orden) - posCamara);
                                ELSE
                                    camaraEstado := "";
                                ENDIF
                                SocketSend sock \Str:="camara_ok";
                            ELSE
                                SocketSend sock \Str:="camara_mal";
                            ENDIF
                        ELSE
                            SocketSend sock \Str:="camara_mal";
                        ENDIF
                    ELSEIF StrLen(orden) >= 15 AND StrPart(orden, 1, 13) = "camara_lista:" THEN
                        ! camara_lista:<k>:<nombres separados por ;>, con k = 1, 2 o 3 (la lista puede venir vacia)
                        IF StrLen(orden) > 15 THEN
                            textoCamara := StrPart(orden, 16, StrLen(orden) - 15);
                        ELSE
                            textoCamara := "";
                        ENDIF
                        IF StrPart(orden, 14, 1) = "1" THEN
                            camaraLista1 := textoCamara;
                            SocketSend sock \Str:="camara_ok";
                        ELSEIF StrPart(orden, 14, 1) = "2" THEN
                            camaraLista2 := textoCamara;
                            SocketSend sock \Str:="camara_ok";
                        ELSEIF StrPart(orden, 14, 1) = "3" THEN
                            camaraLista3 := textoCamara;
                            SocketSend sock \Str:="camara_ok";
                        ELSE
                            SocketSend sock \Str:="camara_mal";
                        ENDIF
                    ENDIF
                ENDIF
            ENDIF
        ENDWHILE
        SocketClose sock;
        hmiPcConectado := FALSE;
    ENDPROC

    ! ---- Comprobacion de alcance (ejecutar a mano con PP a Rutina, solo T_ROB1) ----
    ! Lleva la herramienta, mirando hacia abajo, por los puntos criticos de la celda. Si algun
    ! MoveJ da error de alcance o de configuracion, ese punto no es alcanzable: hay que bajar
    ! pSeguro o mover la pieza. Las cotas son respecto a la base del robot.
    PROC prueba_alcance()
        ConfJ \Off;
        ConfL \Off;
        MoveJ pSeguro, v100, fine, herrPinza;
        MoveJ punto(700, 0, 485), v100, fine, herrPinza;
        MoveJ punto(700, 0, 320), v50, fine, herrPinza;
        MoveJ punto(700, 0, 485), v50, fine, herrPinza;
        MoveJ pSeguro, v100, fine, herrPinza;
        MoveJ punto(-220, 542, 485), v100, fine, herrPinza;
        MoveJ punto(-220, 542, 420), v50, fine, herrPinza;
        MoveJ punto(-220, 542, 585), v50, fine, herrPinza;
        MoveJ pSeguro, v100, fine, herrPinza;
        Nota "prueba_alcance: todos los puntos alcanzados";
    ENDPROC

    FUNC robtarget punto(num x, num y, num z)
        VAR robtarget p;
        p := pSeguro;
        p.trans := [x, y, z];
        RETURN p;
    ENDFUNC

ENDMODULE
