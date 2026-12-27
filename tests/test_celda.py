# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Celda de robots, recomendación automática y fórmulas publicadas en docs/robots/."""
import json
import os
import re
import sys

import numpy as np
import pytest
from numpy import cos, sin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from delta_core import cell  # noqa: E402
from delta_core.industrial import library  # noqa: E402

KEYS = library.ORDEN
CIRCULO = {"id": "t", "rutina": "circulo", "parametros": {"radio": 40, "T": 2.5}, "carga": 0.1}


def _fabrica(k):
    return library.load(os.path.join(library.FACTORY, k + ".toml"))


def _documentada(k, q, R):
    """Posición y |det J| con las fórmulas cerradas de docs/robots/."""
    c1, s1 = cos(q[0]), sin(q[0])
    if k == "antropomorfico_6r":
        g, L3 = np.arctan2(0.302, 0.07), np.hypot(0.302, 0.07)
        r = 0.27 * sin(q[1]) + L3 * sin(q[1] + q[2] + g)
        pw = np.array([r * c1, r * s1, 0.29 + 0.27 * cos(q[1]) + L3 * cos(q[1] + q[2] + g)])
        return pw + 0.152 * R[:, 0], 0.27 * L3 * abs(sin(q[2] + g) * r * sin(q[4])), slice(0, 6)
    if k == "scara":
        s = q[0] + q[1]
        return np.array([0.325 * c1 + 0.275 * cos(s), 0.325 * s1 + 0.275 * sin(s), 0.18 + q[2]]), 0.325 * 0.275 * abs(sin(q[1])), slice(0, 3)
    if k == "paletizador":
        r = 0.26 + 1.05 * sin(q[1]) + 1.2 * cos(q[2]) + 0.16
        z = 0.81 + 1.05 * cos(q[1]) - 1.2 * sin(q[2]) - 0.24
        return np.array([r * c1, r * s1, z]), abs(r) * 1.05 * 1.2 * abs(cos(q[1] - q[2])), slice(0, 3)
    if k == "cartesiano":
        return np.array([q[0], q[1], 0.7 + q[2]]), 1.0, slice(0, 3)
    if k == "cilindrico":
        r = 0.35 + q[2]
        return np.array([r * c1, r * s1, 0.15 + q[1]]), r, slice(0, 3)
    r = 0.55 + q[2]
    return np.array([r * cos(q[1]) * c1, r * cos(q[1]) * s1, 0.65 - r * sin(q[1])]), r * r * abs(cos(q[1])), slice(0, 3)


@pytest.mark.parametrize("k", KEYS)
def test_formulas_publicadas(k):
    rb = _fabrica(k)
    for q in np.random.default_rng(0).uniform(rb.q_min, rb.q_max, (40, rb.n)):
        p, R = rb.fk(q)
        pd, det, n = _documentada(k, q, R)
        assert np.allclose(p, pd, atol=1e-12)
        assert abs(abs(np.linalg.det(rb.jacobian(q)[n, n])) - det) < 1e-12


def test_oferta_explica_y_elige():
    ofertas = [cell.ofertar(cell.agente(k), {**CIRCULO, "tolerancia_mm": 1.0}) for k in ("scara", "cartesiano")]
    for o in ofertas:
        assert o["viable"] and o["cinematica"] == "analitica" and o["error_max_mm"] < 1.0 and o["razones"]
        json.dumps(o)
    mejor = cell.elegir(ofertas, "precision")
    assert mejor["error_max_mm"] == min(o["error_max_mm"] for o in ofertas)


def test_oferta_que_no_puede():
    o = cell.ofertar(cell.agente("scara"), {**CIRCULO, "parametros": {"radio": 2000, "T": 2.5}})
    assert not o["viable"] and o["motivo"]
    assert cell.elegir([o]) is None


def test_laboratorio_usa_las_cotas_del_programa():
    txt = open(os.path.join(ROOT, "docs", "interactivo", "robots.js"), encoding="utf-8").read()
    R = json.loads(re.search(r"window\.ROBOTS\s*=\s*(\{.*\})\s*;?\s*$", txt, re.S).group(1))
    assert set(R) == {"delta", *KEYS}
    for k in KEYS:
        rb = _fabrica(k)
        assert np.allclose(R[k]["A"], rb.A) and np.allclose(R[k]["qmin"], rb.q_min, atol=1e-6) and len(R[k]["ejes"]) == len(rb.A)
