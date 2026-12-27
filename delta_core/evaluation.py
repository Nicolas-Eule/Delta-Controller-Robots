# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Evaluación del recomendador con validación cruzada por rutinas.

Para cada rutina de prueba (no vista en el entrenamiento) se compara la
combinación recomendada con el ranking 'verdadero' que dan sus métricas
medidas. Se reporta la tasa de acierto (top-1, top-3) y la pérdida de
puntaje (regret) frente a usar siempre un mismo método fijo.
"""
from __future__ import annotations

import json

import numpy as np

from . import recommender as R
from .knowledge import KnowledgeBase


def _group(kb):
    groups = {}
    for src, desc, fam, meth, met, rout in kb.rows():
        key = json.dumps(desc, sort_keys=True)
        g = groups.setdefault(key, {"desc": desc, "solvers": {}, "controllers": {}})
        g["solvers" if fam == "solver" else "controllers"][meth] = met
    return [g for g in groups.values() if len(g["solvers"]) >= 5 and len(g["controllers"]) >= 4]


class _SubKB:
    def __init__(self, groups):
        self.groups = groups

    def rows(self, family=None, method=None):
        out = []
        for g in self.groups:
            for fam, key in (("solver", "solvers"), ("controller", "controllers")):
                if family and fam != family:
                    continue
                for meth, met in g[key].items():
                    if method and meth != method:
                        continue
                    out.append(("sim", g["desc"], fam, meth, met, {}))
        return out


def evaluate(kb: KnowledgeBase, weights=None, folds=5, seed=0, progress=None):
    groups = _group(kb)
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(groups))
    parts = np.array_split(idx, folds)
    top1 = top3 = 0
    regrets, ranks = [], []
    fixed = {}
    n = 0
    for f, test in enumerate(parts):
        train = [groups[i] for i in idx if i not in set(test)]
        meta = R.MetaModel().fit(_SubKB(train))
        for i in test:
            g = groups[i]
            res = {"solvers": g["solvers"], "controllers": g["controllers"]}
            truth = R.rank_measured(res, g["desc"], weights)
            scores = {(c.solver, c.controller): c.score for c in truth}
            rec = R.recommend(meta, g["desc"], weights)
            pos = [(c.solver, c.controller) for c in truth].index((rec.best.solver, rec.best.controller))
            top1 += pos == 0; top3 += pos < 3; ranks.append(pos + 1)
            regrets.append(scores[(rec.best.solver, rec.best.controller)] - truth[0].score)
            for k, v in scores.items():
                fixed.setdefault(k, []).append(v - truth[0].score)
            n += 1
        if progress:
            progress((f + 1) / folds, f"Pliegue {f + 1}/{folds}")
    best_fixed = min(fixed.items(), key=lambda kv: np.mean(kv[1]))
    return dict(n=n, top1=top1 / n, top3=top3 / n, rank_med=float(np.median(ranks)),
                regret=float(np.mean(regrets)), fixed_best=best_fixed[0], fixed_regret=float(np.mean(best_fixed[1])),
                fixed_all={f"{a}+{b}": float(np.mean(v)) for (a, b), v in fixed.items()},
                n_combos=len(fixed))


def report(r):
    lines = [
        f"Rutinas evaluadas (validación cruzada, 5 pliegues): {r['n']}",
        f"Acierto top-1: {r['top1'] * 100:.1f} %   ·   top-3: {r['top3'] * 100:.1f} %   (de {r['n_combos']} combinaciones;"
        f" al azar: {100 / r['n_combos']:.1f} % y {300 / r['n_combos']:.1f} %)",
        f"Puesto mediano de la recomendación: {r['rank_med']:.0f}",
        f"Pérdida media de puntaje (regret) del recomendador: {r['regret']:.3f}",
        f"Mejor método fijo: {r['fixed_best'][0]} + {r['fixed_best'][1]} con regret {r['fixed_regret']:.3f}",
    ]
    if r["fixed_regret"] > 0:
        lines.append(f"Reducción de la pérdida frente al mejor método fijo: {(1 - r['regret'] / r['fixed_regret']) * 100:.0f} %")
    return "\n".join(lines)
