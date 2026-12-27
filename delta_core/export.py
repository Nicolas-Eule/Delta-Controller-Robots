# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Exportación del análisis de una rutina: CSV por secciones e informe técnico LaTeX.

El informe .tex sigue la plantilla corporativa de Delta Controller Robots (portada, control
de versiones, índices, marca de agua y encabezado con logos) y necesita en la
misma carpeta los archivos Delta_Marca_Agua.pdf y Delta_Icono.pdf
(assets/latex/); la app los copia junto al .tex. Compilar con pdfLaTeX.
"""
from __future__ import annotations

import os
import shutil
import time

import numpy as np

from . import control, descriptors
from . import kinematics as K

LATEX_ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "latex")
LATEX_FILES = ("Delta_Marca_Agua.pdf", "Delta_Icono.pdf")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
STRESS_COLS = [("par_rms_nm", "Par RMS", "N·m"), ("par_pico_nm", "Par pico", "N·m"),
               ("par_pico_pct_bloqueo", "Par pico / bloqueo", "%"), ("corriente_rms_a", "Corriente RMS", "A"),
               ("corriente_pico_a", "Corriente pico", "A"), ("potencia_mec_pico_w", "Potencia mecánica pico", "W"),
               ("energia_cobre_j", "Energía en el cobre", "J"), ("vel_pico_rpm", "Velocidad pico", "rpm"),
               ("temp_max_c", "Temperatura máxima", "°C"), ("margen_termico_c", "Margen térmico", "°C"),
               ("tension_min_v", "Tensión mínima", "V")]
MET_LABELS = {"rms_mm": ("Error RMS del TCP", "mm"), "max_mm": ("Error máximo del TCP", "mm"),
              "final_mm": ("Error final", "mm"), "energia": ("Energía (∫i² dt)", "A²·s"),
              "jerk": ("Jerk medido (RMS)", "m/s³"), "saturacion": ("Fracción en saturación de par", "–"),
              "t_ctrl_us": ("Cómputo del controlador", "µs"), "t_fk_us": ("Cómputo de FK", "µs"),
              "t_ik_us": ("Cómputo de IK", "µs")}


# ===================================================================== datos comunes
def _name_solver(k):
    return K.REGISTRY[k].name if k in K.REGISTRY else str(k)


def _name_ctrl(k):
    return control.CONTROLLERS[k].name if k in control.CONTROLLERS else str(k)


def _measured(traj, meas):
    if not meas:
        return None
    t, p = meas
    p = np.asarray(p)
    return np.column_stack([np.interp(traj.t, t, p[:, k]) for k in range(3)])


def sections(ctx):
    """Secciones [(título, cabecera, filas)] comunes al CSV y al informe."""
    traj, desc, rec, met, esf, m = (ctx.get(k) for k in ("traj", "desc", "rec", "met", "esf", "model"))
    info = ctx.get("info", {})
    out = [("INFORMACIÓN GENERAL", ["Campo", "Valor", "Unidad"],
            [["Fecha", time.strftime("%Y-%m-%d %H:%M:%S"), ""]] + [[k, v, u] for k, v, u in info.get("filas", [])])]
    if m is not None:
        out.append(("MODELO DEL ROBOT", ["Parámetro", "Valor", "Unidad"], [
            ["R (centro base → eje del motor)", m.R * 1e3, "mm"], ["r (centro plataforma → rótula)", m.r * 1e3, "mm"],
            ["L1 (eslabón superior)", m.L1 * 1e3, "mm"], ["L2 (eslabón inferior)", m.L2 * 1e3, "mm"],
            ["Centro plataforma → brida", m.h_brida * 1e3, "mm"],
            ["Ángulo articular mínimo", np.degrees(m.q_min), "°"], ["Ángulo articular máximo", np.degrees(m.q_max), "°"],
            ["z mínimo de la plataforma", m.z_min * 1e3, "mm"], ["z máximo de la plataforma", m.z_max * 1e3, "mm"],
            ["Par de bloqueo del motor", m.tau_stall, "N·m"], ["Par límite por software", m.tau_lim, "N·m"],
            ["Periodo del lazo de control", m.dt * 1e3, "ms"]]))
    if traj is not None:
        dist = float(np.sum(np.linalg.norm(np.diff(traj.p, axis=0), axis=1)) * 1e3)
        lo, hi = traj.p.min(0) * 1e3, traj.p.max(0) * 1e3
        rows = [["Nombre", traj.name, ""], ["Duración", traj.duration, "s"], ["Muestras", len(traj.t), ""],
                ["Recorrido del TCP", dist, "mm"]]
        rows += [[f"Rango en {a} (mín.)", lo[i] + 0.0, "mm"] for i, a in enumerate("xyz")]
        rows += [[f"Rango en {a} (máx.)", hi[i] + 0.0, "mm"] for i, a in enumerate("xyz")]
        for k, v in (traj.params or {}).items():
            if k in ("puntos", "offset_tcp", "p") or isinstance(v, (list, dict)) and len(str(v)) > 60:
                continue
            rows.append([f"Parámetro: {k}", v if not isinstance(v, list) else ", ".join(f"{x:.4g}" for x in v), ""])
        out.append(("RUTINA", ["Campo", "Valor", "Unidad"], rows))
    if desc:
        out.append(("DESCRIPTORES DE LA TAREA", ["Descriptor", "Valor", "Unidad"],
                    [[descriptors.LABELS[k][0], desc.get(k), descriptors.LABELS[k][1]] for k in descriptors.FEATURES]))
    if rec:
        b = rec.best
        out.append(("RECOMENDACIÓN", ["Campo", "Valor", "Unidad"], [
            ["Cinemática recomendada", _name_solver(b.solver), ""], ["Control recomendado", _name_ctrl(b.controller), ""],
            ["Afinidad", b.afinidad, "%"], ["Confianza", f"{rec.confidence} ({rec.confidence_value:.2f})", ""],
            ["Modelo", rec.model_info, ""]] + [[f"Razón {i + 1}", r, ""] for i, r in enumerate(rec.reasons)]))
        out.append(("RANKING DE MÉTODOS", ["Puesto", "Cinemática", "Control", "Error previsto [mm]", "Error máx. previsto [mm]",
                                           "Cómputo [µs]", "Energía [A²·s]", "Afinidad [%]", "Avisos"],
                    [[i + 1, _name_solver(c.solver), _name_ctrl(c.controller), (c.pred or {}).get("error_mm"),
                      (c.pred or {}).get("error_max_mm"), (c.pred or {}).get("computo_us"), (c.pred or {}).get("energia"),
                      c.afinidad, "; ".join(c.flags)] for i, c in enumerate(rec.ranking[:20])]))
    if met:
        pred = None
        if rec:
            pred = next((c.pred for c in rec.ranking if (c.solver, c.controller) == (info.get("solver"), info.get("controlador"))), None)
        rows = []
        for k, (lbl, u) in MET_LABELS.items():
            if k in met:
                pk = {"rms_mm": "error_mm", "max_mm": "error_max_mm", "energia": "energia", "t_ctrl_us": "computo_us"}.get(k)
                rows.append([lbl, met[k], (pred or {}).get(pk) if pk else None, u])
        out.append(("RESULTADO MEDIDO", ["Métrica", "Medido", "Previsto", "Unidad"], rows))
    if esf and esf.get("motores"):
        mot = esf["motores"]
        out.append(("ESFUERZOS EN LOS MOTORES", ["Magnitud"] + [f"Motor ID {d['id']}" for d in mot] + ["Unidad"],
                    [[lbl] + [d.get(k) for d in mot] + [u] for k, lbl, u in STRESS_COLS]))
    return out


def series(ctx):
    traj, meas = ctx["traj"], ctx.get("meas")
    head = ["t [s]", "x [mm]", "y [mm]", "z [mm]", "vx [mm/s]", "vy [mm/s]", "vz [mm/s]", "|v| [mm/s]",
            "ax [mm/s²]", "ay [mm/s²]", "az [mm/s²]"]
    M = np.column_stack([traj.t, traj.p * 1e3, traj.v * 1e3, np.linalg.norm(traj.v, axis=1) * 1e3, traj.a * 1e3])
    pm = _measured(traj, meas)
    if pm is not None:
        head += ["x medido [mm]", "y medido [mm]", "z medido [mm]", "error [mm]"]
        M = np.column_stack([M, pm * 1e3, np.linalg.norm(pm - traj.p, axis=1) * 1e3])
    return head, M, pm


# ===================================================================== CSV
def _cell(v, dec):
    if v is None:
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "sí" if v else "no"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        s = f"{v:.6g}" if abs(v) < 1e5 else f"{v:.1f}"
        return s.replace(".", dec)
    s = str(v)
    return f'"{s}"' if any(c in s for c in ";\n\"") else s


def to_csv(path, ctx, sep=";", dec=","):
    """CSV por secciones: cada sección empieza con [TÍTULO], su fila de encabezados y una línea en blanco al final."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = lambda row: f.write(sep.join(_cell(c, dec) for c in row) + "\r\n")  # noqa: E731
        w(["Informe de análisis de rutina · Delta Controller Robots"]); f.write("\r\n")
        for title, head, rows in sections(ctx):
            w([f"[{title}]"]); w(head)
            for r in rows:
                w(r)
            f.write("\r\n")
        head, M, _ = series(ctx)
        w(["[TRAYECTORIA DEL TCP]"]); w(head)
        for r in M:
            f.write(sep.join(f"{x:.4f}".replace(".", dec) for x in r) + "\r\n")
    return path


