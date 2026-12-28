"""Correção da subetapa 5A (re-julgamento): defeitos A-E.

Headless, sem pygame: física/curvas isoladas, drift travado por
entrada, casco (aviso por alvo/marcos, desvio a 30 m, segundo alvo,
alvo rodando), raio por ID e com alcance, snapshot online completo,
drift no protocolo (cliente->servidor->OnlineRace), HUD (layout e
estados), ícones/modelos dos seis itens, caixa render x física,
determinismo, tetos de entidades e mapa semântico de áudio.
"""
import hashlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kart_acessivel.race import (
    ITEMS, Kart, OnlineRace, Race, _item_weights, _step_projectiles,
    _use_item, curve_safe_speed, item_box_lateral, step_kart)
from kart_acessivel.track import Segment, Track, get_tracks


class CurvasIsoladasTest(unittest.TestCase):
    def test_segura_absoluta_desacoplada_do_teto(self):
        self.assertAlmostEqual(curve_safe_speed(0.30), 42.0)
        self.assertAlmostEqual(curve_safe_speed(0.5), 35.784, places=2)
        self.assertAlmostEqual(curve_safe_speed(0.8), 23.625)
        self.assertAlmostEqual(curve_safe_speed(0.9), 18.816, places=2)

    def test_trecho_isolado_frear_vence_nunca_frear_3s(self):
        from tools.medicao_5a import curvas_isoladas
        result = curvas_isoladas()
        frear_t, frear_boosts = result["frear"]
        nunca_t, nunca_boosts = result["nunca_frear"]
        self.assertGreaterEqual(nunca_t - frear_t, 3.0, result)
        self.assertGreaterEqual(frear_boosts, 4, result)
        self.assertEqual(nunca_boosts, 0, result)

    def test_drift_travado_por_entrada_na_curva(self):
        # Entrar voando: mesmo depois que o scrub derruba a
        # velocidade, o drift NÃO carrega nesta curva.
        track = Track("t", "", [Segment(400, 0.0), Segment(400, 0.8),
                                Segment(400, 0.0)])
        kart = Kart("P", speed=44.0)
        kart.distance = 390.0
        boosts = charges = 0
        for _ in range(60 * 14):
            events = step_kart(kart, track, 1 / 60, 0.8, True, False,
                               drift=400 <= kart.distance < 800)
            boosts += sum(1 for c, _ in events if c == "drift_boost")
            charges += sum(1 for c, _ in events if c == "drift_charge")
        self.assertEqual((boosts, charges), (0, 0))

    def test_pesos_lider_variedade_sem_casco_raio(self):
        weights = _item_weights(1, 8)
        total = sum(weights)
        shares = dict(zip(ITEMS, [w / total for w in weights]))
        # Correção 2 da 5A: casco do líder entre 5% e 10%.
        self.assertGreaterEqual(shares["casco"], 0.05)
        self.assertLessEqual(shares["casco"], 0.10)
        self.assertEqual(shares["raio"], 0.0)
        self.assertLess(shares["escudo"], 0.45)
        self.assertGreater(shares["turbo"] + shares["recuperacao"], 0.25)


