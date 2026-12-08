"""
Leitura de catálogos (folhas de dados) de fabricantes em PDF para o catálogo de cabos.

Formatos suportados (folhas de dados Prysmian Brasil):
- baixa tensão/controle: tabela "DADOS CONSTRUTIVOS" com as colunas Construção básica | Nº condutores |
  Seção [mm²] | Ø condutor [mm] | Espessura isolação [mm] | Ø externo [mm] | Peso [kg/km] | Resistência a 20 °C;
- média tensão: tabela "ESPECIFICAÇÕES TÉCNICAS" com Seção [mm²] | Nº condutores | Ø condutor | Espessura da
  isolação | Ø sobre a isolação | Ø externo | Peso [kg/km] | Resistência a 20 °C. A classe vem do título
  ("15kV" -> 8,7/15 kV) e o condutor de alumínio leva à aplicação MTAL.
Outras folhas com a mesma tabela também funcionam.

Cada linha vira um item do catálogo com o código usado nos cálculos (APLICAÇÃO-1xNxSEÇÃO) e as
informações de origem: marca, referência (linha do produto), tensão, materiais, documento e página.
"""
from __future__ import annotations

import os
import re

# referência do produto -> aplicação do app (1ª regra que casar com o título; senão, heurística)
REGRAS_APLICACAO = [
    (r"\bUTP\b|\bCAT\.?\s*\d", "UTP"),          # cabo de rede (par trançado): nº de pares x seção
    (r"CTL\s*BFC|BLINDAD|BLINDAGEM", "CTBL"),
    (r"\bCTL\b|CONTROLE", "CT"),
    (r"INSTRUMENTA.*TERNA|TRIAD", "INST(T)"),
    (r"INSTRUMENTA|\bPARES\b", "INST(P)"),
]
COLUNAS = ["formacao_txt", "n_condutores", "secao", "d_condutor", "esp_isolacao", "d_externo", "peso_kg_km", "rcc"]
RE_LINHA = re.compile(r"^\s*(\d+)\s*[xX]\s*(\d+(?:[.,]\d+)?)\s*$")
RE_NUM = re.compile(r"^\s*-?\d+(?:[.,]\d+)*\s*$")
# classe de tensão no título da folha de MT (ex.: "EPROTENAX 90 15kV Cu B6") -> Uo/U
CLASSES_MT = {"3,6": "3,6/6", "6": "3,6/6", "7,2": "3,6/6", "10": "6/10", "12": "6/10", "15": "8,7/15",
              "17,5": "8,7/15", "20": "12/20", "24": "12/20", "25": "15/25", "35": "20/35", "36": "20/35"}
COLUNAS_MT = ["secao", "n_condutores", "d_condutor", "esp_isolacao", "d_sobre_isolacao", "d_externo",
              "peso_kg_km", "rcc"]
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


def classe_mt(titulo: str) -> str:
    """'EPRO COMPACT 105 15kV Cu B6' -> '8,7/15' (vazio se o título não traz uma classe de média tensão)."""
    m = re.search(r"(?<![/\d,.])(\d+(?:[.,]\d+)?)\s*kV\b", titulo, re.IGNORECASE)
    return CLASSES_MT.get(m.group(1).replace(".", ","), "") if m else ""


def _tabela_mt(ls: list[str]) -> list[dict]:
    """Linhas da tabela de MT: 8 números seguidos depois do cabeçalho (que termina em 'Resistência ... 20° C')."""
    ini = next((i for i, l in enumerate(ls) if re.search(r"20\s*°\s*C", l)
                and any("ESPECIFICA" in x.upper() for x in ls[:i])), None)
    if ini is None:
        return []
    linhas, i = [], ini + 1
    while i + 7 < len(ls) and all(RE_NUM.match(x) for x in ls[i:i + 8]):
        vals = dict(zip(COLUNAS_MT, [_num(x) for x in ls[i:i + 8]]))
        if not (isinstance(vals["n_condutores"], int) and 1 <= vals["n_condutores"] <= 4):
            break
        linhas.append(vals)
        i += 8
    return linhas


