# Polar

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![Polar haciendo todas las rutinas](../img/anim/polar_galeria.gif)

Un giro, una elevación y un brazo telescópico: coordenadas esféricas. Es la configuración del Unimate, el primer robot industrial. Llega lejos con pocos ejes, pero el peso del brazo cuelga del motor de elevación.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del Polar](../img/anim/polar_directa.gif)

Con $`\rho=\rho_0+q_3`$, $`\rho_0=550`$ mm y el hombro a $`z_c=650`$ mm:

```math
p=\big(\rho\cos q_2\cos q_1,\;\rho\cos q_2\sin q_1,\;z_c-\rho\sin q_2\big)
```

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del Polar](../img/anim/polar_inversa.gif)

```math
q_1=\mathrm{atan2}(y,x),\qquad q_2=\mathrm{atan2}\big(-(z-z_c),\sqrt{x^2+y^2}\big),\qquad q_3=\sqrt{x^2+y^2+(z-z_c)^2}-\rho_0
```

Cada eje es una coordenada esférica. La solución es única dentro de los límites.

Prueba con 300 posturas al azar:

| Método | Encuentra solución | Tiempo mediano |
|---|---:|---:|
| Analítica | 100 % | 25 µs |
| Numérica, arrancando cerca | 100 % | 387 µs |
| Numérica, arrancando lejos | 84 % | 824 µs |

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del Polar](../img/anim/polar_jacobiano.gif)

```math
J=\begin{bmatrix}-\rho c_2s_1&-\rho s_2c_1&c_2c_1\\\rho c_2c_1&-\rho s_2s_1&c_2s_1\\0&-\rho c_2&-s_2\end{bmatrix},\qquad |\det J|=\rho^2|\cos q_2|
```

Las tres columnas son siempre perpendiculares entre sí. Es singular solo con el brazo vertical, donde el giro de la base no mueve la herramienta.

## 4. Dinámica

