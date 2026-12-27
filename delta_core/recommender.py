# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Recomendador consciente de la tarea.

1. Meta-modelo: para cada método aprende, desde la base de conocimiento,
   y_hat_k(m, phi): las métricas que tendría el método m en una rutina con
   descriptores phi (bosque aleatorio; si no hay scikit-learn, k-vecinos).
2. Puntaje (ecuación 1 del resumen):
       m* = argmin_m  sum_k  w_k * y_hat_k(m, phi)   (métricas normalizadas)
   con w_k las prioridades del operario (precisión, cómputo, energía, suavidad)
   y penalizaciones si no se cumple la tolerancia, si satura o si el método
   de cinemática puede fallar.
3. Explicación: razones derivadas de phi + comparación de métricas previstas
   + confianza (dispersión del bosque y cercanía a rutinas ya vistas).
"""
from __future__ import annotations

import dataclasses as dc
import itertools

import numpy as np

from . import control
from . import descriptors as D
from . import kinematics as K

try:
    from sklearn.ensemble import RandomForestRegressor
    HAVE_SK = True
except Exception:  # pragma: no cover
    HAVE_SK = False

CTRL_TARGETS = ["rms_mm", "max_mm", "energia", "jerk", "t_ctrl_us", "saturacion"]
SOLV_TARGETS = ["exito", "t_med_us", "err_max_mm"]
LOG_T = {"rms_mm", "max_mm", "energia", "jerk", "t_ctrl_us", "t_med_us", "err_max_mm"}

CRITERIA = {
    "precision": "Precisión",
    "computo": "Cómputo",
    "energia": "Energía",
    "suavidad": "Suavidad",
}


class _KNN:
    def __init__(self, k=7):
        self.k = k

    def fit(self, X, y):
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-9
        self.X, self.y = (X - self.mu) / self.sd, y
        return self

    def predict_dist(self, x):
        d = np.linalg.norm(self.X - (x - self.mu) / self.sd, axis=1)
        idx = np.argsort(d)[: self.k]
        w = 1 / (d[idx] + 1e-6)
        mu = np.sum(w * self.y[idx]) / w.sum()
        return mu, float(np.std(self.y[idx]))


class _Forest:
    def __init__(self):
        self.rf = RandomForestRegressor(n_estimators=120, min_samples_leaf=2, random_state=0, n_jobs=1)

    def fit(self, X, y):
        self.rf.fit(X, y)
        return self

    def predict_dist(self, x):
        preds = np.array([t.predict(x[None])[0] for t in self.rf.estimators_])
        return float(preds.mean()), float(preds.std())


@dc.dataclass
class Candidate:
    solver: str
    controller: str
    pred: dict
    score: float = 0.0
    afinidad: float = 0.0
    flags: list = dc.field(default_factory=list)

    @property
    def label(self):
        return f"{K.REGISTRY[self.solver].name} + {control.CONTROLLERS[self.controller].name}"


@dc.dataclass
class Recommendation:
    best: Candidate
    ranking: list
    reasons: list
    confidence: str
    confidence_value: float
    descriptors: dict
    model_info: str


class MetaModel:
    def __init__(self):
        self.models = {}
        self.n_routines = 0
        self.X_seen = None
        self.importances = {}
        self.d_ref = 1.0

    def fit(self, kb, log=None):
        self.models.clear()
        all_X = []
        for fam, targets, keys in (("controller", CTRL_TARGETS, control.ORDER), ("solver", SOLV_TARGETS, K.ORDER)):
            for meth in keys:
                rows = kb.rows(fam, meth)
                if len(rows) < 8:
                    continue
                X = np.array([D.vector(r[1]) for r in rows])
                all_X.append(X)
                for t in targets:
                    y = np.array([r[4].get(t, np.nan) for r in rows], float)
                    ok = np.isfinite(y)
                    if ok.sum() < 8:
                        continue
                    yt = np.log1p(np.maximum(y[ok], 0)) if t in LOG_T else y[ok]
                    mdl = (_Forest() if HAVE_SK else _KNN()).fit(X[ok], yt)
                    self.models[(fam, meth, t)] = mdl
                    if HAVE_SK and t in ("rms_mm", "exito"):
                        self.importances[(fam, meth)] = mdl.rf.feature_importances_
        if all_X:
            Xs = np.vstack(all_X)
            self.mu, self.sd = Xs.mean(0), Xs.std(0) + 1e-9
            self.X_seen = (np.unique(Xs, axis=0) - self.mu) / self.sd
            self.n_routines = len(self.X_seen)
            if self.n_routines > 2:   # distancia típica al vecino más cercano (escala de novedad)
                d = np.linalg.norm(self.X_seen[:, None] - self.X_seen[None], axis=2)
                np.fill_diagonal(d, np.inf)
                self.d_ref = float(np.median(d.min(1)))
            else:
                self.d_ref = 1.0
        if log:
            log(f"Meta-modelo entrenado: {len(self.models)} regresores, {self.n_routines} rutinas "
                f"({'bosque aleatorio' if HAVE_SK else 'k-vecinos'}).")
        return self

    @property
    def ready(self):
        return len(self.models) > 0

    def predict(self, fam, meth, desc):
        x = D.vector(desc)
        out, unc = {}, []
        for t in (CTRL_TARGETS if fam == "controller" else SOLV_TARGETS):
            mdl = self.models.get((fam, meth, t))
            if mdl is None:
                continue
            mu, sd = mdl.predict_dist(x)
            if t in LOG_T:
                out[t] = float(np.expm1(mu)); unc.append(sd)
            else:
                out[t] = float(mu)
        out["_unc"] = float(np.mean(unc)) if unc else 1.0
        return out

    def novelty(self, desc):
        """Distancia (normalizada) a la rutina conocida más parecida."""
        if self.X_seen is None:
            return float("inf")
        x = (D.vector(desc) - self.mu) / self.sd
        return float(np.min(np.linalg.norm(self.X_seen - x, axis=1)))


DEFAULT_WEIGHTS = {"precision": 0.5, "computo": 0.15, "energia": 0.2, "suavidad": 0.15}


def recommend(meta: MetaModel, desc: dict, weights=None, solvers=None, controllers=None) -> Recommendation:
    w = dict(DEFAULT_WEIGHTS, **(weights or {}))
    tot = sum(w.values()) or 1.0
    w = {k: v / tot for k, v in w.items()}
    solvers = solvers or K.ORDER
    controllers = controllers or control.ORDER
    tol = desc.get("tolerancia_mm", 2.0)

    if not meta.ready:
        return _rule_based(desc, w)

    ps = {s: meta.predict("solver", s, desc) for s in solvers}
    pc = {c: meta.predict("controller", c, desc) for c in controllers}
    cands = []
    for s, c in itertools.product(solvers, controllers):
        cands.append(Candidate(s, c, combine(ps[s], pc[c], s, c)))
    score_candidates(cands, w, tol)
    cands.sort(key=lambda c: c.score)
    best = cands[0]
    reasons = _reasons(desc, best, cands, w)
    nov = meta.novelty(desc)
    conf_val = float(np.clip(np.exp(-0.5 * nov / meta.d_ref) * (1 - 0.5 * min(best.pred["unc"], 1.0)), 0, 1))
    conf = "alta" if conf_val > 0.7 else ("media" if conf_val > 0.4 else "baja")
    info = f"Meta-modelo con {meta.n_routines} rutinas en la base de conocimiento"
    return Recommendation(best, cands, reasons, conf, conf_val, desc, info)


KEYS = {"precision": "error_mm", "computo": "computo_us", "energia": "energia", "suavidad": "jerk"}


def score_candidates(cands, w, tol):
    """Ecuación (1): suma ponderada de métricas normalizadas + penalizaciones."""
    for cd in cands:
        cd.score, cd.flags = 0.0, []
    for crit, key in KEYS.items():
        vals = np.array([cd.pred[key] for cd in cands], float)
        lo, hi = np.nanmin(vals), np.nanmax(vals)
        for cd in cands:
            cd.score += w[crit] * ((cd.pred[key] - lo) / (hi - lo + 1e-12))
    for cd in cands:
        if cd.pred["error_max_mm"] > tol:
            cd.flags.append(f"error máx. {cd.pred['error_max_mm']:.1f} mm > tolerancia")
            cd.score += 0.5 * (cd.pred["error_max_mm"] / tol - 1) ** 0.5
        if cd.pred["exito"] < 0.999:
            cd.flags.append(f"la cinemática falla en {(1 - cd.pred['exito']) * 100:.1f} % de las poses")
            cd.score += 2.0 * (1 - cd.pred["exito"]) + 0.3
        if cd.pred["saturacion"] > 0.02:
            cd.flags.append(f"satura el par {cd.pred['saturacion'] * 100:.0f} % del tiempo")
            cd.score += cd.pred["saturacion"]
    worst = max(cd.score for cd in cands) or 1.0
    for cd in cands:
        cd.afinidad = max(0.0, 100 * (1 - cd.score / worst))   # relativa: 100 = ideal, 0 = peor opción
    return cands


def combine(solver_metrics, ctrl_metrics, s, c):
    a, b = solver_metrics, ctrl_metrics
    err_s = max(a.get("err_max_mm", 0.0), 0.0) if np.isfinite(a.get("err_max_mm", 0.0)) else 50.0
    return dict(
        error_mm=b.get("rms_mm", np.nan) + err_s, error_max_mm=b.get("max_mm", np.nan) + err_s,
        computo_us=b.get("t_ctrl_us", 0) + a.get("t_med_us", 0), energia=b.get("energia", np.nan),
        jerk=b.get("jerk", np.nan), saturacion=b.get("saturacion", 0.0), exito=min(1.0, a.get("exito", 1.0)),
        unc=0.5 * (a.get("_unc", 0) + b.get("_unc", 0)),
    )


def rank_measured(result, desc, weights=None):
    """Ranking 'verdadero' a partir de métricas medidas (simulación o robot)."""
    w = dict(DEFAULT_WEIGHTS, **(weights or {}))
    tot = sum(w.values()) or 1.0
    w = {k: v / tot for k, v in w.items()}
    cands = [Candidate(s, c, combine(result["solvers"][s], result["controllers"][c], s, c))
             for s in result["solvers"] for c in result["controllers"]]
    score_candidates(cands, w, desc.get("tolerancia_mm", 2.0))
    return sorted(cands, key=lambda c: c.score)


def _ctrl_name(k):
    return control.CONTROLLERS[k].name


def _solver_name(k):
    return K.REGISTRY[k].name


def _reasons(d, best, cands, w):
    R = []
    pr, vr = d["par_ratio"], d["vel_ratio"]
    if pr > 0.5 or vr > 0.45:
        R.append(f"Rutina exigente: pide {pr * 100:.0f} % del par límite y {vr * 100:.0f} % de la velocidad "
                 "máxima del MX-64; conviene anticipar la referencia y respetar los límites.")
    if d["carga_desconocida_kg"] > 0.05:
        R.append(f"Hay {d['carga_desconocida_kg'] * 1000:.0f} g de carga que el modelo no conoce: "
                 "los controladores robustos o predictivos pierden menos precisión.")
    elif d["carga_kg"] > 0.05:
        R.append(f"La carga de {d['carga_kg'] * 1000:.0f} g está declarada y el modelo dinámico la incluye.")
    if d["tolerancia_mm"] < 1.5:
        R.append(f"Tolerancia estricta ({d['tolerancia_mm']:.1f} mm): se penalizan los métodos con error "
                 "residual, como la red PSO-RBF sin refinamiento.")
    if d["arranque_frio"] > 0.5:
        R.append("Arranque en frío: no hay semilla fiable para los métodos iterativos; la solución cerrada "
                 "o la semilla RBF evitan converger al modo de ensamble espejo.")
    if d["kappa_max"] > 4.5:
        R.append(f"La trayectoria se acerca a una singularidad (κ = {d['kappa_max']:.1f}): el error "
                 "articular se amplifica en el espacio cartesiano.")
    if d["margen_art_deg"] < 8:
        R.append(f"Pasa a {d['margen_art_deg']:.1f}° de un límite articular.")
    if pr < 0.15 and d["tolerancia_mm"] >= 5:
        R.append("Rutina suave y tolerancia holgada: un controlador simple basta y ahorra energía.")
    # comparación cuantitativa
    pid = next((c for c in cands if c.controller == "pid" and c.solver == best.solver), None)
    b = best.pred
    txt = (f"Con {best.label} se prevé un error RMS de {b['error_mm']:.2f} mm "
           f"(máx. {b['error_max_mm']:.1f} mm), {b['computo_us']:.0f} µs de cómputo por ciclo e "
           f"índice de energía {b['energia']:.2f} A²·s.")
    if pid is not None and pid is not best:
        txt += f" El PID del servo daría {pid.pred['error_mm']:.1f} mm RMS."
    R.append(txt)
    top = max(w, key=w.get)
    R.append(f"Prioridad dominante del operario: {CRITERIA[top].lower()} ({w[top] * 100:.0f} %).")
    if best.flags:
        R.append("Atención: " + "; ".join(best.flags) + ".")
    return R


def _rule_based(d, w):
    """Respaldo sin datos: reglas de experto."""
    if d["par_ratio"] > 0.5 or d["vel_ratio"] > 0.45:
        c = "mpc"
    elif d["carga_desconocida_kg"] > 0.05:
        c = "smc"
    elif d["tolerancia_mm"] >= 5 and w["energia"] >= w["precision"]:
        c = "pid"
    else:
        c = "ctc"
    s = "rbf_nr" if d["arranque_frio"] > 0.5 else ("lm" if d["kappa_max"] > 4.5 else "analitico")
    best = Candidate(s, c, {}, 0.0, 100.0)
    reasons = ["Base de conocimiento vacía: recomendación por reglas de experto."] + _reasons_simple(d)
    return Recommendation(best, [best], reasons, "baja", 0.2, d, "Reglas de experto (sin meta-modelo)")


def _reasons_simple(d):
    out = []
    if d["par_ratio"] > 0.5:
        out.append("Par cercano al límite: MPC.")
    if d["arranque_frio"] > 0.5:
        out.append("Arranque en frío: semilla RBF + Newton-Raphson.")
    return out
