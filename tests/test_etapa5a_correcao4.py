"""Correção 4 da subetapa 5A: teste comportamental por defeito.

A código/CI: item não-hashável e campos de snapshot de tipo
errado não derrubam o 3D; fallback de fonte 0,68x comportamental;
HUD/render/fala consistentes p/ item desconhecido ("sem item").
B casco/áudio: desvio com reação de 1,2 s a 12/15/18/20 m
(inclusive alvo freando e dono desalinhado 0,50/0,55), aviso
imediato com direção de fuga, desvio em curva forte, casco
pendente não descartável por status/menu/repeat/item_query,
similaridade nos dois métodos (espectral + temporal
log-mel/envelope) e casco_pass com presença.
C cauda/novato: sem subsídio de recuperação (assistência
moderada foi medida e rejeitada: voar batia o tom), scrub do
slide saturado e comeback do fundo sem mexer no líder.
Headless; pygame/espeak-ng não são exigidos (medição de fonte
com pygame fica em test_etapa5a_correcao2, provisionada na CI).
"""
import os
import shutil
import subprocess
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _game(ui_scale=1.0, large=False):
    from kart_acessivel import game as gm
    game = gm.Game.__new__(gm.Game)
    game.ui_scale = ui_scale
    game.large_font = large
    game.screen = types.SimpleNamespace(get_size=lambda: (1024, 720))
    return game


class SnapshotRobustoTest(unittest.TestCase):
    """A1: item não-hashável/tipos errados nunca levantam."""

    def test_item_nao_hashavel_e_tipos_errados(self):
        from kart_acessivel.render3d import _kart_entry, _normalize_view
        for item in (["casco"], {"id": "casco"}, None, 123, 4.5,
                     "banana", "", True):
            self.assertIsNone(_kart_entry({"item": item}, 0)["item"],
                              item)
            state = _normalize_view(
                {"players": [{"id": 1, "item": item, "distance": 0},
                             {"id": 2, "item": ["turbo"],
                              "distance": 10}]},
                None, None, 0, 1)
            self.assertIsNone(state["player"]["item"], item)
            self.assertIsNone(state["opponents"][0]["item"], item)
        self.assertEqual(_kart_entry({"item": "casco"}, 0)["item"],
                         "casco")

    def test_outros_campos_tipo_errado(self):
        from kart_acessivel.render3d import _normalize_view
        views = [
            {"players": 123},
            {"players": "abc"},
            {"opponents": 123, "distance": 0},
            {"distance": 0, "pools": 123, "projectiles": {"x": 1}},
            {"players": [{"id": 1, "position": ["x"],
                          "name": ["a"], "distance": 0,
                          "boost_source": ["drift"]},
                         {"id": 2, "distance": 0}],
             "race_state": "countdown"},
            {"track": {"segments": 123}, "distance": 0},
            {"distance": [1], "lateral": {"x": 1},
             "speed": "rapido", "hud_panel_rect": [1, 2],
             "hud_scale": ["grande"]},
        ]
        for view in views:
            state = _normalize_view(view, None, None, 0, 1)
            self.assertIsInstance(state["player"]["position"], int,
                                  view)
            self.assertIsInstance(state["player"]["name"], str, view)


class FonteFallbackTest(unittest.TestCase):
    """A3: fallback sem art usa 0,68x (comportamental)."""

    def test_refresh_fonts_e_font_fallback_068(self):
        from kart_acessivel import game as gm
        sizes = []

        class FakeFont:
            pass

        fake_pygame = types.SimpleNamespace(font=types.SimpleNamespace(
            SysFont=lambda name, size, bold=False: (
                sizes.append((name, size, bold)), FakeFont())[1]))
        failing_art = types.SimpleNamespace(
            _FONT_SCALE=0.68,
            get_font=lambda *a, **k: (_ for _ in ()).throw(
                RuntimeError("sem fonte da pilha")))
        game = _game()
        old_art, old_pygame = gm._art_mod, gm.pygame
        gm._art_mod, gm.pygame = failing_art, fake_pygame
        try:
            game._refresh_fonts()
            game._font_cache = {}
            game._font(25)
        finally:
            gm._art_mod, gm.pygame = old_art, old_pygame
        self.assertTrue(sizes)
        for name, size, _bold in sizes:
            self.assertIsNone(name)
        # font_tiny nominal 25 -> real 17 (0,68x), não 25 cheio.
        self.assertIn((None, 17, True), sizes)
        self.assertNotIn(25, [size for _n, size, _b in sizes
                              if size == 25])


