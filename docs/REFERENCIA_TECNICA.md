# Referencia técnica del Robot Delta

Novedades por versión y detalles de la parte del Delta (geometría, MQTT, herramientas, Raspberry Pi). La visión general, el artículo y el manual están en el [README](../README.md).

### v5.0
- **Recomendación en los siete robots** (`delta_core/industrial/recommend.py`): cada robot simula sus cinemáticas y sus cinco leyes, ordena las opciones y explica por qué. En la aplicación, botón **Recomendar método**.
- **Celda** (`delta_core/cell.py`): cada robot responde una orden con una oferta, por MQTT (`celda/todos/orden`, `celda/<robot>/oferta`) o en un solo equipo con `python -m delta_core.cell --demo`.
- **Estudio** (`tools/estudio.py`): 53 combinaciones de robot y rutina, con figuras por eje, animaciones y una página por robot en `docs/robots/`.
- **Sección formativa** en `docs/aprende/` y **laboratorio interactivo** en `docs/interactivo/`. Para volver a generar el laboratorio: `python tools/exportar_web.py` y, en `tools/web/`, `npm install` y `npm run build`.

### v4.1
- Los seis robots industriales se dibujan con modelos 3D realistas (`app/robot_shapes.py`): carcasas, servomotores, juntas atornilladas, cables, paralelogramos del paletizador, guías lineales del pórtico y herramienta según la rutina. Se generan con las cotas del robot, sin archivos CAD de fabricantes.
- Sombreado propio con brillo distinto para pintura, metal y goma, y bordes suavizados.
- `color = "#rrggbb"` en `config/robots/*.toml` cambia el color de la carcasa.

### v4.0
- La app pasa a llamarse **Delta Controller Robots** y su marca es la letra **D** (`assets/Delta_Icono.svg`). Al abrirla por primera vez copia los datos de la versión anterior.
- Selector **Robot** en el encabezado: Delta y seis robots industriales de otros mecanismos (`delta_core/industrial/`, `config/robots/*.toml`), en simulación.
- La base de conocimiento de fábrica se regeneró con los cinco controladores de la v3.5; las bases existentes se actualizan solas y conservan lo medido en el robot real.
- La configuración del Delta se llama ahora `config/delta.toml`.

## Novedades v3 (Delta Controller Robots)

- **Marca**: `assets/Delta_Icono.svg` (la letra D) es el icono y la marca de la app; en el .exe, `assets/Delta_Icono.ico`.
- **Animación de carga**: un triángulo (el Delta) con un trazo naranja que recorre su contorno y un punto que lo persigue. Se usa como cursor de ocupado y en la barra de estado mientras se conecta, analiza, ejecuta o compara (`app/branding.py`).
- **Paneles plegables** (v3.1: botón «Paneles» cierra o abre todos): Estación, Tarea, Análisis y Editor de rutinas tienen un botón ◀ ▶ ▼ en el título; plegados quedan como un riel delgado con su nombre. El estado se recuerda.
- **Barra de herramientas** (debajo del encabezado): exportar el análisis (CSV o LaTeX .tex), plegar/desplegar cada panel, «Ver rutina» (pliega todo), editor de rutinas, analizar, ejecutar, calibrar, modelo del robot y modelo de herramienta. Se pliega con «« / »» o Ctrl+Shift+B y se oculta en Vista > Barra de herramientas.
- **Editor de rutinas en Python**: una función `rutina()` que devuelve puntos como en «Puntos XYZ» (mm, s), una trayectoria hecha como las preestablecidas (m) o un arreglo N×3. Muestra el código real de cada rutina preestablecida como ejemplo, numeración de líneas, resaltado, sangría automática, verificación de errores (sintaxis, nombres sin definir con pyflakes, ejecución con límite de 10 s) y los botones «Analizar rutina y recomendar» y «Ejecutar rutina». Con la Raspberry Pi la rutina se envía muestreada (kind `muestras`).
- **Calibrar robot** (Robot > Calibrar robot o barra de herramientas): asistente gráfico de `rpi/calibrar.py`. Se habilita solo al conectar el robot real (U2D2 o Raspberry Pi 5); con la Pi usa el tema MQTT `cmd/calibrar` y la respuesta `calibracion`.
- **Modelo del robot**: cotas clave (lado de los triángulos superior e inferior, eslabones, brida, ancho del paralelogramo, orientación, pose del CAD, límites) y mallas STL/OBJ por pieza (fijo, brazo, barra, plataforma). Guarda un `robot.toml` + `robot_mallas.npz` en `Documentos/Delta Controller Robots/modelos/<nombre>` y recarga la ventana. «Volver al modelo de fábrica» restaura el Delta original.
- **Modelo de herramienta**: tipo (ventosa, pinza, muñeca 2 GDL, brazo 3 GDL, otra fija), masa, cotas entre ejes, pinza opcional al final (distancia desde el último GDL, apertura abierta y cerrada) y malla opcional. Se guarda en `Documentos/Delta Controller Robots/herramientas.json` y aparece con ★ en Tarea > Herramienta.

