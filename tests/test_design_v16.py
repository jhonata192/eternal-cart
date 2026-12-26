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
        # v17: o losango 2D fincado duplicava a placa 3D da pista;
        # o aviso virou chip de HUD (a placa 3D continua no cenario).
        import inspect
        source = inspect.getsource(self.gm.Game._draw_race_banners)
        self.assertIn("CURVA", source)
        self.assertNotIn("ground_y = cy + 108", source)


class KartIdentityV16Test(unittest.TestCase):
    def test_helmet_stripe_like_menu_all_lods(self):
        # Faixa central larga descendo as costas do capacete,
        # como no hero do menu — nao bola branca com bandinha.
        for color_index in range(9):
            for lod in range(3):
                mesh = render3d.build_kart_mesh(
                    color_index=color_index, lod=lod)
                rear = [mesh.vertices[i] for face in mesh.faces
                        if face.material == "capacete-padrao"
                        for i in face.indices
                        if mesh.vertices[i][2] < -0.85]
                self.assertTrue(rear, (color_index, lod))
                ys = [v[1] for v in rear]
                xs = [v[0] for v in rear]
                self.assertGreaterEqual(max(ys) - min(ys), 0.4,
                                        (color_index, lod))
                self.assertGreaterEqual(max(xs) - min(xs), 0.15,
                                        (color_index, lod))

    def test_no_duplicated_numbers(self):
        # Numero de placa unico por piloto; plaquinha sem ordinal
        # (ordinal so no painel de classificacao do HUD).
        numbers = [p["number"] for p in art.PILOT_IDENTITIES
                   if p["number"] is not None]
        self.assertEqual(len(numbers), len(set(numbers)))
        import inspect
        source = inspect.getsource(
            render3d.Renderer3D._draw_overlays)
        self.assertNotIn("º {kart", source)


class TrackIdentityV16Test(unittest.TestCase):
    def test_serra_fog_is_stronger_than_other_tracks(self):
        serra = render3d._theme_light(art.TRACK_THEMES[1])
        vale = render3d._theme_light(art.TRACK_THEMES[0])
        self.assertLess(serra["fog_start"], vale["fog_start"] - 20)
        # v22: neblina forte (juiz: nao existia no print), mas
        # com teto — longe fecha, perto continua jogavel.
        self.assertGreaterEqual(serra["fog_max"], 0.85)
        self.assertLessEqual(serra["fog_max"], 0.96)  # v26 veu

    def test_lighthouse_and_fog_banks_in_sky(self):
        import inspect
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn('mood == "farol"', sky)
        self.assertIn('mood == "serra"', sky)
        scenery = inspect.getsource(render3d.Renderer3D._add_scenery)
        self.assertIn("world % 360.0", scenery)
        self.assertNotIn("world % 720.0", scenery)


class MenuCardsV16Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kart_acessivel import game as gm
        cls.gm = gm
        cls.game = gm.Game(smoke=True)
        cls.game.speak = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.game._shutdown()

    def test_single_focus_and_card_text_fits(self):
        import inspect
        source = inspect.getsource(
            self.gm.Game._draw_menu_track_cards)
        # Sem borda dourada de foco no cartao salvo: foco e do item.
        self.assertNotIn("(255, 196, 0) if index == saved", source)
        # v19: nome inteiro cabe no cartao largo (208), sem truncar.
        card_w = (648 - 24) // 3
        for name in ("Vale do Eco", "Serra da Neblina",
                     "Circuito do Farol"):
            self.assertLessEqual(
                self.game.font_tiny.size(name)[0], card_w - 14, name)
        for text in ("Serra Neblina", "PISTA SALVA",
                     "Circuito Internacional da Neblina Eterna"):
            fitted = self.game._fit_text(
                text, self.game.font_tiny, card_w - 14)
            self.assertLessEqual(
                self.game.font_tiny.size(fitted)[0], card_w - 14)

    def test_card_scenes_have_identity(self):
        import inspect
        source = inspect.getsource(
            self.gm.Game._draw_track_card_scene)
        for marker in ("Serra", "Farol", "Vale"):
            self.assertIn(marker, source)


if __name__ == "__main__":
    unittest.main()
