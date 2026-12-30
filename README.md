# Hilván

**Programa de bordado para Linux.** Dibuja o importa un diseño, conviértelo en puntadas y expórtalo a tu bordadora.

![Editor de Hilván con letras, rellenos, una hoja y satines](docs/editor.png)

> [!WARNING]
> Versión 0.2, en desarrollo. Los archivos exportados se comprobaron leyéndolos de vuelta en el ordenador, pero
> **todavía no se han bordado en tela**. Prueba siempre en un retazo antes de bordar una prenda.

## Qué hace

- **Contornos:** corrido, corrido triple, satín, zigzag y puntada E.
- **Rellenos:** satín, tatami y columna de dos lados (satín de ancho variable, para hojas, pétalos y logos).
- **Texto:** convierte las fuentes de tu sistema en satín o en relleno.
- **Telas predefinidas:** algodón, polo, polar, mezclilla, gorra y toalla. Ajustan juntos el tirón, la densidad y el refuerzo.
- **Refuerzo:** dos capas por objeto, a elegir entre borde, centro, zigzag y tatami.
- **Remates y cortes:** configurables para todo el diseño o para un solo objeto.
- **Imágenes:** calca sobre una foto o digitalízala automáticamente.
- **Simulador:** mira cómo se borda el diseño, puntada a puntada.
- **Edición:** nodos, secuencia de bordado, grupos, bloqueo, bastidores, medir, copiar, reflejar, y deshacer y rehacer.
- **Teclado:** dos juegos de atajos a elegir, para quien ya digitaliza en otro programa o para quien aprende aquí.

## Instalar en Linux

Trae todo incluido: **no necesitas Python ni instalar nada más**. Es para PC de 64 bits (x86_64) con Ubuntu 20.04, Debian 11 o una distribución de 2020 en adelante.

**La forma más fácil, en cualquier distribución (CachyOS, Arch, Fedora, Ubuntu…).** Abre una terminal y pega:

```bash
curl -fsSL https://raw.githubusercontent.com/Nakusuo/hilvan/main/instalar.sh | sh
```

Se instala solo para tu usuario, sin `sudo`, y aparece en el menú de aplicaciones. Para actualizarlo, repite la orden.

