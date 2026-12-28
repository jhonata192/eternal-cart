# Etapa 5A — Itens e ritmo da corrida + drift-boost + vácuo

**Base:** HEAD `147992d` (Etapa 4C). **Escopo:** decisão de Jonathan
em 27/12/2026 (beta forte, 6 itens, drift-boost e vácuo acessíveis
por áudio, corridas de 2–3 min, normal vencível). Fora do escopo:
pistas novas/copa/recordes (5B/5C), combustível/pneus/pit stop/
câmbio/embreagem/clima/superfícies (subetapas seguintes) e cliente
online novo (lista/lobby/espectador aguardam o IP do servidor de
Jonathan; o protocolo online existente tem paridade completa).

A primeira versão desta subetapa foi **reprovada** pelos juízes
(gameplay 82, curvas 78, geral 84; 11 gamers 73,6). A correção
dessa reprovação foi re-julgada: gameplay/curvas/conteúdo/geral e
online **aprovados com 96**; gráficos 76, design/UI 87,
código/testes 80 e performance 84 reprovados; acessibilidade 91,
áudio 92 (teto 95 sem escuta de Jonathan em NVDA/Orca). Este
documento descreve as **correções 1 a 10** dessa rodada, com os números
medidos depois dela, sem regredir os focos aprovados. Correções de
alegações falsas das versões anteriores estão marcadas como tal.
A correção 2 foi re-julgada em gameplay 94, curvas 92, geral 93
(Farol), design/UI 94, código/testes 94, acessibilidade/áudio
93/93/92/92 e gamers foco 95,0/geral 92,9; a correção 3 foi
re-julgada com gameplay/curvas/conteúdo/geral e
gráficos/design/performance/online aprovados com 96,
código/testes 94, acessibilidade/áudio 94/93/93/93 (teto 95 sem
escuta de Jonathan em NVDA/Orca) e gamers foco 95,1/geral
93,1/produto 84,2 com bloqueantes (zona inevitável do casco
abaixo de 18 m, aviso desalinhado sem lado de fuga, pendente do
casco apagado pelo Tab, similaridades no método temporal,
`casco_pass` grave demais, item não-hashável derrubando o 3D,
teste de fonte garantindo CI vermelho e cauda/novato). A
correção 4 ataca esses pontos sem regredir os focos aprovados.
A correção 4 foi re-julgada com gameplay 92, curvas 93, conteúdo
93, geral 92; gráficos/design/performance 96, código 92, online
93; áudio 91/92/90/90 (teto 95 sem escuta de Jonathan); gamers
94,9/93,1/85,3. Bloqueantes: Farol invertido contra o novato
(nunca−novato −3,45 s, IC95 [−6,31; −1,28], pódio 25%×0) e raio
da cauda invisível (1/218 coletas do novato); fronteira de
snapshot levantando com tipos errados/inteiro gigante; casco
acertando quem freia de verdade (−28 m/s²) antes da reação e
frase de fuga mandando para a borda; spam total de oponente
2–4x o declarado. A correção 5 ataca esses pontos.

## Os seis itens

| Item | Função | Som próprio | Contrapeso |
|---|---|---|---|
| Turbo | 1,35x por 3,0 s | whoosh (`turbo.ogg`) | líder recebe pouco |
| Escudo | protege 6 s de óleo/casco/raio/colisão | clang metálico (`shield.ogg`) | não acelera |
| Óleo | poça atrás, quem passa roda | respingo (`oil.ogg`) | desviável, expira em 25 s |
| Casco | projétil à frente (alcance 330 m viajados; nasce a +2 m do dono, sai na velocidade de quem lançou, mínimo 36 m/s, acelera 7 m/s² até cruzeiro max(52, dono+14); **de perto** (alvo à frente na linha, |Δlateral| ≤ 0,55, a até 60 m) lançamento e cruzeiro são capados em relação ao alvo (lançamento ≤ alvo + 0,2 + 0,16·gap; cruzeiro ≤ alvo + 0,4 + 0,24·gap, mínimo alvo+3 — correção 5: fechamento próximo mais gentil) e o **fechamento em voo é capado dinamicamente** no fechamento de cruzeiro do lançamento em relação à velocidade **atual** do alvo, com o cap desacelerando a 45 m/s², acima do freio real de 28 m/s² (correção 5: antes 14 m/s², freada de verdade acertava antes da reação); homing lateral de 0,30/s com orçamento total de 0,60 de lateral, metade da taxa a menos de 12 m do alvo) | whir girando (`casco.ogg`), baque/clang no acerto (`casco_hit.ogg`), alarme warble de aproximação com hiss de presença medida (`casco_incoming.ogg`, correção 5) | alvo avisado por voz/som em marcos de 55/35/18 m **com o lado de fuga na frase** e desvia mudando de lado; reação de 1,2 s desvia a 12/15/18/20 m (inclusive freada real −28 m/s² tap/sustentada e lançamento desalinhado 0,55); fuga pontuada pela pista que sobra — perto da borda a frase manda cruzar para o centro, sem lado seguro diz "segure a linha e acelere"; escudo bloqueia; alvo já rodando gera evento "sem efeito" ao dono |
| Recuperação | rodando/derrapando: zera rotação/derrapagem, aderência extra 5 s, retomada até 15 m/s; saudável: mini-aderência de 5 s + mini-impulso 1,08x/1,2 s (não bloqueia a caixa) | marimba sobe-e-assenta (`recuperacao.ogg`) | piso de 15 m/s e mini-impulso curto: não é um segundo turbo |
| Raio | quem está à frente **até 260 m** anda com teto a 82% por 2,4 s | estalo com presença + bong harmônico (`raio.ogg`, remasterizado) | só do meio do pelotão para trás; escudo bloqueia; não pune líder escapado a 800 m; eventos roteados por ID, não por nome |

Pesos por posição (`_item_weights`, 8 karts): líder recebe
aproximadamente escudo 36% / óleo 26% / recuperação 17% / turbo
13% / casco 7% / raio 0% (correção 2: casco do líder entre 5% e
10% — antes 0%, líder defensivo demais com 78–86% de
escudo/óleo/recuperação; escudo já foi 51% das coletas). Correção
4 (comeback do fundo): pesos de turbo `1,0 + 4,2·frac` e de
recuperação `1,3 + 2,4·frac` (frac = posição normalizada; líder
com frac=0 intacto). Correção 5 (raio da cauda invisível): o
limiar do raio caiu de frac 0,55 para 0,38 com peso
`(frac−0,38)/0,62·2,6` — 4º de 8 entrava com ~2% das coletas,
5º ~6% e o último com **13,6%** (o doc dizia ~17%, errado:
2,6/(5,2+2,0+2,0+3,6+3,7+2,6) = 13,6%). Correção 6: limiar
0,30 com curva côncava `((frac−0,30)/0,70)^0,78·3,5` — 4º
~7,6%, 5º ~11,7%, 6º ~14,3%, último ~17,5%; líder/2º/3º
seguem com 0, alcance 260 m, teto 82% por 2,4 s e escudo
bloqueia: aparece para o fundo sem decidir sozinho nem
snowball reverso. Item de oponente próximo soa na mesma
categoria em tom por item (correção 4, recalibrado para identidade
reconhecível: turbo 0,75x, escudo 0,90x, óleo 0,80x, casco 0,70x,
recuperação 0,85x, raio 0,90x, drift-boost 0,80x;
`opponent_*` no mapa semântico): identidade de "outro" sem perder
a categoria — escudo de oponente próprio×oponente 0,76/0,89
(espectral/temporal; antes 0,15, irreconhecível). O nível posicional usa compressão tipo ping
(expoente 0,55, sem dupla atenuação): −10,6 dB relativos a 50 m
à frente, −14,3 dB a 70 m (gate de 70 m honesto), e o drift-boost
de oponente tem som próprio em tom 0,80x
(`opponent_drift_boost`). Último
recebe turbo/casco/recuperação/raio em maior proporção. A IA usa os
mesmos itens nas mesmas caixas, com critério por item e desvio de
casco; o uso de item por oponente próximo tem som posicional por
categoria (`opponent_item`; gate por categoria — casco/raio até
70 m, demais até 45 m). Correção 5 (spam total): TODOS os
`opponent_*` de evento passam por um teto compartilhado
(cooldown por oponente+categoria — 8 s no drift-boost, 6 s nos
demais — e 2,5 s global entre categorias): item, drift-boost
(gate 45 m; antes 70 m sem cooldown, 9–23/corrida fora da
conta), óleo (um som só, o da poça; antes item+poça duplicavam
no mesmo frame; gate −20<dist≤70 m), spin, shield_block e
collision (antes sem handler) com gate de 60 m. O harness conta
todos com as mesmas regras e reporta o total de eventos e,
separado, o whoosh posicional contínuo `opponent_pass` (cama de
orientação com teto próprio de 0,45–2,0 s, não alerta de
evento) e o total geral somando os dois — sem esconder spam de
evento atrás do whoosh nem o contrário.

## Ritmo e curvas (correção central)

- Caixas aos 400 m e depois a cada 700 m: oportunidade a cada
  ~21 s no ritmo médio. Quem carrega item consome a caixa sem
  pegar outro. Coleta medida: 3,4–5,2 itens por corrida.
- Corrida padrão de 2 voltas: teto 44 m/s, voltas ~10% mais curtas
  (Vale 2745 m, Serra 2585 m, Farol 2840 m — correção 3 encurtou
  as retas do Farol em ~5%, de 2990 m). Duração mediana por
  pista/perfil na seção de medições.
- **Velocidade segura absoluta restaurada.** A versão reprovada
  calculava a segura como fração do teto, e o teto 42→44 elevou a
  segura ~4,8% (curva 0,8: 23,6→24,8 m/s), embora o documento
  afirmasse que ela "não mudou" — alegação falsa, corrigida aqui e
  no docstring. Agora `curve_safe_speed` usa base absoluta de
  42 m/s, desacoplada de `MAX_SPEED`: curva 0,30→42,0; 0,5→35,8;
  0,65→30,1; 0,8→23,6; 0,9→18,8 m/s.
- **Trava de drift por entrada na curva:** quem entra acima da
  segura +3 m/s (ou já derrapando ≥0,15) não carrega drift naquela
  curva inteira, mesmo que o scrub derrube a velocidade depois;
  derrapar ≥0,65 na curva também trava e cancela a carga. Antes a
  trava era por instante e resgatava quem entrava voando
  (nunca-frear colhia 10,3 boosts/corrida; agora 1,9–2,2).
- **Excesso encarecido:** scrub superlinear a partir da segura +2
  e derrapagem proporcional ao excesso (erro pequeno de novato paga
  pouco; voar paga muito). Trecho isolado de curvas sem itens
  (8 curvas 0,5–0,9): frear 126,25 s com 8 boosts de drift contra
  nunca-frear 138,67 s com 0 boosts — diferença de 12,42 s.
