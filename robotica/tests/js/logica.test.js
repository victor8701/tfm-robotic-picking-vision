// Pruebas de la logica de la app CajaPinza (sin DOM ni RWS). Las lanza tests/test_flexpendant.py con Node.
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const L = require(path.join(__dirname, '..', '..', 'flexpendant', 'CajaPinza', 'logica.js'));
const F = L.FASES;

// Estado de una tanda en marcha: el programa corre, el PC esta conectado, 5 cajas en simulacion.
function estado(cambios) {
    // las alturas de estas pruebas son las del agarre al 50 % (agarreModo 0); el de por defecto es desde la tapa
    return Object.assign(L.estadoInicial(), {agarreModo: 0,
        rws: true, ejecucion: 'running', usarHmi: true, pcConectado: true, nCajas: 5, semilla: 1234, indiceFijo: 0,
        egmMaxPos: 1500, modoTanda: 0,      // tanda de numero fijo; «hasta llenar» y «a mano» se prueban al final
        // La zona de la mesa de la simulacion antes de colocarla donde esta ahora (mesa_marron en -1120, 342):
        // los numeros de estas pruebas (2 o 5 sitios) son de esa zona. Los valores por defecto actuales se prueban aparte.
        mesaX0: -1120, mesaY0: 342
    }, cambios);
}

test('la secuencia de giros es la de RAPID (semilla 1234 -> -75, 30, 60, -75, -30)', () => {
    assert.deepEqual(L.secuenciaGiros(5, 1234, 0), [-75, 30, 60, -75, -30]);
});

test('con indiceFijo valido todas las cajas llevan ese giro (7 = 0 grados)', () => {
    assert.deepEqual(L.secuenciaGiros(4, 1234, 7), [0, 0, 0, 0]);
    assert.deepEqual(L.secuenciaGiros(2, 1234, 1), [-90, -90]);
    assert.deepEqual(L.secuenciaGiros(2, 1234, 12), [75, 75]);
});

test('un indiceFijo fuera de 1..12 vale como al azar, como en RAPID', () => {
    for (const k of [0, 13, -1, 99]) {
        assert.deepEqual(L.secuenciaGiros(5, 1234, k), [-75, 30, 60, -75, -30]);
    }
});

test('el generador da enteros exactos de 0 a 8191 y recorre el periodo completo', () => {
    // RAPID guarda num en 24 bits: el producto semilla*1021+11 debe seguir siendo exacto
    const maximo = (L.SEMILLA_MOD - 1) * 1021 + 11;
    assert.ok(maximo < 8388608, 'el producto del generador cabe en un num de RAPID');
    const vistos = new Set();
    let s = 1234;
    for (let i = 0; i < L.SEMILLA_MOD; i++) {
        s = L.siguienteSemilla(s);
        assert.ok(Number.isInteger(s) && s >= 0 && s < L.SEMILLA_MOD);
        vistos.add(s);
    }
    assert.equal(vistos.size, L.SEMILLA_MOD);
});

test('los 12 giros van de -90 a 75 en pasos de 15 y el indice 7 es 0', () => {
    const giros = Array.from({length: 12}, (_, i) => L.giroDeIndice(i + 1));
    assert.deepEqual(giros, [-90, -75, -60, -45, -30, -15, 0, 15, 30, 45, 60, 75]);
});

test('nuevaSemilla y limitarCajas respetan sus topes', () => {
    assert.equal(L.nuevaSemilla(() => 0), 0);
    assert.equal(L.nuevaSemilla(() => 0.999999999), 8191);
    assert.ok(L.semillaValida(L.nuevaSemilla()));
    assert.equal(L.limitarCajas(0), 1);
    assert.equal(L.limitarCajas(-5), 1);
    assert.equal(L.limitarCajas(1000), 100);
    assert.equal(L.limitarCajas('7'), 7);
    assert.equal(L.limitarCajas(NaN), 1);
    assert.equal(L.semillaValida(8192), false);
    assert.equal(L.semillaValida(-1), false);
    assert.equal(L.semillaValida(12.5), false);
});

test('textoGiro usa el signo menos tipografico y tolera lo que no se sabe', () => {
    assert.equal(L.textoGiro(-75), '−75°');
    assert.equal(L.textoGiro(30), '30°');
    assert.equal(L.textoGiro(0), '0°');
    assert.equal(L.textoGiro(null), '—');
    assert.equal(L.textoGiro(undefined), '—');
});

test('conversiones de lo que devuelve RWS (cadenas en bruto)', () => {
    assert.equal(L.aBool('TRUE'), true);
    assert.equal(L.aBool('FALSE'), false);
    assert.equal(L.aBool(' true '), true);
    assert.equal(L.aBool(true), true);
    assert.equal(L.aBool(undefined), false);
    assert.equal(L.aNum('-75'), -75);
    assert.equal(L.aNum('0.5'), 0.5);
    assert.equal(L.aNum('basura', 3), 3);
    assert.equal(L.aTexto('"hola mundo"'), 'hola mundo');
    assert.equal(L.aTexto('""'), '');
    assert.equal(L.aTexto(null), '');
    assert.equal(L.aTexto('sin comillas'), 'sin comillas');
});

test('aplicarVariable pone cada PERS en su campo y no toca las que la app solo escribe', () => {
    const e = L.estadoInicial();
    L.aplicarVariable(e, 'hmiFase', '5');
    L.aplicarVariable(e, 'nCajas', '12');
    L.aplicarVariable(e, 'modoSimulacion', 'FALSE');
    L.aplicarVariable(e, 'hmiMensaje', '"El PC no ha dirigido la caja 1"');
    L.aplicarVariable(e, 'semillaGiros', '77');
    L.aplicarVariable(e, 'hmiIniciar', 'TRUE');
    L.aplicarVariable(e, 'noExiste', 'TRUE');
    assert.equal(e.fase, 5);
    assert.equal(e.nCajas, 12);
    assert.equal(e.modoSimulacion, false);
    assert.equal(e.mensaje, 'El PC no ha dirigido la caja 1');
    assert.equal(e.semilla, 77);
    assert.equal('iniciar' in e, false);
    assert.equal('noExiste' in e, false);
});

test('normalizarEjecucion acepta el texto de RWS y un objeto con state', () => {
    assert.equal(L.normalizarEjecucion('running'), 'running');
    assert.equal(L.normalizarEjecucion('stopped'), 'stopped');
    assert.equal(L.normalizarEjecucion({state: 'running'}), 'running');
    assert.equal(L.normalizarEjecucion('otra'), null);
    assert.equal(L.normalizarEjecucion(undefined), null);
});

test('puntosCaja: giro 0 es un cuadrado recto y el giro positivo es antihorario (y hacia arriba)', () => {
    assert.deepEqual(L.puntosCaja(0, 50, 120, 120), [[70, 170], [170, 170], [170, 70], [70, 70]]);
    // 90 grados: el mismo cuadrado con las esquinas desplazadas una posicion
    assert.deepEqual(L.puntosCaja(90, 50, 120, 120), [[170, 170], [170, 70], [70, 70], [70, 170]]);
    // 30 grados: la esquina (+1, -1) sube hacia la derecha, es decir, y de pantalla baja menos que en 0 grados
    const p = L.puntosCaja(30, 50, 120, 120);
    assert.deepEqual(p[1], [188.3, 138.3]);
    assert.deepEqual(p[2], [138.3, 51.7]);
});

// ---------------------------------------------------------------- calcularVista
test('sin conexion con RAPID: aviso de error y ningun boton', () => {
    const v = L.calcularVista(L.estadoInicial());
    assert.equal(v.banner.tono, 'error');
    assert.equal(v.botones.iniciar.habilitado, false);
    assert.equal(v.botones.cajaEnPosicion.habilitado, false);
    assert.ok(v.avisos.some(a => a.nivel === 'error'));
});

test('esperando INICIAR: se puede iniciar y ajustar, pero no pulsar CAJA EN POSICION', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR}));
    assert.equal(v.botones.iniciar.habilitado, true);
    assert.equal(v.botones.cajaEnPosicion.habilitado, false);
    assert.equal(v.ajustes.editable, true);
    assert.equal(v.banner.titulo, 'Listo para empezar');
    assert.equal(v.caja.texto, '5 cajas en la tanda');
    assert.equal(v.giros.length, 5);
    assert.deepEqual(v.giros.map(g => g.giro), [-75, 30, 60, -75, -30]);
    assert.ok(v.giros.every(g => g.estado === 'pendiente'));
    assert.match(v.resumenTanda, /5 cajas · simulación · giros al azar \(semilla 1234\)/);
});

test('esperando CAJA EN POSICION con boton: solo vale ese boton y los ajustes se bloquean', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_CAJA, cajaNum: 1, giroCaja: 30}));
    assert.equal(v.botones.cajaEnPosicion.habilitado, true);
    assert.equal(v.botones.iniciar.habilitado, false);
    assert.equal(v.botones.iniciar.motivo, 'La tanda ya está en marcha.');
    assert.equal(v.ajustes.editable, false);
    assert.equal(v.ajustes.nCajas.menosHabil, true);       // en simulacion el numero de cajas si: RAPID lo mira en cada caja
    assert.equal(L.calcularVista(estado({fase: F.ESPERA_CAJA, modoSimulacion: false})).ajustes.nCajas.menosHabil, false);
    assert.match(v.banner.titulo, /CAJA EN POSICIÓN/);
    assert.equal(v.caja.texto, 'Caja 2 de 5');
    assert.equal(v.ajustes.confirmar.editable, true);
    assert.match(v.ajustes.confirmar.nota, /siguiente caja/);
});

test('sin boton (hmiConfirmar FALSE) en real el boton no vale: RAPID espera la senal', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_CAJA, confirmar: false, modoSimulacion: false}));
    assert.equal(v.botones.cajaEnPosicion.habilitado, false);
    assert.match(v.botones.cajaEnPosicion.motivo, /CajaEnRecogida/);
    assert.match(v.banner.titulo, /CajaEnRecogida/);
});

test('programa parado a mitad de caja: se avisa y no vale ningun boton', () => {
    const v = L.calcularVista(estado({fase: F.EGM_ABIERTO, ejecucion: 'stopped'}));
    assert.equal(v.banner.titulo, 'Programa parado');
    assert.match(v.banner.detalle, /EGM abierto/);
    assert.equal(v.botones.cajaEnPosicion.habilitado, false);
    assert.equal(v.botones.iniciar.habilitado, false);
    const parado = L.calcularVista(estado({fase: F.ESPERA_INICIAR, ejecucion: 'stopped'}));
    assert.equal(parado.botones.iniciar.habilitado, false);
    assert.match(parado.botones.iniciar.motivo, /Play/);
});

test('si no se sabe el estado de ejecucion, manda la fase', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR, ejecucion: null}));
    assert.equal(v.botones.iniciar.habilitado, true);
    assert.equal(v.chips[0].valor, '—');
});

test('con usarHmi = FALSE la app solo muestra', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR, usarHmi: false}));
    assert.equal(v.botones.iniciar.habilitado, false);
    assert.match(v.botones.iniciar.motivo, /usarHmi/);
    assert.ok(v.avisos.some(a => /usarHmi = FALSE/.test(a.texto)));
});

test('progreso y pasos mientras se hace la caja 3 de 5', () => {
    const v = L.calcularVista(estado({fase: F.AGARRADA, cajaNum: 2}));
    assert.equal(v.caja.texto, 'Caja 3 de 5');
    assert.equal(v.caja.actual, 3);
    const estados = v.pasos.map(p => p.estado);
    assert.deepEqual(estados, ['hecho', 'hecho', 'hecho', 'hecho', 'hecho', 'actual', 'pendiente', 'pendiente', 'pendiente']);
    assert.ok(v.progreso > 2 / 5 && v.progreso < 3 / 5);
    assert.deepEqual(v.giros.map(g => g.estado), ['hecha', 'hecha', 'actual', 'pendiente', 'pendiente']);
});

test('en real no hay pasos de cinta ni lista de giros, y el giro sale del PC', () => {
    const v = L.calcularVista(estado({fase: F.EGM_ABIERTO, modoSimulacion: false, giroPc: -15}));
    assert.deepEqual(v.pasos.map(p => p.id), ['posicion', 'midiendo', 'egm', 'agarrada', 'soltada', 'cerrando', 'vuelta']);
    assert.equal(v.giros.length, 0);
    assert.equal(v.orientacion.giro, -15);
    assert.match(v.orientacion.etiqueta, /PC/);
    assert.equal(v.ajustes.giro.editable, false);
    assert.equal(v.senales.some(s => s.id === 'cinta'), false);
    assert.match(v.chips[2].valor, /REAL/);
});

test('tanda terminada: todo hecho y la tanda siguiente exige Play', () => {
    const v = L.calcularVista(estado({fase: F.FIN, cajaNum: 5, giroCaja: -30, ejecucion: 'stopped'}));
    assert.equal(v.caja.texto, '5 de 5 cajas hechas');
    assert.equal(v.progreso, 1);
    assert.ok(v.pasos.every(p => p.estado === 'hecho'));
    assert.ok(v.giros.every(g => g.estado === 'hecha'));
    assert.equal(v.banner.tono, 'ok');
    assert.equal(v.ajustes.editable, true);
    assert.match(v.botones.iniciar.motivo, /Play/);
    assert.match(v.orientacion.etiqueta, /Última/);
});

test('la orientacion compara lo que puso RAPID con lo que lee el PC', () => {
    const bien = L.calcularVista(estado({fase: F.EGM_ABIERTO, giroCaja: -75, giroPc: -75}));
    assert.equal(bien.orientacion.coincide, true);
    assert.equal(bien.orientacion.texto, '−75°');
    assert.equal(bien.orientacion.puntos.length, 4);
    assert.ok(!bien.avisos.some(a => a.nivel === 'error'));

    const mal = L.calcularVista(estado({fase: F.EGM_ABIERTO, giroCaja: -75, giroPc: 30}));
    assert.equal(mal.orientacion.coincide, false);
    assert.ok(mal.avisos.some(a => a.nivel === 'error' && /PC lee 30°/.test(a.texto)));

    const aun = L.calcularVista(estado({fase: F.EGM_ABIERTO, giroCaja: -75}));
    assert.equal(aun.orientacion.coincide, null);
});

