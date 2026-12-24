"""Servidor online do jogo de kart acessível (somente biblioteca padrão).

Protocolo (resumo; ver PROTOCOLO.md na raiz do projeto para o texto completo)
------------------------------------------------------------------------------
Transporte: TCP sobre **IPv4** (endereços IPv6 não são aceitos), mensagens
JSON delimitadas por newline (``\\n``), UTF-8. Porta padrão: 8765. Cada
linha é um objeto JSON com o campo ``"type"``.

Versão do protocolo: o cliente atualizado envia ``{"type":"hello",
"version":1}`` ao conectar e recebe ``{"type":"hello_ack","version":1}``;
``create_room``/``join_room`` também carregam ``"version"``. Versão
incompatível recebe ``error`` claro e a conexão é encerrada. Cliente antigo,
sem ``hello`` e sem ``version``, continua aceito (é a mesma versão 1, só sem
o campo). A dificuldade (``difficulty``) é guardada e mostrada na sala, mas
**não tem efeito na corrida online** (não há pilotos do computador online).

Cliente -> servidor:
    {"type":"hello","version":1}
    {"type":"create_room","name":...,"track_index":0,
     "difficulty":"normal","laps":3,"version":1}
    {"type":"join_room","code":"ABCD","name":...,"version":1}
    {"type":"ready","ready":true|false}    (sem o campo = pronto)
    {"type":"start"}                       (somente o anfitrião)
    {"type":"input","steer":-1..1,"accelerate":bool,
     "brake":bool,"use_item":bool}         (reenvie periodicamente: sem
                                             input novo por 2 s o comando
                                             volta ao neutro)
    {"type":"leave"}
    {"type":"ping"}

Servidor -> cliente:
    {"type":"hello_ack","version":1}
    {"type":"room_created","code":...,"player_id":...,"is_host":true,
     "version":1,"room":{...}}
    {"type":"joined","code":...,"player_id":...,"is_host":false,
     "version":1,"room":{...}}
    {"type":"room_update","room":{code,track_index,difficulty,laps,state,
                                   host_id,players:[{id,name,ready,is_host}]}}
    {"type":"race_started","snapshot":{...}}   (snapshot traz track_index,
        laps e difficulty da sala, para o convidado usar a pista certa)
    {"type":"state","snapshot":{...},"events":[...]}   (~20x/s na corrida;
        events contém só os eventos do jogador que recebe + os globais)
    {"type":"race_finished","results":[{id,name,position,time,dnf}],
     "snapshot":{...},"dnf":[ids]}
    {"type":"error","message":...}
    {"type":"pong"}

Regras: salas com código de 4 letras maiúsculas, no máximo 8 jogadores;
a corrida só começa pelo anfitrião e com pelo menos 1 jogador (treino solo
online é permitido); entrar após o início é recusado; desconexão remove o
jogador (se o anfitrião sair, outro jogador vira anfitrião e todos recebem
``room_update``; sala vazia é apagada). Depois que o primeiro jogador
termina, os demais têm um prazo (60 s por padrão, ``dnf_timeout``) para
terminar; quem não terminar é classificado como DNF (``"dnf": true``,
``"time": null``) e a corrida é encerrada para todos, mesmo com jogador
parado/AFK. Inputs são validados/limitados e expiram; mensagens inválidas
geram ``error`` sem derrubar a conexão nem o servidor. Há limites básicos
para uso na internet: conexões simultâneas, salas, mensagens por segundo,
tentativas de entrada com código errado (por conexão e por IP, com espera),
ociosidade e tempo de envio por cliente (cliente lento é desconectado sem
travar o broadcast da sala).

Arquitetura: uma thread de leitura e uma de envio por cliente conectado
(fila de saída limitada: enviar nunca bloqueia quem faz broadcast) e,
durante a corrida, uma thread de tick por sala a 20 Hz com ``dt`` real
limitado. A simulação em si fica em ``kart_acessivel.race.OnlineRace`` e as
pistas em ``kart_acessivel.track.get_tracks()``; este módulo só cuida de
rede e salas.
"""

from __future__ import annotations

import json
import logging
import math
import random
import socket
import string
import threading
import time
import uuid
from collections import deque

try:  # Import relativo (uso normal, como pacote).
    from .race import OnlineRace
    from .track import get_tracks
except ImportError:  # pragma: no cover - execução direta do arquivo.
    from race import OnlineRace  # type: ignore[no-redef]
    from track import get_tracks  # type: ignore[no-redef]

__all__ = [
    "KartServer", "DEFAULT_HOST", "DEFAULT_PORT", "MAX_PLAYERS",
    "PROTOCOL_VERSION", "DEFAULT_DNF_TIMEOUT", "DEFAULT_INPUT_TIMEOUT",
    "DEFAULT_IDLE_TIMEOUT", "DEFAULT_SEND_TIMEOUT", "MAX_CONNECTIONS",
    "MAX_ROOMS", "MAX_MESSAGES_PER_SECOND",
]

log = logging.getLogger(__name__)

#: Versão atual do protocolo de rede (campo ``version`` do handshake).
PROTOCOL_VERSION = 1

DEFAULT_HOST = "0.0.0.0"  # IPv4: todas as redes locais.
DEFAULT_PORT = 8765
MAX_PLAYERS = 8
TICK_HZ = 20.0
MAX_DT = 0.1  # Limite do dt real de um tick (evita "teleporte" após travadas).
MAX_LINE_BYTES = 64 * 1024  # Tamanho máximo de uma mensagem do cliente.
MAX_NAME_LEN = 24
MIN_LAPS = 1
MAX_LAPS = 10

