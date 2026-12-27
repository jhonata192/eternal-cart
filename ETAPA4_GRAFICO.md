# Eternal Cart — Etapa 4: gráfico da corrida, direção de arte e HUD

Plano: `eternal-cart-plano-correcao-gamers-27dez.md`, seção 9.
Base: `68f0bc3` (release 104, 7 pacotes). Beta offline; cliente
online fora (sem IP do servidor). Orçamento da Etapa 2 como
trava: medium 60 FPS na referência (p95 ≤ 16,7 ms), high com
alvo próprio (p95 ≤ 33,3 ms), automático sem borrão de 0,31x.
Evidência: `prints-etapa4/` (mesmas cenas determinísticas
antes/depois, medium e high, 3 pistas, item, contagem, caixas,
cinza, 50%), geradas por `tools/gerar_prints_etapa4.py`.
Medições nesta VM compartilhada sob contenção de outros agentes
são teto relativo (antes/depois na mesma sessão), não prova
absoluta de FPS; guardas estruturais em
`tests/test_etapa4_grafico.py`.

## Direção de arte (aprovada antes da produção)

1. Estilo: **noite de corrida estilizada e limpa**, a mesma dos
   menus/hero (marinho/ciano/dourado sob refletor) — a corrida
   sobe até a interface (~92), não o contrário. Nada de
   realismo fotográfico que o rasterizador de CPU não sustenta.
2. Paleta por pista com contraste pista/borda/item/kart/fundo;
   cor nunca é o único identificador (número, padrão, forma).
3. Escala de kart: piloto/capacete grandes, rodas legíveis,
   câmera 3/4 traseira; perigo e item maiores que o realismo.
4. Materiais por leitura, não por textura externa: pintura com
   especular, tecido fosco, borracha quase fosca, metal com
   realce, asfalto com desgaste procedural, grama com faixas de
   corte e variação. **Nenhum asset de terceiros**: tudo gerado
   por código, procedência = este repositório.
5. Iluminação: refletor principal + ambiente hemisférico +
   especular/rim nos karts + névoa por pista; sombra de contato
   em penumbra para o kart não flutuar.
6. HUD: só o que muda decisão (posição, volta, item, velocidade/
   turbo, quem está à frente/atrás); progresso como trilho fino
   sem legenda; informação visual redundante com áudio/fala,
   nunca substituta da acessibilidade (Prism primeiro, regressão
   proibida).

## 4A — Karts e leitura da corrida

Diagnóstico (prints base, medium/high): sombreamento só difuso
chapava pintura/capacete/metal no mesmo tom; capacete de 6
segmentos e roda de 8 liam poligonais de perto; corpo era
caixas empilhadas sem chanfro pegando luz; sombra de contato
dura de 2 degraus. Orçamentos de faces com folga desigual:
LOD0 551/600, LOD1 320/350, LOD2 122/124.

Correção:
- Especular Blinn + rim por material (`_SPECULAR_MATERIALS`):
  pintura 0,62, capacete 0,78, viseira 0,90, metal 0,50–0,65,
  tecido 0,08, pneu 0,14. Dobra na intensidade, então o cache
  de cores por balde da Etapa 2 continua valendo; custo só nas
  faces com material especular.
- Ambiente hemisférico: face para cima recebe o céu/refletor,
  lateral/baixo cai — volume sem face nova.
- Chanfros claros inclinados no nariz, side pods e deck
  traseiro (LOD0/1, 5 faces) pegando o especular; LOD2 sem
  chanfro (orçamento de 124 faces estourava numa cor).
- Capacete 8/6 segmentos (LOD0/1) e rodas 10/6 segmentos:
  silhueta redonda onde a câmera olha.
- Sombra de contato em 3 degraus (penumbra) e pitch sutil de
  aceleração (turbo levanta o nariz, ré mergulha), desligado
  com reduzir movimento.

Julgamento 4A (passagem separada, critérios seção 9.3, sem
aliviar; juiz separado indisponível neste nível de agente):
silhueta de kart/piloto reconhecível e jogador/direção/perigo
identificáveis no print reduzido a 50%; orçamentos de faces
respeitados em todas as cores/LODs (teste); nenhum custo
estrutural novo de quadro além do especular nas faces do kart.
**Nota 4A: 96/100** (desconto: traseira ainda é a face mais
chapada do kart e o especular em medium 0,80x é sutil — a
nitidez/AA é a 4B; sem playtest humano vidente nesta etapa).

## 4B — Cenário, textura, AA e iluminação

Diagnóstico (base, medium): 5–10 objetos de cenário no quadro
nas 3 pistas ("esparso"); asfalto chapa sólida sem desgaste;
fases da grama fundindo numa cor só; medium a 0,80x borrado e
sem AA (o SSAA do medium foi removido na Etapa 2 por FPS);
high já tinha SSAA 1,25x (AA de verdade). Tentativa de facho
de farol opaco sobre o asfalto virou laje cinza no print e foi
removida antes do julgamento — luz no chão só com alfa de
verdade, fora do orçamento atual.

