# Bloque 5. Optimización y control óptimo

[← Bloque 4](4-incertidumbre.md) · [Índice](README.md) · [Bloque 6: la celda →](6-celda.md)

**Pilar:** control óptimo. **Rama:** optimización matemática y teoría de control óptimo.

**Contenido:** [5.1 Bajar por un paisaje](#51-bajar-por-un-paisaje-gradiente-y-newton) · [5.2 Límites](#52-optimizar-con-límites) · [5.3 Tiempo mínimo](#53-llegar-lo-antes-posible) · [5.4 Bellman](#54-bellman-el-costo-de-lo-que-falta) · [5.5 MPC](#55-mpc-planear-actuar-y-volver-a-planear) · [5.6 Contacto](#56-tocar-contacto-e-impedancia)

---

## 5.1 Bajar por un paisaje: gradiente y Newton

**La idea.** Está en una montaña con niebla y quiere llegar al fondo del valle. Una estrategia es dar pasos cuesta abajo. Otra, más lista, es sentir también **cómo se curva** el terreno y saltar directo a donde parece estar el fondo.

![Gradiente y Newton sobre la misma superficie](../img/aprende/descenso3d.gif)

En el ejemplo, Newton llega en 9 pasos con un costo residual menor que 10⁻¹³. El gradiente, después de 60, todavía va por 3·10⁻³: en un valle estrecho avanza muy poco en cada paso.

**La matemática.** Se busca $`\min_xf(x)`$. En el mínimo, $`\nabla f=0`$ y la matriz de segundas derivadas $`H`$ es definida positiva.

```math
\text{Gradiente: }x\leftarrow x-\alpha\nabla f(x)\qquad\qquad\text{Newton: }x\leftarrow x-H^{-1}\nabla f(x)
```

El gradiente converge a un ritmo que depende del condicionamiento $`\kappa(H)`$. Newton no depende de él y duplica las cifras correctas en cada paso, pero necesita $`H`$ y puede alejarse si arranca lejos, por eso se acota el paso.

**Si la función es convexa**, no hay valles falsos y todo mínimo local es el global. Reconocer que un problema es convexo es la mitad de su solución.

---

## 5.2 Optimizar con límites

**La idea.** Quiere ir lo más rápido posible, pero hay un límite de velocidad. La solución casi siempre queda **pegada al límite**. La pregunta interesante es: ¿cuánto ganaría si el límite subiera un poco?

![El óptimo queda en el borde de la región permitida](../img/aprende/qp2d.gif)

El círculo gris es lo que se quisiera pedir a los motores y el azul lo que se puede. No basta con recortar cada par por separado: el mejor punto permitido depende de cómo se acoplan los ejes.

**La matemática.** Un **programa cuadrático** (QP) es

```math
\min_u\tfrac12u^THu+g^Tu\qquad\text{sujeto a}\qquad Au\leq b
```

Las condiciones de **Karush-Kuhn-Tucker** (KKT) caracterizan la solución:

```math
Hu+g+A^T\mu=0,\qquad\mu\geq0,\qquad Au\leq b,\qquad\mu_i(Au-b)_i=0
```

$`\mu_i`$ es el **precio** del límite $`i`$: cuánto mejoraría el resultado si se aflojara. Cuando la aplicación dice «el eje 2 está al 92 % de su par», está señalando el límite que pronto tendrá precio.

**Ejercicio.** Minimice $`(u-3)^2`$ con $`u\leq2`$. ¿Cuánto vale el precio del límite?
<details><summary>Respuesta</summary>

$`u=2`$. De $`2(u-3)+\mu=0`$ sale $`\mu=2`$: por cada unidad que suba el límite, el costo baja unas 2 unidades.

</details>

---

## 5.3 Llegar lo antes posible

**La idea.** Para llegar primero al semáforo: acelerar a fondo y frenar a fondo. Nada intermedio. El problema es que el café se derrama.

![Tiempo mínimo y con límite de tirón](../img/aprende/tiempo_minimo2d.gif)

**La matemática.** El **principio del máximo de Pontryagin** dice que el control óptimo minimiza en cada instante el hamiltoniano $`\mathcal H=\ell(x,u)+\lambda^Tf(x,u)`$, donde $`\lambda`$ obedece su propia ecuación, $`\dot\lambda=-\partial\mathcal H/\partial x`$. Para mover una masa en tiempo mínimo con $`|u|\leq u_{\max}`$:

```math
u^*(t)=-u_{\max}\,\mathrm{sgn}\,\lambda_2(t),\qquad\lambda_2(t)\text{ lineal}\;\Rightarrow\;\text{un solo cambio de signo}
```

Eso es acelerar y frenar a fondo (*bang-bang*). Ese salto instantáneo de aceleración hace vibrar la máquina, así que se limita el **tirón** $`\dddot q`$. En el ejemplo cuesta 13 % más de tiempo.

**Sobre una ruta fija.** Un robot tiene límites de par, no de aceleración. Si la ruta es $`q(s)`$, todos los términos de la ecuación del robot se escriben con un solo número, $`s`$:

```math
\tau=a(s)\,\ddot s+b(s)\,\dot s^2+c(s)\qquad(\text{sin fricción viscosa})
```

Los límites de los motores se vuelven límites en el plano $`(s,\dot s)`$, y encontrar el ciclo más corto es recorrer ese plano lo más alto posible.

**En el código.** Las rutinas usan perfiles suaves y la aplicación busca el factor $`k`$ que escala el tiempo, $`\dot q\to k\dot q`$, $`\ddot q\to k^2\ddot q`$, hasta que un motor o la tolerancia digan basta: `max_speed` en [`industrial/simulate.py`](../../delta_core/industrial/simulate.py).

---

## 5.4 Bellman: el costo de lo que falta

**La idea.** Si el mejor camino de Bogotá a Cartagena pasa por Medellín, entonces el tramo de Medellín a Cartagena también es el mejor posible. Con esa observación se puede dibujar un mapa que diga, desde cada lugar, **cuánto falta**. Teniendo el mapa, decidir es fácil: ir hacia donde baje más.

![La función de valor y tres trayectorias óptimas](../img/aprende/valor3d.gif)

**La matemática.** Sea $`V(x)`$ el menor costo desde $`x`$. El principio de optimalidad da la **ecuación de Hamilton-Jacobi-Bellman**, una ecuación en derivadas parciales:

```math
0=\min_u\Big[\ell(x,u)+\nabla V(x)^Tf(x,u)\Big]
```

Si el sistema es lineal, $`\dot x=Ax+Bu`$, y el costo cuadrático, $`\ell=x^TQx+u^TRu`$, la solución es $`V=x^TPx`$ con $`P`$ dada por la **ecuación de Riccati**:

```math
A^TP+PA-PBR^{-1}B^TP+Q=0,\qquad u^*=-R^{-1}B^TP\,x
```

Es el **LQR**: el control óptimo resulta ser una realimentación lineal, como un PD, pero con las ganancias elegidas por lo que cuesta equivocarse y lo que cuesta esforzarse.

**Un puente con Lyapunov.** A lo largo de la trayectoria óptima $`\dot V=-\ell<0`$. La función de valor **es** una función de Lyapunov: lo óptimo, además, es estable.

**Su límite.** Para un robot de seis ejes el mapa tendría 12 dimensiones, imposible de guardar. Bellman lo llamó «la maldición de la dimensión». MPC es la salida práctica.

---

## 5.5 MPC: planear, actuar y volver a planear

**La idea.** Al manejar se mira unos segundos adelante, se decide, se avanza un poco y se vuelve a mirar. Nadie planea el viaje entero con el volante. El control predictivo hace eso cientos de veces por segundo.

![Plan de horizonte móvil](../img/aprende/mpc2d.gif)

Note que el recorrido empieza a cambiar **antes** de que cambie el objetivo: el controlador lo vio venir.

**La matemática.** En cada ciclo se resuelve

```math
\min_{u_0\dots u_{N-1}}\sum_{j=1}^{N}\|x_j-x_j^{ref}\|_Q^2+\sum_{j=0}^{N-1}\|u_j\|_R^2\qquad\text{s.a.}\quad x_{j+1}=Ax_j+Bu_j,\quad|u_j|\leq u_{\max}
```

y se aplica solo $`u_0`$. Es un QP como el de la [sección 5.2](#52-optimizar-con-límites). Si el horizonte es suficientemente largo, o se agrega el costo de lo que falta $`x_N^TPx_N`$ de Bellman, el lazo es estable.

En tres dimensiones y con obstáculos el problema ya no es convexo, pero la receta es la misma:

![MPC rodea un obstáculo en 3D](../img/aprende/mpc3d.gif)

**En el código.** `MPC` en [`industrial/control.py`](../../delta_core/industrial/control.py): horizonte de 10 pasos, límites de par y gradiente proyectado, que alcanza porque el QP es pequeño.

**Resultado.** En este estudio MPC **no** fue la recomendada en ninguna rutina. Su ventaja es manejar límites, y con motores holgados los límites casi no actúan. Donde podría ganar es con motores al borde o con obstáculos, que la aplicación todavía no incluye.

---

## 5.6 Tocar: contacto e impedancia

**La idea.** Para limpiar una ventana no se piensa «mi mano debe estar a 72,3 cm»: se deja la mano blanda y se empuja suave. Un robot rígido que calcule mal por un milímetro golpea; uno que ceda, se apoya.

![Un robot rígido y uno con impedancia tocan una pared](../img/aprende/contacto2d.gif)

La misma orden, 20 mm dentro de la pared: el controlador rígido llega a 58 N y el de impedancia, a 12 N de pico y 7 N estables.

**La matemática.** En vez de imponer una posición se impone una **relación** entre movimiento y fuerza, como si la mano fuera una masa con resorte y amortiguador:

```math
M_d\,\ddot{\tilde x}+B_d\,\dot{\tilde x}+K_d\,\tilde x=f_{ext},\qquad\tilde x=x-x_d,\qquad\tau=J^T\!f+\dots
```

En reposo, la fuerza es la de dos resortes en serie: $`f=\frac{K_dK_e}{K_d+K_e}\,\delta`$. Escoger $`K_d`$ es escoger cuánta fuerza se tolera por cada milímetro de error.

**¿Resbala?** Una pieza agarrada no se cae mientras la fuerza de contacto esté dentro del **cono de fricción**:

![Cono de fricción](../img/aprende/cono3d.gif)

```math
\|f_t\|\leq\mu f_n,\qquad f_n\geq0,\qquad f_n\,\phi(q)=0
```

La última condición, llamada de complementariedad, dice que o hay distancia o hay fuerza, nunca las dos. Es la misma estructura que las condiciones KKT, y por eso el contacto se resuelve con herramientas de optimización. El cono es convexo: planear agarres seguros es un problema con solución eficiente.

> La aplicación no simula contacto. Este tema muestra hacia dónde seguiría el proyecto.

**Ejercicio.** Una ventosa con $`\mu=0{,}5`$ mueve una caja de 1 kg con aceleración horizontal de 8 m/s². Si solo la sujeta la succión desde arriba, ¿qué fuerza mínima necesita?
<details><summary>Respuesta</summary>

La fuerza tangencial es 8 N, así que la normal debe ser al menos 16 N. La succión también sostiene el peso: $`F\geq16+9{,}8=25{,}8`$ N.

</details>

---

[← Bloque 4](4-incertidumbre.md) · [Índice](README.md) · [Bloque 6: la celda →](6-celda.md)