class HudItemDesconhecidoTest(unittest.TestCase):
    """A3: desconhecido = "sem item" no painel, sem tecla."""

    def test_painel_sem_item_sem_tecla(self):
        game = _game()
        for item in ("banana", ["casco"], {"id": "casco"}, 123):
            layout = game._hud_item_layout({"item": item})
            self.assertIsNone(layout["keycap"], item)
            state = game._hud_panel_state({"item": item}, now=500.0)
            self.assertFalse(state["visible"], item)
        layout = game._hud_item_layout({"item": "casco"})
        self.assertIsNotNone(layout["keycap"])


def _sim_casco(gap, target_speed=35.0, owner_bonus=14.0,
               dodge=True, reaction=1.2, brake=False, offset=0.0,
               flee=1):
    from kart_acessivel.race import Kart, _step_projectiles, _use_item
    owner = Kart("D", distance=0.0, speed=target_speed + owner_bonus,
                 item="casco", lateral=offset)
    target = Kart("A", distance=gap, speed=target_speed)
    projs = []
    _use_item(owner, [], owner="D", karts=[owner, target],
              projectiles=projs)
    warnings = []
    for i in range(60 * 12):
        t = i / 60
        if brake:
            target.speed = max(12.0, target.speed - 6.0 / 60)
        owner.distance += owner.speed / 60
        target.distance += target.speed / 60
        if dodge and t >= reaction:
            rate = 1.6 * min(1.3, target.speed / 44.0)
            target.lateral = max(-0.95, min(
                0.95, target.lateral + flee * rate / 60))
        for kart, code, data in _step_projectiles(
                projs, [owner, target], {"D": owner}, 1 / 60):
            if code == "casco_incoming" and kart is target:
                warnings.append((t, data))
            if code == "spin":
                return "hit", t, warnings
            if code in ("casco_miss", "casco_blocked"):
                return code, t, warnings
        if not projs:
            return "gone", t, warnings
    return "timeout", 12.0, warnings


class CascoPertoTest(unittest.TestCase):
    """B1/B2: 12-20 m, freando, desalinhado, curva forte."""

    def test_matriz_12_a_20_reacao_12(self):
        for gap in (12.0, 15.0, 18.0, 20.0):
            for target_speed in (25.0, 35.0, 44.0):
                for bonus in (0.0, 7.0, 14.0):
                    result, _t, warnings = _sim_casco(
                        gap, target_speed, bonus)
                    self.assertNotEqual(
                        result, "hit", (gap, target_speed, bonus))
                    self.assertTrue(warnings)
                    self.assertLessEqual(warnings[0][0], 0.05)
                    result, hit_t, _w = _sim_casco(
                        gap, target_speed, bonus, dodge=False)
                    self.assertEqual(
                        result, "hit", (gap, target_speed, bonus))
                    self.assertGreaterEqual(hit_t, 1.55,
                                            (gap, hit_t))

    def test_alvo_freando(self):
        for gap in (12.0, 15.0, 18.0, 20.0):
            for target_speed in (25.0, 35.0):
                result, _t, _w = _sim_casco(
                    gap, target_speed, brake=True)
                self.assertNotEqual(result, "hit",
                                    (gap, target_speed))
                result, _t, _w = _sim_casco(
                    gap, target_speed, brake=True, dodge=False)
                self.assertEqual(result, "hit", (gap, target_speed))

    def test_casco_util_30_45(self):
        for gap in (30.0, 45.0):
            result, hit_t, _w = _sim_casco(gap, dodge=False)
            self.assertEqual(result, "hit", gap)
            self.assertLess(hit_t, 4.0, (gap, hit_t))
            result, _t, _w = _sim_casco(gap)
            self.assertNotEqual(result, "hit", gap)

    def test_desalinhado_aviso_imediato_e_fuga(self):
        from kart_acessivel.game import Game
        for offset, escape, flee in ((0.50, "esquerda", -1),
                                     (0.55, "esquerda", -1),
                                     (-0.50, "direita", 1),
                                     (-0.55, "direita", 1)):
            result, _t, warnings = _sim_casco(
                20.0, offset=offset, flee=flee)
            self.assertNotEqual(result, "hit", offset)
            self.assertTrue(warnings, offset)
            # Aviso imediato (limiar = alcance do homing 0,55),
            # não a 0,82/1,20 s como antes.
            self.assertLessEqual(warnings[0][0], 0.05, offset)
            self.assertEqual(warnings[0][1]["escape_side"], escape)
            text = Game._casco_warning_text(warnings[0][1])
            self.assertIn(f"Fuja para a {escape}", text)
            # Sem desviar, o desalinhado também acerta.
            result, _t, _w = _sim_casco(
                20.0, offset=offset, dodge=False)
            self.assertEqual(result, "hit", offset)

    def test_frase_fuga_dois_lados_e_centro(self):
        from kart_acessivel.game import Game
        self.assertIn("esquerda", Game._casco_warning_text(
            {"mark": 35, "side": "direita"}))
        self.assertIn("direita", Game._casco_warning_text(
            {"mark": 18, "side": "esquerda"}))
        self.assertIn("direita", Game._casco_warning_text(
            {"mark": 55, "side": "centro"}, view_lateral=-0.4))
        self.assertIn("esquerda", Game._casco_warning_text(
            {"mark": 55, "side": "centro"}, view_lateral=0.4))

    def test_desvio_dentro_de_curva_forte(self):
        # Física real (step_kart) em curva 0,8: fugir para
        # dentro (contra a centrífuga) e para fora desvia com
        # reação de 1,2 s a 20 m; sem fugir, acerta.
        from kart_acessivel.race import (
            Kart, _step_projectiles, _use_item, step_kart)
        from kart_acessivel.track import Segment, Track
        for curve, escape in ((0.8, -1), (0.8, 1),
                              (-0.8, 1), (-0.8, -1), (0.8, 0)):
            track = Track("t", "", [Segment(3000, curve)])
            owner = Kart("D", distance=0.0, speed=37.0,
                         item="casco",
                         lateral=-escape * 0.5 if escape else 0.0)
            target = Kart("A", distance=20.0, speed=23.6)
            projs = []
            _use_item(owner, [], owner="D",
                      karts=[owner, target], projectiles=projs)
            result = "timeout"
            for i in range(60 * 12):
                t = i / 60
                owner.distance += owner.speed / 60
                if escape and t >= 1.2:
                    steer = float(escape)
                else:
                    steer = 0.45 if curve > 0 else -0.45
                step_kart(target, track, 1 / 60, steer, True, False)
                done = False
                for _kart, code, _data in _step_projectiles(
                        projs, [owner, target], {"D": owner}, 1 / 60):
                    if code == "spin":
                        result, done = "hit", True
                    elif code == "casco_miss":
                        result, done = "miss", True
                if done or not projs:
                    break
            if escape:
                self.assertEqual(result, "miss", (curve, escape))
            else:
                self.assertEqual(result, "hit", (curve, escape))


