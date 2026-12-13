"""La ventana del asistente de calibracion (calibracion.app_camara) con una camara falsa: guia los pasos, ajusta la deteccion del color, mide
la caja de prueba y deja el camara.json (y la configuracion de la celda con «Guardar todo»). Necesita pantalla (en WSL, WSLg); sin ella se salta."""
import time
import tkinter as tk
from pathlib import Path

import numpy as np
import pytest

from vision.camara import ModeloCamara
from vision.proveedores import Fotograma

from test_asistente_calibracion import foto_del_tablero_en_la_cinta, fotos_tablero


def _hay_pantalla() -> bool:
    try:
        raiz = tk.Tk()
        raiz.destroy()
        return True
    except tk.TclError:
        return False


pytestmark = pytest.mark.skipif(not _hay_pantalla(), reason="no hay pantalla (Tk no puede abrir una ventana)")


class CamaraFalsa:
    """Da el fotograma que se le ponga con `poner(...)`; hace de cámara de verdad: siguiente() siempre contesta."""

    def __init__(self, bgr):
        self.bgr = bgr
        self.cerrada = False

    def poner(self, bgr):
        self.bgr = bgr

    def siguiente(self):
        time.sleep(0.005)
        return Fotograma(self.bgr, None, "falsa")

    def cerrar(self):
        self.cerrada = True


@pytest.fixture(scope="module")
def fotos():
    return fotos_tablero(12)


@pytest.fixture(autouse=True)
def aislar_lo_que_recuerda(tmp_path, monkeypatch):
    """La ventana recuerda su sesion y escribe en celda/: en las pruebas, siempre en una carpeta temporal (nunca la sesion ni la configuracion reales)."""
    import calibracion.laboratorio as lab
    monkeypatch.setattr(lab, "RUTA_SESION", tmp_path / "sesion" / "app_camara_sesion.json")
    monkeypatch.setattr(lab, "RUTA_CAMARA_LAB", tmp_path / "celda_lab" / "camara_lab.json")
    monkeypatch.setattr(lab, "RUTA_CONFIG_LAB", tmp_path / "celda_lab" / "config_celda_lab.json")


@pytest.fixture
def app(tmp_path, fotos):
    from calibracion.app_camara import App
    camara = CamaraFalsa(fotos[0])
    a = App(camara, indice=0, tam=None, salida=str(tmp_path / "camara_webcam.json"))
    a.camara_falsa = camara
    yield a
    try:
        if a.winfo_exists():
            a.cerrar()
    except tk.TclError:                                                        # el test ya la cerro
        pass


def bombear(app, hasta, limite_s=20.0):
    """Hace girar la ventana (sus after y su cola de trabajos) hasta que se cumpla la condicion."""
    fin = time.monotonic() + limite_s
    while time.monotonic() < fin:
        app.update()
        if hasta():
            return True
        time.sleep(0.01)
    return False


def esperar_trabajos(app):
    assert bombear(app, lambda: app._pendientes == 0 and not app._guardando), "los trabajos de la ventana no han terminado"


def test_la_ventana_arranca_con_la_camara_y_pinta_la_imagen(app):
    assert bombear(app, lambda: app._foto_tk is not None)
    assert app.canvas.find_all()                                              # hay imagen en el lienzo
    assert "imagen de 1280x960" in app.l_resolucion.cget("text")
    assert [app.nb.tab(i, "text") for i in range(5)] == ["1  Tablero", "2  Cámara", "3  Posición", "4  Detección", "5  Probar y guardar"]


def test_el_tablero_se_cambia_y_avisa_si_el_origen_seria_ambiguo(app):
    app.v_columnas.set(9)
    app.v_filas.set(7)
    app._aplicar_tablero()
    assert "ambiguo" in app.l_aviso_tablero.cget("text")
    app.v_filas.set(6)
    app.v_cuadro.set("24,5")                                                  # con coma decimal tambien
    assert app._aplicar_tablero() and app.asistente.tablero.cuadro_mm == 24.5 and app.l_aviso_tablero.cget("text") == ""
    app.v_cuadro.set("grande")
    assert app._aplicar_tablero() is False and "no válido" in app._mensaje.get().lower()
    app.v_cuadro.set("25")
    app._aplicar_tablero()


def test_se_ve_el_tablero_en_vivo_y_se_guardan_las_fotos_con_espacio(app, fotos):
    app.nb.select(1)
    assert bombear(app, lambda: app._esq_vivas is not None)                   # lo detecta en vivo (la foto 0 lo tiene)
    guardadas = 0
    for f in fotos[:9]:
        app.camara_falsa.poner(f)
        time.sleep(0.05)
        app._esq_vivas = None
        app._guardar_foto()
        esperar_trabajos(app)
        guardadas = app.asistente.n_fotos
    assert guardadas == 9
    assert "Fotos: 9 de 15" in app.l_fotos.cget("text")
    app.camara_falsa.poner(fotos[8])                                          # una foto casi igual a la ultima: se rechaza y lo dice
    time.sleep(0.05)
    app._guardar_foto()
    esperar_trabajos(app)
    assert app.asistente.n_fotos == 9 and "casi igual" in app._mensaje.get()


