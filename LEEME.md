# Hilván 0.1 — digitalizador de bordado para Linux

Instalar: `./instalar.sh`   ·   Quitar: `./instalar.sh --quitar`
Requiere Python 3.10+ e internet la primera vez.

- `engine.py`: puntadas (corrido, satín, tatami) y formatos
- `canvas.py`: lienzo y herramientas
- `app.py`: ventana, paneles, simulador

Atajos: V seleccionar, N nodos, R corrido, S satín, C columna, F relleno, M rectángulo, E elipse, X texto,
T vista realista, J cortes y saltos, 0 ajustar, Z acercar a la selección. Rueda: zoom. Botón central o Alt+arrastrar: mover la vista.
Al dibujar: clic izquierdo = punto recto, clic derecho = punto curvo, Enter = terminar.

Columna (satín de ancho variable, para hojas, pétalos y logos): se marcan los dos lados por pares, un clic en un
lado y otro enfrente. Doble clic pone una punta (y, al final, termina). Con Nodos se mueve cada punto por separado
(Mayús mueve el par entero), doble clic agrega un par y Supr lo quita.

Remates y cortes (menú Editar o botón arriba): cuándo rematar, cuántas puntadas y de qué largo, y desde qué
salto cortar el hilo o no cortar nunca. Cada objeto puede tener los suyos en la pestaña Conexiones. Con Ver cortes y
saltos, el disco con el hilo partido marca cada corte y la línea punteada cada salto. Formatos: DST, EXP, XXX, VP3,
PES, PEC y JEF llevan los cortes que ves. Sin ajustes, PES, PEC y JEF se escriben como antes (PES y PEC marcan corte
en todos los saltos; JEF no lleva órdenes de corte). VP3 no distingue un salto de una puntada larga. En DST y JEF un
salto de más de 24 mm sin corte puede leerse como corte.

Prueba siempre en un retazo antes de bordar una prenda.
