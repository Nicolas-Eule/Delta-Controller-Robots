# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Escribe docs/robots/<robot>.md: ecuaciones de cada robot y análisis de cada rutina con los datos del estudio.

    python tools/estudio.py && python tools/figuras_estudio.py && python tools/paginas_robots.py
"""
import csv
import json
import os

import numpy as np

from figuras_estudio import LEY, NOM, R, RES, RUTN, por_ley, tabla
from delta_core.industrial import library
from delta_core.industrial.kinematics import ik_analytic, target_R

OUT = os.path.join(R, "docs", "robots")
SOL = {"analitico": "Analítica", "analitica": "Analítica", "numerica": "Numérica", "rbf_nr": "RBF + Newton", "newton": "Newton-Raphson", "lm": "Levenberg-Marquardt", "rbf": "Red RBF"}
min1 = lambda s: s[0].lower() + s[1:]
ley = lambda k: LEY[k] if k in ("pid", "mpc") else min1(LEY[k])


def es(v, d=2):
    return f"{float(v):.{d}f}".replace(".", ",")


T = {}
T["delta"] = dict(
    intro="Tres motores fijos en la base mueven una sola plataforma con tres pares de barras. Como los motores no viajan, la masa móvil es pequeña y el robot acelera mucho. A cambio, su geometría es una cadena cerrada y las ecuaciones se resuelven al revés que en un brazo: **la inversa es fácil y la directa es la difícil**.",
    fk=r"""Cada brazo gira un ángulo $`q_i`$ en un plano vertical orientado $`\varphi_i`$ (150°, 270° y 30°). Si el codo se corre hacia el centro el radio $`r`$ de la plataforma, esta queda reducida a un punto $`p`$:

```math
e_i(q_i)=\begin{bmatrix}(R-r+L_1\cos q_i)\cos\varphi_i\\(R-r+L_1\cos q_i)\sin\varphi_i\\-L_1\sin q_i\end{bmatrix},\qquad \|p-e_i(q_i)\|^2=L_2^2,\quad i=1,2,3
```

con $`R=63{,}28`$, $`r=32{,}49`$, $`L_1=136`$ y $`L_2=279`$ mm. Cada ecuación es una esfera. El método cerrado resta las ecuaciones de dos en dos, lo que da la recta donde se cortan, y luego corta esa recta con una esfera:

```math
p=e_1+x\,\hat e_x+y\,\hat e_y\pm\sqrt{L_2^2-x^2-y^2}\;\hat e_z
```

El signo elige entre la solución de abajo, que es la del robot, y la **solución espejo** de arriba. Un método numérico que arranque lejos puede caer en la espejo sin avisar.""",
    ik=r"""Con $`x_i`$ y $`y_i`$ las coordenadas de $`p`$ a lo largo y a través del plano del brazo $`i`$, y $`a_i=x_i-(R-r)`$, la condición de la barra queda en una sola incógnita:

```math
E_i\cos q_i+F_i\sin q_i+G_i=0,\quad E_i=-2L_1a_i,\;\;F_i=2L_1z,\;\;G_i=a_i^2+y_i^2+z^2+L_1^2-L_2^2
```

Con $`t_i=\tan(q_i/2)`$ es una ecuación de segundo grado. Las dos raíces son el codo hacia afuera y hacia adentro; se usa el de afuera. Si el discriminante $`E_i^2+F_i^2-G_i^2`$ es negativo, el punto está fuera del alcance de ese brazo.""",
    jac=r"""Al derivar las tres condiciones respecto al tiempo se obtiene una relación lineal entre velocidades:

```math
\underbrace{\begin{bmatrix}(p-e_1)^T\\(p-e_2)^T\\(p-e_3)^T\end{bmatrix}}_{A}\dot p=\underbrace{\mathrm{diag}\big((p-e_i)^T\,\partial e_i/\partial q_i\big)}_{B}\,\dot q\quad\Rightarrow\quad J=A^{-1}B
```