test('antes de empezar se dibuja la primera caja prevista de la lista', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR}));
    assert.equal(v.orientacion.giro, -75);
    assert.match(v.orientacion.etiqueta, /prevista/);
    const sin = L.calcularVista(estado({fase: F.ESPERA_INICIAR, modoSimulacion: false}));
    assert.equal(sin.orientacion.giro, null);
    assert.equal(sin.orientacion.puntos, null);
});

test('avisos: PC sin conectar, semilla fuera de rango, PERS que faltan y mensaje de RAPID', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR, pcConectado: false, semilla: 99999,
        faltan: ['hmiFase', 'hmiMensaje'], mensaje: 'La caja no ha llegado al sensor de la cinta'}));
    const textos = v.avisos.map(a => a.texto).join(' | ');
    assert.match(textos, /PC no está conectado/);
    assert.match(textos, /semilla/);
    assert.match(textos, /hmiFase, hmiMensaje/);
    assert.match(textos, /RAPID: La caja no ha llegado/);
    assert.equal(v.botones.iniciar.avisoSinPc, true);
});

test('en error, el mensaje de RAPID sale como error', () => {
    const v = L.calcularVista(estado({fase: F.ERROR, mensaje: 'El PC no ha dirigido la caja 1: paro. Revisa el PC.', ejecucion: 'stopped'}));
    assert.equal(v.banner.tono, 'error');
    assert.ok(v.avisos.some(a => a.nivel === 'error' && /dirigido/.test(a.texto)));
    assert.equal(v.ajustes.editable, false);
});

test('una fase que la app no conoce no rompe la pantalla', () => {
    const v = L.calcularVista(estado({fase: 42}));
    assert.equal(v.banner.tono, 'error');
    assert.match(v.banner.titulo, /42/);
});

test('los numeros de fase no se repiten y cada una tiene texto', () => {
    const valores = Object.values(F);
    assert.equal(new Set(valores).size, valores.length);
    for (const [nombre, valor] of Object.entries(F)) {
        const t = L.textoFase(valor, L.estadoInicial());
        assert.ok(t.titulo && t.detalle && t.tono, nombre);
        assert.ok(!/^Fase \d+$/.test(t.titulo), nombre + ' sin texto');
    }
});

test('el estado de las senales se pasa a la vista', () => {
    const v = L.calcularVista(estado({fase: F.AGARRADA, senales: {sensor: false, cinta: false, pinzaCerrar: true, pinzaCerrada: null}}));
    const por = Object.fromEntries(v.senales.map(s => [s.id, s.valor]));
    assert.equal(por.pinzaCerrar, true);
    assert.equal(por.sensor, false);
    assert.equal(por.pinzaCerrada, null);
});

// ---------------------------------------------------------------- mesa de deposito
// cajas iguales (cajasVariables apagado) salvo que la prueba diga otra cosa: asi la cuenta de la mesa es exacta
const sim = (cambios) => estado(Object.assign({fase: F.ESPERA_INICIAR, cajasVariables: false}, cambios));

test('el limite del EGM, el alcance y el espacio del puente descartan huecos', () => {
    const lim = {egmMaxPos: 1000, alcanceMax: 790};
    assert.equal(L.puntoPermitido({x: -60, y: 482, z: 420}, lim), true);
    assert.equal(L.puntoPermitido({x: -300, y: 482, z: 420}, lim), false);          // a 1031 mm del inicio del EGM
    assert.equal(L.puntoPermitido({x: -60, y: 800, z: 420}, {egmMaxPos: 1500, alcanceMax: 790}), false);   // radio 802 > 790
    // el espacio del puente ya no recorta la mesa (x e y de -1500 a 1500): manda el alcance y, en el EGM, el controlador
    assert.equal(L.puntoPermitido({x: -650, y: 300, z: 420}, {egmMaxPos: 1500, alcanceMax: 790}), true);
    assert.equal(L.puntoPermitido({x: -700, y: 300, z: 420}, {egmMaxPos: 5000, alcanceMax: 5000}), true);
    // a 1,4 m el brazo no llega a esa altura sin quedar estirado (singularidad)
    assert.equal(L.puntoPermitido({x: -1400, y: 300, z: 420}, {egmMaxPos: 5000, alcanceMax: 5000}), false);
    assert.equal(L.puntoPermitido({x: -1600, y: 300, z: 420}, {egmMaxPos: 5000, alcanceMax: 5000}), false); // fuera del puente (x < -1500)
    assert.equal(L.puntoPermitido({x: 100, y: 300, z: 700}, {egmMaxPos: 1500, alcanceMax: 790}), false);   // brida a 847 > 800
});

test('INICIAR se bloquea si la tanda no cabe en la mesa y dice cuantas caben', () => {
    const v = L.calcularVista(sim({egmMaxPos: 1000, nCajas: 5}));
    assert.equal(v.mesa.capacidad, 2);
    assert.equal(v.botones.iniciar.habilitado, false);
    assert.match(v.botones.iniciar.motivo, /caben 2 cajas y la tanda tiene 5/);
    assert.equal(v.ajustes.nCajas.sobra, true);
    assert.match(v.ajustes.nCajas.nota, /admite 2 cajas/);
    const ok = L.calcularVista(sim({egmMaxPos: 1000, nCajas: 2}));
    assert.equal(ok.botones.iniciar.habilitado, true);
});

test('con una mesa mas grande la tanda cabe; los campos tienen sus margenes', () => {
    const v = L.calcularVista(sim({egmMaxPos: 1500, nCajas: 6, mesaHueco: 10, mesaX0: -500, mesaLargo: 580, mesaAncho: 400}));
    assert.ok(v.mesa.capacidad >= 1);
    assert.equal(L.limitarCampoMesa('mesaLargo', 5), 50);
    assert.equal(L.limitarCampoMesa('mesaHueco', 1000), 300);
    assert.equal(L.limitarCampoMesa('mesaX0', '-1120.04'), -1120);
    assert.equal(L.limitarCampoMesa('mesaZ', 'x'), 0);
});

test('antes de empezar la tanda cajaNum cuenta 0 aunque RAPID conserve el de la anterior', () => {
    const v = L.calcularVista(sim({cajaNum: 5}));
    assert.equal(v.caja.hechas, 0);
    assert.ok(v.mesa.huecos.filter((h) => h.util).every((h) => h.estado !== 'hecha'));
});

test('los valores por defecto de la mesa son los de la mesa de la simulacion', () => {
    const e = L.estadoInicial();
    for (const [clave, valor] of Object.entries(L.MESA_SIM)) { assert.equal(e[clave], valor); }
});

const centros = (destinos) => destinos.map((d) => [Math.round(d.x * 10) / 10, Math.round(d.y * 10) / 10]);

test('la mesa de la simulacion (mesa_marron en -700, 350) deja 4 sitios con el limite 1000 y 8 con el 1500 por defecto', () => {
    const e = L.estadoInicial();
    assert.equal(e.egmMaxPos, 1500);
    assert.deepEqual([e.mesaX0, e.mesaY0], [-900, 150]);
    const con = (egm) => L.estimarMesa(L.mesaDeEstado(e), L.cajaDeReferencia(e), {egmMaxPos: egm, alcanceMax: 790});
    assert.equal(con(1000).capacidad, 4);
    assert.deepEqual(centros(con(1000).destinos), [[-300, 290], [-60, 290], [-230, 530], [10, 530]]);
    assert.equal(con(1500).capacidad, 8);
    assert.deepEqual(centros(con(1500).destinos),
        [[-730, 290], [-490, 290], [-250, 290], [-10, 290], [-580, 530], [-340, 530], [-100, 530], [140, 530]]);
    // diez cajas de tamaños distintos caben todas con el limite por defecto
    const mezcla = [[200, 200, 200], [160, 120, 150], [120, 120, 100], [180, 140, 200], [140, 100, 120],
        [200, 120, 150], [150, 150, 100], [120, 100, 200], [180, 180, 150], [100, 100, 100]].map(([largo, ancho, alto]) => ({largo, ancho, alto}));
    assert.equal(L.repartir(L.mesaDeEstado(e), mezcla, {egmMaxPos: 1500, alcanceMax: 790}).sinSitio, null);
});

test('la zona antigua de la mesa (mesa_marron en -1120, 342) con el limite 1000 deja 2 sitios, con 1500 deja 5', () => {
    const e = estado({});
    const con = (egm) => L.estimarMesa(L.mesaDeEstado(e), L.cajaDeReferencia(e), {egmMaxPos: egm, alcanceMax: 790});
    assert.equal(con(1000).capacidad, 2);
    assert.deepEqual(centros(con(1000).destinos), [[-260, 482], [-70, 722]]);
    assert.equal(con(1500).capacidad, 5);
    assert.deepEqual(centros(con(1500).destinos), [[-620, 482], [-380, 482], [-140, 482], [-320, 722], [-80, 722]]);
});

test('puntos caracteristicos: a la distancia de seguridad, por arriba, sin pasar junto a la base y con la esquina que se mide', () => {
    const e = estado({mesaX0: -175.4, mesaY0: -403.9, mesaLargo: -1500, mesaAncho: -900, mesaZ: 16, zCinta: 16, cajaAlto: 130, recogidaX: 810, recogidaY: 340,
        alcanceMax: 950, tcpZ: 147, mesaGiro: 0, velocidad: 30, irModo: 0, seguroX: 550, seguroY: 100, seguroZ: 300});
    const a = L.ajustesPuntosPorDefecto();
    assert.equal(a.margen, 150);
    const plan = L.planPunto('esquina1', {x: 820, y: 350, z: 146}, e, a);
    assert.equal(plan.ok, true);
    assert.deepEqual(plan.destino, {x: -175.4, y: -403.9, z: 166});
    assert.deepEqual(plan.tramos[0], {x: 820, y: 350, z: 296});          // primero sube en vertical
    assert.ok(plan.tramos.length > 3);                                   // rodea la base
    plan.tramos.slice(1, -1).reduce((antes, t) => {
        for (let k = 0; k <= 100; k++) {
            assert.ok(Math.hypot(antes.x + (t.x - antes.x) * k / 100, antes.y + (t.y - antes.y) * k / 100) >= 300);
        }
        assert.equal(t.z, 296);
        return t;
    }, plan.tramos[0]);
    assert.match(L.planPunto('esquina3', {x: 820, y: 350, z: 146}, e, a).motivo, /alcance/);
    assert.match(L.planPunto('camara', {x: 820, y: 350, z: 146}, e, a).motivo, /posición de la cámara/);
    const cam = Object.assign({}, a, {camX: 600, camY: 300, camZ: 970});
    assert.equal(L.planPunto('camara', {x: 550, y: 100, z: 300}, e, cam).destino.z, 970 - 147 - 180 - 150);
});

test('las cajas se reparten en filas segun llegan, con medidas distintas, de x menor a mayor', () => {
    const mesa = {x0: -300, y0: 100, largo: 700, ancho: 500, z: 150, hueco: 20};
    const lim = {egmMaxPos: 1500, alcanceMax: 790};
    const cubos = L.repartir(mesa, new Array(4).fill({largo: 200, ancho: 200, alto: 200}), lim);
    assert.equal(cubos.sinSitio, null);
    assert.deepEqual(centros(cubos.destinos), [[-180, 220], [40, 220], [260, 220], [-180, 440]]);
    // medidas distintas: la fila mide lo que la caja mas ancha y la siguiente va pegada tras ella
    const mixtas = L.repartir(mesa, [{largo: 150, ancho: 100, alto: 120}, {largo: 120, ancho: 80, alto: 90},
        {largo: 150, ancho: 60, alto: 100}, {largo: 400, ancho: 150, alto: 100}, {largo: 100, ancho: 100, alto: 80}], lim);
    assert.equal(mixtas.sinSitio, null);
    const [a, b, c, d, f] = mixtas.destinos;
    assert.equal(a.y - 50, 120);                                     // borde cercano de la fila 1 = y0 + hueco
    assert.equal(b.x - 60, a.x + 75 + 20);                           // cada caja va tras la anterior, con hueco
    assert.equal(c.x - 75, b.x + 60 + 20);
    assert.equal(d.y - 75, 120 + 100 + 20);                          // fila 2: tras la caja mas ancha de la 1 (100) + hueco
    assert.ok(f.x - 50 >= d.x + 200 + 20 - 1e-9 || f.y > d.y);       // no se solapa con la anterior
});

test('si una caja no cabe, repartir dice cual y las anteriores siguen colocadas', () => {
    const mesa = {x0: -300, y0: 100, largo: 700, ancho: 500, z: 150, hueco: 20};
    const lim = {egmMaxPos: 1500, alcanceMax: 790};
    const r = L.repartir(mesa, [{largo: 150, ancho: 100, alto: 120}, {largo: 900, ancho: 100, alto: 120}], lim);
    assert.equal(r.sinSitio, 1);
    assert.equal(r.destinos.length, 1);
});

