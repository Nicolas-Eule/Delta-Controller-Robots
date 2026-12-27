# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Dibuja las figuras del README a partir de docs/resultados/*.csv (requiere matplotlib)."""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES, IMG = os.path.join(ROOT, "docs", "resultados"), os.path.join(ROOT, "docs", "img")
INK, MUTED, GRID, BLUE, ORANGE = "#191919", "#666666", "#e4e4e4", "#257de0", "#f47230"
LEY = {"pid": "PID", "ff": "Prealimentación", "ctc": "Par calculado", "smc": "Modos deslizantes", "mpc": "MPC"}
ROB = {"antropomorfico_6r": "Antropomórfico 6R", "scara": "SCARA", "paletizador": "Paletizador", "cartesiano": "Cartesiano", "cilindrico": "Cilíndrico", "polar": "Polar"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
                     "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "figure.facecolor": "white"})


def rows(n):
    with open(os.path.join(RES, n + ".csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def es(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def bars(ax, names, series, colors, labels, dec=1):
    """Barras horizontales agrupadas con el valor al final."""
    n = len(series); h = 0.72 / n; top = max(max(s) for s in series)
    for j, (s, c, l) in enumerate(zip(series, colors, labels)):
        y = [i + (j - (n - 1) / 2) * h for i in range(len(names))]
        ax.barh(y, s, h * 0.88, color=c, label=l)
        for yy, v in zip(y, s):
            ax.text(v + top * 0.012, yy, es(v, dec), va="center", fontsize=8.5, color=INK)
    ax.set_yticks(range(len(names)), names); ax.invert_yaxis(); ax.tick_params(length=0)
    ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); ax.set_xlim(0, top * 1.12)


def leyenda(ax):
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -0.42 / ax.figure.get_size_inches()[1] * 1.35), ncol=2, fontsize=9)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:g}".replace(".", ","))


def save(fig, name):
    os.makedirs(IMG, exist_ok=True); fig.savefig(os.path.join(IMG, name), dpi=150, bbox_inches="tight"); plt.close(fig)


def main():
    d = [r for r in rows("delta_leyes") if r["rutina"] == "circulo"]
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    bars(ax, [LEY[r["ley"]] for r in d], [[float(r["max_mm"]) for r in d], [float(r["contorno_mm"]) for r in d]], [BLUE, ORANGE],
         ["Error de seguimiento (cuenta el retraso)", "Error de contorno (solo la forma)"])
    ax.set_xlabel("Error máximo del TCP [mm]"); leyenda(ax)
    ax.set_title("Robot Delta, círculo de 50 mm en 2 s (simulación)", loc="left", fontsize=11, color=INK); save(fig, "delta_seguimiento_contorno.png")

    d = rows("delta_vias"); ks = ["ctc", "smc", "mpc"]; g = {(r["ley"], r["via"]): float(r["vibracion_Nm"]) for r in d}
    fig, ax = plt.subplots(figsize=(7.6, 2.7))
    bars(ax, [LEY[k] for k in ks], [[g[k, "par"] for k in ks], [g[k, "posicion"] for k in ks]], [BLUE, ORANGE], ["Par directo por corriente", "Cascada por el lazo de posición"], 2)
    ax.set_xlabel("Vibración: par RMS por encima de 15 Hz [N·m]"); leyenda(ax)
    ax.set_title("Delta, pick & place de 0,8 s (simulación)", loc="left", fontsize=11, color=INK); save(fig, "delta_vibracion.png")

    d = [r for r in rows("industriales_leyes") if r["rutina"] == "pick_place"]; g = {(r["robot"], r["ley"]): float(r["max_mm"]) for r in d}
    fig, ax = plt.subplots(figsize=(7.6, 4.3))
    bars(ax, list(ROB.values()), [[g[k, "pid"] for k in ROB], [g[k, "ctc"] for k in ROB]], [BLUE, ORANGE], ["PID descentralizado", "Par calculado"])
    ax.set_xlabel("Error máximo del TCP [mm]"); leyenda(ax)
    ax.set_title("Pick & place con un tercio de la carga (simulación)", loc="left", fontsize=11, color=INK); save(fig, "industriales_error.png")


if __name__ == "__main__":
    main()
