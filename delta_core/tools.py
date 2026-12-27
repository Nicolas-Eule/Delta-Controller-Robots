# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Herramientas intercambiables (efector final) montadas bajo la plataforma.

La plataforma del Delta no rota, así que cada herramienta se describe en el
marco de la plataforma (ejes paralelos a la base, Z hacia arriba). Las
rutinas se definen para el TCP (punto de trabajo de la herramienta); el
programa resta el desplazamiento del TCP para obtener la trayectoria de la
plataforma. Las articulaciones de las herramientas de 2 y 3 GDL se fijan
antes de la rutina y se publican por MQTT (tópico 'herramienta') para el
controlador que las mueva.

Las cadenas son paramétricas (dims, en metros) para que el usuario pueda
registrar herramientas propias desde la app (Barra de herramientas >
Modelo de herramienta). Las herramientas propias se guardan en
~/Documents/Delta Controller Robots/herramientas.json.
"""
from __future__ import annotations

import dataclasses as dc
import json
import math
import os

import numpy as np

from .paths import USER_DIR

CUSTOM_FILE = os.path.join(USER_DIR, "herramientas.json")

# tipo -> (nombre, articulaciones, cotas por defecto [m])
TYPES = {
    "brida": ("Brida (sin herramienta)", [], dict(h=0.0)),
    "ventosa": ("Ventosa de vacío", [], dict(h_cuerpo=0.030, h=0.045)),
    "pinza": ("Pinza paralela", [], dict(h_cuerpo=0.035, h=0.060, apertura_abierta=0.040, apertura_cerrada=0.0)),
    "muneca_2gdl": ("Muñeca 2 GDL (giro + flexión)", [("Giro", -180, 180), ("Flexión", -90, 90)],
                    dict(d0=0.030, L1=0.060)),
    "brazo_3gdl": ("Brazo 3 GDL (giro + hombro + codo)", [("Giro", -180, 180), ("Hombro", -90, 90), ("Codo", -135, 135)],
                   dict(d0=0.025, L1=0.060, L2=0.050)),
}


@dc.dataclass
class Joint:
    name: str
    lo: float      # grados
    hi: float
    value: float = 0.0


@dc.dataclass
class Tool:
    key: str
    name: str
    mass: float                     # kg, se suma a la carga conocida por el modelo
    description: str
    joints: list = dc.field(default_factory=list)
    state_name: str = ""            # p. ej. "Vacío" o "Cerrada"
    state: bool = False
    tipo: str = ""                  # uno de TYPES (= key en las de fábrica)
    dims: dict = dc.field(default_factory=dict)
    mesh: str = ""                  # archivo STL/OBJ opcional (marco: origen en el montaje, Z arriba, m)
    flange: float = 0.0             # brida del robot: plataforma -> montaje de la herramienta [m]

    def __post_init__(self):
        self.tipo = self.tipo or self.key
        self.dims = {**TYPES[self.tipo][2], **self.dims}

    def q(self):
        return np.radians([j.value for j in self.joints])

    @property
    def gripper(self):
        return bool(self.dims.get("pinza")) or self.tipo == "pinza"

    def chain(self):
        """Puntos de la cadena (marco de la plataforma, m): plataforma, montaje ... TCP."""
        pts = _chain(self.tipo, self.dims, self.q())
        if self.flange:
            pts = [np.zeros(3)] + [p + _down(self.flange) for p in pts]
        return pts

    @property
    def tcp_offset(self):
        return self.chain()[-1]

    def to_dict(self):
        d = dict(herramienta=self.tipo, articulaciones_deg={j.name: j.value for j in self.joints},
                 estado={self.state_name: self.state} if self.state_name else {},
                 offset_tcp=self.tcp_offset.tolist(), masa=self.mass)
        if self.key != self.tipo:
            d["nombre"] = self.name
        return d

    def to_json(self):
        return dict(key=self.key, name=self.name, mass=self.mass, description=self.description, tipo=self.tipo,
                    dims=self.dims, mesh=self.mesh, joints=[[j.name, j.lo, j.hi] for j in self.joints])


def _down(d):
    return np.array([0.0, 0.0, -d])


def _dir(yaw, pitch):
    """Dirección de un eslabón: inclinado 'pitch' desde la vertical hacia abajo, en el plano 'yaw'."""
    return np.array([math.cos(yaw) * math.sin(pitch), math.sin(yaw) * math.sin(pitch), -math.cos(pitch)])


def _chain(tipo, d, q):
    z = np.zeros(3)
    if tipo == "brida":
        return [z, _down(d.get("h", 0.0))]
    if tipo in ("ventosa", "pinza"):
        return [z, _down(d["h_cuerpo"]), _down(d["h"])]
    a = _down(d["d0"])
    if tipo == "muneca_2gdl":
        pts = [z, a, a + d["L1"] * _dir(q[0], q[1])]
        last = _dir(q[0], q[1])
    else:
        b = a + d["L1"] * _dir(q[0], q[1]); last = _dir(q[0], q[1] + q[2])
        pts = [z, a, b, b + d["L2"] * last]
    if d.get("pinza") and d.get("L_pinza", 0) > 0:        # pinza al final de la muñeca o del brazo
        pts.append(pts[-1] + d["L_pinza"] * last)
    return pts


def factory():
    return [
        Tool("brida", "Brida (sin herramienta)", 0.0, "TCP en el centro de la brida."),
        Tool("ventosa", "Ventosa de vacío", 0.030, "Copa de 20 mm, TCP a 45 mm bajo la brida.", state_name="Vacío"),
        Tool("pinza", "Pinza paralela", 0.080, "Dos dedos, TCP a 60 mm bajo la brida.", state_name="Cerrada"),
        Tool("muneca_2gdl", "Muñeca 2 GDL (giro + flexión)", 0.110, "Giro alrededor de Z y flexión del eslabón de 60 mm.",
             [Joint(*j) for j in TYPES["muneca_2gdl"][1]]),
        Tool("brazo_3gdl", "Brazo 3 GDL (giro + hombro + codo)", 0.180, "Brazo de 60 + 50 mm con giro, hombro y codo.",
             [Joint(*j) for j in TYPES["brazo_3gdl"][1]]),
    ]


def from_json(d):
    t = Tool(d["key"], d["name"], float(d.get("mass", 0.0)), d.get("description", ""),
             [Joint(*j) for j in d.get("joints", [])], tipo=d.get("tipo", "brida"), dims=d.get("dims", {}),
             mesh=d.get("mesh", ""))
    if t.gripper:
        t.state_name = "Cerrada"
    elif t.tipo == "ventosa":
        t.state_name = "Vacío"
    return t


def load_custom(path=CUSTOM_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            return [from_json(d) for d in json.load(f)]
    except (OSError, ValueError, KeyError):
        return []


def save_custom(tools, path=CUSTOM_FILE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([t.to_json() for t in tools], f, indent=2, ensure_ascii=False)


def catalog(include_custom=True):
    return factory() + (load_custom() if include_custom else [])
