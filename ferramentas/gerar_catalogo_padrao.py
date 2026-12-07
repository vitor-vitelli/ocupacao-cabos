"""
Gera ocupacao/dados/catalogo_padrao.json a partir da Tabela1 das planilhas legadas.
União por código (case-insensitive). Em conflito vale a planilha da disciplina "dona" da família de cabo
(INST/CT -> C&I, CTBL -> SDAI, demais -> FORÇA) e o conflito é listado.
uso: python ferramentas/gerar_catalogo_padrao.py <pasta_com_xlsm>
"""
import glob
import json
import os
import sys

from openpyxl import load_workbook

DONO = {"INST": "INSTRUMENTA", "CT": "INSTRUMENTA", "CTBL": "SDAI"}


def dono(tensao: str) -> str:
    t = tensao.upper()
    if t.startswith("INST"):
        return DONO["INST"]
    if t == "CTBL":
        return DONO["CTBL"]
    if t == "CT":
        return DONO["CT"]
    return "FORÇA"


pasta = sys.argv[1]
arqs = sorted(glob.glob(os.path.join(pasta, "*.xlsm")))
todos = {}
for arq in arqs:
    ws = load_workbook(arq, read_only=True, data_only=True)["MemoriaLeitos"]
    for r in ws.iter_rows(min_row=1001, max_row=1470, min_col=4, max_col=13, values_only=True):
        cod = r[0]
        if not cod or r[7] is None:
            continue
        item = {"codigo": str(cod), "tensao": str(cod).split("-")[0], "formacao": r[2], "secao": r[3],
                "d_condutor": r[4], "esp_isolacao": r[5], "d_sobre_isolacao": r[6], "d_externo": r[7],
                "peso_kg_km": r[8], "rcc": r[9], "fonte": os.path.basename(arq)}
        todos.setdefault(item["codigo"].upper(), []).append(item)

cat, conflitos = {}, []
for k, itens in todos.items():
    preferidos = [i for i in itens if dono(i["tensao"]) in i["fonte"].upper()] or itens
    escolhido = preferidos[0]
    cat[k] = escolhido
    for i in itens:
        if (i["d_condutor"], i["d_externo"], i["peso_kg_km"]) != \
                (escolhido["d_condutor"], escolhido["d_externo"], escolhido["peso_kg_km"]):
            conflitos.append((k, i["fonte"][:50], escolhido, i))

saida = os.path.join(os.path.dirname(__file__), "..", "ocupacao", "dados", "catalogo_padrao.json")
os.makedirs(os.path.dirname(saida), exist_ok=True)
with open(saida, "w", encoding="utf-8") as fp:
    json.dump(list(cat.values()), fp, ensure_ascii=False, indent=1)
print(f"{len(cat)} itens gravados em {os.path.abspath(saida)}; {len(conflitos)} valores divergentes "
      f"(mantido o da disciplina dona; dentro do mesmo arquivo, a 1ª ocorrência, como o VLOOKUP)")
for c in conflitos[:20]:
    print("  ", c[0], "|", c[1], "| mantido:", (c[2]["d_condutor"], c[2]["d_externo"], c[2]["peso_kg_km"]),
          "| ignorado:", (c[3]["d_condutor"], c[3]["d_externo"], c[3]["peso_kg_km"]))
