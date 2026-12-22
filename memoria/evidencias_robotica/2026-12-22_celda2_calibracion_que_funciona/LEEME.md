# Celda 2 (GoFa 0,95 m), 22-dic-2026: calibracion de la camara que coincide con la realidad

Comprobado por Victor: llevando el robot a mano al centro que ve la camara, coincide con el centro de la caja, y las medidas de la caja salen bien.

- `camara_lab.json`: la calibracion (lente con la altura medida de 955 mm, sin distorsion; posicion con tres esquinas tocadas; cuadro 25 mm).
- `config_celda2_camara.json`: la configuracion del PC.
- `parametros_del_robot_ANTES_de_ajustarlos_no_cargar.csv`: lo que tenia el robot justo antes del primer intento (valores de fabrica del modulo: NO cargarlo).

Para recuperarlo: copiar los dos JSON a `robotica/celda/`. Solo vale mientras la camara no se mueva.
