# Ocupação de Cabos

App local para calcular a ocupação de leitos, eletrocalhas e eletrodutos a partir do IFC das bandejas.

- **Cálculo:** mesmas fórmulas das planilhas de ocupação (modo *legado*), com opção *corrigido* (NBR 5410).
- **IFC:** leitura genérica de qualquer IFC de bandejas, com perfil de mapeamento editável e visualizador 3D.
- **Rotas:** manuais ou automáticas pelo modelo.
- **Leitos C/I:** divisão em compartimentos de controle e instrumentação por tabela de larguras.
- **Saídas:** memória de cálculo em PDF e Excel, e IFC atualizado com Pset `Ocupacao_Cabos` e um grupo por cabo.

## Como usar

1. Instale o Python 3.12 e as dependências:
   ```powershell
   py -m pip install -r requirements.txt
   ```
2. Dê dois cliques em `iniciar_app.bat`. O navegador abre em `http://127.0.0.1:8765`.

Manual completo: [docs/MANUAL.md](docs/MANUAL.md). Engenharia reversa das planilhas: [docs/ENGENHARIA_REVERSA.md](docs/ENGENHARIA_REVERSA.md).

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `ocupacao/` | Motor de cálculo, leitura/escrita IFC, rotas, relatórios, importadores |
| `app/` | Servidor local (Flask) e interface web |
| `testes/` | Testes (`python testes/rodar_testes.py`). Usam as planilhas e o IFC de exemplo, que não vão para o repositório |
| `docs/` | Manual e engenharia reversa |

Planilhas `.xlsm`, arquivos IFC e a pasta `projetos/` não são versionados (dados de cliente).
