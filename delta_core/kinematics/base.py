# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Interfaz común de los métodos de cinemática (complementos intercambiables)."""
from __future__ import annotations

import dataclasses as dc
import time

import numpy as np

from ..model import DeltaModel


@dc.dataclass
class SolveResult:
    x: np.ndarray            # solución (p para FK, q para IK)
    ok: bool                 # convergió dentro de la tolerancia
    iters: int = 0
    time_us: float = 0.0
    note: str = ""


class KinematicSolver:
    """Cada método implementa fk(q, semilla) e ik(p, semilla)."""
    key = "base"
    name = "Base"
    description = ""
    iterative = False

    def __init__(self, model: DeltaModel):
        self.m = model

    def fk(self, q, seed=None) -> SolveResult:  # pragma: no cover - interfaz
        raise NotImplementedError

    def ik(self, p, seed=None) -> SolveResult:  # pragma: no cover - interfaz
        raise NotImplementedError

    # utilidades de cronometraje
    @staticmethod
    def _timed(fn, *a, **kw) -> SolveResult:
        t0 = time.perf_counter()
        res = fn(*a, **kw)
        res.time_us = (time.perf_counter() - t0) * 1e6
        return res


REGISTRY: dict[str, type[KinematicSolver]] = {}


def register(cls):
    REGISTRY[cls.key] = cls
    return cls
