"""Motor de corrida: física dos karts, IA, itens, óleo e modo online.

Lógica pura, sem pygame: o cliente traduz os eventos retornados em sons e
falas, e o servidor usa :class:`OnlineRace` com a mesma física. Eventos são
tuplas ``(codigo, dados)`` em que ``dados`` é um dicionário simples,
serializável em JSON.

Núcleo de simulação determinístico: sem relógio, sem aleatoriedade global
e sem estado fora dos objetos da corrida. Com a mesma ``seed``, o mesmo
``dt`` fixo a cada passo e a mesma sequência de entradas, a corrida se
repete exatamente (replay de inputs como teste de ouro); apresentação
(áudio/gráficos) fica fora daqui, só consome eventos e estado.
"""

import itertools
import math
import random
from dataclasses import dataclass
from typing import Optional

from .track import Track
from .vehicles import get_vehicle, normalize_vehicle

MAX_SPEED = 44.0  # velocidade máxima normal, em m/s (cerca de 158 km/h)
# Velocidade segura ABSOLUTA das curvas: base fixa de 42 m/s,
# DESACOPLADA do teto de reta. A correção da 5A (re-julgamento)
# restaurou isto: quando o teto subiu 42->44 e a segura era fração
# de MAX_SPEED, a segura absoluta subiu ~4,8% junto (curva 0,8:
# 23,6->24,8 m/s) e frear deixou de ser necessário. Reta a 44,
# curva cobrando como sempre cobrou.
_CURVE_SAFE_BASE = 42.0
# Etapa 5A (ritmo): teto 42->44 e retomada mais forte, com voltas
# ~10% mais curtas (track.py), para a corrida padrão de 2 voltas
# cair na faixa de 2-3 min.
# Etapa 5A (beta forte, decisão de Jonathan em 27/12/2026): seis
# itens com função clara e som próprio -- turbo (velocidade),
# escudo (defesa), óleo (armadilha atrás), casco (projétil à
# frente, desviável/bloqueável), recuperação (controle/retomada
# após erro) e raio (recuperação de quem está atrás, só nas
# últimas posições). A ordem é a dos pesos de _item_weights.
ITEMS = ["turbo", "escudo", "oleo", "casco", "recuperacao", "raio"]

# Ajustes de física/gameplay.
_OFFROAD_MAX_SPEED = 14.0
_REVERSE_MAX_SPEED = 8.0  # velocidade máxima de ré, em m/s
_OFFROAD_REVERSE_MAX_SPEED = 4.0  # ré fora da pista é mais lenta ainda
_REVERSE_ACCELERATION = 12.0  # m/s² ao engatar e acelerar a ré
_MIN_DISTANCE = -50.0  # pode voltar um pouco atrás da largada, mas não além
# Itens (rodada 1 dos julgadores): caixas espaçadas, turbo mais curto e
# óleo menos devastador, para a economia de itens não decidir a corrida.
# Etapa 1: com a derrapagem pós-turbo corrigida, 1,42x/3,5 s
# rendia +46 m em 6 s (decidia a corrida); 1,35x/3,0 s mantém o
# turbo como recompensa clara sem virar o item que decide sozinho.
_BOOST_FACTOR = 1.35
_BOOST_TIME = 3.0
_SHIELD_TIME = 6.0
_SPIN_TIME = 1.15
_SPIN_SPEED_FACTOR = 0.5  # fração da velocidade que resta ao girar no óleo
_OIL_TTL = 25.0  # poça de óleo expira depois de 25 s
_OIL_LATERAL_TOLERANCE = 0.35
_ITEM_BOX_FIRST = 400.0  # primeira caixa aos 400 m...
# Etapa 5A: item a cada ~80 s (2600 m) era decisão rara demais
# para um kart racer (conteúdo 36/58). A 700 m, no ritmo médio
# medido da corrida (~32 m/s), a oportunidade vem a cada ~22 s
# -- dentro da faixa de 15-30 s do plano -- sem virar spam: quem
# ainda carrega item consome a caixa sem pegar outro.
_ITEM_BOX_INTERVAL = 700.0
# Casco: projétil à frente com homing lateral limitado. Quem vai
# na frente ouve o aviso (casco_incoming) e pode mudar de lado;
# escudo bloqueia. Alcance curto: não é míssil teleguiado de
# pista inteira.
_CASCO_SPEED_MIN = 52.0  # m/s absolutos mínimos do projétil (cruzeiro)
_CASCO_SPEED_BONUS = 14.0  # cruzeiro acima da velocidade de quem lançou
# Lançamento com rampa (correção 2 da 5A): o casco sai NA
# velocidade de quem lançou (mínimo 36 m/s) e acelera 7 m/s² até
# o cruzeiro. A rampa antiga (dono+8, 22 m/s², cruzeiro dono+24)
# só era desviável em cruzeiro igualado: com diferencial (dono 44
# x alvo 30, lançamento a 30 m) o acerto vinha a 0,7 s -- zona
# inevitável de ~35 m. Correção 3 da 5A: a alegação anterior de
# "acerto sem desvio >=1,25 s a 30 m" era FALSA -- o projétil
# nasce 6 m à frente do dono (gap efetivo 24 m) e com dono a
# alvo+14 o acerto vinha a 1,15 s, sem janela para reação humana
# de 1,2 s (a 25 m, 0,92 s mesmo desviando; a 20 m, 0,67 s).
# Agora o fechamento de lançamento próximo é capado pelo gap ao
# alvo na linha: lançado a até 60 m, o casco sai a no máximo
# alvo + (0,2 + 0,16*gap) e cruza a no máximo alvo +
# (0,8 + 0,42*gap) -- correção 4 da 5A: o cap antigo
# (1,5 + 0,11*gap, cruzeiro +6, spawn a +6 m) deixava zona
# inevitável abaixo de 18 m (acerto a 0,82 s a 12 m, qualquer
# velocidade) e o alvo FREANDO (-6 m/s²) era acertado a 1,15 s
# mesmo a 20 m, porque o cap usava a velocidade do lançamento.
# Agora o spawn é a +2 m (no bico do kart), o cap de perto é
# mais forte e, em voo, o fechamento é capado no fechamento
# de cruzeiro do lançamento em relação ao alvo ATUAL
# (desacelerando até _CASCO_CAP_DECEL para acompanhar --
# correção 5: 45 m/s², acima do freio real de 28; com 14 a
# freada de verdade acertava antes da reação): alvo freando
# não encurta a janela.
# Reação de 1,2 s + fuga para o lado certo desvia a
# 12/15/18/20 m (inclusive freando e desalinhado 0,55); sem
# desviar, acerta também a 30/45 m+ (cap afrouxa com o gap).
# Lançamento longe (>60 m ou sem alvo na linha) mantém a
# rampa antiga, mas o cap dinâmico ainda morde na aproximação.
_CASCO_LAUNCH_MIN = 36.0
_CASCO_LAUNCH_BONUS = 0.0
_CASCO_ACCEL = 7.0
_CASCO_CAP_DECEL = 45.0  # desaceleração do cap dinâmico (> freio 28)
# Alcance em metros viajados: com a rampa suave o casco leva
# ~4-6 s para fechar 45-80 m em velocidade igualada; 190 m o
# fazia desistir antes de acertar a 45 m+ (inútil de longe).
_CASCO_RANGE = 430.0  # metros até o casco desistir (Juan 1b:
# fechamento próximo gentil a 44 m/s precisa de alcance para
# ainda alcançar quem não desvia, sem acelerar o fechamento)
# Homing real (documentado sem divergência): corrige no máximo
# 0,24 de lateral por segundo rumo ao alvo, com orçamento TOTAL
# de 0,50 de lateral no voo inteiro; a menos de 12 m do alvo a
# taxa cai à metade (0,12/s) para o desvio de última hora valer
# (0,30/0,60 com a autoridade lateral nova de 1,12/s tornava o
# alvo lento indesviável mesmo reagindo e fugindo -- Juan 29/12)
# (com metade já a 20 m, o lançado deslocado 0,55 não alcançava
# nem quem ficava parado).
# Correção 4 da 5A: alcance do homing (0,55 de deslocamento
# inicial) e limiar de aviso alinhados -- com 0,24/0,45 o casco
# lançado deslocado 0,55 nem acertava quem ficava parado, mas
# também só avisava tarde. Mudar de lado de verdade desvia;
# ficar na linha, não.
_CASCO_HOMING = 0.24  # lateral/s rumo ao alvo (desviável)
_CASCO_HOMING_BUDGET = 0.50  # teto de correção lateral no voo todo
_CASCO_HIT_LATERAL = 0.16  # 0,18 com autoridade 1,12/s acertava a fuga do bip em curva
_CASCO_SPIN_TIME = 0.9
# Recuperação: zera rotação/derrapagem, aderência extra por 5 s e
# retomada até 15 m/s (nunca acima: não é um segundo turbo).
_RECUPERACAO_GRIP_TIME = 5.0
_RECUPERACAO_SPEED_FLOOR = 15.0
# Raio: só quem está atrás recebe (ver pesos); quem está à frente
# do usuário anda com o teto a 82% por 2,4 s, salvo escudo. Na
# curva a segura já é menor que o teto reduzido, então o ganho
# real é de reta/pelotão -- ajuda quem ficou para trás sem
# decidir a corrida sozinho.
_RAIO_SLOW_TIME = 2.4
_RAIO_SLOW_FACTOR = 0.82
# Alcance máximo do raio: só quem está à frente E a até 260 m é
# atingido. Sem limite, o último freava o líder a 800 m de
# distância -- punição sem disputa. 260 m cobre o pelotão em
# disputa (gap típico de quem recebe raio) e poupa quem já
# escapou de verdade.
_RAIO_RANGE = 260.0
# Drift-boost (Etapa 5A): segurar drift (Shift/C) virando para
# dentro de curva média/forte carrega dois níveis; soltar na
# saída dispara o boost. Custo: arrasto enquanto carrega e
# perder a carga se sair da pista/rodar. Ganho menor que o item
# turbo, para técnica complementar item, não substituí-lo.
_DRIFT_MIN_CURVE = 0.35
_DRIFT_MIN_SPEED = 16.0
_DRIFT_TIER1_CHARGE = 0.90
_DRIFT_TIER2_CHARGE = 1.90
_DRIFT_DRAG = 0.9  # m/s² enquanto carrega (o custo)
# Drift é técnica de quem freou: acima da segura + esta folga não
# carrega nem protege -- sem isso, segurar drift sem nunca frear
# vencia frear (medido na matriz 5A: nunca 166 s < treinado 171 s).
_DRIFT_MAX_EXCESS = 3.0
_DRIFT_BOOST = {1: (1.12, 0.8), 2: (1.22, 1.4)}  # nível: (fator, s)
# Vácuo/slipstream: atrás de outro kart, alinhado, o teto sobe
# até +7% e a retomada acelera 20%; sustentar o vácuo dispara um
# impulso curto de saída. Risco: ficar colado é risco de colisão
# e sair do alinhamento perde tudo.
_SLIP_MIN_GAP = 6.0
_SLIP_MAX_GAP = 38.0
_SLIP_MAX_LATERAL = 0.38
_SLIP_MIN_SPEED = 18.0
# Correção 5A: vácuo variava 0-8 impulsos/corrida e decidia
# sozinho. Bônus de teto 10%->7%, impulso 1,18x/0,8s->1,14x/0,7s,
# sustentação 1,6->2,0 s e recarga de 6 s entre impulsos: ajuda
# de quem está atrás, sem loteria (distribuição medida no
# ETAPA5A_ITENS.md).
_SLIP_MAX_BONUS = 0.07  # +7% de teto no vácuo cheio
_SLIP_BURST_TIME = 2.0  # s de vácuo até o impulso de saída
_SLIP_BURST = (1.14, 0.7)  # (fator, s)
_SLIP_BURST_COOLDOWN = 6.0  # s entre impulsos de vácuo do mesmo kart
# Agência espacial da caixa: ela fica num lateral conhecido (ciclo
# determinístico) e só rende para quem passa perto dele -- o ping
# anuncia o lado (item_box_ahead/cue_state) e o piloto decide ir.
_ITEM_BOX_LATERALS = (0.0, -0.55, 0.55, -0.3, 0.3)
_ITEM_BOX_LATERAL_TOLERANCE = 0.65
_CURVE_WARNING_STRENGTH = 0.55  # só curva forte avisa: reta/curva leve = silêncio (rodada 3)
_CURVE_WARNING_MILESTONES = (130.0, 55.0)  # marcos de proximidade (m): aviso + iminente
# Caixa de colisão com dimensões reais do kart (Etapa 5C, ponto 3
# do Juan: carros muito perto / pista pequena). Antes 5,0 m
# longitudinais x 0,20 de lateral (1,4 m): batia de frente-trás com
# quase dois comprimentos de kart de folga (colisão fantasma, o
# pelotão parecia um bolo) e deixava passar lado a lado com as
# carrocerias sobrepostas. Agora longitudinal ~ comprimento do
# kart (2,6 m) + margem e lateral ~ largura da CARROCERIA
# (1,64 m / 7 m de meia-pista = 0,234): contato de carroceria é
# contato, e andar lado a lado a 0,30 de lateral (2,1 m entre
# centros) é disputa limpa sem batida. Ressalva honesta (juiz de
# acessibilidade da 5C): a largura TOTAL com rodas traseiras é
# 2,12 m (track.KART_WIDTH_M), um fio maior que os 2,1 m desse
# lado a lado -- as rodas podem encostar visualmente antes da
# caixa; alargar a caixa até as rodas (0,30) faria o lado a lado
# limpo virar batida, então a caixa fica na carroceria, declarado.
_COLLISION_DISTANCE = 3.2
_COLLISION_LATERAL = 0.24
# Gate lateral do desvio da IA (correção da 5C, juiz de código):
# vizinho longitudinalmente perto mas já separado de lateral não
# empurra a linha ideal -- sem gate, kart na outra borda (1,44 de
# lateral de distância) ainda deslocava o alvo em 0,5 e o oponente
# derivava para a zebra sem ninguém por perto. 0,90 = 6,3 m entre
# centros: dentro disso abrir espaço ainda é manobra de pelotão
# (gate mais apertado, 0,60, foi medido e piorou o balanceamento
# -- fácil treinado 100% de vitória, normal novato pódio 25%->8%
# -- porque o desvio também espalha o pelotão), fora disso já é
# outra faixa da pista e não desloca a linha de ninguém.
_AI_AVOID_LATERAL = 0.90
_COLLISION_COOLDOWN = 2.5
_LATERAL_LIMIT = 1.4  # parede lateral: não dá para ir muito além da pista
# Tetos de entidades vivas (poças/projéteis): com 8 karts e itens
# a cada ~21 s o uso real fica muito abaixo; o teto existe para
# uma corrida longa/adversarial não acumular entidades sem fim.
_MAX_OIL_POOLS = 64
_MAX_PROJECTILES = 32
_CENTRIFUGAL = 1.35  # empurrão para fora da curva (teste do Juan
# 29/12, release 113: 1,5 com direção instantânea de 1,6/s jogava
# para fora toda hora; modelo de comportamento do Top Speed é
# deriva conhecida e corrigível, não expulsão)
# Direção com rampa (teste do Juan 29/12): a tecla é digital, mas o
# volante não é liga/desliga -- resposta inicial rápida e fundo
# mais lento, volta ao centro a 6,0/s. Autoridade lateral
# 1,12/s (era 1,6/s
# instantâneo: dois toques de 0,2 s cruzavam meia pista).
_STEER_LATERAL_RATE = 1.12
_STEER_RAMP_RATE = 6.0
_STEER_RELEASE_RATE = 6.0
# Derrapagem por entrar rápido demais na curva. O desenho é: a perda de
# aderência acumula (build) enquanto o excesso dura, o atrito dos pneus
# derruba a velocidade para bem abaixo da segura (depth) e a recuperação
# é lenta -- entrar voando tem que custar mais tempo do que frear um
# pouco antes, como ensina o tutorial. Se o atrito agisse de imediato
# como um freio automático eficiente, nunca frear seria a estratégia
# vencedora (foi o que o juiz gamer mediu na rodada 2).
_SLIDE_TOLERANCE = 1.0  # folga (m/s) acima da segura sem derrapar.
# Folga grande vira velocidade grátis dentro da curva (equilíbrio em
# segura+folga); a discriminação quem freia x quem voa é o acúmulo
# superlinear: margem ensinada (+2) acumula devagar, voando satura.
# Acúmulo SUPERLINEAR no excesso: passar um pouco da folga derrapa leve e
# curto; entrar voando (excesso ~10 m/s) satura a derrapagem em ~0,2 s.
# É o custo crescente que faz nunca-frear perder em qualquer pista, sem
# transformar um erro pequeno de novato em punição draconiana.
_SLIDE_BUILD_COEF = 0.60  # acúmulo = coef * excesso² (1/s)
# ensinada acumula ~0,3/s, entrar voando satura em fração de segundo
_SLIDE_BUILD_MAX = 14.0  # teto da acumulação (1/s)
_SLIDE_DEPTH = 0.86  # fração da velocidade segura perdida com slide=1
# (0,80 deixava a curva 0,9 quase empatada entre entrar voando a
# 42 m/s e o freio ótimo vidente no trecho isolado: o undershoot
# não pagava o trecho voado. 0,85 + recuperação proporcional mais
# lenta abaixo fazem voar custar também nas fortes, sem punir o
# excesso moderado de quem freia um pouco tarde.)
# Atrito da derrapagem PROPORCIONAL ao slide, sem termo base. O termo
# base antigo (6 m/s² mesmo com slide~0) era um freio automático
# perfeito: bastava passar 0,5 m/s da segura para o atrito segurar o
# kart exatamente em segura+0,5, sem acumular slide nem cair abaixo
# da segura -- nunca-frear sustentava velocidade ACIMA da segura na
# curva inteira e vencia quem freava no tom em 2 das 3 pistas (juiz
# de gameplay, 88/100). Sem o base, o atrito só morde conforme o
# slide acumula: quem entra voando continua rápido por um instante,
# o slide satura, o alvo cai para bem abaixo da segura
# (``safe*(1-depth*slide)``) e a velocidade desaba para lá -- o
# custo de não frear é o tempo de retomada, não uma saída de pista.
# Quem freia no tom quase não acumula slide e não paga nada disso;
# um excesso pequeno e breve acumula pouco slide e custa pouco.
_SLIDE_DRAG_PER = 35.0  # atrito (m/s²) com slide=1, proporcional
# No fácil NÃO há termo base nem severidade menor (juiz de gameplay,
# 95/100): com base 6,0 com fade + severidade 0,93 a assistência
# ainda subsidiava frear tarde/voar -- frear 0,25 s depois do tom
# ganhava 0,40/0,63/0,77 s nas 3 pistas do fácil, o novato (0,6 s)
# era mais rápido que o piloto treinado do tom em 2/3 pistas e voar
# nas fortes ganhava 0,47 s na Serra; no trecho isolado 0,9 do fácil
# voar perdia só +0,08 s do freio ótimo e no 1,0 vencia por 0,22 s.
# Gradiente invertido justamente na dificuldade de aprendizagem.
# A assistência do fácil é LATERAL e de recuperação, não
# longitudinal: centrífuga menor (0,85 contra 1,5), teto fora da
# pista maior e IA mais lenta seguram o novato na pista (0 saídas,
# competitivo) sem pagar a conta de quem freia tarde ou voa. A
# física longitudinal -- severidade da derrapagem incluída -- é a
# mesma nas três dificuldades, e o piloto do tom é o mais rápido
# dos perfis audíveis também no fácil.
_SLIDE_RECOVERY = 0.03  # recuperação (1/s) ainda acima da segura
_SLIDE_RECOVERY_BELOW_SAFE = 0.05
_SLIDE_RECOVERY_PROPORTIONAL = 0.23  # derrapagem grande volta mais rápido
# Correção 3 da 5A (Farol): slide SATURADO (>0,65) é assinatura de
# quem entrou voando -- medido solo nas 3 pistas, treinado e novato
# passam 0,0 s acima de 0,65 e nunca-frear ~9-11 s/corrida. Nas
# curvas longas do Farol o slide saturado se recuperava DENTRO da
# própria curva e a reta longa seguinte devolvia os 44 m/s de
# graça: pareado solo de só +1,7 s (Vale +5,9, Serra +4,8). Pneu
# arrastado de lado não volta na hora: acima de 0,65 a recuperação
# é multiplicada por este fator, e o scrub residual cobra na reta
# seguinte (teto efetivo baixo por mais tempo). Erro pequeno de
# novato (slide moderado) recupera como sempre.
_SLIDE_SATURATED = 0.65
# Correção 4 da 5A (cauda): 0,62 -> 0,42 -- o nunca-frear ainda
# era pódio majoritário nas sementes dos gamers e ficava à frente
# do novato; a assinatura saturada (só quem voa) paga mais, sem
# tocar em quem freia (treinado/novato: 0,0 s acima de 0,65).
_SLIDE_RECOVERY_SATURATED_FACTOR = 0.42
# Correção 6 da 5A: 0,24 -> 0,19 (re-julgamento da correção 5:
# Farol nunca-novato mediana +4,23 s mas IC95 [-0,66; +6,32]
# cruzando zero, nunca mais rápido em 12/32 e pódio empatado --
# a alavanca mirou certo, faltou um fio; sem subsídio ao slide
# moderado e sem punir quem freia, que segue com slide ~0).
# Correção 5 da 5A (Farol/cauda): dentro de curva o slide saturado
# recupera ainda mais devagar. Diagnóstico solo (sementes de ajuste):
# no Farol o nunca-frear era ~4,9 s mais rápido que o novato (Vale
# empate, Serra mais lento), porque nas curvas LONGAS (200-270 m,
# 0,45-0,65) o slide saturado se recuperava dentro da própria curva
# e a velocidade rebotava antes da saída, enquanto o novato pagava
# ~28 s de freio e andava ~4 m/s abaixo da segura nessas curvas --
# o scrub só igualava a velocidade de curva dos dois, sem cobrar o
# tempo de freio de quem freia mal/devagar. Cobrar a recuperação
# saturada DENTRO da curva mira a curva longa sustentada sem mexer
# na reta (residual 0,42 intacto), em quem freia (treinado/novato:
# 0,0 s acima de 0,65) nem na assistência de recuperação moderada
# (rejeitada na correção 4 por inverter o gradiente do tom).
_SLIDE_RECOVERY_SATURATED_CURVE_FACTOR = 0.19
# Correção 4 da 5A: assistência de recuperação a erro moderado
# foi TESTADA e REJEITADA pela medição -- com qualquer fator
# >1 (1,35 até slide 0,65 ou só até 0,35, com/sem fácil), voar
# nas curvas fortes do Farol batia o piloto do tom (167,3-167,8
# contra 168,4 s): subsídio longitudinal a quem voa, gradiente
# invertido, regressão do foco curvas aprovado com 96. A ajuda
# ao novato desta rodada é o comeback do fundo (itens) e o
# scrub saturado que cobra de quem voa, não recuperação grátis.
# em termos absolutos, mas não instantânea: o slide precisa durar o
# bastante para a velocidade ficar abaixo da segura por um tempo
# mensurável (0,55, e depois 0,40, apagavam o slide antes de o
# undershoot pagar o trecho entrado voando -- na curva 0,9 voar
# empatava/vencia até o freio ótimo vidente no trecho isolado).
_SLIDE_STEER_LOSS = 0.50  # perda de resposta do volante com slide=1
# (antes 0,65: com o empurrão extra abaixo, volante cheio para dentro
# não vencia a centrífuga nem depois de a velocidade cair -- entrar
# rápido numa curva forte era saída certa, sem recuperação possível
# pelo volante; o custo continua sendo a velocidade derrubada.)
_SLIDE_CENTRIFUGAL_GAIN = 0.85  # empurrão extra para fora com slide=1
# Assistência de borda: virando PARA a borda já perto dela, o volante
# perde efeito progressivamente (pneu raspando na zebra). Sem isso,
# segurar a direção do bip -- tecla digital, sempre volante cheio --
# jogava o kart para FORA pelo lado de dentro em 1,4-3,4 s, porque o
# equilíbrio lateral numa curva pede só ~0,32-0,44 de volante. A
# assistência não segura o kart sozinha no meio da curva nem impede
# sair por excesso de velocidade (centrífuga/derrapagem): ela só
# amortece o exagero de volante junto à borda, dando tempo de a
# orientação trocar de lado e o piloto corrigir.
_EDGE_ASSIST_START = 0.45  # |lateral| onde a assistência começa
_EDGE_ASSIST_MIN = 0.02  # fração do volante que resta na borda (|lat|=1)
# Cambagem da zebra: junto à borda, a deriva centrífuga para fora é
# amortecida (a pista "segura" quem está na zebra). Sem isso, o
# piloto que corrige com atraso de reação cruzava a borda por
# frações de segundo mesmo seguindo o bip; com derrapagem forte
# (excesso de velocidade) o empurrão continua vencendo e sai.
_EDGE_CAMBER_START = 0.60
_EDGE_CAMBER_MIN = 0.12  # fração da centrífuga que resta na borda
# Scrub da zebra: assistência + cambagem criavam um estacionamento
# estável em |lateral|~0,90 segurando cima+lado, sustentando
# velocidade acima da segura a curva inteira (juiz 88/100). A zebra
# segura o kart na pista, mas cobra velocidade de quem fica nela
# empurrando o volante para a borda: o teto sustentado cai abaixo
# da segura conforme a penetração na zebra. Só morde com o volante
# empurrando PARA a borda (o estacionamento); quem está na zebra
# corrigindo para o centro -- piloto do bip voltando, IA na linha
# dela, novato raspando -- não paga scrub, para a assistência não
# virar armadilha nem punir a recuperação. Turbo é isento (recompensa
# com assistência própria, como no acúmulo de slide).
_EDGE_SCRUB_START = 0.72  # |lateral| onde a zebra começa a cobrar
_EDGE_SCRUB_DEPTH = 0.26  # fração da segura perdida na borda (|lat|=1)
_EDGE_SCRUB_RATE = 28.0  # atrito (m/s²) na borda, proporcional à
# penetração: em |lat|=0,90 são 18 m/s² rumo ao teto de 0,83*segura,
# mais que a aceleração do motor na curva -- o equilíbrio sustentado
# fica abaixo da segura, sem derrubar o kart de uma vez.
# Atrito fora da pista (m/s² em direção a zero). Antes 8,0: somado à
# aceleração, o equilíbrio segurando o acelerador era ~4 m/s -- o
# teto fora da pista (14) era inalcançável e, com o deslocamento
# lateral proporcional à velocidade, voltar ao asfalto levava
# dezenas de segundos (armadilha relatada em teste real). Com 2,5 o
# kart sustenta ~11-12 m/s na terra: lento, mas recuperável.
_OFFROAD_FRICTION = 2.5
# Turbo com assistência de direção: durante o boost o kart vira melhor,
# a centrífuga empurra menos e a derrapagem acumula devagar -- turbo é
# para usar (de preferência em reta), não uma armadilha de derrapagem.
_BOOST_STEER_GAIN = 1.25
_BOOST_CENTRIFUGAL_FACTOR = 0.6
_BOOST_SLIDE_BUILD_FACTOR = 0.35
# Atrito ao soltar o acelerador (freio-motor): suave, para "solte o
# acelerador e freie um pouco" ser uma forma viável de ajustar a
# velocidade da curva, sem o kart despencar de velocidade ao levantar o pé.
_COAST_FRICTION_BASE = 1.5
_COAST_FRICTION_PER = 0.05

