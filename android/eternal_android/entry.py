"""Ponto de entrada Android, sem quebrar o jogo desktop.

Nesta primeira etapa ele só monta as peças puras (gestos, menu,
corrida e fala Prism com fallback) e oferece --check para conferir a
configuração sem aparelho. A ligação com a janela SDL/pygame, os
sensores de inclinação e o loop do jogo entram na etapa seguinte,
depois do primeiro build de APK e do teste com TalkBack no aparelho.

Nada aqui é importado pelo main.py desktop.
"""

from __future__ import annotations

import argparse
import os
import sys

# No APK, o código do jogo (kart_acessivel/) e esta pasta android/
# viajam juntos; garantir os dois no caminho de importação.
_HERE = os.path.dirname(os.path.abspath(__file__))
_ANDROID_DIR = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_ANDROID_DIR)
for _path in (_ANDROID_DIR, _REPO_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from eternal_android.gestures import GestureRecognizer  # noqa: E402
from eternal_android.race_control import RaceController  # noqa: E402
from eternal_android.speech import AndroidSpeech  # noqa: E402


def build_components() -> dict:
    speech = AndroidSpeech()
    return {
        "speech": speech,
        "gestures": GestureRecognizer(),
        "race": RaceController(),
        "orientation": "landscape",
        "min_android_api": 26,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="eternal-cart-android")
    parser.add_argument(
        "--check",
        action="store_true",
        help="monta os componentes e mostra a configuração, sem abrir janela",
    )
    args = parser.parse_args(argv)
    components = build_components()
    if args.check:
        speech = components["speech"]
        print("Eternal Cart Android: componentes montados")
        print(f"orientação: {components['orientation']}")
        print(f"API mínima do Android: {components['min_android_api']}")
        print(f"fala: {speech.backend_name} (Prism tentado na abertura do app)")
        print(
            "acelerar: modo "
            f"{components['race'].config.accelerate_mode} (pendente de decisão)"
        )
        return 0
    print(
        "Eternal Cart Android: etapa inicial. "
        "Use --check; o loop do jogo entra após o primeiro APK testado.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
