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

## Criar um projeto

O botão **+ Novo projeto** abre um assistente em 5 passos:

1. **Projeto**: nome (obrigatório), nº do documento, revisão, cliente, unidade/área e responsável. Ao avançar, o projeto é criado.
2. **Premissas**: modo de cálculo, tensão dos cabos de BT, reservas, camadas, carga admissível, peso próprio do leito e as regras de carga. Já vêm com o padrão.
3. **Modelo IFC**: escolha um ou mais arquivos IFC (dá para pular e importar depois).
4. **Lista de cabos**: escolha a planilha; se ela tem seções, marque as que entram (dá para pular).
5. **Conferência**: trechos, trechos reprovados, cabos sem item no catálogo, sem rota, com trecho da rota não encontrado e conflitos de segregação. O botão *ver* abre a aba onde se resolve cada um.

Pode fechar o assistente em qualquer passo depois do 1º: o que já foi feito fica gravado no projeto.

## Dois jeitos de trabalhar

**A. Modelo primeiro (recomendado quando já existe IFC)**

1. Importe o IFC (menu **Importar** no topo). Cada TAG de segmento vira um trecho, com largura, comprimento real e conexões.
   Se o projeto vem em vários arquivos (um IFC por CW, por exemplo), selecione todos de uma vez; veja *Vários arquivos IFC* abaixo.
2. Cadastre os cabos. Você pode importar a lista de cabos (modelo `.xlsx` disponível no app, ou a lista DE-PARA do projeto), importar uma planilha antiga `.xlsm` ou digitar na aba **Cabos**. Veja *Lista de cabos* abaixo.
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

**Lista de cabos.** O app lê `.xlsx`, `.xlsm` e `.csv`, procurando em todas as abas a que tem uma coluna de TAG.
- Também lê listas DE-PARA de projeto (ex.: 151-LST-00637): cabeçalho em mais de uma linha, colunas *Formação/Tipo*, *Nº Cond.*, *Seção*, *Comprimento*, *Área*, *DE*, *PARA* e *TRECHO*.
- Se a lista é dividida em seções (ex.: "3- Cabos de Controle e Instrumentação", "4- Cabos de Força"), o app mostra as seções e você marca as que entram no projeto.
- A formação define nº de cabos, nº de condutores e montagem: `1x4C` = 1 cabo de 4 condutores; `1x1P` / `1x1T` = 1 par / 1 terna (instrumentação); `3x1C` = 3 singelos em trifólio; `2x(3x1C)` = 6 singelos em trifólio; `4x1C` = 4 singelos lado a lado.
- A isolação define aplicação e tensão: `HEPR 0,6/1kV` → BT 0,6/1 kV; `PVC 0,75kV` → BT 450/750 V; `EPR 8,7/15kV` → MT8,7/15; `PVC 500V` com condutores → CT 500 V; pares e ternas → INST(P) / INST(T).
- Cabo de rede: isolação com `UTP` (ex.: "CABO UTP") → aplicação UTP; `4P` = 4 pares; seção em AWG é convertida (`23 AWG` = 0,26 mm²). Fica `UTP-1x4x0,26`.
- Seção com blindagem (`1,0+SH`) entra como 1,0 mm². Comprimento, área, sinal e isolação da lista ficam na observação do cabo.
- Cabos sem formação na lista (ex.: "Cabo fornecido pelo fabricante") entram com erro até a formação ser completada; o app lista quais são.
- Na rota, a lista pode citar o trecho sem a largura ou o diâmetro: `LT C/I-2-024` acha `LT C/I-2-024(600)` e `EI-2-031` acha `EI-2-031-Ø3/4"`. Se a mesma TAG existe com mais de uma largura no modelo (ex.: `LTF-2-002(200)` e `LTF-2-002(600)`), o cabo passa por todas.

## Abas

