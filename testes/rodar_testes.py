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

from ocupacao import ifc_escrita, modelo, relatorio, roteamento  # noqa: E402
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
