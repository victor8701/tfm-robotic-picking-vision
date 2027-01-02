"use strict";
// Lógica del catálogo sin pantalla ni red (la usa prendas.js y se prueba con node desde test_prendas.py).
(function (raiz) {
  const HUECOS = ["F", "C1", "C2", "C3", "C4", "P1", "P2"];
  const RE_RUTA = /^fotos\/([A-Z]{3}-[A-Z]{3}-[A-Z]{3}-\d{2})\/((F|C[1-4]|P[12])_(\d{8}T\d{6})_[a-z0-9-]{1,24}\.jpg)$/;

  const codigo = (tax, campo, valor) => tax[campo].find((o) => o.valor === valor)?.codigo;

  function prefijoSku(tax, f) {
    const partes = ["sub_estilo", "tipo_yolo", "color_primario"].map((c) => codigo(tax, c, f[c]));
    return partes.every(Boolean) ? partes.join("-") : null;
  }

  // El SKU que la lista prevé para esa fila, si la ficha sigue encajando con él; si no, el primer número libre que la lista no tenga reservado
  // (así el SKU es el de la lista se hagan en el orden que se hagan). Las prendas de baja conservan el suyo: un SKU no se reutiliza nunca.
  function siguienteSku(tax, f, prendas, lista = []) {
    const prefijo = prefijoSku(tax, f);
    if (!prefijo) return null;
    const previsto = lista.find((o) => o.n === f.lista)?.sku_previsto;
    if (previsto?.startsWith(`${prefijo}-`) && !prendas[previsto]) return previsto;
    const reservados = new Set(lista.map((o) => o.sku_previsto));
    for (let n = 1; n < 100; n++) {
      const sku = `${prefijo}-${String(n).padStart(2, "0")}`;
      if (!prendas[sku] && !reservados.has(sku)) return sku;
    }
    return null;
  }

  function siguienteCaja(cajas) {
    for (let n = 1; n < 100; n++) {
      const id = `CAJA-${String(n).padStart(2, "0")}`;
      if (!cajas[id]) return id;
    }
    return null;
  }

  // Propuesta de grupo de estilo (Estado_arte §3.4.1): primero lo que dice el tejido, luego el estilo. Siempre se puede cambiar.
  function proponerGrupo(f) {
    if (f.material === "seda/satén") return "Fiesta/Noche";
    if (f.material === "lino") return "Playa/Resort";
    if (f.material === "técnico" || f.tipo_yolo === "Zapatillas deportivas") return "Deportivo";
    if (f.material === "tela de traje" || f.material === "tweed" || f.tipo_yolo === "Americana") return "De vestir";
    if (f.estampado === "floral" && f.tipo_yolo === "Vestido") return "Playa/Resort";
    if (f.sub_estilo === "Urbano" || (f.material === "cuero/vinilo" && f.tipo_yolo === "Chaqueta")) return "Streetwear";
    return "Casual";
  }

  // El tipo con los nombres del análisis de tendencias, que separa Hoodie y Short (null = allí no existe).
  function tipoTendencia(tax, f) {
    if (f.tipo_yolo === "Sudadera" && f.capucha) return "Hoodie";
    if (f.tipo_yolo === "Pantalón" && (f.largo === "short" || f.largo === "bermuda")) return "Short";
    return tax.tipo_yolo.find((o) => o.valor === f.tipo_yolo)?.tendencia ?? null;
  }

  // {SKU: {hueco: ruta}}: de cada hueco, la foto más reciente.
  function fotosPorPrenda(rutas) {
    const out = {};
    for (const ruta of [...rutas].sort()) {
      const m = RE_RUTA.exec(ruta);
      if (m) (out[m[1]] ??= {})[m[3]] = ruta;
    }
    return out;
  }

  const faltan = (fotos) => HUECOS.filter((h) => !fotos?.[h]);

  // La ficha de una fila de la lista: la que apunta a ella y no está de baja ni es una prueba.
  const fichaDeLista = (n, prendas) => Object.values(prendas).find((p) => p.lista === n && !p.baja && !p.prueba_app);

  const medidas = (c) => `${c.largo_mm} × ${c.ancho_mm} × ${c.alto_mm} mm`;

  // El recorte centrado que se guarda: 4:3 tumbado o 3:4 de pie, al 94 % de lo que cabe en la imagen.
  function marco(ancho, alto) {
    const razon = ancho >= alto ? 4 / 3 : 3 / 4;
    const w = 0.94 * Math.min(ancho, alto * razon);
    const h = w / razon;
    return { x: (ancho - w) / 2, y: (alto - h) / 2, w, h };
  }

  function sello(d) {
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}T${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  }

  // Solo la clase de cámara: el nombre del aparato puede llevar el de su dueño y el repositorio es público.
  function claseCamara(etiqueta, esMovil) {
    if (esMovil) return "movil";
    return /droidcam|iriun|camo|epoccam|ivcam|android|iphone|phone/i.test(etiqueta || "") ? "movil-usb" : "webcam";
  }

  const api = { HUECOS, prefijoSku, siguienteSku, siguienteCaja, proponerGrupo, tipoTendencia, fotosPorPrenda, faltan, fichaDeLista, medidas, marco, sello, claseCamara };
  if (typeof module !== "undefined") module.exports = api;
  else raiz.Nucleo = api;
})(typeof window === "undefined" ? globalThis : window);
