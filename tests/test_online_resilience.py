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

import socket
import time
import unittest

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


if __name__ == "__main__":
    unittest.main()
