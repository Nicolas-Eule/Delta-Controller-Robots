# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Parámetros del robot Delta: geometría, límites, masas y motor."""
from __future__ import annotations

import dataclasses as dc
import math
import os
import tomllib

import numpy as np

CONFIG_DEFAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "config", "delta.toml")
G = 9.81


@dc.dataclass
class DeltaModel:
    # geometría [m]
    R: float = 0.06328
    r: float = 0.03249
    L1: float = 0.136
    L2: float = 0.279
    phi: np.ndarray = dc.field(default_factory=lambda: np.deg2rad([180.0, 300.0, 60.0]))
    theta_cad: float = math.radians(70.0)
    h_brida: float = 0.0            # centro del triángulo inferior -> cara de la brida (contacto) [m]
    # límites
    q_min: float = math.radians(-30.0)
    q_max: float = math.radians(95.0)
    rotula_max: float = math.radians(30.0)
    z_min: float = -0.41
    z_max: float = -0.17
    # masas [kg]
    m_brazo: float = 0.0148
    m_codo: float = 0.0051
    m_antebrazo: float = 0.0501
    m_plataforma: float = 0.0459
    frac_codo: float = 2.0 / 3.0
    # motor
    tau_stall: float = 6.0
    w_noload: float = 63.0 * 2 * math.pi / 60
    i_stall: float = 4.1
    J_m: float = 0.004
    b_visc: float = 0.05
    tau_coul: float = 0.08
    tau_lim: float = 5.0
    # control
    dt: float = 0.005
    substeps: int = 5
    raw: dict = dc.field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | None = None) -> "DeltaModel":
        path = path or CONFIG_DEFAULT
        with open(path, "rb") as f:
            c = tomllib.load(f)
        g, lim, m, mo, ct = c["geometria"], c["limites"], c["masa"], c["motor"], c["control"]
        rho = m["densidad_kg_m3"] * 1e-6  # kg/cm3
        return cls(
            R=g["R"], r=g["r"], L1=g["L1"], L2=g["L2"],
            phi=np.deg2rad(g["phi_deg"]), theta_cad=math.radians(g.get("theta_cad_deg", 70.0)),
            h_brida=g.get("h_brida", 0.0),
            q_min=math.radians(lim["q_min_deg"]), q_max=math.radians(lim["q_max_deg"]),
            rotula_max=math.radians(lim["rotula_max_deg"]), z_min=lim["z_min"], z_max=lim["z_max"],
            m_brazo=rho * m["vol_brazo_cm3"], m_codo=rho * m["vol_eje_rotula_sup_cm3"],
            m_antebrazo=2 * rho * m["vol_antebrazo_cm3"],
            m_plataforma=rho * (m["vol_plataforma_cm3"] + 3 * m["vol_eje_rotula_inf_cm3"]),
            frac_codo=m["fraccion_antebrazo_codo"],
            tau_stall=mo["par_bloqueo"], w_noload=mo["vel_vacio_rpm"] * 2 * math.pi / 60,
            i_stall=mo["corriente_bloqueo"], J_m=mo["inercia_reflejada"],
            b_visc=mo["friccion_viscosa"], tau_coul=mo["friccion_coulomb"], tau_lim=mo["par_limite"],
            dt=ct["dt"], substeps=ct["subpasos_planta"], raw=dict(c, _path=os.path.abspath(path)),
        )

    @property
    def path(self) -> str:
        return self.raw.get("_path", CONFIG_DEFAULT)

    def asset(self, key: str, default: str) -> str | None:
        """Archivo de malla del [modelo3d] (relativo a la carpeta del .toml); '' = sin malla."""
        v = self.raw.get("modelo3d", {}).get(key)
        if v is None:
            return default
        if not v:
            return None
        return v if os.path.isabs(v) else os.path.join(os.path.dirname(self.path), v)

    def copy(self, **kw) -> "DeltaModel":
        return dc.replace(self, **kw)

    # ------------------------------------------------------------------
    @property
    def home_q(self) -> np.ndarray:
        return np.full(3, self.theta_cad)

    @property
    def kt(self) -> float:
        """Constante par-corriente aproximada a la salida del reductor [N m/A]."""
        return self.tau_stall / self.i_stall

    def u(self, i: int) -> np.ndarray:
        return np.array([math.cos(self.phi[i]), math.sin(self.phi[i]), 0.0])

    def in_joint_limits(self, q, margin: float = 0.0) -> bool:
        q = np.asarray(q)
        return bool(np.all(q >= self.q_min + margin) and np.all(q <= self.q_max - margin))
