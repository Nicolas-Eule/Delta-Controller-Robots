# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Recomendación automática para los robots industriales.

Cada robot prueba en su propio gemelo las combinaciones de cinemática inversa y ley de control para la rutina pedida, las
ordena con la misma función de costo de `simulate.compare` y explica el resultado con descriptores físicos de la rutina.
"""
from __future__ import annotations

import numpy as np

from . import control as C
from . import simulate as S
from .kinematics import SOLVERS, IKError


def descriptors(robot, pl):
    """De qué está hecho el par de la rutina. Fracciones RMS, normalizadas por el par máximo de cada eje."""
    M, h = robot.dynamics(pl.q, pl.qd); _, g = robot.dynamics(pl.q, np.zeros_like(pl.qd))
    d = np.einsum("bii->bi", M)
    propio = d * pl.qdd; inercia = (M @ pl.qdd[..., None])[..., 0]
    parts = dict(inercia=propio, acople=inercia - propio, coriolis=h - g, gravedad=g, friccion=robot.friction(pl.qd))
    r = {k: float(np.sqrt(np.mean((v / robot.tau_max) ** 2))) for k, v in parts.items()}
    tot = sum(r.values()) or 1.0
    out = {k: v / tot for k, v in r.items()}
    out["var_inercia"] = float((d.max(0) / d.min(0) - 1).max())
    q = S.requirements(robot, pl)
    out["uso_par"], out["uso_vel"] = float(q["par"].max()), float(q["vel"].max())
    J = robot.jacobian(pl.q[len(pl.q) // 2])[:3]; s = np.linalg.svd(J, compute_uv=False)
    out["kappa"] = float(s[0] / max(s[-1], 1e-9))
    return out


def recommend(robot, task, carga=0.0, carga_conocida=True, tol_mm=1.0, stop=None, progress=None, gains=None):
    """Devuelve dict con el ranking [(cinemática, ley, puntaje, métricas)], el mejor, los descriptores y las razones."""
    pay = robot.with_payload(carga if carga_conocida else 0.0); plans, fallos = {}, {}
    for s in SOLVERS:
        if s == "analitica" and not robot.analitica:
            continue
        try:
            plans[s] = S.plan(pay, task, s)
        except IKError as e:
            fallos[s] = str(e)
    if not plans:
        raise IKError("; ".join(f"{SOLVERS[k][0]}: {v}" for k, v in fallos.items()))
    base = next(iter(plans.values()))
    # Las dos cinemáticas dan la misma ruta articular cuando convergen a la misma rama: basta simular una vez cada ley.
    grupos = []
    for s, pl in plans.items():
        for g in grupos:
            if np.abs(pl.q - plans[g[0]].q).max() < 1e-5:
                g.append(s); break
        else:
            grupos.append([s])
    filas, logs, errores = [], {}, {}
    for i, g in enumerate(grupos):
        res, _, _ = S.compare(robot, plans[g[0]], tol_mm=tol_mm, carga=carga, carga_conocida=carga_conocida, gains=gains, stop=stop,
                              progress=(lambda f, i=i: progress((i + f) / len(grupos))) if progress else None)
        for l, (m, lg) in res.items():
            if not m:
                errores[l] = lg; continue
            for s in g:
                pl = plans[s]; e = float(np.linalg.norm(pay.fk(pl.q)[0] - task.p, axis=1).max() * 1e3)
                filas.append(dict(cinematica=s, ley=l, ik_us=pl.ik_us, ik_err_mm=e, computo_us=pl.ik_us + m["ctrl_us"], **m)); logs[s, l] = lg
    if not filas:
        raise S.SimError("Ninguna ley siguió la rutina: baje la velocidad o la carga")
    W = dict(S.WEIGHTS); W["computo_us"] = W.pop("ctrl_us")
    for f in filas:
        f["puntaje"] = 0.0
    for k, w in W.items():
        v = np.array([f[k] for f in filas]); lo, hi = v.min(), v.max()
        for f in filas:
            f["puntaje"] += w * (f[k] - lo) / (hi - lo) if hi > lo else 0.0
    for f in filas:
        f["cumple"] = f["max_mm"] <= tol_mm
        if not f["cumple"]:
            f["puntaje"] = 10.0 + f["max_mm"] / tol_mm
    filas.sort(key=lambda f: f["puntaje"])
    d = descriptors(pay, base); b = filas[0]
    return dict(mejor=b, ranking=filas, descriptores=d, razones=reasons(d, filas), log=logs[b["cinematica"], b["ley"]], fallos=fallos | errores, plan=plans[b["cinematica"]])


def reasons(d, filas):
    """Explicación en frases cortas, a partir de los números."""
    b = filas[0]; R = []
    por_ley = {}
    for f in filas:
        por_ley.setdefault(f["ley"], f)
    pid = por_ley.get("pid")
    if b["ley"] != "pid" and pid:
        R.append(f"El error máximo es {pid['max_mm'] / max(b['max_mm'], 1e-9):.1f} veces menor que con PID ({b['max_mm']:.2f} frente a {pid['max_mm']:.2f} mm).")
    otras = [f for k, f in por_ley.items() if k not in (b["ley"], "pid")]
    if otras:
        s = min(otras, key=lambda f: f["puntaje"]); dif = 100 * (s["max_mm"] / max(b["max_mm"], 1e-9) - 1)
        R.append(f"La segunda opción es {C.LAWS[s['ley']].name}: su error máximo es {abs(dif):.0f} % {'mayor' if dif > 0 else 'menor'} y su cómputo es de {s['computo_us']:.0f} µs frente a {b['computo_us']:.0f} µs.")
    if d["gravedad"] > 0.35:
        R.append(f"La gravedad es el {100 * d['gravedad']:.0f} % del par: conviene un control que la conozca.")
    if d["acople"] + d["coriolis"] > 0.15:
        R.append(f"El {100 * (d['acople'] + d['coriolis']):.0f} % del par viene del acople entre ejes, que un PID por eje no ve.")
    else:
        R.append(f"Los ejes están casi desacoplados ({100 * (d['acople'] + d['coriolis']):.0f} % del par): un modelo simple rinde casi igual que uno completo.")
    if d["var_inercia"] > 0.3:
        R.append(f"La inercia de un eje cambia {100 * d['var_inercia']:.0f} % durante la rutina.")
    if not b["cumple"]:
        R.append("Ninguna opción cumple la tolerancia a esta velocidad.")
    return R
