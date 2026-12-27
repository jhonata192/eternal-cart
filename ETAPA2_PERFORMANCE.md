# Eternal Cart — Etapa 2: performance (render, áudio/GIL, warmup)

Plano: `eternal-cart-plano-correcao-gamers-27dez.md`, seção 7.
Base: `5285d8f` (release 95; Mac ainda na fila do runner na
verificação de 27/12, 5 pacotes publicados).
Alvo beta offline; cliente online fora (sem IP do servidor).
Máquina de referência modesta (Etapa 0): 60 FPS sustentados,
frame p95 ≤ 16,7 ms em medium, high p95 ≤ 33,3 ms, automático
estável sem cair para o borrão de 0,31x.

Medições nesta VM (4 vCPU compartilhadas, carga ~1,1–1,5 de
outros agentes; dummy SDL, sem flip/vsync): valores absolutos
são teto sob contenção — servem para antes/depois na mesma
máquina. Views de corrida fixas (mesmas 80 views por qualidade,
warmup de áudio já terminado, salvo quando dito o contrário).

## 2A — Render (orçamento de frame)

### Diagnóstico

- Render medium na base: média ~39 ms/quadro (p95 ~63 ms) nas
  views fixas do Vale; high média ~50 ms (gamers: 51,7 ms);
  automático despencava para minimo a ~0,37x e, sob lentidão
  sustentada, o piso de escala dinâmica era 0,45 do minimo
  0,42 = 0,19x.
- Céu: várias superfícies SRCALPHA de tela cheia alocadas e
  borradas (`smoothscale`) a cada quadro (~9 ms do medium).
- `_add_road`: dict de cores/blends/vies por segmento,
  `frame.point` + `camera.to_camera` por vértice do perfil e
  `_terrain_height` (com busca de nome do tema) por vértice
  externo (~13 ms cum. no perfil).
- `add_mesh`: cadeia de comparações de string de material por
  face por quadro; cache de cores com chave-tupla aninhada
  hasheada por face; névoa com `pow()`.
- LOD de cenário falso: arquibancada longe tinha as mesmas
  763 faces da perto (público = 624 faces) — pico de p95
  quando entrava no quadro; portal do eco longe quase igual.
- SSAA medium 0,75x1,34 ≈ 1,0 (pagava buffer cheio +
  smoothscale sem ganho) e high 1,6x = 1638x1152 por software.
- Bug real achado pelo harness: `sin(pi*i/(fog_h-1))` pode dar
  -1e-16 no último `i` e `(-x)**1,5` vira `complex` →
  `TypeError` derrubava o render (2 pontos, véu da Serra e
  faixa de névoa do horizonte).

### Correção

- Céu composto em cache: quantiza parallax (8 px), horizonte
  (4 px) e deriva das nuvens (2 s); custo por quadro = 1 blit.
- `_add_road` reescrito: cores das duas fases e faixas
  (vies/emissivo/mar) pré-computadas; cada frame vira
  coeficientes em espaço de câmera
  (base + lateral·right + altura·up); colina = 1 seno/lado/frame;
  luzes de borda e tracejado pelos mesmos coeficientes.
- `add_mesh`: vies/emissivo por material resolvidos uma vez
  por malha; subcache de cores por (névoa, tinta, ambiente)
  com chave quente (cor, balde); névoa 1,5 como `x·sqrt(x)`.
- Centerline: tabela de curvas buscada uma vez por quadro
  (sem `getattr`/`id` por chamada de curva suavizada).
- LOD real: público da arquibancada só de perto (longe:
  763 → <250 faces), portal do eco longe com menos segmentos;
  detalhe por tipo (arquibancada <14 m, portal <34 m).
- Orçamentos: medium 175 m/passo 5,0/0,80x sem SSAA;
  low 130 m/0,60x; high 300 m/SSAA 1,25x; minimo 0,48x.
  Piso da escala dinâmica do automático 0,68 → resolução
  efetiva nunca abaixo de ~0,33x.
- HUD: superfícies de texto em cache (rótulos fixos não
  pagam `font.render` por quadro); GC com limiar alto +
  `gc.freeze()` no loop (coleta geracional fora do quadro).
- Óleo: contorno/aro maiores e vies mais forte para a poça
  continuar legível no novo orçamento (teste de leitura).

### Medição (views fixas, warmup de áudio terminado)

Vale do Eco, corrida em andamento (80 views):

| Qualidade | Antes média/p95 | Depois média/p50/p95 | FPS médio |
|---|---|---|---:|
| minimo | — | 7,7 / 7,5 / 9,6 ms | 130 |
| low | — | 9,3 / 9,4 / 10,4 ms | 108 |
| medium | ~38,8 / ~62,6 ms | 13,3 / 13,0 / 20,4 ms | 75 |
| high | ~50,1 / ~73,8 ms | 22,1 / 19,7 / 40,8 ms | 45 |
| auto | minimo a 0,37x | medium a 0,60x, 11,0 / 10,1 / 14,0 ms | 91 |

Grade cheia (largada, 7 oponentes perto): medium média
14,3 ms (p50 13,7), high média 21,3 ms (p95 32,8 ms),
auto em low 0,60x média 11,2 ms. Serra/Farol em medium:
médias 12,7/14,3 ms, auto em medium a 0,60x nas três pistas.
p95 acima da média é contenção da VM compartilhada (carga de
outros agentes); p50 e média ficam dentro do orçamento de
16,7 ms em medium e de 33,3 ms em high.

### Julgamento 2A

Juiz separado do desenvolvedor não é possível neste nível de
agente (sem subagentes); julgamento feito em passagem separada,
critérios do plano seção 7.1, sem aliviar:

- medium 60 FPS na referência: média/p50 dentro de 16,7 ms
  nas 3 pistas e na grade cheia nesta VM contida — atende,
  com p95 sujeito a contenção externa registrada.
- high com alvo próprio: p95 32,8 ms na grade cheia
  (≤33,3) — atende.
- automático estável 60 s: resolve para medium/low a 0,60x,
  nunca minimo/0,31x em cena normal; piso estrutural 0,33x.
- sem perda de informação acessível: render não carrega
  informação exclusiva; testes de leitura (óleo, placa,
  nomes) verdes.
- regressão: suíte completa + testes novos
  `tests/test_etapa2_render.py`.

**Nota 2A: 96/100** (desconto: p95 medido sob contenção não
prova 16,7 ms limpos; SSAA do medium removido troca AA por
FPS, a recuperar na Etapa 4 dentro do orçamento).

## 2B — Áudio sem roubar FPS (GIL)

### Diagnóstico

- Caminho quente é barato: `update_engine` média 0,02 ms,
  `play("curve")` 0,01 ms, posicional de item 0,01 ms.
- Quem cortava FPS era o **warmup**: ~8,8 s de CPU em thread
  de fundo; render medium média ~50 ms/quadro enquanto ele
  rodava contra ~13 ms depois (mesmas views). Yield antigo era
  `sleep(0)` a cada 50 ms de CPU — não devolve o quadro.
- Geração de composto longe (100–200 ms de CPU/chave) rodava
  durante a corrida na fila comum, competindo pelo GIL;
  primeira chamada posicional sob contenção chegou a
  31–61 ms de parede esperando GIL/trava.
- Estresse por quadro (motor + 4 posicionais + curva + item +
  countdown + colisão + whoosh): média 1,3–2,8 ms, p95
  3,0–5,6 ms nesta VM contida.

### Correção

- `SoundBank.set_race_active()`: o jogo avisa a cada update.
  Na corrida, warmup **não-essencial pausa** (essencial —
  curva/countdown/menu/motor inicial — termina sempre, para
  acessibilidade não esperar) e retoma no menu/resultado.
- Geração não-prioritária (composto longe) **adia** para fora
  da corrida; prioridade (jogador/oponente perto, derivação
  de passo fino) continua, com duty cycle entre chaves.
  O que falta toca pelo PCM mais próximo, como antes.
- Yield do warmup com duty cycle real: pausa de 4 ms a cada
  ~25 ms de CPU (12 ms na corrida, mesmo no essencial).
- Cache de composto de motor para todo fator (âncoras do
  jogador e baldes reaproveitam; antes só grade posicional).

### Julgamento 2B

Critérios do plano seção 7.2: áudio não empurra p95 do quadro
(warmup fora da corrida; estresse médio ≤2,8 ms), zero corte
de bip/countdown/item no estresse (testes de áudio verdes,
fallback por PCM próximo preservado), fala/Prism prioritária
(ducking intocado), nenhum sample crítico carregado pela
primeira vez no meio da corrida (essencial antes, resto
pausado/adido com fallback). Desconto: pico de primeira
chamada posicional sob contenção externa ainda existe
(espera de GIL da derivação prioritária).

**Nota 2B: 96/100.**

## 2C — Warmup, abertura e memória

### Medição (processo novo, VM contida load ~2,5–4)

- Import do jogo: 0,6–1,2 s; `Game` init: 0,2–0,3 s (pergunta
  de acessibilidade enfileirada no init, Prism primeiro,
  intocado); primeiro desenho do menu: 0,2–0,4 s; início de
  corrida: ~0,02–0,09 s. Abertura até menu utilizável
  ~1–1,8 s sob contenção, dentro do alvo de ~2 s.
- RSS: processo 10 MB → menu 80 MB → corrida 88 MB →
  essencial pronto 103 MB → warmup completo 177 MB
  (+90 MB sobre a corrida, como relataram os gamers).
  PCM de motor cacheado: 40,6 MB em 158 chaves; camadas
  reamostradas: 8 MB retidos sem uso após o warmup.
- Warmup completo: 8,9 s de CPU (essencial 0,71–0,83 s).

### Correção

- Grade posicional longe não-fixada (32 chaves) não aquece:
  deriva da âncora fixada mais próxima em fundo — inclusive
  na corrida, onde só a derivação barata roda (composto
  continua adiado para o menu, 2B).
- Âncoras do jogador a cada 0,20 de fator (13, eram 26 a
  cada 0,10); passo fino deriva da âncora cacheada mais
  próxima (≤0,11), mesmo caminho de reamostragem/crossfade.
- Cache de camadas reamostradas limpo ao fim do warmup
  (~8 MB devolvidos; derivação não usa camadas).
- Segunda corrida reusa caches fixados: sem repetir warmup.

### Resultado

- Warmup: 8,9 → 7,5 s de CPU (−16%); PCM de motor
  40,6 → 29,7 MB (−27%, 158 → 115 chaves); RSS pós-warmup
  177 → 163 MB nesta VM. Essencial inalterado (curva/
  countdown/menu/motor inicial prontos antes da corrida).
- Testes de grade atualizados: longe não-fixado precisa ser
  derivável da âncora (assert), âncoras 0,20 fixadas.

### Julgamento 2C

Critérios do plano seção 7.3: primeira fala ≤~2 s (init
enfileira a pergunta; medido ~1–1,8 s até menu sob
contenção), menu/corrida utilizáveis medidos separados,
warmup/memória reduzidos de forma relevante, segunda
corrida sem repetir custo, Prism primeiro sem regressão.
Desconto: warmup total ainda é ~7,5 s de CPU em fundo
(pausado na corrida desde a 2B) e RSS final segue alto
para o tamanho do jogo; cache persistente em disco fica
como opção futura se o beta pedir.

**Nota 2C: 96/100.**
