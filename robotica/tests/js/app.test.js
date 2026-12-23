// La app CajaPinza entera (index.html + librerias de ABB + app.js) en jsdom, contra el RWS simulado de
// demo-rws.js. Lanzada por tests/test_flexpendant.py con Node. Necesita jsdom: carpeta con node_modules/jsdom
// en el primer argumento, en CAJAPINZA_JSDOM o en tests/js/node_modules; si no esta, escribe
// JSDOM_NO_DISPONIBLE y termina sin error (la prueba de Python se salta).
const path = require('node:path');

function cargarJsdom() {
    const candidatos = [process.argv[2], process.env.CAJAPINZA_JSDOM, __dirname].filter(Boolean);
    for (const c of candidatos) {
        try { return require(require.resolve('jsdom', {paths: [c]})); } catch (e) { /* siguiente */ }
    }
    return null;
}

const jsdom = cargarJsdom();
if (jsdom === null) {
    console.log('JSDOM_NO_DISPONIBLE');
    process.exit(0);
}

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {pathToFileURL} = require('node:url');
const {JSDOM, VirtualConsole} = jsdom;

const RAIZ = path.join(__dirname, '..', '..', 'flexpendant', 'CajaPinza');
const L = require(path.join(RAIZ, 'logica.js'));
const Demo = require(path.join(RAIZ, 'demo-rws.js'));

const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

async function hasta(condicion, descripcion, ms = 4000) {
    const limite = Date.now() + ms;
    while (Date.now() < limite) {
        let ok = false;
        try { ok = condicion(); } catch (e) { ok = false; }
        if (ok) { return; }
        await dormir(5);
    }
    assert.fail('Tiempo agotado esperando: ' + descripcion);
}

// Abre la app con un RAPID simulado. escala pequena = el programa simulado va rapido.
async function abrir(opciones, simExistente) {
    // simExistente: un RAPID simulado ya creado (para cerrar la app y abrirla otra vez con las mismas PERS)
    // Las pruebas con numeros de sitios (2, 5...) son de la zona antigua de la mesa (mesa_marron en -1120, 342);
    // las de los valores por defecto actuales pasan valores: {mesaX0: '-900', mesaY0: '150'}.
    const o = Object.assign({escala: 0.01, ejecucion: 'stopped', egmMaxPos: 1500}, opciones || {});
    // tanda de numero fijo y agarre al 50 % (agarreModo 0): el de por defecto es desde la tapa
    o.valores = Object.assign({mesaX0: '-1120', mesaY0: '342', modoTanda: '0', agarreModo: '0'}, o.valores);
    const sim = simExistente || Demo.crear(L, o);
    const consola = new VirtualConsole();
    const errores = [];
    consola.on('jsdomError', (e) => errores.push(String(e && e.stack || e)));
    consola.on('error', (...a) => errores.push(a.join(' ')));
    consola.on('warn', (...a) => { if (process.env.CAJAPINZA_DEBUG) { console.log('[warn]', ...a); } });
    // Las librerias de RWS de ABB no se cargan: no hay controlador y al arrancar piden la lista de tareas. La app
    // usa el RWS simulado de la prueba (window.RWS_SIMULADO). Lo demas (FPComponents, logica.js, app.js) es el real.
    const ruta = path.join(RAIZ, 'index.html');
    const html = fs.readFileSync(ruta, 'utf8').replace(/<script src="rws-api\/[^"]+"><\/script>\s*/g, '');
    const dom = new JSDOM(html, {
        url: pathToFileURL(ruta).href,
        runScripts: 'dangerously',
        resources: 'usable',
        pretendToBeVisual: true,
        virtualConsole: consola,
        beforeParse(window) { window.RWS_SIMULADO = sim.RWS; }
    });
    const w = dom.window;
    if (w.document.readyState !== 'complete') {
        await new Promise((r) => w.addEventListener('load', r));
    }
    const app = {
        sim, dom, w, errores,
        $: (id) => w.document.getElementById(id),
        texto: (id) => w.document.getElementById(id).textContent.trim(),
        pulsarFp: (id) => w.document.querySelector('#' + id + ' > div').click(),   // Button_A de ABB: un div
        fpHabilitado: (id) => w.document.querySelector('#' + id + ' > div').className.indexOf('disabled') < 0,
        pulsar: (id) => w.document.getElementById(id).click(),
        popup: () => Array.from(w.document.querySelectorAll('.fp-components-popup-message-text')).map((e) => e.textContent),
        pulsarPopup: (texto) => {
            const b = Array.from(w.document.querySelectorAll('.fp-components-button-text')).find((e) => e.textContent === texto);
            assert.ok(b, 'no hay boton ' + texto + ' en el popup');
            b.parentElement.click();
        },
        cerrar: (conservarRapid) => { if (!conservarRapid) { sim.stop(); } w.close(); }
    };
    // espera a que la app haya terminado de abrir las variables de RAPID
    await hasta(() => w.document.body.getAttribute('data-rws') !== null, 'conexion de la app con RAPID');
    return app;
}

test('la app arranca, lee RAPID y no da errores de JavaScript', async () => {
    const app = await abrir();
    try {
        assert.equal(app.texto('banner-titulo'), 'Sin arrancar');   // fase 0 y programa parado
        assert.equal(app.fpHabilitado('btn-iniciar'), false);
        assert.equal(app.fpHabilitado('btn-caja'), false);
        assert.equal(app.texto('caja-texto'), '1 caja en la tanda');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('con el programa esperando INICIAR se ve el aviso y se pueden ajustar las cajas', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.fpHabilitado('btn-iniciar'), true);
        assert.equal(app.fpHabilitado('btn-caja'), false);
        assert.equal(app.texto('chips').includes('En marcha'), true);
        assert.equal(app.texto('chips').includes('Conectado'), true);

        app.pulsar('c-mas');
        app.pulsar('c-mas');
        app.pulsar('c-mas10');
        await hasta(() => app.texto('c-valor') === '13', 'el contador se ve sin esperar a RAPID');
        await hasta(() => app.sim.valor('nCajas') === '13', 'nCajas escrito en RAPID');
        assert.equal(app.sim.valor('nCajas'), '13');                       // una sola escritura con el ultimo valor
        assert.equal(app.texto('caja-texto'), '13 cajas en la tanda');
        assert.equal(app.$('lista-giros').children.length, 13);

        app.pulsar('c-menos10');
        app.pulsar('c-menos10');
        await hasta(() => app.sim.valor('nCajas') === '1', 'tope inferior');
        assert.equal(app.$('c-menos').disabled, true);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('modo, giro fijo y giro al azar se escriben en las PERS de RAPID', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');

        app.pulsar('giro-azar');
        await hasta(() => app.sim.valor('indiceFijo') === '0', 'indiceFijo 0');
        assert.equal(app.$('fila-semilla').hidden, false);
        assert.equal(app.$('giro-opciones').hidden, true);
        const antes = app.sim.valor('semillaGiros');
        app.pulsar('nueva-semilla');
        await hasta(() => app.sim.valor('semillaGiros') !== antes, 'semilla nueva');
        const semilla = parseInt(app.sim.valor('semillaGiros'), 10);
        assert.ok(semilla >= 0 && semilla < 8192);

        app.pulsar('giro-fijo');
        await hasta(() => app.sim.valor('indiceFijo') === '7', 'giro fijo a 0 grados');
        assert.equal(app.$('giro-opciones').hidden, false);
        app.pulsar('giro-12');   // 75 grados
        await hasta(() => app.sim.valor('indiceFijo') === '12', 'giro fijo a 75');
        assert.equal(app.texto('orient-texto'), '75°');

        app.pulsar('modo-real');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE', 'modo real');
        assert.equal(app.texto('chips').includes('REAL'), true);
        assert.equal(app.$('giro-opciones').hidden, true);
        assert.equal(app.$('giro-azar').disabled, true);
        app.pulsar('modo-sim');
        await hasta(() => app.sim.valor('modoSimulacion') === 'TRUE', 'modo simulacion');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('el interruptor de confirmar escribe hmiConfirmar', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.sim.valor('hmiConfirmar'), 'TRUE');
        app.w.document.querySelector('#sw-confirmar .fp-components-switch-container').click();
        await hasta(() => app.sim.valor('hmiConfirmar') === 'FALSE', 'confirmar apagado');
    } finally { app.cerrar(); }
});

test('una tanda de 2 cajas: INICIAR, esperar CAJA EN POSICION, pulsarla y llegar al final', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('c-mas');                       // 2 cajas
        app.pulsar('giro-fijo');                   // 0 grados
        app.pulsar('giro-3');                      // -60 grados
        await hasta(() => app.sim.valor('nCajas') === '2' && app.sim.valor('indiceFijo') === '3', 'ajustes escritos');

        app.pulsarFp('btn-iniciar');               // pide confirmacion
        await hasta(() => app.popup().length > 0, 'popup de confirmacion');
        const lineas = app.popup().join(' | ');
        assert.match(lineas, /2 cajas · simulación · giros fijos a −60°/);
        assert.match(lineas, /¿Empezar la tanda\?/);
        assert.equal(app.sim.valor('hmiIniciar'), 'FALSE');   // todavia no se ha enviado
        app.pulsarPopup('OK');

        // la caja 1 llega al sensor y RAPID espera el boton
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        assert.equal(app.sim.valor('hmiIniciar'), 'FALSE');   // RAPID la consumio
        assert.equal(app.fpHabilitado('btn-caja'), true);
        assert.equal(app.fpHabilitado('btn-iniciar'), false);
        assert.equal(app.texto('caja-texto'), 'Caja 1 de 2');
        assert.equal(app.texto('orient-texto'), '−60°');
        assert.equal(app.texto('g-rapid'), '−60°');
        assert.equal(app.$('c-mas').disabled, false);         // en simulacion el numero de cajas se puede cambiar en marcha
        assert.equal(app.$('modo-real').disabled, true);      // el resto, bloqueado
        assert.equal(app.sim.valor('hmiFase'), String(L.FASES.ESPERA_CAJA));
        // el sensor de la cinta esta activo
        assert.ok(app.$('senales').innerHTML.includes('led on'));

        // sin pulsar, RAPID sigue esperando
        await dormir(120);
        assert.equal(app.sim.valor('hmiFase'), String(L.FASES.ESPERA_CAJA));

        app.pulsarFp('btn-caja');
        await hasta(() => app.sim.valor('hmiCajaEnPosicion') === 'TRUE' || app.sim.valor('hmiFase') !== String(L.FASES.ESPERA_CAJA), 'orden enviada');
        await hasta(() => app.texto('banner-titulo') === 'EGM abierto: a por la caja', 'EGM abierto');
        assert.equal(app.fpHabilitado('btn-caja'), false);
        await hasta(() => app.texto('g-ok') === '✓ coincide', 'el PC lee el mismo giro');
        await hasta(() => app.texto('banner-titulo') === 'Caja agarrada', 'agarrada');
        await hasta(() => app.texto('banner-titulo') === 'Caja depositada', 'depositada');
        await hasta(() => app.texto('banner-titulo') === 'Cerrando el EGM', 'cerrando el EGM');

        // segunda caja
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN' && app.texto('caja-texto') === 'Caja 2 de 2',
            'segunda caja esperando el boton', 8000);
        assert.equal(app.fpHabilitado('btn-caja'), true, 'el boton vuelve a valer en la caja 2');
        app.pulsarFp('btn-caja');
        await hasta(() => app.texto('banner-titulo') === 'Tanda terminada', 'fin de la tanda', 8000);
        assert.equal(app.texto('caja-texto'), '2 de 2 cajas hechas');
        assert.equal(app.$('progreso-barra').style.width, '100%');
        assert.equal(app.$('c-mas').disabled, false);         // al terminar se desbloquean los ajustes de la tanda siguiente
        assert.equal(app.sim.ejecucion(), 'stopped');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('sin boton (hmiConfirmar FALSE) en simulacion la tanda va sola', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.w.document.querySelector('#sw-confirmar .fp-components-switch-container').click();
        await hasta(() => app.sim.valor('hmiConfirmar') === 'FALSE', 'confirmar apagado');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        assert.match(app.popup().join(' '), /sin botón/);
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Tanda terminada', 'tanda sola', 8000);
        assert.equal(app.texto('motivo-caja').length > 0, true);
    } finally { app.cerrar(); }
});

