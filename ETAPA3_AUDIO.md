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
