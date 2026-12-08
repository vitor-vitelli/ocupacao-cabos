"""Corte do leito em escala (SVG) para a memória de cálculo.

Mesma arrumação do desenho do app (app.js, corte()): cada peça é um cabo (montagem L) ou um
trifólio (T); as maiores vão primeiro e cada uma desce até o ponto mais baixo onde cabe na largura
do leito (mais à esquerda no empate). A camada de uma peça é 1 + a maior camada logo abaixo dela.
"""
from __future__ import annotations

import html
import math

from .modelo import familia_cabo, num, unidades

CORES = {"MT": "#c00000", "BT": "#e69138", "CT": "#3d85c6", "INST": "#6aa84f", "REDE": "#46bdc6"}
NOMES = {"MT": "Média tensão", "BT": "Baixa tensão / força", "CT": "Controle", "INST": "Instrumentação", "REDE": "Rede"}
PEND = "#C62828"
EPS = 1e-6


def _fam(aplicacao, tipos) -> str:
    a = str(aplicacao or "").upper()
    if a.startswith("MT"):
        return "MT"
    f = familia_cabo(a, tipos)
    return {"CONTROLE": "CT", "INST": "INST", "REDE": "REDE"}.get(f, "BT")


def _pecas(u, proj, res) -> list[dict]:
    tipos = proj["premissas"].get("tipos_cabo") or []
    por_tag = {c["tag"]: c for c in proj["cabos"]}
    pecas = []
    for tag in u.get("cabos") or []:
        c, r = por_tag.get(tag, {}), res["cabos"].get(tag, {})
        d = num(r.get("d_externo"))
        if not d:
            continue
        n = max(1, round(num(c.get("n_cabos"), 1) or 1))
        f_mt = 2 if str(c.get("aplicacao") or "").upper().startswith("MT") else 1
        fam = _fam(c.get("aplicacao"), tipos)
        if str(c.get("montagem") or "L").upper() == "T" and n > 1:
            for i in range(0, n, 3):
                k = min(3, n - i)
                pecas.append(dict(tag=tag, d=d, k=k, tri=True, w=(2 * d if k == 3 else k * d) * f_mt,
                                  h=d * 1.866 if k == 3 else d, fam=fam))
        else:
            pecas += [dict(tag=tag, d=d, k=1, tri=False, w=d * f_mt, h=d, fam=fam) for _ in range(n)]
    return pecas


def arrumar(pecas: list[dict], largura: float) -> None:
    """Posiciona as peças (x, y0 a partir do fundo, cam) por gravidade."""
    pecas.sort(key=lambda p: (-p["h"], -p["w"]))
    larg = max([largura] + [p["w"] for p in pecas])
    perfil = [dict(x0=0.0, x1=larg, y=0.0, cam=0)]

    def sob(x, w):
        return [s for s in perfil if s["x0"] < x + w - EPS and s["x1"] > x + EPS]

    for p in pecas:
        lim = max(largura, p["w"])
        cands = sorted({0.0, *(s["x0"] for s in perfil), *(s["x1"] - p["w"] for s in perfil)})
        melhor = None
        for x in cands:
            if x < -EPS or x + p["w"] > lim + EPS:
                continue
            y = max(s["y"] for s in sob(x, p["w"]))
            if melhor is None or y < melhor[1] - EPS or (abs(y - melhor[1]) <= EPS and x < melhor[0]):
                melhor = (x, y)
        p["x"], p["y0"] = max(0.0, melhor[0]), melhor[1]
        p["cam"] = 1 + max([0] + [s["cam"] for s in sob(p["x"], p["w"]) if s["y"] >= p["y0"] - EPS])
        x1, novo = p["x"] + p["w"], []
        for s in perfil:
            if s["x1"] <= p["x"] + EPS or s["x0"] >= x1 - EPS:
                novo.append(s)
                continue
            if s["x0"] < p["x"]:
                novo.append(dict(s, x1=p["x"]))
            if s["x1"] > x1:
                novo.append(dict(s, x0=x1))
        novo.append(dict(x0=p["x"], x1=x1, y=p["y0"] + p["h"], cam=p["cam"]))
        perfil = sorted(novo, key=lambda s: s["x0"])


