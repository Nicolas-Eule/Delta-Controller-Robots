# Antropomórfico 6R

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![Antropomórfico 6R haciendo todas las rutinas](../img/anim/antropomorfico_6r_galeria.gif)

Seis giros en serie: tres llevan la muñeca a su lugar y tres orientan la herramienta. Es el robot más versátil y el de matemática más rica: hasta ocho posturas para el mismo punto y tres familias de singularidades. Las cotas y masas son las publicadas del ABB IRB 120.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del Antropomórfico 6R](../img/anim/antropomorfico_6r_directa.gif)

Los ejes son $`z,y,y,x,y,x`$. La orientación y la posición salen de multiplicar los giros y las traslaciones en orden:

```math
R=R_z(q_1)\,R_y(q_2+q_3)\,R_x(q_4)\,R_y(q_5)\,R_x(q_6),\qquad p=p_w+d_6\,R\,\hat x
```

```math
p_w=\begin{bmatrix}\rho\cos q_1\\\rho\sin q_1\\d_1+L_2\cos q_2+L_3\cos(q_2+q_3+\gamma)\end{bmatrix},\quad \rho=L_2\sin q_2+L_3\sin(q_2+q_3+\gamma)
```

con $`d_1=290`$, $`L_2=270`$, $`L_3=310`$, $`d_6=152`$ mm (brida y herramienta) y $`\gamma=76{,}9°`$, el ángulo que forma el antebrazo por su desfase de 70 mm. $`p_w`$ es el centro de la muñeca: los tres últimos ejes se cruzan ahí y no lo mueven.

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del Antropomórfico 6R](../img/anim/antropomorfico_6r_inversa.gif)

Pieper mostró que, si tres ejes se cruzan en un punto, el problema de seis incógnitas se parte en dos de tres.

**Posición.** Se retrocede desde la herramienta, $`p_w=p-d_6R\hat x`$, y se resuelve el triángulo hombro-codo-muñeca con $`x=\pm\sqrt{p_{wx}^2+p_{wy}^2}`$ y $`z=p_{wz}-d_1`$:

```math
q_1=\mathrm{atan2}(\pm p_{wy},\pm p_{wx}),\qquad \cos c=\frac{x^2+z^2-L_2^2-L_3^2}{2L_2L_3},\qquad q_3=c-\gamma
```

```math
q_2=\mathrm{atan2}(x,z)-\mathrm{atan2}(L_3\sin c,\;L_2+L_3\cos c)
```

**Orientación.** Lo que falta girar es $`R_{36}=R_y(q_2+q_3)^TR_z(q_1)^TR`$, y de sus elementos salen $`q_4,q_5,q_6`$ como ángulos de Euler $`x\text{-}y\text{-}x`$.

Dos hombros × dos codos × dos muñecas = **ocho soluciones**. Se toma la que esté dentro de los límites y más cerca de la postura anterior.

Prueba con 300 posturas al azar:

| Método | Encuentra solución | Tiempo mediano |
|---|---:|---:|
| Analítica | 100 % | 183 µs |
| Numérica, arrancando cerca | 100 % | 982 µs |
| Numérica, arrancando lejos | 36 % | 4314 µs |

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del Antropomórfico 6R](../img/anim/antropomorfico_6r_jacobiano.gif)

La columna de cada eje $`i`$ es la velocidad que produce al girar a 1 rad/s, con $`a_i`$ su dirección y $`o_i`$ un punto suyo:

```math
J=\begin{bmatrix}a_1\times(p-o_1)&\cdots&a_6\times(p-o_6)\\a_1&\cdots&a_6\end{bmatrix},\qquad |\det J|=L_2L_3\;|\sin c|\;|\rho|\;|\sin q_5|
```

El determinante factorizado muestra las tres singularidades: **codo** estirado ($`\sin c=0`$), **hombro** con la muñeca sobre el eje 1 ($`\rho=0`$) y **muñeca** con los ejes 4 y 6 alineados ($`\sin q_5=0`$). Cerca de la última, un giro pequeño de la herramienta pide velocidades enormes a esos ejes.

## 4. Dinámica

