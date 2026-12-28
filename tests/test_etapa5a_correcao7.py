"""Correção 7 cirúrgica da subetapa 5A: teste por defeito.

A UID projétil/fusão: uid sequencial estável offline/online;
handler real (_handle_race_event -> speak) com dois/três/vários
projéteis REAIS lançados por _use_item funde mantendo a fuga do
mais próximo, sem flip; marco do mesmo projétil não conta;
servidor antigo (id(proj) ~1,35e14) preserva distinção;
snapshot antigo sem id nunca inventa "dois cascos".
B fronteira offline/lobby/cliente: _finish_offline seguro,
_room_players com teto/nome seguro, net_client results/dnf
normalizados, countdown float clampado antes do int,
_TrackAdapter com teto de segmentos; fuzz hostil/escala com
orçamento de tempo.
C cama/métrica: orçamento opponent_pass 8/60 s (presença perto
5/60 s, reserva p/ passagem real), métrica do harness com a
janela real do arquivo (0,95 s); grade de fuga em curva.
Sem commit; escuta NVDA/Orca segue teto declarado.
"""
import json
import os
import random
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


def _speech_game(clock, spoken):
    from kart_acessivel import game as gm

    class Speech:
        available = True

        def speak(self, text, interrupt=False, force=False,
                  priority=None, key=None, ttl=None):
            spoken.append((clock[0] - 1000.0, text))

    game = gm.Game.__new__(gm.Game)
    game.accessibility_enabled = True
    game.state = gm.ST_RACE
    game.speech = Speech()
    game._speech_pending = None
    game._speech_busy_until = 0.0
    game._speech_floor_until = 0.0
    game._speech_current_rank = 0
    game._speech_started_at = 0.0
    game._speech_current_key = None
    game._speech_last_by_key = {}
    game.settings = types.SimpleNamespace(speech_rate=180, laps=2)
    game.race = None
    game._online_snapshot = None
    game.net = None
    game.played = []
    game.play = lambda name, **kw: game.played.append(name)
    game.play_positional = (
        lambda name, *a, **kw: game.played.append(name))
    return game


def _run_speech(fn):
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


def _casco_event(uid_marker, escape, mark=35.0):
    data = {"distance": mark, "mark": mark, "lateral": 0.0,
            "escape_side": escape, "sound_only": False}
    if uid_marker is not ...:
        data["projectile_id"] = uid_marker
    return ("casco_incoming", data)