MARCAS = ["Prysmian", "Poliron", "Nexans", "Cobrecom", "Induscabos", "Conduspar", "Sil", "Corfio"]
RE_NUM_TOL = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(?:\+/-|±)\s*\d+(?:[.,]\d+)?\s*$")   # "6,8 +/-1,2"
# Poliron Machcontrol: cada linha "N x S" traz 3 variantes (padrão CM/CA | blindado fita de cobre E | armado trança de aço C)
VARIANTES_MACHCONTROL = [   # (referência, aplicação, colunas de Ø externo e peso na linha)
    ("CM", "CT", 0, 1),            # sem blindagem
    ("CA", "CTBL", 0, 1),          # blindagem de alumínio + dreno: mesmos dimensionais do padrão
    ("CM E", "CTBL", 3, 4),        # blindagem fita de cobre (B, trança de cobre, usa a mesma tabela)
    ("CM C", "CT", 6, 7),          # armado trança de aço (D, fita de aço, usa a mesma tabela)
]


def _numtol(s):
    m = RE_NUM_TOL.match(str(s))
    return _num(m.group(1)) if m else _num(s) if RE_NUM.match(str(s)) else None


def _tabela_variantes(paginas: list[str], info: dict) -> tuple[list, list]:
    """Folhas Poliron Machcontrol: título de página "Machcontrol XL – 500V – 0,5 mm²" e linhas
    "N x S" | Ø ext | peso | Ø int E | Ø ext E | peso E | Ø int C | Ø ext C | peso C."""
    texto = "\n".join(paginas)
    rcc = {}
    ls_all = [l.strip() for l in texto.splitlines() if l.strip()]
    for i, l in enumerate(ls_all):   # tabela de resistência: seção | DCR máx. a 20 °C
        if l.lower() == "(ohm/km)":
            j = i + 1
            while j + 1 < len(ls_all) and RE_NUM.match(ls_all[j]) and RE_NUM.match(ls_all[j + 1]):
                rcc[_num(ls_all[j])] = _num(ls_all[j + 1])
                j += 2
            break
    itens, avisos, vistos = [], [], set()
    for npag, pg in enumerate(paginas, start=1):
        ls = [l.strip() for l in pg.splitlines() if l.strip()]
        tit = next((l for l in ls if re.search(r"Machcontrol.*\d+\s*V\s*[–-]", l, re.IGNORECASE)), None)
        if not tit:
            continue
        linha_prod = re.match(r"(.*?)\s*[–-]\s*(\d+)\s*V", tit)
        produto, volts = linha_prod.group(1).strip().upper(), linha_prod.group(2)
        for i, l in enumerate(ls):
            m = RE_LINHA.match(l)
            if not m or i + 8 >= len(ls):
                continue
            vals = [_numtol(x) for x in ls[i + 1:i + 9]]
            if any(v is None for v in vals):
                continue
            n, s = int(m.group(1)), _num(m.group(2))
            d_cond = round((4 * s / 3.141592653589793) ** 0.5, 2)   # Ø equivalente da seção (a folha não traz)
            for suf, aplic, cd, cp in VARIANTES_MACHCONTROL:
                ref = f"{produto} {suf} {volts}V"
                codigo = f"{aplic}-1x{n}x{str(s).replace('.', ',')}"
                if (codigo.upper(), ref) in vistos:
                    continue
                vistos.add((codigo.upper(), ref))
                itens.append({"codigo": codigo, "tensao": aplic, "formacao": f"1x{n}", "secao": s,
                              "d_condutor": d_cond, "esp_isolacao": None, "d_sobre_isolacao": None,
                              "d_externo": vals[cd], "peso_kg_km": vals[cp], "rcc": rcc.get(s),
                              **info, "referencia": ref, "tensao_isolamento": f"{volts}V",
                              "isolacao": "XLPE", "cobertura": "PVC/ST2",
                              "condutor": "Cobre classe 5" + (", blindagem alumínio" if suf == "CA" else
                                                              ", blindagem fita de cobre" if suf == "CM E" else
                                                              ", armação trança de aço" if suf == "CM C" else ""),
                              "pagina": npag, "padrao": False, "fonte": f"{info['arquivo']} p.{npag}"})
    if itens:
        avisos.append("Ø do condutor calculado pela seção (a folha não traz); Ø externo = valor nominal, sem a tolerância.")
    return itens, avisos


