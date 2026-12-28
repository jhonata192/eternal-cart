"""v19: correcoes dos bloqueantes 86/100 da v18.

Contagem sem colisao, item sem truncar, estados FOCADO x SALVA,
HUD com rotulos, kart sem asa de F1/decalque flutuante, mini
cartoes com pictograma e tipografia Arial/Liberation.
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import art, render3d, game as gm  # noqa: E402


def _overlap(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


class V19Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = gm.Game(smoke=True)
        cls.game.speak = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.game._shutdown()

    def test_countdown_parts_disjoint_inside_pill(self):
        for value in (1, 2, 3):
            parts = self.game._countdown_parts(value)
            pill = parts["pill"]
            blocks = [parts[k] for k in ("lamps", "number", "text")]
            for block in blocks:
                self.assertGreaterEqual(block[0], pill[0] + 8)
                self.assertLessEqual(block[0] + block[2],
                                     pill[0] + pill[2] - 8)
            for i, a in enumerate(blocks):
                for b in blocks[i + 1:]:
                    self.assertFalse(_overlap(a, b), (value, a, b))
        # Entre classificacao (x<=280) e item (x>=744), abaixo do
        # progresso e acima da grade.
        x, y, w, h = gm.Game._countdown_rect()
        self.assertGreaterEqual(x, 288)
        self.assertLessEqual(x + w, 736)
        self.assertGreaterEqual(y, 154)
        self.assertLessEqual(y + h, 240)

    def test_item_action_never_truncates(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        # Painel de item de 308 px (comportamento, correção 2).
        game = gm.Game.__new__(gm.Game)
        game.ui_scale = 1.0
        self.assertEqual(game._hud_rects(True)["item"][2], 308)
        self.assertIn('_draw_keycap(', hud)
        self.assertIn('"Espaço"', hud)
        self.assertNotIn('_fit_text(status', hud)
        # Tecla + "usar" cabem na coluna de texto do painel.
        font = self.game._font(27)
        key_w = max(34, font.size("Espaço")[0] + 20)
        usar_w = self.game._font(25).size("usar")[0]
        self.assertLessEqual(88 + key_w + 10 + usar_w, 308 - 12)

    def test_states_one_vocabulary(self):
        cards = inspect.getsource(gm.Game._draw_choice_cards)
        self.assertIn('"FOCADO"', cards)
        self.assertIn('badge = "SALVA"', cards)
        self.assertNotIn('"ATUAL"', cards)
        first = inspect.getsource(gm.Game._draw_accessibility_screen)
        self.assertIn('seal_text = "FOCADO"', first)
        self.assertNotIn("SELECIONADO", first)
        mini = inspect.getsource(gm.Game._draw_menu_track_cards)
        self.assertIn('"PISTA SALVA"', mini)
        self.assertIn('badge = "SALVA"', mini)

    def test_hud_every_number_labelled(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        # Etapa 4C: so rotulo onde o numero nao se explica.
        for label in ('"VOLTA {lap}/{total_laps}"', '"ITEM"',
                      '"km/h"'):
            self.assertIn(label, hud)
        self.assertEqual(
            gm.Game._turbo_zone_state(0)[1],
            "zona turbo: %d+" % round(gm.MAX_SPEED * 3.6))
        layout = self.game._speed_cluster_layout(1024, 92, "9999")
        self.assertFalse(_overlap(layout["tag"], layout["number"]))

    def test_typography_stack(self):
        self.assertIn("liberationsans", art.FONT_STACK)
        self.assertIn("arial", art.FONT_STACK)
        # Regular e bold reais, larguras diferentes.
        self.assertNotEqual(art.get_font(36, bold=True).size("Menu"),
                            art.get_font(36, bold=False).size("Menu"))

    def test_mini_cards_pictogram_not_cropped_scene(self):
        mini = inspect.getsource(gm.Game._draw_menu_track_cards)
        self.assertIn("_draw_track_mini_icon", mini)
        self.assertNotIn("_draw_track_card_scene", mini)
        self.assertIn("card_h = 112", mini)

    def test_kart_no_f1_wing_no_floating_decal(self):
        src = inspect.getsource(render3d.build_kart_mesh)
        self.assertNotIn("(1.04, 0.07, 0.4)", src)  # asa antiga
        pattern = inspect.getsource(render3d._paint_pattern)
        self.assertNotIn("1.245", pattern)  # decalque flutuante
        for lod in range(3):
            mesh = render3d.build_kart_mesh(
                lod=lod, include_wheels=True)
            self.assertLessEqual(
                len(mesh.faces), render3d.KART_LOD_FACE_BUDGETS[lod])


if __name__ == "__main__":
    unittest.main()