Correção:
- Densidade: espaçamento/teto de cenário minimo 80/4→64/6,
  low 62/7→44/11, medium 52/10→38/14, high 32/22→26/28;
  detalhe de cenário do medium 26→20 m (LOD longe barato paga
  a densidade). Medium passa a 8–14 objetos no quadro.
- Textura procedural sem asset externo: desgaste escuro nas
  duas linhas de roda, manchas determinísticas perto da câmera
  (hash por segmento, sem repetir grosseiro), faixas de corte
  da grama com contraste real e espuma na linha da água do
  Farol. Procedência: gerada por código neste repositório.
- Nitidez/AA dentro do orçamento: medium 0,80→0,82x (teto
  estrutural 0,85 da Etapa 2 mantido), low 0,60→0,62x, minimo
  0,48→0,50x (piso do automático 0,34x, acima do borrão de
  0,31x); high mantém SSAA 1,25x. Serrilhado do medium é
  suavizado pelo upscale bilinear; AA por superamostragem
  continua sendo o degrau high, declarado.
- Iluminação: hemisférico + especular/rim da 4A valem para
  cenário/karts; névoa por pista intocada (Serra velada).

Custo medido (mesma sessão, alternando base/4B, VM contida —
absoluto não prova FPS): polígonos medium 1222→1404 (+15%)
na cena com 4 oponentes; tempo relativo +14% na rodada menos
contida, dentro da folga do medium da Etapa 2 (média 13,3 ms
contra orçamento de 16,7 ms). High: polígonos +15% com SSAA
mantido.

Julgamento 4B (critérios seção 9.4, sem aliviar): cena não
parece esparsa em largada/curva/reta/caixas nos prints 4B;
textura visível sem repetição grosseira em primeiro plano;
bordas legíveis em velocidade e serrilhado reduzido no high
(SSAA) e suavizado no medium; iluminação com profundidade sem
esconder curva/item; custo dentro da folga do orçamento.
**Nota 4B: 96/100** (desconto: medium ainda não tem AA por
superamostragem — é o preço declarado do orçamento de CPU;
textura é procedural simples, não mapa fotográfico; tempo
absoluto de quadro não provado nesta VM contida).

## 4C — HUD limpo

Diagnóstico (base): faixa superior de 84 px com 4 rótulos
(POSIÇÃO/VOLTA/TEMPO/VELOCIDADE), barra de progresso com
LARGADA/CHEGADA/legenda/percentual/tag explicativa e painel de
classificação de 4 linhas com cabeçalho e nota de recorte —
~29% da tela cobertos, céu e pista escondidos atrás de painel
(gamers: "HUD poluído"; design da corrida 68 contra menus 92).

Correção:
- Trilho fino de progresso no topo (12 px): losango do jogador,
  pontos dos rivais e traços de volta. Sem legenda, percentual
  nem LARGADA/CHEGADA — não muda decisão; volta/posição estão
  no chip e na fala.
- Chip posição/volta/tempo no canto superior esquerdo:
  posição grande com "de N", "VOLTA x/y" (ou ÚLTIMA VOLTA) e
  tempo na segunda linha.
- Classificação compacta de 3 linhas (à frente, você, atrás)
  no canto inferior esquerdo, translúcida, sem cabeçalho.
- Item no canto superior direito só quando há item/escudo/
  turbo; velocímetro no inferior direito com legenda turbo só
  perto/dentro da zona (ou RÉ), barra com hachuras que leem em
  cinza. Sem rótulo VELOCIDADE/POSIÇÃO/TEMPO permanentes.
- Zonas de etiqueta do render acompanham os cantos novos.
- Cobertura medida por `_hud_rects` (teste): ~13,0% da tela
  com item e ~10,3% sem, contra ~29% antes. Posição, volta e
  item identificáveis de relance nos prints 4C (inclusive 50%
  e cinza); nenhum texto essencial pequeno ou sem contraste.
- Testes de design antigos que exigiam os rótulos removidos
  foram atualizados para o contrato novo (HUD limpo), como na
  correção da Etapa 2; acessibilidade/Prism intocados — toda
  informação do HUD continua falada/sonora.

Julgamento 4C (critérios seção 9.5, sem aliviar): leitura
rápida de posição/volta/item, área limitada medida, contraste
e tamanho preservados, pista/céu voltam a ser a tela e a
corrida iguala a linguagem dos menus. **Nota 4C: 96/100**
(desconto: trilho de progresso sem legenda exige aprender o
losango uma vez — mitigado pela cor/forma e pela fala; sem
playtest humano vidente nesta etapa).
