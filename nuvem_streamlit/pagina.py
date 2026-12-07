"""Página do Streamlit: mostra o app (servido em ocupacao/) ocupando a tela."""
import streamlit as st

st.set_page_config(page_title="Ocupação de Cabos (testes)", layout="wide", initial_sidebar_state="collapsed")
st.markdown(
    """<style>
    header[data-testid="stHeader"], footer {display: none;}
    .block-container {padding: .5rem .75rem 0 .75rem; max-width: 100%;}
    </style>""",
    unsafe_allow_html=True,
)
st.caption(
    "Cópia de testes. Os projetos ficam no servidor só até o app reiniciar e são "
    "vistos por todos os convidados: baixe pelo menu **Exportar** o que quiser guardar. "
    "[Abrir em tela cheia](ocupacao/)"
)
st.components.v1.iframe("ocupacao/", height=1100, scrolling=True)
