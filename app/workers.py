# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Tareas en segundo plano (no bloquean la interfaz)."""
from __future__ import annotations

import threading
import traceback

from PySide6 import QtCore


class Worker(QtCore.QThread):
    progress = QtCore.Signal(float, str)
    state = QtCore.Signal(dict)
    done = QtCore.Signal(object)
    failed = QtCore.Signal(str)
    log = QtCore.Signal(str)

    def __init__(self, fn, *args, **kw):
        super().__init__()
        self.fn, self.args, self.kw = fn, args, kw
        self.stop_event = threading.Event()

    def run(self):
        try:
            res = self.fn(self, *self.args, **self.kw)
            self.done.emit(res)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{e}")
            self.log.emit(traceback.format_exc())


class MqttBridge(QtCore.QObject):
    """Pasa los mensajes MQTT (hilo de paho) a señales de Qt."""
    message = QtCore.Signal(str, dict)

    def __call__(self, sub, payload):
        self.message.emit(sub, payload)
