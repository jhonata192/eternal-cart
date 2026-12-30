"""Integração do servidor multiplayer novo (só servidor, sem cliente).

Fluxo que o cliente futuro vai usar no servidor fixo: ``list_rooms``
lista as partidas públicas; sala em espera entra como jogador no
lobby aguardando o admin iniciar; corrida em andamento entra como
espectador, alternando o piloto assistido com ``spectate``; quem cria
a sala é o admin e só ele inicia. Testado com socket cru (JSON por
linha), sem depender de nenhuma mudança no cliente do jogo.
"""

import json
import os
import socket
import sys
import threading
import time
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.server import (  # noqa: E402
    KartServer,
    LIST_ROOMS_LIMIT_PER_IP,
    MAX_SPECTATORS,
    PUBLIC_SERVER_PLACEHOLDER,
)

HOST = "127.0.0.1"


class RawClient:
    """Cliente mínimo do protocolo: JSON por linha, com fila de leitura."""

    def __init__(self, port, source=None):
        # source: IP de origem (127.0.0.2 etc.) p/ testar teto por IP
        # com endereços distintos no loopback.
        self.sock = socket.create_connection(
            (HOST, port), timeout=5.0,
            source_address=(source, 0) if source else None)
        self.sock.settimeout(0.2)
        self.buffer = b""
        self.inbox = []

    def send(self, message):
        self.sock.sendall(
            (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))

    def _pump(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                raise ConnectionError("servidor fechou a conexão")
            self.buffer += chunk
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                if line.strip():
                    self.inbox.append(json.loads(line.decode("utf-8")))
            return

    def wait_for(self, types, timeout=5.0):
        if isinstance(types, str):
            types = [types]
        deadline = time.monotonic() + timeout
        while True:
            for index, message in enumerate(self.inbox):
                if message.get("type") in types:
                    return self.inbox.pop(index)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(
                    f"sem {types} em {timeout}s; fila: {self.inbox[-5:]}")
            self._pump(min(remaining, 0.5))

    def wait_until(self, predicate, timeout=8.0, tick=None):
        deadline = time.monotonic() + timeout
        while True:
            if predicate(self.inbox):
                return True
            if time.monotonic() >= deadline:
                return False
            if tick is not None:
                tick()
            try:
                self._pump(0.2)
            except ConnectionError:
                return False

    def drain(self):
        try:
            self._pump(0.3)
        except ConnectionError:
            pass
        self.inbox.clear()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class ServerMultiplayerTest(unittest.TestCase):
    def setUp(self):
        self.server = KartServer(host=HOST, port=0, max_connections=80)
        self.server.start()
        self.clients = []

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.server.stop()

    def test_stop_com_tick_nao_iniciado(self):
        # Regressão CI Windows/Python 3.11: tick_thread é
        # atribuída antes dos broadcasts de largada e só recebe
        # start() depois; stop() nessa janela dava join() em
        # thread não iniciada (RuntimeError no tearDown).
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        room = self.server._rooms[code]
        room.tick_thread = threading.Thread(target=lambda: None)
        self.server.stop()  # não pode levantar RuntimeError

    def connect(self, source=None):
        client = RawClient(self.server.port, source=source)
        self.clients.append(client)
        client.send({"type": "hello", "version": 1})
        ack = client.wait_for("hello_ack")
        self.assertIn("list_rooms", ack["capabilities"])
        self.assertIn("spectator", ack["capabilities"])
        self.assertEqual(ack["public_server_placeholder"],
                         PUBLIC_SERVER_PLACEHOLDER)
        self.assertTrue(PUBLIC_SERVER_PLACEHOLDER.endswith(".invalid:8765"))
        return client

    def create(self, client, name="Ana", **extra):
        client.send({"type": "create_room", "name": name,
                     "track_index": 0, "laps": 1, "version": 1, **extra})
        created = client.wait_for(["room_created", "error"])
        self.assertEqual(created["type"], "room_created", created)
        return created

    def join(self, client, code, name, **extra):
        client.send({"type": "join_room", "code": code, "name": name,
                     "version": 1, **extra})
        return client.wait_for(["joined", "error"])

    def list_rooms(self, client):
        client.send({"type": "list_rooms", "version": 1})
        reply = client.wait_for(["room_list", "error"])
        self.assertEqual(reply["type"], "room_list", reply)
        return reply["rooms"]

    def fill_lobby(self):
        """Sala com 8 jogadores; devolve (admin, convidados, code)."""
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        guests = []
        for index in range(7):
            guest = self.connect()
            joined = self.join(guest, code, f"Piloto{index}")
            self.assertEqual(joined["role"], "player", joined)
            guests.append(guest)
        return ana, guests, code

    def wait_room(self, code, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            room = self.server._rooms.get(code)
            if room is not None:
                with room.lock:
                    if predicate(room):
                        return True
            time.sleep(0.05)
        return False

    # -- listagem + lobby + admin ------------------------------------------

    def test_list_lobby_admin_and_private_room(self):
        ana = self.connect()
        self.assertEqual(self.list_rooms(ana), [])

        created = self.create(ana, "Ana", room_name="Corrida da Ana")
        self.assertTrue(created["is_admin"])
        self.assertEqual(created["role"], "player")
        code = created["code"]

        # Sala privada não aparece na lista pública.
        duda = self.connect()
        self.create(duda, "Duda", private=True)

        bruno = self.connect()
        rooms = self.list_rooms(bruno)
        self.assertEqual(len(rooms), 1, rooms)
        room = rooms[0]
        self.assertEqual(room["code"], code)
        self.assertEqual(room["name"], "Corrida da Ana")
        self.assertEqual(room["state"], "lobby")
        self.assertEqual(room["joinable_as"], "player")
        self.assertEqual(room["admin_name"], "Ana")
        self.assertEqual(room["player_count"], 1)
        self.assertIn("aguardando o admin iniciar", room["label"])
        self.assertIn("Vale do Eco", room["label"])

        # Não iniciada: entra como jogador no lobby.
        joined = self.join(bruno, code, "Bruno")
        self.assertEqual(joined["type"], "joined", joined)
        self.assertEqual(joined["role"], "player")
        self.assertFalse(joined["is_admin"])
        self.assertEqual([p["name"] for p in joined["room"]["players"]],
                         ["Ana", "Bruno"])

        # Só o admin inicia.
        bruno.send({"type": "start"})
        error = bruno.wait_for("error")
        self.assertEqual(error["code"], "not_admin", error)

        ana.send({"type": "start"})
        started = bruno.wait_for("race_started")
        self.assertEqual(
            {p["name"] for p in started["snapshot"]["players"]},
            {"Ana", "Bruno"})

        # Em andamento, a lista diz que entra como espectador.
        carla = self.connect()
        rooms = self.list_rooms(carla)
        racing = [r for r in rooms if r["code"] == code][0]
        self.assertEqual(racing["state"], "racing")
        self.assertEqual(racing["joinable_as"], "spectator")
        self.assertIn("espectador", racing["label"])

    def test_full_lobby_queues_and_promotes_without_queue_jump(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        guests = []
        for index in range(7):
            guest = self.connect()
            joined = self.join(guest, code, f"Piloto{index}")
            self.assertEqual(joined["type"], "joined", joined)
            guests.append(guest)
        # Jogadores lotados: entra assistindo NA FILA (posição 1),
        # não é recusado nem fura quem já espera.
        ninth = self.connect()
        reply = self.join(ninth, code, "Nono")
        self.assertEqual(reply["type"], "joined", reply)
        self.assertEqual(reply["role"], "spectator", reply)
        self.assertTrue(reply["wants_player"], reply)
        self.assertEqual(reply["queue_position"], 1, reply)
        ninth.wait_for("spectating")
        rooms = self.list_rooms(ninth)
        self.assertEqual(rooms[0]["joinable_as"], "spectator")
        self.assertEqual(rooms[0]["queue_count"], 1)
        self.assertIn("fila", rooms[0]["label"])
        # Pedir jogador explicitamente com lotação: room_full
        # legítimo (não conta como força bruta, ver teste próprio).
        tenth = self.connect()
        reply = self.join(tenth, code, "Decimo", role="player")
        self.assertEqual(reply["code"], "room_full", reply)
        # Abriu vaga: quem estava na fila promove NA HORA; o
        # recém-chegado entra atrás, na fila, sem furar.
        guests[0].send({"type": "leave"})
        changed = ninth.wait_for("role_changed")
        self.assertEqual(changed["role"], "player", changed)
        reply = self.join(tenth, code, "Decimo")
        self.assertEqual(reply["role"], "spectator", reply)
        self.assertEqual(reply["queue_position"], 1, reply)
        rooms = self.list_rooms(tenth)
        self.assertIn("Nono", [p["name"] for p in rooms[0]["players"]])
        self.assertNotIn("Decimo",
                         [p["name"] for p in rooms[0]["players"]])

    def test_invalid_role_and_unknown_room(self):
        client = self.connect()
        reply = self.join(client, "ZZZZ", "Ana", role="juiz")
        self.assertEqual(reply["code"], "invalid_role", reply)
        reply = self.join(client, "ZZZZ", "Ana")
        self.assertEqual(reply["code"], "room_not_found", reply)

    # -- espectador ----------------------------------------------------------

    def _race_with_two(self):
        ana = self.connect()
        bruno = self.connect()
        created = self.create(ana, "Ana")
        code = created["code"]
        joined = self.join(bruno, code, "Bruno")
        ana.send({"type": "start"})
        ana.wait_for("race_started")
        bruno.wait_for("race_started")
        return ana, bruno, code, created, joined

    def test_spectator_switch_resume_promotion_and_rematch(self):
        ana, bruno, code, created, joined = self._race_with_two()
        ana_id, bruno_id = created["player_id"], joined["player_id"]

        # Entra no meio: espectadora, com snapshot e piloto assistido.
        carla = self.connect()
        reply = self.join(carla, code, "Carla")
        self.assertEqual(reply["type"], "joined", reply)
        self.assertEqual(reply["role"], "spectator")
        self.assertTrue(reply["is_spectator"])
        self.assertIsNotNone(reply["snapshot"], reply)
        self.assertIn(reply["spectating_id"], (ana_id, bruno_id))
        spectating = carla.wait_for("spectating")
        self.assertIn("Assistindo", spectating["message"])
        self.assertEqual(spectating["target_count"], 2)
        resume_token = reply["resume_token"]
        carla_id = reply["player_id"]
        first_target = reply["spectating_id"]

        # Alterna próximo/anterior e por id; inválidos têm código.
        carla.send({"type": "spectate", "direction": "next"})
        switched = carla.wait_for("spectating")
        self.assertNotEqual(switched["spectating_id"], first_target)
        carla.send({"type": "spectate", "direction": "previous"})
        back = carla.wait_for("spectating")
        self.assertEqual(back["spectating_id"], first_target)
        carla.send({"type": "spectate", "target_id": bruno_id})
        chosen = carla.wait_for("spectating")
        self.assertEqual(chosen["target"]["name"], "Bruno")
        carla.send({"type": "spectate", "target_id": "ninguem"})
        self.assertEqual(carla.wait_for("error")["code"],
                         "target_not_found")
        carla.send({"type": "spectate", "direction": "lado"})
        self.assertEqual(carla.wait_for("error")["code"],
                         "invalid_direction")

        # Espectador não marca pronto, não inicia e input é ignorado:
        # nenhum kart dela aparece no snapshot.
        carla.send({"type": "ready", "ready": True})
        self.assertEqual(carla.wait_for("error")["code"],
                         "spectator_cannot_ready")
        carla.send({"type": "start"})
        self.assertEqual(carla.wait_for("error")["code"],
                         "spectator_cannot_start")
        carla.send({"type": "input", "steer": 0, "accelerate": True,
                    "brake": False, "use_item": False})
        ok = carla.wait_until(
            lambda msgs: any(m.get("type") == "state" for m in msgs),
            timeout=3.0)
        self.assertTrue(ok, carla.inbox[-3:])
        state = [m for m in carla.inbox if m.get("type") == "state"][-1]
        self.assertEqual(state["role"], "spectator")
        self.assertEqual(state["spectating_id"], bruno_id)
        self.assertEqual(
            {p["name"] for p in state["snapshot"]["players"]},
            {"Ana", "Bruno"})

        # Queda e retomada da espectadora: mesmo papel e mesmo alvo.
        carla.close()
        self.clients.remove(carla)
        time.sleep(0.3)
        carla2 = self.connect()
        carla2.send({"type": "resume", "code": code,
                     "player_id": carla_id, "resume_token": resume_token,
                     "version": 1})
        resumed = carla2.wait_for(["resumed", "error"])
        self.assertEqual(resumed["type"], "resumed", resumed)
        self.assertEqual(resumed["role"], "spectator")
        self.assertEqual(resumed["spectating_id"], bruno_id)
        carla = carla2

        # Termina a corrida (teleporta p/ perto da chegada, como nos
        # outros testes de integração) e a espectadora vira jogadora.
        def send_inputs():
            for client in (ana, bruno):
                client.send({"type": "input", "steer": 0,
                             "accelerate": True, "brake": False,
                             "use_item": False})

        ok = ana.wait_until(
            lambda msgs: any(
                m.get("type") == "state"
                and m["snapshot"]["state"] == "racing" for m in msgs),
            timeout=8.0, tick=send_inputs)
        self.assertTrue(ok, ana.inbox[-3:])
        room = self.server._rooms[code]
        with room.lock:
            race = room.race
            for kart in race.players.values():
                kart.distance = race.total_distance - 2.0
                kart.lateral = 0.0
                kart.speed = 40.0
        finished = carla.wait_for("race_finished", timeout=8.0)
        self.assertEqual({r["name"] for r in finished["results"]},
                         {"Ana", "Bruno"})
        changed = carla.wait_for("role_changed")
        self.assertEqual(changed["role"], "player")
        self.assertIn("lobby", changed["message"])

        # Revanche do admin já inclui quem estava assistindo.
        ana.drain()
        carla.drain()
        ana.send({"type": "start"})
        started = carla.wait_for("race_started")
        self.assertEqual(
            {p["name"] for p in started["snapshot"]["players"]},
            {"Ana", "Bruno", "Carla"})

    def test_spectator_retarget_and_room_closed(self):
        ana, bruno, code, created, joined = self._race_with_two()
        carla = self.connect()
        reply = self.join(carla, code, "Carla")
        self.assertEqual(reply["role"], "spectator")
        carla.wait_for("spectating")
        # Assiste o Bruno; ele sai e o foco vai para a Ana sozinho.
        carla.send({"type": "spectate", "target_id": joined["player_id"]})
        carla.wait_for("spectating")
        carla.drain()
        bruno.send({"type": "leave"})
        retargeted = carla.wait_for("spectating")
        self.assertEqual(retargeted["reason"], "target_left")
        self.assertEqual(retargeted["target"]["name"], "Ana")

        # Última jogadora sai: sala fecha e a espectadora é avisada.
        carla.drain()
        ana.send({"type": "leave"})
        closed = carla.wait_for("room_closed")
        self.assertEqual(closed["reason"], "players_left")
        self.assertEqual(self.list_rooms(carla), [])

    def test_explicit_spectator_in_lobby_watches_start(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        watcher = self.connect()
        joined = self.join(watcher, code, "Olho", role="spectator")
        self.assertEqual(joined["role"], "spectator", joined)
        self.assertIsNone(joined["snapshot"])
        watcher.wait_for("spectating")
        ana.send({"type": "start"})  # admin inicia; espectador assiste
        started = watcher.wait_for("race_started")
        self.assertEqual(started["role"], "spectator")
        self.assertEqual(
            [p["name"] for p in started["snapshot"]["players"]], ["Ana"])

    def test_spectator_cap(self):
        ana, bruno, code, _created, _joined = self._race_with_two()
        for index in range(MAX_SPECTATORS):
            watcher = self.connect()
            reply = self.join(watcher, code, f"Olho{index}")
            self.assertEqual(reply["type"], "joined", reply)
            self.assertEqual(reply["role"], "spectator")
        extra = self.connect()
        reply = self.join(extra, code, "Extra")
        self.assertEqual(reply["type"], "error", reply)
        self.assertEqual(reply["code"], "spectator_full", reply)

    def test_join_finished_room_as_player(self):
        ana = self.connect()
        created = self.create(ana, "Ana")
        code = created["code"]
        ana.send({"type": "start"})
        ana.wait_for("race_started")

        def send_input():
            ana.send({"type": "input", "steer": 0, "accelerate": True,
                      "brake": False, "use_item": False})

        ok = ana.wait_until(
            lambda msgs: any(
                m.get("type") == "state"
                and m["snapshot"]["state"] == "racing" for m in msgs),
            timeout=8.0, tick=send_input)
        self.assertTrue(ok, ana.inbox[-3:])
        room = self.server._rooms[code]
        with room.lock:
            race = room.race
            for kart in race.players.values():
                kart.distance = race.total_distance - 2.0
                kart.speed = 40.0
        ana.wait_for("race_finished", timeout=8.0)

        # finished = lobby da revanche: quem chega entra para jogar.
        bruno = self.connect()
        rooms = self.list_rooms(bruno)
        self.assertEqual(rooms[0]["state"], "finished")
        self.assertEqual(rooms[0]["joinable_as"], "player")
        joined = self.join(bruno, code, "Bruno")
        self.assertEqual(joined["role"], "player")
        self.assertFalse(joined["is_admin"])

    # -- fila offline / admin online -------------------------------------

    def test_offline_queued_spectator_is_skipped_for_online(self):
        _ana, guests, code = self.fill_lobby()
        first = self.connect()
        reply = self.join(first, code, "Primeira")
        self.assertEqual(reply["queue_position"], 1, reply)
        first_id, first_token = reply["player_id"], reply["resume_token"]
        second = self.connect()
        reply = self.join(second, code, "Segunda")
        self.assertEqual(reply["queue_position"], 2, reply)
        # Primeira cai (graça): vaga abre e quem está ONLINE atrás
        # promove na frente da offline, que continua na fila.
        first.close()
        self.clients.remove(first)
        self.assertTrue(self.wait_room(
            code, lambda r: any(s.name == "Primeira"
                                and not s.connected
                                for s in r.spectators)))
        guests[0].send({"type": "leave"})
        changed = second.wait_for("role_changed")
        self.assertEqual(changed["role"], "player", changed)
        # Outra vaga com a Primeira ainda offline: recém-chegado
        # online entra de jogador (offline não segura vaga).
        guests[1].send({"type": "leave"})
        self.assertTrue(self.wait_room(
            code, lambda r: len(r.players) == 7))
        newcomer = self.connect()
        reply = self.join(newcomer, code, "Novo")
        self.assertEqual(reply["role"], "player", reply)
        # Primeira retoma: jogadores lotados, volta p/ a fila...
        first2 = self.connect()
        first2.send({"type": "resume", "code": code,
                     "player_id": first_id,
                     "resume_token": first_token, "version": 1})
        resumed = first2.wait_for(["resumed", "error"])
        self.assertEqual(resumed["type"], "resumed", resumed)
        self.assertEqual(resumed["role"], "spectator", resumed)
        self.assertEqual(resumed["queue_position"], 1, resumed)
        # ...e promove quando abre a próxima vaga.
        guests[2].send({"type": "leave"})
        changed = first2.wait_for("role_changed")
        self.assertEqual(changed["role"], "player", changed)

    def test_admin_migration_skips_offline_player(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        bruno = self.connect()
        self.join(bruno, code, "Bruno")
        carla = self.connect()
        self.join(carla, code, "Carla")
        # Bruno (mais antigo) cai p/ a graça; Ana sai: admin vai p/
        # Carla (online), nunca p/ o Bruno offline.
        bruno.close()
        self.clients.remove(bruno)
        self.assertTrue(self.wait_room(
            code, lambda r: any(p.name == "Bruno" and not p.connected
                                for p in r.players)))
        ana.send({"type": "leave"})
        self.assertTrue(self.wait_room(
            code, lambda r: r.host_id is not None and any(
                p.player_id == r.host_id and p.name == "Carla"
                for p in r.players)))
        rooms = self.list_rooms(carla)
        self.assertEqual(rooms[0]["admin_name"], "Carla")
        self.assertTrue(rooms[0]["admin_connected"])
        carla.send({"type": "start"})  # admin online inicia de verdade
        started = carla.wait_for(["race_started", "error"])
        self.assertEqual(started["type"], "race_started", started)

    def test_admin_vacant_when_only_offline_then_newcomer_assumes(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        bruno = self.connect()
        self.join(bruno, code, "Bruno")
        bruno.close()
        self.clients.remove(bruno)
        self.assertTrue(self.wait_room(
            code, lambda r: any(p.name == "Bruno" and not p.connected
                                for p in r.players)))
        ana.send({"type": "leave"})
        self.assertTrue(self.wait_room(
            code, lambda r: r.host_id is None))
        carla = self.connect()
        reply = self.join(carla, code, "Carla")
        self.assertEqual(reply["role"], "player", reply)
        self.assertTrue(reply["is_admin"], reply)

    def test_offline_admin_migrates_at_race_finish(self):
        ana, bruno, code, _created, _joined = self._race_with_two()
        carla = self.connect()
        reply = self.join(carla, code, "Carla")
        self.assertEqual(reply["role"], "spectator", reply)
        # Admin cai durante a corrida (graça mantém o cargo)...
        ana.close()
        self.clients.remove(ana)
        self.assertTrue(self.wait_room(
            code, lambda r: any(p.name == "Ana" and not p.connected
                                for p in r.players)
            and r.host_id is not None))

        def send_input():
            bruno.send({"type": "input", "steer": 0,
                        "accelerate": True, "brake": False,
                        "use_item": False})

        ok = bruno.wait_until(
            lambda msgs: any(
                m.get("type") == "state"
                and m["snapshot"]["state"] == "racing" for m in msgs),
            timeout=8.0, tick=send_input)
        self.assertTrue(ok, bruno.inbox[-3:])
        room = self.server._rooms[code]
        with room.lock:
            race = room.race
            for kart in race.players.values():
                kart.distance = race.total_distance - 0.1
                kart.speed = 40.0
        carla.wait_for("race_finished", timeout=8.0)
        changed = carla.wait_for("role_changed")
        self.assertEqual(changed["role"], "player", changed)
        # ...mas a revanche não fica refém dela: admin migra p/ o
        # jogador online mais antigo (Bruno), Carla já promovida.
        rooms = self.list_rooms(bruno)
        self.assertEqual(rooms[0]["admin_name"], "Bruno", rooms)
        self.assertTrue(rooms[0]["admin_connected"], rooms)
        self.assertIn("Carla",
                      [p["name"] for p in rooms[0]["players"]])
        bruno.send({"type": "start"})
        started = carla.wait_for(["race_started", "error"])
        self.assertEqual(started["type"], "race_started", started)

    def test_explicit_spectator_is_not_promoted_at_finish(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        watcher = self.connect()
        joined = self.join(watcher, code, "Olho", role="spectator")
        self.assertFalse(joined["wants_player"], joined)
        self.assertIsNone(joined["queue_position"], joined)
        ana.send({"type": "start"})
        ana.wait_for("race_started")
        watcher.wait_for("race_started")

        def send_input():
            ana.send({"type": "input", "steer": 0, "accelerate": True,
                      "brake": False, "use_item": False})

        ok = ana.wait_until(
            lambda msgs: any(
                m.get("type") == "state"
                and m["snapshot"]["state"] == "racing" for m in msgs),
            timeout=8.0, tick=send_input)
        self.assertTrue(ok, ana.inbox[-3:])
        room = self.server._rooms[code]
        with room.lock:
            race = room.race
            for kart in race.players.values():
                kart.distance = race.total_distance - 2.0
                kart.speed = 40.0
        finished = watcher.wait_for("race_finished", timeout=8.0)
        self.assertEqual(finished["role"], "spectator", finished)
        self.assertTrue(self.wait_room(
            code, lambda r: [p.name for p in r.players] == ["Ana"]
            and [s.name for s in r.spectators] == ["Olho"]))

    # -- força bruta x falha legítima / private fail-closed -------------

    def test_legitimate_failures_do_not_trigger_brute_force_lockout(self):
        _ana, _guests, code = self.fill_lobby()
        # Sala pública lotada pedindo jogador: falha legítima
        # repetida NÃO trava a conexão/IP.
        client = self.connect()
        for _ in range(8):
            reply = self.join(client, code, "Tentativa", role="player")
            self.assertEqual(reply["code"], "room_full", reply)
        other = self.connect()
        other_code = self.create(other, "Outra")["code"]
        reply = self.join(client, other_code, "Tentativa")
        self.assertEqual(reply["type"], "joined", reply)
        self.assertEqual(reply["role"], "player", reply)

    def test_lockout_blocks_private_but_not_public_room(self):
        ana = self.connect()
        public_code = self.create(ana, "Ana")["code"]
        duda = self.connect()
        private = self.create(duda, "Duda", private=True)
        private_code = private["code"]
        self.assertEqual(len(private_code), 6, private)
        attacker = self.connect()
        for _ in range(5):
            reply = self.join(attacker, "ZZZZZZ", "Atacante")
            self.assertEqual(reply["code"], "room_not_found", reply)
        # Travado p/ adivinhar: nem o código privado certo entra...
        reply = self.join(attacker, private_code, "Atacante")
        self.assertEqual(reply["code"], "rate_limited", reply)
        # ...mas sala pública (código vem da lista) não é refém do
        # lockout de quem errou código / divide o IP.
        reply = self.join(attacker, public_code, "Atacante")
        self.assertEqual(reply["type"], "joined", reply)
        self.assertEqual(reply["role"], "player", reply)

    def test_private_fail_closed(self):
        # "true" em texto é privada de verdade (não vaza p/ a lista).
        ana = self.connect()
        created = self.create(ana, "Ana", private="true")
        self.assertTrue(created["private"], created)
        self.assertEqual(len(created["code"]), 6, created)
        bruno = self.connect()
        self.assertEqual(self.list_rooms(bruno), [])
        reply = self.join(bruno, created["code"], "Bruno")
        self.assertEqual(reply["type"], "joined", reply)
        # Ilegível/conflitante: erro e NENHUMA sala criada/publicada.
        carla = self.connect()
        carla.send({"type": "create_room", "name": "Carla",
                    "track_index": 0, "laps": 1, "version": 1,
                    "private": "talvez"})
        error = carla.wait_for(["room_created", "error"])
        self.assertEqual(error["type"], "error", error)
        self.assertEqual(error["code"], "invalid_private", error)
        carla.send({"type": "create_room", "name": "Carla",
                    "track_index": 0, "laps": 1, "version": 1,
                    "private": True, "visibility": "public"})
        error = carla.wait_for(["room_created", "error"])
        self.assertEqual(error["code"], "invalid_private", error)
        self.assertEqual(self.list_rooms(carla), [])
        # visibility privada também é reconhecida e não lista.
        created = self.create(carla, "Carla", visibility="private")
        self.assertTrue(created["private"], created)
        duda = self.connect()
        self.assertEqual(self.list_rooms(duda), [])

    # -- ocupação por IP / TTL / duração --------------------------------

    def _raw_server(self, **kwargs):
        server = KartServer(host=HOST, port=0, **kwargs)
        server.start()
        self.addCleanup(server.stop)
        return server

    def _raw_client(self, server, source=None):
        client = RawClient(server.port, source=source)
        self.clients.append(client)
        client.send({"type": "hello", "version": 1})
        client.wait_for("hello_ack")
        return client

    def test_one_ip_cannot_occupy_all_connections_or_rooms(self):
        server = self._raw_server(max_connections=10,
                                  max_connections_per_ip=2,
                                  max_rooms_per_ip=1)
        first = self._raw_client(server)
        first.send({"type": "create_room", "name": "Ana",
                    "track_index": 0, "laps": 1, "version": 1})
        created = first.wait_for("room_created")
        second = self._raw_client(server)
        second.send({"type": "join_room", "code": created["code"],
                     "name": "Bruno", "version": 1})
        self.assertEqual(second.wait_for("joined")["role"], "player")
        # Terceira conexão do mesmo IP: recusada com explicação.
        third = RawClient(server.port)
        self.clients.append(third)
        refusal = third.wait_for(["error", "hello_ack"], timeout=3.0)
        self.assertEqual(refusal["code"], "too_many_connections",
                         refusal)
        # Ana sai (sala segue com Bruno) e tenta criar outra: teto
        # de salas vivas por IP barra a ocupação.
        first.send({"type": "leave"})
        time.sleep(0.3)
        first.send({"type": "create_room", "name": "Ana",
                    "track_index": 0, "laps": 1, "version": 1})
        error = first.wait_for(["room_created", "error"])
        self.assertEqual(error["code"], "too_many_rooms", error)

    def test_join_leave_churn_does_not_amplify_broadcast(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        ana.drain()
        churn = self.connect()
        # 30 ciclos join/leave em pipeline, sem esperar resposta:
        # antes eram 30 entradas e 60 room_update p/ cada um na
        # sala; agora o teto de entradas barra o loop e o
        # room_update é coalescido por sala.
        for _ in range(30):
            churn.send({"type": "join_room", "code": code,
                        "name": "Churn", "version": 1})
            churn.send({"type": "leave"})
        ok = churn.wait_until(
            lambda msgs: sum(
                1 for m in msgs
                if m.get("type") in ("joined", "error")) >= 30,
            timeout=5.0)
        self.assertTrue(ok, churn.inbox[-5:])
        joined = [m for m in churn.inbox if m.get("type") == "joined"]
        limited = [m for m in churn.inbox
                   if m.get("code") == "rate_limited"]
        self.assertLessEqual(len(joined), 6, churn.inbox)
        self.assertGreaterEqual(len(limited), 20, churn.inbox)
        ana.wait_until(lambda msgs: False, timeout=1.1)  # só bombeia
        updates = [m for m in ana.inbox
                   if m.get("type") == "room_update"]
        self.assertLessEqual(len(updates), 4, updates)
        # A coalescência não perde atualização: quem entra de
        # verdade aparece no room_update do observador.
        bruno = self.connect()
        reply = self.join(bruno, code, "Bruno")
        self.assertEqual(reply["role"], "player", reply)
        ok = ana.wait_until(
            lambda msgs: any(
                m.get("type") == "room_update"
                and "Bruno" in [p["name"]
                                for p in m["room"]["players"]]
                for m in msgs),
            timeout=3.0)
        self.assertTrue(ok, ana.inbox[-5:])

    def test_room_quota_transfers_to_current_admin_after_creator_leaves(
            self):
        server = self._raw_server(max_rooms_per_ip=1)
        ana = self._raw_client(server, source="127.0.0.2")
        ana.send({"type": "create_room", "name": "Ana",
                  "track_index": 0, "laps": 1, "version": 1})
        code = ana.wait_for("room_created")["code"]
        bruno = self._raw_client(server, source="127.0.0.3")
        bruno.send({"type": "join_room", "code": code, "name": "Bruno",
                    "version": 1})
        self.assertEqual(bruno.wait_for("joined")["role"], "player")
        # Criadora sai e a sala segue com o Bruno (outro IP): a cota
        # passa p/ ele e a Ana pode criar outra sala...
        ana.send({"type": "leave"})
        time.sleep(0.3)
        ana.send({"type": "create_room", "name": "Ana",
                  "track_index": 0, "laps": 1, "version": 1})
        created = ana.wait_for(["room_created", "error"])
        self.assertEqual(created["type"], "room_created", created)
        # ...mas a sala herdada conta no teto do IP do Bruno: outra
        # conexão do endereço dele não cria sala nova (sem brecha
        # de entregar a sala p/ uma segunda conexão e ocupar mais).
        bruno2 = self._raw_client(server, source="127.0.0.3")
        bruno2.send({"type": "create_room", "name": "Bruno2",
                     "track_index": 0, "laps": 1, "version": 1})
        error = bruno2.wait_for(["room_created", "error"])
        self.assertEqual(error["code"], "too_many_rooms", error)

    def test_wants_player_spectator_with_open_slot_enters_as_player(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        # role spectator + wants_player com vaga aberta no lobby:
        # entra como jogador já, não fica na fila com vaga livre.
        carla = self.connect()
        reply = self.join(carla, code, "Carla", role="spectator",
                          wants_player=True)
        self.assertEqual(reply["type"], "joined", reply)
        self.assertEqual(reply["role"], "player", reply)
        self.assertFalse(reply["is_spectator"], reply)
        self.assertFalse(reply["wants_player"], reply)
        self.assertIsNone(reply["queue_position"], reply)
        self.assertIn("Carla",
                      [p["name"] for p in reply["room"]["players"]])
        carla.send({"type": "ready", "ready": True})
        ok = carla.wait_until(
            lambda msgs: any(
                m.get("type") == "room_update"
                and any(p["name"] == "Carla" and p["ready"]
                        for p in m["room"]["players"])
                for m in msgs),
            timeout=3.0)
        self.assertTrue(ok, carla.inbox[-5:])
        # Sem wants_player, espectador explícito continua só
        # assistindo mesmo com vaga aberta.
        duda = self.connect()
        reply = self.join(duda, code, "Duda", role="spectator",
                          wants_player=False)
        self.assertEqual(reply["role"], "spectator", reply)
        self.assertIsNone(reply["queue_position"], reply)

    def test_offline_queue_keeps_room_when_last_player_leaves_race(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        ana.send({"type": "start"})
        ana.wait_for("race_started")
        carla = self.connect()
        reply = self.join(carla, code, "Carla")
        self.assertEqual(reply["role"], "spectator", reply)
        self.assertTrue(reply["wants_player"], reply)
        carla_id, carla_token = reply["player_id"], reply["resume_token"]
        duda = self.connect()
        reply = self.join(duda, code, "Duda")
        self.assertEqual(reply["queue_position"], 2, reply)
        # Carla (fila) cai p/ a graça; Ana, última jogadora, sai no
        # meio da corrida. A vaga offline não perde a sala: ela
        # volta p/ o lobby esperando a retomada — e a Duda, online
        # na fila, NÃO é ejetada com room_closed perdendo o lugar:
        # promove a jogadora/admin no lobby reaberto.
        carla.close()
        self.clients.remove(carla)
        self.assertTrue(self.wait_room(
            code, lambda r: any(s.name == "Carla" and not s.connected
                                for s in r.spectators)))
        ana.send({"type": "leave"})
        changed = duda.wait_for(["role_changed", "room_closed"])
        self.assertEqual(changed["type"], "role_changed", changed)
        self.assertEqual(changed["role"], "player", changed)
        self.assertTrue(changed["is_admin"], changed)
        rooms = self.list_rooms(ana)
        self.assertEqual(len(rooms), 1, rooms)
        self.assertEqual(rooms[0]["state"], "lobby", rooms)
        self.assertEqual(rooms[0]["player_count"], 1, rooms)
        self.assertEqual(rooms[0]["admin_name"], "Duda", rooms)
        self.assertEqual(rooms[0]["queue_count"], 1, rooms)
        # Retomando, Carla promove a jogadora (admin segue a Duda,
        # online mais antiga no lobby reaberto).
        carla2 = self.connect()
        carla2.send({"type": "resume", "code": code,
                     "player_id": carla_id,
                     "resume_token": carla_token, "version": 1})
        resumed = carla2.wait_for(["resumed", "error"])
        self.assertEqual(resumed["type"], "resumed", resumed)
        self.assertEqual(resumed["role"], "player", resumed)
        self.assertTrue(resumed["promoted"], resumed)
        self.assertFalse(resumed["is_admin"], resumed)
        duda.send({"type": "start"})
        started = duda.wait_for(["race_started", "error"])
        self.assertEqual(started["type"], "race_started", started)
        self.assertEqual(
            {p["name"] for p in started["snapshot"]["players"]},
            {"Carla", "Duda"})

    # -- regressões: amplificação/cota/fila/TTL -------------------------

    def test_list_rooms_per_ip_cap_reconnect_and_sustained(self):
        # Reconexão em série/paralelo do mesmo IP não zera o teto:
        # cada conexão nova só tinha o respiro de 0,2 s dela mesma
        # (~150 listas/s). Agora a janela deslizante por IP barra.
        server = self._raw_server(max_connections=80)
        accepted = limited = 0
        last_error = None
        for _ in range(LIST_ROOMS_LIMIT_PER_IP + 20):
            client = self._raw_client(server)
            client.send({"type": "list_rooms", "version": 1})
            reply = client.wait_for(["room_list", "error"])
            if reply["type"] == "room_list":
                accepted += 1
            else:
                limited += 1
                last_error = reply
            client.close()
        self.assertEqual(accepted, LIST_ROOMS_LIMIT_PER_IP)
        self.assertEqual(limited, 20)
        self.assertEqual(last_error["code"], "rate_limited", last_error)
        self.assertGreaterEqual(last_error["retry_after_seconds"], 1)
        self.assertIn("aguarde", last_error["message"])
        # Outro IP não é refém: uso legítimo (abrir a lista e
        # atualizar de vez em quando) segue aceito.
        legit = self._raw_client(server, source="127.0.0.2")
        for _ in range(3):
            legit.send({"type": "list_rooms", "version": 1})
            self.assertEqual(
                legit.wait_for(["room_list", "error"])["type"],
                "room_list")
            time.sleep(0.22)

        # Sustentado: 24 conexões do mesmo IP listando a cada
        # ~0,22 s (antes: 240/240 aceitas, zero rate_limited).
        server2 = self._raw_server(max_connections=80)
        clients = [self._raw_client(server2) for _ in range(24)]
        accepted = limited = 0
        for round_index in range(5):
            if round_index:
                time.sleep(0.22)
            for client in clients:
                client.send({"type": "list_rooms", "version": 1})
                reply = client.wait_for(["room_list", "error"])
                if reply["type"] == "room_list":
                    accepted += 1
                else:
                    self.assertEqual(reply["code"], "rate_limited",
                                     reply)
                    limited += 1
        self.assertLessEqual(accepted, LIST_ROOMS_LIMIT_PER_IP)
        self.assertGreaterEqual(limited, 120 - LIST_ROOMS_LIMIT_PER_IP)
        self.assertGreaterEqual(accepted, 24)  # 1ª rodada (NAT) cabe

    def test_room_list_cache_invalidates_on_room_change(self):
        ana = self.connect()
        self.assertEqual(self.list_rooms(ana), [])
        code = self.create(ana, "Ana")["code"]
        # Sem esperar o TTL do cache: criar/entrar invalida na hora.
        bruno = self.connect()
        rooms = self.list_rooms(bruno)
        self.assertEqual([r["code"] for r in rooms], [code], rooms)
        self.join(bruno, code, "Bruno")
        carla = self.connect()
        rooms = self.list_rooms(carla)
        self.assertEqual(rooms[0]["player_count"], 2, rooms)

    def test_concurrent_creates_never_exceed_rooms_per_ip(self):
        # Rajada de creates simultâneos do mesmo IP com barreira,
        # repetida: a reserva (closed até o criador entrar) conta
        # na cota — antes criava 5 salas com teto 4 em ~2/18.
        for round_index in range(6):
            server = self._raw_server(max_connections=64,
                                      max_connections_per_ip=32,
                                      max_rooms_per_ip=4)
            clients = [self._raw_client(server) for _ in range(24)]
            barrier = threading.Barrier(len(clients))
            results = []
            results_lock = threading.Lock()

            def attempt(client, index):
                barrier.wait(timeout=10)
                client.send({"type": "create_room",
                             "name": f"Piloto{index}",
                             "track_index": 0, "laps": 1,
                             "version": 1})
                reply = client.wait_for(["room_created", "error"],
                                        timeout=10)
                with results_lock:
                    results.append(reply)

            threads = [threading.Thread(target=attempt,
                                         args=(client, index))
                       for index, client in enumerate(clients)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)
                self.assertFalse(thread.is_alive())
            created = [r for r in results
                       if r["type"] == "room_created"]
            refused = [r for r in results if r["type"] == "error"]
            self.assertEqual(len(created), 4,
                             (round_index, results))
            self.assertEqual(len(refused), 20, (round_index, results))
            self.assertTrue(all(r["code"] == "too_many_rooms"
                                for r in refused), refused)
            self.assertEqual(len(server._rooms), 4)
            for client in clients:
                client.close()
            server.stop()

    def test_queue_position_counts_only_online_ahead(self):
        _ana, guests, code = self.fill_lobby()
        first = self.connect()
        self.assertEqual(
            self.join(first, code, "Primeira")["queue_position"], 1)
        second = self.connect()
        self.assertEqual(
            self.join(second, code, "Segunda")["queue_position"], 2)
        first.close()
        self.clients.remove(first)
        self.assertTrue(self.wait_room(
            code, lambda r: any(s.name == "Primeira"
                                and not s.connected
                                for s in r.spectators)))
        # Offline à frente é pulada na promoção: a posição falada
        # da Terceira é 2 (só a Segunda online à frente), não 3.
        third = self.connect()
        reply = self.join(third, code, "Terceira")
        self.assertEqual(reply["queue_position"], 2, reply)
        self.assertIn("posição 2", reply["message"], reply)
        rooms = self.list_rooms(third)
        positions = {s["name"]: s["queue_position"]
                     for s in rooms[0]["spectators"]}
        self.assertEqual(positions["Segunda"], 1, positions)
        self.assertEqual(positions["Terceira"], 2, positions)
        self.assertEqual(rooms[0]["queue_count"], 3, rooms)
        # Vaga abre: Segunda promove (offline pulada) e a Terceira
        # passa a ser a próxima, posição 1.
        guests[0].send({"type": "leave"})
        self.assertEqual(second.wait_for("role_changed")["role"],
                         "player")
        time.sleep(0.25)
        rooms = self.list_rooms(third)
        positions = {s["name"]: s["queue_position"]
                     for s in rooms[0]["spectators"]}
        self.assertEqual(positions["Terceira"], 1, positions)

    def test_online_queue_excess_keeps_place_in_reopened_lobby(self):
        ana = self.connect()
        code = self.create(ana, "Ana")["code"]
        ana.send({"type": "start"})
        ana.wait_for("race_started")
        queued = []
        for index in range(10):
            spectator = self.connect()
            reply = self.join(spectator, code, f"Fila{index}")
            self.assertEqual(reply["role"], "spectator", reply)
            queued.append(spectator)
        # Primeira da fila cai p/ a graça; última jogadora sai da
        # corrida: 8 online promovem no lobby reaberto e a nona
        # MANTÉM o lugar na fila (sem room_closed).
        queued[0].close()
        self.clients.remove(queued[0])
        self.assertTrue(self.wait_room(
            code, lambda r: any(s.name == "Fila0" and not s.connected
                                for s in r.spectators)))
        queued[9].drain()
        ana.send({"type": "leave"})
        for spectator in queued[1:9]:
            changed = spectator.wait_for(
                ["role_changed", "room_closed"])
            self.assertEqual(changed["type"], "role_changed", changed)
        ok = queued[9].wait_until(
            lambda msgs: any(
                m.get("type") == "room_update"
                and m["room"]["state"] == "lobby"
                and len(m["room"]["players"]) == 8
                for m in msgs), timeout=5.0)
        self.assertTrue(ok, queued[9].inbox[-5:])
        self.assertFalse(any(m.get("type") == "room_closed"
                             for m in queued[9].inbox),
                         queued[9].inbox)
        rooms = self.list_rooms(ana)
        self.assertEqual(rooms[0]["state"], "lobby", rooms)
        self.assertEqual(rooms[0]["player_count"], 8, rooms)
        self.assertEqual(rooms[0]["queue_count"], 2, rooms)
        self.assertEqual(rooms[0]["admin_name"], "Fila1", rooms)
        queued[9].send({"type": "spectate", "direction": "next"})
        spectating = queued[9].wait_for("spectating")
        self.assertEqual(spectating["queue_position"], 1, spectating)

    def test_idle_ttl_never_expires_room_before_resume_grace(self):
        # room_idle_timeout (0,4 s) menor que a graça (1,6 s): a
        # sala preservada não expira antes de dar p/ retomar
        # (piso = graça), mas o TTL volta a valer depois.
        server = self._raw_server(room_idle_timeout=0.4,
                                  reconnect_grace=1.6)
        ana = self._raw_client(server)
        ana.send({"type": "create_room", "name": "Ana",
                  "track_index": 0, "laps": 1, "version": 1})
        created = ana.wait_for("room_created")
        code = created["code"]
        bruno = self._raw_client(server)
        bruno.send({"type": "join_room", "code": code, "name": "Bruno",
                    "version": 1})
        self.assertEqual(bruno.wait_for("joined")["role"], "player")
        ana.close()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            room = server._rooms.get(code)
            if room is not None:
                with room.lock:
                    if any(p.name == "Ana" and not p.connected
                           for p in room.players):
                        break
            time.sleep(0.02)
        else:
            self.fail("Ana não entrou em graça")
        time.sleep(0.7)  # > TTL de 0,4 s, < graça de 1,6 s
        self.assertIn(code, server._rooms)
        bruno.send({"type": "list_rooms", "version": 1})
        rooms = bruno.wait_for("room_list")["rooms"]
        self.assertEqual([r["code"] for r in rooms], [code], rooms)
        ana2 = self._raw_client(server)
        ana2.send({"type": "resume", "code": code,
                   "player_id": created["player_id"],
                   "resume_token": created["resume_token"],
                   "version": 1})
        resumed = ana2.wait_for(["resumed", "error"])
        self.assertEqual(resumed["type"], "resumed", resumed)
        self.assertEqual(resumed["role"], "player", resumed)
        # Retomou (todos online): o TTL de ociosidade volta a valer.
        closed = bruno.wait_for("room_closed", timeout=3.0)
        self.assertEqual(closed["reason"], "idle_timeout", closed)

    def test_idle_room_ttl_closes_and_notifies(self):
        server = self._raw_server(room_idle_timeout=0.6)
        ana = self._raw_client(server)
        ana.send({"type": "create_room", "name": "Ana",
                  "track_index": 0, "laps": 1, "version": 1})
        ana.wait_for("room_created")
        # Ping de manutenção não renova o TTL da sala.
        for _ in range(3):
            ana.send({"type": "ping"})
            ana.wait_for("pong")
            time.sleep(0.25)
        closed = ana.wait_for("room_closed", timeout=3.0)
        self.assertEqual(closed["reason"], "idle_timeout", closed)
        ana.send({"type": "list_rooms", "version": 1})
        self.assertEqual(ana.wait_for("room_list")["rooms"], [])

    def test_race_max_duration_ends_with_dnf(self):
        server = self._raw_server(race_timeout=0.6,
                                  room_idle_timeout=None)
        ana = self._raw_client(server)
        ana.send({"type": "create_room", "name": "Ana",
                  "track_index": 0, "laps": 3, "version": 1})
        ana.wait_for("room_created")
        ana.send({"type": "start"})
        ana.wait_for("race_started")
        finished = ana.wait_for("race_finished", timeout=5.0)
        self.assertEqual(len(finished["results"]), 1, finished)
        self.assertTrue(finished["results"][0]["dnf"], finished)
        self.assertIsNone(finished["results"][0]["time"], finished)



if __name__ == "__main__":
    unittest.main()
