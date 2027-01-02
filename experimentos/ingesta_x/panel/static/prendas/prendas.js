"use strict";
// Página del catálogo. Todo lo que se guarda pasa por una cola en el navegador (IndexedDB) que se sube sola: se puede seguir
// haciendo fotos mientras suben las anteriores, y si se va la conexión o se cierra la página no se pierde nada.
const N = window.Nucleo;
const $ = (id) => document.getElementById(id);
const API = "/prendas/api";
const LADO_MAX = 1280, CALIDAD = 0.85;
const ES_MOVIL = matchMedia("(pointer: coarse)").matches && /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent);

const INSTRUCCION = {
  F: "Extendida, FUERA de la caja: la prenda entera vista desde arriba, sobre un fondo liso.",
  C1: "Dentro de la caja abierta, doblada. Caja recta y centrada en el marco.",
  C2: "Igual, con la caja girada unos 45°.",
  C3: "Dóblala de otra forma y vuelve a meterla en su caja.",
  C4: "Lleva la caja hacia un borde del marco y aléjate un poco.",
  P1: "Foto de prueba: caja recta, en el sitio y con la luz nuevos.",
  P2: "Foto de prueba: caja girada.",
};
const CAMPOS = [["sub_estilo", "Estilo"], ["tipo_yolo", "Tipo"], ["color_primario", "Color principal"], ["estampado", "Estampado"],
  ["material", "Tejido"], ["fit", "Corte"], ["grupo_estilo", "Grupo de estilo"], ["largo", "Largo"]];

let tax, lista, erp = { prendas: {}, cajas: {} }, fotos = {}, urlFotos = "", abierto = false;
let vista = "lista", actual = null, cajaActual = null, grupoTocado = false;
let hueco = "F", avisoPrueba = new Set();

// ---------------------------------------------------------------- utilidades
function nodo(etiqueta, props = {}, ...hijos) {
  const e = Object.assign(document.createElement(etiqueta), props);
  e.append(...hijos.filter((h) => h != null));
  return e;
}
const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(10)), (b) => b.toString(16).padStart(2, "0")).join("");
const numero = (v) => (v === "" || v == null ? null : Number(String(v).replace(",", ".")));
const recordar = (k, v) => { try { localStorage.setItem(`prendas.${k}`, v); } catch { /* sin almacenamiento */ } };
const recordado = (k) => { try { return localStorage.getItem(`prendas.${k}`); } catch { return null; } };

// ---------------------------------------------------------------- cola de subida
const Cola = {
  bd: null, memoria: [], sig: 1,
  async abrir() {
    try {
      this.bd = await new Promise((bien, mal) => {
        const r = indexedDB.open("catalogo-prendas", 1);
        r.onupgradeneeded = () => r.result.createObjectStore("cola", { keyPath: "id", autoIncrement: true });
        r.onsuccess = () => bien(r.result);
        r.onerror = () => mal(r.error);
      });
    } catch { this.bd = null; }      // navegación privada: la cola vive solo mientras la página está abierta
  },
  _op(modo, f) {
    return new Promise((bien, mal) => {
      const t = this.bd.transaction("cola", modo);
      const r = f(t.objectStore("cola"));
      t.oncomplete = () => bien(r.result);
      t.onerror = t.onabort = () => mal(t.error);
    });
  },
  async todo() { return this.bd ? this._op("readonly", (s) => s.getAll()) : [...this.memoria]; },
  async meter(x) {
    if (this.bd) {
      try { await this._op("readwrite", (s) => s.add(x)); return; } catch { /* disco lleno: a memoria */ }
    }
    this.memoria.push({ ...x, id: -this.sig++ });
  },
  async quitar(id) {
    if (id < 0) this.memoria = this.memoria.filter((x) => x.id !== id);
    else await this._op("readwrite", (s) => s.delete(id));
  },
};
let subiendo = false, otraVuelta = false, fallo = null, relojCola = null, seguidos = 0;

async function encolar(x) { await Cola.meter(x); subir(); }

