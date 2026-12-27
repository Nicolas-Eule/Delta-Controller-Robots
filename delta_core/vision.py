# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Visión de máquina para Delta Controller Robots: detección por color, calibración cámara-robot
(homografía de la mesa) y comportamientos que convierten lo detectado en rutinas.

Cadena:  píxel (u, v) --H--> (x, y) en mm en el marco del robot, z = mesa + altura del objeto
         --comportamiento--> puntos XYZ del TCP --> rutina (editor de código) --> IK y control.
Requiere OpenCV (pip install opencv-python) para la cámara y la detección.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

try:
    import cv2
except ImportError:          # la app funciona sin visión
    cv2 = None

from .paths import USER_DIR

CALIB_FILE = os.path.join(USER_DIR, "vision_calibracion.json")

# rangos HSV de OpenCV (H 0-179)
COLORS = {
    "rojo": [((0, 90, 70), (8, 255, 255)), ((170, 90, 70), (179, 255, 255))],
    "naranja": [((9, 110, 90), (20, 255, 255))],
    "amarillo": [((21, 90, 90), (34, 255, 255))],
    "verde": [((35, 70, 50), (85, 255, 255))],
    "azul": [((90, 90, 50), (130, 255, 255))],
    "morado": [((131, 60, 50), (169, 255, 255))],
}
BGR = {"rojo": (40, 40, 220), "naranja": (30, 140, 245), "amarillo": (40, 220, 235), "verde": (60, 170, 60),
       "azul": (200, 110, 30), "morado": (170, 60, 140)}


def need_cv():
    if cv2 is None:
        raise RuntimeError("La visión necesita OpenCV: pip install opencv-python")


# ===================================================================== detección
def detect(img, colors=None, min_area=120, max_area=None):
    """Objetos de color sobre fondo poco saturado. Devuelve [{u, v, area, angulo, w, h, color, contorno}]."""
    need_cv()
    hsv = cv2.cvtColor(cv2.GaussianBlur(img, (5, 5), 0), cv2.COLOR_BGR2HSV)
    max_area = max_area or img.shape[0] * img.shape[1] * 0.25
    k = np.ones((5, 5), np.uint8)
    out = []
    for name in colors or list(COLORS):
        mask = np.zeros(hsv.shape[:2], np.uint8)
        for lo, hi in COLORS[name]:
            mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
        mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            a = cv2.contourArea(c)
            if not min_area <= a <= max_area:
                continue
            (u, v), (w, h), ang = cv2.minAreaRect(c)
            out.append(dict(u=float(u), v=float(v), area=float(a), angulo=float(ang), w=float(w), h=float(h),
                            color=name, contorno=c))
    return sorted(out, key=lambda d: (d["v"], d["u"]))


def draw(img, objs, xy=None):
    """Imagen con los contornos, el centro y (si hay calibración) las coordenadas del robot."""
    need_cv()
    out = img.copy()
    for i, o in enumerate(objs):
        cv2.drawContours(out, [o["contorno"]], -1, (255, 255, 255), 2)
        cv2.drawMarker(out, (int(o["u"]), int(o["v"])), (0, 0, 0), cv2.MARKER_CROSS, 14, 2)
        txt = f"{i + 1}" + (f" ({xy[i][0]:.0f}, {xy[i][1]:.0f})" if xy is not None else "")
        cv2.putText(out, txt, (int(o["u"]) + 8, int(o["v"]) - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4)
        cv2.putText(out, txt, (int(o["u"]) + 8, int(o["v"]) - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    return out


# ===================================================================== calibración
def fit_homography(px, mm):
    """DLT normalizado: H tal que [x y 1]^T ~ H [u v 1]^T. px, mm: N x 2 (N >= 4)."""
    px, mm = np.asarray(px, float), np.asarray(mm, float)
    if len(px) < 4:
        raise ValueError("Se necesitan al menos 4 puntos")

    def norm(P):
        c = P.mean(0); s = math.sqrt(2) / max(np.mean(np.linalg.norm(P - c, axis=1)), 1e-9)
        return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1]])
    T1, T2 = norm(px), norm(mm)
    a = (T1 @ np.c_[px, np.ones(len(px))].T).T; b = (T2 @ np.c_[mm, np.ones(len(mm))].T).T
    A = []
    for (u, v, _), (x, y, _) in zip(a, b):
        A.append([-u, -v, -1, 0, 0, 0, x * u, x * v, x]); A.append([0, 0, 0, -u, -v, -1, y * u, y * v, y])
    _, sv, Vt = np.linalg.svd(np.array(A))
    if sv[-2] < 1e-9:
        raise ValueError("Puntos degenerados (¿tres o más en línea?)")
    H = np.linalg.inv(T2) @ Vt[-1].reshape(3, 3) @ T1
    return H / H[2, 2]