**O descarga un archivo** de la [última versión](https://github.com/Nakusuo/hilvan/releases/latest):

| Archivo | Para quién | Cómo se usa |
|---|---|---|
| [`hilvan_amd64.deb`](https://github.com/Nakusuo/hilvan/releases/latest/download/hilvan_amd64.deb) | Ubuntu, Mint, Debian y derivadas | Doble clic, o `sudo apt install ./hilvan_amd64.deb` |
| [`Hilvan-x86_64.AppImage`](https://github.com/Nakusuo/hilvan/releases/latest/download/Hilvan-x86_64.AppImage) | Cualquiera, sin instalar | Márcalo como ejecutable y ábrelo |

**Para quitarlo:** `~/.local/share/hilvan/instalar.sh --quitar`, o `sudo apt remove hilvan` si usaste el `.deb`.

<details>
<summary>Si no abre</summary>

Ejecútalo desde una terminal y [cuéntanos qué dice](https://github.com/Nakusuo/hilvan/issues):

```bash
~/.local/bin/hilvan --diagnostico
```

</details>

<details>
<summary>Ejecutarlo desde el código (también en Windows)</summary>

Necesitas Python 3.10 o superior.

Linux:

```bash
git clone https://github.com/Nakusuo/hilvan.git
cd hilvan
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m hilvan
```

En Linux, Qt puede pedir además la biblioteca `libxcb-cursor0` (`xcb-util-cursor` en Fedora y Arch).

Windows:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m hilvan
```

</details>

## Primer bordado

1. Elige la **tela** en la barra de arriba.
2. Elige la puntada en la barra **Contorno / Relleno** y dibuja, o escribe con **Texto**.
3. Ajusta la puntada en el panel de la derecha.
4. Pulsa **Simular** para revisar el orden.
5. Exporta con **Ctrl+E** en el formato de tu máquina.

Al dibujar, el **clic izquierdo** pone un punto recto, el **clic derecho** uno curvo y **Enter** termina.

### Columna

Marca los dos lados por pares: un clic en un lado y otro enfrente. El doble clic pone una punta y, al final, termina.
Con **Nodos** mueves cada punto por separado (Mayús mueve el par entero), el doble clic agrega un par y Supr lo quita.

### Puntadas

Un clic en la barra cambia la puntada de lo seleccionado; sin nada seleccionado, la de lo próximo que dibujes.
El zigzag y la puntada E tienen **ancho** y **separación**; en la puntada E, **Cambiar de lado** pone los dientes al otro
lado (en una figura cerrada empiezan hacia dentro). La columna de dos lados no se convierte a otra puntada.

### Remates y cortes

En **Editar → Remates y cortes** eliges cuándo rematar, con cuántas puntadas y de qué largo, y desde qué salto se
corta el hilo. También puedes no cortar nunca, para máquinas sin cortahilos. Un objeto puede tener sus propios valores
en la pestaña **Conexiones**.

Con **Shift+C** (o **J** en el juego Hilván) ves cada corte (el disco con el hilo partido) y cada salto (la línea punteada):

![Vista de cortes y saltos](docs/cortes.png)

## Atajos

Se eligen en **Editar → Atajos de teclado** y se recuerdan al cerrar. **Digitalizador** es el inicial; **Hilván** son
las teclas de la primera versión. Los menús muestran las del juego activo y **Tabla de teclas** las reúne todas.
Ninguna actúa mientras escribes en un campo.

### Juego Digitalizador

| Tecla | Acción | Tecla | Acción |
|---|---|---|---|
| O | Seleccionar | T | Vista realista |
| H | Nodos | S | Ver puntadas |
| F3 | Relleno | L | Ver contornos |
| F4 o Shift+A | Columna de dos lados | . | Ver puntos de aguja |
| F5 | Satín por trazo | Shift+C | Ver cortes y saltos |
| F8 o Shift+N | Corrido | Shift+G | Cuadrícula |
| F9 | Corrido triple | B | Zoom con recuadro |
| A | Texto | Z / Shift+Z | Acercar / alejar |
| M | Medir distancia | 1 | Tamaño real |
| Shift+I | Pasar a satín | 0 | Ver todo |
| Shift+M | Pasar a tatami | Shift+0 | Ver la selección |
| U | Refuerzo sí / no | P | Mover la vista |
| G | Recalcular puntadas | Shift+R | Simulador |
| Tab / Shift+Tab | Objeto siguiente / anterior | Ctrl+1 / Alt+1 | Reflejar horizontal / vertical |
| X o Esc | Quitar la selección | Ctrl+G / Ctrl+U | Agrupar / desagrupar |
| K / Shift+K | Bloquear / desbloquear todo | | |

El satín de ancho fijo, el rectángulo y la elipse no tienen tecla en este juego: están en la columna de herramientas.

### Juego Hilván

| Tecla | Acción | Tecla | Acción |
|---|---|---|---|
| V | Seleccionar | T | Vista realista |
| N | Nodos | J | Cortes y saltos |
| R | Corrido | 0 | Ajustar al bastidor |
| S | Satín | Z | Acercar a la selección |
| C | Columna | X | Texto |
| F | Relleno | Tab / Shift+Tab | Objeto siguiente / anterior |
| M | Rectángulo | Ctrl+G / Ctrl+U | Agrupar / desagrupar |
| E | Elipse | | |

### En los dos juegos

| Tecla | Acción |
|---|---|
| Enter / Retroceso | Al dibujar: terminar / borrar el último punto |
| Esc | Cancelar el dibujo o quitar la selección |
| Supr | Eliminar |
| Flechas (con Mayús) | Mover 0.5 mm (5 mm) |
| Ctrl+Z / Ctrl+Y | Deshacer / rehacer |
| Ctrl+C / Ctrl+V / Ctrl+D | Copiar / pegar / duplicar |
| Ctrl+A / Ctrl+M | Seleccionar todo / centrar en el bastidor |
| Ctrl+I / Ctrl+E | Importar / exportar a máquina |

La rueda del ratón acerca y aleja. Con el botón central, o Alt y arrastrar, mueves la vista.

## Formatos

| | |
|---|---|
| **Proyecto** | `.hilvan` |
| **Exporta** | DST, PES, JEF, EXP, VP3, PEC, XXX y vista en PNG |
| **Importa** | SVG, DST, PES, JEF, EXP, VP3, XXX, HUS, SEW, U01, PEC |
| **Imágenes** | PNG, JPG, BMP, WebP |

<details>
<summary>Detalles de los cortes en cada formato</summary>

- **PES y PEC:** si no has aceptado la ventana Remates y cortes, marcan corte en todos los saltos.
- **JEF:** si no la has aceptado, no lleva órdenes de corte y decide la máquina.
- **DST y JEF:** un salto de más de 24 mm sin corte puede leerse como corte.
- **VP3:** no distingue un salto de una puntada larga.

</details>

## Limitaciones conocidas

- Las columnas de unos 18 mm de ancho o más pueden dar puntadas de hasta 9 mm.
- La digitalización automática es un punto de partida: conviene revisar el resultado.

## Lo que sigue

- [ ] Refuerzo de doble zigzag
- [ ] Orden automático de tramos
- [ ] Aplique
- [ ] Rellenos decorativos: contorno, espiral, motivos y degradado

## Código

| Archivo | Contenido |
|---|---|
| `hilvan/engine.py` | Puntadas, telas, remates y formatos |
| `hilvan/canvas.py` | Lienzo y herramientas de dibujo |
| `hilvan/app.py` | Ventana, paneles y simulador |
| `empaquetar/` | Cómo se construyen los paquetes de Linux |
| `pruebas/` | 15 diseños de control y sus medidas |

Para repetir las mediciones con el entorno activado:

```bash
python pruebas/generar.py
python pruebas/medir.py pruebas/wilcom pruebas/hilvan
```

Hecho con [PySide6](https://doc.qt.io/qtforpython-6/), [pyembroidery](https://github.com/EmbroidePy/pyembroidery),
[Shapely](https://shapely.readthedocs.io/), [svgelements](https://github.com/meerk40t/svgelements) y
[OpenCV](https://opencv.org/).

Wilcom es una marca de su propietario. Hilván es un proyecto independiente, sin relación con esa empresa.