| Aba | Para que serve |
|---|---|
| Painel | Faixa de unidades (OK / reprovadas / sem cabos), lista de problemas dos cabos, unidades reprovadas, avisos da leitura do IFC, histórico |
| Trechos | Lista com ocupação e status. A ocupação aparece como o perfil em U da bandeja: o preenchimento é a ocupação calculada e o tracejado é o limite com reserva (100 % − reserva). A cor da régua mostra só a verificação de ocupação; a etiqueta de status ao lado mostra o resultado geral (carga, volume etc.). O detalhe mostra os dados editáveis, as sobreposições de premissa, os compartimentos, as verificações (ocupação, reserva, carga, volume combustível), o corte ilustrativo em escala (cabos arrumados em camadas na largura do leito, maiores embaixo, cada um no ponto mais baixo onde cabe; camadas além das admitidas ficam com contorno vermelho; cores por família; passe o mouse num cabo para ver TAG, aplicação, formação, Ø externo e camada, e os outros cabos esmaecem para destacar todos os círculos daquele TAG) e os cabos do trecho (adicionar/remover) |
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
- **largura_na_tag**: quando a TAG já traz a largura, o nome é a própria TAG e a largura é a da TAG.
  `LTF-3-001(200)` fica `LTF-3-001(200)`. Em leito C/I, `LT C/I-3-005(100/100)` vira `LT C/I-3-005(200)`, com C = 100 e I = 100 (a TAG manda na divisão).
  Peças com largura medida diferente da TAG (comum em peças curtas, em que comprimento e largura se confundem) entram no mesmo trecho; o diagnóstico do IFC lista esses trechos, para conferir se a TAG está certa.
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

O catálogo padrão tem **2.560 itens de fabricante** (744 Prysmian e 1.816 Poliron), lidos das folhas de dados em PDF
da pasta `Catalogos` (nome dos arquivos: `<MARCA> - <REFERÊNCIA>.pdf`; a marca sai do começo do nome do arquivo). Os itens das planilhas P24082 (legado) foram retirados do
catálogo padrão e dos projetos de exemplo. Num projeto que ainda tenha esses itens, use na aba Catálogo
**Remover itens da planilha (legado)** (o botão só aparece quando há itens assim).

| Referência Prysmian | Tensão | Aplicação no app | Cabos |
|---|---|---|---|
| G7 Super Easy | 0,6/1 kV | BT | 24 |
| Afumex Green | 0,6/1 kV | BT | 50 |
| Superastic Flex | 450/750 V | BT | 17 |
| Cordplast | 300/500 V | BT | 24 |
| Sintenax CTL Flex | 500 V | CT | 64 |
| Sintenax CTL BFC Flex (blindado) | 500 V | CTBL | 62 |
| Epro Compact 105 (EPR 105 °C), cobre | 3,6/6 a 20/35 kV | MT… | 134 |
| Epro Compact 105 (EPR 105 °C), alumínio | 3,6/6 a 20/35 kV | MTAL… | 78 |
| Eprotenax 90 (EPR 90 °C), cobre | 3,6/6 a 20/35 kV | MT… | 69 |
| Afumex Compact 90 (sem halogênio), cobre | 3,6/6 a 20/35 kV | MT… | 76 |
| Voltalene 90 (XLPE), cobre | 3,6/6 a 20/35 kV | MT… | 73 |
| Voltalene 90 (XLPE), alumínio | 3,6/6 a 20/35 kV | MTAL… | 72 |
| CAT.6A U/UTP (rede, 4 pares 23 AWG, LSZH) | – | UTP | 1 |

**Poliron Machcontrol XL (cabo de controle, XLPE/PVC, classe 5).** 500 V de 0,5 a 1 mm² e 1000 V de 1,5 a 10 mm²,
de 2 a 61 condutores (37 em 10 mm²). Cada formação vira 4 referências:

| Referência | Construção | Aplicação no app |
|---|---|---|
| Machcontrol XL CM | sem blindagem | CT |
| Machcontrol XL CA | blindagem de alumínio + dreno (mesmos Ø e peso do CM) | CTBL |
| Machcontrol XL CM E | blindagem fita de cobre (a trança, B, usa a mesma tabela) | CTBL |
| Machcontrol XL CM C | armado, trança de aço (a fita de aço, D, usa a mesma tabela) | CT |

A folha não traz o Ø do condutor: o app usa o Ø equivalente da seção (√(4·S/π)), o que deixa o volume de material
combustível um pouco maior (a favor da segurança). O Ø externo é o nominal, sem a tolerância (ex.: 6,8 ± 1,2 mm → 6,8).
Num cabo sem referência escolhida, os itens Prysmian continuam na frente (vêm antes no catálogo); a Poliron entra
nas formações que a Prysmian não tem (ex.: CT 4×0,75, 6×6, 15×6) ou quando escolhida na coluna Referência.

