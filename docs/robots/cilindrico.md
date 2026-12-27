# Cilíndrico

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![Cilíndrico haciendo todas las rutinas](../img/anim/cilindrico_galeria.gif)

Un giro de la columna, un avance vertical y otro radial: el robot trabaja en coordenadas cilíndricas. Se usa para cargar máquinas, entrando y saliendo en línea recta.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del Cilíndrico](../img/anim/cilindrico_directa.gif)

```math
p=\big((r_0+q_3)\cos q_1,\;(r_0+q_3)\sin q_1,\;z_0+q_2\big),\qquad \psi=q_1+q_4
```

con $`r_0=350`$ y $`z_0=150`$ mm.

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del Cilíndrico](../img/anim/cilindrico_inversa.gif)

```math
q_1=\mathrm{atan2}(y,x),\qquad q_2=z-z_0,\qquad q_3=\sqrt{x^2+y^2}-r_0,\qquad q_4=\psi-q_1
```

Cada eje es una coordenada cilíndrica del punto. No hay codos y la solución es única.

Prueba con 300 posturas al azar:

| Método | Encuentra solución | Tiempo mediano |
|---|---:|---:|
| Analítica | 100 % | 27 µs |
| Numérica, arrancando cerca | 100 % | 475 µs |
| Numérica, arrancando lejos | 69 % | 1611 µs |

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del Cilíndrico](../img/anim/cilindrico_jacobiano.gif)

Con $`r=r_0+q_3`$:

```math
J=\begin{bmatrix}-r\sin q_1&0&\cos q_1&0\\r\cos q_1&0&\sin q_1&0\\0&1&0&0\end{bmatrix},\qquad |\det J_{123}|=r
```

Solo sería singular con la herramienta sobre la columna, y las cotas lo impiden. El elipsoide crece con $`r`$: a brazo extendido, el mismo giro mueve más la herramienta y también amplifica más el error.

## 4. Dinámica

