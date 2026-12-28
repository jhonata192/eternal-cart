# Etapa 5C — pista, espaçamento e posição dos oponentes

Correção do ponto 3 do teste do Juan (28/12/2026): "pista pequena
para acomodar os carros, carros muito perto, som não indica
claramente onde estão". Sobre o HEAD `586b965` (5B commitada).
Sem cliente online (a física do servidor usa o mesmo grid/caixa de
colisão de `race.py`, sem mudança de protocolo), sem veículos
(ponto 7 é depois). Testes novos em `tests/test_etapa5c_pista.py`
(38 testes, incluindo a regressão do CI abaixo).

Rodada de correção dos juízes da 5C (acessibilidade 95, teto de
escuta, sem bloqueante; código 93): render da contagem importando
o grid da física (bloqueante 1), testes de comportamento da IA e
do banco da zebra (bloqueante 2), gate lateral do desvio, clamp
do empurrão na borda e números corrigidos (largura com rodas,
pan da banda 0,21). Sem commit nesta rodada.

## Diagnóstico (medido, não achismo)

A pista **não é estreita**: a lateral da física (-1..1) já tinha
escala no render 3D — meia-pista de 7 m, **14 m de asfalto**, mais
que os 10 m do Top Speed (leitura do ponto 8) e ~6,6 larguras
totais de kart (2,12 m com rodas traseiras; ~8,5 só de
carroceria, 1,64 m — a primeira versão desta doc ignorava as
rodas e superestimava a folga, ressalva do juiz de
acessibilidade). Alargar o número só afastaria a borda
da referência sonora. O que parecia pequeno, medido em simulação
(piloto audível, normal, 3 pistas × 4 sementes, antes da correção):

- **Corredor útil comprimido**: faixas próprias da IA em
  -0,6..+0,6 repetindo a cada 5 oponentes e misturadas
  (0,55·curva + 0,45·faixa) na linha ideal — na reta o pelotão
  inteiro andava em ±0,35 de lateral (mediana |lateral| dos
  oponentes 0,33; só 23% do tempo além de 0,6). Todos mirando o
  mesmo lateral exato da caixa de item a cada 700 m era um funil.
- **Grid espremido**: fileiras de 7 m, 8 karts em 23,5 m, laterais
  ±0,45. O Top Speed usa fileiras de ≥10 m com largura real do
  veículo.
- **Caixa de colisão fantasma**: 5,0 m longitudinais × 0,20 de
  lateral (1,4 m) — batia frente-trás com quase dois comprimentos
  de kart de folga e deixava passar lado a lado com as carrocerias
  sobrepostas. Empurrão de 0,3 de lateral (2,1 m) por kart na
  batida. Desvio da IA somava ±0,5 **por vizinho** sem teto (três
  vizinhos = alvo saturado, oponente atravessando a pista) e o
  volante cheio de emergência ligava a 18 m do jogador.
- **Pan invertido**: o pan posicional era a própria lateral
  relativa, ignorando a distância longitudinal. Oponente 40 m à
  frente deslocado 0,5 (3,5 m) soava pan 0,50, como se estivesse
  ao lado; colado ao lado a 0,3 (2,1 m) soava pan 0,30, quase no
  centro. Longe parecia lado, lado parecia centro — exatamente o
  "som não indica onde estão". O volume também ignorava a lateral
  (7 m de lado soava como sobre o jogador).
- **Sem referência de borda**: o pan do motor próprio tinha fator
  total ~0,21 na borda da pista e ~0,10 na borda da banda de
  orientação (inaudível como referência); a zebra só existia no
  som depois de já ter saído (offroad). Frente/atrás do oponente
  a ±15/25 m era o residual da 5B: ~2,1 dB de nível.

## Solução

### Escala física única (`track.py`, `render3d.py`, `audio.py`)

`TRACK_HALF_WIDTH_M = 7,0`, `TRACK_WIDTH_M = 14,0`,
`KART_WIDTH_M = 2,12` (total, rodas traseiras em ±0,86 m com
0,40 m de largura — conferido contra `render3d.WHEEL_LAYOUT`
em teste), `KART_BODY_WIDTH_M = 1,64` (só carroceria) e
`KART_LENGTH_M = 2,6` declarados em `track.py`; o render importa
daí (`ROAD_HALF_WIDTH`) e o áudio declara o mesmo valor conferido
em teste. A escala lateral é uma só para gráfico, física e áudio;
a caixa de colisão lateral aproxima a carroceria (1,68 m), não a
largura total — as rodas podem encostar visualmente um fio antes
do contato, declarado em vez de escondido.