class CascoTest(unittest.TestCase):
    def _launch(self, owner_dist=0.0, target_dist=30.0, speed=35.0):
        owner = Kart("Dono", distance=owner_dist, speed=speed)
        target = Kart("Alvo", distance=target_dist, speed=speed)
        owner.item = "casco"
        projectiles = []
        _use_item(owner, [], owner="Dono", karts=[owner, target],
                  projectiles=projectiles)
        return owner, target, projectiles

    def test_desvio_viavel_a_30m_com_reacao_09(self):
        # Lançamento 30 m atrás, reação de 0,9 s, depois muda de
        # lado: não pode acertar.
        owner, target, projectiles = self._launch()
        owners = {"Dono": owner}
        hit = False
        for step in range(60 * 4):
            if step >= 54:  # 0,9 s de reação
                target.lateral = min(0.9, target.lateral + 1.3 / 60)
            owner.distance += owner.speed / 60
            target.distance += target.speed / 60
            events = _step_projectiles(projectiles, [owner, target],
                                       owners, 1 / 60)
            hit = hit or any(c == "spin" for _k, c, _d in events)
            if not projectiles:
                break
        self.assertFalse(hit)

    def test_sem_desvio_acerta_e_avisa_em_marcos(self):
        owner, target, projectiles = self._launch(target_dist=70.0)
        owners = {"Dono": owner}
        marks, hit = [], False
        for _ in range(60 * 6):
            owner.distance += owner.speed / 60
            target.distance += target.speed / 60
            for kart, code, data in _step_projectiles(
                    projectiles, [owner, target], owners, 1 / 60):
                if code == "casco_incoming" and kart is target:
                    marks.append(data["mark"])
                if code == "spin":
                    hit = True
            if not projectiles:
                break
        self.assertTrue(hit)
        self.assertEqual(marks, [55.0, 35.0, 18.0])

    def test_sem_alarme_fora_da_linha_e_segundo_alvo_avisado(self):
        owner = Kart("Dono", distance=0.0, speed=35.0)
        fora = Kart("Fora", distance=45.0, lateral=0.9, speed=35.0)
        segundo = Kart("Segundo", distance=95.0, lateral=0.0,
                       speed=35.0)
        owner.item = "casco"
        projectiles = []
        _use_item(owner, [], owner="Dono",
                  karts=[owner, fora, segundo],
                  projectiles=projectiles)
        owners = {"Dono": owner}
        avisados = []
        for _ in range(60 * 8):
            for kart in (owner, fora, segundo):
                kart.distance += kart.speed / 60
            for kart, code, _d in _step_projectiles(
                    projectiles, [owner, fora, segundo], owners, 1 / 60):
                if code == "casco_incoming":
                    avisados.append(kart.name)
            if not projectiles:
                break
        self.assertNotIn("Fora", avisados)
        self.assertIn("Segundo", avisados)

    def test_alvo_rodando_evento_ao_dono(self):
        owner, target, projectiles = self._launch(target_dist=20.0)
        target.spin_time = 1.0
        owners = {"Dono": owner}
        codes = []
        # Correção 5: fechamento próximo mais gentil
        # (0,4+0,24*gap) -- o acerto a 20 m leva ~3,6 s, não
        # mais <3 s; a janela do teste acompanha o desenho.
        for _ in range(60 * 6):
            owner.distance += owner.speed / 60
            target.distance += target.speed / 60
            codes += [(k.name, c) for k, c, _d in _step_projectiles(
                projectiles, [owner, target], owners, 1 / 60)]
            if not projectiles:
                break
        self.assertIn(("Dono", "casco_no_effect"), codes)


class RaioTest(unittest.TestCase):
    def test_raio_por_id_nomes_duplicados_e_alcance(self):
        race = OnlineRace(get_tracks()[0], laps=2, seed=1)
        race.add_player("p1", "Ana")
        race.add_player("p2", "Ana")
        race.add_player("p3", "Bia")
        race.start()
        for _ in range(200):
            race.update(0.05, {})
            if race.state == "racing":
                break
        ana1, ana2, bia = (race.players["p1"], race.players["p2"],
                           race.players["p3"])
        ana1.distance, ana2.distance, bia.distance = 0.0, 100.0, 900.0
        ana1.item = "raio"
        result = race.update(1 / 60, {"p1": {"use_item": True,
                                             "accelerate": True}})
        self.assertGreater(ana2.slow_time, 0)
        self.assertEqual(bia.slow_time, 0.0)  # fora do alcance 260 m
        self.assertIn("raio_hit", [c for c, _ in result["p2"]])
        self.assertNotIn("raio_hit", [c for c, _ in result["p3"]])
        self.assertNotIn("raio_hit", [c for c, _ in result["p1"]])