_OPPONENT_NAMES = ["Luna", "Theo", "Mia", "Rafa", "Ivy", "Nico", "Bia", "Otto"]

# Velocidade-alvo dos oponentes como fração de MAX_SPEED, por dificuldade.
# O teto da IA nunca passa do teto do jogador (MAX_SPEED): nem no
# difícil o oponente mais rápido anda mais que o jogador numa reta. A
# dificuldade vem do ritmo médio e da precisão nas curvas, não de um teto
# inalcançável -- com turbo ou pilotando melhor nas curvas, o jogador
# sempre tem como passar. (Rodada 2: skill até 1,04x MAX_SPEED tornava o
# difícil quase impossível para humano e o fácil, com a física perdoando,
# virava passeio.)
# Rodada 3: dificuldades espalhadas de verdade (antes normal/difícil
# comprimidos em 0,968-1,0 e o fácil dependia de rubber gigante).
# Escada de verdade (juiz 95/100: normal e difícil tinham a MESMA
# faixa 0,955-0,985, a melhor IA fazia tempos quase iguais nas duas
# e o piloto do tom era P1 em 8/9 corridas de cada uma; o novato
# vencia o difícil na Serra/Farol e nunca-frear ainda era P1 no
# fácil, cujo líder esperava com rubber de 0,35). Agora: fácil
# acolhe mas não recompensa (novato disputa pódio; nunca-frear
# até vence às vezes no fácil, mas perde no pareado e no normal), normal disputa
# (melhor IA perto do piloto do tom) e difícil desafia o treinado
# (melhor IA no teto do jogador, curva/retomada/item precisos;
# novato não vence). No fácil a faixa é larga de propósito
# (pelotão espalhado: melhor IA cobra quem nunca freia, IA lenta
# no fundo dá posição ao novato); normal/difícil são estreitas e
# a melhor IA de uma não é a pior da seguinte.
# Etapa 1 (balanceamento, plano seção 6): o campo tem FORMA, nao
# faixa linear. A faixa linear estreita do normal/dificil
# (0,975-0,997 / 0,99-1,0) deixava o novato em último em 36/36 e o
# fácil linear (0,74-0,95) sem pódio para o novato, enquanto o
# treinado vencia demais: o problema era a forma do pelotão, nao so
# o teto. Agora cada dificuldade tem 7 ritmos-alvo (fracao de
# MAX_SPEED, do mais lento ao mais rapido): fundo espalhado para o
# novato disputar posicao e topo perto do teto do jogador para o
# treinado/especialista ter disputa. O teto da IA nunca passa do
# teto do jogador. Com outro numero de oponentes, os ritmos sao
# interpolados nos quantis desta forma.
# Reteste jogabilidade 42/100 (306 corridas, ninguém vence
# normal/dificil): a referencia e o piloto AUDÍVEL (bip de curva +
# tom de freio, reação humana, dt real 1/60, 7 oponentes), nao o
# piloto onisciente dos testes antigos (dt=0,1, perfil de velocidade
# pré-calculado). A melhor IA do normal fazia ~175 s no Vale contra
# ~185 s do piloto audível treinado: ritmo de piloto perfeito.
# Os ritmos abaixo colocam o topo do normal perto do audível
# treinado (disputado e vencivel), o do dificil perto do audível
# especialista, e o fundo espalhado para o novato disputar posicao.
# Etapa 5A: a IA também usa itens frequentes, drift e vácuo, e o
# ritmo geral subiu -- com os ritmos da Etapa 1 o treinado caiu
# de 50% de vitórias/83% de pódio no normal para 17%/33% no
# harness. Ritmos recuados para devolver a disputa ao jogador
# sem tirar o teto da melhor IA de perto do dele.
_DIFFICULTY_SKILLS = {
    # Correção 3 da 5A: forma do pelotão mais espalhada nas três
    # dificuldades. O scrub residual derrubou o nunca-frear
    # (pódio normal 58% -> ~27% nas sementes de ajuste), mas a
    # hierarquia da cauda seguia invertida (novato pódio ~4%,
    # mediana 5) e o treinado encostava no teto da meta (75% de
    # vitórias no normal). Topo um fio mais forte cobra o
    # treinado; fundo mais fraco/gradiente dá posição ao novato
    # sem facilitar o topo. No fácil, topo um fio mais fraco
    # devolve o acolhimento do novato (pódio ~60%) sem devolver
    # vitória ao nunca-frear (pareado segue grande).
    # Correção 6 da 5A: topo do normal mais forte (treinado
    # vencia 80,2% n=96, Serra 96,9%/Vale 84,4%, liderando 92,4%
    # do tempo; faixa-alvo 40-75%). Só os três do topo sobem;
    # meio recua um fio (0,78/0,83 -> 0,77/0,815) para compensar
    # o pódio do novato (19,8%) sem tocar no topo; fundo intacto.
    # Primeira calibração (0,905/0,965/
    # 0,987) ainda deu treinado 79% nas sementes de ajuste
    # 520000+ (Serra 94%/Vale 88%/Farol 56%, n=16/pista), então
    # o topo sobe mais um fio: 0,93/0,98/0,995 -- teto segue
    # _AI_SPEED_CAP=1,0, nunca acima do jogador sem turbo.
    "facil": (0.60, 0.66, 0.71, 0.765, 0.815, 0.865, 0.915),
    "normal": (0.64, 0.71, 0.77, 0.815, 0.93, 0.98, 0.995),
    "dificil": (0.80, 0.86, 0.90, 0.93, 0.952, 0.97, 0.985),
}
_DIFFICULTY_SPEED = {
    difficulty: (skills[0], skills[-1])
    for difficulty, skills in _DIFFICULTY_SKILLS.items()
}
# Curvas: velocidade segura cai com a força da curva. A física
# longitudinal é a MESMA nas três dificuldades; no fácil só a
# centrífuga é menor e o teto fora da pista maior (assistência
# lateral/recuperação, sem subsídio de velocidade). Antes o coeficiente variava por dificuldade (0,25/0,55/0,85),
# o que somava duas penalidades no difícil (IA acima do teto + curva
# cobrando muito mais do jogador) e duas facilidades no fácil.
# Velocidade segura cai de forma quadrática com a força da curva: curva
# 0,5 aceita ~35,8 m/s, 0,65 ~30,1, 0,8 ~23,6 e 0,9 ~18,8. Antes (linear
# 0,45 acima de 0,4) a curva 0,8 aceitava 34,4 e nunca-frear só perdia
# ~8 m/s de excesso -- barato demais fora do Vale (rodada 3).
_CURVE_SCRUB = 0.65
_CURVE_SCRUB_QUADRATIC = 0.45
_CURVE_SCRUB_THRESHOLD = 0.30  # abaixo disso a curva não cobra velocidade
# Tabela única de curvas (Etapa 1, lição do Top Speed aprovada por
# Jonathan): quatro intensidades por lado, com a velocidade segura
# de referência de cada uma. Jogador (tom de freio/orientação),
# bot (perfil de velocidade) e testes leem a MESMA tabela via
# curve_safe_speed/curve_class — ninguém tem curva mágica própria.
# A linguagem sonora dessa tabela (tom por intensidade) é etapa
# própria de áudio; aqui entra só o envelope físico compartilhado.
CURVE_CLASSES = (
    # (nome, |curva| mínima, |curva| de referência)
    ("leve", 0.0, 0.30),
    ("media", 0.30, 0.50),
    ("forte", 0.55, 0.70),
    ("fechada", 0.80, 0.90),
)


def curve_class(curve):
    """Classe da curva (leve/media/forte/fechada) pela tabela única."""
    strength = abs(curve)
    name = CURVE_CLASSES[0][0]
    for class_name, minimum, _reference in CURVE_CLASSES:
        if strength >= minimum:
            name = class_name
    return name


# Ritmo da IA nas curvas como fração da velocidade segura: ela freia
# para perto do limite da curva, um pouco mais perto dele conforme a
# dificuldade -- rápido, mas freando como o jogador precisa frear, sem
# ignorar a curva (acima disso ela derraparia como qualquer kart).
# Etapa 1: IA humanizada (antes 1,02/1,05/1,06, acima da segura
# com folga de sobra). O treinado audível freia para perto da
# segura; a IA do normal fica so um fio acima dela.
# Bot dentro da física do jogador (Top Speed): margem sobre a
# segura da tabela única, nunca acima dela. Dificuldade é margem,
# reação e erro — não aderência impossível.
# Correção 6 da 5A: normal 0,99 -> 1,0 (na segura, nunca acima).
# Subir só o skill do topo não moveu Vale/Serra nas sementes de
# ajuste 520000+ (treinado seguiu 88%/94%, geral 77%): lá a IA é
# limitada pela curva, não pela reta. O desconto por skill
# (<0,95) segue separando meio/fundo do topo.
_DIFFICULTY_AI_CURVE_FACTOR = {"facil": 1.0, "normal": 1.0, "dificil": 1.0}
# Rubber-banding com ZONA MORTA de distância e teto por dificuldade
# (rodada 3): dentro da zona morta ninguém espera nem encosta -- a
# vantagem conquistada é real, sem foto-finish fabricado (antes o
# fácil tinha ahead=0,30 sem zona morta: o líder andava a ~70% do
# teto esperando e o treinado liderava 3 min para terminar +2 m).
# Só quando o gap passa da zona morta o ajuste entra, crescendo com o
# excesso até o teto. Behind diminui com a dificuldade: no
# difícil quem ficou para trás não ganha ritmo de graça.
# Correção 6 da 5A: perseguição mais cedo/forte foi TESTADA e
# recuada nas sementes de ajuste 520000+ (80 m/0,03: treinado
# do Farol 19%, pódio do novato 12%; 95 m/0,025: pódio do
# novato 12% de novo, contra 19% sem mexer) -- o rubber cobra
# de quem lidera pouco (novato) tanto quanto do treinado.
# Valores originais mantidos.
_RUBBER_AHEAD_MAX = {"facil": 0.18, "normal": 0.015, "dificil": 0.005}
_RUBBER_BEHIND_MAX = {"facil": 0.05, "normal": 0.02, "dificil": 0.008}
_RUBBER_DEADZONE = {"facil": 120.0, "normal": 110.0, "dificil": 90.0}
# Divisor grande no fácil: o líder só espera de verdade quem ficou
# MUITO para trás (novato ruidoso, gap de centenas de metros), não
# quem está a ~200 m por nunca frear -- com divisor 600 o líder
# esperava o nunca-frear e ele era P1 no fácil (juiz 95/100).
_RUBBER_AHEAD_DIVISOR = {"facil": 1800.0, "normal": 700.0,
                         "dificil": 600.0}
_RUBBER_BEHIND_DIVISOR = 500.0
# Severidade da derrapagem igual nas três dificuldades (ver o
# comentário do termo base acima): a assistência do fácil é
# lateral/recuperação + IA, nunca subsídio longitudinal. O dict
# fica para o scrub da zebra e para leitura do código por
# dificuldade, com o mesmo valor em todas.
_SLIDE_SEVERITY = {"facil": 1.0, "normal": 1.0, "dificil": 1.0}
# Etapa 1: teto fora da pista do facil 22 -> 17 (22 subsidiava
# nunca-frear); continua acima dos 14 do normal/dificil.
_OFFROAD_MAX_BY_DIFFICULTY = {"facil": 17.0, "normal": _OFFROAD_MAX_SPEED,
                              "dificil": _OFFROAD_MAX_SPEED}
# No fácil a curva empurra menos o kart para fora: quem está aprendendo
# pelos bipes fica na pista com mais facilidade.
# Etapa 1: centrífuga do facil 0,85 -> 1,05 (0,85 subsidiava
# nunca-frear; a orientação por bip compensa no mesmo valor).
_CENTRIFUGAL_BY_DIFFICULTY = {"facil": 0.85, "normal": _CENTRIFUGAL,
                              "dificil": _CENTRIFUGAL}
_AI_SPEED_CAP = 1.0  # igual ao jogador, nunca acima
# Desaceleração assumida no perfil de velocidade da IA, por
# dificuldade: no fácil ela freia bem antes; no difícil, no limite
# do freio de verdade (28 m/s²), como um piloto treinado.
# Etapa 1: antes 23/27/28,5 (freio no limite físico no dificil).
_AI_BRAKE_PROFILE_DECEL = {"facil": 26.0, "normal": 26.0, "dificil": 27.5}
# Precisão da linha da IA: no difícil ela anda na linha ideal, sem o
# balanço senoidal e com pouco desvio lateral próprio; no fácil ela
# serpenteia mais, como um piloto menos experiente.
_AI_WOBBLE = {"facil": 0.12, "normal": 0.04, "dificil": 0.015}
_AI_OFFSET_RANGE = {"facil": 0.18, "normal": 0.12, "dificil": 0.08}
# Retomada da IA saindo das curvas: no difícil ela volta a acelerar
# mais cedo e mais forte; no fácil, retoma devagar. É reação de piloto,
# não teto de velocidade -- o teto continua igual ao do jogador.
# Etapa 1: antes 1,25/1,58/1,65 -- retomada sobre-humana era o
# maior subsídio escondido da IA (reteste jogabilidade). Agora a
# vantagem de retomada é pequena e declarada.
# Bot dentro da física do jogador: mesma retomada do jogador
# (antes 1,25/1,58/1,65 — subsídio sobre-humano escondido).
_AI_ACCEL_FACTOR = {"facil": 1.0, "normal": 1.0, "dificil": 1.0}
# Espera da IA para usar o item pego (s): no difícil ela usa quase na
# hora; no fácil demora, dando tempo de o jogador reagir.
_AI_ITEM_DELAY = {"facil": (2.0, 4.5), "normal": (0.8, 2.2),
                  "dificil": (0.4, 1.2)}
# Precisão de linha da IA na derrapagem: acumula mais devagar que o
# jogador, e mais devagar conforme a dificuldade -- é precisão, não
# ignorar a curva (o teto continua o do jogador).
# Etapa 1: antes 0,65/0,45/0,4 (quase nao derrapava).
# Bot dentro da física do jogador: derrapa como o jogador
# (antes 0,65/0,45/0,4 — quase não derrapava).
_AI_SLIDE_BUILD_FACTOR = {"facil": 1.0, "normal": 1.0, "dificil": 1.0}
_DIFFICULTY_ALIASES = {
    "facil": "facil", "fácil": "facil", "easy": "facil",
    "normal": "normal", "medio": "normal", "médio": "normal", "medium": "normal",
    "dificil": "dificil", "difícil": "dificil", "hard": "dificil",
}


def _normalize_difficulty(difficulty):
    return _DIFFICULTY_ALIASES.get(str(difficulty).lower(), "normal")


def curve_safe_speed(curve, difficulty="normal", vehicle="carro"):
    """Velocidade (m/s) que uma curva aceita sem derrapagem.

    Curvas leves (``|curve| <= 0,30``) aceitam 42 m/s (a base
    absoluta ``_CURVE_SAFE_BASE``, não o teto de reta de 44). Acima
    disso a velocidade segura cai de forma quadrática: cerca de 35,8 m/s
    numa curva 0,5, 30,1 numa 0,65, 23,6 numa 0,8 e 18,8 numa 0,9 --
    "freie antes de virar", como ensina o tutorial, e entrar voando
    numa curva forte custa derrapagem crescente com o excesso. Entrar bem acima disso faz o kart
    derrapar (perde aderência e velocidade); frear ou soltar o
    acelerador antes evita a derrapagem e sai da curva mais rápido.

    A física é a mesma em qualquer dificuldade (o parâmetro
    ``difficulty`` é aceito por compatibilidade, mas não muda o valor):
    quem muda com a dificuldade são os oponentes.
    """
    excess = max(0.0, abs(curve) - _CURVE_SCRUB_THRESHOLD)
    # Etapa 5D: a moto faz a mesma curva um pouco mais rápido
    # (curve_safe_factor da ficha); o carro lê a tabela pura.
    return _CURVE_SAFE_BASE * get_vehicle(vehicle).curve_safe_factor * max(
        0.4, 1.0 - _CURVE_SCRUB * excess
        - _CURVE_SCRUB_QUADRATIC * excess * excess)


def _smoothed_curve(track, distance):
    """Curva efetiva com transição suave entre segmentos.

    Média ponderada da curva 18 m atrás, no ponto e 18 m à frente, para a
    força centrífuga não mudar de uma vez na fronteira dos segmentos.
    """
    return (0.25 * track.curve_at(distance - 18.0)
            + 0.5 * track.curve_at(distance)
            + 0.25 * track.curve_at(distance + 18.0))


def _item_weights(position, total_karts):
    """Pesos dos seis itens da caixa conforme a posição (ordem ITEMS).

    Líder recebe sobretudo defesa (escudo/óleo), algum turbo/
    recuperação, casco raro (5-10%, correção 2 da 5A: líder
    defensivo demais) e nenhum raio -- item de líder não fecha
    corrida, mas também não é só escudo repetido. Quem
    está atrás recebe turbo, casco, recuperação e, só no fundo do
    pelotão, raio: ajuda real de recuperação, sem vitória
    automática (cada item tem contrapeso: casco desvia/bloqueia,
    raio só morde em reta, recuperação não passa de 15 m/s).
    """
    if total_karts <= 1:
        frac = 0.5
    else:
        frac = (max(1, min(total_karts, position)) - 1) / (total_karts - 1)
    # Correção 5 da 5A (raio da cauda invisível): limiar 0,55 ->
    # 0,38 fez o raio aparecer, mas o re-julgamento mediu só 2,4%
    # das coletas do novato (faixa-alvo 4-6%) e o doc errava o
    # último (~17% alegado; o peso real era 13,6%).
    # Correção 6: limiar 0,30 (3º de 8, frac 0,286, segue com 0;
    # líder/2º/3º intactos) com curva côncava. Primeira
    # calibração (expoente 0,85, peso 2,6, último 13,6%) mediu
    # novato 3,7% das coletas nas sementes de ajuste 520000+,
    # ainda abaixo da faixa 4-6%; expoente 0,78 e peso 3,5:
    # 4º ~7,6%, 5º ~11,7%, 6º ~14,3%, último ~17,5%
    # (3,5/(5,2+2,0+2,0+3,6+3,7+3,5)). Alcance 260 m, teto 82%
    # por 2,4 s e escudo bloqueia: aparece sem snowball reverso.
    raio = (0.0 if frac < 0.30
            else ((frac - 0.30) / 0.70) ** 0.78 * 3.5)
    # Correção 5A: o líder recebia escudo em 51% das coletas
    # (3-4 escudos/corrida; experiência do líder = escudo+óleo em
    # 83%). Correção 2: líder defensivo demais (casco 3%, raio 0%,
    # 78-86% escudo/óleo/recuperação) -- casco do líder entra com
    # ~7% (atira para a frente: variedade sem fechar a corrida de
    # quem vem atrás; raio do líder segue 0%). Líder aprox.:
    # escudo 36% / óleo 26% / recuperação 17% / turbo 13% /
    # casco 7%.
    # Correção 4 da 5A (comeback do fundo): turbo/recuperação
    # do fundo mais fortes para quem disputa a cauda (novato)
    # ter ajuda real; líder intacto (frac=0 não muda).
    return (1.0 + 4.2 * frac,    # turbo: 1,0 (líder) .. 5,2 (último)
            2.7 - 0.7 * frac,    # escudo: 2,7 .. 2,0
            1.9 + 0.1 * frac,    # óleo: 1,9 .. 2,0 (defesa do líder)
            0.55 + 3.05 * frac,  # casco: ~7% no líder .. 3,6 no último
            1.3 + 2.4 * frac,    # recuperação: 1,3 .. 3,7
            raio)                # raio: só do meio para trás


