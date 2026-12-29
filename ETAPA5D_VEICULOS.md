# Etapa 5D — Veículos escolhíveis (ponto 7 do Juan)

Dois veículos escolhíveis **antes da dificuldade**: um carro mais
lento (o padrão atual) e uma moto mais rápida, que desvia e faz
curva mais rápido. Marcas fictícias criadas para o jogo:

- **Carro Lume Kart S** (marca fictícia Lume) — padrão, recomendado
  para começar. É o kart atual, número por número: quem nunca
  trocar de veículo joga exatamente o jogo de antes.
- **Moto Vento Falcão** (marca fictícia Vento) — mais rápida e
  ágil, compensada por fragilidade em contato e erro. É o
  **veículo de especialista**, declarado na ficha falada: no
  difícil e para quem está começando ela pune muito mais o erro
  que o carro, e a ficha manda começar pelo carro nesses casos.

O formato (ficha de veículo + som de motor próprio + parâmetros)
segue a lição do relatório de leitura do Top Speed, sem copiar
código, assets, nomes ou números dele: lá é simulador sem
balanceamento competitivo; aqui a escolha é estilo de pilotagem,
com o normal vencível nos dois veículos. Nenhuma marca real é
usada.

## Fluxo acessível

Offline: **pista → veículo → dificuldade → corrida**. Escape volta
uma tela (dificuldade → veículo → pista). O menu de veículo abre
focado no veículo salvo ("Veículo salvo") e cada item anuncia, pelo
leitor de tela/voz (Prism primeiro, como o resto dos menus):

- nome e marca fictícia;
- velocidade máxima em km/h (carro 158, moto 162);
- para quem é (carro recomendado para começar/difícil; moto de
  especialista);
- pontos fortes e fracos completos;
- a sequência de foco e que Enter confirma e vai para a
  dificuldade.

Ao focar (setas ou mouse) a sequência é **nome curto → preview do
motor (~1,1 s, rotação moderada) sem fala por cima → ficha
completa**, e a ficha só fala na primeira vez que o veículo é
focado na sessão. (Antes a ficha longa e o preview começavam
juntos e o motor ficava enterrado sob a fala/duck — correção dos
juízes.) Refoco anuncia só nome/salvo e "Aperte I para ouvir a
ficha completa"; a **tecla I** repete a ficha e depois o motor.
Mover, confirmar, voltar ou trocar de tela cancela o pendente e
para o preview — nunca vaza para a dificuldade, o menu ou a
corrida. Confirmar salva a escolha
(`Settings.vehicle`, persistido no `config.json`), fala "Veículo
escolhido: ..." e a largada anuncia veículo + dificuldade. O
veículo também está nas **Configurações** (item "Veículo: ...",
Enter/setas alternam e salva na hora, sem precisar sair da tela) e o Tab durante a corrida
fala o veículo. Config antiga sem o campo, ou valor inválido,
degrada para o carro.

Visual: cartões de escolha com silhuetas distintas (carro largo de
quatro rodas × moto estreita de duas rodas em linha com piloto
inclinado), selo SALVA, ficha curta e barras
Velocidade/Curva/Resistência. Na corrida, o render 3D tem malha
própria de moto (`build_moto_mesh`: duas rodas em linha, tanque,
rabeta alta, carenagem, guidão, escapamento lateral, piloto
inclinado sobre o tanque, placa com dígito; sombra estreita,
inclinação na curva e chama de turbo única no escapamento) e o
pseudo-3D de reserva desenha a mesma silhueta estreita. Dimensões
LOD0 medidas: kart 2,16 m de largura × moto 1,06 m. Faces com
rodas: moto 300/219/155 nos LODs 0/1/2, dentro dos orçamentos
520/320/160. O `models3d` detalhado/exportável não ganhou moto
nesta etapa; a moto vive no render de runtime e em
`MODEL_BUILDERS["moto"]`.

## Ficha e física

Fonte única: `kart_acessivel/vehicles.py` (módulo puro). Física,
menu falado, áudio, render e servidor leem a mesma ficha.