# Limites/tempos padrão (todos configuráveis no construtor de KartServer).
DEFAULT_DNF_TIMEOUT = 60.0   # s após o 1º terminar para encerrar com DNF.
DEFAULT_INPUT_TIMEOUT = 2.0  # s sem input novo -> comando neutro.
DEFAULT_IDLE_TIMEOUT = 180.0  # s sem nenhuma mensagem -> desconecta.
DEFAULT_SEND_TIMEOUT = 2.0   # s para enviar a um cliente antes de cortá-lo.
MAX_CONNECTIONS = 64         # conexões TCP simultâneas.
MAX_ROOMS = 32               # salas simultâneas.
MAX_MESSAGES_PER_SECOND = 120  # por conexão (input a 20 Hz cabe folgado).
JOIN_FAILURE_LIMIT = 5       # códigos errados por conexão na janela...
JOIN_IP_FAILURE_LIMIT = 20   # ...e por IP (somando as conexões dele)...
JOIN_FAILURE_WINDOW = 60.0   # ...nesta janela, em segundos; depois, espera.
MAX_OUTBOX_MESSAGES = 256    # fila de saída por cliente (cliente lento cai).

# Dificuldades aceitas (com/sem acento e em inglês), normalizadas.
_DIFFICULTIES = {
    "facil": "facil",
    "fácil": "facil",
    "easy": "facil",
    "normal": "normal",
    "medio": "normal",
    "médio": "normal",
    "medium": "normal",
    "dificil": "dificil",
    "difícil": "dificil",
    "hard": "dificil",
}

_NEUTRAL_INPUT = {
    "steer": 0.0,
    "accelerate": False,
    "brake": False,
    "use_item": False,
}


def _clean_name(raw: object) -> str:
    """Nome de jogador seguro: texto, sem controles, com tamanho limitado."""
    if not isinstance(raw, str):
        return "Jogador"
    name = "".join(ch for ch in raw if ch.isprintable()).strip()
    name = " ".join(name.split())[:MAX_NAME_LEN].strip()
    return name or "Jogador"


def _clean_bool(raw: object) -> bool:
    return bool(raw) if isinstance(raw, (bool, int)) else False


def _clean_steer(raw: object) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0.0
    value = float(raw)
    if not math.isfinite(value):  # NaN / infinito viram neutro.
        return 0.0
    return max(-1.0, min(1.0, value))


def _jsonable(value: object) -> object:
    """Garante que snapshot/eventos vindos da corrida possam virar JSON."""
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        pass
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _version_ok(raw: object) -> bool:
    """``True`` se ``raw`` é exatamente a versão atual do protocolo."""
    return (isinstance(raw, int) and not isinstance(raw, bool)
            and raw == PROTOCOL_VERSION)


def _version_error(raw: object) -> str:
    return (f"Versão do protocolo incompatível: este servidor usa a "
            f"versão {PROTOCOL_VERSION} e o cliente informou {raw!r}. "
            "Atualize o jogo (ou o servidor) para a mesma versão e "
            "tente de novo.")


class _Client:
    """Uma conexão TCP de um jogador (pode estar fora de qualquer sala).

    O envio passa por uma fila limitada drenada por uma thread própria:
    :meth:`send` só enfileira e volta na hora, então um cliente lento ou
    travado nunca bloqueia o broadcast/tick da sala. Se a fila encher ou o
    envio estourar ``send_timeout``, o cliente é desconectado.
    """

    __slots__ = ("sock", "addr", "player_id", "name", "room", "ready",
                 "input", "alive", "protocol_version", "last_seen",
                 "last_input_at", "msg_times", "join_failures",
                 "flush_closing", "_outbox", "_out_cond", "_closed",
                 "_sender_thread", "_last_rate_error_at")

    def __init__(self, sock: socket.socket, addr,
                 send_timeout: float = DEFAULT_SEND_TIMEOUT) -> None:
        self.sock = sock
        self.addr = addr
        self.player_id: str | None = None
        self.name = "Jogador"
        self.room: _Room | None = None
        self.ready = False
        self.input = dict(_NEUTRAL_INPUT)
        self.alive = True
        self.protocol_version: int | None = None  # None = cliente antigo.
        now = time.monotonic()
        self.last_seen = now       # última mensagem/chunk recebido.
        self.last_input_at = now   # último input recebido.
        self.msg_times: deque[float] = deque()       # p/ limite de taxa.
        self.join_failures: deque[float] = deque()   # p/ limite de join.
        self.flush_closing = False  # fechar depois de enviar o erro final.
        self._outbox: deque[bytes | None] = deque()
        self._out_cond = threading.Condition()
        self._closed = False
        self._last_rate_error_at = 0.0
        try:
            # Vale para recv (acorda p/ checar ociosidade) e sendall
            # (cliente que não lê é cortado em vez de travar a sala).
            sock.settimeout(max(0.1, float(send_timeout)))
        except (OSError, ValueError):
            pass
        self._sender_thread = threading.Thread(
            target=self._sender_loop, name=f"kart-send-{addr}", daemon=True)
        self._sender_thread.start()

    # -- envio -------------------------------------------------------------

    def send(self, message: dict) -> bool:
        """Enfileira a mensagem para envio; nunca bloqueia quem chama."""
        data = (json.dumps(_jsonable(message), ensure_ascii=False)
                + "\n").encode("utf-8")
        drop = False
        with self._out_cond:
            if self._closed or self.flush_closing or not self.alive:
                return False
            if len(self._outbox) >= MAX_OUTBOX_MESSAGES:
                # Cliente lento demais: corta ele, não a sala inteira.
                self._closed = True
                self.alive = False
                self._out_cond.notify_all()
                drop = True
            else:
                self._outbox.append(data)
                self._out_cond.notify()
                return True
        if drop:
            log.info("Cliente %s desconectado: lento demais para receber.",
                     self.addr)
            self._shutdown_socket()
        return False

    def send_error(self, text: str) -> bool:
        return self.send({"type": "error", "message": text})

    def send_and_close(self, message: dict) -> bool:
        """Envia uma última mensagem (ex.: erro de versão) e fecha depois.

        A thread de envio fecha o socket ao esvaziar a fila, então o erro
        chega ao cliente antes da desconexão.
        """
        data = (json.dumps(_jsonable(message), ensure_ascii=False)
                + "\n").encode("utf-8")
        with self._out_cond:
            if self._closed:
                return False
            if len(self._outbox) >= MAX_OUTBOX_MESSAGES:
                self._closed = True
                self.alive = False
                self._out_cond.notify_all()
                drop = True
            else:
                self._outbox.append(data)
                self._outbox.append(None)  # sentinela: fechar após enviar.
                self.flush_closing = True
                self._out_cond.notify()
                return True
        if drop:
            self._shutdown_socket()
        return False

    def _sender_loop(self) -> None:
        try:
            while True:
                with self._out_cond:
                    while not self._outbox and not self._closed:
                        self._out_cond.wait()
                    if self._closed:
                        return
                    item = self._outbox.popleft()
                if item is None:  # fim do send_and_close
                    return
                try:
                    self.sock.sendall(item)
                except OSError:
                    return  # timeout/queda: corta só este cliente.
        finally:
            with self._out_cond:
                self._closed = True
                self.alive = False
                self._out_cond.notify_all()
            self._shutdown_socket()  # acorda a thread de leitura.

    def _shutdown_socket(self) -> None:
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def close(self, force: bool = False) -> None:
        """Fecha a conexão. Sem ``force``, respeita um erro final pendente
        de envio (``send_and_close``); com ``force``, fecha já."""
        with self._out_cond:
            if self.flush_closing and not force:
                self._out_cond.notify_all()
                return  # a thread de envio fecha após entregar o erro.
            self._closed = True
            self.alive = False
            self._out_cond.notify_all()
        self._shutdown_socket()


