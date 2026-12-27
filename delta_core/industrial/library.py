# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Catálogo de robots: lectura y escritura de config/robots/*.toml y de los propios del usuario."""
from __future__ import annotations

import glob
import os
import re
import tomllib

import numpy as np

from ..paths import USER_DIR
from .robot import IndustrialRobot, JointSpec, MotorSpec

FACTORY = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "config", "robots")
USER = os.path.join(USER_DIR, "robots")


def load(key_or_path) -> IndustrialRobot:
    path = key_or_path
    if not os.path.exists(path):
        path = next((p for p in (os.path.join(d, f"{key_or_path}.toml") for d in (USER, FACTORY)) if os.path.exists(p)), None)
        if path is None:
            raise FileNotFoundError(f"No existe el robot «{key_or_path}»")
    with open(path, "rb") as f:
        c = tomllib.load(f)
    r = c["robot"]
    joints = [JointSpec(j["nombre"], j["tipo"], j["eje"], j["offset"], j["masa"], j["com"], j["inercia"]) for j in c["articulacion"]]
    motors = []
    for m in c["motor"]:
        k = np.pi / 180 if m["tipo"] == "R" else 1.0
        lim = [x * k for x in m["limites"]]
        motors.append(MotorSpec(m["nombre"], m["tipo"], lim[0], lim[1], m["vel_max"] * k, m["par_max"], m["inercia_rotor"],
                                m["friccion_viscosa"], m["friccion_coulomb"]))
    mk = np.array([np.pi / 180 if m["tipo"] == "R" else 1.0 for m in c["motor"]])
    for j in joints:
        if j.tipo not in ("R", "P") or j.eje not in ("x", "y", "z"):
            raise ValueError(f"Articulación «{j.nombre}»: tipo debe ser R o P y eje x, y o z")
        if j.masa <= 0 or min(j.inercia[:3]) < 0:
            raise ValueError(f"Articulación «{j.nombre}»: la masa debe ser positiva y la inercia no negativa")
    if r.get("color") and not re.fullmatch(r"#[0-9a-fA-F]{6}", r["color"]):
        raise ValueError("El color debe escribirse como \"#rrggbb\"")
    if any(m.q_min >= m.q_max or m.tau_max <= 0 or m.v_max <= 0 or m.J_rotor <= 0 for m in motors):
        raise ValueError("Motores: revise límites (mín < máx), par, velocidad e inercia del rotor (positivos)")
    return IndustrialRobot(os.path.splitext(os.path.basename(path))[0], r["nombre"], r["familia"], joints, motors, r["tcp"],
                           A=r.get("transmision"), b=r.get("transmision_offset"), tarea=r["tarea"],
                           home=np.array(r["reposo"], float) * mk, centro=r["centro_trabajo"], descripcion=r.get("descripcion", ""),
                           fuente=r.get("fuente", ""), dt=r.get("dt", 0.002), radio=r.get("radio_visual", 0.04), path=path,
                           analitica=r.get("cinematica_analitica", ""), carga_max=r.get("carga_max", 1.0), color=r.get("color", ""))


def _v(x):
    if isinstance(x, str):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'
    if isinstance(x, (list, tuple, np.ndarray)):
        return "[" + ", ".join(_v(i) for i in x) + "]"
    return repr(round(float(x), 9))


def save(rb: IndustrialRobot, path):
    """Escribe el robot en TOML (grados en los giros, metros en los avances)."""
    mk = np.where(rb.mrev, 180 / np.pi, 1.0)
    L = ["# Robot para Delta Controller Robots. Unidades: m, kg, kg·m², N·m (o N), s; giros en grados.",
         "# Con todas las articulaciones en cero los marcos están alineados con la base (Z arriba, X al frente).", "", "[robot]"]
    for k, v in (("nombre", rb.nombre), ("familia", rb.familia), ("descripcion", rb.descripcion), ("fuente", rb.fuente), ("tarea", rb.tarea),
                 ("cinematica_analitica", rb.analitica), ("tcp", rb.tcp), ("reposo", rb.home * mk), ("centro_trabajo", rb.centro),
                 ("carga_max", rb.carga_max), ("dt", rb.dt), ("radio_visual", rb.radio)):
        L.append(f"{k} = {_v(v)}")
    if rb.color:
        L.append(f"color = {_v(rb.color)}")
    if rb.ns != rb.n or not np.allclose(rb.A, np.eye(rb.ns)) or np.any(rb.b):
        L += ["# q_articulaciones = transmision · q_motores + offset (paralelogramos, correas)", f"transmision = {_v(rb.A)}", f"transmision_offset = {_v(rb.b)}"]
    for j in rb.joints:
        L += ["", "[[articulacion]]"] + [f"{k} = {_v(v)}" for k, v in (("nombre", j.nombre), ("tipo", j.tipo), ("eje", j.eje), ("offset", j.offset),
                                                                      ("masa", j.masa), ("com", j.com), ("inercia", j.inercia))]
    for m, k in zip(rb.motors, mk):
        L += ["", "[[motor]]"] + [f"{a} = {_v(v)}" for a, v in (("nombre", m.nombre), ("tipo", m.tipo), ("limites", [m.q_min * k, m.q_max * k]),
              ("vel_max", m.v_max * k), ("par_max", m.tau_max), ("inercia_rotor", m.J_rotor), ("friccion_viscosa", m.b), ("friccion_coulomb", m.tau_c))]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return path


def slug(name):
    import unicodedata
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "robot"


ORDEN = ["antropomorfico_6r", "scara", "paletizador", "cartesiano", "cilindrico", "polar"]


def catalog():
    """[(ruta, nombre, propio)] de fábrica (en orden) y del usuario."""
    out = []
    for d, own in ((FACTORY, False), (USER, True)):
        ps = sorted(glob.glob(os.path.join(d, "*.toml")), key=lambda p: (ORDEN + [os.path.basename(p)[:-5]]).index(os.path.basename(p)[:-5]))
        for p in ps:
            try:
                with open(p, "rb") as f:
                    out.append((p, tomllib.load(f)["robot"]["nombre"], own))
            except Exception:                              # archivo dañado: no impide abrir la app
                continue
    return out


def scale(rb, k):
    """Robot k veces más grande con el mismo material: masa ∝ k³, inercia ∝ k⁵, par ∝ k⁴ (gravedad), rotor ∝ k⁵."""
    r = rb.copy()
    for j in r.joints:
        j.offset = [x * k for x in j.offset]; j.com = [x * k for x in j.com]
        j.masa *= k ** 3; j.inercia = [x * k ** 5 for x in j.inercia]
    for m in r.motors:
        rv = m.tipo == "R"
        m.tau_max *= k ** (4 if rv else 3); m.J_rotor *= k ** (5 if rv else 3); m.b *= k ** (4 if rv else 2); m.tau_c *= k ** (4 if rv else 3)
        if not rv:
            m.q_min *= k; m.q_max *= k; m.v_max *= k
    r.b = np.where(r.rev, r.b, r.b * k)
    r.home = np.where(r.mrev, r.home, r.home * k)
    r.tcp, r.centro, r.radio, r.carga_max = r.tcp * k, r.centro * k, r.radio * k, r.carga_max * k ** 3
    r._pack()
    return r