| Parâmetro | Carro Lume Kart S | Moto Vento Falcão |
|---|---|---|
| Velocidade máxima | 44,0 m/s (158 km/h) | 45,1 m/s (162 km/h) |
| Retomada (aceleração) | 1,00× | 0,97× |
| Desvio (autoridade lateral) | 1,00× | 1,35× |
| Velocidade segura de curva | 1,00× | 1,02× |
| Empurrão centrífugo | 1,00× | 1,10× |
| Freio | 28 m/s² | 31 m/s² (forte, exige dosar) |
| Ré máxima | 8 m/s | 5 m/s |
| Teto fora da pista | 14 m/s | 9,5 m/s |
| Atrito fora da pista | 2,5 m/s² | 4,0 m/s² |
| Velocidade que resta na colisão | 85% (escudo 95%) | 66% (escudo 90%) |
| Empurrão recebido na colisão | 0,18 lateral | 0,30 lateral |
| Duração de óleo/casco | 1,00× | 1,40× |
| Derrapagem (acúmulo/profundidade) | 1,00× / 0,86 | 1,30× / 0,92 |
| Turbo | 1,35× | 1,22× |
| Drift-boost nível 1/2 | 1,12×/1,22× | 1,04×/1,09× |
| Carga do drift | 1,00× | 0,85× |
| Vácuo | 1,00× | 0,50× |
| Caixa de colisão (meia-largura × meio-comprimento) | 0,12 × 1,60 m | 0,075 × 1,25 m |
| Ritmo da IA neste veículo | 1,00× | 0,975× |

A caixa é por par de veículos: carro × carro reproduz os
3,2 m × 0,24 da Etapa 5C; moto × carro é 2,85 m × 0,195 e
moto × moto 2,5 m × 0,15 — a moto passa em espaços onde o carro
bate. Penalidade e empurrão da colisão são da ficha de cada um,
com o clamp de borda da 5C preservado. A orientação acessível
(bipes de curva, tom de freio, `cue_state`) usa a velocidade
segura, o freio e a autoridade de direção do veículo do jogador:
o aviso continua verdade nos dois veículos — inclusive **online**,
onde `_cue_state`/`_update_brake_warning` passam o veículo do
snapshot (ou a escolha salva, em snapshot antigo) para a função
pura; antes o online orientava a moto com os números do carro.
O HUD segue a mesma ficha: a zona turbo acende no teto do veículo
(carro 158, moto 162 km/h) e a barra escala pelo turbo dele
(moto 1,22×), sem faixa turbo inalcançável.

**Pelotão:** 3 dos 7 oponentes do computador correm de moto,
embaralhados por RNG próprio derivado da seed — a mesma seed
repete o mesmo pelotão e os skills/faixas da corrida não mudam. O
ritmo da IA é normalizado pela ficha (`ai_pace_factor`): a
habilidade continua sendo o ritmo do pelotão e o veículo muda a
forma (reta/curva/retomada), sem virar um segundo nível de
dificuldade escondido. Oponentes de moto têm motor posicional de
moto e silhueta de moto.

## Som do motor da moto

Sem asset novo e sem som do Top Speed: composto próprio sobre as
gravações já licenciadas e creditadas em `CREDITOS_AUDIO.md`
(bandas CC0 de FreeCarSoundsGaming, corpo grave CC-BY 3.0 do
qubodup, camada de kart CC0 do qubodup). Receita: combustão
~42% mais aguda na mesma velocidade relativa, pesos de banda
deslocados para cima, corpo grave recuado, camada de
kart/escape dominante e presença reforçada sempre; a ré mantém o
bip duplo de segurança, com a lenta mais aguda. Honestidade: não
é gravação real de moto — é o motor do jogo reequilibrado para
soar mais agudo, fino e raspado que o do carro, no mesmo alvo de
loudness (medido no PCM gerado: RMS comparável, cruzamentos de
zero bem mais frequentes e emenda do loop fechada nos dois).
Vale para o jogador, para os motores posicionais dos oponentes e
para o preview do menu. O cache de âncoras do motor cresceu de
272 para 296 chaves para as chaves da moto não estrangularem os
passos finos (132 fixados, abaixo da metade do LRU).