**Poliron instrumentação (PVC/E 105 °C, PVC/ST1, classe 2, 300 V, NBR 10300).** 450 itens, de 0,5 a 4 mm². Cada
tabela da folha vale para dois tipos de blindagem com os mesmos dimensionais, e o app cria um item para cada um:

| Referência | Construção | Formações |
|---|---|---|
| INSTRUMENTAÇÃO MA BLINDADO | 1 elemento, blindagem em fita de alumínio e dreno | 1 par (INST(P)) e 1 terna (INST(T)) |
| INSTRUMENTAÇÃO HM SEM BLINDAGEM | 1 elemento, sem blindagem | 1 par e 1 terna |
| INSTRUMENTAÇÃO TA BLINDAGEM TOTAL | vários pares, blindagem total em alumínio | 2 a 36 pares |
| INSTRUMENTAÇÃO TM SEM BLINDAGEM | vários pares, sem blindagem | 2 a 36 pares |
| INSTRUMENTAÇÃO ITA BLINDAGEM INDIVIDUAL E TOTAL | vários pares, blindagem por par e total | 2 a 36 pares |
| INSTRUMENTAÇÃO ITM BLINDAGEM INDIVIDUAL | vários pares, blindagem por par | 2 a 36 pares |

Num cabo sem referência escolhida, vale o tipo escolhido em **Premissas → Instrumentação sem referência**:
- **TA** (blindagem total), o padrão: é o que mais se aproxima das planilhas antigas (ex.: 6 pares × 0,5 mm²: planilha Ø 13,1 mm, TA Ø 13,2 mm, ITA Ø 14,4 mm);
- **ITA** (blindagem individual por par e total): em média, Ø 11 % maior e 23 % mais peso.

Formações que não têm ITA usam MA ou TA: 1 par, ternas e 32 a 36 pares de 4 mm². Para um cabo específico, escolha a referência na coluna Referência da aba Cabos. As quadras (4 condutores) ficam de fora,
porque o app só tem pares e ternas. Como na Machcontrol, o Ø do condutor é o equivalente da seção.

**UTP (cabo de rede).** Código `UTP-1x4x0,26` (4 pares × 23 AWG = 0,26 mm²), Ø 8,2 mm, 60 kg/km. Na segregação é da família
**Rede**: só passa em leitos e eletrodutos de rede (aplicação **R**), como pede a N-1997 9.6.9 (redes de automação em
bandejamento próprio). Em leito C/I, I, C ou de força, aparece como conflito de segregação. No cadastro guiado, fica em
**Rede → UTP**. Na leitura do IFC, trechos com REDE, LT-R ou UTP no nome viram aplicação R.

Média tensão: uma folha por classe (6, 10, 15, 20, 25 e 35 kV, que viram 3,6/6, 6/10, 8,7/15, 12/20, 15/25 e
20/35 kV). Os cabos aéreos (Anti Tracking, Forex RDA) não entram: não vão em leito.

**Sem item de fabricante.** Instrumentação em várias ternas ou com nº ímpar de pares (ex.: 19 pares) e algumas formações ainda não têm folha no
catálogo: BT multipolar de 50 a 240 mm², CTBL 2 a 4×16 e 2 e 4×25, MT tripolar de 300 a 630 mm² e MT alumínio tripolar. Cabos assim ficam com o erro "Cabo não encontrado no catálogo" até
o item ser importado de um PDF ou criado à mão na aba Catálogo.

Cada item traz: código, marca, referência, tensão, isolação, cobertura, Ø do condutor, espessura da isolação,
Ø externo, peso, resistência a 20 °C e fonte (arquivo e página).

**Mesmo código, várias marcas.** Uma formação pode existir em várias referências (ex.: `BT-1x3x2,5` na planilha, no G7 e no Afumex). O cabo usa:
1. a referência escolhida na coluna **Referência** da aba Cabos;
2. a **tensão de isolamento**: a da coluna **Tensão** do cabo ou, para cabos de BT sem tensão própria, a de **Premissas → Tensão dos cabos de BT**. Só entram itens de fabricante dessa tensão; se o fabricante tem a formação só em outra tensão, o cabo fica com erro dizendo quais tensões existem. Se nenhum fabricante tem a formação (ex.: CT 4×0,75 mm²), vale o item da planilha (legado);
3. o item marcado como **Padrão** na aba Catálogo (um por código);
4. o 1º item **de fabricante** na ordem do catálogo;
5. se nenhum fabricante tem a formação (ex.: instrumentação), o item da planilha (legado).

