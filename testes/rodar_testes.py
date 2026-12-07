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
    assert cat.buscar("CT", 4, 1.5) is leg                                   # sem escolha: planilha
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
