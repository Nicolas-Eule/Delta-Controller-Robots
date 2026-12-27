# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Exporta los robots (cadena cinemática y mallas) al laboratorio interactivo: docs/interactivo/robots.js."""
import base64
import json
import os
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
import numpy as np

from app import robot_shapes as S
from app.robot_mesh import ASSET, RobotMeshes
from delta_core.industrial import library
from delta_core.kinematics import geometry as G
from delta_core.kinematics.analytic import fk_closed
from delta_core.model import DeltaModel

b64 = lambda a: base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()
NOM = {"antropomorfico_6r": "Antropomórfico 6R", "scara": "SCARA", "paletizador": "Paletizador", "cartesiano": "Cartesiano", "cilindrico": "Cilíndrico", "polar": "Polar"}


def malla(v, f, c, n=None):
    """Vértices en 16 bits, normales en 8 y colores por paleta: unas seis veces menos que un STL."""
    lo, hi = v.min(0), v.max(0); s = np.maximum(hi - lo, 1e-9); pal, ix = np.unique(np.round(c[:, :3], 3), axis=0, return_inverse=True)
    m = dict(lo=[round(float(x), 6) for x in lo], s=[round(float(x), 6) for x in s], v=b64(np.round((v - lo) / s * 65535).astype("<u2")), f=b64(f.astype("<u4" if len(v) > 65535 else "<u2")), pal=pal.tolist(), c=b64(ix.reshape(-1).astype("u1")))
    if n is not None:
        m["n"] = b64(np.clip(np.round(n * 127), -127, 127).astype("i1"))
    return m


def industrial(k):
    """Las piezas quedan en el marco del eslabón que las mueve (igual que `robot_shapes.pose`)."""
    rb = library.load(os.path.join(library.FACTORY, k + ".toml")); grupos = {}
    for p in S.build(rb, None):
        via = None if p.via is None else (int(p.via[0]), *[float(x) for x in p.via[1]]); grupos.setdefault((p.rot, p.org, via), []).append(p)
    P = []
    for (rot, org, via), L in grupos.items():
        off = np.cumsum([0] + [len(x.v) for x in L[:-1]]); P.append(dict(rot=rot, org=org, via=via, **malla(np.vstack([x.v for x in L]), np.vstack([x.f + d for x, d in zip(L, off)]), np.vstack([x.c for x in L]), np.vstack([x.n for x in L]))))
    return dict(nombre=NOM[k], tipo="serie", ejes=[dict(tipo=j.tipo, eje=j.eje, off=[float(x) for x in j.offset]) for j in rb.joints], A=np.asarray(rb.A).tolist(), tcp=[float(x) for x in rb.tcp], rev=[bool(x) for x in rb.mrev], qmin=[float(x) for x in rb.q_min], qmax=[float(x) for x in rb.q_max], home=[float(x) for x in rb.home], centro=[float(x) for x in rb.centro], nombres=[m.nombre for m in rb.motors], mallas=P)


def delta():
    m = DeltaModel.load(); r = RobotMeshes(m, ASSET); P = []
    for V, F, c in r.static():
        if not (c[0] > 0.95 and c[2] < 0.3) and V[:, 2].min() > -0.15:
            P.append(dict(grupo="fijo", **malla(np.asarray(V, float), np.asarray(F), np.tile([max(x, 0.25) for x in c[:3]], (len(V), 1)))))
    q = np.radians([40.0] * 3); p = fk_closed(m, q); Vs = r.pose(q, p)
    for n, L in r.parts.items():
        if n == "fijo":
            continue
        for (V0, F, c), V in zip(L, Vs[n]):
            c = (1.0, 0.5, 0.14) if "brazo" in n.lower() else [max(c[0], 0.2), max(c[1], 0.21), max(c[2], 0.23)]; P.append(dict(grupo=n, **malla(np.asarray(V, float), np.asarray(F), np.tile(c[:3], (len(V), 1)))))
    return dict(nombre="Delta", tipo="delta", R=m.R, r=m.r, L1=m.L1, L2=m.L2, phi=[float(x) for x in m.phi], qref=q.tolist(), pref=p.tolist(), sentido=float(r.sign), barra={k: [float(x) for x in v] for k, v in r.bar_off.items()}, S=np.asarray(r.S).tolist(), centro=[0, 0, -0.30], mallas=P)


if __name__ == "__main__":
    D = {"delta": delta()}; D.update({k: industrial(k) for k in library.ORDEN}); p = os.path.join(R, "docs", "interactivo", "robots.js"); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write("// Generado por tools/exportar_web.py. No editar a mano.\nwindow.ROBOTS=" + json.dumps(D, ensure_ascii=False, separators=(",", ":")) + ";\n"); print(os.path.getsize(p) // 1024, "KB")
    for k, d in D.items():
        print(k, len(json.dumps(d["mallas"])) // 1024, len(d["mallas"]), "mallas")