Hay dos clases de singularidad: si se anula un término de $`B`$, brazo y antebrazo están alineados y el robot pierde movilidad; si $`\det A=0`$, las tres barras quedan en un plano y la plataforma puede moverse **aunque los motores estén quietos**. La segunda es la peligrosa y no existe en los brazos en serie.""",
    dyn=r"""El modelo de Codourey reparte la masa de las barras entre brazo y plataforma: $`\tau=I_b\ddot q+J^T m_p(\ddot p-g)-\tau_g(q)+F(\dot q)`$. La plataforma liviana hace que Coriolis sea despreciable (menos del 1 % del par). A ritmo de contorno mandan la gravedad y la fricción del reductor; en el pick & place manda la inercia.""",
    por="**Prealimentación** ganó en las cinco rutinas. Hay tres razones. Primera, el error del PID es retraso (unos 50 ms en los contornos), y la prealimentación lo elimina porque envía el par antes de que aparezca el error. Segunda, con un robot tan liviano y una inercia que cambia menos del 16 %, recalcular el modelo en cada ciclo no aporta. Tercera, par calculado, modos deslizantes y MPC dependen de la velocidad medida con un encoder de 0,088°, y ese ruido entra al par.",
    cod=["delta_core/kinematics/", "delta_core/dynamics.py", "delta_core/control/"])
T["antropomorfico_6r"] = dict(
    intro="Seis giros en serie: tres llevan la muñeca a su lugar y tres orientan la herramienta. Es el robot más versátil y el de matemática más rica: hasta ocho posturas para el mismo punto y tres familias de singularidades. Las cotas y masas son las publicadas del ABB IRB 120.",
    fk=r"""Los ejes son $`z,y,y,x,y,x`$. La orientación y la posición salen de multiplicar los giros y las traslaciones en orden:

```math
R=R_z(q_1)\,R_y(q_2+q_3)\,R_x(q_4)\,R_y(q_5)\,R_x(q_6),\qquad p=p_w+d_6\,R\,\hat x
```

```math
p_w=\begin{bmatrix}\rho\cos q_1\\\rho\sin q_1\\d_1+L_2\cos q_2+L_3\cos(q_2+q_3+\gamma)\end{bmatrix},\quad \rho=L_2\sin q_2+L_3\sin(q_2+q_3+\gamma)
```

con $`d_1=290`$, $`L_2=270`$, $`L_3=310`$, $`d_6=152`$ mm (brida y herramienta) y $`\gamma=76{,}9°`$, el ángulo que forma el antebrazo por su desfase de 70 mm. $`p_w`$ es el centro de la muñeca: los tres últimos ejes se cruzan ahí y no lo mueven.""",
    ik=r"""Pieper mostró que, si tres ejes se cruzan en un punto, el problema de seis incógnitas se parte en dos de tres.

**Posición.** Se retrocede desde la herramienta, $`p_w=p-d_6R\hat x`$, y se resuelve el triángulo hombro-codo-muñeca con $`x=\pm\sqrt{p_{wx}^2+p_{wy}^2}`$ y $`z=p_{wz}-d_1`$:

```math
q_1=\mathrm{atan2}(\pm p_{wy},\pm p_{wx}),\qquad \cos c=\frac{x^2+z^2-L_2^2-L_3^2}{2L_2L_3},\qquad q_3=c-\gamma
```

```math
q_2=\mathrm{atan2}(x,z)-\mathrm{atan2}(L_3\sin c,\;L_2+L_3\cos c)
```

**Orientación.** Lo que falta girar es $`R_{36}=R_y(q_2+q_3)^TR_z(q_1)^TR`$, y de sus elementos salen $`q_4,q_5,q_6`$ como ángulos de Euler $`x\text{-}y\text{-}x`$.

Dos hombros × dos codos × dos muñecas = **ocho soluciones**. Se toma la que esté dentro de los límites y más cerca de la postura anterior.""",
    jac=r"""La columna de cada eje $`i`$ es la velocidad que produce al girar a 1 rad/s, con $`a_i`$ su dirección y $`o_i`$ un punto suyo:

```math
J=\begin{bmatrix}a_1\times(p-o_1)&\cdots&a_6\times(p-o_6)\\a_1&\cdots&a_6\end{bmatrix},\qquad |\det J|=L_2L_3\;|\sin c|\;|\rho|\;|\sin q_5|
```

