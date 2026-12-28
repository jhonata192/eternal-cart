"""Correção 5 da subetapa 5A: teste comportamental por defeito.

A Farol/cauda: slide saturado dentro de curva recupera mais
devagar que na reta (scrub cobra de quem voa na curva longa sem
tocar quem freia nem reabrir assistência moderada); raio da
cauda aparece do 4º para trás, líder/2º/3º seguem sem raio.
B snapshot: _race_view/_apply_snapshot/fala de evento/render com
tipos errados e inteiro gigante (10**400) não levantam nem
anunciam item desconhecido; fuzz leve determinístico de tipos.
C casco/áudio: freada real -28 m/s² (tap 0,73 s e sustentada)
desvia com reação de 1,2 s a 12/15/18/20 m, sem desviar acerta,
útil a 30/45 m, lento 12 m/s com reação 1,5; fuga na borda
±0,7/0,85/0,95 seguindo a frase sem sair da pista; spam de
oponente com teto compartilhado e óleo um som só; segundo casco
pendente fundido, estimativa de fala calibrada; presença medida
de drift_charging/casco_incoming.
Headless; pygame não é exigido. Presença usa ffmpeg+numpy e
pula declarando o motivo fora do job de similaridade do CI.
"""
import os
import random
import shutil
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIANT = 10 ** 400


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
    game.net = types.SimpleNamespace(player_id="eu", results=None)
    game.race = None
    game._track_announced_at = 0.0
    game._items_announced = set()
    game._last_position = None
    game._online_last_position = None
    game._online_last_lap = None
    game._online_last_countdown = None
    game._countdown_value = None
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


class FarolCaudaTest(unittest.TestCase):
    """A: scrub saturado em curva + raio da cauda."""

    def _slide_after(self, curve, slide=0.9, speed=20.0):
        from kart_acessivel.race import Kart, step_kart
        from kart_acessivel.track import Segment, Track
        track = Track("t", "", [Segment(3000, curve)])
        kart = Kart(name="X", distance=500.0, speed=speed,
                    slide=slide, is_player=True)
        step_kart(kart, track, 0.5, 0.0, True, False)
        return kart.slide

    def test_slide_saturado_curva_recupera_mais_devagar(self):
        # Dentro de curva forte, abaixo da segura, slide saturado
        # (>0,65) recupera na taxa x0,24; na reta, x0,42. Antes
        # era 0,42 nos dois e quem voava no Farol recuperava
        # dentro da curva longa sem pagar o tempo de freio.
        curva = self._slide_after(0.8)
        reta = self._slide_after(0.0)
        self.assertGreater(curva, reta + 0.02, (curva, reta))

    def test_slide_moderado_sem_subsidio(self):
        # Slide moderado (0,5) não ganha assistência nem punição
        # nova: queda igual na reta e em curva (taxa base).
        self.assertAlmostEqual(self._slide_after(0.8, slide=0.5),
                               self._slide_after(0.0, slide=0.5),
                               places=6)

    def test_raio_cauda_sem_tocar_lider(self):
        from kart_acessivel.race import ITEMS, _item_weights
        idx = ITEMS.index("raio")
        probs = []
        for position in range(1, 9):
            weights = _item_weights(position, 8)
            probs.append(weights[idx] / sum(weights))
        # Líder/2º/3º: zero. 4º já aparece (~2%), último ~17%.
        self.assertEqual(probs[:3], [0.0, 0.0, 0.0])
        self.assertGreater(probs[3], 0.01)
        self.assertGreater(probs[4], probs[3])
        self.assertGreater(probs[7], 0.12)
        self.assertLess(probs[7], 0.25)