# ===================================================================== LaTeX
def tex(s):
    s = str(s)
    rep = (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"),
           ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}"),
           ("μ", r"$\mu$"), ("µ", r"$\mu$"), ("κ", r"$\kappa$"), ("φ", r"$\varphi$"), ("θ", r"$\theta$"),
           ("·", r"$\cdot$"), ("²", r"$^2$"), ("³", r"$^3$"), ("°", r"$^\circ$"), ("→", r"$\to$"), ("∫", r"$\int$"),
           ("–", "--"), ("≈", r"$\approx$"), ("≤", r"$\leq$"), ("≥", r"$\geq$"), ("×", r"$\times$"))
    for a, b in rep:
        s = s.replace(a, b)
    return s


def _num(v, nd=3):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "--"
    if isinstance(v, (bool, np.bool_)):
        return "S\\'i" if v else "No"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return f"{v:.{nd}g}" if abs(v) < 1e4 else f"{v:.0f}"
    return tex(v)


def _table(caption, label, head, rows, spec=None, long=False):
    spec = spec or ("l" + "r" * (len(head) - 1))
    H = " & ".join(rf"\hc{{{tex(h)}}}" for h in head) + r"\\"
    body = "\n".join(" & ".join(_num(c) for c in r) + r"\\" for r in rows)
    if long:
        return (rf"\begin{{longtable}}{{@{{}}{spec}@{{}}}}" + "\n" + rf"\caption{{{tex(caption)}}}\label{{{label}}}\\"
                + "\n\\toprule\n" + H + "\n\\midrule\n\\endfirsthead\n\\toprule\n" + H + "\n\\midrule\n\\endhead\n"
                "\\bottomrule\n\\endfoot\n" + body + "\n\\end{longtable}\n")
    return (r"\begin{table}[H]" + "\n\\centering\n" + rf"\caption{{{tex(caption)}}}" + "\n" + rf"\label{{{label}}}" + "\n"
            + r"\resizebox{\ifdim\width>\textwidth\textwidth\else\width\fi}{!}{%" + "\n"
            + rf"\begin{{tabular}}{{@{{}}{spec}@{{}}}}" + "\n\\toprule\n" + H + "\n\\midrule\n" + body
            + "\n\\bottomrule\n\\end{tabular}}\n\\end{table}\n")


