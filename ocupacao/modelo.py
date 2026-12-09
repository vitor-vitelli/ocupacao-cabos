"""
Modelo de dados do projeto (um JSON por projeto) e cálculo integrado.

Projeto
  premissas   -> mesmas da planilha (+ carga própria padrão e modo legado/corrigido)
  catalogo    -> lista de cabos (codigo, d_condutor, d_externo, peso_kg_km, ...)
  trechos     -> leitos e eletrodutos (do IFC, da planilha ou criados à mão); um leito pode ter
                 COMPARTIMENTOS (ex.: C/I dividido em C e I), cada um calculado como uma unidade
  cabos       -> tag, formação e ROTA (lista de nomes de trechos/compartimentos)
  ifc         -> elementos e conexões lidos do IFC (para 3D, rota automática e gravação de volta)
"""
from __future__ import annotations

import copy
import datetime
import json
import os
import re
from collections import defaultdict
from dataclasses import asdict

from .motor import (carga_reserva_cabos, Cabo, Catalogo, ItemCatalogo, Premissas, TrechoEletroduto, TrechoLeito,
                    calcular_eletroduto, calcular_leito, chave_catalogo)

VERSAO = 1
AQUI = os.path.dirname(os.path.abspath(__file__))

PREMISSAS_PADRAO = {"reserva_leito": 0.20, "camadas": 1, "kg_m_100mm": 10, "vol_comb_max": 3,
                    "reserva_eletroduto": 0.40, "carga_propria_padrao": 10, "modo": "legado",
                    # cabo sem referência escolhida: "fabricante" (catálogo de fabricante, ex.: Prysmian) ou
                    # "planilha" (valores das planilhas P24082, para reproduzir os documentos antigos)
                    "catalogo_preferido": "fabricante",
                    # carga com reserva: "cabos" (N-1997 9.1.3: seção reserva cheia de cabos iguais aos do trecho),
                    # "exigida" (reserva exigida da carga admissível) ou "livre" (toda a largura livre, como as planilhas)
                    "carga_reserva": "cabos",
                    # leito com septo: "leito" (carga do leito inteiro: peso próprio + cabos dos dois lados) ou
                    # "separado" (cada compartimento com o peso próprio inteiro, como as planilhas)
                    "carga_septo": "leito",
                    # tensão de isolamento dos cabos de BT que não dizem a sua ("" = não definida: escolher por cabo)
                    "tensao_bt": "",
                    # instrumentação sem referência escolhida: "TA" (blindagem total) ou "ITA" (blindagem individual
                    # por par e total), dos catálogos Poliron; formação sem ITA usa o TA/MA
                    "instrumentacao_padrao": "TA"}
# Divisão dos leitos de Controle/Instrumentação (septo): [largura total, controle, instrumentação] em mm.
# Larguras fora da tabela: até 200 mm meio a meio; acima, instrumentação ≈ 1/3 (múltiplo de 100 mm).
DIVISAO_CI_PADRAO = [[200, 100, 100], [300, 200, 100], [400, 200, 200], [500, 300, 200], [600, 400, 200],
                     [800, 500, 300], [900, 600, 300], [1000, 700, 300]]
PREMISSAS_PADRAO["divisao_ci"] = DIVISAO_CI_PADRAO

GRAVIDADE = {"PEND": 3, "OK": 2, "SEM CABOS": 1, "": 0}


def agora() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def norm(s) -> str:
    """Normalização para casar nomes de trechos: maiúsculas e sem espaços."""
    return re.sub(r"\s+", "", str(s or "")).upper()


def num(v, padrao=None):
    if v is None or (isinstance(v, str) and not v.strip()):
        return padrao
    if isinstance(v, (int, float)):
        return v
    try:
        x = float(str(v).strip().replace(",", "."))
        return int(x) if x.is_integer() else x
    except ValueError:
        return padrao


def catalogo_padrao() -> list:
    with open(os.path.join(AQUI, "dados", "catalogo_padrao.json"), encoding="utf-8") as fp:
        return json.load(fp)


def novo_projeto(nome: str) -> dict:
    return {
        "versao": VERSAO, "nome": nome, "criado_em": agora(), "atualizado_em": agora(),
        "info": {"titulo": nome, "documento": "", "revisao": "0", "cliente": "", "unidade": "",
                 "responsavel": "", "objetivo": ""},
        "premissas": copy.deepcopy(PREMISSAS_PADRAO),
        "catalogo": catalogo_padrao(),
        "trechos": [], "cabos": [], "ifc": None, "historico": [],
    }


def carregar(caminho: str) -> dict:
    with open(caminho, encoding="utf-8") as fp:
        p = json.load(fp)
    for k, v in PREMISSAS_PADRAO.items():
        p.setdefault("premissas", {}).setdefault(k, copy.deepcopy(v))
    normalizar_ifc(p)
    return p


