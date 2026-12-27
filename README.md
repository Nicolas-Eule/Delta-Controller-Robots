<p align="center"><img src="assets/Delta_Icono.svg" alt="Letra D, marca de Delta Controller Robots" height="140"></p>

<h1 align="center">Delta Controller Robots</h1>

<p align="center"><b>Siete robots distintos que analizan una tarea y recomiendan, cada uno, la mejor forma de moverse.</b></p>

<p align="center"><a href="#resumen">Artículo</a> · <a href="#2-la-celda-donde-cada-robot-recomienda-su-método">La celda que decide</a> · <a href="docs/robots/README.md">Los siete robots</a> · <a href="#parte-2-manual-de-uso">Manual</a> · <a href="#parte-3-aprenda-robótica-con-este-proyecto">Aprender robótica</a></p>

![Los siete robots trabajando en la misma celda](docs/img/aprende/celda3d.gif)

> [!IMPORTANT]
> ## Uso académico. Para uso industrial, contacte al autor
>
> - **Permitido:** estudiar, enseñar, investigar, modificar y compartir esta aplicación con fines académicos y los demás fines **no comerciales** que define la licencia [PolyForm Noncommercial 1.0.0](LICENSE.md).
> - **No permitido sin un acuerdo previo por escrito:** usarla o mejorarla para una empresa, una línea de producción o un producto comercial.
> - **Contacto para uso o mejora industrial:** [jngarzona@unal.edu.co](mailto:jngarzona@unal.edu.co)
>
> Este proyecto es también un aporte: está publicado para que otras personas se basen en él, mejoren la forma en que se mueven los robots y lleven ese comportamiento a otros mecanismos. Si lo hace, cite el proyecto ([CITATION.cff](CITATION.cff)) y conserve la licencia y la autoría.

