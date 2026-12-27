# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Demostración en la ventana 3D de PyBullet: el URDF del Delta movido por los
modelos de los MX-64 con la ley de control elegida.

    python tools/simular_pybullet.py --control ctc --rutina circulo
    python tools/simular_pybullet.py --control smc --via par      (ver la vibración del modo par)
    python tools/simular_pybullet.py --solo-urdf                   (escribe assets/urdf/delta.urdf)

Necesita: pip install pybullet  (en Windows ver la guía: Build Tools de C++ o conda-forge).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from delta_core import control, trajectory, urdf  # noqa: E402
from delta_core.model import DeltaModel  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--control", default="ctc", choices=control.ORDER)
    ap.add_argument("--via", default=None, choices=list(control.VIAS))
    ap.add_argument("--rutina", default="circulo", choices=[k for k in trajectory.ROUTINES if k not in ("puntos", "muestras")])
    ap.add_argument("--carga", type=float, default=0.0, help="kg en la plataforma")
    ap.add_argument("--sin-ventana", action="store_true")
    ap.add_argument("--solo-urdf", action="store_true")
    a = ap.parse_args()
    m = DeltaModel.load(a.config)
    path = urdf.write_urdf(m)
    print(f"URDF: {path}")
    if a.solo_urdf:
        return
    from delta_core.physics_pybullet import PyBulletPlant
    import pybullet as pb
    tr = trajectory.build(a.rutina, dt=m.dt)
    q_ref, qd_ref, qdd_ref = tr.joint_reference(m)
    gains = {"via": a.via} if a.via else None
    ctrl = control.make_controller(a.control, m, a.carga, gains)
    ctrl.reset(q_ref, qd_ref, qdd_ref, m.dt)
    plant = PyBulletPlant(m, payload=a.carga, q0=q_ref[0], gui=not a.sin_ventana)
    plant.mode = ctrl.mode
    if not a.sin_ventana:
        pb.resetDebugVisualizerCamera(0.55, 35, -25, [0, 0, -0.25], physicsClientId=plant.cid)
        pts = tr.p[::5]
        for p0, p1 in zip(pts[:-1], pts[1:]):
            pb.addUserDebugLine(p0, p1, [0.1, 0.6, 0.2], 2, physicsClientId=plant.cid)
    qm, vm = plant.measure()
    err = []
    for k in range(len(tr.t)):
        t0 = time.perf_counter()
        _, cmd = ctrl.step(k, qm, vm)
        qm, vm = plant.step(cmd, m.dt, m.substeps)
        err.append(np.linalg.norm(plant.platform_position() - tr.p[min(k + 1, len(tr.t) - 1)]) * 1e3)
        if not a.sin_ventana:
            time.sleep(max(0.0, m.dt - (time.perf_counter() - t0)))
    print(f"{control.CONTROLLERS[a.control].name} ({ctrl.via}) en PyBullet: error RMS {np.sqrt(np.mean(np.square(err))):.2f} mm, "
          f"máx {max(err):.2f} mm")
    if not a.sin_ventana:
        input("Enter para cerrar…")
    plant.close()


if __name__ == "__main__":
    main()
