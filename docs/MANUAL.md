# Manual: app de Ocupação de Cabos

App local, no seu computador, para calcular a ocupação de leitos, eletrocalhas e eletrodutos. Faz as mesmas contas das
planilhas P24082. Ele lê o IFC das bandejas, mostra o modelo em 3D, gera a memória de cálculo e devolve os resultados para o IFC.

## Iniciar

Dê dois cliques em **`iniciar_app.bat`**. O navegador abre em `http://127.0.0.1:8765`.
Deixe a janela preta aberta enquanto usa o app. Os projetos ficam em `projetos/<nome>/`:

- `projeto.json`
- `modelo.ifc`
- `modelo.glb`
- `saidas/`

O visualizador 3D baixa a biblioteca three.js da internet na primeira vez. Sem internet, o resto do app funciona e só o 3D fica indisponível.

## Dois jeitos de trabalhar

**A. Modelo primeiro (recomendado quando já existe IFC)**

1. Importe o IFC (menu **Importar** no topo). Cada TAG de segmento vira um trecho, com largura, comprimento real e conexões.
2. Cadastre os cabos. Você pode importar a lista de cabos (modelo `.xlsx` disponível no app), importar uma planilha antiga `.xlsm` ou digitar na aba **Cabos**.
3. Monte as rotas na janela de rota de cada cabo, de um destes jeitos:
   - colar a lista de trechos;
   - adicionar um por um;
   - usar a **rota automática** (menor caminho no modelo).
4. Confira os resultados nas abas **Painel**, **Trechos** e **Modelo 3D**.
5. Exporte o IFC atualizado e a memória de cálculo.

**B. Rotas primeiro (o modelo ainda não existe)**

1. Crie os trechos na aba **Trechos** (`+ Novo trecho`) ou importe uma planilha antiga.
2. Cadastre os cabos e as rotas usando os nomes dos trechos.
3. Quando o IFC ficar pronto, importe-o. Na aba **Vínculos e pendências**, ligue cada trecho criado à mão ao trecho ou compartimento do modelo.
   As rotas passam a apontar para o trecho do modelo, e o nome antigo vira apelido.

## Abas

| Aba | Para que serve |
|---|---|
| Painel | Faixa de unidades (OK / reprovadas / sem cabos), lista de problemas dos cabos, unidades reprovadas, avisos da leitura do IFC, histórico |
| Trechos | Lista com ocupação e status. A ocupação aparece como o perfil em U da bandeja: o preenchimento é a ocupação calculada e o tracejado é o limite com reserva (100 % − reserva). A cor da régua mostra só a verificação de ocupação; a etiqueta de status ao lado mostra o resultado geral (carga, volume etc.). O detalhe mostra os dados editáveis, as sobreposições de premissa, os compartimentos, as verificações (ocupação, reserva, carga, volume combustível), o corte ilustrativo em escala (cabos arrumados em camadas na largura do leito, maiores embaixo, cada um no ponto mais baixo onde cabe; camadas além das admitidas ficam com contorno vermelho; cores por família) e os cabos do trecho (adicionar/remover) |
| Cabos | Tabela editável (TAG, aplicação, nº cabos, nº condutores, seção, montagem L/T, origem, destino). Clique na rota para editá-la |
| Modelo 3D | Cores por status, ocupação ou aplicação. Clique num elemento para ver o trecho. Destaque um trecho ou a rota de um cabo |
| Vínculos e pendências | Ligar trechos sem IFC ao modelo; cabos com trecho inexistente na rota; formações fora do catálogo; conflitos de segregação |
| Premissas | Reserva, camadas, carga admissível, volume combustível, modo de cálculo e dados do documento |
| Catálogo | Diâmetros, pesos, marca, referência, tensão, materiais e resistência por formação (`APLICAÇÃO-1xNxSEÇÃO`). Ver *Catálogo de cabos* abaixo |
| IFC / Mapeamento | Diagnóstico da leitura e perfil de mapeamento (ver abaixo) |

