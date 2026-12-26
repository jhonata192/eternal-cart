#!/usr/bin/env python3
"""Sobe o servidor online do jogo de kart acessível.

Uso:
    python3 run_server.py                 # porta padrão 8765, todas as redes
    python3 run_server.py --port 9000     # outra porta
    python3 run_server.py --host 127.0.0.1  # só neste computador (teste)
    python3 run_server.py --dnf-timeout 30  # prazo menor após o 1º terminar

O servidor escuta em IPv4 (endereços IPv6 não são aceitos). Pare com
Ctrl+C. Veja PROTOCOLO.md para o formato das mensagens.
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

from kart_acessivel.server import (
    DEFAULT_DNF_TIMEOUT,
    DEFAULT_HOST,
    DEFAULT_PORT,
    PUBLIC_SERVER_PLACEHOLDER,
    KartServer,
)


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
    parser.add_argument(
        "--dnf-timeout", type=float, default=DEFAULT_DNF_TIMEOUT,
        help="segundos que os demais jogadores têm para terminar depois "
             "que o primeiro chega; quem não terminar é DNF e a corrida "
             "encerra (padrão: %(default)s; 0 desliga o prazo)")
    parser.add_argument(
        "--max-connections", type=int, default=None,
        help="máximo de conexões simultâneas (padrão do servidor: 64)")
    parser.add_argument(
        "--max-rooms", type=int, default=None,
        help="máximo de salas simultâneas (padrão do servidor: 32)")
    parser.add_argument(
        "--max-connections-per-ip", type=int, default=None,
        help="máximo de conexões simultâneas por IP "
             "(padrão do servidor: 24; um IP não ocupa tudo)")
    parser.add_argument(
        "--max-rooms-per-ip", type=int, default=None,
        help="máximo de salas vivas por IP responsável (criador; "
             "se ele sair, quem ficou de admin) "
             "(padrão do servidor: 4)")
    parser.add_argument(
        "--room-idle-timeout", type=float, default=None,
        help="segundos sem atividade da sala no lobby/finished até "
             "encerrar com aviso (padrão do servidor: 3600; "
             "0 desliga)")
    parser.add_argument(
        "--race-timeout", type=float, default=None,
        help="duração máxima de uma corrida em segundos; quem não "
             "terminar é DNF (padrão do servidor: 3600; 0 desliga)")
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

    limites = {}
    if args.max_connections is not None:
        limites["max_connections"] = args.max_connections
    if args.max_rooms is not None:
        limites["max_rooms"] = args.max_rooms
    if args.max_connections_per_ip is not None:
        limites["max_connections_per_ip"] = args.max_connections_per_ip
    if args.max_rooms_per_ip is not None:
        limites["max_rooms_per_ip"] = args.max_rooms_per_ip
    if args.room_idle_timeout is not None:
        limites["room_idle_timeout"] = args.room_idle_timeout
    if args.race_timeout is not None:
        limites["race_timeout"] = args.race_timeout
    server = KartServer(host=args.host, port=args.port,
                        dnf_timeout=args.dnf_timeout, **limites)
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
    print("Como funciona o multiplayer neste servidor:")
    print("1. Deixe este servidor rodando (ele é o servidor fixo que o")
    print("   cliente futuro vai trazer embutido, sem o jogador digitar")
    print("   IP nem código; placeholder atual:",
          PUBLIC_SERVER_PLACEHOLDER + ").")
    print("2. 'Jogar online' lista as partidas públicas (list_rooms).")
    print("3. Sala em espera: entra como jogador no lobby, aguardando")
    print("   o admin (quem criou a sala) iniciar. Corrida em andamento")
    print("   ou jogadores lotados: entra como espectador na fila,")
    print("   alternando o piloto assistido, e vira jogador quando")
    print("   abrir vaga (ordem da fila, sem fura-fila).")
    print("4. Criar sala própria: quem cria é o admin e só ele inicia.")
    print("   Também dá para treinar sozinho: crie e inicie sem esperar.")
    print()
    print("Avisos: o endereço é IPv4 (IPv6 não é aceito); a dificuldade")
    print("escolhida na sala não tem efeito na corrida online (não há")
    print("pilotos do computador).")
    if args.dnf_timeout and args.dnf_timeout > 0:
        print("Depois que o primeiro jogador terminar, os demais têm")
        print(f"{args.dnf_timeout:g} segundos para terminar, senão a "
              "corrida")
        print("encerra com DNF para quem ficar para trás.")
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
