# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Planta simulada, métricas y herramientas de optimización.

La planta NO es el modelo del controlador: tiene 10 % más de masa e inercia,
30 % más de fricción, un accionamiento con lazo de corriente (τ_i = 1 ms),
un ciclo de retardo de comunicación, encoder de 17 bits en el eje del motor
(antes de una reducción de 100:1), límite de par y
límite de velocidad. Así los resultados incluyen error de modelo.
"""
from __future__ import annotations

import dataclasses as dc

import numpy as np

from ..benchmark import vibration_index
from . import control as C
from .kinematics import solve_path, target_R
from .routines import retime

SUB = 2                      # subpasos de integración por periodo de control
TAU_I = 1e-3                 # constante de tiempo del lazo de corriente [s]
ENC = 2 * np.pi / 2 ** 17 / 100    # rad a la salida del reductor (o 0,1·ENC m en los ejes lineales)
MARGEN = 0.90                # uso máximo del par y la velocidad al buscar el tiempo mínimo


class SimError(RuntimeError):
    pass


@dc.dataclass
class Plan:
    task: object
    q: np.ndarray
    qd: np.ndarray
    qdd: np.ndarray
    tau: np.ndarray          # par nominal requerido
    ik_us: float


def plan(robot, task, solver="analitica", seed=None):
    q, us = solve_path(robot, task.p, task.giro, task.inclinacion, solver, seed)
    qd = np.gradient(q, task.dt, axis=0); qdd = np.gradient(qd, task.dt, axis=0)
    return Plan(task, q, qd, qdd, robot.inverse(q, qd, qdd), us)


def requirements(robot, pl):
    """Uso de par y velocidad por eje (1 = límite) y margen a los límites articulares."""
    return dict(par=np.abs(pl.tau).max(0) / robot.tau_max, vel=np.abs(pl.qd).max(0) / robot.v_max,
                margen=np.minimum(pl.q.min(0) - robot.q_min, robot.q_max - pl.q.max(0)))


def max_speed(robot, pl, margen=MARGEN):
    """Mayor factor de velocidad k con el que la misma ruta cumple par y velocidad.

    Al recorrer la ruta k veces más rápido:  τ(k) = k² (M q̈ + C q̇) + G + b k q̇ + τ_c sgn(q̇).
    Devuelve (k, "par"|"velocidad", índice del eje)."""
    M, h = robot.dynamics(pl.q, pl.qd)
    _, g = robot.dynamics(pl.q, np.zeros_like(pl.qd))
    A = (M @ pl.qdd[..., None])[..., 0] + h - g
    kv = margen * robot.v_max / np.maximum(np.abs(pl.qd).max(0), 1e-9)
    c = robot.tau_c * np.sign(pl.qd)

    def use(k):
        return (np.abs(k * k * A + g + robot.bv * k * pl.qd + c) / (margen * robot.tau_max)).max(0)
    hi = float(min(kv.min(), 50.0)); why, ax = "velocidad", int(np.argmin(kv))
    if use(hi).max() > 1:
        why, lo, h_ = "par", 0.0, hi
        for _ in range(40):
            mid = 0.5 * (lo + h_)
            if use(mid).max() > 1:
                h_ = mid
            else:
                lo = mid
        ax, hi = int(np.argmax(use(h_))), lo
    return max(hi, 1e-3), why, ax


def simulate(robot, pl, ley="ctc", gains=None, carga=0.0, carga_conocida=True, mismatch=True, stop=None, progress=None,
             abort_mm=None):
    """Ejecuta la rutina planificada con la ley dada. Devuelve (métricas, registro)."""
    ctrl_model = robot.with_payload(carga if carga_conocida else 0.0)
    real = robot.with_payload(carga)
    if mismatch:
        real = real.perturbed()
    ctrl = C.LAWS[ley](ctrl_model, gains)
    dt, n, N = pl.task.dt, robot.n, len(pl.q)
    ctrl.reset(pl.q, pl.qd, pl.qdd, dt)
    enc = np.where(robot.mrev, ENC, ENC * 0.1)
    q, v = pl.q[0].copy(), pl.qd[0].copy()
    _, tau = real.dynamics(q, v)                              # arranca sostenido (frenos): par de gravedad
    cmd_prev = tau.copy()
    Q = np.empty((N, n)); TAU = np.empty((N, n)); US = np.empty(N); W = 0.0
    h = dt / SUB
    abort = abort_mm or max(50.0, 0.12e3 * np.linalg.norm(robot.centro))
    for k in range(N):
        if stop is not None and stop.is_set():
            raise SimError("Simulación detenida por el usuario")
        Q[k], TAU[k] = q, tau
        if k % 25 == 0:
            if progress:
                progress(k / N)
            if np.linalg.norm(real.fk(q)[0] - pl.task.p[k]) * 1e3 > abort or not np.all(np.isfinite(q)):
                raise SimError(f"{C.LAWS[ley].name}: el robot se alejó más de {abort:.0f} mm de la ruta (el control no la sigue)")
        cmd, US[k] = ctrl.step(k, np.round(q / enc) * enc)
        for _ in range(SUB):
            tau = tau + (cmd_prev - tau) * (1 - np.exp(-h / TAU_I))
            over = (np.abs(v) > robot.v_max * 1.05) & (np.sign(tau) == np.sign(v))
            t_eff = np.where(over, 0.0, tau)                  # el variador corta al pasar la velocidad máxima
            M, hh = real.dynamics(q, v)
            # fricción semiimplícita: estable con Coulomb suavizada
            v0 = np.where(robot.mrev, 0.02, 0.005)
            D = real.bv + real.tau_c / np.maximum(np.abs(v), v0)
            v = np.linalg.solve(M + h * np.diag(D), M @ v + h * (t_eff - hh))
            q = q + h * v
            W += float(np.abs(t_eff * v).sum()) * h
        cmd_prev = cmd
    P, R = real.fk(Q)
    err = np.linalg.norm(P - pl.task.p, axis=1) * 1e3
    if robot.tarea == "xyz":
        ang = np.zeros(N)
    else:
        Rd = target_R(robot, pl.task.giro, pl.task.inclinacion)
        ang = np.degrees(np.arccos(np.clip((np.einsum("bij,bij->b", Rd, R) - 1) / 2, -1, 1)))
    met = dict(rms_mm=float(np.sqrt(np.mean(err ** 2))), max_mm=float(err.max()), final_mm=float(err[-1]),
               ang_deg=float(ang.max()), energia_J=W, par_pico=float((np.abs(TAU) / robot.tau_max).max()),
               saturacion=float(np.mean(np.any(np.abs(TAU) >= 0.98 * robot.tau_max, 1))),
               vibracion=vibration_index((TAU - pl.tau) / robot.tau_max * 100, dt, 25.0), ctrl_us=float(np.median(US)),
               duracion_s=pl.task.duration)
    log = dict(t=pl.task.t, p_ref=pl.task.p, p=P, err_mm=err, ang_deg=ang, q=Q, q_ref=pl.q, tau=TAU, tau_req=pl.tau, ley=ley)
    return met, log


WEIGHTS = dict(rms_mm=0.40, max_mm=0.20, energia_J=0.15, vibracion=0.15, ctrl_us=0.10)


def compare(robot, pl, leyes=None, tol_mm=None, **kw):
    """Simula todas las leyes y las ordena. Puntaje = suma ponderada de métricas normalizadas (menor es mejor);
    las que no cumplen la tolerancia van al final,
    ordenadas por su error máximo."""
    leyes = leyes or C.ORDER
    prog = kw.pop("progress", None); res = {}
    for i, l in enumerate(leyes):
        try:
            res[l] = simulate(robot, pl, l, progress=(lambda f, i=i: prog((i + f) / len(leyes))) if prog else None, **kw)
        except SimError as e:
            if kw.get("stop") is not None and kw["stop"].is_set():
                raise
            res[l] = (None, str(e))
    ok = {l: m for l, (m, _) in res.items() if m}
    score = {}
    for l, m in ok.items():
        s = 0.0
        for k, w in WEIGHTS.items():
            vals = [x[k] for x in ok.values()]; lo, hi = min(vals), max(vals)
            s += w * ((m[k] - lo) / (hi - lo) if hi > lo else 0.0)
        score[l] = 10.0 + m["max_mm"] / tol_mm if tol_mm and m["max_mm"] > tol_mm else s
    return res, sorted(score, key=score.get), score


def fastest(robot, task, ley, tol_mm, solver="analitica", iters=7, stop=None, progress=None, **kw):
    """Productividad: mayor velocidad con la que la ley mantiene el error máximo ≤ tol_mm (bisección simulando).
    Devuelve (factor, duración [s], métricas) o None si no cumple ni a baja velocidad."""
    base = plan(robot, task, solver)
    pay = robot.with_payload(kw.get("carga", 0.0))
    kmax = max_speed(pay, base, margen=1.0)[0]

    def run(k):
        pl = plan(robot, retime(task, k), solver)
        try:
            m, _ = simulate(robot, pl, ley, stop=stop, **kw)
        except SimError:
            if stop is not None and stop.is_set():
                raise
            return None
        return m if m["max_mm"] <= tol_mm else None
    best = run(kmax); lo, hi = 0.0, kmax
    if best is not None:
        return kmax, task.duration / kmax, best
    for i in range(iters):
        mid = 0.5 * (lo + hi); m = run(mid)
        if progress:
            progress((i + 1) / iters)
        if m is None:
            hi = mid
        else:
            lo, best = mid, m
    return (lo, task.duration / lo, best) if best else None
