"""Catálogo de prendas reales (Modo 2 del TFM): fichas con SKU, cajas y fotos, en la página /prendas del panel.

Sin contraseña, por decisión de Víctor. Como el repositorio es público, lo que protege los datos es:
  - solo se escribe hasta la fecha `abierto_hasta` de config.json (rama datos-catalogo); después, solo lectura;
  - solo se aceptan valores de las listas de taxonomia.json y fotos JPEG de tamaño razonable, con topes de cantidad;
  - nunca se borra ni se sobrescribe una foto: repetirla añade otra (vale la más reciente) y dar de baja es una marca.

Todo vive en la rama `datos-catalogo` del repositorio:
  erp_global.json                          {"version", "prendas": {SKU: ficha}, "cajas": {CAJA-NN: medidas}}
  config.json                              {"abierto_hasta": "AAAA-MM-DD"}
  fotos/<SKU>/<hueco>_<fecha>_<camara>.jpg  hueco = F (extendida), C1-C4 (catálogo), P1-P2 (prueba: nunca entran en el índice)

Qué fotos tiene cada prenda se sabe mirando la carpeta, no la ficha: así no puede haber una ficha que hable de fotos que no se subieron.
"""
from __future__ import annotations

import base64
import json
import re
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

import requests
from flask import Blueprint, current_app, jsonify, request, send_from_directory

AQUI = Path(__file__).resolve().parent
ESTATICOS = AQUI / "static" / "prendas"
TAXONOMIA = json.loads((ESTATICOS / "taxonomia.json").read_text(encoding="utf-8"))

RAMA = "datos-catalogo"
RUTA_ERP, RUTA_CONFIG = "erp_global.json", "config.json"
HUECOS = ("F", "C1", "C2", "C3", "C4", "P1", "P2")
MAX_FOTO = 3_000_000
MAX_FOTOS_DIA = 1000
MAX_FOTOS_TOTAL = 4000
MAX_PRENDAS, MAX_CAJAS = 400, 200

RE_SKU = re.compile(r"([A-Z]{3})-([A-Z]{3})-([A-Z]{3})-(\d{2})")
RE_CAJA = re.compile(r"CAJA-\d{2}")
RE_UID = re.compile(r"[a-z0-9]{8,40}")
RE_FOTO = re.compile(r"(F|C[1-4]|P[12])_(\d{8}T\d{6})_([a-z0-9-]{1,24})\.jpg")


class Rechazo(Exception):
    """Lo que se ha pedido no se puede hacer; el texto se enseña tal cual en la página."""

    def __init__(self, texto: str, codigo: int = 400):
        super().__init__(texto)
        self.codigo = codigo


# ---------------------------------------------------------------- almacén
class AlmacenGitHub:
    """Lee y escribe ficheros de una rama con la API de contenidos de GitHub (un commit por escritura)."""

    def __init__(self, token: str, repo: str, rama: str = RAMA, api: str = "https://api.github.com"):
        self.repo, self.rama = repo, rama
        self._base = f"{api}/repos/{repo}"
        self._cabeceras = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}

    def _pedir(self, metodo: str, ruta: str, **kw):
        try:
            return requests.request(metodo, f"{self._base}{ruta}", headers=self._cabeceras, timeout=25, **kw)
        except requests.RequestException as e:
            raise Rechazo(f"no hay conexión con GitHub ({type(e).__name__})", 502) from None

    @staticmethod
    def _motivo(r) -> str:
        try:
            return f"GitHub respondió {r.status_code}: {r.json().get('message', '')}"
        except ValueError:
            return f"GitHub respondió {r.status_code}"

    def leer(self, ruta: str) -> tuple[bytes, str] | None:
        """(contenido, sha) o None si no existe. Cualquier otro fallo es un error: tomarlo por «vacío» borraría el catálogo al guardar."""
        r = self._pedir("GET", f"/contents/{ruta}", params={"ref": self.rama})
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise Rechazo(self._motivo(r), 502)
        d = r.json()
        if d.get("encoding") != "base64":
            raise Rechazo(f"{ruta} es demasiado grande para leerlo así", 502)
        return base64.b64decode(d["content"]), d["sha"]

    def escribir(self, ruta: str, datos: bytes, mensaje: str, sha: str | None) -> bool:
        """True si se ha escrito; False si otro cambio se adelantó (hay que volver a leer) o si el fichero nuevo ya existía."""
        cuerpo = {"message": mensaje, "content": base64.b64encode(datos).decode("ascii"), "branch": self.rama}
        if sha:
            cuerpo["sha"] = sha
        r = self._pedir("PUT", f"/contents/{ruta}", json=cuerpo)
        if r.status_code in (200, 201):
            return True
        if r.status_code in (409, 422):
            return False
        raise Rechazo(self._motivo(r), 502)

    def fotos(self) -> list[str]:
        r = self._pedir("GET", f"/git/trees/{self.rama}", params={"recursive": "1"})
        if r.status_code != 200:
            raise Rechazo(self._motivo(r), 502)
        return [f["path"] for f in r.json()["tree"] if f["type"] == "blob" and f["path"].startswith("fotos/")]

    def url_fotos(self) -> str:
        return f"https://raw.githubusercontent.com/{self.repo}/{self.rama}/"


