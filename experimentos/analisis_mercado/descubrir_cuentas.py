#!/usr/bin/env python3
"""
Descubridor de cuentas de Instagram (2026-12-31). Cada semana busca cuentas nuevas y añade como mucho UNA por estilo a las fuentes de la tarea semanal, sin que Víctor tenga que marcar nada.
  candidatas    cuentas de Instagram enlazadas o incrustadas en artículos recientes de revistas de moda (RSS) y menciones @ en los pies de foto de cuentas que ya se leen
  comprobación  API oficial de Meta (Business Discovery): cuenta profesional pública, activa, con seguidores; al menos el 60 % de sus fotos con una persona vestida (puerta CLIP)
  estilo        el de las fotos ya acumuladas a las que más se parecen las suyas (centroide CLIP por estilo; medido sin la cuenta evaluada: 71 % de acierto en 109 cuentas el 31-dic-2026, azar 14 %).
                Si los dos estilos más parecidos casi empatan (diferencia < 0,01: ahí acierta 29-40 %; por encima, 79 %) la cuenta no entra
No sigue a nadie ni da «me gusta» en Instagram: solo apunta qué cuentas leer, en `cuentas_auto.json` (rama de datos; este programa es el único que lo escribe).
Las que pasan pero no entran quedan en reserva 60 días. Poda: una cuenta añadida sola que en 3 semanas no ha dado ninguna foto útil se quita; tope de 35 (la cuota de Meta es por tiempo).

Uso:  python3 descubrir_cuentas.py ejecutar     busca, comprueba y apunta           (necesita META_IG_TOKEN)
      python3 descubrir_cuentas.py correo       manda el resultado de la última ejecución  (SMTP_USER, SMTP_PASSWORD, MAIL_TO)
"""
from __future__ import annotations

import collections
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import instagram_meta as im  # noqa: E402
import mercado as m  # noqa: E402
import tendencia_prenda as tp  # noqa: E402

ESTILOS = {"urbano": "Urbano", "geek": "Geek / alternativo", "old_money": "Old money", "clasico": "Clásico", "lujo": "Lujo", "bohemio": "Bohemio", "convencional": "Convencional"}
REVISTAS = [  # (RSS, mercado). Comprobadas el 31-dic-2026: sus artículos enlazan cuentas de Instagram
    ("https://www.trendencias.com/index.xml", "ES"), ("https://www.vogue.es/feed/rss", "ES"), ("https://www.revistagq.com/feed/rss", "ES"), ("https://www.elle.com/es/rss/moda.xml", "ES"),
    ("https://highxtar.com/feed/", "ES"), ("https://www.neo2.com/feed/", "ES"), ("https://www.glamour.es/feed/rss", "ES"),
    ("https://www.gq.com/feed/rss", "US"), ("https://www.vogue.com/feed/rss", "US"), ("https://www.whowhatwear.com/rss", "US"), ("https://www.esquire.com/rss/style.xml/", "US"),
    ("https://hypebeast.com/fashion/feed", "US"), ("https://hypebae.com/feed", "US"), ("https://www.thezoereport.com/rss", "US"), ("https://www.glamour.com/feed/rss", "US"),
    ("https://www.permanentstyle.com/feed", "US"),
]
RECHAZADAS = {  # las ✕ de Víctor en las 80 tarjetas del 25-oct
    "adolfodominguezofficial", "auronplay", "barbour", "bershka", "bimbaylola", "elgansoinsta", "g2esports", "hannahdrapinski", "hm", "ibaillanos", "knekro", "mango", "pullandbear",
    "stradivarius", "thegrefg",
}
RESERVADAS = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "share", "embed.js", "direct", "about", "developer", "legal", "instagram", "_u"}
# Ni ropa infantil (fotos de menores), ni belleza, ni agencias: por el nombre de la cuenta
NO_POR_NOMBRE = re.compile(r"kids|kid_|_kid|baby|bebe|junior|teen|nail|colou?rist|skin|makeup|beauty|hair|dr\.|^dr[a_]|clinic|management|agency|records|news|noticias|tv$")
UA = {"User-Agent": "Mozilla/5.0 (compatible; tendencias-tfm/1.0)", "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"}

