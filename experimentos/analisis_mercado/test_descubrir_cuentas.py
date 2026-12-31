"""Pruebas sin red del descubridor de cuentas."""
import json
from datetime import datetime, timezone

import numpy as np
import pytest

import descubrir_cuentas as dc
import revista_semanal as rs
import sincronizar_nube as sn
import tendencia_prenda as tp

AHORA = datetime(2027, 1, 3, 16, tzinfo=timezone.utc)


def test_cuentas_de_articulo_y_menciones():
    doc = ('<blockquote><a href="https://www.instagram.com/p/ABC/">Una publicación compartida de Ana (&#064;ana.viste)</a></blockquote>'
           '<a href="https://www.instagram.com/Pepe_Moda/">x</a> <a href="https://www.instagram.com/reel/xyz">r</a> <a href="https://instagram.com/zara_kids?hl=es">k</a>')
    assert dc.cuentas_de_articulo(doc) == {"ana.viste", "pepe_moda"}
    assert dc.menciones([{"media_caption": "look de @Marca.Uno y @yo. correo hola@dominio.com"}], "yo") == {"marca.uno"}


def test_articulos_de_rss_y_atom():
    assert dc.articulos_de("<rss><item><title>a</title><link>https://a.es/1</link></item></rss>") == ["https://a.es/1"]
    assert dc.articulos_de('<feed><entry><title>a</title><link rel="alternate" href="https://a.es/2"/></entry></feed>') == ["https://a.es/2"]
    assert dc.pedir_texto("file:///etc/passwd") == ""


def test_estilo_por_parecido_solo_con_cuentas_elegidas_a_mano():
    a, b = np.eye(512)[0], np.eye(512)[1]
    fotos = {f"u{i}": {"referente": "u1", "estilo": "urbano"} for i in range(5)} | {f"g{i}": {"referente": "g1", "estilo": "geek"} for i in range(5)}
    fotos |= {f"x{i}": {"referente": "nueva_sola", "estilo": "lujo"} for i in range(5)}
    emb = {k: (a if k[0] == "u" else b) for k in fotos}
    c = dc.centroides(fotos, emb, {"u1", "g1"})
    assert set(c) == {"urbano", "geek"}
    estilo, margen = dc.estilo_de(np.array([b, b]), c)
    assert estilo == "geek" and margen > 0.9


def test_elegir_una_por_estilo():
    aptas = {"a": {"estilo": "urbano", "donde": ["x", "y"], "margen": 0.01}, "b": {"estilo": "urbano", "donde": ["x"], "margen": 0.03},
             "c": {"estilo": "geek", "donde": ["x"], "margen": 0.001}}
    assert dc.elegir(aptas) == {"urbano": "a", "geek": "c"}


def test_podar_quita_las_que_no_dan_fotos():
    estado = {"cuentas": [{"usuario": "vacia", "alta": "2026-12-01"}, {"usuario": "buena", "alta": "2026-12-01"}, {"usuario": "reciente", "alta": "2027-01-02"}], "bajas": []}
    fotos = {"ig_1": {"referente": "buena", "fuente": "instagram"}}
    bajas = dc.podar(estado, fotos, AHORA.date())
    assert [b["usuario"] for b in bajas] == ["vacia"]
    assert [c["usuario"] for c in estado["cuentas"]] == ["buena", "reciente"]