test('los puntos de un destino: entrada por +x fuera de la zona, sobre el hueco, deposito y salida', () => {
    const caja = {largo: 200, ancho: 200, alto: 200};
    const p = L.puntosDestino(caja, {x: -60, y: 482, zMesa: 320, xEntrada: 220, altoLibre: 200});
    assert.deepEqual(p.map((q) => [q.x, q.y, q.z]), [[220, 482, 485], [-60, 482, 485], [-60, 482, 420], [-60, 482, 585]]);
    // la salida sube por encima de la caja mas alta ya dejada
    const alta = L.puntosDestino({largo: 100, ancho: 100, alto: 80}, {x: 0, y: 400, zMesa: 100, xEntrada: 200, altoLibre: 300});
    assert.equal(alta[3].z, 485);   // z_seguro manda aqui; con zMesa 300 mandaria 300 + 300 + 65
    assert.equal(L.puntosDestino({largo: 100, ancho: 100, alto: 80}, {x: 0, y: 400, zMesa: 300, xEntrada: 200, altoLibre: 300})[3].z, 665);
});

test('la vista de la mesa cuenta sitios, marca los hechos y el actual y dibuja la zona inalcanzable', () => {
    const v = L.calcularVista(estado({fase: F.AGARRADA, cajaNum: 1, nCajas: 3}));
    assert.equal(v.mesa.capacidad, 5);
    assert.deepEqual(v.mesa.huecos.map((h) => h.estado), ['hecha', 'actual', 'prevista', 'libre', 'libre']);
    assert.match(v.mesa.resumen, /Caben 5 cajas de 200 × 200 × 200 mm\. La tanda \(3\) cabe\./);
    assert.deepEqual(v.mesa.campos.map((c) => c.clave),
        ['mesaX0', 'mesaY0', 'mesaLargo', 'mesaAncho', 'mesaZ', 'mesaHueco', 'mesaGiro', 'mesaJunta', 'cajaLargo', 'cajaAncho', 'cajaAlto']);
    assert.deepEqual([...new Set(v.mesa.campos.map((c) => c.grupo))], ['zona', 'caja']);   // el limite del EGM esta en Parametros
    assert.equal(v.mesa.geometria.huecos.length, 5);
    assert.ok(v.mesa.geometria.zona.w > 0 && v.mesa.geometria.inalcanzable.length > 0);
});

test('INICIAR se bloquea si la tanda no cabe (cajas iguales) y dice cuantas caben', () => {
    const v = L.calcularVista(sim({egmMaxPos: 1000, nCajas: 5}));
    assert.equal(v.mesa.capacidad, 2);
    assert.equal(v.botones.iniciar.habilitado, false);
    assert.match(v.botones.iniciar.motivo, /caben 2 cajas y la tanda tiene 5/);
    assert.equal(v.ajustes.nCajas.sobra, true);
    assert.match(v.ajustes.nCajas.nota, /admite 2 cajas/);
    assert.equal(L.calcularVista(sim({egmMaxPos: 1000, nCajas: 2})).botones.iniciar.habilitado, true);
});

test('con cajas de tamanos distintos o en real, la estimacion no bloquea: el PC comprueba cada caja', () => {
    for (const cambios of [{cajasVariables: true}, {modoSimulacion: false}]) {
        const v = L.calcularVista(sim(Object.assign({egmMaxPos: 1000, nCajas: 5}, cambios)));
        assert.equal(v.botones.iniciar.habilitado, true);
        assert.match(v.mesa.resumen, /Con cajas más pequeñas que la de referencia caben más/);
        assert.match(v.ajustes.nCajas.nota, /comprobará las medidas reales/);
    }
});

test('con una mesa mas grande la tanda cabe; los campos tienen sus margenes', () => {
    const v = L.calcularVista(sim({egmMaxPos: 1500, nCajas: 6, mesaHueco: 10, mesaX0: -500, mesaLargo: 580, mesaAncho: 400}));
    assert.ok(v.mesa.capacidad >= 1);
    assert.equal(L.limitarCampoMesa('mesaLargo', 5), 50);
    assert.equal(L.limitarCampoMesa('mesaHueco', 1000), 300);
    assert.equal(L.limitarCampoMesa('mesaX0', '-1120.04'), -1120);
    assert.equal(L.limitarCampoMesa('mesaZ', 'x'), 0);
    assert.equal(L.limitarCampoMesa('cajaLargo', 5000), 600);
    assert.equal(L.limitarCampoMesa('egmMaxPos', 100), 500);
});

test('abortar vale mientras la tanda esta en marcha y no cuando el programa esta parado o sin empezar', () => {
    for (const fase of [F.ESPERA_INICIAR, F.COLOCANDO, F.ESPERA_CAJA, F.EGM_ABIERTO, F.VUELTA]) {
        assert.equal(L.calcularVista(estado({fase})).botones.abortar.habilitado, true, 'fase ' + fase);
    }
    for (const cambios of [{fase: F.PARADO}, {fase: F.FIN}, {fase: F.ERROR}, {fase: F.EGM_ABIERTO, ejecucion: 'stopped'}, {fase: F.EGM_ABIERTO, rws: false}]) {
        assert.equal(L.calcularVista(estado(cambios)).botones.abortar.habilitado, false, JSON.stringify(cambios));
    }
});

test('las medidas de la caja en curso y el estado de los mensajes llegan a la vista', () => {
    const v = L.calcularVista(estado({fase: F.EGM_ABIERTO, caja: '150 x 100 x 120 mm', mensajes: false}));
    assert.equal(v.orientacion.medidas, '150 x 100 x 120 mm');
    const e = L.estadoInicial();
    L.aplicarVariable(e, 'hmiMensajes', 'FALSE');
    L.aplicarVariable(e, 'cajasVariables', 'TRUE');
    L.aplicarVariable(e, 'hmiCaja', '"150 x 100 x 120 mm"');
    assert.deepEqual([e.mensajes, e.cajasVariables, e.caja], [false, true, '150 x 100 x 120 mm']);
});

test('valores por defecto: simulacion con giros al azar y cajas distintas, mensajes apagados, esperar el boton', () => {
    const e = L.estadoInicial();
    assert.deepEqual(
        [e.modoSimulacion, e.indiceFijo, e.cajasVariables, e.mensajes, e.confirmar],
        [true, 0, true, false, true]);
    const v = L.calcularVista(Object.assign(e, {rws: true, ejecucion: 'running', fase: F.ESPERA_INICIAR, pcConectado: true}));
    assert.equal(v.ajustes.giro.modo, 'azar');
});

test('cada modo tiene sus ajustes por defecto: simulacion = azar y cajas distintas; real = esperar el boton', () => {
    assert.deepEqual(L.ajustesDeModo(true), {indiceFijo: 0, cajasVariables: true});
    assert.deepEqual(L.ajustesDeModo(false), {hmiConfirmar: true});
    // los nombres son PERS de RAPID que la app sabe escribir
    for (const modo of [true, false]) {
        for (const nombre of Object.keys(L.ajustesDeModo(modo))) {
            assert.ok(L.VARIABLES[nombre], nombre);
        }
    }
});

// ---------------------------------------------------------------- tarjeta Pinza
test('la pinza se ve abierta, cerrada, cerrando o abriendo segun la orden y su confirmacion', () => {
    const con = (orden, conf, cambios) => L.vistaPinza(estado(Object.assign({senales: {sensor: false, cinta: false, pinzaCerrar: orden, pinzaCerrada: conf}}, cambios)), 1000);
    assert.deepEqual([con(false, false).titulo, con(false, false).tono], ['ABIERTA', 'neutro']);
    assert.deepEqual([con(true, true).titulo, con(true, true).tono], ['CERRADA', 'ok']);
    assert.deepEqual([con(true, false).titulo, con(true, false).tono], ['CERRANDO…', 'espera']);
    assert.deepEqual([con(false, true).titulo, con(false, true).tono], ['ABRIENDO…', 'espera']);
    assert.deepEqual([con(true, true).orden, con(true, true).confirmacion], [true, true]);
    // sin leer alguna de las dos senales no se inventa un estado
    for (const par of [[null, null], [true, null], [null, false]]) {
        const v = con(par[0], par[1]);
        assert.equal(v.estado, 'sin-lectura');
        assert.match(v.detalle, /Access Level = All/);
    }
});

test('si la confirmacion tarda mas de 3 s la tarjeta lo dice, como RAPID (fallo_pinza)', () => {
    const e = estado({senales: {sensor: false, cinta: false, pinzaCerrar: true, pinzaCerrada: false}});
    e.pinza.cambio = 10000;
    assert.equal(L.vistaPinza(e, 12500).titulo, 'CERRANDO…');
    const tarde = L.vistaPinza(e, 13100);
    assert.deepEqual([tarde.titulo, tarde.tono], ['SIN CONFIRMACIÓN', 'error']);
    assert.match(tarde.detalle, /fallo_pinza/);
    // y entra tambien por calcularVista
    assert.equal(L.calcularVista(e, 13100).pinza.titulo, 'SIN CONFIRMACIÓN');
});

test('las ordenes de pinza se cuentan por la senal PinzaCerrar y se reponen al empezar otra tanda', () => {
    const e = L.estadoInicial();
    e.nCajas = 3;
    L.ponerSenal(e, 'pinzaCerrar', false, 100);     // primera lectura: solo valor de partida
    L.ponerSenal(e, 'pinzaCerrada', false, 100);
    assert.deepEqual([e.pinza.cerrar, e.pinza.abrir, e.pinza.ultima], [0, 0, null]);
    e.cajaNum = 1;                                   // RAPID va por la caja 2
    L.ponerSenal(e, 'pinzaCerrar', true, 2000);
    L.ponerSenal(e, 'pinzaCerrar', true, 2100);     // una lectura repetida no cuenta
    L.ponerSenal(e, 'pinzaCerrada', true, 2200);
    L.ponerSenal(e, 'pinzaCerrar', false, 5000);
    assert.deepEqual([e.pinza.cerrar, e.pinza.abrir, e.pinza.ultima, e.pinza.caja, e.pinza.tUltima], [1, 1, 'abrir', 2, 5000]);
    assert.match(L.vistaPinza(e, 7000).resumen, /cerrar 1 · abrir 1 · última: abrir \(caja 2\) hace 2 s/);
    assert.match(L.vistaPinza(e, 5500).resumen, /ahora mismo/);
    // una tanda nueva (RAPID vuelve a esperar INICIAR) pone los contadores a cero
    e.fase = L.FASES.FIN;
    L.aplicarVariable(e, 'hmiFase', String(L.FASES.ESPERA_INICIAR));
    assert.deepEqual([e.pinza.cerrar, e.pinza.abrir, e.pinza.ultima], [0, 0, null]);
    assert.equal(e.pinza.cambio, 5000);   // lo ultimo que cambio la senal se conserva
});

// ---------------------------------------------------------------- ventana Parametros
test('los ajustes de puesta en marcha tienen por defecto los de RAPID', () => {
    const e = L.estadoInicial();
    assert.deepEqual([e.recogidaModo, e.recogidaX, e.recogidaY, e.zCinta], [0, 700, 0, 220]);
    assert.deepEqual([e.agarreModo, e.agarrePorcentaje, e.agarreMinimo, e.solapeMinimo, e.aperturaPinza], [1, 50, 10, 10, 0]);
    assert.deepEqual([e.tAntesAgarrar, e.tAgarre, e.tSuelta, e.tMaxPinza, e.tMaxCaja, e.tiempoConv], [0, 0, 0, 3, 40, 1]);
    assert.deepEqual([e.velocidad, e.zMinima, e.seguroX, e.seguroY, e.seguroZ, e.tcpZ, e.margenAproximacion], [100, 0, 600, -6.5, 543, 147, 65]);
    // todo ajuste de la ventana es una PERS que la app lee y escribe
    for (const c of L.CAMPOS_PARAMETROS) { assert.equal(L.VARIABLES[c.clave].escribe, true, c.clave); }
    for (const s of L.PARAMETROS) { for (const it of s.items) { assert.ok(L.VARIABLES[it.clave], it.clave); } }
});

test('la ventana Parametros reparte los ajustes en secciones y dice por que alguno no se puede cambiar', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR})).parametros;
    assert.deepEqual(v.secciones.map((s) => s.id), ['recogida', 'camara', 'pinza', 'carga', 'tiempos', 'movimiento']);
    const item = (clave) => v.secciones.flatMap((s) => s.items).find((i) => i.clave === clave);
    // en simulacion, la camara y la recogida en Y no cuentan; X si, con aviso de que la estacion manda
    assert.equal(item('recogidaModo').activo, false);
    assert.match(item('recogidaModo').nota, /Solo en Real/);
    assert.equal(item('recogidaY').activo, false);
    assert.equal(item('recogidaX').activo, true);
    assert.match(item('recogidaX').nota, /x = 700/);
    assert.equal(item('agarreHundimiento').activo, false);   // modo Porcentaje
    assert.match(item('agarreHundimiento').nota, /modo Desde la tapa/);
    assert.equal(item('agarrePorcentaje').activo, true);
    assert.equal(item('alcanceMax').activo, true);            // se escribe en RAPID como el limite del EGM, sin confirmacion
    assert.equal(item('alcanceMax').protegido, false);
    assert.deepEqual(['velocidad', 'zMinima', 'zCinta', 'tcpZ', 'seguroX', 'egmMaxPos', 'recogidaTolX'].map((c) => item(c).protegido), new Array(7).fill(true));
    assert.equal(item('tAgarre').protegido, false);
    // en real con camara: se activan los ajustes de la camara y X, Y
    const real = L.calcularVista(estado({fase: F.ESPERA_INICIAR, modoSimulacion: false, recogidaModo: 1})).parametros;
    const itemR = (clave) => real.secciones.flatMap((s) => s.items).find((i) => i.clave === clave);
    for (const c of ['recogidaModo', 'recogidaY', 'recogidaTolX', 'camaraOffsetX', 'camaraOffsetGiro', 'tMaxCamara']) { assert.equal(itemR(c).activo, true, c); }
    // con la tanda en marcha todo se bloquea
    const marcha = L.calcularVista(estado({fase: F.EGM_ABIERTO})).parametros;
    assert.equal(marcha.editable, false);
    assert.equal(marcha.secciones.flatMap((s) => s.items).every((i) => !i.activo), true);
});

