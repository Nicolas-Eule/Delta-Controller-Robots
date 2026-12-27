# SCARA

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![SCARA haciendo todas las rutinas](../img/anim/scara_galeria.gif)

Dos giros de eje vertical ponen la herramienta en el plano, un husillo la sube y la baja, y el último eje la orienta. Es rígido en vertical y rápido en horizontal, ideal para ensamblar. La gravedad solo la siente el eje vertical.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del SCARA](../img/anim/scara_directa.gif)

```math
p=\begin{bmatrix}L_1\cos q_1+L_2\cos(q_1+q_2)\\L_1\sin q_1+L_2\sin(q_1+q_2)\\z_0+q_3\end{bmatrix},\qquad \psi=q_1+q_2+q_4
```

con $`L_1=325`$, $`L_2=275`$ y $`z_0=180`$ mm. $`\psi`$ es el giro de la herramienta alrededor de la vertical.

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del SCARA](../img/anim/scara_inversa.gif)

En el plano es un triángulo de lados conocidos. La ley del coseno da el codo y una resta de ángulos da el hombro:

```math
\cos q_2=\frac{x^2+y^2-L_1^2-L_2^2}{2L_1L_2},\qquad q_1=\mathrm{atan2}(y,x)-\mathrm{atan2}(L_2\sin q_2,\;L_1+L_2\cos q_2)
```

```math
q_3=z-z_0,\qquad q_4=\psi-q_1-q_2
```

Hay **dos soluciones**, con el codo a la izquierda o a la derecha. Si $`|\cos q_2|>1`$ el punto no se alcanza.

Prueba con 300 posturas al azar:

| Método | Encuentra solución | Tiempo mediano |
|---|---:|---:|
| Analítica | 100 % | 48 µs |
| Numérica, arrancando cerca | 100 % | 511 µs |
| Numérica, arrancando lejos | 69 % | 1715 µs |

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del SCARA](../img/anim/scara_jacobiano.gif)

```math
J=\begin{bmatrix}-L_1s_1-L_2s_{12}&-L_2s_{12}&0&0\\L_1c_1+L_2c_{12}&L_2c_{12}&0&0\\0&0&1&0\end{bmatrix},\qquad \det J_{xy}=L_1L_2\sin q_2
```

con $`s_{12}=\sin(q_1+q_2)`$. Se vuelve singular con el brazo estirado o plegado. En la animación, el elipsoide se aplasta cuando $`q_2\to0`$: la herramienta ya no puede avanzar en la dirección del brazo.

## 4. Dinámica