**Formato de los modelos 3D**: use **STL binario** (o OBJ). El STEP es un formato B-Rep: para dibujarlo hay que triangularlo con OpenCascade (paquete de cientos de MB y segundos o minutos por pieza), por eso la app no lo procesa directamente; expórtelo a STL desde el CAD (Inventor: Archivo > Exportar > Formato CAD > STL, unidades mm). GLB/3MF/PLY/STEP solo se leen si está instalado `trimesh` (STEP además `cascadio`).

### v3.1
- **Exportar**: CSV por secciones ([INFORMACIÓN GENERAL], [MODELO DEL ROBOT], [RUTINA], [DESCRIPTORES], [RECOMENDACIÓN], [RANKING], [RESULTADO MEDIDO], [ESFUERZOS], [TRAYECTORIA DEL TCP]) en formato Excel en español (; y coma decimal) o internacional. Informe LaTeX con la plantilla corporativa (portada, control de versiones, índices, marca de agua). Compilar con **pdfLaTeX** dejando junto al .tex `Delta_Marca_Agua.pdf` y `Delta_Icono.pdf` (la app los copia; también están en `assets/latex/`).
- **Barra de herramientas**: «Paneles» cierra todos los paneles o los vuelve a abrir.
- **Visor 3D**: iconos con descripción tras 1 s con el cursor quieto; clic central y arrastrar = mover a los lados y subir/bajar; Shift + flechas = lo mismo con el teclado; rueda = acercar.
- **Visión de máquina** (barra de herramientas > Visión): cámara simulada, USB o imagen; detección por color; calibración cámara-robot por homografía (4+ puntos); comportamientos *Recoger*, *Clasificar por color* e *Inspeccionar*, que generan la rutina en el editor para analizarla o ejecutarla. Requiere `opencv-python`.

### v3.5 – Control real, URDF + PyBullet e identificación
- **Por qué solo el PID seguía bien en el robot**: las otras leyes mandaban par por corriente (modo par del Protocolo 1.0, dir. 70/71). En el MX-64 ese modo tiene un lazo de corriente lento, resolución de 4,5 mA y la fricción del reductor 200:1 sin compensar; además usaban la velocidad que reporta el servo (ruidosa, 0,114 rpm) con ganancias altas (ω_n = 40, φ = 0,05). Con el retardo del bus eso vibra.
- **Control en cascada** (`delta_core/control/`): cada ley calcula el par τ = τ_ff (modelo) + τ_fb (realimentación) y se entrega por el lazo de posición del servo, que actúa como actuador de par: `q_cmd = q + (τ + B_e q̇_ref)/K_s`. Velocidad por observador α-β. Nueva ley **PID + prealimentación dinámica**. Ganancias en `[control]` del .toml y editables en la app; el modo par queda como opción experimental (`via = "par"`).
- **Modelo físico del MX-64** (`delta_core/motor.py`): R, k_t, k_e de la hoja de datos, recta par-velocidad, fuerza contraelectromotriz, firmware de posición y de corriente, retardo y cuantización.
- **URDF + PyBullet** (`delta_core/urdf.py`, `delta_core/physics_pybullet.py`, `assets/urdf/delta.urdf`): paralelogramos con dos barras, cadena cerrada con restricciones punto a punto, motores con el modelo del MX-64. Teoría de control > *Física del gemelo*. Demostración 3D: `python tools/simular_pybullet.py --control ctc`. Instalar con `scripts\instalar_pybullet.bat` (opcional).
- **Teoría de control** (barra de herramientas): ecuación de la ley, ganancias, polos y ancho de banda, comparar vías, gráficas de seguimiento, error, par ff/fb, superficie s y velocidad estimada, con datos del gemelo o del robot real (la Pi envía el registro del lazo).
- **Identificación por mínimos cuadrados** (`delta_core/identification.py`): rigidez del servo K_s y parámetros dinámicos [I_b, m_p, g_brazo, b, τ_c] con la rutina nueva «Excitación (identificación)».
- La cinemática analítica no cambia.

