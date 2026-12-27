# Aprender robótica desde cero hasta el control óptimo

[← Artículo](../../README.md) · [Los siete robots](../robots/README.md) · [**Laboratorio interactivo**](../interactivo/index.html)

![Los siete robots trabajando a la vez](../img/aprende/celda3d.gif)

Esta sección explica toda la matemática que usa el proyecto. Está escrita para **cualquier persona**: cada tema empieza con una idea en palabras sencillas y una animación, sigue con las ecuaciones completas, muestra dónde aparece en el código y termina con un ejercicio resuelto.

## Los tres pilares

Todo lo que hace un robot responde a tres preguntas.

| Pilar | Pregunta | Dónde se estudia |
|---|---|---|
| **Geometría de la pose** | ¿*Dónde* está cada pieza y hacia dónde apunta? | [Bloque 1](1-geometria.md) |
| **Dinámica del cuerpo rígido** | ¿*Por qué* se mueve y qué fuerza hace falta? | [Bloque 2](2-dinamica.md) |
| **Control óptimo** | ¿*Cómo* conviene moverlo? | [Bloques 3](3-estabilidad-y-control.md) y [5](5-optimizacion.md) |

## Las cinco ramas matemáticas

| Rama | Para qué sirve en robótica | Bloque |
|---|---|---|
| 1. Álgebra lineal, geometría diferencial y grupos de Lie | Giros, posiciones y velocidades sin ambigüedades: SO(3), SE(3), cuaterniones, tornillos | [1](1-geometria.md) |
| 2. Mecánica analítica y geometría riemanniana | Inercia, gravedad, fuerzas centrífugas y fricción: Lagrange, Hamilton, geodésicas | [2](2-dinamica.md) |
| 3. Ecuaciones diferenciales y estabilidad de Lyapunov | Predecir el movimiento, vibraciones, y demostrar que un control llega a su meta | [3](3-estabilidad-y-control.md) |
| 4. Probabilidad y procesos estocásticos | Decidir con sensores que se equivocan: Bayes, Kalman, partículas | [4](4-incertidumbre.md) |
| 5. Optimización y control óptimo | Trayectorias rápidas que respetan límites, MPC y contacto | [5](5-optimizacion.md) |

## El recorrido

Los temas se agrupan en dos partes, como en los cursos universitarios de introducción a la robótica.

**Parte A. Mecánica, actuación y control físico**

1. [Geometría: dónde está el robot](1-geometria.md). Giros, cuaterniones, tornillos, cinemática directa e inversa, jacobianos.
2. [Dinámica: por qué se mueve](2-dinamica.md). Lagrange, Hamilton, la inercia como geometría, fricción y motores.
3. [Estabilidad y control](3-estabilidad-y-control.md). Ecuaciones diferenciales, Lyapunov, PID, par calculado, modos deslizantes, vibraciones.

**Parte B. Percepción, inteligencia y sistemas**

4. [Incertidumbre: medir con ruido](4-incertidumbre.md). Bayes, Kalman, partículas, propagación del error, visión.
5. [Optimización y control óptimo](5-optimizacion.md). Mínimos cuadrados, QP, tiempo mínimo, Bellman, MPC, contacto.
6. [Integración: la celda que decide](6-celda.md). Cómo se juntan todas las teorías para que cada robot recomiende su propio método.

## Cómo leerla

- **Si no es ingeniero:** lea en cada tema «La idea» y mire las animaciones. Puede saltarse «La matemática» sin perder el hilo.
- **Si estudia ingeniería:** siga el orden, haga los ejercicios y abra los archivos de «En el código».
- **Si ya trabaja con robots:** empiece por el [bloque 6](6-celda.md) y vuelva a los anteriores cuando necesite una demostración.

Casi todos los temas usan el mismo ejemplo, un **brazo plano de dos barras**: es el robot más pequeño que ya tiene acople, Coriolis, gravedad y singularidades. Las animaciones no son dibujos: cada una resuelve su problema con el programa [`tools/animaciones_teoria.py`](../../tools/animaciones_teoria.py).

### Notación

| Símbolo | Significado | Símbolo | Significado |
|---|---|---|---|
| $`q,\dot q,\ddot q`$ | Posición, velocidad y aceleración de los ejes | $`M(q)`$ | Matriz de inercia |
| $`p`$ | Posición de la herramienta | $`C(q,\dot q)\dot q`$ | Fuerzas de Coriolis y centrífugas |
| $`R`$ | Matriz de giro 3 × 3 | $`g(q)`$ | Par de gravedad |
| $`T`$ | Posición y giro juntos, 4 × 4 | $`\tau`$ | Par o fuerza de los motores |
| $`J(q)`$ | Jacobiano | $`e=q_r-q`$ | Error: deseado menos real |

## Lecturas para seguir

- K. M. Lynch y F. C. Park, *Modern Robotics: Mechanics, Planning, and Control*, Cambridge University Press, 2017.
- R. M. Murray, Z. Li y S. S. Sastry, *A Mathematical Introduction to Robotic Manipulation*, CRC Press, 1994.
- B. Siciliano, L. Sciavicco, L. Villani y G. Oriolo, *Robotics: Modelling, Planning and Control*, Springer, 2009.
- J.-J. E. Slotine y W. Li, *Applied Nonlinear Control*, Prentice Hall, 1991.
- S. Thrun, W. Burgard y D. Fox, *Probabilistic Robotics*, MIT Press, 2005.
- F. Bullo y A. D. Lewis, *Geometric Control of Mechanical Systems*, Springer, 2005.
- D. P. Bertsekas, *Dynamic Programming and Optimal Control*, Athena Scientific.
- MIT, curso 2.12 *Introduction to Robotics*, como referencia de organización por bloques. El contenido de esta sección es propio.