async function enviar(x) {
  const corte = new AbortController();
  const reloj = setTimeout(() => corte.abort(), 90000);
  try {
    const r = x.clase === "foto"
      ? await fetch(`${API}/foto/${x.sku}/${x.nombre}`, { method: "POST", body: x.foto, headers: { "Content-Type": "image/jpeg" }, signal: corte.signal })
      : await fetch(`${API}/${x.clase}`, { method: "POST", body: JSON.stringify(x.datos), headers: { "Content-Type": "application/json" }, signal: corte.signal });
    if (r.ok) return { bien: true };
    const d = await r.json().catch(() => ({}));
    return { bien: false, definitivo: r.status < 500, texto: d.error || `el servidor contesta ${r.status}` };
  } catch {
    return { bien: false, definitivo: false, texto: "sin conexión" };
  } finally { clearTimeout(reloj); }
}

async function subir() {
  if (subiendo) { otraVuelta = true; return; }
  subiendo = true;
  clearTimeout(relojCola);
  fallo = null;
  try {
    do {
      otraVuelta = false;
      let pendientes = [...await Cola.todo(), ...(Cola.bd ? Cola.memoria : [])];
      while (pendientes.length) {
        pintarCola(pendientes.length);
        const x = pendientes[0];
        const r = await enviar(x);
        if (!r.bien) {
          fallo = { ...r, x };
          if (!r.definitivo) relojCola = setTimeout(subir, Math.min(30000, 3000 * 2 ** seguidos++));
          pintarCola(pendientes.length);
          return;
        }
        seguidos = 0;
        await Cola.quitar(x.id);
        pendientes = [...await Cola.todo(), ...(Cola.bd ? Cola.memoria : [])];
      }
    } while (otraVuelta);
    pintarCola(0);
  } finally { subiendo = false; }
}

function pintarCola(n) {
  const pie = $("cola");
  pie.className = fallo ? (fallo.definitivo ? "mal" : "espera") : "";
  pie.dataset.pendientes = n;
  $("cola-texto").textContent = !n ? "Todo guardado"
    : fallo?.definitivo ? `No se ha podido guardar ${fallo.x.clase === "foto" ? "una foto" : `la ${fallo.x.clase}`}: ${fallo.texto}`
    : fallo ? `${fallo.texto[0].toUpperCase()}${fallo.texto.slice(1)}. ${n} por subir; se reintenta solo`
    : `Subiendo… ${n === 1 ? "queda 1" : `quedan ${n}`}`;
  $("cola-reintentar").hidden = !fallo;
  $("cola-descartar").hidden = !fallo?.definitivo;
}
$("cola-reintentar").onclick = subir;
$("cola-descartar").onclick = async () => {
  if (!fallo || !confirm("Se descarta lo que no se ha podido guardar y se recarga el catálogo. ¿Seguir?")) return;
  await Cola.quitar(fallo.x.id);
  location.reload();
};
addEventListener("online", subir);
addEventListener("beforeunload", (e) => { if (Number($("cola").dataset.pendientes) > 0 && (!Cola.bd || Cola.memoria.length)) e.preventDefault(); });

// ---------------------------------------------------------------- estado local (lo que se ve incluye lo que aún está subiendo)
function aplicar(x) {
  if (x.clase === "prenda") erp.prendas[x.datos.sku] = { ...erp.prendas[x.datos.sku], ...x.datos };
  else if (x.clase === "caja") {
    const { prendas, ...c } = x.datos;
    erp.cajas[c.id] = { ...erp.cajas[c.id], ...c };
    if (prendas) for (const p of Object.values(erp.prendas)) {
      if (prendas.includes(p.sku)) p.caja = c.id;
      else if (p.caja === c.id) p.caja = null;
    }
  } else (fotos[x.sku] ??= {})[x.nombre.split("_")[0]] = URL.createObjectURL(x.foto);
}
const urlFoto = (r) => (r.startsWith("blob:") ? r : urlFotos + r);

