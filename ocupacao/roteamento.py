"""
Roteamento sobre o grafo de conectividade do IFC.

Grafo misto: nós = trechos (todos os segmentos de um trecho viram um nó) + conexões (curvas, tês…) e
segmentos sem trecho. Peso de cada ligação = metade do comprimento de cada lado, de modo que o caminho
mínimo minimiza o comprimento real percorrido.
"""
from __future__ import annotations

import networkx as nx

from .modelo import compativel, familia_cabo, familias_trecho, norm


def _tipos(proj: dict) -> list:
    return (proj.get("premissas") or {}).get("tipos_cabo") or []


def grafo(proj: dict, ponte_max: float = 0.0) -> nx.Graph:
    """ponte_max (m): liga partes desconectadas do modelo cujas portas estejam a até essa distância
    (lacunas de modelagem). Essas ligações recebem o atributo 'lacuna' com a distância."""
    ifc = proj.get("ifc") or {}
    el = {e["guid"]: e for e in ifc.get("elementos") or []}
    no_de = {}
    comp = {}
    for t in proj["trechos"]:
        for g in t.get("ifc_guids") or []:
            no_de[g] = t["id"]
        comp[t["id"]] = float(t.get("comprimento") or 0)
    G = nx.Graph()
    for t in proj["trechos"]:
        if t.get("ifc_guids"):
            G.add_node(t["id"], trecho=True, aplicacao=t.get("aplicacao", ""), tipo=t.get("tipo"))
    for a, b in ifc.get("conexoes") or []:
        na, nb = no_de.get(a, a), no_de.get(b, b)
        if na == nb:
            continue
        for n, g in ((na, a), (nb, b)):
            if n not in G:
                G.add_node(n, trecho=False)
                comp[n] = float((el.get(g) or {}).get("comprimento") or 0)
        w = comp.get(na, 0) / 2 + comp.get(nb, 0) / 2
        if not G.has_edge(na, nb) or G[na][nb]["weight"] > w:
            G.add_edge(na, nb, weight=w)
    if ponte_max and ponte_max > 0:
        _pontes(G, el, no_de, comp, ponte_max)
    return G


def _pontes(G: nx.Graph, el: dict, no_de: dict, comp: dict, ponte_max: float):
    import numpy as np
    from scipy.spatial import cKDTree

    pts, donos = [], []
    for g, e in el.items():
        if e.get("categoria") not in ("segmento", "conexao"):
            continue
        n = no_de.get(g, g)
        for q in e.get("portas") or []:
            pts.append(q[:3]); donos.append(n)
    if len(pts) < 2:
        return
    for n in set(donos):
        if n not in G:
            G.add_node(n, trecho=n in set(no_de.values()))
            comp.setdefault(n, float((el.get(n) or {}).get("comprimento_prop") or 0) / 1000)
    cid = {n: i for i, c in enumerate(nx.connected_components(G)) for n in c}
    melhor = {}
    for i, j in cKDTree(np.asarray(pts, float)).query_pairs(ponte_max):
        a, b = donos[i], donos[j]
        if cid[a] == cid[b]:
            continue
        d = float(np.linalg.norm(np.subtract(pts[i], pts[j])))
        k = tuple(sorted((cid[a], cid[b])))
        if k not in melhor or melhor[k][0] > d:
            melhor[k] = (d, a, b)
    for d, a, b in melhor.values():
        # penaliza a lacuna (10x) para só ser usada quando necessária
        G.add_edge(a, b, weight=comp.get(a, 0) / 2 + comp.get(b, 0) / 2 + 10 * d, lacuna=round(d, 3))


