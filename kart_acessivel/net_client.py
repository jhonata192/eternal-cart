"""Cliente de rede do jogo de kart acessível.

Este módulo fala com o servidor do jogo usando apenas a biblioteca padrão
do Python (sem pygame), para poder ser usado tanto no menu quanto durante
a corrida, no Windows e no Linux.

Protocolo (TCP sobre IPv4, um JSON por linha, porta padrão 8765):

- Ao conectar, o cliente faz o handshake de versão enviando
  ``{"type": "hello", "version": 1}`` e o servidor responde
  ``hello_ack``; ``create_room``/``join_room`` também levam ``version``.
  Se as versões forem incompatíveis, o servidor responde ``error`` com a
  explicação e encerra a conexão. Servidor antigo, que não conhece
  ``hello``, continua utilizável (o erro de tipo desconhecido dessa
  mensagem é ignorado aqui dentro).
- Cliente -> servidor: ``hello``, ``create_room``, ``join_room``,
  ``ready`` (com ``ready`` true/false), ``start``, ``input``, ``leave``
  e ``ping`` (todos com o campo ``type``).
- Servidor -> cliente: ``hello_ack``, ``room_created``, ``joined``,
  ``room_update``, ``race_started``, ``state``, ``race_finished``,
  ``error`` e ``pong``. O snapshot de ``race_started``/``state`` traz
  ``track_index``, ``laps`` e ``difficulty`` da sala, para o convidado
  correr na pista e nas voltas escolhidas pelo anfitrião. A dificuldade
  vale na física da corrida online (assistência lateral do fácil) e no
  cue de orientação do cliente (não há pilotos do computador). Depois
  que o primeiro jogador termina, os demais têm
  um prazo (60 s por padrão) para terminar; quem não terminar entra no
  resultado como DNF (``"dnf": true``, ``"time": null``).

Uso típico no loop do jogo (sem bloquear a leitura de tela/teclado)::

    cliente = NetClient()
    cliente.connect("192.168.0.10")          # pode levantar NetError
    cliente.create_room("Jonathan")
    resposta = cliente.wait_for(["room_created", "error"], timeout=5)
    ...
    for mensagem in cliente.poll():          # a cada quadro do jogo
        tratar(mensagem)
    cliente.send_input(steer=0.0, accelerate=True, brake=False,
                       use_item=False)

Durante a corrida, envie ``input`` periodicamente (o jogo envia a 20 Hz):
se o servidor ficar 2 segundos sem receber comando novo, ele volta o
comando ao neutro em vez de repetir o último para sempre. Um ``ping``
automático de manutenção/sondagem é enviado quando a conexão fica em
silêncio, e um watchdog declara a conexão morta (half-open/stall) se
nada chegar, se um ping ficar sem ``pong`` ou se os estados da corrida
pararem por tempo demais — aí entra a reconexão automática.

Se o servidor cair ou fechar a conexão, ``connected`` vira ``False`` e uma
única mensagem ``{"type": "disconnected"}`` é enfileirada para o jogo
poder anunciar a queda por voz. Fechar de propósito com :meth:`close`
não gera essa mensagem.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import secrets
import socket
import threading
import time
import uuid
from collections import deque

__all__ = ["NetError", "NetClient", "DEFAULT_PORT", "PROTOCOL_VERSION"]

#: Porta padrão do servidor do jogo.
DEFAULT_PORT = 8765

#: Versão do protocolo de rede falada por este cliente (campo ``version``).
PROTOCOL_VERSION = 1

# Tempo máximo de leitura/envio no socket: a leitura acorda nesse ritmo
# (para o ping de manutenção) e um envio travado não congela o jogo.
_SOCKET_TIMEOUT = 1.0
# Silêncio (nada recebido) a partir do qual o cliente sonda com ping;
# na sala de espera o pong responde e zera o silêncio, então o ping
# de manutenção sai a cada ~4 s de silêncio, não a cada 25 s cegos.
_SILENCE_PROBE_SECONDS = 4.0
_PROBE_INTERVAL_SECONDS = 2.0
# Watchdog half-open/stall: silêncio total, ping sem pong ou estados
# da corrida parados por mais que isto = conexão morta, mesmo sem
# FIN/RST (Wi-Fi caiu, servidor travou, NAT esqueceu o mapeamento).
# Sem watchdog, o recv esperava para sempre e o jogo nunca reconectava.
_STALL_TIMEOUT_SECONDS = 10.0
# Teto do buffer de leitura sem quebra de linha (proteção básica).
_MAX_BUFFER_BYTES = 1024 * 1024
# Fila de mensagens: teto com descarte dos "state" mais antigos (o jogo
# parado num menu não acumula estados a 20 Hz sem fim na memória).
_MAX_QUEUE_MESSAGES = 600
# Reconexão automática após queda (não após close()/leave proposital):
# tenta com espera crescente até perto do fim da graça do servidor.
_RECONNECT_MAX_SECONDS = 25.0
# Espera do ``resumed`` por tentativa. Se ele atrasar mais que isto,
# a tentativa é abandonada e a retentativa (mesmo resume_id + token
# antigo) retoma de forma idempotente no servidor.
_RESUME_WAIT_SECONDS = 3.0
# Margem além da graça quando o servidor antigo não informa a janela
# total: cobre diferença de detecção (watchdog 10 s x silêncio do
# servidor), backoff (até 5 s) e uma tentativa inteira (~6 s).
_RECONNECT_MARGIN_SECONDS = 15.0
# Teto absoluto do orçamento: graça/janela inf ou absurda de um
# servidor quebrado nunca vira retentativa infinita nem segura o
# jogador em "reconectando" por minutos (janela padrão: 60 s).
_MAX_RECONNECT_BUDGET_SECONDS = 120.0
# Orçamento TOTAL e DURO do close() (leave confirmado + shutdown +
# join da receptora + abandon_resume, tudo dentro do mesmo prazo
# contado do início): fechar o jogo nunca trava além dele, nem com
# DNS/shutdown/connect patológicos -- essas etapas rodam em threads
# daemon e o close() volta no prazo (o abandono continua em
# segundo plano, best-effort). O abandon conecta no IP do par já
# conhecido (getpeername), sem DNS novo no fechamento.
_CLOSE_BUDGET_SECONDS = 1.2
# Ping de medição de latência durante a corrida (estados chegam a
# 20 Hz, então o ping de ociosidade nunca dispararia sozinho).
_LATENCY_PING_SECONDS = 2.0
# Correção 6 da 5A (fronteira): tetos físicos do que vem do
# servidor -- listas no tamanho de uma corrida, textos/ids
# truncados, latência em faixa plausível. Servidor hostil/
# quebrado não acumula memória nem fala gigante no cliente.
_MAX_PLAYERS = 32
_MAX_EVENTS = 64
_MAX_RESULTS = 32


def _safe_text(value, cap=120):
    return value.strip()[:cap] if isinstance(value, str) else ""


def _safe_id(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        return value.strip()[:64] or None
    if isinstance(value, int):
        return max(-10 ** 12, min(10 ** 12, value))
    return None


def _safe_float(value, lo=None, hi=None):
    if isinstance(value, bool) or not isinstance(
            value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number):
        return None
    if lo is not None:
        number = max(lo, number)
    if hi is not None:
        number = min(hi, number)
    return number


def _cap_snapshot(snapshot):
    """Corta listas do snapshot nos tetos físicos (no lugar)."""
    if not isinstance(snapshot, dict):
        return snapshot
    for field, cap in (("players", _MAX_PLAYERS),
                       ("karts", _MAX_PLAYERS),
                       ("pools", 64), ("oil_pools", 64),
                       ("oil", 64), ("projectiles", 64),
                       ("events", _MAX_EVENTS),
                       ("results", _MAX_RESULTS)):
        value = snapshot.get(field)
        if isinstance(value, list) and len(value) > cap:
            snapshot[field] = value[:cap]
    return snapshot


def _safe_results(value):
    """Results do servidor: lista capada de dicts, ou None.

    Correção 7 da 5A: results hostil (string/dict/gigante) era
    guardado cru em self.results e reemitido; agora só lista
    (<=32) de entradas dict sobrevive, o resto vira None --
    o jogo já trata None como "aguardando resultados".
    """
    if not isinstance(value, list):
        return None
    return [entry for entry in value[:_MAX_RESULTS]
            if isinstance(entry, dict)] or None


def _safe_dnf(value):
    """DNF: lista capada de ids seguros, ou []."""
    if not isinstance(value, list):
        return []
    out = []
    for entry in value[:_MAX_RESULTS]:
        safe = _safe_id(entry)
        if safe is not None:
            out.append(safe)
    return out


def _cap_room(room):
    if isinstance(room, dict):
        players = room.get("players")
        if isinstance(players, list) and len(players) > _MAX_PLAYERS:
            room["players"] = players[:_MAX_PLAYERS]
        members = room.get("members")
        if isinstance(members, list) and len(members) > _MAX_PLAYERS:
            room["members"] = members[:_MAX_PLAYERS]
    return room


def _enable_keepalive(sock: socket.socket) -> None:
    """TCP keepalive + NODELAY (otimização/detecção, nunca fatal).

    Keepalive faz o sistema operacional perceber um par que sumiu
    sem FIN/RST (half-open) em ~20 s em vez de horas; o watchdog de
    aplicação continua sendo a detecção principal.
    """
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except OSError:
        return
    for name, value in (("TCP_KEEPIDLE", 10), ("TCP_KEEPINTVL", 3),
                        ("TCP_KEEPCNT", 3)):
        opt = getattr(socket, name, None)
        if opt is None:
            continue
        try:
            sock.setsockopt(socket.IPPROTO_TCP, opt, value)
        except OSError:
            pass


class NetError(Exception):
    """Erro de rede com mensagem em português, pronta para ser falada.

    A mensagem evita jargão técnico (sem códigos de erro do sistema),
    para o jogo poder lê-la em voz alta para o jogador.
    """


class NetClient:
    """Cliente TCP do servidor de kart, com recepção em thread separada.

    Uma thread interna lê as linhas JSON que chegam do servidor e as
    coloca numa fila. O jogo retira as mensagens com :meth:`poll` (sem
    bloquear) ou espera uma resposta específica com :meth:`wait_for`
    (útil nos menus e em testes).

    Atributos públicos:

    - ``connected``: ``True`` enquanto a conexão está aberta.
    - ``player_id``: id do jogador na sala (ou ``None`` fora de sala).
    - ``room_code``: código da sala atual (ou ``None``).
    - ``is_host``: ``True`` se este jogador é o anfitrião da sala.
      Atualizado em ``room_created``/``joined`` e em todo
      ``room_update`` — inclusive quando o anfitrião sai e este jogador
      herda a sala (migração de anfitrião).
    - ``is_ready``/``ready``: se este jogador está marcado como pronto.
    - ``room``: último estado da sala recebido (``room_update``/``joined``).
    - ``room_track_index``/``room_laps``/``room_difficulty``: pista,
      voltas e dificuldade da sala, vindos do estado da sala e do
      snapshot da corrida (``None`` enquanto não se sabe).
    - ``snapshot``: último retrato da corrida (``state``/``race_started``),
      já com ``track_index``/``laps``/``difficulty``.
    - ``results``: resultado final da corrida (``race_finished``); quem
      não terminou dentro do prazo vem com ``"dnf": true`` e
      ``"time": None``.
    - ``server_version``: versão do protocolo informada pelo servidor
      (``None`` se ele ainda não informou — servidor antigo).
    - ``last_error``: última mensagem de erro enviada pelo servidor.
    """

    def __init__(self) -> None:
        """Cria o cliente desconectado; use :meth:`connect` para conectar."""
        self.connected: bool = False
        self.player_id = None
        self.room_code: str | None = None
        self.is_host: bool = False
        self.is_ready: bool = False
        self.ready: bool = False
        self.room: dict | None = None
        self.room_track_index: int | None = None
        self.room_laps: int | None = None
        self.room_difficulty: str | None = None
        self.snapshot: dict | None = None
        self.results = None
        self.server_version: int | None = None
        self.last_error: str | None = None
        self.latency_ms: float | None = None   # RTT suavizado (EMA)
        self.jitter_ms: float | None = None    # variação do RTT
        self.reconnecting: bool = False
        self.resume_token: str | None = None
        self._host: str | None = None
        self._port: int = DEFAULT_PORT
        self._input_seq = 0
        self._last_snapshot_seq: int | None = None
        # True = retomou, False = recusa definitiva,
        # "retry" = duplicado do episódio (tenta de novo).
        self._resume_result: bool | str | None = None
        # Graça de reconexão informada pelo servidor (room_created/
        # joined/resumed). ``_grace_known`` distingue "servidor antigo
        # não informou" de "servidor informou None = graça desligada":
        # sem graça, tentar retomar por 25 s só atrasa o aviso de queda;
        # com graça maior que 25 s, desistir aos 25 s é disconnected
        # prematuro com a vaga ainda guardada no servidor.
        self._reconnect_grace: float | None = None
        self._grace_known = False
        # Janela total (detecção do servidor + graça) informada pelo
        # servidor: é o orçamento de retentativas. A graça sozinha
        # começa quando o servidor percebe a queda, depois de o
        # cliente perceber — orçamento = graça+2 desistia antes.
        self._reconnect_window: float | None = None
        # Nonce do episódio de reconexão atual: vai em toda
        # retentativa de resume e no abandon_resume do close(), para
        # o servidor reconhecer a retentativa idempotente.
        self._resume_episode_id: str | None = None
        # Segredo-mestre do episódio (nunca vai ao servidor): dele
        # derivam as revelações de uso único da prova que protege
        # o token anterior (ver _resume_proof_fields).
        self._resume_episode_secret: str | None = None
        # IP do servidor já conectado: abandon_resume do close()
        # conecta nele direto, sem resolver DNS no fechamento.
        self._peer_ip: str | None = None
        # Confirmação {"type":"left"} do leave/abandon.
        self._left_confirmed = threading.Event()
        self._awaiting_left = False
        # resume_in_progress: espera/prazo informados pelo servidor.
        self._resume_retry_after: float | None = None
        self._resume_deadline_in: float | None = None
        # Abandono pendente de um leave() sem confirmação.
        self._pending_abandon: tuple | None = None

        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._send_lock = threading.Lock()
        self._condition = threading.Condition()
        self._queue: deque[dict] = deque()
        self._closing = False
        self._disconnect_notified = False
        self._last_ping_at = 0.0
        self._last_received_at = 0.0
        self._last_probe_at = 0.0
        self._unanswered_ping_at: float | None = None
        self._last_state_at: float | None = None
        # Geração da conexão: thread receptora de uma conexão antiga
        # (close/connect rápidos, reconexão em andamento) não pode
        # ressuscitar a sessão nem poluir a fila da conexão nova.
        self._generation = 0
        self._close_event = threading.Event()

    # ------------------------------------------------------------------
    # Conexão
    # ------------------------------------------------------------------
    def connect(self, host: str, port: int = DEFAULT_PORT,
                timeout: float = 5.0) -> None:
        """Conecta ao servidor em ``host``:``port`` e faz o handshake.

        ``host`` é um endereço **IPv4** (ex.: ``"192.168.0.10"``) ou um
        nome que resolva para IPv4; endereços IPv6 não são suportados.
        Levanta :class:`NetError` com explicação falável se não conseguir
        (endereço não encontrado, servidor fora do ar, tempo esgotado...).
        Se já houver uma conexão aberta, ela é fechada antes. A resposta
        do handshake (``hello_ack``) chega pela fila, como as demais
        mensagens; versão incompatível chega como ``error`` seguida de
        ``disconnected``.
        """
        host = (host or "").strip()
        if not host:
            raise NetError(
                "Informe o endereço do servidor para poder conectar.")
        try:
            port = int(port)
        except (TypeError, ValueError):
            raise NetError("A porta do servidor deve ser um número.") from None
        if not 1 <= port <= 65535:
            raise NetError("A porta do servidor está fora do intervalo "
                           "válido (1 a 65535).")
        # Timeout de conexão limitado: valor gigante estourava
        # OverflowError no settimeout em vez de erro falável.
        try:
            timeout = float(timeout)
        except (TypeError, ValueError, OverflowError):
            raise NetError(
                "O tempo de espera da conexão deve ser um número."
            ) from None
        if not math.isfinite(timeout) or timeout <= 0:
            raise NetError(
                "O tempo de espera da conexão deve ser positivo.")
        timeout = min(timeout, 30.0)
        self._host, self._port = host, port
        if self.connected or self._socket is not None:
            self.close()

        with self._condition:
            self._queue.clear()
        self._generation += 1
        generation = self._generation
        self._close_event.clear()
        self._closing = False
        self._disconnect_notified = False
        self._reconnect_grace = None
        self._grace_known = False
        self._reconnect_window = None
        self._resume_episode_id = None
        self._resume_episode_secret = None
        self._pending_abandon = None
        self._left_confirmed.clear()
        self.server_version = None
        self.resume_token = None
        self.latency_ms = None
        self.jitter_ms = None
        self._reset_room_state()

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect((host, port))
        except socket.gaierror:
            sock.close()
            raise NetError(
                f"Não consegui encontrar o servidor em {host}. "
                "Confira se o endereço foi digitado corretamente.") from None
        except (socket.timeout, TimeoutError):
            sock.close()
            raise NetError(
                f"O servidor em {host} demorou demais para responder. "
                "Confira o endereço e se o servidor está ligado.") from None
        except ConnectionRefusedError:
            sock.close()
            raise NetError(
                f"O servidor em {host} recusou a conexão. "
                "Ele pode estar desligado ou a porta pode estar errada."
            ) from None
        except OSError:
            sock.close()
            raise NetError(
                f"Não consegui conectar ao servidor em {host}. "
                "Confira sua conexão de rede e tente de novo.") from None

        # A partir daqui, leitura e envio têm tempo máximo: a thread
        # receptora acorda periodicamente (ping de manutenção) e um
        # envio travado vira erro em vez de congelar o jogo.
        sock.settimeout(_SOCKET_TIMEOUT)
        _enable_keepalive(sock)
        try:
            self._peer_ip = sock.getpeername()[0]
        except OSError:
            self._peer_ip = None

        self._socket = sock
        self.connected = True
        now = time.monotonic()
        self._last_ping_at = now
        self._last_received_at = now
        self._last_probe_at = 0.0
        self._unanswered_ping_at = None
        self._last_state_at = None
        self._thread = threading.Thread(
            target=self._receive_loop,
            args=(sock, generation),
            name="kart-net-receiver",
            daemon=True,
        )
        self._thread.start()
        try:
            # Handshake de versão do protocolo.
            self._send({"type": "hello", "version": PROTOCOL_VERSION})
        except NetError:
            self.close()
            raise

    # -- prova de episódio (token anterior) --------------------------

    @staticmethod
    def _proof_reveal(secret: str, index: int) -> str:
        return hmac.new(secret.encode("utf-8"),
                        f"resume-secret-{index}".encode("utf-8"),
                        hashlib.sha256).hexdigest()

    def _resume_proof_fields(self, reveal_index: int | None = None) -> dict:
        """Campos da prova de episódio p/ resume/abandon.

        O servidor guarda só ``sha256(secret_0)`` (compromisso) ao
        rodar o token. A retentativa com o token anterior recebe
        ``resume_challenge`` com o índice esperado e revela
        ``secret_i`` (uso único) + o compromisso do próximo:
        capturar token anterior + resume_id, ou uma revelação já
        consumida, não permite takeover nem abandono da vaga.
        """
        secret = self._resume_episode_secret
        if not secret:
            return {}
        if reveal_index is None:
            reveal0 = self._proof_reveal(secret, 0)
            return {"resume_proof_commit": hashlib.sha256(
                reveal0.encode("utf-8")).hexdigest()}
        reveal = self._proof_reveal(secret, reveal_index)
        nxt = self._proof_reveal(secret, reveal_index + 1)
        return {"resume_proof_reveal": reveal,
                "resume_proof_commit": hashlib.sha256(
                    nxt.encode("utf-8")).hexdigest()}

    @staticmethod
    def _spawn(fn) -> threading.Thread:
        thread = threading.Thread(target=fn, daemon=True)
        thread.start()
        return thread

    def close(self) -> None:
        """Fecha a conexão de propósito. Pode ser chamado várias vezes.

        Não enfileira mensagem de ``disconnected``: quem chamou já
        sabe que fechou. Prazo total DURO de
        ``_CLOSE_BUDGET_SECONDS``: o ``leave`` só é assumido com a
        confirmação ``left`` do servidor (sem ela, parte para o
        ``abandon_resume`` autenticado), e etapas que podem travar
        além do prazo (shutdown, DNS/connect do abandono, join da
        receptora) rodam em threads daemon -- o close() volta no
        prazo mesmo no caso patológico, com o abandono seguindo
        best-effort em segundo plano.
        """
        close_deadline = time.monotonic() + _CLOSE_BUDGET_SECONDS
        # Marca o fechamento ANTES do "leave": se esse envio falhar
        # (socket já morto), a receptora não trata a saída
        # proposital como queda nem tenta reconectar. Geração nova
        # + evento invalidam qualquer reconexão em andamento.
        self._closing = True
        self._close_event.set()
        # A geração só avança depois da confirmação do leave: ela
        # invalida a receptora, que é quem processa o "left".
        abandon = self._pending_abandon
        if abandon is None and self._host and self.room_code \
                and self.player_id and self.resume_token:
            # IP do par já conhecido: sem DNS no fechamento.
            abandon = (self._peer_ip or self._host, self._port,
                       self.room_code, self.player_id,
                       self.resume_token, self._resume_episode_id,
                       self._resume_episode_secret)
        # Saída proposital com CONFIRMAÇÃO: leave_sent só vale com
        # o "left" do servidor dentro da fatia; envio que "saiu"
        # do socket não prova que a vaga foi liberada.
        leave_confirmed = False
        if (self.connected and self.room_code and not self.reconnecting
                and not self._send_lock.locked()):
            reserve = 0.55 if abandon is not None else 0.2
            leave_deadline = min(close_deadline - reserve,
                                 time.monotonic() + 0.45)
            if leave_deadline - time.monotonic() > 0.05:
                self._left_confirmed.clear()
                # A receptora continua viva durante a espera: sem
                # isto ela podia sair pelo _closing antes de ler
                # o "left" (corrida intermitente de ~0,45 s).
                self._awaiting_left = True
                try:
                    self._spawn(lambda: self._send_leave_quietly(
                        leave_deadline))
                    leave_confirmed = self._left_confirmed.wait(
                        max(0.0, leave_deadline - time.monotonic()))
                finally:
                    self._awaiting_left = False
        self._generation += 1
        self.connected = False
        self.reconnecting = False
        sock, self._socket = self._socket, None
        shutdown_thread = None
        if sock is not None:
            # Shutdown pode travar no caso patológico: thread
            # daemon, sem segurar o prazo do close(). Guardada e
            # juntada dentro do orçamento abaixo: sem isso o
            # socket podia ser coletado sem close() explícito
            # (ResourceWarning) se a thread atrasasse.
            shutdown_thread = self._spawn(
                lambda: self._shutdown_quietly(sock))
        abandon_thread = None
        if not leave_confirmed and abandon is not None:
            remaining = close_deadline - time.monotonic()
            if remaining > 0.05:
                host, port, code, player_id, token, episode, secret = \
                    abandon
                abandon_thread = self._spawn(
                    lambda: self._send_abandon(
                        host, port, code, player_id, token, episode,
                        timeout=remaining, secret=secret))
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            # Join só até o prazo (a receptora pode não acordar se
            # o shutdown travou; ela é daemon e a geração a invalida).
            join_until = close_deadline
            if abandon_thread is not None:
                join_until = min(join_until,
                                 time.monotonic() + 0.25)
            thread.join(timeout=max(
                0.0, join_until - time.monotonic()))
        if abandon_thread is not None:
            abandon_thread.join(timeout=max(
                0.0, close_deadline - time.monotonic()))
        if shutdown_thread is not None:
            shutdown_thread.join(timeout=max(
                0.0, close_deadline - time.monotonic()))
        # Sessão encerrada de propósito: token/episódio não servem
        # mais (um close() repetido não abandona vaga alheia).
        self.resume_token = None
        self._resume_episode_id = None
        self._resume_episode_secret = None
        self._pending_abandon = None
        with self._condition:
            self._condition.notify_all()

    def _send_leave_quietly(self, deadline: float) -> None:
        try:
            self._send({"type": "leave"}, _deadline=deadline)
        except NetError:
            pass

    @staticmethod
    def _shutdown_quietly(sock: socket.socket) -> None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass

    @staticmethod
    def _close_quietly(sock: socket.socket) -> None:
        try:
            sock.close()
        except OSError:
            pass

    @staticmethod
    def _send_abandon(host: str, port: int, code: str, player_id,
                      token: str, resume_id: str | None,
                      timeout: float = 1.0,
                      secret: str | None = None) -> bool:
        """``abandon_resume`` com prazo; True só com ``left`` confirmado.

        Responde ao ``resume_challenge`` revelando a prova do
        episódio na mesma conexão. Erro/timeout devolvem False
        (nada é assumido como liberado sem confirmação).
        """
        if timeout <= 0:
            return False
        deadline = time.monotonic() + timeout
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(max(0.01, deadline - time.monotonic()))
            sock.connect((host, port))

            def send_abandon(reveal_index=None):
                message = {"type": "abandon_resume", "code": code,
                           "player_id": player_id,
                           "resume_token": token,
                           "version": PROTOCOL_VERSION}
                if resume_id:
                    message["resume_id"] = resume_id
                if secret:
                    if reveal_index is None:
                        reveal0 = NetClient._proof_reveal(secret, 0)
                        message["resume_proof_commit"] = \
                            hashlib.sha256(
                                reveal0.encode("utf-8")).hexdigest()
                    else:
                        message["resume_proof_reveal"] = \
                            NetClient._proof_reveal(secret, reveal_index)
                sock.settimeout(max(0.01, deadline - time.monotonic()))
                sock.sendall((json.dumps(message, ensure_ascii=False)
                              + "\n").encode("utf-8"))

            send_abandon()
            buffer = b""
            while time.monotonic() < deadline:
                sock.settimeout(max(0.01, deadline - time.monotonic()))
                chunk = sock.recv(65536)
                if not chunk:
                    return False
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        reply = json.loads(line.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError):
                        continue
                    if not isinstance(reply, dict):
                        continue
                    if reply.get("type") == "left":
                        return True
                    if reply.get("type") == "error":
                        if reply.get("code") == "resume_challenge" \
                                and secret:
                            index = reply.get("proof_index")
                            if isinstance(index, int) \
                                    and not isinstance(index, bool) \
                                    and 0 <= index <= 10000:
                                send_abandon(index)
                                continue
                        return False
            return False
        except OSError:
            return False  # servidor fora: a vaga expira pela graça
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def __enter__(self) -> "NetClient":
        """Permite usar o cliente com ``with`` (fecha ao sair do bloco)."""
        return self

    def __exit__(self, *exc_info) -> None:
        """Fecha a conexão ao sair do bloco ``with``."""
        self.close()

    # ------------------------------------------------------------------
    # Ações do jogador (cliente -> servidor)
    # ------------------------------------------------------------------
    def create_room(self, name: str, track_index: int = 0,
                    difficulty: str = "normal", laps: int = 3,
                    vehicle: str = "carro") -> None:
        """Pede ao servidor para criar uma sala e entrar nela como anfitrião.

        A resposta chega como mensagem ``room_created`` (ou ``error``),
        retirada com :meth:`poll` ou :meth:`wait_for`. A dificuldade é
        guardada na sala e vale na física da corrida online. O
        veículo (Etapa 5D) é o campo opcional ``vehicle``: servidor
        antigo ignora, servidor novo guarda e devolve no snapshot.
        """
        try:
            track_index = int(track_index)
            laps = int(laps)
        except (TypeError, ValueError):
            raise NetError("Pista e voltas devem ser números.") from None
        self._send({
            "type": "create_room",
            "name": self._clean_name(name),
            "track_index": track_index,
            "difficulty": str(difficulty),
            "laps": laps,
            "vehicle": ("moto" if str(vehicle).strip().lower() == "moto"
                        else "carro"),
            "version": PROTOCOL_VERSION,
        })

    def join_room(self, code: str, name: str,
                  vehicle: str = "carro") -> None:
        """Pede para entrar na sala de código ``code`` com o nome ``name``.

        A resposta chega como mensagem ``joined`` (ou ``error``). Ao
        entrar, ``room_track_index``/``room_laps``/``room_difficulty``
        já refletem a pista e as voltas escolhidas pelo anfitrião.
        Entrar durante uma corrida é recusado, mas entrar depois que ela
        terminou (sala aguardando revanche) é permitido e o jogador já
        participa da revanche.
        """
        code = (code or "").strip()
        if not code:
            raise NetError("Informe o código da sala para poder entrar.")
        self._send({
            "type": "join_room",
            "code": code,
            "name": self._clean_name(name),
            "vehicle": ("moto" if str(vehicle).strip().lower() == "moto"
                        else "carro"),
            "version": PROTOCOL_VERSION,
        })

    def send_ready(self, ready: bool = True) -> None:
        """Marca (ou desmarca) este jogador como pronto para a corrida.

        ``send_ready()`` marca pronto; ``send_ready(False)`` desmarca —
        útil na revanche, quando o servidor zera o pronto de todos ao
        fim da corrida. Todos na sala recebem ``room_update``.
        """
        self.is_ready = bool(ready)
        self.ready = bool(ready)
        self._send({"type": "ready", "ready": bool(ready)})

    def send_start(self) -> None:
        """Pede o início da corrida (normalmente só o anfitrião pode)."""
        self._send({"type": "start"})

    def send_input(self, steer: float, accelerate: bool, brake: bool,
                   use_item: bool, drift: bool = False) -> bool:
        """Envia o comando de direção deste instante da corrida.

        ``steer`` vai de -1 (tudo para a esquerda) a 1 (tudo para a
        direita); valores fora disso são limitados. Como é chamado a
        cada quadro do jogo, não levanta erro se a conexão tiver caído:
        apenas devolve ``False`` (``True`` se o comando foi enviado).
        Envie periodicamente durante a corrida: sem comando novo por
        2 segundos, o servidor volta o comando ao neutro.
        """
        try:
            steer_value = float(steer)
        except (TypeError, ValueError):
            steer_value = 0.0
        if not math.isfinite(steer_value):
            steer_value = 0.0
        steer_value = max(-1.0, min(1.0, steer_value))
        self._input_seq += 1
        try:
            self._send({
                "type": "input",
                "seq": self._input_seq,
                "steer": steer_value,
                "accelerate": bool(accelerate),
                "brake": bool(brake),
                "use_item": bool(use_item),
                "drift": bool(drift),
            })
        except NetError:
            return False
        return True

    def send_ping(self) -> None:
        """Envia um ``ping``; o servidor responde com ``pong``."""
        self._last_ping_at = time.monotonic()
        if self._unanswered_ping_at is None:
            self._unanswered_ping_at = self._last_ping_at
        self._send({"type": "ping", "t": self._last_ping_at})

    def leave(self) -> None:
        """Sai da sala atual, mantendo a conexão aberta para outra sala.

        Espera a confirmação ``left`` do servidor (com uma
        retentativa); sem confirmação, guarda o abandono pendente
        para o :meth:`close` liberar a vaga de forma autenticada,
        em vez de presumir que o ``leave`` pousou. Para encerrar
        de vez, use :meth:`close`. Se já estiver desconectado,
        não faz nada.
        """
        if self.connected and self.room_code:
            for _attempt in range(2):
                self._left_confirmed.clear()
                try:
                    self._send({"type": "leave"})
                except NetError:
                    break
                if self._left_confirmed.wait(0.4):
                    break
            else:
                if self._host and self.player_id and self.resume_token:
                    self._pending_abandon = (
                        self._peer_ip or self._host, self._port,
                        self.room_code, self.player_id,
                        self.resume_token, self._resume_episode_id,
                        self._resume_episode_secret)
        self.resume_token = None
        self._resume_episode_id = None
        self._resume_episode_secret = None
        self._reset_room_state()

    # ------------------------------------------------------------------
    # Recepção (servidor -> cliente)
    # ------------------------------------------------------------------
    def poll(self) -> list[dict]:
        """Devolve as mensagens novas recebidas, sem bloquear.

        Pensado para o loop do jogo: chame a cada quadro e trate as
        mensagens retornadas (lista vazia se não chegou nada). Os
        atributos ``room``, ``snapshot``, ``is_host`` etc. já vêm
        atualizados.
        """
        with self._condition:
            messages = list(self._queue)
            self._queue.clear()
        # Coalesce estados atrasados: se o jogo ficou um tempo sem
        # poll() (menu, fala longa), só o snapshot mais novo importa
        # para dirigir — mas os eventos dos antigos (curva, item,
        # posição) são preservados, na ordem, no estado que sobra.
        coalesced: list[dict] = []
        pending_events: list = []
        for index, message in enumerate(messages):
            if message.get("type") == "state" and any(
                    m.get("type") == "state" for m in messages[index + 1:]):
                pending_events.extend(message.get("events") or [])
                continue
            if message.get("type") == "state" and pending_events:
                message = dict(message)
                message["events"] = pending_events + list(
                    message.get("events") or [])
                pending_events = []
            coalesced.append(message)
        return coalesced

    def wait_for(self, types, timeout: float = 5.0) -> dict | None:
        """Espera até chegar uma mensagem de um dos ``types`` pedidos.

        ``types`` pode ser um nome só (``"room_created"``) ou uma lista
        (``["room_created", "error"]``). Devolve a mensagem, ou ``None``
        se o tempo esgotar ou a conexão cair antes. Mensagens de outros
        tipos não são descartadas: continuam na fila para o :meth:`poll`.
        Útil nos menus e em testes; durante a corrida prefira o
        :meth:`poll` para não travar o jogo.
        """
        if isinstance(types, str):
            wanted = {types}
        else:
            wanted = set(types)
        deadline = time.monotonic() + max(0.0, float(timeout))
        with self._condition:
            while True:
                for message in list(self._queue):
                    if message.get("type") in wanted:
                        self._queue.remove(message)
                        return message
                # Conexão caiu e quem espera não pediu esse aviso:
                # devolve None já, sem gastar o timeout inteiro. O aviso
                # continua na fila para o poll() anunciar a queda.
                if any(m.get("type") == "disconnected"
                       for m in self._queue):
                    return None
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._condition.wait(timeout=remaining)

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_name(name: str) -> str:
        """Limpa o nome do jogador e garante que ele não esteja vazio."""
        cleaned = (name or "").strip()
        if not cleaned:
            raise NetError("Informe seu nome para entrar na sala.")
        return cleaned

    def _reset_room_state(self) -> None:
        """Apaga o estado da sala/corrida (ao conectar e ao sair da sala)."""
        self.player_id = None
        self.room_code = None
        self.is_host = False
        self.is_ready = False
        self.ready = False
        self.room = None
        self.room_track_index = None
        self.room_laps = None
        self.room_difficulty = None
        self.snapshot = None
        self.results = None
        self.last_error = None
        self._last_snapshot_seq = None

    def _send(self, message: dict,
              _deadline: float | None = None) -> None:
        """Envia uma mensagem JSON terminada em quebra de linha."""
        sock = self._socket
        if not self.connected or sock is None:
            raise NetError(
                "Você não está conectado ao servidor. "
                "Conecte-se antes de continuar.")
        data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        # Não enfileira atrás de um envio travado: input a 20 Hz
        # bloqueado no lock congela o jogo inteiro (stall). O
        # watchdog derruba o socket travado e libera o lock.
        lock_timeout = (0.25 if _deadline is None else
                        max(0.0, _deadline - time.monotonic()))
        if not self._send_lock.acquire(timeout=lock_timeout):
            raise NetError(
                "A conexão com o servidor está travada. "
                "Tentando reconectar.")
        try:
            if _deadline is not None:
                # Lock + sendall dividem o mesmo prazo (close()).
                try:
                    sock.settimeout(
                        max(0.01, _deadline - time.monotonic()))
                except OSError:
                    pass
            try:
                sock.sendall(data)
            except OSError:
                # NÃO enfileira "disconnected" aqui: quem decide entre
                # reconectar (vaga em graça) e avisar a queda é só a
                # thread receptora. Marcar disconnected num send que
                # falhou fazia o jogo sair para o menu mesmo com a
                # retomada automática prestes a funcionar (input a
                # 20 Hz e ping de manutenção passam por aqui). Só
                # derruba o transporte para acordar a receptora, que
                # entra no fluxo reconnecting/reconnected/disconnected.
                self._transport_dead(sock)
                raise NetError(
                    "A conexão com o servidor caiu. "
                    "Tente conectar de novo.") from None
        finally:
            self._send_lock.release()

    def _transport_dead(self, sock: socket.socket) -> None:
        """Derruba um socket morto para a thread receptora acordar.

        Não enfileira mensagem nenhuma e não mexe em ``connected``:
        a receptora é a única dona da decisão reconnect/disconnected.
        Socket que já não é o atual (troca de conexão/reconexão em
        andamento) é ignorado, para um envio atrasado não derrubar a
        conexão nova.
        """
        if sock is not self._socket:
            return
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def _receive_loop(self, sock: socket.socket,
                      generation: int) -> None:
        """Thread receptora: lê linhas JSON e enfileira cada mensagem.

        Se a conexão cair sem ser proposital e houver vaga retomável
        (sala + token), tenta reconectar sozinha com espera crescente
        e enfileira ``reconnecting``/``reconnected`` para o jogo
        anunciar por voz; ``disconnected`` só vem se a retomada
        falhar de vez (graça expirada/servidor fora).

        Watchdog half-open/stall: silêncio total, ping sem pong ou
        estados da corrida parados além de ``_STALL_TIMEOUT_SECONDS``
        declaram a conexão morta mesmo sem FIN/RST — antes, um
        servidor/rede que parava de responder sem fechar o socket
        deixava o jogo esperando para sempre, sem reconectar.
        """
        buffer = b""
        while True:
            try:
                while True:
                    if (self._closing and not self._awaiting_left) \
                            or generation != self._generation:
                        # Fecha o socket da sessão: sem isto ele
                        # era coletado sem close() (ResourceWarning)
                        # quando a receptora saía por fechamento.
                        self._close_quietly(sock)
                        return
                    try:
                        chunk = sock.recv(65536)
                    except socket.timeout:
                        if (self._closing
                                and not self._awaiting_left) \
                                or generation != self._generation:
                            self._close_quietly(sock)
                            return
                        now = time.monotonic()
                        silence = now - self._last_received_at
                        ping_age = (
                            now - self._unanswered_ping_at
                            if self._unanswered_ping_at is not None
                            else 0.0)
                        snap_state = (self.snapshot or {}).get("state")
                        state_age = (
                            now - self._last_state_at
                            if self._last_state_at is not None
                            and snap_state in ("countdown", "racing")
                            else 0.0)
                        if (silence >= _STALL_TIMEOUT_SECONDS
                                or ping_age >= _STALL_TIMEOUT_SECONDS
                                or state_age >= _STALL_TIMEOUT_SECONDS):
                            raise ConnectionError(
                                "watchdog: conexão sem resposta")
                        if (silence >= _SILENCE_PROBE_SECONDS
                                and now - self._last_probe_at
                                >= _PROBE_INTERVAL_SECONDS):
                            self._last_probe_at = now
                            try:
                                self.send_ping()
                            except NetError:
                                raise ConnectionError from None
                        continue
                    if not chunk:
                        break  # servidor fechou a conexão
                    self._last_received_at = time.monotonic()
                    buffer += chunk
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        self._handle_line(line, generation)
                    if len(buffer) > _MAX_BUFFER_BYTES:
                        break  # servidor mandando lixo sem fim
            except (OSError, ConnectionError):
                pass  # queda de rede ou close() durante a leitura
            if self._closing or generation != self._generation:
                self._close_quietly(sock)
                return
            buffer = b""
            # Conexão morta: fecha o socket antigo antes de
            # reconectar (senão ele vazava sem close()).
            self._close_quietly(sock)
            resumed = self._try_reconnect(generation)
            if resumed is None:
                if not self._closing and generation == self._generation:
                    self._mark_disconnected()
                return
            sock, buffer = resumed

    def _try_reconnect(self, generation: int):
        """Tenta retomar a vaga; devolve (socket, resto do buffer)."""
        if not (self._host and self.room_code and self.player_id
                and self.resume_token):
            return None
        if self._grace_known and not self._reconnect_grace:
            return None  # servidor sem graça: retomada é impossível
        # Qualquer "disconnected" já na fila é prematuro por definição
        # (ainda vamos tentar retomar): descarta para o jogo não sair
        # para o menu antes do "reconnected".
        with self._condition:
            self._queue = deque(
                m for m in self._queue if m.get("type") != "disconnected")
            self._disconnect_notified = False
        self.connected = False
        self.reconnecting = True
        self._enqueue({"type": "reconnecting"})
        # Episódio novo: o mesmo resume_id vai em todas as
        # retentativas, para o servidor reconhecer a retentativa
        # idempotente quando um ``resumed`` atrasar/se perder e o
        # token já tiver rodado (sem isto, resume_expired definitivo
        # com a vaga ainda guardada).
        self._resume_episode_id = uuid.uuid4().hex
        self._resume_episode_secret = secrets.token_urlsafe(32)
        episode_started = time.monotonic()
        # Teto DURO do episódio (rodada 5): nenhuma tentativa --
        # connect, espera do resumed, challenge -- passa dele. A
        # tentativa final no fim do orçamento somava ~15 s além
        # dos 120 s (connect 3 + espera 3 + challenges 3x3).
        episode_cap = episode_started + _MAX_RECONNECT_BUDGET_SECONDS
        # Orçamento segue a janela do servidor (detecção + graça),
        # não só a graça: ela começa quando o servidor percebe a
        # queda, depois de nós. Recusa explícita encerra antes.
        deadline = min(time.monotonic() + self._reconnect_budget(),
                       episode_cap)
        delay = 0.5
        final_attempt_done = False
        try:
            while (not self._closing
                   and generation == self._generation):
                if time.monotonic() >= episode_cap:
                    break  # teto duro do episódio
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    if final_attempt_done:
                        break
                    # Última tentativa bem no fim da janela: o
                    # backoff não pode dormir além do prazo e pular
                    # a chance de pousar antes de a graça expirar.
                    final_attempt_done = True
                else:
                    # Espera interrompível e limitada ao prazo:
                    # close() acorda na hora e a geração nova impede
                    # ressuscitar a sessão fechada.
                    if self._close_event.wait(min(
                            delay, remaining,
                            max(0.0, episode_cap
                                - time.monotonic()))):
                        return None
                    if self._closing or generation != self._generation:
                        return None
                delay = min(delay * 2, 5.0)
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                # Connect/espera também dentro do teto do episódio.
                sock.settimeout(max(0.01, min(
                    3.0, episode_cap - time.monotonic())))
                try:
                    sock.connect((self._host, self._port))
                    if self._closing or generation != self._generation:
                        sock.close()
                        return None
                    sock.settimeout(max(0.01, min(
                        _SOCKET_TIMEOUT,
                        episode_cap - time.monotonic())))
                    _enable_keepalive(sock)
                    self._socket = sock
                    self.connected = True
                    self._resume_result = None
                    self._send({"type": "hello",
                                "version": PROTOCOL_VERSION})
                    def send_resume(reveal_index=None):
                        try:
                            sock.settimeout(max(0.01, min(
                                _SOCKET_TIMEOUT,
                                episode_cap - time.monotonic())))
                        except OSError:
                            pass
                        message = {"type": "resume",
                                   "code": self.room_code,
                                   "player_id": self.player_id,
                                   "resume_token": self.resume_token,
                                   "resume_id": self._resume_episode_id,
                                   "version": PROTOCOL_VERSION}
                        message.update(
                            self._resume_proof_fields(reveal_index))
                        self._send(message)

                    send_resume()
                    buffer = b""
                    challenges = 0
                    wait_until = min(
                        time.monotonic() + _RESUME_WAIT_SECONDS,
                        episode_cap)
                    while (time.monotonic() < wait_until
                           and not self._closing
                           and generation == self._generation):
                        if isinstance(self._resume_result, tuple):
                            # resume_challenge: revela a prova do
                            # índice esperado na mesma conexão e
                            # espera o resumed de novo.
                            _tag, proof_index = self._resume_result
                            self._resume_result = None
                            challenges += 1
                            if challenges > 3:
                                break  # servidor em loop de challenge
                            send_resume(proof_index)
                            wait_until = min(
                                time.monotonic()
                                + _RESUME_WAIT_SECONDS,
                                episode_cap)
                            continue
                        if self._resume_result is not None:
                            break
                        try:
                            sock.settimeout(max(0.01, min(
                                _SOCKET_TIMEOUT,
                                wait_until - time.monotonic())))
                            chunk = sock.recv(65536)
                        except socket.timeout:
                            continue  # até wait_until, não 1 timeout só
                        if not chunk:
                            break
                        self._last_received_at = time.monotonic()
                        buffer += chunk
                        while b"\n" in buffer:
                            line, buffer = buffer.split(b"\n", 1)
                            self._handle_line(line, generation)
                    if self._resume_result is True:
                        if self._closing or generation != self._generation:
                            sock.close()
                            return None
                        now = time.monotonic()
                        try:
                            self._peer_ip = sock.getpeername()[0]
                        except OSError:
                            pass
                        self._last_ping_at = now
                        self._last_received_at = now
                        self._last_probe_at = 0.0
                        self._unanswered_ping_at = None
                        self._last_state_at = now
                        # Retomada deu certo: uma queda futura tem de
                        # avisar de novo, e nenhum "disconnected" velho
                        # pode chegar ao jogo depois do "reconnected".
                        with self._condition:
                            self._queue = deque(
                                m for m in self._queue
                                if m.get("type") != "disconnected")
                            self._disconnect_notified = False
                        self._enqueue({"type": "reconnected",
                                       "latency_ms": self.latency_ms})
                        try:
                            # Confirma a sessão viva no servidor já
                            # (e mede a latência): duplicado atrasado
                            # do episódio não pode confundir esta
                            # conexão com uma tentativa abandonada.
                            self.send_ping()
                        except NetError:
                            pass
                        return sock, buffer
                    # "retry" (resume_in_progress: duplicado do
                    # episódio com sessão viva no servidor) cai no
                    # fechamento da tentativa abaixo e tenta de
                    # novo após o backoff, com o mesmo token.
                    if self._resume_result is False:
                        # Servidor recusou (vaga expirou/token rodado):
                        # fecha o socket da tentativa em vez de vazar
                        # a conexão aberta no servidor até o idle.
                        self.connected = False
                        if self._socket is sock:
                            self._socket = None
                        sock.close()
                        return None
                except (OSError, NetError):
                    pass
                if self._resume_result == "retry":
                    # resume_in_progress/rate_limited com prazo do
                    # servidor: honra o retry_after e estende o
                    # orçamento até o prazo informado (teto
                    # absoluto), em vez de desistir no orçamento
                    # original com a vaga ainda retomável.
                    deadline, delay = self._extend_reconnect_deadline(
                        deadline, episode_started, delay)
                    self._resume_result = None
                self.connected = False
                try:
                    sock.close()
                except OSError:
                    pass
                if self._socket is sock:
                    self._socket = None
            return None
        finally:
            if generation == self._generation:
                self.reconnecting = False

    def _extend_reconnect_deadline(self, deadline: float,
                                   episode_started: float,
                                   delay: float) -> tuple[float, float]:
        """Estende o orçamento pelo retry_after/prazo do servidor."""
        now = time.monotonic()
        cap = episode_started + _MAX_RECONNECT_BUDGET_SECONDS
        retry_after = self._resume_retry_after
        if retry_after is not None:
            # Dorme no máximo 35 s por vez (reconfere), mas o
            # orçamento estende pelo retry_after INTEIRO: com
            # espera maior que 35 s (rate_limited de janela
            # longa) ele acabava antes de poder retentar.
            delay = max(0.5, min(retry_after, 35.0))
            deadline = max(deadline,
                           min(now + retry_after
                               + _RESUME_WAIT_SECONDS + 3.0, cap))
        if self._resume_deadline_in is not None:
            deadline = max(deadline,
                           min(now + self._resume_deadline_in, cap))
        self._resume_retry_after = None
        self._resume_deadline_in = None
        return deadline, delay

    def _enqueue(self, message: dict) -> None:
        """Enfileira com teto: descarta os ``state`` mais antigos."""
        with self._condition:
            while len(self._queue) >= _MAX_QUEUE_MESSAGES:
                for old in list(self._queue):
                    if old.get("type") == "state":
                        self._queue.remove(old)
                        break
                else:
                    self._queue.popleft()
            self._queue.append(message)
            self._condition.notify_all()

    def _handle_line(self, line: bytes,
                     generation: int | None = None) -> None:
        """Interpreta uma linha recebida; linhas inválidas são ignoradas."""
        if generation is not None and generation != self._generation:
            return  # resto de uma conexão antiga já substituída
        line = line.strip()
        if not line:
            return
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            # JSON profundo ([[[...]]]) levanta RecursionError no
            # parser: linha inválida é ignorada e a thread de
            # leitura segue viva para a próxima (reconexão incl.).
            return
        if not isinstance(message, dict) or not isinstance(
                message.get("type"), str) \
                or len(message["type"]) > 40:
            return
        if self._is_legacy_hello_error(message):
            # Servidor antigo, sem handshake: ele recusou o "hello" como
            # tipo desconhecido, mas o resto do protocolo é o mesmo.
            # Ignora esse erro para não assustar o jogador à toa.
            return
        # Estado velho/repetido (seq que não avança) não volta no
        # tempo a narração nem o volante; eventos dele já foram
        # ouvidos quando ele era o mais novo.
        if message.get("type") == "state":
            snap = message.get("snapshot")
            seq = snap.get("seq") if isinstance(snap, dict) else None
            if isinstance(seq, int) and not isinstance(seq, bool):
                if (self._last_snapshot_seq is not None
                        and seq <= self._last_snapshot_seq):
                    return
                self._last_snapshot_seq = seq
            self._last_state_at = time.monotonic()
            if (time.monotonic() - self._last_ping_at
                    >= _LATENCY_PING_SECONDS):
                try:
                    self.send_ping()
                except NetError:
                    pass
        if isinstance(message.get("snapshot"), dict):
            _cap_snapshot(message["snapshot"])
        if isinstance(message.get("room"), dict):
            _cap_room(message["room"])
        if isinstance(message.get("events"), list):
            message["events"] = message["events"][:_MAX_EVENTS]
        if "results" in message:
            message["results"] = _safe_results(message.get("results"))
        if "dnf" in message:
            message["dnf"] = _safe_dnf(message.get("dnf"))
        if isinstance(message.get("message"), str):
            message["message"] = message["message"][:200]
        if isinstance(message.get("name"), str):
            message["name"] = message["name"][:40]
        self._update_state(message)
        if (message.get("type") == "error"
                and message.get("code") in ("resume_in_progress",
                                            "resume_challenge",
                                            "rate_limited")
                and self.reconnecting):
            return  # sinal interno de retentativa, não erro p/ o jogo
        self._enqueue(message)
        if message.get("type") == "resumed" and message.get("results"):
            # Retomada depois do fim da corrida: o servidor manda os
            # resultados no resumed; reemite como race_finished para
            # o jogo mostrar a classificação pelo caminho normal.
            self._enqueue({"type": "race_finished",
                           "results": _safe_results(
                               message.get("results")),
                           "snapshot": message.get("snapshot"),
                           "dnf": _safe_dnf(message.get("dnf"))})

    def _is_legacy_hello_error(self, message: dict) -> bool:
        if message.get("type") != "error" or self.server_version is not None:
            return False
        text = _safe_text(message.get("message"), 200).lower()
        return "hello" in text and ("desconhecido" in text
                                    or "unknown" in text)

    def _apply_room(self, room: dict) -> None:
        """Atualiza sala/pista/voltas/anfitrião a partir do estado da sala."""
        self.room = _cap_room(room)
        if isinstance(room.get("code"), str):
            self.room_code = room["code"].strip()[:12]
        self._apply_track_fields(room)
        players = room.get("players")
        if isinstance(players, list) and self.player_id is not None:
            mine = next((p for p in players
                         if isinstance(p, dict)
                         and p.get("id") == self.player_id), None)
            if mine is not None:
                # É aqui que a migração de anfitrião aparece: se o
                # anfitrião saiu, o room_update marca este jogador.
                self.is_host = bool(mine.get("is_host"))
                self.is_ready = bool(mine.get("ready"))
                self.ready = self.is_ready
            elif players:
                # Não estou mais na lista da sala: não sou anfitrião.
                self.is_host = False
                self.is_ready = False
                self.ready = False
        host_id = _safe_id(room.get("host_id"))
        if host_id is not None and self.player_id is not None:
            self.is_host = host_id == self.player_id

    def _apply_track_fields(self, data: dict) -> None:
        """Guarda track_index/laps/difficulty vindos da sala ou snapshot."""
        track_index = data.get("track_index")
        if isinstance(track_index, int) \
                and not isinstance(track_index, bool):
            self.room_track_index = max(-1000, min(1000, track_index))
        laps = data.get("laps")
        if isinstance(laps, int) and not isinstance(laps, bool):
            # Anúncio de voltas limitado: 1..10.
            self.room_laps = max(1, min(10, laps))
        difficulty = _safe_text(data.get("difficulty"), 24)
        if difficulty:
            self.room_difficulty = difficulty

    def _apply_snapshot(self, snapshot: dict) -> None:
        self.snapshot = _cap_snapshot(snapshot)
        self._apply_track_fields(snapshot)

    @staticmethod
    def _finite_positive(raw) -> float | None:
        """Float finito > 0 com teto; inf/NaN/lixo viram None."""
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        try:
            value = float(raw)
        except OverflowError:
            return _MAX_RECONNECT_BUDGET_SECONDS \
                if raw > 0 else None
        if not math.isfinite(value) or value <= 0:
            return None
        return min(value, _MAX_RECONNECT_BUDGET_SECONDS)

    def _apply_grace(self, message: dict) -> None:
        """Guarda a graça/janela de reconexão informadas pelo servidor.

        Graça inf/NaN de servidor quebrado vira "sem graça" (nunca
        orçamento infinito); janela inválida é ignorada.
        """
        if "reconnect_grace" in message:
            self._grace_known = True
            self._reconnect_grace = self._finite_positive(
                message.get("reconnect_grace"))
        if "reconnect_window" in message:
            self._reconnect_window = self._finite_positive(
                message.get("reconnect_window"))

    def _reconnect_budget(self) -> float:
        """Quanto tempo tentar retomar antes de anunciar a queda.

        A graça do servidor só começa quando ELE percebe a queda
        (silêncio de corrida/idle), depois de o cliente perceber:
        orçamento = graça+2 acabava antes de a graça terminar.
        Com a janela total informada (detecção + graça), tenta até
        ela acabar (+ margem p/ a última tentativa pousar); sem
        ela, graça + margem de detecção/backoff/tentativa.
        """
        if self._reconnect_window:
            budget = self._reconnect_window + 5.0
        elif self._grace_known and self._reconnect_grace:
            budget = self._reconnect_grace + _RECONNECT_MARGIN_SECONDS
        else:
            budget = _RECONNECT_MAX_SECONDS
        return min(budget, _MAX_RECONNECT_BUDGET_SECONDS)

    def _update_state(self, message: dict) -> None:
        """Atualiza os atributos públicos a partir de uma mensagem."""
        kind = message.get("type")
        if kind == "left":
            self._left_confirmed.set()
        elif kind == "hello_ack":
            version = message.get("version")
            if isinstance(version, int) and not isinstance(version, bool):
                self.server_version = version
            if self.server_version != PROTOCOL_VERSION:
                text = (f"Versão do protocolo incompatível: o servidor "
                        f"usa a versão "
                        f"{str(message.get('version'))[:24]!r} e o "
                        f"jogo usa a versão {PROTOCOL_VERSION}. Atualize "
                        "o jogo (ou o servidor) para a mesma versão.")
                self.last_error = text
                message.clear()
                message.update({"type": "error", "message": text})
                sock = self._socket
                if sock is not None:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
        elif kind == "pong":
            self._unanswered_ping_at = None
            stamp = message.get("t")
            if isinstance(stamp, (int, float)) \
                    and not isinstance(stamp, bool):
                try:
                    stamp_value = float(stamp)
                except OverflowError:
                    stamp_value = None
                # Latência em faixa física: carimbo velho/hostil
                # não vira "latência de 10^15 ms" na fala.
                rtt = _safe_float(
                    (time.monotonic() - stamp_value) * 1000,
                    lo=0.0, hi=10000.0) \
                    if stamp_value is not None else None
                if rtt is None:
                    return
                if self.latency_ms is None:
                    self.latency_ms = rtt
                    self.jitter_ms = 0.0
                else:
                    self.jitter_ms = (0.8 * (self.jitter_ms or 0.0)
                                      + 0.2 * abs(rtt - self.latency_ms))
                    self.latency_ms = 0.8 * self.latency_ms + 0.2 * rtt
        elif kind == "resumed":
            self._resume_result = True
            if "player_id" in message:
                self.player_id = _safe_id(message["player_id"])
            if "code" in message:
                self.room_code = _safe_text(message["code"], 12)
            if "is_host" in message:
                self.is_host = bool(message["is_host"])
            if isinstance(message.get("resume_token"), str):
                self.resume_token = message["resume_token"]
            self._apply_grace(message)
            if isinstance(message.get("room"), dict):
                self._apply_room(message["room"])
            if isinstance(message.get("snapshot"), dict):
                self._last_snapshot_seq = None
                self._apply_snapshot(message["snapshot"])
            if message.get("results"):
                self.results = _safe_results(message.get("results"))
            elif message.get("state") == "racing":
                self.results = None  # revanche já rolando: limpa o velho
        elif kind in ("room_created", "joined"):
            if "player_id" in message:
                self.player_id = _safe_id(message["player_id"])
            if "code" in message:
                self.room_code = _safe_text(message["code"], 12)
            if "is_host" in message:
                self.is_host = bool(message["is_host"])
            version = message.get("version")
            if isinstance(version, int) and not isinstance(version, bool):
                self.server_version = version
            if isinstance(message.get("resume_token"), str):
                self.resume_token = message["resume_token"]
            self._apply_grace(message)
            if isinstance(message.get("room"), dict):
                self._apply_room(message["room"])
        elif kind == "room_update":
            # Sem player_id (fora de sala), é resto de uma sala antiga
            # já deixada: não ressuscita código/anfitrião dela.
            if self.player_id is not None:
                if isinstance(message.get("room"), dict):
                    self._apply_room(message["room"])
                if "is_host" in message:
                    self.is_host = bool(message["is_host"])
        elif kind in ("race_started", "state"):
            if kind == "race_started":
                self._last_snapshot_seq = None
                self._last_state_at = time.monotonic()
                self.results = None  # corrida nova, resultado velho fora
            if self.player_id is not None and isinstance(
                    message.get("snapshot"), dict):
                self._apply_snapshot(message["snapshot"])
        elif kind == "race_finished":
            if self.player_id is not None:
                if "results" in message:
                    self.results = _safe_results(
                        message.get("results"))
                if isinstance(message.get("snapshot"), dict):
                    self._apply_snapshot(message["snapshot"])
        elif kind == "error":
            self.last_error = _safe_text(message.get("message"), 200)
            if self.reconnecting:
                # Código estável do servidor; texto só como reserva
                # para servidor antigo. rate_limited NÃO encerra a
                # retomada: continua tentando dentro da graça.
                code = message.get("code")
                if code == "resume_challenge":
                    index = message.get("proof_index")
                    if isinstance(index, int) \
                            and not isinstance(index, bool) \
                            and 0 <= index <= 10000:
                        self._resume_result = ("challenge", index)
                elif code in ("resume_in_progress", "rate_limited"):
                    # Duplicado do episódio (sessão viva ou tentativa
                    # anterior half-open) / espera anti-força-bruta:
                    # retenta com o mesmo token/episódio honrando o
                    # retry_after e o prazo informados, estendendo
                    # o orçamento (ver _extend_reconnect_deadline).
                    self._resume_result = "retry"
                    for field, attr in (
                            ("retry_after", "_resume_retry_after"),
                            ("resume_deadline_in",
                             "_resume_deadline_in")):
                        value = self._finite_positive(
                            message.get(field))
                        if value is not None:
                            setattr(self, attr, value)
                elif code in ("resume_expired",
                              "version_mismatch") or (
                        code is None and "retomar" in self.last_error):
                    self._resume_result = False

    def _mark_disconnected(self) -> None:
        """Marca a queda e enfileira ``disconnected`` uma única vez."""
        self.connected = False
        with self._condition:
            if not self._disconnect_notified and not self._closing:
                self._disconnect_notified = True
                self._queue.append({"type": "disconnected",
                                    "latency_ms": self.latency_ms})
            self._condition.notify_all()