- **Scrub residual do slide saturado (correção 3, alavanca do
  Farol; correção 4: 0,62 → 0,42; correção 5: 0,24 dentro de
  curva):** acima de slide 0,65 a recuperação da derrapagem é
  multiplicada por 0,42 na reta e por **0,24 dentro de curva**,
  então quem voa continua com teto efetivo baixo na reta
  seguinte e não recupera dentro da própria curva longa.
  Diagnóstico da correção 5 (solo, piloto audível): no Farol o
  novato freava ~28 s e andava a 26,1 m/s nas curvas (segura
  média 30,1) — quem freia mal/devagar pagava o tempo de freio;
  o nunca-frear tinha velocidade de curva parecida (26,3) mas
  entrava a 44, não pagava freio e recuperava o slide saturado
  (~16 s acima de 0,65) dentro das curvas longas. O scrub 0,42
  igualava a velocidade de curva dos dois sem cobrar o tempo de
  freio nem a recuperação sustentada; 0,24 em curva cobra só a
  assinatura de quem voa (slide saturado em curva), sem tocar
  quem freia (slide 0) nem reabrir a assistência moderada
  rejeitada. Varredura solo do fator em curva (sementes 1–8,
  nunca−novato): 0,42 → Farol −4,87 s; 0,28 → −0,16; **0,24 →
  Farol +3,84, Vale +1,44, Serra +11,33**; 0,22 → +4,82.
  **Assistência de recuperação ao novato foi testada e rejeitada
  pela medição (correção 4):** fator 1,35 na recuperação de slide
  moderado (até 0,65, depois só até 0,35, com/sem fácil, só do
  jogador ou de todos) fazia voar nas curvas fortes do Farol
  bater o piloto do tom (167,3–167,8 contra 168,4 s, gradiente
  invertido) e/ou piorava a cauda nas sementes de ajuste
  (só-jogador: novato pódio 4→2/48, nunca 23→25/48, treinado
  67→79%). A ajuda ao novato desta rodada é o comeback do fundo
  (itens) + scrub que cobra de quem voa, sem subsídio
  longitudinal. Diagnóstico: no Farol as curvas são longas (180–235 m)
  e as retas devolviam 44 m/s de graça — o slide saturado se
  recuperava dentro da própria curva e quem freava pagava a curva
  inteira na velocidade segura (solo sem itens/IA: Vale +5,93 s,
  Serra +4,78 s, Farol só +1,67 s para quem freia+drift). Tempo
  com slide >0,65 por corrida solo: 0,0 s treinado/novato,
  ~9–11 s nunca-frear — é a assinatura de quem voa, e é nela que
  a cobrança incide, não em geometria de curva mais forte (que
  punia quem freia). A correção 2 afirmava "meta atingida" no
  Farol a partir das sementes 700–715 (+3,19 s); em sementes
  frescas do juiz (n=48) era +1,11 s — maquiagem de semente,
  corrigida aqui e em `track.py`.
- IA com pelotão mais espalhado (correção 3): topo do normal um
  fio mais forte (treinado encostava em 75% de vitórias), meio e
  fundo mais fracos/gradientes para o novato disputar posição sem
  facilitar o topo; topo do fácil um fio mais fraco para devolver
  o acolhimento do novato sem devolver vitória ao nunca-frear.

## Drift-boost

Segurar Shift (ou C, remapeável) em curva média/forte, acelerando e
na pista, carrega dois níveis (0,90 e 1,90 de carga). Nível 1 e 2
têm timbres próprios (`drift_charge` dois plucks de madeira
660/880; `drift_charge2` vidro inarmônico desce-e-sobe
1318/988/1975 — distinguível por timbre/contorno/ritmo, não
contando plucks; similaridade entre eles 0,51), cue periódico de
carga (`drift_charging`, volume pela carga), som de perda
(`drift_lost`, vidro descendo 880/587) e feedback de falha ao
segurar sem engatar (`drift_fail`, buzz duplo 560/420 com energia
majoritária acima de 400 Hz + fala do motivo verdadeiro com
throttle de 7 s: recarregando/freando/fora-da-pista/rodando/
volante contra/reta/devagar/derrapando/rápido demais; correção 3: faixa de curva 0,30–0,35 diz "curva leve demais, segure numa curva média ou forte" e a trava por entrada rápida é exposta na view (`drift_locked`), com motivo próprio mesmo após a derrapagem recuperar). `drift_charging` mais audível (RMS alvo −14,5 dB) sem mascarar o bip (prioridade abaixo). O tutorial
ensina drift como parte inseparável da curva, junto com o freio:
no trecho isolado, frear+drift 126,25 s, frear sem drift
136,82 s, nunca-frear 138,67 s — frear sem drift só ganha
1,85 s do nunca-frear (meta alternativa de +3 s não atingida;
vale o ensino no tutorial + a diferença de 10,57 s do drift). Drift payoff (correção 5): o re-julgamento mediu on−off de
−0,41 s com IC incluindo zero, concentrado no Farol. Solo,
reduzir o arrasto do drift deu payoff ruidoso/não monotônico e
aumentar a duração do boost ajudava também quem voa no Farol e a
IA que drifta — mexer sem medição segura quebraria o gradiente
recém-desinvertido. Fica residual declarado da 5B, sem mexida
nesta rodada. Soltar na saída dispara 1,12x/0,8 s
(nível 1) ou 1,22x/1,4 s (nível 2). Custo: arrasto enquanto
carrega, carga perdida ao sair da pista/rodar/bater e recarga de
4,0 s entre boosts. A IA drifta com domínio por dificuldade
(fácil não, normal curva média/forte, difícil domina).

## Vácuo (slipstream)

Atrás de outro kart (6–38 m, alinhado até 0,38 de lateral, acima de
18 m/s), o teto sobe até +7% e a retomada acelera 20%; sustentar
2,0 s dispara impulso de 1,14x/0,7 s, com cooldown de 6 s entre
impulsos (antes +10%, 1,18x/0,8 s, sem cooldown — variava de 0 a 8
impulsos por corrida). Fala de entrada em prioridade normal (não
descartável), vento posicional repetindo a cada 0,9 s subindo até
o impulso, monotônico desde a entrada (correção 3: a entrada soa a 0,55, primeiro degrau da rampa — antes 1,0 → queda → subida) (throttle do mixer de 0,8 s: pedidos de 0/0,9/1,8 s
passam antes do impulso de 2,0 s — antes o throttle de 2,5 s
coalescia tudo num vento só), e som próprio do impulso
(`slipstream_boost`, vento arejado alto, não mais o do drift). Distribuição medida por corrida (sementes frescas da correção 4,
normal): média de 0,8 impulso para o treinado (0,67 no Vale,
0,46 na Serra, 1,38 no Farol, onde ele disputa mais tempo atrás),
1,4 para o novato e 2,3 para o nunca-frear, máximo observado de
7 numa corrida do treinado — ajuda de quem está atrás, sem
decidir sozinho. (A redação anterior dizia 0,2–0,3 para quem
lidera e máximo de 7 do nunca-frear no difícil: não batia com a
medição fresca, corrigido.)

## Aviso do casco

Posto urgente na fila de fala (`casco_incoming` 78, `raio_hit` 76,
acima de curva/fora-da-pista), frase curta com a ação e o **lado
de fuga** na frente (correção 4: "Fuja para a esquerda/direita!
Casco atrás!"; a ≤18 m "…agora! Casco colado!"; a >35 m "Casco
vindo atrás!"), som de aproximação próprio repetindo e escalando
nos marcos de 55/35/18 m, aviso por alvo (sem alarme falso fora
da linha e avisando o segundo alvo), e lançamento com rampa suave
e, de perto, fechamento capado em relação ao alvo **inclusive em
voo** (ver tabela). Medido na correção 4 (dono até alvo+14 m/s,
alvos a 25/35/44 m/s): sem desviar acerta a 1,67 s (12 m),
1,85 s (15 m), 2,00 s (18 m), 2,07 s (20 m), 2,37 s (30 m) e
2,65 s (45 m) — o casco não ficou inútil longe; **reação de
1,2 s desvia em toda a matriz 12/15/18/20 m × 25/35/44 × bônus
0/7/14**, inclusive com o alvo freando −6 m/s² (sem desviar,
freando a alvo 35: acerta a 1,58/1,75/1,88/1,95 s a
12/15/18/20 m; antes o cap congelado no lançamento acertava o
alvo freando a 20 m em 1,15 s e a zona abaixo de 18 m era
inevitável: 0,82 s a 12 m). Lançamento desalinhado (dono
deslocado 0,50/0,55 a 20 m): o limiar de aviso é o alcance do
homing (0,55), então o aviso é **imediato** (≤0,05 s) nos dois
lados, a fuga pelo lado nomeado desvia e sem desviar acerta
(antes avisava só a 0,82/1,20 s e a frase não dizia o lado).
Correção 5 (freada real e borda): cap dinâmico desacelerando a
45 m/s² (acima do freio de 28) e fechamento próximo
0,4+0,24·gap — reação de 1,2 s desvia a 12/15/18/20 m ×
25/35/44 m/s com freada −28 tap de 0,73 s, sustentada até a
reação e sustentada com piso de 12 m/s; sem desviar acerta;
útil sem desvio a 30/45 m; alvo lento a 12 m/s, gap 12, com
reação de 1,5 s também desvia (teste comportamental com física
lateral real). Limite honesto: frear até parar e continuar
freando enquanto tenta fugir perde autoridade lateral — a frase
e o tutorial mandam soltar o freio para fugir. Fuga na borda:
cada lado é pontuado pela separação alcançável após a reação,
limitada à pista (±0,92), menos o homing restante, com
penalidade para fugir para a borda próxima — alvo a
±0,7/0,85/0,95 com casco 0,5 para o centro ouve fugir para o
centro e, seguindo a frase, desvia sem sair da pista (antes
acertava a ±1,01 ou saía seguindo a frase); sem lado seguro
(separação ≤0,22) a frase é honesta: "Segure a linha e acelere!
Casco colado/atrás!" (frear não ajuda, o cap acompanha; escudo
bloqueia). Nota honesta: fugir em velocidade lateral cheia
**para o lado do casco** pode escapar por overshoot até a
borda; a frase nomeia o lado seguro, que desvia com menos
deslocamento. Desvio dentro de
curva forte (0,8, física real, reação 1,2 s, 20 m): foge para
dentro e para fora nos dois sentidos de curva; sem fugir acerta.
`time_to_hit` integra a rampa. Lançamento já dentro de 55 m gera
UMA frase (sem rajada de marcos) e o **som** (não a frase) repete
no marco de 18 m; quem entra de fora escala 55 → 35 → 18 m.
Quando o casco cruza o alvo fora da linha, o alvo ouve o som de
passagem `casco_pass` do lado do cruzamento (sem frase) e o dono
ouve "{nome} desviou do seu casco!" no cruzamento, sem esperar o
fim do alcance de 330 m. Posto maior interrompe fala de curva/
fora-da-pista **e status/item_query (Tab/F3/I)** após 0,55 s, na
chegada e no flush de pendentes, inclusive um segundo casco:
aviso de casco começa a ≤0,6 s da chegada, provado com relógio
falso nesses contextos. Correção 4: casco **pendente** (durante
fala de curva) não é mais apagado por Tab/menu/repeat/item_query
— ele fala já e o pedido espera como pendente; casco **falando**
não é cortado por esses pedidos. Menu/status atrasam só a frase
do casco (estimativa de fala calibrada na correção 5: 0,15 +
len/24 a 180 ppm = 1,57 s na frase do casco, contra 2,43 s
estimados e ~1,4 s reais antes — sem backend que reporte o fim,
o Tab não espera mais a estimativa inflada; backend Prism que
reporta o fim libera antes). Segundo casco com um pendente não
substitui o primeiro em silêncio: funde em "Dois cascos atrás!
{frase do primeiro}", mantendo a fuga do mais próximo. Provado com relógio falso nos quatro contextos:
curva falando → casco pendente → Tab/menu/F3/I 0,2 s depois →
casco sai a 0,3 s e o pedido fala depois, nada some.