class SnapshotFuzzTest(unittest.TestCase):
    """B: fronteira snapshot->view/fala/render sanitizada."""

    def test_race_view_tipos_errados_e_gigante(self):
        game = _game()
        snapshots = [
            {"players": 123, "pools": 123, "time": [1],
             "distance": [10], "state": "racing"},
            {"players": [{"id": "eu", "name": ["x"],
                          "distance": "rapido", "lateral": {},
                          "speed": GIANT, "item": ["casco"],
                          "lap": "dois", "position": [1]},
                         {"id": 2, "name": 123, "distance": GIANT,
                          "item": "banana", "lap": GIANT}],
             "you": {"id": "eu"},
             "pools": [{"distance": GIANT, "lateral": "x"}],
             "projectiles": {"x": 1}, "time": GIANT,
             "countdown": [3], "laps": "duas", "state": 123},
            {"players": "abc", "karts": 123, "time": "rapido"},
            {"players": [123, None, "x"], "you": 123},
        ]
        for snapshot in snapshots:
            game._online_snapshot = snapshot
            view = game._race_view()
            self.assertIsInstance(view["distance"], float)
            self.assertIsInstance(view["time"], float)
            self.assertIsNone(view["item"])
            for opponent in view["opponents"]:
                self.assertIsInstance(opponent["name"], str)
                self.assertIsInstance(opponent["distance"], float)
                self.assertIsNone(opponent["item"])

    def test_apply_snapshot_events_e_lap_errados(self):
        game = _game()
        base = {"state": "racing",
                "players": [{"id": "eu", "distance": 10.0,
                             "speed": 20.0, "lap": 1,
                             "position": 3}],
                "you": {"id": "eu"}}
        game._apply_snapshot(dict(base))
        # events=123 e lap="dois" após volta numérica: sem levantar.
        game._apply_snapshot(dict(base, events=123,
                                  players=[dict(base["players"][0],
                                                lap="dois",
                                                position=[2])]))
        game._apply_snapshot(dict(base, state="countdown",
                                  countdown=[3], events="x"))
        game._apply_snapshot(dict(base, state="countdown",
                                  countdown=GIANT))
        game._apply_snapshot(123)
        game._apply_snapshot({"state": "racing", "players": 123})

    def test_fala_item_desconhecido_nao_anuncia(self):
        game = _game()
        for item in (["casco"], "banana", 123, {"id": "casco"}, None):
            game.spoken.clear()
            game._handle_race_event(("item_box", {"item": item}))
            self.assertEqual(game.spoken, ["Item!"], item)
            game.spoken.clear()
            game.played.clear()
            game._handle_race_event(("item_used", {"item": item}))
            self.assertEqual(game.spoken, [], item)
            self.assertEqual(game.played, ["item_used"], item)
        game.spoken.clear()
        game._handle_race_event(("item_box", {"item": "casco"}))
        self.assertIn("casco", game.spoken[0].lower())

    def test_eventos_tipos_errados_nao_levantam(self):
        game = _game()
        game._online_snapshot = {
            "state": "racing",
            "players": [{"id": "eu", "distance": 0.0},
                        {"id": 2, "name": "Rival", "distance": 10.0}],
            "you": {"id": "eu"}}
        events = [
            ("countdown", {"value": GIANT}),
            ("countdown", {"value": "dois"}),
            ("curve_warning", {"distance": GIANT,
                               "direction": ["esq"]}),
            ("collision", {"name": ["Rival"]}),
            ("position", {"position": "dois"}),
            ("lap", {"lap": [2]}),
            ("slide", {"strength": GIANT}),
            ("oil_ahead", {"distance": [1], "lateral": {},
                           "side": ["esquerda"]}),
            ("item_box_ahead", {"distance": "rapido",
                                "lateral": GIANT, "side": 123}),
            ("casco_incoming", {"distance": GIANT, "mark": [18],
                                "lateral": "x",
                                "escape_side": ["esquerda"]}),
            ("casco_hit", {"name": {"x": 1}}),
            ("raio_hit", {"name": 123}),
            ("opponent_item", {"name": ["Rival"], "item": ["casco"],
                               "distance": GIANT, "lateral": {}}),
            ("opponent_oil", {"name": 123, "distance": "rapido"}),
            ("opponent_spin", {"name": ["Rival"]}),
            ("opponent_collision", {"name": ["Rival"]}),
            ("slipstream_start", {"name": ["Rival"]}),
        ]
        for event in events:
            game._handle_race_event(event)
        for text in game.spoken:
            self.assertNotIn("[", text)
            self.assertNotIn("{", text)

    def test_render_gigante_nao_desliga_3d(self):
        from kart_acessivel.render3d import _finite, _normalize_view
        self.assertEqual(_finite(GIANT, 7.0), 7.0)
        self.assertEqual(_finite(-GIANT, 7.0), 7.0)
        state = _normalize_view(
            {"distance": GIANT, "lateral": -GIANT, "speed": GIANT,
             "hud_scale": GIANT, "hud_panel_rect": [GIANT, 0, 10, 10],
             "players": [{"id": 1, "distance": GIANT,
                          "drift_tier": GIANT, "color_index": GIANT},
                         {"id": 2, "distance": 10}]},
            None, None, 0, 1)
        self.assertIsInstance(state["player"]["position"], int)
        self.assertIn(state["player"]["drift_tier"], (0, 1, 2))

    def test_fuzz_leve_tipos_snapshot(self):
        rng = random.Random(20261228)
        values = [None, True, 0, 3, -5, 2.5, "3", "rapido", [1],
                  {"x": 1}, GIANT, float("inf"), float("nan"), ""]
        fields = ["distance", "lateral", "speed", "item", "lap",
                  "position", "name", "time", "countdown", "laps",
                  "pools", "projectiles", "players", "events"]
        game = _game()
        for _ in range(120):
            snapshot = {"state": "racing",
                        "you": {"id": "eu"}}
            for field in fields:
                if rng.random() < 0.7:
                    snapshot[field] = rng.choice(values)
            if rng.random() < 0.5:
                snapshot["players"] = [{
                    "id": "eu",
                    **{f: rng.choice(values) for f in fields[:8]}}]
            game._online_snapshot = snapshot
            view = game._race_view()
            self.assertIsInstance(view["distance"], float)
            game._apply_snapshot(snapshot)
            game._speak_status()


