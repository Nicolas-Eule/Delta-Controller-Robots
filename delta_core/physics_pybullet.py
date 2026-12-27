# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Planta física del gemelo digital con PyBullet (URDF + motores MX-64).

Misma interfaz que dynamics.ServoPlant (mode, step, measure, q, qd,
tau_applied, set_payload), así que el ejecutor, el banco de pruebas y la
app la usan sin cambios. Diferencias con la planta de Codourey:

  - la dinámica la integra PyBullet (Featherstone + restricciones) con las
    masas reales de cada barra del paralelogramo, no masas concentradas;
  - la cadena cerrada se cierra con 5 restricciones punto a punto;
  - el par de cada eje sale del modelo eléctrico del MX-64
    (delta_core/motor.py: firmware de posición o de corriente, recta
    par-velocidad, fuerza contraelectromotriz) menos la fricción del reductor.

Requiere `pip install pybullet`. Si no está, available() devuelve False y la
app vuelve a la planta de Codourey.
"""
from __future__ import annotations

import math
import os
import tempfile

import numpy as np

from .dynamics import ServoPlant
from .kinematics.analytic import fk_closed
from . import urdf as U

try:
    import pybullet as pb
except Exception:          # pragma: no cover - depende de la instalación
    pb = None


def available():
    return pb is not None


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1.0, 0], [-s, 0, c]])


def _align(a, b):
    """Rotación mínima que lleva el vector unitario a sobre b."""
    v = np.cross(a, b); c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-12:
        return np.eye(3) if c > 0 else -np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


def _quat(Rm):
    """Matriz de rotación -> cuaternión [x, y, z, w] (convención de PyBullet)."""
    t = np.trace(Rm)
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        w = 0.25 * s; x = (Rm[2, 1] - Rm[1, 2]) / s; y = (Rm[0, 2] - Rm[2, 0]) / s; z = (Rm[1, 0] - Rm[0, 1]) / s
    else:
        i = int(np.argmax(np.diag(Rm)))
        if i == 0:
            s = math.sqrt(1.0 + Rm[0, 0] - Rm[1, 1] - Rm[2, 2]) * 2
            w = (Rm[2, 1] - Rm[1, 2]) / s; x = 0.25 * s; y = (Rm[0, 1] + Rm[1, 0]) / s; z = (Rm[0, 2] + Rm[2, 0]) / s
        elif i == 1:
            s = math.sqrt(1.0 + Rm[1, 1] - Rm[0, 0] - Rm[2, 2]) * 2
            w = (Rm[0, 2] - Rm[2, 0]) / s; x = (Rm[0, 1] + Rm[1, 0]) / s; y = 0.25 * s; z = (Rm[1, 2] + Rm[2, 1]) / s
        else:
            s = math.sqrt(1.0 + Rm[2, 2] - Rm[0, 0] - Rm[1, 1]) * 2
            w = (Rm[1, 0] - Rm[0, 1]) / s; x = (Rm[0, 2] + Rm[2, 0]) / s; y = (Rm[1, 2] + Rm[2, 1]) / s; z = 0.25 * s
    return [x, y, z, w]


class PyBulletPlant(ServoPlant):
    """Gemelo físico: el robot del URDF en PyBullet movido por 3 modelos de MX-64."""

    def __init__(self, m, payload=0.0, inertia_scale=1.10, friction_scale=1.30, q0=None, rng=None, gui=False):
        if pb is None:
            raise RuntimeError("PyBullet no está instalado (pip install pybullet)")
        super().__init__(m, payload=payload, inertia_scale=inertia_scale, friction_scale=friction_scale,
                         q0=q0, rng=rng)
        self.inertia_scale = inertia_scale
        self.cid = pb.connect(pb.GUI if gui else pb.DIRECT)
        self._h = m.dt / m.substeps
        pb.setGravity(0, 0, -9.81, physicsClientId=self.cid)
        pb.setTimeStep(self._h, physicsClientId=self.cid)
        pb.setPhysicsEngineParameter(numSolverIterations=150, physicsClientId=self.cid)
        fd, path = tempfile.mkstemp(suffix=".urdf"); os.close(fd)
        U.write_urdf(m, path, payload, inertia_scale)
        self.body = pb.loadURDF(path, useFixedBase=True, physicsClientId=self.cid,
                                flags=pb.URDF_USE_INERTIA_FROM_FILE)
        os.remove(path)
        self.idx = {pb.getJointInfo(self.body, j, physicsClientId=self.cid)[1].decode(): j
                    for j in range(pb.getNumJoints(self.body, physicsClientId=self.cid))}
        self.motors = [self.idx[f"motor_{i + 1}"] for i in range(3)]
        self.platform = self.idx["rotula_inf_1a"]
        self._free_joints()
        self.reset_pose(self.q)
        self._close_chain()

    # ----------------------------------------------------------- armado
    def _free_joints(self):
        c = self.cid
        pb.setJointMotorControlArray(self.body, self.motors, pb.VELOCITY_CONTROL, forces=[0, 0, 0], physicsClientId=c)
        for name, j in self.idx.items():
            if name.startswith("rotula"):
                pb.setJointMotorControlMultiDof(self.body, j, pb.POSITION_CONTROL, targetPosition=[0, 0, 0, 1],
                                                positionGain=0, velocityGain=0, force=[0, 0, 0], physicsClientId=c)
                pb.changeDynamics(self.body, j, jointDamping=1e-4, physicsClientId=c)

    def _close_chain(self):
        m, c = self.m, self.cid
        off = U.wrist_offsets(m)
        self.constraints = []
        for (i, s), o in off.items():
            if (i, s) == (0, "a"):
                continue
            cid = pb.createConstraint(self.body, self.idx[f"rotula_sup_{i + 1}{s}"], self.body, self.platform,
                                      pb.JOINT_POINT2POINT, [0, 0, 0], [m.L2 / 2, 0, 0], list(o), physicsClientId=c)
            pb.changeConstraint(cid, maxForce=1e4, physicsClientId=c)
            self.constraints.append(cid)

    def reset_pose(self, q):
        """Coloca todo el mecanismo en la configuración de los motores q (cinemática analítica)."""
        m, c = self.m, self.cid
        q = np.asarray(q, float)
        p = fk_closed(m, q)
        w2 = m.raw.get("geometria", {}).get("ancho_paralelogramo", 0.072) / 2
        R_bar0a = None
        for i in range(3):
            ph = float(m.phi[i])
            u = np.array([math.cos(ph), math.sin(ph), 0.0]); t = np.array([-math.sin(ph), math.cos(ph), 0.0])
            R_arm = _rz(ph) @ _ry(q[i])
            pb.resetJointState(self.body, self.motors[i], q[i], 0.0, physicsClientId=c)
            E = m.R * u + m.L1 * (math.cos(q[i]) * u - math.sin(q[i]) * np.array([0, 0, 1.0]))
            for s_name, s in U.SIDES:
                d = (p + m.r * u + s * w2 * t) - (E + s * w2 * t)
                d = d / np.linalg.norm(d)
                R_bar = _align(R_arm[:, 0], d) @ R_arm
                pb.resetJointStateMultiDof(self.body, self.idx[f"rotula_sup_{i + 1}{s_name}"], _quat(R_arm.T @ R_bar),
                                           [0, 0, 0], physicsClientId=c)
                if (i, s_name) == (0, "a"):
                    R_bar0a = R_bar
        pb.resetJointStateMultiDof(self.body, self.platform, _quat(R_bar0a.T @ _rz(float(m.phi[0]))), [0, 0, 0],
                                   physicsClientId=c)
        self.q = q.copy(); self.qd = np.zeros(3)

    # ----------------------------------------------------------- interfaz de planta
    def set_payload(self, payload):
        ms = U.masses(self.m, payload, self.inertia_scale)
        pb.changeDynamics(self.body, self.platform, mass=ms["plataforma"], physicsClientId=self.cid)
        self.dyn.set_payload(payload)

    def _read_joints(self):
        st = pb.getJointStates(self.body, self.motors, physicsClientId=self.cid)
        return np.array([s[0] for s in st]), np.array([s[1] for s in st])

    def step(self, cmd, dt, substeps):
        h = dt / substeps
        if abs(h - self._h) > 1e-12:
            pb.setTimeStep(h, physicsClientId=self.cid); self._h = h
        cmd = np.asarray(cmd, float)
        for _ in range(substeps):
            c = self._delayed(cmd, h)
            tau = self.motor.torque(c, self.q, self.qd, h)
            net = tau - self.motor.friction(self.qd)
            pb.setJointMotorControlArray(self.body, self.motors, pb.TORQUE_CONTROL, forces=net.tolist(),
                                         physicsClientId=self.cid)
            pb.stepSimulation(physicsClientId=self.cid)
            self.q, self.qd = self._read_joints()
            self.tau_applied = tau
        return self.measure()

    def platform_position(self):
        """Centro de la plataforma según PyBullet (para comparar con la FK analítica)."""
        return np.array(pb.getLinkState(self.body, self.platform, physicsClientId=self.cid)[0])

    def static_torques(self, q):
        """Par de gravedad que necesitan los motores para sostener la pose q (PyBullet)."""
        self.reset_pose(q)
        best = None
        for _ in range(3):
            pb.setJointMotorControlArray(self.body, self.motors, pb.POSITION_CONTROL, targetPositions=list(q),
                                         positionGains=[1.0] * 3, velocityGains=[1.0] * 3, forces=[50] * 3,
                                         physicsClientId=self.cid)
            for _ in range(400):
                pb.stepSimulation(physicsClientId=self.cid)
            best = np.array([s[3] for s in pb.getJointStates(self.body, self.motors, physicsClientId=self.cid)])
        self._free_joints()
        return best

    def close(self):
        try:
            pb.disconnect(self.cid)
        except Exception:
            pass

    def __del__(self):
        self.close()
