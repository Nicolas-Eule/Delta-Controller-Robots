# Guía de puesta en marcha: Raspberry Pi 5 + Dynamixel MX-64 + app de escritorio + Node-RED

Delta Controller Robots · Robot Delta

## 0. Cómo queda armado

```
 Node-RED ──MQTT──► App de escritorio (Windows) ──MQTT──► Raspberry Pi 5 ──USB──► Adaptador ROBOTIS ──daisy-chain──► MX-64 ID1 → ID2 → ID3
 (botones de        analiza la rutina, recomienda       lazo de control a 200 Hz,
  rutinas)          el método y la envía                 telemetría, protección térmica
     ▲                    ▲                                     │
     └────────────────────┴──── estado, telemetría, alarmas, esfuerzos ◄───┘
```

- El **broker MQTT (Mosquitto) corre en la Pi**. La app y Node-RED se conectan a `delta-pi.local:1883` (o a la IP de la Pi).
- El **lazo cerrado corre en la Pi**, junto a los motores: la latencia del WiFi no entra en el control. Por la red viajan órdenes, estado (20 Hz) y registros.
- Por cada rutina, la Pi guarda un CSV de 200 Hz en `~/delta_logs` y envía a la app el análisis de esfuerzos; la app lo guarda en `Documentos\Delta Controller Robots\ejecuciones`.

## 1. Lo que necesita

| Elemento | Nota |
|---|---|
| Raspberry Pi 5 (8 GB) con ventilador | Fuente oficial USB-C de 27 W (5 V 5 A). Con una fuente menor la Pi limita la corriente de los USB. |
| Memoria USB de 64 GB | Será el disco del sistema. Se borra por completo al flashear. |
| Adaptador ROBOTIS USB (USB2Dynamixel o U2D2) | **No alimenta los motores.** Solo lleva los datos. |
| Fuente de 12 V para los motores | Mínimo 5 A para pruebas con el par limitado; **10 A recomendado** (cada MX-64 consume hasta 4,1 A en bloqueo). Se conecta con un SMPS2Dynamixel o un U2D2 Power Hub. |
| Cables Dynamixel | 3 pines si los motores son **MX-64T/AT** (TTL), 4 pines si son **MX-64R/AR** (RS-485). |
| Red WiFi WPA2 personal (router del laboratorio o hotspot) | Las redes WPA2-Enterprise (eduroam, red institucional con usuario y clave) no se pueden configurar desde Raspberry Pi Imager. |

**USB2Dynamixel:** ponga el selector en **TTL** para MX-64T o en **RS-485** para MX-64R. El U2D2 tiene los dos conectores y no tiene selector.

## 2. Flashear Raspberry Pi OS en la memoria USB (en Windows)

1. Descargue e instale **Raspberry Pi Imager** desde raspberrypi.com/software.
2. Abra Imager y siga las pestañas:
   - **Device:** Raspberry Pi 5.
   - **OS:** *Raspberry Pi OS (other)* → **Raspberry Pi OS Lite (64-bit)**. Es la versión sin escritorio (Debian 13 «trixie»), y es la recomendada porque la Pi trabaja como servidor. Si prefiere tener escritorio, elija *Raspberry Pi OS (64-bit)*: el resto de la guía es igual.
   - **Storage:** la memoria USB de 64 GB. Revise el tamaño antes de seguir, porque se borra todo lo que tenga.
   - **Customisation:**
     - *Hostname:* `delta-pi`
     - *Localisation:* Bogotá (zona horaria America/Bogota, teclado `es` o `latam`, país del WiFi CO)
     - *User:* un usuario en minúsculas (p. ej. `delta`) y una contraseña
     - *Wi-Fi:* SSID y contraseña de la red del laboratorio
     - *Remote access:* **Enable SSH** con contraseña
   - **Writing:** *Write* → *I understand, erase and write*. Imager escribe y verifica.
3. Saque la memoria de forma segura.

## 3. Primer arranque

1. Sin tarjeta microSD en la Pi, conecte la memoria USB a un puerto **azul** (USB 3).
2. Conecte el adaptador Dynamixel al otro puerto USB.
3. Conecte la fuente de 27 W. El primer arranque tarda 1–2 minutos (expande el sistema y se une al WiFi).

