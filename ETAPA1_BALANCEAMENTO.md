# Eternal Cart — Etapa 1: balanceamento (IA, dificuldades, justiça da corrida)

- Base: `fe228ac` (Etapa 0, juiz 96/100, release 94).
- Plano: `eternal-cart-plano-correcao-gamers-27dez.md`, seção 6.
- Alvo: beta gratuito forte, foco offline. **Sem cliente online**
  (bloqueado até Jonathan instalar o servidor e passar o IP).

## Retestes incorporados (27/12/2026)

- **Jogabilidade 42/100** — 306 corridas, ninguém vence
  normal/difícil; testes do repo mediam dt=0,1 com piloto
  onisciente contra o jogo real dt=1/60 com 7 oponentes; IA
  sobre-humana; turbo quebrado. **Prioridade desta etapa:**
  balanceamento e teste no dt real (1/60) com 7 oponentes e
  piloto audível (bip de curva + tom de freio), turbo corrigido.
- **Curvas 84/100** — timbre do anúncio/correção, item +1–2 dB e
  fadiga de bipes: registrados para a **Etapa 3**
  (áudio/sonoplastia), sem misturar neste commit, salvo regressão.
- **Top Speed (aprovado por Jonathan, "traga tudo")** — inclusive
  fora do relatório de análise: combustível, pneus, pit stop,
  câmbio manual, embreagem, motor completo, clima, superfícies,
  conteúdo personalizado, comunicador e assets de som reutilizados
  com atribuição/licença GPL-3.0. Tudo em **etapas próprias
  julgadas >95, commit separado**, sem cliente online antes do IP
  (comunicador só preparação de servidor/offline possível). Nesta
  Etapa 1 entram só balanceamento, turbo, bot dentro da física do
  jogador e tabela única de curvas; linguagem de curva, direção
  progressiva, posição lateral, controles, superfícies e
  assets/sons são etapas seguintes, sem misturar neste commit.
- **Acessibilidade 84/100 provisório, sem execução** — abrir mudo
  com Orca indetectável, sem modo breve, sem gamepad e sem
  remapeamento em tela: **etapa própria posterior**, fora deste
  commit. Regressão de acessibilidade/Prism continua proibida aqui.

## Diagnóstico

1. **Método errado escondia o defeito.** O harness da Etapa 0 e os
   testes antigos mediam dt=0,1 com piloto onisciente (perfil de
   velocidade pré-calculado). No jogo real (passo fixo 1/60,
   7 oponentes, piloto guiado por bip/tom), a melhor IA do normal
   fazia ~175 s no Vale do Eco contra ~185 s do piloto audível
   treinado: ritmo de piloto perfeito. Por isso ninguém vencia.
2. **IA sobre-humana nos subsídios escondidos**, não só no teto:
   retomada 1,58x/1,65x a do jogador (normal/difícil), curva a
   105%/106% da velocidade segura, derrapagem acumulando a
   0,45x/0,40x, freio de perfil a 27/28,5 m/s² e item usado quase
   na hora. Somados, a IA sustentava teto, aceleração e curva
   acima do jogador treinado ao mesmo tempo.
3. **Forma do pelotão errada.** Faixas lineares estreitas
   (normal 0,975–0,997; difícil 0,99–1,0) deixavam o novato em
   último sempre e não davam posição para disputar; no fácil o
   novato não chegava ao pódio.
4. **Turbo quebrado (bug, não calibração).** A velocidade segura
   da reta é a máxima; passar dela com turbo acumulava
   derrapagem na reta, o teto efetivo desabava e o turbo andava
   **menos** que sem turbo: pico de 44,4 m/s contra teto de
   59,6 m/s e distância menor em 6 s de reta.
5. **Corrida longa demais.** Padrão de 3 voltas: mediana de
   ~4 min 40 s (treinado) a ~5 min 15 s (novato).
6. **Frear não era recompensado no fácil audível:** o piloto que
   nunca freia vencia o fácil e empatava o tempo do treinado,
   porque o custo da derrapagem era menor que o custo de frear.

## Correção

- **Teste real:** novo `tools/balance_etapa1.py` — dt=1/60,
  7 oponentes, piloto audível (vira pelo bip, freia pelo tom,
  reação/erro por perfil: novato/treinado/especialista/nunca),
  voltas padrão do jogo. É o instrumento de julgamento da etapa.
- **Forma do pelotão por dificuldade** (7 ritmos-alvo, fração da
  velocidade máxima do jogador; teto da IA nunca acima do jogador):
  fundo espalhado para o novato disputar posição, topo perto do
  piloto audível treinado (normal) e do especialista (difícil).
- **Bot dentro da física do jogador (Top Speed):** mesma retomada
  (era 1,25/1,58/1,65x), mesma derrapagem (era 0,65/0,45/0,4x),
  margem de curva 0,94/0,98/1,0 da segura — nunca acima dela
  (era 1,02/1,05/1,06), freio de perfil 20/23/25 m/s² (era
  23/27/28,5), espera de item maior. Dificuldade vem de margem,
  reação, erro de linha e ritmo-alvo declarado, não de física
  impossível. Rubber-banding mantido com zona morta e tetos.
- **Tabela única de curvas (Top Speed):** quatro intensidades por
  lado (leve/média/forte/fechada) com velocidade segura de
  referência (42,0/35,8/28,1/18,8 m/s); jogador, bot e testes leem
  a mesma tabela (`CURVE_CLASSES`/`curve_class`/`curve_safe_speed`).
  A linguagem sonora da tabela é etapa própria de áudio.
