"""Cliente de rede do jogo de kart acessível.

Este módulo fala com o servidor do jogo usando apenas a biblioteca padrão
do Python (sem pygame), para poder ser usado tanto no menu quanto durante
a corrida, no Windows e no Linux.

Protocolo (TCP, um JSON por linha, porta padrão 8765):

- Cliente -> servidor: ``create_room``, ``join_room``, ``ready``,
  ``start``, ``input``, ``leave`` e ``ping`` (todos com o campo ``type``).
- Servidor -> cliente: ``room_created``, ``joined``, ``room_update``,
  ``race_started``, ``state``, ``race_finished``, ``error`` e ``pong``.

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

Se o servidor cair ou fechar a conexão, ``connected`` vira ``False`` e uma
única mensagem ``{"type": "disconnected"}`` é enfileirada para o jogo
poder anunciar a queda por voz. Fechar de propósito com :meth:`close`
não gera essa mensagem.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from collections import deque

__all__ = ["NetError", "NetClient", "DEFAULT_PORT"]

#: Porta padrão do servidor do jogo.
DEFAULT_PORT = 8765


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
    - ``room``: último estado da sala recebido (``room_update``/``joined``).
    - ``snapshot``: último retrato da corrida (``state``/``race_started``).
    - ``results``: resultado final da corrida (``race_finished``).
    - ``last_error``: última mensagem de erro enviada pelo servidor.
    """

    def __init__(self) -> None:
        """Cria o cliente desconectado; use :meth:`connect` para conectar."""
        self.connected: bool = False
        self.player_id = None
        self.room_code: str | None = None
        self.is_host: bool = False
        self.room: dict | None = None
        self.snapshot: dict | None = None
        self.results = None
        self.last_error: str | None = None

        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._send_lock = threading.Lock()
        self._condition = threading.Condition()
        self._queue: deque[dict] = deque()
        self._closing = False
        self._disconnect_notified = False

    # ------------------------------------------------------------------
    # Conexão
    # ------------------------------------------------------------------
    def connect(self, host: str, port: int = DEFAULT_PORT,
                timeout: float = 5.0) -> None:
        """Conecta ao servidor em ``host``:``port``.

        Levanta :class:`NetError` com explicação falável se não conseguir
        (endereço não encontrado, servidor fora do ar, tempo esgotado...).
        Se já houver uma conexão aberta, ela é fechada antes.
        """
        host = (host or "").strip()
        if not host:
            raise NetError(
                "Informe o endereço do servidor para poder conectar.")
        if self.connected or self._socket is not None:
            self.close()

        with self._condition:
            self._queue.clear()
        self._closing = False
        self._disconnect_notified = False
        self._reset_room_state()

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect((host, int(port)))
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

        # A partir daqui a leitura é bloqueante na thread receptora;
        # o timeout só valia para estabelecer a conexão.
        sock.settimeout(None)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass  # otimização opcional; sem ela o jogo funciona igual

        self._socket = sock
        self.connected = True
        self._thread = threading.Thread(
            target=self._receive_loop,
            args=(sock,),
            name="kart-net-receiver",
            daemon=True,
        )
        self._thread.start()

    def close(self) -> None:
        """Fecha a conexão de propósito. Pode ser chamado várias vezes.

        Não enfileira mensagem de ``disconnected``: quem chamou já sabe
        que fechou.
        """
        self._closing = True
        self.connected = False
        sock, self._socket = self._socket, None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        self._thread = None
        with self._condition:
            self._condition.notify_all()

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
                    difficulty: str = "normal", laps: int = 3) -> None:
        """Pede ao servidor para criar uma sala e entrar nela como anfitrião.

        A resposta chega como mensagem ``room_created`` (ou ``error``),
        retirada com :meth:`poll` ou :meth:`wait_for`.
        """
        self._send({
            "type": "create_room",
            "name": self._clean_name(name),
            "track_index": int(track_index),
            "difficulty": str(difficulty),
            "laps": int(laps),
        })

    def join_room(self, code: str, name: str) -> None:
        """Pede para entrar na sala de código ``code`` com o nome ``name``.

        A resposta chega como mensagem ``joined`` (ou ``error``).
        """
        code = (code or "").strip()
        if not code:
            raise NetError("Informe o código da sala para poder entrar.")
        self._send({
            "type": "join_room",
            "code": code,
            "name": self._clean_name(name),
        })

    def send_ready(self) -> None:
        """Avisa que este jogador está pronto para a corrida começar."""
        self._send({"type": "ready"})

    def send_start(self) -> None:
        """Pede o início da corrida (normalmente só o anfitrião pode)."""
        self._send({"type": "start"})

    def send_input(self, steer: float, accelerate: bool, brake: bool,
                   use_item: bool) -> bool:
        """Envia o comando de direção deste instante da corrida.

        ``steer`` vai de -1 (tudo para a esquerda) a 1 (tudo para a
        direita); valores fora disso são limitados. Como é chamado a
        cada quadro do jogo, não levanta erro se a conexão tiver caído:
        apenas devolve ``False`` (``True`` se o comando foi enviado).
        """
        try:
            steer_value = float(steer)
        except (TypeError, ValueError):
            steer_value = 0.0
        steer_value = max(-1.0, min(1.0, steer_value))
        try:
            self._send({
                "type": "input",
                "steer": steer_value,
                "accelerate": bool(accelerate),
                "brake": bool(brake),
                "use_item": bool(use_item),
            })
        except NetError:
            return False
        return True

    def send_ping(self) -> None:
        """Envia um ``ping``; o servidor responde com ``pong``."""
        self._send({"type": "ping"})

    def leave(self) -> None:
        """Sai da sala atual, mantendo a conexão aberta para outra sala.

        Para encerrar de vez, use :meth:`close`. Se já estiver
        desconectado, não faz nada.
        """
        if self.connected:
            try:
                self._send({"type": "leave"})
            except NetError:
                pass  # a queda será avisada pela thread receptora
        self._reset_room_state()

    # ------------------------------------------------------------------
    # Recepção (servidor -> cliente)
    # ------------------------------------------------------------------
    def poll(self) -> list[dict]:
        """Devolve as mensagens novas recebidas, sem bloquear.

        Pensado para o loop do jogo: chame a cada quadro e trate as
        mensagens retornadas (lista vazia se não chegou nada). Os
        atributos ``room``, ``snapshot`` etc. já vêm atualizados.
        """
        with self._condition:
            messages = list(self._queue)
            self._queue.clear()
        return messages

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
        self.room = None
        self.snapshot = None
        self.results = None
        self.last_error = None

    def _send(self, message: dict) -> None:
        """Envia uma mensagem JSON terminada em quebra de linha."""
        sock = self._socket
        if not self.connected or sock is None:
            raise NetError(
                "Você não está conectado ao servidor. "
                "Conecte-se antes de continuar.")
        data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        with self._send_lock:
            try:
                sock.sendall(data)
            except OSError:
                self._mark_disconnected()
                raise NetError(
                    "A conexão com o servidor caiu. "
                    "Tente conectar de novo.") from None

    def _receive_loop(self, sock: socket.socket) -> None:
        """Thread receptora: lê linhas JSON e enfileira cada mensagem."""
        buffer = b""
        try:
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break  # servidor fechou a conexão
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    self._handle_line(line)
        except OSError:
            pass  # queda de rede ou close() durante a leitura
        finally:
            if not self._closing:
                self._mark_disconnected()

    def _handle_line(self, line: bytes) -> None:
        """Interpreta uma linha recebida; linhas inválidas são ignoradas."""
        line = line.strip()
        if not line:
            return
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return  # linha quebrada não pode derrubar o jogo
        if not isinstance(message, dict) or "type" not in message:
            return
        self._update_state(message)
        with self._condition:
            self._queue.append(message)
            self._condition.notify_all()

    def _update_state(self, message: dict) -> None:
        """Atualiza os atributos públicos a partir de uma mensagem."""
        kind = message.get("type")
        if kind in ("room_created", "joined"):
            if "player_id" in message:
                self.player_id = message["player_id"]
            if "code" in message:
                self.room_code = message["code"]
            if "is_host" in message:
                self.is_host = bool(message["is_host"])
            if isinstance(message.get("room"), dict):
                self.room = message["room"]
        elif kind == "room_update":
            if isinstance(message.get("room"), dict):
                self.room = message["room"]
        elif kind in ("race_started", "state"):
            if isinstance(message.get("snapshot"), dict):
                self.snapshot = message["snapshot"]
        elif kind == "race_finished":
            if "results" in message:
                self.results = message["results"]
            if isinstance(message.get("snapshot"), dict):
                self.snapshot = message["snapshot"]
        elif kind == "error":
            self.last_error = str(message.get("message") or "")

    def _mark_disconnected(self) -> None:
        """Marca a queda e enfileira ``disconnected`` uma única vez."""
        self.connected = False
        with self._condition:
            if not self._disconnect_notified and not self._closing:
                self._disconnect_notified = True
                self._queue.append({"type": "disconnected"})
            self._condition.notify_all()
