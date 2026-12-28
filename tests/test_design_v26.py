"""v26: correcoes dos bloqueantes 94/100 da v25.

Anel do volante COMPLETO e baixo a frente do tronco visivel
(topo abaixo do capacete na projecao, luvas centradas no tubo
com chevron centrado NA luva e coluna ate o kart); feixe do
Farol gaussiano curvo sem borda reta nem nuvem de base reta;
Serra com veu de neblina de verdade (sem faixas diagonais/
horizontal/festao, lua sem disco); caixa "?" com ponto branco
visivel e topo curto; pneu sem sulco em seta.
"""
import importlib.util
import inspect
import os
import unittest

# Correção 4 da 5A: guarda de pygame (antes o teste do feixe
# importava pygame sem guarda e quebrava sem ele instalado).
_HAS_PYGAME = importlib.util.find_spec("pygame") is not None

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


@unittest.skipUnless(_HAS_PYGAME, "pygame ausente")
class V26SteeringTest(unittest.TestCase):
    def test_complete_low_ring_torso_gloves_chevron_column(self):
        for lod in (0, 1, 2):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))
        for lod in (0, 1):
            mesh = render3d.build_kart_mesh(color_index=5, lod=lod)
            upper = _points(mesh, "volante")
            lower = _points(mesh, "volante-inferior")
            # Anel completo e BAIXO: topo (1,22) na base do
            # capacete (centro 1,54), base sob o tronco,
            # laterais fora do tronco (0,33) e do capacete.
            self.assertLess(max(p[1] for p in upper), 1.30)
            self.assertLess(min(p[1] for p in lower), 0.40)
            self.assertGreater(max(p[0] for p in upper), 0.66)
            self.assertTrue(_points(mesh, "volante-raio"))
            column = _points(mesh, "volante-coluna")
            self.assertGreater(max(p[1] for p in column), 0.70)
            self.assertLess(min(p[1] for p in column), 0.50)
            # Tronco visivel: largo, topo logo abaixo do
            # capacete; capacete menor/mais alto, sem flutuar.
            torso = _points(mesh, "macacao")
            self.assertGreater(max(p[1] for p in torso), 1.20)
            self.assertGreater(max(p[0] for p in torso), 0.30)
            helmet = _points(mesh, "capacete")
            self.assertGreater(min(p[1] for p in helmet), 1.18)
            self.assertLess(max(p[1] for p in helmet), 1.90)
            # Luva centrada no tubo lateral (+-0,61, 0,76):
            # a caixa da luva contem o centro do tubo, e o
            # chevron inteiro fica DENTRO dela, centrado nela
            # (apice acima do centro, pontas abaixo), grande.
            gloves = _points(mesh, "luva")
            chevrons = _points(mesh, "luva-chevron")
            self.assertIn(render3d._WHITE,
                          _colors(mesh, "luva-chevron"))
            self.assertTrue(_points(mesh, "luva-dedos"))
            for side in (-1, 1):
                glove = [p for p in gloves if side * p[0] > 0.3]
                chev = [p for p in chevrons if side * p[0] > 0.3]
                self.assertLess(min(p[0] for p in glove),
                                side * 0.61 if side > 0 else -0.61)
                self.assertGreater(max(p[1] for p in glove), 0.76)
                self.assertLess(min(p[1] for p in glove), 0.76)
                self.assertGreater(
                    max(p[0] for p in chev) - min(p[0] for p in chev),
                    0.20, (lod, side))
                self.assertGreater(max(p[1] for p in chev), 0.76)
                self.assertLess(min(p[1] for p in chev), 0.76)
                self.assertGreaterEqual(
                    min(p[1] for p in chev),
                    min(p[1] for p in glove) - 0.01)
                self.assertLessEqual(
                    max(p[1] for p in chev),
                    max(p[1] for p in glove) + 0.01)

    def test_ring_projects_below_helmet_complete(self):
        # Projeca o da camera da corrida: o topo do anel nao
        # pode sumir atras do capacete (o "D" da v25).
        cam = render3d.Camera.look_at(
            (0.35, 3.45, -8.2), (0, 1.05, 16), (1024, 720), 57)
        helmet_bottom = cam.project((0, 1.22, -0.56))[1]
        rim_top = cam.project((0, 1.222, -0.478))[1]
        rim_bottom = cam.project((0, 0.298, 0.518))[1]
        rim_left = cam.project((-0.68, 0.76, 0.02))[0]
        rim_right = cam.project((0.68, 0.76, 0.02))[0]
        self.assertGreaterEqual(rim_top, helmet_bottom - 3)
        self.assertGreater(rim_bottom - rim_top, 35)
        self.assertGreater(rim_right - rim_left, 95)


