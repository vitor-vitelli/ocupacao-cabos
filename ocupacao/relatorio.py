"""
Relatórios de ocupação: Excel (tabelas) e memória de cálculo em PDF e Word.
O PDF (PyMuPDF Story) e o Word (.docx) saem dos mesmos blocos de conteúdo (memoria_blocos).
"""
from __future__ import annotations

import datetime
import html

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

VERDE, VERMELHO, CINZA = "C6EFCE", "FFC7CE", "EDEDED"


def _pct(x):
    return round(x * 100, 2) if isinstance(x, (int, float)) else None


def _r(x, n=2):
    return round(x, n) if isinstance(x, (int, float)) else x


def linhas_unidades(proj, res):
    ordem = {t["id"]: i for i, t in enumerate(proj["trechos"])}
    us = sorted(res["unidades"].values(), key=lambda u: (u["tipo"] != "leito", ordem.get(u["trecho"], 0), u["id"]))
    out = []
    for u in us:
        if u["tipo"] == "eletroduto":
            out.append({"Trecho": u["id"], "Tipo": "Eletroduto", "Aplicação": u["aplicacao"],
                        "Dimensão": u.get("diametro_pol") or (f'{u["diametro_mm"]:.0f} mm' if u.get("diametro_mm") else ""),
                        "Comprimento [m]": _r(u["comprimento"]), "Nº cabos": u["n_cabos"],
                        "Ocupação": _r(u.get("ocupacao_mm2")), "Unid.": "mm²", "Ocupação [%]": _pct(u.get("ocupacao_pct")),
                        "Reserva [%]": _pct(u.get("reserva_pct")), "Camadas": None, "Carga [kg/m]": _r(u.get("carga_kg_m"), 3),
                        "Carga [%]": None, "Vol. comb. [dm³/m]": _r(u.get("vol_comb"), 3),
                        "St. ocupação": u.get("st_ocupacao"), "St. carga": None, "St. volume": None, "Status": u["status"]})
        else:
            out.append({"Trecho": u["id"], "Tipo": "Leito", "Aplicação": u["aplicacao"],
                        "Dimensão": f'{u["largura"]:.0f} mm' if u.get("largura") else "",
                        "Comprimento [m]": _r(u["comprimento"]), "Nº cabos": u["n_cabos"],
                        "Ocupação": _r(u.get("ocupacao_mm")), "Unid.": "mm", "Ocupação [%]": _pct(u.get("ocupacao_pct")),
                        "Reserva [%]": _pct(u.get("reserva_pct")), "Camadas": u.get("camadas_necessarias"),
                        "Carga [kg/m]": _r(u.get("carga_kg_m"), 3), "Carga [%]": _pct(u.get("carga_pct")),
                        "Vol. comb. [dm³/m]": _r(u.get("vol_comb"), 3),
                        "St. ocupação": u.get("st_geral_ocupacao") if u["n_cabos"] else "-",
                        "St. carga": u.get("st_geral_carga") if u["n_cabos"] else "-",
                        "St. volume": u.get("st_geral_vol") if u["n_cabos"] else "-", "Status": u["status"]})
    return out


def linhas_cabos(proj, res):
    out = []
    for c in proj["cabos"]:
        r = res["cabos"].get(c["tag"], {})
        out.append({"Tag": c["tag"], "Aplicação": c.get("aplicacao"), "Seção [mm²]": c.get("secao"),
                    "Nº cabos": c.get("n_cabos"), "Nº cond./pares": c.get("n_condutores"), "Montagem": c.get("montagem"),
                    "Marca / referência": r.get("referencia"), "Ø condutor [mm]": r.get("d_condutor"), "Ø externo [mm]": r.get("d_externo"),
                    "Largura ocupada [mm]": _r(r.get("largura_mm")), "kg/km": r.get("peso_kg_km"),
                    "kg/m circuito": _r(r.get("kg_m"), 3), "Vol. comb. [dm³/m]": _r(r.get("vol_comb"), 4),
                    "Rota": " > ".join(r.get("rota", [])), "Comprimento circuito [m]": r.get("comprimento_circuito"),
                    "Comprimento cabos [m]": r.get("comprimento_cabos"),
                    "Pendências": "; ".join(filter(None, [r.get("erro"), ("Não encontrados: " + ", ".join(r["pendentes"])) if r.get("pendentes") else None,
                                                           ("Segregação: " + ", ".join(r["segregacao"])) if r.get("segregacao") else None]))})
    return out


