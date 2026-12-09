"""
Exporta os resultados para o Revit: um CSV com uma linha por elemento (leito, eletroduto, conexão)
e o script Dynamo/pyRevit que lê o CSV e grava os parâmetros "Ocup_..." nos elementos do modelo.

A ligação com o Revit é feita pelo ElementId (atributo Tag do IFC exportado pelo Revit) e,
como segunda chave, pelo IfcGUID (GlobalId do IFC). O IFC precisa ter saído do mesmo modelo Revit.
"""
from __future__ import annotations

import csv
import datetime
import io
import json
import os
import uuid
import zipfile

from .ifc_escrita import props_trecho

PASTA = os.path.join(os.path.dirname(__file__), "dados", "revit")
SCRIPT = os.path.join(PASTA, "Ocupacao_para_Revit.py")

# coluna do CSV -> (parâmetro no Revit, tipo). "N" = número, "T" = texto.
COLUNAS = [
    ("Trecho", "Ocup_Trecho", "T"),
    ("Status", "Ocup_Status", "T"),
    ("Ocupacao_pct", "Ocup_Ocupacao_pct", "N"),
    ("Reserva_pct", "Ocup_Reserva_pct", "N"),
    ("Carga_kg_m", "Ocup_Carga_kg_m", "N"),
    ("Carga_pct", "Ocup_Carga_pct", "N"),
    ("VolComb_dm3_m", "Ocup_VolComb_dm3_m", "N"),
    ("CamadasNecessarias", "Ocup_Camadas", "N"),
    ("QtdCabos", "Ocup_QtdCabos", "N"),
    ("Cabos", "Ocup_Cabos", "T"),
    ("Compartimentos", "Ocup_Compartimentos", "T"),
    ("Aplicacao", "Ocup_Aplicacao", "T"),
    ("DataCalculo", "Ocup_Data", "T"),
]


def _tags_revit(caminhos_ifc: list[str]) -> dict:
    """GlobalId -> ElementId do Revit (atributo Tag, quando numérico)."""
    import ifcopenshell

    out = {}
    for c in caminhos_ifc:
        if not os.path.exists(c):
            continue
        f = ifcopenshell.open(c)
        for cls in ("IfcFlowSegment", "IfcFlowFitting", "IfcCableCarrierSegment", "IfcCableCarrierFitting",
                    "IfcCableSegment", "IfcCableFitting"):
            try:
                ents = f.by_type(cls)
            except RuntimeError:   # classe que não existe no schema (IFC2x3)
                continue
            for e in ents:
                tag = str(getattr(e, "Tag", "") or "").strip()
                if tag.isdigit():
                    out[e.GlobalId] = tag
    return out


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def linhas(proj: dict, resultados: dict, tags: dict) -> list[dict]:
    """Uma linha por elemento IFC (segmentos dos trechos e conexões vizinhas)."""
    data = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    modo = resultados["resumo"].get("modo", "legado")
    unid_por_trecho = {}
    for u in resultados["unidades"].values():
        unid_por_trecho.setdefault(u["trecho"], []).append(u)
    out, vistos = [], set()
    for t in proj["trechos"]:
        gs = t.get("ifc_guids") or []
        if not gs:
            continue
        d = props_trecho(t, unid_por_trecho.get(t["id"], []), resultados["trechos"][t["id"]], modo, data)
        for g in gs:
            if g in vistos:
                continue
            vistos.add(g)
            out.append({"IfcGUID": g, "ElementId": tags.get(g, ""), "Elemento": "segmento", **d})
    for g, r in resultados["elementos"].items():
        if r.get("conexao") and g not in vistos:
            vistos.add(g)
            oc = r.get("ocupacao_pct")
            out.append({"IfcGUID": g, "ElementId": tags.get(g, ""), "Elemento": "conexao", "Trecho": r["trecho"],
                        "Status": r["status"], "Ocupacao_pct": round(oc * 100, 2) if oc is not None else None,
                        "DataCalculo": data})
    return out


