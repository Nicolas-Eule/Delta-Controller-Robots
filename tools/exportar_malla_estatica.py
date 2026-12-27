# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Exporta las piezas fijas del STL (estructura, placa superior, soportes de
motores) al marco del robot, para la vista 3D de la aplicación.

El STL de Inventor viene en mm con Y hacia arriba. Se separa en piezas
(componentes conexos) y se conservan:
  - las piezas grandes (extensión > --grande mm): la estructura;
  - las piezas que están por encima de --sobre mm bajo el plano de los motores.
Luego se lleva al marco del robot: X = x, Y = -z, Z = y, en metros, con
origen en el centro del plano de los motores (lo imprime
tools/extraer_geometria_cad.py como "Origen del marco del robot").

Requiere:  pip install trimesh
Uso:       python tools/exportar_malla_estatica.py Robot_Delta.stl --origen -60.77 703.61 2483.89
"""
import argparse
import os

import numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "estructura_estatica.npz")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stl")
    ap.add_argument("--origen", nargs=3, type=float, required=True, metavar=("X", "Y", "Z"),
                    help="centro del plano de los motores en coordenadas del CAD [mm]")
    ap.add_argument("--grande", type=float, default=400.0, help="extensión mínima de una pieza de la estructura [mm]")
    ap.add_argument("--sobre", type=float, default=14.0, help="margen bajo el plano de los motores [mm]")
    ap.add_argument("--salida", default=OUT)
    a = ap.parse_args()
    import trimesh
    mesh = trimesh.load(a.stl)
    o = np.array(a.origen)
    keep = []
    for part in mesh.split(only_watertight=False):
        lo, hi = part.bounds
        if (hi - lo).max() > a.grande or lo[1] > o[1] - a.sobre:
            keep.append(part)
    s = trimesh.util.concatenate(keep)
    v = s.vertices - o
    V = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]]) / 1000.0
    np.savez_compressed(a.salida, vertices=V.astype(np.float32), faces=s.faces.astype(np.int32))
    print(f"{len(keep)} piezas fijas, {len(s.faces)} triángulos -> {a.salida}")


if __name__ == "__main__":
    main()