async function cargar() {
  const pedir = async (u) => { const r = await fetch(u); const d = await r.json(); if (!r.ok) throw new Error(d.error || r.status); return d; };
  const [t, l, c] = await Promise.all([pedir("/prendas/taxonomia.json"), pedir("/prendas/lista_60.json"), pedir(`${API}/catalogo`)]);
  tax = t; lista = l;
  erp = { prendas: c.prendas, cajas: c.cajas };
  fotos = N.fotosPorPrenda(c.fotos);
  urlFotos = c.url_fotos;
  abierto = c.abierto;
  $("aviso-cerrado").hidden = abierto;
  $("aviso-cerrado").textContent = "El catálogo está cerrado: se puede ver, pero no guardar cambios. Para abrirlo, cambia la fecha «abierto_hasta» de config.json en la rama datos-catalogo.";
  for (const x of await Cola.todo()) aplicar(x);
}

// ---------------------------------------------------------------- navegación
function ver(nueva) {
  if (vista === "camara" && nueva !== "camara") apagar();
  vista = nueva;
  for (const s of document.querySelectorAll("main > section")) s.hidden = s.id !== `v-${nueva}`;
  const pestana = { ficha: "lista", camara: "lista", caja: "cajas" }[nueva] || nueva;
  for (const b of document.querySelectorAll("nav button")) b.toggleAttribute("aria-current", b.dataset.vista === pestana);
  $("cabecera").hidden = nueva === "camara";
  ({ lista: pintarLista, catalogo: pintarCatalogo, cajas: pintarCajas }[nueva])?.();
  scrollTo(0, 0);
}
for (const b of document.querySelectorAll("nav button")) b.onclick = () => ver(b.dataset.vista);
for (const b of document.querySelectorAll("[data-volver]")) b.onclick = () => ver(vista === "caja" ? "cajas" : volverA);
let volverA = "lista";

// ---------------------------------------------------------------- lista de las 60
function pildora(f) {
  if (!f) return nodo("span", { className: "pildora", textContent: "Pendiente" });
  const n = N.HUECOS.length - N.faltan(fotos[f.sku]).length;
  return nodo("span", { className: `pildora ${n === 7 ? "hecha" : "medio"}`, textContent: n === 7 ? "Completa" : `${n} de 7` });
}
const completa = (o) => { const f = N.fichaDeLista(o.n, erp.prendas); return !!f && !N.faltan(fotos[f.sku]).length; };
const filtradas = () => lista.filter((o) => ($("f-alcance").value === "todas" || o.imprescindible) && (!$("f-estilo").value || o.sub_estilo === $("f-estilo").value)
  && (!$("f-pendientes").checked || !completa(o)));

function pintarLista() {
  const base = lista.filter((o) => $("f-alcance").value === "todas" || o.imprescindible);
  const hechas = base.filter(completa).length;
  $("progreso").textContent = `${hechas} de ${base.length} prendas completas`;
  $("relleno").style.width = `${(100 * hechas) / base.length}%`;
  const filas = filtradas();
  $("lista").replaceChildren(...filas.map((o) => {
    const f = N.fichaDeLista(o.n, erp.prendas);
    const d = f || o;
    const b = nodo("button", { type: "button" },
      nodo("span", { className: "num", textContent: `${o.n}${o.imprescindible ? " ★" : ""}` }),
      nodo("span", { className: "cuerpo" }, nodo("b", { textContent: d.nombre }),
        nodo("span", { textContent: [f?.sku, d.sub_estilo, d.color_primario, d.material, d.fit !== "no aplica" && d.fit].filter(Boolean).join(" · ") }),
        o.parecidas && nodo("span", { textContent: `Parecida a propósito: ${lista.filter((p) => p.parecidas === o.parecidas && p.n !== o.n).map((p) => `n.º ${p.n}`).join(", ")}` })),
      pildora(f));
    b.onclick = () => { volverA = "lista"; f ? abrirCamara(f.sku) : abrirFicha(null, o); };
    return nodo("li", {}, b);
  }));
  if (!filas.length) $("lista").append(nodo("li", { className: "vacio", textContent: "No queda ninguna con este filtro." }));
}
for (const id of ["f-alcance", "f-estilo", "f-pendientes"]) $(id).onchange = pintarLista;
$("otra").onclick = () => { volverA = "lista"; abrirFicha(null, null); };

