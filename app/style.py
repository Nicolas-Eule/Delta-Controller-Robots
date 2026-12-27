# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Temas claro y oscuro: paleta de Qt (para que Windows en modo oscuro no
mezcle colores), hoja de estilos y colores de gráficas y visor 3D."""
from PySide6 import QtGui, QtWidgets

THEMES = {
    "claro": dict(bg="#eef0f3", panel="#ffffff", alt="#f6f7f9", text="#1f2329", muted="#69707a",
                  border="#d5d9df", accent="#2f6a9e", accent_soft="#e3ecf5", hover="#edf1f5",
                  plot_bg="#ffffff", plot_fg="#4a5058", grid=60, view_bg=(246, 247, 249),
                  struct=(0.62, 0.66, 0.71, 0.28), robot=(0.13, 0.15, 0.18, 1.0), cloud=(0.18, 0.42, 0.62, 0.22)),
    "oscuro": dict(bg="#15181c", panel="#1d2127", alt="#23282f", text="#e3e6ea", muted="#9aa3ad",
                   border="#333a43", accent="#5b9bd5", accent_soft="#233446", hover="#2a3039",
                   plot_bg="#1d2127", plot_fg="#b7bec7", grid=50, view_bg=(24, 28, 33),
                   struct=(0.60, 0.66, 0.74, 0.40), robot=(0.88, 0.90, 0.93, 1.0), cloud=(0.36, 0.60, 0.84, 0.14)),
}
def _rgba(hexcol, a):
    c = QtGui.QColor(hexcol)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {int(a * 255)})"


OK, WARN, BAD = "#3f8f5a", "#c08a2d", "#c0504d"
SERIES = ["#2f6a9e", "#c08a2d", "#3f8f5a", "#8e5ea2", "#7a8691"]
AXES = ["#c0504d", "#3f8f5a", "#2f6a9e"]          # X, Y, Z
ACCENT = THEMES["claro"]["accent"]
THEME = dict(THEMES["claro"], name="claro")


def palette(t):
    p = QtGui.QPalette()
    c = QtGui.QColor
    for role, col in [(QtGui.QPalette.Window, t["bg"]), (QtGui.QPalette.WindowText, t["text"]),
                      (QtGui.QPalette.Base, t["panel"]), (QtGui.QPalette.AlternateBase, t["alt"]),
                      (QtGui.QPalette.Text, t["text"]), (QtGui.QPalette.Button, t["panel"]),
                      (QtGui.QPalette.ButtonText, t["text"]), (QtGui.QPalette.Highlight, t["accent"]),
                      (QtGui.QPalette.HighlightedText, "#ffffff"), (QtGui.QPalette.ToolTipBase, t["panel"]),
                      (QtGui.QPalette.ToolTipText, t["text"]), (QtGui.QPalette.PlaceholderText, t["muted"]),
                      (QtGui.QPalette.Mid, t["border"]), (QtGui.QPalette.Midlight, t["alt"]),
                      (QtGui.QPalette.Dark, t["border"]), (QtGui.QPalette.Light, t["panel"])]:
        p.setColor(role, c(col))
    for role in (QtGui.QPalette.Text, QtGui.QPalette.WindowText, QtGui.QPalette.ButtonText):
        p.setColor(QtGui.QPalette.Disabled, role, c(t["muted"]))
    return p


def qss(t):
    return f"""
