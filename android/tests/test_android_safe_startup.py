"""Abertura segura: menu falado antes de mixer/musica/Prism/graficos."""
import os, sys, time, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eternal_android.app_loop import AndroidApp, FallbackMenu, run_loop
from eternal_android.game_audio import GameAudio
from eternal_android.gestures import GestureRecognizer
from eternal_android.settings_android import AndroidSettings
from eternal_android.speech import AndroidSpeech
from test_android_loop import FakeEvent, FakePygame, FakeSpeech

def batches(n=8):
    return [[] for _ in range(n)] + [[FakeEvent(FakePygame.QUIT)]]

class BrokenAudio:
    def init(self): raise RuntimeError("mixer nativo falhou")
    def play_music(self, name): raise AssertionError("nao devia tocar")
class BrokenMusic:
    def init(self): return True
    def play(self, *a, **k): return True
    def play_music(self, name): raise RuntimeError("ogg nao decodificou")
class BrokenRenderer:
    def draw_menu(self, *a, **k): raise RuntimeError("imagem quebrou")

class SafeStartupTest(unittest.TestCase):
    def run_app(self, **kw):
        stages=[]; speech=FakeSpeech()
        speech.enable_prism=lambda: stages.append("prism liberado") or True
        app=AndroidApp(speech, GestureRecognizer(), menu=FallbackMenu(), on_stage=stages.append, **kw)
        run_loop(FakePygame(batches()), app, on_stage=stages.append, deferred_after_seconds=(0,0,0,0))
        return app,speech,stages
    def test_mixer_quebrado_menu_falado_continua(self):
        app,speech,stages=self.run_app(audio=BrokenAudio())
        self.assertTrue(any("Menu principal" in t for t in speech.spoken))
        self.assertTrue(any("nao iniciaram" in t for t in speech.spoken))
        self.assertIsNone(app.audio)
        joined=" | ".join(stages)
        self.assertLess(joined.index("menu principal anunciado"), joined.index("antes de montar/inicializar audio"))
    def test_musica_quebrada_menu_falado_continua(self):
        app,speech,stages=self.run_app(audio=BrokenMusic())
        self.assertTrue(any("Menu principal" in t for t in speech.spoken))
        self.assertTrue(any("musica nao iniciou" in t for t in speech.spoken))
    def test_grafico_quebrado_menu_falado_continua_e_desliga(self):
        app,speech,stages=self.run_app(renderer=BrokenRenderer())
        self.assertTrue(any("Menu principal" in t for t in speech.spoken))
        self.assertTrue(any("graficos nao iniciaram" in t for t in speech.spoken))
        self.assertIsNone(app.renderer)
        self.assertEqual(sum("graficos falharam" in s for s in stages),1)
    def test_prism_adiado_tts_abre_e_falha_depois(self):
        spoken=[]; stages=[]
        class BrokenPrism:
            class Context:
                def create_best(self): raise RuntimeError("cffi quebrou")
        speech=AndroidSpeech(fallback=lambda t,interrupt=False: spoken.append(t), prism_module=BrokenPrism(), defer_prism=True, on_stage=stages.append)
        speech.initialize(); speech.speak("Menu principal",interrupt=True)
        deadline=time.monotonic()+3
        while not spoken and time.monotonic()<deadline: time.sleep(.02)
        self.assertEqual(spoken,["Menu principal"])
        self.assertTrue(speech.enable_prism())
        speech.speak("Depois",interrupt=True)
        deadline=time.monotonic()+3
        while len(spoken)<2 and time.monotonic()<deadline: time.sleep(.02)
        speech.shutdown(timeout=1)
        self.assertEqual(spoken[-1],"Depois")
        self.assertTrue(any("Prism falhou" in s for s in stages))
    def test_import_prism_quebrado_log_antes_e_tts(self):
        stages=[]; speech=AndroidSpeech(fallback=lambda t,interrupt=False: None, defer_prism=True, on_stage=stages.append)
        def importer(): raise ImportError("_cffi_backend quebrou")
        self.assertFalse(speech.enable_prism(importer=importer))
        self.assertLess(stages.index("fala: antes de importar Prism/cffi"), len(stages)-1)
        self.assertTrue(any("TTS do Android assume" in s for s in stages))
    def test_gameaudio_loga_antes_mixer_e_musica(self):
        stages=[]
        class Mixer:
            def get_init(self): return None
            def init(self,**k): raise RuntimeError("sem mixer")
            class music:
                @staticmethod
                def load(p): raise RuntimeError("sem codec")
        class PG: mixer=Mixer()
        audio=GameAudio(PG(), AndroidSettings(), assets_dir="/tmp", on_stage=stages.append)
        self.assertFalse(audio.init())
        self.assertIn("audio: antes de inicializar mixer pygame", stages)
        audio.ready=True
        self.assertFalse(audio.play_music("menu"))
        self.assertTrue(any(s.startswith("audio: antes de carregar musica menu") for s in stages))

if __name__=="__main__": unittest.main()