test('la confirmacion de un ajuste protegido dice que cambia y de que a que', () => {
    const it = (clave) => L.CAMPOS_PARAMETROS.find((c) => c.clave === clave);
    const egm = L.textoConfirmacion(it('egmMaxPos'), 1500, 1000);
    assert.equal(egm.titulo, 'Cambiar el límite del EGM');
    assert.match(egm.lineas.join(' '), /¿Cambiarlo de 1000 a 1500 mm\?/);
    const vel = L.textoConfirmacion(it('velocidad'), 40, 100);
    assert.match(vel.lineas[0], /Empieza lento/);
    assert.equal(vel.lineas[1], '¿Cambiarlo de 100 a 40 mm/s?');
    assert.equal(L.limitarCampoMesa('velocidad', 500), 100);
    assert.equal(L.limitarCampoMesa('tMaxPinza', 0), 0.5);
    assert.equal(L.limitarCampoMesa('egmMaxPos', 100), 500);
});

test('altura de agarre: por porcentaje o desde la tapa, con minimo, alto minimo y apertura (como altura_agarre del PC)', () => {
    const ag = (cambios) => Object.assign({modo: 0, porcentaje: 50, hundimiento: 30, minimo: 10, solape: 10, apertura: 0}, cambios);
    const h = (caja, a) => L.alturaAgarre(caja, {agarre: ag(a)});
    assert.equal(h({largo: 200, ancho: 100, alto: 120}, {}).h, 60);
    assert.equal(h({largo: 200, ancho: 100, alto: 120}, {porcentaje: 75}).h, 90);
    for (const alto of [80, 120, 200]) { assert.equal(alto - h({largo: 150, ancho: 100, alto}, {modo: 1}).h, 30); }
    assert.equal(h({largo: 150, ancho: 100, alto: 100}, {porcentaje: 10, minimo: 25}).h, 25);
    assert.match(h({largo: 150, ancho: 100, alto: 20}, {minimo: 30, solape: 5}).error, /por encima de la tapa/);
    assert.match(h({largo: 150, ancho: 100, alto: 15}, {solape: 20}).error, /necesita tocar/);
    assert.match(h({largo: 150, ancho: 100, alto: 120}, {apertura: 90}).error, /abre 90 mm/);
    assert.equal(h({largo: 300, ancho: 80, alto: 120}, {apertura: 90}).h, 60);   // el lado que cierra es el ancho
});

test('el reparto de la mesa usa los ajustes de puesta en marcha: altura de agarre, punto de espera, TCP y suelo', () => {
    const caja = {largo: 200, ancho: 200, alto: 200};
    const d = {x: -60, y: 482, zMesa: 320, xEntrada: 220, altoLibre: 200};
    const defecto = L.puntosDestino(caja, d, {});
    assert.deepEqual(defecto.map((p) => p.z), [485, 485, 420, 585]);
    // desde la tapa con 30 mm: h = 170 -> el TCP baja a 320 + 170 y el viaje sube lo mismo
    const tapa = L.puntosDestino(caja, d, {agarre: {modo: 1, porcentaje: 50, hundimiento: 30, minimo: 10, solape: 10, apertura: 0}});
    assert.deepEqual(tapa.map((p) => p.z), [555, 555, 490, 585]);
    // un margen mayor sube el viaje y la salida
    assert.deepEqual(L.puntosDestino(caja, d, {margen: 100}).map((p) => p.z), [520, 520, 420, 620]);
    // el punto de espera y el largo de la pinza cambian lo que el robot alcanza
    const lim = {egmMaxPos: 1500, alcanceMax: 790};
    const p = {x: -300, y: 400, z: 420};
    assert.equal(L.puntoPermitido(p, lim), true);
    assert.equal(L.puntoPermitido(p, Object.assign({inicio: [-900, 400, 543]}, lim)), true);
    assert.equal(L.puntoPermitido(p, {inicio: [600, -6.5, 543], egmMaxPos: 900, alcanceMax: 790}), false);   // a 995 mm de su punto de espera, con limite 900
    assert.equal(L.puntoPermitido({x: 0, y: 300, z: 600}, Object.assign({tcp: 147}, lim)), true);   // brida 747
    assert.equal(L.puntoPermitido({x: 0, y: 300, z: 600}, Object.assign({tcp: 250}, lim)), false);  // brida 850 > 800
    // suelo del TCP: por debajo de zMinima o de las superficies, no
    assert.equal(L.puntoPermitido({x: 0, y: 300, z: 300}, Object.assign({zMesa: 320, zCinta: 220}, lim)), true);
    assert.equal(L.puntoPermitido({x: 0, y: 300, z: 200}, Object.assign({zMesa: 320, zCinta: 220}, lim)), false);
    assert.equal(L.puntoPermitido({x: 0, y: 300, z: 400}, Object.assign({zMesa: 320, zCinta: 220, zMinima: 450}, lim)), false);
});

test('si la caja de referencia no se puede agarrar con los ajustes de agarre, la vista avisa', () => {
    const v = L.calcularVista(estado({aperturaPinza: 150}));   // la caja de referencia mide 200 de ancho
    assert.ok(v.avisos.some((a) => a.nivel === 'aviso' && /no se puede agarrar.*abre 150 mm/.test(a.texto)));
    assert.equal(L.calcularVista(estado({})).avisos.some((a) => /no se puede agarrar/.test(a.texto)), false);
});

test('la tarjeta Pinza usa el tiempo maximo de la app para decir SIN CONFIRMACION', () => {
    const e = estado({tMaxPinza: 6, senales: {sensor: false, cinta: false, pinzaCerrar: true, pinzaCerrada: false}});
    e.pinza.cambio = 10000;
    assert.equal(L.vistaPinza(e, 14000).titulo, 'CERRANDO…');           // 4 s < 6 s
    assert.equal(L.vistaPinza(e, 16100).titulo, 'SIN CONFIRMACIÓN');
    assert.match(L.vistaPinza(e, 16100).detalle, /RAPID espera 6 s/);
});

// ---------------------------------------------------------------- valores por defecto y fichero CSV de ajustes
test('los ajustes que se reponen, guardan y cargan son los de Parametros, la mesa y la caja de referencia', () => {
    const claves = L.AJUSTES.map((a) => a.clave);
    assert.equal(new Set(claves).size, claves.length);
    for (const c of ['recogidaModo', 'agarreModo', 'velocidad', 'tiempoConv', 'seguroZ', 'egmMaxPos', 'alcanceMax', 'mesaX0', 'mesaHueco', 'cajaLargo', 'cajaAlto']) {
        assert.ok(claves.includes(c), c);
    }
    // lo de cada tanda y lo de solo lectura no entra
    for (const c of ['nCajas', 'modoSimulacion', 'indiceFijo', 'hmiConfirmar', 'confirmar', 'mensajes', 'cajasVariables']) {
        assert.equal(claves.includes(c), false, c);
    }
    const defecto = L.valoresPorDefecto();
    const e = L.estadoInicial();
    assert.deepEqual(Object.keys(defecto), claves);
    for (const c of claves) { assert.equal(defecto[c], e[c], c); }
    assert.equal(defecto.egmMaxPos, 1500);
    assert.deepEqual([defecto.mesaX0, defecto.mesaY0], [-900, 150]);
});

test('cambiosHacia dice que ajustes cambian, de que a que y cuales son protegidos', () => {
    const e = Object.assign(L.estadoInicial(), {velocidad: 40, tAgarre: 1.5, mesaHueco: 25, recogidaModo: 1});
    const r = L.cambiosHacia(e, L.valoresPorDefecto());
    const por = Object.fromEntries(r.cambios.map((c) => [c.clave, c]));
    assert.deepEqual(Object.keys(por).sort(), ['mesaHueco', 'recogidaModo', 'tAgarre', 'velocidad']);
    assert.deepEqual([por.velocidad.antes, por.velocidad.ahora, por.velocidad.protegido, por.velocidad.unidad], [40, 100, true, 'mm/s']);
    assert.equal(por.tAgarre.protegido, false);
    assert.equal(r.iguales, L.AJUSTES.length - 4);
    // lo que no esta en los valores no cuenta
    assert.deepEqual(L.cambiosHacia(e, {velocidad: 100}).cambios.map((c) => c.clave), ['velocidad']);
    assert.equal(L.cambiosHacia(L.estadoInicial(), L.valoresPorDefecto()).cambios.length, 0);
});

test('el CSV de ajustes tiene cabecera, una linea por ajuste y se lee de vuelta tal cual', () => {
    const e = Object.assign(L.estadoInicial(), {velocidad: 40, seguroY: -12.5, tAgarre: 1.5, agarreModo: 0, mesaX0: -850});
    const csv = L.aCsv(e);
    const lineas = csv.trim().split('\r\n');
    assert.equal(lineas[0], 'parametro;valor;unidad;descripcion');
    assert.equal(lineas.length, L.AJUSTES.length + 1);
    assert.ok(lineas.includes('velocidad;40;mm/s;Movimiento y seguridad: Velocidad máxima'));
    assert.ok(lineas.includes('seguroY;-12.5;mm;Movimiento y seguridad: Punto de espera Y'));
    assert.ok(lineas.every((l) => l.split(';').length === 4));
    // ida y vuelta: leer lo que se acaba de escribir no cambia nada, y sobre un estado distinto lo deja igual
    const r = L.desdeCsv(csv, e);
    assert.deepEqual([r.reconocidos, r.cambios.length, r.ignorados.length], [L.AJUSTES.length, 0, 0]);
    const otro = L.estadoInicial();
    const r2 = L.desdeCsv(csv, otro);
    assert.deepEqual(r2.cambios.map((c) => c.clave).sort(), ['agarreModo', 'mesaX0', 'seguroY', 'tAgarre', 'velocidad']);
    assert.equal(r2.cambios.find((c) => c.clave === 'seguroY').ahora, -12.5);
});

test('el CSV acepta separadores y comas decimales de Excel, cabecera opcional, comentarios y BOM', () => {
    const e = L.estadoInicial();
    const excel = '﻿parametro;valor;unidad;descripcion\r\n# comentario\r\n\r\ntAgarre;1,5;s;x\r\nvelocidad;60;mm/s;x\r\n';
    const r = L.desdeCsv(excel, e);
    assert.deepEqual(r.cambios.map((c) => [c.clave, c.ahora]), [['velocidad', 60], ['tAgarre', 1.5]].sort((a, b) => L.AJUSTES.findIndex((x) => x.clave === a[0]) - L.AJUSTES.findIndex((x) => x.clave === b[0])));
    // separado por comas, y sin cabecera ni columnas de mas
    const comas = L.desdeCsv('velocidad,40\ntAgarre,2', e);
    assert.deepEqual(comas.cambios.map((c) => [c.clave, c.ahora]), [['tAgarre', 2], ['velocidad', 40]]);
    // tabulador
    assert.equal(L.desdeCsv('velocidad\t30', e).cambios[0].ahora, 30);
    // si una clave sale dos veces vale la ultima
    assert.equal(L.desdeCsv('velocidad;30\nvelocidad;50', e).cambios[0].ahora, 50);
    // un valor con muchos decimales se redondea a uno, como los campos de la app
    assert.equal(L.desdeCsv('tAgarre;1.26', e).cambios[0].ahora, 1.3);
});

test('el CSV ignora lo que no vale y lo dice: ajustes desconocidos, valores raros, fuera de margen y modos invalidos', () => {
    const e = L.estadoInicial();
    const r = L.desdeCsv([
        'parametro;valor', 'velocidad;50', 'nCajas;7', 'tAgarre;abc', 'tMaxPinza;0.1', 'zCinta;99999', 'agarreModo;3', 'recogidaModo;1', 'solapeMinimo;'
    ].join('\n'), e);
    assert.deepEqual(r.cambios.map((c) => c.clave).sort(), ['recogidaModo', 'velocidad']);
    const motivo = Object.fromEntries(r.ignorados.map((i) => [i.texto, i.motivo]));
    assert.equal(motivo.nCajas, 'ajuste desconocido');          // los de cada tanda no se cargan de un fichero
    assert.equal(motivo.tAgarre, 'valor no numérico');
    assert.match(motivo.tMaxPinza, /fuera de margen \(0\.5 a 30\)/);
    assert.match(motivo.zCinta, /fuera de margen/);
    assert.match(motivo.agarreModo, /modo no válido \(0 = Porcentaje, 1 = Desde la tapa, 2 = Cuerda\)/);
    assert.equal(motivo.solapeMinimo, 'valor no numérico');
    assert.deepEqual(r.ignorados.map((i) => i.linea), [3, 4, 5, 6, 7, 9]);
    // un fichero que no es de ajustes no reconoce nada
    assert.equal(L.desdeCsv('hola;mundo\nadios;1', e).reconocidos, 0);
    assert.equal(L.desdeCsv('', e).reconocidos, 0);
});

test('el nombre del fichero se valida: sin ruta, sin tildes ni puntos y sin .csv repetido', () => {
    assert.deepEqual(L.nombreFicheroValido('lab 1'), {ok: true, nombre: 'lab 1', motivo: ''});
    assert.equal(L.nombreFicheroValido('  prueba_2-b.CSV ').nombre, 'prueba_2-b');
    assert.equal(L.nombreFicheroValido('prueba.csv.csv').ok, false);   // el segundo .csv deja un punto
    for (const mal of ['', '   ', '.csv', '../x', 'a/b', 'a\\b', 'niño', 'a.b', '-x', 'x'.repeat(41), null, undefined]) {
        assert.equal(L.nombreFicheroValido(mal).ok, false, String(mal));
    }
    assert.match(L.nombreFicheroValido('a/b').motivo, /letras, números/);
    assert.equal(L.nombreFicheroValido('x'.repeat(40)).ok, true);
});