# Poliron instrumentação (NBR 10300, 300 V): cada página traz uma tabela que vale para dois tipos de blindagem
# (mesmos dimensionais), ex.: "MA: blindagem alumínio" e "HM: sem blindagem". O blindado vem primeiro, para ser o
# item padrão (é o que mais se aproxima dos valores das planilhas antigas).
BLINDAGENS_INST = {
    "MA": (0, "blindagem em fita de alumínio e dreno"), "HM": (1, "sem blindagem"),
    "TA": (0, "blindagem total em fita de alumínio e dreno"), "TM": (1, "sem blindagem"),
    "ITA": (0, "blindagem individual e total em fita de alumínio e drenos"),
    "ITM": (1, "blindagem individual em fita de alumínio e drenos"),
}
NOMES_BLINDAGEM_INST = {"MA": "BLINDADO", "HM": "SEM BLINDAGEM", "TA": "BLINDAGEM TOTAL", "TM": "SEM BLINDAGEM",
                        "ITA": "BLINDAGEM INDIVIDUAL E TOTAL", "ITM": "BLINDAGEM INDIVIDUAL"}
RE_INST_MULTI = re.compile(r"^(\d+)\s*[xX]\s*([23])\s*[xX]\s*(\d+(?:[.,]\d+)?)$")   # "6 x 2 x 0,5" = 6 pares
RE_INST_UNICO = re.compile(r"^([234])\s*[xX]\s*(\d+(?:[.,]\d+)?)$")                 # "2 x 0,5" = 1 par


def _tabela_instrumentacao(paginas: list[str], info: dict) -> tuple[list, list]:
    """Folhas Poliron de instrumentação: páginas "Instrumentação/Instrumentation – TA – 0.5 mm2" com linhas
    "N x 2 x S" (N pares) ou "2 x S" / "3 x S" (1 par / 1 terna) | Ø externo | tolerância | peso."""
    if not re.search(r"NBR\s*10300", "\n".join(paginas[:2])):
        return [], []
    ls_all = [l.strip() for pg in paginas for l in pg.splitlines() if l.strip()]
    rcc = {}   # tabela "Máx. DCR @20ºC (Ohm/km)": seções numa linha, valores nas linhas seguintes
    secs = next(([_num(x) for x in re.findall(r"(\d+(?:,\d+)?)\s*mm2", l)] for l in ls_all
                 if len(re.findall(r"mm2", l)) >= 3), [])
    if secs and "(Ohm/km)" in ls_all:
        i = ls_all.index("(Ohm/km)") + 1
        vals = [_num(x) for x in ls_all[i:i + len(secs)] if RE_NUM.match(x)]
        if len(vals) == len(secs):
            rcc = dict(zip(secs, vals))
    volts = (re.search(r"(\d+)\s*V\b", "\n".join(paginas[:1])) or [None, "300"])[1]
    itens, avisos, quadras = [], [], set()
    for npag, pg in enumerate(paginas, start=1):
        ls = [l.strip() for l in pg.splitlines() if l.strip()]
        tipos = sorted({m.group(1) for l in ls for m in [re.match(r"^(MA|HM|TA|TM|ITA|ITM)\s*:", l)] if m},
                       key=lambda t: BLINDAGENS_INST[t][0])
        if not tipos:
            continue
        for i, l in enumerate(ls[:-3]):
            mm, mu = RE_INST_MULTI.match(l), RE_INST_UNICO.match(l)
            if not (mm or mu):
                continue
            d_ext, peso = _numtol(ls[i + 1]), _numtol(ls[i + 3])
            if d_ext is None or peso is None or not re.match(r"^\+/-", ls[i + 2]):
                continue
            if mm:
                n, por, s = int(mm.group(1)), int(mm.group(2)), _num(mm.group(3))
            else:
                n, por, s = 1, int(mu.group(1)), _num(mu.group(2))
                if por == 4:   # quadra: o app não tem esse agrupamento
                    quadras.add(l)
                    continue
            aplic = "INST(P)" if por == 2 else "INST(T)"
            for tp in tipos:
                itens.append({"codigo": f"{aplic}-1x{n}x{str(s).replace('.', ',')}", "tensao": aplic,
                              "formacao": f"1x{n}", "secao": s,
                              "d_condutor": round((4 * s / 3.141592653589793) ** 0.5, 2),   # a folha não traz
                              "esp_isolacao": None, "d_sobre_isolacao": None, "d_externo": d_ext, "peso_kg_km": peso,
                              "rcc": rcc.get(s), **info,
                              "referencia": f"INSTRUMENTAÇÃO {tp} {NOMES_BLINDAGEM_INST[tp]} {volts}V",
                              "tensao_isolamento": f"{volts}V", "isolacao": "PVC/E (105 °C)", "cobertura": "PVC/ST1",
                              "condutor": f"Cobre classe 2, {BLINDAGENS_INST[tp][1]}",
                              "pagina": npag, "padrao": False, "fonte": f"{info['arquivo']} p.{npag}"})
    if itens:
        avisos.append("Ø do condutor calculado pela seção (a folha não traz); Ø externo = valor nominal, sem a tolerância.")
    if quadras:
        avisos.append(f"{len(quadras)} formações em quadra (ex.: {sorted(quadras)[0]}) ficaram de fora: o app só tem pares e ternas.")
    return itens, avisos


