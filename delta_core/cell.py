# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Celda flexible de arquitectura abierta: cada robot es un agente que analiza la orden y recomienda su propio método.

Una orden es un JSON sin nada específico de marca:

    {"id": "42", "rutina": "circulo", "parametros": {"radio": 40, "T": 2.5}, "carga": 0.2, "tolerancia_mm": 2, "ejecutar": false}

Las longitudes van en mm y los tiempos en s, como en la app. Lo que no se indique toma el valor por defecto del robot.
Cada agente responde con una OFERTA: si puede hacerlo, con qué cinemática y ley, qué error y energía espera y por qué.
`elegir` compara las ofertas (protocolo de contratación, «contract net»): la celda asigna el trabajo sin programar a mano.

Todo se evalúa en el gemelo de cada robot (simulación). Este módulo no mueve motores: la orden aceptada se ejecuta con el
controlador de cada equipo. El Delta real se maneja con la app y rpi/delta_server.py.

Por red:      python -m delta_core.cell --robot scara --broker 192.168.1.10
              escucha  celda/<robot>/orden  y  celda/todos/orden ; publica  celda/<robot>/oferta
Sin red:      python -m delta_core.cell --demo
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np

from .industrial import control as C
from .industrial import library, recommend as RC, routines as RT, simulate as S
from .industrial.kinematics import SOLVERS, IKError

DELTA = "delta"
ROBOTS = [DELTA] + library.ORDEN


class AgenteIndustrial:
    def __init__(self, robot):
        self.rb = library.load(robot) if isinstance(robot, str) else robot
        self.id, self.nombre = self.rb.key, self.rb.nombre

    def rutina(self, o):
        kind = o["rutina"]
        if kind not in RT.FIELDS or kind == "puntos" and not o.get("puntos"):
            raise ValueError(f"No conozco la rutina «{kind}». Opciones: {', '.join(RT.FIELDS)}")
        esc = {f: (1e-3 if u in RT.SCALED else 1.0) for f, _l, u, *_ in RT.FIELDS[kind][1]}
        dado = {k: float(v) * esc.get(k, 1.0) for k, v in (o.get("parametros") or {}).items() if k in esc}
        raros = set(o.get("parametros") or {}) - set(esc) - {"centro"}
        if raros:
            raise ValueError(f"Parámetros que la rutina no usa: {', '.join(sorted(raros))}")
        c = (o.get("parametros") or {}).get("centro")
        kw = dict(centro=np.array(c, float) / 1e3) if c is not None else {}
        if o.get("puntos"):
            kw["puntos"] = [dict(x=p["x"] / 1e3, y=p["y"] / 1e3, z=p["z"] / 1e3, t=p.get("t", 0)) for p in o["puntos"]]
        return RT.build(self.rb, kind, **dict(RT.defaults(self.rb, kind), **dado), velocidad=float(o.get("velocidad", 100)) / 100, **kw)

    def analizar(self, o):
        kg = float(o.get("carga", 0.0)); tol = float(o.get("tolerancia_mm", 1.0))
        if kg > self.rb.carga_max:
            raise ValueError(f"La carga ({kg:g} kg) supera la de diseño ({self.rb.carga_max:g} kg)")
        t = self.rutina(o); r = RC.recommend(self.rb, t, kg, bool(o.get("carga_conocida", True)), tol)
        b = r["mejor"]; pay = self.rb.with_payload(kg); req = S.requirements(pay, r["plan"]); uso = float(max(req["par"].max(), req["vel"].max()))
        return dict(viable=bool(b["cumple"] and uso <= 1), cinematica=b["cinematica"], control=b["ley"], cinematica_nombre=SOLVERS[b["cinematica"]][0],
                    control_nombre=C.LAWS[b["ley"]].name, error_max_mm=b["max_mm"], error_rms_mm=b["rms_mm"], energia_J=b["energia_J"], computo_us=b["computo_us"],
                    duracion_s=t.duration, uso_par_vel=uso, k_max=S.max_speed(pay, r["plan"])[0], razones=r["razones"],
                    ranking=[dict(cinematica=f["cinematica"], control=f["ley"], error_max_mm=f["max_mm"]) for f in r["ranking"][:5]])