## HUD e cena

Painel de item de 308 px com nome, tecla Espaço e estados em
duas colunas de 141 px com rótulos curtos (ESCUDO, DRIFT,
ADERÊNCIA, RAIO: LENTO, VÁCUO, DRIFT NÍVEL 2 — medidos na fonte
real DejaVu/Liberation Bold nas escalas 1,0/1,15/1,3 com e sem
fonte grande, sem vazar; antes "RAIO: VOCÊ ESTÁ LENTO" vazava).
Barra de drift em linha própria abaixo da última linha de status
(topo ≥ fim da última linha +4 px, painel +20 px quando
drifting; antes cruzava os glifos). Histerese anti-piscada **por
conteúdo** (correção 3): linhas e barra expiram 2,5 s após o
último frame em que aquele conteúdo existiu, mesmo com item ativo
segurando o painel — antes cada frame com item renovava os prazos
e o painel nunca encolhia, com barra zerada enganosa; provado com
relógio falso a 60 fps (drift+item → 10 s só item: rows=0,
bar=False, painel visível pelo item) e o inverso anti-piscada.
Cobertura em 1024×720 **por configuração** (pior caso, 6 estados
+ barra): padrão 18,6%; fonte grande 21,2%; escala 1,15 23,4%
(26,9% com fonte grande); escala 1,3 29,0% (32,4% com fonte
grande) — teto declarado por configuração, testado. Item
desconhecido vindo de snapshot é validado contra os seis itens na
normalização (inválido → sem held, sem exceção; antes `ValueError`
derrubava o 3D para pseudo-3D; correção 4: item **não-hashável**
— `["casco"]`, `{"id": "casco"}` — também não levanta
`TypeError`, e players/opponents/pools/projectiles de tipo errado
são ignorados em vez de derrubar a normalização, cuja docstring
promete nunca levantar). HUD, fala e 3D tratam item desconhecido
do mesmo jeito gracioso: "sem item", sem tecla Espaço e sem ícone
(antes o painel dizia "Banana" com tecla, o ícone caía no alias de
óleo e o held 3D sumia). A zona anti-sobreposição de nomes
deriva do retângulo real do painel e da escala (antes fixa
284×124, menor que o painel de 308–446×198–287). Correção 5 (fronteira de snapshot): `_race_view`,
`_apply_snapshot`, fala de evento, HUD/status e render
sanitizam todo campo vindo do snapshot — float seguro com
`OverflowError` (inteiro gigante 10**400 não desliga mais o
3D), listas/dicts seguros (`players=123`, `pools=123`,
`events=123` ignorados), ints seguros de lap/countdown/posição
(`lap="dois"` após volta numérica não levanta), nomes seguros
e `known_item` também na fala de `item_box`/`item_used` (item
desconhecido vira "Item!"/silêncio, nunca "['casco']!"/"Banana!"/
"123!"); fuzz leve determinístico de tipos sobre snapshot/
eventos/view no teste da correção 5. O fallback de
fonte sem pilha usa o mesmo tamanho real 0,68x do nominal (antes
o nominal cheio vazava — correção 4 alinhou também
`Game._refresh_fonts`/`Game._font`, provado com pygame falso
registrando os tamanhos pedidos). O teste de largura dos rótulos
mede com a **fonte real do pygame** (já presente na CI via
`requirements.txt`, em qualquer sistema; antes exigia Pillow +
caminho de fonte só-Linux e garantia CI vermelho, inclusive no
job Windows): a asserção de largura não foi enfraquecida e a
simulação `CI=true` sem Pillow passa. Em cena: casco em voo com
volume e rotação convertido pela ponte `to_render3d_mesh` e
cacheado (antes a malha crua de `models3d` derrubava o 3D para
pseudo-3D no primeiro casco e o item guardado sumia em
`except: pass` — ambos corrigidos e testados no batch real a
5/20/60 m), LOD por tamanho projetado (LOD0 só <15 m, LOD1
15–40 m, LOD2 ≥40 m; faces da peça: casco 380/222/108, raio
320/212/128, held em LOD2 ≤140 nos seis itens; cena de 8 karts
com raio guardado + 3 cascos sob teto de 6000 faces processadas
em teste), item guardado sobre o kart nos seis itens, anel
anular de verdade (16 quads, centro vazado) de recuperação e
vácuo, zigue-zague de raio, faíscas de drift, bolha de escudo e
chamas de boost — cor nunca é o único identificador (sempre há
par sonoro/falado). Caixa de item visual única na lateral física
real (centro desenhado conferido no batch). Ícones fallback sem
`art.py` têm formas próprias para os seis itens (chamadas de
desenho registradas com pygame falso em teste).

## Online (protocolo existente)

Drift atravessa cliente→servidor→`OnlineRace` no protocolo
existente; snapshot completo (boost_factor/origem, drifting/carga,
slipstream_factor/tempo, slide, dono de poças e projéteis); raio
roteado por ID (duas "Ana" não se confundem); casco em alvo já
rodando emite evento ao dono; Tab online e offline fala escudo
ativo e origem do impulso. Provado com teste de integração
headless de dois clientes reais em socket, além dos testes de
protocolo. Cliente online novo (lista/lobby/espectador) continua
aguardando o IP do servidor de Jonathan. Socket de teste que
gerava `ResourceWarning` (arquivo do cliente lento) agora fecha
no cleanup.

## Acessibilidade e sons

Um som por significado, mapa semântico sem reuso fora dele
(impulso do vácuo, perda de carga e casco vindo ganharam sons
próprios), explicação falada na primeira coleta, tutorial de
drift/vácuo/itens, Tab completo, Prism primeiro, bip de curva e
anti-fadiga intactos (prioridade do `drift_charge` abaixo do bip).
Dezoito arquivos de sinais curtos são **síntese original do projeto**
(`tools/gerar_sons_5a.py`, sem sample externo; casco/casco_hit
também viraram síntese na correção 2), com origem e SHA-256 em
`CREDITOS_AUDIO.md` (73/73 conferindo, teste automatizado). Raio
remasterizado: LUFS -15,4, pico verdadeiro -7,0 dBTP, crista
8,4 dB, 18% da energia abaixo de 250 Hz e 55% em 800–2500 Hz
(antes LUFS -20,5, 85% abaixo de 250 Hz, crista 15,3 dB).
Similaridade medida em **dois métodos** (correção 4, matriz de 29 sinais na correção 5;
reproduzível com `tools/medicao_similaridade.py`, requer numpy +
ffmpeg): espectral (cosseno de vetor log de 24 bandas log
100–12000 Hz, média removida) e temporal (log-mel 24 bandas mel
100–8000 Hz, quadros de 25/10 ms normalizados a 32 quadros +
envelope RMS com peso 2, cosseno com média removida). Os números
temporais dos juízes não são reproduzíveis exatamente sem os
parâmetros deles; o método aqui é declarado e reproduzível, e os
redesenhos também foram checados num método alternativo mais
exigente (média+desvio+envelope) durante o desenvolvimento.
Redesenhos da correção 4 (síntese original, sem sample externo):
`slipstream` virou vento agudo 1700–4600 Hz (era 350–1400);
`casco_incoming` virou warble 420±120 Hz a 9 Hz + hiss tremulado
2800–5200 Hz, 0,55 s (não mais 3 pulsos como o freio);
`recuperacao` virou marimba 523/659/784/1047 + sub-seno de
261 Hz, 0,75 s; `oil`/`oil_2`/`oil_3` viraram splash sintetizado
(glug grave + gotas 1600–3600 Hz, 0,7 s; antes Freesound CC0);
`casco_pass` virou whoosh descendente 1200–3000→500–1300 Hz +
baque de 170 Hz (centroide 255 Hz/94% ≤400 Hz, na banda do motor
→ **1326 Hz, 7% ≤400 Hz**, 0,45 s). Correção 5 (presença
medida, não alegada): `drift_charging` tinha 88% da energia
≤250 Hz, centroide 267 Hz e 0,1% em 1800–3500 Hz — o clique foi
reforçado e agora mede **17,2% em 1800–3500 Hz, centroide
692 Hz** (RMS alvo −14,5 dB, arquivo −14,5 dB; volume no jogo
0,55→1,0 pela carga, prioridade abaixo do bip); o hiss do
`casco_incoming` media ~1% acima de 1800 Hz e agora mede
**13,5% acima de 1800 Hz (3,5% em 1800–3500), centroide
1011 Hz**. Descrições do mapa/créditos atualizadas
(`casco_incoming` warble+hiss, óleo splash em campo). Variantes
`shield_2`/`shield_3`/`item_used`/`opponent_shield` entraram na
matriz (29 sinais). Pares críticos (espectral/temporal), todos
≤0,80 nos dois métodos: brake_warning×casco_incoming 0,35/0,15;
curve_announce×casco_incoming 0,62/0,29;
curve_announce×recuperacao 0,68/0,29;
casco_incoming×recuperacao 0,43/0,26;
brake_warning×slipstream −0,10/0,24; oil×slipstream 0,19/0,13;
oil×opponent_pass 0,05/0,21; casco_pass×casco_incoming
0,24/0,31; casco_pass×curve 0,30/0,11; casco_pass×offroad
0,00/0,38; item_used×shield 0,41/0,60; item_used×item_box
−0,05/0,26; item_used×casco_incoming 0,72/0,30;
shield_3×turbo 0,61/0,56; opponent_shield×casco_incoming
0,32/0,24; opponent_shield×curve −0,02/0,11. Pares espectrais
>0,80 declarados (temporal sempre ≤0,71, separação por
contexto/prioridade/duração/pan): curve_announce×shield_3
0,90/0,60 (colisão pré-existente revelada pela inclusão da
variante, não criada nesta correção — pluck de curva com pan do
lado × clang de escudo do próprio kart), casco_incoming×casco
0,83/0,53 (mesma família: alarme atrás × whir do lançamento à
frente), turbo×item_used 0,84/0,44 e lap×item_used 0,81/0,49
(varreduras ascendentes de confirmação do próprio kart),
shield_2×shield_3 0,83/0,71 (variantes do mesmo escudo),
slipstream×item_box 0,80/0,19; no temporal o único par >0,80 é
shield×opponent_shield 0,89 (mesmo clang a 0,90x, identidade de
oponente por desenho). Nenhuma colisão nova foi criada nesta
correção. Tons de oponente recalibrados (ver seção dos itens):
recuperação de oponente longe do alarme (×casco_incoming
0,38/0,23) e escudo de outro reconhecível (0,76/0,89). O CI
ganhou job próprio de similaridade (Ubuntu, numpy + ffmpeg
provisionados, testes de similaridade/presença sem skip);
pygame é dependência declarada (`requirements.txt`, CI) e
espeak-ng é fallback opcional do sistema, ausente neste
ambiente de medição — nenhuma escuta é fingida.

