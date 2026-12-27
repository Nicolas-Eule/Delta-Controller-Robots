# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelo del robot a partir de las cotas que da el usuario y escritura del .toml.

Cotas (mm) que pide la app (Barra de herramientas > Modelo del robot):
  lado_sup   lado del triángulo superior (soporte de los actuadores)
  lado_inf   lado del triángulo inferior (une los eslabones inferiores)
  L1, L2     eslabón superior (eje motor -> rótula sup.) e inferior (rótula sup. -> rótula inf.)
  h_brida    centro del triángulo inferior -> cara de la brida (contacto)
Convención del lado: 'ejes' = triángulo cuyos lados contienen los ejes de
los motores / rótulas (R = lado / 2√3, radio inscrito); 'puntos' = triángulo
que une los centros de los actuadores / rótulas (R = lado / √3).
"""
from __future__ import annotations

import math
import re

K = {"ejes": 1 / (2 * math.sqrt(3)), "puntos": 1 / math.sqrt(3)}


def radius(lado, conv="ejes"):
    return lado * K[conv]


def side(R, conv="ejes"):
    return R / K[conv]


def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return '"' + v.replace("\\", "/") + '"'
    if isinstance(v, int):
        return str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    return repr(round(float(v), 6))


def set_keys(text, section, values):
    """Cambia (o añade) claves de una sección TOML conservando comentarios y orden."""
    hdr = f"[{section}]"
    if hdr not in text:
        text = text.rstrip() + f"\n\n{hdr}\n"
    a = text.index(hdr); b = text.find("\n[", a + 1); b = len(text) if b < 0 else b
    sec = text[a:b]
    for k, v in values.items():
        line = f"{k} = {_fmt(v)}"
        pat = re.compile(rf"(?m)^{re.escape(k)}\s*=\s*(\[[^\]]*\]|\"[^\"]*\"|[^#\n]*?)(\s*#.*)?$")
        if pat.search(sec):
            sec = pat.sub(lambda mm: line + (("    " + mm.group(2).strip()) if mm.group(2) else ""), sec, 1)
        else:
            sec = sec.rstrip("\n") + "\n" + line + "\n"
    return text[:a] + sec + text[b:]


def geometry_values(d):
    """Cotas en mm (dict de la app) -> claves de [geometria] y [limites] en SI."""
    conv = d.get("convencion", "ejes")
    g = dict(R=radius(d["lado_sup"], conv) / 1e3, r=radius(d["lado_inf"], conv) / 1e3, L1=d["L1"] / 1e3,
             L2=d["L2"] / 1e3, h_brida=d.get("h_brida", 0.0) / 1e3, phi_deg=[(d.get("phi0", 180.0) + k * 120.0) % 360 for k in (0, 1, 2)],
             ancho_paralelogramo=d.get("ancho", 72.0) / 1e3, theta_cad_deg=d.get("theta_cad", 70.0))
    lim = {k: d[k] for k in ("q_min_deg", "q_max_deg", "rotula_max_deg") if k in d}
    lim.update({k: d[k] / 1e3 for k in ("z_min", "z_max") if k in d})
    return g, lim


def write_config(src_path, out_path, geom, lim=None, modelo3d=None, extra=None):
    with open(src_path, encoding="utf-8") as f:
        t = f.read()
    t = set_keys(t, "geometria", geom)
    if lim:
        t = set_keys(t, "limites", lim)
    if modelo3d is not None:
        t = set_keys(t, "modelo3d", modelo3d)
    for sec, vals in (extra or {}).items():
        t = set_keys(t, sec, vals)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(t)
    return out_path


# ---------------------------------------------------------------- calibración
def calib_arm(h_deg, d_deg):
    """Lecturas crudas (°) con el brazo horizontal y bajado ~30° -> (signo, offset)."""
    s = 1 if d_deg > h_deg else -1
    return s, round(-s * (h_deg - 180.0), 1) + 0.0
