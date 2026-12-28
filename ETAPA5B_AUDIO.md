# Etapa 5B — áudio: curvas, oponentes, poderes e fim de corrida

Correções dos pontos 1, 2, 4, 5 e 6 do teste do Juan (28/12/2026),
sobre o HEAD `e18fff3` (release 2026.12.28.108). Sem cliente online,
sem tocar nos pontos 3 (pista), 7 (veículos) e 8 (Top Speed).
Testes novos em `tests/test_etapa5b_audio.py` (36 testes, incluindo
as regressões dos re-julgamentos abaixo).

## 1) Curva completa com sinal sonoro claro

Diagnóstico: o `curve_end` só tocava se, ao sair da curva, não
houvesse anúncio da próxima **e** a próxima curva estivesse a mais
de 70 m — em curva encadeada o fim nunca soava e o jogador
dependia só da voz. Além disso o alvo era −17,0 dB RMS, enterrado
sob os motores.

Solução: o pluck duplo centrado toca em **toda** saída de curva
média/forte de verdade (≥ 0,8 s dentro dela, anti-flicker de
borda; teto de um a cada 0,8 s — o teto original de 2 s engolia a
segunda saída de uma chicane rápida), inclusive com outra curva logo em
seguida. A frase "Fim da curva, reta à frente" continua
condicionada a haver reta (com curva à frente ela seria falsa; o
sinal de "curva completa" não é). Alvo −17,0 → −12,8 dB RMS
(medido no PCM: −13,16), presença (shelf 0,55), tom fixo 1,12×,
prioridade 64 → 74 e limitador extra de masterização (ver §5).

## 2) Sons dos carros/oponentes altos demais

Diagnóstico: o teto do canal forte do motor posicional era 0,70;
com o pan de potência constante (ganho ~1,33 no lado forte), o
oponente colado ao lado passava do motor do jogador no canal
forte. Três motores somados viravam parede.

Solução (hierarquia: orientação > motor do jogador > oponente
mais perto > demais oponentes > música):

- teto de proximidade do nível posicional 0,46 → 0,38;
- teto do canal forte 0,70 → 0,46 (abaixo do canal do jogador em
  velocidade máxima, 0,50): colado ao lado cai ~3 dB;
- repartição por posto 1/sqrt(1+0,08·posto) → 1/sqrt(1+0,12·posto);
- base quase igual (0,62 → 0,60) e piso "atrás" mais alto
  (0,72 → 0,78, subindo a 0,92 longe): o longe/atrás continua
  acima da cama de música na corrida cheia — baixar a faixa
  inteira enterrava quem vem atrás (medido: −35/−45/−60 m atrás
  voltaram a passar nas margens dos juízes 93/94).

Trade-off consciente, registrado nos testes recalibrados de
`test_audio_engine_studio.py`: a diferença frente/atrás a ±15 m
cai de >3 dB para ~2,1 dB de nível (a discriminação continua no
timbre/centroide), a inclinação 10→60 m de ~6,3 para ~4,8 dB e o
colado ao lado fica ~1,3 dB abaixo de 5 m à frente em LUFS total
(o canal forte continua sendo o lado do oponente). É o preço de o
oponente colado não passar mais do jogador.

## 4) Beep contínuo direcional durante as curvas + Prism

Diagnóstico: dentro da curva e na linha, a orientação era
**silêncio** ("solte o volante") — sem referência sonora do
sentido da curva, o jogador dependia da voz.