// ---------------------------------------------------------------- catálogo
function pintarCatalogo() {
  const ps = Object.values(erp.prendas).sort((a, b) => a.baja - b.baja || a.sku.localeCompare(b.sku));
  const validas = ps.filter((p) => !p.baja && !p.prueba_app);
  $("resumen-catalogo").textContent = ps.length
    ? `${validas.length} ${validas.length === 1 ? "prenda" : "prendas"} · ${validas.filter((p) => !N.faltan(fotos[p.sku]).length).length} con las 7 fotos · ${validas.filter((p) => !p.caja).length} sin caja`
    : "Todavía no hay prendas. Empieza en «Hacer fotos».";
  $("catalogo").replaceChildren(...ps.map((p) => {
    const ruta = fotos[p.sku]?.F || Object.values(fotos[p.sku] || {})[0];
    const b = nodo("button", { type: "button", className: p.baja ? "de-baja" : "" },
      ruta ? nodo("img", { className: "foto", src: urlFoto(ruta), alt: "", loading: "lazy" }) : nodo("span", { className: "foto", textContent: "Sin fotos" }),
      nodo("span", { className: "pie" }, nodo("b", { textContent: p.sku }), nodo("span", { textContent: p.nombre }),
        nodo("span", { className: "suave", textContent: [p.caja || "sin caja", p.baja && "de baja", p.prueba_app && "prueba"].filter(Boolean).join(" · ") }), nodo("span", {}, pildora(p))));
    b.onclick = () => { volverA = "catalogo"; abrirFicha(p.sku, null); };
    return nodo("li", {}, b);
  }));
}

// ---------------------------------------------------------------- cajas
const prendasDe = (id) => Object.values(erp.prendas).filter((p) => p.caja === id && !p.baja);
function pintarCajas() {
  const cs = Object.values(erp.cajas).sort((a, b) => a.id.localeCompare(b.id));
  $("cajas").replaceChildren(...cs.map((c) => {
    const suyas = prendasDe(c.id);
    const b = nodo("button", { type: "button" }, nodo("span", { className: "cuerpo" }, nodo("b", { textContent: `${c.id} · ${N.medidas(c)}` }),
      c.nota && nodo("span", { textContent: c.nota }), nodo("span", { textContent: suyas.length ? suyas.map((p) => `${p.sku} ${p.nombre}`).join(", ") : "Sin prenda asociada" })));
    b.onclick = () => abrirCaja(c.id);
    return nodo("li", {}, b);
  }));
  if (!cs.length) $("cajas").append(nodo("li", { className: "vacio", textContent: "Todavía no hay cajas." }));
  $("nueva-caja").disabled = !abierto;
}
$("nueva-caja").onclick = () => abrirCaja(null);

