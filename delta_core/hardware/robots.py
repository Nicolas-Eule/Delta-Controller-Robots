# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Interfaces de robot con la misma API para el ejecutor:
 - SimRobot: gemelo digital (planta con discrepancia de modelo).
 - DynamixelRobot: motores reales por USB (U2D2 / USB2Dynamixel), desde Windows o la Pi.

Además de read()/write(), ambas ofrecen:
 - telemetry(): estado físico de cada motor (posición, velocidad, corriente,
   par, PWM, tensión, temperatura y errores de hardware).
 - start_recording()/stop_recording(): registro de cada muestra del lazo para
   el análisis de esfuerzos (delta_core/stress.py).
 - queue_tool()/flush_tool()/tool_telemetry(): articulaciones de la herramienta
   (AX-12A del brazo 3 GDL, sección [herramienta_dxl]). El objetivo se guarda y
   se envía en el siguiente ciclo de escritura, sin frenar el lazo del Delta.
"""
from __future__ import annotations

import math
import os
import time

import numpy as np

from .dynamixel_mx64 import MX64Group, describe_hw_error
from .dynamixel_mx64_p1 import MX64GroupP1
from . import ax12

REC_FIELDS = ("t", "q", "qd", "tau", "current_a", "pwm_pct", "voltage_v", "temp_c")


class RobotInterface:
    is_real = False
    name = "base"
    ids = (1, 2, 3)

    def __init__(self):
        self._rec = None
        self._t0 = 0.0
        self.tool = None
        self._tool_pending = False

    def connect(self): ...
    def close(self): ...
    def enable(self, on: bool): ...
    def set_mode(self, mode: str): ...
    def read(self): raise NotImplementedError
    def write(self, mode: str, cmd): raise NotImplementedError
    def read_hw_errors(self): return np.zeros(3, int)
    def reboot(self, dxl_id): ...

    # ---------------------------------------------------------------- herramienta
    def queue_tool(self, articulaciones):
        """Guarda el objetivo de la herramienta ({nombre: grados}); devuelve lo aceptado (None sin herramienta)."""
        if self.tool is None:
            return None
        acc = self.tool.set_goal(articulaciones)
        self._tool_pending = self._tool_pending or bool(acc)
        return acc

    def flush_tool(self):
        """Envía el objetivo pendiente (llamar con el bus libre: lo hace write() y el servidor en reposo)."""
        if self.tool is not None and self._tool_pending:
            self._tool_pending = False
            return self.tool.write_goal()
        return False

    def tool_telemetry(self):
        return self.tool.read() if self.tool is not None else []

    # ---------------------------------------------------------------- telemetría
    def _telem_arrays(self):
        raise NotImplementedError

    def telemetry(self):
        """Lista con un diccionario por motor (unidades físicas)."""
        t = self._telem_arrays()
        out = []
        for k, i in enumerate(self.ids):
            e = int(t["hw_error"][k])
            out.append(dict(id=int(i), q_deg=float(np.degrees(t["q"][k])), w_rpm=float(t["qd"][k] * 60 / (2 * math.pi)),
                            corriente_a=float(t["current_a"][k]), par_nm=float(t["tau"][k]),
                            carga_pct=float(t["load_pct"][k]), pwm_pct=float(t["pwm_pct"][k]),
                            tension_v=float(t["voltage_v"][k]), temp_c=float(t["temp_c"][k]),
                            error_hw=e, error_txt=describe_hw_error(e)))
        return out

    # ---------------------------------------------------------------- registro
    def start_recording(self):
        self._rec = {k: [] for k in REC_FIELDS}
        self._t0 = time.perf_counter()

    def stop_recording(self):
        rec, self._rec = self._rec, None
        if not rec or not rec["t"]:
            return None
        return {k: np.asarray(v, float) for k, v in rec.items()}

    def _now(self, n):
        return time.perf_counter() - self._t0

    def _record(self):
        if self._rec is None:
            return
        t = self._telem_arrays()
        r = self._rec
        r["t"].append(self._now(len(r["t"])))
        for k in REC_FIELDS[1:]:
            r[k].append(np.array(t[k], float))


class SimRobot(RobotInterface):
    """Gemelo digital. La corriente sale del par aplicado y la temperatura de
    un modelo térmico de primer orden (parámetros ESTIMADOS, solo para probar
    la cadena de telemetría sin hardware)."""
    name = "Gemelo digital"
    R_BOBINA = 1.3          # ohm (ESTIMADO)
    R_TERM = 8.0            # K/W (ESTIMADO)
    TAU_TERM = 300.0        # s (ESTIMADO)

    def __init__(self, model, payload=0.0, q0=None):
        super().__init__()
        self.m = model
        self.payload = payload
        self.plant = self._make_plant(None, payload, q0)
        self.enabled = True
        self.tau = np.zeros(3)
        self.temp = np.full(3, 28.0)
        self._t_last = time.perf_counter()
        self.tool = ax12.from_config(model, sim=True)

    def _make_plant(self, kind, payload, q0):
        from ..benchmark import make_plant
        return make_plant(self.m, payload, q0, kind)

    @property
    def plant_kind(self):
        return "pybullet" if type(self.plant).__name__ == "PyBulletPlant" else "modelo"

    def set_plant(self, kind):
        """Cambia la física del gemelo ('modelo' o 'pybullet') conservando la pose."""
        q = self.plant.q.copy()
        old = self.plant
        self.plant = self._make_plant(kind, self.payload, q)
        if old is not self.plant and hasattr(old, "close"):
            old.close()
        return self.plant_kind

    def set_payload(self, payload):
        self.payload = payload
        self.plant.set_payload(payload)

    def _now(self, n):
        return n * self.m.dt            # el gemelo no corre en tiempo real: tiempo simulado

    def set_mode(self, mode):
        self.plant.mode = "position" if mode == "position" else "current"

    def enable(self, on):
        self.enabled = on

    def read(self):
        q, qd = self.plant.measure()
        self._q, self._qd = q, qd
        now = time.perf_counter(); dt = min(now - self._t_last, 0.1); self._t_last = now
        i = np.abs(self.plant.tau_applied) / self.m.kt
        p_loss = i ** 2 * self.R_BOBINA
        self.temp += dt / self.TAU_TERM * (28.0 + p_loss * self.R_TERM - self.temp)
        self._record()
        return q, qd, self.plant.tau_applied.copy()

    def _telem_arrays(self):
        q = getattr(self, "_q", self.plant.q); qd = getattr(self, "_qd", self.plant.qd)
        tau = self.plant.tau_applied
        i = tau / self.m.kt
        return dict(q=q, qd=qd, tau=tau, current_a=i, load_pct=100 * tau / self.m.tau_stall,
                    pwm_pct=np.clip(100 * (i * self.R_BOBINA + 12.0 * qd / self.m.w_noload) / 12.0, -100, 100),
                    voltage_v=np.full(3, 12.0), temp_c=self.temp.copy(), hw_error=np.zeros(3, int))

    def write(self, mode, cmd):
        self.set_mode(mode)
        if not self.enabled:
            cmd = np.zeros(3) if mode != "position" else self.plant.q
        self.plant.step(np.asarray(cmd, float), self.m.dt, self.m.substeps)
        self.flush_tool()

    @property
    def true_q(self):
        return self.plant.q.copy()


class DynamixelRobot(RobotInterface):
    is_real = True
    name = "Dynamixel MX-64"

    def __init__(self, model):
        super().__init__()
        c = model.raw.get("dynamixel", {})
        self.m = model
        self.ids = tuple(c.get("ids", [1, 2, 3]))
        port = c.get("puerto", "COM3")
        if os.name != "nt" and port.upper().startswith("COM"):        # misma configuración en Windows y en la Pi
            port = c.get("puerto_linux", "/dev/dynamixel")
            if not os.path.exists(port):
                port = "/dev/ttyUSB0"
        group = MX64GroupP1 if float(c.get("protocolo", 2.0)) < 1.5 else MX64Group
        self.bus = group(port, c.get("baudrate", 1_000_000), self.ids,
                             c.get("signo", [1, 1, 1]), c.get("offset_deg", [0, 0, 0]), kt=model.kt,
                             current_limit_a=min(model.tau_lim / model.kt, 4.0))
        self._last = (np.zeros(3), np.zeros(3), np.zeros(3))
        self.tool = ax12.from_config(model)

    def connect(self):
        self.bus.connect()
        self.bus.set_mode("position")
        if self.tool is not None:              # AX-12A en el mismo bus (siempre Protocolo 1.0)
            try:
                self.tool.attach(self.bus.port, self.bus.pkt if getattr(self.bus, "protocol", 2.0) < 1.5 else None)
            except Exception as e:
                print(f"Aviso: no se pudo iniciar la herramienta: {e}", flush=True)
                self.tool = None

    def close(self):
        if self.tool is not None:
            try:
                self.tool.enable(False)
            except Exception:
                pass
        self.bus.close()

    def enable(self, on):
        self.bus.enable(on)
        if not on and self.tool is not None:   # paro: también suelta la herramienta
            self.tool.enable(False)

    def set_mode(self, mode):
        self.bus.set_mode("position" if mode == "position" else "current")

    MAX_READ_FAILS = 5          # lecturas perdidas seguidas que se toleran (5 ms cada una en el lazo)

    def read(self):
        try:
            self._last = self.bus.read()
            self._fails = 0
        except RuntimeError:
            # una respuesta perdida por ruido en el bus no aborta la rutina: se repite la última muestra
            self._fails = getattr(self, "_fails", 0) + 1
            self.read_errors = getattr(self, "read_errors", 0) + 1
            try:
                self.bus.port.clearPort()
            except Exception:
                pass
            if self._fails > self.MAX_READ_FAILS:
                raise
        self._record()
        return self._last

    def read_hw_errors(self):
        return self.bus.read_hw_errors()

    # ---------------- calibración (app: Robot > Calibrar; Pi: cmd/calibrar)
    def raw_positions_deg(self):
        """(ids, posición cruda 0-360° de cada motor). Apaga el torque para mover los brazos a mano."""
        self.bus.enable(False)
        for _ in range(5):
            try:
                self.bus.read()
                return list(self.bus.ids), [float(x) for x in self.bus.telem["pos_deg"]]
            except RuntimeError:
                self.bus.port.clearPort()
        raise RuntimeError("Los motores no responden")

    def apply_calibration(self, ids, signo, offset_deg):
        """Aplica ids (orden de brazos), signo y offset sin reconectar."""
        if sorted(ids) != sorted(self.bus.ids):
            raise ValueError(f"Los IDs {ids} no son los del bus {self.bus.ids}")
        self.bus.ids = list(ids); self.ids = tuple(ids)
        self.bus.sign = np.asarray(signo, float); self.bus.offset = np.radians(offset_deg)

    def reboot(self, dxl_id):
        self.bus.reboot(dxl_id)

    def _telem_arrays(self):
        q, qd, tau = self._last
        t = self.bus.telem
        return dict(q=q, qd=qd, tau=tau, current_a=self.bus.sign * t["current_a"],
                    load_pct=100 * tau / self.m.tau_stall, pwm_pct=self.bus.sign * t["pwm_pct"],
                    voltage_v=t["voltage_v"], temp_c=t["temp_c"], hw_error=t["hw_error"])

    def write(self, mode, cmd):
        if mode == "position":
            if self.bus.mode != "position":
                self.bus.set_mode("position")
            self.bus.write_position(np.clip(cmd, self.m.q_min, self.m.q_max))
        else:
            if self.bus.mode != "current":
                self.bus.set_mode("current")
            self.bus.write_torque(np.clip(cmd, -self.m.tau_lim, self.m.tau_lim))
        self.flush_tool()
