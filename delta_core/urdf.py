# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""URDF del robot Delta generado a partir de config/delta.toml.

El Delta es una cadena CERRADA y URDF solo describe árboles. Se hace como
en los simuladores de robots paralelos:

  base ─(motor_i, revoluta)─ brazo_i ─(rótula sup., esférica)─ barra_i{a,b}
                                    (dos barras por paralelogramo)
  barra_0a ─(rótula inf., esférica)─ plataforma

y los otros 5 extremos de barra se unen a la plataforma con restricciones
punto a punto en el simulador (PyBullet: createConstraint POINT2POINT).
Así cada paralelogramo es físico (dos barras), la plataforma queda paralela
a la base sin imponerlo y las masas e inercias están donde están.

Masas e inercias: varillas uniformes (m L^2 / 12) con las masas del .toml;
la inercia reflejada del rotor del MX-64 (J_m, ya multiplicada por N^2) se
suma a la inercia del brazo alrededor del eje del motor.

El ángulo de la articulación del URDF es el mismo theta de la app
(positivo = brazo hacia abajo), así que la cinemática analítica se usa tal cual.
"""
from __future__ import annotations

import math
import os

import numpy as np

SIDES = (("a", 1.0), ("b", -1.0))


def _inertia_rod_x(m, L, rad=0.004):
    """Varilla a lo largo de x, inercia en su centro de masa."""
    ixx = 0.5 * m * rad ** 2
    iyy = izz = m * L ** 2 / 12 + 0.25 * m * rad ** 2
    return ixx, iyy, izz


def _inertial(mass, xyz, ixx, iyy, izz):
    return (f'    <inertial>\n      <origin xyz="{xyz[0]:.6f} {xyz[1]:.6f} {xyz[2]:.6f}" rpy="0 0 0"/>\n'
            f'      <mass value="{mass:.6f}"/>\n'
            f'      <inertia ixx="{ixx:.3e}" ixy="0" ixz="0" iyy="{iyy:.3e}" iyz="0" izz="{izz:.3e}"/>\n'
            f'    </inertial>\n')


def _visual_rod(L, rad, color):
    return (f'    <visual>\n      <origin xyz="{L / 2:.6f} 0 0" rpy="0 1.570796 0"/>\n'
            f'      <geometry><cylinder radius="{rad}" length="{L:.6f}"/></geometry>\n'
            f'      <material name="{color[0]}"><color rgba="{color[1]}"/></material>\n    </visual>\n')


def wrist_offsets(m):
    """Puntos de unión de las barras en la plataforma, en el marco de la plataforma
    (centro de la plataforma, ejes = marco del brazo 0 sin girar)."""
    w2 = m.raw.get("geometria", {}).get("ancho_paralelogramo", 0.072) / 2
    out = {}
    for i in range(3):
        a = m.phi[i] - m.phi[0]
        u = np.array([math.cos(a), math.sin(a), 0.0]); t = np.array([-math.sin(a), math.cos(a), 0.0])
        for s_name, s in SIDES:
            out[(i, s_name)] = m.r * u + s * w2 * t
    return out


def masses(m, payload=0.0, inertia_scale=1.0):
    return dict(brazo=m.m_brazo * inertia_scale, codo=m.m_codo * inertia_scale,
                barra=m.m_antebrazo * inertia_scale / 2,
                plataforma=m.m_plataforma + payload, J_m=m.J_m * inertia_scale)


def build_urdf(m, payload=0.0, inertia_scale=1.0) -> str:
    w2 = m.raw.get("geometria", {}).get("ancho_paralelogramo", 0.072) / 2
    ms = masses(m, payload, inertia_scale)
    gray = ("gris", "0.55 0.58 0.62 1"); blue = ("azul", "0.16 0.45 0.85 1"); orange = ("naranja", "0.95 0.55 0.15 1")
    L = ['<?xml version="1.0"?>',
         '<!-- Generado por Delta Controller Robots (delta_core/urdf.py) desde config/delta.toml. No editar a mano. -->',
         '<robot name="delta">',
         '  <link name="base">',
         _inertial(1.0, (0, 0, 0), 1e-3, 1e-3, 1e-3).rstrip("\n"),
         f'    <visual>\n      <geometry><cylinder radius="{m.R + 0.02:.4f}" length="0.006"/></geometry>\n'
         f'      <material name="{gray[0]}"><color rgba="{gray[1]}"/></material>\n    </visual>',
         '  </link>']
    # brazo: varilla L1 + masa del eje de la rótula superior en el codo
    mb, mc = ms["brazo"], ms["codo"]
    m_arm = mb + mc
    xc = (mb * m.L1 / 2 + mc * m.L1) / m_arm
    ixx, iyy, izz = _inertia_rod_x(mb, m.L1)
    iyy = iyy + mb * (xc - m.L1 / 2) ** 2 + mc * (m.L1 - xc) ** 2 + ms["J_m"]
    izz = izz + mb * (xc - m.L1 / 2) ** 2 + mc * (m.L1 - xc) ** 2 + ms["J_m"] / 2
    ixx = ixx + ms["J_m"] / 2      # rotor como disco (cumple la desigualdad triangular); el brazo solo gira en y
    bx, by, bz = _inertia_rod_x(ms["barra"], m.L2)
    for i in range(3):
        ph = float(m.phi[i])
        L += [f'  <joint name="motor_{i + 1}" type="revolute">',
              '    <parent link="base"/>', f'    <child link="brazo_{i + 1}"/>',
              f'    <origin xyz="{m.R * math.cos(ph):.6f} {m.R * math.sin(ph):.6f} 0" rpy="0 0 {ph:.6f}"/>',
              '    <axis xyz="0 1 0"/>',
              f'    <limit lower="{m.q_min:.4f}" upper="{m.q_max:.4f}" effort="{m.tau_lim}" velocity="{m.w_noload:.3f}"/>',
              '    <dynamics damping="0" friction="0"/>',
              '  </joint>',
              f'  <link name="brazo_{i + 1}">',
              _inertial(m_arm, (xc, 0, 0), ixx, iyy, izz).rstrip("\n"),
              _visual_rod(m.L1, 0.008, blue).rstrip("\n"),
              '  </link>']
        for s_name, s in SIDES:
            L += [f'  <joint name="rotula_sup_{i + 1}{s_name}" type="spherical">',
                  f'    <parent link="brazo_{i + 1}"/>', f'    <child link="barra_{i + 1}{s_name}"/>',
                  f'    <origin xyz="{m.L1:.6f} {s * w2:.6f} 0" rpy="0 0 0"/>',
                  '    <axis xyz="0 0 1"/>',
                  '  </joint>',
                  f'  <link name="barra_{i + 1}{s_name}">',
                  _inertial(ms["barra"], (m.L2 / 2, 0, 0), bx, by, bz).rstrip("\n"),
                  _visual_rod(m.L2, 0.004, orange).rstrip("\n"),
                  '  </link>']
    mp = ms["plataforma"]
    ip = 0.5 * mp * m.r ** 2
    L += ['  <joint name="rotula_inf_1a" type="spherical">',
          '    <parent link="barra_1a"/>', '    <child link="plataforma"/>',
          f'    <origin xyz="{m.L2:.6f} 0 0" rpy="0 0 0"/>',
          '    <axis xyz="0 0 1"/>',
          '  </joint>',
          '  <link name="plataforma">',
          _inertial(mp, (-m.r, -w2, 0), ip / 2, ip / 2, ip).rstrip("\n"),
          f'    <visual>\n      <origin xyz="{-m.r:.6f} {-w2:.6f} 0" rpy="0 0 0"/>\n'
          f'      <geometry><cylinder radius="{m.r + 0.006:.4f}" length="0.008"/></geometry>\n'
          f'      <material name="{gray[0]}"/>\n    </visual>',
          '  </link>',
          '  <!-- Cierres de la cadena (no caben en URDF): barra_ib extremo (L2,0,0) y barra_ia (i>1)',
          '       se unen a la plataforma con restricciones punto a punto en el simulador. -->']
    for (i, s_name), off in wrist_offsets(m).items():
        if (i, s_name) == (0, "a"):
            continue
        L.append(f'  <!-- cierre barra_{i + 1}{s_name} -> plataforma en ({off[0]:.5f}, {off[1]:.5f}, {off[2]:.5f}) m -->')
    L.append('</robot>')
    return "\n".join(L) + "\n"


def write_urdf(m, path=None, payload=0.0, inertia_scale=1.0) -> str:
    if path is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "urdf",
                            "delta.urdf")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_urdf(m, payload, inertia_scale))
    return path
