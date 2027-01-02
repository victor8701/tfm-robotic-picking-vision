"""Pruebas del catálogo de prendas con un GitHub de mentira (sin red):  python3 -m unittest test_prendas -v"""
import base64
import hashlib
import json
import subprocess
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import app as panel
import prendas as P

AQUI = Path(__file__).resolve().parent
JPG = b"\xff\xd8\xff\xe0" + b"x" * 100 + b"\xff\xd9"
LISTA = json.loads((AQUI / "static/prendas/lista_60.json").read_text(encoding="utf-8"))


class GitHubFalso(ThreadingHTTPServer):
    """La API de contenidos y de árboles de GitHub, en memoria. `fallos`: respuestas que se dan antes de atender de verdad."""
    daemon_threads = True

    def __init__(self, puerto=0):
        self.ficheros, self.fallos, self.antes_de_escribir, self.escrituras = {}, [], None, 0
        super().__init__(("127.0.0.1", puerto), _Manejador)
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    @staticmethod
    def sha(datos):
        return hashlib.sha1(datos).hexdigest()


class _Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _dar(self, codigo, dato, tipo="application/json"):
        cuerpo = dato if isinstance(dato, bytes) else json.dumps(dato).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        s, ruta = self.server, unquote(urlsplit(self.path).path)
        if ruta.startswith("/raw/"):
            f = s.ficheros.get(ruta[5:])
            return self._dar(200, f, "image/jpeg") if f else self._dar(404, {})
        if s.fallos:
            return self._dar(s.fallos.pop(0), {"message": "fallo provocado"})
        if "/git/trees/" in ruta:
            return self._dar(200, {"tree": [{"path": r, "type": "blob"} for r in s.ficheros]})
        f = s.ficheros.get(ruta.split("/contents/")[1])
        if f is None:
            return self._dar(404, {"message": "Not Found"})
        self._dar(200, {"encoding": "base64", "content": base64.encodebytes(f).decode(), "sha": s.sha(f)})

    def do_PUT(self):
        s = self.server
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert d["branch"] == "datos-catalogo"
        if s.fallos:
            return self._dar(s.fallos.pop(0), {"message": "fallo provocado"})
        if s.antes_de_escribir:
            f, s.antes_de_escribir = s.antes_de_escribir, None
            f()
        ruta = unquote(urlsplit(self.path).path).split("/contents/")[1]
        previo = s.ficheros.get(ruta)
        if previo is not None and d.get("sha") is None:
            return self._dar(422, {"message": "sha wasn't supplied"})
        if previo is not None and d["sha"] != s.sha(previo):
            return self._dar(409, {"message": "does not match"})
        s.ficheros[ruta] = base64.b64decode(d["content"])
        s.escrituras += 1
        self._dar(201, {"content": {}})


def conectar(g, hasta="2099-01-01"):
    g.ficheros["config.json"] = json.dumps({"abierto_hasta": hasta}).encode()
    almacen = P.AlmacenGitHub("t", "yo/repo", api=g.url)
    almacen.url_fotos = lambda: g.url + "/raw/"
    panel.app.config["CATALOGO_PRENDAS"] = P.Catalogo(almacen)


def ficha(n=1, **k):
    o = LISTA[n - 1]
    d = {c: o[c] for c in ("nombre", "sub_estilo", "tipo_yolo", "color_primario", "estampado", "material", "fit", "grupo_estilo", "largo", "capucha")}
    return {**d, "sku": o["sku_previsto"], "uid": f"prenda{n:06d}", "lista": n, **k}


class Base(unittest.TestCase):
    def setUp(self):
        self.g = GitHubFalso()
        self.addCleanup(self.g.server_close)
        self.addCleanup(self.g.shutdown)
        conectar(self.g)
        self.c = panel.app.test_client()
        P.time.sleep, self._dormir = (lambda s: None), P.time.sleep
        self.addCleanup(lambda: setattr(P.time, "sleep", self._dormir))

    def prenda(self, d):
        return self.c.post("/prendas/api/prenda", json=d)

    def foto(self, sku, nombre="F_20270115T100000_movil.jpg", datos=JPG):
        return self.c.post(f"/prendas/api/foto/{sku}/{nombre}", data=datos)

    def erp(self):
        return json.loads(self.g.ficheros["erp_global.json"])