### Espaçamento (`race.py`)

- **Grid**: fileiras de 10 m, escalonamento de 3,5 m, laterais
  ±0,58 (separação de 8,1 m na fileira, 1,9 m da roda traseira
  à borda). Jogador continua no centro lateral, meio do pelotão.
  O render da contagem importa os slots de `race._grid_slot`
  (distância e lateral): a primeira versão espelhava o grid
  antigo no render (fileiras de 7 m, direita 2,5 m atrás) e o
  pelotão dava um salto visual no "vai" — bloqueante do juiz de
  código, corrigido com teste de slots visuais = slots físicos.
- **Faixas da IA**: 7 faixas distintas de -0,72 a +0,72 (passo
  0,24 = 1,68 m, largura da carroceria), embaralhadas pela seed. Na reta a
  faixa manda inteira; na curva cede progressivamente para a
  linha interna. Busca da caixa com desvio da própria faixa
  (até 0,25; tolerância de coleta é 0,65) — sem funil num ponto.
- **Desvio com teto e gate lateral**: empurrões de vizinhos
  coletados e limitados a ±0,6 no total, e só de vizinho já
  separado por menos de 0,90 de lateral (6,3 m entre centros) —
  sem gate, kart na outra borda ainda deslocava a linha ideal e
  o oponente derivava para a zebra sem ninguém por perto
  (correção do juiz de código; comportamento travado em teste
  com três vizinhos, dos dois lados, e nas bordas do gate).
  Gate mais apertado (0,60) foi medido e rejeitado: fácil
  treinado foi a 100% de vitória e o pódio do normal novato caiu
  de 25% para 8% — o desvio também espalha o pelotão, então o
  gate só corta quem já está em outra faixa da pista.
  Volante cheio de emergência só no contato iminente
  (10 m / 0,35 de lateral, antes 18 m / 0,5; bordas estritas
  testadas). Linha ideal reta/curva e busca da caixa deslocada
  pela faixa também têm teste de comportamento (volante da IA),
  não só de constante.
- **Colisão com dimensões reais**: 3,2 m longitudinais (kart de
  2,6 m + margem) × 0,24 de lateral (1,68 m ≈ carroceria).
  Lado a lado a 0,30 (2,1 m entre centros) é disputa limpa —
  testado pelo `Race.update` inteiro (0,30 não bate, 0,20 bate
  com penalidade e separação). Empurrão de separação 0,3 → 0,18
  por kart, com clamp de borda: batida encostada na borda não
  joga ninguém para fora (quem está dentro para no máximo em
  |lateral| 1,0, quem já está fora não é empurrado mais para
  fora; o outro compensa andando para dentro) — ressalva do
  juiz de acessibilidade, testada dos dois lados. A escolha de
  quem compensa usa tolerância de epsilon (`< |push| − 1e-9`):
  o deslocamento cheio pode computar 0,179999… < 0,18 e
  disparava o ramo errado, deixando separação ≤ 0,24 em pares
  de borda com ordenação trocada/igual — (0,85; 0,95),
  (−0,85; −0,95), (1; 1) e (−1; −1) testados separando
  > 0,24 sem sair da pista (correção do juiz de código).
- **Banda de orientação mantida em 0,50** (testado e rejeitado
  alargar): em simulação (normal, 3 pistas × 3 sementes, piloto
  audível), banda 0,58/assistência 0,55 fez o treinado vencer
  8/9 e dobrou o tempo fora da pista do novato (0,49% → 0,95%);
  0,62 piorou posição/tempo do novato; 0,66 melhorou o
  nunca-frear (gradiente invertido). O corredor percebido cresce
  por faixas/grid/zebra/pan, não afrouxando a segurança da
  orientação. Assistência de borda (0,45) e scrub da zebra (0,72)
  também intactos.

### Posição dos oponentes por áudio (`audio.py`, `game.py`)

- **Pan por rumo físico** (`_bearing_pan`): seno do rumo (lateral
  em metros sobre a hipotenusa), exagerado ×1,35 para audiogame,
  teto ±0,92. Colado ao lado a 0,3: pan ~0,92 (antes 0,30);
  10 m à frente deslocado 0,5: ~0,44; 40 m à frente deslocado
  0,5: ~0,12 (antes 0,50). Na ultrapassagem o pan varre
  continuamente atrás → lado → frente. Volume pela distância
  **euclidiana**. O jogo parou de saturar a lateral relativa em
  ±1 (diferença real vai até ~2 nas bordas opostas).
