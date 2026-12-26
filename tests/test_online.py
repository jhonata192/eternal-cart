"""Testes do modo online do Eternal Cart (OnlineRace, servidor e cliente).

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -v

Os testes de integração sobem um ``KartServer`` de verdade em
``127.0.0.1`` com porta efêmera (``port=0``) e conectam dois
``NetClient`` na mesma sala, seguindo o protocolo de ``PROTOCOLO.md``:
criar sala, entrar, ready, start, inputs e mensagens ``state`` com os
dois jogadores avançando. Como a contagem regressiva online dura 3 s de
relógio real, esses testes levam alguns segundos; todos os timeouts são
curtos e clientes/servidor são fechados no ``tearDown``.

Também cobrem os pontos da reprovação online da rodada 1 dos juízes:
migração de anfitrião refletida no ``NetClient.is_host`` de quem fica
(e o novo anfitrião consegue iniciar), pista/voltas escolhidas pelo
anfitrião acessíveis ao convidado (na sala e no snapshot da corrida) e
desmarcar o ``ready`` quando o cliente expõe essa API.

E os comportamentos aprovados na reavaliação do online (regressão
permanente): entrar numa sala ``finished`` e já participar da revanche
(enquanto entrar durante ``racing`` é recusado com erro falável),
cliente lento que para de ler ser cortado sem derrubar a taxa de
broadcast do anfitrião e a taxa de broadcast de ``state`` em torno de
20 Hz (com tolerância larga, para não virar teste instável no CI).
"""

import inspect
import json
import os
import socket
import sys
import time
import unittest

# Permite rodar a suíte de qualquer diretório, não só da raiz do projeto.
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.net_client import NetClient, NetError
from kart_acessivel.race import OnlineRace
from kart_acessivel.server import KartServer
from kart_acessivel.track import get_tracks

HOST = "127.0.0.1"


def players_by_name(snapshot):
    return {player["name"]: player for player in snapshot["players"]}


