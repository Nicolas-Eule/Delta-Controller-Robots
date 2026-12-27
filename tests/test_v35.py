# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""v3.5: control en cascada por el lazo del servo, motor MX-64, URDF/PyBullet e identificación."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core import benchmark, executor, identification as ID, trajectory, urdf  # noqa: E402
from delta_core.dynamics import DeltaDynamics, ServoPlant  # noqa: E402
from delta_core.hardware.robots import SimRobot  # noqa: E402
from delta_core.model import DeltaModel  # noqa: E402
from delta_core.motor import MX64Motor  # noqa: E402


@pytest.fixture(scope="module")
def m():
    return DeltaModel.load()


def test_motor_curva_par_velocidad(m):
    mot = MX64Motor(m); mot.mode = "current"
    # a velocidad de vacío el motor no puede dar par en el mismo sentido
    tau = mot.torque(np.full(3, 5.0), np.zeros(3), np.full(3, m.w_noload), 1.0)
    assert np.all(np.abs(tau) < 0.05)
    assert abs(mot.B_e - mot.kt * mot.ke / mot.R) < 1e-12 and 0.5 < mot.B_e < 1.5


def test_cascada_mejor_que_pid_y_sin_vibrar(m):
    tr = trajectory.build("circulo", radio=0.05, T=2.0)
    pid, _ = benchmark.run_controller(m, tr, "pid")
    for ck in ("ff", "ctc", "smc", "mpc"):
        met, lg = benchmark.run_controller(m, tr, ck)
        assert lg["cmd"].shape == (len(tr.t), 3)
        assert met["rms_mm"] < 0.5 * pid["rms_mm"], ck
        assert met["vibracion"] < 0.1, ck


def test_ganancias_altas_en_modo_par_vibran(m):
    """Reproduce lo que se vio en el robot: ganancias altas por corriente -> vibración."""
    tr = trajectory.build("pick_place", T=0.8)
    alto, _ = benchmark.run_controller(m, tr, "smc", gains=dict(via="par", smc_lambda=40, smc_kd=0.5, smc_k=0.3, smc_phi=0.3))
    casc, _ = benchmark.run_controller(m, tr, "smc")
    assert alto["vibracion"] > 2 * casc["vibracion"]


def test_executor_registra_teoria(m):
    rob = SimRobot(m)
    tr = trajectory.build("cuadrado", lado=0.06, T=1.5)
    executor.move_to(m, rob, tr.p[0])
    met, lg = executor.execute(m, rob, tr, "analitico", "smc", realtime=False, gains={"smc_lambda": 20})
    assert met["rms_mm"] < 10 and lg["ganancias"]["smc_lambda"] == 20 and np.any(lg["s"])
    back = executor.control_log_arrays(executor.control_log_payload(lg))
    assert back["tau_ff"].shape[1] == 3 and back["via"] == "posicion"


def test_identificacion_minimos_cuadrados(m):
    tr = trajectory.build("excitacion", T=6.0)
    _, lg = benchmark.run_controller(m, tr, "pid")
    s = ID.fit_servo_stiffness(lg)
    assert abs(s["K_s"] - 20.0) < 1.0
    r = ID.fit_dynamics(m, lg)
    plant = ServoPlant(m)                 # valores «verdaderos» de la planta simulada
    true = [plant.dyn.I_b, plant.dyn.m_p, plant.dyn.g_arm, plant.true.b_visc, plant.true.tau_coul]
    for est, t in zip(r["theta"], true):
        assert abs(est - t) / t < 0.15
    assert r["r2"] > 0.99


def test_urdf_bien_formado(m):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(urdf.build_urdf(m))
    joints = [j.get("name") for j in root.findall("joint")]
    assert [j for j in joints if j.startswith("motor")] == ["motor_1", "motor_2", "motor_3"]
    assert len(root.findall("link")) == 1 + 3 + 6 + 1


def test_pybullet_cierra_la_cadena(m):
    pytest.importorskip("pybullet")
    from delta_core.kinematics.analytic import fk_closed
    from delta_core.physics_pybullet import PyBulletPlant
    q0 = np.radians([40, 50, 35])
    pl = PyBulletPlant(m, q0=q0, inertia_scale=1.0, friction_scale=1.0)
    assert np.linalg.norm(pl.platform_position() - fk_closed(m, q0)) < 1e-4
    tau_pb = pl.static_torques(q0)
    _, h, _ = DeltaDynamics(m).terms(q0, np.zeros(3))
    assert np.all(np.abs(tau_pb - h) < 0.03)          # gravedad: PyBullet ~ Codourey
    pl.close()
    met, lg = benchmark.run_controller(m, trajectory.build("circulo", radio=0.05, T=2.0), "ctc", plant="pybullet")
    assert lg["planta"] == "PyBulletPlant" and met["rms_mm"] < 5