def svg(u: dict, proj: dict, res: dict, largura_px: float = 620) -> str | None:
    """SVG do corte de uma unidade de leito (None se não houver o que desenhar)."""
    W = num(u.get("largura"), 0) or 0
    if u.get("tipo") != "leito" or not W:
        return None
    pecas = _pecas(u, proj, res)
    if not pecas:
        return None
    arrumar(pecas, W)
    tr = next((t for t in proj["trechos"] if t["id"] == u.get("trecho")), {})
    ov = (unidades(proj).get(u.get("id")) or {}).get("ov_camadas")   # sobreposição do trecho/compartimento
    cam_adm = max(1, round(ov or num(proj["premissas"].get("camadas"), 1) or 1))
    larg = max([W] + [p["w"] for p in pecas])
    n_cam = max(p["cam"] for p in pecas)
    pilha = max(p["y0"] + p["h"] for p in pecas)
    alt = num(tr.get("altura"), 0) or 0
    Ht = alt if alt > 0 else max(pilha * 1.15, W * 0.15)
    topo = max(Ht, pilha) * 1.06

    # escala fixa em px: desenho com largura_px; altura limitada para leitos baixos e largos
    esq, dir_, cima, baixo = 34.0, 10.0, 8.0, 8.0
    s = (largura_px - esq - dir_) / larg
    s = min(s, 260 / topo)
    larg_px = larg * s
    alt_px = topo * s
    fams = sorted({p["fam"] for p in pecas}, key=list(CORES).index)
    leg_h = 20.0
    Wt, Ht_px = esq + larg_px + dir_, cima + alt_px + baixo + leg_h
    base = cima + alt_px     # y do fundo do leito

    def X(x):
        return esq + x * s

    def Y(y):
        return base - y * s

    e = []
    for p in pecas:
        d, fora = p["d"], p["cam"] > cam_adm
        r = d / 2 * s
        cor = CORES[p["fam"]]
        borda = f'stroke="{PEND}" stroke-width="1.6"' if fora else 'stroke="#ffffff" stroke-width="0.6"'
        yc = p["y0"] + d / 2
        cs = [(p["x"] + d / 2, yc)]
        if p["tri"]:
            if p["k"] >= 2:
                cs.append((p["x"] + 1.5 * d, yc))
            if p["k"] == 3:
                cs.append((p["x"] + d, yc + d * 0.866))
        for cx, cy in cs:
            e.append(f'<circle cx="{X(cx):.2f}" cy="{Y(cy):.2f}" r="{r:.2f}" fill="{cor}" fill-opacity="0.8" {borda}/>')
    for k in range(1, n_cam + 1):
        ps = [p for p in pecas if p["cam"] == k]
        ym = sum(p["y0"] + p["h"] / 2 for p in ps) / len(ps)
        e.append(f'<text x="{esq - 5:.1f}" y="{Y(ym) + 3.5:.1f}" text-anchor="end" font-family="Helvetica" font-size="10" '
                 f'fill="{PEND if k > cam_adm else "#545E63"}">{k}ª</text>')
    e.append(f'<path d="M{X(0):.2f} {Y(Ht):.2f} V{base:.2f} H{X(W):.2f} V{Y(Ht):.2f}" fill="none" stroke="#1F2427" '
             f'stroke-width="2" stroke-linejoin="miter"/>')
    # legenda das famílias + largura
    xl, yl = esq, Ht_px - 6
    for f in fams:
        e.append(f'<rect x="{xl:.1f}" y="{yl - 8:.1f}" width="9" height="9" fill="{CORES[f]}" fill-opacity="0.8"/>')
        e.append(f'<text x="{xl + 13:.1f}" y="{yl:.1f}" font-family="Helvetica" font-size="9" fill="#1F2427">'
                 f'{html.escape(NOMES[f])}</text>')
        xl += 18 + 5.2 * len(NOMES[f])
    e.append(f'<text x="{Wt - dir_:.1f}" y="{yl:.1f}" text-anchor="end" font-family="Helvetica" font-size="9" fill="#545E63">'
             f'Largura {W:.0f} mm · {n_cam} camada{"s" if n_cam > 1 else ""} (admitidas: {cam_adm})</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{Wt:.0f}" height="{Ht_px:.0f}" viewBox="0 0 {Wt:.2f} {Ht_px:.2f}">'
            f'<rect width="100%" height="100%" fill="#F7F8F7"/>' + "".join(e) + "</svg>")


def png(svg_txt: str, dpi: int = 200) -> tuple[bytes, int, int]:
    """SVG -> PNG (bytes, largura e altura em pt do SVG)."""
    import pymupdf
    doc = pymupdf.open(stream=svg_txt.encode("utf-8"), filetype="svg")
    pg = doc[0]
    w, h = pg.rect.width, pg.rect.height
    dados = pg.get_pixmap(dpi=dpi, alpha=False).tobytes("png")
    doc.close()
    return dados, math.ceil(w), math.ceil(h)
