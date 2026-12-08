"""
Importação de lista de cabos em CSV ou Excel (formato livre, cabeçalhos reconhecidos por apelidos),
e geração do modelo de planilha para preenchimento.

Também lê listas "DE-PARA" de projeto (ex.: 151-LST-00637): cabeçalho em várias linhas, aba que não é a primeira,
linhas de seção ("3- Cabos de Controle e Instrumentação"), formação escrita como "1x4C", "1x1P", "3x1C",
"2x(3x1C)" e isolação/tensão como "PVC 500V" ou "HEPR 0,6/1kV". A aplicação (BT, CT, INST…) sai daí.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from .modelo import agora, num

COLUNAS = {
    "tag": ["tag", "cabo", "tagdocabo", "tagcabo", "circuito", "identificacaotag", "identificacao"],
    "aplicacao": ["aplicacao", "tipo", "tipodecabo", "classe"],
    "isolacao": ["formacaotipo", "isolacao", "tensao", "tensaodeisolamento", "isolamento"],
    "secao": ["secao", "secaomm2", "secaomm", "bitola"],
    "n_cabos": ["ncabos", "nodecabos", "numerodecabos", "cabosporcircuito", "ncabosdocircuito", "quantidade", "qtd"],
    "n_condutores": ["ncondutores", "nodecondutores", "condutores", "ncond", "nocond", "nocondutores", "pares",
                     "ternas", "nparesouternas", "veias", "nveias", "formacao"],
    "montagem": ["montagem", "tipodemontagem", "arranjo"],
    "rota": ["rota", "percurso", "trechos", "trecho"],
    "origem": ["origem", "de", "detag"],
    "destino": ["destino", "para", "paratag"],
    "comprimento": ["comprimento", "comprimentom", "comprimentonota1m", "comprimentonota1"],
    "area": ["area", "areacwa", "cwa"],
    "sinal": ["ref", "sinal", "referencia"],
    "obs": ["obs", "observacao", "observacoes"],
}
APLICACOES = ["MT3,6/6", "MT6/10", "MT8,7/15", "MT12/20", "MT15/25", "MT20/35", "MTAL3,6/6", "MTAL6/10",
              "MTAL8,7/15", "MTAL12/20", "MTAL15/25", "MTAL20/35", "BT", "CT", "CTBL", "INST(P)", "INST(T)", "UTP"]
_RE_SECAO_LINHA = re.compile(r"^\s*\d+(\.\d+)*\s*[-–.)]\s*\S")


def _n(s) -> str:
    s = "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("º", "o").replace("°", "o"))


def _abas(nome: str, dados: bytes) -> list[list[list]]:
    """Linhas de cada aba (CSV = uma aba só)."""
    if nome.lower().endswith((".xlsx", ".xlsm")):
        wb = load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
        return [[list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets]
    texto = None
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = dados.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialeto = csv.Sniffer().sniff(texto[:4000], delimiters=";,\t")
    except csv.Error:
        dialeto = csv.excel
        dialeto.delimiter = ";"
    return [[r for r in csv.reader(io.StringIO(texto), dialeto)]]


def _cabecalho(linhas: list[list]):
    """(linha do cabeçalho, nº de linhas que ele ocupa, {coluna: campo}) ou None.
    O rótulo de cada coluna junta até 3 linhas (cabeçalhos como 'Formação' / 'Tipo' ou 'Nº' / 'Cond.')."""
    alias = {a: k for k, lst in COLUNAS.items() for a in lst}
    for i, r in enumerate(linhas[:40]):
        if not any(_n(c) in alias and alias[_n(c)] == "tag" or "tag" in _n(c) for c in r if c is not None):
            continue
        for k in (3, 2, 1):
            bloco = linhas[i:i + k]
            larg = max(len(x) for x in bloco)
            rotulos = [_n("".join(str(x[j]) for x in bloco if j < len(x) and x[j] is not None)) for j in range(larg)]
            mapa = {j: alias[rot] for j, rot in enumerate(rotulos) if rot in alias}
            if "tag" in mapa.values():
                # um campo por coluna: fica a primeira coluna de cada campo
                vistos, final = set(), {}
                for j, campo in sorted(mapa.items()):
                    if campo not in vistos:
                        final[j] = campo
                        vistos.add(campo)
                return i, k, final
    return None


def _texto(v) -> str:
    return re.sub(r"\s*\n\s*", " / ", str(v if v is not None else "")).strip()


def interpretar_formacao(texto):
    """'1x4C' -> (1, 4, 'C', 'L'); '3x1C' -> (3, 1, 'C', 'T'); '2x(3x1C)' -> (6, 1, 'C', 'T');
    '1x1P' -> (1, 1, 'P', 'L'); número puro -> (None, n, None, None); não reconhecida -> None."""
    if isinstance(texto, (int, float)):
        return None, texto, None, None
    s = re.sub(r"\s+", "", str(texto or "")).upper().replace("X", "x")
    if not s:
        return None
    if re.fullmatch(r"\d+([.,]\d+)?", s):
        return None, num(s), None, None
    m = re.fullmatch(r"(\d+)x\((\d+)x1([CPT])\)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return a * b, 1, m.group(3), "T" if b == 3 else "L"
    m = re.fullmatch(r"(\d+)x(\d+)([CPT])", s)
    if m:
        a, b, k = int(m.group(1)), int(m.group(2)), m.group(3)
        if b == 1 and a > 1 and k == "C":   # cabos singelos
            return a, 1, k, "T" if a % 3 == 0 else "L"
        return a, b, k, "L"
    m = re.fullmatch(r"(\d+)([CPT])", s)   # '4P' (cabo de rede: 4 pares), '4C'
    if m:
        return None, int(m.group(1)), m.group(2), "L"
    return None


def interpretar_isolacao(texto) -> tuple[str, str]:
    """'HEPR 0,6/1kV' -> ('BT', '0,6/1kV'); 'PVC 0,75kV' -> ('BT', '450/750V'); 'EPR 8,7/15kV' -> ('MT', '8,7/15');
    'PVC 500V' -> ('', '500V'). Classe vazia = depende da formação (controle ou instrumentação)."""
    s = re.sub(r"\s+", "", str(texto or "")).upper()
    if "UTP" in s:   # 'CABO UTP', 'U/UTP CAT6A': cabo de rede
        return "UTP", ""
    m = re.search(r"(\d+(?:,\d+)?)/(\d+(?:,\d+)?)KV", s)
    if m:
        a, b = m.group(1), m.group(2)
        if num(b) and num(b) > 1:
            return "MT", f"{a}/{b}"
        return "BT", f"{a}/{b}kV"
    if re.search(r"0,75KV|450/750V|750V", s):
        return "BT", "450/750V"
    m = re.search(r"(\d+)V", s)
    if m:
        return "", f"{m.group(1)}V"
    return "", ""


def _secao_num(v):
    if isinstance(v, (int, float)):
        return v
    s = str(v or "").upper().replace("+SH", "").replace("MM²", "").replace("MM2", "").strip()
    m = re.fullmatch(r"(\d+)\s*AWG", s)   # '23 AWG' -> 0,26 mm²
    if m:
        from .catalogo_pdf import awg_mm
        return awg_mm(int(m.group(1)))[1]
    return num(s)


def _aplicacao(classe, tensao, letra, secao_lista, tag) -> str:
    if classe == "MT":
        return "MT" + tensao
    if classe == "UTP":
        return "UTP"
    if letra == "P":
        return "INST(P)"
    if letra == "T":
        return "INST(T)"
    sec = _n(secao_lista)
    if classe == "BT":
        return "BT"
    if letra == "C":
        if tensao in ("300V", "500V", "600V") or "controle" in sec and "instrument" not in sec:
            return "CT"
        if "forca" in sec or "alimentac" in sec:
            return "BT"
    # sem formação reconhecida: pela seção da lista ou pela letra da TAG
    if "forca" in sec or "alimentac" in sec:
        return "BT"
    t = str(tag or "")[:1].upper()
    return {"I": "INST(P)", "C": "CT", "F": "BT", "A": "BT"}.get(t, "")


def ler(nome: str, dados: bytes) -> dict:
    """Lê a lista sem gravar: {colunas, secoes: [{nome, cabos}], linhas: [(secao, {campo: valor})]}."""
    melhor = None
    for linhas in _abas(nome, dados):
        cab = _cabecalho(linhas)
        if not cab:
            continue
        i, k, mapa = cab
        jtag = next(j for j, c in mapa.items() if c == "tag")
        secao, regs = "", []
        for r in linhas[i + k:]:
            if not r:
                continue
            tag = r[jtag] if jtag < len(r) else None
            cheias = [c for c in r if c not in (None, "") and str(c).strip()]
            # linha de seção ("3- Cabos de Controle e Instrumentação"): um texto só, em qualquer coluna
            if (len(cheias) == 1 and isinstance(cheias[0], str) and _RE_SECAO_LINHA.match(cheias[0])
                    and len(cheias[0]) < 120 and not re.search(r"\d[xX]\d", cheias[0])):
                secao = cheias[0].strip()
                continue
            if tag in (None, "") or not str(tag).strip():
                continue
            regs.append((secao, {c: (r[j] if j < len(r) else None) for j, c in mapa.items()}))
        if melhor is None or len(regs) > len(melhor["linhas"]):
            melhor = {"colunas": sorted(set(mapa.values())), "linhas": regs}
    if melhor is None:
        raise ValueError("Cabeçalho não encontrado: é preciso uma coluna 'Tag' (em qualquer aba).")
    cont = {}
    for s, _ in melhor["linhas"]:
        cont[s] = cont.get(s, 0) + 1
    melhor["secoes"] = [{"nome": s, "cabos": n} for s, n in cont.items()]
    return melhor


def importar(proj: dict, nome: str, dados: bytes, secoes: list | None = None) -> dict:
    """Importa a lista. secoes = nomes das seções a importar (None = todas)."""
    lido = ler(nome, dados)
    por_tag = {c["tag"]: c for c in proj["cabos"]}
    rel = {"novos": 0, "atualizados": 0, "ignorados": 0, "colunas": lido["colunas"], "secoes": lido["secoes"],
           "fora_das_secoes": 0, "sem_formacao": [], "formacao_nao_reconhecida": [], "sem_aplicacao": []}
    for secao, d in lido["linhas"]:
        if secoes is not None and _n(secao) not in {_n(x) for x in secoes}:
            rel["fora_das_secoes"] += 1
            continue
        tag = str(d.get("tag") or "").strip()
        if not tag:
            rel["ignorados"] += 1
            continue
        novo = {"tag": tag}
        obs = []
        classe, tensao = interpretar_isolacao(d.get("isolacao")) if "isolacao" in d else ("", "")
        if "n_condutores" in d:
            f = interpretar_formacao(d["n_condutores"])
            if f is None:
                bruto = _texto(d["n_condutores"])
                (rel["sem_formacao"] if not re.search(r"\d", bruto) else rel["formacao_nao_reconhecida"]).append(tag)
                novo["n_condutores"] = None
                if bruto and bruto != "-":
                    obs.append(f"Formação na lista: {bruto}")
                letra = None
            else:
                n_cab, n_cond, letra, mont = f
                novo["n_condutores"] = n_cond
                if n_cab is not None:
                    novo["n_cabos"] = n_cab
                if mont:
                    novo["montagem"] = mont
        else:
            letra = None
        if "secao" in d:
            s = _secao_num(d["secao"])
            novo["secao"] = s
            if (s is None or "AWG" in _texto(d["secao"]).upper()) and _texto(d["secao"]) not in ("", "-"):
                obs.append(f"Seção na lista: {_texto(d['secao'])}" + (f" (= {str(s).replace('.', ',')} mm²)" if s else ""))
        if "n_cabos" in d and num(d["n_cabos"]) is not None:
            novo["n_cabos"] = num(d["n_cabos"])
        if "montagem" in d:
            novo["montagem"] = (str(d["montagem"] or "L").strip().upper()[:1] or "L")
        apl = str(d.get("aplicacao") or "").strip().upper()
        if not apl and ("isolacao" in d or letra):
            apl = _aplicacao(classe, tensao, letra, secao, tag)
        if apl or "aplicacao" in d:
            novo["aplicacao"] = apl
        if not apl:
            rel["sem_aplicacao"].append(tag)
        if tensao and apl in ("BT", "CT", "CTBL"):
            novo["tensao"] = tensao
        if "rota" in d:
            novo["rota"] = [x.strip() for x in re.split(r"[;,\n]", str(d["rota"] or "")) if x.strip()]
            novo["rota_pendente"] = []
        for k in ("origem", "destino"):
            if k in d:
                novo[k] = _texto(d[k])
        if "comprimento" in d and num(d["comprimento"]) is not None:
            novo["comprimento_lista"] = num(d["comprimento"])
        for k, rot in (("isolacao", "Isolação"), ("sinal", "Sinal"), ("area", "Área")):
            if _texto(d.get(k)) not in ("", "-"):
                obs.append(f"{rot}: {_texto(d[k])}")
        if secao:
            obs.append(f"Seção da lista: {secao}")
        if "obs" in d and _texto(d["obs"]):
            obs.insert(0, _texto(d["obs"]))
        if obs or "obs" in d:
            novo["obs"] = "; ".join(obs)
        if tag in por_tag:
            por_tag[tag].update(novo)
            rel["atualizados"] += 1
        else:
            base = {"tag": tag, "aplicacao": "", "secao": None, "n_cabos": 1, "n_condutores": None, "montagem": "L",
                    "rota": [], "rota_pendente": [], "origem": "", "destino": "", "fonte": nome, "obs": ""}
            base.update(novo)
            proj["cabos"].append(base)
            por_tag[tag] = base
            rel["novos"] += 1
    proj["historico"].append({"quando": agora(), "acao": "importar_lista_cabos", "arquivo": nome,
                              "detalhe": {k: rel[k] for k in ("novos", "atualizados")}})
    return rel


def modelo_planilha() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cabos"
    cab = ["Tag", "Aplicação", "Seção [mm²]", "Nº cabos do circuito", "Nº condutores / pares / ternas", "Montagem",
           "Origem", "Destino", "Rota", "Obs"]
    ws.append(cab)
    ws.append(["F01151AG056", "BT", 4, 1, 4, "L", "CCM-01", "BOMBA-01", "LT F-305(800); LT F-305(400)", ""])
    ws.append(["F01151BB184", "BT", 120, 6, 1, "T", "QGBT", "CCM-02", "", "rota em branco = definir no app"])
    ws.append(["I01151FT001", "INST(P)", 1, 1, 2, "L", "FT-001", "PI-01", "LT C/I-305(400)", "trecho C/I: o app escolhe o compartimento I"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
    for col, w in zip("ABCDEFGHIJ", (18, 12, 12, 12, 16, 10, 14, 14, 50, 40)):
        ws.column_dimensions[col].width = w
    ws2 = wb.create_sheet("Instruções")
    for linha in [
        "Preencha uma linha por circuito. Só a coluna Tag é obrigatória; as demais podem ser completadas no app.",
        "Aplicação: " + ", ".join(APLICACOES),
        "Montagem: L = linear, T = trifólio.",
        "Nº condutores: para força/controle, nº de condutores do cabo; para instrumentação, nº de pares (INST(P)) ou ternas (INST(T)).",
        "Rota: nomes dos trechos separados por ';' (ex.: LT F-305(800); LT F-305(400)). Pode ficar em branco e ser traçada no app.",
        "A combinação Aplicação + Nº condutores + Seção deve existir no catálogo do projeto (ex.: BT-1x4x2,5).",
    ]:
        ws2.append([linha])
    ws2.column_dimensions["A"].width = 140
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