Solução: novo som `curve_hold` — pulso grave contínuo a cada
**0,70 s** (ritmo fora da faixa da correção, 0,34–0,55 s; ~40%
menos pulsos por volta que os 0,45 s originais, que cansavam e
bombeavam a cama), panoramizado para o lado da curva (pan
0,45–0,90 conforme a força), enquanto o kart está dentro de curva
média/forte, na linha e em movimento. Identidade própria: mesmo
arquivo da correção com tom fixo **0,80×** (~4 semitons abaixo),
shelf de presença 0,15 contra 0,55 da correção (pulso
grave/abafado, ordem brilhante), alvo **−16,0 dB** RMS (medido
−16,06) contra a correção no limitador extra (alvo −13,6, medido
−13,78; o recuo de 0,4 dB mantém o freio >1 LUFS acima dela no
canal cheio):
~2,3 dB de PCM, e com volume de disparo/piso menores no pulso a
**separação efetiva é ≥3,1 dB** em toda a faixa de magnitude
(medido em teste), antes de contar o sidechain. Prioridade 64
(abaixo de correção/anúncio/ping: quem manda rouba o canal dele —
e o stealing de categoria corta a menor prioridade, não a mais
antiga), sidechain próprio bem leve (**0,85/0,18 s**; o de
orientação cheio, 0,48, é só da correção/freio/ping) e taper de
fadiga tardio/raso (depois de 8 pulsos estáveis, até −1,5 dB;
troca de lado/força zera). Hierarquia de bipes: correção rápida >
anúncio espaçado > pulso contínuo; correção/anúncio reiniciam o
relógio do pulso para nunca haver bip dobrado, e troca de lado
(curva em S) antecipa o pulso no máximo para 0,30 s desde o
último bip — nunca fura a precedência dobrando com a correção.
O primeiro pulso sai na entrada da curva (sinal de entrada).
Tutorial (menus.py), tutorial de reserva (game.py) e README
atualizados com a nova semântica.

**Prism (verificado, sem troca de biblioteca):** o Prism já é o
primeiro backend de fala no Windows e no Linux
(`Speech._backends[0] == "prism"`, pacote opcional `prismatoid`,
módulo `prism`; fallback só com Prism indisponível, falha ao falar
ou silêncio detectado — nunca voz dobrada). Estado coberto por
`tests/test_prism_first.py` (9 testes) e reafirmado em
`test_etapa5b_audio.py`. Nenhuma necessidade provada de trocar de
biblioteca; o que faltava era o beep direcional, não a fala.

## 5) Beeps de poderes/itens baixos + centralização

Diagnóstico: o ping nascia a volume 0,75 longe (somando com a lei
de distância), alvo −12,9 dB RMS que a crista do arquivo não
deixava atingir (medido ~−13,8), shelf de presença fraco (0,45) e
**nenhum sinal de alinhamento** — o pan dizia o lado, mas nada dizia
"você está na linha da caixa, siga em frente".

Solução:

- novo som `item_aligned`: mesmo ping com tom fixo 1,24× (~4
  semitons acima), centrado, mais brilhante (shelf 1,10 contra
  0,85 do desalinhado), alvo −12,1 dB RMS (medido −12,85) e ritmo
  mais rápido (0,40/0,65/1,0 s contra 0,50/0,80/1,15 s) e no
  **centro exato** (pan residual da lateral pequena não entra).
  Histerese em torno do limiar 0,20 (bem dentro da tolerância de
  coleta de 0,65): entra alinhado a ≤0,16, só sai a >0,24, troca
  de caixa reavalia — na borda o ping não alterna de identidade
  a cada quadro. Fora da faixa, o ping comum soa do lado para
  onde virar. **Identidade no ouvido (re-julgamento):** o tom
  fixo 1,24× multiplica o Doppler quantizado (0,92/1,00/1,08) por
  fora do clamp 0,88–1,12 — antes o produto 1,24×1,087 a 30 m/s
  era esmagado para o mesmo 1,08 quantizado do ping comum e a
  identidade não chegava ao ouvido; a chave do cache de sons
  passou a ser (nome, arquivo, tom, balde), então arquivo
  compartilhado nunca devolve o Sound/masterização do outro som.
  Provado no caminho real `play_positional` em teste (tom 1,3392
  contra 1,08, duração ~1/1,24), não só no `_effect_pcm`. O mesmo
  mecanismo preserva a identidade dos `opponent_*` (0,70–0,90×)
  no espacial.
- volume do disparo cheio (1,0) em toda a faixa, compressão de
  distância mais forte no `play_positional` (expoente 0,28 → 0,22
  no desalinhado, 0,20 no alinhado), expoente de alerta posicional
  próprio do alinhado (0,55), piso de volume de orientação para os
  dois pings e alvo do desalinhado −12,9 → −12,6 dB RMS (medido
  −13,23);
