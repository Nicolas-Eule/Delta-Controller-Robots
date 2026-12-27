# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Estudio completo del artículo: cada robot × cada rutina × cada cinemática × cada ley de control (todo en simulación).

    python tools/estudio.py                 -> docs/resultados/estudio.csv, estudio_descriptores.json, cinematica.csv
Guarda además los registros completos en salida/estudio/*.npz, que usan tools/figuras_estudio.py y tools/animaciones.py.
"""
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
import numpy as np

from delta_core import benchmark, control, trajectory
from delta_core import kinematics as KD
from delta_core.industrial import kinematics as K, library, recommend as RC, routines as RT
from delta_core.kinematics.analytic import fk_closed, ik_closed
from delta_core.model import DeltaModel
from delta_core.recommender import rank_measured

OUT, LOG = os.path.join(R, "docs", "resultados"), os.path.join(R, "salida", "estudio")
RUT = [k for k in RT.FIELDS if k != "puntos"]
RUT_DELTA = {"pick_place": dict(ancho=0.12, alto=0.025, T=0.8), "circulo": dict(radio=0.05, T=2.0), "helice": dict(radio=0.05, altura=0.05, T=3.0),
             "ocho": dict(ancho=0.10, T=2.5), "cuadrado": dict(lado=0.10, T=2.0)}
TOL = {"delta": 3.0}                                     # mm; los demás, 1 mm
CAMPOS = ["robot", "rutina", "cinematica", "ley", "puesto", "puntaje", "cumple", "rms_mm", "max_mm", "contorno_mm", "ang_deg", "energia", "vibracion", "par_pico", "ik_us", "ik_err_mm", "ctrl_us"]


def contorno(p, ref):
    d = [np.sqrt(((ref - x) ** 2).sum(1).min()) for x in p[::2]]
    return float(max(d) * 1e3)


def industrial(a):
    key, kind = a
    rb = library.load(os.path.join(library.FACTORY, key + ".toml")); kg = rb.carga_max / 3; t = RT.build(rb, kind)
    from delta_core.industrial import simulate as S
    logs = {}; sim = S.simulate

    def espia(robot, pl, ley, **kw):
        r = sim(robot, pl, ley, **kw); logs[ley] = r[1]; return r
    S.simulate = espia
    try:
        r = RC.recommend(rb, t, kg, True, 1.0)
    finally:
        S.simulate = sim
    filas = [dict(robot=key, rutina=kind, cinematica=f["cinematica"], ley=f["ley"], puesto=i + 1, puntaje=f["puntaje"], cumple=f["cumple"], rms_mm=f["rms_mm"], max_mm=f["max_mm"],
                  contorno_mm=contorno(logs[f["ley"]]["p"], t.p), ang_deg=f["ang_deg"], energia=f["energia_J"], vibracion=f["vibracion"], par_pico=f["par_pico"], ik_us=f["ik_us"],
                  ik_err_mm=f["ik_err_mm"], ctrl_us=f["ctrl_us"]) for i, f in enumerate(r["ranking"])]
    b = r["mejor"]["ley"]; d = {f"{l}_{k}": logs[l][k].astype(np.float32) for l in logs for k in ("q", "tau", "p", "err_mm")}
    np.savez_compressed(os.path.join(LOG, f"{key}__{kind}.npz"), t=t.t, p_ref=t.p, q_ref=logs[b]["q_ref"], tau_req=logs[b]["tau_req"], mejor=b, cin=r["mejor"]["cinematica"], **d)
    return filas, (key, kind, dict(r["descriptores"], razones=r["razones"], fallos=r["fallos"], duracion=float(t.duration), carga=kg))


def descriptores_delta(m, q, qd):
    """Composición del par del Delta sobre la trayectoria de referencia, y el par total que pide el modelo."""
    from delta_core.dynamics import DeltaDynamics
    dyn = DeltaDynamics(m); qdd = np.gradient(qd, m.dt, axis=0); z = np.zeros(3); T = [dyn.terms(a, v) for a, v in zip(q, qd)]; G = np.array([dyn.inverse(a, z, z) for a in q])
    propio = np.array([np.diag(t[0]) * a for t, a in zip(T, qdd)]); inercia = np.array([t[0] @ a for t, a in zip(T, qdd)]); h = np.array([t[1] for t in T]); fr = np.array([dyn.friction(v) for v in qd])
    part = dict(inercia=propio, acople=inercia - propio, coriolis=h - G, gravedad=G, friccion=fr); rm = {k: float(np.sqrt(np.mean(v ** 2))) for k, v in part.items()}; tot = sum(rm.values()); full = inercia + h + fr
    M = np.array([np.diag(t[0]) for t in T])
    return dict({k: v / tot for k, v in rm.items()}, var_inercia=float((M.max(0) / M.min(0) - 1).max()), uso_par=float(np.abs(full).max() / m.tau_lim), uso_vel=None, razones=[]), full


def delta(a):
    _, kind = a
    m = DeltaModel.load(); t = trajectory.build(kind, dt=m.dt, **RUT_DELTA[kind]); r = benchmark.run_all(m, t); rk = rank_measured(r, dict(tolerancia_mm=TOL["delta"]))
    filas = []
    for i, c in enumerate(rk):
        s, l = r["solvers"][c.solver], r["controllers"][c.controller]; lg = r["logs"][c.controller]
        filas.append(dict(robot="delta", rutina=kind, cinematica=c.solver, ley=c.controller, puesto=i + 1, puntaje=c.score, cumple=c.pred["error_max_mm"] <= TOL["delta"], rms_mm=c.pred["error_mm"],
                          max_mm=c.pred["error_max_mm"], contorno_mm=contorno(lg["p"], lg["p_ref"]), ang_deg=0.0, energia=l["energia"], vibracion=l["vibracion"],
                          par_pico=float(np.abs(lg["tau"]).max() / m.tau_lim), ik_us=s["t_med_us"], ik_err_mm=s["err_max_mm"], ctrl_us=l["t_ctrl_us"]))
    b = rk[0].controller; L = r["logs"]; ff = L["ff"]; d, full = descriptores_delta(m, ff["q_ref"], ff["qd_ref"]); d.update(duracion=float(t.duration), carga=0.0)
    dd = {f"{l}_{k}": np.asarray(L[l][k], np.float32) for l in L for k in ("q", "tau", "p", "err_mm")}
    np.savez_compressed(os.path.join(LOG, f"delta__{kind}.npz"), t=t.t, p_ref=ff["p_ref"], q_ref=ff["q_ref"], tau_req=full, mejor=b, cin=rk[0].solver, **dd)
    return filas, ("delta", kind, d)


def cinematica(key):
    """Fiabilidad y tiempo de la cinemática inversa en 300 posturas al azar, con semilla cercana y lejana."""
    rng = np.random.default_rng(7); filas = []; N = 300
    rb = library.load(os.path.join(library.FACTORY, key + ".toml")); lo, hi = rb.q_min, rb.q_max; m_ = 0.08 * (hi - lo); Q = rng.uniform(lo + m_, hi - m_, (N, rb.n))
    for s in K.SOLVERS:
        for modo in ("cercana", "lejana"):
            ok = misma = 0; tt = []; err = []
            for q in Q:
                p, Rm = rb.fk(q)
                if rb.tarea != "6d":
                    Rm = K.target_R(rb, np.array(float(K.yaw_of(Rm))))
                seed = np.clip(q + rng.normal(0, 0.05, rb.n) * (hi - lo) * 0.2, lo, hi) if modo == "cercana" else rng.uniform(lo, hi)
                t0 = time.perf_counter()
                try:
                    x = K.SOLVERS[s][1](rb, p, Rm, seed)
                except K.IKError:
                    tt.append(time.perf_counter() - t0); continue
                tt.append(time.perf_counter() - t0); e = np.linalg.norm(rb.fk(x)[0] - p) * 1e3; err.append(e); ok += e < 1e-2
                misma += np.abs(np.where(rb.mrev, (x - q + np.pi) % (2 * np.pi) - np.pi, x - q)).max() < 1e-3
            filas.append(dict(robot=key, cinematica=s, semilla=modo, exito_pct=100 * ok / N, misma_rama_pct=100 * misma / N, tiempo_us=float(np.median(tt) * 1e6), err_max_mm=max(err) if err else ""))
    return filas


def guardar(n, rows, campos=None):
    with open(os.path.join(OUT, n), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, campos or list(rows[0])); w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.5g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); os.makedirs(LOG, exist_ok=True)
    J = [(delta, ("delta", k)) for k in RUT_DELTA] + [(industrial, (r, k)) for r in library.ORDEN for k in RUT]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        kin = [ex.submit(cinematica, r) for r in library.ORDEN]; fs = [ex.submit(f, a) for f, a in J]; F, D = [], {}
        for (_, a), f in zip(J, fs):
            rows, (r, k, d) = f.result(); F += rows; D.setdefault(r, {})[k] = d; print(*a, rows[0]["cinematica"], rows[0]["ley"], f"{rows[0]['max_mm']:.2f} mm", flush=True)
        guardar("cinematica.csv", [x for f in kin for x in f.result()])
    guardar("estudio.csv", F, CAMPOS)
    with open(os.path.join(OUT, "estudio_descriptores.json"), "w", encoding="utf-8") as f:
        json.dump(D, f, ensure_ascii=False, indent=1, default=float)
