/*
 * App CajaPinza para el FlexPendant del GoFa (OmniCore App SDK 1.6.0).
 *
 * Habla con MOD_CajaPinza (T_ROB1) por RWS: lee sus PERS hmi* y las de la tanda, y escribe INICIAR,
 * CAJA EN POSICION y los ajustes. Toda la logica (que boton vale, que texto, que giro) esta en
 * logica.js; aqui solo se pinta y se escribe. Con ?demo en la direccion usa un RWS simulado
 * (demo-rws.js) para ver la pantalla sin controlador.
 */
(function () {
    'use strict';

    const L = window.Logica;
    const REFRESCO_MS = 2000;            // lectura de seguridad por si falla alguna suscripcion
    const RETARDO_ESCRITURA_MS = 300;    // junta los toques seguidos en +/- en una sola escritura
    const BLOQUEO_MAX_MS = 8000;         // tras una orden, el boton no vuelve a valer hasta que RAPID cambie de fase

    let rws = null;
    let simulador = null;
    const estado = L.estadoInicial();
    estado.perfil = 'tecnico';             // calcularVista lo usa para lo que solo ve o puede el tecnico
    const datos = {};                    // nombre de PERS -> Data de RWS
    const senales = {};                  // clave -> Signal de RWS
    const ui = {};                       // componentes FPComponents
    const ultimo = {};                   // firma de lo ultimo pintado en cada lista
    const enVuelo = {};                  // PERS que se estan escribiendo ahora
    const bloqueo = {iniciar: null, caja: null, mano: null};   // fase en la que se envio cada orden
    let escrituras = {};                 // ajustes pendientes de escribir (ultimo valor de cada uno)
    let temporizador = null;
    let cola = Promise.resolve();
    let pintarPedido = false;
    let refrescando = false;
    const perfil = 'tecnico';            // la app lo ensena todo (Mesa, Parametros, pinza a mano...): no hay modo operario ni codigo
    let resumen = null;                  // resumen de la tanda en curso o de la ultima (L.nuevoResumen)
    let inicioPendiente = null;          // ms en que se pulso INICIAR TANDA: hora de inicio de la tanda
    let ultimoTituloPinza = null;        // para contar las incidencias de la pinza una sola vez
    let escribiendoPinza = false;        // se esta escribiendo una orden de pinza a mano
    let tomando = false;                 // se esta leyendo la posicion del robot
    let temporizadorPrueba = null;       // repinta la espera de la confirmacion de la pinza
    const ultimoTomar = {};              // grupo -> lo ultimo que se tomo (texto)
    const CLAVE_SENALES = 'cajapinza.senalesPinza';   // localStorage: nombres de las senales de la pinza
    // Todo lo que la app escribe en el controlador va dentro de su propia carpeta (HOME/WebApps/CajaPinza/datos): al traer la carpeta de la app
    // de vuelta del controlador viajan con ella los ficheros de ajustes, el historial de tandas y los ultimos ajustes. Si ahi no se puede escribir
    // se usan las carpetas de antes ($HOME/parametros y $HOME/tandas), que ademas se siguen listando.
    const DIR_DATOS = '$HOME/WebApps/CajaPinza/datos';
    const DIR_AJUSTES = DIR_DATOS + '/parametros';
    const DIR_TANDAS = DIR_DATOS + '/tandas';
    const DIR_AJUSTES_ANTIGUO = '$HOME/parametros';
    const DIR_TANDAS_ANTIGUO = '$HOME/tandas';
    const MESA_EN_3D = ['mesaX0', 'mesaY0', 'mesaLargo', 'mesaAncho', 'mesaZ', 'mesaGiro'];   // orden de HOME:/mesa.csv
    const ESPERA_ULTIMOS_MS = 2000;      // tras el ultimo cambio de un ajuste se reescribe ultimos_ajustes.csv
    let temporizadorUltimos = null;
    let irOcupado = false;               // se esta pidiendo o haciendo una orden de Ir a punto
    let modoIr = false;                  // tercer modo (junto a Simulacion y Real): solo de la pantalla, no se escribe en RAPID

    // ---------------------------------------------------------------- carpeta de datos (la de la app, en el controlador)
    const carpetaUsada = {};             // 'ajustes' | 'tandas' -> {dir, antigua, motivo}

    // RWS solo crea el ultimo nivel de una ruta: se crean uno a uno los que falten ($HOME/WebApps/CajaPinza/datos/parametros...).
    async function asegurarCarpeta(ruta) {
        const partes = ruta.split('/');
        let actual = partes[0];
        for (let i = 1; i < partes.length; i++) {
            actual += '/' + partes[i];
            try { await rws.FileSystem.getDirectory(actual); } catch (err) { await rws.FileSystem.createDirectory(actual); }
        }
    }

    // La carpeta donde se escribe: la nueva (dentro de la app) y, si ahi no se puede, la de antes. Si tampoco, el error sube a quien guarda.
    async function carpetaDe(clave, nueva, antigua) {
        if (carpetaUsada[clave]) { return carpetaUsada[clave]; }
        let uso;
        try {
            await asegurarCarpeta(nueva);
            uso = {dir: nueva, antigua: false, motivo: ''};
        } catch (err) {
            await asegurarCarpeta(antigua);
            uso = {dir: antigua, antigua: true, motivo: textoError(err)};
        }
        carpetaUsada[clave] = uso;
        return uso;
    }

    // ---------------------------------------------------------------- utilidades
    function $(id) { return document.getElementById(id); }

    function poner(id, texto) {
        const el = $(id);
        if (el && el.textContent !== texto) { el.textContent = texto; }
    }

    function clase(id, nombre, activa) {
        const el = $(id);
        if (el) { el.classList.toggle(nombre, !!activa); }
    }

    function reconstruir(id, firma, construir) {
        if (ultimo[id] === firma) { return false; }
        ultimo[id] = firma;
        const cont = $(id);
        cont.textContent = '';
        construir(cont);
        return true;
    }

    function textoError(err) {
        if (typeof err === 'string') { return err; }
        if (err && err.message) { return String(err.message); }
        try { return JSON.stringify(err); } catch (e) { return String(err); }
    }

    function avisarError(titulo, err) {
        const t = textoError(err);
        const lineas = [titulo + '.', t];
        if (/mastership/i.test(t)) {
            lineas.push('Otro cliente tiene el acceso de escritura a RAPID (RobotStudio con Request Write Access, por ejemplo). Suéltalo y vuelve a probar.');
        }
        const P = FPComponents.Popup_A;
        P.message('Error', lineas, null, P.STYLE ? P.STYLE.DANGER : null);
    }

    // ---------------------------------------------------------------- escritura en RAPID
    // Las escrituras van de una en una: cada setValue pide y suelta la mastership de RAPID.
    function enCola(tarea) {
        const siguiente = cola.then(tarea);
        cola = siguiente.catch(function () { /* la cola sigue aunque una tarea falle */ });
        return siguiente;
    }

    function escribir(nombre, valor) {
        enVuelo[nombre] = (enVuelo[nombre] || 0) + 1;   // mientras tanto, una lectura no pisa el valor nuevo
        const terminar = function () {
            enVuelo[nombre] -= 1;
            if (enVuelo[nombre] <= 0) { delete enVuelo[nombre]; }
        };
        return enCola(function () {
            const d = datos[nombre];
            if (!d) { return Promise.reject(new Error('No encuentro ' + nombre + ' en RAPID.')); }
            return d.setValue(valor);
        }).then(terminar, function (err) {
            terminar();
            throw err;
        });
    }

    // Ajuste de la tanda: se ve al instante y se escribe 300 ms despues del ultimo toque.
    function ajustar(nombre, valor) {
        if (estado.faltan.indexOf(nombre) >= 0) {   // no se ensena como puesto algo que RAPID no tiene
            avisarError('No puedo cambiar ' + nombre, new Error('RAPID no la tiene (todavía): carga el MOD_CajaPinza nuevo en T_ROB1 y T_COM.'));
            pedirPintar();
            return;
        }
        if (L.VARIABLES[nombre].tipo === 'bool') { valor = L.aBool(valor); }   // un ajuste de modo con 1/0 sobre un bool de RAPID
        estado[L.VARIABLES[nombre].clave] = valor;
        escrituras[nombre] = valor;
        if (L.AJUSTES.some(function (a) { return a.clave === L.VARIABLES[nombre].clave; })) { programarUltimosAjustes(); }
        pedirPintar();
        clearTimeout(temporizador);
        temporizador = setTimeout(volcarEscrituras, RETARDO_ESCRITURA_MS);
    }

    // ultimos_ajustes.csv (en la carpeta de ficheros de la app): lo ultimo que se uso, escrito solo 2 s despues del ultimo cambio.
    function programarUltimosAjustes() {
        clearTimeout(temporizadorUltimos);
        temporizadorUltimos = setTimeout(guardarUltimosAjustes, ESPERA_ULTIMOS_MS);
    }

    async function guardarUltimosAjustes() {
        temporizadorUltimos = null;
        let textoUltimos;
        try {
            const uso = await carpetaDe('ajustes', DIR_AJUSTES, DIR_AJUSTES_ANTIGUO);
            const fichero = rws.FileSystem.createFileObject(uso.dir + '/ultimos_ajustes.csv');
            fichero.setContents(L.textoUltimosAjustes(estado, L.fechaLocal(Date.now())));
            await fichero.save(true);
            textoUltimos = 'Últimos ajustes guardados solos en ' + uso.dir + '/ultimos_ajustes.csv (' + L.fechaLocal(Date.now()).slice(11) + ').';
        } catch (err) {
            textoUltimos = 'No he podido guardar los últimos ajustes: ' + textoError(err);
        }
        try { poner('par-ultimos', textoUltimos); } catch (err) { /* la pantalla ya no esta */ }
    }

    function volcarEscrituras() {
        clearTimeout(temporizador);
        temporizador = null;
        const lote = escrituras;
        escrituras = {};
        const nombres = Object.keys(lote);
        const escritas = nombres.map(function (nombre) {
            return escribir(nombre, lote[nombre]).then(function () { refrescar(); return true; }, function (err) {
                avisarError('No he podido guardar ' + nombre + ' en RAPID', err);
                refrescar();
                return false;
            });
        });
        if (nombres.some(function (n) { return MESA_EN_3D.indexOf(n) >= 0; })) {
            Promise.all(escritas).then(function (ok) { if (ok.every(Boolean)) { escribirMesa3d(); } });
        }
    }

    // El 3D de RobotStudio dibuja la mesa de HOME:/mesa.csv. RAPID lo escribe con el programa en marcha; con el programa parado
    // (al acabar una tanda) no hay quien lo haga, asi que la app lo escribe tambien, con el mismo formato.
    async function escribirMesa3d() {
        if (!estado.modoSimulacion) { return; }
        try {
            const fichero = rws.FileSystem.createFileObject('$HOME/mesa.csv');
            fichero.setContents(MESA_EN_3D.map(function (n) { return Number(estado[L.VARIABLES[n].clave]).toFixed(1); }).join(';'));
            await fichero.save(true);
        } catch (err) {
            avisarError('No he podido redibujar la mesa en el 3D', err);
        }
    }

    // Orden (INICIAR, CAJA EN POSICION): un TRUE que RAPID devuelve a FALSE al usarlo.
    function orden(nombre, clave) {
        volcarEscrituras();   // los ajustes pendientes llegan antes que la orden
        bloqueo[clave] = estado.fase;
        setTimeout(function () { bloqueo[clave] = null; pedirPintar(); }, BLOQUEO_MAX_MS);
        pedirPintar();
        return escribir(nombre, true).catch(function (err) {
            bloqueo[clave] = null;
            pedirPintar();
            avisarError('No he podido enviar la orden a RAPID', err);
        });
    }

    // ---------------------------------------------------------------- lectura de RAPID
    function recibir(nombre, bruto) {
        if (Object.prototype.hasOwnProperty.call(escrituras, nombre) || enVuelo[nombre]) { return; }
        L.aplicarVariable(estado, nombre, bruto);
        estado.rws = true;
        pedirPintar();
    }

    async function abrirVariable(nombre) {
        const def = L.VARIABLES[nombre];
        const d = await rws.Rapid.getData(L.TAREA, L.MODULO, nombre);
        await d.fetch();   // si el simbolo no existe en RAPID, falla aqui
        if (def.lee !== false) {
            L.aplicarVariable(estado, nombre, await d.getRawValue());
            d.addCallbackOnChanged(function (bruto) { recibir(nombre, bruto); });
            await d.subscribe(false);
        }
        datos[nombre] = d;
        return def.lee !== false;
    }

    // Nombre de cada senal que lee la app: las de la pinza son las que se configuran en la tarjeta Pinza (modo tecnico).
    const CLAVES_SENAL = ['sensor', 'cinta', 'pinzaCerrar', 'pinzaCerrada', 'pinzaAbrir'];

    function nombreSenal(clave) {
        const n = estado.senalesPinza;
        if (clave === 'pinzaCerrar') { return n.cerrar; }
        if (clave === 'pinzaCerrada') { return n.confirmacion; }
        if (clave === 'pinzaAbrir') { return n.abrir; }
        return L.SENALES[clave];
    }

    async function abrirSenal(clave, nombre) {
        const s = await rws.IO.getSignal(nombre);
        L.ponerSenal(estado, clave, L.aNum(await s.getValue(), 0) !== 0, Date.now());
        s.addCallbackOnChanged(function (valor) {
            if (senales[clave] !== s) { return; }   // una suscripcion de antes de cambiar el nombre de la senal
            L.ponerSenal(estado, clave, L.aNum(valor, 0) !== 0, Date.now());
            pedirPintar();
        });
        await s.subscribe(false);
        senales[clave] = s;
    }

    // Cambia la senal que se lee en `clave` (al cambiar su nombre): suelta la anterior y abre la nueva. true si se pudo leer.
    async function reabrirSenal(clave) {
        const vieja = senales[clave];
        delete senales[clave];
        estado.senales[clave] = null;
        if (vieja && typeof vieja.unsubscribe === 'function') { try { await vieja.unsubscribe(); } catch (err) { /* ya no avisa */ } }
        const nombre = nombreSenal(clave);
        let leida = false;
        if (nombre) {
            try { await abrirSenal(clave, nombre); leida = true; } catch (err) { console.warn('CajaPinza: no puedo leer la senal ' + nombre, err); }
        }
        pedirPintar();
        return leida;
    }

    async function abrirEjecucion() {
        try {
            estado.ejecucion = L.normalizarEjecucion(await rws.Rapid.getExecutionState());
        } catch (err) { console.warn('CajaPinza: no leo el estado de ejecucion', err); }
        try {
            const monitor = rws.Rapid.getMonitor(rws.Rapid.MonitorResources.execution);
            monitor.addCallbackOnChanged(function (valor) {
                estado.ejecucion = L.normalizarEjecucion(valor);
                pedirPintar();
            });
            await monitor.subscribe(false);
        } catch (err) { console.warn('CajaPinza: no puedo suscribirme a la ejecucion', err); }
    }

    async function conectar() {
        const faltan = [];
        let leidas = 0;
        const nombres = Object.keys(L.VARIABLES);
        for (let i = 0; i < nombres.length; i++) {
            try {
                if (await abrirVariable(nombres[i])) { leidas++; }
            } catch (err) {
                faltan.push(nombres[i]);
                console.warn('CajaPinza: no puedo abrir ' + nombres[i], err);
            }
        }
        estado.faltan = faltan;
        estado.rws = leidas > 0;
        pedirPintar();

        cargarSenalesPinza();
        for (let i = 0; i < CLAVES_SENAL.length; i++) {
            const nombre = nombreSenal(CLAVES_SENAL[i]);
            if (!nombre) { continue; }
            try { await abrirSenal(CLAVES_SENAL[i], nombre); } catch (err) {
                console.warn('CajaPinza: no puedo leer la senal ' + nombre, err);
            }
        }
        await abrirEjecucion();
        pintar();
        document.body.setAttribute('data-rws', estado.rws ? 'listo' : 'sin-conexion');   // las pruebas esperan a esto
        setInterval(refrescar, REFRESCO_MS);
    }

    // Lectura completa cada REFRESCO_MS: red de seguridad por si una suscripcion no avisa.
    async function refrescar() {
        if (refrescando) { return; }
        refrescando = true;
        try {
            // Las que faltaban se vuelven a buscar: el modulo puede haberse cargado con la app ya abierta.
            const faltaban = estado.faltan.slice();
            for (let i = 0; i < faltaban.length; i++) {
                try {
                    await abrirVariable(faltaban[i]);
                    estado.faltan = estado.faltan.filter(function (n) { return n !== faltaban[i]; });
                } catch (err) { /* sigue sin estar */ }
            }
            let alguna = false;
            const nombres = Object.keys(datos);
            for (let i = 0; i < nombres.length; i++) {
                const nombre = nombres[i];
                if (L.VARIABLES[nombre].lee === false) { continue; }
                try {
                    await datos[nombre].fetch();
                    alguna = true;
                    recibir(nombre, await datos[nombre].getRawValue());
                } catch (err) { /* se cuenta como fallo de lectura */ }
            }
            const claves = Object.keys(senales);
            for (let i = 0; i < claves.length; i++) {
                try { L.ponerSenal(estado, claves[i], L.aNum(await senales[claves[i]].getValue(), 0) !== 0, Date.now()); } catch (err) { /* sin dato */ }
            }
            try { estado.ejecucion = L.normalizarEjecucion(await rws.Rapid.getExecutionState()); } catch (err) { /* sin dato */ }
            if (nombres.length > 0) { estado.rws = alguna; }
            pedirPintar();
        } finally {
            refrescando = false;
        }
    }

    // ---------------------------------------------------------------- pantalla
    function pedirPintar() {
        if (pintarPedido) { return; }
        pintarPedido = true;
        setTimeout(function () {
            pintarPedido = false;
            pintar();
        }, 0);
    }

    function pintar() {
        // una orden deja de bloquear su boton en cuanto RAPID cambia de fase
        ['iniciar', 'caja', 'mano'].forEach(function (k) { if (bloqueo[k] !== null && bloqueo[k] !== estado.fase) { bloqueo[k] = null; } });
        const v = L.calcularVista(estado);
        seguirTanda(v);
        pintarCabecera(v);
        pintarPerfil();
        pintarMomento(v);
        pintarResumen();
        pintarAjustes(v);
        pintarCaja(v);
        pintarMesa(v);
        pintarParametros(v);
        pintarTomar(v);
        pintarIr();
        pintarAvisos(v);
    }

    function pintarCabecera(v) {
        reconstruir('chips', v.chips.map(function (c) { return c.id + c.valor + c.tono; }).join('|'), function (cont) {
            v.chips.forEach(function (c) {
                const s = document.createElement('span');
                s.className = 'chip tono-' + c.tono;
                const b = document.createElement('b');
                b.textContent = c.texto;
                s.appendChild(b);
                s.appendChild(document.createTextNode(c.valor));
                cont.appendChild(s);
            });
        });
    }

    // ---------------------------------------------------------------- modo tecnico, resumen e historial
    function pintarPerfil() {
        // una tanda en marcha (o la que ya estaba cuando se abrio la app) saca del modo Ir a punto: ahi no se mueve nada mas
        const activa = (estado.fase >= L.FASES.A_SEGURA && estado.fase <= L.FASES.VUELTA) || estado.fase === L.FASES.MIDIENDO;
        if (modoIr && activa) { modoIr = false; }
        document.body.setAttribute('data-perfil', perfil);
        document.body.setAttribute('data-modo', estado.modoSimulacion && !modoIr ? 'sim' : 'real');   // ambar: el robot se mueve de verdad
        document.body.setAttribute('data-ir', modoIr ? 'si' : 'no');
        const mueve = !estado.modoSimulacion || modoIr;
        $('banda-modo').hidden = !mueve;
        $('marca-real').hidden = !mueve;
        poner('banda-modo', modoIr ? 'IR A PUNTO · el robot se mueve de verdad al pulsar IR AL PUNTO' : 'MODO REAL · el robot mueve cajas de verdad');
        poner('marca-real', modoIr ? 'IR A PUNTO' : 'MODO REAL');
        poner('titulo-ajustes', modoIr ? 'Ir a un punto' : 'Ajustes de la tanda');
    }

    // Sigue la tanda para el resumen: cuando empieza, cuando acaba y las incidencias de la pinza.
    function seguirTanda(v) {
        const fase = estado.fase;
        const activa = (fase >= L.FASES.A_SEGURA && fase <= L.FASES.VUELTA) || fase === L.FASES.MIDIENDO;
        if (activa && (resumen === null || resumen.resultado !== null)) {
            // tanda nueva; si la app se abrio con una tanda ya en marcha, no se sabe a que hora empezo
            resumen = L.nuevoResumen(inicioPendiente, v.caja.total);
            inicioPendiente = null;
        }
        if (resumen !== null && resumen.resultado === null) {
            if (v.pinza.titulo !== ultimoTituloPinza) {
                if (v.pinza.titulo === 'SIN CONFIRMACIÓN') { resumen = L.marcarIncidencia(resumen, 'sinConfirmacion'); }
                if (v.pinza.titulo === 'SIN LECTURA') { resumen = L.marcarIncidencia(resumen, 'sinLectura'); }
            }
            if (fase === L.FASES.FIN) { cerrarTanda('terminada', ''); }
            else if (fase === L.FASES.MESA_LLENA) { cerrarTanda('mesa llena', 'la última caja se queda en la cinta'); }
            else if (fase === L.FASES.ERROR) { cerrarTanda('error', estado.mensaje); }
            else if (fase === L.FASES.PARADO || fase === L.FASES.ESPERA_INICIAR) { cerrarTanda('abortada', 'RAPID volvió al principio'); }
        }
        ultimoTituloPinza = v.pinza.titulo;
    }

    // Cierra el resumen y lo anota en el historial del controlador.
    function cerrarTanda(resultado, motivo) {
        resumen = L.cerrarResumen(resumen, resultado, Date.now(), motivo);
        const cerrado = resumen;
        guardarHistorial(L.filaHistorial(cerrado, estado)).then(function (texto) {
            if (resumen === cerrado) { resumen = Object.assign({}, cerrado, {guardado: texto}); pedirPintar(); }
        });
    }

    // Anota la tanda en tandas/historial.csv de la carpeta de datos de la app, una linea por tanda. Devuelve el texto para la pantalla.
    async function guardarHistorial(fila) {
        let ruta = DIR_TANDAS + '/historial.csv';
        try {
            ruta = (await carpetaDe('tandas', DIR_TANDAS, DIR_TANDAS_ANTIGUO)).dir + '/historial.csv';
            const fichero = rws.FileSystem.createFileObject(ruta);
            let anterior = '';
            if (await fichero.fileExists()) { anterior = (await (await rws.FileSystem.getFile(ruta)).getContents()) || ''; }
            const base = anterior.trim() === '' ? L.CABECERA_HISTORIAL + '\n' : anterior.replace(/\s*$/, '\n');
            fichero.setContents(base + fila + '\n');
            await fichero.save(true);
            return 'Anotada en ' + ruta + '.';
        } catch (err) {
            return 'No he podido anotarla en ' + ruta + ': ' + textoError(err);
        }
    }

    // El resumen sustituye a los pasos cuando la tanda ha acabado (si se prepara la siguiente, se quita).
    function pintarResumen() {
        const v = L.vistaResumen(resumen, estado);
        const mostrar = v.visible && estado.fase !== L.FASES.ESPERA_INICIAR;
        const tarjeta = $('resumen-tanda');
        tarjeta.hidden = !mostrar;
        $('pasos').hidden = mostrar;
        if (!mostrar) { return; }
        tarjeta.className = 'resumen-tanda tono-' + v.tono;
        poner('resumen-titulo', v.titulo);
        reconstruir('resumen-datos', JSON.stringify(v.filas), function (dl) {
            v.filas.forEach(function (f) {
                const nombre = document.createElement('dt');
                nombre.textContent = f.nombre;
                const valor = document.createElement('dd');
                valor.textContent = f.valor;
                dl.appendChild(nombre);
                dl.appendChild(valor);
            });
        });
        poner('resumen-historial', resumen.guardado || 'Anotando la tanda en el historial…');
    }

    function pintarMomento(v) {
        $('banner').className = 'banner tono-' + v.banner.tono;
        poner('banner-titulo', v.banner.titulo);
        poner('banner-detalle', v.banner.detalle);
        $('progreso-barra').style.width = Math.round(v.progreso * 100) + '%';
        const pinza = v.pinza;
        $('pinza').className = 'pinza tono-' + pinza.tono;
        poner('pinza-titulo', pinza.titulo);
        poner('pinza-detalle', pinza.detalle);
        poner('pinza-resumen', pinza.resumen);
        $('pinza-led-orden').className = 'led' + (pinza.orden === true ? ' on' : (pinza.orden === false ? ' off' : ''));
        $('pinza-led-conf').className = 'led' + (pinza.confirmacion === true ? ' on' : (pinza.confirmacion === false ? ' off' : ''));
        poner('pinza-nombre-orden', 'Orden de cerrar (' + pinza.nombres.cerrar + ')');
        poner('pinza-nombre-conf', 'Confirmación (' + pinza.nombres.confirmacion + ')');
        $('pinza-fila-abrir').hidden = pinza.nombres.abrir === '';
        poner('pinza-nombre-abrir', 'Orden de abrir (' + pinza.nombres.abrir + ')');
        $('pinza-led-abrir').className = 'led' + (pinza.abrirSenal === true ? ' on' : (pinza.abrirSenal === false ? ' off' : ''));
        // abrir y cerrar a mano (solo tecnico)
        $('pinza-cerrar').disabled = !pinza.botones.cerrar.habilitado || escribiendoPinza;
        $('pinza-abrir').disabled = !pinza.botones.abrir.habilitado || escribiendoPinza;
        poner('pinza-prueba', pinza.prueba.texto);
        $('pinza-prueba').className = 'pinza-prueba tono-' + pinza.prueba.tono;
        poner('pinza-motivo', pinza.botones.cerrar.habilitado ? '' : pinza.botones.cerrar.motivo);
        if (pinza.esperando && temporizadorPrueba === null) {   // el texto "esperando… 1,2 s" avanza solo
            temporizadorPrueba = setTimeout(function () { temporizadorPrueba = null; pedirPintar(); }, 250);
        }
        poner('caja-texto', v.caja.texto);
        reconstruir('pasos', v.pasos.map(function (p) { return p.id + p.estado; }).join('|'), function (cont) {
            v.pasos.forEach(function (p) {
                const li = document.createElement('li');
                li.className = p.estado;
                li.textContent = p.texto;
                cont.appendChild(li);
            });
        });

        const iniciar = v.botones.iniciar.habilitado && bloqueo.iniciar === null;
        const caja = v.botones.cajaEnPosicion.habilitado && bloqueo.caja === null;
        if (ui.abortar) { ui.abortar.enabled = v.botones.abortar.habilitado && !abortando; }
        if (ui.mensajes) { ui.mensajes.active = estado.mensajes; }
        if (ui.iniciar) { ui.iniciar.enabled = iniciar; ui.iniciar.highlight = iniciar; }
        if (ui.caja) { ui.caja.enabled = caja; ui.caja.highlight = caja; }
        poner('motivo-iniciar', v.botones.iniciar.habilitado ? '' : v.botones.iniciar.motivo);
        poner('motivo-caja', v.botones.cajaEnPosicion.habilitado ? '' : v.botones.cajaEnPosicion.motivo);
    }

    // Cajas a mano: los campos de la siguiente caja y los dos botones.
    function pintarMano(v) {
        $('bloque-mano').hidden = !v.mano.visible || modoIr;
        v.mano.campos.forEach(function (c) {
            const campo = ui.mano && ui.mano[c.clave];
            if (campo && campo.text !== String(c.valor)) { campo.text = String(c.valor); }
        });
        $('mano-poner').disabled = !v.mano.puede || bloqueo.mano !== null;
        $('mano-fin').disabled = !v.mano.puede || bloqueo.mano !== null;
        poner('mano-motivo', v.mano.motivo);
        poner('mano-altura', v.mano.altura.texto);
        clase('mano-altura', 'mala', v.mano.altura.mala);
    }

    // orden: 1 = viene esta caja, 2 = no vienen mas.
    function ordenMano(n) {
        if (!L.calcularVista(estado).mano.puede || bloqueo.mano !== null) { return; }
        volcarEscrituras();   // las medidas llegan antes que la orden
        bloqueo.mano = estado.fase;
        setTimeout(function () { bloqueo.mano = null; pedirPintar(); }, BLOQUEO_MAX_MS);
        pedirPintar();
        escribir('hmiManoOrden', n).catch(function (err) {
            bloqueo.mano = null;
            pedirPintar();
            avisarError('No he podido enviar la caja a RAPID', err);
        });
    }

    function pintarAjustes(v) {
        const a = v.ajustes;
        const t = a.tanda;
        $('fila-tanda').hidden = false;
        $('fila-cajas').hidden = t.llenar;
        $('nota-capacidad').hidden = t.llenar;
        $('fila-quien').hidden = !t.sim;
        clase('tanda-llenar', 'activo', t.llenar);
        clase('tanda-fija', 'activo', !t.llenar);
        clase('cajas-auto', 'activo', !t.aMano);
        clase('cajas-mano', 'activo', t.aMano);
        ['tanda-llenar', 'tanda-fija', 'cajas-auto', 'cajas-mano'].forEach(function (id) { $(id).disabled = !t.editable; });
        pintarMano(v);
        poner('c-valor', String(a.nCajas.valor));
        $('c-menos10').disabled = !t.editable || a.nCajas.valor <= 1;
        $('c-menos').disabled = !a.nCajas.menosHabil;
        $('c-mas').disabled = !a.nCajas.masHabil;
        $('c-mas10').disabled = !t.editable || a.nCajas.valor >= a.nCajas.max;

        clase('modo-sim', 'activo', a.modo === 'sim' && !modoIr);
        clase('modo-real', 'activo', a.modo === 'real' && !modoIr);
        clase('modo-ir', 'activo', modoIr);
        clase('modo-real', 'real', true);
        clase('modo-ir', 'real', true);
        $('modo-sim').disabled = !a.editable;
        $('modo-real').disabled = !a.editable;
        $('modo-ir').disabled = !a.editable;

        const sim = a.modo === 'sim' && !t.aMano;
        $('fila-giro').hidden = !sim;   // en real el giro lo da la camara; a mano, el usuario
        clase('giro-azar', 'activo', a.giro.modo === 'azar');
        clase('giro-fijo', 'activo', a.giro.modo === 'fijo');
        $('giro-azar').disabled = !a.giro.editable;
        $('giro-fijo').disabled = !a.giro.editable;
        $('giro-opciones').hidden = !(sim && a.giro.modo === 'fijo');
        $('fila-semilla').hidden = !(sim && a.giro.modo === 'azar');
        poner('semilla', '(' + a.giro.semilla + ')');
        $('nueva-semilla').disabled = !a.giro.editable;
        a.giro.opciones.forEach(function (o) {
            const b = $('giro-' + o.indice);
            if (b) {
                b.classList.toggle('activo', a.giro.indice === o.indice);
                b.disabled = !a.giro.editable;
            }
        });
        poner('nota-giro', a.giro.nota);
        poner('nota-capacidad', a.nCajas.nota);
        clase('nota-capacidad', 'mala', a.nCajas.sobra);

        if (ui.confirmar) {
            ui.confirmar.active = a.confirmar.valor;
            ui.confirmar.enabled = a.confirmar.editable;
        }
        poner('nota-confirmar', a.confirmar.nota);
        poner('nota-ajustes', a.editable ? '' : a.motivo);
    }

    function pintarCaja(v) {
        const o = v.orientacion;
        poner('orient-texto', o.texto);
        poner('orient-etiqueta', o.etiqueta);
        poner('orient-medidas', o.medidas ? 'Medidas: ' + o.medidas : '');
        poner('g-rapid', o.textoRapid);
        poner('g-pc', o.textoPc);
        const sello = $('g-ok');
        sello.textContent = o.coincide === true ? '✓ coincide' : (o.coincide === false ? '✗ distinto' : '');
        sello.className = 'sello' + (o.coincide === true ? ' ok' : (o.coincide === false ? ' mal' : ''));

        const grupo = $('svg-caja-grupo');
        if (o.puntos === null) {
            grupo.setAttribute('visibility', 'hidden');
            $('svg-vacio').setAttribute('visibility', 'visible');
        } else {
            grupo.setAttribute('visibility', 'visible');
            $('svg-vacio').setAttribute('visibility', 'hidden');
            $('svg-poligono').setAttribute('points', o.puntos.map(function (p) { return p[0] + ',' + p[1]; }).join(' '));
            const a = o.giro * Math.PI / 180;
            $('svg-eje-x').setAttribute('x2', String(Math.round((120 + Math.cos(a) * 72) * 100) / 100));
            $('svg-eje-x').setAttribute('y2', String(Math.round((120 - Math.sin(a) * 72) * 100) / 100));
        }

        const sinGiros = v.mano.visible ? 'El giro de cada caja lo pones tú.' : 'En real el giro lo da la cámara.';
        const firmaGiros = v.giros.map(function (g) { return g.n + g.texto + g.estado; }).join('|') || sinGiros;
        if (reconstruir('lista-giros', firmaGiros, function (cont) {
            if (v.giros.length === 0) {
                const li = document.createElement('li');
                li.className = 'vacio';
                li.textContent = sinGiros;
                cont.appendChild(li);
            }
            v.giros.forEach(function (g) {
                const li = document.createElement('li');
                li.className = g.estado;
                const n = document.createElement('b');
                n.textContent = String(g.n);
                li.appendChild(n);
                li.appendChild(document.createTextNode(g.texto));
                cont.appendChild(li);
            });
        })) {
            const actual = $('lista-giros').querySelector('li.actual');
            if (actual) { $('lista-giros').scrollTop = Math.max(0, actual.offsetTop - 40); }
        }

        reconstruir('senales', v.senales.map(function (s) { return s.id + s.valor; }).join('|'), function (cont) {
            v.senales.forEach(function (s) {
                const li = document.createElement('li');
                const led = document.createElement('span');
                led.className = 'led' + (s.valor === true ? ' on' : (s.valor === false ? ' off' : ''));
                li.appendChild(led);
                li.appendChild(document.createTextNode(s.texto));
                cont.appendChild(li);
            });
        });
    }

    const SVG = 'http://www.w3.org/2000/svg';

    function elementoSvg(nombre, atributos, texto) {
        const el = document.createElementNS(SVG, nombre);
        Object.keys(atributos).forEach(function (k) { el.setAttribute(k, String(atributos[k])); });
        if (texto !== undefined) { el.textContent = texto; }
        return el;
    }

    // La mesa vista desde arriba: la zona, la base del robot, el lado por el que entran las cajas y los huecos.
    function dibujarMesa(m) {
        const g = m.geometria;
        const firma = JSON.stringify(g) + JSON.stringify(m.zona) + m.huecos.map(function (h) { return h.estado + h.n; }).join(',');
        reconstruir('svg-mesa', firma, function (svg) {
            svg.setAttribute('viewBox', '0 0 ' + g.ancho + ' ' + g.alto);
            svg.appendChild(elementoSvg('rect', {x: g.zona.x, y: g.zona.y, width: g.zona.w, height: g.zona.h, 'class': 'mesa-zona'}));
            g.inalcanzable.forEach(function (t) {   // lo que el robot no alcanza con la caja de referencia
                svg.appendChild(elementoSvg('rect', {x: t.x, y: t.y, width: t.w, height: t.h, 'class': 'mesa-rojo'}));
            });
            m.huecos.forEach(function (h, i) {
                const caja = g.huecos[i];
                svg.appendChild(elementoSvg('rect', {x: caja.x, y: caja.y, width: caja.w, height: caja.h, rx: 2, 'class': 'hueco hueco-' + h.estado}));
                svg.appendChild(elementoSvg('text', {x: caja.cx, y: caja.cy + 4, 'class': 'hueco-numero'}, String(h.n)));
            });
            // cotas de la zona: largo (x) y ancho (y)
            svg.appendChild(elementoSvg('text', {x: g.zona.x + g.zona.w / 2, y: g.zona.y - 4, 'class': 'mesa-texto', 'text-anchor': 'middle'},
                'largo ' + m.zona.largo + ' mm (x)'));
            svg.appendChild(elementoSvg('text', {x: g.zona.x - 4, y: g.zona.y + g.zona.h / 2, 'class': 'mesa-texto', 'text-anchor': 'middle',
                transform: 'rotate(-90 ' + (g.zona.x - 4) + ' ' + (g.zona.y + g.zona.h / 2) + ')'}, 'ancho ' + m.zona.ancho + ' mm (y)'));
            svg.appendChild(elementoSvg('circle', {cx: g.esquina.x, cy: g.esquina.y, r: 4, 'class': 'mesa-base'}));
            svg.appendChild(elementoSvg('text', {x: g.esquina.x + (g.esquina.x > g.zona.x + g.zona.w / 2 ? -7 : 7), y: g.esquina.y + (g.esquina.y > g.zona.y + g.zona.h / 2 ? -6 : 14),
                'class': 'mesa-texto', 'text-anchor': g.esquina.x > g.zona.x + g.zona.w / 2 ? 'end' : 'start'},
                'esquina (' + m.zona.x0 + ', ' + m.zona.y0 + ')'));
            // entrada: las cajas llegan por el lado +x de la zona y se deslizan hacia -x
            const xe = g.zona.x + g.zona.w;
            svg.appendChild(elementoSvg('path', {d: 'M' + (xe + 70) + ' ' + (g.zona.y + 14) + ' L' + (xe + 6) + ' ' + (g.zona.y + 14)
                + ' M' + (xe + 14) + ' ' + (g.zona.y + 8) + ' L' + (xe + 6) + ' ' + (g.zona.y + 14) + ' L' + (xe + 14) + ' ' + (g.zona.y + 20),
                'class': 'mesa-entrada'}));
            svg.appendChild(elementoSvg('text', {x: xe + 72, y: g.zona.y + 18, 'class': 'mesa-texto'}, 'entrada'));
            // base del robot y ejes
            svg.appendChild(elementoSvg('circle', {cx: g.base.x, cy: g.base.y, r: 7, 'class': 'mesa-base'}));
            svg.appendChild(elementoSvg('text', {x: g.base.x + 11, y: g.base.y + 4, 'class': 'mesa-texto'}, 'base del robot'));
            svg.appendChild(elementoSvg('path', {d: 'M14 ' + (g.alto - 14) + ' L64 ' + (g.alto - 14) + ' M58 ' + (g.alto - 19) + ' L64 ' + (g.alto - 14)
                + ' L58 ' + (g.alto - 9) + ' M14 ' + (g.alto - 14) + ' L14 ' + (g.alto - 64) + ' M9 ' + (g.alto - 58) + ' L14 ' + (g.alto - 64)
                + ' L19 ' + (g.alto - 58), 'class': 'mesa-eje'}));
            svg.appendChild(elementoSvg('text', {x: 68, y: g.alto - 10, 'class': 'mesa-texto'}, 'x'));
            svg.appendChild(elementoSvg('text', {x: 20, y: g.alto - 66, 'class': 'mesa-texto'}, 'y'));
        });
    }

    const SENTIDOS = [['sent-x-mas', 'mesaLargo', 1, 'x'], ['sent-x-menos', 'mesaLargo', -1, 'x'], ['sent-y-mas', 'mesaAncho', 1, 'y'],
        ['sent-y-menos', 'mesaAncho', -1, 'y']];

    function mesaEditable(m, clave) { return m.editable || (m.tamanoEditable && (clave === 'mesaLargo' || clave === 'mesaAncho')); }

    function pintarMesa(v) {
        const m = v.mesa;
        SENTIDOS.forEach(function (d) {
            clase(d[0], 'elegido', m.sentido[d[3]] === d[2]);
            $(d[0]).disabled = !m.editable;
        });
        m.campos.forEach(function (c) {
            const campo = ui.campos && ui.campos[c.clave];
            if (campo) {
                if (campo.text !== String(c.valor)) { campo.text = String(c.valor); }
                campo.enabled = mesaEditable(m, c.clave);
            }
        });
        if (ui.variables) {
            ui.variables.active = m.cajasVariables;
            ui.variables.enabled = m.editable && estado.modoSimulacion;
        }
        poner('mesa-resumen', m.resumen);
        poner('mesa-limites', m.limites);
        poner('nota-mesa', m.editable ? '' : (m.tamanoEditable ? 'Con la tanda en marcha se pueden cambiar el largo y el ancho: valen desde la siguiente caja.'
            : 'Bloqueado mientras la tanda está en marcha.'));
        poner('nota-giro-mesa', estado.mesaGiro !== 0
            ? 'Con giro distinto de 0 el dibujo y la estimación de la app no giran la zona: el PC reparte con el giro de RAPID.' : '');
        $('mesa-sim').disabled = !m.editable;
        dibujarMesa(m);
    }

    // ---------------------------------------------------------------- ventana Parametros
    function mostrarSeccion(id) {
        L.PARAMETROS.forEach(function (s) {
            $('psec-' + s.id).hidden = s.id !== id;
            clase('pnav-' + s.id, 'activa', s.id === id);
        });
    }

    // El boton ⓘ de cada seccion: para que sirve y que ajustes tiene. Los protegidos piden confirmacion al cambiarlos.
    function explicarSeccion(sec) {
        const P = FPComponents.Popup_A;
        const ajustes = sec.items.filter(function (it) { return it.tipo !== 'lectura'; }).map(function (it) { return it.nombre; });
        const lineas = [sec.ayuda, 'Ajustes: ' + ajustes.join(', ') + '.'];
        const protegidos = sec.items.filter(function (it) { return it.protegido; }).map(function (it) { return it.nombre; });
        if (protegidos.length > 0) { lineas.push('Piden confirmación al cambiarlos: ' + protegidos.join(', ') + '.'); }
        P.message(sec.titulo, lineas, null, P.STYLE ? P.STYLE.INFORMATION : null);
    }

    // Construye las secciones, los campos y los botones de modo a partir de L.PARAMETROS (los campos numericos los crea
    // crearCampo despues, sobre los div in-<clave>).
    function crearParametros() {
        const nav = $('param-nav');
        const contenido = $('param-contenido');
        L.PARAMETROS.forEach(function (sec, indice) {
            const boton = document.createElement('button');
            boton.type = 'button';
            boton.id = 'pnav-' + sec.id;
            boton.className = 'pestana-param' + (indice === 0 ? ' activa' : '');
            boton.textContent = sec.titulo;
            boton.addEventListener('click', function () { mostrarSeccion(sec.id); });
            nav.appendChild(boton);

            const tarjeta = document.createElement('section');
            tarjeta.className = 'tarjeta param-seccion';
            tarjeta.id = 'psec-' + sec.id;
            tarjeta.hidden = indice !== 0;
            const titulo = document.createElement('h2');
            titulo.textContent = sec.titulo;
            const info = document.createElement('button');
            info.type = 'button';
            info.className = 'boton-info';
            info.textContent = 'ⓘ';
            info.title = 'Para qué sirve esta sección';
            info.addEventListener('click', function () { explicarSeccion(sec); });
            titulo.appendChild(info);
            tarjeta.appendChild(titulo);
            const ayuda = document.createElement('p');
            ayuda.className = 'ayuda';
            ayuda.textContent = sec.ayuda;
            tarjeta.appendChild(ayuda);
            if (sec.tomar) { tarjeta.appendChild(crearTomar(sec.tomar)); }
            const rejilla = document.createElement('div');
            rejilla.className = 'param-campos';
            sec.items.forEach(function (it) {
                const caja = document.createElement('div');
                caja.className = 'param-item';
                caja.id = 'pitem-' + it.clave;
                const tipo = it.tipo || 'num';
                if (tipo === 'num') {
                    const campo = document.createElement('div');
                    campo.id = 'in-' + it.clave;
                    campo.className = 'campo-mesa';
                    caja.appendChild(campo);
                } else {
                    const nombre = document.createElement('div');
                    nombre.className = 'param-nombre';
                    nombre.textContent = it.nombre;
                    caja.appendChild(nombre);
                    if (tipo === 'modo') {
                        const grupo = document.createElement('div');
                        grupo.className = 'segmentos';
                        it.opciones.forEach(function (op) {
                            const b = document.createElement('button');
                            b.type = 'button';
                            b.id = 'par-' + it.clave + '-' + op.valor;
                            b.className = 'segmento';
                            b.textContent = op.texto;
                            b.addEventListener('click', function () {
                                if (parametroActivo(it.clave)) { ajustar(it.clave, it.bool ? op.valor === 1 : op.valor); }
                            });
                            grupo.appendChild(b);
                        });
                        caja.appendChild(grupo);
                    } else if (tipo === 'carpeta') {
                        // los botones se hacen al pintar: la lista de carpetas la da el PC y puede cambiar
                        const grupo = document.createElement('div');
                        grupo.className = 'segmentos';
                        grupo.id = 'pcar-' + it.clave;
                        caja.appendChild(grupo);
                    } else {
                        const lectura = document.createElement('div');
                        lectura.id = 'plect-' + it.clave;
                        lectura.className = 'param-lectura';
                        caja.appendChild(lectura);
                    }
                }
                const ayudaItem = document.createElement('div');
                ayudaItem.className = 'param-ayuda';
                ayudaItem.id = 'payuda-' + it.clave;
                ayudaItem.textContent = it.ayuda + (it.protegido ? ' Pide confirmación al cambiarlo.' : '');
                caja.appendChild(ayudaItem);
                const nota = document.createElement('div');
                nota.className = 'param-nota';
                nota.id = 'pnota-' + it.clave;
                caja.appendChild(nota);
                rejilla.appendChild(caja);
            });
            tarjeta.appendChild(rejilla);
            contenido.appendChild(tarjeta);
        });
    }

    // Se puede cambiar ahora (antes de INICIAR o al terminar; y solo si vale en este modo).
    function parametroActivo(clave) {
        const secciones = L.calcularVista(estado).parametros.secciones;
        for (let i = 0; i < secciones.length; i++) {
            for (let k = 0; k < secciones[i].items.length; k++) {
                if (secciones[i].items[k].clave === clave) { return secciones[i].items[k].activo; }
            }
        }
        return false;
    }

    function pintarParametros(v) {
        $('par-cargar').disabled = !v.parametros.editable;
        $('par-defecto').disabled = !v.parametros.editable;
        v.parametros.secciones.forEach(function (s) {
            s.items.forEach(function (it) {
                clase('pitem-' + it.clave, 'inactivo', it.tipo !== 'lectura' && !it.activo);
                poner('pnota-' + it.clave, it.nota || (v.parametros.editable ? '' : 'Bloqueado mientras la tanda está en marcha.'));
                poner('payuda-' + it.clave, it.ayuda + (it.protegido ? ' Pide confirmación al cambiarlo.' : ''));
                if (it.tipo === 'num') {
                    const campo = ui.campos && ui.campos[it.clave];
                    if (campo) {
                        if (campo.text !== String(it.valor)) { campo.text = String(it.valor); }
                        if (campo.desc !== it.nombre) { campo.desc = it.nombre; campo.label = it.nombre + ' (' + (it.unidad || 'mm') + ')'; }   // p. ej. cuerda o agarre bajo la tapa
                        campo.enabled = it.activo;
                    }
                } else if (it.tipo === 'modo') {
                    it.opciones.forEach(function (op) {
                        clase('par-' + it.clave + '-' + op.valor, 'activo', it.valor === op.valor);
                        $('par-' + it.clave + '-' + op.valor).disabled = !it.activo;
                    });
                } else if (it.tipo === 'carpeta') {
                    pintarCarpetas(it);
                } else {
                    poner('plect-' + it.clave, it.texto !== null && it.texto !== undefined ? it.texto : it.valor + ' ' + it.unidad);
                }
            });
        });
    }

    // Botones de la carpeta de fotos: una por cada opcion que da el PC. Se rehacen solo si cambia la lista (cambia con el PC, no al elegir).
    let firmaCarpetas = null;

    function pintarCarpetas(it) {
        const grupo = $('pcar-' + it.clave);
        const firma = it.opciones.map(function (op) { return op.valor + '\u0001' + op.texto; }).join('\u0002');
        if (firma !== firmaCarpetas) {
            firmaCarpetas = firma;
            while (grupo.firstChild) { grupo.removeChild(grupo.firstChild); }
            it.opciones.forEach(function (op, indice) {
                const b = document.createElement('button');
                b.type = 'button';
                b.id = 'par-' + it.clave + '-' + indice;
                b.className = 'segmento';
                b.textContent = op.texto;
                b.addEventListener('click', function () {
                    if (parametroActivo(it.clave)) { ajustar(it.clave, op.valor); }
                });
                grupo.appendChild(b);
            });
        }
        it.opciones.forEach(function (op, indice) {
            clase('par-' + it.clave + '-' + indice, 'activo', it.valor === op.valor);
            $('par-' + it.clave + '-' + indice).disabled = !it.activo;
        });
    }

    // ---------------------------------------------------------------- valores por defecto y fichero CSV de ajustes
    // Los ficheros viven en la carpeta de datos de la app en el controlador (RWS.FileSystem): HOME/WebApps/CajaPinza/datos/parametros. Al cargar o
    // reponer valores se pasa por ajustar(): se escriben en las PERS como cualquier cambio a mano.
    const origenAjustes = {};            // nombre.csv -> carpeta donde esta (la nueva o la de antes)

    function estadoAjustes(texto, nivel) {
        const el = $('par-estado');
        el.textContent = texto;
        el.className = 'param-estado' + (nivel ? ' ' + nivel : '');
    }

    // Los .csv de la carpeta nueva y, despues, los de la de antes ($HOME/parametros) que no esten ya en la nueva.
    async function listarAjustes() {
        Object.keys(origenAjustes).forEach(function (n) { delete origenAjustes[n]; });
        const nombres = [];
        const carpetas = [DIR_AJUSTES, DIR_AJUSTES_ANTIGUO];
        for (let i = 0; i < carpetas.length; i++) {
            try {
                const contenido = await (await rws.FileSystem.getDirectory(carpetas[i])).getContents();
                contenido.files.map(function (f) { return f.name; }).filter(function (n) { return /\.csv$/i.test(n); }).forEach(function (n) {
                    if (nombres.indexOf(n) < 0) { nombres.push(n); origenAjustes[n] = carpetas[i]; }
                });
            } catch (err) { /* la carpeta no existe todavia (se crea al guardar el primero) */ }
        }
        return nombres.sort();
    }

    async function refrescarFicheros() {
        const nombres = await listarAjustes();
        let carpeta;
        try {
            const uso = await carpetaDe('ajustes', DIR_AJUSTES, DIR_AJUSTES_ANTIGUO);
            carpeta = uso.antigua
                ? 'No puedo escribir en la carpeta de la app (' + uso.motivo + '): guardo en ' + uso.dir + '. Ahí no viaja con la app.'
                : 'Los ficheros se guardan en ' + uso.dir + ' (dentro de la carpeta de la app: se copian con ella al controlador y vuelven con ella).';
        } catch (err) {
            carpeta = 'No puedo escribir en el controlador (' + textoError(err) + '): no se guardará ningún fichero.';
        }
        try {
            poner('par-carpeta', carpeta);
            const cont = $('par-ficheros');
            while (cont.firstChild) { cont.removeChild(cont.firstChild); }
            if (nombres.length === 0) {
                const vacio = document.createElement('span');
                vacio.className = 'vacio';
                vacio.textContent = 'Aún no hay ningún fichero guardado.';
                cont.appendChild(vacio);
                return;
            }
            nombres.forEach(function (n) {
                const b = document.createElement('button');
                b.type = 'button';
                b.textContent = n;
                b.addEventListener('click', function () { ui.nombreFichero.text = n.replace(/\.csv$/i, ''); });
                cont.appendChild(b);
            });
        } catch (err) { /* la pantalla ya no esta */ }
    }

    function resumenIgnorados(ignorados) {
        const lista = ignorados.slice(0, 3).map(function (i) { return 'línea ' + i.linea + ' (' + i.texto + '): ' + i.motivo; });
        return lista.join('; ') + (ignorados.length > 3 ? '; …' : '');
    }

    function textoCambios(cambios) {
        const lista = cambios.slice(0, 6).map(function (c) {
            const antes = c.textoAntes !== undefined ? c.textoAntes : c.antes;
            const ahora = c.textoAhora !== undefined ? c.textoAhora : c.ahora;
            return c.nombre + ': ' + antes + ' → ' + ahora + (c.unidad ? ' ' + c.unidad : '');
        });
        return lista.join('; ') + (cambios.length > 6 ? '; …' : '');
    }

    function confirmarYAplicar(titulo, lineas, cambios, mensajeFinal) {
        const P = FPComponents.Popup_A;
        P.confirm(titulo, lineas, function (accion) {
            if (accion !== P.OK) { return; }
            if (!ajustesEditables()) { estadoAjustes('La tanda ha empezado: no se ha cambiado nada.', 'error'); return; }
            cambios.forEach(function (c) { ajustar(c.clave, c.ahora); });
            estadoAjustes(mensajeFinal, 'ok');
        }, P.STYLE ? P.STYLE.WARNING : null);
    }

    function ponerValoresPorDefecto() {
        if (!ajustesEditables()) { return; }
        const r = L.cambiosHacia(estado, L.valoresPorDefecto());
        if (estado.camaraCarpeta !== '') {   // la carpeta de fotos es texto: no va en el CSV, pero "por defecto" es la camara de la celda
            r.cambios.push({clave: 'camaraCarpeta', nombre: 'Fotos de la cámara', unidad: '', antes: estado.camaraCarpeta, ahora: '', protegido: false});
        }
        if (r.cambios.length === 0) { estadoAjustes('Todos los ajustes ya tienen su valor por defecto.', 'ok'); return; }
        const protegidos = r.cambios.filter(function (c) { return c.protegido; });
        const lineas = ['Se pondrán los valores por defecto del módulo en ' + r.cambios.length + ' ajustes (los que has modificado), incluidos la zona de la mesa y la caja de referencia.'];
        if (protegidos.length > 0) { lineas.push('Incluye ajustes protegidos: ' + protegidos.map(function (c) { return c.nombre; }).join(', ') + '.'); }
        lineas.push('Si quieres conservar los valores actuales, guárdalos antes en un fichero. ¿Continuar?');
        confirmarYAplicar('Valores por defecto', lineas, r.cambios, 'Valores por defecto puestos en ' + r.cambios.length + ' ajustes.');
    }

    async function guardarAjustes() {
        const n = L.nombreFicheroValido(ui.nombreFichero.text);
        if (!n.ok) { estadoAjustes(n.motivo, 'error'); return; }
        let ruta = DIR_AJUSTES + '/' + n.nombre + '.csv';
        try {
            ruta = (await carpetaDe('ajustes', DIR_AJUSTES, DIR_AJUSTES_ANTIGUO)).dir + '/' + n.nombre + '.csv';
            const fichero = rws.FileSystem.createFileObject(ruta);
            const existe = await fichero.fileExists();
            const escribir = async function () {
                try {
                    fichero.setContents(L.aCsv(estado));
                    await fichero.save(true);
                    estadoAjustes('Guardado en ' + ruta + ' (' + L.AJUSTES.length + ' ajustes).', 'ok');
                    refrescarFicheros();
                } catch (err) { estadoAjustes('No he podido guardar ' + ruta + ': ' + textoError(err), 'error'); }
            };
            if (!existe) { await escribir(); return; }
            const P = FPComponents.Popup_A;
            P.confirm('Sustituir el fichero', ['Ya existe ' + n.nombre + '.csv.', '¿Sustituirlo por los ajustes actuales?'], function (accion) {
                if (accion === P.OK) { escribir(); }
            }, P.STYLE ? P.STYLE.WARNING : null);
        } catch (err) { estadoAjustes('No he podido guardar ' + ruta + ': ' + textoError(err), 'error'); }
    }

    async function cargarAjustes() {
        if (!ajustesEditables()) { return; }
        const n = L.nombreFicheroValido(ui.nombreFichero.text);
        if (!n.ok) { estadoAjustes(n.motivo, 'error'); return; }
        await listarAjustes();
        const ruta = (origenAjustes[n.nombre + '.csv'] || DIR_AJUSTES) + '/' + n.nombre + '.csv';
        let texto;
        try {
            const fichero = await rws.FileSystem.getFile(ruta);
            texto = await fichero.getContents();
        } catch (err) { estadoAjustes('No encuentro ' + ruta + ': ' + textoError(err), 'error'); return; }
        const r = L.desdeCsv(texto, estado);
        const ignoradas = r.ignorados.length > 0 ? ' Ignoradas ' + r.ignorados.length + ' líneas: ' + resumenIgnorados(r.ignorados) + '.' : '';
        if (r.reconocidos === 0) { estadoAjustes(n.nombre + '.csv no tiene ningún ajuste que pueda cargar.' + ignoradas, 'error'); return; }
        if (r.cambios.length === 0) { estadoAjustes(n.nombre + '.csv: los ' + r.reconocidos + ' ajustes ya valen lo mismo.' + ignoradas, 'ok'); return; }
        const protegidos = r.cambios.filter(function (c) { return c.protegido; });
        const lineas = [n.nombre + '.csv: cambian ' + r.cambios.length + ' de ' + r.reconocidos + ' ajustes.', textoCambios(r.cambios)];
        if (protegidos.length > 0) { lineas.push('Incluye ajustes protegidos: ' + protegidos.map(function (c) { return c.nombre; }).join(', ') + '.'); }
        if (r.ignorados.length > 0) { lineas.push('Se ignoran ' + r.ignorados.length + ' líneas: ' + resumenIgnorados(r.ignorados) + '.'); }
        lineas.push('¿Aplicarlos?');
        confirmarYAplicar('Cargar ' + n.nombre + '.csv', lineas, r.cambios,
            'Cargados ' + r.cambios.length + ' ajustes de ' + ruta + '.' + ignoradas);
    }

    function pintarAvisos(v) {
        const visibles = v.avisos.filter(function (a) { return a.solo !== 'tecnico' || perfil === 'tecnico'; });
        reconstruir('avisos', visibles.map(function (a) { return a.nivel + a.texto; }).join('|'), function (cont) {
            visibles.forEach(function (a) {
                const d = document.createElement('div');
                d.className = 'aviso aviso-' + a.nivel;
                d.textContent = a.texto;
                cont.appendChild(d);
            });
        });
    }

    // ---------------------------------------------------------------- abrir y cerrar la pinza a mano (modo tecnico)
    // Los nombres de las senales se guardan en el navegador del FlexPendant (localStorage) para la siguiente vez; sin almacenamiento, vuelven a los de siempre.
    function cargarSenalesPinza() {
        try {
            const guardado = JSON.parse(window.localStorage.getItem(CLAVE_SENALES));
            if (guardado && typeof guardado === 'object') {
                ['cerrar', 'abrir', 'confirmacion'].forEach(function (k) {
                    if (typeof guardado[k] === 'string' && L.nombreSenalValido(guardado[k], k === 'abrir').ok) { estado.senalesPinza[k] = guardado[k].trim(); }
                });
            }
        } catch (err) { /* sin almacenamiento: valen los de siempre */ }
        if (ui.senalCerrar) {
            ui.senalCerrar.text = estado.senalesPinza.cerrar;
            ui.senalAbrir.text = estado.senalesPinza.abrir;
            ui.senalConf.text = estado.senalesPinza.confirmacion;
        }
    }

    function guardarSenalesPinza() {
        try { window.localStorage.setItem(CLAVE_SENALES, JSON.stringify(estado.senalesPinza)); } catch (err) { /* sin almacenamiento */ }
    }

    function estadoSenales(texto, nivel) {
        const el = $('pinza-senales-estado');
        el.textContent = texto;
        el.className = 'motivo' + (nivel ? ' ' + nivel : '');
    }

    // Cambia el nombre de una senal de la pinza ('cerrar' | 'abrir' | 'confirmacion') y vuelve a leerla.
    async function cambiarSenalPinza(campo, texto) {
        const clave = {cerrar: 'pinzaCerrar', abrir: 'pinzaAbrir', confirmacion: 'pinzaCerrada'}[campo];
        const campoUi = {cerrar: ui.senalCerrar, abrir: ui.senalAbrir, confirmacion: ui.senalConf}[campo];
        const r = L.nombreSenalValido(texto, campo === 'abrir');
        if (!r.ok) {
            estadoSenales(r.motivo, 'error');
            campoUi.text = estado.senalesPinza[campo];
            return;
        }
        estado.senalesPinza[campo] = r.nombre;
        campoUi.text = r.nombre;
        guardarSenalesPinza();
        const leida = await reabrirSenal(clave);
        if (r.nombre === '') { estadoSenales('Sin segunda salida: abrir es poner ' + estado.senalesPinza.cerrar + ' a 0.', 'ok'); }
        else if (leida) { estadoSenales('Leo ' + r.nombre + '.', 'ok'); }
        else { estadoSenales('No encuentro la señal ' + r.nombre + ' en el controlador (o no se puede leer).', 'error'); }
    }

    function pinzaManual(accion) {
        const v = L.calcularVista(estado);
        if (!v.pinza.botones.visible || !v.pinza.botones[accion].habilitado || escribiendoPinza) { return; }
        const P = FPComponents.Popup_A;
        const ordenes = L.ordenesPinza(estado.senalesPinza, accion);
        const lineas = ['Se moverá la pinza: manos fuera.',
            'Se escribirá en el controlador: ' + ordenes.map(function (o) { return o.senal + ' = ' + o.valor; }).join(' y ') + '.',
            estado.confirmarPinza ? 'Medirá lo que tarda en llegar la confirmación (' + estado.senalesPinza.confirmacion + ').'
                : 'confirmarPinza = FALSE: no se espera la confirmación.',
            (accion === 'cerrar' ? '¿Cerrar' : '¿Abrir') + ' la pinza?'];
        P.confirm(accion === 'cerrar' ? 'Cerrar la pinza' : 'Abrir la pinza', lineas, function (acc) {
            if (acc === P.OK) { ejecutarPinza(accion); }
        }, P.STYLE ? P.STYLE.WARNING : null);
    }

    // Escribe las salidas por RWS (setSignalValue): con RAPID parado nadie leeria una PERS, asi que se escribe la senal misma.
    async function ejecutarPinza(accion) {
        if (!ajustesEditables() || escribiendoPinza) { return; }
        escribiendoPinza = true;
        L.empezarPruebaPinza(estado, accion, Date.now());
        pedirPintar();
        const ordenes = L.ordenesPinza(estado.senalesPinza, accion);
        let actual = '';
        try {
            for (let i = 0; i < ordenes.length; i++) {
                actual = ordenes[i].senal;
                await rws.IO.setSignalValue(ordenes[i].senal, ordenes[i].valor);
            }
        } catch (err) {
            const pr = estado.pruebaPinza;
            pr.orden = null;
            pr.sinContar = 0;
            pr.fallo = 'No he podido escribir la señal ' + actual + ': ' + textoError(err)
                + '. El controlador no deja escribirla ahora (modo de funcionamiento, permisos o señal bloqueada).';
        } finally {
            escribiendoPinza = false;
            pedirPintar();
        }
    }

    // ---------------------------------------------------------------- tomar la posicion del robot (modo tecnico, RAPID parado)
    function crearTomar(grupo) {
        const g = L.TOMAR_POSICION[grupo];
        const cont = document.createElement('div');
        const fila = document.createElement('div');
        fila.className = 'fila';
        const boton = document.createElement('button');
        boton.type = 'button';
        boton.id = 'tomar-' + grupo;
        boton.className = 'chip-boton';
        boton.textContent = 'Tomar posición del robot → ' + g.boton;
        boton.addEventListener('click', function () { tomarPosicion(grupo); });
        fila.appendChild(boton);
        cont.appendChild(fila);
        const motivo = document.createElement('div');
        motivo.id = 'tomar-' + grupo + '-motivo';
        motivo.className = 'motivo';
        cont.appendChild(motivo);
        return cont;
    }

    function pintarTomar(v) {
        const libre = perfil === 'tecnico' && v.ajustes.editable;
        Object.keys(L.TOMAR_POSICION).forEach(function (g) {
            const b = $('tomar-' + g);
            if (!b) { return; }
            b.disabled = !libre || tomando;
            poner('tomar-' + g + '-motivo', libre ? (ultimoTomar[g] || '') : (perfil === 'tecnico' ? 'Bloqueado mientras la tanda está en marcha.' : ''));
        });
        Object.keys(L.TOMAR_CAMPO).forEach(function (clave) {
            const b = $('rob-' + clave);
            if (!b) { return; }
            b.disabled = !libre || tomando;
            poner('robtxt-' + clave, libre ? (ultimoTomar['campo-' + clave] || '') : '');
        });
    }

    async function leerRobtarget() {
        const res = await rws.Network.get(L.urlRobtarget());
        const obj = JSON.parse(res.responseText);
        return obj.state[0];
    }

    // Un grupo de tres campos de una vez (botones «Tomar posicion del robot») o un solo campo (boton «Usar X/Y/Z del robot» junto a el): el mismo
    // camino, la misma confirmacion con los numeros delante.
    async function tomarPosicion(grupo) {
        return tomarDelRobot(function (rt) { return L.propuestaPosicion(estado, grupo, rt); }, function (texto) { ultimoTomar[grupo] = texto; });
    }

    async function tomarCampo(clave) {
        return tomarDelRobot(function (rt) { return L.propuestaCampo(estado, clave, rt); }, function (texto) { ultimoTomar['campo-' + clave] = texto; });
    }

    async function tomarDelRobot(proponer, anotar) {
        if (perfil !== 'tecnico' || !ajustesEditables() || tomando) { return; }
        tomando = true;
        pedirPintar();
        let rt;
        try {
            rt = await leerRobtarget();
        } catch (err) {
            tomando = false;
            pedirPintar();
            avisarError('No he podido leer la posición del robot', err);
            return;
        }
        tomando = false;
        pedirPintar();
        const P = FPComponents.Popup_A;
        const r = proponer(rt);
        if (r.cambios.length === 0 && r.fuera.length === 0) {
            P.message('Tomar posición del robot', [r.motivo || 'No he podido leer la posición.'], null, P.STYLE ? P.STYLE.DANGER : null);
            return;
        }
        if (!r.ok) {
            P.message('Posición fuera de margen', ['El TCP está en ' + r.texto + ' (base del robot).',
                'No cabe en: ' + r.fuera.map(function (f) { return f.nombre + ' = ' + f.valor + ' (admite ' + f.min + ' a ' + f.max + ')'; }).join('; ') + '.',
                'No se ha escrito nada.'], null, P.STYLE ? P.STYLE.WARNING : null);
            return;
        }
        const lineas = ['TCP de la pinza (a ' + estado.tcpZ + ' mm de la brida), en la base del robot: ' + r.texto + '.'];
        if (r.aviso) { lineas.push(r.aviso); }
        lineas.push('Se escribirá en ' + r.destino + ': ' + textoCambios(r.cambios) + '.');
        lineas.push('Comprueba antes que el largo de la pinza (tcpZ) es el real. ¿Escribirlo?');
        P.confirm('Tomar posición del robot', lineas, function (accion) {
            if (accion !== P.OK) { return; }
            if (!ajustesEditables()) { anotar('La tanda ha empezado: no se ha cambiado nada.'); pedirPintar(); return; }
            r.cambios.forEach(function (c) { ajustar(c.clave, c.ahora); });
            anotar('Tomada: ' + r.texto + '.');
            pedirPintar();
        }, P.STYLE ? P.STYLE.WARNING : null);
    }

    // ---------------------------------------------------------------- ir a un punto (pestana «Ir a punto»)
    // La app pone irX/irY/irZ/irModo y luego irOrden = 1; RAPID (IrAPunto, mientras espera INICIAR TANDA) mueve el TCP de la pinza y contesta
    // irOrden = 3 (llegado) o 4 (fallo, con irMensaje). Lo que se deja vacio se queda como esta: se lee la posicion justo al pulsar.
    let actualIr = null;                 // lo ultimo que se leyo del TCP {x, y, z}

    function dormir(ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); }

    async function leerTcpActual() {
        const tcp = L.tcpDeRobtarget(await leerRobtarget(), estado.tcpZ);
        if (tcp === null) { throw new Error('RWS no ha dado la posición del robot.'); }
        return tcp;
    }

    function mostrarActualIr(tcp) {
        actualIr = tcp ? {x: tcp.x, y: tcp.y, z: tcp.z} : null;
        try {
            poner('ir-actual', tcp ? 'X = ' + L.textoMm(tcp.x) + ' · Y = ' + L.textoMm(tcp.y) + ' · Z = ' + L.textoMm(tcp.z) + ' mm'
                + (tcp.haciaAbajo ? '' : ' (la pinza no apunta hacia abajo)') : 'sin leer');
        } catch (err) { /* la pantalla ya no esta */ }
    }

    function avisoIr(texto, nivel) {
        try {
            const el = $('ir-aviso');
            el.textContent = texto;
            el.className = 'param-estado' + (nivel ? ' ' + nivel : '');
        } catch (err) { /* la pantalla ya no esta */ }
    }

    async function leerPosicionIr() {
        try {
            mostrarActualIr(await leerTcpActual());
            avisoIr('', '');
        } catch (err) {
            mostrarActualIr(null);
            avisoIr('No he podido leer la posición del robot: ' + textoError(err), 'error');
        }
    }

    // ---- puntos caracteristicos: margen y posicion de la camara se guardan en datos/puntos.csv
    let ajustesPuntos = L.ajustesPuntosPorDefecto();
    const CAMPOS_PUNTOS = {margen: 'irMargen', camX: 'camX', camY: 'camY', camZ: 'camZ'};

    function mostrarAjustesPuntos() {
        Object.keys(CAMPOS_PUNTOS).forEach(function (k) {
            const campo = ui[CAMPOS_PUNTOS[k]];
            if (campo) { campo.text = ajustesPuntos[k] === null ? '' : String(ajustesPuntos[k]); }
        });
    }

    async function cargarPuntos() {
        try {
            const f = await rws.FileSystem.getFile(DIR_DATOS + '/puntos.csv');
            ajustesPuntos = L.desdeCsvPuntos(await f.getContents());
        } catch (err) { /* todavia no se ha guardado: valores por defecto */ }
        mostrarAjustesPuntos();
    }

    async function cambiarAjustePunto() {
        const filas = Object.keys(CAMPOS_PUNTOS).map(function (k) { return k + ';' + ui[CAMPOS_PUNTOS[k]].text; });
        ajustesPuntos = L.desdeCsvPuntos(filas.join('\n'));
        mostrarAjustesPuntos();
        try {
            await asegurarCarpeta(DIR_DATOS);
            const f = rws.FileSystem.createFileObject(DIR_DATOS + '/puntos.csv');
            f.setContents(L.textoCsvPuntos(ajustesPuntos));
            await f.save(true);
        } catch (err) { avisoIr('No he podido guardar el margen y la cámara: ' + textoError(err), 'error'); }
    }

    async function alPulsarPunto(id) {
        if (irOcupado) { return; }
        const puede = L.puedeIrAPunto(estado);
        if (!puede.ok) { avisoIr(puede.motivo, 'error'); return; }
        irOcupado = true;
        pedirPintar();
        let actual = null;
        try {
            actual = await leerTcpActual();
        } catch (err) {
            irOcupado = false;
            avisoIr('No he podido leer la posición del robot: ' + textoError(err), 'error');
            pedirPintar();
            return;
        }
        mostrarActualIr(actual);
        const plan = L.planPunto(id, actual, estado, ajustesPuntos);
        if (!plan.ok) { irOcupado = false; avisoIr(plan.motivo, 'error'); pedirPintar(); return; }
        const P = FPComponents.Popup_A;
        P.confirm('Ir a un punto', plan.lineas, function (accion) {
            if (accion !== P.OK) { irOcupado = false; avisoIr('No se ha movido nada.', ''); pedirPintar(); return; }
            ejecutarPunto(plan);
        }, P.STYLE ? P.STYLE.WARNING : null);
    }

    // Un tramo detras de otro: el siguiente solo se pide si el anterior ha llegado.
    async function ejecutarPunto(plan) {
        let desde = actualIr;
        for (let i = 0; i < plan.tramos.length; i++) {
            const t = plan.tramos[i];
            const distancia = desde ? Math.hypot(t.x - desde.x, t.y - desde.y, t.z - desde.z) : null;
            irOcupado = true;
            await ejecutarIr({destino: t, modo: 0, velocidad: plan.velocidad, distancia: distancia});
            if (estado.irOrden !== L.IR_ORDEN.LLEGADO) { return; }
            desde = t;
        }
    }

    async function alPulsarIrAPunto() {
        if (irOcupado) { return; }
        const puede = L.puedeIrAPunto(estado);
        if (!puede.ok) { avisoIr(puede.motivo, 'error'); return; }
        irOcupado = true;
        pedirPintar();
        let actual = null;
        let sinLectura = '';
        try {
            actual = await leerTcpActual();
        } catch (err) {
            sinLectura = ' No he podido leer la posición del robot: ' + textoError(err) + '.';   // con las tres coordenadas no hace falta
        }
        mostrarActualIr(actual);
        const plan = L.planIrAPunto({x: ui.irX.text, y: ui.irY.text, z: ui.irZ.text}, actual, estado);
        if (!plan.ok) { irOcupado = false; avisoIr(plan.motivo + sinLectura, 'error'); pedirPintar(); return; }
        const P = FPComponents.Popup_A;
        P.confirm('Ir a un punto', plan.lineas, function (accion) {
            if (accion !== P.OK) { irOcupado = false; avisoIr('No se ha movido nada.', ''); pedirPintar(); return; }
            ejecutarIr(plan);
        }, P.STYLE ? P.STYLE.WARNING : null);
    }

    async function ejecutarIr(plan) {
        try {
            const puede = L.puedeIrAPunto(estado);   // mientras se confirmaba, RAPID pudo cambiar
            if (!puede.ok) { avisoIr(puede.motivo, 'error'); return; }
            volcarEscrituras();
            estado.irMensaje = '';
            await escribir('irX', plan.destino.x);
            await escribir('irY', plan.destino.y);
            await escribir('irZ', plan.destino.z);
            await escribir('irModo', plan.modo);
            estado.irX = plan.destino.x; estado.irY = plan.destino.y; estado.irZ = plan.destino.z; estado.irModo = plan.modo;
            estado.irOrden = L.IR_ORDEN.PEDIDA;       // hasta que RAPID conteste
            pedirPintar();
            await escribir('irOrden', L.IR_ORDEN.PEDIDA);
            avisoIr('Orden enviada. Para pararlo: suelta el dispositivo de habilitación o pulsa ABORTAR.', '');
            const limite = Date.now() + ((plan.distancia || 1500) / plan.velocidad * 1.5 + 30) * 1000;
            let parado = false;
            while (Date.now() < limite) {
                await dormir(300);
                try {   // la suscripcion no siempre avisa: se pregunta
                    await datos.irOrden.fetch();
                    recibir('irOrden', await datos.irOrden.getRawValue());
                    await datos.irMensaje.fetch();
                    recibir('irMensaje', await datos.irMensaje.getRawValue());
                } catch (err) { /* se vuelve a intentar */ }
                if (estado.irOrden === L.IR_ORDEN.LLEGADO || estado.irOrden === L.IR_ORDEN.FALLO) { break; }
                if (estado.ejecucion === 'stopped') { parado = true; break; }
            }
            if (estado.irOrden === L.IR_ORDEN.LLEGADO) { avisoIr('', ''); }
            else if (estado.irOrden === L.IR_ORDEN.FALLO) { avisoIr('No ha llegado: ' + (estado.irMensaje || 'error de RAPID') + '.', 'error'); }
            else if (parado) { avisoIr('RAPID se ha parado antes de llegar: mira el Event Log del controlador (alcance, límite de ejes, colisión...).', 'error'); }
            else { avisoIr('RAPID no ha contestado a tiempo: mira el robot y el Event Log.', 'error'); }
            try { mostrarActualIr(await leerTcpActual()); } catch (err) { /* sin lectura */ }
        } catch (err) {
            avisarError('No he podido enviar la orden de ir al punto', err);
        } finally {
            irOcupado = false;
            pedirPintar();
        }
    }

    function pintarIr() {
        if (!ui.irIr) { return; }
        const v = L.vistaIrAPunto(estado);
        L.PUNTOS.forEach(function (p) { const b = $('ir-p-' + p.id); if (b) { b.disabled = !v.puede || irOcupado; } });
        ui.irIr.enabled = v.puede && !irOcupado;
        ui.irIr.highlight = v.puede && !irOcupado;
        clase('ir-recta', 'activo', v.recta);
        clase('ir-articulaciones', 'activo', !v.recta);
        $('ir-recta').disabled = irOcupado || v.moviendo;
        $('ir-articulaciones').disabled = irOcupado || v.moviendo;
        poner('ir-motivo', v.puede ? '' : v.motivo);
        const el = $('ir-estado');
        el.textContent = v.texto;
        el.className = 'param-estado' + (v.nivel ? ' ' + v.nivel : '');
    }

    // ---------------------------------------------------------------- valores de la visita
    function ponerValoresVisita() {
        if (!ajustesEditables()) { return; }
        const r = L.cambiosVisita(estado);
        if (r.cambios.length === 0) { estadoAjustes('Los cinco valores de la visita ya están puestos.', 'ok'); return; }
        const lineas = ['Se cambiarán ' + r.cambios.length + ' ajustes: ' + textoCambios(r.cambios) + '.'];
        const protegidos = r.cambios.filter(function (c) { return c.protegido; });
        if (protegidos.length > 0) { lineas.push('Incluye ajustes protegidos: ' + protegidos.map(function (c) { return c.nombre; }).join(', ') + '.'); }
        lineas.push('No se toca nada más (el agarre por cuerda se elige aparte, en Pinza y agarre). ¿Continuar?');
        confirmarYAplicar('Valores de la visita', lineas, r.cambios, 'Valores de la visita puestos (' + r.cambios.length + ' ajustes).');
    }

    // ---------------------------------------------------------------- acciones del usuario
    function alPulsarIniciar() {
        const v = L.calcularVista(estado);
        if (!v.botones.iniciar.habilitado || bloqueo.iniciar !== null) { return; }
        const lineas = [v.resumenTanda + '.'];
        if (v.botones.iniciar.avisoSinPc) { lineas.push('El PC no está conectado a RAPID: nadie dirigirá el robot por EGM.'); }
        if (v.botones.iniciar.avisoSitio) { lineas.push(v.botones.iniciar.avisoSitio); }
        lineas.push('¿Empezar la tanda?');
        const P = FPComponents.Popup_A;
        P.confirm('Iniciar tanda', lineas, function (accion) {
            if (accion === P.OK) { inicioPendiente = Date.now(); orden('hmiIniciar', 'iniciar'); }
        });
    }

    function alPulsarCaja() {
        const v = L.calcularVista(estado);
        if (!v.botones.cajaEnPosicion.habilitado || bloqueo.caja !== null) { return; }
        orden('hmiCajaEnPosicion', 'caja');
    }

    // ABORTAR: Stop + PP a Main desde la app. No es un paro de emergencia (ese es el del FlexPendant).
    let abortando = false;

    function esperarParado(intentos) {
        return rws.Rapid.getExecutionState().then(function (e) {
            if (L.normalizarEjecucion(e) === 'stopped' || intentos <= 0) { return null; }
            return new Promise(function (ok) { setTimeout(ok, 200); }).then(function () { return esperarParado(intentos - 1); });
        });
    }

    function abortar() {
        abortando = true;
        pedirPintar();
        return rws.Rapid.stopExecution({stopMode: 'stop'})
            .then(function () { return esperarParado(25); })
            .then(function () { return rws.Rapid.resetPP(); })
            .then(function () {
                // con el programa parado las PERS se pueden escribir: se deja todo como al arrancar
                estado.fase = L.FASES.PARADO;
                estado.ejecucion = 'stopped';
                estado.mensaje = 'Tanda abortada desde la app';
                if (resumen !== null && resumen.resultado === null) { cerrarTanda('abortada', 'parada desde la app'); }
                return escribir('hmiIniciar', false)
                    .then(function () { return escribir('hmiCajaEnPosicion', false); })
                    .then(function () { return escribir('hmiFase', L.FASES.PARADO); })
                    .then(function () { return escribir('hmiMensaje', estado.mensaje); });
            })
            .catch(function (err) { avisarError('No he podido abortar la tanda', err); })
            .then(function () { abortando = false; pedirPintar(); return refrescar(); });
    }

    function alPulsarAbortar() {
        if (abortando || !L.calcularVista(estado).botones.abortar.habilitado) { return; }
        const P = FPComponents.Popup_A;
        P.confirm('Abortar la tanda', [
            'Se para el programa de RAPID y vuelve al principio (como Stop y PP a Main).',
            'El robot se detiene donde esté; si lleva una caja, la pinza sigue cerrada.',
            'Después: relanza el PC y pulsa Play. En una emergencia usa el paro de emergencia del FlexPendant, no esta pantalla.'
        ], function (accion) {
            if (accion === P.OK) { abortar(); }
        }, P.STYLE ? P.STYLE.DANGER : null);
    }

    function ajustesEditables() { return L.calcularVista(estado).ajustes.editable; }

    function tandaEditable() { return L.calcularVista(estado).ajustes.tanda.editable; }

    function cambiarCajas(delta) {
        if (!tandaEditable()) { return; }
        ajustar('nCajas', L.limitarCajas(estado.nCajas + delta));
    }

    function fijarGiro(indice) {
        if (!ajustesEditables() || !estado.modoSimulacion) { return; }
        ajustar('indiceFijo', indice);
    }

    // Cambiar de modo pone los ajustes por defecto de ese modo (se pueden volver a cambiar). Pulsar el modo
    // que ya esta activo no toca nada.
    // El tercer modo: la pantalla enseña lo de ir a un punto en lugar de lo de la tanda. No toca modoSimulacion de RAPID: al volver a
    // Simulacion o Real sigue el que habia.
    function cambiarAModoIr() {
        if (!ajustesEditables() || modoIr) { return; }
        modoIr = true;
        pedirPintar();
        leerPosicionIr();
        cargarPuntos();
    }

    function cambiarModo(simulacion) {
        if (!ajustesEditables()) { return; }
        if (modoIr) { modoIr = false; pedirPintar(); }
        if (estado.modoSimulacion === simulacion) { return; }
        ajustar('modoSimulacion', simulacion);
        const porDefecto = L.ajustesDeModo(simulacion);
        Object.keys(porDefecto).forEach(function (nombre) { ajustar(nombre, porDefecto[nombre]); });
    }

    function mostrarPestana(nombre) {
        $('barra-acciones').hidden = nombre !== 'tanda';
        $('vista-tanda').hidden = nombre !== 'tanda';
        $('vista-mesa').hidden = nombre !== 'mesa';
        $('vista-parametros').hidden = nombre !== 'parametros';
        clase('tab-tanda', 'activa', nombre === 'tanda');
        clase('tab-mesa', 'activa', nombre === 'mesa');
        clase('tab-parametros', 'activa', nombre === 'parametros');
    }

    function crearInterfaz() {
        const P = FPComponents;
        ui.iniciar = new P.Button_A();
        ui.iniciar.text = '▶  INICIAR TANDA';
        ui.iniciar.onclick = alPulsarIniciar;
        ui.iniciar.attachToId('btn-iniciar');

        ui.caja = new P.Button_A();
        ui.caja.text = 'CAJA EN POSICIÓN';
        ui.caja.onclick = alPulsarCaja;
        ui.caja.attachToId('btn-caja');

        ui.confirmar = new P.Switch_A();
        ui.confirmar.desc = 'Esperar CAJA EN POSICIÓN en cada caja';
        ui.confirmar.onchange = function (activo) {
            ajustar('hmiConfirmar', activo);
        };
        ui.confirmar.attachToId('sw-confirmar');

        $('tanda-llenar').addEventListener('click', function () { if (tandaEditable()) { ajustar('modoTanda', 1); } });
        $('tanda-fija').addEventListener('click', function () { if (tandaEditable()) { ajustar('modoTanda', 0); } });
        $('cajas-auto').addEventListener('click', function () { if (tandaEditable()) { ajustar('cajasAMano', false); } });
        $('cajas-mano').addEventListener('click', function () { if (tandaEditable()) { ajustar('cajasAMano', true); } });
        $('mano-poner').addEventListener('click', function () { ordenMano(1); });
        $('mano-fin').addEventListener('click', function () { ordenMano(2); });
        // los datos de la siguiente caja se escriben tambien con la tanda en marcha
        ui.mano = {};
        L.CAMPOS_MANO.forEach(function (c) {
            const campo = new P.Input_A();
            campo.desc = c.nombre;
            campo.label = c.nombre + ' (' + (c.unidad || 'mm') + ')';
            campo.variant = FP_COMPONENTS_KEYBOARD_NUM;
            campo.regex = /^-?\d{1,4}(\.\d)?$/;
            campo.validator = function (texto) {
                const v = parseFloat(texto);
                return Number.isFinite(v) && v >= c.min && v <= c.max;
            };
            campo.text = String(estado[c.clave]);
            campo.onchange = function (texto) { ajustar(c.clave, parseFloat(texto)); };
            campo.attachToId('in-' + c.clave);
            ui.mano[c.clave] = campo;
        });
        $('c-menos10').addEventListener('click', function () { cambiarCajas(-10); });
        $('c-menos').addEventListener('click', function () { cambiarCajas(-1); });
        $('c-mas').addEventListener('click', function () { cambiarCajas(1); });
        $('c-mas10').addEventListener('click', function () { cambiarCajas(10); });

        $('modo-sim').addEventListener('click', function () { cambiarModo(true); });
        $('modo-real').addEventListener('click', function () { cambiarModo(false); });

        $('giro-azar').addEventListener('click', function () { fijarGiro(0); });
        $('giro-fijo').addEventListener('click', function () {
            fijarGiro(estado.indiceFijo >= 1 && estado.indiceFijo <= L.N_GIROS ? estado.indiceFijo : 7);
        });
        $('nueva-semilla').addEventListener('click', function () {
            if (ajustesEditables() && estado.modoSimulacion) { ajustar('semillaGiros', L.nuevaSemilla()); }
        });

        const rejilla = $('giro-opciones');
        for (let k = 1; k <= L.N_GIROS; k++) {
            const b = document.createElement('button');
            b.type = 'button';
            b.id = 'giro-' + k;
            b.className = 'giro-opcion';
            b.textContent = L.textoGiro(L.giroDeIndice(k));
            b.addEventListener('click', (function (indice) { return function () { fijarGiro(indice); }; }(k)));
            rejilla.appendChild(b);
        }

        // campos numericos (teclado numerico de ABB): zona y caja de referencia de la pestana Mesa y los ajustes de la
        // pestana Parametros (los protegidos piden confirmacion)
        ui.campos = {};
        crearParametros();
        const crearCampo = function (c) {
            const campo = new P.Input_A();
            campo.desc = c.nombre;
            campo.label = c.nombre + ' (' + (c.unidad || 'mm') + ')';
            campo.variant = FP_COMPONENTS_KEYBOARD_NUM;
            campo.regex = c.decimales === 2 ? /^-?\d{1,4}(\.\d{1,2})?$/ : /^-?\d{1,4}(\.\d)?$/;
            campo.validator = function (texto) {
                const v = parseFloat(texto);
                const n = c.clave === 'mesaLargo' || c.clave === 'mesaAncho' ? Math.abs(v) : v;   // el signo es el sentido
                return Number.isFinite(n) && n >= c.min && n <= c.max;
            };
            campo.text = String(estado[c.clave]);
            campo.onchange = function (texto) {
                if (!mesaEditable(L.calcularVista(estado).mesa, c.clave) && !ajustesEditables()) { pedirPintar(); return; }
                const valor = L.valorConSentido(c.clave, texto, estado[c.clave]);
                if (!c.protegido) { ajustar(c.clave, valor); return; }
                // un ajuste protegido (limite del EGM, velocidad, alturas...): se pide confirmacion
                const t = L.textoConfirmacion(c, valor, estado[c.clave]);
                P.Popup_A.confirm(t.titulo, t.lineas, function (accion) {
                    if (accion === P.Popup_A.OK) { ajustar(c.clave, valor); } else { pedirPintar(); }
                }, P.Popup_A.STYLE ? P.Popup_A.STYLE.WARNING : null);
            };
            campo.attachToId('in-' + c.clave);
            ui.campos[c.clave] = campo;
        };
        L.CAMPOS.forEach(crearCampo);
        // hacia donde sigue la mesa desde la esquina: el signo del largo (X) y del ancho (Y)
        SENTIDOS.forEach(function (d) {
            $(d[0]).addEventListener('click', function () {
                if (!ajustesEditables()) { pedirPintar(); return; }
                ajustar(d[1], d[2] * Math.abs(estado[d[1]]));
            });
        });
        L.CAMPOS_PARAMETROS.forEach(crearCampo);

        // «Usar X, Y o Z del robot» junto a cada ajuste que se mide con la pinza: lee la posicion del TCP y la pone en ESE campo (los demas no se tocan)
        Object.keys(L.TOMAR_CAMPO).forEach(function (clave) {
            const cont = $('in-' + clave);
            if (!cont) { return; }
            const fila = document.createElement('div');
            fila.className = 'fila-robot';
            const b = document.createElement('button');
            b.type = 'button';
            b.id = 'rob-' + clave;
            b.className = 'chip-boton boton-robot';
            b.textContent = 'Usar ' + L.TOMAR_CAMPO[clave].toUpperCase() + ' del robot';
            b.title = 'Pone en este campo la ' + L.TOMAR_CAMPO[clave].toUpperCase() + ' de la punta de los dedos ahora (sistema Base)';
            b.addEventListener('click', function () { tomarCampo(clave); });
            const texto = document.createElement('span');
            texto.id = 'robtxt-' + clave;
            texto.className = 'motivo';
            fila.appendChild(b);
            fila.appendChild(texto);
            cont.parentNode.insertBefore(fila, cont.nextSibling);
        });

        // nombre del fichero de ajustes (teclado de letras de ABB) y botones de la ventana Parametros
        ui.nombreFichero = new P.Input_A();
        ui.nombreFichero.desc = 'Nombre del fichero';
        ui.nombreFichero.label = 'Nombre del fichero (.csv)';
        ui.nombreFichero.variant = FP_COMPONENTS_KEYBOARD_ALPHA;
        ui.nombreFichero.regex = /^[A-Za-z0-9 _.-]{0,44}$/;
        ui.nombreFichero.validator = function (texto) { return L.nombreFicheroValido(texto).ok; };
        ui.nombreFichero.text = 'parametros';
        ui.nombreFichero.attachToId('in-nombreFichero');
        $('par-guardar').addEventListener('click', guardarAjustes);
        $('par-cargar').addEventListener('click', cargarAjustes);
        $('par-defecto').addEventListener('click', ponerValoresPorDefecto);
        $('par-visita').addEventListener('click', ponerValoresVisita);
        $('tomar-mesa').addEventListener('click', function () { tomarPosicion('mesa'); });
        $('pinza-cerrar').addEventListener('click', function () { pinzaManual('cerrar'); });
        $('pinza-abrir').addEventListener('click', function () { pinzaManual('abrir'); });
        $('pinza-senales-btn').addEventListener('click', function () { $('pinza-senales').hidden = !$('pinza-senales').hidden; });
        const crearSenal = function (idCampo, campo, nombre, clave) {
            const c = new P.Input_A();
            c.desc = nombre;
            c.label = nombre;
            c.variant = FP_COMPONENTS_KEYBOARD_ALPHA;
            c.regex = /^[A-Za-z0-9_]{0,32}$/;
            c.validator = function (texto) { return L.nombreSenalValido(texto, campo === 'abrir').ok; };
            c.text = estado.senalesPinza[campo];
            c.onchange = function (texto) { cambiarSenalPinza(campo, texto); };
            c.attachToId(idCampo);
            ui[clave] = c;
        };
        crearSenal('in-senalCerrar', 'cerrar', 'Señal que cierra la pinza (1 cierra, 0 abre)', 'senalCerrar');
        crearSenal('in-senalAbrir', 'abrir', 'Señal que abre (vacío si solo hay una)', 'senalAbrir');
        crearSenal('in-senalConf', 'confirmacion', 'Señal de pinza cerrada (confirmación)', 'senalConf');
        ui.variables = new P.Switch_A();
        ui.variables.desc = 'Cajas de tamaños distintos (simulación)';
        ui.variables.onchange = function (activo) { if (ajustesEditables()) { ajustar('cajasVariables', activo); } else { pedirPintar(); } };
        ui.variables.attachToId('sw-variables');

        ui.mensajes = new P.Switch_A();
        ui.mensajes.desc = 'Mostrar mensajes de RAPID en el FlexPendant';
        ui.mensajes.onchange = function (activo) { ajustar('hmiMensajes', activo); };
        ui.mensajes.attachToId('sw-mensajes');

        ui.abortar = new P.Button_A();
        ui.abortar.text = '■  ABORTAR';
        ui.abortar.onclick = alPulsarAbortar;
        ui.abortar.attachToId('btn-abortar');

        $('mesa-sim').addEventListener('click', function () {
            if (!ajustesEditables()) { return; }
            Object.keys(L.MESA_SIM).forEach(function (clave) { ajustar(clave, L.MESA_SIM[clave]); });
        });

        $('tab-tanda').addEventListener('click', function () { mostrarPestana('tanda'); });
        $('tab-mesa').addEventListener('click', function () { mostrarPestana('mesa'); });
        $('tab-parametros').addEventListener('click', function () { mostrarPestana('parametros'); refrescarFicheros(); });
        $('modo-ir').addEventListener('click', function () { cambiarAModoIr(); });

        // Ir a punto: tres campos (vacio = como esta), el modo y el boton
        ['X', 'Y', 'Z'].forEach(function (eje) {
            const c = new P.Input_A();
            c.desc = 'Ir a punto ' + eje;
            c.label = eje + ' (mm) · vacío = como está';
            c.variant = FP_COMPONENTS_KEYBOARD_NUM;
            c.regex = /^-?\d{0,4}(\.\d?)?$/;
            c.validator = function (texto) { return L.leerCoordenada(texto).ok; };
            c.text = '';
            c.attachToId('in-ir' + eje);
            ui['ir' + eje] = c;
        });
        [['irMargen', 'Distancia de seguridad (mm)'], ['camX', 'Cámara X (mm)'], ['camY', 'Cámara Y (mm)'], ['camZ', 'Cámara Z (mm)']].forEach(function (d) {
            const c = new P.Input_A();
            c.desc = d[1];
            c.label = d[1];
            c.variant = FP_COMPONENTS_KEYBOARD_NUM;
            c.regex = /^-?\d{0,4}(\.\d?)?$/;
            c.validator = function (texto) { return L.leerCoordenada(texto).ok; };
            c.text = '';
            c.attachToId('in-' + d[0]);
            c.onchange = function () { cambiarAjustePunto(); };
            ui[d[0]] = c;
        });
        L.PUNTOS.forEach(function (p) {
            const b = document.createElement('button');
            b.id = 'ir-p-' + p.id;
            b.type = 'button';
            b.className = 'chip-boton';
            b.textContent = p.nombre;
            b.addEventListener('click', function () { alPulsarPunto(p.id); });
            $('ir-puntos').appendChild(b);
        });
        ui.irIr = new P.Button_A();
        ui.irIr.text = '▶  IR AL PUNTO';
        ui.irIr.onclick = alPulsarIrAPunto;
        ui.irIr.attachToId('btn-ir');
        $('ir-leer').addEventListener('click', leerPosicionIr);
        $('ir-vaciar').addEventListener('click', function () { ui.irX.text = ''; ui.irY.text = ''; ui.irZ.text = ''; avisoIr('', ''); });
        $('ir-recta').addEventListener('click', function () { estado.irModo = 0; pedirPintar(); });
        $('ir-articulaciones').addEventListener('click', function () { estado.irModo = 1; pedirPintar(); });

        if (window.RWS_SIMULADO) { window.CajaPinzaPrueba = {ui: ui, estado: estado}; }   // solo en las pruebas

        // caja sin girar: referencia fija en el dibujo
        $('svg-referencia').setAttribute('points', L.puntosCaja(0, 50, 120, 120).map(function (p) { return p[0] + ',' + p[1]; }).join(' '));
    }

    // ---------------------------------------------------------------- demo sin controlador
    function crearBarraDemo() {
        const barra = $('demo');
        barra.hidden = false;
        barra.textContent = 'DEMO sin controlador (RWS simulado): ';
        [['Play', function () { simulador.play(); }],
            ['Stop', function () { simulador.stop(); }],
            ['Forzar CajaEnRecogida', function () { simulador.forzarSenal('sensor', true); }]
        ].forEach(function (par) {
            const b = document.createElement('button');
            b.type = 'button';
            b.textContent = par[0];
            b.addEventListener('click', par[1]);
            barra.appendChild(b);
        });
    }

    function elegirRws() {
        if (window.RWS_SIMULADO) { return window.RWS_SIMULADO; }          // pruebas con jsdom
        if (/[?&]demo(=|&|$)/.test(window.location.search) && window.DemoRws) {
            simulador = window.DemoRws.crear(L, {escala: 1, ejecucion: 'stopped'});
            crearBarraDemo();
            simulador.play();
            return simulador.RWS;
        }
        return window.RWS;
    }

    window.addEventListener('load', function () {
        crearInterfaz();
        rws = elegirRws();
        pintar();
        conectar().catch(function (err) {
            console.error('CajaPinza: no he podido conectar con RAPID', err);
            estado.rws = false;
            pintar();
            document.body.setAttribute('data-rws', 'sin-conexion');
        });
    });
}());