def test_el_asistente_entero_deja_un_camara_json_que_mide(app, fotos, tmp_path):
    app.nb.select(1)
    for f in fotos:
        app.camara_falsa.poner(f)
        time.sleep(0.05)
        app._guardar_foto()
        esperar_trabajos(app)
    assert app.asistente.n_fotos >= 10
    app._calcular_intrinsecos()
    esperar_trabajos(app)
    assert app.asistente.K is not None and "píxeles" in app.l_resultado_int.cget("text") and "muy bien" in app.l_resultado_int.cget("text")

    app.nb.select(2)
    app.camara_falsa.poner(foto_del_tablero_en_la_cinta((700.0, 0.0), 0.0))     # el tablero tendido en la cinta, con su centro en la recogida
    time.sleep(0.05)
    app._calcular_posicion()                                                   # "en casa" por defecto: centro (700, 0), giro 0, z 220
    esperar_trabajos(app)
    texto = app.t_resultado_pos.get("1.0", "end")
    assert "Cámara en la base" in texto and "VALIDACIÓN" in texto and ("OBJETIVO" in texto or "ACEPTABLE" in texto)

    app.nb.select(4)
    from vision.escena import CajaSintetica, escena
    from test_asistente_calibracion import camara_de_la_celda
    app.camara_falsa.poner(escena(camara_de_la_celda(), [CajaSintetica(200.0, 140.0, 120.0, 20.0, (730.0, 30.0))], z_plano=220.0))
    assert bombear(app, lambda: bool(app._dets))                                # la caja que ve con la calibracion recien hecha
    assert app._dets[0].centro == pytest.approx((730.0, 30.0), abs=8.0)
    # pinchar en la imagen da las coordenadas en el robot de ese punto: el centro de la imagen es (casi) la recogida
    class Pinchazo:
        pass
    ev = Pinchazo()
    ev.x, ev.y = round(1280 / 2 * app._escala), round(960 / 2 * app._escala)
    app._pinchar(ev)
    assert "x = 7" in app.l_pinchado.cget("text") or "x = 6" in app.l_pinchado.cget("text")

    app._guardar()
    ruta = Path(app.v_salida.get())
    assert ruta.is_file() and "Guardada en" in app.l_uso.cget("text")
    m = ModeloCamara.cargar(ruta)
    assert m.tam == (1280, 960) and m.info["criterio"] in ("objetivo", "aceptable") and m.info["intrinsecos"] == "fotos"


def test_posicion_con_el_robot_lee_las_esquinas_tocadas_y_avisa_de_lineas_mal_escritas(app):
    from calibracion.app_camara import parsear_toques
    toques, valida = parsear_toques("0,0:700,-100\n8,0:700,100\n# comentario\n\n0,5:550,-100\nv 8,5:550,100\n")
    assert [(t.columna, t.fila, t.x, t.y) for t in toques] == [(0, 0, 700.0, -100.0), (8, 0, 700.0, 100.0), (0, 5, 550.0, -100.0)]
    assert [(t.columna, t.fila) for t in valida] == [(8, 5)]
    with pytest.raises(ValueError, match="línea 2"):
        parsear_toques("0,0:700,-100\nesto no es un punto")
    assert bombear(app, lambda: app.captura.ultimo() is not None)
    app.nb.select(2)
    app.v_modo.set("robot")
    app.t_toques.delete("1.0", "end")
    app.t_toques.insert("1.0", "basura")
    app._calcular_posicion()
    assert "línea 1" in app._mensaje.get()


def test_los_errores_se_dicen_y_no_rompen_nada(app):
    assert bombear(app, lambda: app.captura.ultimo() is not None)
    app.nb.select(2)
    app.asistente.K = None
    app._calcular_posicion()
    esperar_trabajos(app)
    assert "primero los intrínsecos" in app._mensaje.get()
    app.nb.select(4)
    app._guardar()
    assert "todavía no hay calibración" in app._mensaje.get()
    app.v_fov.set("5")
    app._usar_fov()
    assert "entre 20 y 140" in app._mensaje.get()
    app.v_fov.set("62")
    assert bombear(app, lambda: app.captura.ultimo() is not None)
    app._usar_fov()
    assert app.asistente.origen_intrinsecos.startswith("campo de visión") and "campo de visión" in app.l_resultado_int.cget("text")


def test_cerrar_para_la_camara_y_destruye_la_ventana(app):
    camara = app.camara_falsa
    app.cerrar()
    assert camara.cerrada is True and app.captura is None
    with pytest.raises(tk.TclError):                                           # la ventana ya no existe
        app.winfo_exists()