ARTICULOS_POR_REVISTA = 15
CUENTAS_MENCIONES = 30      # cuentas propias cuyos pies de foto se miran cada semana (rotan)
MAX_EVALUADAS = 60          # candidatas que se comprueban como mucho (cada una gasta ~0,8 % de la cuota horaria de Meta)
CUOTA_TOPE = 85.0           # % de cuota a partir del cual se deja de pedir
SEGUIDORES = (5_000, 5_000_000)
MIN_PUBLICACIONES_30D = 3
MIN_FOTOS = 4
MIN_CON_ROPA = 0.6
MARGEN_CLARO = 0.01         # diferencia mínima de similitud entre el primer y el segundo estilo; por debajo el estilo es casi un sorteo y la cuenta no entra
TOPE_AUTO = 35
DIAS_PODA = 21
DIAS_RESERVA = 60


def salida_fichero() -> Path:
    return tp.TD / "cuentas_auto.json"


def correo_fichero() -> Path:
    return tp.TD / "descubridor_correo.json"   # solo de esta ejecución (rutas locales de miniaturas): no se guarda en la rama de datos


def leer_estado() -> dict:
    try:
        d = json.loads(salida_fichero().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    for k, v in (("cuentas", []), ("bajas", []), ("vistas", {}), ("reserva", {}), ("ultima", {})):
        d.setdefault(k, v)
    return d


def normalizar(h: str) -> str | None:
    h = (h or "").strip().lstrip("@").lower().strip(".")
    if not re.fullmatch(r"[a-z0-9_](?:[a-z0-9._]{1,28})[a-z0-9_]", h) or h in RESERVADAS or NO_POR_NOMBRE.search(h):
        return None
    return h


# ---------------------------------------------------------------- candidatas
def pedir_texto(url: str, abrir=urllib.request.urlopen) -> str:
    """El texto de una página pública, o '' si no se puede (403, 429, sin red…): no se insiste ni se rodea."""
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return ""
    try:
        with abrir(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.read(1_500_000).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def articulos_de(rss: str, tope: int = ARTICULOS_POR_REVISTA) -> list[str]:
    enlaces = re.findall(r"<item[ >].*?<link>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</link>", rss, re.S) or re.findall(r"<entry>.*?<link[^>]*href=\"(.*?)\"", rss, re.S)
    return [html.unescape(e).strip() for e in enlaces[:tope]]


def cuentas_de_articulo(doc: str) -> set[str]:
    """Cuentas de Instagram que aparecen en un artículo: publicaciones incrustadas «(@cuenta)» y enlaces a perfiles."""
    d = html.unescape(doc).replace("&#064;", "@")
    halladas = re.findall(r"\(@([A-Za-z0-9._]{3,30})\)", d) + re.findall(r"instagram\.com/([A-Za-z0-9._]{3,30})/?(?=[\"'?\s<])", d)
    return {h for h in (normalizar(x) for x in halladas) if h}


def de_revistas(abrir=urllib.request.urlopen) -> tuple[dict, list[str]]:
    """({cuenta: {'donde': {medios}, 'veces': n, 'mercado': ES|US, 'origen': 'revista'}}, medios que no han dado nada)."""
    def una(fuente):
        rss, mercado = fuente
        halladas = collections.Counter()
        for u in articulos_de(pedir_texto(rss, abrir)):
            halladas.update(cuentas_de_articulo(pedir_texto(u, abrir)))
        return urllib.parse.urlparse(rss).netloc.removeprefix("www."), mercado, halladas

    out, mudas = {}, []
    with ThreadPoolExecutor(6) as ex:
        for medio, mercado, halladas in ex.map(una, REVISTAS):
            if not halladas:
                mudas.append(medio)
            for h, n in halladas.items():
                if n >= ARTICULOS_POR_REVISTA - 3:   # en casi todos los artículos: son las redes del propio medio puestas en el pie de página, una mención y basta
                    n = 1
                c = out.setdefault(h, {"donde": set(), "veces": 0, "mercado": mercado, "origen": "revista"})
                c["donde"].add(medio)
                c["veces"] += n
    return out, mudas


def menciones(filas: list[dict], referente: str) -> set[str]:
    out = set()
    for f in filas:
        for x in re.findall(r"(?<![\w.])@([A-Za-z0-9._]{3,30})", f.get("media_caption") or ""):
            h = normalizar(x)
            if h and h != referente:
                out.add(h)
    return out


# ---------------------------------------------------------------- estilo y ropa
def centroides(fotos: dict, emb: dict, propias: set[str]) -> dict[str, np.ndarray]:
    """Un vector por estilo: media de las medias de cada cuenta elegida a mano (las añadidas solas no cuentan, para que no se realimenten)."""
    por = collections.defaultdict(list)
    for k, v in fotos.items():
        if not v.get("descartada") and k in emb and v.get("estilo") and str(v.get("referente", "")).lower().lstrip("@") in propias:
            x = np.asarray(emb[k], dtype=np.float32)
            por[(v["estilo"], v["referente"])].append(x / np.linalg.norm(x))
    cuentas = collections.defaultdict(list)
    for (estilo, _), vs in por.items():
        if len(vs) >= 5:
            cuentas[estilo].append(np.mean(vs, 0))
    out = {e: np.mean(vs, 0) for e, vs in cuentas.items()}
    return {e: c / np.linalg.norm(c) for e, c in out.items()}


def estilo_de(vectores: np.ndarray, centros: dict[str, np.ndarray]) -> tuple[str, float]:
    q = np.mean(vectores, 0)
    q = q / np.linalg.norm(q)
    orden = sorted(((float(q @ c), e) for e, c in centros.items()), reverse=True)
    return orden[0][1], (orden[0][0] - orden[1][0] if len(orden) > 1 else 1.0)


def mirar_fotos(filas: list[dict], carpeta: Path, usuario: str, bajar=None, embeber=None, puerta=None) -> tuple[list[Path], np.ndarray, int]:
    """Baja hasta 8 fotos de la cuenta y dice cuáles muestran a una persona vestida. Devuelve (rutas con ropa, sus vectores, fotos miradas)."""
    bajar, embeber, puerta = bajar or m.descargar_imagen, embeber or m.embeber_imagenes, puerta or m.puntuacion_foto_real
    rutas = []
    for i, f in enumerate(filas):
        video = str(f.get("media_type") or "").upper() in ("VIDEO", "REEL")
        url = f.get("media_thumbnail_url") if video else f.get("media_url")
        ruta = carpeta / f"{usuario}_{i}.jpg"
        try:
            if url and bajar(url, ruta, min_lado=400, proporcion=(0.4, 2.5)):
                rutas.append(ruta)
        except Exception:  # noqa: BLE001 -- dirección caducada o no es una imagen
            pass
        if len(rutas) >= 8:
            break
    if len(rutas) < MIN_FOTOS:
        return [], np.zeros((0, 512)), len(rutas)
    X = embeber(rutas, "descubridor")
    ok = puerta(X) >= m.UMBRAL_PUERTA
    return [r for r, v in zip(rutas, ok) if v], X[ok], len(rutas)


def evaluar(usuario: str, ig_id: str, token: str, centros: dict, carpeta: Path, ahora: datetime, leer=None, **fotos_kw) -> tuple[dict | None, str, dict]:
    """(ficha, '', cabeceras) si la cuenta pasa; (None, motivo, cabeceras) si no. Lanza MetaError si falla el token o la cuota."""
    leer = leer or im.leer_cuenta
    filas, info = leer(ig_id, usuario, token, ahora - timedelta(days=30), limite=12, paginas=1, con_hijos=False)
    cab = info.get("cabeceras") or {}
    if info.get("motivo"):
        return None, "no se puede leer (no es profesional o no existe)", cab
    seg = info.get("seguidores") or 0
    if not SEGUIDORES[0] <= seg <= SEGUIDORES[1]:
        return None, "pocos seguidores" if seg < SEGUIDORES[0] else "demasiado grande", cab
    if len(filas) < MIN_PUBLICACIONES_30D:
        return None, "publica poco", cab
    con_ropa, vectores, miradas = mirar_fotos(filas, carpeta, usuario, **fotos_kw)
    if miradas < MIN_FOTOS:
        return None, "pocas fotos que mirar", cab
    if len(con_ropa) < MIN_CON_ROPA * miradas:
        return None, "pocas fotos con ropa", cab
    estilo, margen = estilo_de(vectores, centros)
    if margen < MARGEN_CLARO:
        return None, "estilo poco claro", cab
    return {"usuario": usuario, "estilo": estilo, "margen": round(margen, 4), "seguidores": int(seg), "publicaciones_30d": len(filas),
            "fotos_ropa": f"{len(con_ropa)} de {miradas}", "ejemplos": [f.get("media_permalink") for f in filas[:3] if f.get("media_permalink")],
            "miniaturas": [str(r) for r in con_ropa[:3]]}, "", cab


def orden_candidatas(cands: dict) -> list[str]:
    """Primero las más citadas, alternando España y EE. UU. para que no se llene de un solo mercado; los empates, mezclados (no por orden alfabético)."""
    por = {"ES": [], "US": []}
    for h, c in sorted(cands.items(), key=lambda kv: (-len(kv[1]["donde"]), -kv[1]["veces"], hashlib.md5(kv[0].encode()).hexdigest())):
        por.setdefault(c["mercado"], []).append(h)
    out = []
    while any(por.values()):
        for lista in por.values():
            if lista:
                out.append(lista.pop(0))
    return out


def elegir(aptas: dict) -> dict[str, str]:
    """Como mucho una cuenta por estilo: la más citada y, a igualdad, la de estilo más claro."""
    mejor = {}
    for h, f in sorted(aptas.items(), key=lambda kv: (len(kv[1].get("donde", [])), kv[1]["margen"]), reverse=True):
        mejor.setdefault(f["estilo"], h)
    return mejor


def podar(estado: dict, fotos: dict, hoy) -> list[dict]:
    """Quita las añadidas solas que en 3 semanas no han dado ninguna foto útil y, si aún sobran, las que menos han dado (entre las que ya tienen 3 semanas)."""
    utiles = collections.Counter(str(v.get("referente", "")).lower() for v in fotos.values() if not v.get("descartada") and v.get("fuente") == "instagram")
    viejas = [c for c in estado["cuentas"] if (hoy - datetime.fromisoformat(c["alta"]).date()).days >= DIAS_PODA]
    fuera = {c["usuario"]: "en 3 semanas no ha dado ninguna foto útil" for c in viejas if not utiles[c["usuario"]]}
    sobran = len(estado["cuentas"]) - len(fuera) - TOPE_AUTO
    for c in sorted((c for c in viejas if c["usuario"] not in fuera), key=lambda c: utiles[c["usuario"]])[:max(0, sobran)]:
        fuera[c["usuario"]] = f"se pasaba del tope de {TOPE_AUTO} y era de las que menos fotos daban"
    bajas = [{"usuario": u, "fecha": hoy.isoformat(), "motivo": mot} for u, mot in fuera.items()]
    estado["cuentas"] = [c for c in estado["cuentas"] if c["usuario"] not in fuera]
    estado["bajas"] += bajas
    return bajas


# ---------------------------------------------------------------- ejecución
def ejecutar(ahora: datetime | None = None, abrir=urllib.request.urlopen, revistas=None, evaluar_=None, preparar=None, leer=None, centros=None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    hoy = ahora.date()
    tp.TD.mkdir(parents=True, exist_ok=True)
    estado = leer_estado()
    fijas = json.loads(tp.FUENTES.read_text(encoding="utf-8"))["fuentes"]
    ig_fijas = [s for s in fijas if s["tipo"] == "instagram"]
    propias = {s["valor"].lstrip("@").lower() for s in ig_fijas} | {str(s["referente"]).lower() for s in ig_fijas}
    fotos = tp.cargar(tp.FOTOS)
    problemas = []
    bajas = podar(estado, fotos, hoy)

    token = im.limpiar_token(os.environ.get("META_IG_TOKEN", ""))
    if not token:
        raise SystemExit("Falta META_IG_TOKEN.")
    candidatos_token, ig_id, _, _ = (preparar or im.preparar)(token, os.environ.get("META_IG_USER_ID", "").strip())
    token = candidatos_token[0]
    centros = centros or centroides(fotos, tp.cargar_emb(), propias)
    if len(centros) < 2:
        raise SystemExit("No hay fotos acumuladas suficientes para saber el estilo de una cuenta nueva.")

    cands, mudas = (revistas or de_revistas)(abrir)
    print(f"Revistas: {len(cands)} cuentas en {len(REVISTAS) - len(mudas)} medios" + (f" (sin nada: {', '.join(mudas)})" if mudas else ""), flush=True)
    # menciones en los pies de foto de cuentas propias (un grupo distinto cada semana)
    grupo = im.rotar(sorted(ig_fijas, key=lambda s: s["valor"].lower()), hoy.isocalendar()[1] * CUENTAS_MENCIONES)[:CUENTAS_MENCIONES]
    corte, uso, n_menc = ahora - timedelta(days=35), 0.0, 0
    for s in grupo:
        if uso >= CUOTA_TOPE / 2:   # la otra mitad de la cuota es para comprobar candidatas
            break
        u = s["valor"].lstrip("@").lower()
        try:
            filas, info = (leer or im.leer_cuenta)(ig_id, u, token, corte, limite=12, paginas=1, con_hijos=False)
        except im.MetaError as e:
            problemas.append(f"Instagram no ha dejado leer los pies de foto: {e}")
            break
        uso = im.uso_app(info.get("cabeceras")) or uso
        for h in menciones(filas, u):
            c = cands.setdefault(h, {"donde": set(), "veces": 0, "mercado": s["mercado"], "origen": "mención"})
            c["donde"].add("@" + u)
            c["veces"] += 1
            n_menc += 1
    print(f"Menciones en pies de foto: {n_menc}", flush=True)

    ya = propias | RECHAZADAS | {c["usuario"] for c in estado["cuentas"]} | {b["usuario"] for b in estado["bajas"]}
    limite_vista = (hoy - timedelta(days=DIAS_RESERVA)).isoformat()
    estado["vistas"] = {u: f for u, f in estado["vistas"].items() if f >= limite_vista}
    reserva = {u: f for u, f in estado["reserva"].items() if f["vista"] >= limite_vista and u not in ya and f["margen"] >= MARGEN_CLARO}
    cands = {h: c for h, c in cands.items() if h not in ya and h not in estado["vistas"] and h not in reserva}
    print(f"Candidatas nuevas: {len(cands)} (en reserva de otras semanas: {len(reserva)})", flush=True)

    carpeta = Path(tempfile.mkdtemp(prefix="descubridor_"))
    aptas, evaluadas, motivos = {}, 0, collections.Counter()
    for h in orden_candidatas(cands):
        cubiertos = {f["estilo"] for f in list(aptas.values()) + list(reserva.values())}
        if evaluadas >= MAX_EVALUADAS or uso >= CUOTA_TOPE or len(cubiertos) >= len(ESTILOS):
            break
        try:
            ficha, motivo, cab = (evaluar_ or evaluar)(h, ig_id, token, centros, carpeta, ahora)
        except im.MetaError as e:
            problemas.append(f"Instagram ha cortado la comprobación de candidatas: {e}")
            break
        evaluadas += 1
        uso = im.uso_app(cab) or uso
        if ficha is None:
            motivos[motivo] += 1
            estado["vistas"][h] = hoy.isoformat()
            continue
        c = cands[h]
        aptas[h] = {**ficha, "mercado": c["mercado"], "origen": c["origen"], "donde": sorted(c["donde"]), "vista": hoy.isoformat()}
        print(f"  apta: {h} → {ficha['estilo']} · {ficha['fotos_ropa']} con ropa", flush=True)

    todas = {**reserva, **aptas}
    mejores = elegir(todas)
    anadidas = []
    for estilo in ESTILOS:
        h = mejores.get(estilo)
        if not h:
            continue
        f = todas.pop(h)
        estado["cuentas"].append({k: v for k, v in f.items() if k not in ("miniaturas", "vista")} | {"alta": hoy.isoformat()})
        anadidas.append(f)
    estado["reserva"] = {u: {k: v for k, v in f.items() if k != "miniaturas"} for u, f in todas.items()}
    sin = {e: "ninguna cuenta nueva de este estilo ha pasado el filtro" for e in ESTILOS if e not in mejores}
    estado["ultima"] = {"fecha": hoy.isoformat(), "anadidas": [f["usuario"] for f in anadidas], "sin": sin, "bajas": bajas, "candidatas": len(cands), "evaluadas": evaluadas,
                        "descartes": dict(motivos), "medios_sin_nada": mudas, "problemas": problemas, "en_reserva": len(todas)}
    salida_fichero().write_text(json.dumps(estado, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    correo_fichero().write_text(json.dumps({"anadidas": anadidas, "ultima": estado["ultima"], "total_auto": len(estado["cuentas"])}, ensure_ascii=False, default=list), encoding="utf-8")
    print(f"\nComprobadas {evaluadas}; añadidas {len(anadidas)}: {', '.join(f['usuario'] + ' (' + f['estilo'] + ')' for f in anadidas) or 'ninguna'}. En reserva: {len(todas)}.")
    print(f"Descartes: {dict(motivos)}")
    return estado


# ---------------------------------------------------------------- correo
def donde_salio(f: dict) -> str:
    lugares = ", ".join(f.get("donde", [])[:3])
    return f"la mencionan {lugares}" if f.get("origen") == "mención" else f"sale en {lugares}"


def componer(datos: dict) -> tuple[str, str, str, list[tuple[str, Path]]]:
    """(asunto, texto, html, [(cid, miniatura)])."""
    u, anadidas = datos["ultima"], datos["anadidas"]
    esc = html.escape
    n = len(anadidas)
    asunto = f"Cuentas nuevas de moda: {n} {'añadida' if n == 1 else 'añadidas'}" if n else "Cuentas nuevas de moda: ninguna esta vez"
    intro = f"He comprobado {u['evaluadas']} cuentas y he añadido {n} a las que lee el programa. No tienes que hacer nada: entran en la lectura del lunes."
    texto, trozos, fotos = [intro, ""], [f"<p style='font-size:15px'>{esc(intro)}</p>"], []
    por_estilo = {f["estilo"]: f for f in anadidas}
    for e, nombre in ESTILOS.items():
        f = por_estilo.get(e)
        if not f:
            texto.append(f"{nombre}: {u['sin'].get(e, 'sin cuenta nueva')}.")
            trozos.append(f"<h3 style='margin:18px 0 2px'>{esc(nombre)}</h3><div style='color:#777'>{esc(u['sin'].get(e, 'sin cuenta nueva'))}.</div>")
            continue
        url = f"https://www.instagram.com/{f['usuario']}/"
        datos_f = f"{f['mercado']} · {f['seguidores']:,}".replace(",", ".") + f" seguidores · {f['fotos_ropa']} fotos con ropa · {donde_salio(f)}"
        texto += [f"{nombre}: @{f['usuario']}  {url}", f"   {datos_f}"]
        imgs = ""
        for i, ruta in enumerate(f.get("miniaturas", [])):
            cid = f"{f['usuario']}_{i}"
            fotos.append((cid, Path(ruta)))
            imgs += f"<img src='cid:{esc(cid)}' width='150' style='margin:6px 6px 0 0;vertical-align:top'>"
        trozos.append(f"<h3 style='margin:18px 0 2px'>{esc(nombre)}: <a href='{esc(url)}'>@{esc(f['usuario'])}</a></h3><div style='font-size:13px;color:#555'>{esc(datos_f)}</div>{imgs}")
    extra = [f"Se ha quitado @{b['usuario']}: {b['motivo']}." for b in u.get("bajas", [])] + u.get("problemas", [])
    if u.get("medios_sin_nada"):
        extra.append("Revistas que hoy no han dado ninguna cuenta: " + ", ".join(u["medios_sin_nada"]) + ".")
    pie = ["El estilo lo decide el programa comparando sus fotos con las que ya tienes (acierta unas 7 de cada 10).",
           "No las sigo en Instagram: la API de Meta no lo permite y el programa las lee igual.",
           "Si alguna no te gusta, dímelo en el chat y la quito. La que en 3 semanas no dé fotos útiles se quita sola."]
    texto += [""] + extra + pie
    trozos.append("<hr style='margin-top:22px'>" + "".join(f"<p style='font-size:13px;color:#555'>{esc(x)}</p>" for x in extra + pie))
    return asunto, "\n".join(texto), "<div style='font-family:Helvetica,Arial,sans-serif;max-width:640px'>" + "".join(trozos) + "</div>", fotos


def correo() -> None:
    import revista_semanal as rs
    from PIL import Image
    import io
    datos = json.loads(correo_fichero().read_text(encoding="utf-8"))
    asunto, texto, doc, fotos = componer(datos)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"], msg["Date"] = asunto, os.environ.get("MAIL_FROM") or os.environ["SMTP_USER"], os.environ["MAIL_TO"], formatdate()
    msg.set_content(texto)
    msg.add_alternative(doc, subtype="html")
    parte = msg.get_payload()[1]
    for cid, ruta in fotos:
        if not ruta.exists():
            continue
        im_ = Image.open(ruta).convert("RGB")
        im_.thumbnail((300, 375))
        b = io.BytesIO()
        im_.save(b, "JPEG", quality=80)
        parte.add_related(b.getvalue(), "image", "jpeg", cid=f"<{cid}>")
    rs.enviar_mensaje(msg)
    print("Correo enviado.")


def main():
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "ejecutar":
        ejecutar()
    elif orden == "correo":
        correo()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
