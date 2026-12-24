#!/bin/sh
# Sobe o servidor online do jogo de kart acessível (Linux/macOS).
# Uso: ./run_server.sh [--host ENDERECO] [--port PORTA]
# Pare com Ctrl+C.
set -e
cd "$(dirname "$0")"
echo "Iniciando o servidor do jogo de kart acessível..."
exec python3 run_server.py "$@"
