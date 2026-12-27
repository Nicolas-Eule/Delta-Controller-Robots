# Cartesiano

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![Cartesiano haciendo todas las rutinas](../img/anim/cartesiano_galeria.gif)

Tres guías perpendiculares: cada motor mueve una coordenada. No hay matemática más simple en robótica, y por eso sirve de **patrón de comparación**: todo lo que en los otros robots es acople, Coriolis o singularidad, aquí no existe.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del Cartesiano](../img/anim/cartesiano_directa.gif)

```math
p=\begin{bmatrix}q_1\\q_2\\z_0+q_3\end{bmatrix},\qquad z_0=700\ \text{mm}
```

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del Cartesiano](../img/anim/cartesiano_inversa.gif)

```math
q_1=x,\qquad q_2=y,\qquad q_3=z-z_0
```

Una sola solución. El método numérico también acierta siempre, desde cualquier punto de partida, porque el problema es lineal.

Prueba con 300 posturas al azar:

| Método | Encuentra solución | Tiempo mediano |
|---|---:|---:|
| Analítica | 100 % | 25 µs |
| Numérica, arrancando cerca | 100 % | 252 µs |
| Numérica, arrancando lejos | 100 % | 273 µs |

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del Cartesiano](../img/anim/cartesiano_jacobiano.gif)

```math
J=\begin{bmatrix}1&0&0\\0&1&0\\0&0&1\end{bmatrix}
```

Es constante: el elipsoide de velocidad es una esfera en todo el espacio de trabajo y no hay singularidades. Por eso la animación muestra las flechas viajando sin cambiar de tamaño.

## 4. Dinámica