> [!TIP]
> **¿Quiere aprender robótica desde cero?** Este repositorio también es un curso ilustrado, escrito para cualquier persona, con 33 animaciones en 2D y 3D y un laboratorio interactivo. Hay un resumen [al final de esta página](#parte-3-aprenda-robótica-con-este-proyecto) y la versión completa está en la [**sección formativa**](docs/aprende/README.md).

## Contenido

- **Parte 1. Artículo:** [resumen](#resumen) · [1. introducción](#1-introducción) · [2. la celda](#2-la-celda-donde-cada-robot-recomienda-su-método) · [3. métodos](#3-métodos) · [4. mejor método por rutina](#4-el-mejor-método-para-cada-robot-y-cada-rutina) · [5. los siete robots](#5-los-siete-robots) · [6. análisis de servomecanismos](#6-análisis-de-servomecanismos-movimiento-y-par-de-cada-eje) · [7. el Delta a fondo](#7-el-robot-delta-a-fondo) · [8. velocidad](#8-qué-tan-rápido-se-puede-ir) · [9. qué se descubrió](#9-qué-se-descubrió) · [10. uso industrial](#10-qué-aporta-a-la-industria) · [11. qué está validado](#11-qué-está-validado-y-qué-no) · [12. reproducir](#12-cómo-reproducir-los-resultados) · [13. referencias](#13-referencias)
- **Parte 2. Manual:** [instalar](#a-instalar) · [primera rutina](#b-primera-rutina-con-el-delta-5-minutos) · [otras dimensiones](#c-cambiar-las-dimensiones-del-delta) · [robots industriales](#d-otros-robots-industriales) · [robot real](#e-conectar-un-delta-real) · [exportar](#f-exportar-resultados) · [seguridad](#g-seguridad) · [problemas](#h-problemas-frecuentes)
- **Parte 3. Aprenda robótica:** [tres pilares](#los-tres-pilares) · [cinco ramas de la matemática](#las-cinco-ramas-de-la-matemática) · [laboratorio interactivo](#laboratorio-interactivo)
- [Estructura del código](#estructura-del-código) · [Cómo contribuir](#cómo-contribuir) · [Licencia y contacto](#licencia-autoría-y-contacto)

---

# Parte 1. Artículo

## Resumen

**Imagine que les pide a siete robots muy distintos que dibujen el mismo círculo, sin desviarse más de un tercio de milímetro. Tres responden «yo puedo», y cada uno explica cómo lo haría. Los otros cuatro responden «yo no», y dicen por qué. Nadie los programó para ese círculo: cada robot lo ensayó primero en su imaginación.**

Eso es lo que hace este proyecto. Cada robot lleva dentro un modelo físico de sí mismo. Cuando recibe una tarea, la simula con todas las formas de moverse que conoce, mide cuánto se equivocaría con cada una y **recomienda la mejor**, con sus razones. Al juntar varios robots se obtiene una celda de fabricación flexible y abierta, que se reorganiza cuando cambia el producto.

Para comprobarlo se simularon **siete tipos de robot en 53 combinaciones de robot y rutina**, con cinco leyes de control y todos sus métodos de cinemática. Tres resultados resumen el trabajo:

- **El control más común es el que más se equivoca.** El PID, que solo corrige *después* del error, tuvo entre 7 y 13 veces más error que el método recomendado.
- **No hay un método que gane siempre.** En el Delta ganó la prealimentación; en el brazo de seis ejes, los controles que recalculan su propia inercia; en el SCARA hubo empate. Depende de cómo está hecho el robot.
- **La geometría exacta le ganó al tanteo.** Resolver la posición con una fórmula acertó siempre. Buscarla por aproximaciones desde un mal punto de partida encontró la respuesta solo el 36 % de las veces en el brazo de seis ejes.

El proyecto nació con un robot Delta real. Los resultados de este artículo son de **simulación** y todavía no se han confirmado en máquinas reales; la [sección 11](#11-qué-está-validado-y-qué-no) dice exactamente qué está probado y qué no.

**Abstract.** *Ask seven different robots to draw the same circle within a third of a millimetre: three say "I can" and explain how, four say "I can't" and explain why. In this project every robot carries a physical model of itself, simulates the task with every kinematic and control method it knows, and recommends the best one. Across 53 robot–task pairs in simulation, plain PID had 7–13 times the peak error of the recommended method, and the best controller depended on the mechanism. The result is an open, flexible cell in which heterogeneous robots bid for work. Academic and non-commercial use only; contact the author for industrial use.*

**Palabras clave:** celda flexible, arquitectura abierta, recomendación automática, robot Delta, robots industriales, cinemática, jacobiano, control basado en modelo, servomecanismos.

## 1. Introducción

En una fábrica, elegir cómo se mueve un robot suele hacerse por ensayo y error sobre la máquina. Si cambia la pieza o el recorrido, hay que empezar de nuevo. Y si en la misma celda hay robots de tipos distintos, cada uno necesita su propio especialista.

Este trabajo hace tres preguntas:

1. ¿Qué cinemática y qué control conviene para **esta** rutina en **este** robot?
2. ¿**Por qué** ganó ese método, visto en el movimiento y el par de cada eje?
3. ¿Puede cada robot responder eso **por sí mismo**, para que una celda con robots distintos decida quién hace el trabajo?

### Por qué se llama «Delta»

La idea empezó con un robot Delta real, y ese origen se conserva en el nombre y en la letra **D** de la marca. Hoy hace más que eso: acepta las **dimensiones de cualquier robot Delta** e incluye **otros seis robots industriales**, que también se pueden escalar o crear nuevos.

![Vista del robot Delta en la aplicación](docs/img/app_delta.png)

## 2. La celda donde cada robot recomienda su método

**Este es el corazón del proyecto.** En una celda tradicional alguien decide qué robot hace cada tarea. Aquí la pregunta se hace al revés: se anuncia la tarea y cada robot contesta *si puede, cómo lo haría y qué tan bien le quedaría*. Es como pedir cotizaciones.

![Mensajes entre el coordinador y los robots](docs/img/aprende/celda2d.gif)

```mermaid
flowchart TB
    T["Tarea: rutina, carga y tolerancia"] --> C["Coordinador"]
    C -- anuncia --> M(("MQTT"))
    M --> A1["Delta"]
    M --> A2["Antropomórfico 6R"]
    M --> A3["SCARA"]
    M --> A4["Paletizador, cartesiano, cilíndrico, polar..."]
    subgraph Dentro de cada robot
      direction LR
      P["Cinemática: ¿llego?"] --> Q["Dinámica: ¿me alcanza el par?"] --> S["Gemelo digital: ensaya cada método"] --> O["Oferta: método, error y razones"]
    end
    A3 -.-> P
    O -- ofertas --> C
    C --> G["Asigna por precisión, tiempo o energía"]
```

**Un ejemplo ejecutado.** La tarea es un círculo de 40 mm de radio en 2,5 s, con 0,1 kg y un error máximo de 0,3 mm. Así respondieron:

| Robot | ¿Puede? | Método que se recomienda a sí mismo | Error máximo [mm] |
|---|:---:|---|---:|
| Paletizador | **Sí** | Inversa analítica + modos deslizantes | **0,22** |
| SCARA | **Sí** | Inversa analítica + modos deslizantes | **0,23** |
| Cartesiano | **Sí** | Inversa analítica + modos deslizantes | **0,27** |
| Cilíndrico | No | Inversa analítica + modos deslizantes | 0,31 |
| Polar | No | Inversa analítica + modos deslizantes | 0,38 |
| Antropomórfico 6R | No | Inversa analítica + modos deslizantes | 0,41 |
| Delta | No | Inversa analítica + prealimentación | 1,28 |

Si importa la precisión, la celda le da el trabajo al paletizador. Si importa el tiempo, al SCARA, que es el que podría hacerlo más rápido. Con una tolerancia de 2 mm, **los siete** pueden. El archivo completo, con las razones de cada robot, está en [`celda_ofertas.json`](docs/resultados/celda_ofertas.json).

**Por qué es una arquitectura abierta**

- **La orden no menciona marcas:** dice qué hacer, no cómo.
- **Un robot es un archivo de texto.** Se describen sus ejes, masas y límites, y ya puede ofertar. No hay que programar.
- **Los métodos son intercambiables.** Una ley nueva entra en la comparación al registrarla, y todos los robots la consideran.
- **El protocolo es estándar.** Cualquier programa que hable MQTT puede pedir ofertas.

**Qué gana la industria con esto.** Cuando cambia el producto, cambia la orden, no el programa de cada robot. Si un robot se detiene, los demás ya saben si pueden reemplazarlo. Y cada decisión queda con su explicación, así que una persona la puede revisar. El detalle, los mensajes y los comandos están en el [bloque 6](docs/aprende/6-celda.md).

> [!NOTE]
> Hoy la celda funciona en simulación: calcula, oferta y asigna. No mueve robots industriales reales ni revisa choques entre robots que compartan espacio.

## 3. Métodos

### 3.1 Tres preguntas de geometría

| | Pregunta | Para qué se usa |
|---|---|---|
| **Cinemática directa** | Si los ejes están así, ¿dónde queda la herramienta? | Medir el error |
| **Cinemática inversa** | Si quiero llegar allá, ¿cómo pongo los ejes? | Convertir la trayectoria en órdenes |
| **Jacobiano** | Si muevo un poco cada eje, ¿hacia dónde y qué tan rápido va la herramienta? | Velocidades, fuerzas y singularidades |

La inversa se puede resolver de dos formas. La **analítica** despeja una fórmula propia de cada robot. La **numérica** parte de una postura y se acerca paso a paso con el jacobiano. En el Delta se comparan además Newton-Raphson, Levenberg-Marquardt, una red RBF y un híbrido.

### 3.2 De la aceleración al par

El par de cada motor es la suma de cinco efectos: inercia propia, empuje de los otros ejes, Coriolis, gravedad y fricción.

```math
\tau=M(q)\,\ddot q+C(q,\dot q)\,\dot q+g(q)+B\,\dot q+\tau_c\,\mathrm{sgn}(\dot q)
```

Los seis robots industriales usan un mismo modelo, escrito para cualquier cadena de giros y avances; los paralelogramos entran con una matriz de transmisión. El Delta usa el modelo de Codourey.

### 3.3 Cinco leyes de control

Con $`e=q_r-q`$ como error:

| Ley | Ecuación | La idea | Punto débil |
|---|---|---|---|
| **PID** | $`\tau=K_pe+K_i\int e+K_d\dot e`$ | Corrige después de equivocarse | Llega tarde y tiene que aprender el peso |
| **Prealimentación** | $`\tau=\hat\tau(q_r,\dot q_r,\ddot q_r)+K_pe+K_d\dot e`$ | Calcula el par antes de moverse | Supone que el robot está donde debería |
| **Par calculado** | $`\tau=\hat M(q)(\ddot q_r+K_d\dot e+K_pe)+\hat h(q,\dot q)`$ | Cancela la física en la postura medida | Depende de un buen modelo |
| **Modos deslizantes** | $`\tau=\hat M(\ddot q_r+\Lambda\dot e)+\hat h+K\,\mathrm{sat}(s/\phi),\;s=\dot e+\Lambda e`$ | Añade un empuje que aguanta lo desconocido | Puede vibrar si se exagera |
| **MPC** | $`\min\sum\lVert e_k\rVert_Q^2+\lVert u_k\rVert_R^2`$ | Planea varios pasos y respeta límites | Más cómputo y más ajustes |

Las ecuaciones muestran la forma general; las [demostraciones y animaciones](docs/aprende/3-estabilidad-y-control.md) están en el bloque 3.

### 3.4 Una simulación que no hace trampa

Si el robot simulado fuera idéntico al modelo del controlador, todo saldría perfecto. Por eso el robot industrial simulado tiene **10 % más de masa, 30 % más de fricción**, un ciclo de retardo, lazo de corriente de 1 ms, encoder con resolución finita y límites de par y velocidad. En el Delta también cambian la inercia y la fricción, y se incluyen el modelo del motor MX-64 y su encoder.

### 3.5 Cómo se elige al ganador

Cada opción recibe un puntaje que combina error RMS, error máximo, energía, vibración y tiempo de cómputo. Las que no cumplen la tolerancia (3 mm en el Delta, 1 mm en los demás) pasan al final. Se reportan dos errores:

- **De seguimiento:** distancia a donde debería estar la herramienta *en ese instante*. Es el que se usa, salvo que se diga otra cosa.
- **De contorno:** distancia al punto más cercano de la trayectoria. Mide solo la *forma*.

### 3.6 Comprobación del modelo

La dinámica de los seis robots se comparó con el simulador independiente MuJoCo en 200 posturas al azar por robot. La diferencia relativa máxima fue 2·10⁻¹⁵, y 2·10⁻¹⁰ en el paletizador. Eso confirma las **ecuaciones**, no los datos de motores y fricción, que son estimados.

## 4. El mejor método para cada robot y cada rutina

![Mejor control y error máximo de cada robot y rutina](docs/img/mapa_metodos.png)

*Control recomendado y error máximo. Azul: prealimentación. Morado: modos deslizantes. Verde: par calculado.*

La **cinemática inversa analítica** fue la recomendada en los 53 casos. En control, el resultado depende del robot:

- **Delta:** prealimentación en las 5 rutinas.
- **Los otros seis, en 48 casos:** modos deslizantes en 33, prealimentación en 14 y par calculado en 1. Modos deslizantes tuvo el menor error máximo en los 48; cuando no ganó fue porque otra ley logró casi lo mismo con menos cómputo, energía o vibración.
- **Pick & place:** a la velocidad inicial solo el SCARA cumplió su tolerancia. En los demás hay que alargar el ciclo.

### 4.1 ¿Cuánto se pierde al no usar el recomendado?

![Error de cada ley comparado con la recomendada](docs/img/error_relativo.png)

*Uno significa «igual que la recomendada». La escala es logarítmica.*

La mayor diferencia no está entre las leyes modernas: está entre **usar un modelo del robot y no usarlo**. Las cuatro leyes con modelo quedaron entre 1 y 2 veces el error del ganador; el PID, entre 7 y 13 veces.

El brazo de seis ejes es la excepción interesante: ahí la prealimentación tuvo casi el doble de error (1,9 veces), porque su inercia cambia mucho con la postura.

### 4.2 Fórmula o tanteo en la cinemática inversa

![Fiabilidad de la cinemática analítica y numérica](docs/img/fiabilidad_cinematica.png)

En 300 posturas al azar por robot, la fórmula acertó siempre y tardó entre 25 y 183 µs. El método numérico también acertó siempre **si arrancaba cerca**, pero tardó entre 5 y 18 veces más. Arrancando lejos, en el brazo de seis ejes acertó el 36 %.

En el Delta hay un riesgo adicional: con la directa numérica y una semilla a 30 cm, cerca del 21 % terminó en la **solución espejo**, válida en el papel y físicamente imposible.

## 5. Los siete robots

![Los seis robots industriales incluidos](docs/img/robots.png)

Cada robot tiene su cinemática, su jacobiano y su razón para preferir un método. En las animaciones del jacobiano, cada flecha es la velocidad que aporta un motor, y el elipsoide es todo lo que la herramienta puede hacer: **si se aplasta, el robot está perdiendo movilidad**. Haga clic en una animación para verla en grande; también están a tamaño completo en la página de cada robot.

### 5.1 Delta

Tres motores fijos mueven una plataforma liviana con barras. Es una cadena cerrada: aquí **la inversa es fácil y la directa, difícil**.

![Delta haciendo todas las rutinas](docs/img/anim/delta_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de Delta](docs/img/anim/delta_directa.gif) | ![Cinemática inversa de Delta](docs/img/anim/delta_inversa.gif) | ![Jacobiano de Delta](docs/img/anim/delta_jacobiano.gif) |
| $`\|p-e_i(q_i)\|^2=L_2^2,\;i=1,2,3`$ | $`E_i\cos q_i+F_i\sin q_i+G_i=0`$ | $`J=A^{-1}B`$ |

La directa es el corte de tres esferas y tiene dos soluciones, la real y su espejo. La inversa es una ecuación de segundo grado por brazo. Es singular si brazo y antebrazo se alinean, o si las tres barras quedan en un plano.

**Qué ganó y por qué.** **Prealimentación, en las 5 rutinas.** El servo del Delta ya tiene un lazo de posición rápido, así que basta con decirle de antemano el par y la velocidad que va a necesitar. Con PID, entre el 81 % y el 90 % del error de los ejes al seguir contornos es un **retraso de unos 50 ms**. Las leyes que recalculan el modelo en cada ciclo no aportan más, porque la inercia de este robot cambia poco (15 % como máximo).

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/delta.md)**

### 5.2 Antropomórfico 6R

Seis giros, como un brazo humano con muñeca. El más versátil y el de matemática más rica: **ocho soluciones** para un mismo punto.

![Antropomórfico 6R haciendo todas las rutinas](docs/img/anim/antropomorfico_6r_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de Antropomórfico 6R](docs/img/anim/antropomorfico_6r_directa.gif) | ![Cinemática inversa de Antropomórfico 6R](docs/img/anim/antropomorfico_6r_inversa.gif) | ![Jacobiano de Antropomórfico 6R](docs/img/anim/antropomorfico_6r_jacobiano.gif) |
| $`p=p_w(q_1,q_2,q_3)+d_6R\hat x`$ | $`\cos c=\dfrac{x^2+z^2-L_2^2-L_3^2}{2L_2L_3}`$ | $`\lvert\det J\rvert=L_2L_3\lvert\sin c\rvert\lvert\rho\rvert\lvert\sin q_5\rvert`$ |

La inversa se parte en dos: tres ejes ubican la muñeca y tres la orientan. El determinante muestra sus tres singularidades: codo estirado, muñeca sobre el eje 1 y ejes 4 y 6 alineados.

**Qué ganó y por qué.** **Modos deslizantes en 7 rutinas y par calculado en soldadura.** Su inercia cambia hasta un 83 % con la postura. Las leyes que la recalculan en la postura *medida* tuvieron cerca de la mitad del error que la prealimentación. En soldadura, par calculado ganó por menor energía y vibración, aunque con un poco más de error (0,40 frente a 0,31 mm).

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/antropomorfico_6r.md)**

### 5.3 SCARA

Dos giros horizontales y un husillo vertical. Rígido hacia abajo y ágil en el plano: el rey del ensamble.

![SCARA haciendo todas las rutinas](docs/img/anim/scara_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de SCARA](docs/img/anim/scara_directa.gif) | ![Cinemática inversa de SCARA](docs/img/anim/scara_inversa.gif) | ![Jacobiano de SCARA](docs/img/anim/scara_jacobiano.gif) |
| $`x=L_1\cos q_1+L_2\cos(q_1+q_2)`$ | $`\cos q_2=\dfrac{x^2+y^2-L_1^2-L_2^2}{2L_1L_2}`$ | $`\det J_{xy}=L_1L_2\sin q_2`$ |

Es un triángulo de lados conocidos, con codo a la izquierda o a la derecha. Pierde movilidad con el brazo estirado o plegado.

**Qué ganó y por qué.** **Empate: prealimentación en 4 y modos deslizantes en 4.** Las diferencias son de centésimas o décimas de milímetro, así que decide el menor cómputo. Fue el único robot industrial que cumplió 1 mm en el pick & place a la velocidad inicial.

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/scara.md)**

### 5.4 Paletizador

Brazo grande con **paralelogramos** que mantienen la herramienta vertical sin un motor en la muñeca.

![Paletizador haciendo todas las rutinas](docs/img/anim/paletizador_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de Paletizador](docs/img/anim/paletizador_directa.gif) | ![Cinemática inversa de Paletizador](docs/img/anim/paletizador_inversa.gif) | ![Jacobiano de Paletizador](docs/img/anim/paletizador_jacobiano.gif) |
| $`r=a_1+L_2\sin q_2+L_3\cos q_3+e`$ | $`q_3=q_2+c-\pi/2`$ | $`\det=-L_2L_3\cos(q_2-q_3)`$ |

El paralelogramo transmite ángulos absolutos: cada columna del jacobiano depende de un solo motor. Es singular con brazo y antebrazo alineados.

**Qué ganó y por qué.** **Empate: 4 y 4,** con errores casi iguales. En el pick & place sus ejes 2 y 3 llegan al límite del motor: ningún control lo arregla, hay que ir más despacio.

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/paletizador.md)**

### 5.5 Cartesiano

Tres avances perpendiculares. El más fácil de entender: **cada eje es una coordenada**.

![Cartesiano haciendo todas las rutinas](docs/img/anim/cartesiano_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de Cartesiano](docs/img/anim/cartesiano_directa.gif) | ![Cinemática inversa de Cartesiano](docs/img/anim/cartesiano_inversa.gif) | ![Jacobiano de Cartesiano](docs/img/anim/cartesiano_jacobiano.gif) |
| $`p=(q_1,\,q_2,\,z_0+q_3)`$ | $`q=(x,\,y,\,z-z_0)`$ | $`J=I`$ |

No tiene acoples ni singularidades y se mueve igual en todo su espacio.

**Qué ganó y por qué.** **Modos deslizantes en 6, prealimentación en 2.** Con una geometría tan simple, el error que queda es lo que el modelo no sabe (fricción y masa de más), y para eso existe el término robusto.

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/cartesiano.md)**

### 5.6 Cilíndrico

Una columna que gira, sube y extiende el brazo. Trabaja en **coordenadas cilíndricas**.

![Cilíndrico haciendo todas las rutinas](docs/img/anim/cilindrico_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de Cilíndrico](docs/img/anim/cilindrico_directa.gif) | ![Cinemática inversa de Cilíndrico](docs/img/anim/cilindrico_inversa.gif) | ![Jacobiano de Cilíndrico](docs/img/anim/cilindrico_jacobiano.gif) |
| $`p=(r\cos q_1,\,r\sin q_1,\,z_0+q_2)`$ | $`q_3=\sqrt{x^2+y^2}-r_0`$ | $`\lvert\det J_{123}\rvert=r=r_0+q_3`$ |

Mientras más extendido, más mueve la herramienta un mismo giro, y más amplifica el error.

**Qué ganó y por qué.** **Modos deslizantes en 6, prealimentación en 2.** El acople es menor del 3 % del par, así que recalcular el modelo en cada ciclo no compensa: la ventaja viene de absorber la fricción desconocida.

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/cilindrico.md)**

