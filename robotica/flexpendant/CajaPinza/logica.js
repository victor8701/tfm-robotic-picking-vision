/*
 * Logica de la app CajaPinza, sin DOM ni RWS: asi se prueba con Node (tests/test_flexpendant.py lanza
 * logica.test.js). Las tablas (fases, nombres de las PERS y de las senales) y la formula de los giros
 * son copia de rapid/MOD_CajaPinza.mod y rapid/cfg/EIO/EIO.cfg; test_flexpendant.py comprueba que
 * siguen siendo iguales.
 *
 * Todo el estado de la celda cabe en un objeto (estadoInicial). calcularVista(estado) devuelve lo que
 * hay que dibujar: textos, botones activos, avisos, lista de giros... app.js solo lo pinta.
 */
(function (raiz, fabrica) {
    'use strict';
    if (typeof module === 'object' && module.exports) {
        module.exports = fabrica();
    } else {
        raiz.Logica = fabrica();
    }
}(typeof self !== 'undefined' ? self : this, function () {
    'use strict';

    // ---- Constantes de MOD_CajaPinza.mod ----
    const TAREA = 'T_ROB1';
    const MODULO = 'MOD_CajaPinza';
    const MAX_CAJAS = 100;      // maxCajas
    const N_GIROS = 12;         // nGiros
    const GIRO_MIN = -90;       // giroMin (grados)
    const GIRO_PASO = 15;       // giroPaso (grados)
    const SIN_GIRO = 999;       // sinGiro: el giro todavia no se sabe
    const SEMILLA_MOD = 8192;   // modulo del generador de giros; tambien el tope de semillaGiros

    // Momentos de la celda: FASE_<NOMBRE> de MOD_CajaPinza.mod.
    const FASES = Object.freeze({
        PARADO: 0, ESPERA_INICIAR: 1, A_SEGURA: 2, COLOCANDO: 3, CINTA: 4, ESPERA_CAJA: 5, EGM_ABIERTO: 6,
        AGARRADA: 7, SOLTADA: 8, CERRANDO_EGM: 9, VUELTA: 10, FIN: 11, MESA_LLENA: 12, MIDIENDO: 13, ESPERA_MANO: 14, ERROR: 99
    });

    // PERS de MOD_CajaPinza que usa la app. clave: nombre en el estado. escribe: la app la escribe.
    // lee: false = solo la escribe la app (no se suscribe). tipo: bool | num | string.
    const VARIABLES = Object.freeze({
        usarHmi:           {tipo: 'bool',   clave: 'usarHmi'},
        hmiFase:           {tipo: 'num',    clave: 'fase'},
        hmiIniciar:        {tipo: 'bool',   clave: 'iniciar', escribe: true, lee: false},
        hmiCajaEnPosicion: {tipo: 'bool',   clave: 'cajaEnPosicion', escribe: true, lee: false},
        hmiConfirmar:      {tipo: 'bool',   clave: 'confirmar', escribe: true},
        hmiPcConectado:    {tipo: 'bool',   clave: 'pcConectado'},
        hmiGiroCaja:       {tipo: 'num',    clave: 'giroCaja'},
        hmiGiroPc:         {tipo: 'num',    clave: 'giroPc'},
        hmiMensaje:        {tipo: 'string', clave: 'mensaje'},
        cajaNum:           {tipo: 'num',    clave: 'cajaNum'},
        nCajas:            {tipo: 'num',    clave: 'nCajas', escribe: true},
        modoSimulacion:    {tipo: 'bool',   clave: 'modoSimulacion', escribe: true},
        indiceFijo:        {tipo: 'num',    clave: 'indiceFijo', escribe: true},
        semillaGiros:      {tipo: 'num',    clave: 'semilla', escribe: true},
        mesaX0:            {tipo: 'num',    clave: 'mesaX0', escribe: true},
        mesaY0:            {tipo: 'num',    clave: 'mesaY0', escribe: true},
        mesaLargo:         {tipo: 'num',    clave: 'mesaLargo', escribe: true},
        mesaAncho:         {tipo: 'num',    clave: 'mesaAncho', escribe: true},
        mesaZ:             {tipo: 'num',    clave: 'mesaZ', escribe: true},
        mesaHueco:         {tipo: 'num',    clave: 'mesaHueco', escribe: true},
        mesaGiro:          {tipo: 'num',    clave: 'mesaGiro', escribe: true},
        mesaJunta:         {tipo: 'num',    clave: 'mesaJunta', escribe: true},
        egmMaxPos:         {tipo: 'num',    clave: 'egmMaxPos', escribe: true},
        alcanceMax:        {tipo: 'num',    clave: 'alcanceMax', escribe: true},
        cajaLargo:         {tipo: 'num',    clave: 'cajaLargo', escribe: true},
        cajaAncho:         {tipo: 'num',    clave: 'cajaAncho', escribe: true},
        cajaAlto:          {tipo: 'num',    clave: 'cajaAlto', escribe: true},
        cajasVariables:    {tipo: 'bool',   clave: 'cajasVariables', escribe: true},
        hmiMensajes:       {tipo: 'bool',   clave: 'mensajes', escribe: true},
        recogidaModo:        {tipo: 'num',    clave: 'recogidaModo', escribe: true},
        recogidaX:           {tipo: 'num',    clave: 'recogidaX', escribe: true},
        recogidaY:           {tipo: 'num',    clave: 'recogidaY', escribe: true},
        recogidaTolX:        {tipo: 'num',    clave: 'recogidaTolX', escribe: true},
        recogidaTolY:        {tipo: 'num',    clave: 'recogidaTolY', escribe: true},
        camaraOffsetX:       {tipo: 'num',    clave: 'camaraOffsetX', escribe: true},
        camaraOffsetY:       {tipo: 'num',    clave: 'camaraOffsetY', escribe: true},
        camaraOffsetGiro:    {tipo: 'num',    clave: 'camaraOffsetGiro', escribe: true},
        tMaxCamara:          {tipo: 'num',    clave: 'tMaxCamara', escribe: true},
        zCinta:              {tipo: 'num',    clave: 'zCinta', escribe: true},
        giroPinza:           {tipo: 'num',    clave: 'giroPinza', escribe: true},
        agarreModo:          {tipo: 'num',    clave: 'agarreModo', escribe: true},
        agarrePorcentaje:    {tipo: 'num',    clave: 'agarrePorcentaje', escribe: true},
        agarreHundimiento:   {tipo: 'num',    clave: 'agarreHundimiento', escribe: true},
        agarreMinimo:        {tipo: 'num',    clave: 'agarreMinimo', escribe: true},
        solapeMinimo:        {tipo: 'num',    clave: 'solapeMinimo', escribe: true},
        aperturaPinza:       {tipo: 'num',    clave: 'aperturaPinza', escribe: true},
        grosorDedo:          {tipo: 'num',    clave: 'grosorDedo', escribe: true},
        tcpZ:                {tipo: 'num',    clave: 'tcpZ', escribe: true},
        margenAproximacion:  {tipo: 'num',    clave: 'margenAproximacion', escribe: true},
        holguraSuelta:       {tipo: 'num',    clave: 'holguraSuelta', escribe: true},
        confirmarPinza:      {tipo: 'bool',   clave: 'confirmarPinza', escribe: true},
        pinzaMasa:           {tipo: 'num',    clave: 'pinzaMasa', escribe: true},
        pinzaCdgX:           {tipo: 'num',    clave: 'pinzaCdgX', escribe: true},
        pinzaCdgY:           {tipo: 'num',    clave: 'pinzaCdgY', escribe: true},
        pinzaCdgZ:           {tipo: 'num',    clave: 'pinzaCdgZ', escribe: true},
        tAntesAgarrar:       {tipo: 'num',    clave: 'tAntesAgarrar', escribe: true},
        tAgarre:             {tipo: 'num',    clave: 'tAgarre', escribe: true},
        tSuelta:             {tipo: 'num',    clave: 'tSuelta', escribe: true},
        tMaxPinza:           {tipo: 'num',    clave: 'tMaxPinza', escribe: true},
        tMaxCaja:            {tipo: 'num',    clave: 'tMaxCaja', escribe: true},
        tiempoConv:          {tipo: 'num',    clave: 'tiempoConv', escribe: true},
        velocidad:           {tipo: 'num',    clave: 'velocidad', escribe: true},
        zMinima:             {tipo: 'num',    clave: 'zMinima', escribe: true},
        seguroX:             {tipo: 'num',    clave: 'seguroX', escribe: true},
        seguroY:             {tipo: 'num',    clave: 'seguroY', escribe: true},
        seguroZ:             {tipo: 'num',    clave: 'seguroZ', escribe: true},
        camaraCarpeta:     {tipo: 'string', clave: 'camaraCarpeta', escribe: true},
        camaraLista1:      {tipo: 'string', clave: 'camaraLista1'},
        camaraLista2:      {tipo: 'string', clave: 'camaraLista2'},
        camaraLista3:      {tipo: 'string', clave: 'camaraLista3'},
        camaraFotos:       {tipo: 'num',    clave: 'camaraFotos'},
        camaraEstado:      {tipo: 'string', clave: 'camaraEstado'},
        irX:               {tipo: 'num',    clave: 'irX', escribe: true, lee: false},
        irY:               {tipo: 'num',    clave: 'irY', escribe: true, lee: false},
        irZ:               {tipo: 'num',    clave: 'irZ', escribe: true, lee: false},
        irModo:            {tipo: 'num',    clave: 'irModo', escribe: true, lee: false},
        irOrden:           {tipo: 'num',    clave: 'irOrden', escribe: true},
        irMensaje:         {tipo: 'string', clave: 'irMensaje'},
        hmiCaja:           {tipo: 'string', clave: 'caja'},
        // Tanda hasta llenar la mesa (1) o de nCajas (0), y cajas puestas a mano (solo simulacion)
        modoTanda:         {tipo: 'num',    clave: 'modoTanda', escribe: true},
        cajasAMano:        {tipo: 'bool',   clave: 'cajasAMano', escribe: true},
        manoLargo:         {tipo: 'num',    clave: 'manoLargo', escribe: true},
        manoAncho:         {tipo: 'num',    clave: 'manoAncho', escribe: true},
        manoAlto:          {tipo: 'num',    clave: 'manoAlto', escribe: true},
        manoGiro:          {tipo: 'num',    clave: 'manoGiro', escribe: true},
        manoX:             {tipo: 'num',    clave: 'manoX', escribe: true},
        hmiManoOrden:      {tipo: 'num',    clave: 'manoOrden', escribe: true, lee: false},
        // Las cajas que ya estan en la mesa, tal como las ha dejado el PC
        cajasPuestas:      {tipo: 'num',    clave: 'cajasPuestas'},
        ocupacionMesa:     {tipo: 'num',    clave: 'ocupacion'},
        puestaX:           {tipo: 'lista',  clave: 'puestaX'},
        puestaY:           {tipo: 'lista',  clave: 'puestaY'},
        puestaLargo:       {tipo: 'lista',  clave: 'puestaLargo'},
        puestaAncho:       {tipo: 'lista',  clave: 'puestaAncho'},
        puestaAlto:        {tipo: 'lista',  clave: 'puestaAlto'},     // en negativo: aun no esta, es donde va a ir
        puestaGiro:        {tipo: 'lista',  clave: 'puestaGiro'}
    });

    // La siguiente caja puesta a mano: medidas (mm), giro (grados) y centro en la base del robot.
    const CAMPOS_MANO = Object.freeze([
        {clave: 'manoLargo', nombre: 'Largo',              min: 10,    max: 600},
        {clave: 'manoAncho', nombre: 'Ancho',              min: 10,    max: 600},
        {clave: 'manoAlto',  nombre: 'Alto',               min: 10,    max: 600},
        {clave: 'manoGiro',  nombre: 'Giro',   unidad: '°', min: -180, max: 180},
        {clave: 'manoX',     nombre: 'X en la cinta',      min: 500,   max: 900}
    ]);

    // Mesa de deposito. Valores por defecto de MOD_CajaPinza.mod: la mesa de la simulacion (mesa_marron).
    const MESA_SIM = Object.freeze({mesaX0: -900, mesaY0: 150, mesaLargo: 1200, mesaAncho: 1000, mesaZ: 320, mesaHueco: 40, mesaGiro: 0, mesaJunta: 15});
    const CON_SENTIDO = Object.freeze(['mesaLargo', 'mesaAncho']);   // admiten signo: hacia donde sigue la mesa
    // Campos numericos de la pestana Mesa: grupo, nombre, margenes que acepta la app y ayuda. unidad: mm si no se dice.
    // mesaZ admite negativos (mesa por debajo del plano de la base): el PC lo comprueba contra el suelo del TCP.
    const CAMPOS = Object.freeze([
        {grupo: 'zona', clave: 'mesaX0',    nombre: 'Esquina X',          min: -3000, max: 3000, ayuda: 'x de la esquina que mides'},
        {grupo: 'zona', clave: 'mesaY0',    nombre: 'Esquina Y',          min: -3000, max: 3000, ayuda: 'y de la esquina que mides'},
        {grupo: 'zona', clave: 'mesaLargo', nombre: 'Largo (en X)',       min: 50,    max: 4000, ayuda: 'desde la esquina; el sentido se elige debajo'},
        {grupo: 'zona', clave: 'mesaAncho', nombre: 'Ancho (en Y)',       min: 50,    max: 4000, ayuda: 'desde la esquina; el sentido se elige debajo'},
        {grupo: 'zona', clave: 'mesaZ',     nombre: 'Altura de la mesa',  min: -500,  max: 800,  ayuda: 'z de la superficie (negativa si está bajo el plano de la base)'},
        {grupo: 'zona', clave: 'mesaHueco', nombre: 'Hueco para las mordazas', min: 0, max: 300, ayuda: 'por fuera de las caras que agarra la pinza'},
        {grupo: 'zona', clave: 'mesaGiro',  nombre: 'Giro de la zona',    unidad: '°', min: -180, max: 180, ayuda: 'antihorario, sobre la esquina; 0 = largo en +x'},
        {grupo: 'zona', clave: 'mesaJunta', nombre: 'Junta entre cajas',  min: 0,     max: 100,  ayuda: 'entre cajas y con el borde, en el resto de lados'},
        {grupo: 'caja', clave: 'cajaLargo', nombre: 'Largo máximo',       min: 10,    max: 600,  ayuda: 'lado largo de la mayor caja'},
        {grupo: 'caja', clave: 'cajaAncho', nombre: 'Ancho máximo',       min: 10,    max: 600,  ayuda: 'lado corto de la mayor caja'},
        {grupo: 'caja', clave: 'cajaAlto',  nombre: 'Alto máximo',        min: 10,    max: 600,  ayuda: 'altura de la mayor caja'}
    ]);
    const CAMPOS_MESA = Object.freeze(CAMPOS.filter(function (c) { return c.grupo === 'zona'; }));
    // Caja de referencia por defecto: el cubo de 200 mm de la simulacion.
    const CAJA_SIM = Object.freeze({cajaLargo: 200, cajaAncho: 200, cajaAlto: 200});
    // Geometria del PC con la que se calculan los huecos utiles (celda/config_celda.json y
    // puente_egm/config.celda.json). test_flexpendant.py comprueba que siguen siendo las mismas.
    const PC = Object.freeze({
        inicio: [600, -6.5, 543], zCinta: 220, zSeguro: 485, margen: 65, tcp: 147,
        puente: {x: [-1500, 1500], y: [-1500, 1500], z: [0, 950]}
    });

    // ---- Ventana Parametros: ajustes de puesta en marcha (PERS de MOD_CajaPinza.mod; el PC los pide a RAPID con los
    // mensajes recogida, agarre y celda). nombre, unidad y margenes que acepta la app. tipo: 'num' (por defecto), 'modo'
    // (opciones), 'lectura' (solo se muestra). solo: 'real' = no cuenta en simulacion. depende: {clave, valor, texto} = solo
    // vale con ese modo. protegido: pide confirmacion (advertencia). ----
    const MODO_CAMARA = {clave: 'recogidaModo', valor: 1, texto: 'el modo Cámara'};
    const MODO_PAREDES = {clave: 'agarreModo', valores: [0, 1], texto: 'los modos Porcentaje y Desde la tapa (no con Cuerda)'};

    // ¿Se cumple la condicion `depende` de un ajuste? Un solo valor (valor) o una lista (valores).
    function cumpleDepende(e, d) {
        return d.valores ? d.valores.indexOf(e[d.clave]) >= 0 : e[d.clave] === d.valor;
    }
    const PARAMETROS = Object.freeze([
        {id: 'recogida', titulo: 'Recogida', tomar: 'recogida',
            ayuda: 'Dónde está la caja que se agarra, en mm desde la base del robot. En simulación el punto lo da el sensor de la cinta.',
            items: [
                {clave: 'recogidaModo', tipo: 'modo', nombre: 'Posición de la caja', solo: 'real',
                    opciones: [{valor: 0, texto: 'Fija'}, {valor: 1, texto: 'Cámara'}],
                    ayuda: 'Fija: el robot va siempre a Recogida X, Y: tú pones la caja con su centro ahí y no se usa la cámara. Cámara: va a donde la cámara dice que está la caja, dentro de la zona permitida; si no la ve, el PC se para. Sin la cámara calibrada tocando esquinas, usa Fija. Solo se cambia en modo Real.'},
                {clave: 'recogidaX', nombre: 'Recogida X', unidad: 'mm', min: -1500, max: 1500,
                    ayuda: 'Centro de la caja en x. Con cámara es el punto nominal (centro de la zona permitida).',
                    notaSim: 'En simulación la estación pone la caja en x = 700: cámbialo solo si la mueves.'},
                {clave: 'recogidaY', nombre: 'Recogida Y', unidad: 'mm', min: -1500, max: 1500, solo: 'real',
                    ayuda: 'Centro de la caja en y. Con cámara es el punto nominal.'},
                {clave: 'recogidaTolX', nombre: 'Zona permitida ± X', unidad: 'mm', min: 0, max: 500, solo: 'real', depende: MODO_CAMARA, protegido: true,
                    advertencia: 'Es la zona donde el PC acepta cajas de la cámara: cuanto mayor, más riesgo de agarrar fuera de sitio.',
                    ayuda: 'Si la cámara pone la caja más lejos que esto de X, el PC no se mueve.'},
                {clave: 'recogidaTolY', nombre: 'Zona permitida ± Y', unidad: 'mm', min: 0, max: 500, solo: 'real', depende: MODO_CAMARA, protegido: true,
                    advertencia: 'Es la zona donde el PC acepta cajas de la cámara: cuanto mayor, más riesgo de agarrar fuera de sitio.',
                    ayuda: 'Si la cámara pone la caja más lejos que esto de Y, el PC no se mueve.'},
                {clave: 'camaraOffsetX', nombre: 'Corrección cámara X', unidad: 'mm', min: -200, max: 200, solo: 'real', depende: MODO_CAMARA,
                    ayuda: 'Se suma a la x que mide la cámara (ajuste fino de la calibración).'},
                {clave: 'camaraOffsetY', nombre: 'Corrección cámara Y', unidad: 'mm', min: -200, max: 200, solo: 'real', depende: MODO_CAMARA,
                    ayuda: 'Se suma a la y que mide la cámara.'},
                {clave: 'camaraOffsetGiro', nombre: 'Corrección cámara giro', unidad: '°', min: -90, max: 90, solo: 'real', depende: MODO_CAMARA,
                    ayuda: 'Se suma al giro de la caja que lee la cámara.'},
                {clave: 'zCinta', nombre: 'Altura de la cinta', unidad: 'mm', min: -500, max: 1500, protegido: true,
                    advertencia: 'Con la altura de la cinta mal medida, la pinza baja de más o de menos al agarrar.',
                    ayuda: 'z de la superficie de la cinta, desde la base del robot.'}
            ]},
        {id: 'camara', titulo: 'Cámara',
            ayuda: 'Fotos de ensayo: en vez de la cámara, el PC lee las fotos de una carpeta suya (ensayo en casa). Solo en Real.',
            items: [
                {clave: 'camaraCarpeta', tipo: 'carpeta', nombre: 'Fotos de la cámara', solo: 'real',
                    ayuda: 'La lista la da el PC: carpetas con fotos y su calibración. «La del PC» es la que tenga la configuración del PC (una cámara o una carpeta de fotos), y el estado dice cuál es.'},
                {clave: 'camaraFotos', tipo: 'lectura', nombre: 'Fotos en la carpeta',
                    texto: function (e) { return e.camaraEstado === '' ? '—' : (/^en vivo/.test(e.camaraEstado) ? 'cámara en vivo' : e.camaraFotos + ' fotos'); },
                    ayuda: 'Las cuenta el PC al abrir la carpeta (una cámara en vivo no tiene fotos). Solo se muestra.'},
                {clave: 'camaraEstado', tipo: 'lectura', nombre: 'Estado de la carpeta',
                    texto: function (e) { return e.camaraEstado === '' ? 'el PC aún no ha dicho nada' : e.camaraEstado; },
                    ayuda: 'Lo que dice el PC al abrirla: ok, no existe, sin calibración... Solo se muestra.'}
            ]},
        {id: 'pinza', titulo: 'Pinza y agarre',
            ayuda: 'Cómo agarra y suelta la pinza. h es la altura del punto de agarre sobre la base de la caja.',
            items: [
                {clave: 'giroPinza', nombre: 'Giro de la pinza', unidad: '°', min: -180, max: 180,
                    ayuda: 'Giro extra de las mordazas respecto a la caja (montaje de la pinza). 90 = mordazas en el otro eje.'},
                {clave: 'agarreModo', tipo: 'modo', nombre: 'Altura de agarre',
                    opciones: [{valor: 0, texto: 'Porcentaje'}, {valor: 1, texto: 'Desde la tapa'}, {valor: 2, texto: 'Cuerda'}],
                    ayuda: 'Porcentaje: h = alto × %. Desde la tapa: los dedos cierran siempre a la misma distancia bajo la tapa. Cuerda: la caja lleva una cuerda en el centro de la tapa y los dedos cierran sobre ella (h = alto + altura de la cuerda).'},
                {clave: 'agarrePorcentaje', nombre: 'Agarre (porcentaje)', unidad: '%', min: 1, max: 100, depende: {clave: 'agarreModo', valor: 0, texto: 'el modo Porcentaje'},
                    ayuda: '50 = a media altura de la caja.'},
                {clave: 'agarreHundimiento', nombre: 'Agarre bajo la tapa (o cuerda)', unidad: 'mm', min: 0, max: 500,
                    depende: {clave: 'agarreModo', valores: [1, 2], texto: 'el modo Desde la tapa o Cuerda'},
                    nombreSegun: function (e) { return e.agarreModo === 2 ? 'Cuerda sobre la tapa' : 'Agarre bajo la tapa'; },
                    ayuda: 'Desde la tapa: h = alto − este valor. Cuerda: mm de cuerda por encima de la tapa donde cierran los dedos (h = alto + este valor).',
                    ayudaSegun: function (e) {
                        return e.agarreModo === 2
                            ? 'Mm de cuerda por ENCIMA de la tapa donde cierran los dedos: h = alto + este valor. El PC usa este valor y no el del JSON (celda.cuerda_altura_mm).'
                            : 'h = alto − este valor.';
                    }},
                {clave: 'agarreMinimo', nombre: 'Agarre mínimo', unidad: 'mm', min: 0, max: 500,
                    ayuda: 'h no baja de esto: los dedos sobresalen por debajo del punto de agarre y no deben tocar la cinta.'},
                {clave: 'solapeMinimo', nombre: 'Alto mínimo agarrable', unidad: 'mm', min: 0, max: 500, depende: MODO_PAREDES,
                    ayuda: 'Lo que debe tocar el dedo la pared: una caja más baja no se coge. Con cuerda no se comprueba.'},
                {clave: 'aperturaPinza', nombre: 'Apertura de la pinza', unidad: 'mm', min: 0, max: 500, depende: MODO_PAREDES,
                    ayuda: 'El PC rechaza cajas cuyo lado agarrado (el ancho) es mayor. 0 = sin comprobar. Con cuerda no se comprueba.'},
                {clave: 'grosorDedo', nombre: 'Grosor del dedo', unidad: 'mm', min: 0, max: 200,
                    ayuda: 'Tiene que caber en el hueco entre cajas de la mesa. 0 = sin comprobar.'},
                {clave: 'tcpZ', nombre: 'Largo de la pinza (TCP z)', unidad: 'mm', min: 1, max: 600, protegido: true,
                    advertencia: 'Distancia de la brida al punto de agarre: tiene que ser la de la pinza real o el robot irá a otro punto.',
                    ayuda: 'De la brida al punto donde cierran los dedos.'},
                {clave: 'margenAproximacion', nombre: 'Margen de aproximación', unidad: 'mm', min: 0, max: 500,
                    ayuda: 'Altura sobre la caja al acercarse y al transportar.'},
                {clave: 'holguraSuelta', nombre: 'Holgura al soltar', unidad: 'mm', min: 0, max: 100,
                    ayuda: 'La caja se suelta a esta altura sobre la superficie de la mesa y cae esos milímetros (0 = apoyada). En el laboratorio, 10.'},
                {clave: 'confirmarPinza', tipo: 'modo', bool: true, nombre: 'Confirmación de la pinza',
                    opciones: [{valor: 1, texto: 'Esperar PinzaCerrada'}, {valor: 0, texto: 'No esperar'}],
                    ayuda: 'Esperar: RAPID espera la señal PinzaCerrada al cerrar y al abrir, y para con fallo_pinza si no llega en el máximo de la pestaña Tiempos. No esperar: solo una pausa fija (0,5 s o la pausa configurada) y nunca falla; para una pinza real sin señal de confirmación.'}
            ]},
        {id: 'carga', titulo: 'Carga de la pinza',
            ayuda: 'Masa y centro de gravedad de la pinza respecto a la brida, sin la caja. Al empezar cada tanda RAPID los pone en las dos herramientas (herrPinza y herrBrida): con valores equivocados el robot se mueve peor y el controlador puede parar por sobrecarga.',
            items: [
                {clave: 'pinzaMasa', nombre: 'Masa de la pinza', unidad: 'kg', min: 0.1, max: 5, decimales: 2, protegido: true,
                    advertencia: 'Es la carga que el controlador supone en la brida: tiene que ser la de la pinza real (ficha o pesada).',
                    ayuda: 'Ficha de la pinza o pesada. El GoFa admite hasta 5 kg en total (pinza más caja).'},
                {clave: 'pinzaCdgX', nombre: 'Centro de gravedad X', unidad: 'mm', min: -300, max: 300,
                    ayuda: 'Respecto a la brida, en el eje x de la herramienta.'},
                {clave: 'pinzaCdgY', nombre: 'Centro de gravedad Y', unidad: 'mm', min: -300, max: 300,
                    ayuda: 'Respecto a la brida, en el eje y de la herramienta.'},
                {clave: 'pinzaCdgZ', nombre: 'Centro de gravedad Z', unidad: 'mm', min: -300, max: 600,
                    ayuda: 'Respecto a la brida, a lo largo de la herramienta (hacia donde apunta la pinza). Por defecto, 50.'}
            ]},
        {id: 'tiempos', titulo: 'Tiempos',
            ayuda: 'Segundos. Las pausas dan tiempo a la pinza y a la caja; los máximos paran el programa con un aviso si algo no llega.',
            items: [
                {clave: 'tAntesAgarrar', nombre: 'Pausa antes de agarrar', unidad: 's', min: 0, max: 30,
                    ayuda: 'Desde CAJA EN POSICIÓN hasta empezar el movimiento: que la caja se pare.'},
                {clave: 'tAgarre', nombre: 'Pausa al agarrar', unidad: 's', min: 0, max: 30,
                    ayuda: 'Tras confirmar el cierre de la pinza, antes de subir la caja.'},
                {clave: 'tSuelta', nombre: 'Pausa al soltar', unidad: 's', min: 0, max: 30,
                    ayuda: 'Tras confirmar la apertura, antes de irse.'},
                {clave: 'tMaxPinza', nombre: 'Máximo esperando a la pinza', unidad: 's', min: 0.5, max: 30,
                    ayuda: 'Espera máxima a PinzaCerrada al cerrar y al abrir.'},
                {clave: 'tMaxCaja', nombre: 'Máximo esperando a la caja', unidad: 's', min: 0, max: 600,
                    ayuda: 'Espera máxima a que llegue la caja. 0 = sin límite.'},
                {clave: 'tMaxCamara', nombre: 'Máximo esperando a la cámara', unidad: 's', min: 0, max: 60, solo: 'real', depende: MODO_CAMARA,
                    ayuda: 'Espera máxima a una detección: si no llega, el PC se para.'},
                {clave: 'tiempoConv', nombre: 'Quieto antes de cerrar el EGM', unidad: 's', min: 0.5, max: 20,
                    ayuda: 'Segundos que el robot espera quieto en la salida antes de cerrar el EGM. En modo real no baja de 1,5 (RAPID: tiempoConvReal; la cámara mide con el robot quieto).'}
            ]},
        {id: 'movimiento', titulo: 'Movimiento y seguridad', tomar: 'espera',
            ayuda: 'Límites del movimiento. Cambiar los protegidos pide confirmación.',
            items: [
                {clave: 'velocidad', nombre: 'Velocidad máxima', unidad: 'mm/s', min: 5, max: 100, protegido: true,
                    advertencia: 'Velocidad máxima del TCP que manda el PC. Empieza lento en las primeras pruebas con el robot real; 100 es el tope del puente.',
                    ayuda: 'Más rápido que 100 exige cambiar el puente (config.celda.json).'},
                {clave: 'zMinima', nombre: 'Suelo del TCP', unidad: 'mm', min: 0, max: 1500, protegido: true,
                    advertencia: 'El PC rechaza cualquier punto por debajo de esta altura.',
                    ayuda: '0 = automático: el menor de la altura de la cinta y la de la mesa.'},
                {clave: 'seguroX', nombre: 'Punto de espera X', unidad: 'mm', min: -1500, max: 1500, protegido: true,
                    advertencia: 'Punto de espera donde empieza cada sesión EGM: el robot va allí al empezar la tanda.',
                    ayuda: 'Punto (TCP) sobre la cinta donde empieza cada caja y adonde vuelve el robot.'},
                {clave: 'seguroY', nombre: 'Punto de espera Y', unidad: 'mm', min: -1500, max: 1500, protegido: true,
                    advertencia: 'Punto de espera donde empieza cada sesión EGM: el robot va allí al empezar la tanda.',
                    ayuda: 'y del punto de espera.'},
                {clave: 'seguroZ', nombre: 'Punto de espera Z', unidad: 'mm', min: 0, max: 800, protegido: true,
                    advertencia: 'Punto de espera donde empieza cada sesión EGM: el robot va allí al empezar la tanda.',
                    ayuda: 'z del punto de espera. Debe quedar sobre la caja que llega.'},
                {clave: 'egmMaxPos', nombre: 'Límite del EGM', unidad: 'mm', min: 500, max: 2000, protegido: true,
                    tituloConfirmar: 'Cambiar el límite del EGM',
                    ayuda: 'Distancia máxima al punto de espera. Es lo que más limita cuántas cajas caben en la mesa.'},
                {clave: 'alcanceMax', nombre: 'Alcance máximo', unidad: 'mm', min: 300, max: 2000,
                    ayuda: 'Radio máximo de la pinza desde el eje del robot que el PC deja usar. 790 es para el GoFa de 0,95 m; el del laboratorio llegó a 1000 mm. '
                        + 'Si te pasas, el que para el robot es el controlador de ABB.'}
            ]}
    ]);
    const CAMPOS_PARAMETROS = Object.freeze(PARAMETROS.reduce(function (todos, s) {
        return todos.concat(s.items.filter(function (it) { return (it.tipo || 'num') === 'num'; }));
    }, []));

    // Texto de la confirmacion al cambiar un ajuste protegido.
    function textoConfirmacion(item, valor, antes) {
        if (item.clave === 'egmMaxPos') {
            return {titulo: item.tituloConfirmar, lineas: [
                'El controlador para el EGM (Motors Off) si el robot se aleja más de ' + valor + ' mm del punto de espera.',
                'Con más límite caben más cajas en la mesa, pero hay menos protección. ¿Cambiarlo de ' + antes + ' a ' + valor + ' mm?'
            ]};
        }
        return {titulo: item.tituloConfirmar || ('Cambiar ' + item.nombre.toLowerCase()), lineas: [
            item.advertencia, '¿Cambiarlo de ' + antes + ' a ' + valor + ' ' + (item.unidad || '') + '?'
        ]};
    }

    // ---- Ajustes de puesta en marcha: valores por defecto y fichero CSV ----
    // Los que se reponen, se guardan y se cargan: todo lo de la ventana Parametros (menos lo de solo lectura y la carpeta de fotos, que es
    // texto), la zona de
    // la mesa y la caja de referencia. No entran los de cada tanda (cajas, modo, giro, boton, mensajes).
    const AJUSTES = Object.freeze(PARAMETROS.reduce(function (todos, s) {
        return todos.concat(s.items.filter(function (it) { return it.tipo !== 'lectura' && it.tipo !== 'carpeta'; }).map(function (it) {
            return {clave: it.clave, nombre: it.nombre, unidad: it.unidad || '', tipo: it.tipo || 'num', min: it.min, max: it.max,
                opciones: it.opciones || null, protegido: !!it.protegido, seccion: s.titulo, bool: !!it.bool, decimales: it.decimales || 1};
        }));
    }, []).concat(CAMPOS.map(function (c) {
        return {clave: c.clave, nombre: c.nombre, unidad: c.unidad || 'mm', tipo: 'num', min: c.min, max: c.max, opciones: null, protegido: false,
            seccion: c.grupo === 'zona' ? 'Mesa de depósito' : 'Caja de referencia', bool: false, decimales: 1};
    })));

    // Como se ve el valor de un ajuste en un texto: el de la opcion si es de modo ("Cuerda"), y si no el numero.
    function textoValorAjuste(clave, valor) {
        const a = AJUSTES.filter(function (x) { return x.clave === clave; })[0];
        if (a && a.opciones) {
            const n = typeof valor === 'boolean' ? (valor ? 1 : 0) : valor;
            const o = a.opciones.filter(function (op) { return op.valor === n; })[0];
            if (o) { return o.texto; }
        }
        return String(valor);
    }

    // Valores por defecto de MOD_CajaPinza.mod (clave -> valor); test_flexpendant.py comprueba que son los del modulo.
    function valoresPorDefecto() {
        const e = estadoInicial();
        const v = {};
        AJUSTES.forEach(function (a) { v[a.clave] = e[a.clave]; });
        return v;
    }

    // Que ajustes cambiarian si se pusieran estos valores (clave -> valor) y cuantos ya valen lo mismo.
    function cambiosHacia(e, valores) {
        const cambios = [];
        let iguales = 0;
        AJUSTES.forEach(function (a) {
            if (!Object.prototype.hasOwnProperty.call(valores, a.clave)) { return; }
            if (e[a.clave] === valores[a.clave]) { iguales += 1; return; }
            cambios.push({clave: a.clave, nombre: a.nombre, unidad: a.opciones ? '' : a.unidad, antes: e[a.clave], ahora: valores[a.clave], protegido: a.protegido,
                textoAntes: textoValorAjuste(a.clave, e[a.clave]), textoAhora: textoValorAjuste(a.clave, valores[a.clave])});
        });
        return {cambios: cambios, iguales: iguales};
    }

    // CSV con los ajustes del estado: parametro;valor;unidad;descripcion, uno por linea (punto decimal).
    function aCsv(e) {
        const filas = ['parametro;valor;unidad;descripcion'];
        AJUSTES.forEach(function (a) {
            filas.push([a.clave, a.bool ? (e[a.clave] ? 1 : 0) : e[a.clave], a.unidad, (a.seccion + ': ' + a.nombre).replace(/;/g, ',')].join(';'));
        });
        return filas.join('\r\n') + '\r\n';
    }

    // El texto de ultimos_ajustes.csv, que la app reescribe sola cada vez que cambia un ajuste: los ajustes de ahora con unas lineas de
    // comentario delante (desdeCsv las ignora), para que lo que hay en la carpeta de la app sea lo ultimo que se uso aunque no se guardara.
    function textoUltimosAjustes(e, fecha) {
        const s = e.senalesPinza || {};
        return ['# Ultimos ajustes de la app Celda de cajas, escritos solos al cambiar un ajuste (' + fecha + ').',
            '# Para volver a ellos: Parametros > Cargar de fichero > ultimos_ajustes. Posiciones y alturas en mm, en el sistema Base del robot.',
            '# Senales de la pinza en la app (no cambian lo que usa RAPID): cerrar = ' + (s.cerrar || '') + ', abrir = ' + (s.abrir || '')
                + ', confirmacion = ' + (s.confirmacion || '')].join('\r\n') + '\r\n' + aCsv(e);
    }

    // Lee un CSV de ajustes (el que escribe aCsv, o uno editado a mano: separador ; , o tabulador, coma decimal si el separador no
    // es la coma, cabecera opcional, lineas vacias o con # ignoradas). Devuelve lo que cambiaria y lo que no vale; no toca nada.
    function desdeCsv(texto, e) {
        const lineas = String(texto).replace(/^﻿/, '').split(/\r?\n/);
        const porClave = {};
        AJUSTES.forEach(function (a) { porClave[a.clave] = a; });
        const valores = {};
        const ignorados = [];
        let separador = null;
        let cabecera = true;
        lineas.forEach(function (linea, i) {
            const t = linea.trim();
            if (t === '' || t.charAt(0) === '#') { return; }
            if (separador === null) { separador = t.indexOf(';') >= 0 ? ';' : (t.indexOf('\t') >= 0 ? '\t' : ','); }
            const celdas = t.split(separador);
            const clave = celdas[0].trim();
            if (cabecera && clave.toLowerCase() === 'parametro') { cabecera = false; return; }
            cabecera = false;
            const a = porClave[clave];
            if (!a) { ignorados.push({linea: i + 1, texto: clave, motivo: 'ajuste desconocido'}); return; }
            let bruto = (celdas[1] || '').trim();
            if (separador !== ',') { bruto = bruto.replace(',', '.'); }
            if (!/^-?\d+(\.\d+)?$/.test(bruto)) { ignorados.push({linea: i + 1, texto: clave, motivo: 'valor no numérico'}); return; }
            const factor = Math.pow(10, a.decimales || 1);
            const v = Math.round(Number(bruto) * factor) / factor;
            if (a.tipo === 'modo') {
                if (!a.opciones.some(function (o) { return o.valor === v; })) {
                    ignorados.push({linea: i + 1, texto: clave, motivo: 'modo no válido (' + a.opciones.map(function (o) { return o.valor + ' = ' + o.texto; }).join(', ') + ')'});
                    return;
                }
            } else if ((CON_SENTIDO.indexOf(a.clave) >= 0 ? Math.abs(v) : v) < a.min || (CON_SENTIDO.indexOf(a.clave) >= 0 ? Math.abs(v) : v) > a.max) {
                ignorados.push({linea: i + 1, texto: clave, motivo: 'fuera de margen (' + a.min + ' a ' + a.max + ')'});
                return;
            }
            valores[clave] = a.bool ? v === 1 : v;
        });
        const r = cambiosHacia(e, valores);
        return {reconocidos: Object.keys(valores).length, cambios: r.cambios, iguales: r.iguales, ignorados: ignorados};
    }

    // Nombre de fichero que escribe el usuario (sin .csv): letras, numeros, espacio, guion y guion bajo; hasta 40 caracteres.
    function nombreFicheroValido(texto) {
        const nombre = String(texto === undefined || texto === null ? '' : texto).trim().replace(/\.csv$/i, '').trim();
        if (nombre === '') { return {ok: false, nombre: '', motivo: 'Escribe un nombre para el fichero.'}; }
        if (!/^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$/.test(nombre)) {
            return {ok: false, nombre: nombre, motivo: 'El nombre solo puede llevar letras, números, espacios, guiones y guiones bajos (hasta 40 caracteres, sin tildes ni puntos).'};
        }
        return {ok: true, nombre: nombre, motivo: ''};
    }

    // Senales de E/S que se muestran (rapid/cfg/EIO/EIO.cfg, todas con Access Level All).
    const SENALES = Object.freeze({
        sensor: 'CajaEnRecogida',
        cinta: 'CintaMover',
        pinzaCerrar: 'PinzaCerrar',
        pinzaCerrada: 'PinzaCerrada'
    });

    // Las de la pinza se pueden cambiar en la app (modo tecnico): una pinza real puede llamar distinto a sus senales o tener dos salidas, una
    // para abrir y otra para cerrar (abrir = '' si tiene una sola: PinzaCerrar a 1 cierra y a 0 abre, como hace RAPID).
    const SENALES_PINZA = Object.freeze({cerrar: SENALES.pinzaCerrar, abrir: '', confirmacion: SENALES.pinzaCerrada});

    // Nombre valido de una senal del controlador (el abrir puede quedar vacio).
    function nombreSenalValido(texto, puedeEstarVacio) {
        const n = String(texto === undefined || texto === null ? '' : texto).trim();
        if (n === '') { return {ok: !!puedeEstarVacio, nombre: '', motivo: puedeEstarVacio ? '' : 'Escribe el nombre de la señal.'}; }
        if (!/^[A-Za-z_][A-Za-z0-9_]{0,31}$/.test(n)) {
            return {ok: false, nombre: n, motivo: 'El nombre de una señal lleva letras, números y guiones bajos, sin espacios ni tildes (hasta 32 caracteres).'};
        }
        return {ok: true, nombre: n, motivo: ''};
    }

    // Lo que hay que escribir en las salidas para cerrar o abrir la pinza a mano, en orden. Con una salida: PinzaCerrar a 1 / a 0. Con dos: antes
    // de dar una orden se quita la contraria, y abrir deja cerrar a 0 y abrir a 1.
    function ordenesPinza(cfg, accion) {
        if (accion === 'cerrar') {
            return (cfg.abrir ? [{senal: cfg.abrir, valor: 0}] : []).concat([{senal: cfg.cerrar, valor: 1}]);
        }
        return [{senal: cfg.cerrar, valor: 0}].concat(cfg.abrir ? [{senal: cfg.abrir, valor: 1}] : []);
    }

    // Pasos de una caja, en orden. soloSim: no existen en real (no hay cinta que mover).
    const PASOS = Object.freeze([
        {id: 'mano',     texto: 'Tu siguiente caja',     fases: [FASES.ESPERA_MANO],  soloMano: true},
        {id: 'colocar',  texto: 'Poner la caja',        fases: [FASES.COLOCANDO],    soloSim: true},
        {id: 'cinta',    texto: 'Cinta hasta el sensor', fases: [FASES.CINTA],        soloSim: true},
        {id: 'posicion', texto: 'Caja en posición',      fases: [FASES.ESPERA_CAJA]},
        {id: 'midiendo', texto: 'Midiendo la caja',      fases: [FASES.MIDIENDO]},
        {id: 'egm',      texto: 'EGM: a por la caja',    fases: [FASES.EGM_ABIERTO]},
        {id: 'agarrada', texto: 'Agarrada, a la mesa',   fases: [FASES.AGARRADA]},
        {id: 'soltada',  texto: 'Soltada, salida',       fases: [FASES.SOLTADA]},
        {id: 'cerrando', texto: 'Cerrando el EGM',       fases: [FASES.CERRANDO_EGM]},
        {id: 'vuelta',   texto: 'Vuelta a seguridad',    fases: [FASES.VUELTA]}
    ]);

    // ---- Conversion de lo que devuelve RWS (cadenas en bruto: TRUE, 5, "texto") ----
    function aBool(v) {
        if (typeof v === 'boolean') { return v; }
        if (typeof v === 'number') { return v !== 0; }
        if (typeof v === 'string') { return v.trim().toUpperCase() === 'TRUE'; }
        return false;
    }

    function aNum(v, porDefecto) {
        const n = typeof v === 'number' ? v : parseFloat(String(v));
        return Number.isFinite(n) ? n : (porDefecto === undefined ? NaN : porDefecto);
    }

    function aTexto(v) {
        if (v === null || v === undefined) { return ''; }
        let s = String(v);
        if (s.length >= 2 && s.charAt(0) === '"' && s.charAt(s.length - 1) === '"') { s = s.slice(1, -1); }
        return s;
    }

    function convertir(tipo, v) {
        if (tipo === 'bool') { return aBool(v); }
        if (tipo === 'num') { return aNum(v, 0); }
        if (tipo === 'lista') {   // una lista de RAPID: "[1,2,3]"
            if (Array.isArray(v)) { return v; }
            try { const l = JSON.parse(v); return Array.isArray(l) ? l : []; } catch (err) { return []; }
        }
        return aTexto(v);
    }

    // ---- Estado ----
    function estadoInicial() {
        return {
            rws: false,            // se ha podido leer RAPID
            ejecucion: null,       // 'running' | 'stopped' | null (no se sabe)
            faltan: [],            // PERS que no se han encontrado en RAPID
            usarHmi: true,
            fase: FASES.PARADO,
            cajaNum: 0,
            nCajas: 1,
            modoSimulacion: true,
            indiceFijo: 0,          // 0 = giros al azar
            semilla: 1234,
            confirmar: true,
            pcConectado: false,
            giroCaja: SIN_GIRO,
            giroPc: SIN_GIRO,
            mensaje: '',
            mesaX0: MESA_SIM.mesaX0, mesaY0: MESA_SIM.mesaY0, mesaLargo: MESA_SIM.mesaLargo,
            mesaAncho: MESA_SIM.mesaAncho, mesaZ: MESA_SIM.mesaZ, mesaHueco: MESA_SIM.mesaHueco,
            mesaGiro: MESA_SIM.mesaGiro, mesaJunta: MESA_SIM.mesaJunta,
            egmMaxPos: 1500,
            alcanceMax: 790,
            cajaLargo: CAJA_SIM.cajaLargo, cajaAncho: CAJA_SIM.cajaAncho, cajaAlto: CAJA_SIM.cajaAlto,
            cajasVariables: true,
            mensajes: false,
            caja: '',
            modoTanda: 1, cajasAMano: false,
            manoLargo: 200, manoAncho: 200, manoAlto: 200, manoGiro: 0, manoX: 700,
            cajasPuestas: 0, ocupacion: 0, puestaX: [], puestaY: [], puestaLargo: [], puestaAncho: [], puestaAlto: [], puestaGiro: [],
            irX: 0, irY: 0, irZ: 0, irModo: 0,   // Ir a punto: lo ultimo que se pidio (modo 0 = recta, 1 = articulaciones)
            irOrden: 0,            // 0 nada, 1 pedida, 2 moviendose, 3 llegado, 4 fallo (RAPID)
            irMensaje: '',         // por que fallo
            senales: {sensor: null, cinta: null, pinzaCerrar: null, pinzaCerrada: null, pinzaAbrir: null},
            // Ordenes de pinza vistas por la senal PinzaCerrar (subida = cerrar, bajada = abrir) en la tanda en curso;
            // cambio: cuando cambio por ultima vez PinzaCerrar o PinzaCerrada (ms).
            pinza: {cerrar: 0, abrir: 0, ultima: null, caja: 0, tUltima: 0, cambio: 0},
            perfil: 'operario',    // 'operario' | 'tecnico': lo pone app.js (calcularVista lo usa para lo que solo ve o puede el tecnico)
            // Senales de la pinza: salida que cierra (1) y abre (0), una segunda salida que abre (si la pinza tiene dos) y entrada de confirmacion
            senalesPinza: {cerrar: SENALES_PINZA.cerrar, abrir: SENALES_PINZA.abrir, confirmacion: SENALES_PINZA.confirmacion},
            // Orden de pinza dada a mano desde la app: orden 'cerrar'|'abrir'|null, t0 (ms), tConf (ms en que cambio la confirmacion),
            // fallo (texto si no se pudo escribir) y sinContar (cambios de PinzaCerrar que son de esta orden y no cuentan como de la tanda)
            pruebaPinza: {orden: null, t0: 0, tConf: null, fallo: '', sinContar: 0},
            // Puesta en marcha (ventana Parametros): los valores por defecto de MOD_CajaPinza.mod
            recogidaModo: 0, recogidaX: 700, recogidaY: 0, recogidaTolX: 200, recogidaTolY: 200,
            camaraOffsetX: 0, camaraOffsetY: 0, camaraOffsetGiro: 0, tMaxCamara: 5, zCinta: 220,
            giroPinza: 0, agarreModo: 1, agarrePorcentaje: 50, agarreHundimiento: 30, agarreMinimo: 10, solapeMinimo: 10,
            aperturaPinza: 0, grosorDedo: 0, tcpZ: 147, margenAproximacion: 65, holguraSuelta: 0, confirmarPinza: true,
            pinzaMasa: 0.5, pinzaCdgX: 0, pinzaCdgY: 0, pinzaCdgZ: 50,
            tAntesAgarrar: 0, tAgarre: 0, tSuelta: 0, tMaxPinza: 3, tMaxCaja: 40, tiempoConv: 1,
            velocidad: 100, zMinima: 0, seguroX: 600, seguroY: -6.5, seguroZ: 543,
            // Camara de ensayo: la carpeta de fotos que elige la app, la lista de carpetas que da el PC y lo que el PC dice de la elegida
            camaraCarpeta: '', camaraLista1: '', camaraLista2: '', camaraLista3: '', camaraFotos: 0, camaraEstado: ''
        };
    }

    // Guarda el valor de una senal (clave de SENALES; ahora en ms). Al cambiar PinzaCerrar anota la orden de la pinza:
    // la primera lectura solo fija el valor de partida.
    function ponerSenal(e, clave, valor, ahora) {
        const antes = e.senales[clave];
        e.senales[clave] = valor;
        if (antes === valor) { return e; }
        if (clave === 'pinzaCerrar' || clave === 'pinzaCerrada') { e.pinza.cambio = ahora; }
        if (clave === 'pinzaCerrada') {
            // la confirmacion de una orden dada a mano: la pinza cerrada tras cerrar, abierta tras abrir
            const pr = e.pruebaPinza;
            if (pr.orden !== null && pr.tConf === null && valor === (pr.orden === 'cerrar')) { pr.tConf = ahora; }
        }
        if (clave === 'pinzaCerrar' && antes !== null && antes !== undefined) {
            if (e.pruebaPinza.sinContar > 0) {   // la orden la dio la app a mano: no es de la tanda
                e.pruebaPinza.sinContar -= 1;
                return e;
            }
            const orden = valor ? 'cerrar' : 'abrir';
            e.pinza[orden] += 1;
            e.pinza.ultima = orden;
            e.pinza.caja = Math.min(e.cajaNum + 1, Math.max(e.nCajas, 1));
            e.pinza.tUltima = ahora;
        }
        return e;
    }

    // Empieza una orden de pinza a mano (cerrar | abrir): la prueba queda a la espera de la confirmacion. Si la confirmacion ya vale lo esperado,
    // cuenta como confirmada al instante. app.js escribe las senales de ordenesPinza.
    function empezarPruebaPinza(e, accion, ahora) {
        const esperada = accion === 'cerrar';
        const cambiara = e.senales.pinzaCerrar !== null && e.senales.pinzaCerrar !== undefined && e.senales.pinzaCerrar !== esperada;
        e.pruebaPinza = {orden: accion, t0: ahora, tConf: e.senales.pinzaCerrada === esperada ? ahora : null, fallo: '', sinContar: cambiara ? 1 : 0};
        return e;
    }

    function segundosTexto(ms) { return (Math.max(0, ms) / 1000).toFixed(1).replace('.', ','); }

    function haceTexto(ms) {
        const s = Math.max(0, Math.round(ms / 1000));
        if (s < 2) { return 'ahora mismo'; }
        return s < 60 ? 'hace ' + s + ' s' : 'hace ' + Math.floor(s / 60) + ' min';
    }

    // Carpetas de fotos que ofrece el PC: los nombres que dejo en camaraLista1..3, separados por ';'.
    function carpetasDe(e) {
        return [e.camaraLista1, e.camaraLista2, e.camaraLista3].join(';').split(';')
            .map(function (n) { return n.trim(); }).filter(function (n) { return n !== ''; });
    }

    // Opciones de la carpeta de fotos: la camara de la celda ('') y las carpetas de la lista (la elegida, aunque ya no este en la lista).
    function opcionesCarpeta(e) {
        const nombres = carpetasDe(e);
        const opciones = [{valor: '', texto: 'La del PC'}].concat(nombres.map(function (n) { return {valor: n, texto: n}; }));
        if (e.camaraCarpeta !== '' && nombres.indexOf(e.camaraCarpeta) < 0) {
            opciones.push({valor: e.camaraCarpeta, texto: e.camaraCarpeta + ' (no está en la lista)'});
        }
        return opciones;
    }

    // La ventana Parametros: cada ajuste con su valor, si se puede cambiar ahora y por que no.
    function vistaParametros(e, editable) {
        const sim = e.modoSimulacion;
        return {
            editable: editable,
            secciones: PARAMETROS.map(function (s) {
                return {id: s.id, titulo: s.titulo, ayuda: s.ayuda, items: s.items.map(function (it) {
                    let nota = '';
                    let aplica = true;
                    if (it.solo === 'real' && sim) { nota = 'Solo en Real: en simulación el punto lo da el sensor de la cinta.'; aplica = false; }
                    else if (it.depende && !cumpleDepende(e, it.depende)) { nota = 'Solo con ' + it.depende.texto + '.'; aplica = false; }
                    else if (it.notaSim && sim) { nota = it.notaSim; }
                    const tipo = it.tipo || 'num';
                    const opciones = tipo === 'carpeta' ? opcionesCarpeta(e) : (it.opciones || null);
                    if (tipo === 'carpeta' && opciones.length === 1 && nota === '') {
                        nota = 'El PC aún no ha dado la lista de carpetas: ¿está en marcha, en Real y con camara.raiz_carpetas en su configuración?';
                    }
                    const valor = it.bool ? (e[it.clave] ? 1 : 0) : e[it.clave];
                    return {clave: it.clave, tipo: tipo, nombre: it.nombreSegun ? it.nombreSegun(e) : it.nombre, unidad: it.unidad || '', valor: valor,
                        min: it.min, max: it.max, decimales: it.decimales || 1, bool: !!it.bool,
                        opciones: opciones, texto: it.texto ? it.texto(e) : null, ayuda: it.ayudaSegun ? it.ayudaSegun(e) : it.ayuda,
                        protegido: !!it.protegido, nota: nota, activo: tipo !== 'lectura' && editable && aplica};
                })};
            })
        };
    }

    // Lo que muestra la tarjeta Pinza: el estado segun las dos senales (orden PinzaCerrar y confirmacion PinzaCerrada),
    // y cuantas ordenes se han visto en la tanda.
    function vistaPinza(e, ahora, editable) {
        const orden = e.senales.pinzaCerrar;
        const conf = e.senales.pinzaCerrada;
        const p = e.pinza;
        let estado, titulo, tono, detalle;
        if (orden === null || orden === undefined || conf === null || conf === undefined) {
            estado = 'sin-lectura'; titulo = 'SIN LECTURA'; tono = 'parado';
            detalle = 'No leo PinzaCerrar o PinzaCerrada. Comprueba que tienen Access Level = All en el EIO.cfg.';
        } else if (orden && conf) {
            estado = 'cerrada'; titulo = 'CERRADA'; tono = 'ok';
            detalle = 'Orden de cerrar enviada y confirmada por PinzaCerrada.';
        } else if (!orden && !conf) {
            estado = 'abierta'; titulo = 'ABIERTA'; tono = 'neutro';
            detalle = 'Sin orden de cerrar.';
        } else {
            const colgada = ahora - p.cambio > Math.max(e.tMaxPinza, 0.5) * 1000;   // RAPID espera tMaxPinza s
            estado = orden ? 'cerrando' : 'abriendo';
            titulo = colgada ? 'SIN CONFIRMACIÓN' : (orden ? 'CERRANDO…' : 'ABRIENDO…');
            tono = colgada ? 'error' : 'espera';
            detalle = orden ? 'Orden de cerrar enviada; falta que PinzaCerrada suba.' : 'Orden de abrir enviada; falta que PinzaCerrada baje.';
            if (colgada) { detalle += ' RAPID espera ' + Math.max(e.tMaxPinza, 0.5) + ' s y para con fallo_pinza.'; }
        }
        let resumen = 'Órdenes de esta tanda: cerrar ' + p.cerrar + ' · abrir ' + p.abrir;
        if (p.ultima) { resumen += ' · última: ' + p.ultima + ' (caja ' + p.caja + ') ' + haceTexto(ahora - p.tUltima); }
        // La orden a mano (botones Cerrar y Abrir, solo tecnico): cuanto tardo la confirmacion
        const pr = e.pruebaPinza;
        const nombres = e.senalesPinza;
        let prueba = {texto: '', tono: 'neutro'};
        if (pr.fallo) {
            prueba = {texto: pr.fallo, tono: 'error'};
        } else if (pr.orden !== null) {
            const que = pr.orden === 'cerrar' ? 'cerrar' : 'abrir';
            const max = Math.max(e.tMaxPinza, 0.5);
            if (pr.tConf !== null) {
                prueba = {texto: pr.tConf <= pr.t0 ? 'Orden de ' + que + ' enviada: ' + nombres.confirmacion + ' ya estaba así.'
                    : 'Confirmada en ' + segundosTexto(pr.tConf - pr.t0) + ' s.', tono: 'ok'};
            } else if (!e.confirmarPinza) {
                prueba = {texto: 'Orden de ' + que + ' enviada. No espero la confirmación (confirmarPinza = FALSE).', tono: 'neutro'};
            } else if (ahora - pr.t0 > max * 1000) {
                prueba = {texto: 'SIN CONFIRMACIÓN: pasaron ' + segundosTexto(max * 1000) + ' s y ' + nombres.confirmacion + ' no ha cambiado.', tono: 'error'};
            } else {
                prueba = {texto: 'Orden de ' + que + ' enviada; esperando la confirmación… ' + segundosTexto(ahora - pr.t0) + ' s', tono: 'espera'};
            }
        }
        const tecnico = e.perfil === 'tecnico';
        const motivo = editable ? '' : (!e.rws ? 'Sin conexión con RAPID.' : (e.fase === FASES.ERROR ? 'Bloqueado hasta reiniciar el programa.' : 'Bloqueado mientras la tanda está en marcha.'));
        return {estado: estado, titulo: titulo, tono: tono, detalle: detalle, resumen: resumen,
            orden: orden === undefined ? null : orden, confirmacion: conf === undefined ? null : conf,
            prueba: prueba, nombres: {cerrar: nombres.cerrar, abrir: nombres.abrir, confirmacion: nombres.confirmacion},
            botones: {visible: tecnico, cerrar: {habilitado: tecnico && !!editable, motivo: motivo},
                abrir: {habilitado: tecnico && !!editable, motivo: motivo}},
            abrirSenal: e.senales.pinzaAbrir === undefined ? null : e.senales.pinzaAbrir,
            esperando: pr.orden !== null && pr.tConf === null && !pr.fallo && e.confirmarPinza && ahora - pr.t0 <= Math.max(e.tMaxPinza, 0.5) * 1000};
    }

    // Guarda en el estado el valor de una PERS de RAPID (nombre de RAPID, valor en bruto).
    function aplicarVariable(estado, nombreRapid, valor) {
        const def = VARIABLES[nombreRapid];
        if (!def || def.lee === false) { return estado; }
        const nuevo = convertir(def.tipo, valor);
        if (def.clave === 'fase' && nuevo === FASES.ESPERA_INICIAR && estado.fase !== FASES.ESPERA_INICIAR) {
            // tanda nueva: las ordenes de pinza se cuentan desde cero (cambio se conserva)
            Object.assign(estado.pinza, {cerrar: 0, abrir: 0, ultima: null, caja: 0, tUltima: 0});
        }
        estado[def.clave] = nuevo;
        return estado;
    }

    function normalizarEjecucion(v) {
        if (v === 'running' || v === 'stopped') { return v; }
        if (v && typeof v === 'object' && (v.state === 'running' || v.state === 'stopped')) { return v.state; }
        return null;
    }

    // ---- Giros: la misma cuenta que MOD_CajaPinza.mod ----
    // semilla := (semilla * 1021 + 11) MOD 8192;  k := ((semilla DIV 16) MOD 12) + 1  (o indiceFijo)
    function giroDeIndice(k) { return GIRO_MIN + (k - 1) * GIRO_PASO; }

    function siguienteSemilla(s) { return (s * 1021 + 11) % SEMILLA_MOD; }

    function semillaValida(s) { return Number.isInteger(s) && s >= 0 && s < SEMILLA_MOD; }

    function indicesGiro(nCajas, semilla, indiceFijo) {
        const salida = [];
        let s = semilla;
        for (let i = 1; i <= nCajas; i++) {
            s = siguienteSemilla(s);
            if (indiceFijo >= 1 && indiceFijo <= N_GIROS) {
                salida.push(indiceFijo);
            } else {
                salida.push((Math.floor(s / 16) % N_GIROS) + 1);
            }
        }
        return salida;
    }

    function secuenciaGiros(nCajas, semilla, indiceFijo) {
        return indicesGiro(nCajas, semilla, indiceFijo).map(giroDeIndice);
    }

    function nuevaSemilla(aleatorio) {
        const r = typeof aleatorio === 'function' ? aleatorio() : Math.random();
        return Math.min(SEMILLA_MOD - 1, Math.max(0, Math.floor(r * SEMILLA_MOD)));
    }

    // Ajustes que se ponen por defecto al cambiar de modo (nombre de la PERS de RAPID -> valor). Despues se
    // pueden cambiar a mano. Simulacion: giros al azar y cajas de tamaños distintos. Real: esperar el boton
    // CAJA EN POSICION en cada caja. Pulsar el modo que ya esta activo no toca nada.
    function ajustesDeModo(simulacion) {
        return simulacion ? {indiceFijo: 0, cajasVariables: true} : {hmiConfirmar: true};
    }

    function limitarCajas(n) {
        const v = Math.round(aNum(n, 1));
        return Math.max(1, Math.min(MAX_CAJAS, v));
    }

    function textoGiro(g) {
        if (g === null || g === undefined || !Number.isFinite(g)) { return '—'; }
        const r = Math.round(g * 10) / 10;
        return (r < 0 ? '−' : '') + Math.abs(r) + '°';
    }

    // Esquinas (x, y en pantalla) de una caja cuadrada de semilado `medio` girada `giro` grados
    // (antihorario visto desde arriba, x a la derecha e y hacia arriba, como la base del robot).
    function puntosCaja(giro, medio, cx, cy) {
        const a = giro * Math.PI / 180;
        const c = Math.cos(a);
        const s = Math.sin(a);
        const redondo = function (x) { return Math.round(x * 100) / 100; };
        return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(function (p) {
            const x = (p[0] * c - p[1] * s) * medio;
            const y = (p[0] * s + p[1] * c) * medio;
            return [redondo(cx + x), redondo(cy - y)];
        });
    }

    // ---- Mesa de deposito: el mismo reparto y los mismos limites que el PC (celda/planificacion.py) ----
    const PASO_BUSQUEDA = 10;   // PASO_BUSQUEDA_MM del PC

    // La mesa se da por la esquina que se mide (mesaX0, mesaY0) y sigue hacia donde diga el signo del largo y del ancho. Devuelve la
    // esquina de x e y menores (con giro 0), desde la que se cuenta (u, v), como Mesa.desde_esquina del PC.
    function origenMesa(e) {
        const g = (e.mesaGiro || 0) * Math.PI / 180;
        const c = Math.cos(g), s = Math.sin(g);
        const du = Math.max(-e.mesaLargo, 0);
        const dv = Math.max(-e.mesaAncho, 0);
        return {x: e.mesaX0 - du * c + dv * s, y: e.mesaY0 - du * s - dv * c};
    }

    function mesaDeEstado(e) {
        const o = origenMesa(e);
        return {esquina: {x: e.mesaX0, y: e.mesaY0}, x0: o.x, y0: o.y, largo: Math.abs(e.mesaLargo), ancho: Math.abs(e.mesaAncho), z: e.mesaZ, hueco: e.mesaHueco};
    }

    function cajaDeReferencia(e) {
        return {largo: e.cajaLargo, ancho: e.cajaAncho, alto: e.cajaAlto};
    }

    // Puntos del TCP de un destino: entrada, sobre el hueco, deposito y salida (_poses_destino del PC).
    // Ajustes del PC que cambian la geometria (los de la ventana Parametros). Lo que no venga en lim vale lo de PC y la
    // altura de agarre por defecto (el centro de la caja, sin comprobaciones).
    const AGARRE_POR_DEFECTO = Object.freeze({modo: 0, porcentaje: 50, hundimiento: 30, minimo: 10, solape: 10, apertura: 0});

    function limitesDeEstado(e) {
        return {
            egmMaxPos: e.egmMaxPos, alcanceMax: e.alcanceMax,
            inicio: [e.seguroX, e.seguroY, e.seguroZ], zCinta: e.zCinta, margen: e.margenAproximacion, tcp: e.tcpZ, zMinima: e.zMinima,
            holgura: e.holguraSuelta,
            agarre: {modo: e.agarreModo, porcentaje: e.agarrePorcentaje, hundimiento: e.agarreHundimiento, minimo: e.agarreMinimo,
                solape: e.solapeMinimo, apertura: e.aperturaPinza}
        };
    }

    // Lo que hara la pinza con una caja de esa altura: donde la coge, o por que no puede. El techo es el del puente (la brida
    // no sube de BRIDA_Z_MAX, LIMITE_Z_MM del PC): para llevar la caja sube su alto mas el margen sobre la cinta y la mesa.
    const BRIDA_Z_MAX = 950;

    function alturaDeLaCaja(caja, e, lim) {
        const agarre = alturaAgarre(caja, lim);
        if (agarre.error) { return {texto: 'La pinza no puede cogerla: ' + agarre.error + '.', mala: true}; }
        const max = Math.floor(BRIDA_Z_MAX - e.tcpZ - e.margenAproximacion - Math.max(e.zCinta, e.mesaZ));
        if (caja.alto > max) {
            return {texto: 'Demasiado alta: con esta cinta y esta mesa el robot lleva cajas de ' + max + ' mm de alto como mucho.', mala: true};
        }
        return {texto: 'Con ' + caja.alto + ' mm de alto, la pinza la cogerá a ' + Math.round(agarre.h) + ' mm de su base (z = '
            + Math.round(e.zCinta + agarre.h) + ' mm).', mala: false};
    }

    // altura_agarre del PC: altura h del punto de agarre sobre la base de la caja. {h} o {error: texto}.
    function alturaAgarre(caja, lim) {
        const a = (lim && lim.agarre) || AGARRE_POR_DEFECTO;
        if (a.modo === 2) {
            // Cuerda en el centro de la tapa (altura_agarre del PC): la altura de la cuerda esta en `hundimiento`, sobre la tapa; ni el solape
            // con la pared ni la apertura cuentan, y h puede quedar por encima de la tapa.
            const hc = caja.alto + a.hundimiento;
            if (hc < a.minimo) {
                return {error: 'la cuerda queda a ' + hc + ' mm de la base y los dedos necesitan al menos ' + a.minimo + ' mm (agarreMinimo) para no tocar la cinta o la mesa'};
            }
            return {h: hc};
        }
        if (caja.alto < a.solape) {
            return {error: 'la caja mide ' + caja.alto + ' mm de alto y el dedo necesita tocar al menos ' + a.solape + ' mm de pared'};
        }
        if (a.apertura > 0 && caja.ancho > a.apertura) {
            return {error: 'el lado que agarra la pinza mide ' + caja.ancho + ' mm y la pinza abre ' + a.apertura + ' mm'};
        }
        let h = a.modo === 1 ? caja.alto - a.hundimiento : caja.alto * a.porcentaje / 100;
        h = Math.max(h, a.minimo);
        if (h > caja.alto) {
            return {error: 'el agarre más bajo posible (' + a.minimo + ' mm) queda por encima de la tapa de la caja (' + caja.alto + ' mm)'};
        }
        return {h: h};
    }

    function puntosDestino(caja, d, lim) {
        const l = lim || {};
        const zCinta = l.zCinta !== undefined ? l.zCinta : PC.zCinta;
        const margen = l.margen !== undefined ? l.margen : PC.margen;
        const ag = alturaAgarre(caja, l);
        const h = ag.error === undefined ? ag.h : caja.alto / 2;   // sin agarre posible, solo para el dibujo
        const zDeposito = d.zMesa + h + (l.holgura || 0);           // holgura: la caja se suelta unos mm por encima de la mesa
        const zViaje = Math.max(zCinta + Math.max(caja.alto, h) + margen, zDeposito + margen);   // con cuerda, h puede pasar de la tapa
        const zSalida = Math.min(Math.max(PC.zSeguro, d.zMesa + Math.max(caja.alto, d.altoLibre) + margen),
            Math.max(zViaje, zSinSingularidad(d.x, d.y, l.tcp !== undefined ? l.tcp : PC.tcp)));
        return [{x: d.xEntrada, y: d.y, z: zViaje}, {x: d.x, y: d.y, z: zViaje}, {x: d.x, y: d.y, z: zDeposito}, {x: d.x, y: d.y, z: zSalida}];
    }

    // validar_puntos del PC: espacio del puente (en la brida), ventana por eje, limite del EGM y alcance.
    // z_sin_singularidad del PC (CODO_*): la z mas alta del TCP sobre (x, y) sin que el brazo quede casi estirado.
    const CODO = Object.freeze({z: 265, dentro: 80, arriba: 101, max: 900});

    function zSinSingularidad(x, y, tcp) {
        const muneca = Math.hypot(x, y) - CODO.dentro;
        return CODO.z + Math.sqrt(Math.max(CODO.max * CODO.max - muneca * muneca, 0)) - CODO.arriba - tcp;
    }

    function puntoPermitido(p, lim) {
        const inicio = lim.inicio || PC.inicio;
        const x0 = inicio[0];
        const y0 = inicio[1];
        const z0 = inicio[2];
        const brida = p.z + (lim.tcp !== undefined ? lim.tcp : PC.tcp);
        // suelo del TCP: el menor de la cinta y la mesa, o zMinima si es mayor (solo si se conoce la mesa: lim.zMesa)
        if (lim.zMesa !== undefined) {
            const suelo = Math.max(lim.zMinima || 0, Math.min(lim.zCinta !== undefined ? lim.zCinta : PC.zCinta, lim.zMesa));
            if (p.z < suelo - 1e-6) { return false; }
        }
        if (p.x < PC.puente.x[0] || p.x > PC.puente.x[1] || p.y < PC.puente.y[0] || p.y > PC.puente.y[1]
                || brida < PC.puente.z[0] || brida > PC.puente.z[1]) { return false; }
        if (p.z > zSinSingularidad(p.x, p.y, brida - p.z) + 1e-6) { return false; }   // con el brazo casi estirado el EGM para
        const semiancho = lim.egmMaxPos - 100;
        if (Math.abs(p.x - x0) > semiancho || Math.abs(p.y - y0) > semiancho || Math.abs(p.z - z0) > semiancho) { return false; }
        if (Math.sqrt(Math.pow(p.x - x0, 2) + Math.pow(p.y - y0, 2) + Math.pow(p.z - z0, 2)) > lim.egmMaxPos - 1) { return false; }
        return Math.sqrt(p.x * p.x + p.y * p.y) <= lim.alcanceMax;
    }

    function alcanzable(caja, d, lim) {
        const limite = Object.assign({}, lim, {zMesa: d.zMesa});
        return puntosDestino(caja, d, lim).every(function (p) { return puntoPermitido(p, limite); });
    }

    function nuevoReparto(mesa) {
        return {mesa: mesa, filaY: mesa.y0 + mesa.hueco, fondo: 0, cursor: mesa.x0 + mesa.hueco, altoMax: 0, colocadas: 0};
    }

    // Reparto.colocar del PC: cajas en filas a lo largo de x, de x menor a mayor, la fila siguiente pegada a la
    // anterior; los sitios que el robot no alcanza se saltan. Devuelve el destino o null (el reparto no cambia).
    function colocar(rep, caja, lim) {
        const m = rep.mesa;
        const xBorde = m.x0 + m.largo - m.hueco;
        const yBorde = m.y0 + m.ancho - m.hueco;
        const entrada = m.x0 + m.largo + caja.largo / 2 + m.hueco;
        const altoLibre = Math.max(rep.altoMax, caja.alto);
        let filaY = rep.filaY;
        let fondo = rep.fondo;
        let cursor = rep.cursor;
        while (filaY + caja.ancho <= yBorde + 1e-6) {
            let x = cursor;
            while (x + caja.largo <= xBorde + 1e-6) {
                const xc = x + caja.largo / 2;
                const d = {x: xc, y: filaY + caja.ancho / 2, zMesa: m.z, xEntrada: Math.max(entrada, xc), altoLibre: altoLibre};
                if (alcanzable(caja, d, lim)) {
                    rep.filaY = filaY;
                    rep.fondo = Math.max(fondo, caja.ancho);
                    rep.cursor = x + caja.largo + m.hueco;
                    rep.altoMax = altoLibre;
                    rep.colocadas += 1;
                    return d;
                }
                x += PASO_BUSQUEDA;
            }
            if (fondo > 0) { filaY += fondo + m.hueco; fondo = 0; } else { filaY += PASO_BUSQUEDA; }
            cursor = m.x0 + m.hueco;
        }
        return null;
    }

    // Reparte una lista de cajas; se para en la primera que no cabe. {destinos, sinSitio: indice | null}
    function repartir(mesa, cajas, lim) {
        const rep = nuevoReparto(mesa);
        const destinos = [];
        for (let i = 0; i < cajas.length; i++) {
            const d = colocar(rep, cajas[i], lim);
            if (d === null) { return {destinos: destinos, sinSitio: i}; }
            destinos.push(d);
        }
        return {destinos: destinos, sinSitio: null};
    }

    // Cuantas cajas iguales a la de referencia caben (hasta MAX_CAJAS) y donde van.
    const memoria = {clave: null, valor: null};

    function estimarMesa(mesa, caja, lim) {
        const clave = JSON.stringify([mesa, caja, lim]);
        if (memoria.clave === clave) { return memoria.valor; }
        const r = repartir(mesa, new Array(MAX_CAJAS).fill(caja), lim);
        // zona a la que el robot no llega con una caja de referencia (celdas de 40 mm, en tiras por fila)
        const paso = 40;
        const tiras = [];
        for (let y = mesa.y0; y < mesa.y0 + mesa.ancho; y += paso) {
            let inicio = null;
            for (let x = mesa.x0; x <= mesa.x0 + mesa.largo + 1e-6; x += paso) {
                const dentro = x < mesa.x0 + mesa.largo - 1e-6;
                const xc = Math.min(x + paso / 2, mesa.x0 + mesa.largo);
                const d = {x: xc, y: Math.min(y + paso / 2, mesa.y0 + mesa.ancho), zMesa: mesa.z,
                    xEntrada: Math.max(mesa.x0 + mesa.largo + caja.largo / 2 + mesa.hueco, xc), altoLibre: caja.alto};
                const mal = dentro && !alcanzable(caja, d, lim);
                if (mal && inicio === null) { inicio = x; }
                if (!mal && inicio !== null) { tiras.push({x: inicio, y: y, w: x - inicio, h: Math.min(paso, mesa.y0 + mesa.ancho - y)}); inicio = null; }
            }
        }
        memoria.clave = clave;
        memoria.valor = {capacidad: r.destinos.length, destinos: r.destinos, inalcanzable: tiras};
        return memoria.valor;
    }

    function limitarCampoMesa(clave, valor) {
        const c = CAMPOS.concat(CAMPOS_PARAMETROS).filter(function (k) { return k.clave === clave; })[0];
        const factor = Math.pow(10, c && c.decimales ? c.decimales : 1);
        let v = Math.round(aNum(valor, 0) * factor) / factor;
        const signo = CON_SENTIDO.indexOf(clave) >= 0 && v < 0 ? -1 : 1;   // en largo y ancho el signo es el sentido
        v = v * signo;
        return c ? signo * Math.max(c.min, Math.min(c.max, v)) : v;
    }

    // Lo que se escribe en un campo de la mesa. En largo y ancho, un numero sin signo conserva el sentido que ya tenian.
    function valorConSentido(clave, texto, actual) {
        const v = limitarCampoMesa(clave, texto);
        return CON_SENTIDO.indexOf(clave) >= 0 && actual < 0 && !/^\s*[+-]/.test(String(texto)) ? -v : v;
    }

    // Dibujo de la mesa vista desde arriba: x a la derecha e y hacia arriba, con la base del robot de referencia.
    function geometriaMesa(mesa, destinos, caja, inalcanzable, ancho, alto) {
        const minX = Math.min(mesa.x0, -120);
        const maxX = Math.max(mesa.x0 + mesa.largo, 160);
        const minY = Math.min(mesa.y0, -120);
        const maxY = Math.max(mesa.y0 + mesa.ancho, 160);
        const margen = 14;
        const k = Math.min((ancho - 2 * margen) / (maxX - minX), (alto - 2 * margen) / (maxY - minY));
        const px = function (x) { return Math.round((margen + (x - minX) * k) * 10) / 10; };
        const py = function (y) { return Math.round((alto - margen - (y - minY) * k) * 10) / 10; };
        const r = function (v) { return Math.round(v * 10) / 10; };
        return {
            ancho: ancho, alto: alto,
            zona: {x: px(mesa.x0), y: py(mesa.y0 + mesa.ancho), w: r(mesa.largo * k), h: r(mesa.ancho * k)},
            base: {x: px(0), y: py(0)},
            esquina: {x: px((mesa.esquina || {x: mesa.x0}).x), y: py((mesa.esquina || {y: mesa.y0}).y)},
            huecos: destinos.map(function (d) {
                const dx = d.dx || caja.largo;   // cada caja con su medida si se sabe
                const dy = d.dy || caja.ancho;
                return {x: px(d.x - dx / 2), y: py(d.y + dy / 2), w: r(dx * k), h: r(dy * k),
                    cx: px(d.x), cy: py(d.y)};
            }),
            inalcanzable: inalcanzable.map(function (t) { return {x: px(t.x), y: py(t.y + t.h), w: r(t.w * k), h: r(t.h * k)}; })
        };
    }

    // ---- Tomar la posicion del robot (modo tecnico, con RAPID parado): app.js lee por RWS el robtarget de la brida (tool0, en la base) y aqui se
    // pasa al TCP de la pinza y se propone para los campos de cada grupo ----
    const TOMAR_POSICION = Object.freeze({
        recogida: {boton: 'Recogida X, Y y altura de la cinta', destino: 'la recogida (Recogida X, Recogida Y y altura de la cinta)',
            campos: [{eje: 'x', clave: 'recogidaX'}, {eje: 'y', clave: 'recogidaY'}, {eje: 'z', clave: 'zCinta'}]},
        mesa: {boton: 'esquina y altura de la mesa', destino: 'la esquina de la mesa (esquina X, esquina Y y altura de la mesa)',
            campos: [{eje: 'x', clave: 'mesaX0'}, {eje: 'y', clave: 'mesaY0'}, {eje: 'z', clave: 'mesaZ'}]},
        espera: {boton: 'punto de espera X, Y y Z', destino: 'el punto de espera (X, Y y Z)',
            campos: [{eje: 'x', clave: 'seguroX'}, {eje: 'y', clave: 'seguroY'}, {eje: 'z', clave: 'seguroZ'}]}
    });

    // Punto de la herramienta herrPinza (a tcpZ mm de la brida, sobre el eje z de la herramienta) a partir del robtarget de la brida (tool0) en la
    // base: x, y, z, y el cuaternion q1..q4 (q1 = w). Da la misma posicion que pedir el robtarget con herrPinza, pero no depende de que RAPID ya
    // haya puesto el tcpZ de la app en herrPinza (lo hace al empezar cada tanda). null si falta algun dato.
    function tcpDeRobtarget(rt, tcpZ) {
        if (!rt) { return null; }
        const v = ['x', 'y', 'z', 'q1', 'q2', 'q3', 'q4'].map(function (k) { return aNum(rt[k], NaN); });
        if (!v.every(Number.isFinite)) { return null; }
        const norma = Math.sqrt(v[3] * v[3] + v[4] * v[4] + v[5] * v[5] + v[6] * v[6]);
        if (norma < 1e-6) { return null; }
        const w = v[3] / norma;
        const a = v[4] / norma;
        const b = v[5] / norma;
        const c = v[6] / norma;
        const ez = [2 * (a * c + w * b), 2 * (b * c - w * a), 1 - 2 * (a * a + b * b)];   // eje z de la herramienta en la base
        return {x: v[0] + tcpZ * ez[0], y: v[1] + tcpZ * ez[1], z: v[2] + tcpZ * ez[2], haciaAbajo: ez[2] < -0.9};
    }

    const MECHUNIT = 'ROB_1';

    // La posicion de la brida (tool0) respecto a la base, que da RWS (probado en el controlador virtual de RobotStudio).
    function urlRobtarget() {
        return '/rw/motionsystem/mechunits/' + MECHUNIT + '/robtarget?tool=tool0&wobj=wobj0&coordinate=Base';
    }

    function mm1(valor) { return (Math.round(valor * 10) / 10).toString().replace('.', ','); }

    // Que se escribiria en los campos de un grupo (recogida | mesa | espera) con la posicion leida. Un valor fuera de los margenes del campo no se
    // escribe (suele ser una lectura mala): {ok, tcp, cambios, fuera, destino, texto, aviso}.
    function propuestaPosicion(e, grupo, rt) {
        const g = TOMAR_POSICION[grupo];
        if (!g) { return {ok: false, motivo: 'Grupo desconocido.', cambios: [], fuera: []}; }
        return proponerCampos(e, g, rt);
    }

    // Los ajustes que se pueden rellenar con la posicion del robot de uno en uno (boton «Usar X/Y/Z del robot» junto a cada campo): cada uno toma un
    // eje del TCP de la pinza en la base. Son los que se miden con la propia pinza (donde esta la caja, la mesa y el punto de espera).
    const TOMAR_CAMPO = Object.freeze({
        recogidaX: 'x', recogidaY: 'y', zCinta: 'z',
        mesaX0: 'x', mesaY0: 'y', mesaZ: 'z',
        seguroX: 'x', seguroY: 'y', seguroZ: 'z'
    });

    function propuestaCampo(e, clave, rt) {
        const eje = TOMAR_CAMPO[clave];
        if (!eje) { return {ok: false, motivo: 'Este ajuste no se toma de la posición del robot.', cambios: [], fuera: []}; }
        const campo = CAMPOS.concat(CAMPOS_PARAMETROS).filter(function (k) { return k.clave === clave; })[0];
        return proponerCampos(e, {destino: 'el ajuste «' + campo.nombre + '»', campos: [{eje: eje, clave: clave}]}, rt);
    }

    function proponerCampos(e, g, rt) {
        const tcp = tcpDeRobtarget(rt, e.tcpZ);
        if (tcp === null) { return {ok: false, motivo: 'RWS no ha dado la posición del robot.', cambios: [], fuera: []}; }
        const campos = CAMPOS.concat(CAMPOS_PARAMETROS);
        const cambios = [];
        const fuera = [];
        g.campos.forEach(function (c) {
            const campo = campos.filter(function (k) { return k.clave === c.clave; })[0];
            const valor = Math.round(tcp[c.eje] * 10) / 10;
            if (valor < campo.min || valor > campo.max) {
                fuera.push({clave: c.clave, nombre: campo.nombre, valor: valor, min: campo.min, max: campo.max});
            } else {
                cambios.push({clave: c.clave, nombre: campo.nombre, unidad: 'mm', antes: e[c.clave], ahora: valor, protegido: !!campo.protegido,
                    textoAntes: String(e[c.clave]), textoAhora: String(valor)});
            }
        });
        return {ok: fuera.length === 0, motivo: '', tcp: tcp, cambios: cambios, fuera: fuera, destino: g.destino,
            texto: 'x = ' + mm1(tcp.x) + ' · y = ' + mm1(tcp.y) + ' · z = ' + mm1(tcp.z) + ' mm',
            aviso: tcp.haciaAbajo ? '' : 'La pinza no apunta hacia abajo: el PC supone que sí.'};
    }

    // ---- Valores de la visita al laboratorio: los cinco ajustes con los que se sale, y nada mas ----
    const VALORES_VISITA = Object.freeze([
        {clave: 'modoSimulacion', valor: false, nombre: 'Modo', unidad: '', protegido: false},
        {clave: 'nCajas', valor: 1, nombre: 'Cajas de la tanda', unidad: '', protegido: false},
        {clave: 'velocidad', valor: 30, nombre: 'Velocidad máxima', unidad: 'mm/s', protegido: true},
        {clave: 'recogidaModo', valor: 1, nombre: 'Posición de la caja', unidad: '', protegido: false},
        {clave: 'holguraSuelta', valor: 10, nombre: 'Holgura al soltar', unidad: 'mm', protegido: false}
    ]);

    function textoVisita(clave, valor) {
        return clave === 'modoSimulacion' ? (valor ? 'Simulación' : 'Real') : textoValorAjuste(clave, valor);
    }

    // Lo que cambiaria el boton con el estado actual y cuantos ya valen eso.
    function cambiosVisita(e) {
        const cambios = [];
        let iguales = 0;
        VALORES_VISITA.forEach(function (v) {
            if (e[v.clave] === v.valor) { iguales += 1; return; }
            cambios.push({clave: v.clave, nombre: v.nombre, unidad: v.unidad, antes: e[v.clave], ahora: v.valor, protegido: v.protegido,
                textoAntes: textoVisita(v.clave, e[v.clave]), textoAhora: textoVisita(v.clave, v.valor)});
        });
        return {cambios: cambios, iguales: iguales};
    }

    // ---- Ir a un punto: el TCP de la pinza a unas coordenadas de la base. RAPID: IrAPunto (PERS irX, irY, irZ, irModo, irOrden, irMensaje) ----
    const IR_ORDEN = Object.freeze({NADA: 0, PEDIDA: 1, MOVIENDO: 2, LLEGADO: 3, FALLO: 4});
    const IR_LIMITE_MM = 3000;           // lo que acepta un campo; el robot mas largo llega a 1,5 m
    const IR_VELOCIDAD = Object.freeze({min: 5, max: 250});   // los mm/s de IrAPunto (la velocidad maxima de la app, acotada)
    const IR_EJES = Object.freeze(['x', 'y', 'z']);
    const IR_PERS = /^ir(X|Y|Z|Modo|Orden|Mensaje)$/;

    // Un campo X, Y o Z: vacio = «como esta»; si no, un numero en mm (coma o punto).
    function leerCoordenada(texto) {
        const t = String(texto === undefined || texto === null ? '' : texto).trim().replace(',', '.');
        if (t === '') { return {ok: true, vacio: true}; }
        if (!/^-?\d+(\.\d+)?$/.test(t)) { return {ok: false, motivo: 'no es un número'}; }
        const v = Math.round(parseFloat(t) * 10) / 10;
        if (Math.abs(v) > IR_LIMITE_MM) { return {ok: false, motivo: 'se sale del margen (de -' + IR_LIMITE_MM + ' a ' + IR_LIMITE_MM + ' mm)'}; }
        return {ok: true, vacio: false, valor: v};
    }

    function velocidadIr(e) {
        const v = aNum(e.velocidad, IR_VELOCIDAD.max);
        return Math.min(IR_VELOCIDAD.max, Math.max(IR_VELOCIDAD.min, v));
    }

    // Que se puede hacer ahora: RAPID tiene que estar en marcha y esperando INICIAR TANDA (ahi atiende la orden), con el modulo que trae IrAPunto.
    function puedeIrAPunto(e) {
        if (!e.rws) { return {ok: false, motivo: 'Sin conexión con RAPID.'}; }
        const sin = e.faltan.filter(function (n) { return IR_PERS.test(n); });
        if (sin.length > 0) {
            return {ok: false, motivo: 'El MOD_CajaPinza del controlador es el antiguo: no tiene «Ir a punto» (faltan ' + sin.join(', ') + '). Carga el nuevo en T_ROB1 y en T_COM.'};
        }
        if (e.ejecucion === 'stopped') { return {ok: false, motivo: 'RAPID está parado: pulsa Play (robot en Manual, con el dispositivo de habilitación).'}; }
        if (e.irOrden === IR_ORDEN.PEDIDA || e.irOrden === IR_ORDEN.MOVIENDO) { return {ok: false, motivo: 'El robot se está moviendo a un punto.'}; }
        if (e.fase !== FASES.ESPERA_INICIAR) {
            return {ok: false, motivo: e.fase === FASES.PARADO ? 'RAPID todavía no espera INICIAR TANDA: espera unos segundos tras Play.'
                : 'Solo se puede antes de INICIAR TANDA: ahora hay una tanda en marcha o terminada (pulsa ABORTAR o relanza el programa).'};
        }
        return {ok: true, motivo: ''};
    }

    const mm1Ir = function (v) { return (Math.round(v * 10) / 10).toString().replace('.', ','); };
    const textoMm = mm1Ir;   // un numero en mm con un decimal y coma, como se lee en pantalla

    // Lo que se pide (textos de los tres campos), con la posicion de ahora (TCP en la base, de tcpDeRobtarget) para lo que se deja vacio.
    // Devuelve {ok, motivo} o {ok, destino {x, y, z}, mantiene {x, y, z}, modo, velocidad, distancia, lineas} (lineas: lo que se ensena al confirmar).
    function planIrAPunto(textos, actual, e) {
        const destino = {};
        const mantiene = {};
        for (let i = 0; i < IR_EJES.length; i++) {
            const eje = IR_EJES[i];
            const c = leerCoordenada(textos[eje]);
            if (!c.ok) { return {ok: false, motivo: 'La ' + eje.toUpperCase() + ' ' + c.motivo + '.'}; }
            mantiene[eje] = c.vacio;
            destino[eje] = c.vacio ? null : c.valor;
        }
        if (IR_EJES.every(function (eje) { return mantiene[eje]; })) {
            return {ok: false, motivo: 'Escribe al menos una coordenada: lo que dejes vacío se queda como está.'};
        }
        if (IR_EJES.some(function (eje) { return mantiene[eje]; })) {
            const falta = !actual || !IR_EJES.every(function (eje) { return Number.isFinite(actual[eje]); });
            if (falta) { return {ok: false, motivo: 'No sé dónde está el robot ahora: pulsa «Leer posición» o rellena las tres coordenadas.'}; }
            IR_EJES.forEach(function (eje) { if (mantiene[eje]) { destino[eje] = Math.round(actual[eje] * 10) / 10; } });
        }
        const recta = e.irModo !== 1;
        const velocidad = velocidadIr(e);
        let distancia = null;
        const lineas = [];
        if (actual && IR_EJES.every(function (eje) { return Number.isFinite(actual[eje]); })) {
            distancia = Math.sqrt(IR_EJES.reduce(function (s, eje) { return s + Math.pow(destino[eje] - actual[eje], 2); }, 0));
            if (distancia < 0.05) { return {ok: false, motivo: 'El robot ya está en ese punto.'}; }
        }
        lineas.push('Las puntas de los dedos (TCP de la pinza) irán a ' + IR_EJES.map(function (eje) {
            return eje.toUpperCase() + ' = ' + mm1Ir(destino[eje]) + ' mm' + (mantiene[eje] ? ' (como está)' : '');
        }).join(', ') + ', en el sistema Base del robot.');
        if (actual && Number.isFinite(actual.x)) {
            lineas.push('Ahora están en X = ' + mm1Ir(actual.x) + ', Y = ' + mm1Ir(actual.y) + ', Z = ' + mm1Ir(actual.z) + ' mm'
                + (distancia === null ? '' : ' (a ' + mm1Ir(distancia) + ' mm).'));
        }
        lineas.push('Va ' + (recta ? 'en línea recta' : 'por articulaciones') + ' a ' + velocidad + ' mm/s y no cambia la orientación. Mano en el paro y en el dispositivo de habilitación. ¿Mover el robot?');
        return {ok: true, destino: destino, mantiene: mantiene, modo: recta ? 0 : 1, velocidad: velocidad, distancia: distancia, lineas: lineas};
    }

    // ---- Puntos caracteristicos de «Ir a punto»: siempre a una distancia de seguridad (margen) de la superficie o de la camara, y por un camino
    // en tres tramos (sube en vertical, se mueve en horizontal por encima de las cajas y baja o sube). Todo sale de los PERS; de la camara, que
    // RAPID no conoce, la posicion se escribe en la app.
    const MARGEN_PUNTOS = Object.freeze({min: 20, max: 500, defecto: 150});
    const RADIO_BASE_PUNTOS = 350;       // al cruzar, ningun tramo pasa a menos de esto del eje del robot (radioBase de RAPID es 300)
    const ALTO_SOBRE_BRIDA = 180;        // lo que la muneca sube por encima de la brida con la pinza hacia abajo (mm); la pinza (tcpZ) va aparte
    const PUNTOS = Object.freeze([
        {id: 'recogida', nombre: 'Sobre la caja (recogida)'},
        {id: 'mesa', nombre: 'Altura de la mesa (sin moverse en X, Y)'},
        {id: 'centro', nombre: 'Centro de la zona de entrega'},
        {id: 'esquina1', nombre: 'Entrega: esquina que mides'},
        {id: 'esquina2', nombre: 'Entrega: esquina lejana en X'},
        {id: 'esquina3', nombre: 'Entrega: esquina opuesta'},
        {id: 'esquina4', nombre: 'Entrega: esquina lejana en Y'},
        {id: 'espera', nombre: 'Punto de espera'},
        {id: 'camara', nombre: 'Bajo la cámara'}
    ]);
    const CLAVES_PUNTOS = Object.freeze(['margen', 'camX', 'camY', 'camZ']);

    function ajustesPuntosPorDefecto() { return {margen: MARGEN_PUNTOS.defecto, camX: null, camY: null, camZ: null}; }

    function textoCsvPuntos(a) {
        return 'clave;valor\r\n' + CLAVES_PUNTOS.map(function (k) { return k + ';' + (a[k] === null ? '' : a[k]); }).join('\r\n') + '\r\n';
    }

    function desdeCsvPuntos(texto) {
        const a = ajustesPuntosPorDefecto();
        String(texto || '').split(/\r?\n/).forEach(function (linea) {
            const p = linea.split(';');
            const c = leerCoordenada(p[1]);
            if (CLAVES_PUNTOS.indexOf(p[0]) >= 0 && c.ok && !c.vacio) { a[p[0]] = c.valor; }
        });
        a.margen = Math.min(MARGEN_PUNTOS.max, Math.max(MARGEN_PUNTOS.min, a.margen));
        return a;
    }

    // La Z mas alta a la que puede subir la punta de los dedos sin que la muneca se acerque a la camara a menos del margen (null: sin camara).
    function techoCamara(e, a) {
        return a.camZ === null ? null : a.camZ - e.tcpZ - ALTO_SOBRE_BRIDA - a.margen;
    }

    // Coordenadas del punto {x, y, z}; x e y a null = no se mueve en horizontal. {motivo} si no se puede calcular.
    function coordenadasPunto(id, e, a) {
        const m = a.margen;
        if (id === 'recogida') { return {x: e.recogidaX, y: e.recogidaY, z: e.zCinta + e.cajaAlto + m}; }
        if (id === 'mesa') { return {x: null, y: null, z: e.mesaZ + m}; }
        if (id === 'espera') { return {x: e.seguroX, y: e.seguroY, z: e.seguroZ}; }
        if (id === 'camara') {
            if (a.camX === null || a.camY === null || a.camZ === null) { return {motivo: 'Escribe antes la posición de la cámara (X, Y, Z).'}; }
            return {x: a.camX, y: a.camY, z: techoCamara(e, a)};
        }
        const g = e.mesaGiro * Math.PI / 180;
        // (u, v) de la esquina que se mide; las demas se cuentan desde ella, hacia donde sigue la mesa
        const u0 = e.mesaLargo < 0 ? 1 : 0;
        const v0 = e.mesaAncho < 0 ? 1 : 0;
        const frac = {centro: [0.5, 0.5], esquina1: [u0, v0], esquina2: [1 - u0, v0], esquina3: [1 - u0, 1 - v0], esquina4: [u0, 1 - v0]}[id];
        if (!frac) { return {motivo: 'Punto desconocido.'}; }
        const u = frac[0] * Math.abs(e.mesaLargo);
        const v = frac[1] * Math.abs(e.mesaAncho);
        const o = origenMesa(e);
        return {x: o.x + u * Math.cos(g) - v * Math.sin(g), y: o.y + u * Math.sin(g) + v * Math.cos(g), z: e.mesaZ + m};
    }

    // Puntos intermedios para cruzar de a a b sin meterse en la zona de la base: un arco alrededor del eje del robot, sin pasar por
    // detras (se gira por la diferencia de angulos tal cual). Lista vacia si la recta ya pasa lejos.
    function rodearBase(a, b) {
        const dx = b.x - a.x, dy = b.y - a.y;
        const l2 = dx * dx + dy * dy;
        const s = l2 > 0 ? Math.min(1, Math.max(0, -(a.x * dx + a.y * dy) / l2)) : 0;
        const r0 = Math.hypot(a.x, a.y), r1 = Math.hypot(b.x, b.y);
        if (Math.hypot(a.x + s * dx, a.y + s * dy) >= Math.min(RADIO_BASE_PUNTOS, r0 - 1, r1 - 1)) { return []; }
        const a0 = Math.atan2(a.y, a.x), giro = Math.atan2(b.y, b.x) - a0;
        const n = Math.max(2, Math.ceil(Math.abs(giro) / (40 * Math.PI / 180)));
        const minimo = RADIO_BASE_PUNTOS / Math.cos(Math.abs(giro) / n / 2);
        const puntos = [];
        for (let k = 1; k < n; k++) {
            const r = Math.max(minimo, r0 + (r1 - r0) * k / n);
            puntos.push({x: Math.round(r * Math.cos(a0 + giro * k / n) * 10) / 10, y: Math.round(r * Math.sin(a0 + giro * k / n) * 10) / 10, z: a.z});
        }
        return puntos;
    }

    // El movimiento hasta un punto caracteristico desde la posicion de ahora. {ok, motivo} o {ok, tramos [{x, y, z}], velocidad, lineas}.
    function planPunto(id, actual, e, a) {
        const punto = PUNTOS.filter(function (p) { return p.id === id; })[0];
        if (!actual || !IR_EJES.every(function (eje) { return Number.isFinite(actual[eje]); })) {
            return {ok: false, motivo: 'No sé dónde está el robot ahora: pulsa «Leer posición».'};
        }
        const c = coordenadasPunto(id, e, a);
        if (c.motivo) { return {ok: false, motivo: c.motivo}; }
        const red = function (v) { return Math.round(v * 10) / 10; };
        const destino = {x: red(c.x === null ? actual.x : c.x), y: red(c.y === null ? actual.y : c.y), z: red(c.z)};
        const radio = Math.hypot(destino.x, destino.y);
        if (c.x !== null && radio > e.alcanceMax) {
            return {ok: false, motivo: punto.nombre + ': está a ' + Math.round(radio) + ' mm de la base y el alcance máximo es ' + e.alcanceMax + ' mm.'};
        }
        const zViaje = Math.max(e.mesaZ, e.zCinta) + e.cajaAlto + a.margen;
        const techo = techoCamara(e, a);
        if (techo !== null && destino.z > techo) {
            return {ok: false, motivo: punto.nombre + ': Z = ' + mm1Ir(destino.z) + ' mm se acerca a la cámara más que el margen (máximo ' + mm1Ir(techo) + ' mm).'};
        }
        const horizontal = Math.hypot(destino.x - actual.x, destino.y - actual.y);
        let tramos = [destino];
        if (horizontal >= 1) {
            if (techo !== null && zViaje > techo) {
                return {ok: false, motivo: 'La cámara está demasiado baja para cruzar por encima de las cajas con ' + a.margen + ' mm de margen: baja el margen.'};
            }
            let z1 = Math.max(actual.z, zViaje, destino.z);
            if (techo !== null) { z1 = Math.min(z1, techo); }
            z1 = red(z1);
            const sube = {x: red(actual.x), y: red(actual.y), z: z1}, llega = {x: destino.x, y: destino.y, z: z1};
            tramos = [sube].concat(rodearBase(sube, llega), [llega, destino]);
        }
        let antes = actual;
        tramos = tramos.filter(function (t) {
            const d = Math.hypot(t.x - antes.x, t.y - antes.y, t.z - antes.z);
            if (d < 0.5) { return false; }
            antes = t;
            return true;
        });
        if (tramos.length === 0) { return {ok: false, motivo: 'El robot ya está en ese punto.'}; }
        const velocidad = velocidadIr(e);
        const lineas = [punto.nombre + ': X = ' + mm1Ir(destino.x) + ', Y = ' + mm1Ir(destino.y) + ', Z = ' + mm1Ir(destino.z) + ' mm (punta de los dedos).',
            'Margen de seguridad: ' + a.margen + ' mm. ' + tramos.length + (tramos.length === 1 ? ' tramo recto' : ' tramos rectos') + ' a ' + velocidad + ' mm/s'
                + (horizontal >= 1 && tramos.length > 1 ? ': cruza a Z = ' + mm1Ir(Math.max.apply(null, tramos.map(function (t) { return t.z; }))) + ' y termina en Z = ' + mm1Ir(destino.z) + '.' : '.')];
        if ((id === 'mesa' || id === 'centro' || id.indexOf('esquina') === 0) && a.margen < e.cajaAlto) {
            lineas.push('OJO: si ahí hay una caja (' + e.cajaAlto + ' mm de alto), con este margen chocará.');
        }
        lineas.push('Mano en el paro y en el dispositivo de habilitación. ¿Mover el robot?');
        return {ok: true, destino: destino, tramos: tramos, modo: 0, velocidad: velocidad, lineas: lineas};
    }

    // Lo que ensena la pestana: si se puede, por que no y como va la ultima orden.
    function vistaIrAPunto(e) {
        const puede = puedeIrAPunto(e);
        let texto = '';
        let nivel = '';
        if (e.irOrden === IR_ORDEN.PEDIDA || e.irOrden === IR_ORDEN.MOVIENDO) { texto = 'Moviendo el robot…'; }
        else if (e.irOrden === IR_ORDEN.LLEGADO) { texto = 'Ha llegado al punto.'; nivel = 'ok'; }
        else if (e.irOrden === IR_ORDEN.FALLO) { texto = e.irMensaje || 'No ha podido llegar al punto.'; nivel = 'error'; }
        return {puede: puede.ok, motivo: puede.motivo, texto: texto, nivel: nivel, recta: e.irModo !== 1, moviendo: e.irOrden === IR_ORDEN.PEDIDA || e.irOrden === IR_ORDEN.MOVIENDO};
    }

    // ---- Textos de cada momento ----
    function textoFase(fase, e) {
        switch (fase) {
        case FASES.PARADO:
            return {titulo: 'Sin arrancar', detalle: 'RAPID no ha empezado la tanda. Arranca el programa con Play.', tono: 'parado'};
        case FASES.ESPERA_INICIAR:
            return {titulo: 'Listo para empezar', detalle: 'Ajusta la tanda y pulsa INICIAR TANDA.', tono: 'espera'};
        case FASES.A_SEGURA:
            return {titulo: 'Yendo a la posición segura', detalle: 'El robot se coloca sobre la cinta antes de la primera caja.', tono: 'activo'};
        case FASES.COLOCANDO:
            return {titulo: 'Poniendo la caja', detalle: 'Simulación: la caja aparece al principio de la cinta con su giro.', tono: 'activo'};
        case FASES.CINTA:
            return {titulo: 'Cinta en marcha', detalle: 'Simulación: la cinta lleva la caja hasta el sensor.', tono: 'activo'};
        case FASES.ESPERA_CAJA:
            if (e.confirmar) {
                return {
                    titulo: 'Esperando CAJA EN POSICIÓN',
                    detalle: e.modoSimulacion
                        ? 'El sensor ya ha visto llegar la caja. Pulsa CAJA EN POSICIÓN para arrancar el EGM.'
                        : 'Coloca la caja y pulsa CAJA EN POSICIÓN para arrancar el EGM.',
                    tono: 'espera'
                };
            }
            return {
                titulo: 'Esperando la señal CajaEnRecogida',
                detalle: 'Sin botón: RAPID arranca el EGM cuando se activa la señal (el sensor, o forzada a mano).',
                tono: 'espera'
            };
        case FASES.EGM_ABIERTO:
            return {titulo: 'EGM abierto: a por la caja', detalle: 'El PC dirige el robot: aproximación y agarre.', tono: 'activo'};
        case FASES.AGARRADA:
            return {titulo: 'Caja agarrada', detalle: 'La pinza ha cerrado: el PC la lleva a la mesa.', tono: 'activo'};
        case FASES.SOLTADA:
            return {titulo: 'Caja depositada', detalle: 'La pinza se ha abierto: el robot sale de la mesa.', tono: 'activo'};
        case FASES.CERRANDO_EGM:
            return {titulo: 'Cerrando el EGM', detalle: 'El robot queda quieto unos segundos y se cierra la sesión.', tono: 'activo'};
        case FASES.VUELTA:
            return {titulo: 'Volviendo a la posición segura', detalle: 'Movimiento por articulaciones hasta el punto de espera.', tono: 'activo'};
        case FASES.MIDIENDO:
            return {titulo: 'Midiendo la caja', detalle: 'El robot espera quieto con el EGM cerrado: el PC mide la caja y busca sitio en la mesa.', tono: 'activo'};
        case FASES.ESPERA_MANO:
            return {titulo: 'Pon la siguiente caja', detalle: 'Escribe medidas, giro y posición y pulsa PONER CAJA. Si no hay más, «No vienen más».', tono: 'accion'};
        case FASES.MESA_LLENA:
            return {titulo: 'No entran más cajas', detalle: 'La última se queda fuera. Para otra tanda: relanza el PC y pulsa Play.', tono: 'espera'};
        case FASES.FIN:
            return {titulo: 'Tanda terminada', detalle: 'Todas las cajas hechas. Para otra tanda: relanza el PC y pulsa Play.', tono: 'ok'};
        case FASES.ERROR:
            return {titulo: 'Parada por error', detalle: 'RAPID se ha parado. Mira el aviso, corrígelo y reinicia el programa.', tono: 'error'};
        default:
            return {titulo: 'Fase ' + fase, detalle: 'Fase que esta versión de la app no conoce: ¿MOD_CajaPinza más nuevo?', tono: 'error'};
        }
    }

    // ---- Lo que hay que dibujar ----
    function calcularVista(est, ahoraMs) {
        const ahora = ahoraMs === undefined ? Date.now() : ahoraMs;
        const e = Object.assign(estadoInicial(), est);
        if (e.fase === FASES.ESPERA_INICIAR || e.fase === FASES.A_SEGURA) { e.cajaNum = 0; }   // la tanda aun no ha empezado
        const sim = e.modoSimulacion;
        const tecnico = e.perfil === 'tecnico';
        const fase = e.fase;
        const parado = e.ejecucion === 'stopped';
        const enCaja = (fase >= FASES.COLOCANDO && fase <= FASES.VUELTA) || fase === FASES.MIDIENDO;
        const aMano = sim && e.cajasAMano;               // las pone el usuario, de una en una
        const llenar = e.modoTanda === 1;                // como el Tetris: hasta que una no entre, sin decir antes cuantas caben
        // El PC elige cada sitio al ver la caja: en cuanto hay cajas en la mesa (o una en camino) se dibujan esas, no una prevision.
        const reales = llenar || aMano || e.cajasPuestas > 0 || e.puestaAlto[0] < 0;
        const total = llenar ? MAX_CAJAS : limitarCajas(e.nCajas);
        const puedeActuar = e.rws && e.usarHmi && !parado;

        // Banner del momento
        let banner;
        if (!e.rws) {
            banner = {
                fase: null, tono: 'error', titulo: 'Sin conexión con RAPID',
                detalle: 'La app no consigue leer el controlador. Comprueba que el programa está cargado y que MOD_CajaPinza es la versión actual.'
            };
        } else {
            banner = Object.assign({fase: fase}, textoFase(fase, e));
            if (parado && fase !== FASES.FIN && fase !== FASES.MESA_LLENA && fase !== FASES.ERROR && fase !== FASES.PARADO) {
                banner = {
                    fase: fase, tono: 'parado', titulo: 'Programa parado',
                    detalle: 'Estaba en: ' + banner.titulo + '. Pulsa Play para que siga.'
                };
            }
        }

        // Pasos de la caja en curso
        const lista = PASOS.filter(function (p) { return (sim || !p.soloSim) && (aMano || !p.soloMano); });
        let activo = -1;
        lista.forEach(function (p, i) { if (p.fases.indexOf(fase) >= 0) { activo = i; } });
        const pasos = lista.map(function (p, i) {
            let estado = 'pendiente';
            if (fase === FASES.FIN) { estado = 'hecho'; } else if (activo >= 0) {
                estado = i < activo ? 'hecho' : (i === activo ? 'actual' : 'pendiente');
            }
            return {id: p.id, texto: p.texto, estado: estado};
        });

        // Progreso de la tanda
        const hechas = Math.min(Math.max(e.cajaNum, 0), total);
        const actual = enCaja ? Math.min(e.cajaNum + 1, total) : null;
        let caja;
        const enMesa = e.cajasPuestas + (e.cajasPuestas === 1 ? ' caja en la mesa' : ' cajas en la mesa');
        if (llenar) {
            const n = e.cajaNum + 1;
            caja = {actual: enCaja ? n : null, hechas: hechas, total: null,
                texto: enCaja ? 'Caja ' + n + ' · ' + enMesa : (fase === FASES.ESPERA_INICIAR || fase === FASES.PARADO ? 'Hasta que no entren más' : enMesa)};
        } else if (fase === FASES.FIN || fase === FASES.MESA_LLENA) {
            caja = {actual: null, hechas: hechas, total: total, texto: hechas + ' de ' + total + ' cajas hechas' + (fase === FASES.MESA_LLENA ? ' (mesa llena)' : '')};
        } else if (actual !== null) {
            caja = {actual: actual, hechas: hechas, total: total, texto: 'Caja ' + actual + ' de ' + total};
        } else {
            caja = {actual: null, hechas: hechas, total: total, texto: total + (total === 1 ? ' caja en la tanda' : ' cajas en la tanda')};
        }
        const fraccion = enCaja && activo >= 0 ? (activo + 1) / lista.length : 0;
        const progreso = fase === FASES.FIN ? 1 : (llenar ? (fase === FASES.MESA_LLENA ? 1 : fraccion) : Math.min(1, (hechas + fraccion) / total));

        // Mesa de deposito (estimacion con la caja de referencia; el PC reparte con la medida real de cada caja)
        const mesa = mesaDeEstado(e);
        const cajaRef = cajaDeReferencia(e);
        const limites = limitesDeEstado(e);
        const agarreRef = alturaAgarre(cajaRef, limites);
        const estimacion = estimarMesa(mesa, cajaRef, limites);
        const capacidad = estimacion.capacidad;
        // Hasta llenar o a mano: el dibujo son las cajas que de verdad estan en la mesa (las cuenta el PC), no una prevision.
        // Con la caja en la mano, el PC ya ha mandado donde va (la siguiente de la lista, con el alto en negativo): en azul.
        const enCamino = (fase === FASES.EGM_ABIERTO || fase === FASES.AGARRADA) && e.puestaAlto[e.cajasPuestas] < 0;
        const puestas = [];
        for (let i = 0; i < Math.min(e.cajasPuestas + (enCamino ? 1 : 0), e.puestaX.length); i++) {
            const girada = Math.abs(Math.abs(e.puestaGiro[i] || 0) - 90) < 45;
            puestas.push({x: e.puestaX[i], y: e.puestaY[i], dx: girada ? e.puestaAncho[i] : e.puestaLargo[i], dy: girada ? e.puestaLargo[i] : e.puestaAncho[i]});
        }
        const huecosVista = reales ? puestas.map(function (d, i) { return {x: d.x, y: d.y, n: i + 1, estado: i < e.cajasPuestas ? 'hecha' : 'actual'}; }) : estimacion.destinos.map(function (d, i) {
            const n = i + 1;
            let estado = 'libre';
            if (n <= e.cajaNum) { estado = 'hecha'; } else if (enCaja && n === e.cajaNum + 1) { estado = 'actual'; } else if (n <= total) { estado = 'prevista'; }
            return {x: d.x, y: d.y, n: n, estado: estado};
        });
        const cabeTodo = reales || capacidad >= total;
        const medidasRef = cajaRef.largo + ' × ' + cajaRef.ancho + ' × ' + cajaRef.alto + ' mm';
        const resumenMesa = reales ? enMesa + (e.cajasPuestas ? ' (' + Math.round(e.ocupacion) + ' % ocupada)' : '')
            + (llenar ? '. Se van poniendo hasta que no entre una: no se calcula antes cuántas caben.' : '.') : 'Caben ' + capacidad + (capacidad === 1 ? ' caja' : ' cajas') + ' de ' + medidasRef
            + (capacidad >= MAX_CAJAS ? ' o más' : '') + '. '
            + (cabeTodo ? 'La tanda (' + total + ') cabe.' : 'La tanda (' + total + ') no cabe.')
            + (e.cajasVariables || !sim ? ' Con cajas más pequeñas que la de referencia caben más.' : '');
        // Con las cajas iguales a la de referencia (simulacion, tamanos fijos) la estimacion es exacta: se bloquea INICIAR.
        // Con tamanos variables o en real solo es una cota: el PC comprueba cada caja antes de moverla.
        const faltaSitio = !reales && sim && !e.cajasVariables && !cabeTodo;

        // Abortar: parar RAPID y volver al principio (Stop + PP a Main desde la app)
        const abortarOk = e.rws && !parado && ((fase >= FASES.ESPERA_INICIAR && fase <= FASES.VUELTA) || fase === FASES.MIDIENDO
            || fase === FASES.ESPERA_MANO);

        // Botones
        let motivoIniciar = '';
        const irMoviendo = e.irOrden === IR_ORDEN.PEDIDA || e.irOrden === IR_ORDEN.MOVIENDO;   // Ir a punto en marcha
        const iniciarListo = puedeActuar && fase === FASES.ESPERA_INICIAR && !irMoviendo;
        // El tecnico puede iniciar aunque la estimacion diga que no caben (es solo una estimacion, y el PC para si no hay sitio); el operario no.
        const iniciarOk = iniciarListo && (!faltaSitio || tecnico);
        if (!iniciarOk) {
            if (iniciarListo && faltaSitio) {
                motivoIniciar = 'En la mesa caben ' + capacidad + ' cajas y la tanda tiene ' + total
                    + ': agranda la zona, sube el límite del EGM, reduce el hueco o baja el número de cajas.';
            } else if (!e.rws) { motivoIniciar = 'Sin conexión con RAPID.'; }
            else if (!e.usarHmi) { motivoIniciar = 'RAPID tiene usarHmi = FALSE: no espera a la app.'; }
            else if (parado) { motivoIniciar = 'El programa está parado: pulsa Play.'; }
            else if (irMoviendo && fase === FASES.ESPERA_INICIAR) { motivoIniciar = 'El robot se está moviendo a un punto (pestaña Ir a punto).'; }
            else if (fase === FASES.PARADO) { motivoIniciar = 'Arranca el programa con Play.'; }
            else if (fase === FASES.FIN) { motivoIniciar = 'Tanda terminada: para otra, relanza el PC y pulsa Play.'; }
            else if (fase === FASES.MESA_LLENA) { motivoIniciar = 'Mesa llena: para otra tanda, relanza el PC y pulsa Play.'; }
            else { motivoIniciar = 'La tanda ya está en marcha.'; }
        }
        let motivoCaja = '';
        const cajaOk = puedeActuar && fase === FASES.ESPERA_CAJA && e.confirmar;
        if (!cajaOk) {
            if (!e.rws) { motivoCaja = 'Sin conexión con RAPID.'; }
            else if (!e.usarHmi) { motivoCaja = 'RAPID tiene usarHmi = FALSE: no espera a la app.'; }
            else if (parado) { motivoCaja = 'El programa está parado: pulsa Play.'; }
            else if (fase === FASES.ESPERA_CAJA) { motivoCaja = 'Sin botón: RAPID espera la señal CajaEnRecogida.'; }
            else { motivoCaja = 'Solo vale cuando RAPID espera la caja.'; }
        }

        // Ajustes
        const editable = e.rws && (fase === FASES.PARADO || fase === FASES.ESPERA_INICIAR || fase === FASES.FIN || fase === FASES.MESA_LLENA);
        const cuantasEditable = sim ? e.rws && fase !== FASES.ERROR : editable;
        const giroFijo = e.indiceFijo >= 1 && e.indiceFijo <= N_GIROS;
        const opciones = [];
        for (let k = 1; k <= N_GIROS; k++) { opciones.push({indice: k, giro: giroDeIndice(k), texto: textoGiro(giroDeIndice(k))}); }
        const ajustes = {
            editable: editable,
            motivo: editable ? '' : (fase === FASES.ERROR ? 'Bloqueados hasta reiniciar el programa.' : 'Bloqueados mientras la tanda está en marcha.'),
            // En simulacion, quien pone las cajas y cuantas son se pueden cambiar durante la tanda: RAPID lo mira en cada caja.
            tanda: {llenar: llenar, aMano: aMano, sim: sim, editable: cuantasEditable},
            nCajas: {valor: limitarCajas(e.nCajas), min: 1, max: MAX_CAJAS, menosHabil: cuantasEditable && e.nCajas > 1,
                masHabil: cuantasEditable && e.nCajas < MAX_CAJAS,
                nota: reales ? '' : 'La mesa admite ' + capacidad + (capacidad === 1 ? ' caja' : ' cajas') + ' como la de referencia (pestaña Mesa)'
                    + (!cabeTodo && !faltaSitio ? '; el PC comprobará las medidas reales.' : '.'),
                sobra: !cabeTodo},
            modo: sim ? 'sim' : 'real',
            giro: {
                editable: editable && sim,
                modo: giroFijo ? 'fijo' : 'azar',
                indice: giroFijo ? e.indiceFijo : 0,
                opciones: opciones,
                semilla: e.semilla,
                nota: sim ? '' : 'En real el giro lo da la cámara (el PC): aquí solo se muestra.'
            },
            confirmar: {
                valor: e.confirmar,
                editable: e.rws,
                nota: enCaja ? 'El cambio vale desde la siguiente caja.'
                    : ''
            }
        };

        // Lista de giros de la tanda (simulacion: la misma cuenta que RAPID)
        let giros = [];
        if (sim && !aMano) {
            giros = secuenciaGiros(llenar ? Math.min(MAX_CAJAS, e.cajaNum + 1) : total, e.semilla, e.indiceFijo).map(function (g, i) {
                const n = i + 1;
                let estado = 'pendiente';
                if (fase === FASES.FIN || n <= e.cajaNum) { estado = 'hecha'; } else if (enCaja && n === e.cajaNum + 1) { estado = 'actual'; }
                return {n: n, giro: g, texto: textoGiro(g), estado: estado};
            });
        }

        // Orientacion de la caja
        const giroRapid = e.giroCaja !== SIN_GIRO ? e.giroCaja : null;
        const giroPc = e.giroPc !== SIN_GIRO ? e.giroPc : null;
        const prevista = sim && giros.length > 0 && e.cajaNum < total ? giros[e.cajaNum].giro : null;
        let giro = null;
        let etiqueta = '';
        if (giroRapid !== null) {
            giro = giroRapid;
            etiqueta = fase === FASES.FIN ? 'Última caja' : (enCaja ? 'Caja en curso' : 'Última caja puesta por RAPID');
        } else if (giroPc !== null) {
            giro = giroPc;
            etiqueta = enCaja ? 'Caja en curso (la lee el PC)' : 'Última caja leída por el PC';
        } else if (prevista !== null) {
            giro = prevista;
            etiqueta = 'Primera caja (prevista)';
            if (e.cajaNum > 0) { etiqueta = 'Siguiente caja (prevista)'; }
        }
        const coincide = giroRapid !== null && giroPc !== null ? Math.abs(giroRapid - giroPc) < 0.05 : null;
        const orientacion = {
            giro: giro,
            texto: textoGiro(giro),
            etiqueta: etiqueta,
            rapid: giroRapid,
            pc: giroPc,
            medidas: e.caja,
            textoRapid: textoGiro(giroRapid),
            textoPc: textoGiro(giroPc),
            coincide: coincide,
            puntos: giro === null ? null : puntosCaja(giro, 50, 120, 120)
        };

        // Avisos
        const avisos = [];
        if (!e.rws) {
            avisos.push({nivel: 'error', texto: 'No se puede leer RAPID. Mira que el programa esté cargado y el módulo sea el actual.'});
        }
        if (e.faltan.length > 0) {
            avisos.push({nivel: 'error', texto: 'El programa de RAPID no es el de esta app: avisa a técnico para cargar el MOD_CajaPinza actual en T_ROB1 y T_COM.'});
            avisos.push({nivel: 'info', solo: 'tecnico', texto: 'Variables que no encuentro en RAPID: ' + e.faltan.join(', ') + '.'});
        }
        if (e.rws && !e.usarHmi) {
            avisos.push({nivel: 'aviso', texto: 'usarHmi = FALSE en RAPID: el programa no espera a la app; esta pantalla solo muestra el estado.'});
        }
        if (e.rws && !parado && fase !== FASES.FIN && fase !== FASES.MESA_LLENA && fase !== FASES.ERROR && !e.pcConectado) {
            avisos.push({nivel: 'aviso', texto: 'El PC no está conectado a RAPID (T_COM): arranca el PC antes de dar Play.'});
        }
        if (sim && !semillaValida(e.semilla)) {
            avisos.push({nivel: 'aviso', texto: 'La semilla debe ser un entero de 0 a ' + (SEMILLA_MOD - 1) + ': la lista de giros de la app puede no ser la real.'});
        }
        if (sim && enCaja && giroRapid !== null && e.cajaNum < total && giros.length > e.cajaNum && giros[e.cajaNum].giro !== giroRapid) {
            avisos.push({nivel: 'aviso', texto: 'La lista de giros de la app no coincide con la de RAPID (caja ' + (e.cajaNum + 1) + ').'});
        }
        if (coincide === false) {
            avisos.push({nivel: 'error', texto: 'El PC lee ' + textoGiro(giroPc) + ' y RAPID puso la caja a ' + textoGiro(giroRapid) + ': el PC no usa la caja.csv de esta tanda.'});
        }
        if (faltaSitio && tecnico) {
            avisos.push({nivel: 'aviso', solo: 'tecnico', texto: 'Según la estimación de la mesa caben ' + capacidad + ' cajas y la tanda tiene ' + total
                + '. Puedes iniciar igualmente: el PC reparte con las medidas reales y para si no cabe.'});
        }
        if (agarreRef.error !== undefined) {
            avisos.push({nivel: 'aviso', texto: 'Con los ajustes de agarre, la caja de referencia no se puede agarrar: ' + agarreRef.error + '. El PC rechaza las cajas así antes de moverse.'});
        }
        if (e.mensaje) {
            avisos.push({nivel: fase === FASES.ERROR ? 'error' : 'info', texto: 'RAPID: ' + e.mensaje});
        }

        // Cabecera y senales
        const chips = [
            {id: 'programa', texto: 'Programa', valor: parado ? 'Parado' : (e.ejecucion === 'running' ? 'En marcha' : '—'),
                tono: parado ? 'aviso' : (e.ejecucion === 'running' ? 'ok' : 'neutro')},
            {id: 'pc', texto: 'PC', valor: e.pcConectado ? 'Conectado' : 'Sin conexión', tono: e.pcConectado ? 'ok' : 'aviso'},
            {id: 'modo', texto: 'Modo', valor: sim ? 'SIMULACIÓN' : 'REAL', tono: sim ? 'neutro' : 'real'}
        ];
        const senales = [
            {id: 'sensor', texto: 'Sensor de la cinta', valor: e.senales.sensor},
            {id: 'cinta', texto: 'Cinta en marcha', valor: e.senales.cinta, soloSim: true},
            {id: 'pinzaCerrar', texto: 'Orden de cerrar la pinza', valor: e.senales.pinzaCerrar},
            {id: 'pinzaCerrada', texto: 'Pinza cerrada', valor: e.senales.pinzaCerrada}
        ].filter(function (s) { return sim || !s.soloSim; });

        return {
            rws: e.rws,
            banner: banner,
            pasos: pasos,
            caja: caja,
            progreso: progreso,
            botones: {
                iniciar: {habilitado: iniciarOk, motivo: motivoIniciar, avisoSinPc: !e.pcConectado,
                    avisoSitio: iniciarOk && faltaSitio ? 'La estimación de la app dice que en la mesa caben ' + capacidad + ' cajas y la tanda tiene ' + total
                        + '. El PC reparte con las medidas reales y para antes de mover si una no cabe.' : ''},
                cajaEnPosicion: {habilitado: cajaOk, motivo: motivoCaja},
                abortar: {habilitado: abortarOk}
            },
            ajustes: ajustes,
            mano: {
                visible: aMano,
                puede: aMano && puedeActuar && fase === FASES.ESPERA_MANO,
                motivo: !aMano || (puedeActuar && fase === FASES.ESPERA_MANO) ? ''
                    : (fase === FASES.ESPERA_INICIAR ? 'Pulsa antes INICIAR TANDA.' : 'Solo vale cuando RAPID espera la siguiente caja.'),
                campos: CAMPOS_MANO.map(function (c) { return {clave: c.clave, valor: e[c.clave]}; }),
                altura: alturaDeLaCaja({largo: e.manoLargo, ancho: e.manoAncho, alto: e.manoAlto}, e, limites)
            },
            giros: giros,
            orientacion: orientacion,
            avisos: avisos,
            chips: chips,
            senales: senales,
            pinza: vistaPinza(e, ahora, editable),
            parametros: vistaParametros(e, editable),
            mesa: {
                // con la tanda en marcha (simulacion) el largo y el ancho se pueden cambiar: valen desde la siguiente caja
                tamanoEditable: cuantasEditable,
                campos: CAMPOS.map(function (c) {
                    return {grupo: c.grupo, clave: c.clave, nombre: c.nombre, valor: CON_SENTIDO.indexOf(c.clave) >= 0 ? Math.abs(e[c.clave]) : e[c.clave], min: c.min, max: c.max, ayuda: c.ayuda};
                }),
                editable: editable,
                sentido: {x: e.mesaLargo < 0 ? -1 : 1, y: e.mesaAncho < 0 ? -1 : 1},
                cajasVariables: e.cajasVariables,
                capacidad: capacidad,
                resumen: resumenMesa,
                huecos: huecosVista,
                caja: cajaRef,
                zona: {x0: (mesa.esquina || {x: mesa.x0}).x, y0: (mesa.esquina || {y: mesa.y0}).y, largo: mesa.largo, ancho: mesa.ancho},
                limites: 'Solo llegan las cajas a menos de ' + e.egmMaxPos + ' mm del punto de espera del EGM (600, −6,5, 543) y a menos de '
                    + e.alcanceMax + ' mm del eje del robot. La zona roja del dibujo es lo que queda fuera.',
                geometria: geometriaMesa(mesa, reales ? puestas : estimacion.destinos, cajaRef, estimacion.inalcanzable, 480, 420)
            },
            resumenTanda: (llenar ? 'Hasta que no entren más' : total + (total === 1 ? ' caja' : ' cajas'))
                + (aMano ? ', puestas a mano' : '') + ' · ' + (sim ? 'simulación' : 'real')
                + (sim && !aMano ? ' · giros ' + (giroFijo ? 'fijos a ' + textoGiro(giroDeIndice(e.indiceFijo)) : 'al azar (semilla ' + e.semilla + ')') : '')
                + ' · ' + (e.confirmar ? 'con botón CAJA EN POSICIÓN' : 'sin botón')
        };
    }

    // ---- Modo tecnico ----

    // ---- Resumen de la tanda ----
    // r = {inicio, fin, cajasIni, resultado, sinConfirmacion, sinLectura, motivo, guardado}; inicio y fin en ms, o null si no se sabe.
    function nuevoResumen(inicio, cajas) {
        return {inicio: inicio === undefined ? null : inicio, fin: null, cajasIni: cajas, resultado: null,
            sinConfirmacion: 0, sinLectura: 0, motivo: '', guardado: null};
    }

    // Una incidencia en la tanda en curso: 'sinConfirmacion' (la pinza no confirma) o 'sinLectura'. Devuelve un resumen nuevo.
    function marcarIncidencia(r, tipo) {
        const copia = Object.assign({}, r);
        if (tipo === 'sinConfirmacion') { copia.sinConfirmacion += 1; }
        if (tipo === 'sinLectura') { copia.sinLectura += 1; }
        return copia;
    }

    // Cierra la tanda con resultado 'terminada', 'abortada' o 'error'. motivo: por que, en texto corto.
    function cerrarResumen(r, resultado, ahora, motivo) {
        return Object.assign({}, r, {resultado: resultado, fin: ahora, motivo: motivo || ''});
    }

    // m:ss, o un guion si no se sabe.
    function formatoDuracion(ms) {
        if (typeof ms !== 'number' || !Number.isFinite(ms) || ms < 0) { return '—'; }
        const s = Math.round(ms / 1000);
        return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
    }

    // 1 vez, 2 veces...
    function vecesTexto(n) { return n + (n === 1 ? ' vez' : ' veces'); }

    // Lo que se ve del resumen. Solo aparece cuando la tanda ya ha acabado (terminada, abortada o con error).
    function vistaResumen(r, e) {
        if (!r || r.resultado === null) { return {visible: false}; }
        const pedidas = r.cajasIni;
        // pedidas = null: tanda hasta llenar la mesa, sin numero
        const colocadas = pedidas === null ? Math.max(e.cajaNum, 0) : Math.min(Math.max(e.cajaNum, 0), pedidas);
        const sinColocar = pedidas === null ? 0 : pedidas - colocadas;
        const duracion = r.inicio === null || r.fin === null ? null : r.fin - r.inicio;
        const medio = duracion === null || colocadas === 0 ? null : duracion / colocadas;
        const incidencias = [];
        if (r.sinConfirmacion > 0) { incidencias.push('pinza sin confirmar ' + vecesTexto(r.sinConfirmacion)); }
        if (r.sinLectura > 0) { incidencias.push('sin lectura de la pinza ' + vecesTexto(r.sinLectura)); }
        const resultado = {terminada: 'Terminada', 'mesa llena': 'Mesa llena', abortada: 'Abortada', error: 'Parada por error'}[r.resultado];
        const tono = {terminada: 'ok', 'mesa llena': 'ok', abortada: 'aviso', error: 'error'}[r.resultado];
        return {
            visible: true, titulo: 'Resumen de la tanda', tono: tono,
            filas: [
                {nombre: 'Resultado', valor: resultado},
                {nombre: 'Cajas colocadas', valor: pedidas === null ? String(colocadas) : colocadas + ' de ' + pedidas},
                {nombre: 'Sin colocar', valor: sinColocar === 0 ? 'ninguna' : sinColocar + (r.motivo ? ' · ' + r.motivo : '')},
                {nombre: 'Duración', valor: formatoDuracion(duracion)},
                {nombre: 'Tiempo medio por caja', valor: formatoDuracion(medio)},
                {nombre: 'Pinza', valor: 'cerrada ' + vecesTexto(e.pinza.cerrar) + ' · abierta ' + vecesTexto(e.pinza.abrir)},
                {nombre: 'Incidencias', valor: incidencias.length === 0 ? 'ninguna' : incidencias.join(' · ')}
            ]
        };
    }

    // ---- Historial de tandas: una linea por tanda, con ';' como los parametros; segundos enteros ----
    const CABECERA_HISTORIAL = 'fecha;modo;pedidas;colocadas;resultado;duracion_s;tiempo_medio_s;pinza_cerrar;pinza_abrir;sin_confirmacion;sin_lectura;motivo';

    function csvFila(valores) {
        return valores.map(function (v) {
            const t = v === null || v === undefined ? '' : String(v);
            return /[;"\r\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
        }).join(';');
    }

    function fechaLocal(ms) {
        const d = new Date(ms);
        const p = function (n) { return String(n).padStart(2, '0'); };
        return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' '
            + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
    }

    // La linea del historial de una tanda ya cerrada (r) con el estado e de ese momento.
    function filaHistorial(r, e) {
        const colocadas = r.cajasIni === null ? Math.max(e.cajaNum, 0) : Math.min(Math.max(e.cajaNum, 0), r.cajasIni);
        const duracion = r.inicio === null || r.fin === null ? null : r.fin - r.inicio;
        const medio = duracion === null || colocadas === 0 ? null : duracion / colocadas;
        const seg = function (ms) { return ms === null ? '' : Math.round(ms / 1000); };
        return csvFila([fechaLocal(r.fin === null ? Date.now() : r.fin), e.modoSimulacion ? 'simulacion' : 'real',
            r.cajasIni, colocadas, r.resultado, seg(duracion), seg(medio), e.pinza.cerrar, e.pinza.abrir,
            r.sinConfirmacion, r.sinLectura, r.motivo]);
    }

    return {
        TAREA: TAREA, MODULO: MODULO, MAX_CAJAS: MAX_CAJAS, N_GIROS: N_GIROS, GIRO_MIN: GIRO_MIN,
        GIRO_PASO: GIRO_PASO, SIN_GIRO: SIN_GIRO, SEMILLA_MOD: SEMILLA_MOD,
        FASES: FASES, VARIABLES: VARIABLES, CAMPOS_MANO: CAMPOS_MANO, SENALES: SENALES, PASOS: PASOS,
        aBool: aBool, aNum: aNum, aTexto: aTexto, convertir: convertir,
        estadoInicial: estadoInicial, aplicarVariable: aplicarVariable, normalizarEjecucion: normalizarEjecucion,
        giroDeIndice: giroDeIndice, siguienteSemilla: siguienteSemilla, semillaValida: semillaValida,
        indicesGiro: indicesGiro, secuenciaGiros: secuenciaGiros, nuevaSemilla: nuevaSemilla,
        limitarCajas: limitarCajas, ajustesDeModo: ajustesDeModo, textoGiro: textoGiro, puntosCaja: puntosCaja,
        textoFase: textoFase, calcularVista: calcularVista, ponerSenal: ponerSenal, vistaPinza: vistaPinza,
        MESA_SIM: MESA_SIM, CAMPOS: CAMPOS, CAMPOS_MESA: CAMPOS_MESA, CAJA_SIM: CAJA_SIM, PC: PC,
        mesaDeEstado: mesaDeEstado, cajaDeReferencia: cajaDeReferencia, puntosDestino: puntosDestino,
        puntoPermitido: puntoPermitido, nuevoReparto: nuevoReparto, colocar: colocar, repartir: repartir,
        estimarMesa: estimarMesa, limitarCampoMesa: limitarCampoMesa, valorConSentido: valorConSentido, geometriaMesa: geometriaMesa,
        PARAMETROS: PARAMETROS, CAMPOS_PARAMETROS: CAMPOS_PARAMETROS, textoConfirmacion: textoConfirmacion,
        limitesDeEstado: limitesDeEstado, alturaAgarre: alturaAgarre, textoValorAjuste: textoValorAjuste,
        SENALES_PINZA: SENALES_PINZA, nombreSenalValido: nombreSenalValido, ordenesPinza: ordenesPinza,
        empezarPruebaPinza: empezarPruebaPinza, cumpleDepende: cumpleDepende,
        TOMAR_POSICION: TOMAR_POSICION, tcpDeRobtarget: tcpDeRobtarget, propuestaPosicion: propuestaPosicion,
        TOMAR_CAMPO: TOMAR_CAMPO, propuestaCampo: propuestaCampo,
        urlRobtarget: urlRobtarget, MECHUNIT: MECHUNIT,
        VALORES_VISITA: VALORES_VISITA, cambiosVisita: cambiosVisita,
        AJUSTES: AJUSTES, valoresPorDefecto: valoresPorDefecto, cambiosHacia: cambiosHacia, aCsv: aCsv, desdeCsv: desdeCsv,
        textoUltimosAjustes: textoUltimosAjustes,
        IR_ORDEN: IR_ORDEN, IR_VELOCIDAD: IR_VELOCIDAD, leerCoordenada: leerCoordenada, velocidadIr: velocidadIr,
        puedeIrAPunto: puedeIrAPunto, planIrAPunto: planIrAPunto, PUNTOS: PUNTOS, MARGEN_PUNTOS: MARGEN_PUNTOS, planPunto: planPunto,
        ajustesPuntosPorDefecto: ajustesPuntosPorDefecto, textoCsvPuntos: textoCsvPuntos, desdeCsvPuntos: desdeCsvPuntos, vistaIrAPunto: vistaIrAPunto, textoMm: textoMm,
        nombreFicheroValido: nombreFicheroValido, carpetasDe: carpetasDe, opcionesCarpeta: opcionesCarpeta,
        CABECERA_HISTORIAL: CABECERA_HISTORIAL,
        nuevoResumen: nuevoResumen, marcarIncidencia: marcarIncidencia, cerrarResumen: cerrarResumen,
        formatoDuracion: formatoDuracion, vistaResumen: vistaResumen, csvFila: csvFila, fechaLocal: fechaLocal,
        filaHistorial: filaHistorial
    };
}));
