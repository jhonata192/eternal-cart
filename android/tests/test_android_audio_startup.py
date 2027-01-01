"""Audio pos-menu: sobe por tempo/gesto/corrida, nunca mudo sem log.

Regressao do log 29/12 09:47: graficos prontos e mixer/musica/
Prism nunca logaram; Juan so ouviu falas e posicao repetida.
"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eternal_android.app_loop import AndroidApp, FallbackMenu, run_loop
from eternal_android.gestures import Gesture, GestureRecognizer
from eternal_android.settings_android import AndroidSettings
from test_android_loop import FakeEvent, FakePygame, FakeSpeech


class FakeAudio:
    def __init__(self, ok=True):
        self.ok = ok
        self.played = []
        self.music = []
    def init(self):
        return self.ok
    def preload(self, names):
        return len(names)
    def play(self, name, category="fx", pan=0.0, volume=1.0, allow_load=True):
        self.played.append(name)
        return True
    def play_music(self, name):
        self.music.append(name)
        return True


def make_app(audio=None, stages=None):
    speech = FakeSpeech()
    app = AndroidApp(speech, GestureRecognizer(), menu=FallbackMenu(),
                     audio=audio,
                     on_stage=(stages.append if stages is not None else None))
    return app, speech


class AudioStartupTest(unittest.TestCase):
    def test_audio_sobe_por_tempo_mesmo_com_poucos_frames(self):
        # Prazos vencidos com 2 frames: audio e musica rodam antes
        # dos graficos, sem esperar contagem de frames.
        stages = []
        audio = FakeAudio()
        app, speech = make_app(audio=audio, stages=stages)
        batches = [[], [FakeEvent(FakePygame.QUIT)]]
        run_loop(FakePygame(batches), app, on_stage=stages.append,
                 deferred_after_seconds=(0, 0, 999, 999))
        joined = " | ".join(stages)
        self.assertIn("antes de montar/inicializar audio", joined)
        self.assertIn("audio/mixer prontos", joined)
        self.assertEqual(audio.music, ["menu"])
        self.assertNotIn("graficos 2D prontos", joined)

    def test_gesto_nao_sobe_audio_pesado_mas_fala_continua(self):
        # 29/12: musica e fala na abertura, gesto fechava. Gesto
        # nunca inicializa mixer/musica/Prism; passos adiados por
        # tempo sobem o audio fora do toque.
        stages = []
        audio = FakeAudio()
        app, speech = make_app(audio=None, stages=stages)
        calls = []
        app.ensure_audio = lambda: calls.append(1)
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertEqual(calls, [])
        self.assertTrue(app.running)
        self.assertTrue(any("Jogar online" in t for t in speech.spoken))
        # Com audio ja pronto, o som de navegacao toca no gesto.
        app.audio = audio
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertIn("menu_move", audio.played)

    def test_sem_audio_loga_uma_vez_em_vez_de_silencio(self):
        stages = []
        app, speech = make_app(audio=None, stages=stages)
        app._music("menu")
        app._play("menu_move")
        self.assertEqual(
            sum("audio indisponivel" in s for s in stages), 1)

    def test_mixer_quebrado_loga_e_fala_fallback(self):
        stages = []
        app, speech = make_app(audio=FakeAudio(ok=False), stages=stages)
        batches = [[], [FakeEvent(FakePygame.QUIT)]]
        run_loop(FakePygame(batches), app, on_stage=stages.append,
                 deferred_after_seconds=(0, 0, 999, 999))
        self.assertIsNone(app.audio)
        self.assertTrue(any("audio desligado" in s for s in stages))
        self.assertTrue(any("nao iniciaram" in t for t in speech.spoken))

    def test_volumes_padrao_audiveis(self):
        settings = AndroidSettings().validate()
        for name in ("voice_volume", "fx_volume", "music_volume",
                     "race_volume", "guidance_volume"):
            self.assertGreater(getattr(settings, name), 0.2, name)
            self.assertLessEqual(getattr(settings, name),
                                 1.0 if name == "guidance_volume" else 0.9,
                                 name)
        # Configuracao antiga zerada continua zerada so se o
        # jogador zerou; o padrao de fabrica nunca e zero.
        old = AndroidSettings.from_dict({"music_volume": 0.0})
        self.assertEqual(old.music_volume, 0.0)

    def test_posicao_nao_repete_sem_intervalo(self):
        app, speech = make_app(audio=FakeAudio())
        app._elapsed = 10.0
        app._race_event("position", {"position": 3})
        app._elapsed = 11.0
        app._race_event("position", {"position": 1})
        app._elapsed = 12.0
        app._race_event("position", {"position": 3})
        spoken = [t for t in speech.spoken if t.startswith("Posição")]
        self.assertEqual(spoken, ["Posição 3."])
        app._elapsed = 19.0
        app._race_event("position", {"position": 1})
        spoken = [t for t in speech.spoken if t.startswith("Posição")]
        self.assertEqual(spoken, ["Posição 3.", "Posição 1."])


if __name__ == "__main__":
    unittest.main()
