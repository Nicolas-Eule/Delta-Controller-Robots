# Delta

[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)

![Delta haciendo todas las rutinas](../img/anim/delta_galeria.gif)

Tres motores fijos en la base mueven una sola plataforma con tres pares de barras. Como los motores no viajan, la masa móvil es pequeña y el robot acelera mucho. A cambio, su geometría es una cadena cerrada y las ecuaciones se resuelven al revés que en un brazo: **la inversa es fácil y la directa es la difícil**.

**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)

## 1. Cinemática directa

*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*

![Cinemática directa del Delta](../img/anim/delta_directa.gif)

Cada brazo gira un ángulo $`q_i`$ en un plano vertical orientado $`\varphi_i`$ (150°, 270° y 30°). Si el codo se corre hacia el centro el radio $`r`$ de la plataforma, esta queda reducida a un punto $`p`$:

```math
e_i(q_i)=\begin{bmatrix}(R-r+L_1\cos q_i)\cos\varphi_i\\(R-r+L_1\cos q_i)\sin\varphi_i\\-L_1\sin q_i\end{bmatrix},\qquad \|p-e_i(q_i)\|^2=L_2^2,\quad i=1,2,3
```

con $`R=63{,}28`$, $`r=32{,}49`$, $`L_1=136`$ y $`L_2=279`$ mm. Cada ecuación es una esfera. El método cerrado resta las ecuaciones de dos en dos, lo que da la recta donde se cortan, y luego corta esa recta con una esfera:

```math
p=e_1+x\,\hat e_x+y\,\hat e_y\pm\sqrt{L_2^2-x^2-y^2}\;\hat e_z
```

El signo elige entre la solución de abajo, que es la del robot, y la **solución espejo** de arriba. Un método numérico que arranque lejos puede caer en la espejo sin avisar.

## 2. Cinemática inversa

*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*

![Cinemática inversa del Delta](../img/anim/delta_inversa.gif)

Con $`x_i`$ y $`y_i`$ las coordenadas de $`p`$ a lo largo y a través del plano del brazo $`i`$, y $`a_i=x_i-(R-r)`$, la condición de la barra queda en una sola incógnita:

```math
E_i\cos q_i+F_i\sin q_i+G_i=0,\quad E_i=-2L_1a_i,\;\;F_i=2L_1z,\;\;G_i=a_i^2+y_i^2+z^2+L_1^2-L_2^2
```

Con $`t_i=\tan(q_i/2)`$ es una ecuación de segundo grado. Las dos raíces son el codo hacia afuera y hacia adentro; se usa el de afuera. Si el discriminante $`E_i^2+F_i^2-G_i^2`$ es negativo, el punto está fuera del alcance de ese brazo.

## 3. Jacobiano

*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*

![Jacobiano del Delta](../img/anim/delta_jacobiano.gif)

Al derivar las tres condiciones respecto al tiempo se obtiene una relación lineal entre velocidades:

```math
\underbrace{\begin{bmatrix}(p-e_1)^T\\(p-e_2)^T\\(p-e_3)^T\end{bmatrix}}_{A}\dot p=\underbrace{\mathrm{diag}\big((p-e_i)^T\,\partial e_i/\partial q_i\big)}_{B}\,\dot q\quad\Rightarrow\quad J=A^{-1}B
```

Hay dos clases de singularidad: si se anula un término de $`B`$, brazo y antebrazo están alineados y el robot pierde movilidad; si $`\det A=0`$, las tres barras quedan en un plano y la plataforma puede moverse **aunque los motores estén quietos**. La segunda es la peligrosa y no existe en los brazos en serie.

## 4. Dinámica

El modelo de Codourey reparte la masa de las barras entre brazo y plataforma: $`\tau=I_b\ddot q+J^T m_p(\ddot p-g)-\tau_g(q)+F(\dot q)`$. La plataforma liviana hace que Coriolis sea despreciable (menos del 1 % del par). A ritmo de contorno mandan la gravedad y la fricción del reductor; en el pick & place manda la inercia.

| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |
|---:|---:|---:|---:|---:|
| 22 % | 5 % | 1 % | 37 % | 36 % |

*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*

## 5. Mejor método por rutina

Error **máximo** de la herramienta en mm con cada ley, sin carga. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.

| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple 3 mm? |
|---|---|---:|---:|---:|---:|---:|:---:|
| [Pick & place](#pick--place) | Prealimentación | 38,69 | **4,02** | 5,79 | 5,55 | 6,66 | No |
| [Círculo](#círculo) | Prealimentación | 16,56 | **1,76** | 3,19 | 1,88 | 3,03 | Sí |
| [Cuadrado con esquinas](#cuadrado-con-esquinas) | Prealimentación | 20,66 | **2,16** | 4,13 | 2,62 | 3,87 | Sí |
| [Hélice](#hélice) | Prealimentación | 21,58 | **2,24** | 3,35 | 2,69 | 3,70 | Sí |
| [Figura en ocho](#figura-en-ocho) | Prealimentación | 18,36 | **1,94** | 3,21 | 2,11 | 3,02 | Sí |

El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.

## 6. Análisis de cada rutina

En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.

El PID del Delta usa el lazo de posición del servo, y casi todo su error es **retraso**: la herramienta pasa por el lugar correcto, pero tarde.

### Pick & place

![Delta, Pick & place](../img/anim/delta_pick_place.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 3: se equivoca hasta 8,18°. El 55 % de ese error se explica con un retraso de 27 ms. Con prealimentación baja a 0,32°.

**Par.** El eje 3 es el más exigido: pico del 40 % y valor RMS del 12 % de su máximo; lo que más pesa en él es la inercia propia (59 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Prealimentación deja 4,02 mm de error máximo, 9,6 veces menos que PID. La alternativa más precisa es modos deslizantes, con 5,55 mm, un 38 % más. **Ninguna ley cumple la tolerancia de 3 mm** a esta velocidad: hay que alargar el ciclo.

![Movimiento, error y par de cada eje](../img/estudio/delta_pick_place.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 33,2° | 300°/s | 8,15° | 0,32° | 40 % | 12 % |
| 2 | 11,7° | 270°/s | 6,38° | 0,29° | 34 % | 12 % |
| 3 | 33,2° | 300°/s | 8,18° | 0,32° | 40 % | 12 % |

</details>

### Círculo

![Delta, Círculo](../img/anim/delta_circulo.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 3,71°. El 90 % de ese error se explica con un retraso de 51 ms. Con prealimentación baja a 0,10°.

**Par.** El eje 2 es el más exigido: pico del 6 % y valor RMS del 3 % de su máximo; lo que más pesa en él es la gravedad (47 %). Hay margen de motor, así que lo que limita es la precisión.

**Control.** Prealimentación deja 1,76 mm de error máximo, 9,4 veces menos que PID. La alternativa más precisa es modos deslizantes, con 1,88 mm: en la práctica, un empate.

![Movimiento, error y par de cada eje](../img/estudio/delta_circulo.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 22,5° | 64°/s | 3,07° | 0,11° | 6 % | 3 % |
| 2 | 22,5° | 67°/s | 3,71° | 0,10° | 6 % | 3 % |
| 3 | 22,5° | 63°/s | 2,88° | 0,10° | 6 % | 4 % |

</details>

### Cuadrado con esquinas

![Delta, Cuadrado con esquinas](../img/anim/delta_cuadrado.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 2: se equivoca hasta 4,53°. El 86 % de ese error se explica con un retraso de 49 ms. Con prealimentación baja a 0,10°.

**Par.** El eje 1 es el más exigido: pico del 7 % y valor RMS del 3 % de su máximo; lo que más pesa en él es la gravedad (42 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 2,16 mm de error máximo, 9,5 veces menos que PID. La alternativa más precisa es modos deslizantes, con 2,62 mm, un 21 % más.

![Movimiento, error y par de cada eje](../img/estudio/delta_cuadrado.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 30,6° | 80°/s | 4,24° | 0,10° | 7 % | 3 % |
| 2 | 24,4° | 87°/s | 4,53° | 0,10° | 7 % | 4 % |
| 3 | 30,6° | 86°/s | 3,86° | 0,10° | 6 % | 3 % |

</details>

### Hélice

![Delta, Hélice](../img/anim/delta_helice.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 1: se equivoca hasta 5,17°. El 88 % de ese error se explica con un retraso de 48 ms. Con prealimentación baja a 0,11°.

**Par.** El eje 1 es el más exigido: pico del 7 % y valor RMS del 4 % de su máximo; lo que más pesa en él es la fricción (44 %). Hay margen de motor, así que lo que limita es la precisión. El eje 1 cambia de sentido 5 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 2,24 mm de error máximo, 9,6 veces menos que PID. La alternativa más precisa es modos deslizantes, con 2,69 mm, un 20 % más.

![Movimiento, error y par de cada eje](../img/estudio/delta_helice.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 33,7° | 100°/s | 5,17° | 0,11° | 7 % | 4 % |
| 2 | 36,2° | 88°/s | 4,65° | 0,11° | 7 % | 3 % |
| 3 | 34,0° | 99°/s | 5,10° | 0,12° | 7 % | 4 % |

</details>

### Figura en ocho

![Delta, Figura en ocho](../img/anim/delta_ocho.gif)

**Movimiento.** Con PID, el eje que más desvía la herramienta es el 1: se equivoca hasta 4,02°. El 89 % de ese error se explica con un retraso de 51 ms. Con prealimentación baja a 0,10°.

**Par.** El eje 1 es el más exigido: pico del 6 % y valor RMS del 2 % de su máximo; lo que más pesa en él es la gravedad (47 %). Hay margen de motor, así que lo que limita es la precisión. El eje 2 cambia de sentido 4 veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica.

**Control.** Prealimentación deja 1,94 mm de error máximo, 9,5 veces menos que PID. La alternativa más precisa es modos deslizantes, con 2,11 mm, un 9 % más.

![Movimiento, error y par de cada eje](../img/estudio/delta_ocho.png)

<details><summary>Tabla por eje</summary>

| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 22,0° | 75°/s | 4,02° | 0,10° | 6 % | 2 % |
| 2 | 11,5° | 56°/s | 2,70° | 0,10° | 6 % | 3 % |
| 3 | 22,0° | 39°/s | 1,96° | 0,10° | 5 % | 4 % |

</details>

## 7. Por qué ganó

**Prealimentación** ganó en las cinco rutinas. Hay tres razones. Primera, el error del PID es retraso (unos 50 ms en los contornos), y la prealimentación lo elimina porque envía el par antes de que aparezca el error. Segunda, con un robot tan liviano y una inercia que cambia menos del 16 %, recalcular el modelo en cada ciclo no aporta. Tercera, par calculado, modos deslizantes y MPC dependen de la velocidad medida con un encoder de 0,088°, y ese ruido entra al par.

## Código y datos

- Código: [`delta_core/kinematics/`](../../delta_core/kinematics/), [`delta_core/dynamics.py`](../../delta_core/dynamics.py), [`delta_core/control/`](../../delta_core/control/)
- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)

> Todos los resultados de esta página son de **simulación**. En el robot real, hasta ahora, solo se ha comprobado que el PID sigue bien la trayectoria.