> La Pi 5 arranca desde USB cuando no hay microSD. Si no arranca, conecte un monitor HDMI para ver el mensaje del cargador. Si el cargador es antiguo, en Imager use *Misc utility images → Bootloader → USB Boot*, escríbalo en una microSD, arranque una vez con ella y retírela.

## 4. Entrar a la Pi desde Windows

En PowerShell:
```
ssh delta@delta-pi.local
```
Si `delta-pi.local` no responde, busque la IP de la Pi en el router (dispositivo «delta-pi») y use `ssh delta@192.168.x.y`. Conviene **reservar esa IP en el router (DHCP)** para que no cambie.

Actualice el sistema y el cargador:
```
sudo apt update && sudo apt full-upgrade -y
sudo rpi-eeprom-update -a
sudo reboot
```

## 5. Copiar el proyecto e instalar

Desde PowerShell, en la carpeta donde está `DeltaControllerRobots.zip`:
```
scp DeltaControllerRobots.zip delta@delta-pi.local:~/
```
En la Pi:
```
sudo apt install -y unzip
unzip DeltaControllerRobots.zip && mv delta-controller-robots* DeltaConsciente
cd DeltaConsciente
bash rpi/instalar_rpi.sh
```
El instalador hace seis cosas:
1. Instala Python, numpy y **Mosquitto**.
2. Crea `.venv` con **dynamixel-sdk** y **paho-mqtt**.
3. Agrega su usuario al grupo `dialout` (permiso para el puerto serie) y crea la regla udev que baja la **latencia del FTDI de 16 ms a 1 ms** y crea el enlace fijo **`/dev/dynamixel`**.
4. Abre Mosquitto a la red local (puerto 1883).
5. Instala el servicio `delta`.
6. Comprueba las librerías.

**Cierre la sesión SSH y vuelva a entrar** para que el permiso `dialout` tenga efecto. Luego compruebe:
```
ls -l /dev/dynamixel                                   # -> ttyUSB0
cat /sys/bus/usb-serial/devices/ttyUSB0/latency_timer  # -> 1
```

## 6. Preparar los motores MX-64

De fábrica, todos los MX-64 salen con **ID 1 y 57600 baudios**, así que en cadena chocan. El programa espera **Protocolo 2.0, 1 000 000 baudios e IDs 1, 2, 3**.

### 6.1 Ver qué tienen
Con la fuente de 12 V encendida y los tres motores en cadena:
```
cd ~/DeltaConsciente
.venv/bin/python rpi/dxl_herramienta.py escanear
```
- Si aparecen con **Prot. 1.0** (firmware original), no hay que cambiar nada: deje `protocolo = 1.0` en la sección `[dynamixel]` de `config/delta.toml` (ya viene así). El programa usa Bulk Read, el modo posición y el modo par del firmware 1.0. Con **Prot. 2.0** ponga `protocolo = 2.0`.
- Si no aparece ninguno, revise la fuente de 12 V, el cable y el selector TTL/RS-485.

### 6.2 Asignar IDs (un motor a la vez)
Deje conectado **solo** el motor del brazo 1 (dirección 180°):
```
.venv/bin/python rpi/dxl_herramienta.py --baud 57600 cambiar-baud --id 1 --nuevo-baud 1000000
```
Conecte solo el motor del brazo 2 (300°):
```
.venv/bin/python rpi/dxl_herramienta.py --baud 57600 cambiar-id --id 1 --nuevo 2
.venv/bin/python rpi/dxl_herramienta.py --baud 57600 cambiar-baud --id 2 --nuevo-baud 1000000
```
Igual para el brazo 3 (60°) con `--nuevo 3`. Luego conecte los tres en cadena y vuelva a escanear: deben salir IDs 1, 2 y 3 a 1 000 000 baudios con Prot. 2.0.

Para saber qué motor es cuál: `.venv/bin/python rpi/dxl_herramienta.py led --id 2` hace parpadear el LED del ID 2.

### 6.3 Calibrar el ángulo (signo y offset)
```
.venv/bin/python rpi/dxl_herramienta.py monitor
```
Con el torque apagado, mueva cada brazo a mano:
- Si al **bajar** el brazo la posición **aumenta**, el signo es `1`; si disminuye, es `-1`.
- Lleve los tres brazos a la pose del CAD (**θ = 70°**, con plantilla o goniómetro) y anote la posición `pos_deg` de cada motor. El offset es `70 − signo × (pos_deg − 180)`.