def _tabela(ws, linha, cab, dados, larg=None):
    borda = Border(*(Side(style="thin", color="999999"),) * 4)
    for j, h in enumerate(cab, 1):
        c = ws.cell(linha, j, h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        c.border = borda
    for i, d in enumerate(dados, linha + 1):
        for j, h in enumerate(cab, 1):
            c = ws.cell(i, j, d.get(h))
            c.border = borda
    for j, h in enumerate(cab, 1):
        ws.column_dimensions[get_column_letter(j)].width = (larg or {}).get(h, max(10, min(40, len(h) + 2)))
    return linha + len(dados) + 1


def _cores_status(ws, rng):
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"OK"'], fill=PatternFill("solid", fgColor=VERDE)))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"PEND"'], fill=PatternFill("solid", fgColor=VERMELHO)))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"SEM CABOS"'], fill=PatternFill("solid", fgColor=CINZA)))


def excel(proj, res, caminho):
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    info = proj.get("info", {})
    pr = proj["premissas"]
    ws["A1"] = "ANÁLISE DE OCUPAÇÃO DE LEITOS E ELETRODUTOS"
    ws["A1"].font = Font(bold=True, size=14)
    meta = [("Projeto", proj["nome"]), ("Documento", info.get("documento")), ("Revisão", info.get("revisao")),
            ("Data", datetime.date.today().strftime("%d/%m/%Y")), ("Modo de cálculo", pr.get("modo")),
            ("Reserva mínima leito", pr.get("reserva_leito")), ("Nº de camadas", pr.get("camadas")),
            ("Carga admissível [kg/m/100 mm]", pr.get("kg_m_100mm")), ("Vol. combustível máx. [dm³/m]", pr.get("vol_comb_max")),
            ("Reserva mínima eletroduto", pr.get("reserva_eletroduto"))]
    for i, (k, v) in enumerate(meta, 3):
        ws.cell(i, 1, k).font = Font(bold=True)
        ws.cell(i, 2, v)
    lin = 3 + len(meta) + 1
    dados = linhas_unidades(proj, res)
    cab = list(dados[0].keys()) if dados else ["Trecho"]
    fim = _tabela(ws, lin, cab, dados, {"Trecho": 28})
    if dados:
        col = get_column_letter(len(cab))
        _cores_status(ws, f"{get_column_letter(cab.index('St. ocupação') + 1)}{lin + 1}:{col}{fim}")
    ws.freeze_panes = ws.cell(lin + 1, 2)

    ws2 = wb.create_sheet("Cabos")
    dc = linhas_cabos(proj, res)
    if dc:
        _tabela(ws2, 1, list(dc[0].keys()), dc, {"Tag": 20, "Rota": 60, "Pendências": 40})
        ws2.freeze_panes = "B2"

    ws3 = wb.create_sheet("Detalhe por trecho")
    lin = 1
    por_tag = {c["tag"]: c for c in proj["cabos"]}
    for u in res["unidades"].values():
        if not u["n_cabos"]:
            continue
        ws3.cell(lin, 1, f'TRECHO {u["id"]}').font = Font(bold=True, size=12)
        resumo = (f'{u["tipo"].upper()} | aplicação {u["aplicacao"] or "-"} | '
                  + (f'largura {u["largura"]:.0f} mm | ocupação {_r(u.get("ocupacao_mm"))} mm ({_pct(u.get("ocupacao_pct"))} %) | '
                     f'carga {_r(u.get("carga_kg_m"), 3)} kg/m ({_pct(u.get("carga_pct"))} %) | vol. {_r(u.get("vol_comb"), 3)} dm³/m'
                     if u["tipo"] == "leito" else
                     f'diâmetro {u.get("diametro_pol") or u.get("diametro_mm")} | ocupação {_r(u.get("ocupacao_mm2"))} mm² ({_pct(u.get("ocupacao_pct"))} %)')
                  + f' | STATUS {u["status"]}')
        ws3.cell(lin + 1, 1, resumo)
        linhas = []
        for tag in u["cabos"]:
            r = res["cabos"].get(tag, {})
            c = por_tag.get(tag, {})
            linhas.append({"Tag": tag, "Aplicação": c.get("aplicacao"), "Seção [mm²]": c.get("secao"),
                           "Nº cabos": c.get("n_cabos"), "Nº cond./pares": c.get("n_condutores"),
                           "Ø condutor": r.get("d_condutor"), "Ø externo": r.get("d_externo"), "Montagem": c.get("montagem"),
                           ("Largura [mm]" if u["tipo"] == "leito" else "Área [mm²]"): _r(r.get("largura_mm") if u["tipo"] == "leito" else r.get("area_mm2")),
                           "kg/km": r.get("peso_kg_km"), "kg/m": _r(r.get("kg_m"), 3), "Vol. [dm³/m]": _r(r.get("vol_comb"), 4)})
        lin = _tabela(ws3, lin + 2, list(linhas[0].keys()), linhas, {"Tag": 22}) + 2
    wb.save(caminho)
    return caminho


