"""
Leitura GENÉRICA de IFC de leitos, bandejas, eletrocalhas e eletrodutos.

Funciona com IFC2x3 e IFC4/IFC4x3, de qualquer software:
  1. Classifica os elementos pela classe IFC (IfcCableCarrierSegment/Fitting, ou IfcFlowSegment/
     IfcFlowFitting tipados por IfcCableCarrier*Type) e, na falta disso, por palavras-chave.
  2. Lê TAG, largura, altura, diâmetro etc. por um PERFIL de mapeamento (lista de propriedades
     candidatas, com curinga). Se a TAG não for encontrada, escolhe sozinho a melhor propriedade.
  3. Comprimento real pela distância entre as portas; sem portas, pela geometria.
  4. Conectividade casando portas pela posição (o Revit exporta poucas IfcRelConnectsPorts).
  5. Agrupa os segmentos em TRECHOS pela regra do perfil (padrão "{tag}({largura})", igual às planilhas).
"""
from __future__ import annotations

import copy
import re
import unicodedata
from collections import Counter, defaultdict

import numpy as np

# --------------------------------------------------------------------------
# Perfil padrão (pode ser sobrescrito por projeto / editado no app)
# --------------------------------------------------------------------------
PERFIL_PADRAO = {
    "nome": "Padrão (Revit PT/EN, IFC2x3/IFC4)",
    # "Pset.Propriedade" ; "*" = qualquer pset ; "@Atributo" = atributo IFC (Name, ObjectType, Description, Tag)
    "campos": {
        "tag": ["*.TAG", "*.Trecho", "*.Tag do trecho", "*.Identificação", "*.Identificacao",
                "*.Marca", "*.Mark", "*.Comentários", "*.Comments"],
        "largura": ["*.Largura", "*.Width", "*.Largura nominal", "*.NominalWidth", "*.Tamanho", "*.Size"],
        "altura": ["*.Altura", "*.Height", "*.Altura nominal", "*.NominalHeight"],
        "diametro": ["*.Diâmetro", "*.Diametro", "*.Diâmetro nominal", "*.Diameter", "*.NominalDiameter",
                     "*.Tamanho", "*.Size"],
        "comprimento": ["*.Comprimento", "*.Length"],
        "sistema": ["*.Tipo de serviço", "*.Tipo de servico", "*.Service Type", "*.Nome do sistema",
                    "*.System Name", "*.Segregação", "*.Segregacao", "*.Sistema"],
    },
    # como formar o nome do trecho a partir dos segmentos
    "agrupamento": {"leito": "{tag}({largura})", "eletroduto": "{tag}"},
    # aplicação do trecho por expressão regular sobre "TAG + sistema + nome do tipo" (1ª regra que casar)
    "regras_aplicacao": [
        {"padrao": r"C\s*/\s*I", "aplicacao": "C/I",
         "compartimentos": [{"sufixo": "C", "fracao": 0.5, "aplicacao": "CT"},
                            {"sufixo": "I", "fracao": 0.5, "aplicacao": "INST"}]},
        {"padrao": r"\bMT\b|M[EÉ]DIA\s+TENS", "aplicacao": "MT"},
        {"padrao": r"\bINST|INSTRUMENT", "aplicacao": "INST"},
        {"padrao": r"\bREDES?\b|\bLT\s*-?\s*R\b|\bUTP\b", "aplicacao": "R"},
        {"padrao": r"\bCONTROLE\b|\bLT\s*-?\s*C\b|\bCT\b", "aplicacao": "CT"},
        {"padrao": r"\bLT\s*-?\s*F|FOR[CÇ]A|\bBT\b|BAIXA\s+TENS", "aplicacao": "BT"},
    ],
    # TAG que já traz a largura, ex.: "LTF-3-001(200)" ou "LT C/I-3-005(100/100)" (controle/instrumentação):
    # se bater com a largura modelada, o nome do trecho é a TAG com a largura total, sem repetir a largura
    "largura_na_tag": True,
    "tolerancia_portas_mm": 5,       # portas a menos disso são consideradas ligadas
    "tolerancia_geometria_mm": 100,  # idem para elementos sem portas (pontas estimadas pela geometria)
    "valores_vazios": ["", "NA", "N/A", "-", "NONE", "NULL", "0"],
}

