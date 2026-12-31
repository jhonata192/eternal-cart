#!/usr/bin/env python3
"""Entrada que o python-for-android executa dentro do APK.

O p4a executa ``main.py`` da raiz da fonte do APK. A árvore montada
por ``android/stage_app.py`` coloca ESTE arquivo como esse main.py --
nunca o main.py desktop da raiz do repositório. Não há
``android.entrypoint`` no spec: aquela chave espera a classe Java da
Activity (org.kivy.android.PythonActivity), não um módulo Python.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# No repositório, eternal_android/ mora ao lado deste arquivo; na
# árvore do APK também. O pai entra para kart_acessivel/ no dev.
_PARENT = os.path.dirname(_HERE)
if _PARENT not in sys.path:
    sys.path.insert(0, _PARENT)

from eternal_android.entry import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
