# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Comunicación MQTT (broker de Node-RED / Mosquitto) entre la aplicación de
Windows, la Raspberry Pi 5 y el resto de la celda.

Tópicos (prefijo configurable, por defecto 'celda/delta'):
  <prefijo>/cmd/run      app/celda -> Pi   {"rutina": {...}, "solver": "...", "controlador": "...",
                                            "carga": kg, "carga_conocida": bool, "tolerancia_mm": ..}
  <prefijo>/cmd/stop     paro inmediato
  <prefijo>/cmd/home     ir a la posición de reposo
  <prefijo>/cmd/move     {"p": [x, y, z]} en metros
  <prefijo>/cmd/enable   {"on": true|false}
  <prefijo>/state        Pi -> todos  {"q": [...], "p": [...], "tau": [...], "ocupado": bool, "t": ...}
  <prefijo>/result       Pi -> todos  {"metricas": {...}, "descriptores": {...}, "solver", "controlador", ...}
  <prefijo>/recommendation  app -> celda  recomendación vigente (para el SCADA)
  <prefijo>/log          mensajes de texto
  <prefijo>/telemetria   Pi -> todos  un registro por motor: q_deg, w_rpm, corriente_a, par_nm, carga_pct,
                                      pwm_pct, tension_v, temp_c, error_hw (20 Hz)
  <prefijo>/alarma       Pi -> todos  {"nivel": "aviso"|"paro", "motivo": ..., "motor": id}
  <prefijo>/ejecucion    Pi -> todos  registro completo de la última rutina (100 Hz) para el análisis de esfuerzos
  <prefijo>/status       Pi -> todos  {"online": true|false} (retenido; false lo publica el broker si la Pi se cae)
  <prefijo>/cmd/reboot   -> Pi        {"id": 2}  reinicia un motor para borrar su error de hardware
  <prefijo>/app/rutina   Node-RED -> app  orden de rutina (ver delta_core/orders.py)
  <prefijo>/app/estado   app -> Node-RED  aceptada / rechazada / terminada / fallida
"""
from __future__ import annotations

import json
import threading

import numpy as np


def _default(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def dumps(obj):
    return json.dumps(obj, default=_default)


class MqttLink:
    def __init__(self, host="localhost", port=1883, prefix="celda/delta", client_id=None, on_message=None):
        import paho.mqtt.client as mqtt
        self.prefix = prefix.rstrip("/")
        self.on_message_cb = on_message
        try:
            self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id or "")
        except AttributeError:  # paho < 2
            self.c = mqtt.Client(client_id=client_id or "")
        self.c.on_message = self._on_msg
        self.status_topic = None
        self.c.on_connect = self._on_connect
        self.host, self.port = host, port
        self.subs = []
        self.connected = threading.Event()

    def topic(self, sub):
        return f"{self.prefix}/{sub}"

    def _on_connect(self, *a, **k):
        for t in self.subs:
            self.c.subscribe(t)
        if self.status_topic:
            self.c.publish(self.status_topic, dumps({"online": True}), qos=1, retain=True)
        self.connected.set()

    def _on_msg(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode() or "{}")
        except Exception:
            payload = {"raw": msg.payload.decode(errors="replace")}
        sub = msg.topic[len(self.prefix) + 1:] if msg.topic.startswith(self.prefix) else msg.topic
        if self.on_message_cb:
            self.on_message_cb(sub, payload)

    def subscribe(self, sub):
        t = self.topic(sub)
        self.subs.append(t)
        if self.connected.is_set():
            self.c.subscribe(t)

    def set_presence(self, sub="status"):
        """Publica {"online": true} retenido al conectar y deja al broker la
        última voluntad {"online": false} por si el equipo se cae o pierde la red."""
        self.status_topic = self.topic(sub)
        self.c.will_set(self.status_topic, dumps({"online": False}), qos=1, retain=True)

    def connect(self, timeout=5.0):
        self.c.connect(self.host, self.port, keepalive=30)
        self.c.loop_start()
        if not self.connected.wait(timeout):
            raise ConnectionError(f"No hay broker MQTT en {self.host}:{self.port}")

    def publish(self, sub, obj, retain=False):
        self.c.publish(self.topic(sub), dumps(obj), qos=0, retain=retain)

    def close(self):
        try:
            if self.status_topic:
                self.c.publish(self.status_topic, dumps({"online": False}), qos=1, retain=True).wait_for_publish(1.0)
            self.c.loop_stop(); self.c.disconnect()
        except Exception:
            pass
