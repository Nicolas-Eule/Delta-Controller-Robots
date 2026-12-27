# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Cinemática inversa: solución analítica por familia y método numérico (DLS).

Orientación de la herramienta: la rutina pide un giro ψ alrededor de la
vertical y una inclinación β. En los brazos 6R el eje de avance de la
herramienta es el eje x del último eslabón (apunta hacia abajo con β = 0):
    R_d = Rz(ψ) Ry(90° − β)
En los robots de 4 GDL solo se controla ψ y en los de 3 GDL la orientación es
la que da el mecanismo.
"""
from __future__ import annotations

import math
import time

import numpy as np

from .robot import rot


class IKError(RuntimeError):
    pass


def wrap(a):
    return (np.asarray(a) + np.pi) % (2 * np.pi) - np.pi


def target_R(robot, giro=0.0, inclinacion=0.0):
    if robot.tarea == "6d":
        return rot("z", np.asarray(giro, float)) @ rot("y", np.asarray(math.pi / 2 - inclinacion))
    return rot("z", np.asarray(giro, float))


def yaw_of(R):
    return np.arctan2(R[..., 1, 0], R[..., 0, 0])


def pose_error(robot, q, p, R):
    """Error de tarea (posición [m] + orientación [rad] según el tipo de tarea) y jacobiano."""
    pc, Rc = robot.fk(q)
    J = robot.jacobian(q)
    if robot.tarea == "xyz":
        return p - pc, J[:3]
    if robot.tarea == "xyz+giro":
        return np.r_[p - pc, wrap(yaw_of(R) - yaw_of(Rc))], J[[0, 1, 2, 5]]
    e = 0.5 * sum(np.cross(Rc[:, i], R[:, i]) for i in range(3))
    if np.trace(Rc.T @ R) < 0:                       # más de 90° de diferencia: el producto cruz se debilita
        e = e / max(np.linalg.norm(e), 1e-9)
    return np.r_[p - pc, e], J


# ------------------------------------------------------------------ analítica
def _pick(robot, sols, seed):
    """Solución dentro de límites más cercana a la semilla (con vueltas de 2π)."""
    best, cost = None, np.inf
    for s in sols:
        s = np.array(s, float)
        k = robot.mrev
        s[k] += 2 * np.pi * np.round((seed[k] - s[k]) / (2 * np.pi))
        for sg in (-2 * np.pi, 2 * np.pi):
            bad = k & ((s < robot.q_min) | (s > robot.q_max))
            alt = s + sg
            fix = bad & (alt >= robot.q_min) & (alt <= robot.q_max)
            s = np.where(fix, alt, s)
        if np.any(s < robot.q_min - 1e-9) or np.any(s > robot.q_max + 1e-9):
            continue
        c = float(np.sum((s - seed) ** 2))
        if c < cost:
            best, cost = s, c
    return best


def _ik_6r(rb, p, R, seed):
    """6R con muñeca esférica (Pieper): ejes z, y, y, x, y, x."""
    o = rb.off
    a1, d1 = o[1][0], o[0][2] + o[1][2]
    L2 = o[2][2]
    f = np.array([o[3][0] + o[4][0], o[3][2] + o[4][2]])        # antebrazo (x, z): codo -> muñeca
    L3, d6 = math.hypot(*f), o[5][0] + rb.tcp[0]
    pw = p - R @ np.array([d6, rb.tcp[1], rb.tcp[2]])
    sols = []
    for front in (1, -1):
        if math.hypot(pw[0], pw[1]) < 1e-9:
            q1 = seed[0]
        else:
            q1 = math.atan2(front * pw[1], front * pw[0])
        x, z = front * math.hypot(pw[0], pw[1]) - a1, pw[2] - d1
        D = (x * x + z * z - L2 * L2 - L3 * L3) / (2 * L2 * L3)
        if abs(D) > 1 + 1e-12:
            continue
        g = math.atan2(f[0], f[1])                               # ángulo del antebrazo desde +z con q = 0
        for sg in (1, -1):
            c = sg * math.acos(max(-1, min(1, D)))               # ángulo entre brazo y antebrazo
            q2 = math.atan2(x, z) - math.atan2(L3 * math.sin(c), L2 + L3 * math.cos(c))
            q3 = c - g
            R36 = (rot("z", np.array(q1)) @ rot("y", np.array(q2 + q3))).T @ R
            s5 = math.hypot(R36[1, 0], R36[2, 0])
            if s5 < 1e-7:                                        # muñeca singular: q4 queda como estaba
                q4 = seed[3]
                S = rot("x", np.array(q4)).T @ R36
                q5 = 0.0 if R36[0, 0] > 0 else math.pi
                S = rot("y", np.array(q5)).T @ S
                sols.append([q1, q2, q3, q4, q5, math.atan2(S[2, 1], S[1, 1])])
                continue
            for sw in (1, -1):
                q5 = math.atan2(sw * s5, R36[0, 0])
                sols.append([q1, q2, q3, math.atan2(sw * R36[1, 0], -sw * R36[2, 0]), q5,
                             math.atan2(sw * R36[0, 1], sw * R36[0, 2])])
    return sols


def _ik_scara(rb, p, R, seed):
    """R R P R de ejes verticales."""
    o = rb.off
    L1, L2 = o[1][0], o[2][0] + o[3][0]
    r2 = p[0] ** 2 + p[1] ** 2
    D = (r2 - L1 ** 2 - L2 ** 2) / (2 * L1 * L2)
    if abs(D) > 1 + 1e-12:
        return []
    d = p[2] - (o[:, 2].sum() + rb.tcp[2])
    out = []
    for sg in (1, -1):
        q2 = sg * math.acos(max(-1, min(1, D)))
        q1 = math.atan2(p[1], p[0]) - math.atan2(L2 * math.sin(q2), L1 + L2 * math.cos(q2))
        out.append([q1, q2, d, float(yaw_of(R)) - q1 - q2])
    return out


def _ik_cartesiano(rb, p, R, seed):
    d = p - rb.off.sum(0) - rb.tcp
    q = [0.0, 0.0, 0.0]
    for i, j in enumerate(rb.joints[:3]):
        q[i] = d["xyz".index(j.eje)]
    return [q + [float(yaw_of(R))] * (rb.n - 3)]


def _ik_cilindrico(rb, p, R, seed):
    """R(z) P(z) P(x) R(z)."""
    q1 = math.atan2(p[1], p[0])
    o = rb.off
    return [[q1, p[2] - o[:, 2].sum() - rb.tcp[2], math.hypot(p[0], p[1]) - o[:, 0].sum() - rb.tcp[0], float(yaw_of(R)) - q1]]


def _ik_polar(rb, p, R, seed):
    """R(z) R(y) P(x) (Unimate)."""
    o = rb.off
    zc = o[0][2] + o[1][2]
    r, z = math.hypot(p[0], p[1]), p[2] - zc
    return [[math.atan2(p[1], p[0]), math.atan2(-z, r), math.hypot(r, z) - o[2][0] - rb.tcp[0]]]


def _ik_paletizador(rb, p, R, seed):
    """Giro + brazo + antebrazo por paralelogramo (ángulos absolutos) + giro final."""
    o = rb.off
    a1, d1, L2, L3 = o[1][0], o[0][2] + o[1][2], o[2][2], o[3][0]
    q1 = math.atan2(p[1], p[0])
    x = math.hypot(p[0], p[1]) - a1 - (o[4][0] + rb.tcp[0])
    z = p[2] - d1 - (o[4][2] + rb.tcp[2])
    D = (x * x + z * z - L2 * L2 - L3 * L3) / (2 * L2 * L3)
    if abs(D) > 1 + 1e-12:
        return []
    out = []
    for sg in (1, -1):
        c = sg * math.acos(max(-1, min(1, D)))
        q2 = math.atan2(x, z) - math.atan2(L3 * math.sin(c), L2 + L3 * math.cos(c))
        q3a = q2 + c - math.pi / 2                 # antebrazo: ángulo absoluto desde la horizontal
        out.append([q1, q2, q3a, float(yaw_of(R)) - q1])
    return out


ANALYTIC = {"antropomorfico": _ik_6r, "scara": _ik_scara, "cartesiano": _ik_cartesiano,
            "cilindrico": _ik_cilindrico, "polar": _ik_polar, "paletizador": _ik_paletizador}


def ik_analytic(robot, p, R, seed):
    fn = ANALYTIC.get(robot.analitica)
    if fn is None:
        raise IKError("Este robot no tiene solución analítica: use la numérica")
    q = _pick(robot, fn(robot, np.asarray(p, float), R, seed), np.asarray(seed, float))
    if q is None:
        raise IKError("punto fuera del alcance o de los límites")
    return q


def ik_numeric(robot, p, R, seed, tol=1e-9, itmax=200):
    """Mínimos cuadrados amortiguados: Δq = Jᵀ (J Jᵀ + λ² I)⁻¹ e, con λ que baja al converger."""
    q = np.array(seed, float); lam = 1e-2
    e, J = pose_error(robot, q, p, R); n0 = np.linalg.norm(e)
    for _ in range(itmax):
        if n0 < tol:
            break
        dq = J.T @ np.linalg.solve(J @ J.T + lam ** 2 * np.eye(len(e)), e)
        dq *= min(1.0, 0.5 / max(np.abs(dq).max(), 1e-12))
        qn = np.clip(q + dq, robot.q_min, robot.q_max)
        en, Jn = pose_error(robot, qn, p, R); nn = np.linalg.norm(en)
        if nn < n0:
            q, e, J, n0, lam = qn, en, Jn, nn, max(lam * 0.2, 1e-7)
        else:
            lam *= 5
            if lam > 10:
                break
    if n0 > 1e-6:
        raise IKError("la cinemática numérica no convergió (punto fuera de alcance o singular)")
    return q


SOLVERS = {"analitica": ("Analítica (cerrada)", ik_analytic), "numerica": ("Numérica (DLS)", ik_numeric)}


def seeds(robot):
    rng = np.random.default_rng(0)
    return [robot.home] + list(rng.uniform(robot.q_min, robot.q_max, (30, robot.n)))


def solve_path(robot, P, giro, inclinacion=0.0, solver="analitica", seed=None):
    """IK de toda la rutina con continuidad. Devuelve q (N, n) y el tiempo medio por punto [µs]."""
    fn = SOLVERS[solver][1]
    Rd = target_R(robot, np.asarray(giro, float), inclinacion)
    Q = np.empty((len(P), robot.n))
    first = None
    for s in ([seed] if seed is not None else seeds(robot)):
        try:
            first = fn(robot, P[0], Rd[0], np.asarray(s, float)); break
        except IKError as e:
            err = e
    if first is None:
        raise IKError(f"El inicio de la rutina, {np.round(P[0] * 1e3)} mm, no es alcanzable ({err})")
    q, t0 = first, time.perf_counter()
    for k in range(len(P)):
        try:
            q = fn(robot, P[k], Rd[k], q)
        except IKError as e:
            raise IKError(f"La rutina no es alcanzable en {np.round(P[k] * 1e3)} mm: {e}") from None
        Q[k] = q
    us = (time.perf_counter() - t0) / len(P) * 1e6
    jump = np.abs(np.diff(Q, axis=0)) if len(Q) > 1 else np.zeros((1, robot.n))
    if np.any(jump > np.where(robot.mrev, 0.35, 0.05)):
        k = int(np.argmax(jump.max(1)))
        raise IKError(f"El robot tendría que cambiar de configuración cerca de {np.round(P[k] * 1e3)} mm (singularidad o límite)")
    return Q, us


def manipulability(robot, q):
    """Número de condición del jacobiano de posición (1 = isotrópico)."""
    J = robot.jacobian(q)[:3]
    s = np.linalg.svd(J, compute_uv=False)
    return float(s[0] / max(s[-1], 1e-9))
