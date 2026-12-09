# -*- coding: utf-8 -*-
"""
Ocupação de Cabos -> Revit
Lê o CSV exportado pelo app (Exportar > Revit) e grava os parâmetros "Ocup_..." nos leitos,
eletrodutos e conexões do modelo aberto. Cria os parâmetros compartilhados na primeira vez.

Dynamo (CPython3 ou IronPython): IN[0] = caminho do CSV, IN[1] = limpar valores antigos (True/False).
pyRevit: rode o arquivo como script; ele pede o CSV.
Revit 2022 ou mais novo.
"""
import csv
import io
import os
import tempfile

import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (BuiltInCategory, BuiltInParameter, Category, ElementId, ExportUtils,  # noqa: E402
                               ExternalDefinitionCreationOptions, FilteredElementCollector, StorageType,
                               Transaction)

# parâmetro no Revit, coluna do CSV, tipo ("N" número, "T" texto) — igual a ocupacao/revit.py
PARAMS = [
    ("Ocup_Trecho", "Trecho", "T"),
    ("Ocup_Status", "Status", "T"),
    ("Ocup_Ocupacao_pct", "Ocupacao_pct", "N"),
    ("Ocup_Reserva_pct", "Reserva_pct", "N"),
    ("Ocup_Carga_kg_m", "Carga_kg_m", "N"),
    ("Ocup_Carga_pct", "Carga_pct", "N"),
    ("Ocup_VolComb_dm3_m", "VolComb_dm3_m", "N"),
    ("Ocup_Camadas", "CamadasNecessarias", "N"),
    ("Ocup_QtdCabos", "QtdCabos", "N"),
    ("Ocup_Cabos", "Cabos", "T"),
    ("Ocup_Compartimentos", "Compartimentos", "T"),
    ("Ocup_Aplicacao", "Aplicacao", "T"),
    ("Ocup_Data", "DataCalculo", "T"),
]
GRUPO = "Ocupacao_Cabos"
CATEGORIAS = [BuiltInCategory.OST_CableTray, BuiltInCategory.OST_CableTrayFitting,
              BuiltInCategory.OST_Conduit, BuiltInCategory.OST_ConduitFitting]
B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def ifc_guid(guid):
    """System.Guid -> GlobalId do IFC (22 caracteres), como o exportador IFC do Revit."""
    h = guid.ToString().replace("-", "")
    bs = [int(h[i:i + 2], 16) for i in range(0, 32, 2)]
    nums = [bs[0]] + [(bs[i] << 16) | (bs[i + 1] << 8) | bs[i + 2] for i in range(1, 16, 3)]
    out = ""
    for k, n in enumerate(nums):
        s = ""
        for _ in range(2 if k == 0 else 4):
            s = B64[n % 64] + s
            n //= 64
        out += s
    return out


def id_valor(eid):
    return eid.Value if hasattr(eid, "Value") else eid.IntegerValue


def ler_csv(caminho):
    with io.open(caminho, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=";"))


def criar_parametros(doc):
    """Cria e vincula os parâmetros compartilhados que faltam. Retorna os nomes criados."""
    app = doc.Application
    existentes = set()
    it = doc.ParameterBindings.ForwardIterator()
    while it.MoveNext():
        existentes.add(it.Key.Name)
    faltam = [p for p in PARAMS if p[0] not in existentes]
    if not faltam:
        return []
    from Autodesk.Revit.DB import SpecTypeId, GroupTypeId
    original = app.SharedParametersFilename
    tmp = os.path.join(tempfile.gettempdir(), "Ocupacao_Cabos_parametros.txt")
    open(tmp, "w").close()
    try:
        app.SharedParametersFilename = tmp
        arq = app.OpenSharedParameterFile()
        grupo = next((g for g in arq.Groups if g.Name == GRUPO), None) or arq.Groups.Create(GRUPO)
        cats = app.Create.NewCategorySet()
        for bic in CATEGORIAS:
            c = Category.GetCategory(doc, bic)
            if c is not None:
                cats.Insert(c)
        vinc = app.Create.NewInstanceBinding(cats)
        for nome, _, tipo in faltam:
            spec = SpecTypeId.Number if tipo == "N" else SpecTypeId.String.Text
            d = (next((x for x in grupo.Definitions if x.Name == nome), None)
                 or grupo.Definitions.Create(ExternalDefinitionCreationOptions(nome, spec)))
            try:
                doc.ParameterBindings.Insert(d, vinc, GroupTypeId.Data)        # Revit 2024+
            except Exception:
                from Autodesk.Revit.DB import BuiltInParameterGroup
                doc.ParameterBindings.Insert(d, vinc, BuiltInParameterGroup.PG_DATA)
    finally:
        app.SharedParametersFilename = original or ""
    doc.Regenerate()
    return [p[0] for p in faltam]


