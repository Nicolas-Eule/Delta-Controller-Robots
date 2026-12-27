# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Análisis de esfuerzos de los actuadores a partir del registro del lazo.

Entrada: el diccionario de RobotInterface.stop_recording() (una fila por
ciclo de control): t, q, qd, tau, current_a, pwm_pct, voltage_v, temp_c.

Por motor calcula:
 - par RMS, pico y par equivalente cúbico T_eq = (mean|T|^3)^(1/3), que es la
   medida habitual para estimar la vida de un reductor bajo carga variable;
 - fracción del tiempo por encima del 50 % y del 80 % del par de bloqueo;
 - corriente RMS y pico, pérdidas en el cobre (I^2 R) y energía eléctrica;
 - potencia mecánica pico y media, trabajo positivo y negativo;
 - velocidad pico frente a la velocidad en vacío;
 - temperatura inicial, máxima, aumento y margen al límite de apagado;
 - tensión mínima (caídas de la fuente) y PWM pico (margen de tensión).
"""
from __future__ import annotations

import csv
import math

import numpy as np

R_BOBINA = 1.3          # ohm, ESTIMADO: identificar con el motor real


def summarize(m, rec, temp_limit_c=80.0, ids=(1, 2, 3)):
    if rec is None or len(rec["t"]) < 2:
        return None
    t = rec["t"]; dt = np.gradient(t); T = float(t[-1] - t[0])
    tau, qd, i = rec["tau"], rec["qd"], rec["current_a"]
    out = []
    for k, mid in enumerate(ids):
        tk, wk, ik = tau[:, k], qd[:, k], i[:, k]
        pm = tk * wk
        temp = rec["temp_c"][:, k]
        out.append(dict(
            id=int(mid),
            par_rms_nm=float(np.sqrt(np.mean(tk ** 2))),
            par_pico_nm=float(np.max(np.abs(tk))),
            par_eq_cubico_nm=float(np.mean(np.abs(tk) ** 3) ** (1 / 3)),
            par_pico_pct_bloqueo=float(100 * np.max(np.abs(tk)) / m.tau_stall),
            t_sobre_50pct=float(np.sum(dt[np.abs(tk) > 0.5 * m.tau_stall]) / max(T, 1e-9)),
            t_sobre_80pct=float(np.sum(dt[np.abs(tk) > 0.8 * m.tau_stall]) / max(T, 1e-9)),
            corriente_rms_a=float(np.sqrt(np.mean(ik ** 2))),
            corriente_pico_a=float(np.max(np.abs(ik))),
            perdidas_cobre_w=float(np.mean(ik ** 2) * R_BOBINA),
            energia_cobre_j=float(np.sum(ik ** 2 * dt) * R_BOBINA),
            potencia_mec_pico_w=float(np.max(np.abs(pm))),
            potencia_mec_media_w=float(np.mean(np.abs(pm))),
            trabajo_pos_j=float(np.sum(np.clip(pm, 0, None) * dt)),
            trabajo_neg_j=float(np.sum(np.clip(pm, None, 0) * dt)),
            vel_pico_rpm=float(np.max(np.abs(wk)) * 60 / (2 * math.pi)),
            vel_pico_pct_vacio=float(100 * np.max(np.abs(wk)) / m.w_noload),
            temp_inicial_c=float(temp[0]), temp_max_c=float(np.max(temp)),
            temp_aumento_c=float(np.max(temp) - temp[0]),
            margen_termico_c=float(temp_limit_c - np.max(temp)),
            tension_min_v=float(np.min(rec["voltage_v"][:, k])),
            pwm_pico_pct=float(np.max(np.abs(rec["pwm_pct"][:, k]))),
        ))
    worst = max(out, key=lambda d: d["par_pico_pct_bloqueo"])
    hot = max(out, key=lambda d: d["temp_max_c"])
    alerts = []
    if worst["par_pico_pct_bloqueo"] > 80:
        alerts.append(f"Motor {worst['id']}: par pico al {worst['par_pico_pct_bloqueo']:.0f} % del de bloqueo")
    if hot["margen_termico_c"] < 15:
        alerts.append(f"Motor {hot['id']}: {hot['temp_max_c']:.0f} °C, a {hot['margen_termico_c']:.0f} °C del apagado")
    if min(d["tension_min_v"] for d in out) < 10.5:
        alerts.append("Caída de tensión por debajo de 10,5 V: revise la fuente de 12 V y el cableado")
    if max(d["pwm_pico_pct"] for d in out) > 95:
        alerts.append("PWM cerca del 100 %: el motor se quedó sin margen de tensión (rutina demasiado rápida)")
    return dict(duracion_s=T, muestras=int(len(t)), frecuencia_hz=float((len(t) - 1) / max(T, 1e-9)),
                motores=out, alertas=alerts)


def decimate(rec, every=2):
    """Registro reducido para enviarlo por MQTT (listas JSON)."""
    if rec is None:
        return None
    return {k: np.round(v[::every], 5).tolist() for k, v in rec.items()}


def write_csv(path, rec, ids=(1, 2, 3)):
    cols = ["t"] + [f"{name}_{i}" for name in ("q_deg", "w_rpm", "par_nm", "i_a", "pwm_pct", "v", "temp_c") for i in ids]
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for k in range(len(rec["t"])):
            row = [f"{rec['t'][k]:.5f}"]
            for arr, sc in (("q", 180 / math.pi), ("qd", 60 / (2 * math.pi)), ("tau", 1), ("current_a", 1),
                            ("pwm_pct", 1), ("voltage_v", 1), ("temp_c", 1)):
                row += [f"{x * sc:.4f}" for x in rec[arr][k]]
            w.writerow(row)