### 5.7 Polar

Dos giros y un brazo telescópico. Trabaja en **coordenadas esféricas**, como un cañón que apunta.

![Polar haciendo todas las rutinas](docs/img/anim/polar_galeria.gif)

| Cinemática directa: de los ejes al punto | Cinemática inversa: del punto a los ejes | Jacobiano: de velocidad a velocidad |
|:---:|:---:|:---:|
| ![Cinemática directa de Polar](docs/img/anim/polar_directa.gif) | ![Cinemática inversa de Polar](docs/img/anim/polar_inversa.gif) | ![Jacobiano de Polar](docs/img/anim/polar_jacobiano.gif) |
| $`p=(\rho c_2c_1,\,\rho c_2s_1,\,z_c-\rho s_2)`$ | $`q_3=\sqrt{x^2+y^2+(z-z_c)^2}-\rho_0`$ | $`\lvert\det J\rvert=\rho^2\lvert\cos q_2\rvert`$ |

Sus tres columnas son siempre perpendiculares. Solo es singular con el brazo vertical.

**Qué ganó y por qué.** **Modos deslizantes en 6, prealimentación en 2.** Es el robot donde más pesa la gravedad (61 % del par), y cambia al extenderse. El PID tiene que aprenderla mientras el brazo cae: su peor error llegó a 14 mm.

