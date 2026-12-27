# Bloque 6. Integración: la celda que decide

[← Bloque 5](5-optimizacion.md) · [Índice](README.md) · [Artículo](../../README.md)

**Los tres pilares juntos.** Este bloque muestra cómo toda la teoría anterior se convierte en un robot que recomienda su propio método, y cómo varios robots distintos se reparten el trabajo.

**Contenido:** [6.1 La idea](#61-la-idea) · [6.2 El agente](#62-dentro-de-cada-robot-de-la-orden-a-la-oferta) · [6.3 La negociación](#63-entre-robots-pedir-ofertas-y-elegir) · [6.4 Arquitectura abierta](#64-por-qué-es-una-arquitectura-abierta) · [6.5 Pruébelo](#65-pruébelo) · [6.6 Límites](#66-lo-que-falta)

---

## 6.1 La idea

En una fábrica tradicional, un ingeniero decide qué robot hace cada tarea y con qué ajustes. Si cambia el producto, hay que volver a decidir. En una **celda flexible** la pregunta se hace al revés: se anuncia la tarea y cada robot responde *si puede, cómo lo haría y qué tan bien le quedaría*.

![Los siete robots en la misma celda](../img/aprende/celda3d.gif)

Es como pedir cotizaciones. Nadie de afuera necesita saber cómo trabaja cada robot por dentro, porque **cada uno conoce su propio modelo**.

---

## 6.2 Dentro de cada robot: de la orden a la oferta

```mermaid
flowchart LR
    A["Orden: rutina, carga, tolerancia"] --> B["Trayectoria"]
    B --> C["Cinemática inversa: analítica y numérica"]
    C -->|no alcanza| X["Oferta: no puedo, y por qué"]
    C --> D["Dinámica: par, fricción, límites"]
    D --> E["Gemelo digital: simula las cinco leyes"]
    E --> F["Puntaje: error, energía, vibración, cómputo"]
    F --> G["Oferta: método, error esperado y razones"]
```

Cada paso usa un bloque de esta sección:

| Paso | Teoría | Bloque |
|---|---|---|
| ¿Llego a todos los puntos? | SE(3), cinemática inversa, jacobiano | [1](1-geometria.md) |
| ¿Qué par necesito? | Newton-Euler, fricción, cadenas cerradas | [2](2-dinamica.md) |
| ¿Cómo me comportaría con cada ley? | Integración numérica, Lyapunov, control | [3](3-estabilidad-y-control.md) |
| ¿Y si el modelo está mal? | Planta distinta del modelo, ruido, observador | [4](4-incertidumbre.md) |
| ¿Cuál me conviene? | Optimización con varios criterios y límites | [5](5-optimizacion.md) |

**El puntaje.** Cada métrica $`m_k`$ se lleva a una escala de 0 a 1 entre las opciones simuladas y se combinan:

```math
S=\sum_kw_k\,\frac{m_k-\min m_k}{\max m_k-\min m_k},\qquad w=\{\text{RMS }0{,}40;\ \text{máx. }0{,}20;\ \text{energía }0{,}15;\ \text{vibración }0{,}15;\ \text{cómputo }0{,}10\}
```

Estos son los pesos de los seis robots industriales; el Delta usa los suyos. Las opciones fuera de tolerancia pasan al final sin importar su puntaje. Los pesos son una **decisión de ingeniería**, no una verdad: con otros pesos puede ganar otra ley, y por eso la aplicación siempre muestra la tabla completa.

**Las razones.** El robot no solo dice qué eligió. Con la composición del par y las métricas arma frases como «el error máximo es 11 veces menor que con PID» o «la gravedad es el 58 % del par: conviene un control que la conozca». Una recomendación sin explicación no se puede revisar.

---

## 6.3 Entre robots: pedir ofertas y elegir

![Mensajes entre el coordinador y los robots](../img/aprende/celda2d.gif)

El esquema se llama **contract net** (R. G. Smith, 1980): anunciar, ofertar, asignar. Los mensajes son texto JSON por MQTT, un protocolo abierto y muy usado en automatización.

```mermaid
sequenceDiagram
    participant C as Coordinador
    participant R1 as Robot A
    participant R2 as Robot B
    C->>R1: celda/todos/orden
    C->>R2: celda/todos/orden
    R1-->>C: celda/robot_a/oferta (viable, 0,22 mm, razones)
    R2-->>C: celda/robot_b/oferta (no viable, motivo)
    Note over C: elige por tiempo, precisión o energía
```

**Ejemplo ejecutado.** Orden: un círculo de 40 mm de radio en 2,5 s, con 0,1 kg y error máximo de 0,3 mm.

| Robot | Responde | Método que recomienda | Error máx. [mm] | Ciclo mínimo de sus motores [s] |
|---|:---:|---|---:|---:|
| Delta | No cumple | Analítico + PID + prealimentación dinámica | 1,28 | 0,50 |
| Antropomórfico 6R | No cumple | Analítica + modos deslizantes | 0,41 | 0,57 |
| SCARA | **Sí** | Analítica + modos deslizantes | 0,23 | 0,52 |
| Paletizador | **Sí** | Analítica + modos deslizantes | 0,22 | 0,65 |
| Cartesiano | **Sí** | Analítica + modos deslizantes | 0,27 | 0,84 |
| Cilíndrico | No cumple | Analítica + modos deslizantes | 0,31 | 0,59 |
| Polar | No cumple | Analítica + modos deslizantes | 0,38 | 0,61 |

Si se busca precisión, la celda asigna el trabajo al robot **paletizador**. Si se busca tiempo, al **SCARA**. El «ciclo mínimo» es el que permitirían sus motores; a esa velocidad el error sería mayor.

Con una tolerancia de 2 mm, en cambio, **los siete** pueden hacerlo. La tolerancia no es un detalle: decide quién participa.

---

## 6.4 Por qué es una arquitectura abierta

- **El mensaje no menciona marcas.** Una orden dice qué hay que hacer, no cómo.
- **Cada robot es un archivo de texto.** Para agregar uno se describen sus ejes, masas y límites en un `.toml` de [`config/robots/`](../../config/robots); no hay que programar.
- **El método es intercambiable.** Una cinemática o una ley nueva entra en la comparación al registrarla, y desde ese momento **todos** los robots la consideran.
- **El protocolo es estándar.** Cualquier programa que hable MQTT puede pedir ofertas: Node-RED, un PLC con pasarela o un tablero web.

---

## 6.5 Pruébelo

Sin red, los siete robots responden la misma orden:

```
python -m delta_core.cell --demo
python -m delta_core.cell --demo --orden '{"rutina": "circulo", "parametros": {"radio": 40, "T": 2.5}, "tolerancia_mm": 0.3}'
```

En PowerShell de Windows, escriba las comillas internas como `\"`.

Con red, cada robot corre en su propio equipo:

```
python -m delta_core.cell --robot scara --broker 192.168.1.10
python -m delta_core.cell --robot delta --broker 192.168.1.10
```

y cualquier cliente publica la orden en `celda/todos/orden` y lee `celda/+/oferta`.

**Ejercicio.** Pida un círculo de 200 mm de radio. ¿Qué responde el Delta y por qué?
<details><summary>Respuesta</summary>

Que no puede, porque hay puntos fuera de su espacio de trabajo. Para él, «no puedo» también es una respuesta útil: la celda sigue con los demás.

</details>

---

## 6.6 Lo que falta

- Las ofertas salen de la **simulación** de cada robot. Los seis industriales no están conectados a máquinas reales, y sus motores y fricción son estimados.
- El coordinador asigna **una** tarea a la vez. Repartir muchas con plazos es un problema de programación de operaciones, más difícil.
- No se revisan **colisiones** entre robots que compartan espacio.
- La oferta de cada robot es tan buena como su modelo. Identificar los parámetros reales ([bloque 4](4-incertidumbre.md#45-identificar-aprender-las-masas-del-propio-robot)) es lo que más la mejoraría.

---

[← Bloque 5](5-optimizacion.md) · [Índice](README.md) · [Artículo](../../README.md)