- **limitador extra de masterização** (`_SOUND_EXTRA_LIMITING`):
  duas passadas a mais de ganho→joelho suave nos sons curtos de
  orientação (correção, pulso, anúncio, curva completa, pings,
  freio) e no `go`. A
  crista do pluck/ping (pico no teto 0,44) impedia o alvo
  declarado de existir no PCM; comprimir a crista de um bip de
  0,13 s aproxima o RMS medido do alvo sem clipar e sem sintetizar
  som novo. O cache de PCM de efeito passou a ser por
  (nome, arquivo): sons que dividem arquivo com alvo/shelf
  próprios (`curve_hold`, `item_aligned`, `opponent_*`) não herdam
  mais a masterização de quem foi pedido primeiro.

## 6) Sons não param ao fim da corrida; música principal não volta

Diagnósticos (três vazamentos):

1. **Motor religa depois do fim (offline e online):** no quadro em
   que o evento `finished` encerrava a corrida, o `_update`
   offline chamava `_engine_update` + áudio posicional **depois**
   de tratar os eventos — e `update_engine` religa o loop do
   jogador na tela de resultado. O mesmo no snapshot online.
   Correção: depois dos eventos, só atualiza motor/posicional se
   ainda estiver em corrida; snapshot com `state == "finished"` e
   resultados encerra antes de qualquer atualização de áudio;
   snapshot `finished` **sem** resultados para os motores e
   aguarda (não religa); e quem já terminou online
   (`_online_i_finished`) não recebe `engine_update` nem
   posicional de snapshot nenhum enquanto aguarda os outros —
   o `_engine_update` incondicional do snapshot era o vazamento
   que restava (re-julgamento).
2. **Loops e espera online:** skid/offroad só saíam pelo watchdog
   (0,8–1,05 s); quem terminava online e aguardava os outros
   continuava com motores posicionais atualizando pelo polling.
   Correção: `SoundBank.stop_state_loops()` chamado no
   `_engine_stop` (fim e pausa); ao terminar online, motores param
   na hora e polling/snapshot ficam bloqueados por
   `_online_i_finished` — flag resetada em
   `_reset_race_audio_state`, por onde toda largada passa, para
   não matar o áudio posicional da corrida seguinte, inclusive
   offline (re-julgamento); view com `race_state == "finished"` para
   os posicionais em vez de atualizá-los. `_finish_offline` virou
   idempotente e `stop_engine` invalida o crossfade em andamento
   (o restore não reaplica volume em canal desligado).
3. **Música principal nunca voltava:** o guarda do `play_music`
   absorve o primeiro pedido de "menu" depois de resultado/pausa
   (pensado para a tela de resultado/pausa não trocarem o tema),
   mas o jogo **não** pede menu nessas telas — quem era absorvido
   era o menu principal de verdade, e o tema de resultado/corrida
   ficava tocando no menu. Correção: `play_music(..., force=True)`
   para transição explícita; o jogo força ao entrar no menu
   principal/online e na revanche (resultado → lobby). Banco antigo
   sem `force` recebe a chamada duas vezes (a segunda consome o
   guarda).

## Re-julgamento 2: identidade opponent_* no primeiro disparo

Bloqueante de código (acessibilidade ficou no teto de escuta,
sem bloqueante): após o warmup **completo**, o primeiro
`opponent_*` perdia a identidade. Diagnóstico: o warmup
não-essencial chamava `_warm_effect(name, pitches=False)`, que
aquecia só o tom 1,0; no primeiro disparo posicional (ex.
`opponent_turbo` a Doppler 1,08, chave exata 0,81 ainda não
gerada) o fallback devolvia esse Sound tom 1,0 — o turbo do
oponente soava como o turbo do próprio jogador. Só o segundo
disparo, com a chave exata já gerada em fundo, saía 0,81.

Correção (as duas pontas, para a identidade não depender do
warmup ter fechado):

- `_warm_effect(..., pitches=False)` aquece o **passo de
  identidade** (`_identity_pitch`: opponent_* 0,70–0,90) em vez
  de 1,0; som sem identidade segue aquecendo 1,0 e a
  microvariação em rodízio continua gerando em fundo;
- `_fallback_sound` penaliza candidato fora da faixa
  identidade × Doppler (0,90–1,10 da identidade, como a
  varredura de sentido trocado) e **reamostra o PCM base para
  o passo de identidade** antes de tocar/cachear — mesmo com
  um Sound tom 1,0 já cacheado para o nome, ou com o warmup
  não-essencial pausado pela corrida, o primeiro disparo já
  nasce grave. É uma reamostragem curta por som/arquivo, que
  fica no cache.

