"""Integração online: reconexão, latência, anti-replay e robustez.

Servidor real + NetClient em localhost, como test_online.py, cobrindo
o que entrou na retomada de 26/12/2026:

- queda sem aviso guarda a vaga (graça) e o cliente reconecta sozinho
  com o token de retomada, no lobby e durante a corrida (mesmo
  player_id, mesmo kart, anfitrião preservado);
- saída proposital (close/leave) libera a vaga na hora, sem graça;
- token errado não retoma vaga alheia e a graça expirada remove o
  jogador e migra o anfitrião;
- ping/pong mede latência (RTT) e os snapshots trazem seq crescente;
- input repetido (seq antigo) é ignorado pelo servidor (anti-replay)
  e nomes duplicados na sala ganham sufixo para a narração por voz.
"""

import decimal
import errno
import fractions
import hashlib
import json
import socket
import threading
import time
import unittest

from kart_acessivel import net_client as net_client_module
from kart_acessivel import server as server_module
from kart_acessivel.net_client import NetClient
from kart_acessivel.server import KartServer

HOST = "127.0.0.1"


def wait_until(predicate, timeout=8.0, tick=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        if tick is not None:
            tick()
        time.sleep(0.02)
    return predicate()


class ResilienceTest(unittest.TestCase):
    def setUp(self):
        self.server = KartServer(host=HOST, port=0, reconnect_grace=6.0)
        self.server.start()
        self.clients = []

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.clients.clear()
        self.server.stop()

    def connect(self):
        client = NetClient()
        client.connect(HOST, self.server.port, timeout=2.0)
        self.clients.append(client)
        return client

    def make_room(self, host_name="Ana", guest_name="Bruno"):
        host = self.connect()
        host.create_room(host_name, track_index=0, difficulty="facil",
                         laps=1)
        created = host.wait_for(["room_created", "error"], timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        guest = self.connect()
        guest.join_room(created["code"], guest_name)
        joined = guest.wait_for(["joined", "error"], timeout=3.0)
        self.assertEqual(joined["type"], "joined", joined)
        return host, guest, created["code"]

    @staticmethod
    def drop_connection(client):
        """Simula queda de rede: fecha o socket sem avisar o servidor."""
        sock = client._socket
        client._socket = None
        sock.shutdown(socket.SHUT_RDWR)
        sock.close()

    def test_reconnect_in_lobby_keeps_slot_and_host(self):
        host, guest, _code = self.make_room()
        host_id = host.player_id
        self.assertTrue(host.resume_token)
        host.poll()
        guest.poll()
        self.drop_connection(host)
        # O convidado vê o anfitrião como desconectado (vaga guardada),
        # sem migração imediata de anfitrião.
        seen_offline = wait_until(lambda: any(
            m.get("type") == "room_update" and any(
                p["id"] == host_id and p.get("connected") is False
                for p in m["room"]["players"])
            for m in guest.poll()))
        self.assertTrue(seen_offline)
        self.assertFalse(guest.is_host)
        # O cliente reconecta sozinho e anuncia pela fila.
        messages = []
        ok = wait_until(
            lambda: (messages.extend(host.poll()),
                     any(m.get("type") == "reconnected"
                         for m in messages))[1])
        self.assertTrue(ok, messages)
        self.assertTrue(any(m.get("type") == "reconnecting"
                            for m in messages))
        self.assertEqual(host.player_id, host_id)
        self.assertTrue(host.is_host)
        self.assertTrue(host.connected)

    def test_reconnect_during_race_keeps_kart(self):
        host, guest, _code = self.make_room()
        guest.send_ready()
        host.send_start()
        started = guest.wait_for(["race_started", "error"], timeout=3.0)
        self.assertEqual(started["type"], "race_started", started)
        guest_id = guest.player_id
        # Espera a contagem passar e o kart andar um pouco.
        def drive():
            host.send_input(0.0, True, False, False)
            guest.send_input(0.0, True, False, False)
            host.poll()
            guest.poll()
        moved = wait_until(
            lambda: guest.snapshot and any(
                p["id"] == guest_id and p["distance"] > 5.0
                for p in guest.snapshot["players"]),
            timeout=10.0, tick=drive)
        self.assertTrue(moved, guest.snapshot)
        distance_before = next(
            p["distance"] for p in guest.snapshot["players"]
            if p["id"] == guest_id)
        self.drop_connection(guest)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(guest.poll()),
                     host.poll(),
                     host.send_input(0.0, True, False, False),
                     any(m.get("type") == "reconnected"
                         for m in messages))[3],
            timeout=10.0)
        self.assertTrue(ok, messages)
        self.assertEqual(guest.player_id, guest_id)
        # Snapshot da retomada traz o mesmo kart, sem voltar à largada.
        self.assertIsNotNone(guest.snapshot)
        mine = next(p for p in guest.snapshot["players"]
                    if p["id"] == guest_id)
        self.assertGreaterEqual(mine["distance"], distance_before - 1.0)

    def test_intentional_close_frees_slot_immediately(self):
        host, guest, _code = self.make_room()
        host.close()
        self.clients.remove(host)
        ok = wait_until(lambda: guest.is_host, tick=guest.poll)
        self.assertTrue(ok, "anfitrião deveria migrar na saída proposital")

    def test_wrong_token_cannot_resume(self):
        host, guest, code = self.make_room()
        guest_id = guest.player_id
        # Impede a reconexão automática do dono para testar o impostor.
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        impostor = self.connect()
        impostor._send({"type": "resume", "code": code,
                        "player_id": guest_id,
                        "resume_token": "token-errado", "version": 1})
        reply = impostor.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        self.assertIsNone(impostor.player_id)

    def test_grace_expiry_removes_and_migrates_host(self):
        self.server.stop()
        self.server = KartServer(host=HOST, port=0, reconnect_grace=1.0)
        self.server.start()
        host, guest, _code = self.make_room()
        host.resume_token = None  # sem reconexão automática
        self.drop_connection(host)
        ok = wait_until(lambda: guest.is_host, timeout=6.0,
                        tick=guest.poll)
        self.assertTrue(ok, "após a graça, o convidado vira anfitrião")
        names = [p["name"] for p in guest.room["players"]]
        self.assertEqual(names, ["Bruno"])

    def test_ping_measures_latency_and_snapshot_seq_grows(self):
        host, guest, _code = self.make_room()
        host.send_ping()
        pong = host.wait_for(["pong", "error"], timeout=3.0)
        self.assertEqual(pong["type"], "pong")
        self.assertIn("t", pong)
        self.assertIn("server_time_ms", pong)
        self.assertIsNotNone(host.latency_ms)
        self.assertGreaterEqual(host.latency_ms, 0.0)
        guest.send_ready()
        host.send_start()
        seqs = []
        def collect():
            for message in host.poll():
                if message.get("type") == "state":
                    seqs.append(message["snapshot"]["seq"])
            guest.poll()
        ok = wait_until(lambda: len(seqs) >= 5, timeout=5.0, tick=collect)
        self.assertTrue(ok, seqs)
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(set(seqs)), len(seqs))

    def test_duplicate_names_get_suffix(self):
        _host, guest, _code = self.make_room("Ana", "Ana")
        names = [p["name"] for p in guest.room["players"]]
        self.assertEqual(names, ["Ana", "Ana (2)"])

    def test_replayed_input_seq_is_ignored(self):
        host, guest, _code = self.make_room()
        guest.send_ready()
        host.send_start()
        started = host.wait_for(["race_started", "error"], timeout=3.0)
        self.assertEqual(started["type"], "race_started", started)
        # Input legítimo com seq alto, depois replay com seq antigo
        # tentando frear: o servidor mantém o comando legítimo.
        host._send({"type": "input", "seq": 1000, "steer": 0.0,
                    "accelerate": True, "brake": False,
                    "use_item": False})
        time.sleep(0.2)
        host._send({"type": "input", "seq": 999, "steer": 0.0,
                    "accelerate": False, "brake": True,
                    "use_item": False})
        with self.server._lock:
            room = next(iter(self.server._rooms.values()))
        with room.lock:
            server_side = next(p for p in room.players
                               if p.player_id == host.player_id)
            self.assertTrue(server_side.input["accelerate"])
            self.assertFalse(server_side.input["brake"])

    def test_send_failure_does_not_enqueue_disconnected(self):
        # B1: input/ping que falham num socket morto não podem avisar
        # "disconnected" antes de a thread receptora tentar retomar a
        # vaga em graça -- era isso que jogava o jogador para o menu
        # mesmo com a reconexão automática funcionando.
        client = NetClient()
        client.connected = True
        client.room_code = "ABCD"
        client.player_id = "abc"
        client.resume_token = "token"

        class DeadSock:
            def __init__(self):
                self.shutdown_called = False

            def sendall(self, data):
                raise BrokenPipeError

            def shutdown(self, how):
                self.shutdown_called = True

        dead = DeadSock()
        client._socket = dead
        self.assertFalse(client.send_input(0.0, True, False, False))
        self.assertTrue(dead.shutdown_called)  # acorda a receptora
        self.assertEqual(list(client._queue), [])
        self.assertFalse(client._disconnect_notified)

    def test_no_disconnected_before_reconnected_while_sending(self):
        # B1 integração: martelar input durante a queda/reconexão não
        # gera disconnected antes (nem depois) do reconnected.
        host, guest, _code = self.make_room()
        host.poll()
        guest.poll()
        self.drop_connection(guest)
        messages = []
        def tick():
            guest.send_input(0.0, True, False, False)
            messages.extend(guest.poll())
            host.poll()
        ok = wait_until(
            lambda: any(m.get("type") == "reconnected" for m in messages),
            timeout=10.0, tick=tick)
        self.assertTrue(ok, messages)
        types = [m.get("type") for m in messages]
        self.assertNotIn("disconnected", types)
        self.assertLess(types.index("reconnecting"),
                        types.index("reconnected"))

    def test_server_without_grace_disconnects_promptly(self):
        # Graça desligada no servidor: nada de tentar retomar por
        # 25 s; o disconnected chega logo após a queda.
        self.server.stop()
        self.server = KartServer(host=HOST, port=0, reconnect_grace=None)
        self.server.start()
        host, guest, _code = self.make_room()
        self.assertTrue(guest._grace_known)
        self.assertIsNone(guest._reconnect_grace)
        guest.poll()
        self.drop_connection(guest)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(guest.poll()),
                     any(m.get("type") == "disconnected"
                         for m in messages))[1],
            timeout=4.0)
        self.assertTrue(ok, messages)
        self.assertFalse(any(m.get("type") == "reconnecting"
                             for m in messages))

    def test_grace_value_from_server_is_stored(self):
        host, guest, _code = self.make_room()
        self.assertTrue(host._grace_known)
        self.assertEqual(host._reconnect_grace, 6.0)
        self.assertEqual(guest._reconnect_grace, 6.0)

    def _start_race(self, host, guest):
        guest.send_ready()
        host.send_start()
        started = host.wait_for(["race_started", "error"], timeout=3.0)
        self.assertEqual(started["type"], "race_started", started)
        host.poll(); guest.poll()

    def _teleport_near_finish(self, player_id):
        with self.server._lock:
            room = next(iter(self.server._rooms.values()))
        # Espera a contagem acabar (o grid reposiciona no "vai").
        ok = wait_until(lambda: room.race is not None
                        and room.race.state == "racing", timeout=6.0)
        self.assertTrue(ok)
        with room.lock:
            kart = room.race.players[player_id]
            kart.distance = room.race.total_distance - 5.0
            kart.speed = 50.0
        return room

    def _drive_until_finished(self, client, timeout=10.0):
        messages = []
        def tick():
            client.send_input(0.0, True, False, False)
            messages.extend(client.poll())
        ok = wait_until(
            lambda: any(m.get("type") == "race_finished" for m in messages),
            timeout=timeout, tick=tick)
        self.assertTrue(ok, messages[-5:])
        return next(m for m in messages
                    if m.get("type") == "race_finished")

    def test_resume_after_finish_receives_results(self):
        # B2: corrida termina com o convidado offline em graça; ao
        # retomar ele recebe snapshot final + resultados (e o cliente
        # reemite race_finished), não um resumed vazio.
        self.server.stop()
        self.server = KartServer(host=HOST, port=0, reconnect_grace=20.0,
                                 dnf_timeout=1.0)
        self.server.start()
        host, guest, code = self.make_room()
        token, guest_id = guest.resume_token, guest.player_id
        self._start_race(host, guest)
        self._teleport_near_finish(host.player_id)
        guest.resume_token = None  # sem retomada automática
        self.drop_connection(guest)
        finished = self._drive_until_finished(host)
        self.assertEqual({r["name"] for r in finished["results"]},
                         {"Ana", "Bruno"})
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        self.assertEqual(reply["state"], "finished")
        self.assertIsNotNone(reply["snapshot"])
        self.assertEqual(reply["snapshot"]["state"], "finished")
        self.assertEqual({r["name"] for r in reply["results"]},
                         {"Ana", "Bruno"})
        self.assertEqual(back.results, reply["results"])
        # E o race_finished reemitido chega pela fila do poll().
        messages = []
        ok = wait_until(
            lambda: (messages.extend(back.poll()),
                     any(m.get("type") == "race_finished"
                         for m in messages))[1], timeout=3.0)
        self.assertTrue(ok, messages)

    def test_grace_expiry_unfinished_is_dnf_in_results(self):
        # B2: graça expira sem reconexão e sem terminar -> continua
        # nos resultados como DNF, não some da classificação.
        self.server.stop()
        self.server = KartServer(host=HOST, port=0, reconnect_grace=1.0,
                                 dnf_timeout=30.0)
        self.server.start()
        host, guest, _code = self.make_room()
        self._start_race(host, guest)
        room = self._teleport_near_finish(host.player_id)
        guest.resume_token = None
        self.drop_connection(guest)
        # Espera a graça expirar e o convidado sair da sala.
        ok = wait_until(
            lambda: len(room.players) == 1, timeout=6.0, tick=host.poll)
        self.assertTrue(ok, [p.name for p in room.players])
        finished = self._drive_until_finished(host)
        by_name = {r["name"]: r for r in finished["results"]}
        self.assertEqual(set(by_name), {"Ana", "Bruno"})
        self.assertFalse(by_name["Ana"]["dnf"])
        self.assertTrue(by_name["Bruno"]["dnf"])
        self.assertIsNone(by_name["Bruno"]["time"])
        self.assertEqual(by_name["Bruno"]["position"], 2)
        self.assertIn(by_name["Bruno"]["id"], finished["dnf"])

    # -- B3: half-open / stall / watchdog / close ----------------------

    def _fake_server(self, handler):
        """Servidor TCP falso: handler(conn, index) por conexão."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, 0))
        listener.listen(5)
        listener.settimeout(0.2)
        self.addCleanup(listener.close)
        state = {"index": 0, "stop": False}
        def accept_loop():
            while not state["stop"]:
                try:
                    conn, _addr = listener.accept()
                except socket.timeout:
                    continue
                except OSError:
                    return
                state["index"] += 1
                def run_handler(conn=conn, index=state["index"]):
                    # Fecha sempre (correção 5): handler que sai
                    # por exceção/timeout deixava socket aberto e
                    # ResourceWarning no fim da suíte.
                    try:
                        handler(conn, index)
                    except (OSError, ConnectionError):
                        pass
                    finally:
                        try:
                            conn.close()
                        except OSError:
                            pass
                threading.Thread(target=run_handler,
                                 daemon=True).start()
        threading.Thread(target=accept_loop, daemon=True).start()
        self.addCleanup(state.__setitem__, "stop", True)
        return listener.getsockname()[1]

    @staticmethod
    def _fake_readline(conn, buffer):
        while b"\n" not in buffer:
            chunk = conn.recv(65536)
            if not chunk:
                raise ConnectionError
            buffer += chunk
        line, buffer = buffer.split(b"\n", 1)
        return json.loads(line.decode("utf-8")), buffer

    def _patch_watchdog_fast(self):
        old = (net_client_module._STALL_TIMEOUT_SECONDS,
               net_client_module._SILENCE_PROBE_SECONDS,
               net_client_module._PROBE_INTERVAL_SECONDS)
        net_client_module._STALL_TIMEOUT_SECONDS = 2.0
        net_client_module._SILENCE_PROBE_SECONDS = 0.4
        net_client_module._PROBE_INTERVAL_SECONDS = 0.4
        def restore():
            (net_client_module._STALL_TIMEOUT_SECONDS,
             net_client_module._SILENCE_PROBE_SECONDS,
             net_client_module._PROBE_INTERVAL_SECONDS) = old
        self.addCleanup(restore)

    def test_half_open_silent_server_triggers_reconnect(self):
        # Servidor aceita, cria a sala e depois some SEM fechar o
        # socket (half-open): o watchdog tem de declarar a conexão
        # morta e entrar em reconnecting, não esperar para sempre.
        self._patch_watchdog_fast()
        def handler(conn, index):
            conn.settimeout(5.0)
            buffer = b""
            try:
                while True:
                    message, buffer = self._fake_readline(conn, buffer)
                    if message.get("type") == "hello":
                        conn.sendall(b'{"type": "hello_ack",'
                                     b' "version": 1}\n')
                    elif message.get("type") == "create_room":
                        conn.sendall(json.dumps({
                            "type": "room_created", "code": "ABCD",
                            "player_id": "p1", "is_host": True,
                            "resume_token": "tok",
                            "reconnect_grace": 6.0, "version": 1,
                            "room": {"code": "ABCD", "players": []},
                        }).encode("utf-8") + b"\n")
                    # ping/resume/etc.: silêncio total, socket aberto.
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                conn.close()
        port = self._fake_server(handler)
        client = NetClient()
        self.clients.append(client)
        client.connect(HOST, port, timeout=2.0)
        client.create_room("Ana")
        created = client.wait_for(["room_created", "error"], timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(client.poll()),
                     any(m.get("type") == "reconnecting"
                         for m in messages))[1],
            timeout=8.0)
        self.assertTrue(ok, messages)

    def test_state_stall_with_pong_triggers_reconnect(self):
        # Servidor responde pong (silêncio/ping ok) mas os estados da
        # corrida param: stall de estado também derruba p/ reconectar.
        self._patch_watchdog_fast()
        def handler(conn, index):
            conn.settimeout(5.0)
            buffer = b""
            try:
                while True:
                    message, buffer = self._fake_readline(conn, buffer)
                    kind = message.get("type")
                    if kind == "hello":
                        conn.sendall(b'{"type": "hello_ack",'
                                     b' "version": 1}\n')
                    elif kind == "create_room":
                        conn.sendall(json.dumps({
                            "type": "room_created", "code": "ABCD",
                            "player_id": "p1", "is_host": True,
                            "resume_token": "tok",
                            "reconnect_grace": 6.0, "version": 1,
                            "room": {"code": "ABCD", "players": []},
                        }).encode("utf-8") + b"\n")
                        conn.sendall(json.dumps({
                            "type": "race_started",
                            "snapshot": {"state": "racing", "seq": 1,
                                         "players": []},
                        }).encode("utf-8") + b"\n")
                    elif kind == "ping":
                        conn.sendall(json.dumps(
                            {"type": "pong",
                             "t": message.get("t")}).encode("utf-8")
                            + b"\n")
                    # resume: silêncio (a retomada vai falhar depois;
                    # o que importa é o reconnecting do watchdog).
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                conn.close()
        port = self._fake_server(handler)
        client = NetClient()
        self.clients.append(client)
        client.connect(HOST, port, timeout=2.0)
        client.create_room("Ana")
        created = client.wait_for(["room_created", "error"], timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(client.poll()),
                     any(m.get("type") == "reconnecting"
                         for m in messages))[1],
            timeout=8.0)
        self.assertTrue(ok, messages)

    def test_resume_takeover_of_still_connected_slot(self):
        # Half-open do outro lado: cliente reconecta com o token
        # antes de o servidor perceber a queda da conexão antiga.
        # A retomada assume a vaga e derruba a conexão substituída.
        host, guest, code = self.make_room()
        guest_id, token = guest.player_id, guest.resume_token
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        self.assertEqual(back.player_id, guest_id)
        with self.server._lock:
            room = next(iter(self.server._rooms.values()))
        with room.lock:
            self.assertEqual(len(room.players), 2)
            self.assertIn(back.player_id,
                          [p.player_id for p in room.players])
        # A conexão antiga cai e não retoma com o token já rodado.
        messages = []
        ok = wait_until(
            lambda: (messages.extend(guest.poll()),
                     any(m.get("type") == "disconnected"
                         for m in messages))[1],
            timeout=8.0, tick=host.poll)
        self.assertTrue(ok, messages)
        self.assertTrue(back.connected)

    def test_close_during_reconnect_does_not_resurrect(self):
        host, guest, _code = self.make_room()
        guest.poll()
        self.server.stop()  # reconexões vão falhar (backoff cresce)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(guest.poll()),
                     any(m.get("type") == "reconnecting"
                         for m in messages))[1],
            timeout=5.0)
        self.assertTrue(ok, messages)
        time.sleep(1.2)  # dentro do backoff entre tentativas
        started = time.monotonic()
        guest.close()
        self.assertLess(time.monotonic() - started, 2.0)
        self.clients.remove(guest)
        time.sleep(2.5)
        later = guest.poll()
        self.assertFalse(any(m.get("type") in ("reconnected",
                                               "disconnected")
                             for m in later), later)
        self.assertFalse(guest.connected)

    def test_close_with_stalled_send_lock_returns(self):
        host, guest, _code = self.make_room()
        guest._send_lock.acquire()  # simula envio travado segurando
        try:
            started = time.monotonic()
            guest.close()
            self.assertLess(time.monotonic() - started, 2.5)
        finally:
            guest._send_lock.release()
        self.clients.remove(guest)

    def test_race_silence_watchdog_holds_slot_in_grace(self):
        # Cliente cru que entra, lê os estados mas nunca manda nada:
        # o watchdog do servidor derruba por silêncio na corrida e a
        # vaga fica em graça (connected=false), sem remoção imediata.
        old = server_module.RACE_SILENCE_TIMEOUT
        server_module.RACE_SILENCE_TIMEOUT = 2.0
        self.addCleanup(
            setattr, server_module, "RACE_SILENCE_TIMEOUT", old)
        host = self.connect()
        host.create_room("Ana", laps=1)
        created = host.wait_for(["room_created", "error"], timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(raw.close)
        raw.settimeout(5.0)
        raw.connect((HOST, self.server.port))
        raw.sendall(json.dumps({
            "type": "join_room", "code": created["code"],
            "name": "Calado", "version": 1}).encode("utf-8") + b"\n")
        stop_reading = threading.Event()
        def drain():
            raw.settimeout(0.5)
            while not stop_reading.is_set():
                try:
                    if not raw.recv(65536):
                        return
                except (socket.timeout, OSError):
                    continue
        threading.Thread(target=drain, daemon=True).start()
        self.addCleanup(stop_reading.set)
        time.sleep(0.3)
        host.poll()
        host.send_start()
        seen = []
        def tick():
            host.send_input(0.0, True, False, False)
            seen.extend(host.poll())
        ok = wait_until(
            lambda: any(
                m.get("type") == "room_update" and any(
                    p["name"] == "Calado" and p.get("connected") is False
                    for p in m["room"]["players"])
                for m in seen),
            timeout=10.0, tick=tick)
        self.assertTrue(ok, seen[-5:])
        # Continua na sala (graça), não foi removido de vez.
        names = [p["name"] for p in host.room["players"]]
        self.assertEqual(sorted(names), ["Ana", "Calado"])

    def test_resume_wrong_version_is_rejected_with_code(self):
        host, guest, code = self.make_room()
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest.player_id,
                    "resume_token": guest.resume_token, "version": 999})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        self.assertEqual(reply.get("code"), "version_mismatch")

    def test_correct_token_resume_bypasses_join_lockout(self):
        # Impostor erra o token e estoura o limite do IP; o dono, com
        # o token correto, ainda retoma (senão o lockout de 60 s
        # trancava o dono fora até a graça de 30 s expirar).
        self.server.stop()
        self.server = KartServer(host=HOST, port=0, reconnect_grace=20.0,
                                 join_failure_limit=1,
                                 join_ip_failure_limit=1)
        self.server.start()
        host, guest, code = self.make_room()
        token, guest_id = guest.resume_token, guest.player_id
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        impostor = self.connect()
        impostor._send({"type": "resume", "code": code,
                        "player_id": guest_id,
                        "resume_token": "errado", "version": 1})
        reply = impostor.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_expired", reply)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        self.assertEqual(back.player_id, guest_id)

    def test_input_seq_resets_on_resume(self):
        # Cliente reiniciado retoma com seq do 1: input não pode ser
        # ignorado pelo anti-replay da sessão antiga.
        host, guest, code = self.make_room()
        token, guest_id = guest.resume_token, guest.player_id
        guest._send({"type": "input", "seq": 1000, "steer": 0.0,
                     "accelerate": False, "brake": True,
                     "use_item": False})
        time.sleep(0.2)
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        back._send({"type": "input", "seq": 1, "steer": 0.0,
                    "accelerate": True, "brake": False,
                    "use_item": False})
        time.sleep(0.2)
        with self.server._lock:
            room = next(iter(self.server._rooms.values()))
        with room.lock:
            server_side = next(p for p in room.players
                               if p.player_id == guest_id)
            self.assertTrue(server_side.input["accelerate"])
            self.assertFalse(server_side.input["brake"])


    # -- rodada 2: resume idempotente / orçamento / close / stop ----

    def _delay_first_resumed(self, delay=4.0):
        """Atrasa só o 1º ``resumed`` do servidor (resposta perdida)."""
        original = server_module._Client.send
        state = {"delayed": False}
        def send(client_self, message):
            if (message.get("type") == "resumed"
                    and not state["delayed"]):
                state["delayed"] = True
                timer = threading.Timer(
                    delay, original, args=(client_self, message))
                timer.daemon = True
                timer.start()
                return True
            return original(client_self, message)
        server_module._Client.send = send
        self.addCleanup(setattr, server_module._Client, "send", original)
        return state

    def test_delayed_resumed_retry_with_old_token_reconnects(self):
        # Bloqueante: o servidor processa o resume e RODA o token, mas
        # o ``resumed`` demora >3 s (espera da tentativa). O cliente
        # desiste da tentativa e retenta com o token ANTIGO: sem
        # idempotência a retentativa recebia resume_expired e o
        # jogador caía para o menu com a vaga ainda guardada.
        self._delay_first_resumed(4.0)
        host, guest, _code = self.make_room()
        guest_id = guest.player_id
        old_token = guest.resume_token
        host.poll(); guest.poll()
        self.drop_connection(guest)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(guest.poll()), host.poll(),
                     any(m.get("type") == "reconnected"
                         for m in messages))[2],
            timeout=15.0)
        self.assertTrue(ok, messages)
        types = [m.get("type") for m in messages]
        self.assertNotIn("disconnected", types)
        self.assertEqual(guest.player_id, guest_id)
        self.assertTrue(guest.connected)
        self.assertNotEqual(guest.resume_token, old_token)

    def test_old_token_retry_needs_same_resume_id(self):
        # A retentativa idempotente exige o mesmo resume_id do
        # episódio: token antigo sozinho (vazado/replay) não retoma.
        host, guest, code = self.make_room()
        guest_id, token = guest.player_id, guest.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "resume_id": "episodio-1", "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        issued = reply["resume_token"]
        self.assertNotEqual(issued, token)
        # Replay do token antigo sem o resume_id: recusado.
        replay = self.connect()
        replay._send({"type": "resume", "code": code,
                      "player_id": guest_id, "resume_token": token,
                      "version": 1})
        reply = replay.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        self.assertEqual(reply.get("code"), "resume_expired")
        # Replay com resume_id errado: recusado também.
        replay2 = self.connect()
        replay2._send({"type": "resume", "code": code,
                       "player_id": guest_id, "resume_token": token,
                       "resume_id": "episodio-2", "version": 1})
        reply = replay2.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        # Duplicado do mesmo episódio com a sessão VIVA: não derruba
        # a sessão nem roda o token (era o bloqueante da rodada 3:
        # o duplicado atrasado matava a sessão e invalidava o token
        # guardado). Responde resume_in_progress, retentável.
        dup = self.connect()
        dup._send({"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": token,
                   "resume_id": "episodio-1", "version": 1})
        reply = dup.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        self.assertEqual(reply.get("code"), "resume_in_progress")
        self.assertTrue(back.connected)
        self.assertEqual(back.resume_token, issued)
        # Retentativa legítima (resumed perdido, conexão anterior
        # caiu): mesmo token antigo + mesmo episódio retoma e
        # recebe o MESMO token já emitido, sem rodar de novo.
        back.resume_token = None  # sem reconexão automática do dono
        self.drop_connection(back)
        time.sleep(0.4)
        retry = self.connect()
        retry._send({"type": "resume", "code": code,
                     "player_id": guest_id, "resume_token": token,
                     "resume_id": "episodio-1", "version": 1})
        reply = retry.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        self.assertEqual(retry.player_id, guest_id)
        self.assertEqual(reply["resume_token"], issued)

    def test_client_budget_covers_server_grace_window(self):
        # Grave: o orçamento do cliente começava na detecção dele e
        # acabava (graça+2) antes de a graça do servidor terminar
        # (a graça só começa quando o SERVIDOR percebe a queda, o
        # que pode ser bem depois). O servidor informa a janela
        # total (detecção + graça) e o cliente tenta até lá.
        host, guest, _code = self.make_room()
        self.assertIsNotNone(guest._reconnect_window)
        self.assertGreater(guest._reconnect_window,
                           guest._reconnect_grace + 2.0)
        self.assertGreaterEqual(guest._reconnect_budget(),
                                guest._reconnect_window)
        # Sem janela informada (servidor antigo), a margem cobre
        # backoff + tentativa + diferença de detecção, não só 2 s.
        legacy = NetClient()
        legacy._grace_known = True
        legacy._reconnect_grace = 30.0
        self.assertGreaterEqual(legacy._reconnect_budget(), 30.0 + 10.0)
        # Graça absurda/infinita nunca vira orçamento infinito.
        legacy._reconnect_window = float("inf")
        self.assertLess(legacy._reconnect_budget(), 10000.0)

    def test_close_during_resume_attempt_frees_slot(self):
        # Grave: close() durante a retomada (resumed atrasado, token
        # já rodado no servidor) segurava a vaga pelo resto da
        # graça: o anfitrião não migrava e a sala ficava travada.
        self._delay_first_resumed(5.0)
        host, guest, _code = self.make_room()
        host.poll(); guest.poll()
        self.drop_connection(host)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(host.poll()), guest.poll(),
                     any(m.get("type") == "reconnecting"
                         for m in messages))[2],
            timeout=5.0)
        self.assertTrue(ok, messages)
        time.sleep(1.5)  # tentativa de resume já chegou ao servidor
        started = time.monotonic()
        host.close()
        self.assertLess(time.monotonic() - started, 4.0)
        self.clients.remove(host)
        ok = wait_until(lambda: guest.is_host, timeout=4.0,
                        tick=guest.poll)
        self.assertTrue(ok, "close na retomada libera a vaga na hora")
        names = [p["name"] for p in guest.room["players"]]
        self.assertEqual(names, ["Bruno"])

    def test_abandon_resume_then_resume_is_rejected(self):
        # abandon_resume com token válido libera a vaga e o mesmo
        # token não ressuscita a vaga depois (resume em voo).
        host, guest, code = self.make_room()
        guest_id, token = guest.player_id, guest.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        bye = self.connect()
        bye._send({"type": "abandon_resume", "code": code,
                   "player_id": guest_id, "resume_token": token,
                   "version": 1})
        reply = bye.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "left", reply)
        ok = wait_until(
            lambda: [p["name"] for p in host.room["players"]] == ["Ana"],
            timeout=3.0, tick=host.poll)
        self.assertTrue(ok, host.room)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        self.assertEqual(reply.get("code"), "resume_expired")

    def test_stop_with_accept_placeholder_socket(self):
        # Grave: stop() com o socket placeholder do accept ainda em
        # _clients chamava close(force=True) num socket cru -> crash.
        placeholder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with self.server._lock:
            self.server._clients.add(placeholder)
        self.server.stop()  # não pode levantar
        self.assertEqual(placeholder.fileno(), -1)

    # -- rodada 3: duplicado fora de ordem / atômico / close / janela --

    def test_duplicate_out_of_order_episodes_do_not_kill_session(self):
        # Duplicados atrasados, fora de ordem: episódio antigo depois
        # do novo, e duplicado do episódio atual com sessão viva.
        # Nenhum derruba a sessão nem invalida o token guardado.
        host, guest, code = self.make_room()
        guest_id, t0 = guest.player_id, guest.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": t0,
                    "resume_id": "ep-1", "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        t1 = reply["resume_token"]
        # Nova queda, episódio novo com o token atual: roda p/ t2.
        back.resume_token = None
        self.drop_connection(back)
        time.sleep(0.3)
        back2 = self.connect()
        back2._send({"type": "resume", "code": code,
                     "player_id": guest_id, "resume_token": t1,
                     "resume_id": "ep-2", "version": 1})
        reply = back2.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        t2 = reply["resume_token"]
        self.assertNotEqual(t2, t1)
        # Duplicado atrasado do episódio ANTIGO (t0/ep-1): recusado,
        # sessão viva intacta, token guardado continua válido.
        stale = self.connect()
        stale._send({"type": "resume", "code": code,
                     "player_id": guest_id, "resume_token": t0,
                     "resume_id": "ep-1", "version": 1})
        reply = stale.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "error", reply)
        self.assertTrue(back2.connected)
        self.assertEqual(back2.resume_token, t2)
        # Duplicado do episódio ATUAL (t1/ep-2) com sessão viva:
        # resume_in_progress, sem takeover nem rotação.
        dup = self.connect()
        dup._send({"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t1,
                   "resume_id": "ep-2", "version": 1})
        reply = dup.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_in_progress", reply)
        self.assertTrue(back2.connected)
        self.assertEqual(back2.resume_token, t2)
        # E a sessão viva segue utilizável (ping/pong).
        back2.poll()
        back2.send_ping()
        pong = back2.wait_for(["pong"], timeout=3.0)
        self.assertIsNotNone(pong)

    def test_abandon_vs_resume_race_always_frees_slot(self):
        # abandon x resume concorrentes: atômico -- ou o abandono
        # vence e o resume é barrado, ou o resume vence e o abandono
        # libera a vaga nova. Nunca sobra vaga viva após o close().
        host, guest, code = self.make_room()
        for round_no in range(8):
            if round_no:
                guest = self.connect()
                guest.join_room(code, f"Bruno{round_no}")
                joined = guest.wait_for(["joined", "error"], timeout=3.0)
                self.assertEqual(joined["type"], "joined", joined)
            guest_id, token = guest.player_id, guest.resume_token
            guest.resume_token = None
            self.drop_connection(guest)
            time.sleep(0.25)
            racer_resume = self.connect()
            racer_abandon = self.connect()
            barrier = threading.Barrier(2)
            def send_resume():
                barrier.wait()
                racer_resume._send({
                    "type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "resume_id": f"ep-race-{round_no}", "version": 1})
            def send_abandon():
                barrier.wait()
                racer_abandon._send({
                    "type": "abandon_resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "resume_id": f"ep-race-{round_no}", "version": 1})
            threads = [threading.Thread(target=send_resume),
                       threading.Thread(target=send_abandon)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=3.0)
            abandon_reply = racer_abandon.wait_for(
                ["left", "error"], timeout=3.0)
            resume_reply = racer_resume.wait_for(
                ["resumed", "error"], timeout=3.0)
            self.assertEqual(abandon_reply["type"], "left",
                             abandon_reply)
            # resume_reply pode ser None: se o abandono vence logo
            # após a retomada, ele fecha a conexão retomada e o
            # ``resumed`` em voo se perde (o cliente recebe a queda
            # definitiva). O invariante é a vaga liberada, abaixo.
            if resume_reply and resume_reply["type"] == "error":
                self.assertEqual(resume_reply.get("code"),
                                 "resume_expired", resume_reply)
            # Invariante: a vaga foi liberada, host sozinho na sala.
            ok = wait_until(
                lambda: [p["name"] for p in host.room["players"]]
                == ["Ana"], timeout=3.0, tick=host.poll)
            self.assertTrue(ok, host.room)
            racer_resume.resume_token = None
            racer_abandon.resume_token = None
            racer_resume.close()
            racer_abandon.close()

    def test_close_total_budget_includes_leave_and_abandon(self):
        # Grave: o orçamento do close() só começava depois do leave
        # (total ~2,6 s). Agora leave+join+abandono dividem 1,2 s.
        self.assertLessEqual(
            net_client_module._CLOSE_BUDGET_SECONDS, 1.2)
        host, guest, _code = self.make_room()
        # Abandono que consome todo o timeout que receber (servidor
        # morto no Windows): o total continua dentro do orçamento.
        original = NetClient.__dict__["_send_abandon"]
        seen = {}
        def slow_abandon(host_, port, code_, player_id, token,
                         resume_id, timeout=1.0, secret=None):
            seen["timeout"] = timeout
            time.sleep(timeout)
        NetClient._send_abandon = staticmethod(slow_abandon)
        self.addCleanup(setattr, NetClient, "_send_abandon", original)
        guest._send_lock.acquire()  # leave impossível: vai de abandono
        try:
            started = time.monotonic()
            guest.close()
            elapsed = time.monotonic() - started
        finally:
            guest._send_lock.release()
        self.clients.remove(guest)
        self.assertIn("timeout", seen)
        self.assertLess(elapsed, 1.35, elapsed)
        # Close normal (leave) também fica bem dentro do orçamento.
        started = time.monotonic()
        host.close()
        self.assertLess(time.monotonic() - started, 0.6)
        self.clients.remove(host)

    def test_reconnect_window_default_is_short(self):
        # Grave: janela padrão de 210 s (idle 180 + graça 30) segurava
        # retentativa/token anterior por minutos. Padrão agora: 60 s.
        default = KartServer(host=HOST, port=0)
        self.assertEqual(default.reconnect_window, 60.0)
        client = NetClient()
        client._apply_grace({"reconnect_grace": 30.0,
                             "reconnect_window": 60.0})
        self.assertLessEqual(client._reconnect_budget(), 70.0)
        # Servidor absurdo não segura o jogador por minutos.
        client._apply_grace({"reconnect_grace": 3600.0,
                             "reconnect_window": 3600.0})
        self.assertLessEqual(client._reconnect_budget(), 120.0)
        # Envelope rodada 4: graça/idle gigantes são limitados --
        # detecção <=30 s, janela <=110 s, orçamento do cliente
        # <=115 s e token anterior (com prova) cobre a janela.
        big = KartServer(host=HOST, port=0, reconnect_grace=600.0,
                         idle_timeout=600.0)
        self.assertEqual(big.reconnect_grace, 80.0)
        self.assertEqual(big.detection_timeout, 30.0)
        self.assertEqual(big.reconnect_window, 110.0)
        # Epsilon de float: (t + 115) - t pode ler
        # 115.00000000000006 conforme a magnitude do
        # monotonic (flake no CI Windows), sem a janela
        # passar de 115 s de verdade.
        self.assertLessEqual(
            big._idempotency_deadline() - time.monotonic(), 115.001)
        self.assertGreaterEqual(
            big._idempotency_deadline() - time.monotonic(), 110.0)
        # Sem prova (legado), token anterior só cobre a retentativa.
        self.assertLessEqual(
            big._idempotency_deadline(with_proof=False)
            - time.monotonic(), 20.0)

    def test_infinite_grace_is_rejected(self):
        # Grave: graça inf/NaN virava Timer/orçamento infinito e
        # JSON inválido (Infinity). Vira "sem graça", finito.
        for bad in (float("inf"), float("-inf"), float("nan")):
            server = KartServer(host=HOST, port=0, reconnect_grace=bad)
            self.assertIsNone(server.reconnect_grace)
            self.assertIsNone(server.reconnect_window)
        huge = KartServer(host=HOST, port=0, reconnect_grace=10 ** 9)
        self.assertLessEqual(huge.reconnect_grace, 80.0)
        client = NetClient()
        client._apply_grace({"reconnect_grace": float("inf"),
                             "reconnect_window": float("inf")})
        self.assertTrue(client._grace_known)
        self.assertIsNone(client._reconnect_grace)
        self.assertIsNone(client._reconnect_window)

    # -- rodada 4: envelope / prova / retry_after / lock / close ----

    def test_config_envelope_idle_600_and_none(self):
        # Grave 1: idle=600 gerava janela 630 s com token anterior
        # de 60 s e orçamento do cliente de 120 s; idle=None não
        # detectava queda no lobby. Envelope coerente nos dois.
        for idle in (600.0, None):
            server = KartServer(host=HOST, port=0,
                                reconnect_grace=30.0, idle_timeout=idle)
            self.assertEqual(server.detection_timeout, 30.0)
            self.assertEqual(server.reconnect_window, 60.0)
            client = NetClient()
            client._apply_grace({"reconnect_grace": 30.0,
                                 "reconnect_window":
                                 server.reconnect_window})
            self.assertLessEqual(client._reconnect_budget(), 65.0)
            # Token anterior com prova cobre janela+orçamento.
            self.assertGreaterEqual(
                server._idempotency_deadline() - time.monotonic(),
                client._reconnect_budget() - 0.01)
        self.assertEqual(server_module.LOBBY_SILENCE_TIMEOUT, 30.0)

    def _raw_silent_lobby_guest(self, code):
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(raw.close)
        raw.settimeout(5.0)
        raw.connect((HOST, self.server.port))
        raw.sendall(json.dumps({
            "type": "join_room", "code": code, "name": "Calado",
            "version": 1}).encode("utf-8") + b"\n")
        buffer = b""
        joined = None
        while joined is None:
            chunk = raw.recv(65536)
            self.assertTrue(chunk)
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                message = json.loads(line.decode("utf-8"))
                if message.get("type") == "joined":
                    joined = message
        stop_reading = threading.Event()
        def drain():
            raw.settimeout(0.5)
            while not stop_reading.is_set():
                try:
                    if not raw.recv(65536):
                        return
                except (socket.timeout, OSError):
                    continue
        threading.Thread(target=drain, daemon=True).start()
        self.addCleanup(stop_reading.set)
        return raw, joined

    def test_lobby_silence_detected_with_idle_none_and_600(self):
        # Graves 1/7: lobby ocioso > limiar (30 s reais; aqui o
        # limiar é acelerado p/ 1 s) cai p/ a graça mesmo com
        # idle_timeout=None e com idle_timeout=600 (>60).
        old = server_module.LOBBY_SILENCE_TIMEOUT
        server_module.LOBBY_SILENCE_TIMEOUT = 1.0
        self.addCleanup(
            setattr, server_module, "LOBBY_SILENCE_TIMEOUT", old)
        for idle in (None, 600.0):
            self.server.stop()
            self.server = KartServer(host=HOST, port=0,
                                     reconnect_grace=6.0,
                                     idle_timeout=idle)
            self.server.start()
            host = self.connect()
            host.create_room("Ana", laps=1)
            created = host.wait_for(["room_created", "error"],
                                    timeout=3.0)
            self.assertEqual(created["type"], "room_created", created)
            _raw, joined = self._raw_silent_lobby_guest(created["code"])
            seen = []
            ok = wait_until(
                lambda: (seen.extend(host.poll()),
                         any(m.get("type") == "room_update" and any(
                             p["name"] == "Calado"
                             and p.get("connected") is False
                             for p in m["room"]["players"])
                             for m in seen))[1],
                timeout=6.0)
            self.assertTrue(ok, (idle, seen[-3:]))
            # Vaga guardada em graça (não removida) e retomável.
            self.assertEqual(
                sorted(p["name"] for p in host.room["players"]),
                ["Ana", "Calado"])
            back = self.connect()
            back._send({"type": "resume", "code": created["code"],
                        "player_id": joined["player_id"],
                        "resume_token": joined["resume_token"],
                        "version": 1})
            reply = back.wait_for(["resumed", "error"], timeout=3.0)
            self.assertEqual(reply["type"], "resumed", reply)
            back.close()
            self.clients.remove(back)
            host.close()
            self.clients.remove(host)

    def test_prev_token_needs_episode_proof(self):
        # Grave 3: token anterior + resume_id capturados não são
        # credencial plena -- sem a prova de episódio (uso único)
        # não há takeover da vaga offline nem abandono da viva.
        host, guest, code = self.make_room()
        guest_id, t0 = guest.player_id, guest.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        owner = self.connect()
        owner._resume_episode_secret = "segredo-do-episodio"
        message = {"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-prova", "version": 1}
        message.update(owner._resume_proof_fields())
        owner._send(message)
        reply = owner.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        issued = reply["resume_token"]
        # Abandono da sessão viva só com token anterior: challenge.
        attacker = self.connect()
        attacker._send({"type": "abandon_resume", "code": code,
                        "player_id": guest_id, "resume_token": t0,
                        "resume_id": "ep-prova", "version": 1})
        reply = attacker.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_challenge", reply)
        self.assertEqual(reply.get("proof_index"), 0)
        self.assertIn("retry_after", reply)
        # Rodada 5: challenge não vaza prazo/estado da vaga p/
        # quem ainda não provou o episódio.
        self.assertNotIn("resume_deadline_in", reply)
        self.assertTrue(owner.connected)
        owner.poll()
        owner.send_ping()
        self.assertIsNotNone(owner.wait_for(["pong"], timeout=3.0))
        # Vaga offline: takeover sem prova também para no challenge.
        owner.resume_token = None
        self.drop_connection(owner)
        time.sleep(0.4)
        attacker._send({"type": "resume", "code": code,
                        "player_id": guest_id, "resume_token": t0,
                        "resume_id": "ep-prova", "version": 1})
        reply = attacker.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_challenge", reply)
        attacker._send({"type": "resume", "code": code,
                        "player_id": guest_id, "resume_token": t0,
                        "resume_id": "ep-prova", "version": 1,
                        "resume_proof_reveal": "revelacao-errada"})
        reply = attacker.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_challenge", reply)
        # Dono revela o índice 0: retoma com o MESMO token emitido.
        retry = self.connect()
        retry._resume_episode_secret = "segredo-do-episodio"
        message = {"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-prova", "version": 1}
        message.update(retry._resume_proof_fields(0))
        retry._send(message)
        reply = retry.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        self.assertEqual(reply["resume_token"], issued)
        # Replay da revelação consumida (índice 0) não abandona.
        attacker._send({"type": "abandon_resume", "code": code,
                        "player_id": guest_id, "resume_token": t0,
                        "resume_id": "ep-prova", "version": 1,
                        "resume_proof_reveal":
                        retry._proof_reveal("segredo-do-episodio", 0)})
        reply = attacker.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_challenge", reply)
        self.assertEqual(reply.get("proof_index"), 1)
        self.assertTrue(retry.connected)
        # Dono abandona revelando o índice 1: vaga liberada.
        bye = self.connect()
        bye._send({"type": "abandon_resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-prova", "version": 1,
                   "resume_proof_reveal":
                   retry._proof_reveal("segredo-do-episodio", 1)})
        reply = bye.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "left", reply)
        ok = wait_until(
            lambda: [p["name"] for p in host.room["players"]] == ["Ana"],
            timeout=3.0, tick=host.poll)
        self.assertTrue(ok, host.room)

    def test_resume_in_progress_fields_and_client_extension(self):
        # Grave 2/7: duplicado recebe retry_after + prazo, e o
        # NetClient honra a espera estendendo o orçamento.
        host, guest, code = self.make_room()
        guest_id, t0 = guest.player_id, guest.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": t0,
                    "resume_id": "ep-dup", "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        dup = self.connect()
        dup._send({"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-dup", "version": 1})
        reply = dup.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_in_progress", reply)
        self.assertGreaterEqual(reply["retry_after"], 0.5)
        self.assertGreater(reply["resume_deadline_in"], 0.0)
        # Unidade: extensão pelo prazo, com teto absoluto de 120 s.
        client = NetClient()
        client._resume_retry_after = 10.0
        client._resume_deadline_in = 30.0
        start = time.monotonic()
        deadline, delay = client._extend_reconnect_deadline(
            start + 1.0, start, 0.5)
        self.assertGreaterEqual(deadline, start + 29.0)
        self.assertEqual(delay, 10.0)
        client._resume_retry_after = 10.0
        client._resume_deadline_in = 10000.0
        deadline, _delay = client._extend_reconnect_deadline(
            start + 1.0, start, 0.5)
        self.assertLessEqual(deadline, start + 120.0)

    def test_netclient_resume_in_progress_extends_budget(self):
        # Grave 2/7 integração: orçamento original curto (janela
        # 0,2 s) estouraria antes da 3ª tentativa; o retry_after
        # do resume_in_progress estende e a retomada pousa.
        old = (net_client_module._STALL_TIMEOUT_SECONDS,
               net_client_module._SILENCE_PROBE_SECONDS,
               net_client_module._PROBE_INTERVAL_SECONDS)
        net_client_module._STALL_TIMEOUT_SECONDS = 1.0
        net_client_module._SILENCE_PROBE_SECONDS = 0.3
        net_client_module._PROBE_INTERVAL_SECONDS = 0.3
        def restore():
            (net_client_module._STALL_TIMEOUT_SECONDS,
             net_client_module._SILENCE_PROBE_SECONDS,
             net_client_module._PROBE_INTERVAL_SECONDS) = old
        self.addCleanup(restore)
        attempts = []
        def handler(conn, index):
            conn.settimeout(10.0)
            buffer = b""
            try:
                while True:
                    message, buffer = self._fake_readline(conn, buffer)
                    kind = message.get("type")
                    if kind == "hello":
                        conn.sendall(b'{"type": "hello_ack",'
                                     b' "version": 1}\n')
                    elif kind == "create_room":
                        conn.sendall(json.dumps({
                            "type": "room_created", "code": "ABCD",
                            "player_id": "p1", "is_host": True,
                            "resume_token": "tok",
                            "reconnect_grace": 0.2,
                            "reconnect_window": 0.2, "version": 1,
                            "room": {"code": "ABCD", "players": []},
                        }).encode("utf-8") + b"\n")
                    elif kind == "resume":
                        attempts.append(time.monotonic())
                        if len(attempts) < 3:
                            conn.sendall(json.dumps({
                                "type": "error",
                                "code": "resume_in_progress",
                                "message": "tentando de novo",
                                "retry_after": 3.0,
                                "resume_deadline_in": 30.0,
                            }).encode("utf-8") + b"\n")
                        else:
                            conn.sendall(json.dumps({
                                "type": "resumed", "code": "ABCD",
                                "player_id": "p1", "is_host": True,
                                "resume_token": "tok2",
                                "reconnect_grace": 0.2,
                                "reconnect_window": 0.2,
                                "version": 1, "state": "lobby",
                                "room": {"code": "ABCD",
                                         "players": []},
                            }).encode("utf-8") + b"\n")
                    # ping: silêncio (watchdog dispara a retomada)
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                conn.close()
        port = self._fake_server(handler)
        client = NetClient()
        self.clients.append(client)
        client.connect(HOST, port, timeout=2.0)
        client.create_room("Ana")
        created = client.wait_for(["room_created", "error"], timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        messages = []
        ok = wait_until(
            lambda: (messages.extend(client.poll()),
                     any(m.get("type") == "reconnected"
                         for m in messages))[1],
            timeout=15.0)
        self.assertTrue(ok, messages)
        self.assertEqual(len(attempts), 3)
        # retry_after de 3 s honrado entre as tentativas.
        self.assertGreaterEqual(attempts[1] - attempts[0], 2.8)
        self.assertGreaterEqual(attempts[2] - attempts[1], 2.8)
        self.assertNotIn("disconnected",
                         [m.get("type") for m in messages])

    def test_duplicate_flood_does_not_block_other_slot(self):
        # Grave 4: flood de duplicados numa vaga não serializa a
        # retomada de outra (lock por vaga + caminho rápido).
        host, guest, code = self.make_room()
        guest_id, t0 = guest.player_id, guest.resume_token
        host_id, host_token = host.player_id, host.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": t0,
                    "resume_id": "ep-flood", "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        host.resume_token = None
        self.drop_connection(host)
        time.sleep(0.3)
        duplicate = (json.dumps({
            "type": "resume", "code": code, "player_id": guest_id,
            "resume_token": t0, "resume_id": "ep-flood",
            "version": 1}) + "\n").encode("utf-8")
        stop_flood = threading.Event()
        def flood():
            try:
                sock = socket.socket(socket.AF_INET,
                                     socket.SOCK_STREAM)
                sock.settimeout(0.5)
                sock.connect((HOST, self.server.port))
                while not stop_flood.is_set():
                    sock.sendall(duplicate)
                    try:
                        if not sock.recv(65536):
                            break
                    except socket.timeout:
                        pass
                sock.close()
            except OSError:
                pass
        threads = [threading.Thread(target=flood, daemon=True)
                   for _ in range(16)]
        for thread in threads:
            thread.start()
        self.addCleanup(stop_flood.set)
        time.sleep(0.3)  # flood rolando
        started = time.monotonic()
        host_back = self.connect()
        host_back._send({"type": "resume", "code": code,
                         "player_id": host_id,
                         "resume_token": host_token, "version": 1})
        reply = host_back.wait_for(["resumed", "error"], timeout=3.0)
        elapsed = time.monotonic() - started
        stop_flood.set()
        self.assertEqual(reply["type"], "resumed", reply)
        self.assertLess(elapsed, 2.0, elapsed)
        # Sessão alvo do flood continua viva e utilizável.
        self.assertTrue(back.connected)
        back.poll()
        back.send_ping()
        self.assertIsNotNone(back.wait_for(["pong"], timeout=3.0))

    def test_close_leave_unconfirmed_falls_back_to_abandon(self):
        # Grave 6: leave enviado sem confirmação "left" não é
        # assumido como sucesso -- o close() parte p/ o abandono.
        seen = {"leave": False, "abandon": False}
        def handler(conn, index):
            conn.settimeout(5.0)
            buffer = b""
            try:
                while True:
                    message, buffer = self._fake_readline(conn, buffer)
                    kind = message.get("type")
                    if kind == "hello":
                        conn.sendall(b'{"type": "hello_ack",'
                                     b' "version": 1}\n')
                    elif kind == "create_room":
                        conn.sendall(json.dumps({
                            "type": "room_created", "code": "ABCD",
                            "player_id": "p1", "is_host": True,
                            "resume_token": "tok",
                            "reconnect_grace": 6.0, "version": 1,
                            "room": {"code": "ABCD", "players": []},
                        }).encode("utf-8") + b"\n")
                    elif kind == "leave":
                        seen["leave"] = True
                        # Sem "left": confirmação perdida/servidor
                        # que não processou. Não responde nada.
                    elif kind == "abandon_resume":
                        seen["abandon"] = True
                        conn.sendall(b'{"type": "left",'
                                     b' "code": "ABCD"}\n')
                    elif kind == "ping":
                        conn.sendall(json.dumps(
                            {"type": "pong",
                             "t": message.get("t")}).encode("utf-8")
                            + b"\n")
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                conn.close()
        port = self._fake_server(handler)
        client = NetClient()
        self.clients.append(client)
        client.connect(HOST, port, timeout=2.0)
        client.create_room("Ana")
        created = client.wait_for(["room_created", "error"], timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        started = time.monotonic()
        client.close()
        elapsed = time.monotonic() - started
        self.clients.remove(client)
        self.assertTrue(seen["leave"])
        self.assertTrue(seen["abandon"],
                        "sem confirmação, close deve abandonar")
        self.assertLess(elapsed, 1.35, elapsed)

    def test_close_pathological_shutdown_and_abandon(self):
        # Grave 5: shutdown e abandono travados além do prazo não
        # seguram o close() (prazo duro de 1,2 s + folga), e o
        # abandono vai p/ o IP do par, sem DNS.
        host, guest, _code = self.make_room()
        seen = {}
        original = NetClient.__dict__["_send_abandon"]
        def stuck_abandon(host_, port, code_, player_id, token,
                          resume_id, timeout=1.0, secret=None):
            seen["host"] = host_
            time.sleep(5.0)  # ignora o timeout de propósito
            return False
        NetClient._send_abandon = staticmethod(stuck_abandon)
        self.addCleanup(setattr, NetClient, "_send_abandon", original)
        real_sock = guest._socket
        class StuckShutdownSock:
            def shutdown(self, how):
                time.sleep(2.0)
                return real_sock.shutdown(how)
            def close(self):
                return real_sock.close()
        guest._socket = StuckShutdownSock()
        guest._send_lock.acquire()  # leave impossível: vai de abandono
        try:
            started = time.monotonic()
            guest.close()
            elapsed = time.monotonic() - started
        finally:
            guest._send_lock.release()
        self.clients.remove(guest)
        self.assertLess(elapsed, 1.35, elapsed)
        self.assertEqual(seen.get("host"), HOST)

    def test_leave_confirmed_and_abandon_after_leave_idempotent(self):
        # Grave 6: leave confirma com "left"; abandon depois dele
        # também responde left (sem contar falha) e resume com o
        # token antigo não ressuscita a vaga.
        host, guest, code = self.make_room()
        guest_id, token = guest.player_id, guest.resume_token
        guest._send({"type": "leave"})
        reply = guest.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "left", reply)
        guest.resume_token = None
        bye = self.connect()
        bye._send({"type": "abandon_resume", "code": code,
                   "player_id": guest_id, "resume_token": token,
                   "version": 1})
        reply = bye.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "left", reply)
        back = self.connect()
        back._send({"type": "resume", "code": code,
                    "player_id": guest_id, "resume_token": token,
                    "version": 1})
        reply = back.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_expired", reply)
        ok = wait_until(lambda: guest.room is None
                        or [p["name"] for p in host.room["players"]]
                        == ["Ana"], timeout=3.0, tick=host.poll)
        self.assertTrue(ok, host.room)

    # -- rodada 5: downgrade / flood duplicado / config extrema --

    def _slot(self, code, player_id):
        with self.server._lock:
            room = self.server._rooms[code]
        with room.lock:
            return next(p for p in room.players
                        if p.player_id == player_id)

    def _proof_episode(self, secret="segredo-r5"):
        """Vaga retomada com prova: token anterior vale janela+5."""
        host, guest, code = self.make_room()
        guest_id, t0 = guest.player_id, guest.resume_token
        guest.resume_token = None
        self.drop_connection(guest)
        time.sleep(0.3)
        owner = self.connect()
        owner._resume_episode_secret = secret
        message = {"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-r5", "version": 1}
        message.update(owner._resume_proof_fields())
        owner._send(message)
        reply = owner.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "resumed", reply)
        slot = self._slot(code, guest_id)
        self.assertIsNotNone(slot.prev_resume_proof_commit)
        # Com prova: validade longa (janela 36 s + margem 5 s).
        self.assertGreater(slot.prev_resume_until - time.monotonic(),
                           20.0)
        return host, owner, code, guest_id, t0, reply["resume_token"]

    def test_proof_downgrade_without_commit_shortens_to_legacy(self):
        # Bloqueante 1: matched_prev com resume_proof_commit
        # omitido/inválido gravava commit=None mantendo a janela
        # longa -- atacante só com token anterior+resume_id, sem
        # prova, retomava/abandonava minutos depois. Invariante:
        # sem prova guardada, só os 20 s legados.
        for commit in (None, "lixo-invalido"):
            host, owner, code, guest_id, t0, issued = \
                self._proof_episode()
            owner.resume_token = None
            self.drop_connection(owner)
            time.sleep(0.4)
            retry = self.connect()
            retry._resume_episode_secret = "segredo-r5"
            message = {"type": "resume", "code": code,
                       "player_id": guest_id, "resume_token": t0,
                       "resume_id": "ep-r5", "version": 1,
                       "resume_proof_reveal":
                       retry._proof_reveal("segredo-r5", 0)}
            if commit is not None:
                message["resume_proof_commit"] = commit
            retry._send(message)
            reply = retry.wait_for(["resumed", "error"], timeout=3.0)
            self.assertEqual(reply["type"], "resumed", reply)
            self.assertEqual(reply["resume_token"], issued)
            slot = self._slot(code, guest_id)
            self.assertIsNone(slot.prev_resume_proof_commit)
            self.assertLessEqual(
                slot.prev_resume_until - time.monotonic(), 20.1,
                "sem compromisso válido a validade encolhe p/ 20 s")
            # Simula a passagem da janela legada (21 s): com o bug
            # a validade longa ainda estaria vigente e o atacante
            # sem prova retomaria/abandonaria a vaga.
            slot.prev_resume_until -= 21.0
            retry.resume_token = None
            self.drop_connection(retry)
            time.sleep(0.4)
            attacker = self.connect()
            attacker._send({"type": "resume", "code": code,
                            "player_id": guest_id,
                            "resume_token": t0, "resume_id": "ep-r5",
                            "version": 1})
            reply = attacker.wait_for(["resumed", "error"],
                                      timeout=3.0)
            self.assertEqual(reply.get("code"), "resume_expired",
                             reply)
            attacker._send({"type": "abandon_resume", "code": code,
                            "player_id": guest_id,
                            "resume_token": t0, "resume_id": "ep-r5",
                            "version": 1})
            reply = attacker.wait_for(["left", "error"], timeout=3.0)
            self.assertNotEqual(reply["type"], "left", reply)
            host.poll()
            self.assertEqual(
                sorted(p["name"] for p in host.room["players"]),
                ["Ana", "Bruno"])

    def test_duplicate_flood_without_proof_legit_gets_retry_after(self):
        # Bloqueante 2: caminho rápido respondia resume_in_progress
        # antes da prova, com throttle por vaga compartilhado e
        # descarte silencioso -- flood a cada 0,09 s roubava todas
        # as respostas do legítimo (orçamento não estendia,
        # disconnected prematuro) e vazava o prazo. Agora: prova
        # antes, throttle por conexão, sem prazo p/ quem não prova.
        host, owner, code, guest_id, t0, _issued = \
            self._proof_episode()
        duplicate = (json.dumps({
            "type": "resume", "code": code, "player_id": guest_id,
            "resume_token": t0, "resume_id": "ep-r5",
            "version": 1}) + "\n").encode("utf-8")
        stop_flood = threading.Event()
        attacker_replies = []
        def flood():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.05)
            buffer = b""
            try:
                sock.connect((HOST, self.server.port))
                while not stop_flood.is_set():
                    sock.sendall(duplicate)
                    try:
                        chunk = sock.recv(65536)
                        if not chunk:
                            break
                        buffer += chunk
                        while b"\n" in buffer:
                            line, buffer = buffer.split(b"\n", 1)
                            if line.strip():
                                attacker_replies.append(
                                    json.loads(line.decode("utf-8")))
                    except socket.timeout:
                        pass
                    time.sleep(0.09)
            except OSError:
                pass
            finally:
                sock.close()
        thread = threading.Thread(target=flood, daemon=True)
        thread.start()
        self.addCleanup(stop_flood.set)
        time.sleep(0.35)  # flood rolando
        started = time.monotonic()
        legit = self.connect()
        legit._resume_episode_secret = "segredo-r5"
        legit._send({"type": "resume", "code": code,
                     "player_id": guest_id, "resume_token": t0,
                     "resume_id": "ep-r5", "version": 1})
        reply = legit.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_challenge",
                         reply)
        self.assertEqual(reply.get("proof_index"), 0)
        self.assertNotIn("resume_deadline_in", reply)
        message = {"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-r5", "version": 1}
        message.update(legit._resume_proof_fields(0))
        legit._send(message)
        reply = legit.wait_for(["resumed", "error"], timeout=3.0)
        elapsed = time.monotonic() - started
        stop_flood.set()
        thread.join(timeout=2.0)
        # Legítimo provado recebe retry_after+prazo mesmo sob flood
        # (e estende o orçamento por eles, ver _extend_*).
        self.assertEqual(reply.get("code"), "resume_in_progress",
                         reply)
        self.assertGreaterEqual(reply["retry_after"], 0.5)
        self.assertGreater(reply["resume_deadline_in"], 20.0)
        self.assertLess(elapsed, 1.5, elapsed)
        # Atacante sem prova: só challenge, sem prazo nem in_progress.
        self.assertGreaterEqual(len(attacker_replies), 3,
                                attacker_replies)
        for reply in attacker_replies:
            self.assertEqual(reply.get("code"), "resume_challenge",
                             reply)
            self.assertNotIn("resume_deadline_in", reply)
        # Revelação do duplicado foi consumida: replay dela não
        # abandona a sessão viva; o próximo índice é o 1.
        attacker = self.connect()
        attacker._send({"type": "abandon_resume", "code": code,
                        "player_id": guest_id, "resume_token": t0,
                        "resume_id": "ep-r5", "version": 1,
                        "resume_proof_reveal":
                        legit._proof_reveal("segredo-r5", 0)})
        reply = attacker.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_challenge",
                         reply)
        self.assertEqual(reply.get("proof_index"), 1)
        self.assertTrue(owner.connected)
        # Cadeia continua: duplicado seguinte prova o índice 1.
        legit2 = self.connect()
        legit2._resume_episode_secret = "segredo-r5"
        message = {"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-r5", "version": 1}
        message.update(legit2._resume_proof_fields(1))
        legit2._send(message)
        reply = legit2.wait_for(["resumed", "error"], timeout=3.0)
        self.assertEqual(reply.get("code"), "resume_in_progress",
                         reply)

    def test_extreme_config_never_kills_accept(self):
        # Bloqueante 3: send_timeout=1e12 (OverflowError no
        # settimeout de cada cliente) e max_connections=10**18
        # (OverflowError no listen) matavam o accept em silêncio.
        # Envelope em TODOS os numéricos: limitado na construção.
        self.server.stop()
        self.server = KartServer(
            host=HOST, port=0, dnf_timeout=1e12, input_timeout=1e12,
            idle_timeout=0.1, send_timeout=1e12,
            max_connections=10 ** 18, max_rooms=10 ** 18,
            max_messages_per_second=10 ** 18,
            join_failure_limit=10 ** 18,
            join_ip_failure_limit=10 ** 18,
            join_failure_window=1e12, reconnect_grace=1e12)
        server = self.server
        self.assertEqual(server.send_timeout, 30.0)
        self.assertEqual(server.max_connections, 1024)
        self.assertEqual(server.max_rooms, 1024)
        self.assertEqual(server.max_messages_per_second, 10000)
        self.assertEqual(server.join_failure_limit, 1000)
        self.assertEqual(server.join_ip_failure_limit, 1000)
        self.assertEqual(server.join_failure_window, 3600.0)
        self.assertEqual(server.dnf_timeout, 600.0)
        self.assertEqual(server.input_timeout, 60.0)
        self.assertEqual(server.reconnect_grace, 80.0)
        # Piso do idle acima do ping de manutenção (~4 s): 0,1 s
        # derrubava cliente saudável em ciclo.
        self.assertEqual(server.idle_timeout,
                         server_module.MIN_IDLE_TIMEOUT)
        self.assertGreater(server.idle_timeout, 4.0)
        server.start()
        host, guest, _code = self.make_room()
        # Cliente saudável no lobby não cai pelo idle extremo.
        time.sleep(1.2)
        self.assertTrue(host.connected)
        host.poll()
        host.send_ping()
        self.assertIsNotNone(host.wait_for(["pong"], timeout=3.0))
        # Accept continua vivo p/ conexões e salas novas.
        other = self.connect()
        other.create_room("Carla", laps=1)
        created = other.wait_for(["room_created", "error"],
                                 timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        # Lixo/inf/NaN: padrão ou desligado limpo, nunca exceção
        # nem valor absurdo guardado.
        weird = KartServer(host=HOST, port=0,
                           max_connections=float("inf"),
                           max_rooms="lixo", send_timeout=float("nan"),
                           idle_timeout=0, dnf_timeout=float("inf"),
                           join_failure_limit=None)
        self.assertEqual(weird.max_connections, 64)
        self.assertEqual(weird.max_rooms, 32)
        self.assertEqual(weird.send_timeout, 2.0)
        self.assertIsNone(weird.idle_timeout)
        self.assertIsNone(weird.dnf_timeout)
        self.assertEqual(weird.join_failure_limit, 5)
        # Porta fora do intervalo: rejeitada limpo na construção.
        for bad_port in (10 ** 18, -1, 65536, "lixo", None):
            with self.assertRaises(ValueError):
                KartServer(host=HOST, port=bad_port)

    def test_rate_limited_tombstone_and_abandon_broadcast(self):
        # Menores: rate_limited com resume_deadline_in; tombstone
        # O(1) com heap (sem varrer 4096 sob lock global); broadcast
        # do abandon fora do lock da vaga.
        host, guest, code = self.make_room()
        impostor = self.connect()
        reply = None
        for _attempt in range(6):
            impostor._send({"type": "resume", "code": code,
                            "player_id": guest.player_id,
                            "resume_token": "errado", "version": 1})
            reply = impostor.wait_for(["resumed", "error"],
                                      timeout=3.0)
        self.assertEqual(reply.get("code"), "rate_limited", reply)
        self.assertIn("retry_after", reply)
        self.assertGreaterEqual(reply["resume_deadline_in"],
                                reply["retry_after"] + 4.9)
        # Tombstones: teto respeitado, consulta só da chave.
        unit = KartServer(host=HOST, port=0)
        for index in range(5000):
            unit._add_tombstone(f"C{index:04d}", "p", {str(index)})
        self.assertLessEqual(len(unit._abandoned), 4096)
        self.assertTrue(unit._is_abandoned("C4999", "p", "4999"))
        self.assertFalse(unit._is_abandoned("C0000", "p", "0"))
        unit._add_tombstone("ZZZZ", "p", {"hash"})
        hashes, _until = unit._abandoned[("ZZZZ", "p")]
        unit._abandoned[("ZZZZ", "p")] = (hashes,
                                          time.monotonic() - 1.0)
        self.assertFalse(unit._is_abandoned("ZZZZ", "p", "hash"))
        self.assertNotIn(("ZZZZ", "p"), unit._abandoned)
        # Broadcast do abandon fora do lock da vaga: durante o
        # room_update, o lock da vaga está livre p/ outra thread.
        acquired = threading.Event()
        armed = {"on": False}
        original = self.server._broadcast_room
        def broadcast_spy(room):
            if armed["on"]:
                def grab():
                    with self.server._slot_lock(code,
                                                guest.player_id):
                        acquired.set()
                thread = threading.Thread(target=grab, daemon=True)
                thread.start()
                thread.join(timeout=1.0)
            return original(room)
        self.server._broadcast_room = broadcast_spy
        self.addCleanup(delattr, self.server, "_broadcast_room")
        armed["on"] = True
        bye = self.connect()
        bye._send({"type": "abandon_resume", "code": code,
                   "player_id": guest.player_id,
                   "resume_token": guest.resume_token, "version": 1})
        reply = bye.wait_for(["left", "error"], timeout=3.0)
        self.assertEqual(reply["type"], "left", reply)
        self.assertTrue(acquired.is_set(),
                        "broadcast do abandon dentro do lock da vaga")

    def test_reconnect_episode_hard_cap(self):
        # Menor: teto de 120 s do episódio era furado pela
        # tentativa final (~15 s além). Teto duro: connect, espera
        # do resumed e challenges param nele (aqui acelerado).
        old = (net_client_module._MAX_RECONNECT_BUDGET_SECONDS,
               net_client_module._STALL_TIMEOUT_SECONDS,
               net_client_module._SILENCE_PROBE_SECONDS,
               net_client_module._PROBE_INTERVAL_SECONDS)
        net_client_module._MAX_RECONNECT_BUDGET_SECONDS = 2.5
        net_client_module._STALL_TIMEOUT_SECONDS = 1.0
        net_client_module._SILENCE_PROBE_SECONDS = 0.3
        net_client_module._PROBE_INTERVAL_SECONDS = 0.3
        def restore():
            (net_client_module._MAX_RECONNECT_BUDGET_SECONDS,
             net_client_module._STALL_TIMEOUT_SECONDS,
             net_client_module._SILENCE_PROBE_SECONDS,
             net_client_module._PROBE_INTERVAL_SECONDS) = old
        self.addCleanup(restore)
        def handler(conn, index):
            conn.settimeout(15.0)
            buffer = b""
            try:
                while True:
                    message, buffer = self._fake_readline(conn, buffer)
                    kind = message.get("type")
                    if kind == "hello":
                        conn.sendall(b'{"type": "hello_ack",'
                                     b' "version": 1}\n')
                    elif kind == "create_room":
                        conn.sendall(json.dumps({
                            "type": "room_created", "code": "ABCD",
                            "player_id": "p1", "is_host": True,
                            "resume_token": "tok",
                            "reconnect_grace": 100.0,
                            "reconnect_window": 100.0, "version": 1,
                            "room": {"code": "ABCD", "players": []},
                        }).encode("utf-8") + b"\n")
                    elif kind == "resume":
                        time.sleep(10.0)  # resumed nunca chega
                    # ping: silêncio (watchdog dispara a retomada)
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                conn.close()
        port = self._fake_server(handler)
        client = NetClient()
        self.clients.append(client)
        client.connect(HOST, port, timeout=2.0)
        client.create_room("Ana")
        created = client.wait_for(["room_created", "error"],
                                  timeout=3.0)
        self.assertEqual(created["type"], "room_created", created)
        stamps = {}
        messages = []
        def collect():
            for message in client.poll():
                messages.append(message)
                stamps.setdefault(message.get("type"),
                                  time.monotonic())
            return "disconnected" in stamps
        ok = wait_until(collect, timeout=12.0)
        self.assertTrue(ok, messages)
        self.assertIn("reconnecting", stamps)
        # Do início do episódio (reconnecting) ao disconnected:
        # teto de 2,5 s + folga pequena, não os ~9 s de antes.
        self.assertLess(stamps["disconnected"] - stamps["reconnecting"],
                        3.6, stamps)

    # -- rodada 6: accept transitório / re-commit / menores --

    def test_accept_survives_transient_oserror(self):
        # B1: except OSError: break incondicional -- ECONNABORTED
        # (connect+RST antes do accept), EMFILE ou ECONNRESET
        # matavam a thread de accept em silêncio e o servidor
        # ficava permanentemente surdo. Socket flaky levanta cada
        # erro uma vez; depois cliente real conecta e o hello
        # responde. Com o bug, o hello nunca era respondido.
        real_sock = self.server._listen_sock
        errors = [errno.ECONNABORTED, errno.EMFILE,
                  errno.ECONNRESET]

        class FlakyListen:
            def __init__(self):
                self.pending = list(errors)

            def accept(self):
                if self.pending:
                    raise OSError(self.pending.pop(0),
                                  "erro transitório simulado")
                return real_sock.accept()

            def close(self):
                real_sock.close()

        self.server._listen_sock = FlakyListen()
        # Espera o accept atual (timeout de 0,5 s) girar e tropeçar
        # nos três erros, registrando em log em vez de morrer.
        with self.assertLogs("kart_acessivel.server",
                             level="WARNING") as logs:
            time.sleep(1.2)
            client = self.connect()
            client.send_ping()
            self.assertIsNotNone(
                client.wait_for(["pong"], timeout=3.0),
                "accept morreu num OSError transitório")
        self.assertTrue(
            any("transitório" in line for line in logs.output),
            logs.output)
        self.assertTrue(self.server._accept_thread.is_alive())
        # E continua aceitando salas novas depois do tropeço.
        host, _guest, _code = self.make_room()

    def test_recommit_of_consumed_reveal_is_spent(self):
        # B2: _consume_proof_locked aceitava resume_proof_commit
        # == sha256 da revelação recém-consumida -- o uso único
        # não era imposto e o replay da revelação "consumida" em
        # abandon_resume derrubava a sessão viva do dono. Commit
        # igual ao anterior/ao da reveal consumida = inválido:
        # encolhe p/ 20 s e esgota a cadeia (replay de
        # abandon/takeover barrado, nem pelo legado sem prova).
        for path in ("duplicate", "takeover"):
            host, owner, code, guest_id, t0, issued = \
                self._proof_episode()
            reveal0 = owner._proof_reveal("segredo-r5", 0)
            recommitted = hashlib.sha256(
                reveal0.encode("utf-8")).hexdigest()
            if path == "takeover":
                owner.resume_token = None
                self.drop_connection(owner)
                time.sleep(0.4)
            retry = self.connect()
            retry._send({"type": "resume", "code": code,
                         "player_id": guest_id,
                         "resume_token": t0, "resume_id": "ep-r5",
                         "version": 1,
                         "resume_proof_reveal": reveal0,
                         "resume_proof_commit": recommitted})
            reply = retry.wait_for(["resumed", "error"],
                                   timeout=3.0)
            if path == "duplicate":
                self.assertEqual(reply.get("code"),
                                 "resume_in_progress", reply)
                live = owner
            else:
                self.assertEqual(reply["type"], "resumed", reply)
                self.assertEqual(reply["resume_token"], issued)
                live = retry
            slot = self._slot(code, guest_id)
            self.assertTrue(slot.prev_resume_proof_spent, path)
            self.assertLessEqual(
                slot.prev_resume_until - time.monotonic(), 20.1,
                "re-commit encolhe p/ 20 s como o downgrade")
            # Replay da revelação consumida: abandon e takeover
            # barrados no challenge, sessão viva intacta.
            for kind in ("abandon_resume", "resume"):
                attacker = self.connect()
                attacker._send({"type": kind, "code": code,
                                "player_id": guest_id,
                                "resume_token": t0,
                                "resume_id": "ep-r5", "version": 1,
                                "resume_proof_reveal": reveal0})
                reply = attacker.wait_for(
                    ["left", "resumed", "error"], timeout=3.0)
                self.assertEqual(reply.get("code"),
                                 "resume_challenge", (path, kind,
                                                      reply))
            # Nem omitir a revelação abre o legado de 20 s.
            attacker = self.connect()
            attacker._send({"type": "abandon_resume", "code": code,
                            "player_id": guest_id,
                            "resume_token": t0,
                            "resume_id": "ep-r5", "version": 1})
            reply = attacker.wait_for(["left", "error"],
                                      timeout=3.0)
            self.assertEqual(reply.get("code"),
                             "resume_challenge", reply)
            self.assertTrue(live.connected)
            live.poll()
            live.send_ping()
            self.assertIsNotNone(live.wait_for(["pong"],
                                               timeout=3.0))
            # room_update é coalescido (0,5 s, main): espera a
            # atualização final em vez de ler o retrato velho.
            ok = wait_until(
                lambda: sorted(
                    p["name"] for p in host.room["players"])
                == ["Ana", "Bruno"],
                timeout=3.0, tick=host.poll)
            self.assertTrue(ok, host.room)
            # Cadeia honesta continua: episódio novo com o token
            # atual e segredo fresco prova, consome e rotaciona.
            live.resume_token = None
            self.drop_connection(live)
            time.sleep(0.4)
            fresh = self.connect()
            fresh._resume_episode_secret = "segredo-fresco"
            message = {"type": "resume", "code": code,
                       "player_id": guest_id,
                       "resume_token": issued,
                       "resume_id": "ep-fresco", "version": 1}
            message.update(fresh._resume_proof_fields())
            fresh._send(message)
            reply = fresh.wait_for(["resumed", "error"],
                                   timeout=3.0)
            self.assertEqual(reply["type"], "resumed", reply)
            dup = self.connect()
            dup._resume_episode_secret = "segredo-fresco"
            message = {"type": "resume", "code": code,
                       "player_id": guest_id,
                       "resume_token": issued,
                       "resume_id": "ep-fresco", "version": 1}
            message.update(dup._resume_proof_fields(0))
            dup._send(message)
            reply = dup.wait_for(["resumed", "error"], timeout=3.0)
            self.assertEqual(reply.get("code"),
                             "resume_in_progress", reply)
            slot = self._slot(code, guest_id)
            self.assertFalse(slot.prev_resume_proof_spent)
            self.assertGreater(
                slot.prev_resume_until - time.monotonic(), 20.0)
            # Limpa a sala p/ a próxima volta do laço.
            for client in self.clients:
                client.close()
            self.clients.clear()
            time.sleep(0.3)

    def test_resume_challenge_throttled_and_coalesced(self):
        # Menor: resume_challenge sem throttle -- 60 respostas
        # instantâneas na mesma conexão. Repetidos coalescem
        # (1ª na hora + 1 final atrasada), sem vazar prazo e sem
        # barrar o legítimo, que prova na mesma conexão em seguida.
        _host, owner, code, guest_id, t0, _issued = \
            self._proof_episode()
        line = (json.dumps({
            "type": "resume", "code": code,
            "player_id": guest_id, "resume_token": t0,
            "resume_id": "ep-r5", "version": 1}) + "\n"
        ).encode("utf-8")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        sock.settimeout(0.2)
        sock.connect((HOST, self.server.port))
        sock.sendall(line * 60)
        replies = []
        buffer = b""
        deadline = time.monotonic() + 0.8
        while time.monotonic() < deadline:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                break
            buffer += chunk
            while b"\n" in buffer:
                raw, buffer = buffer.split(b"\n", 1)
                if raw.strip():
                    replies.append(json.loads(raw.decode("utf-8")))
        self.assertGreaterEqual(len(replies), 1, replies)
        self.assertLessEqual(
            len(replies), 3,
            f"challenge sem throttle: {len(replies)} respostas")
        for reply in replies:
            self.assertEqual(reply.get("code"),
                             "resume_challenge", reply)
            self.assertNotIn("resume_deadline_in", reply)
        # Legítimo prova na MESMA conexão, sem esperar janela
        # longa: recebe resume_in_progress com retry_after.
        legit = self.connect()
        legit._resume_episode_secret = "segredo-r5"
        message = {"type": "resume", "code": code,
                   "player_id": guest_id, "resume_token": t0,
                   "resume_id": "ep-r5", "version": 1}
        message.update(legit._resume_proof_fields(0))
        started = time.monotonic()
        sock.sendall((json.dumps(message) + "\n").encode("utf-8"))
        sock.settimeout(3.0)
        reply = None
        while reply is None:
            while b"\n" not in buffer:
                chunk = sock.recv(65536)
                self.assertTrue(chunk, "conexão caiu no throttle")
                buffer += chunk
            raw, buffer = buffer.split(b"\n", 1)
            if raw.strip():
                candidate = json.loads(raw.decode("utf-8"))
                if candidate.get("code") == "resume_in_progress":
                    reply = candidate
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertGreaterEqual(reply["retry_after"], 0.5)
        self.assertTrue(owner.connected)

    def test_config_hygiene_idle_counts_and_port(self):
        # Menores: idle negativo/bool/NaN desligava o idle fora
        # de sala (vira padrão; só None/0 desligam de propósito);
        # max_*=0/negativo virava 1 (vira padrão); porta
        # Fraction/Decimal truncava em silêncio (exato ou limpo).
        for bad_idle in (-5.0, -1, True, False, float("nan"),
                         float("inf"), "lixo"):
            unit = KartServer(host=HOST, port=0,
                              idle_timeout=bad_idle)
            self.assertEqual(
                unit.idle_timeout,
                server_module.DEFAULT_IDLE_TIMEOUT, bad_idle)
        for off_idle in (None, 0, 0.0):
            unit = KartServer(host=HOST, port=0,
                              idle_timeout=off_idle)
            self.assertIsNone(unit.idle_timeout, off_idle)
        unit = KartServer(host=HOST, port=0, idle_timeout=0.1)
        self.assertEqual(unit.idle_timeout,
                         server_module.MIN_IDLE_TIMEOUT)
        for bad_count in (0, -3, 0.0, -1.5):
            unit = KartServer(
                host=HOST, port=0, max_connections=bad_count,
                max_rooms=bad_count,
                max_messages_per_second=bad_count,
                join_failure_limit=bad_count,
                join_ip_failure_limit=bad_count)
            self.assertEqual(unit.max_connections, 64, bad_count)
            self.assertEqual(unit.max_rooms, 32, bad_count)
            self.assertEqual(unit.max_messages_per_second, 120,
                             bad_count)
            self.assertEqual(unit.join_failure_limit, 5, bad_count)
            self.assertEqual(unit.join_ip_failure_limit, 20,
                             bad_count)
        # Porta exata converte; fracionária rejeita limpo.
        self.assertEqual(
            KartServer(host=HOST,
                       port=fractions.Fraction(8765, 1)).port, 8765)
        self.assertEqual(
            KartServer(host=HOST,
                       port=decimal.Decimal("8765.0")).port, 8765)
        for bad_port in (fractions.Fraction(17531, 2),
                         decimal.Decimal("8765.5"),
                         decimal.Decimal("NaN"),
                         decimal.Decimal("Infinity"),
                         8765.5, float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=repr(bad_port)):
                KartServer(host=HOST, port=bad_port)
        # Mesclagem com o multiplayer (main): tetos por IP e
        # prazos novos seguem a mesma higiene/envelope.
        for bad_count in (0, -2, "lixo", float("nan")):
            unit = KartServer(
                host=HOST, port=0,
                max_connections_per_ip=bad_count,
                max_rooms_per_ip=bad_count)
            self.assertEqual(unit.max_connections_per_ip, 24,
                             bad_count)
            self.assertEqual(unit.max_rooms_per_ip, 4, bad_count)
        unit = KartServer(host=HOST, port=0,
                          max_connections_per_ip=None,
                          max_rooms_per_ip=None,
                          room_idle_timeout=1e12,
                          race_timeout=1e12)
        self.assertIsNone(unit.max_connections_per_ip)
        self.assertIsNone(unit.max_rooms_per_ip)
        self.assertEqual(unit.room_idle_timeout, 86400.0)
        self.assertEqual(unit.race_timeout, 86400.0)

if __name__ == "__main__":
    unittest.main()