As edições são gravadas automaticamente cerca de meio segundo depois de cada mudança.

## IFC de qualquer projeto: o perfil de mapeamento

O leitor não depende deste IFC específico.

**Elementos reconhecidos:**

- `IfcCableCarrierSegment` / `IfcCableCarrierFitting` (pelo tipo também: `…Type`, `PredefinedType` CONDUIT → eletroduto)
- `IfcFlowSegment` / `IfcFlowFitting`, proxies (`IfcBuildingElementProxy`) e similares, quando o nome tem termos típicos:
  - leito, bandeja, eletrocalha, perfilado, cable tray, ladder, trunking;
  - eletroduto, conduit.

  Nomes como curva, tê, cruzeta ou elbow indicam conexão.
- suportes (exibidos, mas não calculados)

**Perfil de mapeamento.** O perfil é um JSON editável na aba **IFC / Mapeamento**. Ele diz onde buscar cada informação:

- **campos**: lista de candidatos em ordem para `tag`, `largura`, `altura`, `diametro`, `comprimento`, `sistema`. Formatos aceitos:
  - `Pset.Propriedade`;
  - `*.Propriedade` (qualquer pset);
  - `@Name`, `@TypeName`, `@ObjectType`.
- **agrupamento**: como formar o nome do trecho. O padrão é `{tag}({largura})` para leitos e `{tag}` para eletrodutos.
- **regras_aplicacao**: expressões regulares sobre "TAG + sistema + nome do tipo" que definem a aplicação (MT, BT, CT, INST, C/I…).
  Também definem os compartimentos. Exemplo: `C/I` → compartimento C (CT, 50 %) e I (INST, 50 %).
- **tolerancia_portas_mm / tolerancia_geometria_mm**: distância máxima para considerar dois elementos ligados.
  A primeira vale para elementos com portas; a segunda para pontas estimadas pela geometria.

**TAG não encontrada.** Se nenhuma propriedade de TAG do perfil existir no IFC, o app escolhe sozinho a propriedade que mais parece um identificador de trecho e avisa.
A tabela de candidatos permite trocar com **usar este** e depois **Reler IFC com este perfil**.
Você pode baixar o perfil e reutilizá-lo em outros projetos do mesmo escritório ou template.

**Reimportação.** Reimportar ou reler o IFC preserva o que foi editado nos trechos: aplicação, sobreposições, compartimentos e apelidos. Também preserva as rotas.
Trechos que sumiram do modelo ficam marcados como **ausentes**.

## Catálogo de cabos

O catálogo padrão tem 719 itens:
- **478 das planilhas P24082** (sem marca, aparecem como "Planilha (legado)");
- **241 da Prysmian**, lidos das folhas de dados em PDF.

| Referência Prysmian | Tensão | Aplicação no app | Cabos |
|---|---|---|---|
| G7 Super Easy | 0,6/1 kV | BT | 24 |
| Afumex Green | 0,6/1 kV | BT | 50 |
| Superastic Flex | 450/750 V | BT | 17 |
| Cordplast | 300/500 V | BT | 24 |
| Sintenax CTL Flex | 500 V | CT | 64 |
| Sintenax CTL BFC Flex (blindado) | 500 V | CTBL | 62 |

Cada item traz: código, marca, referência, tensão, isolação, cobertura, Ø do condutor, espessura da isolação,
Ø externo, peso, resistência a 20 °C e fonte (arquivo e página).

**Mesmo código, várias marcas.** Uma formação pode existir em várias referências (ex.: `BT-1x3x2,5` na planilha, no G7 e no Afumex). O cabo usa:
1. a referência escolhida na coluna **Referência** da aba Cabos;
2. sem escolha, o item marcado como **Padrão** na aba Catálogo (um por código);
3. sem padrão, o item da planilha (legado). Assim os resultados antigos não mudam sozinhos.

