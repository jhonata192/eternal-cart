# Eternal Cart Android

Frente Android do Eternal Cart, em pasta separada, sem reescrever o
jogo principal (desktop Windows/Linux/Mac continua em `main.py` +
`kart_acessivel/`). Definição do Juan, com PR para aprovação do
Jhonata antes de qualquer merge.

## Definição

- Código Android em pasta separada (`android/`), reaproveitando o
  núcleo do jogo onde der.
- Fala via Prism SDK para Android (ethindp/prism): leitor de tela em
  execução, como o TalkBack, ou TTS do Android. Exige Android 8 /
  API 26 ou superior.
- Orientação paisagem (landscape).
- Gestos nos menus: um dedo deslizando para esquerda/direita navega,
  dois toques entram no item, arrastar para baixo volta.
- Na corrida: um toque na tela acelera e virar/inclinar o celular
  para os lados muda a direção do carro, como um volante.

## Estrutura desta etapa

- `eternal_android/gestures.py` — reconhecimento de gestos puro,
  testável sem aparelho (deslize, toque, toque duplo, arrastar para
  baixo). Só o primeiro dedo conta.
- `eternal_android/menu_control.py` — liga os gestos aos menus
  falados existentes (`kart_acessivel/menus.py`, por duck typing:
  `move`, `current`, `announcement`), falando cada item ao navegar.
- `eternal_android/race_control.py` — acelerar por toque
  (configurável) e direção por inclinação com zona morta, teto,
  suavização e calibração da posição neutra.
- `eternal_android/speech.py` — camada de fala Prism com fallback.
  A inicialização roda fora da thread principal (na principal ela
  espera um callback e trava até o timeout) e, sem Prism, o jogo
  continua abrindo com o fallback. Nunca dois caminhos falando
  juntos.
- `eternal_android/entry.py` + `android/main.py` — ponto de entrada
  Android. Nesta etapa monta os componentes e oferece `--check`; o
  loop do jogo entra depois do primeiro APK testado. Nada aqui é
  importado pelo `main.py` desktop.
- `buildozer.spec` — empacotamento com python-for-android/Buildozer,
  paisagem, API mínima 26 e receita local do pygame.
- `p4a-recipes/pygame/` — receita local que corrige a compilação.
- `tests/` — testes dos módulos puros, só com a biblioteca padrão.

## Compilação (o que já foi pesquisado)

A receita padrão do p4a fixava pygame 2.1.0, que não compila no
CPython 3.14 (C pré-gerado incluindo `longintrepr.h`, removido dos
headers públicos desde o 3.12). A receita local desta pasta:

1. sobe o pygame para 2.6.1, da fonte do GitHub (sem C pré-gerado);
2. exige Cython >= 3.1 no hostpython;
3. remove `_sprite.pyx` e a linha dele de
   `buildconfig/Setup.Android.SDL2.in`;
4. recoloca `src_c/simd_blitters_sse2.c` e
   `src_c/simd_blitters_avx2.c` na linha do módulo `surface` do
   mesmo template (sem isso o build passa e o app não abre).

Ambiente relatado funcionando: p4a 2026.05.09, Buildozer 1.5,
NDK r28c, CPython 3.14. Ativar a venv antes do Buildozer e manter o
`build_dir` em disco local. Python 3.15 é teste separado, não caminho
de release; pygame-ce tem wheels desktop para 3.14/3.15, mas no
Android continua precisando de receita p4a própria.

Build verde não prova nada: validar instalando o APK no aparelho,
abrindo o jogo e conferindo o logcat sem erro de `dlopen`.

## Como rodar os testes desta pasta

```sh
python3 -m unittest discover -s android/tests -v
python3 android/main.py --check
```

## Pendências (não decididas, não inventar como decisão)

- Acelerar segurando o dedo ou toque único que liga/desliga? Hoje o
  padrão provisório é segurar (`accelerate_mode = "hold"`),
  configurável em `race_control.py`.
- Gestos de freio/ré, item/poder e pausa.
- Gestos com TalkBack ligado: o leitor pode capturar deslize e
  toque duplo antes do jogo. Testar no aparelho desde o primeiro
  protótipo.
- Sensibilidade, zona morta e calibração da inclinação com teste
  real de direção.
- Vendorizar o arquivo de biblioteca do Prism para Android
  (manifesto mesclado preservado) e ligar no `buildozer.spec`;
  até lá vale o fallback de fala.
- Confirmar no primeiro build como o `android/main.py` vira a
  entrada do APK com a fonte na raiz do repositório, e o tamanho
  final do APK com assets.
- Ligar janela SDL/pygame, sensores de inclinação e o loop do jogo
  aos módulos puros, sem tocar na Etapa 5C nem nos pontos 3, 7 e 8.