@dataclass
class Kart:
    """Estado de um kart na corrida."""

    name: str
    distance: float = 0.0  # metros percorridos desde a largada
    lateral: float = 0.0  # -1..1 dentro da pista; fora disso, fora da pista
    speed: float = 0.0  # m/s; negativo = ré
    item: Optional[str] = None
    shield_time: float = 0.0
    boost_time: float = 0.0
    # Fator do boost ativo: item turbo usa _BOOST_FACTOR; drift e
    # vácuo disparam fatores menores (ver _DRIFT_BOOST/_SLIP_BURST).
    boost_factor: float = _BOOST_FACTOR
    boost_source: str = ""  # "turbo"|"drift"|"vacuo" (rótulo do HUD)
    spin_time: float = 0.0
    grip_time: float = 0.0  # aderência extra (item recuperação)
    slow_time: float = 0.0  # teto reduzido (raio de quem vem atrás)
    drift_charge: float = 0.0  # carga do drift-boost (0..tier2+)
    drift_tier: int = 0  # nível de carga já anunciado (0/1/2)
    drifting: bool = False  # carregando drift neste instante
    drift_cooldown: float = 0.0  # recarga entre boosts (motivo do drift_fail)
    slipstream_time: float = 0.0  # s contínuos no vácuo de outro kart
    slipstream_factor: float = 1.0  # multiplicador de teto do vácuo
    slide: float = 0.0  # 0..1 derrapagem por entrar rápido demais na curva
    steer_current: float = 0.0  # volante efetivo com rampa (-1..1)
    finished: bool = False
    finish_time: Optional[float] = None
    is_player: bool = False
    # Etapa 5D: veículo deste kart ("carro" padrão = física atual).
    vehicle: str = "carro"

    def __post_init__(self):
        self.vehicle = normalize_vehicle(self.vehicle)
        if self.boost_time <= 0:
            self.boost_factor = get_vehicle(self.vehicle).turbo_factor

    @property
    def spec(self):
        """Ficha do veículo (vehicles.VehicleSpec)."""
        return get_vehicle(self.vehicle)


# Correções 7/9 da 5A: uid sequencial estável POR CORRIDA.
# Antes o evento casco_incoming levava id(proj) (~1,35e14) e o
# cliente clampava int a 1e12: TODOS os cascos viravam o mesmo
# id e o 2º/3º era silenciado como escalada do 1º (fusão
# dois/três nunca falava no caminho real). A correção 7 pôs um
# contador global do processo -- distinto, mas quebrava o
# determinismo: mesma seed em corridas/processos diferentes
# gerava projectile_id diferentes (test_same_seed_same_race
# vermelho) e salas simultâneas vazavam ordem uma na outra.
# Correção 9: cada Race/OnlineRace tem os próprios contadores
# começando em 1 (projétil e, por higiene, óleo): dentro da
# corrida os ids distinguem; entre corridas/salas eles podem
# repetir -- o escopo do id é a corrida/sala (o cliente só
# está numa sala por vez e o reset de corrida limpa o estado
# de fusão; ver PROTOCOLO.md). Mesma seed => mesmos eventos e
# snapshot, em qualquer processo. Construção direta sem
# contador (teste/ferramenta) nasce uid=0 (desconhecido);
# _use_item sem contador deriva max+1 da lista recebida, e o
# caminho de produção sempre passa o contador da corrida.


@dataclass
class _OilPool:
    """Poça de óleo deixada na pista (distância absoluta da corrida)."""

    distance: float
    lateral: float
    owner: object  # nome (corrida solo) ou id (online) de quem deixou
    age: float = 0.0  # segundos desde que foi deixada; expira em _OIL_TTL
    # Correção 7: uid estável -- _oil_warned guardava id(pool) e
    # uma poça nova reusando o endereço da expirada nascia
    # "já avisada" (aviso suprimido). Correção 9: contador da
    # corrida (começa em 1 por corrida/sala).
    uid: int = 0


@dataclass
class _Projectile:
    """Casco lançado à frente (distância absoluta da corrida)."""

    distance: float
    lateral: float
    speed: float
    owner: object  # nome (solo) ou id (online) de quem lançou
    travelled: float = 0.0
    # Avisos POR ALVO e por marco (55/35/18 m): o booleano antigo
    # gerava alarme falso fora da linha e nunca avisava o segundo
    # alvo. Chave: id(kart); valor: conjunto de marcos já avisados.
    warned: object = None
    homing_used: float = 0.0  # correção lateral já gasta (teto abaixo)
    cruise_speed: float = 0.0  # velocidade de cruzeiro (após a rampa)
    # Fechamento máximo em voo (correção 4 da 5A): cap dinâmico
    # em relação à velocidade ATUAL do alvo na linha -- alvo
    # freando não faz o fechamento explodir.
    closing_cap: float = 0.0
    uid: int = 0  # contador da corrida/sala (correção 9)


def step_kart(kart, track, dt, steer, accelerate, brake, max_speed=None,
              allow_reverse=True, difficulty="normal", accel_factor=1.0,
              slide_build_factor=1.0, drift=False):
    """Avança a física de um kart por ``dt`` segundos e retorna eventos.

    ``steer`` vai de -1 (esquerda) a 1 (direita). A direção lateral é
    proporcional à velocidade e a força centrífuga empurra o kart para fora
    nas curvas, de modo que é preciso virar para dentro da curva para se
    manter na pista. Fora da pista (|lateral| > 1) a velocidade máxima cai e
    o atrito aumenta; o turbo eleva a velocidade máxima e, girando
    (``spin_time`` > 0), o kart não acelera nem vira.

    Curvas fortes cobram velocidade (ver :func:`curve_safe_speed`, com a
    severidade da ``difficulty``): entrar bem acima da velocidade segura
    faz o kart derrapar -- ``kart.slide`` sobe, a direção responde menos, o
    empurrão para fora aumenta e o atrito dos pneus derruba a velocidade
    para abaixo da segura. Quem freia ou solta o acelerador antes da curva
    não derrapa e sai dela mais rápido do que quem entra voando.

    Ré: segurar o freio com o kart parado (ou já de ré) engata a ré, até
    ``-_REVERSE_MAX_SPEED`` m/s (menos fora da pista; o turbo não aumenta a
    ré). Frear andando para frente só para o kart neste passo -- a ré entra
    no passo seguinte, se o freio continuar segurado, como promete o
    tutorial. Acelerar de ré freia a ré até parar e só então acelera para
    frente. Como o deslocamento lateral é proporcional à velocidade (com
    sinal), virar o volante de ré inverte o deslocamento lateral, como num
    carro real. Girando, a velocidade só decai até zero: não engata ré.
    A distância nunca passa de ``_MIN_DISTANCE`` metros atrás da largada.
    ``allow_reverse=False`` (usado pela IA) faz o freio só parar o kart.

    Drift-boost (Etapa 5A): ``drift=True`` segurado em curva
    média/forte, acelerando e na pista, carrega dois níveis
    (eventos ``drift_charge``) -- o volante continua livre para
    seguir os pulsos do bip de orientação, sem precisar segurar a
    direção a curva inteira; soltar o drift ou sair da curva
    dispara ``drift_boost``; sair da pista ou rodar perde a carga
    (``drift_lost``). Enquanto carrega há arrasto -- técnica com
    custo, não velocidade grátis em reta.
    """
    events = []
    if dt <= 0:
        return events
    steer = max(-1.0, min(1.0, float(steer)))
    # Etapa 5D: ficha do veículo manda na física deste kart.
    # max_speed=None = teto do veículo (jogador); a IA passa o
    # alvo dela (ritmo x ficha) explicitamente.
    spec = get_vehicle(getattr(kart, "vehicle", "carro"))
    if max_speed is None:
        max_speed = spec.max_speed

    offroad = abs(kart.lateral) > 1.0
    if offroad and not getattr(kart, "_was_offroad", False):
        events.append(("offroad", {}))
    kart._was_offroad = offroad

    # Derrapagem: excesso de velocidade em curva forte acumula perda de
    # aderência; fora dessa situação ela se recupera aos poucos. Uma folga
    # de 3 m/s acima da velocidade segura não derrapa, para um erro
    # pequeno de ponto de freada não custar a curva inteira.
    curve = _smoothed_curve(track, kart.distance)
    safe_speed = curve_safe_speed(curve, difficulty, spec.id)
    # --- Drift-boost: carga, disparo e perda (ver docstring) ---
    kart.drift_cooldown = max(
        0.0, getattr(kart, "drift_cooldown", 0.0) - dt)
    kart._drift_cooldown = kart.drift_cooldown
    drift_safe = safe_speed * (kart.boost_factor
                               if kart.boost_time > 0 else 1.0)
    # Trava do drift POR ENTRADA NA CURVA (correção 5A): quem
    # entrou acima da segura +3 (ou derrapou forte nela) não
    # carrega drift NAQUELA curva inteira. A trava antiga era por
    # instante: o scrub derrubava a velocidade dentro da curva e
    # o drift passava a carregar, resgatando quem entrou voando
    # (nunca-frear colhia ~10 boosts/corrida). A trava só solta
    # quando a curva acaba (|curva| < limiar do drift).
    in_drift_curve = abs(curve) >= _DRIFT_MIN_CURVE
    if not in_drift_curve:
        kart._drift_curve_locked = False
        kart._drift_curve_entered = False
    elif not getattr(kart, "_drift_curve_entered", False):
        kart._drift_curve_entered = True
        kart._drift_curve_locked = (
            kart.speed > drift_safe + _DRIFT_MAX_EXCESS
            or getattr(kart, "slide", 0.0) >= 0.15)
    if in_drift_curve and getattr(kart, "slide", 0.0) >= 0.65:
        # Derrapou de verdade nesta curva: perde o direito ao
        # drift nela (e a carga que tinha, sem boost).
        if not getattr(kart, "_drift_curve_locked", False):
            kart._drift_curve_locked = True
            if kart.drift_charge >= 0.3:
                events.append(("drift_lost",
                               {"tier": kart.drift_tier,
                                "reason": "slide"}))
            kart.drifting = False
            kart.drift_charge = 0.0
            kart.drift_tier = 0
    drift_locked = bool(getattr(kart, "_drift_curve_locked", False))
    want_drift = (not drift_locked
                  and bool(drift) and accelerate and not brake
                  and kart.drift_cooldown <= 0.0
                  and kart.spin_time <= 0 and not offroad
                  and kart.speed >= _DRIFT_MIN_SPEED
                  and kart.speed <= drift_safe + _DRIFT_MAX_EXCESS
                  and getattr(kart, "slide", 0.0) < 0.15
                  and abs(curve) >= _DRIFT_MIN_CURVE
                  and steer * curve >= -0.5)
    # Já driftando e ainda segurando na curva: mantém o drift mesmo
    # se a velocidade passar da folga (só para de carregar). Sem
    # isto o impulso disparava no meio da curva e a derrapagem
    # seguinte custava mais que o ganho (medido: +1,45 s no trecho).
    hold_drift = (not drift_locked
                  and kart.drifting and bool(drift) and accelerate
                  and not brake and kart.spin_time <= 0
                  and not offroad
                  and abs(curve) >= _DRIFT_MIN_CURVE
                  and steer * curve >= -0.5)
    if want_drift or hold_drift:
        kart.drifting = True
        if want_drift:
            kart.drift_charge = min(
                _DRIFT_TIER2_CHARGE + 0.4,
                kart.drift_charge + dt * (0.75 + 0.5 * abs(curve))
                * spec.drift_charge_factor)
        tier = (2 if kart.drift_charge >= _DRIFT_TIER2_CHARGE
                else 1 if kart.drift_charge >= _DRIFT_TIER1_CHARGE
                else 0)
        if tier > kart.drift_tier:
            kart.drift_tier = tier
            events.append(("drift_charge", {"tier": tier}))
    elif kart.drifting or kart.drift_charge > 0.0:
        if offroad or kart.spin_time > 0:
            if kart.drift_charge >= 0.3:
                events.append(("drift_lost", {"tier": kart.drift_tier}))
        elif kart.drift_tier >= 1:
            factor, duration = spec.drift_boost[kart.drift_tier - 1]
            # Não rebaixa um turbo de item já ativo, mais forte.
            if kart.boost_time <= 0 or factor > kart.boost_factor:
                kart.boost_factor = factor
                kart.boost_time = max(kart.boost_time, duration)
                kart.boost_source = "drift"
            events.append(("drift_boost", {
                "tier": kart.drift_tier, "factor": factor,
                "duration": duration}))
        kart.drifting = False
        kart.drift_charge = 0.0
        kart.drift_tier = 0
        kart.drift_cooldown = 4.0  # sem farmar boost em curvas coladas
        kart._drift_cooldown = kart.drift_cooldown
    slide = getattr(kart, "slide", 0.0)
    # Turbo (Etapa 1, reteste jogabilidade 42/100: "turbo quebrado"):
    # a velocidade segura da reta e MAX_SPEED, entao passar de
    # MAX_SPEED com turbo acumulava derrapagem na reta, o teto
    # efetivo desabava e o turbo andava MENOS que sem turbo
    # (pico 44,4 m/s contra teto de 59,6; distancia em 6 s menor).
    # Com turbo, a segura sobe na mesma proporcao do teto: na reta
    # nao derrapa, e em curva forte continua derrapando se entrar
    # acima da segura proporcional -- turbo ajuda, nao ignora curva.
    slide_safe = safe_speed * (kart.boost_factor
                               if kart.boost_time > 0 else 1.0)
    excess = kart.speed - slide_safe
    # Severidade igual nas três dificuldades (=1): amortecer a
    # derrapagem no fácil subsidiava frear tarde/voar e invertia o
    # ensinamento do tutorial (ver constantes acima).
    severity = _SLIDE_SEVERITY[_normalize_difficulty(difficulty)]
    slide_depth = spec.slide_depth * severity
    # Derrapagem e fenômeno de curva: em reta/curva leve nao ha
    # perda de aderencia por velocidade (o excesso pós-turbo na
    # reta so decai pelo clamp do teto, sem slide nem arrasto).
    if (excess > _SLIDE_TOLERANCE and kart.spin_time <= 0
            and abs(curve) > _CURVE_SCRUB_THRESHOLD):
        # Custo crescente (superlinear) com o excesso: um pouco acima
        # da folga derrapa leve; voando, satura em fração de segundo e
        # o atrito derruba bem abaixo da segura -- nunca-frear perde
        # para frear em qualquer pista (rodada 3). No turbo a
        # assistência de direção amortece o acúmulo.
        over = excess - _SLIDE_TOLERANCE
        # Acúmulo superlinear no excesso: passar 1-2 m/s da folga
        # acumula devagar (derrapagem leve e curta); entrar voando
        # (excesso ~7-10 m/s) satura em fração de segundo.
        build = min(_SLIDE_BUILD_MAX,
                    _SLIDE_BUILD_COEF * over * over)
        if kart.boost_time > 0:
            build *= _BOOST_SLIDE_BUILD_FACTOR
        if kart.drifting:
            build *= 0.15  # drift intencional não é derrapagem
        if kart.grip_time > 0:
            build *= 0.35  # item recuperação: aderência extra
        slide = min(1.0, slide + dt * severity * slide_build_factor
                    * spec.slide_build_factor * build)
        if slide > 0.25 and not getattr(kart, "_was_sliding", False):
            events.append(("slide", {"strength": abs(curve)}))
    elif kart.speed < slide_safe:
        # Abaixo da segura a aderência volta -- mas quem entrou
        # voando já pagou: a velocidade foi derrubada bem abaixo da
        # segura e a retomada leva segundos. Slide saturado (ver
        # _SLIDE_SATURATED) recupera devagar: o scrub residual
        # cobra também na reta seguinte à curva.
        recovery = (_SLIDE_RECOVERY_BELOW_SAFE
                    + _SLIDE_RECOVERY_PROPORTIONAL * slide) / severity
        if slide > _SLIDE_SATURATED:
            # Dentro de curva (longa do Farol) o pneu arrastado
            # continua quente: recuperação ainda mais lenta que
            # na reta, onde vale o residual de sempre.
            recovery *= (
                _SLIDE_RECOVERY_SATURATED_CURVE_FACTOR
                if abs(curve) > _CURVE_SCRUB_THRESHOLD
                else _SLIDE_RECOVERY_SATURATED_FACTOR)
        slide = max(0.0, slide - dt * recovery)
    else:
        slide = max(0.0, slide - dt * _SLIDE_RECOVERY)
    kart.slide = slide
    kart._was_sliding = slide > 0.25

    # Velocidade máxima efetiva neste instante (frente e ré). Derrapando,
    # o teto cai: não adianta manter o pé embaixo.
    effective_max = max_speed * (1.0 - slide_depth * slide)
    if kart.boost_time > 0:
        effective_max *= kart.boost_factor
    # Vácuo (fator calculado por _update_slipstream) e raio.
    effective_max *= getattr(kart, "slipstream_factor", 1.0)
    if kart.slow_time > 0:
        effective_max *= _RAIO_SLOW_FACTOR
    if offroad:
        # Teto de terra da ficha; o fácil perdoa na mesma proporção
        # de sempre (17/14 no carro).
        offroad_cap = spec.offroad_max * (
            _OFFROAD_MAX_BY_DIFFICULTY[_normalize_difficulty(difficulty)]
            / _OFFROAD_MAX_SPEED)
        if kart.grip_time > 0:
            offroad_cap += 3.0  # recuperação volta à pista mais fácil
        effective_max = min(effective_max, offroad_cap * (1.3 if kart.boost_time > 0 else 1.0))
    reverse_max = (min(_OFFROAD_REVERSE_MAX_SPEED, spec.reverse_max * 0.5)
                   if offroad else spec.reverse_max)

    if offroad and kart.spin_time <= 0:
        # Atrito extra fora da pista, sempre em direção a zero, aplicado
        # antes do pedal: assim a ré na terra estabiliza no teto dela
        # (-4 m/s), só acelerando mais devagar até lá.
        if kart.speed > 0:
            kart.speed = max(0.0, kart.speed - spec.offroad_friction * dt)
        else:
            kart.speed = min(0.0, kart.speed + spec.offroad_friction * dt)

    # Aceleração, freio/ré e atrito. Velocidade negativa é ré.
    if kart.spin_time > 0:
        # Girando, só perde velocidade até parar, nos dois sentidos.
        if kart.speed > 0:
            kart.speed = max(0.0, kart.speed - 22.0 * dt)
        else:
            kart.speed = min(0.0, kart.speed + 22.0 * dt)
    elif brake:
        if kart.speed > 0:
            # Freando para frente: para em zero neste passo; a ré só engata
            # no passo seguinte, se o freio continuar segurado.
            kart.speed = max(0.0, kart.speed - spec.brake_decel * dt)
        elif allow_reverse:
            # Parado ou já de ré: engata/acelera a ré até o teto. Se já
            # estiver acima do teto (entrou na terra de ré), o corte gradual
            # abaixo reduz, sem travar de uma vez.
            if kart.speed > -reverse_max:
                kart.speed = max(-reverse_max,
                                 kart.speed - _REVERSE_ACCELERATION * dt)
        else:
            # Sem ré (IA): o freio só traz a velocidade de volta a zero.
            kart.speed = min(0.0, kart.speed + spec.brake_decel * dt)
    elif accelerate:
        if kart.speed < 0:
            # Acelerar de ré primeiro freia a ré até parar; a aceleração
            # para frente começa no passo seguinte.
            kart.speed = min(0.0, kart.speed + spec.brake_decel * dt)
        else:
            # Acelera forte no início e mais devagar perto da velocidade máxima.
            # Etapa 1: retomada 20% mais forte para todos (jogador e
            # IA, cuja vantagem relativa continua no accel_factor):
            # corrida rumo a 2-3 min e erro de curva/offroad custa
            # menos tempo de retomada, sem mudar teto nem curva segura.
            headroom = max(0.0, 1.0 - kart.speed / effective_max) if effective_max > 0 else 0.0
            extra = accel_factor * spec.accel_factor
            if getattr(kart, "slipstream_factor", 1.0) > 1.02:
                extra *= 1.20  # no vácuo a retomada é mais forte (suavizado na 5A)
            if kart.grip_time > 0:
                extra *= 1.15
            kart.speed += (4.0 + 9.2 * headroom) * extra * dt
            if kart.drifting and \
                    kart.drift_charge < _DRIFT_TIER2_CHARGE:
                # Custo do drift: arrasto enquanto carrega. Com a
                # carga cheia o arrasto para -- segurar até a saída
                # da curva (como o tutorial ensina) não pode custar
                # mais que o impulso devolve.
                kart.speed = max(0.0, kart.speed - _DRIFT_DRAG * dt)
    else:
        # Sem acelerar, o atrito com o ar e o chão reduz a velocidade,
        # nos dois sentidos, até parar.
        friction = (_COAST_FRICTION_BASE + abs(kart.speed) * _COAST_FRICTION_PER) * dt
        if kart.speed > 0:
            kart.speed = max(0.0, kart.speed - friction)
        else:
            kart.speed = min(0.0, kart.speed + friction)
    if kart.speed > effective_max:
        # Acima do teto (fim do turbo ou saída da pista), desacelera
        # gradual. Derrapando, o clamp é suave: quem derruba a
        # velocidade é o atrito da derrapagem abaixo -- se o clamp
        # freasse forte, ele seria um freio automático eficiente e
        # nunca-frear voltaria a vencer.
        clamp_rate = 3.0 if slide > 0.0 else 14.0
        kart.speed = max(effective_max, kart.speed - clamp_rate * dt)
    elif kart.speed < -reverse_max:
        # Ré acima do teto (saiu da pista de ré), desacelera gradual.
        kart.speed = min(-reverse_max, kart.speed + 14.0 * dt)

    if slide > 0.0 and kart.speed > slide_safe * (1.0 - slide_depth * slide):
        # Atrito da derrapagem, proporcional ao slide acumulado (sem
        # termo base: ver _SLIDE_DRAG_PER): derruba a velocidade para
        # bem abaixo da segura. É o custo de entrar rápido demais --
        # maior que o de frear um pouco antes da curva, como ensina
        # o tutorial.
        kart.speed = max(slide_safe * (1.0 - slide_depth * slide),
                         kart.speed - _SLIDE_DRAG_PER * slide * dt)

    # Scrub de pneu por excesso grande (Etapa 5A): entrar voando
    # numa curva forte arrasta o pneu de lado e perde velocidade
    # na hora, proporcional ao excesso acima da segura + folga do
    # drift. Sem isto, com teto 44 e itens frequentes, nunca-frear
    # voltava a bater quem freia no tom (165 s contra 171 s na
    # matriz); quem freou (excesso pequeno) não paga nada.
    # Correção 5A: o scrub antigo (5,5*excesso/s, piso segura+3)
    # cobrava tarde e a retomada devolvia rápido demais -- no
    # trecho isolado 0,8/0,9 nunca-frear terminava mais rápido
    # que frear até a segura. Agora o scrub morde a partir de
    # segura+2 (a margem ensinada) superlinear (2,2*excesso^1,5, teto 60) rumo ao piso
    # segura+1: excesso grande paga na hora, erro pequeno de
    # ponto de freada quase não paga.
    if (kart.spin_time <= 0 and abs(curve) > _CURVE_SCRUB_THRESHOLD
            and kart.speed > slide_safe + 2.0):
        over = kart.speed - slide_safe - 2.0
        # Superlinear: erro pequeno de ponto de freada (novato)
        # paga pouco; voar (excesso grande) paga na hora.
        kart.speed = max(slide_safe + 1.0,
                         kart.speed
                         - min(60.0, 2.2 * over ** 1.5) * dt)

    if (kart.spin_time <= 0 and kart.boost_time <= 0
            and not kart.drifting
            and kart.speed > 0.0 and abs(curve) > _CURVE_SCRUB_THRESHOLD
            and abs(kart.lateral) > _EDGE_SCRUB_START
            and getattr(kart, "steer_current", 0.0) * kart.lateral > 0.0):
        # Scrub da zebra (ver _EDGE_SCRUB_START): só com o volante
        # empurrando para a borda -- estacionar na zebra segurando
        # cima+lado sustenta abaixo da segura; corrigir para o
        # centro não paga.
        penetration = min(1.0, (abs(kart.lateral) - _EDGE_SCRUB_START)
                          / (1.0 - _EDGE_SCRUB_START))
        cap = safe_speed * (1.0 - _EDGE_SCRUB_DEPTH * penetration
                            * severity)
        if kart.speed > cap:
            kart.speed = max(cap, kart.speed
                             - _EDGE_SCRUB_RATE * penetration * dt)

    # Movimento lateral: direção do piloto menos o empurrão centrífugo.
    # Com velocidade negativa (ré), o termo do volante inverte o sinal, como
    # num carro real; o centrífugo usa o quadrado e segue empurrando para
    # fora, mas na ré ele é pequeno (velocidade baixa).
    speed_ratio = kart.speed / spec.max_speed
    if kart.spin_time <= 0:
        # Derrapando, o volante responde menos (subesterço); no turbo,
        # a assistência de direção responde mais.
        steer_gain = (_BOOST_STEER_GAIN if kart.boost_time > 0
                      else 1.0) * spec.steer_gain
        if kart.drifting:
            steer_gain = max(steer_gain, 1.15)  # drift vira um pouco mais
        # Assistência de borda (ver _EDGE_ASSIST_START): só amortece
        # volante que empurra para a borda próxima, nunca o que volta
        # para o centro -- corrigir continua com autoridade total.
        # De ré o deslocamento inverte, então o sinal efetivo é o do
        # deslocamento, não o da tecla.
        # Rampa do volante: sobe/volta com taxa finita (ver
        # _STEER_RAMP_RATE); o comando bruto continua valendo para
        # drift/condições, o deslocamento usa o volante efetivo.
        current = getattr(kart, "steer_current", 0.0)
        if abs(steer) <= abs(current) and steer * current >= 0:
            rate = _STEER_RELEASE_RATE
        elif abs(current) < 0.5:
            rate = _STEER_RAMP_RATE  # resposta inicial
        else:
            rate = _STEER_RAMP_RATE * 0.45  # fundo do volante
        step = rate * dt
        if steer > current:
            current = min(steer, current + step)
        else:
            current = max(steer, current - step)
        kart.steer_current = current
        edge_factor = 1.0
        displacement_sign = current * speed_ratio
        if displacement_sign * kart.lateral > 0.0 \
                and abs(kart.lateral) > _EDGE_ASSIST_START:
            over = min(1.0, (abs(kart.lateral) - _EDGE_ASSIST_START)
                       / (1.0 - _EDGE_ASSIST_START))
            edge_factor = 1.0 - (1.0 - _EDGE_ASSIST_MIN) * over * over
        kart.lateral += (current * _STEER_LATERAL_RATE * steer_gain
                         * edge_factor
                         * (1.0 - _SLIDE_STEER_LOSS * slide)
                         * speed_ratio * dt)
    else:
        # Girando, o volante efetivo volta ao centro: sem isto o
        # kart "lembrava" da direção soltada e deslocava ao retomar.
        current = getattr(kart, "steer_current", 0.0)
        step = _STEER_RELEASE_RATE * dt
        kart.steer_current = (max(0.0, current - step) if current > 0
                              else min(0.0, current + step))
    # A curva já vem suavizada entre segmentos; derrapando, o empurrão
    # para fora é ainda maior; no turbo, a assistência segura o kart.
    centrífugal = (_CENTRIFUGAL_BY_DIFFICULTY[_normalize_difficulty(difficulty)]
                   * spec.centrifugal_factor)
    if kart.boost_time > 0:
        centrífugal *= _BOOST_CENTRIFUGAL_FACTOR
    if kart.drifting:
        centrífugal *= 0.72  # drift segura a linha da curva
    if kart.grip_time > 0:
        centrífugal *= 0.65  # recuperação: menos empurrão para fora
    if curve * kart.lateral < 0.0 and abs(kart.lateral) > _EDGE_CAMBER_START:
        # Deriva para a borda próxima: cambagem amortece (ver acima).
        over = min(1.0, (abs(kart.lateral) - _EDGE_CAMBER_START)
                   / (1.0 - _EDGE_CAMBER_START))
        centrífugal *= 1.0 - (1.0 - _EDGE_CAMBER_MIN) * over * over
    kart.lateral -= (curve * centrífugal * (1.0 + _SLIDE_CENTRIFUGAL_GAIN * slide)
                     * speed_ratio * speed_ratio * dt)
    kart.lateral = max(-_LATERAL_LIMIT, min(_LATERAL_LIMIT, kart.lateral))

    kart.distance += kart.speed * dt
    if kart.distance < _MIN_DISTANCE:
        # Parede atrás da largada: volta um pouco, mas não some para trás.
        # Posição e volta seguem coerentes (volta é limitada a 1..laps).
        kart.distance = _MIN_DISTANCE
        kart.speed = max(0.0, kart.speed)

    # Temporizadores dos efeitos.
    kart.shield_time = max(0.0, kart.shield_time - dt)
    kart.boost_time = max(0.0, kart.boost_time - dt)
    if kart.boost_time <= 0:
        kart.boost_factor = spec.turbo_factor
        kart.boost_source = ""
    kart.spin_time = max(0.0, kart.spin_time - dt)
    kart.grip_time = max(0.0, kart.grip_time - dt)
    kart.slow_time = max(0.0, kart.slow_time - dt)
    return events