function abrirCaja(id) {
  cajaActual = id || N.siguienteCaja(erp.cajas);
  const c = erp.cajas[id] || {}, f = $("form-caja");
  $("titulo-caja").textContent = id ? id : `Nueva caja: ${cajaActual}`;
  for (const k of ["largo_mm", "ancho_mm", "alto_mm", "nota"]) f.elements[k].value = c[k] ?? "";
  f.querySelector(".error").textContent = "";
  f.querySelector("[type=submit]").disabled = !abierto;
  const ps = Object.values(erp.prendas).filter((p) => !p.baja).sort((a, b) => a.sku.localeCompare(b.sku));
  $("caja-prendas").querySelector("div").replaceChildren(...(ps.length ? ps.map((p) => nodo("label", { className: "marca" },
    nodo("input", { type: "checkbox", value: p.sku, checked: p.caja === id && !!id }), `${p.sku} · ${p.nombre}${p.caja && p.caja !== id ? ` (ahora en ${p.caja})` : ""}`))
    : [nodo("p", { className: "suave", textContent: "Todavía no hay prendas: podrás elegir esta caja al crear cada una." })]));
  ver("caja");
}
function medidasMal(ms) {
  return ms.some((m) => !Number.isFinite(m) || m < 20 || m > 2000) ? "Escribe largo, ancho y alto en milímetros (entre 20 y 2000)." : "";
}
$("form-caja").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target, d = { id: cajaActual, nota: f.elements.nota.value };
  for (const k of ["largo_mm", "ancho_mm", "alto_mm"]) d[k] = numero(f.elements[k].value);
  const mal = medidasMal([d.largo_mm, d.ancho_mm, d.alto_mm].map((m) => m ?? NaN));
  f.querySelector(".error").textContent = mal;
  if (mal) return;
  d.prendas = [...$("caja-prendas").querySelectorAll("input:checked")].map((i) => i.value);
  const x = { clase: "caja", datos: d };
  aplicar(x);
  ver("cajas");
  await encolar(x);
};