### v3.4.2
- Puntos XYZ / modo colaborativo en «Continuo»: la spline ahora es Hermite monótona (no se pasa de los puntos guardados), así que si los puntos están dentro el camino también. El modo colaborativo revisa el camino completo y el aviso de «Rutina no válida» dice en qué tramo (Pk → Pk+1) se sale y si es por altura o por radio.

### v3.4.1
- Raspberry Pi: un solo servidor a la vez (si el servicio `delta` ya corre, el manual se detiene con un mensaje claro), bloqueo exclusivo del adaptador y recuperación automática del error «Port is in use!» del dynamixel-sdk (`delta_core/hardware/portguard.py`).

### v3.4
- **Ciclos y velocidad en todas las rutinas** (Tarea > Rutina > *Ejecución: ciclos y velocidad*): ciclos de 1 a 200 (si la rutina no termina donde empezó, se agrega un regreso suave al inicio) y control deslizante de velocidad (10 % a 600 %) que reduce el tiempo. Detrás hay un análisis real (`delta_core/feasibility.py`): al escalar el tiempo por 1/k, las velocidades articulares crecen ×k y las aceleraciones ×k²; con la dinámica del modelo, la carga actual y la recta par-velocidad de los MX-64 (85 % de margen) se calcula la velocidad máxima alcanzable y la duración mínima. Si se pide más, el control vuelve al máximo, la etiqueta dice qué motor limita (par o velocidad) y el análisis no deja ejecutar. Node-RED puede mandar `"repeticiones"` y `"velocidad"` (%).
- **Nuevo STEP** (2026-12-10): misma cinemática; la estructura está girada 30°. **Frente** = la cara de la estructura entre las caras Izquierda y Derecha (frente al brazo 2): el marco del robot gira para que mire hacia −Y (X a la derecha, Y hacia el fondo); `phi_deg = [150, 270, 30]`. Visor 3D con vistas Frente, Izquierda, Derecha y Superior. `tools/exportar_mallas_cad.py --frente-deg` permite elegir otra cara.
- **Modo colaborativo** (barra de herramientas > *Colaborativo*, `app/teach.py`): libera el torque, se lleva la brida con la mano y se guardan puntos (botón o barra espaciadora) en una tabla sin límite de filas, con tiempo de movimiento y espera por punto; los tiempos se revisan con el mismo análisis de par y velocidad (celda roja si los motores no alcanzan). Ciclos, guardar/abrir (.json), «Ir al punto» y «Ejecutar trayectoria» (bloquea el robot, pasa a Tarea > Puntos XYZ, analiza y ejecuta).
- Raspberry Pi: `rpi/actualizar_pi.sh` actualiza conservando la calibración (ver docs/GUIA_RASPBERRY_PI.md, sección 13).

