"""
Relatórios de ocupação: Excel (tabelas) e memória de cálculo em HTML/PDF.
O PDF é gerado a partir do mesmo HTML (PyMuPDF Story), sem depender do Excel.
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


def memoria_html(proj, res) -> str:
    info = proj.get("info", {})
    pr = proj["premissas"]
    e = html.escape
    h = [f"<h1>MEMÓRIA DE CÁLCULO — OCUPAÇÃO DE LEITOS E ELETRODUTOS</h1>",
         "<table class='meta'>",
         f"<tr><td><b>Projeto:</b> {e(proj['nome'])}</td><td><b>Documento:</b> {e(info.get('documento') or '-')}</td></tr>",
         f"<tr><td><b>Título:</b> {e(info.get('titulo') or '-')}</td><td><b>Revisão:</b> {e(str(info.get('revisao') or '-'))}</td></tr>",
         f"<tr><td><b>Cliente:</b> {e(info.get('cliente') or '-')}</td><td><b>Data:</b> {datetime.date.today():%d/%m/%Y}</td></tr>",
         "</table>"]
    n = [0]

    def sec(titulo):
        n[0] += 1
        return f"<h2>{n[0]} {titulo}</h2>"

    if info.get("objetivo"):
        h += [sec("OBJETIVO"), f"<p>{e(info['objetivo'])}</p>"]
    h += [sec("PREMISSAS") + "<table>",
          "<tr><th>Reserva mínima (leito)</th><th>Nº de camadas</th><th>Carga admissível [kg/m por 100 mm]</th>"
          "<th>Vol. combustível máx. [dm³/m]</th><th>Reserva mínima (eletroduto)</th><th>Modo</th></tr>",
          f"<tr><td>{_fmt(_pct(pr.get('reserva_leito')))} %</td><td>{_fmt(pr.get('camadas'))}</td><td>{_fmt(pr.get('kg_m_100mm'))}</td>"
          f"<td>{_fmt(pr.get('vol_comb_max'))}</td><td>{_fmt(_pct(pr.get('reserva_eletroduto')))} %</td><td>{e(pr.get('modo', ''))}</td></tr></table>",
          sec("CRITÉRIOS DE CÁLCULO"),
          "<p><b>Largura ocupada por circuito:</b> instalação linear = nº de cabos × diâmetro externo; trifólio = (n − n/3) × diâmetro "
          "(três cabos ocupam dois diâmetros). Circuitos de média tensão consideram o dobro (espaçamento de um diâmetro entre circuitos) "
          "e o trecho de MT recebe 40 mm adicionais.</p>",
          "<p><b>Ocupação do leito:</b> soma das larguras ÷ (largura do leito × nº de camadas). Atende se ≤ 100 % e se a reserva "
          "livre for ≥ à reserva mínima.</p>",
          "<p><b>Carga:</b> soma dos pesos dos cabos [kg/m] + peso próprio do leito, comparada à carga admissível "
          "(kg/m por 100 mm × largura/100). Verifica-se também que, se o espaço livre fosse ocupado, a carga continuaria admissível.</p>",
          "<p><b>Volume de material combustível:</b> (área externa − área dos condutores) × 1 m, somado por trecho, comparado ao limite; "
          "exigido quando o leito tem mais de uma camada.</p>",
          "<p><b>Eletrodutos:</b> soma das áreas externas dos cabos ÷ área do eletroduto; atende se a reserva livre for ≥ à mínima"
          + (" (modo corrigido: limites da NBR 5410 — 53 %, 31 % e 40 % para 1, 2 e 3 ou mais cabos)." if pr.get("modo") == "corrigido" else ".")
          + "</p>",
          sec("RESUMO DA OCUPAÇÃO")]
    rs = res["resumo"]
    h.append(f"<p>{rs['n_unidades']} trechos/compartimentos analisados — {rs['unidades_ok']} OK, {rs['unidades_pend']} pendentes, "
             f"{rs['unidades_sem_cabos']} sem cabos. {rs['n_cabos']} cabos.</p>")
    cab = ["Trecho", "Tipo", "Dimensão", "Nº cabos", "Ocupação", "Ocupação [%]", "Reserva [%]", "Carga [kg/m]", "Carga [%]",
           "Vol. comb.", "St. ocup.", "St. carga", "St. vol.", "Status"]
    h.append("<table><tr>" + "".join(f"<th>{c}</th>" for c in cab) + "</tr>")
    for d in linhas_unidades(proj, res):
        h.append("<tr>" + "".join([
            f"<td class='e'>{e(d['Trecho'])}</td>", f"<td>{e(d['Tipo'])}</td>", f"<td>{e(d['Dimensão'])}</td>",
            f"<td>{d['Nº cabos']}</td>", f"<td>{_fmt(d['Ocupação'])} {d['Unid.'] if d['Ocupação'] is not None else ''}</td>",
            f"<td>{_fmt(d['Ocupação [%]'])}</td>", f"<td>{_fmt(d['Reserva [%]'])}</td>", f"<td>{_fmt(d['Carga [kg/m]'], 3)}</td>",
            f"<td>{_fmt(d['Carga [%]'])}</td>", f"<td>{_fmt(d['Vol. comb. [dm³/m]'], 3)}</td>",
            *(f"<td class='{_cls(d[k])}'>{_fmt(d[k])}</td>" for k in ("St. ocupação", "St. carga", "St. volume", "Status"))]) + "</tr>")
    h.append("</table>")

    h.append(sec("MEMÓRIA POR TRECHO"))
    por_tag = {c["tag"]: c for c in proj["cabos"]}
    for u in res["unidades"].values():
        if not u["n_cabos"]:
            continue
        h.append(f"<h3>{e(u['id'])} — <span class='{_cls(u['status'])}'>{e(u['status'])}</span></h3>")
        if u["tipo"] == "leito":
            h.append("<table><tr><th>Aplicação</th><th>Largura [mm]</th><th>Comprimento [m]</th><th>Ocupação [mm]</th><th>Ocupação [%]</th>"
                     "<th>Reserva [%]</th><th>Camadas nec.</th><th>Carga cabos+leito [kg/m]</th><th>Carga [%]</th><th>Vol. comb. [dm³/m]</th></tr>"
                     f"<tr><td>{e(u['aplicacao'] or '-')}</td><td>{_fmt(u['largura'], 0)}</td><td>{_fmt(u['comprimento'])}</td>"
                     f"<td>{_fmt(u.get('ocupacao_mm'))}</td><td>{_fmt(_pct(u.get('ocupacao_pct')))}</td><td>{_fmt(_pct(u.get('reserva_pct')))}</td>"
                     f"<td>{_fmt(u.get('camadas_necessarias'))}</td><td>{_fmt(u.get('carga_kg_m'), 3)}</td><td>{_fmt(_pct(u.get('carga_pct')))}</td>"
                     f"<td>{_fmt(u.get('vol_comb'), 3)}</td></tr></table>")
        else:
            h.append("<table><tr><th>Aplicação</th><th>Diâmetro</th><th>Comprimento [m]</th><th>Ocupação [mm²]</th><th>Ocupação [%]</th>"
                     "<th>Reserva [%]</th><th>Carga [kg/m]</th></tr>"
                     f"<tr><td>{e(u['aplicacao'] or '-')}</td><td>{e(u.get('diametro_pol') or '')} {_fmt(u.get('diametro_mm'), 0)} mm</td>"
                     f"<td>{_fmt(u['comprimento'])}</td><td>{_fmt(u.get('ocupacao_mm2'))}</td><td>{_fmt(_pct(u.get('ocupacao_pct')))}</td>"
                     f"<td>{_fmt(_pct(u.get('reserva_pct')))}</td><td>{_fmt(u.get('carga_kg_m'), 3)}</td></tr></table>")
        h.append("<table><tr><th>Tag</th><th>Aplicação</th><th>Seção [mm²]</th><th>Nº cabos</th><th>Nº cond./pares</th><th>Ø cond. [mm]</th>"
                 "<th>Ø ext. [mm]</th><th>Montagem</th><th>" + ("Largura [mm]" if u["tipo"] == "leito" else "Área [mm²]") +
                 "</th><th>kg/km</th><th>kg/m</th><th>Vol. [dm³/m]</th></tr>")
        for tag in u["cabos"]:
            r = res["cabos"].get(tag, {})
            c = por_tag.get(tag, {})
            h.append(f"<tr><td class='e'>{e(tag)}</td><td>{e(str(c.get('aplicacao') or ''))}</td><td>{_fmt(c.get('secao'))}</td>"
                     f"<td>{_fmt(c.get('n_cabos'))}</td><td>{_fmt(c.get('n_condutores'))}</td><td>{_fmt(r.get('d_condutor'))}</td>"
                     f"<td>{_fmt(r.get('d_externo'))}</td><td>{e(str(c.get('montagem') or ''))}</td>"
                     f"<td>{_fmt(r.get('largura_mm') if u['tipo'] == 'leito' else r.get('area_mm2'))}</td><td>{_fmt(r.get('peso_kg_km'))}</td>"
                     f"<td>{_fmt(r.get('kg_m'), 3)}</td><td>{_fmt(r.get('vol_comb'), 4)}</td></tr>")
        h.append("</table>")
    return "".join(h)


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
