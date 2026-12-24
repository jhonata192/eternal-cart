#!/usr/bin/env python3
"""Sobe o servidor online do jogo de kart acessível.

Uso:
    python3 run_server.py                 # porta padrão 8765, todas as redes
    python3 run_server.py --port 9000     # outra porta
    python3 run_server.py --host 127.0.0.1  # só neste computador (teste)

Pare com Ctrl+C. Veja PROTOCOLO.md para o formato das mensagens.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys

# Garante que o pacote kart_acessivel (ao lado deste arquivo) seja encontrado
# mesmo se o servidor for chamado de outra pasta.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kart_acessivel.server import DEFAULT_HOST, DEFAULT_PORT, KartServer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Servidor online do jogo de kart acessível.")
    parser.add_argument(
        "--host", default=DEFAULT_HOST,
        help="endereço para ouvir conexões (padrão: %(default)s, ou seja, "
             "todas as redes; use 127.0.0.1 para testar só neste "
             "computador)")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT,
        help="porta TCP do servidor (padrão: %(default)s)")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port deve estar entre 0 e 65535.")

    # Ctrl+C sempre encerra, mesmo se o processo herdou SIGINT ignorado
    # (por exemplo, ao ser lançado em segundo plano pelo shell).
    signal.signal(signal.SIGINT, signal.default_int_handler)
    # Instruções aparecem na hora, mesmo com a saída redirecionada.
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(message)s",
                        datefmt="%H:%M:%S")

    server = KartServer(host=args.host, port=args.port)
    try:
        server.start()
    except OSError as exc:
        print(f"Não foi possível abrir a porta {args.port}: {exc}")
        print("Talvez já exista um servidor rodando nela. "
              "Tente outra porta, por exemplo: --port 8766")
        return 1

    print("Servidor do jogo de kart acessível no ar!")
    print(f"Endereço: {server.host}   Porta: {server.port}")
    print()
    print("Como jogar online:")
    print("1. Deixe este servidor rodando neste computador.")
    print("2. No jogo, um jogador cria a sala e recebe um código de "
          "4 letras.")
    print("3. Os outros jogadores entram com esse código, informando o "
          "endereço")
    print("   deste computador (na mesma rede, o IP local dele; pela "
          "internet,")
    print(f"   o IP público, com a porta {server.port} liberada/redirecionada "
          "no roteador")
    print("   e no firewall).")
    print("4. O anfitrião (quem criou a sala) inicia a corrida. "
          "Também dá para")
    print("   treinar sozinho: crie a sala e inicie sem esperar ninguém.")
    print()
    print("Pressione Ctrl+C para encerrar o servidor.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    print("Servidor encerrado. Até a próxima corrida!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
