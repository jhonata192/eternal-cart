"""Correção 6 da subetapa 5A: teste comportamental por defeito.

A gameplay: scrub saturado em curva mais forte (Farol), topo do
normal mais forte sem mexer meio/fundo, raio do 4º em diante
(líder/2º/3º zero, último 17,5%; o doc antigo errava 17%,
o peso real da correção 5 era 13,6%).
B fronteira/escala: tetos físicos (32/31/64/64/64), strings
truncadas, cache de cor com chave truncada, race_total_laps sem
reconstruir view, player_finished/finished seguros, sync_lobby
hostil, net latência/textos, handle_line com JSON profundo
(thread viva), render clamp/rect/nome/countdown/track_index.
C fila/casco/cama: casco interrompe repeat/menu falando
(<=0,6 s da chegada, relógio falso); segundo/terceiro casco
fundem mantendo a fuga do mais próximo; fuga em curva prefere
dentro e não sai da pista (volante moderado e cheio); casco
contra alvo acelerando ameaça sem inevitável perto/freando;
cama do opponent_pass com gate/intervalos/cooldown novos.
Headless; similaridade/presença pula fora do job do CI.
"""
import os
import random
import shutil
import sys
import time
import types
import unittest
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIANT = 10 ** 400
HUGE = "x" * 100000


def _game():
    from kart_acessivel import game as gm
    from kart_acessivel.track import get_tracks
    game = gm.Game.__new__(gm.Game)
    game.settings = types.SimpleNamespace(laps=2, speech_rate=180)
    game.state = gm.ST_ONLINE_RACE
    game.accessibility_enabled = True
    game.tracks = get_tracks()
    game.selected_track_index = 0
    game._lobby_track_index = 0
    game._lobby_laps = 2
    game._online_snapshot = None
    game.net = types.SimpleNamespace(player_id="eu", results=None,
                                     room_code=None)
    game.race = None
    game._track_announced_at = 0.0
    game._items_announced = set()
    game._last_position = None
    game._online_last_position = None
    game._online_last_lap = None
    game._online_last_countdown = None
    game._countdown_value = None
    game._lobby_state = {}
    game._lobby_players = []
    game._lobby_confirmed = False
    game._my_ready = False
    game._was_host = False
    game._lobby_announced_code = None
    game.spoken = []
    game.played = []
    game.speak = lambda text, **kw: game.spoken.append(str(text))
    game.speak_throttled = (
        lambda key, text, interval, **kw: game.spoken.append(str(text)))
    game.play = lambda name, **kw: game.played.append(name)
    game.play_positional = (
        lambda name, *a, **kw: game.played.append(name))
    game._engine_update = lambda *a, **kw: None
    game._update_positional_audio = lambda: None
    return game


class GameplayAlavancasTest(unittest.TestCase):
    def test_slide_saturado_curva_mais_lento_moderado_intacto(self):
        from kart_acessivel.race import Kart, step_kart
        from kart_acessivel.track import Segment, Track

        def slide_after(curve, slide):
            track = Track("t", "", [Segment(3000, curve)])
            kart = Kart(name="X", distance=500.0, speed=20.0,
                        slide=slide, is_player=True)
            step_kart(kart, track, 1.0, 0.0, True, False)
            return kart.slide
        # Saturado em curva recupera bem mais devagar que na reta
        # (fator 0,19 contra 0,42); moderado sem subsídio/punição.
        self.assertGreater(slide_after(0.8, 0.9),
                           slide_after(0.0, 0.9) + 0.03)
        self.assertAlmostEqual(slide_after(0.8, 0.5),
                               slide_after(0.0, 0.5), places=6)

    def test_topo_normal_mais_forte_meio_fundo_intactos(self):
        from kart_acessivel.race import _DIFFICULTY_SKILLS
        normal = _DIFFICULTY_SKILLS["normal"]
        self.assertEqual(normal[:2], (0.64, 0.71))  # fundo intacto
        self.assertLess(normal[2], 0.78)   # meio recua um fio
        self.assertLess(normal[3], 0.83)   # (compensa pódio novato)
        self.assertGreater(normal[-1], 0.98)
        self.assertGreater(normal[-2], 0.955)
        self.assertLessEqual(normal[-1], 1.0)

    def test_raio_quarto_em_diante_ultimo_175(self):
        from kart_acessivel.race import ITEMS, _item_weights
        idx = ITEMS.index("raio")
        probs = []
        for position in range(1, 9):
            weights = _item_weights(position, 8)
            probs.append(weights[idx] / sum(weights))
        self.assertEqual(probs[:3], [0.0, 0.0, 0.0])
        self.assertGreater(probs[3], 0.06)   # 4º ~7,6%
        self.assertLess(probs[3], 0.09)
        self.assertAlmostEqual(probs[7], 0.175, places=2)


