"""Testes v12: câmera 3/4 traseira honesta + integração gameplay.

Bloqueantes da v11 medidos em pixel final, sem olho humano e sem
amostrar o objeto errado: bitola dianteira projetada menor que a
traseira com cubo metálico visível nos três karts, escapamento
sem sobrepor caixa de roda, bases do pórtico com fração visível
medida por render diferencial, gradiente do capacete com muitos
degraus e sem platô, poça quente por mediana de região, viseira
do símbolo em banda e a integração do cliente (passo fixo 1/60,
ping da caixa pelo cue_state, óleo só pelo evento).
"""

import os
import statistics
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from kart_acessivel import art  # noqa: E402


def _lum(color):
    return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]


# Centros/chão dos três karts na cena 1024x720 (grade v12).
KARTS = ((685, 388, 0.35), (572, 414, 0.55), (815, 430, 0.76))


class HeroCameraV12Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1024, 720))
        cls.hero = pygame.Surface((1024, 720))
        art.draw_hero_scene(cls.hero)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_front_track_projected_within_rear_and_hub_metal(self):
        g = art.HERO_KART_GEOM
        front_track = g["front_hidden_hub_x"] - g["front_center"]
        rear_track = 2 * g["rear_center"]
        self.assertLessEqual(front_track, rear_track)
        # Centro do cubo dianteiro visível é pixel metálico
        # (122,134,154) no render final dos três karts — não
        # luminância de lado, não intenção de desenho.
        for cx, ground, scale in KARTS:
            hx = int(cx + g["front_hub"][0] * scale)
            hy = int(ground + g["front_hub"][1] * scale)
            px = self.hero.get_at((hx, hy))[:3]
            self.assertGreater(px[2], px[0] + 15, f"cubo {(hx, hy)} {px}")
            self.assertGreater(_lum(px), 100, f"cubo {(hx, hy)} {px}")

    def test_exhaust_bbox_overlaps_no_wheel(self):
        g = art.HERO_KART_GEOM
        ex, ey = g["exhaust_center"]
        r = g["exhaust_r"]
        self.assertLessEqual(2 * r, 16)  # boca pequena, sem canhão
        exhaust = (ex - r, ey - r, ex + r, ey + r)
        wheels = {
            "dianteira": (g["front_center"] - g["front_half"],
                          g["front_top"],
                          g["front_center"] + g["front_half"],
                          g["front_base"]),
            "traseira_direita": (g["rear_center"] - g["rear_half"],
                                 g["rear_top"],
                                 g["rear_center"] + g["rear_half"], 0),
            "traseira_esquerda": (-g["rear_center"] - g["rear_half"],
                                  g["rear_top"],
                                  -g["rear_center"] + g["rear_half"], 0),
        }
        for name, wheel in wheels.items():
            overlap = not (exhaust[2] <= wheel[0]
                           or wheel[2] <= exhaust[0]
                           or exhaust[3] <= wheel[1]
                           or wheel[3] <= exhaust[1])
            self.assertFalse(overlap, f"escapamento sobrepõe {name}")

    def test_gantry_bases_visible_fraction_by_differential(self):
        # Render diferencial: repintar as bases de magenta e medir
        # que fração da caixa de cada base muda no pixel final.
        # Amostrar cor no centro provava intenção, não visibilidade
        # (o teste da v11 amostrou banco/motor).
        normal = pygame.Surface((1024, 720))
        art._draw_hero_scene_impl(normal)
        probe = pygame.Surface((1024, 720))
        art._draw_hero_scene_impl(probe, _base_probe=True)
        for x0, x1 in ((513, 559), (883, 929)):
            changed = total = 0
            for yy in range(314, 326):
                for xx in range(x0, x1):
                    total += 1
                    changed += (normal.get_at((xx, yy))[:3]
                                != probe.get_at((xx, yy))[:3])
            self.assertGreaterEqual(changed / total, 0.70,
                                    f"base x{x0}: {changed/total:.0%}")
            # Base de concreto com contraste contra o chão ao lado.
            base_lum = _lum(normal.get_at((x0 + 4, 322)))
            ground_x = x0 - 14 if x0 < 700 else x1 + 14
            ground_lum = _lum(normal.get_at((ground_x, 322)))
            self.assertGreaterEqual(base_lum - ground_lum, 25)
        # Poste contínuo até o pé: coluna central sem buraco de céu.
        for px in (536, 906):
            for yy in range(240, 326, 8):
                self.assertLess(_lum(normal.get_at((px, yy))), 110,
                                f"poste x{px} y{yy}")

    def test_helmet_gradient_steps_no_plateau(self):
        # Terço esquerdo do capacete do kart 3 (x 791-806, fora da
        # faixa central que começa em 807): muitos degraus de
        # luminância, nenhum platô maior que 4 px, monotônico.
        values = [round(_lum(self.hero.get_at((x, 302))))
                  for x in range(791, 807)]
        self.assertGreaterEqual(len(set(values)), 8, values)
        run = longest = 1
        for prev, cur in zip(values, values[1:]):
            run = run + 1 if cur == prev else 1
            longest = max(longest, run)
            self.assertGreaterEqual(cur, prev - 1, values)
        self.assertLessEqual(longest, 4, values)
        # Glow mascarado: nada claro vazando fora da elipse à
        # direita do capacete (x 845, além da borda em 842).
        self.assertLess(_lum(self.hero.get_at((848, 288))), 90)

    def test_pool_warm_by_region_median(self):
        # Mediana de região visível entre os karts 2 e 3, nunca
        # ponto único: poça quente de verdade (R-B positivo) e
        # mais clara que o asfalto fora dela.
        region = [self.hero.get_at((x, y))
                  for y in range(385, 406) for x in range(660, 711)]
        median_rb = statistics.median(c[0] - c[2] for c in region)
        median_lum = statistics.median(_lum(c) for c in region)
        self.assertGreaterEqual(median_rb, 15)
        self.assertGreater(median_lum,
                           _lum(self.hero.get_at((450, 420))) + 30)

    def test_rear_tires_keep_volume(self):
        # Regressão do aprovado: ~17% de pixels quase pretos.
        for x0, x1 in ((734, 772), (856, 894)):
            px = [_lum(self.hero.get_at((x, y)))
                  for y in range(365, 430) for x in range(x0, x1)]
            dark = sum(1 for v in px if v < 25) / len(px)
            self.assertLess(dark, 0.30, f"pneu {x0}: {dark:.0%}")

    def test_slot_front_segments_visible(self):
        for y, xs in ((339, (652, 656, 714, 718)),
                      (337, (522, 526, 618, 622))):
            bright = sum(1 for x in xs
                         if _lum(self.hero.get_at((x, y))) > 130)
            self.assertGreaterEqual(bright, 3, f"vaga y={y}")


