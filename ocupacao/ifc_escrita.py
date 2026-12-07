"""
Grava os resultados de volta numa CÓPIA do IFC (IFC2x3 ou IFC4):

  * Conjunto de propriedades "Ocupacao_Cabos" em cada segmento (e nas conexões vizinhas):
    trecho, ocupação, reserva, carga, volume combustível, status, lista de cabos…
    Um mesmo IfcPropertySet é compartilhado por todos os segmentos do trecho.
  * Um IfcSystem por cabo (ObjectType "OCUPACAO_CABO") agrupando os segmentos da rota,
    para filtrar/isolar a rota de cada cabo no Navisworks, ACC, Solibri, BIMcollab etc.

Rodar de novo substitui o que foi gravado antes (não duplica).
"""
from __future__ import annotations

import datetime

PSET = "Ocupacao_Cabos"
MARCA_SISTEMA = "OCUPACAO_CABO"


def _owner_history(f):
    oh = f.by_type("IfcOwnerHistory")
    if oh:
        return oh[0]
    if f.schema != "IFC2X3":
        return None
    pessoa = f.create_entity("IfcPerson", None, None, "Ocupacao", None, None, None, None, None)
    org = f.create_entity("IfcOrganization", None, "Ocupacao de Cabos", None, None, None)
    po = f.create_entity("IfcPersonAndOrganization", pessoa, org, None)
    app = f.create_entity("IfcApplication", org, "1.0", "Ocupacao de Cabos", "OCUPACAO")
    import time
    return f.create_entity("IfcOwnerHistory", po, app, None, "ADDED", None, None, None, int(time.time()))


def _limpar(f):
    n = 0
    for ps in list(f.by_type("IfcPropertySet")):
        if ps.Name == PSET:
            for rel in list(f.get_inverse(ps)):
                if rel.is_a("IfcRelDefinesByProperties"):
                    f.remove(rel)
            for pr in list(ps.HasProperties or []):
                f.remove(pr)
            f.remove(ps)
            n += 1
    for s in list(f.by_type("IfcSystem")):
        if s.ObjectType == MARCA_SISTEMA:
            for rel in list(f.get_inverse(s)):
                if rel.is_a("IfcRelAssignsToGroup"):
                    f.remove(rel)
            f.remove(s)
            n += 1
    return n


def _prop(f, nome, v):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        val = f.create_entity("IfcBoolean", v)
    elif isinstance(v, int):
        val = f.create_entity("IfcInteger", v)
    elif isinstance(v, float):
        val = f.create_entity("IfcReal", round(v, 4))
    else:
        s = str(v)
        val = f.create_entity("IfcLabel" if len(s) <= 255 else "IfcText", s)
    return f.create_entity("IfcPropertySingleValue", nome, None, val, None)


def _pset(f, oh, props: dict, objetos: list):
    import ifcopenshell.guid

    hp = [p for p in (_prop(f, k, v) for k, v in props.items()) if p is not None]
    if not hp or not objetos:
        return None
    ps = f.create_entity("IfcPropertySet", ifcopenshell.guid.new(), oh, PSET, None, hp)
    f.create_entity("IfcRelDefinesByProperties", ifcopenshell.guid.new(), oh, None, None, objetos, ps)
    return ps


def _pct(x):
    return round(x * 100, 2) if isinstance(x, (int, float)) else None