def test_una_camara_que_no_abre_lo_dice_y_la_ventana_sigue(tmp_path, monkeypatch):
    import calibracion.app_camara as A
    def no_abre(indice, tam, api=None, url=None):
        raise ValueError(f"no puedo abrir la cámara {indice}")
    monkeypatch.setattr(A, "abrir_camara_usb", no_abre)
    a = A.App(None, indice=3, tam=None, salida=str(tmp_path / "c.json"))
    try:
        a.update()
        assert a.captura is None and "no puedo abrir la cámara 3" in a._mensaje.get() and "Prueba otro índice" in a._mensaje.get()
    finally:
        a.cerrar()


def test_la_captura_avisa_si_la_camara_falla():
    from calibracion.app_camara import Captura

    class Rota:
        def siguiente(self):
            raise RuntimeError("se ha desconectado")
    c = Captura(Rota())
    fin = time.monotonic() + 3.0
    while c.error is None and time.monotonic() < fin:
        time.sleep(0.01)
    assert c.error == "se ha desconectado" and c.ultimo() is None
    c.cerrar()


def test_los_intrinsecos_se_cargan_de_un_camara_json_desde_la_ventana(app, tmp_path):
    from vision.escena import camara_cenital
    ruta = tmp_path / "vieja.json"
    camara_cenital(tam=(1280, 960), altura_mm=650.0, fov_horizontal_deg=62.0).guardar(ruta)
    app._cargar_intrinsecos(str(ruta))
    assert app.asistente.K is not None and "de vieja.json" in app.l_resultado_int.cget("text")
    app._cargar_intrinsecos(str(tmp_path / "no_existe.json"))
    assert "no puedo leer" in app._mensaje.get()


def test_se_abre_la_camara_del_movil_por_url_desde_la_ventana(app, monkeypatch):
    import calibracion.app_camara as A
    pedidas = []

    def abre(indice, tam, api=None, url=None):
        pedidas.append((indice, url))
        if url and "malo" in url:
            raise ValueError("no puedo abrir la URL " + url + ": ¿el móvil y el PC están en la misma Wi-Fi?")
        return CamaraFalsa(app.camara_falsa.bgr)
    monkeypatch.setattr(A, "abrir_camara_usb", abre)
    app.v_url.set("http://192.168.1.50:8080/video")
    app._abrir(None, 0, app.v_url.get().strip())
    assert pedidas[-1] == (0, "http://192.168.1.50:8080/video") and "del móvil" in app._mensaje.get() and app.captura is not None
    app._abrir(None, 1, "")
    assert pedidas[-1] == (1, None) and "Cámara 1 abierta" in app._mensaje.get()          # el botón Abrir vuelve a la cámara por número
    app._abrir(None, 0, "http://malo/video")
    assert "misma Wi-Fi" in app._mensaje.get() and "Prueba otro índice" not in app._mensaje.get() and app.captura is None


# ---------------------------------------------------------------- lo que recuerda, la deteccion en vivo y «Guardar todo»
def pinchazo(x, y):
    from types import SimpleNamespace
    return SimpleNamespace(x=x, y=y)


def calibracion_ya_guardada(tmp_path, **sesion):
    """Una calibracion ya guardada (la camara de la celda) y la sesion que apunta a ella: la ventana la recupera al abrirse."""
    import calibracion.laboratorio as lab
    from test_asistente_calibracion import camara_de_la_celda
    ruta = tmp_path / "previa" / "camara_lab.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    camara_de_la_celda().guardar(ruta)
    lab.Sesion(ultima_salida=str(ruta), **sesion).guardar()
    return ruta


def escena_con_caja(centro=(730.0, 30.0)):
    """Lo que ve la camara de la celda con una caja de 200 x 140 x 120 mm girada 20° sobre la superficie (z = 220)."""
    from test_asistente_calibracion import camara_de_la_celda
    from vision.escena import CajaSintetica, escena
    return escena(camara_de_la_celda(), [CajaSintetica(200.0, 140.0, 120.0, 20.0, centro)], z_plano=220.0)


def lectura_completa(a):
    import calibracion.laboratorio as lab
    lectura = a.medidor.lectura()
    return lectura is not None and lectura.n >= lab.N_MEDIANA