A tensão nunca é suposta. Quando o catálogo tem a mesma formação em mais de uma tensão (ex.: BT em 0,6/1 kV e 300/500 V) e nada decide (nem tensão, nem referência, nem item padrão), o cálculo usa o 1º item, a coluna Tensão mostra **a definir** e o Painel conta os *cabos sem tensão definida*.
No cadastro guiado, a tensão escolhida já fica gravada no cabo.

Para reproduzir os documentos antigos com os cabos das planilhas, mude em **Premissas → Cabos sem referência escolhida** para *Valores das planilhas antigas (legado)*.
Os testes de validação (FORÇA 589/589, CWA-03 40/40, SDAI 270/270) usam essa opção.

Com o catálogo padrão sem legado, essa opção só tem efeito em projetos que ainda têm os itens das planilhas
(os projetos antigos e os importados de .xlsm).

**Novos catálogos.** Na aba Catálogo, use *Importar catálogo de fabricante (PDF)*. Funciona com as folhas de dados
Prysmian de baixa tensão (tabela "Dados construtivos") e de média tensão (tabela "Especificações técnicas").
A aplicação (BT, CT, CTBL, MT…, MTAL…) é sugerida pelo nome do produto e pelo material do condutor; confira.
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

- **Legado**: regras de cálculo das planilhas emitidas. Com os cabos das planilhas (ver *Catálogo*) e a carga com reserva em "toda a largura livre", dá os mesmos valores (validado: FORÇA 589/589 valores, CWA-03 40/40, SDAI 270/270).

**Carga com reserva em leitos** (Premissas), vale nos dois modos:
- *Reserva cheia de cabos iguais aos do trecho* (padrão em projetos novos): segue a Petrobras N-1997, item 9.1.3. A carga dos cabos futuros é a da seção reserva do projeto (reserva × largura × camadas) totalmente preenchida por cabos com o mesmo peso por mm de largura dos cabos já previstos no trecho. Ex.: leito de 200 mm, 1 camada, reserva 20 %, cabos que ocupam 100 mm e pesam 6 kg/m → reserva de 40 mm × 0,06 kg/m por mm = 2,4 kg/m somados à carga atual.
- *Soma só a reserva exigida da carga admissível*: carga atual + reserva mínima da carga admissível (ex.: 20 %) ≤ carga admissível, ou seja, a carga atual fica em até 80 %. As camadas não aumentam a carga admissível. Ex.: leito de 200 mm, reserva 20 %, 10 kg/m por 100 mm → soma 4 kg/m.
- *Soma toda a largura livre* (planilhas antigas): soma a carga de todo o espaço vazio, como se fosse todo ocupado. Reprova quase todo leito com poucos cabos, porque o peso próprio do leito também entra na conta.
- Na tela do trecho, a linha **Carga + reserva** mostra a soma e o percentual que o status compara com 100 %.
- Ao importar uma planilha antiga essa escolha não muda.
- A **carga admissível** (kg/m por 100 mm) deve ser a carga de trabalho segura do fabricante, ensaiada pela NBR IEC 61537, para o vão entre suportes do projeto. A N-1997 limita esse vão a 3 m (item 9.2.5.3) e pede o dimensionamento mecânico pela NEMA VE 1 (item 9.1.4). O padrão 10 kg/m por 100 mm vem da tabela Dispan das planilhas antigas, para vão de 2,5 m. Confira no catálogo do leito usado se a carga de tabela já desconta o peso próprio; o app soma o peso próprio à carga dos cabos, o que fica a favor da segurança.

**Carga em leitos com septo** (Premissas):
- *Leito inteiro* (padrão): o leito carrega o peso próprio uma vez, mais os cabos dos dois lados do septo, contra a carga admissível da largura total (ex.: 200 mm → 20 kg/m). Os compartimentos C e I mostram o mesmo resultado de carga; a ocupação continua separada por lado.
- *Cada lado com o peso do leito inteiro* (planilhas antigas): cada compartimento soma o peso próprio inteiro e é comparado só com a sua largura.
- **Corrigido**:
  - eletrodutos com os limites da NBR 5410 (53 % / 31 % / 40 %);
  - carga com reserva usando a carga admissível sobreposta do trecho;
  - comprimento do cabo somando também os eletrodutos.

