# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Driver de los MX-64 con firmware original (Protocolo 1.0).

Misma interfaz que MX64Group (Protocolo 2.0), para que el ejecutor, el
servidor de la Pi y la app no cambien. Diferencias con el firmware 2.0:

 - Lectura: Protocolo 1.0 no tiene Sync Read. Se usa Bulk Read (instrucción
   0x92, solo serie MX) que trae de una vez las direcciones 36 a 69 de cada
   motor: posición, velocidad, carga, tensión, temperatura y corriente. Si el
   motor no la acepta, se cae a una lectura por motor (más lenta).
 - Modo par: Torque Control Mode Enable (70) + Goal Torque (71), en pasos de
   4,5 mA con el bit 10 como sentido. No hay que apagar el torque para
   cambiar de modo.
 - Errores de hardware: vienen en el byte de error de cada respuesta
   (bit 0 tensión, bit 2 sobretemperatura, bit 5 sobrecarga: los mismos bits
   que el Hardware Error Status del firmware 2.0).
 - "Reinicio": el firmware 1.0 no tiene instrucción Reboot. Tras un apagado
   por alarma el motor deja Torque Limit en 0; se restablece escribiéndolo.

Tabla de control: https://emanual.robotis.com/docs/en/dxl/mx/mx-64/
"""
from __future__ import annotations

import math

import numpy as np

ADDR1 = dict(
    model_number=(0, 2), firmware=(2, 1), id=(3, 1), baud_rate=(4, 1), temperature_limit=(11, 1),
    min_voltage=(12, 1), max_voltage=(13, 1), max_torque=(14, 2), shutdown=(18, 1),
    torque_enable=(24, 1), led=(25, 1), d_gain=(26, 1), i_gain=(27, 1), p_gain=(28, 1),
    goal_position=(30, 2), moving_speed=(32, 2), torque_limit=(34, 2),
    present_position=(36, 2), present_speed=(38, 2), present_load=(40, 2),
    present_voltage=(42, 1), present_temperature=(43, 1), moving=(46, 1),
    current=(68, 2), torque_mode=(70, 1), goal_torque=(71, 2), goal_acceleration=(73, 1),
)
READ_START1, READ_LEN1 = 36, 34          # 36..69: posición ... corriente
POS_UNIT_DEG = 360.0 / 4096.0
SPEED_UNIT_RPM = 0.114
LOAD_UNIT_PCT = 0.1
CUR_UNIT_A = 4.5e-3
HW_MASK = 0x01 | 0x04 | 0x20             # tensión, sobretemperatura, sobrecarga
MX64_P1_MODEL = 310


def _signed11(v):
    """Velocidad, carga y par objetivo: bits 0-9 magnitud, bit 10 sentido (1 = CW = negativo)."""
    mag = v & 0x3FF
    return -mag if v & 0x400 else mag


def _to11(v):
    v = int(round(v))
    return (min(abs(v), 1023)) | (0x400 if v < 0 else 0)


class MX64GroupP1:
    protocol = 1.0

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
        self.use_bulk = True
        n = len(self.ids)
        self.telem = dict(pos_deg=np.zeros(n), vel_rpm=np.zeros(n), current_a=np.zeros(n), pwm_pct=np.zeros(n),
                          voltage_v=np.zeros(n), temp_c=np.zeros(n), hw_error=np.zeros(n, int),
                          pos_traj_deg=np.zeros(n))
        self.hw_error_read_ok = False
        self._raw = {}

    # ------------------------------------------------------------------
    def connect(self):
        try:
            from dynamixel_sdk import GroupSyncWrite, PacketHandler, PortHandler
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("Falta el SDK: pip install dynamixel-sdk") from e
        self.port = PortHandler(self.port_name)
        self.pkt = PacketHandler(1.0)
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
            elif model != MX64_P1_MODEL:
                print(f"Aviso: el ID {i} reporta el modelo {model} (MX-64 1.0 = {MX64_P1_MODEL})", flush=True)
        if missing:
            self.port.closePort()
            raise RuntimeError(
                f"Los motores ID {missing} no responden en {self.port_name} a {self.baud} baudios con el Protocolo 1.0. "
                "Revise la alimentación de 12 V y el cable, y ejecute 'python rpi/dxl_herramienta.py escanear'.")
        # Bulk Read hecho a mano: GroupBulkRead de dynamixel-sdk 4.1 falla con el Protocolo 1.0
        self._bulk_param = []
        for i in self.ids:
            self._bulk_param += [READ_LEN1, i, READ_START1]
        self.sw_pos = GroupSyncWrite(self.port, self.pkt, *ADDR1["goal_position"])
        self.sw_tq = GroupSyncWrite(self.port, self.pkt, *ADDR1["goal_torque"])
        try:
            self._bulk_read()
        except RuntimeError:                              # firmware sin Bulk Read: lectura por motor
            self.use_bulk = False
            print("Aviso: los motores no aceptan Bulk Read; se lee motor por motor (lazo más lento)", flush=True)
        for i in self.ids:                                 # restablece el límite de par tras una alarma previa
            mt, res, _ = self.pkt.read2ByteTxRx(self.port, i, ADDR1["max_torque"][0])
            if res == 0:
                self._write("torque_limit", i, mt or 1023)
        self.connected = True

    def close(self):
        if self.connected:
            try:
                self.enable(False)
            finally:
                self.port.closePort()
                self.connected = False

    def _write(self, name, i, value):
        addr, size = ADDR1[name]
        fn = {1: self.pkt.write1ByteTxRx, 2: self.pkt.write2ByteTxRx}[size]
        res, err = fn(self.port, i, addr, int(value) & ((1 << (8 * size)) - 1))[:2]
        if res == -1000:                                  # COMM_PORT_BUSY: bandera pegada; se libera y se reintenta
            from .portguard import unstick
            unstick(self.port)
            res, err = fn(self.port, i, addr, int(value) & ((1 << (8 * size)) - 1))[:2]
        if res != 0 or (err & ~HW_MASK & 0x7F) != 0:      # un error de hardware no impide la escritura
            msg = self.pkt.getTxRxResult(res) if res != 0 else self.pkt.getRxPacketError(err)
            raise RuntimeError(f"Error escribiendo {name} en ID {i}: {msg}")

    def enable(self, on: bool):
        if on and self.mode is not None:
            self._hold_current_pose()
            if self.mode != "position":                    # tras un PARO el motor quedó en modo posición
                self.mode = None
                self.set_mode("current")
                return
        for i in self.ids:
            self._write("torque_enable", i, 1 if on else 0)
            if not on:
                self._write("torque_mode", i, 0)           # después de soltar: sin salto ni par residual

    def set_mode(self, mode: str):
        """'position' o 'current' (modo par). En 1.0 no hace falta apagar el torque."""
        if mode == self.mode:
            return
        if mode in ("current", "current_position"):
            self.sw_tq.clearParam()
            for i in self.ids:
                self.sw_tq.addParam(i, [0, 0])
            self.sw_tq.txPacket()
            for i in self.ids:
                self._write("torque_mode", i, 1)
        else:
            self._hold_current_pose()
            for i in self.ids:
                self._write("torque_mode", i, 0)
        for i in self.ids:
            self._write("torque_enable", i, 1)
        self.mode = mode

    def _hold_current_pose(self):
        try:
            self._read_raw()
        except RuntimeError:
            return
        self.sw_pos.clearParam()
        for i in self.ids:
            p = self._raw[i]["pos"]
            self.sw_pos.addParam(i, [p & 0xFF, (p >> 8) & 0xFF])
        self.sw_pos.txPacket()

    def set_position_gains(self, p=32, i=0, d=0):
        for k in self.ids:
            self._write("p_gain", k, p); self._write("i_gain", k, i); self._write("d_gain", k, d)

    def set_profile(self, vel_rpm=0.0, accel=0):
        for k in self.ids:
            self._write("moving_speed", k, int(vel_rpm / SPEED_UNIT_RPM)); self._write("goal_acceleration", k, accel)

    # ------------------------------------------------------------------
    def raw_to_theta(self, pos):
        return self.sign * (np.radians(np.asarray(pos) * POS_UNIT_DEG) - math.pi) + self.offset

    def theta_to_raw(self, th):
        deg = np.degrees((np.asarray(th) - self.offset) / self.sign + math.pi)
        return np.clip(np.round(deg / POS_UNIT_DEG), 0, 4095).astype(int)

    def _bulk_read(self):
        res = self.pkt.bulkReadTx(self.port, self._bulk_param, len(self._bulk_param))
        if res != 0:
            raise RuntimeError(f"Lectura en bloque fallida: {self.pkt.getTxRxResult(res)}")
        out = {}
        for i in self.ids:
            data, res, err = self.pkt.readRx(self.port, i, READ_LEN1)
            if res != 0:
                raise RuntimeError(f"Lectura en bloque fallida (ID {i}): {self.pkt.getTxRxResult(res)}")
            out[i] = bytes(data)
        return out

    def _read_raw(self):
        from .portguard import unstick
        if unstick(self.port):                            # nadie más usa el bus aquí: una bandera pegada se libera
            print("Aviso: se liberó el puerto (bandera 'Port is in use' pegada)", flush=True)

        def unpack(get):
            return dict(pos=get(36, 2), speed=_signed11(get(38, 2)), load=_signed11(get(40, 2)),
                        volt=get(42, 1), temp=get(43, 1), cur=get(68, 2) - 2048)
        blocks = None
        if self.use_bulk:
            try:
                blocks = self._bulk_read()
                self._bulk_fail = 0
            except RuntimeError:
                # una respuesta perdida no aborta la rutina: se limpia el puerto y se lee motor por motor
                self.port.clearPort()
                self._bulk_fail = getattr(self, "_bulk_fail", 0) + 1
                if self._bulk_fail >= 20:
                    self.use_bulk = False
                    print("Aviso: la lectura en bloque falla seguido; se lee motor por motor", flush=True)
        if blocks is None:
            blocks = {}
            for i in self.ids:
                data, res, err = self.pkt.readTxRx(self.port, i, READ_START1, READ_LEN1)
                if res != 0:
                    raise RuntimeError(f"Lectura del ID {i} fallida: {self.pkt.getTxRxResult(res)}")
                blocks[i] = bytes(data)
        for i, b in blocks.items():
            self._raw[i] = unpack(lambda a, n, b=b: int.from_bytes(b[a - READ_START1:a - READ_START1 + n], "little"))

    def read(self):
        """Devuelve (theta [rad], theta_dot [rad/s], par estimado [N m]) y deja la telemetría en self.telem."""
        self._read_raw()
        r = [self._raw[i] for i in self.ids]
        pos = np.array([x["pos"] for x in r]); spd = np.array([x["speed"] for x in r], float)
        cur = np.array([x["cur"] for x in r], float) * CUR_UNIT_A
        t = self.telem
        t["pos_deg"] = pos * POS_UNIT_DEG
        t["vel_rpm"] = spd * SPEED_UNIT_RPM
        t["current_a"] = cur
        t["pwm_pct"] = np.array([x["load"] for x in r], float) * LOAD_UNIT_PCT   # Present Load (% del par máximo)
        t["voltage_v"] = np.array([x["volt"] for x in r], float) * 0.1
        t["temp_c"] = np.array([x["temp"] for x in r], float)
        t["pos_traj_deg"] = t["pos_deg"].copy()
        q = self.raw_to_theta(pos)
        qd = self.sign * spd * SPEED_UNIT_RPM * 2 * math.pi / 60
        tau = self.sign * cur * self.kt
        return q, qd, tau

    def write_position(self, theta):
        raw = self.theta_to_raw(theta)
        self.sw_pos.clearParam()
        for i, v in zip(self.ids, raw):
            self.sw_pos.addParam(i, [int(v) & 0xFF, (int(v) >> 8) & 0xFF])
        self.sw_pos.txPacket()

    def write_torque(self, tau):
        cur = np.asarray(tau) / self.kt / self.sign
        cur = np.clip(cur, -self.current_limit_a, self.current_limit_a)
        self.sw_tq.clearParam()
        for i, c in zip(self.ids, cur):
            v = _to11(c / CUR_UNIT_A)
            self.sw_tq.addParam(i, [v & 0xFF, (v >> 8) & 0xFF])
        self.sw_tq.txPacket()

    def read_hw_errors(self):
        errs = []
        for i in self.ids:
            _, res, err = self.pkt.read1ByteTxRx(self.port, i, ADDR1["present_temperature"][0])
            errs.append(err & HW_MASK if res == 0 else 0)
        self.telem["hw_error"] = np.array(errs, int)
        self.hw_error_read_ok = True
        return self.telem["hw_error"]

    def reboot(self, dxl_id):
        """Firmware 1.0: restablece Torque Limit (queda en 0 tras una alarma) y deja el torque apagado."""
        self._write("torque_enable", dxl_id, 0)
        mt, res, _ = self.pkt.read2ByteTxRx(self.port, dxl_id, ADDR1["max_torque"][0])
        self._write("torque_limit", dxl_id, mt if res == 0 and mt else 1023)
        self.mode = None
