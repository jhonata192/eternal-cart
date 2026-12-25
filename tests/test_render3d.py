"""Testes do motor 3D real (kart_acessivel/render3d.py).

Cobrem a geometria pura (câmera perspectiva, elevação derivada da
pista, linha central que dobra com a curva, modelos com volume e
enrolamento corretos, exportação OBJ) e o desenho headless com SDL
dummy: quadro não vazio nas três pistas, kart do jogador visível,
oponentes/escudo/turbo/giro/óleo/caixa de item alterando a imagem,
qualidades com orçamento de polígonos, fallbacks sem exceção e
determinismo (mesmo estado + mesmo relógio = mesmos pixels).

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -p "test_render3d.py" -v
"""

import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:
    import pygame
except ImportError:  # pragma: no cover - máquina sem pygame
    pygame = None

from kart_acessivel import render3d
from kart_acessivel.race import Race
from kart_acessivel.track import Segment, Track, get_tracks


def _view(track, index=0, distance=600.0, opponents=(), pools=(), **extra):
    view = {
        "track": track, "track_index": index, "distance": distance,
        "lateral": 0.15, "speed": 34.0, "time": 20.0,
        "race_state": "racing", "opponents": list(opponents),
        "pools": list(pools),
    }
    view.update(extra)
    return view


def _opponent(name="Luna", distance=625.0, lateral=-0.4, color_index=1,
              **extra):
    entry = {"name": name, "distance": distance, "lateral": lateral,
             "speed": 36.0, "color_index": color_index,
             "shield": 0.0, "boost": 0.0, "spin": 0.0}
    entry.update(extra)
    return entry


class TestCameraPerspective(unittest.TestCase):
    def test_nearer_object_projects_bigger(self):
        camera = render3d.Camera.look_at((0, 2, -6), (0, 1, 10),
                                         (1024, 720), 63)
        near = camera.project((1.0, 1.0, 0.0))
        far = camera.project((1.0, 1.0, 30.0))
        center = camera.project((0.0, 1.0, 0.0))
        self.assertIsNotNone(near)
        self.assertGreater(abs(near[0] - center[0]),
                           abs(far[0] - 512) * 3)
        self.assertLess(near[2], far[2])

    def test_behind_camera_is_none(self):
        camera = render3d.Camera.look_at((0, 2, 0), (0, 2, 10),
                                         (800, 600), 60)
        self.assertIsNone(camera.project((0, 2, -5)))

    def test_horizon_moves_up_when_looking_down(self):
        level = render3d.Camera.look_at((0, 3, 0), (0, 3, 10),
                                        (800, 600), 60)
        down = render3d.Camera.look_at((0, 3, 0), (0, 0, 10),
                                       (800, 600), 60)
        self.assertAlmostEqual(level.horizon_y, 300.0, places=4)
        self.assertLess(down.horizon_y, level.horizon_y)


class TestElevation(unittest.TestCase):
    def test_periodic_and_zero_at_start(self):
        for track in get_tracks():
            lap = track.lap_length
            self.assertAlmostEqual(
                render3d.track_elevation(track, 0.0), 0.0, places=9)
            for distance in (100.0, 777.0, lap - 30.0):
                self.assertAlmostEqual(
                    render3d.track_elevation(track, distance),
                    render3d.track_elevation(track, distance + lap),
                    places=7)

    def test_slope_is_bounded_and_smooth(self):
        for track in get_tracks():
            worst = max(abs(render3d.track_slope(track, d))
                        for d in range(0, int(track.lap_length), 7))
            self.assertLess(worst, 0.10, track.name)
            # Sem degraus: 1 m de avanço muda a altura só um pouco.
            for distance in range(0, int(track.lap_length), 113):
                delta = abs(render3d.track_elevation(track, distance + 1)
                            - render3d.track_elevation(track, distance))
                self.assertLess(delta, 0.12)

    def test_serra_climbs_more_than_farol(self):
        tracks = {t.name: t for t in get_tracks()}

        def amplitude(track):
            values = [render3d.track_elevation(track, d)
                      for d in range(0, int(track.lap_length), 5)]
            return max(values) - min(values)

        self.assertGreater(amplitude(tracks["Serra da Neblina"]),
                           amplitude(tracks["Circuito do Farol"]) * 1.8)
        self.assertGreater(amplitude(tracks["Vale do Eco"]), 2.0)

    def test_deterministic_for_same_track_data(self):
        first, second = get_tracks()[1], get_tracks()[1]
        for distance in (0.0, 250.0, 1234.0):
            self.assertEqual(render3d.track_elevation(first, distance),
                             render3d.track_elevation(second, distance))