Escriba los valores en `config/delta.toml`, sección `[dynamixel]` (`ids`, `signo`, `offset_deg`), y revise los límites de `[limites]` contra los topes reales.

### 6.4 Brazo de 3 GDL (AX-12A, IDs 7, 8 y 9)

El brazo de la herramienta usa 3 AX-12A en la misma cadena que los MX-64 (Protocolo 1.0, 1 Mbps). La sección `[herramienta_dxl]` de `config/delta.toml` ya los tiene: `ids = [7, 8, 9]` para Giro, Hombro y Codo (**supuesto**: compruébelo encendiendo el LED de cada uno).
```
.venv/bin/python rpi/dxl_herramienta.py led --id 7
```
- Si una articulación gira al revés, ponga `-1` en su `signo`.
- `offset_deg` es el ángulo de la articulación cuando el AX-12A está en el centro (posición 512). Si el brazo queda recto en el centro, déjelo en 0.
- El AX-12A cubre ±150° alrededor del centro; `limites_deg` recorta lo que pida la app.

Cómo se mueve: en la app, **Tarea → Herramienta → «Brazo 3 GDL»** y los deslizadores Giro / Hombro / Codo. Con la app conectada a la Raspberry Pi, cada cambio va a `celda/delta/herramienta` y la Pi lo envía a los AX-12A (también durante una rutina, sin frenar el lazo del Delta). Desde Node-RED: `celda/delta/cmd/herramienta`. **PARO** suelta también el brazo; el siguiente movimiento lo vuelve a activar.

## 7. Probar el servidor

Primero sin motores (gemelo digital):
```
.venv/bin/python rpi/delta_server.py --sim
```
Después con los motores, **con la zona despejada**:
```
.venv/bin/python rpi/delta_server.py
```
Debe decir `Servidor Delta listo (Dynamixel MX-64, motores [1, 2, 3])`. Para dejarlo como servicio que arranca con la Pi:
```
sudo systemctl enable --now delta
journalctl -u delta -f          # ver mensajes (Ctrl+C para salir)
```

## 8. App de escritorio (Windows)

1. `scripts\instalar_windows.bat` y luego `scripts\ejecutar.bat`.
2. Arriba, en **Conexión**, elija **Raspberry Pi 5 (MQTT / Node-RED)**. En **Broker** escriba `delta-pi.local` (o la IP) y pulse **Conectar**. El indicador se pone verde y el robot 3D sigue al real.
3. En **Análisis → Motores y esfuerzos** verá, por motor, el ángulo, la velocidad, la corriente, el par, la carga, el PWM, la tensión, la temperatura y los errores de hardware, con gráficas de temperatura y par. Al terminar cada rutina aparecen los indicadores de esfuerzo:
   - par RMS, pico y **equivalente cúbico** (para estimar la vida del reductor);
   - tiempo por encima del 50 % del par de bloqueo;
   - corriente RMS, pérdidas en el cobre y trabajo mecánico;
   - velocidad pico frente a la de vacío;
   - aumento de temperatura y margen hasta el apagado térmico;
   - tensión mínima y PWM pico.

   El registro completo queda en `Documentos\Delta Controller Robots\ejecuciones\*.csv`.
4. Para que Node-RED pueda lanzar rutinas: **Análisis → Registro → «Aceptar rutinas de Node-RED»**. Con la casilla activa, las rutinas de Node-RED mueven el robot sin diálogo de confirmación.

## 9. Node-RED

Node-RED puede correr en el PC o en la misma Pi.
- **En la Pi:** `bash <(curl -sL https://github.com/node-red/linux-installers/releases/latest/download/install-update-nodered-deb)` y luego `sudo systemctl enable --now nodered.service`. El editor queda en `http://delta-pi.local:1880`.
- **En Windows:** instale Node.js LTS y ejecute `npm install -g --unsafe-perm node-red`, luego `node-red`. El editor queda en `http://localhost:1880`.

Importe `nodered/flujo_delta_celda.json` (Menú → Import) y pulse **Deploy**. El nodo «Broker celda» apunta a `delta-pi.local:1883`; cámbielo por la IP si su red no resuelve nombres `.local`.

