# Paletizador

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![Paletizador haciendo todas las rutinas](../img/anim/paletizador_galeria.gif)

Un brazo grande, para 60 kg, con **paralelogramos** que mantienen la herramienta horizontal sin un motor en la muñeca. Los motores del brazo y del antebrazo quedan abajo, así que uno no carga el peso del otro. Es una cadena cerrada, y el modelo lo resuelve con una matriz de transmisión.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del Paletizador](../img/anim/paletizador_directa.gif)

$`q_3`$ se mide respecto a la **horizontal**, no respecto al brazo, porque el paralelogramo transmite el ángulo absoluto:

```math
r=a_1+L_2\sin q_2+L_3\cos q_3+e,\qquad z=d_1+L_2\cos q_2-L_3\sin q_3+f,\qquad \psi=q_1+q_4
```

```math
p=(r\cos q_1,\;r\sin q_1,\;z)
```

con $`a_1=260`$, $`d_1=810`$, $`L_2=1050`$, $`L_3=1200`$, $`e=160`$ y $`f=-240`$ mm. Las cinco articulaciones se obtienen de los cuatro motores con $`q_s=A\,q`$: la muñeca gira $`-q_3`$ y la herramienta queda siempre vertical.

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del Paletizador](../img/anim/paletizador_inversa.gif)

Se quita el giro de la base y queda un triángulo vertical, con $`x_r=r-a_1-e`$ y $`z_r=z-d_1-f`$:

```math
q_1=\mathrm{atan2}(y,x),\qquad \cos c=\frac{x_r^2+z_r^2-L_2^2-L_3^2}{2L_2L_3}
```

```math
q_2=\mathrm{atan2}(x_r,z_r)-\mathrm{atan2}(L_3\sin c,\;L_2+L_3\cos c),\qquad q_3=q_2+c-\tfrac{\pi}{2}
```

De los dos codos, el de abajo casi siempre viola los límites. Por eso, en las pruebas al azar, la analítica devolvió la misma postura en el 99,7 % de los casos.

Prueba con 300 posturas al azar:

| Método | Encuentra solución | Tiempo mediano |
|---|---:|---:|
| Analítica | 100 % | 45 µs |
| Numérica, arrancando cerca | 100 % | 555 µs |
| Numérica, arrancando lejos | 61 % | 1986 µs |

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del Paletizador](../img/anim/paletizador_jacobiano.gif)

En el plano vertical que contiene al brazo:

```math
\begin{bmatrix}\dot r\\\dot z\end{bmatrix}=\begin{bmatrix}L_2\cos q_2&-L_3\sin q_3\\-L_2\sin q_2&-L_3\cos q_3\end{bmatrix}\begin{bmatrix}\dot q_2\\\dot q_3\end{bmatrix},\qquad \det=-L_2L_3\cos(q_2-q_3)
```

y el eje 1 mueve de lado a velocidad $`r\,\dot q_1`$. Cada columna depende de **un solo motor**: esa es la ventaja del paralelogramo. Es singular con brazo y antebrazo alineados.

## 4. Dinámica

