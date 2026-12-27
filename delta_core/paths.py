# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Carpeta de datos del usuario y migración desde el nombre anterior de la app.

Hasta la v3.5 la app se llamaba de otra forma y guardaba en
Documentos/LabSIR-Delta. La primera vez que se abre la v4 se COPIA esa carpeta
a Documentos/Delta Controller Robots (la original no se toca), para no perder
calibraciones, modelos, herramientas ni trayectorias.
"""
from __future__ import annotations

import os
import shutil

DOCS = os.path.join(os.path.expanduser("~"), "Documents")
USER_DIR = os.path.join(DOCS, "Delta Controller Robots")
OLD_DIR = os.path.join(DOCS, "LabSIR-Delta")
OLD_CONFIG, NEW_CONFIG = "delta_labsir.toml", "delta.toml"


def migrate(old=OLD_DIR, new=USER_DIR):
    """Copia los datos de la versión anterior. Devuelve True si copió algo."""
    if os.path.exists(new) or not os.path.isdir(old):
        return False
    tmp = new + ".copiando"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(old, tmp)
    c = os.path.join(tmp, "config", OLD_CONFIG)
    if os.path.exists(c):
        os.replace(c, os.path.join(tmp, "config", NEW_CONFIG))
    os.replace(tmp, new)
    return True


def migrated_path(path, old=OLD_DIR, new=USER_DIR):
    """Ruta equivalente en la carpeta nueva (o la misma si no estaba en la vieja)."""
    if not path:
        return path
    ap, ao = os.path.abspath(path), os.path.abspath(old)
    if not os.path.normcase(ap).startswith(os.path.normcase(ao) + os.sep):
        return path
    cand = os.path.join(new, os.path.relpath(ap, ao))
    if os.path.basename(cand) == OLD_CONFIG:
        cand = os.path.join(os.path.dirname(cand), NEW_CONFIG)
    return cand if os.path.exists(cand) else path