@unittest.skipUnless(_HAS_PYGAME, "pygame ausente")
class V26BeamSerraTest(unittest.TestCase):
    def test_beam_gaussian_curved_no_hard_top_edge(self):
        import pygame
        if not pygame.get_init():
            pygame.init()
        renderer = render3d.Renderer3D()
        beam = renderer._beam_sprite(pygame, 1024, 720)
        w, h = beam.get_size()

        def alpha(x, y):
            return beam.get_at((x, y))[3]

        # Coluna no meio do feixe: alfa sobe suave do topo ao
        # eixo, sem degrau duro (borda reta da v25).
        x = w // 2
        column = [alpha(x, y) for y in range(0, h // 2, 4)]
        steps = [abs(b - a) for a, b in zip(column, column[1:])]
        self.assertLess(max(steps), 55)
        self.assertEqual(column[0], 0)  # morre antes da borda
        # Abertura curva: a largura visivel cresce de forma
        # nao-linear (perto da lampada estreito, longe largo).
        def visible_height(frac_x):
            xx = int(w * frac_x)
            rows = [y for y in range(h) if alpha(xx, y) > 18]
            return (max(rows) - min(rows)) if rows else 0
        near = visible_height(0.92)   # perto da lampada
        mid = visible_height(0.55)
        far = visible_height(0.18)    # ponta
        self.assertLess(near, mid)
        self.assertGreater(far, mid * 0.8)
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("borroes", sky.lower())  # nuvem sem base reta
        self.assertIn('mood == "farol"', sky)

    def test_serra_real_veil_no_disc_no_bands(self):
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        # Lua da Serra sem disco/cratera (so halo + nucleo difuso).
        self.assertIn('mood not in ("farol", "serra")', sky)
        self.assertIn("Nucleo difuso da lua", sky)
        self.assertIn("divisor=10", sky)       # picos borrados
        self.assertIn("Bancos de neblina: borroes", sky)
        road = inspect.getsource(render3d.Renderer3D._add_road)
        self.assertIn('emissive = serra and material', road)  # 2A
        light = render3d._theme_light(art.TRACK_THEMES[1])
        self.assertLessEqual(light["fog_start"], 9.0)
        self.assertGreaterEqual(light["fog_max"], 0.96)


@unittest.skipUnless(_HAS_PYGAME, "pygame ausente")
class V26RessalvasTest(unittest.TestCase):
    def test_question_short_top_visible_white_dot(self):
        mesh = render3d.build_item_box_mesh()
        rear = [p for p in _points(mesh, "placa") if p[2] < -0.48]
        self.assertTrue(rear)
        # Topo curto: largura do arco contida, nao alongada.
        top = [p for p in rear if p[1] > 0.18]
        self.assertLess(max(p[0] for p in top)
                        - min(p[0] for p in top), 0.58)
        # Ponto branco separado: ha pixels do glifo abaixo da
        # haste (y<-0,28) e longe da moldura (y=-0,43).
        dot = [p for p in rear if p[1] < -0.28]
        self.assertTrue(dot)
        self.assertGreater(min(p[1] for p in dot), -0.42)
        self.assertIn(render3d._WHITE, _colors(mesh, "placa"))
        src = inspect.getsource(render3d.build_item_box_mesh)
        self.assertIn("(1.15, 1.30)", src)  # topo nao alongado

    def test_tire_diagonal_groove_not_arrow(self):
        wheel = render3d.build_wheel_mesh(0.42, 0.40, lod=0)
        faces = [f for f in wheel.faces if f.material == "pneu-sulco"]
        self.assertTrue(faces)
        for face in faces:
            xs = [wheel.vertices[i][0] for i in face.indices]
            # Faixa diagonal unica: atravessa a banda inteira,
            # sem vertice no centro (sem vertice do V/seta).
            self.assertLess(min(xs), -0.1)
            self.assertGreater(max(xs), 0.1)
            self.assertFalse(any(abs(x) < 0.03 for x in xs))
        pts = _points(wheel, "pneu-faixa")
        self.assertFalse(any(abs(p[0]) < 0.03 for p in pts))

    def test_hero_rim_at_gloves_panel_bar_margin(self):
        geom = art.HERO_KART_GEOM
        # Arco aparece alem do banco, onde as luvas seguram.
        self.assertGreater(geom["steering_rx"], geom["seat_half"])
        self.assertEqual(geom["steering_center"], (0, -98))
        hud = inspect.getsource(gm.Game._draw_hud)
        self.assertIn("panel[2] - 16", hud)  # barra com respiro (4C)


if __name__ == "__main__":
    unittest.main()
