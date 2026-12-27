# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Datos de la portada del informe LaTeX (se recuerdan entre usos)."""
from __future__ import annotations

import os
import time

from PySide6 import QtWidgets

FIELDS = [("autor", "Elaboró"), ("revisor", "Revisó"), ("aprobador", "Aprobó"), ("proyecto", "Proyecto"),
          ("clasificacion", "Clasificación"), ("codigo", "Código del documento")]


class ReportDialog(QtWidgets.QDialog):
    def __init__(self, parent, settings, default_name):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Informe LaTeX · Delta Controller Robots"); self.setMinimumWidth(520)
        f = QtWidgets.QFormLayout(self)
        f.addRow(QtWidgets.QLabel("Datos de la portada (puede dejarlos vacíos y editarlos luego en el .tex).",
                                  objectName="muted", wordWrap=True))
        self.ed = {}
        defaults = dict(proyecto="Robot Delta", clasificacion="Uso interno",
                        codigo=time.strftime("DCR-RUT-%Y%m%d-%H%M"))
        for k, lbl in FIELDS:
            e = QtWidgets.QLineEdit(defaults.get(k) if k == "codigo" else settings.value(f"informe/{k}", defaults.get(k, "")))
            self.ed[k] = e; f.addRow(lbl, e)
        h = QtWidgets.QHBoxLayout()
        folder = settings.value("informe/carpeta", os.path.join(os.path.expanduser("~"), "Documents"))
        self.ed_path = QtWidgets.QLineEdit(os.path.join(folder, default_name))
        b = QtWidgets.QPushButton("…"); b.clicked.connect(self._pick)
        h.addWidget(self.ed_path, 1); h.addWidget(b); f.addRow("Archivo .tex", h)
        self.chk = QtWidgets.QCheckBox("Copiar Delta_Marca_Agua.pdf y Delta_Icono.pdf junto al .tex (necesarios para compilar)")
        self.chk.setChecked(True); f.addRow(self.chk)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject); f.addRow(bb)

    def _pick(self):
        p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Informe LaTeX", self.ed_path.text(), "LaTeX (*.tex)")
        if p:
            self.ed_path.setText(p)

    def _ok(self):
        p = self.ed_path.text().strip()
        if not p.lower().endswith(".tex"):
            p += ".tex"
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        self.path = p
        for k, e in self.ed.items():
            if k != "codigo":
                self.settings.setValue(f"informe/{k}", e.text())
        self.settings.setValue("informe/carpeta", os.path.dirname(os.path.abspath(p)))
        self.accept()

    def fields(self):
        return {k: e.text().strip() for k, e in self.ed.items()}

    def copy_assets(self):
        return self.chk.isChecked()
