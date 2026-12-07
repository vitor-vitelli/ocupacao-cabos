"""
Servidor local do app de Ocupação de Cabos.
uso:  python app/servidor.py [--porta 8765] [--abrir]
Os projetos ficam em ./projetos/<id>/ (projeto.json, modelo.ifc, modelo.glb, saidas/).
"""
from __future__ import annotations

import argparse
import copy
import io
import os
import re
import sys
import tempfile
import threading
import traceback
import unicodedata
import webbrowser

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from flask import Flask, jsonify, request, send_file  # noqa: E402

from ocupacao import catalogo_pdf, ifc_escrita, importar_lista, modelo, relatorio, roteamento  # noqa: E402
from ocupacao.ifc_leitura import PERFIL_PADRAO, ler_ifc, mesclar_perfil  # noqa: E402
from ocupacao.importar_xlsm import importar_para_projeto  # noqa: E402

PASTA = os.environ.get("OCUP_PROJETOS", os.path.join(RAIZ, "projetos"))
os.makedirs(PASTA, exist_ok=True)
app = Flask(__name__, static_folder=os.path.join(os.path.dirname(__file__), "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # IFC grandes
TRAVA = threading.RLock()
EDITAVEIS = ("nome", "info", "premissas", "catalogo", "trechos", "cabos")


# --------------------------------------------------------------------------
def slug(nome: str) -> str:
    s = "".join(ch for ch in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "projeto"
    base, i = s, 2
    while os.path.exists(os.path.join(PASTA, s)):
        s = f"{base}-{i}"
        i += 1
    return s


def pasta(pid: str) -> str:
    if not re.fullmatch(r"[a-z0-9-]+", pid or ""):
        raise ValueError("id de projeto inválido")
    p = os.path.join(PASTA, pid)
    if not os.path.isdir(p):
        raise FileNotFoundError(f"Projeto '{pid}' não encontrado")
    return p


def ler(pid):
    return modelo.carregar(os.path.join(pasta(pid), "projeto.json"))


def gravar(pid, proj):
    modelo.salvar(proj, os.path.join(pasta(pid), "projeto.json"))


def ifc_leve(proj):
    """O projeto sem a lista pesada de elementos/portas (o navegador só precisa do essencial)."""
    p = copy.copy(proj)
    ifc = proj.get("ifc")
    if ifc:
        p["ifc"] = {k: v for k, v in ifc.items() if k not in ("elementos", "conexoes", "contexto_guids")}
        p["ifc"]["elementos"] = {e["guid"]: [e["categoria"], e["tipo"], e.get("nome", ""), e.get("tag", ""),
                                             e.get("trecho")] for e in ifc.get("elementos") or []}
        p["ifc"]["n_conexoes"] = len(ifc.get("conexoes") or [])
    return p


def estado(pid, proj, **extra):
    return jsonify({"id": pid, "projeto": ifc_leve(proj), "resultados": modelo.calcular(proj), **extra})


@app.errorhandler(Exception)
def erro(e):
    traceback.print_exc()
    cod = 404 if isinstance(e, FileNotFoundError) else 400 if isinstance(e, (ValueError, KeyError)) else 500
    return jsonify({"erro": str(e)}), cod


# --------------------------------------------------------------------------
@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/projetos")
def listar():
    out = []
    for pid in sorted(os.listdir(PASTA)):
        arq = os.path.join(PASTA, pid, "projeto.json")
        if os.path.isfile(arq):
            try:
                p = modelo.carregar(arq)
                out.append({"id": pid, "nome": p["nome"], "atualizado_em": p.get("atualizado_em"),
                            "n_trechos": len(p["trechos"]), "n_cabos": len(p["cabos"]), "ifc": bool(p.get("ifc"))})
            except Exception as e:  # noqa: BLE001
                out.append({"id": pid, "nome": f"{pid} (erro: {e})"})
    return jsonify(sorted(out, key=lambda x: x.get("atualizado_em") or "", reverse=True))


@app.post("/api/projetos")
def criar():
    nome = (request.get_json(force=True).get("nome") or "").strip() or "Novo projeto"
    with TRAVA:
        pid = slug(nome)
        os.makedirs(os.path.join(PASTA, pid, "saidas"))
        proj = modelo.novo_projeto(nome)
        gravar(pid, proj)
    return estado(pid, proj)


@app.get("/api/projetos/<pid>")
def obter(pid):
    return estado(pid, ler(pid))


@app.put("/api/projetos/<pid>")
def atualizar(pid):
    dados = request.get_json(force=True)
    with TRAVA:
        proj = ler(pid)
        for k in EDITAVEIS:
            if k in dados:
                proj[k] = dados[k]
        gravar(pid, proj)
    return estado(pid, proj)


@app.post("/api/projetos/<pid>/calcular")
def simular(pid):
    """Calcula sem gravar (pré-visualização)."""
    dados = request.get_json(force=True)
    proj = ler(pid)
    for k in EDITAVEIS:
        if k in dados:
            proj[k] = dados[k]
    return jsonify({"resultados": modelo.calcular(proj)})


@app.post("/api/projetos/<pid>/ifc")
def importar_ifc(pid):
    arq = request.files.get("arquivo")
    p = pasta(pid)
    destino = os.path.join(p, "modelo.ifc")
    if arq:
        arq.save(destino + ".novo")
        os.replace(destino + ".novo", destino)
    elif not os.path.exists(destino):
        raise ValueError("Envie um arquivo IFC.")
    with TRAVA:
        proj = ler(pid)
        perfil = request.form.get("perfil")
        import json
        perfil = json.loads(perfil) if perfil else (proj.get("ifc") or {}).get("perfil")
        leit = ler_ifc(destino, perfil=perfil, glb_saida=os.path.join(p, "modelo.glb"))
        rel = modelo.aplicar_leitura_ifc(proj, leit, "modelo.ifc", "modelo.glb" if leit.get("glb") else None)
        if arq:
            proj["ifc"]["nome_original"] = arq.filename
        gravar(pid, proj)
    return estado(pid, proj, relatorio_ifc=rel)


@app.get("/api/projetos/<pid>/modelo.glb")
def glb(pid):
    caminho = os.path.join(pasta(pid), "modelo.glb")
    if not os.path.exists(caminho):
        raise FileNotFoundError("Projeto sem modelo 3D")
    return send_file(caminho, mimetype="model/gltf-binary", max_age=0)


@app.post("/api/projetos/<pid>/planilha")
def importar_planilha(pid):
    arq = request.files["arquivo"]
    tmpd = tempfile.mkdtemp(prefix="ocup_")
    caminho = os.path.join(tmpd, os.path.basename(arq.filename))
    arq.save(caminho)
    with TRAVA:
        proj = ler(pid)
        rel = importar_para_projeto(proj, caminho)
        gravar(pid, proj)
    return estado(pid, proj, relatorio_planilha=rel)


@app.post("/api/projetos/<pid>/lista_cabos")
def importar_cabos(pid):
    arq = request.files["arquivo"]
    with TRAVA:
        proj = ler(pid)
        rel = importar_lista.importar(proj, arq.filename, arq.read())
        gravar(pid, proj)
    return estado(pid, proj, relatorio_lista=rel)


@app.post("/api/projetos/<pid>/catalogo_pdf")
def importar_catalogo_pdf(pid):
    """Folhas de dados de fabricante (PDF) -> itens do catálogo do projeto (com marca e referência)."""
    arqs = request.files.getlist("arquivo")
    if not arqs:
        raise ValueError("Envie ao menos um PDF.")
    aplic = (request.form.get("aplicacao") or "").strip().upper() or None
    marca = (request.form.get("marca") or "").strip() or None
    tmpd = tempfile.mkdtemp(prefix="ocup_cat_")
    rel = []
    with TRAVA:
        proj = ler(pid)
        for a in arqs:
            caminho = os.path.join(tmpd, os.path.basename(a.filename) or "catalogo.pdf")
            a.save(caminho)
            r = catalogo_pdf.ler_pdf(caminho, marca=marca, aplicacao=aplic)
            m = catalogo_pdf.mesclar(proj["catalogo"], r["itens"])
            rel.append({"arquivo": a.filename, "marca": r["marca"], "referencia": r["referencia"], "tensao": r["tensao"],
                        "aplicacao": r["aplicacao"], "itens": len(r["itens"]), **m, "avisos": r["avisos"]})
        proj["historico"].append({"quando": modelo.agora(), "acao": "importar_catalogo_pdf",
                                  "detalhe": [{k: x[k] for k in ("arquivo", "itens", "novos")} for x in rel]})
        gravar(pid, proj)
    return estado(pid, proj, relatorio_catalogo=rel)


@app.post("/api/projetos/<pid>/catalogo_padrao")
def trazer_catalogo_padrao(pid):
    """Acrescenta ao projeto os itens de fabricante do catálogo padrão que ele ainda não tem."""
    with TRAVA:
        proj = ler(pid)
        rel = catalogo_pdf.mesclar(proj["catalogo"], [i for i in modelo.catalogo_padrao() if i.get("marca")])
        gravar(pid, proj)
    return estado(pid, proj, relatorio_catalogo=rel)


@app.get("/api/modelo_lista_cabos.xlsx")
def modelo_lista():
    return send_file(io.BytesIO(importar_lista.modelo_planilha()), as_attachment=True,
                     download_name="modelo_lista_cabos.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.post("/api/projetos/<pid>/rota_auto")
def rota_auto(pid):
    d = request.get_json(force=True)
    proj = ler(pid)
    if "trechos" in d:
        proj["trechos"] = d["trechos"]
    r = roteamento.rota_automatica(proj, d["origem"], d["destino"], d.get("aplicacao", ""), d.get("segregar", True),
                                   ponte_max=float(d.get("ponte_max") or 0))
    if r.get("ok"):
        r["rota_compartimentos"] = [roteamento.compartimento_para(proj, t, d.get("aplicacao", "")) for t in r["rota"]]
    return jsonify(r)


@app.post("/api/projetos/<pid>/ordenar_rota")
def ordenar(pid):
    d = request.get_json(force=True)
    proj = ler(pid)
    if "trechos" in d:
        proj["trechos"] = d["trechos"]
    G = roteamento.grafo(proj, float(d.get("ponte_max") or 0))
    return jsonify(roteamento.ordenar_rota(proj, d["rota"], G))


@app.get("/api/projetos/<pid>/vinculos")
def vinculos(pid):
    return jsonify(modelo.sugerir_vinculos(ler(pid)))


@app.post("/api/projetos/<pid>/vincular")
def vincular(pid):
    d = request.get_json(force=True)
    with TRAVA:
        proj = ler(pid)
        rel = modelo.vincular_trecho(proj, d["origem"], d["destino"])
        gravar(pid, proj)
    return estado(pid, proj, relatorio_vinculo=rel)


@app.post("/api/projetos/<pid>/renomear")
def renomear(pid):
    d = request.get_json(force=True)
    with TRAVA:
        proj = ler(pid)
        modelo.renomear_trecho(proj, d["antigo"], d["novo"].strip())
        gravar(pid, proj)
    return estado(pid, proj)


@app.post("/api/projetos/<pid>/dividir_ci")
def dividir_ci(pid):
    """Aplica a tabela de divisão C/I aos trechos indicados (ou a todos os leitos C/I)."""
    d = request.get_json(force=True) or {}
    with TRAVA:
        proj = ler(pid)
        if "premissas" in d:
            proj["premissas"] = d["premissas"]
        alvo = set(d.get("trechos") or [t["id"] for t in proj["trechos"]])
        alterados = [t["id"] for t in proj["trechos"] if t["id"] in alvo and modelo.aplicar_divisao_ci(proj, t)]
        gravar(pid, proj)
    return estado(pid, proj, relatorio_divisao={"alterados": alterados})


@app.get("/api/perfil_padrao")
def perfil_padrao():
    return jsonify(PERFIL_PADRAO)


@app.get("/api/projetos/<pid>/exportar/<tipo>")
def exportar(pid, tipo):
    p = pasta(pid)
    proj = ler(pid)
    res = modelo.calcular(proj)
    saidas = os.path.join(p, "saidas")
    os.makedirs(saidas, exist_ok=True)
    base = re.sub(r"[^\w\- ]", "_", proj["nome"]).strip() or pid
    if tipo == "excel":
        arq = relatorio.excel(proj, res, os.path.join(saidas, f"{base} - ocupacao.xlsx"))
    elif tipo == "pdf":
        arq = relatorio.pdf(proj, res, os.path.join(saidas, f"{base} - memoria de calculo.pdf"))
    elif tipo == "ifc":
        origem = os.path.join(p, "modelo.ifc")
        if not os.path.exists(origem):
            raise ValueError("O projeto não tem IFC importado.")
        nome = os.path.splitext((proj.get("ifc") or {}).get("nome_original") or "modelo.ifc")[0]
        arq = os.path.join(saidas, f"{nome} - ocupacao.ifc")
        info = ifc_escrita.exportar(proj, res, origem, arq, grupos_por_cabo=request.args.get("grupos", "1") == "1")
        proj["historico"].append({"quando": modelo.agora(), "acao": "exportar_ifc", "detalhe": info})
        gravar(pid, proj)
    elif tipo == "json":
        arq = os.path.join(p, "projeto.json")
    else:
        raise ValueError("tipo de exportação inválido")
    return send_file(arq, as_attachment=True, download_name=os.path.basename(arq), max_age=0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=int(os.environ.get("PORT", 8765)))
    ap.add_argument("--abrir", action="store_true", help="abre o navegador")
    a = ap.parse_args()
    if a.abrir:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{a.porta}")).start()
    print(f"Ocupação de Cabos rodando em http://127.0.0.1:{a.porta}  (projetos em {PASTA})")
    app.run(host="127.0.0.1", port=a.porta, debug=False, threaded=True)
