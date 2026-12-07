# Engenharia reversa — Planilhas de Ocupação de Cabos (P24082)

Arquivos analisados (todos do **mesmo template**, fórmulas idênticas):

| Arquivo | Cabos | Trechos leito | Eletrodutos | Status leitos |
|---|---|---|---|---|
| OCUPAÇÃO FORÇA | 66 | 29 | 94 | 26 OK / 3 PEND |
| OCUPAÇÃO C&I – CWA-02 e CWA-05 | 268 | 18 | 0 | 15 OK / 3 PEND |
| OCUPAÇÃO C&I – CWA-03 | 47 | 2 | 94 | 2 OK |
| OCUPAÇÃO SDAI | 28 | 0 | 30 | – |

**Validação:** o motor Python (`ocupacao/motor.py`) recalculou **6.214 valores** das 4 planilhas e bateu em **6.196**.
As 18 diferenças são todas erros da própria planilha (ver §6, OBS-7). Para rodar de novo: `python validar_planilhas.py`.

---

## 1. Estrutura do template

| Aba | Função |
|---|---|
| `Instruções` | Passo a passo de uso |
| `MemoriaLeitos` | **Motor de leitos**: cadastro de trechos (colunas D..CV = 97 trechos), cadastro de cabos (CX..DJ, linhas 12..326 = 315 cabos), matriz de "X" cabo×trecho, resultados (linhas 332..362) e catálogo `Tabela1` (D1000:M1470) |
| `MemoriaEletrodutos` | **Motor de eletrodutos**: mesma ideia; os cabos são espelho de MemoriaLeitos (linha +1) |
| `CAPA`, `P01..P10` | Capa, objetivo, normas (NR-10, NBR 5410, NBR 14039, N-1997, N-2039), critérios, tabelas do catálogo |
| `L01..L97` | Folha da memória de cálculo de cada trecho de **leito** (busca por índice via `HLOOKUP`) |
| `D01..D97` | Folha da memória de cálculo de cada **eletroduto** |
| VBA `Emitir` | Oculta as folhas não usadas e exporta PDF + Excel (`ExportAsFixedFormat`). As demais macros são só checkboxes por folha |

Limites físicos do template: **97 trechos de leito, 97 eletrodutos e 315 cabos por arquivo**. Por isso o projeto foi quebrado em 4 arquivos.

## 2. Premissas gerais

| Célula | Significado | Valor atual |
|---|---|---|
| `MemoriaLeitos!D2` | Percentual de reserva mínimo do leito | 20 % |
| `MemoriaLeitos!F2` | Nº de camadas permitido | 1 |
| `MemoriaLeitos!H2` | Carga admissível [kg/m por 100 mm de largura] | 10 |
| `MemoriaLeitos!J2` | Volume máx. de material combustível [dm³/m] | 3 |
| `MemoriaEletrodutos!D2` | Reserva mínima do eletroduto | 40 % (SDAI: 49 %) |

Cada trecho pode **sobrescrever** a premissa: linhas 329 (reserva), 330 (camadas), 344 (kg/m/100 mm), 356 (volume).

## 3. Cálculos por cabo (MemoriaLeitos, linha de cada cabo)

Entradas: `CX` tag · `CY` aplicação (MT8,7/15, MTAL…, BT, CT, CTBL, INST(P), INST(T)) · `CZ` seção · `DA` nº de cabos do circuito (n) · `DB` nº de condutores / pares / ternas · `DE` montagem T/L · `DJ` rota.

| Col. | Grandeza | Fórmula |
|---|---|---|
| DC, DD, DG | Ø condutor, Ø externo, peso kg/km | `VLOOKUP(CY & "-1x" & DB & "x" & CZ, Tabela1, 5 / 8 / 9)` → chave ex. `BT-1x4x2,5` |
| DF | Largura ocupada [mm] | Linear: `n·Ø` · Trifólio: `(n − n/3)·Ø` (se n=1: `Ø`) · **×2 se aplicação começa com "MT"** (espaçamento de 1 Ø) |
| DH | kg/m do circuito | `n · peso / 1000` |
| DI | Vol. combustível [dm³/m] | `n · (π·(Ø/2)² − π·(Øc/2)²·k) · 1000 / 10⁶`, k = DB (força/controle), 2·DB (INST(P)), 3·DB (INST(T)); π = 3,1416 |
| D..CV | Passa no trecho? | `IF(IFERROR(SEARCH(nome_trecho, rota),), "X", "")` |
| B | Comprimento do circuito | soma dos comprimentos dos trechos com "X" |
| C | Comprimento de cabos | `B · n` |

