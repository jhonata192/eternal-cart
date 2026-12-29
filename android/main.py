#!/usr/bin/env python3
"""Entrada que o python-for-android executa dentro do APK.

Fica em android/main.py para a frente Android viver em pasta separada,
sem tocar no main.py desktop da raiz. No empacotamento, o buildozer
aponta a fonte para a raiz do repositório e este arquivo é o ponto de
partida Android (ver android/README.md).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from eternal_android.entry import main

if __name__ == "__main__":
    raise SystemExit(main())