test('si el PC lee otro giro que el que puso RAPID, se avisa', async () => {
    const app = await abrir({giroPc: (giro) => giro + 30});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        app.pulsarFp('btn-caja');
        await hasta(() => app.texto('g-ok') === '✗ distinto', 'giro distinto');
        assert.match(app.texto('avisos'), /el PC no usa la caja\.csv/);
    } finally { app.cerrar(); }
});

test('sin PC conectado, INICIAR avisa en la confirmacion', async () => {
    const app = await abrir({pcConectado: false});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.match(app.texto('avisos'), /PC no está conectado/);
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        assert.match(app.popup().join(' '), /no está conectado/);
        app.pulsarPopup('Cancel');
        await dormir(100);
        assert.equal(app.sim.valor('hmiIniciar'), 'FALSE');
        assert.equal(app.texto('banner-titulo'), 'Listo para empezar');
    } finally { app.cerrar(); }
});

test('si RAPID rechaza la escritura (mastership) sale un error con el motivo', async () => {
    const app = await abrir({falloEscritura: 'Failed to get Mastership. Held by RobotStudio'});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('c-mas');
        await hasta(() => app.popup().length > 0, 'popup de error');
        const texto = app.popup().join(' | ');
        assert.match(texto, /No he podido guardar nCajas/);
        assert.match(texto, /Mastership/);
        assert.match(texto, /Request Write Access/);
    } finally { app.cerrar(); }
});

test('un modulo antiguo, sin las PERS hmi*, se nota en pantalla: dice que variables faltan', async () => {
    const app = await abrir({sin: ['hmiFase', 'hmiMensaje']});
    try {
        assert.match(app.texto('avisos'), /Variables que no encuentro en RAPID: hmiFase, hmiMensaje/);
    } finally { app.cerrar(); }
});

test('la app arranca con todas las pestanas y la pinza a mano a la vista, sin modo tecnico ni codigo', async () => {
    const app = await abrir();
    try {
        assert.equal(app.w.document.body.getAttribute('data-perfil'), 'tecnico');
        assert.equal(app.w.document.getElementById('btn-perfil'), null);
        assert.equal(app.w.document.getElementById('pin'), null);
        assert.equal(app.$('vista-tanda').hidden, false);
        app.pulsar('tab-mesa');
        assert.equal(app.$('vista-mesa').hidden, false);
        assert.equal(app.$('vista-tanda').hidden, true);
        app.pulsar('tab-parametros');
        assert.equal(app.$('vista-parametros').hidden, false);
        assert.equal(app.$('vista-mesa').hidden, true);
        app.pulsar('tab-tanda');
        assert.equal(app.$('pinza-cerrar').disabled, false);        // la pinza a mano, desde el principio (RAPID parado)
        assert.equal(app.$('pinza-abrir').disabled, false);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('el modo Real se ve: cabecera y ajustes en ambar con el texto MODO REAL; en simulacion no aparece', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.w.document.body.getAttribute('data-modo'), 'sim');
        assert.equal(app.$('banda-modo').hidden, true);
        assert.equal(app.$('marca-real').hidden, true);
        app.pulsar('modo-real');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE', 'modo real escrito en RAPID');
        assert.equal(app.w.document.body.getAttribute('data-modo'), 'real');
        assert.equal(app.$('banda-modo').hidden, false);
        assert.match(app.texto('banda-modo'), /^MODO REAL/);
        assert.equal(app.$('marca-real').hidden, false);
    } finally { app.cerrar(); }
});

test('al terminar la tanda sale el resumen y la linea queda en tandas/historial.csv de la carpeta de la app', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.$('resumen-tanda').hidden, true);            // ninguna tanda acabada todavia
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup de confirmacion');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        app.pulsarFp('btn-caja');
        await hasta(() => app.texto('banner-titulo') === 'Tanda terminada', 'fin de la tanda', 8000);
        await hasta(() => app.$('resumen-tanda').hidden === false, 'resumen visible');
        assert.equal(app.texto('resumen-titulo'), 'Resumen de la tanda');
        assert.equal(app.$('pasos').hidden, true);                    // el resumen sustituye a los pasos
        assert.match(app.texto('resumen-datos'), /ResultadoTerminada/);
        assert.match(app.texto('resumen-datos'), /Cajas colocadas1 de 1/);
        assert.match(app.texto('resumen-datos'), /Pinza/);
        await hasta(() => /Anotada en/.test(app.texto('resumen-historial')), 'historial anotado');
        const lineas = app.sim.ficheros['$HOME/WebApps/CajaPinza/datos/tandas/historial.csv'].trim().split('\n');
        assert.equal(lineas[0], L.CABECERA_HISTORIAL);
        assert.equal(lineas.length, 2);
        assert.match(lineas[1], /;simulacion;1;1;terminada;/);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('programa parado a mitad de tanda: aviso y botones bloqueados', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        app.sim.stop();
        await hasta(() => app.texto('banner-titulo') === 'Programa parado', 'parado');
        assert.equal(app.fpHabilitado('btn-caja'), false);
        assert.match(app.texto('motivo-caja'), /Play/);
    } finally { app.cerrar(); }
});

test('en real: sin lista de giros y el boton CAJA EN POSICION arranca el EGM', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('modo-real');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE', 'modo real');
        assert.match(app.texto('lista-giros'), /cámara/);
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        assert.match(app.popup().join(' '), /real/);
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        assert.match(app.texto('banner-detalle'), /Coloca la caja/);
        app.pulsarFp('btn-caja');
        await hasta(() => app.texto('banner-titulo') === 'EGM abierto: a por la caja', 'EGM abierto');
        await hasta(() => app.texto('g-pc') !== '—', 'giro leido por el PC');
        assert.equal(app.texto('g-rapid'), '—');
    } finally { app.cerrar(); }
});

test('pestana Mesa: los campos escriben las PERS de la mesa y el dibujo y la capacidad se actualizan', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.$('vista-mesa').hidden, true);
        app.pulsar('tab-mesa');
        assert.equal(app.$('vista-mesa').hidden, false);
        assert.equal(app.$('vista-tanda').hidden, true);
        assert.match(app.texto('mesa-resumen'), /Caben 5 cajas de 200 × 200 × 200 mm/);
        assert.equal(app.$('svg-mesa').querySelectorAll('rect.hueco').length, 5);
        assert.ok(app.$('svg-mesa').querySelectorAll('rect.mesa-rojo').length > 0);   // lo que el robot no alcanza
        assert.match(app.$('svg-mesa').textContent, /largo 1200 mm \(x\)/);
        assert.equal(app.w.document.querySelector('#in-mesaLargo .fp-components-input-container p').textContent, '1200');

        // se escribe como lo haria el teclado numerico de ABB
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.campos.mesaHueco.onchange('20');
        ui.campos.mesaY0.onchange('360.5');
        await hasta(() => app.sim.valor('mesaHueco') === '20' && app.sim.valor('mesaY0') === '360.5', 'PERS de la mesa escritas');
        ui.campos.mesaLargo.onchange('99999');   // se limita al maximo que acepta la app
        await hasta(() => app.sim.valor('mesaLargo') === '4000', 'largo limitado');

        // caja de referencia: tambien se escribe y cambia la estimacion
        ui.campos.cajaLargo.onchange('150');
        ui.campos.cajaAncho.onchange('100');
        ui.campos.cajaAlto.onchange('120');
        await hasta(() => app.sim.valor('cajaLargo') === '150' && app.sim.valor('cajaAncho') === '100' && app.sim.valor('cajaAlto') === '120', 'caja de referencia');
        await hasta(() => app.texto('mesa-resumen').includes('150 × 100 × 120 mm'), 'resumen con la caja de referencia');

        app.pulsar('mesa-sim');   // vuelve a las medidas de la simulacion
        await hasta(() => app.sim.valor('mesaLargo') === '1200' && app.sim.valor('mesaHueco') === '40' && app.sim.valor('mesaX0') === '-900' && app.sim.valor('mesaY0') === '150', 'medidas de la simulacion');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('cajas de tamanos distintos: el interruptor escribe cajasVariables; apagado, INICIAR se bloquea si no caben', async () => {
    const app = await abrir({egmMaxPos: 1000});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.sim.valor('cajasVariables'), 'TRUE');   // por defecto: cajas de tamaños distintos
        app.pulsar('c-mas'); app.pulsar('c-mas');
        await hasta(() => app.sim.valor('nCajas') === '3', '3 cajas');
        await hasta(() => app.fpHabilitado('btn-iniciar') === true, 'con cajas distintas INICIAR no se bloquea: el PC comprueba cada caja');
        app.pulsar('tab-mesa');
        const interruptor = () => app.w.document.querySelector('#sw-variables .fp-components-switch-container').click();
        interruptor();
        await hasta(() => app.sim.valor('cajasVariables') === 'FALSE', 'cajasVariables apagado');
        // se puede iniciar igualmente (la estimacion es solo una estimacion)
        await hasta(() => app.fpHabilitado('btn-iniciar') === true, 'INICIAR no se bloquea');
        interruptor();
        await hasta(() => app.sim.valor('cajasVariables') === 'TRUE', 'cajasVariables encendido');
        await hasta(() => app.fpHabilitado('btn-iniciar') === true, 'INICIAR ya no se bloquea');
    } finally { app.cerrar(); }
});

test('el limite del EGM se cambia desde la app, pero pide confirmacion', async () => {
    const app = await abrir({egmMaxPos: 1000});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-mesa');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.campos.egmMaxPos.onchange('1500');
        await hasta(() => app.popup().length > 0, 'popup de confirmacion');
        assert.match(app.popup().join(' '), /¿Cambiarlo de 1000 a 1500 mm\?/);
        app.pulsarPopup('Cancel');
        await dormir(80);
        assert.equal(app.sim.valor('egmMaxPos'), '1000');
        ui.campos.egmMaxPos.onchange('1500');
        await hasta(() => app.popup().length > 0, 'popup otra vez');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('egmMaxPos') === '1500', 'egmMaxPos escrito');
        await hasta(() => /Caben 5 cajas/.test(app.texto('mesa-resumen')), 'mas sitio con el limite nuevo');
    } finally { app.cerrar(); }
});

test('el interruptor de mensajes escribe hmiMensajes', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.sim.valor('hmiMensajes'), 'FALSE');   // por defecto, apagado
        const interruptor = () => app.w.document.querySelector('#sw-mensajes .fp-components-switch-container').click();
        interruptor();
        await hasta(() => app.sim.valor('hmiMensajes') === 'TRUE', 'mensajes encendidos');
        interruptor();
        await hasta(() => app.sim.valor('hmiMensajes') === 'FALSE', 'mensajes apagados');
    } finally { app.cerrar(); }
});