def props_trecho(t: dict, unid: list[dict], res_t: dict, modo: str, data: str) -> dict:
    pior = max(unid, key=lambda u: (u.get("ocupacao_pct") or -1)) if unid else {}
    cabos = sorted({c for u in unid for c in u.get("cabos", [])})
    d = {"Trecho": t["id"], "Tipo": t.get("tipo"), "Aplicacao": t.get("aplicacao"),
         "Comprimento_m": float(t.get("comprimento") or 0), "Status": res_t.get("status"),
         "QtdCabos": len(cabos), "Cabos": ", ".join(cabos), "DataCalculo": data, "ModoCalculo": modo}
    if t.get("tipo") == "eletroduto":
        d.update({"Diametro_mm": pior.get("diametro_mm"), "Diametro_pol": pior.get("diametro_pol"),
                  "Ocupacao_mm2": pior.get("ocupacao_mm2"), "Ocupacao_pct": _pct(pior.get("ocupacao_pct")),
                  "Reserva_pct": _pct(pior.get("reserva_pct")), "Status_Ocupacao": pior.get("st_ocupacao")})
    else:
        d.update({"Largura_mm": float(t.get("largura") or 0), "Ocupacao_mm": pior.get("ocupacao_mm"),
                  "Ocupacao_pct": _pct(pior.get("ocupacao_pct")), "Reserva_pct": _pct(pior.get("reserva_pct")),
                  "CamadasNecessarias": pior.get("camadas_necessarias"), "Carga_kg_m": pior.get("carga_kg_m"),
                  "Carga_pct": _pct(pior.get("carga_pct")), "VolComb_dm3_m": pior.get("vol_comb"),
                  "Status_Ocupacao": pior.get("st_geral_ocupacao") if pior.get("n_cabos") else None,
                  "Status_Carga": pior.get("st_geral_carga") if pior.get("n_cabos") else None,
                  "Status_VolComb": pior.get("st_geral_vol") if pior.get("n_cabos") else None})
        if len(unid) > 1:
            d["Compartimentos"] = " | ".join(
                f"{u['compartimento']}: {(_pct(u.get('ocupacao_pct')) or 0):.1f}% {u['status']} ({u['n_cabos']} cabos)"
                for u in unid)
    return d


def exportar(proj: dict, resultados: dict, ifc_origem: str, ifc_saida: str, grupos_por_cabo: bool = True) -> dict:
    import ifcopenshell
    import ifcopenshell.guid

    f = ifcopenshell.open(ifc_origem)
    removidos = _limpar(f)
    oh = _owner_history(f)
    data = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    modo = resultados["resumo"].get("modo", "legado")
    por_guid = {}
    for g in {g for t in proj["trechos"] for g in (t.get("ifc_guids") or [])}:
        try:
            por_guid[g] = f.by_guid(g)
        except RuntimeError:
            pass
    n_psets = n_elem = 0
    unid_por_trecho = {}
    for u in resultados["unidades"].values():
        unid_por_trecho.setdefault(u["trecho"], []).append(u)
    # trechos
    for t in proj["trechos"]:
        objs = [por_guid[g] for g in t.get("ifc_guids") or [] if g in por_guid]
        if not objs:
            continue
        if _pset(f, oh, props_trecho(t, unid_por_trecho.get(t["id"], []), resultados["trechos"][t["id"]], modo, data), objs):
            n_psets += 1
            n_elem += len(objs)
    # conexões: herdam o pior status dos trechos vizinhos
    grupos_con = {}
    for g, r in resultados["elementos"].items():
        if r.get("conexao"):
            grupos_con.setdefault((r["trecho"], r["status"], r.get("ocupacao_pct")), []).append(g)
    for (trecho, status, ocup), gs in grupos_con.items():
        objs = []
        for g in gs:
            try:
                objs.append(f.by_guid(g))
            except RuntimeError:
                pass
        if _pset(f, oh, {"Trecho": trecho, "Tipo": "conexao", "Status": status, "Ocupacao_pct": _pct(ocup),
                         "DataCalculo": data, "ModoCalculo": modo}, objs):
            n_psets += 1
            n_elem += len(objs)
    # grupos por cabo
    n_grupos = 0
    if grupos_por_cabo:
        guids_unid = {}
        for t in proj["trechos"]:
            gs = [g for g in t.get("ifc_guids") or [] if g in por_guid]
            for u in unid_por_trecho.get(t["id"], []):
                guids_unid[u["id"]] = gs
        for c in proj["cabos"]:
            rc = resultados["cabos"].get(c["tag"]) or {}
            objs = []
            for u in rc.get("rota", []):
                objs += [por_guid[g] for g in guids_unid.get(u, [])]
            objs = list(dict.fromkeys(objs))
            if not objs:
                continue
            desc = f"{c.get('aplicacao', '')} {c.get('n_cabos', 1)}x(1x{c.get('n_condutores', '')}x{c.get('secao', '')})"
            s = f.create_entity("IfcSystem", ifcopenshell.guid.new(), oh, str(c["tag"]), desc.strip(), MARCA_SISTEMA)
            f.create_entity("IfcRelAssignsToGroup", ifcopenshell.guid.new(), oh, None, " -> ".join(rc.get("rota", [])),
                            objs, None, s)
            n_grupos += 1
    f.write(ifc_saida)
    return {"arquivo": ifc_saida, "psets": n_psets, "elementos_com_pset": n_elem, "grupos_cabos": n_grupos,
            "removidos_da_versao_anterior": removidos}
