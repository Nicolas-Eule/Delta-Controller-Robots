# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Base de conocimiento: cada ejecución (simulada o real) con sus descriptores
y las métricas medidas por método. SQLite, un archivo portátil."""
from __future__ import annotations

import csv
import json
import os
import sqlite3
import time

import numpy as np

DEFAULT_DB = os.path.join(os.path.expanduser("~"), "DeltaConsciente", "conocimiento.sqlite")
SEED_VERSION = 4          # sube cuando cambian las leyes de control y se regenera la base de fábrica
SEED_DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "conocimiento_inicial.sqlite")


def _json(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


class KnowledgeBase:
    def __init__(self, path=None):
        self.path = path or DEFAULT_DB
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fresh = not os.path.exists(self.path)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS runs(
            id INTEGER PRIMARY KEY, ts REAL, source TEXT, routine TEXT, descriptors TEXT,
            family TEXT, method TEXT, metrics TEXT)""")
        self.db.commit()
        own = os.path.abspath(SEED_DB) != os.path.abspath(self.path)
        if path is None and not fresh and self.db.execute("PRAGMA user_version").fetchone()[0] < SEED_VERSION and os.path.exists(SEED_DB):
            self._refresh_seed()
        if path is None or fresh:
            self.db.execute(f"PRAGMA user_version = {SEED_VERSION}")
        if fresh and os.path.exists(SEED_DB) and own:
            self.import_db(SEED_DB)

    def _refresh_seed(self):
        """Las simulaciones de versiones anteriores usaban otros controladores: se cambian por las nuevas.
        Lo medido en el robot real se conserva y queda una copia de la base anterior."""
        import shutil
        self.db.commit(); shutil.copy2(self.path, self.path + ".anterior")
        self.db.execute("DELETE FROM runs WHERE source='sim'"); self.db.commit()
        self.import_db(SEED_DB)

    def add(self, source, routine, descriptors, family, method, metrics):
        self.db.execute("INSERT INTO runs(ts,source,routine,descriptors,family,method,metrics) VALUES(?,?,?,?,?,?,?)",
                        (time.time(), source, json.dumps(routine, default=_json),
                         json.dumps(descriptors, default=_json), family, method, json.dumps(metrics, default=_json)))
        self.db.commit()

    def add_benchmark(self, source, routine, descriptors, result):
        for k, met in result.get("solvers", {}).items():
            self.add(source, routine, descriptors, "solver", k, met)
        for k, met in result.get("controllers", {}).items():
            self.add(source, routine, descriptors, "controller", k, met)

    def rows(self, family=None, method=None):
        q, args = "SELECT source, descriptors, family, method, metrics, routine FROM runs", []
        cond = []
        if family:
            cond.append("family=?"); args.append(family)
        if method:
            cond.append("method=?"); args.append(method)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        return [(s, json.loads(d), f, m, json.loads(x), json.loads(r)) for s, d, f, m, x, r in self.db.execute(q, args)]

    def stats(self):
        cur = self.db.execute("SELECT source, family, COUNT(*) FROM runs GROUP BY source, family")
        return {f"{s}/{f}": n for s, f, n in cur}

    def count_routines(self):
        return self.db.execute("SELECT COUNT(DISTINCT descriptors) FROM runs").fetchone()[0]

    def import_db(self, other):
        src = sqlite3.connect(other)
        rows = src.execute("SELECT ts,source,routine,descriptors,family,method,metrics FROM runs").fetchall()
        self.db.executemany("INSERT INTO runs(ts,source,routine,descriptors,family,method,metrics) VALUES(?,?,?,?,?,?,?)", rows)
        self.db.commit(); src.close()

    def export_csv(self, path):
        rows = self.rows()
        feats = sorted({k for r in rows for k in r[1]})
        mets = sorted({k for r in rows for k in r[4]})
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["fuente", "familia", "metodo", "rutina"] + feats + mets)
            for s, d, fam, meth, met, rout in rows:
                w.writerow([s, fam, meth, rout.get("kind", "")] + [d.get(k, "") for k in feats] + [met.get(k, "") for k in mets])