- **Exceção de orientação**: ping da caixa (`item_near`) e alarme
  do casco vindo (`casco_incoming`) são ordens de direção, não
  fontes físicas — o pan deles continua a lateral cheia mesmo a
  80 m, senão o lado para onde virar sumia. Item alinhado
  centrado e demais assinaturas da 5B intactos.
- **Frente/atrás**: separação de nível a ±15/25 m de ~2,1 dB
  (residual da 5B) para **~2,6 dB** — piso atrás 0,78 → 0,74
  (atrás cai só ~0,45 dB e o piso longe continua subindo a 0,92,
  acima da cama de música) e teto de proximidade da frente um
  fio acima (0,39, transição contínua, sem degrau no cruzamento).
  Hierarquia da 5B intacta: teto do canal forte 0,46 e oponente
  colado abaixo do canal do jogador (~0,50), repartição por
  posto e timbre frente/atrás dos baldes sem mudança. A subida
  do piso longe era uma rampa de 45 a 60 m; o CI do commit
  `3231301` reprovou nela (ver correção abaixo) e a rampa foi
  antecipada para **30 a 60 m**, sem tocar em ±15/25 m.
- **Motor próprio como referência lateral** (lição do Top Speed:
  "seu motor é sua faixa"): jogo manda lateral×0,75 (antes 0,6) e
  o áudio aplica 0,55 (antes 0,35) — pan efetivo 0 no centro,
  ~0,21 na borda da banda de orientação (lateral 0,50;
  0,50×0,75×0,55 — a primeira versão dizia 0,26, que seria a
  banda em 0,62), ~0,41 na borda da pista, sem sumir num
  ouvido nem brigar com o pan do oponente colado (0,92).
- **Zebra de borda** (`edge_rumble`, novo): nos últimos metros do
  asfalto (|lateral| 0,80..1,0, ainda dentro, velocidade > 8 m/s),
  ronco do lado da borda a cada 0,55 s crescendo com a penetração.
  Mesmo arquivo do offroad com tom de identidade 1,30×, alvo
  -18,0 dB (abaixo do offroad -15,2), prioridade 57 (abaixo do
  offroad 60 e da orientação), sidechain leve próprio
  (0,88/0,15 s, sem bombear a cama). Semântica: centro = silêncio
  de zebra + motor centrado; perto da borda = zebra daquele lado;
  fora = ronco grave panoramizado para o lado de **voltar**.
  No banco, throttle (0,50 estável / 0,35 com troca de lado,
  abaixo do ritmo de 0,55 s do jogo), categoria própria com teto
  1, sidechain e prioridade no pool (57: não rouba offroad/skid/
  orientação, rouba fundo, e orientação rouba dela) têm teste de
  comportamento no `SoundBank`, não só de constante.
  Tutorial (menus.py) e README atualizados. A zebra gráfica do
  render continua sendo a guia fora da linha branca; a sonora
  avisa nos últimos metros antes dela.

## Correção pós-commit `3231301` — CI vermelho (atrás distante)

O CI da 5C reprovou deterministicamente em
`test_behind_far_audible_full_race` (studio): oponente 45 m atrás,
3º posto, corrida cheia (curva+skid, sidechain assentado) mediu
**−35,012 LUFS contra −34,939 exigidos** (música + 1,0 dB) —
falha de 0,07 dB. Reproduzido localmente com os mesmos números.
Diagnóstico medido, não limiar mexido:

- A queda do piso atrás 0,78 → 0,74 (para separar frente/atrás)
  custou ~0,45 dB em toda a zona até 45 m, e a rampa de
  recuperação do piso (0,74 → 0,92) só começava aos 45 m — bem
  no ponto do teste. Folgas sobre a margem exigida antes da
  correção: **+0,14 dB a −35 m, −0,07 dB a −45 m, +0,84 dB a
  −60 m**. Ou seja, −35 m era a próxima reprovação esperando um
  fio de variação.
- A rampa tardia também criava platô não-monotônico: nível de
  canal atrás (lateral 0,4) de 0,196 a 45 m, 0,198 a 50–55 m e
  0,196 a 60 m — mais longe soando um fio mais alto que a 45 m.

Correção no código (`_positional_engine_level`, só a rampa):
piso atrás sobe de 0,74 a 0,92 entre **30 e 60 m** (antes 45–60).
Nada mais muda: frente, pan por rumo, teto do canal forte 0,46,
repartição por posto e timbre dos baldes intactos. Medido depois,
no mesmo cenário do studio:

| atrás | antes (folga) | depois (LUFS / folga) |
|---|---|---|
| −35 m | −33,812 / +0,14 dB | −33,470 / **+0,48 dB** |
| −45 m | −35,012 / −0,07 dB | −34,022 / **+0,92 dB** |
| −60 m | −35,095 / +0,84 dB | −35,095 / +0,84 dB |

Separação frente/atrás de nível: ±15 m 2,80 dB e ±25 m 2,61 dB
**sem mudança** (a zona medida da 5C); longe ela cede de forma
gradual — 2,27 dB a 35 m, 1,62 dB a 45 m, 0,72 dB a 60 m (já era
0,72 a 60 m) — com o timbre escuro dos baldes −35/−65 carregando
o resto da discriminação, como o desenho já previa a 60 m. O
nível atrás volta a cair monotonicamente de 30 a 60 m
(0,243 → 0,235 → 0,228 → 0,220 → 0,213 → 0,205 → 0,196) e segue
bem abaixo do motor do jogador (−9,5 a −11,2 dB no cenário).
Regressão travada em
`FrontBackLevelTest.test_far_behind_level_monotonic_and_present`
(monotonicidade 30–60 m, nível mínimo atrás a −35/−45 m e
separação mínima longe), além do teste do studio que reprovou.
Validação local: studio completo + 5C + 5B = 130/131 (a única
falha é o timeout de 60 s do warmup completo da 5B,
`test_first_opponent_after_full_warmup_keeps_identity`, que
reproduz igual no HEAD sem esta correção com a máquina sob carga
de outras frentes — load ~19 —, não é regressão desta mudança);
`test_audio_config_menus` 91/91. Sem commit nesta correção.

## Medição depois (simulação, piloto audível)

Re-medição depois da rodada dos juízes (gate lateral 0,90 +
clamp do empurrão; normal, piloto treinado, 3 pistas × 4
sementes, amostragem a cada passo): mediana |lateral| dos
oponentes **0,41** (diagnóstico pré-correção: 0,33), tempo além
de 0,6 de lateral **27%** (antes 23%), oponente fora da pista
0,00% do tempo, jogador fora 0,00%, colisões do jogador
~2,1/corrida. O pelotão usa a largura da pista de verdade, sem
sair mais dela. (A primeira medição desta etapa, pré-gate,
registrou mediana 0,47/34%; o gate devolve um fio de corredor
central em troca de não derivar por kart na outra borda.)

Balanceamento (harness `tools/balance_etapa1.py`, piloto audível,
3 pistas × 4 sementes por célula, 2 voltas, itens ligados;
re-rodado inteiro depois do gate/clamp):

| célula | vitória | pódio | posição média | tempo mediano |
|---|---|---|---|---|
| fácil novato | 25% | 67% | 2,67 | 191 s |
| fácil treinado | 92% | 100% | 1,08 | 176 s |
| fácil nunca-frear | 0% | 8% | 4,58 | 205 s |
| **normal treinado** | **42%** | **100%** | **1,67** | **176 s** |
| normal novato | 0% | 33% | 4,08 | 191 s |
| normal nunca-frear | 0% | 0% | 5,50 | 202 s |
| difícil especialista | 75% | 100% | 1,33 | 175 s |
| difícil treinado | 25% | 67% | 2,83 | 179 s |
| difícil novato | 0% | 0% | 6,75 | 192 s |

Normal continua disputado e vencível pelo treinado, corrida na
faixa de 2–3 min, frear vence nunca-frear em tempo e posição no
fácil e no normal, fácil acolhe o novato. Contato existe sem
virar bolo (~2,1 colisões do jogador por corrida no normal
treinado, medido acima).

## Residuais para escuta NVDA/Orca e ouvido humano

- Nenhum teste aqui ouve: pan por rumo exagerado ×1,35 pode
  parecer lateral demais no meio da ultrapassagem ou de menos
  para quem diferencia mal esquerda/direita; a zebra a cada
  0,55 s na faixa da borda pode cansar em curva longa por fora
  ou ficar fundo demais sob os motores (alvo -18 dB é fundo de
  referência, não ordem). Precisa de escuta do Jonathan e do
  Juan numa corrida inteira, principalmente: dizer onde o
  oponente está (frente/lado/atrás) só pelo motor dele, e dizer
  onde o próprio kart está (centro/perto da borda/fora) sem voz.
- Frente/atrás a ±15 m agora ~2,6 dB de nível + timbre: confirmar
  de fone que "atrás" continua inequívoco sem o atrás sumir sob
  a música quando é o terceiro motor.
- Voz: nada mudou no caminho Prism/fallback; a confirmação com
  NVDA/Orca reais continua pendente como estava na 5A/5B.