class Listas(Base):
    def test_las_60_son_fichas_validas_y_su_sku_sale_de_ellas(self):
        erp = {"prendas": {}, "cajas": {}}
        for o in LISTA:
            P.aplicar_prenda(erp, ficha(o["n"]), "hoy")
        self.assertEqual(len(erp["prendas"]), 60)
        self.assertEqual(sum(o["imprescindible"] for o in LISTA), 30)

    def test_los_codigos_no_se_repiten(self):
        for c in ("sub_estilo", "tipo_yolo", "color_primario"):
            cs = [o["codigo"] for o in P.TAXONOMIA[c]]
            self.assertEqual(len(cs), len(set(cs)))
            self.assertTrue(all(len(x) == 3 and x.isupper() for x in cs))
        self.assertEqual(len(P.TAXONOMIA["tipo_yolo"]), 29)


class Fichas(Base):
    def test_alta_repetida_no_duplica_y_corregir_no_cambia_el_sku(self):
        self.assertEqual(self.prenda(ficha()).status_code, 200)
        self.assertEqual(self.prenda(ficha()).status_code, 200)
        r = self.prenda(ficha(sub_estilo="Bohemio", color_primario="gris"))
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(list(self.erp()["prendas"]), ["URB-SUD-NEG-01"])
        self.assertEqual(self.erp()["prendas"]["URB-SUD-NEG-01"]["sub_estilo"], "Bohemio")

    def test_sku_de_otra_prenda(self):
        self.prenda(ficha())
        self.assertEqual(self.prenda(ficha(uid="otraprenda01")).status_code, 409)

    def test_fichas_malas(self):
        malas = [{"material": "madera"}, {"estampado": None}, {"sku": "../../x"}, {"sku": "BOH-SUD-NEG-01"}, {"sku": "URB-SUD-NEG-00"}, {"uid": "x"}, {"precio_eur": -1},
                 {"precio_eur": float("nan")}, {"stock": 1.5}, {"nombre": "x" * 81}, {"caja": "CAJA-07"}, {"caja": ["a"]}, {"largo": "short"}, {"temporada": ["verano"]}, {"tipo_yolo": ["Sudadera"]}]
        for m in malas:
            with self.subTest(m):
                self.assertEqual(self.prenda(ficha(**m)).status_code, 400)
        self.assertEqual(self.c.post("/prendas/api/prenda", data="[]", content_type="application/json").status_code, 400)
        self.assertNotIn("erp_global.json", self.g.ficheros)

    def test_lo_que_no_es_de_la_ficha_no_se_guarda(self):
        self.prenda(ficha(raro="<script>"))
        self.assertNotIn("raro", self.erp()["prendas"]["URB-SUD-NEG-01"])

    def test_dos_cambios_a_la_vez_no_se_pisan(self):
        self.prenda(ficha(1))

        def otro():
            erp = self.erp()
            P.aplicar_prenda(erp, ficha(3), "hoy")
            self.g.ficheros["erp_global.json"] = json.dumps(erp).encode()
        self.g.antes_de_escribir = otro
        self.assertEqual(self.prenda(ficha(5)).status_code, 200)
        self.assertEqual(len(self.erp()["prendas"]), 3)

    def test_un_fallo_de_github_no_vacia_el_catalogo(self):
        self.prenda(ficha(1))
        for codigo in (401, 403, 500):
            self.g.fallos = [codigo]
            self.assertEqual(self.prenda(ficha(3)).status_code, 502)
        self.assertEqual(list(self.erp()["prendas"]), ["URB-SUD-NEG-01"])