def _plot(caption, label, ylabel, t, cols, names, colors, styles=None, every=1):
    L = [r"\begin{figure}[H]", r"\centering", r"\begin{tikzpicture}",
         r"\begin{axis}[width=0.92\textwidth, height=6.2cm, xlabel={$t$ (\si{\second})}, ylabel={" + ylabel + "},",
         r"  grid=both, grid style={line width=.1pt, draw=gray!30}, major grid style={line width=.2pt, draw=gray!50},",
         r"  legend pos=outer north east, legend style={font=\small}, /pgf/number format/use comma,",
         r"  every axis plot/.append style={thick}, no markers]"]
    for k, (y, n, c) in enumerate(zip(cols, names, colors)):
        pts = " ".join(f"({a:.3f},{b:.3f})" for a, b in zip(t[::every], y[::every]))
        st = (styles or [""] * len(cols))[k]
        L.append(rf"\addplot[color={c}{',' + st if st else ''}] coordinates {{{pts}}};")
        L.append(rf"\addlegendentry{{{n}}}")
    L += [r"\end{axis}", r"\end{tikzpicture}", rf"\caption{{{tex(caption)}}}", rf"\label{{{label}}}", r"\end{figure}"]
    return "\n".join(L) + "\n"


def _xy_plot(P, pm, every):
    span = np.ptp(P[:, :2], axis=0) * 1e3
    if min(span) < 5:            # recorrido casi en una línea: la vista superior no aporta
        return ""
    pts = " ".join(f"({a:.2f},{b:.2f})" for a, b in zip(P[::every, 0] * 1e3, P[::every, 1] * 1e3))
    L = [r"\begin{figure}[H]", r"\centering", r"\begin{tikzpicture}",
         r"\begin{axis}[width=0.62\textwidth, height=0.62\textwidth, axis equal image, xlabel={$x$ (\si{\milli\metre})},",
         r"  ylabel={$y$ (\si{\milli\metre})}, grid=both, grid style={line width=.1pt, draw=gray!30},",
         r"  legend style={font=\small}, /pgf/number format/use comma, no markers]",
         rf"\addplot[color=corp, thick] coordinates {{{pts}}};", r"\addlegendentry{Referencia}"]
    if pm is not None:
        pts = " ".join(f"({a:.2f},{b:.2f})" for a, b in zip(pm[::every, 0] * 1e3, pm[::every, 1] * 1e3))
        L += [rf"\addplot[color=acento, dashed] coordinates {{{pts}}};", r"\addlegendentry{Medido}"]
    L += [r"\end{axis}", r"\end{tikzpicture}", r"\caption{Recorrido del TCP visto desde arriba (plano XY).}",
          r"\label{fig:xy}", r"\end{figure}"]
    return "\n".join(L) + "\n"


