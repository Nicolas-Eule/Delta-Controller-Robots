# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Robots industriales: dinámica, cinemática, rutinas, control, archivos y migración."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core import paths  # noqa: E402
from delta_core.industrial import catalog, library, load, urdf  # noqa: E402
from delta_core.industrial import control as C, kinematics as K, routines as RT, simulate as S  # noqa: E402

KEYS = library.ORDEN


@pytest.fixture(params=KEYS)
def rb(request):
    return load(os.path.join(library.FACTORY, request.param + ".toml"))


def poses(rb, n=40, seed=3):
    return np.random.default_rng(seed).uniform(rb.q_min, rb.q_max, (n, rb.n))


def test_catalogo_de_fabrica():
    assert [os.path.basename(p)[:-5] for p, _, own in catalog() if not own] == KEYS


def test_jacobiano_por_diferencias(rb):
    for q in poses(rb, 10):
        J = rb.jacobian(q); e = 1e-6
        for i in range(rb.n):
            d = np.zeros(rb.n); d[i] = e
            (p2, R2), (p1, R1) = rb.fk(q + d), rb.fk(q - d)
            W = (R2 - R1) / (2 * e) @ rb.fk(q)[1].T
            assert np.allclose(J[:, i], np.r_[(p2 - p1) / (2 * e), W[2, 1], W[0, 2], W[1, 0]], atol=1e-6)


def test_dinamica_conserva_la_energia(rb):
    """d/dt(½ q̇ᵀ M q̇) = q̇ᵀ (τ − G) sin fricción, y M es simétrica definida positiva."""
    rng = np.random.default_rng(0)
    for q in poses(rb, 10):
        qd, qdd = rng.normal(size=rb.n), rng.normal(size=rb.n); e = 1e-6
        M, _ = rb.dynamics(q, qd); _, g = rb.dynamics(q, np.zeros(rb.n))
        assert np.allclose(M, M.T) and np.linalg.eigvalsh(M).min() > 0

        def T(s):
            v = qd + s * qdd
            return 0.5 * v @ rb.dynamics(q + s * qd + 0.5 * s * s * qdd, v)[0] @ v
        power = qd @ (rb.inverse(q, qd, qdd, friction=False) - g)
        assert abs((T(e) - T(-e)) / (2 * e) - power) < 1e-4 * max(1, abs(power))


def test_dinamica_igual_a_mujoco(rb):
    mj = pytest.importorskip("mujoco")
    x = urdf.build_urdf(rb).replace(f'<robot name="{rb.key}">', '<robot name="r"><mujoco><compiler fusestatic="false" '
                                    'balanceinertia="false" discardvisual="true"/></mujoco>')
    mm = mj.MjModel.from_xml_string(x); d = mj.MjData(mm)
    mm.opt.disableflags |= mj.mjtDisableBit.mjDSBL_CONTACT | mj.mjtDisableBit.mjDSBL_LIMIT
    rng = np.random.default_rng(1)
    for q in poses(rb):
        qd, qdd = rng.normal(size=rb.n), rng.normal(size=rb.n)
        d.qpos[:], d.qvel[:], d.qacc[:] = rb.serial(q), rb.A @ qd, rb.A @ qdd
        mj.mj_inverse(mm, d)
        ref = rb.A.T @ d.qfrc_inverse + rb.J_rotor * qdd
        assert np.allclose(rb.inverse(q, qd, qdd, friction=False), ref, rtol=1e-8, atol=1e-7 * np.abs(ref).max())
        assert np.allclose(d.xpos[-1] + d.xmat[-1].reshape(3, 3) @ rb.tcp, rb.fk(q)[0], atol=1e-10)


def test_ik_analitica_y_numerica(rb):
    rng = np.random.default_rng(2)
    for q in poses(rb):
        p, R = rb.fk(q)
        if rb.tarea == "xyz+giro":
            R = K.target_R(rb, K.yaw_of(R))
        if rb.key == "paletizador" and rb.skeleton(q)[-1][:2] @ [np.cos(q[0]), np.sin(q[0])] < 0.05:
            continue                                         # TCP detrás del eje 1: no es una pose de trabajo
        for s in (K.ik_analytic(rb, p, R, q), K.ik_numeric(rb, p, R, np.clip(q + rng.normal(size=rb.n) * 0.03, rb.q_min, rb.q_max))):
            assert np.abs(K.pose_error(rb, s, p, R)[0]).max() < 1e-6


