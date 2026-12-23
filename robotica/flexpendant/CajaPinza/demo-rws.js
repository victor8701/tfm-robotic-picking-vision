/*
 * RWS simulado para ver y probar la app sin controlador: ?demo en la direccion del navegador, y las
 * pruebas con jsdom (tests/js/app.test.js). Imita lo que hace main_movimiento de MOD_CajaPinza.mod y lo
 * que cuenta el PC por el socket; NO es RAPID, solo sirve para ver la pantalla y comprobar que la app
 * pone y consume las ordenes como espera RAPID. Los nombres y el orden de las fases son los de logica.js.
 */
(function (raiz, fabrica) {
    'use strict';
    if (typeof module === 'object' && module.exports) {
        module.exports = fabrica();
    } else {
        raiz.DemoRws = fabrica();
    }
}(typeof self !== 'undefined' ? self : this, function () {
    'use strict';

    const PARADO = {};   // se lanza para abandonar el programa al hacer Stop

    function crear(L, opciones) {
        const o = Object.assign({
            escala: 1,             // multiplica todas las esperas (las pruebas usan 0.01)
            ejecucion: 'stopped',  // estado inicial del programa
            pcConectado: true,
            sin: [],               // PERS que "no existen" en RAPID (modulo antiguo)
            falloEscritura: null,  // texto con el que falla setValue (mastership ocupada)
            falloFicheros: null,   // texto con el que falla el acceso a ficheros del controlador (sin permiso de fileservice)
            ficheros: {},          // ficheros que ya hay en el controlador: {'$HOME/parametros/x.csv': 'texto'}
            giroPc: null,          // function (giroCaja) -> giro que "lee" el PC; por defecto, el mismo
            egmMaxPos: 1500,       // egmMaxPos de RAPID (con 1000 solo caben 4 cajas de 200 mm en la mesa de la simulacion)
            valores: {},           // PERS que arrancan con otro valor que el de RAPID (en bruto, p. ej. {cajasVariables: 'FALSE'})
            camara: null,          // function (carpeta) -> {fotos, estado}: lo que "dice" el PC al elegir la carpeta de fotos (por defecto, nada)
            senalesExtra: [],      // otras senales del controlador (p. ej. una segunda salida de la pinza: ['PinzaAbrir'])
            retardoPinza: 30,      // ms que tarda PinzaCerrada en seguir a PinzaCerrar cuando se escribe a mano (null = no confirma nunca)
            falloSenal: null,      // texto con el que falla escribir una senal (controlador en manual, senal bloqueada...)
            robtarget: {x: '599.990248680115', y: '-6.50586187839508', z: '690.360188484192',   // brida (tool0) en la base: la pinza hacia abajo
                q1: '8.4839848568663e-05', q2: '6.20855371380458e-06', q3: '1', q4: '4.8297756620741e-06'},
            falloRobtarget: null,  // texto con el que falla la lectura de la posicion del robot
            sinEscrituraEn: null,  // prefijo de ruta donde no se puede crear ni escribir (p. ej. '$HOME/WebApps'): la carpeta de la app de solo lectura
            duracionIr: 100,       // ms que tarda «Ir a punto» en llegar
            falloIr: null          // texto con el que falla «Ir a punto» (irOrden = 4, irMensaje)
        }, opciones || {});
        const F = L.FASES;

        // Valores en bruto, como los entrega RWS.
        const pers = {
            usarHmi: 'TRUE', hmiFase: '0', hmiIniciar: 'FALSE', hmiCajaEnPosicion: 'FALSE', hmiConfirmar: 'TRUE',
            hmiPcConectado: 'FALSE', hmiGiroCaja: String(L.SIN_GIRO), hmiGiroPc: String(L.SIN_GIRO),
            hmiMensaje: '""', cajaNum: '0', nCajas: '1', modoSimulacion: 'TRUE', indiceFijo: '0', semillaGiros: '1234',
            mesaX0: String(L.MESA_SIM.mesaX0), mesaY0: String(L.MESA_SIM.mesaY0), mesaLargo: String(L.MESA_SIM.mesaLargo),
            mesaAncho: String(L.MESA_SIM.mesaAncho), mesaZ: String(L.MESA_SIM.mesaZ), mesaHueco: String(L.MESA_SIM.mesaHueco),
            egmMaxPos: String(o.egmMaxPos), alcanceMax: '790',
            cajaLargo: String(L.CAJA_SIM.cajaLargo), cajaAncho: String(L.CAJA_SIM.cajaAncho), cajaAlto: String(L.CAJA_SIM.cajaAlto),
            cajasVariables: 'TRUE', hmiMensajes: 'FALSE', hmiCaja: '""'
        };
        // Ajustes de puesta en marcha y demas PERS que la app conoce y no estan arriba: arrancan con su valor por defecto.
        const porDefecto = L.estadoInicial();
        Object.keys(L.VARIABLES).forEach(function (nombre) {
            if (Object.prototype.hasOwnProperty.call(pers, nombre)) { return; }
            const valor = porDefecto[L.VARIABLES[nombre].clave];
            pers[nombre] = Array.isArray(valor) ? '[]' : typeof valor === 'boolean' ? (valor ? 'TRUE' : 'FALSE') : (typeof valor === 'string' ? '"' + valor + '"' : String(valor));
        });
        Object.assign(pers, o.valores);
        const nombresSenal = {sensor: 'CajaEnRecogida', cinta: 'CintaMover', pinzaCerrar: 'PinzaCerrar', pinzaCerrada: 'PinzaCerrada'};
        const senal = {CajaEnRecogida: 0, CintaMover: 0, PinzaCerrar: 0, PinzaCerrada: 0};
        o.senalesExtra.forEach(function (n) { senal[n] = 0; });
        const escritas = [];   // lo que ha escrito la app en las senales: {senal, valor}
        const oyentesPers = {};
        const oyentesSenal = {};
        const oyentesEjecucion = [];
        let ejecucion = o.ejecucion;
        let generacion = 0;

        function aBruto(v) {
            if (Array.isArray(v)) { return JSON.stringify(v); }
            if (typeof v === 'boolean') { return v ? 'TRUE' : 'FALSE'; }
            if (typeof v === 'number') { return String(v); }
            return '"' + String(v) + '"';
        }

        function avisar(lista, valor) {
            (lista || []).forEach(function (cb) { Promise.resolve().then(function () { cb(valor); }); });
        }

        function poner(nombre, valor) {
            const bruto = aBruto(valor);
            if (pers[nombre] === bruto) { return; }
            pers[nombre] = bruto;
            avisar(oyentesPers[nombre], bruto);
        }

        function ponerSenal(nombre, valor) {
            if (senal[nombre] === valor) { return; }
            senal[nombre] = valor;
            avisar(oyentesSenal[nombre], valor);
        }

        function ponerEjecucion(valor) {
            if (ejecucion === valor) { return; }
            ejecucion = valor;
            avisar(oyentesEjecucion, valor);
        }

        const bool = function (nombre) { return pers[nombre] === 'TRUE'; };
        const num = function (nombre) { return parseFloat(pers[nombre]); };

        function esperar(ms, gen) {
            return new Promise(function (ok, no) {
                setTimeout(function () { if (gen === generacion) { ok(); } else { no(PARADO); } }, ms * o.escala);
            });
        }

        async function hasta(condicion, gen) {
            while (!condicion()) { await esperar(20, gen); }
        }

        // IrAPunto de MOD_CajaPinza.mod: el TCP llega a (irX, irY, irZ) con la orientacion de ahora; la brida queda tcpZ por detras, sobre el eje z
        // de la herramienta.
        async function irAPunto(gen) {
            poner('irMensaje', '');
            poner('irOrden', 2);
            await esperar(o.duracionIr, gen);
            if (o.falloIr) {
                poner('irMensaje', o.falloIr);
                poner('irOrden', 4);
                return;
            }
            const q = ['q1', 'q2', 'q3', 'q4'].map(function (k) { return parseFloat(o.robtarget[k]); });
            const norma = Math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
            const w = q[0] / norma;
            const a = q[1] / norma;
            const b = q[2] / norma;
            const c = q[3] / norma;
            const ez = [2 * (a * c + w * b), 2 * (b * c - w * a), 1 - 2 * (a * a + b * b)];
            const tcpZ = num('tcpZ');
            o.robtarget = Object.assign({}, o.robtarget, {
                x: String(num('irX') - tcpZ * ez[0]), y: String(num('irY') - tcpZ * ez[1]), z: String(num('irZ') - tcpZ * ez[2])});
            poner('irOrden', 3);
        }

        // main_movimiento de MOD_CajaPinza.mod (y las respuestas de T_COM a los mensajes del PC)
        async function programa(gen) {
            poner('hmiPcConectado', o.pcConectado);
            poner('hmiMensaje', '');
            poner('hmiGiroCaja', L.SIN_GIRO);
            poner('hmiGiroPc', L.SIN_GIRO);
            poner('cajaNum', 0);
            poner('hmiIniciar', false);
            poner('hmiCajaEnPosicion', false);
            poner('irOrden', 0);
            poner('irMensaje', '');
            poner('hmiFase', F.ESPERA_INICIAR);
            if (bool('usarHmi')) {
                // Mientras espera INICIAR atiende «Ir a punto» (IrAPunto de MOD_CajaPinza.mod)
                while (!bool('hmiIniciar')) {
                    await hasta(function () { return bool('hmiIniciar') || num('irOrden') === 1; }, gen);
                    if (num('irOrden') === 1 && !bool('hmiIniciar')) { await irAPunto(gen); }
                }
                poner('hmiIniciar', false);
                poner('irOrden', 0);
            }
            poner('hmiFase', F.A_SEGURA);
            poner('nCajas', L.limitarCajas(num('nCajas')));
            const sim = bool('modoSimulacion');
            // quien pone las cajas y cuantas son se miran en cada caja, como en RAPID
            const cuantas = function () { return num('modoTanda') === 1 ? L.MAX_CAJAS : L.limitarCajas(num('nCajas')); };
            const indices = L.indicesGiro(L.MAX_CAJAS, num('semillaGiros'), num('indiceFijo'));
            poner('cajaNum', 0);
            poner('cajasPuestas', 0);
            poner('hmiManoOrden', 0);
            await esperar(1500, gen);
            // hasta llenar: en la demo caben las que dice la estimacion de la app
            const estado = L.estadoInicial();
            Object.keys(L.VARIABLES).forEach(function (nombre) { L.aplicarVariable(estado, nombre, pers[nombre]); });
            estado.rws = true;
            estado.modoTanda = 0;
            estado.cajasAMano = false;
            const huecos = L.calcularVista(estado).mesa.huecos;
            const puestas = [];
            let llena = false;
            let sinMas = false;

            while (num('cajaNum') < (sim ? cuantas() : num('nCajas'))) {
                const i = num('cajaNum');
                const llenar = num('modoTanda') === 1;
                let aMano = false;
                if (sim && bool('cajasAMano')) {
                    poner('hmiFase', F.ESPERA_MANO);
                    await hasta(function () { return num('hmiManoOrden') !== 0 || !bool('cajasAMano') || num('cajaNum') >= cuantas(); }, gen);
                    const orden = num('hmiManoOrden');
                    poner('hmiManoOrden', 0);
                    if (orden === 2) { sinMas = true; break; }
                    if (orden !== 1 && num('cajaNum') >= cuantas()) { break; }
                    aMano = orden === 1;
                }
                if (llenar && i >= huecos.length) { llena = true; break; }
                let giroCaja = L.SIN_GIRO;
                poner('hmiGiroPc', L.SIN_GIRO);
                if (sim) {
                    giroCaja = aMano ? num('manoGiro') : L.giroDeIndice(indices[i]);
                    const lados = aMano ? ['manoLargo', 'manoAncho', 'manoAlto'] : ['cajaLargo', 'cajaAncho', 'cajaAlto'];
                    poner('hmiGiroCaja', giroCaja);
                    poner('hmiCaja', lados.map(num).join(' x ') + ' mm');
                    poner('hmiFase', F.COLOCANDO);
                    await esperar(500, gen);
                    poner('hmiFase', F.CINTA);
                    ponerSenal('CintaMover', 1);
                    await esperar(2000, gen);
                    ponerSenal('CintaMover', 0);
                    ponerSenal('CajaEnRecogida', 1);
                } else {
                    poner('hmiGiroCaja', L.SIN_GIRO);
                }
                poner('hmiCajaEnPosicion', false);
                poner('hmiFase', F.ESPERA_CAJA);
                if (bool('usarHmi') && bool('hmiConfirmar')) {
                    await hasta(function () { return bool('hmiCajaEnPosicion'); }, gen);
                    poner('hmiCajaEnPosicion', false);
                } else if (!sim) {
                    await hasta(function () { return senal.CajaEnRecogida === 1; }, gen);
                }
                poner('hmiFase', F.EGM_ABIERTO);
                await esperar(400, gen);
                const leido = o.giroPc ? o.giroPc(giroCaja) : (sim ? giroCaja : 15 * ((i % 5) - 2));
                poner('hmiGiroPc', leido);   // giro:<grados> del PC
                await esperar(1500, gen);
                ponerSenal('PinzaCerrar', 1);
                ponerSenal('PinzaCerrada', 1);
                ponerSenal('CajaEnRecogida', 0);   // la caja se va con la pinza
                poner('hmiFase', F.AGARRADA);
                await esperar(1500, gen);
                ponerSenal('PinzaCerrar', 0);
                ponerSenal('PinzaCerrada', 0);
                poner('hmiFase', F.SOLTADA);
                await esperar(1500, gen);
                poner('hmiFase', F.CERRANDO_EGM);
                await esperar(2500, gen);
                poner('hmiFase', F.VUELTA);
                await esperar(1500, gen);
                if ((llenar || aMano) && huecos[i]) {
                    puestas.push({x: huecos[i].x, y: huecos[i].y, largo: num(aMano ? 'manoLargo' : 'cajaLargo'), ancho: num(aMano ? 'manoAncho' : 'cajaAncho')});
                    ['X', 'Y', 'Largo', 'Ancho'].forEach(function (k) {
                        poner('puesta' + k, puestas.map(function (p) { return p[k.toLowerCase()]; }));
                    });
                    poner('puestaGiro', puestas.map(function () { return 0; }));
                    poner('cajasPuestas', puestas.length);
                }
                poner('cajaNum', i + 1);
            }
            poner('hmiFase', llena ? F.MESA_LLENA : F.FIN);
            poner('hmiMensaje', llena ? 'No entran mas cajas: ' + puestas.length + ' en la mesa.'
                : (sinMas ? 'No vienen mas cajas.' : 'Todas las cajas hechas. EGM cerrado.'));
            poner('hmiPcConectado', false);
            ponerEjecucion('stopped');   // el Stop del final de main_movimiento
        }

        function play() {
            if (ejecucion === 'running') { return; }
            generacion += 1;
            ponerEjecucion('running');
            programa(generacion).catch(function (err) {
                if (err !== PARADO) { throw err; }
            });
        }

        function stop() {
            generacion += 1;
            ponerEjecucion('stopped');
        }

        function crearData(nombre) {
            return {
                fetch: function () {
                    return (nombre in pers && o.sin.indexOf(nombre) < 0)
                        ? Promise.resolve() : Promise.reject('Symbol ' + nombre + ' not found');
                },
                getRawValue: function () { return Promise.resolve(pers[nombre]); },
                addCallbackOnChanged: function (cb) { (oyentesPers[nombre] = oyentesPers[nombre] || []).push(cb); },
                subscribe: function () { return Promise.resolve(); },
                setValue: function (valor) {
                    if (o.falloEscritura) { return Promise.reject(o.falloEscritura); }
                    poner(nombre, valor);
                    if (nombre === 'camaraCarpeta' && o.camara) {   // el PC, que pregunta cada segundo, abre la carpeta y avisa a RAPID
                        const dicho = o.camara(String(valor).replace(/^"|"$/g, ''));
                        setTimeout(function () { poner('camaraFotos', dicho.fotos); poner('camaraEstado', dicho.estado); }, 20 * o.escala);
                    }
                    return Promise.resolve();
                }
            };
        }

        // Escribir una senal desde la app (RWS.IO.setSignalValue). PinzaCerrada sigue a PinzaCerrar con un retardo, como el SmartComponent
        // de la estacion (o la pinza real); retardoPinza null = la pinza no confirma.
        function escribirSenal(nombre, valor) {
            if (o.falloSenal) { return Promise.reject({message: o.falloSenal}); }
            if (!(nombre in senal)) { return Promise.reject({message: 'Error setting signal. >>> Signal not found.'}); }
            escritas.push({senal: nombre, valor: Number(valor)});
            ponerSenal(nombre, Number(valor));
            if (nombre === 'PinzaCerrar' && o.retardoPinza !== null) {
                const v = Number(valor);
                setTimeout(function () { ponerSenal('PinzaCerrada', v); }, o.retardoPinza);
            }
            return Promise.resolve();
        }

        function crearSenal(nombre) {
            return {
                getValue: function () { return Promise.resolve(senal[nombre]); },
                addCallbackOnChanged: function (cb) { (oyentesSenal[nombre] = oyentesSenal[nombre] || []).push(cb); },
                subscribe: function () { return Promise.resolve(); },
                unsubscribe: function () { oyentesSenal[nombre] = []; return Promise.resolve(); },
                setValue: function (valor) { return escribirSenal(nombre, valor); }
            };
        }

        // Sistema de ficheros del controlador (RWS.FileSystem), en memoria: lo justo para guardar y cargar ajustes.
        const ficheros = Object.assign({}, o.ficheros);
        const carpetas = {'$HOME': true};
        Object.keys(ficheros).forEach(function (ruta) { carpetas[ruta.substring(0, ruta.lastIndexOf('/'))] = true; });
        const rechazoFicheros = function () { return o.falloFicheros ? Promise.reject({message: o.falloFicheros}) : null; };
        const protegida = function (ruta) { return o.sinEscrituraEn && ruta.indexOf(o.sinEscrituraEn) === 0; };
        const FileSystem = {
            getDirectory: function (ruta) {
                const fallo = rechazoFicheros();
                if (fallo) { return fallo; }
                if (!carpetas[ruta]) { return Promise.reject({message: 'Failed to fetch directory contents.'}); }
                const archivos = Object.keys(ficheros).filter(function (r) { return r.substring(0, r.lastIndexOf('/')) === ruta; })
                    .map(function (r) { return {name: r.substring(r.lastIndexOf('/') + 1), size: ficheros[r].length}; });
                return Promise.resolve({getContents: function () { return Promise.resolve({directories: [], files: archivos}); }});
            },
            createDirectory: function (ruta) {
                const fallo = rechazoFicheros();
                if (fallo) { return fallo; }
                if (protegida(ruta)) { return Promise.reject({message: 'Failed to create directory: sin permiso'}); }
                carpetas[ruta] = true;
                return Promise.resolve({});
            },
            createFileObject: function (ruta) {
                let contenido = null;
                return {
                    setContents: function (texto) { contenido = texto; return true; },
                    fileExists: function () { return rechazoFicheros() || Promise.resolve(Object.prototype.hasOwnProperty.call(ficheros, ruta)); },
                    save: function (sobrescribir) {
                        const fallo = rechazoFicheros();
                        if (fallo) { return fallo; }
                        if (!carpetas[ruta.substring(0, ruta.lastIndexOf('/'))] || protegida(ruta)) { return Promise.reject({message: 'Failed saving file.'}); }
                        if (!sobrescribir && Object.prototype.hasOwnProperty.call(ficheros, ruta)) { return Promise.reject({message: 'File already exists.'}); }
                        ficheros[ruta] = contenido;
                        return Promise.resolve();
                    },
                    getContents: function () { return Promise.resolve(contenido); }
                };
            },
            getFile: function (ruta) {
                const fallo = rechazoFicheros();
                if (fallo) { return fallo; }
                if (!Object.prototype.hasOwnProperty.call(ficheros, ruta)) { return Promise.reject({message: 'Failed fetching contents.'}); }
                return Promise.resolve({getContents: function () { return Promise.resolve(ficheros[ruta]); }});
            }
        };

        const RWS = {
            FileSystem: FileSystem,
            Rapid: {
                MonitorResources: {execution: 'execution'},
                getData: function (tarea, modulo, nombre) {
                    if (tarea !== L.TAREA || modulo !== L.MODULO) { return Promise.reject('Task or module not found'); }
                    return Promise.resolve(crearData(nombre));
                },
                getExecutionState: function () { return Promise.resolve(ejecucion); },
                stopExecution: function () { stop(); return Promise.resolve(); },    // Stop de RAPID
                resetPP: function () { return Promise.resolve(); },                  // PP a Main (el programa ya esta parado)
                getMonitor: function () {
                    return {
                        addCallbackOnChanged: function (cb) { oyentesEjecucion.push(cb); },
                        subscribe: function () { return Promise.resolve(); }
                    };
                }
            },
            IO: {
                getSignal: function (nombre) {
                    return nombre in senal ? Promise.resolve(crearSenal(nombre)) : Promise.reject('Signal ' + nombre + ' not found');
                },
                setSignalValue: function (nombre, valor) { return escribirSenal(nombre, valor); }
            },
            // GET de RWS en bruto: solo la posicion del robot (robtarget de la brida respecto a la base), con lo que devuelve el controlador
            Network: {
                get: function (url) {
                    if (!/^\/rw\/motionsystem\/mechunits\/ROB_1\/robtarget\?/.test(url)) { return Promise.reject({message: 'GET ' + url + ': no simulado'}); }
                    if (o.falloRobtarget) { return Promise.reject({message: o.falloRobtarget}); }
                    return Promise.resolve({responseText: JSON.stringify({state: [Object.assign({_type: 'ms-robtargets', _title: 'ROB_1'}, o.robtarget)]})});
                }
            }
        };

        return {
            RWS: RWS,
            play: play,
            stop: stop,
            pers: pers,
            ficheros: ficheros,
            valor: function (nombre) { return pers[nombre]; },
            ejecucion: function () { return ejecucion; },
            forzarSenal: function (clave, valor) { ponerSenal(nombresSenal[clave], valor ? 1 : 0); },
            senal: function (clave) { return senal[nombresSenal[clave]]; },
            senalPorNombre: function (nombre) { return senal[nombre]; },
            escritas: escritas,
            ponerRobtarget: function (rt) { o.robtarget = Object.assign({}, o.robtarget, rt); }
        };
    }

    return {crear: crear};
}));