# ---------------------------------------------------------------- validación (sin red)
def _de_lista(d: dict, campo: str, obligatorio: bool = True):
    v = d.get(campo)
    if v in (None, ""):
        if obligatorio:
            raise Rechazo(f"falta {campo.replace('_', ' ')}")
        return None
    if not isinstance(v, str) or v not in {o["valor"] for o in TAXONOMIA[campo]}:
        raise Rechazo(f"{campo.replace('_', ' ')}: «{str(v)[:40]}» no está en la lista")
    return v


def _varios(d: dict, campo: str) -> list[str]:
    vs = d.get(campo) or []
    if not isinstance(vs, list) or any(not isinstance(v, str) or v not in {o["valor"] for o in TAXONOMIA[campo]} for v in vs):
        raise Rechazo(f"{campo.replace('_', ' ')}: hay un valor que no está en la lista")
    return [o["valor"] for o in TAXONOMIA[campo] if o["valor"] in vs]


def _texto(d: dict, campo: str, largo: int) -> str:
    v = d.get(campo) or ""
    if not isinstance(v, str) or len(v) > largo:
        raise Rechazo(f"{campo} no vale (máximo {largo} letras)")
    return " ".join(v.split())


def _numero(d: dict, campo: str, minimo: float, maximo: float, entero: bool = False, obligatorio: bool = False):
    v = d.get(campo)
    if v in (None, ""):
        if obligatorio:
            raise Rechazo(f"falta {campo.replace('_mm', ' en mm')}")
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not minimo <= v <= maximo or (entero and v != int(v)):
        raise Rechazo(f"{campo.replace('_mm', ' en mm')} tiene que ser un número entre {minimo:g} y {maximo:g}")
    return int(v) if entero else round(float(v), 2)


def _codigo(campo: str, valor: str) -> str:
    return next(o["codigo"] for o in TAXONOMIA[campo] if o["valor"] == valor)


def prefijo_sku(f: dict) -> str:
    return "-".join((_codigo("sub_estilo", f["sub_estilo"]), _codigo("tipo_yolo", f["tipo_yolo"]), _codigo("color_primario", f["color_primario"])))


def validar_ficha(d: dict) -> dict:
    """La ficha limpia (nombres de campo de Estado_arte §5.4). Lo que no se conoce no se guarda."""
    f = {"nombre": _texto(d, "nombre", 80)}
    for campo in ("sub_estilo", "tipo_yolo", "color_primario", "estampado", "material", "fit", "grupo_estilo"):
        f[campo] = _de_lista(d, campo)
    largo = _de_lista(d, "largo", False)
    if largo and f["tipo_yolo"] not in next(o["tipos"] for o in TAXONOMIA["largo"] if o["valor"] == largo):
        raise Rechazo(f"el largo «{largo}» no corresponde a {f['tipo_yolo']}")
    f["largo"] = largo
    f["capucha"] = d.get("capucha") is True
    f["temporada"] = _varios(d, "temporada")
    f["genero"] = _de_lista(d, "genero", False)
    f["mercado_destino"] = _varios(d, "mercado_destino")
    f["precio_eur"] = _numero(d, "precio_eur", 0, 10000)
    f["stock"] = _numero(d, "stock", 0, 100000, entero=True)
    f["ubicacion_almacen"] = _texto(d, "ubicacion_almacen", 40)
    f["nota"] = _texto(d, "nota", 200)
    f["caja"] = d.get("caja") or None
    f["lista"] = _numero(d, "lista", 1, 999, entero=True)
    f["prueba_app"] = d.get("prueba_app") is True
    f["baja"] = d.get("baja") is True
    if not f["nombre"]:
        f["nombre"] = f["tipo_yolo"]
    return f


