# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Genera config/robots/*.toml (robots de fábrica). Uso: python tools/generar_robots.py

El 6R usa las cotas, masas, centros de masa e inercias que publica ROS-Industrial
para el ABB IRB 120-3/0.58 (paquete abb_irb120_support, licencia Apache 2.0). Los demás
son robots genéricos: cotas típicas de su clase y masas de eslabones tratados como
barras o cajas. Los pares, la fricción y las inercias de los motores son ESTIMADOS
en todos: los fabricantes no los publican.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from delta_core.industrial import library                                   # noqa: E402
from delta_core.industrial.robot import IndustrialRobot, JointSpec, MotorSpec  # noqa: E402

D = math.pi / 180


def box(m, lx, ly, lz):
    return [m / 12 * (ly ** 2 + lz ** 2), m / 12 * (lx ** 2 + lz ** 2), m / 12 * (lx ** 2 + ly ** 2), 0, 0, 0]


def J(nombre, tipo, eje, off, m, com, inertia):
    return JointSpec(nombre, tipo, eje, off, m, com, inertia)


def R(nombre, lo, hi, v, tau, jr, b, tc):
    return MotorSpec(nombre, "R", lo * D, hi * D, v * D, tau, jr, b, tc)


def P(nombre, lo, hi, v, f, mr, b, fc):
    return MotorSpec(nombre, "P", lo, hi, v, f, mr, b, fc)