def salvar(proj: dict, caminho: str):
    proj["atualizado_em"] = agora()
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(proj, fp, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


# --------------------------------------------------------------------------
# Famílias / segregação
# --------------------------------------------------------------------------
FAMILIAS_VALIDAS = ("FORCA", "CONTROLE", "INST", "REDE")


def familia_cabo(aplicacao: str, tipos: list | None = None) -> str:
    """Família de segregação do cabo. 'tipos' = premissas.tipos_cabo (tipos criados pelo usuário:
    [{"codigo": "FO", "nome": "Fibra óptica", "familia": "INST" | "CONTROLE" | "FORCA" | "REDE" | ""}])."""
    a = str(aplicacao or "").upper().strip()
    if a.startswith(("MT", "BT")):
        return "FORCA"
    if a.startswith("CT"):
        return "CONTROLE"
    if a.startswith("INST"):
        return "INST"
    if a == "UTP":   # cabo de rede: só em leitos e eletrodutos de rede (N-1997 9.6.9: redes em bandejamento próprio)
        return "REDE"
    for tp in tipos or []:
        if a and a == str(tp.get("codigo") or "").upper().strip():
            f = str(tp.get("familia") or "").upper()
            return f if f in FAMILIAS_VALIDAS else ""
    return ""


def grupo_cabo(aplicacao: str, tipos: list | None = None) -> tuple:
    """(ordem, título) do grupo do cabo nas tabelas — o mesmo separador da aba Cabos (app.js grupoCabo)."""
    a = str(aplicacao or "").upper().strip()
    if a.startswith("MT"):
        return (0, "Cabos de Média Tensão")
    if a.startswith("BT"):
        return (1, "Cabos de Força (Baixa Tensão)")
    if a.startswith("CT"):
        return (2, "Cabos de Controle")
    if a.startswith("INST"):
        return (3, "Cabos de Instrumentação")
    if a == "UTP":
        return (4, "Cabos de Rede")
    tp = next((t for t in tipos or [] if a and str(t.get("codigo") or "").upper().strip() == a), None)
    if tp:
        return (5, f"Cabos de {tp.get('nome') or tp.get('codigo')}")
    return (6, f"Cabos {a}") if a else (7, "Cabos sem aplicação")


def agrupar_cabos(itens: list, aplicacao_de, tipos: list | None = None) -> list:
    """[(título, [itens])] na ordem dos grupos; dentro do grupo, a ordem original."""
    grupos = {}
    for it in itens:
        grupos.setdefault(grupo_cabo(aplicacao_de(it), tipos), []).append(it)
    return [(g[1], v) for g, v in sorted(grupos.items(), key=lambda kv: kv[0])]


def familias_trecho(aplicacao: str) -> set:
    a = str(aplicacao or "").upper().replace(" ", "")
    if a in ("MT", "BT", "F", "FORCA", "FORÇA"):
        return {"FORCA"}
    if a in ("CT", "C", "CONTROLE", "CTBL"):
        return {"CONTROLE"}
    if a in ("INST", "I", "INSTRUMENTACAO", "INSTRUMENTAÇÃO"):
        return {"INST"}
    if a in ("R", "REDE", "REDES", "UTP"):
        return {"REDE"}
    if a in ("C/I", "CI"):
        return {"CONTROLE", "INST"}
    return set()  # vazio = aceita tudo


def compativel(aplic_cabo: str, aplic_trecho: str, tipos: list | None = None) -> bool:
    fams = familias_trecho(aplic_trecho)
    fc = familia_cabo(aplic_cabo, tipos)
    return not fams or not fc or fc in fams


# --------------------------------------------------------------------------
# Divisão de leitos C/I
# --------------------------------------------------------------------------
def divisao_ci(proj: dict, largura) -> tuple | None:
    """-> (largura_controle, largura_instrumentacao) para um leito C/I de 'largura' mm."""
    w = num(largura)
    if not w:
        return None
    for linha in proj["premissas"].get("divisao_ci") or DIVISAO_CI_PADRAO:
        if len(linha) >= 3 and num(linha[0]) == w:
            return num(linha[1]), num(linha[2])
    if w <= 200:
        h = w / 2
        h = int(h) if float(h).is_integer() else h
        return h, h
    inst = max(100, round(w / 3 / 100) * 100)
    return w - inst, inst


def aplicar_divisao_ci(proj: dict, t: dict) -> bool:
    """Ajusta as larguras dos compartimentos de controle e instrumentação de um leito C/I pela tabela."""
    if t.get("tipo", "leito") != "leito":
        return False
    comps = t.get("compartimentos") or []
    c = next((x for x in comps if familias_trecho(x.get("aplicacao")) == {"CONTROLE"}), None)
    i = next((x for x in comps if familias_trecho(x.get("aplicacao")) == {"INST"}), None)
    d = divisao_ci(proj, t.get("largura"))
    dt = t.get("divisao_tag")   # divisão escrita na TAG do IFC, ex.: LT C/I-3-005(100/100)
    if dt and len(dt) == 2 and num(t.get("largura")) and abs(sum(dt) - num(t.get("largura"))) <= 5:
        d = (num(dt[0]), num(dt[1]))
    if not (c and i and d) or len(comps) != 2:
        return False
    mudou = (num(c.get("largura")), num(i.get("largura"))) != d
    c["largura"], i["largura"] = d
    return mudou


# --------------------------------------------------------------------------
# Unidades de cálculo e resolução de rotas
# --------------------------------------------------------------------------
def unidades(proj: dict) -> dict:
    """id -> unidade de cálculo. Leito com compartimentos gera uma unidade por compartimento ('<id>-<sufixo>')."""
    out = {}
    cpp = proj["premissas"].get("carga_propria_padrao", 10)
    for t in proj["trechos"]:
        base = {"trecho": t["id"], "tipo": t.get("tipo", "leito"), "comprimento": num(t.get("comprimento"), 0) or 0,
                "carga_propria": num(t.get("carga_propria"), cpp),
                "ov_reserva": num(t.get("ov_reserva")), "ov_camadas": num(t.get("ov_camadas")),
                "ov_kg_m_100mm": num(t.get("ov_kg_m_100mm")), "ov_vol_comb": num(t.get("ov_vol_comb")),
                "diametro_mm": num(t.get("diametro_mm")), "diametro_pol": t.get("diametro_pol", "")}
        comps = t.get("compartimentos") or []
        if base["tipo"] == "leito" and comps:
            for c in comps:
                uid = f"{t['id']}-{c['sufixo']}"
                u = dict(base, id=uid, compartimento=c["sufixo"], aplicacao=c.get("aplicacao") or t.get("aplicacao", ""),
                         largura=num(c.get("largura"), 0) or 0)
                for k in ("ov_reserva", "ov_camadas", "ov_kg_m_100mm", "ov_vol_comb"):
                    if num(c.get(k)) is not None:
                        u[k] = num(c.get(k))
                out[uid] = u
        else:
            out[t["id"]] = dict(base, id=t["id"], compartimento=None, aplicacao=t.get("aplicacao", ""),
                                largura=num(t.get("largura"), 0) or 0)
    return out


def nome_base(nome) -> str:
    """Nome do trecho sem a largura/diâmetro do fim: 'LT C/I-2-024(600)' -> 'LT C/I-2-024',
    'EI-2-031-Ø3/4"' -> 'EI-2-031' (listas de cabos costumam citar só a TAG)."""
    n = re.sub(r"\s*-\s*Ø.*$", "", str(nome or "").strip())
    return re.sub(r"(\s*\([^)]*\))+$", "", n).strip()


def indice_nomes(proj: dict) -> dict:
    """nome normalizado -> ("unidade", id) | ("trecho", id)  (trecho com compartimentos: escolhe pela família).
    Também ("base", nome sem largura/diâmetro) -> [alvos], usado quando o nome exato não existe."""
    idx = {}
    for t in proj["trechos"]:
        comps = (t.get("compartimentos") or []) if t.get("tipo", "leito") == "leito" else []
        alvo = ("trecho", t["id"]) if comps else ("unidade", t["id"])
        for n in [t["id"], *(t.get("apelidos") or [])]:
            idx.setdefault(norm(n), alvo)
        b = norm(nome_base(t["id"]))
        if b and b != norm(t["id"]):
            idx.setdefault(("base", b), []).append(alvo)
        for c in comps:
            uid = f"{t['id']}-{c['sufixo']}"
            for n in [uid, *(c.get("apelidos") or [])]:
                idx.setdefault(norm(n), ("unidade", uid))
    return idx


def resolver_rota(cabo: dict, idx: dict, trechos_por_id: dict, tipos: list | None = None) -> tuple[list, list]:
    fam = familia_cabo(cabo.get("aplicacao"), tipos)
    res, pend = [], []
    for item in cabo.get("rota") or []:
        k = idx.get(norm(item))
        # sem o nome exato: a TAG sem largura/diâmetro vale para todos os trechos dela (ex.: LTF-2-002 de 200 e de 600)
        alvos = [k] if k else idx.get(("base", norm(nome_base(item)))) or []
        if not alvos:
            pend.append(item)
            continue
        for tipo, ident in alvos:
            if tipo == "trecho":
                t = trechos_por_id[ident]
                comps = t["compartimentos"]
                escolhido = next((c for c in comps if fam and fam in familias_trecho(c.get("aplicacao"))), comps[0])
                ident = f"{t['id']}-{escolhido['sufixo']}"
            if ident not in res:
                res.append(ident)
    return res, pend


# --------------------------------------------------------------------------
# Cálculo
# --------------------------------------------------------------------------
def premissas_motor(proj) -> Premissas:
    pr = proj["premissas"]
    return Premissas(reserva_leito=num(pr.get("reserva_leito"), 0.2), camadas=num(pr.get("camadas"), 1),
                     kg_m_100mm=num(pr.get("kg_m_100mm"), 10), vol_comb_max=num(pr.get("vol_comb_max"), 3),
                     reserva_eletroduto=num(pr.get("reserva_eletroduto"), 0.4), modo=pr.get("modo", "legado"),
                     carga_reserva=pr.get("carga_reserva") or "exigida")


def _limpo(d: dict) -> dict:
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items()}