class FronteiraEscalaTest(unittest.TestCase):
    def test_snapshot_gigante_tetos_e_tempo(self):
        game = _game()
        players = [{"id": "eu", "name": HUGE, "distance": 0.0,
                    "boost_source": HUGE, "item": "casco"}]
        players += [{"id": HUGE + str(i), "name": HUGE,
                     "distance": float(i), "speed": 1e308,
                     "boost_source": HUGE, "lap": GIANT}
                    for i in range(5000)]
        game._online_snapshot = {
            "state": HUGE, "players": players, "you": {"id": "eu"},
            "pools": [{"distance": 1e308, "lateral": 9,
                       "owner": HUGE}] * 5000,
            "projectiles": [{"distance": -1e308, "owner": HUGE}] * 5000,
            "events": [("position", {"position": 2})] * 5000,
            "laps": GIANT, "time": 1e308, "countdown": GIANT}
        start = time.perf_counter()
        view = game._race_view()
        game._apply_snapshot(game._online_snapshot)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 1.0, elapsed)
        self.assertLessEqual(len(view["opponents"]), 31)
        self.assertLessEqual(len(view["pools"]), 64)
        self.assertLessEqual(len(view["projectiles"]), 64)
        self.assertEqual(view["race_state"], "racing")
        self.assertEqual(view["boost_source"], "")
        for opponent in view["opponents"]:
            self.assertLessEqual(len(opponent["name"]), 40)
            self.assertLessEqual(len(str(opponent["id"])), 64)
            self.assertEqual(opponent["boost_source"], "")
        self.assertLessEqual(len(game.spoken), 64)

    def test_race_total_laps_sem_reconstruir_view(self):
        game = _game()
        game._online_snapshot = {"laps": 7, "players": []}
        game._race_view = lambda: (_ for _ in ()).throw(
            AssertionError("view reconstruída por evento"))
        self.assertEqual(game._race_total_laps(), 7)
        game._online_snapshot = {"laps": GIANT}
        self.assertEqual(game._race_total_laps(), 10)

    def test_player_finished_e_finished_hostis(self):
        game = _game()
        for data in ({"name": ["x"], "position": {"a": 1}, "id": 2},
                     {"name": HUGE, "position": GIANT, "id": HUGE},
                     {"name": "Ana", "position": "dois", "id": 2}):
            game.spoken.clear()
            game._handle_race_event(("player_finished", data))
            for text in game.spoken:
                self.assertLess(len(text), 120)
                self.assertNotIn("[", text)
        game.spoken.clear()
        game._handle_race_event(
            ("player_finished",
             {"name": "Ana", "position": 2, "id": 9}))
        self.assertIn("Ana terminou em 2º", game.spoken[0])
        game._handle_race_event(("finished", {"position": GIANT}))
        game._handle_race_event(("finished", {"position": ["x"]}))

    def test_sync_lobby_hostil(self):
        game = _game()
        game.play = lambda *a, **kw: None
        room = {"track_index": GIANT, "laps": GIANT,
                "players": [{"id": HUGE + str(i), "name": HUGE,
                             "ready": True, "is_host": i == 0}
                            for i in range(5000)]}
        start = time.perf_counter()
        game._sync_lobby(room)
        self.assertLess(time.perf_counter() - start, 1.0)
        self.assertLessEqual(len(game._lobby_state), 32)
        self.assertEqual(game._lobby_laps, 10)
        for entry in game._lobby_state.values():
            self.assertLessEqual(len(entry["name"]), 40)
            self.assertLessEqual(len(entry["id"]), 64)
        # players de tipo errado / nome não-string não levantam.
        game._sync_lobby({"players": 123, "laps": "duas"})
        game._sync_lobby({"players": [{"id": ["x"], "name": 123},
                                      None, HUGE]})
        text = game._lobby_track_laps_text()
        self.assertIn("10 voltas", text)

    def test_cache_cor_chave_truncada(self):
        game = _game()
        index = game._stable_color_index(HUGE, HUGE)
        self.assertIsInstance(index, int)
        for key in game._stable_color_by_key:
            self.assertLessEqual(len(key), 64)

    def test_render_clamp_rect_nome_countdown_track(self):
        from kart_acessivel.render3d import (
            _hud_panel_zone, _normalize_view, _valid_rect)
        self.assertEqual(_valid_rect([1e308, -1e308, 1e308, 10]),
                         (8192.0, -4096.0, 4096.0, 10.0))
        zone = _hud_panel_zone(1024, 720, {},
                               hud_panel_rect=(1e308, 0, 1e308, 1e308))
        self.assertLessEqual(zone[2], 1024)
        self.assertLessEqual(zone[3], 720)
        state = _normalize_view(
            {"distance": 1e308, "time": 1e308, "countdown": GIANT,
             "track_index": GIANT, "race_state": HUGE,
             "name": HUGE, "boost_source": HUGE, "shield": 1e308,
             "opponents": [{"name": HUGE, "distance": 1e308,
                            "shield": 1e308}] * 5000,
             "pools": [{"distance": 1e308}] * 5000,
             "projectiles": [{"distance": -1e308}] * 5000},
            None, None, GIANT, 1)
        self.assertLessEqual(len(state["opponents"]), 31)
        self.assertLessEqual(len(state["pools"]), 64)
        self.assertLessEqual(len(state["projectiles"]), 64)
        self.assertLessEqual(state["player"]["distance"], 100000.0)
        self.assertLessEqual(state["time"], 100000.0)
        self.assertLessEqual(state["countdown"], 99)
        self.assertLessEqual(state["track_index"], 99)
        self.assertLessEqual(len(state["player"]["name"]), 40)
        self.assertEqual(state["player"]["boost_source"], "")
        self.assertLessEqual(state["player"]["shield"], 10.0)
        self.assertEqual(state["race_state"], "racing")

    def test_net_latencia_textos_e_json_profundo(self):
        from kart_acessivel.net_client import NetClient
        client = NetClient.__new__(NetClient)
        client._generation = 0
        client._queue = __import__("collections").deque()
        client._condition = __import__("threading").Condition()
        client._last_snapshot_seq = None
        client._last_state_at = 0.0
        client._last_ping_at = 1e18
        client._socket = None
        client.room_track_index = None
        client.room_laps = None
        client.room_difficulty = None
        client.server_version = 1
        client.reconnecting = False
        client.latency_ms = None
        client.jitter_ms = None
        client._unanswered_ping_at = None
        client.player_id = None
        client.room_code = None
        client.is_host = False
        client.results = None
        client.snapshot = None
        client.room = None
        client.last_error = ""
        # JSON profundo: ignorado, próxima linha viva.
        deep = ("[" * 5000 + "]" * 5000).encode()
        client._handle_line(deep)
        client._handle_line(
            b'{"type": "pong", "t": -1000000000}')
        self.assertIsNotNone(client.latency_ms)
        self.assertLessEqual(client.latency_ms, 10000.0)
        client._handle_line(
            ('{"type": "error", "message": "' + HUGE + '"}').encode())
        self.assertLessEqual(len(client.last_error), 200)
        snap = {"players": [{}] * 5000, "events": [{}] * 5000,
                "laps": GIANT, "track_index": GIANT}
        import json as _json
        client.player_id = "eu"
        client._handle_line(_json.dumps(
            {"type": "state", "snapshot": snap}).encode())
        self.assertLessEqual(len(client.snapshot["players"]), 32)
        self.assertLessEqual(len(client.snapshot["events"]), 64)
        self.assertLessEqual(client.room_laps, 10)

    def test_server_json_profundo_thread_viva(self):
        from kart_acessivel.server import KartServer
        server = KartServer.__new__(KartServer)
        server.room_idle_timeout = 60
        server.race_timeout = 60
        sent = []

        class Client:
            alive = True
            flush_closing = False

            def send_error(self, message, code=None):
                sent.append(message)

            def send(self, message):
                sent.append(message)

            def send_and_close(self, message):
                sent.append(message)
        client = Client()
        deep = ("[" * 5000 + "]" * 5000).encode()
        server._handle_line(client, deep)  # não levanta
        self.assertTrue(sent)
        sent.clear()
        server._handle_line(client, b'{"type": "hello", "version": 1}')
        self.assertTrue(sent)
        self.assertEqual(sent[0]["type"], "hello_ack")

    def test_fuzz_escala_hostil(self):
        rng = random.Random(20261228)
        values = [None, True, 0, GIANT, 1e308, HUGE, [HUGE] * 50,
                  {"x": HUGE}, float("inf"), float("nan")]
        game = _game()
        start = time.perf_counter()
        for _ in range(60):
            snapshot = {"state": rng.choice(values),
                        "players": [{"id": rng.choice(values),
                                     "name": rng.choice(values),
                                     "distance": rng.choice(values),
                                     "boost_source": rng.choice(values)}
                                    for _ in range(40)],
                        "pools": [{"distance": rng.choice(values)}]
                        * 80,
                        "projectiles": [{}] * 80,
                        "events": [("position",
                                    {"position": rng.choice(values)})]
                        * 80,
                        "laps": rng.choice(values)}
            game._online_snapshot = snapshot
            view = game._race_view()
            self.assertLessEqual(len(view["opponents"]), 31)
            game._apply_snapshot(snapshot)
            game._sync_lobby({"players": snapshot["players"],
                              "laps": rng.choice(values)})
        self.assertLess(time.perf_counter() - start, 5.0)


