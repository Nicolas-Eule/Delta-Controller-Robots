# Bloque 4. Incertidumbre: decidir con sensores que se equivocan

[← Bloque 3](3-estabilidad-y-control.md) · [Índice](README.md) · [Bloque 5: optimización →](5-optimizacion.md)

**Pilar:** percepción. **Rama:** teoría de la probabilidad y procesos estocásticos.

**Contenido:** [4.1 Bayes](#41-bayes-cambiar-de-opinión-con-medida) · [4.2 Kalman](#42-kalman-la-mejor-mezcla-de-modelo-y-medida) · [4.3 Partículas](#43-partículas-mil-hipótesis-a-la-vez) · [4.4 Propagación](#44-cómo-llega-el-error-de-los-ejes-a-la-herramienta) · [4.5 Identificar](#45-identificar-aprender-las-masas-del-propio-robot) · [4.6 Visión](#46-visión-del-píxel-al-milímetro)

---

## 4.1 Bayes: cambiar de opinión con medida

**La idea.** Usted cree que dejó las llaves en la cocina, pero no está seguro. Alguien dice que las vio cerca de la sala, aunque no miró bien. La mejor conclusión queda **entre las dos**, más cerca de quien esté más seguro, y es **más firme que cualquiera por separado**.

![Una creencia por una medida da una creencia más estrecha](../img/aprende/bayes3d.gif)

**La matemática.** Con $`x`$ lo que se quiere saber y $`z`$ lo que se midió:

```math
\underbrace{p(x\mid z)}_{\text{lo que concluyo}}\;\propto\;\underbrace{p(z\mid x)}_{\text{lo que mide el sensor}}\;\underbrace{p(x)}_{\text{lo que creía}}
```

Si las dos son gaussianas, $`\mathcal N(\mu_1,\Sigma_1)`$ y $`\mathcal N(\mu_2,\Sigma_2)`$, el resultado también lo es:

```math
\Sigma^{-1}=\Sigma_1^{-1}+\Sigma_2^{-1},\qquad\mu=\Sigma\big(\Sigma_1^{-1}\mu_1+\Sigma_2^{-1}\mu_2\big)
```

Las **precisiones** (inversas de las covarianzas) se suman: toda medida, por mala que sea, agrega información.

**Ejercicio.** Un sensor dice 100 mm con desviación 2 mm y otro dice 103 mm con desviación 1 mm. ¿Cuál es la mejor estimación?
<details><summary>Respuesta</summary>

Pesos $`1/4`$ y $`1`$: $`\frac{0{,}25\cdot100+1\cdot103}{1{,}25}=102{,}4`$ mm, con desviación $`1/\sqrt{1{,}25}=0{,}89`$ mm, mejor que cualquiera de los dos.

</details>

---

## 4.2 Kalman: la mejor mezcla de modelo y medida

**La idea.** Un piloto en la niebla combina dos cosas: a dónde *debería* estar según su velocidad y lo que dice un radar que falla un poco. El filtro de Kalman hace esa mezcla de forma óptima, muchas veces por segundo.

![Seguimiento de una pieza con una cámara ruidosa](../img/aprende/kalman2d.gif)

En la animación, el error medio de las medidas es 0,23 m y el del filtro 0,13 m, casi la mitad, con el mismo sensor.

**La matemática.** Para $`x_{k+1}=Ax_k+Bu_k+w_k`$ y $`z_k=Hx_k+v_k`$, con ruidos $`w\sim\mathcal N(0,Q)`$ y $`v\sim\mathcal N(0,R)`$:

```math
\begin{aligned}\text{Predecir:}\quad&\hat x^-=A\hat x+Bu,&&P^-=APA^T+Q\\\text{Corregir:}\quad&K=P^-H^T(HP^-H^T+R)^{-1}\\&\hat x=\hat x^-+K(z-H\hat x^-),&&P=(I-KH)P^-\end{aligned}
```

$`K`$ es la **ganancia**: cuánto creerle a la medida. Con un sensor malo ($`R`$ grande) es casi cero; con un modelo malo ($`Q`$ grande) se acerca a 1. Es la regla de Bayes aplicada en cada instante, y entre todos los filtros lineales es el de menor error cuadrático.

**En el código.** El observador $`\alpha`$-$`\beta`$ que estima la velocidad de cada eje es este mismo filtro con la ganancia ya convergida: dos multiplicaciones por ciclo. Está en [`delta_core/control/`](../../delta_core/control).

**Si el sistema no es lineal**, se linealiza en cada paso con el jacobiano (*filtro de Kalman extendido*), o se pasa a partículas.

---

## 4.3 Partículas: mil hipótesis a la vez

**La idea.** Si no tiene idea de dónde está, suponga que está en mil lugares a la vez. Con cada medida, elimine las hipótesis que no la explican y multiplique las que sí. Al final, todas se juntan en el lugar correcto.

![Localización con tres balizas](../img/aprende/particulas2d.gif)

Con la primera baliza queda un anillo, porque solo se sabe la distancia. Con la segunda quedan dos manchas y con la tercera, una.

**La matemática.** La creencia se representa con muestras $`x^{(i)}`$ y pesos $`w^{(i)}`$:

```math
x_k^{(i)}\sim p(x_k\mid x_{k-1}^{(i)},u_k),\qquad w_k^{(i)}\propto p(z_k\mid x_k^{(i)}),\qquad\text{y se vuelve a muestrear según }w
```

No exige gaussianas ni linealidad, y admite varias hipótesis a la vez. El precio es que el número de partículas crece muy rápido con la dimensión.

---

## 4.4 Cómo llega el error de los ejes a la herramienta

**La idea.** Un error de medio grado en el hombro casi no se nota con el brazo encogido, y es de varios milímetros con el brazo estirado. El jacobiano dice cuánto.

![Nube de posiciones y elipsoide predicho](../img/aprende/incertidumbre3d.gif)

**La matemática.** Si el error de los ejes tiene covarianza $`\Sigma_q`$, en primer orden

```math
\Sigma_p=J\,\Sigma_q\,J^T
```

En la animación se compara esa predicción (elipsoide) con 350 ensayos al azar (puntos). Coinciden dentro de un 10 %, aunque el ruido está muy exagerado para que se vea.

**Para qué sirve.** Para saber en qué zona del espacio de trabajo conviene poner una tarea de precisión, y para saber si un error de 0,3 mm es del control o simplemente del encoder.

**Ejercicio.** Un encoder de 4096 pasos por vuelta en un brazo de 600 mm: ¿cuál es el menor movimiento de la mano que puede medir?
<details><summary>Respuesta</summary>

$`\frac{2\pi}{4096}\cdot600=0{,}92`$ mm. Con ese encoder no tiene sentido pedir una tolerancia de 0,1 mm.

</details>

---

## 4.5 Identificar: aprender las masas del propio robot

**La idea.** Para saber cuánto pesa una caja sin balanza, se la sacude y se siente cuánta fuerza hace falta. Un robot puede hacer lo mismo consigo mismo.

**La matemática.** La ecuación del robot es complicada en $`q`$, pero **lineal en los parámetros** físicos $`\theta`$ (masas, inercias, fricciones):

```math
M\ddot q+C\dot q+g+F=Y(q,\dot q,\ddot q)\,\theta=\tau
```

Se mueve el robot por una rutina de excitación, se apilan muchas mediciones y se resuelve por mínimos cuadrados:

```math
\hat\theta=(Y^TY)^{-1}Y^T\tau,\qquad\mathrm{cov}(\hat\theta)=\sigma^2(Y^TY)^{-1}
```

La segunda fórmula dice qué tan confiable es cada parámetro y sirve para diseñar la rutina: una buena excitación hace $`Y^TY`$ bien condicionada.

**En el código.** [`delta_core/identification.py`](../../delta_core/identification.py) estima la rigidez $`K_s`$ del servo y los parámetros del Delta. **Es el siguiente paso con el robot real**: el estudio mostró que un $`K_s`$ equivocado en 40 % aumenta más el error que cambiar entre leyes basadas en modelo.

---

## 4.6 Visión: del píxel al milímetro

**La idea.** Una cámara aplana el mundo. Si se sabe que todas las piezas están sobre la misma mesa, se puede deshacer el aplanamiento con cuatro puntos conocidos.

**La matemática.** Una cámara proyecta $`\lambda\,(u,v,1)^T=K[R\,|\,t]\,(X,Y,Z,1)^T`$. Para puntos en un plano queda una **homografía** $`H`$ de 3 × 3 entre la imagen y la mesa:

```math
\lambda\begin{bmatrix}X\\Y\\1\end{bmatrix}=H\begin{bmatrix}u\\v\\1\end{bmatrix}
```

$`H`$ tiene 8 incógnitas y cada punto da 2 ecuaciones: con 4 puntos se calcula, y con más se reduce el ruido por mínimos cuadrados.

**En el código.** [`delta_core/vision.py`](../../delta_core/vision.py) hace la calibración y la detección por color para el Delta.

---

[← Bloque 3](3-estabilidad-y-control.md) · [Índice](README.md) · [Bloque 5: optimización →](5-optimizacion.md)