**Âncoras da moto (correção do bloqueante do juiz de código,
94):** a primeira grade aquecia só os essenciais (fatores
1,705/3,0275) e dois "extremos" mal posicionados (1,42, abaixo
da lenta e inalcançável, e 4,83); a maior parte da faixa não
derivava de âncora nenhuma e o tom subia em escada esperando o
composto inteiro. A grade agora é só de ratios alcançáveis —
lenta ao turbo da moto: 0 / 0,25 / 0,45 / 0,65 / 0,85 / 1,05 /
1,22, fatores 1,705 → 4,885 espaçados no máximo 0,56 — então
qualquer fator da faixa está a ≤0,28 de uma âncora, dentro do
limite de derivação do jogador (0,30) e do oponente (0,45):
passo exato sempre derivável em poucos ms. Custo controlado:
sete compostos no total (eram quatro, dois inúteis), só dois no
essencial (largada exata e a âncora de 0,45, da qual o preview
de ratio 0,55 deriva exato); os cinco restantes entram no
warmup não-essencial, pausável na corrida (+0,4 s de CPU
medidos nesta máquina sobre os quatro antigos). Oponente de
moto não tem balde posicional aquecido: **deriva da âncora do
jogador + EQ do balde** (frente/atrás certo desde o primeiro
som, em qualquer velocidade, sem esperar o composto inteiro nem
tocar o timbre do jogador). Margem de warmup: as âncoras de ré
do jogador baixaram de 8 (cada 0,02) para 3 (cada 0,06; a
derivação cobre ±0,031), devolvendo 5 compostos ao orçamento
sem mudar o som.

## Online: só compatibilidade

Nenhum fluxo online novo, nenhum endereço/IP novo. O protocolo
ganhou o campo **opcional** `vehicle` em `create_room`/`join_room`:

- ausente (cliente antigo) → corre de carro, intacto;
- `"carro"`/`"moto"` → guardado no jogador (espectador também
  guarda, para a promoção) e usado na física da sala;
- outro valor → erro explícito `invalid_vehicle`, sem criar nem
  entrar em sala (como a dificuldade inválida).

O snapshot de cada jogador e o estado da sala trazem `vehicle`;
snapshot antigo sem o campo degrada para carro no cliente
(render, áudio e HUD). O cliente do jogo envia apenas o campo
opcional com a escolha já salva ao criar/entrar em sala.

## Balanceamento medido

Piloto audível do harness da Etapa 1 (`tools/balance_etapa1.py`,
dt 1/60, 7 oponentes, 2 voltas, guiado por `cue_state`), agora com
`vehicle=`. A primeira calibração da moto (topo 47 m/s, retomada
1,16×, curva 1,05×) dominava: ~10 s mais rápida no solo treinado.
A ficha final trocou força bruta por compensações contínuas
(retomada, freio forte que exige dosar, turbo/drift/vácuo fracos,
fragilidade) mantendo a agilidade pedida.

Solo (sem oponentes, normal, 3 pistas × 2 seeds por célula),
mediana de tempo:

- treinado: carro 176,3 s × moto 173,4 s;
- novato: carro 189,6 s × moto 188,4 s (com mais tempo fora da
  pista na moto: mediana 0,6 s × 0,2 s).

Corrida completa (3 pistas; normal com seeds 0–3, n=12/célula;
fácil/difícil com seeds 0–1, n=6/célula):

| Dificuldade | Perfil | Veículo | n | Vitória | Pódio | Posição mediana | Tempo mediano |
|---|---|---|---|---|---|---|---|
| Fácil | treinado | carro | 6 | 100% | 100% | 1,0 | 179,2 s |
| Fácil | treinado | moto | 6 | 100% | 100% | 1,0 | 174,5 s |
| Fácil | novato | carro | 6 | 33% | 67% | 3,0 | 194,0 s |
| Fácil | novato | moto | 6 | 33% | 83% | 2,5 | 191,3 s |
| Normal | treinado | carro | 12 | 75% | 100% | 1,0 | 175,9 s |
| Normal | treinado | moto | 12 | 75% | 100% | 1,0 | 174,4 s |
| Normal | novato | carro | 12 | 0% | 33% | 4,0 | 194,1 s |
| Normal | novato | moto | 12 | 0% | 8% | 4,0 | 190,6 s |
| Difícil | treinado | carro | 6 | 83% | 100% | 1,0 | 176,7 s |
| Difícil | treinado | moto | 6 | 0% | 67% | 3,0 | 180,4 s |
| Difícil | novato | carro | 6 | 0% | 0% | 7,0 | 191,8 s |
| Difícil | novato | moto | 6 | 0% | 0% | 7,0 | 194,5 s |