class FalaCascoPendenteTest(unittest.TestCase):
    """B3: pendente não descartável; relógio falso."""

    def _run(self, second_key, force=False):
        from kart_acessivel import game as gm
        clock = [1000.0]
        spoken = []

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
        game._speech_last_by_key = {}
        game.settings = types.SimpleNamespace(speech_rate=180)
        original_time = gm.time
        gm.time = types.SimpleNamespace(monotonic=lambda: clock[0])
        try:
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming")
            self.assertIsNotNone(game._speech_pending)
            self.assertEqual(game._speech_pending["key"],
                             "casco_incoming")
            clock[0] += 0.2  # Tab/menu/F3 0,2 s depois
            game.speak("Posição três, volta dois.",
                       priority="urgent", key=second_key,
                       force=force)
            # O casco saiu na hora do pedido; o pedido espera.
            self.assertEqual(len(spoken), 2, second_key)
            self.assertIn("Fuja", spoken[1][1])
            self.assertLessEqual(spoken[1][0], 0.35)
            for at in (0.6, 1.2, 2.0, 3.5):
                clock[0] = 1000.0 + at
                game._flush_pending_speech()
            # E o pedido não some: fala depois do casco.
            self.assertEqual(len(spoken), 3, (second_key, spoken))
            self.assertIn("Posição", spoken[2][1])
        finally:
            gm.time = original_time
        return spoken

    def test_status_menu_repeat_item_query(self):
        for key in ("status", "item_query", "menu"):
            self._run(key)
        self._run("repeat", force=True)


@unittest.skipUnless(
    shutil.which("ffmpeg"),
    "ffmpeg ausente")