class Cajas(Base):
    CAJA = {"id": "CAJA-01", "largo_mm": 375, "ancho_mm": 250, "alto_mm": 130}

    def caja(self, **k):
        return self.c.post("/prendas/api/caja", json={**self.CAJA, **k})

    def test_medidas_y_prendas_asociadas(self):
        self.prenda(ficha(1))
        self.prenda(ficha(3))
        self.assertEqual(self.caja(prendas=["URB-SUD-NEG-01", "URB-CTA-NEG-01"]).status_code, 200)
        self.assertEqual({p["caja"] for p in self.erp()["prendas"].values()}, {"CAJA-01"})
        self.caja(prendas=["URB-CTA-NEG-01"], alto_mm=140)
        self.assertEqual(self.erp()["prendas"]["URB-SUD-NEG-01"]["caja"], None)
        self.assertEqual(self.erp()["cajas"]["CAJA-01"]["alto_mm"], 140)
        self.caja(alto_mm=150)          # sin decir prendas, no se tocan
        self.assertEqual(self.erp()["prendas"]["URB-CTA-NEG-01"]["caja"], "CAJA-01")
        self.assertEqual(self.prenda(ficha(1, caja="CAJA-01")).status_code, 200)

    def test_cajas_malas(self):
        for m in ({"id": "CAJA-1"}, {"id": "CAJA-00"}, {"alto_mm": None}, {"largo_mm": 5}, {"ancho_mm": "250"}, {"prendas": ["URB-SUD-NEG-01"]}, {"prendas": [[]]}):
            with self.subTest(m):
                self.assertEqual(self.caja(**m).status_code, 400)


class Fotos(Base):
    def test_subir_repetir_envio_y_hacer_otra(self):
        self.prenda(ficha())
        for _ in range(2):
            self.assertEqual(self.foto("URB-SUD-NEG-01").status_code, 200)
        self.foto("URB-SUD-NEG-01", "F_20270115T110000_webcam.jpg")
        d = self.c.get("/prendas/api/catalogo").json
        self.assertEqual(len(d["fotos"]), 2)
        self.assertEqual(self.g.ficheros[d["fotos"][0]], JPG)

    def test_envio_repetido_tras_reiniciar_el_servidor(self):
        self.prenda(ficha())
        self.foto("URB-SUD-NEG-01")
        n = self.g.escrituras
        conectar(self.g)
        self.assertEqual(self.foto("URB-SUD-NEG-01").status_code, 200)
        self.assertEqual(self.g.escrituras, n)

    def test_fotos_malas(self):
        self.prenda(ficha())
        s = "URB-SUD-NEG-01"
        self.assertEqual(self.foto(s, datos=b"<html>").status_code, 400)
        self.assertEqual(self.foto(s, datos=JPG[:-2]).status_code, 400)
        self.assertEqual(self.foto(s, datos=b"").status_code, 413)
        self.assertEqual(self.foto(s, datos=JPG[:-2] + b"x" * P.MAX_FOTO + b"\xff\xd9").status_code, 413)
        for nombre in ("C5_20270115T100000_movil.jpg", "F_2027_movil.jpg", "F_20270115T100000_movil.html", "..%2Fx.jpg"):
            self.assertIn(self.foto(s, nombre).status_code, (400, 404))
        self.assertEqual(self.foto("URB-SUD-NEG-09").status_code, 404)
        self.assertFalse([f for f in self.g.ficheros if f.startswith("fotos/")])

    def test_tope_diario(self):
        self.prenda(ficha())
        antes, P.MAX_FOTOS_DIA = P.MAX_FOTOS_DIA, 1
        self.addCleanup(lambda: setattr(P, "MAX_FOTOS_DIA", antes))
        self.assertEqual(self.foto("URB-SUD-NEG-01").status_code, 200)
        self.assertEqual(self.foto("URB-SUD-NEG-01", "C1_20270115T100000_movil.jpg").status_code, 429)


