# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Rutinas escritas en Python (editor de rutinas de Delta Controller Robots).

El script define una función rutina() que devuelve una de estas cosas:
  1. Una lista de puntos como en "Puntos XYZ", en mm y s:
       [(x, y, z), (x, y, z, t_tramo), (x, y, z, t_tramo, pausa), ...]  o dicts {x, y, z, t, pausa}
     (si quiere pasar por los puntos sin detenerse, defina INTERP = "spline").
  2. Una Trajectory hecha con las funciones de las rutinas preestablecidas
     (círculo, hélice, pick & place...), en metros, como en delta_core/trajectory.py.
  3. Un arreglo N x 3 de posiciones del TCP en mm, muestreadas cada DT segundos.
Las coordenadas son del TCP de la herramienta activa (igual que en la pestaña Rutina).
"""
from __future__ import annotations

import inspect
import math
import sys
import time

import numpy as np

from . import trajectory as TR
from .orders import FIELDS

TIMEOUT_S = 10.0
EXAMPLE_KEYS = ["puntos", "circulo", "helice", "pick_place", "ocho", "cuadrado", "p2p"]

HEADER = '''# ----------------------------------------------------------------------------
#  Rutina por código · Delta Controller Robots
#  rutina() debe devolver:
#    - una lista de puntos como en "Puntos XYZ" (mm, s): (x, y, z, t_tramo, pausa)
#    - o una trayectoria hecha como las rutinas preestablecidas (metros), p. ej. circle(...)
#    - o un arreglo N x 3 de posiciones del TCP en mm cada DT s
#  Disponibles: np, math, DT (= periodo del lazo), y las funciones de
#  delta_core/trajectory.py: point_to_point, pick_and_place, circle, helix,
#  figure_eight, square, waypoints, samples, _s5 (perfil quíntico), _finish.
# ----------------------------------------------------------------------------
'''


def namespace(dt=0.005):
    ns = {k: getattr(TR, k) for k in ("point_to_point", "pick_and_place", "circle", "helix", "figure_eight", "square",
                                       "waypoints", "samples", "Trajectory", "_s5", "_finish", "_clamped_spline")}
    ns.update(np=np, math=math, DT=dt, __name__="rutina_usuario")
    return ns


def _default_call(kind):
    fn = TR.ROUTINES[kind][1]
    v = {k: val * sc for k, _l, _u, val, _lo, _hi, sc in FIELDS[kind]}
    if kind == "p2p":
        args = f"p0={[v['x0'], v['y0'], v['z0']]}, p1={[v['x1'], v['y1'], v['z1']]}, T={v['T']}"
    else:
        c = [v.pop("cx"), v.pop("cy"), v.pop("cz")]
        for k in ("ciclos", "vueltas"):
            if k in v:
                v[k] = int(round(v[k]))
        args = ", ".join([f"center={[round(x, 4) for x in c]}"] + [f"{k}={round(x, 4)}" for k, x in v.items()])
    return f"{fn.__name__}({args}, dt=DT)"


def example(kind):
    """Código de ejemplo para una rutina preestablecida (fuente real + llamada)."""
    if kind == "puntos":
        return HEADER + '''
INTERP = "quintico"       # "quintico": para en cada punto · "spline": pasa sin detenerse


def rutina():
    # (x, y, z [mm], tiempo del tramo que llega al punto [s], pausa [s])
    puntos = [(0, 0, -300)]
    for k in range(6):                       # hexágono de 50 mm de radio
        a = math.radians(60 * k)
        puntos.append((50 * math.cos(a), 50 * math.sin(a), -320, 0.6, 0.1))
    puntos.append((0, 0, -300, 0.8))
    return puntos
'''
    fn = TR.ROUTINES[kind][1]
    deps = [TR.point_to_point] if kind in ("circulo", "helice", "cuadrado") and fn is not TR.point_to_point else []
    src = "\n\n".join(inspect.getsource(f) for f in deps + [fn])
    return (HEADER + f"\n# Código de la rutina preestablecida «{TR.ROUTINES[kind][0]}» (delta_core/trajectory.py).\n"
            "# Modifíquelo a su gusto: las unidades aquí son metros y segundos.\n\n" + src +
            f"\n\ndef rutina():\n    return {_default_call(kind)}\n")


# ---------------------------------------------------------------- verificación
def lint(code):
    """Errores y avisos sin ejecutar: [(línea, 'error'|'aviso', mensaje)]."""
    try:
        compile(code, "<rutina>", "exec")
    except SyntaxError as e:
        return [(e.lineno or 1, "error", f"Sintaxis: {e.msg}")]
    out = []
    try:
        from pyflakes.api import check
        from pyflakes.reporter import Reporter

        class R(Reporter):
            def __init__(self):
                pass

            def flake(self, msg):
                txt = msg.message % msg.message_args
                if "undefined name" in txt:
                    name = msg.message_args[0]
                    if name in namespace():
                        return
                    out.append((msg.lineno, "error", f"Nombre no definido: {name}"))
                elif "imported but unused" in txt or "assigned to but never used" in txt:
                    out.append((msg.lineno, "aviso", txt))
                else:
                    out.append((msg.lineno, "aviso", txt))

            def syntaxError(self, *a):
                pass

            def unexpectedError(self, *a):
                pass
        check(code, "<rutina>", R())
    except ImportError:
        pass
    if "def rutina" not in code:
        out.append((1, "error", "Falta la función rutina()"))
    return sorted(out)


def _line_of(exc):
    tb = exc.__traceback__
    line = None
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == "<rutina>":
            line = tb.tb_lineno
        tb = tb.tb_next
    return line


class RoutineError(Exception):
    def __init__(self, msg, line=None):
        super().__init__(msg); self.line = line


def run(code, dt=0.005, timeout=TIMEOUT_S):
    """Ejecuta el script y devuelve una Trajectory del TCP (m). Lanza RoutineError con la línea."""
    errs = [e for e in lint(code) if e[1] == "error"]
    if errs:
        raise RoutineError(errs[0][2], errs[0][0])
    ns = namespace(dt)
    deadline = time.monotonic() + timeout

    def tracer(frame, event, arg):
        if time.monotonic() > deadline:
            raise TimeoutError(f"La rutina tardó más de {timeout:.0f} s (¿un ciclo infinito?)")
        return tracer
    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        exec(compile(code, "<rutina>", "exec"), ns)
        if not callable(ns.get("rutina")):
            raise RoutineError("Falta la función rutina()")
        res = ns["rutina"]()
    except RoutineError:
        raise
    except Exception as e:  # noqa: BLE001
        raise RoutineError(f"{type(e).__name__}: {e}", _line_of(e)) from e
    finally:
        sys.settrace(old)
    return to_trajectory(res, dt, ns.get("INTERP", "quintico"))


def to_trajectory(res, dt=0.005, interp="quintico"):
    if isinstance(res, TR.Trajectory):
        if abs((res.t[1] - res.t[0]) - dt) > 1e-9:          # remuestreo al periodo del lazo
            t = np.arange(0, res.t[-1] + dt / 2, dt)
            res = TR.samples(np.column_stack([np.interp(t, res.t, res.p[:, k]) for k in range(3)]), dt, res.name)
        return res
    if isinstance(res, np.ndarray) and res.ndim == 2 and res.shape[1] == 3:
        return TR.samples(res * 1e-3, dt)
    if isinstance(res, (list, tuple)) and res:
        pts = []
        for w in res:
            if isinstance(w, dict):
                d = dict(w)
            else:
                w = list(w)
                if len(w) < 3:
                    raise RoutineError("Cada punto necesita al menos (x, y, z)")
                d = dict(x=w[0], y=w[1], z=w[2], t=w[3] if len(w) > 3 else 1.0, pausa=w[4] if len(w) > 4 else 0.0)
            pts.append(dict(x=float(d["x"]) * 1e-3, y=float(d["y"]) * 1e-3, z=float(d["z"]) * 1e-3,
                            t=float(d.get("t", 1.0)), pausa=float(d.get("pausa", 0.0))))
        return TR.waypoints(pts, interp=interp, dt=dt)
    raise RoutineError("rutina() debe devolver una lista de puntos, una trayectoria o un arreglo N x 3")