El determinante factorizado muestra las tres singularidades: **codo** estirado ($`\sin c=0`$), **hombro** con la muñeca sobre el eje 1 ($`\rho=0`$) y **muñeca** con los ejes 4 y 6 alineados ($`\sin q_5=0`$). Cerca de la última, un giro pequeño de la herramienta pide velocidades enormes a esos ejes.""",
    dyn=r"""La gravedad es el mayor componente del par, y la cargan los ejes 2 y 3. El acople entre ejes es el 7 % del par y la inercia que ve un eje cambia hasta un 83 % dentro de una misma rutina, según qué tan estirado esté el brazo.""",
    por="**Modos deslizantes** ganó en siete rutinas y **par calculado** en el cordón de soldadura. Las dos evalúan la inercia en la postura **medida**; la prealimentación usa la postura deseada y, para corregir, una inercia constante, y por eso su error fue cerca del doble. Es el robot donde usar el modelo completo en cada ciclo marcó la mayor diferencia. En soldadura, par calculado quedó primero por energía y vibración, aunque modos deslizantes tuvo menos error (0,31 frente a 0,40 mm).",
    cod=["delta_core/industrial/kinematics.py", "delta_core/industrial/robot.py", "config/robots/antropomorfico_6r.toml"])
T["scara"] = dict(
    intro="Dos giros de eje vertical ponen la herramienta en el plano, un husillo la sube y la baja, y el último eje la orienta. Es rígido en vertical y rápido en horizontal, ideal para ensamblar. La gravedad solo la siente el eje vertical.",
    fk=r"""```math
p=\begin{bmatrix}L_1\cos q_1+L_2\cos(q_1+q_2)\\L_1\sin q_1+L_2\sin(q_1+q_2)\\z_0+q_3\end{bmatrix},\qquad \psi=q_1+q_2+q_4
```

con $`L_1=325`$, $`L_2=275`$ y $`z_0=180`$ mm. $`\psi`$ es el giro de la herramienta alrededor de la vertical.""",
    ik=r"""En el plano es un triángulo de lados conocidos. La ley del coseno da el codo y una resta de ángulos da el hombro:

```math
\cos q_2=\frac{x^2+y^2-L_1^2-L_2^2}{2L_1L_2},\qquad q_1=\mathrm{atan2}(y,x)-\mathrm{atan2}(L_2\sin q_2,\;L_1+L_2\cos q_2)
```

```math
q_3=z-z_0,\qquad q_4=\psi-q_1-q_2
```

Hay **dos soluciones**, con el codo a la izquierda o a la derecha. Si $`|\cos q_2|>1`$ el punto no se alcanza.""",
    jac=r"""```math
J=\begin{bmatrix}-L_1s_1-L_2s_{12}&-L_2s_{12}&0&0\\L_1c_1+L_2c_{12}&L_2c_{12}&0&0\\0&0&1&0\end{bmatrix},\qquad \det J_{xy}=L_1L_2\sin q_2
```

con $`s_{12}=\sin(q_1+q_2)`$. Se vuelve singular con el brazo estirado o plegado. En la animación, el elipsoide se aplasta cuando $`q_2\to0`$: la herramienta ya no puede avanzar en la dirección del brazo.""",
    dyn=r"""Los dos giros no cargan peso, así que su par es inercia, acople y fricción. El par de gravedad que aparece en las gráficas es el del eje Z, casi constante. El acople es visible: al acelerar el eje 1, el eje 2 siente un empujón sin haberse movido.""",
    por="Aquí las leyes con modelo quedan muy cerca. **Prealimentación** ganó cuatro rutinas y **modos deslizantes** las otras cuatro. Modos deslizantes siempre tuvo un error igual o menor, pero cuando la diferencia es de décimas de milímetro el puntaje premia el menor cómputo, y la prealimentación calcula el modelo una sola vez, antes de empezar.",
    cod=["delta_core/industrial/kinematics.py", "config/robots/scara.toml"])
T["paletizador"] = dict(
    intro="Un brazo grande, para 60 kg, con **paralelogramos** que mantienen la herramienta horizontal sin un motor en la muñeca. Los motores del brazo y del antebrazo quedan abajo, así que uno no carga el peso del otro. Es una cadena cerrada, y el modelo lo resuelve con una matriz de transmisión.",
    fk=r"""$`q_3`$ se mide respecto a la **horizontal**, no respecto al brazo, porque el paralelogramo transmite el ángulo absoluto:

```math
r=a_1+L_2\sin q_2+L_3\cos q_3+e,\qquad z=d_1+L_2\cos q_2-L_3\sin q_3+f,\qquad \psi=q_1+q_4
```

```math
p=(r\cos q_1,\;r\sin q_1,\;z)
```

con $`a_1=260`$, $`d_1=810`$, $`L_2=1050`$, $`L_3=1200`$, $`e=160`$ y $`f=-240`$ mm. Las cinco articulaciones se obtienen de los cuatro motores con $`q_s=A\,q`$: la muñeca gira $`-q_3`$ y la herramienta queda siempre vertical.""",
    ik=r"""Se quita el giro de la base y queda un triángulo vertical, con $`x_r=r-a_1-e`$ y $`z_r=z-d_1-f`$:

```math
q_1=\mathrm{atan2}(y,x),\qquad \cos c=\frac{x_r^2+z_r^2-L_2^2-L_3^2}{2L_2L_3}
```

```math
q_2=\mathrm{atan2}(x_r,z_r)-\mathrm{atan2}(L_3\sin c,\;L_2+L_3\cos c),\qquad q_3=q_2+c-\tfrac{\pi}{2}
```

De los dos codos, el de abajo casi siempre viola los límites. Por eso, en las pruebas al azar, la analítica devolvió la misma postura en el 99,7 % de los casos.""",
    jac=r"""En el plano vertical que contiene al brazo:

```math
\begin{bmatrix}\dot r\\\dot z\end{bmatrix}=\begin{bmatrix}L_2\cos q_2&-L_3\sin q_3\\-L_2\sin q_2&-L_3\cos q_3\end{bmatrix}\begin{bmatrix}\dot q_2\\\dot q_3\end{bmatrix},\qquad \det=-L_2L_3\cos(q_2-q_3)
```

y el eje 1 mueve de lado a velocidad $`r\,\dot q_1`$. Cada columna depende de **un solo motor**: esa es la ventaja del paralelogramo. Es singular con brazo y antebrazo alineados.""",
    dyn=r"""Si $`M_s`$ es la inercia de las cinco articulaciones, la que ven los motores es $`M=A^TM_sA`$. La gravedad de los ejes 2 y 3 es la mitad del par total, aun con el paralelogramo, y se vuelve crítica con carga.""",
    por="**Prealimentación** y **modos deslizantes** se reparten cuatro rutinas cada una con errores que difieren en centésimas de milímetro. MPC fue peor que en los demás robots, probablemente porque su horizonte y sus pesos son los mismos para todos los robots y no se ajustaron a una máquina tan pesada. En el pick & place ninguna ley cumple 1 mm: es un robot de 2,6 m de alcance moviendo 20 kg a un ritmo que no le corresponde.",
    cod=["delta_core/industrial/kinematics.py", "delta_core/industrial/robot.py", "config/robots/paletizador.toml"])
T["cartesiano"] = dict(
    intro="Tres guías perpendiculares: cada motor mueve una coordenada. No hay matemática más simple en robótica, y por eso sirve de **patrón de comparación**: todo lo que en los otros robots es acople, Coriolis o singularidad, aquí no existe.",
    fk=r"""```math
p=\begin{bmatrix}q_1\\q_2\\z_0+q_3\end{bmatrix},\qquad z_0=700\ \text{mm}
```""",
    ik=r"""```math
q_1=x,\qquad q_2=y,\qquad q_3=z-z_0
```

Una sola solución. El método numérico también acierta siempre, desde cualquier punto de partida, porque el problema es lineal.""",
    jac=r"""```math
J=\begin{bmatrix}1&0&0\\0&1&0\\0&0&1\end{bmatrix}
```