def test_recuerda_camara_resolucion_y_medidas_de_la_ultima_vez_y_lo_que_se_pide_al_abrir_manda(tmp_path, fotos):
    import calibracion.laboratorio as lab
    from calibracion.app_camara import App
    s = lab.Sesion(indice=2, tam=(1024, 768), columnas=7, filas=4, cuadro_mm=30.0, alto_caja=95.0, largo_caja=210.0, ancho_caja=130.0)
    s.poner_color("negro")
    s.guardar()
    a = App(CamaraFalsa(fotos[0]))
    try:
        assert (a.v_indice.get(), a.v_tam.get()) == (2, "1024x768")
        t = a.asistente.tablero
        assert (t.columnas, t.filas, t.cuadro_mm) == (7, 4, 30.0)
        assert a.v_color.get() == "negro" and a.v_alto.get() == "95" and a.v_largo_real.get() == "210" and a.v_ancho_real.get() == "130"
        a.v_largo_real.set("250")
        a.v_hsv[(0, 0)].set(3)                                                  # un rango a mano: ya no es el del negro
    finally:
        a.cerrar()
    despues = lab.Sesion.cargar()                                               # se guardo al cerrar
    assert despues.largo_caja == 250.0 and despues.hsv_bajo[0] == 3 and despues.color == "otro" and despues.indice == 2
    b = App(CamaraFalsa(fotos[0]), indice=1, tam=(640, 480), cuadro_mm=22.5)    # lo que se pide al abrir manda sobre lo recordado
    try:
        assert (b.v_indice.get(), b.v_tam.get(), b.asistente.tablero.cuadro_mm) == (1, "640x480", 22.5)
        assert b.v_largo_real.get() == "250"                                    # y lo demas se sigue recordando
    finally:
        b.cerrar()


def test_la_resolucion_se_elige_en_la_ventana_y_si_la_camara_da_otra_lo_dice(app, monkeypatch):
    import calibracion.app_camara as A
    pedidas = []

    def abre(indice, tam, api=None, url=None):
        pedidas.append((indice, tam, url))
        return CamaraFalsa(app.camara_falsa.bgr)                                # da 1280x960 pidan lo que pidan
    monkeypatch.setattr(A, "abrir_camara_usb", abre)
    app.v_indice.set(1)
    app.v_tam.set("640x480")
    app._abrir_desde_la_ventana()
    assert pedidas[-1] == (1, (640, 480), None)
    assert "Cámara 1 abierta a 640x480" in app._mensaje.get() and app.sesion.tam == (640, 480) and app.sesion.indice == 1
    assert bombear(app, lambda: "Has pedido 640x480 y la cámara da 1280x960" in app._mensaje.get())
    assert "pedida 640x480" in app.l_resolucion.cget("text")
    app.v_tam.set("1920x1080")                                                  # el móvil decide su resolución: no se compara ni se recuerda
    app._abrir(None, 1, "http://192.168.1.50:8080/video")
    assert pedidas[-1] == (1, (1920, 1080), "http://192.168.1.50:8080/video") and app.sesion.tam == (640, 480)
    assert bombear(app, lambda: app._tam_entregado is not None)
    assert "Has pedido" not in app._mensaje.get()


def test_la_direccion_del_movil_no_se_recuerda(app, monkeypatch):
    import calibracion.app_camara as A
    import calibracion.laboratorio as lab
    monkeypatch.setattr(A, "abrir_camara_usb", lambda indice, tam, api=None, url=None: CamaraFalsa(app.camara_falsa.bgr))
    app.v_url.set("https://servidor.example/c/CLAVE-SECRETA")
    app._abrir(None, 0, app.v_url.get().strip())
    assert "servidor.example" in app._mensaje.get() and "CLAVE-SECRETA" not in app._mensaje.get()      # ni en la barra de mensajes
    app.cerrar()
    assert "CLAVE-SECRETA" not in lab.RUTA_SESION.read_text(encoding="utf-8")


def test_el_estado_y_el_siguiente_paso_se_ven_desde_el_principio(app):
    assert bombear(app, lambda: app._tam_entregado is not None and "Siguiente:" in app.l_siguiente.cget("text"))
    assert "SIN CALIBRAR" in app.l_estado.cget("text") and str(app.l_estado.cget("foreground")) == "#b00000"
    assert app.l_siguiente.cget("text").startswith("Siguiente: Pestaña 1")
    app.v_fov.set("62")
    app._usar_fov()
    assert bombear(app, lambda: app.l_siguiente.cget("text").startswith("Siguiente: Pestaña 3"))
    assert "SIN CALIBRAR" in app.l_estado.cget("text")                          # los intrínsecos no bastan: falta la posición


