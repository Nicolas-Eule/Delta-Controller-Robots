# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Reproduce los experimentos del README (todos en simulación) y escribe docs/resultados/*.csv.

Uso:  python tools/experimentos.py            (unos 3 minutos con 4 núcleos)
      python tools/figuras.py                 (dibuja docs/img/*.png; requiere matplotlib)
"""
import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np                                                          # noqa: E402
from delta_core import benchmark, control, feasibility, trajectory          # noqa: E402
from delta_core.industrial import control as C, library, load, routines as RT, simulate as S  # noqa: E402
from delta_core.model import DeltaModel                                     # noqa: E402

OUT = os.path.join(ROOT, "docs", "resultados")
RUT = {"pick_place": dict(ancho=0.12, alto=0.025, T=0.8), "circulo": dict(radio=0.05, T=2.0),
       "helice": dict(radio=0.05, altura=0.05, T=3.0), "cuadrado": dict(lado=0.10, T=2.0)}
TOL_DELTA, TOL_IND = 3.0, 1.0      # mm de error máximo


def contorno(P, ruta):
    """Error de contorno: distancia máxima del TCP a la ruta, sin contar el retraso en el tiempo [mm]."""
    a, d = ruta[:-1], np.diff(ruta, axis=0); L = np.maximum((d ** 2).sum(1), 1e-18); out = 0.0
    for p in P[::2]:
        u = np.clip(((p - a) * d).sum(1) / L, 0, 1)
        out = max(out, float(np.sqrt((((a + u[:, None] * d) - p) ** 2).sum(1).min())))
    return out * 1e3


def delta_leyes(a):
    kind, ley = a
    m = DeltaModel.load()
    r, lg = benchmark.run_controller(m, trajectory.build(kind, dt=m.dt, **RUT[kind]), ley)
    return dict(rutina=kind, ley=ley, rms_mm=r["rms_mm"], max_mm=r["max_mm"], contorno_mm=contorno(lg["p"], lg["p_ref"]), vibracion_Nm=r["vibracion"], energia_A2s=r["energia"], computo_us=r["t_ctrl_us"])


def delta_vias(a):
    ley, via = a
    m = DeltaModel.load()
    r, _ = benchmark.run_controller(m, trajectory.build("pick_place", dt=m.dt, **RUT["pick_place"]), ley, gains=dict(via=via))
    return dict(ley=ley, via=via, rms_mm=r["rms_mm"], vibracion_Nm=r["vibracion"])


def delta_carga(a):
    ley, conocida = a
    m = DeltaModel.load(); kg = 0.3
    r, _ = benchmark.run_controller(m, trajectory.build("pick_place", dt=m.dt, **RUT["pick_place"]), ley, payload=kg, payload_estimate=kg if conocida else 0.0)
    return dict(ley=ley, carga_kg=kg, conocida=conocida, rms_mm=r["rms_mm"], max_mm=r["max_mm"])


def delta_rigidez(a):
    """¿Qué pasa si la rigidez K_s que supone el controlador no es la del servo (20 N·m/rad en la planta)?"""
    ley, ks = a
    m = DeltaModel.load()
    r, _ = benchmark.run_controller(m, trajectory.build("circulo", dt=m.dt, **RUT["circulo"]), ley, gains=dict(rigidez_servo_nm_rad=ks))
    return dict(ley=ley, ks_supuesta=ks, ks_planta=20.0, rms_mm=r["rms_mm"], vibracion_Nm=r["vibracion"])


def delta_rapido(ley):
    """Menor tiempo de ciclo del pick & place con error máximo <= TOL_DELTA."""
    m = DeltaModel.load(); tr = trajectory.build("pick_place", dt=m.dt, **RUT["pick_place"])
    kmax = feasibility.speed_limit(m, tr)["k_max"]; lo, hi, best = 0.0, kmax, None
    for i in range(9):
        k = kmax if i == 0 else 0.5 * (lo + hi)
        r, _ = benchmark.run_controller(m, trajectory.retime(tr, k), ley)
        if r["max_mm"] <= TOL_DELTA:
            lo, best = k, r
            if i == 0:
                break
        else:
            hi = k
    return dict(ley=ley, tolerancia_mm=TOL_DELTA, ciclo_s=tr.duration / lo if best else "", ciclos_h=3600 * lo / tr.duration if best else "",
                ciclo_limite_motores_s=tr.duration / kmax, max_mm=best["max_mm"] if best else "")


def ind_leyes(a):
    key, kind, ley = a
    rb = load(os.path.join(library.FACTORY, key + ".toml")); pl = S.plan(rb.with_payload(rb.carga_max / 3), RT.build(rb, kind))
    r, lg = S.simulate(rb, pl, ley, carga=rb.carga_max / 3)
    return dict(robot=key, rutina=kind, ley=ley, carga_kg=rb.carga_max / 3, rms_mm=r["rms_mm"], max_mm=r["max_mm"], contorno_mm=contorno(lg["p"], lg["p_ref"]), giro_deg=r["ang_deg"], energia_J=r["energia_J"],
                vibracion_pct=r["vibracion"], par_pico=r["par_pico"], computo_us=r["ctrl_us"])


def ind_rapido(a):
    key, ley = a
    rb = load(os.path.join(library.FACTORY, key + ".toml")); t = RT.build(rb, "pick_place")
    r = S.fastest(rb, t, ley, TOL_IND, iters=6, carga=rb.carga_max / 3)
    return dict(robot=key, ley=ley, tolerancia_mm=TOL_IND, ciclo_s=r[1] if r else "", ciclos_h=3600 / r[1] if r else "", max_mm=r[2]["max_mm"] if r else "")


JOBS = {
    "delta_leyes": (delta_leyes, [(k, l) for k in RUT for l in control.ORDER]),
    "delta_vias": (delta_vias, [(l, v) for l in ("ctc", "smc", "mpc") for v in ("posicion", "par")]),
    "delta_carga": (delta_carga, [(l, c) for l in control.ORDER for c in (True, False)]),
    "delta_rigidez": (delta_rigidez, [(l, k) for l in ("ff", "ctc", "smc") for k in (14.0, 20.0, 28.0)]),
    "delta_velocidad": (delta_rapido, control.ORDER),
    "industriales_leyes": (ind_leyes, [(r, k, l) for r in library.ORDEN for k in ("pick_place", "circulo") for l in C.ORDER]),
    "industriales_velocidad": (ind_rapido, [(r, l) for r in library.ORDEN for l in ("pid", "ff", "ctc")]),
}

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    names = sys.argv[1:] or list(JOBS)
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        fut = {n: [ex.submit(JOBS[n][0], a) for a in JOBS[n][1]] for n in names}
        for n, fs in fut.items():
            rows = [f.result() for f in fs]
            with open(os.path.join(OUT, n + ".csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, rows[0]); w.writeheader()
                for r in rows:
                    w.writerow({k: (f"{v:.5g}" if isinstance(v, float) else v) for k, v in r.items()})
            print(n, len(rows), flush=True)
