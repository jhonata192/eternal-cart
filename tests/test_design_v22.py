"""v22: correcoes dos bloqueantes 94/100 da v21.

Anatomia visivel nos prints (braco em V, cotovelo fora do
para-lama, luva no aro alto do volante), caixas com volume/
sombra/anel e "?" nao espelhado, Serra com neblina violeta,
feixe forte, arquibancada/portal com suporte, 4 etiquetas
junto aos karts e acabamento (pneu sulcado, sombreamento).
"""
import inspect
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import art, render3d, game as gm  # noqa: E402


def _material_points(mesh, material):
    points = []
    for face in mesh.faces:
        if face.material == material:
            points.extend(mesh.vertices[i] for i in face.indices)
    return points


class V22AnatomyTest(unittest.TestCase):
    def test_arms_elbow_glove_wheel_visible_geometry(self):
        for lod in (0, 1):
            for ci in range(10):
                mesh = render3d.build_kart_mesh(
                    color_index=ci, lod=lod, include_wheels=True)
                self.assertLessEqual(
                    len(mesh.faces),
                    render3d.KART_LOD_FACE_BUDGETS[lod], (lod, ci))
            mesh = render3d.build_kart_mesh(color_index=3, lod=lod)
            materials = {f.material for f in mesh.faces}
            for needed in ("manga", "cotovelo", "luva", "volante",
                           "pescoco", "ombro", "faixa-costas",
                           "punho", "luva-chevron"):
                self.assertIn(needed, materials, (lod, needed))
            # Cotovelo fora do para-lama (x>0,8); v25: luva
            # centrada no tubo baixo do volante (y~1,04).
            elbows = _material_points(mesh, "cotovelo")
            self.assertGreater(max(p[0] for p in elbows), 0.8)
            gloves = _material_points(mesh, "luva")
            self.assertLess(max(p[1] for p in gloves), 1.30)  # v25
            self.assertGreater(max(p[0] for p in gloves), 0.5)
            # v25: topo do aro abaixo do centro do capacete.
            wheel = _material_points(mesh, "volante")
            self.assertLess(max(p[1] for p in wheel), 1.60)
        src = inspect.getsource(render3d.build_kart_mesh)
        self.assertIn("_limb(b, shoulder, elbow", src)
        self.assertIn("_limb(b, elbow, glove", src)
        self.assertNotIn('"ombreira"', src)  # sem barra sob capacete
        # Manga/luva sombreadas, nao chapa emissiva.
        self.assertNotIn('"manga", "luva"', inspect.getsource(render3d))

    def test_tire_tread_finish(self):
        for lod in (0, 1):
            wheel = render3d.build_wheel_mesh(0.42, 0.34, lod=lod)
            materials = {f.material for f in wheel.faces}
            self.assertIn("pneu-sulco", materials, lod)
            self.assertIn("pneu-faixa", materials, lod)


class V22ItemBoxTest(unittest.TestCase):
    def test_question_mark_not_mirrored_all_faces(self):
        mesh = render3d.build_item_box_mesh()
        # "?" traseiro: arco abre p/ a esquerda de quem olha de
        # tras (x negativo no alto), haste desce ao centro.
        rear = [p for p in _material_points(mesh, "placa")
                if p[2] < -0.48]
        self.assertTrue(rear)
        top = [p for p in rear if p[1] > 0.18]
        self.assertLess(min(p[0] for p in top), -0.15)
        stem = [p for p in rear if p[1] < -0.05]
        self.assertTrue(all(abs(p[0]) < 0.12 for p in stem))
        # Quatro faces verticais com "?" (volume, nao outdoor).
        for axis, sign in ((0, 1), (0, -1), (2, 1), (2, -1)):
            pts = [p for p in _material_points(mesh, "placa")
                   if sign * p[axis] > 0.48]
            self.assertTrue(pts, (axis, sign))

    def test_box_grounded_shadow_ring_no_overlay_disc(self):
        boxes = inspect.getsource(render3d.Renderer3D._add_item_boxes)
        self.assertIn("0.66 + bob", boxes)      # v23 inclinada
        self.assertIn("scale=1.0", boxes)
        self.assertIn("-0.82", boxes)           # anel apos asfalto
        self.assertNotIn("emissive=True,\n                                   depth_bias=-0.2",
                         boxes)
        overlays = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertNotIn("halo_r", overlays)    # sem disco 2D


class V22TrackTest(unittest.TestCase):
    def test_serra_violet_fog_strong_moon_small(self):
        serra = art.TRACK_THEMES[1]
        # Terreno violeta: azul > verde > vermelho.
        grass = serra["grass"][0]
        self.assertGreater(grass[2], grass[1])
        self.assertGreater(grass[1], grass[0])
        light = render3d._theme_light(serra)
        self.assertLessEqual(light["fog_start"], 30.0)  # v23: 13
        self.assertGreaterEqual(light["fog_max"], 0.85)
        sky = inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("height // 25", sky)      # lua menor
        self.assertIn("VOLUMETRICO", sky)       # v23 feixe suave
        self.assertIn("Neblina que VELA", sky)  # v24 sem faixa branca
        self.assertIn("Parede lateral", sky)    # arquibancada volume
        self.assertIn("cobertura com espessura", sky)

    def test_portal_supports_and_lighthouse_not_intruder(self):
        arch = inspect.getsource(render3d._echo_arch)
        self.assertIn("0.36, 6.8", arch)        # poste grosso
        self.assertIn("X GROSSO", arch)  # v24
        scenery = inspect.getsource(render3d.Renderer3D._add_scenery)
        self.assertIn('kind == "lighthouse" and rel < 62.0', scenery)


class V22LabelsHudTest(unittest.TestCase):
    def test_labels_up_to_four_near_karts(self):
        overlays = inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertIn("-6.0 < placed[\"rel\"] <= 48.0", overlays)
        self.assertIn('"%dº · %s"', overlays)  # v24 posicao
        self.assertIn("1.86", overlays)  # guia ate o topo do capacete

    def test_hud_minors(self):
        hud = inspect.getsource(gm.Game._draw_hud)
        self.assertIn('pct = f"{int(player_ratio * 100)}%"', hud)
        self.assertIn("tag = % do percurso", hud)
        self.assertIn("Zona turbo com X", hud)  # hachura distinta
        self.assertIn("fora da lista: ", hud)   # nao regrediu
        mini = inspect.getsource(gm.Game._draw_menu_track_cards)
        self.assertIn("y - 11, pill_w, 22", mini)  # SALVA na borda


if __name__ == "__main__":
    unittest.main()
