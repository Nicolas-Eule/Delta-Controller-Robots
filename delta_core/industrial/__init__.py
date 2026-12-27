# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Robots industriales de otros mecanismos (serie y con paralelogramo).

El Delta conserva su propio núcleo (cadena cerrada, cinemática analítica de
delta_core/kinematics). Este paquete aplica la misma idea (rutina -> cinemática
-> ley de control basada en modelo -> planta simulada con motores reales) a
cualquier robot descrito en un archivo config/robots/*.toml:

  robot.py       modelo: articulaciones, eslabones, FK, jacobiano, M(q) y h(q, q̇)
  kinematics.py  cinemática inversa analítica por familia y numérica (DLS)
  routines.py    rutinas de proceso (pick & place, paletizado, soldadura, pintura…)
  control.py     PID, PID + prealimentación, par calculado, modos deslizantes y MPC
  simulate.py    planta, métricas, comparación, tiempo mínimo y productividad
  library.py     lectura, escritura y catálogo de robots
  urdf.py        exportación a URDF
"""
from .library import catalog, load, save, scale          # noqa: F401
from .robot import IndustrialRobot, JointSpec            # noqa: F401