class OnlineTest(unittest.TestCase):
    def test_snapshot_completo_round_trip(self):
        race = OnlineRace(get_tracks()[0], laps=2, seed=1)
        race.add_player("p1", "Ana")
        race.add_player("p2", "Bia")
        race.start()
        kart = race.players["p1"]
        kart.boost_time, kart.boost_factor = 1.0, 1.22
        kart.boost_source = "drift"
        kart.drifting, kart.drift_charge, kart.drift_tier = True, 1.2, 1
        kart.slipstream_factor, kart.slide = 1.05, 0.3
        kart.item = "casco"
        race._pools.append(type("P", (), {"distance": 10.0,
                                          "lateral": 0.1,
                                          "owner": "p1"})())
        snap = json.loads(json.dumps(race.snapshot()))
        me = next(p for p in snap["players"] if p["id"] == "p1")
        for field in ("boost_factor", "boost_source", "drifting",
                      "drift_charge", "drift_tier", "slipstream_factor",
                      "slipstream_time", "slide", "shield_time",
                      "grip_time", "slow_time", "item"):
            self.assertIn(field, me)
        self.assertEqual(me["boost_source"], "drift")
        self.assertEqual(snap["pools"][0]["owner"], "p1")

    def test_drift_atravessa_protocolo(self):
        # Comportamento (correção 2): cliente monta o campo,
        # servidor limpa sem descartar, OnlineRace recebe e o
        # kart carrega drift -- nada de inspect.getsource.
        import collections
        import threading
        from kart_acessivel import net_client, server
        client = net_client.NetClient.__new__(net_client.NetClient)
        client._input_seq = 0
        sent = []
        client._send = sent.append
        self.assertTrue(client.send_input(
            0.5, True, False, False, drift=True))
        self.assertIs(sent[-1]["drift"], True)
        # Servidor: limpa tipos sem descartar o campo.
        srv = server.KartServer.__new__(server.KartServer)
        room = type("Room", (), {"lock": threading.Lock()})()
        fake = type("Client", (), {})()
        fake.room = room
        fake.role = "player"
        fake.input_times = collections.deque()
        fake.last_input_seq = None
        fake.input = dict(server._NEUTRAL_INPUT)
        fake.last_input_at = 0.0
        srv._on_input(fake, {"seq": 1, "steer": 0.5,
                             "accelerate": True, "drift": True})
        self.assertIs(fake.input["drift"], True)
        srv._on_input(fake, {"seq": 2, "steer": 0.0,
                             "drift": "lixo"})
        self.assertIs(fake.input["drift"], False)
        self.assertFalse(server._NEUTRAL_INPUT["drift"])
        race = OnlineRace(get_tracks()[0], laps=2, seed=1)
        race.add_player("p1", "Ana")
        race.start()
        for _ in range(200):
            race.update(0.05, {})
            if race.state == "racing":
                break
        kart = race.players["p1"]
        # Curva forte do Vale (0,65 a partir de 500 m), na segura.
        kart.distance, kart.speed = 520.0, curve_safe_speed(0.65)
        for _ in range(90):
            race.update(1 / 60, {"p1": {"steer": 0.65,
                                        "accelerate": True,
                                        "drift": True}})
        self.assertGreater(kart.drift_charge, 0.5)


class IntegracaoDoisClientesTest(unittest.TestCase):
    """Dois clientes reais (socket) com o mesmo nome: snapshot
    completo atravessa o protocolo e o input com drift é aceito."""

    def test_snapshot_e_drift_no_socket(self):
        import time
        from kart_acessivel.net_client import NetClient
        from kart_acessivel.server import KartServer
        server = KartServer(host="127.0.0.1", port=0)
        server.start()
        clients = []
        try:
            host, guest = NetClient(), NetClient()
            clients = [host, guest]
            host.connect("127.0.0.1", server.port, timeout=2.0)
            guest.connect("127.0.0.1", server.port, timeout=2.0)
            host.create_room("Ana", track_index=0,
                             difficulty="normal", laps=1)
            created = host.wait_for(["room_created", "error"],
                                    timeout=3.0)
            self.assertEqual(created["type"], "room_created")
            guest.join_room(created["code"], "Ana")  # mesmo nome
            joined = guest.wait_for(["joined", "error"], timeout=3.0)
            self.assertEqual(joined["type"], "joined")
            self.assertNotEqual(host.player_id, guest.player_id)
            host.send_ready()
            guest.send_ready()
            host.send_start()
            deadline = time.monotonic() + 10.0
            snapshot = None
            while time.monotonic() < deadline:
                for client in clients:
                    client.send_input(steer=0.2, accelerate=True,
                                      brake=False, use_item=False,
                                      drift=True)
                    client.poll()
                snapshot = host.snapshot
                if snapshot and snapshot.get("state") == "racing":
                    players = snapshot["players"]
                    if all(p["distance"] > 5.0 for p in players):
                        break
                time.sleep(0.05)
            self.assertIsNotNone(snapshot)
            self.assertEqual(len(snapshot["players"]), 2)
            for player in snapshot["players"]:
                for field in ("boost_factor", "boost_source",
                              "drifting", "drift_charge",
                              "slipstream_factor", "slide"):
                    self.assertIn(field, player)
            self.assertIn("pools", snapshot)
            self.assertIn("projectiles", snapshot)
        finally:
            for client in clients:
                client.close()
            server.stop()