La gravedad es el mayor componente del par, y la cargan los ejes 2 y 3. El acople entre ejes es el 7 % del par y la inercia que ve un eje cambia hasta un 83 % dentro de una misma rutina, según qué tan estirado esté el brazo.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 17 % | 7 % | 1 % | 58 % | 16 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, con un tercio de la carga máxima. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 1 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Modos deslizantes | 11,86 | 1,39 | 1,12 | **1,00** | 1,26 | No |
| [Paletizado](#paletizado) | Modos deslizantes | 9,01 | 1,01 | 0,86 | **0,71** | 1,00 | Sí |
| [Cordón de soldadura](#cordón-de-soldadura) | Par calculado | 4,60 | 0,64 | **0,40** | 0,31 | 0,44 | Sí |
| [Pintura](#pintura) | Modos deslizantes | 3,48 | 0,66 | 0,44 | **0,34** | 0,52 | Sí |
| [Círculo](#círculo) | Modos deslizantes | 5,09 | 0,60 | 0,41 | **0,31** | 0,50 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Modos deslizantes | 4,77 | 0,70 | 0,46 | **0,33** | 0,50 | Sí |
| [Hélice](#hélice) | Modos deslizantes | 4,84 | 0,65 | 0,46 | **0,35** | 0,49 | Sí |
| [Figura en ocho](#figura-en-ocho) | Modos deslizantes | 4,22 | 0,70 | 0,39 | **0,29** | 0,43 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica.

### Pick & place

![Antropomórfico 6R, Pick & place](../img/anim/antropomorfico_6r_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,92°. Con modos deslizantes baja a 0,08°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 79 % y valor RMS del 26 % de su máximo; lo que más pesa en él es la inercia propia (43 %). Queda poco margen para acelerar más. El eje 3 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 1,00 mm de error máximo, 11,8 veces menos que PID. La alternativa más precisa es par calculado, con 1,12 mm, un 11 % más. **Ninguna ley cumple la tolerancia de 1 mm** a esta velocidad: hay que alargar el ciclo.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 41,1° | 144°/s | 0,33° | 0,07° | 15 % | 8 % |
| 2 | 10,0° | 84°/s | 0,96° | 0,11° | 79 % | 26 % |
| 3 | 6,6° | 42°/s | 0,92° | 0,08° | 45 % | 17 % |
| 4 | 0,0° | 0°/s | 0,20° | 0,03° | 3 % | 2 % |
| 5 | 7,4° | 116°/s | 0,84° | 0,13° | 15 % | 5 % |
| 6 | 48,9° | 158°/s | 1,02° | 0,22° | 6 % | 4 % |

</details>

### Paletizado

![Antropomórfico 6R, Paletizado](../img/anim/antropomorfico_6r_paletizado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,71°. Con modos deslizantes baja a 0,09°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 37 % y valor RMS del 18 % de su máximo; lo que más pesa en él es la gravedad (58 %). Hay margen de motor, así que lo que limita es la precisión. El eje 3 cambia de sentido 27 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,71 mm de error máximo, 12,7 veces menos que PID. La alternativa más precisa es par calculado, con 0,86 mm, un 21 % más.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_paletizado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 40,2° | 132°/s | 0,29° | 0,07° | 13 % | 5 % |
| 2 | 26,0° | 72°/s | 0,70° | 0,06° | 37 % | 18 % |
| 3 | 28,5° | 64°/s | 0,71° | 0,09° | 24 % | 14 % |
| 4 | 0,0° | 0°/s | 0,16° | 0,04° | 3 % | 1 % |
| 5 | 22,6° | 107°/s | 0,65° | 0,14° | 7 % | 3 % |
| 6 | 40,2° | 132°/s | 0,72° | 0,21° | 5 % | 3 % |

</details>

### Cordón de soldadura

![Antropomórfico 6R, Cordón de soldadura](../img/anim/antropomorfico_6r_soldadura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,38°. El 82 % de ese error se explica con un retraso de 6 ms. Con par calculado baja a 0,08°.

**Par.** El eje 2 es el más exigido: pico del 23 % y valor RMS del 15 % de su máximo; lo que más pesa en él es la gravedad (60 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 40 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Par calculado deja 0,40 mm de error máximo, 11,5 veces menos que PID. La alternativa más precisa es modos deslizantes, con 0,31 mm: es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_soldadura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 38,5° | 13°/s | 0,11° | 0,04° | 5 % | 3 % |
| 2 | 4,5° | 21°/s | 0,30° | 0,06° | 23 % | 15 % |
| 3 | 6,7° | 31°/s | 0,38° | 0,08° | 21 % | 13 % |
| 4 | 48,9° | 25°/s | 0,55° | 0,13° | 5 % | 3 % |
| 5 | 4,3° | 10°/s | 0,38° | 0,16° | 7 % | 4 % |
| 6 | 83,5° | 37°/s | 0,81° | 0,21° | 5 % | 3 % |

</details>

### Pintura

![Antropomórfico 6R, Pintura](../img/anim/antropomorfico_6r_pintura.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,32°. Con modos deslizantes baja a 0,06°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 25 % y valor RMS del 16 % de su máximo; lo que más pesa en él es la gravedad (75 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 7 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,34 mm de error máximo, 10,4 veces menos que PID. La alternativa más precisa es par calculado, con 0,44 mm, un 30 % más.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_pintura.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 45,5° | 98°/s | 0,14° | 0,05° | 8 % | 4 % |
| 2 | 31,7° | 42°/s | 0,32° | 0,06° | 25 % | 16 % |
| 3 | 48,9° | 70°/s | 0,25° | 0,08° | 19 % | 13 % |
| 4 | 0,0° | 0°/s | 0,07° | 0,03° | 1 % | 1 % |
| 5 | 17,2° | 28°/s | 0,38° | 0,12° | 4 % | 2 % |
| 6 | 45,5° | 98°/s | 0,98° | 0,19° | 4 % | 3 % |

</details>

### Círculo

![Antropomórfico 6R, Círculo](../img/anim/antropomorfico_6r_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,53°. Con modos deslizantes baja a 0,09°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 23 % y valor RMS del 18 % de su máximo; lo que más pesa en él es la gravedad (74 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Modos deslizantes deja 0,31 mm de error máximo, 16,5 veces menos que PID. La alternativa más precisa es par calculado, con 0,41 mm, un 31 % más.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 23,1° | 68°/s | 0,19° | 0,05° | 7 % | 3 % |
| 2 | 25,3° | 52°/s | 0,25° | 0,06° | 23 % | 18 % |
| 3 | 38,7° | 79°/s | 0,53° | 0,09° | 19 % | 13 % |
| 4 | 0,0° | 0°/s | 0,06° | 0,02° | 1 % | 0 % |
| 5 | 13,4° | 30°/s | 0,40° | 0,13° | 4 % | 3 % |
| 6 | 23,1° | 68°/s | 1,19° | 0,17° | 4 % | 3 % |

</details>

### Cuadrado con esquinas

![Antropomórfico 6R, Cuadrado con esquinas](../img/anim/antropomorfico_6r_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 0,49°. Con modos deslizantes baja a 0,06°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 24 % y valor RMS del 17 % de su máximo; lo que más pesa en él es la gravedad (75 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,33 mm de error máximo, 14,4 veces menos que PID. La alternativa más precisa es par calculado, con 0,46 mm, un 39 % más.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 28,1° | 67°/s | 0,23° | 0,06° | 10 % | 3 % |
| 2 | 26,5° | 52°/s | 0,49° | 0,06° | 24 % | 17 % |
| 3 | 40,6° | 76°/s | 0,18° | 0,08° | 17 % | 12 % |
| 4 | 0,0° | 0°/s | 0,05° | 0,02° | 1 % | 0 % |
| 5 | 14,1° | 26°/s | 0,37° | 0,12° | 4 % | 2 % |
| 6 | 28,1° | 67°/s | 1,01° | 0,16° | 4 % | 3 % |

</details>

### Hélice

![Antropomórfico 6R, Hélice](../img/anim/antropomorfico_6r_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,47°. Con modos deslizantes baja a 0,08°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 26 % y valor RMS del 17 % de su máximo; lo que más pesa en él es la gravedad (73 %). Hay margen de motor, así que lo que limita es la precisión. El eje 5 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,35 mm de error máximo, 13,7 veces menos que PID. La alternativa más precisa es par calculado, con 0,46 mm, un 31 % más.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,2° | 51°/s | 0,21° | 0,04° | 8 % | 3 % |
| 2 | 26,3° | 58°/s | 0,23° | 0,06° | 26 % | 17 % |
| 3 | 30,8° | 82°/s | 0,47° | 0,08° | 18 % | 13 % |
| 4 | 0,0° | 0°/s | 0,09° | 0,02° | 1 % | 0 % |
| 5 | 19,2° | 35°/s | 0,42° | 0,13° | 4 % | 3 % |
| 6 | 17,2° | 51°/s | 1,20° | 0,16° | 4 % | 3 % |

</details>

### Figura en ocho

![Antropomórfico 6R, Figura en ocho](../img/anim/antropomorfico_6r_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 0,35°. Con modos deslizantes baja a 0,07°. El eje 4 casi no se mueve en esta rutina.

**Par.** El eje 2 es el más exigido: pico del 25 % y valor RMS del 16 % de su máximo; lo que más pesa en él es la gravedad (77 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Modos deslizantes deja 0,29 mm de error máximo, 14,6 veces menos que PID. La alternativa más precisa es par calculado, con 0,39 mm, un 35 % más.

![Movimiento, error y par de cada eje](../img/estudio/antropomorfico_6r_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17,4° | 55°/s | 0,23° | 0,04° | 8 % | 4 % |
| 2 | 32,0° | 54°/s | 0,31° | 0,06° | 25 % | 16 % |
| 3 | 48,8° | 85°/s | 0,35° | 0,07° | 16 % | 13 % |
| 4 | 0,0° | 0°/s | 0,09° | 0,02° | 2 % | 0 % |
| 5 | 16,8° | 32°/s | 0,38° | 0,12° | 3 % | 3 % |
| 6 | 17,4° | 55°/s | 1,26° | 0,16° | 4 % | 3 % |

</details>

## 7. Por qué ganó

**Modos deslizantes** ganó en siete rutinas y **par calculado** en el cordón de soldadura. Las dos evalúan la inercia en la postura **medida**; la prealimentación usa la postura deseada y, para corregir, una inercia constante, y por eso su error fue cerca del doble. Es el robot donde usar el modelo completo en cada ciclo marcó la mayor diferencia. En soldadura, par calculado quedó primero por energía y vibración, aunque modos deslizantes tuvo menos error (0,31 frente a 0,40 mm).

## Código y datos

- Código: [`delta_core/industrial/kinematics.py`](../../delta_core/industrial/kinematics.py), [`delta_core/industrial/robot.py`](../../delta_core/industrial/robot.py), [`config/robots/antropomorfico_6r.toml`](../../config/robots/antropomorfico_6r.toml)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real.
