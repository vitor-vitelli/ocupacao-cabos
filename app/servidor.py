"""
Servidor local do app de Ocupação de Cabos.
uso:  python app/servidor.py [--porta 8765] [--abrir]
Os projetos ficam em ./projetos/<id>/ (projeto.json, modelos/<arquivo>.ifc|.glb, saidas/).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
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

from ocupacao import catalogo_pdf, ifc_escrita, importar_lista, modelo, relatorio, revit, roteamento  # noqa: E402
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
        p["ifc"] = {k: v for k, v in ifc.items() if k not in ("elementos", "conexoes", "contexto_guids", "modelos")}
        p["ifc"]["modelos"] = [{k: v for k, v in m.items() if k != "contexto_guids"} for m in ifc.get("modelos") or []]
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


def id_modelo(nome: str) -> str:
    """Id do arquivo IFC dentro do projeto (vem do nome; o mesmo nome substitui o arquivo anterior)."""
    s = "".join(ch for ch in unicodedata.normalize("NFKD", os.path.splitext(os.path.basename(nome or ""))[0])
                if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "modelo"


def caminho_modelo(p: str, m: dict, ext: str) -> str:
    rel = m.get("arquivo") if ext == ".ifc" else m.get("glb")
    if not rel:
        rel = os.path.splitext(m.get("arquivo") or f"modelos/{m['id']}.ifc")[0] + ext
    return os.path.join(p, rel)


def _ler_modelo(p, proj, mid, nome, origem, perfil):
    """Lê um arquivo IFC e mescla no projeto, com o 3D alinhado aos outros arquivos."""
    ifc = proj.get("ifc") or {}
    reg = next((m for m in ifc.get("modelos") or [] if m["id"] == mid), None)
    glb = caminho_modelo(p, reg, ".glb") if reg else os.path.join(p, "modelos", f"{mid}.glb")
    outros = [m for m in ifc.get("modelos") or [] if m["id"] != mid]
    offset = ifc.get("offset") if outros else None   # o primeiro arquivo define a origem do 3D
    leit = ler_ifc(origem, perfil=perfil, glb_saida=glb, glb_offset=offset)
    if not outros and proj.get("ifc"):
        proj["ifc"]["offset"] = (leit.get("glb") or {}).get("offset")
    rel_ifc = os.path.relpath(origem, p).replace(os.sep, "/")
    rel_glb = os.path.relpath(glb, p).replace(os.sep, "/") if leit.get("glb") else None
    rel = modelo.aplicar_leitura_ifc(proj, leit, rel_ifc, rel_glb, modelo_id=mid, nome=nome)
    return {"arquivo": nome, **rel}


@app.post("/api/projetos/<pid>/ifc")
def importar_ifc(pid):
    """Importa um ou vários IFC (ex.: um por CW). Sem arquivo, relê todos (troca de perfil).
    'substituir' = id de um arquivo já importado que o arquivo enviado deve substituir."""
    import json
    arqs = [a for a in request.files.getlist("arquivo") if a and a.filename]
    p = pasta(pid)
    os.makedirs(os.path.join(p, "modelos"), exist_ok=True)
    with TRAVA:
        proj = ler(pid)
        perfil = request.form.get("perfil")
        perfil = json.loads(perfil) if perfil else (proj.get("ifc") or {}).get("perfil")
        rels = []
        if arqs:
            subst = (request.form.get("substituir") or "").strip()
            for a in arqs:
                mid = subst if (subst and len(arqs) == 1) else id_modelo(a.filename)
                destino = os.path.join(p, "modelos", f"{mid}.ifc")
                a.save(destino + ".novo")
                os.replace(destino + ".novo", destino)
                reg = next((m for m in (proj.get("ifc") or {}).get("modelos") or [] if m["id"] == mid), None)
                if reg and reg.get("glb") and os.path.normpath(caminho_modelo(p, reg, ".glb")) != \
                        os.path.normpath(os.path.join(p, "modelos", f"{mid}.glb")):
                    reg["glb"] = f"modelos/{mid}.glb"   # arquivo antigo (modelo.glb na raiz) passa para modelos/
                rels.append(_ler_modelo(p, proj, mid, a.filename, destino, perfil))
        else:
            ms = list((proj.get("ifc") or {}).get("modelos") or [])
            if not ms:
                raise ValueError("Envie um arquivo IFC.")
            for m in ms:
                origem = caminho_modelo(p, m, ".ifc")
                if os.path.exists(origem):
                    rels.append(_ler_modelo(p, proj, m["id"], m["nome"], origem, perfil))
        gravar(pid, proj)
    soma = {k: sorted({x for r in rels for x in r[k]}) for k in ("novos", "atualizados", "ausentes")}
    return estado(pid, proj, relatorio_ifc={**soma, "arquivos": rels})


@app.delete("/api/projetos/<pid>/ifc/<mid>")
def remover_ifc(pid, mid):
    p = pasta(pid)
    with TRAVA:
        proj = ler(pid)
        reg = next((m for m in (proj.get("ifc") or {}).get("modelos") or [] if m["id"] == mid), None)
        rel = modelo.remover_modelo_ifc(proj, mid)
        gravar(pid, proj)
    for ext in (".ifc", ".glb"):
        try:
            os.remove(caminho_modelo(p, reg, ext))
        except OSError:
            pass
    return estado(pid, proj, relatorio_remocao={"arquivo": rel["removido"]["nome"], "ausentes": rel["ausentes"]})


@app.get("/api/projetos/<pid>/glb/<mid>")
def glb_modelo(pid, mid):
    p = pasta(pid)
    reg = next((m for m in (ler(pid).get("ifc") or {}).get("modelos") or [] if m["id"] == mid), None)
    caminho = caminho_modelo(p, reg, ".glb") if reg else ""
    if not reg or not os.path.exists(caminho):
        raise FileNotFoundError("Arquivo sem modelo 3D")
    return send_file(caminho, mimetype="model/gltf-binary", max_age=0)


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
    dados = arq.read()
    if request.form.get("previa"):
        # só lê: o app mostra as seções da lista para escolher o que importar
        lido = importar_lista.ler(arq.filename, dados)
        return jsonify({"colunas": lido["colunas"], "secoes": lido["secoes"], "cabos": len(lido["linhas"])})
    secoes = json.loads(request.form["secoes"]) if request.form.get("secoes") else None
    with TRAVA:
        proj = ler(pid)
        rel = importar_lista.importar(proj, arq.filename, dados, secoes)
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
    elif tipo == "docx":
        arq = relatorio.docx(proj, res, os.path.join(saidas, f"{base} - memoria de calculo.docx"))
    elif tipo == "ifc":
        # um IFC atualizado para cada arquivo importado; vários -> um .zip com todos
        ms = [m for m in (proj.get("ifc") or {}).get("modelos") or []
              if os.path.exists(caminho_modelo(p, m, ".ifc"))]
        so = request.args.get("modelo")
        if so:
            ms = [m for m in ms if m["id"] == so]
        if not ms:
            raise ValueError("O projeto não tem IFC importado.")
        grupos = request.args.get("grupos", "1") == "1"
        feitos, infos = [], []
        for m in ms:
            nome = os.path.splitext(os.path.basename(m.get("nome") or m["id"]))[0]
            saida = os.path.join(saidas, f"{nome} - ocupacao.ifc")
            info = ifc_escrita.exportar(proj, res, caminho_modelo(p, m, ".ifc"), saida, grupos_por_cabo=grupos)
            feitos.append(saida)
            infos.append({"arquivo": m.get("nome"), **{k: v for k, v in info.items() if k != "arquivo"}})
        proj["historico"].append({"quando": modelo.agora(), "acao": "exportar_ifc", "detalhe": infos})
        gravar(pid, proj)
        if len(feitos) == 1:
            arq = feitos[0]
        else:
            import zipfile
            arq = os.path.join(saidas, f"{base} - IFCs com ocupacao.zip")
            with zipfile.ZipFile(arq, "w", zipfile.ZIP_DEFLATED) as z:
                for f in feitos:
                    z.write(f, os.path.basename(f))
    elif tipo == "revit":
        # CSV + script Dynamo/pyRevit que grava os parâmetros Ocup_ nos elementos do modelo Revit
        ifcs = [caminho_modelo(p, m, ".ifc") for m in (proj.get("ifc") or {}).get("modelos") or []]
        arq = os.path.join(saidas, f"{base} - ocupacao para Revit.zip")
        info = revit.pacote(proj, res, ifcs, arq, base)
        proj["historico"].append({"quando": modelo.agora(), "acao": "exportar_revit",
                                  "detalhe": {k: v for k, v in info.items() if k != "arquivo"}})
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
