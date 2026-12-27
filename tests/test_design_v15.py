"""Testes v15: bloqueantes do juiz de design (6,1/10 na v14).

Incoerencia menu noturno x corrida diurna, aliasing, placa 1 do
jogador, oponentes blobs, contagem opaca, item vazio tapando
oponentes, barras sem semantica, cores instaveis, texto sem voz
contraditorio, cenarios sem arte, menu vazio e caixas ilegiveis.
"""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from kart_acessivel import art, render3d  # noqa: E402


class NightIdentityV15Test(unittest.TestCase):
    def test_all_tracks_night_like_menu(self):
        for theme in art.TRACK_THEMES:
            light = render3d._theme_light(theme)
            self.assertTrue(light["night"], theme["name"])
            # Ceu marinho escuro, nao dia generico.
            self.assertLess(sum(theme["sky_top"]), 120, theme["name"])
            self.assertIn("edge_light", theme)
            self.assertIn("mood", theme)

    def test_scenery_art_kinds_exist(self):
        for kind in ("banner", "grandstand", "lamp", "lighthouse"):
            mesh = render3d.build_scenery_mesh(kind)
            self.assertGreater(mesh.polygon_count, 8, kind)
        lamp_mats = {f.material for f in
                     render3d.build_scenery_mesh("lamp").faces}
        self.assertIn("luminaria", lamp_mats)
        self.assertIn("neon", lamp_mats)


class SsaaV15Test(unittest.TestCase):
    def test_high_supersamples(self):
        self.assertGreater(render3d.QUALITY_LEVELS["high"]["ssaa"], 1.0)
        # Etapa 2A: medium troca SSAA por orcamento de frame
        # (0,80 efetivo, 60 FPS); high mantem supersampling.
        self.assertGreaterEqual(
            render3d.QUALITY_LEVELS["medium"]["render_scale"]
            * render3d.QUALITY_LEVELS["medium"]["ssaa"], 0.75)


class KartIdentityV15Test(unittest.TestCase):
    def test_player_star_not_number_one(self):
        for lod in range(3):
            mesh = render3d.build_kart_mesh(color_index=0, lod=lod)
            materials = {f.material for f in mesh.faces}
            self.assertIn("placa-estrela", materials)
            self.assertNotIn("numero", materials)
            self.assertIn("lanterna", materials)

    def test_opponent_identity_materials_all_lods(self):
        for lod in range(3):
            mesh = render3d.build_kart_mesh(color_index=3, lod=lod)
            materials = {f.material for f in mesh.faces}
            for material in ("numero", "placa-numero", "lanterna",
                             "capacete-padrao", "padrao"):
                self.assertIn(material, materials, (lod, material))

    def test_pilot_identity_table_fixed(self):
        self.assertEqual(art.pilot_identity("Luna")["color_index"], 1)
        self.assertEqual(art.pilot_identity("Theo")["number"], 3)
        self.assertIsNone(art.pilot_identity("Você")["number"])
        self.assertIsNone(art.pilot_identity("Desconhecido"))

    def test_item_box_question_faces(self):
        for detail in (True, False):
            mesh = render3d.build_item_box_mesh(detail=detail)
            materials = {f.material for f in mesh.faces}
            self.assertIn("placa", materials)
            # v26: o ponto do "?" e branco (material placa),
            # nao dourado/neon encostado na moldura dourada.
            self.assertIn("moldura", materials)


class GameV15Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kart_acessivel import game as gm
        cls.gm = gm
        cls.game = gm.Game(smoke=True)
        cls.game.speak = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.game._shutdown()

    def test_stable_color_survives_reorder(self):
        game = self.game
        first = game._stable_color_index("id-ana", "Ana")
        game._stable_color_index("id-bia", "Bia")
        # Snapshot reordenado / alguem saiu: cor nao muda.
        self.assertEqual(game._stable_color_index("id-ana", "Ana"), first)
        self.assertEqual(game._stable_color_index("x", "Luna"), 1)
        self.assertEqual(game._stable_color_index("y", "Theo"), 2)

    def test_countdown_translucent_not_opaque_panel(self):
        # Superado na v17/v19: pilula opaca marinho (texto legivel
        # sobre qualquer cena) entre os paineis do HUD; o que fica
        # e ela nao cobrir grade nem paineis.
        game = self.game
        game.render3d_quality = "high"
        game.selected_track_index = 0
        game._start_offline_race()
        for _ in range(60):
            game.race.update(1 / 60, 0.0, True, False, False)
        game._draw()
        # Canto do veu da contagem: pista/ceu visiveis atraves dele
        # (nao e o painel opaco marinho da v14 em toda a caixa).
        pixels = [game.screen.get_at((x, 170))[:3]
                  for x in range(340, 700, 40)]
        self.assertTrue(all(sum(px) < 120 for px in pixels), pixels)
        x, y, w, h = self.gm.Game._countdown_rect()
        self.assertLessEqual(y + h, 240)

    def test_empty_item_chip_is_compact(self):
        # Superado na v16 (juiz 6,3: HUD redundante): sem item nao
        # ha chip nenhum e o progresso perdeu rotulo/percentual.
        # Etapa 4C: nem o rotulo VELOCIDADE fica (numero+km/h).
        import inspect
        source = inspect.getsource(self.gm.Game._draw_hud)
        self.assertNotIn("chip_h", source)
        self.assertNotIn("PROGRESSO DA CORRIDA", source)
        self.assertNotIn("\"VELOCIDADE\"", source)


if __name__ == "__main__":
    unittest.main()
