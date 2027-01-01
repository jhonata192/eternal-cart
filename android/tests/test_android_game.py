"""Jogo ligado no Android: menu completo, volumes, corrida, áudio, gráficos."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from eternal_android.app_loop import AndroidApp
from eternal_android.game_audio import GameAudio, engine_band_weights
from eternal_android.gestures import Gesture, GestureRecognizer
from eternal_android.render2d import Renderer2D
from eternal_android.settings_android import AndroidSettings


class FakeSpeech:
    def __init__(self):
        self.spoken = []
        self.volume = None
        self.rate = None

    def speak(self, text, interrupt=False):
        self.spoken.append(text)
        return True

    def set_volume(self, volume):
        self.volume = volume

    def set_rate(self, rate):
        self.rate = rate


class FakeChannel:
    def __init__(self):
        self.volumes = []
        self.busy = True
        self.stopped = False

    def set_volume(self, *args):
        self.volumes.append(args)

    def get_busy(self):
        return self.busy and not self.stopped

    def stop(self):
        self.stopped = True


class FakeSound:
    def __init__(self, path=None, buffer=None):
        self.path = path

    def play(self, loops=0):
        return FakeChannel()

    def set_volume(self, *args):
        pass


class FakeMusic:
    def __init__(self):
        self.loaded = None
        self.volume = None
        self.playing = False

    def load(self, path):
        self.loaded = path

    def set_volume(self, volume):
        self.volume = volume

    def play(self, loops=0, fade_ms=0):
        self.playing = True

    def fadeout(self, ms):
        self.playing = False


class FakeMixer:
    def __init__(self):
        self.music = FakeMusic()
        self.Sound = FakeSound

    def get_init(self):
        return (44100, -16, 2)

    def init(self, **kw):
        pass

    def set_num_channels(self, n):
        pass


class FakePygameAudio:
    def __init__(self):
        self.mixer = FakeMixer()


class FakeSensor:
    def __init__(self, rolls):
        self.rolls = list(rolls)
        self.enabled = False

    def enable(self):
        self.enabled = True
        return True

    def disable(self):
        self.enabled = False

    def read_roll(self):
        return self.rolls.pop(0) if self.rolls else 0.0


def make_app(tmp):
    speech = FakeSpeech()
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    audio = GameAudio(FakePygameAudio(), settings,
                      assets_dir=os.path.join(tmp, "audio"))
    audio.init()
    app = AndroidApp(speech, GestureRecognizer(), settings=settings,
                     audio=audio, sensor=FakeSensor([0.0] * 400))
    return app, speech, settings, audio


def goto(app, action):
    for _ in range(12):
        if app.menu.current.action == action:
            return
        app.handle_gesture(Gesture.SWIPE_RIGHT)
    raise AssertionError(f"não achei {action}, em {app.menu.current.action}")


class MenuCompletoTest(unittest.TestCase):
    def test_offline_pista_veiculo_dificuldade_corrida(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, audio = make_app(tmp)
            app.start()
            self.assertIsNone(audio.music_name)  # abertura segura
            self.assertTrue(app.start_deferred_music())
            self.assertEqual(audio.music_name, "menu")
            goto(app, "play_offline")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "track")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "vehicle")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "difficulty")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "race")
            self.assertIsNotNone(app.race)
            # Musica troca fora do gesto, no update do loop.
            app.update(0.01)
            self.assertEqual(audio.music_name, "race")
            self.assertTrue(any("Controles da corrida" in t
                                for t in speech.spoken))

    def test_tutorial_e_detalhado_paginas(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            app.start()
            goto(app, "tutorial")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "tutorial")
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            self.assertEqual(app.tutorial_index, 1)
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            goto(app, "tutorial_detalhado")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.tutorial_title, "Tutorial detalhado")
            self.assertGreater(len(app.tutorial_pages), 6)

    def test_online_sem_servidor_fala_motivo_e_volta(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            app.start()
            goto(app, "play_online")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "online")
            goto(app, "create_room")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertTrue(any("servidor" in t and "127.0.0.1" in t
                                for t in speech.spoken))
            self.assertEqual(app.screen, "online")

    def test_configuracoes_volumes_separados_persistem(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, audio = make_app(tmp)
            app.start()
            goto(app, "settings")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "settings")
            labels = [i.label for i in app.menu.items]
            for expected in ("Volume da fala", "Volume dos efeitos",
                             "Volume da orientação", "Volume da música",
                             "Volume da corrida"):
                self.assertTrue(any(expected in label for label in labels),
                                labels)
            goto(app, "settings_music_volume")
            before = settings.music_volume
            app.handle_gesture(Gesture.DOUBLE_TAP)
            # Passos exatos de 10%: 45% vira 50%.
            self.assertAlmostEqual(settings.music_volume, 0.5)
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertAlmostEqual(settings.music_volume, 0.4)
            reloaded = AndroidSettings.load(
                os.path.join(tmp, "config.json"))
            self.assertAlmostEqual(reloaded.music_volume, 0.4)
            self.assertTrue(any("Volume da música" in t
                                for t in speech.spoken))


class CorridaTest(unittest.TestCase):
    def _race_app(self, tmp):
        app, speech, settings, audio = make_app(tmp)
        app.start()
        goto(app, "play_offline")
        app.handle_gesture(Gesture.DOUBLE_TAP)  # pista
        app.handle_gesture(Gesture.DOUBLE_TAP)  # veiculo (5D)
        app.handle_gesture(Gesture.DOUBLE_TAP)  # dificuldade
        app.handle_gesture(Gesture.DOUBLE_TAP)  # corrida
        # Passa a contagem.
        for _ in range(200):
            app.update(0.05)
            if app.race.state == "racing":
                break
        return app, speech, audio

    def test_acelera_inclina_pausa_status_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, audio = self._race_app(tmp)
            app.handle_gesture(Gesture.TOUCH_DOWN)
            for _ in range(60):
                app.update(0.05)
            self.assertGreater(app.race.player.speed, 1.0)
            # Inclinação para a direita vira o volante.
            app.sensor.rolls = [25.0] * 50
            for _ in range(20):
                app.update(0.05)
            self.assertGreater(app.race_controller.steering, 0.3)
            # Status falado por toque duplo.
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertTrue(any("Posição" in t for t in speech.spoken))
            # Item por deslize para cima não quebra sem item.
            app.handle_gesture(Gesture.SWIPE_UP)
            app.update(0.05)
            # Pausa por deslize para baixo e retoma.
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "pause")
            goto(app, "resume")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "race")
            # Motor e música da corrida ligados.
            app.update(0.05)
            self.assertEqual(audio.music_name, "race")
            self.assertIsNotNone(audio._engine_channel)

    def test_beep_direcional_e_sons(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, audio = self._race_app(tmp)
            self.assertTrue(audio.curve_beep(pan=0.8, urgency=0.9))
            self.assertIn(("curve_beep", "race"), audio.played)
            for name in ("menu_move", "menu_select", "collision",
                         "curve_end", "error", "finish"):
                self.assertTrue(audio.play(name, category="fx"), name)
            self.assertTrue(audio.play_music("results"))
            self.assertEqual(audio.music_name, "results")


class RenderTest(unittest.TestCase):
    def test_menu_e_corrida_desenham(self):
        class Rect:
            def __init__(self):
                self.centerx = 0
                self.x = 0
                self.y = 0
                self.height = 20

        class Surface:
            def get_size(self):
                return (1280, 720)

            def get_rect(self):
                return Rect()

            def get_width(self):
                return 200

            def get_height(self):
                return 100

            def fill(self, color):
                pass

            def blit(self, *args):
                pass

            def set_alpha(self, alpha):
                pass

        class Font:
            def render(self, text, aa, color):
                return Surface()

        class Draw:
            def rect(self, *args, **kw):
                pass

            def polygon(self, *args, **kw):
                pass

        class Image:
            def load(self, path):
                raise RuntimeError("sem asset no fake")

        class Transform:
            def smoothscale(self, image, size):
                return Surface()

        class Pygame:
            draw = Draw()
            image = Image()
            transform = Transform()

            class font:
                @staticmethod
                def SysFont(name, size):
                    return Font()

        fake = Pygame()
        fake.Surface = Surface
        renderer = Renderer2D(fake, assets_dir="/nonexistent")
        screen = Surface()
        renderer.draw_menu(screen, "Menu principal",
                           ["Jogar offline", "Sair"], 0)
        renderer.draw_text_page(screen, "Tutorial", "página um")
        self.assertEqual(renderer.drawn,
                         ["menu:Menu principal", "texto:Tutorial"])


if __name__ == "__main__":
    unittest.main()


class MotorPitchTest(unittest.TestCase):
    """Pitch do motor por bandas lenta/media/alta, como o desktop."""

    def test_pesos_sobem_com_a_velocidade(self):
        idle0, mid0, high0 = engine_band_weights(0.0)
        self.assertGreater(idle0, 0.9)
        self.assertEqual((mid0, high0), (0.0, 0.0))
        idle1, _mid1, high1 = engine_band_weights(1.0)
        self.assertEqual(idle1, 0.0)
        self.assertGreater(high1, 0.9)
        # Meio do caminho: banda media domina, sem buraco de volume.
        _i, mid_mid, _h = engine_band_weights(0.35)
        self.assertGreater(mid_mid, 0.5)
        for ratio in (0.0, 0.25, 0.5, 0.75, 1.0, 1.2):
            weights = engine_band_weights(ratio)
            self.assertAlmostEqual(
                sum(w * w for w in weights), 1.0, places=6)

    def test_canais_das_bandas_e_parada(self):
        with tempfile.TemporaryDirectory() as tmp:
            _app, _speech, _settings, audio = make_app(tmp)
            audio.update_engine(0.0, 0.0)
            self.assertTrue(all(c is not None
                                for c in audio._engine_band_channels))
            idle_vol = audio._engine_band_channels[0].volumes[-1][0]
            high_vol = audio._engine_band_channels[2].volumes[-1][0]
            self.assertGreater(idle_vol, high_vol)
            audio.update_engine(1.0, 0.0)
            idle_vol = audio._engine_band_channels[0].volumes[-1][0]
            high_vol = audio._engine_band_channels[2].volumes[-1][0]
            self.assertGreater(high_vol, idle_vol)
            self.assertEqual(idle_vol, 0.0)
            audio.stop_engine()
            self.assertEqual(audio._engine_band_channels,
                             [None, None, None])