test('ABORTAR: confirma, para RAPID, vuelve al principio y deja la app como al arrancar', async () => {
    const app = await abrir();
    try {
        assert.equal(app.fpHabilitado('btn-abortar'), false);            // programa parado
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        // tres cajas: la tanda sigue en marcha mientras se pulsa ABORTAR (con una sola acabaria antes de tiempo)
        app.pulsar('c-mas'); app.pulsar('c-mas');
        await hasta(() => app.sim.valor('nCajas') === '3', 'tres cajas');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        app.pulsarFp('btn-caja');
        await hasta(() => app.texto('banner-titulo') === 'EGM abierto: a por la caja', 'EGM abierto');
        assert.equal(app.fpHabilitado('btn-abortar'), true);

        app.pulsarFp('btn-abortar');
        await hasta(() => app.popup().length > 0, 'confirmacion de abortar');
        assert.match(app.popup().join(' '), /paro de emergencia del FlexPendant/);
        app.pulsarPopup('Cancel');
        await dormir(80);
        // cancelar no hace nada: el aviso de «abortada» no aparece (con una caja la tanda puede acabar sola en esos 80 ms)
        assert.doesNotMatch(app.texto('avisos'), /Tanda abortada desde la app/);

        app.pulsarFp('btn-abortar');
        await hasta(() => app.popup().length > 0, 'confirmacion otra vez');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.ejecucion() === 'stopped', 'RAPID parado');
        await hasta(() => app.sim.valor('hmiFase') === String(L.FASES.PARADO), 'fase a 0');
        await hasta(() => app.texto('banner-titulo') === 'Sin arrancar', 'la app muestra sin arrancar');
        assert.match(app.texto('avisos'), /Tanda abortada desde la app/);
        assert.equal(app.fpHabilitado('btn-abortar'), false);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('las medidas de la caja en curso se ven en la orientacion', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('orient-medidas') === 'Medidas: 200 x 200 x 200 mm', 'medidas de la caja');
    } finally { app.cerrar(); }
});

test('si la tanda no cabe en la mesa, INICIAR queda bloqueado y lo explica', async () => {
    const app = await abrir({egmMaxPos: 1000, valores: {cajasVariables: 'FALSE'}});   // limite de RAPID por defecto: caben 2 cajas iguales
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('c-mas'); app.pulsar('c-mas');   // 3 cajas
        await hasta(() => app.sim.valor('nCajas') === '3', '3 cajas');
        // tecnico: aviso con opcion de iniciar igualmente (la confirmacion lo repite)
        await hasta(() => app.fpHabilitado('btn-iniciar') === true, 'el tecnico puede iniciar');
        assert.match(app.texto('avisos'), /caben 2 cajas y la tanda tiene 3\. Puedes iniciar igualmente/);
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        assert.match(app.popup().join(' '), /estimación de la app dice que en la mesa caben 2 cajas y la tanda tiene 3/);
        app.pulsarPopup('Cancel');
        await dormir(100);
        assert.equal(app.sim.valor('hmiIniciar'), 'FALSE');
        assert.match(app.texto('nota-capacidad'), /admite 2 cajas/);
        assert.equal(app.$('nota-capacidad').classList.contains('mala'), true);
        app.pulsar('c-menos');                                      // con 2 cajas ya caben: desaparece el aviso
        await hasta(() => !/Puedes iniciar igualmente/.test(app.texto('avisos')), 'sin aviso con 2 cajas');
        assert.equal(app.fpHabilitado('btn-iniciar'), true);
    } finally { app.cerrar(); }
});

test('mientras la tanda esta en marcha los campos de la mesa se bloquean y el hueco actual se marca', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        app.pulsar('tab-mesa');
        assert.equal(app.$('mesa-sim').disabled, true);
        // en simulacion el tamano (largo y ancho) se puede cambiar durante la tanda; lo demas, no
        assert.match(app.texto('nota-mesa'), /largo y el ancho/);
        assert.equal(app.$('svg-mesa').querySelectorAll('rect.hueco-actual').length, 1);
        assert.equal(app.w.document.querySelector('#in-mesaX0 .fp-components-input').className.includes('disabled'), true);
        assert.equal(app.w.document.querySelector('#in-mesaLargo .fp-components-input').className.includes('disabled'), false);
    } finally { app.cerrar(); }
});

