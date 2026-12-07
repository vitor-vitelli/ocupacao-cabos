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

from .motor import (Cabo, Catalogo, ItemCatalogo, Premissas, TrechoEletroduto, TrechoLeito,
                    calcular_eletroduto, calcular_leito, chave_catalogo)

VERSAO = 1
AQUI = os.path.dirname(os.path.abspath(__file__))

PREMISSAS_PADRAO = {"reserva_leito": 0.20, "camadas": 1, "kg_m_100mm": 10, "vol_comb_max": 3,
                    "reserva_eletroduto": 0.40, "carga_propria_padrao": 10, "modo": "legado"}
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
def familia_cabo(aplicacao: str) -> str:
    a = str(aplicacao or "").upper()
    if a.startswith(("MT", "BT")):
        return "FORCA"
    if a.startswith("CT"):
        return "CONTROLE"
    if a.startswith("INST"):
        return "INST"
    return ""


def familias_trecho(aplicacao: str) -> set:
    a = str(aplicacao or "").upper().replace(" ", "")
    if a in ("MT", "BT", "F", "FORCA", "FORÇA"):
        return {"FORCA"}
    if a in ("CT", "C", "CONTROLE", "CTBL"):
        return {"CONTROLE"}
    if a in ("INST", "I", "INSTRUMENTACAO", "INSTRUMENTAÇÃO"):
        return {"INST"}
    if a in ("C/I", "CI"):
        return {"CONTROLE", "INST"}
    return set()  # vazio = aceita tudo


def compativel(aplic_cabo: str, aplic_trecho: str) -> bool:
    fams = familias_trecho(aplic_trecho)
    fc = familia_cabo(aplic_cabo)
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


def indice_nomes(proj: dict) -> dict:
    """nome normalizado -> ("unidade", id) | ("trecho", id)  (trecho com compartimentos: escolhe pela família)."""
    idx = {}
    for t in proj["trechos"]:
        comps = (t.get("compartimentos") or []) if t.get("tipo", "leito") == "leito" else []
        alvo = ("trecho", t["id"]) if comps else ("unidade", t["id"])
        for n in [t["id"], *(t.get("apelidos") or [])]:
            idx.setdefault(norm(n), alvo)
        for c in comps:
            uid = f"{t['id']}-{c['sufixo']}"
            for n in [uid, *(c.get("apelidos") or [])]:
                idx.setdefault(norm(n), ("unidade", uid))
    return idx


def resolver_rota(cabo: dict, idx: dict, trechos_por_id: dict) -> tuple[list, list]:
    fam = familia_cabo(cabo.get("aplicacao"))
    res, pend = [], []
    for item in cabo.get("rota") or []:
        k = idx.get(norm(item))
        if not k:
            pend.append(item)
            continue
        tipo, ident = k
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
                     reserva_eletroduto=num(pr.get("reserva_eletroduto"), 0.4), modo=pr.get("modo", "legado"))


def _limpo(d: dict) -> dict:
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items()}