def _sim_casco_freada(gap, target_speed=35.0, brake_mode=None,
                      dodge=True, reaction=1.2, target_lateral=0.0,
                      owner_lateral=0.0, flee=None):
    """Casco real; alvo freia a -28 m/s² (tap/sustentada) e foge
    seguindo escape_side do aviso após a reação. Física lateral
    real via step_kart em reta."""
    from kart_acessivel.race import Kart, _step_projectiles, _use_item
    from kart_acessivel.race import step_kart
    from kart_acessivel.track import Segment, Track
    track = Track("t", "", [Segment(5000, 0.0)])
    owner = Kart("D", distance=0.0, speed=target_speed + 9.0,
                 item="casco", lateral=owner_lateral)
    target = Kart("A", distance=gap, speed=target_speed,
                  lateral=target_lateral, is_player=True)
    projs = []
    _use_item(owner, [], owner="D", karts=[owner, target],
              projectiles=projs)
    warnings = []
    escape = flee
    max_lateral = abs(target_lateral)
    speed_state = target_speed
    for i in range(60 * 12):
        t = i / 60
        braking = (brake_mode == "tap" and t < 0.73) or (
            brake_mode in ("sustentada", "sustentada_piso")
            and t < reaction)
        steer = 0.0
        if dodge and t >= reaction and escape:
            # Seguir a frase até o outro lado (parar antes da
            # borda oposta: ninguém continua virando até sair).
            if escape * target.lateral < 0.85:
                steer = float(escape)
        previous_distance = target.distance
        target.speed = speed_state
        step_kart(target, track, 1 / 60, steer,
                  accelerate=not braking, brake=braking)
        # Longitudinal do cenário do juiz: velocidade do alvo
        # constante, exceto a freada -28 e a retomada até a
        # velocidade inicial (step_kart aceleraria até o teto e
        # o alvo fugiria do casco por aceleração, não por desvio).
        if braking:
            floor = 12.0 if brake_mode == "sustentada_piso" else 0.0
            speed_state = max(floor, speed_state - 28.0 / 60)
        elif speed_state < target_speed:
            speed_state = min(target_speed,
                              speed_state + 10.0 / 60)
        target.distance = previous_distance + speed_state / 60
        target.speed = speed_state
        owner.distance += owner.speed / 60
        max_lateral = max(max_lateral, abs(target.lateral))
        for kart, code, data in _step_projectiles(
                projs, [owner, target], {"D": owner}, 1 / 60):
            if code == "casco_incoming" and kart is target:
                warnings.append((t, data))
                if escape is None and data.get("escape_side") in (
                        "esquerda", "direita"):
                    escape = -1 if data["escape_side"] == "esquerda" else 1
            if code == "spin":
                return "hit", t, warnings, max_lateral
            if code in ("casco_miss", "casco_blocked"):
                return code, t, warnings, max_lateral
        if not projs:
            return "gone", t, warnings, max_lateral
    return "timeout", 12.0, warnings, max_lateral


