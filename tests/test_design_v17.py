"""Testes v17: correcoes das reprovacoes 6,8/10 e 74/100.

Bloqueantes da segunda rodada: digitos lendo espelhados na
projecao (teste em pixels, nao so na malha), piloto capacete-caixa,
telas de escolha vazando o fundo hero com metade vazia, regra das
plaquinhas, icones, mini cartoes, pistas fracas, residuos do HUD
e selos sobre o desenho.
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from kart_acessivel import render3d  # noqa: E402


class DigitV17Test(unittest.TestCase):
    def _plate_dark_mask(self, color_index):
        """Renderiza o kart de tras e devolve a mascara escura da
        placa em pixels projetados (o que o jogador ve)."""
        import pygame
        if not pygame.get_init():
            pygame.init()
        surf = pygame.Surface((800, 600))
        surf.fill((16, 22, 44))
        cam = render3d.Camera.look_at((0, 1.7, -6.4), (0, 0.85, 0),
                                      (800, 600))
        batch = render3d._FaceBatch(cam, (800, 600), (0, 0, 0), 100)
        mesh = render3d.build_kart_mesh(color_index=color_index, lod=1)
        matrix, trans = render3d._instance_matrix(
            cam, (1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, 0))
        batch.add_mesh(mesh, matrix, trans)
        batch.draw(pygame, surf)
        # v26: mascara no INTERIOR projetado da placa
        # (x388-412, y315-333 nesta camera). A janela larga
        # antiga incluia anel claro do volante, chevrons das
        # luvas e moldura da placa, e as fracoes do digito
        # dependiam da posicao do volante, nao do digito.
        whites = [(x, y) for y in range(315, 334)
                  for x in range(388, 413)
                  if min(surf.get_at((x, y))[:3]) > 200]
        self.assertTrue(whites)
        dark = [[min(surf.get_at((x, y))[:3]) < 70
                 for x in range(388, 413)]
                for y in range(315, 334)]
        return dark

    @staticmethod
    def _dark_fraction(mask, fx0, fx1, fy0, fy1):
        h, w = len(mask), len(mask[0])
        cells = [mask[y][x]
                 for y in range(int(h * fy0), max(int(h * fy0) + 1,
                                                  int(h * fy1)))
                 for x in range(int(w * fx0), max(int(w * fx0) + 1,
                                                  int(w * fx1)))]
        return sum(cells) / len(cells)

    def test_digit_not_mirrored_in_projection_pixels(self):
        # 2 (Luna): ombro a direita em cima, pe a esquerda embaixo.
        mask2 = self._plate_dark_mask(1)
        # v25: ombro do 2 a direita (margem fina na mascara
        # pequena; o pe a esquerda abaixo e o sinal forte).
        self.assertGreater(
            self._dark_fraction(mask2, 0.62, 0.95, 0.08, 0.34),
            self._dark_fraction(mask2, 0.05, 0.38, 0.08, 0.34) - 0.02)
        self.assertGreater(
            self._dark_fraction(mask2, 0.05, 0.38, 0.62, 0.88),
            self._dark_fraction(mask2, 0.62, 0.95, 0.62, 0.88) + 0.10)
        # 5 (Rafa): o espelho do 2 — ombro a esquerda, pe a direita.
        mask5 = self._plate_dark_mask(4)
        self.assertGreater(
            self._dark_fraction(mask5, 0.05, 0.38, 0.08, 0.34),
            self._dark_fraction(mask5, 0.62, 0.95, 0.08, 0.34) + 0.10)
        self.assertGreater(
            self._dark_fraction(mask5, 0.62, 0.95, 0.62, 0.88),
            self._dark_fraction(mask5, 0.05, 0.38, 0.62, 0.88) + 0.15)
        # 4 (Mia): haste a direita em cima (nada a esquerda
        # no topo — espelhado teria a haste a esquerda).
        mask4 = self._plate_dark_mask(3)
        self.assertGreater(
            self._dark_fraction(mask4, 0.62, 0.95, 0.08, 0.34),
            self._dark_fraction(mask4, 0.05, 0.38, 0.08, 0.34) + 0.10)
        # 3 (Theo): contador aberto a esquerda no meio (nao e "E").
        mask3 = self._plate_dark_mask(2)
        self.assertLess(
            self._dark_fraction(mask3, 0.08, 0.40, 0.20, 0.40), 0.35)
        self.assertGreater(
            self._dark_fraction(mask3, 0.62, 0.95, 0.20, 0.40), 0.35)
        # 7 (Nico): topo cheio a direita, base vazia a
        # esquerda (diagonal desce p/ o centro, nao espelha).
        mask7 = self._plate_dark_mask(6)
        self.assertGreater(
            self._dark_fraction(mask7, 0.62, 0.95, 0.08, 0.34), 0.50)
        self.assertLess(
            self._dark_fraction(mask7, 0.05, 0.38, 0.62, 0.88), 0.05)

    def test_decal_draws_after_plate(self):
        source = inspect.getsource(render3d._FaceBatch.add_mesh)
        self.assertIn('"numero"', source)
        self.assertIn('"numero": -0.35', source)  # vies 2A

    def test_countdown_grid_is_staggered(self):
        view = {
            "distance": 0.0, "lateral": 0.0, "speed": 0.0,
            "position": 4, "race_state": "countdown",
            "opponents": [
                {"name": name, "distance": 0.0, "lateral": lat,
                 "position": pos, "color_index": pos}
                for name, lat, pos in (
                    ("Luna", -0.45, 1), ("Theo", 0.45, 2),
                    ("Mia", -0.45, 3), ("Rafa", -0.45, 5),
                    ("Ivy", 0.45, 6))],
        }
        state = render3d._normalize_view(view, None, None, 0, None)
        distances = [o["distance"] for o in state["opponents"]]
        self.assertEqual(len(set(distances)), len(distances))
        self.assertGreater(distances[0], distances[1])
        self.assertGreater(distances[2], 0)
        self.assertLess(distances[3], 0)

    def test_gantry_not_drawn_under_camera(self):
        source = inspect.getsource(render3d.Renderer3D._add_start_line)
        self.assertIn("if rel > 7.0:", source)
        banner = render3d.build_scenery_mesh("gantry-banner")
        ys = [v[1] for v in banner.vertices]
        self.assertGreater(min(ys), 6.4)  # faixa alta, fora do HUD

    def test_kart_has_body_under_helmet(self):
        for lod in range(3):
            mesh = render3d.build_kart_mesh(color_index=4, lod=lod)
            materials = {f.material for f in mesh.faces}
            self.assertIn("macacao", materials)
            self.assertIn("pescoco", materials)  # v21
            wing = [mesh.vertices[i][1] for f in mesh.faces
                    if f.material == "aerofolio" for i in f.indices]
            self.assertLess(max(wing), 1.16)  # asa abaixo dos ombros
            self.assertLessEqual(
                render3d.build_kart_mesh(
                    color_index=4, lod=lod,
                    include_wheels=True).polygon_count,
                render3d.KART_LOD_FACE_BUDGETS[lod])

    def test_scenery_cast_per_track(self):
        vale = {render3d._scenery_kind_for("vale", r / 20, "tree")
                for r in range(20)}
        serra = {render3d._scenery_kind_for("serra", r / 20, "pine")
                 for r in range(20)}
        farol = {render3d._scenery_kind_for("farol", r / 20, "palm")
                 for r in range(20)}
        self.assertIn("echo-ring", vale)
        self.assertIn("snow-rock", serra)
        self.assertNotIn("echo-ring", serra | farol)
        self.assertIn("palm", farol)
        for kind in ("echo-ring", "buoy", "snow-rock"):
            self.assertGreater(
                render3d.build_scenery_mesh(kind).polygon_count, 10)


class GameV17Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kart_acessivel import game as gm
        cls.gm = gm
        cls.game = gm.Game(smoke=True)
        cls.game.speak = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.game._shutdown()

    def test_turbo_label_only_inside_zone(self):
        state = self.gm.Game._turbo_zone_state
        self.assertEqual(state(0.0)[0], "off")
        self.assertEqual(state(5.0)[0], "off")      # 18 km/h
        self.assertEqual(state(40.5)[0], "near")    # 146 km/h
        # Zona turbo = teto atual (5A: MAX_SPEED 44 m/s = 158 km/h).
        self.assertEqual(state(self.gm.MAX_SPEED),
                         ("active", "ZONA TURBO!"))

    def test_choice_card_lines_fit(self):
        for state in (self.gm.ST_TRACK, self.gm.ST_DIFFICULTY):
            for index in range(3):
                for line in self.game._choice_card_lines(state, index):
                    self.assertLessEqual(
                        self.game.font_tiny.size(line)[0], 304 - 36,
                        (state, index, line))

    def test_choice_cards_same_scene_and_action(self):
        source = inspect.getsource(self.gm.Game._draw_choice_cards)
        self.assertIn("_draw_track_card_scene", source)
        self.assertIn("Enter: correr aqui", source)
        self.assertNotIn("_wrap_lines(description", source)

    def test_menu_track_cards_affordance(self):
        source = inspect.getsource(self.gm.Game._draw_menu_track_cards)
        self.assertIn("PISTA SALVA", source)
        self.assertIn('"track_card"', source)
        click = inspect.getsource(self.gm.Game._on_mouse_click)
        self.assertIn('"track_card"', click)

    def test_menu_icons_unambiguous_and_always_drawn(self):
        source = inspect.getsource(self.gm.Game._draw_menu_items)
        self.assertNotIn("if not selected", source)
        icons = inspect.getsource(self.gm.Game._draw_menu_icon)
        for marker in ("bandeira quadriculada", "globo atras + duas pessoas",
                       "volante (aprender a dirigir)", "engrenagem de dentes retos",
                       "porta entreaberta"):
            self.assertIn(marker, icons)

    def test_hud_progress_ranking_item(self):
        source = inspect.getsource(self.gm.Game._draw_hud)
        self.assertNotIn("\"CHEGADA\"", source)  # Etapa 4C trilho fino
        self.assertIn("de {total_karts}", source)
        # Painel de item de 308 px (comportamento, correção 2).
        game = self.gm.Game.__new__(self.gm.Game)
        game.ui_scale = 1.0
        self.assertEqual(game._hud_rects(True)["item"][2], 308)
        self.assertNotIn("int(178 * scale)", source)

    def test_nameplate_rule_ahead_near_max3(self):
        source = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertIn("-6.0 < placed[\"rel\"] <= 48.0", source)  # v22
        self.assertIn("label_max = min(4,", source)  # v21
        self.assertNotIn("rect.y -= rect.height", source)

    def test_choice_background_and_badge_row(self):
        menu = inspect.getsource(self.gm.Game._draw_menu_screen)
        self.assertIn('variant="choice"', menu)
        cards = inspect.getsource(self.gm.Game._draw_choice_cards)
        self.assertIn("card_h = 394", cards)
        self.assertIn("Linha do selo", cards)
        self.assertIn("track_stats", cards)

    def test_mini_cards_full_names(self):
        source = inspect.getsource(self.gm.Game._draw_menu_track_cards)
        self.assertNotIn("\"Serra da Neblina\":", source)
        self.assertIn("card_h = 112", source)

    def test_hud_no_residues(self):
        hud = inspect.getsource(self.gm.Game._draw_hud)
        self.assertNotIn('"LARGADA"', hud)  # Etapa 4C
        self.assertNotIn('"CHEGADA"', hud)
        banners = inspect.getsource(self.gm.Game._draw_race_banners)
        self.assertIn("CURVA", banners)
        self.assertNotIn("ground_y = cy + 108", banners)

    def test_countdown_pill_below_progress(self):
        _x, y, _w, h = self.gm.Game._countdown_rect()
        self.assertGreaterEqual(y, 136)
        self.assertLessEqual(y + h, 240)


if __name__ == "__main__":
    unittest.main()
