"""El parte semanal de la revista (qué falla, de dónde salen las fotos, qué hace falta) y la resistencia de la lectura de X."""
import datetime as dt
import urllib.error

import mercado as m
import revista_semanal as rv
import tendencia_prenda as tp

AHORA = dt.datetime(2026, 12, 28, 12, 0, tzinfo=dt.timezone.utc)   # lunes


def fuente(tipo, ref):
    return {"tipo": tipo, "valor": ref, "referente": ref, "estilo": "urbano", "mercado": "US"}


def apunte(s, **extra):
    return tp.sid_fuente(s), {"referente": s["referente"], "tipo": s["tipo"], "ultima": "2026-12-28T06:00:00+00:00", **extra}


def fotos(fuente_, n, cuando):
    return {f"{fuente_}{cuando}{i}": {"fuente": fuente_, "capturada": cuando, "referente": "a"} for i in range(n)}


def test_la_semana_es_la_del_calendario_y_no_repite_la_segunda_pasada_del_lunes_anterior():
    datos = {**fotos("x", 3, "2026-12-28T03:00:00+00:00"), **fotos("x", 5, "2026-12-21T13:00:00+00:00"),
             "d": {"fuente": "x", "capturada": "2026-12-28T03:00:00+00:00", "descartada": "repetida"}}
    s = fuente("x", "a")
    p = rv.parte_semana(datos, dict([apunte(s)]), [s], {}, [], AHORA)
    x = p["filas"][0]
    assert (x["nuevas"], x["anterior"], x["total"], p["nuevas"], p["total"]) == (3, 5, 8, 3, 8)
    assert p["problemas"] == [] and p["peticiones"] == []
    assert "todo en orden" in rv.bloque_estado(p).lower()


def test_dice_lo_que_falla_y_lo_que_hace_falta():
    xs = [fuente("x", "uno"), fuente("x", "dos")]
    reddit, ig = fuente("reddit", "streetwear"), fuente("instagram", "marca")
    estado = dict([apunte(xs[0], error="ValueError: no"), apunte(xs[1]), apunte(reddit, error="viejo"), apunte(ig, error="ValueError: Meta: API access blocked")])
    antes = {k: v for d in ("2026-12-21", "2026-12-14", "2026-12-07", "2026-11-30") for k, v in fotos("x", 40, d + "T06:00:00+00:00").items()}
    datos = {**antes, **fotos("x", 4, "2026-12-28T03:00:00+00:00")}
    p = rv.parte_semana(datos, estado, xs + [reddit, ig], {"modelo": "El modelo grande falló."}, ["Decide una cosa."], AHORA)
    texto = "\n".join(p["problemas"])
    assert "X: 1 de 2 fuentes no han respondido (uno)" in texto
    assert "4 fotos nuevas, cuando lo normal venía siendo unas 40" in texto
    assert "Reddit" in texto and "cerró" in texto and "El modelo grande falló." in texto
    assert any("developers.facebook.com" in x for x in p["peticiones"]) and "Decide una cosa." in p["peticiones"]
    assert {f["nombre"]: f["responden"] for f in p["filas"]}["X"] == 1
    assert "Qué necesito de ti:" in rv.texto_estado(p)


def test_cuentas_que_no_son_profesionales_piden_decision():
    s = fuente("instagram", "particular")
    p = rv.parte_semana({}, dict([apunte(s, sin_lectura=True, motivo="no es una cuenta profesional pública (o no existe)")]), [s], {}, [], AHORA)
    assert any("particular" in x for x in p["peticiones"])
    assert p["problemas"][0].startswith("Esta semana no ha entrado ninguna foto nueva")


def test_x_si_la_direccion_normal_falla_prueba_la_de_respuestas_y_solo_se_queda_con_lo_propio(monkeypatch):
    pedidas = []

    def falso(url, espera=25):
        pedidas.append(url)
        if "with_replies" not in url:
            raise urllib.error.HTTPError(url, 500, "x", None, None)
        return {"results": [{"id": "1", "author": {"screen_name": "Yo"}}, {"id": "2", "author": {"screen_name": "otro"}},
                            {"id": "3", "author": {"screen_name": "yo"}, "replying_to": {"status": "9"}}]}

    monkeypatch.setattr(m, "pedir_json", falso)
    assert [p["id"] for p in m.posts_x("yo", esperas=(0,))["results"]] == ["1"]
    assert len(pedidas) == 2


def test_reintenta_solo_las_de_x_que_fallaron_y_para_cuando_responden(monkeypatch):
    cfg = [fuente("x", "a"), fuente("x", "b"), fuente("noticias", "c")]
    estado = dict([apunte(cfg[0], error="no"), apunte(cfg[1]), apunte(cfg[2], error="no")])
    llamadas, reloj = [], [1000.0]
    monkeypatch.setitem(tp.COSECHA, "x", lambda s, f, **o: llamadas.append((s["valor"], o)) or ({}, {}))
    monkeypatch.setattr(tp, "filtrar_nuevas", lambda f, n: (0, 0, 0))
    monkeypatch.setattr(tp, "guardar", lambda *a: None)
    tp.reintentar_x(cfg, {}, estado, dormir=lambda s: reloj.__setitem__(0, reloj[0] + s), reloj=lambda: reloj[0])
    assert llamadas == [("a", {"esperas": (0, 5)})] and 1800 <= reloj[0] <= 1830


def test_reddit_cerrado_no_se_pide(monkeypatch):
    s, estado = fuente("reddit", "streetwear"), {}
    monkeypatch.setitem(tp.COSECHA, "reddit", lambda *a: (_ for _ in ()).throw(AssertionError("no debe pedirse")))
    monkeypatch.setattr(tp, "guardar", lambda *a: None)
    tp.cosechar_fuente(s, {}, estado)
    assert estado[tp.sid_fuente(s)]["cerrada"] and "error" not in estado[tp.sid_fuente(s)]
