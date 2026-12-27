# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Protecciones del puerto serie de los Dynamixel.

1. Bloqueo exclusivo (Linux): si otro programa ya tiene abierto el adaptador
   (p. ej. el servicio 'delta' y además un servidor lanzado a mano), el
   segundo se detiene con un mensaje claro en vez de mezclar paquetes.
2. Bandera 'is_using' del dynamixel-sdk: si pyserial lanza una excepción a
   mitad de un paquete, el SDK deja is_using = True para siempre y todas las
   órdenes siguientes fallan con «Port is in use!». Aquí la excepción se
   convierte en una lectura vacía (el SDK lo trata como tiempo agotado y
   libera la bandera solo).
"""
from __future__ import annotations

import sys

OTRO = ("El puerto {p} ya lo está usando otro programa (probablemente el servicio 'delta' "
        "o un servidor abierto en otra terminal). Use solo uno: para el servicio, "
        "'sudo systemctl status delta' / 'sudo systemctl stop delta'; para el manual, Ctrl+C en su terminal.")


def harden(port, name):
    """Llamar justo después de port.openPort()."""
    ser = getattr(port, "ser", None)
    if ser is None:
        return port
    if sys.platform.startswith("linux"):
        import fcntl
        try:
            fcntl.flock(ser.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            port.closePort()
            raise RuntimeError(OTRO.format(p=name))
    rd, wr = port.readPort, port.writePort

    def read_port(length):
        try:
            return rd(length)
        except Exception:
            port.is_using = False
            try:
                port.clearPort()
            except Exception:
                pass
            return []

    def write_port(packet):
        try:
            return wr(packet)
        except Exception:
            port.is_using = False
            return 0

    port.readPort, port.writePort = read_port, write_port
    return port


def unstick(port):
    """Libera la bandera del SDK si quedó puesta (solo con el bus en reposo)."""
    if port is not None and getattr(port, "is_using", False):
        port.is_using = False
        try:
            port.clearPort()
        except Exception:
            pass
        return True
    return False
