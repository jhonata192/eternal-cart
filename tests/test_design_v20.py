"""v20: correcoes dos bloqueantes 89/100 da v19.

Kart sem massa blocada, cenarios com acabamento, sem oclusoes,
classificacao inequivoca, progresso legivel, menu e escolhas.
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import render3d, game as gm  # noqa: E402


class V20Test(unittest.TestCase):
    def test_kart_pilot_separates_plate_smaller(self):
        src = inspect.getsource(render3d.build_kart_mesh)
        # Macacao claro contra carroceria saturada/banco preto.
        self.assertIn("suit = _blend(body, (16, 24, 56), 0.52)", src)  # v26 marinho
        self.assertIn("suit_light = _blend(body, (255, 255, 255), 0.38)", src)  # v22
        # Manga clara para fora + cotovelo (perfil Mia/Ivy).
        self.assertIn("side * 0.86, 0.98", src)  # v26 cotovelo fora
        self.assertIn("_limb(b, shoulder, elbow", src)  # v22 braco cilindrico
        # Gola escura e faixa das costas no acento: a faixa do
        # capacete nao desce pelo banco/corpo.
        self.assertIn('"pescoco"', src)  # v21 sem gola larga
        self.assertIn('"faixa-costas"', src)  # v21/v24
        plate = inspect.getsource(render3d._number_plate)
        self.assertIn("(0.32, 0.27, 0.04)", plate)   # estrela menor
        self.assertIn("(0.36, 0.29, 0.04)", plate)   # numero menor
        self.assertNotIn("(0.44, 0.36, 0.04)", plate)
        for lod in range(3):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))

    def test_scenery_finish_no_rainbow_no_giant_palm(self):
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertNotIn("Arcos do eco no horizonte", sky)
        self.assertIn("refletores", sky)
        # Lua inteira abaixo do HUD e redesenhada sobre colinas.
        self.assertIn("height * 0.215 + moon_r + 6", sky)
        self.assertIn("width * 0.74", sky)  # Serra fora do banner
        # Feixe em camadas, nao trapezio solido.
        self.assertIn("VOLUMETRICO", sky)  # v23 feixe suave
        palm = inspect.getsource(render3d._palm)
        self.assertIn("b.cone(center, 0.30, length", palm)
        self.assertNotIn("0.62, 3.0", palm)
        ring = inspect.getsource(render3d._echo_ring)
        self.assertIn("travessa", ring)
        self.assertIn("side * 1.05, 1.9", ring)  # postes de suporte
        light = inspect.getsource(render3d._lighthouse)
        self.assertNotIn('"feixe"', light)  # sem cone cinza 3D
        scenery = inspect.getsource(render3d.Renderer3D._add_scenery)
        self.assertIn('kind == "palm" and rel < 13.0', scenery)

    def test_no_occlusions(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        # Painel baixo (cabecalho 72) nao cobre o kart ao lado.
        self.assertIn("_hud_rects", hud)  # Etapa 4C sem cabecalho
        self.assertIn("standings", hud)  # Etapa 4C compacta
        overlays = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertNotIn("halo_r", overlays)  # v22 sem disco 2D
        boxes = inspect.getsource(render3d.Renderer3D._add_item_boxes)
        self.assertIn("scale=1.0", boxes)  # v22
        render = inspect.getsource(render3d.Renderer3D.render)
        self.assertIn("rel < -3.0", render)  # sem fragmento no canto
        # Contagem nao encosta na classificacao alargada (x>=304).
        x, _y, w, _h = gm.Game._countdown_rect()
        self.assertGreaterEqual(x, 304)
        self.assertLessEqual(x + w, 736)

    def test_standings_unambiguous(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        # Etapa 4C: posicao grande + janela de 3, sem nota.
        self.assertIn("window = standings[start:start + 3]", hud)

    def test_progress_markers_big_and_spread(self):
        xs = gm.Game._progress_marker_xs([0.0] * 7, 150, 724)
        self.assertEqual(len(xs), 7)
        for a, b in zip(xs, xs[1:]):
            self.assertGreaterEqual(b - a, 16)
        xs = gm.Game._progress_marker_xs([0.5, 0.5, 0.9], 150, 724)
        self.assertGreaterEqual(xs[1] - xs[0], 16)
        self.assertLessEqual(max(xs), 150 + 724 - 10)
        hud = inspect.getsource(gm.Game._draw_hud)
        self.assertIn("_progress_marker_xs", hud)  # trilho 4C
        self.assertIn("_progress_marker_xs", hud)

    def test_menu_icon_and_mini_cards(self):
        items = inspect.getsource(gm.Game._draw_menu_items)
        self.assertIn("x + 64", items)   # icone com respiro
        self.assertIn("x + 98", items)   # rotulo idem
        mini = inspect.getsource(gm.Game._draw_menu_track_cards)
        self.assertIn("trocar pista >", mini)
        self.assertIn("card_w - 12, 60", mini)  # pictograma maior
        self.assertIn("(205, 222, 248)", mini)  # subtitulo claro

    def test_choice_cards_complete(self):
        cards = inspect.getsource(gm.Game._draw_choice_cards)
        self.assertIn("Setas: focar aqui", cards)  # barra em todos
        self.assertIn("apontando p/ a DIREITA", cards)
        lines = gm.Game._choice_card_lines(gm.ST_DIFFICULTY, 2)
        self.assertIn("sem margem para erro", lines)
        bg = inspect.getsource(gm.Game._draw_background)
        self.assertIn("height - 24 + row * 12, 12, 12", bg)


if __name__ == "__main__":
    unittest.main()