Matrizes completas dos dois métodos (29 sinais, variantes incluídas):

```
Matriz espectral (cosseno log 24 bandas, média removida):
          0     1     2     3     4     5     6     7     8     9    10    11    12    13    14    15    16    17    18    19    20    21    22    23    24    25    26    27    28
  0 curve         1.00  0.47  0.37 -0.22  0.32  0.46 -0.27  0.06  0.22  0.03  0.40  0.19  0.55  0.68  0.00  0.33  0.55  0.06  0.79  0.71 -0.69  0.18  0.70 -0.11  0.30  0.32  0.31 -0.01 -0.02
  1 curve_announ  0.47  1.00  0.55  0.56  0.62  0.53  0.26  0.61  0.34  0.15  0.68  0.67  0.77  0.53  0.27  0.22  0.60  0.63  0.39  0.77 -0.05  0.45  0.41  0.19  0.78  0.75  0.90  0.64  0.29
  2 item_near     0.37  0.55  1.00  0.38  0.03  0.03  0.37  0.33  0.19  0.37  0.34  0.39  0.49  0.50  0.31  0.32  0.38  0.39  0.45  0.68 -0.22  0.16  0.36 -0.23  0.56  0.32  0.39  0.22  0.09
  3 brake_warnin -0.22  0.56  0.38  1.00  0.35  0.09  0.70  0.75  0.41  0.50  0.54  0.59  0.44 -0.16  0.50  0.16  0.29  0.68 -0.10  0.33  0.46  0.40 -0.15  0.33  0.63  0.54  0.63  0.68  0.56
  4 casco_incomi  0.32  0.62  0.03  0.35  1.00  0.83 -0.02  0.65  0.43 -0.08  0.43  0.28  0.40  0.19  0.03  0.25  0.68  0.65  0.22  0.27  0.00  0.69  0.24  0.48  0.24  0.61  0.59  0.72  0.32
  5 casco         0.46  0.53  0.03  0.09  0.83  1.00 -0.17  0.42  0.28 -0.27  0.34  0.29  0.47  0.32 -0.01  0.16  0.66  0.55  0.37  0.29 -0.23  0.56  0.38  0.47  0.17  0.50  0.43  0.46  0.11
  6 casco_hit    -0.27  0.26  0.37  0.70 -0.02 -0.17  1.00  0.39  0.03  0.39  0.17  0.33  0.20 -0.07  0.23  0.02  0.02  0.40  0.02  0.30  0.17 -0.07 -0.10  0.00  0.46  0.08  0.24  0.26  0.22
  7 turbo         0.06  0.61  0.33  0.75  0.65  0.42  0.39  1.00  0.50  0.46  0.57  0.63  0.57 -0.06  0.46  0.35  0.57  0.70 -0.03  0.27  0.36  0.66  0.07  0.59  0.50  0.66  0.61  0.84  0.60
  8 shield        0.22  0.34  0.19  0.41  0.43  0.28  0.03  0.50  1.00  0.40  0.38  0.43  0.54  0.15  0.41  0.30  0.48  0.39  0.15  0.26  0.20  0.56 -0.01  0.27  0.15  0.35  0.38  0.41  0.76
  9 oil           0.03  0.15  0.37  0.50 -0.08 -0.27  0.39  0.46  0.40  1.00  0.34  0.50  0.38 -0.11  0.74  0.69  0.16  0.23  0.19  0.28  0.05  0.27  0.09  0.12  0.26  0.15  0.08  0.31  0.45
 10 recuperacao   0.40  0.68  0.34  0.54  0.43  0.34  0.17  0.57  0.38  0.34  1.00  0.49  0.73  0.29  0.38  0.22  0.61  0.34  0.25  0.56  0.04  0.49  0.35  0.42  0.64  0.67  0.77  0.57  0.30
 11 raio          0.19  0.67  0.39  0.59  0.28  0.29  0.33  0.63  0.43  0.50  0.49  1.00  0.80  0.16  0.47  0.32  0.37  0.56  0.16  0.46  0.14  0.33  0.05  0.34  0.58  0.62  0.58  0.53  0.38
 12 drift_charge  0.55  0.77  0.49  0.44  0.40  0.47  0.20  0.57  0.54  0.38  0.73  0.80  1.00  0.51  0.40  0.27  0.64  0.42  0.45  0.69 -0.12  0.38  0.39  0.35  0.68  0.63  0.70  0.44  0.38
 13 drift_charge  0.68  0.53  0.50 -0.16  0.19  0.32 -0.07 -0.06  0.15 -0.11  0.29  0.16  0.51  1.00 -0.10  0.17  0.38  0.06  0.70  0.71 -0.62  0.05  0.71 -0.24  0.37  0.13  0.33 -0.05 -0.21
 14 drift_chargi  0.00  0.27  0.31  0.50  0.03 -0.01  0.23  0.46  0.41  0.74  0.38  0.47  0.40 -0.10  1.00  0.65  0.31  0.36  0.18  0.29  0.07  0.29  0.16  0.24  0.24  0.17  0.22  0.28  0.47
 15 drift_boost   0.33  0.22  0.32  0.16  0.25  0.16  0.02  0.35  0.30  0.69  0.22  0.32  0.27  0.17  0.65  1.00  0.45  0.41  0.54  0.35 -0.38  0.40  0.46  0.05  0.02  0.15  0.01  0.27  0.19
 16 drift_lost    0.55  0.60  0.38  0.29  0.68  0.66  0.02  0.57  0.48  0.16  0.61  0.37  0.64  0.38  0.31  0.45  1.00  0.59  0.47  0.50 -0.18  0.44  0.44  0.43  0.41  0.63  0.60  0.49  0.29
 17 drift_fail    0.06  0.63  0.39  0.68  0.65  0.55  0.40  0.70  0.39  0.23  0.34  0.56  0.42  0.06  0.36  0.41  0.59  1.00  0.21  0.39  0.17  0.61  0.09  0.20  0.37  0.66  0.58  0.76  0.38
 18 slipstream    0.79  0.39  0.45 -0.10  0.22  0.37  0.02 -0.03  0.15  0.19  0.25  0.16  0.45  0.70  0.18  0.54  0.47  0.21  1.00  0.74 -0.83  0.07  0.80 -0.21  0.21  0.17  0.15 -0.10 -0.13
 19 slipstream_b  0.71  0.77  0.68  0.33  0.27  0.29  0.30  0.27  0.26  0.28  0.56  0.46  0.69  0.71  0.29  0.35  0.50  0.39  0.74  1.00 -0.46  0.17  0.67 -0.21  0.66  0.45  0.62  0.23  0.09
 20 opponent_pas -0.69 -0.05 -0.22  0.46  0.00 -0.23  0.17  0.36  0.20  0.05  0.04  0.14 -0.12 -0.62  0.07 -0.38 -0.18  0.17 -0.83 -0.46  1.00  0.20 -0.73  0.28  0.07  0.24  0.22  0.44  0.49
 21 lap           0.18  0.45  0.16  0.40  0.69  0.56 -0.07  0.66  0.56  0.27  0.49  0.33  0.38  0.05  0.29  0.40  0.44  0.61  0.07  0.17  0.20  1.00  0.11  0.31  0.12  0.53  0.42  0.81  0.50
 22 item_box      0.70  0.41  0.36 -0.15  0.24  0.38 -0.10  0.07 -0.01  0.09  0.35  0.05  0.39  0.71  0.16  0.46  0.44  0.09  0.80  0.67 -0.73  0.11  1.00 -0.03  0.23  0.16  0.20 -0.05 -0.29
 23 error        -0.11  0.19 -0.23  0.33  0.48  0.47  0.00  0.59  0.27  0.12  0.42  0.34  0.35 -0.24  0.24  0.05  0.43  0.20 -0.21 -0.21  0.28  0.31 -0.03  1.00  0.17  0.37  0.26  0.39  0.29
 24 casco_pass    0.30  0.78  0.56  0.63  0.24  0.17  0.46  0.50  0.15  0.26  0.64  0.58  0.68  0.37  0.24  0.02  0.41  0.37  0.21  0.66  0.07  0.12  0.23  0.17  1.00  0.57  0.77  0.43  0.32
 25 shield_2      0.32  0.75  0.32  0.54  0.61  0.50  0.08  0.66  0.35  0.15  0.67  0.62  0.63  0.13  0.17  0.15  0.63  0.66  0.17  0.45  0.24  0.53  0.16  0.37  0.57  1.00  0.83  0.72  0.31
 26 shield_3      0.31  0.90  0.39  0.63  0.59  0.43  0.24  0.61  0.38  0.08  0.77  0.58  0.70  0.33  0.22  0.01  0.60  0.58  0.15  0.62  0.22  0.42  0.20  0.26  0.77  0.83  1.00  0.69  0.35
 27 item_used    -0.01  0.64  0.22  0.68  0.72  0.46  0.26  0.84  0.41  0.31  0.57  0.53  0.44 -0.05  0.28  0.27  0.49  0.76 -0.10  0.23  0.44  0.81 -0.05  0.39  0.43  0.72  0.69  1.00  0.50
 28 opponent_shi -0.02  0.29  0.09  0.56  0.32  0.11  0.22  0.60  0.76  0.45  0.30  0.38  0.38 -0.21  0.47  0.19  0.29  0.38 -0.13  0.09  0.49  0.50 -0.29  0.29  0.32  0.31  0.35  0.50  1.00

Legenda: 0=curve, 1=curve_announce, 2=item_near, 3=brake_warning, 4=casco_incoming, 5=casco, 6=casco_hit, 7=turbo, 8=shield, 9=oil, 10=recuperacao, 11=raio, 12=drift_charge, 13=drift_charge2, 14=drift_charging, 15=drift_boost, 16=drift_lost, 17=drift_fail, 18=slipstream, 19=slipstream_boost, 20=opponent_pass, 21=lap, 22=item_box, 23=error, 24=casco_pass, 25=shield_2, 26=shield_3, 27=item_used, 28=opponent_shield

Pares > 0,80:
  curve_announce x shield_3: 0.90
  casco_incoming x casco: 0.83
  turbo x item_used: 0.84
  slipstream x item_box: 0.80
  lap x item_used: 0.81
  shield_2 x shield_3: 0.83

Matriz temporal (log-mel 24 bandas x 32 quadros + envelope RMS, média removida):
          0     1     2     3     4     5     6     7     8     9    10    11    12    13    14    15    16    17    18    19    20    21    22    23    24    25    26    27    28
  0 curve         1.00  0.24  0.35  0.16 -0.04  0.08  0.15 -0.07  0.08  0.09  0.11  0.03  0.33  0.43  0.06  0.22  0.37  0.12  0.33  0.42 -0.47  0.21  0.44  0.09  0.11  0.28  0.20  0.09  0.11
  1 curve_announ  0.24  1.00  0.19  0.25  0.29  0.16  0.24  0.26  0.30  0.12  0.29  0.45  0.42  0.18  0.13 -0.03  0.25  0.45  0.12  0.32  0.14  0.08  0.06  0.42  0.44  0.51  0.60  0.30  0.25
  2 item_near     0.35  0.19  1.00  0.35  0.06  0.11  0.69  0.25  0.63  0.72  0.69  0.50  0.59  0.59  0.63  0.45  0.53  0.26  0.29  0.17  0.13  0.40  0.54  0.52  0.53  0.60  0.35  0.54  0.61
  3 brake_warnin  0.16  0.25  0.35  1.00  0.15  0.29  0.39  0.32  0.37  0.47  0.56  0.33  0.28  0.37  0.36  0.26  0.45  0.07  0.24  0.02  0.15  0.44  0.26  0.67  0.42  0.35  0.35  0.46  0.37
  4 casco_incomi -0.04  0.29  0.06  0.15  1.00  0.53 -0.03  0.36  0.25  0.07  0.26  0.26  0.23  0.01  0.06  0.01  0.24  0.25  0.13 -0.07  0.21  0.23  0.03  0.31  0.31  0.35  0.42  0.30  0.24
  5 casco         0.08  0.16  0.11  0.29  0.53  1.00 -0.08  0.30  0.13  0.07  0.25  0.03  0.23  0.14  0.01  0.08  0.35  0.10  0.39 -0.10  0.01  0.35  0.11  0.33  0.21  0.18  0.25  0.27  0.11
  6 casco_hit     0.15  0.24  0.69  0.39 -0.03 -0.08  1.00  0.21  0.63  0.67  0.56  0.60  0.44  0.39  0.68  0.50  0.38  0.28  0.11  0.18  0.12  0.24  0.43  0.48  0.47  0.51  0.26  0.45  0.55
  7 turbo        -0.07  0.26  0.25  0.32  0.36  0.30  0.21  1.00  0.47  0.28  0.43  0.52  0.31 -0.03  0.34  0.09  0.26  0.20 -0.01 -0.02  0.54  0.38  0.04  0.40  0.40  0.55  0.56  0.44  0.45
  8 shield        0.08  0.30  0.63  0.37  0.25  0.13  0.63  0.47  1.00  0.67  0.69  0.73  0.55  0.22  0.69  0.25  0.52  0.34 -0.06 -0.14  0.46  0.42  0.33  0.57  0.55  0.78  0.48  0.60  0.89
  9 oil           0.09  0.12  0.72  0.47  0.07  0.07  0.67  0.28  0.67  1.00  0.80  0.53  0.41  0.37  0.74  0.52  0.48  0.21  0.13 -0.04  0.21  0.34  0.47  0.69  0.43  0.51  0.18  0.58  0.67
 10 recuperacao   0.11  0.29  0.69  0.56  0.26  0.25  0.56  0.43  0.69  0.80  1.00  0.60  0.51  0.45  0.60  0.35  0.52  0.28  0.12 -0.04  0.34  0.48  0.39  0.77  0.57  0.62  0.41  0.63  0.70
 11 raio          0.03  0.45  0.50  0.33  0.26  0.03  0.60  0.52  0.73  0.53  0.60  1.00  0.51  0.16  0.49  0.23  0.30  0.33 -0.08  0.01  0.45  0.24  0.18  0.49  0.63  0.72  0.55  0.48  0.67
 12 drift_charge  0.33  0.42  0.59  0.28  0.23  0.23  0.44  0.31  0.55  0.41  0.51  0.51  1.00  0.44  0.38  0.15  0.51  0.17  0.20  0.20  0.13  0.23  0.34  0.39  0.48  0.58  0.49  0.48  0.47
 13 drift_charge  0.43  0.18  0.59  0.37  0.01  0.14  0.39 -0.03  0.22  0.37  0.45  0.16  0.44  1.00  0.25  0.33  0.43 -0.01  0.38  0.19 -0.17  0.36  0.42  0.45  0.26  0.23  0.17  0.33  0.23
 14 drift_chargi  0.06  0.13  0.63  0.36  0.06  0.01  0.68  0.34  0.69  0.74  0.60  0.49  0.38  0.25  1.00  0.59  0.48  0.29  0.12  0.01  0.23  0.38  0.41  0.49  0.38  0.51  0.21  0.46  0.70
 15 drift_boost   0.22 -0.03  0.45  0.26  0.01  0.08  0.50  0.09  0.25  0.52  0.35  0.23  0.15  0.33  0.59  1.00  0.26  0.25  0.37  0.11 -0.29  0.36  0.41  0.31 -0.01  0.15 -0.11  0.18  0.24
 16 drift_lost    0.37  0.25  0.53  0.45  0.24  0.35  0.38  0.26  0.52  0.48  0.52  0.30  0.51  0.43  0.48  0.26  1.00  0.20  0.25 -0.02  0.01  0.47  0.49  0.51  0.35  0.55  0.31  0.56  0.45
 17 drift_fail    0.12  0.45  0.26  0.07  0.25  0.10  0.28  0.20  0.34  0.21  0.28  0.33  0.17 -0.01  0.29  0.25  0.20  1.00  0.09  0.17  0.05  0.09  0.08  0.19  0.21  0.43  0.29  0.25  0.37
 18 slipstream    0.33  0.12  0.29  0.24  0.13  0.39  0.11 -0.01 -0.06  0.13  0.12 -0.08  0.20  0.38  0.12  0.37  0.25  0.09  1.00  0.38 -0.32  0.22  0.19  0.25  0.19  0.01  0.13  0.06 -0.10
 19 slipstream_b  0.42  0.32  0.17  0.02 -0.07 -0.10  0.18 -0.02 -0.14 -0.04 -0.04  0.01  0.20  0.19  0.01  0.11 -0.02  0.17  0.38  1.00 -0.26 -0.06  0.14 -0.05  0.12  0.08  0.28  0.01 -0.14
 20 opponent_pas -0.47  0.14  0.13  0.15  0.21  0.01  0.12  0.54  0.46  0.21  0.34  0.45  0.13 -0.17  0.23 -0.29  0.01  0.05 -0.32 -0.26  1.00  0.13 -0.24  0.30  0.43  0.47  0.49  0.38  0.50
 21 lap           0.21  0.08  0.40  0.44  0.23  0.35  0.24  0.38  0.42  0.34  0.48  0.24  0.23  0.36  0.38  0.36  0.47  0.09  0.22 -0.06  0.13  1.00  0.26  0.50  0.28  0.35  0.28  0.49  0.41
 22 item_box      0.44  0.06  0.54  0.26  0.03  0.11  0.43  0.04  0.33  0.47  0.39  0.18  0.34  0.42  0.41  0.41  0.49  0.08  0.19  0.14 -0.24  0.26  1.00  0.32  0.15  0.36  0.10  0.26  0.33
 23 error         0.09  0.42  0.52  0.67  0.31  0.33  0.48  0.40  0.57  0.69  0.77  0.49  0.39  0.45  0.49  0.31  0.51  0.19  0.25 -0.05  0.30  0.50  0.32  1.00  0.58  0.52  0.42  0.61  0.55
 24 casco_pass    0.11  0.44  0.53  0.42  0.31  0.21  0.47  0.40  0.55  0.43  0.57  0.63  0.48  0.26  0.38 -0.01  0.35  0.21  0.19  0.12  0.43  0.28  0.15  0.58  1.00  0.61  0.68  0.48  0.53
 25 shield_2      0.28  0.51  0.60  0.35  0.35  0.18  0.51  0.55  0.78  0.51  0.62  0.72  0.58  0.23  0.51  0.15  0.55  0.43  0.01  0.08  0.47  0.35  0.36  0.52  0.61  1.00  0.71  0.63  0.75
 26 shield_3      0.20  0.60  0.35  0.35  0.42  0.25  0.26  0.56  0.48  0.18  0.41  0.55  0.49  0.17  0.21 -0.11  0.31  0.29  0.13  0.28  0.49  0.28  0.10  0.42  0.68  0.71  1.00  0.46  0.48
 27 item_used     0.09  0.30  0.54  0.46  0.30  0.27  0.45  0.44  0.60  0.58  0.63  0.48  0.48  0.33  0.46  0.18  0.56  0.25  0.06  0.01  0.38  0.49  0.26  0.61  0.48  0.63  0.46  1.00  0.60
 28 opponent_shi  0.11  0.25  0.61  0.37  0.24  0.11  0.55  0.45  0.89  0.67  0.70  0.67  0.47  0.23  0.70  0.24  0.45  0.37 -0.10 -0.14  0.50  0.41  0.33  0.55  0.53  0.75  0.48  0.60  1.00

Legenda: 0=curve, 1=curve_announce, 2=item_near, 3=brake_warning, 4=casco_incoming, 5=casco, 6=casco_hit, 7=turbo, 8=shield, 9=oil, 10=recuperacao, 11=raio, 12=drift_charge, 13=drift_charge2, 14=drift_charging, 15=drift_boost, 16=drift_lost, 17=drift_fail, 18=slipstream, 19=slipstream_boost, 20=opponent_pass, 21=lap, 22=item_box, 23=error, 24=casco_pass, 25=shield_2, 26=shield_3, 27=item_used, 28=opponent_shield

Pares > 0,80:
  shield x opponent_shield: 0.89

Pares críticos (espectral / temporal, aceite <= 0,80 nos dois):
  brake_warning x casco_incoming: 0.35 / 0.15
  curve_announce x casco_incoming: 0.62 / 0.29
  curve_announce x recuperacao: 0.68 / 0.29
  casco_incoming x recuperacao: 0.43 / 0.26
  brake_warning x slipstream: -0.10 / 0.24
  oil x slipstream: 0.19 / 0.13
  oil x opponent_pass: 0.05 / 0.21
  casco_incoming x curve: 0.32 / -0.04
  drift_boost x recuperacao: 0.22 / 0.35
  drift_lost x slipstream_boost: 0.50 / -0.02
  slipstream_boost x turbo: 0.27 / -0.02
  drift_lost x drift_fail: 0.59 / 0.20
  drift_charge x drift_charge2: 0.51 / 0.44
  raio x drift_charging: 0.47 / 0.49
  drift_charging x drift_fail: 0.36 / 0.29
  casco_pass x casco_incoming: 0.24 / 0.31
  casco_pass x curve: 0.30 / 0.11
  casco_pass x offroad: -0.00 / 0.38
  item_used x shield: 0.41 / 0.60
  item_used x item_box: -0.05 / 0.26
  item_used x casco_incoming: 0.72 / 0.30
  shield_3 x turbo: 0.61 / 0.56
  opponent_shield x casco_incoming: 0.32 / 0.24
  opponent_shield x curve: -0.02 / 0.11

Identidade de oponente (tom por item):
  turbo (0.75x): proprio x oponente 0.77/0.71; oponente x curve -0.32; oponente x casco_incoming 0.36/0.41
  shield (0.9x): proprio x oponente 0.76/0.89; oponente x curve -0.02; oponente x casco_incoming 0.32/0.24
  oil (0.8x): proprio x oponente 0.65/0.92; oponente x curve -0.16; oponente x casco_incoming -0.31/0.05
  casco (0.7x): proprio x oponente 0.57/0.55; oponente x curve 0.19; oponente x casco_incoming 0.72/0.45
  recuperacao (0.85x): proprio x oponente 0.68/0.92; oponente x curve 0.12; oponente x casco_incoming 0.38/0.23
  raio (0.9x): proprio x oponente 0.76/0.82; oponente x curve 0.14; oponente x casco_incoming 0.44/0.27
  drift_boost (0.8x): proprio x oponente 0.60/0.70; oponente x curve 0.17; oponente x casco_incoming 0.01/-0.04

drift_charging: centroide 692 Hz, 17.2% da energia em 1800-3500 Hz, 17.5% acima de 1800 Hz

casco_incoming: centroide 1011 Hz, 3.5% da energia em 1800-3500 Hz, 13.5% acima de 1800 Hz

casco_pass: centroide 1326 Hz, 7% da energia <=400 Hz, duração 0.45 s
```