class _Room:
    """Sala de espera/corrida. ``lock`` protege todos os campos mutáveis."""

    __slots__ = ("code", "track_index", "difficulty", "laps", "state",
                 "players", "host_id", "race", "lock", "tick_thread",
                 "closed", "finish_times", "finish_deadline", "dnf_ids")

    def __init__(self, code: str, track_index: int, difficulty: str,
                 laps: int) -> None:
        self.code = code
        self.track_index = track_index
        self.difficulty = difficulty
        self.laps = laps
        self.state = "lobby"  # lobby -> racing -> finished (-> racing...)
        self.players: list[_Client] = []  # ordem de entrada
        self.host_id: str | None = None
        self.race: OnlineRace | None = None
        self.lock = threading.Lock()
        self.tick_thread: threading.Thread | None = None
        self.closed = False
        # player_id -> tempo de chegada (o snapshot não traz esse dado).
        self.finish_times: dict[str, float] = {}
        # Prazo (monotonic) p/ os restantes terminarem após o 1º chegar.
        self.finish_deadline: float | None = None
        self.dnf_ids: set[str] = set()  # quem foi cortado pelo prazo.

    def info(self) -> dict:
        """Dicionário público da sala (chamar com ``lock`` adquirido)."""
        return {
            "code": self.code,
            "track_index": self.track_index,
            "difficulty": self.difficulty,
            "laps": self.laps,
            "state": self.state,
            "host_id": self.host_id,
            "players": [
                {
                    "id": p.player_id,
                    "name": p.name,
                    "ready": p.ready,
                    "is_host": p.player_id == self.host_id,
                }
                for p in self.players
            ],
        }


