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
   Se o projeto vem em vários arquivos (um IFC por CW, por exemplo), selecione todos de uma vez; veja *Vários arquivos IFC* abaixo.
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

Ao importar uma planilha antiga num projeto que já tem os trechos (vindos do IFC), os ajustes da planilha por trecho (nº de camadas, reserva, carga, volume) passam para o trecho ou compartimento do modelo, sem apagar o que já foi definido no projeto.
   As rotas passam a apontar para o trecho do modelo, e o nome antigo vira apelido.

## Abas

| Aba | Para que serve |
|---|---|
| Painel | Faixa de unidades (OK / reprovadas / sem cabos), lista de problemas dos cabos, unidades reprovadas, avisos da leitura do IFC, histórico |
| Trechos | Lista com ocupação e status. A ocupação aparece como o perfil em U da bandeja: o preenchimento é a ocupação calculada e o tracejado é o limite com reserva (100 % − reserva). A cor da régua mostra só a verificação de ocupação; a etiqueta de status ao lado mostra o resultado geral (carga, volume etc.). O detalhe mostra os dados editáveis, as sobreposições de premissa, os compartimentos, as verificações (ocupação, reserva, carga, volume combustível), o corte ilustrativo em escala (cabos arrumados em camadas na largura do leito, maiores embaixo, cada um no ponto mais baixo onde cabe; camadas além das admitidas ficam com contorno vermelho; cores por família) e os cabos do trecho (adicionar/remover) |
| Cabos | Tabela editável (TAG, aplicação, nº cabos, nº condutores, seção, montagem, origem, destino). Clique na rota para editá-la. **+ Novo cabo** abre o cadastro guiado: escolha o tipo (força, controle, instrumentação), a tensão, o nº de condutores e a seção — cada escolha filtra o catálogo — ou digite o Ø externo para achar os cabos de diâmetro parecido; depois clique no cabo da lista. Se o cabo não existir, **+ Outro tipo** cria um tipo novo (ex.: fibra óptica, com a sua segregação) e **+ outra** / **+ Cabo que não está no catálogo** cadastra no catálogo do projeto um cabo com outra tensão, formação ou seção (Ø externo e peso são obrigatórios). Os tipos criados ficam listados em **Premissas**. Montagem: *lado a lado* (cada cabo ocupa 1 diâmetro na largura) ou *trifólio* (3 cabos de 1 condutor em triângulo, 2 diâmetros a cada 3) |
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
- suportes e acessórios (`IfcDiscreteAccessory`, `IfcMember`: perfis, mãos-francesas, saídas, braçadeiras), exibidos mas não calculados

**Perfil de mapeamento.** O perfil é um JSON editável na aba **IFC / Mapeamento**. Ele diz onde buscar cada informação:

- **campos**: lista de candidatos em ordem para `tag`, `largura`, `altura`, `diametro`, `comprimento`, `sistema`. Formatos aceitos:
  - `Pset.Propriedade`;
  - `*.Propriedade` (qualquer pset);
  - `@Name`, `@TypeName`, `@ObjectType`.
- **agrupamento**: como formar o nome do trecho. O padrão é `{tag}({largura})` para leitos e `{tag}` para eletrodutos.
- **largura_na_tag**: quando a TAG já traz a largura e ela bate com a modelada, o nome é a própria TAG, sem repetir a largura.
  `LTF-3-001(200)` fica `LTF-3-001(200)`. Em leito C/I, `LT C/I-3-005(100/100)` vira `LT C/I-3-005(200)`, com C = 100 e I = 100 (a TAG manda na divisão).
  Se a largura modelada não bate com a da TAG, vale o agrupamento normal e o nome mostra as duas (ex.: `LT C/I-3-003(100/100)(100)`), para conferir o modelo.
- **regras_aplicacao**: expressões regulares sobre "TAG + sistema + nome do tipo" que definem a aplicação (MT, BT, CT, INST, C/I…).
  Também definem os compartimentos. Exemplo: `C/I` → compartimento C (CT, 50 %) e I (INST, 50 %).
- **tolerancia_portas_mm / tolerancia_geometria_mm**: distância máxima para considerar dois elementos ligados.
  A primeira vale para elementos com portas; a segunda para pontas estimadas pela geometria.

**TAG não encontrada.** Se nenhuma propriedade de TAG do perfil existir no IFC, o app escolhe sozinho a propriedade que mais parece um identificador de trecho e avisa.
A tabela de candidatos permite trocar com **usar este** e depois **Reler IFC com este perfil**.
Você pode baixar o perfil e reutilizá-lo em outros projetos do mesmo escritório ou template.