class Acceso(Base):
    def test_cerrado_no_se_escribe_pero_se_lee(self):
        for hasta in ("2020-01-01", "mañana", None):
            conectar(self.g, hasta)
            self.assertEqual(self.prenda(ficha()).status_code, 403)
            self.assertEqual(self.c.post("/prendas/api/caja", json=Cajas.CAJA).status_code, 403)
            self.assertEqual(self.foto("URB-SUD-NEG-01").status_code, 403)
            self.assertFalse(self.c.get("/prendas/api/catalogo").json["abierto"])

    def test_sin_contrasena_solo_el_catalogo(self):
        antes, panel.PANEL_PASSWORD = panel.PANEL_PASSWORD, "secreta"
        self.addCleanup(lambda: setattr(panel, "PANEL_PASSWORD", antes))
        for r in ("/prendas", "/prendas/prendas.js", "/prendas/nucleo.js", "/prendas/prendas.css", "/prendas/lista_60.json", "/prendas/taxonomia.json", "/prendas/api/catalogo"):
            with self.c.get(r) as x:
                self.assertEqual(x.status_code, 200, r)
        for r in ("/", "/pedido", "/buscar-x", "/automatizacion"):
            self.assertEqual(self.c.get(r).status_code, 302, r)
        self.assertEqual(self.c.get("/prendas/prendas.py").status_code, 404)


class Nucleo(unittest.TestCase):
    def test_javascript(self):
        codigo = r"""
        const N = require('./static/prendas/nucleo.js'), a = require('assert'), fs = require('fs');
        const leer = (f) => JSON.parse(fs.readFileSync('static/prendas/' + f)), tax = leer('taxonomia.json'), lista = leer('lista_60.json');
        const ps = {};
        for (const o of lista) { const s = N.siguienteSku(tax, o, ps); a.equal(s, o.sku_previsto); ps[s] = o; }   // el mismo SKU que en el plan, en orden
        const vacio = {}; for (const o of [...lista].reverse()) { const s = N.siguienteSku(tax, { ...o, lista: o.n }, vacio, lista); a.equal(s, o.sku_previsto); vacio[s] = o; }   // y en cualquier orden
        a.equal(N.siguienteSku(tax, { ...lista[0], lista: null }, {}, lista), 'URB-SUD-NEG-03');
        a.equal(N.siguienteSku(tax, { ...lista[0], lista: 1, color_primario: 'verde' }, {}, lista), 'URB-SUD-VER-01');
        a.equal(N.siguienteSku(tax, { sub_estilo: 'Urbano' }, {}), null);
        a.equal(N.siguienteCaja({ 'CAJA-01': 1 }), 'CAJA-02');
        const f = N.fotosPorPrenda(['fotos/URB-SUD-NEG-01/F_20270115T110000_movil.jpg', 'fotos/URB-SUD-NEG-01/F_20270115T100000_webcam.jpg', 'fotos/URB-SUD-NEG-01/P1_20270115T100000_movil.jpg', 'fotos/x']);
        a.match(f['URB-SUD-NEG-01'].F, /T110000/);
        a.deepEqual(N.faltan(f['URB-SUD-NEG-01']), ['C1', 'C2', 'C3', 'C4', 'P2']);
        a.equal(N.faltan(undefined).length, 7);
        a.equal(N.tipoTendencia(tax, { tipo_yolo: 'Sudadera', capucha: true }), 'Hoodie');
        a.equal(N.tipoTendencia(tax, { tipo_yolo: 'Pantalón', largo: 'short' }), 'Short');
        a.equal(N.tipoTendencia(tax, { tipo_yolo: 'Cinturón' }), null);
        for (const [w, h] of [[1920, 1080], [1080, 1920], [640, 480]]) { const m = N.marco(w, h); a.ok(m.x >= 0 && m.y >= 0 && m.x + m.w <= w && m.y + m.h <= h); }
        a.equal(N.sello(new Date(2027, 0, 5, 9, 3, 7)), '20270105T090307');
        a.equal(N.claseCamara("iPhone de Fulano", false), 'movil-usb');
        for (const o of lista) a.ok(tax.grupo_estilo.some((g) => g.valor === N.proponerGrupo(o)));
        """
        r = subprocess.run(["node", "-e", codigo], cwd=AQUI, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
