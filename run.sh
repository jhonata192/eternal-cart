#!/usr/bin/env bash
# Eternal Cart - inicia o cliente no Linux/macOS.
# Uso: ./run.sh [argumentos opcionais repassados ao main.py]

# Vai para a pasta deste script, para funcionar de qualquer diretorio.
cd "$(dirname "$0")" || exit 1

# Prefere o Python do ambiente virtual criado pelo install.sh.
if [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
else
    echo "Erro: Python 3 nao encontrado neste computador."
    echo "Instale o Python 3.10 ou mais novo e depois rode: ./install.sh"
    exit 1
fi

# Confere se o pygame esta disponivel antes de abrir o jogo.
if ! "$PYTHON" -c "import pygame" >/dev/null 2>&1; then
    echo "Erro: a biblioteca pygame nao esta instalada."
    echo "Rode o instalador primeiro: ./install.sh"
    echo "Depois inicie o jogo com: ./run.sh"
    exit 1
fi

if [ ! -f "main.py" ]; then
    echo "Erro: arquivo main.py nao encontrado nesta pasta."
    echo "Confira se voce esta na pasta completa do Eternal Cart."
    exit 1
fi

echo "Iniciando o Eternal Cart..."
exec "$PYTHON" main.py "$@"