Es constante: el elipsoide de velocidad es una esfera en todo el espacio de trabajo y no hay singularidades. Por eso la animación muestra las flechas viajando sin cambiar de tamaño.""",
    dyn=r"""$`M`$ es diagonal y constante, y no hay Coriolis. Prealimentación y par calculado son **la misma ley** en este robot, y se comprueba: dieron el mismo error hasta la centésima en todas las rutinas. La gravedad solo la siente el eje Z.""",
    por="**Modos deslizantes** ganó seis rutinas y **prealimentación** dos. Con un modelo tan simple, lo que queda de error es lo que el modelo no sabe: 30 % más de fricción y 10 % más de masa. El término robusto de los modos deslizantes está hecho para eso.",
    cod=["delta_core/industrial/kinematics.py", "config/robots/cartesiano.toml"])
T["cilindrico"] = dict(
    intro="Un giro de la columna, un avance vertical y otro radial: el robot trabaja en coordenadas cilíndricas. Se usa para cargar máquinas, entrando y saliendo en línea recta.",
    fk=r"""```math
p=\big((r_0+q_3)\cos q_1,\;(r_0+q_3)\sin q_1,\;z_0+q_2\big),\qquad \psi=q_1+q_4
```

con $`r_0=350`$ y $`z_0=150`$ mm.""",
    ik=r"""```math
q_1=\mathrm{atan2}(y,x),\qquad q_2=z-z_0,\qquad q_3=\sqrt{x^2+y^2}-r_0,\qquad q_4=\psi-q_1
```

Cada eje es una coordenada cilíndrica del punto. No hay codos y la solución es única.""",
    jac=r"""Con $`r=r_0+q_3`$:

```math
J=\begin{bmatrix}-r\sin q_1&0&\cos q_1&0\\r\cos q_1&0&\sin q_1&0\\0&1&0&0\end{bmatrix},\qquad |\det J_{123}|=r
```

Solo sería singular con la herramienta sobre la columna, y las cotas lo impiden. El elipsoide crece con $`r`$: a brazo extendido, el mismo giro mueve más la herramienta y también amplifica más el error.""",
    dyn=r"""La inercia del giro crece con el cuadrado de la extensión, $`M_{11}\approx I_0+m(r-r_c)^2`$. Al girar mientras el brazo sale aparece el par de Coriolis $`2m(r-r_c)\dot r\,\dot q_1`$, el mismo efecto por el que un patinador gira más lento al abrir los brazos.""",
    por="**Modos deslizantes** ganó seis rutinas y **prealimentación** dos (paletizado y soldadura). Prealimentación y par calculado dieron casi lo mismo: el acople es menor del 3 % del par, así que recalcular el modelo en cada ciclo no compensa. La mejora de los modos deslizantes viene de absorber la fricción que el modelo no conoce.",
    cod=["delta_core/industrial/kinematics.py", "config/robots/cilindrico.toml"])
T["polar"] = dict(
    intro="Un giro, una elevación y un brazo telescópico: coordenadas esféricas. Es la configuración del Unimate, el primer robot industrial. Llega lejos con pocos ejes, pero el peso del brazo cuelga del motor de elevación.",
    fk=r"""Con $`\rho=\rho_0+q_3`$, $`\rho_0=550`$ mm y el hombro a $`z_c=650`$ mm:

```math
p=\big(\rho\cos q_2\cos q_1,\;\rho\cos q_2\sin q_1,\;z_c-\rho\sin q_2\big)
```""",
    ik=r"""```math
q_1=\mathrm{atan2}(y,x),\qquad q_2=\mathrm{atan2}\big(-(z-z_c),\sqrt{x^2+y^2}\big),\qquad q_3=\sqrt{x^2+y^2+(z-z_c)^2}-\rho_0
```

Cada eje es una coordenada esférica. La solución es única dentro de los límites.""",
    jac=r"""```math
J=\begin{bmatrix}-\rho c_2s_1&-\rho s_2c_1&c_2c_1\\\rho c_2c_1&-\rho s_2s_1&c_2s_1\\0&-\rho c_2&-s_2\end{bmatrix},\qquad |\det J|=\rho^2|\cos q_2|
```

