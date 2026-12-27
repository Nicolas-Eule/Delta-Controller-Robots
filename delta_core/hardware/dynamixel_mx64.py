# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Driver de los tres Dynamixel MX-64 (firmware MX 2.0, Protocolo 2.0).

Usa el SDK oficial de ROBOTIS (pip install dynamixel-sdk) con lectura y
escritura sincronizadas (GroupSyncRead/GroupSyncWrite): un solo paquete para
los tres motores por ciclo. Funciona igual en Windows (adaptador U2D2 o
USB2Dynamixel en COMx) y en la Raspberry Pi 5 (/dev/dynamixel o /dev/ttyUSB0).

Cada lectura síncrona trae, en un solo paquete por motor, las direcciones
124 a 146 de la tabla de control: PWM, corriente, velocidad, posición,
trayectorias del perfil, tensión de entrada y temperatura. Así la telemetría
completa (para el análisis de esfuerzos) no cuesta un ciclo extra del lazo.

IMPORTANTE: los modos de corriente (par calculado, modos deslizantes y MPC)
requieren el firmware MX(2.0). Con el firmware 1.0 solo está disponible el
modo posición (PID del servo).
"""
from __future__ import annotations

import math

import numpy as np

# Tabla de control MX-64 (2.0) - direcciones y tamaños
ADDR = dict(
    operating_mode=(11, 1), current_limit=(38, 2), torque_enable=(64, 1),
    pos_d_gain=(80, 2), pos_i_gain=(82, 2), pos_p_gain=(84, 2),
    goal_current=(102, 2), profile_accel=(108, 4), profile_vel=(112, 4), goal_position=(116, 4),
    present_pwm=(124, 2), present_current=(126, 2), present_velocity=(128, 4), present_position=(132, 4),
    velocity_trajectory=(136, 4), position_trajectory=(140, 4),
    present_voltage=(144, 2), present_temperature=(146, 1),
    model_number=(0, 2), firmware=(6, 1), id=(7, 1), baud_rate=(8, 1), protocol_type=(13, 1),
    temperature_limit=(31, 1), max_voltage=(32, 2), min_voltage=(34, 2), shutdown=(63, 1),
    led=(65, 1), hardware_error=(70, 1),
)
# Bloque de la lectura síncrona: de Present PWM (124) a Present Temperature (146)
READ_START, READ_LEN = 124, 23
MX64_MODEL = 311                     # Model Number del MX-64 con firmware 2.0
PWM_FULL = 885                       # PWM Limit por defecto = 100 %
VOLT_UNIT = 0.1
HW_ERRORS = {0x01: "tensión de entrada", 0x04: "sobretemperatura", 0x08: "encoder",
             0x10: "choque eléctrico", 0x20: "sobrecarga"}
BAUD_CODES = {9600: 0, 57600: 1, 115200: 2, 1_000_000: 3, 2_000_000: 4, 3_000_000: 5, 4_000_000: 6, 4_500_000: 7}


def describe_hw_error(code: int) -> str:
    """Texto de los bits de Hardware Error Status (dir. 70)."""
    if not code:
        return ""
    return ", ".join(t for b, t in HW_ERRORS.items() if code & b) or f"código {code}"


def check_latency_timer(port_name: str):
    """En Linux, devuelve la latencia del FTDI en ms (o None si no aplica).
    Con 16 ms (valor de fábrica) el lazo de 200 Hz es imposible."""
    import os
    try:
        dev = os.path.basename(os.path.realpath(port_name))
        with open(f"/sys/bus/usb-serial/devices/{dev}/latency_timer") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None
MODES = {"current": 0, "velocity": 1, "position": 3, "current_position": 5}
POS_UNIT_DEG = 360.0 / 4096.0
VEL_UNIT_RPM = 0.229
CUR_UNIT_A = 3.36e-3


def _s16(v):
    return v - (1 << 16) if v >= (1 << 15) else v


def _s32(v):
    return v - (1 << 32) if v >= (1 << 31) else v


class MX64Group:
    def __init__(self, port="COM3", baudrate=1_000_000, ids=(1, 2, 3), sign=(1, 1, 1),
                 offset_deg=(0, 0, 0), kt=1.46, current_limit_a=4.0):
        self.port_name, self.baud = port, baudrate
        self.ids = list(ids)
        self.sign = np.asarray(sign, float)
        self.offset = np.radians(offset_deg)
        self.kt = kt
        self.current_limit_a = current_limit_a
        self.mode = None
        self.connected = False
        n = len(self.ids)
        # última telemetría leída (unidades físicas, por motor)
        self.telem = dict(pos_deg=np.zeros(n), vel_rpm=np.zeros(n), current_a=np.zeros(n), pwm_pct=np.zeros(n),
                          voltage_v=np.zeros(n), temp_c=np.zeros(n), hw_error=np.zeros(n, int),
                          pos_traj_deg=np.zeros(n))
        self.hw_error_read_ok = False

    # ------------------------------------------------------------------
    def connect(self):
        try:
            from dynamixel_sdk import (GroupSyncRead, GroupSyncWrite, PacketHandler, PortHandler)
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("Falta el SDK: pip install dynamixel-sdk") from e
        self._GSW = GroupSyncWrite
        self.port = PortHandler(self.port_name)
        self.pkt = PacketHandler(2.0)
        if not self.port.openPort():
            raise RuntimeError(f"No se pudo abrir el puerto {self.port_name}")
        from .portguard import harden
        harden(self.port, self.port_name)                 # uso exclusivo + sin «Port is in use» pegado
        if not self.port.setBaudRate(self.baud):
            raise RuntimeError(f"No se pudo fijar {self.baud} baudios")
        missing = []
        for i in self.ids:
            model, res, err = self.pkt.ping(self.port, i)
            if res != 0:
                missing.append(i)
            elif model != MX64_MODEL:
                print(f"Aviso: el ID {i} reporta el modelo {model} (MX-64 2.0 = {MX64_MODEL})", flush=True)
        if missing:
            self.port.closePort()
            raise RuntimeError(
                f"Los motores ID {missing} no responden en {self.port_name} a {self.baud} baudios con el Protocolo 2.0. "
                "Revise la alimentación de 12 V, el cable daisy-chain y el selector TTL/485 del adaptador, y ejecute "
                "'python rpi/dxl_herramienta.py escanear' para ver qué IDs, baudios y protocolo tienen los motores.")
        self.sync_read = GroupSyncRead(self.port, self.pkt, READ_START, READ_LEN)
        for i in self.ids:
            self.sync_read.addParam(i)
        self.err_read = GroupSyncRead(self.port, self.pkt, *ADDR["hardware_error"])
        for i in self.ids:
            self.err_read.addParam(i)
        self.sw_pos = GroupSyncWrite(self.port, self.pkt, *ADDR["goal_position"])
        self.sw_cur = GroupSyncWrite(self.port, self.pkt, *ADDR["goal_current"])
        self.connected = True

    def close(self):
        if self.connected:
            try:
                self.enable(False)
            finally:
                self.port.closePort()
                self.connected = False

    def _write(self, name, i, value):
        addr, size = ADDR[name]
        fn = {1: self.pkt.write1ByteTxRx, 2: self.pkt.write2ByteTxRx, 4: self.pkt.write4ByteTxRx}[size]
        res, err = fn(self.port, i, addr, int(value) & ((1 << (8 * size)) - 1))[:2]
        if res != 0 or (err & 0x7F) != 0:          # el bit 7 (alerta de hardware) no impide la escritura
            msg = self.pkt.getTxRxResult(res) if res != 0 else self.pkt.getRxPacketError(err)
            raise RuntimeError(f"Error escribiendo {name} en ID {i}: {msg}")

    def enable(self, on: bool):
        if on and self.mode is not None:
            self._hold_current_pose()      # también al reactivar tras un PARO
        for i in self.ids:
            self._write("torque_enable", i, 1 if on else 0)

    def set_mode(self, mode: str):
        """Cambia el modo (requiere torque apagado; se reactiva al final)."""
        if mode == self.mode:
            return
        self.enable(False)
        for i in self.ids:
            self._write("operating_mode", i, MODES[mode])
            if mode in ("current", "current_position"):
                self._write("current_limit", i, int(self.current_limit_a / CUR_UNIT_A))
        self.mode = mode
        self.enable(True)

    def _hold_current_pose(self):
        """Antes de activar el torque, objetivo = estado actual: el motor no salta
        a una posición objetivo vieja ni arranca con corriente residual."""
        if self.mode in ("position", "current_position"):
            if self.sync_read.txRxPacket() == 0:
                self.sw_pos.clearParam()
                for i in self.ids:
                    raw = _s32(self.sync_read.getData(i, ADDR["present_position"][0], 4))
                    self.sw_pos.addParam(i, list(int(raw).to_bytes(4, "little", signed=True)))
                self.sw_pos.txPacket()
        else:
            self.sw_cur.clearParam()
            for i in self.ids:
                self.sw_cur.addParam(i, [0, 0])
            self.sw_cur.txPacket()

    def set_position_gains(self, p=850, i=0, d=0):
        for k in self.ids:
            self._write("pos_p_gain", k, p); self._write("pos_i_gain", k, i); self._write("pos_d_gain", k, d)

    def set_profile(self, vel_rpm=0.0, accel=0):
        for k in self.ids:
            self._write("profile_vel", k, int(vel_rpm / VEL_UNIT_RPM)); self._write("profile_accel", k, accel)

    # ------------------------------------------------------------------
    def raw_to_theta(self, pos):
        return self.sign * (np.radians(np.asarray(pos) * POS_UNIT_DEG) - math.pi) + self.offset

    def theta_to_raw(self, th):
        deg = np.degrees((np.asarray(th) - self.offset) / self.sign + math.pi)
        return np.clip(np.round(deg / POS_UNIT_DEG), 0, 4095).astype(int)

    def read(self):
        """Devuelve (theta [rad], theta_dot [rad/s], par estimado [N m]) y deja
        la telemetría completa de cada motor en self.telem."""
        res = self.sync_read.txRxPacket()
        if res != 0:
            raise RuntimeError(f"Lectura síncrona fallida: {self.pkt.getTxRxResult(res)}")
        pos, vel, cur, pwm, volt, temp, ptraj = [], [], [], [], [], [], []
        g = self.sync_read.getData
        for i in self.ids:
            pos.append(_s32(g(i, ADDR["present_position"][0], 4)))
            vel.append(_s32(g(i, ADDR["present_velocity"][0], 4)))
            cur.append(_s16(g(i, ADDR["present_current"][0], 2)))
            pwm.append(_s16(g(i, ADDR["present_pwm"][0], 2)))
            volt.append(g(i, ADDR["present_voltage"][0], 2))
            temp.append(g(i, ADDR["present_temperature"][0], 1))
            ptraj.append(_s32(g(i, ADDR["position_trajectory"][0], 4)))
        t = self.telem
        t["pos_deg"] = np.asarray(pos) * POS_UNIT_DEG
        t["vel_rpm"] = np.asarray(vel) * VEL_UNIT_RPM
        t["current_a"] = np.asarray(cur) * CUR_UNIT_A
        t["pwm_pct"] = np.asarray(pwm) * 100.0 / PWM_FULL
        t["voltage_v"] = np.asarray(volt) * VOLT_UNIT
        t["temp_c"] = np.asarray(temp, float)
        t["pos_traj_deg"] = np.asarray(ptraj) * POS_UNIT_DEG
        q = self.raw_to_theta(pos)
        qd = self.sign * np.asarray(vel) * VEL_UNIT_RPM * 2 * math.pi / 60
        tau = self.sign * np.asarray(cur) * CUR_UNIT_A * self.kt
        return q, qd, tau

    def write_position(self, theta):
        raw = self.theta_to_raw(theta)
        self.sw_pos.clearParam()
        for i, v in zip(self.ids, raw):
            self.sw_pos.addParam(i, list(int(v).to_bytes(4, "little", signed=True)))
        self.sw_pos.txPacket()

    def write_torque(self, tau):
        cur = np.asarray(tau) / self.kt / self.sign
        cur = np.clip(cur, -self.current_limit_a, self.current_limit_a)
        raw = np.round(cur / CUR_UNIT_A).astype(int)
        self.sw_cur.clearParam()
        for i, v in zip(self.ids, raw):
            self.sw_cur.addParam(i, list(int(v).to_bytes(2, "little", signed=True)))
        self.sw_cur.txPacket()

    def read_hw_errors(self):
        """Lee Hardware Error Status (dir. 70) de los tres motores. Llamar a
        baja frecuencia (p. ej. 1 Hz) y solo fuera del lazo de control."""
        if self.err_read.txRxPacket() == 0:
            self.telem["hw_error"] = np.array([self.err_read.getData(i, *ADDR["hardware_error"]) for i in self.ids], int)
            self.hw_error_read_ok = True
        return self.telem["hw_error"]

    def reboot(self, dxl_id):
        """Reinicia un motor (borra el Hardware Error Status). El torque queda apagado."""
        res, err = self.pkt.reboot(self.port, dxl_id)
        if res != 0:
            raise RuntimeError(f"No se pudo reiniciar el ID {dxl_id}: {self.pkt.getTxRxResult(res)}")
        self.mode = None