PALAVRAS = {
    "suporte": ["suporte", "support", "rack", "mao francesa", "pedestal", "suspens", "hanger", "bracket",
                "console", "tirante", "chumbador"],
    "eletroduto": ["eletroduto", "condu", "conduit"],
    "leito": ["leito", "bandeja", "eletrocalha", "cable tray", "cabletray", "cable ladder", "ladder", "canaleta",
              "trunking", "perfilado"],
    # para classes genéricas (proxy etc.): nomes que indicam conexão em vez de segmento reto
    "conexao": ["curva", "cotovelo", "cruzeta", "reducao", "juncao", "derivacao", "bend", "elbow", "tee", "cross",
                "reducer", "fitting"],
}

# diâmetro nominal (DN) usado nas planilhas: polegada -> mm
POL_DN = {0.5: 15, 0.75: 20, 1: 25, 1.25: 32, 1.5: 40, 2: 50, 2.5: 65, 3: 80, 3.5: 90, 4: 100, 5: 125, 6: 150}


def _sem_acento(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(ch)).lower().strip()


def mesclar_perfil(perfil: dict | None) -> dict:
    p = copy.deepcopy(PERFIL_PADRAO)
    for k, v in (perfil or {}).items():
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k].update(v)
        else:
            p[k] = v
    return p


# --------------------------------------------------------------------------
# Propriedades
# --------------------------------------------------------------------------
def propriedades(e) -> dict:
    """Dicionário plano {"Pset.Prop": valor} com psets/qtos da instância e do tipo + atributos (@)."""
    import ifcopenshell.util.element as ue

    out = {}
    for pn, props in ue.get_psets(e, psets_only=False).items():
        for k, v in props.items():
            if k != "id":
                out[f"{pn}.{k}"] = v
    for a in ("Name", "ObjectType", "Description", "Tag"):
        v = getattr(e, a, None)
        if v not in (None, ""):
            out[f"@{a}"] = v
    t = ue.get_type(e)
    if t is not None and t.Name:
        out["@TypeName"] = t.Name
    return out


def _vazio(v, perfil) -> bool:
    return v is None or str(v).strip().upper() in {x.upper() for x in perfil["valores_vazios"]}


def valor(props: dict, candidatos: list[str], perfil: dict):
    """Primeiro candidato com valor. Retorna (valor, chave_usada)."""
    norm = {}
    for k in props:
        if k.startswith("@"):
            norm.setdefault(("@", _sem_acento(k[1:])), k)
        else:
            ps, _, pr = k.partition(".")
            norm.setdefault((_sem_acento(ps), _sem_acento(pr)), k)
    for cand in candidatos:
        if cand.startswith("@"):
            k = norm.get(("@", _sem_acento(cand[1:])))
            if k and not _vazio(props[k], perfil):
                return props[k], k
            continue
        ps, _, pr = cand.partition(".")
        ps, pr = _sem_acento(ps), _sem_acento(pr)
        for (nps, npr), k in norm.items():
            if nps != "@" and npr == pr and (ps == "*" or nps == ps) and not _vazio(props[k], perfil):
                return props[k], k
    return None, None


