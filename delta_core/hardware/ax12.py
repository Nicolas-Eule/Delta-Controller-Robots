# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Motores AX-12A de la herramienta (brazo 3 GDL) en el mismo bus que los MX-64.

Los AX-12A solo hablan el Protocolo 1.0. Comparten el puerto serie con los
MX-64: este driver no abre el puerto, usa el del grupo de motores del Delta
(o uno propio en las pruebas). Así un solo dueño del bus (el candado del
servidor) ordena todas las transacciones.

Tabla de control AX-12A: https://emanual.robotis.com/docs/en/dxl/ax/ax-12a/
 - Goal Position (30, 2 bytes): 0..1023 sobre 300°, 512 = centro.
 - Moving Speed (32, 2 bytes): 0.111 rpm por unidad (0 = máxima, sin control).
 - Present Position/Speed/Load (36/38/40), Voltage (42), Temperature (43).

Convención: ángulo de la articulación = signo * (pos - 512) * 300/1023 + offset.
"""
from __future__ import annotations

AX_MODEL = 12
DEG_PER_UNIT = 300.0 / 1023.0
RPM_PER_UNIT = 0.111
ADDR_TORQUE, ADDR_LED, ADDR_GOAL, ADDR_PRESENT = 24, 25, 30, 36
PRESENT_LEN = 8                                   # 36..43
HW_MASK = 0x01 | 0x04 | 0x20                       # tensión, sobretemperatura, sobrecarga
HW_TXT = {0x01: "tensión fuera de rango", 0x04: "sobretemperatura", 0x20: "sobrecarga"}


def _signed11(v):
    mag = v & 0x3FF
    return -mag if v & 0x400 else mag


def describe(err):
    return ", ".join(t for b, t in HW_TXT.items() if err & b)


class AX12Chain:
    """Articulaciones de la herramienta movidas por AX-12A (Protocolo 1.0)."""

    def __init__(self, ids=(7, 8, 9), names=("Giro", "Hombro", "Codo"), sign=(1, 1, 1),
                 offset_deg=(0, 0, 0), speed_rpm=30.0, limits_deg=None, tool_key="brazo_3gdl"):
        self.ids = [int(i) for i in ids]
        self.names = list(names)[:len(self.ids)]
        self.sign = [float(s) for s in sign]
        self.offset = [float(o) for o in offset_deg]
        self.speed_raw = max(1, min(1023, int(round(float(speed_rpm) / RPM_PER_UNIT))))
        lim = limits_deg or [[-150, 150]] * len(self.ids)
        self.limits = [(max(-150.0, float(a)), min(150.0, float(b))) for a, b in lim]
        self.tool_key = tool_key
        self.present = []                          # IDs que respondieron al ping
        self.enabled = False
        self.goal_deg = [None] * len(self.ids)
        self.telem = [dict(id=i, articulacion=n, objetivo_deg=None, angulo_deg=None, vel_rpm=None,
                           carga_pct=None, tension_v=None, temp_c=None, error_hw=0, error_txt="", responde=False)
                      for i, n in zip(self.ids, self.names)]
        self.port = self.pkt = None

    # ------------------------------------------------------------------ bus
    def attach(self, port, pkt=None):
        """Usa el puerto ya abierto por el grupo de los MX-64."""
        if pkt is None:
            from dynamixel_sdk import PacketHandler
            pkt = PacketHandler(1.0)
        self.port, self.pkt = port, pkt
        self.present = []
        for i in self.ids:
            model, res, _ = self.pkt.ping(self.port, i)
            if res == 0:
                self.present.append(i)
                if model != AX_MODEL:
                    print(f"Aviso: el ID {i} de la herramienta reporta el modelo {model} (AX-12A = {AX_MODEL})", flush=True)
        missing = [i for i in self.ids if i not in self.present]
        if missing:
            print(f"Aviso: los motores de la herramienta ID {missing} no responden; se ignoran", flush=True)
        for t in self.telem:
            t["responde"] = t["id"] in self.present
        return self.present

    def deg_to_raw(self, k, deg):
        lo, hi = self.limits[k]
        deg = min(hi, max(lo, float(deg)))
        raw = 512 + self.sign[k] * (deg - self.offset[k]) / DEG_PER_UNIT
        return int(min(1023, max(0, round(raw))))

    def raw_to_deg(self, k, raw):
        return self.sign[k] * (raw - 512) * DEG_PER_UNIT + self.offset[k]

    def set_goal(self, articulaciones):
        """articulaciones: {nombre: grados} o lista en el orden de los IDs. Devuelve los grados aceptados."""
        if isinstance(articulaciones, dict):
            vals = [articulaciones.get(n) for n in self.names]
        else:
            vals = list(articulaciones) + [None] * len(self.ids)
        out = {}
        for k, v in enumerate(vals[:len(self.ids)]):
            if v is not None:
                lo, hi = self.limits[k]
                self.goal_deg[k] = min(hi, max(lo, float(v)))
                out[self.names[k]] = self.goal_deg[k]
        return out

    def enable(self, on):
        if self.port is None:
            return
        for i in self.present:
            self.pkt.write1ByteTxRx(self.port, i, ADDR_TORQUE, 1 if on else 0)
        self.enabled = bool(on) and bool(self.present)

    def write_goal(self):
        """Envía los objetivos pendientes en un solo Sync Write (posición + velocidad), sin esperar respuesta."""
        if self.port is None or not self.present:
            return False
        from dynamixel_sdk import GroupSyncWrite
        if not self.enabled:
            self.enable(True)
        sw = GroupSyncWrite(self.port, self.pkt, ADDR_GOAL, 4)
        n = 0
        for k, i in enumerate(self.ids):
            if i in self.present and self.goal_deg[k] is not None:
                p, s = self.deg_to_raw(k, self.goal_deg[k]), self.speed_raw
                sw.addParam(i, [p & 0xFF, p >> 8, s & 0xFF, s >> 8])
                n += 1
        if n:
            sw.txPacket()
        return n > 0

    def read(self):
        """Lee posición, velocidad, carga, tensión y temperatura (una transacción por motor: hacerlo a 1 Hz)."""
        if self.port is None:
            return self.telem
        for k, (i, t) in enumerate(zip(self.ids, self.telem)):
            t["objetivo_deg"] = None if self.goal_deg[k] is None else round(self.goal_deg[k], 1)
            if i not in self.present:
                continue
            data, res, err = self.pkt.readTxRx(self.port, i, ADDR_PRESENT, PRESENT_LEN)
            t["responde"] = res == 0
            if res != 0:
                continue
            b = bytes(data)
            g = lambda a, n: int.from_bytes(b[a - ADDR_PRESENT:a - ADDR_PRESENT + n], "little")  # noqa: E731
            t["angulo_deg"] = round(self.raw_to_deg(k, g(36, 2)), 1)
            t["vel_rpm"] = round(self.sign[k] * _signed11(g(38, 2)) * RPM_PER_UNIT, 2)
            t["carga_pct"] = round(self.sign[k] * _signed11(g(40, 2)) * 0.1, 1)
            t["tension_v"] = g(42, 1) / 10
            t["temp_c"] = float(g(43, 1))
            t["error_hw"] = int(err & HW_MASK)
            t["error_txt"] = describe(err & HW_MASK)
        return self.telem


class SimTool(AX12Chain):
    """Herramienta simulada: llega al objetivo en cuanto se ordena."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.present = list(self.ids)
        for t in self.telem:
            t.update(responde=True, angulo_deg=0.0, vel_rpm=0.0, carga_pct=0.0, tension_v=12.0, temp_c=30.0)

    def attach(self, port=None, pkt=None):
        return self.present

    def enable(self, on):
        self.enabled = bool(on)

    def write_goal(self):
        self.enabled = True
        return any(g is not None for g in self.goal_deg)

    def read(self):
        for k, t in enumerate(self.telem):
            if self.goal_deg[k] is not None:
                t["objetivo_deg"] = t["angulo_deg"] = round(self.goal_deg[k], 1)
        return self.telem


def from_config(model, sim=False):
    """Crea la herramienta desde [herramienta_dxl] del archivo de configuración (None si no está habilitada)."""
    c = model.raw.get("herramienta_dxl", {})
    if not c.get("habilitada", False):
        return None
    cls = SimTool if sim else AX12Chain
    n = len(c.get("ids", [7, 8, 9]))
    return cls(c.get("ids", [7, 8, 9]), c.get("articulaciones", ["Giro", "Hombro", "Codo"]),
               c.get("signo", [1] * n), c.get("offset_deg", [0] * n), c.get("velocidad_rpm", 30.0),
               c.get("limites_deg"), c.get("herramienta", "brazo_3gdl"))

