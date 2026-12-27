# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Métodos de cinemática disponibles (se registran al importar)."""
from .base import REGISTRY, KinematicSolver, SolveResult  # noqa: F401
from . import analytic, numeric, pso_rbf  # noqa: F401  (registro)
from .analytic import fk_closed, ik_closed  # noqa: F401
from . import geometry, workspace  # noqa: F401

ORDER = ["analitico", "nr", "lm", "pso_rbf", "rbf_nr"]


def make_solver(key, model):
    return REGISTRY[key](model)