**Reimportação.** Reimportar ou reler o IFC preserva o que foi editado nos trechos: aplicação, sobreposições, compartimentos e apelidos. Também preserva as rotas.
Trechos que sumiram do modelo ficam marcados como **ausentes**.

**Vários arquivos IFC.** Um projeto pode ter vários IFCs, por exemplo um por CW. Selecione vários arquivos de uma vez no **Importar**, ou adicione depois na aba **IFC / Mapeamento**.
- Cada arquivo aparece na lista da aba IFC, com **Substituir…** (versão nova do mesmo arquivo) e **Remover**. Importar de novo um arquivo com o mesmo nome também substitui o anterior.
- Um trecho com a mesma TAG em arquivos diferentes vira um trecho só: comprimento e segmentos são somados.
- Bandejas que se encontram na divisa entre arquivos são ligadas automaticamente (portas a até `tolerancia_portas_mm`), para a rota automática atravessar de um arquivo para outro. A coluna *Ligações na divisa* mostra quantas foram achadas.
- O 3D mostra todos os arquivos juntos, na mesma posição.
- Remover um arquivo marca como ausentes os trechos que só existiam nele; cabos e rotas ficam.
- Um elemento com o mesmo GUID em dois arquivos fica só no primeiro, com aviso.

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
2. a **tensão de isolamento**: a da coluna **Tensão** do cabo ou, para cabos de BT sem tensão própria, a de **Premissas → Tensão dos cabos de BT**. Só entram itens de fabricante dessa tensão; se não houver, o cabo fica com erro dizendo quais tensões existem;
3. o item marcado como **Padrão** na aba Catálogo (um por código);
4. o 1º item **de fabricante** na ordem do catálogo;
5. se nenhum fabricante tem a formação (ex.: instrumentação), o item da planilha (legado).

A tensão nunca é suposta. Quando o catálogo tem a mesma formação em mais de uma tensão (ex.: BT em 0,6/1 kV e 300/500 V) e nada decide (nem tensão, nem referência, nem item padrão), o cálculo usa o 1º item, a coluna Tensão mostra **a definir** e o Painel conta os *cabos sem tensão definida*.
No cadastro guiado, a tensão escolhida já fica gravada no cabo.

Para reproduzir os documentos antigos com os cabos das planilhas, mude em **Premissas → Cabos sem referência escolhida** para *Valores das planilhas antigas (legado)*.
Os testes de validação (FORÇA 589/589, CWA-03 40/40, SDAI 270/270) usam essa opção.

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
- **ao importar o IFC:** vale para os trechos novos (se a TAG traz a divisão, como `(100/100)`, vale a TAG);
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

- **Legado**: regras de cálculo das planilhas emitidas. Com os cabos das planilhas (ver *Catálogo*), dá os mesmos valores (validado: FORÇA 589/589 valores, CWA-03 40/40, SDAI 270/270).
- **Corrigido**:
  - eletrodutos com os limites da NBR 5410 (53 % / 31 % / 40 %);
  - carga com reserva usando a carga admissível sobreposta do trecho;
  - comprimento do cabo somando também os eletrodutos.

Os problemas encontrados nas planilhas (OBS-1 a OBS-11) estão em `docs/ENGENHARIA_REVERSA.md`.

## Exportar

Menu **Exportar**:

- **IFC atualizado**: um arquivo atualizado para cada IFC importado (vários vêm juntos num `.zip`), com:
  - Pset `Ocupacao_Cabos` em cada segmento e conexão, com status, ocupação, carga, cabos etc.;
  - um `IfcSystem` por cabo com os elementos da rota que estão naquele arquivo.

  Abra no Navisworks, ACC, BIMcollab ou Solibri e filtre por `Ocupacao_Cabos.Status`.
- **Memória de cálculo (PDF)** e **Memória de cálculo (Word)**: um documento só para o projeto todo, com premissas, critérios, arquivos IFC usados, resumo e memória por trecho com a lista de cabos. O Word sai em A4 paisagem, com cabeçalho e "Folha X de Y", pronto para editar.
- **Relatório (Excel)**: abas Resumo, Cabos e Detalhe por trecho.
- **Projeto (JSON)**: cópia de segurança.

Os arquivos também ficam em `projetos/<nome>/saidas/`.

## Testes

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" testes\rodar_testes.py
```