def gravar(el, nome, tipo, texto):
    p = el.LookupParameter(nome)
    if p is None or p.IsReadOnly:
        return False
    if texto in (None, ""):
        if p.StorageType == StorageType.String:
            p.Set("")
        elif hasattr(p, "ClearValue"):     # Revit 2023+: número fica vazio
            p.ClearValue()
        return True
    if p.StorageType == StorageType.Double:
        return p.Set(float(texto))
    if p.StorageType == StorageType.Integer:
        return p.Set(int(round(float(texto))))
    return p.Set(texto)


def elementos(doc):
    out = []
    for bic in CATEGORIAS:
        out += list(FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType())
    return out


def executar(doc, caminho, limpar, transacao):
    if not caminho or not os.path.exists(str(caminho)):
        return "Escolha o arquivo CSV exportado pelo app (Exportar > Revit)."
    linhas = ler_csv(str(caminho))
    els = elementos(doc)
    por_id = {str(id_valor(e.Id)): e for e in els}
    por_guid = {}
    for e in els:
        p = e.get_Parameter(BuiltInParameter.IFC_GUID)
        if p is not None and p.AsString():
            por_guid[p.AsString()] = e
        try:
            por_guid.setdefault(ifc_guid(ExportUtils.GetExportId(doc, e.Id)), e)
        except Exception:
            pass

    with transacao(doc):
        criados = criar_parametros(doc)
        if limpar:
            for e in els:
                for nome, _, tipo in PARAMS:
                    gravar(e, nome, tipo, "")
        ok, nao_achou, por_chave = 0, [], {"ElementId": 0, "IfcGUID": 0}
        feitos = set()
        for r in linhas:
            el = None
            eid = (r.get("ElementId") or "").strip()
            if eid and eid in por_id:
                el = por_id[eid]
                por_chave["ElementId"] += 1
            elif r.get("IfcGUID") in por_guid:
                el = por_guid[r["IfcGUID"]]
                por_chave["IfcGUID"] += 1
            if el is None:
                nao_achou.append(r.get("Trecho") or r.get("IfcGUID"))
                continue
            for nome, col, tipo in PARAMS:
                gravar(el, nome, tipo, r.get(col, ""))
            feitos.add(id_valor(el.Id))
            ok += 1

    res = ["Linhas no CSV: %d" % len(linhas),
           "Elementos gravados: %d (pelo ElementId %d, pelo IfcGUID %d)" % (ok, por_chave["ElementId"], por_chave["IfcGUID"]),
           "Não encontrados no modelo: %d" % len(nao_achou)]
    if criados:
        res.append("Parâmetros criados: " + ", ".join(criados))
    if nao_achou:
        trechos = sorted(set(str(x) for x in nao_achou))
        res.append("Trechos sem elemento: " + ", ".join(trechos[:30]) + (" ..." if len(trechos) > 30 else ""))
    return res


# ---------------------------------------------------------------------- Dynamo ou pyRevit
if "IN" in globals():   # Dynamo
    clr.AddReference("RevitServices")
    from RevitServices.Persistence import DocumentManager
    from RevitServices.Transactions import TransactionManager

    class _TransDynamo(object):
        def __init__(self, doc):
            self.doc = doc

        def __enter__(self):
            TransactionManager.Instance.EnsureInTransaction(self.doc)

        def __exit__(self, *a):
            TransactionManager.Instance.TransactionTaskDone()

    _doc = DocumentManager.Instance.CurrentDBDocument
    _limpar = IN[1] if len(IN) > 1 and IN[1] is not None else True  # noqa: F821
    OUT = executar(_doc, IN[0], _limpar, _TransDynamo)  # noqa: F821
else:                   # pyRevit
    class _TransRevit(object):
        def __init__(self, doc):
            self.t = Transaction(doc, "Ocupação de cabos")

        def __enter__(self):
            self.t.Start()

        def __exit__(self, tipo, *a):
            if tipo is None:
                self.t.Commit()
            else:
                self.t.RollBack()

    from pyrevit import forms  # noqa: E402

    _doc = __revit__.ActiveUIDocument.Document  # noqa: F821
    _csv = forms.pick_file(file_ext="csv", title="CSV exportado pelo app de ocupação")
    if _csv:
        _limpar = forms.alert("Apagar antes os valores Ocup_ antigos?", yes=True, no=True)
        print("\n".join(executar(_doc, _csv, _limpar, _TransRevit)))
