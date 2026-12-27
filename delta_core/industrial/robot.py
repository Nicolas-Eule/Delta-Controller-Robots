# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelo de un robot industrial de n articulaciones.

Convención (tipo URDF, sin tablas DH): con todas las articulaciones en cero,
todos los marcos están alineados con la base. Cada articulación se describe con

    offset  vector desde la articulación anterior, en el marco del eslabón anterior [m]
    eje     eje de giro o de avance (x, y o z)
    tipo    "R" (giro) o "P" (avance)

y cada eslabón con masa, centro de masa e inercia en su propio marco.

Mecanismos con transmisión (paralelogramo del paletizador): los motores no
mueven una articulación cada uno, sino que  q_serie = A q_motor + b.  La
dinámica se proyecta a los motores con  M_m = Aᵀ M A,  h_m = Aᵀ h  (las barras
del paralelogramo se consideran sin masa).

Dinámica:   tau = M(q) q̈ + h(q, q̇),   h = C(q, q̇) q̇ + G(q)
    M = Σ mᵢ Jvᵢᵀ Jvᵢ + Jwᵢᵀ Iᵢ Jwᵢ + diag(J_rotor)
    h = Σ Jvᵢᵀ mᵢ (a_sesgo,ᵢ − g) + Jwᵢᵀ (Iᵢ α_sesgo,ᵢ + wᵢ × Iᵢ wᵢ)
