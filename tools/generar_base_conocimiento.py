# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Genera rutinas aleatorias, las ejecuta con todos los métodos en el gemelo
digital y guarda las métricas en la base de conocimiento.

Uso:  python tools/generar_base_conocimiento.py --n 150 --db assets/conocimiento_inicial.sqlite
"""
import argparse
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core.model import DeltaModel  # noqa: E402
from delta_core import benchmark, descriptors, trajectory  # noqa: E402
from delta_core.kinematics import workspace  # noqa: E402
from delta_core.knowledge import KnowledgeBase  # noqa: E402


def random_routine(m, rng):
    kind = rng.choice(["pick_place", "circulo", "helice", "ocho", "cuadrado", "p2p"])
    z = rng.uniform(-0.36, -0.25)
    c = [rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), z]
    if kind == "pick_place":
        kw = dict(center=c, ancho=rng.uniform(0.06, 0.16), alto=rng.uniform(0.015, 0.04), T=rng.uniform(0.35, 1.6))
    elif kind == "circulo":
        kw = dict(center=c, radio=rng.uniform(0.03, 0.09), T=rng.uniform(0.8, 3.0))
    elif kind == "helice":
        kw = dict(center=c, radio=rng.uniform(0.03, 0.07), altura=rng.uniform(0.02, 0.06), T=rng.uniform(1.2, 4.0), vueltas=2)
    elif kind == "ocho":
        kw = dict(center=c, ancho=rng.uniform(0.06, 0.14), T=rng.uniform(1.0, 3.5))
    elif kind == "cuadrado":
        kw = dict(center=c, lado=rng.uniform(0.05, 0.12), T=rng.uniform(1.0, 3.0))
    else:
        P, _ = workspace.sample(m, 2, rng, rmax=0.12)
        kw = dict(p0=list(P[0]), p1=list(P[1]), T=rng.uniform(0.3, 1.5))
    return kind, kw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--db", default=None)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    m = DeltaModel.load()
    kb = KnowledgeBase(a.db)
    rng = np.random.default_rng(a.seed)
    t0, done = time.time(), 0
    while done < a.n:
        kind, kw = random_routine(m, rng)
        try:
            tr = trajectory.build(kind, dt=m.dt, **kw)
            if any(not workspace.is_reachable(m, p) for p in tr.p[::5]):
                continue
        except Exception:
            continue
        payload = float(rng.choice([0.0, 0.0, 0.05, 0.1, 0.2, 0.3, 0.4]))
        known = bool(rng.random() < 0.5)
        cold = bool(rng.random() < 0.3)
        tol = float(rng.choice([0.5, 1.0, 2.0, 5.0, 10.0]))
        desc = descriptors.compute(m, tr, payload, known, tol, cold)
        res = benchmark.run_all(m, tr, payload=payload, payload_estimate=payload if known else 0.0, cold_start=cold,
                                seed=int(rng.integers(1 << 30)))
        kb.add_benchmark("sim", tr.params, desc, res)
        done += 1
        print(f"[{done}/{a.n}] {kind:10s} T={tr.duration:4.2f}s carga={payload:.2f} "
              f"({time.time() - t0:5.0f} s)", flush=True)


if __name__ == "__main__":
    main()