**Novos catálogos.** Na aba Catálogo, use *Importar catálogo de fabricante (PDF)*. Funciona com as folhas de dados que têm a tabela
"Dados construtivos" (padrão Prysmian). A aplicação (BT, CT, CTBL…) é sugerida pelo nome do produto; confira.
Projetos criados antes recebem os itens novos com *Trazer itens do catálogo padrão*.

Para atualizar o catálogo padrão a partir de uma pasta de PDFs, e gerar a planilha de conferência contra os valores das planilhas:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" ferramentas\importar_catalogos_pdf.py Catalogos
```

## Leitos de Controle / Instrumentação (C/I)

Os leitos C/I são separados por septo em dois compartimentos: **C** (controle, CT) e **I** (instrumentação, INST). Cada compartimento é calculado como um leito próprio.

A largura de cada lado vem da tabela **Divisão dos leitos C/I**, na aba **Premissas**. O padrão é:

| Leito | Controle (C) | Instrumentação (I) |
|---|---|---|
| 200 | 100 | 100 |
| 300 | 200 | 100 |
| 400 | 200 | 200 |
| 500 | 300 | 200 |
| 600 | 400 | 200 |
| 800 | 500 | 300 |
| 900 | 600 | 300 |
| 1000 | 700 | 300 |

Larguras fora da tabela: até 200 mm, meio a meio; acima disso, a instrumentação fica com cerca de 1/3 (múltiplo de 100 mm). A tabela é editável.

Quando a tabela é aplicada:
- **ao importar o IFC:** vale para os trechos novos;
- **no detalhe do trecho:** botão *Dividir C/I pela tabela*;
- **nas Premissas:** botão *Aplicar a todos os leitos C/I*, que sobrescreve as larguras.

## Rotas

- Cada item da rota pode ser o trecho (`LT C/I-301(600)`) ou um compartimento (`LT C/I-301(600)-I`).
  Citando o trecho inteiro, o cabo vai para o compartimento compatível com a sua família (força / controle / instrumentação).
- **Ordenar pela conectividade** põe os trechos na sequência física do modelo e diz se a rota é contínua.
- **Rota automática**: escolha os trechos de início e fim.
  - Com *respeitar segregação*, trechos de outra família são evitados.
  - *Pular lacunas do modelo* deixa a rota atravessar pontas próximas que não estão conectadas no IFC, até a distância indicada. O padrão é 1,5 m. O app avisa quais lacunas foram usadas, para corrigir o modelo.
- Na tabela de cabos, a rota aparece em laranja quando há nomes que não existem no projeto.

## Modo de cálculo

- **Legado**: igual às planilhas emitidas (validado: FORÇA 589/589 valores, CWA-03 40/40, SDAI 270/270).
- **Corrigido**:
  - eletrodutos com os limites da NBR 5410 (53 % / 31 % / 40 %);
  - carga com reserva usando a carga admissível sobreposta do trecho;
  - comprimento do cabo somando também os eletrodutos.

Os problemas encontrados nas planilhas (OBS-1 a OBS-11) estão em `docs/ENGENHARIA_REVERSA.md`.

## Exportar

Menu **Exportar**:

- **IFC atualizado**:
  - Pset `Ocupacao_Cabos` em cada segmento e conexão, com status, ocupação, carga, cabos etc.;
  - um `IfcSystem` por cabo com os elementos da rota.

  Abra no Navisworks, ACC, BIMcollab ou Solibri e filtre por `Ocupacao_Cabos.Status`.
- **Memória de cálculo (PDF)**: premissas, critérios, resumo e memória por trecho com a lista de cabos.
- **Relatório (Excel)**: abas Resumo, Cabos e Detalhe por trecho.
- **Projeto (JSON)**: cópia de segurança.

Os arquivos também ficam em `projetos/<nome>/saidas/`.

## Testes

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" testes\rodar_testes.py
```