PREAMBLE = r"""%!TEX program = pdflatex
% =====================================================================
%  INFORME TÉCNICO DE ANÁLISIS DE RUTINA — Delta Controller Robots
%  Generado automáticamente por Delta Controller Robots el <<FECHA_ISO>>.
%
%  CÓMO COMPILAR
%   - Compilador de LaTeX: pdfLaTeX.
%   - Deje en la MISMA carpeta que este .tex los archivos:
%        Delta_Marca_Agua.pdf          (marca de agua)
%        Delta_Icono.pdf   (portada y encabezado)
%     La app los copia junto al .tex; si usa otro Compilador de LaTeX,
%     súbalos junto al .tex. También están en assets/latex/ del programa.
%   - Compile DOS veces para que se actualicen el índice y
%     "Página X de Y".
% =====================================================================
\documentclass[11pt,a4paper]{article}

\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[spanish,es-nodecimaldot]{babel}
\usepackage{lmodern}
\usepackage[a4paper,top=3.4cm,bottom=2.6cm,left=2.5cm,right=2.5cm,
            headheight=1.6cm,headsep=0.7cm,footskip=1.2cm]{geometry}
\usepackage{microtype}
\usepackage{setspace}
\setstretch{1.12}

\usepackage{array,booktabs,tabularx,longtable,multirow,colortbl}
\usepackage{siunitx}
\sisetup{output-decimal-marker = {,}, group-separator = {\,}, detect-weight = true, detect-family = true}
\usepackage{amsmath,amssymb}

\usepackage{graphicx}
\usepackage{float}
\usepackage{xcolor}
\usepackage{tikz}
\usepackage{pgfplots}
\pgfplotsset{compat=1.17}
\usepackage{eso-pic}
\usepackage[most]{tcolorbox}

\usepackage{fancyhdr}
\usepackage{lastpage}
\usepackage{titlesec}
\usepackage{enumitem}
\usepackage[font=small,labelfont={bf,color=corp},labelsep=period,format=hang]{caption}
\usepackage[hidelinks]{hyperref}

\definecolor{corp}{HTML}{0B2545}
\definecolor{corpclaro}{HTML}{E8EEF6}
\definecolor{acento}{HTML}{C8102E}
\definecolor{gris}{HTML}{5A6270}
\definecolor{ejex}{HTML}{C8102E}
\definecolor{ejey}{HTML}{2E8B57}
\definecolor{ejez}{HTML}{0B5CAD}

% =====================================================================
%  DATOS DEL DOCUMENTO  (editar aquí)
% =====================================================================
\newcommand{\empresa}{Delta Controller Robots}
\newcommand{\doctitulo}{Informe T\'ecnico de An\'alisis de Rutina}
\newcommand{\docsubtitulo}{<<SUBTITULO>>}
\newcommand{\doccodigo}{<<CODIGO>>}
\newcommand{\docrevision}{00}
\newcommand{\docfecha}{<<FECHA>>}
\newcommand{\docproyecto}{<<PROYECTO>>}
\newcommand{\docclasif}{<<CLASIF>>}
\newcommand{\docautor}{<<AUTOR>>}
\newcommand{\docrevisor}{<<REVISOR>>}
\newcommand{\docaprobador}{<<APROBADOR>>}

% ---------------------------- Marca de agua --------------------------
\newcommand{\wmopacity}{0.07}
\newcommand{\wmwidth}{2.0cm}
\newcommand{\wmangle}{30}
\AddToShipoutPictureBG{%
  \begin{tikzpicture}[overlay]
    \clip (0,0) rectangle (21,29.7);
    \foreach \row in {-1,...,9}{
      \foreach \col in {-1,...,3}{
        \pgfmathsetmacro{\xoff}{mod(\row,2)*3.6}
        \node[rotate=\wmangle, opacity=\wmopacity]
             at ({\col*7.2+\xoff},{\row*3.5})
             {\includegraphics[width=\wmwidth]{Delta_Marca_Agua.pdf}};
      }
    }
  \end{tikzpicture}%
}

% ---------------------------- Encabezado y pie -----------------------
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{1.2pt}
\renewcommand{\footrulewidth}{0.4pt}
\renewcommand{\headrule}{\hbox to\headwidth{\color{corp}\leaders\hrule height \headrulewidth\hfill}}
\renewcommand{\footrule}{\hbox to\headwidth{\color{gris}\leaders\hrule height \footrulewidth\hfill}}
\fancyhead[L]{\includegraphics[height=1.0cm]{Delta_Icono.pdf}}
\fancyhead[C]{\small\bfseries\color{corp}\doctitulo}
\fancyhead[R]{\footnotesize\color{gris}\begin{tabular}[b]{@{}r@{}}
  \textbf{C\'od.:} \doccodigo\\ \textbf{Rev.:} \docrevision\end{tabular}}
\fancyfoot[L]{\footnotesize\color{gris}\docclasif}
\fancyfoot[C]{\footnotesize\color{gris}P\'agina \thepage\ de \pageref{LastPage}}
\fancyfoot[R]{\footnotesize\color{gris}\docfecha}

\titleformat{\section}{\Large\bfseries\color{corp}}{\thesection}{0.8em}{}[{\color{corp}\titlerule[0.8pt]}]
\titleformat{\subsection}{\large\bfseries\color{corp}}{\thesubsection}{0.8em}{}
\titleformat{\subsubsection}{\normalsize\bfseries\color{gris}}{\thesubsubsection}{0.8em}{}
\titlespacing*{\section}{0pt}{2.2ex plus 1ex}{1.4ex}
\setlist[itemize]{leftmargin=1.4em,itemsep=0.2ex}
\setlist[enumerate]{leftmargin=1.6em,itemsep=0.2ex}

\newtcolorbox{nota}[1][Nota]{
  colback=white, colframe=corp, coltitle=white, fonttitle=\bfseries\small,
  title=#1, boxrule=0.6pt, arc=1.5pt, left=6pt,right=6pt,top=4pt,bottom=4pt,
  before skip=10pt, after skip=10pt}

\renewcommand{\arraystretch}{1.25}
\newcommand{\hc}[1]{\cellcolor{corpclaro}\textbf{#1}}
\newcommand{\cumple}{\textcolor{green!50!black}{\textbf{Cumple}}}
\newcommand{\nocumple}{\textcolor{acento}{\textbf{No cumple}}}
\newcommand{\pendiente}{\textcolor{gris}{\textbf{Sin medir}}}

\begin{document}

\begin{titlepage}
\thispagestyle{empty}
\centering
\vspace*{0.5cm}
\includegraphics[height=4.2cm]{Delta_Icono.pdf}\\[1.2cm]
{\color{corp}\rule{\textwidth}{2pt}}\\[0.8cm]
{\Huge\bfseries\color{corp}\doctitulo\par}
\vspace{0.4cm}
{\Large\color{gris}\docsubtitulo\par}
\vspace{0.8cm}
{\color{corp}\rule{\textwidth}{0.6pt}}\\[1.4cm]
\begin{tabular}{@{}>{\columncolor{corpclaro}\bfseries}p{4.6cm}p{9.6cm}@{}}
\toprule
C\'odigo del documento & \doccodigo\\
Proyecto               & \docproyecto\\
Revisi\'on             & \docrevision\\
Fecha de emisi\'on     & \docfecha\\
Clasificaci\'on        & \docclasif\\
\bottomrule
\end{tabular}
\vfill
\begin{tabularx}{\textwidth}{@{}XXX@{}}
\textbf{\color{corp}Elabor\'o}  & \textbf{\color{corp}Revis\'o} & \textbf{\color{corp}Aprob\'o}\\[1.6cm]
\rule{4.6cm}{0.4pt} & \rule{4.6cm}{0.4pt} & \rule{4.6cm}{0.4pt}\\
\docautor & \docrevisor & \docaprobador\\
\end{tabularx}
\end{titlepage}

\section*{Control de versiones}
\addcontentsline{toc}{section}{Control de versiones}
\begin{tabularx}{\textwidth}{@{}c c X l@{}}
\toprule
\hc{Rev.} & \hc{Fecha} & \hc{Descripci\'on del cambio} & \hc{Responsable}\\
\midrule
00 & <<FECHA_ISO>> & Emisi\'on inicial, generada por Delta Controller Robots. & \docautor\\
\bottomrule
\end{tabularx}

\tableofcontents
\clearpage
\listoffigures
\listoftables
\clearpage
"""