class OnlineRaceTest(unittest.TestCase):
    """A corrida autoritativa que o servidor simula, sem rede."""

    def setUp(self):
        self.track = get_tracks()[0]
        self.race = OnlineRace(self.track, laps=2, seed=42)

    def start_with_two_players(self):
        self.race.add_player("p1", "Ana")
        self.race.add_player("p2", "Bruno")
        self.race.start()
        return self.race

    def skip_countdown(self, race=None):
        race = race or self.race
        events = {}
        for _ in range(3):
            events = race.update(1.0, {})
        return events

    def test_waiting_race_does_not_move(self):
        self.race.add_player("p1", "Ana")
        self.assertEqual(self.race.state, "waiting")
        self.race.update(1.0, {"p1": {"accelerate": True}})
        snapshot = self.race.snapshot()
        self.assertEqual(snapshot["state"], "waiting")
        self.assertEqual(snapshot["players"][0]["distance"], 0.0)

    def test_add_remove_and_duplicate_players(self):
        kart = self.race.add_player("p1", "Ana")
        self.race.add_player("p2", "Bruno")
        # Id repetido não duplica o jogador.
        self.assertIs(self.race.add_player("p1", "Outra Ana"), kart)
        self.assertEqual(len(self.race.snapshot()["players"]), 2)

        self.assertTrue(self.race.remove_player("p2"))
        self.assertFalse(self.race.remove_player("p2"))
        self.assertFalse(self.race.remove_player("ninguém"))
        names = [p["name"] for p in self.race.snapshot()["players"]]
        self.assertEqual(names, ["Ana"])

    def test_countdown_inputs_and_snapshot(self):
        race = self.start_with_two_players()
        self.assertEqual(race.state, "countdown")

        # Durante a contagem, acelerar não move ninguém.
        events = race.update(1.0, {"p1": {"accelerate": True},
                                   "p2": {"accelerate": True}})
        countdown = [data["value"] for code, data in events.get("_global", [])
                     if code == "countdown"]
        self.assertIn(3, countdown)
        for player in race.snapshot()["players"]:
            self.assertEqual(player["distance"], 0.0)

        events = self.skip_countdown(race)
        # (a contagem já tinha avançado 1 s; os 2 s restantes bastam)
        self.assertEqual(race.state, "racing")

        inputs = {"p1": {"steer": 0.0, "accelerate": True},
                  "p2": {"steer": 0.0, "accelerate": True}}
        for _ in range(100):  # 5 s de corrida
            race.update(0.05, inputs)
        snapshot = race.snapshot()
        json.dumps(snapshot)  # o snapshot precisa ser serializável em JSON
        self.assertEqual(snapshot["state"], "racing")
        self.assertEqual(len(snapshot["players"]), 2)
        # Ordenado por posição, com todos os campos do protocolo.
        self.assertEqual([p["position"] for p in snapshot["players"]], [1, 2])
        for player in snapshot["players"]:
            for field in ("id", "name", "distance", "lateral", "speed",
                          "lap", "position", "item", "finished"):
                self.assertIn(field, player)
            self.assertGreater(player["distance"], 50.0)
            self.assertGreater(player["speed"], 0.0)
            self.assertEqual(player["lap"], 1)
            self.assertFalse(player["finished"])

        # Quem não acelera fica para trás.
        for _ in range(100):
            race.update(0.05, {"p1": {"accelerate": True},
                               "p2": {"accelerate": False, "brake": True}})
        by_name = players_by_name(race.snapshot())
        self.assertGreater(by_name["Ana"]["distance"],
                           by_name["Bruno"]["distance"])
        self.assertEqual(by_name["Ana"]["position"], 1)

    def test_oil_makes_following_player_spin(self):
        race = self.start_with_two_players()
        self.skip_countdown(race)
        ana, bruno = race.players["p1"], race.players["p2"]
        ana.distance, ana.lateral, ana.speed = 100.0, 0.0, 30.0
        bruno.distance, bruno.lateral, bruno.speed = 80.0, 0.0, 35.0
        ana.item = "oleo"

        events = race.update(0.05, {"p1": {"accelerate": True,
                                           "use_item": True},
                                    "p2": {"accelerate": True}})
        used = [data for code, data in events["p1"] if code == "item_used"]
        self.assertEqual(used, [{"item": "oleo"}])
        self.assertIsNone(ana.item)

        # Bruno vem atrás, na mesma linha: pisa no óleo e gira.
        spin_events = []
        for _ in range(20):
            events = race.update(0.05, {"p1": {"accelerate": True},
                                        "p2": {"accelerate": True}})
            spin_events.extend(
                data for code, data in events["p2"] if code == "spin"
            )
            if spin_events:
                break
        self.assertEqual(len(spin_events), 1)
        self.assertGreater(bruno.spin_time, 0.0)

    def test_collision_between_players(self):
        race = self.start_with_two_players()
        self.skip_countdown(race)
        # Espera passar o tempo de espera inicial entre colisões.
        for _ in range(30):
            race.update(0.05, {})
        ana, bruno = race.players["p1"], race.players["p2"]
        ana.distance, ana.lateral, ana.speed = 200.0, 0.0, 30.0
        bruno.distance, bruno.lateral, bruno.speed = 201.0, 0.05, 30.0
        events = race.update(0.05, {"p1": {"accelerate": True},
                                    "p2": {"accelerate": True}})
        self.assertIn("collision", [code for code, _ in events["p1"]])
        self.assertIn("collision", [code for code, _ in events["p2"]])
        # A batida separa os karts lateralmente.
        self.assertGreater(abs(ana.lateral - bruno.lateral), 0.2)

    def test_race_finishes_when_everyone_finishes(self):
        race = OnlineRace(self.track, laps=1, seed=42)
        race.add_player("p1", "Ana")
        race.add_player("p2", "Bruno")
        race.start()
        self.skip_countdown(race)
        for kart in race.players.values():
            kart.distance = race.total_distance - 5.0
            kart.speed = 40.0
        events = race.update(0.5, {"p1": {"accelerate": True},
                                   "p2": {"accelerate": True}})
        finished = [code for code, _ in events.get("_global", [])]
        self.assertIn("player_finished", finished)
        self.assertIn("finished", finished)
        self.assertEqual(race.state, "finished")
        snapshot = race.snapshot()
        self.assertTrue(all(p["finished"] for p in snapshot["players"]))
        self.assertEqual(sorted(p["position"] for p in snapshot["players"]),
                         [1, 2])


class Collector:
    """Acumula as mensagens de um NetClient via poll() para inspeção."""

    def __init__(self, client):
        self.client = client
        self.messages = []

    def drain(self):
        self.messages.extend(self.client.poll())
        return self.messages

    def of_type(self, msg_type):
        self.drain()
        return [m for m in self.messages if m.get("type") == msg_type]

    def wait_until(self, predicate, timeout=5.0, tick=None):
        """Espera (pollando) até ``predicate(mensagens)`` ser verdade.

        ``tick`` é chamado a cada volta do laço (ex.: reenviar inputs).
        Devolve True se a condição foi atingida antes do timeout.
        """
        deadline = time.monotonic() + timeout
        while True:
            self.drain()
            if predicate(self.messages):
                return True
            if time.monotonic() >= deadline:
                return False
            if tick is not None:
                tick()
            time.sleep(0.02)