class AgenteDelta:
    """El Delta evalúa sus 25 combinaciones en el gemelo del MX-64 (la app usa además el metamodelo entrenado)."""
    id, nombre = DELTA, "Robot Delta"
    CAMPOS = {"pick_place": ("ancho", "alto", "T", "ciclos"), "circulo": ("radio", "T", "vueltas"), "helice": ("radio", "altura", "T", "vueltas"),
              "ocho": ("ancho", "T"), "cuadrado": ("lado", "T")}

    def __init__(self, model=None):
        from .model import DeltaModel
        self.m = model or DeltaModel.load()

    def rutina(self, o):
        from . import trajectory as T
        kind = o["rutina"]
        if kind not in self.CAMPOS:
            raise ValueError(f"El Delta no hace la rutina «{kind}»")
        P = {}
        for k, v in (o.get("parametros") or {}).items():
            if k == "centro":
                P["center"] = [x / 1e3 for x in v]
            elif k in self.CAMPOS[kind]:
                P[k] = float(v) if k == "T" else (int(v) if k in ("ciclos", "vueltas") else float(v) / 1e3)
        t = T.build(kind, dt=self.m.dt, **P)
        return T.retime(t, float(o.get("velocidad", 100)) / 100) if o.get("velocidad", 100) != 100 else t

    def analizar(self, o):
        from . import benchmark, control, descriptors, feasibility
        from . import kinematics as K
        from .kinematics.geometry import is_valid_pose
        from .kinematics.analytic import ik_closed
        from .recommender import rank_measured
        t = self.rutina(o); tol = float(o.get("tolerancia_mm", 2.0)); kg = float(o.get("carga", 0.0))
        for p in t.p[::5]:
            q = ik_closed(self.m, p)
            if q is None or not np.all(np.isfinite(q)) or not is_valid_pose(self.m, p, q):
                raise IKError(f"El punto {np.round(p * 1e3)} mm está fuera del espacio de trabajo del Delta")
        r = benchmark.run_all(self.m, t, kg, kg if o.get("carga_conocida", True) else 0.0)
        rk = rank_measured(r, dict(tolerancia_mm=tol)); b = rk[0]; e = b.pred; pid = r["controllers"]["pid"]["max_mm"]
        k = feasibility.speed_limit(self.m, t, kg)["k_max"]
        return dict(viable=bool(e["error_max_mm"] <= tol and k >= 1), cinematica=b.solver, control=b.controller, cinematica_nombre=K.REGISTRY[b.solver].name,
                    control_nombre=control.CONTROLLERS[b.controller].name, error_max_mm=e["error_max_mm"], error_rms_mm=e["error_mm"], energia_J=None, computo_us=e["computo_us"],
                    duracion_s=float(t.duration), uso_par_vel=1 / k, k_max=k,
                    razones=[f"El error máximo es {pid / max(e['error_max_mm'], 1e-9):.1f} veces menor que con PID ({e['error_max_mm']:.2f} frente a {pid:.2f} mm)."] if b.controller != "pid" else ["El PID tuvo el mejor balance."],
                    ranking=[dict(cinematica=c.solver, control=c.controller, error_max_mm=c.pred["error_max_mm"]) for c in rk[:5]])


def agente(key):
    return AgenteDelta() if key == DELTA else AgenteIndustrial(key)


def ofertar(ag, orden):
    """Respuesta del robot a una orden; nunca lanza excepción: un «no puedo» también es una respuesta."""
    t0 = time.perf_counter(); r = dict(id=orden.get("id"), robot=ag.id, nombre=ag.nombre, rutina=orden.get("rutina"), origen="simulación")
    try:
        r.update(ag.analizar(orden))
        if not r["viable"]:
            r["motivo"] = "fuera de tolerancia" if r["uso_par_vel"] <= 1 else "supera el par o la velocidad de los motores"
    except (ValueError, KeyError, RuntimeError) as e:
        r.update(viable=False, motivo=str(e))
    r["analisis_s"] = time.perf_counter() - t0
    return r


def elegir(ofertas, criterio="tiempo"):
    """Mejor oferta viable. criterio: 'tiempo' (menor ciclo posible con sus motores), 'precision' o 'energia'."""
    v = [o for o in ofertas if o.get("viable")]
    key = dict(tiempo=lambda o: o["duracion_s"] / max(o["k_max"], 1e-9), precision=lambda o: o["error_max_mm"],
               energia=lambda o: o["energia_J"] if o["energia_J"] is not None else float("inf"))[criterio]
    return min(v, key=key) if v else None


def servir(robot, broker, port=1883, prefijo="celda", una_vez=False):
    """Agente en la red: responde órdenes por MQTT hasta Ctrl+C."""
    import queue

    from .comms import MqttLink
    ag, Q = agente(robot), queue.Queue()
    link = MqttLink(broker, port, prefijo, on_message=lambda sub, m: Q.put(m))
    link.subscribe(f"{ag.id}/orden"); link.subscribe("todos/orden"); link.set_presence(f"{ag.id}/estado"); link.connect()
    print(f"{ag.nombre} escucha en {prefijo}/{ag.id}/orden", flush=True)
    try:
        while True:
            try:
                o = Q.get(timeout=0.5)
            except queue.Empty:
                continue
            of = ofertar(ag, o if isinstance(o, dict) else {}); link.publish(f"{ag.id}/oferta", of)
            print(resumen(of), flush=True)
            if una_vez:
                time.sleep(0.3); return
    except KeyboardInterrupt:
        pass
    finally:
        link.close()


def resumen(o):
    if o["viable"]:
        return f"{o['nombre']:32s} sí  {o['cinematica_nombre']} + {o['control_nombre']}: error máx. {o['error_max_mm']:.2f} mm, ciclo mínimo {o['duracion_s'] / o['k_max']:.2f} s"
    return f"{o['nombre']:32s} no  {o.get('motivo')}"


def main():
    ap = argparse.ArgumentParser(description="Agente de un robot de la celda flexible")
    ap.add_argument("--robot", choices=ROBOTS); ap.add_argument("--broker", default="localhost"); ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--demo", action="store_true", help="todos los robots responden la misma orden, sin red")
    ap.add_argument("--orden", default='{"id": "demo", "rutina": "circulo", "parametros": {"radio": 40, "T": 2.5}, "carga": 0.1, "tolerancia_mm": 2}')
    ap.add_argument("--guardar", metavar="ARCHIVO", help="escribe la orden, las ofertas y las asignaciones en un JSON")
    a = ap.parse_args()
    if a.robot and not a.demo:
        servir(a.robot, a.broker, a.port); return
    o = json.loads(a.orden); print("Orden:", json.dumps(o, ensure_ascii=False)); of = []
    for k in ([a.robot] if a.robot else ROBOTS):
        of.append(ofertar(agente(k), o)); print(resumen(of[-1]), flush=True)
    asig = {}
    for c in ("tiempo", "precision"):
        b = elegir(of, c); asig[c] = b["robot"] if b else None; print(f"Asignación por {c}: {b['nombre'] if b else 'ningún robot'}")

    if a.guardar:
        with open(a.guardar, "w", encoding="utf-8") as f:
            json.dump(dict(orden=o, ofertas=of, asignacion=asig), f, ensure_ascii=False, indent=1, default=float)


if __name__ == "__main__":
    main()
