#!/usr/bin/env bash
# Instalación en la Raspberry Pi 5 (Raspberry Pi OS 64 bits, Debian 13 "trixie" o 12 "bookworm")
# Uso:  bash rpi/instalar_rpi.sh            (desde la carpeta DeltaConsciente)
set -e
cd "$(dirname "$0")/.."
DIR="$(pwd)"
echo "== 1/6 Paquetes del sistema"
sudo apt-get update
sudo apt-get install -y python3-venv python3-numpy python3-pip mosquitto mosquitto-clients

echo "== 2/6 Entorno de Python (.venv) con dynamixel-sdk y paho-mqtt"
python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements-rpi.txt

echo "== 3/6 Acceso al puerto serie y latencia del adaptador"
sudo usermod -aG dialout "$USER"
# FTDI (USB2Dynamixel = 0403:6001, U2D2 = 0403:6014; 0403:0000 = chip con el PID borrado, también funciona): latencia 16 ms -> 1 ms (imprescindible para 200 Hz)
# y enlace fijo /dev/dynamixel aunque cambie el número de ttyUSB.
sudo tee /etc/udev/rules.d/99-dynamixel.rules > /dev/null <<'RULES'
ACTION=="add", SUBSYSTEM=="usb-serial", DRIVER=="ftdi_sio", ATTR{latency_timer}="1"
SUBSYSTEM=="tty", ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6001|6014|0000", SYMLINK+="dynamixel", MODE="0660", GROUP="dialout"
RULES
sudo rm -f /etc/udev/rules.d/99-dynamixel-latency.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=tty --subsystem-match=usb-serial || true

echo "== 4/6 Broker MQTT (Mosquitto) abierto a la red local"
# Mosquitto 2 solo escucha en localhost si no se configura un listener.
sudo tee /etc/mosquitto/conf.d/delta.conf > /dev/null <<'CONF'
# Broker de la celda: la app de Windows y Node-RED se conectan a <IP de la Pi>:1883
listener 1883 0.0.0.0
allow_anonymous true
# Para exigir usuario y clave:  sudo mosquitto_passwd -c /etc/mosquitto/passwd delta
# y cambie la línea anterior por:  allow_anonymous false  +  password_file /etc/mosquitto/passwd
CONF
sudo systemctl enable mosquitto
sudo systemctl restart mosquitto

echo "== 5/6 Servicio de arranque automático (delta.service)"
sed "s#__DIR__#${DIR}#g; s#__USER__#${USER}#g" rpi/delta.service | sudo tee /etc/systemd/system/delta.service > /dev/null
sudo systemctl daemon-reload

echo "== 6/6 Prueba rápida del núcleo"
.venv/bin/python -c "import dynamixel_sdk, paho.mqtt, numpy; print('dynamixel-sdk, paho-mqtt y numpy OK')"

IP=$(hostname -I | awk '{print $1}')
cat <<MSG

Listo. IP de esta Pi: ${IP}   (nombre en la red: $(hostname).local)
IMPORTANTE: cierre la sesión SSH y vuelva a entrar (o reinicie) para que el grupo dialout tenga efecto.

Siguientes pasos:
  ls -l /dev/dynamixel                                   # el adaptador debe aparecer
  cat /sys/bus/usb-serial/devices/ttyUSB0/latency_timer  # debe decir 1
  .venv/bin/python rpi/dxl_herramienta.py escanear       # ver IDs, baudios y protocolo de los motores
  .venv/bin/python rpi/delta_server.py --sim             # prueba sin motores
  .venv/bin/python rpi/delta_server.py                   # motores reales
  sudo systemctl enable --now delta                      # arranque automático con la Pi
  journalctl -u delta -f                                 # ver los mensajes del servicio
MSG
