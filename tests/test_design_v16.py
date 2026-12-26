"""Testes v16: correcoes do juiz de design (6,3/10 na v15).

P0: velocimetro colidia com o rotulo da zona turbo; pistas sem
identidade (farol/neblina) e cartoes abstratos; texto do cartao
nao pode estourar. P1: capacete da corrida diferente do menu,
numeros duplicados, HUD redundante, placas de curva flutuando,
contagem cobrindo a cena e menu com dois focos.
"""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from kart_acessivel import art, render3d  # noqa: E402


def _overlap(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


class GameV16Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kart_acessivel import game as gm
        cls.gm = gm
        cls.game = gm.Game(smoke=True)
        cls.game.speak = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.game._shutdown()

    def test_speedometer_label_never_collides_with_number(self):
        # P0: nem com 3 digitos (146/151 do print) nem com 4.
        for text in ("0", "18", "146", "151", "9999"):
            layout = self.game._speed_cluster_layout(1024, 84, text)
            for key in ("label", "tag"):
                self.assertFalse(
                    _overlap(layout[key], layout["number"]),
                    (text, key, layout))
                self.assertFalse(
                    _overlap(layout[key], layout["unit"]),
                    (text, key, layout))
            self.assertFalse(_overlap(layout["number"], layout["bar"]))
            # Tudo dentro da faixa superior, sem vazar da tela.
            for rect in layout.values():
                self.assertGreaterEqual(rect[0], 0)
                self.assertLessEqual(rect[0] + rect[2], 1024)
                self.assertLessEqual(rect[1] + rect[3], 84)

    def test_countdown_pill_does_not_cover_scene(self):
        x, y, w, h = self.gm.Game._countdown_rect()
        self.assertLessEqual(h, 110)
        self.assertLessEqual(y + h, 240)  # acima da grade/pista
        self.assertLess(w, 440)

    def test_hud_has_no_redundant_labels(self):
        import inspect
        source = inspect.getsource(self.gm.Game._draw_hud)
        self.assertNotIn("PROGRESSO DA CORRIDA", source)
        self.assertNotIn("% da corrida", source)
        self.assertNotIn("POSIÇÕES", source)
        self.assertNotIn('"ITEM: nenhum"', source)

    def test_curve_sign_is_grounded(self):
        import inspect
        source = inspect.getsource(self.gm.Game._draw_race_banners)
        self.assertIn("ground_y", source)  # poste ate o chao
        self.assertNotIn("cy = 250", source)


if __name__ == "__main__":
    unittest.main()