def aplicar_prenda(erp: dict, d: dict, ahora: str) -> dict:
    """Da de alta o corrige una prenda. El SKU lo construye la página y aquí se comprueba; una vez guardado no cambia. Repetir el mismo alta no duplica."""
    sku, uid = d.get("sku"), d.get("uid")
    m = RE_SKU.fullmatch(sku) if isinstance(sku, str) else None
    if not m or not isinstance(uid, str) or not RE_UID.fullmatch(uid):
        raise Rechazo("el SKU no tiene la forma ESTILO-TIPO-COLOR-NN")
    f = validar_ficha(d)
    if f["caja"] is not None and (not isinstance(f["caja"], str) or f["caja"] not in erp["cajas"]):
        raise Rechazo(f"la caja {str(f['caja'])[:12]} no existe")
    previa = erp["prendas"].get(sku)
    if previa is None:
        if sku[:-3] != prefijo_sku(f) or m[4] == "00":
            raise Rechazo(f"el SKU {sku} no corresponde a la ficha: debería empezar por {prefijo_sku(f)}")
        if len(erp["prendas"]) >= MAX_PRENDAS:
            raise Rechazo("el catálogo está lleno", 409)
        creada = ahora
    elif previa["uid"] != uid:
        raise Rechazo(f"el SKU {sku} ya es de otra prenda: recarga la página", 409)
    else:
        creada = previa["creada"]
    erp["prendas"][sku] = {"sku": sku, "uid": uid, **f, "creada": creada, "modificada": ahora}
    return erp["prendas"][sku]


def aplicar_caja(erp: dict, d: dict, ahora: str) -> dict:
    """Da de alta o corrige una caja. Con `prendas`, deja asociadas exactamente esas (el dato vive en la ficha de cada prenda, campo `caja`)."""
    cid = d.get("id")
    if not isinstance(cid, str) or not RE_CAJA.fullmatch(cid) or cid == "CAJA-00":
        raise Rechazo("la caja se llama CAJA-NN")
    if cid not in erp["cajas"] and len(erp["cajas"]) >= MAX_CAJAS:
        raise Rechazo("hay demasiadas cajas", 409)
    c = {"id": cid, **{k: _numero(d, k, 20, 2000, obligatorio=True) for k in ("largo_mm", "ancho_mm", "alto_mm")}, "nota": _texto(d, "nota", 120)}
    prendas = d.get("prendas")
    if prendas is not None:
        if not isinstance(prendas, list) or any(not isinstance(s, str) or s not in erp["prendas"] for s in prendas):
            raise Rechazo("hay una prenda que no está en el catálogo")
        for s, f in erp["prendas"].items():
            nueva = cid if s in prendas else (None if f.get("caja") == cid else f.get("caja"))
            if nueva != f.get("caja"):
                f["caja"], f["modificada"] = nueva, ahora
    previa = erp["cajas"].get(cid)
    erp["cajas"][cid] = {**c, "creada": previa["creada"] if previa else ahora, "modificada": ahora}
    return erp["cajas"][cid]


def validar_foto(sku: str, nombre: str, datos: bytes) -> str:
    if not RE_SKU.fullmatch(sku or "") or not RE_FOTO.fullmatch(nombre or ""):
        raise Rechazo("el nombre de la foto no vale")
    if not datos.startswith(b"\xff\xd8\xff") or not datos.endswith(b"\xff\xd9"):
        raise Rechazo("no es una foto JPEG entera")
    return f"fotos/{sku}/{nombre}"


def hoy() -> date:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Madrid")).date()
    except Exception:   # noqa: BLE001 - un servidor sin zonas horarias: como mucho, una o dos horas de diferencia
        return datetime.now(timezone.utc).date()