def _speech_game(clock, spoken):
    from kart_acessivel import game as gm

    class Speech:
        available = True

        def speak(self, text, interrupt=False, force=False,
                  priority=None, key=None, ttl=None):
            spoken.append((clock[0] - 1000.0, text))

    game = gm.Game.__new__(gm.Game)
    game.accessibility_enabled = True
    game.state = "race"
    game.speech = Speech()
    game._speech_pending = None
    game._speech_busy_until = 0.0
    game._speech_floor_until = 0.0
    game._speech_current_rank = 0
    game._speech_started_at = 0.0
    game._speech_current_key = None
    game._speech_last_by_key = {}
    game.settings = types.SimpleNamespace(speech_rate=180)
    return game


class FilaCascoTest(unittest.TestCase):
    def _run(self, fn):
        from kart_acessivel import game as gm
        clock = [1000.0]
        spoken = []
        game = _speech_game(clock, spoken)
        original = gm.time
        gm.time = types.SimpleNamespace(monotonic=lambda: clock[0])
        try:
            fn(game, clock, spoken)
        finally:
            gm.time = original
        return spoken

    def test_casco_interrompe_repeat_e_menu_falando(self):
        for key, force in (("repeat", True), ("menu", False),
                           ("status", False)):
            def scenario(game, clock, spoken, key=key, force=force):
                game.speak("Texto longo de consulta do jogador "
                           "que demora para terminar de falar.",
                           priority="urgent", key=key, force=force)
                clock[0] += 0.1
                arrival = clock[0]
                game.speak("Fuja para a esquerda! Casco atrás!",
                           priority="urgent", key="casco_incoming")
                for at in (0.3, 0.55, 0.6, 0.7, 1.0):
                    clock[0] = arrival + at
                    game._flush_pending_speech()
                casco = [at for at, text in spoken
                         if "Casco atrás" in text]
                self.assertTrue(casco, (key, spoken))
                self.assertLessEqual(casco[0] - (arrival - 1000.0),
                                     0.6, (key, spoken))
            self._run(scenario)

    def test_segundo_e_terceiro_casco_sem_flip(self):
        def scenario(game, clock, spoken):
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=1)
            clock[0] += 0.2
            game.speak("Fuja para a direita! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=2)
            clock[0] += 0.2
            game.speak("Fuja para a direita agora! Casco colado!",
                       priority="urgent", key="casco_incoming",
                       casco_id=3)
            texts = [text for _at, text in spoken]
            self.assertIn("Dois cascos atrás! Fuja para a esquerda",
                          texts[1])
            self.assertIn("Três cascos atrás! Fuja para a esquerda",
                          texts[2])
            self.assertNotIn("direita", texts[1] + texts[2])
        self._run(scenario)

    def test_segundo_casco_pendente_conta(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=1)
            clock[0] += 0.1
            game.speak("Fuja para a direita! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=2)
            clock[0] += 0.1
            game.speak("Fuja para a direita! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=3)
            for at in (0.6, 1.0, 2.0):
                clock[0] = 1000.0 + at
                game._flush_pending_speech()
            texts = " ".join(text for _at, text in spoken)
            self.assertIn("Três cascos", texts)
            self.assertIn("esquerda", texts)
            self.assertNotIn("Fuja para a direita", texts)
        self._run(scenario)


def _sim_casco(gap, target_speed=35.0, dodge=True, reaction=1.2,
               target_lateral=0.0, owner_lateral=0.0, curve=0.0,
               accel_to=None, brake=False, steer_gain=1.0,
               owner_speed=None):
    """Casco real; alvo segue escape_side após a reação.

    accel_to: alvo acelera (perfil do motor) até essa velocidade.
    Sem accel_to, velocidade constante (exceto freada -28).
    """
    from kart_acessivel.race import Kart, _step_projectiles, _use_item
    from kart_acessivel.race import step_kart
    from kart_acessivel.track import Segment, Track
    track = Track("t", "", [Segment(8000, curve)])
    owner = Kart("D", distance=0.0,
                 speed=owner_speed or target_speed + 9.0,
                 item="casco", lateral=owner_lateral)
    target = Kart("A", distance=gap, speed=target_speed,
                  lateral=target_lateral, is_player=True)
    projs = []
    _use_item(owner, [], owner="D", karts=[owner, target],
              projectiles=projs)
    warnings = []
    escape = None
    max_lateral = abs(target_lateral)
    speed_state = target_speed
    for i in range(60 * 14):
        t = i / 60
        steer = 0.0
        if dodge and t >= reaction and escape:
            if escape * target.lateral < 0.85:
                steer = float(escape) * steer_gain
        previous_distance = target.distance
        target.speed = speed_state
        braking = brake and t < reaction
        step_kart(target, track, 1 / 60, steer,
                  accelerate=not braking, brake=braking)
        if braking:
            speed_state = max(0.0, speed_state - 28.0 / 60)
        elif accel_to is not None and speed_state < accel_to:
            headroom = max(0.0, 1.0 - speed_state / 44.0)
            speed_state = min(accel_to, speed_state
                              + (4.0 + 9.2 * headroom) / 60)
        elif brake and speed_state < target_speed:
            speed_state = min(target_speed, speed_state + 10.0 / 60)
        target.distance = previous_distance + speed_state / 60
        target.speed = speed_state
        owner.distance += owner.speed / 60
        max_lateral = max(max_lateral, abs(target.lateral))
        for kart, code, data in _step_projectiles(
                projs, [owner, target], {"D": owner}, 1 / 60,
                track=track):
            if code == "casco_incoming" and kart is target:
                warnings.append((t, data))
                if escape is None and data.get("escape_side") in (
                        "esquerda", "direita"):
                    escape = -1 if data["escape_side"] == "esquerda" \
                        else 1
            if code == "spin":
                return "hit", t, warnings, max_lateral
            if code in ("casco_miss", "casco_blocked"):
                return code, t, warnings, max_lateral
        if not projs:
            return "gone", t, warnings, max_lateral
    return "timeout", 14.0, warnings, max_lateral


class CascoCurvaAcelerandoTest(unittest.TestCase):
    def test_fuga_curva_prefere_dentro_sem_sair(self):
        from kart_acessivel.race import curve_safe_speed
        for curve in (0.65, 0.8, -0.65, -0.8):
            speed = curve_safe_speed(curve)
            inside = 1 if curve > 0 else -1
            for gain in (1.0, 0.85):  # cheio e o que o bip pede (~0,84)
                result, _t, warnings, max_lat = _sim_casco(
                    20.0, target_speed=speed, curve=curve,
                    owner_lateral=0.3 * inside, steer_gain=gain)
                self.assertNotEqual(result, "hit",
                                    (curve, gain, warnings))
                self.assertLessEqual(max_lat, 1.0, (curve, gain))
                self.assertTrue(warnings, curve)
                escape = warnings[0][1]["escape_side"]
                self.assertEqual(
                    escape, "direita" if curve > 0 else "esquerda",
                    (curve, gain, warnings[0][1]))

    def test_alvo_acelerando_ameaca_sem_inevitavel(self):
        # Sem desviar, alvo acelerando é acertado em tempo de
        # ameaça (não passeio de 8-11 s); desviando na reação,
        # escapa -- inclusive perto e freando.
        for gap, start in ((20.0, 20.0), (30.0, 18.0),
                           (45.0, 22.0), (20.0, 30.0)):
            result, hit_t, _w, _lat = _sim_casco(
                gap, target_speed=start, dodge=False,
                accel_to=44.0, owner_speed=start + 9.0)
            self.assertEqual(result, "hit", (gap, start))
            self.assertLess(hit_t, 6.0, (gap, start, hit_t))
            result, _t, _w, _lat = _sim_casco(
                gap, target_speed=start, accel_to=44.0,
                owner_speed=start + 9.0)
            self.assertNotEqual(result, "hit", (gap, start))
        for gap in (12.0, 15.0, 18.0, 20.0):
            result, _t, _w, _lat = _sim_casco(
                gap, target_speed=25.0, brake=True)
            self.assertNotEqual(result, "hit", gap)


class CamaTest(unittest.TestCase):
    def test_cama_gate_intervalos_cooldown_no_codigo(self):
        with open(os.path.join(ROOT, "kart_acessivel", "game.py"),
                  encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("abs(rel_distance) <= 22.0", source)
        self.assertIn("_whoosh_by_key", source)
        self.assertIn("volume=0.75 + 0.25 * charge", source)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
class SimilaridadePresencaTest(unittest.TestCase):
    """Pares residuais declarados + presença (job CI sem skip)."""

    @classmethod
    def setUpClass(cls):
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("numpy ausente")
        sys.path.insert(0, ROOT)
        from tools.medicao_similaridade import (
            band_vector, cosine, load, temporal_vector)
        cls.load = staticmethod(load)
        cls.band = staticmethod(band_vector)
        cls.temporal = staticmethod(temporal_vector)
        cls.cosine = staticmethod(cosine)

    def test_par_residual_declarado_temporal_separa(self):
        # curve_announce x shield_3: 0,90 espectral (declarado,
        # pré-existente) mas temporal separa (<=0,80).
        a, b = self.load("curve_announce"), self.load("shield_3")
        self.assertLessEqual(
            self.cosine(self.temporal(a), self.temporal(b)), 0.80)

    def test_drift_charging_presenca(self):
        import numpy as np
        x = self.load("drift_charging")
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / 44100)
        frac = float(spec[(freqs >= 1800) & (freqs < 3500)].sum()
                     / spec.sum())
        self.assertGreater(frac, 0.10, frac)


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        unittest.main()