## 4. Cálculos por trecho de leito (linhas 332..362)

**Ocupação**
- 332 `ocup = Σ DF dos cabos com X` **+ 40 mm se o trecho é MT**
- 333 camadas necessárias = `ROUNDUP(ocup / largura)`
- 334 `ocup% = ocup / (largura · camadas)` → 335 OK se ≤ 100 %
- 337 `reserva = largura·camadas − ocup`; 338 `reserva%` → 339 OK se ≥ reserva mínima
- 341 **Status ocupação** = 335 e 339 OK

**Carga**
- 346 `carga = Σ DH + peso próprio do leito`
- 347 `carga% = carga / (kgadm · largura/100)` → 348 OK se ≤ 100 %
- 349 reserva permitida = capacidade − carga
- 350 "reserva p/ 100 % do espaço livre" = `reserva_mm · H2 / 100`; 351 = 350 / capacidade
- 352 OK se `351 + 347 ≤ 100 %` (o espaço livre, se fosse preenchido, ainda caberia na carga) → 354 **Status carga**

**Volume combustível**
- 358 `vol = Σ DI`; 359 `vol% = vol / J2`
- 360 OK se `vol% ≤ 100 %` **ou** se o trecho é de 1 camada (o limite só vale para múltiplas camadas) → 362 **Status volume**

## 5. Cálculos por eletroduto (MemoriaEletrodutos, linhas 332..349)

- Por cabo: `área = n · π·(Ø/2)²`
- 332 `ocup = Σ áreas`; 333 `ocup% = ocup / (π·(D/2)²)` com D = "DIÂMETRO [mm]" da linha 9 → 334 OK se ≤ 100 %
- 336/337 reserva [mm²]/[%] → 338 OK se ≥ reserva mínima (40 % ⇒ ocupação máx. efetiva de 60 %)
- 340 **Status** = 334 e 338 OK · 345 carga e 349 volume são só informativos

## 6. Problemas encontrados nas planilhas