def _req_rows(ctx):
    desc, met, info = ctx.get("desc") or {}, ctx.get("met"), ctx.get("info", {})
    tol = info.get("tolerancia_mm", desc.get("tolerancia_mm", 2.0))
    rows = []

    def st(ok):
        return r"\pendiente" if ok is None else (r"\cumple" if ok else r"\nocumple")
    if desc:
        rows.append(("R-01", "Par requerido $\\leq$ 100\\,\\% del par l\\'imite", f"{desc['par_ratio'] * 100:.0f} %", st(desc["par_ratio"] <= 1)))
        rows.append(("R-02", "Condicionamiento $\\kappa(J) \\leq 4{,}5$ (lejos de singularidades)", f"{desc['kappa_max']:.2f}",
                     st(desc["kappa_max"] <= 4.5)))
        rows.append(("R-03", "Velocidad articular $\\leq$ m\\'axima del MX-64", f"{desc['vel_ratio'] * 100:.0f} %", st(desc["vel_ratio"] <= 1)))
        rows.append(("R-04", "Margen a los l\\'imites articulares $\\geq$ 0", f"{desc['margen_art_deg']:.1f}°", st(desc["margen_art_deg"] >= 0)))
    rows.append(("R-05", f"Error RMS del TCP $\\leq$ tolerancia ({tol:g} mm)", f"{met['rms_mm']:.2f} mm" if met else "--",
                 st(met["rms_mm"] <= tol if met else None)))
    rows.append(("R-06", f"Error m\\'aximo $\\leq$ 2 $\\times$ tolerancia ({2 * tol:g} mm)", f"{met['max_mm']:.2f} mm" if met else "--",
                 st(met["max_mm"] <= 2 * tol if met else None)))
    return rows


