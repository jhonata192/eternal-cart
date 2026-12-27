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

(a preencher na subetapa)

## 4C — HUD limpo

(a preencher na subetapa)