def _carga_leito_inteiro(proj: dict, p, unid: dict, membros: dict, res_unid: dict) -> None:
    """Leito com septo: a carga é verificada no leito inteiro (peso próprio + cabos dos dois lados),
    contra a carga admissível da largura total; o resultado vale para todos os compartimentos."""
    por_trecho = defaultdict(list)
    for uid, u in unid.items():
        if u["tipo"] == "leito" and u["compartimento"] is not None:
            por_trecho[u["trecho"]].append(uid)
    tpid = {t["id"]: t for t in proj["trechos"]}
    for tid, uids in por_trecho.items():
        t = tpid[tid]
        sk = sum(c.kg_m or 0 for uid in uids for c in membros.get(uid, []) if c.erro is None)
        if not sk:
            continue
        larg = num(t.get("largura")) or sum(unid[uid]["largura"] or 0 for uid in uids)
        kgadm = num(t.get("ov_kg_m_100mm")) or p.kg_m_100mm
        cap = kgadm * larg / 100 if larg else None
        if not cap:
            continue
        carga = sk + (unid[uids[0]]["carga_propria"] or 0)
        res = 0.0
        for uid in uids:
            u, r = unid[uid], res_unid[uid]
            cap_mm = (u["largura"] or 0) * (u["ov_camadas"] if u["ov_camadas"] is not None else p.camadas)
            if p.carga_reserva == "cabos":
                cs = [c for c in membros.get(uid, []) if c.erro is None]
                res += carga_reserva_cabos(sum(c.kg_m or 0 for c in cs), sum(c.largura_mm or 0 for c in cs),
                                           u["ov_reserva"] if u["ov_reserva"] is not None else p.reserva_leito,
                                           u["largura"] or 0,
                                           u["ov_camadas"] if u["ov_camadas"] is not None else p.camadas)
                continue
            if p.carga_reserva == "livre":
                lr = cap_mm - (r.get("ocupacao_mm") or 0)
            else:
                lr = (u["ov_reserva"] if u["ov_reserva"] is not None else p.reserva_leito) * (u["largura"] or 0)
            kg_res = (u["ov_kg_m_100mm"] or p.kg_m_100mm) if p.modo == "corrigido" else p.kg_m_100mm
            res += abs(lr * kg_res / 100)
        carga_pct, res_pct = carga / cap, res / cap
        st_c = "OK" if carga_pct <= 1 else "PEND"
        st_r = "OK" if carga_pct + res_pct <= 1 else "PEND"
        st_g = "OK" if st_c == st_r == "OK" else "PEND"
        for uid in uids:
            d = res_unid[uid]
            d.update(carga_kg_m=carga, carga_pct=carga_pct, st_carga=st_c, reserva_perm_kg_m=cap - carga,
                     reserva_100_kg_m=res, reserva_carga_pct=res_pct, st_reserva_carga=st_r, st_geral_carga=st_g,
                     carga_leito_inteiro=True, carga_adm_kg_m=cap)
            if d["status"] != "SEM CABOS":
                d["status"] = "OK" if (d.get("st_geral_ocupacao"), st_g, d.get("st_geral_vol")) == ("OK", "OK", "OK") else "PEND"
            res_unid[uid] = _limpo(d)


