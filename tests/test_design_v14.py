"""Testes v14: bloqueantes do juiz de design (5,2/10 na v13).

Primeira tela sem SIM/NÃO no print (captura sem menu) e 40%
vazia, hero reaproveitado, teclas inconsistentes, HUD denso,
kart-caixa com placa gigante e oponentes ilegíveis à distância.
"""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from kart_acessivel import art, render3d  # noqa: E402


class FirstScreenV14Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kart_acessivel import game as gm
        cls.gm = gm
        cls.game = gm.Game(smoke=True)
        cls.game.speak = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.game._shutdown()

    def test_cards_always_drawn_even_without_menu(self):
        game = self.game
        game._speech_available = lambda: False
        game._show_accessibility_question()
        game.menu = None  # o erro de captura da v13
        game._draw()
        # Cartões SIM (x36) e NÃO (x528), y492-636: fundo do cartão
        # focado/não focado presente nos dois, nunca prateleira vazia.
        for x in (200, 700):
            px = game.screen.get_at((x, 620))[:3]
            self.assertGreater(sum(px), 90, (x, px))
        # Anel dourado do foco no SIM.
        ring = game.screen.get_at((36, 492))[:3]
        self.assertGreater(ring[0], 180)
        self.assertGreater(ring[1], 120)

    def test_hero_primeira_differs_from_menu(self):
        pygame.init()
        pygame.display.set_mode((1024, 720))
        a = pygame.Surface((1024, 720))
        b = pygame.Surface((1024, 720))
        art.draw_hero_scene(a, variant="menu")
        art.draw_hero_scene(b, variant="primeira")
        diff = sum(1 for y in range(0, 448, 4) for x in range(0, 1024, 4)
                   if a.get_at((x, y))[:3] != b.get_at((x, y))[:3])
        self.assertGreater(diff, 3000)

    def test_note_text_inside_panel(self):
        game = self.game
        game._speech_available = lambda: False
        game._show_accessibility_question()
        game._draw()
        # Borda direita da nota em x468: fora dela, céu/pista, sem
        # texto branco vazando (amostra na faixa das linhas).
        for y in (268, 292):
            px = game.screen.get_at((486, y))[:3]
            self.assertLess(sum(px), 420, (y, px))


class KartHudV14Test(unittest.TestCase):
    def test_number_plate_discreet(self):
        # Oponente (jogador v15 tem placa-estrela, sem numero).
        mesh = render3d.build_kart_mesh(color_index=1, lod=0)
        plate = [f for f in mesh.faces if f.material == "placa-numero"]
        self.assertTrue(plate)
        xs = [mesh.vertices[i][0] for f in plate for i in f.indices]
        ys = [mesh.vertices[i][1] for f in plate for i in f.indices]
        self.assertLessEqual(max(xs) - min(xs), 0.40)
        self.assertLessEqual(max(ys) - min(ys), 0.33)

    def test_identity_materials_emissive(self):
        for material in ("capacete", "lanterna", "pneu-faixa"):
            self.assertIn(material, render3d._EMISSIVE_MATERIALS)

    def test_anatomy_materials_present_lod0(self):
        mesh = render3d.build_kart_mesh(lod=0)
        materials = {f.material for f in mesh.faces}
        for material in ("grade-motor", "lanterna", "difusor",
                         "eixo-traseiro", "gola"):  # v23 sem bloco escuro
            self.assertIn(material, materials)

    def test_label_position_rank_fallback(self):
        state = render3d._normalize_view(
            {"distance": 100.0, "opponents": [
                {"name": "Luna", "distance": 130.0, "lateral": 0.0},
                {"name": "Theo", "distance": 90.0, "lateral": 0.0}]},
            None, None, 0, None)
        positions = {o["name"]: o["position"]
                     for o in state["opponents"]}
        self.assertEqual(positions, {"Luna": 1, "Theo": 3})


if __name__ == "__main__":
    unittest.main()
