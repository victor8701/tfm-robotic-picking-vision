"""Asistente con ventana para calibrar la cámara (webcam USB, la del móvil o la de la celda) y ajustar la detección de la caja, con la imagen en vivo.

    Doble clic en scripts/app_camara.bat                  (o:  python -m calibracion.app_camara)

La ventana recuerda la cámara, la resolución, el tablero, las medidas reales y el último guardado (salida_lab/app_camara_sesion.json): no hace falta
escribir comandos ni volver a teclear lo de la última vez. Las opciones de la línea de comandos solo sirven para saltarse lo recordado:

    python -m calibracion.app_camara --indice 1 --tam 1280x720 --salida celda/camara_lab.json
    python -m calibracion.app_camara --url https://MI-SERVICIO.onrender.com/c/MI-CLAVE   (el móvil como cámara; la dirección NO se guarda)

Cinco pestañas:
  1 Tablero      el tablero de ajedrez que se imprime (columnas, filas y lado del cuadro medido con una regla).
  2 Cámara       «intrínsecos»: unas 15 fotos del tablero en distintas posiciones e inclinaciones (a mano o en automático) y calcular.
  3 Posición     con la cámara FIJA y el tablero tendido sobre la superficie donde irán las cajas: en casa se dice qué punto del robot es el centro
                 del tablero (700, 0 = la recogida); con el robot se dan las esquinas tocadas y sus x, y.
  4 Detección    el color de la caja (marrón, negro o un rango HSV a mano con cuentagotas), el área mínima, el lado mínimo, la limpieza de la máscara y
                 el alto de la caja, con la imagen y la máscara lado a lado: el efecto se ve al instante.
  5 Probar y guardar   lo que lee el programa (centro, giro, largo, ancho, alto y confianza: la mediana de ~10 imágenes) frente a las medidas reales
                 tecleadas, con el error en mm; y «Guardar todo»: camara_lab.json y la sección camara de config_celda_lab.json, con copia de lo anterior.

Arriba, siempre a la vista: si la calibración es APROXIMADA o MEDIDA (con su error) y lo que toca hacer ahora.

La lógica está en `calibracion.laboratorio` y `calibracion.asistente` (sin ventana); aquí solo la ventana (Tkinter, que ya trae Python) y la cámara en un hilo.
"""
from __future__ import annotations

import argparse
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from urllib.parse import urlsplit

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calibracion import laboratorio as lab  # noqa: E402
from calibracion.asistente import FOTOS_RECOMENDADAS, Asistente, ascii_cv, diagrama_tablero, dibujar_leyenda  # noqa: E402
from calibracion.ayuda import TITULOS as TITULOS_AYUDA, texto_ayuda  # noqa: E402
from calibracion.camara import Toque, guardar_hoja, medidas_hoja, papel_para  # noqa: E402
from vision.deteccion import dibujar  # noqa: E402
from vision.proveedores import abrir_camara_usb  # noqa: E402
from vision.tablero import calidad_tamano, tamano_cuadro_px  # noqa: E402

TICK_MS = 40
PERIODO_DETECCION_S = 0.15
ESTABLE_PX = 2.0                 # el tablero se considera quieto si sus esquinas se mueven menos de esto entre dos detecciones
ESTABLE_VECES = 6                # ...durante este número de detecciones seguidas (~1 s): en automático, se guarda sola la foto
ESPERA_TRAS_FOTO_S = 1.5
SIN_CAJA_PARA_BORRAR = 8         # detecciones seguidas sin ver ninguna caja (~1,2 s) tras las que se olvida la lectura anterior
ANCHO_MAX, ALTO_MAX = 800, 450   # tamaño mínimo de la imagen en la ventana (800x450 es un 16:9 justo); si se agranda la ventana, crece
VERDE, ROJO, AMARILLO, NARANJA = (0, 200, 0), (0, 0, 255), (0, 255, 255), (0, 140, 255)
COLOR_TAMANO = {"ok": VERDE, "aviso": NARANJA, "mal": ROJO}
PESTANAS = ("1  Tablero", "2  Cámara", "3  Posición", "4  Detección", "5  Probar y guardar")
TAB_TABLERO, TAB_CAMARA, TAB_POSICION, TAB_DETECCION, TAB_PROBAR = range(5)
COLOR_NIVEL = {"ok": "#007000", "aviso": "#b36b00", "mal": "#b00000"}

TEXTO_TABLERO = (
    "Imprime el tablero (uno de ajedrez) AL 100 %, pégalo en algo plano y rígido y MIDE con una regla el lado de un cuadro. Columnas y Filas son las "
    "ESQUINAS INTERIORES (cuadros menos uno): este tablero, de 10 x 7 cuadros, se escribe 9 x 6. En la imagen verás si lo detecta."
)
TEXTO_CAMARA = (
    "La cámara FIJA donde va a trabajar. Con el tablero entero, guarda unas "
    f"{FOTOS_RECOMENDADAS} fotos MOVIÉNDOLO e INCLINÁNDOLO (como una hoja medio levantada), llevándolo a los bordes de la imagen. Luego «Calcular»."
)
TEXTO_POSICION = (
    "Cámara FIJA y el tablero PLANO sobre la superficie de las cajas. La imagen rotula la esquina «0,0 ORIGEN» (junto al cuadrado negro de la hoja) "
    "y flechas de COLUMNAS y FILAS. EN CASA: di dónde pones el centro del tablero. CON EL ROBOT: toca esquinas con el TCP y escribe sus x, y."
)
TEXTO_DETECCION = (
    "Ajusta el color hasta que la MÁSCARA (a la derecha) sea una mancha blanca limpia sobre la caja (cuentagotas: pincha sobre ella). Solo se usa "
    "UNA caja. «Congelar imagen» deja todo quieto."
)
TEXTO_PROBAR = (
    "Mide con una regla el largo y el ancho de la caja y escríbelos: sale el error en mm (debe ser < 10 mm). «Congelar imagen» deja la lectura "
    "fija. «Guardar todo» deja escrito lo que usa la celda."
)


class Captura:
    """Lee la cámara en un hilo y guarda el último fotograma (la ventana nunca espera a la cámara)."""

    def __init__(self, proveedor, pausa_s: float = 0.0):
        self.proveedor = proveedor
        self._pausa = pausa_s
        self._bloqueo = threading.Lock()
        self._ultimo: np.ndarray | None = None
        self._parar = threading.Event()
        self.error: str | None = None
        self._hilo = threading.Thread(target=self._bucle, name="captura-camara", daemon=True)
        self._hilo.start()

    def _bucle(self) -> None:
        fallos = 0
        while not self._parar.is_set():
            try:
                fot = self.proveedor.siguiente()
            except Exception as e:   # noqa: BLE001 - la cámara puede desconectarse
                self.error = str(e)
                return
            if fot is None:
                fallos += 1
                if fallos > 50:
                    self.error = "la cámara ha dejado de dar imágenes"
                    return
                time.sleep(0.02)
                continue
            fallos = 0
            with self._bloqueo:
                self._ultimo = fot.bgr
            if self._pausa:
                time.sleep(self._pausa)

    def ultimo(self) -> np.ndarray | None:
        with self._bloqueo:
            return None if self._ultimo is None else self._ultimo.copy()

    def cerrar(self) -> None:
        self._parar.set()
        self._hilo.join(2.0)
        cerrar = getattr(self.proveedor, "cerrar", None)
        if cerrar is not None:
            try:
                cerrar()
            except Exception:   # noqa: BLE001
                pass


def a_ppm(bgr: np.ndarray) -> bytes:
    """La imagen como PPM, que Tk lee sin librerías (más rápido que PNG)."""
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return b"P6 %d %d 255\n" % (rgb.shape[1], rgb.shape[0]) + rgb.tobytes()


def parsear_toques(texto: str) -> tuple[list[Toque], list[Toque]]:
    """Las líneas «columna,fila:x,y» (ajuste) o «v columna,fila:x,y» (validación) del cuadro de texto del robot."""
    toques, validacion = [], []
    for n, linea in enumerate(texto.splitlines(), start=1):
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        es_validacion = linea[:2].lower() in ("v ", "v\t")
        try:
            t = Toque.desde_texto(linea[2:].strip() if es_validacion else linea)
        except ValueError as e:
            raise ValueError(f"línea {n}: {e}") from None
        (validacion if es_validacion else toques).append(t)
    return toques, validacion


def _g(valor: float) -> str:
    return f"{valor:g}"


