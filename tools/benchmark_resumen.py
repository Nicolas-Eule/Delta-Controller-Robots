# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Reproduce las cifras de 'Resultados preliminares' del resumen del CIMM 2027
con la geometría real del CAD:
 1) FK por Newton-Raphson y Levenberg-Marquardt en 3000 poses válidas, con
    semilla del ciclo anterior (2 mm) y con semillas lejanas (30 cm por eje).
 2) Acierto del recomendador (validación cruzada) sobre la base de conocimiento.

Uso: python tools/benchmark_resumen.py
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core.model import DeltaModel  # noqa: E402
from delta_core.kinematics import workspace  # noqa: E402
from delta_core.kinematics.numeric import fk_lm, fk_newton  # noqa: E402
from delta_core.knowledge import KnowledgeBase, SEED_DB  # noqa: E402
from delta_core import evaluation  # noqa: E402


def bench(m, P, Q, sigma, rng):
    out = {}
    for name, fn in (("NR", fk_newton), ("LM", fk_lm)):
        ok, its, ts, mirror = 0, [], [], 0
        g = np.random.default_rng(rng)
        for p, q in zip(P, Q):
            p0 = p + g.normal(0, sigma, 3)
            t0 = time.perf_counter(); ps, k, conv = fn(m, q, p0); ts.append((time.perf_counter() - t0) * 1e6)
            good = conv and np.linalg.norm(ps - p) < 1e-6
            ok += good; its.append(k)
            mirror += (conv and not good and ps[2] > p[2])
        out[name] = dict(exito=ok / len(P), it_med=float(np.median(its)), t_med_us=float(np.median(ts)),
                         espejo=mirror / len(P))
    return out


def main():
    m = DeltaModel.load()
    P, Q = workspace.sample(m, 3000, np.random.default_rng(7))
    print(f"Geometría: R={m.R*1e3:.2f} r={m.r*1e3:.2f} L1={m.L1*1e3:.1f} L2={m.L2*1e3:.1f} mm; {len(P)} poses válidas")
    for sigma in (0.002, 0.30):
        r = bench(m, P, Q, sigma, 11)
        print(f"semilla sigma={sigma*1e3:.0f} mm:")
        for k, v in r.items():
            print(f"   {k}: éxito {v['exito']*100:.1f} %  iter med {v['it_med']:.0f}  t med {v['t_med_us']:.1f} us"
                  f"  modo espejo {v['espejo']*100:.1f} %")
    kb = KnowledgeBase(SEED_DB)
    print(evaluation.report(evaluation.evaluate(kb)))


if __name__ == "__main__":
    main()