def to_tex(path, ctx, doc=None, copy_assets=True):
    """Escribe el informe y copia los PDF de marca junto a él. Devuelve (ruta, archivos que faltan)."""
    doc = doc or {}
    traj, desc, rec, met, info = ctx["traj"], ctx.get("desc"), ctx.get("rec"), ctx.get("met"), ctx.get("info", {})
    now = time.localtime()
    fecha = f"{now.tm_mday} de {MESES[now.tm_mon - 1]} de {now.tm_year}"
    head = PREAMBLE
    for k, v in {"<<FECHA_ISO>>": time.strftime("%Y-%m-%d"), "<<FECHA>>": fecha,
                 "<<SUBTITULO>>": tex(f"Rutina «{traj.name}» con {info.get('cinematica_nombre', '')} + {info.get('control_nombre', '')}"),
                 "<<CODIGO>>": tex(doc.get("codigo") or time.strftime("DCR-RUT-%Y%m%d-%H%M")),
                 "<<PROYECTO>>": tex(doc.get("proyecto") or "Robot Delta"),
                 "<<CLASIF>>": tex(doc.get("clasificacion") or "Uso interno"),
                 "<<AUTOR>>": tex(doc.get("autor") or "[Nombre del autor]"),
                 "<<REVISOR>>": tex(doc.get("revisor") or "[Nombre del revisor]"),
                 "<<APROBADOR>>": tex(doc.get("aprobador") or "[Nombre del aprobador]")}.items():
        head = head.replace(k, v)
    S = {t: (h, r) for t, h, r in sections(ctx)}
    every = max(1, len(traj.t) // 250)
    hd, M, pm = series(ctx)
    tol = info.get("tolerancia_mm", 2.0)
    B = [head]
    # 1. Introducción
    B.append(r"""\section{Introducci\'on}
\subsection{Objetivo}
Documentar el an\'alisis de la rutina \textbf{""" + tex(traj.name) + r"""} del robot Delta: la exigencia de la tarea
sobre el robot (descriptores), la combinaci\'on de m\'etodo de cinem\'atica y de control que recomienda Delta Controller Robots y, cuando
se ejecut\'o, el desempe\~no medido frente al previsto.
\subsection{Alcance}
El informe cubre una rutina del TCP con la herramienta \textbf{""" + tex(info.get("herramienta", "")) + r"""}, ejecutada o simulada en
\textbf{""" + tex(info.get("fuente", "")) + r"""}. No cubre la repetibilidad estad\'istica (requiere varias ejecuciones) ni la
calibraci\'on metrol\'ogica externa del robot.
\subsection{Definiciones y abreviaturas}
\begin{tabularx}{\textwidth}{@{}l X@{}}
\toprule
\hc{T\'ermino} & \hc{Definici\'on}\\
\midrule
TCP & Punto de trabajo de la herramienta (\textit{tool center point}).\\
FK / IK & Cinem\'atica directa / inversa del Delta.\\
$\kappa(J)$ & N\'umero de condici\'on del jacobiano; valores altos indican cercan\'ia a una singularidad.\\
RMS & Ra\'iz media cuadr\'atica del error de posici\'on del TCP.\\
MX-64 & Servomotor Dynamixel de cada brazo (par de bloqueo \SI{6}{\newton\metre}).\\
\bottomrule
\end{tabularx}
""")
    # 2. Descripción del sistema
    B.append(r"""\section{Descripci\'on del sistema}
Robot paralelo Delta 3-RUU con tres servomotores Dynamixel MX-64; la plataforma no rota y el TCP se
desplaza en $x$, $y$, $z$. El lazo de control corre a """ + f"{1 / ctx['model'].dt:.0f}" + r""" Hz.
\subsection{Especificaciones t\'ecnicas}
""" if ctx.get("model") is not None else r"\section{Descripci\'on del sistema}" + "\n")
    if "MODELO DEL ROBOT" in S:
        h, r = S["MODELO DEL ROBOT"]
        B.append(_table("Par\u00e1metros del modelo del robot.", "tab:modelo", h, r, "l r l"))
    h, r = S["INFORMACIÓN GENERAL"]
    B.append(r"\subsection{Condiciones de la prueba}" + "\n" + _table("Condiciones de la rutina analizada.", "tab:condiciones", h, r, "l r l"))
    # 3. Metodología
    B.append(r"""\section{Metodolog\'ia}
\subsection{Procedimiento}
\begin{enumerate}
  \item Definir la rutina del TCP y las condiciones (carga, tolerancia, arranque).
  \item Calcular los descriptores de la tarea a partir de la trayectoria planificada.
  \item Predecir con el meta-modelo el desempe\~no de cada combinaci\'on de cinem\'atica y control y ordenarlas por afinidad.
  \item Ejecutar con la combinaci\'on elegida por el operario y registrar la posici\'on real del TCP.
  \item Comparar el error medido con el previsto y con la tolerancia pedida.
\end{enumerate}
\subsection{Modelo de c\'alculo}
El error de posici\'on del TCP en cada instante y su valor RMS sobre las $n$ muestras son
\begin{equation}
  e_i = \left\lVert \mathbf{p}_{\mathrm{real},i} - \mathbf{p}_{\mathrm{ref},i} \right\rVert, \qquad
  e_{\mathrm{RMS}} = \sqrt{\frac{1}{n}\sum_{i=1}^{n} e_i^{2}}
  \label{eq:rms}
\end{equation}
donde $\mathbf{p}_{\mathrm{real}}$ se obtiene por cinem\'atica directa de los \'angulos medidos.
""")
    if "RUTINA" in S:
        h, r = S["RUTINA"]
        B.append(r"\subsection{Rutina}" + "\n" + _table("Datos de la rutina.", "tab:rutina", h, r, "l r l"))
    # 4. Resultados
    B.append(r"\section{Datos y resultados}" + "\n")
    if "DESCRIPTORES DE LA TAREA" in S:
        h, r = S["DESCRIPTORES DE LA TAREA"]
        B.append(r"\subsection{Descriptores de la tarea}" + "\n" + _table("Descriptores de la tarea.", "tab:descriptores", h, r, "l r l"))
    if rec:
        h, r = S["RECOMENDACIÓN"]
        B.append(r"\subsection{Recomendaci\'on de m\'etodos}" + "\n"
                 + rf"\begin{{nota}}[Recomendaci\'on]Combinaci\'on recomendada: \textbf{{{tex(_name_solver(rec.best.solver))}}} + "
                 rf"\textbf{{{tex(_name_ctrl(rec.best.controller))}}}, afinidad {rec.best.afinidad:.0f}\,\%, confianza {tex(rec.confidence)}.\end{{nota}}" + "\n")
        h, r = S["RANKING DE MÉTODOS"]
        sel = [0, 1, 2, 3, 5, 7]
        B.append(_table("Ranking de combinaciones (previsi\u00f3n del meta-modelo).", "tab:ranking", [h[i] for i in sel],
                        [[x[i] for i in sel] for x in r[:12]], "c l l r r r"))
    B.append(r"\subsection{Gr\'aficas}" + "\n")
    B.append(_plot("Posici\u00f3n del TCP planificada" + (" y medida." if pm is not None else "."), "fig:posicion",
                   r"Posici\'on (\si{\milli\metre})", traj.t,
                   [traj.p[:, k] * 1e3 for k in range(3)] + ([pm[:, k] * 1e3 for k in range(3)] if pm is not None else []),
                   ["$x$ ref", "$y$ ref", "$z$ ref"] + (["$x$ med", "$y$ med", "$z$ med"] if pm is not None else []),
                   ["ejex", "ejey", "ejez"] * (2 if pm is not None else 1),
                   [""] * 3 + (["dashed"] * 3 if pm is not None else []), every))
    B.append(_plot("Velocidad del TCP planificada.", "fig:velocidad", r"Velocidad (\si{\milli\metre\per\second})", traj.t,
                   [traj.v[:, k] * 1e3 for k in range(3)] + [np.linalg.norm(traj.v, axis=1) * 1e3],
                   ["$v_x$", "$v_y$", "$v_z$", r"$\lVert v\rVert$"], ["ejex", "ejey", "ejez", "corp"], ["", "", "", "dashed"], every))
    B.append(_xy_plot(traj.p, pm, every))
    if pm is not None:
        err = np.linalg.norm(pm - traj.p, axis=1) * 1e3
        B.append(_plot("Error de posici\u00f3n del TCP y tolerancia pedida.", "fig:error", r"Error (\si{\milli\metre})", traj.t,
                       [err, np.full_like(err, tol)], ["Error", "Tolerancia"], ["corp", "acento"], ["", "dashed"], every))
    if "RESULTADO MEDIDO" in S:
        h, r = S["RESULTADO MEDIDO"]
        B.append(r"\subsection{Resultado medido}" + "\n" + _table("M\u00e9tricas medidas frente a las previstas.", "tab:medido", h, r, "l r r l"))
    if "ESFUERZOS EN LOS MOTORES" in S:
        h, r = S["ESFUERZOS EN LOS MOTORES"]
        B.append(r"\subsection{Esfuerzos en los motores}" + "\n" + _table("Esfuerzos por motor durante la ejecuci\u00f3n.", "tab:esfuerzos", h, r,
                                                                            "l" + "r" * (len(h) - 2) + "l"))
    B.append(r"\subsection{Resumen de cumplimiento}" + "\n" + r"""\begin{table}[H]
\centering
\caption{Verificaci\'on frente a los requisitos.}
\label{tab:cumplimiento}
\begin{tabularx}{\textwidth}{@{}c X l l@{}}
\toprule
\hc{ID} & \hc{Requisito} & \hc{Resultado} & \hc{Estado}\\
\midrule
""" + "\n".join(f"{a} & {b} & {tex(c)} & {d}\\\\" for a, b, c, d in _req_rows(ctx)) + "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n")
    # 5. Conclusiones y recomendaciones
    concl = []
    if desc:
        concl.append(f"La rutina dura {desc['duracion_s']:.2f} s con velocidad pico de {desc['v_max'] * 1e3:.0f} mm/s y "
                     f"exige el {desc['par_ratio'] * 100:.0f} % del par l\u00edmite.")
    if rec:
        concl.append(f"El meta-modelo recomienda {_name_solver(rec.best.solver)} + {_name_ctrl(rec.best.controller)} "
                     f"(afinidad {rec.best.afinidad:.0f} %).")
    if met:
        concl.append(f"Con {info.get('cinematica_nombre', '')} + {info.get('control_nombre', '')} el error RMS medido fue "
                     f"{met['rms_mm']:.2f} mm (m\u00e1ximo {met['max_mm']:.2f} mm) frente a una tolerancia de {tol:g} mm.")
    else:
        concl.append("La rutina no se ha ejecutado: los resultados son previsiones del meta-modelo.")
    B.append(r"\section{Conclusiones}" + "\n\\begin{itemize}\n" + "\n".join(rf"  \item {tex(c)}" for c in concl) + "\n\\end{itemize}\n")
    recs = list(rec.reasons) if rec else []
    if not met:
        recs.append("Ejecutar la rutina en el gemelo digital o en el robot para medir el error real.")
    B.append(r"\section{Recomendaciones}" + "\n\\begin{enumerate}\n" + "\n".join(rf"  \item {tex(c)}" for c in recs or ["Sin observaciones."])
             + "\n\\end{enumerate}\n")
    B.append(r"""\begin{thebibliography}{9}
\bibitem{iso9283} ISO 9283:1998, \emph{Manipulating industrial robots --- Performance criteria and related test methods}.
\bibitem{clavel} R. Clavel, \emph{DELTA, a fast robot with parallel geometry}, Proc. 18th Int. Symp. on Industrial Robots, 1988.
\end{thebibliography}
""")
    # Anexo
    step = max(1, len(M) // 150)
    cols = list(range(4)) + ([len(hd) - 1] if pm is not None else []) + [7]
    B.append(r"\appendix" + "\n" + r"\section{Datos de la trayectoria}" + "\n"
             + f"Muestras cada {step * (traj.t[1] - traj.t[0]) * 1e3:.0f} ms (el CSV exportado contiene todas).\n\n"
             + _table("Trayectoria del TCP (muestreada).", "tab:crudos", [hd[c] for c in cols],
                      [[round(float(M[i, c]), 3) for c in cols] for i in range(0, len(M), step)], "r" * len(cols), long=True))
    B.append(r"\end{document}" + "\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(B))
    missing = []
    folder = os.path.dirname(os.path.abspath(path))
    for fn in LATEX_FILES:
        src, dst = os.path.join(LATEX_ASSETS, fn), os.path.join(folder, fn)
        if copy_assets and os.path.exists(src) and not os.path.exists(dst):
            shutil.copy(src, dst)
        if not os.path.exists(dst):
            missing.append(fn)
    return path, missing