con las aceleraciones de sesgo (q̈ = 0) de la recursión de Newton-Euler. Todo
admite lotes de poses: q de forma (n,) o (B, n).
"""
from __future__ import annotations

import dataclasses as dc

import numpy as np

G = 9.81
AXES = {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0]), "z": np.array([0, 0, 1.0])}


@dc.dataclass
class JointSpec:
    nombre: str
    tipo: str                      # "R" o "P"
    eje: str                       # "x", "y" o "z"
    offset: list                   # m
    masa: float                    # kg
    com: list                      # m, en el marco del eslabón
    inercia: list                  # kg m² respecto al centro de masa: [Ixx, Iyy, Izz, Ixy, Ixz, Iyz]


@dc.dataclass
class MotorSpec:
    """Accionamiento visto a la salida de la transmisión (N·m y rad, o N y m)."""
    nombre: str
    tipo: str
    q_min: float
    q_max: float
    v_max: float
    tau_max: float
    J_rotor: float
    b: float
    tau_c: float


def cross(a, b):
    return np.stack([a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1],
                     a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2],
                     a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]], -1)


def rot(axis, a):
    """Matrices de giro (..., 3, 3) alrededor de un eje coordenado."""
    c, s = np.cos(a), np.sin(a)
    R = np.zeros(np.shape(a) + (3, 3))
    i = "xyz".index(axis); j, k = (i + 1) % 3, (i + 2) % 3
    R[..., i, i] = 1
    R[..., j, j] = c; R[..., k, k] = c
    R[..., j, k] = -s; R[..., k, j] = s
    return R


class IndustrialRobot:
    def __init__(self, key, nombre, familia, joints, motors, tcp, A=None, b=None, tarea="xyz", home=None,
                 centro=None, descripcion="", fuente="", dt=0.002, radio=0.04, path=None, analitica="", carga_max=1.0, color=""):
        self.key, self.nombre, self.familia = key, nombre, familia
        self.joints: list[JointSpec] = joints
        self.motors: list[MotorSpec] = motors
        self.tcp = np.array(tcp, float)             # último marco -> punta de la herramienta de fábrica
        self.tarea = tarea                          # "xyz", "xyz+giro" o "6d"
        self.descripcion, self.fuente, self.dt, self.radio, self.path = descripcion, fuente, dt, radio, path
        self.analitica = analitica
        self.carga_max = carga_max
        self.color = color                          # "#rrggbb" de la carcasa; vacío = el de su familia
        self.ns, self.n = len(joints), len(motors)
        self.A = np.eye(self.ns) if A is None else np.array(A, float)
        self.b = np.zeros(self.ns) if b is None else np.array(b, float)
        if self.A.shape != (self.ns, self.n):
            raise ValueError(f"La matriz de transmisión debe ser {self.ns}×{self.n}")
        self.home = np.zeros(self.n) if home is None else np.array(home, float)
        self.centro = np.array(centro if centro is not None else [0.3, 0, 0.3], float)
        self.payload, self.payload_com = 0.0, np.zeros(3)
        self._pack()

    # ------------------------------------------------------------ datos en matrices
    def _pack(self):
        J = self.joints
        self.rev = np.array([j.tipo == "R" for j in J])
        self.off = np.array([j.offset for j in J], float)
        self.ax = np.array([AXES[j.eje] for j in J])
        self.mass = np.array([j.masa for j in J], float)
        self.com = np.array([j.com for j in J], float)
        self.I = np.array([[[i[0], i[3], i[4]], [i[3], i[1], i[5]], [i[4], i[5], i[2]]] for i in (j.inercia for j in J)], float)
        if self.payload > 0:                        # carga puntual en el TCP: se funde con el último eslabón
            m0, mp = self.mass[-1], self.payload
            c0, cp = self.com[-1].copy(), self.tcp + self.payload_com
            c = (m0 * c0 + mp * cp) / (m0 + mp)

            def steiner(m, d):
                return m * (d @ d * np.eye(3) - np.outer(d, d))
            self.I[-1] = self.I[-1] + steiner(m0, c0 - c) + steiner(mp, cp - c)
            self.mass[-1], self.com[-1] = m0 + mp, c
        M = self.motors
        for k, a in (("q_min", "q_min"), ("q_max", "q_max"), ("v_max", "v_max"), ("tau_max", "tau_max"),
                     ("J_rotor", "J_rotor"), ("bv", "b"), ("tau_c", "tau_c")):
            setattr(self, k, np.array([getattr(x, a) for x in M], float))
        self.mrev = np.array([m.tipo == "R" for m in M])
        self._tri = np.tril(np.ones((self.ns, self.ns), bool))

    def copy(self, **kw):
        """Copia; kw admite cualquier atributo (p. ej. payload=2.0)."""
        r = object.__new__(IndustrialRobot)
        r.__dict__.update(self.__dict__)
        r.joints = [dc.replace(j, offset=list(j.offset), com=list(j.com), inercia=list(j.inercia)) for j in self.joints]
        r.motors = [dc.replace(m) for m in self.motors]
        for k in ("tcp", "A", "b", "home", "centro"):
            setattr(r, k, getattr(self, k).copy())
        for k, v in kw.items():
            setattr(r, k, v)
        r._pack()
        return r

    def with_payload(self, kg):
        return self.copy(payload=float(kg))

    def perturbed(self, masa=1.10, friccion=1.30, rotor=1.10):
        """Robot «real» de la planta: masas, inercias y fricción distintas a las del modelo del controlador."""
        r = self.copy()
        for j in r.joints:
            j.masa *= masa; j.inercia = [x * masa for x in j.inercia]
        for m in r.motors:
            m.b *= friccion; m.tau_c *= friccion; m.J_rotor *= rotor
        r._pack()
        return r

    # ------------------------------------------------------------ cinemática
    def serial(self, q):
        return np.asarray(q, float) @ self.A.T + self.b

    def frames(self, q):
        """Marcos en la base: R (B, ns, 3, 3) y origen o (B, ns, 3) de cada eslabón (q de motores)."""
        qs = np.atleast_2d(self.serial(q)); B = len(qs)
        R = np.empty((B, self.ns, 3, 3)); o = np.empty((B, self.ns, 3))
        Rk, ok = np.broadcast_to(np.eye(3), (B, 3, 3)), np.zeros((B, 3))
        for i, j in enumerate(self.joints):
            d = self.off[i]
            if j.tipo == "R":
                ok = ok + Rk @ d
                Rk = Rk @ rot(j.eje, qs[:, i])
            else:
                ok = ok + (Rk @ (d + self.ax[i] * qs[:, i, None])[..., None])[..., 0]
            R[:, i], o[:, i] = Rk, ok
        return R, o

    def fk(self, q):
        """Posición del TCP y orientación. (3,), (3,3) o por lotes."""
        R, o = self.frames(q)
        p = o[:, -1] + R[:, -1] @ self.tcp
        return (p[0], R[0, -1]) if np.ndim(q) == 1 else (p, R[:, -1])

    def _jac(self, R, o, pts, last=None):
        """Jacobianos lineales y angulares de los puntos pts (B, k, 3) de los eslabones last (k,)."""
        z = (R @ self.ax[..., None])[..., 0]                               # (B, ns, 3)
        d = pts[:, :, None] - o[:, None]                                   # (B, k, ns, 3)
        zz = np.broadcast_to(z[:, None], d.shape)
        act = self._tri[last if last is not None else slice(None)][None, :, :, None]
        Jv = np.where(self.rev[None, None, :, None], cross(zz, d), zz) * act
        Jw = np.where(self.rev[None, None, :, None], zz, 0.0) * act
        return Jv, Jw                                                      # (B, k, ns, 3)

    def jacobian(self, q):
        """Jacobiano geométrico del TCP respecto a los motores (6, n) o (B, 6, n)."""
        R, o = self.frames(q)
        p = o[:, -1] + R[:, -1] @ self.tcp
        Jv, Jw = self._jac(R, o, p[:, None], [self.ns - 1])
        J = np.concatenate([Jv[:, 0], Jw[:, 0]], -1).transpose(0, 2, 1) @ self.A
        return J[0] if np.ndim(q) == 1 else J

    # ------------------------------------------------------------ dinámica
    def dynamics(self, q, qd):
        """M (n, n) y h = C q̇ + G (n,), en los motores, sin fricción. Admite lotes."""
        one = np.ndim(q) == 1
        R, o = self.frames(q); B = len(R)
        qds = np.atleast_2d(np.asarray(qd, float)) @ self.A.T
        z = (R @ self.ax[..., None])[..., 0]
        c = o + (R @ self.com[..., None])[..., 0]
        Jv, Jw = self._jac(R, o, c)
        Iw = R @ self.I @ R.transpose(0, 1, 3, 2)
        rv = self.rev[None, :, None]
        # velocidades y aceleraciones de sesgo (q̈ = 0)
        dw = np.where(rv, z * qds[..., None], 0.0)
        w = np.cumsum(dw, 1); wp = w - dw
        al = np.cumsum(cross(wp, dw), 1)
        alp = np.concatenate([np.zeros((B, 1, 3)), al[:, :-1]], 1)
        r = o.copy(); r[:, 1:] -= o[:, :-1]
        ao = np.cumsum(cross(alp, r) + cross(wp, cross(wp, r)) + np.where(rv, 0.0, 2 * cross(wp, z * qds[..., None])), 1)
        rc = c - o
        ac = ao + cross(al, rc) + cross(w, cross(w, rc))
        ac[..., 2] += G
        F = self.mass[None, :, None] * ac
        L = (Iw @ w[..., None])[..., 0]
        N = (Iw @ al[..., None])[..., 0] + cross(w, L)
        h = np.einsum("bijk,bik->bj", Jv, F) + np.einsum("bijk,bik->bj", Jw, N)
        X = Jv.transpose(0, 2, 1, 3).reshape(B, self.ns, -1)
        mX = (Jv * self.mass[None, :, None, None]).transpose(0, 2, 1, 3).reshape(B, self.ns, -1)
        W = Jw.transpose(0, 2, 1, 3).reshape(B, self.ns, -1)
        IW = (Jw @ Iw).transpose(0, 2, 1, 3).reshape(B, self.ns, -1)
        M = X @ mX.transpose(0, 2, 1) + W @ IW.transpose(0, 2, 1)
        M = self.A.T @ M @ self.A + np.diag(self.J_rotor)
        h = h @ self.A
        return (M[0], h[0]) if one else (M, h)

    def friction(self, qd):
        v0 = np.where(self.mrev, 0.02, 0.005)
        return self.bv * qd + self.tau_c * np.tanh(np.asarray(qd) / v0)

    def inverse(self, q, qd, qdd, friction=True):
        """Par (o fuerza) de los motores para un movimiento dado; admite lotes."""
        M, h = self.dynamics(q, qd)
        t = (M @ np.asarray(qdd, float)[..., None])[..., 0] + h
        return t + self.friction(qd) if friction else t

    def in_limits(self, q, margin=0.0):
        q = np.atleast_2d(q)
        return bool(np.all(q >= self.q_min + margin - 1e-9) and np.all(q <= self.q_max - margin + 1e-9))

    def skeleton(self, q):
        """Puntos (en la base) de la cadena: base, articulaciones y TCP."""
        R, o = self.frames(np.asarray(q, float))
        p = o[0, -1] + R[0, -1] @ self.tcp
        return np.vstack([np.zeros(3), o[0], p])
