"""Servidor online do jogo de kart acessível (somente biblioteca padrão).

Protocolo (resumo; ver PROTOCOLO.md na raiz do projeto para o texto completo)
------------------------------------------------------------------------------
Transporte: TCP, mensagens JSON delimitadas por newline (``\\n``), UTF-8.
Porta padrão: 8765. Cada linha é um objeto JSON com o campo ``"type"``.

Cliente -> servidor:
    {"type":"create_room","name":...,"track_index":0,
     "difficulty":"normal","laps":3}
    {"type":"join_room","code":"ABCD","name":...}
    {"type":"ready"}                       (aceita "ready": bool opcional)
    {"type":"start"}                       (somente o anfitrião)
    {"type":"input","steer":-1..1,"accelerate":bool,
     "brake":bool,"use_item":bool}
    {"type":"leave"}
    {"type":"ping"}

Servidor -> cliente:
    {"type":"room_created","code":...,"player_id":...,"is_host":true}
    {"type":"joined","code":...,"player_id":...,"is_host":false,"room":{...}}
    {"type":"room_update","room":{code,track_index,difficulty,laps,state,
                                   players:[{id,name,ready,is_host}]}}
    {"type":"race_started","snapshot":{...}}
    {"type":"state","snapshot":{...},"events":[...]}   (~20x/s na corrida;
        events contém só os eventos do jogador que recebe + os globais)
    {"type":"race_finished","results":[{id,name,position,time}]}
    {"type":"error","message":...}
    {"type":"pong"}

Regras: salas com código de 4 letras maiúsculas, no máximo 8 jogadores;
a corrida só começa pelo anfitrião e com pelo menos 1 jogador (treino solo
online é permitido); entrar após o início é recusado; desconexão remove o
jogador (se o anfitrião sair, outro jogador vira anfitrião; sala vazia é
apagada); inputs são validados/limitados e mensagens inválidas geram
``error`` sem derrubar a conexão nem o servidor.

Arquitetura: uma thread por cliente conectado e, durante a corrida, uma
thread de tick por sala a 20 Hz com ``dt`` real limitado. A simulação em si
fica em ``kart_acessivel.race.OnlineRace`` e as pistas em
``kart_acessivel.track.get_tracks()``; este módulo só cuida de rede e salas.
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

try:  # Import relativo (uso normal, como pacote).
    from .race import OnlineRace
    from .track import get_tracks
except ImportError:  # pragma: no cover - execução direta do arquivo.
    from race import OnlineRace  # type: ignore[no-redef]
    from track import get_tracks  # type: ignore[no-redef]

__all__ = ["KartServer", "DEFAULT_HOST", "DEFAULT_PORT", "MAX_PLAYERS"]

log = logging.getLogger(__name__)

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8765
MAX_PLAYERS = 8
TICK_HZ = 20.0
MAX_DT = 0.1  # Limite do dt real de um tick (evita "teleporte" após travadas).
MAX_LINE_BYTES = 64 * 1024  # Tamanho máximo de uma mensagem do cliente.
MAX_NAME_LEN = 24
MIN_LAPS = 1
MAX_LAPS = 10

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


class _Client:
    """Uma conexão TCP de um jogador (pode estar fora de qualquer sala)."""

    __slots__ = ("sock", "addr", "send_lock", "player_id", "name", "room",
                 "ready", "input", "alive")

    def __init__(self, sock: socket.socket, addr) -> None:
        self.sock = sock
        self.addr = addr
        self.send_lock = threading.Lock()
        self.player_id: str | None = None
        self.name = "Jogador"
        self.room: _Room | None = None
        self.ready = False
        self.input = dict(_NEUTRAL_INPUT)
        self.alive = True

    def send(self, message: dict) -> bool:
        data = (json.dumps(_jsonable(message), ensure_ascii=False)
                + "\n").encode("utf-8")
        with self.send_lock:
            if not self.alive:
                return False
            try:
                self.sock.sendall(data)
                return True
            except OSError:
                self.alive = False
                return False

    def send_error(self, text: str) -> None:
        self.send({"type": "error", "message": text})

    def close(self) -> None:
        self.alive = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class _Room:
    """Sala de espera/corrida. ``lock`` protege todos os campos mutáveis."""

    __slots__ = ("code", "track_index", "difficulty", "laps", "state",
                 "players", "host_id", "race", "lock", "tick_thread",
                 "closed", "finish_times")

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

    def info(self) -> dict:
        """Dicionário público da sala (chamar com ``lock`` adquirido)."""
        return {
            "code": self.code,
            "track_index": self.track_index,
            "difficulty": self.difficulty,
            "laps": self.laps,
            "state": self.state,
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
    """Servidor TCP de salas/corridas. ``start()`` não bloqueia.

    Exemplo (testes podem usar ``port=0`` e ler a porta real em ``.port``)::

        server = KartServer(host="127.0.0.1", port=0)
        server.start()
        print(server.host, server.port)
        ...
        server.stop()
    """

    def __init__(self, host: str = DEFAULT_HOST,
                 port: int = DEFAULT_PORT) -> None:
        self.host = host
        self.port = int(port)
        self._listen_sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._lock = threading.Lock()  # protege _rooms e _clients
        self._rooms: dict[str, _Room] = {}
        self._clients: set[_Client] = set()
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
        sock.listen(64)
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
        for room in rooms:
            with room.lock:
                room.closed = True
        for client in clients:
            client.close()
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
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            client = _Client(sock, addr)
            with self._lock:
                self._clients.add(client)
            threading.Thread(target=self._client_loop, args=(client,),
                             name=f"kart-client-{addr}", daemon=True).start()

    def _client_loop(self, client: _Client) -> None:
        buffer = b""
        try:
            while client.alive and not self._stopping.is_set():
                try:
                    chunk = client.sock.recv(4096)
                except OSError:
                    break
                if not chunk:
                    break  # desconexão limpa
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if len(line) > MAX_LINE_BYTES:
                        client.send_error("Mensagem muito grande.")
                        continue
                    self._handle_line(client, line)
                    if not client.alive:
                        break
                if len(buffer) > MAX_LINE_BYTES:
                    client.send_error("Mensagem muito grande.")
                    buffer = b""  # descarta até a próxima linha válida
        finally:
            self._disconnect(client)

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
        handler = {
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
            code = self._new_code_locked()
            room = _Room(code, track_index, difficulty, laps)
            self._rooms[code] = room
        with room.lock:
            client.player_id = self._new_player_id(room)
            client.name = _clean_name(message.get("name"))
            client.ready = False
            client.input = dict(_NEUTRAL_INPUT)
            client.room = room
            room.players.append(client)
            room.host_id = client.player_id
        log.info("Sala %s criada por %s", code, client.name)
        client.send({"type": "room_created", "code": code,
                     "player_id": client.player_id, "is_host": True})
        self._broadcast_room(room)

    def _on_join_room(self, client: _Client, message: dict) -> None:
        if client.room is not None:
            client.send_error("Você já está em uma sala; saia dela antes "
                              "de entrar em outra.")
            return
        code_raw = message.get("code")
        code = code_raw.strip().upper() if isinstance(code_raw, str) else ""
        with self._lock:
            room = self._rooms.get(code)
        if room is None:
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
                error = f"A sala está cheia (máximo de {MAX_PLAYERS} "
                error += "jogadores)."
            else:
                error = None
                client.player_id = self._new_player_id(room)
                client.name = _clean_name(message.get("name"))
                client.ready = False
                client.input = dict(_NEUTRAL_INPUT)
                client.room = room
                room.players.append(client)
                if room.host_id is None:
                    room.host_id = client.player_id
                info = room.info()
                is_host = client.player_id == room.host_id
        if error is not None:
            client.send_error(error)
            return
        log.info("%s entrou na sala %s", client.name, code)
        client.send({"type": "joined", "code": code,
                     "player_id": client.player_id, "is_host": is_host,
                     "room": info})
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

    # -- corrida -----------------------------------------------------------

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
            for player in room.players:
                race.add_player(player.player_id, player.name)
                player.input = dict(_NEUTRAL_INPUT)
            race.start()
            room.race = race
            room.state = "racing"
            room.closed = False
            room.finish_times = {}
            snapshot = _jsonable(race.snapshot())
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
        with room.lock:
            if room.closed or room.state != "racing" or room.race is None:
                return False
            race = room.race
            players = list(room.players)
            if not players:
                room.closed = True
                return False
            inputs = {}
            for player in players:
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
            finished = self._is_finished(snapshot)
            if finished:
                room.state = "finished"
                for player in players:
                    player.ready = False
        if not isinstance(events_by_player, dict):
            events_by_player = {}
        global_events = events_by_player.get("_global") or []
        if not isinstance(global_events, list):
            global_events = [global_events]
        for player in players:
            own = events_by_player.get(player.player_id) or []
            if not isinstance(own, list):
                own = [own]
            player.send({"type": "state", "snapshot": snapshot,
                         "events": _jsonable(list(own) + list(global_events))})
        if finished:
            with room.lock:
                finish_times = dict(room.finish_times)
            results = self._results(snapshot, players, finish_times)
            log.info("Corrida encerrada na sala %s", room.code)
            for player in players:
                player.send({"type": "race_finished", "results": results})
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
                 finish_times: dict | None = None) -> list[dict]:
        finish_times = finish_times or {}
        names = {p.player_id: p.name for p in players}
        entries = []
        snap_players = (snapshot.get("players")
                        if isinstance(snapshot, dict) else None)
        if isinstance(snap_players, list):
            for entry in snap_players:
                if not isinstance(entry, dict):
                    continue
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
                    "time": finish_time,
                })
        if not entries:  # snapshot inesperado: usa a ordem da sala
            entries = [{"id": p.player_id, "name": p.name,
                        "position": i + 1, "time": None}
                       for i, p in enumerate(players)]
        entries.sort(key=lambda e: (e["position"] is None,
                                    e["position"] or 0))
        for index, entry in enumerate(entries):
            if not isinstance(entry["position"], int):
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
                # Anfitrião saiu: o jogador mais antigo assume.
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
        client.close()