def _servidor(url: str) -> str:
    """Solo el servidor de una dirección: la del móvil lleva la clave y la barra de mensajes sale en las capturas de pantalla."""
    try:
        return urlsplit(url).netloc or "sin dirección"
    except ValueError:
        return "sin dirección"


class App(tk.Tk):
    def __init__(self, proveedor=None, indice: int | None = None, tam: tuple[int, int] | None = None, salida: str | None = None,
                 columnas: int | None = None, filas: int | None = None, cuadro_mm: float | None = None, pausa_captura_s: float = 0.0, url: str = "",
                 ruta_sesion=None, ruta_config=None):
        super().__init__()
        self.title("Calibración de la cámara")
        self._ruta_sesion = Path(ruta_sesion) if ruta_sesion else lab.RUTA_SESION
        self._ruta_config = Path(ruta_config) if ruta_config else lab.RUTA_CONFIG_LAB
        # lo recordado de la última vez; lo que se pide al abrir manda sobre ello
        self.sesion = lab.Sesion.cargar(self._ruta_sesion)
        if indice is not None:
            self.sesion.indice = int(indice)
        if tam is not None:
            self.sesion.tam = (int(tam[0]), int(tam[1]))
        if columnas is not None:
            self.sesion.columnas = int(columnas)
        if filas is not None:
            self.sesion.filas = int(filas)
        if cuadro_mm is not None:
            self.sesion.cuadro_mm = float(cuadro_mm)
        if salida is not None:
            self.sesion.ultima_salida = str(salida)
        self.asistente = Asistente(self.sesion.columnas, self.sesion.filas, self.sesion.cuadro_mm)
        self.medidor = lab.Medidor()
        self.captura: Captura | None = None
        self._tam_pedido: tuple[int, int] | None = None
        self._tam_entregado: tuple[int, int] | None = None
        self._pausa_captura = pausa_captura_s
        self._url_actual = url
        self._cola: queue.Queue = queue.Queue()
        self._pendientes = 0
        self._esq_vivas: np.ndarray | None = None
        self._ventana_ayuda: tk.Toplevel | None = None
        self._imagen_ayuda = None
        self._hilos: list[threading.Thread] = []
        self._t_deteccion = 0.0
        self._detectando = False
        self._estable = 0
        self._ultima_esq: np.ndarray | None = None
        self._t_ultima_foto = 0.0
        self._guardando = False
        self._dets: list = []
        self._elegida = None                          # la única caja que se usa (la misma regla que la celda)
        self._aviso_caja = ""
        self._congelado: np.ndarray | None = None     # la imagen fija de las pestañas 4 y 5
        self._mascara: np.ndarray | None = None
        self._error_deteccion = ""
        self._sin_caja = 0
        self._ultimo_frame: np.ndarray | None = None
        self._rango_anterior: tuple | None = None
        self._firma: tuple | None = None
        self._guardado = False
        self._visto = ("", "", "", "")
        self._foto_tk = None
        self._escala = 1.0
        self._mensaje = tk.StringVar(value="")
        self._construir(url)
        self._abrir(proveedor, self.sesion.indice, url)
        self._recuperar_calibracion()
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.bind("<space>", lambda e: self._guardar_foto() if self._pestana() == TAB_CAMARA else None)
        self.after(TICK_MS, self._tick)

    # ---------------------------------------------------------------- ventana
    def _construir(self, url: str = "") -> None:
        s = self.sesion
        sup = ttk.Frame(self)
        sup.pack(fill="x", padx=8, pady=(8, 0))
        ttk.Label(sup, text="Cámara (índice):").pack(side="left")
        self.v_indice = tk.IntVar(value=s.indice)
        ttk.Spinbox(sup, from_=0, to=9, width=4, textvariable=self.v_indice).pack(side="left", padx=4)
        ttk.Label(sup, text="Resolución:").pack(side="left", padx=(8, 0))
        opciones = [f"{w}x{h}" for w, h in lab.RESOLUCIONES]
        if f"{s.tam[0]}x{s.tam[1]}" not in opciones:
            opciones.append(f"{s.tam[0]}x{s.tam[1]}")
        self.v_tam = tk.StringVar(value=f"{s.tam[0]}x{s.tam[1]}")
        caja_tam = ttk.Combobox(sup, values=opciones, textvariable=self.v_tam, width=10, state="readonly")
        caja_tam.pack(side="left", padx=4)
        caja_tam.bind("<<ComboboxSelected>>", lambda e: self._abrir_desde_la_ventana())
        ttk.Button(sup, text="Abrir", command=self._abrir_desde_la_ventana).pack(side="left")
        ttk.Button(sup, text="¿Cuál es cuál?", command=self._cual_es_cual).pack(side="left", padx=8)
        ttk.Label(sup, text="o URL del móvil:").pack(side="left", padx=(8, 0))
        self.v_url = tk.StringVar(value=url)
        ttk.Entry(sup, textvariable=self.v_url, width=26).pack(side="left", padx=4)
        ttk.Button(sup, text="Abrir URL", command=lambda: self._abrir(None, self._indice(), self.v_url.get().strip())).pack(side="left")
        self.l_resolucion = ttk.Label(sup, text="")
        self.l_resolucion.pack(side="left", padx=8)

        estado = ttk.Frame(self)
        estado.pack(fill="x", padx=8, pady=(6, 0))
        ttk.Button(estado, text="¿Qué escribo en esta pestaña?\n(ayuda para tontos)", command=lambda: self._ayuda(self.nb.index("current"))).pack(side="right", padx=(8, 0))
        self.l_estado = ttk.Label(estado, text="", font=("TkDefaultFont", 10, "bold"), wraplength=980, justify="left")
        self.l_estado.pack(anchor="w")
        self.l_siguiente = ttk.Label(estado, text="", wraplength=980, justify="left")
        self.l_siguiente.pack(anchor="w")

        cuerpo = ttk.Frame(self)
        cuerpo.pack(fill="both", expand=True, padx=8, pady=8)
        derecha = ttk.Frame(cuerpo)
        derecha.pack(side="right", fill="y", padx=(10, 0))
        izquierda = ttk.Frame(cuerpo)
        izquierda.pack(side="left", fill="both", expand=True)
        barra = ttk.Frame(izquierda)
        barra.pack(side="bottom", fill="x", pady=(4, 0))
        self.b_congelar = ttk.Button(barra, text="Congelar imagen", command=self._congelar_o_soltar, state="disabled")
        self.b_congelar.pack(side="left")
        self.l_congelado = ttk.Label(barra, text="", wraplength=600, justify="left")
        self.l_congelado.pack(side="left", padx=8)
        self.canvas = tk.Canvas(izquierda, width=ANCHO_MAX, height=ALTO_MAX, bg="#202020", highlightthickness=0)
        self.canvas.pack(side="top", fill="both", expand=True)        # si se agranda la ventana, la imagen crece con ella (hasta su tamaño real)
        self.canvas.bind("<Button-1>", self._pinchar)
        self.nb = ttk.Notebook(derecha)
        self.nb.pack(fill="both", expand=True)
        self.paginas = [ttk.Frame(self.nb, padding=8) for _ in PESTANAS]
        for p, t in zip(self.paginas, PESTANAS):
            self.nb.add(p, text=t)
        self.v_alto = tk.StringVar(value=_g(s.alto_caja))          # el alto de la caja (alto_mm): se ve en la pestaña 4 y en la 5
        self._pestana_tablero(self.paginas[TAB_TABLERO])
        self._pestana_camara(self.paginas[TAB_CAMARA])
        self._pestana_posicion(self.paginas[TAB_POSICION])
        self._pestana_deteccion(self.paginas[TAB_DETECCION])
        self._pestana_probar(self.paginas[TAB_PROBAR], s.ultima_salida or str(lab.RUTA_CAMARA_LAB))
        self.l_mensaje = ttk.Label(self, textvariable=self._mensaje, anchor="w", relief="sunken", padding=4)
        self.l_mensaje.pack(fill="x", side="bottom")

    def _ayuda(self, pestana: int) -> None:
        """Ventana con la explicación, para quien no sabe nada, de cada valor de la pestaña (y el dibujo de filas y columnas)."""
        if self._ventana_ayuda is not None:
            try:
                self._ventana_ayuda.destroy()
            except tk.TclError:
                pass
        t = self.asistente.tablero
        v = tk.Toplevel(self)
        v.title(f"Ayuda: {TITULOS_AYUDA[pestana]}")
        v.transient(self)
        v.geometry("+40+30")
        self._ventana_ayuda = v
        marco = ttk.Frame(v, padding=8)
        marco.pack(fill="both", expand=True)
        con_dibujo = pestana in (TAB_TABLERO, TAB_POSICION)
        if con_dibujo:
            self._imagen_ayuda = tk.PhotoImage(data=a_ppm(diagrama_tablero(t)), format="PPM")
            ttk.Label(marco, image=self._imagen_ayuda).pack(pady=(0, 6))
        cuerpo = ttk.Frame(marco)
        cuerpo.pack(fill="both", expand=True)
        texto = tk.Text(cuerpo, width=92, height=13 if con_dibujo else 24, wrap="word", font=("TkDefaultFont", 10), padx=6, pady=4)
        barra = ttk.Scrollbar(cuerpo, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=barra.set)
        texto.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        texto.insert("1.0", texto_ayuda(pestana, t.columnas, t.filas, t.cuadro_mm))
        texto.configure(state="disabled")
        ttk.Button(marco, text="Cerrar", command=v.destroy).pack(pady=(8, 0))

    @staticmethod
    def _texto(padre, texto: str) -> None:
        ttk.Label(padre, text=texto, wraplength=330, justify="left").pack(anchor="w", pady=(0, 8))

    def _pestana_tablero(self, p) -> None:
        self._texto(p, TEXTO_TABLERO)
        fila = ttk.Frame(p)
        fila.pack(anchor="w")
        a = self.asistente.tablero
        self.v_columnas, self.v_filas, self.v_cuadro = tk.IntVar(value=a.columnas), tk.IntVar(value=a.filas), tk.StringVar(value=f"{a.cuadro_mm:g}")
        for texto, var, ancho in (("Columnas", self.v_columnas, 4), ("Filas", self.v_filas, 4), ("Cuadro (mm)", self.v_cuadro, 7)):
            ttk.Label(fila, text=texto).pack(side="left")
            ttk.Entry(fila, textvariable=var, width=ancho).pack(side="left", padx=(2, 10))
        ttk.Button(p, text="Aplicar el tablero", command=self._aplicar_tablero).pack(anchor="w", pady=6)
        ttk.Button(p, text="Guardar tablero para imprimir…", command=self._guardar_tablero_para_imprimir).pack(anchor="w")
        self.l_aviso_tablero = ttk.Label(p, text="", wraplength=330, foreground="#b00000")
        self.l_aviso_tablero.pack(anchor="w", pady=(6, 2))
        self.l_papel = ttk.Label(p, text="", wraplength=330, justify="left")
        self.l_papel.pack(anchor="w")
        self._texto_papel()

    def _pestana_camara(self, p) -> None:
        self._texto(p, TEXTO_CAMARA)
        self.l_fotos = ttk.Label(p, text="", font=("TkDefaultFont", 11, "bold"))
        self.l_fotos.pack(anchor="w")
        self.l_consejo = ttk.Label(p, text="", wraplength=330, justify="left")
        self.l_consejo.pack(anchor="w", pady=4)
        fila = ttk.Frame(p)
        fila.pack(anchor="w", pady=4)
        ttk.Button(fila, text="Guardar foto (Espacio)", command=self._guardar_foto).pack(side="left")
        self.v_auto = tk.BooleanVar(value=False)
        ttk.Checkbutton(fila, text="Automático", variable=self.v_auto).pack(side="left", padx=8)
        fila2 = ttk.Frame(p)
        fila2.pack(anchor="w", pady=4)
        ttk.Button(fila2, text="Quitar la última", command=self._quitar_ultima).pack(side="left")
        ttk.Button(fila2, text="Borrar todas", command=self._borrar_fotos).pack(side="left", padx=6)
        ttk.Button(p, text="Calcular los intrínsecos", command=self._calcular_intrinsecos).pack(anchor="w", pady=6)
        self.l_resultado_int = ttk.Label(p, text="", wraplength=330, justify="left")
        self.l_resultado_int.pack(anchor="w")
        ttk.Separator(p).pack(fill="x", pady=8)
        ttk.Button(p, text="Usar los intrínsecos de un camara.json anterior…", command=self._cargar_intrinsecos).pack(anchor="w")
        ttk.Label(p, text="(si solo has movido la cámara: ya no hace falta repetir las fotos)", wraplength=330).pack(anchor="w", pady=(0, 6))
        ttk.Label(p, text="Sin fotos (menos preciso): solo el campo de visión").pack(anchor="w")
        fila3 = ttk.Frame(p)
        fila3.pack(anchor="w", pady=4)
        self.v_fov = tk.StringVar(value="62")
        ttk.Entry(fila3, textvariable=self.v_fov, width=6).pack(side="left")
        ttk.Label(fila3, text="° horizontal (una webcam: 60-70)").pack(side="left", padx=4)
        ttk.Button(fila3, text="Usar", command=self._usar_fov).pack(side="left", padx=6)
        fila4 = ttk.Frame(p)
        fila4.pack(anchor="w")
        self.v_altura_cam = tk.StringVar(value="")
        ttk.Label(fila4, text="¿No lo sabes? Altura de la cámara (mm):").pack(side="left")
        ttk.Entry(fila4, textvariable=self.v_altura_cam, width=6).pack(side="left", padx=4)
        ttk.Button(fila4, text="Calcular el °", command=self._fov_con_la_altura).pack(side="left")

    def _pestana_posicion(self, p) -> None:
        s = self.sesion
        self._texto(p, TEXTO_POSICION)
        self.v_cx, self.v_cy, self.v_giro, self.v_z = (tk.StringVar(value=_g(v)) for v in (s.centro_x, s.centro_y, s.giro_tablero, s.z_superficie))
        fila_z = ttk.Frame(p)
        fila_z.pack(anchor="w", pady=(0, 4))
        ttk.Label(fila_z, text="Altura z de la superficie (mm):").pack(side="left")
        ttk.Entry(fila_z, textvariable=self.v_z, width=7).pack(side="left", padx=4)
        self.v_modo = tk.StringVar(value=s.modo_posicion)
        ttk.Radiobutton(p, text="En casa (decido dónde está el tablero)", variable=self.v_modo, value="casa").pack(anchor="w")
        fila = ttk.Frame(p)
        fila.pack(anchor="w", pady=2)
        for texto, var in (("Centro X", self.v_cx), ("Y", self.v_cy), ("Giro °", self.v_giro)):
            ttk.Label(fila, text=texto).pack(side="left")
            ttk.Entry(fila, textvariable=var, width=6).pack(side="left", padx=(2, 8))
        ttk.Radiobutton(p, text="Con el robot (esquinas tocadas)", variable=self.v_modo, value="robot").pack(anchor="w", pady=(4, 0))
        self.t_toques = tk.Text(p, width=36, height=6)
        self.t_toques.pack(anchor="w")
        self.t_toques.insert("1.0", s.toques)
        ttk.Button(p, text="Calcular la posición de la cámara", command=self._calcular_posicion).pack(anchor="w", pady=4)
        self.t_resultado_pos = tk.Text(p, width=36, height=4, state="disabled", wrap="word")
        self.t_resultado_pos.pack(anchor="w")

    def _pestana_deteccion(self, p) -> None:
        s = self.sesion
        self._texto(p, TEXTO_DETECCION)
        fila = ttk.Frame(p)
        fila.pack(anchor="w")
        ttk.Label(fila, text="Color de la caja:").pack(side="left", padx=(0, 6))
        self.v_color = tk.StringVar(value=s.color)
        for texto, valor in (("Marrón", "marron"), ("Negro", "negro"), ("Otro (a mano)", "otro")):
            ttk.Radiobutton(fila, text=texto, variable=self.v_color, value=valor, command=self._elegir_color).pack(side="left", padx=(0, 6))
        rejilla = ttk.Frame(p)
        rejilla.pack(anchor="w", pady=4)
        self.v_hsv: dict[tuple[int, int], tk.IntVar] = {}
        for k, (nombre, tope) in enumerate((("H (tono)", 180), ("S (saturación)", 255), ("V (brillo)", 255))):
            ttk.Label(rejilla, text=nombre).grid(row=k, column=0, sticky="w")
            for j, valor in enumerate((s.hsv_bajo[k], s.hsv_alto[k])):
                var = tk.IntVar(value=valor)
                self.v_hsv[(k, j)] = var
                tk.Scale(rejilla, from_=0, to=tope, orient="horizontal", variable=var, length=115, width=10, highlightthickness=0).grid(row=k, column=1 + j, padx=2)
        ttk.Label(rejilla, text="mín").grid(row=3, column=1)
        ttk.Label(rejilla, text="máx").grid(row=3, column=2)
        fila_cuentagotas = ttk.Frame(p)
        fila_cuentagotas.pack(anchor="w", pady=2)
        ttk.Label(fila_cuentagotas, text="Cuentagotas: pincha sobre la caja.").pack(side="left")
        ttk.Button(fila_cuentagotas, text="Deshacer", command=self._deshacer_cuentagotas).pack(side="left", padx=8)
        mas = ttk.Frame(p)
        mas.pack(anchor="w", pady=4)
        self.v_area, self.v_lado = tk.StringVar(value=_g(s.area_min_px)), tk.StringVar(value=_g(s.lado_min_mm))
        self.v_apertura, self.v_cierre = tk.StringVar(value=str(s.apertura_px)), tk.StringVar(value=str(s.cierre_px))
        campos = (("Área mín. (px)", self.v_area, 100, 100000, 100), ("Lado mín. (mm)", self.v_lado, 5, 300, 5),
                  ("Quitar motas (px)", self.v_apertura, 1, 51, 2), ("Cerrar huecos (px)", self.v_cierre, 1, 101, 2),
                  ("Alto caja (mm)", self.v_alto, 10, 800, 5))
        for n, (texto, var, desde, hasta, paso) in enumerate(campos):
            ttk.Label(mas, text=texto).grid(row=n // 2, column=2 * (n % 2), sticky="w", padx=(0, 4))
            ttk.Spinbox(mas, from_=desde, to=hasta, increment=paso, width=7, textvariable=var).grid(row=n // 2, column=2 * (n % 2) + 1, padx=(0, 12), pady=1)
        self.l_lectura_det = ttk.Label(p, text="", wraplength=340, justify="left")
        self.l_lectura_det.pack(anchor="w", pady=6)

    def _pestana_probar(self, p, salida: str) -> None:
        s = self.sesion
        self._texto(p, TEXTO_PROBAR)
        fila = ttk.Frame(p)
        fila.pack(anchor="w")
        ttk.Label(fila, text="Alto de la caja (mm)").pack(side="left")
        ttk.Entry(fila, textvariable=self.v_alto, width=6).pack(side="left", padx=6)
        self.v_marcar = tk.BooleanVar(value=True)
        ttk.Checkbutton(fila, text="Marcar cajas", variable=self.v_marcar).pack(side="left", padx=6)
        ttk.Label(p, text="Medidas reales de la caja de prueba (con una regla), en mm:").pack(anchor="w", pady=(8, 2))
        fila_real = ttk.Frame(p)
        fila_real.pack(anchor="w")
        self.v_largo_real = tk.StringVar(value="" if s.largo_caja is None else _g(s.largo_caja))
        self.v_ancho_real = tk.StringVar(value="" if s.ancho_caja is None else _g(s.ancho_caja))
        for texto, var in (("Largo", self.v_largo_real), ("Ancho", self.v_ancho_real)):
            ttk.Label(fila_real, text=texto).pack(side="left")
            ttk.Entry(fila_real, textvariable=var, width=7).pack(side="left", padx=(2, 10))
        fila_centro = ttk.Frame(p)
        fila_centro.pack(anchor="w", pady=2)
        self.v_caja_x = tk.StringVar(value="" if s.caja_x is None else _g(s.caja_x))
        self.v_caja_y = tk.StringVar(value="" if s.caja_y is None else _g(s.caja_y))
        ttk.Label(fila_centro, text="Dónde está su centro (opcional): x").pack(side="left")
        ttk.Entry(fila_centro, textvariable=self.v_caja_x, width=7).pack(side="left", padx=(2, 6))
        ttk.Label(fila_centro, text="y").pack(side="left")
        ttk.Entry(fila_centro, textvariable=self.v_caja_y, width=7).pack(side="left", padx=(2, 6))
        self.l_lectura = ttk.Label(p, text="", wraplength=340, justify="left")
        self.l_lectura.pack(anchor="w", pady=8)
        self.l_pinchado = ttk.Label(p, text="Pincha en la imagen para ver sus coordenadas.", wraplength=330, justify="left")
        self.l_pinchado.pack(anchor="w", pady=(0, 6))
        ttk.Label(p, text="Guardar el camara.json en:").pack(anchor="w")
        fila2 = ttk.Frame(p)
        fila2.pack(anchor="w", fill="x")
        self.v_salida = tk.StringVar(value=salida)
        ttk.Entry(fila2, textvariable=self.v_salida, width=34).pack(side="left")
        ttk.Button(fila2, text="…", width=3, command=self._elegir_salida).pack(side="left", padx=4)
        fila3 = ttk.Frame(p)
        fila3.pack(anchor="w", pady=8)
        ttk.Button(fila3, text="Guardar todo", command=self._guardar_todo).pack(side="left")
        ttk.Button(fila3, text="Guardar solo la calibración", command=self._guardar).pack(side="left", padx=8)
        self.l_uso = ttk.Label(p, text="", wraplength=340, justify="left")
        self.l_uso.pack(anchor="w")

    # ---------------------------------------------------------------- utilidades
    def _pestana(self) -> int:
        return self.nb.index(self.nb.select())

    def decir(self, texto: str, error: bool = False) -> None:
        self._mensaje.set(texto)
        self.l_mensaje.configure(foreground="#b00000" if error else "#000000")

    def _lanzar(self, trabajo, al_acabar) -> None:
        """Corre `trabajo()` en un hilo; su resultado (o su excepción) llega a `al_acabar(resultado, error)` en el hilo de la ventana."""
        self._pendientes += 1
        self._hilos = [h for h in self._hilos if h.is_alive()]

        def corre():
            try:
                self._cola.put((al_acabar, trabajo(), None))
            except Exception as e:   # noqa: BLE001 - se enseña en la ventana
                self._cola.put((al_acabar, None, e))
        hilo = threading.Thread(target=corre, daemon=True)
        self._hilos.append(hilo)
        hilo.start()

    def _vaciar_cola(self) -> None:
        while True:
            try:
                al_acabar, resultado, error = self._cola.get_nowait()
            except queue.Empty:
                return
            self._pendientes -= 1
            al_acabar(resultado, error)

    # ---------------------------------------------------------------- lo que se recuerda
    @staticmethod
    def _numero(var, defecto: float | None, positivo: bool = False) -> float | None:
        """El número de un campo (con coma o punto). Si está vacío o no vale, `defecto`."""
        try:
            v = float(str(var.get()).strip().replace(",", "."))
        except (ValueError, tk.TclError):
            return defecto
        if v != v or v in (float("inf"), float("-inf")) or (positivo and v <= 0):
            return defecto
        return v

    def _leer_sesion(self) -> None:
        """Pasa a la sesión lo que hay en los campos (cada tick y antes de guardar). Lo que no vale se queda como estaba."""
        s, n = self.sesion, self._numero
        try:
            s.indice = min(max(int(self.v_indice.get()), 0), 9)
        except (ValueError, tk.TclError):
            pass
        t = self.asistente.tablero                                   # el tablero que ya se aplicó, no lo que se está tecleando
        s.columnas, s.filas, s.cuadro_mm = t.columnas, t.filas, t.cuadro_mm
        s.modo_posicion = self.v_modo.get()
        s.centro_x, s.centro_y, s.giro_tablero = n(self.v_cx, s.centro_x), n(self.v_cy, s.centro_y), n(self.v_giro, s.giro_tablero)
        s.toques = self.t_toques.get("1.0", "end").rstrip("\n")
        s.z_superficie = n(self.v_z, s.z_superficie)
        s.alto_caja = n(self.v_alto, s.alto_caja, True)
        s.largo_caja, s.ancho_caja = n(self.v_largo_real, None, True), n(self.v_ancho_real, None, True)
        s.caja_x, s.caja_y = n(self.v_caja_x, None), n(self.v_caja_y, None)
        s.area_min_px, s.lado_min_mm = n(self.v_area, s.area_min_px, True), n(self.v_lado, s.lado_min_mm, True)
        s.apertura_px = min(max(int(n(self.v_apertura, s.apertura_px, True)), 1), 51)
        s.cierre_px = min(max(int(n(self.v_cierre, s.cierre_px, True)), 1), 101)
        try:
            bajo = tuple(int(self.v_hsv[(k, 0)].get()) for k in range(3))
            alto = tuple(int(self.v_hsv[(k, 1)].get()) for k in range(3))
        except (ValueError, tk.TclError):
            return
        if (bajo, alto) != (tuple(s.hsv_bajo), tuple(s.hsv_alto)):
            s.poner_rango(bajo, alto)
            self.v_color.set(s.color)

    def _guardar_sesion(self) -> None:
        try:
            self._leer_sesion()
            self.sesion.guardar(self._ruta_sesion)
        except (OSError, tk.TclError):
            pass                                                     # no recordar no impide trabajar

    def _recuperar_calibracion(self) -> None:
        """Si la última vez se guardó una calibración, se recupera: se puede probar la detección sin repetirla."""
        ruta = Path(self.sesion.ultima_salida) if self.sesion.ultima_salida else None
        if ruta is None or not ruta.is_file():
            return
        try:
            modelo = self.asistente.usar_calibracion_de(ruta)
        except ValueError:
            return
        fecha = str(modelo.info.get("fecha", ""))[:10]
        self.decir(f"Calibración recuperada de {ruta.name}" + (f" (del {fecha})" if fecha else "")
                   + ": si has movido la cámara, repite la pestaña 3.")

    # ---------------------------------------------------------------- cámara
    def _tam_de_la_ventana(self) -> tuple[int, int]:
        try:
            return _tam(self.v_tam.get())
        except argparse.ArgumentTypeError:
            return self.sesion.tam

    def _indice(self) -> int:
        try:
            return min(max(int(self.v_indice.get()), 0), 9)
        except (ValueError, tk.TclError):
            return self.sesion.indice

    def _abrir_desde_la_ventana(self) -> None:
        self._abrir(None, self._indice(), "")

    def _abrir(self, proveedor, indice: int, url: str = "") -> None:
        if self.captura is not None:
            self.captura.cerrar()
            self.captura = None
        self._url_actual = url
        self._tam_entregado = None
        self.medidor.reiniciar()
        self._sin_caja = 0
        tam = self._tam_de_la_ventana()
        # con el móvil (por url) la resolución la decide el móvil: ni se compara con la pedida ni se recuerda como la de una cámara USB
        self._tam_pedido = None if (proveedor is not None or url) else tam
        if proveedor is None and url:
            self.decir("Conectando con la cámara del móvil…")
            self.update_idletasks()
        try:
            if proveedor is None:
                proveedor = abrir_camara_usb(int(indice), tam, None, url or None)
            self.captura = Captura(proveedor, self._pausa_captura)
        except ValueError as e:
            ayuda = "" if url else ". Prueba otro índice (¿Cuál es cuál?), cierra los programas que usen la cámara y mira el permiso de cámara de Windows."
            self.decir(f"{e}{ayuda}", True)
            return
        self.sesion.indice = int(indice)
        if self._tam_pedido is not None:
            self.sesion.tam = tam                                    # la url (el móvil) no pide resolución: no se recuerda la de otra cámara
        self._guardar_sesion()
        self.decir(f"Cámara del móvil ({_servidor(url)}) abierta." if url else f"Cámara {indice} abierta a {tam[0]}x{tam[1]}.")

    def _cual_es_cual(self) -> None:
        """Una ventana con la imagen de cada cámara y su número (cierra la actual un momento)."""
        from vision.ver_camara import listar_camaras, mosaico_de_camaras
        if self.captura is not None:
            self.captura.cerrar()
            self.captura = None
        halladas = listar_camaras()
        if not halladas:
            self.decir("Ninguna cámara abre (índices 0 a 4). ¿Está conectada? ¿La usa otro programa?", True)
            return
        mosaico = mosaico_de_camaras([i for i, _ in halladas])
        top = tk.Toplevel(self)
        top.title("Cámaras: elige el número")
        foto = tk.PhotoImage(data=a_ppm(mosaico))
        etiqueta = tk.Label(top, image=foto)
        etiqueta.image = foto
        etiqueta.pack()
        ttk.Label(top, text="El número de cada cámara está en su esquina. Ciérrala y escribe el número en «Cámara (índice)» y pulsa Abrir.",
                  wraplength=600).pack(pady=6)
        self.decir("Cámaras que abren: " + ", ".join(f"{i} ({w}x{h})" for i, (w, h) in halladas))

    def _avisar_resolucion(self, tam: tuple[int, int]) -> None:
        """La primera imagen (o la de después de cambiar de cámara): ¿es la resolución pedida y la de la calibración?"""
        partes = []
        if self._tam_pedido is not None and tam != tuple(self._tam_pedido):
            partes.append(f"Has pedido {self._tam_pedido[0]}x{self._tam_pedido[1]} y la cámara da {tam[0]}x{tam[1]}.")
        if self.asistente.tam is not None and tam != tuple(self.asistente.tam):
            partes.append(f"La calibración es de {self.asistente.tam[0]}x{self.asistente.tam[1]}: la cámara tiene que dar esa resolución "
                          "(elígela arriba) o hay que calibrar de nuevo.")
        if partes:
            self.decir(" ".join(partes), True)

    # ---------------------------------------------------------------- pestaña 1: tablero
    def _aplicar_tablero(self) -> bool:
        try:
            self.asistente.configurar_tablero(self.v_columnas.get(), self.v_filas.get(), float(self.v_cuadro.get().replace(",", ".")))
        except (ValueError, tk.TclError) as e:
            self.decir(f"Tablero no válido: {e}", True)
            return False
        self.l_aviso_tablero.configure(text=self.asistente.aviso_tablero)
        self._texto_papel()
        self.decir(f"Tablero de {self.asistente.tablero.columnas}x{self.asistente.tablero.filas} esquinas, cuadro de {self.asistente.tablero.cuadro_mm:g} mm.")
        self._actualizar_fotos()
        return True

    def _texto_papel(self) -> None:
        """Cuánto mide el tablero con su margen y en qué hoja cabe (a escala real)."""
        tab = self.asistente.tablero
        ancho, alto = medidas_hoja(tab)
        papel = papel_para(tab)
        if papel is None:
            texto, color = f"Con este tablero la hoja mediría {ancho:.0f} x {alto:.0f} mm: no cabe ni en un A3. Usa un cuadro menor o menos esquinas.", "#b00000"
        else:
            texto, color = f"Hoja a imprimir: {papel} apaisada ({ancho:.0f} x {alto:.0f} mm de tablero con margen).", "#000000"
        self.l_papel.configure(text=texto, foreground=color)

    def _guardar_tablero_para_imprimir(self) -> None:
        if not self._aplicar_tablero():
            return
        papel = papel_para(self.asistente.tablero)
        if papel is None:
            self.decir("Este tablero no cabe ni en una hoja A3: usa un cuadro menor o menos esquinas.", True)
            return
        ruta = filedialog.asksaveasfilename(title="Guardar el tablero", defaultextension=".pdf", initialfile=f"tablero_{papel}.pdf",
                                            filetypes=[("PDF (el mejor para imprimir)", "*.pdf"), ("PNG", "*.png")])
        if ruta:
            guardar_hoja(self.asistente.tablero, ruta, papel)
            self.decir(f"Tablero guardado en {ruta} (hoja {papel} apaisada): imprímelo al 100 % y mide un cuadro con una regla.")

    # ---------------------------------------------------------------- pestaña 2: intrínsecos
    def _actualizar_fotos(self) -> None:
        r = self.asistente.resumen()
        self.l_fotos.configure(text=f"Fotos: {r.n} de {r.recomendadas}   (zonas de la imagen: {r.celdas_cubiertas}/9, inclinadas: {r.inclinadas})")
        self.l_consejo.configure(text=r.consejo)

    def _guardar_foto(self) -> None:
        if self._guardando or self.captura is None:
            return
        frame = self.captura.ultimo()
        if frame is None:
            self.decir("La cámara aún no da imagen.", True)
            return
        self._guardando = True
        self.decir("Guardando la foto (detección precisa, un momento)...")
        self._lanzar(lambda: self.asistente.guardar_foto(frame), self._foto_guardada)

    def _foto_guardada(self, resultado, error) -> None:
        self._guardando = False
        self._t_ultima_foto = time.monotonic()
        if error is not None:
            self.decir(f"Error: {error}", True)
            return
        ok, motivo = resultado
        self.decir(motivo.capitalize() if ok else motivo, not ok)
        self._actualizar_fotos()

    def _quitar_ultima(self) -> None:
        self.decir("Última foto quitada." if self.asistente.quitar_ultima() else "No hay fotos.")
        self._actualizar_fotos()

    def _borrar_fotos(self) -> None:
        self.asistente.borrar_fotos()
        self.decir("Fotos borradas.")
        self._actualizar_fotos()

    def _calcular_intrinsecos(self) -> None:
        if self._aplicar_tablero() is False:
            return
        self.decir("Calculando los intrínsecos...")
        self._lanzar(self.asistente.calcular_intrinsecos, self._intrinsecos_calculados)

    def _intrinsecos_calculados(self, informe, error) -> None:
        if error is not None:
            self.decir(str(error), True)
            return
        veredicto = Asistente.veredicto_intrinsecos(informe.rms_px)
        self.l_resultado_int.configure(text=f"Error medio {informe.rms_px:.2f} píxeles con {informe.n_usadas} fotos: {veredicto}. "
                                            f"Imagen de {informe.tam[0]}x{informe.tam[1]}. Siguiente: pestaña 3.")
        self.decir(f"Intrínsecos calculados: {informe.rms_px:.2f} px ({veredicto}).", informe.rms_px >= 1.0)

    def _cargar_intrinsecos(self, ruta: str | None = None) -> None:
        ruta = ruta or filedialog.askopenfilename(title="camara.json anterior", filetypes=[("camara.json", "*.json")])
        if not ruta:
            return
        try:
            self.asistente.usar_intrinsecos_de(ruta)
        except ValueError as e:
            self.decir(str(e), True)
            return
        tam = self.asistente.tam
        self.l_resultado_int.configure(text=f"Se usan los intrínsecos de {Path(ruta).name} (imagen de {tam[0]}x{tam[1]}). Siguiente: pestaña 3.")
        self.decir(f"Intrínsecos cargados de {ruta}.")

    def _usar_fov(self) -> None:
        frame = self.captura.ultimo() if self.captura is not None else None
        if frame is None:
            self.decir("Abre la cámara primero.", True)
            return
        try:
            fov = float(self.v_fov.get().replace(",", "."))
            if not 20.0 <= fov <= 140.0:
                raise ValueError
        except ValueError:
            self.decir("El campo de visión son grados, entre 20 y 140.", True)
            return
        self.asistente.usar_campo_de_vision((frame.shape[1], frame.shape[0]), fov)
        self.l_resultado_int.configure(text=f"Se usa solo el campo de visión de {fov:g}° (sin distorsión: menos preciso). Siguiente: pestaña 3.")
        self.decir("Intrínsecos aproximados con el campo de visión.")

    def _fov_con_la_altura(self) -> None:
        """Calcula el campo de visión con el tablero a la vista y la altura de la cámara (de la lente al tablero) medida con una cinta."""
        frame = self.captura.ultimo() if self.captura is not None else None
        if frame is None:
            self.decir("Abre la cámara primero.", True)
            return
        altura = self._numero(self.v_altura_cam, None, True)
        if altura is None:
            self.decir("Escribe la altura de la cámara en mm (de la lente al tablero): por ejemplo 760 si está a 76 cm.", True)
            return
        try:
            fov = self.asistente.campo_de_vision_desde_altura(frame, altura)
        except ValueError as e:
            self.decir(str(e), True)
            return
        self.v_fov.set(f"{fov:.0f}")
        self.asistente.usar_campo_de_vision((frame.shape[1], frame.shape[0]), fov)
        self.l_resultado_int.configure(text=(f"Con la cámara a {altura:g} mm del tablero, el campo de visión sale de {fov:.0f}° y es el que se usa "
                                             "(sin distorsión: menos preciso que las fotos). Siguiente: pestaña 3 y calcula la posición otra vez."))
        self.decir(f"Campo de visión: {fov:.0f}°.")

    # ---------------------------------------------------------------- pestaña 3: posición
    def _escribir_resultado(self, texto: str) -> None:
        self.t_resultado_pos.configure(state="normal")
        self.t_resultado_pos.delete("1.0", "end")
        self.t_resultado_pos.insert("1.0", texto)
        self.t_resultado_pos.configure(state="disabled")

    def _calcular_posicion(self) -> None:
        if self._aplicar_tablero() is False:
            return
        frame = self.captura.ultimo() if self.captura is not None else None
        if frame is None:
            self.decir("Abre la cámara primero.", True)
            return
        en_casa = self.v_modo.get() == "casa"
        try:
            z = float(self.v_z.get().replace(",", "."))
            if en_casa:
                cx, cy, giro = (float(v.get().replace(",", ".")) for v in (self.v_cx, self.v_cy, self.v_giro))
                toques, validacion = self.asistente.toques_en_casa(cx, cy, giro)
            else:
                toques, validacion = parsear_toques(self.t_toques.get("1.0", "end"))
        except ValueError as e:
            self.decir(f"Datos no válidos: {e}", True)
            return
        self.decir("Calculando la posición de la cámara...")
        self._lanzar(lambda: self.asistente.calcular_posicion(frame, z, toques, validacion, en_casa=en_casa), self._posicion_calculada)

    def _posicion_calculada(self, resultado, error) -> None:
        if error is not None:
            self._escribir_resultado(str(error))
            self.decir(str(error), True)
            return
        modelo, inf = resultado
        o = modelo.posicion
        lineas = [f"Cámara en la base: x {o[0]:.0f}, y {o[1]:.0f}, z {o[2]:.0f} mm.",
                  f"Reproyección del tablero: {inf.rms_px:.2f} px.",
                  f"Puntos del ajuste: {inf.rms_toques_mm:.2f} mm."]
        if inf.rms_validacion_mm is not None:
            lineas.append(f"VALIDACIÓN: error {inf.rms_validacion_mm:.2f} mm (máximo {inf.max_validacion_mm:.2f}).")
        lineas.append(f"Criterio: {inf.criterio.upper()} (objetivo < 2 mm, aceptable < 5 mm).")
        lineas += [f"AVISO: {a}" for a in inf.avisos]
        self._escribir_resultado("\n".join(lineas))
        self.decir(f"Posición calculada: {inf.criterio}." + (" Repite con el tablero bien tendido y entero." if inf.criterio == "repetir" else
                                                              " Pasa a la pestaña 4 para ajustar el color de la caja."), inf.criterio == "repetir")

    # ---------------------------------------------------------------- pestaña 4: detección
    def _poner_deslizadores(self) -> None:
        s = self.sesion
        for k in range(3):
            self.v_hsv[(k, 0)].set(s.hsv_bajo[k])
            self.v_hsv[(k, 1)].set(s.hsv_alto[k])
        self.v_color.set(s.color)

    def _elegir_color(self) -> None:
        self.sesion.poner_color(self.v_color.get())
        self._poner_deslizadores()

    def _deshacer_cuentagotas(self) -> None:
        if self._rango_anterior is None:
            self.decir("No hay cuentagotas que deshacer.")
            return
        self.sesion.poner_rango(*self._rango_anterior)
        self._rango_anterior = None
        self._poner_deslizadores()
        self.decir("Rango de color anterior recuperado.")

    def _cuentagotas(self, ev) -> None:
        frame = self._frame_de_trabajo()
        if frame is None:
            return
        ancho = frame.shape[1]
        x = (ev.x / self._escala) % ancho if self._escala > 0 else 0.0     # la imagen y la máscara son dos mitades iguales: vale pinchar en cualquiera
        y = ev.y / self._escala if self._escala > 0 else 0.0
        try:
            bajo, alto = lab.rango_hsv_desde_clic(frame, x, y)
        except ValueError as e:
            self.decir(f"Cuentagotas: {e}", True)
            return
        self._rango_anterior = (tuple(self.sesion.hsv_bajo), tuple(self.sesion.hsv_alto))
        self.sesion.poner_rango(bajo, alto)
        self._poner_deslizadores()
        self.decir(f"Cuentagotas: H {bajo[0]}-{alto[0]}, S {bajo[1]}-{alto[1]}, V {bajo[2]}-{alto[2]}. Mira la máscara: si falta caja, abre el rango.")

    # ---------------------------------------------------------------- pestaña 5: probar y guardar
    def _pinchar(self, ev) -> None:
        pestana = self._pestana()
        if pestana == TAB_DETECCION:
            self._cuentagotas(ev)
            return
        modelo = self.asistente.modelo
        if modelo is None or pestana != TAB_PROBAR:
            return
        px = np.array([[ev.x / self._escala, ev.y / self._escala]])
        try:
            z = float(self.v_z.get().replace(",", "."))
            x, y = modelo.pixel_a_plano(px, z)[0]
        except ValueError as e:
            self.l_pinchado.configure(text=f"No se puede medir ahí: {e}")
            return
        self.l_pinchado.configure(text=f"Ese punto está en x = {x:.0f} mm, y = {y:.0f} mm del robot (a z = {z:g} mm).")

    def _elegir_salida(self) -> None:
        ruta = filedialog.asksaveasfilename(title="Guardar la calibración", defaultextension=".json", initialfile=Path(self.v_salida.get()).name,
                                            filetypes=[("camara.json", "*.json")])
        if ruta:
            self.v_salida.set(ruta)

    def _guardar(self) -> None:
        try:
            ruta = self.asistente.guardar(self.v_salida.get())
        except (ValueError, OSError) as e:
            self.decir(str(e), True)
            return
        tam = self.asistente.tam
        self.sesion.ultima_salida = str(ruta)
        self._guardar_sesion()
        self.l_uso.configure(text=(f"Guardada en {ruta} ({tam[0]}x{tam[1]}). Úsala en la celda poniendo en el JSON de la celda "
                                   f"camara.calibracion = esa ruta y origen.tam = [{tam[0]}, {tam[1]}]; y para verla: "
                                   f"python -m vision.ver_camara --calibracion {ruta} --z {self.v_z.get()}"), foreground="#000000")
        self.decir(f"Calibración guardada en {ruta}.")

    def _guardar_todo(self) -> None:
        """camara_lab.json y la sección camara de config_celda_lab.json, con copia de lo anterior (ver `laboratorio.guardar_todo`)."""
        self._leer_sesion()
        try:
            g = lab.guardar_todo(self.asistente, self.sesion, self._tam_entregado, self.v_salida.get().strip() or None, self._ruta_config,
                                 desde_url=bool(self._url_actual))
        except (ValueError, OSError) as e:
            self.decir(str(e), True)
            self.l_uso.configure(text=str(e), foreground="#b00000")
            return
        self._guardado = True
        self.sesion.ultima_salida = str(g.camara_json)
        self._guardar_sesion()
        lineas = [f"Guardado: {g.camara_json} y la sección «camara» de {g.config}.",
                  f"Valores usados: superficie z = {self.sesion.z_superficie:g} mm, alto de la caja {self.sesion.alto_caja:g} mm, "
                  f"tablero en ({self.sesion.centro_x:g}, {self.sesion.centro_y:g}) mm" + (" (puesto en casa)." if self.sesion.modo_posicion == "casa" else ".")]
        if g.copias:
            lineas.append("Copia de lo anterior: " + ", ".join(c.name for c in g.copias) + ".")
        lineas += [f"AVISO: {a}" for a in g.avisos]
        self.l_uso.configure(text="\n".join(lineas), foreground="#b36b00" if g.avisos else "#007000")
        self.decir("Todo guardado." + (" Hay avisos: léelos abajo." if g.avisos else ""), bool(g.avisos))

    # ---------------------------------------------------------------- imagen en vivo
    def _detectar(self, frame: np.ndarray, pestana: int) -> None:
        """Lanza (si no hay otra en marcha) la detección que toca en esta pestaña: el tablero (2 y 3) o las cajas y su máscara (4 y 5)."""
        if self._detectando or time.monotonic() - self._t_deteccion < PERIODO_DETECCION_S:
            return
        self._detectando = True
        self._t_deteccion = time.monotonic()
        if pestana in (TAB_DETECCION, TAB_PROBAR):
            z, alto = self._numero(self.v_z, None), self._numero(self.v_alto, None, True)
            if z is None or alto is None:
                self._detectando = False
                return
            params, modelo = self.sesion.params_deteccion(), self.asistente.modelo
            self._lanzar(lambda: lab.deteccion_en_vivo(frame, params, modelo, z, alto), self._cajas_detectadas)
        elif pestana in (TAB_TABLERO, TAB_CAMARA, TAB_POSICION):
            self._lanzar(lambda: self.asistente.esquinas_rapidas(frame), self._tablero_detectado)
        else:
            self._detectando = False

    def _cajas_detectadas(self, resultado, error) -> None:
        self._detectando = False
        if error is not None:
            self._dets, self._elegida, self._aviso_caja, self._mascara, self._error_deteccion = [], None, "", None, str(error)
            return
        self._error_deteccion = ""
        self._mascara, self._dets = resultado
        self._elegida = lab.caja_elegida(self._dets)                 # una sola: las demás manchas (o las cortadas por el borde) no se usan
        if self._elegida is not None:
            self._aviso_caja = "1 caja" + (f" ({len(self._dets) - 1} mancha(s) mas ignorada(s))" if len(self._dets) > 1 else "")
        elif self._dets:
            self._aviso_caja = "la caja toca el borde de la imagen: muevela hacia el centro"
        else:
            self._aviso_caja = "no veo ninguna caja"
        if self._elegida is not None:
            self._sin_caja = 0
            self.medidor.anadir(self._elegida)
        else:                                                        # se quitó la caja: pasado un momento, la lectura de antes ya no vale
            self._sin_caja += 1
            if self._sin_caja >= SIN_CAJA_PARA_BORRAR:
                self.medidor.reiniciar()

    def _tablero_detectado(self, esq, error) -> None:
        self._detectando = False
        esq = None if error is not None else esq
        if esq is not None and self._ultima_esq is not None and float(np.max(np.linalg.norm(esq - self._ultima_esq, axis=1))) < ESTABLE_PX:
            self._estable += 1
        else:
            self._estable = 0
        self._ultima_esq, self._esq_vivas = esq, esq
        if (self.v_auto.get() and self._pestana() == TAB_CAMARA and esq is not None and self._estable >= ESTABLE_VECES and not self._guardando
                and time.monotonic() - self._t_ultima_foto > ESPERA_TRAS_FOTO_S):
            self._estable = 0
            self._guardar_foto()

    def _vista(self, frame: np.ndarray, pestana: int) -> np.ndarray:
        vista = frame.copy()
        if pestana in (TAB_TABLERO, TAB_CAMARA, TAB_POSICION):
            t = self.asistente.tablero
            if self._esq_vivas is not None:
                cv2.drawChessboardCorners(vista, (t.columnas, t.filas), self._esq_vivas.astype(np.float32).reshape(-1, 1, 2), True)
                dibujar_leyenda(vista, self._esq_vivas, t, numerar=(pestana == TAB_POSICION and self.v_modo.get() == "robot"))
                nivel, aviso_tamano = calidad_tamano(tamano_cuadro_px(self._esq_vivas, t))
                texto, color = "tablero detectado" + (" (quieto)" if self._estable >= ESTABLE_VECES else ""), VERDE
                segunda, color2 = ascii_cv(aviso_tamano), COLOR_TAMANO[nivel]
            else:
                texto, color = f"no veo el tablero entero ({t.columnas}x{t.filas} esquinas)", ROJO
                segunda, color2 = "entero, plano, sin brillos y con cuadros de 12 px o mas (si no, acercalo o usa el A3)", AMARILLO
            for linea, col, y, esc in ((texto, color, 30, 0.9), (segunda, color2, 62, 0.65)):
                cv2.putText(vista, linea, (12, y), cv2.FONT_HERSHEY_SIMPLEX, esc, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(vista, linea, (12, y), cv2.FONT_HERSHEY_SIMPLEX, esc, col, 2, cv2.LINE_AA)
        elif pestana in (TAB_DETECCION, TAB_PROBAR):
            if self.asistente.modelo is None:
                aviso = ("sin calibrar: se ve la mascara, no las medidas en mm" if pestana == TAB_DETECCION else "calcula antes la posicion (pestana 3)")
                cv2.putText(vista, aviso, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, ROJO, 2, cv2.LINE_AA)
            elif self._elegida is not None and (pestana == TAB_DETECCION or self.v_marcar.get()):
                lectura = self.medidor.lectura()
                textos = None
                if lectura is not None and lectura.n >= 2:             # los números de la imagen son la mediana: no bailan como los de un solo fotograma
                    textos = (f"{lectura.largo:.0f}x{lectura.ancho:.0f}x{lectura.alto:.0f} giro {lectura.giro:.0f}", f"{lectura.x:.0f},{lectura.y:.0f} mm")
                vista = dibujar(vista, [self._elegida], self._elegida, textos_elegida=textos)
            if self.asistente.modelo is not None and self._aviso_caja:
                nivel = VERDE if self._elegida is not None else (NARANJA if self._dets else ROJO)
                for color, grosor in (((0, 0, 0), 4), (nivel, 2)):
                    cv2.putText(vista, ascii_cv(self._aviso_caja), (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, grosor, cv2.LINE_AA)
            if self._congelado is not None:
                texto = "IMAGEN CONGELADA"
                alto_v = vista.shape[0]
                cv2.putText(vista, texto, (12, alto_v - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(vista, texto, (12, alto_v - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.8, AMARILLO, 2, cv2.LINE_AA)
            if pestana == TAB_DETECCION:
                mascara = self._mascara if self._mascara is not None else np.zeros(frame.shape[:2], np.uint8)
                vista = lab.lado_a_lado(vista, mascara, self._dets, self._elegida)
        return vista

    def _refrescar_estado(self) -> None:
        """El estado de la calibración, lo que toca hacer y lo que lee el programa: las etiquetas que se ven en todas las pestañas."""
        self._leer_sesion()
        firma = (self.sesion.z_superficie, self.sesion.alto_caja, tuple(self.sesion.hsv_bajo), tuple(self.sesion.hsv_alto), self.sesion.area_min_px,
                 self.sesion.lado_min_mm, self.sesion.apertura_px, self.sesion.cierre_px, id(self.asistente.modelo))
        if firma != self._firma:                                     # algo que cambia la medida: la mediana de antes ya no vale, ni lo guardado
            self._firma = firma
            self.medidor.reiniciar()
            self._guardado = False
        e = lab.estado_calibracion(self.asistente)
        lectura = self.medidor.lectura()
        err = lab.errores(lectura, self.sesion.real())
        if self.asistente.modelo is None:
            lineas = ["Sin calibrar todavía: la máscara se ve, pero las medidas en mm no salen hasta calcular la posición de la cámara (pestaña 3)."]
        else:
            lineas = lab.texto_lectura(lectura, err)
        if self._error_deteccion:
            lineas.append(f"Error en la detección: {self._error_deteccion}")
        texto_lectura = "\n".join(lineas)
        color_lectura = "#000000" if err is None else (COLOR_NIVEL["ok"] if err.ok else COLOR_NIVEL["mal"])
        siguiente = "Siguiente: " + lab.siguiente_paso(self.asistente, self.asistente.n_fotos, self._tam_entregado is not None, lectura, self._guardado)
        visto = (f"CALIBRACIÓN {e.etiqueta}. {e.detalle}", e.nivel, texto_lectura + color_lectura, siguiente)
        if visto == self._visto:
            return
        self._visto = visto
        self.l_estado.configure(text=visto[0], foreground=COLOR_NIVEL[e.nivel])
        self.l_siguiente.configure(text=siguiente)
        for etiqueta in (self.l_lectura, self.l_lectura_det):
            etiqueta.configure(text=texto_lectura, foreground=color_lectura)

    # ---------------------------------------------------------------- imagen fija
    def _frame_de_trabajo(self) -> np.ndarray | None:
        """La imagen sobre la que se trabaja: la congelada, si la hay, y si no la última de la cámara."""
        return self._congelado if self._congelado is not None else self._ultimo_frame

    def _congelar_o_soltar(self) -> None:
        if self._congelado is not None:
            self._soltar()
            return
        if self._ultimo_frame is None or self._pestana() not in (TAB_DETECCION, TAB_PROBAR):
            return
        self._congelado = self._ultimo_frame.copy()
        self._dets, self._elegida, self._aviso_caja = [], None, ""
        self.medidor.reiniciar()
        self._actualizar_boton_congelar(self._pestana())
        self.decir("Imagen congelada: ya no se mueve nada. Ajusta el color o mira la lectura con calma; «Volver al vivo» la suelta.")

    def _soltar(self) -> None:
        self._congelado = None
        self._dets, self._elegida, self._aviso_caja = [], None, ""
        self.medidor.reiniciar()
        self._actualizar_boton_congelar(self._pestana())

    def _actualizar_boton_congelar(self, pestana: int) -> None:
        sirve = pestana in (TAB_DETECCION, TAB_PROBAR)
        if self._congelado is not None:
            texto, estado, nota = "Volver al vivo", "normal", "Imagen fija: las medidas no cambian. Pulsa «Volver al vivo» para ver la cámara otra vez."
        elif sirve:
            texto, estado, nota = "Congelar imagen", "normal", "Pon la caja, pulsa «Congelar imagen» y la lectura se queda fija."
        else:
            texto, estado, nota = "Congelar imagen", "disabled", "(se congela en las pestañas 4 y 5)"
        if (str(self.b_congelar.cget("text")), str(self.b_congelar.cget("state")), self.l_congelado.cget("text")) != (texto, estado, nota):
            self.b_congelar.configure(text=texto, state=estado)
            self.l_congelado.configure(text=nota)

    def _tick(self) -> None:
        try:
            self._vaciar_cola()
            if self.captura is not None:
                if self.captura.error:
                    self.decir(f"La cámara falla: {self.captura.error}", True)
                    self.captura.cerrar()
                    self.captura = None
                else:
                    frame = self.captura.ultimo()
                    if frame is not None:
                        self._ultimo_frame = frame
                        tam = (frame.shape[1], frame.shape[0])
                        if tam != self._tam_entregado:
                            self._tam_entregado = tam
                            self._avisar_resolucion(tam)
                        pestana = self._pestana()
                        if self._congelado is not None and pestana not in (TAB_DETECCION, TAB_PROBAR):
                            self._soltar()                                   # solo se congela en las pestañas 4 y 5: en las demás hace falta la imagen en vivo
                        self._actualizar_boton_congelar(pestana)
                        if self._congelado is not None:
                            frame = self._congelado
                        self._detectar(frame, pestana)
                        self._mostrar(self._vista(frame, pestana))
                        pedida = "" if self._tam_pedido is None or tuple(self._tam_pedido) == tam else f" (pedida {self._tam_pedido[0]}x{self._tam_pedido[1]})"
                        self.l_resolucion.configure(text=f"imagen de {tam[0]}x{tam[1]}{pedida}")
            self._refrescar_estado()
            if self._pestana() == TAB_CAMARA:
                self._actualizar_fotos()
        finally:
            if self.winfo_exists():
                self.after(TICK_MS, self._tick)

    def _mostrar(self, bgr: np.ndarray) -> None:
        alto, ancho = bgr.shape[:2]
        ancho_lienzo, alto_lienzo = max(self.canvas.winfo_width(), ANCHO_MAX), max(self.canvas.winfo_height(), ALTO_MAX)
        self._escala = min(ancho_lienzo / ancho, alto_lienzo / alto, 1.0)
        if self._escala < 1.0:
            bgr = cv2.resize(bgr, (round(ancho * self._escala), round(alto * self._escala)), interpolation=cv2.INTER_AREA)
        self._foto_tk = tk.PhotoImage(data=a_ppm(bgr))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self._foto_tk, anchor="nw")

    def cerrar(self) -> None:
        self._guardar_sesion()
        for h in self._hilos:                                  # una detección a medias al salir (OpenCV en un hilo suelto) tumba el programa al cerrar
            h.join(timeout=3.0)
        if self.captura is not None:
            self.captura.cerrar()
            self.captura = None
        self.destroy()


def _tam(texto: str) -> tuple[int, int]:
    try:
        ancho, alto = (int(v) for v in texto.lower().split("x"))
        return ancho, alto
    except ValueError:
        raise argparse.ArgumentTypeError(f"el tamaño se escribe ancho x alto, por ejemplo 1280x720 (y es {texto!r})") from None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--indice", type=int, default=None, help="cámara que se abre al empezar (por defecto, la de la última vez; se cambia en la ventana)")
    ap.add_argument("--url", default="", help="en vez de una cámara USB, el móvil: la página propia (https://servidor/c/clave) o el vídeo de una app (la URL que dé)")
    ap.add_argument("--tam", type=_tam, default=None, help="resolución pedida a la cámara (por defecto, la de la última vez; la misma que usará la celda)")
    ap.add_argument("--salida", default=None, help="dónde se guarda el camara.json (por defecto, el último guardado o celda/camara_lab.json)")
    ap.add_argument("--config", default=None, help="el JSON de la celda cuya sección camara se actualiza con «Guardar todo» (por defecto celda/config_celda_lab.json)")
    ap.add_argument("--columnas", type=int, default=None)
    ap.add_argument("--filas", type=int, default=None)
    ap.add_argument("--cuadro", type=float, default=None, help="lado del cuadro del tablero en mm (el que mides en tu impresión)")
    args = ap.parse_args(argv)
    try:
        app = App(None, args.indice, args.tam, args.salida, args.columnas, args.filas, args.cuadro, url=args.url, ruta_config=args.config)
    except tk.TclError as e:
        print(f"No puedo abrir la ventana: {e}")
        return 2
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
