# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Lectura de mallas 3D para los modelos del robot y de las herramientas.

Formatos recomendados (sin dependencias extra): STL binario o ASCII y OBJ.
GLB/GLTF, 3MF, PLY y STEP se leen solo si está instalado 'trimesh'
(STEP además necesita 'cascadio'); el STEP se triangula con OpenCascade,
que es pesado (cientos de MB y segundos o minutos por pieza), por eso se
recomienda exportar a STL desde el CAD.
"""
from __future__ import annotations

import os
import struct

import numpy as np

NATIVE = (".stl", ".obj")
FILTER = "Mallas 3D (*.stl *.obj *.glb *.gltf *.3mf *.ply *.step *.stp);;STL (*.stl);;OBJ (*.obj);;Todos (*)"
MAX_FACES = 60_000          # por pieza; por encima se simplifica para que el visor vaya fluido


def load(path):
    """Devuelve (V [n,3] float, F [m,3] int) en las unidades del archivo."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".stl":
        V, F = _stl(path)
    elif ext == ".obj":
        V, F = _obj(path)
    else:
        try:
            import trimesh
        except ImportError as e:
            raise ValueError(f"El formato {ext} necesita 'pip install trimesh'"
                             + (" cascadio" if ext in (".step", ".stp") else "")
                             + ". Exporte la pieza a STL u OBJ desde el CAD (recomendado).") from e
        m = trimesh.load(path, force="mesh")
        V, F = np.asarray(m.vertices, float), np.asarray(m.faces, int)
    if len(F) == 0:
        raise ValueError("El archivo no tiene triángulos")
    return V, F


def _stl(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + 50 * n == len(data):                       # binario
            rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                                count=n, offset=84)
            return _weld(rec["v"].reshape(-1, 3).astype(float))
    txt = data.decode(errors="ignore").split()
    vs = [i for i, w in enumerate(txt) if w == "vertex"]
    if not vs:
        raise ValueError("STL no válido")
    return _weld(np.array([[float(txt[i + 1]), float(txt[i + 2]), float(txt[i + 3])] for i in vs]))


def _weld(P):
    """Triángulos sueltos -> vértices únicos + caras."""
    V, inv = np.unique(np.round(P, 6), axis=0, return_inverse=True)
    return V, inv.reshape(-1, 3)


def _obj(path):
    V, F = [], []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            if line.startswith("v "):
                V.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) for t in line.split()[1:]]
                idx = [i - 1 if i > 0 else len(V) + i for i in idx]
                F += [[idx[0], idx[k], idx[k + 1]] for k in range(1, len(idx) - 1)]   # polígonos -> abanico
    return np.array(V, float), np.array(F, int)


def to_robot_frame(V, scale=1e-3, up="Z", origin=(0.0, 0.0, 0.0)):
    """Unidades del archivo -> m, eje vertical a Z y origen (en unidades del archivo) al centro de los motores."""
    V = (np.asarray(V, float) - np.asarray(origin, float)) * scale
    if up == "Y":
        V = np.column_stack([V[:, 0], -V[:, 2], V[:, 1]])
    return V


def simplify(V, F, max_faces=MAX_FACES):
    """Simplificación por agrupamiento de vértices en rejilla (rápida, sin dependencias)."""
    if len(F) <= max_faces:
        return V, F
    lo, hi = V.min(0), V.max(0)
    cell = (hi - lo).max() / 16
    for _ in range(12):
        key = np.floor((V - lo) / cell).astype(np.int64)
        _, inv = np.unique(key, axis=0, return_inverse=True)
        inv = inv.ravel()
        F2 = inv[F]
        F2 = F2[(F2[:, 0] != F2[:, 1]) & (F2[:, 1] != F2[:, 2]) & (F2[:, 0] != F2[:, 2])]
        if len(F2) <= max_faces:
            break
        cell *= 1.4
    else:
        return V, F
    cnt = np.bincount(inv)
    V2 = np.column_stack([np.bincount(inv, V[:, k]) for k in range(3)]) / cnt[:, None]
    return V2, F2


ROLES = ["fijo", "brazo", "barra", "plataforma"]
COLORS = {"fijo": (1.0, 0.70, 0.18, 1.0), "brazo": (0.93, 0.93, 0.94, 1.0), "barra": (0.08, 0.08, 0.09, 1.0),
          "plataforma": (0.77, 0.76, 0.80, 1.0)}


def part_name(role, V, m):
    """Nombre de pieza de RobotMeshes; brazo/barra se asignan al brazo más cercano por azimut."""
    if role in ("fijo", "plataforma"):
        return role
    c = V.mean(0)
    az = np.arctan2(c[1], c[0])
    i = int(np.argmin([abs(np.angle(np.exp(1j * (az - f)))) for f in m.phi]))
    if role == "brazo":
        return f"brazo_{i}"
    t = np.array([-np.sin(m.phi[i]), np.cos(m.phi[i]), 0.0])
    return f"barra_{i}_{0 if c @ t < 0 else 1}"


def build_robot_npz(parts, m, theta0_deg, out):
    """parts: [(V_m, F, role, color)]. Escribe el .npz con el formato de app/robot_mesh.py."""
    d, count = {"theta0": np.radians(theta0_deg)}, {}
    for V, F, role, col in parts:
        name = part_name(role, V, m)
        k = count[name] = count.get(name, 0) + 1
        d[f"{name}|p{k}|v"] = V.astype(np.float32)
        d[f"{name}|p{k}|f"] = F.astype(np.int32)
        d[f"{name}|p{k}|c"] = np.array(col or COLORS[role], np.float32)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    np.savez_compressed(out, **d)
    return sorted({k.split("|")[0] for k in d if "|" in k})