**Nenhum asset do Top Speed foi copiado:** a cópia daquele
repositório segue barrada pela verificação de risco do ambiente e
a reutilização continua pendente/documentada (autorização de
Jonathan registrada; falta liberação do ambiente). **Escuta humana
com NVDA/Orca continua sendo o teto honesto** para acessibilidade
e sonoplastia acima de 95 — as medições acima são de arquivo e de
simulação, não de escuta.

## Medições

Harness `tools/balance_etapa1.py` via
`tools/medicao_5a_correcao5.py` (dt 1/60, 7 oponentes, piloto
audível com drift e os seis itens). Ajuste nas sementes
43000–43007 (normal) e 43000–43003 (fácil), além do solo 1–8 e
das varreduras de fator 0,28/0,26 em 44000–44007/45000–45007
(treinado 71%/83% e Farol nunca−novato +2,52/+6,23 s — variância
de semente domina o fator; mantido 0,24 do solo). **Sementes
frescas de aceite declaradas antes de rodar, fora de todas as já
usadas (incl. 21000–21023, 88000–88003, 880000+, 31000+, 99001+):
normal 47000–47015 (n=16/pista, n=48/célula geral), fácil
47000–47007 (n=8/pista, n=24/célula)**, sem ajuste nelas. IC95
de Wilson para vitória; IC95 da mediana pareada por bootstrap
(4000 reamostras). O perfil novato do harness segura o drift
sempre, por isso colhe ~12 boosts — artefato do piloto
simulado, não do jogo.