def apply_h(H, uv):
    uv = np.atleast_2d(np.asarray(uv, float))
    p = (H @ np.c_[uv, np.ones(len(uv))].T).T
    return p[:, :2] / p[:, 2:3]


class Calibration:
    def __init__(self, pairs=None, z_mesa=-380.0, H=None):
        self.pairs = pairs or []            # [(u, v, x_mm, y_mm)]
        self.z_mesa = z_mesa                # z del TCP tocando la mesa [mm]
        self.H = None if H is None else np.asarray(H, float)

    @property
    def ok(self):
        return self.H is not None

    def fit(self):
        P = np.array(self.pairs, float)
        self.H = fit_homography(P[:, :2], P[:, 2:4])
        return self.error()

    def error(self):
        if not self.pairs or self.H is None:
            return None
        P = np.array(self.pairs, float)
        return float(np.sqrt(np.mean(np.sum((apply_h(self.H, P[:, :2]) - P[:, 2:4]) ** 2, 1))))

    def to_robot(self, uv):
        if self.H is None:
            raise RuntimeError("Falta la calibración cámara-robot")
        return apply_h(self.H, uv)

    def save(self, path=CALIB_FILE):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(pares=self.pairs, z_mesa=self.z_mesa, H=None if self.H is None else self.H.tolist()), f, indent=2)

    @classmethod
    def load(cls, path=CALIB_FILE):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            return cls([tuple(p) for p in d.get("pares", [])], d.get("z_mesa", -380.0), d.get("H"))
        except (OSError, ValueError):
            return cls()


# ===================================================================== cámara simulada
class SimCamera:
    """Mesa vista desde arriba con objetos de colores. Su homografía es conocida (calibración exacta)."""
    W, H = 640, 480

    def __init__(self, area=(-110, 110, -80, 80), seed=1):
        self.area = area
        x0, x1, y0, y1 = area
        # píxel -> mm, con algo de perspectiva para que se parezca a una cámara real
        src = np.array([[40, 30], [600, 40], [610, 450], [30, 440]], float)
        dst = np.array([[x0, y1], [x1, y1], [x1, y0], [x0, y0]], float)
        self.Hpx2mm = fit_homography(src, dst)
        self.Hmm2px = np.linalg.inv(self.Hpx2mm)
        self.new_scene(seed)

    def new_scene(self, seed=None, n=None):
        rng = np.random.default_rng(seed)
        n = n or int(rng.integers(3, 7))
        names = list(BGR)
        objs, tries = [], 0
        x0, x1, y0, y1 = self.area
        while len(objs) < n and tries < 500:
            tries += 1
            p = np.array([rng.uniform(x0 + 15, x1 - 15), rng.uniform(y0 + 15, y1 - 15)])
            if all(np.linalg.norm(p - o["xy"]) > 30 for o in objs):
                objs.append(dict(xy=p, color=names[int(rng.integers(0, 4))] if n else "rojo",
                                 forma=("circulo", "cuadrado")[int(rng.integers(0, 2))], r=float(rng.uniform(8, 13))))
        self.objs = objs

    def capture(self):
        need_cv()
        img = np.full((self.H, self.W, 3), (205, 208, 210), np.uint8)
        noise = np.random.default_rng().normal(0, 3, img.shape)
        img = np.clip(img + noise, 0, 255).astype(np.uint8)
        x0, x1, y0, y1 = self.area
        corners = apply_h(self.Hmm2px, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]).astype(np.int32)
        cv2.polylines(img, [corners], True, (150, 150, 150), 1)
        for o in self.objs:
            c = apply_h(self.Hmm2px, o["xy"])[0]
            rpx = o["r"] * np.linalg.norm(apply_h(self.Hmm2px, o["xy"] + [1, 0]) - c)
            if o["forma"] == "circulo":
                cv2.circle(img, tuple(int(round(x)) for x in c), int(rpx), BGR[o["color"]], -1, cv2.LINE_AA)
            else:
                box = cv2.boxPoints(((float(c[0]), float(c[1])), (2 * rpx, 2 * rpx), 25.0)).astype(np.int32)
                cv2.fillPoly(img, [box], BGR[o["color"]], cv2.LINE_AA)
        return img

    def calibration(self, z_mesa=-380.0):
        x0, x1, y0, y1 = self.area
        mm = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [0, 0]]
        px = apply_h(self.Hmm2px, mm)
        return Calibration([(float(u), float(v), float(x), float(y)) for (u, v), (x, y) in zip(px, mm)], z_mesa, self.Hpx2mm)


