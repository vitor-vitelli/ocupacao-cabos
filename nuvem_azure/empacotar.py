"""Gera o pacote do app para o Azure App Service (Linux, Python 3.12).

uso:  python nuvem_azure/empacotar.py      ->  nuvem_azure/dist/ocupacao-azure.zip

O pacote leva só o código (app/ e ocupacao/) e um requirements.txt com o gunicorn.
Planilhas, IFC, catálogos em PDF e a pasta projetos/ ficam de fora.
"""
from __future__ import annotations

import os
import zipfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AQUI = os.path.dirname(os.path.abspath(__file__))
FORA = {"__pycache__"}
EXT_FORA = {".pyc", ".ifc", ".glb", ".xlsx", ".xlsm", ".pdf", ".tmp"}


def main():
    destino = os.path.join(AQUI, "dist", "ocupacao-azure.zip")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    n = 0
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for pasta in ("app", "ocupacao"):
            for raiz, dirs, arqs in os.walk(os.path.join(RAIZ, pasta)):
                dirs[:] = [d for d in dirs if d not in FORA]
                for a in arqs:
                    if os.path.splitext(a)[1].lower() in EXT_FORA:
                        continue
                    caminho = os.path.join(raiz, a)
                    z.write(caminho, os.path.relpath(caminho, RAIZ).replace(os.sep, "/"))
                    n += 1
        z.write(os.path.join(AQUI, "requirements.txt"), "requirements.txt")
    print(f"{destino}  ({n + 1} arquivos, {os.path.getsize(destino) // 1024} KB)")


if __name__ == "__main__":
    main()