def calcular(proj: dict) -> dict:
    p = premissas_motor(proj)
    cat = Catalogo([ItemCatalogo(str(i["codigo"]), num(i.get("d_condutor")), num(i.get("d_externo")),
                                 num(i.get("peso_kg_km")), str(i.get("marca") or ""), str(i.get("referencia") or ""),
                                 bool(i.get("padrao")), str(i.get("tensao_isolamento") or ""))
                    for i in proj["catalogo"] if i.get("codigo")],
                   preferir_fabricante=proj["premissas"].get("catalogo_preferido", "fabricante") != "planilha",
                   pref_inst=proj["premissas"].get("instrumentacao_padrao") or "TA")
    unid = unidades(proj)
    idx = indice_nomes(proj)
    tpid = {t["id"]: t for t in proj["trechos"]}
    tipos = (proj.get("premissas") or {}).get("tipos_cabo") or []
    p_tensao_bt = (proj.get("premissas") or {}).get("tensao_bt") or ""

    membros = defaultdict(list)
    res_cabos, motor_cabos = {}, {}
    for c in proj["cabos"]:
        cm = Cabo(tag=str(c.get("tag", "")), aplicacao=str(c.get("aplicacao") or ""),
                  secao=num(c.get("secao"), c.get("secao")), n_cabos=num(c.get("n_cabos"), 1),
                  n_condutores=num(c.get("n_condutores"), c.get("n_condutores")),
                  montagem=str(c.get("montagem") or "L").upper(), referencia=str(c.get("referencia") or ""),
                  tensao=str(c.get("tensao") or "").strip())
        if not cm.tensao and not cm.referencia and str(cm.aplicacao).upper() == "BT":
            cm.tensao = str(p_tensao_bt or "")
        if cm.aplicacao and cm.secao not in (None, "") and cm.n_condutores not in (None, ""):
            cm.resolver(cat)
        else:
            cm.erro = "Formação incompleta (aplicação, seção e nº de condutores)"
        rota, pend = resolver_rota(c, idx, tpid, tipos)
        pend += [x for x in c.get("rota_pendente") or [] if x not in pend]   # textos da rota legada sem trecho
        incompat = [u for u in rota if u in unid and not compativel(cm.aplicacao, unid[u]["aplicacao"], tipos)]
        for u in rota:
            membros[u].append(cm)
        motor_cabos[cm.tag] = cm
        res_cabos[cm.tag] = {
            "chave": chave_catalogo(cm.aplicacao, cm.n_condutores, cm.secao) if cm.aplicacao else "",
            "d_condutor": cm.d_condutor, "d_externo": cm.d_externo, "peso_kg_km": cm.peso_kg_km,
            "largura_mm": cm.largura_mm, "kg_m": cm.kg_m, "vol_comb": cm.vol_comb, "area_mm2": cm.area_mm2,
            "erro": cm.erro, "rota": rota, "pendentes": pend, "segregacao": incompat,
            "marca": cm.item.marca if cm.item else "", "referencia": cm.item.rotulo if cm.item else "",
            "opcoes": [o.rotulo for o in cat.opcoes(chave_catalogo(cm.aplicacao, cm.n_condutores, cm.secao))]
            if cm.aplicacao else [],
            "tensao": cm.item.tensao if cm.item else "",
            "tensoes": cat.tensoes(chave_catalogo(cm.aplicacao, cm.n_condutores, cm.secao)) if cm.aplicacao else [],
            # várias tensões possíveis e nada que decida (referência, tensão do cabo, premissa ou item padrão)
            "tensao_indefinida": bool(cm.item and cm.item.marca and not cm.referencia and not cm.tensao
                                      and not cm.item.padrao
                                      and len(cat.tensoes(chave_catalogo(cm.aplicacao, cm.n_condutores, cm.secao))) > 1),
        }

    res_unid = {}
    for uid, u in unid.items():
        cabos = membros.get(uid, [])
        validos = [c for c in cabos if c.erro is None]
        if u["tipo"] == "eletroduto":
            r = calcular_eletroduto(TrechoEletroduto(uid, u["aplicacao"], u["diametro_pol"], u["diametro_mm"] or 0,
                                                     u["carga_propria"], u["comprimento"], u["ov_reserva"], cabos), p)
            d = asdict(r)
            d["status"] = "SEM CABOS" if not validos else r.status_final
        else:
            r = calcular_leito(TrechoLeito(uid, u["aplicacao"], u["largura"], u["carga_propria"], u["comprimento"],
                                           u["ov_reserva"], u["ov_camadas"], u["ov_kg_m_100mm"], u["ov_vol_comb"],
                                           cabos), p)
            d = asdict(r)
            d["status"] = "SEM CABOS" if not validos else r.status_final
        d.update(id=uid, trecho=u["trecho"], tipo=u["tipo"], compartimento=u["compartimento"],
                 aplicacao=u["aplicacao"], largura=u["largura"], diametro_mm=u["diametro_mm"],
                 diametro_pol=u["diametro_pol"], comprimento=u["comprimento"], carga_propria=u["carga_propria"],
                 cabos=[c.tag for c in cabos], n_cabos=len(cabos))
        res_unid[uid] = _limpo(d)

    if (proj.get("premissas") or {}).get("carga_septo", "leito") != "separado":
        _carga_leito_inteiro(proj, p, unid, membros, res_unid)

    # comprimentos dos cabos (B e C da planilha)
    for tag, rc in res_cabos.items():
        tipos = ("leito", "eletroduto") if p.modo == "corrigido" else ("leito",)   # [OBS-6]
        b = sum(unid[u]["comprimento"] for u in rc["rota"] if u in unid and unid[u]["tipo"] in tipos)
        rc["comprimento_circuito"] = round(b, 3) if b else None
        rc["comprimento_cabos"] = round(b * (motor_cabos[tag].n_cabos or 1), 3) if b else None
        res_cabos[tag] = _limpo(rc)

    # resumo por trecho físico
    res_trechos = {}
    for t in proj["trechos"]:
        us = [res_unid[u] for u in res_unid if res_unid[u]["trecho"] == t["id"]]
        st = max((x["status"] for x in us), key=lambda s: GRAVIDADE.get(s, 0), default="")
        ocup = [x.get("ocupacao_pct") for x in us if x.get("ocupacao_pct") is not None]
        res_trechos[t["id"]] = {"status": st, "ocupacao_pct": max(ocup) if ocup else None,
                                "n_cabos": len({c for x in us for c in x["cabos"]}),
                                "unidades": [x["id"] for x in us]}

    # status por elemento IFC (3D e gravação no IFC)
    res_elem = {}
    ifc = proj.get("ifc") or {}
    for t in proj["trechos"]:
        for g in t.get("ifc_guids") or []:
            res_elem[g] = {"trecho": t["id"], **{k: res_trechos[t["id"]][k] for k in ("status", "ocupacao_pct")}}
    viz = defaultdict(set)
    for a, b in ifc.get("conexoes") or []:
        viz[a].add(b); viz[b].add(a)
    seg_trecho = {g: r["trecho"] for g, r in res_elem.items()}   # só segmentos
    for e in ifc.get("elementos") or []:
        if e["categoria"] == "conexao" and e["guid"] not in res_elem:
            ts = sorted({seg_trecho[v] for v in viz[e["guid"]] if v in seg_trecho})
            if ts:
                st = max((res_trechos[x]["status"] for x in ts), key=lambda s: GRAVIDADE.get(s, 0))
                oc = [res_trechos[x]["ocupacao_pct"] for x in ts if res_trechos[x]["ocupacao_pct"] is not None]
                res_elem[e["guid"]] = {"trecho": " / ".join(ts), "status": st, "ocupacao_pct": max(oc) if oc else None,
                                       "conexao": True}

    cont = defaultdict(int)
    for x in res_unid.values():
        cont[x["status"]] += 1
    resumo = {
        "n_trechos": len(proj["trechos"]), "n_unidades": len(res_unid), "n_cabos": len(proj["cabos"]),
        "unidades_ok": cont["OK"], "unidades_pend": cont["PEND"], "unidades_sem_cabos": cont["SEM CABOS"],
        "cabos_sem_rota": sum(1 for r in res_cabos.values() if not r["rota"]),
        "cabos_com_pendencia": sum(1 for r in res_cabos.values() if r["pendentes"]),
        "cabos_com_erro": sum(1 for r in res_cabos.values() if r["erro"]),
        "cabos_segregacao": sum(1 for r in res_cabos.values() if r["segregacao"]),
        "cabos_tensao_indefinida": sum(1 for r in res_cabos.values() if r.get("tensao_indefinida")),
        "trechos_sem_ifc": sum(1 for t in proj["trechos"] if not t.get("ifc_guids")),
        "modo": p.modo,
    }
    return {"unidades": res_unid, "trechos": res_trechos, "cabos": res_cabos, "elementos": res_elem,
            "resumo": resumo, "calculado_em": agora()}


