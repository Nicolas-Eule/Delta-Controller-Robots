#!/usr/bin/env python3
# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Servidor del robot Delta para la Raspberry Pi 5.

Cierra el lazo de control a 200 Hz junto a los motores (la latencia de
Windows y de la red no entran en el lazo) y recibe las órdenes por MQTT
desde la aplicación de Windows, Node-RED o el SCADA de la celda.

Publica a 20 Hz el estado del robot y la telemetría de cada MX-64 (ángulo,
velocidad, corriente, par, PWM, tensión, temperatura y errores de hardware),
vigila la temperatura y, al terminar cada rutina, envía el análisis de
esfuerzos y el registro completo (también queda en CSV en ~/delta_logs).

Herramienta (brazo 3 GDL con AX-12A, sección [herramienta_dxl]): toma los
ángulos de 'herramienta' (lo publica la app, retenido) o de 'cmd/herramienta'
(Node-RED) y los envía en el mismo bus; publica 'herramienta/telemetria' a 1 Hz.

Uso:
    python3 rpi/delta_server.py                 # motores reales (/dev/dynamixel)
    python3 rpi/delta_server.py --sim           # gemelo digital, sin hardware
    python3 rpi/delta_server.py --broker 192.168.1.10 --port /dev/ttyUSB0
"""
import argparse
import os
import sys
import threading
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core import descriptors, executor, stress, trajectory  # noqa: E402
from delta_core.executor import control_log_payload  # noqa: E402
from delta_core.comms import MqttLink  # noqa: E402
from delta_core.hardware.dynamixel_mx64 import check_latency_timer  # noqa: E402
from delta_core.hardware.robots import DynamixelRobot, SimRobot  # noqa: E402
from delta_core.kinematics.analytic import fk_closed  # noqa: E402
from delta_core.model import DeltaModel  # noqa: E402

COMMANDS = ("cmd/run", "cmd/stop", "cmd/home", "cmd/move", "cmd/enable", "cmd/reboot", "cmd/herramienta",
            "herramienta", "cmd/calibrar")


class DeltaServer:
    def __init__(self, m, robot, link, logdir=None):
        self.m, self.robot, self.link = m, robot, link
        self.lock = threading.Lock()          # un solo dueño del bus a la vez
        self.busy = False
        self.stop_event = threading.Event()
        self.last = dict(q=m.home_q.tolist(), p=[0, 0, 0], qd=[0, 0, 0], tau=[0, 0, 0])
        seg = m.raw.get("seguridad", {})
        self.t_warn = float(seg.get("temp_aviso_c", 65.0))
        self.t_stop = float(seg.get("temp_paro_c", 72.0))
        self.v_min = float(seg.get("tension_min_v", 10.5))
        self.hot = False                       # bloqueo térmico con histéresis de 5 °C
        self._alarms = {}                      # motivo -> último envío (evita repetir cada 50 ms)
        self._tool_warned = set()
        self.logdir = logdir or os.path.expanduser("~/delta_logs")
        os.makedirs(self.logdir, exist_ok=True)

    def log(self, txt):
        print(txt, flush=True)
        self.link.publish("log", {"msg": txt, "t": time.time()})

    def alarm(self, nivel, motivo, motor=None, every=10.0):
        now = time.time()
        if now - self._alarms.get(motivo, 0) < every:
            return
        self._alarms[motivo] = now
        self.log(f"ALARMA ({nivel}): {motivo}")
        self.link.publish("alarma", dict(nivel=nivel, motivo=motivo, motor=motor, t=now))

    # ---------------- órdenes ----------------
    def on_message(self, sub, msg):
        try:
            self._dispatch(sub, msg)
        except Exception as e:                # una orden mal formada no tumba el servidor
            self.log(f"Orden {sub} no válida: {e}")

    def _dispatch(self, sub, msg):
        if sub == "cmd/stop":
            self.stop_event.set(); self.log("PARO recibido")
            if not self.busy:
                with self.lock:
                    self.robot.enable(False)
        elif sub == "cmd/run":
            if self.hot:
                self.log("Rutina rechazada: motores demasiado calientes, espere a que se enfríen")
                self.reject("Motores demasiado calientes"); return
            self._spawn(self._run, msg)
        elif sub == "cmd/home":
            self._spawn(self._move, {"p": fk_closed(self.m, self.m.home_q).tolist()})
        elif sub == "cmd/move":
            self._spawn(self._move, msg)
        elif sub == "cmd/enable":
            on = bool(msg.get("on", True))
            with self.lock:
                self.robot.enable(on)
            self.log(f"Torque {'activado' if on else 'desactivado'}")
        elif sub in ("herramienta", "cmd/herramienta"):
            self.tool_order(msg)
        elif sub == "cmd/calibrar":
            self.calibrate(msg)
        elif sub == "cmd/reboot":
            if self.busy:
                self.log("Ocupado: no se reinicia el motor durante una rutina"); return
            with self.lock:
                self.robot.reboot(int(msg["id"]))
            self.log(f"Motor {msg['id']} reiniciado (torque apagado; actívelo de nuevo)")

    def calibrate(self, msg):
        """Calibración guiada desde la app (Delta Controller Robots > Calibrar robot).
        {"accion": "leer"}  -> apaga el torque y publica 'calibracion' {ids, pos_deg}
        {"accion": "guardar", "ids": [..], "signo": [..], "offset_deg": [..]} -> aplica y guarda en el .toml"""
        if self.busy:
            self.log("Ocupado: no se calibra durante una rutina"); return
        if not hasattr(self.robot, "raw_positions_deg"):
            self.link.publish("calibracion", dict(error="El servidor corre en simulación (--sim)")); return
        acc = msg.get("accion", "leer")
        with self.lock:
            if acc == "leer":
                ids, pos = self.robot.raw_positions_deg()
                self.link.publish("calibracion", dict(ids=ids, pos_deg=pos, t=time.time())); return
            ids, signo, off = [int(i) for i in msg["ids"]], [int(s) for s in msg["signo"]], [float(o) for o in msg["offset_deg"]]
            self.robot.apply_calibration(ids, signo, off)
        import shutil
        from delta_core.design import set_keys
        shutil.copy(self.m.path, self.m.path + ".bak")
        with open(self.m.path, encoding="utf-8") as f:
            t = set_keys(f.read(), "dynamixel", dict(ids=ids, signo=signo, offset_deg=off))
        with open(self.m.path, "w", encoding="utf-8") as f:
            f.write(t)
        self.link.publish("calibracion", dict(guardado=True, ids=ids, signo=signo, offset_deg=off, t=time.time()))
        self.log(f"Calibración guardada en {os.path.basename(self.m.path)}: ids={ids} signo={signo} offset={off}")

    def tool_order(self, msg):
        """{"herramienta": "brazo_3gdl", "articulaciones_deg": {"Giro": 0, "Hombro": 30, "Codo": -45}}"""
        tool = self.robot.tool
        if tool is None:
            if "sin" not in self._tool_warned:
                self._tool_warned.add("sin")
                self.log("Orden de herramienta ignorada: no hay [herramienta_dxl] habilitada en la configuración")
            return
        key = msg.get("herramienta", tool.tool_key)
        if key != tool.tool_key:
            if key not in self._tool_warned:
                self._tool_warned.add(key)
                self.log(f"Herramienta '{key}' seleccionada en la app: los AX-12A solo siguen a '{tool.tool_key}'")
            return
        acc = self.robot.queue_tool(msg.get("articulaciones_deg", msg.get("articulaciones", {})))
        if self.hot:                             # el bloqueo térmico no impide mover la herramienta, pero se avisa
            self.alarm("aviso", "Herramienta movida con el bloqueo térmico activo", every=30)
        if acc and not self.busy and self.lock.acquire(timeout=0.05):
            try:                                 # en reposo se envía ya; durante una rutina lo envía el lazo
                self.robot.flush_tool()
            finally:
                self.lock.release()

    def reject(self, motivo, rutina=None):
        """Avisa a la app (y a Node-RED) que una rutina no se ejecutó."""
        self.link.publish("ejecucion", dict(abortada=True, motivo=motivo, rutina=rutina, registro=None, esfuerzo=None))

    def _spawn(self, fn, msg):
        if self.busy:
            self.log("Ocupado: orden ignorada")
            if fn == self._run:
                self.reject("El robot está ocupado")
            return
        self.busy = True                       # se marca aquí para que dos órdenes seguidas no arranquen dos hilos
        self.stop_event.clear()
        threading.Thread(target=fn, args=(msg,), daemon=True).start()

    def _state(self, s):
        self.last.update(q=s["q"], p=s["p"], tau=s["tau"])

    def _move(self, msg):
        try:
            with self.lock:
                self.robot.enable(True)
                executor.move_to(self.m, self.robot, msg["p"], stop_event=self.stop_event, on_state=self._state)
            self.log(f"En posición {np.round(np.array(msg['p']) * 1000, 1)} mm")
        except Exception as e:
            self.log(f"Movimiento abortado: {e}")
        finally:
            self.busy = False

    def _run(self, msg):
        rec, met, err, traj, solver, ctrl, desc = None, None, None, None, None, None, None
        clog = None
        try:
            r = msg.get("rutina", {"kind": "pick_place"})
            if r.get("kind", "pick_place") not in trajectory.ROUTINES:
                raise ValueError(f"rutina desconocida {r.get('kind')!r}")
            params = {k: v for k, v in r.items() if k != "kind"}
            traj = trajectory.build(r.get("kind", "pick_place"), dt=self.m.dt, **params)
            if msg.get("offset_tcp"):                      # rutina definida para el TCP de la herramienta
                traj = trajectory.shift(traj, msg["offset_tcp"])
            payload = float(msg.get("carga", 0.0)); known = bool(msg.get("carga_conocida", True))
            solver, ctrl = msg.get("solver", "analitico"), msg.get("controlador", "pid")
            with self.lock:
                self.robot.enable(True)
                q, _, _ = self.robot.read()
                desc = descriptors.compute(self.m, traj, payload, known, msg.get("tolerancia_mm", 2.0),
                                           msg.get("arranque_frio", False), fk_closed(self.m, q))
                executor.move_to(self.m, self.robot, traj.p[0], stop_event=self.stop_event, on_state=self._state)
                self.log(f"Ejecutando {traj.name} con {solver} + {ctrl}")
                self.robot.start_recording()
                try:
                    met, clog = executor.execute(self.m, self.robot, traj, solver, ctrl,
                                              payload_estimate=float(msg.get("carga_estimada", payload if known else 0.0)),
                                              stop_event=self.stop_event, on_state=self._state,
                                              gains=msg.get("ganancias"))
                finally:
                    rec = self.robot.stop_recording()
        except Exception as e:
            err = str(e)
            self.log(f"Rutina abortada: {e}")
        finally:
            self.busy = False
        esfuerzo = stress.summarize(self.m, rec, ids=self.robot.ids)
        if rec is not None:
            name = time.strftime("%Y%m%d_%H%M%S") + "_" + (traj.params.get("kind", "rutina") if traj else "rutina")
            path = os.path.join(self.logdir, name + ".csv")
            try:
                stress.write_csv(path, rec, self.robot.ids)
            except OSError as e:
                self.log(f"No se pudo guardar {path}: {e}"); path = None
            self.link.publish("ejecucion", dict(nombre=name, archivo_pi=path, abortada=err is not None, motivo=err,
                                                rutina=traj.params if traj else None, solver=solver, controlador=ctrl,
                                                esfuerzo=esfuerzo, registro=stress.decimate(rec, 2)))
        elif err is not None:
            self.reject(err, traj.params if traj else None)
        if esfuerzo:
            for a in esfuerzo["alertas"]:
                self.alarm("aviso", a, every=0)
        if met is not None:
            self.link.publish("result", dict(metricas=met, descriptores=desc, rutina=traj.params,
                                             solver=solver, controlador=ctrl, esfuerzo=esfuerzo,
                                             fuente="real" if self.robot.is_real else "sim-pi",
                                             control_log=control_log_payload(clog)))
            self.log(f"Rutina terminada: error RMS {met['rms_mm']:.2f} mm")

    # ---------------- vigilancia ----------------
    def check_safety(self, telem):
        temps = [t["temp_c"] for t in telem]
        tmax = max(temps); mid = telem[int(np.argmax(temps))]["id"]
        if tmax >= self.t_stop:
            self.hot = True
            if self.busy:
                self.stop_event.set()
            self.alarm("paro", f"Motor {mid} a {tmax:.0f} °C (límite {self.t_stop:.0f} °C): rutina detenida", mid)
        elif tmax >= self.t_warn:
            self.alarm("aviso", f"Motor {mid} a {tmax:.0f} °C", mid, every=30)
        if self.hot and tmax < self.t_stop - 5:
            self.hot = False; self.log(f"Temperatura normal ({tmax:.0f} °C): se aceptan rutinas de nuevo")
        for t in telem:
            if t["error_hw"]:
                if self.busy:
                    self.stop_event.set()
                self.alarm("paro", f"Motor {t['id']} con error de hardware: {t['error_txt']}. "
                                   f"Envíe cmd/reboot {{\"id\": {t['id']}}} para borrarlo", t["id"], every=30)
            if 0 < t["tension_v"] < self.v_min:
                self.alarm("aviso", f"Motor {t['id']}: tensión {t['tension_v']:.1f} V", t["id"], every=30)

    # ---------------- estado periódico ----------------
    def state_tick(self, k=0, hz=20):
        if not self.busy and self.lock.acquire(blocking=False):
            try:
                self.robot.flush_tool()
                q, qd, tau = self.robot.read()
                if k % hz == 0:
                    self.robot.read_hw_errors()          # 1 Hz, fuera del lazo de control
                    if self.robot.tool is not None:
                        self.tool_tick()
                p = fk_closed(self.m, q)
                self.last = dict(q=q.tolist(), p=(p if p is not None else np.zeros(3)).tolist(),
                                 qd=qd.tolist(), tau=tau.tolist())
            except Exception as e:
                self.alarm("aviso", f"Error de lectura: {e}", every=5)
            finally:
                self.lock.release()
        telem = self.robot.telemetry()
        self.check_safety(telem)
        now = time.time()
        self.link.publish("state", dict(self.last, ocupado=self.busy, t=now, bloqueo_termico=self.hot,
                                        modo="real" if self.robot.is_real else "sim"))
        self.link.publish("telemetria", dict(t=now, motores=telem))

    def tool_tick(self):
        """Lee los AX-12A (con el candado tomado) y publica su telemetría."""
        try:
            tel = self.robot.tool_telemetry()
        except Exception as e:
            self.alarm("aviso", f"Error leyendo la herramienta: {e}", every=30); return
        self.link.publish("herramienta/telemetria", dict(t=time.time(), herramienta=self.robot.tool.tool_key,
                                                         motores=tel))
        for t in tel:
            if t.get("error_hw"):
                self.alarm("aviso", f"Herramienta, motor {t['id']}: {t['error_txt']}", t["id"], every=30)
            elif t.get("temp_c") and t["temp_c"] >= self.t_warn:
                self.alarm("aviso", f"Herramienta, motor {t['id']} a {t['temp_c']:.0f} °C", t["id"], every=30)

    def state_loop(self, hz=20):
        k = 0
        while True:
            self.state_tick(k, hz)
            k += 1
            time.sleep(1 / hz)


def serial_port(m, override=None):
    c = m.raw.setdefault("dynamixel", {})
    if override:
        port = override
    else:
        port = c.get("puerto", "/dev/ttyUSB0")
        if os.name != "nt" and port.upper().startswith("COM"):
            port = c.get("puerto_linux", "/dev/dynamixel")
            if not os.path.exists(port):
                port = "/dev/ttyUSB0"
    c["puerto"] = port
    return port


_LOCK = None


def _single_instance():
    """Un solo servidor por Pi: dos servidores pelean por el adaptador y por el cliente MQTT 'delta-rpi'."""
    global _LOCK
    if not sys.platform.startswith("linux"):
        return
    import fcntl
    _LOCK = open(os.path.join("/tmp", "delta-controller-server.lock"), "w")
    try:
        fcntl.flock(_LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Ya hay un servidor Delta corriendo en esta Pi (casi siempre el servicio 'delta').\n"
                 "  Ver su estado:      systemctl status delta\n"
                 "  Ver sus mensajes:   journalctl -u delta -f\n"
                 "  Para usar este manual: sudo systemctl stop delta   (y luego vuelva a lanzarlo)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true", help="usar el gemelo digital en lugar de los motores")
    ap.add_argument("--broker", default=None)
    ap.add_argument("--mqtt-port", type=int, default=None)
    ap.add_argument("--port", default=None, help="puerto serie del adaptador (p. ej. /dev/ttyUSB0)")
    ap.add_argument("--config", default=None)
    ap.add_argument("--logdir", default=None, help="carpeta de los CSV de cada rutina (por defecto ~/delta_logs)")
    a = ap.parse_args()
    _single_instance()
    m = DeltaModel.load(a.config)
    cm = m.raw.get("mqtt", {})
    link = MqttLink(a.broker or cm.get("broker", "localhost"), a.mqtt_port or cm.get("puerto", 1883),
                    cm.get("prefijo", "celda/delta"), client_id="delta-rpi")
    link.set_presence("status")
    if a.sim:
        robot = SimRobot(m)
    else:
        port = serial_port(m, a.port)
        lat = check_latency_timer(port)
        if lat is not None and lat > 1:
            print(f"AVISO: la latencia del adaptador USB es {lat} ms (debe ser 1 ms). "
                  "Reinstale la regla udev de rpi/instalar_rpi.sh y reconecte el adaptador.", flush=True)
        robot = DynamixelRobot(m)
    robot.connect()                           # si falla, systemd reintenta cada 3 s (Restart=on-failure)
    srv = DeltaServer(m, robot, link, a.logdir)
    link.on_message_cb = srv.on_message
    for t in COMMANDS:
        link.subscribe(t)
    link.connect()
    srv.log(f"Servidor Delta listo ({robot.name}, motores {list(robot.ids)}) en {link.host}:{link.port}, "
            f"prefijo '{link.prefix}'")
    if robot.tool is not None:
        srv.log(f"Herramienta '{robot.tool.tool_key}': AX-12A {robot.tool.present} "
                f"({', '.join(robot.tool.names)})")
    try:
        srv.state_loop()
    except KeyboardInterrupt:
        pass
    finally:
        robot.close(); link.close()


if __name__ == "__main__":
    main()
