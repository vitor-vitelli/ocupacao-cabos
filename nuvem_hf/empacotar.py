"""Monta a pasta que vai para o Space do Hugging Face.

uso:  python nuvem_hf/empacotar.py      ->  nuvem_hf/dist/space/

Leva só o código (app/ e ocupacao/), o Dockerfile, o requirements.txt e o README do Space.
Planilhas, IFC, catálogos em PDF e a pasta projetos/ ficam de fora.
"""
from __future__ import annotations

import os
import shutil

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AQUI = os.path.dirname(os.path.abspath(__file__))
EXT_FORA = {".pyc", ".ifc", ".glb", ".xlsx", ".xlsm", ".pdf", ".tmp"}


def ignorar(_pasta, nomes):
    return [n for n in nomes if n == "__pycache__" or os.path.splitext(n)[1].lower() in EXT_FORA]


def main():
    destino = os.path.join(AQUI, "dist", "space")
    if os.path.isdir(destino):
        shutil.rmtree(destino)
    os.makedirs(destino)
    for pasta in ("app", "ocupacao"):
        shutil.copytree(os.path.join(RAIZ, pasta), os.path.join(destino, pasta), ignore=ignorar)
    shutil.copy(os.path.join(AQUI, "Dockerfile"), destino)
    shutil.copy(os.path.join(AQUI, "requirements.txt"), destino)
    shutil.copy(os.path.join(AQUI, "README_SPACE.md"), os.path.join(destino, "README.md"))
    n = sum(len(f) for _, _, f in os.walk(destino))
    print(f"{destino}  ({n} arquivos)")


if __name__ == "__main__":
    main()