# --------------------------------------------------------------------------
# Memória de cálculo (HTML -> PDF)
# --------------------------------------------------------------------------
CSS = """
body { font-family: sans-serif; font-size: 9pt; color: #111; }
h1 { font-size: 16pt; margin: 0 0 4pt 0; }
h2 { font-size: 12pt; margin: 14pt 0 4pt 0; color: #1f3864; border-bottom: 1px solid #1f3864; }
h3 { font-size: 10pt; margin: 10pt 0 3pt 0; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 6pt 0; }
th { color: #1f3864; font-size: 7.5pt; font-weight: bold; padding: 2pt; border: 1px solid #7f7f7f; }
td { font-size: 7.5pt; padding: 2pt; border: 1px solid #a6a6a6; text-align: center; }
td.e { text-align: left; }
.ok { color: #1e7b34; font-weight: bold; }
.pend { color: #c00000; font-weight: bold; }
.sem { color: #7f7f7f; }
p { margin: 2pt 0; }
.meta td { text-align: left; border: none; font-size: 9pt; }
"""


def _cls(st):
    return {"OK": "ok", "PEND": "pend", "SEM CABOS": "sem"}.get(st, "")


def _fmt(v, n=2):
    if v is None or v == "":
        return "-"
    if isinstance(v, float):
        return f"{v:.{n}f}".replace(".", ",")
    return html.escape(str(v))


def _txt(v, n=2):
    if v is None or v == "":
        return "-"
    if isinstance(v, float):
        return f"{v:.{n}f}".replace(".", ",")
    return str(v)