**Volume de material combustível** (nos dois modos): para cada cabo, (área externa − área dos condutores) × 1 m; a soma do trecho é comparada ao limite das Premissas e só é exigida quando o leito tem mais de uma camada. A base é a ABNT NBR 5410, item 6.2.11.3.5: várias camadas são admitidas se o volume de isolações, capas e coberturas não passar de 3,5 dm³/m (cabos de categoria BF) ou 7 dm³/m (categoria AF ou AF/R). As categorias vinham da NBR 6812, hoje substituída pela NBR NM IEC 60332-3. O padrão do app, 3 dm³/m, vem das planilhas antigas e é mais restritivo que a norma. A Petrobras N-1997 Rev. B não traz esse critério.

Os problemas encontrados nas planilhas (OBS-1 a OBS-11) estão em `docs/ENGENHARIA_REVERSA.md`.

## Exportar

Menu **Exportar**:

- **IFC atualizado**: um arquivo atualizado para cada IFC importado (vários vêm juntos num `.zip`), com:
  - Pset `Ocupacao_Cabos` em cada segmento e conexão, com status, ocupação, carga, cabos etc.;
  - um `IfcSystem` por cabo com os elementos da rota que estão naquele arquivo.

  Abra no Navisworks, ACC, BIMcollab ou Solibri e filtre por `Ocupacao_Cabos.Status`.
- **Revit: planilha + script Dynamo**: um `.zip` com:
  - um CSV com uma linha por leito, eletroduto e conexão;
  - o script `Ocupacao_para_Revit.dyn`, para o Dynamo do Revit 2022 ou mais novo;
  - o mesmo script em `.py`, para pyRevit;
  - um LEIA-ME.

  Para usar:
  1. Abra no Revit o **mesmo modelo** de onde saiu o IFC.
  2. Abra o `.dyn` no Dynamo, escolha o CSV no nó "CSV do app" e clique em **Executar**.

  O script cria, na primeira vez, os parâmetros compartilhados de instância em Bandejas de cabos, Conduítes e nas conexões deles:
  - de número: `Ocup_Ocupacao_pct`, `Ocup_Reserva_pct`, `Ocup_Carga_kg_m`, `Ocup_Carga_pct`, `Ocup_VolComb_dm3_m`, `Ocup_Camadas`, `Ocup_QtdCabos`;
  - de texto: `Ocup_Trecho`, `Ocup_Status`, `Ocup_Cabos`, `Ocup_Compartimentos`, `Ocup_Aplicacao`, `Ocup_Data`.

  Depois grava os valores. Os elementos são achados pelo ElementId, que o exportador IFC do Revit grava no atributo Tag, ou, se não der, pelo IfcGUID. No fim, o nó Python mostra quantos elementos foram gravados e quais trechos não foram achados. Com **Limpar valores antigos** ligado, os `Ocup_` de todos os leitos e eletrodutos são apagados antes de gravar.

  No Revit, use filtros de vista (ex.: `Ocup_Status` = PEND em vermelho, `Ocup_Ocupacao_pct` > 80 em amarelo), tabelas de quantitativos e etiquetas com a ocupação.
- **Memória de cálculo (PDF)** e **Memória de cálculo (Word)**: um documento só para o projeto todo, com premissas, critérios, arquivos IFC usados, resumo e memória por trecho com a lista de cabos e o corte do leito em escala (o mesmo desenho do app, um por leito/compartimento com cabos). O Word sai em A4 paisagem, com cabeçalho e "Folha X de Y", pronto para editar.
- **Relatório (Excel)**: abas Resumo, Cabos e Detalhe por trecho.

Nas listas de cabos da memória (PDF e Word) e do Excel (abas Cabos e Detalhe por trecho), os cabos vêm agrupados por tipo. Cada grupo abre com uma linha separadora, como na aba Cabos: "Cabos de Força (Baixa Tensão) (33)", "Cabos de Controle (2)" e assim por diante.
- **Projeto (JSON)**: cópia de segurança.

Os arquivos também ficam em `projetos/<nome>/saidas/`.

## Testes

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" testes\rodar_testes.py
```
