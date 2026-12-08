"""
Acrescenta ao catálogo padrão os cabos de instrumentação Poliron tipo HM (1 par ou 1 terna, 300 V).

A folha "POLIRON - Cabo de Instrumentação - TIpo HM.pdf" traz a tabela de dados construtivos como desenho, sem
texto legível, então os valores abaixo foram transcritos da tabela "Cabo de Instrumentação PVC/E-ST1 - Tipo HM -
Condutor: Classe 2 - 300 V". A folha não dá o Ø do condutor: usa-se o Ø equivalente da seção, √(4·S/π), o que deixa
o volume de material combustível um pouco maior (a favor da segurança), como nos cabos Poliron Machcontrol.

uso: python ferramentas/importar_poliron_hm.py
"""
import json
import math
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from ocupacao.catalogo_pdf import mesclar  # noqa: E402

ARQUIVO = "POLIRON - Cabo de Instrumentação - TIpo HM.pdf"
# descrição, formação (P = par, T = terna), seção [mm²], esp. isolação [mm], esp. cobertura [mm], Ø externo [mm],
# peso [kg/km], força máx. de puxamento [kgf], lance máximo [m]
TABELA = [
    ("205 HM FR", "P", 0.5, 0.4, 0.9, 5.3, 34, 4, 5000),
    ("275 HM FR", "P", 0.75, 0.4, 0.9, 5.9, 43, 6, 7000),
    ("201 HM FR", "P", 1, 0.4, 0.9, 6.2, 49, 8, 7000),
    ("215 HM FR", "P", 1.5, 0.4, 1.0, 6.8, 63, 12, 5300),
    ("225 HM FR", "P", 2.5, 0.6, 1.0, 8.7, 98, 20, 4000),
    ("305 HM FR", "T", 0.5, 0.4, 0.9, 5.6, 43, 6, 5000),
    ("375 HM FR", "T", 0.75, 0.4, 0.9, 6.2, 54, 9, 7000),
    ("301 HM FR", "T", 1, 0.4, 1.0, 6.6, 63, 12, 6300),
    ("315 HM FR", "T", 1.5, 0.4, 1.0, 7.3, 83, 18, 5000),
    ("325 HM FR", "T", 2.5, 0.6, 1.1, 9.2, 131, 30, 3500),
]


def itens() -> list:
    out = []
    for desc, pt, s, esp_i, esp_c, d_ext, peso, _forca, _lance in TABELA:
        aplic = "INST(P)" if pt == "P" else "INST(T)"
        sec = str(s).replace(".", ",").removesuffix(",0")
        out.append({
            "codigo": f"{aplic}-1x1x{sec}", "tensao": aplic, "formacao": "1x1", "secao": s,
            "d_condutor": round(math.sqrt(4 * s / math.pi), 2), "esp_isolacao": esp_i, "d_sobre_isolacao": None,
            "d_externo": d_ext, "peso_kg_km": peso, "rcc": None,
            "marca": "Poliron", "referencia": f"HM FR PVC/E-ST1 300V ({desc})", "tensao_isolamento": "300V",
            "condutor": "Cobre classe 2", "isolacao": "PVC/E (105 °C)", "cobertura": "PVC/ST1",
            "documento": "", "arquivo": ARQUIVO, "pagina": 1, "padrao": False, "fonte": f"{ARQUIVO} p.1",
        })
    return out


if __name__ == "__main__":
    arq = os.path.join(RAIZ, "ocupacao", "dados", "catalogo_padrao.json")
    with open(arq, encoding="utf-8") as fp:
        cat = json.load(fp)
    rel = mesclar(cat, itens())
    with open(arq, "w", encoding="utf-8") as fp:
        json.dump(cat, fp, ensure_ascii=False, indent=1)
    print(f"Poliron HM: {rel['novos']} novos, {rel['atualizados']} atualizados; catálogo padrão: {len(cat)} itens")
