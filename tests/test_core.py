# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Pruebas del núcleo:  python -m pytest -q"""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core import benchmark, control, descriptors, executor, recommender, trajectory  # noqa: E402
from delta_core import kinematics as K  # noqa: E402
from delta_core.hardware.dynamixel_mx64 import MX64Group  # noqa: E402
from delta_core.hardware.robots import SimRobot  # noqa: E402
from delta_core.model import DeltaModel  # noqa: E402


@pytest.fixture(scope="module")
def m():
    return DeltaModel.load()


def test_pose_cad(m):
    """La pose de ensamble del CAD (theta = 70°) da z = -395.87 mm."""
    p = K.fk_closed(m, m.home_q)
    assert np.allclose(p, [0, 0, -0.39587], atol=2e-5)
    assert np.allclose(np.degrees(K.ik_closed(m, p)), 70.0, atol=1e-6)


@pytest.mark.parametrize("key", K.ORDER)
def test_solvers(m, key):
    P, Q = K.workspace.sample(m, 60, np.random.default_rng(3))
    s = K.make_solver(key, m)
    tol = 3e-3 if key == "pso_rbf" else 1e-6
    for p, q in zip(P, Q):
        assert np.linalg.norm(s.fk(q, seed=p + 0.002).x - p) < tol
        assert np.max(np.abs(s.ik(p, seed=q + 0.01).x - q)) < (0.05 if key == "pso_rbf" else 1e-6)


def test_jacobian(m):
    q = np.radians([30, 45, 20]); p = K.fk_closed(m, q)
    J = K.geometry.jacobian(m, p, q)
    dq = np.array([1e-6, -2e-6, 1.5e-6])
    assert np.allclose(K.fk_closed(m, q + dq) - p, J @ dq, atol=1e-10)


@pytest.mark.parametrize("ck", control.ORDER)
def test_controllers_track(m, ck):
    tr = trajectory.build("circulo", radio=0.05, T=2.0)
    met, _ = benchmark.run_controller(m, tr, ck)
    assert met["rms_mm"] < 25 and np.isfinite(met["energia"])


def test_descriptors_and_recommendation(m):
    tr = trajectory.build("pick_place", T=0.8)
    d = descriptors.compute(m, tr, 0.1, False, 2.0)
    assert set(descriptors.FEATURES) <= set(d)
    rec = recommender.recommend(recommender.MetaModel(), d)   # sin datos: reglas
    assert rec.best.controller in control.CONTROLLERS


def test_executor_sim(m):
    rob = SimRobot(m)
    tr = trajectory.build("cuadrado", lado=0.06, T=1.5)
    executor.move_to(m, rob, tr.p[0])
    met, log = executor.execute(m, rob, tr, "analitico", "ctc", realtime=False)
    assert met["rms_mm"] < 10


def test_mx64_conversions():
    g = MX64Group(sign=(1, -1, 1), offset_deg=(0, 5, 0))
    th = np.radians([10, -20, 30])
    assert np.allclose(g.raw_to_theta(g.theta_to_raw(th)), th, atol=np.radians(0.09))


# ---------------------------------------------------------------- Raspberry Pi / Node-RED
def test_ordenes_nodered():
    from delta_core import orders
    o = orders.parse({"rutina": "Cuadrado con esquinas", "parametros": {"lado": 80}})
    assert o["kind"] == "cuadrado" and o["ui"]["lado"] == 80 and o["ui"]["cz"] == -300
    p = orders.si_params(o["kind"], o["ui"])
    assert np.isclose(p["lado"], 0.08) and np.allclose(p["center"], [0, 0, -0.3])
    tr = trajectory.build(o["kind"], dt=0.005, **p)
    assert tr.duration > 1
    with pytest.raises(orders.OrderError):
        orders.parse({"rutina": "circulo", "parametros": {"radio": 900}})
    with pytest.raises(orders.OrderError):
        orders.parse({"rutina": "puntos", "parametros": {"puntos": [{"x": 0, "y": 0, "z": -300}]}})