# ---------------------------------------------------------------------------
# Ajudantes compartilhados entre a corrida solo e a online
# ---------------------------------------------------------------------------

def _lap_of(kart, track, laps):
    return max(1, min(laps, int(kart.distance // track.lap_length) + 1))


def _ranking(karts):
    """Karts ordenados da melhor para a pior posição.

    Quem terminou vem antes, na ordem do tempo de chegada; os demais, pela
    distância percorrida.
    """
    return sorted(
        karts,
        key=lambda k: (
            0 if k.finished else 1,
            k.finish_time if k.finished and k.finish_time is not None else 0.0,
            -k.distance,
        ),
    )


def _position_of(kart, karts):
    return _ranking(karts).index(kart) + 1


def _use_item(kart, pools, owner, karts=None, projectiles=None,
              kart_ids=None, uid_counters=None):
    """Aplica o item guardado pelo kart; retorna o evento ou None.

    ``karts``/``projectiles`` são o contexto da corrida para os
    itens da Etapa 5A que afetam outros karts (casco e raio);
    sem contexto, casco/raio só consomem o item sem efeito.
    O evento traz ``affected``/``blocked`` (nomes, para fala) e
    ``affected_ids``/``blocked_ids`` (identificadores estáveis,
    para roteamento -- dois jogadores com o mesmo nome não podem
    receber o evento um do outro) no raio. ``kart_ids`` mapeia
    ``id(kart)`` -> identificador; sem ele, o nome é o id (solo).
    ``uid_counters`` é o par (projéteis, óleo) de contadores da
    corrida/sala (correção 9: começam em 1 por corrida, mesma
    seed => mesmos ids); sem ele (teste direto), o uid deriva
    de max+1 da lista recebida.
    """
    projectile_uids, oil_uids = uid_counters or (None, None)

    def next_uid(counter, existing):
        if counter is not None:
            return next(counter)
        return max((getattr(item, "uid", 0) or 0
                    for item in existing), default=0) + 1

    if not kart.item:
        return None
    item = kart.item
    kart.item = None
    data = {"item": item}
    if item == "turbo":
        kart.boost_factor = get_vehicle(
            getattr(kart, "vehicle", "carro")).turbo_factor
        kart.boost_time = _BOOST_TIME
        kart.boost_source = "turbo"
    elif item == "escudo":
        kart.shield_time = _SHIELD_TIME
    elif item == "oleo":
        pools.append(_OilPool(distance=max(0.0, kart.distance - 8.0),
                               lateral=kart.lateral, owner=owner,
                               uid=next_uid(oil_uids, pools)))
        del pools[:-_MAX_OIL_POOLS]  # teto de entidades (mais velhas saem)
    elif item == "casco":
        if projectiles is not None:
            launch_speed = max(_CASCO_LAUNCH_MIN,
                               kart.speed + _CASCO_LAUNCH_BONUS)
            cruise_speed = max(_CASCO_SPEED_MIN,
                               kart.speed + _CASCO_SPEED_BONUS)
            # Fechamento capado em lançamento próximo (correção 3
            # da 5A, ver _CASCO_LAUNCH_MIN): o alvo é o kart mais
            # próximo à frente na linha do casco.
            near = None
            for other in karts or []:
                if other is kart or other.finished:
                    continue
                gap = other.distance - kart.distance
                if (0.0 < gap <= 60.0
                        and abs(other.lateral - kart.lateral) <= 0.55
                        and (near is None or gap < near[0])):
                    near = (gap, other)
            if near is not None:
                gap, target = near
                bonus = 0.2 + 0.16 * gap
                launch_speed = min(launch_speed,
                                   target.speed + bonus)
                # Correção 5 da 5A + Juan 1b: fechamento de perto
                # mais gentil até 15 m (0,2+0,12*gap, piso 2,4) e
                # mais ameaçador além (+0,40/m até 20 m, +0,28/m depois): com a
                # autoridade lateral nova de 1,12/s e rampa, o
                # fechamento anterior acertava 42/1344 fugindo para
                # dentro da curva seguindo a frase; este zera a
                # grade sem sair da pista e sem desarmar o casco
                # (quem não desvia continua alcançado).
                # Quem freou de verdade (-28) perde velocidade e
                # autoridade lateral; com o fechamento antigo ele
                # era acertado mesmo fugindo na reação de 1,2 s
                # (alvo a 25 m/s, tap de freio, 12-18 m). O cap
                # dinâmico (45 m/s²) preserva este fechamento
                # durante a freada, e sem desviar ainda acerta.
                cruise_speed = min(
                    cruise_speed,
                    target.speed + 0.2 + 0.12 * min(gap, 15.0)
                    + 0.40 * min(max(gap - 15.0, 0.0), 5.0)
                    + 0.28 * max(0.0, gap - 20.0))
                # Nunca abaixo do alvo: casco lançado de perto
                # ainda alcança quem não desvia.
                cruise_speed = max(cruise_speed, target.speed + 2.4)
                launch_speed = min(launch_speed, cruise_speed)
            closing_cap = cruise_speed - (
                near[1].speed if near is not None else kart.speed)
            projectiles.append(_Projectile(
                distance=kart.distance + 2.0, lateral=kart.lateral,
                speed=launch_speed,
                owner=owner, warned={},
                cruise_speed=cruise_speed,
                closing_cap=max(2.4, closing_cap),
                uid=next_uid(projectile_uids, projectiles)))
            del projectiles[:-_MAX_PROJECTILES]
    elif item == "recuperacao":
        # Correção 2 da 5A: recuperação coletada sem estar rodando
        # era item morto bloqueando a caixa. Rodando/derrapando:
        # recuperação completa (zera rotação/derrapagem). Saudável:
        # vira mini-aderência imediata -- grip de 5 s + mini-impulso
        # 1,08x/1,2 s (não é um segundo turbo: turbo é 1,35x/3,0 s),
        # útil na entrada da curva e sem bloquear a próxima caixa.
        recovering = kart.spin_time > 0 or kart.slide > 0.25
        kart.spin_time = 0.0
        kart.slide = 0.0
        kart.grip_time = _RECUPERACAO_GRIP_TIME
        if 0.0 <= kart.speed < _RECUPERACAO_SPEED_FLOOR:
            kart.speed = _RECUPERACAO_SPEED_FLOOR
        if not recovering and (kart.boost_time <= 0
                               or kart.boost_factor < 1.08):
            kart.boost_factor = 1.08
            kart.boost_time = max(kart.boost_time, 1.2)
            kart.boost_source = "recuperacao"
        data["mode"] = "recuperacao" if recovering else "aderencia"
    elif item == "raio":
        affected, blocked = [], []
        affected_ids, blocked_ids = [], []
        for other in karts or []:
            if other is kart or other.finished \
                    or other.distance <= kart.distance \
                    or other.distance - kart.distance > _RAIO_RANGE:
                continue
            other_id = (kart_ids or {}).get(id(other), other.name)
            if other.shield_time > 0:
                blocked.append(other.name)
                blocked_ids.append(other_id)
            else:
                other.slow_time = max(other.slow_time, _RAIO_SLOW_TIME)
                affected.append(other.name)
                affected_ids.append(other_id)
        data["affected"] = affected
        data["blocked"] = blocked
        data["affected_ids"] = affected_ids
        data["blocked_ids"] = blocked_ids
    return ("item_used", data)


def _update_slipstream(karts, dt):
    """Vácuo: atualiza fator/tempo de cada kart; retorna eventos.

    Retorna lista de ``(kart, codigo, dados)``: ``slipstream_start``
    ao entrar no vácuo de alguém e ``slipstream_boost`` ao
    sustentar o vácuo até o impulso de saída. O fator de teto
    (``kart.slipstream_factor``) é lido por :func:`step_kart`.
    """
    events = []
    for kart in karts:
        target = None
        best_gap = None
        if not kart.finished and kart.speed >= _SLIP_MIN_SPEED \
                and kart.spin_time <= 0:
            for other in karts:
                if other is kart or other.finished:
                    continue
                gap = other.distance - kart.distance
                if (_SLIP_MIN_GAP <= gap <= _SLIP_MAX_GAP
                        and abs(other.lateral - kart.lateral)
                        <= _SLIP_MAX_LATERAL
                        and (best_gap is None or gap < best_gap)):
                    target, best_gap = other, gap
        if target is None:
            kart.slipstream_time = max(
                0.0, kart.slipstream_time - 3.0 * dt)
            kart.slipstream_factor = 1.0
            if kart.slipstream_time <= 0.0:
                kart._slip_burst_done = False
                kart._slip_announced = False
            continue
        was = kart.slipstream_time
        kart.slipstream_time += dt
        kart.slipstream_factor = 1.0 + _SLIP_MAX_BONUS * get_vehicle(
            getattr(kart, "vehicle", "carro")).slipstream_factor * min(
            1.0, kart.slipstream_time / 1.2)
        if was < 0.4 <= kart.slipstream_time \
                and not getattr(kart, "_slip_announced", False):
            kart._slip_announced = True
            events.append((kart, "slipstream_start",
                           {"name": target.name, "gap": best_gap}))
        kart._slip_cooldown = max(
            0.0, getattr(kart, "_slip_cooldown", 0.0) - dt)
        if (kart.slipstream_time >= _SLIP_BURST_TIME
                and kart._slip_cooldown <= 0.0
                and not getattr(kart, "_slip_burst_done", False)):
            kart._slip_burst_done = True
            kart._slip_cooldown = _SLIP_BURST_COOLDOWN
            factor, duration = _SLIP_BURST
            factor = 1.0 + (factor - 1.0) * get_vehicle(
                getattr(kart, "vehicle", "carro")).slipstream_factor
            if kart.boost_time <= 0 or factor > kart.boost_factor:
                kart.boost_factor = factor
                kart.boost_time = max(kart.boost_time, duration)
                kart.boost_source = "vacuo"
            events.append((kart, "slipstream_boost",
                           {"name": target.name, "factor": factor}))
    return events


def _casco_time_to_hit(gap, proj_speed, cruise_speed, target_speed):
    """Tempo até o casco alcançar o alvo, INTEGRANDO a rampa.

    Antes era ``gap / fechamento_instantâneo``, que subestimava o
    tempo no lançamento (projétil ainda acelerando) e
    superestimava perto do cruzeiro. Alvo a velocidade constante;
    ``inf`` se o cruzeiro nunca alcança o alvo.
    """
    gap = max(0.0, float(gap))
    closing = float(proj_speed) - float(target_speed)
    cruise_closing = float(cruise_speed) - float(target_speed)
    if proj_speed < cruise_speed and _CASCO_ACCEL > 0:
        ramp_time = (cruise_speed - proj_speed) / _CASCO_ACCEL
        ramp_closed = closing * ramp_time \
            + 0.5 * _CASCO_ACCEL * ramp_time * ramp_time
        if gap <= ramp_closed:
            # closing*t + 0,5*a*t² = gap (raiz positiva)
            disc = closing * closing + 2.0 * _CASCO_ACCEL * gap
            return (-closing + disc ** 0.5) / _CASCO_ACCEL
        if cruise_closing <= 0:
            return float("inf")
        return ramp_time + (gap - ramp_closed) / cruise_closing
    if closing <= 0:
        return float("inf")
    return gap / closing


def _casco_escape(target_lateral, proj_lateral, homing_left,
                  time_to_hit, target_speed, curve=0.0,
                  vehicle="carro", gap=18.0):
    """Lado de fuga do casco: (``escape_side``, ``escape_safe``).

    Correção 5 da 5A (fuga na borda): a regra antiga era só "lado
    oposto ao casco" -- alvo a ±0,95 com casco 0,5 para o centro
    ouvia fugir PARA a borda, acertava a ±1,01 fora da pista, e a
    ±0,85/0,70 saía da pista seguindo a frase. Agora cada lado é
    pontuado pela separação alcançável no cruzamento (deslocamento
    lateral possível após reação de 1,2 s, limitado à pista,
    menos o homing que ainda resta ao casco) e pela pista que
    sobra naquele lado: perto da borda, a fuga certa é cruzar
    para o centro, mesmo passando pela linha do casco. Se nenhum
    lado separa o bastante (lançamento colado, alvo lento demais
    para mudar de linha), devolve ("centro", False): a frase é
    honesta -- segurar a linha e acelerar (frear não ajuda, o
    cap dinâmico acompanha) ou usar escudo -- em vez de mandar
    para a borda sem saída.
    """
    tth = time_to_hit if time_to_hit == time_to_hit else 0.0
    tth = max(0.0, min(8.0, tth))
    flee_time = max(0.0, tth - 1.2)
    # Autoridade real pós-correção do Juan: 1,12/s x steer_gain do
    # veículo, descontando a integral da rampa do volante (resposta
    # inicial 6,0/s até 0,5, fundo 2,7/s até cheio em ~0,267 s).
    # Presumir os antigos 1,6/s instantâneos prometia separação
    # que a física não entrega.
    spec = get_vehicle(vehicle)
    lat_rate = (_STEER_LATERAL_RATE * spec.steer_gain
                * min(1.3, max(0.0, target_speed) / spec.max_speed))
    if flee_time <= 0.5 / _STEER_RAMP_RATE:
        steer_seconds = 0.5 * _STEER_RAMP_RATE * flee_time ** 2
    elif flee_time <= 0.5 / _STEER_RAMP_RATE + 0.5 / (_STEER_RAMP_RATE * 0.45):
        u = flee_time - 0.5 / _STEER_RAMP_RATE
        steer_seconds = (0.125 / _STEER_RAMP_RATE + 0.5 * u
                         + 0.5 * _STEER_RAMP_RATE * 0.45 * u ** 2)
    else:
        steer_seconds = flee_time - 0.10694444444444445
    displacement = min(1.9, lat_rate * steer_seconds)
    # O homing só persegue depois que o alvo se move (antes ele
    # só alinha na linha atual): alcance durante a fuga, à taxa
    # real (metade a menos de 12 m), limitado ao orçamento.
    homing_rate = _CASCO_HOMING * (0.5 if gap < 12.0 else 1.0)
    homing_reach = min(max(0.0, homing_left),
                       homing_rate * flee_time)
    # Correção 6 da 5A (fuga em curva): a fuga ignorava a curva --
    # em curva 0,8, alvo no centro fugindo para FORA (a favor da
    # centrífuga) chegava a |lateral| 1,01-1,04, fora da pista,
    # seguindo a frase; e a frase brigava com o bip, que manda
    # virar para DENTRO. Agora o deslocamento de cada lado é
    # corrigido pela centrífuga (dentro rende menos, fora rende
    # mais mas sai) e, quando a separação de dentro basta
    # (>= 0,35, bem acima do raio de acerto 0,18 + homing), a
    # fuga prefere o lado de dentro -- coerente com o bip e sem
    # sair da pista. Só foge para fora se dentro não separa.
    try:
        curve = float(curve)
    except (TypeError, ValueError, OverflowError):
        curve = 0.0
    if curve != curve or abs(curve) == float("inf"):
        curve = 0.0
    curve = max(-1.0, min(1.0, curve))
    options = {}
    for side_sign, side_name in ((-1, "esquerda"), (1, "direita")):
        side_disp = displacement
        if curve and side_sign * curve > 0:
            # Para dentro: a centrífuga segura o deslocamento.
            side_disp *= 1.0 - 0.25 * abs(curve)
        dest = max(-0.92, min(0.92,
                              target_lateral
                              + side_sign * side_disp))
        # Casco persegue o destino com o homing que resta.
        casco_final = proj_lateral + max(
            -homing_reach,
            min(homing_reach, dest - proj_lateral))
        separation = abs(dest - casco_final)
        room = 0.92 - side_sign * target_lateral
        score = separation + 0.02 * room
        if side_sign * target_lateral > 0.60:
            score -= 0.5  # fugir para a borda próxima: sem saída
        if curve and side_sign * curve < 0:
            # Para fora em curva forte: a centrífuga empurra
            # junto e o volante cheio sai da pista.
            score -= 0.45 * abs(curve)
        options[side_name] = (score, side_name, separation,
                              abs(dest - proj_lateral))
    best = max(options.values(), key=lambda option: option[0])
    if abs(curve) >= 0.45:
        inside = options["direita" if curve > 0 else "esquerda"]
        outside = options["esquerda" if curve > 0 else "direita"]
        # O modelo de separação superestima o homing (ele não
        # teleporta o orçamento: persegue a 0,30/s um alvo que
        # muda de linha mais rápido e só enquanto está a <=0,55
        # dele). Medido na física real (curva 0,65/0,8, centro,
        # casco 0,3 para dentro): fugir para dentro com volante
        # cheio desvia e fica em |lat| <= 0,80; fugir para fora
        # desvia mas sai a 1,02-1,06. Com separação bruta de
        # dentro >= 0,45, dentro basta -- e é o lado do bip.
        if inside[3] >= 0.45 and (
                inside[2] >= 0.35
                or outside[2] - inside[2] < 0.75):
            best = (inside[0], inside[1],
                    max(inside[2], 0.30))
        elif inside[2] >= 0.35 and outside[2] - inside[2] < 0.45:
            best = inside
    if best[2] <= 0.22:
        return "centro", False
    return best[1], True


def _step_projectiles(projectiles, karts, owners, dt, track=None):
    """Avança os cascos; retorna ``(kart_dono_ou_alvo, codigo, dados)``.

    ``owners`` mapeia dono (nome/id) -> kart, para endereçar o
    retorno a quem lançou. Códigos: ``casco_incoming`` (alvo: casco
    vindo atrás, mude de lado -- emitido por alvo nos marcos de
    55/35/18 m, só se o alvo está de fato na linha do projétil),
    ``casco_hit`` (dono acertou), ``casco_blocked`` (dono: escudo
    do alvo bloqueou), ``casco_no_effect`` (dono: alvo já rodando,
    casco consumido sem efeito), ``casco_miss`` (dono: alvo
    desviou ou alcance acabou), ``casco_dodged`` (alvo: casco
    passou fora da linha) e, para o alvo atingido,
    ``spin``/``shield_block`` com ``cause="casco"``.
    """
    events = []
    alive = []
    for proj in projectiles:
        if not isinstance(proj.warned, dict):
            proj.warned = {}  # projétil antigo (booleano) -> por alvo
        cruise = proj.cruise_speed or max(_CASCO_SPEED_MIN, proj.speed)
        # Cap dinâmico de fechamento (correção 4 da 5A): em voo,
        # o fechamento em relação ao alvo NA LINHA é no máximo o
        # fechamento de cruzeiro do lançamento (closing_cap). Se
        # o alvo freia, o casco desacelera junto em vez de o
        # fechamento explodir com o cap congelado na velocidade
        # de lançamento do alvo (antes: alvo freando a 20 m,
        # acerto a 1,15 s). Correção 5 da 5A: a desaceleração do
        # cap era só 14 m/s², metade do freio real do jogo
        # (28 m/s²) -- freada de verdade (-28, tap de 0,73 s ou
        # sustentada) acertava a 0,75-1,12 s a 12-20 m, antes da
        # reação de 1,2 s. Agora o cap desacelera a 45 m/s²
        # (acima do freio máximo), então o fechamento nunca
        # passa do closing_cap nem com freada máxima: frear não
        # encurta a janela de desvio, e sem desviar ainda acerta
        # (o fechamento capado continua positivo).
        cap_target, cap_gap = None, None
        for other in karts:
            if owners.get(proj.owner) is other or other.finished:
                continue
            gap_now = other.distance - proj.distance
            if (0.0 < gap_now <= 60.0
                    and abs(other.lateral - proj.lateral) <= 0.55
                    and (cap_gap is None or gap_now < cap_gap)):
                cap_target, cap_gap = other, gap_now
        closing_cap = max(
            2.4, getattr(proj, "closing_cap", 0.0) or 14.0)
        # Correção 6 da 5A (alvo acelerando): o cruzeiro era fixo
        # do lançamento -- alvo que acelerava (saída de curva,
        # retomada) fugia do fechamento e o casco virava passeio
        # de 8-11 s atrás dele, com frase urgente mentindo o
        # perigo. Decisão consciente: o cruzeiro efetivo acompanha
        # a velocidade ATUAL do alvo na linha + o MESMO
        # closing_cap do lançamento (teto absoluto de 68 m/s):
        # ameaça quem acelera sem encurtar a janela de quem está
        # perto/freando/na borda (o fechamento capado não muda, o
        # cap de desaceleração de 45 m/s² continua mandando na
        # freada, e a rampa de 7 m/s² continua sendo a aceleração
        # do projétil -- alvo acelerando forte ainda ganha tempo).
        # Point-blank (gap <= 6 m) segue declarado: reação de
        # 1,2 s não desvia de lançamento colado.
        effective_cruise = cruise
        if cap_target is not None:
            effective_cruise = max(
                cruise,
                min(68.0, cap_target.speed + closing_cap))
        if proj.speed < effective_cruise:
            proj.speed = min(effective_cruise,
                             proj.speed + _CASCO_ACCEL * dt)
        if cap_target is not None:
            cap_speed = cap_target.speed + closing_cap
            if proj.speed > cap_speed:
                proj.speed = max(cap_speed,
                                 proj.speed - _CASCO_CAP_DECEL * dt)
        previous = proj.distance
        proj.distance += proj.speed * dt
        proj.travelled += proj.speed * dt
        # Homing limitado rumo ao kart mais próximo à frente.
        target, best = None, None
        for other in karts:
            if owners.get(proj.owner) is other or other.finished:
                continue
            gap = other.distance - proj.distance
            # Alvo do homing/aviso é quem está na LINHA do casco:
            # perseguir quem já está fora dela gastava o orçamento
            # de homing e o segundo alvo nunca era avisado.
            if (-6.0 < gap <= 80.0
                    and abs(other.lateral - proj.lateral) <= 0.55
                    and (best is None or gap < best)):
                target, best = other, gap
        if target is not None:
            # Alvo ENGAJADO: selecionado para o homing, na linha
            # (<=0,55), mesmo antes do primeiro marco de aviso
            # (55 m). Quem desvia cedo -- antes de qualquer
            # casco_incoming -- continuava sem confirmação: o
            # cruzamento fora da linha não gerava casco_dodged/
            # casco_miss (só alvo AVISADO contava) e o alcance
            # de 430 m não expirava na janela, então o dono
            # nunca ouvia o desfecho do erro. Registrar o
            # engajamento aqui (só quem esteve na linha de
            # verdade) fecha o retorno sem spam para kart que
            # nunca esteve na linha do casco.
            engaged = getattr(proj, "engaged", None)
            if engaged is None:
                engaged = proj.engaged = set()
            engaged.add(id(target))
            delta = target.lateral - proj.lateral
            budget = max(0.0, _CASCO_HOMING_BUDGET - proj.homing_used)
            rate = _CASCO_HOMING * (0.5 if best < 12.0 else 1.0)
            step = max(-min(rate * dt, budget),
                       min(min(rate * dt, budget), delta))
            proj.lateral += step
            proj.homing_used += abs(step)
            gap = target.distance - proj.distance
            # Aviso por alvo, em marcos, só na linha de verdade.
            # Correção 4 da 5A: limiar alinhado ao alcance do
            # homing (0,55, não 0,40) -- dono deslocado 0,50/0,55
            # a 20 m avisava só a 0,82/1,20 s, quando o homing já
            # tinha trazido o casco para a linha. Se o alvo
            # desviar para fora de 0,55, os marcos seguintes
            # calam; um segundo alvo recebe o aviso dele.
            if 0.0 < gap <= 55.0 and abs(target.lateral
                                         - proj.lateral) <= 0.55:
                marks = proj.warned.setdefault(id(target), set())
                # Marco MAIS URGENTE aplicável, um só por passo:
                # lançamento já dentro de 55 m gera UMA frase (o
                # marco aplicável), não a rajada 55/35 a 0,00/0,02 s
                # + 18 a 0,45 s. Quem entra na zona de 55 m de fora
                # ainda escala 55 -> 35 -> 18 conforme aproxima;
                # quem já nasce dentro de 35 m ouve um aviso só e
                # os marcos menores ficam suprimidos p/ esse alvo.
                pending = [m for m in (55.0, 35.0, 18.0)
                           if gap <= m and m not in marks]
                if pending:
                    mark = min(pending)
                    first = not marks
                    marks.update(m for m in (55.0, 35.0, 18.0)
                                 if m >= mark)
                    sound_only = False
                    if first and (mark <= 35.0
                                  or proj.travelled <= 30.0):
                        # Lançamento já dentro de 55 m (viajou
                        # pouco): UMA frase só, sem escalar
                        # 55 -> 35 em rajada -- mas o marco de
                        # 18 m REPETE O SOM (correção 3 da 5A:
                        # antes o cue único nascia dentro de
                        # 55 m e o alvo ficava sem o alarme de
                        # proximidade). Repetição é só som, sem
                        # frase nova.
                        marks.update((35.0,))
                    elif mark == 18.0 and not first:
                        sound_only = True
                    rel = proj.lateral - target.lateral
                    closing = max(1.0, proj.speed - target.speed)
                    tth = _casco_time_to_hit(
                        gap, proj.speed,
                        max(cruise, min(68.0, target.speed
                                        + closing_cap)),
                        target.speed)
                    # Direção de FUGA (correção 4 da 5A; correção
                    # 5: com pista disponível -- perto da borda a
                    # fuga cruza para o centro, nunca manda para
                    # a borda sem saída; sem lado seguro, "centro"
                    # com escape_safe=False e frase honesta).
                    target_curve = (
                        _smoothed_curve(track, target.distance)
                        if track is not None else 0.0)
                    escape_side, escape_safe = _casco_escape(
                        target.lateral, proj.lateral,
                        max(0.0, _CASCO_HOMING_BUDGET
                            - proj.homing_used),
                        tth, target.speed, curve=target_curve,
                        vehicle=getattr(target, "vehicle", "carro"),
                        gap=gap)
                    events.append((target, "casco_incoming", {
                        "distance": gap, "lateral": proj.lateral,
                        "mark": mark,
                        "closing_speed": closing,
                        "time_to_hit": tth,
                        "side": ("centro" if abs(rel) < 0.2 else
                                 "esquerda" if rel < 0
                                 else "direita"),
                        "escape_side": escape_side,
                        "escape_safe": escape_safe,
                        "curve": target_curve,
                        "projectile_id": proj.uid,
                        "sound_only": sound_only}))
        hit = None
        for other in karts:
            if owners.get(proj.owner) is other or other.finished:
                continue
            crossed = previous < other.distance <= proj.distance \
                or abs(other.distance - proj.distance) < 1.2
            if crossed and abs(other.lateral - proj.lateral) \
                    <= _CASCO_HIT_LATERAL:
                hit = other
                break
        owner_kart = owners.get(proj.owner)
        # Confirmação de desvio (correção 3 da 5A): o casco cruzou
        # a distância de um alvo AVISADO fora da linha -- o alvo
        # ouve a passagem (casco_dodged, som curto no lado do
        # cruzamento) e o dono sabe do erro na hora, sem esperar
        # o alcance esgotar (casco_miss com reason). Vale também
        # para alvo ENGAJADO que desviou antes do marco de aviso
        # (ver registro no homing acima): engajado OU avisado.
        # Uma vez por alvo; o projétil segue para o próximo.
        passed = getattr(proj, "passed", None)
        if passed is None:
            passed = proj.passed = set()
        engaged = getattr(proj, "engaged", None) or set()
        for other in karts:
            if owners.get(proj.owner) is other or other.finished:
                continue
            if id(other) in passed or (
                    id(other) not in proj.warned
                    and id(other) not in engaged):
                continue
            if previous < other.distance <= proj.distance and \
                    abs(other.lateral - proj.lateral) \
                    > _CASCO_HIT_LATERAL:
                passed.add(id(other))
                rel = proj.lateral - other.lateral
                events.append((other, "casco_dodged", {
                    "name": other.name,
                    "lateral": proj.lateral,
                    "side": ("esquerda" if rel < 0 else "direita")}))
                if owner_kart is not None:
                    proj.miss_reported = True
                    events.append((owner_kart, "casco_miss", {
                        "name": other.name, "reason": "desviou"}))
        if hit is not None:
            if hit.shield_time > 0:
                events.append((hit, "shield_block",
                               {"name": hit.name, "cause": "casco"}))
                if owner_kart is not None:
                    events.append((owner_kart, "casco_blocked",
                                   {"name": hit.name}))
            elif hit.spin_time <= 0:
                hit.spin_time = _CASCO_SPIN_TIME * get_vehicle(
                    getattr(hit, "vehicle", "carro")).spin_factor
                hit.speed *= _SPIN_SPEED_FACTOR
                events.append((hit, "spin",
                               {"name": hit.name, "cause": "casco"}))
                if owner_kart is not None:
                    events.append((owner_kart, "casco_hit",
                                   {"name": hit.name}))
            elif owner_kart is not None:
                # Alvo já rodando: casco consumido, mas o dono
                # recebe o desfecho (antes sumia em silêncio).
                events.append((owner_kart, "casco_no_effect",
                               {"name": hit.name,
                                "reason": "alvo_rodando"}))
            continue
        if proj.travelled > _CASCO_RANGE:
            if owner_kart is not None and not getattr(
                    proj, "miss_reported", False):
                events.append((owner_kart, "casco_miss", {}))
            continue
        alive.append(proj)
    projectiles[:] = alive
    return events


def _check_oil(kart, previous_distance, pools, owner):
    """Verifica se o kart passou por uma poça de óleo; retorna eventos."""
    events = []
    for pool in list(pools):
        if pool.age > _OIL_TTL:
            pools.remove(pool)  # óleo velho seca e some da pista
            continue
        # Vale nos dois sentidos: passar de ré sobre o óleo também gira.
        crossed = (previous_distance < pool.distance <= kart.distance
                   or kart.distance < pool.distance <= previous_distance)
        if not crossed or pool.owner == owner:
            continue
        if abs(kart.lateral - pool.lateral) > _OIL_LATERAL_TOLERANCE:
            continue
        pools.remove(pool)
        if kart.shield_time > 0:
            events.append(("shield_block",
                           {"name": kart.name, "cause": "oleo"}))
        elif kart.spin_time <= 0:
            kart.spin_time = _SPIN_TIME * get_vehicle(
                getattr(kart, "vehicle", "carro")).spin_factor
            kart.speed *= _SPIN_SPEED_FACTOR
            events.append(("spin", {"name": kart.name, "cause": "oleo"}))
    return events


def _age_pools(pools, dt):
    """Envelhece as poças de óleo e remove as expiradas."""
    for pool in pools:
        pool.age += dt
    return [pool for pool in pools if pool.age <= _OIL_TTL]


def _collision_thresholds(a, b):
    """(distância, lateral) de contato entre dois veículos.

    Caixa por ficha (Etapa 5D): carro x carro reproduz os valores
    da 5C (3,2 m x 0,24); a moto, estreita e curta, passa onde o
    carro não passa -- contato só com os centros mais perto.
    """
    spec_a = get_vehicle(getattr(a, "vehicle", "carro"))
    spec_b = get_vehicle(getattr(b, "vehicle", "carro"))
    return (spec_a.half_length + spec_b.half_length,
            spec_a.half_width + spec_b.half_width)


def _collide(a, b):
    """Colisão entre dois veículos; retorna eventos (um por protegido).

    A penalidade é da ficha de cada um (Etapa 5D): carro x carro é
    a simétrica de sempre (0,85; escudo 0,95 com ``shield_block``);
    a moto frágil perde mais velocidade e é empurrada mais longe.
    Os veículos são empurrados para lados opostos para se separarem.
    """
    events = []
    for kart, other in ((a, b), (b, a)):
        spec = get_vehicle(getattr(kart, "vehicle", "carro"))
        if kart.shield_time > 0:
            kart.speed *= spec.shield_collision_keep
            events.append(("shield_block",
                           {"name": kart.name, "cause": "collision",
                            "other": other.name}))
        else:
            kart.speed *= spec.collision_keep
    for kart in (a, b):  # bater perde a carga do drift
        kart.drift_charge = 0.0
        kart.drift_tier = 0
        kart.drifting = False
    # Empurrão de separação menor que o antigo 0,3 (2,1 m de
    # teleporte lateral por kart): 0,18 separa os centros em
    # +0,36 de lateral (2,5 m), fora da caixa de colisão.
    # Clamp de borda (correção da 5C, ressalva do juiz de
    # acessibilidade): batida encostada na borda NÃO joga ninguém
    # para fora -- quem já está em |lateral| >= 1 não é empurrado
    # mais para fora, e quem está dentro para no máximo na borda
    # (1,0); o que faltar de separação o outro kart compensa
    # andando para dentro. Sem isso, a=0,95/b=0,85 terminava com
    # a=1,13: a batida punia com offroad quem estava na pista.
    push_a = get_vehicle(getattr(a, "vehicle", "carro")).collision_push
    push_b = get_vehicle(getattr(b, "vehicle", "carro")).collision_push
    sign = 1.0 if a.lateral >= b.lateral else -1.0
    push = sign * push_a

    def _capped(kart, delta):
        # Teto de magnitude: nunca além da borda, nem além de onde
        # já está se já estiver fora (empurrão nunca piora o fora).
        cap = max(1.0, abs(kart.lateral))
        return max(-cap, min(cap, kart.lateral + delta))

    a_target = _capped(a, push)
    b_target = _capped(b, -sign * push_b)
    # Separação que o clamp comeu: compensa no outro kart, na
    # direção do empurrão dele (para dentro, no caso da borda).
    # Tolerância de epsilon (correção da 5C, juiz de código): o
    # deslocamento cheio pode computar 0,179999... < 0,18 (ex.:
    # -1 + 0,18), e sem a tolerância isso disparava o ramo de
    # compensação do kart errado -- em (-1, -1) a separação
    # final ficava 0,18, dentro da caixa de colisão (0,24).
    # 1e-9 fica muito abaixo de qualquer shortfall real do clamp.
    shortfall = (push_a + push_b) - abs(a_target - b_target
                                        - (a.lateral - b.lateral))
    if shortfall > 0.0:
        if abs(a_target - a.lateral) < push_a - 1e-9:
            b_target = _capped(b, -sign * (push_b + shortfall))
        elif abs(b_target - b.lateral) < push_b - 1e-9:
            a_target = _capped(a, sign * (push_a + shortfall))
    a.lateral = max(-_LATERAL_LIMIT, min(_LATERAL_LIMIT, a_target))
    b.lateral = max(-_LATERAL_LIMIT, min(_LATERAL_LIMIT, b_target))
    return events


def _curve_warnings(kart, track, warned):
    """Avisa a aproximação de curvas FORTES por proximidade.

    Para cada segmento com ``|curve| >= 0,55`` emite ``curve_warning``
    ao cruzar os marcos de 130 e 55 m antes do início da curva.
    Reta e curva leve não geram evento: silêncio é informação (rodada
    3: ~470 bipes/corrida saturavam o canal). O evento traz
    ``safe_speed`` (velocidade segura da curva) para o cliente tocar
    o tom de freio quando o kart está acima dela.
    ``warned`` é o conjunto (por kart) de triplas (volta, índice do
    segmento, marco) já avisadas, atualizado no local. Campos extras do
    evento: ``distance`` (metros até a curva), ``curve`` (com sinal) e
    ``milestone`` (o marco cruzado).
    """
    events = []
    lap_length = track.lap_length
    current_lap = int(kart.distance // lap_length)
    farthest = _CURVE_WARNING_MILESTONES[0]
    # Examina os segmentos da volta atual e da seguinte (perto da linha).
    for lap_index in (current_lap, current_lap + 1):
        accumulated = 0.0
        for index, segment in enumerate(track.segments):
            start = lap_index * lap_length + accumulated
            accumulated += segment.length
            if abs(segment.curve) < _CURVE_WARNING_STRENGTH:
                continue
            distance = start - kart.distance
            if not 0.0 < distance <= farthest:
                continue
            # Marco atual: o menor marco que ainda está à frente ou foi
            # cruzado. Marca os marcos maiores como avisados para um passo
            # grande não disparar três bips de uma vez.
            for milestone in reversed(_CURVE_WARNING_MILESTONES):
                if distance <= milestone:
                    key = (lap_index, index, milestone)
                    if key not in warned:
                        warned.add(key)
                        for bigger in _CURVE_WARNING_MILESTONES:
                            if bigger > milestone:
                                warned.add((lap_index, index, bigger))
                        events.append(("curve_warning", {
                            "direction": ("direita" if segment.curve > 0
                                          else "esquerda"),
                            "strength": abs(segment.curve),
                            "curve": segment.curve,
                            "distance": distance,
                            "milestone": milestone,
                            "safe_speed": curve_safe_speed(
                                segment.curve, vehicle=getattr(
                                    kart, "vehicle", "carro")),
                            "relevance": "forte",
                        }))
                    break
    return events


# ---------------------------------------------------------------------------
# Cues de acessibilidade: estado limpo para o cliente sonoro
# ---------------------------------------------------------------------------
# Contrato com game.py/audio.py. A simulação NÃO toca som nem fala;
# ela expõe estado e eventos, e o cliente decide o timbre:
#
# - ``cue_state(track, distance, speed, lateral)`` (e ``Race.cue_state()``
#   para o jogador): próxima curva relevante à frente, velocidade
#   segura dela, margem de freio e a ORIENTAÇÃO DE DIREÇÃO em malha
#   fechada (``guidance_side``/``guidance_urgency``/
#   ``guidance_magnitude``/``guidance_proximity``/``beep_interval``).
#   Semântica do bip (teste real: seguir o bip antigo tirava da
#   pista): bip rápido de um lado = vire para esse lado AGORA; bip
#   espaçado = curva chegando daquele lado, prepare-se/freie;
#   silêncio = solte o volante, está na linha; bip trocou de lado =
#   corrija para o outro lado. O lado é calculado da posição lateral
#   atual, da deriva centrífuga prevista e da curva à frente -- não é
#   só "o lado da curva" repetido a curva inteira, que com volante
#   digital (cheio ou nada) jogava o kart para fora pelo lado de
#   dentro. Curvas médias (>= 0,30) também orientam: antes só a forte
#   bipava e 650-830 m por volta de curva média eram silêncio com o
#   kart derivando para fora a ~0,5 lateral/s.
# - Evento ``brake_warning``: emitido UMA vez por aproximação de curva
#   forte quando o kart entra na zona de frenagem acima da velocidade
#   segura + folga. É o gatilho do TOM DE FREIO distinto (o melhor
#   pedido de acessibilidade da rodada): campos direction, strength,
#   distance, safe_speed, speed, excess. Quem já freou não recebe.
# - Evento ``curve_warning``: só curvas fortes (|curve| >= 0,55), nos
#   marcos de 130/55 m, com safe_speed -- fala só nessas.
# - Evento ``oil_ahead``: poça de óleo à frente no caminho do jogador,
#   uma vez por poça, com side (esquerda/centro/direita em relação ao
#   jogador), distance e lateral -- antecedência para desviar.
# - Evento ``item_box_ahead``: próxima caixa a <= 110 m, uma vez por
#   caixa, com side/distance/lateral -- o ping anuncia onde buscar.
# - Evento ``position``: no máximo a cada 5 s (a fala de posição não
#   pode metralhar; mudanças dentro da janela são resumidas na próxima
#   emissão, sempre com a posição mais nova).

_BRAKE_WARNING_DECEL = 17.0  # desaceleração de referência p/ margem de freio
# (freio real: 28 m/s²; a referência menor + a folga abaixo fazem o
# tom começar ~57 m / ~1,4 s antes da curva 0,9 a velocidade
# máxima. Com 13,0 + 22 m o tom soava ~76 m antes, conservador
# demais: frear 0,5 s depois do tom ganhava 0,7-1,7 s e voar só
# nas fortes (>= 0,75) freando nas médias batia o tom puro por
# 0,5-0,7 s -- o tom ensinava frear cedo demais. Com 17,0 + 16 m
# o tom aproxima do ponto ótimo sem punir a reação normal: quem
# reage em 0,35 s e freia a 28 m/s² chega à segura com ~17 m de
# sobra na 0,9, e até a reação de 0,6 s do novato ainda cabe;
# frear 0,5 s depois do tom e voar nas fortes deixam de ganhar.)
_BRAKE_WARNING_SLACK = 16.0  # metros de folga antes do ponto de freio
_BRAKE_WARNING_EXCESS = 4.0  # acima da segura: margem ensinada (+2) não apita
_POSITION_EVENT_INTERVAL = 5.0  # throttle do evento de posição (s)


_CUE_CURVE_STRENGTH = 0.45  # curva média já entra no cue_state/tom de
# freio (o cego precisa da velocidade segura dela); fala, só forte.
_GUIDANCE_CURVE_STRENGTH = 0.30  # a partir daqui a curva orienta por bip
_GUIDANCE_ANNOUNCE_TIME = 4.8  # s até a curva: bip espaçado de anúncio
_GUIDANCE_ANNOUNCE_MAGNITUDE = 0.74  # piso da magnitude do anúncio,
# alinhado aos tiers do throttle do áudio (_CURVE_THROTTLE_LEVELS):
# o tier de magnitude >= 0,72 é o único em que os intervalos do
# throttle nas proximidades do anúncio (0,50 s em prox=0,8; 0,78 s
# em prox=0,6) ficam ABAIXO dos intervalos pedidos (0,80/1,10/1,50 s),
# então o ritmo ouvido é o ritmo pedido. Com o piso antigo
# (max(0,50, |curva|)) o anúncio caía nos tiers de 1,00/1,55 s e
# soava a cada 1,60/3,00 s -- ~1 bip por aproximação, indistinguível
# de bip isolado, e ainda suprimível pela janela do tom de freio
# (magnitude < 0,55 cede 0,20 s). 0,74 e não 0,72: margem sobre a
# borda do tier na decodificação pan->magnitude do áudio. O anúncio
# continua distinguível da correção: ritmo espaçado (>= 0,80 s contra
# <= 0,55 s) e volume menor (proximidade 0,6/0,8 contra 1,0).
_GUIDANCE_BLEND_TIME = 2.0  # s até a curva: a linha-alvo já antecipa
_GUIDANCE_HORIZON = 0.9  # s de previsão da deriva lateral sem volante
_GUIDANCE_BAND = 0.50  # faixa lateral segura prevista: dentro dela,
# silêncio (solte o volante). O equilíbrio numa curva pede 0,32-0,44
# de volante contínuo, mas a tecla é digital (cheio ou nada): ordem
# contínua de virar só pode ser cumprida segurando a tecla, e segurar
# joga para fora pelo lado de dentro. Com a faixa, o bip vira pulsos
# de correção -- vire enquanto bipar, solte no silêncio, corrija se
# o lado trocar -- e seguir o bip oscila dentro da pista.


def _next_strong_curve(track, distance, min_strength=_CURVE_WARNING_STRENGTH):
    """Próxima curva >= min_strength: (distância, curva, índice, volta).

    Distância 0 se já está dentro dela. Procura na volta atual e na
    seguinte; retorna None se a pista não tem curva forte.
    """
    lap_length = track.lap_length
    current_lap = int(distance // lap_length)
    best = None
    current = None
    for lap_index in (current_lap, current_lap + 1):
        accumulated = 0.0
        for index, segment in enumerate(track.segments):
            start = lap_index * lap_length + accumulated
            accumulated += segment.length
            if abs(segment.curve) < min_strength:
                continue
            if start + segment.length <= distance:
                continue  # já passou desta curva
            ahead = max(0.0, start - distance)
            if ahead == 0.0 and current is None:
                current = (ahead, segment.curve, index, lap_index)
            elif ahead > 0.0 and (best is None or ahead < best[0]):
                best = (ahead, segment.curve, index, lap_index)
    # Dentro de curva média com curva mais forte logo à frente, o cue
    # que importa é o da forte (ponto de freio), não o da atual.
    if current is not None and best is not None and best[0] <= 130.0 \
            and abs(best[1]) > abs(current[1]):
        return best
    return current if current is not None else best


def _next_curve_ahead(track, distance, min_strength):
    """Próximo segmento à frente com |curve| >= min_strength.

    Retorna ``(distância_até_o_início, curva)`` ou ``None``. Só olha
    segmentos que ainda não começaram: quem já está numa curva é
    orientado pela curva atual (``_smoothed_curve``), nunca pelo lado
    da próxima -- em curva em S o bip antigo podia apontar para o
    lado oposto ao da curva em que o kart ainda estava.
    """
    lap_length = track.lap_length
    current_lap = int(distance // lap_length)
    best = None
    for lap_index in (current_lap, current_lap + 1):
        accumulated = 0.0
        for segment in track.segments:
            start = lap_index * lap_length + accumulated
            accumulated += segment.length
            if abs(segment.curve) < min_strength:
                continue
            ahead = start - distance
            if ahead > 0.0 and (best is None or ahead < best[0]):
                best = (ahead, segment.curve)
    return best


def _guidance(track, distance, speed, lateral, difficulty="normal",
              vehicle="carro"):
    """Orientação de direção em malha fechada (ver contrato acima).

    Retorna dict com ``side`` (-1/0/1: vire para esse lado agora),
    ``urgency``/``magnitude``/``proximity`` 0..1 para o cliente
    codificar pan/volume na fórmula que o áudio já decodifica
    (``pan = lado*(0,25+0,70*magnitude)``,
    ``volume = (0,45+0,55*magnitude)*proximity`` -- magnitude agora
    é urgência da correção, não força da curva; integração com o
    throttle do áudio continua monotônica), ``interval`` do bip na
    grade que o throttle preserva (0,34/0,40/0,55/0,80/1,10/1,50 s)
    ou ``None`` (silêncio: solte o volante), ``announcing`` (bip
    espaçado de curva chegando, ainda não é ordem de virar),
    ``steer_needed`` contínuo estimado, ``target_lateral`` e
    ``current_curve``/``upcoming_curve``/``time_to_curve``.
    """
    speed = max(0.0, float(speed))
    spec = get_vehicle(vehicle)
    sr = min(1.3, speed / spec.max_speed)
    current = _smoothed_curve(track, distance)
    upcoming = _next_curve_ahead(track, distance,
                                 _GUIDANCE_CURVE_STRENGTH)
    time_to_curve = None
    upcoming_curve = 0.0
    # Curva efetiva para a linha-alvo: a atual, antecipando a próxima
    # nos últimos _GUIDANCE_BLEND_TIME segundos (em S, a antecipação
    # atravessa o zero em vez de trocar de lado de uma vez).
    curve_ff = current
    if upcoming is not None:
        ahead, upcoming_curve = upcoming
        time_to_curve = ahead / max(5.0, speed)
        weight = max(0.0, min(1.0, 1.0 - time_to_curve
                              / _GUIDANCE_BLEND_TIME))
        curve_ff = current * (1.0 - weight) + upcoming_curve * weight
    target = max(-0.15, min(0.15, 0.15 * curve_ff))
    centrífugal = (_CENTRIFUGAL_BY_DIFFICULTY[
        _normalize_difficulty(difficulty)] * spec.centrifugal_factor)
    drift_rate = -curve_ff * centrífugal * sr * sr
    # Previsão SEM volante: é a deriva que o piloto precisa corrigir.
    # (Incluir o volante atual foi testado e piorou: com o atraso de
    # reação, o bip trocava de lado em flip-flop e o piloto atrasado
    # perseguia o lado errado.)
    predicted = lateral + drift_rate * _GUIDANCE_HORIZON
    error = target - predicted
    desired_velocity = max(-0.65, min(0.65, error * 0.9))
    authority = _STEER_LATERAL_RATE * spec.steer_gain * max(0.12, sr)
    steer_needed = (desired_velocity - drift_rate) / authority
    result = {
        "side": 0, "urgency": 0.0, "magnitude": 0.0, "proximity": 0.6,
        "interval": None, "announcing": False,
        "steer_needed": steer_needed, "target_lateral": target,
        "current_curve": current, "upcoming_curve": upcoming_curve,
        "time_to_curve": time_to_curve,
    }
    band = _GUIDANCE_BAND
    if abs(predicted) > band and speed > 3.0:
        # A deriva prevista sai da faixa segura: correção agora, para
        # o lado do centro (que pode ser o lado oposto ao da curva,
        # se o piloto já virou demais para dentro). Urgência cresce
        # com o excesso previsto e com a proximidade da borda.
        excess = abs(predicted) - band
        edge = max(0.0, (abs(lateral) - 0.55) / 0.45)
        urgency = max(0.0, min(1.0, 0.35 + excess * 1.1 + 0.30 * edge))
        result.update({
            "side": -1 if predicted > 0 else 1,
            "urgency": urgency,
            # Magnitude alta o bastante para o throttle do áudio não
            # espaçar a correção urgente (tiers >= 0,57 passam o
            # ritmo de 0,34/0,40 s inteiro).
            "magnitude": max(0.57, min(1.0, 0.45 + 0.55 * urgency)),
            "proximity": 1.0,
            "interval": (0.34 if urgency >= 0.80 else
                         0.40 if urgency >= 0.55 else 0.55),
        })
        return result
    # Sem correção imediata: anuncia a curva que chega (bip espaçado
    # do lado dela) com antecedência por TEMPO, não por metros fixos
    # -- a 42 m/s os 130 m antigos eram 3 s com bip a cada 1,2 s.
    # Curvas ENCADEADAS (Serra): anunciar só fora de curva deixava
    # metade das aproximações com um bip isolado -- a curva seguinte
    # começava logo depois da atual e o anúncio só entrava no fim
    # dela. Dentro de curva, sem correção pendente (a faixa segura
    # já foi checada acima), anuncia a seguinte quando ela é mais
    # forte que a atual ou troca de lado: é "prepare-se" espaçado,
    # não ordem de virar, e a correção rápida continua tendo
    # precedência no instante em que a deriva sai da faixa.
    chained = (abs(upcoming_curve) > abs(current) + 0.10
               or upcoming_curve * current < 0.0) if upcoming else False
    if upcoming is not None and time_to_curve is not None \
            and time_to_curve <= _GUIDANCE_ANNOUNCE_TIME \
            and (abs(current) < _GUIDANCE_CURVE_STRENGTH
                 or (chained and time_to_curve <= 3.2)):
        urgency = max(0.0, min(1.0, 1.0 - time_to_curve
                               / _GUIDANCE_ANNOUNCE_TIME))
        result.update({
            "side": 1 if upcoming_curve > 0 else -1,
            "urgency": 0.25 + 0.35 * urgency,
            # Piso alinhado ao throttle (ver
            # _GUIDANCE_ANNOUNCE_MAGNITUDE): sem ele o anúncio
            # espaçado quase não soava.
            "magnitude": max(_GUIDANCE_ANNOUNCE_MAGNITUDE,
                             min(1.0, abs(upcoming_curve))),
            "proximity": 0.8 if time_to_curve <= 2.5 else 0.6,
            # Anúncio sempre mais espaçado que correção (<= 0,55 s):
            # ritmo é a diferença entre "prepare-se" e "vire agora".
            "interval": (0.80 if time_to_curve <= 2.5 else
                         1.10 if abs(upcoming_curve)
                         >= _CURVE_WARNING_STRENGTH else 1.50),
            "announcing": True,
        })
    return result


def cue_state(track, distance, speed, lateral=0.0, difficulty="normal",
              vehicle="carro"):
    """Estado de cues sonoros num ponto da pista (função pura, testável).

    Campos de curva/freio (``curve`` com sinal, ``direction``,
    ``strength``, ``distance`` até ela -- 0 se dentro, ``safe_speed``,
    ``speed_excess``, ``brake_needed``, ``brake_margin``,
    ``brake_pan``/``brake_urgency``) descrevem a próxima curva
    relevante para frenagem. Campos ``guidance_*`` e
    ``beep_interval`` descrevem a orientação de direção em malha
    fechada de :func:`_guidance` (``beep_interval=None`` = silêncio,
    solte o volante). ``in_curve`` é a curva atual de verdade
    (|curva suavizada| >= 0,30), não só a forte. ``next_item_box``
    traz distância/lateral/lado da próxima caixa.
    """
    box_index, box_absolute, box_lateral = next_item_box(distance)
    box_side = ("centro" if abs(box_lateral - lateral) < 0.2
                else "esquerda" if box_lateral < lateral else "direita")
    guidance = _guidance(track, distance, speed, lateral, difficulty,
                         vehicle)
    state = {
        "curve": 0.0, "direction": None, "strength": 0.0,
        "distance": None, "safe_speed": None, "speed_excess": 0.0,
        "brake_needed": False, "brake_margin": None,
        "brake_pan": 0.0, "brake_urgency": 0.0,
        "beep_interval": guidance["interval"],
        "in_curve": abs(guidance["current_curve"])
        >= _GUIDANCE_CURVE_STRENGTH,
        "guidance_side": guidance["side"],
        "guidance_urgency": guidance["urgency"],
        "guidance_magnitude": guidance["magnitude"],
        "guidance_proximity": guidance["proximity"],
        "guidance_announcing": guidance["announcing"],
        "steer_needed": guidance["steer_needed"],
        "target_lateral": guidance["target_lateral"],
        "current_curve": guidance["current_curve"],
        "upcoming_curve": guidance["upcoming_curve"],
        "time_to_curve": guidance["time_to_curve"],
        "next_item_box": {
            "index": box_index,
            "distance": max(0.0, box_absolute - distance),
            "lateral": box_lateral, "side": box_side,
        },
    }
    found = _next_strong_curve(track, distance, _CUE_CURVE_STRENGTH)
    if found is None:
        return state
    ahead, curve, _index, _lap = found
    safe = curve_safe_speed(curve, difficulty, vehicle)
    excess = speed - safe
    braking_distance = max(
        0.0, (speed * speed - safe * safe)
        / (2.0 * min(_BRAKE_WARNING_DECEL,
                     get_vehicle(vehicle).brake_decel)))
    margin = ahead - braking_distance
    state.update({
        "curve": curve,
        "direction": "direita" if curve > 0 else "esquerda",
        "strength": abs(curve),
        "distance": ahead,
        "safe_speed": safe,
        "speed_excess": excess,
        "brake_needed": excess > _SLIDE_TOLERANCE and margin <= _BRAKE_WARNING_SLACK,
        "brake_margin": margin,
        # Contrato com o áudio: pan = lado da curva (-1..1, proporcional
        # à força), urgency = excesso relativo 0..1. O cliente pode
        # chamar sounds.brake_warning(pan=..., urgency=...) todo quadro
        # enquanto brake_needed; o mixer coalesce.
        "brake_pan": max(-1.0, min(1.0, curve)),
        "brake_urgency": max(0.0, min(1.0, excess / max(1.0, safe))),
    })
    state["relevance"] = "forte" if abs(curve) >= _CURVE_WARNING_STRENGTH \
        else "media"
    return state


def brake_warning_cue(track, distance, speed, lateral=0.0,
                      difficulty="normal", vehicle="carro"):
    """Cue do tom de freio para chamada por quadro, ou ``None``.

    Retorna ``{"pan": lado_da_curva, "urgency": excesso_relativo_0_a_1,
    "direction": ..., "safe_speed": ..., "speed": ..., "distance": ...,
    "strength": ...}`` enquanto o kart está acima da velocidade segura
    da próxima curva relevante e dentro da zona de frenagem; fora
    disso, ``None`` (silêncio). É a assinatura que o dev de áudio
    espera: ``sounds.brake_warning(pan=cue["pan"],
    urgency=cue["urgency"])`` pode ser chamado todo quadro -- o mixer
    coalesce (~1/s, prioridade 92; curva forte mag>=0,55 nunca é
    suprimida, curva fraca cede 0,20 s e ping cede 0,35 s).
    """
    state = cue_state(track, distance, speed, lateral, difficulty,
                      vehicle)
    if not state["brake_needed"]:
        return None
    return {
        "pan": state["brake_pan"],
        "urgency": state["brake_urgency"],
        "direction": state["direction"],
        "safe_speed": state["safe_speed"],
        "speed": speed,
        "distance": state["distance"],
        "strength": state["strength"],
    }


def _item_box_index(distance):
    """Índice da última caixa de item até ``distance`` (0 = nenhuma ainda).

    Caixas aos 400 m e depois a cada 700 m (400, 1100, 1800, ...):
    oportunidade a cada ~22 s no ritmo médio (Etapa 5A), dentro da
    faixa de 15-30 s do plano.
    """
    if distance < _ITEM_BOX_FIRST:
        return 0
    return 1 + int((distance - _ITEM_BOX_FIRST) // _ITEM_BOX_INTERVAL)


def item_box_lateral(index):
    """Lateral (-1..1) da caixa de item de índice ``index`` (1-based).

    Ciclo determinístico e conhecido: o cliente anuncia o lado pelo
    ping/cue_state e o piloto escolhe ir buscar ou ignorar -- agência
    espacial, não item que cai no colo de qualquer jeito.
    """
    return _ITEM_BOX_LATERALS[(max(1, index) - 1) % len(_ITEM_BOX_LATERALS)]


def next_item_box(distance):
    """Próxima caixa à frente: ``(índice, distância_absoluta, lateral)``."""
    index = _item_box_index(distance) + 1
    absolute = _ITEM_BOX_FIRST + (index - 1) * _ITEM_BOX_INTERVAL
    return index, absolute, item_box_lateral(index)


def _crossed_item_box(kart, previous_distance, distance):
    """True se o kart cruzou uma caixa de item neste passo E perto dela.

    Só conta a primeira passagem por cada caixa: com a ré, voltar e
    cruzar a mesma caixa de novo não rende outro item. Passar longe
    do lateral da caixa também não rende (a caixa é consumida para
    este kart): buscar o item é uma decisão de linha. O maior índice
    já alcançado fica guardado no kart, mesmo já tendo item.
    """
    index = _item_box_index(distance)
    highest = getattr(kart, "_item_box_index", 0)
    crossed = _item_box_index(previous_distance) < index and index > highest
    if index > highest:
        kart._item_box_index = index
    if not crossed:
        return False
    return abs(kart.lateral - item_box_lateral(index)) \
        <= _ITEM_BOX_LATERAL_TOLERANCE


def _grid_slot(index):
    """Posição (distância, lateral) do slot ``index`` do grid de largada.

    Fileiras de dois karts, escalonadas (Etapa 5C, ponto 3 do Juan:
    carros muito perto): cada fileira 10 m atrás da anterior (o
    espaçamento longitudinal mínimo do grid do Top Speed lido no
    ponto 8; antes 7 m, com 8 karts espremidos em 23,5 m) e o kart
    da direita 3,5 m atrás do da esquerda, com laterais opostos em
    +-0,58 (4,1 m do centro; antes +-0,45): separação lateral de
    8,1 m entre os dois da fileira e ainda 1,9 m da roda traseira
    (largura total 2,12 m) até a borda. Distâncias e laterais são
    distintos entre slots vizinhos. O jogador continua largando no
    centro lateral (referência sonora neutra), no meio do pelotão.
    """
    row, col = divmod(index, 2)
    return -10.0 * row - 3.5 * col, (-0.58 if col == 0 else 0.58)


class _Countdown:
    """Contagem regressiva de largada compartilhada (3, 2, 1, vai!)."""

    def __init__(self):
        self.value = 3.0
        self._announced = None

    def reset(self):
        self.value = 3.0
        self._announced = None

    def advance(self, dt):
        """Decrementa a contagem; retorna (eventos, tempo_restante_do_passo)."""
        events = []
        if self._announced is None:
            self._announced = 3
            events.append(("countdown", {"value": 3}))
        self.value -= dt
        # Epsilon: 180 subpassos de 1/60 somam 3,0 com erro de
        # ponto flutuante e o "vai" vazava para o passo seguinte.
        if self.value <= 1e-9:
            leftover = max(0.0, -self.value)
            self.value = 0.0
            # Anuncia os segundos pulados num passo grande, antes do "vai".
            for second in range(self._announced - 1, 0, -1):
                events.append(("countdown", {"value": second}))
            self._announced = 0
            events.append(("go", {}))
            return events, leftover
        current = math.ceil(self.value)
        if current != self._announced:
            self._announced = current
            events.append(("countdown", {"value": current}))
        return events, 0.0


# ---------------------------------------------------------------------------
# Corrida solo contra a IA
# ---------------------------------------------------------------------------

class Race:
    """Corrida do jogador contra oponentes controlados pela IA."""

    def __init__(self, track, difficulty="normal", laps=3, num_opponents=5,
                 seed=None, vehicle="carro", opponent_vehicles=None):
        self.track = track
        self.difficulty = _normalize_difficulty(difficulty)
        # Etapa 5D: veículo do jogador; oponentes têm variedade
        # própria (ver atribuição abaixo), salvo lista explícita.
        self.vehicle = normalize_vehicle(vehicle)
        self.laps = max(1, int(laps))
        self._rng = random.Random(seed)
        num_opponents = max(0, int(num_opponents))
        # Grid de largada escalonado: o jogador larga no meio do pelotão
        # (não mais em P1 com todo mundo na mesma linha). Durante a
        # contagem todos ficam na linha (distância 0); os slots do grid
        # são aplicados no "vai", com o jogador na distância 0, oponentes
        # à frente em distância positiva e atrás em negativa.
        self._player_grid_index = num_opponents // 2
        player_slot_distance, _player_lateral = _grid_slot(
            self._player_grid_index)
        # O jogador larga no centro lateral da pista (referência sonora
        # neutra); os oponentes ocupam os laterais dos slots vizinhos.
        self.player = Kart(name="Você", lateral=0.0, is_player=True,
                           vehicle=self.vehicle)
        self._grid = [(self.player, 0.0)]
        low, high = _DIFFICULTY_SPEED[self.difficulty]
        # Pelotão espalhado pela faixa da dificuldade (embaralhado
        # pela seed, com jitter pequeno): sempre há uma melhor IA
        # perto do teto da faixa -- é ela que cobra quem nunca
        # freia -- e, no fácil, IA lenta no fundo para o novato
        # disputar posição em vez de ser sempre último. Sorteio
        # uniforme puro às vezes não tinha ninguém perto do teto e
        # nunca-frear vencia o fácil no sorteio, não na pilotagem.
        shape = _DIFFICULTY_SKILLS[self.difficulty]
        if num_opponents <= 1:
            skills = [high] * num_opponents
        elif num_opponents == len(shape):
            skills = list(shape)
            self._rng.shuffle(skills)
        else:
            # Interpola os quantis da forma para outro tamanho de
            # pelotão, mantendo fundo espalhado e topo forte.
            skills = []
            for i in range(num_opponents):
                pos = i * (len(shape) - 1) / (num_opponents - 1)
                base = int(pos)
                frac = pos - base
                if base >= len(shape) - 1:
                    skills.append(shape[-1])
                else:
                    skills.append(shape[base] * (1.0 - frac)
                                  + shape[base + 1] * frac)
            self._rng.shuffle(skills)
        self.opponents = []
        self._ai = []  # estado interno de cada oponente, na mesma ordem
        opponent_slots = [i for i in range(num_opponents + 1)
                          if i != self._player_grid_index]
        # Faixas laterais próprias espalhadas pela largura útil da
        # pista (Etapa 5C, ponto 3 do Juan): 7 faixas distintas de
        # -0,72 a +0,72 (passo 0,24 = 1,68 m, largura da carroceria), em vez
        # das 5 antigas (-0,6..+0,6 repetindo a cada 5, com dois
        # oponentes dividindo a mesma faixa). Embaralhadas pela
        # seed para a faixa não colar no slot do grid nem no skill.
        lanes = [-0.72 + 0.24 * i for i in range(7)]
        self._rng.shuffle(lanes)
        for i in range(num_opponents):
            name = _OPPONENT_NAMES[i % len(_OPPONENT_NAMES)]
            if i >= len(_OPPONENT_NAMES):
                name = f"{name} {i // len(_OPPONENT_NAMES) + 1}"
            slot_distance, lateral = _grid_slot(opponent_slots[i])
            kart = Kart(name=name, lateral=lateral)
            self.opponents.append(kart)
            self._grid.append((kart, slot_distance - player_slot_distance))
            self._ai.append({
                "skill": max(low, min(high, skills[i]
                                          + self._rng.uniform(-0.004, 0.004))),
                "phase": self._rng.uniform(0, math.tau),
                # Faixa lateral própria: o pelotão não anda todo na
                # mesma linha ideal se batendo (rodada 3; espalhada
                # pela largura útil na Etapa 5C, ver ``lanes``).
                "lane": lanes[i % len(lanes)],
                "offset": self._rng.uniform(-_AI_OFFSET_RANGE[self.difficulty],
                                        _AI_OFFSET_RANGE[self.difficulty]),
                "item_delay": None,  # espera antes de usar o item pego
                "item_waited": 0.0,
            })
        # Variedade do pelotão (5D): ~3 motos em 7 oponentes,
        # embaralhadas por RNG próprio derivado da seed -- não
        # consome o fluxo principal (skills/faixas da mesma seed
        # não mudam) e a mesma seed repete o mesmo pelotão.
        if opponent_vehicles is not None:
            assigned = [normalize_vehicle(v)
                        for v in list(opponent_vehicles)[:num_opponents]]
            assigned += ["carro"] * (num_opponents - len(assigned))
        else:
            motos = round(num_opponents * 3 / 7)
            assigned = (["moto"] * motos
                        + ["carro"] * (num_opponents - motos))
            random.Random(
                (seed if isinstance(seed, int) else 0) ^ 0x5D07
            ).shuffle(assigned)
        for kart, vehicle_id in zip(self.opponents, assigned):
            kart.vehicle = vehicle_id
        self.time = 0.0
        self._countdown = _Countdown()
        self.state = "countdown"  # "countdown" | "racing" | "finished"
        self._pools = []
        self._projectiles = []  # cascos em voo (Etapa 5A)
        # Correção 9: contadores de uid desta corrida (1, 2, ...).
        self._projectile_uids = itertools.count(1)
        self._oil_uids = itertools.count(1)
        self._warned = set()
        self._brake_warned = set()  # (volta, segmento) já com tom de freio
        self._oil_warned = set()  # uids de poças já avisadas (corr. 7)
        self._box_warned = set()  # índices de caixa já anunciados
        self._last_position_event = -_POSITION_EVENT_INTERVAL
        self._collision_cooldowns = {kart.name: 1.0 for kart in self.opponents}
        self._ai_collision_cooldowns = {}
        # Posição inicial coerente com o grid (meio do pelotão).
        self._last_position = self._player_grid_index + 1
        self._grid_applied = False
        self._last_lap = 1
        self.results = []  # classificação final, preenchida ao terminar

    def _apply_grid(self):
        """Coloca cada kart no seu slot do grid (primeiro passo de corrida).

        Só mexe em quem ainda está na linha (distância 0), para não
        teleportar um kart já posicionado em outro ponto da pista.
        """
        for kart, distance in self._grid:
            if kart.distance == 0.0:
                kart.distance = distance

    @property
    def countdown(self):
        return self._countdown.value

    @countdown.setter
    def countdown(self, value):
        self._countdown.value = float(value)

    @property
    def total_distance(self):
        return self.laps * self.track.lap_length

    @property
    def lap(self):
        """Volta atual do jogador (1..laps)."""
        return _lap_of(self.player, self.track, self.laps)

    @property
    def position(self):
        """Posição atual do jogador (1 = primeiro), pela distância total.

        Antes do "vai", com todos ainda na linha, é a posição do grid
        (meio do pelotão), não P1.
        """
        if ((self.state == "countdown" or not self._grid_applied)
                and self.player.distance == 0.0
                and all(kart.distance == 0.0 for kart in self.opponents)):
            return self._player_grid_index + 1
        return _position_of(self.player, [self.player] + self.opponents)

    def cue_state(self):
        """Cues sonoros do jogador agora (ver :func:`cue_state`).

        Além dos cues de curva/caixa, traz o estado das mecânicas
        da Etapa 5A para o cliente sonoro/HUD: carga e nível do
        drift, vácuo ativo e efeitos temporários do jogador.
        """
        state = cue_state(self.track, self.player.distance,
                          self.player.speed, self.player.lateral,
                          self.difficulty, self.player.vehicle)
        player = self.player
        state.update({
            "drift_charge": player.drift_charge,
            "drift_tier": player.drift_tier,
            "drift_cooldown": player.drift_cooldown,
            # Trava da curva (correção 3 da 5A): motivo honesto do
            # drift_fail mesmo depois de a derrapagem recuperar.
            "drift_locked": bool(getattr(
                player, "_drift_curve_locked", False)),
            "slide": player.slide,
            "drifting": player.drifting,
            "slipstream": player.slipstream_factor > 1.02,
            "slipstream_time": player.slipstream_time,
            "grip_time": player.grip_time,
            "slow_time": player.slow_time,
            "shield_time": player.shield_time,
            "boost_time": player.boost_time,
        })
        return state

    def brake_warning_cue(self):
        """Cue do tom de freio do jogador agora, ou None.

        Ver :func:`brake_warning_cue`: chamar todo quadro e, se não
        for None, ``sounds.brake_warning(pan=cue["pan"],
        urgency=cue["urgency"])``.
        """
        return brake_warning_cue(self.track, self.player.distance,
                                 self.player.speed, self.player.lateral,
                                 self.difficulty, self.player.vehicle)

    # -- IA -----------------------------------------------------------------

    def _step_opponent(self, kart, ai, dt, events):
        if kart.finished:
            kart.speed = max(0.0, kart.speed - 10.0 * dt)
            return
        previous = kart.distance
        # Rubber-banding leve: quem está longe atrás ganha um pouco de ritmo,
        # quem abriu muita vantagem perde um pouco, para manter a disputa.
        gap = kart.distance - self.player.distance
        deadzone = _RUBBER_DEADZONE[self.difficulty]
        if gap > deadzone:
            rubber = -min(_RUBBER_AHEAD_MAX[self.difficulty],
                          (gap - deadzone) / _RUBBER_AHEAD_DIVISOR[self.difficulty])
        elif gap < -deadzone:
            rubber = min(_RUBBER_BEHIND_MAX[self.difficulty],
                         (-gap - deadzone) / _RUBBER_BEHIND_DIVISOR)
        else:
            rubber = 0.0  # zona morta: vantagem conquistada é real
        # Ritmo na reta pela habilidade; diante de curva, mira a velocidade
        # segura da curva (com o fator da dificuldade), como o jogador
        # precisa fazer -- a IA também freia e também derrapa se exagerar.
        curve_ahead = self.track.curve_at(kart.distance + 60.0)
        # Mesmo com rubber-banding a favor, o teto da IA fica abaixo do
        # teto do jogador: ninguém anda mais que MAX_SPEED sem turbo.
        # Ritmo = habilidade x forma do veículo (5D): a moto da IA
        # anda mais de reta/curva e retoma mais forte, mas o ritmo
        # médio do pelotão continua sendo a habilidade -- veículo
        # não é um segundo nível de dificuldade escondido.
        spec = get_vehicle(kart.vehicle)
        target_max = spec.max_speed * spec.ai_pace_factor * max(
            0.5, min(_AI_SPEED_CAP, ai["skill"] + rubber))
        # Perfil de velocidade: para cada ponto à frente, a maior
        # velocidade da qual ainda dá para frear até a velocidade segura
        # da curva naquele ponto. A IA freia tarde, como um bom piloto,
        # em vez de andar devagar desde longe da curva.
        # IA lenta (fundo do pelotão do fácil) também curva mais
        # devagar: sem isso o novato ruidoso era sempre último no
        # fácil, mesmo com o líder esperando -- o campo inteiro
        # curvava no limite. Skill >= 0,95 não muda (normal/difícil
        # e a melhor IA do fácil intactos).
        factor = (_DIFFICULTY_AI_CURVE_FACTOR[self.difficulty]
                  - max(0.0, 0.95 - ai["skill"]) * 0.6)
        for ahead in (0.0, 20.0, 40.0, 60.0, 90.0, 120.0):
            safe = curve_safe_speed(
                self.track.curve_at(kart.distance + ahead),
                self.difficulty, kart.vehicle) * factor
            allowed = math.sqrt(safe * safe + 2.0 * _AI_BRAKE_PROFILE_DECEL[self.difficulty] * ahead)
            target_max = min(target_max, allowed)

        # Atrás de outro kart, levanta o pé em vez de bater: acompanha o
        # ritmo de quem vai à frente até abrir espaço para passar. Sem
        # isso, o pelotão se batia dezenas de vezes por corrida.
        for other in [self.player] + self.opponents:
            if other is kart or other.finished:
                continue
            ahead_gap = other.distance - kart.distance
            # Etapa 5A: colado demais levanta o pé (colisão), mas na
            # faixa do vácuo (9-38 m) sustenta o ritmo para o
            # slipstream trabalhar e preparar a ultrapassagem.
            if 0.0 < ahead_gap < 9.0 and abs(other.lateral - kart.lateral) < 0.35:
                target_max = min(target_max, max(10.0, other.speed * 0.98 + 1.0))

        # Linha ideal simples: busca o lado interno da curva à frente, com um
        # balanço senoidal individual para não andarem todos colados.
        # Etapa 5C (ponto 3 do Juan): a faixa própria entra INTEIRA
        # na reta -- a mistura antiga (0,55*curva + 0,45*faixa)
        # comprimia as faixas +-0,6 para +-0,27 na reta e o pelotão
        # inteiro andava no corredor central de +-0,35, a sensação
        # de pista pequena com carros colados. Agora a faixa manda
        # na reta (pelotão espalhado de -0,72 a +0,72) e cede
        # progressivamente na curva, onde a linha interna importa.
        lane = ai.get("lane", 0.0)
        curve_line = max(-0.8, min(0.8, curve_ahead * 0.6))
        ideal = lane * (1.0 - 0.55 * abs(curve_ahead)) \
            + 0.55 * curve_line
        ideal += ai["offset"] + math.sin(self.time * 0.5 + ai["phase"]) * _AI_WOBBLE[self.difficulty]
        # Sem item e caixa perto: busca o lateral da caixa, como o
        # jogador precisa fazer (agência espacial vale para todos).
        # Com desvio da própria faixa (5C): todos mirando o MESMO
        # lateral exato da caixa era um funil de colisão a cada
        # 700 m; a tolerância de coleta é 0,65, então buscar a
        # caixa deslocado de até 0,25 pela faixa ainda pega o item
        # sem empilhar o pelotão num ponto só.
        if kart.item is None:
            _idx, box_absolute, box_lateral = next_item_box(kart.distance)
            if box_absolute - kart.distance <= 120.0:
                ideal = box_lateral + 0.35 * lane
        # Desvio de quem está perto, com TETO no total (5C): antes
        # cada vizinho somava +-0,5/0,55 sem limite -- com três
        # karts por perto o alvo saturava no clamp e o oponente
        # atravessava a pista (e o jogador) de uma vez. Agora os
        # empurrões são coletados e o total é limitado a +-0,6:
        # abrir espaço é um deslocamento, não uma soma por vizinho.
        avoidance = 0.0
        # Desvia do jogador quando estão lado a lado, para não ficar
        # batendo. Gate lateral (_AI_AVOID_LATERAL, correção da 5C):
        # perto no longitudinal mas já separado de lateral não
        # desloca a linha -- sem gate o desvio empurrava o oponente
        # para a zebra por causa de kart na outra borda da pista.
        if (abs(kart.distance - self.player.distance) < 18.0
                and abs(kart.lateral - self.player.lateral)
                < _AI_AVOID_LATERAL):
            avoidance += 0.55 if kart.lateral >= self.player.lateral else -0.55
        # E desvia dos outros oponentes: sem isso o pelotão andava colado
        # na mesma linha ideal e batia dezenas de vezes por corrida
        # (rodada 2: 21-38 colisões IA x IA). Cada um procura seu espaço.
        for other in self.opponents:
            if other is kart or other.finished:
                continue
            if (abs(kart.distance - other.distance) < 16.0
                    and abs(kart.lateral - other.lateral)
                    < _AI_AVOID_LATERAL):
                avoidance += 0.5 if kart.lateral >= other.lateral else -0.5
        ideal += max(-0.6, min(0.6, avoidance))
        # No vácuo já carregado, sai do alinhamento para passar.
        if kart.slipstream_time > 0.8:
            for other in [self.player] + self.opponents:
                if other is kart or other.finished:
                    continue
                if 0.0 < other.distance - kart.distance < 20.0:
                    ideal += 0.6 if kart.lateral >= other.lateral else -0.6
                    break
        # Casco vindo atrás: muda de lado, como o jogador avisado.
        for proj in self._projectiles:
            if proj.owner == kart.name:
                continue
            if (0.0 < kart.distance - proj.distance <= 50.0
                    and abs(proj.lateral - kart.lateral) <= 0.5):
                ideal += 0.7 if kart.lateral >= proj.lateral else -0.7
                break
        ideal = max(-0.85, min(0.85, ideal))
        # Compensa a centrífuga virando para dentro da curva, como o jogador.
        steer = (0.72 * _smoothed_curve(self.track, kart.distance)
                 * max(0.0, kart.speed) / spec.max_speed
                 + (ideal - kart.lateral) * 2.0)
        steer = max(-1.0, min(1.0, steer))
        # Perto demais do jogador, vira forte para o lado oposto.
        # Etapa 5C: só no contato iminente (10 m / 0,35 de lateral);
        # a janela antiga (18 m / 0,5) fazia o oponente dar volante
        # cheio e atravessar a frente do jogador ainda longe --
        # movimento imprevisível que o áudio não acompanhava. Longe
        # do contato quem manda é a linha ideal com desvio (acima).
        if (abs(kart.distance - self.player.distance) < 10.0
                and abs(kart.lateral - self.player.lateral) < 0.35):
            steer = 1.0 if kart.lateral >= self.player.lateral else -1.0
        # Freia sempre que está acima do perfil de velocidade da curva,
        # como um piloto treinado. (Antes só freava em curva forte e
        # muito acima do alvo; no resto acelerava contra o teto e entrava
        # derrapando, perdendo ritmo em toda curva média.)
        brake = kart.speed > target_max * kart.slipstream_factor + 1.0
        # Drift da IA: mesma técnica do jogador, com domínio por
        # dificuldade (fácil não drifta, normal em curva média/forte,
        # difícil domina) -- técnica é vantagem de quem aprende.
        current_curve = _smoothed_curve(self.track, kart.distance)
        drift_min = {"facil": 9.9, "normal": 0.50,
                     "dificil": 0.45}[self.difficulty]
        ai_drift = (abs(current_curve) >= drift_min
                    and kart.speed >= 20.0
                    and not brake and steer * current_curve > 0.0)
        # allow_reverse=False: a IA freia para a curva, mas nunca dá ré.
        for code, data in step_kart(
                kart, self.track, dt, steer, accelerate=not brake,
                brake=brake, max_speed=target_max, allow_reverse=False,
                difficulty=self.difficulty,
                accel_factor=(_AI_ACCEL_FACTOR[self.difficulty]
                              * min(1.0, ai["skill"] / 0.95)),
                slide_build_factor=_AI_SLIDE_BUILD_FACTOR[self.difficulty],
                drift=ai_drift):
            if code == "drift_boost" and abs(
                    kart.distance - self.player.distance) < 70.0:
                events.append(("opponent_drift_boost",
                               {"name": kart.name, **data}))

        # Itens da IA: pega nas mesmas caixas que o jogador (mesmo
        # espaçamento e pesos por posição) e usa depois de uma espera,
        # com critério simples por item. Nada de item grátis por relógio.
        if _crossed_item_box(kart, previous, kart.distance) \
                and kart.item is None:
            position = _position_of(kart, [self.player] + self.opponents)
            weights = _item_weights(position, len(self.opponents) + 1)
            kart.item = self._rng.choices(ITEMS, weights=weights)[0]
            ai["item_delay"] = self._rng.uniform(*_AI_ITEM_DELAY[self.difficulty])
            ai["item_waited"] = 0.0
        if kart.item is not None and kart.spin_time <= 0:
            ai["item_waited"] += dt
            delay = ai["item_delay"] if ai["item_delay"] is not None else 0.0
            use = False
            if ai["item_waited"] >= delay:
                if kart.item == "turbo":
                    use = (abs(curve_ahead) < 0.6
                           or ai["item_waited"] > delay + 6.0)
                elif kart.item == "oleo":
                    rival_behind = any(
                        0.0 < kart.distance - other.distance < 60.0
                        and abs(kart.lateral - other.lateral) < 0.5
                        for other in [self.player] + self.opponents
                        if other is not kart)
                    use = rival_behind or ai["item_waited"] > delay + 8.0
                elif kart.item == "casco":
                    rival_ahead = any(
                        12.0 < other.distance - kart.distance < 130.0
                        and abs(other.lateral - kart.lateral) < 0.6
                        for other in [self.player] + self.opponents
                        if other is not kart)
                    use = rival_ahead or ai["item_waited"] > delay + 8.0
                elif kart.item == "recuperacao":
                    # Mini-aderência saudável: usa logo (antes
                    # segurava 6 s esperando rodar, bloqueando caixa).
                    use = (kart.slide > 0.25 or abs(kart.lateral) > 1.0
                           or ai["item_waited"] > delay + 2.0)
                elif kart.item == "raio":
                    use = sum(
                        1 for other in [self.player] + self.opponents
                        if other is not kart
                        and other.distance > kart.distance) >= 2
                else:  # escudo: usa logo
                    use = True
            if use:
                used = _use_item(
                    kart, self._pools, owner=kart.name,
                    karts=[self.player] + self.opponents,
                    projectiles=self._projectiles,
                    uid_counters=(self._projectile_uids,
                                  self._oil_uids))
                ai["item_delay"] = None
                ai["item_waited"] = 0.0
                if used:
                    events.append(("opponent_item", {
                        "name": kart.name,
                        "item": used[1]["item"],
                        # Posição relativa ao jogador: o cliente
                        # toca som posicional só de quem está perto
                        # (handler com throttle/distância).
                        "distance": kart.distance
                        - self.player.distance,
                        "lateral": kart.lateral
                        - self.player.lateral}))
                    if (used[1]["item"] == "oleo"
                            and abs(kart.distance
                                    - self.player.distance) < 120.0):
                        rel_lateral = kart.lateral - self.player.lateral
                        events.append(("opponent_oil", {
                            "name": kart.name,
                            "distance": kart.distance - 8.0
                            - self.player.distance,
                            "lateral": kart.lateral,
                            "side": ("centro" if abs(rel_lateral) < 0.2
                                     else "esquerda" if rel_lateral < 0
                                     else "direita"),
                        }))
                    if used[1]["item"] == "raio":
                        if self.player.name in used[1].get("affected", []):
                            events.append(("raio_hit",
                                           {"name": kart.name}))
                        elif self.player.name in used[1].get("blocked", []):
                            events.append(("shield_block", {
                                "name": self.player.name,
                                "cause": "raio"}))

        for event in _check_oil(kart, previous, self._pools, owner=kart.name):
            if event[0] == "spin":
                events.append(("opponent_spin",
                               {"name": kart.name, "cause": "oleo"}))
            elif event[0] == "shield_block":
                events.append(("opponent_shield_block",
                               {"name": kart.name, "cause": "oleo"}))

        if kart.distance >= self.total_distance and not kart.finished:
            kart.distance = self.total_distance
            kart.finished = True
            kart.finish_time = self.time

    # -- passo principal ------------------------------------------------------

    def update(self, dt, steer=0.0, accelerate=False, brake=False,
               use_item=False, drift=False):
        """Avança a corrida e retorna a lista de eventos deste passo."""
        events = []
        if dt <= 0 or self.state == "finished":
            return events

        if self.state == "countdown":
            countdown_events, leftover = self._countdown.advance(dt)
            events.extend(countdown_events)
            if self._countdown.value > 0:
                return events
            self.state = "racing"
            if leftover <= 0:
                return events
            dt = leftover  # o resto do passo já é corrida

        if not self._grid_applied:
            # Slots escalonados valem a partir do primeiro passo de
            # corrida (na contagem, todos ficam na linha).
            self._apply_grid()
            self._grid_applied = True
        self.time += dt
        player = self.player
        previous_distance = player.distance
        self._pools = _age_pools(self._pools, dt)
        everyone_now = [player] + self.opponents
        for kart, code, data in _update_slipstream(everyone_now, dt):
            if kart is player:
                events.append((code, data))

        if use_item:
            used = _use_item(
                player, self._pools, owner=player.name,
                karts=everyone_now, projectiles=self._projectiles,
                uid_counters=(self._projectile_uids,
                              self._oil_uids))
            if used:
                events.append(used)

        events.extend(step_kart(player, self.track, dt, steer, accelerate,
                                brake, difficulty=self.difficulty,
                                drift=drift))

        # Caixa de item (400 m e depois a cada 700 m), se o jogador
        # estiver sem item, com pesos conforme a posição dele. A chamada
        # é incondicional para registrar a caixa mesmo com item.
        if _crossed_item_box(player, previous_distance, player.distance) \
                and player.item is None:
            weights = _item_weights(self.position, len(self.opponents) + 1)
            player.item = self._rng.choices(ITEMS, weights=weights)[0]
            events.append(("item_box", {"item": player.item}))

        events.extend(
            event for event in _check_oil(player, previous_distance, self._pools, owner=player.name)
        )

        for kart, ai in zip(self.opponents, self._ai):
            self._step_opponent(kart, ai, dt, events)

        # Cascos em voo: traduz para eventos do jogador/oponentes.
        owners = {kart.name: kart for kart in everyone_now}
        for kart, code, data in _step_projectiles(
                self._projectiles, everyone_now, owners, dt,
                track=self.track):
            if kart is player:
                events.append((code, data))
            elif code == "spin":
                events.append(("opponent_spin",
                               {"name": kart.name, "cause": "casco"}))
            elif code == "shield_block":
                events.append(("opponent_shield_block",
                               {"name": kart.name, "cause": "casco"}))

        # Colisões jogador x oponente, com tempo de espera entre
        # repetições. Caixa e penalidade da ficha de cada veículo
        # (5D); escudo protege também da colisão.
        for kart in self.opponents:
            cooldown = self._collision_cooldowns.get(kart.name, 0.0) - dt
            self._collision_cooldowns[kart.name] = max(0.0, cooldown)
            dist_box, lat_box = _collision_thresholds(player, kart)
            if (cooldown <= 0 and not kart.finished
                    and abs(kart.distance - player.distance) < dist_box
                    and abs(kart.lateral - player.lateral) < lat_box):
                shield_events = _collide(player, kart)
                self._collision_cooldowns[kart.name] = _COLLISION_COOLDOWN
                events.append(("collision", {"name": kart.name}))
                events.extend(event for event in shield_events
                              if event[1]["name"] == player.name)

        # Colisões entre oponentes: a IA também se atrapalha no pelotão.
        for i, kart in enumerate(self.opponents):
            for other in self.opponents[i + 1:]:
                key = (kart.name, other.name)
                cooldown = self._ai_collision_cooldowns.get(key, 1.0) - dt
                self._ai_collision_cooldowns[key] = max(0.0, cooldown)
                dist_box, lat_box = _collision_thresholds(kart, other)
                if (cooldown <= 0 and not kart.finished
                        and not other.finished
                        and abs(kart.distance - other.distance) < dist_box
                        and abs(kart.lateral - other.lateral) < lat_box):
                    _collide(kart, other)
                    # Espera maior entre oponentes: contato repetido no
                    # pelotão não vira sequência de batidas.
                    self._ai_collision_cooldowns[key] = _COLLISION_COOLDOWN * 3.0
                    if min(abs(kart.distance - player.distance),
                           abs(other.distance - player.distance)) < 60.0:
                        events.append(("opponent_collision",
                                       {"name": kart.name,
                                        "other": other.name}))

        # Limpa poças que todos já passaram.
        everyone = [player] + self.opponents
        self._pools = [p for p in self._pools
                       if any(k.distance <= p.distance + 50.0 for k in everyone)]

        events.extend(_curve_warnings(player, self.track, self._warned))
        events.extend(self._cue_events(braking=brake))

        # Mudança de posição do jogador, com throttle de 5 s: a fala
        # de posição não metralha na largada nem em disputa lado a
        # lado; a emissão sempre traz a posição mais nova.
        current_position = self.position
        if (current_position != self._last_position
                and self.time - self._last_position_event
                >= _POSITION_EVENT_INTERVAL):
            self._last_position = current_position
            self._last_position_event = self.time
            events.append(("position", {"position": current_position}))
        current_lap = self.lap
        if current_lap != self._last_lap and player.distance < self.total_distance:
            self._last_lap = current_lap
            events.append(("lap", {"lap": current_lap}))

        # Fim da corrida para o jogador, com classificação completa.
        if player.distance >= self.total_distance and not player.finished:
            player.finished = True
            player.finish_time = self.time
            self.state = "finished"
            position = self.position
            self.results = self._final_classification()
            events.append(("finished", {
                "position": position,
                "time": self.time,
                "results": self.results,
                "classification": self.results,
            }))
        return events

    def _cue_events(self, braking=False):
        """Eventos de cue do jogador: tom de freio, óleo e caixa à frente.

        Cada um dispara uma vez por aproximação/poça/caixa. Ver o
        contrato completo junto de :func:`cue_state`.
        """
        events = []
        player = self.player
        # Tom de freio: entrou na zona de frenagem de curva forte
        # acima da segura + folga. Quem freou a tempo não ouve nada.
        found = _next_strong_curve(self.track, player.distance,
                                   _CUE_CURVE_STRENGTH)
        if found is not None:
            ahead, curve, index, lap_index = found
            safe = curve_safe_speed(curve, self.difficulty,
                                    player.vehicle)
            braking_distance = max(
                0.0, (player.speed ** 2 - safe ** 2)
                / (2.0 * min(_BRAKE_WARNING_DECEL,
                             get_vehicle(player.vehicle).brake_decel)))
            key = (lap_index, index)
            if (ahead > 0.0 and key not in self._brake_warned
                    and not braking  # quem já está freando não ouve o tom
                    and player.speed > safe + _BRAKE_WARNING_EXCESS
                    and ahead <= braking_distance + _BRAKE_WARNING_SLACK):
                self._brake_warned.add(key)
                events.append(("brake_warning", {
                    "direction": "direita" if curve > 0 else "esquerda",
                    "strength": abs(curve), "curve": curve,
                    "distance": ahead, "safe_speed": safe,
                    "speed": player.speed,
                    "excess": player.speed - safe,
                    "pan": max(-1.0, min(1.0, curve)),
                    "urgency": max(0.0, min(
                        1.0, (player.speed - safe) / max(1.0, safe))),
                }))
        # Óleo à frente no caminho: antecedência e lado para desviar.
        for pool in self._pools:
            if pool.owner == player.name or pool.uid in self._oil_warned:
                continue
            ahead = pool.distance - player.distance
            if 0.0 < ahead <= 90.0 and abs(pool.lateral
                                           - player.lateral) <= 0.5:
                self._oil_warned.add(pool.uid)
                rel = pool.lateral - player.lateral
                events.append(("oil_ahead", {
                    "distance": ahead, "lateral": pool.lateral,
                    "side": ("centro" if abs(rel) < 0.2
                             else "esquerda" if rel < 0 else "direita"),
                }))
        # Caixa de item à frente: ping anuncia lado para buscar.
        if player.item is None:
            index, absolute, lateral = next_item_box(player.distance)
            ahead = absolute - player.distance
            if 0.0 < ahead <= 110.0 and index not in self._box_warned:
                self._box_warned.add(index)
                rel = lateral - player.lateral
                events.append(("item_box_ahead", {
                    "distance": ahead, "lateral": lateral,
                    "side": ("centro" if abs(rel) < 0.2
                             else "esquerda" if rel < 0 else "direita"),
                }))
        return events

    def _final_classification(self):
        """Classificação final com tempos de todos os karts.

        Quem já terminou mantém o tempo real. Para quem ainda estava na
        pista quando o jogador terminou, o tempo é estimado pelo ritmo do
        oponente (habilidade e velocidade atual) sobre a distância que
        faltava; esses karts são marcados ``estimated_finish`` e o tempo
        estimado fica em ``finish_time``, para a tela de resultados listar
        todo mundo em ordem, com tempos.
        """
        unfinished = [(kart, ai) for kart, ai
                      in zip(self.opponents, self._ai) if not kart.finished]
        # Quem está mais perto da chegada chega antes na estimativa.
        unfinished.sort(key=lambda pair: -pair[0].distance)
        previous_time = self.time
        for kart, ai in unfinished:
            remaining = max(0.0, self.total_distance - kart.distance)
            spec = get_vehicle(kart.vehicle)
            pace = (spec.max_speed * spec.ai_pace_factor
                    * ai["skill"] * 0.88)  # ritmo médio com curvas
            if kart.speed > 10.0:
                pace = 0.65 * pace + 0.35 * min(kart.speed,
                                                spec.max_speed)
            pace = max(16.0, min(spec.max_speed, pace))
            estimated = self.time + remaining / pace
            # Tempos estritamente crescentes na ordem da pista.
            estimated = max(estimated, previous_time + 0.05)
            previous_time = estimated
            kart.finished = True
            kart.finish_time = estimated
            kart.estimated_finish = True
        everyone = [self.player] + self.opponents
        results = []
        for index, kart in enumerate(_ranking(everyone), start=1):
            results.append({
                "name": kart.name,
                "position": index,
                "time": kart.finish_time,
                "estimated": bool(getattr(kart, "estimated_finish", False)),
                "is_player": kart.is_player,
                "vehicle": normalize_vehicle(
                    getattr(kart, "vehicle", "carro")),
            })
        return results


# ---------------------------------------------------------------------------
# Corrida online (usada pelo servidor)
# ---------------------------------------------------------------------------

class OnlineRace:
    """Corrida multiplayer autoritativa, reutilizando a mesma física.

    O servidor chama :meth:`update` com as entradas de cada jogador e envia
    de volta os eventos por jogador (mais os globais, na chave ``"_global"``)
    e o :meth:`snapshot` serializável em JSON.
    """

    def __init__(self, track, laps=3, seed=None, difficulty="normal"):
        self.track = track
        self.laps = max(1, int(laps))
        # Dificuldade da sala vale na física do servidor, igual ao
        # cue do cliente (antes o servidor rodava sempre "normal"
        # enquanto o cliente orientava pela dificuldade da sala:
        # no fácil o bip previa a centrífuga menor, mas o kart
        # online era empurrado como no normal).
        self.difficulty = _normalize_difficulty(difficulty)
        self._rng = random.Random(seed)
        self.players = {}  # player_id -> Kart, na ordem de entrada
        self.time = 0.0
        self._countdown = _Countdown()
        self.state = "waiting"  # "waiting" | "countdown" | "racing" | "finished"
        self._pools = []
        self._projectiles = []  # cascos em voo (Etapa 5A)
        # Correção 9: contadores de uid desta sala/corrida.
        self._projectile_uids = itertools.count(1)
        self._oil_uids = itertools.count(1)
        self._warned = {}  # player_id -> conjunto de segmentos avisados
        self._brake_warned = {}  # player_id -> {(volta, segmento)}
        self._last_position_event = {}  # player_id -> tempo da última emissão
        self._last_position = {}
        self._last_lap = {}
        self._collision_cooldowns = {}  # (id_a, id_b) ordenado -> segundos

    @property
    def countdown(self):
        return self._countdown.value

    @property
    def total_distance(self):
        return self.laps * self.track.lap_length

    def add_player(self, player_id, name, vehicle="carro"):
        """Adiciona um jogador (ou retorna o existente, se o id repetir).

        ``vehicle`` é opcional (Etapa 5D): cliente antigo sem o
        campo corre de carro, como sempre; valor inválido também
        degrada para o carro, nunca derruba a sala.
        """
        if player_id in self.players:
            return self.players[player_id]
        kart = Kart(name=name, is_player=True,
                    vehicle=normalize_vehicle(vehicle))
        # Slot do grid escalonado pela ordem de entrada (distância do
        # slot só vale a partir do "vai"; na contagem todos ficam na linha).
        kart.lateral = _grid_slot(len(self.players))[1]
        self.players[player_id] = kart
        self._warned[player_id] = set()
        self._brake_warned[player_id] = set()
        self._last_position_event[player_id] = -_POSITION_EVENT_INTERVAL
        self._last_position[player_id] = len(self.players)
        self._last_lap[player_id] = 1
        return kart

    def remove_player(self, player_id):
        """Remove um jogador; retorna True se ele estava na corrida."""
        if player_id not in self.players:
            return False
        del self.players[player_id]
        self._warned.pop(player_id, None)
        self._brake_warned.pop(player_id, None)
        self._last_position_event.pop(player_id, None)
        self._last_position.pop(player_id, None)
        self._last_lap.pop(player_id, None)
        return True

    def start(self):
        """(Re)inicia a corrida: zera os karts e começa a contagem regressiva."""
        self.time = 0.0
        self._pools = []
        self._projectiles = []
        # Revanche = corrida nova: uids recomeçam em 1 (escopo
        # da corrida; cliente reseta a fusão no start).
        self._projectile_uids = itertools.count(1)
        self._oil_uids = itertools.count(1)
        self._collision_cooldowns = {}
        for index, (player_id, kart) in enumerate(self.players.items()):
            kart.distance = 0.0
            kart.lateral = _grid_slot(index)[1]
            kart.speed = 0.0
            kart.item = None
            kart.shield_time = kart.boost_time = kart.spin_time = 0.0
            kart.boost_factor = get_vehicle(kart.vehicle).turbo_factor
            kart.grip_time = kart.slow_time = 0.0
            kart.drift_charge = 0.0
            kart.drift_tier = 0
            kart.drifting = False
            kart.slipstream_time = 0.0
            kart.slipstream_factor = 1.0
            kart.slide = 0.0
            kart.steer_current = 0.0
            kart.finished = False
            kart.finish_time = None
            kart.estimated_finish = False
            kart._was_offroad = False
            kart._was_sliding = False
            kart._item_box_index = 0
            kart.boost_source = ""
            kart.drift_cooldown = 0.0
            kart._drift_cooldown = 0.0
            kart._drift_curve_locked = False
            kart._drift_curve_entered = False
            kart._slip_burst_done = False
            kart._slip_announced = False
            kart._slip_cooldown = 0.0
            self._warned[player_id] = set()
            self._brake_warned[player_id] = set()
            self._last_position_event[player_id] = -_POSITION_EVENT_INTERVAL
            self._last_position[player_id] = index + 1
            self._last_lap[player_id] = 1
        self._countdown.reset()
        self.state = "countdown"

    def _positions(self):
        ranked = _ranking(list(self.players.values()))
        return {player_id: ranked.index(kart) + 1
                for player_id, kart in self.players.items()}

    def update(self, dt, inputs=None):
        """Avança a corrida com as entradas dos jogadores.

        ``inputs`` mapeia player_id para um dicionário com ``steer``,
        ``accelerate``, ``brake``, ``use_item`` e ``drift`` (opcional,
        Etapa 5A; cliente antigo sem o campo simplesmente não drifta). Retorna um dicionário de
        eventos por jogador, com os eventos globais em ``"_global"`` quando
        houver algum.

        Física em subpassos de no máximo 1/60 s, como o solo: o tick
        do servidor é 20 Hz (dt=0,05), mas a calibração das curvas
        vale a 1/60 -- sem decompor, o online derrapava/empurrava
        diferente do solo com o mesmo input. ``use_item`` é consumido
        no primeiro subpasso, como no acumulador do cliente solo.
        """
        if dt <= 0 or self.state in ("waiting", "finished"):
            return {player_id: [] for player_id in self.players}
        steps = max(1, math.ceil(dt / (1.0 / 60.0) - 1e-9))
        if steps == 1:
            return self._update_step(dt, inputs)
        merged = {player_id: [] for player_id in self.players}
        current = inputs
        for step in range(steps):
            result = self._update_step(dt / steps, current)
            for key, events in result.items():
                merged.setdefault(key, []).extend(events)
            if current:
                # Item só no primeiro subpasso; o resto do input
                # (volante/pedais) vale o tick inteiro.
                current = {
                    pid: {**command, "use_item": False}
                    if isinstance(command, dict) else command
                    for pid, command in current.items()}
        return merged

    def _update_step(self, dt, inputs=None):
        result = {player_id: [] for player_id in self.players}
        global_events = []
        if dt <= 0 or self.state in ("waiting", "finished"):
            return result

        if self.state == "countdown":
            countdown_events, leftover = self._countdown.advance(dt)
            global_events.extend(countdown_events)
            if self._countdown.value > 0:
                if global_events:
                    result["_global"] = global_events
                return result
            self.state = "racing"
            # Grid escalonado pela ordem de entrada, a partir do "vai".
            for index, kart in enumerate(self.players.values()):
                kart.distance = _grid_slot(index)[0]
            if leftover <= 0:
                result["_global"] = global_events
                return result
            dt = leftover

        inputs = inputs or {}
        self.time += dt
        self._pools = _age_pools(self._pools, dt)
        previous = {pid: kart.distance for pid, kart in self.players.items()}
        id_by_kart = {id(kart): pid for pid, kart in self.players.items()}
        for kart, code, data in _update_slipstream(
                list(self.players.values()), dt):
            result[id_by_kart[id(kart)]].append((code, data))

        for player_id, kart in self.players.items():
            if kart.finished:
                kart.speed = max(0.0, kart.speed - 10.0 * dt)
                continue
            command = inputs.get(player_id) or {}
            if command.get("use_item"):
                used = _use_item(
                    kart, self._pools, owner=player_id,
                    karts=list(self.players.values()),
                    projectiles=self._projectiles,
                    kart_ids={id(k): pid
                              for pid, k in self.players.items()},
                    uid_counters=(self._projectile_uids,
                                  self._oil_uids))
                if used:
                    result[player_id].append(used)
                    if used[1]["item"] == "raio":
                        # Roteamento por ID, nunca por nome: duas
                        # "Ana" na sala não recebem o raio uma da
                        # outra (defeito do re-julgamento).
                        for pid in used[1].get("affected_ids", []):
                            if pid in result:
                                result[pid].append(
                                    ("raio_hit", {"name": kart.name}))
                        for pid in used[1].get("blocked_ids", []):
                            if pid in result:
                                result[pid].append(("shield_block", {
                                    "name": self.players[pid].name,
                                    "cause": "raio"}))
            result[player_id].extend(step_kart(
                kart, self.track, dt,
                steer=command.get("steer", 0.0),
                accelerate=bool(command.get("accelerate", False)),
                brake=bool(command.get("brake", False)),
                difficulty=self.difficulty,
                drift=bool(command.get("drift", False)),
            ))
            if _crossed_item_box(kart, previous[player_id], kart.distance) \
                    and kart.item is None:
                position = _position_of(kart, list(self.players.values()))
                weights = _item_weights(position, len(self.players))
                kart.item = self._rng.choices(ITEMS, weights=weights)[0]
                result[player_id].append(("item_box", {"item": kart.item}))
            result[player_id].extend(
                _check_oil(kart, previous[player_id], self._pools, owner=player_id))
            result[player_id].extend(
                _curve_warnings(kart, self.track, self._warned[player_id]))
            found = _next_strong_curve(self.track, kart.distance,
                                       _CUE_CURVE_STRENGTH)
            if found is not None:
                ahead, curve, index, lap_index = found
                safe = curve_safe_speed(curve, self.difficulty,
                                        kart.vehicle)
                braking_distance = max(
                    0.0, (kart.speed ** 2 - safe ** 2)
                    / (2.0 * min(
                        _BRAKE_WARNING_DECEL,
                        get_vehicle(kart.vehicle).brake_decel)))
                key = (lap_index, index)
                warned = self._brake_warned.setdefault(player_id, set())
                if (ahead > 0.0 and key not in warned
                        and not command.get("brake")
                        and kart.speed > safe + _BRAKE_WARNING_EXCESS
                        and ahead <= braking_distance + _BRAKE_WARNING_SLACK):
                    warned.add(key)
                    result[player_id].append(("brake_warning", {
                        "direction": "direita" if curve > 0 else "esquerda",
                        "strength": abs(curve), "curve": curve,
                        "distance": ahead, "safe_speed": safe,
                        "speed": kart.speed, "excess": kart.speed - safe,
                        "pan": max(-1.0, min(1.0, curve)),
                        "urgency": max(0.0, min(
                            1.0, (kart.speed - safe) / max(1.0, safe))),
                    }))

        for kart, code, data in _step_projectiles(
                self._projectiles, list(self.players.values()),
                dict(self.players), dt, track=self.track):
            result[id_by_kart[id(kart)]].append((code, data))

        # Colisões entre jogadores, com tempo de espera por par.
        ids = list(self.players)
        for i, id_a in enumerate(ids):
            for id_b in ids[i + 1:]:
                key = (id_a, id_b)
                cooldown = self._collision_cooldowns.get(key, 1.0) - dt
                self._collision_cooldowns[key] = max(0.0, cooldown)
                a, b = self.players[id_a], self.players[id_b]
                dist_box, lat_box = _collision_thresholds(a, b)
                if (cooldown <= 0 and not a.finished and not b.finished
                        and abs(a.distance - b.distance) < dist_box
                        and abs(a.lateral - b.lateral) < lat_box):
                    shield_a = a.shield_time > 0
                    shield_b = b.shield_time > 0
                    _collide(a, b)  # penalidade da ficha; escudo reduz
                    self._collision_cooldowns[key] = _COLLISION_COOLDOWN
                    result[id_a].append(("collision", {"name": b.name}))
                    result[id_b].append(("collision", {"name": a.name}))
                    if shield_a:
                        result[id_a].append(("shield_block", {
                            "name": a.name, "cause": "collision",
                            "other": b.name}))
                    if shield_b:
                        result[id_b].append(("shield_block", {
                            "name": b.name, "cause": "collision",
                            "other": a.name}))

        if self.players:
            self._pools = [p for p in self._pools
                           if any(k.distance <= p.distance + 50.0
                                  for k in self.players.values())]

        # Posição, volta e chegada de cada jogador.
        positions = self._positions()
        for player_id, kart in self.players.items():
            if (positions[player_id] != self._last_position.get(player_id)
                    and self.time - self._last_position_event.get(
                        player_id, -_POSITION_EVENT_INTERVAL)
                    >= _POSITION_EVENT_INTERVAL):
                self._last_position[player_id] = positions[player_id]
                self._last_position_event[player_id] = self.time
                result[player_id].append(("position", {"position": positions[player_id]}))
            lap = _lap_of(kart, self.track, self.laps)
            if lap != self._last_lap.get(player_id) and kart.distance < self.total_distance:
                self._last_lap[player_id] = lap
                result[player_id].append(("lap", {"lap": lap}))
            if kart.distance >= self.total_distance and not kart.finished:
                kart.finished = True
                kart.finish_time = self.time
                final_position = self._positions()[player_id]
                result[player_id].append(
                    ("finished", {"position": final_position, "time": self.time}))
                global_events.append(("player_finished", {
                    "id": player_id, "name": kart.name, "position": final_position}))

        if self.players and all(kart.finished for kart in self.players.values()):
            self.state = "finished"
            global_events.append(("finished", {"time": self.time}))

        if global_events:
            result["_global"] = global_events
        return result

    def snapshot(self):
        """Estado atual da corrida, serializável em JSON, ordenado por posição."""
        positions = self._positions()
        players = [{
            "id": player_id,
            "name": kart.name,
            "distance": kart.distance,
            "lateral": kart.lateral,
            "speed": kart.speed,
            "lap": _lap_of(kart, self.track, self.laps),
            "position": positions[player_id],
            "item": kart.item,
            "shield_time": kart.shield_time,
            "boost_time": kart.boost_time,
            "boost_factor": kart.boost_factor,
            "boost_source": kart.boost_source,
            "spin_time": kart.spin_time,
            "grip_time": kart.grip_time,
            "slow_time": kart.slow_time,
            "drifting": kart.drifting,
            "drift_charge": kart.drift_charge,
            "drift_tier": kart.drift_tier,
            "drift_cooldown": kart.drift_cooldown,
            "slipstream": kart.slipstream_factor > 1.02,
            "slipstream_factor": kart.slipstream_factor,
            "slipstream_time": kart.slipstream_time,
            "slide": kart.slide,
            "vehicle": normalize_vehicle(
                getattr(kart, "vehicle", "carro")),
            "finished": kart.finished,
        } for player_id, kart in self.players.items()]
        players.sort(key=lambda p: p["position"])
        return {
            "state": self.state,
            "countdown": self._countdown.value,
            "time": self.time,
            "difficulty": self.difficulty,
            "players": players,
            "pools": [{"id": getattr(pool, "uid", 0),
                       "distance": pool.distance,
                       "lateral": pool.lateral,
                       "owner": pool.owner}
                      for pool in self._pools],
            "projectiles": [{"id": getattr(proj, "uid", 0),
                             "projectile_id": getattr(proj, "uid", 0),
                             "distance": proj.distance,
                             "lateral": proj.lateral,
                             "speed": proj.speed,
                             "owner": proj.owner}
                            for proj in self._projectiles],
        }