Si $`M_s`$ es la inercia de las cinco articulaciones, la que ven los motores es $`M=A^TM_sA`$. La gravedad de los ejes 2 y 3 es la mitad del par total, aun con el paralelogramo, y se vuelve crítica con carga.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 33 % | 6 % | 2 % | 52 % | 7 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, con un tercio de la carga máxima. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 1 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Modos deslizantes | 7,97 | 1,47 | 1,48 | **1,36** | 3,74 | No |
| [Paletizado](#paletizado) | Prealimentación | 3,19 | **0,69** | 0,69 | 0,60 | 1,06 | Sí |
| [Cordón de soldadura](#cordón-de-soldadura) | Prealimentación | 6,66 | **0,64** | 0,66 | 0,62 | 0,87 | Sí |
| [Pintura](#pintura) | Modos deslizantes | 1,33 | 0,31 | 0,32 | **0,25** | 0,41 | Sí |
| [Círculo](#círculo) | Prealimentación | 4,12 | **0,52** | 0,55 | 0,49 | 0,85 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Modos deslizantes | 7,95 | 1,01 | 1,01 | **0,94** | 1,55 | Sí |
| [Hélice](#hélice) | Prealimentación | 3,42 | **0,38** | 0,38 | 0,36 | 0,70 | Sí |
| [Figura en ocho](#figura-en-ocho) | Modos deslizantes | 1,43 | 0,27 | 0,28 | **0,21** | 0,35 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica.

### Pick & place

![Paletizador, Pick & place](../img/anim/paletizador_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,41°. Con modos deslizantes baja a 0,07°.

**Par.** El eje 3 es el más exigido: pico del 100 % y valor RMS del 37 % de su máximo; lo que más pesa en él es la inercia propia (53 %). Trabaja cerca del límite: para ir más rápido haría falta más motor. El eje 3 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 1,36 mm de error máximo, 5,9 veces menos que PID. La alternativa más precisa es prealimentación, con 1,47 mm, un 8 % más. **Ninguna ley cumple la tolerancia de 1 mm** a esta velocidad: hay que alargar el ciclo.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 41,1° | 73°/s | 0,05° | 0,01° | 29 % | 16 % |
| 2 | 12,5° | 59°/s | 0,30° | 0,05° | 95 % | 31 % |
| 3 | 9,5° | 76°/s | 0,41° | 0,07° | 100 % | 37 % |
| 4 | 48,9° | 80°/s | 0,12° | 0,03° | 7 % | 3 % |

</details>

### Paletizado

![Paletizador, Paletizado](../img/anim/paletizador_paletizado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,16°. Con prealimentación baja a 0,04°.

**Par.** El eje 3 es el más exigido: pico del 48 % y valor RMS del 26 % de su máximo; lo que más pesa en él es la gravedad (53 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 15 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,69 mm de error máximo, 4,6 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,60 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_paletizado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 40,2° | 67°/s | 0,04° | 0,02° | 24 % | 9 % |
| 2 | 31,3° | 52°/s | 0,12° | 0,02° | 41 % | 16 % |
| 3 | 24,1° | 72°/s | 0,16° | 0,04° | 48 % | 26 % |
| 4 | 40,2° | 67°/s | 0,09° | 0,03° | 6 % | 2 % |

</details>

### Cordón de soldadura

![Paletizador, Cordón de soldadura](../img/anim/paletizador_soldadura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,24°. Con prealimentación baja a 0,03°.

**Par.** El eje 2 es el más exigido: pico del 68 % y valor RMS del 40 % de su máximo; lo que más pesa en él es la inercia propia (70 %). Queda poco margen para acelerar más. El eje 2 cambia de sentido 40 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,64 mm de error máximo, 10,4 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,62 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_soldadura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 33,4° | 11°/s | 0,05° | 0,01° | 17 % | 7 % |
| 2 | 4,5° | 23°/s | 0,24° | 0,03° | 68 % | 40 % |
| 3 | 1,8° | 10°/s | 0,16° | 0,02° | 49 % | 28 % |
| 4 | 33,4° | 11°/s | 0,07° | 0,03° | 4 % | 2 % |

</details>

### Pintura

![Paletizador, Pintura](../img/anim/paletizador_pintura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,07°. Con modos deslizantes baja a 0,01°.

**Par.** El eje 3 es el más exigido: pico del 27 % y valor RMS del 20 % de su máximo; lo que más pesa en él es la gravedad (83 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,25 mm de error máximo, 5,4 veces menos que PID. La alternativa más precisa es prealimentación, con 0,31 mm, un 26 % más.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_pintura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 45,5° | 50°/s | 0,02° | 0,01° | 12 % | 6 % |
| 2 | 34,0° | 21°/s | 0,03° | 0,01° | 26 % | 14 % |
| 3 | 12,3° | 12°/s | 0,07° | 0,01° | 27 % | 20 % |
| 4 | 45,5° | 50°/s | 0,08° | 0,02° | 4 % | 2 % |

</details>

### Círculo

![Paletizador, Círculo](../img/anim/paletizador_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,16°. Con prealimentación baja a 0,02°.

**Par.** El eje 2 es el más exigido: pico del 49 % y valor RMS del 18 % de su máximo; lo que más pesa en él es la gravedad (58 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Prealimentación deja 0,52 mm de error máximo, 7,9 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,49 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 23,1° | 34°/s | 0,01° | 0,01° | 10 % | 4 % |
| 2 | 27,5° | 49°/s | 0,16° | 0,02° | 49 % | 18 % |
| 3 | 9,5° | 24°/s | 0,16° | 0,02° | 40 % | 21 % |
| 4 | 23,1° | 34°/s | 0,12° | 0,02° | 4 % | 2 % |

</details>

### Cuadrado con esquinas

![Paletizador, Cuadrado con esquinas](../img/anim/paletizador_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 1: se equivoca hasta 0,18°. Con modos deslizantes baja a 0,04°.

**Par.** El eje 2 es el más exigido: pico del 68 % y valor RMS del 16 % de su máximo; lo que más pesa en él es la gravedad (54 %). Queda poco margen para acelerar más. El eje 2 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,94 mm de error máximo, 8,5 veces menos que PID. La alternativa más precisa es par calculado, con 1,01 mm: en la práctica, un empate.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 28,1° | 67°/s | 0,18° | 0,04° | 59 % | 10 % |
| 2 | 28,6° | 59°/s | 0,24° | 0,03° | 68 % | 16 % |
| 3 | 10,2° | 16°/s | 0,15° | 0,01° | 37 % | 20 % |
| 4 | 28,1° | 67°/s | 0,24° | 0,04° | 9 % | 2 % |

</details>

### Hélice

![Paletizador, Hélice](../img/anim/paletizador_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,18°. Con prealimentación baja a 0,02°.

**Par.** El eje 2 es el más exigido: pico del 55 % y valor RMS del 17 % de su máximo; lo que más pesa en él es la gravedad (57 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,38 mm de error máximo, 9,1 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,36 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,2° | 26°/s | 0,02° | 0,01° | 12 % | 4 % |
| 2 | 30,9° | 60°/s | 0,18° | 0,02° | 55 % | 17 % |
| 3 | 19,7° | 16°/s | 0,08° | 0,01° | 25 % | 20 % |
| 4 | 17,2° | 26°/s | 0,12° | 0,03° | 4 % | 2 % |

</details>

### Figura en ocho

![Paletizador, Figura en ocho](../img/anim/paletizador_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,08°. Con modos deslizantes baja a 0,01°.

**Par.** El eje 2 es el más exigido: pico del 26 % y valor RMS del 13 % de su máximo; lo que más pesa en él es la gravedad (72 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,21 mm de error máximo, 6,8 veces menos que PID. La alternativa más precisa es prealimentación, con 0,27 mm, un 30 % más.

![Movimiento, error y par de cada eje](../img/estudio/paletizador_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,4° | 28°/s | 0,02° | 0,01° | 13 % | 5 % |
| 2 | 35,0° | 29°/s | 0,04° | 0,01° | 26 % | 13 % |
| 3 | 11,6° | 13°/s | 0,08° | 0,01° | 23 % | 20 % |
| 4 | 17,4° | 28°/s | 0,12° | 0,02° | 4 % | 2 % |

</details>

## 7. Por qué ganó

**Prealimentación** y **modos deslizantes** se reparten cuatro rutinas cada una con errores que difieren en centésimas de milímetro. MPC fue peor que en los demás robots, probablemente porque su horizonte y sus pesos son los mismos para todos los robots y no se ajustaron a una máquina tan pesada. En el pick & place ninguna ley cumple 1 mm: es un robot de 2,6 m de alcance moviendo 20 kg a un ritmo que no le corresponde.

## Código y datos

- Código: [`delta_core/industrial/kinematics.py`](../../delta_core/industrial/kinematics.py), [`delta_core/industrial/robot.py`](../../delta_core/industrial/robot.py), [`config/robots/paletizador.toml`](../../config/robots/paletizador.toml)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real.