// ---------------------------------------------------------------- ficha
function opciones(sel, valores, vacio) {
  sel.replaceChildren(...(vacio != null ? [nodo("option", { value: "", textContent: vacio })] : []), ...valores.map(([v, t]) => nodo("option", { value: v, textContent: t })));
}
function montarFormulario() {
  $("campos").replaceChildren(...CAMPOS.map(([c, t]) => {
    const s = nodo("select", { name: c });
    opciones(s, tax[c].map((o) => [o.valor, o.valor]), c === "largo" ? "Sin indicar" : "Elige…");
    return nodo("label", { id: `l-${c}` }, t, s);
  }));
  opciones($("form-ficha").elements.genero, tax.genero.map((o) => [o.valor, o.valor]), "Sin indicar");
  for (const c of ["temporada", "mercado_destino"]) $(c).querySelector("div").replaceChildren(...tax[c].map((o) =>
    nodo("label", { className: "marca" }, nodo("input", { type: "checkbox", name: c, value: o.valor }), o.valor)));
  opciones($("f-estilo"), tax.sub_estilo.map((o) => [o.valor, o.valor]), "Todos");
}
function leerFicha() {
  const f = $("form-ficha").elements, d = { ...(actual.previa || {}), sku: actual.sku, uid: actual.uid, lista: actual.lista };
  for (const [c] of CAMPOS) d[c] = f[c].value || null;
  for (const c of ["nombre", "ubicacion_almacen", "nota"]) d[c] = f[c].value.trim();
  for (const c of ["precio_eur", "stock"]) d[c] = numero(f[c].value);
  for (const c of ["temporada", "mercado_destino"]) d[c] = [...$(c).querySelectorAll("input:checked")].map((i) => i.value);
  d.genero = f.genero.value || null;
  d.capucha = f.capucha.checked && d.tipo_yolo === "Sudadera";
  d.prueba_app = f.prueba_app.checked;
  d.caja = f.caja.value && f.caja.value !== "nueva" ? f.caja.value : null;
  if (!tax.largo.some((o) => o.valor === d.largo && o.tipos.includes(d.tipo_yolo))) d.largo = null;
  return d;
}
function abrirFicha(sku, fila) {
  const previa = sku ? erp.prendas[sku] : null, d = previa || fila || {};
  actual = { previa, sku, uid: previa?.uid || uid(), lista: previa ? previa.lista ?? null : fila?.n ?? null };
  grupoTocado = !!d.grupo_estilo;
  const form = $("form-ficha"), f = form.elements;
  $("titulo-ficha").textContent = previa ? "Corregir la ficha" : fila ? `Prenda ${fila.n} de la lista` : "Otra prenda";
  for (const [c] of CAMPOS) f[c].value = d[c] ?? "";
  for (const c of ["nombre", "ubicacion_almacen", "nota", "precio_eur", "stock", "genero"]) f[c].value = d[c] ?? "";
  for (const c of ["temporada", "mercado_destino"]) for (const i of $(c).querySelectorAll("input")) i.checked = (d[c] || []).includes(i.value);
  f.capucha.checked = !!d.capucha;
  f.prueba_app.checked = !!d.prueba_app;
  opciones(f.caja, [...Object.values(erp.cajas).sort((a, b) => a.id.localeCompare(b.id)).map((c) => [c.id, `${c.id} · ${N.medidas(c)}${c.nota ? ` · ${c.nota}` : ""}`]), ["nueva", "+ Nueva caja…"]], "Sin caja todavía");
  f.caja.value = d.caja || "";
  for (const id of ["cr-largo", "cr-ancho", "cr-alto"]) $(id).value = "";
  form.querySelector(".error").textContent = "";
  form.querySelector("[type=submit]").disabled = !abierto;
  $("baja").hidden = !previa || !abierto;
  $("baja").textContent = previa?.baja ? "Recuperar esta prenda" : "Dar de baja esta prenda";
  repasarFicha();
  ver("ficha");
}
function repasarFicha() {
  const f = $("form-ficha").elements;
  if (!grupoTocado) f.grupo_estilo.value = f.material.value && f.tipo_yolo.value ? N.proponerGrupo(leerFicha()) : "";
  $("l-capucha").hidden = f.tipo_yolo.value !== "Sudadera";
  const largos = tax.largo.filter((o) => o.tipos.includes(f.tipo_yolo.value)).map((o) => [o.valor, o.valor]);
  const antes = f.largo.value;
  opciones(f.largo, largos, "Sin indicar");
  f.largo.value = largos.some(([v]) => v === antes) ? antes : "";
  $("l-largo").hidden = !largos.length;
  $("caja-rapida").hidden = f.caja.value !== "nueva";
  $("sku").textContent = actual.sku || N.siguienteSku(tax, leerFicha(), erp.prendas, lista) || "El SKU sale al elegir estilo, tipo y color";
}
$("form-ficha").onchange = (e) => { if (e.target.name === "grupo_estilo") grupoTocado = true; e.currentTarget.querySelector(".error").textContent = ""; repasarFicha(); };
$("form-ficha").onsubmit = async (e) => {
  e.preventDefault();
  const error = e.target.querySelector(".error"), d = leerFicha();
  const falta = CAMPOS.find(([c]) => c !== "largo" && !d[c]);
  let caja = null;
  error.textContent = falta ? `Falta elegir: ${falta[1].toLowerCase()}.` : "";
  if (!falta && e.target.elements.caja.value === "nueva") {
    const ms = ["cr-largo", "cr-ancho", "cr-alto"].map((id) => numero($(id).value) ?? NaN);
    error.textContent = medidasMal(ms);
    caja = { clase: "caja", datos: { id: N.siguienteCaja(erp.cajas), largo_mm: ms[0], ancho_mm: ms[1], alto_mm: ms[2], nota: "" } };
  }
  if (error.textContent) return;
  if (caja) { d.caja = caja.datos.id; aplicar(caja); await encolar(caja); }
  await guardarFicha(d);
  abrirCamara(d.sku);
};
async function guardarFicha(d) {
  d.sku ||= N.siguienteSku(tax, d, erp.prendas, lista);
  const x = { clase: "prenda", datos: d };
  aplicar(x);
  await encolar(x);
}
$("baja").onclick = async () => {
  const p = erp.prendas[actual.sku];
  if (!p.baja && !confirm(`¿Dar de baja ${p.sku}? No se borra nada y se puede recuperar.`)) return;
  await guardarFicha({ ...p, baja: !p.baja });
  ver("catalogo");
};

// ---------------------------------------------------------------- cámara
const video = $("video");
let flujo = null, turno = 0;

function abrirCamara(sku) {
  actual = { ...actual, sku, repetir: false };
  const p = erp.prendas[sku];
  $("cam-sku").textContent = sku;
  $("cam-nombre").textContent = [p.nombre, p.caja].filter(Boolean).join(" · ");
  hueco = N.faltan(fotos[sku])[0] || "F";
  ver("camara");
  pintarHuecos();
  encender();
}
$("cam-ficha").onclick = () => abrirFicha(actual.sku, null);

