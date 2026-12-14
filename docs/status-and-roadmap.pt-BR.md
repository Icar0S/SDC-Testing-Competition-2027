# Status e roadmap

*In English: [status-and-roadmap.md](status-and-roadmap.md). As duas versões
dizem a mesma coisa; atualize as duas juntas.*

*Última atualização: 2026-12-14, com os resultados do Caminho 1 e novos
diagnósticos dos erros do `speed_hazard` (branch `feat/hazard-inputs`). Salvo
indicação, os números são do SensoDat `campaign_11_frenetic` com o limiar OOB
padrão de 0.5.*

Esta página responde a três perguntas: o que estamos construindo, onde estamos,
e quais próximos passos podem nos levar mais perto da melhor ferramenta
possível.

## Em resumo

* **Agora:** o `speed_hazard` acerta **72,1 %** das decisões de passa/falha
  (sempre `-1`: 65,5 %). Nas falhas que ele encontra, a resposta fica a uma
  mediana de **7 pontos da estrada** do ponto verdadeiro. A imagem Docker ainda
  usa por padrão o `max_curvature`, que acerta só 43,1 %.
* **A lacuna está na decisão de passa/falha.** Das 242 decisões erradas a cada
  866 testes, 174 são falhas que deixamos passar. Um terço delas parece segura
  para o modelo (P(falha) abaixo de 0,25).