class DeterminismoETetosTest(unittest.TestCase):
    def _hash_corrida(self, seed):
        race = Race(get_tracks()[0], difficulty="normal", laps=1,
                    num_opponents=7, seed=seed)
        for step in range(60 * 60):
            race.update(1 / 60, steer=0.3 if step % 120 < 60 else -0.3,
                        accelerate=True, drift=step % 300 > 200,
                        use_item=step % 900 == 0)
        state = [(k.name, round(k.distance, 6), round(k.lateral, 6),
                  round(k.speed, 6), k.item)
                 for k in [race.player] + race.opponents]
        return hashlib.sha256(repr(state).encode()).hexdigest()

    def test_mesma_seed_mesmo_hash(self):
        self.assertEqual(self._hash_corrida(42), self._hash_corrida(42))
        self.assertNotEqual(self._hash_corrida(42),
                            self._hash_corrida(43))

    def test_tetos_de_entidades(self):
        kart = Kart("P", distance=1000.0)
        pools, projectiles = [], []
        for _ in range(200):
            kart.item = "oleo"
            _use_item(kart, pools, owner="P")
            kart.item = "casco"
            _use_item(kart, pools, owner="P", projectiles=projectiles)
        self.assertLessEqual(len(pools), 64)
        self.assertLessEqual(len(projectiles), 32)


class HudTest(unittest.TestCase):
    def _game(self):
        from kart_acessivel import game as gm
        game = gm.Game.__new__(gm.Game)
        game.ui_scale = 1.0
        return game

    def test_layout_seis_itens_sem_sobreposicao(self):
        game = self._game()
        for item in ITEMS:
            layout = game._hud_item_layout({"item": item})
            panel, name, key = (layout["panel"], layout["name"],
                                layout["keycap"])
            self.assertLessEqual(name[0] + name[2],
                                 panel[0] + panel[2] - 8, item)
            self.assertGreaterEqual(key[1], name[1] + name[3], item)
            self.assertLessEqual(key[1] + key[3],
                                 panel[1] + panel[3], item)

    def test_estados_e_rotulo_por_origem(self):
        from kart_acessivel import game as gm
        view = {"item": None, "shield": 1, "boost": 1,
                "boost_source": "drift", "grip": 1, "slow": 1,
                "slipstream": True, "drifting": True, "drift_tier": 2}
        texts = [t for t, _c in gm.Game._hud_status_lines(view)]
        # Rótulos curtos da correção 2 (cabem na fonte real).
        for expected in ("ESCUDO", "DRIFT",
                         "ADERÊNCIA", "RAIO: LENTO",
                         "VÁCUO", "DRIFT NÍVEL 2"):
            self.assertIn(expected, texts)
        self.assertNotIn("TURBO", texts)
        view["boost_source"] = "turbo"
        texts = [t for t, _c in gm.Game._hud_status_lines(view)]
        self.assertIn("TURBO", texts)

    def test_tab_fala_escudo(self):
        # Captura a fala real do Tab (comportamento).
        from kart_acessivel import game as gm
        game = gm.Game.__new__(gm.Game)
        spoken = []
        game.speak = lambda text, **kw: spoken.append(text)
        game._current_player_state = lambda: (1, 1, 30.0, "escudo")
        game._race_total_laps = lambda: 3
        game._total_karts = lambda: 8
        game._race_view = lambda: {
            "time": 65.0, "distance": 100.0,
            "total_distance": 3000.0, "opponents": [],
            "shield": 3.0, "boost": 0.0, "item": "escudo"}
        game._speak_status()
        self.assertTrue(spoken)
        self.assertIn("escudo ativo", spoken[-1])