# --------------------------------------------------------------------------
# Operações sobre o projeto
# --------------------------------------------------------------------------
MODELO_LEGADO = "modelo"   # id do modelo dos projetos de um IFC só (arquivos modelo.ifc / modelo.glb)


def normalizar_ifc(proj: dict) -> dict | None:
    """Projetos antigos guardavam um único IFC; passa para a forma com 'modelos' (vários arquivos).
    Cada elemento leva 'modelo' e cada trecho guarda o que veio de cada arquivo em 'ifc_por_modelo'."""
    ifc = proj.get("ifc")
    if not ifc or "modelos" in ifc:
        return ifc
    mid = MODELO_LEGADO
    for e in ifc.get("elementos") or []:
        e.setdefault("modelo", mid)
    ifc["modelos"] = [{
        "id": mid, "nome": ifc.get("nome_original") or ifc.get("arquivo") or "modelo.ifc",
        "arquivo": ifc.get("arquivo") or "modelo.ifc", "glb": ifc.get("glb"), "schema": ifc.get("schema"),
        "importado_em": ifc.get("importado_em"), "diagnostico": ifc.get("diagnostico") or {},
        "n_elementos": len(ifc.get("elementos") or []),
    }]
    for t in proj["trechos"]:
        if t.get("ifc_guids"):
            t["ifc_por_modelo"] = {mid: {"ifc_guids": list(t["ifc_guids"]), "comprimento": t.get("comprimento") or 0,
                                         "partes": t.get("partes") or 1, "n_segmentos": t.get("n_segmentos") or 0}}
    return ifc