# ---------------------------------------------------------------- catálogo
class Catalogo:
    def __init__(self, almacen):
        self.almacen = almacen
        self._cerrojo = threading.Lock()
        self._fotos: set[str] | None = None
        self._dia: tuple[date, int] = (hoy(), 0)
        self._config: tuple[float, dict] | None = None

    def config(self) -> dict:
        if self._config is None or time.monotonic() - self._config[0] > 60:
            leido = self.almacen.leer(RUTA_CONFIG)
            try:
                cfg = json.loads(leido[0]) if leido else {}
                hasta = date.fromisoformat(cfg["abierto_hasta"]).isoformat()
            except (KeyError, TypeError, ValueError):
                hasta = None            # sin fecha o mal escrita: cerrado
            self._config = (time.monotonic(), {"abierto_hasta": hasta})
        return self._config[1]

    def abierto(self) -> bool:
        hasta = self.config()["abierto_hasta"]
        return hasta is not None and hoy() <= date.fromisoformat(hasta)

    def _exigir_abierto(self) -> None:
        if not self.abierto():
            raise Rechazo("el catálogo está cerrado: ahora solo se puede consultar", 403)

    def leer(self) -> tuple[dict, str | None]:
        leido = self.almacen.leer(RUTA_ERP)
        if leido is None:
            return {"version": 1, "prendas": {}, "cajas": {}}, None
        return json.loads(leido[0]), leido[1]

    def todo(self) -> dict:
        erp, _ = self.leer()
        with self._cerrojo:
            self._fotos = set(self.almacen.fotos())
            fotos = sorted(self._fotos)
        return {"prendas": erp["prendas"], "cajas": erp["cajas"], "fotos": fotos, "url_fotos": self.almacen.url_fotos(),
                "abierto": self.abierto(), "abierto_hasta": self.config()["abierto_hasta"]}

    def cambiar(self, aplicar, datos: dict, que: str) -> dict:
        """Lee, aplica el cambio y escribe; si otro cambio se adelantó, lo repite sobre lo nuevo (no se pierde ninguno)."""
        self._exigir_abierto()
        with self._cerrojo:
            for intento in range(5):
                erp, sha = self.leer()
                ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
                hecho = aplicar(erp, datos, ahora)
                cuerpo = json.dumps(erp, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
                if self.almacen.escribir(RUTA_ERP, cuerpo, f"catálogo: {que}", sha):
                    return hecho
                time.sleep(0.3 * (intento + 1))
        raise Rechazo("GitHub está ocupado: se volverá a intentar", 503)

    def guardar_foto(self, sku: str, nombre: str, datos: bytes) -> str:
        self._exigir_abierto()
        ruta = validar_foto(sku, nombre, datos)
        with self._cerrojo:
            if self._fotos is None:
                self._fotos = set(self.almacen.fotos())
            if ruta in self._fotos:
                return ruta             # la misma foto enviada dos veces (se cortó la respuesta): ya está
            if sku not in self.leer()[0]["prendas"]:
                raise Rechazo(f"la prenda {sku} no está en el catálogo", 404)
            dia, n = self._dia if self._dia[0] == hoy() else (hoy(), 0)
            if n >= MAX_FOTOS_DIA or len(self._fotos) >= MAX_FOTOS_TOTAL:
                raise Rechazo("se ha llegado al tope de fotos", 429)
            for intento in range(5):
                if self.almacen.escribir(ruta, datos, f"foto {sku} {nombre.split('_')[0]}", None):
                    break
                self._fotos = set(self.almacen.fotos())
                if ruta in self._fotos:
                    return ruta
                time.sleep(0.3 * (intento + 1))
            else:
                raise Rechazo("GitHub está ocupado: se volverá a intentar", 503)
            self._fotos.add(ruta)
            self._dia = (dia, n + 1)
        return ruta


# ---------------------------------------------------------------- rutas
bp = Blueprint("prendas", __name__, url_prefix="/prendas")


def _catalogo() -> Catalogo:
    return current_app.config["CATALOGO_PRENDAS"]


@bp.errorhandler(Rechazo)
def _rechazado(e: Rechazo):
    return jsonify({"error": str(e)}), e.codigo


@bp.after_request
def _cabeceras(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Robots-Tag"] = "noindex"
    r.headers["Cache-Control"] = "no-cache"     # la página cambia con cada despliegue: que el móvil no use una vieja
    return r


def _json() -> dict:
    if (request.content_length or 0) > 20_000:
        raise Rechazo("demasiados datos", 413)
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise Rechazo("no se entiende la petición")
    return d


@bp.get("")
def pagina():
    return send_from_directory(ESTATICOS, "index.html")


@bp.get("/<any('prendas.js', 'nucleo.js', 'prendas.css', 'taxonomia.json', 'lista_60.json'):fichero>")
def estatico(fichero):
    return send_from_directory(ESTATICOS, fichero)


@bp.get("/api/catalogo")
def api_catalogo():
    return jsonify(_catalogo().todo())


@bp.post("/api/prenda")
def api_prenda():
    d = _json()
    return jsonify(_catalogo().cambiar(aplicar_prenda, d, f"prenda {str(d.get('sku'))[:14]}"))


@bp.post("/api/caja")
def api_caja():
    d = _json()
    return jsonify(_catalogo().cambiar(aplicar_caja, d, f"caja {str(d.get('id'))[:7]}"))


@bp.post("/api/foto/<sku>/<nombre>")
def api_foto(sku, nombre):
    largo = request.content_length
    if largo is None or not 0 < largo <= MAX_FOTO:
        raise Rechazo("la foto está vacía o pesa demasiado", 413)
    return jsonify({"ruta": _catalogo().guardar_foto(sku, nombre, request.get_data())})


def registrar(app, token: str, repo: str) -> None:
    app.config["CATALOGO_PRENDAS"] = Catalogo(AlmacenGitHub(token, repo))
    app.register_blueprint(bp)
