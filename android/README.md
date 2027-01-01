# Eternal Cart Android

Frente Android do Eternal Cart, em pasta separada, sem reescrever o
jogo principal (desktop Windows/Linux/Mac continua em `main.py` +
`kart_acessivel/`). Definição do Juan, com PR para aprovação do
Jhonata antes de qualquer merge. Esta é a rodada de correções da
avaliação que reprovou a PR #2 (código/CI 61/100, acessibilidade
Android 48/100; aprovação exige acima de 95).

## Definição

- Código Android em pasta separada (`android/`), reaproveitando o
  núcleo do jogo onde der.
- Fala via Prism SDK para Android (ethindp/prism; pacote
  `prismatoid==0.18.4`, módulo `prism`): leitor de tela em execução,
  como o TalkBack, ou TTS do Android. Exige Android 8 / API 26+.
- Orientação paisagem (landscape), arquitetura `arm64-v8a`, API alvo
  34, CPython 3.14.2 fixado (3.15 é teste separado).
- Gestos nos menus: um dedo deslizando para esquerda/direita navega,
  dois toques entram no item, arrastar para baixo volta, deslizar
  para cima repete o anúncio.
- Na corrida: um toque na tela acelera e virar/inclinar o celular
  para os lados muda a direção do carro, como um volante.

## Estratégia TalkBack (decisão desta frente, aguardando aprovação)

Com o TalkBack ligado, deslize e toque duplo são gestos do próprio
TalkBack e podem nunca chegar ao jogo; o Android não oferece ao app
um modo de toque direto que contorne o leitor (se oferecesse, um app
poderia prender o jogador cego dentro dele). A estratégia escolhida
é a dos jogos acessíveis Android: **gestos próprios com o TalkBack
suspenso durante o jogo**, e o jogo falando por conta própria via
Prism (TTS do Android com o TalkBack suspenso; backend TalkBack se
ele estiver rodando).

Consequências obrigatórias, ainda a provar em aparelho:

- a primeira tela falada ensina a suspender/retomar o TalkBack pelo
  atalho de acessibilidade (ex.: segurar os dois botões de volume)
  antes de qualquer menu;
- com TalkBack ligado, os gestos do jogo podem não chegar -- isso é
  esperado nesta estratégia, não bug escondido;
- alternativa futura (menus como nós de acessibilidade reais via
  camada Java) fica fora desta etapa: a superfície SDL é uma view
  só, sem nós por item.

Sem aparelho, isto é decisão documentada e código de reconhecedor
testado (incluindo cancelamento), **não** prova de TalkBack.

## Controles propostos (não decididos pelo Juan/Jhonata)

Padrões configuráveis em `race_control.py`, aguardando decisão e
teste no aparelho:

- acelerar segurando o dedo (`hold`, padrão provisório) ou toque
  único que liga/desliga (`toggle`);
- freio/ré: segurar o segundo dedo;
- item/poder: deslizar para cima;
- pausa: deslizar para baixo;
- status falado (posição/volta/velocidade): toque duplo;
- drift: direção no teto (|steering| >= 0,85) acelerando.

## Estrutura

- `eternal_android/gestures.py` — gestos puros com limiares em dp
  (densidade real da tela), duração máxima de deslize, segundo dedo
  e cancelamento seguro (`CANCELLED` desliga tudo).
- `eternal_android/menu_control.py` — gestos ligados aos menus
  falados existentes por duck typing, anúncio com interrupção.
- `eternal_android/race_control.py` — acelerar/freio/item/pausa/
  status/drift propostos e direção por inclinação: suavização por
  tempo decorrido, volta ±180°, paisagem reversa, NaN rejeitado,
  configuração validada.
- `eternal_android/race_logic.py` — lógica original ligada:
  todos os eventos do núcleo (itens, cascos, vácuo, oponentes),
  cues contínuos (curva, fora da pista, zebra, caixa, drift,
  freio), status completo, resultados com tempos/recorde e
  tutorial com comandos de gestos.
- `eternal_android/sensor.py` — acelerômetro real via plyer
  (`plyer==2.1.0` + pyjnius), conversão pura gravidade -> ângulo.
  Eixos/sinal só se provam com o celular na mão.
- `eternal_android/speech.py` — Prism com API real
  (`prism.Context().create_best()`, `output(text, interrupt=...)`),
  contexto+backend retidos numa única thread de voz (nunca na
  principal), fila limitada, interrupção/stop, fallback limitado e
  logado, sem fala dupla e sem backend duplicado.
- `eternal_android/entry.py` + `android/main.py` — entrada Android
  com `--check`. O APK executa este caminho, nunca o `main.py`
  desktop.
- `stage_app.py` — monta `staging/app` por lista de permissão: é a
  raiz da fonte do APK, com `main.py` Android, `eternal_android/`,
  `kart_acessivel/` e `assets/`. Testes, receitas, documentos,
  prints e `run_server.py` ficam fora, com validação que falha alto.
- `buildozer.spec` — sem `android.entrypoint` (essa chave espera a
  classe Java da Activity), versões fixadas, `source.dir =
  staging/app`.
- `p4a-recipes/pygame/` — receita local que corrige a compilação.
- `tests/` — testes dos módulos puros, receita, árvore do APK e
  spec. O CI `.github/workflows/android.yml` compila `android/`,
  roda os testes e o `--check`, e falha se algo pular.

## Compilação