test('al cambiar el tamano de la mesa en simulacion la app escribe el fichero que dibuja el 3D', async () => {
    const app = await abrir({valores: {mesaLargo: '900'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-mesa');
        app.pulsar('sent-x-menos');
        await hasta(() => app.sim.ficheros['$HOME/mesa.csv'] !== undefined, 'mesa.csv escrito');
        assert.equal(app.sim.ficheros['$HOME/mesa.csv'], '-1120.0;342.0;-900.0;1000.0;320.0;0.0');
    } finally { app.cerrar(); }
});

test('cambiar de modo pone los ajustes por defecto de ese modo, y se pueden volver a cambiar', async () => {
    const app = await abrir({valores: {indiceFijo: '7', cajasVariables: 'FALSE', hmiConfirmar: 'FALSE'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        // pulsar el modo que ya esta activo no toca los ajustes del usuario
        app.pulsar('modo-sim');
        await dormir(400);
        assert.deepEqual([app.sim.valor('indiceFijo'), app.sim.valor('cajasVariables'), app.sim.valor('hmiConfirmar')], ['7', 'FALSE', 'FALSE']);
        // real: esperar CAJA EN POSICION activado
        app.pulsar('modo-real');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE' && app.sim.valor('hmiConfirmar') === 'TRUE', 'real con esperar el boton');
        // y se puede desactivar si se quiere
        app.w.document.querySelector('#sw-confirmar .fp-components-switch-container').click();
        await hasta(() => app.sim.valor('hmiConfirmar') === 'FALSE', 'confirmar apagado a mano en real');
        // simulacion: giros al azar y cajas de tamaños distintos
        app.pulsar('modo-sim');
        await hasta(() => app.sim.valor('modoSimulacion') === 'TRUE' && app.sim.valor('indiceFijo') === '0' && app.sim.valor('cajasVariables') === 'TRUE', 'simulacion al azar y cajas distintas');
        assert.equal(app.sim.valor('hmiConfirmar'), 'FALSE');   // la simulacion no toca el boton
        assert.equal(app.$('giro-azar').classList.contains('activo'), true);
        app.pulsar('giro-fijo');
        await hasta(() => app.sim.valor('indiceFijo') === '7', 'giro fijo a mano en simulacion');
    } finally { app.cerrar(); }
});

test('los ajustes se guardan en RAPID: abrir la app no los toca y al volver a abrirla siguen', async () => {
    const app1 = await abrir({valores: {nCajas: '4', indiceFijo: '5', hmiMensajes: 'TRUE', hmiConfirmar: 'FALSE', cajasVariables: 'FALSE'}});
    const sim = app1.sim;
    try {
        sim.play();
        await hasta(() => app1.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        await dormir(400);
        // la app no escribe nada al abrir: lo que habia en RAPID sigue igual y es lo que se ve
        assert.deepEqual([sim.valor('nCajas'), sim.valor('indiceFijo'), sim.valor('hmiMensajes'), sim.valor('hmiConfirmar'), sim.valor('cajasVariables')],
            ['4', '5', 'TRUE', 'FALSE', 'FALSE']);
        assert.equal(app1.texto('c-valor'), '4');
        app1.pulsar('c-mas');
        await hasta(() => sim.valor('nCajas') === '5', 'cajas escritas');
    } finally { app1.cerrar(true); }
    // "cerrar el FlexPendant": otra instancia de la app contra el mismo RAPID
    const app2 = await abrir(null, sim);
    try {
        await hasta(() => app2.texto('c-valor') === '5', 'la app nueva lee las 5 cajas');
        assert.equal(sim.valor('indiceFijo'), '5');
        assert.equal(app2.$('giro-fijo').classList.contains('activo'), true);
        assert.equal(sim.valor('hmiMensajes'), 'TRUE');
    } finally { app2.cerrar(); }
});

test('con los valores por defecto de RAPID la mesa de la simulacion da sitio a 8 cajas y el limite es 1500', async () => {
    const app = await abrir({egmMaxPos: 1500, valores: {mesaX0: '-900', mesaY0: '150'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-mesa');
        await hasta(() => /Caben 8 cajas de 200 × 200 × 200 mm/.test(app.texto('mesa-resumen')), 'caben 8');
        assert.equal(app.sim.valor('egmMaxPos'), '1500');
    } finally { app.cerrar(); }
});

test('la tarjeta Pinza muestra abierta, cerrada y cuantas ordenes se han visto en la tanda', async () => {
    const app = await abrir({valores: {hmiConfirmar: 'FALSE'}});
    const led = (id) => app.$(id).className;
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        // antes de empezar: abierta, sin ordenes
        await hasta(() => app.texto('pinza-titulo') === 'ABIERTA', 'pinza abierta al empezar');
        assert.equal(led('pinza-led-orden'), 'led off');
        assert.equal(led('pinza-led-conf'), 'led off');
        assert.match(app.texto('pinza-resumen'), /cerrar 0 · abrir 0$/);

        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');

        // RAPID cierra: orden y confirmacion encendidas
        await hasta(() => app.texto('pinza-titulo') === 'CERRADA', 'pinza cerrada');
        assert.equal(led('pinza-led-orden'), 'led on');
        assert.equal(led('pinza-led-conf'), 'led on');
        assert.equal(app.$('pinza').className, 'pinza tono-ok');
        assert.match(app.texto('pinza-resumen'), /cerrar 1 · abrir 0 · última: cerrar \(caja 1\)/);

        // RAPID abre: las dos se apagan
        await hasta(() => app.texto('pinza-titulo') === 'ABIERTA' && /abrir 1/.test(app.texto('pinza-resumen')), 'pinza abierta otra vez');
        assert.equal(led('pinza-led-orden'), 'led off');
        assert.match(app.texto('pinza-resumen'), /cerrar 1 · abrir 1 · última: abrir \(caja 1\)/);
        await hasta(() => app.texto('banner-titulo') === 'Tanda terminada', 'fin de la tanda', 8000);
        assert.match(app.texto('pinza-resumen'), /cerrar 1 · abrir 1/);   // se conserva al terminar
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('la pestana Parametros tiene sus secciones y el limite del EGM ya no esta en la pestana Mesa', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.$('vista-parametros').hidden, true);
        app.pulsar('tab-parametros');
        assert.equal(app.$('vista-parametros').hidden, false);
        assert.equal(app.$('vista-tanda').hidden, true);
        assert.equal(app.$('vista-mesa').hidden, true);
        assert.deepEqual(Array.from(app.$('param-nav').querySelectorAll('button')).map((b) => b.textContent),
            ['Recogida', 'Cámara', 'Pinza y agarre', 'Carga de la pinza', 'Tiempos', 'Movimiento y seguridad']);
        // una seccion cada vez
        assert.equal(app.$('psec-recogida').hidden, false);
        assert.equal(app.$('psec-pinza').hidden, true);
        app.pulsar('pnav-pinza');
        assert.equal(app.$('psec-pinza').hidden, false);
        assert.equal(app.$('psec-recogida').hidden, true);
        // el limite del EGM esta en Movimiento y seguridad, no en la pestana Mesa
        assert.ok(app.$('psec-movimiento').querySelector('#in-egmMaxPos'));
        assert.equal(app.$('vista-mesa').querySelector('#in-egmMaxPos'), null);
        // todos los campos numericos de la ventana existen y muestran el valor de RAPID
        assert.equal(app.w.document.querySelector('#in-seguroZ .fp-components-input-container p').textContent, '543');
        assert.equal(app.w.document.querySelector('#in-tMaxPinza .fp-components-input-container p').textContent, '3');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('un ajuste normal de Parametros se escribe en la PERS de RAPID al instante', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.campos.tAgarre.onchange('1.5');
        ui.campos.tSuelta.onchange('0.5');
        ui.campos.aperturaPinza.onchange('90');
        ui.campos.tMaxPinza.onchange('0');   // por debajo del minimo: se limita a 0.5
        await hasta(() => app.sim.valor('tAgarre') === '1.5' && app.sim.valor('tSuelta') === '0.5' && app.sim.valor('aperturaPinza') === '90', 'PERS escritas');
        await hasta(() => app.sim.valor('tMaxPinza') === '0.5', 'tMaxPinza limitado');
        // la caja de referencia (200 de ancho) no cabe en una apertura de 90: la app avisa
        await hasta(() => /no se puede agarrar/.test(app.texto('avisos')), 'aviso de agarre');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('un ajuste protegido de Parametros pide confirmacion antes de escribirse', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.campos.velocidad.onchange('40');
        await hasta(() => app.popup().length > 0, 'popup');
        assert.match(app.popup().join(' '), /Empieza lento/);
        assert.match(app.popup().join(' '), /¿Cambiarlo de 100 a 40 mm\/s\?/);
        app.pulsarPopup('Cancel');
        await dormir(120);
        assert.equal(app.sim.valor('velocidad'), '100');
        ui.campos.velocidad.onchange('500');   // se limita a 100: el tope del puente
        await hasta(() => app.popup().length > 0, 'popup otra vez');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('velocidad') === '100', 'velocidad limitada al tope');
        ui.campos.seguroZ.onchange('560');
        await hasta(() => app.popup().length > 0, 'popup del punto de espera');
        assert.match(app.popup().join(' '), /Punto de espera/);
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('seguroZ') === '560', 'seguroZ escrito');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('los modos de Parametros: la altura de agarre cambia que campo vale y la camara solo en real', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        // agarre por porcentaje: vale el porcentaje y no el hundimiento
        assert.equal(app.$('par-agarreModo-0').classList.contains('activo'), true);
        assert.equal(app.$('pitem-agarrePorcentaje').classList.contains('inactivo'), false);
        assert.equal(app.$('pitem-agarreHundimiento').classList.contains('inactivo'), true);
        assert.match(app.texto('pnota-agarreHundimiento'), /Solo con el modo Desde la tapa/);
        app.pulsar('par-agarreModo-1');
        await hasta(() => app.sim.valor('agarreModo') === '1', 'agarre desde la tapa');
        await hasta(() => app.$('pitem-agarreHundimiento').classList.contains('inactivo') === false, 'hundimiento activo');
        assert.equal(app.$('pitem-agarrePorcentaje').classList.contains('inactivo'), true);
        assert.equal(app.$('par-agarreModo-1').classList.contains('activo'), true);

        // la camara no vale en simulacion
        assert.equal(app.$('par-recogidaModo-1').disabled, true);
        assert.match(app.texto('pnota-recogidaModo'), /Solo en Real/);
        app.pulsar('par-recogidaModo-1');
        await dormir(120);
        assert.equal(app.sim.valor('recogidaModo'), '0');
        // en real: Fija o Camara, y con camara se activan la zona permitida y las correcciones
        app.pulsar('modo-real');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE', 'modo real');
        await hasta(() => app.$('par-recogidaModo-1').disabled === false, 'recogida elegible en real');
        assert.equal(app.$('pitem-camaraOffsetX').classList.contains('inactivo'), true);   // modo Fija
        app.pulsar('par-recogidaModo-1');
        await hasta(() => app.sim.valor('recogidaModo') === '1', 'recogida con camara');
        await hasta(() => app.$('pitem-camaraOffsetX').classList.contains('inactivo') === false, 'correcciones activas');
        assert.equal(app.$('pitem-recogidaTolX').classList.contains('inactivo'), false);
        assert.equal(app.$('pitem-tMaxCamara').classList.contains('inactivo'), false);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('con la tanda en marcha, los ajustes de Parametros se bloquean', async () => {
    const app = await abrir({valores: {hmiConfirmar: 'FALSE'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('hmiFase') !== String(L.FASES.ESPERA_INICIAR), 'tanda en marcha');
        await hasta(() => app.$('pitem-tAgarre').classList.contains('inactivo'), 'ajuste bloqueado');
        assert.match(app.texto('pnota-tAgarre'), /Bloqueado mientras la tanda está en marcha/);
        assert.equal(app.$('par-agarreModo-1').disabled, true);
        const antes = app.sim.valor('tAgarre');
        app.w.CajaPinzaPrueba.ui.campos.tAgarre.onchange('9');
        await dormir(120);
        assert.equal(app.sim.valor('tAgarre'), antes);
    } finally { app.cerrar(); }
});

// ---------------------------------------------------------------- valores por defecto y fichero CSV
const CARPETA = '$HOME/WebApps/CajaPinza/datos/parametros';

test('Valores por defecto: pide confirmacion, repone lo modificado (tambien mesa y protegidos) y no toca lo de la tanda', async () => {
    const app = await abrir({valores: {velocidad: '40', tAgarre: '1.5', mesaHueco: '25', seguroZ: '560', nCajas: '3', hmiMensajes: 'TRUE'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        app.pulsar('par-defecto');
        await hasta(() => app.popup().length > 0, 'popup');
        const texto = app.popup().join(' | ');
        assert.match(texto, /valores por defecto del módulo en \d+ ajustes/);
        assert.match(texto, /Incluye ajustes protegidos: .*Velocidad máxima.*Punto de espera Z/);
        assert.match(texto, /guárdalos antes en un fichero/);
        app.pulsarPopup('Cancel');
        await dormir(150);
        assert.equal(app.sim.valor('velocidad'), '40');
        app.pulsar('par-defecto');
        await hasta(() => app.popup().length > 0, 'popup otra vez');
        app.pulsarPopup('OK');
        await hasta(() => ['velocidad', 'tAgarre', 'mesaHueco', 'seguroZ'].every((c) => app.sim.valor(c) === {velocidad: '100', tAgarre: '0', mesaHueco: '40', seguroZ: '543'}[c]), 'ajustes repuestos');
        assert.match(app.texto('par-estado'), /Valores por defecto puestos en \d+ ajustes/);
        assert.equal(app.sim.valor('nCajas'), '3');            // lo de cada tanda no se toca
        assert.equal(app.sim.valor('hmiMensajes'), 'TRUE');
        // ya estan todos: lo dice y no pregunta
        app.pulsar('par-defecto');
        await dormir(150);
        assert.equal(app.popup().length, 0);
        assert.match(app.texto('par-estado'), /ya tienen su valor por defecto/);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Guardar: escribe el CSV en la carpeta de la app con el nombre elegido y pide confirmacion para sustituirlo', async () => {
    const app = await abrir({valores: {velocidad: '40', tAgarre: '1.5'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        await hasta(() => /Aún no hay ningún fichero guardado/.test(app.texto('par-ficheros')), 'lista vacia');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.nombreFichero.text = 'lab 1.csv';   // el .csv se admite y se ignora
        app.pulsar('par-guardar');
        await hasta(() => app.sim.ficheros[CARPETA + '/lab 1.csv'] !== undefined, 'fichero escrito');
        const csv = app.sim.ficheros[CARPETA + '/lab 1.csv'];
        assert.match(csv, /^parametro;valor;unidad;descripcion\r\n/);
        assert.match(csv, /\r\nvelocidad;40;mm\/s;/);
        assert.match(csv, /\r\ntAgarre;1\.5;s;/);
        assert.match(app.texto('par-estado'), /Guardado en \$HOME\/WebApps\/CajaPinza\/datos\/parametros\/lab 1\.csv \(\d+ ajustes\)/);
        await hasta(() => app.texto('par-ficheros') === 'lab 1.csv', 'el fichero sale en la lista');
        // otra vez con el mismo nombre: pregunta antes de sustituir
        app.sim.pers.tAgarre = '3';
        await hasta(() => app.w.document.querySelector('#in-tAgarre .fp-components-input-container p').textContent === '3', 'la app ve el cambio');
        app.pulsar('par-guardar');
        await hasta(() => app.popup().length > 0, 'popup de sustitucion');
        assert.match(app.popup().join(' '), /Ya existe lab 1\.csv/);
        app.pulsarPopup('Cancel');
        await dormir(150);
        assert.match(app.sim.ficheros[CARPETA + '/lab 1.csv'], /\r\ntAgarre;1\.5;s;/);   // sin cambios
        app.pulsar('par-guardar');
        await hasta(() => app.popup().length > 0, 'popup otra vez');
        app.pulsarPopup('OK');
        await hasta(() => /\r\ntAgarre;3;s;/.test(app.sim.ficheros[CARPETA + '/lab 1.csv']), 'fichero sustituido');
        await dormir(80);   // deja terminar el aviso y la lista que siguen al guardado
        // tocar un fichero tocando el chip: el nombre se rellena
        ui.nombreFichero.text = 'otro';
        app.w.document.querySelector('#par-ficheros button').click();
        assert.equal(ui.nombreFichero.text, 'lab 1');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('un nombre de fichero no valido no escribe nada y lo explica', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        const ui = app.w.CajaPinzaPrueba.ui;
        for (const nombre of ['', '../x', 'a/b', 'niño']) {
            ui.nombreFichero.text = nombre;
            app.pulsar('par-guardar');
            await dormir(60);
            assert.equal(app.$('par-estado').className, 'param-estado error', JSON.stringify(nombre));
        }
        assert.match(app.texto('par-estado'), /letras, números/);
        assert.deepEqual(Object.keys(app.sim.ficheros), []);
        ui.nombreFichero.text = 'ok';
        app.pulsar('par-cargar');
        await hasta(() => /No encuentro \$HOME\/WebApps\/CajaPinza\/datos\/parametros\/ok\.csv/.test(app.texto('par-estado')), 'no existe');
        assert.equal(app.$('par-estado').className, 'param-estado error');
    } finally { app.cerrar(); }
});

test('Cargar: lee el CSV, enseña lo que cambia, ignora lo que no vale y escribe en RAPID al aceptar', async () => {
    const csv = ['parametro;valor;unidad;descripcion', 'velocidad;40;mm/s;x', 'tAgarre;1,5;s;x', 'mesaX0;-850;mm;x', 'nCajas;9;;x',
        'tMaxPinza;0.1;s;x', 'agarreModo;1;;x'].join('\r\n');
    const app = await abrir({ficheros: {[CARPETA + '/prueba.csv']: csv}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        await hasta(() => app.texto('par-ficheros') === 'prueba.csv', 'lista de ficheros');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.nombreFichero.text = 'prueba';
        app.pulsar('par-cargar');
        await hasta(() => app.popup().length > 0, 'popup');
        const texto = app.popup().join(' | ');
        assert.match(texto, /prueba\.csv: cambian 4 de 4 ajustes/);
        assert.match(texto, /Velocidad máxima: 100 → 40 mm\/s/);
        assert.match(texto, /Incluye ajustes protegidos: Velocidad máxima/);
        assert.match(texto, /Se ignoran 2 líneas: línea 5 \(nCajas\): ajuste desconocido; línea 6 \(tMaxPinza\): fuera de margen/);
        assert.equal(app.sim.valor('velocidad'), '100');   // todavia no
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('velocidad') === '40' && app.sim.valor('tAgarre') === '1.5'
            && app.sim.valor('mesaX0') === '-850' && app.sim.valor('agarreModo') === '1', 'ajustes cargados');
        assert.equal(app.sim.valor('nCajas'), '1');   // lo que el fichero trae de mas no se aplica
        assert.equal(app.sim.valor('tMaxPinza'), '3');
        assert.match(app.texto('par-estado'), /Cargados 4 ajustes de \$HOME\/WebApps\/CajaPinza\/datos\/parametros\/prueba\.csv/);
        // cargarlo otra vez no cambia nada
        app.pulsar('par-cargar');
        await hasta(() => /ya valen lo mismo/.test(app.texto('par-estado')), 'sin cambios');
        assert.equal(app.popup().length, 0);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Guardar y cargar de vuelta: lo guardado se recupera despues de cambiarlo', async () => {
    const app = await abrir({valores: {velocidad: '60', seguroX: '580', aperturaPinza: '90', recogidaTolX: '30'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.nombreFichero.text = 'mi puesta';
        app.pulsar('par-guardar');
        await hasta(() => app.sim.ficheros[CARPETA + '/mi puesta.csv'] !== undefined, 'guardado');
        // se vuelve a los valores por defecto y se carga lo guardado
        app.pulsar('par-defecto');
        await hasta(() => app.popup().length > 0, 'popup defectos');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('velocidad') === '100' && app.sim.valor('aperturaPinza') === '0', 'por defecto');
        app.pulsar('par-cargar');
        await hasta(() => app.popup().length > 0, 'popup carga');
        // los 4 de arriba, la zona de la mesa y el agarre al 50 % del arnes de pruebas, que tambien se guardan y se recuperan
        assert.match(app.popup().join(' '), /cambian 7 de \d+ ajustes/);
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('velocidad') === '60' && app.sim.valor('seguroX') === '580'
            && app.sim.valor('aperturaPinza') === '90' && app.sim.valor('recogidaTolX') === '30', 'recuperado');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Cargar y Valores por defecto se bloquean con la tanda en marcha; Guardar sigue valiendo', async () => {
    const app = await abrir({valores: {hmiConfirmar: 'FALSE'}, ficheros: {[CARPETA + '/a.csv']: 'velocidad;40'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.$('par-cargar').disabled, false);
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'popup');
        app.pulsarPopup('OK');
        await hasta(() => app.$('par-cargar').disabled && app.$('par-defecto').disabled, 'botones bloqueados');
        assert.equal(app.$('par-guardar').disabled, false);
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.nombreFichero.text = 'en marcha';
        app.pulsar('par-guardar');
        await hasta(() => app.sim.ficheros[CARPETA + '/en marcha.csv'] !== undefined, 'guardar vale en marcha');
    } finally { app.cerrar(); }
});

test('si el controlador no deja usar ficheros, la app lo dice con el motivo', async () => {
    const app = await abrir({falloFicheros: 'sin permiso de fileservice'});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.nombreFichero.text = 'x';
        app.pulsar('par-guardar');
        await hasta(() => /No he podido guardar \$HOME\/WebApps\/CajaPinza\/datos\/parametros\/x\.csv/.test(app.texto('par-estado')), 'error al guardar');
        assert.match(app.texto('par-estado'), /sin permiso de fileservice/);
        app.pulsar('par-cargar');
        await hasta(() => /No encuentro \$HOME\/WebApps\/CajaPinza\/datos\/parametros\/x\.csv/.test(app.texto('par-estado')) && /sin permiso/.test(app.texto('par-estado')), 'error al cargar');
        assert.equal(app.$('par-estado').className, 'param-estado error');
    } finally { app.cerrar(); }
});

test('la carpeta de fotos se elige con botones entre las que da el PC, se ve el numero de fotos y Valores por defecto la deja en la camara de la celda', async () => {
    const dicho = [];
    const app = await abrir({valores: {modoSimulacion: 'FALSE', camaraLista1: '"juego_a;juego_b"', camaraLista2: '"celda"'},
        camara: (carpeta) => { dicho.push(carpeta); return carpeta === 'celda' ? {fotos: 3, estado: 'ok'} : {fotos: 0, estado: 'no existe'}; }});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        app.pulsar('pnav-camara');
        assert.equal(app.$('psec-camara').hidden, false);
        // los botones salen de la lista del PC: la camara de la celda y tres carpetas
        const botones = () => Array.from(app.$('pcar-camaraCarpeta').querySelectorAll('button')).map((b) => b.textContent);
        assert.deepEqual(botones(), ['La del PC', 'juego_a', 'juego_b', 'celda']);
        assert.equal(app.$('par-camaraCarpeta-0').classList.contains('activo'), true);
        assert.equal(app.texto('plect-camaraFotos'), '—');
        // elegir una: se escribe en la PERS y, cuando el PC responde, se ve cuantas fotos tiene
        app.pulsar('par-camaraCarpeta-3');
        await hasta(() => app.sim.valor('camaraCarpeta') === '"celda"', 'carpeta escrita en RAPID');
        await hasta(() => app.texto('plect-camaraFotos') === '3 fotos', 'el PC cuenta las fotos');
        assert.equal(app.texto('plect-camaraEstado'), 'ok');
        assert.equal(app.$('par-camaraCarpeta-3').classList.contains('activo'), true);
        assert.equal(app.$('par-camaraCarpeta-0').classList.contains('activo'), false);
        app.pulsar('par-camaraCarpeta-1');
        await hasta(() => app.texto('plect-camaraEstado') === 'no existe', 'estado de una carpeta que el PC no abre');
        assert.deepEqual(dicho, ['celda', 'juego_a']);
        // Valores por defecto: la carpeta vuelve a la camara de la celda (aunque no sea numerica)
        app.pulsar('par-defecto');
        await hasta(() => app.popup().length > 0, 'popup de valores por defecto');
        assert.match(app.popup().join(' '), /valores por defecto del módulo en \d+ ajustes/);
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('camaraCarpeta') === '""', 'carpeta vuelta a la camara de la celda');
        await hasta(() => app.$('par-camaraCarpeta-0').classList.contains('activo'), 'boton de la camara de la celda activo');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('en simulacion los botones de la carpeta de fotos estan apagados y la app no escribe nada', async () => {
    const app = await abrir({valores: {camaraLista1: '"juego_a"'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        app.pulsar('pnav-camara');
        assert.equal(app.$('par-camaraCarpeta-1').disabled, true);
        assert.match(app.texto('pnota-camaraCarpeta'), /Solo en Real/);
        app.pulsar('par-camaraCarpeta-1');
        await dormir(120);
        assert.equal(app.sim.valor('camaraCarpeta'), '""');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

// ---------------------------------------------------------------- visita 1 al laboratorio: pinza a mano, posiciones, valores de la visita y cuerda
// Pulsa un boton (de la pagina o de ABB, con fp = true), espera el popup que sale, comprueba su texto y pulsa OK (o `boton`).
const confirmar = async (app, id, regex, boton, fp) => {
    const antes = app.popup().length;
    if (fp) { app.pulsarFp(id); } else { app.pulsar(id); }
    await hasta(() => app.popup().length > antes, 'popup de confirmacion de ' + id);
    if (regex) { assert.match(app.popup().join(' '), regex); }
    app.pulsarPopup(boton || 'OK');
};

test('pinza a mano: Cerrar y Abrir escriben la salida, miden lo que tarda la confirmacion y no cuentan como ordenes de la tanda', async () => {
    const app = await abrir({retardoPinza: 60});
    try {
        assert.equal(app.$('pinza-cerrar').disabled, false);         // RAPID parado: se puede
        assert.equal(app.texto('pinza-motivo'), '');
        assert.equal(app.texto('pinza-titulo'), 'ABIERTA');
        await confirmar(app, 'pinza-cerrar', /Se moverá la pinza: manos fuera.*PinzaCerrar = 1.*Medirá lo que tarda en llegar la confirmación \(PinzaCerrada\)/s);
        await hasta(() => /^Confirmada en 0,\d s\.$/.test(app.texto('pinza-prueba')), 'confirmada');
        assert.deepEqual(app.sim.escritas, [{senal: 'PinzaCerrar', valor: 1}]);
        assert.equal(app.$('pinza-prueba').className, 'pinza-prueba tono-ok');
        await hasta(() => app.texto('pinza-titulo') === 'CERRADA', 'la tarjeta ve la pinza cerrada');
        assert.match(app.texto('pinza-resumen'), /cerrar 0 · abrir 0$/);        // lo hecho a mano no es una orden de la tanda
        // cancelar no escribe nada
        await confirmar(app, 'pinza-abrir', /PinzaCerrar = 0/, 'Cancel', false);
        await dormir(150);
        assert.equal(app.sim.escritas.length, 1);
        // abrir: la confirmacion baja
        await confirmar(app, 'pinza-abrir', null);
        await hasta(() => app.sim.escritas.length === 2 && /^Confirmada en 0,\d s\.$/.test(app.texto('pinza-prueba')), 'abierta y confirmada');
        assert.deepEqual(app.sim.escritas[1], {senal: 'PinzaCerrar', valor: 0});
        await hasta(() => app.texto('pinza-titulo') === 'ABIERTA', 'la tarjeta ve la pinza abierta');
        assert.match(app.texto('pinza-resumen'), /cerrar 0 · abrir 0$/);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('pinza a mano: se apaga con la tanda en marcha, dice por que, y vuelve cuando la tanda acaba', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        assert.equal(app.$('pinza-cerrar').disabled, false);         // esperando INICIAR: se puede
        assert.equal(app.$('pinza-abrir').disabled, false);
        await confirmar(app, 'btn-iniciar', null, undefined, true);
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        assert.equal(app.$('pinza-cerrar').disabled, true);
        assert.equal(app.$('pinza-abrir').disabled, true);
        assert.match(app.texto('pinza-motivo'), /Bloqueado mientras la tanda está en marcha/);
        app.pulsar('pinza-cerrar');                                  // aunque se pulse, no hay nada que confirmar ni escribir
        await dormir(100);
        assert.deepEqual(app.sim.escritas, []);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('pinza a mano: sin confirmacion avisa pasado tMaxPinza; con confirmarPinza FALSE no espera', async () => {
    const sin = await abrir({retardoPinza: null, valores: {tMaxPinza: '0.5'}});
    try {
        await confirmar(sin, 'pinza-cerrar', null);
        await hasta(() => /esperando la confirmación/.test(sin.texto('pinza-prueba')), 'esperando');
        assert.equal(sin.$('pinza-prueba').className, 'pinza-prueba tono-espera');
        await hasta(() => /SIN CONFIRMACIÓN: pasaron 0,5 s y PinzaCerrada no ha cambiado/.test(sin.texto('pinza-prueba')), 'sin confirmacion', 3000);
        assert.equal(sin.$('pinza-prueba').className, 'pinza-prueba tono-error');
        assert.equal(sin.sim.senalPorNombre('PinzaCerrar'), 1);      // la orden se dio; es la confirmacion la que no llega
    } finally { sin.cerrar(); }
    const libre = await abrir({retardoPinza: null, valores: {confirmarPinza: 'FALSE'}});
    try {
        await confirmar(libre, 'pinza-cerrar', /confirmarPinza = FALSE: no se espera la confirmación/);
        await hasta(() => /No espero la confirmación \(confirmarPinza = FALSE\)/.test(libre.texto('pinza-prueba')), 'sin esperar');
        assert.deepEqual(libre.errores, []);
    } finally { libre.cerrar(); }
});

test('pinza a mano: si el controlador no deja escribir la senal, lo dice con el motivo y no queda esperando', async () => {
    const app = await abrir({falloSenal: 'Error setting signal. >>> Operation not allowed in this operating mode.'});
    try {
        await confirmar(app, 'pinza-cerrar', null);
        await hasta(() => /No he podido escribir la señal PinzaCerrar/.test(app.texto('pinza-prueba')), 'fallo de escritura');
        assert.match(app.texto('pinza-prueba'), /Operation not allowed in this operating mode/);
        assert.match(app.texto('pinza-prueba'), /modo de funcionamiento/);
        assert.equal(app.$('pinza-prueba').className, 'pinza-prueba tono-error');
        assert.equal(app.$('pinza-cerrar').disabled, false);         // se puede volver a intentar
        assert.deepEqual(app.sim.escritas, []);
    } finally { app.cerrar(); }
});

test('pinza a mano con dos salidas: se configuran los nombres, se lee la nueva senal y cerrar quita antes la de abrir', async () => {
    const app = await abrir({senalesExtra: ['PinzaAbrir', 'GripListo'], retardoPinza: 30});
    try {
        assert.equal(app.$('pinza-senales').hidden, true);
        app.pulsar('pinza-senales-btn');
        assert.equal(app.$('pinza-senales').hidden, false);
        assert.equal(app.$('pinza-fila-abrir').hidden, true);        // por defecto una sola salida
        const ui = app.w.CajaPinzaPrueba.ui;
        // un nombre que no vale: se dice y el campo vuelve al anterior
        ui.senalAbrir.onchange('con espacio');
        await hasta(() => /letras, números/.test(app.texto('pinza-senales-estado')), 'nombre no valido');
        assert.equal(app.$('pinza-senales-estado').className, 'motivo error');
        // una senal que no existe en el controlador
        ui.senalAbrir.onchange('NoExiste');
        await hasta(() => /No encuentro la señal NoExiste/.test(app.texto('pinza-senales-estado')), 'senal inexistente');
        // la segunda salida
        ui.senalAbrir.onchange('PinzaAbrir');
        await hasta(() => app.texto('pinza-senales-estado') === 'Leo PinzaAbrir.', 'leo PinzaAbrir');
        assert.equal(app.$('pinza-fila-abrir').hidden, false);
        assert.match(app.texto('pinza-nombre-abrir'), /PinzaAbrir/);
        await confirmar(app, 'pinza-cerrar', /PinzaAbrir = 0 y PinzaCerrar = 1/);
        await hasta(() => app.sim.escritas.length === 2, 'dos escrituras');
        assert.deepEqual(app.sim.escritas, [{senal: 'PinzaAbrir', valor: 0}, {senal: 'PinzaCerrar', valor: 1}]);
        await hasta(() => /^Confirmada en/.test(app.texto('pinza-prueba')), 'confirmada');
        await confirmar(app, 'pinza-abrir', /PinzaCerrar = 0 y PinzaAbrir = 1/);
        await hasta(() => app.sim.escritas.length === 4, 'cuatro escrituras');
        assert.deepEqual(app.sim.escritas.slice(2), [{senal: 'PinzaCerrar', valor: 0}, {senal: 'PinzaAbrir', valor: 1}]);
        await hasta(() => app.$('pinza-led-abrir').className === 'led on', 'el led de abrir sigue la senal');
        // la senal de confirmacion se puede cambiar: ya no mira PinzaCerrada
        ui.senalConf.onchange('GripListo');
        await hasta(() => app.texto('pinza-senales-estado') === 'Leo GripListo.', 'leo GripListo');
        assert.match(app.texto('pinza-nombre-conf'), /GripListo/);
        await confirmar(app, 'pinza-cerrar', /Medirá lo que tarda en llegar la confirmación \(GripListo\)/);
        await hasta(() => /SIN CONFIRMACIÓN|esperando la confirmación/.test(app.texto('pinza-prueba')), 'GripListo no sigue a PinzaCerrar en la estacion');
        // vaciar la de abrir vuelve a una sola salida
        ui.senalAbrir.onchange('');
        await hasta(() => /Sin segunda salida/.test(app.texto('pinza-senales-estado')), 'una sola salida');
        assert.equal(app.$('pinza-fila-abrir').hidden, true);
        // quedan guardados para la siguiente vez, si el navegador lo permite
        let guardado = null;
        try { guardado = JSON.parse(app.w.localStorage.getItem('cajapinza.senalesPinza')); } catch (e) { /* sin almacenamiento en este entorno */ }
        if (guardado) { assert.deepEqual(guardado, {cerrar: 'PinzaCerrar', abrir: '', confirmacion: 'GripListo'}); }
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('tomar posicion: Recogida, Mesa y Punto de espera leen el robot por RWS, piden confirmacion y escriben los campos de su grupo', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        // el robot con la pinza en la cinta: brida a 367, TCP a 220
        app.sim.ponerRobtarget({x: '612.5', y: '-20.04', z: '367'});
        app.pulsar('tab-parametros');
        app.pulsar('pnav-recogida');
        assert.match(app.texto('tomar-recogida'), /Tomar posición del robot → Recogida X, Y y altura de la cinta/);
        await confirmar(app, 'tomar-recogida', /a 147 mm de la brida.*x = 612,5 · y = -20 · z = 220 mm.*Se escribirá en la recogida.*Comprueba antes que el largo de la pinza/s, 'Cancel', false);
        await dormir(100);
        assert.equal(app.sim.valor('recogidaX'), '700');            // cancelado: nada cambia
        await confirmar(app, 'tomar-recogida', null);
        await hasta(() => app.sim.valor('recogidaX') === '612.5' && app.sim.valor('recogidaY') === '-20' && app.sim.valor('zCinta') === '220', 'recogida escrita');
        assert.match(app.texto('tomar-recogida-motivo'), /^Tomada: x = 612,5 · y = -20 · z = 220 mm\./);
        // punto de espera, en su seccion
        app.pulsar('pnav-movimiento');
        app.sim.ponerRobtarget({x: '600', y: '-6.5', z: '690'});
        await confirmar(app, 'tomar-espera', /Se escribirá en el punto de espera/);
        await hasta(() => app.sim.valor('seguroX') === '600' && app.sim.valor('seguroY') === '-6.5' && app.sim.valor('seguroZ') === '543', 'espera escrita');
        // esquina de la mesa
        app.pulsar('tab-mesa');
        app.sim.ponerRobtarget({x: '420', y: '-150', z: '500'});
        await confirmar(app, 'tomar-mesa', /Se escribirá en la esquina de la mesa \(esquina X, esquina Y y altura de la mesa\)/);
        await hasta(() => app.sim.valor('mesaX0') === '420' && app.sim.valor('mesaY0') === '-150' && app.sim.valor('mesaZ') === '353', 'mesa escrita');
        assert.match(app.texto('tomar-mesa-motivo'), /^Tomada: x = 420 · y = -150 · z = 353 mm\./);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('tomar posicion: un valor que no cabe en el campo no se escribe, y un fallo de RWS se cuenta; durante la tanda esta apagado', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-mesa');
        const mesaZ = app.sim.valor('mesaZ');
        app.sim.ponerRobtarget({x: '420', y: '-150', z: '-373'});     // TCP a -520: la mesa admite hasta -500
        await confirmar(app, 'tomar-mesa', /Posición fuera de margen.*mesaZ|No cabe en: .*Altura de la mesa = -520 \(admite -500 a 800\).*No se ha escrito nada/s);
        await dormir(100);
        assert.equal(app.sim.valor('mesaZ'), mesaZ);
        assert.equal(app.sim.valor('mesaX0'), '-1120');
        // un fallo al leer la posicion
        app.sim.ponerRobtarget({z: '690'});
        const falla = await abrir({falloRobtarget: 'HTTP 400: tool herrPinza no existe'});
        try {
            falla.sim.play();
            await hasta(() => falla.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
            falla.pulsar('tab-mesa');
            falla.pulsar('tomar-mesa');
            await hasta(() => falla.popup().join(' ').includes('No he podido leer la posición del robot'), 'error de lectura');
            assert.match(falla.popup().join(' '), /HTTP 400/);
        } finally { falla.cerrar(); }
        // con la tanda en marcha, apagado y con motivo
        await confirmar(app, 'btn-iniciar', null, undefined, true);
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'esperando el boton');
        assert.equal(app.$('tomar-mesa').disabled, true);
        assert.match(app.texto('tomar-mesa-motivo'), /Bloqueado mientras la tanda está en marcha/);
    } finally { app.cerrar(); }
});

test('Valores de la visita: cambia exactamente cinco ajustes y nada mas', async () => {
    const app = await abrir({valores: {nCajas: '5', velocidad: '100', holguraSuelta: '0', recogidaModo: '0'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        assert.match(app.texto('par-visita'), /Valores de la visita/);
        const antes = Object.assign({}, app.sim.pers);
        assert.equal(antes.modoSimulacion, 'TRUE');
        await confirmar(app, 'par-visita', /Se cambiarán \d ajustes.*Simulación → Real.*No se toca nada más.*¿Continuar\?/s);
        await hasta(() => /Valores de la visita puestos/.test(app.texto('par-estado')), 'valores puestos');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE' && app.sim.valor('nCajas') === '1' && app.sim.valor('velocidad') === '30'
            && app.sim.valor('recogidaModo') === '1' && app.sim.valor('holguraSuelta') === '10', 'las cinco PERS escritas');
        await dormir(300);                                                // si la app tocara algo mas, ya lo habria escrito
        const despues = app.sim.pers;
        const distintos = Object.keys(despues).filter((k) => despues[k] !== antes[k]).sort();
        assert.deepEqual(distintos, ['holguraSuelta', 'modoSimulacion', 'nCajas', 'recogidaModo', 'velocidad']);
        assert.equal(despues.modoSimulacion, 'FALSE');
        assert.equal(despues.nCajas, '1');
        assert.equal(despues.velocidad, '30');
        assert.equal(despues.recogidaModo, '1');
        assert.equal(despues.holguraSuelta, '10');
        assert.equal(despues.agarreModo, antes.agarreModo);          // la cuerda se elige aparte
        // ya puestos: lo dice y no pregunta
        app.pulsar('par-visita');
        await hasta(() => /ya están puestos/.test(app.texto('par-estado')), 'ya puestos');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Parametros con cuerda: el modo Cuerda activa la altura de la cuerda y apaga el solape y la apertura; la holgura se escribe', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        app.pulsar('pnav-pinza');
        assert.equal(app.$('par-agarreModo-2').textContent, 'Cuerda');
        assert.match(app.texto('pnota-agarreHundimiento'), /modo Desde la tapa o Cuerda/);        // en Porcentaje no vale
        app.pulsar('par-agarreModo-2');
        await hasta(() => app.sim.valor('agarreModo') === '2', 'agarreModo 2');
        await hasta(() => app.texto('pnota-agarreHundimiento') === '', 'la cuerda ya vale');
        assert.match(app.texto('payuda-agarreHundimiento'), /ENCIMA de la tapa/);
        assert.match(app.texto('pnota-solapeMinimo'), /Solo con los modos Porcentaje y Desde la tapa/);
        assert.match(app.texto('pnota-aperturaPinza'), /Solo con los modos Porcentaje y Desde la tapa/);
        app.pulsar('par-agarreModo-1');
        await hasta(() => app.sim.valor('agarreModo') === '1', 'agarreModo 1');
        await hasta(() => app.texto('pnota-solapeMinimo') === '', 'el solape vale otra vez');
        assert.match(app.texto('payuda-agarreHundimiento'), /h = alto − este valor/);
        // la holgura con que se suelta la caja
        app.w.CajaPinzaPrueba.ui.campos.holguraSuelta.onchange('12');
        await hasta(() => app.sim.valor('holguraSuelta') === '12', 'holgura escrita');
        // confirmarPinza: un ajuste de modo sobre una PERS bool
        assert.equal(app.$('par-confirmarPinza-1').classList.contains('activo'), true);
        app.pulsar('par-confirmarPinza-0');
        await hasta(() => app.sim.valor('confirmarPinza') === 'FALSE', 'confirmarPinza FALSE');
        assert.equal(app.$('par-confirmarPinza-0').classList.contains('activo'), true);
        // la carga de la pinza, con dos decimales
        app.pulsar('pnav-carga');
        app.w.CajaPinzaPrueba.ui.campos.pinzaMasa.onchange('0.855');
        await hasta(() => app.popup().length > 0, 'ajuste protegido');
        assert.match(app.popup().join(' '), /0,86|0\.86/);
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('pinzaMasa') === '0.86', 'masa escrita con dos decimales');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('la mesa tiene giro y junta, y la altura admite valores negativos hasta -500', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-mesa');
        assert.equal(app.texto('nota-giro-mesa'), '');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.campos.mesaGiro.onchange('30');
        await hasta(() => app.sim.valor('mesaGiro') === '30', 'giro escrito');
        await hasta(() => /giro/i.test(app.texto('nota-giro-mesa')), 'nota del giro');
        ui.campos.mesaJunta.onchange('20');
        await hasta(() => app.sim.valor('mesaJunta') === '20', 'junta escrita');
        ui.campos.mesaZ.onchange('-300');
        await hasta(() => app.popup().length > 0 || app.sim.valor('mesaZ') === '-300', 'altura negativa');
        if (app.sim.valor('mesaZ') !== '-300') { app.pulsarPopup('OK'); await hasta(() => app.sim.valor('mesaZ') === '-300', 'altura -300 escrita'); }
        ui.campos.mesaZ.onchange('-900');
        await hasta(() => app.sim.valor('mesaZ') === '-500' || app.popup().length > 0, 'se limita a -500');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

// ---------------------------------------------------------------- todo se guarda en la carpeta de la app
test('los ajustes que se cambian se guardan solos en ultimos_ajustes.csv de la carpeta de la app', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.w.CajaPinzaPrueba.ui.campos.tAgarre.onchange('1.5');
        const ruta = CARPETA + '/ultimos_ajustes.csv';
        await hasta(() => app.sim.ficheros[ruta] !== undefined, 'ultimos_ajustes.csv escrito', 6000);
        assert.match(app.sim.ficheros[ruta], /^# Ultimos ajustes de la app Celda de cajas/);
        assert.match(app.sim.ficheros[ruta], /\r\ntAgarre;1\.5;s;/);
        const r = L.desdeCsv(app.sim.ficheros[ruta], L.estadoInicial());      // la cabecera de comentarios no estorba al cargarlo
        assert.deepEqual(r.ignorados, []);
        assert.equal(app.sim.ficheros['$HOME/parametros/ultimos_ajustes.csv'], undefined);   // la carpeta de antes no se usa
        await hasta(() => /Últimos ajustes guardados solos en .*ultimos_ajustes\.csv/.test(app.texto('par-ultimos')), 'aviso en la pestana');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('los ficheros de la carpeta de antes siguen en la lista y se cargan, y lo que se guarda va a la carpeta de la app', async () => {
    const app = await abrir({ficheros: {'$HOME/parametros/antiguo.csv': 'parametro;valor\r\ntAgarre;2\r\n'}});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        await hasta(() => app.texto('par-ficheros') === 'antiguo.csv', 'sale el fichero de antes');
        assert.match(app.texto('par-carpeta'), /Los ficheros se guardan en \$HOME\/WebApps\/CajaPinza\/datos\/parametros \(dentro de la carpeta de la app/);
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.nombreFichero.text = 'antiguo';
        app.pulsar('par-cargar');
        await hasta(() => app.popup().length > 0, 'popup de carga');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('tAgarre') === '2', 'cargado');
        assert.match(app.texto('par-estado'), /Cargados 1 ajustes de \$HOME\/parametros\/antiguo\.csv/);
        ui.nombreFichero.text = 'nuevo';
        app.pulsar('par-guardar');
        await hasta(() => app.sim.ficheros[CARPETA + '/nuevo.csv'] !== undefined, 'guardado en la carpeta de la app');
        assert.equal(app.sim.ficheros['$HOME/parametros/nuevo.csv'], undefined);
        await hasta(() => app.texto('par-ficheros').indexOf('antiguo.csv') >= 0 && app.texto('par-ficheros').indexOf('nuevo.csv') >= 0, 'los dos en la lista');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('si no se puede escribir en la carpeta de la app, guarda donde se guardaba antes y lo dice', async () => {
    const app = await abrir({sinEscrituraEn: '$HOME/WebApps'});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('tab-parametros');
        await hasta(() => /No puedo escribir en la carpeta de la app \(.*sin permiso.*\): guardo en \$HOME\/parametros\. Ahí no viaja con la app/.test(app.texto('par-carpeta')), 'avisa');
        app.w.CajaPinzaPrueba.ui.nombreFichero.text = 'x';
        app.pulsar('par-guardar');
        await hasta(() => app.sim.ficheros['$HOME/parametros/x.csv'] !== undefined, 'guardado en la carpeta de antes');
        assert.match(app.texto('par-estado'), /Guardado en \$HOME\/parametros\/x\.csv/);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

// ---------------------------------------------------------------- Ir a punto
test('Ir a punto: lee la posicion, deja vacio lo que se mantiene, pide confirmacion y RAPID llega', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('modo-ir');
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'si', 'modo Ir a punto');
        await hasta(() => app.texto('ir-actual') === 'X = 600 · Y = -6,5 · Z = 543,4 mm', 'posicion de ahora (la pinza, a 147 mm de la brida)');
        const ui = app.w.CajaPinzaPrueba.ui;
        app.pulsarFp('btn-ir');                                           // sin escribir nada
        await hasta(() => /Escribe al menos una coordenada/.test(app.texto('ir-aviso')), 'pide una coordenada');
        assert.equal(app.popup().length, 0);
        ui.irX.text = '858';
        ui.irY.text = '242';                                              // la Z se deja vacia: se queda como esta
        app.pulsarFp('btn-ir');
        await hasta(() => app.popup().length > 0, 'confirmacion');
        const texto = app.popup().join(' | ');
        assert.match(texto, /X = 858 mm, Y = 242 mm, Z = 543,4 mm \(como está\)/);
        assert.match(texto, /Ahora están en X = 600, Y = -6,5, Z = 543,4 mm/);
        assert.match(texto, /en línea recta a 100 mm\/s/);
        app.pulsarPopup('Cancel');
        await dormir(120);
        assert.equal(app.sim.valor('irOrden'), '0');                      // cancelado: no se ha pedido nada
        assert.equal(app.sim.valor('irX'), '0');
        app.pulsarFp('btn-ir');
        await hasta(() => app.popup().length > 0, 'confirmacion otra vez');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('irOrden') === '3', 'RAPID llega');
        assert.deepEqual([app.sim.valor('irX'), app.sim.valor('irY'), app.sim.valor('irModo')], ['858', '242', '0']);
        assert.ok(Math.abs(parseFloat(app.sim.valor('irZ')) - 543.4) < 0.01, app.sim.valor('irZ'));   // la Z, la de ahora
        await hasta(() => app.texto('ir-actual') === 'X = 858 · Y = 242 · Z = 543,4 mm', 'la posicion nueva');
        await hasta(() => app.texto('ir-estado') === 'Ha llegado al punto.', 'estado');
        await hasta(() => app.fpHabilitado('btn-ir'), 'vuelve a valer');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Ir a punto: un punto caracteristico pide confirmacion, va por tramos hasta la distancia de seguridad y guarda el margen', async () => {
    const app = await abrir({duracionIr: 20});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('modo-ir');
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'si', 'modo Ir a punto');
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.irMargen.text = '120';
        ui.irMargen.onchange('120');
        app.pulsar('ir-p-mesa');
        await hasta(() => app.popup().length > 0, 'confirmacion');
        assert.match(app.popup().join(' | '), /Margen de seguridad: 120 mm/);
        app.pulsarPopup('OK');
        await hasta(() => app.texto('ir-estado') === 'Ha llegado al punto.' && app.fpHabilitado('btn-ir'), 'llega');
        assert.equal(parseFloat(app.sim.valor('irZ')), parseFloat(app.sim.valor('mesaZ')) + 120);
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Ir a punto: por articulaciones y las tres coordenadas, sin hacer falta saber donde esta', async () => {
    const app = await abrir({falloRobtarget: 'sin lectura'});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('modo-ir');
        await hasta(() => /No he podido leer la posición del robot: .*sin lectura/.test(app.texto('ir-aviso')), 'no hay lectura');
        assert.equal(app.texto('ir-actual'), 'sin leer');
        app.pulsar('ir-articulaciones');
        await hasta(() => app.$('ir-articulaciones').classList.contains('activo'), 'modo articulaciones');
        assert.equal(app.$('ir-recta').classList.contains('activo'), false);
        const ui = app.w.CajaPinzaPrueba.ui;
        ui.irX.text = '700'; ui.irY.text = '-20,5'; ui.irZ.text = '350';
        app.pulsarFp('btn-ir');                                           // con la lectura rota, el plan necesita las tres coordenadas: las hay
        await hasta(() => app.popup().length > 0, 'confirmacion');
        assert.match(app.popup().join(' '), /X = 700 mm, Y = -20,5 mm, Z = 350 mm, en el sistema Base.*por articulaciones a 100 mm\/s/);
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('irOrden') === '3', 'RAPID llega');
        assert.deepEqual([app.sim.valor('irX'), app.sim.valor('irY'), app.sim.valor('irZ'), app.sim.valor('irModo')], ['700', '-20.5', '350', '1']);
    } finally { app.cerrar(); }
});

test('Ir a punto: si RAPID no llega, la app dice por que y deja volver a intentarlo', async () => {
    const app = await abrir({falloIr: 'Error 50050 al mover: mira el Event Log'});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('modo-ir');
        await hasta(() => app.texto('ir-actual') !== 'sin leer', 'posicion');
        app.w.CajaPinzaPrueba.ui.irZ.text = '2000';
        app.pulsarFp('btn-ir');
        await hasta(() => app.popup().length > 0, 'confirmacion');
        app.pulsarPopup('OK');
        await hasta(() => /No ha llegado: Error 50050 al mover: mira el Event Log\./.test(app.texto('ir-aviso')), 'el motivo');
        assert.equal(app.texto('ir-estado'), 'Error 50050 al mover: mira el Event Log');
        assert.equal(app.$('ir-estado').className, 'param-estado error');
        await hasta(() => app.fpHabilitado('btn-ir'), 'se puede volver a intentar');
    } finally { app.cerrar(); }
});

test('Ir a punto: con RAPID parado, con una tanda en marcha o con el modulo antiguo no se puede y lo dice', async () => {
    const app = await abrir();
    try {
        app.pulsar('modo-ir');
        await hasta(() => /RAPID está parado: pulsa Play/.test(app.texto('ir-motivo')), 'parado');
        assert.equal(app.fpHabilitado('btn-ir'), false);
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        await hasta(() => app.texto('ir-motivo') === '' && app.fpHabilitado('btn-ir'), 'ya vale');
        app.pulsar('modo-sim');                                           // para empezar una tanda hay que salir del modo Ir a punto
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'no', 'sale del modo Ir a punto');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'confirmacion de la tanda');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'tanda en marcha');
        await hasta(() => /Solo se puede antes de INICIAR TANDA/.test(app.texto('ir-motivo')), 'en tanda');
        assert.equal(app.fpHabilitado('btn-ir'), false);
        assert.equal(app.$('modo-ir').disabled, true);                    // y con la tanda en marcha tampoco se entra
    } finally { app.cerrar(); }
    const viejo = await abrir({sin: ['irX', 'irY', 'irZ', 'irModo', 'irOrden', 'irMensaje']});
    try {
        viejo.sim.play();
        await hasta(() => viejo.texto('banner-titulo') === 'Listo para empezar', 'fase 1 con el modulo antiguo');
        viejo.pulsar('modo-ir');
        await hasta(() => /MOD_CajaPinza del controlador es el antiguo/.test(viejo.texto('ir-motivo')), 'modulo antiguo');
        assert.equal(viejo.fpHabilitado('btn-ir'), false);
        assert.equal(viejo.fpHabilitado('btn-iniciar'), true);               // lo demas sigue funcionando
    } finally { viejo.cerrar(); }
});

test('Ir a punto es un modo mas, junto a Simulacion y Real: cambia lo que se ve, no toca el modo de RAPID y se sale al elegir otro', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        const botones = Array.from(app.$('modo-ir').parentElement.querySelectorAll('button')).map((b) => b.id + ':' + b.textContent);
        assert.deepEqual(botones, ['modo-sim:Simulación', 'modo-real:Real', 'modo-ir:Ir a punto']);       // el mismo selector, tres modos
        assert.equal(app.$('modo-sim').classList.contains('activo'), true);
        assert.equal(app.texto('titulo-ajustes'), 'Ajustes de la tanda');
        assert.equal(app.w.document.body.getAttribute('data-ir'), 'no');
        assert.equal(app.$('marca-real').hidden, true);                                   // en simulacion no se ve el aviso de modo real
        app.pulsar('modo-ir');
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'si', 'modo Ir a punto');
        assert.equal(app.$('modo-ir').classList.contains('activo'), true);
        assert.equal(app.$('modo-sim').classList.contains('activo'), false);
        assert.equal(app.$('modo-real').classList.contains('activo'), false);
        assert.equal(app.texto('titulo-ajustes'), 'Ir a un punto');
        assert.equal(app.$('marca-real').hidden, false);                                  // el robot se mueve de verdad: aviso en ambar
        assert.equal(app.texto('marca-real'), 'IR A PUNTO');
        assert.equal(app.$('banda-modo').hidden, false);
        assert.match(app.texto('banda-modo'), /^IR A PUNTO · el robot se mueve de verdad/);
        assert.equal(app.w.document.body.getAttribute('data-modo'), 'real');
        await dormir(100);
        assert.equal(app.sim.valor('modoSimulacion'), 'TRUE');                            // RAPID sigue en simulacion: es un modo de la pantalla
        // elegir Real: sale del modo Ir a punto y cambia el de RAPID como siempre
        app.pulsar('modo-real');
        await hasta(() => app.sim.valor('modoSimulacion') === 'FALSE', 'modo Real en RAPID');
        assert.equal(app.w.document.body.getAttribute('data-ir'), 'no');
        assert.equal(app.$('modo-real').classList.contains('activo'), true);
        assert.equal(app.texto('titulo-ajustes'), 'Ajustes de la tanda');
        assert.equal(app.texto('marca-real'), 'MODO REAL');
        // desde Real al modo Ir a punto y de vuelta a Real (el mismo que RAPID ya tiene): tambien sale
        app.pulsar('modo-ir');
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'si', 'otra vez Ir a punto');
        app.pulsar('modo-real');
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'no', 'sale con el mismo modo');
        assert.equal(app.sim.valor('modoSimulacion'), 'FALSE');
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Ir a punto: la app ya no tiene pestana para eso y el modo se ve con RAPID parado', async () => {
    const app = await abrir();
    try {
        assert.equal(app.$('tab-ir'), null);
        assert.equal(app.$('vista-ir'), null);
        assert.equal(app.$('modo-ir').disabled, false);                                   // RAPID parado: se puede elegir y dice por que no se puede mover
        app.pulsar('modo-ir');
        await hasta(() => app.w.document.body.getAttribute('data-ir') === 'si', 'modo Ir a punto');
        await hasta(() => /RAPID está parado: pulsa Play/.test(app.texto('ir-motivo')), 'dice por que');
    } finally { app.cerrar(); }
});

// ---------------------------------------------------------------- Usar X, Y o Z del robot, junto a cada ajuste que se mide con la pinza
test('Usar X, Y o Z del robot: cada ajuste que se mide con la pinza tiene su boton y rellena solo ese campo tras confirmar', async () => {
    const app = await abrir();
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        for (const [clave, eje] of Object.entries(L.TOMAR_CAMPO)) {
            assert.ok(app.$('rob-' + clave), 'falta el boton de ' + clave);
            assert.equal(app.texto('rob-' + clave), 'Usar ' + eje.toUpperCase() + ' del robot', clave);
        }
        app.pulsar('tab-parametros');
        app.pulsar('rob-zCinta');
        await hasta(() => app.popup().length > 0, 'confirmacion');
        const texto = app.popup().join(' | ');
        assert.match(texto, /x = 600 · y = -6,5 · z = 543,4 mm/);
        assert.match(texto, /Se escribirá en el ajuste «Altura de la cinta»: Altura de la cinta: 220 → 543\.4 mm/);
        assert.match(texto, /largo de la pinza \(tcpZ\) es el real/);
        app.pulsarPopup('Cancel');
        await dormir(120);
        assert.equal(app.sim.valor('zCinta'), '220');                                     // cancelado: no cambia nada
        app.pulsar('rob-zCinta');
        await hasta(() => app.popup().length > 0, 'confirmacion otra vez');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('zCinta') === '543.4', 'zCinta escrita en RAPID');
        assert.deepEqual([app.sim.valor('recogidaX'), app.sim.valor('recogidaY')], ['700', '0']);   // los otros dos de la recogida, intactos
        await hasta(() => /^Tomada: x = 600 · y = -6,5 · z = 543,4 mm\.$/.test(app.texto('robtxt-zCinta')), 'dice lo que tomo');
        // un eje distinto en otro campo, y los de la mesa estan en su pestana
        app.pulsar('rob-recogidaY');
        await hasta(() => app.popup().length > 0, 'confirmacion de Y');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('recogidaY') === '-6.5', 'recogidaY');
        assert.equal(app.sim.valor('recogidaX'), '700');
        app.pulsar('tab-mesa');
        app.pulsar('rob-mesaZ');
        await hasta(() => app.popup().length > 0, 'confirmacion de la mesa');
        app.pulsarPopup('OK');
        await hasta(() => app.sim.valor('mesaZ') === '543.4', 'mesaZ');
        assert.deepEqual([app.sim.valor('mesaX0'), app.sim.valor('mesaY0')], ['-1120', '342']);       // la esquina, intacta
        assert.deepEqual(app.errores, []);
    } finally { app.cerrar(); }
});

test('Usar X, Y o Z del robot: no vale con la tanda en marcha ni con la lectura rota, y lo dice', async () => {
    const app = await abrir({falloRobtarget: 'sin lectura'});
    try {
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsar('rob-seguroZ');
        await hasta(() => app.popup().length > 0, 'aviso de error');
        assert.match(app.popup().join(' '), /No he podido leer la posición del robot/);
        assert.equal(app.sim.valor('seguroZ'), '543');                                    // nada escrito
        app.pulsarPopup('OK');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'confirmacion de la tanda');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'tanda en marcha');
        for (const clave of Object.keys(L.TOMAR_CAMPO)) { assert.equal(app.$('rob-' + clave).disabled, true, clave); }
    } finally { app.cerrar(); }
});

test('cajas a mano: se escriben las medidas y la posicion, PONER CAJA las manda y «No vienen mas» cierra la tanda', async () => {
    const app = await abrir({valores: {modoTanda: '1', mesaX0: '-900', mesaY0: '150'}});
    try {
        app.pulsar('cajas-mano');
        await hasta(() => app.sim.valor('cajasAMano') === 'TRUE', 'modo a mano escrito');
        assert.equal(app.$('bloque-mano').hidden, false);
        assert.equal(app.$('fila-cajas').hidden, true);
        app.sim.play();
        await hasta(() => app.texto('banner-titulo') === 'Listo para empezar', 'fase 1');
        app.pulsarFp('btn-iniciar');
        await hasta(() => app.popup().length > 0, 'confirmacion de la tanda');
        app.pulsarPopup('OK');
        await hasta(() => app.texto('banner-titulo') === 'Pon la siguiente caja', 'espera la caja');
        await hasta(() => !app.$('mano-poner').disabled, 'boton activo');
        app.pulsar('mano-poner');
        // con «Esperar CAJA EN POSICION» encendido, tambien a mano hace falta pulsarlo
        await hasta(() => app.texto('banner-titulo') === 'Esperando CAJA EN POSICIÓN', 'espera el boton');
        assert.equal(app.$('accion-caja').hidden, false);
        await hasta(() => !app.$('btn-caja').querySelector('.fp-components-button-disabled'), 'boton de posicion activo');
        app.pulsarFp('btn-caja');
        await hasta(() => app.sim.valor('cajasPuestas') === '1', 'una caja en la mesa');
        await hasta(() => app.texto('banner-titulo') === 'Pon la siguiente caja' && !app.$('mano-fin').disabled, 'espera la segunda');
        app.pulsar('mano-fin');
        await hasta(() => app.sim.valor('hmiFase') === String(L.FASES.FIN), 'tanda terminada');
        assert.equal(app.sim.valor('cajasPuestas'), '1');
    } finally { app.cerrar(); }
});

test('si el modulo se carga con la app ya abierta, las PERS que faltaban aparecen solas; mientras, no se dan por puestas', async () => {
    const sin = ['cajasAMano'];
    const app = await abrir({sin: sin, valores: {modoTanda: '1'}});
    try {
        app.pulsar('cajas-mano');
        await hasta(() => app.popup().length > 0, 'aviso de que falta');
        assert.match(app.popup().join(' '), /cajasAMano/);
        assert.equal(app.$('bloque-mano').hidden, true);
        app.pulsarPopup('OK');
        sin.length = 0;                     // se carga el modulo nuevo
        await hasta(() => !/cajasAMano/.test(app.texto('avisos')), 'la encuentra en el siguiente refresco');
        app.pulsar('cajas-mano');
        await hasta(() => app.sim.valor('cajasAMano') === 'TRUE', 'ya se escribe');
    } finally { app.cerrar(); }
});