Regressão capturando o **Sound efetivamente tocado**
(argumento do `channel.play`, não a chave do cache) na
primeira ocorrência de cada `opponent_*` após
`_warmup_done`: tom inferido pela duração contra o PCM base
igual à identidade (0,70–0,90), nunca ~1,0. Mais testes
unitários do passo aquecido e do fallback com candidato 1,0
plantado.

Residuais avaliados no mesmo re-julgamento:

- **One-shots de oponente no snapshot aguardando/finished:**
  coerente com o ponto 6, silenciados. Eventos
  `opponent_spin/oil/shield_block/collision/item/drift_boost`
  vindos no snapshot não são tratados depois que o jogador
  terminou (aguardando os outros) nem em snapshot `finished`
  (com ou sem resultados) — inclusive depois do `finished`
  dele no mesmo lote. `player_finished` (fala de quem
  terminou) e o `finished` do próprio jogador continuam: são
  a informação da espera. Controle em teste: correndo, o
  one-shot passa normal.
- **`item_aligned` nos primeiros ~1,2 s:** era o relógio
  compartilhado com o ping desalinhado — alinhar logo depois
  de um ping longe esperava o intervalo cheio (1,0 s alinhado
  / 1,15 s desalinhado longe) para o primeiro `item_aligned`;
  a 30 m/s a caixa já tinha passado. Correção simples: troca
  de identidade (alinhado ↔ desalinhado, com a histerese já
  existente) antecipa o vencimento para **0,30 s** depois do
  último ping (piso anti-dobra, como a troca de lado do
  `curve_hold`). Sem troca, o ritmo por distância se mantém
  (controle em teste). Residual seguinte (código 96,
  condicionado à escuta): a antecipação subtraía
  `intervalo-0,30` do relógio a cada troca, sem clamp —
  oscilação sustentada na histerese (troca a cada 0,20 s a
  80 m) acumulava a subtração, gerava `item_aligned` a cada
  ~0,40 s e o desalinhado nunca soava. Correção: gate por
  identidade do **último ping** (`_item_ping_aligned`, como o
  lado do último pulso do `curve_hold`), com clamp do
  vencimento em último_ping+0,30 s; voltar à identidade do
  último ping cancela a antecipação. Teste de oscilação
  sustentada (passos de 0,20 s e 0,05 s, 6 s a 80 m): os dois
  pings alternam, gaps entre 0,30 s e 0,65 s, sem silêncio.
  Re-rodado: 5B 37/37 + áudio/config/studio/design-v12/
  etapas 2–3 168/168.

Suítes: 5B (36) + áudio/studio/etapas 2–3/config-menus +
online/resiliência = 263 testes, com 2 falhas pré-existentes
a esta correção, corrigidas e re-rodadas verdes: o teste de
degradação de fala não mockava Prism/speechd (backend real do
ambiente entrava) e a asserção antiga curva × freio (≤2 dB de
alvo) não acompanhava a recalibração deliberada da 5B
(alvos −13,6 × −11,3; medido ~1,8 dB).

## Residuais para escuta NVDA/Orca e ouvido humano

- Nenhum teste aqui ouve: pulso contínuo a cada 0,70 s, agora
  ≥3,1 dB abaixo da correção e com sidechain leve, pode ficar
  fundo demais em curva longa ou ainda cansar; o limitador extra
  pode deixar pluck/ping/correção "esmagados" e o `go` subiu para
  −11,44 dB medidos (alvo −11,0 vivo; era −13,64 com alvo morto).
  O freio subiu +0,5 dB de alvo (−11,8 → −11,3, medido −11,96),
  deliberado para ficar acima da correção. Precisa de escuta do
  Jonathan e do Juan numa corrida inteira.
- A discriminação frente/atrás do oponente a ±15 m caiu para
  ~2,1 dB de nível (timbre continua separando); confirmar de fone
  que "atrás" continua inequívoco.
- Voz: nada mudou no caminho Prism/fallback; a confirmação com
  NVDA/Orca reais continua pendente como estava na 5A.
