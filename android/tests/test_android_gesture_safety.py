"""Gesto nunca fecha o app (29/12: musica e fala na abertura,
qualquer gesto fechava). Prism nao liberado automaticamente,
sons de menu pre-carregados, nada pesado dentro do gesto."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eternal_android.app_loop import AndroidApp, FallbackMenu, run_loop
from eternal_android.game_audio import GameAudio
from eternal_android.gestures import Gesture, GestureRecognizer
from eternal_android.settings_android import AndroidSettings
from test_android_loop import FakeEvent, FakePygame, FakeSpeech


class PlayingAudio:
    """Audio ja tocando musica, como no aparelho do Juan."""
    def __init__(self, fail_play=False):
        self.fail_play = fail_play
        self.played = []
        self.music = ["menu"]
        self.preloaded = []
    def init(self):
        return True
    def preload(self, names):
        self.preloaded = list(names)
        return len(names)
    def play(self, name, category="fx", pan=0.0, volume=1.0,
             allow_load=True):
        if self.fail_play:
            raise RuntimeError("canal nativo quebrou")
        self.played.append((name, allow_load))
        return True
    def play_music(self, name):
        self.music.append(name)
        return True


def make_app(audio=None, stages=None, speech=None):
    speech = speech or FakeSpeech()
    app = AndroidApp(speech, GestureRecognizer(), menu=FallbackMenu(),
                     audio=audio,
                     on_stage=(stages.append if stages is not None else None))
    return app, speech


class GestureSafetyTest(unittest.TestCase):
    def test_gestos_com_musica_tocando_nao_fecham(self):
        stages = []
        audio = PlayingAudio()
        app, speech = make_app(audio=audio, stages=stages)
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        app.handle_gesture(Gesture.SWIPE_LEFT)
        app.handle_gesture(Gesture.SWIPE_DOWN)
        self.assertTrue(app.running)
        self.assertEqual(audio.music, ["menu"])  # musica nao reinicia
        # Som de menu no gesto nunca carrega pela primeira vez.
        self.assertTrue(all(allow is False for _, allow in audio.played))
        joined = " | ".join(stages)
        self.assertIn("gesto recebido: swipe_right", joined)
        self.assertIn("gesto concluido: swipe_down", joined)

    def test_toque_duplo_e_volta_com_audio_tocando(self):
        audio = PlayingAudio()
        app, speech = make_app(audio=audio)
        # Tutorial abre e volta sem fechar; musica nao troca no gesto.
        for _ in range(2):
            app.handle_gesture(Gesture.SWIPE_RIGHT)
        app.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertEqual(app.screen, "tutorial")
        app.handle_gesture(Gesture.SWIPE_DOWN)
        self.assertEqual(app.screen, "main")
        self.assertTrue(app.running)

    def test_som_que_falha_no_gesto_nao_fecha(self):
        stages = []
        app, speech = make_app(audio=PlayingAudio(fail_play=True),
                               stages=stages)
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertTrue(app.running)
        self.assertTrue(any("Jogar online" in t for t in speech.spoken))
        self.assertTrue(any("som menu_move falhou" in s for s in stages))

    def test_fala_que_falha_no_gesto_nao_fecha(self):
        class BrokenSpeech(FakeSpeech):
            def speak(self, text, interrupt=True):
                raise RuntimeError("tts quebrou")
        stages = []
        app, _ = make_app(audio=PlayingAudio(), stages=stages,
                          speech=BrokenSpeech())
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertTrue(app.running)
        self.assertEqual(app.menu.index, 1)

    def test_grafico_que_falha_depois_do_gesto_nao_fecha(self):
        class BrokenRenderer:
            def draw_menu(self, *a, **k):
                raise RuntimeError("imagem quebrou")
        app, speech = make_app(audio=PlayingAudio())
        app.renderer = BrokenRenderer()
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        app.draw(FakePygame([]).display.set_mode((10, 10))
                 if False else _FakeScreen())
        self.assertTrue(app.running)
        self.assertIsNone(app.renderer)

    def test_prism_so_e_liberado_depois_do_menu_falado(self):
        # A rota nativa de Prism é liberada no passo adiado, fora do
        # primeiro gesto e depois que a abertura/menu foram enfileirados.
        stages = []
        speech = FakeSpeech()
        calls = []
        speech.enable_prism = lambda: calls.append("enable") or True
        app = AndroidApp(speech, GestureRecognizer(),
                         menu=FallbackMenu(), audio=PlayingAudio(),
                         on_stage=stages.append)
        batches = [[], [FakeEvent(FakePygame.QUIT)]]
        run_loop(FakePygame(batches), app, on_stage=stages.append,
                 deferred_after_seconds=(0, 0, 0, 0))
        self.assertEqual(calls, ["enable"])
        self.assertLess(stages.index("menu principal anunciado"),
                        stages.index("antes de liberar Prism apos menu falado"))
        self.assertTrue(any("sons de menu pre-carregados" in s
                            for s in stages))

    def test_preload_retem_e_gesto_nao_carrega(self):
        loads = []
        class Channel:
            def set_volume(self, *a):
                pass
        class FakeSound:
            def __init__(self, path):
                loads.append(path)
            def play(self):
                return Channel()
        class Mixer:
            Sound = FakeSound
            def get_init(self):
                return (44100, -16, 2)
            def get_driver(self):
                return "opensles"
            def get_num_channels(self):
                return 24
            def set_num_channels(self, n):
                pass
            class music:
                @staticmethod
                def set_volume(v):
                    pass
        class PG:
            mixer = Mixer()
        stages = []
        audio = GameAudio(PG(), AndroidSettings(), assets_dir="/tmp",
                          on_stage=stages.append)
        self.assertEqual(audio.preload(["menu_move", "menu_select"]), 2)
        self.assertEqual(len(loads), 2)
        # Tocar no gesto usa o cache, sem novo decode nativo.
        self.assertTrue(audio.play("menu_move", allow_load=False))
        self.assertEqual(len(loads), 2)
        # Som nao pre-carregado e pulado no gesto, com log uma vez.
        self.assertFalse(audio.play("menu_back", allow_load=False))
        self.assertFalse(audio.play("menu_back", allow_load=False))
        self.assertEqual(len(loads), 2)
        self.assertEqual(
            sum("nao pre-carregado" in s for s in stages), 1)


class _FakeScreen:
    def fill(self, color):
        pass


if __name__ == "__main__":
    unittest.main()
