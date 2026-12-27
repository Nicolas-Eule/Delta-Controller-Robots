# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Mallas del CAD (assets/robot_mallas.npz) puestas en la pose del robot.

- brazo_i: gira alrededor del eje del motor i (dirección tangencial t_i,
  pivote en el hombro) el ángulo theta_i - theta_CAD.
- barra_i_s: cada barra del paralelogramo se lleva rígidamente de su
  segmento del CAD (codo0 -> muñeca0) al segmento actual (codo -> muñeca),
  con la rotación mínima entre ambas direcciones.
- plataforma: se traslada p - p_CAD (el Delta no rota la plataforma).
"""
from __future__ import annotations

import os

import numpy as np

from delta_core.kinematics import geometry as geo
from delta_core.kinematics.analytic import fk_closed

ASSET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "robot_mallas.npz")


def rot_axis(k, a):
    k = k / np.linalg.norm(k); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def rot_between(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    s = np.linalg.norm(v)
    if s < 1e-12:
        return np.eye(3)
    return rot_axis(v, np.arctan2(s, c))


class RobotMeshes:
    def __init__(self, m, path=ASSET):
        d = np.load(path or ASSET)
        self.m = m
        self.theta0 = float(d["theta0"])
        self.q0 = np.full(3, self.theta0)
        self.p0 = fk_closed(m, self.q0)
        self.parts = {}                               # nombre -> lista de (V0, F, color)
        # las mallas se exportan con un frente dado; si phi_deg del .toml está girado, se giran igual
        phi0 = float(d["phi0_deg"]) if "phi0_deg" in d.files else 180.0
        g = np.radians(np.degrees(m.phi[0]) - phi0)
        Rz = np.array([[np.cos(g), -np.sin(g), 0], [np.sin(g), np.cos(g), 0], [0, 0, 1.0]], np.float32)
        for key in d.files:
            if key.endswith("|v"):
                name, col, _ = key.split("|")
                V = d[key] if abs(g) < 1e-9 else (d[key] @ Rz.T).astype(np.float32)
                self.parts.setdefault(name, []).append((V, d[f"{name}|{col}|f"], tuple(d[f"{name}|{col}|c"])))
        self.t = [np.array([-np.sin(f), np.cos(f), 0.0]) for f in m.phi]
        S = geo.shoulders(m); E0 = geo.elbows_real(m, self.q0); W0 = geo.wrists(m, self.p0)
        self.S, self.E0, self.W0 = S, E0, W0
        # signo de giro: el que lleva el codo del CAD al codo de la cinemática
        q1 = self.q0 + 0.3
        e1 = geo.elbows_real(m, q1)[0]
        self.sign = 1.0 if np.linalg.norm(rot_axis(self.t[0], 0.3) @ (E0[0] - S[0]) + S[0] - e1) < 1e-9 else -1.0
        self.bar_off = {}                             # desplazamiento tangencial de cada barra
        for name, lst in self.parts.items():
            if name.startswith("barra_"):
                i = int(name.split("_")[1])
                c = np.vstack([v for v, _, _ in lst]).mean(0)
                self.bar_off[name] = ((c - E0[i]) @ self.t[i]) * self.t[i]

    def static(self):
        return self.parts.get("fijo", [])

    def moving_names(self):
        return [n for n in self.parts if n != "fijo"]

    def pose(self, q, p=None):
        """Devuelve {nombre: [V_posados, ...]} en el mismo orden que self.parts[nombre]."""
        q = np.asarray(q, float)
        p = fk_closed(self.m, q) if p is None else np.asarray(p)
        E, W = geo.elbows_real(self.m, q), geo.wrists(self.m, p)
        out = {}
        for name, lst in self.parts.items():
            if name == "fijo":
                continue
            if name.startswith("brazo_"):
                i = int(name.split("_")[1])
                R = rot_axis(self.t[i], self.sign * (q[i] - self.theta0))
                out[name] = [(V - self.S[i]) @ R.T + self.S[i] for V, _, _ in lst]
            elif name.startswith("barra_"):
                i = int(name.split("_")[1]); off = self.bar_off[name]
                e0, w0, e, w = self.E0[i] + off, self.W0[i] + off, E[i] + off, W[i] + off
                R = rot_between(w0 - e0, w - e)
                out[name] = [(V - e0) @ R.T + e for V, _, _ in lst]
            elif name == "plataforma":
                out[name] = [V + (p - self.p0) for V, _, _ in lst]
        return out