Los dos giros no cargan peso, así que su par es inercia, acople y fricción. El par de gravedad que aparece en las gráficas es el del eje Z, casi constante. El acople es visible: al acelerar el eje 1, el eje 2 siente un empujón sin haberse movido.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 27 % | 8 % | 3 % | 43 % | 19 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, con un tercio de la carga máxima. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 1 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Prealimentación | 8,73 | **0,95** | 0,95 | 0,94 | 1,02 | Sí |
| [Paletizado](#paletizado) | Modos deslizantes | 6,26 | 1,00 | 1,00 | **0,81** | 1,18 | Sí |
| [Cordón de soldadura](#cordón-de-soldadura) | Prealimentación | 1,78 | **0,23** | 0,23 | 0,19 | 0,25 | Sí |
| [Pintura](#pintura) | Prealimentación | 1,99 | **0,32** | 0,30 | 0,24 | 0,41 | Sí |
| [Círculo](#círculo) | Prealimentación | 1,86 | **0,30** | 0,31 | 0,25 | 0,44 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Modos deslizantes | 2,08 | 0,36 | 0,36 | **0,32** | 0,51 | Sí |
| [Hélice](#hélice) | Modos deslizantes | 1,37 | 0,58 | 0,59 | **0,45** | 0,62 | Sí |
| [Figura en ocho](#figura-en-ocho) | Modos deslizantes | 1,76 | 0,30 | 0,30 | **0,24** | 0,37 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica.

### Pick & place

![SCARA, Pick & place](../img/anim/scara_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 8,67 mm. El 86 % de ese error se explica con un retraso de 9 ms. Con prealimentación baja a 0,95 mm.

**Par.** El eje 3 es el más exigido: pico del 49 % y valor RMS del 16 % de su máximo; lo que más pesa en él es la inercia propia (45 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Prealimentación deja 0,95 mm de error máximo, 9,2 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,94 mm: en la práctica, un empate.

![Movimiento, error y par de cada eje](../img/estudio/scara_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 41,1° | 147°/s | 0,33° | 0,07° | 22 % | 11 % |
| 2 | 6,6° | 42°/s | 0,40° | 0,06° | 13 % | 5 % |
| 3 | 47,5 mm | 742 mm/s | 8,67 mm | 0,95 mm | 49 % | 16 % |
| 4 | 48,9° | 166°/s | 1,05° | 0,32° | 4 % | 2 % |

</details>

### Paletizado

![SCARA, Paletizado](../img/anim/scara_paletizado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 6,26 mm. El 40 % de ese error se explica con un retraso de 5 ms. Con modos deslizantes baja a 0,81 mm.

**Par.** El eje 3 es el más exigido: pico del 25 % y valor RMS del 11 % de su máximo; lo que más pesa en él es la gravedad (50 %). Hay margen de motor, así que lo que limita es la precisión. El eje 3 cambia de sentido 15 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,81 mm de error máximo, 7,7 veces menos que PID. La alternativa más precisa es par calculado, con 1,00 mm, un 24 % más.

![Movimiento, error y par de cada eje](../img/estudio/scara_paletizado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 39,8° | 130°/s | 0,27° | 0,06° | 19 % | 7 % |
| 2 | 22,7° | 64°/s | 0,34° | 0,06° | 12 % | 3 % |
| 3 | 95,0 mm | 594 mm/s | 6,26 mm | 0,81 mm | 25 % | 11 % |
| 4 | 47,6° | 156°/s | 0,96° | 0,24° | 4 % | 2 % |

</details>

### Cordón de soldadura

![SCARA, Cordón de soldadura](../img/anim/scara_soldadura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 1,74 mm. Con prealimentación baja a 0,16 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 11 % y valor RMS del 6 % de su máximo; lo que más pesa en él es la inercia propia (63 %). Hay margen de motor, así que lo que limita es la precisión. El eje 4 cambia de sentido 41 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,23 mm de error máximo, 7,6 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,19 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/scara_soldadura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 33,4° | 22°/s | 0,12° | 0,02° | 10 % | 4 % |
| 2 | 6,6° | 34°/s | 0,28° | 0,03° | 11 % | 6 % |
| 3 | 0,0 mm | 0 mm/s | 1,74 mm | 0,16 mm | 9 % | 9 % |
| 4 | 34,0° | 27°/s | 0,92° | 0,20° | 3 % | 2 % |

</details>

### Pintura

![SCARA, Pintura](../img/anim/scara_pintura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 1,74 mm. Con prealimentación baja a 0,16 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 9 % y valor RMS del 5 % de su máximo; lo que más pesa en él es la inercia propia (55 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 0,32 mm de error máximo, 6,2 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,24 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/scara_pintura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 54,9° | 99°/s | 0,14° | 0,04° | 9 % | 5 % |
| 2 | 48,4° | 69°/s | 0,22° | 0,06° | 8 % | 3 % |
| 3 | 0,0 mm | 0 mm/s | 1,74 mm | 0,16 mm | 9 % | 9 % |
| 4 | 63,1° | 101°/s | 1,43° | 0,28° | 3 % | 2 % |

</details>

### Círculo

![SCARA, Círculo](../img/anim/scara_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 1,74 mm. Con prealimentación baja a 0,16 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 10 % y valor RMS del 4 % de su máximo; lo que más pesa en él es la inercia propia (50 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Prealimentación deja 0,30 mm de error máximo, 6,3 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,25 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/scara_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 27,5° | 72°/s | 0,12° | 0,04° | 10 % | 4 % |
| 2 | 38,4° | 78°/s | 0,20° | 0,06° | 8 % | 3 % |
| 3 | 0,0 mm | 0 mm/s | 1,74 mm | 0,16 mm | 9 % | 9 % |
| 4 | 32,7° | 83°/s | 1,56° | 0,26° | 3 % | 2 % |

</details>

### Cuadrado con esquinas

![SCARA, Cuadrado con esquinas](../img/anim/scara_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 1,74 mm. Con modos deslizantes baja a 0,12 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 16 % y valor RMS del 4 % de su máximo; lo que más pesa en él es la inercia propia (56 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,32 mm de error máximo, 6,6 veces menos que PID. La alternativa más precisa es par calculado, con 0,36 mm, un 14 % más.

![Movimiento, error y par de cada eje](../img/estudio/scara_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 38,7° | 93°/s | 0,25° | 0,06° | 16 % | 4 % |
| 2 | 40,3° | 75°/s | 0,19° | 0,05° | 7 % | 3 % |
| 3 | 0,0 mm | 0 mm/s | 1,74 mm | 0,12 mm | 9 % | 9 % |
| 4 | 46,5° | 55°/s | 1,22° | 0,18° | 3 % | 2 % |

</details>

### Hélice

![SCARA, Hélice](../img/anim/scara_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 1,27 mm. Con modos deslizantes baja a 0,43 mm.

**Par.** El eje 3 es el más exigido: pico del 12 % y valor RMS del 11 % de su máximo; lo que más pesa en él es la gravedad (75 %). Hay margen de motor, así que lo que limita es la precisión. El eje 4 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,45 mm de error máximo, 3,1 veces menos que PID. La alternativa más precisa es prealimentación, con 0,58 mm, un 30 % más.

![Movimiento, error y par de cada eje](../img/estudio/scara_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 20,6° | 59°/s | 0,15° | 0,03° | 10 % | 4 % |
| 2 | 28,6° | 80°/s | 0,20° | 0,06° | 8 % | 3 % |
| 3 | 76,0 mm | 142 mm/s | 1,27 mm | 0,43 mm | 12 % | 11 % |
| 4 | 24,4° | 69°/s | 1,51° | 0,19° | 3 % | 2 % |

</details>

### Figura en ocho

![SCARA, Figura en ocho](../img/anim/scara_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 1,74 mm. Con modos deslizantes baja a 0,12 mm. El eje 3 casi no se mueve en esta rutina.

**Par.** El eje 1 es el más exigido: pico del 10 % y valor RMS del 4 % de su máximo; lo que más pesa en él es la inercia propia (49 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,24 mm de error máximo, 7,4 veces menos que PID. La alternativa más precisa es par calculado, con 0,30 mm, un 25 % más.

![Movimiento, error y par de cada eje](../img/estudio/scara_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 29,5° | 57°/s | 0,15° | 0,03° | 10 % | 4 % |
| 2 | 48,4° | 84°/s | 0,24° | 0,04° | 9 % | 4 % |
| 3 | 0,0 mm | 0 mm/s | 1,74 mm | 0,12 mm | 9 % | 9 % |
| 4 | 38,1° | 96°/s | 1,51° | 0,20° | 3 % | 2 % |

</details>

## 7. Por qué ganó

Aquí las leyes con modelo quedan muy cerca. **Prealimentación** ganó cuatro rutinas y **modos deslizantes** las otras cuatro. Modos deslizantes siempre tuvo un error igual o menor, pero cuando la diferencia es de décimas de milímetro el puntaje premia el menor cómputo, y la prealimentación calcula el modelo una sola vez, antes de empezar.

## Código y datos

- Código: [`delta_core/industrial/kinematics.py`](../../delta_core/industrial/kinematics.py), [`config/robots/scara.toml`](../../config/robots/scara.toml)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real.