test('la carpeta de fotos se elige entre las que da el PC (camaraLista1..3) y «la del PC» es la primera', () => {
    assert.deepEqual(L.carpetasDe(estado({})), []);
    assert.deepEqual(L.opcionesCarpeta(estado({})), [{valor: '', texto: 'La del PC'}]);
    const e = estado({camaraLista1: 'juego_a; juego_b', camaraLista2: '', camaraLista3: 'celda;;casa '});
    assert.deepEqual(L.carpetasDe(e), ['juego_a', 'juego_b', 'celda', 'casa']);
    assert.deepEqual(L.opcionesCarpeta(e).map((o) => o.valor), ['', 'juego_a', 'juego_b', 'celda', 'casa']);
    // la elegida se sigue viendo aunque el PC ya no la ofrezca
    const viejo = L.opcionesCarpeta(Object.assign(e, {camaraCarpeta: 'borrada'}));
    assert.deepEqual(viejo[viejo.length - 1], {valor: 'borrada', texto: 'borrada (no está en la lista)'});
});

test('la seccion Camara: solo se elige en Real y con la tanda parada, avisa si el PC no ha dado la lista y cuenta las fotos', () => {
    const item = (v, clave) => v.secciones.flatMap((s) => s.items).find((i) => i.clave === clave);
    const sim = L.calcularVista(estado({fase: F.ESPERA_INICIAR, camaraLista1: 'juego_a;juego_b'})).parametros;
    assert.equal(item(sim, 'camaraCarpeta').tipo, 'carpeta');
    assert.equal(item(sim, 'camaraCarpeta').activo, false);                      // en simulacion no hay camara
    assert.match(item(sim, 'camaraCarpeta').nota, /Solo en Real/);
    const real = L.calcularVista(estado({fase: F.ESPERA_INICIAR, modoSimulacion: false, camaraLista1: 'juego_a;juego_b'})).parametros;
    assert.equal(item(real, 'camaraCarpeta').activo, true);
    assert.equal(item(real, 'camaraCarpeta').opciones.length, 3);
    assert.equal(item(real, 'camaraCarpeta').nota, '');
    const enMarcha = L.calcularVista(estado({fase: F.CINTA, modoSimulacion: false, camaraLista1: 'juego_a'})).parametros;
    assert.equal(item(enMarcha, 'camaraCarpeta').activo, false);                 // con la tanda en marcha, bloqueada
    const sinLista = L.calcularVista(estado({fase: F.ESPERA_INICIAR, modoSimulacion: false})).parametros;
    assert.match(item(sinLista, 'camaraCarpeta').nota, /aún no ha dado la lista/);
    // lo que dice el PC: antes de saber nada, guion; despues, el numero de fotos y el estado
    assert.equal(item(real, 'camaraFotos').texto, '—');
    assert.equal(item(real, 'camaraEstado').texto, 'el PC aún no ha dicho nada');
    const vivo = L.calcularVista(estado({fase: F.ESPERA_INICIAR, modoSimulacion: false, camaraFotos: 0, camaraEstado: 'en vivo: camara USB'})).parametros;
    assert.equal(item(vivo, 'camaraFotos').texto, 'cámara en vivo');            // una camara de verdad no tiene fotos que contar
    const dicho = L.calcularVista(estado({fase: F.ESPERA_INICIAR, modoSimulacion: false, camaraFotos: 3, camaraEstado: 'ok'})).parametros;
    assert.equal(item(dicho, 'camaraFotos').texto, '3 fotos');
    assert.equal(item(dicho, 'camaraEstado').texto, 'ok');
    assert.equal(item(dicho, 'camaraFotos').activo, false);                      // solo lectura
});

test('la carpeta de fotos es texto: no entra en los ajustes del CSV ni en los valores por defecto numericos', () => {
    for (const clave of ['camaraCarpeta', 'camaraFotos', 'camaraEstado', 'camaraLista1']) {
        assert.equal(L.AJUSTES.some((a) => a.clave === clave), false, clave);
        assert.equal(Object.prototype.hasOwnProperty.call(L.valoresPorDefecto(), clave), false, clave);
    }
    assert.doesNotMatch(L.aCsv(estado({camaraCarpeta: 'juego_a'})), /camara(Carpeta|Fotos|Estado|Lista)/);
    const r = L.desdeCsv('camaraCarpeta;juego_a;;x\r\nrecogidaX;650;;x\r\n', estado({}));
    assert.deepEqual(r.ignorados.map((i) => i.texto), ['camaraCarpeta']);        // el CSV no puede elegir carpeta
    assert.equal(r.cambios.length, 1);
    // las PERS de la camara estan en la tabla de variables: la carpeta la escribe la app; la lista y lo que dice el PC, no
    assert.equal(L.VARIABLES.camaraCarpeta.escribe, true);
    for (const c of ['camaraLista1', 'camaraLista2', 'camaraLista3', 'camaraFotos', 'camaraEstado']) { assert.ok(!L.VARIABLES[c].escribe, c); }
});

test('el resumen de la tanda solo aparece al acabarla y cuenta cajas, tiempos, pinza e incidencias', () => {
    let r = L.nuevoResumen(1000, 5);
    assert.equal(L.vistaResumen(r, estado({ cajaNum: 2 })).visible, false);
    r = L.marcarIncidencia(L.marcarIncidencia(r, 'sinConfirmacion'), 'sinConfirmacion');
    r = L.marcarIncidencia(r, 'sinLectura');
    r = L.cerrarResumen(r, 'terminada', 1000 + 125000, '');
    const pinza = {cerrar: 5, abrir: 5, ultima: 'abrir', caja: 5, tUltima: 0, cambio: 0};
    const v = L.vistaResumen(r, estado({ cajaNum: 5, pinza: pinza }));
    const fila = (nombre) => v.filas.find((f) => f.nombre === nombre).valor;
    assert.equal(v.visible, true);
    assert.equal(v.titulo, 'Resumen de la tanda');
    assert.equal(v.tono, 'ok');
    assert.equal(fila('Resultado'), 'Terminada');
    assert.equal(fila('Cajas colocadas'), '5 de 5');
    assert.equal(fila('Sin colocar'), 'ninguna');
    assert.equal(fila('Duración'), '2:05');
    assert.equal(fila('Tiempo medio por caja'), '0:25');
    assert.equal(fila('Pinza'), 'cerrada 5 veces · abierta 5 veces');
    assert.equal(fila('Incidencias'), 'pinza sin confirmar 2 veces · sin lectura de la pinza 1 vez');
});

test('una tanda abortada o parada por error dice por que quedo a medias; sin hora de inicio la duracion es un guion', () => {
    const a = L.cerrarResumen(L.nuevoResumen(null, 4), 'abortada', 5000, 'parada desde la app');
    const va = L.vistaResumen(a, estado({ cajaNum: 1 }));
    const fila = (nombre) => va.filas.find((f) => f.nombre === nombre).valor;
    assert.equal(va.titulo, 'Resumen de la tanda');
    assert.equal(va.tono, 'aviso');
    assert.equal(fila('Resultado'), 'Abortada');
    assert.equal(fila('Cajas colocadas'), '1 de 4');
    assert.equal(fila('Sin colocar'), '3 · parada desde la app');
    assert.equal(fila('Duración'), '—');
    const b = L.cerrarResumen(L.nuevoResumen(0, 2), 'error', 3000, 'Parada por fallo');
    const vb = L.vistaResumen(b, estado({ cajaNum: 0 }));
    assert.equal(vb.tono, 'error');
    assert.equal(vb.filas.find((f) => f.nombre === 'Duración').valor, '0:03');
    assert.equal(vb.filas.find((f) => f.nombre === 'Tiempo medio por caja').valor, '—');
});

test('el historial: una linea por tanda, con ; como separador, comillas si hace falta y segundos enteros', () => {
    const inicio = Date.UTC(2026, 11, 1, 10, 0, 0);
    const r = L.cerrarResumen(L.nuevoResumen(inicio, 3), 'terminada', inicio + 100000, '');
    const pinza = {cerrar: 3, abrir: 3, ultima: null, caja: 0, tUltima: 0, cambio: 0};
    const celdas = L.filaHistorial(r, estado({ cajaNum: 3, modoSimulacion: false, pinza: pinza })).split(';');
    assert.equal(celdas.length, L.CABECERA_HISTORIAL.split(';').length);
    assert.equal(celdas.slice(1).join(';'), 'real;3;3;terminada;100;33;3;3;0;0;');
    assert.equal(L.csvFila(['a;b', 'c"d', 'x\ny']), '"a;b";"c""d";"x\ny"');
});

test('los avisos de PERS que faltan: al operario le basta con saber que no es el programa de la app; los nombres, solo al tecnico', () => {
    const v = L.calcularVista(estado({ faltan: ['hmiFase', 'hmiMensaje'] }));
    const alOperario = v.avisos.filter((a) => a.solo !== 'tecnico');
    assert.ok(alOperario.some((a) => a.nivel === 'error' && /no es el de esta app/.test(a.texto)));
    assert.equal(alOperario.some((a) => /hmiFase/.test(a.texto)), false);
    assert.ok(v.avisos.some((a) => a.solo === 'tecnico' && /hmiFase, hmiMensaje/.test(a.texto)));
});

test('midiendo la caja: el PC mide con el robot quieto; es la caja en curso y se puede abortar', () => {
    const v = L.calcularVista(estado({fase: F.MIDIENDO, cajaNum: 1}));
    assert.equal(v.caja.texto, 'Caja 2 de 5');
    assert.equal(v.banner.titulo, 'Midiendo la caja');
    assert.equal(v.pasos.find((p) => p.id === 'midiendo').estado, 'actual');
    assert.equal(v.botones.abortar.habilitado, true);
    assert.equal(v.botones.cajaEnPosicion.habilitado, false);
});

test('mesa llena: la tanda acaba antes de todas las cajas, la siguiente exige Play y el resumen lo dice', () => {
    const v = L.calcularVista(estado({fase: F.MESA_LLENA, cajaNum: 3, ejecucion: 'stopped'}));
    assert.equal(v.banner.titulo, 'No entran más cajas');
    assert.equal(v.banner.tono, 'espera');
    assert.equal(v.caja.texto, '3 de 5 cajas hechas (mesa llena)');
    assert.equal(v.ajustes.editable, true);
    assert.equal(v.botones.iniciar.habilitado, false);
    const r = L.cerrarResumen(L.nuevoResumen(0, 5), 'mesa llena', 60000, 'la última caja se queda en la cinta');
    const vr = L.vistaResumen(r, estado({cajaNum: 3}));
    assert.equal(vr.tono, 'ok');
    assert.equal(vr.filas.find((f) => f.nombre === 'Resultado').valor, 'Mesa llena');
    assert.equal(vr.filas.find((f) => f.nombre === 'Sin colocar').valor, '2 · la última caja se queda en la cinta');
});

// ---------------------------------------------------------------- visita 1 al laboratorio: cuerda, holgura, mesa baja, pinza a mano y posiciones
const cuerda = (cambios) => ({agarre: Object.assign({modo: 2, porcentaje: 50, hundimiento: 40, minimo: 10, solape: 10, apertura: 0}, cambios)});

test('agarre por cuerda: h = alto + cuerda (puede pasar de la tapa), sin solape ni apertura, y se rechaza si queda bajo el minimo', () => {
    assert.deepEqual(L.alturaAgarre({largo: 200, ancho: 150, alto: 120}, cuerda()), {h: 160});
    assert.deepEqual(L.alturaAgarre({largo: 200, ancho: 150, alto: 120}, cuerda({hundimiento: 0})), {h: 120});
    // una caja baja y ancha: por las paredes se rechaza (solape y apertura), con cuerda se agarra
    assert.deepEqual(L.alturaAgarre({largo: 300, ancho: 200, alto: 5}, cuerda({apertura: 90, solape: 40, hundimiento: 40})), {h: 45});
    assert.ok(L.alturaAgarre({largo: 300, ancho: 200, alto: 5}, cuerda({modo: 0, apertura: 90, solape: 40})).error);
    assert.match(L.alturaAgarre({largo: 100, ancho: 100, alto: 5}, cuerda({hundimiento: 0, minimo: 30})).error, /la cuerda queda a 5 mm/);
});

test('el punto de soltar lleva la holgura y el de viaje cuenta la cuerda que sobresale de la tapa', () => {
    const caja = {largo: 200, ancho: 150, alto: 120};
    const lim = Object.assign(cuerda(), {holgura: 10, margen: 65, zCinta: 220});
    // h = 160: suelta a 300 + 160 + 10 = 470; viaja a max(220 + 160 + 65, 470 + 65) = 535; sale a max(485, 300 + 120 + 65) = 485
    const z = L.puntosDestino(caja, {x: 550, y: 0, zMesa: 300, xEntrada: 550, altoLibre: 120}, lim).map((p) => p.z);
    assert.deepEqual(z, [535, 535, 470, 485]);
    // sin holgura ni cuerda es lo de siempre: h = 60 (el centro), suelta a 300 + 60 = 360 y viaja a max(220 + 120 + 65, 360 + 65) = 425
    const antes = L.puntosDestino(caja, {x: 550, y: 0, zMesa: 300, xEntrada: 550, altoLibre: 120}, {margen: 65, zCinta: 220}).map((p) => p.z);
    assert.deepEqual(antes, [425, 425, 360, 485]);
});