class SymbolVisorV12Test(unittest.TestCase):
    def test_visor_band_survives_small_sizes(self):
        # Banda escura da viseira presente no quadrante dianteiro
        # do capacete em 64/32/16, com as massas de cor do símbolo.
        for size in (64, 32, 16):
            icon = pygame.Surface((size, size))
            art.draw_icon(icon, (0, 0, size, size))
            colors = [icon.get_at((x, y))[:3]
                      for y in range(size) for x in range(size)]
            self.assertTrue(any(r > 120 and g < 110
                                for r, g, b in colors), size)
            self.assertTrue(any(b > 120 and r < 110
                                for r, g, b in colors), size)


class GameplayIntegrationV12Test(unittest.TestCase):
    def setUp(self):
        from kart_acessivel import game as game_module
        self.game = game_module.Game(smoke=True)
        self.game._set_accessibility(True, save=False)
        self.spoken = []
        self.played = []
        self.game.speak = lambda text, **kw: self.spoken.append(text)
        self.game.play = lambda name, **kw: self.played.append(name)
        self.game.play_positional = \
            lambda name, d=0.0, lat=0.0, **kw: self.played.append(
                (name, d, lat, kw.get("object_id")))

    def tearDown(self):
        self.game._shutdown()

    def test_fixed_step_accumulator_calls_race_at_1_60(self):
        from kart_acessivel import game as game_module
        calls = []

        class FakeRace:
            player = None

            def update(self, dt, steer, accelerate, brake, use_item,
                       drift=False):
                calls.append((dt, use_item))
                return []

        self.game.state = game_module.ST_RACE
        self.game.race = FakeRace()
        self.game._race_accumulator = 0.0
        self.game._update_positional_audio = lambda: None
        self.game._read_driving_input = lambda: (0.0, True, False, True, False)
        # Quadro de 0,05 s = 3 passos de 1/60, item só no primeiro.
        self.game._update(0.05)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(abs(dt - 1 / 60) < 1e-9 for dt, _ in calls))
        self.assertEqual([use for _dt, use in calls],
                         [True, False, False])
        # Quadro curto acumula sem chamar; o resto completa depois.
        calls.clear()
        self.game._update(0.01)
        self.assertEqual(calls, [])
        self.game._update(0.01)
        self.assertEqual(len(calls), 1)
        # Engasgo grande: teto de 5 passos, sem espiral.
        calls.clear()
        self.game._update(1.0)
        self.assertEqual(len(calls), 5)

    def test_item_ping_uses_cue_state_box(self):
        from kart_acessivel import game as game_module
        self.game.state = game_module.ST_RACE
        self.game._race_view = lambda: {
            "race_state": "racing", "distance": 1000.0,
            "lateral": 0.1, "item": None, "opponents": [],
            "pools": [], "speed": 30.0, "track": None}
        self.game._update_skid_audio = lambda view, now: None
        self.game._update_brake_warning = lambda view: None
        self.game._update_guidance_audio = lambda view, now: None
        self.game._cue_state = lambda view: {"next_item_box": {
            "index": 7, "distance": 40.0, "lateral": -0.8,
            "side": "esquerda"}}
        self.game._item_near_last = 0.0
        self.game._update_positional_audio()
        pings = [p for p in self.played if p[0] == "item_near"]
        self.assertEqual(len(pings), 1)
        # Lateral real da caixa (-0,8 - 0,1 = -0,9), não a conta
        # antiga de caixa a cada 400 m em -0,55/0/0,55.
        self.assertAlmostEqual(pings[0][2], -0.9)
        self.assertEqual(pings[0][3], "item_box:7")
        # Sem cue, nenhum ping inventado.
        self.played.clear()
        self.game._cue_state = lambda view: None
        self.game._item_near_last = 0.0
        self.game._update_positional_audio()
        self.assertEqual([p for p in self.played
                          if p[0] == "item_near"], [])

    def test_oil_warned_once_by_event_not_polling(self):
        from kart_acessivel import game as game_module
        self.game.state = game_module.ST_RACE
        # Poça no caminho no view: o polling antigo falava aqui.
        self.game._race_view = lambda: {
            "race_state": "racing", "distance": 1000.0,
            "lateral": 0.0, "item": "turbo", "opponents": [],
            "pools": [{"distance": 1030.0, "lateral": 0.0}],
            "speed": 30.0, "track": None}
        self.game._update_skid_audio = lambda view, now: None
        self.game._update_brake_warning = lambda view: None
        self.game._update_guidance_audio = lambda view, now: None
        self.game._cue_state = lambda view: None
        self.game._update_positional_audio()
        self.assertFalse(any("Óleo" in text for text in self.spoken))
        # O evento da simulação avisa uma vez, com lado/distância.
        self.game._handle_race_event(
            ("oil_ahead", {"side": "esquerda", "distance": 30.0,
                           "lateral": -0.4}))
        oil = [text for text in self.spoken if "Óleo" in text]
        self.assertEqual(len(oil), 1)
        self.assertIn("30 metros", oil[0])


if __name__ == "__main__":
    unittest.main()
