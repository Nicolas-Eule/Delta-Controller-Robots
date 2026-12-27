#!/usr/bin/env python3
# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Calibracion guiada de los MX-64 del Delta (signo, offset y orden).
Detecta solo que motor se movio: no depende del LED."""
import os, shutil, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from delta_core.design import calib_arm as calc, set_keys  # noqa: E402
from delta_core.hardware.dynamixel_mx64_p1 import MX64GroupP1  # noqa: E402

CFG = os.path.join(ROOT, "config", "delta.toml")


def write_cfg(text, ids, signo, offset):
    return set_keys(text, "dynamixel", dict(ids=ids, signo=signo, offset_deg=offset))


def main():
    port = "/dev/dynamixel" if os.path.exists("/dev/dynamixel") else "/dev/ttyUSB0"
    ids = [1, 2, 3]
    g = MX64GroupP1(port, 1_000_000, ids)
    g.connect()
    for i in ids:
        g._write("torque_enable", i, 0)

    def read_all():
        for _ in range(5):
            try:
                g.read(); return [float(x) for x in g.telem["pos_deg"]]
            except RuntimeError:
                g.port.clearPort()
        raise RuntimeError("Los motores no responden. Esta el servidor u otro programa usando el puerto?")

    res = {}
    print("Torque apagado. Calibre los brazos de a uno, en cualquier orden.\n")
    while len(res) < 3:
        n = len(res) + 1
        input(f"[Brazo {n} de 3] Ponga UN brazo HORIZONTAL (nivel en 0,0) y pulse Enter...")
        h = read_all()
        input(f"[Brazo {n} de 3] Ahora baje ESE MISMO brazo unos 30 grados y pulse Enter...")
        d = read_all()
        mov = [abs(b - a) for a, b in zip(h, d)]
        k = max(range(3), key=lambda j: mov[j]); i = ids[k]
        if mov[k] < 5:
            print("  Ningun motor se movio 5 grados o mas. Repitamos.\n"); continue
        if i in res:
            print(f"  Ese brazo (ID {i}) ya estaba calibrado. Mueva otro.\n"); continue
        s, off = calc(h[k], d[k])
        res[i] = (s, off)
        print(f"  -> Ese brazo es el ID {i}. Horizontal {h[k]:.1f}, bajado {d[k]:.1f}: signo {s}, offset {off}"
              f"  (bajado = {s * (d[k] - 180) + off:.0f} grados)\n")
    r = input("Visto DESDE ARRIBA, el orden ID1 -> ID2 -> ID3 va en sentido ANTIHORARIO? (s/n): ").strip().lower()
    order = [1, 2, 3] if r.startswith("s") else [1, 3, 2]
    signo = [res[i][0] for i in order]; offset = [res[i][1] for i in order]
    g.close()
    shutil.copy(CFG, CFG + ".bak")
    with open(CFG, encoding="utf-8") as f:
        t = f.read()
    with open(CFG, "w", encoding="utf-8") as f:
        f.write(write_cfg(t, order, signo, offset))
    print(f"\nGuardado en config/delta.toml (copia en .bak):\n  ids = {order}\n  signo = {signo}\n  offset_deg = {offset}")


if __name__ == "__main__":
    main()
