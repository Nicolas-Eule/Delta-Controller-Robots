# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Ejecución de rutinas y cálculo de métricas por método.

- run_controller: simula la rutina con una ley de control sobre la planta
  (con discrepancia de modelo) y mide error, energía, suavidad, saturación y
  tiempo de cómputo.
- run_solver: resuelve FK e IK a lo largo de la rutina con un método de
  cinemática (semilla = solución anterior) y mide éxito, tiempo y error.
"""
from __future__ import annotations

import numpy as np

from . import control
from . import kinematics as K
from .dynamics import ServoPlant
from .kinematics.analytic import fk_closed


CTRL_METRICS = ["rms_mm", "max_mm", "final_mm", "energia", "jerk", "saturacion", "t_ctrl_us"]
SOLVER_METRICS = ["exito", "t_med_us", "t_p95_us", "err_max_mm", "saltos_rama", "iter_med"]


def make_plant(m, payload=0.0, q0=None, kind=None, **kw):
    """Planta del gemelo: 'modelo' (Codourey + motor MX-64) o 'pybullet' (URDF + motor MX-64)."""
    kind = kind or m.raw.get("simulacion", {}).get("planta", "modelo")
    if kind == "pybullet":
        from .physics_pybullet import PyBulletPlant, available
        if available():
            return PyBulletPlant(m, payload=payload, q0=q0, **kw)
    return ServoPlant(m, payload=payload, q0=q0, **kw)


def run_controller(m, traj, ctrl_key, payload=0.0, payload_estimate=0.0, plant_kw=None, log=None,
                   gains=None, plant=None):
    q_ref, qd_ref, qdd_ref = traj.joint_reference(m)
    dt = traj.t[1] - traj.t[0]
    ctrl = control.make_controller(ctrl_key, m, payload_estimate, gains)
    ctrl.reset(q_ref, qd_ref, qdd_ref, dt)
    plant = make_plant(m, payload, q_ref[0], plant, **(plant_kw or {}))
    plant.mode = ctrl.mode
    n = len(traj.t)
    Q = np.zeros((n, 3)); TAU = np.zeros((n, 3)); P = np.zeros((n, 3)); TT = np.zeros(n)
    INFO = {k: np.zeros((n, 3)) for k in ("tau_ff", "tau_fb", "cmd", "s", "qd_hat")}
    QD = np.zeros((n, 3))
    qm, vm = plant.measure()
    for k in range(n):
        (mode, cmd), tus = ctrl.timed_step(k, qm, vm)
        for key in INFO:
            if key in ctrl.info:
                INFO[key][k] = ctrl.info[key]
        qm, vm = plant.step(cmd, dt, m.substeps)
        Q[k] = plant.q; QD[k] = plant.qd; TAU[k] = plant.tau_applied; TT[k] = tus
        P[k] = fk_closed(m, plant.q)
    # la planta avanza un paso: comparar con la referencia del instante siguiente
    p_ref = np.vstack([traj.p[1:], traj.p[-1:]])
    err = np.linalg.norm(P - p_ref, axis=1) * 1e3
    i = TAU / m.kt
    jerk = np.gradient(np.gradient(np.gradient(P, dt, axis=0), dt, axis=0), dt, axis=0)
    sat = np.mean(np.any(np.abs(TAU) >= 0.98 * m.tau_lim, axis=1))
    metrics = dict(
        rms_mm=float(np.sqrt(np.mean(err ** 2))), max_mm=float(err.max()), final_mm=float(err[-1]),
        energia=float(np.sum(i ** 2) * dt), jerk=float(np.sqrt(np.mean(np.sum(jerk ** 2, 1)))),
        saturacion=float(sat), t_ctrl_us=float(np.mean(TT[1:])),
    )
    tau_ref = np.array([ctrl.dyn.inverse(a, b, c) for a, b, c in zip(q_ref, qd_ref, qdd_ref)])
    metrics["vibracion"] = vibration_index(TAU - tau_ref, dt)
    log_data = dict(t=traj.t, p=P, p_ref=p_ref, err_mm=err, q=Q, qd=QD, tau=TAU, q_ref=q_ref, qd_ref=qd_ref,
                    planta=type(plant).__name__, **INFO)
    return metrics, log_data


def vibration_index(tau, dt, f_cut=15.0):
    """Par RMS por encima de f_cut Hz [N m]: mide el castañeteo / vibración de los eslabones."""
    tau = np.asarray(tau, float)
    if len(tau) < 8:
        return 0.0
    F = np.fft.rfft(tau - tau.mean(0), axis=0)
    f = np.fft.rfftfreq(len(tau), dt)
    F[f < f_cut] = 0
    hf = np.fft.irfft(F, n=len(tau), axis=0)
    return float(np.sqrt(np.mean(np.sum(hf ** 2, 1))))


def run_solver(m, traj, solver_key, cold_start=False, solver=None, seed=0):
    s = solver or K.make_solver(solver_key, m)
    q_ref = np.array([K.ik_closed(m, p) for p in traj.p])
    rng = np.random.default_rng(seed)
    if cold_start:   # estado desconocido (encendido, colisión): semilla lejana
        p_prev = traj.p[0] + rng.normal(0, 0.30, 3)
        q_prev = rng.uniform(m.q_min, m.q_max, 3)
    else:            # seguimiento: semilla = solución del ciclo anterior
        p_prev, q_prev = traj.p[0] + 0.002, q_ref[0] + 0.01
    times, errs, ok, iters, flips = [], [], 0, [], 0
    for p, q in zip(traj.p, q_ref):
        r = s.fk(q, seed=p_prev)
        e = np.linalg.norm(r.x - p) if np.all(np.isfinite(r.x)) else np.inf
        good = r.ok and e < 2e-3
        flips += int(r.ok and np.isfinite(e) and r.x[2] > p[2] + 0.05)
        r2 = s.ik(p, seed=q_prev)
        e2 = np.max(np.abs(r2.x - q)) if np.all(np.isfinite(r2.x)) else np.inf
        good = good and r2.ok and e2 < np.radians(1.0)
        times.append(r.time_us + r2.time_us); iters.append(r.iters + r2.iters)
        errs.append(max(e, (e2 * m.L1) if np.isfinite(e2) else np.inf))
        ok += good
        p_prev = r.x if (r.ok and np.isfinite(e)) else None
        q_prev = r2.x if r2.ok else None
    errs = np.array(errs)
    finite = errs[np.isfinite(errs)]
    return dict(
        exito=ok / len(traj.p), t_med_us=float(np.median(times)), t_p95_us=float(np.percentile(times, 95)),
        err_max_mm=float(finite.max() * 1e3) if len(finite) else float("inf"),
        saltos_rama=int(flips), iter_med=float(np.median(iters)),
    )


def run_all(m, traj, payload=0.0, payload_estimate=0.0, cold_start=False,
            solvers=None, controllers=None, progress=None, seed=0, gains=None, plant=None):
    solvers = solvers or K.ORDER
    controllers = controllers or control.ORDER
    out = {"solvers": {}, "controllers": {}, "logs": {}}
    total = len(solvers) + len(controllers); done = 0
    for sk in solvers:
        out["solvers"][sk] = run_solver(m, traj, sk, cold_start, seed=seed)
        done += 1
        if progress: progress(done / total, f"Cinemática: {K.REGISTRY[sk].name}")
    for ck in controllers:
        met, lg = run_controller(m, traj, ck, payload, payload_estimate, gains=gains, plant=plant)
        out["controllers"][ck] = met; out["logs"][ck] = lg
        done += 1
        if progress: progress(done / total, f"Control: {control.CONTROLLERS[ck].name}")
    return out