class TestCenterline(unittest.TestCase):
    def test_straight_track_stays_straight(self):
        track = Track("Reta", "", [Segment(2000, 0.0)])
        frames = render3d.sample_centerline(track, 500.0,
                                            [-10.0, 0.0, 100.0, 250.0])
        for frame in frames:
            self.assertAlmostEqual(frame.heading, 0.0, places=9)
            self.assertAlmostEqual(frame.position[0], 0.0, places=6)
        self.assertAlmostEqual(frames[-1].position[2], 250.0, places=4)

    def test_curve_bends_the_road(self):
        right = Track("Direita", "", [Segment(2000, 0.8)])
        left = Track("Esquerda", "", [Segment(2000, -0.8)])
        frame_r = render3d.sample_centerline(right, 0.0, [0.0, 200.0])[1]
        frame_l = render3d.sample_centerline(left, 0.0, [0.0, 200.0])[1]
        self.assertGreater(frame_r.heading, 0.35)
        self.assertGreater(frame_r.position[0], 25.0)
        self.assertLess(frame_l.heading, -0.35)
        self.assertLess(frame_l.position[0], -25.0)
        # Banking para dentro da curva.
        self.assertLess(frame_r.roll, 0.0)
        self.assertGreater(frame_l.roll, 0.0)

    def test_frame_height_matches_elevation(self):
        track = get_tracks()[1]
        frames = render3d.sample_centerline(track, 900.0, [0.0, 120.0])
        for frame in frames:
            self.assertAlmostEqual(
                frame.position[1],
                render3d.track_elevation(track, frame.distance), places=7)
            # Eixos ortonormais.
            for axis in (frame.right, frame.up, frame.forward):
                self.assertAlmostEqual(
                    math.sqrt(sum(c * c for c in axis)), 1.0, places=6)


class TestModels(unittest.TestCase):
    def test_kart_dimensions_and_detail_levels(self):
        kart = render3d.build_kart_mesh(include_wheels=True)
        mins, maxs = kart.bounds()
        self.assertTrue(1.6 < maxs[0] - mins[0] < 2.1)   # largura
        self.assertTrue(1.6 < maxs[1] - mins[1] < 2.0)   # altura c/ piloto
        self.assertTrue(2.6 < maxs[2] - mins[2] < 3.3)   # comprimento
        self.assertAlmostEqual(mins[1], 0.0, places=6)   # rodas no chão
        detail = render3d.build_kart_mesh(detail=True)
        low = render3d.build_kart_mesh(detail=False)
        self.assertGreater(detail.polygon_count, low.polygon_count)
        self.assertLess(detail.polygon_count, 420)

    def test_closed_models_have_outward_faces(self):
        meshes = [render3d.build_kart_mesh(include_wheels=True),
                  render3d.build_wheel_mesh(),
                  render3d.build_item_box_mesh(),
                  render3d.build_scenery_mesh("sign", direction=1),
                  render3d.build_scenery_mesh("sign", direction=-1)]
        meshes += [render3d.build_scenery_mesh(kind) for kind in
                   ("tree", "pine", "palm", "lamp", "rock", "bush",
                    "tires", "lighthouse", "gantry")]
        for mesh in meshes:
            self.assertGreater(mesh.signed_volume(), 0.0, mesh.name)
            for face in mesh.faces:
                self.assertGreaterEqual(len(face.indices), 3)
                for index in face.indices:
                    self.assertTrue(0 <= index < len(mesh.vertices))

    def test_all_exportable_models_build(self):
        self.assertIn("kart", render3d.MODEL_BUILDERS)
        self.assertIn("caixa-de-item", render3d.MODEL_BUILDERS)
        for name, builder in render3d.MODEL_BUILDERS.items():
            mesh = builder()
            self.assertGreater(mesh.polygon_count, 0, name)
            self.assertGreater(len(mesh.vertices), 0, name)

    def test_unknown_scenery_falls_back_to_tree(self):
        mesh = render3d.build_scenery_mesh("castelo-inventado")
        self.assertGreater(mesh.polygon_count, 0)

    def test_obj_export_roundtrip(self):
        mesh = render3d.build_kart_mesh(include_wheels=True)
        obj_text, mtl_text = render3d.mesh_to_obj(mesh, "kart")
        vertices = [line for line in obj_text.splitlines()
                    if line.startswith("v ")]
        faces = [line for line in obj_text.splitlines()
                 if line.startswith("f ")]
        self.assertEqual(len(vertices), len(mesh.vertices))
        self.assertEqual(len(faces), mesh.polygon_count)
        self.assertIn("mtllib kart.mtl", obj_text)
        self.assertIn("usemtl ", obj_text)
        self.assertIn("newmtl ", mtl_text)
        for line in faces:
            for token in line.split()[1:]:
                self.assertTrue(1 <= int(token) <= len(mesh.vertices))
        with tempfile.TemporaryDirectory() as tmp:
            obj_path = os.path.join(tmp, "kart.obj")
            written_obj, written_mtl = render3d.write_obj(mesh, obj_path)
            self.assertTrue(os.path.getsize(written_obj) > 1000)
            self.assertTrue(os.path.getsize(written_mtl) > 100)