def csv_bytes(ls: list[dict]) -> bytes:
    """CSV com ';', ponto decimal e BOM (abre direto no Excel e é o que o script lê)."""
    s = io.StringIO()
    w = csv.writer(s, delimiter=";", lineterminator="\n")
    w.writerow(["IfcGUID", "ElementId", "Elemento"] + [c for c, _, _ in COLUNAS])
    for r in ls:
        w.writerow([r["IfcGUID"], r["ElementId"], r["Elemento"]] + [_fmt(r.get(c)) for c, _, _ in COLUNAS])
    return ("﻿" + s.getvalue()).encode("utf-8")


def _id():
    return uuid.uuid4().hex


def dyn(codigo: str, nome: str = "Ocupacao_para_Revit") -> str:
    """Gráfico Dynamo 2.x: [File Path] e [Boolean] ligados a um nó Python (CPython3)."""
    n_arq, n_bool, n_py = _id(), _id(), _id()
    o_arq, o_bool = _id(), _id()
    i0, i1, o_py = _id(), _id(), _id()

    def porta(pid, nome, desc):
        return {"Id": pid, "Name": nome, "Description": desc, "UsingDefaultValue": False, "Level": 2,
                "UseLevels": False, "KeepListStructure": False}

    nos = [
        {"ConcreteType": "CoreNodeModels.Input.Filename, CoreNodeModels", "HintPath": "", "InputValue": "",
         "NodeType": "ExtensionNode", "Id": n_arq, "Inputs": [], "Outputs": [porta(o_arq, "", "Filename")],
         "Replication": "Disabled", "Description": "Arquivo CSV exportado pelo app"},
        {"ConcreteType": "CoreNodeModels.Input.BoolSelector, CoreNodeModels", "NodeType": "BooleanInputNode",
         "InputValue": True, "Id": n_bool, "Inputs": [], "Outputs": [porta(o_bool, "", "Boolean")],
         "Replication": "Disabled", "Description": "Limpar valores antigos"},
        {"ConcreteType": "PythonNodeModels.PythonNode, PythonNodeModels", "Code": codigo, "Engine": "CPython3",
         "EngineName": "CPython3", "VariableInputPorts": True, "NodeType": "PythonScriptNode", "Id": n_py,
         "Inputs": [porta(i0, "IN[0]", "Input #0"), porta(i1, "IN[1]", "Input #1")],
         "Outputs": [porta(o_py, "OUT", "Result of the python script")],
         "Replication": "Disabled", "Description": "Grava os parâmetros Ocup_ nos elementos"},
    ]
    vistas = [
        {"Name": "CSV do app (ocupacao_revit.csv)", "ShowGeometry": True, "Id": n_arq, "IsSetAsInput": True,
         "IsSetAsOutput": False, "Excluded": False, "X": 0.0, "Y": 0.0},
        {"Name": "Limpar valores antigos", "ShowGeometry": True, "Id": n_bool, "IsSetAsInput": True,
         "IsSetAsOutput": False, "Excluded": False, "X": 0.0, "Y": 160.0},
        {"Name": "Gravar ocupação no Revit", "ShowGeometry": True, "Id": n_py, "IsSetAsInput": False,
         "IsSetAsOutput": True, "Excluded": False, "X": 420.0, "Y": 40.0},
    ]
    g = {
        "Uuid": str(uuid.uuid4()), "IsCustomNode": False, "Description": "Grava a ocupação de leitos e eletrodutos",
        "Name": nome, "ElementResolver": {"ResolutionMap": {}}, "Inputs": [], "Outputs": [], "Nodes": nos,
        "Connectors": [{"Start": o_arq, "End": i0, "Id": _id(), "IsHidden": "False"},
                       {"Start": o_bool, "End": i1, "Id": _id(), "IsHidden": "False"}],
        "Dependencies": [], "NodeLibraryDependencies": [], "Bindings": [],
        "View": {"Dynamo": {"ScaleFactor": 1.0, "HasRunWithoutCrash": True, "IsVisibleInDynamoLibrary": True,
                            "Version": "2.17.0.3472", "RunType": "Manual", "RunPeriod": "1000"},
                 "Camera": {"Name": "Background Preview", "EyeX": -17.0, "EyeY": 24.0, "EyeZ": 50.0,
                            "LookX": 12.0, "LookY": -13.0, "LookZ": -58.0, "UpX": 0.0, "UpY": 1.0, "UpZ": 0.0},
                 "ConnectorPins": [], "NodeViews": vistas, "Annotations": [], "X": 80.0, "Y": 120.0, "Zoom": 1.0},
    }
    return json.dumps(g, ensure_ascii=False, indent=2)