Las tres columnas son siempre perpendiculares entre sí. Es singular solo con el brazo vertical, donde el giro de la base no mueve la herramienta.""",
    dyn=r"""La gravedad es el 61 % del par, la mayor proporción de los siete robots: el motor de elevación sostiene un brazo que además se alarga. Su par es $`g\,m\,(\rho-\rho_c)\cos q_2`$, es decir, cambia con la postura **y** con la extensión.""",
    por="**Modos deslizantes** ganó seis rutinas y **prealimentación** dos. Un control sin modelo tiene que aprender la gravedad con el término integral, y mientras la aprende cae: por eso el PID llegó a 14 mm en el pick & place, el peor valor del estudio después del Delta. Cualquier ley que conozca el peso corrige la mayor parte.",
    cod=["delta_core/industrial/kinematics.py", "config/robots/polar.toml"])


def un(e):
    return "°" if e["unidad"] == "°" else " mm"


def pesos(k):
    """Cuánto mueve la herramienta cada eje (mm por ° o por mm), para saber cuál error importa más."""
    if k == "delta":
        return np.ones(3)
    rb = library.load(k); J = np.linalg.norm(rb.jacobian(ik_analytic(rb, rb.centro, target_R(rb, np.array(0.0)), rb.home))[:3], axis=0); return np.where(rb.mrev, J * 1e3 * np.pi / 180, J)


def analisis(k, ru, q, E, d):
    """Frases a partir de los números de esta rutina."""
    b = next(iter(q.values())); lb = b["ley"]; mx = {l: float(f["max_mm"]) for l, f in q.items()}; S = []
    a = max(E, key=lambda e: float(e["par_pico_pct"])); W = pesos(k); mv = max(E, key=lambda e: float(e["error_pid"]) * W[int(e["eje"]) - 1])

    S.append(f"**Movimiento.** Con PID, el eje que más desvía la herramienta es el {mv['eje']}: se equivoca hasta {es(mv['error_pid'])}{un(mv)}." + (f" El {float(mv['error_por_retraso_pct_pid']):.0f} % de ese error se explica con un retraso de {float(mv['retraso_ms_pid']):.0f} ms." if float(mv["error_por_retraso_pct_pid"]) > 40 and float(mv["retraso_ms_pid"]) > 1 else "") + f" Con {ley(lb)} baja a {es(mv['error_rec'])}{un(mv)}.")
    q0 = [e["eje"] for e in E if float(e["recorrido"]) < (0.5 if e["unidad"] == "°" else 1)]
    if q0:
        S[-1] += f" {'El eje ' + q0[0] + ' casi no se mueve' if len(q0) == 1 else 'Los ejes ' + ', '.join(q0[:-1]) + ' y ' + q0[-1] + ' casi no se mueven'} en esta rutina."
    p = float(a["par_pico_pct"]); s = f"**Par.** El eje {a['eje']} es el más exigido: pico del {p:.0f} % y valor RMS del {float(a['par_rms_pct']):.0f} % de su máximo"
    if a["domina"]:
        s += f"; lo que más pesa en él es {'la ' if a['domina'] in ('inercia propia', 'gravedad', 'fricción') else 'el ' if a['domina'] == 'acople' else ''}{a['domina']} ({float(a['domina_pct']):.0f} %)"
    s += ". " + ("Trabaja cerca del límite: para ir más rápido haría falta más motor." if p > 80 else "Hay margen de motor, así que lo que limita es la precisión." if p < 60 else "Queda poco margen para acelerar más.")
    iv = max(E, key=lambda e: int(e["inversiones"]))
    if int(iv["inversiones"]) >= 4:
        s += f" El eje {iv['eje']} cambia de sentido {iv['inversiones']} veces y en cada cambio la fricción salta de signo: son los escalones de su gráfica."
    S.append(s); o = [l for l in mx if l not in (lb, "pid")]; s2 = min(o, key=lambda l: mx[l]); r = mx[s2] / mx[lb]
    s = f"**Control.** {LEY[lb]} deja {es(mx[lb])} mm de error máximo, {es(mx['pid'] / mx[lb], 1)} veces menos que PID. "
    s += f"La alternativa más precisa es {ley(s2)}, con {es(mx[s2])} mm" + (f": es un poco mejor en error, pero queda detrás al sumar energía, vibración y cómputo." if r < 0.97 else ": en la práctica, un empate." if r < 1.08 else f", un {100 * (r - 1):.0f} % más.")
    if b["cumple"] != "True":
        s += f" **Ninguna ley cumple la tolerancia de {'3' if k == 'delta' else '1'} mm** a esta velocidad: hay que alargar el ciclo."
    S.append(s)
    return S


def pagina(k, P, E, D, cin):
    t = T[k]; RU = [r for r in RUTN if (k, r) in P]; I = "../img/"; o = [f"# {NOM[k]}", "", "[← Artículo](../../README.md) · [Todos los robots](README.md) · [Sección formativa](../aprende/README.md) · [Laboratorio interactivo](../interactivo/index.html)", "", f"![{NOM[k]} haciendo todas las rutinas]({I}anim/{k}_galeria.gif)", "", t["intro"], ""]
    b = {r: next(iter(P[k, r].values())) for r in RU}
    o += [f"**Contenido:** [directa](#1-cinemática-directa) · [inversa](#2-cinemática-inversa) · [jacobiano](#3-jacobiano) · [dinámica](#4-dinámica) · [mejor método por rutina](#5-mejor-método-por-rutina) · [análisis de cada rutina](#6-análisis-de-cada-rutina) · [por qué ganó](#7-por-qué-ganó)", ""]
    o += ["## 1. Cinemática directa", "", "*Dados los ángulos o avances de los ejes, ¿dónde queda la herramienta?*", "", f"![Cinemática directa del {NOM[k]}]({I}anim/{k}_directa.gif)", "", t["fk"], ""]
    o += ["## 2. Cinemática inversa", "", "*Dado el punto al que quiero ir, ¿qué deben hacer los ejes?*", "", f"![Cinemática inversa del {NOM[k]}]({I}anim/{k}_inversa.gif)", "", t["ik"], ""]
    c = {(f["cinematica"], f["semilla"]): f for f in cin if f["robot"] == k}
    if c:
        o += ["Prueba con 300 posturas al azar:", "", "| Método | Encuentra solución | Tiempo mediano |", "|---|---:|---:|"] + [f"| {n} | {es(c[x]['exito_pct'], 0)} % | {es(c[x]['tiempo_us'], 0)} µs |" for n, x in (("Analítica", ("analitica", "lejana")), ("Numérica, arrancando cerca", ("numerica", "cercana")), ("Numérica, arrancando lejos", ("numerica", "lejana")))] + [""]
    o += ["## 3. Jacobiano", "", "*Si muevo un poco cada eje, ¿cuánto y hacia dónde se mueve la herramienta?*", "", f"![Jacobiano del {NOM[k]}]({I}anim/{k}_jacobiano.gif)", "", t["jac"], ""]
    m = {x: 100 * float(np.mean([(D[k][r].get(x) or 0) for r in RU])) for x in ("inercia", "acople", "coriolis", "gravedad", "friccion")}
    o += ["## 4. Dinámica", "", t["dyn"], "", "| Inercia propia | Acople entre ejes | Coriolis y centrífuga | Gravedad | Fricción |", "|---:|---:|---:|---:|---:|", "| " + " | ".join(f"{v:.0f} %" for v in m.values()) + " |", "", "*De qué está hecho el par, en promedio de sus rutinas (valores RMS normalizados).*", ""]
    tol = "3" if k == "delta" else "1"
    o += ["## 5. Mejor método por rutina", "", f"Error **máximo** de la herramienta en mm con cada ley, {'sin carga' if k == 'delta' else 'con un tercio de la carga máxima'}. En negrita, la recomendada. La cinemática recomendada es siempre la **analítica**: da el mismo resultado que la numérica y es más rápida.", "", "| Rutina | Recomendado | PID | Prealim. | Par calc. | Desliz. | MPC | ¿Cumple " + tol + " mm? |", "|---|---|---:|---:|---:|---:|---:|:---:|"]
    for r in RU:
        q = P[k, r]; o.append(f"| [{RUTN[r]}](#{ancla(RUTN[r])}) | {LEY[b[r]['ley']]} | " + " | ".join((f"**{es(q[l]['max_mm'])}**" if l == b[r]["ley"] else es(q[l]["max_mm"])) if l in q else "–" for l in ("pid", "ff", "ctc", "smc", "mpc")) + f" | {'Sí' if b[r]['cumple'] == 'True' else 'No'} |")
    o += ["", "El puntaje combina error RMS, error máximo, energía, vibración y cómputo. Cuando dos leyes casi empatan en error, deciden los otros criterios; el tiempo de cómputo se mide en el equipo donde corre, así que un empate puede resolverse distinto en otro computador.", "", "## 6. Análisis de cada rutina", "", "En cada figura hay una fila por eje: a la izquierda el movimiento, en el centro el error y a la derecha el par como porcentaje del máximo del motor. Abajo, el error de la herramienta con las cinco leyes.", "", "El error del PID tiene dos partes: un **retraso**, proporcional a la velocidad, y la respuesta tardía a un par que no conoce (gravedad, inercia o el empujón de otro eje). Cuando el retraso explica la mayor parte, se indica." if k != "delta" else "El PID del Delta usa el lazo de posición del servo, y casi todo su error es **retraso**: la herramienta pasa por el lugar correcto, pero tarde.", ""]
    for r in RU:
        e = [x for x in E if x["robot"] == k and x["rutina"] == r]; o += [f"### {RUTN[r]}", "", f"![{NOM[k]}, {RUTN[r]}]({I}anim/{k}_{r}.gif)", ""]
        for s in analisis(k, r, P[k, r], e, D[k][r]):
            o += [s, ""]
        o += [f"![Movimiento, error y par de cada eje]({I}estudio/{k}_{r}.png)", "", "<details><summary>Tabla por eje</summary>", "", "| Eje | Recorrido | Velocidad máx. | Error máx. PID | Error máx. recomendado | Par pico | Par RMS |", "|---:|---:|---:|---:|---:|---:|---:|"]
        o += [f"| {x['eje']} | {es(x['recorrido'], 1)}{un(x)} | {es(x['vel_max'], 0)}{un(x)}/s | {es(x['error_pid'])}{un(x)} | {es(x['error_rec'])}{un(x)} | {es(x['par_pico_pct'], 0)} % | {es(x['par_rms_pct'], 0)} % |" for x in e] + ["", "</details>", ""]
    o += ["## 7. Por qué ganó", "", t["por"], "", "## Código y datos", "", "- Código: " + ", ".join(f"[`{c}`](../../{c})" for c in t["cod"]), "- Datos: [`estudio.csv`](../resultados/estudio.csv) y [`estudio_ejes.csv`](../resultados/estudio_ejes.csv)", "", "> Todos los resultados de esta página son de **simulación**" + (". En el robot real, hasta ahora, solo se ha comprobado que el PID sigue bien la trayectoria." if k == "delta" else "; los motores y la fricción de este robot son estimados. No se ha probado en una máquina real."), ""]
    open(os.path.join(OUT, k + ".md"), "w", encoding="utf-8").write("\n".join(o))


def ancla(t):
    import re
    return re.sub(r"[^\w\- ]", "", t.lower()).replace(" ", "-")


def main():
    os.makedirs(OUT, exist_ok=True); P = por_ley(tabla()); E = list(csv.DictReader(open(os.path.join(RES, "estudio_ejes.csv"), encoding="utf-8"))); D = json.load(open(os.path.join(RES, "estudio_descriptores.json"), encoding="utf-8")); cin = list(csv.DictReader(open(os.path.join(RES, "cinematica.csv"), encoding="utf-8")))
    for k in NOM:
        pagina(k, P, E, D, cin)
    o = ["# Los siete robots", "", "[← Artículo](../../README.md)", "", "Cada página tiene la cinemática directa, la inversa y el jacobiano con su animación, el mejor método por rutina y el análisis de movimiento y par de cada eje.", "", "| Robot | Mecanismo | Lo que enseña |", "|---|---|---|"]
    for k, a, b in (("delta", "Paralelo, tres brazos", "Cadenas cerradas: la inversa es fácil y la directa, difícil"), ("antropomorfico_6r", "Seis giros en serie", "Separación de la muñeca, ocho soluciones, tres singularidades"), ("scara", "Dos giros, husillo y giro", "El triángulo de dos barras y el acople entre ejes"), ("paletizador", "Brazo con paralelogramos", "Matriz de transmisión y ángulos absolutos"), ("cartesiano", "Tres avances", "El caso sin acoples ni singularidades"), ("cilindrico", "Giro y dos avances", "Inercia variable y Coriolis"), ("polar", "Dos giros y un avance", "Gravedad que cambia con la postura")):
        o.append(f"| [{NOM[k]}]({k}.md) | {a} | {b} |")
    o += ["", "![Mejor control y error máximo de cada robot y rutina](../img/mapa_metodos.png)", ""]
    open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write("\n".join(o))


if __name__ == "__main__":
    main()
