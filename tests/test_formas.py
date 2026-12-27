# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelos 3D de los robots industriales (app/robot_shapes.py): mallas válidas y coherentes con la cinemática."""
import numpy as np
import pytest

from app import robot_shapes as S
from delta_core.industrial import library

ROBOTS = [library.load(k) for k in library.ORDEN]
ids = [r.key for r in ROBOTS]


def largo(rb, k):
    r = rb.copy()
    for j in r.joints[1:]:
        j.offset = [x * k for x in j.offset]
    r._pack()
    return r


@pytest.mark.parametrize("rb", ROBOTS, ids=ids)
@pytest.mark.parametrize("tool", [None, "pinza", "ventosa", "antorcha", "pistola"])
def test_mallas_validas_y_herramienta_en_el_tcp(rb, tool):
    fn, sig = S._BUILD[rb.analitica]
    assert "".join(j.tipo + j.eje for j in rb.joints) == sig
    P = fn(rb, tool, S.rgb(rb))                                          # sin pasar por el dibujo genérico de respaldo
    for p in P:
        assert np.isfinite(p.v).all() and p.f.max() < len(p.v) == len(p.n) == len(p.c)
        assert np.allclose(np.linalg.norm(p.n, axis=1), 1, atol=1e-3)
        assert -1 <= p.rot < rb.ns and -1 <= p.org < rb.ns
        T = p.v[p.f]; g = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])   # normales del lado de la cara
        assert (np.einsum("ij,ij->i", g, p.n[p.f[:, 0]]) >= -1e-9).all()
    u = rb.tcp / np.linalg.norm(rb.tcp)                                    # la punta dibujada coincide con el TCP que se calcula
    assert P[-1].rot == rb.ns - 1 and (P[-1].v @ u).max() == pytest.approx(np.linalg.norm(rb.tcp), abs=1e-6)


def test_barras_del_paletizador_unen_sus_pasadores():
    rb = ROBOTS[ids.index("paletizador")]; P = S.build(rb); rng = np.random.default_rng(1)
    barras = [p for p in P if p.via is not None]
    assert len(barras) == 3
    for q in rng.uniform(rb.q_min, rb.q_max, (30, rb.n)):
        R, o = rb.frames(q); R, o = R[0], o[0]
        for p, (a, b) in zip(barras, ((1, 2), (1, 2), (2, 3))):            # cada barra es paralela al eslabón a -> b y une v con v
            M = S.pose(p, R, o); v = R[p.via[0]] @ p.via[1]
            assert np.allclose(M[:3, 3], o[a] + v, atol=1e-9)
            assert np.allclose(M[:3, :3] @ rb.off[b] + M[:3, 3], o[b] + v, atol=1e-9)


@pytest.mark.parametrize("rb", ROBOTS, ids=ids)
def test_otras_dimensiones_y_dibujo_generico(rb):
    for r in (library.scale(rb, 0.3), library.scale(rb, 4.0), largo(rb, 1.8), largo(rb, 0.6)):
        fn, _ = S._BUILD[r.analitica]
        assert all(np.isfinite(p.v).all() for p in fn(r, None, S.rgb(r)))
    a, b = S.build(rb), S.build(library.scale(rb, 2.0))
    assert np.allclose(a[0].v * 2, b[0].v, atol=1e-5)
    r = rb.copy(); r.analitica = ""
    P = S.build(r)
    assert len(P) == rb.ns + 1 and all(np.isfinite(p.v).all() for p in P)


def test_color_propio(tmp_path):
    rb = ROBOTS[0].copy(); rb.color = "#112233"
    r = library.load(library.save(rb, str(tmp_path / "r.toml")))
    assert S.rgb(r)[:3] == pytest.approx((0x11 / 255, 0x22 / 255, 0x33 / 255))
    rb.color = "azul"
    with pytest.raises(ValueError, match="color"):
        library.load(library.save(rb, str(tmp_path / "m.toml")))
