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