**[Ver las ecuaciones completas y el análisis de cada rutina, eje por eje →](docs/robots/polar.md)**

## 6. Análisis de servomecanismos: movimiento y par de cada eje

Hay una figura como esta para cada una de las 53 combinaciones. Una fila por eje: a la izquierda el movimiento, en el centro el error, a la derecha el par.

![Movimiento, error y par de cada eje del brazo 6R en un círculo](docs/img/estudio/antropomorfico_6r_circulo.png)

**Cómo leerla.** Los escalones del par aparecen cuando el eje **cambia de sentido**: la fricción salta de signo en ese instante. El PID no sabe que eso va a pasar y su error da un pico; el control recomendado lo anticipa. Al inicio, el PID también paga por aprender el peso del brazo.

### 6.1 De qué está hecho el par

![Composición del par de cada robot](docs/img/composicion_par.png)

La **gravedad** es la mayor parte del par en los seis robots industriales, entre el 43 % y el 61 %. En el Delta casi empata con la fricción de los reductores, 37 % y 36 %. Coriolis pesó 3 % o menos en todos. Son promedios por robot: en rutinas más rápidas crece la parte de la inercia.

### 6.2 El eje que más trabaja

| Robot | Eje más exigido | Par pico | Par RMS | Error del eje: PID → recomendado | Lectura |
|---|---|---:|---:|---:|---|
| Delta | 1 y 3 | 40 % | 12 % | 4,24° → 0,11° | Sobra motor: limita la precisión |
| Antropomórfico 6R | 2, hombro | 79 % | 26 % | 0,31° → 0,06° | Sostiene todo el brazo |
| SCARA | Z | 49 % | 16 % | 1,74 → 0,16 mm | El husillo carga la pieza |
| Paletizador | 3, antebrazo | **100 %** | 37 % | 0,15° → 0,02° | Saturado: hay que ir más lento |
| Cartesiano | Z | 98 % | 33 % | 2,55 → 0,21 mm | Al límite |
| Cilíndrico | Z | 92 % | 31 % | 2,61 → 0,28 mm | Cerca del límite |
| Polar | 2, elevación | **100 %** | 41 % | 0,21° → 0,02° | Saturado: hay que ir más lento |

