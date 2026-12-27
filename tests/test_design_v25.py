"""v25: correcoes dos bloqueantes 93/100 da v24.

Volante completo baixo a frente do tronco (aro inferior, raios,
coluna, luvas centradas no tubo com dedos e chevron legivel no
LOD1, sem triangulo marcador); Farol sem lua no quadro e feixe
longo volumetrico gaussiano; Serra sem bordas duras (veu em
sino, nuvens/picos borrados, encosta sem faixas de fase);
painel de classificacao medido pelo texto, com margem.
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import render3d, game as gm  # noqa: E402


def _points(mesh, material):
    pts = []
    for face in mesh.faces:
        if face.material == material:
            pts.extend(mesh.vertices[i] for i in face.indices)
    return pts


def _colors(mesh, material):
    return {f.color for f in mesh.faces if f.material == material}


class V25SteeringTest(unittest.TestCase):
    def test_complete_low_wheel_gloves_fingers_chevron(self):
        for lod in (0, 1):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))
            mesh = render3d.build_kart_mesh(color_index=0, lod=lod)
            upper = _points(mesh, "volante")
            lower = _points(mesh, "volante-inferior")
            # Aro COMPLETO e BAIXO: topo abaixo do topo do
            # capacete (1,85) e base sob o tronco; nada de arco
            # sobre a cabeca terminando nas laterais dele.
            self.assertTrue(upper and lower)
            self.assertLess(max(p[1] for p in upper), 1.60)
            self.assertLess(min(p[1] for p in lower), 0.75)
            self.assertGreater(max(p[0] for p in upper), 0.55)
            # Raios + coluna existem.
            self.assertTrue(_points(mesh, "volante-raio"))
            self.assertTrue(_points(mesh, "volante-coluna"))
            # Luva centrada no tubo (lateral do aro x=+-0,52,
            # y=1,04), com dedos e chevron branco nos DOIS LODs
            # (Mia/Ivy sao LOD1: o chevron nao pode sumir).
            gloves = _points(mesh, "luva")
            self.assertGreater(max(p[0] for p in gloves), 0.60)
            self.assertLess(max(p[1] for p in gloves), 1.30)
            self.assertTrue(_points(mesh, "luva-dedos"))
            self.assertIn(render3d._WHITE,
                          _colors(mesh, "luva-chevron"))
            chevron = _points(mesh, "luva-chevron")
            self.assertGreater(
                max(p[0] for p in chevron)
                - min(p[0] for p in chevron), 0.55)
        # Sem triangulo marcador sobre o capacete do jogador.
        overlays = inspect.getsource(
            render3d.Renderer3D._draw_overlays)
        self.assertIn("SEM triangulo marcador", overlays)
        self.assertNotIn("tip_y", overlays)


class V25FarolSerraTest(unittest.TestCase):
    def test_farol_no_moon_long_gaussian_beam(self):
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("lua FORA DO QUADRO no Farol", sky)
        self.assertIn('mood != "farol"', sky)
        beam = inspect.getsource(render3d.Renderer3D._beam_sprite)
        self.assertIn("width * 0.66", beam)      # feixe longo v26
        self.assertIn("math.exp(-2.2", beam)     # gaussiana v26
        self.assertIn("1.0 - dist ** 1.35", beam)  # queda a zero v26

    def test_serra_no_hard_edges(self):
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("sino", sky)               # veu sem corte
        self.assertIn("peak_layer", sky)         # picos borrados
        self.assertIn("cloud_layer", sky)        # nuvens borradas
        road = inspect.getsource(render3d.Renderer3D._add_road)
        # v26 sem faceta, preservado na reescrita 2A:
        self.assertIn('emissive = serra and material in '
                      '("grass", "dirt")', road)
        self.assertIn("fog_c, 0.58)", road)      # encosta velada v26


class V25PanelTest(unittest.TestCase):
    def test_classification_panel_measured_with_margin(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        # Etapa 4C: classificacao compacta de 3 linhas, sem
        # cabecalho medido nem nota de recorte.
        self.assertIn("window = standings[start:start + 3]", hud)
        self.assertNotIn("fora da lista", hud)


class V25RessalvasTest(unittest.TestCase):
    def test_box_frame_recessed_top_question_tall(self):
        mesh = render3d.build_item_box_mesh()
        for p in _points(mesh, "moldura"):
            self.assertLessEqual(max(abs(c) for c in p), 0.55)
        src = inspect.getsource(render3d.build_item_box_mesh)
        self.assertIn("(1.15, 1.30)", src)       # ? do topo curto v26
        self.assertIn("0.43, 0.89, 0.028", src)  # moldura fina

    def test_tire_stripes_off_center_not_arrow(self):
        wheel = render3d.build_wheel_mesh(0.42, 0.40, lod=0)
        pts = _points(wheel, "pneu-faixa")
        xs = {round(p[0], 3) for p in pts}
        # Nenhuma faixa no centro (x=0): vertice do V livre.
        self.assertFalse(any(abs(x) < 0.03 for x in xs), xs)
        self.assertTrue(_points(wheel, "pneu-sulco"))


if __name__ == "__main__":
    unittest.main()