def test_deteccion_en_vivo_mascara_cuentagotas_y_deslizadores(tmp_path):
    import calibracion.laboratorio as lab
    from calibracion.app_camara import App
    from vision.deteccion import COLORES
    calibracion_ya_guardada(tmp_path)
    a = App(CamaraFalsa(escena_con_caja()))
    try:
        a.nb.select(3)
        assert bombear(a, lambda: a._mascara is not None and bool(a._dets))
        assert bombear(a, lambda: a._foto_tk.width() / a._foto_tk.height() > 2.4)    # la imagen y la máscara, una junto a la otra
        marron = (a.sesion.hsv_bajo, a.sesion.hsv_alto)
        # cuentagotas: un clic sobre la caja rellena el rango con su color (y se puede deshacer)
        cx, cy = np.mean(a._dets[0].esquinas_px, axis=0)
        a._pinchar(pinchazo(round(cx * a._escala), round(cy * a._escala)))
        primero = (a.sesion.hsv_bajo, a.sesion.hsv_alto)
        assert primero != marron and a.sesion.color == "otro" and "Cuentagotas" in a._mensaje.get()
        assert [a.v_hsv[(k, 0)].get() for k in range(3)] == list(a.sesion.hsv_bajo) and [a.v_hsv[(k, 1)].get() for k in range(3)] == list(a.sesion.hsv_alto)
        a._deshacer_cuentagotas()
        assert (a.sesion.hsv_bajo, a.sesion.hsv_alto) == marron and a.sesion.color == "marron" and a.v_color.get() == "marron"
        ancho = a._ultimo_frame.shape[1]                                            # un clic en la mitad de la máscara apunta al mismo píxel
        a._pinchar(pinchazo(round((ancho + cx) * a._escala), round(cy * a._escala)))
        assert max(abs(x - y) for x, y in zip(primero[0] + primero[1], a.sesion.hsv_bajo + a.sesion.hsv_alto)) <= 12
        a._deshacer_cuentagotas()
        # deslizadores: el efecto se ve enseguida (con el brillo mínimo altísimo, la caja ya no sale)
        a.v_hsv[(2, 0)].set(250)
        assert bombear(a, lambda: a.sesion.hsv_bajo[2] == 250 and a.sesion.color == "otro" and not a._dets)
        a.v_color.set("marron")
        a._elegir_color()                                                           # el botón «Marrón» deja sus valores en los deslizadores
        assert a.v_hsv[(2, 0)].get() == COLORES["marron"]["hsv_bajo"][2]
        assert bombear(a, lambda: bool(a._dets))
        # área mínima: con un valor enorme no hay caja que valga
        a.v_area.set("1000000")
        assert bombear(a, lambda: a.sesion.area_min_px == 1000000.0 and not a._dets)
        a.v_area.set("500")
        assert bombear(a, lambda: bool(a._dets))
        # el alto de la caja entra en la medida
        a.v_alto.set("150")
        assert bombear(a, lambda: a.sesion.alto_caja == 150.0 and lectura_completa(a) and abs(a.medidor.lectura().alto - 150.0) < 1e-6)
    finally:
        a.cerrar()
    assert lab.Sesion.cargar().alto_caja == 150.0


def test_con_la_calibracion_recuperada_se_lee_la_caja_con_su_error_y_guardar_todo_deja_la_celda_escrita(tmp_path):
    import json
    import calibracion.laboratorio as lab
    from calibracion.app_camara import App
    calibracion_ya_guardada(tmp_path, largo_caja=200.0, ancho_caja=140.0, caja_x=730.0, caja_y=30.0)
    ruta_cfg = tmp_path / "celda_lab" / "config_celda_lab.json"
    ruta_cfg.parent.mkdir(parents=True, exist_ok=True)
    ruta_cfg.write_text(json.dumps({"celda": {"z_cinta": 220.0, "centro_recogida": [700.0, 0.0]},
                                    "camara": {"visor": {"mostrar": True}, "origen": {"tipo": "carpeta", "ruta": "x"}}}), encoding="utf-8")
    a = App(CamaraFalsa(escena_con_caja()), ruta_config=ruta_cfg)
    try:
        assert "Calibración recuperada de camara_lab.json" in a._mensaje.get()
        a.nb.select(4)
        assert bombear(a, lambda: lectura_completa(a) and "BIEN" in a.l_lectura.cget("text"))
        texto = a.l_lectura.cget("text")
        assert "Centro  x = 730 mm,  y = 30 mm" in texto and "Error:" in texto and "(objetivo < 10 mm)" in texto
        assert str(a.l_lectura.cget("foreground")) == "#007000"
        assert "APROXIMADA" in a.l_estado.cget("text") and a.l_siguiente.cget("text").startswith("Siguiente: Pestaña 5")
        a.v_largo_real.set("300")                                                   # con otra medida real el error sube y se pone en rojo
        assert bombear(a, lambda: "MAL" in a.l_lectura.cget("text"))
        assert str(a.l_lectura.cget("foreground")) == "#b00000"
        a.v_largo_real.set("200")
        assert bombear(a, lambda: "BIEN" in a.l_lectura.cget("text"))

        destino = tmp_path / "celda_lab" / "camara_lab.json"
        a.v_salida.set(str(destino))
        a._guardar_todo()
        assert destino.is_file() and ModeloCamara.cargar(destino).tam == (1280, 960)
        cfg = json.loads(ruta_cfg.read_text(encoding="utf-8"))
        cam = cfg["camara"]
        assert cam["calibracion"] == "camara_lab.json" and cam["modo"] == "color" and cam["color"] == "marron" and cam["alto_mm"] == 120.0
        assert cam["origen"]["tipo"] == "opencv" and cam["origen"]["indice"] == 0 and cam["origen"]["tam"] == [1280, 960]
        assert cam["visor"] == {"mostrar": True} and cfg["celda"]["z_cinta"] == 220.0     # lo demás, como estaba
        assert len(list(ruta_cfg.parent.glob("config_celda_lab.json.anterior-*"))) == 1
        uso = a.l_uso.cget("text")
        assert "Guardado:" in uso and "Valores usados: superficie z = 220 mm" in uso and "AVISO: Calibración APROXIMADA" in uso
        assert a._guardado is True and "Todo guardado" in a._mensaje.get()
        assert bombear(a, lambda: a.l_siguiente.cget("text").startswith("Siguiente: Guardado."))
        a.v_alto.set("130")                                                         # cambia algo que cambia la medida: lo guardado ya no vale
        assert bombear(a, lambda: a._guardado is False)
    finally:
        a.cerrar()
    assert lab.Sesion.cargar().ultima_salida == str(destino)


