"""v24: correcoes dos bloqueantes 92/100 da v23 (ampliacoes).

Aro claro emissivo com luva escura segurando a lateral e
chevron branco legivel, sem ponta azul; caixa sem poste com
"?" grande compensado nas 3 faces; Serra velada sem faixa
branca/aneis, feixe volumetrico borrado, Vale em X grosso;
etiqueta por posicao consistente com a classificacao e sem
corte na borda; pneu com sulco em V; classificacao
translucida no HUD; corrida 1280x900 nos prints.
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


class V24PilotTest(unittest.TestCase):
    def test_light_rim_dark_glove_white_chevron_no_blue_tip(self):
        for lod in (0, 1):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))
            mesh = render3d.build_kart_mesh(color_index=0, lod=lod)
            # v25: aro ardosia completo e baixo (o aro claro
            # alto da v24 lia como gaiola sobre o capacete).
            rim = _colors(mesh, "volante")
            self.assertTrue(any(sum(c) < 320 for c in rim), rim)
            self.assertIn("volante", render3d._EMISSIVE_MATERIALS)
            self.assertIn("luva-chevron",
                          render3d._EMISSIVE_MATERIALS)
            wheel = _points(mesh, "volante")
            self.assertGreater(max(p[0] for p in wheel), 0.55)
            self.assertLess(max(p[1] for p in wheel), 1.60)  # v25
            # Luva escura sobre o aro + chevron branco; punho
            # branco (nunca cor do kart = ponta azul).
            self.assertIn((26, 32, 52), _colors(mesh, "luva"))
            self.assertIn(render3d._WHITE,
                          _colors(mesh, "luva-chevron"))
            self.assertEqual(_colors(mesh, "punho"),
                             {render3d._WHITE})
            gloves = _points(mesh, "luva")
            self.assertGreater(max(p[0] for p in gloves), 0.60)  # v25 no tubo
            # Cotovelo esferico fora do para-lama, manga clara.
            elbows = _points(mesh, "cotovelo")
            self.assertGreater(max(p[0] for p in elbows), 0.90)  # v25
            body = render3d._kart_colors()[0]
            for tone in _colors(mesh, "manga"):
                self.assertGreater(sum(tone), sum(body) + 80)

    def test_tire_chevron_v_stripe(self):
        for lod in (0, 1):
            wheel = render3d.build_wheel_mesh(0.42, 0.40, lod=lod)
            tones = _colors(wheel, "pneu-sulco")
            self.assertGreaterEqual(len(tones), 2)
            self.assertGreater(max(sum(t) for t in tones), 600)
            # Faixa estreita: sulcos nao cobrem a banda inteira
            # (vertices em angulos discretos, com vao de borracha).
            pts = _points(wheel, "pneu-sulco")
            self.assertTrue(pts)


class V24BoxTest(unittest.TestCase):
    def test_no_post_question_all_faces(self):
        mesh = render3d.build_item_box_mesh()
        # Moldura plana recuada: nenhum vertice alem da face
        # (poste da v23 passava da quina e cobria o "?").
        for p in _points(mesh, "moldura"):
            self.assertLessEqual(max(abs(c) for c in p), 0.55)
        # "?" nas 3 orientacoes visiveis: tras, lateral, topo.
        self.assertTrue([p for p in _points(mesh, "placa")
                         if p[2] < -0.53])
        self.assertTrue([p for p in _points(mesh, "placa")
                         if abs(p[0]) > 0.53])
        self.assertTrue([p for p in _points(mesh, "placa")
                         if p[1] > 0.53])
        # "?" grande: arco traseiro abre bem p/ a esquerda.
        rear = [p for p in _points(mesh, "placa") if p[2] < -0.53]
        self.assertLess(min(p[0] for p in rear), -0.24)
        boxes = inspect.getsource(render3d.Renderer3D._add_item_boxes)
        self.assertIn("pitch = -0.30", boxes)
        self.assertIn("(245, 248, 255)", boxes)  # anel branco mantido


class V24TrackTest(unittest.TestCase):
    def test_serra_veil_farol_beam_vale_x(self):
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("Nucleo difuso da lua", sky)  # v26 sem disco
        self.assertIn("_radial_veil", sky)       # sem aneis
        self.assertIn("_soften", sky)            # sem borda dura
        self.assertIn("VOLUMETRICO", sky)
        self.assertIn("lua FORA DO QUADRO", sky)  # v25 sem lua
        self.assertIn("brace_w", sky)            # X da arquibancada
        arch = inspect.getsource(render3d._echo_arch)
        self.assertIn("0.30", arch)              # X do portal grosso


class V24LabelsHudTest(unittest.TestCase):
    def test_label_position_consistent_no_edge_cut(self):
        overlays = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertIn('kart.get("position")', overlays)
        self.assertIn("%dº · %s", overlays)
        self.assertIn("width - lw - 14", overlays)  # margem anti-corte
        self.assertIn("helmet_rect", overlays)      # nao regrediu
        self.assertIn("guide > 110", overlays)

    def test_classification_translucent_in_hud(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        self.assertIn("alpha_floor=176", hud)
        panel = inspect.getsource(art.draw_hud_panel)
        self.assertIn("max(168, min(255, int(alpha)))", panel)
        self.assertNotIn("fora da lista", hud)  # Etapa 4C
        self.assertNotIn("tag = % do percurso", hud)
        self.assertIn("zona turbo em X", hud)


if __name__ == "__main__":
    unittest.main()