def awg_mm(awg: float) -> tuple[float, float]:
    """Bitola AWG -> (Ø do condutor [mm], seção [mm²])."""
    d = 0.127 * 92 ** ((36 - awg) / 39)
    return round(d, 2), round(3.141592653589793 * d * d / 4, 2)


def _dados_gerais(todas: list[str], titulo: str, texto: str, paginas: list[str]) -> dict | None:
    """Folha de produto único: bloco 'DADOS GERAIS' com os rótulos seguidos dos valores na mesma ordem
    (Nome do produto | Seção transversal AWG | Diâmetro externo nominal [mm] | Peso [kg/km])."""
    ls = [l.strip() for l in todas]
    ini = next((i for i, l in enumerate(ls) if l.upper() == "DADOS GERAIS"), None)
    if ini is None:
        return None
    fim = next((i for i in range(ini + 1, min(ini + 12, len(ls))) if ls[i].upper().startswith("PESO")), None)
    if fim is None:
        return None
    rotulos = ls[ini + 1:fim + 1]
    valores = ls[fim + 1:fim + 1 + len(rotulos)]
    campos = dict(zip([r.upper() for r in rotulos], valores))
    pega = lambda chave: next((v for r, v in campos.items() if chave in r and RE_NUM.match(v)), None)
    awg, d_ext, peso = pega("AWG"), pega("DIÂMETRO EXTERNO"), pega("PESO")
    if awg is None or d_ext is None or peso is None:
        return None
    m = re.search(r"(\d+)\s*-?\s*P(?:ARES|\b)", f"{titulo}\n{texto}".upper())
    n = int(m.group(1)) if m else 1
    d_cond, secao = awg_mm(_num(awg))
    rcc = None
    for i, l in enumerate(ls):   # "Rcc máxima (a 20 ºC)" | "Ω/100m" | "8,5"  -> Ω/km
        if l.upper().startswith("RCC") and i + 2 < len(ls) and RE_NUM.match(ls[i + 2]):
            rcc = _num(ls[i + 2]) * (10 if "100" in ls[i + 1] else 1)
            break
    pag = next((k for k, pg in enumerate(paginas, start=1) if "DADOS GERAIS" in pg.upper()), 1)
    return {"n_condutores": n, "secao": secao, "d_condutor": d_cond, "d_externo": _num(d_ext),
            "peso_kg_km": _num(peso), "rcc": rcc, "awg": _num(awg), "pagina": pag}