def test_telemetria_y_esfuerzos(m):
    from delta_core import stress
    r = SimRobot(m)
    tr = trajectory.build("circulo", dt=m.dt, center=[0, 0, -0.3], radio=0.05, T=1.0)
    executor.move_to(m, r, tr.p[0])
    r.start_recording()
    executor.execute(m, r, tr, "analitico", "ctc", realtime=False)
    rec = r.stop_recording()
    tel = r.telemetry()
    assert len(tel) == 3 and {"temp_c", "par_nm", "corriente_a", "tension_v", "error_hw"} <= set(tel[0])
    s = stress.summarize(m, rec)
    assert s["muestras"] >= len(tr.t) and abs(s["frecuencia_hz"] - 200) < 1
    for mo in s["motores"]:
        assert mo["par_pico_nm"] >= mo["par_eq_cubico_nm"] >= mo["par_rms_nm"] * 0.99 > 0


def test_servidor_pi_simulado(m, tmp_path):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rpi"))
    import delta_server as S

    class Link:
        def __init__(self):
            self.out = []

        def publish(self, sub, obj, retain=False):
            self.out.append((sub, obj))
    link = Link()
    srv = S.DeltaServer(m, SimRobot(m), link, str(tmp_path))
    srv.busy = True
    srv._run({"rutina": {"kind": "circulo", "center": [0, 0, -0.3], "radio": 0.04, "T": 1.0}, "controlador": "pid"})
    subs = [s for s, _ in link.out]
    assert "result" in subs and "ejecucion" in subs and not srv.busy
    res = dict(link.out)["result"]
    assert res["esfuerzo"]["motores"][0]["par_rms_nm"] > 0
    assert len(list(tmp_path.glob("*.csv"))) == 1
    srv.state_tick(0)
    assert "telemetria" in [s for s, _ in link.out]
    # protección térmica: un motor caliente bloquea nuevas rutinas
    srv.robot.temp[:] = 75.0
    srv.state_tick(1)
    assert srv.hot
    link.out.clear(); srv.on_message("cmd/run", {"rutina": {"kind": "circulo"}})
    assert dict(link.out)["ejecucion"]["abortada"]


def test_mx64_protocolo1_conversiones():
    from delta_core.hardware.dynamixel_mx64_p1 import MX64GroupP1, _signed11, _to11
    assert _signed11(0x400 | 100) == -100 and _signed11(100) == 100
    assert _to11(-100) == 0x400 | 100 and _to11(5000) == 1023
    g = MX64GroupP1(sign=(1, -1, 1), offset_deg=(0, 5, 0))
    th = np.radians([10.0, 40.0, 70.0])
    assert np.allclose(g.raw_to_theta(g.theta_to_raw(th)), th, atol=np.radians(0.1))


def test_herramienta_ax12(m, tmp_path):
    from delta_core.hardware.ax12 import AX12Chain
    a = AX12Chain(sign=(1, -1, 1), offset_deg=(0, 10, 0), limits_deg=[[-150, 150], [-90, 90], [-135, 135]])
    assert a.deg_to_raw(0, 0) == 512 and a.deg_to_raw(0, 150) == 1023 and a.deg_to_raw(0, 999) == 1023
    assert abs(a.raw_to_deg(1, a.deg_to_raw(1, 40)) - 40) < 0.3
    assert a.set_goal({"Hombro": 200, "Otra": 3}) == {"Hombro": 90.0}
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rpi"))
    import delta_server as S

    class Link:
        def __init__(self):
            self.out = []

        def publish(self, sub, obj, retain=False):
            self.out.append((sub, obj))
    link = Link()
    m.raw["herramienta_dxl"]["habilitada"] = True
    srv = S.DeltaServer(m, SimRobot(m), link, str(tmp_path))
    m.raw["herramienta_dxl"]["habilitada"] = False
    assert srv.robot.tool is not None and srv.robot.tool.ids == [7, 8, 9]
    srv.on_message("herramienta", {"herramienta": "brazo_3gdl", "articulaciones_deg": {"Giro": 20, "Hombro": -30, "Codo": 45}})
    srv.on_message("herramienta", {"herramienta": "pinza", "articulaciones_deg": {}})   # otra herramienta: se ignora
    srv.state_tick(0)
    tel = dict(link.out)["herramienta/telemetria"]["motores"]
    assert [t["angulo_deg"] for t in tel] == [20.0, -30.0, 45.0]
    srv.on_message("cmd/herramienta", {"articulaciones_deg": {"Codo": 10}})
    srv.state_tick(20)
    assert dict(link.out)["herramienta/telemetria"]["motores"][2]["angulo_deg"] == 10.0