test('la altura de la mesa admite hasta -500 en la app, y el suelo del TCP rechaza las que dejarian el punto de soltar bajo el plano de la base', () => {
    assert.equal(L.limitarCampoMesa('mesaZ', -300), -300);
    assert.equal(L.limitarCampoMesa('mesaZ', -900), -500);
    const caja = {largo: 120, ancho: 100, alto: 120};
    const mesa = (z) => ({x0: 300, y0: -150, largo: 300, ancho: 300, z: z, hueco: 40});   // la entrada (x0 + largo + media caja + hueco) queda a 700, dentro del alcance
    // egmMaxPos grande: una mesa tan baja queda lejos del punto de espera y el limite del EGM por defecto no deja llegar
    const lim = (z) => L.limitesDeEstado(estado({egmMaxPos: 1000, agarreModo: 2, agarreHundimiento: 40, holguraSuelta: 10, mesaZ: z}));
    // h + holgura = 170: la mesa puede llegar a -170 (el TCP baja a z = 0)
    assert.ok(L.estimarMesa(mesa(-100), caja, lim(-100)).capacidad >= 1);
    assert.equal(L.estimarMesa(mesa(-200), caja, lim(-200)).capacidad, 0);
});

test('Parametros con cuerda: la altura de la cuerda vale (con su nombre y su ayuda), el solape y la apertura no; en las paredes, al reves', () => {
    const item = (e, clave) => L.calcularVista(estado(Object.assign({fase: F.ESPERA_INICIAR}, e))).parametros.secciones.flatMap((s) => s.items).find((i) => i.clave === clave);
    const modo = item({agarreModo: 2}, 'agarreModo');
    assert.deepEqual(modo.opciones.map((o) => o.texto), ['Porcentaje', 'Desde la tapa', 'Cuerda']);
    assert.equal(item({agarreModo: 2}, 'agarreHundimiento').activo, true);
    assert.equal(item({agarreModo: 2}, 'agarreHundimiento').nombre, 'Cuerda sobre la tapa');
    assert.match(item({agarreModo: 2}, 'agarreHundimiento').ayuda, /ENCIMA de la tapa/);
    assert.equal(item({agarreModo: 2}, 'solapeMinimo').activo, false);
    assert.match(item({agarreModo: 2}, 'solapeMinimo').nota, /Solo con los modos Porcentaje y Desde la tapa/);
    assert.equal(item({agarreModo: 2}, 'aperturaPinza').activo, false);
    assert.equal(item({agarreModo: 1}, 'agarreHundimiento').nombre, 'Agarre bajo la tapa');
    assert.equal(item({agarreModo: 1}, 'solapeMinimo').activo, true);
    assert.equal(item({agarreModo: 0}, 'agarreHundimiento').activo, false);
    assert.equal(item({agarreModo: 0}, 'agarrePorcentaje').activo, true);
});

test('confirmarPinza es un ajuste de modo sobre una PERS bool: el CSV lo guarda como 1/0 y lo lee como true/false', () => {
    const e = estado({confirmarPinza: false});
    assert.match(L.aCsv(e), /^confirmarPinza;0;/m);
    assert.match(L.aCsv(estado({confirmarPinza: true})), /^confirmarPinza;1;/m);
    const r = L.desdeCsv('confirmarPinza;1', e);
    assert.deepEqual(r.cambios.map((c) => [c.clave, c.ahora, c.textoAntes, c.textoAhora]), [['confirmarPinza', true, 'No esperar', 'Esperar PinzaCerrada']]);
    assert.equal(L.desdeCsv('confirmarPinza;0', e).cambios.length, 0);            // ya vale eso
    assert.match(L.desdeCsv('confirmarPinza;2', e).ignorados[0].motivo, /modo no válido/);
    const item = L.calcularVista(estado({fase: F.ESPERA_INICIAR, confirmarPinza: false})).parametros.secciones.flatMap((s) => s.items).find((i) => i.clave === 'confirmarPinza');
    assert.equal(item.valor, 0);
    assert.equal(item.bool, true);
});

test('la carga de la pinza: masa con dos decimales y centro de gravedad, en su seccion, y el valor por defecto es el de RAPID', () => {
    const v = L.calcularVista(estado({fase: F.ESPERA_INICIAR})).parametros;
    const carga = v.secciones.find((s) => s.id === 'carga');
    assert.deepEqual(carga.items.map((i) => i.clave), ['pinzaMasa', 'pinzaCdgX', 'pinzaCdgY', 'pinzaCdgZ']);
    assert.equal(carga.items[0].protegido, true);
    assert.equal(L.limitarCampoMesa('pinzaMasa', 0.855), 0.86);
    assert.equal(L.limitarCampoMesa('pinzaMasa', 9), 5);
    assert.equal(L.limitarCampoMesa('pinzaMasa', 0), 0.1);
    assert.deepEqual(L.desdeCsv('pinzaMasa;0.85', estado()).cambios.map((c) => c.ahora), [0.85]);
    const d = L.valoresPorDefecto();
    assert.deepEqual([d.pinzaMasa, d.pinzaCdgX, d.pinzaCdgY, d.pinzaCdgZ, d.holguraSuelta, d.confirmarPinza], [0.5, 0, 0, 50, 0, true]);
});

test('el tecnico puede iniciar aunque la estimacion diga que no caben (con aviso); el operario sigue bloqueado', () => {
    const operario = L.calcularVista(sim({egmMaxPos: 1000, nCajas: 5}));
    assert.equal(operario.botones.iniciar.habilitado, false);
    const tecnico = L.calcularVista(sim({egmMaxPos: 1000, nCajas: 5, perfil: 'tecnico'}));
    assert.equal(tecnico.botones.iniciar.habilitado, true);
    assert.match(tecnico.botones.iniciar.avisoSitio, /estimación de la app dice que en la mesa caben 2 cajas y la tanda tiene 5/);
    const aviso = tecnico.avisos.find((a) => /Puedes iniciar igualmente/.test(a.texto));
    assert.ok(aviso && aviso.solo === 'tecnico');
    // si cabe, ni aviso ni texto
    const cabe = L.calcularVista(sim({egmMaxPos: 1000, nCajas: 2, perfil: 'tecnico'}));
    assert.equal(cabe.botones.iniciar.avisoSitio, '');
    assert.equal(cabe.avisos.some((a) => /Puedes iniciar igualmente/.test(a.texto)), false);
});

test('las ordenes de la pinza a mano: una salida (1 cierra, 0 abre) o dos (se quita la contraria antes)', () => {
    const una = {cerrar: 'PinzaCerrar', abrir: '', confirmacion: 'PinzaCerrada'};
    const dos = {cerrar: 'GripCierra', abrir: 'GripAbre', confirmacion: 'GripListo'};
    assert.deepEqual(L.ordenesPinza(una, 'cerrar'), [{senal: 'PinzaCerrar', valor: 1}]);
    assert.deepEqual(L.ordenesPinza(una, 'abrir'), [{senal: 'PinzaCerrar', valor: 0}]);
    assert.deepEqual(L.ordenesPinza(dos, 'cerrar'), [{senal: 'GripAbre', valor: 0}, {senal: 'GripCierra', valor: 1}]);
    assert.deepEqual(L.ordenesPinza(dos, 'abrir'), [{senal: 'GripCierra', valor: 0}, {senal: 'GripAbre', valor: 1}]);
    assert.deepEqual(L.SENALES_PINZA, una);
});

test('el nombre de una senal: letras, numeros y guion bajo; el de abrir puede quedar vacio', () => {
    assert.equal(L.nombreSenalValido(' PinzaCerrar ', false).nombre, 'PinzaCerrar');
    assert.equal(L.nombreSenalValido('do_Grip_1', false).ok, true);
    for (const mal of ['', '   ', 'con espacio', 'tilde_ñ', '1abc', 'a-b', 'x'.repeat(33), null]) {
        assert.equal(L.nombreSenalValido(mal, false).ok, false, String(mal));
    }
    assert.equal(L.nombreSenalValido('', true).ok, true);
});

