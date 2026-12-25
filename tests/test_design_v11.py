"""Testes v11: oclusão honesta da cena hero + integração gameplay.

Bloqueantes da v10 medidos em pixel, sem olho humano: rodas
dianteiras fora da silhueta traseira com cubo/base visíveis,
borda dianteira da vaga à frente do topo das rodas com segmentos
amostrados FORA da silhueta (nunca no centro do kart — o teste da
v10 amostrou a faixa das costas do piloto), bases do pórtico e do
refletor inteiras fora da zebra, volume dos pneus traseiros
(fração de pixels quase pretos), gradiente do capacete, estados
com/sem voz diferentes na região da nota e a integração dos cues
da rodada 3 no cliente (bip só com beep_interval, eventos novos
com lado/distância, posição sem throttle duplicado).
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from kart_acessivel import art  # noqa: E402


def _lum(color):
    return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]


class HeroOcclusionV11Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1024, 720))
        cls.hero = pygame.Surface((1024, 720), pygame.SRCALPHA)
        art.draw_hero_scene(cls.hero)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_front_wheels_outside_rear_silhouette_with_hubs(self):
        # Kart 3: centro x 815, chão y 430, escala 0,76. Cubos
        # dianteiros em x 725/905, y 364 — além dos pneus
        # traseiros (terminam em x 747/883). Cubo metálico claro,
        # não caixa preta nem cubo sobre o motor.
        for hub_x in (727, 907):
            self.assertGreater(_lum(self.hero.get_at((hub_x, 364))), 70,
                               f"cubo dianteiro x={hub_x}")
        # Corpo da roda esquerda visível acima da base (y 342-386)
        # e sombra de contato sob a base, mais escura que o asfalto
        # ao lado.
        self.assertLess(_lum(self.hero.get_at((725, 390))),
                        _lum(self.hero.get_at((690, 390))))

    def test_slot_front_edge_segments_outside_silhouette(self):
        # Borda dianteira à frente do topo das rodas (140*escala):
        # kart 1 em y 339, kart 2 em y 337. Amostra os SEGMENTOS
        # fora da silhueta, dos dois lados do banco — nunca o
        # centro do kart.
        for y, xs in ((339, (640, 643, 697, 700)),
                      (337, (512, 514, 589, 591))):
            bright = sum(1 for x in xs
                         if _lum(self.hero.get_at((x, y))) > 130)
            self.assertGreaterEqual(bright, 3, f"vaga y={y}")
        # Kart 3: dianteira atrás do banco (não afirmada); traseira
        # inteira visível em y 442, acima da prateleira (448).
        rear = sum(1 for x in range(720, 915, 8)
                   if _lum(self.hero.get_at((x, 442))) > 130)
        self.assertGreater(rear, 15)

    def test_gantry_and_floodlight_bases_outside_kerb(self):
        # Geometria: bases do pórtico x 539-585/857-903 além da
        # borda externa da zebra em y 324; base do refletor
        # x 951-985 além da zebra em y 386.
        center, half, _ = art._hero_track_at(324, 1.0, 1.0)
        self.assertLess(585, center - half * 1.09)
        self.assertGreater(857, center + half * 1.09)
        center, half, _ = art._hero_track_at(386, 1.0, 1.0)
        self.assertGreater(951, center + half * 1.09)
        # E as bases estão desenhadas lá (cor da base, não zebra).
        for x, y in ((576, 320), (885, 320), (968, 382)):
            self.assertLess(_lum(self.hero.get_at((x, y))), 90,
                            f"base em {(x, y)}")

    def test_rear_tires_have_volume_not_flat_black(self):
        # v10: 51% dos pixels do pneu com luminância < 25.
        for x0, x1 in ((726, 764), (866, 904)):
            px = [_lum(self.hero.get_at((x, y)))
                  for y in range(360, 430) for x in range(x0, x1)]
            dark = sum(1 for v in px if v < 25) / len(px)
            self.assertLess(dark, 0.30, f"pneu {x0}: {dark:.0%} escuros")

    def test_helmet_gradient_not_hard_terminator(self):
        # Luminância cresce da esquerda para o centro (antes da
        # faixa), sem salto de terminador duro.
        values = [_lum(self.hero.get_at((x, 295)))
                  for x in (792, 798, 804)]
        self.assertLessEqual(values[0], values[1] + 5)
        self.assertLessEqual(values[1], values[2] + 5)
        self.assertLess(values[2] - values[0], 40)
        self.assertLess(values[0],
                        _lum(self.hero.get_at((832, 290))) - 30)


class FirstScreenStatesV11Test(unittest.TestCase):
    def test_voice_and_no_voice_notes_differ(self):
        # Estados forçados: a nota muda de texto com/sem voz
        # sintetizada (o print idêntico da v10 foi erro de captura).
        from kart_acessivel import game as game_module
        game = game_module.Game(smoke=True)
        try:
            # Força no seam que a tela consulta (no CI, mexer em
            # speech.available não bastou: a nota não trocou).
            game._speech_available = lambda: True
            game._show_accessibility_question()
            game._draw()
            with_voice = game.screen.copy()
            game._speech_available = lambda: False
            game._draw()
            diff = sum(
                1 for y in range(220, 360) for x in range(30, 480)
                if with_voice.get_at((x, y))[:3]
                != game.screen.get_at((x, y))[:3])
            self.assertGreater(diff, 1000)
        finally:
            game._shutdown()


class GameplayCuesV11Test(unittest.TestCase):
    """Integração rodada 3: cues/eventos da simulação no cliente."""

    def setUp(self):
        from kart_acessivel import game as game_module
        self.game = game_module.Game(smoke=True)
        self.game._set_accessibility(True, save=False)
        self.spoken = []
        self.played = []
        self.game.speak = lambda text, **kw: self.spoken.append(text)
        self.game.play = lambda name, **kw: self.played.append(name)
        self.game.play_positional = \
            lambda name, d=0.0, lat=0.0, **kw: self.played.append(
                (name, d, lat))

    def tearDown(self):
        self.game._shutdown()

    def test_guidance_beep_silent_without_interval(self):
        view = {"race_state": "racing", "lateral": 0.0, "speed": 30.0,
                "track": None, "distance": 0.0}
        self.game._cue_state = lambda v: {
            "beep_interval": None, "in_curve": False,
            "distance": 200.0, "curve": 0.8}
        self.game._update_guidance_audio(view, 100.0)
        self.assertNotIn("curve", self.played)
        self.game._cue_state = lambda v: {
            "beep_interval": 0.5, "in_curve": False,
            "distance": 30.0, "curve": 0.8}
        self.game._curve_beep_last = 0.0
        self.game._update_guidance_audio(view, 100.0)
        self.assertIn("curve", self.played)

    def test_new_events_speak_side_and_distance(self):
        self.game._race_view = lambda: {"lateral": 0.0}
        self.game._handle_race_event(
            ("oil_ahead", {"side": "esquerda", "distance": 42.0,
                           "lateral": -0.4}))
        self.game._handle_race_event(
            ("item_box_ahead", {"side": "direita", "distance": 80.0,
                                "lateral": 0.55}))
        self.game._handle_race_event(
            ("opponent_oil", {"name": "Rui", "side": "direita",
                              "distance": 25.0, "lateral": 0.5}))
        joined = " | ".join(self.spoken)
        self.assertIn("Óleo à esquerda, a 42 metros", joined)
        self.assertIn("Caixa de item à direita, a 80 metros", joined)
        self.assertIn("Rui deixou óleo à direita, a 25 metros", joined)

    def test_position_and_curve_speech_without_client_throttle(self):
        self.game._handle_race_event(("position", {"position": 3}))
        self.game._handle_race_event(("position", {"position": 2}))
        self.game._handle_race_event(
            ("curve_warning", {"direction": "direita",
                               "strength": 0.6, "distance": 55.0}))
        joined = " | ".join(self.spoken)
        self.assertIn("Posição 3", joined)
        self.assertIn("Posição 2", joined)
        self.assertIn("Curva forte para a direita a 55 metros", joined)


if __name__ == "__main__":
    unittest.main()
