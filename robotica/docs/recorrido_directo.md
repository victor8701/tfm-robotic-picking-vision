# Recorrido directo para dejar las cajas

**Estado:** hecho (mejoras 1 a 3), probado con el puente real y robot simulado. **Falta probarlo en RobotStudio.** La 4 no está hecha.

## Antes
Cada caja pasaba por dos puntos comunes y se deslizaba hasta 1 m por la mesa: el traslado eran 17–20 s de unos 31 s (RobotStudio, 1-dic-2026).

![Recorrido de antes y nuevo, vistos desde arriba](img/recorrido_hoy_y_propuesta.png)

## Ahora
Va directo al hueco, rodeando la zona de la base y las cajas ya dejadas, y entra justo al lado. Si no encuentra camino, va como antes.

**Nunca por detrás de la base** (23-dic-2026): el eje 1 del GoFa gira ±180°, así que no puede cruzar la línea de detrás (y = 0, x < 0). Si por delante no hay camino, ese sitio de la mesa no se usa.

![Recorrido nuevo](img/recorrido_nuevo.png)

## Medido (las dos cajas del 1-dic, puente real y robot simulado)

| | Caja 1 | Caja 2 |
|---|---|---|
| Antes (en RobotStudio fueron 33,1 y 29,5 s) | 32,6 s | 30,6 s |
| 1. Recorrido directo | 29,2 s | 27,8 s |
| 2. Sin frenar en los puntos intermedios | 25,8 s | 23,4 s |
| 3. Espera final de 1 s | **24,3 s** | **22,0 s** |

Alrededor de un **27 % menos**. En filas más alejadas de la mesa se ahorra menos.

Pendiente: **4. Traslados a 250 mm/s** (hoy 100): unos 9 s más por caja. Exige ampliar la desviación permitida del puente y validar la seguridad en el robot real.

## Ajustes
- `celda.radio_base` en el JSON: zona de la base que se rodea (300 mm). Con `0`, recorrido de antes.
- `control.tolerancia_paso_mm`: a qué distancia de un punto intermedio se pasa al siguiente (30 mm).
- `tiempoConv` (app, Tiempos): 1 s en simulación y 1,5 s como mínimo en real.
- Desde el reparto tipo tetris (`reparto_y_llenado.md`), la caja entra desde arriba y el radio de la base sale de la app (`radioBase`).

## Comprobar en RobotStudio
1. Recargar `MOD_CajaPinza.mod` en `T_ROB1` y `T_COM` (manual, paso 5) y pulsar **Valores por defecto** en la app.
2. Una tanda completa mirando que las articulaciones no den error al rodear la base y que la caja no roce a las ya dejadas.