*Los pares son el peor caso, que en los siete fue el pick & place, como porcentaje del máximo del motor. El error es la mediana de los máximos en todas las rutinas del robot.*

En los seis industriales, el eje crítico es uno que se mueve contra la gravedad; en el Delta, a ese ritmo, manda la inercia. Un contrapeso, un freno o un motor mayor en **ese** eje rinde más que mejorar los otros.

### 6.3 Dos enfermedades distintas con el mismo PID

- **En el Delta el PID llega tarde.** El movimiento tiene la forma correcta, pero unos 50 ms después. Ese retraso explica la mayor parte del error de los ejes al seguir contornos.
- **En los otros seis casi no hay retraso.** El error aparece en los cambios: al empezar, porque aún no conoce el peso, y al invertir el sentido, por la fricción.

Las dos se corrigen igual: **dándole al control un modelo de lo que viene**.

## 7. El robot Delta a fondo

El Delta es el único de los siete con una máquina real detrás, así que se estudió con más detalle.

### 7.1 Seguir a tiempo y seguir la forma son cosas distintas

![Error de seguimiento y de contorno del Delta](docs/img/delta_seguimiento_contorno.png)

| Error máximo [mm] | Círculo: seguimiento | Círculo: contorno | Pick & place 0,8 s: seguimiento | Pick & place 0,8 s: contorno |
|---|---:|---:|---:|---:|
| PID | 16,6 | 2,8 | 38,7 | 4,6 |
| **PID + prealimentación** | **1,8** | **0,3** | **4,0** | **0,4** |
| Par calculado | 3,2 | 3,0 | 5,8 | 5,7 |
| Modos deslizantes | 1,9 | 1,9 | 5,6 | 5,5 |
| MPC | 3,0 | 3,0 | 6,7 | 6,6 |

El PID dibuja un círculo razonable, pero llega tarde: el retraso es de unos 45 ms (B_e/K_s). Par calculado, modos deslizantes y MPC corrigen el retraso, pero en este robot **no mejoran la forma de manera clara**: en el pick & place su contorno es peor que el del PID. Solo la prealimentación mejora las dos cosas.

### 7.2 Por qué vibraban las otras leyes en el robot real

En la primera versión, solo el PID siguió bien la trayectoria en el robot real; las demás leyes vibraban. La simulación apunta a la **forma de entregar el par** al motor. La corrección propuesta es una cascada que lo entrega a través del lazo de posición del propio servo, con $`K_s`$ como su rigidez y $`B_e`$ como su amortiguamiento equivalente:

```math
q_{cmd}=q+\frac{\tau+B_e\,\dot q_r}{K_s}
```

![Vibración con par directo y con cascada](docs/img/delta_vibracion.png)

| Ley | Vibración, par directo → cascada [N·m] | Error RMS, par directo → cascada [mm] |
|---|---:|---:|
| Par calculado | 0,54 → 0,20 | 7,1 → 3,2 |
| Modos deslizantes | 0,65 → 0,27 | 7,5 → 3,5 |
| MPC | 1,02 → 0,34 | 9,2 → 4,0 |

La explicación propuesta es que se mandaba par por corriente a un servo con lazo de corriente lento y reductor con fricción, usando además una medida de velocidad ruidosa y ganancias altas. La cascada aprovecha el lazo rápido de posición del servo.

**Esta cascada todavía no se ha probado en el robot real.**

### 7.3 Lo que hay que conocer del robot

- **Carga.** Con 300 g, si el controlador conoce la carga el error RMS con prealimentación es 2,5 mm; si no la conoce, 4,1 mm. Modos deslizantes y MPC no empeoraron al desconocerla (4,3 → 3,7 mm y 6,6 → 5,1 mm).
- **Rigidez del servo K_s.** Si el valor supuesto está 30 % por debajo o 40 % por encima del real, el error con prealimentación pasa de 1,15 mm a 2,9 o 3,8 mm. Hay que medirla antes de confiar en estas cifras.

### 7.4 ¿Sirve elegir con aprendizaje automático?

Además de simular, el Delta tiene un recomendador rápido: un bosque aleatorio entrenado con 160 rutinas. Acierta la mejor de sus 25 combinaciones en el 70 % de los casos (al azar sería 4 %). Pero usar **siempre** «analítica + prealimentación» da una pérdida media algo menor (0,024 frente a 0,029). En este robot sirve para explicar, comparar y avisar, más que para ganar precisión. En la celda, en cambio, elegir importa: los robots son distintos y la mejor ley también.

## 8. Qué tan rápido se puede ir

**Delta.** Ciclo más corto de pick & place con error de seguimiento de 3 mm como máximo:

| Ley | Ciclo [s] | Ciclos por hora |
|---|---:|---:|
| **PID + prealimentación** | **1,12** | **3 219** |
| Modos deslizantes | 1,37 | 2 622 |
| MPC | 2,34 | 1 537 |
| Par calculado | 3,32 | 1 085 |
| PID | 28,4 | 127 |
| *Límite de los motores* | *0,78* | *4 630* |

El valor del PID es tan alto porque la tolerancia cuenta el retraso. Si a la tarea solo le importa la forma, o si el robot espera al llegar, el PID puede ir bastante más rápido de lo que indica la tabla.


**Los otros seis.** Pick & place con un tercio de la carga máxima y error de 1 mm como máximo. En esta prueba se compararon PID, prealimentación y par calculado:

| Robot | Ciclo más corto [s] | Ciclos por hora | Control |
|---|---:|---:|---|
| SCARA | 1,30 | 2 764 | Prealimentación o par calculado |
| Antropomórfico 6R | 1,72 | 2 092 | Par calculado (1,95 s con prealimentación) |
| Cartesiano | 2,17 | 1 662 | Prealimentación o par calculado |
| Cilíndrico | 2,65 | 1 360 | Prealimentación o par calculado |
| Polar | 3,10 | 1 162 | Prealimentación o par calculado |
| Paletizador | 4,09 | 881 | Prealimentación o par calculado |

El PID no cumplió 1 mm en ninguna de las velocidades buscadas. Los ciclos no sirven para decir qué robot es mejor: cada uno tiene otro tamaño, otra carga y otro recorrido.

## 9. Qué se descubrió

1. **Conocer el robot vale más que el algoritmo.** Pasar de PID a cualquier ley con modelo redujo el error varias veces; cambiar entre leyes con modelo, mucho menos.
2. **El mecanismo decide el control.** Si la inercia cambia mucho con la postura, conviene recalcularla en cada ciclo (6R). Si cambia poco, basta anticiparse (Delta).
3. **Lo robusto gana cuando el modelo está mal.** Con fricción y masa desconocidas, modos deslizantes tuvo el menor error máximo en los 48 casos industriales.
4. **El error del PID tiene dos causas.** Retraso en el Delta; peso y fricción en los demás.
5. **Hay un eje crítico y casi siempre es el que carga el peso.**
6. **La fórmula exacta es la opción segura.** Un método numérico sin buena semilla puede fallar o caer en una postura imposible.
7. **Importa cómo llega el par al motor.** Las mismas ecuaciones vibran más con par directo que en cascada.
8. **La precisión limita antes que los motores en el Delta.** Entre 0,78 s y 1,12 s por ciclo hay un margen que se puede ganar con mejor control, sin cambiar motores.
9. **Un robot que sabe decir «no puedo» hace mejor a la celda.**

