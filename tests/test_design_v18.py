"""v18: correcoes dos bloqueantes 81/100."""
import inspect, os, unittest
os.environ.setdefault("SDL_VIDEODRIVER","dummy"); os.environ.setdefault("SDL_AUDIODRIVER","dummy")
from kart_acessivel import render3d, game as gm
class V18(unittest.TestCase):
    def test_pilot_body_contrast(self):
        src=inspect.getsource(render3d.build_kart_mesh)
        self.assertIn("suit = _blend(body, (16, 24, 56), 0.52)",src)  # v26 marinho; self.assertEqual(src.count("_helmet_pattern(b"),2)
    def test_camera_less_side_on(self):
        src=inspect.getsource(render3d.Renderer3D.render)
        self.assertIn("fov = 54.0",src); self.assertIn("frame_at(-8.2)",src)
    def test_farol_always_visible_below_hud(self):
        src=inspect.getsource(render3d.Renderer3D._draw_sky)
        self.assertIn("not (35.0 < (360.0 - phase) % 360.0 < 170.0)",src)
        self.assertIn("tower_h = height * 0.19",src)  # v21
    def test_item_box_far_readable_no_tumble(self):
        src=inspect.getsource(render3d.Renderer3D._add_item_boxes)
        self.assertIn("scale=1.0",src)  # v22; self.assertIn("pitch = -0.38",src)  # v23 topo
        ov=inspect.getsource(render3d.Renderer3D._draw_overlays)
        self.assertNotIn("halo_r",ov)  # v22: sem disco 2D do "?"
    def test_ranking_roomier_and_choice_quiet(self):
        hud=inspect.getsource(gm.Game._draw_hud)
        self.assertIn("_hud_rects",hud)  # Etapa 4C classificacao compacta
        cards=inspect.getsource(gm.Game._draw_choice_cards)
        self.assertNotIn("_text_center(\"Setas para focar\"",cards)
        for state in (gm.ST_TRACK, gm.ST_DIFFICULTY):
            for i in range(3):
                for line in gm.Game._choice_card_lines(state,i):
                    self.assertLessEqual(len(line),24,line)
    def test_menu_cards_wide_icons(self):
        src=inspect.getsource(gm.Game._draw_menu_screen)
        self.assertIn("_draw_menu_track_cards(panel_x, cards_y, 648)",src)
        icons=inspect.getsource(gm.Game._draw_menu_icon)
        self.assertIn("volante (aprender a dirigir)",icons)
if __name__=="__main__": unittest.main()
