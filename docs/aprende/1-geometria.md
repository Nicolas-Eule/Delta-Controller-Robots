# Bloque 1. Geometría: dónde está el robot

[← Índice](README.md) · Bloque 1 · [Bloque 2: dinámica →](2-dinamica.md)

**Pilar:** geometría de la pose. **Rama:** álgebra lineal, geometría diferencial y grupos de Lie.

**Contenido:** [1.1 Giros](#11-girar-en-el-plano-y-en-el-espacio) · [1.2 Cuaterniones](#12-cuaterniones-pasar-de-una-orientación-a-otra) · [1.3 SE(3) y tornillos](#13-mover-y-girar-a-la-vez-se3-y-tornillos) · [1.4 Directa](#14-cinemática-directa) · [1.5 Inversa](#15-cinemática-inversa) · [1.6 Jacobiano](#16-el-jacobiano)

---

## 1.1 Girar en el plano y en el espacio

**La idea.** Pegue dos flechas a una pieza, una hacia su derecha y otra hacia arriba. Para saber cómo está girada basta con decir hacia dónde apuntan las dos. Una **matriz de rotación** es exactamente eso: cada columna es una de las flechas.

![Un marco gira y su matriz guarda los ejes](../img/aprende/so2.gif)

**La matemática.** En el plano,

```math
R(\theta)=\begin{bmatrix}\cos\theta&-\sin\theta\\\sin\theta&\cos\theta\end{bmatrix},\qquad p_{\text{mundo}}=R\,p_{\text{pieza}}
```

Las flechas miden 1 y son perpendiculares, lo que en matrices se escribe $`R^TR=I`$ con $`\det R=1`$. En tres dimensiones, el conjunto de todas las matrices 3 × 3 con esas propiedades se llama **SO(3)**. Es un *grupo*: girar y volver a girar es otro giro, y todo giro se puede deshacer con $`R^{-1}=R^T`$. También es una superficie curva y suave de dimensión 3, y a los grupos que son superficies suaves se les llama **grupos de Lie**. Una consecuencia práctica es que **no se pueden sumar ni promediar rotaciones** como si fueran números.

**Un eje y un ángulo.** Euler demostró que toda orientación se alcanza con **un solo giro** alrededor de algún eje $`\omega`$.

![Toda rotación es un giro alrededor de un eje](../img/aprende/so3.gif)

Si $`[\omega]`$ es la matriz que hace el producto cruz, $`[\omega]v=\omega\times v`$, un punto que gira cumple $`\dot p=[\omega]p`$. La solución de esa ecuación diferencial es una exponencial, y como $`[\omega]^3=-[\omega]`$, la serie se cierra en la **fórmula de Rodrigues**:

```math
R=e^{[\omega]\theta}=I+\sin\theta\,[\omega]+(1-\cos\theta)\,[\omega]^2
```

Las matrices antisimétricas $`[\omega]`$ forman el **álgebra de Lie** so(3): son las velocidades de giro posibles. La exponencial convierte una velocidad en un giro, y el logaritmo hace lo contrario:

```math
\theta=\arccos\frac{\mathrm{tr}R-1}{2},\qquad [\omega]=\frac{R-R^T}{2\sin\theta}
```

**En el código.** [`industrial/kinematics.py`](../../delta_core/industrial/kinematics.py) mide el error de orientación con productos cruz de los ejes, que es la versión para ángulos pequeños de ese logaritmo.

**Ejercicio.** Gire 90° sobre $`z`$ y luego 90° sobre $`x`$. ¿Da lo mismo al revés?
<details><summary>Respuesta</summary>

No. $`R_xR_z\neq R_zR_x`$. Pruebe con un libro sobre la mesa: termina en dos posiciones distintas. Los giros en 3D **no conmutan**, y por eso el orden de los ejes de un robot importa.

</details>

---

## 1.2 Cuaterniones: pasar de una orientación a otra

**La idea.** Para ir de Bogotá a Tokio, un avión no sigue una recta en el mapa plano: sigue el camino más corto sobre la esfera. Con las orientaciones pasa igual. Los ángulos de Euler son el mapa plano; los **cuaterniones** son la esfera.

![Slerp frente a la interpolación de ángulos de Euler](../img/aprende/cuaternion3d.gif)

En la animación las dos flechas salen y llegan igual, pero interpolar los ángulos de Euler obliga a la pieza a girar 325° cuando bastaban 66°.

**La matemática.** Un cuaternión unitario guarda el eje y la mitad del ángulo en cuatro números:

```math
\mathbf q=\big(\cos\tfrac\theta2,\;\omega\sin\tfrac\theta2\big),\qquad \|\mathbf q\|=1
```

Viven en la esfera unitaria de cuatro dimensiones. Componer giros es multiplicar cuaterniones, y girar un vector es $`v'=\mathbf q\,v\,\mathbf q^{*}`$. Como $`\mathbf q`$ y $`-\mathbf q`$ son el mismo giro, antes de interpolar se elige el signo que haga $`\mathbf q_0\cdot\mathbf q_1\geq0`$. El camino más corto, a velocidad constante, es **slerp**:

```math
\mathbf q(s)=\frac{\sin((1-s)\Omega)}{\sin\Omega}\,\mathbf q_0+\frac{\sin(s\Omega)}{\sin\Omega}\,\mathbf q_1,\qquad \cos\Omega=\mathbf q_0\cdot\mathbf q_1
```

**Por qué no usar siempre ángulos de Euler.** Con tres ángulos hay orientaciones donde dos de los ejes se alinean y se pierde un grado de libertad (*bloqueo de cardán*). No es un defecto de una convención particular: no existe forma de cubrir SO(3) con tres números sin que falle en algún punto.

| Forma | Números | Ventaja | Cuidado |
|---|---:|---|---|
| Matriz | 9 | Se lee y se aplica directamente | Hay que mantenerla ortogonal |
| Cuaternión | 4 | Interpola bien y no tiene singularidades | $`\mathbf q`$ y $`-\mathbf q`$ son iguales |
| Eje-ángulo | 3 | Mínima, sirve para velocidades | Salta en 180° |
| Euler | 3 | Fácil de comunicar a una persona | Bloqueo de cardán |

**Ejercicio.** ¿Qué cuaternión representa un giro de 90° sobre $`z`$?
<details><summary>Respuesta</summary>

$`(\cos45°,0,0,\sin45°)=(0{,}707,\;0,\;0,\;0{,}707)`$.

</details>

---

## 1.3 Mover y girar a la vez: SE(3) y tornillos

**La idea.** Empuje una caja por el piso, girándola y corriéndola a la vez. Siempre existe un punto fijo alrededor del cual, simplemente, **giró**.

![Todo movimiento plano es un giro alrededor de un centro](../img/aprende/giro_instantaneo.gif)

En el espacio el equivalente es un **tornillo**: un giro y un avance sobre el mismo eje. Este es el teorema de Chasles.

![Todo movimiento rígido es un tornillo](../img/aprende/tornillo.gif)

**La matemática.** Giro y posición se juntan en una matriz 4 × 4. El conjunto de todas ellas es el grupo **SE(3)**:

```math
T=\begin{bmatrix}R&p\\0&1\end{bmatrix},\qquad T_{ac}=T_{ab}\,T_{bc},\qquad T^{-1}=\begin{bmatrix}R^T&-R^Tp\\0&1\end{bmatrix}
```

Una velocidad rígida es un **twist** $`\mathcal V=(\omega,v)`$ de seis números. Un tornillo $`\mathcal S`$ con eje $`\omega`$ que pasa por $`r`$ y paso $`h`$ tiene $`v=-\omega\times r+h\,\omega`$, y mover el cuerpo un ángulo $`\theta`$ es otra vez una exponencial:

```math
e^{[\mathcal S]\theta}=\begin{bmatrix}e^{[\omega]\theta}&G(\theta)\,v\\0&1\end{bmatrix},\qquad G(\theta)=I\theta+(1-\cos\theta)[\omega]+(\theta-\sin\theta)[\omega]^2
```

- Con $`h=0`$ es una **articulación que gira**.
- Sin giro, con $`\mathcal S=(0,v)`$, es una **articulación que avanza**.

Con un solo objeto matemático se describen todos los ejes de los siete robots.

**Fuerzas.** El par y la fuerza también se juntan en un vector de seis números, la **llave** (*wrench*) $`\mathcal F=(m,f)`$. La potencia es $`\mathcal V\cdot\mathcal F`$ y no depende del marco en que se mida. De ahí sale la relación $`\tau=J^T\mathcal F`$ que se usa en el [bloque 5](5-optimizacion.md#56-tocar-contacto-e-impedancia).

**Ejercicio.** ¿Cuál es el tornillo del eje 2 del robot SCARA, vertical y ubicado en $`r=(325,0,0)`$ mm cuando $`q_1=0`$?
<details><summary>Respuesta</summary>

$`\omega=(0,0,1)`$, $`h=0`$ y $`v=-\omega\times r=(0,-325,0)`$. El signo negativo indica que el punto del origen, si estuviera pegado al segundo eslabón, bajaría en $`y`$ al girar.

</details>

---

## 1.4 Cinemática directa

**La idea.** Si conozco cuánto giró cada articulación, puedo recorrer el robot desde la base, pieza por pieza, y saber dónde quedó la mano.

![Cinemática directa del brazo de seis ejes](../img/anim/antropomorfico_6r_directa.gif)

**La matemática.** Hay dos formas equivalentes de escribirla:

```math
T(q)=\prod_{i=1}^{n}\underbrace{T_{\text{fija},i}\;T_{\text{eje},i}(q_i)}_{\text{un eslabón}}\,T_{tcp}\qquad\text{o}\qquad T(q)=e^{[\mathcal S_1]q_1}e^{[\mathcal S_2]q_2}\cdots e^{[\mathcal S_n]q_n}\,T(0)
```

La primera es la de la cadena de eslabones, que con una elección particular de marcos es la conocida convención de Denavit-Hartenberg. La segunda es el **producto de exponenciales**: basta con anotar el tornillo de cada eje en la postura cero, sin definir marcos intermedios.

En un robot **paralelo**, como el Delta, no hay un solo camino de la base a la mano, sino tres que deben terminar en el mismo punto. La directa es entonces un sistema de ecuaciones: [tres esferas que se cortan](../robots/delta.md#1-cinemática-directa).

![Cinemática directa del Delta](../img/anim/delta_directa.gif)

**En el código.** [`industrial/robot.py`](../../delta_core/industrial/robot.py) para los robots en serie y [`kinematics/analytic.py`](../../delta_core/kinematics/analytic.py) para el Delta.

**Ejercicio.** Un brazo plano de dos barras de 1 m tiene $`q_1=30°`$ y $`q_2=60°`$. ¿Dónde está la mano?
<details><summary>Respuesta</summary>

$`x=\cos30°+\cos90°=0{,}866`$ m; $`y=\sin30°+\sin90°=1{,}5`$ m.

</details>

---

## 1.5 Cinemática inversa

**La idea.** Es la pregunta de todos los días: *quiero* la mano aquí, ¿qué ángulos pongo? Puede haber varias respuestas, como tocarse la nariz con el codo arriba o abajo, o ninguna si el punto está lejos.

**Método 1: analítico.** Se resuelven las ecuaciones a mano, una sola vez y para siempre. Es exacto, tarda microsegundos y entrega **todas** las soluciones. Existe si la geometría ayuda; por ejemplo, si tres ejes consecutivos se cruzan en un punto.

![Las ramas de la cinemática inversa del 6R](../img/anim/antropomorfico_6r_inversa.gif)

**Método 2: numérico.** Se parte de una postura cualquiera y se corrige hasta llegar. Sirve para cualquier robot, pero depende de dónde se empiece.

![Newton amortiguado sobre un brazo de dos barras](../img/aprende/newton_ik.gif)

**La matemática.** El error es $`r=p_d-f(q)`$. Cerca de la postura actual, $`f(q+\Delta q)\approx f(q)+J\Delta q`$. Resolver esa ecuación lineal en cada paso es el método de **Newton-Raphson**. Cerca de una singularidad $`J`$ casi no tiene inversa y el paso se dispara, así que se castiga su tamaño (**mínimos cuadrados amortiguados**, o Levenberg-Marquardt):

```math
\Delta q=\arg\min\|r-J\Delta q\|^2+\lambda^2\|\Delta q\|^2=J^T(JJ^T+\lambda^2I)^{-1}r
```

Con $`\lambda\to0`$ es Newton: el número de cifras correctas se duplica en cada paso, como se ve en la gráfica. Con $`\lambda`$ grande es descenso por gradiente: lento pero seguro.

**Qué mostró el estudio.**

![Fiabilidad y tiempo de la cinemática inversa](../img/fiabilidad_cinematica.png)

Arrancando cerca, los dos métodos encuentran la solución siempre. Arrancando lejos, el numérico falla en dos de cada tres posturas del brazo de seis ejes. En el Delta hay un riesgo adicional: puede converger a la solución espejo sin avisar. Por eso la aplicación recomienda la analítica cuando existe, y deja la numérica para robots que no la tengan.

**Ejercicio.** El brazo de dos barras de 1 m debe llegar a $`(1,1)`$. ¿Cuánto vale $`q_2`$?
<details><summary>Respuesta</summary>

$`\cos q_2=\frac{1+1-1-1}{2}=0`$, así que $`q_2=\pm90°`$: codo abajo o codo arriba.

</details>

---

## 1.6 El jacobiano

**La idea.** Si giro un poco el hombro, la mano se mueve mucho; si giro la muñeca, se mueve poco. El **jacobiano** es la tabla que dice cuánto y hacia dónde mueve la mano cada articulación, en la postura actual.

![Un círculo de velocidades de los ejes se vuelve una elipse](../img/aprende/jacobiano2d.gif)

Todas las formas de mover los ejes con el mismo «esfuerzo» forman un círculo. El jacobiano lo estira en una **elipse** de velocidades de la mano. Con el brazo estirado, la elipse se aplasta y desaparece una dirección: el brazo no puede alargarse más. Eso es una **singularidad**.

**La matemática.** Es la matriz de derivadas parciales $`J=\partial f/\partial q`$, de modo que $`\dot p=J(q)\,\dot q`$. Para el brazo de dos barras:

```math
J=\begin{bmatrix}-L_1s_1-L_2s_{12}&-L_2s_{12}\\L_1c_1+L_2c_{12}&L_2c_{12}\end{bmatrix},\qquad \det J=L_1L_2\sin q_2
```

La **descomposición en valores singulares** $`J=U\Sigma V^T`$ da los ejes de la elipse: $`U`$ dice hacia dónde apuntan y $`\sigma_1\geq\sigma_2\geq\dots`$ cuánto miden. De ahí salen dos medidas:

- **Manipulabilidad** (Yoshikawa): $`w=\sqrt{\det(JJ^T)}=\prod\sigma_i`$. Es cero en una singularidad.
- **Número de condición**: $`\kappa=\sigma_1/\sigma_n`$. Vale 1 si todas las direcciones son igual de fáciles.

**Tres usos en este proyecto.**

1. *Velocidad:* $`\dot q=J^{-1}\dot p`$ dice qué velocidad necesitan los motores.
2. *Fuerza:* $`\tau=J^Tf`$ dice qué par hace falta para empujar con una fuerza $`f`$. Sale de igualar potencias: $`\tau^T\dot q=f^T\dot p=f^TJ\dot q`$.
3. *Error:* $`\Sigma_p=J\,\Sigma_q\,J^T`$ dice cuánto se equivoca la mano por el ruido de los encoders ([bloque 4](4-incertidumbre.md#44-cómo-llega-el-error-de-los-ejes-a-la-herramienta)).

**En cada robot.** El jacobiano de los siete está en su página, con animación: [Delta](../robots/delta.md#3-jacobiano) · [6R](../robots/antropomorfico_6r.md#3-jacobiano) · [SCARA](../robots/scara.md#3-jacobiano) · [paletizador](../robots/paletizador.md#3-jacobiano) · [cartesiano](../robots/cartesiano.md#3-jacobiano) · [cilíndrico](../robots/cilindrico.md#3-jacobiano) · [polar](../robots/polar.md#3-jacobiano).

![Jacobiano del robot SCARA](../img/anim/scara_jacobiano.gif)

**Ejercicio.** Con $`L_1=L_2=1`$ y $`q_2=90°`$, ¿cuánto vale $`|\det J|`$? ¿Y con $`q_2=5°`$?
<details><summary>Respuesta</summary>

1 en el primer caso, el máximo posible, y 0,087 en el segundo: la elipse tiene once veces menos área.

</details>

---

[← Índice](README.md) · [Bloque 2: dinámica →](2-dinamica.md)