Leitura: no **normal, os dois vencem igual** com o piloto treinado
(75% × 75%, pódio 100% nos dois) e a moto é só ~1,5 s mais rápida
na mediana — vantagem perceptível, sem dominar a escolha. O
novato de moto anda mais rápido no relógio, mas chega menos ao
pódio (8% × 33%): a fragilidade cobra de quem erra, como
desenhado. No fácil os dois acolhem; no difícil a moto sofre
(0/6 vitórias do treinado contra 5/6 do carro, n pequeno) — é o
preço da fragilidade contra um pelotão rápido. Por isso a ficha
falada declara a moto **veículo de especialista** e manda quem
está começando ou quer vencer no difícil começar pelo carro: a
correção é expectativa informada, não esconder a fragilidade.
Suavizar a fragilidade na ficha foi medido e **rejeitado**
(colisão 66%→70%, óleo/casco 1,40→1,30×, fora da pista
9,5→10,0 m/s, retomada 0,97→0,96×; mesmas células): como 3 dos 7
oponentes também correm de moto, o pelotão inteiro ficou mais
forte — normal treinado carro 9/12→7/12 e moto 9/12→11/12
vitórias, novato de moto pódio 1/12→0/12 e mediana
190,6→195,9 s; difícil treinado de moto melhorou (0/6→1/6,
pódio 6/6), mas quebrando o normal 75%×75%. A ficha final
mantém os números da tabela, e o normal treinado foi remedido
após a reversão. Tempos medianos do
treinado ficam em ~2:55–3:00 (2 voltas); o novato passa um pouco
dos 3 minutos, como já passava de carro.

## Testes

`tests/test_etapa5d_veiculos.py` (30 testes): catálogo/ficha
falável com nível declarado e compensações, persistência e
config velha, menu e Configurações (salva na hora), física
(teto de reta, desvio, curva segura, offroad, colisão, caixa,
freio/ré), pelotão determinístico, online cliente
antigo/moto/inválido, orientação online por veículo (valores de
segura/urgência/direção da moto ≠ carro, snapshot antigo usa a
escolha salva), HUD turbo por veículo, chaves/PCM/derivação
posicional do motor da moto, varredura das âncoras da moto
(ratio 0 → 1,22, jogador e oponente ±12 derivando só do
conjunto do warmup, sem gerar composto), malhas/orçamentos/
`_kart_entry`, e
o fluxo completo pista → veículo → dificuldade → corrida de
moto no jogo headless (sequência nome → motor sem fala → ficha,
refoco curto, tecla I repete a ficha, mover/confirmar cancela o
preview e escolha salva em disco).

Correção das âncoras da moto (juiz de código 94): 5D 30/30,
teste de grade do warmup e teste de pinados/orçamento do LRU
passando isolados (132 fixados < 148).

Suítes existentes rodadas nesta máquina (pygame de
`~/workspace/.ec-deps`): novos 5D 29/29; 5D + curvas + design
v17/v19 + smoke 84/84; menus/tutorial/settings +
acessibilidade/online 55/55; os dois testes de grade/pinados do
warmup 2/2 (16,5 s com numpy nesta máquina); `test_audio_config_menus`
91 testes com 1 falha inicial de orçamento de âncoras fixadas
(141 ≥ 136), corrigida pelo crescimento do LRU e pelo enxugamento
do warmup da moto — o teste isolado passa; `test_render3d` 51/51;
`test_etapa5c_pista` + `test_curvas_guidance` 63/63;
`test_game_smoke` 6/6; `test_accessibility` + `test_online` 38/38;
`test_server_multiplayer` 29/29; design v17/v19/v20 31/31;
`test_etapa5a_itens` + `test_etapa4_grafico` 23/23;
`test_balance` 15/15;
`test_etapa5b_audio` 36/37 na rodada sob contenção de CPU (o
warmup completo passou de 60 s com a medição de balanceamento
rodando em paralelo; isolado, o mesmo teste passa em ~58 s nesta
máquina de 1,5 CPU — margem fina, registrada). A suíte completa
não foi rodada: vários arquivos são simulações longas e a máquina
é limitada; o subconjunto acima cobre as áreas tocadas.

## Limitações honestas

- Sem teste humano com NVDA/Orca nesta etapa e sem escuta real do
  preview/motor da moto: a distinção foi medida no PCM gerado e o
  fluxo, no jogo headless com fala/som falsos.
- Balanceamento por piloto audível simulado (perfis
  treinado/novato), não por jogadores reais; a moto premia quem
  dosa o freio forte e pune contato — o tamanho exato disso em
  mãos humanas só o teste do Jonathan/Juan diz.
- `models3d` detalhado/exportável sem moto (runtime tem).