def memoria_blocos(proj, res) -> list:
    """Conteúdo da memória de cálculo, neutro de formato (vira HTML/PDF e Word).
    Blocos: ("h1", txt) ("meta", [[(rótulo, valor), ...], ...]) ("h2", txt) ("h3", txt, status)
            ("p", [(txt, negrito), ...]) ("tabela", [cabeçalhos], [[(txt, classe), ...], ...])
    classe: "e" (alinhado à esquerda), "ok" / "pend" / "sem" (status) ou ""."""
    info = proj.get("info", {})
    pr = proj["premissas"]
    b = [("h1", "MEMÓRIA DE CÁLCULO — OCUPAÇÃO DE LEITOS E ELETRODUTOS"),
         ("meta", [[("Projeto", proj["nome"]), ("Documento", info.get("documento") or "-")],
                   [("Título", info.get("titulo") or "-"), ("Revisão", str(info.get("revisao") or "-"))],
                   [("Cliente", info.get("cliente") or "-"), ("Data", f"{datetime.date.today():%d/%m/%Y}")]])]
    n = [0]

    def sec(titulo):
        n[0] += 1
        b.append(("h2", f"{n[0]} {titulo}"))

    def st(v):
        return (_txt(v), _cls(v))

    if info.get("objetivo"):
        sec("OBJETIVO")
        b.append(("p", [(info["objetivo"], False)]))
    sec("PREMISSAS")
    b.append(("tabela", ["Reserva mínima (leito)", "Nº de camadas", "Carga admissível [kg/m por 100 mm]",
                         "Vol. combustível máx. [dm³/m]", "Reserva mínima (eletroduto)", "Modo"],
              [[(f"{_txt(_pct(pr.get('reserva_leito')))} %", ""), (_txt(pr.get("camadas")), ""),
                (_txt(pr.get("kg_m_100mm")), ""), (_txt(pr.get("vol_comb_max")), ""),
                (f"{_txt(_pct(pr.get('reserva_eletroduto')))} %", ""), (str(pr.get("modo", "")), "")]]))
    sec("CRITÉRIOS DE CÁLCULO")
    b += [("p", [("Largura ocupada por circuito: ", True),
                 ("instalação linear = nº de cabos × diâmetro externo; trifólio = (n − n/3) × diâmetro (três cabos ocupam "
                  "dois diâmetros). Circuitos de média tensão consideram o dobro (espaçamento de um diâmetro entre circuitos) "
                  "e o trecho de MT recebe 40 mm adicionais.", False)]),
          ("p", [("Ocupação do leito: ", True),
                 ("soma das larguras ÷ (largura do leito × nº de camadas). Atende se ≤ 100 % e se a reserva livre for ≥ à "
                  "reserva mínima.", False)]),
          ("p", [("Carga: ", True),
                 ("soma dos pesos dos cabos [kg/m] + peso próprio do leito, comparada à carga admissível (kg/m por 100 mm × "
                  "largura/100). Verifica-se também que, se o espaço livre fosse ocupado, a carga continuaria admissível.", False)]),
          ("p", [("Volume de material combustível: ", True),
                 ("(área externa − área dos condutores) × 1 m, somado por trecho, comparado ao limite; exigido quando o leito "
                  "tem mais de uma camada.", False)]),
          ("p", [("Eletrodutos: ", True),
                 ("soma das áreas externas dos cabos ÷ área do eletroduto; atende se a reserva livre for ≥ à mínima"
                  + (" (modo corrigido: limites da NBR 5410 — 53 %, 31 % e 40 % para 1, 2 e 3 ou mais cabos)."
                     if pr.get("modo") == "corrigido" else "."), False)])]
    ms = ((proj.get("ifc") or {}).get("modelos") or [])
    if ms:
        b.append(("p", [("Modelo(s) IFC: ", True), (", ".join(m.get("nome") or m["id"] for m in ms) + ".", False)]))
    sec("RESUMO DA OCUPAÇÃO")
    rs = res["resumo"]
    b.append(("p", [(f"{rs['n_unidades']} trechos/compartimentos analisados — {rs['unidades_ok']} OK, "
                     f"{rs['unidades_pend']} pendentes, {rs['unidades_sem_cabos']} sem cabos. {rs['n_cabos']} cabos.", False)]))
    linhas = []
    for d in linhas_unidades(proj, res):
        linhas.append([(d["Trecho"], "e"), (d["Tipo"], ""), (d["Dimensão"], ""), (_txt(d["Nº cabos"]), ""),
                       (f"{_txt(d['Ocupação'])} {d['Unid.'] if d['Ocupação'] is not None else ''}".strip(), ""),
                       (_txt(d["Ocupação [%]"]), ""), (_txt(d["Reserva [%]"]), ""), (_txt(d["Carga [kg/m]"], 3), ""),
                       (_txt(d["Carga [%]"]), ""), (_txt(d["Vol. comb. [dm³/m]"], 3), ""),
                       *(st(d[k]) for k in ("St. ocupação", "St. carga", "St. volume", "Status"))])
    b.append(("tabela", ["Trecho", "Tipo", "Dimensão", "Nº cabos", "Ocupação", "Ocupação [%]", "Reserva [%]",
                         "Carga [kg/m]", "Carga [%]", "Vol. comb.", "St. ocup.", "St. carga", "St. vol.", "Status"], linhas))

    sec("MEMÓRIA POR TRECHO")
    por_tag = {c["tag"]: c for c in proj["cabos"]}
    for u in res["unidades"].values():
        if not u["n_cabos"]:
            continue
        b.append(("h3", u["id"], u["status"]))
        if u["tipo"] == "leito":
            b.append(("tabela", ["Aplicação", "Largura [mm]", "Comprimento [m]", "Ocupação [mm]", "Ocupação [%]",
                                 "Reserva [%]", "Camadas nec.", "Carga cabos+leito [kg/m]", "Carga [%]", "Vol. comb. [dm³/m]"],
                      [[(u["aplicacao"] or "-", ""), (_txt(u["largura"], 0), ""), (_txt(u["comprimento"]), ""),
                        (_txt(u.get("ocupacao_mm")), ""), (_txt(_pct(u.get("ocupacao_pct"))), ""),
                        (_txt(_pct(u.get("reserva_pct"))), ""), (_txt(u.get("camadas_necessarias")), ""),
                        (_txt(u.get("carga_kg_m"), 3), ""), (_txt(_pct(u.get("carga_pct"))), ""),
                        (_txt(u.get("vol_comb"), 3), "")]]))
        else:
            b.append(("tabela", ["Aplicação", "Diâmetro", "Comprimento [m]", "Ocupação [mm²]", "Ocupação [%]",
                                 "Reserva [%]", "Carga [kg/m]"],
                      [[(u["aplicacao"] or "-", ""), (f"{u.get('diametro_pol') or ''} {_txt(u.get('diametro_mm'), 0)} mm".strip(), ""),
                        (_txt(u["comprimento"]), ""), (_txt(u.get("ocupacao_mm2")), ""),
                        (_txt(_pct(u.get("ocupacao_pct"))), ""), (_txt(_pct(u.get("reserva_pct"))), ""),
                        (_txt(u.get("carga_kg_m"), 3), "")]]))
        linhas = []
        for tag in u["cabos"]:
            r = res["cabos"].get(tag, {})
            c = por_tag.get(tag, {})
            linhas.append([(tag, "e"), (str(c.get("aplicacao") or ""), ""), (_txt(c.get("secao")), ""),
                           (_txt(c.get("n_cabos")), ""), (_txt(c.get("n_condutores")), ""), (_txt(r.get("d_condutor")), ""),
                           (_txt(r.get("d_externo")), ""), (str(c.get("montagem") or ""), ""),
                           (_txt(r.get("largura_mm") if u["tipo"] == "leito" else r.get("area_mm2")), ""),
                           (_txt(r.get("peso_kg_km")), ""), (_txt(r.get("kg_m"), 3), ""), (_txt(r.get("vol_comb"), 4), "")])
        b.append(("tabela", ["Tag", "Aplicação", "Seção [mm²]", "Nº cabos", "Nº cond./pares", "Ø cond. [mm]", "Ø ext. [mm]",
                             "Montagem", "Largura [mm]" if u["tipo"] == "leito" else "Área [mm²]", "kg/km", "kg/m",
                             "Vol. [dm³/m]"], linhas))
    return b


