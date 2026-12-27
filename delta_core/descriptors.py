# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Descriptores phi de una rutina: lo que el robot 'percibe' de la tarea antes
de moverse. Son baratos de calcular (no requieren simular)."""
from __future__ import annotations

import math

import numpy as np

from .dynamics import DeltaDynamics
from .kinematics import geometry as geo

FEATURES = [
    "duracion_s", "v_max", "a_max", "jerk_ref", "curvatura_max", "kappa_max",
    "margen_art_deg", "par_ratio", "vel_ratio", "carga_kg", "carga_desconocida_kg",
    "tolerancia_mm", "arranque_frio", "dist_inicio_mm",
]

LABELS = {
    "duracion_s": ("Duración", "s"),
    "v_max": ("Velocidad pico", "m/s"),
    "a_max": ("Aceleración pico", "m/s²"),
    "jerk_ref": ("Jerk de la referencia (RMS)", "m/s³"),
    "curvatura_max": ("Curvatura máxima", "1/m"),
    "kappa_max": ("Condicionamiento máx. κ(J)", "–"),
    "margen_art_deg": ("Margen a límites articulares", "°"),
    "par_ratio": ("Par requerido / par límite", "–"),
    "vel_ratio": ("Velocidad articular / máx. MX-64", "–"),
    "carga_kg": ("Carga útil", "kg"),
    "carga_desconocida_kg": ("Carga no modelada", "kg"),
    "tolerancia_mm": ("Tolerancia pedida", "mm"),
    "arranque_frio": ("Arranque en frío", "0/1"),
    "dist_inicio_mm": ("Distancia al inicio", "mm"),
}


def compute(m, traj, payload=0.0, payload_known=True, tolerance_mm=2.0,
            cold_start=False, current_p=None, stride=4):
    dt = traj.t[1] - traj.t[0]
    v, a = traj.v, traj.a
    vn, an = np.linalg.norm(v, axis=1), np.linalg.norm(a, axis=1)
    j = np.gradient(a, dt, axis=0)
    mask = vn > 0.02
    curv = np.linalg.norm(np.cross(v[mask], a[mask]), axis=1) / vn[mask] ** 3 if mask.any() else np.zeros(1)
    q_ref, qd_ref, qdd_ref = traj.joint_reference(m)
    dyn = DeltaDynamics(m, payload)
    kap, tau_max = [], 0.0
    for k in range(0, len(traj.t), stride):
        p, q = traj.p[k], q_ref[k]
        kap.append(geo.condition_number(m, p, q))
        tau_max = max(tau_max, float(np.max(np.abs(dyn.inverse(q, qd_ref[k], qdd_ref[k], p)))))
    marg = min(np.min(q_ref - m.q_min), np.min(m.q_max - q_ref))
    d0 = 0.0 if current_p is None else float(np.linalg.norm(np.asarray(current_p) - traj.p[0]) * 1e3)
    return dict(
        duracion_s=float(traj.duration), v_max=float(vn.max()), a_max=float(an.max()),
        jerk_ref=float(np.sqrt(np.mean(np.sum(j ** 2, 1)))), curvatura_max=float(np.percentile(curv, 98)),
        kappa_max=float(np.max(kap)), margen_art_deg=float(math.degrees(marg)),
        par_ratio=tau_max / m.tau_lim, vel_ratio=float(np.max(np.abs(qd_ref)) / m.w_noload),
        carga_kg=float(payload), carga_desconocida_kg=0.0 if payload_known else float(payload),
        tolerancia_mm=float(tolerance_mm), arranque_frio=1.0 if cold_start else 0.0, dist_inicio_mm=d0,
    )


# Entradas del meta-modelo (la distancia al inicio solo se muestra: la base
# simulada siempre arranca en el punto inicial de la rutina)
MODEL_FEATURES = [f for f in FEATURES if f != "dist_inicio_mm"]


def vector(d):
    return np.array([d[f] for f in MODEL_FEATURES], dtype=float)
