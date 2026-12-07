"""Cópia de testes do app no Streamlit Community Cloud.

Não reescreve nada: o mesmo app (app/servidor.py + app/static) roda dentro do
servidor do Streamlit, no endereço <app>/ocupacao/, e a página pagina.py o mostra.
O app local (iniciar_app.bat) continua igual e não depende desta pasta.

Rodar localmente:  streamlit run nuvem_streamlit/streamlit_app.py
"""
from __future__ import annotations

import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

# Projetos desta cópia ficam numa pasta própria (no Cloud, o disco é apagado
# quando o app reinicia). Localmente, não mistura com a pasta projetos/.
os.environ.setdefault("OCUP_PROJETOS", os.path.join(tempfile.gettempdir(), "ocupacao_streamlit_projetos"))

import streamlit as st  # noqa: E402
from a2wsgi import WSGIMiddleware  # noqa: E402
from starlette.routing import Mount  # noqa: E402

from app.servidor import app as app_flask  # noqa: E402

PREFIXO = "/ocupacao"


class Prefixo:
    """Serve o app Flask sob /ocupacao e torna relativos os endereços /api e /static
    do HTML e do JS (no Cloud o app fica atrás de um caminho próprio)."""

    TROCAS = [(q + b"/" + p, q + p) for q in (b'"', b"'", b"`") for p in (b"api/", b"static/")]

    def __init__(self, wsgi):
        self.wsgi = wsgi

    def __call__(self, environ, start_response):
        script, caminho = environ.get("SCRIPT_NAME", ""), environ.get("PATH_INFO", "")
        completo = caminho if PREFIXO in caminho else script + caminho
        i = completo.find(PREFIXO)
        environ["SCRIPT_NAME"] = completo[: i + len(PREFIXO)] if i >= 0 else script
        environ["PATH_INFO"] = (completo[i + len(PREFIXO):] if i >= 0 else caminho) or "/"
        resp = {}

        def guardar(status, cabecalhos, exc_info=None):
            resp["status"], resp["cab"] = status, cabecalhos
            return lambda dados: None

        corpo = self.wsgi(environ, guardar)
        tipo = next((v for k, v in resp.get("cab", []) if k.lower() == "content-type"), "")
        if "html" not in tipo and "javascript" not in tipo:
            start_response(resp["status"], resp["cab"])
            return corpo
        try:
            dados = b"".join(corpo)
        finally:
            getattr(corpo, "close", lambda: None)()
        for a, b in self.TROCAS:
            dados = dados.replace(a, b)
        cab = [(k, v) for k, v in resp["cab"] if k.lower() not in ("content-length", "etag", "last-modified", "cache-control")]
        cab += [("Content-Length", str(len(dados))), ("Cache-Control", "no-cache")]
        start_response(resp["status"], cab)
        return [dados]


app = st.App(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pagina.py"),
    routes=[Mount(PREFIXO, app=WSGIMiddleware(Prefixo(app_flask), workers=4))],
)
