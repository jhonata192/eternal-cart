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
    {"type":"resume","code":...,"player_id":...,"resume_token":...,
     "resume_id":<nonce do episódio>,"version":1}  (retomada idempotente)
    {"type":"abandon_resume",...idem...}  (close() durante a retomada:
     libera a vaga na hora; resposta {"type":"left"})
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
online é permitido); entrar durante a corrida é recusado, mas após o fim
(``finished``, aguardando revanche) é permitido e o novo jogador já entra
na revanche; desconexão remove o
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
(fila de saída limitada e buffer de envio pequeno: enviar nunca bloqueia
quem faz broadcast e quem para de ler é desconectado em poucos segundos)
e, durante a corrida, uma thread de tick por sala a 20 Hz com passo fixo
e recuperação de atraso (ticks atrasados rodam em seguida, até um teto,
para a taxa média do broadcast se manter em 20 Hz sob carga). O snapshot
é serializado uma única vez por tick para todos os jogadores. A
simulação em si fica em ``kart_acessivel.race.OnlineRace`` e as
pistas em ``kart_acessivel.track.get_tracks()``; este módulo só cuida de
rede e salas.
"""

from __future__ import annotations

import base64
import json
import logging
import math
import hashlib
import hmac
import random
import secrets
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
    "DEFAULT_RECONNECT_GRACE", "MAX_INPUTS_PER_SECOND",
]

log = logging.getLogger(__name__)

#: Versão atual do protocolo de rede (campo ``version`` do handshake).
PROTOCOL_VERSION = 1

DEFAULT_HOST = "0.0.0.0"  # IPv4: todas as redes locais.
DEFAULT_PORT = 8765
MAX_PLAYERS = 8
TICK_HZ = 20.0
MAX_CATCHUP_TICKS = 4  # Ticks de recuperação por acordada do loop de tick
                       # (atraso maior é descartado, sem "teleporte").
MAX_LINE_BYTES = 64 * 1024  # Tamanho máximo de uma mensagem do cliente.
MAX_NAME_LEN = 24
MIN_LAPS = 1
MAX_LAPS = 10

# Limites/tempos padrão (todos configuráveis no construtor de KartServer).
DEFAULT_DNF_TIMEOUT = 60.0   # s após o 1º terminar para encerrar com DNF.
DEFAULT_INPUT_TIMEOUT = 2.0  # s sem input novo -> comando neutro.
DEFAULT_IDLE_TIMEOUT = 30.0   # s sem nenhuma mensagem -> desconecta.
                              # O NetClient sonda com ping após ~4 s
                              # de silêncio, então 30 s não derruba quem
                              # espera na sala; 180 s fazia a janela de
                              # retomada (detecção + graça) durar 210 s.
DEFAULT_SEND_TIMEOUT = 2.0   # s para enviar a um cliente antes de cortá-lo.
MAX_CONNECTIONS = 64         # conexões TCP simultâneas.
MAX_ROOMS = 32               # salas simultâneas.
MAX_MESSAGES_PER_SECOND = 120  # por conexão (input a 20 Hz cabe folgado).
MAX_INPUTS_PER_SECOND = 60    # inputs/s por jogador (jogo envia a 20 Hz;
                               # excesso é descartado, sem erro falado).
DEFAULT_RECONNECT_GRACE = 30.0  # s que a vaga/kart ficam guardados após
                                # uma queda (não após saída proposital),
                                # para reconectar com o token de retomada.
MAX_RECONNECT_GRACE = 3600.0    # teto da graça: inf/gigante viraria
                                # Timer/orçamento infinito no cliente.
MAX_RECONNECT_WINDOW = 3600.0   # teto da janela total (detecção+graça)
                                # informada ao cliente p/ o orçamento.
RESUME_IDEMPOTENCY_WINDOW = 60.0  # teto da validade do token anterior
                                # (duplicado do mesmo episódio) e do
                                # tombstone de abandono: cobre a
                                # retentativa/detecção sem virar um
                                # segundo token válido por minutos.
JOIN_FAILURE_LIMIT = 5       # códigos errados por conexão na janela...
JOIN_IP_FAILURE_LIMIT = 20   # ...e por IP (somando as conexões dele)...
JOIN_FAILURE_WINDOW = 60.0   # ...nesta janela, em segundos; depois, espera.
MAX_OUTBOX_MESSAGES = 64     # fila de saída por cliente (cliente lento cai:
                             # 64 mensagens ≈ 3,2 s de estados a 20 Hz).
RACE_SILENCE_TIMEOUT = 15.0  # s sem nenhuma mensagem durante a
                             # corrida (input vai a 20 Hz, ping a
                             # cada ~2 s) = par half-open/morto:
                             # derruba e entra a graça de retomada,
                             # sem esperar o idle_timeout.
SEND_BUFFER_BYTES = 16 * 1024  # SO_SNDBUF por cliente: buffer de kernel
                             # pequeno faz o cliente que não lê travar o
                             # envio em ~1 s (e cair pelo send_timeout/fila),
                             # em vez de absorver minutos de estados no
                             # buffer padrão do sistema operacional.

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


def _finite_positive(raw: object, cap: float | None = None) -> float | None:
    """Float finito > 0 (com teto opcional); inf/NaN/lixo viram None.

    Sem isto, ``reconnect_grace=inf`` passava no ``> 0``, ia para o
    JSON como ``Infinity`` (inválido) e virava Timer/orçamento
    infinito dos dois lados.
    """
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return min(value, cap) if cap is not None else value


def _clean_resume_id(raw: object) -> str | None:
    """``resume_id`` do episódio de reconexão (nonce do cliente)."""
    if isinstance(raw, str) and 0 < len(raw) <= 64:
        return raw
    return None


def _token_match(player: "_Client", digest: str,
                 resume_id: str | None) -> str | None:
    """``"current"``/``"prev"`` se o token prova posse da vaga.

    O token anterior só vale junto do ``resume_id`` do episódio que
    o rodou e dentro da janela: é a retentativa idempotente de um
    ``resumed`` perdido, não um segundo token permanente.
    """
    if player.resume_token_hash is not None and hmac.compare_digest(
            digest, player.resume_token_hash):
        return "current"
    if (resume_id is not None
            and player.prev_resume_id is not None
            and hmac.compare_digest(resume_id, player.prev_resume_id)
            and player.prev_resume_token_hash is not None
            and hmac.compare_digest(digest,
                                    player.prev_resume_token_hash)
            and time.monotonic() < player.prev_resume_until):
        return "prev"
    return None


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
    """Versão serializável de ``value`` (só usada se o dumps direto falhar)."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _dumps(message: object) -> bytes:
    """Serializa uma mensagem (JSON + newline) uma única vez.

    Caminho rápido: ``json.dumps`` direto. Se a corrida devolver algo não
    serializável, sanitiza com :func:`_jsonable` e tenta de novo — sem
    pagar um dumps de teste a cada mensagem do broadcast.
    """
    try:
        text = json.dumps(message, ensure_ascii=False)
    except (TypeError, ValueError):
        text = json.dumps(_jsonable(message), ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def _version_ok(raw: object) -> bool:
    """``True`` se ``raw`` é exatamente a versão atual do protocolo."""
    return (isinstance(raw, int) and not isinstance(raw, bool)
            and raw == PROTOCOL_VERSION)


def _peer_window_closed(sock: socket.socket) -> bool:
    """``True`` se o cliente parou de ler e a janela TCP dele fechou.

    Só no Linux (``TCP_INFO``): janela de recepção zerada com dados
    ainda não enviados significa que o buffer do cliente encheu — ele
    está vários segundos atrasado nos estados e não vai se recuperar
    em tempo útil. Detectar isso corta o cliente lento na hora, sem
    esperar o ``send_timeout`` do envio bloqueado. Em outras
    plataformas devolve ``False`` e valem a fila limitada e o timeout.
    """
    tcp_info = getattr(socket, "TCP_INFO", None)
    if tcp_info is None:
        return False
    try:
        data = sock.getsockopt(socket.IPPROTO_TCP, tcp_info, 256)
    except OSError:
        return False
    if len(data) < 232:  # struct tcp_info antiga/curta demais
        return False
    # Offsets estáveis do struct tcp_info do kernel (só cresce no fim):
    # tcpi_notsent_bytes em 144, tcpi_snd_wnd em 228.
    notsent = int.from_bytes(data[144:148], "little")
    snd_wnd = int.from_bytes(data[228:232], "little")
    return snd_wnd == 0 and notsent > 0


def _peer_silent(sock: socket.socket) -> bool:
    """``True`` se o par parou de confirmar (ACK) dados enviados.

    Distingue half-open/morto (rede caiu, sem RST: nada é confirmado)
    de leitor lento (kernel do par confirma tudo, só a janela fecha).
    O primeiro merece graça de reconexão; o segundo é corte sem graça.
    Só no Linux (``TCP_INFO``); fora dele devolve ``False`` e vale o
    comportamento anterior (timeout de envio = corte).
    """
    tcp_info = getattr(socket, "TCP_INFO", None)
    if tcp_info is None:
        return False
    try:
        data = sock.getsockopt(socket.IPPROTO_TCP, tcp_info, 256)
    except OSError:
        return False
    if len(data) < 60:
        return False
    # tcpi_unacked em 24, tcpi_last_ack_recv (ms) em 56.
    unacked = int.from_bytes(data[24:28], "little")
    last_ack_recv = int.from_bytes(data[56:60], "little")
    return unacked > 0 and last_ack_recv > 1500


def _enable_keepalive(sock: socket.socket) -> None:
    """TCP keepalive: par que some sem FIN/RST é percebido pelo SO
    em ~20 s (lobby inclusive), em vez de segurar vaga/anfitrião
    até o idle_timeout. Nunca fatal."""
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
                 "_sender_thread", "_last_rate_error_at",
                 "_closed_window_ticks", "connected", "resume_token_hash",
                 "prev_resume_token_hash", "prev_resume_id",
                 "prev_resume_until",
                 "last_input_seq", "input_times", "offline_since",
                 "resume_timer", "cut_by_server")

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
        self._closed_window_ticks = 0  # ticks seguidos com janela fechada
        self.connected = True       # False = caiu, vaga em período de graça
        self.resume_token_hash: str | None = None  # só o hash do token
        # Retomada idempotente: hash do token ANTERIOR + resume_id do
        # episódio que o rodou. Se o ``resumed`` se perder/atrasar, a
        # retentativa com o token antigo + mesmo resume_id retoma de
        # novo recebendo o MESMO token já emitido (derivado, sem
        # rodar de novo); token antigo sozinho (replay) é recusado e
        # duplicado com a sessão viva não derruba a sessão.
        self.prev_resume_token_hash: str | None = None
        self.prev_resume_id: str | None = None
        self.prev_resume_until: float = 0.0
        self.last_input_seq: int | None = None     # anti-replay de input
        self.input_times: deque[float] = deque()   # limite de inputs/s
        self.offline_since: float | None = None
        self.resume_timer: threading.Timer | None = None
        self.cut_by_server = False  # lento demais: sem graça de retomada
        try:
            # Vale para recv (acorda p/ checar ociosidade) e sendall
            # (cliente que não lê é cortado em vez de travar a sala).
            sock.settimeout(max(0.1, float(send_timeout)))
        except (OSError, ValueError):
            pass
        try:
            # Buffer de envio pequeno de propósito: com o buffer padrão
            # (megabytes), um cliente que para de ler absorve ~1 minuto
            # de estados no kernel antes de o sendall travar e o
            # send_timeout cortar a conexão. Com 16 KiB ele trava em
            # cerca de 1 s de estados e é desconectado logo em seguida
            # (timeout de envio ou fila de saída cheia). Para quem lê
            # normalmente, 16 KiB sobra: são ~1-2 KiB a 20 Hz.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                            SEND_BUFFER_BYTES)
        except OSError:
            pass
        self._sender_thread = threading.Thread(
            target=self._sender_loop, name=f"kart-send-{addr}", daemon=True)
        self._sender_thread.start()

    # -- envio -------------------------------------------------------------

    def send(self, message: dict) -> bool:
        """Enfileira a mensagem para envio; nunca bloqueia quem chama."""
        return self.send_bytes(_dumps(message))

    def send_bytes(self, data: bytes) -> bool:
        """Enfileira bytes já serializados (broadcast serializa 1 vez só).

        Nunca bloqueia quem chama: se a fila encher, o cliente é lento
        demais e é desconectado, sem travar a sala.
        """
        drop = False
        with self._out_cond:
            if self._closed or self.flush_closing or not self.alive:
                return False
            if len(self._outbox) >= MAX_OUTBOX_MESSAGES:
                # Cliente lento demais: corta ele, não a sala inteira.
                # Sem graça se ele confirma mas não lê (janela
                # fechada); se parou de confirmar (half-open/rede
                # caiu), é queda e a vaga entra na graça de retomada.
                self.cut_by_server = not _peer_silent(self.sock)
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

    def send_error(self, text: str, code: str | None = None) -> bool:
        message = {"type": "error", "message": text}
        if code:
            # Código estável p/ o cliente decidir sem depender do
            # texto (ex.: parar de tentar retomar vs. aguardar).
            message["code"] = code
        return self.send(message)

    def send_and_close(self, message: dict) -> bool:
        """Envia uma última mensagem (ex.: erro de versão) e fecha depois.

        A thread de envio fecha o socket ao esvaziar a fila, então o erro
        chega ao cliente antes da desconexão.
        """
        data = _dumps(message)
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
                except (socket.timeout, TimeoutError):
                    # Timeout de envio: leitor lento (confirma, janela
                    # fechada; caminho do Windows sem TCP_INFO) é
                    # corte sem graça. Par que parou de confirmar é
                    # half-open/queda de rede: graça de retomada,
                    # senão a reconexão do cliente encontra a vaga
                    # já removida e o disconnected vira definitivo.
                    self.cut_by_server = not _peer_silent(self.sock)
                    return
                except OSError:
                    return  # queda: corta só este cliente.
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
                 "closed", "finish_times", "finish_deadline", "dnf_ids",
                 "finished_entries", "dnf_entries", "snapshot_seq",
                 "last_results", "last_snapshot", "last_dnf")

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
        # player_id -> resultado de quem já terminou. Guardado à parte
        # para quem termina e desconecta continuar nos resultados (e o
        # prazo dos demais continuar valendo sem ele na corrida).
        self.finished_entries: dict[str, dict] = {}
        # player_id -> resultado DNF de quem saiu/caiu sem terminar
        # durante a corrida (graça expirada, leave, corte por
        # lentidão): sem isto ele sumia dos resultados finais.
        self.dnf_entries: dict[str, dict] = {}
        self.snapshot_seq = 0  # sequência dos snapshots (latência/ordem)
        # Resultado da última corrida encerrada, guardado para quem
        # estava offline em graça quando ela terminou retomar e
        # receber race_finished (antes: resumed sem snapshot nem
        # resultados e o jogo ficava preso na corrida encerrada).
        self.last_results: list[dict] | None = None
        self.last_snapshot: dict | None = None
        self.last_dnf: list[str] = []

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
                    "connected": p.connected,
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
                 join_failure_window: float | None = JOIN_FAILURE_WINDOW,
                 reconnect_grace: float | None = DEFAULT_RECONNECT_GRACE
                 ) -> None:
        self.host = host
        self.port = int(port)
        # Prazos sempre finitos: inf/NaN desligam o prazo opcional
        # (None) em vez de virar Timer/orçamento infinito ou JSON
        # inválido (``Infinity``) para o cliente.
        self.dnf_timeout = _finite_positive(dnf_timeout)
        self.input_timeout = _finite_positive(input_timeout)
        self.idle_timeout = _finite_positive(idle_timeout)
        self.send_timeout = max(
            0.1, _finite_positive(send_timeout) or DEFAULT_SEND_TIMEOUT)
        self.max_connections = max(1, int(max_connections))
        self.max_rooms = max(1, int(max_rooms))
        self.max_messages_per_second = max(1, int(max_messages_per_second))
        self.join_failure_limit = max(1, int(join_failure_limit))
        self.join_ip_failure_limit = max(1, int(join_ip_failure_limit))
        self.join_failure_window = max(
            0.1, _finite_positive(join_failure_window)
            or JOIN_FAILURE_WINDOW)
        self.reconnect_grace = _finite_positive(
            reconnect_grace, cap=MAX_RECONNECT_GRACE)
        self._listen_sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._lock = threading.Lock()  # protege _rooms/_clients/falhas IP
        self._rooms: dict[str, _Room] = {}
        self._clients: set[_Client] = set()
        self._join_failures_by_ip: dict[str, deque[float]] = {}
        # Vagas abandonadas de propósito (abandon_resume): hashes dos
        # tokens + prazo. Um resume em voo que chegue depois do
        # abandono não ressuscita a vaga liberada pelo close().
        self._abandoned: dict[tuple[str, str],
                              tuple[set[str], float]] = {}
        # Serializa resume x abandon_resume: sem isto, um abandono e
        # uma retomada em voo se cruzavam (o abandono identificava a
        # vaga, a retomada trocava o dono/token, e o abandono removia
        # o objeto antigo -- no-op -- deixando a vaga viva apesar do
        # close(), ou o tombstone chegava tarde demais). Com o lock,
        # quem chega primeiro vence por inteiro: abandonou, o resume
        # é barrado; retomou, o abandono acha a vaga nova pelo token
        # anterior+episódio e libera ela.
        self._resume_lock = threading.Lock()
        # Segredo p/ derivar o token de cada episódio de retomada:
        # duplicado do mesmo episódio (mesmo token apresentado +
        # mesmo resume_id) deriva o MESMO token emitido, então a
        # idempotência é real -- rodar a cada duplicado invalidava o
        # token que o cliente já guardava e matava a sessão.
        self._token_secret = secrets.token_bytes(32)
        self._rng = random.SystemRandom()

    @property
    def reconnect_window(self) -> float | None:
        """Janela total em que retomar ainda pode dar certo (s).

        A graça só começa quando o SERVIDOR percebe a queda, o que
        pode ser bem depois de o cliente perceber (silêncio de
        corrida/idle). O cliente usa esta janela (detecção + graça)
        como orçamento de retentativas; com graça+2 ele desistia
        antes de a graça do servidor sequer terminar.
        """
        if self.reconnect_grace is None:
            return None
        detection = max(RACE_SILENCE_TIMEOUT, self.idle_timeout or 0.0)
        return min(self.reconnect_grace + detection,
                   MAX_RECONNECT_WINDOW)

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
        current = threading.current_thread()
        # Espera o accept sair ANTES do retrato de clientes: senão
        # uma conexão aceita no meio do stop escapava do fechamento
        # (ou entrava em _clients depois da limpeza).
        if (self._accept_thread is not None
                and self._accept_thread is not current):
            self._accept_thread.join(timeout=2.0)
        self._accept_thread = None
        with self._lock:
            clients = list(self._clients)
            self._clients.clear()
            rooms = list(self._rooms.values())
            self._rooms.clear()
            self._join_failures_by_ip.clear()
            self._abandoned.clear()
        for room in rooms:
            with room.lock:
                room.closed = True
                for player in room.players:
                    if player.resume_timer is not None:
                        player.resume_timer.cancel()
                        player.resume_timer = None
        for client in clients:
            if isinstance(client, socket.socket):
                # Placeholder do accept (vaga reservada, _Client
                # ainda não criado): socket cru não tem
                # close(force=...) -- era o crash do stop().
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    client.close()
                except OSError:
                    pass
            else:
                client.close(force=True)
        for room in rooms:
            thread = room.tick_thread
            if thread is not None and thread is not current:
                thread.join(timeout=2.0)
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
                # stop() no meio do accept: não reserva nem serve
                # conexão nova depois do encerramento.
                stopping = self._stopping.is_set()
                full = len(self._clients) >= self.max_connections
                if not full and not stopping:
                    # Reserva a vaga já sob o lock: conferir e só
                    # adicionar depois deixava uma rajada de conexões
                    # passar do limite.
                    self._clients.add(sock)  # placeholder, trocado abaixo
            if stopping:
                try:
                    sock.close()
                except OSError:
                    pass
                break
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
            _enable_keepalive(sock)
            client = _Client(sock, addr, send_timeout=self.send_timeout)
            with self._lock:
                self._clients.discard(sock)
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
                        continue  # linhas vazias não contam como atividade
                    # Só linha completa conta para a ociosidade: gotejar
                    # bytes sem fechar a linha não segura a conexão.
                    client.last_seen = time.monotonic()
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
        if message["type"] in ("create_room", "join_room", "resume",
                               "abandon_resume") \
                and "version" in message \
                and not _version_ok(message.get("version")):
            client.send_and_close(
                {"type": "error", "code": "version_mismatch",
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
            "resume": self._on_resume,
            "abandon_resume": self._on_abandon_resume,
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
                {"type": "error", "code": "version_mismatch",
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

    @staticmethod
    def _unique_name(room: _Room, name: str) -> str:
        """Nome único na sala (dois "Ana" confundem a narração por voz)."""
        taken = {p.name.casefold() for p in room.players}
        if name.casefold() not in taken:
            return name
        for suffix in range(2, MAX_PLAYERS + 2):
            candidate = f"{name[:MAX_NAME_LEN - 4]} ({suffix})"
            if candidate.casefold() not in taken:
                return candidate
        return name

    def _issue_resume_token(self, client: _Client,
                            code: str | None = None,
                            episode: str | None = None,
                            presented_digest: str | None = None) -> str:
        """Token de retomada; o servidor guarda só o hash dele.

        Na retomada com episódio, o token é derivado por HMAC do
        segredo do servidor sobre (sala, jogador, episódio, hash do
        token apresentado): a retentativa/duplicado do mesmo
        episódio recebe exatamente o mesmo token, sem rodar de novo
        e sem o servidor guardar o token em claro. Episódio novo (ou
        entrada na sala) gera token diferente/aleatório.
        """
        if episode and presented_digest and code:
            mac = hmac.new(
                self._token_secret,
                f"resume\0{code}\0{client.player_id}\0{episode}"
                f"\0{presented_digest}".encode("utf-8"),
                hashlib.sha256).digest()
            token = base64.urlsafe_b64encode(mac).decode(
                "ascii").rstrip("=")[:32]
        else:
            token = secrets.token_urlsafe(24)
        client.resume_token_hash = hashlib.sha256(
            token.encode("utf-8")).hexdigest()
        return token

    def _idempotency_deadline(self) -> float:
        """Prazo do token anterior/tombstone, com teto curto."""
        window = self.reconnect_window or RESUME_IDEMPOTENCY_WINDOW
        return time.monotonic() + min(window,
                                      RESUME_IDEMPOTENCY_WINDOW)

    def _broadcast_room(self, room: _Room) -> None:
        with room.lock:
            message = {"type": "room_update", "room": room.info()}
            players = list(room.players)
        data = _dumps(message)  # serializa uma vez para todos
        for player in players:
            player.send_bytes(data)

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
            client.name = self._unique_name(
                room, _clean_name(message.get("name")))
            client.ready = False
            client.input = dict(_NEUTRAL_INPUT)
            client.last_input_at = time.monotonic()
            client.room = room
            room.players.append(client)
            room.host_id = client.player_id
            token = self._issue_resume_token(client)
            info = room.info()
        log.info("Sala %s criada por %s", code, client.name)
        client.send({"type": "room_created", "code": code,
                     "player_id": client.player_id, "is_host": True,
                     "name": client.name, "resume_token": token,
                     "reconnect_grace": self.reconnect_grace,
                     "reconnect_window": self.reconnect_window,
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
            elif room.state == "racing":
                # Durante a corrida não entra ninguém; mas em "finished"
                # (corrida encerrada, aguardando revanche) entrar é
                # permitido: o novo jogador já participa da revanche que
                # o anfitrião iniciar, como numa sala de espera comum.
                error = ("A corrida desta sala já começou; não é possível "
                         "entrar agora. Peça um novo código ou aguarde a "
                         "próxima sala.")
            elif len(room.players) >= MAX_PLAYERS:
                error = (f"A sala está cheia (máximo de {MAX_PLAYERS} "
                         "jogadores).")
            else:
                error = None
                client.player_id = self._new_player_id(room)
                client.name = self._unique_name(
                    room, _clean_name(message.get("name")))
                client.ready = False
                client.input = dict(_NEUTRAL_INPUT)
                client.last_input_at = time.monotonic()
                client.room = room
                room.players.append(client)
                if room.host_id is None:
                    room.host_id = client.player_id
                token = self._issue_resume_token(client)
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
                     "name": client.name, "resume_token": token,
                     "reconnect_grace": self.reconnect_grace,
                     "reconnect_window": self.reconnect_window,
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
        # Devolve o carimbo do cliente (ele mede o RTT/latência) e o
        # relógio do servidor (diagnóstico de relógios dessincronizados).
        pong = {"type": "pong"}
        stamp = message.get("t")
        if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) \
                and math.isfinite(float(stamp)):
            pong["t"] = stamp
            pong["server_time_ms"] = round(time.time() * 1000)
        client.send(pong)

    def _on_input(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None:
            return  # input fora de sala/corrida é ignorado, sem spam de erro
        now = time.monotonic()
        times = client.input_times
        while times and times[0] <= now - 1.0:
            times.popleft()
        if len(times) >= MAX_INPUTS_PER_SECOND:
            return  # flood de input: excesso descartado em silêncio
        seq = message.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool):
            if (client.last_input_seq is not None
                    and seq <= client.last_input_seq):
                return  # input repetido/replay: não reaplica comando
            client.last_input_seq = seq
        times.append(now)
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
        # Floats arredondados: snapshot menor no fio (e mais barato de
        # serializar a 20 Hz) sem perder precisão útil para o cliente.
        for key in ("time", "countdown"):
            if isinstance(enriched.get(key), float):
                enriched[key] = round(enriched[key], 3)
        enriched["seq"] = room.snapshot_seq
        enriched["server_time_ms"] = round(time.time() * 1000)
        enriched["track_index"] = room.track_index
        enriched["laps"] = room.laps
        enriched["difficulty"] = room.difficulty
        enriched["code"] = room.code
        enriched["dnf_timeout"] = self.dnf_timeout
        if finished or room.finish_deadline is None:
            enriched["finish_deadline_in"] = None
        else:
            moment = time.monotonic() if now is None else now
            enriched["finish_deadline_in"] = round(max(
                0.0, room.finish_deadline - moment), 3)
        players = []
        for entry in snapshot.get("players") or []:
            if isinstance(entry, dict):
                entry = dict(entry)
                entry["dnf"] = entry.get("id") in room.dnf_ids
                for key in ("distance", "lateral", "speed"):
                    if isinstance(entry.get(key), float):
                        entry[key] = round(entry[key], 3)
            players.append(entry)
        enriched["players"] = players
        pools = []
        for entry in snapshot.get("pools") or []:
            if isinstance(entry, dict):
                entry = dict(entry)
                for key in ("distance", "lateral", "age"):
                    if isinstance(entry.get(key), float):
                        entry[key] = round(entry[key], 3)
            pools.append(entry)
        enriched["pools"] = pools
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
            room.finished_entries = {}
            room.dnf_entries = {}
            room.last_results = None
            room.last_snapshot = None
            room.last_dnf = []
            room.snapshot_seq = 0
            snapshot = self._enrich_snapshot(
                room, race.snapshot(), now=now)
            players = list(room.players)
            tick = threading.Thread(target=self._tick_loop, args=(room,),
                                    name=f"kart-tick-{room.code}",
                                    daemon=True)
            room.tick_thread = tick
        log.info("Corrida iniciada na sala %s com %d jogador(es)",
                 room.code, len(players))
        self._broadcast_room(room)
        started = _dumps({"type": "race_started", "snapshot": snapshot})
        for player in players:
            player.send_bytes(started)
        tick.start()

    def _tick_loop(self, room: _Room) -> None:
        """Tick a 20 Hz com passo fixo e recuperação de atraso.

        O tempo decorrido entra num acumulador e cada tick consome um
        período (``dt`` fixo de 1/20 s). Se o ``sleep`` acordar tarde —
        sistema carregado, escalonador com granularidade grossa, pausa
        da VM — os ticks atrasados são executados em seguida (até
        ``MAX_CATCHUP_TICKS`` por vez), então a taxa média do broadcast
        continua 20 Hz em vez de cair para a taxa de acordada do sleep.
        Atraso maior que o teto é descartado (a simulação atrasa um
        pouco em relação ao relógio, sem "teleportar" nem entrar em
        espiral de recuperação).
        """
        period = 1.0 / TICK_HZ
        last = time.monotonic()
        accumulator = period  # primeiro tick imediato, como antes
        while not self._stopping.is_set():
            now = time.monotonic()
            accumulator += min(max(now - last, 0.0),
                               period * MAX_CATCHUP_TICKS)
            last = now
            steps = 0
            while accumulator >= period and steps < MAX_CATCHUP_TICKS:
                if not self._tick_once(room, period):
                    return  # corrida terminou ou sala foi fechada
                accumulator -= period
                steps += 1
            if accumulator >= period:
                accumulator = 0.0  # atraso excessivo: ressincroniza
            wait = period - accumulator
            if wait > 0:
                time.sleep(wait)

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
                if not player.connected:
                    player.input = dict(_NEUTRAL_INPUT)  # caiu: kart neutro
                if (self.input_timeout is not None
                        and now - player.last_input_at > self.input_timeout):
                    # Parou de enviar comando: volta ao neutro em vez de
                    # repetir o último input para sempre.
                    player.input = dict(_NEUTRAL_INPUT)
                inputs[player.player_id] = dict(player.input)
                player.input["use_item"] = False  # consumido neste tick
            try:
                # Física em passo fixo de 1/60 s (rodada 4): o tick de
                # broadcast é 20 Hz (dt=0,05), mas OnlineRace.update
                # decompõe em subpassos de <= 1/60 por dentro -- mesma
                # física do solo a 60 FPS e dos testes.
                events_by_player = race.update(dt, inputs) or {}
                snapshot = race.snapshot()
            except Exception:
                log.exception("Erro na simulação da sala %s", room.code)
                snapshot = {"state": "finished", "countdown": 0,
                            "time": 0, "players": []}
                events_by_player = {}
            if isinstance(events_by_player, dict):
                self._record_finish_times(room, events_by_player, snapshot)
            room.snapshot_seq += 1
            snap_players = (snapshot.get("players")
                            if isinstance(snapshot, dict) else None) or []
            finished_all = self._is_finished(snapshot)
            any_finished = any(isinstance(p, dict) and p.get("finished")
                               for p in snap_players)
            # Retém o resultado de quem terminou: se ele desconectar,
            # continua nos resultados finais mesmo fora da corrida.
            for entry in snap_players:
                if (isinstance(entry, dict) and entry.get("finished")
                        and entry.get("id") is not None):
                    room.finished_entries.setdefault(entry["id"], {
                        "id": entry["id"],
                        "name": entry.get("name") or "Jogador",
                        "position": entry.get("position"),
                        "time": room.finish_times.get(entry["id"]),
                        "dnf": False,
                    })
            if not finished_all and self.dnf_timeout is not None:
                if room.finish_deadline is None and any_finished:
                    # Primeiro chegou: começa o prazo dos restantes.
                    room.finish_deadline = now + self.dnf_timeout
                    deadline_event = True
                elif (room.finish_deadline is not None
                        and now >= room.finish_deadline):
                    # Vale mesmo se quem terminou já desconectou: o
                    # prazo não depende de ele continuar na corrida.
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
            finished_entries = dict(room.finished_entries)
            dnf_entries = dict(room.dnf_entries)
            results = None
            if finished:
                # Calcula e guarda já dentro do lock: uma retomada
                # (resume) entre o fim e o broadcast encontra os
                # resultados prontos, nunca um "finished" vazio.
                results = self._results(snapshot, players, finish_times,
                                        dnf_ids, finished_entries,
                                        dnf_entries)
                room.last_results = results
                room.last_snapshot = snapshot
                room.last_dnf = sorted(
                    {r["id"] for r in results if r.get("dnf")})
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
        # O snapshot é o mesmo para todos: serializa uma vez e monta a
        # mensagem de cada jogador só com os eventos dele. Antes, cada
        # jogador pagava dois dumps completos do snapshot por tick.
        snapshot_json = _dumps(snapshot)[:-1]  # sem o newline final
        for player in players:
            own = events_by_player.get(player.player_id) or []
            if not isinstance(own, list):
                own = [own]
            own = list(own)
            if dnf_forced and player.player_id in dnf_ids:
                own.append(["dnf", {
                    "position": positions.get(player.player_id),
                    "reason": "timeout"}])
            events_json = _dumps(own + global_events)[:-1]
            player.send_bytes(
                b'{"type": "state", "snapshot": ' + snapshot_json
                + b', "events": ' + events_json + b"}\n")
        if not finished:
            # Watchdog half-open na corrida: quem some sem fechar o
            # socket para de mandar input/ping; 15 s de silêncio
            # derruba a conexão e a vaga entra na graça (retomada
            # com token), sem esperar o idle_timeout com o
            # kart neutro segurando a corrida/sala.
            for player in players:
                if (player.connected
                        and now - player.last_seen
                        > RACE_SILENCE_TIMEOUT):
                    log.info("Cliente %s derrubado: silêncio de %.0fs "
                             "durante a corrida (half-open?).",
                             player.addr, now - player.last_seen)
                    player.close(force=True)
            # Cliente que parou de ler: a janela TCP dele fecha e os
            # estados param de sair. Corta logo (janela fechada por
            # ~0,25 s), sem esperar o send_timeout do envio bloqueado;
            # a remoção da sala e o room_update acontecem na thread de
            # leitura dele, como numa desconexão comum.
            for player in players:
                if _peer_window_closed(player.sock):
                    player._closed_window_ticks += 1
                    if player._closed_window_ticks >= 5:
                        log.info("Cliente %s desconectado: parou de ler "
                                 "(janela TCP fechada).", player.addr)
                        player.cut_by_server = True
                        player.close(force=True)
                else:
                    player._closed_window_ticks = 0
        if finished:
            log.info("Corrida encerrada na sala %s%s", room.code,
                     " (DNF por prazo)" if dnf_forced else "")
            finished_msg = _dumps({"type": "race_finished",
                                   "results": results,
                                   "snapshot": snapshot,
                                   "dnf": sorted(
                                       {r["id"] for r in results
                                        if r.get("dnf")})})
            for player in players:
                player.send_bytes(finished_msg)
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
                 dnf_ids: set | frozenset = frozenset(),
                 finished_entries: dict | None = None,
                 dnf_entries: dict | None = None) -> list[dict]:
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
                    "time": (None if dnf or finish_time is None
                             else round(finish_time, 3)),
                    "dnf": dnf,
                    "_distance": entry.get("distance"),
                })
        # Quem terminou e desconectou não está mais no snapshot, mas
        # continua nos resultados com a posição/tempo da chegada.
        seen = {e["id"] for e in entries}
        retained_all = dict(dnf_entries or {})
        retained_all.update(finished_entries or {})
        for player_id, retained in retained_all.items():
            if player_id not in seen:
                entry = dict(retained)
                if isinstance(entry.get("time"), (int, float)):
                    entry["time"] = round(float(entry["time"]), 3)
                entry["_distance"] = entry.pop("distance", None)
                entries.append(entry)
        if not entries:  # snapshot inesperado: usa a ordem da sala
            entries = [{"id": p.player_id, "name": p.name,
                        "position": i + 1, "time": None, "dnf": False,
                        "_distance": None}
                       for i, p in enumerate(players)]
        # Quem terminou vem antes, ordenado pelo tempo de chegada (a
        # posição no snapshot muda quando alguém sai da corrida); entre
        # DNF, vale a posição na pista no momento do corte.
        def order(entry: dict) -> tuple:
            if entry["dnf"]:
                # Entre DNF vale quem foi mais longe na pista (quem
                # saiu no meio guarda a distância da saída); posição
                # do snapshot só desempata quem não tem distância.
                distance = entry.get("_distance")
                if isinstance(distance, (int, float)):
                    return (True, 0, -float(distance))
                return (True, 1, float(entry["position"] or 0))
            if entry["time"] is not None:
                return (False, 0, float(entry["time"]))
            return (False, 1, float(entry["position"] or 0))
        entries.sort(key=order)
        for index, entry in enumerate(entries):
            entry["position"] = index + 1
            entry.pop("_distance", None)
        return entries

    # -- saída / desconexão ------------------------------------------------

    def _remove_from_room(self, client: _Client) -> None:
        room = client.room
        if room is None:
            return
        client.room = None
        delete_room = False
        with room.lock:
            if client not in room.players:
                # Conexão antiga já substituída por uma retomada (ou
                # remoção repetida): não mexe em kart/anfitrião da
                # vaga atual. Sem esta guarda, o timer de graça
                # disparando logo após um resume removia o kart de
                # quem acabou de reconectar e migrava o anfitrião.
                return
            room.players.remove(client)
            if (room.race is not None and room.state == "racing"
                    and client.player_id is not None):
                # Retém o resultado de quem sai no meio: terminou ->
                # posição/tempo; não terminou (graça expirada, leave,
                # corte) -> DNF com a distância alcançada. Sem isto
                # ele simplesmente sumia dos resultados finais.
                try:
                    snap = room.race.snapshot()
                    mine = next(
                        (e for e in snap.get("players") or []
                         if isinstance(e, dict)
                         and e.get("id") == client.player_id), None)
                except Exception:
                    mine = None
                if mine is not None and mine.get("finished"):
                    room.finished_entries.setdefault(client.player_id, {
                        "id": client.player_id, "name": client.name,
                        "position": mine.get("position"),
                        "time": room.finish_times.get(
                            client.player_id,
                            getattr(room.race, "time", None)),
                        "dnf": False})
                elif mine is not None:
                    room.dnf_entries.setdefault(client.player_id, {
                        "id": client.player_id, "name": client.name,
                        "position": mine.get("position"),
                        "time": None, "dnf": True,
                        "distance": mine.get("distance")})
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
        if client.resume_timer is not None:
            client.resume_timer.cancel()
            client.resume_timer = None
        client.player_id = None
        client.ready = False
        client.resume_token_hash = None
        client.prev_resume_token_hash = None
        client.prev_resume_id = None
        client.prev_resume_until = 0.0
        client.last_input_seq = None
        client.input = dict(_NEUTRAL_INPUT)
        if delete_room:
            with self._lock:
                if self._rooms.get(room.code) is room:
                    del self._rooms[room.code]
            log.info("Sala %s apagada (ficou vazia)", room.code)
        elif remaining:
            self._broadcast_room(room)

    def _on_resume(self, client: _Client, message: dict) -> None:
        # Atômico contra abandon_resume (ver _resume_lock).
        with self._resume_lock:
            self._on_resume_locked(client, message)

    def _on_resume_locked(self, client: _Client, message: dict) -> None:
        """Retoma a vaga após uma queda, com o token emitido na entrada.

        Exige código da sala + player_id + token (comparado pelo hash,
        em tempo constante). Retoma a vaga em graça e também faz
        *takeover* de uma conexão antiga ainda "conectada" no servidor
        (half-open: o cliente detectou o stall pelo watchdog e
        reconectou antes de o servidor perceber a queda) — o token é
        a prova de posse da vaga, e a conexão antiga é derrubada. O
        token roda a cada episódio novo, então um token vazado/usado
        não serve de novo — com idempotência real dentro do episódio:
        se o ``resumed`` se perder/atrasar (o cliente desiste da
        tentativa após 3 s e retenta com o token antigo), a
        retentativa com o token anterior + o mesmo ``resume_id``
        retoma recebendo o MESMO token já emitido (derivado por
        HMAC), sem rodar de novo. Duplicado atrasado do mesmo
        episódio chegando com a sessão já viva NÃO faz takeover nem
        roda o token: responde ``resume_in_progress`` (retentável,
        sem contar falha) e a sessão continua — antes ele derrubava
        a conexão viva e invalidava o token guardado pelo cliente.
        Token anterior sem o ``resume_id`` (replay) continua
        recusado. Falhas contam no mesmo limite anti-força-bruta.
        """
        if client.room is not None:
            client.send_error("Você já está em uma sala.")
            return
        code_raw = message.get("code")
        code = code_raw.strip().upper() if isinstance(code_raw, str) else ""
        player_id = message.get("player_id")
        token_raw = message.get("resume_token")
        resume_id = _clean_resume_id(message.get("resume_id"))
        with self._lock:
            room = self._rooms.get(code)
        old = None
        matched_prev = False
        duplicate_live = False
        if room is not None and isinstance(player_id, str) \
                and isinstance(token_raw, str) and token_raw:
            digest = hashlib.sha256(token_raw.encode("utf-8")).hexdigest()
            if self._is_abandoned(code, player_id, digest):
                room = None  # vaga liberada de propósito: não ressuscita
            else:
                with room.lock:
                    for player in room.players:
                        if player.player_id != player_id:
                            continue
                        kind = _token_match(player, digest, resume_id)
                        if kind is not None:
                            if (kind == "prev" and player.connected
                                    and player.alive
                                    and not player._closed):
                                # Duplicado do episódio já concluído
                                # com a sessão viva: não derruba nem
                                # roda o token (ver docstring).
                                duplicate_live = True
                            else:
                                old = player
                                matched_prev = kind == "prev"
                            break
                    if old is not None:
                        if old.resume_timer is not None:
                            old.resume_timer.cancel()
                            old.resume_timer = None
                        # A nova conexão assume a vaga no mesmo lugar da
                        # lista; o kart na corrida nem percebe (mesmo id).
                        client.player_id = old.player_id
                        client.name = old.name
                        client.ready = old.ready
                        # Sessão nova autenticada pelo token: zera o
                        # anti-replay, senão um cliente reiniciado (seq
                        # recomeçando do 1) teria os inputs ignorados até
                        # passar do seq antigo -- kart neutro por minutos.
                        client.last_input_seq = None
                        client.input = dict(_NEUTRAL_INPUT)
                        client.last_input_at = time.monotonic()
                        client.room = room
                        room.players[room.players.index(old)] = client
                        # Conexão antiga perde a vaga na hora: o
                        # _disconnect dela vira no-op (guarda de
                        # pertinência em _remove_from_room) e ela é
                        # derrubada fora do lock, logo abaixo.
                        old.room = None
                        old.connected = False
                        new_token = self._issue_resume_token(
                            client, code=code, episode=resume_id,
                            presented_digest=digest)
                        # Idempotência: o token apresentado vira o
                        # "anterior" deste episódio. Se este resumed
                        # se perder, a retentativa (mesmo token +
                        # mesmo resume_id) retoma com o MESMO token
                        # derivado; na retentativa o prazo original
                        # é mantido, não renovado, e ele tem teto
                        # curto (não a janela inteira de 210 s).
                        client.prev_resume_token_hash = digest
                        client.prev_resume_id = resume_id
                        client.prev_resume_until = (
                            old.prev_resume_until if matched_prev else
                            self._idempotency_deadline())
                        info = room.info()
                        is_host = client.player_id == room.host_id
                        snapshot = None
                        results = None
                        dnf_list: list[str] = []
                        if room.state == "finished":
                            # Corrida terminou enquanto ele estava em
                            # graça: entrega snapshot final + resultados,
                            # senão o cliente retoma sem saber o fim.
                            snapshot = room.last_snapshot
                            results = room.last_results
                            dnf_list = list(room.last_dnf)
                        elif room.state == "racing" and room.race is not None:
                            try:
                                snapshot = self._enrich_snapshot(
                                    room, room.race.snapshot())
                            except Exception:
                                log.exception("Snapshot da retomada falhou")
                                snapshot = None
                        state = room.state
        if old is not None:
            old.close(force=True)  # derruba a conexão substituída
            with self._lock:
                self._clients.discard(old)
        if duplicate_live:
            # Retentável e sem custo: o cliente mantém o token que
            # já guarda e tenta de novo; se a sessão viva era na
            # verdade uma tentativa abandonada half-open, ela cai
            # pela detecção (silêncio/idle) e a próxima retentativa
            # assume a vaga com o mesmo token.
            client.send_error(
                "Sua vaga já foi retomada neste episódio; "
                "tentando de novo.", code="resume_in_progress")
            return
        if old is None:
            # Token correto nunca é bloqueado pelo lockout (um
            # impostor no mesmo IP não pode travar o dono fora da
            # própria vaga até a graça expirar); tentativa errada
            # continua contando/limitada como no join.
            wait = self._join_lockout_wait(client)
            if wait > 0:
                client.send_error(
                    "Muitas tentativas inválidas. "
                    f"Aguarde {math.ceil(wait)} segundos e tente "
                    "de novo.", code="rate_limited")
                return
            self._record_join_failure(client)
            client.send_error(
                "Não foi possível retomar sua vaga: ela pode ter "
                "expirado ou o código/token não conferem. Entre na "
                "sala de novo com o código.", code="resume_expired")
            return
        client.join_failures.clear()
        log.info("%s reconectou na sala %s", client.name, code)
        client.send({"type": "resumed", "code": code,
                     "player_id": client.player_id, "is_host": is_host,
                     "name": client.name, "resume_token": new_token,
                     "reconnect_grace": self.reconnect_grace,
                     "reconnect_window": self.reconnect_window,
                     "version": PROTOCOL_VERSION, "room": info,
                     "state": state, "snapshot": snapshot,
                     "results": results, "dnf": dnf_list})
        self._broadcast_room(room)

    def _is_abandoned(self, code: str, player_id: str,
                      digest: str) -> bool:
        """True se esta vaga/token foi abandonada de propósito."""
        now = time.monotonic()
        with self._lock:
            for key in [k for k, (_h, until) in self._abandoned.items()
                        if until <= now]:
                del self._abandoned[key]
            entry = self._abandoned.get((code, player_id))
            return entry is not None and digest in entry[0]

    def _on_abandon_resume(self, client: _Client,
                           message: dict) -> None:
        # Atômico contra resume (ver _resume_lock): identificar a
        # vaga, gravar o tombstone e remover acontecem sem um resume
        # se cruzar no meio.
        with self._resume_lock:
            self._on_abandon_resume_locked(client, message)

    def _on_abandon_resume_locked(self, client: _Client,
                                  message: dict) -> None:
        """Libera a vaga de propósito a partir de outra conexão.

        É o ``close()`` durante a retomada: a conexão original caiu
        (vaga em graça) ou o ``resumed`` atrasou (token já rodado) e
        um ``leave`` comum não alcança a vaga — sem isto ela ficava
        segurada pelo resto da graça, travando sala/anfitrião.
        Exige o token atual, ou o anterior + ``resume_id`` do
        episódio (mesma prova do resume). Responde ``left``.
        """
        if client.room is not None:
            self._remove_from_room(client)
            client.send({"type": "left"})
            return
        code_raw = message.get("code")
        code = code_raw.strip().upper() if isinstance(code_raw, str) else ""
        player_id = message.get("player_id")
        token_raw = message.get("resume_token")
        resume_id = _clean_resume_id(message.get("resume_id"))
        with self._lock:
            room = self._rooms.get(code)
        slot = None
        hashes: set[str] = set()
        if room is not None and isinstance(player_id, str) \
                and isinstance(token_raw, str) and token_raw:
            digest = hashlib.sha256(token_raw.encode("utf-8")).hexdigest()
            with room.lock:
                for player in room.players:
                    if player.player_id != player_id:
                        continue
                    if _token_match(player, digest, resume_id) is not None:
                        slot = player
                        hashes = {h for h in (
                            player.resume_token_hash,
                            player.prev_resume_token_hash) if h}
                    break
        if slot is None:
            wait = self._join_lockout_wait(client)
            if wait > 0:
                client.send_error(
                    "Muitas tentativas inválidas. "
                    f"Aguarde {math.ceil(wait)} segundos e tente "
                    "de novo.", code="rate_limited")
                return
            self._record_join_failure(client)
            client.send_error(
                "Não foi possível liberar sua vaga: código/token "
                "não conferem.", code="resume_expired")
            return
        # Tombstone antes de remover: resume em voo com qualquer um
        # dos tokens (atual/anterior) não ressuscita a vaga.
        with self._lock:
            self._abandoned[(code, player_id)] = (
                hashes, self._idempotency_deadline())
        self._remove_from_room(slot)
        slot.close(force=True)
        with self._lock:
            self._clients.discard(slot)
        client.join_failures.clear()
        log.info("%s liberou a vaga na sala %s (close na retomada)",
                 slot.name, code)
        client.send({"type": "left", "code": code})

    def _expire_resume(self, room: _Room, client: _Client) -> None:
        """Graça acabou sem reconexão: remove de verdade (e migra host)."""
        with room.lock:
            still = (client in room.players and not client.connected
                     and client.room is room)
        if still and not self._stopping.is_set():
            log.info("Vaga de %s na sala %s expirou sem reconexão",
                     client.name, room.code)
            self._remove_from_room(client)

    def _disconnect(self, client: _Client) -> None:
        room = client.room
        if (room is not None and client.player_id is not None
                and not client.cut_by_server
                and self.reconnect_grace is not None
                and not self._stopping.is_set()):
            # Queda (não saída proposital: "leave" já removeu da sala):
            # guarda vaga, kart e anfitrião pelo período de graça.
            with room.lock:
                held = client in room.players
                if held:
                    client.connected = False
                    client.offline_since = time.monotonic()
                    client.input = dict(_NEUTRAL_INPUT)
                    timer = threading.Timer(
                        self.reconnect_grace, self._expire_resume,
                        args=(room, client))
                    timer.daemon = True
                    client.resume_timer = timer
                    timer.start()
            if held:
                with self._lock:
                    self._clients.discard(client)
                client.close()
                log.info("%s caiu da sala %s; vaga guardada por %.0fs",
                         client.name, room.code, self.reconnect_grace)
                self._broadcast_room(room)
                return
        self._remove_from_room(client)
        with self._lock:
            self._clients.discard(client)
        # Sem force: se há um erro final a caminho (versão/ociosidade),
        # a thread de envio entrega e fecha o socket em seguida.
        client.close()
