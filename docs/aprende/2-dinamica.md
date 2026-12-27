# Bloque 2. Dinámica: por qué se mueve el robot

[← Bloque 1](1-geometria.md) · [Índice](README.md) · [Bloque 3: estabilidad y control →](3-estabilidad-y-control.md)

**Pilar:** dinámica del cuerpo rígido. **Rama:** mecánica analítica y geometría riemanniana.

**Contenido:** [2.1 Lagrange](#21-lagrange-la-energía-escribe-las-ecuaciones) · [2.2 Las cinco fuerzas](#22-las-cinco-fuerzas-que-siente-un-motor) · [2.3 Hamilton](#23-hamilton-el-movimiento-como-paisaje) · [2.4 Riemann](#24-riemann-la-inercia-como-geometría) · [2.5 Fricción](#25-fricción-la-fuerza-que-no-perdona) · [2.6 Motores](#26-motores-y-reductores) · [2.7 Cadenas cerradas](#27-robots-con-cadenas-cerradas)

---

## 2.1 Lagrange: la energía escribe las ecuaciones

**La idea.** Un columpio cambia altura por velocidad y velocidad por altura. Si solo se sabe cuánta energía tiene un sistema en cada posición, ya se puede deducir cómo se va a mover, sin dibujar ni una flecha de fuerza.

![Doble péndulo: la energía cambia de forma pero no de cantidad](../img/aprende/lagrange2d.gif)

**La matemática.** Con $`\mathcal T`$ la energía cinética y $`V`$ la potencial, se define $`\mathcal L=\mathcal T-V`$. De todos los caminos posibles entre dos instantes, el real hace estacionaria la **acción** $`\int\mathcal L\,dt`$. El cálculo de variaciones convierte esa frase en ecuaciones:

```math
\frac{d}{dt}\frac{\partial\mathcal L}{\partial\dot q_i}-\frac{\partial\mathcal L}{\partial q_i}=\tau_i
```

En un robot la energía cinética siempre es $`\mathcal T=\tfrac12\dot q^TM(q)\dot q`$. Al derivar aparece la **ecuación del robot**, la más importante de esta sección:

```math
\boxed{\;M(q)\,\ddot q+C(q,\dot q)\,\dot q+g(q)+F(\dot q)=\tau\;}
```

con los términos de Coriolis dados por los **símbolos de Christoffel** de la inercia:

```math
C_{ij}=\sum_k\frac12\left(\frac{\partial M_{ij}}{\partial q_k}+\frac{\partial M_{ik}}{\partial q_j}-\frac{\partial M_{jk}}{\partial q_i}\right)\dot q_k
```

**Ejemplo completo: el brazo de dos barras** de masa 1 kg y longitud 1 m, con $`I_0=\tfrac1{12}`$:

```math
M=\begin{bmatrix}2I_0+\tfrac32+\cos q_2&I_0+\tfrac14+\tfrac12\cos q_2\\I_0+\tfrac14+\tfrac12\cos q_2&I_0+\tfrac14\end{bmatrix},\qquad C\dot q=\tfrac12\sin q_2\begin{bmatrix}-2\dot q_1\dot q_2-\dot q_2^2\\\dot q_1^2\end{bmatrix}
```

```math
g=9{,}81\begin{bmatrix}\tfrac32\cos q_1+\tfrac12\cos(q_1+q_2)\\\tfrac12\cos(q_1+q_2)\end{bmatrix}
```

La animación usa estas ecuaciones sin motores. La suma de energías varió menos de 2 millonésimas de julio en 5 segundos: la ecuación y el integrador están bien.

**Dos propiedades que usa todo el control.** $`M`$ es simétrica y definida positiva (no hay movimiento sin energía), y $`\dot M-2C`$ es antisimétrica (las fuerzas de Coriolis nunca crean ni gastan energía).

**En el código.** Los robots industriales no usan esta deducción a mano. [`industrial/robot.py`](../../delta_core/industrial/robot.py) recorre la cadena eslabón por eslabón (**Newton-Euler**) para hallar aceleraciones y fuerzas, y las proyecta en los motores con el jacobiano de cada eslabón: $`M=\sum_i m_iJ_{v_i}^TJ_{v_i}+J_{\omega_i}^TI_iJ_{\omega_i}`$. Es la misma física, organizada para que un computador la calcule en cualquier robot. Se comparó con el simulador MuJoCo en 200 posturas por robot y coincide.

**Ejercicio.** Con el brazo estirado en horizontal ($`q_1=q_2=0`$) y quieto, ¿qué par debe hacer cada motor?
<details><summary>Respuesta</summary>

$`g=9{,}81\,(1{,}5+0{,}5,\;0{,}5)=(19{,}6;\;4{,}9)`$ N·m. El hombro carga cuatro veces más que el codo.

</details>

---

## 2.2 Las cinco fuerzas que siente un motor

**La idea.** El par de un motor es una suma de cinco cosas distintas. Saber cuál manda dice qué control conviene.

| Término | Qué es | Cuándo manda |
|---|---|---|
| **Inercia propia** $`M_{ii}\ddot q_i`$ | Lo que cuesta acelerar su propio eslabón | Movimientos rápidos, como el pick & place |
| **Acople** $`M_{ij}\ddot q_j`$ | El empujón que recibe cuando acelera otro eje | Brazos con giros en el mismo plano |
| **Coriolis y centrífuga** $`C\dot q`$ | Lo que jala al girar mientras otro eje se mueve | Velocidades altas y brazos largos |
| **Gravedad** $`g(q)`$ | Sostener el peso | Casi siempre, salvo en ejes verticales |
| **Fricción** $`F(\dot q)`$ | Lo que se pierde en el reductor | Movimientos lentos y con cambios de sentido |

![De qué está hecho el par de cada robot](../img/composicion_par.png)

**Cómo leerlo.** La gravedad es el mayor componente en los seis robots industriales, y en el Delta empata con la fricción. El PID, que no la conoce, siempre fue la peor ley. En cambio, Coriolis es pequeño a las velocidades del estudio, y eso ayuda a que una ley simple como la prealimentación rinda casi igual que una compleja en todos los robots menos el de seis ejes.

**En el código.** `descriptors()` en [`industrial/recommend.py`](../../delta_core/industrial/recommend.py) calcula esta composición para cada rutina, y con ella el robot explica su recomendación.

---

## 2.3 Hamilton: el movimiento como paisaje

**La idea.** Imagine un paisaje cuya altura es la energía. Sin fricción, un sistema se mueve por ese paisaje **siempre a la misma altura**, como quien camina por una curva de nivel.

![Trayectorias sobre la superficie de energía del péndulo](../img/aprende/hamilton3d.gif)

Las curvas cerradas son balanceos y la roja es el péndulo dando vueltas completas. La frontera entre las dos se llama *separatriz*.

**La matemática.** En vez de velocidad se usa el **momento** $`p=M(q)\dot q`$. La energía total $`H(q,p)=\tfrac12p^TM^{-1}p+V(q)`$ genera el movimiento:

```math
\dot q=\frac{\partial H}{\partial p},\qquad\dot p=-\frac{\partial H}{\partial q}+\tau\quad\Rightarrow\quad\dot H=\dot q^T\tau
```

La última igualdad es muy útil: **la energía solo entra por los motores**. Un sistema así se llama *pasivo*, y conectar sistemas pasivos nunca los vuelve inestables. En esa propiedad se apoya el control seguro junto a personas.

![Con y sin fricción](../img/aprende/fase2d.gif)

Con fricción, $`\dot H=-\dot q^TF(\dot q)<0`$ y la curva cae en espiral hacia el reposo. Esa observación es la semilla del [método de Lyapunov](3-estabilidad-y-control.md#32-lyapunov-demostrar-que-llega).

**Ejercicio.** Un péndulo con $`H=\tfrac12p^2+1-\cos q`$ está quieto abajo. ¿Qué momento necesita para dar la vuelta completa?
<details><summary>Respuesta</summary>

Arriba $`H=2`$, así que $`\tfrac12p^2>2`$ y $`p>2`$.

</details>

---

## 2.4 Riemann: la inercia como geometría

**La idea.** En una montaña, el camino más corto entre dos puntos no es una recta en el mapa. Un robot vive en un terreno parecido: mover el hombro con el brazo estirado «cuesta más» que con el brazo recogido. La inercia define las distancias de ese terreno.

![Una partícula libre sigue la curvatura de la superficie](../img/aprende/geodesica3d.gif)

Nadie empuja de lado a las partículas de la animación: van «derecho» por una superficie curva. A esas líneas se les llama **geodésicas**.

**La matemática.** La energía cinética mide longitudes en el espacio de los ejes: $`ds^2=dq^TM(q)\,dq`$. Eso es una **métrica riemanniana**. Un robot sin gravedad, fricción ni motores cumple

```math
\ddot q^i+\sum_{jk}\Gamma^i_{jk}(q)\,\dot q^j\dot q^k=0
```

que es exactamente la ecuación de las geodésicas, con $`\Gamma`$ los símbolos de Christoffel que ya aparecieron en $`C`$. Visto así, **las fuerzas de Coriolis y centrífugas no son fuerzas**: son la curvatura del espacio de configuración vista en coordenadas.

![Geodésica frente a línea recta en los ejes](../img/aprende/geodesica2d.gif)

Las dos trayectorias unen las mismas posturas en 1 segundo. La recta en los ejes gasta en promedio 3,19 J de energía cinética; la geodésica, 2,63 J, un 17 % menos, y mantiene la energía constante sin que los motores actúen por el camino. La geodésica aprovecha que recoger el brazo reduce la inercia, como un patinador que gira.

**Para qué sirve.** Para planear movimientos que gasten menos, para comparar posturas con una distancia que tenga sentido físico y para diseñar controles que no dependan de las coordenadas elegidas.

**Ejercicio.** En el robot cartesiano $`M`$ es constante. ¿Cómo son sus geodésicas?
<details><summary>Respuesta</summary>

Líneas rectas a velocidad constante: $`\Gamma=0`$ y no hay Coriolis. Su espacio de configuración es plano.

</details>

---

## 2.5 Fricción: la fuerza que no perdona

**La idea.** Para mover un mueble pesado cuesta más arrancarlo que seguir empujándolo. En un robot lento pasa lo mismo: el motor empuja, no se mueve, empuja más, y de pronto salta.

![Adherencia y deslizamiento](../img/aprende/friccion2d.gif)

**La matemática.** El modelo de Stribeck reúne los tres efectos:

```math
F(\dot q)=\Big[F_c+(F_s-F_c)\,e^{-(\dot q/v_s)^2}\Big]\mathrm{sgn}(\dot q)+B\dot q
```

$`F_s`$ es la fricción al arrancar, $`F_c`$ la de Coulomb al deslizar y $`B`$ la viscosa. Como $`\mathrm{sgn}`$ salta en cero, el par da un escalón cada vez que un eje **cambia de sentido**. Esos escalones se ven en las gráficas de par de [todas las páginas de robots](../robots/README.md).

**En el código.** Los robots usan Coulomb y viscosa, con el salto suavizado. El robot simulado tiene **30 % más de fricción** que la que cree el controlador, porque en la práctica la fricción es lo que peor se conoce: cambia con la temperatura, la carga y el desgaste.

---

## 2.6 Motores y reductores

**La idea.** Un motor eléctrico gira rápido y con poca fuerza. El reductor cambia velocidad por fuerza, como los piñones de una bicicleta.

**La matemática.** Con reducción $`N`$, eficiencia $`\eta`$ e inercia del rotor $`I_r`$:

```math
\tau=\eta Nk_ti,\qquad\dot q=\frac{\omega_m}{N},\qquad V=Ri+k_eN\dot q\;\Rightarrow\;\tau_{\max}(\dot q)=\frac{\eta Nk_t}{R}\big(V-k_eN\dot q\big)
```

El par disponible **baja en línea recta con la velocidad**. Además, el eje ve la inercia del rotor multiplicada por $`N^2`$. Con reducciones grandes esa inercia constante domina, los ejes se desacoplan y un PID por eje funciona razonablemente. Con motores casi directos pasa lo contrario y hace falta el modelo.

**En el código.** El motor MX-64 del Delta, con su lazo de posición, su retardo y su encoder, está en [`delta_core/motor.py`](../../delta_core/motor.py).

---

## 2.7 Robots con cadenas cerradas

**La idea.** El Delta y el paletizador tienen lazos: hay más de un camino de barras entre la base y la mano. Los eslabones se condicionan entre sí.

**La matemática.** Si las articulaciones cumplen $`\Phi(q_s)=0`$, las barras se hacen fuerzas internas $`\lambda`$ que no gastan energía:

```math
M_s\ddot q_s+h_s=\tau_s+\Phi_q^T\lambda,\qquad\Phi_q\ddot q_s=-\dot\Phi_q\dot q_s
```

- En el **paletizador**, las restricciones son lineales: $`q_s=Aq`$. Sustituyendo, $`M=A^TM_sA`$ y $`h=A^Th_s`$. Las fuerzas internas desaparecen de las cuentas.
- En el **Delta**, se expresa la aceleración de la plataforma con el jacobiano: $`\tau=I_b\ddot q+J^Tm_p(\ddot p-g_0)+\dots`$ Es el principio de los trabajos virtuales: un kilo en la plataforma le pesa a cada motor lo que diga $`J^T`$.

**Ejercicio.** ¿Por qué se construyen Deltas con los motores en la base?
<details><summary>Respuesta</summary>

Porque así la masa de los motores no entra en $`M`$. Solo se aceleran las barras y la plataforma, y con el mismo par se logran aceleraciones muy superiores.

</details>

---

[← Bloque 1](1-geometria.md) · [Índice](README.md) · [Bloque 3: estabilidad y control →](3-estabilidad-y-control.md)