def _recompor_trecho(t: dict, partes: int | None = None):
    pm = t.get("ifc_por_modelo") or {}
    if not pm:
        t.update(ifc_guids=[], n_segmentos=0, partes=0)
        return
    t["ifc_guids"] = [g for m in pm.values() for g in m["ifc_guids"]]
    t["comprimento"] = round(sum(float(m.get("comprimento") or 0) for m in pm.values()), 3)
    t["n_segmentos"] = sum(int(m.get("n_segmentos") or 0) for m in pm.values())
    t["partes"] = partes if partes is not None else sum(int(m.get("partes") or 1) for m in pm.values())
    t["ausente_no_ifc"] = False


def _partes_combinadas(ifc: dict, trechos: list) -> dict:
    """Nº de partes desconexas de trechos que estão em mais de um arquivo, já com as ligações entre arquivos."""
    import networkx as nx
    if not trechos:
        return {}
    G = nx.Graph()
    seg = set()
    for e in ifc.get("elementos") or []:
        if e.get("categoria") in ("segmento", "conexao"):
            G.add_node(e["guid"])
            if e["categoria"] == "segmento":
                seg.add(e["guid"])
    G.add_edges_from(tuple(c) for c in ifc.get("conexoes") or [])
    conex = [g for g in G.nodes if g not in seg]
    out = {}
    for t in trechos:
        meus = set(t["ifc_guids"])
        sub = G.subgraph(meus | set(conex))
        out[t["id"]] = sum(1 for c in nx.connected_components(sub) if c & meus)
    return out


def _ligacoes_entre_modelos(ifc: dict, mid: str, tol_m: float) -> list:
    """Liga portas do modelo 'mid' a portas de outros modelos que estejam a até tol_m (divisa entre arquivos)."""
    import numpy as np
    from scipy.spatial import cKDTree
    pts, dono, mod = [], [], []
    for e in ifc.get("elementos") or []:
        if e.get("categoria") not in ("segmento", "conexao"):
            continue
        for q in e.get("portas") or []:
            pts.append(q[:3]); dono.append(e["guid"]); mod.append(e.get("modelo"))
    if len(pts) < 2:
        return []
    out = set()
    for i, j in cKDTree(np.asarray(pts, float)).query_pairs(max(tol_m, 1e-6)):
        if mod[i] != mod[j] and mid in (mod[i], mod[j]) and dono[i] != dono[j]:
            out.add(tuple(sorted((dono[i], dono[j]))))
    return [list(x) for x in sorted(out)]


def _resumir_ifc(ifc: dict, trechos: list | None = None):
    """Campos de topo (compatíveis com o formato antigo) a partir da lista de modelos."""
    ms = ifc["modelos"]
    cont = defaultdict(int)
    avisos = []
    na_divisa = {t["id"] for t in trechos or [] if len(t.get("ifc_por_modelo") or {}) > 1}
    for m in ms:
        for k, v in ((m.get("diagnostico") or {}).get("contagem") or {}).items():
            cont[k] += v
        pre = f"[{m['nome']}] " if len(ms) > 1 else ""
        for a in (m.get("diagnostico") or {}).get("avisos") or []:
            x = re.match(r"Trecho '(.+)' aparece em \d+ partes", a)
            if x and x.group(1) in na_divisa:   # vale o aviso com os arquivos somados (abaixo)
                continue
            avisos.append(pre + a)
    for t in trechos or []:
        if t["id"] in na_divisa and (t.get("partes") or 1) > 1:
            avisos.append(f"Trecho '{t['id']}' aparece em {t['partes']} partes desconectadas, somando os arquivos.")
    ultimo = max(ms, key=lambda m: m.get("importado_em") or "")
    de = {e["guid"]: e.get("modelo") for e in ifc.get("elementos") or []}
    lig = defaultdict(int)
    for a, b in ifc.get("conexoes") or []:
        if de.get(a) != de.get(b):
            lig[de.get(a)] += 1
            lig[de.get(b)] += 1
    for m in ms:
        m["ligacoes_entre_arquivos"] = lig[m["id"]] if len(ms) > 1 else None
    ifc.update(arquivo=ms[0]["arquivo"], glb=ms[0].get("glb"), nome_original=", ".join(m["nome"] for m in ms),
               schema=", ".join(dict.fromkeys(str(m.get("schema") or "") for m in ms)),
               importado_em=ultimo.get("importado_em"))
    ifc["diagnostico"] = {"contagem": dict(cont), "avisos": avisos, "n_conexoes": len(ifc.get("conexoes") or []),
                          "candidatos_tag": (ultimo.get("diagnostico") or {}).get("candidatos_tag", [])}


