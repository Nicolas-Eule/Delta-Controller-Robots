#!/usr/bin/env python3
# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Herramienta de puesta en marcha de los Dynamixel MX-64 (desde la Pi o Windows).

De fábrica todos los MX-64 salen con ID 1 y 57600 baudios, así que en una
cadena daisy-chain chocan. Con esta herramienta se ven y se configuran sin
Dynamixel Wizard (salvo la actualización de firmware a MX 2.0, que sí exige
Dynamixel Wizard 2.0 en Windows).

  python rpi/dxl_herramienta.py escanear                                  # busca motores (todos los baudios y protocolos)
  python rpi/dxl_herramienta.py --baud 57600 cambiar-id --id 1 --nuevo 2    # ¡conecte UN solo motor!
  python rpi/dxl_herramienta.py --baud 57600 cambiar-baud --id 2 --nuevo-baud 1000000
  python rpi/dxl_herramienta.py info --id 1                               # tabla de control relevante
  python rpi/dxl_herramienta.py led --id 3                                # parpadea para identificar el brazo
  python rpi/dxl_herramienta.py reiniciar --id 2                          # borra un error de hardware
  python rpi/dxl_herramienta.py monitor                                   # telemetría en vivo (Ctrl+C para salir)

Opciones comunes (van ANTES del comando): --port /dev/dynamixel (o COM3), --baud 1000000.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delta_core.hardware.dynamixel_mx64 import ADDR, BAUD_CODES, describe_hw_error  # noqa: E402
from delta_core.hardware.dynamixel_mx64_p1 import ADDR1  # noqa: E402

BAUD_CODES1 = {9600: 207, 57600: 34, 115200: 16, 1_000_000: 1, 2_000_000: 0}   # MX firmware 1.0

BAUDS_SCAN = [1_000_000, 57_600, 115_200, 2_000_000, 3_000_000, 9_600]
MODELS = {12: "AX-12A", 18: "AX-18A", 311: "MX-64 (2.0)", 310: "MX-64 (1.0)", 29: "MX-28 (1.0)", 30: "MX-28 (2.0)", 320: "MX-106 (1.0)",
          321: "MX-106 (2.0)", 1020: "XM430-W350", 1030: "XM430-W210", 1060: "XL430-W250"}


def default_port():
    if os.name == "nt":
        return "COM3"
    return "/dev/dynamixel" if os.path.exists("/dev/dynamixel") else "/dev/ttyUSB0"


def open_port(name, baud):
    from dynamixel_sdk import PortHandler
    p = PortHandler(name)
    if not p.openPort():
        sys.exit(f"No se pudo abrir {name}. ¿Está conectado el adaptador? ¿El usuario está en el grupo dialout?")
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from delta_core.hardware.portguard import harden
    try:
        harden(p, name)
    except RuntimeError as e:
        sys.exit(str(e))
    if not p.setBaudRate(baud):
        sys.exit(f"El adaptador no acepta {baud} baudios")
    return p


def pkt(proto=2.0):
    from dynamixel_sdk import PacketHandler
    return PacketHandler(proto)


def detect_protocol(port, i, forced=0):
    """2.0 o 1.0 según a cuál responde el motor (o el valor forzado con --protocolo)."""
    if forced:
        return float(forced)
    for proto in (2.0, 1.0):
        _, res, _ = pkt(proto).ping(port, i)
        if res == 0:
            return proto
    sys.exit(f"El ID {i} no responde a {port.getBaudRate()} baudios en ningún protocolo. Ejecute 'escanear'.")


def table_for(proto):
    return ADDR if proto >= 2 else ADDR1


def check(ph, res, err, what):
    if res != 0:
        sys.exit(f"{what}: {ph.getTxRxResult(res)}")
    if err & 0x7F:                      # aviso (p. ej. sobretemperatura): la operación sí se hizo
        print(f"Aviso en {what}: {ph.getRxPacketError(err)}")