def rota_automatica(proj: dict, origem: str, destino: str, aplicacao_cabo: str = "", segregar: bool = True,
                    G: nx.Graph | None = None, ponte_max: float = 0.0) -> dict:
    """Caminho mínimo entre dois trechos. Com segregar=True só usa trechos compatíveis com o cabo.
    ponte_max (m) permite atravessar lacunas do modelo até essa distância (informadas em 'lacunas')."""
    G = G or grafo(proj, ponte_max)
    ids = {norm(n): n for n in G.nodes}
    o, d = ids.get(norm(origem)), ids.get(norm(destino))
    if o is None or d is None:
        faltando = [x for x, y in ((origem, o), (destino, d)) if y is None]
        return {"ok": False, "erro": f"Trecho sem ligação no modelo IFC: {', '.join(faltando)}"}
    if segregar and aplicacao_cabo:
        bloqueados = {n for n, a in G.nodes(data=True) if a.get("trecho") and n not in (o, d)
                      and not compativel(aplicacao_cabo, a.get("aplicacao", ""), _tipos(proj))}
        H = G.subgraph([n for n in G.nodes if n not in bloqueados])
    else:
        H = G
    try:
        caminho = nx.shortest_path(H, o, d, weight="weight")
    except nx.NetworkXNoPath:
        msg = "Não há caminho contínuo no modelo entre os dois trechos"
        if H is not G and nx.has_path(G, o, d):
            msg += " respeitando a segregação (existe caminho passando por trechos de outra aplicação)"
        return {"ok": False, "erro": msg + "."}
    trechos = [n for n in caminho if G.nodes[n].get("trecho")]
    comp = sum(float(next((t.get("comprimento") or 0) for t in proj["trechos"] if t["id"] == n)) for n in trechos)
    def rotulo(i):   # conexões (curvas, tês) são nomeadas pelo trecho mais próximo no caminho
        n = caminho[i]
        if G.nodes[n].get("trecho"):
            return n
        perto = min((j for j, m in enumerate(caminho) if G.nodes[m].get("trecho")), key=lambda j: abs(j - i), default=None)
        return f"conexão junto a {caminho[perto]}" if perto is not None else "conexão"
    lacunas = [{"entre": [rotulo(i), rotulo(i + 1)], "guids": [a, b], "distancia": G[a][b]["lacuna"]}
               for i, (a, b) in enumerate(zip(caminho, caminho[1:])) if "lacuna" in G[a][b]]
    return {"ok": True, "rota": trechos, "comprimento": round(comp, 3), "familia": familia_cabo(aplicacao_cabo, _tipos(proj)),
            "lacunas": lacunas}


def ordenar_rota(proj: dict, rota: list[str], G: nx.Graph | None = None) -> dict:
    """Ordena os trechos de uma rota pela conectividade e diz se ela é contínua no modelo."""
    G = G or grafo(proj)
    base = {}
    for x in rota:   # compartimento -> trecho físico
        b = next((t["id"] for t in proj["trechos"] if norm(x) == norm(t["id"]) or
                  any(norm(x) == norm(f"{t['id']}-{c['sufixo']}") for c in t.get("compartimentos") or [])), x)
        base[x] = b
    no_modelo = [x for x in rota if base[x] in G]
    fora = [x for x in rota if base[x] not in G]
    if len(no_modelo) < 2:
        return {"rota": rota, "continua": True, "partes": 1 if no_modelo else 0, "fora_do_modelo": fora}
    # adjacência entre trechos da rota passando só por nós que não são trechos (conexões)
    alvo = {base[x] for x in no_modelo}
    adj = nx.Graph()
    adj.add_nodes_from(alvo)
    for n in alvo:
        vistos, pilha = {n}, [n]
        while pilha:
            cur = pilha.pop()
            for v in G.neighbors(cur):
                if v in vistos:
                    continue
                vistos.add(v)
                if v in alvo:
                    adj.add_edge(n, v)
                elif not G.nodes[v].get("trecho"):
                    pilha.append(v)
    partes = nx.number_connected_components(adj)
    ordem_base = []
    for comp in nx.connected_components(adj):
        sub = adj.subgraph(comp)
        pontas = [n for n in sub if sub.degree(n) <= 1]
        inicio = pontas[0] if pontas else next(iter(comp))
        ordem_base += list(nx.dfs_preorder_nodes(sub, inicio))
    pos = {b: i for i, b in enumerate(ordem_base)}
    ordenada = sorted(no_modelo, key=lambda x: pos.get(base[x], 10 ** 6)) + fora
    return {"rota": ordenada, "continua": partes == 1, "partes": partes, "fora_do_modelo": fora}


def compartimento_para(proj: dict, trecho_id: str, aplicacao_cabo: str) -> str:
    """Nome a usar na rota: o compartimento compatível com o cabo, ou o próprio trecho."""
    t = next((t for t in proj["trechos"] if t["id"] == trecho_id), None)
    if not t or not t.get("compartimentos"):
        return trecho_id
    fam = familia_cabo(aplicacao_cabo, _tipos(proj))
    c = next((c for c in t["compartimentos"] if fam and fam in familias_trecho(c.get("aplicacao"))), t["compartimentos"][0])
    return f"{trecho_id}-{c['sufixo']}"