def calcular(proj: dict) -> dict:
    p = premissas_motor(proj)
    cat = Catalogo([ItemCatalogo(str(i["codigo"]), num(i.get("d_condutor")), num(i.get("d_externo")),
                                 num(i.get("peso_kg_km")), str(i.get("marca") or ""), str(i.get("referencia") or ""),
                                 bool(i.get("padrao"))) for i in proj["catalogo"] if i.get("codigo")])
    unid = unidades(proj)
    idx = indice_nomes(proj)
    tpid = {t["id"]: t for t in proj["trechos"]}

    membros = defaultdict(list)
    res_cabos, motor_cabos = {}, {}
    for c in proj["cabos"]:
        cm = Cabo(tag=str(c.get("tag", "")), aplicacao=str(c.get("aplicacao") or ""),
                  secao=num(c.get("secao"), c.get("secao")), n_cabos=num(c.get("n_cabos"), 1),
                  n_condutores=num(c.get("n_condutores"), c.get("n_condutores")),
                  montagem=str(c.get("montagem") or "L").upper(), referencia=str(c.get("referencia") or ""))
        if cm.aplicacao and cm.secao not in (None, "") and cm.n_condutores not in (None, ""):
            cm.resolver(cat)
        else:
            cm.erro = "Formação incompleta (aplicação, seção e nº de condutores)"
        rota, pend = resolver_rota(c, idx, tpid)
        pend += [x for x in c.get("rota_pendente") or [] if x not in pend]   # textos da rota legada sem trecho
        incompat =[u for u in rota if u in unid and not compativel(cm.aplicacao, unid[u]["aplicacao"])]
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
        "trechos_sem_ifc": sum(1 for t in proj["trechos"] if not t.get("ifc_guids")),
        "modo": p.modo,
    }
    return {"unidades": res_unid, "trechos": res_trechos, "cabos": res_cabos, "elementos": res_elem,
            "resumo": resumo, "calculado_em": agora()}


# --------------------------------------------------------------------------
# Operações sobre o projeto
# --------------------------------------------------------------------------
def aplicar_leitura_ifc(proj: dict, leitura: dict, arquivo_rel: str, glb_rel: str | None) -> dict:
    """Mescla os trechos lidos do IFC no projeto, preservando o que o usuário editou."""
    rel = {"novos": [], "atualizados": [], "ausentes": []}
    idx = {norm(t["id"]): t for t in proj["trechos"]}
    for t in proj["trechos"]:
        for a in t.get("apelidos") or []:
            idx.setdefault(norm(a), t)
    vistos = set()
    cpp = proj["premissas"].get("carga_propria_padrao", 10)
    for ti in leitura["trechos"]:
        t = idx.get(norm(ti["id"]))
        if t is None:
            t = {"id": ti["id"], "tipo": ti["tipo"], "aplicacao": ti["aplicacao"], "largura": ti["largura"],
                 "altura": ti["altura"], "diametro_mm": ti["diametro_mm"], "diametro_pol": ti["diametro_pol"],
                 "carga_propria": cpp, "comprimento": ti["comprimento"], "compartimentos": ti["compartimentos"],
                 "ov_reserva": None, "ov_camadas": None, "ov_kg_m_100mm": None, "ov_vol_comb": None,
                 "apelidos": [], "origem": "ifc", "obs": ""}
            aplicar_divisao_ci(proj, t)
            proj["trechos"].append(t)
            rel["novos"].append(ti["id"])
        else:
            rel["atualizados"].append(t["id"])
            if not t.get("largura"):
                t["largura"] = ti["largura"]
            if not t.get("diametro_mm"):
                t["diametro_mm"], t["diametro_pol"] = ti["diametro_mm"], ti["diametro_pol"]
            t["altura"] = ti["altura"]
            t["comprimento"] = ti["comprimento"]
        t.update(ifc_guids=ti["ifc_guids"], partes=ti["partes"], n_segmentos=ti["n_segmentos"],
                 ausente_no_ifc=False)
        vistos.add(t["id"])
    for t in proj["trechos"]:
        if t.get("ifc_guids") and t["id"] not in vistos:
            t["ifc_guids"] = []
            t["ausente_no_ifc"] = True
            rel["ausentes"].append(t["id"])
    proj["ifc"] = {
        "arquivo": arquivo_rel, "schema": leitura["schema"], "perfil": leitura["perfil"],
        "importado_em": agora(), "glb": glb_rel, "offset": (leitura.get("glb") or {}).get("offset"),
        "elementos": leitura["elementos"], "conexoes": leitura["conexoes"],
        "contexto_guids": leitura.get("contexto_guids", []), "diagnostico": leitura["diagnostico"],
    }
    proj["historico"].append({"quando": agora(), "acao": "importar_ifc", "detalhe": {k: len(v) for k, v in rel.items()}})
    return rel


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