def cmd_escanear(a):
    found = []
    for baud in BAUDS_SCAN:
        port = open_port(a.port, baud)
        ph2 = pkt(2.0)
        lst, res = ph2.broadcastPing(port)
        if res == 0 and lst:
            for i, (model, fw) in sorted(lst.items()):
                found.append((baud, 2.0, i, model, fw))
        ph1 = pkt(1.0)
        for i in range(0, 32):                      # protocolo 1.0: ping uno a uno (IDs 0-31)
            model, res, _ = ph1.ping(port, i)
            if res == 0:
                found.append((baud, 1.0, i, model, None))
        port.closePort()
        print(f"  {baud:>9} baudios: {sum(1 for f in found if f[0] == baud)} motor(es)")
    if not found:
        print("\nNo respondió ningún motor. Revise: fuente de 12 V encendida, cable daisy-chain, "
              "selector del adaptador en TTL (MX-64T, conector de 3 pines) o RS-485 (MX-64R, 4 pines).")
        return
    print("\n  Baudios   Prot.  ID  Modelo")
    for baud, proto, i, model, fw in found:
        print(f"  {baud:>9}  {proto:.1f}  {i:>3}  {MODELS.get(model, model)}" + (f"  fw {fw}" if fw is not None else ""))
    if any(f[1] == 1.0 for f in found):
        print("\nHay motores con Protocolo 1.0 (firmware original). El programa funciona con ellos: en "
              "config/delta.toml deje  protocolo = 1.0  en la sección [dynamixel].")
    keys = [(f[0], f[1], f[2]) for f in found]
    if len(set(f[0] for f in found)) > 1:
        print("\nHay motores a baudios distintos: llévelos todos a 1000000 con 'cambiar-baud'.")
    if len(keys) != len(set(keys)):
        print("\nHay IDs repetidos: conecte los motores de a uno y use 'cambiar-id'.")


def cmd_info(a):
    port = open_port(a.port, a.baud)
    proto = detect_protocol(port, a.id, a.protocolo); ph = pkt(proto); T = table_for(proto)
    model, res, err = ph.ping(port, a.id); check(ph, res, err, f"Ping al ID {a.id}")
    print(f"ID {a.id}: {MODELS.get(model, model)}  (Protocolo {proto:.1f})")
    names = (("firmware", "baud_rate", "protocol_type", "operating_mode", "temperature_limit", "max_voltage",
              "min_voltage", "current_limit", "shutdown", "torque_enable", "hardware_error", "present_position",
              "present_velocity", "present_current", "present_voltage", "present_temperature") if proto >= 2 else
             ("firmware", "baud_rate", "temperature_limit", "max_voltage", "min_voltage", "max_torque", "shutdown",
              "torque_enable", "torque_limit", "torque_mode", "present_position", "present_speed", "present_load",
              "current", "present_voltage", "present_temperature"))
    for name in names:
        addr, size = T[name]
        fn = {1: ph.read1ByteTxRx, 2: ph.read2ByteTxRx, 4: ph.read4ByteTxRx}[size]
        val, res, err = fn(port, a.id, addr)
        extra = ""
        if name == "hardware_error" and val:
            extra = f"  ({describe_hw_error(val)})"
        if name == "current" and proto < 2:
            extra = f"  ({(val - 2048) * 4.5:.0f} mA)"
        if err & 0x7F and name == "present_temperature":
            extra += f"  (error de hardware: {describe_hw_error(err & 0x25)})"
        if name in ("present_voltage", "max_voltage", "min_voltage"):
            extra = f"  ({val * 0.1:.1f} V)"
        if name == "present_position":
            extra = f"  ({val * 360 / 4096:.1f}°)"
        print(f"  {name:<20} [{addr:>3}] = {val}{extra}")
    port.closePort()


def _write(port, ph, i, name, val):
    addr, size = table_for(ph.getProtocolVersion())[name]
    fn = {1: ph.write1ByteTxRx, 2: ph.write2ByteTxRx, 4: ph.write4ByteTxRx}[size]
    res, err = fn(port, i, addr, val)
    check(ph, res, err, f"Escribiendo {name} en ID {i}")


def cmd_cambiar_id(a):
    port = open_port(a.port, a.baud)
    proto = detect_protocol(port, a.id, a.protocolo); ph = pkt(proto)
    if proto >= 2:
        lst, _ = ph.broadcastPing(port)
        if lst and len(lst) > 1:
            sys.exit(f"Hay {len(lst)} motores conectados ({sorted(lst)}). Conecte SOLO el motor que va a cambiar.")
    _, res, _ = ph.ping(port, a.nuevo)
    if res == 0:
        sys.exit(f"Ya hay un motor con el ID {a.nuevo} en el bus.")
    _write(port, ph, a.id, "torque_enable", 0)
    _write(port, ph, a.id, "id", a.nuevo)
    time.sleep(0.1)
    _, res, _ = ph.ping(port, a.nuevo)
    print(f"ID {a.id} → {a.nuevo}: {'OK' if res == 0 else 'no responde con el nuevo ID'}")
    port.closePort()