def pol_para_numero(s: str):
    """'1.1/2"' -> 1.5 ; '3/4"' -> 0.75 ; '2"' -> 2.0 ; 'Ø1 1/4' -> 1.25"""
    s = str(s).replace(",", ".")
    m = re.search(r"(\d+)\s*[.\- ]\s*(\d+)\s*/\s*(\d+)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    m = re.search(r"(\d+)\s*/\s*(\d+)", s)
    if m:
        return int(m.group(1)) / int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


def pol_texto(x: float) -> str:
    inteiro, frac = int(x), x - int(x)
    fr = {0.25: "1/4", 0.5: "1/2", 0.75: "3/4"}.get(round(frac, 2), "")
    if inteiro and fr:
        return f'Ø{inteiro}.{fr}"'
    return f'Ø{fr}"' if fr else f'Ø{inteiro}"'


def para_mm(v, escala_m: float):
    """Converte valor de comprimento para mm. Números sem unidade estão na unidade do projeto."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) * escala_m * 1000
    s = str(v).strip().lower().replace(",", ".")
    if '"' in s or "pol" in s or s.endswith("in"):
        n = pol_para_numero(s)
        return float(POL_DN.get(n, n * 25.4)) if n else None
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(mm|cm|m)?", s)
    if not m:
        return None
    n = float(m.group(1))
    un = m.group(2)
    if un == "mm":
        return n
    if un == "cm":
        return n * 10
    if un == "m":
        return n * 1000
    return n * escala_m * 1000


# --------------------------------------------------------------------------
# Classificação
# --------------------------------------------------------------------------
def classificar(e) -> tuple[str, str]:
    """-> (categoria, tipo)  categoria: segmento|conexao|suporte|cabo|outro ; tipo: leito|eletroduto|''"""
    import ifcopenshell.util.element as ue

    cls = e.is_a()
    t = ue.get_type(e)
    tcls = t.is_a() if t is not None else ""
    pdt = str(getattr(e, "PredefinedType", None) or getattr(t, "PredefinedType", None) or "").upper()
    texto = _sem_acento(" ".join(str(x or "") for x in (e.Name, getattr(e, "ObjectType", None), t.Name if t else "")))

    def tem(grupo):
        return any(p in texto for p in PALAVRAS[grupo])

    tipo = "eletroduto" if ("CONDUIT" in pdt or tem("eletroduto")) else "leito"
    if cls in ("IfcCableSegment",) or tcls == "IfcCableSegmentType":
        return "cabo", ""
    if cls == "IfcCableCarrierSegment" or tcls == "IfcCableCarrierSegmentType":
        return "segmento", tipo
    if cls == "IfcCableCarrierFitting" or tcls == "IfcCableCarrierFittingType":
        return "conexao", tipo
    if cls in ("IfcDiscreteAccessory", "IfcMember", "IfcMechanicalFastener", "IfcFastener"):
        # acessórios (perfis, mãos-francesas, saídas, braçadeiras) não são trecho, mesmo citando "bandeja"/"eletroduto"
        if tem("suporte") or tem("leito") or tem("eletroduto"):
            return "suporte", ""
        return "outro", ""
    if cls in ("IfcFlowSegment", "IfcFlowFitting", "IfcBuildingElementProxy", "IfcElementAssembly",
               "IfcFurnishingElement"):
        if tem("suporte"):
            return "suporte", ""
        if tem("leito") or tem("eletroduto"):
            return ("conexao" if cls == "IfcFlowFitting" or tem("conexao") else "segmento"), tipo
    return "outro", ""


# --------------------------------------------------------------------------
# Leitura principal
# --------------------------------------------------------------------------
def ler_ifc(caminho: str, perfil: dict | None = None, glb_saida: str | None = None,
            incluir_contexto: bool = True, limite_contexto: int = 4000, glb_offset=None) -> dict:
    """glb_offset: deslocamento fixo do 3D (para vários arquivos do mesmo projeto ficarem alinhados)."""
    import ifcopenshell
    import ifcopenshell.util.placement as up
    import ifcopenshell.util.system as us
    import ifcopenshell.util.unit as uu
    from scipy.spatial import cKDTree

    from . import ifc_geometria as geo

    perfil = mesclar_perfil(perfil)
    f = ifcopenshell.open(caminho)
    escala = uu.calculate_unit_scale(f)  # unidade do projeto -> m
    avisos = []

    # ---- 1. classificar
    elems, contexto = [], []
    contagem = Counter()
    ignorar = ("IfcSpatialStructureElement", "IfcPort", "IfcOpeningElement", "IfcAnnotation", "IfcGrid",
               "IfcVirtualElement")
    for e in f.by_type("IfcProduct"):
        if any(e.is_a(c) for c in ignorar) or getattr(e, "Representation", None) is None:
            continue
        cat, tipo = classificar(e)
        contagem[cat] += 1
        if cat in ("segmento", "conexao", "suporte", "cabo"):
            elems.append((e, cat, tipo))
        else:
            contexto.append(e)

    # ---- 2. propriedades + portas
    registros = []
    props_seg = []
    for e, cat, tipo in elems:
        pr = propriedades(e)
        portas = []
        if cat in ("segmento", "conexao"):
            for p in us.get_ports(e):
                if getattr(p, "ObjectPlacement", None) is not None:
                    portas.append(up.get_local_placement(p.ObjectPlacement)[:3, 3] * escala)
        r = {"ent": e, "guid": e.GlobalId, "id_step": e.id(), "classe": e.is_a(), "categoria": cat, "tipo": tipo,
             "nome": e.Name or "", "tipo_nome": pr.get("@TypeName", ""), "props": pr, "portas": portas}
        registros.append(r)
        if cat == "segmento":
            props_seg.append(pr)

    # ---- 3. campo de TAG: perfil, ou escolha automática
    candidatos_tag = sugerir_campo_tag(props_seg, perfil)
    campo_tag = None
    if props_seg:
        achados = sum(1 for pr in props_seg if valor(pr, perfil["campos"]["tag"], perfil)[0] is not None)
        if achados == 0 and candidatos_tag:
            campo_tag = candidatos_tag[0]["campo"]
            perfil["campos"]["tag"] = [campo_tag] + perfil["campos"]["tag"]
            avisos.append(f"Nenhuma propriedade de TAG do perfil foi encontrada; usando '{campo_tag}' (automático).")

    for r in registros:
        pr = r["props"]
        if r["categoria"] in ("segmento", "conexao", "cabo"):
            v, k = valor(pr, perfil["campos"]["tag"], perfil)
            r["tag"] = str(v).strip() if v is not None else ""
            r["campo_tag"] = k
            larg, _ = valor(pr, perfil["campos"]["largura"], perfil)
            alt, _ = valor(pr, perfil["campos"]["altura"], perfil)
            r["largura"] = para_mm(larg, escala)
            r["altura"] = para_mm(alt, escala)
            r["diametro_mm"] = None
            r["diametro_pol"] = ""
            if r["tipo"] == "eletroduto":
                d, _ = valor(pr, perfil["campos"]["diametro"], perfil)
                if d is not None:
                    r["diametro_mm"] = para_mm(d, escala)
                    s = str(d)
                    if '"' in s or "pol" in s.lower():
                        n = pol_para_numero(s)
                        r["diametro_pol"] = pol_texto(n) if n else s
                    elif r["diametro_mm"]:
                        dn = min(POL_DN.items(), key=lambda kv: abs(kv[1] - r["diametro_mm"]))
                        r["diametro_pol"] = pol_texto(dn[0])
            sis, _ = valor(pr, perfil["campos"]["sistema"], perfil)
            r["sistema"] = str(sis) if sis is not None else ""
            comp_prop, _ = valor(pr, perfil["campos"]["comprimento"], perfil)
            r["comprimento_prop"] = para_mm(comp_prop, escala)
        else:
            r.update(tag="", largura=None, altura=None, diametro_mm=None, diametro_pol="", sistema="",
                     comprimento_prop=None)

    # ---- 4. geometria (para o 3D e para completar o que faltar)
    precisa_geo = [r for r in registros if r["categoria"] in ("segmento", "conexao") and
                   (len(r["portas"]) < 2 or not r["largura"])]
    mlh = {}
    if glb_saida:
        ents = [r["ent"] for r in registros if r["categoria"] in ("segmento", "conexao", "suporte", "cabo")]
        if incluir_contexto and len(contexto) <= limite_contexto:
            ents += contexto
        elif incluir_contexto:
            avisos.append(f"{len(contexto)} elementos de contexto não incluídos no 3D (limite {limite_contexto}).")
        mlh = geo.malhas(f, ents)
    elif precisa_geo:
        mlh = geo.malhas(f, [r["ent"] for r in precisa_geo])

    for r in registros:
        if r["categoria"] not in ("segmento", "conexao"):
            continue
        cx = geo.caixa_orientada(mlh[r["guid"]][0]) if r["guid"] in mlh else None
        r["pontas_estimadas"] = False
        if len(r["portas"]) < 2 and cx is not None and r["categoria"] == "segmento":
            r["portas"] = list(cx["pontas"])
            r["pontas_estimadas"] = True
        if r["categoria"] == "segmento":
            if len(r["portas"]) == 2:
                r["comprimento"] = float(np.linalg.norm(r["portas"][0] - r["portas"][1]))
            elif r["comprimento_prop"]:
                r["comprimento"] = r["comprimento_prop"] / 1000
            elif cx is not None:
                r["comprimento"] = float(cx["ext"][0])
            else:
                r["comprimento"] = 0.0
        else:
            r["comprimento"] = float(np.linalg.norm(r["portas"][0] - r["portas"][1])) if len(r["portas"]) == 2 else 0.0
        if not r["largura"] and cx is not None:
            if r["tipo"] == "eletroduto":
                r["diametro_mm"] = r["diametro_mm"] or round(float((cx["ext"][1] + cx["ext"][2]) / 2) * 1000)
            else:
                r["largura"] = round(float(cx["ext"][1]) * 1000)
                r["altura"] = r["altura"] or round(float(cx["ext"][2]) * 1000)
                r["largura_estimada"] = True

    # ---- 5. conectividade
    tol = perfil["tolerancia_portas_mm"] / 1000
    tol_geo = perfil["tolerancia_geometria_mm"] / 1000
    pts, dono, estimada = [], [], []
    carriers = [r for r in registros if r["categoria"] in ("segmento", "conexao")]
    for i, r in enumerate(carriers):
        for p in r["portas"]:
            pts.append(p); dono.append(i); estimada.append(r.get("pontas_estimadas", False))
    arestas = set()
    if pts:
        arv = cKDTree(np.array(pts))
        for a, b in arv.query_pairs(max(tol, tol_geo)):
            if dono[a] == dono[b]:
                continue
            d = np.linalg.norm(pts[a] - pts[b])
            if d <= tol or ((estimada[a] or estimada[b]) and d <= tol_geo):
                arestas.add(tuple(sorted((carriers[dono[a]]["guid"], carriers[dono[b]]["guid"]))))
    # ligações explícitas
    guid_por_porta = {}
    for r in carriers:
        for p in us.get_ports(r["ent"]):
            if p is not None:   # há exportadores que deixam relações de porta vazias
                guid_por_porta[p.id()] = r["guid"]
    for rel in f.by_type("IfcRelConnectsPorts"):
        if rel.RelatingPort is None or rel.RelatedPort is None:
            continue
        a = guid_por_porta.get(rel.RelatingPort.id()); b = guid_por_porta.get(rel.RelatedPort.id())
        if a and b and a != b:
            arestas.add(tuple(sorted((a, b))))
    guids_carrier = {r["guid"] for r in carriers}
    for rel in f.by_type("IfcRelConnectsElements"):
        a = getattr(rel.RelatingElement, "GlobalId", None); b = getattr(rel.RelatedElement, "GlobalId", None)
        if a in guids_carrier and b in guids_carrier and a != b:
            arestas.add(tuple(sorted((a, b))))

    # ---- 6. trechos
    trechos = agrupar_trechos(registros, arestas, perfil, avisos)

    # ---- 7. GLB
    glb = None
    if glb_saida and mlh:
        offset = geo.exportar_glb(mlh, glb_saida, offset=glb_offset)
        glb = {"arquivo": glb_saida, "offset": offset}

    elementos = []
    for r in registros:
        elementos.append({k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in r.items()
                          if k not in ("ent", "props", "portas")} |
                         {"portas": [list(map(float, p)) for p in r["portas"]]})

    sem_tag = sum(1 for r in registros if r["categoria"] == "segmento" and not r["tag"])
    sem_larg = sum(1 for r in registros if r["categoria"] == "segmento" and r["tipo"] == "leito" and not r["largura"])
    if sem_tag:
        avisos.append(f"{sem_tag} segmentos sem TAG (agrupados como 'SEM TAG').")
    if sem_larg:
        avisos.append(f"{sem_larg} segmentos de leito sem largura.")
    return {
        "arquivo": caminho, "schema": f.schema, "escala_m": escala, "perfil": perfil,
        "elementos": elementos, "conexoes": sorted(list(a) for a in arestas), "trechos": trechos,
        "glb": glb, "contexto_guids": [e.GlobalId for e in contexto] if glb else [],
        "diagnostico": {"contagem": dict(contagem), "candidatos_tag": candidatos_tag[:8], "avisos": avisos,
                        "n_conexoes": len(arestas)},
    }


def sugerir_campo_tag(props_seg: list[dict], perfil: dict) -> list[dict]:
    """Ranqueia propriedades que parecem identificar trechos: presentes na maioria dos segmentos,
    texto com letras e números, valores que se repetem (vários segmentos por trecho)."""
    n = len(props_seg)
    if not n:
        return []
    vals = defaultdict(list)
    for pr in props_seg:
        for k, v in pr.items():
            if not _vazio(v, perfil) and isinstance(v, str) and len(v) <= 60:
                vals[k].append(v.strip())
    medida = re.compile(r"^\s*-?\d+(?:[.,]\d+)?\s*(mm|cm|m|kg|kg/m|%|°|º)?\s*$", re.IGNORECASE)
    out = []
    for k, vs in vals.items():
        cob = len(vs) / n
        dist = len(set(vs))
        if cob < 0.5 or dist < 2 or dist >= len(vs):
            continue
        if sum(1 for v in vs if medida.match(v)) > len(vs) / 2:   # é uma medida, não um identificador
            continue
        alfa = sum(1 for v in vs if re.search(r"[A-Za-z]", v) and re.search(r"\d", v)) / len(vs)
        media = len(vs) / dist
        score = cob * 2 + alfa * 2 - abs(np.log(media / 4)) * 0.3
        if k.startswith("@") or "reference" in k.lower() or "manufacturer" in k.lower():
            score -= 1.5
        out.append({"campo": k, "cobertura": round(cob, 2), "distintos": dist, "score": round(float(score), 2),
                    "exemplos": [v for v, _ in Counter(vs).most_common(4)]})
    return sorted(out, key=lambda x: -x["score"])


def aplicacao_por_regras(texto: str, perfil: dict) -> tuple[str, list]:
    for regra in perfil["regras_aplicacao"]:
        if re.search(regra["padrao"], texto or "", flags=re.IGNORECASE):
            return regra["aplicacao"], copy.deepcopy(regra.get("compartimentos", []))
    return "", []


_RE_LARG_TAG = re.compile(r"^(.*?)\s*\(\s*(\d+(?:[.,]\d+)?)\s*(?:/\s*(\d+(?:[.,]\d+)?)\s*)?\)\s*$")


def largura_da_tag(tag: str):
    """'LTF-3-001(200)' -> (200, 'LTF-3-001(200)', None)
    'LT C/I-3-005(100/100)' -> (200, 'LT C/I-3-005(200)', (100, 100))   [controle/instrumentação]"""
    m = _RE_LARG_TAG.match(str(tag or ""))
    if not m:
        return None
    inteiro = lambda x: int(x) if float(x).is_integer() else x
    a = inteiro(float(m.group(2).replace(",", ".")))
    if m.group(3) is None:
        return (a, str(tag).strip(), None) if a >= 50 else None
    b = inteiro(float(m.group(3).replace(",", ".")))
    tot = a + b
    fmt = lambda x: str(int(x)) if float(x).is_integer() else str(x).replace(".", ",")
    return tot, f"{m.group(1).rstrip()}({fmt(tot)})", (a, b)


def agrupar_trechos(registros, arestas, perfil, avisos) -> list[dict]:
    import networkx as nx

    segs = [r for r in registros if r["categoria"] == "segmento"]
    G = nx.Graph()
    G.add_nodes_from(r["guid"] for r in registros if r["categoria"] in ("segmento", "conexao"))
    G.add_edges_from(arestas)

    # segmentos sem TAG: um grupo por trecho contínuo de mesma largura
    sem = [r for r in segs if not r["tag"]]
    if sem:
        H = nx.Graph()
        H.add_nodes_from(r["guid"] for r in sem)
        por = {r["guid"]: r for r in sem}
        for a, b in arestas:
            if a in por and b in por and por[a]["largura"] == por[b]["largura"]:
                H.add_edge(a, b)
        for i, comp in enumerate(sorted(nx.connected_components(H), key=lambda c: sorted(c)[0]), 1):
            for g in comp:
                por[g]["tag"] = f"SEM TAG {i}"

    grupos = defaultdict(list)
    divisoes, larg_tag, divergentes = {}, {}, defaultdict(set)
    for r in segs:
        lt = largura_da_tag(r["tag"]) if (r["tipo"] == "leito" and perfil.get("largura_na_tag", True)) else None
        if lt:
            # a largura escrita na TAG manda: a medida pela geometria falha em peças curtas (ex.: 0,6 m num leito
            # de 600 mm, em que comprimento e largura se confundem) e criaria trechos soltos
            nome = lt[1]
            r["trecho"] = nome
            grupos[nome].append(r)
            larg_tag[nome] = lt[0]
            if r["largura"] and abs(r["largura"] - lt[0]) > 5:
                divergentes[nome].add(int(round(r["largura"])))
            if lt[2]:
                divisoes[nome] = lt[2]
            continue
        regra = perfil["agrupamento"].get(r["tipo"]) or "{tag}"
        dados = {"tag": r["tag"], "largura": int(round(r["largura"])) if r["largura"] else "",
                 "altura": int(round(r["altura"])) if r["altura"] else "",
                 "diametro": int(round(r["diametro_mm"])) if r["diametro_mm"] else "",
                 "diametro_pol": r["diametro_pol"], "tipo": r["tipo"]}
        try:
            nome = regra.format(**dados).replace("()", "").strip()
        except (KeyError, IndexError, ValueError):
            nome = r["tag"]
        r["trecho"] = nome
        grupos[nome].append(r)

    trechos = []
    guids_seg = {s["guid"] for s in segs}
    nao_segmentos = {g for g in G.nodes if g not in guids_seg}   # conexões: passagem entre segmentos
    for nome, rs in grupos.items():
        tipo = Counter(r["tipo"] for r in rs).most_common(1)[0][0]
        larg = Counter(r["largura"] for r in rs if r["largura"]).most_common(1)
        alt = Counter(r["altura"] for r in rs if r["altura"]).most_common(1)
        diam = Counter(r["diametro_mm"] for r in rs if r["diametro_mm"]).most_common(1)
        pol = Counter(r["diametro_pol"] for r in rs if r["diametro_pol"]).most_common(1)
        texto = " ".join(dict.fromkeys([rs[0]["tag"], *(r["sistema"] for r in rs), rs[0]["tipo_nome"]]))
        aplic, comps = aplicacao_por_regras(texto, perfil)
        if tipo != "leito":
            comps = []
        largura = float(larg_tag[nome]) if nome in larg_tag else (float(larg[0][0]) if larg else None)
        for c in comps:
            c["largura"] = round(largura * c.pop("fracao")) if largura else None
            c["apelidos"] = []
        div = divisoes.get(nome)
        if div and len(comps) == 2:   # TAG "(controle/instrumentação)" manda na divisão
            comps[0]["largura"], comps[1]["largura"] = div
        # partes desconexas do mesmo trecho (passando só por conexões)
        meus = {r["guid"] for r in rs}
        sub = G.subgraph(meus | nao_segmentos)
        partes = sum(1 for comp in nx.connected_components(sub) if comp & meus)
        trechos.append({
            "id": nome, "tipo": tipo, "aplicacao": aplic,
            "largura": largura, "altura": float(alt[0][0]) if alt else None,
            "diametro_mm": float(diam[0][0]) if diam else None, "diametro_pol": pol[0][0] if pol else "",
            "comprimento": round(sum(r["comprimento"] for r in rs), 3),
            "compartimentos": comps,
            "ifc_guids": [r["guid"] for r in rs], "partes": partes, "n_segmentos": len(rs),
            "larguras_diferentes": len({r["largura"] for r in rs}) > 1,
            **({"divisao_tag": list(div)} if div and len(comps) == 2 else {}),
        })
        if partes > 1:
            avisos.append(f"Trecho '{nome}' aparece em {partes} partes desconectadas no modelo.")
    if divergentes:
        ex = "; ".join(f"{n}: medido {', '.join(map(str, sorted(v)))} mm" for n, v in sorted(divergentes.items())[:12])
        avisos.append(f"{len(divergentes)} trechos têm peças com largura medida diferente da escrita na TAG; "
                      f"foi usada a da TAG. Confira se a TAG está certa: {ex}" + ("…" if len(divergentes) > 12 else ""))
    return sorted(trechos, key=lambda t: t["id"])
