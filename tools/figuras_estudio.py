# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Figuras y métricas por eje del estudio completo (después de tools/estudio.py).

    python tools/figuras_estudio.py [robot ...]
"""
import csv
import json
import os
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from delta_core.industrial import library, routines as RT

RES, LOG, IMG = os.path.join(R, "docs", "resultados"), os.path.join(R, "salida", "estudio"), os.path.join(R, "docs", "img")
INK, MUTED, GRID = "#1f2328", "#69707d", "#e3e6eb"
COL = {"pid": "#d9363e", "ff": "#257de0", "ctc": "#1baf7a", "smc": "#6a4fe0", "mpc": "#eda100"}
LEY = {"pid": "PID", "ff": "Prealimentación", "ctc": "Par calculado", "smc": "Modos deslizantes", "mpc": "MPC"}
NOM = {"delta": "Delta", "antropomorfico_6r": "Antropomórfico 6R", "scara": "SCARA", "paletizador": "Paletizador", "cartesiano": "Cartesiano", "cilindrico": "Cilíndrico", "polar": "Polar"}
RUTN = {k: v[0].replace(" con oscilación", "").replace(" en malla", "").replace(" en barrido", "") for k, v in RT.FIELDS.items() if k != "puntos"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True, "figure.facecolor": "white", "savefig.facecolor": "white", "legend.frameon": False})


class Robot:
    def __init__(self, key):
        self.key = key
        if key == "delta":
            from delta_core.model import DeltaModel
            m = DeltaModel.load(); self.n, self.rev, self.tau = 3, np.ones(3, bool), np.full(3, m.tau_lim); self.nombres = [f"Motor {i}" for i in (1, 2, 3)]; self.rb = None
        else:
            self.rb = library.load(os.path.join(library.FACTORY, key + ".toml")); self.n, self.rev, self.tau = self.rb.n, np.array(self.rb.mrev), np.array(self.rb.tau_max); self.nombres = [m.nombre for m in self.rb.motors]

    def u(self, i):
        return (180 / np.pi, "°") if self.rev[i] else (1e3, "mm")


def leer(robot, rut):
    return np.load(os.path.join(LOG, f"{robot}__{rut}.npz"))


def rutinas(robot):
    return [r for r in RUTN if os.path.exists(os.path.join(LOG, f"{robot}__{r}.npz"))]


def ejes(r, rut):
    """Métricas de servomecanismo por eje: error, retraso equivalente, uso de par e inversiones."""
    d = leer(r.key, rut); t = d["t"]; dt = t[1] - t[0]; qr = d["q_ref"]; v = np.gradient(qr, dt, axis=0); b = str(d["mejor"]); out = []
    parte = None
    if r.rb is None:
        from delta_core.dynamics import DeltaDynamics
        from delta_core.model import DeltaModel
        m = DeltaModel.load(); dyn = DeltaDynamics(m); a = np.gradient(v, dt, axis=0); T = [dyn.terms(x, y) for x, y in zip(qr, v)]; z = np.zeros(3); g = np.array([dyn.inverse(x, z, z) for x in qr]); own = np.array([np.diag(k[0]) * x for k, x in zip(T, a)])
        parte = {"inercia propia": own, "acople": np.array([k[0] @ x for k, x in zip(T, a)]) - own, "Coriolis": np.array([k[1] for k in T]) - g, "gravedad": g, "fricción": np.array([dyn.friction(x) for x in v])}
    if r.rb is not None:
        rb = r.rb.with_payload(r.rb.carga_max / 3); a = np.gradient(v, dt, axis=0); M, h = rb.dynamics(qr, v); _, g = rb.dynamics(qr, 0 * v); dg = np.einsum("bii->bi", M); I = (M @ a[..., None])[..., 0]
        parte = {"inercia propia": dg * a, "acople": I - dg * a, "Coriolis": h - g, "gravedad": g, "fricción": rb.friction(v)}
    for i in range(r.n):
        k, u = r.u(i); f = dict(robot=r.key, rutina=rut, eje=i + 1, unidad=u, recorrido=float(np.ptp(qr[:, i]) * k), vel_max=float(np.abs(v[:, i]).max() * k), ley=b)
        for l in ("pid", b):
            if f"{l}_q" not in d:
                continue
            e = d[f"{l}_q"][:, i] - qr[:, i]; w = float(np.sum(v[:, i] ** 2)); lag = -float(np.sum(e * v[:, i])) / w if w > 1e-9 else 0.0; res = e + lag * v[:, i]; s = "pid" if l == "pid" else "rec"
            f[f"error_{s}"] = float(np.abs(e).max() * k); f[f"retraso_ms_{s}"] = lag * 1e3; f[f"error_por_retraso_pct_{s}"] = 100 * (1 - float(np.sum(res ** 2) / max(np.sum(e ** 2), 1e-18)))
        tau = d[f"{b}_tau"][:, i] / r.tau[i]; f["par_pico_pct"] = 100 * float(np.abs(tau).max()); f["par_rms_pct"] = 100 * float(np.sqrt(np.mean(tau ** 2)))
        s = np.sign(np.where(np.abs(v[:, i]) > 0.02 * max(np.abs(v[:, i]).max(), 1e-9), v[:, i], 0)); s = s[s != 0]; f["inversiones"] = int(np.sum(s[1:] != s[:-1])) if len(s) else 0
        f["domina"] = ""; f["domina_pct"] = ""
        if parte:
            rm = {c: float(np.sqrt(np.mean(x[:, i] ** 2))) for c, x in parte.items()}; c = max(rm, key=rm.get); f["domina"], f["domina_pct"] = c, 100 * rm[c] / max(sum(rm.values()), 1e-12)
        out.append(f)
    return out


def figura(r, rut):
    """Una fila por eje: movimiento, error y par. Abajo, el error de la herramienta con las cinco leyes."""
    d = leer(r.key, rut); t = d["t"]; b = str(d["mejor"]); n = r.n; k = max(1, len(t) // 700)
    f = plt.figure(figsize=(11.5, 1.5 * n + 3.1)); gs = f.add_gridspec(n + 1, 3, height_ratios=[1] * n + [1.45], hspace=0.42, wspace=0.24, left=0.07, right=0.985, top=1 - 1.0 / (1.5 * n + 3.1), bottom=0.5 / (1.5 * n + 3.1))
    H = f.get_figheight(); f.text(0.07, 1 - 0.2 / H, f"{NOM[r.key]} · {RUTN[rut]}", size=13, weight="bold", va="center"); f.text(0.07, 1 - 0.42 / H, f"Control recomendado: {LEY[b]}", size=10, color=MUTED, va="center")
    for i in range(n):
        s, u = r.u(i); a = f.add_subplot(gs[i, 0]); c = f.add_subplot(gs[i, 1]); g = f.add_subplot(gs[i, 2])
        a.plot(t[::k], d[f"{b}_q"][::k, i] * s, color=COL[b], lw=2.2, label="real"); a.plot(t[::k], d["q_ref"][::k, i] * s, color=INK, lw=1, ls=(0, (4, 3)), label="deseada"); a.set_ylabel(f"q{i + 1} [{u}]")
        if "pid_q" in d:
            c.plot(t[::k], (d["pid_q"][::k, i] - d["q_ref"][::k, i]) * s, color=COL["pid"], lw=1.2, label="PID")
        c.plot(t[::k], (d[f"{b}_q"][::k, i] - d["q_ref"][::k, i]) * s, color=COL[b], lw=1.8, label=LEY[b]); c.set_ylabel(f"[{u}]")
        g.plot(t[::k], 100 * d[f"{b}_tau"][::k, i] / r.tau[i], color=COL[b], lw=1.6, label="aplicado"); g.plot(t[::k], 100 * d["tau_req"][::k, i] / r.tau[i], color=INK, lw=1, ls=(0, (4, 3)), label="calculado con el modelo"); g.set_ylabel("[%]")
        for x in (a, c, g):
            x.margins(x=0); x.tick_params(labelbottom=False, length=0)
        # Un eje quieto no debe parecer que oscila por la escala automática.
        lo, hi = a.get_ylim(); m = 2.0 if u == "°" else 5.0
        if hi - lo < m:
            a.set_ylim((lo + hi) / 2 - m / 2, (lo + hi) / 2 + m / 2)
        lo, hi = c.get_ylim(); m = 0.02 if u == "°" else 0.05
        if hi - lo < m:
            c.set_ylim((lo + hi) / 2 - m / 2, (lo + hi) / 2 + m / 2)
        lo, hi = g.get_ylim()
        if hi - lo < 4:
            g.set_ylim((lo + hi) / 2 - 2, (lo + hi) / 2 + 2)
        if i == 0:
            for x, tt in ((a, f"Movimiento · {r.nombres[0]}" if i == 0 else ""), (c, "Error del eje"), (g, "Par del eje, % del máximo")):
                x.set_title(tt, loc="left", size=10, weight="bold", pad=17); x.legend(loc="lower left", bbox_to_anchor=(-0.01, 0.97), ncols=2, fontsize=8, handlelength=1.6, borderaxespad=0, columnspacing=1)
        if i:
            a.set_title(r.nombres[i], loc="left", size=8, color=MUTED, pad=3)
    x = f.add_subplot(gs[n, :])
    for l in ("pid", "mpc", "ctc", "ff", "smc"):
        if f"{l}_err_mm" in d:
            x.plot(t[::k], np.maximum(d[f"{l}_err_mm"][::k], 1e-3), color=COL[l], lw=2.4 if l == b else 1.2, label=LEY[l], zorder=5 if l == b else 2)
    x.set_yscale("log"); x.set_ylim(1e-2, None); x.margins(x=0); x.set_xlabel("tiempo [s]"); x.set_ylabel("[mm]"); x.set_title("Error de la herramienta con cada ley (escala logarítmica)", loc="left", size=10, weight="bold", pad=17); x.legend(loc="lower left", bbox_to_anchor=(-0.003, 0.98), ncols=5, fontsize=8, handlelength=1.6, borderaxespad=0)
    p = os.path.join(IMG, "estudio", f"{r.key}_{rut}.png"); os.makedirs(os.path.dirname(p), exist_ok=True); f.savefig(p, dpi=100); plt.close(f)


def tabla():
    return list(csv.DictReader(open(os.path.join(RES, "estudio.csv"), encoding="utf-8")))


def por_ley(T):
    """(robot, rutina) → {ley: fila}, con la cinemática recomendada."""
    out = {}
    for f in T:
        out.setdefault((f["robot"], f["rutina"]), {}).setdefault(f["ley"], f)
    return out


def mapa(P):
    """Mejor control y su error máximo para cada robot y rutina."""
    f, a = plt.subplots(figsize=(11.5, 4.6)); L = list(RUTN)
    for i, rb in enumerate(NOM):
        for j, ru in enumerate(L):
            q = P.get((rb, ru))
            if not q:
                a.add_patch(plt.Rectangle((j + 0.03, i + 0.05), 0.94, 0.9, fc="#f1f3f6", ec="none")); a.text(j + 0.5, i + 0.5, "no se estudió", ha="center", va="center", size=8, color=MUTED); continue
            l, b = next(iter(q.items())); a.add_patch(plt.Rectangle((j + 0.03, i + 0.05), 0.94, 0.9, fc=COL[l], ec="none", alpha=0.2)); a.add_patch(plt.Rectangle((j + 0.03, i + 0.05), 0.045, 0.9, fc=COL[l], ec="none"))
            a.text(j + 0.53, i + 0.36, LEY[l], ha="center", va="center", size=7.2, weight="bold"); a.text(j + 0.53, i + 0.68, f"{float(b['max_mm']):.2f} mm".replace(".", ",") + ("" if b["cumple"] == "True" else " *"), ha="center", va="center", size=8.6)
    a.set_xlim(0, len(L)); a.set_ylim(len(NOM), 0); a.set_xticks(np.arange(len(L)) + 0.5, [RUTN[x] for x in L]); a.set_yticks(np.arange(len(NOM)) + 0.5, list(NOM.values())); a.xaxis.tick_top(); a.tick_params(length=0, labelcolor=INK); a.grid(False)
    for s in a.spines.values():
        s.set_visible(False)
    f.text(0.985, 0.02, "* Ninguna opción cumple la tolerancia a esa velocidad (Delta 3 mm, los demás 1 mm)", ha="right", size=8.5, color=MUTED); f.tight_layout(rect=(0, 0.04, 1, 1)); f.savefig(os.path.join(IMG, "mapa_metodos.png"), dpi=130); plt.close(f)


def relativo(P):
    """Error máximo de cada ley dividido por el de la recomendada (mediana y rango entre rutinas)."""
    f, ax = plt.subplots(1, 7, figsize=(11.5, 3.0), sharey=True); O = ["ff", "ctc", "smc", "mpc", "pid"]
    for a, rb in zip(ax, NOM):
        for y, l in enumerate(O):
            v = [float(q[l]["max_mm"]) / float(next(iter(q.values()))["max_mm"]) for (r, _), q in P.items() if r == rb and l in q]
            a.plot([min(v), max(v)], [y, y], color=COL[l], lw=3, alpha=0.35, solid_capstyle="round"); a.plot(np.median(v), y, "o", color=COL[l], ms=8, mec="white", mew=1.5); a.text(max(v) * 1.18, y, f"{np.median(v):.1f}".replace(".", ","), va="center", size=8.5)
        a.axvline(1, color=INK, lw=1, ls=(0, (4, 3))); a.set_xscale("log"); a.set_xlim(0.55, 60); a.set_xticks([1, 10], ["1×", "10×"]); a.minorticks_off(); a.set_title(NOM[rb].replace("Antropomórfico ", "Antropom. "), size=9.5, weight="bold"); a.set_yticks(range(5), [LEY[x] for x in O]); a.tick_params(length=0, labelcolor=INK); a.set_ylim(4.6, -0.6); a.grid(axis="y", visible=False)
    f.supxlabel("Error máximo respecto a la ley recomendada (punto: mediana de las rutinas; barra: rango)", size=9, color=MUTED); f.tight_layout(); f.savefig(os.path.join(IMG, "error_relativo.png"), dpi=130); plt.close(f)


def composicion(D):
    """De qué está hecho el par de cada robot (media de sus rutinas)."""
    C = [("inercia", "Inercia propia", "#257de0"), ("acople", "Acople entre ejes", "#6a4fe0"), ("coriolis", "Coriolis y centrífuga", "#eda100"), ("gravedad", "Gravedad", "#1baf7a"), ("friccion", "Fricción", "#8b94a3")]
    f, a = plt.subplots(figsize=(11.5, 3.4))
    for i, rb in enumerate(NOM):
        x = 0
        for k, n, c in C:
            v = 100 * float(np.mean([(q.get(k) or 0) for q in D[rb].values()])); a.barh(i, v, left=x, color=c, height=0.66, ec="white", lw=1.5, label=n if i == 0 else None)
            if v > 6:
                a.text(x + v / 2, i, f"{v:.0f}", ha="center", va="center", size=8.5, color="white" if k != "coriolis" else INK, weight="bold")
            x += v
    a.set_yticks(range(len(NOM)), list(NOM.values())); a.invert_yaxis(); a.set_xlim(0, 100); a.set_xlabel("% del par (suma de valores RMS)"); a.tick_params(length=0, labelcolor=INK); a.grid(axis="y", visible=False); a.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncols=5, fontsize=8.5, handlelength=1.1)
    f.tight_layout(); f.savefig(os.path.join(IMG, "composicion_par.png"), dpi=130); plt.close(f)


def fiabilidad():
    T = list(csv.DictReader(open(os.path.join(RES, "cinematica.csv"), encoding="utf-8"))); rb = [k for k in NOM if any(f["robot"] == k for f in T)]
    f, ax = plt.subplots(1, 2, figsize=(11.5, 2.9), sharey=True); C = {("analitica", "lejana"): ("Analítica", "#257de0", "o"), ("numerica", "cercana"): ("Numérica, semilla cercana", "#1baf7a", "s"), ("numerica", "lejana"): ("Numérica, semilla lejana", "#d9363e", "D")}
    for a, k, t in ((ax[0], "exito_pct", "Encuentra solución [%]"), (ax[1], "tiempo_us", "Tiempo de cálculo [µs], escala logarítmica")):
        for (s, m), (n, c, mk) in C.items():
            v = [float(next(x for x in T if x["robot"] == r and x["cinematica"] == s and x["semilla"] == m)[k]) for r in rb]; a.plot(v, np.arange(len(rb)) + {"o": -0.2, "s": 0, "D": 0.2}[mk], mk, color=c, ms=7.5, label=n, mec="white", mew=1)
        a.set_yticks(range(len(rb)), [NOM[r] for r in rb]); a.set_title(t, loc="left", size=10, weight="bold"); a.tick_params(length=0, labelcolor=INK)
    ax[0].invert_yaxis(); ax[0].set_xlim(0, 104); ax[1].set_xscale("log"); h, l = ax[0].get_legend_handles_labels(); f.legend(h, l, loc="lower center", ncols=3, fontsize=8.5); f.tight_layout(rect=(0, 0.08, 1, 1)); f.savefig(os.path.join(IMG, "fiabilidad_cinematica.png"), dpi=130); plt.close(f)


if __name__ == "__main__":
    rs = sys.argv[1:] or list(NOM); T = tabla(); P = por_ley(T); D = json.load(open(os.path.join(RES, "estudio_descriptores.json"), encoding="utf-8")); mapa(P); relativo(P); composicion(D); fiabilidad(); E = []
    for k in rs:
        r = Robot(k)
        for ru in rutinas(k):
            E += ejes(r, ru); figura(r, ru)
        print(k, flush=True)
    if len(rs) == len(NOM):
        with open(os.path.join(RES, "estudio_ejes.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, list(E[0])); w.writeheader(); w.writerows([{k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in e.items()} for e in E])
