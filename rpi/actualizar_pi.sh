#!/usr/bin/env bash
# Actualiza Delta Controller Robots en la Raspberry Pi conservando la calibración.
# Uso (en la Pi):   bash actualizar_pi.sh ~/DeltaControllerRobots.zip
#  1. Detiene el servicio delta (si está activo).
#  2. Renombra ~/DeltaConsciente a ~/DeltaConsciente_respaldo_<fecha> (nada se borra).
#  3. Descomprime la versión nueva en ~/DeltaConsciente y reutiliza el .venv.
#  4. Copia a la configuración nueva la calibración de la vieja: [dynamixel] ids,
#     signo, offset_deg, protocolo, baudios y puerto; [herramienta_dxl]; [mqtt].
#     La geometría (phi_deg, frente nuevo) queda la de la versión nueva.
#  5. Reinstala dependencias, prueba el núcleo y vuelve a arrancar el servicio.
set -e
ZIP="$(readlink -f "${1:?Indique el .zip, p. ej.: bash actualizar_pi.sh ~/DeltaControllerRobots.zip}")"
cd "$HOME"
TS=$(date +%Y%m%d_%H%M)
OLD="$HOME/DeltaConsciente_respaldo_$TS"
WAS_ON=0
if systemctl is-active --quiet delta 2>/dev/null; then WAS_ON=1; echo "== Deteniendo el servicio delta"; sudo systemctl stop delta; fi
command -v unzip >/dev/null || sudo apt-get install -y unzip
if [ -d DeltaConsciente ]; then echo "== Respaldo: $OLD"; mv DeltaConsciente "$OLD"; fi
echo "== Descomprimiendo $ZIP"
TMPD=$(mktemp -d "$HOME/.dcr_XXXX")
unzip -q "$ZIP" -d "$TMPD"
SRC=$(dirname "$(dirname "$(find "$TMPD" -maxdepth 4 -path '*/rpi/delta_server.py' | head -1)")")
[ -f "$SRC/rpi/delta_server.py" ] || { echo "El .zip no contiene la app"; [ -d "$OLD" ] && mv "$OLD" DeltaConsciente; exit 1; }
mv "$SRC" DeltaConsciente; rm -rf "$TMPD"
cd "$HOME/DeltaConsciente"
if [ -d "$OLD/.venv" ]; then mv "$OLD/.venv" .venv; fi
OLDCFG="$OLD/config/delta.toml"; [ -f "$OLDCFG" ] || OLDCFG="$OLD/config/delta_labsir.toml"   # nombre hasta la v3.5
if [ -f "$OLDCFG" ]; then
  echo "== Conservando la calibración de la versión anterior"
  python3 - "$OLDCFG" config/delta.toml <<'PY'
import sys, tomllib
sys.path.insert(0, ".")
from delta_core.design import set_keys
with open(sys.argv[1], "rb") as f:
    old = tomllib.load(f)
with open(sys.argv[2], encoding="utf-8") as f:
    txt = f.read()
keep = {"dynamixel": ["puerto_linux", "baudrate", "protocolo", "ids", "signo", "offset_deg"],
        "herramienta_dxl": ["habilitada", "ids", "signo", "offset_deg", "velocidad_rpm"],
        "mqtt": ["broker", "prefijo"]}
for sec, keys in keep.items():
    vals = {k: old[sec][k] for k in keys if k in old.get(sec, {})}
    if vals:
        txt = set_keys(txt, sec, vals)
        print(f"   [{sec}] " + ", ".join(f"{k} = {v}" for k, v in vals.items()))
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(txt)
PY
fi
if [ -x .venv/bin/python ]; then
  echo "== Actualizando dependencias"
  .venv/bin/pip install -q -r requirements-rpi.txt
else
  echo "== No había .venv: instalación completa"
  bash rpi/instalar_rpi.sh
fi
echo "== Servicio (ruta y usuario)"
sed "s#__DIR__#$(pwd)#g; s#__USER__#${USER}#g" rpi/delta.service | sudo tee /etc/systemd/system/delta.service > /dev/null
sudo systemctl daemon-reload
echo "== Prueba del núcleo"
.venv/bin/python -c "
import sys; sys.path.insert(0, '.')
from delta_core.model import DeltaModel
from delta_core import trajectory
m = DeltaModel.load()
t = trajectory.build('circulo', dt=m.dt, repeticiones=2, velocidad=1.5)
print('OK: modelo', [round(float(x)) for x in __import__('numpy').degrees(m.phi)], 'grados; rutina de prueba', round(t.duration, 2), 's')
"
if [ "$WAS_ON" = 1 ] || systemctl is-enabled --quiet delta 2>/dev/null; then
  sudo systemctl restart delta; echo "== Servicio delta reiniciado. Mensajes: journalctl -u delta -f"
else
  echo "== Servicio no habilitado. Pruebe:  .venv/bin/python rpi/delta_server.py --sim"
fi
echo "Listo. La versión anterior quedó en $OLD (bórrela cuando todo funcione)."