class UidFusaoTest(unittest.TestCase):
    def test_uid_sequencial_distinto_e_snapshot_online(self):
        # Correção 9: uid é contador POR CORRIDA (começa em 1),
        # não global do processo -- mesma seed, mesmos ids.
        # Construção direta sem contador nasce uid=0; quem
        # lança (_use_item com o contador da corrida) atribui.
        import itertools
        from kart_acessivel.race import Kart, _use_item
        counters = (itertools.count(1), itertools.count(1))
        projs, pools = [], []
        for i in range(5):
            kart = Kart(f"P{i}", distance=10.0 * i, speed=20.0,
                        item="casco")
            _use_item(kart, pools, owner=f"P{i}", karts=[kart],
                      projectiles=projs, uid_counters=counters)
        uids = [p.uid for p in projs]
        self.assertEqual(uids, [1, 2, 3, 4, 5])
        for i in range(3):
            kart = Kart(f"O{i}", distance=10.0 * i, speed=20.0,
                        item="oleo")
            _use_item(kart, pools, owner=f"O{i}",
                      uid_counters=counters)
        self.assertEqual([p.uid for p in pools], [1, 2, 3])

    def test_safe_projectile_id_preserva_distincao_antiga(self):
        from kart_acessivel.game import _safe_projectile_id
        a = _safe_projectile_id(135000000000001)
        b = _safe_projectile_id(135000000000002)
        self.assertNotEqual(a, b)
        self.assertEqual(_safe_projectile_id(7), 7)
        self.assertIsNone(_safe_projectile_id(GIANT))
        self.assertIsNone(_safe_projectile_id(True))
        self.assertIsNone(_safe_projectile_id([1]))
        self.assertLessEqual(len(str(_safe_projectile_id(HUGE))), 64)

    def test_handler_real_dois_tres_varios_sem_flip(self):
        # Projéteis REAIS: três donos lançam com _use_item, a
        # simulação emite casco_incoming, o handler real fala.
        from kart_acessivel.race import Kart, _step_projectiles
        from kart_acessivel.race import _use_item
        from kart_acessivel.track import Segment, Track
        track = Track("t", "", [Segment(8000, 0.0)])
        target = Kart("Alvo", distance=100.0, speed=35.0,
                      lateral=0.0, is_player=True)
        owners = []
        projs = []
        # Mais próximo com casco à direita do alvo (fuga p/
        # esquerda); os de trás com casco à esquerda (fuga p/
        # direita) -- a fusão tem que manter a do mais próximo.
        for name, dist, lat in (("A", 82.0, 0.3), ("B", 72.0, -0.3),
                                ("C", 62.0, -0.3), ("D", 52.0, -0.3)):
            owner = Kart(name, distance=dist, speed=44.0,
                         item="casco", lateral=lat)
            owners.append(owner)
            _use_item(owner, [], owner=name,
                      karts=owners + [target], projectiles=projs)
        self.assertEqual(len({p.uid for p in projs}), 4)
        owner_map = {o.name: o for o in owners}
        first_by_uid = {}
        for _ in range(60 * 6):
            # Só o alvo na linha: os donos já saíram da linha
            # (senão o casco de um acerta o dono do outro).
            for kart, code, data in _step_projectiles(
                    projs, [target], owner_map, 1 / 60,
                    track=track):
                if code == "casco_incoming" and kart is target:
                    first_by_uid.setdefault(
                        data["projectile_id"], data)
            if len(first_by_uid) >= 4:
                break
            for owner in owners:
                owner.distance += owner.speed / 60
            target.distance += target.speed / 60
        self.assertEqual(len(first_by_uid), 4, first_by_uid)
        ordered = [first_by_uid[p.uid] for p in
                   sorted(projs, key=lambda p: -p.distance)
                   if p.uid in first_by_uid]
        # Ordena pelo lançamento mais próximo (A primeiro).
        ordered = [first_by_uid[uid] for uid in
                   sorted(first_by_uid,
                          key=lambda u: -first_by_uid[u]["distance"])
                   ][::-1]

        def scenario(game, clock, spoken):
            for data in ordered:
                game._handle_race_event(("casco_incoming", dict(data)))
                clock[0] += 0.2
            texts = [text for _at, text in spoken]
            self.assertGreaterEqual(len(texts), 4, texts)
            self.assertIn("Fuja para a esquerda", texts[0])
            self.assertIn("Dois cascos atrás! Fuja para a esquerda",
                          texts[1])
            self.assertIn("Três cascos atrás! Fuja para a esquerda",
                          texts[2])
            self.assertIn("Vários cascos atrás! Fuja para a esquerda",
                          texts[3])
            for text in texts[1:]:
                self.assertNotIn("direita", text)
            # Marco do MESMO projétil (escalada) não conta de novo.
            before = len(spoken)
            game._handle_race_event(
                ("casco_incoming", dict(ordered[0], mark=18.0)))
            self.assertEqual(len(spoken), before)
        _run_speech(scenario)

    def test_handler_ids_antigos_gigantes_fundem(self):
        def scenario(game, clock, spoken):
            base = 135000000000000
            for i, escape in enumerate(
                    ("esquerda", "direita", "direita")):
                game._handle_race_event(
                    _casco_event(base + i + 1, escape))
                clock[0] += 0.2
            texts = [t for _a, t in spoken]
            self.assertIn("Dois cascos", texts[1])
            self.assertIn("Três cascos", texts[2])
            self.assertNotIn("direita", texts[1] + texts[2])
        _run_speech(scenario)

    def test_sem_id_sem_falso_dois(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco_event(..., "esquerda"))
            clock[0] += 0.2
            game._handle_race_event(_casco_event(..., "direita"))
            clock[0] += 0.2
            game._handle_race_event(_casco_event(999, "direita"))
            texts = [t for _a, t in spoken]
            self.assertEqual(len(texts), 1, texts)
            self.assertNotIn("Dois", texts[0])
        _run_speech(scenario)

    def test_fusao_pendente_dois(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game._handle_race_event(_casco_event(11, "esquerda"))
            clock[0] += 0.1
            game._handle_race_event(_casco_event(12, "direita"))
            for at in (0.6, 1.0, 2.0):
                clock[0] = 1000.0 + at
                game._flush_pending_speech()
            texts = " ".join(t for _a, t in spoken)
            self.assertIn("Dois cascos", texts)
            self.assertNotIn("Fuja para a direita", texts)
        _run_speech(scenario)


class FronteiraTest(unittest.TestCase):
    def _finish_game(self):
        from kart_acessivel import game as gm
        from kart_acessivel.track import get_tracks
        game = gm.Game.__new__(gm.Game)
        game.settings = types.SimpleNamespace(laps=2, speech_rate=180)
        game.state = gm.ST_RACE
        game.accessibility_enabled = True
        game.tracks = get_tracks()
        game.selected_track_index = 0
        game._online_snapshot = None
        game.net = None
        game.race = types.SimpleNamespace(
            position=3, time=150.0, opponents=[], player=None,
            track=get_tracks()[0], laps=2, state="finished",
            countdown=None, _pools=[], _projectiles=[])
        game.spoken = []
        game.speak = lambda text, **kw: game.spoken.append(str(text))
        game.play = lambda *a, **kw: None
        game._engine_stop = lambda: None
        game._music = lambda *a, **kw: None
        game._set_menu = lambda *a, **kw: None
        game._menu_announcement = lambda menu: "menu"
        return game

    def test_finish_offline_hostil(self):
        for position, race_time in (
                ([1], [2]), ("dois", "rapido"), (GIANT, GIANT),
                (float("inf"), float("inf")), (float("nan"), -5),
                (True, True), ({"x": 1}, {"y": 2}), (0, 0),
                (2, 125.0), ("2", "125")):
            game = self._finish_game()
            game._finish_offline(
                {"position": position, "time": race_time})
            text = " ".join(game.spoken)
            self.assertLess(len(text), 2000, (position, text[:200]))
            self.assertNotIn("inf", text.lower())
        game = self._finish_game()
        game._finish_offline({"position": 1, "time": 125.0})
        self.assertIn("Vitória", " ".join(game.spoken))
        game = self._finish_game()
        game._finish_offline("lixo")
        self.assertTrue(game.spoken)

    def test_room_players_escala_e_nomes(self):
        from kart_acessivel import game as gm
        game = gm.Game.__new__(gm.Game)
        game._lobby_state = {}
        players = [{"name": HUGE} for _ in range(50000)]
        players += [{"name": ["x"]}, {"name": None}, "Ana" + HUGE]
        game.net = types.SimpleNamespace(
            room={"players": players})
        start = time.perf_counter()
        names = game._room_players()
        self.assertLess(time.perf_counter() - start, 1.0)
        self.assertLessEqual(len(names), 32)
        self.assertTrue(all(len(n) <= 40 for n in names))

    def test_net_results_dnf_normalizados(self):
        from kart_acessivel.net_client import NetClient
        client = NetClient()
        client.player_id = "eu"
        hostile = [
            {"type": "race_finished", "results": HUGE,
             "dnf": HUGE},
            {"type": "race_finished",
             "results": [{"name": "Ana", "position": 1}] * 5000,
             "dnf": ["a"] * 5000},
            {"type": "race_finished", "results": {"x": 1},
             "dnf": {"x": 1}},
            {"type": "resumed", "results": [1, "x", None],
             "dnf": [GIANT, "ok"]},
        ]
        start = time.perf_counter()
        for message in hostile:
            client._handle_line(json.dumps(message).encode())
            self.assertTrue(
                client.results is None
                or (isinstance(client.results, list)
                    and len(client.results) <= 32
                    and all(isinstance(r, dict)
                            for r in client.results)),
                client.results)
        self.assertLess(time.perf_counter() - start, 2.0)
        queued = client.poll()
        for message in queued:
            if "dnf" in message:
                self.assertIsInstance(message["dnf"], list)
                self.assertLessEqual(len(message["dnf"]), 32)

    def test_countdown_float_gigante_clamp(self):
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
        game.net = types.SimpleNamespace(player_id="eu", results=None)
        game.race = None
        game._online_last_countdown = None
        game._online_last_position = None
        game._online_last_lap = None
        game._countdown_value = None
        events = []
        game._handle_race_event = events.append
        game._engine_update = lambda *a, **kw: None
        game._update_positional_audio = lambda: None
        for countdown in (1e308, float("inf"), float("nan"),
                          GIANT, [3], "dois", -50.0, 2.7):
            game._online_last_countdown = None
            game._apply_snapshot(
                {"state": "countdown", "countdown": countdown,
                 "players": [{"id": "eu", "name": "Eu"}],
                 "events": []})
            value = game._countdown_value
            self.assertTrue(value is None or 0 <= value <= 99,
                            (countdown, value))

    def test_track_adapter_cap_segmentos(self):
        from kart_acessivel.render3d import _TrackAdapter, _as_track
        segments = [(100.0, 0.5)] * 200000
        start = time.perf_counter()
        adapter = _TrackAdapter(HUGE, segments)
        self.assertLess(time.perf_counter() - start, 1.0)
        self.assertLessEqual(len(adapter.segments), 512)
        self.assertLessEqual(len(adapter.name), 120)
        self.assertTrue(adapter.lap_length < float("inf"))
        adapter2 = _as_track({"name": HUGE,
                              "segments": [(1e308, 5.0)] * 1000})
        self.assertTrue(adapter2.lap_length < float("inf"))
        self.assertLessEqual(len(adapter2.segments), 512)

    def test_fuzz_fronteira_tempo(self):
        rng = random.Random(20261228)
        values = [None, True, 0, GIANT, 1e308, HUGE, [HUGE] * 20,
                  {"x": HUGE}, float("inf"), float("nan"), "2"]
        game = self._finish_game()
        start = time.perf_counter()
        for _ in range(40):
            game._finish_offline(
                {"position": rng.choice(values),
                 "time": rng.choice(values)})
            game._lobby_state = {}
            game.net = types.SimpleNamespace(room={
                "players": [{"name": rng.choice(values)}
                            for _ in range(100)]})
            self.assertLessEqual(len(game._room_players()), 32)
        self.assertLess(time.perf_counter() - start, 5.0)


class CamaGradeTest(unittest.TestCase):
    def test_orcamento_janela_reserva_passagem(self):
        from kart_acessivel import game as gm
        game = gm.Game.__new__(gm.Game)
        game._whoosh_times = []
        now = 1000.0
        for i in range(5):  # presença perto: teto 5/60 s
            self.assertTrue(
                game._whoosh_budget_allowed(now + i, False))
            game._whoosh_times.append(now + i)
        self.assertFalse(game._whoosh_budget_allowed(now + 6, False))
        for i in range(3):  # passagem real usa a reserva até 8
            self.assertTrue(
                game._whoosh_budget_allowed(now + 6 + i, True))
            game._whoosh_times.append(now + 6 + i)
        self.assertFalse(game._whoosh_budget_allowed(now + 10, True))
        # Janela desliza: depois de 61 s volta a caber.
        self.assertTrue(game._whoosh_budget_allowed(now + 70, False))

    def test_harness_janela_real_e_orcamento_iguais(self):
        with open(os.path.join(ROOT, "tools", "balance_etapa1.py"),
                  encoding="utf-8") as fh:
            harness = fh.read()
        self.assertIn("now_s - opponent_pass_times[-1] < 0.95",
                      harness)
        self.assertIn("cap = 8 if passing else 5", harness)
        with open(os.path.join(ROOT, "kart_acessivel", "game.py"),
                  encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("_WHOOSH_WINDOW_CAP = 8", source)
        self.assertIn("_WHOOSH_WINDOW_CAP_NEAR = 5", source)
        # Motores próximos intactos (presença/orientação).
        self.assertIn("abs(rel_distance) > 60.0", source)

    def test_grade_fuga_curva_dentro_sem_hit(self):
        from kart_acessivel.race import Kart, _step_projectiles
        from kart_acessivel.race import _use_item, curve_safe_speed
        from kart_acessivel.race import step_kart
        from kart_acessivel.track import Segment, Track

        def sim(gap, speed, curve, tlat, olat, gain):
            track = Track("t", "", [Segment(8000, curve)])
            owner = Kart("D", distance=0.0, speed=speed + 9,
                         item="casco", lateral=olat)
            target = Kart("A", distance=gap, speed=speed,
                          lateral=tlat, is_player=True)
            projs = []
            _use_item(owner, [], owner="D", karts=[owner, target],
                      projectiles=projs)
            esc = None
            maxlat = abs(tlat)
            for i in range(60 * 14):
                t = i / 60
                steer = 0.0
                if esc and t >= 1.2:
                    proj = projs[0] if projs else None
                    sep = esc * (target.lateral - proj.lateral) \
                        if proj else 9.0
                    if sep < 0.45 and esc * target.lateral < 0.85:
                        steer = esc * gain
                    else:
                        steer = max(-1.0, min(
                            1.0, -target.lateral * 1.5))
                prev = target.distance
                target.speed = speed
                step_kart(target, track, 1 / 60, steer,
                          accelerate=True, brake=False)
                target.distance = prev + speed / 60
                target.speed = speed
                owner.distance += owner.speed / 60
                maxlat = max(maxlat, abs(target.lateral))
                for kart, code, data in _step_projectiles(
                        projs, [owner, target], {"D": owner},
                        1 / 60, track=track):
                    if code == "casco_incoming" and kart is target \
                            and esc is None and data.get(
                                "escape_side") in (
                                    "esquerda", "direita"):
                        esc = -1 if data["escape_side"] == \
                            "esquerda" else 1
                    if code == "spin":
                        return "hit", maxlat
                    if code in ("casco_miss", "casco_blocked"):
                        return code, maxlat
                if not projs:
                    return "gone", maxlat
            return "timeout", maxlat

        for curve in (0.65, 0.8, -0.65, -0.8):
            speed = curve_safe_speed(curve)
            inside = 1 if curve > 0 else -1
            for tlat in (-0.5, 0.0, 0.5):
                for gap in (20.0, 30.0):
                    for gain in (0.85, 1.0):
                        result, maxlat = sim(
                            gap, speed, curve, tlat,
                            max(-0.95, min(0.95,
                                           tlat + 0.3 * inside)),
                            gain)
                        self.assertNotEqual(
                            result, "hit",
                            (curve, tlat, gap, gain))
                        self.assertLessEqual(
                            maxlat, 1.0, (curve, tlat, gap, gain))


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        unittest.main()