class KartServer:
    """Servidor TCP (IPv4) de salas/corridas. ``start()`` não bloqueia.

    Exemplo (testes podem usar ``port=0`` e ler a porta real em ``.port``)::

        server = KartServer(host="127.0.0.1", port=0)
        server.start()
        print(server.host, server.port)
        ...
        server.stop()

    Limites e prazos (palavras-chave, todos opcionais): ``dnf_timeout``
    (segundos após o primeiro terminar até encerrar com DNF dos restantes;
    ``None``/0 desliga), ``input_timeout`` (segundos sem input novo até o
    comando virar neutro), ``idle_timeout`` (segundos sem nenhuma mensagem
    até desconectar; ``None``/0 desliga), ``send_timeout`` (segundos para
    enviar a um cliente antes de cortá-lo), ``max_connections``,
    ``max_rooms``, ``max_messages_per_second`` (por conexão),
    ``join_failure_limit``/``join_ip_failure_limit`` (tentativas de entrar
    com código errado por conexão/IP) e ``join_failure_window`` (janela,
    em segundos, dessas tentativas; estourado o limite, é preciso esperar
    a janela passar).
    """

    def __init__(self, host: str = DEFAULT_HOST,
                 port: int = DEFAULT_PORT, *,
                 dnf_timeout: float | None = DEFAULT_DNF_TIMEOUT,
                 input_timeout: float | None = DEFAULT_INPUT_TIMEOUT,
                 idle_timeout: float | None = DEFAULT_IDLE_TIMEOUT,
                 send_timeout: float = DEFAULT_SEND_TIMEOUT,
                 max_connections: int = MAX_CONNECTIONS,
                 max_rooms: int = MAX_ROOMS,
                 max_messages_per_second: int = MAX_MESSAGES_PER_SECOND,
                 join_failure_limit: int = JOIN_FAILURE_LIMIT,
                 join_ip_failure_limit: int = JOIN_IP_FAILURE_LIMIT,
                 join_failure_window: float = JOIN_FAILURE_WINDOW) -> None:
        self.host = host
        self.port = int(port)
        self.dnf_timeout = (float(dnf_timeout)
                            if dnf_timeout and float(dnf_timeout) > 0
                            else None)
        self.input_timeout = (float(input_timeout)
                              if input_timeout and float(input_timeout) > 0
                              else None)
        self.idle_timeout = (float(idle_timeout)
                             if idle_timeout and float(idle_timeout) > 0
                             else None)
        self.send_timeout = max(0.1, float(send_timeout))
        self.max_connections = max(1, int(max_connections))
        self.max_rooms = max(1, int(max_rooms))
        self.max_messages_per_second = max(1, int(max_messages_per_second))
        self.join_failure_limit = max(1, int(join_failure_limit))
        self.join_ip_failure_limit = max(1, int(join_ip_failure_limit))
        self.join_failure_window = max(0.1, float(join_failure_window))
        self._listen_sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._lock = threading.Lock()  # protege _rooms/_clients/falhas IP
        self._rooms: dict[str, _Room] = {}
        self._clients: set[_Client] = set()
        self._join_failures_by_ip: dict[str, deque[float]] = {}
        self._rng = random.SystemRandom()

    # -- ciclo de vida -----------------------------------------------------

    @property
    def address(self) -> tuple[str, int]:
        """Endereço real (host, porta) após ``start()``."""
        return (self.host, self.port)

    @property
    def server_address(self) -> tuple[str, int]:
        return self.address

    def start(self) -> "KartServer":
        """Abre a porta e passa a aceitar conexões em thread própria."""
        if self._listen_sock is not None:
            return self
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(max(64, self.max_connections))
        sock.settimeout(0.5)  # para o accept perceber o stop()
        self._listen_sock = sock
        # Porta real (relevante quando port=0 nos testes).
        self.host, self.port = sock.getsockname()[:2]
        self._stopping.clear()
        self._accept_thread = threading.Thread(
            target=self._accept_loop, name="kart-accept", daemon=True)
        self._accept_thread.start()
        log.info("Servidor de kart ouvindo em %s:%s", self.host, self.port)
        return self

    def stop(self) -> None:
        """Encerra o servidor: fecha a porta, os clientes e os ticks."""
        if self._stopping.is_set():
            return  # já encerrado; stop() pode ser chamado mais de uma vez
        self._stopping.set()
        if self._listen_sock is not None:
            try:
                self._listen_sock.close()
            except OSError:
                pass
            self._listen_sock = None
        with self._lock:
            clients = list(self._clients)
            rooms = list(self._rooms.values())
            self._rooms.clear()
            self._join_failures_by_ip.clear()
        for room in rooms:
            with room.lock:
                room.closed = True
        for client in clients:
            client.close(force=True)
        current = threading.current_thread()
        threads = [self._accept_thread] + [r.tick_thread for r in rooms]
        for thread in threads:
            if thread is not None and thread is not current:
                thread.join(timeout=2.0)
        self._accept_thread = None
        log.info("Servidor de kart encerrado.")

    def serve_forever(self) -> None:
        """Bloqueia até ``stop()`` ser chamado (ou Ctrl+C no chamador)."""
        if self._listen_sock is None:
            self.start()
        try:
            while not self._stopping.wait(0.5):
                pass
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def __enter__(self) -> "KartServer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- aceitação e leitura ----------------------------------------------

    def _accept_loop(self) -> None:
        assert self._listen_sock is not None
        while not self._stopping.is_set():
            try:
                sock, addr = self._listen_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break  # socket fechado pelo stop()
            with self._lock:
                full = len(self._clients) >= self.max_connections
            if full:
                # Recusa com explicação, sem criar thread nem sala.
                try:
                    sock.settimeout(1.0)
                    sock.sendall((json.dumps(
                        {"type": "error",
                         "message": "Servidor lotado: número máximo de "
                                    "conexões atingido. Tente de novo "
                                    "em alguns instantes."},
                        ensure_ascii=False) + "\n").encode("utf-8"))
                except OSError:
                    pass
                try:
                    sock.close()
                except OSError:
                    pass
                continue
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            client = _Client(sock, addr, send_timeout=self.send_timeout)
            with self._lock:
                self._clients.add(client)
            threading.Thread(target=self._client_loop, args=(client,),
                             name=f"kart-client-{addr}", daemon=True).start()

    def _client_loop(self, client: _Client) -> None:
        buffer = b""
        discarding = False  # descartando o resto de uma linha gigante.
        try:
            while client.alive and not self._stopping.is_set():
                try:
                    chunk = client.sock.recv(65536)
                except socket.timeout:
                    if (self.idle_timeout is not None
                            and time.monotonic() - client.last_seen
                            > self.idle_timeout):
                        client.send_and_close({
                            "type": "error",
                            "message": "Conexão encerrada por ociosidade: "
                                       "nenhuma mensagem recebida por "
                                       "muito tempo."})
                        break
                    continue
                except OSError:
                    break
                if not chunk:
                    break  # desconexão limpa
                client.last_seen = time.monotonic()
                buffer += chunk
                while True:
                    if discarding:
                        # Ressincroniza na próxima quebra de linha: uma
                        # linha gigante gera um único erro, não um por
                        # pedaço recebido.
                        idx = buffer.find(b"\n")
                        if idx == -1:
                            buffer = b""
                            break
                        buffer = buffer[idx + 1:]
                        discarding = False
                        continue
                    idx = buffer.find(b"\n")
                    if idx == -1:
                        if len(buffer) > MAX_LINE_BYTES:
                            client.send_error(
                                "Mensagem muito grande (limite de "
                                "64 KiB); ela foi descartada.")
                            discarding = True
                            buffer = b""
                        break
                    line, buffer = buffer[:idx], buffer[idx + 1:]
                    if len(line) > MAX_LINE_BYTES:
                        client.send_error(
                            "Mensagem muito grande (limite de 64 KiB); "
                            "ela foi descartada.")
                        continue
                    if not line.strip():
                        continue  # linhas vazias: keep-alive, sem custo.
                    if not self._rate_ok(client):
                        continue  # excesso descartado (erro já avisado).
                    self._handle_line(client, line)
                    if client.flush_closing or not client.alive:
                        buffer = b""
                        break
                if client.flush_closing or not client.alive:
                    break
        finally:
            self._disconnect(client)

    def _rate_ok(self, client: _Client) -> bool:
        """Limite de mensagens por segundo por conexão (janela de 1 s)."""
        now = time.monotonic()
        times = client.msg_times
        while times and times[0] <= now - 1.0:
            times.popleft()
        if len(times) >= self.max_messages_per_second:
            if now - client._last_rate_error_at >= 5.0:
                client._last_rate_error_at = now
                client.send_error(
                    "Muitas mensagens por segundo; o excesso foi "
                    "descartado. Envie comandos no ritmo do jogo.")
            return False
        times.append(now)
        return True

    def _handle_line(self, client: _Client, line: bytes) -> None:
        line = line.strip()
        if not line:
            return  # linhas vazias são ignoradas (keep-alive)
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            client.send_error("Mensagem inválida: envie um JSON por linha.")
            return
        if not isinstance(message, dict) or not isinstance(
                message.get("type"), str):
            client.send_error(
                'Mensagem inválida: esperado objeto JSON com campo "type".')
            return
        # Handshake de versão: quem informa a versão precisa estar na
        # mesma do servidor; quem não informa é cliente antigo da mesma
        # versão 1 e continua aceito.
        if message["type"] in ("create_room", "join_room") \
                and "version" in message \
                and not _version_ok(message.get("version")):
            client.send_and_close(
                {"type": "error",
                 "message": _version_error(message.get("version"))})
            return
        handler = {
            "hello": self._on_hello,
            "create_room": self._on_create_room,
            "join_room": self._on_join_room,
            "ready": self._on_ready,
            "start": self._on_start,
            "input": self._on_input,
            "leave": self._on_leave,
            "ping": self._on_ping,
        }.get(message["type"])
        if handler is None:
            client.send_error(f"Tipo de mensagem desconhecido: "
                              f"{message['type']!r}.")
            return
        try:
            handler(client, message)
        except Exception:  # uma mensagem ruim nunca derruba o servidor
            log.exception("Erro ao tratar mensagem %r", message.get("type"))
            client.send_error("Erro interno ao tratar sua mensagem.")

    def _on_hello(self, client: _Client, message: dict) -> None:
        if not _version_ok(message.get("version")):
            client.send_and_close(
                {"type": "error",
                 "message": _version_error(message.get("version"))})
            return
        client.protocol_version = PROTOCOL_VERSION
        client.send({"type": "hello_ack", "version": PROTOCOL_VERSION})

    # -- salas -------------------------------------------------------------

    def _new_code_locked(self) -> str:
        """Código único de 4 letras maiúsculas (chamar com ``_lock``)."""
        alphabet = string.ascii_uppercase
        while True:
            code = "".join(self._rng.choice(alphabet) for _ in range(4))
            if code not in self._rooms:
                return code

    @staticmethod
    def _new_player_id(room: _Room) -> str:
        taken = {p.player_id for p in room.players}
        while True:
            player_id = uuid.uuid4().hex[:8]
            if player_id not in taken:
                return player_id

    def _broadcast_room(self, room: _Room) -> None:
        with room.lock:
            message = {"type": "room_update", "room": room.info()}
            players = list(room.players)
        for player in players:
            player.send(message)

    def _on_create_room(self, client: _Client, message: dict) -> None:
        if client.room is not None:
            client.send_error("Você já está em uma sala; saia dela antes "
                              "de criar outra.")
            return
        tracks = get_tracks()
        track_index = message.get("track_index", 0)
        if isinstance(track_index, bool) or not isinstance(track_index, int):
            client.send_error("track_index deve ser um número inteiro.")
            return
        if not tracks or not 0 <= track_index < len(tracks):
            client.send_error("Pista inválida: track_index fora do intervalo "
                              f"(0 a {max(len(tracks) - 1, 0)}).")
            return
        difficulty_raw = message.get("difficulty", "normal")
        difficulty = (_DIFFICULTIES.get(difficulty_raw.strip().lower())
                      if isinstance(difficulty_raw, str) else None)
        if difficulty is None:
            client.send_error("Dificuldade inválida: use 'facil', 'normal' "
                              "ou 'dificil'.")
            return
        laps = message.get("laps", 3)
        if isinstance(laps, bool) or not isinstance(laps, int):
            client.send_error("laps deve ser um número inteiro de voltas.")
            return
        laps = max(MIN_LAPS, min(MAX_LAPS, laps))

        with self._lock:
            if len(self._rooms) >= self.max_rooms:
                room = None
                code = ""
            else:
                code = self._new_code_locked()
                room = _Room(code, track_index, difficulty, laps)
                self._rooms[code] = room
        if room is None:
            client.send_error("Servidor lotado: número máximo de salas "
                              "atingido. Tente de novo em alguns instantes.")
            return
        with room.lock:
            client.player_id = self._new_player_id(room)
            client.name = _clean_name(message.get("name"))
            client.ready = False
            client.input = dict(_NEUTRAL_INPUT)
            client.last_input_at = time.monotonic()
            client.room = room
            room.players.append(client)
            room.host_id = client.player_id
            info = room.info()
        log.info("Sala %s criada por %s", code, client.name)
        client.send({"type": "room_created", "code": code,
                     "player_id": client.player_id, "is_host": True,
                     "version": PROTOCOL_VERSION, "room": info})
        self._broadcast_room(room)

    # -- limite de tentativas de entrada (código de 4 letras) --------------

    @staticmethod
    def _client_ip(client: _Client) -> str:
        addr = client.addr
        return str(addr[0]) if isinstance(addr, tuple) and addr else str(addr)

    def _join_lockout_wait(self, client: _Client) -> float:
        """Segundos que faltam para poder tentar entrar de novo (0 = pode).

        Conta as tentativas que falharam nesta conexão e neste IP dentro
        da janela; estourado qualquer limite, só volta a tentar quando a
        tentativa mais antiga sair da janela (a espera não se prorroga
        com novas tentativas recusadas).
        """
        now = time.monotonic()
        cutoff = now - self.join_failure_window
        waits = []
        failures = client.join_failures
        while failures and failures[0] <= cutoff:
            failures.popleft()
        if len(failures) >= self.join_failure_limit:
            waits.append(failures[0] + self.join_failure_window - now)
        ip = self._client_ip(client)
        with self._lock:
            ip_failures = self._join_failures_by_ip.get(ip)
            if ip_failures is not None:
                while ip_failures and ip_failures[0] <= cutoff:
                    ip_failures.popleft()
                if not ip_failures:
                    del self._join_failures_by_ip[ip]
                    ip_failures = None
            if (ip_failures is not None
                    and len(ip_failures) >= self.join_ip_failure_limit):
                waits.append(ip_failures[0] + self.join_failure_window - now)
        return max(0.0, max(waits)) if waits else 0.0

    def _record_join_failure(self, client: _Client) -> None:
        now = time.monotonic()
        client.join_failures.append(now)
        ip = self._client_ip(client)
        cutoff = now - self.join_failure_window
        with self._lock:
            if len(self._join_failures_by_ip) > 1024:
                # Faxina ocasional para o dicionário não crescer sem fim.
                for key in list(self._join_failures_by_ip):
                    queue = self._join_failures_by_ip[key]
                    while queue and queue[0] <= cutoff:
                        queue.popleft()
                    if not queue:
                        del self._join_failures_by_ip[key]
            self._join_failures_by_ip.setdefault(ip, deque()).append(now)

    def _on_join_room(self, client: _Client, message: dict) -> None:
        if client.room is not None:
            client.send_error("Você já está em uma sala; saia dela antes "
                              "de entrar em outra.")
            return
        wait = self._join_lockout_wait(client)
        if wait > 0:
            client.send_error(
                "Muitas tentativas de entrar em sala com código errado. "
                f"Aguarde {math.ceil(wait)} segundos e tente de novo.")
            return
        code_raw = message.get("code")
        code = code_raw.strip().upper() if isinstance(code_raw, str) else ""
        with self._lock:
            room = self._rooms.get(code)
        if room is None:
            self._record_join_failure(client)
            client.send_error(f"Sala {code or '?'} não encontrada. "
                              "Confira o código e tente de novo.")
            return
        with room.lock:
            if room.closed:
                error = "Esta sala já foi encerrada."
            elif room.state != "lobby":
                error = ("A corrida desta sala já começou; não é possível "
                         "entrar agora. Peça um novo código ou aguarde a "
                         "próxima sala.")
            elif len(room.players) >= MAX_PLAYERS:
                error = (f"A sala está cheia (máximo de {MAX_PLAYERS} "
                         "jogadores).")
            else:
                error = None
                client.player_id = self._new_player_id(room)
                client.name = _clean_name(message.get("name"))
                client.ready = False
                client.input = dict(_NEUTRAL_INPUT)
                client.last_input_at = time.monotonic()
                client.room = room
                room.players.append(client)
                if room.host_id is None:
                    room.host_id = client.player_id
                info = room.info()
                is_host = client.player_id == room.host_id
        if error is not None:
            self._record_join_failure(client)
            client.send_error(error)
            return
        client.join_failures.clear()  # entrou: zera o contador da conexão.
        log.info("%s entrou na sala %s", client.name, code)
        client.send({"type": "joined", "code": code,
                     "player_id": client.player_id, "is_host": is_host,
                     "version": PROTOCOL_VERSION, "room": info})
        self._broadcast_room(room)

    def _on_ready(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None:
            client.send_error("Você não está em uma sala.")
            return
        ready = message.get("ready", True)
        with room.lock:
            client.ready = _clean_bool(ready) if "ready" in message else True
        self._broadcast_room(room)

    def _on_leave(self, client: _Client, message: dict) -> None:
        # Sem confirmação própria no protocolo: quem sai já sabe, e os
        # demais recebem room_update. A conexão continua aberta e o jogador
        # pode criar/entrar em outra sala.
        self._remove_from_room(client)

    def _on_ping(self, client: _Client, message: dict) -> None:
        client.send({"type": "pong"})

    def _on_input(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None:
            return  # input fora de sala/corrida é ignorado, sem spam de erro
        cleaned = {
            "steer": _clean_steer(message.get("steer", 0.0)),
            "accelerate": _clean_bool(message.get("accelerate", False)),
            "brake": _clean_bool(message.get("brake", False)),
            "use_item": _clean_bool(message.get("use_item", False)),
        }
        with room.lock:
            # use_item é "apertou o botão": fica pendente até o próximo tick
            # mesmo que um input seguinte (sem item) chegue antes dele.
            cleaned["use_item"] = (cleaned["use_item"]
                                   or client.input["use_item"])
            client.input = cleaned
            client.last_input_at = time.monotonic()

    # -- corrida -----------------------------------------------------------

    def _enrich_snapshot(self, room: _Room, snapshot: object,
                         now: float | None = None,
                         finished: bool = False) -> dict:
        """Snapshot da corrida + dados da sala que o convidado precisa.

        Acrescenta ``track_index``/``laps``/``difficulty`` (a pista e as
        voltas escolhidas pelo anfitrião), o prazo de DNF restante e a
        marca ``dnf`` de cada jogador. Não altera o dicionário original.
        Chamar com ``room.lock`` adquirido (lê ``dnf_ids``/prazo).
        """
        if not isinstance(snapshot, dict):
            snapshot = {"state": "finished", "countdown": 0,
                        "time": 0, "players": []}
        enriched = dict(snapshot)
        enriched["track_index"] = room.track_index
        enriched["laps"] = room.laps
        enriched["difficulty"] = room.difficulty
        enriched["code"] = room.code
        enriched["dnf_timeout"] = self.dnf_timeout
        if finished or room.finish_deadline is None:
            enriched["finish_deadline_in"] = None
        else:
            moment = time.monotonic() if now is None else now
            enriched["finish_deadline_in"] = max(
                0.0, room.finish_deadline - moment)
        players = []
        for entry in snapshot.get("players") or []:
            if isinstance(entry, dict):
                entry = dict(entry)
                entry["dnf"] = entry.get("id") in room.dnf_ids
            players.append(entry)
        enriched["players"] = players
        return enriched

    def _on_start(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None:
            client.send_error("Você não está em uma sala.")
            return
        with room.lock:
            if client.player_id != room.host_id:
                error = "Somente o anfitrião pode iniciar a corrida."
            elif room.state == "racing":
                error = "A corrida já está em andamento."
            elif not room.players:
                error = "É preciso pelo menos 1 jogador para iniciar."
            else:
                error = None
            if error is not None:
                client.send_error(error)
                return
            tracks = get_tracks()
            if not 0 <= room.track_index < len(tracks):
                client.send_error("A pista desta sala não está mais "
                                  "disponível.")
                return
            race = OnlineRace(tracks[room.track_index], laps=room.laps)
            now = time.monotonic()
            for player in room.players:
                race.add_player(player.player_id, player.name)
                player.input = dict(_NEUTRAL_INPUT)
                player.last_input_at = now
            race.start()
            room.race = race
            room.state = "racing"
            room.closed = False
            room.finish_times = {}
            room.finish_deadline = None
            room.dnf_ids = set()
            snapshot = _jsonable(self._enrich_snapshot(
                room, race.snapshot(), now=now))
            players = list(room.players)
            tick = threading.Thread(target=self._tick_loop, args=(room,),
                                    name=f"kart-tick-{room.code}",
                                    daemon=True)
            room.tick_thread = tick
        log.info("Corrida iniciada na sala %s com %d jogador(es)",
                 room.code, len(players))
        self._broadcast_room(room)
        for player in players:
            player.send({"type": "race_started", "snapshot": snapshot})
        tick.start()

    def _tick_loop(self, room: _Room) -> None:
        period = 1.0 / TICK_HZ
        last = time.monotonic()
        while not self._stopping.is_set():
            tick_start = time.monotonic()
            dt = min(max(tick_start - last, 0.0), MAX_DT)
            last = tick_start
            if not self._tick_once(room, dt):
                return  # corrida terminou ou sala foi fechada
            elapsed = time.monotonic() - tick_start
            if elapsed < period:
                time.sleep(period - elapsed)

    def _tick_once(self, room: _Room, dt: float) -> bool:
        """Um passo da simulação + broadcast. False = parar a thread."""
        deadline_event = False
        dnf_forced = False
        with room.lock:
            if room.closed or room.state != "racing" or room.race is None:
                return False
            race = room.race
            players = list(room.players)
            if not players:
                room.closed = True
                return False
            now = time.monotonic()
            inputs = {}
            for player in players:
                if (self.input_timeout is not None
                        and now - player.last_input_at > self.input_timeout):
                    # Parou de enviar comando: volta ao neutro em vez de
                    # repetir o último input para sempre.
                    player.input = dict(_NEUTRAL_INPUT)
                inputs[player.player_id] = dict(player.input)
                player.input["use_item"] = False  # consumido neste tick
            try:
                events_by_player = race.update(dt, inputs) or {}
                snapshot = _jsonable(race.snapshot())
            except Exception:
                log.exception("Erro na simulação da sala %s", room.code)
                snapshot = {"state": "finished", "countdown": 0,
                            "time": 0, "players": []}
                events_by_player = {}
            if isinstance(events_by_player, dict):
                self._record_finish_times(room, events_by_player, snapshot)
            snap_players = (snapshot.get("players")
                            if isinstance(snapshot, dict) else None) or []
            finished_all = self._is_finished(snapshot)
            any_finished = any(isinstance(p, dict) and p.get("finished")
                               for p in snap_players)
            if (not finished_all and any_finished
                    and self.dnf_timeout is not None):
                if room.finish_deadline is None:
                    # Primeiro chegou: começa o prazo dos restantes.
                    room.finish_deadline = now + self.dnf_timeout
                    deadline_event = True
                elif now >= room.finish_deadline:
                    dnf_forced = True
            if dnf_forced:
                room.dnf_ids = {p.get("id") for p in snap_players
                                if isinstance(p, dict)
                                and not p.get("finished")}
                snapshot = dict(snapshot)
                snapshot["state"] = "finished"
            finished = finished_all or dnf_forced
            if finished:
                room.state = "finished"
                for player in players:
                    player.ready = False  # revanche pede ready de novo.
            snapshot = self._enrich_snapshot(room, snapshot, now=now,
                                             finished=finished)
            finish_times = dict(room.finish_times)
            dnf_ids = set(room.dnf_ids)
        if not isinstance(events_by_player, dict):
            events_by_player = {}
        global_events = events_by_player.get("_global") or []
        if not isinstance(global_events, list):
            global_events = [global_events]
        global_events = list(global_events)
        if deadline_event:
            global_events.append(
                ["finish_deadline", {"seconds": self.dnf_timeout}])
        if dnf_forced:
            global_events.append(
                ["dnf_timeout", {"dnf": sorted(dnf_ids),
                                 "seconds": self.dnf_timeout}])
        positions = {p.get("id"): p.get("position")
                     for p in snapshot.get("players") or []
                     if isinstance(p, dict)}
        for player in players:
            own = events_by_player.get(player.player_id) or []
            if not isinstance(own, list):
                own = [own]
            own = list(own)
            if dnf_forced and player.player_id in dnf_ids:
                own.append(["dnf", {
                    "position": positions.get(player.player_id),
                    "reason": "timeout"}])
            player.send({"type": "state", "snapshot": snapshot,
                         "events": _jsonable(own + global_events)})
        if finished:
            results = self._results(snapshot, players, finish_times,
                                    dnf_ids)
            log.info("Corrida encerrada na sala %s%s", room.code,
                     " (DNF por prazo)" if dnf_forced else "")
            for player in players:
                player.send({"type": "race_finished", "results": results,
                             "snapshot": snapshot,
                             "dnf": sorted(dnf_ids)})
            self._broadcast_room(room)
            return False
        return True

    @staticmethod
    def _is_finished(snapshot: object) -> bool:
        if not isinstance(snapshot, dict):
            return False
        if snapshot.get("state") == "finished":
            return True
        players = snapshot.get("players")
        return (isinstance(players, list) and bool(players)
                and all(isinstance(p, dict) and p.get("finished")
                        for p in players))

    @staticmethod
    def _record_finish_times(room: _Room, events_by_player: dict,
                             snapshot: object) -> None:
        """Guarda o tempo de chegada de cada jogador (chamar com o lock).

        A corrida avisa a chegada com o evento ``("finished",
        {"position": ..., "time": ...})`` para o próprio jogador; o
        snapshot só diz ``finished: true``, sem o tempo.
        """
        for player_id, events in events_by_player.items():
            if player_id == "_global" or not isinstance(events, list):
                continue
            for event in events:
                if (isinstance(event, (list, tuple)) and len(event) >= 2
                        and event[0] == "finished"
                        and isinstance(event[1], dict)
                        and isinstance(event[1].get("time"), (int, float))):
                    room.finish_times.setdefault(player_id,
                                                 float(event[1]["time"]))
        # Reserva: jogador marcado como finished no snapshot sem evento
        # aproveitável fica com o tempo atual da corrida.
        if isinstance(snapshot, dict) and isinstance(
                snapshot.get("time"), (int, float)):
            for entry in snapshot.get("players") or []:
                if (isinstance(entry, dict) and entry.get("finished")
                        and entry.get("id") is not None):
                    room.finish_times.setdefault(entry["id"],
                                                 float(snapshot["time"]))

    @staticmethod
    def _results(snapshot: object, players: list[_Client],
                 finish_times: dict | None = None,
                 dnf_ids: set | frozenset = frozenset()) -> list[dict]:
        finish_times = finish_times or {}
        names = {p.player_id: p.name for p in players}
        entries = []
        snap_players = (snapshot.get("players")
                        if isinstance(snapshot, dict) else None)
        if isinstance(snap_players, list):
            for entry in snap_players:
                if not isinstance(entry, dict):
                    continue
                dnf = bool(entry.get("dnf")) or entry.get("id") in dnf_ids
                finish_time = finish_times.get(entry.get("id"))
                for key in ("finish_time", "time", "total_time"):
                    if finish_time is not None:
                        break
                    if isinstance(entry.get(key), (int, float)):
                        finish_time = float(entry[key])
                        break
                if finish_time is None and isinstance(
                        snapshot.get("time"), (int, float)):
                    finish_time = float(snapshot["time"])
                entries.append({
                    "id": entry.get("id"),
                    "name": entry.get("name") or names.get(entry.get("id"),
                                                           "Jogador"),
                    "position": entry.get("position"),
                    # DNF não terminou: sem tempo de chegada.
                    "time": None if dnf else finish_time,
                    "dnf": dnf,
                })
        if not entries:  # snapshot inesperado: usa a ordem da sala
            entries = [{"id": p.player_id, "name": p.name,
                        "position": i + 1, "time": None, "dnf": False}
                       for i, p in enumerate(players)]
        # Quem terminou vem antes; entre DNF, vale a posição na pista
        # (distância) no momento do corte.
        entries.sort(key=lambda e: (e["dnf"], e["position"] is None,
                                    e["position"] or 0))
        for index, entry in enumerate(entries):
            entry["position"] = index + 1
        return entries

    # -- saída / desconexão ------------------------------------------------

    def _remove_from_room(self, client: _Client) -> None:
        room = client.room
        if room is None:
            return
        client.room = None
        delete_room = False
        with room.lock:
            if client in room.players:
                room.players.remove(client)
            if (room.race is not None and room.state == "racing"
                    and client.player_id is not None):
                try:
                    room.race.remove_player(client.player_id)
                except Exception:
                    log.exception("Erro ao remover jogador da corrida")
            if room.host_id == client.player_id:
                # Anfitrião saiu: o jogador mais antigo assume e todos
                # recebem room_update (o cliente atualiza is_host dele).
                room.host_id = (room.players[0].player_id
                                if room.players else None)
            if not room.players:
                room.closed = True
                delete_room = True
            remaining = list(room.players)
        client.player_id = None
        client.ready = False
        client.input = dict(_NEUTRAL_INPUT)
        if delete_room:
            with self._lock:
                if self._rooms.get(room.code) is room:
                    del self._rooms[room.code]
            log.info("Sala %s apagada (ficou vazia)", room.code)
        elif remaining:
            self._broadcast_room(room)

    def _disconnect(self, client: _Client) -> None:
        self._remove_from_room(client)
        with self._lock:
            self._clients.discard(client)
        # Sem force: se há um erro final a caminho (versão/ociosidade),
        # a thread de envio entrega e fecha o socket em seguida.
        client.close()
