# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Órdenes de rutina que llegan de Node-RED (o del SCADA) a la aplicación.

Tópico: <prefijo>/app/rutina   (Node-RED -> aplicación de escritorio)
Contenido (unidades de la interfaz: mm, s):
  {"rutina": "circulo",                       # clave o nombre visible de la rutina
   "parametros": {"radio": 60, "cx": 0, "cy": 0, "cz": -300, "T": 2, "vueltas": 1},
   "metodo": "recomendado",                   # o {"solver": "analitico", "controlador": "mpc"}
   "carga_g": 0, "carga_conocida": true, "id": "orden-42"}
Los parámetros que falten toman el valor por defecto de la interfaz.
Para "puntos": "parametros": {"puntos": [{"x":0,"y":0,"z":-300,"t":0,"pausa":0}, ...], "interp": "quintico"}
Para "p2p":    "parametros": {"x0":0,"y0":0,"z0":-300,"x1":80,"y1":50,"z1":-340,"T":1}
Comunes (opcionales): "repeticiones": 3 (ciclos), "velocidad": 150 (% del tiempo base; la app
rechaza la orden si el robot no alcanza esa velocidad).

La aplicación responde en <prefijo>/app/estado con
  {"id": ..., "evento": "aceptada" | "rechazada" | "terminada" | "fallida", "motivo"/"metricas": ...}