def cmd_cambiar_baud(a):
    port = open_port(a.port, a.baud)
    proto = detect_protocol(port, a.id, a.protocolo); ph = pkt(proto)
    codes = BAUD_CODES if proto >= 2 else BAUD_CODES1
    if a.nuevo_baud not in codes:
        sys.exit(f"Con el Protocolo {proto:.1f} use uno de {sorted(codes)}")
    _write(port, ph, a.id, "torque_enable", 0)
    _write(port, ph, a.id, "baud_rate", codes[a.nuevo_baud])
    port.closePort(); time.sleep(0.2)
    port = open_port(a.port, a.nuevo_baud)
    _, res, _ = ph.ping(port, a.id)
    print(f"ID {a.id} ahora a {a.nuevo_baud} baudios: {'OK' if res == 0 else 'no responde'}")
    port.closePort()


def cmd_led(a):
    port = open_port(a.port, a.baud); ph = pkt(detect_protocol(port, a.id, a.protocolo))
    for k in range(10):
        _write(port, ph, a.id, "led", k % 2); time.sleep(0.25)
    _write(port, ph, a.id, "led", 0)
    port.closePort()


def cmd_reiniciar(a):
    port = open_port(a.port, a.baud)
    proto = detect_protocol(port, a.id, a.protocolo); ph = pkt(proto)
    if proto >= 2:
        res, err = ph.reboot(port, a.id); check(ph, res, err, f"Reinicio del ID {a.id}")
    else:                                   # firmware 1.0: sin Reboot; se restablece el límite de par
        _write(port, ph, a.id, "torque_enable", 0)
        mt, res, _ = ph.read2ByteTxRx(port, a.id, ADDR1["max_torque"][0])
        _write(port, ph, a.id, "torque_limit", mt if res == 0 and mt else 1023)
    print(f"ID {a.id} reiniciado (torque apagado)")
    port.closePort()


def cmd_monitor(a):
    from delta_core.hardware.dynamixel_mx64 import MX64Group
    from delta_core.hardware.dynamixel_mx64_p1 import MX64GroupP1
    port = open_port(a.port, a.baud); proto = detect_protocol(port, a.ids[0], a.protocolo); port.closePort()
    g = (MX64Group if proto >= 2 else MX64GroupP1)(a.port, a.baud, a.ids)
    g.connect()
    print("Torque apagado: mueva los brazos a mano para ver la lectura. Ctrl+C para salir.\n")
    try:
        k = 0
        while True:
            g.read()
            if k % 10 == 0:
                g.read_hw_errors()
            t = g.telem
            line = "  ".join(f"ID{i}: {t['pos_deg'][j]:6.1f}° {t['vel_rpm'][j]:5.1f}rpm {t['current_a'][j]:5.2f}A "
                             f"{t['voltage_v'][j]:4.1f}V {t['temp_c'][j]:3.0f}°C"
                             + (f" ERR({describe_hw_error(t['hw_error'][j])})" if t['hw_error'][j] else "")
                             for j, i in enumerate(a.ids))
            print("\r" + line, end="", flush=True)
            k += 1; time.sleep(0.1)
    except KeyboardInterrupt:
        print()
    finally:
        g.port.closePort()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=default_port())
    ap.add_argument("--baud", type=int, default=1_000_000)
    ap.add_argument("--protocolo", type=float, default=0, help="1 o 2 (por defecto: se detecta solo)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("escanear")
    for name in ("info", "led", "reiniciar"):
        p = sp.add_parser(name); p.add_argument("--id", type=int, required=True)
    p = sp.add_parser("cambiar-id"); p.add_argument("--id", type=int, required=True); p.add_argument("--nuevo", type=int, required=True)
    p = sp.add_parser("cambiar-baud"); p.add_argument("--id", type=int, required=True)
    p.add_argument("--nuevo-baud", type=int, default=1_000_000)
    p = sp.add_parser("monitor"); p.add_argument("--ids", type=int, nargs="+", default=[1, 2, 3])
    a = ap.parse_args()
    {"escanear": cmd_escanear, "info": cmd_info, "cambiar-id": cmd_cambiar_id, "cambiar-baud": cmd_cambiar_baud,
     "led": cmd_led, "reiniciar": cmd_reiniciar, "monitor": cmd_monitor}[a.cmd](a)


if __name__ == "__main__":
    main()
