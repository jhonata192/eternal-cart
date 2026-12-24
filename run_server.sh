#!/bin/sh
# Sobe o servidor online do jogo de kart acessivel (Linux/macOS).
# Uso: ./run_server.sh [--host ENDERECO] [--port PORTA]
# Pare com Ctrl+C. Prefere o Python do ambiente virtual (.venv), se houver.
set -e
cd "$(dirname "$0")"
echo "Iniciando o servidor do jogo de kart acessivel..."
if [ -x ".venv/bin/python" ]; then
    exec ".venv/bin/python" run_server.py "$@"
fi
exec python3 run_server.py "$@"
