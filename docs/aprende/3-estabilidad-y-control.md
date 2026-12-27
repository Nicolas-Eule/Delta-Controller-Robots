# Bloque 3. Estabilidad y control

[← Bloque 2](2-dinamica.md) · [Índice](README.md) · [Bloque 4: incertidumbre →](4-incertidumbre.md)

**Pilar:** de la dinámica al control. **Rama:** ecuaciones diferenciales ordinarias y parciales, estabilidad de Lyapunov.

**Contenido:** [3.1 Simular](#31-ecuaciones-diferenciales-predecir-el-siguiente-instante) · [3.2 Lyapunov](#32-lyapunov-demostrar-que-llega) · [3.3 PID](#33-pid-corregir-después-del-error) · [3.4 Prealimentación](#34-prealimentación-corregir-antes-del-error) · [3.5 Par calculado](#35-par-calculado-borrar-la-física) · [3.6 Modos deslizantes](#36-modos-deslizantes-aguantar-lo-que-no-se-conoce) · [3.7 Vibraciones](#37-vibraciones-cuando-el-robot-se-dobla) · [3.8 Muestreo y cascada](#38-del-papel-al-motor-muestreo-retardo-y-cascada) · [3.9 Comparación](#39-las-cinco-leyes-lado-a-lado)

---

## 3.1 Ecuaciones diferenciales: predecir el siguiente instante

**La idea.** Una ecuación diferencial dice *hacia dónde* va algo ahora mismo. Para saber dónde estará, se da un paso pequeño, se vuelve a preguntar y se da otro. La forma de dar el paso importa mucho.

![Tres integradores, el mismo péndulo](../img/aprende/integradores2d.gif)

Los tres métodos resuelven el mismo péndulo con el mismo paso de 0,12 s. El método de **Euler** inventa energía y lo hace girar sin control. **Runge-Kutta 4** casi no se equivoca. El **simpléctico** se equivoca un poco, pero nunca acumula energía falsa.

**La matemática.** Con el estado $`x=(q,\dot q)`$, la ecuación del robot es $`\dot x=f(x,\tau)`$:

```math
\dot x=\begin{bmatrix}\dot q\\M^{-1}(q)\big(\tau-C\dot q-g-F\big)\end{bmatrix}
```

| Método | Paso | Error por segundo |
|---|---|---|
| Euler | $`x_{k+1}=x_k+h\,f(x_k)`$ | $`\sim h`$ |
| Euler simpléctico | $`\dot q_{k+1}=\dot q_k+h\ddot q_k`$, luego $`q_{k+1}=q_k+h\,\dot q_{k+1}`$ | $`\sim h`$, con la energía acotada |
| Runge-Kutta 4 | Promedio de cuatro pendientes | $`\sim h^4`$ |

**En el código.** [`industrial/simulate.py`](../../delta_core/industrial/simulate.py) integra la planta con pasos más finos que el ciclo del controlador, porque el robot real no espera al computador.

---

## 3.2 Lyapunov: demostrar que llega

**La idea.** Suelte una canica en un tazón. No hace falta calcular su recorrido para saber dónde terminará: si siempre pierde altura, acabará en el fondo. Lyapunov convirtió esa observación en un teorema.

![Tres trayectorias bajan por el tazón de Lyapunov](../img/aprende/lyapunov3d.gif)

**La matemática.** Si existe una función $`V(x)`$ que vale cero en la meta, es positiva en el resto y siempre baja ($`\dot V<0`$), el sistema llega a la meta desde cualquier punto donde eso se cumpla. No hay que resolver la ecuación diferencial.

**Demostración para un robot.** Control PD con compensación de gravedad hacia una posición fija $`q_d`$, con $`e=q_d-q`$:

```math
\tau=K_pe-K_d\dot q+g(q),\qquad V=\underbrace{\tfrac12\dot q^TM\dot q}_{\text{cinética}}+\underbrace{\tfrac12e^TK_pe}_{\text{resorte virtual}}
```

Al derivar y sustituir la ecuación del robot:

```math
\dot V=\dot q^T\big(M\ddot q+\tfrac12\dot M\dot q\big)-\dot q^TK_pe=\tfrac12\dot q^T(\dot M-2C)\dot q-\dot q^TK_d\dot q=-\dot q^TK_d\dot q\leq0
```

El término con $`\dot M-2C`$ se anula por la propiedad del [bloque 2](2-dinamica.md#21-lagrange-la-energía-escribe-las-ecuaciones). Queda $`\dot V=0`$ solo si $`\dot q=0`$, y el **principio de LaSalle** completa el argumento: el único lugar donde el robot puede quedarse quieto es $`e=0`$. $`\blacksquare`$

Esto vale para **cualquier** robot rígido, sin conocer sus masas, solo su gravedad.

**Ejercicio.** ¿Qué falla en la demostración si no se compensa la gravedad?
<details><summary>Respuesta</summary>

Al quedar quieto debe cumplirse $`K_pe=g(q)`$, así que $`e\neq0`$: el robot se descuelga y se detiene antes de llegar. El término integral del PID existe para corregir eso.

</details>

---

## 3.3 PID: corregir después del error

**La idea.** Es como manejar una bicicleta: si me salí a la derecha, corrijo a la izquierda (P); si ya estoy volviendo rápido, suelto (D); si llevo rato torcido, insisto (I).

![Poco, mucho y el amortiguamiento justo](../img/aprende/pd2d.gif)

**La matemática.** Para un eje de inercia $`J_0`$:

```math
\tau=J_0\Big(\omega_n^2\,e+2\zeta\omega_n\,\dot e+K_I\!\int\!e\,dt\Big)
```

$`\omega_n`$ es qué tan rápido responde y $`\zeta`$ cuánto amortigua. Con $`\zeta<1`$ se pasa y oscila, con $`\zeta>1`$ llega lento, y $`\zeta=1`$ es lo más rápido sin pasarse.

**Su límite.** Un PID necesita un error para actuar. En una trayectoria que se mueve, eso significa **ir siempre atrás**. Si el lazo tarda $`T_r`$ en responder, el error es aproximadamente $`e\approx T_r\,\dot q_r`$. En el Delta, ese retraso de unos 50 ms explica casi el 90 % del error de cada eje en los contornos.

---

## 3.4 Prealimentación: corregir antes del error

**La idea.** Un portero no espera a que el balón entre para lanzarse. Si ya se conoce la trayectoria, se puede calcular el par que va a hacer falta y mandarlo **a tiempo**. El PD queda solo para lo que el cálculo no acertó.

**La matemática.**

```math
\tau=\underbrace{M(q_r)\ddot q_r+C(q_r,\dot q_r)\dot q_r+g(q_r)+F(\dot q_r)}_{\text{se calcula antes de empezar}}+\underbrace{J_0(\omega_n^2e+2\zeta\omega_n\dot e)}_{\text{corrige lo que falte}}
```

Todo el modelo se evalúa en la trayectoria **deseada**, que no tiene ruido y se conoce de antemano. Por eso no introduce vibración y casi no cuesta cómputo.

**Resultado.** Fue la recomendada en las cinco rutinas del Delta y en 14 de las 48 de los otros seis robots. Cuando no ganó, su error quedó en general alrededor de un 20 % por encima de la mejor, salvo en el brazo de seis ejes, donde fue casi el doble.

---

## 3.5 Par calculado: borrar la física

**La idea.** Si conozco todas las fuerzas del robot, puedo pedirle a los motores que las cancelen. Lo que queda se comporta como una masa simple, y controlar una masa simple es fácil.

**La matemática.** Se elige

```math
\tau=M(q)\big(\ddot q_r+2\zeta\omega_n\dot e+\omega_n^2e\big)+C\dot q+g+F
```

Al sustituir en la ecuación del robot, todo se cancela y queda un **error lineal, igual en todos los ejes**:

```math
\ddot e+2\zeta\omega_n\dot e+\omega_n^2e=0
```

Es la *linealización por realimentación*. Si el modelo tiene errores $`\Delta M,\Delta h`$, el lado derecho deja de ser cero: el error depende de qué tan bueno sea el modelo, y se divide por $`\omega_n^2`$.

**Diferencia con la prealimentación.** Usa la postura **medida**. Eso ayuda si el robot se aparta mucho o si su inercia cambia (brazo 6R), y estorba si la medida es ruidosa (Delta).

---

## 3.6 Modos deslizantes: aguantar lo que no se conoce

**La idea.** Se dibuja una recta en el plano del error y se obliga al sistema a caer en ella, empujando fuerte desde cualquiera de los dos lados. Una vez en la recta, se desliza hasta cero aunque alguien lo esté empujando.

![Primero alcanza la recta, después desliza](../img/aprende/smc2d.gif)

En la animación hay una perturbación que empuja todo el tiempo, y aun así las tres trayectorias llegan.

**La matemática.** La superficie es $`s=\dot e+\lambda e`$. Sobre ella, $`\dot e=-\lambda e`$ y el error cae solo. Para llegar se usa $`V=\tfrac12s^2`$ y un término que siempre empuje hacia $`s=0`$:

```math
\tau=M\big(\ddot q_r+\lambda\dot e+K_Ds+K\,\mathrm{sat}(s/\varphi)\big)+C\dot q+g+F
```

Si la perturbación $`d`$ está acotada, $`|d|\leq D`$, basta con $`K>D`$ para que $`\dot V=s\dot s\leq-(K-D)|s|<0`$. El resultado es que se llega a la superficie **sin saber cuánto vale** $`d`$, solo su cota.

**El precio.** Con un $`\mathrm{sgn}(s)`$ puro el motor conmutaría sin parar (*chattering*). La saturación con capa $`\varphi`$ lo suaviza, a cambio de un error pequeño.

**Resultado.** Fue la ley con **menor error en las 48 rutinas** de los seis robots industriales y la recomendada en 33. Es lo esperable en este estudio, porque los robots simulados tienen 10 % más de masa y 30 % más de fricción de lo que cree el controlador.

---

## 3.7 Vibraciones: cuando el robot se dobla

**La idea.** Un brazo largo y liviano es una caña de pescar: al frenar, la punta sigue moviéndose. El truco es frenar **en dos tiempos**, para que la segunda vibración cancele la primera.

![Un eslabón flexible con y sin input shaping](../img/aprende/viga2d.gif)

**La matemática.** Un eslabón flexible ya no tiene un número finito de coordenadas: su forma $`w(x,t)`$ es una función. Obedece una **ecuación en derivadas parciales**, la de Euler-Bernoulli:

```math
EI\,\frac{\partial^4w}{\partial x^4}+\rho A\,\frac{\partial^2w}{\partial t^2}=-\rho A\,x\,\ddot\theta(t),\qquad w(0,t)=w'(0,t)=0,\quad w''(L,t)=w'''(L,t)=0
```

![La solución es una superficie en espacio y tiempo](../img/aprende/viga3d.gif)

Al separar variables, $`w=\sum_k\phi_k(x)\,\eta_k(t)`$, y cada **modo** $`\phi_k`$ resulta ser un oscilador independiente con frecuencia $`\omega_k=\beta_k^2\sqrt{EI/\rho A}`$, donde $`\cos\beta L\cosh\beta L=-1`$. Una ecuación en derivadas parciales se vuelve unas pocas ecuaciones ordinarias.

**Input shaping.** Si se reparte la orden en dos impulsos separados medio periodo, con amplitudes $`1/(1+K)`$ y $`K/(1+K)`$, donde $`K=e^{-\pi\zeta/\sqrt{1-\zeta^2}}`$, la vibración del primer modo se anula. En la simulación, la oscilación de la punta después de frenar baja de 146 a 0,06 mm por cada metro de brazo, a cambio de terminar 0,3 s más tarde.

> En la aplicación los eslabones son rígidos. Este tema es teoría de apoyo: es el paso siguiente si se quisiera ir más rápido con brazos más livianos.

---

## 3.8 Del papel al motor: muestreo, retardo y cascada

**La idea.** El control perfecto en el papel puede vibrar en la máquina. No por las ecuaciones, sino por el camino que recorre la orden: el computador mide cada cierto tiempo, la orden tarda en llegar y el motor tarda en obedecer.

**La matemática.** Un retardo $`T_d`$ resta fase, $`-\omega T_d`$, y con ella estabilidad. Una regla práctica es que el ancho de banda no pase de $`\omega_c\lesssim\frac{0{,}5}{T_d}`$ a $`\frac{1}{T_d}`$. Y como la velocidad se deriva de un encoder que da escalones de tamaño $`\delta`$, su ruido es del orden de $`\delta/T_s`$: medir más rápido **empeora** la derivada.

**Lo que pasó en el Delta real.** Par calculado, modos deslizantes y MPC vibraban. La explicación propuesta es que el par se mandaba por corriente a un servo lento, con velocidad ruidosa. La **cascada** usa el lazo de posición del servo, que es rápido, como si fuera un resorte de rigidez $`K_s`$ conocida:

```math
q_{cmd}=q+\frac{\tau+B_e\,\dot q_r}{K_s}
```

Para obtener un par $`\tau`$ se le pide al servo un desplazamiento $`\tau/K_s`$. En simulación la vibración baja entre 59 % y 67 %. **Falta comprobarlo en el robot.**

**En el código.** [`delta_core/control/`](../../delta_core/control) y [`delta_core/motor.py`](../../delta_core/motor.py). La velocidad se estima con un observador $`\alpha`$-$`\beta`$, que es un filtro de Kalman en régimen permanente ([bloque 4](4-incertidumbre.md#42-kalman-la-mejor-mezcla-de-modelo-y-medida)).

---

## 3.9 Las cinco leyes lado a lado

| Ley | Usa el modelo | Dónde lo evalúa | Aguanta un modelo malo | Cómputo | Conviene cuando |
|---|:---:|---|:---:|:---:|---|
| PID | No | – | Sí, con más error | Mínimo | No hay modelo o el movimiento es lento |
| Prealimentación | Sí | Trayectoria deseada | Regular | Muy bajo | La rutina se conoce de antemano |
| Par calculado | Sí | Postura medida | Poco | Medio | La inercia cambia mucho y se mide bien |
| Modos deslizantes | Sí | Postura medida | **Mucho** | Medio | Hay carga o fricción desconocida |
| MPC | Sí | Futuro predicho | Regular | Alto | Los límites de los motores estorban |

![Error de cada ley respecto a la recomendada](../img/error_relativo.png)

---

[← Bloque 2](2-dinamica.md) · [Índice](README.md) · [Bloque 4: incertidumbre →](4-incertidumbre.md)