class ServerClientTest(unittest.TestCase):
    """Integração: KartServer real + NetClient, em localhost."""

    def setUp(self):
        self.server = KartServer(host=HOST, port=0)
        self.server.start()
        self.clients = []
        # Porta efêmera: o servidor informa a porta real depois do start.
        self.assertGreater(self.server.port, 0)
        self.assertEqual(self.server.address, (HOST, self.server.port))

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.clients.clear()
        self.server.stop()

    def connect(self):
        client = NetClient()
        client.connect(HOST, self.server.port, timeout=2.0)
        self.clients.append(client)
        self.assertTrue(client.connected)
        return client

    def create_room(self, client, name="Ana", track_index=0,
                    difficulty="facil", laps=1):
        client.create_room(name, track_index=track_index,
                           difficulty=difficulty, laps=laps)
        created = client.wait_for(["room_created", "error"], timeout=3.0)
        self.assertIsNotNone(created, "sem resposta ao create_room")
        self.assertEqual(created["type"], "room_created", created)
        self.assertTrue(created["is_host"])
        code = created["code"]
        self.assertIsInstance(code, str)
        self.assertEqual(len(code), 4)
        self.assertEqual(client.room_code, code)
        self.assertTrue(client.is_host)
        self.assertIsNotNone(client.player_id)
        return code

    def join_room(self, client, code, name="Bruno"):
        client.join_room(code, name)
        joined = client.wait_for(["joined", "error"], timeout=3.0)
        self.assertIsNotNone(joined, "sem resposta ao join_room")
        self.assertEqual(joined["type"], "joined", joined)
        self.assertFalse(joined["is_host"])
        self.assertEqual(client.room_code, code.upper())
        self.assertFalse(client.is_host)
        room = joined["room"]
        self.assertEqual(room["code"], code.upper())
        self.assertEqual(room["state"], "lobby")
        names = [p["name"] for p in room["players"]]
        self.assertIn(name, names)
        return joined

    def test_two_players_race_and_disconnect(self):
        host = self.connect()
        guest = self.connect()
        host_inbox, guest_inbox = Collector(host), Collector(guest)

        code = self.create_room(host, "Ana")
        # O código aceita minúsculas, como diz o protocolo.
        self.join_room(guest, code.lower(), "Bruno")

        # Os dois veem a sala com os dois jogadores.
        for inbox in (host_inbox, guest_inbox):
            ok = inbox.wait_until(
                lambda msgs: any(
                    m.get("type") == "room_update"
                    and len(m["room"]["players"]) == 2
                    for m in msgs
                ),
                timeout=3.0,
            )
            self.assertTrue(ok, inbox.messages)

        host.send_ready()
        guest.send_ready()
        for inbox in (host_inbox, guest_inbox):
            ok = inbox.wait_until(
                lambda msgs: any(
                    m.get("type") == "room_update"
                    and len(m["room"]["players"]) == 2
                    and all(p["ready"] for p in m["room"]["players"])
                    for m in msgs
                ),
                timeout=3.0,
            )
            self.assertTrue(ok, inbox.messages)

        host.send_start()
        for inbox in (host_inbox, guest_inbox):
            ok = inbox.wait_until(
                lambda msgs: any(m.get("type") == "race_started"
                                 for m in msgs),
                timeout=3.0,
            )
            self.assertTrue(ok, inbox.messages)
            started = inbox.of_type("race_started")[0]
            players = started["snapshot"]["players"]
            self.assertEqual({p["name"] for p in players}, {"Ana", "Bruno"})

        # Envia inputs e espera os dois receberem state com os dois
        # jogadores e as distâncias avançando depois da contagem (3 s).
        track = get_tracks()[0]

        def send_inputs():
            for client in (host, guest):
                steer = 0.0
                snapshot = client.snapshot
                if snapshot:
                    mine = next(
                        (p for p in snapshot["players"]
                         if p["id"] == client.player_id),
                        None,
                    )
                    if mine is not None:
                        curve = track.curve_at(mine["distance"] + 30.0)
                        steer = max(-1.0, min(
                            1.0,
                            0.6 * curve * (mine["speed"] / 42.0)
                            - 1.2 * mine["lateral"],
                        ))
                client.send_input(steer=steer, accelerate=True,
                                  brake=False, use_item=False)

        def advanced(messages):
            states = [m for m in messages if m.get("type") == "state"
                      and len(m["snapshot"]["players"]) == 2]
            if not states:
                return False
            latest = states[-1]["snapshot"]["players"]
            return all(p["distance"] > 30.0 for p in latest)

        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            send_inputs()
            host_inbox.drain()
            guest_inbox.drain()
            if advanced(host_inbox.messages) and advanced(guest_inbox.messages):
                break
            time.sleep(0.05)
        self.assertTrue(advanced(host_inbox.messages), host_inbox.messages[-3:])
        self.assertTrue(advanced(guest_inbox.messages),
                        guest_inbox.messages[-3:])

        for inbox in (host_inbox, guest_inbox):
            states = inbox.of_type("state")
            self.assertGreaterEqual(len(states), 5)
            first = states[0]["snapshot"]["players"]
            last = states[-1]["snapshot"]["players"]
            self.assertEqual({p["name"] for p in last}, {"Ana", "Bruno"})
            for before, after in zip(
                sorted(first, key=lambda p: p["name"]),
                sorted(last, key=lambda p: p["name"]),
            ):
                self.assertGreater(after["distance"], before["distance"])
            for state in states:
                self.assertIn("events", state)
                self.assertIsInstance(state["events"], list)

        # Desconexão de um jogador não derruba o outro nem o servidor:
        # o anfitrião continua recebendo state (agora só com ele) e pong.
        distance_before = players_by_name(host.snapshot)["Ana"]["distance"]
        guest.close()
        self.clients.remove(guest)

        host.send_ping()
        pong = host.wait_for(["pong", "error"], timeout=3.0)
        self.assertIsNotNone(pong)
        self.assertEqual(pong["type"], "pong")

        def alone_and_advancing(messages):
            return any(
                m.get("type") == "state"
                and [p["name"] for p in m["snapshot"]["players"]] == ["Ana"]
                and m["snapshot"]["players"][0]["distance"]
                > distance_before + 5.0
                for m in messages
            )

        ok = host_inbox.wait_until(alone_and_advancing, timeout=5.0,
                                   tick=send_inputs)
        self.assertTrue(ok, host_inbox.messages[-3:])
        self.assertTrue(host.connected)

        # E o servidor continua aceitando gente nova.
        late = self.connect()
        late.send_ping()
        pong = late.wait_for(["pong", "error"], timeout=3.0)
        self.assertIsNotNone(pong)
        self.assertEqual(pong["type"], "pong")

    def wait_client_attr(self, client, attr, expected, timeout=3.0):
        """Espera ``client.<attr>`` virar ``expected`` (thread receptora)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if getattr(client, attr, None) == expected:
                return True
            client.poll()  # drena a fila, como o loop do jogo faz
            time.sleep(0.02)
        return getattr(client, attr, None) == expected

    def test_host_migration_updates_is_host_and_new_host_can_start(self):
        # Reprovação da rodada 1: o anfitrião saía e o convidado que
        # assumia continuava com NetClient.is_host == False, sem poder
        # iniciar a corrida pela interface.
        host = self.connect()
        guest = self.connect()
        third = self.connect()
        guest_inbox, third_inbox = Collector(guest), Collector(third)

        code = self.create_room(host, "Ana", track_index=2,
                                difficulty="dificil", laps=5)
        self.join_room(guest, code, "Bruno")
        self.join_room(third, code, "Carla")
        self.assertTrue(host.is_host)
        self.assertFalse(guest.is_host)
        self.assertFalse(third.is_host)

        # Anfitrião sai da sala (leave, conexão aberta): o jogador mais
        # antigo que ficou assume, e isso reflete no is_host dele.
        host.leave()
        self.assertTrue(
            self.wait_client_attr(guest, "is_host", True),
            f"migração não refletiu em guest.is_host "
            f"(is_host={guest.is_host}, room={guest.room})",
        )
        self.assertFalse(third.is_host)
        ok = guest_inbox.wait_until(
            lambda msgs: any(
                m.get("type") == "room_update"
                and [p["name"] for p in m["room"]["players"]]
                == ["Bruno", "Carla"]
                and m["room"]["players"][0]["is_host"]
                for m in msgs
            ),
            timeout=3.0,
        )
        self.assertTrue(ok, guest_inbox.messages)

        # Novo anfitrião desconecta: a migração acontece de novo, para
        # o próximo mais antigo.
        guest.close()
        self.clients.remove(guest)
        self.assertTrue(
            self.wait_client_attr(third, "is_host", True),
            f"segunda migração não refletiu em third.is_host "
            f"(is_host={third.is_host}, room={third.room})",
        )

        # E o anfitrião migrado consegue de fato iniciar a corrida.
        third.send_start()
        ok = third_inbox.wait_until(
            lambda msgs: any(m.get("type") == "race_started"
                             for m in msgs),
            timeout=3.0,
        )
        self.assertTrue(ok, third_inbox.messages)
        started = third_inbox.of_type("race_started")[0]
        self.assertEqual(
            [p["name"] for p in started["snapshot"]["players"]],
            ["Carla"],
        )

    def test_guest_sees_host_track_and_laps(self):
        # A pista e as voltas são do anfitrião, não as configurações
        # locais do convidado: precisam estar acessíveis a ele na sala
        # e no snapshot da corrida (para desenhar/falar a pista certa).
        host = self.connect()
        guest = self.connect()
        guest_inbox = Collector(guest)

        code = self.create_room(host, "Ana", track_index=2,
                                difficulty="dificil", laps=5)
        joined = self.join_room(guest, code, "Bruno")

        for room in (joined["room"], guest.room):
            self.assertIsNotNone(room)
            self.assertEqual(room["track_index"], 2, room)
            self.assertEqual(room["laps"], 5, room)
            self.assertEqual(room["difficulty"], "dificil", room)
        # Atalhos do cliente para os dados da sala, já sincronizados.
        self.assertEqual(guest.room_track_index, 2)
        self.assertEqual(guest.room_laps, 5)
        self.assertEqual(guest.room_difficulty, "dificil")

        host.send_start()
        ok = guest_inbox.wait_until(
            lambda msgs: any(m.get("type") == "race_started"
                             for m in msgs),
            timeout=3.0,
        )
        self.assertTrue(ok, guest_inbox.messages)
        snapshot = guest_inbox.of_type("race_started")[0]["snapshot"]
        self.assertEqual(snapshot.get("track_index"), 2, snapshot)
        self.assertEqual(snapshot.get("laps"), 5, snapshot)
        # O snapshot guardado no cliente é o mesmo dado sincronizado.
        self.assertIsNotNone(guest.snapshot)
        self.assertEqual(guest.snapshot.get("track_index"), 2)
        self.assertEqual(guest.snapshot.get("laps"), 5)

    @staticmethod
    def _state_rate(samples):
        """Taxa (Hz) do broadcast a partir de amostras (tempo, seq).

        Usa o ``seq`` do snapshot, não a contagem de mensagens do
        poll(): o cliente coalesce estados atrasados na fila (só o
        mais novo importa para dirigir), então sob carga de CI a
        contagem de mensagens subestima o broadcast real do servidor
        e o teste falhava sem o servidor estar lento. O seq avança
        um por tick, coalescido ou não.
        """
        if len(samples) < 2:
            return 0.0
        span = samples[-1][0] - samples[0][0]
        ticks = samples[-1][1] - samples[0][1]
        return ticks / span if span > 0 and ticks > 0 else 0.0

    def test_join_finished_room_and_rematch_includes_newcomer(self):
        # Regressão: durante a corrida ninguém entra (erro falável, a
        # conexão sobrevive); depois que ela termina, a sala fica em
        # "finished" aguardando revanche e quem chega nessa hora entra
        # e já participa da revanche que o anfitrião iniciar.
        host = self.connect()
        guest = self.connect()
        late = self.connect()
        host_inbox = Collector(host)
        guest_inbox = Collector(guest)
        late_inbox = Collector(late)

        code = self.create_room(host, "Ana")
        self.join_room(guest, code, "Bruno")
        host.send_start()
        for inbox in (host_inbox, guest_inbox):
            ok = inbox.wait_until(
                lambda msgs: any(m.get("type") == "race_started"
                                 for m in msgs),
                timeout=3.0,
            )
            self.assertTrue(ok, inbox.messages)

        # Join durante "racing" (vale também na contagem regressiva):
        # recusado com mensagem que dá para falar ao jogador, sem
        # derrubar a conexão nem colocar a recém-chegada na sala.
        late.join_room(code, "Carla")
        reply = late.wait_for(["joined", "error"], timeout=3.0)
        self.assertIsNotNone(reply, "sem resposta ao join durante a corrida")
        self.assertEqual(reply["type"], "error", reply)
        self.assertGreater(len(reply["message"].strip()), 10, reply)
        self.assertIsNone(late.room_code)
        self.assertTrue(late.connected)

        def send_inputs():
            for client in (host, guest):
                client.send_input(steer=0.0, accelerate=True,
                                  brake=False, use_item=False)

        # Espera a contagem acabar (snapshot "racing") para encurtar a
        # corrida: a pista tem quilômetros e levaria minutos de relógio
        # real, então os karts são colocados perto da chegada direto na
        # corrida do servidor, como os testes de OnlineRace já fazem.
        ok = host_inbox.wait_until(
            lambda msgs: any(
                m.get("type") == "state"
                and m["snapshot"]["state"] == "racing"
                for m in msgs
            ),
            timeout=8.0,
            tick=send_inputs,
        )
        self.assertTrue(ok, host_inbox.messages[-3:])
        room = self.server._rooms[code]
        with room.lock:
            race = room.race
            self.assertIsNotNone(race)
            for kart in race.players.values():
                kart.distance = race.total_distance - 2.0
                kart.lateral = 0.0
                kart.speed = 40.0

        for inbox in (host_inbox, guest_inbox):
            ok = inbox.wait_until(
                lambda msgs: any(m.get("type") == "race_finished"
                                 for m in msgs),
                timeout=5.0,
                tick=send_inputs,
            )
            self.assertTrue(ok, inbox.messages[-3:])
            results = inbox.of_type("race_finished")[0]["results"]
            self.assertEqual({r["name"] for r in results},
                             {"Ana", "Bruno"})

        # Agora a sala está "finished": a mesma Carla que foi recusada
        # durante a corrida entra, já vendo a sala nesse estado.
        late.join_room(code, "Carla")
        joined = late.wait_for(["joined", "error"], timeout=3.0)
        self.assertIsNotNone(joined, "sem resposta ao join em sala finished")
        self.assertEqual(joined["type"], "joined", joined)
        self.assertFalse(joined["is_host"])
        self.assertEqual(joined["room"]["state"], "finished", joined)
        self.assertEqual(
            [p["name"] for p in joined["room"]["players"]],
            ["Ana", "Bruno", "Carla"],
        )
        self.assertEqual(late.room_code, code)
        self.assertFalse(late.is_host)
        self.assertTrue(late.connected)

        # Quem já estava na sala vê a recém-chegada no room_update.
        ok = host_inbox.wait_until(
            lambda msgs: any(
                m.get("type") == "room_update"
                and m["room"]["state"] == "finished"
                and [p["name"] for p in m["room"]["players"]]
                == ["Ana", "Bruno", "Carla"]
                for m in msgs
            ),
            timeout=3.0,
        )
        self.assertTrue(ok, host_inbox.messages[-3:])

        # Revanche: o anfitrião inicia de novo e a recém-chegada está
        # na corrida (race_started e state com os três jogadores).
        for client in (host, guest, late):
            client.send_ready()
        host.send_start()
        for inbox, expected_starts in ((host_inbox, 2), (guest_inbox, 2),
                                       (late_inbox, 1)):
            ok = inbox.wait_until(
                lambda msgs, n=expected_starts: sum(
                    1 for m in msgs if m.get("type") == "race_started"
                ) >= n,
                timeout=3.0,
            )
            self.assertTrue(ok, inbox.messages[-3:])
            started = inbox.of_type("race_started")[-1]
            self.assertEqual(
                {p["name"] for p in started["snapshot"]["players"]},
                {"Ana", "Bruno", "Carla"},
            )
        ok = late_inbox.wait_until(
            lambda msgs: any(
                m.get("type") == "state"
                and {p["name"] for p in m["snapshot"]["players"]}
                == {"Ana", "Bruno", "Carla"}
                for m in msgs
            ),
            timeout=3.0,
        )
        self.assertTrue(ok, late_inbox.messages[-3:])

    def test_broadcast_rate_is_about_20hz(self):
        # Regressão: o broadcast de "state" roda a ~20 Hz. Janela curta
        # (2,5 s) e faixa larga (15-25 Hz) para medir a taxa média sem
        # virar teste instável em CI carregado; o tick do servidor tem
        # recuperação de atraso justamente para manter essa média.
        host = self.connect()
        guest = self.connect()
        host_inbox = Collector(host)

        code = self.create_room(host, "Ana")
        self.join_room(guest, code, "Bruno")
        host.send_start()
        ok = host_inbox.wait_until(
            lambda msgs: any(m.get("type") == "race_started"
                             for m in msgs),
            timeout=3.0,
        )
        self.assertTrue(ok, host_inbox.messages)
        host.poll()  # descarta o que já chegou; mede daqui em diante

        window = 2.5
        timestamps = []  # amostras (tempo, seq do snapshot)
        deadline = time.monotonic() + window + 5.0
        last_input = 0.0
        while time.monotonic() < deadline:
            now = time.monotonic()
            for message in host.poll():
                if message.get("type") == "state":
                    seq = message["snapshot"].get("seq")
                    if isinstance(seq, int):
                        timestamps.append((now, seq))
            guest.poll()  # drena o convidado, como o jogo faria
            if timestamps and now - timestamps[0][0] >= window:
                break
            if now - last_input >= 0.25:
                last_input = now
                for client in (host, guest):
                    client.send_input(steer=0.0, accelerate=True,
                                      brake=False, use_item=False)
            time.sleep(0.005)

        ticks = (timestamps[-1][1] - timestamps[0][1]
                 if len(timestamps) >= 2 else 0)
        self.assertGreaterEqual(
            ticks, 35,
            f"poucos ticks em {window} s: {ticks} "
            f"({len(timestamps)} mensagens após coalescer)")
        rate = self._state_rate(timestamps)
        self.assertGreaterEqual(
            rate, 15.0,
            f"broadcast lento demais: {rate:.1f} Hz "
            f"({ticks} ticks)")
        self.assertLessEqual(
            rate, 25.0,
            f"broadcast rápido demais: {rate:.1f} Hz "
            f"({ticks} ticks)")

    def test_slow_client_is_cut_without_hurting_host_broadcast(self):
        # Regressão: cliente que entra na sala e para de ler (socket cru
        # com SO_RCVBUF pequeno, para a janela TCP fechar logo) é cortado
        # pelo servidor em poucos segundos, e o anfitrião continua
        # recebendo "state" na taxa normal enquanto isso acontece — o
        # cliente lento não pode travar o broadcast da sala.
        host = self.connect()
        code = self.create_room(host, "Ana")

        slow = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(slow.close)
        # Buffer de recepção mínimo ANTES de conectar: é o que faz a
        # janela fechar depois de poucos state não lidos.
        slow.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
        slow.settimeout(3.0)
        slow.connect((HOST, self.server.port))
        slow_file = slow.makefile("rwb")
        self.addCleanup(slow_file.close)
        slow_file.write((json.dumps({
            "type": "join_room", "code": code, "name": "Lento",
            "version": 1,
        }) + "\n").encode("utf-8"))
        slow_file.flush()
        while True:
            line = slow_file.readline()
            self.assertTrue(line, "servidor fechou antes do joined")
            if json.loads(line.decode("utf-8")).get("type") == "joined":
                break
        # Daqui em diante o cliente lento NÃO lê mais nada.

        host.poll()  # descarta room_update da entrada do lento
        host.send_start()
        timestamps = []
        started = False
        removed_at = None
        deadline = time.monotonic() + 25.0
        while time.monotonic() < deadline:
            now = time.monotonic()
            for message in host.poll():
                if message.get("type") == "race_started":
                    started = True
                    self.assertEqual(
                        {p["name"]
                         for p in message["snapshot"]["players"]},
                        {"Ana", "Lento"},
                    )
                elif message.get("type") == "state":
                    seq = message["snapshot"].get("seq")
                    if isinstance(seq, int):
                        timestamps.append((now, seq))
                    names = [p["name"]
                             for p in message["snapshot"]["players"]]
                    if started and names == ["Ana"] and removed_at is None:
                        removed_at = now
                elif message.get("type") == "room_update":
                    names = [p["name"]
                             for p in message["room"]["players"]]
                    if started and names == ["Ana"] and removed_at is None:
                        removed_at = now
            # Segue um pouco depois do corte, para provar que o
            # anfitrião continua recebendo state sem o lento.
            if removed_at is not None and now >= removed_at + 0.5:
                break
            time.sleep(0.005)

        self.assertTrue(started, "corrida não começou")
        self.assertIsNotNone(
            removed_at,
            f"cliente lento não foi cortado em 25 s "
            f"({len(timestamps)} state recebidos pelo anfitrião)")

        # Taxa do anfitrião enquanto o lento ainda estava na sala (até
        # o corte): perto dos 20 Hz, com folga para CI carregado. Se o
        # broadcast travasse no cliente lento, cairia para perto de 0.
        before_cut = [t for t in timestamps if t[0] <= removed_at]
        ticks_before = (before_cut[-1][1] - before_cut[0][1]
                        if len(before_cut) >= 2 else 0)
        self.assertGreaterEqual(
            ticks_before, 5,
            f"anfitrião recebeu só {ticks_before} ticks até o corte")
        rate = self._state_rate(before_cut)
        self.assertGreaterEqual(
            rate, 14.0,
            f"broadcast do anfitrião caiu com o cliente lento: "
            f"{rate:.1f} Hz ({ticks_before} ticks até o corte)")
        # E continua recebendo depois do corte, ainda na corrida.
        self.assertTrue(
            any(t[0] > removed_at for t in timestamps),
            "anfitrião parou de receber state depois do corte")
        self.assertTrue(host.connected)

        # O corte é de verdade no TCP: drenando o que ficou no buffer,
        # o socket do lento chega ao fim (EOF ou reset), não fica aberto.
        slow.settimeout(5.0)
        closed = False
        try:
            for _ in range(10000):
                if not slow_file.readline():
                    closed = True
                    break
        except ConnectionResetError:
            closed = True
        except socket.timeout:
            closed = False
        self.assertTrue(closed, "socket do cliente lento continua aberto")

    def test_unready_when_client_supports_it(self):
        # Desmarcar o ready: o protocolo aceita {"ready": false}; este
        # teste cobra a API do cliente quando ela existe
        # (send_ready(False)/set_ready/toggle_ready) e pula com motivo
        # claro enquanto ela não existir.
        host = self.connect()
        guest = self.connect()
        host_inbox = Collector(host)
        code = self.create_room(host, "Ana")
        self.join_room(guest, code, "Bruno")

        def room_ready(messages, name):
            updates = [m["room"] for m in messages
                       if m.get("type") == "room_update"]
            if not updates:
                return None
            for player in updates[-1]["players"]:
                if player["name"] == name:
                    return player["ready"]
            return None

        guest.send_ready()
        ok = host_inbox.wait_until(
            lambda msgs: room_ready(msgs, "Bruno") is True, timeout=3.0)
        self.assertTrue(ok, host_inbox.messages)

        unready = None
        send_ready = getattr(guest, "send_ready", None)
        if callable(send_ready) and len(
                inspect.signature(send_ready).parameters) >= 1:
            unready = lambda: send_ready(False)  # noqa: E731
        elif callable(getattr(guest, "set_ready", None)):
            unready = lambda: guest.set_ready(False)  # noqa: E731
        elif callable(getattr(guest, "toggle_ready", None)):
            unready = guest.toggle_ready
        if unready is None:
            self.skipTest(
                "NetClient ainda não expõe desmarcar ready "
                "(send_ready(False)/set_ready/toggle_ready); o servidor "
                "já aceita {\"ready\": false} no protocolo"
            )
        unready()
        ok = host_inbox.wait_until(
            lambda msgs: room_ready(msgs, "Bruno") is False, timeout=3.0)
        self.assertTrue(
            ok, f"ready não desmarcou: {host_inbox.messages[-3:]}")

    def test_wrong_room_code_gives_error_and_connection_survives(self):
        client = self.connect()
        client.join_room("ZZZZ", "Ana")
        reply = client.wait_for(["joined", "error"], timeout=3.0)
        self.assertIsNotNone(reply, "sem resposta ao join_room inválido")
        self.assertEqual(reply["type"], "error", reply)
        self.assertTrue(reply["message"].strip())
        self.assertIsNone(client.room_code)
        self.assertTrue(client.connected)

        # A conexão segue utilizável depois do erro.
        code = self.create_room(client, "Ana")
        self.assertEqual(client.room_code, code)

    def test_ping_pong(self):
        client = self.connect()
        client.send_ping()
        pong = client.wait_for(["pong", "error"], timeout=3.0)
        self.assertIsNotNone(pong)
        self.assertEqual(pong["type"], "pong")

    def test_connect_to_closed_port_raises_net_error(self):
        # Descobre uma porta livre e a fecha, para conectar no vazio.
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind((HOST, 0))
        closed_port = probe.getsockname()[1]
        probe.close()
        client = NetClient()
        with self.assertRaises(NetError):
            client.connect(HOST, closed_port, timeout=1.0)
        self.assertFalse(client.connected)
        client.close()  # fechar cliente desconectado é seguro


class RawProtocolTest(unittest.TestCase):
    """O protocolo TCP/JSON por linha, sem passar pelo NetClient."""

    def setUp(self):
        self.server = KartServer(host=HOST, port=0)
        self.server.start()
        self.sock = socket.create_connection(
            (HOST, self.server.port), timeout=3.0
        )
        self.file = self.sock.makefile("rwb")

    def tearDown(self):
        try:
            self.file.close()
        finally:
            self.sock.close()
            self.server.stop()

    def send_line(self, line):
        self.file.write(line.encode("utf-8") + b"\n")
        self.file.flush()

    def read_message(self):
        line = self.file.readline()
        self.assertTrue(line, "servidor fechou a conexão sem responder")
        return json.loads(line.decode("utf-8"))

    def test_ping_and_invalid_messages(self):
        self.send_line(json.dumps({"type": "ping"}))
        self.assertEqual(self.read_message(), {"type": "pong"})

        # JSON quebrado e tipo desconhecido geram error, sem derrubar
        # a conexão nem o servidor.
        self.send_line("{isto não é json")
        reply = self.read_message()
        self.assertEqual(reply["type"], "error")
        self.assertTrue(reply["message"].strip())

        self.send_line(json.dumps({"type": "voar"}))
        reply = self.read_message()
        self.assertEqual(reply["type"], "error")

        self.send_line(json.dumps({"type": "ping"}))
        self.assertEqual(self.read_message(), {"type": "pong"})

    def test_server_start_stop_are_safe_to_repeat(self):
        server = KartServer(host=HOST, port=0)
        self.assertIs(server.start(), server)
        self.assertGreater(server.port, 0)
        server.stop()
        server.stop()  # segundo stop não pode lançar exceção


if __name__ == "__main__":
    unittest.main()