"""
from __future__ import annotations

import unicodedata

CENTER = [("cx", "Centro X", "mm", 0, -150, 150, 1e-3), ("cy", "Centro Y", "mm", 0, -150, 150, 1e-3),
          ("cz", "Centro Z", "mm", -300, -400, -180, 1e-3)]
# (clave, etiqueta, unidad, valor por defecto, mínimo, máximo, escala a SI)
FIELDS = {
    "pick_place": CENTER + [("ancho", "Ancho", "mm", 120, 20, 260, 1e-3), ("alto", "Altura de subida", "mm", 25, 5, 80, 1e-3),
                            ("T", "Duración del ciclo", "s", 1.0, 0.2, 10, 1), ("ciclos", "Ciclos", "", 1, 1, 20, 1)],
    "circulo": CENTER + [("radio", "Radio", "mm", 60, 5, 130, 1e-3), ("T", "Duración", "s", 2.0, 0.3, 20, 1),
                         ("vueltas", "Vueltas", "", 1, 1, 10, 1)],
    "helice": CENTER + [("radio", "Radio", "mm", 50, 5, 120, 1e-3), ("altura", "Altura", "mm", 60, 5, 150, 1e-3),
                        ("T", "Duración", "s", 3.0, 0.5, 20, 1), ("vueltas", "Vueltas", "", 2, 1, 10, 1)],
    "ocho": CENTER + [("ancho", "Ancho", "mm", 100, 20, 240, 1e-3), ("T", "Duración", "s", 3.0, 0.5, 20, 1)],
    "cuadrado": CENTER + [("lado", "Lado", "mm", 100, 10, 200, 1e-3), ("T", "Duración", "s", 2.0, 0.4, 20, 1)],
    "p2p": [("x0", "Inicio X", "mm", 0, -150, 150, 1e-3), ("y0", "Inicio Y", "mm", 0, -150, 150, 1e-3),
            ("z0", "Inicio Z", "mm", -300, -400, -180, 1e-3), ("x1", "Fin X", "mm", 80, -150, 150, 1e-3),
            ("y1", "Fin Y", "mm", 50, -150, 150, 1e-3), ("z1", "Fin Z", "mm", -340, -400, -180, 1e-3),
            ("T", "Duración", "s", 1.0, 0.2, 10, 1)],
    "excitacion": CENTER + [("amplitud", "Amplitud", "mm", 35, 5, 70, 1e-3), ("T", "Duración", "s", 8.0, 2, 30, 1)],
    "puntos": [],
}


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in s if c.isalnum())


ALIASES = {
    "pickplace": "pick_place", "pickandplace": "pick_place", "pickplaceciclotipoadept": "pick_place",
    "circulo": "circulo", "circle": "circulo",
    "helice": "helice", "helix": "helice",
    "ocho": "ocho", "figuraenocho": "ocho",
    "cuadrado": "cuadrado", "cuadradoconesquinas": "cuadrado", "square": "cuadrado",
    "p2p": "p2p", "puntoapunto": "p2p",
    "excitacion": "excitacion", "identificacion": "excitacion", "excitacionidentificacion": "excitacion",
    "puntos": "puntos", "puntosxyz": "puntos", "puntosxyzeditor": "puntos", "waypoints": "puntos",
}


class OrderError(ValueError):
    pass


def routine_key(name):
    k = ALIASES.get(_norm(name))
    if k is None:
        raise OrderError(f"Rutina desconocida: {name!r}. Use una de: pick_place, circulo, helice, ocho, cuadrado, p2p, puntos")
    return k


def ui_values(kind, given):
    """Valores para los campos de la interfaz (mm, s), con defaults y límites."""
    given = given or {}
    vals = {}
    for key, lbl, unit, val, lo, hi, sc in FIELDS[kind]:
        v = float(given.get(key, val))
        if not lo <= v <= hi:
            raise OrderError(f"{lbl} = {v:g} {unit} fuera del rango [{lo:g}, {hi:g}]")
        vals[key] = v
    return vals


def si_params(kind, vals, puntos=None, interp="quintico"):
    """Convierte valores de la interfaz a los parámetros de trajectory.build (SI)."""
    if kind == "puntos":
        return dict(puntos=[dict(x=p["x"] / 1000, y=p["y"] / 1000, z=p["z"] / 1000, t=float(p.get("t", 0.8)),
                                 pausa=float(p.get("pausa", 0.0))) for p in puntos], interp=interp)
    v = {k: vals[k] * sc for k, *_r, sc in FIELDS[kind]}
    if kind == "p2p":
        return dict(p0=[v["x0"], v["y0"], v["z0"]], p1=[v["x1"], v["y1"], v["z1"]], T=v["T"])
    params = {k: x for k, x in v.items() if k not in ("cx", "cy", "cz")}
    params["center"] = [v["cx"], v["cy"], v["cz"]]
    for k in ("ciclos", "vueltas"):
        if k in params:
            params[k] = int(round(params[k]))
    return params


def parse(msg):
    """Valida una orden de Node-RED. Devuelve dict(kind, ui, puntos, interp, metodo, carga_g, carga_conocida, id)."""
    if not isinstance(msg, dict) or "rutina" not in msg:
        raise OrderError('Falta "rutina" en la orden')
    kind = routine_key(msg["rutina"])
    par = msg.get("parametros") or {}
    puntos, interp = None, par.get("interp", "quintico")
    if kind == "puntos":
        puntos = par.get("puntos")
        if not isinstance(puntos, list) or len(puntos) < 2:
            raise OrderError('La rutina "puntos" necesita "parametros.puntos" con al menos dos puntos {x,y,z} en mm')
        for i, p in enumerate(puntos):
            if not all(k in p for k in ("x", "y", "z")):
                raise OrderError(f"El punto {i + 1} no tiene x, y, z")
        if interp not in ("quintico", "spline"):
            raise OrderError('interp debe ser "quintico" o "spline"')
    ui = ui_values(kind, par)
    rep = par.get("repeticiones", par.get("ciclos", 1) if kind == "pick_place" else 1)
    try:
        rep = int(rep); vel = float(par.get("velocidad", 100)) / 100.0
    except (TypeError, ValueError):
        raise OrderError('"repeticiones" debe ser entero y "velocidad" un porcentaje')
    if not 1 <= rep <= 200 or not 0.1 <= vel <= 6.0:
        raise OrderError("repeticiones entre 1 y 200; velocidad entre 10 y 600 (%)")
    metodo = msg.get("metodo", "recomendado")
    if metodo != "recomendado" and not (isinstance(metodo, dict) and "solver" in metodo and "controlador" in metodo):
        raise OrderError('"metodo" debe ser "recomendado" o {"solver": ..., "controlador": ...}')
    return dict(kind=kind, ui=ui, puntos=puntos, repeticiones=rep, velocidad=vel, interp=interp, metodo=metodo,
                carga_g=float(msg.get("carga_g", 0.0)), carga_conocida=bool(msg.get("carga_conocida", True)),
                id=msg.get("id"))