| # | Problema | Impacto |
|---|---|---|
| OBS-1 | A ligação cabo↔trecho usa `SEARCH` (substring). `EA-001` também casa com `EA-0012`; um trecho chamado `LT C/I-2-024(600)` casaria com `…(600) - C` e `…(600) - I` | Cabo contado em trecho errado sem aviso |
| OBS-2 | A "carga" do trecho já inclui o peso próprio do leito, mas na folha `Lxx` a célula `I8` (CARGA TOTAL) soma o peso próprio **de novo** e `AG8` é rotulada "CARGA CABOS" | Relatório mostra carga total inflada em 10 kg/m |
| OBS-3 | Linha 350 usa sempre `H2` geral, ignorando o override do trecho (linha 344) | Status de reserva de carga inconsistente quando há override |
| OBS-4 | Volume combustível é dispensado em trechos de 1 camada | Critério de projeto — confirmar se é intencional |
| OBS-5 | Eletroduto usa o diâmetro nominal (ex. 40 mm p/ 1.1/2") como se fosse diâmetro interno; NBR 5410 pede 53 % / 31 % / 40 % conforme nº de cabos | Ocupação subestimada |
| OBS-6 | Comprimento do circuito (B) só soma trechos de leito; eletrodutos ficam de fora; comprimento de trecho é digitado (13 m em todos os trechos de força) | Comprimentos de cabo não refletem o modelo |
| OBS-7 | **Fórmulas deslocadas / #REF! no template**: em MemoriaLeitos as linhas 94-95, 147-148, 216-218 apontam para a linha de baixo ou têm `#REF!`; em MemoriaEletrodutos há `#REF!` nas linhas 96, 149, 219, 243. Afeta C&I CWA-02/05 hoje (ex.: cabo `I03151CJ061` 6 pares calculado como se fosse 1 par → trecho `LT C/I-2-022(600)-I` com 351,9 mm em vez de 360,5 mm). CWA-03 e SDAI têm o mesmo defeito latente | **Resultados errados** em quem cair nessas linhas |
| OBS-8 | Folha `Lxx!Y8` (camadas) testa a linha 330 mas devolve o índice 226 (linha de cabo) quando há override | Valor errado na folha quando há override de camadas |
| OBS-9 | Trecho `LTF-5-004(400)` cadastrado 4× na planilha de FORÇA | Folhas duplicadas na memória |
| OBS-10 | Catálogo difere entre os arquivos (cabos CT editados à mão; código `MT12,20` duplicando `MT12/20`) | Mesmo cabo com diâmetro/peso diferente conforme o arquivo |
| OBS-11 | Limite de 315 cabos / 97 trechos por arquivo; ocupação por disciplina fica em arquivos separados, mesmo quando o leito é físico e compartilhado (ex. `LT C/I … - C` e `- I`) | Sem visão consolidada do leito físico |

O motor Python reproduz o comportamento **legado** (para bater com as planilhas emitidas). No app novo cada OBS vira uma opção "modo corrigido".

---

## 7. Arquitetura proposta para o app

### Fluxo recomendado: IFC primeiro, bidirecional

```
 Revit ──IFC──►  [1] Importar IFC ──► trechos reais (GUID, tag, largura, comprimento, conectividade)
                        │
 Planilhas atuais ──►  [2] Cabos (importador .xlsm pronto / CSV / cadastro no app)
                        │
                 [3] Rotas: colar lista como hoje · clicar no 3D · rota automática (caminho mínimo no grafo)
                        │
                 [4] Motor de cálculo (validado) → 3D colorido por ocupação + corte transversal do leito
                        │
          ┌─────────────┴──────────────┐
   [5] Relatório (PDF + Excel,       [6] IFC atualizado: Pset_OcupacaoCabos em cada leito/eletroduto
       mesmo formato da memória)          + 1 grupo (IfcSystem/Circuit) por cabo com os trechos da rota
```

**Por que IFC primeiro:** o modelo já tem os leitos. Importá-lo dá o comprimento real de cada trecho (OBS-6), a conectividade para a rota automática e o GUID para devolver os resultados ao modelo, sem redigitar nada.
O caminho contrário (criar trechos no app e modelar depois) continua possível. Um trecho pode existir só no app e ser **vinculado ao IFC pelo nome** quando o modelo chegar.

### Peças (implementado)

| Camada | Tecnologia | Arquivo |
|---|---|---|
| Motor de cálculo (validado contra as 4 planilhas) | Python | `ocupacao/motor.py` |
| Importador das planilhas legadas | openpyxl | `ocupacao/importar_xlsm.py` |
| Importador de lista de cabos (CSV/XLSX) | openpyxl | `ocupacao/importar_lista.py` |
| Leitura **genérica** de IFC de bandejas (perfil de mapeamento) | ifcopenshell 0.9 | `ocupacao/ifc_leitura.py`, `ifc_geometria.py` |
| Modelo do projeto (trechos, compartimentos, cabos, vínculos) | JSON | `ocupacao/modelo.py` |
| Rotas (ordenar, rota automática, lacunas do modelo) | networkx + scipy | `ocupacao/roteamento.py` |
| Escrita no IFC (Pset + grupos por cabo) | ifcopenshell | `ocupacao/ifc_escrita.py` |
| Relatórios Excel + PDF | openpyxl + PyMuPDF | `ocupacao/relatorio.py` |
| Servidor local | Flask | `app/servidor.py` |
| Interface + visualizador 3D | JS puro + three.js (CDN) | `app/static/` |
| Testes | — | `testes/rodar_testes.py` |

Uso do app: ver `docs/MANUAL.md`.

### O que vai para o IFC

Pset `Ocupacao_Cabos` em cada segmento do trecho: `Trecho`, `Tipo`, `Aplicacao`, `Comprimento_m`, `Status`, `QtdCabos`, `Cabos`,
`Largura_mm`, `Ocupacao_mm`, `Ocupacao_pct`, `Reserva_pct`, `CamadasNecessarias`, `Carga_kg_m`, `Carga_pct`, `VolComb_dm3_m`,
`Status_Ocupacao`, `Status_Carga`, `Status_VolComb`, `Compartimentos` (quando houver), `DataCalculo`, `ModoCalculo`.
Eletrodutos: `Diametro_mm`, `Diametro_pol`, `Ocupacao_mm2`, `Ocupacao_pct`, `Reserva_pct`, `Status_Ocupacao`.
Conexões (curvas, tês) herdam o pior status dos trechos vizinhos. Cada cabo vira um `IfcSystem` (ObjectType `OCUPACAO_CABO`)
com os elementos da sua rota. Reexportar substitui o que foi gravado antes (não duplica).
Isso permite filtrar e colorir por status no Navisworks / ACC / BIM Collab e ver a rota de cada cabo.