# Status e roadmap

*In English: [status-and-roadmap.md](status-and-roadmap.md). As duas versões
dizem a mesma coisa; atualize as duas juntas.*

*Última atualização: 2026-12-20, com a submissão: o pull request
[#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69)
no repositório da competição, com a imagem `v1.2.0`. O padrão dela é o
`conv_stack`, o modelo da campanha do Caminho 9 (PR #11), e a imagem
publicada dá no avaliador oficial os mesmos 81,1 % da construída localmente.
O primeiro rascunho do artigo da ferramenta está em `docs/paper/`.
O `conv_hazard`, as redes do Caminho 8, está no `main` desde o PR #10
(20/12); o nome da ferramenta, CurveCut, a imagem dela no ghcr.io, a
licença, GPL-3.0, e os autores desde 17/12. Salvo indicação, os números são do
SensoDat `campaign_11_frenetic` com o limiar OOB padrão de 0,5.*

Esta página responde a três perguntas: o que estamos construindo, onde estamos,
e quais próximos passos podem nos levar mais perto da melhor ferramenta
possível.

## Em resumo

* **Agora:** o `conv_stack` acerta **80,35 %** das decisões de passa/falha em
  10 seeds, 80 % ou mais em 9 delas (sempre `-1`: 65,5 %; o `speed_hazard`,
  padrão da imagem até a `v1.0.1`: 73,4 %; o `conv_hazard`, na `v1.1.0`:
  79,2 % nas mesmas 10 seeds). Nas falhas que ele encontra, a resposta fica a
  uma mediana de **2 pontos da estrada** do ponto verdadeiro. Ele é o padrão
  da imagem Docker a partir da `v1.2.0`.
* **Submetido em 20/12:** o pull request
  [#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69)
  adiciona a `tool/` ao repositório da competição como
  `tools/minimizers/CurveCut/`, com a imagem
  `ghcr.io/icar0s/curvecut:v1.2.0`. Dá para atualizá-lo até 15/01, e a última
  versão é a avaliada. O GitHub mostra *Review required* nele: o merge
  precisa da aprovação de um mantenedor, que é o passo dos organizadores, não
  algo para nós corrigirmos.
* **Novo em 20/12, o `conv_stack` (Caminho 9):** as cinco redes do
  `conv_hazard` (pré-treinadas em 30.628 estradas de 34 outras coleções do
  SensoDat, rodando em numpy; o Caminho 8, entregue em 19/12), com a decisão
  de passa/falha corrigida para a campanha. As redes nunca viram as nossas
  estradas e deixam passar o que elas têm de novo: das 446 estradas a que
  dão P(falha) abaixo de 0,1, 10,8 % falham, contra 2,9 % nas estradas
  Frenetic com que aprenderam (fato 28). Por isso o `Initialize` também
  treina um `speed_hazard` com os testes da campanha, e uma regressão
  logística junta os logits dos dois modelos na decisão; a resposta continua
  a mediana das redes. No avaliador oficial: **81,1 %** de decisões certas
  (`conv_hazard`: 78,9 %). O custo: o `Initialize` leva cerca de 18 s na
  imagem em vez de 13 s; uma resposta continua levando cerca de 11 ms.
* **O time decidiu em 19/12** entregar um modelo treinado com outras coleções
  do SensoDat. Nem o `2027.md` nem o fórum proíbem ou permitem isso, e a única
  outra submissão de 2027 até agora, a IM4SDC, também entrega uma rede
  pré-treinada em estradas do SensoDat
  ([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)).
* **O que os organizadores disseram** (fórum, 30/11): a pontuação ainda será
  anunciada; quanto mais perto do ponto verdadeiro, melhor, "algo como"
  `1/|i_oob - î|`, ou uma distância em metros. Como um `-1` conta não foi
  dito. Para uma pontuação assim, o ponto mediano que respondemos é tão bom
  quanto as alternativas que testamos (fato 25).
* **A lacuna continua na decisão de passa/falha.** Com a seed 42, 170 das
  866 decisões estão erradas: 94 falhas que deixamos passar e 76 alarmes
  falsos.
* **O limiar não era o limite** (fato 27, que corrige o fato 24). O melhor
  limiar escolhido em todas as estradas de teste prometia 80,25 % ao
  `conv_hazard`, mas isso é o otimismo de escolher com as respostas na mão:
  em 20 outras campanhas Frenetic, o melhor limiar de cada campanha supera o
  calibrado em 0,79 ponto, nas 20, e sete outras regras de limiar ganham no
  máximo 0,06. O ponto veio de um modelo da campanha (`conv_stack`).
* **Melhores próximos passos, em ordem** (detalhes na
  [seção 4](#4-próximos-passos)):
  1. o artigo da ferramenta (prazo 20/02): o primeiro rascunho está em
     [`docs/paper/`](paper/README.md) desde 20/12. O escopo
     continua fechado nos 80 %; uma versão nova só vai para o pull request
     #69 se for melhor;
  2. as redes no limiar OOB 0,25 (hoje quem responde lá é o `speed_hazard`);
  3. o Caminho 3, um modelo de "onde" dentro da curva que falha.
* **Resolvido:** o Caminho 2 (extremos do desvio lateral) para depois do
  diagnóstico. O modelo de velocidade com gradient boosting do Caminho 7
  piorou o modelo do Caminho 4. As árvores do Caminho 4, na média com as redes
  no peso que as outras coleções escolhem, não acrescentam nada, e uma regra
  de limiar mais estável também não (Caminho 9).

## Nosso progresso até agora

Tudo isto já está no `main` (PRs #1 a #11), e a imagem da última linha, a
`v1.2.0`, é a submetida (pull request #69 no repositório da competição). As
linhas em itálico são
experimentos, não entregues na imagem. O repositório começou em 10/12. Os
números são da validação cruzada com 5 folds e 5 seeds, no limiar OOB 0,5 (10
seeds para o `conv_stack`; as 5 primeiras dão os mesmos 80,35 %), da melhor
estratégia de cada etapa (o `curve_danger` na base, depois o `speed_hazard`,
depois o `conv_hazard`, depois o `conv_stack`). O avaliador oficial treina e
testa nos mesmos 866 testes, então os números dele são um pouco otimistas.

| Merge em | PR | O que entrou | Decisões certas | Distância mediana | Testes com falha a até ±10 | Avaliador oficial |
|---|---|---|---|---|---|---|
| 13/12 | #1–#3 | A base: o servidor gRPC em Docker, a ground truth exata, a avaliação local e a oficial, o CI e o `curve_danger` | 70,7 % | 11 pontos | 15,5 % | 72,2 % |
| 13/12 | #4 | Caminho 1: o `speed_hazard`, com a velocidade prevista do carro | 72,1 % | 7 pontos | 28,2 % | 74,2 % |
| 14/12 | #6 | O `speed_hazard` como padrão da imagem; os diagnósticos e este roadmap; Caminho 6, a largada | 72,9 % | 6,8 pontos | 32,6 % | 75,4 % |
| 14/12 | #5 | Caminho 5, primeiro passo: o limiar calibrado; Caminho 7, o perfil físico (não entregue) | 73,4 % | 6,6 pontos | 32,3 % | 75,1 % |
| 15/12 | #8 | *Caminho 4: um modelo de hazard com gradient boosting pré-treinado nas outras coleções Frenetic (não entregue)* | *78,5 %* | *3,0 pontos* | *59,7 %* | *não rodado* |
| 19/12 | #9 | *Caminho 8: um modelo de hazard convolucional pré-treinado nas 34 coleções, sozinho ou na média com o ensemble do Caminho 4* | *79,1–80,0 %* | *2 pontos* | *59–60 %* | *não rodado* |
| 20/12 | #10 | O `conv_hazard`, padrão da imagem na `v1.1.0`: as 5 redes do Caminho 8 sozinhas, em numpy | 79,1 % | 2 pontos | 59,5 % | 78,9 % |
| 20/12 | #11 | O `conv_stack`, padrão da imagem a partir da `v1.2.0`, a submetida: as redes do `conv_hazard`, com a decisão de passa/falha corrigida no `Initialize` por um `speed_hazard` da campanha (Caminho 9) | **80,35 %** | **2 pontos** | **61,7 %** | **81,1 %** |

* **Desde a base:** cerca de +9,7 pontos de decisões certas, a distância
  mediana caiu de 11 para 2 pontos, e quatro vezes mais testes com falha
  respondidos a até ±10 pontos (15,5 % → 61,7 %).
* **A estratégia da imagem:** o `max_curvature` até o PR #6 (43,1 % de
  decisões certas, abaixo de sempre `-1`), depois o `speed_hazard` até a
  `v1.0.1`, o `conv_hazard` na `v1.1.0` (com merge, sem tag) e o
  `conv_stack` a partir da `v1.2.0`.
* **Meta para 15/01:** 75 % de decisões certas (seção 3), superada em todas
  as seeds desde o `conv_hazard`. A nossa meta ambiciosa, 80 %, é alcançada
  pelo `conv_stack`: 80,35 % na média, 80 % ou mais em 9 de 10 seeds (79,45 %
  na décima), e 81,1 % no avaliador oficial.

Os caminhos do roadmap:

| Caminho | Situação |
|---|---|
| 1. Entradas por ponto melhores (a velocidade do carro) | **Feito e entregue** (PR #4) |
| 2. Os extremos do desvio lateral | Diagnosticado com as estradas do Caminho 4: **parado** (nenhum ganho além do melhor modelo do Caminho 4) |
| 3. Um modelo de "onde" dentro da curva que falha | Aberto, se der tempo |
| 4. Mais dados de treino | **Feito** (PR #8, em `experiments/`): um modelo de hazard com gradient boosting pré-treinado, +5,1 pontos. As estradas dele agora treinam as redes do Caminho 8, que foram entregues |
| 5. Robustez e estabilidade | Primeiro passo, o limiar: **feito e entregue** (PR #5). O modelo embutido: **feito** com o `conv_hazard` (redes, modelo de velocidade e limiar embutidos). Aberto: as redes no limiar OOB 0,25 |
| 6. Falhas na largada | **Feito e entregue** (PR #6) |
| 7. Um perfil físico de velocidade | Feito, **não entregue** (PR #5): fica no código, desligado. O modelo de velocidade com gradient boosting que ele tentou igualar foi descartado (ele piorou o modelo do Caminho 4) |
| 8. Um modelo de hazard convolucional que lê a estrada inteira | **Feito** (PR #9) e **entregue** como `conv_hazard` (PR #10): AUC 0,864, 79,1 % de decisões certas; as redes dele respondem também no `conv_stack` |
| 9. Um modelo da campanha no `Initialize` | **Feito e entregue** como `conv_stack` (PR #11, submetido na `v1.2.0`): 80,35 % de decisões certas. Um limiar mais estável, testado antes, não ganha nada (fato 27) |

---

## 1. O objetivo final

### O que a competição pede

A SDC Testing Competition 2027 (ICST 2027, San Sebastián) é sobre **minimização
de testes** de carros autônomos testados em simulação. Isso **não** significa
rodar menos testes. Nas palavras do
[`2027.md`](https://github.com/christianbirchler-org/sdc-testing-competition/blob/main/competitions/2027.md):
*"we minimize the test cases themselves"* ("minimizamos os próprios casos de
teste").

* Um caso de teste é uma estrada: uma lista de cerca de 197 pontos (x, y), a
  cerca de 0,9 m um do outro. O carro sai do ponto 0 e anda na faixa da
  direita.
* Um teste **falha** quando o carro sai da faixa. Mais de 50 % da caixa de
  2 × 2 m do carro precisa estar fora da faixa direita de 5 m. A simulação para
  nesse momento.
* Para cada estrada, nossa ferramenta responde **um número**: o índice do ponto
  da estrada mais próximo de onde o carro vai sair da faixa pela primeira vez,
  ou `-1` se o teste vai passar.
* Com essa resposta, um engenheiro de testes pode simular só a parte
  interessante de um cenário longo. Isso economiza tempo caro de simulador.

### Como as ferramentas são julgadas

O `2027.md` lista três critérios:

| Critério | O que é medido |
|---|---|
| Tempo de inicialização | `Initialize`: a ferramenta recebe testes já executados e pode aprender com eles |
| Tempo de minimização | `Minimize`: a ferramenta responde uma estrada |
| Acurácia | o quanto a resposta bate com onde o carro realmente sai da faixa |

Não há fórmula, peso nem tolerância publicados. O avaliador oficial imprime o
índice observado e o estimado de cada teste. No fórum, os organizadores
disseram em 30/11 que um mecanismo de pontuação virá, que quanto mais perto do
ponto verdadeiro melhor ("algo como" `1/|i_oob - î|`, ou uma distância em
metros), e que não o divulgam ainda para evitar viés
([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)).

**Nossa leitura (decisão da equipe, veja [competition-rules.md](competition-rules.md)):**
o repositório oficial e as respostas dos organizadores no fórum são nossas
únicas fontes, e não perguntamos aos organizadores.
Sem uma tolerância declarada, **quanto mais perto do ponto verdadeiro, melhor**.
Então julgamos a acurácia em dois passos:

1. **Decisão certa de passa/falha**: `-1` numa estrada que passa, um ponto da
   estrada numa que falha.
2. **Distância**: nas falhas que previmos, a quantos pontos da estrada nossa
   resposta está do ponto verdadeiro.

O acerto exato (só conta o índice perfeito) continua em todo relatório como a
leitura mais rígida.

### O que "ganhar" significa

Não há ranking público. As ferramentas das outras equipes só aparecem depois do
prazo de submissão. Então não conseguimos medir nossa posição. Conseguimos medir
duas coisas: o quanto estamos acima das linhas de base triviais, e o quanto
estamos perto dos limites que os dados permitem (seção 3).

### Prazos

| Evento | Data (AoE) | Dias restantes (a partir de 14/12) |
|---|---|---|
| Submissão da ferramenta | 15 jan 2027 | 32 |
| Artigo da ferramenta | 20 fev 2027 | 68 |
| Versão final do artigo (camera-ready) | 28 fev 2027 | 76 |

---

## 2. Onde estamos

### Visão geral

| Critério | Agora | Veredito |
|---|---|---|
| Tempo de inicialização | `conv_stack`: cerca de 18 s na imagem para 866 testes (15,6 s de treino): ele roda as redes em todas as estradas e treina um `speed_hazard` com a campanha (`conv_hazard`: 13 s; `speed_hazard`: 5–6 s) | **Aceitável.** Acima da nossa meta de 10 s; é feito uma vez por campanha. |
| Tempo de minimização | cerca de 11 ms por estrada na imagem, a maior parte nas 5 redes; 17,3 ms por teste na rodada oficial, com o MongoDB e o Docker (`speed_hazard`: de 1,3 a 1,8 ms na ferramenta, de 7 a 8 ms com o avaliador) | **O preço do acerto.** Nenhum peso de tempo contra acerto foi publicado. |
| Acurácia | `conv_stack`: **80,35 %** de decisões certas de passa/falha em 10 seeds (65,5 % para sempre `-1`, 73,4 % para o `speed_hazard`, 79,2 % para o `conv_hazard`); 81,1 % no avaliador oficial; **2 pontos da estrada** de distância mediana nas falhas encontradas (6,6 no `speed_hazard`) | **Na nossa meta ambiciosa de 80 %**, em 9 de 10 seeds; acima da meta de 75 % em todas. |

### O que está construído

* **A ferramenta** (`tool/`): um servidor gRPC em Docker que implementa o
  `interface_2027.proto` oficial sem mudanças.
  * Funciona sem internet e roda como usuário sem privilégios de root.
  * Nunca quebra com uma entrada ruim: sempre responde `-1` ou um índice válido.
  * Funciona mesmo se o `Initialize` nunca for chamado.
* **O avaliador oficial** roda de ponta a ponta contra a nossa imagem,
  inclusive a `v1.2.0` publicada: `name`, `initialize`,
  `minimize --evaluation`.
* **A submissão:** o pull request #69 no repositório da competição, com a
  `tool/` como `tools/minimizers/CurveCut/` e a imagem `v1.2.0` (passos na
  seção *Submitting to the competition* do README).
* **Nossa ground truth** reproduz exatamente os rótulos do avaliador, nos 866
  testes, nos limiares 0,5 e 0,25 (`make verify-ground-truth`).
* **Um ambiente de avaliação** com três níveis:
  * `make eval-local`: no próprio processo, validação cruzada com 5 folds;
  * `make eval-grpc`: via gRPC, como o avaliador;
  * `make eval-official`: o avaliador de verdade.
* **CI no GitHub Actions** roda lint, testes, checagem de stubs e lock
  atualizados, a checagem offline do Docker e uma checagem semanal contra o
  repositório oficial.
* **Sete estratégias**, escolhidas com `SDC_STRATEGY` (tabela abaixo).
* **Experimentos** (`experiments/`) que podem ser rodados de novo, com os
  resultados em [experiments/README.md](../experiments/README.md).

### Estratégias e resultados

Validação cruzada com 5 folds (`make eval-local STRATEGY=<nome>`), 866 testes,
299 deles com falha:

| Estratégia | Ideia | Passa/falha certos | Distância mediana (falhas encontradas) | Falhas previstas (certas) | Acerto exato |
|---|---|---|---|---|---|
| `never_fails` | sempre `-1` | 65,5 % | n/a | 0 | 65,5 % |
| `random_point` | índice aleatório | 34,5 % | 61 pontos | 866 (299) | 0,2 % |
| `max_curvature` | curva mais fechada, se for fechada o bastante | 43,1 % | 21 pontos | 718 (262) | 13,3 % |
| `curve_danger` | modelo de hazard por ponto, a partir da forma da curva, depois de uma checagem da largada | 71,6 % | 10 pontos | 159 (106) | 60,0 % |
| `speed_hazard` | `curve_danger` + dinâmica da curvatura + a velocidade prevista do carro em cada curva + estradas que passam logo atrás da própria largada; um limiar calibrado | 74,0 % | 7 pontos | 194 (134) | 59,8 % |
| `conv_hazard` | cinco redes convolucionais pré-treinadas em outras coleções do SensoDat, com as entradas do `speed_hazard` e o contexto da estrada; o `Initialize` só escolhe o limiar | 79,0 % | 2 pontos | 275 (196) | 59,6 % |
| **`conv_stack`** | as redes e as respostas do `conv_hazard`; o `Initialize` também treina um `speed_hazard` e junta os dois na decisão de passa/falha | **80,4 %** | **2 pontos** | 281 (205) | 60,5 % |

Estes números são da seed 42. Em 10 seeds, o `conv_stack` acerta 80,35 % das
decisões (79,45–80,72 % por seed) e o `conv_hazard` 79,21 % (78,98–79,56 %);
em 5 seeds, o `speed_hazard` 73,4 % e o `curve_danger` 71,5 %. As distâncias
medianas deles são de 2, 2, de 6 a 7 e de 9 a 10 pontos em todas as seeds. A
seed 42 fica perto da média no `conv_stack` e no `conv_hazard`, um pouco
acima dela no `speed_hazard` (74,0 % contra 73,4 %).

O avaliador oficial treina e testa nos mesmos 866 testes, então os números dele
são um pouco otimistas:

| Avaliador oficial | Decisões certas | Distância mediana | Falhas previstas (reais) |
|---|---|---|---|
| `curve_danger` | 72,7 % | 10 pontos | 157 (110) |
| `speed_hazard` | 75,1 % | 6 pontos | 201 (142) |
| `conv_hazard` (o avaliador na imagem, 20/12) | 78,9 % | 2 pontos | 274 (195) |
| **`conv_stack`** (o avaliador na imagem construída localmente e na `v1.2.0` publicada, 20/12) | **81,1 %** | **2 pontos** | 277 (206) |

Na imagem, o `conv_stack` também responde 62,2 % dos testes com falha a até
±10 pontos da estrada e 11,0 % exatamente, com precisão de 74,4 % e recall de
68,9 %. O fluxo dele no próprio processo (`--split none`) dá os mesmos 81,1 %.

Com o limiar ajustado, antes do Caminho 5, o `speed_hazard` acertava 75,4 %
aqui; o limiar ajustado é o melhor possível nas estradas em que foi ajustado.
Antes do Caminho 6 eles acertavam 72,2 % e 74,2 %.

**Como o `curve_danger` funciona:**
1. Divide a estrada em curvas (raio abaixo de 60 m).
2. Descreve cada ponto da estrada pela sua curva: o quanto é fechada, entrada e
   saída, ângulo da curva, comprimento da reta antes dela, curvas em S e classe
   de raio.
3. Um modelo logístico de **hazard** dá a chance de o carro sair da faixa pela
   primeira vez em cada ponto.
4. Dos hazards saem a P(falha) e a distribuição do ponto de saída.
5. Ele prevê uma falha quando a P(falha) chega a um limiar ajustado para
   maximizar as decisões certas (cerca de 0,54 no SensoDat inteiro). Aí
   responde a **mediana** da distribuição do ponto de saída, a resposta com a
   menor distância esperada.
6. Antes de tudo isso, ele checa se o carro larga fora do polígono da faixa do
   avaliador (Caminho 6). Se sim, responde o ponto da estrada mais próximo da
   largada do carro, e o modelo de hazard nunca aprende com essa estrada.

**O que o `speed_hazard` acrescenta** (Caminho 1, veja
[experiments/README.md](../experiments/README.md)):
1. No `Initialize`, ele treina um **modelo de velocidade** com as trajetórias: a
   partir da curvatura em volta de um ponto, prevê a distância que o carro
   percorre entre duas posições gravadas. É só numpy e explica 82 % da variação
   da velocidade em estradas que ele nunca viu.
2. Ele dá ao modelo de hazard mais 10 entradas em cada ponto: o quão rápido a
   curvatura muda (C); a velocidade prevista e a exigência da curva (S); e, nas
   curvas, a velocidade de entrada contra o raio e a frenagem necessária antes
   do ápice (E).
3. O Caminho 6 acrescenta a entrada R no ponto 0 da estrada: 1 quando uma
   parte posterior da estrada passa a menos de 5 m do ponto 5 m atrás da
   largada, onde às vezes o carro rola para trás, para fora do início da
   estrada.
4. O Caminho 5 muda o limiar. O `speed_hazard` prevê uma falha onde as
   estradas de treino falham metade das vezes: uma calibração logística dos
   resultados delas pela P(falha) dá cerca de 0,50 no limiar OOB 0,5 e 0,40 no
   0,25. Um limiar ajustado para o máximo de decisões certas conta só as poucas
   estradas perto dele, e muda mais de um conjunto de treino para outro.
5. Todo o resto é o `curve_danger`. Sem `Initialize`, ele *é* o `curve_danger`
   com o modelo embutido, limiar ajustado incluído.

**O que o `conv_hazard` muda** (Caminho 8, veja
[experiments/README.md](../experiments/README.md#path-8-a-convolutional-hazard-model-trained-on-path-4s-roads)):
1. O modelo de hazard dele é treinado antes da submissão, em 30.628 estradas
   de 34 outras coleções do SensoDat, nunca nas nossas: cinco redes
   convolucionais 1D (5 blocos residuais de convoluções dilatadas cada uma,
   cerca de 62 pontos para cada lado), com média no logit.
2. As entradas delas em cada ponto: as do `speed_hazard`, a partir de um
   modelo de velocidade treinado uma vez em 2.000 daquelas estradas; o
   contexto da estrada do modelo de velocidade (18 colunas); a curvatura com
   sinal; e uma coluna do gerador, 0 ("Frenetic") em toda estrada perguntada
   à ferramenta.
3. O `Initialize` só escolhe o limiar, pela calibração do `speed_hazard`. Sem
   ele, ou com menos de 10 estradas que falham ou 10 que passam, responde um
   limiar embutido: 0,279, a calibração nas nossas 866 estradas, onde a
   P(falha) das redes é baixa demais (fato 26).
4. A checagem da largada e a resposta mediana são as do `speed_hazard`. Num
   limiar OOB diferente de 0,5, o `conv_hazard` é o `speed_hazard`.

**O que o `conv_stack` acrescenta** (Caminho 9, veja
[experiments/README.md](../experiments/README.md#path-9-toward-a-sure-80--the-threshold-and-a-model-of-the-campaign)):
1. No `Initialize`, depois do limiar do `conv_hazard`, ele treina um
   `speed_hazard` com os mesmos testes: um modelo de hazard desta campanha,
   a partir das estradas dela.
2. Uma regressão logística do resultado das estradas de treino em
   `[1, logit(P(falha) das redes), logit(P(falha) do speed_hazard)]`, com a
   penalidade L2 do `speed_hazard`, dá a P(falha) da decisão. Os pesos quase
   não mudam entre os folds: um intercepto de cerca de 0,69, 0,60 no logit
   das redes e 0,31 no do `speed_hazard`. As redes lideram, e o modelo da
   campanha as corrige.
3. Ele prevê uma falha onde essa P(falha) combinada chega ao limiar
   calibrado dela (cerca de 0,5); a resposta continua a mediana das redes.
4. Os dois pesos precisam ser positivos, senão as redes decidem sozinhas. Sem
   `Initialize`, ou com estradas que falham ou que passam de menos, o
   `conv_stack` é o `conv_hazard`; num limiar OOB diferente de 0,5, ele é o
   `speed_hazard`.

> **O padrão da imagem:** o `conv_stack` a partir da `v1.2.0`
> (`SDC_STRATEGY=conv_stack` no `tool/Dockerfile`); o `conv_hazard` na
> `v1.1.0`, com merge em 20/12 mas sem tag; o `speed_hazard` de 14/12 até a
> `v1.0.1`.

### O que os dados nos ensinaram

| # | Fato | Fonte |
|---|---|---|
| 1 | Dois terços das estradas passam (567 de 866), então "sempre `-1`" acerta 65,5 % das vezes. | rótulos |
| 2 | Toda estrada tem uma curva mais fechada que uns 25 m, então o menor raio sozinho mal separa as estradas que falham das que passam (AUC 0,58). | análise do `max_curvature` |
| 3 | A fração de curvas em que o carro falha sobe quando o raio cai: 0,4 % acima de 35 m, 5 % em 20–25 m, 10 % em 18–20 m, 23–26 % abaixo de 18 m. Abaixo de uns 18 m o raio não faz mais diferença. | PR #2 |
| 4 | Estradas com mais curvas falham mais: 26 % com 2 curvas, 40 % com 5. | PR #2 |
| 5 | O carro sai da faixa pelo **lado de fora** da curva em 74 % das falhas: ele abre demais. | análise do ponto de saída |
| 6 | Ele sai uns 12 pontos (11 m) **antes** de a estrada deixar o círculo da curva, perto do ápice. Não sai no fim do arco. Mesmo sabendo qual curva falha, nenhum ponto fixo da curva localiza a saída melhor que um erro mediano de 9 pontos. | análise do ponto de saída |
| 7 | **O próprio rótulo é impreciso.** O carro é gravado a cada uns 2 m, então entre a última amostra na faixa e a primeira fora dela o índice pula 1 ponto (34 %), 2 pontos (47 %) ou 3 pontos (15 %). Mesmo uma previsão perfeita do cruzamento só acerta o índice exato em cerca de metade das vezes. | análise do ponto de saída |
| 8 | O veredito do próprio simulador (`hasFailed`) difere do rótulo pontuado em 73 de 866 testes. Sempre treinamos com o rótulo pontuado. | `verify-ground-truth` |
| 9 | No limiar 0,25, 77 % das estradas falham, em vez de 35 %. As estratégias precisam ler o limiar das configurações. | rótulos |
| 10 | A velocidade do carro é previsível só pela forma da estrada: R² 0,82 em estradas novas com splines em numpy, 0,85 com gradient boosting. A velocidade de entrada na curva contra o raio dela é o que a forma da curva sozinha não via. | Caminho 1 |
| 11 | A posição lateral do carro é bem menos previsível (R² de 0,46 a 0,62). Como entrada, ela não acrescenta nada no limiar 0,5. | Caminho 1 |
| 12 | **10 das 299 falhas acontecem na largada da estrada** (pontos 0–2). Em 4 delas, mais uma com rótulo 196, uma parte posterior da estrada passa de volta por cima da largada, e o polígono da faixa do avaliador (um buffer de um lado só) deixa de fora o começo da faixa: o carro já larga fora da faixa. Nas outras 6, o carro rola 2,6–2,9 m de ré, até atrás do primeiro ponto da estrada, e nunca sai andando; nas 6, uma parte posterior da estrada passa logo atrás da largada. O Caminho 6 trata os dois casos. Outras cinco estradas têm os mesmos 30 primeiros pontos que algumas dessas, mas não voltam ao início: as cinco passam. | diagnósticos: `road-start`, `twins`; Caminho 6 |
| 13 | **Não há duas estradas iguais.** Para cada estrada, a outra estrada mais parecida difere em curvatura em uns 0,02 1/m ou mais em algum ponto (mediana de 0,037 1/m). Então o `campaign_11_frenetic` sozinho não permite medir a aleatoriedade do próprio simulador; outras coleções do SensoDat permitem (fato 19). | diagnóstico: `twins` |
| 14 | **O modelo ainda aprende com mais dados.** Com 173, 346, 520 e 693 estradas de treino, o AUC fica em 0,722, 0,739, 0,748 e 0,753: cerca de +0,015 cada vez que os dados dobram. | diagnóstico: `learning-curve` |
| 15 | **Quase-saídas são outro tipo de evento.** A P(falha) aprendida com os rótulos no limiar 0,25 ou 0,1 ordena as falhas de 0,5 pior do que os próprios rótulos de 0,5 (AUC 0,65 e 0,58, contra 0,75). | diagnóstico: `near-miss` |
| 16 | Um perfil físico de velocidade (um limite de velocidade pela curvatura, aceleração a partir do repouso, frenagem antes das curvas), bem ajustado, explica sozinho 80 % da variância da velocidade. Como uma entrada a mais, ele leva o modelo de velocidade em numpy de 0,817 para 0,848, tão alto quanto o gradient boosting (0,846), e sobe o AUC em 0,007 em todas as seeds, mas não as decisões certas. O gradient boosting, com o mesmo R², faz mais decisões certas. | Caminho 7 |
| 17 | **Um limiar ajustado nas estradas de treino se ajusta ao ruído delas.** No `speed_hazard` ele varia de 0,44 a 0,55 entre os folds; uma calibração em todas as estradas de treino fica a menos de 0,003 de 0,5 e faz 0,5 decisão certa a mais a cada 100 testes. No limiar OOB 0,25, a P(falha) fica baixa demais no meio (estradas em 0,40–0,55 falham 56–69 % das vezes): um 0,5 fixo perde 0,8 ponto ali, e a calibração vai para cerca de 0,40 e ganha 0,3. As probabilidades do `curve_danger` têm outra forma; o limiar ajustado dele fica. | Caminho 5 |
| 18 | **O SensoDat tem mais 34 coleções com as configurações da competição:** 30.662 testes do AmbieGen (37 % falhando em 0,5), do Frenetic (27 %) e do FreneticV (25 %). Nenhum é uma das nossas estradas, e as convenções são as mesmas (largada, lado da faixa). 9 delas registram o carro a cada 1,6 m, como as nossas, e as outras 25 a cada 0,7 m. | Caminho 4 |
| 19 | **O simulador é quase determinístico.** Nessas coleções, 59 estradas rodaram mais de uma vez: 257 pares de execuções concordam no passa/falha em 95,3 % das vezes, e na resposta exata em 85,6 %. | Caminho 4 |
| 20 | **Mais estradas pedem um modelo mais flexível.** O modelo de hazard logístico não ganha nada com 30.000 estradas a mais (AUC +0,005 no máximo, menos decisões certas). O gradient boosting com as mesmas entradas ganha +0,064 de AUC e 3 pontos de decisões certas com as 18.168 estradas Frenetic. As nossas 693 estradas de treino não acrescentam nada a elas, e as estradas do AmbieGen custam um pouco. | Caminho 4 |
| 21 | **80 % de decisões certas exige uma ordenação melhor, não um limiar melhor.** Com 35 % de testes com falha, é preciso um AUC de cerca de 0,865. Os melhores modelos do Caminho 4 têm 0,840, e o melhor limiar único possível dá a eles no máximo 78,8 %. O Caminho 8 chega a 0,864–0,865 (fato 23). | Caminhos 4 e 8 |
| 22 | **A menor margem do carro até a borda da faixa é aprendível** com 18.000 estradas (R² 0,73), e ela ordena as falhas quase tão bem quanto o `speed_hazard` (AUC 0,757). Mas ela soma só +0,002 de AUC a um modelo com boosting, e piora o melhor ensemble. | diagnóstico do Caminho 2 |
| 23 | **Uma rede que lê a estrada inteira ordena melhor que o boosting com as mesmas entradas.** Nas estradas Frenetic separadas: AUC 0,893 contra 0,862, em todos os grupos; nas nossas: 0,861 contra 0,840. As entradas de curva feitas à mão ainda a ajudam (0,884 sem elas, nas estradas separadas), e as estradas do AmbieGen a ajudam quando ela sabe o gerador (0,897 fora do grupo; 0,864 nas nossas), embora custem um pouco ao boosting (fato 20). | Caminho 8 |
| 24 | **Com AUC 0,865, o limite passa a ser o limiar.** O melhor limiar único possível dá ao Caminho 8 80,3–80,7 %; as regras, a partir de 693 estradas de treino, dão de 0,4 a 1,6 ponto a menos, e dois pesos de mistura empatados nas estradas Frenetic diferem em 0,9 ponto nas nossas. Um limiar fixo de 0,5 dá só 77,7–78,5 %: as redes aprendem em estradas que falham menos que as nossas (26 % contra 35 %). **O fato 27 corrige este:** o melhor limiar nas estradas de teste está fora do alcance de qualquer regra. | Caminho 8 |
| 25 | **Para uma pontuação como a que os organizadores sugerem, a regra da resposta quase não importa.** A mediana, o ponto mais provável e o ponto de melhor pontuação esperada 1 / (1 + distância) mexem nessa pontuação em menos de 0,01, nas estradas Frenetic separadas e nas nossas, e a distância mediana é de 2 pontos em todas. A mediana também é a melhor resposta para uma distância em metros. | Caminho 8 (`--part answers`) |
| 26 | **A P(falha) das redes é baixa demais nas nossas estradas:** 0,23 em média, contra 34,5 % de falhas; nas estradas Frenetic ela é honesta (0,261 contra 25,7 %). Por isso o limiar embutido é 0,28, escolhido nas nossas estradas; um escolhido do mesmo jeito nas estradas Frenetic (0,53) acertaria 0,8 ponto a menos sem `Initialize`. | Caminho 8 (`--part export`) |
| 27 | **O melhor limiar nas estradas de teste está fora de alcance.** Escolhido com as respostas na mão, ele é otimista: em 20 outras campanhas Frenetic, o melhor limiar de cada campanha supera o `calibrated` em 0,79 ponto na média, nas 20; sete outras regras (`tuned`, a taxa de falhas, a inclinação Frenetic, um piso de falhas invisíveis, um prior na calibração Frenetic, suavização, bagging) mudam o resultado de −0,08 a +0,06. Nas nossas estradas, as que ganham (até 79,7 %, contra 79,15 %) se ajustam a uma faixa de 38 estradas com P(falha) de 0,25 a 0,30 que falham menos (34 %) que as vizinhas. | Caminho 9 (`--part rules`) |
| 28 | **As redes deixam passar o que é novo numa campanha que nunca viram.** Nas nossas estradas, a P(falha) delas é baixa demais em todos os níveis (fato 26), principalmente nas estradas que elas dão como seguras: 446 estradas com P(falha) abaixo de 0,1 falham 10,8 % das vezes, contra 2,9 % nas estradas Frenetic, e nenhum limiar alcança essas 48 falhas. Um `speed_hazard` treinado com os testes da própria campanha vê parte disso: junto com as redes, 1,1 decisão certa a mais a cada 100 testes, em 10 seeds. Em 20 campanhas Frenetic que as redes já conhecem, a mesma combinação não muda nada (−0,07 ponto). | Caminho 9 (`--part stack`, `--part campaigns`) |

Os diagnósticos estão em
[`experiments/next_steps_probes.py`](../experiments/next_steps_probes.py), com
os resultados em [experiments/README.md](../experiments/README.md).

### Os testes que temos

#### O conjunto de dados: SensoDat `campaign_11_frenetic`

* **866 testes executados** do gerador de estradas Frenetic. O piloto
  automático do BeamNG dirigiu com fator de risco 1,5 e velocidade máxima de
  120 km/h, as configurações da competição.
* Toda estrada tem **197 pontos**, a cerca de 0,9 m um do outro.
* As trajetórias têm de 1 a 158 posições do carro, a cerca de 0,11 s uma da
  outra.
* Rótulos: **299 com falha** no limiar 0,5, 663 no 0,25.
* Ele fica no MongoDB (`make sensodat-up`) e num arquivo de cache local de 4 MB
  usado por todos os comandos de avaliação.

#### Checagens automáticas: 200 testes unitários (`make test`, cerca de 15 s)

| Arquivo | Testes | O que protege |
|---|---|---|
| `test_geometry.py` | 8 | a faixa fica à direita; fração e limiar de OOB (estritamente maior que); empates de ponto mais próximo; sinal e valor da curvatura |
| `test_ground_truth.py` | 10 | as regras do rótulo: carro dentro da faixa passa, ponto de saída conhecido, saídas pela esquerda e pela direita, só o primeiro OOB, o caso do início da estrada, desvio gradual em 0,5 e 0,25, rótulos válidos no SensoDat |
| `test_server.py` | 49 | o contrato gRPC de cada estratégia: `Name`, `Minimize` sem `Initialize`, streams e estradas vazias, um `fit` que falha (responde `ok=false` e continua servindo), um `predict` que falha (responde `-1`), respostas fora do intervalo corrigidas, mensagens grandes |
| `test_strategies.py` | 38 | o registro; toda estratégia responde um índice válido, treinada ou não; a lógica de limiar e de mediana do `max_curvature` e do `curve_danger`; o limiar calibrado; o `speed_hazard` é igual ao `curve_danger` sem trajetórias, e aprende com trajetórias completas com um limiar calibrado |
| `test_conv_hazard.py` | 15 | as redes em numpy são iguais a uma versão ponto a ponto das camadas do PyTorch, GELU incluída; o modelo embutido; os logits do PyTorch numa estrada do SensoDat; respostas válidas em toda estrada; o `Initialize` só calibra o limiar, e mantém o embutido com estradas de menos; noutro limiar OOB, o `conv_hazard` é o `speed_hazard` |
| `test_conv_stack.py` | 7 | sem `Initialize`, ou com estradas de menos, o `conv_stack` é o `conv_hazard`; a combinação exige dois pesos positivos; o `Initialize` junta as redes a um `speed_hazard` local, e as respostas continuam a mediana das redes; a decisão usa a P(falha) combinada; noutro limiar OOB, o `conv_stack` é o `speed_hazard` |
| `test_speed_model.py` | 9 | o modelo spline faz curvas onde uma reta não faz; as estatísticas de janela ficam dentro da estrada; as amostras de velocidade param no primeiro OOB; o modelo aprende que o carro desacelera nas curvas, com e sem o perfil físico; um modelo de velocidade guardado prevê exatamente o mesmo |
| `test_physics_profile.py` | 11 | os mínimos acumulados são iguais a um laço ponto a ponto; uma estrada reta; a frenagem antes de uma curva dentro dos limites; a suavização pende para trás; o ajuste recupera um perfil e nunca piora; Nelder–Mead |
| `test_road_start.py` | 13 | uma estrada que passa de volta por cima da largada põe o carro fora da faixa, e a resposta é igual ao rótulo oficial; o limiar OOB; quais estradas passam atrás da largada; as estratégias respondem essas estradas sem treino e as deixam fora do `fit`; o `speed_hazard` aprende com o `Initialize` se os carros rolam para trás ali |
| `test_config_and_cli.py` | 12 | os padrões batem com a competição; variáveis de ambiente e flags; erros amigáveis; a autochecagem no próprio processo |
| `test_metrics.py` | 7 | cada métrica num exemplo calculado à mão; casos de borda; CSV; leitura da saída do avaliador oficial |
| `test_converters.py` | 6 | conversão proto ↔ domínio, arredondamento float32, ordem dos pontos |
| `test_dataset.py` | 6 | mapeamento dos documentos do MongoDB, ida e volta do cache, divisões da validação cruzada |
| `test_repository.py` | 9 | cópia da licença em `tool/`, o `.proto` copiado bate com o oficial, os stubs importam, dependências de execução fixadas e travadas, nada de MongoDB no caminho do servidor, uma só estratégia padrão em `config.py`, `tool/Dockerfile`, no `Makefile` e no `tool/README.md`; uma só versão no `tool/pyproject.toml` e no `__version__`; um só nome de imagem (o `TOOL_NAME` em minúsculas) no workflow de publicação, no `Makefile` e no `tool/README.md`; uma só licença (o texto da GPL-3.0) no `tool/pyproject.toml`, no rótulo da imagem e no `LICENSE.md`, que a imagem copia |

#### Checagens de ponta a ponta

| Comando | O que prova |
|---|---|
| `make selfcheck` | o servidor responde `Name`, `Minimize` antes e depois do `Initialize`, e uma estrada vazia, no próprio processo |
| `make docker-check-offline` | a imagem funciona com `--network none`; as chamadas gRPC de dentro do container funcionam; a imagem leva o `LICENSE.md` |
| `make verify-ground-truth` | nossos rótulos são iguais aos do avaliador em todos os testes |
| `make eval-official` | o avaliador de verdade completa `name`, `initialize`, `minimize --evaluation` contra a imagem rodando |
| CI | tudo acima que não precisa do conjunto de dados, a cada push |
| Workflow de publicação | numa tag de versão, a checagem offline de novo, antes de a imagem ir para o ghcr.io |

### Pendências antes da submissão

Feito em 20/12: a tag `v1.2.0`, pública no ghcr.io; a imagem publicada
checada offline e com o avaliador oficial (81,1 %, como quando construída
localmente); o pull request
[#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69)
aberto no repositório da competição.

| Item | Por que importa | Esforço |
|---|---|---|
| Só se uma versão posterior for melhor que a `v1.2.0`: criar a tag dela e atualizar o pull request #69 (passo 4 da seção *Submitting to the competition* do README) | a última versão antes de 15/01 é a avaliada ([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)) | uma hora |
| Atualizar a descrição do PR #2 no GitHub | já foi mergeado, mas a descrição ainda diz que a estratégia sempre responde `-1` (cosmético) | minutos |

---

## 3. Até onde dá para ir? Sobre os "99 %"

"99 % de eficiência" pode significar três coisas diferentes, e os dados limitam
cada uma de um jeito:

| Significado | Onde estamos | Limite conhecido |
|---|---|---|
| 99 % de decisões certas de passa/falha | 80,35 % (`conv_stack`) | **Cerca de 95–98 % no máximo.** Execuções repetidas da mesma estrada concordam no passa/falha em 95,3 % das vezes (fato 19), então a aleatoriedade do próprio simulador custa só alguns pontos. O resto é o modelo: as redes ordenam tão bem quanto 80 % exige (AUC 0,864, fato 21); um modelo da campanha corrige as decisões delas em estradas novas para elas (fato 28), e nenhuma regra de limiar acrescenta mais (fato 27). |
| 99 % das respostas a poucos pontos | 56 % de todos os testes com falha a até ±5 (82 % das falhas que encontramos); distância mediana de 2 nas falhas encontradas | **Possível em princípio a ±2.** O ruído do rótulo (fato 7) é de só 1–3 pontos. O limite é prever o carro, não o rótulo. |
| 99 % de índice exato | 11 % nos testes com falha | **Impossível.** O rótulo pula 1–3 pontos entre amostras do carro, então mesmo um modelo perfeito acertaria só em cerca de metade das vezes. |

Então "99 %" é uma direção, não uma meta que alguém consiga atingir. Numa
competição sem ranking, o objetivo prático é chegar **tão perto quanto os dados
permitem**, e mais perto que as outras ferramentas.

**Metas realistas para a submissão, para medir o progresso:**

| Métrica (validação cruzada com 5 folds, 5 seeds; 10 para o `conv_stack`) | Antes do Caminho 1 (`curve_danger`) | `speed_hazard` (`v1.0.1`) | Melhor variante do Caminho 4 (não entregue) | `conv_hazard` (`v1.1.0`) | Agora: `conv_stack` (`v1.2.0`) | Meta 15 jan |
|---|---|---|---|---|---|---|
| Decisões certas de passa/falha | 70,7 % | 73,4 % | 78,5 % | 79,1 % | **80,35 % (atingida)** | 75 % ou mais |
| AUC de passa/falha | 0,725 | 0,766 | 0,838 | 0,864 | **0,864 (atingida)** | 0,78 ou mais |
| Falhas encontradas (recall) | 33 % | 45 %, precisão de 67 % | 69 %, precisão de 69 % | 65 %, precisão de 72 % | **68 %, precisão de 73 % (atingida)** | 45 % ou mais, com a mesma precisão (cerca de 65 %) |
| Distância mediana, falhas encontradas | 11 pontos | 6,6 pontos | 3,0 pontos | 2 pontos | **2 pontos (atingida)** | 7 pontos ou menos |
| Testes com falha respondidos a até ±10 pontos | 15,5 % | 32,3 % | 59,7 % | 59,5 % | **61,7 % (atingida)** | 35 % ou mais |
| Tempo de inicialização / de resposta | 2,7 s / 0,3 ms | de 6 a 7 s / de 1,3 a 1,8 ms | não medido; respostas cerca de 40 ms mais lentas (árvores em numpy) | cerca de 13 s / cerca de 11 ms | cerca de 18 s / cerca de 11 ms na imagem | menos de 10 s / cerca de 1 ms |

O `conv_stack` passa de todas as metas de acerto, em todas as seeds, e
alcança a nossa meta ambiciosa de 80 % na média (80,35 %) e em 9 de 10 seeds
(79,45 % na seed 47); o avaliador oficial dá 81,1 %. O custo dele é o tempo,
acima das duas metas de tempo. O que falta não é o limiar (fato 27): o
próximo ponto precisa de uma ordenação melhor, e o AUC das redes não mudou
desde o Caminho 8.

---

## 4. Próximos passos

### O que os novos diagnósticos dizem sobre os erros do `speed_hazard`

5 seeds × 5 folds, a cada 866 testes (`next_steps_probes.py --part mistakes`),
antes do Caminho 6. Depois dos Caminhos 6 e 5 são 230 decisões erradas (163
falhas perdidas, 67 alarmes falsos; 58 das falhas perdidas têm P(falha) abaixo
de 0,25), e 41 % das falhas encontradas ficam a até ±5 pontos.

| Pergunta | Resposta | O que significa |
|---|---|---|
| Que erros sobram? | 242 decisões erradas: **174 falhas perdidas**, 68 alarmes falsos | A maior parte da lacuna são falhas que o modelo não vê chegando. |
| São casos no limite? | 74 das 242 estão a menos de 0,1 do limiar. Mas 60 das 174 falhas perdidas têm P(falha) abaixo de 0,25. | Uma ordenação melhor vira alguns casos no limite. Um terço das falhas perdidas precisa de informação que as entradas ainda não têm. |
| O limiar está certo? | O limiar ajustado varia de 0,46 a 0,57 entre os folds. Um 0,5 fixo dá 72,6 % (melhor em 4 de 5 seeds, não em todas). Mesmo o melhor limiar escolhido nas próprias estradas de teste dá só 73,0 %. | O limiar custa no máximo 0,9 ponto. Vale deixá-lo mais estável (Caminho 5), mas não esperar mais que isso. **Feito:** o limiar calibrado recuperou cerca de 0,5 ponto disso (Caminho 5). |
| As probabilidades são honestas? | Sim, com diferença de cerca de 0,05 na maioria das faixas. A faixa mais alta é confiante demais: 0,82 previsto, 0,72 observado. | Um limiar fixo de 0,5 é um padrão sensato. |
| Quão longe ficam as falhas que encontramos? | 14 % a até ±2 pontos, 37 % a até ±5, 67 % a até ±10, e 17 % a mais de 20 pontos. As respostas saem adiantadas um pouco mais vezes do que atrasadas (56 %). | Os erros longes são quase sempre a curva errada. ±2 é mais ou menos o próprio ruído do rótulo (fato 7). |
| Decisões perfeitas piorariam a distância? | Respondendo toda estrada que falha: distância mediana de 10, 54 % a até ±10. Só as falhas perdidas: mediana de 12. | As falhas que perdemos não são muito mais difíceis de localizar. |
| E se prevíssemos mais falhas? | P(falha) ≥ 0,4 em vez de 0,5: 55 % das falhas encontradas em vez de 43 %, e 34 % dos testes com falha a até ±10 em vez de 29 %, mas 2,2 decisões certas a menos a cada 100 testes. | Uma troca de uma linha, se os organizadores um dia derem mais peso à distância que à decisão. Nossa leitura mantém a decisão em primeiro lugar. |

### Os melhores próximos passos, em ordem

Feito em 14/12 (PRs #6 e #5): o `speed_hazard` como padrão da imagem, o
Caminho 6, o Caminho 7 (não entregue) e o primeiro passo do Caminho 5. Feito
em 15/12, como experimentos (PR #8): o Caminho 4 e um diagnóstico do
Caminho 2; em 17/12 (PR #9): o Caminho 8. Feito em 19/12 (PR #10): o
Caminho 8 entregue como `conv_hazard`; em 20/12 (PR #11): o Caminho 9,
entregue como `conv_stack` (detalhes abaixo), depois com a tag `v1.2.0` e
submetido (pull request #69 no repositório da competição). O resto, ordenado pelo ganho esperado em relação ao esforço, com o
que já medimos:

| # | Passo | Evidência até agora | Ganho esperado | Esforço | Risco |
|---|---|---|---|---|---|
| 1 | **Fazer o merge, criar a tag `v1.2.0` e submeter: feito em 20/12** | o `conv_stack` chega aos 80 % (80,35 % em 10 seeds, 81,1 % no avaliador oficial, na imagem construída localmente e na publicada); o time fechou o escopo nos 80 % | o pull request #69 no repositório da competição, com a imagem que medimos | feito | baixo |
| 2 | **As redes no limiar OOB 0,25** | os organizadores podem usá-lo; lá o `conv_stack` é o `speed_hazard`, porque as redes aprenderam os rótulos de 0,5 | o ganho do Caminho 8 também em 0,25, se ele se mantiver lá | 1–2 dias: rótulos novos, 5 redes, cerca de 90 minutos de treino | médio |
| 3 | **Caminho 3: um modelo de "onde" dentro da curva que falha** | com o `conv_stack`, cerca de 82 % das falhas encontradas ficam a até ±5 pontos da estrada | mais respostas a até ±5 | 2–3 dias | médio |

O modelo de velocidade com gradient boosting (a reserva do Caminho 7, o passo 2
de antes) foi descartado: com o modelo de hazard com boosting do Caminho 4 ele
piorou o AUC (0,822 contra 0,837), e o ganho dele com o modelo logístico
(+0,5 ponto) é bem menor que o do Caminho 4.

### O que não vamos fazer

* **Decorar as estradas do `Initialize`.** O fluxo oficial inicializa e avalia
  com a mesma coleção ([competition-rules.md](competition-rules.md), observação
  2). Uma tabela de consulta com as estradas vistas no `Initialize` pontuaria
  quase perfeitamente ali. Não vamos fazer isso: não prevê nada, a avaliação
  final pode usar outros testes, e não conseguiríamos defender isso no artigo
  da ferramenta. Nossos modelos guardam só pesos treinados, nunca estradas.
* **Ajustar para acerto exato** (veja "O que já tentamos"): isso sempre responde
  `-1`.

### Os passos em detalhe

#### Entregar um modelo pré-treinado (feito: `conv_hazard`, 19/12)

* **O que foi entregue:** as 5 redes do Caminho 8 treinadas nas 34 coleções,
  sozinhas, com a regra de limiar `calibrated`. A mistura com o ensemble do
  Caminho 4 no peso que as estradas Frenetic escolhem (0,9) não acrescenta
  nada nas nossas estradas (79,12 % contra 79,15 %), e sem as árvores a
  imagem não precisa de um avaliador de árvores e responde mais rápido.
* **As decisões do time** (19/12):
  1. **Licença:** decidida em 17/12. O SensoDat e o repositório de origem
     são GPL-3.0, e a nossa ferramenta também (GPL-3.0-or-later).
  2. **Regras:** nem o `2027.md` nem as respostas dos organizadores no fórum
     proíbem ou permitem modelos treinados com outros dados. A única outra
     submissão de 2027, a IM4SDC, entrega uma rede pré-treinada em estradas
     do SensoDat
     ([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)).
     Entregamos a nossa, e o README da ferramenta e o artigo dizem com quais
     coleções ela aprendeu.
  3. **Quais estradas:** as 34 coleções, cada estrada marcada com o seu
     gerador: elas ordenam melhor as nossas estradas (fato 23).
  4. **Acerto contra tempo de resposta:** cerca de 11 ms por resposta e 13 s
     de `Initialize`, contra 1–2 ms e 5–6 s, por cerca de 6 pontos de
     decisões certas. O tempo para minimizar é um dos critérios, sem peso
     publicado.
* **Como:** o `path8_sequence_model.py --part export` grava o arquivo do
  modelo (2,4 MB): os pesos das redes, o modelo de velocidade das entradas
  delas e o limiar embutido. Depois lê o arquivo de volta pela ferramenta: as
  entradas da ferramenta são iguais às do treino com diferença de até 4,4e-8,
  e os logits iguais aos do PyTorch com diferença de até 3,3e-6. O
  `conv_net.py` roda as redes em numpy; 15 testes as checam, entre eles os
  logits do PyTorch numa estrada do SensoDat.
* **O que ele não é:** uma consulta de estradas. Nenhuma das estradas de treino
  é uma das nossas (fato 18), e o modelo guarda só os pesos das redes.

#### Caminho 9: um modelo da campanha no `Initialize` (feito: entregue como `conv_stack`, 20/12)

* **A pergunta:** o fato 24 dizia que o limiar, escolhido em 693 estradas de
  treino, custava ao `conv_hazard` de 0,4 a 1,6 ponto contra o melhor limiar
  nas estradas de teste (80,25 %). Uma regra mais estável os recuperaria?
* **Resultado 1, o limiar** (tabelas em
  [experiments/README.md](../experiments/README.md#path-9-toward-a-sure-80--the-threshold-and-a-model-of-the-campaign)):
  não. Sete regras acertam 78,7–79,7 % nas nossas estradas (`calibrated`:
  79,15 %), e em 20 outras campanhas Frenetic nenhuma ganha mais de 0,06
  ponto, enquanto o melhor limiar de cada campanha supera o `calibrated` em
  0,79 nas 20. Esse melhor limiar é otimismo, não uma perda (fato 27). As
  regras que ganham nas nossas estradas se ajustam a uma faixa ruidosa. O
  `calibrated` fica.
* **Resultado 2, o que as redes deixam passar:** nas nossas estradas elas
  confiam demais nas seguras (fato 28): 48 das nossas falhas têm P(falha)
  abaixo de 0,1.
* **Resultado 3, o `conv_stack`:** o `Initialize` treina um `speed_hazard`
  com a campanha, e uma regressão logística junta os logits dos dois modelos
  na decisão: 80,35 % em 10 seeds (79,21 % no `conv_hazard`), 80 % ou mais
  em 9 de 10, o mesmo AUC (0,864) e a mesma distância mediana (2 pontos), 9
  falhas a mais encontradas por seed com 1 alarme falso a menos. Uma
  recalibração das redes, ou o logit delas como mais uma entrada do
  `speed_hazard`, perdem.
* **Ressalva:** por seed ele conserta cerca de 27 decisões e estraga 17;
  sozinho, isso não é conclusivo (um teste dos sinais dá p = 0,17). Em 20
  campanhas Frenetic que as redes já conhecem, ele não muda nada na média
  (−0,07 ponto, de −1,04 a +1,47): espere o ganho em campanhas novas para as
  redes, como a nossa, e nenhum nas outras.
* **Entregue** em 20/12 como `conv_stack`, o padrão da imagem a partir da
  `v1.2.0`. O avaliador oficial na imagem: 81,1 % de decisões certas, 206
  falhas encontradas, distância mediana de 2 pontos (imagem do
  `conv_hazard`: 78,9 %, 195); `Initialize` de 18 s em vez de 13 s; cerca de
  11 ms por resposta nos dois.

#### Caminho 5: o resto (meio dia)

* **Feito: o limiar de decisão** (detalhes abaixo, em "Primeiro passo do
  Caminho 5").
* **Bagging:** o `conv_hazard` já faz a média de cinco redes; mais 5 somaram
  +0,001 de AUC (Caminho 8).
* **Limiar 0,25:** os organizadores podem usá-lo. A nova regra do limiar foi
  checada lá (+0,32 ponto); o Caminho 6 também (as decisões certas não mudam,
  2,1 pontos a mais de testes com falha a até ±10). As redes do `conv_hazard`
  e do `conv_stack` aprenderam os rótulos de 0,5: em 0,25 a ferramenta é o
  `speed_hazard`, até que redes aprendam os rótulos de 0,25 (passo 2).
* **Sem `Initialize`:** manter os pesos embutidos atualizados, e gerá-los de
  novo com `uv run python -m sdc_minimizer.strategies.curve_danger` depois de
  cada mudança no modelo (feito para o Caminho 6; o Caminho 5 não mudou o
  `curve_danger`). O `speed_hazard` não tem um modelo de velocidade embutido:
  sem `Initialize`, ele responde com o modelo embutido do `curve_danger` e o
  limiar ajustado dele (0,537). A checagem da largada não precisa de
  `Initialize`; a entrada R precisa. O `conv_hazard` vem embutido: redes,
  modelo de velocidade e limiar (0,279); sem `Initialize`, o `conv_stack` é
  o `conv_hazard`.

#### Caminho 3: um modelo dedicado de "onde" dentro da curva que falha (2–3 dias)

* **Ideia:** depois de prever uma falha, escolher o ponto com um segundo modelo
  treinado só com curvas que falharam. Entradas: entrada da curva, ápice, fim do
  arco, raio, velocidade de entrada prevista. O alvo é a distância entre a
  saída e o ápice. Responder a mediana dessa distribuição.
* **Por quê:** a distância mediana já chegou na meta, mas com o
  `speed_hazard` só 41 % das falhas que encontrávamos eram respondidas a até
  ±5 pontos (`conv_stack`: 82 %), e 15 % ficavam a mais de 20 pontos, quase
  sempre na curva errada. Se uma tolerância de poucos pontos fosse anunciada,
  isso passaria a importar.
* **Medir:** a até ±5 e ±10 nas falhas encontradas, e a distância mediana.

#### Caminho 8: um modelo de hazard convolucional (feito: entregue como `conv_hazard`)

* **Resultado** (5 seeds × 5 folds; tabelas em
  [experiments/README.md](../experiments/README.md#path-8-a-convolutional-hazard-model-trained-on-path-4s-roads)):
  uma rede convolucional 1D (5 blocos residuais de convoluções dilatadas que
  veem 62 pontos da estrada para cada lado, 125.000 números) sobre as mesmas
  entradas por ponto do modelo com boosting do Caminho 4, com a mesma
  verossimilhança de hazard, treinada nas estradas do Caminho 4 e nunca nas
  nossas. As configurações, as estradas do AmbieGen e o peso da mistura foram
  escolhidos em estradas Frenetic separadas, onde ela ordena melhor que o
  boosting em todos os grupos (AUC 0,893 contra 0,862). Nas nossas estradas:
  AUC 0,861 (5 redes, estradas Frenetic), 0,863 (10) e 0,864 (5, as 34
  coleções, cada estrada marcada com o seu gerador). Na média com o ensemble
  do Caminho 4: 79,1–80,0 % de decisões certas com a regra de limiar entregue
  (78,9–79,8 % com as outras duas), melhor que o melhor do Caminho 4 em todas
  as seeds, com distância mediana de 2 pontos.
* **O que mais aprendemos:** as entradas de curva feitas à mão ainda ajudam a
  rede; as estradas do AmbieGen a ajudam quando ela sabe o gerador; uma
  passada da rede em numpy dá os logits do PyTorch com diferença de até 6e-6;
  o limiar parecia ser o limite (fato 24), até o Caminho 9 (fato 27).
* **Ressalva:** dois pesos de mistura empatados nas estradas Frenetic diferem
  em 0,9 ponto nas nossas, então espere cerca de 79–80 % em estradas novas
  desse tipo.
* **Entregue** em 19/12 como `conv_hazard`: as 5 redes das 34 coleções
  sozinhas, 79,1 % (veja "Entregar um modelo pré-treinado" acima). Para uma
  pontuação como a que os organizadores sugerem, a resposta mediana é tão boa
  quanto as alternativas (fato 25).

#### Caminho 4: mais dados de treino (feito: não entregue; as estradas dele treinam o `conv_hazard`)

* **Resultado** (5 seeds × 5 folds; tabelas em
  [experiments/README.md](../experiments/README.md#path-4-training-on-more-sensodat-collections)):
  o SensoDat tem mais 34 coleções com as configurações da competição (fato
  18). O modelo logístico do `speed_hazard` não ganha nada com elas: −0,8 a
  −1,2 ponto com as linhas de hazard delas; só um modelo de velocidade ajustado
  com mais estradas ajuda (+0,37 ponto, melhor em 4 de 5 seeds). O gradient
  boosting ganha. Treinado só com as estradas Frenetic, nunca com as nossas,
  um modelo acerta 76,4 % das decisões (+3,0 pontos, nas 5 seeds). Com 63
  folhas, o contexto da estrada, ensembles e o limiar `rate`: até 78,5 %
  (+5,1, nas 5 seeds), AUC de 0,838–0,840. A distância mediana cai de 6,6
  para 3,0 pontos, e 47–60 % dos testes com falha são respondidos a até ±10,
  em vez de 32 %.
* **O que mais aprendemos:** uma coleção do mesmo gerador ordena as nossas
  estradas tão bem quanto as nossas próprias estradas de treino; as estradas
  do AmbieGen custam um pouco; as nossas estradas não acrescentam nada ao
  modelo pré-treinado, então o `Initialize` só precisa escolher o limiar; o
  simulador concorda consigo mesmo em 95,3 % das vezes (fato 19); o modelo de
  velocidade com gradient boosting do Caminho 7 é pior aqui.
* **Ressalva:** escolhemos entre cerca de 45 pares de modelo e regra de limiar
  nos mesmos folds, então espere cerca de 78 % em estradas novas desse tipo.

#### Caminho 2: um diagnóstico dos extremos do desvio (feito: parado)

* **Resultado** (tabelas em
  [experiments/README.md](../experiments/README.md#path-2-probe-the-cars-margin-to-the-lane-edge-learned-from-path-4s-roads)):
  com as 18.168 estradas Frenetic do Caminho 4, a menor margem do carro até a
  borda da faixa nos próximos 10 pontos é aprendível (R² 0,73 em estradas
  separadas), e a menor margem prevista de uma estrada, sozinha, ordena as
  falhas com AUC 0,757 (`speed_hazard`: 0,766). Como três entradas a mais dos
  modelos do Caminho 4, ela dá a um modelo +0,002 de AUC e +0,3 a +0,7 ponto
  de decisões certas, mas ao ensemble de 8 modelos −0,006 de AUC e até −0,9
  ponto.
* **Decisão:** parado. A barra era +0,01 de AUC.

#### Primeiro passo do Caminho 5: o limiar de passa/falha (feito)

* **Resultado** (5 seeds × 5 folds; tabelas em
  [experiments/README.md](../experiments/README.md#path-5-first-step-the-passfail-threshold)):
  o `speed_hazard` agora prevê uma falha onde as estradas de treino falham
  metade das vezes, por uma calibração logística dos resultados delas pela
  P(falha). +0,53 ponto de decisões certas no limiar OOB 0,5 (72,91 % →
  73,44 %) e +0,32 no 0,25 (81,36 % → 81,69 %), melhor em 4 de 5 seeds em
  cada um, com 8 alarmes falsos a menos por seed no 0,5. Testes com falha a
  até ±10: −0,3 ponto no 0,5, +0,1 no 0,25.
* **O que mais tentamos:** um 0,5 fixo ganha o mesmo no 0,5, mas perde 0,8
  ponto no 0,25, onde a P(falha) fica baixa demais. Ajustar com a P(falha)
  fora do fold não ganha nada, e precisa de mais 5 treinos. No `curve_danger`
  toda regra nova perde no 0,5, então ele fica com o limiar ajustado.
* **Ressalvas:** escolhemos a calibração entre quatro regras, depois de uma
  primeira rodada. No limiar OOB 0,5 ela responde quase como o 0,5 fixo que
  planejamos antes. O avaliador oficial pontua as próprias estradas de treino,
  então ali o limiar ajustado ganha por construção: 75,1 % em vez de 75,4 %.
* **Custo:** um ajuste logístico com dois parâmetros no `Initialize`, cerca de
  0,3 ms.

#### Caminho 7: um perfil físico de velocidade no modelo de velocidade (feito: não entregue)

* **Resultado** (5 seeds × 5 folds; tabelas em
  [experiments/README.md](../experiments/README.md#path-7-a-physics-speed-profile-in-the-speed-model)):
  o perfil deixa o modelo de velocidade em numpy tão preciso quanto o gradient
  boosting (R² 0,817 → 0,848; gradient boosting 0,846), e o AUC sobe 0,007 nas
  5 seeds. As decisões certas não sobem: −0,07 ponto, melhor em 3 de 5 seeds,
  com o limiar ajustado como antes do Caminho 5 (7 falhas a mais encontradas
  por seed, com 8 alarmes falsos a mais); −0,05 ponto, melhor em 2 de 5
  seeds, com o limiar calibrado.
* **Decisão:** não entregue, porque a regra que fixamos antes (decisões certas
  subindo em pelo menos 4 de 5 seeds) falha. O `physics_profile.py` fica,
  testado, atrás de `SpeedModel(physics=True)`.
* **O que aprendemos:** bem ajustado, o perfil sozinho explica 80 % da
  variância da velocidade (a busca grosseira do diagnóstico: 31 %). O R² da
  velocidade não prevê o ganho nas decisões: o gradient boosting tem o mesmo R²
  e faz mais decisões certas (+0,53 ponto; descartado depois do Caminho 4,
  veja a ordem dos passos).

#### Caminho 6: falhas na largada da estrada (feito)

* **Resultado** (5 seeds × 5 folds; tabelas em
  [experiments/README.md](../experiments/README.md#path-6-failures-at-the-road-start)):
  +0,85 ponto de decisões certas (72,06 % → 72,91 %, melhor em 4 de 5 seeds),
  AUC 0,753 → 0,766, testes com falha respondidos a até ±10 pontos
  28,2 % → 32,6 % (nas 5 seeds), e as 10 falhas na largada encontradas.
  Avaliador oficial: 74,2 % → 75,4 %.
* **O que foi entregue** ([`road_start.py`](../tool/src/sdc_minimizer/road_start.py)):
  * uma checagem antes do modelo de hazard, no `curve_danger` e portanto no
    `speed_hazard`: se a posição de largada do carro está fora do polígono da
    faixa do avaliador, responder o ponto da estrada mais próximo dela. Ela não
    precisa de modelo nem de `Initialize`, e marca as mesmas 5 estradas para
    qualquer largada de 2,3 a 5 m depois do início da estrada. O modelo de
    hazard não aprende mais com essas estradas.
  * a entrada R do `speed_hazard`: 1 no ponto 0 da estrada quando uma parte
    posterior da estrada passa a menos de 5 m do ponto 5 m atrás da largada. 13
    estradas fazem isso; em 6 delas o carro rola para trás, para fora do início
    da estrada. O modelo de hazard aprende com que frequência isso acontece a
    partir do `Initialize`.
* **Estimativa honesta:** definimos a entrada R depois de olhar os dados. Com as
  duas distâncias escolhidas dentro de cada fold de treino, o ganho é de +0,83
  ponto, não +0,85. A regra mais grosseira do diagnóstico, "volta a menos de
  10 m", custa decisões certas: ela sobe a P(falha) de 9 estradas que passam.
* **No limiar 0,25:** a checagem marca as mesmas 5 estradas, e as mesmas 10
  falhas acontecem na largada. As decisões certas não mudam (+0,19 ponto,
  ruído); os testes com falha respondidos a até ±10 sobem 2,1 pontos, nas 5
  seeds.
* **Custo:** 0,13 ms por resposta para a checagem (o polígono da faixa só é
  construído para os 4 % de estradas que voltam perto da largada) e 0,05 ms
  para a entrada R.
* **Fica em aberto:** por que o carro rola para trás. O efeito do polígono é a
  geometria do próprio avaliador, então vale em qualquer conjunto de dados que o
  avaliador pontuar. O rolar para trás pode ser específico do BeamNG; a entrada
  R deixa o `Initialize` decidir o quanto isso importa.

#### Caminho 1: entradas por ponto melhores para o modelo de hazard (feito: `speed_hazard`)

* **Resultado** (5 seeds × 5 folds, todas as tabelas em
  [experiments/README.md](../experiments/README.md)): +1,4 ponto de decisões
  certas (70,7 % → 72,1 %), AUC 0,725 → 0,753, distância mediana 11 → 7 pontos
  em todas as seeds, recall 33 % → 42 % com a mesma precisão (65 %). No limiar
  0,25 também: +0,5 ponto, distância mediana 13 → 9,4.
* **O que funcionou:** a velocidade prevista e a exigência da curva (S), a
  velocidade de entrada contra o raio da curva (E), e o quão rápido a curvatura
  muda (C).
* **Continuação:** o Caminho 7 tentou o caminho em numpy para o que o modelo
  de velocidade com gradient boosting deu, e não chegou lá (veja o Caminho 7
  acima).

### O que já tentamos (não repetir)

Tudo isto passou por validação cruzada no SensoDat:

| Ideia | Resultado |
|---|---|
| Ajustar para acerto exato | Sempre responde `-1`: nenhum ganho sobre o `never_fails`. |
| "O carro sai no fim do arco" (ponto tangente de saída) como feature | Sem ganho: AUC 0,722 → 0,717, ±10 37,5 % → 38,8 % (ruído). A saída fica uns 12 pontos antes do fim do arco. |
| Gradient boosting com resumos por estrada (número de curvas, menor raio, giro total, retas, curvas em S) | **Pior** que o `curve_danger`: 65,2 % contra 70,9 % de decisões certas, AUC 0,63 contra 0,73. Os resumos perdem *onde* está o perigo. |
| Exigência de curva prevista (velocidade prevista² × curvatura) como uma pontuação por estrada | Sem sinal: AUC 0,52. O piloto automático desacelera para as curvas, então a exigência planejada é parecida em toda estrada. Como entrada por ponto no modelo de hazard ela ajuda (Caminho 1). |
| Pico do desvio lateral previsto | Sem sinal: AUC 0,54. O modelo aprende o desvio *típico* do carro; as falhas são os extremos raros. |
| Caminho 1: desvio lateral previsto como entradas do hazard (desvio, margens até as bordas da faixa, deriva), com três modelos de desvio | Sem ganho no limiar 0,5: −0,1 a +0,3 ponto de decisões certas além das entradas de velocidade (ruído), AUC igual; −1,5 ponto com um modelo de desvio em gradient boosting treinado in-sample (ele decora as estradas de treino). Em 0,25 ele encurta a distância mediana em 2 pontos, mas custa 0,6 ponto de decisões certas. |
| Caminho 1: cross-fitting das entradas de velocidade das estradas de treino | Desnecessário: entradas in-sample dão o mesmo resultado, com cinco treinos a menos no `Initialize`. |
| Quase-saídas: P(falha) aprendida com rótulos no limiar OOB 0,25 ou 0,1, sozinha ou somada à pontuação de 0,5 | **Pior:** AUC 0,65 e 0,58 sozinhas; 0,71 somada à pontuação de 0,5, contra 0,75 da pontuação de 0,5 sozinha. |
| Caminho 6: uma entrada para estradas que voltam a menos de 10 m da largada (pontos 0–10 da estrada contra os pontos 40 em diante) | **Pior** que a checagem da largada sozinha: −0,9 ponto de decisões certas. Ela sobe a P(falha) das 17 estradas assim, e 9 delas passam. A entrada R, mais estreita (estradas que passam logo atrás da largada), é a que foi entregue. |
| Caminho 7: um perfil físico de velocidade como entrada a mais do modelo de velocidade | Velocidade (R² 0,817 → 0,848) e AUC (+0,007, nas 5 seeds) melhores, mas nenhuma decisão certa a mais: −0,07 ponto, melhor em 3 de 5 seeds. Ajustado só nas estradas de treino, ou sem reajuste, dá o mesmo. Fica no código, desligado por padrão. |
| Caminho 5: um limiar fixo, P(falha) ≥ 0,5 | +0,60 ponto no limiar OOB 0,5, mas −0,81 no 0,25, onde a P(falha) fica baixa demais. O limiar calibrado, que foi entregue, ganha nos dois. No `curve_danger`: −0,90 no 0,5. |
| Caminho 5: o limiar ajustado com a P(falha) fora do fold (mais 5 treinos no `Initialize`) | Nenhum ganho: −0,09 ponto no 0,5, −0,25 no 0,25. O limiar dele varia ainda mais que o ajustado no próprio treino. |
| Caminho 4: o modelo de hazard logístico com as linhas de hazard de 9 ou 34 coleções a mais, com ou sem um intercepto por coleção | **Pior:** −0,8 a −1,2 ponto, nas 5 seeds; AUC +0,005 no máximo. Só o modelo de velocidade maior ajuda (+0,37). |
| Caminho 4: gradient boosting só com as nossas 693 estradas de treino | Ordena melhor (AUC +0,017), mas decide pior: −0,9 ponto. |
| Caminho 4: estradas do AmbieGen no treino do modelo com boosting | Um pouco pior que as estradas Frenetic sozinhas (AUC 0,826 ou 0,821 contra 0,829). |
| Caminho 4: as nossas estradas de treino somadas às do modelo pré-treinado, ou uma recalibração do logit dele nelas | Nenhum ganho sobre o modelo que nunca as vê. |
| Caminho 4: um modelo de velocidade com gradient boosting (8.502 estradas) para o modelo de hazard com boosting | **Pior:** AUC 0,822 contra 0,837 com os splines. |
| Caminho 4: uma regra de limiar melhor | Não é aí que está a lacuna: o melhor limiar único, escolhido em todas as estradas de teste, dá aos modelos com boosting no máximo 78,8 %. |
| Diagnóstico do Caminho 2: a margem prevista até a borda da faixa como entradas do hazard | +0,002 de AUC para um modelo com boosting, −0,006 para o ensemble de 8 modelos. Parado. |
| Caminho 8: a rede sem as entradas de curva feitas à mão (só a curvatura com sinal, a dinâmica da curvatura, a velocidade e o contexto da estrada) | **Pior** nas estradas Frenetic separadas: AUC 0,884 contra 0,891. |
| Caminho 8: mais 5 redes do mesmo tipo (outra divisão dos grupos) | AUC +0,001 nas nossas estradas; quase as mesmas decisões certas. |
| Caminho 8: um limiar fixo de 0,5 para as redes | **Pior:** 77,7–78,5 %, contra 79–80 % com as regras. As redes aprendem em estradas que falham menos que as nossas. |
| Caminho 8: na média com o ensemble do Caminho 4, no peso que as estradas Frenetic escolhem (0,9) | Nenhum ganho nas nossas estradas: 79,12 % contra 79,15 % das redes sozinhas (0,8 dá 80,02 %, mas só as nossas estradas o escolhem). Entregue sozinha. |
| Caminho 8: o ponto mais provável, ou o ponto de melhor pontuação esperada 1 / (1 + distância / c), em vez da mediana | Nenhum ganho: as pontuações mudam menos de 0,01 (fato 25). |
| Caminho 8 na imagem: a GELU pela aproximação com tanh, ou por uma tabela de consulta | A forma com tanh é mais rápida, mas mexe nos logits em 2,4e-3; a tabela não é mais rápida. A imagem fica com a GELU exata. |
| Caminho 9: sete regras de limiar em vez do `calibrated` (`tuned`, a taxa de falhas, a inclinação Frenetic, um piso de falhas invisíveis, um prior na calibração Frenetic, suavização, bagging) | Nenhum ganho onde conta: +0,06 ponto no máximo em 20 campanhas Frenetic. Nas nossas estradas, algumas chegam a 79,7 %, ajustando-se a uma faixa ruidosa (fato 27). |
| Caminho 9: uma recalibração do hazard das redes em cada ponto, `sigmoid(a + b logit)`, nas estradas de treino | **Pior:** 78,86 % contra 79,21 % (10 seeds). |
| Caminho 9: o logit das redes como mais uma entrada do `speed_hazard` | **Pior:** 78,64 %; muda cerca de 73 decisões por seed, mais delas para pior. |
| Caminho 9: a combinação do `conv_stack` treinada na P(falha) do `speed_hazard` fora da amostra (5 folds internos) | **Pior** que dentro da amostra: 79,91 % e 79,79 % nas seeds 42 e 43, contra 80,25 % e 80,02 %, com 5 vezes mais treinos. |

**Lição:** a estrutura de hazard por ponto do `curve_danger` é a espinha dorsal
certa. Entradas por ponto melhores valeram a pena quando vieram do que o carro
*faz em média e de forma previsível* (a velocidade). Para a posição lateral, os
ganhos só podem vir de modelar os **extremos** do comportamento do carro, não a
média, e quase-saídas não são simplesmente falhas pequenas. O Caminho 4
acrescenta: o maior ganho veio de **mais estradas com um modelo flexível**,
não de entradas novas; e com 18.000 estradas até os extremos do desvio são
aprendíveis, mas o modelo de hazard com boosting já sabe o que eles dizem.
O Caminho 8 acrescenta: um modelo que lê a estrada inteira ordena melhor que
mais entradas para um modelo ponto a ponto, e quando a ordenação chega lá, o
limiar parece ser o limite. O Caminho 9 acrescenta: não é (fato 27); o que um
modelo treinado em outro lugar deixa passar numa campanha nova, um modelo
pequeno dessa campanha pode corrigir (fato 28).

### Plano sugerido até 15 de janeiro de 2027

| Semana | Foco |
|---|---|
| 13 dez | **Feito:** a base (PRs #1–#3); Caminho 1, entregue como `speed_hazard` (PR #4). Diagnósticos para os próximos passos. |
| 14–20 dez | **Feito:** `speed_hazard` como padrão da imagem; Caminho 6 (largada); Caminho 7 (perfil físico de velocidade, não entregue); primeiro passo do Caminho 5, o limiar (PRs #6 e #5); o Caminho 4 e o diagnóstico do Caminho 2 (experimentos, PR #8); o nome, CurveCut, a imagem no ghcr.io (`v1.0.1`), a licença (GPL-3.0-or-later) e os autores no README (17 dez); o Caminho 8 (experimentos, PR #9, 17 dez); o que os organizadores disseram no fórum; o `conv_hazard`, o Caminho 8 entregue como padrão da imagem (PR #10, 19 dez); o Caminho 9 e o `conv_stack`, padrão da imagem a partir da `v1.2.0` (PR #11, 20 dez), que chega aos 80 %; o avaliador oficial nas duas imagens (20 dez); a tag `v1.2.0`, a imagem publicada checada offline e com o avaliador oficial, e a submissão, o pull request #69 no repositório da competição (20 dez). **Próximo:** o artigo da ferramenta. |
| 21–27 dez | O primeiro rascunho do artigo da ferramenta, começado em 20 dez em `docs/paper/` (cerca de 2,5 páginas; os artigos dos participantes de 2025 e 2026 têm 2) (a submissão foi feita em 20 dez, e o escopo continua fechado nos 80 %). Se der tempo: as redes no limiar OOB 0,25. |
| 28 dez – 3 jan | O artigo da ferramenta (prazo 20 fev). Só se o escopo for reaberto: as redes em 0,25, depois o Caminho 3. |
| 4–10 jan | O artigo da ferramenta. Uma última rodada oficial na imagem publicada. |
| 11–15 jan | Se algo mudou: uma tag nova e o pull request #69 atualizado (a última versão antes do prazo é a avaliada). |

Depois da submissão, os mesmos números e lições alimentam o artigo da
ferramenta (20 fev).

---

## 5. Reproduzir os números desta página

```bash
make sensodat-up                                  # uma vez: dados no MongoDB + cache local
make eval-local STRATEGY=conv_stack               # validação cruzada com 5 folds; também never_fails, random_point, max_curvature, curve_danger, speed_hazard, conv_hazard
make eval-local STRATEGY=speed_hazard ARGS="--oob-threshold 0.25"
make docker-build && make docker-run              # a estratégia padrão da imagem é o conv_stack
make eval-official                                # segundo terminal: o avaliador oficial
make verify-ground-truth                          # nossos rótulos contra os do avaliador
make test && make lint
uv run python experiments/path1_hazard_inputs.py --part hazard   # Caminho 1, cerca de 5 minutos
uv run python experiments/path6_road_start.py                    # Caminho 6, cerca de 15 minutos
uv run --with scikit-learn python experiments/path7_physics_speed.py --part hazard   # Caminho 7, cerca de 15 minutos
uv run python experiments/path5_threshold.py --part cv           # o limiar do Caminho 5, cerca de 20 minutos
uv run python experiments/path4_more_data.py --part fetch        # Caminho 4: uma vez, 12,9 GB; depois --part overlap, transfer, cv
uv run --with scikit-learn python experiments/path4_more_data.py --part boost   # os modelos com boosting do Caminho 4, cerca de 10 minutos
uv run --with scikit-learn python experiments/path2_margins.py   # o diagnóstico do Caminho 2, cerca de 20 minutos
uv run --with scikit-learn python experiments/path8_sequence_model.py --part inputs   # Caminho 8; depois --part train (--with torch), blend, evaluate, answers, export
uv run python experiments/path9_campaign_stack.py --part rules   # Caminho 9, 2 minutos; depois --part stack, campaigns
uv run python experiments/next_steps_probes.py --part records    # depois --part mistakes, road-start, learning-curve, ...
```

Os Caminhos 1, 2 (diagnóstico), 4, 5, 6, 7, 8 e 9 e os diagnósticos dos próximos
passos estão em `experiments/`, com todos os comandos e tabelas em
[experiments/README.md](../experiments/README.md).
Os diagnósticos mais antigos por trás dos fatos 2–7 e das primeiras linhas de
"O que já tentamos" (ponto de saída, features de arco, boosting por estrada,
exigência de curva, desvio lateral) foram scripts avulsos e ainda não estão no
repositório.