LEIA_ME = """OCUPAÇÃO DE CABOS -> REVIT
==========================

Conteúdo
  {csv}   resultados, uma linha por leito / eletroduto / conexão
  Ocupacao_para_Revit.dyn    script Dynamo (Revit 2022 ou mais novo)
  Ocupacao_para_Revit.py     o mesmo script, para pyRevit ou para colar num nó Python

Como usar (Dynamo)
  1. Abra no Revit o MESMO modelo de onde saiu o IFC usado no app.
  2. Gerenciar > Dynamo > Abrir > Ocupacao_para_Revit.dyn
  3. No nó "CSV do app", clique em Procurar e escolha o arquivo .csv.
  4. Clique em Executar. O nó Python mostra o resumo: elementos gravados e não encontrados.

Na primeira vez o script cria os parâmetros compartilhados de instância (grupo "Dados"),
em Bandejas de cabos, Conexões de bandeja, Conduítes e Conexões de conduíte:
{params}

Com "Limpar valores antigos" = True, os parâmetros Ocup_ de todos os leitos e eletrodutos
são apagados antes de gravar, para não sobrar resultado de um cálculo anterior.

Ideias de uso no Revit
  * Filtro de vista: Ocup_Status igual a PEND -> vermelho; Ocup_Ocupacao_pct maior que 80 -> amarelo.
  * Tabela de quantitativos de Bandejas de cabos com Ocup_Trecho, Ocup_Ocupacao_pct e Ocup_Cabos.
  * Etiqueta de bandeja mostrando Ocup_Ocupacao_pct em planta.

Ligação dos elementos
  Pelo ElementId (atributo Tag do IFC exportado pelo Revit) e, se não achar, pelo IfcGUID.
  Elementos alterados ou recriados no Revit depois da exportação do IFC não são encontrados:
  exporte o IFC de novo, importe no app e gere este pacote outra vez.
"""


def pacote(proj: dict, resultados: dict, caminhos_ifc: list[str], saida_zip: str, base: str) -> dict:
    tags = _tags_revit(caminhos_ifc)
    ls = linhas(proj, resultados, tags)
    if not ls:
        raise ValueError("Nenhum trecho ligado a elementos do IFC: importe o IFC antes de exportar para o Revit.")
    codigo = open(SCRIPT, encoding="utf-8").read()
    nome_csv = f"{base} - ocupacao_revit.csv"
    params = "\n".join(f"    {p:<22} {'número' if t == 'N' else 'texto'}" for _, p, t in COLUNAS)
    with zipfile.ZipFile(saida_zip, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nome_csv, csv_bytes(ls))
        z.writestr("Ocupacao_para_Revit.dyn", dyn(codigo))
        z.writestr("Ocupacao_para_Revit.py", codigo)
        z.writestr("LEIA-ME.txt", LEIA_ME.format(csv=nome_csv, params=params))
    return {"arquivo": saida_zip, "linhas": len(ls), "com_elementid": sum(1 for r in ls if r["ElementId"])}