def memoria_html(proj, res) -> str:
    e = html.escape
    h = []
    for bl in memoria_blocos(proj, res):
        k = bl[0]
        if k == "h1":
            h.append(f"<h1>{e(bl[1])}</h1>")
        elif k == "h2":
            h.append(f"<h2>{e(bl[1])}</h2>")
        elif k == "h3":
            h.append(f"<h3>{e(bl[1])} — <span class='{_cls(bl[2])}'>{e(bl[2])}</span></h3>")
        elif k == "meta":
            h.append("<table class='meta'>" + "".join(
                "<tr>" + "".join(f"<td><b>{e(r)}:</b> {e(v)}</td>" for r, v in lin) + "</tr>" for lin in bl[1]) + "</table>")
        elif k == "p":
            h.append("<p>" + "".join(f"<b>{e(t)}</b>" if bold else e(t) for t, bold in bl[1]) + "</p>")
        elif k == "tabela":
            h.append("<table><tr>" + "".join(f"<th>{e(c)}</th>" for c in bl[1]) + "</tr>" + "".join(
                "<tr>" + "".join(f"<td class='{cl}'>{e(t)}</td>" if cl else f"<td>{e(t)}</td>" for t, cl in lin) + "</tr>"
                for lin in bl[2]) + "</table>")
    return "".join(h)


