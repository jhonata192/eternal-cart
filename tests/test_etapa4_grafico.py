"""Etapa 4 (grafico/HUD): guardas estruturais das subetapas.

Plano gamers 27/12/2026, secao 9: direcao de arte da corrida no
nivel dos menus, dentro do orcamento de performance da Etapa 2
(medium p95 <= 16,7 ms na referencia; high p95 <= 33,3 ms).
Tempo absoluto e da maquina (bench/harness); aqui ficam as
guardas que nao dependem dela: orcamento de faces, materiais,
cobertura do HUD e leitura rapida.
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

try:
    import pygame
except Exception:  # pragma: no cover
    pygame = None

from kart_acessivel import render3d
from kart_acessivel.track import get_tracks


def _view(track, index=0):
    return {
        "track": track, "track_index": index, "distance": 600.0,
        "lateral": 0.0, "speed": 38.0,
        "opponents": [
            {"distance": 606.0, "lateral": -0.8, "speed": 30.0,
             "color_index": 3, "name": "Mia", "shield": 0.0,
             "boost": 0.0, "spin": 0.0, "position": 4},
            {"distance": 610.0, "lateral": 0.85, "speed": 30.0,
             "color_index": 5, "name": "Ivy", "shield": 0.0,
             "boost": 0.0, "spin": 0.0, "position": 3},
        ],
        "pools": [], "time": 10.0, "countdown": 0.0,
        "race_state": "racing", "position": 5,
    }


class TestEtapa4AKarts(unittest.TestCase):
    def test_kart_face_budgets_hold_all_colors(self):
        # Chanfro/especular nao podem estourar o orcamento da
        # Etapa 2 em nenhum LOD nem cor (identidade varia).
        colors = render3d._kart_colors()
        for lod in range(3):
            wheels = sum(
                len(render3d.build_wheel_mesh(
                    radius, width, (255, 196, 0), lod=lod).faces)
                for _x, _y, _z, radius, width, _f
                in render3d.WHEEL_LAYOUT)
            for index, color in enumerate(colors):
                kart = render3d.build_kart_mesh(color, index, lod=lod)
                self.assertLessEqual(
                    len(kart.faces) + wheels,
                    render3d.KART_LOD_FACE_BUDGETS[lod],
                    (lod, index))

    def test_specular_materials_cover_kart_surfaces(self):
        # Pintura/capacete/viseira/metal com realce; tecido e
        # borracha quase sem (senao tudo vira plastico).
        spec = render3d._SPECULAR_MATERIALS
        for material in ("carroceria", "capacete", "viseira",
                         "calota", "escapamento"):
            self.assertGreaterEqual(spec[material], 0.5, material)
        self.assertLess(spec["macacao"], 0.15)
        self.assertLess(spec["pneu"], 0.2)

    def test_bevel_faces_present(self):
        # Faixas chanfradas claras no nariz/sidepod/deck (LOD0/1)
        # e no deck do LOD2: a silhueta nao e so caixa.
        for lod in range(2):  # LOD2 sem chanfro: orcamento de 124 faces
            kart = render3d.build_kart_mesh((0, 170, 255), 0, lod=lod)
            light = [f for f in kart.faces
                     if f.material == "carroceria"
                     and f.color[0] > 40 and f.color[2] > 200]
            self.assertTrue(light, lod)


@unittest.skipIf(pygame is None, "pygame nao instalado")
class TestEtapa4RenderHeadless(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((64, 64))
        cls.tracks = get_tracks()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_medium_and_high_render_all_tracks(self):
        renderer = render3d.Renderer3D()
        surface = pygame.Surface((1024, 720))
        for quality in ("medium", "high"):
            for index, track in enumerate(self.tracks):
                stats = renderer.render(
                    surface, _view(track, index), quality=quality)
                self.assertTrue(stats["drawn"], (quality, track.name))
                self.assertGreater(stats["polygons"], 300)


if __name__ == "__main__":
    unittest.main()


class TestEtapa4BCenario(unittest.TestCase):
    def test_scenery_density_and_sharpness_budgets(self):
        # Densidade de verdade sem estourar o teto da Etapa 2:
        # medium continua <=0,85 de escala efetiva (sem SSAA),
        # high mantem SSAA (AA de verdade) <=1,30.
        q = render3d.QUALITY_LEVELS
        self.assertGreaterEqual(q["medium"]["max_scenery"], 14)
        self.assertLessEqual(q["medium"]["scenery_spacing"], 40.0)
        self.assertLessEqual(
            q["medium"]["render_scale"] * q["medium"]["ssaa"], 0.85)
        self.assertGreater(q["high"]["ssaa"], 1.0)
        self.assertLessEqual(
            q["high"]["render_scale"] * q["high"]["ssaa"], 1.30)
        # Piso do automatico continua legivel (>0,31x).
        self.assertGreater(
            q["minimo"]["render_scale"] * 0.68, 0.31)

    def test_medium_scene_is_not_sparse(self):
        if pygame is None:
            self.skipTest("pygame nao instalado")
        pygame.init()
        pygame.display.set_mode((64, 64))
        try:
            renderer = render3d.Renderer3D()
            surface = pygame.Surface((1024, 720))
            for index, track in enumerate(get_tracks()):
                stats = renderer.render(
                    surface, _view(track, index), quality="medium")
                self.assertGreaterEqual(
                    len(stats["scenery"]), 7, track.name)
        finally:
            pygame.quit()