* {{ font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif; font-size: 9.5pt; }}
QMainWindow, QWidget#central {{ background: {t['bg']}; }}
QMainWindow::separator {{ background: {t['bg']}; width: 6px; height: 6px; }}
QMainWindow::separator:hover {{ background: {t['accent_soft']}; }}
QDockWidget {{ titlebar-close-icon: none; color: {t['muted']}; font-weight: 600; }}
QDockWidget::title {{ background: {t['bg']}; padding: 6px 8px; text-transform: uppercase; }}
QFrame#header {{ background: {t['panel']}; border-bottom: 1px solid {t['border']}; }}
QLabel#brand {{ font-size: 13pt; font-weight: 700; color: {t['text']}; }}
QLabel#brandsub {{ color: {t['muted']}; font-size: 8.5pt; }}
QLabel#muted {{ color: {t['muted']}; }}
QLabel#h2 {{ font-size: 12pt; font-weight: 600; }}
QFrame#card {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 8px; }}
QWidget#ribbon {{ background: {_rgba(t['panel'], 0.72)}; border-top: 1px solid {_rgba(t['border'], 0.8)}; }}
QFrame#kpi {{ background: transparent; border: none; }}
QFrame#kpisep {{ background: {_rgba(t['border'], 0.9)}; border: none; }}
QLabel#kpival, QLabel#kpilbl, QLabel#ribbonpose {{ background: transparent; }}
QLabel#ribbonpose {{ color: {t['muted']}; }}
QFrame#reco {{ background: {t['accent_soft']}; border: 1px solid {t['border']}; border-radius: 8px; }}
QLabel#kpival {{ font-size: 13pt; font-weight: 600; color: {t['text']}; }}
QLabel#kpilbl {{ color: {t['muted']}; font-size: 8.5pt; }}
QTabWidget::pane {{ border: 1px solid {t['border']}; background: {t['panel']}; border-radius: 6px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 7px 14px; border: none;
               border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; font-weight: 600; }}
QTabBar::tab:hover {{ color: {t['text']}; }}
QGroupBox {{ border: 1px solid {t['border']}; border-radius: 6px; margin-top: 14px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {t['muted']}; font-weight: 600; }}
QPushButton {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 5px; padding: 5px 12px; color: {t['text']}; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:checked {{ background: {t['accent_soft']}; border-color: {t['accent']}; }}
QPushButton:disabled {{ color: {t['muted']}; }}
QPushButton#primary {{ background: {t['accent']}; color: white; border: 1px solid {t['accent']}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {t['accent']}; border-color: {t['text']}; }}
QPushButton#stop {{ background: #c0504d; color: white; border: 1px solid #a8403d; font-weight: 700; padding: 5px 16px; }}
QToolButton {{ border: 1px solid transparent; border-radius: 5px; padding: 4px 6px; color: {t['text']}; }}
QToolButton:hover {{ background: {t['hover']}; border-color: {t['border']}; }}
QToolButton:checked {{ background: {t['accent_soft']}; border-color: {t['accent']}; }}
QTableWidget, QTreeWidget, QPlainTextEdit {{ background: {t['panel']}; alternate-background-color: {t['alt']};
    gridline-color: {t['border']}; border: 1px solid {t['border']}; border-radius: 4px;
    selection-background-color: {t['accent_soft']}; selection-color: {t['text']}; }}
QHeaderView::section {{ background: {t['alt']}; color: {t['muted']}; border: none; border-bottom: 1px solid {t['border']};
    padding: 5px; font-weight: 600; }}
QTableCornerButton::section {{ background: {t['alt']}; border: none; }}
QPlainTextEdit {{ font-family: Consolas, "Cascadia Mono", "DejaVu Sans Mono", monospace; font-size: 9pt; }}
QSlider::groove:horizontal {{ height: 4px; background: {t['border']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {t['accent']}; width: 14px; margin: -6px 0; border-radius: 7px; }}
QStatusBar {{ background: {t['panel']}; color: {t['muted']}; border-top: 1px solid {t['border']}; }}
QProgressBar {{ border: 1px solid {t['border']}; border-radius: 4px; text-align: center; background: {t['panel']}; height: 14px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 3px; }}
QMenuBar {{ background: {t['panel']}; color: {t['text']}; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}
QMenu {{ background: {t['panel']}; color: {t['text']}; border: 1px solid {t['border']}; }}
QScrollArea {{ border: none; background: transparent; }}
"""


def apply(app: QtWidgets.QApplication, name: str):
    t = THEMES[name]
    THEME.clear(); THEME.update(t, name=name)
    app.setStyle("Fusion")
    app.setPalette(palette(t))
    app.setStyleSheet(qss(t))
    return t