function tapar(texto, boton, accion) {
  $("tapa").hidden = !texto;
  if (!texto) return;
  $("tapa").querySelector("p").textContent = texto;
  const b = $("tapa").querySelector("button");
  b.hidden = !boton;
  b.textContent = boton || "";
  b.onclick = accion || null;
}
function pintarHuecos() {
  const suyas = fotos[actual.sku] || {};
  $("huecos").replaceChildren(...N.HUECOS.map((h) => {
    const b = nodo("button", { type: "button", textContent: h, className: suyas[h] ? "hecha" : "" });
    b.setAttribute("aria-pressed", h === hueco);
    b.setAttribute("aria-label", `Foto ${h}${suyas[h] ? ", hecha" : ", pendiente"}`);
    if (suyas[h]) b.style.backgroundImage = `url("${urlFoto(suyas[h])}")`;
    b.onclick = () => { hueco = h; actual.repetir = !!suyas[h]; pintarHuecos(); };
    return b;
  }));
  $("instruccion").textContent = `${hueco}. ${INSTRUCCION[hueco]}${suyas[hueco] ? " (ya hecha: si la repites, vale la nueva)" : ""}`;
  const listo = !!flujo && video.videoWidth > 0;
  if (!abierto) tapar("El catálogo está cerrado: no se pueden guardar fotos.");
  else if (!N.faltan(suyas).length && !actual.repetir) {
    const sig = siguientePrenda();
    tapar(`${actual.sku} está completa.`, sig ? `Siguiente: ${sig.n}. ${sig.nombre}` : "Volver a la lista", () => {
      if (!sig) return ver("lista");
      const f = N.fichaDeLista(sig.n, erp.prendas);
      volverA = "lista";
      f ? abrirCamara(f.sku) : abrirFicha(null, sig);
    });
  } else if (hueco[0] === "P" && !suyas.P1 && !suyas.P2 && !avisoPrueba.has(actual.sku))
    tapar("Ahora saca la prenda, vuelve a doblarla, métela otra vez en su caja y cambia de sitio y de luz. Las dos fotos que faltan son para medir si el sistema la reconoce.",
      "Ya está", () => { avisoPrueba.add(actual.sku); pintarHuecos(); });
  else if (!flujo) tapar("La cámara está apagada.", "Encender", () => encender());
  else tapar(listo ? null : "Encendiendo la cámara…");
  $("disparo").disabled = !listo || !abierto || !$("tapa").hidden;
}
const siguientePrenda = () => {
  const pendientes = lista.filter((o) => ($("f-alcance").value === "todas" || o.imprescindible) && (!$("f-estilo").value || o.sub_estilo === $("f-estilo").value) && !completa(o));
  const n = erp.prendas[actual.sku]?.lista || 0;
  return pendientes.find((o) => o.n > n) || pendientes[0];
};

