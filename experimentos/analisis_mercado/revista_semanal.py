#!/usr/bin/env python3
"""
Revista semanal de tendencias de prenda (11 de octubre de 2026, a petición de Víctor: «algo como una revista semanal» con los cambios del mercado, el acierto y lo que ha considerado).

Lee lo que deja `tendencia_prenda.py` en `tendencia_datos/` (informe, fotos, prendas, fuentes, fiabilidad, comparación geek-urbano) y compone un correo HTML con aspecto de revista:
  01 Lo que se lleva (por estilo y mercado, con margen y confianza de cada cifra y fotos de ejemplo) · 02 Qué ha cambiado (4 semanas frente a las 4 anteriores, y las novedades de la semana)
  03 Geek frente a urbano · 04 Cuánto fiarte (acierto medido por Víctor y señales internas) · 05 Qué ha considerado (fuentes, filtros y método).
Es HTML de correo (tablas, estilos en línea, sin imágenes remotas): las fotos van incrustadas por CID y el HTML se mantiene por debajo de los ~100 KB que Gmail recorta.

Uso:
  python3 revista_semanal.py generar [--salida DIR] [--as-of AAAA-MM-DD] [--sin-fotos]    escribe revista.html, revista_vista.html (fotos incrustadas, para abrir en un navegador) y revista.txt
  python3 revista_semanal.py enviar  [--salida DIR] [--as-of …] [--sin-fotos]              lo genera y lo manda (variables: SMTP_USER, SMTP_PASSWORD, MAIL_TO; opcional SMTP_HOST, SMTP_PORT, MAIL_FROM)
  python3 revista_semanal.py aviso-fallo --paso TEXTO [--enlace URL]                        correo corto cuando la tarea semanal falla
Variables: TENDENCIA_DATOS (carpeta de datos, por defecto tendencia_datos/).
"""
from __future__ import annotations

import argparse
import base64
import collections
import datetime as dt
import hashlib
import html
import io
import json
import math
import os
import re
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

from PIL import Image

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import tendencia_prenda as tp  # noqa: E402  (FAMILIA, valida, temporada, MIN_FOTOS…)

TD = tp.TD
PETICIONES = AQUI / "peticiones.json"  # lo que hace falta que decida o haga Víctor y no se deduce de los datos (se edita a mano)
PRIMERA = dt.date(2026, 10, 12)      # lunes de la primera edición programada (Nº 1)
VENTANA = 28                          # días de «las últimas semanas» frente a «las anteriores»
MIN_VENTANA = 8                       # fotos mínimas en cada ventana para compararlas
LADO_FOTO = 112                       # miniaturas de prendas (px)
MAX_HTML = 95_000                     # Gmail recorta el HTML a partir de ~102 KB

