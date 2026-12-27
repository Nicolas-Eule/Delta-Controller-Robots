# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Muestreo del espacio de trabajo válido (límites articulares, rótulas, z)."""
from __future__ import annotations

import numpy as np

from . import geometry as geo
from .analytic import fk_closed, ik_closed


def sample(m, n, rng=None, margin=0.0, rmax=0.20):
    rng = rng or np.random.default_rng(0)
    P, Q = [], []
    tries = 0
    while len(P) < n and tries < 200 * n:
        tries += 1
        p = np.array([rng.uniform(-rmax, rmax), rng.uniform(-rmax, rmax),
                      rng.uniform(m.z_min, m.z_max)])
        q = ik_closed(m, p)
        if q is None or not geo.is_valid_pose(m, p, q, margin):
            continue
        pa = fk_closed(m, q)
        if pa is None or np.linalg.norm(pa - p) > 1e-9:
            continue
        P.append(p); Q.append(q)
    return np.array(P), np.array(Q)


def is_reachable(m, p, margin=0.0):
    q = ik_closed(m, p)
    return q is not None and geo.is_valid_pose(m, p, q, margin)


def radial_limit(m, z, n_dir=36, rmax=0.25, tol=1e-4):
    """Radio alcanzable mínimo (sobre n_dir direcciones) a la altura z."""
    best = rmax
    for a in np.linspace(0, 2 * np.pi, n_dir, endpoint=False):
        lo, hi = 0.0, rmax
        if not is_reachable(m, np.array([0, 0, z])):
            return 0.0
        while hi - lo > tol:
            mid = 0.5 * (lo + hi)
            if is_reachable(m, np.array([mid * np.cos(a), mid * np.sin(a), z])):
                lo = mid
            else:
                hi = mid
        best = min(best, lo)
    return best
