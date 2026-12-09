"""
Bateria de testes do motor, da importação das planilhas, do IFC e dos relatórios.
uso:  python testes/rodar_testes.py          (na pasta do projeto)
"""
import glob
import io
import os
import sys
import tempfile
import time
import traceback

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from ocupacao import ifc_escrita, modelo, relatorio, revit, roteamento  # noqa: E402
from ocupacao.ifc_leitura import ler_ifc, para_mm, pol_para_numero  # noqa: E402
from ocupacao.importar_xlsm import carregar, importar_para_projeto  # noqa: E402
from ocupacao.motor import calcular_leito, Premissas, TrechoLeito, Cabo  # noqa: E402

PLANILHAS = sorted(glob.glob(os.path.join(RAIZ, "*.xlsm")))
IFC = os.path.join(RAIZ, "exemplos", "151-03-EBD.ifc")
TMP = tempfile.mkdtemp(prefix="ocup_testes_")
resultados = []


def teste(fn):
    t = time.time()
    try:
        fn()
        resultados.append((fn.__name__, True, "", time.time() - t))
        print(f"  ✔ {fn.__name__} ({time.time() - t:.1f}s)")
    except Exception as e:  # noqa: BLE001
        resultados.append((fn.__name__, False, f"{e}", time.time() - t))
        print(f"  ✘ {fn.__name__}: {e}")
        traceback.print_exc(limit=3)
    return fn


def igual(a, b, tol=1e-6):
    if a in (None, "-", "") and b in (None, "-", ""):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol * max(1, abs(b))
    return str(a) == str(b)


LIN_LEITO = {332: "ocupacao_mm", 333: "camadas_necessarias", 334: "ocupacao_pct", 335: "st_ocupacao",
             337: "reserva_mm", 338: "reserva_pct", 339: "st_reserva", 341: "st_geral_ocupacao", 346: "carga_kg_m",
             347: "carga_pct", 348: "st_carga", 349: "reserva_perm_kg_m", 350: "reserva_100_kg_m",
             351: "reserva_carga_pct", 352: "st_reserva_carga", 354: "st_geral_carga", 358: "vol_comb",
             359: "vol_comb_pct", 360: "st_vol_comb", 362: "st_geral_vol"}
LIN_ELET = {332: "ocupacao_mm2", 333: "ocupacao_pct", 334: "st_ocupacao", 336: "reserva_mm2", 337: "reserva_pct",
            338: "st_reserva", 340: "status_final", 345: "carga_kg_m", 349: "vol_comb"}
# diferenças conhecidas, causadas por fórmulas quebradas na própria planilha (OBS-7): o cabo I03151CJ061
# (6 pares) é lido da linha de baixo (1 par) e só o trecho LT C/I-2-022(600)-I é afetado (11 grandezas numéricas)
ESPERADO_DIF = {"CWA-02": ("LT C/I-2-022(600)-I", 11)}


@teste
def unidades_e_polegadas():
    assert pol_para_numero('1.1/2"') == 1.5 and pol_para_numero('3/4"') == 0.75 and pol_para_numero('2"') == 2
    assert para_mm('Ø1.1/2"', 0.001) == 40 and para_mm("400 mm", 0.001) == 400 and para_mm(0.4, 1.0) == 400
    assert para_mm("40 cm", 0.001) == 400 and para_mm(400, 0.001) == 400


@teste
def motor_casos_basicos():
    p = Premissas()
    c = Cabo("X", "BT", 120, 6, 1, "T")
    c.d_externo, c.d_condutor, c.peso_kg_km = 19.2, 14.1, 969
    assert abs(c.largura_mm - 76.8) < 1e-9       # trifólio (6 - 2) x 19,2
    mt = Cabo("Y", "MT8,7/15", 50, 3, 1, "T")
    mt.d_externo, mt.d_condutor, mt.peso_kg_km = 30, 8, 1000
    assert abs(mt.largura_mm - 120) < 1e-9       # (3-1) x 30 x 2 (MT)
    r = calcular_leito(TrechoLeito("T", "MT", 300, 10, 10, cabos=[mt]), p)
    assert r.ocupacao_mm == 160                   # +40 mm no trecho MT


@teste
def catalogo_marcas_e_referencias():
    from ocupacao.motor import Catalogo, ItemCatalogo
    leg = ItemCatalogo("CT-1x4x1,5", 1.5, 9.0, 120)
    pry = ItemCatalogo("CT-1x4x1,5", 1.5, 9.9, 145, "Prysmian", "SINTENAX CTL FLEX")
    cat = Catalogo([pry, leg])
    assert cat.buscar("CT", 4, 1.5) is pry                                   # sem escolha: fabricante
    assert Catalogo([pry, leg], preferir_fabricante=False).buscar("CT", 4, 1.5) is leg   # opção "planilha"
    assert Catalogo([leg]).buscar("CT", 4, 1.5) is leg                       # fabricante não tem: planilha
    # vários fabricantes com tensões diferentes: a tensão não é suposta
    a = ItemCatalogo("BT-1x1x2,5", 2, 5.0, 30, "Prysmian", "CORDPLAST", tensao="300/500V")
    b = ItemCatalogo("BT-1x1x2,5", 2, 6.0, 40, "Prysmian", "G7", tensao="0,6/1kV")
    c3 = Catalogo([leg, a, b])
    assert c3.buscar("BT", 1, 2.5) is a                                   # 1º de fabricante do catálogo
    assert c3.buscar("BT", 1, 2.5, tensao="0,6/1 kV") is b                # tensão do cabo decide
    assert c3.buscar("BT", 1, 2.5, tensao="450/750V") is None
    assert c3.tensoes("BT-1X1X2,5") == ["0,6/1kV", "300/500V"]
    cb = Cabo("B1", "BT", 2.5, 1, 1, "L", tensao="450/750V")
    cb.resolver(c3)
    assert cb.erro and "450/750V" in cb.erro and "0,6/1kV" in cb.erro
    # no projeto: aviso de tensão não definida e premissa "tensão dos cabos de BT"
    proj = modelo.novo_projeto("t")
    proj["catalogo"] = [{"codigo": "BT-1x1x2,5", "d_condutor": 2, "d_externo": 5.0, "peso_kg_km": 30, "marca": "Prysmian",
                         "referencia": "CORDPLAST", "tensao_isolamento": "300/500V"},
                        {"codigo": "BT-1x1x2,5", "d_condutor": 2, "d_externo": 6.0, "peso_kg_km": 40, "marca": "Prysmian",
                         "referencia": "G7", "tensao_isolamento": "0,6/1kV"}]
    proj["cabos"] = [{"tag": "X", "aplicacao": "BT", "n_condutores": 1, "secao": 2.5, "n_cabos": 1, "montagem": "L"}]
    r = modelo.calcular(proj)
    assert r["cabos"]["X"]["tensao_indefinida"] and r["resumo"]["cabos_tensao_indefinida"] == 1
    proj["premissas"]["tensao_bt"] = "0,6/1kV"
    r = modelo.calcular(proj)
    assert not r["cabos"]["X"]["tensao_indefinida"] and r["cabos"]["X"]["d_externo"] == 6.0
    proj["cabos"][0]["tensao"] = "300/500V"                               # o cabo manda sobre a premissa
    assert modelo.calcular(proj)["cabos"]["X"]["d_externo"] == 5.0
    assert cat.buscar("CT", 4, 1.5, "prysmian sintenax ctl flex") is pry     # escolhida pelo cabo
    assert cat.buscar("CT", 4, 1.5, "Outra") is None
    pry.padrao = True
    assert cat.buscar("CT", 4, 1.5) is pry                                   # marcada como padrão
    c = Cabo("C1", "CT", 1.5, 1, 4, "L", referencia="Outra")
    c.resolver(cat)
    assert c.erro and "Referência" in c.erro
    # leitura das folhas de dados (se os PDFs estiverem na pasta Catalogos)
    from ocupacao.catalogo_pdf import ler_pdf
    pdf = os.path.join(RAIZ, "Catalogos", "PRYSMIAN - SINTENAX CTL FLEX.pdf")
    if os.path.exists(pdf):
        r = ler_pdf(pdf)
        assert r["aplicacao"] == "CT" and r["marca"] == "Prysmian" and len(r["itens"]) == 64
        it = next(i for i in r["itens"] if i["codigo"] == "CT-1x2x1")
        assert (it["d_condutor"], it["d_externo"], it["peso_kg_km"]) == (1.3, 7.5, 85)
        assert any(i["peso_kg_km"] >= 1000 for i in r["itens"])   # "1.035" lido como mil e trinta e cinco