def test_guardar_todo_sin_calibracion_o_con_otra_resolucion_lo_dice_y_no_escribe_nada(app, tmp_path):
    from calibracion.app_camara import App
    app._guardar_todo()
    assert "todavía no hay calibración" in app._mensaje.get() and str(app.l_uso.cget("foreground")) == "#b00000"
    assert not (tmp_path / "celda_lab").exists()
    calibracion_ya_guardada(tmp_path)
    b = App(CamaraFalsa(np.zeros((480, 640, 3), np.uint8)))                         # la calibración es de 1280x960 y esta cámara da 640x480
    try:
        assert bombear(b, lambda: "La calibración es de 1280x960" in b._mensaje.get())
        b._guardar_todo()
        assert "la calibración es de 1280x960 y la cámara da 640x480" in b._mensaje.get()
        assert not (tmp_path / "celda_lab").exists()
    finally:
        b.cerrar()


def test_si_se_quita_la_caja_la_lectura_se_borra(tmp_path):
    from calibracion.app_camara import App
    from test_asistente_calibracion import camara_de_la_celda
    from vision.escena import escena
    calibracion_ya_guardada(tmp_path)
    camara = CamaraFalsa(escena_con_caja())
    a = App(camara)
    try:
        a.nb.select(4)
        assert bombear(a, lambda: a.medidor.lectura() is not None)
        camara.poner(escena(camara_de_la_celda(), [], z_plano=220.0))                # se quita la caja
        assert bombear(a, lambda: a.medidor.lectura() is None)
        assert bombear(a, lambda: "No veo ninguna caja" in a.l_lectura.cget("text"))
    finally:
        a.cerrar()


# ---------------------------------------------------------------- leyenda, aviso de tamaño y ayuda
def _hijos(widget):
    for h in widget.winfo_children():
        yield h
        yield from _hijos(h)


def test_la_imagen_en_vivo_dibuja_la_leyenda_del_tablero_y_avisa_de_su_tamano(app, fotos):
    app.nb.select(1)
    assert bombear(app, lambda: app._esq_vivas is not None)
    frame = app.camara_falsa.bgr
    for pestana in (1, 2):
        vista = app._vista(frame, pestana)
        assert np.any(np.all(vista == (0, 140, 255), axis=2)) and np.any(np.all(vista == (255, 0, 200), axis=2))     # flechas de columnas y de filas
    sin = app._esq_vivas
    app._esq_vivas = None
    vacia = app._vista(frame, 1)
    assert not np.any(np.all(vacia == (255, 0, 200), axis=2))                                                         # sin tablero no hay leyenda
    assert np.any(np.all(vacia == (0, 0, 255), axis=2)) and np.any(np.all(vacia == (0, 255, 255), axis=2))           # sí el aviso en rojo y el consejo en amarillo
    app._esq_vivas = sin


def test_la_ayuda_se_abre_para_cada_pestana_con_los_numeros_del_tablero(app):
    for i in range(5):
        app.nb.select(i)
        app.update()
        app._ayuda(app.nb.index("current"))
        app.update()
        v = app._ventana_ayuda
        assert v.winfo_exists() and v.title().startswith("Ayuda: ")
        texto = "\n".join(h.get("1.0", "end") for h in _hijos(v) if isinstance(h, tk.Text))
        assert len(texto) > 600
        hay_dibujo = any(h.winfo_class() == "TLabel" and str(h.cget("image")) for h in _hijos(v))
        assert hay_dibujo == (i in (0, 2))                                       # el dibujo de filas y columnas, en el tablero y en la posición
    app._ayuda(2)
    assert "(0,0) es el ORIGEN" in "\n".join(h.get("1.0", "end") for h in _hijos(app._ventana_ayuda) if isinstance(h, tk.Text))
    app._ventana_ayuda.destroy()


