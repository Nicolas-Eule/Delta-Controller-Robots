# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Exporta un robot industrial a URDF (visual con primitivas) para otros simuladores."""
from __future__ import annotations

import os
from xml.sax.saxutils import quoteattr

import numpy as np


def build_urdf(rb, rotor=False):
    """rotor=True suma la inercia reflejada del motor en el eje de cada articulación (para simuladores sin «armature»)."""
    v = lambda x: " ".join(f"{float(i):.9g}" for i in x)              # noqa: E731
    L = ['<?xml version="1.0"?>', "<!-- Generado por Delta Controller Robots -->", f"<robot name={quoteattr(rb.key)}>", '  <link name="base"/>']
    parent = "base"
    pts = [j.offset for j in rb.joints[1:]] + [rb.tcp.tolist()]
    mimic = rb.ns != rb.n or not np.allclose(rb.A, np.eye(rb.ns))
    if mimic:
        L.append("  <!-- Mecanismo con transmisión: q_articulaciones = A q_motores + b; A = " + str(rb.A.tolist()) + " -->")
    for i, j in enumerate(rb.joints):
        lo, hi = (rb.q_min @ np.maximum(rb.A[i], 0) + rb.q_max @ np.minimum(rb.A[i], 0) + rb.b[i],
                  rb.q_max @ np.maximum(rb.A[i], 0) + rb.q_min @ np.minimum(rb.A[i], 0) + rb.b[i])
        k = int(np.argmax(np.abs(rb.A[i])))
        I = rb.I[i].copy()
        if rotor and not mimic:
            a = rb.ax[i]; I = I + rb.J_rotor[i] * np.outer(a, a) if j.tipo == "R" else I
        d = np.array(pts[i], float); ln = float(np.linalg.norm(d))
        L += [f'  <joint name="j{i + 1}" type="{"revolute" if j.tipo == "R" else "prismatic"}">', f'    <parent link="{parent}"/>', f'    <child link="l{i + 1}"/>',
              f'    <origin xyz="{v(j.offset)}" rpy="0 0 0"/>', f'    <axis xyz="{v(rb.ax[i])}"/>',
              f'    <limit lower="{lo:.6g}" upper="{hi:.6g}" effort="{rb.tau_max[k]:.6g}" velocity="{rb.v_max[k]:.6g}"/>', "  </joint>",
              f'  <link name="l{i + 1}">', f'    <inertial><mass value="{rb.mass[i]:.9g}"/><origin xyz="{v(rb.com[i])}" rpy="0 0 0"/>',
              f'      <inertia ixx="{I[0, 0]:.9g}" ixy="{I[0, 1]:.9g}" ixz="{I[0, 2]:.9g}" iyy="{I[1, 1]:.9g}" iyz="{I[1, 2]:.9g}" izz="{I[2, 2]:.9g}"/></inertial>']
        if ln > 1e-4:
            u = d / ln; rpy = (0.0, float(np.arccos(np.clip(u[2], -1, 1))), float(np.arctan2(u[1], u[0])))
            L.append(f'    <visual><origin xyz="{v(d / 2)}" rpy="{v(rpy)}"/><geometry><cylinder radius="{rb.radio * 0.8:.4g}" length="{ln:.5g}"/></geometry></visual>')
        L.append("  </link>"); parent = f"l{i + 1}"
    return "\n".join(L + ["</robot>"]) + "\n"


def write_urdf(rb, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_urdf(rb))
    return path