@teste
def planilhas_legadas_reproduzidas_pelo_projeto():
    """Importa cada planilha num projeto novo e compara cada trecho com o valor calculado pelo Excel."""
    assert PLANILHAS, "nenhuma planilha .xlsm na pasta"
    for arq in PLANILHAS:
        leg = carregar(arq)
        proj = modelo.novo_projeto("t")
        proj["premissas"]["catalogo_preferido"] = "planilha"   # reproduz as planilhas com os cabos delas
        proj["premissas"]["carga_reserva"] = "livre"           # e a regra de carga com reserva delas
        proj["premissas"]["carga_septo"] = "separado"          # e a carga de cada compartimento em separado
        importar_para_projeto(proj, arq)
        res = modelo.calcular(proj)
        dif, total = [], 0
        for t, cache in zip(leg.leitos, leg.cache_leitos):
            u = res["unidades"][t.nome]
            for lin, k in LIN_LEITO.items():
                total += 1
                if not igual(u.get(k), cache[lin]):
                    dif.append((t.nome, k, u.get(k), cache[lin]))
        for e, cache in zip(leg.eletrodutos, leg.cache_eletrodutos):
            if e.nome not in res["unidades"]:
                assert all(cache[lin] in (None, "-") for lin in (332, 333)), f"eletroduto {e.nome} com cabos foi ignorado"
                continue
            u = res["unidades"][e.nome]
            for lin, k in LIN_ELET.items():
                total += 1
                if not igual(u.get(k), cache[lin]):
                    dif.append((e.nome, k, u.get(k), cache[lin]))
        chave = next((k for k in ESPERADO_DIF if k in arq), None)
        trecho_bug, esperado = ESPERADO_DIF.get(chave, (None, 0))
        print(f"      {os.path.basename(arq)[:60]}: {total} valores, {len(dif)} diferenças (esperado {esperado})")
        assert len(dif) == esperado, f"{os.path.basename(arq)}: {dif[:5]}"
        assert all(d[0] == trecho_bug for d in dif), dif


@teste
def leitura_ifc_generica():
    assert os.path.exists(IFC), "IFC de exemplo ausente"
    r = ler_ifc(IFC, glb_saida=os.path.join(TMP, "m.glb"))
    c = r["diagnostico"]["contagem"]
    assert c["segmento"] == 73 and c["conexao"] == 83 and c["suporte"] == 97, c
    assert len(r["trechos"]) == 32
    assert len(r["conexoes"]) >= 139
    t = {x["id"]: x for x in r["trechos"]}
    assert abs(t["LT F-305(800)"]["comprimento"] - 2.113) < 0.01
    assert [cc["sufixo"] for cc in t["LT C/I-311(400)"]["compartimentos"]] == ["C", "I"]
    assert t["LT F-305(800)"]["aplicacao"] == "BT"
    assert os.path.getsize(os.path.join(TMP, "m.glb")) > 10000
    # perfil sem a TAG certa -> escolha automática pela melhor propriedade
    r2 = ler_ifc(IFC, perfil={"campos": {"tag": ["*.NaoExiste"]}})
    assert any("automático" in a for a in r2["diagnostico"]["avisos"])
    assert len(r2["trechos"]) == 32