class GraficoTest(unittest.TestCase):
    def test_modelos_seis_itens_distintos_e_lod_casco(self):
        from kart_acessivel.models3d import build_item
        signatures = set()
        for item in ITEMS:
            model = build_item(item, lod=0)
            faces = sum(len(p.faces) for p in model.parts.values())
            colors = tuple(sorted({c for p in model.parts.values()
                                   for c in p.colors}))
            signatures.add((faces, colors))
            self.assertGreater(faces, 50, item)
        self.assertEqual(len(signatures), len(ITEMS))
        near = sum(len(p.faces)
                   for p in build_item("casco", lod=0).parts.values())
        far = sum(len(p.faces)
                  for p in build_item("casco", lod=2).parts.values())
        self.assertLess(far, near * 0.65, (near, far))

    def test_caixa_render_na_lateral_da_fisica(self):
        # Batch real: centros das caixas desenhadas caem na
        # lateral da física (comportamento, sem getsource).
        from kart_acessivel import render3d
        from kart_acessivel.track import get_tracks
        renderer = render3d.Renderer3D()
        track = get_tracks()[0]
        centerline = render3d._Centerline(
            track, 300.0, [float(x) for x in range(-20, 201, 10)])
        camera = render3d.Camera.look_at(
            (0.0, 3.0, -8.0), (0.0, 1.0, 30.0), (1024, 720))
        batch = render3d._FaceBatch(camera, (1024, 720),
                                    (20, 30, 60), 200.0)
        centers = renderer._add_item_boxes(
            batch, centerline, now=0.0, reduce_motion=True)
        self.assertTrue(centers)
        self.assertGreater(len(batch.faces), 0)
        # Primeira caixa a 400 m: centro desenhado = frame na
        # lateral da física da caixa 1 (bob zerado).
        frame = centerline.frame_at(100.0)  # caixa a 400 m
        expected = frame.point(
            item_box_lateral(1) * render3d.ROAD_HALF_WIDTH, 0.66)
        for got, want in zip(centers[0], expected):
            self.assertAlmostEqual(got, want, places=5)
        for index in range(1, 11):
            self.assertEqual(render3d._item_box_lateral(index),
                             item_box_lateral(index))

    def test_icones_fallback_seis_itens(self):
        # Pygame falso registrando chamadas: cada item desenha
        # formas distintas (comportamento, sem getsource).
        from kart_acessivel import game as gm
        calls = []

        class FakeDraw:
            def __getattr__(self, name):
                def record(*args, **kwargs):
                    calls.append((name, args[1:]))
                return record

        fake_pygame = type("FakePygame", (), {"draw": FakeDraw()})()
        game = gm.Game.__new__(gm.Game)
        game.screen = object()
        original = gm.pygame
        gm.pygame = fake_pygame
        try:
            signatures = {}
            for item in ITEMS:
                calls.clear()
                game._draw_item_icon_fallback(item, 100, 100, 80)
                self.assertTrue(calls, item)
                signatures[item] = repr(calls)
        finally:
            gm.pygame = original
        self.assertEqual(len(set(signatures.values())), len(ITEMS))


class AudioTest(unittest.TestCase):
    def test_mapa_semantico_sem_reuso_fora_dele(self):
        from kart_acessivel import audio, game as gm
        for name in ("casco_incoming", "drift_charge2",
                     "drift_charging", "drift_lost", "drift_fail",
                     "slipstream_boost"):
            self.assertIn(name, audio.SOUND_FILES)
            self.assertIn(name, audio.SOUND_SEMANTIC_MAP)
            path = os.path.join(os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))),
                "assets", "audio", audio.SOUND_FILES[name])
            self.assertTrue(os.path.exists(path), path)
        # Handler real: eventos tocam os sons semânticos certos.
        game = gm.Game.__new__(gm.Game)
        played = []
        game.play = lambda name, **kw: played.append(name)
        game.play_positional = (
            lambda name, *a, **kw: played.append(name))
        game.speak_throttled = lambda *a, **kw: None
        # Contrato da correção 10: speak devolve True se a
        # fala foi audível (o som do casco amarra nisso).
        game.speak = lambda *a, **kw: True
        game.accessibility_enabled = True
        game._race_total_laps = lambda: 3
        game._total_karts = lambda: 8
        game._race_view = lambda: {"lateral": 0.0}
        game._handle_race_event((
            "casco_incoming",
            {"distance": 40.0, "lateral": -0.4, "mark": 55.0,
             "time_to_hit": 2.0, "side": "esquerda"}))
        game._handle_race_event(("slipstream_boost", {}))
        game._handle_race_event(("drift_lost", {}))
        game._handle_race_event((
            "opponent_item",
            {"name": "Rival", "item": "turbo",
             "distance": 30.0, "lateral": 0.2}))
        self.assertIn("casco_incoming", played)
        self.assertIn("slipstream_boost", played)
        self.assertIn("drift_lost", played)
        # Identidade de oponente: tom grave, não o turbo próprio.
        self.assertIn("opponent_turbo", played)
        # Prioridade do drift abaixo do bip de curva.
        self.assertLess(audio.SOUND_PRIORITY["drift_charge"],
                        audio.SOUND_PRIORITY["curve"])
        # Postos urgentes de fala do casco/raio.
        self.assertGreaterEqual(
            gm.Game._URGENT_RANKS["casco_incoming"], 70)
        self.assertGreaterEqual(gm.Game._URGENT_RANKS["raio_hit"], 70)


if __name__ == "__main__":
    unittest.main()