def aplicar_leitura_ifc(proj: dict, leitura: dict, arquivo_rel: str, glb_rel: str | None,
                        modelo_id: str = MODELO_LEGADO, nome: str | None = None) -> dict:
    """Mescla os trechos lidos de UM arquivo IFC no projeto, preservando o que o usuário editou.
    O projeto pode ter vários arquivos (ex.: um por CW): cada um é um 'modelo'. Reimportar um arquivo
    substitui só o que veio dele; um trecho com a mesma TAG em arquivos diferentes é somado."""
    rel = {"novos": [], "atualizados": [], "ausentes": []}
    ifc = normalizar_ifc(proj)
    if ifc is None:
        ifc = proj["ifc"] = {"modelos": [], "elementos": [], "conexoes": [], "contexto_guids": []}
    mid = modelo_id
    antigos = {e["guid"] for e in ifc["elementos"] if e.get("modelo") == mid}
    ctx_antigo = set(next((m.get("contexto_guids") or [] for m in ifc["modelos"] if m["id"] == mid), []))

    # elementos: os de outros arquivos ficam; GUIDs repetidos (mesmo objeto em dois arquivos) ficam no primeiro
    outros = [e for e in ifc["elementos"] if e.get("modelo") != mid]
    ja = {e["guid"] for e in outros}
    novos_el, repetidos = [], 0
    for e in leitura["elementos"]:
        if e["guid"] in ja:
            repetidos += 1
            continue
        novos_el.append(dict(e, modelo=mid))
    meus = {e["guid"]: e for e in novos_el}
    ifc["elementos"] = outros + novos_el
    ifc["conexoes"] = [c for c in ifc["conexoes"] if c[0] not in antigos and c[1] not in antigos]
    ifc["conexoes"] += [c for c in leitura["conexoes"] if c[0] in meus and c[1] in meus]
    tol = (leitura.get("perfil") or {}).get("tolerancia_portas_mm", 10) / 1000
    entre = _ligacoes_entre_modelos(ifc, mid, tol)
    vistas = {tuple(c) for c in ifc["conexoes"]}
    ifc["conexoes"] += [c for c in entre if tuple(c) not in vistas]
    ifc["contexto_guids"] = [g for g in ifc.get("contexto_guids") or [] if g not in ctx_antigo] + \
        list(leitura.get("contexto_guids") or [])

    # trechos
    idx = {norm(t["id"]): t for t in proj["trechos"]}
    for t in proj["trechos"]:
        for a in t.get("apelidos") or []:
            idx.setdefault(norm(a), t)
    vistos, tocados = set(), []
    cpp = proj["premissas"].get("carga_propria_padrao", 10)
    for ti in leitura["trechos"]:
        guids = [g for g in ti["ifc_guids"] if g in meus]
        if not guids:
            continue
        t = idx.get(norm(ti["id"]))
        if t is None:
            t = {"id": ti["id"], "tipo": ti["tipo"], "aplicacao": ti["aplicacao"], "largura": ti["largura"],
                 "altura": ti["altura"], "diametro_mm": ti["diametro_mm"], "diametro_pol": ti["diametro_pol"],
                 "carga_propria": cpp, "comprimento": ti["comprimento"], "compartimentos": ti["compartimentos"],
                 "ov_reserva": None, "ov_camadas": None, "ov_kg_m_100mm": None, "ov_vol_comb": None,
                 "apelidos": [], "origem": "ifc", "obs": ""}
            if ti.get("divisao_tag"):
                t["divisao_tag"] = ti["divisao_tag"]
            aplicar_divisao_ci(proj, t)
            proj["trechos"].append(t)
            idx[norm(t["id"])] = t
            rel["novos"].append(ti["id"])
        elif t["id"] not in vistos:
            rel["atualizados"].append(t["id"])
            if not t.get("largura"):
                t["largura"] = ti["largura"]
            if not t.get("diametro_mm"):
                t["diametro_mm"], t["diametro_pol"] = ti["diametro_mm"], ti["diametro_pol"]
            if ti.get("divisao_tag") and not t.get("divisao_tag"):
                t["divisao_tag"] = ti["divisao_tag"]
                aplicar_divisao_ci(proj, t)
            if ti.get("altura"):
                t["altura"] = ti["altura"]
        comp = ti["comprimento"] if len(guids) == len(ti["ifc_guids"]) else \
            round(sum(float(meus[g].get("comprimento") or 0) for g in guids), 3)
        pm = t.setdefault("ifc_por_modelo", {})
        if t["id"] in vistos and mid in pm:   # duas TAGs do arquivo caíram no mesmo trecho (apelido)
            m = pm[mid]
            m.update(ifc_guids=m["ifc_guids"] + guids, comprimento=round(m["comprimento"] + comp, 3),
                     partes=m["partes"] + ti["partes"], n_segmentos=m["n_segmentos"] + len(guids))
        else:
            pm[mid] = {"ifc_guids": guids, "comprimento": comp, "partes": ti["partes"], "n_segmentos": len(guids)}
        vistos.add(t["id"])
        tocados.append(t)
    for t in proj["trechos"]:
        pm = t.get("ifc_por_modelo") or {}
        if mid in pm and t["id"] not in vistos:
            del pm[mid]
            _recompor_trecho(t)
            if not pm:
                t["ausente_no_ifc"] = True
                rel["ausentes"].append(t["id"])
    multi = [t for t in proj["trechos"] if len(t.get("ifc_por_modelo") or {}) > 1]
    for t in tocados:
        _recompor_trecho(t)
    partes = _partes_combinadas(ifc, multi)
    for t in multi:
        _recompor_trecho(t, partes.get(t["id"]))

    # registro do arquivo
    diag = dict(leitura["diagnostico"])
    if repetidos:
        diag["avisos"] = list(diag.get("avisos") or []) + [
            f"{repetidos} elementos já existiam em outro arquivo do projeto (mesmo GUID) e foram ignorados."]
    reg = {"id": mid, "nome": nome or os.path.basename(arquivo_rel), "arquivo": arquivo_rel, "glb": glb_rel,
           "schema": leitura["schema"], "importado_em": agora(), "diagnostico": diag,
           "n_elementos": len(novos_el), "n_trechos": len(vistos),
           "contexto_guids": list(leitura.get("contexto_guids") or [])}
    ms = ifc["modelos"]
    i = next((k for k, m in enumerate(ms) if m["id"] == mid), None)
    if i is None:
        ms.append(reg)
    else:
        ms[i] = reg
    ifc["perfil"] = leitura["perfil"]
    if ifc.get("offset") is None:
        ifc["offset"] = (leitura.get("glb") or {}).get("offset")
    _resumir_ifc(ifc, proj["trechos"])
    proj["historico"].append({"quando": agora(), "acao": "importar_ifc",
                              "detalhe": {"arquivo": reg["nome"], **{k: len(v) for k, v in rel.items()}}})
    return rel