ROBOTS = [
    IndustrialRobot(
        "antropomorfico_6r", "Brazo antropomórfico 6R", "Antropomórfico (6 GDL, muñeca esférica)",
        [J("Base", "R", "z", [0, 0, 0], 3.067, [9.77e-05, -0.00012, 0.23841], [0.0142175, 0.0144041, 0.0104533, -1.28579e-05, -2.31364e-05, 1.93404e-05]),
         J("Hombro", "R", "y", [0, 0, 0.29], 3.909, [0.00078, -0.00212, 0.10124], [0.0603111, 0.041569, 0.0259548, 9.83431e-06, 5.72407e-05, -0.00050497]),
         J("Codo", "R", "y", [0, 0, 0.27], 2.944, [0.02281, 0.00106, 0.05791], [0.00835606, 0.016713, 0.0126984, -8.01545e-05, 0.00142884, -0.000182227]),
         J("Giro del antebrazo", "R", "x", [0, 0, 0.07], 1.328, [0.2247, 0.00015, 0.00041], [0.00284661, 0.00401346, 0.0052535, -2.12765e-05, -1.6435e-05, 1.31336e-05]),
         J("Flexión de muñeca", "R", "y", [0.302, 0, 0], 0.546, [-0.00109, 3.68e-05, 6.22e-05], [0.000404891, 0.000892825, 0.000815468, 1.61943e-06, 8.46805e-07, -1.51792e-08]),
         J("Giro de la brida", "R", "x", [0.072, 0, 0], 0.137, [-0.00706, -0.00017, -1.32e-06], [0.001, 0.001, 0.001, 0, 0, 0])],
        [R("Eje 1", -165, 165, 250, 120, 0.35, 1.5, 2.5), R("Eje 2", -110, 110, 250, 120, 0.35, 1.5, 2.5), R("Eje 3", -110, 70, 250, 75, 0.18, 0.9, 1.6),
         R("Eje 4", -160, 160, 320, 20, 0.03, 0.15, 0.4), R("Eje 5", -120, 120, 320, 20, 0.03, 0.15, 0.4), R("Eje 6", -400, 400, 420, 12, 0.012, 0.08, 0.25)],
        [0.08, 0, 0], tarea="6d", home=[0, 0, 0, 0, 90 * D, 0], centro=[0.37, 0, 0.18], analitica="antropomorfico", radio=0.045, carga_max=3.0,
        descripcion="Seis giros como un brazo humano: hombro, codo y muñeca esférica. Alcanza cualquier posición y orientación; se usa en soldadura, pintura, ensamble y carga de máquinas.",
        fuente="Cotas, masas e inercias del ABB IRB 120-3/0.58 publicadas por ROS-Industrial (abb_irb120_support, Apache 2.0). Pares, fricción e inercia de motores estimados."),
    IndustrialRobot(
        "scara", "SCARA 4 GDL", "SCARA (R-R-P-R)",
        [J("Brazo 1", "R", "z", [0, 0, 0.32], 4.0, [0.16, 0, 0], box(4.0, 0.36, 0.10, 0.08)), J("Brazo 2", "R", "z", [0.325, 0, 0], 3.2, [0.12, 0, 0.03], box(3.2, 0.30, 0.10, 0.12)),
         J("Husillo", "P", "z", [0.275, 0, 0], 0.8, [0, 0, 0], box(0.8, 0.02, 0.02, 0.30)), J("Giro", "R", "z", [0, 0, -0.10], 0.3, [0, 0, -0.01], box(0.3, 0.05, 0.05, 0.04))],
        [R("Eje 1", -130, 130, 450, 90, 0.25, 0.8, 1.5), R("Eje 2", -145, 145, 600, 45, 0.08, 0.4, 0.8), P("Eje Z", -0.20, 0.0, 1.1, 250, 1.2, 25, 6),
         R("Eje 4", -360, 360, 1500, 6, 0.004, 0.02, 0.1)],
        [0, 0, -0.04], tarea="xyz+giro", home=[0, 60 * D, -0.05, 0], centro=[0.38, 0, 0.05], analitica="scara", radio=0.04, carga_max=3.0,
        descripcion="Dos giros horizontales y un husillo vertical. Rígido en vertical y muy rápido en el plano: ensamble electrónico, atornillado y pick & place.",
        fuente="Robot genérico de 600 mm de alcance. Masas de barras equivalentes; accionamientos estimados."),
    IndustrialRobot(
        "paletizador", "Paletizador con paralelogramo", "Brazo de 4 ejes con paralelogramos",
        [J("Columna", "R", "z", [0, 0, 0.60], 180, [0.05, 0, 0.10], box(180, 0.6, 0.5, 0.5)), J("Brazo", "R", "y", [0.26, 0, 0.21], 95, [0, 0, 0.48], box(95, 0.20, 0.18, 1.05)),
         J("Antebrazo", "R", "y", [0, 0, 1.05], 70, [0.42, 0, 0], box(70, 1.20, 0.18, 0.18)), J("Cabezal", "R", "y", [1.20, 0, 0], 22, [0.08, 0, -0.03], box(22, 0.28, 0.16, 0.16)),
         J("Giro del cabezal", "R", "z", [0.16, 0, -0.12], 12, [0, 0, -0.04], box(12, 0.25, 0.25, 0.10))],
        [R("Eje 1", -180, 180, 130, 4500, 110, 90, 60), R("Eje 2", -40, 85, 110, 5200, 130, 100, 70), R("Eje 3", -25, 100, 120, 3600, 80, 70, 50), R("Eje 4", -300, 300, 350, 260, 2.0, 2.5, 4)],
        [0, 0, -0.12], A=[[1, 0, 0, 0], [0, 1, 0, 0], [0, -1, 1, 0], [0, 0, -1, 0], [0, 0, 0, 1]], tarea="xyz+giro", home=[0, 10 * D, 10 * D, 0], centro=[1.55, 0, 0.70],
        analitica="paletizador", radio=0.11, carga_max=60.0,
        descripcion="El motor del antebrazo va en la columna y lo mueve por un paralelogramo; otro paralelogramo mantiene horizontal la garra sin motor de muñeca. Fin de línea: cajas, sacos y pallets.",
        fuente="Robot genérico de 60 kg de carga y unos 2,6 m de alcance. Masas de barras equivalentes; accionamientos estimados. Barras del paralelogramo sin masa."),
    IndustrialRobot(
        "cartesiano", "Cartesiano / pórtico 3 GDL", "Cartesiano (P-P-P)",
        [J("Puente X", "P", "x", [0, 0, 1.0], 28, [0, 0, 0], box(28, 0.12, 1.2, 0.12)), J("Carro Y", "P", "y", [0, 0, 0], 9, [0, 0, 0], box(9, 0.18, 0.16, 0.20)),
         J("Columna Z", "P", "z", [0, 0, -0.10], 5, [0, 0, 0.10], box(5, 0.08, 0.08, 0.60))],
        [P("Eje X", 0.0, 1.0, 1.8, 700, 9, 60, 20), P("Eje Y", -0.5, 0.5, 1.8, 350, 4, 35, 12), P("Eje Z", -0.6, 0.0, 1.2, 380, 2.5, 30, 10)],
        [0, 0, -0.20], tarea="xyz", home=[0.5, 0, -0.1], centro=[0.5, 0, 0.35], analitica="cartesiano", radio=0.05, carga_max=8.0,
        descripcion="Tres avances perpendiculares: la dinámica es casi constante y desacoplada. Corte, dosificado, impresión, inspección y carga de máquinas.",
        fuente="Robot genérico de 1,0 × 1,0 × 0,6 m. Masas de cajas equivalentes; accionamientos estimados."),
    IndustrialRobot(
        "cilindrico", "Cilíndrico 4 GDL", "Cilíndrico (R-P-P-R)",
        [J("Columna", "R", "z", [0, 0, 0.30], 25, [0, 0, 0.20], box(25, 0.25, 0.25, 0.8)), J("Carro vertical", "P", "z", [0, 0, 0], 12, [0.03, 0, 0], box(12, 0.25, 0.20, 0.20)),
         J("Brazo telescópico", "P", "x", [0.15, 0, 0], 7, [-0.05, 0, 0], box(7, 0.65, 0.08, 0.08)), J("Giro", "R", "z", [0.20, 0, -0.05], 1.2, [0, 0, -0.03], box(1.2, 0.10, 0.10, 0.08))],
        [R("Eje 1", -165, 165, 180, 130, 1.4, 3, 3), P("Eje Z", 0.0, 0.6, 1.3, 1200, 8, 80, 25), P("Eje R", 0.0, 0.5, 1.7, 320, 3, 30, 10), R("Eje 4", -300, 300, 400, 14, 0.02, 0.08, 0.25)],
        [0, 0, -0.10], tarea="xyz+giro", home=[0, 0.2, 0.15, 0], centro=[0.58, 0, 0.35], analitica="cilindrico", radio=0.05, carga_max=6.0,
        descripcion="Columna giratoria con carro vertical y brazo telescópico. Alimentación de prensas, manejo de obleas y de tubos.",
        fuente="Robot genérico. Masas de cajas equivalentes; accionamientos estimados."),
    IndustrialRobot(
        "polar", "Polar (esférico) 3 GDL", "Polar (R-R-P)",
        [J("Base", "R", "z", [0, 0, 0.30], 40, [0, 0, 0.10], box(40, 0.35, 0.35, 0.40)), J("Elevación", "R", "y", [0, 0, 0.35], 22, [0.05, 0, 0], box(22, 0.60, 0.16, 0.16)),
         J("Brazo telescópico", "P", "x", [0.45, 0, 0], 9, [-0.10, 0, 0], box(9, 0.80, 0.08, 0.08))],
        [R("Eje 1", -170, 170, 150, 260, 2.5, 5, 5), R("Eje 2", -50, 60, 120, 320, 2.5, 5, 5), P("Eje R", 0.0, 0.55, 1.1, 320, 4, 40, 12)],
        [0.10, 0, 0], tarea="xyz", home=[0, 0, 0.15], centro=[0.75, 0, 0.45], analitica="polar", radio=0.05, carga_max=8.0,
        descripcion="La configuración del primer robot industrial (Unimate): giro, elevación y brazo telescópico. Fundición y carga de máquinas.",
        fuente="Robot genérico. Masas de cajas equivalentes; accionamientos estimados."),
]

if __name__ == "__main__":
    for r in ROBOTS:
        print(library.save(r, os.path.join(library.FACTORY, r.key + ".toml")))