# --------------------------------------------------------------------------
# Memória de cálculo em Word (.docx) — WordprocessingML escrito direto, sem dependências
# --------------------------------------------------------------------------
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' \
     'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_COR_ST = {"ok": ("1E7B34", "E2F0E5"), "pend": ("C00000", "FBE3E3"), "sem": ("7F7F7F", None)}


def _x(s) -> str:
    return html.escape(str(s), quote=False)


def _run(t, bold=False, cor=None, tam=None) -> str:
    rpr = ("<w:b/>" if bold else "") + (f'<w:color w:val="{cor}"/>' if cor else "") + \
          (f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>' if tam else "")
    return f'<w:r>{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{_x(t)}</w:t></w:r>'


def _par(runs: str, estilo=None, alinh=None, keep=False) -> str:
    ppr = (f'<w:pStyle w:val="{estilo}"/>' if estilo else "") + ("<w:keepNext/>" if keep else "") + \
          (f'<w:jc w:val="{alinh}"/>' if alinh else "")
    return f'<w:p>{f"<w:pPr>{ppr}</w:pPr>" if ppr else ""}{runs}</w:p>'


def _tabela_docx(cab, linhas, largura_total=15398) -> str:
    n = len(cab)
    larg = [largura_total // n] * n
    if n > 6:   # primeira coluna (trecho / tag) mais larga
        larg = [int(largura_total * 0.16)] + [int(largura_total * 0.84 / (n - 1))] * (n - 1)
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in larg)

    def cel(t, w, cl="", cab=False):
        cor, fundo = _COR_ST.get(cl, (None, None))
        if cab:
            fundo = "D2D8D4"
        sh = f'<w:shd w:val="clear" w:color="auto" w:fill="{fundo}"/>' if fundo else ""
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{sh}</w:tcPr>'
                + _par(_run(t, bold=cab or cl in ("ok", "pend"), cor=cor, tam=14),
                       estilo="Tabela", alinh="left" if cl == "e" else "center") + "</w:tc>")

    borda = "".join(f'<w:{b} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>'
                    for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = [f'<w:tbl><w:tblPr><w:tblW w:w="{largura_total}" w:type="dxa"/><w:tblBorders>{borda}</w:tblBorders>'
           f'<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="57" w:type="dxa"/><w:right w:w="57" w:type="dxa"/>'
           f'</w:tblCellMar></w:tblPr><w:tblGrid>{grid}</w:tblGrid>',
           '<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' + "".join(cel(c, w, cab=True) for c, w in zip(cab, larg)) + "</w:tr>"]
    for lin in linhas:
        xml.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(cel(t, w, cl) for (t, cl), w in zip(lin, larg)) + "</w:tr>")
    xml.append("</w:tbl>")
    return "".join(xml) + _par("", estilo="Tabela")