### v3.3
- **Instalador de Windows** (Inno Setup 6/7): `scripts\crear_instalador.bat` hace los dos pasos (PyInstaller → `dist\DeltaControllerRobots\`, Inno Setup → `instalador\DeltaControllerRobots_Setup_5.0.0.exe`). El asistente muestra la licencia, pregunta por el acceso directo en el Escritorio, crea un acceso directo en la carpeta de instalación y en el menú Inicio, y al final ofrece «Abrir Delta Controller Robots» junto a Finalizar con el mensaje de agradecimiento y contacto.
- Instalada, la app copia su `.toml` a `Documentos\Delta Controller Robots\config\` (Program Files es de solo lectura) para poder guardar la calibración.
- Informe LaTeX: se usa la frase «Compilador de LaTeX» (pdfLaTeX).
- **Autoría**: la licencia y el aviso de uso se muestran en el instalador; el copyright aparece en el .exe (Propiedades > Detalles) y en Ayuda > Acerca de. `scripts\huella_autoria.bat` genera una huella SHA-256 fechada del código.

### v3.2
- **Cinta de indicadores**: los indicadores (duración, recorrido, velocidad, par, error, energía, cómputo, estado) y la pose son una cinta translúcida sobre el visor 3D; se muestra u oculta en Vista > Cinta de indicadores (Ctrl+I).
- **Editor de rutinas**: nuevo botón «Cargar rutina», que ejecuta rutina() y comprueba que toda la trayectoria quede dentro del espacio de trabajo con la herramienta activa. Si no, muestra los mínimos y máximos por eje del robot y de la rutina, recuerda que el espacio es una semiesfera achatada y ofrece activar «Espacio de trabajo» en Estación. «Ejecutar rutina» solo funciona después de analizar al menos una vez la rutina cargada (con la misma herramienta); luego se puede ejecutar las veces que se quiera.

**Raspberry Pi**: copie también la nueva versión a la Pi (`delta_core/` y `rpi/`) y reinicie el servicio para tener la calibración desde la app y las rutinas por código.


El Robot Delta se construyó en el LabSIR de la Universidad Nacional de Colombia.
Antes de ejecutar una rutina, el programa calcula unos descriptores de la tarea y,
con un meta-modelo, predice cómo se comportaría cada combinación de método de
cinemática y ley de control. Después recomienda al operario la más adecuada y
explica por qué. El operario decide si la acepta o elige otra, y cada ejecución
alimenta la base de conocimiento.

```
 Windows (app/)                         Raspberry Pi 5 (rpi/)                Celda
 ┌─────────────────────────────┐  MQTT  ┌──────────────────────────┐        ┌───────────┐
 │ Rutina → descriptores φ     │◄──────►│ delta_server.py           │◄──────►│ Node-RED  │
 │ Meta-modelo → ranking (1)   │ broker │ lazo de 200 Hz            │  MQTT  │ SCADA/ABB │
 │ Comparativa en gemelo       │        │ planificación + control   │        └───────────┘
 │ Vista 3D, jog, base de con. │        │ 3× MX-64 (USB, Prot. 2.0) │
 └─────────────────────────────┘        └──────────────────────────┘
          └──────── delta_core/  (mismo núcleo Python en ambos lados) ────────┘
```

## Geometría del robot (extraída de `Robot_Delta.stp`)

| Parámetro | Valor | Origen en el CAD |
|---|---|---|
| R (centro → eje del motor) | 63,28 mm | ejes `Eje_Soporte_Eslabon` |
| r (centro → rótula inferior) | 32,49 mm | ejes `Eje_Rotula_Inf` |
| L1 (brazo) | 136,00 mm | eje del motor → `Eje_Rotula_Sup` |
| L2 (antebrazo) | 279,00 mm | `Eje_Rotula_Sup` → `Eje_Rotula_Inf` |
| Pose de ensamble | θ = 70,0° → z = −395,9 mm | |
| Direcciones de los brazos | 180°, 300°, 60° | marco robot: Z arriba |

Para recalcularla: `python tools/extraer_geometria_cad.py Robot_Delta.stp` (requiere `cadquery-ocp`).
Para regenerar la malla de la vista 3D: `python tools/exportar_malla_estatica.py Robot_Delta.stl --origen X Y Z` (requiere `trimesh`).
El modelo reproduce la pose del CAD con un error menor a 0,02 mm (ver `tests/`).

## Métodos (complementos intercambiables)

| Capa | Métodos | Archivo |
|---|---|---|
| Cinemática | Analítico cerrado · Newton-Raphson · Levenberg-Marquardt · PSO-RBF · Híbrido RBF+NR | `delta_core/kinematics/` |
| Control | PID del servo · PID + prealimentación · Par calculado · Modos deslizantes · MPC con restricciones de par | `delta_core/control/` |

- **PSO-RBF:** red de base radial con centros por k-means. PSO ajusta el ancho y la regularización, y los pesos salen por mínimos cuadrados. Se entrena con la solución cerrada y queda en caché en `assets/`.
- **MPC:** trabaja sobre el robot linealizado por realimentación, con previsión de N = 12 pasos y cotas de aceleración derivadas del par del MX-64. Resuelve el QP por gradiente proyectado, sin solver externo, así que corre en la Pi.
- **Dinámica:** modelo de masas concentradas (Codourey). Las masas salen de los volúmenes del CAD con densidad de PLA.
- **Planta del gemelo digital:** usa parámetros de inercia y fricción distintos a los del modelo nominal, para simular la discrepancia de modelo. También incluye la curva par-velocidad del MX-64 y la cuantización del encoder.

## Recomendador (`delta_core/recommender.py`)

1. **Descriptores φ** (`descriptors.py`): velocidad, aceleración y jerk pico; curvatura; κ(J); margen a los límites; par y velocidad requeridos frente a los del MX-64; carga (conocida o no); tolerancia; arranque en frío.
2. **Meta-modelo:** un bosque aleatorio por método y métrica (error, cómputo, energía, jerk, saturación, éxito).
3. **Ecuación (1):** `m* = argmin Σ w_k ŷ_k(m, φ)`, con métricas normalizadas y penalizaciones por tolerancia, fallo de la cinemática o saturación.
4. **Explicación y confianza:** razones derivadas de φ, comparación cuantitativa y novedad de la rutina frente a la base de conocimiento.

En validación cruzada con 160 rutinas simuladas (`tools/benchmark_resumen.py`), el recomendador acierta la mejor de las 25 combinaciones en el **70 %** de los casos (azar: 4 %). Con los controladores actuales, usar siempre analítica + prealimentación da una pérdida media un poco menor (0,024 frente a 0,029). Las cifras de versiones anteriores (81 % y 46 % de mejora) correspondían a otros controladores y a 20 combinaciones.

## Interfaz

Distribución con paneles acoplables (se mueven, se redimensionan o se separan; Vista → Restablecer distribución):
visor 3D central con vistas predefinidas, captura PNG e indicadores de rendimiento; panel **Estación** (árbol de
elementos con visibilidad); panel **Tarea** (rutina y editor de puntos XYZ, recomendación, herramienta, movimiento
manual y barra de ejecución); panel **Análisis** (gráficas de posición, velocidad y aceleración, comparativa de
métodos, base de conocimiento, registro). Tema claro u oscuro (Ctrl+T). El robot se dibuja con las mallas del CAD (sólido 3D) o en modo alámbrico (botón «Sólido 3D» del visor o Ctrl+R); las mallas se regeneran con `python tools/exportar_mallas_cad.py Robot_Delta.stp`. La distribución y el tema se recuerdan.

**Herramientas** (`delta_core/tools.py`): brida, ventosa, pinza paralela, muñeca de 2 GDL y brazo de 3 GDL. Las rutinas
se definen para el TCP; la masa de la herramienta se suma a la carga conocida por el modelo. El estado (vacío, pinza)
y los ángulos de las herramientas articuladas se publican en `celda/delta/herramienta`. El **brazo de 3 GDL** del LabSIR
usa 3 AX-12A (IDs 7, 8, 9) en el mismo bus que los MX-64: la Pi los mueve con esos ángulos (sección `[herramienta_dxl]`
de la configuración, `delta_core/hardware/ax12.py`).

## Instalación

**Windows (aplicación)**, con Python 3.11 o superior:
```
scripts\instalar_windows.bat
scripts\ejecutar.bat              (o: python -m app.main  [--2d si no hay OpenGL])
scripts\construir_exe.bat         (ejecutable portable con PyInstaller)
```

**Raspberry Pi 5:** guía completa en `docs/GUIA_RASPBERRY_PI.md` (flasheo, WiFi, motores, calibración, Node-RED).
```
bash rpi/instalar_rpi.sh                        # paquetes, Mosquitto en red, regla udev, servicio
.venv/bin/python rpi/dxl_herramienta.py escanear  # IDs, baudios y protocolo de los MX-64
.venv/bin/python rpi/delta_server.py --sim      # prueba sin motores
.venv/bin/python rpi/delta_server.py            # motores reales (/dev/dynamixel)
sudo systemctl enable --now delta               # arranque automático
```
Hay un nodo ROS 2 Jazzy opcional en `rpi/ros2_delta_node.py`.

**Node-RED:** importe `nodered/flujo_delta_celda.json` desde Menú → Importar. El flujo publica el estado del robot y de los motores para la celda, traduce las órdenes de la celda y trae un botón por rutina (Pick & Place, Círculo, Hélice, Cuadrado con esquinas, Punto a punto, Puntos XYZ) que la envía a la app de escritorio; la app la analiza, recomienda el método y la manda a la Pi. En la app active Análisis → Registro → «Aceptar rutinas de Node-RED».

### Tópicos MQTT (prefijo `celda/delta`)
| Tópico | Sentido | Contenido |
|---|---|---|
| `cmd/run` | app/celda → Pi | `{"rutina":{"kind":"pick_place",...},"solver":"analitico","controlador":"mpc","carga":0.1,...}` |
| `cmd/stop`, `cmd/home`, `cmd/move`, `cmd/enable` | → Pi | paro, reposo, `{"p":[x,y,z]}`, `{"on":true}` |
| `state` | Pi → todos | q, p, par, ocupado (20 Hz) |
| `result` | Pi → todos | métricas, descriptores y método de la ejecución |
| `recommendation` | app → celda | recomendación vigente con sus razones |
| `telemetria` | Pi → todos | por motor: ángulo, velocidad, corriente, par, carga, PWM, tensión, temperatura, error de hardware (20 Hz) |
| `herramienta` | app → Pi (retenido) | herramienta elegida y `articulaciones_deg` {Giro, Hombro, Codo}; la Pi mueve los AX-12A |
| `cmd/herramienta` | Node-RED → Pi | `{"articulaciones_deg": {"Giro": 0, "Hombro": 30, "Codo": -45}}` |
| `herramienta/telemetria` | Pi → todos | por AX-12A: objetivo, ángulo, velocidad, carga, tensión, temperatura, error (1 Hz) |
| `alarma` | Pi → todos | `{"nivel":"aviso"\|"paro","motivo":...,"motor":id}` (temperatura, error de hardware, tensión, esfuerzos) |
| `ejecucion` | Pi → todos | análisis de esfuerzos y registro completo de la rutina (100 Hz); también queda en CSV en `~/delta_logs` |
| `status` | Pi → todos | `{"online":true\|false}` retenido (última voluntad MQTT) |
| `cmd/reboot` | → Pi | `{"id":2}` reinicia un motor para borrar su error de hardware |
| `app/rutina` | Node-RED → app | `{"rutina":"circulo","parametros":{"radio":60},"metodo":"recomendado","id":"..."}` (mm, s) |
| `app/estado` | app → Node-RED | `aceptada`, `rechazada`, `terminada` o `fallida`, con motivo o métricas |

## Puesta en marcha con el robot real (pendiente)

1. **Firmware:** funciona con el firmware original de los MX-64 (Protocolo 1.0, `protocolo = 1.0`) y con MX(2.0).
2. **Configuración:** en `config/delta.toml`, ajuste `ids`, `signo` y `offset_deg`. Lleve el robot a la pose del CAD (θ = 70°) y fije el offset para que la lectura sea de 70°.
3. **Límites:** revise `q_min_deg`, `q_max_deg`, `rotula_max_deg` y `z_min`/`z_max` contra los topes reales.
4. **Valores estimados que hay que identificar:** la densidad del material (el CAD dice "Genérico"; se asumió PLA), la inercia reflejada del motor, la fricción y las ganancias del PID emulado. Las ejecuciones reales se guardan con fuente `real` en la base de conocimiento; con ellas el meta-modelo se corrige.
5. **Primeras pruebas:** hágalas con el torque limitado (`par_limite`) y la zona despejada. El PARO (tecla Esc) apaga el torque.

## Pruebas
```
python -m pytest -q        # pose del CAD, 5 métodos de cinemática, jacobiano, 4 controladores, ejecutor, MX-64,
                           # órdenes de Node-RED, telemetría y esfuerzos, servidor de la Pi
```