class CascoFreadaBordaTest(unittest.TestCase):
    """C1/C2: freada -28 e fuga na borda."""

    def test_freada_real_tap_e_sustentada(self):
        for gap in (12.0, 15.0, 18.0, 20.0):
            for speed in (25.0, 35.0, 44.0):
                for mode in ("tap", "sustentada", "sustentada_piso"):
                    result, _t, warnings, _lat = _sim_casco_freada(
                        gap, speed, brake_mode=mode)
                    self.assertNotEqual(
                        result, "hit", (gap, speed, mode))
                    self.assertTrue(warnings, (gap, speed, mode))
                # Sem desviar (mesmo freando) ainda acerta.
                result, _t, _w, _lat = _sim_casco_freada(
                    gap, speed, brake_mode="tap", dodge=False)
                self.assertEqual(result, "hit", (gap, speed))

    def test_util_30_45_e_lento(self):
        for gap in (30.0, 45.0):
            result, hit_t, _w, _lat = _sim_casco_freada(
                gap, dodge=False)
            self.assertEqual(result, "hit", gap)
            self.assertLess(hit_t, 4.5, (gap, hit_t))
        # Alvo lento 12 m/s, gap 12, reação 1,5: desvia.
        result, _t, _w, _lat = _sim_casco_freada(
            12.0, target_speed=12.0, reaction=1.5)
        self.assertNotEqual(result, "hit")
        result, _t, _w, _lat = _sim_casco_freada(
            12.0, target_speed=12.0, dodge=False)
        self.assertEqual(result, "hit")

    def test_fuga_borda_seguindo_frase(self):
        from kart_acessivel.game import Game
        for lateral in (0.7, 0.85, 0.95, -0.7, -0.85, -0.95):
            owner_lateral = lateral - 0.5 if lateral > 0 \
                else lateral + 0.5
            result, _t, warnings, max_lat = _sim_casco_freada(
                20.0, target_lateral=lateral,
                owner_lateral=owner_lateral)
            self.assertNotEqual(result, "hit", lateral)
            self.assertLessEqual(max_lat, 1.0, lateral)
            self.assertTrue(warnings, lateral)
            escape = warnings[0][1].get("escape_side")
            # Perto da borda a frase manda para o centro.
            self.assertEqual(
                escape, "esquerda" if lateral > 0 else "direita",
                lateral)
            text = Game._casco_warning_text(warnings[0][1], lateral)
            self.assertIn(f"Fuja para a {escape}", text)

    def test_sem_lado_seguro_frase_honesta(self):
        from kart_acessivel.game import Game
        from kart_acessivel.race import _casco_escape
        side, safe = _casco_escape(0.95, 0.95, 0.6, 0.8, 12.0)
        self.assertEqual((side, safe), ("centro", False))
        text = Game._casco_warning_text(
            {"escape_side": "centro", "mark": 18})
        self.assertIn("Segure a linha e acelere", text)
        self.assertNotIn("Fuja", text)