El flujo trae:
- **Un botón por rutina:** Pick & Place, Círculo, Hélice, Cuadrado con esquinas, Punto a punto y Puntos XYZ. Cada uno publica en `celda/delta/app/rutina`; la app analiza la rutina, recomienda el método y la envía a la Pi.
- **Respuesta de la app** (`aceptada` / `rechazada` / `terminada` / `fallida`), reenviada a `celda/eventos/delta`.
- **Telemetría de los motores a 1 Hz** en `celda/estado/delta/motores`, con la temperatura máxima en el estado del nodo.
- **Alarmas** de la Pi (temperatura, error de hardware, caídas de tensión), indicador «Pi en línea», Home, PARO y Torque ON.

Ejemplo de orden propia (mm y s):
```json
{"rutina": "circulo", "parametros": {"cx": 0, "cy": 0, "cz": -300, "radio": 60, "T": 2, "vueltas": 1},
 "metodo": "recomendado", "carga_g": 0, "id": "orden-1"}
```
`metodo` también acepta un método fijo: `{"solver": "analitico", "controlador": "pid"}`. Las claves de rutina son `pick_place`, `circulo`, `helice`, `ocho`, `cuadrado`, `p2p` y `puntos`; también se aceptan los nombres visibles, como «Cuadrado con esquinas».

## 10. Seguridad y primeras pruebas

- Empiece con **par limitado** (`par_limite` en `[motor]`, p. ej. 2 N·m) y con el controlador **PID** del servo.
- **PARO:** botón PARO de la app (tecla Esc), inyección PARO de Node-RED o `mosquitto_pub -h delta-pi.local -t celda/delta/cmd/stop -m '{}'`. Todos apagan el torque.
- **Protección térmica** (`[seguridad]`): aviso a 65 °C. A **72 °C** la Pi detiene la rutina y rechaza nuevas hasta bajar de 67 °C. El motor se apaga solo a 80 °C.
- **Error de hardware** (sobrecarga, sobretemperatura, tensión): la Pi detiene la rutina y avisa. Para borrarlo use el botón *Reiniciar motor* de la app o `cmd/reboot {"id": N}`.
- **MPC en la Pi:** en el PC, un ciclo del MPC tarda unos 2,7 ms. El lazo es de 5 ms y la lectura del bus toma 1–2 ms, así que verifique `t_ctrl_us` en el resultado antes de usar MPC con el robot real.

## 11. Problemas frecuentes

| Síntoma | Causa probable y solución |
|---|---|
| `Permission denied: /dev/ttyUSB0` | No cerró la sesión después del instalador (grupo `dialout`). |
| `Los motores ID [..] no responden` | Fuente de 12 V apagada, selector TTL/RS-485 mal puesto, IDs o baudios distintos, o `protocolo` del config distinto al de los motores. Ejecute `escanear`. |
| `latencia del adaptador USB es 16 ms` | Reconecte el adaptador; si persiste, revise `/etc/udev/rules.d/99-dynamixel.rules`. |
| La app no conecta con `delta-pi.local` | Use la IP. Revise que Mosquitto escuche en la red: `sudo ss -ltnp \| grep 1883` debe mostrar `0.0.0.0:1883`. |
| Node-RED dice «Disconnected» | Mismo caso: broker con la IP de la Pi y puerto 1883. |
| La app responde `rechazada: La app no acepta rutinas` | Active «Aceptar rutinas de Node-RED». |
| El lazo no alcanza 200 Hz con el Protocolo 1.0 (aviso de tiempo o error de seguimiento) | Suba `dt` en `[control]` a 0.01 (100 Hz). |
| `Error de seguimiento > 40 mm` | Rutina demasiado rápida para la carga o ganancias por identificar: aumente `T` o use PID. |

## 12. Supuestos que hay que confirmar

- Motores **MX-64T** (TTL, 3 pines). Si son MX-64R, solo cambia el cable y el selector del adaptador.
- **Protocolo 1.0 (confirmado por el escaneo), 1 Mbps, IDs 1/2/3** en el orden de brazos 150°, 270°, 30° (v3.4; antes 180°, 300°, 60°: son los mismos brazos físicos) (el orden de los brazos falta confirmarlo con `led`).
- Fuente de 12 V independiente para los motores.
- **Valores estimados**, para la telemetría simulada y las pérdidas en el cobre: resistencia de bobina de 1,3 Ω y modelo térmico del gemelo. Con el robot real, la temperatura, la tensión y la corriente se leen directamente de los motores.