class Camera:
    def __init__(self, index=0):
        need_cv()
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
        if not self.cap.isOpened():
            raise RuntimeError(f"No se pudo abrir la cámara {index}")

    def capture(self):
        ok, img = self.cap.read()
        if not ok:
            raise RuntimeError("La cámara no entregó imagen")
        return img

    def close(self):
        self.cap.release()


# ===================================================================== comportamientos
BEHAVIORS = {
    "recoger": "Recoger lo que ve (pick & place a una zona)",
    "clasificar": "Clasificar por color (una zona por color)",
    "inspeccionar": "Inspeccionar (visitar cada objeto y detenerse encima)",
}


def order_nearest(xy, start=(0.0, 0.0)):
    """Orden del vecino más cercano desde 'start' (acorta el recorrido)."""
    left, cur, out = list(range(len(xy))), np.asarray(start, float), []
    while left:
        j = min(left, key=lambda k: np.linalg.norm(np.asarray(xy[k]) - cur))
        out.append(j); left.remove(j); cur = np.asarray(xy[j])
    return out


def behavior_code(kind, objects, p):
    """Código Python para el editor de rutinas. objects: [(x_mm, y_mm, color)], p: parámetros (mm, s)."""
    objs = ",\n    ".join(f"({x:.1f}, {y:.1f}, '{c}')" for x, y, c in objects)
    head = f'''# ----------------------------------------------------------------------------
#  Rutina generada por el comportamiento de visión «{BEHAVIORS[kind]}»
#  Coordenadas del TCP en mm (marco del robot), tiempos en s. Puede editarla.
# ----------------------------------------------------------------------------
OBJETOS = [
    {objs}
]                                   # (x, y, color) detectados por la cámara
Z_AGARRE = {p['z_agarre']:.1f}       # z del TCP al tomar el objeto (mesa + altura del objeto)
Z_SEGURO = {p['z_seguro']:.1f}       # z para desplazarse sin chocar
T_VIAJE = {p['t_viaje']:.2f}         # tiempo de cada traslado
T_BAJAR = {p['t_bajar']:.2f}         # tiempo de bajar / subir
PAUSA = {p['pausa']:.2f}             # tiempo para agarrar / soltar (ventosa o pinza)
INICIO = ({p['inicio'][0]:.1f}, {p['inicio'][1]:.1f})
'''
    if kind == "recoger":
        return head + f'''DESCARGA = ({p['descarga'][0]:.1f}, {p['descarga'][1]:.1f})
Z_DESCARGA = {p['z_descarga']:.1f}


def rutina():
    pts = [(INICIO[0], INICIO[1], Z_SEGURO)]
    for x, y, color in OBJETOS:
        pts += [(x, y, Z_SEGURO, T_VIAJE), (x, y, Z_AGARRE, T_BAJAR, PAUSA), (x, y, Z_SEGURO, T_BAJAR),
                (DESCARGA[0], DESCARGA[1], Z_SEGURO, T_VIAJE), (DESCARGA[0], DESCARGA[1], Z_DESCARGA, T_BAJAR, PAUSA),
                (DESCARGA[0], DESCARGA[1], Z_SEGURO, T_BAJAR)]
    return pts
'''
    if kind == "clasificar":
        zonas = ",\n    ".join(f"'{c}': ({x:.1f}, {y:.1f})" for c, (x, y) in p["zonas"].items())
        return head + f'''ZONAS = {{
    {zonas}
}}                                   # zona de descarga de cada color (x, y)
Z_DESCARGA = {p['z_descarga']:.1f}


def rutina():
    pts = [(INICIO[0], INICIO[1], Z_SEGURO)]
    for x, y, color in OBJETOS:
        if color not in ZONAS:
            continue                    # color sin zona: se deja en la mesa
        dx, dy = ZONAS[color]
        pts += [(x, y, Z_SEGURO, T_VIAJE), (x, y, Z_AGARRE, T_BAJAR, PAUSA), (x, y, Z_SEGURO, T_BAJAR),
                (dx, dy, Z_SEGURO, T_VIAJE), (dx, dy, Z_DESCARGA, T_BAJAR, PAUSA), (dx, dy, Z_SEGURO, T_BAJAR)]
    return pts
'''
    return head + f'''Z_INSPECCION = {p['z_inspeccion']:.1f}   # altura a la que se detiene sobre cada objeto
PAUSA_INSPECCION = {p['pausa_inspeccion']:.2f}


def rutina():
    pts = [(INICIO[0], INICIO[1], Z_SEGURO)]
    for x, y, color in OBJETOS:
        pts += [(x, y, Z_SEGURO, T_VIAJE), (x, y, Z_INSPECCION, T_BAJAR, PAUSA_INSPECCION), (x, y, Z_SEGURO, T_BAJAR)]
    pts.append((INICIO[0], INICIO[1], Z_SEGURO, T_VIAJE))
    return pts
'''