| célula (geral, 3 pistas) | n | vitória (IC95) | pódio | último | pos. med. | tempo med. |
|---|---|---|---|---|---|---|
| fácil novato | 24 | 3/24 12% (4–31%) | 79% | 0% | 2,5 | 191,2 s |
| fácil treinado | 24 | 24/24 100% (86–100%) | 100% | 0% | 1 | 176,6 s |
| fácil nunca-frear | 24 | 0/24 0% (0–14%) | 8% | 0% | 5 | 200,2 s |
| normal novato | 48 | 1/48 2% (0–11%) | 25% | 0% | 4 | 191,3 s |
| normal treinado | 48 | 37/48 77% (63–87%) | 94% | 0% | 1 | 177,4 s |
| normal nunca-frear | 48 | 0/48 0% (0–7%) | 4% | 0% | 5 | 195,8 s |

Pareado fresco (mesma pista/semente, mediana de nunca−perfil):
**Farol normal n=16: nunca−novato +3,82 s, IC95 [+0,66; +9,74]**,
nunca mais rápido em 3/16, pódio 0%×0% — aceite do Farol
atingido nas duas vias (IC ≥0 e pódio nunca ≤ novato); era
−3,45 s [−6,31; −1,28] e pódio 25%×0 no re-julgamento.
Vale +5,57 s [+3,67; +10,12], Serra +6,00 s [+3,80; +8,78],
**geral +4,74 s [+3,73; +8,55]**, nunca mais rápido em 5/48.
Nunca−treinado: Farol +17,21 s [+14,35; +21,32], geral
+19,72 s [+17,84; +21,35], **nunca mais rápido em 0/48**
(era 2/48, ambos no Farol). Fácil desinvertido mantido:
nunca−novato +11,66 s [+8,79; +17,27], novato pódio 79% e
vitória 12%, nunca vitória 0% e pódio 8%. Líder intacto:
treinado coletou raio 0 vezes e escudo/óleo seguem dominantes
nas coletas dele. Treinado geral 77% ficou um fio acima da
faixa-alvo de 40–75% (37/48; 36/48 seria 75%, IC95 63–87%
inclui a faixa; no ajuste 43000–43007 foi 62%) — declarado sem
maquiagem, variância de semente, sem mexida cosmética pós-fresco.

Duração mediana por pista/perfil (normal fresco): Vale
treinado 164,8 s, novato 177,0 s; Serra treinado 177,4 s,
novato 192,5 s; Farol treinado 180,1 s, novato 194,2 s.
Treinado geral 177,4 s dentro de 2–3 min; novato geral 191,3 s
segue acima de 3 min — residual declarado, sem piora material
vs. os ~192,5 s do re-julgamento.

Raio da cauda fresco (normal): novato coletou raio **5 vezes em
217 coletas** (Vale 3, Serra 2, Farol 0), nunca-frear **16 em
205** (6/6/4), treinado 0 em 196 — antes 1/218 do novato.
Aparece mensuravelmente para o fundo sem decidir sozinho
(novato vitória 2%, pódio 25%; o Farol do novato ainda não
colheu raio nestas sementes, declarado).

Spam total de oponente fresco (normal, média/corrida, todas as
categorias contadas com as regras do handler): eventos
treinado 10,4 (item 3,3, drift-boost 4,1, óleo 0,4, spin 0,8,
shield_block 0,1, collision 1,6), novato 17,0 (5,4/7,1/1,0/
1,5/0,1/1,9), nunca 15,1 (4,7/6,9/0,9/1,0/0,0/1,5); por pista
7,1–18,1. Antes: drift-boost sozinho 9–23 sem cooldown, óleo
duplicado e total 2–4x o declarado (gamers 14–27) — agora o
drift-boost audível é 3,1–7,6 por célula e o total de eventos
fica na faixa dos gamers sem voltar ao silêncio. O whoosh
posicional contínuo `opponent_pass`, contado à parte, soma
54–148/corrida conforme a célula (cama de orientação com teto
próprio, volume posicional; total geral eventos+pass
61–166) — declarado, não escondido; se a escuta de Jonathan
achar a cama densa, o teto do pass é a alavanca da 5B.
Coleta de itens: ~4,3–5,9 por corrida no normal fresco.

Residuais declarados da correção 5: (1) treinado 77% fresco, um
fio acima da faixa 40–75% (IC inclui a faixa; ajuste 62%);
(2) duração do novato acima de 3 min (191,3 s) e raio do novato
ainda raro no Farol (0/85 coletas na pista); (3) drift payoff
neutro no IC, residual da 5B sem mexida que quebrasse o
gradiente; (4) pares espectrais declarados na seção de sons
(curve_announce×shield_3 0,90/0,60 pré-existente revelado pela
variante, casco_incoming×casco 0,83/0,53, turbo/lap×item_used
0,84/0,44 e 0,81/0,49, shield_2×shield_3 0,83/0,71,
slipstream×item_box 0,80/0,19), para escuta cega; (5) cama do
`opponent_pass` densa em contagem (54–148/corrida), teto de
escuta; (6) frear até parar e seguir freando perde autoridade
lateral contra o casco — a frase manda soltar o freio e fugir;
(7) teto de escuta de Jonathan em NVDA/Orca para
acessibilidade/áudio acima de 95; (8) assets do Top Speed
pendentes (bloqueio de ambiente, nenhum copiado); (9) cliente
online novo aguardando o IP do servidor de Jonathan.

## Correção 6 (re-julgamento da correção 5)

Sementes de ajuste 520000+ (não são aceite); aceite fresco
declarado antes de rodar, fora de todas as usadas: normal
540000–540031 (n=32/pista/perfil, n=96/perfil), fácil e difícil
540000–540015 (n=48/perfil). Ferramenta:
`tools/medicao_5a_correcao6.py`; JSONs em `tools/`.

Gameplay: (1) Farol — recuperação do slide saturado em curva
×0,24 → ×0,19 (só saturado em curva; slide moderado sem
subsídio/punição, quem freia intacto). Fresco normal, Farol:
nunca−novato mediana **+9,81 s, IC95 [+7,31; +12,72]**, nunca
mais rápido **0/32**, pódio nunca 0% ≤ novato 12% (juiz:
+4,23 [−0,66; +6,32], 12/32, empate 6,2%). (2) Topo do normal
mais forte: skills do topo 0,895/0,955/0,98 → 0,93/0,98/0,995,
meio recua um fio (0,78/0,83 → 0,77/0,815) para compensar o
pódio do novato, fator de curva da IA do normal 0,99 → 1,0
(na segura, nunca acima; subir só skill não movia Vale/Serra
no ajuste). Perseguição rubber mais cedo/forte foi testada e
recuada (derrubava pódio do novato). Fresco: treinado
**52% (n=96, IC95 42–62%)**, dentro da faixa 40–75% (juiz
80,2%); por pista Vale 56%, Serra 75%, Farol 25%; liderança
63% do tempo (juiz 92,4%); nunca mais rápido que treinado
**0/96**. (3) Novato normal: pódio **22%** (juiz 19,8%), mas
vitória **0/96** e duração mediana geral 191,1 s (Serra
191,8 s, Farol 193,7 s) — **residual declarado para decisão
de Jonathan**, sem maquiagem: encurtar Serra/Farol para
≤180 s exigiria mexer em voltas/comprimento (design) ou
subsídio de velocidade, fora do cirúrgico. Acolhimento do
fácil intacto: novato vitória 23%, pódio 88%; nunca vitória
0%, pareado nunca−novato +17,36 s [+15,39; +18,78]. Difícil
sem regressão: treinado 42%, nunca mais rápido que treinado
0/48. (4) Raio: limiar frac 0,30, curva côncava (ver seção
dos itens; último 17,5%, e o doc antigo errava ~17% quando o
peso real da correção 5 era 13,6%). Fresco normal: novato
**21/440 = 4,8%** das coletas (faixa 4–6%; juiz 2,4%),
treinado 0/426, líder/2º/3º seguem com peso 0. Drift payoff
segue residual declarado da 5B.

