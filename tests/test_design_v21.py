"""v21: correcoes dos bloqueantes 93/100 da v20.

Anatomia do piloto como no hero, pistas distintas, caixas sem
oclusao, etiquetas consistentes, progresso inequivoco, menu sem
mastro vazando, HUD leve e leitura em cinza por forma/texto.
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import art, render3d, game as gm  # noqa: E402


class V21KartTest(unittest.TestCase):
    def test_pilot_anatomy_all_near_lods_within_budget(self):
        for lod in range(3):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))
        for lod in (0, 1):
            mesh = render3d.build_kart_mesh(color_index=3, lod=lod)
            materials = {f.material for f in mesh.faces}
            # Bracos/mangas/maos/volante/pescoco legiveis tambem
            # no oponente perto (LOD1), nao so no jogador.
            for needed in ("manga", "cotovelo", "luva", "volante",
                           "pescoco", "ombro", "faixa-costas"):
                self.assertIn(needed, materials, (lod, needed))
        src = inspect.getsource(render3d.build_kart_mesh)
        # Sem macacao cinza-bloco e sem blocos pretos sob o capacete.
        self.assertNotIn("(112, 138, 198)", src)
        self.assertNotIn("(172, 194, 234)", src)
        self.assertIn("suit = _blend(body, (16, 24, 56), 0.52)", src)  # v26 marinho


class V21TrackIdentityTest(unittest.TestCase):
    def test_themes_distinct(self):
        vale, serra, farol = art.TRACK_THEMES
        # Serra violeta clara, Vale teal, Farol mar ciano vivo.
        self.assertGreater(serra["sky_bottom"][0], 140)
        self.assertGreater(vale["sky_bottom"][1], 90)
        self.assertGreater(farol["sea"][2], 130)
        self.assertNotEqual(vale["sky_bottom"], serra["sky_bottom"])
        self.assertNotEqual(vale["sky_bottom"], farol["sky_bottom"])

    def test_sea_both_sides_and_echo_arch(self):
        sea_theme = art.TRACK_THEMES[2]
        self.assertLess(
            render3d._terrain_height(sea_theme, 600.0, -20.0), -0.5)
        self.assertLess(
            render3d._terrain_height(sea_theme, 600.0, 20.0), -0.5)
        arch = render3d.build_scenery_mesh("echo-arch")
        self.assertGreater(arch.polygon_count, 40)
        scenery = inspect.getsource(render3d.Renderer3D._add_scenery)
        self.assertIn('"echo-arch"', scenery)
        self.assertIn("world % 200.0", scenery)
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("VALE DO ECO", sky)          # arquibancada le
        self.assertIn("Neblina que VELA", sky)  # Serra
        self.assertIn("width * 0.82", sky)          # farol a direita
        self.assertIn("VOLUMETRICO", sky)          # v23 feixe suave

    def test_item_boxes_grounded_and_smaller(self):
        boxes = inspect.getsource(render3d.Renderer3D._add_item_boxes)
        self.assertIn("scale=1.0", boxes)  # v22
        self.assertIn("0.66 + bob", boxes)  # v23 inclinada
        self.assertIn("Sombra/anel", boxes)  # v22


class V21HudMenuTest(unittest.TestCase):
    def test_progress_no_fill_percent_by_diamond(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        self.assertNotIn("int(bar_w * player_ratio)", hud)
        self.assertNotIn("tag_x", hud)  # Etapa 4C sem tag %
        self.assertNotIn("% do percurso", hud)
        # Cinza: hachuras opostas + chip numerado na classificacao.
        self.assertIn("Hachuras:", hud)
        self.assertIn("chip_text = ", hud)
        self.assertNotIn("header_h", hud)  # Etapa 4C
        self.assertNotIn("fora da lista", hud)  # Etapa 4C

    def test_labels_include_beside_opponent(self):
        overlays = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertIn("-6.0 < placed[\"rel\"] <= 48.0", overlays)  # v22
        self.assertIn('"%dº · %s"', overlays)  # v22 numero + nome

    def test_menu_icon_fits_pill_and_card_parallelism(self):
        items = inspect.getsource(gm.Game._draw_menu_items)
        self.assertIn("size=row_height - 12", items)
        icon = inspect.getsource(gm.Game._draw_menu_icon)
        self.assertIn("k = size / 48.0", icon)
        cards = inspect.getsource(gm.Game._draw_menu_track_cards)
        self.assertIn('"eco e refletores"', cards)
        # Subtitulo fora do if do selo: todos os cartoes tem.
        self.assertLess(cards.index("moods[index]"),
                        cards.index("if index == saved"))
        mini = inspect.getsource(gm.Game._draw_track_mini_icon)
        self.assertIn("ondas de som", mini)


if __name__ == "__main__":
    unittest.main()
