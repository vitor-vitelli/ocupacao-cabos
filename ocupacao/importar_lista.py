"""
Importação de lista de cabos em CSV ou Excel (formato livre, cabeçalhos reconhecidos por apelidos),
e geração do modelo de planilha para preenchimento.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from .modelo import agora, num

COLUNAS = {
    "tag": ["tag", "cabo", "tagdocabo", "tagcabo", "circuito"],
    "aplicacao": ["aplicacao", "tipo", "tipodecabo", "classe"],
    "secao": ["secao", "secaomm2", "secaomm", "bitola"],
    "n_cabos": ["ncabos", "nodecabos", "numerodecabos", "cabosporcircuito", "ncabosdocircuito", "quantidade", "qtd"],
    "n_condutores": ["ncondutores", "nodecondutores", "condutores", "ncond", "pares", "ternas", "nparesouternas",
                     "veias", "nveias"],
    "montagem": ["montagem", "tipodemontagem", "arranjo"],
    "rota": ["rota", "percurso", "trechos"],
    "origem": ["origem", "de"],
    "destino": ["destino", "para"],
    "obs": ["obs", "observacao", "observacoes"],
}
APLICACOES = ["MT3,6/6", "MT6/10", "MT8,7/15", "MT12/20", "MT15/25", "MT20/35", "MTAL3,6/6", "MTAL6/10",
              "MTAL8,7/15", "MTAL12/20", "MTAL15/25", "MTAL20/35", "BT", "CT", "CTBL", "INST(P)", "INST(T)"]


def _n(s) -> str:
    s = "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("º", "o").replace("°", "o"))


def _linhas(nome: str, dados: bytes) -> list[list]:
    if nome.lower().endswith((".xlsx", ".xlsm")):
        wb = load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    texto = None
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = dados.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialeto = csv.Sniffer().sniff(texto[:4000], delimiters=";,\t")
    except csv.Error:
        dialeto = csv.excel
        dialeto.delimiter = ";"
    return [r for r in csv.reader(io.StringIO(texto), dialeto)]


def importar(proj: dict, nome: str, dados: bytes) -> dict:
    linhas = _linhas(nome, dados)
    # cabeçalho = primeira linha que tem uma coluna "tag"
    alias = {a: k for k, lst in COLUNAS.items() for a in lst}
    cab_i, mapa = None, {}
    for i, r in enumerate(linhas[:30]):
        m = {j: alias[_n(c)] for j, c in enumerate(r) if _n(c) in alias}
        if "tag" in m.values():
            cab_i, mapa = i, m
            break
    if cab_i is None:
        raise ValueError("Cabeçalho não encontrado: é preciso uma coluna 'Tag'.")
    por_tag = {c["tag"]: c for c in proj["cabos"]}
    rel = {"novos": 0, "atualizados": 0, "ignorados": 0, "colunas": sorted(set(mapa.values()))}
    for r in linhas[cab_i + 1:]:
        d = {k: r[j] for j, k in mapa.items() if j < len(r)}
        tag = str(d.get("tag") or "").strip()
        if not tag:
            rel["ignorados"] += 1
            continue
        novo = {"tag": tag}
        if "aplicacao" in d:
            novo["aplicacao"] = str(d["aplicacao"] or "").strip().upper()
        for k in ("secao", "n_cabos", "n_condutores"):
            if k in d:
                novo[k] = num(d[k], d[k])
        if "montagem" in d:
            novo["montagem"] = (str(d["montagem"] or "L").strip().upper()[:1] or "L")
        if "rota" in d:
            novo["rota"] = [x.strip() for x in re.split(r"[;,\n]", str(d["rota"] or "")) if x.strip()]
            novo["rota_pendente"] = []
        for k in ("origem", "destino", "obs"):
            if k in d:
                novo[k] = str(d[k] or "").strip()
        if tag in por_tag:
            por_tag[tag].update(novo)
            rel["atualizados"] += 1
        else:
            base = {"tag": tag, "aplicacao": "", "secao": None, "n_cabos": 1, "n_condutores": None, "montagem": "L",
                    "rota": [], "rota_pendente": [], "origem": "", "destino": "", "fonte": nome, "obs": ""}
            base.update(novo)
            proj["cabos"].append(base)
            por_tag[tag] = base
            rel["novos"] += 1
    proj["historico"].append({"quando": agora(), "acao": "importar_lista_cabos", "arquivo": nome,
                              "detalhe": {k: rel[k] for k in ("novos", "atualizados")}})
    return rel


def modelo_planilha() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cabos"
    cab = ["Tag", "Aplicação", "Seção [mm²]", "Nº cabos do circuito", "Nº condutores / pares / ternas", "Montagem",
           "Origem", "Destino", "Rota", "Obs"]
    ws.append(cab)
    ws.append(["F01151AG056", "BT", 4, 1, 4, "L", "CCM-01", "BOMBA-01", "LT F-305(800); LT F-305(400)", ""])
    ws.append(["F01151BB184", "BT", 120, 6, 1, "T", "QGBT", "CCM-02", "", "rota em branco = definir no app"])
    ws.append(["I01151FT001", "INST(P)", 1, 1, 2, "L", "FT-001", "PI-01", "LT C/I-305(400)", "trecho C/I: o app escolhe o compartimento I"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
    for col, w in zip("ABCDEFGHIJ", (18, 12, 12, 12, 16, 10, 14, 14, 50, 40)):
        ws.column_dimensions[col].width = w
    ws2 = wb.create_sheet("Instruções")
    for linha in [
        "Preencha uma linha por circuito. Só a coluna Tag é obrigatória; as demais podem ser completadas no app.",
        "Aplicação: " + ", ".join(APLICACOES),
        "Montagem: L = linear, T = trifólio.",
        "Nº condutores: para força/controle, nº de condutores do cabo; para instrumentação, nº de pares (INST(P)) ou ternas (INST(T)).",
        "Rota: nomes dos trechos separados por ';' (ex.: LT F-305(800); LT F-305(400)). Pode ficar em branco e ser traçada no app.",
        "A combinação Aplicação + Nº condutores + Seção deve existir no catálogo do projeto (ex.: BT-1x4x2,5).",
    ]:
        ws2.append([linha])
    ws2.column_dimensions["A"].width = 140
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
