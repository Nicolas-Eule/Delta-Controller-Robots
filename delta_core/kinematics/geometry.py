# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Relaciones geométricas del Delta rotacional (3-RUU con paralelogramos).

Ecuación de cierre de cada cadena i (plataforma reducida a un punto):
    F_i(p, q) = || p - E_i(q_i) ||^2 - L2^2 = 0
con E_i el codo desplazado hacia el centro el radio r de la plataforma.
"""
from __future__ import annotations


import numpy as np

from ..model import DeltaModel


def elbows(m: DeltaModel, q) -> np.ndarray:
    """Codos equivalentes E_i (3x3) en el marco base."""
    q = np.asarray(q, dtype=float)
    rho = m.R - m.r + m.L1 * np.cos(q)
    return np.column_stack([rho * np.cos(m.phi), rho * np.sin(m.phi), -m.L1 * np.sin(q)])


def elbows_real(m: DeltaModel, q) -> np.ndarray:
    """Codos reales (sin restar r), para dibujo."""
    q = np.asarray(q, dtype=float)
    rho = m.R + m.L1 * np.cos(q)
    return np.column_stack([rho * np.cos(m.phi), rho * np.sin(m.phi), -m.L1 * np.sin(q)])


def shoulders(m: DeltaModel) -> np.ndarray:
    return np.column_stack([m.R * np.cos(m.phi), m.R * np.sin(m.phi), np.zeros(3)])


def wrists(m: DeltaModel, p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return p + np.column_stack([m.r * np.cos(m.phi), m.r * np.sin(m.phi), np.zeros(3)])


def dElbows(m: DeltaModel, q) -> np.ndarray:
    """dE_i/dq_i (fila i)."""
    q = np.asarray(q, dtype=float)
    d = -m.L1 * np.sin(q)
    return np.column_stack([d * np.cos(m.phi), d * np.sin(m.phi), -m.L1 * np.cos(q)])


def residual(m: DeltaModel, p, q) -> np.ndarray:
    d = np.asarray(p, dtype=float) - elbows(m, q)
    return np.einsum("ij,ij->i", d, d) - m.L2 ** 2


def A_matrix(m: DeltaModel, p, q) -> np.ndarray:
    """dF/dp."""
    return 2.0 * (np.asarray(p, dtype=float) - elbows(m, q))


def B_diag(m: DeltaModel, p, q) -> np.ndarray:
    """dF/dq (diagonal)."""
    d = np.asarray(p, dtype=float) - elbows(m, q)
    return -2.0 * np.einsum("ij,ij->i", d, dElbows(m, q))


def jacobian(m: DeltaModel, p, q) -> np.ndarray:
    """J tal que p_dot = J q_dot."""
    return -np.linalg.solve(A_matrix(m, p, q), np.diag(B_diag(m, p, q)))


def condition_number(m: DeltaModel, p, q) -> float:
    try:
        return float(np.linalg.cond(jacobian(m, p, q)))
    except np.linalg.LinAlgError:
        return float("inf")


def rotula_angles(m: DeltaModel, p, q) -> np.ndarray:
    """Inclinación lateral de cada antebrazo respecto al plano del brazo [rad]."""
    d = np.asarray(p, dtype=float) - elbows(m, q)
    t = np.column_stack([-np.sin(m.phi), np.cos(m.phi), np.zeros(3)])
    return np.arcsin(np.clip(np.abs(np.einsum("ij,ij->i", d, t)) / m.L2, 0, 1))


def is_valid_pose(m: DeltaModel, p, q, margin: float = 0.0) -> bool:
    if q is None or not np.all(np.isfinite(q)):
        return False
    if not m.in_joint_limits(q, margin):
        return False
    if not (m.z_min <= p[2] <= m.z_max):
        return False
    return bool(np.all(rotula_angles(m, p, q) <= m.rotula_max))
