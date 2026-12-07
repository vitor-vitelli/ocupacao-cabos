"""
Geometria dos elementos IFC: malhas (para o visualizador 3D, em GLB) e dimensões
aproximadas por caixa orientada (fallback quando faltam portas ou propriedades).
Todas as coordenadas em METROS.
"""
from __future__ import annotations

import multiprocessing

import numpy as np


def malhas(f, entidades) -> dict:
    """guid -> (vértices Nx3 [m], faces Mx3). Elementos sem geometria são ignorados."""
    import ifcopenshell.geom

    if not entidades:
        return {}
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    out = {}
    it = ifcopenshell.geom.iterator(s, f, max(1, multiprocessing.cpu_count() - 1), include=list(entidades))
    if not it.initialize():
        return out
    while True:
        sh = it.get()
        v = np.asarray(sh.geometry.verts, dtype=np.float64).reshape(-1, 3)
        fc = np.asarray(sh.geometry.faces, dtype=np.int64).reshape(-1, 3)
        if len(v) and len(fc):
            if sh.guid in out:  # mais de uma representação: concatena
                v0, f0 = out[sh.guid]
                out[sh.guid] = (np.vstack([v0, v]), np.vstack([f0, fc + len(v0)]))
            else:
                out[sh.guid] = (v, fc)
        if not it.next():
            break
    return out


def caixa_orientada(v: np.ndarray) -> dict:
    """Caixa orientada por PCA: eixo principal, extensões ordenadas (maior primeiro) e extremidades do eixo."""
    c = v.mean(axis=0)
    x = v - c
    if len(v) < 3:
        return {"centro": c, "eixo": np.array([1.0, 0, 0]), "ext": np.zeros(3), "pontas": [c, c]}
    w, vec = np.linalg.eigh(np.cov(x.T))
    ordem = np.argsort(w)[::-1]
    vec = vec[:, ordem]
    proj = x @ vec
    mn, mx = proj.min(axis=0), proj.max(axis=0)
    ext = mx - mn
    meio = (mn + mx) / 2
    centro = c + vec @ meio
    eixo = vec[:, 0]
    return {"centro": centro, "eixo": eixo, "ext": ext,
            "pontas": [centro - eixo * ext[0] / 2, centro + eixo * ext[0] / 2]}


def exportar_glb(mlh: dict, caminho: str, offset=None) -> list:
    """Grava um GLB com um nó por elemento (nome do nó = GlobalId). Retorna o offset aplicado [m]."""
    import trimesh

    if not mlh:
        return [0.0, 0.0, 0.0]
    if offset is None:
        todos = np.vstack([v for v, _ in mlh.values()])
        offset = (todos.min(axis=0) + todos.max(axis=0)) / 2      # recentra: evita perda de precisão em float32
    offset = np.asarray(offset, dtype=np.float64)
    cena = trimesh.Scene()
    for guid, (v, fc) in mlh.items():
        m = trimesh.Trimesh(vertices=(v - offset), faces=fc, process=False)
        cena.add_geometry(m, geom_name=guid, node_name=guid)
    dados = cena.export(file_type="glb")
    with open(caminho, "wb") as fp:
        fp.write(dados)
    return offset.tolist()