Fronteira/escala: tetos físicos em toda fronteira (players
≤32, oponentes ≤31, pools/projéteis/eventos ≤64, lobby ≤32),
strings id/nome/boost_source/race_state truncadas ou restritas
a valores conhecidos, cache de cor com chave truncada,
`race_total_laps` sem reconstruir view, `player_finished`/
`finished`/`sync_lobby` com nome/id/int seguros (laps ≤10),
latência com float seguro, anúncio de voltas limitado,
`handle_line` com JSON profundo (RecursionError) virando linha
inválida sem derrubar a thread (cliente e servidor), render
com clamp de distância/tempo/estados, rect nas dimensões da
tela, nome truncado, countdown/track_index inteiros seguros.
CI de similaridade roda as classes das correções 2–6 e falha
se qualquer teste pular nesse job.

Fila/casco: casco interrompe repeat/menu/status falando e
começa ≤0,6 s da chegada (relógio falso); segundo/terceiro
casco fundem mantendo a fuga do mais próximo, sem inverter,
dizendo dois/três/vários corretamente; fuga em curva prefere
o lado de dentro quando a separação basta (volante 0,85 e 1,0
em curva 0,65/0,8 desvia sem sair da pista; fugir para fora
saía a lateral 1,01–1,04); casco contra alvo acelerando
acompanha a velocidade atual do alvo no cruzeiro efetivo
(teto 68 m/s, fechamento capado inalterado): sem desviar
acerta em <6 s nos casos medidos, desviando com reação de
1,2 s escapa, freando a −28 m/s² escapa; point-blank ≤6 m
segue residual declarado.

Cama `opponent_pass`: gate 38 → 22 m, intervalos globais
1,0 s (passando) / 2,4 s (nearest <12 m) / 4,0 s (demais),
cooldown por oponente de 8 s exceto passagem real; motores
posicionais dos três mais próximos até 60 m preservam
presença longe. Fresco normal, média/corrida: treinado 20
(gap mediano 5,6 s), novato 29 (4,0 s), nunca 34 (3,1 s);
por célula 14–38 (juiz: 83–127). `drift_charging` com volume
0,75+0,25·carga (antes 0,55+0,45·carga); cues de drift sob a
cama (pass nos 0,45 s anteriores): treinado 2,9 de 67,
novato 4,5 de 85, nunca 2,4 de 39 por corrida. Par residual
`curve_announce × shield_3` (espectral 0,90, temporal ≤0,80)
declarado para escuta; nenhum asset de áudio alterado nesta
correção (SHA conferido nos testes de créditos). Teto de
escuta de Jonathan em NVDA/Orca permanece para áudio/
acessibilidade acima de 95.

## Correção 7 cirúrgica (re-julgamento da correção 6)

Sem mexer em balanceamento/duração/drift payoff (residuais
novato vitória ~0-1%, duração ~191 s e drift payoff seguem
para decisão de Jonathan/5B, declarados, não maquiados).
Sem asset de áudio novo, sem cliente online novo, Prism e bip
intactos.

UID/fusão de cascos (bloqueante): o evento `casco_incoming`
levava `id(proj)` (~1,35e14) e o handler clampava int a 1e12
-- todos os cascos viravam o mesmo id, o 2º/3º era silenciado
como escalada e a fuga invertia após a estimativa. Agora o
projétil tem uid sequencial estável do processo (offline e
online/servidor; snapshot traz `id`/`projectile_id`, evento
idem, protocolo compatível), o cliente preserva distinção de
id antigo grande (até 63 bits vira string decimal distinta;
gigante hostil vira `None`, nunca clamp que funde) e snapshot
antigo sem id nunca inventa "dois cascos". Provado pelo
handler real com quatro projéteis reais lançados por
`_use_item`: dois/três/vários fundem mantendo a fuga do mais
próximo, sem flip; marco do mesmo projétil não conta.
Auditoria de `id()` como identidade: os demais são chaves
internas com objeto vivo (kart/alvo/fonte/pista/espectador/
processo), nunca serializados nem clampados; a poça de óleo
ganhou uid próprio porque `_oil_warned` guardava `id(pool)`
e poça nova reusando o endereço nascia "já avisada".

Fronteira offline/lobby/cliente: `_finish_offline` com
posição `safe_int` 1..99 e tempo `safe_float` 0..1e7 (lista/
string/inf/gigante não viram fala nem `OverflowError`);
`_room_players` com teto de 32 e nome seguro truncado (escala
50 mil players/nomes gigantes em <1 s no teste);
`net_client` normaliza `results` (lista capada de dicts ou
`None`) e `dnf` (ids seguros capados), nunca crus; countdown
float clampado a 0..98 antes do `int()` (snapshot e render);
`_TrackAdapter`/caches do render com teto de 512 segmentos,
nome truncado e comprimento capado. Fuzz hostil/escala nesses
caminhos com orçamento de tempo nos testes.

Cama `opponent_pass`/métrica: orçamento por janela móvel de
60 s além do intervalo -- máximo 8 whoosh/janela, presença
perto sem cruzar no máximo 5 (3 vagas reservadas para
passagem real); motores posicionais dos três mais próximos
(até 60 m) intactos, orientação perto preservada. Métrica do
harness corrigida para a janela real do arquivo (0,95 s; era
0,45 s e subcontava). Fresco normal (sementes 560000-560031,
n=96/perfil, declaradas antes de rodar; ferramenta
`tools/medicao_5a_correcao7.py`): média/corrida treinado
12,3, novato 17,6, nunca 19,4 (juiz correção 6: cauda até
~50); máximo por corrida 22/24/25; gap mediano geral 4,8 s
nos três perfis (cauda era 2,42 s); pior janela de 60 s = 8
(o teto); fração da corrida sob a cama média 6,7%/8,9%/9,3%,
máxima 11,9% (era ~24% na cauda). Por pista (média/máx):
Vale 12,9/19, 16,7/23, 17,1/22; Serra 8,9/19, 19,4/24,
21,4/25; Farol 15,0/22, 16,8/23, 19,6/24
(treinado/novato/nunca). Cues de drift sob a cama na janela
real de 0,95 s, por corrida: treinado 4,4 de 68, novato 6,3
de 85, nunca 3,6 de 38 (pior célula: Serra novato 10,3 de
96) -- número honesto com a janela certa, maior que o da
métrica antiga porque a janela dobrou, não porque a cama
cresceu. Grade de fuga em curva ampliada (piloto que solta o
volante após separar, reação 1,2 s): 1344 casos, 6 acertos
(0,4%; número sem ferramenta que o reproduzisse -- grade
definida e remedida na correção 8 abaixo, que substitui este
número), fuga para dentro preferida quando a separação basta;
sem mexida nova na fuga -- forçar mais dentro quebraria
borda/freada nos casos em que dentro não separa (residual
declarado). Teto de escuta de Jonathan em NVDA/Orca permanece
para áudio/acessibilidade acima de 95.
Fresco fácil/difícil (560000-560015, n=48/perfil): cama média
fácil 7,8/15,9/21,2 e difícil 16,2/19,3/14,9
(treinado/novato/nunca), máximo por corrida ≤26, pior janela
60 s = 8, fração sob a cama média ≤9,8% e máxima 13,2%;
drift sob a cama (0,95 s) fácil 2,6/64, 5,0/81, 3,0/31 e
difícil 6,0/68, 6,4/86, 3,7/42 por corrida. JSON completo em
`tools/medicao_5a_correcao7_fresco.json`.

## Correção 8 cirúrgica (re-julgamento da correção 7)

Sem mexer em balanceamento/duração do novato/drift payoff
(residuais para decisão de Jonathan/5B), sem cliente online
novo (aguarda IP), sem assets Top Speed, Prism e bip intactos,
sem asset de áudio novo.

Fusão de cascos pela base mais próxima (bloqueante): o
`speak()` só recebia `casco_id` e a frase fundida mantinha a
fuga do PRIMEIRO casco -- longe 55 m fuga esquerda falando +
colado 18 m fuga direita 0,2 s depois virava "Dois cascos
atrás! Fuja para a esquerda! Casco vindo atrás!" (direção e
urgência erradas; idem pendente atrás de curva e pares
centro<->lateral, em que o "segure a linha" longe silenciava o
lateral perto e vice-versa). Agora o handler passa
distância/`time_to_hit`/marco ao `speak()` e a base fundida
(contagem dois/três/vários + fuga/urgência) é a do casco mais
próximo, falando ou pendente; distância manda e o tempo até
acertar desempata distâncias iguais (casco colado fechando
devagar pelo cap dinâmico segue sendo a ameaça nomeada, como
na correção 7). Perto->longe não inverte. Marco do mesmo
projétil e id desconhecido nunca inventam contagem, mas
atualizam a fuga se forem estritamente mais próximos. Ids
antigos gigantes (~1,35e14) seguem fundindo com a base do
perto. Provado pelo handler real nos dois sentidos, centro e
lateral, e nos contextos Tab/F3/countdown com o casco
começando a <=0,6 s da chegada (relógio falso); countdown não
apaga mais casco pendente nem corta a frase do casco (espera
na fila, como Tab/F3/menu).

Pendente não-casco preservado: a fusão apagava o pendente
(casco falando + raio pendente + segundo casco = raio nunca
falado; idem volta/fora da pista). Agora há fila segura atrás
do pendente (teto 6, mesmo key substitui, casco nunca sai):
fusão e interrupções urgentes preservam quem espera, o casco
não atrasa, e o pendente fala depois da frase do casco
terminar (o piso de 55% cortaria a palavra da direção na
frase fundida longa). Casco pendente também não é mais
apagado por nenhum outro urgente.

Reset de corrida completo: `_reset_race_audio_state` limpava
só pendente/throttle e o primeiro casco da corrida nova
fundia com o casco falando da anterior ("Dois cascos" falso
dentro da janela de fala; exposto em online/reconexão para
sala nova). Agora limpa pendente, fila, busy/floor, chave/
posto/texto atuais e contagem/base/ids/urgência do casco;
countdown e menu da corrida nova falam do zero (o anúncio da
pista é a primeira fala após o reset).