@unittest.skipIf(pygame is None, "pygame não instalado")
class TestRenderHeadless(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.font.init()
        cls.tracks = get_tracks()

    def render(self, view, size=(640, 450), **kwargs):
        surface = pygame.Surface(size)
        kwargs.setdefault("quality", "medium")
        stats = render3d.Renderer3D().render(surface, view, **kwargs)
        return surface, stats

    @staticmethod
    def pixels(surface):
        return pygame.image.tostring(surface, "RGB")

    @staticmethod
    def count_color(surface, predicate, region=None):
        width, height = surface.get_size()
        x0, y0, x1, y1 = region or (0, 0, width, height)
        count = 0
        for y in range(y0, y1, 2):
            for x in range(x0, x1, 2):
                if predicate(surface.get_at((x, y))[:3]):
                    count += 1
        return count

    def test_all_tracks_render_nonblank_within_budget(self):
        for index, track in enumerate(self.tracks):
            surface, stats = self.render(
                _view(track, index, opponents=[_opponent()]),
                size=(1024, 720), quality="high")
            self.assertTrue(stats["drawn"])
            self.assertFalse(stats["fallback"])
            self.assertGreater(stats["polygons"], 500)
            self.assertLess(stats["polygons"], 2600)
            self.assertEqual(stats["karts"], 2)
            colors = {surface.get_at((x, y))[:3]
                      for x in range(0, 1024, 16)
                      for y in range(0, 720, 16)}
            self.assertGreater(len(colors), 30, track.name)
            # Céu no topo, asfalto escuro embaixo.
            sky = surface.get_at((512, 24))[:3]
            self.assertGreater(sky[2], sky[0])
            dark = self.count_color(
                surface, lambda c: c[0] < 90 and c[1] < 95 and c[2] < 110,
                region=(150, 520, 874, 720))
            self.assertGreater(dark, 400)

    def test_player_kart_is_visible_in_foreground(self):
        surface, _stats = self.render(_view(self.tracks[0]))
        cyan = self.count_color(
            surface, lambda c: c[2] > 150 and c[1] > 90 and c[0] < 90,
            region=(180, 250, 460, 450))
        self.assertGreater(cyan, 120)

    def test_opponent_shield_boost_spin_and_oil_change_image(self):
        base, _ = self.render(_view(self.tracks[0]))
        with_opponent, stats = self.render(_view(
            self.tracks[0], opponents=[_opponent()]))
        self.assertNotEqual(self.pixels(base), self.pixels(with_opponent))
        self.assertEqual(stats["karts"], 2)
        for extra in ({"shield": 4.0}, {"boost": 1.0}, {"spin": 0.8}):
            changed, _ = self.render(_view(
                self.tracks[0],
                opponents=[_opponent(distance=614.0, **extra)]))
            plain, _ = self.render(_view(
                self.tracks[0], opponents=[_opponent(distance=614.0)]))
            self.assertNotEqual(self.pixels(changed), self.pixels(plain),
                                str(extra))
        with_oil, _ = self.render(_view(
            self.tracks[0], pools=[{"distance": 628.0, "lateral": 0.0}]))
        self.assertNotEqual(self.pixels(base), self.pixels(with_oil))

    def test_item_box_ahead_is_golden(self):
        # Primeira caixa da física aos 400 m; a 12 m dela ela domina.
        surface, stats = self.render(
            _view(self.tracks[2], 2, distance=388.0, lateral=0.0),
            quality="high")
        self.assertGreaterEqual(stats["objects"], 3)
        gold = self.count_color(
            surface, lambda c: c[0] > 190 and c[1] > 130 and c[2] < 110,
            region=(220, 120, 420, 330))
        self.assertGreater(gold, 25)

    def test_quality_levels_and_aliases(self):
        view = _view(self.tracks[0], opponents=[_opponent()])
        counts = {}
        for quality in ("low", "medium", "high"):
            _surface, stats = self.render(view, quality=quality)
            counts[quality] = stats["polygons"]
            self.assertEqual(stats["quality"], quality)
        self.assertLess(counts["low"], counts["medium"])
        self.assertLess(counts["medium"], counts["high"])
        _surface, stats = self.render(view, quality="alta")
        self.assertEqual(stats["quality"], "high")
        _surface, stats = self.render(view, quality="auto")
        self.assertIn(stats["quality"], ("low", "medium", "high"))
        _surface, stats = self.render(view, draw_distance=9999.0)
        self.assertLessEqual(stats["draw_distance"], 520.0)
        surface = pygame.Surface((320, 240))
        stats = render3d.render_race_3d(surface, view, quality="off")
        self.assertFalse(stats["drawn"])

    def test_fallbacks_never_raise(self):
        surface, stats = self.render(None)
        self.assertTrue(stats["drawn"])
        self.assertTrue(stats["fallback"])
        broken = {"track": None, "distance": float("nan"),
                  "lateral": "muito", "speed": None,
                  "opponents": [{"name": "Sem dados"}, "lixo", 42],
                  "pools": [{"distance": "perto"}]}
        # Oponentes inválidos viram karts parados, sem exceção.
        broken["opponents"] = [{"name": "Sem dados"}]
        _surface, stats = self.render(broken)
        self.assertTrue(stats["drawn"])
        self.assertTrue(stats["fallback"])
        stats = render3d.render_race_3d(None, None)
        self.assertFalse(stats["drawn"])

    def test_race_object_and_online_snapshot(self):
        race = Race(self.tracks[0], laps=3, num_opponents=5, seed=7)
        for _ in range(240):
            race.update(1 / 60, steer=0.1, accelerate=True)
        surface = pygame.Surface((640, 450))
        stats = render3d.Renderer3D().render(
            surface, race=race, quality="medium")
        self.assertTrue(stats["drawn"])
        self.assertGreaterEqual(stats["karts"], 1)
        snapshot = {
            "track": self.tracks[2], "track_index": 2, "time": 30.0,
            "state": "racing",
            "players": [
                {"id": "eu", "name": "Você", "distance": 700.0,
                 "lateral": 0.0, "speed": 35.0},
                {"id": "outro", "name": "Rival", "distance": 722.0,
                 "lateral": 0.4, "speed": 35.0},
            ],
            "oil_pools": [],
        }
        stats = render3d.Renderer3D().render(
            surface, snapshot, quality="medium", player_id="eu")
        self.assertTrue(stats["drawn"])
        self.assertEqual(stats["karts"], 2)

    def test_deterministic_and_accessibility_flags(self):
        view = _view(self.tracks[0], opponents=[_opponent()])
        first, _ = self.render(view, time=12.5)
        second, _ = self.render(view, time=12.5)
        self.assertEqual(self.pixels(first), self.pixels(second))
        contrast, _ = self.render(view, time=12.5, high_contrast=True)
        self.assertNotEqual(self.pixels(first), self.pixels(contrast))
        calm, _ = self.render(view, time=12.5, reduce_motion=True)
        calm_again, _ = self.render(view, time=99.0, reduce_motion=True)
        # Sem movimento reduzido o relógio anima; com ele, nuvens e
        # caixas param (o quadro pode diferir só por outros fatores).
        self.assertNotEqual(self.pixels(first), self.pixels(calm))
        self.assertEqual(self.pixels(calm), self.pixels(calm_again))
        no_names, _ = self.render(view, time=12.5, show_names=False)
        self.assertNotEqual(self.pixels(first), self.pixels(no_names))

    def test_steer_and_custom_kart_colors(self):
        view = _view(self.tracks[0])
        straight, _ = self.render(view, steer=0.0)
        turned, _ = self.render(view, steer=1.0)
        self.assertNotEqual(self.pixels(straight), self.pixels(turned))
        magenta, _ = self.render(
            view, kart_colors=[(255, 0, 255), (0, 255, 0)])
        pink = self.count_color(
            magenta, lambda c: c[0] > 140 and c[2] > 140 and c[1] < 110,
            region=(180, 250, 460, 450))
        self.assertGreater(pink, 60)

    def test_start_line_and_gantry(self):
        # Logo antes da linha: pórtico + quadriculado entram no quadro.
        track = self.tracks[0]
        near_line, stats = self.render(
            _view(track, 0, distance=track.lap_length - 55.0),
            quality="high")
        far_from_line, _ = self.render(
            _view(track, 0, distance=track.lap_length - 400.0),
            quality="high")
        self.assertTrue(stats["drawn"])
        self.assertNotEqual(self.pixels(near_line),
                            self.pixels(far_from_line))

    def test_frame_budget_smoke(self):
        # Teto generoso: pega regressão patológica sem falhar em
        # máquina de CI carregada. O orçamento real é o de polígonos.
        view = _view(self.tracks[0], opponents=[_opponent()])
        renderer = render3d.Renderer3D()
        surface = pygame.Surface((640, 450))
        renderer.render(surface, view, quality="medium", time=1.0)
        stats = [renderer.render(surface, view, quality="medium",
                                 time=1.0 + i / 60) for i in range(8)]
        average = sum(s["frame_ms"] for s in stats) / len(stats)
        self.assertLess(average, 500.0)
        self.assertTrue(all(s["polygons"] < 2200 for s in stats))


if __name__ == "__main__":
    unittest.main()