class SpamOponenteTest(unittest.TestCase):
    """C3: teto compartilhado, óleo um som só."""

    def _spam_game(self):
        game = _game()
        game._online_snapshot = {
            "state": "racing",
            "players": [{"id": "eu", "distance": 0.0, "lateral": 0.0},
                        {"id": 2, "name": "Rival", "distance": 20.0,
                         "lateral": 0.0}],
            "you": {"id": "eu"}}
        return game

    def test_oleo_um_som_so(self):
        game = self._spam_game()
        game._handle_race_event(("opponent_item", {
            "name": "Rival", "item": "oleo", "distance": 20.0,
            "lateral": 0.0}))
        self.assertEqual(game.played, [])
        game._handle_race_event(("opponent_oil", {
            "name": "Rival", "distance": 12.0, "lateral": 0.0,
            "side": "centro"}))
        self.assertEqual(game.played, ["opponent_oil"])

    def test_teto_compartilhado_categorias(self):
        game = self._spam_game()
        # Rajada no mesmo instante: só o primeiro som de evento
        # de oponente sai (global 2,5 s entre categorias).
        for event in (
                ("opponent_drift_boost", {"name": "Rival"}),
                ("opponent_spin", {"name": "Rival"}),
                ("opponent_shield_block", {"name": "Rival"}),
                ("opponent_collision", {"name": "Rival"}),
                ("opponent_item", {"name": "Rival", "item": "turbo",
                                   "distance": 20.0,
                                   "lateral": 0.0})):
            game._handle_race_event(event)
        self.assertEqual(len(game.played), 1, game.played)

    def test_drift_boost_gate_e_cooldown(self):
        game = self._spam_game()
        # Rival a 20 m: soa uma vez; repetição imediata, não.
        game._handle_race_event(
            ("opponent_drift_boost", {"name": "Rival"}))
        game._handle_race_event(
            ("opponent_drift_boost", {"name": "Rival"}))
        self.assertEqual(game.played, ["opponent_drift_boost"])
        # Rival longe (além do gate de 45 m): silêncio.
        game2 = self._spam_game()
        game2._online_snapshot["players"][1]["distance"] = 60.0
        game2._handle_race_event(
            ("opponent_drift_boost", {"name": "Rival"}))
        self.assertEqual(game2.played, [])


class FalaCascoTest(unittest.TestCase):
    """C4: segundo casco fundido + estimativa calibrada."""

    def _speech_game(self, clock, spoken):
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

    def test_segundo_casco_nao_substitui_primeiro(self):
        from kart_acessivel import game as gm
        clock = [1000.0]
        spoken = []
        game = self._speech_game(clock, spoken)
        original_time = gm.time
        gm.time = types.SimpleNamespace(monotonic=lambda: clock[0])
        try:
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            # Correção 7: cascos distintos têm casco_id distinto
            # (sem id, o cliente não inventa "dois cascos").
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=1)
            self.assertIsNotNone(game._speech_pending)
            clock[0] += 0.1
            game.speak("Fuja para a direita! Casco atrás!",
                       priority="urgent", key="casco_incoming",
                       casco_id=2)
            pending = game._speech_pending
            if pending is not None:
                self.assertIn("Dois cascos", pending["text"])
                self.assertIn("esquerda", pending["text"])
            for at in (1.0, 2.0, 3.5):
                clock[0] = 1000.0 + at
                game._flush_pending_speech()
            texts = " ".join(text for _at, text in spoken)
            self.assertIn("Dois cascos", texts)
            self.assertIn("esquerda", texts)
        finally:
            gm.time = original_time

    def test_estimativa_fala_casco(self):
        game = _game()
        estimate = game._speech_estimate(
            "Fuja para a esquerda! Casco atrás!")
        # Era 2,43 s contra ~1,4 s reais; agora ~1,57 s.
        self.assertGreater(estimate, 1.3)
        self.assertLess(estimate, 1.8)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
class PresencaAudioTest(unittest.TestCase):
    """C4: presença real medida, não alegada."""

    @classmethod
    def setUpClass(cls):
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("numpy ausente")
        sys.path.insert(0, ROOT)
        from tools.medicao_similaridade import load
        cls.load = staticmethod(load)

    def _band(self, name, lo, hi):
        import numpy as np
        x = self.load(name)
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / 44100)
        total = spec.sum()
        centroid = float((freqs * spec).sum() / total)
        frac = float(spec[(freqs >= lo) & (freqs < hi)].sum()
                     / total)
        return centroid, frac

    def test_drift_charging_presenca(self):
        # Era 0,1% em 1800-3500 Hz, centroide 267 Hz.
        centroid, frac = self._band("drift_charging", 1800, 3500)
        self.assertGreater(frac, 0.10, frac)
        self.assertGreater(centroid, 500.0, centroid)

    def test_casco_incoming_hiss(self):
        # Era ~1% acima de 1800 Hz; hiss agora mede >10%.
        centroid, frac = self._band("casco_incoming", 1800, 20000)
        self.assertGreater(frac, 0.10, frac)
        self.assertGreater(centroid, 800.0, centroid)

    def test_variantes_na_matriz(self):
        from tools.medicao_similaridade import SIGNALS
        for name in ("shield_2", "shield_3", "item_used",
                     "opponent_shield"):
            self.assertIn(name, SIGNALS)


if __name__ == "__main__":
    unittest.main()