def test_ejecutar_anade_una_por_estilo_y_la_semanal_la_lee(tmp_path, monkeypatch):
    monkeypatch.setattr(tp, "TD", tmp_path)
    monkeypatch.setattr(tp, "FOTOS", tmp_path / "fotos.json")
    fuentes = tmp_path / "f.json"
    fuentes.write_text(json.dumps({"fuentes": [{"referente": "vieja", "estilo": "urbano", "mercado": "ES", "tipo": "instagram", "valor": "vieja"}]}), encoding="utf-8")
    monkeypatch.setattr(tp, "FUENTES", fuentes)
    monkeypatch.setenv("META_IG_TOKEN", "x")
    cands = {n: {"donde": {"m"}, "veces": 1, "mercado": "ES", "origen": "revista"} for n in ("urb_uno", "urb_dos", "geek_uno", "mala", "vieja")}

    def evaluar_(h, *a, **k):
        if h == "mala":
            return None, "publica poco", {}
        estilo = "geek" if h.startswith("geek") else "urbano"
        return {"usuario": h, "estilo": estilo, "margen": 0.05, "seguidores": 9000, "publicaciones_30d": 5, "fotos_ropa": "6 de 8", "ejemplos": [], "miniaturas": []}, "", {}

    def lanzar():
        return dc.ejecutar(AHORA, revistas=lambda abrir: (cands, []), evaluar_=evaluar_, preparar=lambda t, i: (["x"], "1", "persona", ""),
                           leer=lambda *a, **k: ([], {}), centros={"urbano": 1, "geek": 2})

    estado = lanzar()
    assert sorted(c["usuario"] for c in estado["cuentas"]) == ["geek_uno", "urb_dos"]
    assert list(estado["reserva"]) == ["urb_uno"] and "mala" in estado["vistas"] and "clasico" in estado["ultima"]["sin"]
    leidas = tp.leer_fuentes()
    assert [s["valor"] for s in leidas] == ["vieja", "geek_uno", "urb_dos"] or sorted(s["valor"] for s in leidas) == ["geek_uno", "urb_dos", "vieja"]
    asunto, texto, doc, _ = dc.componer(json.loads(dc.correo_fichero().read_text(encoding="utf-8")))
    assert "2 añadidas" in asunto and "@geek_uno" in texto and "Clásico" in texto
    frases = rs.parte_cuentas(estado, {}, AHORA)
    assert sum(x.startswith("Nueva: ") for x in frases) == 2 and any("@urb_dos · urbano" in x for x in frases)
    assert 'href="https://www.instagram.com/urb_dos/"' in rs.enlazar_cuentas(next(x for x in frases if "urb_dos" in x))
    assert rs.enlazar_cuentas("@a.b. <x>") == '<a href="https://www.instagram.com/a.b/" style="font-weight:700">@a.b</a>. &lt;x&gt;'
    parte = {"problemas": [], "peticiones": [], "cuentas": frases, "filas": [], "nuevas": 0, "total": 0}
    assert "https://www.instagram.com/urb_dos/" in "\n".join(rs.texto_estado(parte))
    # la semana siguiente entra la que quedó en reserva, sin volver a comprobarla
    estado2 = lanzar()
    assert "urb_uno" in [c["usuario"] for c in estado2["cuentas"]] and not estado2["reserva"]


def test_la_semanal_trae_las_cuentas_pero_no_las_devuelve(tmp_path, monkeypatch):
    rama, td = tmp_path / "rama", tmp_path / "td"
    rama.mkdir()
    (rama / "cuentas_auto.json").write_text('{"cuentas": []}', encoding="utf-8")
    monkeypatch.setattr(sn, "TD", td)
    sn.traer(rama)
    assert (td / "cuentas_auto.json").exists()
    (td / "cuentas_auto.json").write_text("cambiado", encoding="utf-8")
    sn.llevar(rama)
    assert (rama / "cuentas_auto.json").read_text(encoding="utf-8") == '{"cuentas": []}'


def test_evaluar_descarta_y_aprueba(tmp_path):
    filas = [{"media_type": "IMAGE", "media_url": f"u{i}", "media_permalink": f"p{i}"} for i in range(6)]
    kw = dict(bajar=lambda url, ruta, **k: ruta.write_bytes(b"x") or True, embeber=lambda rutas, n: np.tile(np.eye(512)[0], (len(rutas), 1)))
    centros = {"urbano": np.eye(512)[0], "geek": np.eye(512)[1]}

    def leer(seg):
        return lambda *a, **k: (filas, {"seguidores": seg, "cabeceras": {}})

    assert dc.evaluar("x", "1", "t", centros, tmp_path, AHORA, leer=leer(100), **kw, puerta=lambda X: np.ones(len(X)))[1] == "pocos seguidores"
    assert dc.evaluar("x", "1", "t", centros, tmp_path, AHORA, leer=leer(9000), **kw, puerta=lambda X: np.zeros(len(X)))[1] == "pocas fotos con ropa"
    ficha = dc.evaluar("x", "1", "t", centros, tmp_path, AHORA, leer=leer(9000), **kw, puerta=lambda X: np.ones(len(X)))[0]
    assert ficha["estilo"] == "urbano" and ficha["fotos_ropa"] == "6 de 6"
    empate = {"urbano": np.eye(512)[0], "geek": np.eye(512)[0]}
    assert dc.evaluar("x", "1", "t", empate, tmp_path, AHORA, leer=leer(9000), **kw, puerta=lambda X: np.ones(len(X)))[1] == "estilo poco claro"
