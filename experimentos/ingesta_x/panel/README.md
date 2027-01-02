# Panel web (Render)

Una sola app con una URL propia. Cuatro partes:

- **Galería (`/`)**: clasificar fotos por estilo, corregir con un toque, eje de ocasión
  (fiesta/deportivo/playa/arreglado), subir fotos propias, eliminar/restaurar. Sustituye por
  completo al artefacto de claude.ai que se usaba antes — mismos datos, migrados una vez.
- **Buscar en X (`/buscar-x`)**: pedir una búsqueda (estilo, ocasión opcional, texto tuyo o
  predeterminado o automático) para encontrar publicaciones reales de X y añadirlas a la cola de
  descarga. Dispara el workflow "Buscar en X", que busca con **Tavily** (capa gratuita, sin
  tarjeta), acotado a x.com/twitter.com, y aplica un filtro mecánico simple (lista de palabras a
  evitar tipo "cosplay"/"resultado del partido", más quedarse con las URLs con forma de
  publicación real) antes de encolarlas. No pasa por Claude: se probó primero con Claude Code
  filtrando (sin ninguna herramienta, autenticado con tu suscripción) y aun así consumía saldo
  de crédito de pago de la API — confirmado con el dueño de la cuenta que solo tiene el plan Pro
  mensual, sin saldo cargado, así que se quitó del todo para que esto sea gratis de verdad. El
  filtro mecánico es más flojo que el de un LLM (puede colar algo de ruido); lo que sobre se
  descarta a mano con el botón ✕ de la galería. El estado de cada búsqueda
  (pendiente/buscando/completado/error) se actualiza aquí según avanza el workflow.
- **Automatización de X (`/automatizacion`)**: ver la cola pendiente, disparar la Action ya
  mismo, cambiar el horario (`activo`/`horas_locales`/`zona_horaria`) sin entrar en GitHub a mano.
- **Catálogo de prendas (`/prendas`)**: fichas, cajas y fotos de las prendas reales del Modo 2 (2-ene-2027). Es la única sección **sin contraseña**, a propósito. Como el repo es público, solo deja guardar hasta la fecha `abierto_hasta` de `config.json` en la rama `datos-catalogo` (después, solo lectura), solo acepta valores de las listas y fotos JPEG con topes, y nunca borra nada. Guarda en esa rama con el mismo `GITHUB_TOKEN`. Código: `prendas.py` y `static/prendas/` (`taxonomia.json`: listas; `lista_60.json`: las 60 prendas previstas). Pruebas: `python3 -m unittest test_prendas`.
- **Pedido en lenguaje natural (`/pedido`)**: prototipo del modo 4 (31-oct-2026). El operario escribe un pedido («prepara un pedido de sudaderas estilo geek de cuero») y el programa lo entiende con reglas sobre un vocabulario cerrado, sin modelo de lenguaje ni API, y busca entre las 1 267 miniaturas del inventario de prueba con el tejido, el estampado y la forma que etiqueta el modelo grande (Qwen3-VL-8B, en Kaggle; `etiquetar_inventario_vlm.py`), las probabilidades de material y color de CLIP y la afinidad con la descripción medida de cada estilo. Si ninguna prenda cumple con seguridad, no propone ninguna hasta que el operario decida; nada se envía a ningún robot. Es una página estática: carga `static/pedido/*.json` y `pedido.js` (el algoritmo es `pedido_nl_nucleo.js`) y pide las miniaturas a GitHub (raw), como la galería. Los datos los genera en el portátil `experimentos/clip_trend_matching/demo_modo4/preparar_pedido_nl.py` y `publicar_pedido_panel.py` los copia aquí; al regenerarlos hay que cambiar `PEDIDO_VERSION` en `app.py`.