Menores: id string maior que 64 chars vira hash SHA-256
truncado (truncar em 64 fundia ids com o mesmo prefixo); id
float integral seguro (<=2^53, ex.: 1,35e14 via JSON/JS) é
aceito como o int exato, float não integral/inf/NaN segue
`None`. Grade de fuga em curva reproduzível em
`tools/grade_fuga_curva.py` (8 curvas × 7 laterais × 6 gaps ×
2 ganhos × 2 lados do dono = 1344 casos, reação 1,2 s, piloto
que solta o volante após separar): 0 acertos, 48 casos
raspando |lateral| 1,003 em curva 0,5 com o alvo na borda
externa (residual declarado, sem mexida na fuga). Cama
`opponent_pass`: o orçamento satura por desenho em pelotão
denso -- janela móvel de 60 s com teto 8 (presença perto sem
cruzar usa 5, 3 vagas reservadas para passagem real); quando
satura, whoosh novo espera a janela deslizar e os motores
posicionais dos 3 mais próximos (até 60 m) seguem dando
presença. Drift sob a cama (janela real de 0,95 s, medição da
correção 7): cues de drift caem sob whoosh em 4,4 de 68
(treinado), 6,3 de 85 (novato) e 3,6 de 38 (nunca) por
corrida no fresco normal; nenhum asset novo foi criado para
isso -- `drift_charging` segue abaixo do bip em prioridade e
o teto da cama é a alavanca declarada se a escuta reprovar.
Residuais: escuta NVDA/Orca de Jonathan e penhasco seguem
decisão dele; drift payoff segue para a 5B.

## Correção 9 cirúrgica (re-julgamento da correção 8)

Sem mexer em balanceamento/duração do novato/drift payoff
(residuais para decisão de Jonathan/5B), sem cliente online
novo (aguarda IP), sem assets Top Speed, Prism e bip intactos,
sem asset de áudio novo. Testes em
`tests/test_etapa5a_correcao9.py` (um por defeito).

Toggle de acessibilidade: `_set_accessibility(False)` limpa o
estado do casco FALANDO pelo mesmo helper de F4/reset
(busy/piso/chave/posto/texto e contagem/base/ids/urgência) e
descarta casco/countdown pendentes, mas preserva os demais
pendentes (raio/volta/menu) com a idade pausada enquanto
desligado (teto de pausa 10 s; desligado por mais tempo, o
aviso expira em vez de falar velho ao religar). F2 off->on não
funde falso ("Dois cascos" da frase silenciada) nem perde o
raio que esperava atrás do casco.

Fila de fala precisa: teto de 6 pendentes, texto capado em
1200 chars/2400 bytes, chave capada em 64 chars e mapa de
throttle com teto de 64 chaves. Ordem: casco à frente dos
não-cascos; urgente à frente de normal/low frescos (raio não
espera frase de item) e atrás dos urgentes que já esperam
(FIFO); normal atrás de urgente/normal e à frente de low;
low na cauda. Anti-starvation: normal pulado 2 vezes ou
esperando >=3 s fala antes do próximo urgente não-casco, e
normal/low pendentes não são mais apagados por urgente
pendente nem por interrupção (menu principal após sair do
online com casco pendente fala depois do casco e do aviso de
desconexão). `max_age` de urgente/normal não corre atrás de
fala/fila: a espera estimada entra na entrada e cada fala que
começa renova quem espera pela estimativa dela, com teto
acumulado de renovação de 12 s (spam não mantém aviso vivo
para sempre; triple casco+raio+volta+fora da pista com fusão
fala inteiro, em ordem, sem atrasar o casco fundido).
Countdown é a exceção: não renova, expira em <=1,2 s
("Vai!" <=1,5 s) e o número novo substitui o velho na fila --
não fala "2" após 1,9 s atrás do casco. Overflow genérico
descarta o candidato de menor prioridade/posto mais antigo
que não seja protegido (casco/raio/óleo à frente/menu); se o
item novo é o candidato, ele não entra. Atualizar pendente
throttlado vale o texto novo, mas a idade renova no máximo
2 s após a primeira chegada (cauda capada).

Menores de fusão: sem id e/ou sem urgência comparável no
pendente repete a frase após 0,55 s (`not_before`), sem
inventar "dois", um repeat só (spam sem id não enfileira
repetições); handler sem distância/marco passa urgência
desconhecida (None) em vez dos 40 m inventados que invertiam
a base conhecida de 55 m -- urgência conhecida vence
desconhecida, desconhecida nunca vence conhecida; casco
extra longe com a frase "Vários..." idêntica (contagem/fuga
sem mudar) atualiza o estado em silêncio, sem repetir a
frase nem renovar a idade.

UID por corrida/sala: projétil e óleo têm contadores da
própria Race/OnlineRace começando em 1 (revanche inclusive),
não mais o contador global do processo da correção 7, que
quebrava o determinismo (mesma seed, `projectile_id`
diferentes; `test_same_seed_same_race` vermelho). Dentro da
corrida os ids distinguem; entre corridas/salas simultâneas
podem repetir -- escopo é a corrida/sala, documentado em
`PROTOCOLO.md` (cliente só numa sala por vez, reset de fusão
ao entrar; snapshot traz `projectiles[].projectile_id` e
`pools[].id`). Mesma seed gera mesmos eventos/snapshot mesmo
com outra corrida no meio. Ids fundidos guardam só os
últimos 8 (busca O(1) prático, contagem capada em 99):
servidor hostil com 500 ids distintos não trava nem repete
frase (1/Dois/Três/Vários e silêncio). Id int 5, string "5"/
"005" e float 5.0 normalizam para o mesmo projétil; string
não numérica ganha namespace `s:` e id longo vira hash `h:`,
sem colisão entre literal `h:<digest>` e hash de id longo.

Fácil/nunca-frear: a expectativa <=3 de
`test_offline_race_runs_to_the_finish` era da Etapa 1,
anterior à punição aprovada de quem nunca freia -- o piloto
simples do teste acelera sempre e nunca freia, e terminou em
5º de 6. Medição fresca da correção 9 (sementes
970000-970003 x 3 pistas, piloto audível do harness, fácil,
n=12/perfil): novato pódio 83% (10/12), vitória 25%,
mediana 2º, tempo mediano 192,6 s; nunca-frear pódio 8%
(1/12), vitória 0%, mediana 5,5º, 208,8 s, +19,27 s pareado
contra o novato e mais rápido em 0/12. O fácil segue
acolhedor para quem freia e cobra quem nunca freia (idem
correções 5/6), então nenhum balanceamento foi mexido: o
teste agora cobra a faixa honesta 4-6 (fora do pódio, sem
ser último), com a evidência registrada no próprio teste.

Residuais: escuta NVDA/Orca de Jonathan e penhasco seguem
decisão dele; drift payoff e duração do novato seguem para
a 5B; cliente online novo aguarda o IP do servidor.

## Correção 10 cirúrgica (re-julgamento da correção 9)

Overflow não derrota mais o anti-starvation: normal
envelhecido (pulado >=2 vezes ou esperando >=3 s) é protegido
no teto de 6 como casco/raio/óleo/menu. Na sequência exata do
juiz (casco falando; item, raio, volta, posição, spin, curva
enchendo a fila), a colisão genérica não evicta mais o item
pulado 2x nem urgente anterior (FIFO entre urgentes: quem não
cabe é o novo; spam de chaves distintas idem, só `low` sai
para genérico) e o countdown seguinte entra evictando só o
menor posto não-protegido (posição, posto 40).

Som do casco coalescido com a fala fundida: `speak()` devolve
se algo audível foi falado/enfileirado/atualizado, e evento
fundido em silêncio (`Vários...` idêntico, marco do mesmo
projétil, escalada coalescida) não toca o alarme. Dentro dos
0,55 s do `casco_incoming.ogg` (teto de 1 voz), só marco
estritamente mais perto que o melhor já ouvido no episódio
(colado/marco novo) redispara; spam de 500/50 mil ids
distintos = 4 falas e no máximo 4 alarmes (medido 1), spam
`sound_only` com lados alternados/marcos em ciclo idem.
Dois/três legítimos, colado e progressão de marcos
55/35/18 seguem audíveis sem atrasar. Escalada em rajada
(<0,12 s, mesma base) coalesce na frase final a 0,55 s em
vez de gaguejar 1/dois/três/vários; base nova (outra fuga ou
colado) cancela o adiamento e fala já.

Fácil/nunca-frear sem maquiagem: o piloto determinístico do
teste (seed 42) termina em 5º de 6, então o assert apertou
de 4-6 para 4-5 (fora do pódio e sem ser último, como o
comentário já dizia). A medição 970000 ficou reproduzível:
comando `python3 tools/medicao_5a_correcao10.py`, artefato
`tools/medicao_5a_correcao10_970000.json` (sementes
970000-970003 x 3 pistas, fácil, novato/nunca, n=12/perfil):
novato pódio 10/12 (83%), vitória 3/12, mediana 2º, tempo
mediano 192,6 s; nunca pódio 1/12 (8%), vitória 0, mediana
5,5º, 208,8 s; pareado nunca-novato mediana +19,27 s, nunca
mais rápido em 0/12. Nenhum balanceamento/duração/drift
payoff foi mexido.

Id numérico normaliza antes do hash, sem teto de padding:
`"000...005"` com 100 ou 10000 zeros é o projétil 5, não um
segundo casco hasheado; gigante com padding hasheia a forma
canônica (variantes coincidem, distintos seguem distintos,
literal `h:<digest>` não colide).

Menores: pausa do toggle por tipo (raio pausa 3 s -- toggle
de 14-15 s expira o raio velho ao religar; menu pausa 60 s,
defensável) e teto absoluto de atualidade por tipo no flush
(fora da pista/curva/colisão/spin/óleo 6 s: o triple a
5,05 s segue falando, direção mais velha expira; posição/
raio 8 s, volta/item 10 s, menu sem teto). Distância/marco/
tempo negativos são desconhecidos, nunca 0 = colado. Spam de
status/item_query/menu/repeat não faz o normal expirar:
exceção ao anti-starvation só até 4 pulos ou 6 s de espera,
depois o normal fala antes e o pedido logo depois (countdown
e force seguem exceção: countdown expira sozinho em <=1,2 s,
force é pedido explícito da tela de acessibilidade; F3 só usa
force com a acessibilidade desligada). Snapshot da correção 9
com asserts incondicionais (projétil/poça existem, id 1),
revanche com itens reais reusados e doc do protocolo cobrada
pela semântica inteira, não só pela palavra "escopo".

Residuais: escuta NVDA/Orca de Jonathan e penhasco seguem
decisão dele; drift payoff e duração do novato seguem para
a 5B; cliente online novo aguarda o IP do servidor.
