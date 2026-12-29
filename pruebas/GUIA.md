# Pruebas para comparar Hilván con Wilcom

Haz cada diseño en Wilcom y expórtalo a DST en `pruebas/wilcom/` con el mismo nombre.
En todos: un color, compensación de tirón 0 y refuerzo apagado, salvo que la tabla diga otra cosa.

| Archivo | Forma | Puntada | Separación | Largo | Otros |
|---|---|---|---:|---:|---|
| 01_cuadrado_base | 40 × 40 mm | Tatami | 0.38 | 4 | ángulo 60° |
| 02_cuadrado_sep030 | 40 × 40 mm | Tatami | 0.30 | 4 | ángulo 60° |
| 03_cuadrado_sep050 | 40 × 40 mm | Tatami | 0.50 | 4 | ángulo 60° |
| 04_cuadrado_largo3 | 40 × 40 mm | Tatami | 0.38 | 3 | ángulo 60° |
| 05_cuadrado_ang45 | 40 × 40 mm | Tatami | 0.38 | 4 | ángulo 45° |
| 06_cuadrado_refuerzo | 40 × 40 mm | Tatami | 0.38 | 4 | refuerzo automático |
| 07_circulo | diámetro 40 mm | Tatami | 0.38 | 4 | ángulo 60° |
| 08_anillo | 40 mm con hueco de 20 mm | Tatami | 0.38 | 4 | ángulo 60° |
| 09_satin_4mm | columna 40 × 4 mm | Satín | 0.38 fija | — | |
| 10_satin_2mm | columna 40 × 2 mm | Satín | 0.38 fija | — | |
| 11_satin_10mm | columna 40 × 10 mm | Satín | 0.38 fija | — | muestra cómo parte el satín ancho |
| 12_satin_curvo | medio círculo, radio 10 mm, ancho 4 mm | Satín | 0.38 fija | — | muestra las puntadas cortas |
| 13_corrido_recto | línea de 50 mm | Corrido | — | 2.5 | |
| 14_dos_cuadrados | dos de 10 × 10 mm, separados 5 mm | Tatami | 0.38 | 4 | muestra cortes y remates |
| 15_satin_refuerzo | columna 40 × 4 mm | Satín | 0.38 fija | — | refuerzo automático |

Comparar: `python pruebas/medir.py pruebas/wilcom pruebas/hilvan -o comparacion.md`

El medidor clasifica el satín de 10 mm como "tatami", porque está partido; ahí mira separación y cantidad de puntadas.

## Lo que dice el manual público de Wilcom (EmbroideryStudio 2026)

| Tema | Wilcom | Hilván hoy |
|---|---|---|
| Separación de tatami | entre dos filas de ida | igual (corregido) |
| Valores habituales de tatami | 0.38 mm, largo 4 mm, desfase 0.25 | 0.38 y 4 mm; desfase 0.25 (corregido) |
| Compensación de tirón | por lado: algodón 0.20, polo 0.35, polar 0.40, letras 0.2 a 0.3 | por lado, manual |
| Separación de satín | automática según el ancho de la columna | automática o fija |
| Remates y cortes | condición, cantidad y largo configurables | configurables, por diseño y por objeto |

## Valores que muestra EmbroideryStudio 2027

| Ajuste | Valor inicial |
|---|---|
| Tatami | separación 0.40, largo 4, mínimo 0.40, desfase A y B 0.25 |
| Satín | separación automática al 90 %, se divide a los 7 mm, mínimo 0.40 |
| Refuerzo 1 | corrido de borde, largo 2.2, mínimo 0.8, margen 0.35 |
| Refuerzo 2 | zigzag, separación 3, largo 5 |
| Tirón | 0.17 por lado |
| Conectores | salto de 7 mm; corta si el siguiente conector pasa de 2 mm |
| Remate inicial | 2 puntadas de 1 mm, tras un corte o cambio de color |

## Funciones que faltan, en orden sugerido

1. Tipos de refuerzo: borde, zigzag, doble zigzag y tatami
2. Corrido triple, zigzag y puntada E
3. Orden automático de tramos (ramificado)
4. Aplique
5. Rellenos decorativos: contorno, espiral, motivos y degradado