## 10. Qué aporta a la industria

| Decisión en la línea | Cómo ayuda la aplicación |
|---|---|
| ¿Cuántas piezas por hora puedo mover? | Busca el ciclo más corto que cumple par, velocidad y tolerancia |
| ¿Necesito motores más grandes? | Separa el límite del motor del límite de precisión e indica qué motor satura |
| ¿Cómo bajo el error sin comprar equipos? | Compara leyes de control con la misma rutina y carga |
| ¿Qué dimensiones conviene darle al robot? | Permite cambiar triángulos, brazos y antebrazos y repetir el análisis |
| ¿Qué pasa con otra pieza o herramienta? | Incluye la carga y la masa de la herramienta en el modelo |
| ¿Se desgasta de más? | Reporta par, corriente RMS, energía, vibración y temperatura |

Un procedimiento sugerido es: medir K_s y la dinámica con la rutina de excitación, definir la tolerancia real de la tarea, comparar controladores, buscar la velocidad máxima y validar con el robot empezando despacio.

> Este apartado describe el potencial de la herramienta. **Para aplicarla en una empresa se necesita un acuerdo con el autor:** [jngarzona@unal.edu.co](mailto:jngarzona@unal.edu.co).

### Cómo trasladarlo a otro robot

1. Describa el mecanismo en un archivo: ejes, distancias, masas y límites.
2. Compruebe el modelo contra un simulador independiente.
3. Pídale al robot que recomiende su método en las rutinas que va a hacer.
4. Busque la velocidad máxima dentro de la tolerancia.
5. Mida en el robot real, corrija los parámetros y repita.

## 11. Qué está validado y qué no

| Tema | Robot real | Simulación | Estado |
|---|:---:|:---:|---|
| Comunicación, calibración y movimiento del Delta | Sí | Sí | Probado con versiones anteriores a la 4.0 |
| PID en el Delta | Sí | Sí | Sigue bien la trayectoria (observado, sin metrología externa) |
| Otras leyes con par directo | Sí | Sí | **Vibraban en el robot** (17 de diciembre de 2026) |
| Cascada y PID + prealimentación | **No** | Sí | Pendiente de probar en el robot |
| K_s = 20 N·m/rad | **No** | Supuesto | Pendiente de medir |
| Celda y recomendación automática | **No** | Sí | Las ofertas salen de simulación |
| Seis robots industriales | **No** | Sí | Ecuaciones comprobadas; motores y fricción estimados |
| Cifras de error, ciclo y vibración de este artículo | **No** | Sí | No son mediciones |

**Otras limitaciones.** Los eslabones se consideran rígidos, no se modela el juego de los reductores ni el contacto con la pieza, y no se revisan colisiones. Los robots industriales no tienen conexión con hardware: la aplicación no mueve máquinas de esos fabricantes.


## 12. Cómo reproducir los resultados

```
python -m pytest -q                  # pruebas automáticas
python tools/estudio.py              # las 53 combinaciones (tarda bastante)
python tools/figuras_estudio.py      # sus gráficas (requiere matplotlib)
python tools/experimentos.py         # Delta a fondo y velocidad máxima
python tools/figuras.py              # sus gráficas
python tools/animaciones_teoria.py   # animaciones de la sección formativa
python tools/animaciones_robots.py   # animaciones de los robots (requiere OpenGL y gifsicle)
```

Los datos están en [`docs/resultados/`](docs/resultados). El tiempo de cómputo se mide en su equipo y cuenta en el puntaje, así que un empate muy cerrado puede resolverse distinto. La comparación con MuJoCo forma parte de las pruebas y se ejecuta si está instalado (`pip install mujoco`).

## 13. Referencias

1. R. Clavel, *Conception d'un robot parallèle rapide à 4 degrés de liberté*, tesis doctoral, EPFL, 1991.
2. A. Codourey, «Dynamic modeling of parallel robots for computed-torque control implementation», *The International Journal of Robotics Research*, 17(12), 1998.
3. D. L. Pieper, *The kinematics of manipulators under computer control*, tesis doctoral, Stanford University, 1968.
4. B. Siciliano, L. Sciavicco, L. Villani y G. Oriolo, *Robotics: Modelling, Planning and Control*, Springer, 2009.
5. E. Todorov, T. Erez y Y. Tassa, «MuJoCo: A physics engine for model-based control», *IEEE/RSJ IROS*, 2012.
6. ROS-Industrial, paquete `abb_irb120_support` (datos del brazo de 6 ejes; ver [TERCEROS.md](TERCEROS.md)).
7. R. G. Smith, «The contract net protocol: High-level communication and control in a distributed problem solver», *IEEE Transactions on Computers*, C-29(12), 1980.
8. J.-J. E. Slotine y W. Li, *Applied Nonlinear Control*, Prentice Hall, 1991.
9. K. M. Lynch y F. C. Park, *Modern Robotics: Mechanics, Planning, and Control*, Cambridge University Press, 2017.

---

# Parte 2. Manual de uso

## A. Instalar

**Requisitos:** Windows 10 u 11 y Python 3.11 o superior (marque «Add Python to PATH» al instalarlo). No necesita un robot.

1. Descargue el repositorio (**Code → Download ZIP**) y descomprímalo.
2. Haga doble clic en `scripts\instalar_windows.bat` y espere a que termine.
3. Abra la aplicación con `scripts\ejecutar.bat`.

Si el equipo no tiene OpenGL, use `scripts\ejecutar.bat --2d`. En Linux: `pip install -r requirements.txt` y `python -m app.main`.

Para crear un instalador de Windows use `scripts\crear_instalador.bat` (requiere Inno Setup).

Si usaba la versión anterior, la primera vez se **copian** su calibración, modelos y herramientas. La carpeta antigua no se borra.

## B. Primera rutina con el Delta (5 minutos)

1. En el encabezado deje **Robot: Robot Delta** y **Conexión: Gemelo digital (local)**, y pulse **Conectar**.
2. En **Tarea → Rutina** elija una (por ejemplo, Pick & Place) y ajuste medidas, carga, ciclos y velocidad.
3. Pulse **Analizar**. La cinta sobre el robot muestra duración, par requerido, error estimado y si está **En límites**.
4. En **Tarea → Recomendación** lea el método sugerido y sus razones. Puede aceptarlo con **Usar recomendación** o elegir otro.
5. Pulse **Verificar en gemelo** para simular y comparar los métodos, o **Ejecutar rutina** para moverlo con el método elegido.
6. En **Análisis** revise las gráficas, los esfuerzos de cada motor y la comparativa de métodos.