@teste
def fluxo_ifc_planilha_rota_exportacao():
    proj = modelo.novo_projeto("fluxo")
    leit = ler_ifc(IFC)
    modelo.aplicar_leitura_ifc(proj, leit, "modelo.ifc", None)
    # divisão C/I pela tabela: 600 -> C 400 / I 200 ; 200 -> meio a meio
    larg = lambda tid: {c["sufixo"]: c["largura"] for c in next(t for t in proj["trechos"] if t["id"] == tid)["compartimentos"]}
    assert larg("LT C/I-301(600)") == {"C": 400, "I": 200}, larg("LT C/I-301(600)")
    assert larg("LT C/I-308(200)") == {"C": 100, "I": 100}, larg("LT C/I-308(200)")
    assert modelo.divisao_ci(proj, 700) == (500, 200)
    cwa03 =next(a for a in PLANILHAS if "CWA-03" in a)
    importar_para_projeto(proj, cwa03)
    # vincula o trecho da planilha a um compartimento do IFC
    sug = modelo.sugerir_vinculos(proj)
    assert "LT C/I-3-005(200)-I" in sug
    n_antes = modelo.calcular(proj)["unidades"]["LT C/I-3-005(200)-I"]["n_cabos"]
    modelo.vincular_trecho(proj, "LT C/I-3-005(200)-I", "LT C/I-305(400)-I")
    res = modelo.calcular(proj)
    assert res["unidades"]["LT C/I-305(400)-I"]["n_cabos"] == n_antes
    assert "LT C/I-3-005(200)-I" not in res["unidades"]
    # rota automática respeitando segregação
    ra = roteamento.rota_automatica(proj, "LT C/I-305(800)", "LT C/I-311(400)", "INST(P)")
    assert ra["ok"] and ra["rota"][0] == "LT C/I-305(800)" and ra["rota"][-1] == "LT C/I-311(400)"
    assert not ra["lacunas"]
    # o modelo tem lacunas reais (~0,35 m e ~1,2 m) entre partes: sem ponte não há caminho; com ponte há, e é avisado
    sem = roteamento.rota_automatica(proj, "LT C/I-302(600)", "LT C/I-309(800)", "INST(P)", segregar=False)
    com = roteamento.rota_automatica(proj, "LT C/I-302(600)", "LT C/I-309(800)", "INST(P)", segregar=False, ponte_max=1.5)
    assert not sem["ok"] and com["ok"] and com["lacunas"], (sem, com)
    assert all(0 < l["distancia"] <= 1.5 for l in com["lacunas"])
    proj["cabos"][0]["rota"] = ra["rota"]
    res = modelo.calcular(proj)
    assert all(u.endswith("-I") or u.endswith("-C") for u in res["cabos"][proj["cabos"][0]["tag"]]["rota"])
    # renomear trecho mantém rotas
    modelo.renomear_trecho(proj, "LT C/I-311(400)", "LT C/I-3-011(400)")
    assert any("LT C/I-3-011(400)" in x for x in proj["cabos"][0]["rota"])
    res = modelo.calcular(proj)
    # exporta IFC e confere propriedades
    import ifcopenshell
    import ifcopenshell.util.element as ue
    out = os.path.join(TMP, "saida.ifc")
    info = ifc_escrita.exportar(proj, res, IFC, out)
    f = ifcopenshell.open(out)
    psets = [p for p in f.by_type("IfcPropertySet") if p.Name == "Ocupacao_Cabos"]
    assert len(psets) == info["psets"] > 0
    seg = next(e for e in f.by_type("IfcFlowSegment") if ue.get_psets(e).get("Ocupacao_Cabos", {}).get("Trecho") == "LT C/I-305(400)")
    assert ue.get_psets(seg)["Ocupacao_Cabos"]["QtdCabos"] > 0
    assert len([s for s in f.by_type("IfcSystem") if s.ObjectType == "OCUPACAO_CABO"]) == info["grupos_cabos"] > 0
    assert all(p.OwnerHistory is not None for p in psets)    # obrigatório no IFC2x3
    # pacote para o Revit: CSV ligado pelo ElementId (Tag do IFC) + script Dynamo
    import csv as _csv
    import json as _json
    import zipfile
    zarq = os.path.join(TMP, "revit.zip")
    ir = revit.pacote(proj, res, [IFC], zarq, "fluxo")
    with zipfile.ZipFile(zarq) as z:
        nomes = z.namelist()
        assert {"Ocupacao_para_Revit.dyn", "Ocupacao_para_Revit.py", "LEIA-ME.txt"} <= set(nomes), nomes
        linhas = list(_csv.DictReader(z.read("fluxo - ocupacao_revit.csv").decode("utf-8-sig").splitlines(), delimiter=";"))
        g = _json.loads(z.read("Ocupacao_para_Revit.dyn"))
        script = z.read("Ocupacao_para_Revit.py").decode("utf-8")
    assert len(linhas) == ir["linhas"] == ir["com_elementid"] > 0     # IFC do Revit: Tag = ElementId
    l305 = next(r for r in linhas if r["Trecho"] == "LT C/I-305(400)" and r["Elemento"] == "segmento")
    assert l305["ElementId"].isdigit() and int(l305["QtdCabos"]) > 0 and float(l305["Ocupacao_pct"]) > 0
    assert f.by_guid(l305["IfcGUID"]).Tag == l305["ElementId"]
    assert any(r["Elemento"] == "conexao" for r in linhas)
    assert len({r["IfcGUID"] for r in linhas}) == len(linhas)
    py = next(n for n in g["Nodes"] if n["NodeType"] == "PythonScriptNode")
    assert py["Code"] == script and len(g["Connectors"]) == 2
    # o script e o app usam os mesmos parâmetros e colunas
    import ast
    params = next(ast.literal_eval(n.value) for n in ast.parse(script).body
                  if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PARAMS")
    assert [(c, p_, t_) for p_, c, t_ in params] == [(c, p_, t_) for c, p_, t_ in revit.COLUNAS]
    # relatórios
    relatorio.excel(proj, res, os.path.join(TMP, "r.xlsx"))
    relatorio.pdf(proj, res, os.path.join(TMP, "r.pdf"))
    assert os.path.getsize(os.path.join(TMP, "r.pdf")) > 5000


def _dividir_ifc(origem, destinos):
    """Divide o IFC de exemplo em dois arquivos (metade oeste / leste pelos elementos de leito/suporte),
    como se o projeto viesse separado por área (CW)."""
    import ifcopenshell
    import ifcopenshell.api
    import ifcopenshell.util.placement as up
    import ifcopenshell.util.system as us
    import numpy as np
    classes = ("IfcFlowSegment", "IfcFlowFitting", "IfcBuildingElementProxy")
    f0 = ifcopenshell.open(origem)
    xs = {e.GlobalId: up.get_local_placement(e.ObjectPlacement)[0, 3] for c in classes for e in f0.by_type(c)
          if e.ObjectPlacement}
    med = float(np.median(list(xs.values())))
    for lado, dest in enumerate(destinos):
        f = ifcopenshell.open(origem)
        for g, x in xs.items():
            if (x < med) == (lado == 0):
                continue
            e = f.by_guid(g)
            for p in us.get_ports(e):
                ifcopenshell.api.run("root.remove_product", f, product=p)
            ifcopenshell.api.run("root.remove_product", f, product=e)
        f.write(dest)


@teste
def varios_ifcs_no_mesmo_projeto():
    a, b = os.path.join(TMP, "CW-A.ifc"), os.path.join(TMP, "CW-B.ifc")
    _dividir_ifc(IFC, (a, b))
    inteiro = modelo.novo_projeto("inteiro")
    modelo.aplicar_leitura_ifc(inteiro, ler_ifc(IFC), "modelo.ifc", None)
    proj = modelo.novo_projeto("dividido")
    la = ler_ifc(a)
    modelo.aplicar_leitura_ifc(proj, la, "modelos/cw-a.ifc", None, modelo_id="cw-a", nome="CW-A.ifc")
    rb = modelo.aplicar_leitura_ifc(proj, ler_ifc(b), "modelos/cw-b.ifc", None, modelo_id="cw-b", nome="CW-B.ifc")
    ifc = proj["ifc"]
    assert [m["id"] for m in ifc["modelos"]] == ["cw-a", "cw-b"]
    assert len(ifc["elementos"]) == len(inteiro["ifc"]["elementos"])
    # mesmos trechos e mesmos comprimentos que o arquivo inteiro (trechos na divisa são somados)
    ti = {t["id"]: t for t in inteiro["trechos"]}
    td = {t["id"]: t for t in proj["trechos"]}
    assert set(ti) == set(td), set(ti) ^ set(td)
    for k in ti:
        assert abs(ti[k]["comprimento"] - td[k]["comprimento"]) < 0.01, (k, ti[k]["comprimento"], td[k]["comprimento"])
        assert sorted(ti[k]["ifc_guids"]) == sorted(td[k]["ifc_guids"]), k
    na_divisa = [t["id"] for t in proj["trechos"] if len(t.get("ifc_por_modelo") or {}) > 1]
    assert na_divisa, "a divisão deveria cortar algum trecho"
    assert ifc["modelos"][0]["ligacoes_entre_arquivos"] == ifc["modelos"][1]["ligacoes_entre_arquivos"] > 0
    for k in na_divisa:   # ligado de volta pela divisa: não vira duas partes
        assert td[k]["partes"] == ti[k]["partes"], (k, td[k]["partes"], ti[k]["partes"])
    # a rota que existe no arquivo inteiro existe no projeto dividido
    r1 = roteamento.rota_automatica(inteiro, "LT C/I-305(800)", "LT C/I-311(400)", "INST(P)")
    r2 = roteamento.rota_automatica(proj, "LT C/I-305(800)", "LT C/I-311(400)", "INST(P)")
    assert r1["ok"] and r2["ok"] and r1["rota"] == r2["rota"], (r1, r2)
    # reimportar o mesmo arquivo não duplica nada
    modelo.aplicar_leitura_ifc(proj, la, "modelos/cw-a.ifc", None, modelo_id="cw-a", nome="CW-A.ifc")
    assert len(proj["ifc"]["elementos"]) == len(inteiro["ifc"]["elementos"])
    assert len(proj["ifc"]["conexoes"]) == len({tuple(c) for c in proj["ifc"]["conexoes"]})
    # tirar um arquivo: o que só existia nele fica ausente; o que está na divisa perde só a parte dele
    so_b = [t["id"] for t in proj["trechos"] if list(t.get("ifc_por_modelo") or {}) == ["cw-b"]]
    rem = modelo.remover_modelo_ifc(proj, "cw-b")
    assert sorted(rem["ausentes"]) == sorted(so_b)
    td = {t["id"]: t for t in proj["trechos"]}
    for k in na_divisa:
        assert td[k]["ifc_guids"] and td[k]["comprimento"] < ti[k]["comprimento"]
    assert [m["id"] for m in proj["ifc"]["modelos"]] == ["cw-a"]
    # projeto antigo (um IFC só) é convertido ao abrir
    velho = modelo.novo_projeto("velho")
    modelo.aplicar_leitura_ifc(velho, ler_ifc(IFC), "modelo.ifc", None)
    velho["ifc"].pop("modelos")
    for t in velho["trechos"]:
        t.pop("ifc_por_modelo", None)
    for e in velho["ifc"]["elementos"]:
        e.pop("modelo", None)
    modelo.normalizar_ifc(velho)
    assert velho["ifc"]["modelos"][0]["id"] == "modelo" and all(e["modelo"] == "modelo" for e in velho["ifc"]["elementos"])
    # um IFC atualizado por arquivo
    res = modelo.calcular(inteiro)
    proj2 = modelo.novo_projeto("dividido2")
    modelo.aplicar_leitura_ifc(proj2, ler_ifc(a), "a.ifc", None, modelo_id="cw-a")
    modelo.aplicar_leitura_ifc(proj2, ler_ifc(b), "b.ifc", None, modelo_id="cw-b")
    res2 = modelo.calcular(proj2)
    ia = ifc_escrita.exportar(proj2, res2, a, os.path.join(TMP, "a-out.ifc"))
    ib = ifc_escrita.exportar(proj2, res2, b, os.path.join(TMP, "b-out.ifc"))
    i0 = ifc_escrita.exportar(inteiro, res, IFC, os.path.join(TMP, "i-out.ifc"))
    assert ia["elementos_com_pset"] + ib["elementos_com_pset"] == i0["elementos_com_pset"], (ia, ib, i0)


@teste
def memoria_em_word():
    import xml.dom.minidom
    import zipfile
    proj = modelo.novo_projeto("word")
    cwa03 = next(a for a in PLANILHAS if "CWA-03" in a)
    importar_para_projeto(proj, cwa03)
    res = modelo.calcular(proj)
    out = relatorio.docx(proj, res, os.path.join(TMP, "memoria.docx"))
    with zipfile.ZipFile(out) as z:
        for n in z.namelist():
            if n.endswith(".xml") or n.endswith(".rels"):
                xml.dom.minidom.parseString(z.read(n))   # XML bem formado
        doc = z.read("word/document.xml").decode("utf-8")
    assert "MEMÓRIA DE CÁLCULO" in doc and "MEMÓRIA POR TRECHO" in doc
    u = next(u for u in res["unidades"].values() if u["n_cabos"])
    assert u["id"] in doc
    # PDF e Word saem do mesmo conteúdo
    assert relatorio.memoria_html(proj, res).count("<h3>") == doc.count('w:val="Heading2"')
    # corte do leito: uma figura por leito com cabos, no Word (PNG) e no HTML do PDF (SVG)
    n_fig = sum(1 for u in res["unidades"].values() if u["tipo"] == "leito" and u["n_cabos"])
    with zipfile.ZipFile(out) as z:
        assert len([n for n in z.namelist() if n.startswith("word/media/")]) == n_fig > 0
    arq = {}
    relatorio.memoria_html(proj, res, arq)
    assert len(arq) == n_fig


@teste
def corte_do_leito():
    from ocupacao import corte
    # três cabos de Ø 40 num leito de 100 mm: dois embaixo, o terceiro sobe para a 2ª camada
    pecas = [dict(tag=t, d=40.0, k=1, tri=False, w=40.0, h=40.0, fam="BT") for t in "ABC"]
    corte.arrumar(pecas, 100)
    assert sorted(p["cam"] for p in pecas) == [1, 1, 2]
    alto = next(p for p in pecas if p["cam"] == 2)
    assert alto["y0"] == 40 and 0 <= alto["x"] <= 60
    # trifólio de 3 cabos ocupa 2 diâmetros e altura 1,866 d
    proj = modelo.novo_projeto("corte")
    proj["trechos"] = [{"id": "LT-1", "tipo": "leito", "largura": 300, "aplicacao": "BT"}]
    proj["cabos"] = [{"tag": "C1", "aplicacao": "BT", "n_cabos": 3, "n_condutores": 1, "secao": 95, "montagem": "T",
                      "rota": ["LT-1"]}]
    res = modelo.calcular(proj)
    u = res["unidades"]["LT-1"]
    s = corte.svg(u, proj, res)
    assert s and s.count("<circle") == 3 and "Baixa tensão" in s
    dados, w, h = corte.png(s)
    assert dados[:4] == b"\x89PNG" and w > 100 and h > 50


@teste
def largura_escrita_na_tag():
    from ocupacao.ifc_leitura import largura_da_tag
    assert largura_da_tag("LTF-3-001(200)") == (200, "LTF-3-001(200)", None)
    assert largura_da_tag("LT C/I-3-005(100/100)") == (200, "LT C/I-3-005(200)", (100, 100))
    assert largura_da_tag("LT C/I-3-009(400/200)")[1:] == ("LT C/I-3-009(600)", (400, 200))
    assert largura_da_tag('EI-3-001-Ø1"') is None and largura_da_tag("LT C/I-305") is None
    # a divisão escrita na TAG manda na largura dos compartimentos (e não a tabela de divisão C/I)
    proj = modelo.novo_projeto("t")
    t = {"id": "LT C/I-3-009(600)", "tipo": "leito", "largura": 600, "divisao_tag": [400, 200],
         "compartimentos": [{"sufixo": "C", "aplicacao": "CT", "largura": None}, {"sufixo": "I", "aplicacao": "INST", "largura": None}]}
    modelo.aplicar_divisao_ci(proj, t)
    assert [c["largura"] for c in t["compartimentos"]] == [400, 200]


@teste
def tipo_de_cabo_criado_pelo_usuario():
    assert modelo.familia_cabo("FO") == ""
    tipos = [{"codigo": "FO", "nome": "Fibra óptica", "familia": "INST"}]
    assert modelo.familia_cabo("fo", tipos) == "INST"
    assert modelo.compativel("FO", "MT", tipos) is False
    assert modelo.compativel("FO", "C/I", tipos) is True
    assert modelo.familia_cabo("BT", tipos) == "FORCA"


@teste
def largura_da_tag_manda_no_trecho():
    from ocupacao.ifc_leitura import PERFIL_PADRAO, agrupar_trechos
    def seg(g, larg, comp):
        return {"guid": g, "categoria": "segmento", "tag": "LTF-9-001(600)", "tipo": "leito", "largura": larg,
                "altura": 100, "diametro_mm": None, "diametro_pol": "", "sistema": "CABOS DE BAIXA TENSÃO",
                "tipo_nome": "Leito para Cabos 600x100 mm", "comprimento": comp}
    avisos = []
    ts = agrupar_trechos([seg("a", 600, 3.0), seg("b", 346, 0.6)], [("a", "b")], PERFIL_PADRAO, avisos)
    assert [(t["id"], t["largura"], t["comprimento"]) for t in ts] == [("LTF-9-001(600)", 600.0, 3.6)], ts
    assert any("medido 346" in a for a in avisos), avisos


@teste
def rota_pela_tag_sem_largura():
    proj = modelo.novo_projeto("r")
    proj["premissas"]["catalogo_preferido"] = "planilha"
    proj["catalogo"].append({"codigo": "CT-1x4x1,5", "d_condutor": 1.4, "d_externo": 11, "peso_kg_km": 200})
    comps = [{"sufixo": "C", "aplicacao": "CT", "largura": 100}, {"sufixo": "I", "aplicacao": "INST", "largura": 100}]
    proj["trechos"] += [
        {"id": "LT C/I-9-001(200)", "tipo": "leito", "aplicacao": "C/I", "largura": 200, "comprimento": 5,
         "compartimentos": comps},
        {"id": "LT C/I-9-001(600)", "tipo": "leito", "aplicacao": "C/I", "largura": 600, "comprimento": 1,
         "compartimentos": [dict(c, largura=300) for c in comps]},
        {"id": 'EC-9-001-Ø1"', "tipo": "eletroduto", "aplicacao": "CT", "diametro_mm": 25, "comprimento": 2}]
    proj["cabos"].append({"tag": "C1", "aplicacao": "CT", "secao": 1.5, "n_cabos": 1, "n_condutores": 4,
                          "montagem": "L", "rota": ["LT C/I-9-001", "EC-9-001", "XX-9-999"]})
    rc = modelo.calcular(proj)["cabos"]["C1"]
    assert rc["rota"] == ["LT C/I-9-001(200)-C", "LT C/I-9-001(600)-C", 'EC-9-001-Ø1"'], rc["rota"]
    assert rc["pendentes"] == ["XX-9-999"]


@teste
def catalogo_sem_fabricante_usa_planilha():
    from ocupacao.motor import Catalogo, ItemCatalogo
    leg = ItemCatalogo("CT-1x4x0,75", 0.75, 8.0, 90)
    assert Catalogo([leg]).buscar("CT", 4, 0.75, tensao="500V") is leg          # nenhum fabricante tem
    pry = ItemCatalogo("CT-1x4x0,75", 0.75, 8.5, 95, "Prysmian", "X", tensao="300V")
    assert Catalogo([pry, leg]).buscar("CT", 4, 0.75, tensao="500V") is None    # fabricante só em outra tensão
    # cabo sem formação não derruba o cálculo do projeto
    proj = modelo.novo_projeto("f")
    proj["cabos"].append({"tag": "I9", "aplicacao": "INST(P)", "secao": None, "n_condutores": None, "rota": []})
    assert "Formação incompleta" in modelo.calcular(proj)["cabos"]["I9"]["erro"]


@teste
def catalogo_pdf_media_tensao():
    from ocupacao import catalogo_pdf
    assert catalogo_pdf.classe_mt("EPROTENAX 90 15kV Cu B6") == "8,7/15"
    assert catalogo_pdf.classe_mt("VOLTALENE 90 6kV Al B6") == "3,6/6"
    assert catalogo_pdf.classe_mt("G7 SUPER EASY 1KV") == ""
    assert catalogo_pdf.aplicacao_sugerida("VOLTALENE 90 35kV Al B6", "blindagem de fios", "") == "MTAL20/35"
    assert catalogo_pdf.aplicacao_sugerida("EPRO COMPACT 105 10kV Cu B6", "", "") == "MT6/10"
    pagina = ["ESPECIFICAÇÕES TÉCNICAS", "Seção nominal", "Resistência", "do condutor a", "20° C",
              "16", "1", "4,65", "3,5", "14,4", "18,51", "483", "1,15",
              "240", "3", "18,09", "3,5", "27,8", "68,61", "10.341", "0,0754", "Para obter mais informações"]
    linhas = catalogo_pdf._tabela_mt(pagina)
    assert len(linhas) == 2
    assert linhas[0]["secao"] == 16 and linhas[0]["n_condutores"] == 1 and linhas[0]["d_externo"] == 18.51
    assert linhas[1]["n_condutores"] == 3 and linhas[1]["peso_kg_km"] == 10341 and linhas[1]["d_sobre_isolacao"] == 27.8
    assert catalogo_pdf.awg_mm(23) == (0.57, 0.26)
    assert catalogo_pdf.aplicacao_sugerida("CAT.6A U/UTP", "CAT.6 4-Pares 23AWG", "") == "UTP"
    assert modelo.familia_cabo("UTP") == "REDE" and modelo.compativel("UTP", "R")
    assert not modelo.compativel("UTP", "C/I") and not modelo.compativel("UTP", "INST") and not modelo.compativel("INST(P)", "R")
    from ocupacao import importar_lista
    assert importar_lista.interpretar_formacao("4P") == (None, 4, "P", "L")       # lista: cabo de rede
    assert importar_lista._secao_num("23 AWG") == 0.26
    assert importar_lista.interpretar_isolacao("CABO UTP") == ("UTP", "")
    # Poliron Machcontrol: uma linha "N x S" com padrão | blindado (E) | armado (C) vira 4 referências
    pg_res = "Seção / Section Máx. DCR @20ºC\n(mm2)\n(ohm/km)\n0,5\n39\n1,5\n13,3\nTração máxima"
    pg = ("Machcontrol XL – 500V – 0,5 mm²\nNúmero\n(n° x mm2)\nPeso /\n(kg/km)\n"
          "2 x 0,5\n6,8 +/-1,2\n52,5\n7,3\n10,4 +/-1,5\n161,8\n7,3\n11,2 +/-1,5\n188,6\nwww.poliron.com.br")
    its, _ = catalogo_pdf._tabela_variantes([pg_res, pg], {"marca": "Poliron", "arquivo": "x.pdf", "referencia": ""})
    por_ref = {i["referencia"]: i for i in its}
    assert len(its) == 4 and por_ref["MACHCONTROL XL CM 500V"]["codigo"] == "CT-1x2x0,5"
    assert por_ref["MACHCONTROL XL CM 500V"]["d_externo"] == 6.8 and por_ref["MACHCONTROL XL CM 500V"]["rcc"] == 39
    assert por_ref["MACHCONTROL XL CA 500V"]["codigo"] == "CTBL-1x2x0,5" and por_ref["MACHCONTROL XL CA 500V"]["peso_kg_km"] == 52.5
    assert por_ref["MACHCONTROL XL CM E 500V"]["d_externo"] == 10.4 and por_ref["MACHCONTROL XL CM C 500V"]["peso_kg_km"] == 188.6
    cat = modelo.catalogo_padrao()
    assert cat and all(i.get("marca") for i in cat)          # catálogo padrão sem itens do legado
    assert any(i["marca"] == "Poliron" and i["codigo"] == "CT-1x4x0,75" for i in cat)
    assert any(i["codigo"] == "UTP-1x4x0,26" for i in cat)
    # Poliron instrumentação (NBR 10300, 300 V): cada tabela vale para o tipo blindado e o sem blindagem
    pg1 = "INSTRUMENTAÇÃO\nPVC/PVC – 300V – 105ºC\nNBR 10300 – IEC 60502-1"
    pg2 = "0,5 mm2 0,75 mm2 1,0 mm2\nMáx. DCR @20ºC\n(Ohm/km)\n37,08\n25,235\n18,643"
    pg3 = ("Instrumentação/Instrumentation – MA\nPadrão / Standard\nHM: sem blindagem / no shield\n"
           "MA: blindagem alumínio / aluminium shield\n(kg/km)\n2 x 0,5\n5,6\n+/-1,2\n46,3\n"
           "3 x 1,0\n6,8\n+/-1,2\n78,2\n4 x 0,5\n6,5\n+/-1,2\n67,4")
    pg4 = ("Instrumentação/Instrumentation – ITA – 0.5 mm2\nITA: blindagem individual e total alumínio\n"
           "ITM: blindagem individual alumínio /  individual aluminium shield\n(kg/km)\n6 x 2 x 0,5\n14,4\n+/-1,5\n250,3")
    its, avs = catalogo_pdf._tabela_instrumentacao([pg1, pg2, pg3, pg4], {"marca": "Poliron", "arquivo": "x.pdf", "referencia": ""})
    ref = {(i["codigo"], i["referencia"].split()[1]): i for i in its}
    assert len(its) == 6 and any("quadra" in a for a in avs)               # a quadra (4 x 0,5) fica de fora
    assert its[0]["referencia"] == "INSTRUMENTAÇÃO MA BLINDADO 300V"          # o blindado vem antes (item padrão)
    assert ref[("INST(P)-1x1x0,5", "HM")]["d_externo"] == 5.6 and ref[("INST(P)-1x1x0,5", "MA")]["rcc"] == 37.08
    assert ref[("INST(T)-1x1x1", "MA")]["peso_kg_km"] == 78.2 and ref[("INST(P)-1x6x0,5", "ITM")]["d_externo"] == 14.4
    inst = [i for i in cat if i.get("referencia", "").startswith("INSTRUMENTAÇÃO")]
    assert len(inst) >= 400 and not any(i.get("referencia", "").startswith("HM FR") for i in cat)
    assert any(i["tensao"] == "MT8,7/15" for i in cat) and any(i["tensao"] == "MTAL8,7/15" for i in cat)


@teste
def separadores_e_instrumentacao_padrao():
    import zipfile
    from openpyxl import load_workbook
    # TA (padrão) x ITA nas premissas, para instrumentação sem referência escolhida
    proj = modelo.novo_projeto("inst")
    assert proj["premissas"]["instrumentacao_padrao"] == "TA"
    proj["cabos"] = [{"tag": "I-1", "aplicacao": "INST(P)", "n_cabos": 1, "n_condutores": 6, "secao": 0.5, "rota": []},
                     {"tag": "I-2", "aplicacao": "INST(P)", "n_cabos": 1, "n_condutores": 1, "secao": 1, "rota": []},
                     {"tag": "I-3", "aplicacao": "INST(P)", "n_cabos": 1, "n_condutores": 6, "secao": 0.5, "rota": [],
                      "referencia": "Poliron INSTRUMENTAÇÃO TA BLINDAGEM TOTAL 300V"}]
    r = modelo.calcular(proj)["cabos"]
    assert "INSTRUMENTAÇÃO TA " in r["I-1"]["referencia"] and r["I-1"]["d_externo"] == 13.2, r["I-1"]
    proj["premissas"]["instrumentacao_padrao"] = "ITA"
    r = modelo.calcular(proj)["cabos"]
    assert "INSTRUMENTAÇÃO ITA " in r["I-1"]["referencia"] and r["I-1"]["d_externo"] == 14.4, r["I-1"]
    assert "INSTRUMENTAÇÃO MA " in r["I-2"]["referencia"]      # 1 par: não há ITA
    assert "INSTRUMENTAÇÃO TA " in r["I-3"]["referencia"]      # referência escolhida no cabo manda
    # separadores por tipo de cabo na memória (PDF/Word) e no Excel
    assert modelo.grupo_cabo("BT") == (1, "Cabos de Força (Baixa Tensão)") and modelo.grupo_cabo("UTP")[1] == "Cabos de Rede"
    assert modelo.grupo_cabo("FO", [{"codigo": "FO", "nome": "Fibra óptica"}]) == (5, "Cabos de Fibra óptica")
    proj = modelo.novo_projeto("sep")
    importar_para_projeto(proj, next(a for a in PLANILHAS if "CWA-03" in a))
    res = modelo.calcular(proj)
    u = next(u for u in res["unidades"].values()
             if len({modelo.grupo_cabo(c["aplicacao"]) for c in proj["cabos"] if c["tag"] in u["cabos"]}) > 1)
    tabs = [bl for bl in relatorio.memoria_blocos(proj, res) if bl[0] == "tabela" and bl[1][0] == "Tag"]
    assert all(isinstance(t[2][0], dict) for t in tabs)                 # toda tabela de cabos começa por um grupo
    seps = [lin["grupo"] for t in tabs for lin in t[2] if isinstance(lin, dict)]
    assert any(x.startswith("Cabos de Controle (") for x in seps) and any(x.startswith("Cabos de Instrumentação (") for x in seps)
    htm = relatorio.memoria_html(proj, res)
    assert htm.count("class='grupo'") == len(seps)
    out = relatorio.docx(proj, res, os.path.join(TMP, "sep.docx"))
    with zipfile.ZipFile(out) as z:
        assert z.read("word/document.xml").decode("utf-8").count("<w:gridSpan ") == len(seps)
    assert u["n_cabos"] > 0
    out = relatorio.excel(proj, res, os.path.join(TMP, "sep.xlsx"))
    wb = load_workbook(out)
    ws = wb["Cabos"]
    assert str(ws.cell(2, 1).value).startswith("Cabos de ") and any(str(m).startswith("A2:") for m in ws.merged_cells.ranges)
    n_grupos = len({modelo.grupo_cabo(c["aplicacao"]) for c in proj["cabos"]})
    assert ws.max_row == 1 + len(proj["cabos"]) + n_grupos
    assert len(wb["Detalhe por trecho"].merged_cells.ranges) > 0


@teste
def lista_de_para_com_secoes():
    from openpyxl import Workbook
    from ocupacao import importar_lista
    wb = Workbook()
    wb.active.title = "F. Rosto"
    wb.active.append(["PROJETO", "LISTA DE CABOS"])
    ws = wb.create_sheet("CABOS")
    for r in [["Nº PROJETO:", None, "PROJETO"], [],
              ["ITEM", "Identificação\n(Tag)", "Formação", "Ref.", "Nº ", "Seção", "Comprimento (Nota 1)", "ÁREA", "DE", "PARA", "TRECHO"],
              [], [None, None, "Tipo", None, "Cond.", " (mm²)", "(m)", "CWA", "(Tag)", "(Tag)"], [],
              ["NOTA 1: O COMPRIMENTO É APROXIMADO."],
              ["1- Cabos de Fibra Óptica"], ["1.1", "O01", "-", "-", "12F-SM", "-", 55, 2, "A", "B", "EO-2-002"],
              ["3- Cabos de Controle e Instrumentação"],
              ["3.1", "I01", "PVC 300V", "4a20mA", "1x1P", "1,0+SH", 40, 2, "RE-011", "FT-01", "LT C/I-2-024, EI-2-031"],
              ["3.2", "C01", "PVC 500V", "24Vcc", "1x4C", "0,75", 30, 2, "RE-011", "XV-01", "LT C/I-2-024"],
              ["3.3", "I02", "-", "-", "Cabo fornecido pelo fabricante", "-", 15, 2, "AIT", "AE", "EI-2-031"],
              ["4- Cabos de Força"],
              ["4.1", "F01", "EPR 8,7/15kV", "13800Vca", "2x(3x1C)", "185", "-", 6, "SE", "PA", "LTN-5-003"],
              ["4.2", "F02", "HEPR\n0,6/1kV", "460Vca", "3x1C", "95", 80, 2, "CCM", "M", "LTF-2-001"],
              ["4.3", "F03", "PVC 0,75kV", "220Vca", "1x1C", "50", 80, 2, "CCM", "M", "LTF-2-001"]]:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    dados = buf.getvalue()
    lido = importar_lista.ler("lista.xlsx", dados)
    assert [s["cabos"] for s in lido["secoes"]] == [1, 3, 3], lido["secoes"]
    proj = modelo.novo_projeto("l")
    rel = importar_lista.importar(proj, "lista.xlsx", dados, ["3- Cabos de Controle e Instrumentação", "4- Cabos de Força"])
    assert rel["novos"] == 6 and rel["fora_das_secoes"] == 1 and rel["sem_formacao"] == ["I02"], rel
    c = {x["tag"]: x for x in proj["cabos"]}
    assert (c["I01"]["aplicacao"], c["I01"]["n_condutores"], c["I01"]["secao"]) == ("INST(P)", 1, 1.0)
    assert (c["C01"]["aplicacao"], c["C01"]["n_condutores"], c["C01"]["tensao"]) == ("CT", 4, "500V")
    assert (c["F01"]["aplicacao"], c["F01"]["n_cabos"], c["F01"]["n_condutores"], c["F01"]["montagem"]) == ("MT8,7/15", 6, 1, "T")
    assert (c["F02"]["aplicacao"], c["F02"]["tensao"], c["F02"]["n_cabos"], c["F02"]["montagem"]) == ("BT", "0,6/1kV", 3, "T")
    assert (c["F03"]["tensao"], c["F02"]["rota"], c["I01"]["comprimento_lista"]) == ("450/750V", ["LTF-2-001"], 40)
    assert c["I01"]["rota"] == ["LT C/I-2-024", "EI-2-031"] and c["F01"]["origem"] == "SE"


@teste
def carga_com_reserva_e_septo():
    # carga com reserva: só a reserva exigida (20 % da carga admissível) ou toda a largura livre (planilhas)
    c = Cabo("X", "BT", 2.5, 3, 1, "L")
    c.d_externo, c.d_condutor, c.peso_kg_km = 12.5, 2, 260
    exig = calcular_leito(TrechoLeito("T", "BT", 200, 10, 1, cabos=[c]), Premissas())
    livre = calcular_leito(TrechoLeito("T", "BT", 200, 10, 1, cabos=[c]), Premissas(carga_reserva="livre"))
    assert abs(exig.reserva_100_kg_m - 4) < 1e-9 and exig.st_reserva_carga == "OK"
    assert abs(livre.reserva_100_kg_m - (200 - c.largura_mm) / 10) < 1e-9 and livre.st_reserva_carga == "PEND"
    # N-1997 9.1.3: seção reserva (20 % × 200 mm × 2 camadas = 80 mm) cheia de cabos com o peso por mm dos do trecho
    cab = calcular_leito(TrechoLeito("T", "BT", 200, 10, 1, ov_camadas=2, cabos=[c]), Premissas(carga_reserva="cabos"))
    assert abs(cab.reserva_100_kg_m - c.kg_m / c.largura_mm * 80) < 1e-9 and cab.st_reserva_carga == "OK"
    assert modelo.novo_projeto("n")["premissas"]["carga_reserva"] == "cabos"
    # leito com septo: peso próprio uma vez + cabos dos dois lados, contra a largura total
    proj = modelo.novo_projeto("s")
    proj["catalogo"] += [{"codigo": "CT-1x4x1,5", "d_condutor": 1.4, "d_externo": 11, "peso_kg_km": 200},
                         {"codigo": "INST(P)-1x2x1", "d_condutor": 1.1, "d_externo": 9, "peso_kg_km": 120}]
    proj["premissas"]["catalogo_preferido"] = "planilha"
    proj["trechos"].append({"id": "L1(200)", "tipo": "leito", "aplicacao": "C/I", "largura": 200, "carga_propria": 10,
                            "comprimento": 1, "compartimentos": [{"sufixo": "C", "aplicacao": "CT", "largura": 100},
                                                                 {"sufixo": "I", "aplicacao": "INST", "largura": 100}]})
    proj["cabos"] += [{"tag": "C1", "aplicacao": "CT", "secao": 1.5, "n_cabos": 1, "n_condutores": 4, "montagem": "L",
                       "rota": ["L1(200)-C"]},
                      {"tag": "I1", "aplicacao": "INST(P)", "secao": 1, "n_cabos": 1, "n_condutores": 2, "montagem": "L",
                       "rota": ["L1(200)-I"]}]
    proj["premissas"]["carga_reserva"] = "exigida"
    r = modelo.calcular(proj)
    kg = {t: r["cabos"][t]["kg_m"] for t in ("C1", "I1")}
    assert all(kg.values()), r["cabos"]
    for u in ("L1(200)-C", "L1(200)-I"):
        x = r["unidades"][u]
        assert abs(x["carga_kg_m"] - (10 + kg["C1"] + kg["I1"])) < 1e-6 and x["carga_adm_kg_m"] == 20, x
        assert abs(x["reserva_100_kg_m"] - 4) < 1e-6 and x["st_geral_carga"] == "OK", x
    # N-1997 9.1.3 no leito com septo: reserva de cada lado (20 % × 100 mm) cheia de cabos iguais aos daquele lado
    proj["premissas"]["carga_reserva"] = "cabos"
    r = modelo.calcular(proj)
    esp = sum(kg[t] / r["cabos"][t]["largura_mm"] * 20 for t in ("C1", "I1"))
    assert all(abs(r["unidades"][u]["reserva_100_kg_m"] - esp) < 1e-5 for u in ("L1(200)-C", "L1(200)-I")), r["unidades"]
    proj["premissas"]["carga_septo"] = "separado"
    x = modelo.calcular(proj)["unidades"]["L1(200)-C"]
    assert abs(x["carga_kg_m"] - (10 + kg["C1"])) < 1e-6 and x["st_carga"] == "PEND" and "carga_leito_inteiro" not in x


@teste
def modo_corrigido():
    proj = modelo.novo_projeto("c")
    sdai = next(a for a in PLANILHAS if "SDAI" in a)
    importar_para_projeto(proj, sdai)
    leg = modelo.calcular(proj)
    proj["premissas"]["modo"] = "corrigido"
    cor = modelo.calcular(proj)
    mudou = [u for u in leg["unidades"] if leg["unidades"][u]["status"] != cor["unidades"][u]["status"]]
    print(f"      SDAI: {len(mudou)} eletrodutos mudam de status com os limites da NBR 5410")
    assert cor["resumo"]["modo"] == "corrigido"


print(f"\n{sum(1 for r in resultados if r[1])}/{len(resultados)} testes passaram")
sys.exit(0 if all(r[1] for r in resultados) else 1)
