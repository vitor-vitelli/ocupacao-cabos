"""
Importa as planilhas legadas (template "OCUPAÇÃO *.xlsm") para o modelo de dados do motor.
Lê os VALORES (cache do Excel), não as fórmulas.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from openpyxl import load_workbook

from .motor import (Cabo, Catalogo, ItemCatalogo, Premissas, TrechoEletroduto, TrechoLeito,
                    cabo_passa_no_trecho)

COL_TRECHO_INI, COL_TRECHO_FIM = 4, 100     # D..CV  (97 trechos)
COL_CABO = 102                               # CX
LIN_CABO_INI, LIN_CABO_FIM = 12, 326         # 315 cabos


def _vazio(v):
    return v in (None, "", "-", -1, "-1")


@dataclass
class ProjetoLegado:
    arquivo: str
    premissas: Premissas
    catalogo: Catalogo
    cabos: list[Cabo]
    leitos: list[TrechoLeito]
    eletrodutos: list[TrechoEletroduto]
    # para validação: valores calculados pelo Excel
    cache_cabos: dict = field(default_factory=dict)       # tag -> {DC,DD,DF,DG,DH,DI,B,C}
    cache_leitos: list = field(default_factory=list)      # por coluna: {linha: valor}
    cache_eletrodutos: list = field(default_factory=list)
    divergencias_x: list = field(default_factory=list)    # X digitado ≠ X calculado pela rota
    catalogo_bruto: list = field(default_factory=list)    # linhas D..M da Tabela1


def abrir_planilha(path: str, **kw):
    """Abre mesmo se o arquivo estiver aberto no Excel (copia para uma pasta temporária)."""
    try:
        return load_workbook(path, **kw)
    except PermissionError:
        import os
        import shutil
        import tempfile
        tmp = os.path.join(tempfile.mkdtemp(prefix="ocup_"), os.path.basename(path))
        shutil.copyfile(path, tmp)
        return load_workbook(tmp, **kw)


def carregar(path: str) -> ProjetoLegado:
    wb = abrir_planilha(path, read_only=True, data_only=True)
    ml = wb["MemoriaLeitos"]
    me = wb["MemoriaEletrodutos"]

    L = [list(r) for r in ml.iter_rows(min_row=1, max_row=1470, min_col=1, max_col=114, values_only=True)]
    E = [list(r) for r in me.iter_rows(min_row=1, max_row=363, min_col=1, max_col=114, values_only=True)]
    cel = lambda M, lin, col: M[lin - 1][col - 1]

    p = Premissas(reserva_leito=cel(L, 2, 4), camadas=cel(L, 2, 6), kg_m_100mm=cel(L, 2, 8),
                  vol_comb_max=cel(L, 2, 10), reserva_eletroduto=cel(E, 2, 4),
                  carga_reserva="livre")   # regra de carga com reserva das planilhas

    itens, bruto = [], []
    for lin in range(1001, 1471):
        cod = cel(L, lin, 4)
        if cod:
            itens.append(ItemCatalogo(str(cod), cel(L, lin, 8), cel(L, lin, 11), cel(L, lin, 12)))
            bruto.append(tuple(L[lin - 1][3:13]))
    cat = Catalogo(itens)

    # ---- cabos
    cabos, linha_cabo, cache_cabos = [], {}, {}
    for lin in range(LIN_CABO_INI, LIN_CABO_FIM + 1):
        g = lambda off: cel(L, lin, COL_CABO + off)
        if _vazio(g(0)) or _vazio(g(1)):
            continue
        c = Cabo(tag=str(g(0)), aplicacao=str(g(1)), secao=g(2), n_cabos=g(3), n_condutores=g(4),
                 montagem=str(g(7) or ""), rota=str(g(12) or ""))
        c.resolver(cat)
        cabos.append(c)
        linha_cabo[lin] = c
        # offsets: CX0 CY1 CZ2 DA3 DB4 DC5 DD6 DE7 DF8 DG9 DH10 DI11 DJ12
        cache_cabos[(lin, c.tag)] = {"DC": g(5), "DD": g(6), "DF": g(8), "DG": g(9), "DH": g(10), "DI": g(11),
                                     "B": cel(L, lin, 2), "C": cel(L, lin, 3)}

    proj = ProjetoLegado(path, p, cat, cabos, [], [], cache_cabos, catalogo_bruto=bruto)

    # ---- trechos de leito
    for col in range(COL_TRECHO_INI, COL_TRECHO_FIM + 1):
        nome = cel(L, 6, col)
        if _vazio(nome):
            continue
        t = TrechoLeito(str(nome), str(cel(L, 7, col) or ""), cel(L, 8, col), cel(L, 9, col), cel(L, 10, col),
                        cel(L, 329, col), cel(L, 330, col), cel(L, 344, col), cel(L, 356, col))
        for lin, c in linha_cabo.items():
            x_planilha = str(cel(L, lin, col) or "").upper() == "X"
            x_rota = cabo_passa_no_trecho(t.nome, c.rota)
            if x_planilha != x_rota:
                proj.divergencias_x.append(("leito", t.nome, c.tag, x_planilha, x_rota))
            if x_planilha:                    # a planilha usa o X efetivo (pode ter sido digitado)
                t.cabos.append(c)
        proj.leitos.append(t)
        proj.cache_leitos.append({lin: cel(L, lin, col) for lin in range(332, 363)})

    # ---- trechos de eletroduto (cabos espelhados na linha +1)
    for col in range(COL_TRECHO_INI, COL_TRECHO_FIM + 1):
        nome = cel(E, 6, col)
        if _vazio(nome):
            continue
        e = TrechoEletroduto(str(nome), str(cel(E, 7, col) or ""), str(cel(E, 8, col) or ""), cel(E, 9, col),
                             cel(E, 10, col), cel(E, 11, col), cel(E, 330, col))
        for lin, c in linha_cabo.items():
            if str(cel(E, lin + 1, col) or "").upper() == "X":
                e.cabos.append(c)
        proj.eletrodutos.append(e)
        proj.cache_eletrodutos.append({lin: cel(E, lin, col) for lin in range(332, 350)})
    return proj


# --------------------------------------------------------------------------
# Importação para o modelo de projeto (ocupacao/modelo.py)
# --------------------------------------------------------------------------
def importar_para_projeto(projeto: dict, caminho: str) -> dict:
    """Traz premissas, catálogo, trechos e cabos de uma planilha legada para o projeto.
    A rota de cada cabo vem da matriz de 'X' efetiva da planilha (inclusive X digitados à mão),
    na ordem em que os trechos aparecem no texto da rota. Trechos citados na rota que não existem
    na planilha ficam em 'rota_pendente'."""
    import os
    import re
    from dataclasses import asdict

    from .modelo import agora, indice_nomes, norm, num

    leg = carregar(caminho)
    nome_arq = os.path.basename(caminho)
    rel = {"arquivo": nome_arq, "trechos_novos": [], "trechos_existentes": [], "eletrodutos_sem_cabos": 0,
           "cabos_novos": 0, "cabos_atualizados": 0, "catalogo_novos": 0, "catalogo_alterados": [],
           "rotas_pendentes": [], "cabos_fora_catalogo": [], "premissas": None}

    # premissas: só se o projeto ainda não tem cabos
    if not projeto["cabos"]:
        for k, v in asdict(leg.premissas).items():
            if k not in ("modo", "carga_reserva") and v is not None:
                projeto["premissas"][k] = v
        rel["premissas"] = "importadas da planilha"
    else:
        dif = {k: (projeto["premissas"].get(k), v) for k, v in asdict(leg.premissas).items()
               if k not in ("modo", "carga_reserva") and v is not None and projeto["premissas"].get(k) != v}
        rel["premissas"] = f"mantidas as do projeto; diferenças: {dif}" if dif else "iguais às do projeto"

    # catálogo: códigos usados pelos cabos desta planilha assumem os valores dela
    cat_proj = {}
    for i in projeto["catalogo"]:   # só itens das planilhas (sem marca); itens de fabricante não são alterados
        if not i.get("marca"):
            cat_proj.setdefault(str(i["codigo"]).upper(), i)
    cat_leg = {}
    for r in leg.catalogo_bruto:
        if r[0] and r[7] is not None:
            cat_leg.setdefault(str(r[0]).upper(), {
                "codigo": str(r[0]), "tensao": str(r[0]).split("-")[0], "formacao": r[2], "secao": r[3],
                "d_condutor": r[4], "esp_isolacao": r[5], "d_sobre_isolacao": r[6], "d_externo": r[7],
                "peso_kg_km": r[8], "rcc": r[9], "fonte": nome_arq})
    from .motor import chave_catalogo
    usados = {chave_catalogo(c.aplicacao, c.n_condutores, c.secao) for c in leg.cabos}
    for k, item in cat_leg.items():
        if k not in cat_proj:
            projeto["catalogo"].append(item)
            cat_proj[k] = item
            rel["catalogo_novos"] += 1
        elif k in usados:
            a = cat_proj[k]
            if (a.get("d_condutor"), a.get("d_externo"), a.get("peso_kg_km")) != \
                    (item["d_condutor"], item["d_externo"], item["peso_kg_km"]):
                rel["catalogo_alterados"].append({"codigo": item["codigo"],
                                                  "antes": [a.get("d_condutor"), a.get("d_externo"), a.get("peso_kg_km")],
                                                  "depois": [item["d_condutor"], item["d_externo"], item["peso_kg_km"]]})
                a.update(d_condutor=item["d_condutor"], d_externo=item["d_externo"], peso_kg_km=item["peso_kg_km"],
                         fonte=nome_arq)
    rel["cabos_fora_catalogo"] = [c.tag for c in leg.cabos if c.erro]

    # trechos
    idx = indice_nomes(projeto)
    cpp = projeto["premissas"].get("carga_propria_padrao", 10)
    rel["ajustes_aplicados"] = []

    def ajustar_existente(nome, valores):
        """Trecho da planilha que já existe (ex.: veio do IFC): leva os ajustes da planilha (nº de camadas,
        reserva…) para o trecho/compartimento, sem sobrescrever o que já foi definido no projeto."""
        tipo, alvo = idx[norm(nome)]
        destino = None
        for tr in projeto["trechos"]:
            if tipo == "unidade" and tr["id"] == alvo:
                destino = tr
            for c in tr.get("compartimentos") or []:
                if tipo == "unidade" and f"{tr['id']}-{c['sufixo']}" == alvo:
                    destino = c
        if destino is None:
            return
        feitos = [k for k, v in valores.items() if v is not None and num(destino.get(k)) is None]
        for k in feitos:
            destino[k] = valores[k]
        if feitos:
            rel["ajustes_aplicados"].append(f"{alvo}: " + ", ".join(f"{k.replace('ov_', '')}={valores[k]}" for k in feitos))

    for t in leg.leitos:
        if norm(t.nome) in idx:
            rel["trechos_existentes"].append(t.nome)
            ajustar_existente(t.nome, {"ov_reserva": t.ov_reserva, "ov_camadas": t.ov_camadas,
                                       "ov_kg_m_100mm": t.ov_kg_m_100mm, "ov_vol_comb": t.ov_vol_comb})
            continue
        projeto["trechos"].append({
            "id": t.nome, "tipo": "leito", "aplicacao": t.aplicacao, "largura": t.largura, "altura": None,
            "diametro_mm": None, "diametro_pol": "", "carga_propria": t.carga_leito if t.carga_leito is not None else cpp,
            "comprimento": t.comprimento, "compartimentos": [], "ov_reserva": t.ov_reserva, "ov_camadas": t.ov_camadas,
            "ov_kg_m_100mm": t.ov_kg_m_100mm, "ov_vol_comb": t.ov_vol_comb, "apelidos": [], "origem": "planilha",
            "fonte": nome_arq, "ifc_guids": [], "obs": ""})
        idx[norm(t.nome)] = ("unidade", t.nome)
        rel["trechos_novos"].append(t.nome)
    for e in leg.eletrodutos:
        if not e.cabos:
            rel["eletrodutos_sem_cabos"] += 1
            continue
        if norm(e.nome) in idx:
            rel["trechos_existentes"].append(e.nome)
            ajustar_existente(e.nome, {"ov_reserva": e.ov_reserva})
            continue
        projeto["trechos"].append({
            "id": e.nome, "tipo": "eletroduto", "aplicacao": e.aplicacao, "largura": None, "altura": None,
            "diametro_mm": e.diametro_mm, "diametro_pol": e.diametro_pol,
            "carga_propria": e.carga_eletroduto if e.carga_eletroduto is not None else cpp,
            "comprimento": e.comprimento, "compartimentos": [], "ov_reserva": e.ov_reserva, "ov_camadas": None,
            "ov_kg_m_100mm": None, "ov_vol_comb": None, "apelidos": [], "origem": "planilha", "fonte": nome_arq,
            "ifc_guids": [], "obs": ""})
        idx[norm(e.nome)] = ("unidade", e.nome)
        rel["trechos_novos"].append(e.nome)

    # cabos e rotas (matriz de X efetiva)
    membros = {}
    for t in list(leg.leitos) + list(leg.eletrodutos):
        for c in t.cabos:
            membros.setdefault(c.tag, [])
            if t.nome not in membros[c.tag]:
                membros[c.tag].append(t.nome)
    nomes_leg = [t.nome for t in leg.leitos] + [e.nome for e in leg.eletrodutos]
    por_tag = {c["tag"]: c for c in projeto["cabos"]}
    for c in leg.cabos:
        texto = norm(c.rota)
        rota = sorted(membros.get(c.tag, []), key=lambda n: (texto.find(norm(n)) if norm(n) in texto else 10 ** 9))
        tokens = [x.strip() for x in re.split(r"[;,]", c.rota or "") if x.strip()]
        pend = [x for x in tokens if not any(norm(n) in norm(x) for n in nomes_leg) and x != "-"]
        secao = c.secao
        if isinstance(secao, str):
            try:
                secao = float(secao.replace(",", "."))
                secao = int(secao) if secao.is_integer() else secao
            except ValueError:
                pass
        novo = {"tag": c.tag, "aplicacao": c.aplicacao, "secao": secao, "n_cabos": c.n_cabos,
                "n_condutores": c.n_condutores, "montagem": c.montagem, "rota": rota, "rota_pendente": pend,
                "rota_texto_original": c.rota, "origem": "", "destino": "", "fonte": nome_arq, "obs": ""}
        if pend:
            rel["rotas_pendentes"].append({"tag": c.tag, "itens": pend})
        if c.tag in por_tag:
            por_tag[c.tag].update(novo)
            rel["cabos_atualizados"] += 1
        else:
            projeto["cabos"].append(novo)
            por_tag[c.tag] = novo
            rel["cabos_novos"] += 1

    projeto["historico"].append({"quando": agora(), "acao": "importar_planilha", "arquivo": nome_arq,
                                 "detalhe": {"cabos_novos": rel["cabos_novos"], "trechos_novos": len(rel["trechos_novos"])}})
    return rel