ESTILO = tp.NOMBRE_ESTILO
MERCADO = {"ES": "España", "US": "EEUU", "Biblioteca": "tus fotos aprobadas"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
NOMBRE_TEMP = lambda t: {"muestra": "muestra de referencia"}.get(t, t.replace("OI ", "otoño-invierno ").replace("PV ", "primavera-verano "))

# paleta editorial (papel, tinta, dos acentos por estilo)
INK, PAPEL, TARJETA, LINEA, SUAVE = "#1d1b16", "#f1ebdf", "#fffdf8", "#ddd4c3", "#6b655a"
COL = {"urbano": "#b5441f", "geek": "#6b4ba1", "clasico": "#2f4a6b", "old_money": "#4d6b3a", "lujo": "#a37b16", "bohemio": "#b0527a", "convencional": "#5c6670"}
OK, AVISO, MAL, AZUL = "#2e7d4f", "#a86a10", "#a8433a", "#2f4a6b"
SERIF = "Georgia,serif"   # listas cortas: se repiten cientos de veces y Gmail recorta el correo
SANS = "Helvetica,Arial,sans-serif"
esc = html.escape


# ---------------------------------------------------------------- utilidades
def pct(x: float, d: int = 0) -> str:
    return (f"{100 * x:.{d}f}".replace(".", ",")) + " %"


def num(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def mezcla(hex_: str, k: float) -> str:
    """El color mezclado con blanco (k = 1 el color, 0 blanco)."""
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    f = lambda c: round(255 - (255 - c) * k)
    return f"#{f(r):02x}{f(g):02x}{f(b):02x}"


def leer(nombre: str, defecto=None):
    f = TD / nombre
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else defecto


def fecha_iso(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(max(p * (1 - p) / n + z * z / (4 * n * n), 0.0)) / d
    return max(0.0, c - h), min(1.0, c + h)


def p_dos_proporciones(k1: int, n1: int, k2: int, n2: int) -> float:
    """p de dos colas de la diferencia de dos proporciones (aproximación normal con proporción conjunta)."""
    if n1 == 0 or n2 == 0:
        return 1.0
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = abs(k1 / n1 - k2 / n2) / se
    return math.erfc(z / math.sqrt(2))


def edicion(as_of: dt.date) -> tuple[int, int, str]:
    """(número de edición, semana ISO, fecha larga) del lunes de esa semana."""
    # de sábado a domingo es la edición del lunes siguiente (una prueba manual el domingo por la noche cuenta para ese lunes)
    lunes = as_of - dt.timedelta(days=as_of.weekday()) if as_of.weekday() < 5 else as_of + dt.timedelta(days=7 - as_of.weekday())
    n = max(1, (lunes - PRIMERA).days // 7 + 1)
    return n, lunes.isocalendar()[1], f"{DIAS[lunes.weekday()]} {lunes.day} de {MESES[lunes.month - 1]} de {lunes.year}"


# ---------------------------------------------------------------- piezas de HTML
def etiqueta_conf(c: str | None) -> str:
    if not c:
        return ""
    col = {"alta": OK, "media": AZUL, "baja": MAL}[c]
    return f'<span style="font:700 10px {SANS};letter-spacing:.06em;text-transform:uppercase;color:{col};border:1px solid {col};border-radius:9px;padding:1px 6px;white-space:nowrap">confianza {c}</span>'


def chip_corto(c: str | None) -> str:
    if not c:
        return ""
    col = {"alta": OK, "media": AZUL, "baja": MAL}[c]
    return f'<span style="font:700 11px {SANS};letter-spacing:.04em;text-transform:uppercase;color:{col}">{c}</span>'


def barra(cuota: float, lo: float, hi: float, color: str, escala: float) -> str:
    """Barra de una cuota: oscuro hasta el mínimo, tono medio hasta la cifra (marca negra) y tono claro hasta el máximo (margen del 95 %)."""
    a, b, c = lo / escala * 100, max(cuota - lo, 0) / escala * 100, max(hi - cuota, 0) / escala * 100
    resto = max(100 - a - b - c, 0)
    celda = lambda w, bg, extra="": f'<td width="{w:.1f}%" height="8" bgcolor="{bg}" style="font-size:0;line-height:0;{extra}">&nbsp;</td>' if w > 0.05 else ""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse"><tr>'
            + celda(a, color) + celda(b, mezcla(color, .55), f"border-right:2px solid {INK}") + celda(c, mezcla(color, .22)) + celda(resto, "#e9e2d3") + "</tr></table>")


def barra_div(dif: float, lo: float, hi: float, escala: float, col_pos: str | None = None, col_neg: str | None = None) -> str:
    """Barra que sale del centro: a la derecha, más frecuente en el primer grupo (geek); a la izquierda, en el segundo (urbano); el tono claro llega hasta el extremo del margen del 95 %."""
    col = (col_pos or COL["geek"]) if dif >= 0 else (col_neg or COL["urbano"])
    w_main = abs(dif) / escala * 50
    w_ext = (max(hi - dif, 0) if dif >= 0 else max(-lo - abs(dif), 0)) / escala * 50
    resto = max(50 - w_main - w_ext, 0)
    fondo = "#e9e2d3"
    c = lambda w, bg: f'<td width="{w:.1f}%" height="9" bgcolor="{bg}" style="font-size:0;line-height:0">&nbsp;</td>' if w > 0.05 else ""
    if dif >= 0:
        izq, der = c(50, fondo), c(w_main, col) + c(w_ext, mezcla(col, .25)) + c(resto, fondo)
    else:
        izq, der = c(resto, fondo) + c(w_ext, mezcla(col, .25)) + c(w_main, col), c(50, fondo)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse"><tr>{izq}'
            f'<td width="2" bgcolor="{INK}" style="font-size:0;line-height:0">&nbsp;</td>{der}</tr></table>')


def seccion(n: str, titulo: str, entradilla: str = "") -> str:
    ent = f'<p style="margin:6px 0 0;font:15px/1.5 {SANS};color:{SUAVE}">{entradilla}</p>' if entradilla else ""
    return (f'<tr><td style="padding:34px 28px 6px"><div style="font:700 12px {SANS};letter-spacing:.14em;color:{COL["urbano"]}">{n}</div>'
            f'<h2 style="margin:2px 0 0;font:700 25px/1.2 {SERIF};color:{INK}">{titulo}</h2>{ent}'
            f'<div style="height:2px;background:{INK};margin-top:12px;font-size:0;line-height:0">&nbsp;</div></td></tr>')


def caja(contenido: str, pad: str = "10px 28px") -> str:
    return f'<tr><td style="padding:{pad};font:15px/1.55 {SANS};color:{INK}">{contenido}</td></tr>'


def nota(texto: str) -> str:
    return f'<div style="font:13px/1.5 {SANS};color:{SUAVE}">{texto}</div>'


# ---------------------------------------------------------------- datos
def miniatura(fid: str, idx: int, prendas: dict) -> bytes | None:
    """JPEG cuadrado centrado en una prenda (su recuadro y un 10 % más); None si la foto no está en la caché."""
    ruta = tp.m.IMG / f"{fid}.jpg"
    if not ruta.exists():
        return None
    try:
        x1, y1, x2, y2 = prendas[fid]["prendas"][idx]["caja"]
        im = Image.open(ruta).convert("RGB")
        W, H = im.size
        lado = min(max(x2 - x1, y2 - y1) * 1.1, W, H)
        izq = min(max(0, (x1 + x2) / 2 - lado / 2), W - lado)
        arr = min(max(0, (y1 + y2) / 2 - lado / 2), H - lado)
        c = im.crop((int(izq), int(arr), int(izq + lado), int(arr + lado))).resize((LADO_FOTO * 2, LADO_FOTO * 2), Image.LANCZOS)   # el doble de píxeles para pantallas nítidas
        b = io.BytesIO()
        c.save(b, "JPEG", quality=70, optimize=True)
        return b.getvalue()
    except Exception:  # noqa: BLE001 -- una miniatura que falla no tumba la revista
        return None


class Fotos:
    """Reúne las miniaturas de la revista con su identificador de contenido (cid)."""

    def __init__(self, activo: bool, fotos_d: dict | None = None):
        self.activo, self.items, self.fotos_d = activo, {}, fotos_d

    def cid(self, fid: str, idx: int, prendas: dict) -> str | None:
        if not self.activo:
            return None
        clave = f"{fid}-{idx}"
        if clave not in self.items:
            if self.fotos_d is not None:
                tp.asegurar_imagen(fid, self.fotos_d)   # en la nube la caché de fotos empieza vacía: se vuelve a bajar la de los ejemplos
            b = miniatura(fid, idx, prendas)
            self.items[clave] = b
        if self.items[clave] is None:
            return None
        return "f" + hashlib.sha1(clave.encode()).hexdigest()[:10]

    def bytes_de(self, cid: str) -> bytes | None:
        for clave, b in self.items.items():
            if b is not None and "f" + hashlib.sha1(clave.encode()).hexdigest()[:10] == cid:
                return b
        return None


def tira_fotos(ejemplos: list[tuple[str, int, str]], fotos: Fotos, prendas: dict, columnas: int = 4) -> str:
    """Una fila de miniaturas con su pie que se adapta al ancho (en el móvil se encogen). ejemplos = [(foto, índice, pie)]."""
    celdas = []
    for fid, i, pie in ejemplos[:columnas]:
        cid = fotos.cid(fid, i, prendas)
        if not cid:
            continue
        celdas.append(f'<td width="{100 // columnas}%" valign="top" align="left" style="padding:0 6px 0 0"><img src="cid:{cid}" width="{LADO_FOTO}" height="{LADO_FOTO}" alt="{esc(pie)}" '
                      f'style="display:block;border:0;border-radius:4px;background:#eee8dc;width:100%;max-width:{LADO_FOTO}px;height:auto"><div style="font:11px/1.3 {SANS};color:{SUAVE};padding-top:3px">{esc(pie)}</div></td>')
    if not celdas:
        return ""
    celdas += [f'<td width="{100 // columnas}%">&nbsp;</td>'] * (columnas - len(celdas))
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:10px;table-layout:fixed"><tr>{"".join(celdas)}</tr></table>'


def grupo_actual(informe: dict, estilo: str, mercado: str, temporada: str) -> dict | None:
    cand = [g for g in informe["grupos"] if g["estilo"] == estilo and g["mercado"] == mercado]
    exacto = [g for g in cand if g["temporada"] == temporada]
    return (exacto or sorted(cand, key=lambda g: -g["fotos_con_prenda"]) or [None])[0]


def bloque_grupo(g: dict, fotos: Fotos, prendas: dict, hoy_temp: str) -> str:
    col = COL[g["estilo"]]
    filas = [f for f in g["prendas"] if f["cuota"] is not None][:5]
    cab = (f'<div style="font:700 13px {SANS};letter-spacing:.08em;text-transform:uppercase;color:{col}">{ESTILO[g["estilo"]]} · {MERCADO.get(g["mercado"], g["mercado"])}</div>'
           f'<div style="font:700 19px/1.25 {SERIF};margin:2px 0 2px">{esc(NOMBRE_TEMP(g["temporada"]).capitalize())}</div>'
           + nota(f'{g["fotos_con_prenda"]} fotos con prenda visible (pesan como {str(g["fotos_efectivas"]).replace(".", ",")} independientes). Fuentes: '
                  + esc(", ".join(f"{k} {v}" for k, v in list(g["fuentes"].items())[:5])) + "."))
    if not g.get("etiquetadas_con_modelo_grande", True):
        cab += nota(f'<b style="color:{AVISO}">Ojo:</b> algunas prendas de este grupo aún no las ha etiquetado el modelo grande y usan el tipo de CLIP, menos fiable; se corrige en cuanto termina esa etapa.')
    if g["temporada"] != hoy_temp and g["temporada"] != "muestra":
        cab += nota(f'<b style="color:{AVISO}">Ojo:</b> no hay fotos suficientes de {esc(NOMBRE_TEMP(hoy_temp))}; se enseña {esc(NOMBRE_TEMP(g["temporada"]))}.')
    if not filas:
        return cab + nota("Ningún tipo de prenda llega a las 5 fotos necesarias para enseñar una cifra.")
    escala = max(f["ic"][1] for f in filas) * 1.02
    cuerpo = []
    for f in filas:
        cuerpo.append(
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px"><tr>'
            f'<td style="font:600 15px {SANS}">{esc(f["tipo"])} {etiqueta_conf(f["confianza"])}</td>'
            f'<td align="right" style="font:700 16px {SERIF};white-space:nowrap">{pct(f["cuota"])}</td></tr>'
            f'<tr><td colspan="2" style="padding-top:4px">{barra(f["cuota"], f["ic"][0], f["ic"][1], col, escala)}</td></tr>'
            f'<tr><td colspan="2" style="font:12px {SANS};color:{SUAVE};padding-top:3px">{f["fotos"]} fotos · margen del 95 %: de {pct(f["ic"][0])} a {pct(f["ic"][1])}'
            + (f' · <span style="color:{MAL}">{esc(f["aviso"])}</span>' if f.get("aviso") else "") + '</td></tr></table>')
    ejemplos = []
    for ronda in range(3):   # reparte los ejemplos entre los tipos: el primero de cada uno, luego el segundo…
        for f in filas[:4]:
            if len(f["ejemplos"]) > ronda and len(ejemplos) < 4:
                ejemplos.append((f["ejemplos"][ronda][0], f["ejemplos"][ronda][1], f["tipo"]))
    atr = []
    for c, et in (("forma", "Forma"), ("estampado", "Estampado"), ("tejido", "Tejido")):
        a = (g.get("atributos") or {}).get(c)
        if a:
            top = list(a["reparto"].items())[:3]
            atr.append(f'<b>{et}</b> ({etiqueta_conf(a["confianza"])}): ' + " · ".join(f'{esc(k)} {pct(v / a["n"])}' for k, v in top))
    cols = list((g.get("colores") or {}).items())[:4]
    extra = ""
    if atr:
        extra += f'<div style="font:13px/1.7 {SANS};margin-top:12px;color:{INK}">' + "<br>".join(atr) + "</div>"
    if cols:
        extra += f'<div style="font:12px/1.5 {SANS};color:{SUAVE};margin-top:6px">Colores más vistos: ' + ", ".join(f"{esc(k)} ({v})" for k, v in cols) + " · el color tiende a «negro»: confianza baja.</div>"
    return cab + "".join(cuerpo) + tira_fotos(ejemplos, fotos, prendas) + extra


# ---------------------------------------------------------------- cambios
def comparar_ventanas(as_of: dt.datetime, fotos_d: dict, prendas: dict) -> tuple[list[dict], dict]:
    """Últimas VENTANA días frente a los VENTANA anteriores, por estilo y mercado (solo mercados reales): cuota de fotos por tipo, con p de la diferencia."""
    g = {}
    for k, v in fotos_d.items():
        if v.get("descartada") or k not in prendas or v["mercado"] not in ("ES", "US") or not v.get("fecha"):
            continue
        edad = (as_of - fecha_iso(v["fecha"])).days
        if edad < 0 or edad >= 2 * VENTANA:
            continue
        tipos = {p["tipo"] for p in prendas[k]["prendas"] if tp.valida(p)}
        if not tipos:
            continue
        w = g.setdefault((v["estilo"], v["mercado"]), {"A": [0, collections.Counter()], "B": [0, collections.Counter()]})["A" if edad < VENTANA else "B"]
        w[0] += 1
        w[1].update(tipos)
    cambios, resumen = [], {}
    for (est, mer), w in sorted(g.items()):
        nA, nB = w["A"][0], w["B"][0]
        resumen[(est, mer)] = (nA, nB)
        if nA < MIN_VENTANA or nB < MIN_VENTANA:
            continue
        for t in set(w["A"][1]) | set(w["B"][1]):
            cA, cB = w["A"][1][t], w["B"][1][t]
            if cA + cB < 5:
                continue
            cambios.append({"estilo": est, "mercado": mer, "tipo": t, "A": cA / nA, "B": cB / nB, "nA": nA, "nB": nB, "dif": cA / nA - cB / nB, "p": p_dos_proporciones(cA, nA, cB, nB)})
    cambios.sort(key=lambda c: c["p"])
    return cambios, resumen


def lunes_de(d: dt.datetime) -> dt.datetime:
    return (d - dt.timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def novedades(fotos_d: dict, estado: dict, as_of: dt.datetime) -> dict:
    """Lo que ha entrado desde el lunes de esta semana (fecha de captura). Con una ventana de 7 días se volvía a contar la segunda pasada del lunes anterior."""
    lunes = lunes_de(as_of)
    nuevas = [v for v in fotos_d.values() if v.get("capturada") and fecha_iso(v["capturada"]) >= lunes]
    utiles = [v for v in nuevas if not v.get("descartada")]
    motivos = collections.Counter(v["descartada"] for v in nuevas if v.get("descartada"))
    por_fuente = collections.Counter((v.get("referente") or "Biblioteca") for v in utiles)
    ultima = max((fecha_iso(e["ultima"]) for e in estado.values() if e.get("ultima")), default=None)
    return {"nuevas": len(nuevas), "utiles": len(utiles), "motivos": motivos, "por_fuente": por_fuente, "ultima": ultima}


PLATAFORMAS = (("instagram", "Instagram"), ("noticias", "Prensa"), ("x", "X"), ("reddit", "Reddit"))
CAUSA = {"x": "El servicio gratuito con el que se lee X (FxTwitter) falla a ratos; se reintenta varias veces y cada lunes."}


def nombres(fuentes: list[dict], tope: int = 8) -> str:
    n = [s["referente"] for s in fuentes]
    return ", ".join(n[:tope]) + (f" y {len(n) - tope} más" if len(n) > tope else "")


def parte_semana(fotos_d: dict, estado: dict, fuentes_cfg: list, avisos: dict, peticiones: list, ahora: dt.datetime) -> dict:
    """Qué ha fallado esta semana, de dónde salen las fotos (nuevas y acumuladas) y qué hace falta por parte de Víctor."""
    lunes = lunes_de(ahora)
    semanas, total = collections.Counter(), collections.Counter()
    for v in fotos_d.values():
        if v.get("descartada"):
            continue
        f = v.get("fuente") or "biblioteca"
        total[f] += 1
        if f != "biblioteca" and v.get("capturada"):
            c = fecha_iso(v["capturada"])
            semanas[(f, 0 if c >= lunes else -((c - lunes) // dt.timedelta(weeks=1)))] += 1   # 0 = esta semana, 1 = la anterior…
    unicas = {tp.sid_fuente(s): s for s in fuentes_cfg}
    filas, problemas, pide = [], [], []
    for clave, nombre in PLATAFORMAS:
        propias = [(s, estado.get(sid, {})) for sid, s in unicas.items() if s["tipo"] == clave]
        if not propias and not total[clave]:
            continue
        al_dia = [(s, e) for s, e in propias if e.get("ultima") and fecha_iso(e["ultima"]) >= lunes]
        fallan = [s for s, e in al_dia if e.get("error")]
        sin_leer = [(s, e) for s, e in al_dia if e.get("sin_lectura")]
        cerrada = tp.CERRADAS.get(clave)
        nuevas, anterior = semanas[(clave, 0)], semanas[(clave, 1)]
        media = sum(semanas[(clave, k)] for k in range(1, 5)) / 4
        responden = 0 if cerrada else len(al_dia) - len(fallan) - len(sin_leer)
        filas.append({"nombre": nombre, "responden": responden, "fuentes": len(propias), "nuevas": nuevas, "anterior": anterior, "total": total[clave],
                      "mal": bool(cerrada or fallan or (propias and not al_dia))})
        if cerrada:
            if propias:
                problemas.append(f"{nombre}: {cerrada}. Sus {len(propias)} fuentes ya no dan fotos.")
            continue
        if propias and not al_dia:
            problemas.append(f"{nombre}: esta semana no se ha consultado.")
            continue
        if fallan:
            problemas.append(f"{nombre}: {len(fallan)} de {len(propias)} fuentes no han respondido ({nombres(fallan)}). {CAUSA.get(clave, '')}".strip())
        if sin_leer:
            sin_perfil = [s for s, e in sin_leer if "profesional" in str(e.get("motivo", ""))]
            resto = [s for s, e in sin_leer if s not in sin_perfil]
            if resto:
                problemas.append(f"{nombre}: {len(resto)} de {len(propias)} cuentas sin ninguna publicación leída ({nombres(resto)}).")
            if sin_perfil:
                pide.append(f"Estas cuentas de {nombre} no se pueden leer (no son profesionales o ya no existen): {nombres(sin_perfil)}. Dime si las quito o las cambio.")
        if media >= 20 and nuevas < media / 2:
            problemas.append(f"{nombre}: {nuevas} fotos nuevas, cuando lo normal venía siendo unas {round(media)} por semana.")
        if clave == "instagram" and al_dia and len(fallan) == len(al_dia):
            if any("API access blocked" in estado.get(sid, {}).get("error", "") for sid, s in unicas.items() if s["tipo"] == clave):
                pide.append("Entra en developers.facebook.com y mira si te pide confirmar la cuenta (es lo que bloqueó la lectura en noviembre).")
            else:
                pide.append("La lectura de Instagram ha fallado entera: escríbeme en el chat y lo miro.")
    if not any(f["nuevas"] for f in filas):
        problemas.insert(0, "Esta semana no ha entrado ninguna foto nueva: las cifras son las de semanas anteriores.")
    problemas += [str(a) for a in avisos.values()]
    if "caduca" in str(avisos.get("instagram", "")):
        pide.append("Renueva el token de Instagram (guía de la app de Meta, parte 4).")
    pide += [str(p) for p in peticiones]
    filas.append({"nombre": "Tus fotos aprobadas", "responden": None, "fuentes": None, "nuevas": None, "anterior": None, "total": total["biblioteca"], "mal": False})
    return {"desde": lunes, "filas": filas, "problemas": problemas, "peticiones": pide,
            "nuevas": sum(f["nuevas"] or 0 for f in filas), "anterior": sum(f["anterior"] or 0 for f in filas), "total": sum(total.values())}


def parte_cuentas(auto: dict, fotos_d: dict, ahora: dt.datetime) -> list[str]:
    """Qué ha hecho el descubridor de cuentas (cuentas_auto.json), en líneas cortas; cada @cuenta sale luego como enlace a su perfil. Vacío si nunca se ha ejecutado."""
    u = (auto or {}).get("ultima") or {}
    if not u:
        return []
    hace = (ahora.date() - dt.date.fromisoformat(u["fecha"])).days
    utiles = collections.Counter(str(v.get("referente", "")).lower() for v in fotos_d.values() if not v.get("descartada") and v.get("fuente") == "instagram")
    nuevas, antes = [], []
    for c in auto.get("cuentas", []):
        (nuevas if (ahora.date() - dt.date.fromisoformat(c["alta"])).days <= 7 else antes).append(c)
    out = [f"El buscador de cuentas nuevas no se ejecuta desde hace {hace} días."] if hace > 8 else []
    for c in nuevas:
        n = utiles[c["usuario"]]
        out.append(f'Nueva: @{c["usuario"]} · {c["estilo"].replace("_", " ")}{"" if c.get("claro") else " (estilo dudoso)"} · {n} {"foto útil" if n == 1 else "fotos útiles"} hasta ahora')
    if not nuevas:
        out.append("Esta semana no se ha añadido ninguna cuenta.")
    if u.get("sin") and hace <= 8:
        out.append("Última búsqueda sin cuenta nueva en: " + ", ".join(e.replace("_", " ") for e in u["sin"]) + ".")
    if antes:
        out.append("De semanas anteriores: " + ", ".join(f'@{c["usuario"]}' for c in antes) + ".")
    out += [f'Quitada @{b["usuario"]}: {b["motivo"]}.' for b in u.get("bajas", [])]
    out += list(u.get("problemas", []))
    if nuevas or antes:
        out.append("Toca un nombre para abrir el perfil y dar a «Seguir» (hazlo desde tendencias.moda_ si quieres que aprenda su algoritmo).")
    return out


def enlazar_cuentas(texto: str) -> str:
    """El texto escapado, con cada @cuenta convertida en enlace a su perfil de Instagram."""
    return re.sub(r"@([A-Za-z0-9._]*[A-Za-z0-9_])", lambda x: f'<a href="https://www.instagram.com/{x[1]}/" style="font-weight:700">@{x[1]}</a>', esc(texto))


def bloque_estado(p: dict) -> str:
    """El parte, arriba del todo: qué falla, qué necesito de ti y de dónde salen las fotos."""
    def lista(items: list[str], vacia: str, pintar=esc) -> str:
        if not items:
            return f'<div style="font:14px/1.5 {SANS};margin-top:4px">{vacia}</div>'
        return (f'<ul style="margin:6px 0 0;padding-left:18px;font:14px/1.5 {SANS}">'
                + "".join(f'<li style="margin:0 0 5px">{pintar(i)}</li>' for i in items) + "</ul>")
    color = MAL if p["problemas"] else OK
    n = len(p["problemas"])
    rotulo = f'{n} {"aviso" if n == 1 else "avisos"}' if n else "todo en orden"
    cab = lambda s, d="right": f'<td align="{d}" style="padding:0 0 4px 6px;font:700 10px {SANS};letter-spacing:.04em;color:{SUAVE}">{s}</td>'
    celda = lambda s, extra="", d="right": f'<td align="{d}" style="padding:5px 0 5px 6px;border-top:1px solid {LINEA};font:13px {SANS};{extra}">{s}</td>'
    vacio = lambda x: "—" if x is None else num(x)
    filas = "".join("<tr>" + celda(esc(f["nombre"]), "padding-left:0;", "left")
                    + celda("—" if f["fuentes"] is None else f'{f["responden"]} de {f["fuentes"]}', f"color:{MAL};font-weight:700" if f["mal"] else "")
                    + celda(vacio(f["nuevas"]), "font-weight:700") + celda(vacio(f["anterior"]), f"color:{SUAVE}") + celda(num(f["total"])) + "</tr>" for f in p["filas"])
    filas += ("<tr>" + celda("<b>Total</b>", "padding-left:0;", "left") + celda("") + celda(f'<b>{num(p["nuevas"])}</b>')
              + celda(num(p["anterior"]), f"color:{SUAVE}") + celda(f'<b>{num(p["total"])}</b>') + "</tr>")
    titulito = lambda s: f'<div style="font:700 15px {SERIF};margin-top:14px">{s}</div>'
    return (f'<tr><td style="padding:18px 28px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{TARJETA};border:1px solid {LINEA};border-left:4px solid {color}">'
            f'<tr><td style="padding:14px 18px"><div style="font:700 12px {SANS};letter-spacing:.14em;color:{color}">ESTADO DE ESTA SEMANA · {rotulo.upper()}</div>'
            + titulito("Qué falla") + lista(p["problemas"], "Nada: todas las fuentes han respondido.")
            + titulito("Qué necesito de ti") + lista(p["peticiones"], "Nada.")
            + ((titulito("Cuentas nuevas para seguir") + lista(p["cuentas"], "", enlazar_cuentas)) if p.get("cuentas") else "")
            + titulito("De dónde salen las fotos")
            + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:6px"><tr>{cab("ORIGEN", "left")}{cab("RESPONDEN")}{cab("NUEVAS")}{cab("SEM. ANT.")}{cab("TOTAL")}</tr>{filas}</table>'
            + nota(f'Fotos útiles (con persona y ropa, sin repetidas). «Nuevas»: desde el lunes {p["desde"].day} de {MESES[p["desde"].month - 1]}.')
            + "</td></tr></table></td></tr>")


def texto_estado(p: dict) -> list[str]:
    out = ["ESTADO DE ESTA SEMANA", "Qué falla:"] + ([f"- {x}" for x in p["problemas"]] or ["- Nada."])
    out += ["Qué necesito de ti:"] + ([f"- {x}" for x in p["peticiones"]] or ["- Nada."])
    out += (["Cuentas nuevas para seguir:"] + [f"- {x}" for x in p["cuentas"]]) if p.get("cuentas") else []
    out += [f"  https://www.instagram.com/{h}/" for x in p.get("cuentas", []) if x.startswith("Nueva: ") for h in re.findall(r"@([A-Za-z0-9._]*[A-Za-z0-9_])", x)]
    out += ["Fotos útiles (nuevas esta semana / acumuladas):"]
    out += [f'- {f["nombre"]}: {"—" if f["nuevas"] is None else f["nuevas"]} / {f["total"]}' + ("" if f["fuentes"] is None else f' · responden {f["responden"]} de {f["fuentes"]}') for f in p["filas"]]
    return out + [f'- Total: {p["nuevas"]} / {p["total"]}']


def fp(x: float) -> str:
    return f"{x:.3f}".replace(".", ",")


def tarjetas_estilos(p7: dict) -> list[str]:
    """Una tarjeta por estilo: su perfil de tipos de prenda y lo que lo distingue del resto de estilos (muestra de referencia de la Biblioteca)."""
    dims = {d["dimension"]: d for d in p7["dimensiones"]}
    out = []
    sep_ok = [f'{k} (p = {fp(dims[k]["global"]["p"])})' for k in ("tipo", "forma", "tejido", "estampado", "familia") if k in dims and dims[k]["global"]["p"] < 0.05]
    sin = [k for k in ("tipo", "forma", "tejido", "estampado", "familia") if k in dims and dims[k]["global"]["p"] >= 0.05]
    out.append(caja(nota("<b>Los estilos se distinguen por:</b> " + (esc(", ".join(sep_ok)) if sep_ok else "ninguna dimensión, con estos datos") + "."
                         + (" No se distinguen por: " + esc(", ".join(sin)) + "." if sin else "")), "14px 28px 0"))
    for e in p7["estilos_con_datos"]:
        col = COL.get(e, INK)
        ejemplo = next((d["estilos"][e] for d in dims.values() if e in d["estilos"]), None)
        if not ejemplo:
            continue
        perfil = (dims.get("tipo", {}).get("perfil") or {}).get(e, [])[:3]
        rasgos = sorted(((c["dif"], dn, c) for dn, d in dims.items() if e in d["estilos"] for c in d["estilos"][e]["categorias"] if c["q"] < 0.10 and c["dif"] > 0), key=lambda t: -t[0])[:4]
        menos = sorted(((c["dif"], dn, c) for dn, d in dims.items() if e in d["estilos"] for c in d["estilos"][e]["categorias"] if c["q"] < 0.10 and c["dif"] < 0), key=lambda t: t[0])[:2]
        cuerpo = (f'<div style="font:700 13px {SANS};letter-spacing:.08em;text-transform:uppercase;color:{col}">{esc(ESTILO[e])}</div>'
                  + nota(f'{ejemplo["prendas"]} prendas en {ejemplo["fotos"]} fotos.' + (" Lo más frecuente: " + esc(", ".join(f"{k.lower()} {pct(v)}" for k, v in perfil)) + "." if perfil else "")))
        if rasgos:
            escala = max(max(abs(c["ic"][0]), abs(c["ic"][1]), abs(c["dif"])) for _, _, c in rasgos) * 1.05
            filas_ = "".join(
                f'<tr><td style="padding:8px 0 0;font:600 14px {SANS}">{esc(c["categoria"])} <span style="font:12px {SANS};color:{SUAVE};font-weight:400">({dn})</span></td>'
                f'<td align="right" style="padding:8px 0 0;font:12px {SANS};color:{SUAVE};white-space:nowrap">{pct(c["estilo"])} frente a {pct(c["resto"])} en el resto</td></tr>'
                f'<tr><td colspan="2" style="padding-top:3px">{barra_div(c["dif"], c["ic"][0], c["ic"][1], escala, col, SUAVE)}</td></tr>' for _, dn, c in rasgos)
            cuerpo += f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{filas_}</table>'
        else:
            cuerpo += nota("Ningún rasgo se distingue con seguridad del resto de estilos.")
        if menos:
            cuerpo += nota("Menos que el resto: " + esc(", ".join(f'{c["categoria"]} ({dn}, {round(100 * c["dif"]):+d} pts)' for _, dn, c in menos)) + ".")
        out.append(caja(f'<div style="border-left:4px solid {col};padding:2px 0 8px 12px">{cuerpo}</div>', "16px 28px 0"))
    return out


# ---------------------------------------------------------------- composición
def componer(as_of: dt.date, con_fotos: bool) -> tuple[str, str, Fotos, dict]:
    informe, fiab = leer("informe.json"), leer("fiabilidad.json", {})
    sep, fotos_d, prendas = leer("separacion_estilos.json"), leer("fotos.json", {}), leer("prendas.json", {})
    estado, fuentes_cfg = leer("estado.json", {}), tp.leer_fuentes()
    ahora = dt.datetime.combine(as_of, dt.time(12, 0), tzinfo=dt.timezone.utc)
    nº, semana, fecha_larga = edicion(as_of)
    hoy_temp = tp.temporada(ahora.isoformat())
    fotos = Fotos(con_fotos, fotos_d)
    info = {"edicion": nº, "semana": semana}

    # --- elegir los bloques de la sección 01: un grupo por estilo y mercado reales
    bloques, vacios = [], []
    con_fuentes = {s_["estilo"] for s_ in fuentes_cfg}
    sin_fuentes = [e for e in tp.NOMBRE_ESTILO if e not in con_fuentes]
    for est in [e for e in tp.NOMBRE_ESTILO if e in con_fuentes]:
        for mer in ("ES", "US"):
            g = grupo_actual(informe, est, mer, hoy_temp)
            if g and any(f["cuota"] is not None for f in g["prendas"]):
                bloques.append(g)
            else:
                vacios.append((est, mer, g["fotos_con_prenda"] if g else 0))
    bloques.sort(key=lambda g: -g["fotos_con_prenda"])
    portada = bloques[0] if bloques else None

    # --- titular de portada
    if portada:
        top = [f for f in portada["prendas"] if f["cuota"] is not None][:2]
        nombres = " y ".join(f["tipo"].lower() for f in top)
        titular = f'{ESTILO[portada["estilo"]]} en {MERCADO[portada["mercado"]]}: {nombres} {"encabezan" if len(top) > 1 else "encabeza"} el {NOMBRE_TEMP(portada["temporada"])}'
        deck = (f'La cifra se apoya en {portada["fotos_con_prenda"]} fotos de {len(portada["fuentes"])} fuentes. '
                + ("Es una muestra pequeña: el margen es amplio y conviene leerlo como orientación." if portada["fotos_con_prenda"] < 30 else "Es una muestra con volumen suficiente para una lectura firme."))
    else:
        titular, deck = "Primera edición: todavía no hay fotos suficientes para una cifra", "Cuando haya cinco fotos por tipo de prenda, aparecerán aquí."

    # --- 30 segundos
    nov = novedades(fotos_d, estado, ahora)
    try:
        avisos = json.loads((TD / "avisos.json").read_text(encoding="utf-8")) if (TD / "avisos.json").exists() else {}
        peticiones = json.loads(PETICIONES.read_text(encoding="utf-8")) if PETICIONES.exists() else []
    except Exception:  # noqa: BLE001 -- un aviso mal escrito no puede dejar sin revista
        avisos, peticiones = {"lectura": "No se han podido leer los avisos de la cosecha."}, []
    parte = parte_semana(fotos_d, estado, fuentes_cfg, avisos, peticiones, ahora)
    parte["cuentas"] = parte_cuentas(leer("cuentas_auto.json", {}), fotos_d, ahora)
    info["problemas"] = len(parte["problemas"])
    cambios, resumen_v = comparar_ventanas(ahora, fotos_d, prendas)
    claros = [c for c in cambios if c["p"] < 0.05]
    seg = []
    seg.append(f'<b>Fotos:</b> {num(sum(1 for v in fotos_d.values() if not v.get("descartada")))} fotos útiles acumuladas'
               + ("; es la edición inaugural: todo lo reunido hasta hoy cuenta como novedad." if nº == 1 else
                  f'; esta semana entraron {nov["utiles"]} nuevas ({nov["nuevas"]} vistas).' if nov["ultima"] and nov["ultima"] >= parte["desde"] else "; esta semana no hubo cosecha nueva."))
    for g in bloques[:2]:
        top = [f for f in g["prendas"] if f["cuota"] is not None][:3]
        seg.append(f'<b>{ESTILO[g["estilo"]]} · {MERCADO[g["mercado"]]}:</b> ' + ", ".join(f'{esc(f["tipo"].lower())} {pct(f["cuota"])}' + (" (dudosa)" if f.get("aviso") else "") for f in top) + ".")
    seg.append("<b>Cambios:</b> " + (f'{len(claros)} que aguantan el azar (4 semanas frente a las 4 anteriores).' if claros else "ninguno que se distinga del azar con las fotos que hay."))
    p7 = (sep or {}).get("solo_biblioteca", {}).get("por_estilo")
    multi = bool(p7 and len(p7["estilos_con_datos"]) > 2)
    if multi:
        d = {x["dimension"]: x["global"]["p"] for x in p7["dimensiones"]}
        sep_ok = [k for k in ("tipo", "forma", "tejido", "estampado") if d.get(k, 1) < 0.05]
        seg.append(f'<b>{len(p7["estilos_con_datos"])} estilos:</b> ' + (f'se distinguen por {", ".join(sep_ok)}' if sep_ok else "no se distinguen con estos datos"))
    elif sep:
        b = sep["solo_biblioteca"]
        d = {x["dimension"]: x["global"]["p"] for x in b["dimensiones"]}
        sep_ok = [k for k in ("forma", "tejido", "tipo") if d.get(k, 1) < 0.05]
        seg.append(f'<b>Geek frente a urbano:</b> se distinguen en {", ".join(sep_ok)}' if sep_ok else "<b>Geek frente a urbano:</b> no se distinguen con estos datos")
    r = fiab.get("vlm_tipo", {}).get("revision")
    if r:
        seg[-1] += "."
        seg.append(f'<b>Acierto:</b> en tu última revisión diste por buena la valoración del modelo en el {pct(r["aceptable"] / r["n"])} del tipo de prenda (a ciegas, {pct(fiab["vlm_tipo"]["acierto"] / fiab["vlm_tipo"]["n"])}).')
    resumen = "".join(f'<li style="margin:0 0 6px">{s}</li>' for s in seg)

    h = []
    # --- cabecera y portada
    h.append(f'<tr><td style="padding:30px 28px 0"><div style="font:700 12px {SANS};letter-spacing:.2em;color:{COL["urbano"]}">TENDENCIAS DE PRENDA</div>'
             f'<div style="font:700 40px/1.05 {SERIF};margin-top:4px;letter-spacing:-.01em">La revista semanal</div>'
             f'<div style="font:13px {SANS};color:{SUAVE};margin-top:8px">Nº {nº} · semana {semana} · {fecha_larga}</div>'
             f'<div style="height:3px;background:{INK};margin-top:16px;font-size:0;line-height:0">&nbsp;</div>'
             f'<div style="font:12px {SANS};color:{SUAVE};padding-top:6px">{"Siete estilos" if multi else "Urbano y geek"} · España y EEUU · fotos públicas de {", ".join(f["nombre"].lower() if f["nombre"] == "Prensa" else f["nombre"] for f in parte["filas"][:-1] if f["nuevas"]) or "semanas anteriores"}</div></td></tr>')
    h.append(bloque_estado(parte))
    h.append(f'<tr><td style="padding:26px 28px 6px"><h1 style="margin:0;font:700 31px/1.18 {SERIF};color:{INK}">{esc(titular)}</h1>'
             f'<p style="margin:10px 0 0;font:17px/1.5 {SANS};color:{SUAVE}">{esc(deck)}</p></td></tr>')
    h.append(f'<tr><td style="padding:18px 28px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{TARJETA};border:1px solid {LINEA};border-left:4px solid {COL["urbano"]}">'
             f'<tr><td style="padding:14px 18px"><div style="font:700 12px {SANS};letter-spacing:.14em;color:{COL["urbano"]}">EN 30 SEGUNDOS</div>'
             f'<ul style="margin:10px 0 0;padding-left:18px;font:15px/1.5 {SANS}">{resumen}</ul></td></tr></table></td></tr>')

    # --- 01 lo que se lleva
    h.append(seccion("01", "Lo que se lleva", "Reparto de las fotos de la temporada por tipo de prenda. La barra oscura llega al mínimo razonable, la clara al máximo (margen del 95 %) y la marca negra señala la cifra estimada."))
    for g in bloques:
        h.append(caja(bloque_grupo(g, fotos, prendas, hoy_temp), "22px 28px 4px"))
    if vacios:
        txt = "; ".join(f'{ESTILO[e]} en {MERCADO[m]}: {n} {"foto" if n == 1 else "fotos"}' for e, m, n in vacios)
        h.append(caja(f'<div style="background:{TARJETA};border:1px solid {LINEA};padding:12px 16px">{nota("<b>Sin datos suficientes para una cifra</b> (hacen falta 5 fotos por tipo de prenda): " + esc(txt) + ".")}'
                      + (nota("Geek solo se puede describir con tu muestra de referencia (sección 03).") if any(e == "geek" for e, _, _ in vacios) else "") + "</div>", "18px 28px 0"))
    if sin_fuentes:
        h.append(caja(f'<div style="background:{TARJETA};border:1px solid {LINEA};padding:12px 16px">'
                      + nota("<b>Sin fuentes de mercado todavía:</b> " + esc(", ".join(ESTILO[e] for e in sin_fuentes)) + ". Hacen falta personas de referencia y fuentes (X, prensa, Reddit) para cada uno; mientras tanto solo se describen con tu muestra de referencia (sección 03).") + "</div>", "14px 28px 0"))

    # --- 02 qué ha cambiado
    h.append(seccion("02", "Qué ha cambiado", f"Las últimas {VENTANA // 7} semanas frente a las {VENTANA // 7} anteriores, y lo que entró esta semana."))
    if cambios:
        top = cambios[:5]
        filas = "".join(
            f'<tr><td style="padding:6px 0;border-top:1px solid {LINEA};font:600 14px {SANS}">{ESTILO[c["estilo"]]} · {MERCADO[c["mercado"]]} · {esc(c["tipo"])}</td>'
            f'<td align="right" style="padding:6px 0;border-top:1px solid {LINEA};font:14px {SANS};white-space:nowrap;color:{OK if c["dif"] > 0 else MAL}">{"▲" if c["dif"] > 0 else "▼"} {pct(c["B"])} → {pct(c["A"])}</td>'
            f'<td align="right" style="padding:6px 0 6px 10px;border-top:1px solid {LINEA};font:12px {SANS};color:{SUAVE};white-space:nowrap">{"clara" if c["p"] < 0.05 else "orientativa"}</td></tr>' for c in top)
        h.append(caja(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{filas}</table>'
                      + nota(f'Cuota de fotos que llevan ese tipo, últimas {VENTANA // 7} semanas frente a las anteriores. «Clara» = la diferencia aguanta el azar (p &lt; 0,05); «orientativa», no: con {resumen_v and max(max(a, b) for a, b in resumen_v.values())} fotos o menos por ventana casi nada lo hace.'), "14px 28px 0"))
    else:
        base = "; ".join(f'{ESTILO[e]} · {MERCADO[m]}: {a} y {b} fotos' for (e, m), (a, b) in sorted(resumen_v.items())) or "ningún grupo con fotos fechadas en las dos ventanas"
        h.append(caja(f'<b>Todavía no se puede comparar.</b> Para decir que algo sube o baja hacen falta al menos {MIN_VENTANA} fotos en cada ventana de {VENTANA // 7} semanas. Ahora: {esc(base)}. '
                      "La primera comparación entre temporadas completas será hacia abril de 2027.", "14px 28px 0"))
    # novedades de la semana
    if nº == 1:
        txt = (f'<b>Edición inaugural:</b> la primera cosecha reunió {nov["nuevas"]} fotos, {nov["utiles"]} útiles; descartadas: '
               + (", ".join(f"{n} {m.replace('_', ' ')}" for m, n in nov["motivos"].most_common()) or "ninguna") + ". A partir de la próxima edición, esta línea contará solo lo nuevo de cada semana.")
    elif nov["ultima"] and nov["ultima"] >= parte["desde"]:
        mot = ", ".join(f"{n} {m.replace('_', ' ')}" for m, n in nov["motivos"].most_common()) or "ninguna descartada"
        fu = ", ".join(f"{esc(k)} {n}" for k, n in nov["por_fuente"].most_common(6)) or "ninguna"
        txt = f'<b>Novedades de la semana:</b> {nov["nuevas"]} fotos vistas, {nov["utiles"]} útiles ({esc(fu)}); descartadas: {esc(mot)}.'
    else:
        txt = f'<b>Novedades de la semana:</b> no hubo cosecha nueva (la última fue el {nov["ultima"].strftime("%d/%m/%Y") if nov["ultima"] else "—"}).'
    h.append(caja(txt, "10px 28px 0"))

    # --- 03 qué distingue a cada estilo
    if multi:
        h.append(seccion("03", "Qué distingue a cada estilo", "Para cada estilo, lo que lleva más (o menos) que el resto de estilos. Muestra de referencia: tus fotos aprobadas en la Biblioteca. La barra sale del centro hacia la derecha cuando el estilo lo lleva más que el resto; la parte clara es el margen del 95 %."))
        for t in tarjetas_estilos(p7):
            h.append(t)
        h.append(caja(nota("Si el modelo falla al azar, las diferencias reales se encogen pero no se inventan. Cada estilo se compara con la suma de los demás, y cada categoría se corrige por comparar muchas a la vez (solo salen las que aguantan)."), "10px 28px 0"))
    else:
        h.append(seccion("03", "Geek frente a urbano", "Qué distingue a un estilo del otro en las prendas. A la derecha, más frecuente en geek; a la izquierda, en urbano; el tono claro es el margen del 95 %."))
    if sep and not multi:
        for clave, titulo_s in (("solo_biblioteca", "Con tus fotos aprobadas (mismo origen en los dos estilos)"), ("todas_las_fuentes", "Con todas las fuentes")):
            bloque = sep[clave]
            d0 = bloque["dimensiones"][0]
            filas_s = []
            for d in bloque["dimensiones"]:
                vistas = sorted([c for c in d["categorias"] if c["q"] < 0.10], key=lambda c: -abs(c["dif"]))[:3]
                if not vistas:
                    continue
                escala = max(max(abs(c["ic"][0]), abs(c["ic"][1]), abs(c["dif"])) for c in vistas) * 1.05
                for c in vistas:
                    filas_s.append(
                        f'<tr><td style="padding:9px 0 0;font:600 14px {SANS}">{esc(c["categoria"])} <span style="font:12px {SANS};color:{SUAVE};font-weight:400">({d["dimension"]})</span></td>'
                        f'<td align="right" style="padding:9px 0 0;font:12px {SANS};color:{SUAVE};white-space:nowrap">geek {pct(c["geek"])} · urbano {pct(c["urbano"])}</td></tr>'
                        f'<tr><td colspan="2" style="padding-top:3px">{barra_div(c["dif"], c["ic"][0], c["ic"][1], escala)}</td></tr>')
            sin = [x["dimension"] for x in bloque["dimensiones"] if x["global"]["p"] >= 0.10]
            h.append(caja(f'<div style="font:700 15px {SERIF}">{titulo_s}</div>'
                          + nota(f'{bloque["prendas"]} prendas · geek {d0["prendas_geek"]} en {d0["fotos_geek"]} fotos, urbano {d0["prendas_urbano"]} en {d0["fotos_urbano"]}.')
                          + (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(filas_s)}</table>' if filas_s else nota("Ninguna categoría se distingue con seguridad."))
                          + (nota("No se separan con estos datos: " + esc(", ".join(sin)) + ".") if sin else ""), "16px 28px 0"))
        h.append(caja(nota("Si el modelo falla al azar, las diferencias reales se encogen pero no se inventan. Con «todas las fuentes», parte de la diferencia puede ser de origen: el geek es casi todo de tu galería y el urbano mezcla galería y mercado."), "8px 28px 0"))

    # --- 04 cuánto fiarte
    h.append(seccion("04", "Cuánto fiarte", "Acierto medido contigo y señales internas de esta semana."))
    filas_f = []
    for c, et in (("tipo", "Tipo de prenda"), ("estampado", "Estampado"), ("tejido", "Tejido"), ("forma", "Forma")):
        m = fiab.get(f"vlm_{c}", {})
        if not m:
            continue
        rev = m.get("revision")
        techo = informe["techos"]["vlm"].get(c, "baja")
        filas_f.append(
            f'<tr><td style="padding:7px 0;border-top:1px solid {LINEA};font:600 14px {SANS}">{et}</td>'
            f'<td align="right" style="padding:7px 6px;border-top:1px solid {LINEA};font:14px {SANS}">{pct(m["acierto"] / m["n"])}<div style="font:11px {SANS};color:{SUAVE}">{m["acierto"]} de {m["n"]}</div></td>'
            f'<td align="right" style="padding:7px 6px;border-top:1px solid {LINEA};font:14px {SANS}">{pct(rev["aceptable"] / rev["n"]) if rev else "—"}<div style="font:11px {SANS};color:{SUAVE}">{(str(rev["aceptable"]) + " de " + str(rev["n"])) if rev else ""}</div></td>'
            f'<td align="right" style="padding:7px 0 7px 6px;border-top:1px solid {LINEA}">{chip_corto(techo)}</td></tr>')
    cab_f = (f'<tr><td style="font:700 11px {SANS};letter-spacing:.06em;color:{SUAVE}">ATRIBUTO</td><td align="right" style="font:700 11px {SANS};letter-spacing:.06em;color:{SUAVE}">A CIEGAS</td>'
             f'<td align="right" style="font:700 11px {SANS};letter-spacing:.06em;color:{SUAVE}">TU REVISIÓN</td><td align="right" style="font:700 11px {SANS};letter-spacing:.06em;color:{SUAVE}">TECHO</td></tr>')
    h.append(caja(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{cab_f}{"".join(filas_f)}</table>'
                  + nota("<b>A ciegas:</b> coincidencia con lo que tú etiquetaste sin ver la respuesta del modelo. <b>Tu revisión:</b> lo que diste por bueno (OK o «más o menos») viendo su valoración; es más generosa, así que el acierto real queda entre las dos cifras. "
                         "<b>Techo:</b> la confianza máxima que puede tener una cifra de ese atributo por muchas fotos que haya."), "14px 28px 0"))
    # señales internas
    vl, coh, tot = 0, 0, 0
    for fid, r in prendas.items():
        for p in r["prendas"]:
            if tp.valida(p) and p.get("vlm"):
                tot += 1
                coh += tp.FAMILIA.get(p["vlm"]["tipo"]) == {"ropa_superior": "Arriba", "abrigo": "Abrigo", "ropa_inferior": "Abajo", "cuerpo_entero": "Cuerpo entero", "calzado": "Calzado", "accesorio": "Accesorio"}.get(p["cat"])
    niveles = collections.Counter(f["confianza"] for g in bloques for f in g["prendas"] if f["cuota"] is not None)
    descartadas = collections.Counter(v["descartada"] for v in fotos_d.values() if v.get("descartada"))
    sen = [f'<b>Coherencia interna:</b> en {pct(coh / tot) if tot else "—"} de las {num(tot)} prendas el modelo grande y el detector coinciden en la familia (arriba, abrigo, abajo…). No es acierto: es una señal para notar si algo cambia de una semana a otra.',
           f'<b>Confianza de las cifras por tipo de esta revista:</b> {niveles.get("alta", 0)} alta, {niveles.get("media", 0)} media, {niveles.get("baja", 0)} baja. Con pocas fotos, la confianza sale baja aunque el modelo acierte.',
           f'<b>Filtro de fotos:</b> de {num(len(fotos_d))} vistas se descartaron {num(sum(descartadas.values()))} (' + ", ".join(f"{n} {m.replace('_', ' ')}" for m, n in descartadas.most_common()) + ").",
           "<b>Punto débil conocido:</b> " + (esc("; ".join(f"«{t}»: {d['aceptado']} de {d['n']} dadas por buenas" for t, d in (fiab.get("vlm_tipo", {}).get("por_tipo") or {}).items() if d["n"] >= 6 and d["aceptado"] / d["n"] < .65)) or "ninguno") + "."]
    h.append(caja('<ul style="margin:0;padding-left:18px;font:14px/1.55 ' + SANS + '">' + "".join(f'<li style="margin:0 0 6px">{s}</li>' for s in sen) + "</ul>", "6px 28px 0"))

    # --- 05 qué ha considerado
    h.append(seccion("05", "Qué ha considerado", "De dónde salen las fotos y qué filtros pasan antes de contar."))
    util = collections.Counter((v.get("referente") or "Biblioteca", v.get("fuente") or "biblioteca") for v in fotos_d.values() if not v.get("descartada"))
    frescas = collections.Counter((v.get("referente"), v.get("fuente")) for v in fotos_d.values()
                                  if not v.get("descartada") and v.get("capturada") and fecha_iso(v["capturada"]) >= parte["desde"])
    grupos_f, vistos = collections.defaultdict(list), set()
    for s_ in fuentes_cfg:
        sid = tp.sid_fuente(s_)
        clave = (s_["referente"], s_["tipo"])
        if clave in vistos:
            continue
        vistos.add(clave)
        e = estado.get(sid, {})
        if s_["tipo"] in tp.CERRADAS:
            marca = ""
        elif e.get("error"):
            marca = f' <b style="color:{MAL}">error</b>'
        elif e.get("ultima_foto_hace_dias") is not None and e["ultima_foto_hace_dias"] > 60:
            marca = f' <span style="color:{AVISO}">sin fotos recientes</span>'
        else:
            marca = ""
        grupos_f[s_["tipo"]].append((frescas.get(clave, 0), util.get(clave, 0), esc(s_["referente"]), marca))
    for clave, nombre in PLATAFORMAS:
        lst = sorted(grupos_f.get(clave, []), key=lambda x: (-x[0], -x[1], x[2].lower()))
        if not lst:
            continue
        cuerpo_f = " · ".join(f"{n} {nv}/{tot}{marca}" for nv, tot, n, marca in lst)
        cerr = " (cerrado: solo queda lo ya reunido)" if clave in tp.CERRADAS else ""
        h.append(caja(f'<div style="font:700 13px {SANS}">{nombre}{cerr}</div><div style="font:12px/1.7 {SANS}">{cuerpo_f}</div>', "10px 28px 0"))
    h.append(caja(nota(f'Cada fuente: fotos útiles <b>nuevas/acumuladas</b>. Además, tus {util.get(("Biblioteca", "biblioteca"), 0)} fotos aprobadas (galería) sirven de muestra de referencia, sin fecha ni mercado.'), "14px 28px 0"))
    metodo = ["<b>Quién da el estilo:</b> la persona de referencia (la cuenta o el nombre en el titular), no la foto. No hay reconocimiento facial.",
              "<b>Qué foto entra:</b> persona con ropa visible (CLIP) y no repetida; las prendas se localizan con un detector DeepFashion2 y Florence-2; se ignoran los recuadros del «torso» y las prendas vistas a medias.",
              "<b>Qué dice cada prenda:</b> tipo, estampado, tejido y forma los estima Qwen3-VL de 8 000 millones en Kaggle, con tu vocabulario. Las fotos se suben a un dataset privado que se borra al terminar.",
              f"<b>Cómo se cuenta:</b> una foto cuenta una vez por tipo, pesada por su popularidad y frescura (vida media de 10 días); por debajo de {tp.MIN_FOTOS} fotos no se enseña cifra; las fotos de hace más de 400 días no se analizan.",
              "<b>Temporadas:</b> primavera-verano de marzo a agosto y otoño-invierno de septiembre a febrero."]
    h.append(caja('<ul style="margin:0;padding-left:18px;font:14px/1.55 ' + SANS + '">' + "".join(f'<li style="margin:0 0 6px">{s}</li>' for s in metodo) + "</ul>", "14px 28px 0"))

    # --- pie
    pend = []
    if any(e == "geek" for e, _, _ in vacios):
        pend.append("Conseguir fotos geek del mercado: hoy casi no hay (X, prensa y Reddit dan muy poco).")
    if sin_fuentes:
        pend.append("Elegir personas de referencia y fuentes de mercado para " + ", ".join(ESTILO[e] for e in sin_fuentes) + ".")
    pend.append("Repetir la revisión «OK / más o menos / No» cada mes con recortes nuevos para seguir midiendo el acierto.")
    h.append(seccion("06", "Para la próxima", ""))
    h.append(caja('<ul style="margin:0;padding-left:18px;font:14px/1.55 ' + SANS + '">' + "".join(f'<li style="margin:0 0 6px">{s}</li>' for s in pend) + "</ul>", "10px 28px 0"))
    h.append(f'<tr><td style="padding:30px 28px 34px"><div style="height:2px;background:{INK};font-size:0;line-height:0">&nbsp;</div><p style="font:12px/1.55 {SANS};color:{SUAVE};margin:12px 0 0">'
             f'Se genera sola cada lunes con lo que han publicado las fuentes de arriba y se envía a tu correo. Las cifras son de fotos públicas y de un modelo que se equivoca: úsalas para orientarte, no para decidir. '
             f'Código y memoria en el repositorio del TFM.</p></td></tr>')

    preheader = f"Nº {nº} · {titular}"
    cuerpo = "".join(h)
    doc = (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light only">'
           f'<title>Tendencias de prenda · Nº {nº}</title></head><body style="margin:0;padding:0;background:{PAPEL}">'
           f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:{PAPEL}">{esc(preheader)}</div>'
           f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPEL}"><tr><td align="center" style="padding:14px 8px">'
           f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;background:{TARJETA};color:{INK}">{cuerpo}</table>'
           f'</td></tr></table></body></html>')
    texto = [f"TENDENCIAS DE PRENDA · La revista semanal · Nº {nº} · semana {semana} · {fecha_larga}", ""] + texto_estado(parte) + ["", titular, deck, "", "EN 30 SEGUNDOS"]
    import re
    texto += ["- " + re.sub(r"<[^>]+>", "", s.replace("&nbsp;", " ")) for s in seg]
    texto += ["", "Abre este correo en HTML para ver las barras, las fotos y las tablas completas."]
    info.update(titular=titular, asunto=("⚠ " if parte["problemas"] else "") + f"Tendencias de prenda · Nº {nº} · {titular}")
    return doc, "\n".join(texto), fotos, info


def con_fotos_incrustadas(doc: str, fotos: Fotos) -> str:
    for clave, b in fotos.items.items():
        if b is not None:
            cid = "f" + hashlib.sha1(clave.encode()).hexdigest()[:10]
            doc = doc.replace(f"cid:{cid}", "data:image/jpeg;base64," + base64.b64encode(b).decode())
    return doc


def generar(salida: Path, as_of: dt.date, con_fotos: bool = True) -> tuple[str, str, Fotos, dict]:
    doc, texto, fotos, info = componer(as_of, con_fotos)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "revista.html").write_text(doc, encoding="utf-8")
    (salida / "revista_vista.html").write_text(con_fotos_incrustadas(doc, fotos), encoding="utf-8")
    (salida / "revista.txt").write_text(texto, encoding="utf-8")
    kb = len(doc.encode("utf-8")) / 1024
    n_fotos = sum(1 for b in fotos.items.values() if b is not None)
    print(f"Revista Nº {info['edicion']} (semana {info['semana']}): HTML {kb:.0f} KB {'⚠ Gmail lo recortará' if len(doc.encode('utf-8')) > MAX_HTML else '(cabe en Gmail)'} · {n_fotos} fotos · {salida}")
    return doc, texto, fotos, info


def mensaje(doc: str, texto: str, fotos: Fotos, asunto: str) -> EmailMessage:
    para, de = os.environ["MAIL_TO"], os.environ.get("MAIL_FROM") or os.environ["SMTP_USER"]
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"], msg["Date"] = asunto, de, para, formatdate(localtime=False)
    msg.set_content(texto)
    msg.add_alternative(doc, subtype="html")
    parte = msg.get_payload()[1]
    for clave, b in fotos.items.items():
        if b is not None:
            parte.add_related(b, "image", "jpeg", cid="<" + "f" + hashlib.sha1(clave.encode()).hexdigest()[:10] + ">", disposition="inline")
    return msg


def enviar_mensaje(msg: EmailMessage) -> None:
    host, port = os.environ.get("SMTP_HOST", "smtp.gmail.com"), int(os.environ.get("SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=60) as s:
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre in ("generar", "enviar"):
        p = sub.add_parser(nombre)
        p.add_argument("--salida", type=Path, default=TD / "revista")
        p.add_argument("--as-of", type=dt.date.fromisoformat, default=dt.datetime.now(dt.timezone.utc).date())
        p.add_argument("--sin-fotos", action="store_true", help="sin miniaturas de prendas (las fotos son de personas reales)")
    p = sub.add_parser("aviso-fallo")
    p.add_argument("--paso", required=True)
    p.add_argument("--enlace", default="")
    a = ap.parse_args()
    if a.cmd == "generar":
        generar(a.salida, a.as_of, not a.sin_fotos)
    elif a.cmd == "enviar":
        doc, texto, fotos, info = generar(a.salida, a.as_of, not a.sin_fotos)
        marca = TD / "ultima_revista.txt"   # edición ya enviada (viaja con los datos): una ejecución programada tardía no repite la que se lanzó a mano
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and marca.exists() and marca.read_text(encoding="utf-8").strip() == str(info["edicion"]):
            print(f"La edición Nº {info['edicion']} ya se envió: no se repite.")
            return
        asunto = info["asunto"] if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch" else "[prueba manual] " + info["asunto"]
        enviar_mensaje(mensaje(doc, texto, fotos, asunto))
        marca.write_text(str(info["edicion"]), encoding="utf-8")
        print("Enviada.")
    else:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"], msg["Date"] = "Tendencias de prenda · no se pudo generar la revista de esta semana", os.environ.get("MAIL_FROM") or os.environ["SMTP_USER"], os.environ["MAIL_TO"], formatdate()
        msg.set_content(f"La tarea semanal falló en el paso: {a.paso}.\n" + (f"Detalle: {a.enlace}\n" if a.enlace else "") + "\nLos datos de la semana anterior siguen intactos; se reintentará el lunes que viene o puedes lanzarla a mano desde la pestaña Actions de GitHub.")
        enviar_mensaje(msg)
        print("Aviso de fallo enviado.")


if __name__ == "__main__":
    sys.exit(main())
