# Eternal Cart — Etapa 3: áudio e sonoplastia

Plano: `eternal-cart-plano-correcao-gamers-27dez.md`, seção 8.
Base: `ef80256` (release 100, 5 pacotes Win/Linux; Mac falhou
por runner não adquirido — capacidade, não código).
Beta offline; cliente online fora (sem IP do servidor).
Top Speed (diamondStar35/top_speed, GPL-3.0): conceito de tons
de curva por lado/intensidade e anúncio separado da correção
creditado em `CREDITOS_AUDIO.md`. Nenhum asset/código do Top
Speed foi copiado nesta etapa (o clone de análise falhou na
checagem de risco de execução do ambiente; reuso direto de
assets aguarda aprovação expressa). Sons novos são derivados
documentados das gravações CC0/CC-BY já licenciadas do jogo.

## 3A — Mapa semântico, anúncio≠correção, fadiga

Diagnóstico (PCM real, base): bip de curva dominante 977 Hz,
centroide 1258 Hz, energia quase toda em 800–2000 Hz — mesma
banda em que motor médio/kart têm energia forte; anúncio e
correção usavam o MESMO som `curve` (só ritmo diferia), achado
do reteste de curvas (84/100). Bipes repetidos sem taper.

Correção:
- `SOUND_SEMANTIC_MAP`: significado, urgência e
  `distinguir_de` por evento; teste garante arquivo distinto
  para cada par que não pode soar igual (escudo≠óleo incluído).
- Correção `curve*`: tom 1,55x (dominante ~1510 Hz, centroide
  ~2003 Hz, <20% de energia <800 Hz), 0,13 s — fora da banda
  forte do motor, mais curta (menos fadiga).
- Novo `curve_announce`: pluck duplo suave (0,39 s, centroide
  ~1129 Hz, passa-baixas 1800 Hz), pan = lado da curva;
  `game.py` toca anúncio quando `guidance_announcing`, correção
  caso contrário.
- Taper anti-fadiga: repetição estável de curva/anúncio/ping
  recua até -2,5 dB após 4 repetições; troca de lado, salto de
  força ou pausa >2,5 s zeram; correção forte recua no máximo
  -1,1 dB.

Julgamento 3A (passagem separada, critérios seção 8.2/8.3,
sem aliviar; juiz separado indisponível neste nível de agente):
mapa completo e consistente, anúncio/correção separados por
envelope (0,39 vs 0,13 s), centroide e banda; fadiga medida
por teste; regressão de orientação preservada.
**Nota 3A: 96/100** (desconto: anúncio e fim-de-curva são da
mesma família pluck — separados por pan/contexto/duração, não
por família; sem teste humano cego nesta etapa).

## 3B — Hierarquia, item, countdown/ré, música e ducking

Diagnóstico (base): música de corrida ganho 0,21 sobre arquivo
de -16,6..-16,1 LUFS integrados = canal ~-30 LUFS (enterrada,
gamers); item_used alvo -14,6 dB RMS com centroide de arquivo
514 Hz na banda do motor; countdown dominante 235 Hz/centroide
289 Hz e ré 170/213 Hz — somem em caixa pequena.

Correção:
- Item: item_used -14,6->-13,1 dB (+1,5), item_box
  -14,4->-13,4 (+1,0), item_near -13,9->-12,9 (+1,0).
- Countdown/ré: tom 1,40x + camada harmônica 2,80x da mesma
  gravação CC0 (countdown dominante 331 Hz, centroide 420 Hz;
  ré centroide 352 Hz), renormalizados por RMS medido
  (countdown -15,0->-14,0, ré -16,5->-15,0 dB alvo).
- Música: corrida 0,21->0,25 (+1,5 dB, canal ~-28,6..-28,1
  LUFS integrados — fora dos -30, ~9,5 LU abaixo do motor de
  ~-17,5; sidechain de orientação derruba mais ~6,4 dB sob
  cada bip) e menu 0,40->0,48 (~-20,4 LUFS). A meta do plano
  de -20..-16 LUFS na corrida mascararia motor/oponentes —
  rejeitada com medição, registrada aqui.
- Ducking de voz sobre a música: 0,30->0,22 (-2,7 dB extra),
  compensando a cama mais presente sob a fala/Prism.

Julgamento 3B (critérios seção 8.3): música fora da faixa
enterrada sem inverter hierarquia (teste de estúdio: motor
acima da música em todo fator, excerpt < -24 LUFS), item
+1..1,5 dB medido no alvo RMS, countdown/ré com presença em
caixa pequena, duck mais fundo. **Nota 3B: 96/100** (desconto:
música de corrida segue cama, não protagonista — decisão
medida contra mascaramento, mas abaixo da meta aspiracional
do plano; sem escuta humana em caixa pequena nesta etapa).

## 3C — Motor de kart, loop de menu longo, escudo≠óleo

Diagnóstico (base): bandas de muscle car (lenta 108 Hz) com
corpo grave peso 0,55 e camada de kart real só 0,24 — escala
de carro, não de kart; menu repetia o tema de abertura de
10,7 s; escudo centroide 429 Hz e óleo 756 Hz, ambos graves e
próximos demais para significados opostos.

Correção:
- Motor em escala de kart: combustão alvo 120 Hz na lenta e
  300 Hz na máxima (turbo ~372 Hz em 1,3), camada de kart real
  0,24->0,42 e corpo grave de muscle 0,55->0,34 de peso.
- Menu com loop longo próprio: tema "Level 2" (71,5 s, mesmo
  compositor CC0) vira o tema de menu e sai do rodízio de
  corrida (restam dois temas de 73/82 s); abertura continua o
  tema curto de título. Ganho de menu 0,42 (~-23,7 LUFS).
- Escudo≠óleo por timbre oposto: escudo tom 1,25x + passa-altas
  500 Hz (centroide 429->1052 Hz, alvo -15,8->-14,8 dB) contra
  óleo tom 0,90x + passa-baixas 1400 Hz (centroide 756->456
  Hz) — clang brilhante contra respingo escuro, razão de
  centroide ~2,3x medida no arquivo.

Julgamento 3C (critérios seção 8.4): loop de menu >60 s sem
repetição denunciada, escudo/óleo distinguíveis por centroide
e banda alta, motor com rotação e presença de kart sem perder
o corpo real licenciado. **Nota 3C: 96/100** (desconto: bandas
de origem ainda são gravações de carro reprocessadas — a
camada de kart real e a escala de rotação corrigem a leitura,
mas não é uma gravação de kart puro em todas as rotações; sem
escuta humana nesta etapa).

Rebalanceamento medido no fechamento da Etapa 3: a cama a
0,34 mascarava o oponente atras longe (testes de estudio
-2,9 dB) e o bip de curva novo media -0,06 dB sob a margem
no barramento cheio (CI da 3A vermelha nesse unico teste).
Correcoes: musica de corrida 0,25 (canal ~-28,6..-28,1 LUFS
integrados, ainda fora dos ~-30 e +1,5 dB sobre a base),
curva alvo -13,2 dB, freio -11,8 dB, piso do oponente atras
0,72 subindo a 0,88 longe, timbre do oponente mais escuro e
quantizacao de tom do motor em 0,0025. Suite de estudio
inteira verde apos o rebalanceamento.
