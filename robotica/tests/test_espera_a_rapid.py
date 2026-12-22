"""El PC espera a que RAPID (T_COM) se conecte al puente: mientras espera dice por que, para que no parezca que se ha colgado (el 22-dic-2026 «se queda
asi» era el estado normal), y al arrancar dice con que configuracion va (con o sin camara)."""
import pytest

from celda import avisos, rapid_puente
from celda.config import cargar
from celda.percepcion import Caja, FuenteCsv, FuenteFija
from celda.rapid_puente import RapidPorPuente
from test_celda_caja_fija import RAIZ, _json


class _ClienteFalso:
    """Contesta lo que se le diga, una respuesta por pregunta; con la ultima se queda."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)

    def rapid_estado(self):
        return self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]


def _espera(monkeypatch, espera_s, *respuestas, aviso_cada=30.0):
    monkeypatch.setattr(rapid_puente, "PAUSA_S", 0.001)
    monkeypatch.setattr(rapid_puente, "AVISO_CADA_S", aviso_cada)
    rapid = RapidPorPuente("127.0.0.1", 7001, espera_s)
    rapid._c = _ClienteFalso(*respuestas)
    return rapid


def test_mientras_espera_a_t_com_lo_dice_una_vez_y_sigue_cuando_conecta(monkeypatch, capsys):
    rapid = _espera(monkeypatch, 5.0, *([{"ok": True, "conectado": False}] * 5 + [{"ok": True, "conectado": True}]))
    rapid.esperar_cliente()
    salida = capsys.readouterr().out
    assert salida.count("El puente esta en marcha. Falta que RAPID (T_COM) se conecte a el: Reset y Play en T_ROB1 y en T_COM (espero hasta 5 s).") == 1
    assert "Sigo esperando" not in salida                                           # el recordatorio es cada 30 s, no en cada intento


def test_si_tarda_recuerda_cuanto_queda_y_que_mirar(monkeypatch, capsys):
    rapid = _espera(monkeypatch, 5.0, *([{"ok": True, "conectado": False}] * 4 + [{"ok": True, "conectado": True}]), aviso_cada=0.0)
    rapid.esperar_cliente()
    salida = capsys.readouterr().out
    assert salida.count("Sigo esperando a RAPID (T_COM), quedan") >= 2
    assert "ipPC tiene que ser la IP de este portatil" in salida and "Event Log" in salida and salida.isascii()


def test_si_el_puente_no_esta_no_dice_que_falta_t_com_y_si_nunca_conecta_se_acaba_con_el_motivo(monkeypatch, capsys):
    rapid = _espera(monkeypatch, 0.05, {"ok": True, "conectado": False})
    with pytest.raises(TimeoutError, match="RAPID no se ha conectado en 0.05 s: el puente esta en marcha pero RAPID aun no se ha conectado"):
        rapid.esperar_cliente()
    sin_puente = _espera(monkeypatch, 0.05)
    sin_puente._c = type("Caido", (), {"rapid_estado": lambda self: (_ for _ in ()).throw(ConnectionRefusedError("rechazada"))})()
    with pytest.raises(TimeoutError, match="no llego al puente EGM"):
        sin_puente.esperar_cliente()
    assert "(aun no llego al puente EGM" in capsys.readouterr().out


def test_la_primera_linea_dice_si_va_con_camara_sin_camara_o_en_simulacion(tmp_path):
    fija = cargar(RAIZ / "celda" / "config_celda_lab_fija.json")
    linea = avisos.linea_configuracion(r"celda\config_celda_lab_fija.json", fija, FuenteFija(Caja(*fija.caja_fija)))
    assert linea.startswith(r"Configuracion: celda\config_celda_lab_fija.json -> SIN CAMARA: la caja es siempre la fija del JSON") and "no se abre ninguna camara" in linea
    con = cargar(_json(tmp_path))
    linea = avisos.linea_configuracion("config.json", con, object())
    assert linea.startswith("Configuracion: config.json -> CON CAMARA (") and "calibracion" in linea
    simulada = cargar(RAIZ / "celda" / "config_celda.json")
    assert avisos.linea_configuracion("config_celda.json", simulada, object()).endswith("SIMULACION: las cajas salen de caja.csv")
    assert linea.isascii()
