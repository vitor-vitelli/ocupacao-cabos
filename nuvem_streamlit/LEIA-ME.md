# Cópia de testes no Streamlit Community Cloud

Esta pasta publica **o mesmo app** (`app/` + `ocupacao/`) no Streamlit, sem
reescrevê-lo. O app local (`iniciar_app.bat`) continua igual e não usa nada daqui.

- `streamlit_app.py`: sobe o app Flask dentro do servidor do Streamlit, em `/ocupacao/`.
- `pagina.py`: a página do Streamlit, que mostra o app ocupando a tela.
- `requirements.txt`: dependências usadas pelo Cloud.

## Testar no computador

```powershell
pip install -r nuvem_streamlit/requirements.txt
streamlit run nuvem_streamlit/streamlit_app.py
```

Os projetos desta cópia ficam em `%TEMP%\ocupacao_streamlit_projetos`, separados de `projetos/`.

## Publicar (privado, só convidados)

1. Envie o código para o GitHub (repositório privado; planilhas, IFC e `projetos/` ficam de fora pelo `.gitignore`).
2. Em [share.streamlit.io](https://share.streamlit.io), entre com o GitHub e clique em **Create app**.
3. Repositório `vitor-vitelli/ocupacao-cabos`, branch `main`, arquivo `nuvem_streamlit/streamlit_app.py`.
4. Em **Advanced settings**, escolha Python 3.12. Clique em **Deploy**.
5. No app publicado: **Share** → deixe como privado e convide os e-mails dos testadores.

## Limites da cópia

- O disco do Cloud é apagado quando o app reinicia ou dorme: os projetos somem. Baixe pelo menu **Exportar** o que quiser guardar.
- Todos os convidados veem os mesmos projetos.
- O projeto exemplo não vai junto (dados do cliente não sobem para o GitHub): importe IFC e planilhas pela própria tela.