> El `.zip` es el que se baja del repositorio con **Code → Download ZIP** (o de Releases); aquí se llama `DeltaControllerRobots.zip`. En la Pi la carpeta se sigue llamando `DeltaConsciente` para que el servicio instalado no cambie.

## 13. Instalar o actualizar a Delta Controller Robots (paso a paso)

**Paso 1. Copiar el zip a la Pi.** En Windows abra **PowerShell** (no «bash», que abre WSL) en la carpeta donde descargó el zip:
```
scp DeltaControllerRobots.zip delta@delta-pi.local:~/
```
**Paso 2. Entrar a la Pi:** `ssh delta@delta-pi.local`

**Paso 3. ¿Ya estaba instalado?** Escriba `ls ~/DeltaConsciente`. Si dice *No such file or directory*, siga el paso 4A; si lista archivos, el 4B.

**Paso 4A. Primera instalación:**
```
sudo apt install -y unzip
unzip DeltaControllerRobots.zip && mv delta-controller-robots* DeltaConsciente
cd DeltaConsciente
bash rpi/instalar_rpi.sh
exit
```
Vuelva a entrar con `ssh delta@delta-pi.local` (para el permiso `dialout`) y `cd DeltaConsciente`.

**Paso 4B. Actualizar conservando la calibración:**
```
unzip -o -j DeltaControllerRobots.zip '*/rpi/actualizar_pi.sh' -d ~
bash ~/actualizar_pi.sh ~/DeltaControllerRobots.zip
cd ~/DeltaConsciente
```
Respalda la versión anterior en `~/DeltaConsciente_respaldo_<fecha>`, copia la calibración (IDs, signos, offsets, protocolo, puerto, herramienta y MQTT) y debe terminar con `OK: modelo [150, 270, 30] grados`.

**Paso 5. Comprobar el adaptador:**
```
ls -l /dev/dynamixel                                   # -> ttyUSB0
cat /sys/bus/usb-serial/devices/ttyUSB0/latency_timer  # -> 1
```
**Paso 6. Ver los motores** (fuente de 12 V encendida): `.venv/bin/python rpi/dxl_herramienta.py escanear` → IDs 1, 2, 3 (y 7, 8, 9 si está el brazo 3 GDL), Protocolo 1.0, 1 000 000 baudios.

**Paso 7. Probar sin motores:** `.venv/bin/python rpi/delta_server.py --sim` (Ctrl+C para salir).

**Paso 8. Probar con motores**, zona despejada: `.venv/bin/python rpi/delta_server.py` → *Servidor Delta listo*. Ctrl+C.

**Paso 9. Dejarlo como servicio:**
```
sudo systemctl enable --now delta
journalctl -u delta -f
```
**Paso 10. Conectar la app (Windows):** Conexión → **Raspberry Pi 5 (MQTT / Node-RED)**, Broker `delta-pi.local`, **Conectar**. Active **Torque** y pulse **Home**.

**Paso 11. Comprobar el frente nuevo.** Párese frente a la cara de la estructura que queda entre las caras Izquierda y Derecha. En Tarea → Manual mueva **X +30 mm**: el efector debe ir hacia **su derecha**; con **Y +30 mm**, alejarse de usted. Si no es así, el frente está girado (se cambia con `phi_deg` y `tools/exportar_mallas_cad.py --frente-deg`).

**Paso 12. Probar el modo colaborativo.** Barra de herramientas → **Colaborativo** → **Liberar robot** (sostenga el efector) → lleve la brida y pulse **Guardar punto** (o Espacio) en 3 o 4 posiciones → ajuste tiempos y esperas → **Ejecutar trayectoria**.

**Volver a la versión anterior:** `sudo systemctl stop delta && mv ~/DeltaConsciente ~/DeltaConsciente_v34 && mv ~/DeltaConsciente_respaldo_<fecha> ~/DeltaConsciente && sudo systemctl start delta`.