class SimilaridadeDoisMetodosTest(unittest.TestCase):
    """B4/B5: pares críticos <= 0,80 nos dois métodos."""

    @classmethod
    def setUpClass(cls):
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("numpy ausente")
        sys.path.insert(0, ROOT)
        from tools.medicao_similaridade import (
            CRITICAL, SIGNALS, band_vector, cosine, load,
            resample_pitch, temporal_vector)
        cls.critical = CRITICAL
        cls.cosine = staticmethod(cosine)
        cls.load = staticmethod(load)
        cls.band = staticmethod(band_vector)
        cls.temporal = staticmethod(temporal_vector)
        cls.resample = staticmethod(resample_pitch)
        cls.signals = SIGNALS
        cls.audio = {n: load(n) for n in SIGNALS
                     if n != "opponent_shield"}
        from kart_acessivel.audio import OPPONENT_PITCHES
        cls.audio["opponent_shield"] = resample_pitch(
            cls.audio["shield"],
            OPPONENT_PITCHES["opponent_shield"])
        cls.audio["offroad"] = load("offroad")
        cls.spec = {n: band_vector(x) for n, x in cls.audio.items()}
        cls.temp = {n: temporal_vector(x)
                    for n, x in cls.audio.items()}

    def test_pares_criticos_dois_metodos(self):
        for a, b in self.critical:
            self.assertLessEqual(
                self.cosine(self.spec[a], self.spec[b]), 0.80,
                ("espectral", a, b))
            self.assertLessEqual(
                self.cosine(self.temp[a], self.temp[b]), 0.80,
                ("temporal", a, b))

    def test_sem_colisao_nova_acima_085(self):
        import itertools
        # Pares declarados da correção 5 (variantes incluídas na
        # matriz): curve_announce x shield_3 mede 0,90 espectral
        # / 0,60 temporal -- colisão pré-existente revelada pela
        # inclusão da variante, não criada nesta correção;
        # shield x opponent_shield é o mesmo clang a 0,90x
        # (identidade de oponente, por desenho).
        declared = {frozenset(("curve_announce", "shield_3")),
                    frozenset(("shield", "opponent_shield"))}
        for a, b in itertools.combinations(self.signals, 2):
            if frozenset((a, b)) in declared:
                continue
            self.assertLessEqual(
                self.cosine(self.spec[a], self.spec[b]), 0.85,
                ("espectral", a, b))
            self.assertLessEqual(
                self.cosine(self.temp[a], self.temp[b]), 0.85,
                ("temporal", a, b))

    def test_escudo_oponente_reconhecivel(self):
        from kart_acessivel.audio import OPPONENT_PITCHES
        pitch = OPPONENT_PITCHES["opponent_shield"]
        opponent = self.resample(self.audio["shield"], pitch)
        identity = self.cosine(self.spec["shield"],
                               self.band(opponent))
        # Era 0,15 a 0,80x; reconhecível como escudo de outro.
        self.assertGreaterEqual(identity, 0.55, identity)
        self.assertLessEqual(
            self.cosine(self.band(opponent),
                        self.spec["casco_incoming"]), 0.80)

    def test_casco_pass_presenca(self):
        import numpy as np
        x = self.audio["casco_pass"]
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / 44100)
        centroid = float((freqs * spec).sum() / spec.sum())
        low = float(spec[freqs <= 400].sum() / spec.sum())
        # Era centroide 255 Hz, 94% <=400 Hz (banda do motor).
        self.assertGreater(centroid, 900.0, centroid)
        self.assertLess(low, 0.25, low)


class CaudaNovatoTest(unittest.TestCase):
    """C: alavancas da cauda, comportamental na física real."""

    def _slide_after(self, slide, is_player):
        from kart_acessivel.race import Kart, step_kart
        from kart_acessivel.track import get_tracks
        kart = Kart(name="X", distance=100.0, speed=20.0,
                    slide=slide, is_player=is_player)
        step_kart(kart, get_tracks()[0], 0.5, 0.0, True, False)
        return kart.slide

    def test_sem_subsidio_recuperacao_moderada(self):
        # Erro moderado (slide 0,5) recupera na taxa base
        # (0,05+0,23*0,5 por s; queda de 0,0825 em 0,5 s), sem
        # fator de assistência: com fator >1, voar nas fortes
        # do Farol batia o piloto do tom (gradiente invertido,
        # regressão de curvas) -- medido e rejeitado.
        drop = 0.5 - self._slide_after(0.5, True)
        self.assertAlmostEqual(drop, 0.0825, places=6)
        self.assertAlmostEqual(self._slide_after(0.5, True),
                               self._slide_after(0.5, False),
                               places=9)

    def test_saturado_sem_assistencia_e_scrub(self):
        # Assinatura nunca-frear (slide 0,9): jogador e IA
        # recuperam igual (sem assistência) e a queda do slide
        # em 0,5 s é menor que a do erro moderado da IA, mesmo
        # partindo de slide maior (scrub residual).
        sat_player = self._slide_after(0.9, True)
        sat_ai = self._slide_after(0.9, False)
        self.assertAlmostEqual(sat_player, sat_ai, places=9)
        self.assertLess(0.9 - sat_player,
                        0.5 - self._slide_after(0.5, False))

    def test_comeback_fundo_lider_intacto(self):
        from kart_acessivel.race import _item_weights
        leader = _item_weights(1, 8)
        last = _item_weights(8, 8)
        # Ordem ITEMS: turbo, escudo, óleo, casco, recuperação, raio.
        self.assertEqual(leader[0], 1.0)   # turbo do líder intacto
        self.assertEqual(leader[4], 1.3)   # recuperação idem
        self.assertEqual(leader[5], 0.0)   # raio do líder: nunca
        self.assertGreaterEqual(last[0], 5.0)   # turbo do fundo
        self.assertGreaterEqual(last[4], 3.5)   # recuperação idem


if __name__ == "__main__":
    unittest.main()
