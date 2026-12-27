# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Ejecutor de rutinas: planifica con el método de cinemática elegido y cierra
el lazo con la ley de control elegida, sobre cualquier RobotInterface.

Seguridad: límites articulares, límite de par, aborto si el error de
seguimiento supera 'abort_mm', y paro externo (threading.Event).
"""
from __future__ import annotations

import time

import numpy as np

from . import control
from . import kinematics as K
from . import trajectory as T
from .kinematics.analytic import fk_closed


class ExecutionError(RuntimeError):
    pass


def plan_joint_reference(m, traj, solver, q_seed=None):
    """IK de toda la rutina con el método elegido (semilla = muestra anterior)."""
    q, seed = [], q_seed
    t_solve = []
    for p in traj.p:
        r = solver.ik(p, seed=seed)
        if not r.ok or not np.all(np.isfinite(r.x)):
            raise ExecutionError(f"{solver.name} no encontró la IK en p = {np.round(p * 1000, 1)} mm")
        q.append(r.x); seed = r.x; t_solve.append(r.time_us)
    q = np.array(q)
    if not all(m.in_joint_limits(x) for x in q):
        raise ExecutionError("La rutina sale de los límites articulares")
    dt = traj.t[1] - traj.t[0]
    qd = np.gradient(q, dt, axis=0)
    qdd = np.gradient(qd, dt, axis=0)
    return q, qd, qdd, float(np.mean(t_solve))


def execute(m, robot, traj, solver_key, ctrl_key, payload_estimate=0.0, realtime=None,
            stop_event=None, on_state=None, state_every=8, abort_mm=40.0, gains=None):
    realtime = robot.is_real if realtime is None else realtime
    solver = K.make_solver(solver_key, m)
    ctrl = control.make_controller(ctrl_key, m, payload_estimate, gains)
    q0, _, _ = robot.read()
    q_ref, qd_ref, qdd_ref, t_ik = plan_joint_reference(m, traj, solver, q_seed=q0)
    dt = traj.t[1] - traj.t[0]
    ctrl.reset(q_ref, qd_ref, qdd_ref, dt)
    robot.set_mode(ctrl.mode)
    n = len(traj.t)
    P = np.zeros((n, 3)); Q = np.zeros((n, 3)); TAU = np.zeros((n, 3)); TT = np.zeros(n); TF = np.zeros(n)
    QD = np.zeros((n, 3)); TS = np.zeros(n)
    INFO = {k: np.zeros((n, 3)) for k in ("tau_ff", "tau_fb", "cmd", "s", "qd_hat")}
    t_start = time.perf_counter()
    p_est = traj.p[0]
    t_next = time.perf_counter()
    q, qd, tau = robot.read()
    for k in range(n):
        if stop_event is not None and stop_event.is_set():
            robot.enable(False)
            raise ExecutionError("Paro solicitado por el operario")
        (mode, cmd), tus = ctrl.timed_step(k, q, qd)
        for key in INFO:
            if key in ctrl.info:
                INFO[key][k] = ctrl.info[key]
        if mode != "position":
            cmd = np.clip(cmd, -m.tau_lim, m.tau_lim)
        robot.write(mode, cmd)
        if realtime:                                   # ritmo de tiempo real (motores o animación)
            t_next += dt
            rem = t_next - time.perf_counter()
            if rem > 0.002:
                time.sleep(rem - 0.0015)
            while time.perf_counter() < t_next:
                pass
        q, qd, tau = robot.read()
        r = solver.fk(q, seed=p_est)                    # estimación cartesiana con el método elegido
        p_est = r.x if r.ok else (fk_closed(m, q) if fk_closed(m, q) is not None else p_est)
        P[k], Q[k], TAU[k], TT[k], TF[k] = p_est, q, tau, tus, r.time_us
        QD[k], TS[k] = qd, time.perf_counter() - t_start
        k_ref = min(k + 1, n - 1)
        if np.linalg.norm(p_est - traj.p[k_ref]) * 1e3 > abort_mm:
            robot.enable(False)
            raise ExecutionError(f"Error de seguimiento > {abort_mm} mm: se detuvo el robot")
        if not m.in_joint_limits(q, -0.05):
            robot.enable(False)
            raise ExecutionError("Se excedió un límite articular: se detuvo el robot")
        if on_state and k % state_every == 0:
            on_state(dict(k=k, n=n, t=float(traj.t[k]), q=q.tolist(), p=p_est.tolist(), tau=tau.tolist()))
    p_ref = np.vstack([traj.p[1:], traj.p[-1:]])
    # error contra la cinemática exacta de lo medido (independiente del método)
    P_true = np.array([fk_closed(m, x) for x in Q])
    err = np.linalg.norm(P_true - p_ref, axis=1) * 1e3
    i = TAU / m.kt
    jerk = np.gradient(np.gradient(np.gradient(P_true, dt, axis=0), dt, axis=0), dt, axis=0)
    metrics = dict(
        rms_mm=float(np.sqrt(np.mean(err ** 2))), max_mm=float(err.max()), final_mm=float(err[-1]),
        energia=float(np.sum(i ** 2) * dt), jerk=float(np.sqrt(np.mean(np.sum(jerk ** 2, 1)))),
        saturacion=float(np.mean(np.any(np.abs(TAU) >= 0.98 * m.tau_lim, axis=1))),
        t_ctrl_us=float(np.mean(TT[1:])), t_fk_us=float(np.mean(TF)), t_ik_us=t_ik,
    )
    from .benchmark import vibration_index
    tau_ref = np.array([ctrl.dyn.inverse(a, b, c) for a, b, c in zip(q_ref, qd_ref, qdd_ref)])
    metrics["vibracion"] = vibration_index(TAU - tau_ref, dt)
    metrics["periodo_ms"] = float(np.mean(np.diff(TS)) * 1e3) if n > 1 else 0.0
    log = dict(t=traj.t, p=P_true, p_est=P, p_ref=p_ref, err_mm=err, q=Q, qd=QD, tau=TAU, q_ref=q_ref, qd_ref=qd_ref,
               t_real=TS, controlador=ctrl_key, via=ctrl.via, ganancias=dict(ctrl.g), **INFO)
    return metrics, log


LOG_KEYS = ("t", "q", "q_ref", "qd", "qd_ref", "qd_hat", "cmd", "tau", "tau_ff", "tau_fb", "s", "err_mm", "t_real")


def control_log_payload(log, every=2):
    """Registro del lazo de control decimado y en listas (para MQTT / JSON)."""
    if not log:
        return None
    out = {k: np.asarray(log[k])[::every].round(6).tolist() for k in LOG_KEYS if k in log}
    for k in ("controlador", "via", "ganancias"):
        if k in log:
            out[k] = log[k]
    out["decimado"] = every
    return out


def control_log_arrays(payload):
    """Inverso de control_log_payload."""
    if not payload:
        return None
    out = {k: np.asarray(v, float) for k, v in payload.items() if k in LOG_KEYS}
    for k in ("controlador", "via", "ganancias"):
        if k in payload:
            out[k] = payload[k]
    return out


def move_to(m, robot, p_target, speed=0.08, solver_key="analitico", ctrl_key="pid", **kw):
    """Lleva el efector a p_target con un perfil quíntico."""
    q, _, _ = robot.read()
    p0 = fk_closed(m, q)
    d = float(np.linalg.norm(np.asarray(p_target) - p0))
    if d < 1e-4:
        return None
    traj = T.point_to_point(p0, p_target, max(0.4, 1.875 * d / speed), m.dt)
    return execute(m, robot, traj, solver_key, ctrl_key, **kw)