test('los botones de la pinza: solo se ven al tecnico y se bloquean con la tanda en marcha, con el motivo', () => {
    assert.equal(L.calcularVista(estado({fase: F.ESPERA_INICIAR})).pinza.botones.visible, false);   // operario
    const parado = L.calcularVista(estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico'})).pinza.botones;
    assert.equal(parado.visible, true);
    assert.deepEqual([parado.cerrar.habilitado, parado.abrir.habilitado, parado.cerrar.motivo], [true, true, '']);
    assert.equal(L.calcularVista(estado({fase: F.PARADO, ejecucion: 'stopped', perfil: 'tecnico'})).pinza.botones.cerrar.habilitado, true);
    const enMarcha = L.calcularVista(estado({fase: F.EGM_ABIERTO, perfil: 'tecnico'})).pinza.botones;
    assert.deepEqual([enMarcha.cerrar.habilitado, enMarcha.abrir.habilitado], [false, false]);
    assert.match(enMarcha.cerrar.motivo, /Bloqueado mientras la tanda está en marcha/);
    assert.match(L.calcularVista(estado({fase: F.ERROR, perfil: 'tecnico'})).pinza.botones.cerrar.motivo, /hasta reiniciar/);
    assert.match(L.calcularVista(estado({rws: false, perfil: 'tecnico'})).pinza.botones.cerrar.motivo, /Sin conexión con RAPID/);
});

test('la prueba de pinza a mano mide lo que tarda la confirmacion, avisa si no llega y no espera con confirmarPinza FALSE', () => {
    const e = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico', tMaxPinza: 3});
    L.ponerSenal(e, 'pinzaCerrar', false, 0);
    L.ponerSenal(e, 'pinzaCerrada', false, 0);
    assert.equal(L.vistaPinza(e, 500, true).prueba.texto, '');
    L.empezarPruebaPinza(e, 'cerrar', 1000);
    L.ponerSenal(e, 'pinzaCerrar', true, 1010);
    let p = L.vistaPinza(e, 1500, true);
    assert.match(p.prueba.texto, /esperando la confirmación… 0,5 s/);
    assert.equal(p.esperando, true);
    L.ponerSenal(e, 'pinzaCerrada', true, 1800);
    p = L.vistaPinza(e, 2000, true);
    assert.equal(p.prueba.texto, 'Confirmada en 0,8 s.');
    assert.equal(p.prueba.tono, 'ok');
    assert.equal(p.esperando, false);
    // sin confirmacion: pasado tMaxPinza
    const f = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico', tMaxPinza: 3});
    L.ponerSenal(f, 'pinzaCerrar', false, 0);
    L.ponerSenal(f, 'pinzaCerrada', false, 0);
    L.empezarPruebaPinza(f, 'cerrar', 1000);
    L.ponerSenal(f, 'pinzaCerrar', true, 1010);
    p = L.vistaPinza(f, 4500, true);
    assert.match(p.prueba.texto, /SIN CONFIRMACIÓN: pasaron 3,0 s y PinzaCerrada no ha cambiado/);
    assert.equal(p.prueba.tono, 'error');
    // abrir se confirma cuando PinzaCerrada baja
    L.empezarPruebaPinza(e, 'abrir', 5000);
    L.ponerSenal(e, 'pinzaCerrar', false, 5010);
    assert.equal(L.vistaPinza(e, 5100, true).prueba.tono, 'espera');
    L.ponerSenal(e, 'pinzaCerrada', false, 5400);
    assert.equal(L.vistaPinza(e, 5500, true).prueba.texto, 'Confirmada en 0,4 s.');
    // confirmarPinza = FALSE: RAPID no espera, la app tampoco
    const g = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico', confirmarPinza: false});
    L.ponerSenal(g, 'pinzaCerrar', false, 0);
    L.empezarPruebaPinza(g, 'cerrar', 1000);
    assert.match(L.vistaPinza(g, 1200, true).prueba.texto, /No espero la confirmación \(confirmarPinza = FALSE\)/);
    // y si ya estaba como se pide, queda confirmada al instante
    const h = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico'});
    L.ponerSenal(h, 'pinzaCerrar', true, 0);
    L.ponerSenal(h, 'pinzaCerrada', true, 0);
    L.empezarPruebaPinza(h, 'cerrar', 1000);
    assert.match(L.vistaPinza(h, 1100, true).prueba.texto, /PinzaCerrada ya estaba así/);
});

test('las ordenes de pinza a mano no cuentan como ordenes de la tanda; las de RAPID, si', () => {
    const e = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico'});
    L.ponerSenal(e, 'pinzaCerrar', false, 0);
    L.empezarPruebaPinza(e, 'cerrar', 1000);
    L.ponerSenal(e, 'pinzaCerrar', true, 1010);
    assert.deepEqual([e.pinza.cerrar, e.pinza.abrir], [0, 0]);
    L.ponerSenal(e, 'pinzaCerrar', false, 3000);       // abrir lo hace RAPID en la tanda: eso si cuenta
    assert.deepEqual([e.pinza.cerrar, e.pinza.abrir], [0, 1]);
    // si la orden a mano no cambia la salida (ya valia eso) no se descuenta nada
    const f = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico'});
    L.ponerSenal(f, 'pinzaCerrar', true, 0);
    L.empezarPruebaPinza(f, 'cerrar', 1000);
    assert.equal(f.pruebaPinza.sinContar, 0);
    L.ponerSenal(f, 'pinzaCerrar', false, 3000);
    assert.equal(f.pinza.abrir, 1);
});

test('con nombres de senal distintos la tarjeta Pinza los usa', () => {
    const e = estado({fase: F.ESPERA_INICIAR, perfil: 'tecnico', senalesPinza: {cerrar: 'GripCierra', abrir: 'GripAbre', confirmacion: 'GripListo'}});
    const p = L.calcularVista(e).pinza;
    assert.deepEqual(p.nombres, {cerrar: 'GripCierra', abrir: 'GripAbre', confirmacion: 'GripListo'});
    L.ponerSenal(e, 'pinzaCerrar', false, 0);
    L.empezarPruebaPinza(e, 'cerrar', 100);
    L.ponerSenal(e, 'pinzaCerrada', false, 200);
    assert.match(L.vistaPinza(e, 4000, true).prueba.texto, /SIN CONFIRMACIÓN: pasaron 3,0 s y GripListo no ha cambiado/);
});

// robtarget de la brida (tool0) con la pinza hacia abajo, como lo da el controlador virtual en el punto de espera
const RT_ABAJO = {x: '599.990248680115', y: '-6.50586187839508', z: '690.360188484192', q1: '8.4839848568663e-05', q2: '6.20855371380458e-06', q3: '1', q4: '4.8297756620741e-06'};

test('el TCP sale de la brida y tcpZ: con la pinza hacia abajo queda tcpZ mas bajo, y inclinada se desplaza por su eje', () => {
    const tcp = L.tcpDeRobtarget(RT_ABAJO, 147);
    assert.ok(Math.abs(tcp.x - 600.0152) < 1e-3 && Math.abs(tcp.y - (-6.5044)) < 1e-3 && Math.abs(tcp.z - 543.3602) < 1e-3);   // lo que da RWS con herrPinza
    assert.equal(tcp.haciaAbajo, true);
    // la herramienta girada 90 grados sobre y: apunta a +x
    const c = Math.SQRT1_2;
    const lado = L.tcpDeRobtarget({x: 500, y: 0, z: 400, q1: c, q2: 0, q3: c, q4: 0}, 100);
    assert.ok(Math.abs(lado.x - 600) < 1e-9 && Math.abs(lado.y) < 1e-9 && Math.abs(lado.z - 400) < 1e-9);
    assert.equal(lado.haciaAbajo, false);
    // sin tcpZ, la brida; datos que faltan o cuaternion nulo, nada
    assert.equal(L.tcpDeRobtarget(RT_ABAJO, 0).z, 690.360188484192);
    assert.equal(L.tcpDeRobtarget(null, 147), null);
    assert.equal(L.tcpDeRobtarget({x: 1, y: 2, z: 3, q1: 0, q2: 0, q3: 0, q4: 0}, 147), null);
    assert.equal(L.tcpDeRobtarget({x: 'a', y: 2, z: 3, q1: 1, q2: 0, q3: 0, q4: 0}, 147), null);
    assert.equal(L.urlRobtarget(), '/rw/motionsystem/mechunits/ROB_1/robtarget?tool=tool0&wobj=wobj0&coordinate=Base');
});

test('tomar la posicion: propone los campos de cada grupo, redondeados a 0,1 mm, y rechaza lo que no cabe en el campo', () => {
    const e = estado({tcpZ: 147});
    const espera = L.propuestaPosicion(e, 'espera', RT_ABAJO);
    assert.equal(espera.ok, true);
    assert.deepEqual(espera.cambios.map((c) => [c.clave, c.ahora]), [['seguroX', 600], ['seguroY', -6.5], ['seguroZ', 543.4]]);
    assert.equal(espera.texto, 'x = 600 · y = -6,5 · z = 543,4 mm');
    assert.equal(espera.aviso, '');
    assert.deepEqual(L.propuestaPosicion(e, 'recogida', RT_ABAJO).cambios.map((c) => c.clave), ['recogidaX', 'recogidaY', 'zCinta']);
    assert.deepEqual(L.propuestaPosicion(e, 'mesa', RT_ABAJO).cambios.map((c) => c.clave), ['mesaX0', 'mesaY0', 'mesaZ']);
    // una mesa a -520 no cabe en el campo (minimo -500): no se escribe nada
    const baja = L.propuestaPosicion(e, 'mesa', Object.assign({}, RT_ABAJO, {z: '-373'}));
    assert.equal(baja.ok, false);
    assert.deepEqual(baja.fuera.map((f) => [f.clave, f.valor, f.min, f.max]), [['mesaZ', -520, -500, 800]]);
    // el tcpZ de la app es el que cuenta (no el de herrPinza en RAPID)
    assert.equal(L.propuestaPosicion(estado({tcpZ: 200}), 'espera', RT_ABAJO).cambios[2].ahora, 490.4);
    assert.equal(L.propuestaPosicion(e, 'espera', null).ok, false);
    assert.equal(L.propuestaPosicion(e, 'nada', RT_ABAJO).ok, false);
    assert.match(L.propuestaPosicion(e, 'espera', {x: 1, y: 2, z: 3, q1: 1, q2: 0, q3: 0, q4: 0}).aviso, /no apunta hacia abajo/);
});

test('Valores de la visita: cinco ajustes (modo Real, 1 caja, 30 mm/s, camara, holgura 10) y nada mas', () => {
    assert.deepEqual(L.VALORES_VISITA.map((v) => [v.clave, v.valor]),
        [['modoSimulacion', false], ['nCajas', 1], ['velocidad', 30], ['recogidaModo', 1], ['holguraSuelta', 10]]);
    const e = estado({modoSimulacion: true, nCajas: 5, velocidad: 100, recogidaModo: 0, holguraSuelta: 0});
    const r = L.cambiosVisita(e);
    assert.deepEqual(r.cambios.map((c) => c.clave), ['modoSimulacion', 'nCajas', 'velocidad', 'recogidaModo', 'holguraSuelta']);
    assert.deepEqual(r.cambios.map((c) => c.textoAhora), ['Real', '1', '30', 'Cámara', '10']);
    assert.deepEqual(r.cambios.map((c) => c.textoAntes), ['Simulación', '5', '100', 'Fija', '0']);
    assert.deepEqual(r.cambios.filter((c) => c.protegido).map((c) => c.clave), ['velocidad']);
    assert.equal(r.iguales, 0);
    // los que ya valen eso no cambian; con todos puestos, nada
    const puestos = estado({modoSimulacion: false, nCajas: 1, velocidad: 30, recogidaModo: 1, holguraSuelta: 10});
    assert.deepEqual(L.cambiosVisita(puestos), {cambios: [], iguales: 5});
    // no menciona el agarre, la zona de la mesa ni nada mas
    assert.equal(r.cambios.some((c) => /agarre|mesa|zCinta|tcp/i.test(c.clave)), false);
});

test('el CSV del primer contacto sin camara se lee entero y, sobre lo que dejo la app el 21-dic, solo cambia lo que dice la guia', () => {
    const texto = require('node:fs').readFileSync(path.join(__dirname, '..', '..', 'flexpendant', 'CajaPinza', 'datos', 'parametros', 'primer_contacto_posiciones_fijas.csv'), 'utf8');
    // lo que la app guardo en el laboratorio el 21-dic (PM_2026_12_21.csv): camara, recogida (950, 300), zCinta 100, cuerda, caja 375 x 240 x 130
    const del21 = Object.assign(L.estadoInicial(), {recogidaModo: 1, recogidaX: 950, recogidaY: 300, zCinta: 100, agarreModo: 2, agarreHundimiento: 20,
        confirmarPinza: true, seguroX: 750, seguroY: 200, seguroZ: 300, mesaX0: -155, mesaY0: 330, mesaLargo: 700, mesaAncho: 700, mesaZ: 0,
        cajaLargo: 375, cajaAncho: 240, cajaAlto: 130});
    const r = L.desdeCsv(texto, del21);
    assert.deepEqual(r.ignorados, []);                       // ninguna linea desconocida, fuera de margen o no numerica
    assert.equal(r.reconocidos, 13);
    const ahora = Object.fromEntries(r.cambios.map((c) => [c.clave, c.ahora]));
    assert.deepEqual([ahora.recogidaModo, ahora.recogidaX, ahora.recogidaY], [0, 858, 242]);   // Fija, en el centro de la zona de recogida antigua
    assert.equal(ahora.confirmarPinza, false);                         // no hay sensor de pinza cerrada
    assert.deepEqual([ahora.tAgarre, ahora.tSuelta, ahora.holguraSuelta, ahora.velocidad], [1.5, 1.5, 10, 30]);
    assert.equal(ahora.alcanceMax, 1300);                              // editable desde la app: el limite lo pone ABB
    assert.deepEqual([ahora.mesaX0, ahora.mesaY0, ahora.mesaLargo, ahora.mesaAncho], [-152.5, 357.5, 460, 330]);
    // no toca las alturas (se miden), ni la pinza, ni la caja, ni el punto de espera, ni el hueco y la junta de la mesa
    for (const c of ['zCinta', 'mesaZ', 'tcpZ', 'agarreModo', 'agarreHundimiento', 'cajaLargo', 'cajaAncho', 'cajaAlto', 'seguroX', 'seguroY', 'seguroZ',
        'mesaHueco', 'mesaJunta']) {
        assert.equal(c in ahora, false, c);
    }
    // con esa zona la estimacion de la app dice que cabe una caja: si no, diria «Caben 0 cajas» y asustaria aunque el PC la coloque bien
    // (la app cuenta el hueco de las mordazas por los cuatro lados: 375 + 80 = 455 de largo; el PC, la junta en X: 375 + 30 = 405)
    const e = Object.assign({}, del21, ahora);
    assert.equal(L.estimarMesa(L.mesaDeEstado(e), L.cajaDeReferencia(e), L.limitesDeEstado(e)).capacidad, 1);
});

// ---------------------------------------------------------------- Ir a punto y ultimos ajustes
test('Ir a punto: un campo vacio se queda como esta, uno con numero vale (coma o punto) y el resto se rechaza', () => {
    assert.deepEqual(L.leerCoordenada(''), {ok: true, vacio: true});
    assert.deepEqual(L.leerCoordenada('   '), {ok: true, vacio: true});
    assert.deepEqual(L.leerCoordenada('858'), {ok: true, vacio: false, valor: 858});
    assert.equal(L.leerCoordenada('-6,5').valor, -6.5);
    assert.equal(L.leerCoordenada('242.04').valor, 242);
    for (const malo of ['abc', '-', '1,2,3', '12 mm']) { assert.equal(L.leerCoordenada(malo).ok, false, malo); }
    assert.match(L.leerCoordenada('3000.5').motivo, /margen/);
    assert.equal(L.leerCoordenada('3000').ok, true);
});

test('Ir a punto: solo vale con RAPID en marcha y esperando INICIAR TANDA, con el modulo nuevo y sin otra orden en curso', () => {
    const listo = Object.assign(L.estadoInicial(), {rws: true, ejecucion: 'running', fase: F.ESPERA_INICIAR});
    assert.deepEqual(L.puedeIrAPunto(listo), {ok: true, motivo: ''});
    assert.match(L.puedeIrAPunto(Object.assign({}, listo, {rws: false})).motivo, /Sin conexión/);
    assert.match(L.puedeIrAPunto(Object.assign({}, listo, {ejecucion: 'stopped'})).motivo, /RAPID está parado: pulsa Play/);
    assert.match(L.puedeIrAPunto(Object.assign({}, listo, {fase: F.PARADO})).motivo, /todavía no espera INICIAR TANDA/);
    assert.match(L.puedeIrAPunto(Object.assign({}, listo, {fase: F.ESPERA_CAJA})).motivo, /Solo se puede antes de INICIAR TANDA/);
    for (const orden of [L.IR_ORDEN.PEDIDA, L.IR_ORDEN.MOVIENDO]) {
        assert.match(L.puedeIrAPunto(Object.assign({}, listo, {irOrden: orden})).motivo, /se está moviendo a un punto/, String(orden));
    }
    for (const orden of [L.IR_ORDEN.NADA, L.IR_ORDEN.LLEGADO, L.IR_ORDEN.FALLO]) {
        assert.equal(L.puedeIrAPunto(Object.assign({}, listo, {irOrden: orden})).ok, true, String(orden));
    }
    const viejo = L.puedeIrAPunto(Object.assign({}, listo, {faltan: ['irOrden', 'irX', 'mesaZ']}));
    assert.equal(viejo.ok, false);
    assert.match(viejo.motivo, /MOD_CajaPinza del controlador es el antiguo.*faltan irOrden, irX\)/);
});

test('Ir a punto: el plan rellena con la posicion de ahora lo que se deja vacio y lo dice al confirmar', () => {
    const e = Object.assign(L.estadoInicial(), {velocidad: 30});
    const ahora = {x: 600, y: -6.5, z: 543.4};
    const p = L.planIrAPunto({x: '858', y: '242', z: ''}, ahora, e);
    assert.equal(p.ok, true);
    assert.deepEqual(p.destino, {x: 858, y: 242, z: 543.4});
    assert.deepEqual(p.mantiene, {x: false, y: false, z: true});
    assert.equal(p.modo, 0);
    assert.equal(p.velocidad, 30);
    assert.ok(Math.abs(p.distancia - Math.hypot(258, 248.5)) < 0.01);
    assert.match(p.lineas[0], /X = 858 mm, Y = 242 mm, Z = 543,4 mm \(como está\), en el sistema Base/);
    assert.match(p.lineas[1], /Ahora están en X = 600, Y = -6,5, Z = 543,4 mm \(a 358,\d mm\)/);
    assert.match(p.lineas[2], /en línea recta a 30 mm\/s y no cambia la orientación.*¿Mover el robot\?/);
    // por articulaciones, y la velocidad se acota a lo que admite RAPID (5 a 250 mm/s)
    const q = L.planIrAPunto({x: '', y: '', z: '300'}, ahora, Object.assign({}, e, {irModo: 1, velocidad: 1000}));
    assert.deepEqual([q.modo, q.velocidad, q.destino.x, q.destino.z], [1, 250, 600, 300]);
    assert.match(q.lineas[2], /por articulaciones a 250 mm\/s/);
    assert.equal(L.planIrAPunto({x: '1', y: '1', z: '1'}, null, Object.assign({}, e, {velocidad: 2})).velocidad, 5);
});

test('Ir a punto: sin coordenadas, con un numero mal escrito, sin saber donde esta el robot o ya en el punto no hay plan', () => {
    const e = L.estadoInicial();
    const ahora = {x: 600, y: -6.5, z: 543.4};
    assert.match(L.planIrAPunto({x: '', y: '', z: ''}, ahora, e).motivo, /Escribe al menos una coordenada/);
    assert.match(L.planIrAPunto({x: '12 mm', y: '', z: ''}, ahora, e).motivo, /^La X no es un número/);
    assert.match(L.planIrAPunto({x: '', y: '9999', z: ''}, ahora, e).motivo, /^La Y se sale del margen/);
    assert.match(L.planIrAPunto({x: '700', y: '', z: ''}, null, e).motivo, /No sé dónde está el robot/);
    assert.equal(L.planIrAPunto({x: '700', y: '10', z: '300'}, null, e).ok, true);      // con las tres no hace falta saberlo
    assert.match(L.planIrAPunto({x: '600', y: '-6.5', z: ''}, ahora, e).motivo, /ya está en ese punto/);
});