def remover_modelo_ifc(proj: dict, mid: str) -> dict:
    """Tira um arquivo IFC do projeto. Trechos que só existiam nele ficam marcados como ausentes."""
    ifc = normalizar_ifc(proj)
    if not ifc or not any(m["id"] == mid for m in ifc["modelos"]):
        raise ValueError("Arquivo IFC não encontrado no projeto.")
    reg = next(m for m in ifc["modelos"] if m["id"] == mid)
    guids = {e["guid"] for e in ifc["elementos"] if e.get("modelo") == mid}
    ifc["elementos"] = [e for e in ifc["elementos"] if e.get("modelo") != mid]
    ifc["conexoes"] = [c for c in ifc["conexoes"] if c[0] not in guids and c[1] not in guids]
    ctx = set(reg.get("contexto_guids") or [])
    ifc["contexto_guids"] = [g for g in ifc.get("contexto_guids") or [] if g not in ctx]
    ifc["modelos"] = [m for m in ifc["modelos"] if m["id"] != mid]
    ausentes = []
    for t in proj["trechos"]:
        pm = t.get("ifc_por_modelo") or {}
        if mid in pm:
            del pm[mid]
            _recompor_trecho(t)
            if not pm:
                t["ausente_no_ifc"] = True
                ausentes.append(t["id"])
    if ifc["modelos"]:
        multi = [t for t in proj["trechos"] if len(t.get("ifc_por_modelo") or {}) > 1]
        partes = _partes_combinadas(ifc, multi)
        for t in multi:
            _recompor_trecho(t, partes.get(t["id"]))
        _resumir_ifc(ifc, proj["trechos"])
    else:
        proj["ifc"] = None
    proj["historico"].append({"quando": agora(), "acao": "remover_ifc", "detalhe": {"arquivo": reg["nome"],
                                                                                   "ausentes": len(ausentes)}})
    return {"removido": reg, "ausentes": ausentes}


def renomear_trecho(proj: dict, antigo: str, novo: str):
    if any(norm(t["id"]) == norm(novo) for t in proj["trechos"] if t["id"] != antigo):
        raise ValueError(f"Já existe um trecho chamado '{novo}'.")
    t = next(t for t in proj["trechos"] if t["id"] == antigo)
    t["id"] = novo
    t.setdefault("apelidos", [])
    if antigo not in t["apelidos"]:
        t["apelidos"].append(antigo)
    mapa = {norm(antigo): novo}
    for c in t.get("compartimentos") or []:
        mapa[norm(f"{antigo}-{c['sufixo']}")] = f"{novo}-{c['sufixo']}"
    for cb in proj["cabos"]:
        cb["rota"] = [mapa.get(norm(x), x) for x in cb.get("rota") or []]


def vincular_trecho(proj: dict, origem: str, destino: str) -> dict:
    """Junta o trecho 'origem' (ex.: vindo da planilha) a 'destino' (trecho ou compartimento do IFC).
    As rotas que citavam a origem passam a citar o destino e o nome antigo vira apelido."""
    idx = indice_nomes(proj)
    if norm(destino) not in idx:
        raise ValueError(f"Destino '{destino}' não existe.")
    tipo, alvo = idx[norm(destino)]
    t_orig = next((t for t in proj["trechos"] if norm(t["id"]) == norm(origem)), None)
    nomes_orig = {norm(origem)} | ({norm(a) for a in t_orig.get("apelidos", [])} if t_orig else set())
    n = 0
    for cb in proj["cabos"]:
        nova = []
        for x in cb.get("rota") or []:
            if norm(x) in nomes_orig:
                x = alvo
                n += 1
            if x not in nova:
                nova.append(x)
        cb["rota"] = nova
    # registra apelido no destino
    t_dest_id = alvo if tipo == "trecho" else next(u["trecho"] for k, u in unidades(proj).items() if k == alvo)
    t_dest = next(t for t in proj["trechos"] if t["id"] == t_dest_id)
    if tipo == "unidade" and alvo != t_dest_id:
        comp = next(c for c in t_dest["compartimentos"] if f"{t_dest_id}-{c['sufixo']}" == alvo)
        comp.setdefault("apelidos", []).append(origem)
    else:
        t_dest.setdefault("apelidos", []).append(origem)
    if t_orig is not None and t_orig is not t_dest and not t_orig.get("ifc_guids"):
        # herda overrides que o usuário tinha definido na planilha, se o destino não tiver
        for k in ("ov_reserva", "ov_camadas", "ov_kg_m_100mm", "ov_vol_comb"):
            if t_dest.get(k) is None and t_orig.get(k) is not None:
                t_dest[k] = t_orig[k]
        proj["trechos"].remove(t_orig)
    return {"rotas_alteradas": n}


def sugerir_vinculos(proj: dict, limite: int = 3) -> dict:
    """Para cada trecho sem IFC, sugere trechos/compartimentos do IFC por semelhança de nome."""
    import difflib

    alvos = []
    for k, u in unidades(proj).items():
        t = next(t for t in proj["trechos"] if t["id"] == u["trecho"])
        if t.get("ifc_guids"):
            alvos.append(k)
            if u["compartimento"]:
                alvos.append(u["trecho"])
    alvos = sorted(set(alvos))

    def chave(s):
        return re.sub(r"[^A-Z0-9/]", "", norm(s))

    out = {}
    for t in proj["trechos"]:
        if t.get("ifc_guids"):
            continue
        ns = chave(t["id"])
        cands = sorted(alvos, key=lambda a: -difflib.SequenceMatcher(None, ns, chave(a)).ratio())[:limite]
        out[t["id"]] = cands
    return out