@pytest.mark.parametrize("kind", [k for k in RT.FIELDS if k != "puntos"])
def test_rutinas_por_defecto_son_posibles(rb, kind):
    t = RT.build(rb, kind); pl = S.plan(rb, t); rq = S.requirements(rb, pl)
    assert max(rq["par"].max(), rq["vel"].max()) <= 1.0, (rb.key, kind, rq)
    assert np.abs(np.diff(t.p, axis=0)).max() < 0.05 and np.linalg.norm(np.diff(t.p, axis=0)[0]) < 1e-3


def test_control_con_modelo_supera_al_pid(rb):
    pl = S.plan(rb, RT.build(rb, "circulo"))
    pid = S.simulate(rb, pl, "pid")[0]["rms_mm"]
    for k in ("ff", "ctc", "smc", "mpc"):
        m, _ = S.simulate(rb, pl, k)
        assert m["rms_mm"] < 0.7 * pid and m["max_mm"] < 1.5, (k, m, pid)


def test_modelo_exacto_casi_sin_error():
    rb = load("scara"); pl = S.plan(rb, RT.build(rb, "circulo"))
    assert S.simulate(rb, pl, "ctc", mismatch=False)[0]["rms_mm"] < 0.5 * S.simulate(rb, pl, "ctc")[0]["rms_mm"]


def test_velocidad_maxima_respeta_los_motores(rb):
    pl = S.plan(rb, RT.build(rb, "pick_place")); k, _, _ = S.max_speed(rb, pl)
    rq = S.requirements(rb, S.plan(rb, RT.retime(pl.task, k * 0.98)))
    assert 0.85 < max(rq["par"].max(), rq["vel"].max()) < 1.0


def test_productividad_cumple_la_tolerancia():
    rb = load("scara"); t = RT.build(rb, "circulo")
    k, T, m = S.fastest(rb, t, "ctc", 0.5, iters=4)
    assert m["max_mm"] <= 0.5 and abs(T * k - t.duration) < 1e-9


def test_comparacion_ordena_por_tolerancia():
    rb = load("cartesiano"); pl = S.plan(rb, RT.build(rb, "circulo"))
    res, order, _ = S.compare(rb, pl, tol_mm=0.001)
    e = [res[k][0]["max_mm"] for k in order]
    assert e == sorted(e)                                    # ninguna cumple: gana la de menor error


def test_errores_claros():
    rb = load("antropomorfico_6r")
    with pytest.raises(K.IKError, match="alcanzable"):
        S.plan(rb, RT.build(rb, "circulo", centro=[2, 0, 0]))


def test_guardar_leer_escalar(rb, tmp_path):
    p = library.save(rb, str(tmp_path / "x.toml")); r2 = load(p); q = poses(rb, 5); z = np.ones_like(q)
    assert np.allclose(rb.inverse(q, z, z), r2.inverse(q, z, z), rtol=1e-5, atol=1e-5)
    big = library.scale(rb, 2.0)
    S.plan(big, RT.build(big, "circulo"))


def test_migracion_copia_sin_borrar(tmp_path):
    old, new = tmp_path / "LabSIR-Delta", tmp_path / "Delta Controller Robots"
    (old / "config").mkdir(parents=True); (old / "config" / paths.OLD_CONFIG).write_text("a = 1")
    assert paths.migrate(str(old), str(new)) and (new / "config" / paths.NEW_CONFIG).read_text() == "a = 1"
    assert (old / "config" / paths.OLD_CONFIG).exists() and not paths.migrate(str(old), str(new))
    assert paths.migrated_path(str(old / "config" / paths.OLD_CONFIG), str(old), str(new)) == str(new / "config" / paths.NEW_CONFIG)


def test_base_de_conocimiento_antigua_se_actualiza(tmp_path, monkeypatch):
    from delta_core import knowledge as KB
    p = tmp_path / "c.sqlite"; monkeypatch.setattr(KB, "DEFAULT_DB", str(p))
    old = KB.KnowledgeBase(str(p)); old.db.execute("DELETE FROM runs")
    old.add("sim", {}, {"a": 1}, "controller", "viejo", {}); old.add("real", {}, {"a": 1}, "controller", "pid", {})
    old.db.execute("PRAGMA user_version = 0"); old.db.commit(); old.db.close()
    kb = KB.KnowledgeBase()
    assert not kb.rows(method="viejo") and len([r for r in kb.rows() if r[0] == "real"]) == 1
    assert len(kb.rows(method="ff")) >= 100 and os.path.exists(str(p) + ".anterior")
    n = len(kb.rows()); kb.db.close()
    assert len(KB.KnowledgeBase().rows()) == n               # la segunda vez no repite