test('Ir a punto: la vista dice como va la orden y INICIAR TANDA no vale mientras el robot se mueve', () => {
    const listo = Object.assign(L.estadoInicial(), {rws: true, ejecucion: 'running', fase: F.ESPERA_INICIAR, usarHmi: true, pcConectado: true});
    assert.equal(L.vistaIrAPunto(listo).texto, '');
    assert.deepEqual(L.vistaIrAPunto(Object.assign({}, listo, {irOrden: 2})).texto, 'Moviendo el robot…');
    assert.equal(L.vistaIrAPunto(Object.assign({}, listo, {irOrden: 2})).moviendo, true);
    assert.deepEqual(L.vistaIrAPunto(Object.assign({}, listo, {irOrden: 3})), Object.assign(L.vistaIrAPunto(listo), {texto: 'Ha llegado al punto.', nivel: 'ok'}));
    const fallo = L.vistaIrAPunto(Object.assign({}, listo, {irOrden: 4, irMensaje: 'Error 50050 al mover'}));
    assert.deepEqual([fallo.texto, fallo.nivel], ['Error 50050 al mover', 'error']);
    assert.equal(L.vistaIrAPunto(Object.assign({}, listo, {irModo: 1})).recta, false);
    const parada = L.calcularVista(listo);
    assert.equal(parada.botones.iniciar.habilitado, true);
    const moviendo = L.calcularVista(Object.assign({}, listo, {irOrden: 2}));
    assert.equal(moviendo.botones.iniciar.habilitado, false);
    assert.match(moviendo.botones.iniciar.motivo, /se está moviendo a un punto/);
});

test('las PERS de Ir a punto estan en RAPID y la app solo suscribe a las que lee', () => {
    const fs = require('node:fs');
    const mod = fs.readFileSync(path.join(__dirname, '..', '..', 'rapid', 'MOD_CajaPinza.mod'), 'utf8');
    for (const [nombre, tipo] of [['irX', 'num'], ['irY', 'num'], ['irZ', 'num'], ['irModo', 'num'], ['irOrden', 'num'], ['irMensaje', 'string']]) {
        assert.match(mod, new RegExp('\\n    PERS ' + tipo + ' ' + nombre + ' :='), nombre);
        assert.equal(L.VARIABLES[nombre].tipo, tipo, nombre);
    }
    assert.deepEqual(['irX', 'irY', 'irZ', 'irModo'].map((n) => L.VARIABLES[n].lee), [false, false, false, false]);
    assert.equal(L.VARIABLES.irOrden.lee, undefined);            // esta si se lee: es la contestacion de RAPID
    assert.match(mod, /PROC IrAPunto\(\)/);
    assert.match(mod, /WaitUntil hmiIniciar OR \(irOrden = 1\)/);
    assert.equal(L.AJUSTES.some((a) => /^ir[A-Z]/.test(a.clave)), false);   // lo de Ir a punto no entra en los CSV de ajustes
});

test('ultimos_ajustes.csv: los ajustes de ahora con comentarios delante que la app ignora al cargarlo', () => {
    const e = Object.assign(L.estadoInicial(), {tAgarre: 1.5, recogidaX: 858, confirmarPinza: false});
    const texto = L.textoUltimosAjustes(e, '2026-12-22 16:00:00');
    assert.match(texto, /^# Ultimos ajustes de la app Celda de cajas, escritos solos al cambiar un ajuste \(2026-12-22 16:00:00\)\.\r\n/);
    assert.match(texto, /# Senales de la pinza en la app.*cerrar = PinzaCerrar, abrir = , confirmacion = PinzaCerrada\r\n/);
    const r = L.desdeCsv(texto, L.estadoInicial());
    assert.deepEqual(r.ignorados, []);
    assert.equal(r.reconocidos, L.AJUSTES.length);
    const ahora = Object.fromEntries(r.cambios.map((c) => [c.clave, c.ahora]));
    assert.deepEqual([ahora.tAgarre, ahora.recogidaX, ahora.confirmarPinza], [1.5, 858, false]);
});

// ---------------------------------------------------------------- Usar la posicion del robot en un solo campo
test('Usar la posicion del robot en un campo: cada ajuste toma su eje del TCP y no se toca ningun otro', () => {
    const e = L.estadoInicial();
    const rt = {x: '599.990248680115', y: '-6.50586187839508', z: '690.360188484192', q1: '8.4839848568663e-05', q2: '6.20855371380458e-06', q3: '1', q4: '4.8297756620741e-06'};
    const esperado = {recogidaX: 600, recogidaY: -6.5, zCinta: 543.4, mesaX0: 600, mesaY0: -6.5, mesaZ: 543.4, seguroX: 600, seguroY: -6.5, seguroZ: 543.4};
    assert.deepEqual(Object.keys(L.TOMAR_CAMPO).sort(), Object.keys(esperado).sort());
    for (const clave of Object.keys(esperado)) {
        const r = L.propuestaCampo(e, clave, rt);
        assert.equal(r.ok, true, clave);
        assert.deepEqual(r.cambios.map((c) => c.clave), [clave], clave);                  // un solo campo
        assert.equal(r.cambios[0].ahora, esperado[clave], clave);
        assert.match(r.destino, /^el ajuste «.+»$/, clave);
    }
    // lo que no se mide con la pinza, no
    assert.deepEqual([L.propuestaCampo(e, 'velocidad', rt).ok, L.propuestaCampo(e, 'tcpZ', rt).ok], [false, false]);
    // fuera del margen del campo no se escribe, y sin lectura tampoco
    const muyAlto = L.propuestaCampo(e, 'zCinta', Object.assign({}, rt, {z: '5000'}));
    assert.deepEqual([muyAlto.ok, muyAlto.cambios.length, muyAlto.fuera.map((f) => f.clave)], [false, 0, ['zCinta']]);
    assert.match(L.propuestaCampo(e, 'zCinta', null).motivo, /no ha dado la posición/);
    // los tres botones de grupo siguen tomando los mismos ejes que los de cada campo
    for (const g of Object.values(L.TOMAR_POSICION)) {
        for (const c of g.campos) { assert.equal(L.TOMAR_CAMPO[c.clave], c.eje, c.clave); }
    }
});

test('el signo del largo y del ancho dice hacia donde sigue la mesa desde la esquina, y se conserva al escribir un numero', () => {
    const e = estado({mesaX0: -100, mesaY0: -400, mesaLargo: -500, mesaAncho: 300, mesaGiro: 0});
    const m = L.mesaDeEstado(e);
    assert.deepEqual([m.x0, m.y0, m.largo, m.ancho], [-600, -400, 500, 300]);
    assert.equal(L.valorConSentido('mesaLargo', '700', -500), -700);
    assert.equal(L.valorConSentido('mesaLargo', '+700', -500), 700);
    assert.equal(L.valorConSentido('mesaAncho', '-9999', 300), -4000);
    assert.equal(L.valorConSentido('mesaX0', '700', -500), 700);
    const csv = L.desdeCsv('parametro;valor\r\nmesaLargo;-1500\r\n', estado({}));
    assert.deepEqual(csv.cambios.map((c) => [c.clave, c.ahora]), [['mesaLargo', -1500]]);
});

test('hasta llenar (por defecto): no dice cuantas cajas caben ni bloquea INICIAR', () => {
    assert.equal(L.estadoInicial().modoTanda, 1);
    const v = L.calcularVista(estado({modoTanda: 1, fase: F.ESPERA_INICIAR, cajasVariables: false, egmMaxPos: 1000, nCajas: 50}));
    assert.equal(v.botones.iniciar.habilitado, true);
    assert.equal(v.ajustes.nCajas.nota, '');
    assert.equal(v.caja.texto, 'Hasta que no entren más');
    assert.doesNotMatch(v.mesa.resumen, /Caben/);
    assert.equal(v.mesa.huecos.length, 0);                  // nada dibujado de antemano
    assert.match(v.resumenTanda, /^Hasta que no entren más/);
});

test('hasta llenar: el dibujo son las cajas que hay de verdad en la mesa, cada una con su medida', () => {
    const v = L.calcularVista(estado({modoTanda: 1, fase: F.MESA_LLENA, cajaNum: 2, cajasPuestas: 2, ocupacion: 41.6,
        puestaX: [-600, -300], puestaY: [500, 500], puestaLargo: [200, 300], puestaAncho: [100, 150], puestaGiro: [0, 90]}));
    assert.equal(v.banner.titulo, 'No entran más cajas');
    assert.equal(v.mesa.huecos.length, 2);
    const [a, b] = v.mesa.geometria.huecos;
    assert.ok(a.w > a.h && b.h > b.w, 'la segunda va girada 90 grados');
    assert.match(v.mesa.resumen, /^2 cajas en la mesa \(42 % ocupada\)/);
});

test('cajas a mano: RAPID espera la siguiente y solo entonces vale PONER CAJA; van por la cinta, y con boton de posicion si se pide', () => {
    const v = L.calcularVista(estado({cajasAMano: true, fase: F.ESPERA_MANO}));
    assert.equal(v.mano.visible, true);
    assert.equal(v.mano.puede, true);
    assert.equal(v.banner.titulo, 'Pon la siguiente caja');
    assert.deepEqual(v.pasos.map((p) => p.id).filter((id) => id === 'cinta' || id === 'posicion' || id === 'mano'), ['mano', 'cinta', 'posicion']);
    const espera = L.calcularVista(estado({cajasAMano: true, fase: F.ESPERA_CAJA, confirmar: true}));
    assert.equal(espera.botones.cajaEnPosicion.habilitado, true);
    assert.match(espera.banner.detalle, /sensor ya ha visto/);
    assert.equal(v.botones.abortar.habilitado, true);
    assert.equal(L.calcularVista(estado({cajasAMano: true, fase: F.ESPERA_INICIAR})).mano.puede, false);
    assert.equal(L.calcularVista(estado({cajasAMano: true, modoSimulacion: false, fase: F.ESPERA_MANO})).mano.visible, false);
});

test('en simulacion se puede cambiar quien pone las cajas y cuantas son durante la tanda; en real no', () => {
    const marcha = L.calcularVista(estado({fase: F.EGM_ABIERTO, cajaNum: 1}));
    assert.equal(marcha.ajustes.editable, false);
    assert.equal(marcha.ajustes.tanda.editable, true);
    assert.equal(L.calcularVista(estado({fase: F.EGM_ABIERTO, modoSimulacion: false})).ajustes.tanda.editable, false);
    assert.equal(L.calcularVista(estado({fase: F.ERROR})).ajustes.tanda.editable, false);
    const amano = L.calcularVista(estado({cajasAMano: true, modoTanda: 0, nCajas: 3, fase: F.ESPERA_MANO, cajaNum: 1}));
    assert.equal(amano.ajustes.tanda.llenar, false);       // tambien a mano se puede decir cuantas
    assert.equal(amano.ajustes.nCajas.valor, 3);
    assert.match(amano.resumenTanda, /^3 cajas, puestas a mano/);
});

test('las PERS del modo de tanda y de las cajas a mano estan en RAPID con su tipo', () => {
    const fs = require('node:fs');
    const mod = fs.readFileSync(path.join(__dirname, '..', '..', 'rapid', 'MOD_CajaPinza.mod'), 'utf8');
    for (const nombre of ['modoTanda', 'cajasAMano', 'manoLargo', 'manoAncho', 'manoAlto', 'manoGiro', 'manoX', 'hmiManoOrden', 'cajasPuestas', 'ocupacionMesa']) {
        const tipo = L.VARIABLES[nombre].tipo;
        assert.match(mod, new RegExp('\\n    PERS ' + tipo + ' ' + nombre + ' :='), nombre);
    }
    for (const nombre of ['puestaX', 'puestaY', 'puestaLargo', 'puestaAncho', 'puestaGiro']) {
        assert.match(mod, new RegExp('\\n    PERS num ' + nombre + '\\{100\\} :='), nombre);
    }
    assert.match(mod, new RegExp('CONST num FASE_ESPERA_MANO := ' + L.FASES.ESPERA_MANO + ';'));
});

test('hasta llenar: la caja que lleva se ve en azul donde la va a dejar, y pasa a dejada cuando llega', () => {
    const base = {modoTanda: 1, cajasPuestas: 1, puestaX: [-800, -550], puestaY: [260, 260], puestaLargo: [200, 200],
        puestaAncho: [150, 150], puestaAlto: [100, -120], puestaGiro: [0, 0]};
    const estados = (fase, mas) => L.calcularVista(estado(Object.assign({}, base, {fase: fase}, mas))).mesa.huecos.map((h) => h.estado);
    for (const modo of [true, false]) {       // en simulacion y en real
        assert.deepEqual(estados(F.EGM_ABIERTO, {modoSimulacion: modo}), ['hecha', 'actual']);
        assert.deepEqual(estados(F.AGARRADA, {modoSimulacion: modo}), ['hecha', 'actual']);
        assert.deepEqual(estados(F.MIDIENDO, {modoSimulacion: modo}), ['hecha']);      // aun no se sabe donde ira
    }
    assert.deepEqual(estados(F.AGARRADA, {puestaAlto: [100, 120]}), ['hecha']);          // lo de una tanda anterior no se pinta
    assert.deepEqual(estados(F.VUELTA, {cajasPuestas: 2, puestaAlto: [100, 120]}), ['hecha', 'hecha']);
});
