"""
Leitura de catálogos (folhas de dados) de fabricantes em PDF para o catálogo de cabos.

Formato suportado: folhas de dados Prysmian Brasil (tabela "DADOS CONSTRUTIVOS" com as colunas
Construção básica | Nº condutores | Seção [mm²] | Ø condutor [mm] | Espessura isolação [mm] |
Ø externo [mm] | Peso [kg/km] | Resistência a 20 °C [Ω/km]). Outras folhas com a mesma tabela também funcionam.

Cada linha vira um item do catálogo com o código usado nos cálculos (APLICAÇÃO-1xNxSEÇÃO) e as
informações de origem: marca, referência (linha do produto), tensão, materiais, documento e página.
"""
from __future__ import annotations

import os
import re

# referência do produto -> aplicação do app (1ª regra que casar com o título; senão, heurística)
REGRAS_APLICACAO = [
    (r"CTL\s*BFC|BLINDAD|BLINDAGEM", "CTBL"),
    (r"\bCTL\b|CONTROLE", "CT"),
    (r"INSTRUMENTA.*TERNA|TRIAD", "INST(T)"),
    (r"INSTRUMENTA|\bPARES\b", "INST(P)"),
]
COLUNAS = ["formacao_txt", "n_condutores", "secao", "d_condutor", "esp_isolacao", "d_externo", "peso_kg_km", "rcc"]
RE_LINHA = re.compile(r"^\s*(\d+)\s*[xX]\s*(\d+(?:[.,]\d+)?)\s*$")
RE_NUM = re.compile(r"^\s*-?\d+(?:[.,]\d+)*\s*$")
RE_TENSAO = re.compile(r"(\d+(?:[.,]\d+)?\s*/\s*\d+(?:[.,]\d+)?\s*k?V|\d+(?:[.,]\d+)?\s*k?V)\b", re.IGNORECASE)


def _num(s):
    s = str(s).strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):   # separador de milhar pt-BR: 1.268 kg/km
        s = s.replace(".", "")
    x = float(s.replace(",", "."))
    return int(x) if x.is_integer() else x


def _campo(linhas: list[str], rotulo: str) -> str:
    """Valor na linha seguinte a um rótulo da folha de dados (ex.: 'Material da isolação')."""
    for i, l in enumerate(linhas[:-1]):
        if l.strip().lower() == rotulo.lower():
            return linhas[i + 1].strip()
    return ""


def aplicacao_sugerida(titulo: str, texto: str, tensao: str) -> str:
    t = f"{titulo} {texto[:600]}".upper()
    for padrao, aplic in REGRAS_APLICACAO:
        if re.search(padrao, t):
            return aplic
    kv = tensao.upper().replace(" ", "")
    m = re.search(r"/(\d+(?:[.,]\d+)?)KV", kv)
    if m and _num(m.group(1)) > 1:   # média tensão: classe Uo/U
        return "MT" + kv.replace("KV", "")
    return "BT"


def ler_pdf(caminho: str, marca: str | None = None, aplicacao: str | None = None) -> dict:
    """-> {referencia, marca, tensao, aplicacao, itens:[...], avisos:[...]}"""
    import pymupdf

    doc = pymupdf.open(caminho)
    paginas = [p.get_text() for p in doc]
    linhas_p1 = [l for l in paginas[0].splitlines() if l.strip()]
    titulo = linhas_p1[0].strip() if linhas_p1 else os.path.splitext(os.path.basename(caminho))[0]
    texto = "\n".join(paginas)
    if marca is None:
        marca = "Prysmian" if "PRYSMIAN" in texto.upper() else ""
    todas = [l for l in texto.splitlines() if l.strip()]
    tensao = ""
    m = (re.search(r"(\d+(?:[.,]\d+)?\s*/\s*\d+(?:[.,]\d+)?\s*k?V)", texto, re.IGNORECASE)
         or RE_TENSAO.search(titulo) or RE_TENSAO.search(texto))
    if m:
        tensao = re.sub(r"\s+", "", m.group(1)).replace("KV", "kV").replace("kv", "kV")
    documento = next((l.strip() for l in todas if re.match(r"^[A-Z]{2}\d{2}_\w+_\d{8}$", l.strip())), "")
    aplic = aplicacao or aplicacao_sugerida(titulo, texto, tensao)
    info = {
        "marca": marca, "referencia": titulo, "tensao_isolamento": tensao,
        "condutor": _campo(todas, "Material do condutor"), "isolacao": _campo(todas, "Material da isolação"),
        "cobertura": _campo(todas, "Material da capa externa") or _campo(todas, "Material da cobertura"),
        "documento": documento, "arquivo": os.path.basename(caminho),
    }
    itens, avisos, vistos = [], [], set()
    for npag, pg in enumerate(paginas, start=1):
        ls = [l.strip() for l in pg.splitlines() if l.strip()]
        i = 0
        while i < len(ls):
            if RE_LINHA.match(ls[i]) and i + 7 < len(ls) and all(RE_NUM.match(x) for x in ls[i + 1:i + 8]):
                vals = dict(zip(COLUNAS, [ls[i]] + [_num(x) for x in ls[i + 1:i + 8]]))
                n, s = vals["n_condutores"], vals["secao"]
                rotulo_n, rotulo_s = RE_LINHA.match(ls[i]).groups()
                if _num(rotulo_n) != n or _num(rotulo_s) != s:
                    avisos.append(f"p.{npag}: '{ls[i]}' não confere com nº condutores {n} / seção {s}")
                sec_txt = str(s).replace(".", ",")
                codigo = f"{aplic}-1x{n}x{sec_txt}"
                if codigo.upper() in vistos:
                    avisos.append(f"p.{npag}: {codigo} repetido no catálogo (mantida a 1ª linha)")
                else:
                    vistos.add(codigo.upper())
                    itens.append({"codigo": codigo, "tensao": aplic, "formacao": f"1x{n}", "secao": s,
                                  "d_condutor": vals["d_condutor"], "esp_isolacao": vals["esp_isolacao"],
                                  "d_sobre_isolacao": None, "d_externo": vals["d_externo"],
                                  "peso_kg_km": vals["peso_kg_km"], "rcc": vals["rcc"],
                                  **info, "pagina": npag, "padrao": False,
                                  "fonte": f"{info['arquivo']} p.{npag}"})
                i += 8
            else:
                i += 1
    if not itens:
        avisos.append("Nenhuma tabela de dados construtivos reconhecida neste PDF.")
    return {"referencia": info["referencia"], "marca": marca, "tensao": tensao, "aplicacao": aplic,
            "documento": documento, "itens": itens, "avisos": avisos}


def chave_item(item: dict) -> tuple:
    """Identidade de um item no catálogo: código + marca + referência."""
    return (str(item.get("codigo", "")).upper(), str(item.get("marca") or "").upper(),
            str(item.get("referencia") or "").upper())


def mesclar(catalogo: list, itens: list) -> dict:
    """Acrescenta/atualiza itens (mesmo código+marca+referência é atualizado; o resto é novo)."""
    idx = {chave_item(i): i for i in catalogo}
    rel = {"novos": 0, "atualizados": 0}
    for it in itens:
        k = chave_item(it)
        if k in idx:
            padrao = idx[k].get("padrao", False)
            idx[k].update(it)
            idx[k]["padrao"] = padrao
            rel["atualizados"] += 1
        else:
            catalogo.append(dict(it))
            idx[k] = catalogo[-1]
            rel["novos"] += 1
    return rel
