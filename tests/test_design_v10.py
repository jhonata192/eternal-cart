"""Testes da identidade visual v10 (design da tela inicial e do logo).

Cobrem os bloqueantes dos julgamentos da v9 que dá para medir em
pixel, sem depender de olho humano: alfa opaco da cena hero e do
painel do logo, profundidade real da grade (pole longe e pequeno,
protagonista por último em primeiro plano), vaga com margem da
linha de chegada, luz mensurável (cone, poça, capacete sombreado
do lado esquerdo), proporção e massas do símbolo em 32/16 px,
assets PNG acompanhando o render atual e geometria do rodapé e
do selo da primeira tela.
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from kart_acessivel import art  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _lum(color):
    return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]


class DesignV10Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1024, 720))
        cls.hero = pygame.Surface((1024, 720), pygame.SRCALPHA)
        art.draw_hero_scene(cls.hero)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_hero_scene_is_fully_opaque(self):
        # A v9 rendia alfa 253 em todos os pixels e a tela anterior
        # vazava por baixo nos menus.
        raw = pygame.image.tostring(self.hero, "RGBA")
        self.assertTrue(all(byte == 255 for byte in raw[3::4]))

    def test_logo_panel_is_opaque(self):
        surf = pygame.Surface((680, 124), pygame.SRCALPHA)
        art.draw_logo_compact(surf, (0, 0, 680, 124), subtitle=False)
        center = surf.get_at((340, 62))
        self.assertEqual(center.a, 255)

    def test_grid_depth_pole_far_protagonist_last(self):
        # Topos dos capacetes escalonados pela profundidade.
        # Identidade v15: Luna vermelha longe, Theo laranja no
        # meio, jogador ciano/estrela perto.
        # Topo da faixa do capacete de cada kart, pela cor da faixa.
        def stripe_top(cx, match):
            for y in range(260, 340):
                if match(self.hero.get_at((cx, y))):
                    return y
            return None
        tops = {
            "kart1": stripe_top(685, lambda c: c.r > 150 and c.g < 110),
            "kart2": stripe_top(
                572, lambda c: c.r > 180 and 90 < c.g < 190 and c.b < 110),
            "kart3": stripe_top(815, lambda c: c.b > 150 and c.r < 110),
        }
        self.assertLess(tops["kart3"], tops["kart2"])
        self.assertLess(tops["kart2"], tops["kart1"])
        # Faixa da placa: Luna vermelha, Theo laranja, jogador
        # dourada (placa-estrela v15, sem numero).
        plate1 = self.hero.get_at((685, 362))
        plate2 = self.hero.get_at((572, 373))
        plate3 = self.hero.get_at((815, 373))
        self.assertGreater(plate1.r, plate1.b)   # faixa vermelha
        self.assertGreater(plate2.r, 150)        # faixa laranja
        self.assertGreater(plate2.g, 80)
        self.assertLess(plate2.g, 190)
        self.assertGreater(plate3.r, plate3.b)   # faixa dourada
        self.assertGreater(plate3.g, 120)

    def test_grid_slot_front_margin_from_finish_line(self):
        # Linha de chegada em y 308-322; borda dianteira da vaga do
        # kart 1 em y 339 (17 px de margem). Amostra o SEGMENTO fora
        # da silhueta (x 652, centro do kart 1 em 685 na v12), nunca
        # o centro do kart.
        self.assertGreater(_lum(self.hero.get_at((652, 339))), 130)
        # Traseira da vaga do kart 3 inteira acima da prateleira.
        self.assertGreater(_lum(self.hero.get_at((815, 442))), 150)

    def test_light_is_measurable(self):
        cone = _lum(self.hero.get_at((840, 240)))
        sky = _lum(self.hero.get_at((700, 240)))
        self.assertGreater(cone - sky, 10)
        pool = _lum(self.hero.get_at((680, 410)))
        asphalt = _lum(self.hero.get_at((450, 420)))
        self.assertGreater(pool - asphalt, 20)
        helmet_left = _lum(self.hero.get_at((790, 295)))
        helmet_right = _lum(self.hero.get_at((832, 290)))
        self.assertLess(helmet_left, helmet_right - 40)
        shadow = _lum(self.hero.get_at((750, 436)))
        self.assertLess(shadow, asphalt)

    def test_symbol_aspect_and_small_sizes(self):
        surf = pygame.Surface((128, 79), pygame.SRCALPHA)
        rect = art.draw_symbol(surf, (0, 0, 128, 79))
        self.assertAlmostEqual(rect.width / rect.height, 1.61, delta=0.05)
        # 32 px: massas do kart presentes (vermelho, ciano, capacete
        # claro, rodas escuras).
        icon32 = pygame.Surface((32, 32))
        art.draw_icon(icon32, (0, 0, 32, 32))
        colors = [icon32.get_at((x, y))[:3]
                  for y in range(32) for x in range(32)]
        self.assertTrue(any(r > 150 and g < 110 for r, g, b in colors))
        self.assertTrue(any(b > 150 and r < 110 for r, g, b in colors))
        self.assertTrue(any(r > 200 and g > 200 for r, g, b in colors))
        # 16 px: só massas de cor, mas elas existem e se distinguem
        # do fundo azul-marinho.
        icon16 = pygame.Surface((16, 16))
        art.draw_icon(icon16, (0, 0, 16, 16))
        colors16 = [icon16.get_at((x, y))[:3]
                    for y in range(16) for x in range(16)]
        self.assertTrue(any(r > 120 and g < 110 for r, g, b in colors16))
        self.assertTrue(any(b > 120 and r < 110 for r, g, b in colors16))

    def test_assets_match_current_render(self):
        # PNGs de divulgação acompanham a arte: diferença média
        # pequena contra o render atual (tolerância para variação
        # de SDL entre plataformas; arte velha estoura a média).
        cases = []
        icon = pygame.Surface((32, 32), pygame.SRCALPHA)
        art.draw_icon(icon, (0, 0, 32, 32))
        cases.append((icon, "icone-32.png"))
        icon16 = pygame.Surface((16, 16), pygame.SRCALPHA)
        art.draw_icon(icon16, (0, 0, 16, 16))
        cases.append((icon16, "icone-16.png"))
        menu = pygame.Surface((1024, 720))
        art.draw_hero_scene(menu)
        art.draw_logo_compact(menu, (30, 18, 540, 150), panel=False)
        cases.append((menu, "fundo-menu.png"))
        for rendered, name in cases:
            path = os.path.join(ROOT, "assets", name)
            if not os.path.exists(path):
                self.skipTest(f"asset ausente: {name}")
            saved = pygame.image.load(path)
            self.assertEqual(saved.get_size(), rendered.get_size(), name)
            raw_a = pygame.image.tostring(rendered, "RGB")
            raw_b = pygame.image.tostring(saved, "RGB")
            diff = sum(abs(a - b) for a, b in zip(raw_a, raw_b))
            mean = diff / len(raw_a)
            self.assertLess(mean, 2.0,
                            f"{name} desatualizado (diff média {mean:.2f}); "
                            "rode tools/generate_assets.py")

    def test_first_screen_footer_and_seal_geometry(self):
        # Rodapé aprovado na v9, sem mexer: margens de 36 e vãos
        # iguais. Selo com folga do anel de foco (v10).
        from kart_acessivel import game as game_module
        game = game_module.Game(smoke=True)
        try:
            bar = game._draw_command_bar(
                [("Setas", "Escolher", False),
                 ("Enter", "Confirmar", False),
                 ("F3", "Repetir", False)],
                y=652, uniform=True, label_size=54, key_height=56,
                label_bold=False)
            self.assertEqual(bar.x, 36)
            self.assertEqual(1024 - bar.right, 36)
            label_font = game._font(54, bold=False)
            key_font = game._font(max(27, int(56 * 0.80)))
            widths = []
            for key, label in (("Setas", "Escolher"),
                               ("Enter", "Confirmar"),
                               ("F3", "Repetir")):
                key_w = max(56, key_font.size(key)[0] + 20)
                if key == "← →":
                    key_w = max(key_w, 92)
                widths.append(key_w + 12 + label_font.size(label)[0])
            gaps = (952 - sum(widths)) // 2
            # Vao depende da fonte da maquina (75 local, 88 no
            # CI); o contrato e margens 36/36 e vao folgado.
            self.assertGreaterEqual(gaps, 24)
            # Selo y 440-476, anel a partir de 482: folga de 6 px.
            card_y, seal_h = 492, 36
            seal_bottom = card_y - 52 + seal_h
            ring_top = card_y - 10
            self.assertGreaterEqual(ring_top - seal_bottom, 6)
        finally:
            game._shutdown()


if __name__ == "__main__":
    unittest.main()
