# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Extrae R, r, L1, L2 y la pose de ensamble desde el STEP del robot.

Método: en el ensamble hay tres juegos de tres pasadores iguales (diámetro
7 mm): ejes de los motores (hombros), ejes de las rótulas superiores (codos)
y ejes de las rótulas inferiores (muñecas). Se agrupan los sólidos por
volumen; de los grupos de 3 piezas con cilindros de R = 3.5 mm se toman los
tres de menor volumen (los pasadores) y se ordenan por altura. Con sus centroides:
    centro base = promedio de los hombros (plano horizontal)
    R  = distancia centro -> hombro         r  = distancia centro -> muñeca
    L1 = || codo - hombro ||  (en el plano del brazo)
    L2 = || muñeca - codo ||
Requiere:  pip install cadquery-ocp
Uso:       python tools/extraer_geometria_cad.py Robot_Delta.stp [--up y]
"""
import argparse
import math
from collections import defaultdict

import numpy as np


def solids(path):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.GProp import GProp_GProps
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    r = STEPControl_Reader(); r.ReadFile(path); r.TransferRoots(); shp = r.OneShape()
    ex = TopExp_Explorer(shp, TopAbs_SOLID)
    out = []
    while ex.More():
        s = ex.Current()
        p = GProp_GProps(); BRepGProp.VolumeProperties_s(s, p); c = p.CentreOfMass()
        radii = set()
        fe = TopExp_Explorer(s, TopAbs_FACE)
        while fe.More():
            a = BRepAdaptor_Surface(TopoDS.Face(fe.Current()) if hasattr(TopoDS, "Face") else TopoDS.Face_s(fe.Current()))
            if a.GetType() == GeomAbs_Cylinder:
                radii.add(round(a.Cylinder().Radius(), 2))
            fe.Next()
        out.append(dict(vol=p.Mass(), c=np.array([c.X(), c.Y(), c.Z()]), radii=radii))
        ex.Next()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--up", default="y", choices=["x", "y", "z"], help="eje vertical del CAD (Inventor: y)")
    ap.add_argument("--pin-radius", type=float, default=3.5)
    a = ap.parse_args()
    S = solids(a.step)
    groups = defaultdict(list)
    for s in S:
        # pasadores: solo tienen superficies cilíndricas del radio del pasador (o menores)
        if a.pin_radius in s["radii"] and max(s["radii"]) <= a.pin_radius + 0.05:
            groups[round(s["vol"], 0)].append(s)
    trios = [g for g in groups.values() if len(g) == 3]
    trios = sorted(trios, key=lambda g: g[0]["vol"])[:3]   # los pasadores son las piezas más pequeñas
    up = "xyz".index(a.up)
    hz = [i for i in range(3) if i != up]
    trios.sort(key=lambda g: -np.mean([s["c"][up] for s in g]))
    if len(trios) < 3:
        raise SystemExit(f"Se esperaban 3 grupos de pasadores, se hallaron {len(trios)}")
    sh, el, wr = [np.array([s["c"] for s in g]) for g in trios[:3]]
    center = sh[:, hz].mean(0)
    rad = lambda P: np.mean(np.linalg.norm(P[:, hz] - center, axis=1))  # noqa: E731
    R, Re, r = rad(sh), rad(el), rad(wr)
    h_sh, h_el, h_wr = sh[:, up].mean(), el[:, up].mean(), wr[:, up].mean()
    L1 = math.hypot(Re - R, h_sh - h_el); L2 = math.hypot(Re - r, h_el - h_wr)
    theta = math.degrees(math.atan2(h_sh - h_el, Re - R))
    ang = sorted(round(math.degrees(math.atan2(p[hz[1]] - center[1], p[hz[0]] - center[0])) % 360, 1) for p in sh)
    origin = np.zeros(3); origin[hz[0]], origin[hz[1]], origin[up] = center[0], center[1], h_sh
    print(f"Origen del marco del robot (centro del plano de los motores, coordenadas del CAD): "
          f"{origin[0]:.2f} {origin[1]:.2f} {origin[2]:.2f} mm")
    print(f"R  = {R:.2f} mm\nr  = {r:.2f} mm\nL1 = {L1:.2f} mm\nL2 = {L2:.2f} mm")
    print(f"Pose de ensamble: theta = {theta:.2f}°, plataforma a {h_wr - h_sh:.2f} mm del plano de los motores")
    print(f"Direcciones de los brazos (ejes del CAD {'xyz'[hz[0]]}{'xyz'[hz[1]]}): {ang}°")
    if up == 1:
        print(f"  en el marco del robot (Y = -z del CAD): {sorted(round((-x) % 360, 1) for x in ang)}°")
    print("Copie estos valores en config/delta.toml [geometria] (en metros).")


if __name__ == "__main__":
    main()