La inercia del giro crece con el cuadrado de la extensión, $`M_{11}\approx I_0+m(r-r_c)^2`$. Al girar mientras el brazo sale aparece el par de Coriolis $`2m(r-r_c)\dot r\,\dot q_1`$, el mismo efecto por el que un patinador gira más lento al abrir los brazos.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 27 % | 0 % | 2 % | 54 % | 17 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, con un tercio de la carga máxima. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 1 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Modos deslizantes | 9,05 | 1,21 | 1,21 | **1,18** | 1,32 | No |
| [Paletizado](#paletizado) | Prealimentación | 5,75 | **0,87** | 0,87 | 0,72 | 1,13 | Sí |
| [Cordón de soldadura](#cordón-de-soldadura) | Prealimentación | 2,65 | **0,37** | 0,37 | 0,30 | 0,43 | Sí |
| [Pintura](#pintura) | Modos deslizantes | 2,69 | 0,42 | 0,42 | **0,33** | 0,52 | Sí |
| [Círculo](#círculo) | Modos deslizantes | 2,94 | 0,44 | 0,44 | **0,36** | 0,55 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Modos deslizantes | 3,59 | 0,59 | 0,58 | **0,50** | 0,79 | Sí |
| [Hélice](#hélice) | Modos deslizantes | 2,37 | 0,55 | 0,54 | **0,41** | 0,62 | Sí |
| [Figura en ocho](#figura-en-ocho) | Modos deslizantes | 2,62 | 0,44 | 0,44 | **0,34** | 0,54 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica.

### Pick & place

![Cilíndrico, Pick & place](../img/anim/cilindrico_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 9,05 mm. El 55 % de ese error se explica con un retraso de 6 ms. Con modos deslizantes baja a 1,18 mm.

**Par.** El eje 2 es el más exigido: pico del 92 % y valor RMS del 31 % de su máximo; lo que más pesa en él es la inercia propia (48 %). Trabaja cerca del límite: para ir más rápido haría falta más motor.

**Control.** Modos deslizantes deja 1,18 mm de error máximo, 7,7 veces menos que PID. La alternativa más precisa es par calculado, con 1,21 mm: en la práctica, un empate. **Ninguna ley cumple la tolerancia de 1 mm** a esta velocidad: hay que alargar el ciclo.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 41,1° | 119°/s | 0,19° | 0,04° | 36 % | 19 % |
| 2 | 72,5 mm | 944 mm/s | 9,05 mm | 1,18 mm | 92 % | 31 % |
| 3 | 39,4 mm | 209 mm/s | 1,37 mm | 0,23 mm | 13 % | 6 % |
| 4 | 48,9° | 130°/s | 0,59° | 0,13° | 5 % | 3 % |

</details>

### Paletizado

![Cilíndrico, Paletizado](../img/anim/cilindrico_paletizado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 5,75 mm. Con prealimentación baja a 0,87 mm.

**Par.** El eje 2 es el más exigido: pico del 43 % y valor RMS del 22 % de su máximo; lo que más pesa en él es la gravedad (61 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 15 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,87 mm de error máximo, 6,6 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,72 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_paletizado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 40,2° | 109°/s | 0,15° | 0,04° | 31 % | 12 % |
| 2 | 145,0 mm | 752 mm/s | 5,75 mm | 0,87 mm | 43 % | 22 % |
| 3 | 136,1 mm | 326 mm/s | 1,22 mm | 0,30 mm | 16 % | 5 % |
| 4 | 40,2° | 109°/s | 0,42° | 0,16° | 5 % | 2 % |

</details>

### Cordón de soldadura

![Cilíndrico, Cordón de soldadura](../img/anim/cilindrico_soldadura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 2,61 mm. Con prealimentación baja a 0,32 mm. El eje 2 casi no se mueve en esta rutina.

**Par.** El eje 3 es el más exigido: pico del 25 % y valor RMS del 14 % de su máximo; lo que más pesa en él es la inercia propia (74 %). Hay margen de motor, así que lo que limita es la precisión. El eje 3 cambia de sentido 40 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,37 mm de error máximo, 7,1 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,30 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_soldadura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 33,4° | 11°/s | 0,05° | 0,01° | 10 % | 4 % |
| 2 | 0,0 mm | 0 mm/s | 2,61 mm | 0,32 mm | 20 % | 20 % |
| 3 | 39,8 mm | 201 mm/s | 2,02 mm | 0,16 mm | 25 % | 14 % |
| 4 | 33,4° | 11°/s | 0,31° | 0,12° | 3 % | 2 % |

</details>

### Pintura

![Cilíndrico, Pintura](../img/anim/cilindrico_pintura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 2,61 mm. Con modos deslizantes baja a 0,24 mm. El eje 2 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 20 % y valor RMS del 20 % de su máximo; lo que más pesa en él es la gravedad (100 %). Hay margen de motor, así que lo que limita es la precisión. El eje 3 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,33 mm de error máximo, 8,2 veces menos que PID. La alternativa más precisa es prealimentación, con 0,42 mm, un 28 % más.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_pintura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 45,5° | 81°/s | 0,07° | 0,02° | 15 % | 8 % |
| 2 | 0,0 mm | 0 mm/s | 2,61 mm | 0,24 mm | 20 % | 20 % |
| 3 | 285,6 mm | 295 mm/s | 0,96 mm | 0,20 mm | 14 % | 6 % |
| 4 | 45,5° | 81°/s | 0,57° | 0,11° | 4 % | 3 % |

</details>

### Círculo

![Cilíndrico, Círculo](../img/anim/cilindrico_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 2,61 mm. Con modos deslizantes baja a 0,24 mm. El eje 2 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 20 % y valor RMS del 20 % de su máximo; lo que más pesa en él es la gravedad (100 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Modos deslizantes deja 0,36 mm de error máximo, 8,3 veces menos que PID. La alternativa más precisa es prealimentación, con 0,44 mm, un 24 % más.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 23,1° | 56°/s | 0,06° | 0,02° | 13 % | 5 % |
| 2 | 0,0 mm | 0 mm/s | 2,61 mm | 0,24 mm | 20 % | 20 % |
| 3 | 232,0 mm | 435 mm/s | 1,37 mm | 0,27 mm | 19 % | 8 % |
| 4 | 23,1° | 56°/s | 0,69° | 0,10° | 3 % | 2 % |

</details>

### Cuadrado con esquinas

![Cilíndrico, Cuadrado con esquinas](../img/anim/cilindrico_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 2,61 mm. Con modos deslizantes baja a 0,24 mm. El eje 2 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 28 % y valor RMS del 7 % de su máximo; lo que más pesa en él es la inercia propia (62 %). Hay margen de motor, así que lo que limita es la precisión. El eje 3 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,50 mm de error máximo, 7,2 veces menos que PID. La alternativa más precisa es par calculado, con 0,58 mm, un 16 % más.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 28,1° | 67°/s | 0,19° | 0,04° | 28 % | 7 % |
| 2 | 0,0 mm | 0 mm/s | 2,61 mm | 0,24 mm | 20 % | 20 % |
| 3 | 241,6 mm | 485 mm/s | 1,91 mm | 0,31 mm | 25 % | 7 % |
| 4 | 28,1° | 67°/s | 0,57° | 0,10° | 4 % | 2 % |

</details>

### Hélice

![Cilíndrico, Hélice](../img/anim/cilindrico_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 2,21 mm. Con modos deslizantes baja a 0,38 mm.

**Par.** El eje 2 es el más exigido: pico del 23 % y valor RMS del 22 % de su máximo; lo que más pesa en él es la gravedad (86 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,41 mm de error máximo, 5,8 veces menos que PID. La alternativa más precisa es par calculado, con 0,54 mm, un 33 % más.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,2° | 42°/s | 0,07° | 0,02° | 15 % | 6 % |
| 2 | 116,0 mm | 218 mm/s | 2,21 mm | 0,38 mm | 23 % | 22 % |
| 3 | 174,0 mm | 407 mm/s | 1,25 mm | 0,22 mm | 15 % | 7 % |
| 4 | 17,2° | 42°/s | 0,69° | 0,10° | 3 % | 2 % |

</details>

### Figura en ocho

![Cilíndrico, Figura en ocho](../img/anim/cilindrico_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 2,61 mm. Con modos deslizantes baja a 0,24 mm. El eje 2 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 20 % y valor RMS del 20 % de su máximo; lo que más pesa en él es la gravedad (100 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,34 mm de error máximo, 7,6 veces menos que PID. La alternativa más precisa es prealimentación, con 0,44 mm, un 29 % más.

![Movimiento, error y par de cada eje](../img/estudio/cilindrico_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,4° | 46°/s | 0,08° | 0,02° | 16 % | 6 % |
| 2 | 0,0 mm | 0 mm/s | 2,61 mm | 0,24 mm | 20 % | 20 % |
| 3 | 290,0 mm | 414 mm/s | 0,94 mm | 0,20 mm | 12 % | 6 % |
| 4 | 17,4° | 46°/s | 0,72° | 0,09° | 4 % | 2 % |

</details>

## 7. Por qué ganó

**Modos deslizantes** ganó seis rutinas y **prealimentación** dos (paletizado y soldadura). Prealimentación y par calculado dieron casi lo mismo: el acople es menor del 3 % del par, así que recalcular el modelo en cada ciclo no compensa. La mejora de los modos deslizantes viene de absorber la fricción que el modelo no conoce.

## Código y datos

- Código: [`delta_core/industrial/kinematics.py`](../../delta_core/industrial/kinematics.py), [`config/robots/cilindrico.toml`](../../config/robots/cilindrico.toml)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real.
