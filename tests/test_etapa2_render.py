"""Etapa 2A (performance/render): guardas do orcamento de quadro.

Plano gamers 27/12/2026, secao 7.1: maquina de referencia modesta a
60 FPS (p95 <= 16,7 ms em medium), high com alvo proprio
(p95 <= 33,3 ms) e automatico sem cair para o borrao de 0,31x.
Os numeros de tempo sao medidos pelo bench/harness (maquina
dependente); aqui ficam as guardas estruturais que nao dependem
da maquina do CI.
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
        "lateral": 0.0, "speed": 30.0, "opponents": [], "pools": [],
        "time": 10.0, "countdown": 0.0, "race_state": "racing",
    }


class TestEtapa2RenderBudget(unittest.TestCase):
    def test_auto_never_below_legible_scale(self):
        # Piso: minimo (0,48) x escala dinamica minima (0,68) fica
        # acima do 0,31x relatado pelos gamers, mesmo sob lentidao
        # sustentada extrema.
        renderer = render3d.Renderer3D()
        for _ in range(600):
            renderer._adapt(60.0)
        self.assertEqual(
            render3d.AUTO_LEVELS[renderer._auto_level], "minimo")
        self.assertGreater(renderer._auto_effective_scale(), 0.31)

    def test_quality_budgets_fit_frame(self):
        # Medium nao paga SSAA acima da resolucao logica; high tem
        # teto proprio (era 1,6x = 1638x1152 por software).
        medium = render3d.QUALITY_LEVELS["medium"]
        self.assertLessEqual(
            medium["render_scale"] * medium["ssaa"], 0.85)
        high = render3d.QUALITY_LEVELS["high"]
        self.assertLessEqual(high["render_scale"] * high["ssaa"], 1.30)
        self.assertLess(medium["draw_distance"], high["draw_distance"])

    def test_grandstand_far_lod_drops_crowd(self):
        # Publico = 624 das 763 faces; LOD longe nao pode pagar isso.
        near = render3d.build_scenery_mesh("grandstand", True)
        far = render3d.build_scenery_mesh("grandstand", False)
        self.assertLess(len(far.faces), 250)
        self.assertGreater(len(near.faces), len(far.faces) * 2)

    def test_echo_arch_far_lod_is_cheaper(self):
        near = render3d.build_scenery_mesh("echo-arch", True)
        far = render3d.build_scenery_mesh("echo-arch", False)
        self.assertLess(len(far.faces), len(near.faces))


@unittest.skipIf(pygame is None, "pygame nao instalado")
class TestEtapa2RenderHeadless(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((64, 64))
        cls.tracks = get_tracks()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_sky_fog_sine_never_complex(self):
        # Regressao: sin(pi*i/(fog_h-1)) pode dar -1e-16 no ultimo
        # i e (-x)**1.5 vira complex -> TypeError derrubava o
        # render (harness Etapa 0, qualidade auto). Varre alturas.
        renderer = render3d.Renderer3D()
        for index, track in enumerate(self.tracks):
            for height in range(240, 760, 37):
                surface = pygame.Surface((640, height))
                stats = renderer.render(
                    surface, _view(track, index), quality="medium")
                self.assertTrue(stats["drawn"], (track.name, height))

    def test_sky_composite_is_cached(self):
        renderer = render3d.Renderer3D()
        surface = pygame.Surface((1024, 720))
        view = _view(self.tracks[0])
        renderer.render(surface, view, quality="medium")
        first = list(renderer._sky_frame_cache.values())
        self.assertTrue(first)
        renderer.render(surface, view, quality="medium")
        second = list(renderer._sky_frame_cache.values())
        # Mesmo quadro composto reusado (um blit), nao reconstruido.
        self.assertTrue(any(a is b for a in first for b in second))

    def test_medium_renders_all_tracks(self):
        renderer = render3d.Renderer3D()
        surface = pygame.Surface((1024, 720))
        for index, track in enumerate(self.tracks):
            stats = renderer.render(
                surface, _view(track, index), quality="medium")
            self.assertTrue(stats["drawn"])
            self.assertGreater(stats["polygons"], 300)


if __name__ == "__main__":
    unittest.main()