def aplicacao_sugerida(titulo: str, texto: str, tensao: str) -> str:
    t = f"{titulo} {texto[:600]}".upper()
    mt = classe_mt(titulo)
    if mt:
        aluminio = re.search(r"\bAL\b", titulo.upper()) or "ALUM" in _campo(texto.splitlines(), "Material do condutor").upper()
        return ("MTAL" if aluminio else "MT") + mt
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
        # pelo nome do arquivo ("POLIRON-CABO DE CONTROLE.pdf") e, se não der, pelo texto da folha
        arq_up, txt_up = os.path.basename(caminho).upper(), texto.upper()
        marca = (next((m for m in MARCAS if arq_up.startswith(m.upper())), None)
                 or next((m for m in MARCAS if m.upper() in txt_up), ""))
    todas = [l for l in texto.splitlines() if l.strip()]
    tensao = ""
    m = (re.search(r"(\d+(?:[.,]\d+)?\s*/\s*\d+(?:[.,]\d+)?\s*k?V)", texto, re.IGNORECASE)
         or RE_TENSAO.search(titulo) or RE_TENSAO.search(texto))
    if classe_mt(titulo):
        tensao = classe_mt(titulo) + "kV"
    elif m:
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
    if not itens:   # folha de média tensão
        for npag, pg in enumerate(paginas, start=1):
            for vals in _tabela_mt([l.strip() for l in pg.splitlines() if l.strip()]):
                n, s = vals["n_condutores"], vals["secao"]
                codigo = f"{aplic}-1x{n}x{str(s).replace('.', ',')}"
                if codigo.upper() in vistos:
                    avisos.append(f"p.{npag}: {codigo} repetido no catálogo (mantida a 1ª linha)")
                    continue
                vistos.add(codigo.upper())
                itens.append({"codigo": codigo, "tensao": aplic, "formacao": f"1x{n}", "secao": s,
                              "d_condutor": vals["d_condutor"], "esp_isolacao": vals["esp_isolacao"],
                              "d_sobre_isolacao": vals["d_sobre_isolacao"], "d_externo": vals["d_externo"],
                              "peso_kg_km": vals["peso_kg_km"], "rcc": vals["rcc"],
                              **info, "pagina": npag, "padrao": False, "fonte": f"{info['arquivo']} p.{npag}"})
        itens.sort(key=lambda it: (it["formacao"], it["secao"]))
    if not itens:   # folhas Poliron de instrumentação (cada tabela vale para dois tipos de blindagem)
        its, avs = _tabela_instrumentacao(paginas, info)
        if its:
            itens, avisos = its, avisos + avs
            aplic, tensao = "INST(P)/INST(T)", its[0]["tensao_isolamento"]
            info["referencia"] = "INSTRUMENTAÇÃO " + "/".join(dict.fromkeys(i["referencia"].split()[1] for i in its))
    if not itens:   # folhas com várias variantes por linha (Poliron Machcontrol)
        its, avs = _tabela_variantes(paginas, info)
        if its:
            itens, avisos = its, avisos + avs
            aplic = "CT/CTBL"
            tensao = "/".join(sorted({i["tensao_isolamento"] for i in its}, key=len))
            info["referencia"] = its[0]["referencia"].rsplit(" CM", 1)[0]
    if not itens:   # folha de produto único (ex.: cabo de rede): "DADOS GERAIS" com AWG, Ø externo e peso
        it = _dados_gerais(todas, titulo, texto, paginas)
        if it:
            n, s = it["n_condutores"], it["secao"]
            itens.append({"codigo": f"{aplic}-1x{n}x{str(s).replace('.', ',')}", "tensao": aplic, "formacao": f"1x{n}",
                          "secao": s, "d_condutor": it["d_condutor"], "esp_isolacao": None, "d_sobre_isolacao": None,
                          "d_externo": it["d_externo"], "peso_kg_km": it["peso_kg_km"], "rcc": it["rcc"],
                          **info, "condutor": info["condutor"] or ("Cobre" if "COBRE" in texto.upper() else ""),
                          "isolacao": info["isolacao"] or next((m for m in ("PEAD", "PVC", "PE") if f" {m}" in texto.upper()), ""),
                          "cobertura": info["cobertura"] or next((m for m in ("LSZH", "PVC") if m in texto.upper()), ""),
                          "pagina": it["pagina"], "padrao": False,
                          "fonte": f"{info['arquivo']} p.{it['pagina']}"})
            avisos.append(f"{it['awg']} AWG = {str(s).replace('.', ',')} mm²; {n} pares (lidos do título/descrição)")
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
