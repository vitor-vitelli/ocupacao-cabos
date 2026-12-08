# Cópia de testes no Azure App Service

Publica **o mesmo app** (`app/` + `ocupacao/`) num App Service Linux, sem o Streamlit no meio.
O app local (`iniciar_app.bat`) continua igual e não usa nada daqui.

## Gerar o pacote

```powershell
python nuvem_azure/empacotar.py
```

Sai `nuvem_azure/dist/ocupacao-azure.zip` (só código; planilhas, IFC, PDFs e `projetos/` ficam de fora).

## Criar o App Service (uma vez, no portal)

1. **Criar um recurso → Aplicativo Web**.
   - Publicar: **Código**. Pilha de runtime: **Python 3.12**. Sistema operacional: **Linux**.
   - Região: Brazil South (mais perto) ou East US (mais barata).
   - Plano: **Básico B1** (1 núcleo, 1,75 GB). O gratuito F1 não aguenta ler IFC.
2. No app criado, **Configurações → Variáveis de ambiente**, adicione:
   - `SCM_DO_BUILD_DURING_DEPLOYMENT` = `true` (o Azure instala o `requirements.txt`)
   - `OCUP_PROJETOS` = `/home/projetos` (os projetos ficam no disco que não se apaga)
3. **Configurações → Configuração → Configurações gerais → Comando de inicialização**:

   ```
   gunicorn --bind=0.0.0.0:8000 --timeout 900 --workers 1 --threads 8 --chdir app servidor:app
   ```

   Um processo só (`--workers 1`): o app guarda os projetos em arquivos e usa uma trava em memória.
4. **Configurações → Autenticação → Adicionar provedor de identidade → Microsoft**, exigindo login.
   Só quem entra com conta do seu diretório abre o app.

## Publicar (e atualizar)

Abra `https://<nome-do-app>.scm.azurewebsites.net/ZipDeployUI` e arraste o `ocupacao-azure.zip` para a página.
A primeira publicação demora alguns minutos (instala ifcopenshell, scipy etc.). Para atualizar, gere o pacote e arraste de novo.

## Limites da cópia

- Todos que entram veem os mesmos projetos.
- O B1 é cobrado por hora enquanto o plano existir, mesmo parado. Para não pagar, **exclua o plano** (não basta parar o app).