$`M`$ es diagonal y constante, y no hay Coriolis. Prealimentación y par calculado son **la misma ley** en este robot, y se comprueba: dieron el mismo error hasta la centésima en todas las rutinas. La gravedad solo la siente el eje Z.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 30 % | 0 % | 0 % | 52 % | 17 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, con un tercio de la carga máxima. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 1 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Modos deslizantes | 8,76 | 1,12 | 1,12 | **1,11** | 1,27 | No |
| [Paletizado](#paletizado) | Prealimentación | 5,83 | **0,85** | 0,85 | 0,71 | 1,07 | Sí |
| [Cordón de soldadura](#cordón-de-soldadura) | Prealimentación | 2,58 | **0,29** | 0,29 | 0,24 | 0,35 | Sí |
| [Pintura](#pintura) | Modos deslizantes | 2,65 | 0,36 | 0,36 | **0,28** | 0,46 | Sí |
| [Círculo](#círculo) | Modos deslizantes | 2,72 | 0,33 | 0,33 | **0,25** | 0,40 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Modos deslizantes | 3,33 | 0,47 | 0,47 | **0,41** | 0,67 | Sí |
| [Hélice](#hélice) | Modos deslizantes | 2,26 | 0,48 | 0,48 | **0,36** | 0,54 | Sí |
| [Figura en ocho](#figura-en-ocho) | Modos deslizantes | 2,55 | 0,35 | 0,35 | **0,28** | 0,47 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica.

### Pick & place

![Cartesiano, Pick & place](../img/anim/cartesiano_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 8,76 mm. El 64 % de ese error se explica con un retraso de 7 ms. Con modos deslizantes baja a 1,11 mm. El eje 1 casi no se mueve en esta rutina.

**Par.** El eje 3 es el más exigido: pico del 98 % y valor RMS del 33 % de su máximo; lo que más pesa en él es la inercia propia (47 %). Trabaja cerca del límite: para ir más rápido haría falta más motor.

**Control.** Modos deslizantes deja 1,11 mm de error máximo, 7,9 veces menos que PID. La alternativa más precisa es prealimentación, con 1,12 mm: en la práctica, un empate. **Ninguna ley cumple la tolerancia de 1 mm** a esta velocidad: hay que alargar el ciclo.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0,0 mm | 0 mm/s | 0,00 mm | 0,00 mm | 0 % | 0 % |
| 2 | 375,0 mm | 1123 mm/s | 2,26 mm | 0,45 mm | 47 % | 24 % |
| 3 | 62,5 mm | 874 mm/s | 8,76 mm | 1,11 mm | 98 % | 33 % |

</details>

### Paletizado

![Cartesiano, Paletizado](../img/anim/cartesiano_paletizado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 5,83 mm. Con prealimentación baja a 0,85 mm.

**Par.** El eje 3 es el más exigido: pico del 47 % y valor RMS del 24 % de su máximo; lo que más pesa en él es la gravedad (61 %). Hay margen de motor, así que lo que limita es la precisión. El eje 3 cambia de sentido 15 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,85 mm de error máximo, 6,8 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,71 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_paletizado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 100,0 mm | 140 mm/s | 0,39 mm | 0,10 mm | 10 % | 4 % |
| 2 | 350,0 mm | 979 mm/s | 1,82 mm | 0,45 mm | 40 % | 15 % |
| 3 | 125,0 mm | 700 mm/s | 5,83 mm | 0,85 mm | 47 % | 24 % |

</details>

### Cordón de soldadura

![Cartesiano, Cordón de soldadura](../img/anim/cartesiano_soldadura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 2,55 mm. Con prealimentación baja a 0,24 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 36 % y valor RMS del 22 % de su máximo; lo que más pesa en él es la inercia propia (84 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 40 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,29 mm de error máximo, 8,9 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,24 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_soldadura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 15,0 mm | 165 mm/s | 1,65 mm | 0,13 mm | 36 % | 22 % |
| 2 | 300,0 mm | 53 mm/s | 0,37 mm | 0,11 mm | 7 % | 5 % |
| 3 | 0,0 mm | 0 mm/s | 2,55 mm | 0,24 mm | 21 % | 21 % |

</details>

### Pintura

![Cartesiano, Pintura](../img/anim/cartesiano_pintura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 2,55 mm. Con modos deslizantes baja a 0,18 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 3 es el más exigido: pico del 21 % y valor RMS del 21 % de su máximo; lo que más pesa en él es la gravedad (100 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Modos deslizantes deja 0,28 mm de error máximo, 9,4 veces menos que PID. La alternativa más precisa es prealimentación, con 0,36 mm, un 28 % más.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_pintura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 225,0 mm | 285 mm/s | 0,80 mm | 0,15 mm | 20 % | 6 % |
| 2 | 325,0 mm | 593 mm/s | 0,78 mm | 0,22 mm | 20 % | 10 % |
| 3 | 0,0 mm | 0 mm/s | 2,55 mm | 0,18 mm | 21 % | 21 % |

</details>

### Círculo

![Cartesiano, Círculo](../img/anim/cartesiano_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 2,55 mm. Con modos deslizantes baja a 0,18 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 25 % y valor RMS del 9 % de su máximo; lo que más pesa en él es la inercia propia (63 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Modos deslizantes deja 0,25 mm de error máximo, 10,8 veces menos que PID. La alternativa más precisa es prealimentación, con 0,33 mm, un 29 % más.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 200,0 mm | 375 mm/s | 1,02 mm | 0,18 mm | 25 % | 9 % |
| 2 | 200,0 mm | 421 mm/s | 0,94 mm | 0,18 mm | 17 % | 7 % |
| 3 | 0,0 mm | 0 mm/s | 2,55 mm | 0,18 mm | 21 % | 21 % |

</details>

### Cuadrado con esquinas

![Cartesiano, Cuadrado con esquinas](../img/anim/cartesiano_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 2,55 mm. Con modos deslizantes baja a 0,18 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 36 % y valor RMS del 9 % de su máximo; lo que más pesa en él es la inercia propia (66 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Modos deslizantes deja 0,41 mm de error máximo, 8,1 veces menos que PID. La alternativa más precisa es prealimentación, con 0,47 mm, un 15 % más.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 200,0 mm | 469 mm/s | 1,69 mm | 0,25 mm | 36 % | 9 % |
| 2 | 200,0 mm | 469 mm/s | 1,68 mm | 0,29 mm | 30 % | 8 % |
| 3 | 0,0 mm | 0 mm/s | 2,55 mm | 0,18 mm | 21 % | 21 % |

</details>

### Hélice

![Cartesiano, Hélice](../img/anim/cartesiano_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 2,17 mm. Con modos deslizantes baja a 0,35 mm.

**Par.** El eje 3 es el más exigido: pico del 25 % y valor RMS del 24 % de su máximo; lo que más pesa en él es la gravedad (85 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,36 mm de error máximo, 6,2 veces menos que PID. La alternativa más precisa es prealimentación, con 0,48 mm, un 34 % más.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 150,0 mm | 382 mm/s | 0,78 mm | 0,15 mm | 23 % | 9 % |
| 2 | 150,0 mm | 395 mm/s | 1,03 mm | 0,19 mm | 19 % | 8 % |
| 3 | 100,0 mm | 188 mm/s | 2,17 mm | 0,35 mm | 25 % | 24 % |

</details>

### Figura en ocho

![Cartesiano, Figura en ocho](../img/anim/cartesiano_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 2,55 mm. Con modos deslizantes baja a 0,18 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 3 es el más exigido: pico del 21 % y valor RMS del 21 % de su máximo; lo que más pesa en él es la gravedad (100 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,28 mm de error máximo, 9,0 veces menos que PID. La alternativa más precisa es prealimentación, con 0,35 mm, un 26 % más.

![Movimiento, error y par de cada eje](../img/estudio/cartesiano_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 250,0 mm | 377 mm/s | 0,54 mm | 0,11 mm | 14 % | 7 % |
| 2 | 125,0 mm | 377 mm/s | 1,11 mm | 0,19 mm | 21 % | 8 % |
| 3 | 0,0 mm | 0 mm/s | 2,55 mm | 0,18 mm | 21 % | 21 % |

</details>

## 7. Por qué ganó

**Modos deslizantes** ganó seis rutinas y **prealimentación** dos. Con un modelo tan simple, lo que queda de error es lo que el modelo no sabe: 30 % más de fricción y 10 % más de masa. El término robusto de los modos deslizantes está hecho para eso.

## Código y datos

- Código: [`delta_core/industrial/kinematics.py`](../../delta_core/industrial/kinematics.py), [`config/robots/cartesiano.toml`](../../config/robots/cartesiano.toml)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real.