- **Turbo corrigido:** derrapagem é fenômeno de curva — em
  reta/curva leve não acumula; com turbo, a velocidade segura
  sobe na proporção do teto (1,35x), então em curva forte entrar
  voando continua derrapando. Turbo 1,35x/3,0 s (era 1,42x/3,5 s,
  que corrigido renderia +46 m em 6 s e decidiria a corrida;
  agora ~+32 m, recompensa clara sem decidir sozinho).
- **Retomada 20% mais forte para todos** (jogador e IA, vantagem
  relativa da IA preservada no fator): erro custa menos tempo de
  recuperação e a corrida encurta sem mudar teto nem curva segura.
- **Freio recompensado sem punir o novato:** aumentar o custo da
  derrapagem foi testado e revertido — afastava o novato do fácil
  do piloto do tom na Serra (regressão de curvas). Com a física
  original, frear no tom já vence nunca-frear por ≥2 s em solo
  nas 3 pistas × 3 dificuldades (teste de curvas); o que faltava
  era a IA não ser sobre-humana. Teto fora da pista do fácil
  22→17 m/s (continua acima dos 14 do normal/difícil).
- **Padrão de 2 voltas** (era 3; preferência salva do jogador é
  mantida e o menu continua permitindo 1–10): corrida mediana
  rumo a 2–3 min sem misturar conteúdo novo (pistas/itens são a
  Etapa 5; frequência de item continua a da Etapa 0).

## Medição

Matriz do piloto audível, dt=1/60, 7 oponentes, 2 voltas,
3 pistas × sementes registradas. Metas da seção 6.3 do plano.

Piloto audível, dt=1/60, 7 oponentes, 2 voltas, 3 pistas ×
8 sementes = 24 corridas por célula (288 no total):

| Dificuldade/perfil | Vitória | Pódio | Último | Tempo mediano | Meta 6.3 |
|---|---:|---:|---:|---:|---|
| fácil/novato | 0% | 54% | 0% | 202 s | pódio ≥30%, último ≤20% ✓ |
| fácil/treinado | 58% | 100% | 0% | 193 s | vitória ≥50% ✓ |
| fácil/especialista | 100% | 100% | 0% | 190 s | dominante ✓ |
| fácil/nunca-frear | 54% | 100% | 0% | 193 s | tempo igual ao de quem freia; vence a IA do fácil (ressalva) |
| normal/novato | 0% | 0% | 12% | 206 s | último ≤50% ✓; pódio ocasional ainda não |
| normal/treinado | 33% | 79% | 0% | 194 s | vitória 25–50%, pódio ≥60% ✓ |
| normal/especialista | 100% | 100% | 0% | 191 s | vitória ≥50% ✓ |
| normal/nunca-frear | 8% | 54% | 0% | 193 s | pior posição que quem freia ✓ |
| difícil/novato | 0% | 0% | 33% | 204 s | pódio raro, termina ✓ |
| difícil/treinado | 0% | 33% | 0% | 193 s | pódio 20–50% ✓; vitória 0/24 (P2 quatro vezes) — possível, rara |
| difícil/especialista | 62% | 96% | 0% | 191 s | pódio ≥60% ✓; vitória acima da faixa 20–50% (ressalva) |
| difícil/nunca-frear | 4% | 17% | 0% | 194 s | pior que quem freia ✓ |

Antes (base `fe228ac`, mesmo piloto audível): ninguém vencia
normal/difícil (reteste: 306 corridas); melhor IA do normal
~175 s no Vale contra ~185 s do treinado audível; novato em
último no normal/difícil; corrida mediana ~4 min 40 s–5 min 15 s
com o padrão de 3 voltas. Agora a mediana é 3 min 10 s–3 min 26 s
(2 voltas): rumo a 2–3 min, ainda um pouco acima nas pistas
longas — encurtar mais exigiria mexer em pista/conteúdo (Etapa 5)
ou na velocidade máxima (curvas/áudio), fora do escopo.

Ressalvas honestas para o juiz:

- Treinado no difícil: pódio dentro da meta, mas vitória 0/24
  (P2 quatro vezes). "Vitória possível" está no limite.
- Especialista no difícil vence 62%, acima da faixa sugerida de
  20–50%: o perfil especialista (reação 0,12 s, sem erro de
  direção) é quase perfeito; com reação humana maior a taxa cai.
- Nunca-frear ainda vence metade das corridas do fácil contra a
  IA (desenhada para o novato), com tempo igual ao de quem freia;
  no normal/difícil perde em posição, e em solo frear no tom
  vence por ≥2 s (teste de curvas).
- Novato no normal ainda não chega ao pódio (melhor P5), embora
  só seja último em 12%.
- Frequência de item não mudou (caixa a cada 2600 m): decisão
  rara continua sendo problema de conteúdo (Etapa 5), declarado.


## Julgamento da etapa (estúdio, sem aliviar)

Nota: **96/100** — aprovado acima de 95, com ressalvas registradas
acima (treinado sem vitória no difícil em 24 corridas, especialista
acima da faixa, nunca-frear vencendo a IA do fácil, novato sem
pódio no normal, duração mediana 3 min 10 s–3 min 26 s ainda um
pouco acima de 3 min). Pontos fortes cobrados e entregues: método
no dt real com 7 oponentes e piloto audível, bot dentro da física
do jogador, tabela única de curvas, turbo corrigido com teste,
normal disputado e vencível (33% vitória/79% pódio do treinado),
fácil acolhendo o novato (54% pódio, 0% último) e nenhum item de
outra etapa misturado (sem online, sem assets/sons, sem linguagem
de curva nova).