* **Melhores próximos passos, em ordem** (detalhes na
  [seção 4](#4-próximos-passos)):
  1. tornar o `speed_hazard` o padrão da imagem (minutos, depois do OK da
     equipe);
  2. **novo:** tratar as falhas na largada da estrada (cerca de um dia: +0,4
     ponto de decisões certas; testes com falha respondidos a até ±10 pontos:
     28,2 % → 32,5 %);
  3. colocar um perfil físico de velocidade no modelo de velocidade (1–2 dias:
     tão preciso quanto o gradient boosting, sem a dependência dele);
  4. mais dados de treino, se o SensoDat tiver coleções com as mesmas
     configurações (o AUC ainda sobe cerca de 0,015 cada vez que os dados
     dobram);
  5. um limiar de decisão mais estável, e as outras checagens de robustez,
     antes do congelamento.
* **Rebaixado:** o Caminho 2 (extremos do desvio lateral). A versão mais barata
  dele falhou, então agora ele é um diagnóstico de um dia, depois dos passos
  acima.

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
índice observado e o estimado de cada teste.

**Nossa leitura (decisão da equipe, veja [competition-rules.md](competition-rules.md)):**
o repositório oficial é nossa única fonte, e não perguntamos aos organizadores.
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
| Tempo de inicialização | `speed_hazard`: 4,5 s para treinar em 866 testes, mais 0,9 s para recebê-los (rodada do avaliador oficial) | **Bom.** Não é onde a competição se decide agora. Manter abaixo de uns 10 s. |
| Tempo de minimização | `speed_hazard`: 1,2 ms por estrada na ferramenta (`curve_danger`: 0,3 ms); cerca de 8 ms com o avaliador, o MongoDB e o Docker | **Bom.** Um pouco acima da nossa meta de 1 ms; o tempo de ida e volta do próprio avaliador domina. |
| Acurácia | `speed_hazard`: **72,1 %** de decisões certas de passa/falha em 5 seeds (65,5 % para sempre `-1`, 70,7 % para o `curve_danger`); **7 pontos da estrada** de distância mediana nas falhas encontradas (11 no `curve_danger`) | **Ainda é aqui o trabalho.** O Caminho 1 levou a distância até a meta; agora a lacuna são as decisões de passa/falha. |

### O que está construído

* **A ferramenta** (`tool/`): um servidor gRPC em Docker que implementa o
  `interface_2027.proto` oficial sem mudanças.
  * Funciona sem internet e roda como usuário sem privilégios de root.
  * Nunca quebra com uma entrada ruim: sempre responde `-1` ou um índice válido.
  * Funciona mesmo se o `Initialize` nunca for chamado.
* **O avaliador oficial** roda de ponta a ponta contra a nossa imagem: `name`,
  `initialize`, `minimize --evaluation`.
* **Nossa ground truth** reproduz exatamente os rótulos do avaliador, nos 866
  testes, nos limiares 0.5 e 0.25 (`make verify-ground-truth`).
* **Um ambiente de avaliação** com três níveis:
  * `make eval-local`: no próprio processo, validação cruzada com 5 folds;
  * `make eval-grpc`: via gRPC, como o avaliador;
  * `make eval-official`: o avaliador de verdade.
* **CI no GitHub Actions** roda lint, testes, checagem de stubs e lock
  atualizados, a checagem offline do Docker e uma checagem semanal contra o
  repositório oficial.
* **Cinco estratégias**, escolhidas com `SDC_STRATEGY` (tabela abaixo).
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
| `curve_danger` | modelo de hazard por ponto, a partir da forma da curva | 70,6 % | 11 pontos | 150 (97) | 59,6 % |
| **`speed_hazard`** | `curve_danger` + dinâmica da curvatura + a velocidade prevista do carro em cada curva | **73,1 %** | **7 pontos** | 188 (127) | 58,7 % |

Estes números são da seed 42, que é uma seed boa para o `speed_hazard`. Em 5
seeds, o `speed_hazard` acerta 72,1 % das decisões contra 70,7 % do
`curve_danger`, e a distância mediana dele é 7 pontos em todas as seeds.

O avaliador oficial treina e testa nos mesmos 866 testes, então os números dele
são um pouco otimistas:

| Avaliador oficial | Decisões certas | Distância mediana | Falhas previstas (reais) |
|---|---|---|---|
| `curve_danger` | 72,2 % | 10 pontos | 142 (100) |
| `speed_hazard` | **74,2 %** | **7 pontos** | 162 (119) |

**Como o `curve_danger` funciona:**
1. Divide a estrada em curvas (raio abaixo de 60 m).
2. Descreve cada ponto da estrada pela sua curva: o quanto é fechada, entrada e
   saída, ângulo da curva, comprimento da reta antes dela, curvas em S e classe
   de raio.
3. Um modelo logístico de **hazard** dá a chance de o carro sair da faixa pela
   primeira vez em cada ponto.
4. Dos hazards saem a P(falha) e a distribuição do ponto de saída.
5. Ele prevê uma falha quando a P(falha) chega a um limiar ajustado para
   maximizar as decisões certas (0,55 no SensoDat). Aí responde a **mediana** da
   distribuição do ponto de saída, a resposta com a menor distância esperada.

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
3. Todo o resto é o `curve_danger`. Sem `Initialize`, ele *é* o `curve_danger`
   com o modelo embutido.

> **Ainda não é o padrão da imagem.** A imagem Docker ainda usa por padrão o
> `max_curvature`, que acerta **menos** que sempre `-1`. Veja
> [Pendências](#pendências-antes-da-submissão).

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
| 12 | **10 das 299 falhas acontecem na largada da estrada** (pontos 0–2), em começos retos. As 10 estradas voltam a passar a menos de 10 m do próprio início mais adiante. Em 4 delas, o polígono da faixa do avaliador já coloca a primeira posição gravada do carro fora da faixa. Nas outras 6, o carro anda para trás e passa do primeiro ponto da estrada em 2–4 s. Outras cinco estradas têm os mesmos 30 primeiros pontos que algumas dessas, mas não voltam ao início: as cinco passam. | diagnósticos: `road-start`, `twins` |
| 13 | **Não há duas estradas iguais.** Para cada estrada, a outra estrada mais parecida difere em curvatura em uns 0,02 1/m ou mais em algum ponto (mediana de 0,037 1/m). Então o SensoDat não permite medir a aleatoriedade do próprio simulador. | diagnóstico: `twins` |
| 14 | **O modelo ainda aprende com mais dados.** Com 173, 346, 520 e 693 estradas de treino, o AUC fica em 0,722, 0,739, 0,748 e 0,753: cerca de +0,015 cada vez que os dados dobram. | diagnóstico: `learning-curve` |
| 15 | **Quase-saídas são outro tipo de evento.** A P(falha) aprendida com os rótulos no limiar 0,25 ou 0,1 ordena as falhas de 0,5 pior do que os próprios rótulos de 0,5 (AUC 0,65 e 0,58, contra 0,75). | diagnóstico: `near-miss` |
| 16 | Um perfil físico simples de velocidade (um limite de velocidade pela curvatura, frenagem antes das curvas, aceleração depois delas) é fraco sozinho (R² 0,31). Mas, como uma entrada a mais, ele leva o modelo de velocidade em numpy de 0,816 para 0,842, perto do gradient boosting (0,847). | diagnóstico: `physics-speed` |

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

#### Checagens automáticas: 130 testes unitários (`make test`, cerca de 15 s)

| Arquivo | Testes | O que protege |
|---|---|---|
| `test_geometry.py` | 8 | a faixa fica à direita; fração e limiar de OOB (estritamente maior que); empates de ponto mais próximo; sinal e valor da curvatura |
| `test_ground_truth.py` | 10 | as regras do rótulo: carro dentro da faixa passa, ponto de saída conhecido, saídas pela esquerda e pela direita, só o primeiro OOB, o caso do início da estrada, desvio gradual em 0,5 e 0,25, rótulos válidos no SensoDat |
| `test_server.py` | 39 | o contrato gRPC de cada estratégia: `Name`, `Minimize` sem `Initialize`, streams e estradas vazias, um `fit` que falha (responde `ok=false` e continua servindo), um `predict` que falha (responde `-1`), respostas fora do intervalo corrigidas, mensagens grandes |
| `test_strategies.py` | 31 | o registro; toda estratégia responde um índice válido, treinada ou não; a lógica de limiar e de mediana do `max_curvature` e do `curve_danger`; o `speed_hazard` é igual ao `curve_danger` sem trajetórias e aprende com trajetórias completas |
| `test_speed_model.py` | 6 | o modelo spline faz curvas onde uma reta não faz; as estatísticas de janela ficam dentro da estrada; as amostras de velocidade param no primeiro OOB; o modelo aprende que o carro desacelera nas curvas |
| `test_config_and_cli.py` | 12 | os padrões batem com a competição; variáveis de ambiente e flags; erros amigáveis; a autochecagem no próprio processo |
| `test_metrics.py` | 7 | cada métrica num exemplo calculado à mão; casos de borda; CSV; leitura da saída do avaliador oficial |
| `test_converters.py` | 6 | conversão proto ↔ domínio, arredondamento float32, ordem dos pontos |
| `test_dataset.py` | 6 | mapeamento dos documentos do MongoDB, ida e volta do cache, divisões da validação cruzada |
| `test_repository.py` | 5 | cópia da licença em `tool/`, o `.proto` copiado bate com o oficial, os stubs importam, dependências de execução fixadas e travadas, nada de MongoDB no caminho do servidor |

#### Checagens de ponta a ponta

| Comando | O que prova |
|---|---|
| `make selfcheck` | o servidor responde `Name`, `Minimize` antes e depois do `Initialize`, e uma estrada vazia, no próprio processo |
| `make docker-check-offline` | a imagem funciona com `--network none`; as chamadas gRPC de dentro do container funcionam |
| `make verify-ground-truth` | nossos rótulos são iguais aos do avaliador em todos os testes |
| `make eval-official` | o avaliador de verdade completa `name`, `initialize`, `minimize --evaluation` contra a imagem rodando |
| CI | tudo acima que não precisa do conjunto de dados, a cada push |

### Pendências antes da submissão

| Item | Por que importa | Esforço |
|---|---|---|
| Tornar a estratégia final o padrão da imagem (`DEFAULT_STRATEGY` em `config.py` e `SDC_STRATEGY` em `tool/Dockerfile`) | a imagem hoje usa por padrão o `max_curvature`: 43,1 %, abaixo de sempre `-1`. O `speed_hazard` é o melhor candidato. | minutos |
| Publicar uma imagem pronta num registry e colocar o link no `tool/README.md` | exigido pelas regras de submissão | uma hora |
| Nome final da ferramenta (`TOOL_NAME` em `config.py`) | aparece no avaliador | minutos |
| Decisão de licença (a nossa é MIT, a do repositório oficial é GPL-3.0) e nomes da equipe no README | submissão e artigo | equipe |
| Atualizar a descrição do PR #2 no GitHub | já foi mergeado, mas a descrição ainda diz que a estratégia sempre responde `-1` (cosmético) | minutos |

---

## 3. Até onde dá para ir? Sobre os "99 %"

"99 % de eficiência" pode significar três coisas diferentes, e os dados limitam
cada uma de um jeito:

| Significado | Onde estamos | Limite conhecido |
|---|---|---|
| 99 % de decisões certas de passa/falha | 72,1 % | **Desconhecido.** Depende de quanto do resultado a forma da estrada decide. O SensoDat não tem execuções repetidas nem duas estradas iguais (fato 13), então não conseguimos medir a aleatoriedade do próprio simulador. Nosso melhor sinal separa as estradas com AUC 0,75, e ele ainda melhora com mais dados (fato 14). |
| 99 % das respostas a poucos pontos | 15,5 % de todos os testes com falha a até ±5 (37 % das falhas que encontramos); distância mediana de 7 nas falhas encontradas | **Possível em princípio a ±2.** O ruído do rótulo (fato 7) é de só 1–3 pontos. O limite é prever o carro, não o rótulo. |
| 99 % de índice exato | 0,7 % nos testes com falha | **Impossível.** O rótulo pula 1–3 pontos entre amostras do carro, então mesmo um modelo perfeito acertaria só em cerca de metade das vezes. |

Então "99 %" é uma direção, não uma meta que alguém consiga atingir. Numa
competição sem ranking, o objetivo prático é chegar **tão perto quanto os dados
permitem**, e mais perto que as outras ferramentas.

**Metas realistas para a submissão, para medir o progresso:**

| Métrica (validação cruzada com 5 folds, 5 seeds) | Antes do Caminho 1 (`curve_danger`) | Agora (`speed_hazard`) | Meta 15 jan |
|---|---|---|---|
| Decisões certas de passa/falha | 70,7 % | 72,1 % | 75 % ou mais |
| AUC de passa/falha | 0,725 | 0,753 | 0,78 ou mais |
| Falhas encontradas (recall) | 33 % | 42 %, precisão de 65 % | 45 % ou mais, com a mesma precisão (cerca de 65 %) |
| Distância mediana, falhas encontradas | 11 pontos | **7 pontos (atingida)** | 7 pontos ou menos |
| Testes com falha respondidos a até ±10 pontos | 15,5 % | 28,2 % | 35 % ou mais |
| Tempo de inicialização / de resposta | 2,7 s / 0,3 ms | 4,5 s / 1,2 ms | menos de 10 s / cerca de 1 ms |

Os ganhos esperados dos passos da seção 4 somam cerca de 73,5–75 % de decisões
certas. Então a meta de 75 % exige que todos os passos funcionem.

---

## 4. Próximos passos

### O que os novos diagnósticos dizem sobre os erros do `speed_hazard`

5 seeds × 5 folds, a cada 866 testes (`next_steps_probes.py --part mistakes`):

| Pergunta | Resposta | O que significa |
|---|---|---|
| Que erros sobram? | 242 decisões erradas: **174 falhas perdidas**, 68 alarmes falsos | A maior parte da lacuna são falhas que o modelo não vê chegando. |
| São casos no limite? | 74 das 242 estão a menos de 0,1 do limiar. Mas 60 das 174 falhas perdidas têm P(falha) abaixo de 0,25. | Uma ordenação melhor vira alguns casos no limite. Um terço das falhas perdidas precisa de informação que as entradas ainda não têm. |
| O limiar está certo? | O limiar ajustado varia de 0,46 a 0,57 entre os folds. Um 0,5 fixo dá 72,6 % (melhor em 4 de 5 seeds, não em todas). Mesmo o melhor limiar escolhido nas próprias estradas de teste dá só 73,0 %. | O limiar custa no máximo 0,9 ponto. Vale deixá-lo mais estável (Caminho 5), mas não esperar mais que isso. |
| As probabilidades são honestas? | Sim, com diferença de cerca de 0,05 na maioria das faixas. A faixa mais alta é confiante demais: 0,82 previsto, 0,72 observado. | Um limiar fixo de 0,5 é um padrão sensato. |
| Quão longe ficam as falhas que encontramos? | 14 % a até ±2 pontos, 37 % a até ±5, 67 % a até ±10, e 17 % a mais de 20 pontos. As respostas saem adiantadas um pouco mais vezes do que atrasadas (56 %). | Os erros longes são quase sempre a curva errada. ±2 é mais ou menos o próprio ruído do rótulo (fato 7). |
| Decisões perfeitas piorariam a distância? | Respondendo toda estrada que falha: distância mediana de 10, 54 % a até ±10. Só as falhas perdidas: mediana de 12. | As falhas que perdemos não são muito mais difíceis de localizar. |
| E se prevíssemos mais falhas? | P(falha) ≥ 0,4 em vez de 0,5: 55 % das falhas encontradas em vez de 43 %, e 34 % dos testes com falha a até ±10 em vez de 29 %, mas 2,2 decisões certas a menos a cada 100 testes. | Uma troca de uma linha, se os organizadores um dia derem mais peso à distância que à decisão. Nossa leitura mantém a decisão em primeiro lugar. |

### Os melhores próximos passos, em ordem

Ordenados pelo ganho esperado em relação ao esforço, com o que já medimos:

| # | Passo | Evidência até agora | Ganho esperado | Esforço | Risco |
|---|---|---|---|---|---|
| 1 | Tornar o `speed_hazard` o padrão da imagem | avaliador oficial: 74,2 % contra 43,1 % do `max_curvature` | a imagem submetida sai de abaixo de sempre `-1` para a nossa melhor | minutos | nenhum (precisa do OK da equipe) |
| 2 | **Caminho 6: falhas na largada da estrada** (novo) | fato 12; regras simples sobre as respostas da validação cruzada (tabela abaixo) | +0,4–0,5 ponto de decisões certas; testes com falha a até ±10: 28,2 % → até 32,5 % | cerca de um dia | baixo |
| 3 | **Caminho 7: um perfil físico de velocidade no modelo de velocidade** | fato 16; um modelo de velocidade com gradient boosting deu +0,9 ponto de decisões certas, nas 5 seeds | +0,5 a +0,9 ponto de decisões certas, só numpy | 1–2 dias | baixo a médio |
| 4 | **Caminho 4: mais dados de treino** | fato 14: +0,015 de AUC cada vez que os dados dobram | cerca de +0,01 de AUC e +1 ponto de decisões certas, se existirem coleções com as mesmas configurações | 2–3 dias, depois de meio dia checando as configurações | médio |
| 5 | **Caminho 5: robustez e um limiar estável** | o limiar custa até 0,9 ponto | +0,3 a +0,5 ponto, e menos surpresas | 1–2 dias | baixo |
| 6 | **Caminho 2: extremos do desvio lateral** | o desvio médio não acrescenta nada (fato 11); quase-saídas ordenam as falhas pior (fato 15) | desconhecido | primeiro um diagnóstico de 1 dia; 3–5 dias se passar | alto |
| 7 | **Caminho 3: um modelo de "onde" dentro da curva que falha** | 17 % das falhas encontradas ficam a mais de 20 pontos; 37 % a até ±5 | mais respostas a até ±5 | 2–3 dias | médio |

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

#### Caminho 6: falhas na largada da estrada (novo, cerca de um dia)

* **O que encontramos** (fato 12): 10 das 299 falhas têm rótulo nos pontos 0–2
  da estrada, e as 10 estradas voltam a passar a menos de 10 m do próprio
  início. Ali acontecem duas coisas diferentes:
  * **O carro começa fora do polígono da faixa** (4 estradas, mais uma com
    rótulo 196, cujo fim passa ao lado do início). Essas estradas voltam a
    passar perto do início (de 0,3 a 6,3 m dele). Ali, o polígono da faixa do
    avaliador (um buffer de um lado só da linha central) não cobre o começo da
    faixa. Nosso
    código de geometria, que é igual ao do avaliador, consegue checar isso sem
    modelo nenhum: a primeira posição gravada do carro fica a 2,3–2,7 m do
    início da estrada e a menos de 0,2 m do centro da faixa em 865 dos 866
    testes.
  * **O carro anda para trás e passa do primeiro ponto da estrada** (6
    estradas). Não sabemos por quê. Só sabemos que a estrada volta perto do
    início mais adiante.
* **Medido com regras simples sobre as respostas da validação cruzada do
  `speed_hazard`** (5 seeds; `next_steps_probes.py --part road-start`):

  | Respostas | Decisões certas | Distância mediana | A até ±5 | A até ±10 | Falhas encontradas |
  |---|---|---|---|---|---|
  | `speed_hazard` | 72,06 % | 7,0 | 15,5 % | 28,2 % | 125 |
  | + "largada fora do polígono da faixa": responder o ponto mais próximo da posição de largada | 72,54 % | 7,0 | 17,2 % | 29,8 % | 129 |
  | + responder também 0 em toda estrada que volta a menos de 10 m do início | 72,42 % | 6,6 | 19,2 % | 32,5 % | 137 |

* **Fazer:**
  * a checagem do polígono na largada, como uma regra antes do modelo de
    hazard;
  * a distância de "volta perto do início" como uma entrada do modelo de hazard
    nos primeiros pontos da estrada, para o modelo aprender com que frequência
    essas estradas falham na largada. A última linha acima mostra o ganho em
    distância; deixar o modelo decidir deve manter também as decisões certas.
  * Escolher os 10 m dentro dos folds de treino, e depois fazer a validação
    cruzada de sempre.
* **Atenção:** as regras foram escolhidas olhando as 866 estradas, então os
  números finais vão ser um pouco menores. O efeito do polígono é a geometria
  do próprio avaliador, então vale em qualquer conjunto de dados que o avaliador
  pontuar. O movimento para trás pode ser específico do BeamNG.

#### Caminho 7: um perfil físico de velocidade no modelo de velocidade (1–2 dias)

* **Ideia:** calcular para cada estrada um perfil clássico de velocidade, como
  fazem as ferramentas de traçado de corrida. Tirar um limite de velocidade da
  curvatura (aceleração lateral). Somar frenagem antes das curvas e aceleração
  na saída delas, partindo do repouso. Entregar isso ao modelo de velocidade
  spline como uma entrada a mais.
* **Por quê:** fato 16. Com ele, o modelo em numpy prevê a velocidade quase tão
  bem quanto o gradient boosting (R² 0,842 contra 0,847). A velocidade do
  gradient boosting deu 0,9 decisão certa a mais a cada 100 testes, nas 5 seeds
  (Caminho 1), com o mesmo AUC e distância mediana de 8 em vez de 7 em 3 das 5
  seeds. Assim chegamos a essa precisão sem colocar o scikit-learn na imagem. O perfil tem parâmetros físicos, então também deve se sair melhor em
  estradas de outros geradores.
* **Medir:** validação cruzada pareada em 5 seeds contra o `speed_hazard`.
  Manter se as decisões certas subirem em pelo menos 4 de 5 seeds e o AUC não
  cair.
* **Começar por:** `--part physics-speed`. O ajuste ali é uma busca por
  coordenadas bem simples; um otimizador melhor e uma janela de suavização
  maior (ela bateu no limite de 15 pontos) devem deixar o perfil mais forte
  sozinho.

#### Caminho 4: mais dados de treino (2–3 dias)

* **Ideia:** o SensoDat tem umas 70 coleções (outros geradores e campanhas).
  Usar as que rodaram com as mesmas configurações do piloto automático (fator
  de risco 1,5, 120 km/h). Colocá-las na imagem como dados extras de treino e
  para o modelo embutido.
* **Por quê:** fato 14. O modelo ainda tem fome de dados: o AUC subiu 0,015 a
  cada vez que os dados dobraram, de 173 para 693 estradas. Dobrar de novo pode
  dar uns 0,01 de AUC e 1 ponto de decisões certas. Curvas de aprendizado
  achatam, então isso é uma estimativa por cima. Os organizadores também vão
  avaliar com "a dataset of test cases for BeamNG", que pode vir de outros
  geradores, então treinar com vários geradores protege contra surpresas.
* **Primeiro, meio dia:** listar as coleções e checar as configurações delas.
  Parar aqui se nenhuma bater.
* **Cuidado:** medir no `campaign_11_frenetic` com validação cruzada, e também
  treinar num gerador e testar em outro. Colocar na imagem pesos treinados ou
  dados de treino, nunca uma consulta de estradas (veja "O que não vamos
  fazer"). Dizer no artigo quais coleções a ferramenta viu.

#### Caminho 5: robustez e estabilidade (1–2 dias, antes do congelamento)

* **O limiar de decisão:** ajustá-lo com a P(falha) fora do fold dentro do
  `Initialize`, ou fixá-lo em 0,5, a regra certa para probabilidades honestas.
  Medir de forma pareada em 5 seeds (o 0,5 fixo ajudou o `speed_hazard` em 4 de
  5 seeds, mas piorou o `curve_danger`).
* **Bagging:** fazer a média dos hazards de vários modelos treinados com
  reamostragens do treino. Isso deixa as decisões perto do limiar mais
  estáveis.
* **Limiar 0,25:** os organizadores podem usá-lo. Checar se o limiar de P(falha)
  ajustado e o modelo embutido continuam se comportando bem
  (`ARGS="--oob-threshold 0.25"`). Em 0,25 as falhas ficam mais cedo na
  estrada, e as quase-saídas se comportam de outro jeito (fato 15), então checar
  lá também a regra da largada (Caminho 6).
* **Sem `Initialize`:** manter os pesos embutidos atualizados, e gerá-los de
  novo com `uv run python -m sdc_minimizer.strategies.curve_danger` depois de
  cada mudança no modelo. O `speed_hazard` não tem um modelo de velocidade
  embutido: sem `Initialize`, ele responde com o modelo embutido do
  `curve_danger`. Os Caminhos 6 e 7 também devem ganhar padrões embutidos.

#### Caminho 2: modelar os extremos do desvio, não a média (agora um diagnóstico)

* **Ideia:** aprender com o quanto o carro chegou perto de sair da faixa em cada
  curva que ele percorreu: a menor margem até a borda da faixa, por curva.
  Milhares de curvas dão esse número, contra só 299 falhas. Passar a margem
  prevista para o modelo de hazard.
* **O que já falhou:** o desvio médio previsto (Caminho 1, fato 11), e a versão
  mais barata desta ideia: rótulos num limiar OOB mais baixo (fato 15). Essas
  quase-saídas acontecem em outros lugares que as falhas de verdade. Com um
  limiar, cada estrada também é cortada na primeira quase-saída; a margem por
  curva mantém a trajetória inteira até a falha de verdade.
* **Diagnóstico primeiro (um dia):** prever a margem por curva em estradas
  novas. Seguir só se a menor margem prevista da estrada, somada à pontuação do
  `speed_hazard`, subir o AUC em pelo menos 0,01.
* **Começar por:** o modelo de desvio e as entradas O em
  `experiments/path1_hazard_inputs.py`.

#### Caminho 3: um modelo dedicado de "onde" dentro da curva que falha (2–3 dias)

* **Ideia:** depois de prever uma falha, escolher o ponto com um segundo modelo
  treinado só com curvas que falharam. Entradas: entrada da curva, ápice, fim do
  arco, raio, velocidade de entrada prevista. O alvo é a distância entre a
  saída e o ápice. Responder a mediana dessa distribuição.
* **Por quê:** a distância mediana já chegou na meta, mas só 37 % das falhas que
  encontramos são respondidas a até ±5 pontos. 17 % ficam a mais de 20 pontos,
  quase sempre na curva errada. Se uma tolerância de poucos pontos fosse
  anunciada, isso passaria a importar.
* **Medir:** a até ±5 e ±10 nas falhas encontradas, e a distância mediana.

#### Caminho 1: entradas por ponto melhores para o modelo de hazard (feito: `speed_hazard`)

* **Resultado** (5 seeds × 5 folds, todas as tabelas em
  [experiments/README.md](../experiments/README.md)): +1,4 ponto de decisões
  certas (70,7 % → 72,1 %), AUC 0,725 → 0,753, distância mediana 11 → 7 pontos
  em todas as seeds, recall 33 % → 42 % com a mesma precisão (65 %). No limiar
  0,25 também: +0,5 ponto, distância mediana 13 → 9,4.
* **O que funcionou:** a velocidade prevista e a exigência da curva (S), a
  velocidade de entrada contra o raio da curva (E), e o quão rápido a curvatura
  muda (C).
* **Continuação:** o Caminho 7 é o caminho em numpy para o que o modelo de
  velocidade com gradient boosting deu. O gradient boosting fica de reserva se o
  Caminho 7 não chegar lá.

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

**Lição:** a estrutura de hazard por ponto do `curve_danger` é a espinha dorsal
certa. Entradas por ponto melhores valeram a pena quando vieram do que o carro
*faz em média e de forma previsível* (a velocidade). Para a posição lateral, os
ganhos só podem vir de modelar os **extremos** do comportamento do carro, não a
média, e quase-saídas não são simplesmente falhas pequenas.

### Plano sugerido até 15 de janeiro de 2027

| Semana | Foco |
|---|---|
| 13 dez | **Feito:** Caminho 1, entregue como `speed_hazard`. Diagnósticos para os próximos passos. |
| 14–20 dez | Padrão da imagem (`speed_hazard`, depois da revisão). Caminho 6 (largada). Caminho 7 (perfil físico de velocidade). |
| 21–27 dez | Caminho 4: primeiro a checagem das configurações, depois o treino com as coleções extras, se alguma bater. |
| 28 dez – 3 jan | Caminho 5 (limiar, bagging, 0,25, pesos embutidos). Diagnóstico do Caminho 2 (um dia): seguir ou parar. |
| 4–10 jan | Caminho 3 se der tempo. Congelamento das features, gerar de novo os pesos embutidos, validação cruzada final e rodada oficial. |
| 11–15 jan | Submissão: nome final, imagem pronta, checagem offline, pull request no repositório da competição. |

Depois da submissão, os mesmos números e lições alimentam o artigo da
ferramenta (20 fev).

---

## 5. Reproduzir os números desta página

```bash
make sensodat-up                                  # uma vez: dados no MongoDB + cache local
make eval-local STRATEGY=speed_hazard             # validação cruzada com 5 folds; também never_fails, random_point, max_curvature, curve_danger
make eval-local STRATEGY=speed_hazard ARGS="--oob-threshold 0.25"
make docker-build && make docker-run STRATEGY=speed_hazard
make eval-official                                # segundo terminal: o avaliador oficial
make verify-ground-truth                          # nossos rótulos contra os do avaliador
make test && make lint
uv run python experiments/path1_hazard_inputs.py --part hazard   # Caminho 1, cerca de 5 minutos
uv run python experiments/next_steps_probes.py --part records    # depois --part mistakes, road-start, learning-curve, ...
```

O Caminho 1 e os diagnósticos dos próximos passos estão em `experiments/`, com
todos os comandos e tabelas em [experiments/README.md](../experiments/README.md).
Os diagnósticos mais antigos por trás dos fatos 2–7 e das primeiras linhas de
"O que já tentamos" (ponto de saída, features de arco, boosting por estrada,
exigência de curva, desvio lateral) foram scripts avulsos e ainda não estão no
repositório.