async function encender(deviceId = recordado("camara")) {
  apagar();
  const mio = ++turno;
  if (!abierto) return;
  if (!navigator.mediaDevices?.getUserMedia) return tapar("Este navegador no deja usar la cámara. Abre la página con https en Chrome, Edge o Safari, o elige un archivo.");
  tapar("Pidiendo la cámara…");
  const pedir = (v) => navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 1920 }, height: { ideal: 1080 }, ...v } });
  let nuevo;
  try {
    try { nuevo = await pedir(deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: "environment" } }); }
    catch (e) { if (!deviceId || e.name === "NotAllowedError") throw e; nuevo = await pedir({ facingMode: { ideal: "environment" } }); }   // la cámara de la última vez ya no está
  } catch (e) {
    if (mio === turno) tapar(e.name === "NotAllowedError" ? "Falta el permiso de la cámara: dalo en el icono junto a la dirección."
      : `No puedo abrir la cámara (${e.name}). Cierra otros programas que la usen.`, "Probar otra vez", () => encender());
    return;
  }
  if (mio !== turno || vista !== "camara") { nuevo.getTracks().forEach((t) => t.stop()); return; }
  flujo = nuevo;
  video.srcObject = flujo;
  flujo.getVideoTracks()[0].onended = () => { if (mio === turno) { apagar(); tapar("La cámara se ha cortado.", "Encender", () => encender()); } };
  await video.play().catch(() => {});
  const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput" && d.deviceId);
  opciones($("camara"), cams.map((d, i) => [d.deviceId, d.label || `Cámara ${i + 1}`]));
  $("camara").value = flujo?.getVideoTracks()[0].getSettings().deviceId || "";
  $("l-camara").hidden = cams.length < 2;
}
function apagar() {
  turno++;
  flujo?.getTracks().forEach((t) => t.stop());
  flujo = null;
  video.srcObject = null;
  $("disparo").disabled = true;
}
$("camara").onchange = (e) => { recordar("camara", e.target.value); encender(e.target.value); };

function encajar() {
  const w = video.videoWidth, h = video.videoHeight, v = $("visor");
  if (!w || vista !== "camara") return;
  const k = Math.min(v.clientWidth / w, v.clientHeight / h), m = N.marco(w, h);
  Object.assign($("lienzo-video").style, { width: `${w * k}px`, height: `${h * k}px` });
  Object.assign($("marco").style, { left: `${(100 * m.x) / w}%`, top: `${(100 * m.y) / h}%`, width: `${(100 * m.w) / w}%`, height: `${(100 * m.h) / h}%` });
  pintarHuecos();
}
video.onloadedmetadata = video.onresize = encajar;
addEventListener("resize", encajar);
document.addEventListener("visibilitychange", () => { if (!document.hidden && vista === "camara" && (!flujo || flujo.getVideoTracks()[0].readyState === "ended")) encender(); });

async function guardarFoto(origen, zona, camara) {
  const sku = actual.sku, h = hueco, k = Math.min(1, LADO_MAX / Math.max(zona.w, zona.h));
  const lienzo = nodo("canvas", { width: Math.round(zona.w * k), height: Math.round(zona.h * k) });
  lienzo.getContext("2d").drawImage(origen, zona.x, zona.y, zona.w, zona.h, 0, 0, lienzo.width, lienzo.height);   // volver a dibujarla quita también los datos del archivo (lugar, aparato)
  const foto = await new Promise((r) => lienzo.toBlob(r, "image/jpeg", CALIDAD));
  const x = { clase: "foto", sku, nombre: `${h}_${N.sello(new Date())}_${camara}.jpg`, foto };
  aplicar(x);
  actual.repetir = false;
  hueco = N.faltan(fotos[sku])[0] || h;
  pintarHuecos();
  await encolar(x);
}
let ocupado = false;
$("disparo").onclick = async () => {
  if (ocupado || !video.videoWidth) return;
  ocupado = true;
  $("visor").classList.add("flash");
  setTimeout(() => $("visor").classList.remove("flash"), 120);
  try { await guardarFoto(video, N.marco(video.videoWidth, video.videoHeight), N.claseCamara(flujo.getVideoTracks()[0].label, ES_MOVIL)); } finally { ocupado = false; }
};
$("archivo").onchange = async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f || !abierto) return;
  try {
    const img = await createImageBitmap(f);
    await guardarFoto(img, { x: 0, y: 0, w: img.width, h: img.height }, "archivo");
  } catch { alert("No puedo abrir ese archivo como imagen."); }
};

// ---------------------------------------------------------------- arranque
(async () => {
  await Cola.abrir();
  try { await cargar(); }
  catch (e) {
    $("cargando").replaceChildren(`No se ha podido cargar el catálogo: ${e.message}. `, nodo("button", { type: "button", textContent: "Reintentar", onclick: () => location.reload() }));
    return;
  }
  $("cargando").hidden = true;
  montarFormulario();
  ver("lista");
  subir();
})();
