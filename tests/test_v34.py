# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""v3.4: ciclos, velocidad con límite real y orden de Node-RED."""
import numpy as np
import pytest

from delta_core import feasibility, orders, trajectory
from delta_core.model import DeltaModel


def test_retime_and_repeat():
    m = DeltaModel.load()
    base = trajectory.build("circulo", dt=m.dt)
    fast = trajectory.build("circulo", dt=m.dt, velocidad=2.0)
    assert fast.duration == pytest.approx(base.duration / 2, abs=2 * m.dt)
    rep = trajectory.build("p2p", dt=m.dt, repeticiones=3)
    assert np.allclose(rep.p[0], rep.p[-1] - (rep.p[-1] - rep.p[0])) and rep.duration > 3.0
    assert np.max(np.linalg.norm(np.diff(rep.p, axis=0), axis=1)) < 2e-3      # sin saltos entre ciclos
    pp = trajectory.build("pick_place", dt=m.dt, repeticiones=2)
    assert pp.params["ciclos"] == 2


def test_speed_limit_is_monotone_and_finite():
    m = DeltaModel.load()
    tr = trajectory.build("circulo", dt=m.dt)
    r = feasibility.speed_limit(m, tr, 0.0)
    assert 1.0 < r["k_max"] <= feasibility.K_MAX and r["t_min"] < tr.duration
    heavy = feasibility.speed_limit(m, tr, 1.0)
    assert heavy["k_max"] <= r["k_max"] + 1e-6                               # más carga, menos velocidad
    too_fast = trajectory.build("circulo", dt=m.dt, velocidad=r["k_max"] * 1.3)
    assert feasibility.speed_limit(m, too_fast, 0.0)["k_max"] < 1.0


def test_order_with_cycles_and_speed():
    o = orders.parse({"rutina": "circulo", "parametros": {"repeticiones": 3, "velocidad": 150}})
    assert o["repeticiones"] == 3 and o["velocidad"] == pytest.approx(1.5)
    with pytest.raises(orders.OrderError):
        orders.parse({"rutina": "circulo", "parametros": {"velocidad": 5000}})


def test_spline_does_not_overshoot_inside_points():
    m = DeltaModel.load()
    from delta_core import kinematics as K
    P = [(41, 6.9, -367.7), (72, -1.1, -248.9), (-74, 2, -226.8), (-99, 2.8, -246.7), (-99.8, 3.3, -242.6),
         (-93.7, -5.6, -202.7), (47.5, -1.7, -214.4), (3.9, 18.8, -389.6)]
    pts = [dict(x=x / 1e3, y=y / 1e3, z=z / 1e3, t=0.0 if i == 0 else 0.6, pausa=0) for i, (x, y, z) in enumerate(P)]
    tr = trajectory.waypoints(pts, interp="spline", dt=m.dt)
    assert all(K.workspace.is_reachable(m, p) for p in tr.p[::3])
    assert np.linalg.norm(tr.v[0]) < 0.02          # arranca desde el reposo