def test_el_boton_de_ayuda_esta_a_la_vista_y_abre_la_de_la_pestana_actual(app):
    botones = [h for h in _hijos(app) if h.winfo_class() == "TButton" and "ayuda" in str(h.cget("text"))]
    assert len(botones) == 1
    app.nb.select(2)
    app.update()
    botones[0].invoke()
    app.update()
    assert app._ventana_ayuda.title() == "Ayuda: Posición"
    app._ventana_ayuda.destroy()


def test_la_posicion_empieza_con_las_esquinas_vacias_y_avisa_en_vez_de_calcular_con_numeros_inventados(app):
    assert bombear(app, lambda: app.captura.ultimo() is not None)
    app.nb.select(2)
    app.v_modo.set("robot")
    assert "0,0:" in app.t_toques.get("1.0", "end") and "700" not in app.t_toques.get("1.0", "end")
    app._calcular_posicion()
    assert "línea" in app._mensaje.get()


def test_el_papel_del_tablero_se_dice_y_se_guarda_en_pdf(app, tmp_path, monkeypatch):
    from tkinter import filedialog
    assert "A4" in app.l_papel.cget("text")
    app.v_cuadro.set("35")
    assert app._aplicar_tablero()
    assert "A3" in app.l_papel.cget("text")
    ruta = tmp_path / "mi_tablero.pdf"
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **kw: str(ruta))
    app._guardar_tablero_para_imprimir()
    assert ruta.read_bytes().startswith(b"%PDF-1.4") and "A3" in app._mensaje.get()
    app.v_cuadro.set("80")
    app._aplicar_tablero()
    assert "no cabe" in app.l_papel.cget("text")


def test_la_ventana_cabe_en_una_pantalla_de_720_px(app):
    app.update()
    for i in range(5):
        app.nb.select(i)
        app.update_idletasks()
        assert app.winfo_reqheight() <= 640, f"la pestaña {i + 1} hace la ventana de {app.winfo_reqheight()} px"


# ---------------------------------------------------------------- una sola caja e imagen congelada
def escena_con_varias_manchas(centro=(730.0, 30.0)):
    """La caja buena, otra pequeña y entera y otra grande cortada por el borde de la imagen."""
    from test_asistente_calibracion import camara_de_la_celda
    from vision.escena import CajaSintetica, escena
    cajas = [CajaSintetica(200.0, 140.0, 120.0, 20.0, centro), CajaSintetica(80.0, 60.0, 120.0, 0.0, (680.0, -150.0)),
             CajaSintetica(220.0, 150.0, 120.0, 0.0, (730.0, 320.0))]
    return escena(camara_de_la_celda(), cajas, z_plano=220.0)


def test_con_varias_manchas_solo_se_usa_una_caja_y_se_dice(tmp_path):
    from calibracion.app_camara import App
    calibracion_ya_guardada(tmp_path)
    a = App(CamaraFalsa(escena_con_varias_manchas()))
    try:
        a.nb.select(3)
        assert bombear(a, lambda: a._elegida is not None and lectura_completa(a))
        assert len(a._dets) == 3 and not a._elegida.recortada
        assert a._aviso_caja == "1 caja (2 mancha(s) mas ignorada(s))"
        lectura = a.medidor.lectura()
        assert abs(lectura.x - 730.0) < 10 and abs(lectura.y - 30.0) < 10 and not lectura.toca_borde      # la cortada por el borde no entra en la medida
        vista = a._vista(a._ultimo_frame, 3)
        assert np.any(np.all(vista[:, :a._ultimo_frame.shape[1]] == (0, 255, 255), axis=2)) and not np.any(np.all(vista[:, :a._ultimo_frame.shape[1]] == (0, 0, 255), axis=2))
    finally:
        a.cerrar()


def test_si_la_unica_caja_toca_el_borde_no_hay_lectura_y_se_dice(tmp_path):
    from calibracion.app_camara import App
    from test_asistente_calibracion import camara_de_la_celda
    from vision.escena import CajaSintetica, escena
    calibracion_ya_guardada(tmp_path)
    a = App(CamaraFalsa(escena(camara_de_la_celda(), [CajaSintetica(220.0, 150.0, 120.0, 0.0, (730.0, 320.0))], z_plano=220.0)))
    try:
        a.nb.select(4)
        assert bombear(a, lambda: bool(a._dets))
        assert a._elegida is None and "toca el borde" in a._aviso_caja and a.medidor.lectura() is None
    finally:
        a.cerrar()


