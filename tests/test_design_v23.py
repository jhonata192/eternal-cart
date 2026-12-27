"""v23: correcoes dos bloqueantes 93/100 da v22 (ampliacoes).

Anatomia legivel de tras (volante fora da silhueta, luva
saturada com chevron branco no aro, cotovelo esferico, mangas
claras, sem bloco escuro/fragmento), caixa cubica com topo e
lateral, Serra velada, feixe volumetrico sem lua dentro,
arquibancada escalonada, etiquetas por distancia sem invadir
capacete, pneu sulcado largo e classificacao translucida.
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import art, render3d, game as gm  # noqa: E402


def _points(mesh, material):
    pts = []
    for face in mesh.faces:
        if face.material == material:
            pts.extend(mesh.vertices[i] for i in face.indices)
    return pts


def _colors(mesh, material):
    return {f.color for f in mesh.faces if f.material == material}


class V23AnatomyTest(unittest.TestCase):
    def test_wheel_glove_chevron_elbow(self):
        for lod in (0, 1):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))
            mesh = render3d.build_kart_mesh(color_index=3, lod=lod)
            # v25: aro completo baixo, topo abaixo do capacete.
            wheel = _points(mesh, "volante")
            self.assertGreater(max(p[0] for p in wheel), 0.55)
            self.assertLess(max(p[1] for p in wheel), 1.60)
            # Luva saturada na lateral do aro + chevron branco.
            gloves = _points(mesh, "luva")
            self.assertGreater(max(p[0] for p in gloves), 0.60)  # v25
            self.assertIn(render3d._WHITE,
                          _colors(mesh, "luva-chevron"))
            # Cotovelo esferico fora do para-lama, manga clara
            # (nunca a cor saturada do kart da Mia).
            elbows = _points(mesh, "cotovelo")
            self.assertGreater(max(p[0] for p in elbows), 0.90)  # v25
            body = render3d._kart_colors()[3]
            for tone in _colors(mesh, "manga"):
                # v26: manga clara sem virar laje palida.
                self.assertGreater(
                    sum(tone), sum(body) + 80, (lod, tone))
            # Gola fecha pescoco/tronco; sem apoio-cabeca escuro.
            materials = {f.material for f in mesh.faces}
            self.assertIn("gola", materials)
            self.assertNotIn("apoio-cabeca", materials)

    def test_tire_tread_wide(self):
        for lod in (0, 1):
            wheel = render3d.build_wheel_mesh(0.42, 0.40, lod=lod)
            tones = _colors(wheel, "pneu-sulco")
            self.assertGreaterEqual(len(tones), 2)
            self.assertGreater(max(sum(t) for t in tones), 480)
        rear = render3d.WHEEL_LAYOUT[0]
        self.assertGreaterEqual(rear[4], 0.40)   # largura
        self.assertGreaterEqual(abs(rear[0]), 0.86)


class V23BoxTest(unittest.TestCase):
    def test_cube_top_side_front_values(self):
        mesh = render3d.build_item_box_mesh()
        faces = _colors(mesh, "caixa-face")
        self.assertGreaterEqual(len(faces), 3)  # topo/lateral/frente
        # "?" tambem no topo (y alto) e nas laterais.
        top = [p for p in _points(mesh, "placa") if p[1] > 0.53]
        self.assertTrue(top)
        side = [p for p in _points(mesh, "placa") if abs(p[0]) > 0.53]
        self.assertTrue(side)
        boxes = inspect.getsource(render3d.Renderer3D._add_item_boxes)
        self.assertIn("pitch = -0.30", boxes)   # topo p/ camera (v24)
        self.assertIn("(245, 248, 255)", boxes)  # anel branco


class V23TrackTest(unittest.TestCase):
    def test_serra_strong_fog_farol_beam_vale_steps(self):
        light = render3d._theme_light(art.TRACK_THEMES[1])
        self.assertLessEqual(light["fog_start"], 15.0)
        self.assertGreaterEqual(light["fog_max"], 0.93)
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("Nucleo difuso da lua", sky)  # v26 sem disco
        self.assertIn("VOLUMETRICO", sky)
        self.assertIn("lua FORA DO QUADRO", sky)  # v25 sem lua
        self.assertIn("ESCAlONADA".lower(), sky.lower())
        arch = inspect.getsource(render3d._echo_arch)
        self.assertIn("0.30", arch)              # diagonal grossa (v24)


class V23LabelsHudTest(unittest.TestCase):
    def test_labels_scale_and_helmet_avoidance(self):
        overlays = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertIn("camera.focal * 0.46 / depth", overlays)
        self.assertIn("helmet_rect", overlays)
        self.assertIn("guide > 110", overlays)

    def test_classification_translucent(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        self.assertIn("alpha_floor=176", hud)  # v24 translucida
        panel = inspect.getsource(art.draw_hud_panel)
        self.assertIn("max(168, min(255, int(alpha)))", panel)
        # Nao regrediu: fora da lista, tag curta, turbo X, SALVA.
        self.assertNotIn("fora da lista", hud)  # Etapa 4C
        self.assertNotIn("tag = % do percurso", hud)
        self.assertIn("zona turbo em X", hud)


if __name__ == "__main__":
    unittest.main()
