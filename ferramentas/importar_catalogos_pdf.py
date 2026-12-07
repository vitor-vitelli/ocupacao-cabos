"""
Acrescenta ao catálogo padrão (ocupacao/dados/catalogo_padrao.json) os cabos das folhas de dados em PDF
de uma pasta, e gera uma planilha de conferência comparando com os itens das planilhas legadas.

uso: python ferramentas/importar_catalogos_pdf.py <pasta_com_pdfs> [planilha_conferencia.xlsx]
"""
import glob
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from ocupacao.catalogo_pdf import ler_pdf, mesclar  # noqa: E402

pasta = sys.argv[1]
saida_conf = sys.argv[2] if len(sys.argv) > 2 else os.path.join(pasta, "conferencia_catalogo.xlsx")
arq_cat = os.path.join(RAIZ, "ocupacao", "dados", "catalogo_padrao.json")
with open(arq_cat, encoding="utf-8") as fp:
    cat = json.load(fp)
legado = {}
for i in cat:
    if not i.get("marca"):
        legado.setdefault(str(i["codigo"]).upper(), i)

novos = []
for pdf in sorted(glob.glob(os.path.join(pasta, "*.pdf"))):
    r = ler_pdf(pdf)
    rel = mesclar(cat, r["itens"])
    novos += r["itens"]
    print(f"{os.path.basename(pdf)}: {r['marca']} {r['referencia']} {r['tensao']} -> {r['aplicacao']}: "
          f"{len(r['itens'])} cabos ({rel['novos']} novos, {rel['atualizados']} atualizados)")
    for a in r["avisos"]:
        print("   aviso:", a)

with open(arq_cat, "w", encoding="utf-8") as fp:
    json.dump(cat, fp, ensure_ascii=False, indent=1)
print(f"catálogo padrão: {len(cat)} itens")

# planilha de conferência
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Font, PatternFill  # noqa: E402

wb = Workbook()
ws = wb.active
ws.title = "Fabricantes x planilhas"
cab = ["Código", "Marca", "Referência", "Tensão", "Isolação", "Cobertura", "Ø condutor [mm]", "Esp. isolação [mm]",
       "Ø externo [mm]", "Peso [kg/km]", "Resistência 20°C [Ω/km]", "Fonte",
       "Ø externo planilha [mm]", "Peso planilha [kg/km]", "Dif. Ø externo [%]", "Dif. peso [%]"]
ws.append(cab)
for c in ws[1]:
    c.font = Font(bold=True)
amarelo = PatternFill("solid", fgColor="FFEB9C")
for it in novos:
    lg = legado.get(it["codigo"].upper())
    de = dp = None
    if lg and lg.get("d_externo") and lg.get("peso_kg_km"):
        de = round((it["d_externo"] / lg["d_externo"] - 1) * 100, 1)
        dp = round((it["peso_kg_km"] / lg["peso_kg_km"] - 1) * 100, 1)
    ws.append([it["codigo"], it["marca"], it["referencia"], it["tensao_isolamento"], it["isolacao"], it["cobertura"],
               it["d_condutor"], it["esp_isolacao"], it["d_externo"], it["peso_kg_km"], it["rcc"], it["fonte"],
               lg.get("d_externo") if lg else None, lg.get("peso_kg_km") if lg else None, de, dp])
    if (de is not None and abs(de) > 10) or (dp is not None and abs(dp) > 15):
        for c in ws[ws.max_row]:
            c.fill = amarelo
for col, w in zip("ABCDEFGHIJKLMNOP", [16, 10, 24, 10, 22, 26, 10, 10, 10, 10, 12, 34, 12, 12, 10, 10]):
    ws.column_dimensions[col].width = w
ws.freeze_panes = "B2"
ws.auto_filter.ref = ws.dimensions
wb.save(saida_conf)
print("conferência:", saida_conf)