def test_congelar_la_imagen_deja_fija_la_lectura_y_se_suelta_sola_al_cambiar_de_pestana(tmp_path):
    from calibracion.app_camara import App
    calibracion_ya_guardada(tmp_path)
    camara = CamaraFalsa(escena_con_varias_manchas())
    a = App(camara)
    try:
        assert str(a.b_congelar.cget("state")) == "disabled"                 # en las pestañas 1 a 3 no se congela
        a.nb.select(3)
        assert bombear(a, lambda: lectura_completa(a) and str(a.b_congelar.cget("state")) == "normal")
        assert a.b_congelar.cget("text") == "Congelar imagen"
        a._congelar_o_soltar()
        assert a._congelado is not None and a.b_congelar.cget("text") == "Volver al vivo"
        assert bombear(a, lambda: lectura_completa(a))
        fija = a.medidor.lectura()
        camara.poner(escena_con_varias_manchas(centro=(760.0, 80.0)))        # la caja se mueve, pero la imagen está congelada
        for _ in range(30):
            a.update()
            time.sleep(0.01)
        assert a._ultimo_frame is not None and not np.array_equal(a._ultimo_frame, a._congelado)
        despues = a.medidor.lectura()
        assert (despues.x, despues.y, despues.largo, despues.ancho, despues.giro) == (fija.x, fija.y, fija.largo, fija.ancho, fija.giro)
        assert "IMAGEN CONGELADA" not in a._mensaje.get() and a.l_congelado.cget("text").startswith("Imagen fija")
        a._congelar_o_soltar()                                                # «Volver al vivo»
        assert a._congelado is None
        assert bombear(a, lambda: lectura_completa(a) and abs(a.medidor.lectura().y - 80.0) < 10 and abs(a.medidor.lectura().x - 760.0) < 10)
        a._congelar_o_soltar()
        a.nb.select(1)                                                        # en las pestañas 1 a 3 hace falta la imagen en vivo
        assert bombear(a, lambda: a._congelado is None and str(a.b_congelar.cget("state")) == "disabled")
    finally:
        a.cerrar()


def test_el_cuentagotas_trabaja_sobre_la_imagen_congelada(tmp_path):
    from calibracion.app_camara import App
    calibracion_ya_guardada(tmp_path)
    camara = CamaraFalsa(escena_con_varias_manchas())
    a = App(camara)
    try:
        a.nb.select(3)
        assert bombear(a, lambda: a._elegida is not None)
        a._congelar_o_soltar()
        congelada = a._congelado.copy()
        assert bombear(a, lambda: a._elegida is not None)
        cx, cy = np.mean(a._elegida.esquinas_px, axis=0)
        camara.poner(np.full_like(congelada, 90))                             # la cámara ve otra cosa, pero el clic cuenta sobre la imagen fija
        for _ in range(5):
            a.update()
        antes = (a.sesion.hsv_bajo, a.sesion.hsv_alto)
        a._pinchar(pinchazo(round(cx * a._escala), round(cy * a._escala)))
        assert (a.sesion.hsv_bajo, a.sesion.hsv_alto) != antes and "Cuentagotas" in a._mensaje.get()
        assert a._frame_de_trabajo() is a._congelado
    finally:
        a.cerrar()


def test_en_la_pestana_del_tablero_ya_se_ve_si_lo_detecta(app):
    app.nb.select(0)
    assert bombear(app, lambda: app._esq_vivas is not None)                   # la foto 0 tiene el tablero: se detecta ya en la pestaña 1
    vista = app._vista(app.camara_falsa.bgr, 0)
    assert np.any(np.all(vista == (0, 140, 255), axis=2)) and np.any(np.all(vista == (255, 0, 200), axis=2))


def test_el_campo_de_vision_se_calcula_con_la_altura_de_la_camara_desde_la_ventana(app):
    app.nb.select(1)
    assert bombear(app, lambda: app.captura.ultimo() is not None)
    app.v_altura_cam.set("")
    app._fov_con_la_altura()
    assert "altura de la cámara" in app._mensaje.get()                          # sin altura: lo pide
    app.v_altura_cam.set("700")                                                  # la cámara de las fotos está a 700 mm del plano y tiene 62° (el tablero va
    app._fov_con_la_altura()                                                     # inclinado y unos 0-60 mm por encima: de ahí la holgura)
    assert abs(float(app.v_fov.get()) - 62.0) < 10.0 and "Campo de visión" in app._mensaje.get()
    assert app.asistente.origen_intrinsecos.startswith("campo de visión") and "sale de" in app.l_resultado_int.cget("text")
    app.camara_falsa.poner(np.full_like(app.camara_falsa.bgr, 120))             # sin tablero a la vista: lo dice y no cambia nada
    assert bombear(app, lambda: bool(app.captura.ultimo() is not None and app.captura.ultimo().mean() < 125))
    antes = app.v_fov.get()
    app._fov_con_la_altura()
    assert "no veo el tablero" in app._mensaje.get() and app.v_fov.get() == antes
