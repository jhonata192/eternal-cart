#!/usr/bin/env python3
"""Eternal Cart — ponto de entrada.

Corrida de kart gráfica 3D de verdade (Windows/Linux), desenhada só
com código — geometria, câmera perspectiva atrás do kart, iluminação
e névoa, com o desenho pseudo-3D antigo de reserva — e ao mesmo
tempo 100% jogável por áudio e teclado para pessoas
cegas. Na primeira abertura, o jogo pergunta — com a fala ativa — se
você quer as opções de acessibilidade (leitor de tela, voz e áudio
posicional); a escolha fica salva e pode ser mudada nas Configurações.
Uso:

    python main.py            abre o jogo
    python main.py --help     mostra esta ajuda
    python main.py --smoke    roda poucos frames e sai (teste rápido)
    python main.py --diagnostico-voz  testa cada caminho de voz falando
        uma frase numerada por backend, na ordem do jogo (Prism/leitor,
        spd-say/Orca, espeak-ng direto, pyttsx3), sem abrir o jogo;
        log em ~/.kart_acessivel/voz.log
    python main.py --voz espeak  força um backend de voz para a frente
        (espeak, spd ou prism); útil se um caminho estiver mudo
    python main.py --fullscreen  abre em tela cheia (F11 alterna no jogo)
    python main.py --render3d baixa   fixa a qualidade dos gráficos 3D
        (automatica, alta, media, baixa ou desligado; o padrão é a
        qualidade salva nas Configurações, automática na 1ª abertura)
"""

import argparse
import os
import sys

# Garante que o pacote kart_acessivel seja encontrado mesmo rodando
# de outra pasta (sem caminhos absolutos fixos no código).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PYGAME_HELP = """\
O Eternal Cart precisa da biblioteca pygame, que não foi encontrada.

Para instalar, abra um terminal e rode:

    pip install pygame

Se o comando pip não for reconhecido, tente:

    python -m pip install pygame

No Linux, dependendo da distribuição, também funciona:

    sudo apt install python3-pygame

Depois de instalar, rode o jogo de novo com:

    python main.py
"""


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="eternal-cart",
        description="Eternal Cart: corrida de kart gráfica 3D, "
                    "jogável com os olhos ou só por áudio e teclado. Na "
                    "primeira abertura ele pergunta se você quer a "
                    "acessibilidade (leitor de tela, voz e áudio "
                    "posicional). Setas/WASD dirigem, Espaço usa item, "
                    "Tab fala a posição, I fala o item, F3 repete a "
                    "última fala (mesmo com a acessibilidade desligada), "
                    "F4 cala a fala, F2 liga/desliga a acessibilidade, "
                    "P pausa, Escape volta. Nas Configurações há opções "
                    "de baixa visão: escala da interface/HUD, fonte "
                    "grande, alto contraste e reduzir movimento.")
    parser.add_argument(
        "--smoke", action="store_true",
        help="roda poucos frames (teste rápido, sem jogar) e sai")
    parser.add_argument(
        "--render3d", metavar="QUALIDADE",
        choices=["automatica", "alta", "media", "baixa", "desligado",
                 "auto", "high", "medium", "low", "off"],
        help="qualidade dos gráficos 3D nesta abertura: automatica "
             "(padrão, adapta ao desempenho), alta, media, baixa ou "
             "desligado (volta ao desenho antigo). Não muda o áudio "
             "nem a acessibilidade; nas Configurações a escolha "
             "fica salva")
    parser.add_argument(
        "--fullscreen", action="store_true",
        help="abre em tela cheia (F11 alterna dentro do jogo; "
             "F2 liga/desliga a acessibilidade)")
    parser.add_argument(
        "--diagnostico-voz", action="store_true",
        help="testa cada caminho de voz falando uma frase numerada "
             "por backend, na ordem do jogo (teste 1: Prism/leitor; "
             "teste 2: spd-say, a voz do Orca; teste 3: espeak-ng "
             "direto; teste 4: pyttsx3), sem abrir o jogo nem "
             "precisar de pygame. O resultado também fica em "
             "~/.kart_acessivel/voz.log")
    parser.add_argument(
        "--voz", metavar="BACKEND",
        choices=["espeak", "espeak-ng", "spd", "spd-say",
                 "speech-dispatcher", "prism", "orca", "nvda",
                 "pyttsx3"],
        help="força um backend de voz para a frente nesta abertura "
             "(espeak = espeak-ng direto, spd = speech-dispatcher/"
             "Orca, prism = leitor de tela). Se o backend não existir "
             "na máquina, ele é ignorado e a ordem normal vale")
    args = parser.parse_args(argv)

    if args.voz:
        os.environ["ETERNAL_CART_VOICE_BACKEND"] = args.voz

    if args.diagnostico_voz:
        # Antes de exigir pygame: o diagnóstico de voz tem de
        # funcionar justamente quando o jogo não fala/abre direito.
        try:
            from kart_acessivel.audio import diagnosticar_voz
        except ImportError as exc:
            print(f"Não foi possível carregar o diagnóstico: {exc}",
                  file=sys.stderr)
            return 2
        lines, ok = diagnosticar_voz()
        for line in lines:
            print(line, flush=True)
        return 0 if ok else 1

    try:
        import pygame  # noqa: F401
    except ImportError:
        print(PYGAME_HELP, file=sys.stderr)
        return 2

    if args.smoke:
        os.environ.setdefault("ETERNAL_CART_SMOKE", "1")
    if args.fullscreen:
        os.environ["ETERNAL_CART_FULLSCREEN"] = "1"
    if args.render3d:
        os.environ["ETERNAL_CART_RENDER3D_QUALITY"] = args.render3d

    try:
        from kart_acessivel.game import run
    except ImportError as exc:
        print(f"Não foi possível carregar o jogo: {exc}\n"
              "Confira se a pasta kart_acessivel está junto do main.py.",
              file=sys.stderr)
        return 2

    try:
        return run(smoke=args.smoke)
    except KeyboardInterrupt:
        print("\nJogo encerrado. Até logo!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