Otras funciones de la barra de herramientas:

| Botón | Para qué sirve |
|---|---|
| Editor de rutinas | Escribir una rutina propia en Python, con revisión de errores |
| Visión | Detectar piezas por color y generar la rutina para recogerlas |
| Colaborativo | Llevar el robot real con la mano y guardar puntos |
| Teoría de control | Ver la ecuación, ganancias, polos y gráficas de cada ley, e identificar parámetros |
| Calibrar robot | Ajustar signo y ángulo de cada motor (solo con robot real) |

## C. Cambiar las dimensiones del Delta

1. Abra **Robot → Modelo del robot**.
2. Cambie los lados de los triángulos, los brazos, los antebrazos, la brida y los límites. Si tiene mallas, cárguelas en **STL** u OBJ, en milímetros.
3. Guarde con un nombre. La ventana se recarga con su robot.
4. Para regresar, use **Volver al modelo de fábrica**.

Después de cambiar las dimensiones, repita el análisis: la recomendación y la velocidad máxima ya no son las mismas.

## D. Otros robots industriales

![Brazo antropomórfico en un cordón de soldadura](docs/img/app_6r.png)

1. Elija el robot en **Robot**, en el encabezado.
2. Elija la rutina y sus medidas. Los valores iniciales ya caben en el alcance del robot.
3. En **Método** escoja la cinemática, el control, la carga, si el controlador la conoce y la **tolerancia**.
4. Use los cuatro botones:

| Botón | Resultado |
|---|---|
| Analizar rutina | Revisa alcance, límites, par y velocidad sin simular |
| Simular | Mueve el robot simulado y muestra error, par y energía |
| Recomendar método | Prueba cada cinemática con cada ley y explica cuál conviene |
| Velocidad máxima | Busca el ciclo más corto dentro de la tolerancia |

La herramienta dibujada cambia con la rutina: antorcha para soldadura, pistola para pintura, ventosas para paletizado, y pinza o ventosa en las demás. Es solo visual; para cambiar su largo edite el TCP en **Dimensiones…**.

5. Debajo del visor puede reproducir el movimiento y revisar **Gráficas**, **Ejes**, **Comparativa**, **Teoría y ganancias** y **Mover ejes**.

![Comparativa de controladores en un SCARA](docs/img/app_comparativa.png)

