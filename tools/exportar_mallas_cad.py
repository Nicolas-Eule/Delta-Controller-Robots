# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Exporta las mallas del STEP para la vista 3D sólida de la aplicación.

Cada sólido se triangula, se pasa al marco del robot (m, Z arriba) y se
clasifica por volumen y posición:
  fijo        estructura, niveladores, placa superior, soportes y ejes de motor
  brazo_i     Eslabon_Superior + Eje_Rotula_Sup del brazo i (gira con theta_i)
  barra_i_s   cada Eslabon_Inferior (lado s = -1/+1 del paralelogramo i)
  plataforma  Soporte_Efector_Final + 3 Eje_Rotula_Inf (se traslada)
El resultado es assets/robot_mallas.npz. Requiere cadquery-ocp.

Cara frontal: el marco del robot se gira alrededor de Z para que la cara de
la estructura elegida como frontal quede mirando hacia -Y (la vista «Frente»
de la app). --frente-deg es el acimut de esa cara en el marco del CAD
(X = x, Y = -z): -60 = la cara que queda entre las caras Izquierda y Derecha
del STEP de 2026-12-10 (frente al brazo 2). Después copie en
config/delta.toml phi_deg = las direcciones que imprime este script.

Uso: python tools/exportar_mallas_cad.py Robot_Delta.stp [--origen -60.77 703.61 2483.89] [--tol 0.4] [--frente-deg -60]
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from delta_core.model import DeltaModel  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "robot_mallas.npz")
# colores del CAD (Inventor): estructura naranja, piezas impresas claras, barras negras
COL = dict(estructura=(1.0, 0.70, 0.18, 1.0), negro=(0.08, 0.08, 0.09, 1.0), claro=(0.93, 0.93, 0.94, 1.0),
           gris=(0.75, 0.75, 0.75, 1.0), lila=(0.77, 0.76, 0.80, 1.0))


def tessellate(shape, tol):
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    BRepMesh_IncrementalMesh(shape, tol, False, 0.35, True)
    V, F, n = [], [], 0
    ex = TopExp_Explorer(shape, TopAbs_FACE)
    while ex.More():
        face = TopoDS.Face_s(ex.Current()) if hasattr(TopoDS, "Face_s") else TopoDS.Face(ex.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
            tr = loc.Transformation()
            pts = []
            for i in range(1, tri.NbNodes() + 1):
                p = tri.Node(i).Transformed(tr); pts.append((p.X(), p.Y(), p.Z()))
            rev = face.Orientation() == TopAbs_REVERSED
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                F.append((n + a - 1, n + b - 1, n + c - 1) if rev else (n + a - 1, n + c - 1, n + b - 1))   # normales hacia afuera para el visor
            V += pts; n += len(pts)
        ex.Next()
    return np.array(V, float), np.array(F, int)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--origen", nargs=3, type=float, default=[-60.77, 703.61, 2483.89])
    ap.add_argument("--tol", type=float, default=0.4, help="tolerancia de triangulación [mm]")
    ap.add_argument("--frente-deg", type=float, default=-60.0, help="acimut de la cara frontal en el marco del CAD [°]")
    ap.add_argument("--phi-cad", nargs=3, type=float, default=[180.0, 300.0, 60.0],
                    help="dirección de los brazos 1, 2, 3 en el marco del CAD [°] (tools/extraer_geometria_cad.py)")
    a = ap.parse_args()
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    m = DeltaModel.load()
    r = STEPControl_Reader(); r.ReadFile(a.step); r.TransferRoots(); shape = r.OneShape()
    o = np.array(a.origen)
    giro = np.radians(-90.0 - a.frente_deg)                 # la cara frontal pasa a mirar hacia -Y
    cg, sg = np.cos(giro), np.sin(giro)
    Rz = np.array([[cg, -sg, 0], [sg, cg, 0], [0, 0, 1.0]])
    to_cad = lambda P: np.column_stack([P[:, 0] - o[0], -(P[:, 2] - o[2]), P[:, 1] - o[1]]) / 1000.0  # noqa: E731
    to_robot = lambda P: to_cad(P) @ Rz.T  # noqa: E731
    phi = np.radians(a.phi_cad) + giro
    phi_deg = [round(float(np.degrees(f)) % 360, 2) for f in phi]
    groups = {}

    def add(name, V, F, color):
        g = groups.setdefault(name, {})
        vv, ff = g.setdefault(color, ([], []))
        ff.append(F + sum(len(x) for x in vv)); vv.append(V)

    ex = TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        so = ex.Current()
        gp = GProp_GProps(); BRepGProp.VolumeProperties_s(so, gp)
        vol = gp.Mass() / 1000.0                                  # cm3
        c = gp.CentreOfMass(); cen = to_robot(np.array([[c.X(), c.Y(), c.Z()]]))[0]
        V, F = tessellate(so, a.tol); V = to_robot(V)
        ang = np.degrees(np.arctan2(cen[1], cen[0])) % 360
        arm = int(np.argmin([abs((ang - np.degrees(f) + 180) % 360 - 180) for f in phi]))
        if abs(vol - 11.97) < 0.3:
            add(f"brazo_{arm}", V, F, "lila")
        elif abs(vol - 4.11) < 0.1:
            add(f"brazo_{arm}", V, F, "claro")
        elif abs(vol - 20.21) < 0.5:
            t = np.array([-np.sin(phi[arm]), np.cos(phi[arm]), 0.0])
            add(f"barra_{arm}_{'p' if cen @ t > 0 else 'n'}", V, F, "negro")
        elif abs(vol - 24.11) < 0.3 or abs(vol - 4.30) < 0.1:
            add("plataforma", V, F, "claro")
        elif vol > 1000:
            add("fijo", V, F, "estructura")
        elif abs(vol - 5.05) < 0.2:
            add("fijo", V, F, "negro")
        elif abs(vol - 1.35) < 0.1:
            add("fijo", V, F, "gris")
        else:
            add("fijo", V, F, "claro")
        ex.Next()
    out = {"theta0": np.float32(m.theta_cad), "phi0_deg": np.float32(phi_deg[0])}
    for name, g in groups.items():
        for k, (vv, ff) in g.items():
            out[f"{name}|{k}|v"] = np.vstack(vv).astype(np.float32)
            out[f"{name}|{k}|f"] = np.vstack(ff).astype(np.int32)
            out[f"{name}|{k}|c"] = np.array(COL[k], np.float32)
    np.savez_compressed(OUT, **out)
    print(f"{len(groups)} grupos, {sum(len(v) for k, v in out.items() if k.endswith('|f'))} triángulos -> {OUT}")
    for name, g in sorted(groups.items()):
        print(f"  {name}: {', '.join(g)}")
    print(f"Copie en config/delta.toml [geometria]:  phi_deg = {phi_deg}")


if __name__ == "__main__":
    main()
