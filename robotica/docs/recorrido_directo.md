# Recorrido directo para dejar las cajas

**Estado:** propuesta, sin implementar.

## Problema
Cada caja ocupa unos **31 s** de robot y **17–20 s son el traslado**: siempre pasa por dos puntos comunes y desliza la caja hasta 1 m por la mesa. Medido en RobotStudio el 1-dic-2026 (2 cajas).

![Recorrido de hoy y propuesta, vistos desde arriba](img/recorrido_hoy_y_propuesta.png)

## Propuesta
Ir directo al hueco, rodeando solo la zona de la base, y entrar justo al lado.

![Recorrido nuevo](img/recorrido_nuevo.png)

| Mejora | Ahorro por caja |
|---|---|
| 1. Recorrido directo | 5 s |
| 2. No frenar en los puntos intermedios | 2 s |
| 3. Espera final de 2,5 a 1 s (`tiempoConv`) | 1,5 s |
| 4. Traslados a 250 mm/s (hoy 100) | 9 s |

Con 1–3: de 31 a unos **23 s**. Con la 4: unos **14 s**. Son estimaciones sobre el registro del puente.

## A tener en cuenta
- No pasar sobre cajas ya dejadas: entrar siempre por el lado libre (en filas lejanas puede ahorrar menos).
- Comprobar en RobotStudio las articulaciones al rodear la base a 30 cm.
- La espera final debe ser mayor que lo que tarde la pinza real.
- Más velocidad exige ampliar la desviación permitida del puente y validar la seguridad en el robot real.