La gravedad es el 61 % del par, la mayor proporción de los siete robots: el motor de elevación sostiene un brazo que además se alarga. Su par es $`g\,m\,(\rho-\rho_c)\cos q_2`$, es decir, cambia con la postura **y** con la extensión.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 24 % | 0 % | 2 % | 61 % | 14 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, con un tercio de la carga máxima. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 1 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Modos deslizantes | 14,17 | 1,48 | 1,48 | **1,39** | 1,59 | No |
| [Paletizado](#paletizado) | Prealimentación | 6,00 | **0,83** | 0,80 | 0,67 | 1,05 | Sí |
| [Cordón de soldadura](#cordón-de-soldadura) | Prealimentación | 3,10 | **0,40** | 0,39 | 0,32 | 0,46 | Sí |
| [Pintura](#pintura) | Modos deslizantes | 2,12 | 0,58 | 0,48 | **0,37** | 0,56 | Sí |
| [Círculo](#círculo) | Modos deslizantes | 3,04 | 0,57 | 0,54 | **0,43** | 0,70 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Modos deslizantes | 4,17 | 0,68 | 0,67 | **0,59** | 0,96 | Sí |
| [Hélice](#hélice) | Modos deslizantes | 2,36 | 0,48 | 0,46 | **0,35** | 0,55 | Sí |
| [Figura en ocho](#figura-en-ocho) | Modos deslizantes | 2,82 | 0,57 | 0,44 | **0,33** | 0,53 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica.

### Pick & place

![Polar, Pick & place](../img/anim/polar_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,98°. Con modos deslizantes baja a 0,10°.

**Par.** El eje 2 es el más exigido: pico del 100 % y valor RMS del 41 % de su máximo; lo que más pesa en él es la inercia propia (48 %). Trabaja cerca del límite: para ir más rápido haría falta más motor. El eje 2 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 1,39 mm de error máximo, 10,2 veces menos que PID. La alternativa más precisa es prealimentación, con 1,48 mm: en la práctica, un empate. **Ninguna ley cumple la tolerancia de 1 mm** a esta velocidad: hay que alargar el ciclo.

![Movimiento, error y par de cada eje](../img/estudio/polar_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 41,1° | 105°/s | 0,14° | 0,03° | 31 % | 17 % |
| 2 | 6,5° | 74°/s | 0,98° | 0,10° | 100 % | 41 % |
| 3 | 68,1 mm | 236 mm/s | 2,43 mm | 0,27 mm | 45 % | 15 % |

</details>

### Paletizado

![Polar, Paletizado](../img/anim/polar_paletizado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,40°. Con prealimentación baja a 0,06°.

**Par.** El eje 2 es el más exigido: pico del 58 % y valor RMS del 30 % de su máximo; lo que más pesa en él es la gravedad (67 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 15 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,83 mm de error máximo, 7,2 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,67 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/polar_paletizado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 40,2° | 96°/s | 0,11° | 0,03° | 27 % | 10 % |
| 2 | 15,6° | 70°/s | 0,40° | 0,06° | 58 % | 30 % |
| 3 | 198,9 mm | 370 mm/s | 1,59 mm | 0,33 mm | 26 % | 10 % |

</details>

### Cordón de soldadura

![Polar, Cordón de soldadura](../img/anim/polar_soldadura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,22°. El 41 % de ese error se explica con un retraso de 9 ms. Con prealimentación baja a 0,03°.

**Par.** El eje 3 es el más exigido: pico del 46 % y valor RMS del 23 % de su máximo; lo que más pesa en él es la inercia propia (54 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 40 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,40 mm de error máximo, 7,7 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,32 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/polar_soldadura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 33,4° | 11°/s | 0,05° | 0,01° | 10 % | 4 % |
| 2 | 0,9° | 5°/s | 0,22° | 0,03° | 34 % | 27 % |
| 3 | 49,8 mm | 252 mm/s | 2,45 mm | 0,26 mm | 46 % | 23 % |

</details>

### Pintura

![Polar, Pintura](../img/anim/polar_pintura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,15°. Con modos deslizantes baja a 0,02°.

**Par.** El eje 2 es el más exigido: pico del 36 % y valor RMS del 28 % de su máximo; lo que más pesa en él es la gravedad (93 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,37 mm de error máximo, 5,7 veces menos que PID. La alternativa más precisa es par calculado, con 0,48 mm, un 30 % más.

![Movimiento, error y par de cada eje](../img/estudio/polar_pintura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 45,5° | 72°/s | 0,05° | 0,02° | 13 % | 7 % |
| 2 | 7,1° | 7°/s | 0,15° | 0,02° | 36 % | 28 % |
| 3 | 356,7 mm | 328 mm/s | 1,33 mm | 0,21 mm | 21 % | 11 % |

</details>

### Círculo

![Polar, Círculo](../img/anim/polar_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,22°. Con modos deslizantes baja a 0,02°.

**Par.** El eje 2 es el más exigido: pico del 34 % y valor RMS del 30 % de su máximo; lo que más pesa en él es la gravedad (92 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Modos deslizantes deja 0,43 mm de error máximo, 7,0 veces menos que PID. La alternativa más precisa es par calculado, con 0,54 mm, un 24 % más.

![Movimiento, error y par de cada eje](../img/estudio/polar_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 23,1° | 49°/s | 0,04° | 0,02° | 11 % | 5 % |
| 2 | 5,9° | 10°/s | 0,22° | 0,02° | 34 % | 30 % |
| 3 | 289,5 mm | 547 mm/s | 1,50 mm | 0,31 mm | 24 % | 13 % |

</details>

### Cuadrado con esquinas

![Polar, Cuadrado con esquinas](../img/anim/polar_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 3,08 mm. Con modos deslizantes baja a 0,44 mm.

**Par.** El eje 3 es el más exigido: pico del 47 % y valor RMS del 14 % de su máximo; lo que más pesa en él es la gravedad (47 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,59 mm de error máximo, 7,1 veces menos que PID. La alternativa más precisa es par calculado, con 0,67 mm, un 14 % más.

![Movimiento, error y par de cada eje](../img/estudio/polar_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 28,1° | 67°/s | 0,19° | 0,04° | 31 % | 7 % |
| 2 | 6,1° | 14°/s | 0,17° | 0,02° | 34 % | 27 % |
| 3 | 301,6 mm | 602 mm/s | 3,08 mm | 0,44 mm | 47 % | 14 % |

</details>

### Hélice

![Polar, Hélice](../img/anim/polar_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,17°. Con modos deslizantes baja a 0,02°.

**Par.** El eje 2 es el más exigido: pico del 33 % y valor RMS del 29 % de su máximo; lo que más pesa en él es la gravedad (91 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,35 mm de error máximo, 6,7 veces menos que PID. La alternativa más precisa es par calculado, con 0,46 mm, un 31 % más.

![Movimiento, error y par de cada eje](../img/estudio/polar_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,2° | 37°/s | 0,05° | 0,01° | 13 % | 5 % |
| 2 | 12,3° | 14°/s | 0,17° | 0,02° | 33 % | 29 % |
| 3 | 247,4 mm | 484 mm/s | 1,46 mm | 0,30 mm | 26 % | 14 % |

</details>

### Figura en ocho

![Polar, Figura en ocho](../img/anim/polar_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,21°. Con modos deslizantes baja a 0,02°.

**Par.** El eje 2 es el más exigido: pico del 35 % y valor RMS del 28 % de su máximo; lo que más pesa en él es la gravedad (93 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,33 mm de error máximo, 8,6 veces menos que PID. La alternativa más precisa es par calculado, con 0,44 mm, un 34 % más.

![Movimiento, error y par de cada eje](../img/estudio/polar_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,4° | 40°/s | 0,05° | 0,02° | 14 % | 5 % |
| 2 | 7,5° | 9°/s | 0,21° | 0,02° | 35 % | 28 % |
| 3 | 361,6 mm | 456 mm/s | 0,94 mm | 0,28 mm | 24 % | 11 % |

</details>

## 7. Por qué ganó

**Modos deslizantes** ganó seis rutinas y **prealimentación** dos. Un control sin modelo tiene que aprender la gravedad con el término integral, y mientras la aprende cae: por eso el PID llegó a 14 mm en el pick & place, el peor valor del estudio después del Delta. Cualquier ley que conozca el peso corrige la mayor parte.

## Código y datos

- Código: [`delta_core/industrial/kinematics.py`](../../delta_core/industrial/kinematics.py), [`config/robots/polar.toml`](../../config/robots/polar.toml)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real.