**Crear su propio robot.** Con **Dimensiones…** cambie cotas, masas y motores, o escale el robot completo, y guárdelo con otro nombre. Aparecerá en la lista. Los archivos quedan en `Documentos\Delta Controller Robots\robots\` y son texto TOML; sirven de ejemplo los de [`config/robots/`](config/robots). Para pintarlo de otro color agregue `color = "#2f6fb3"` en la sección `[robot]`.

> Los robots industriales son **solo simulación**. Sus pares, fricciones e inercias de motor son estimados: cámbielos por los del catálogo de su robot antes de sacar conclusiones.

### Pedirle a toda la celda que recomiende

Con el entorno instalado, abra una terminal en la carpeta del proyecto. Los siete robots responden la misma orden, sin red:

```
python -m delta_core.cell --demo
```

Para usar otra tarea, varios equipos o MQTT, vea el [bloque 6 de la sección formativa](docs/aprende/6-celda.md#65-pruébelo).

## E. Conectar un Delta real

Hay dos formas:

- **Directa:** motores MX-64 al computador con un adaptador U2D2 o compatible, indicando el puerto COM.
- **Con Raspberry Pi 5:** la Pi controla los motores a 200 Hz y la aplicación le envía órdenes por la red. Siga la [guía de la Raspberry Pi](docs/GUIA_RASPBERRY_PI.md).

Antes de la primera rutina:

1. Calibre los tres motores con **Calibrar robot**.
2. Revise los límites de ángulo y altura en la configuración.
3. Pruebe primero con **PID**, velocidad baja y sin carga.
4. Ejecute la rutina **Excitación (identificación)** y mida K_s en **Teoría de control**.
5. Después pruebe PID + prealimentación. Si vibra, pulse **PARO** y vuelva al PID.

La conexión con Node-RED y los mensajes MQTT están en la [referencia técnica](docs/REFERENCIA_TECNICA.md).

## F. Exportar resultados

| Desde | Formato | Contenido |
|---|---|---|
| Delta: Exportar análisis | CSV | Datos por secciones, para Excel en español o internacional |
| Delta: Exportar análisis | LaTeX | Informe técnico con portada, tablas y gráficas |
| Robots industriales: Exportar CSV… | CSV | Movimiento, error y par de cada eje |
| Robots industriales: Exportar URDF… | URDF | Modelo para ROS, PyBullet o MuJoCo |

## G. Seguridad

- **PARO** (o la tecla Esc) apaga el torque. Al apagarlo, el robot puede **caer** por su peso.
- Tenga además un paro físico que corte la alimentación. Un botón de software no lo reemplaza.
- Despeje la zona y no meta las manos con el torque encendido.
- Empiece con velocidad y par limitados, aunque la simulación diga que se puede más.
- La configuración de fábrica del servidor MQTT de la Pi **no pide contraseña**. Úsela solo en una red de confianza o active la contraseña como se indica en `rpi/instalar_rpi.sh`.
- Esta aplicación no es un sistema de seguridad certificado.

## H. Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| La vista 3D sale negra o no abre | Actualice los controladores gráficos o abra con `--2d` |
| «Rutina no válida» o fuera de alcance | Acerque el centro, reduzca la medida o revise la altura |
| «Fuera de tolerancia» | Baje la velocidad, cambie de control o use Velocidad máxima |
| El error es mucho mayor con carga | Indique la carga real y marque que el controlador la conoce |
| El robot real vibra | Vuelva a PID, mida K_s y baje las ganancias en Teoría de control |
| No aparece la Raspberry Pi | Verifique que ambos equipos estén en la misma red; pruebe con la IP en lugar de `delta-pi.local` |

---

# Parte 3. Aprenda robótica con este proyecto

Toda la matemática que usan estos robots está explicada desde cero en la [**sección formativa**](docs/aprende/README.md). Cada tema tiene una idea en palabras sencillas, una animación, las ecuaciones completas y un ejercicio resuelto. **Si no es ingeniero**, puede leer solo «La idea» y mirar las animaciones. **Si estudia o trabaja en robótica**, ahí están las demostraciones y su lugar en el código.

## Los tres pilares

| 1. ¿Dónde está? | 2. ¿Por qué se mueve? | 3. ¿Cómo conviene moverlo? |
|:---:|:---:|:---:|
| ![Movimiento de tornillo en el espacio](docs/img/aprende/tornillo.gif) | ![Doble péndulo y su energía](docs/img/aprende/lagrange2d.gif) | ![MPC planeando alrededor de un obstáculo](docs/img/aprende/mpc3d.gif) |
| **Geometría de la pose.** Todo movimiento rígido es un giro más un avance: un tornillo. | **Dinámica del cuerpo rígido.** La energía dice qué fuerza hace falta. | **Control óptimo.** De todos los caminos posibles, elegir el mejor que respete los límites. |
| [Bloque 1](docs/aprende/1-geometria.md) | [Bloque 2](docs/aprende/2-dinamica.md) | [Bloque 5](docs/aprende/5-optimizacion.md) |

## Las cinco ramas de la matemática

### 1. Álgebra lineal, geometría diferencial y grupos de Lie

Girar primero a un lado y luego al otro no da lo mismo que al revés. Los giros viven en un espacio curvo, SO(3), y al sumarles la posición, en SE(3). Los **cuaterniones** permiten ir de una orientación a otra por el camino más corto y sin trabarse. El **jacobiano** traduce entre motores y herramienta.

| 2D: el jacobiano de un brazo | 3D: el camino corto entre dos giros |
|:---:|:---:|
| ![Jacobiano de un brazo plano](docs/img/aprende/jacobiano2d.gif) | ![Interpolación con cuaterniones](docs/img/aprende/cuaternion3d.gif) |

**[Aprender geometría y cinemática →](docs/aprende/1-geometria.md)**

### 2. Mecánica analítica y geometría riemanniana

Con la energía cinética y la potencial se escriben las ecuaciones de cualquier robot. Y hay una idea más profunda: la **inercia es una regla para medir distancias**. Con esa regla, un brazo sin gravedad ni motores sigue la línea «recta» de su propio mundo curvo, una **geodésica**.

| 2D: la fricción al invertir el sentido | 3D: la geodésica sobre la inercia |
|:---:|:---:|
| ![Fricción](docs/img/aprende/friccion2d.gif) | ![Geodésica en el espacio de los ejes](docs/img/aprende/geodesica3d.gif) |

**[Aprender dinámica →](docs/aprende/2-dinamica.md)**

### 3. Ecuaciones diferenciales y estabilidad de Lyapunov

¿Cómo se demuestra que un robot *siempre* llega a su meta, sin probar todos los casos? Con una función que se parece a la energía y solo puede bajar, como una canica en un tazón. También explica por qué un brazo flexible vibra y cómo un control robusto aguanta lo que no conoce.

| 2D: modos deslizantes | 3D: el tazón de Lyapunov |
|:---:|:---:|
| ![Modos deslizantes](docs/img/aprende/smc2d.gif) | ![Función de Lyapunov](docs/img/aprende/lyapunov3d.gif) |

**[Aprender estabilidad y control →](docs/aprende/3-estabilidad-y-control.md)**

### 4. Probabilidad y procesos estocásticos

Todo sensor se equivoca. **Bayes** dice cuánto cambiar de opinión con cada medida nueva, y el **filtro de Kalman** mezcla lo que el robot cree con lo que ve. Los **filtros de partículas** hacen lo mismo con mil hipótesis a la vez.

| 2D: Kalman siguiendo una pieza | 3D: una creencia que se afina |
|:---:|:---:|
| ![Filtro de Kalman](docs/img/aprende/kalman2d.gif) | ![Actualización bayesiana](docs/img/aprende/bayes3d.gif) |

**[Aprender a decidir con ruido →](docs/aprende/4-incertidumbre.md)**

### 5. Optimización y control óptimo

Llegar lo antes posible sin quemar un motor, rodear un obstáculo o apretar una pieza sin romperla son el mismo problema: buscar el punto más bajo de un paisaje sin cruzar los límites.

| 2D: tocar una superficie | 3D: el costo de lo que falta |
|:---:|:---:|
| ![Contacto e impedancia](docs/img/aprende/contacto2d.gif) | ![Función de valor](docs/img/aprende/valor3d.gif) |

**[Aprender optimización y control óptimo →](docs/aprende/5-optimizacion.md)**

### Todo junto: la celda

El [bloque 6](docs/aprende/6-celda.md) une las cinco ramas en un robot que recomienda su propio método, y en una celda que reparte el trabajo.

## Laboratorio interactivo

Mueva los ejes de los siete robots en 3D, suelte un péndulo doble, compare las cinco leyes de control, siga su mano con un filtro de Kalman o ponga una meta y vea cómo el MPC la persigue. Funciona en el navegador, sin instalar nada y sin internet.

![Laboratorio interactivo](docs/img/laboratorio.png)

**Para abrirlo:** descargue el repositorio (**Code → Download ZIP**), descomprímalo y haga doble clic en `docs/interactivo/index.html`. GitHub muestra ese archivo como código, no como página; si el repositorio tiene activado GitHub Pages, también se abre desde su enlace.

---

# Estructura del código

```
app/                      interfaz (PySide6): Delta, robots industriales, modelos 3D, editor, visión, teoría
delta_core/               cinemática, dinámica, control, recomendador y conexión del Delta
delta_core/industrial/    modelo, rutinas, control, simulación y recomendación de los otros robots
delta_core/cell.py        la celda: cada robot oferta y el coordinador asigna
config/delta.toml         robot Delta de fábrica
config/robots/*.toml      robots industriales
rpi/                      servidor y utilidades para la Raspberry Pi 5
nodered/                  flujo de ejemplo para Node-RED
tools/                    estudio, figuras, animaciones y laboratorio (tools/web)
tests/                    pruebas automáticas
docs/robots/              una página por robot
docs/aprende/             sección formativa en seis bloques
docs/interactivo/         laboratorio interactivo
docs/resultados/          datos de todas las simulaciones
```

# Cómo contribuir

Se agradecen, en especial:

- Mediciones en robots reales, sean Delta u otros, para contrastar la simulación.
- Parámetros medidos de motores y fricción.
- Nuevos mecanismos, rutinas o leyes de control, con su prueba en `tests/`.

Abra un *issue* antes de un cambio grande. Al compartir una mejora, indique si la probó en simulación o en un robot real. Si trabaja para una empresa, escriba primero al autor.

# Licencia, autoría y contacto

Copyright © 2026 Jorge Nicolas Garzón Acevedo.

- **Uso académico y no comercial:** [PolyForm Noncommercial 1.0.0](LICENSE.md). Resumen en español: [AVISO_DE_USO.txt](AVISO_DE_USO.txt). Si difieren, vale la licencia.
- **Uso o mejora industrial:** requiere un acuerdo previo por escrito. Escriba a [jngarzona@unal.edu.co](mailto:jngarzona@unal.edu.co).
- **Datos de terceros:** [TERCEROS.md](TERCEROS.md).
- **Cómo citar:** [CITATION.cff](CITATION.cff).

La licencia permite ver y modificar el código, pero no es una licencia de «código abierto» en el sentido de la OSI, porque restringe el uso comercial.

El robot Delta físico con el que empezó y se probó el proyecto se construyó en el LabSIR de la Universidad Nacional de Colombia. Esta mención reconoce el lugar de las pruebas; no implica que la universidad o el laboratorio respalden la aplicación.