def docx(proj, res, caminho):
    import zipfile

    corpo = []
    for bl in memoria_blocos(proj, res):
        k = bl[0]
        if k == "h1":
            corpo.append(_par(_run(bl[1]), estilo="Title"))
        elif k == "h2":
            corpo.append(_par(_run(bl[1]), estilo="Heading1", keep=True))
        elif k == "h3":
            cor, _ = _COR_ST.get(_cls(bl[2]), (None, None))
            corpo.append(_par(_run(f"{bl[1]} — ") + _run(bl[2], bold=True, cor=cor), estilo="Heading2", keep=True))
        elif k == "meta":
            for lin in bl[1]:
                corpo.append(_par("".join(_run(f"{r}: ", bold=True) + _run(v) + _run("     ") for r, v in lin)))
        elif k == "p":
            corpo.append(_par("".join(_run(t, bold=bold) for t, bold in bl[1]), alinh="both"))
        elif k == "tabela":
            corpo.append(_tabela_docx(bl[1], bl[2]))
    info = proj.get("info", {})
    # A4 paisagem, margens de 2 cm; cabeçalho com projeto/documento e rodapé "Folha X de Y"
    sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rIdCab"/><w:footerReference w:type="default" r:id="rIdRod"/>'
            '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
            '<w:pgMar w:top="1021" w:right="720" w:bottom="1021" w:left="720" w:header="454" w:footer="454" w:gutter="0"/></w:sectPr>')
    documento = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_W}><w:body>'
                 + "".join(corpo) + sect + "</w:body></w:document>")
    cab_txt = f"{proj['nome']}   {info.get('documento') or ''}   Rev. {info.get('revisao') or ''}".strip()
    cabecalho = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {_W}>'
                 + _par(_run(cab_txt, cor="545E63", tam=16)) + "</w:hdr>")

    def campo(c):
        return (f'<w:r><w:rPr><w:color w:val="545E63"/><w:sz w:val="16"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r>'
                f'<w:r><w:rPr><w:color w:val="545E63"/><w:sz w:val="16"/></w:rPr><w:instrText xml:space="preserve"> {c} </w:instrText></w:r>'
                f'<w:r><w:rPr><w:color w:val="545E63"/><w:sz w:val="16"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r>'
                f'<w:r><w:rPr><w:color w:val="545E63"/><w:sz w:val="16"/></w:rPr><w:t>1</w:t></w:r>'
                f'<w:r><w:rPr><w:color w:val="545E63"/><w:sz w:val="16"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r>')
    rodape = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {_W}>'
              + _par(_run("Folha ", cor="545E63", tam=16) + campo("PAGE") + _run(" de ", cor="545E63", tam=16)
                     + campo("NUMPAGES"), alinh="right") + "</w:ftr>")
    estilos = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {_W}>'
               '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>'
               '<w:sz w:val="18"/><w:szCs w:val="18"/><w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>'
               '<w:pPrDefault><w:pPr><w:spacing w:after="60" w:line="252" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
               '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
               '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:qFormat/>'
               '<w:pPr><w:spacing w:after="120"/></w:pPr><w:rPr><w:b/><w:sz w:val="30"/><w:szCs w:val="30"/></w:rPr></w:style>'
               '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
               '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="80"/>'
               '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="1F3864"/></w:pBdr><w:outlineLvl w:val="0"/></w:pPr>'
               '<w:rPr><w:b/><w:color w:val="1F3864"/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr></w:style>'
               '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>'
               '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/>'
               '<w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>'
               '<w:style w:type="paragraph" w:customStyle="1" w:styleId="Tabela"><w:name w:val="Tabela"/><w:basedOn w:val="Normal"/>'
               '<w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
               '<w:rPr><w:sz w:val="14"/><w:szCs w:val="14"/></w:rPr></w:style></w:styles>')
    tipos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
             '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
             '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
             '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '</Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rIdEst" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '<Relationship Id="rIdCab" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
                '<Relationship Id="rIdRod" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
                '</Relationships>')
    agora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_x("Memória de cálculo — " + proj["nome"])}</dc:title><dc:creator>Ocupação de Cabos</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{agora}</dcterms:created>'
            f'<dcterms:modified xsi:type="dcterms:W3CDTF">{agora}</dcterms:modified></cp:coreProperties>')
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipos)
        z.writestr("_rels/.rels", rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("word/document.xml", documento)
        z.writestr("word/styles.xml", estilos)
        z.writestr("word/header1.xml", cabecalho)
        z.writestr("word/footer1.xml", rodape)
        z.writestr("word/_rels/document.xml.rels", doc_rels)
    return caminho


def pdf(proj, res, caminho):
    import pymupdf

    corpo = memoria_html(proj, res)
    pagina = pymupdf.paper_rect("a4")
    area = pagina + (36, 48, -36, -40)
    story = pymupdf.Story(html=corpo, user_css=CSS)
    w = pymupdf.DocumentWriter(caminho)
    mais = 1
    while mais:
        dev = w.begin_page(pagina)
        mais, _ = story.place(area)
        story.draw(dev)
        w.end_page()
    w.close()
    # cabeçalho e rodapé
    doc = pymupdf.open(caminho)
    n = len(doc)
    info = proj.get("info", {})
    for i, pg in enumerate(doc, 1):
        pg.insert_text((36, 28), f"{proj['nome']}  {info.get('documento') or ''}  Rev. {info.get('revisao') or ''}",
                       fontsize=8, color=(0.3, 0.3, 0.3))
        pg.insert_text((pagina.width - 110, pagina.height - 20), f"Folha {i} de {n}", fontsize=8, color=(0.3, 0.3, 0.3))
    doc.saveIncr()
    doc.close()
    return caminho