**De dónde vienen los datos**: no hay base de datos de verdad (el plan gratuito de Render no
tiene disco persistente). Las clasificaciones viven en `data/clasificaciones.json` y las fotos
en `static/fotos/`, ambos dentro de este mismo repo de GitHub — el panel los lee y escribe con
la API de GitHub (misma que ya usaba para `config.json`), así que cada cambio en la galería
genera un commit real en el repo.

**Importante — qué es esto y qué no es**: la ejecución programada de X (una o varias veces al
día, horas exactas en `config.json`) ya corre sola dentro de GitHub Actions — eso no depende de que este panel exista
ni de que esté despierto. La pestaña de automatización es solo una interfaz más cómoda para
verla y controlarla desde una URL. La galería, en cambio, sí depende de que el panel esté
despierto (es la única forma de ver/editar las fotos ahora).

**Las búsquedas de X también son automáticas, no hace falta lanzarlas a mano.** Cada vez que
toca la ejecución programada (por defecto una vez al día, `horas_locales: [2]` en `config.json`
— hora local de Madrid, ajustable desde `/automatizacion`; el cron de GitHub la dispara "cada
hora" en teoría pero en la práctica con huecos reales de 2.5-6.5h, no te fíes de la hora exacta),
`lanzar_busquedas_automaticas.py` pide una búsqueda para cada uno de los 7 estilos (mismo texto
"predeterminado" que usarías desde `/buscar-x`, hasta 8 resultados válidos por estilo), antes de
procesar la cola — así que las fotos nuevas van llegando solas, sin que nadie tenga que entrar
aquí. Es híbrida: si un estilo ya tiene cuentas de X verificadas como fiables
(`experimentos/ingesta_x/cuentas_confiables.json`), busca ahí además de la búsqueda abierta de
siempre, nunca en vez de ella. `/buscar-x` sigue disponible para pedir algo puntual (texto tuyo,
una cuenta concreta, una ocasión) cuando quieras.

**El texto de búsqueda de cada estilo es fijo y se repite cada día — el filtro descarta lo ya
encontrado antes de gastar el cupo, no después.** Tavily sigue devolviendo, con la puntuación
más alta, las mismas URLs ya descargadas en días anteriores (son sus mejores resultados de
verdad para ese texto). `buscar_x.py` comprueba `urls_ya_en_cola()` + `urls_ya_procesadas()`
(el histórico completo, `cola/procesadas.txt`) **antes** del corte por `cantidad`, así que sigue
bajando en la lista ordenada por relevancia hasta completar `cantidad` candidatas genuinamente
nuevas, en vez de gastar el cupo en repetidas que `importar_a_galeria.py` acabaría descartando
en silencio por id duplicado. Arreglado el 2026-09-28 tras confirmar con datos reales que los
estilos con más historial (`old_money`, con 55 URLs ya procesadas frente a ~10-45 del resto)
eran justo los que peor resultado daban cada día — no es casualidad, es el estilo que más veces
se ha buscado con el mismo texto.

**El `cantidad` (8) importa para la calidad, no solo para la cuota de Tavily.** El filtro mecánico
ordena los resultados de Tavily por su propio "score" de relevancia y se queda con los primeros
`cantidad` que pasen el resto del filtro — pedir más no cuesta llamadas extra a la API, pero sí
significa aceptar resultados cada vez menos relevantes. Se probó a 20 el 2026-09-27 y se revirtió
el mismo día al ver fotos reales completamente ajenas a moda colándose (carátulas de videojuegos,
un anuncio de app, una gráfica de personajes de una serie). Súbelo solo si vuelves a comprobar con
fotos reales que la calidad se mantiene, no solo por presupuesto de Tavily.

**Un solo vídeo mal encajado pesa mucho más que una sola foto mal encajada.** Si el post
resultante de una búsqueda es un vídeo (no fotos nativas), se le extraen fotogramas con `ffmpeg`
(`descargar_x.py`) — hasta hace poco, todos los que hubiera cada 3s, así que un vídeo de 30-40s
sin relación real con moda (confirmado con un tráiler de videojuego, vía su tarjeta de
clasificación CERO) podía colar 10-12 fotos de ruido de una sola vez. Desde el 2026-09-27 hay un
tope (`MAX_FOTOGRAMAS_POR_VIDEO = 4` en `descargar_x.py`) — acota el daño de un vídeo que encaje
mal, no elimina el vídeo como fuente (sigue habiendo vídeos de moda de verdad).

## Qué necesitas hacer tú una vez (esto no lo puede hacer Claude por ti)

Desplegar en Render y generar el token de GitHub requiere tu cuenta — son credenciales tuyas,
no algo que se pueda automatizar desde aquí.

1. **Genera un token de GitHub** (una vez): [github.com/settings/personal-access-tokens/new](https://github.com/settings/personal-access-tokens/new)
   (token "fine-grained") → dale acceso solo al repo `tfm-robotic-picking-vision`, con permisos
   **Contents: Read and write** y **Actions: Read and write**. Copia el token (solo se ve una
   vez). Si esa URL no te lleva directo, es Settings → Developer settings → Personal access
   tokens → Fine-grained tokens → Generate new token.
2. **Crea cuenta en Render** (gratis, sin tarjeta): [render.com](https://render.com) → conecta tu
   GitHub.
3. **New → Blueprint** → elige este repo → Render detecta `render.yaml` solo. Te pedirá los dos
   valores marcados `sync: false`:
   - `GITHUB_TOKEN`: el token del paso 1.
   - `PANEL_PASSWORD`: la contraseña que quieras para entrar al panel (es una URL pública en el
     plan gratuito de Render, sin contraseña la vería cualquiera que la encontrara).
4. Deploy. Render te da una URL tipo `https://ingesta-x-panel.onrender.com` — esa es la app.
5. **Para que funcione "Buscar en X"**, añade un secreto a este repo (Settings → Secrets and
   variables → **Actions** → New repository secret — es un secreto de GitHub, no de Render):
   `TAVILY_API_KEY`, gratis, sin tarjeta, 1000 búsquedas/mes — créala en
   [tavily.com](https://tavily.com), plan "Researcher"/free (ojo, no el plan "Pay as you go" que
   sale primero: ese sí es de pago), y copia la API key (empieza por `tvly-`).

   El repo tiene también permisos que revisar en el token de GitHub del paso 1: en
   [github.com/settings/tokens?type=beta](https://github.com/settings/tokens?type=beta) →
   abre el token → en **Repository permissions** confirma que **Contents** y **Actions** están
   en **Read and write** (no "Read-only") — sin esto, la app guarda todo en silencio y no avisa
   más que con un "no se pudo guardar" genérico si el token es antiguo; ahora sí debería avisar
   con el motivo real que dé GitHub.

   Sin `TAVILY_API_KEY`, las búsquedas se quedan en estado "error" — el panel te mostrará el
   motivo exacto en el paso correspondiente en vez de fallar en silencio.

**Aviso del plan gratuito de Render**: si nadie la visita en 15 minutos, el servicio se "duerme"
y la primera visita después tarda ~30-60s en despertar (normal, no está roto). Esto no afecta a
la ejecución programada de GitHub Actions, que es independiente de si este panel está despierto.

## Desarrollo local

```bash
cd experimentos/ingesta_x/panel
pip install -r requirements.txt
PANEL_PASSWORD=loquesea GITHUB_TOKEN=tu_token python3 app.py
```

Abre `http://localhost:5000`. Sin `GITHUB_TOKEN` válido verás la galería vacía (no puede leer
`data/clasificaciones.json` del repo) pero la app no se cae — sirve para probar la interfaz.

## Si cambiaste la contraseña alguna vez en el chat

Si en algún momento pegaste `PANEL_PASSWORD` en una conversación con Claude, trátala como
comprometida: cámbiala en Render → el servicio → *Environment* → `PANEL_PASSWORD`, y guarda
(Render redepliega solo con el valor nuevo).