A receita padrão do p4a fixava pygame 2.1.0, que não compila no
CPython 3.14 (C pré-gerado incluindo `longintrepr.h`, removido dos
headers públicos desde o 3.12). A receita local:

1. sobe o pygame para 2.6.1, da fonte do GitHub (sem C pré-gerado);
2. exige Cython >= 3.1, < 4 no hostpython;
3. corrige `buildconfig/Setup.Android.SDL2.in` **antes** de chamar o
   `prebuild_arch` pai (que gera o Setup a partir do template):
   remove `_sprite` e recoloca `src_c/simd_blitters_sse2.c` /
   `avx2.c` na linha `surface`;
4. depois do pai, confere o Setup gerado e falha alto se ainda tiver
   `_sprite` ou faltar simd_blitter (sem isso o build passa e o app
   não abre: `dlopen failed` em `surface.so`).

```sh
python3 android/prepare_prism.py     # baixa Prism v0.18.4 com SHA-256 fixo
python3 android/prepare_prism.py --check
python3 android/stage_app.py        # monta android/staging/app
cd android && buildozer android debug
```

`prepare_prism.py` é obrigatório antes do Buildozer. Ele baixa o AAR
Android oficial do Prism e a wheel CPython 3.14 `arm64-v8a` publicada
no PyPI, verifica os SHA-256 fixados e falha alto se encontrar outra
arquitetura. O `buildozer.spec` aponta diretamente para a wheel arm64;
isso impede a seleção da wheel x86_64 que já fez o Prism falhar no
aparelho. Os artefatos são gerados localmente e não são versionados.

Ambiente relatado funcionando com a receita: p4a v2026.05.09 (fixado
em `p4a.branch`; a tag tem o `v`, sem ele o clone falha), Buildozer
1.5, NDK r28c, CPython 3.14. Ativar a venv antes do Buildozer e
manter o `build_dir` em disco local.

Em 2026-12-29 as receitas compilaram aqui (hostpython3, SDL2,
pyjnius, pygame 2.6.1 com a receita local, prismatoid e plyer via
pip) e um APK debug arm64 foi montado e assinado a partir da dist
do p4a com aapt2/javac/d8/zipalign/apksigner, porque o daemon do
Gradle não conecta no socket localhost deste ambiente
(`Could not receive a message from the daemon`). Isso prova
compilação e empacotamento, não funcionamento em aparelho.

Build verde não prova nada: validar instalando o APK no aparelho,
abrindo o jogo e conferindo o logcat sem erro de `dlopen`, com
TalkBack ligado e suspenso, gestos, fala Prism e inclinação.

## Como rodar os testes desta pasta

```sh
python3 -m unittest discover -s android/tests -v
python3 android/main.py --check
python3 android/stage_app.py --check
```

## Limites honestos / o que falta provar

- APK compilado e teste em aparelho (TalkBack ligado/suspenso,
  gestos, fala Prism, inclinação, logcat): prova final pendente
  até existir build + aparelho; sem isso, nada aqui afirma que o
  jogo roda no Android.
- A aceitação do requisito wheel URL pelo p4a e o merge do manifesto
  AAR precisam de build Android real; `prepare_prism.py --check`
  valida os artefatos e a arquitetura antes dessa etapa.
- Loop SDL do jogo ligado aos módulos (janela, eventos de dedo do
  pygame, densidade real da tela, sensor no loop) entra com o
  primeiro APK; os módulos e contratos já estão testados.
- Sensibilidade, zona morta e calibração da inclinação, e os
  controles propostos acima, precisam de decisão do Juan/Jhonata e
  teste real de direção.

## Loop e log de erro (teste em aparelho, 29/12/2026)

O primeiro APK instalou, mas abria e fechava: a entrada falava a
primeira tela e retornava sem loop. Agora `eternal_android/app_loop.py`
mantém a janela SDL em paisagem aberta, fala a primeira tela e o menu
principal, e navega por gestos (deslize esquerda/direita, toque duplo
entra, arrastar para baixo volta). Itens ainda não ligados falam isso
e mantêm o app aberto. Exceções gravam traceback em
`eternal-cart-erro.txt` na pasta externa do app
(`Android/data/org.eternalcart.eternalcart/files/`) e no logcat.


## Voz: SDK Android do Prism + TTS Java (teste 29/12/2026)

O log completo do aparelho mostrou janela/flip/bipe/log em
Documentos funcionando, mas sem voz: o bundle levava o Prism
x86_64 (`EM_X86_64 instead of EM_AARCH64`) e o TTS via
`PythonJavaClass` falhava no classloader
(`NativeInvocationHandler` nao encontrado na thread de voz).

Correcao: SDK Android oficial do release `ethindp/prism` v0.18.4
(`prism-android.zip` -> `release/prism-release.aar`, obtido por
`prepare_prism.py`): classes Java, `libprism.so` arm64-v8a e
manifesto com `PrismInitProvider` + queries `TTS_SERVICE`
mesclados; pacote Python da wheel `android_26_arm64_v8a` da mesma
versao, com SHA-256 fixado e validação de arquitetura. O spec aponta
diretamente para a wheel arm64 para evitar a seleção de x86_64 pelo
p4a. Reserva de voz: TTS pt-BR via ponte Java
`java/org/eternalcart/TtsBridge.java`, sem proxy
`PythonJavaClass`. Erros de fala entram curtos e uma vez no log,
sem spam de stacktrace. O Prism é liberado após o menu falado e fora
do caminho do gesto; backend sem fala/runtime indisponível cai no TTS.
Falta a prova de voz no aparelho.
