"""Abertura: etapas, janela antes da fala, Prism/TTS Java."""

import os
import sys
import threading
import time
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from eternal_android.app_loop import AndroidApp, FallbackMenu, run_loop
from eternal_android.gestures import GestureRecognizer
from eternal_android.speech import AndroidSpeech
from eternal_android.tts_fallback import AndroidTtsFallback
from test_android_loop import FakeEvent, FakePygame, FakeSpeech


class StartupOrderTest(unittest.TestCase):
    def test_janela_e_flip_antes_da_fala_e_etapas(self):
        stages = []
        speech = FakeSpeech()
        app = AndroidApp(
            speech, GestureRecognizer(), menu=FallbackMenu(),
            on_stage=stages.append,
        )
        order = []
        orig_flip = FakePygame._Display.flip

        def flip(self):
            order.append("flip")

        FakePygame._Display.flip = flip
        try:
            run_loop(
                FakePygame([[FakeEvent(FakePygame.QUIT)]]), app,
                on_stage=stages.append,
                on_first_flip=lambda: order.append("fala"),
            )
        finally:
            FakePygame._Display.flip = orig_flip
        self.assertEqual(order[:2], ["flip", "fala"])
        joined = " | ".join(stages)
        for needle in (
            "display.init ok", "janela SDL aberta", "primeiro flip",
            "abertura segura", "primeira tela enfileirada",
            "menu principal anunciado",
        ):
            self.assertIn(needle, joined)


class _BlockingPrism:
    class Context:
        def create_best(self):
            threading.Event().wait(30)  # trava como no aparelho


class SpeechTimeoutTest(unittest.TestCase):
    def test_prism_travado_cai_para_tts_real(self):
        spoken = []
        stages = []
        speech = AndroidSpeech(
            fallback=lambda text, interrupt=False: spoken.append(text),
            prism_module=_BlockingPrism(),
            prism_timeout=0.2,
            on_stage=stages.append,
        )
        speech.initialize()
        start = time.monotonic()
        speech.speak("menu principal", interrupt=True)
        deadline = start + 5
        while not spoken and time.monotonic() < deadline:
            time.sleep(0.05)
        speech.shutdown(timeout=1)
        self.assertEqual(spoken, ["menu principal"])
        self.assertLess(time.monotonic() - start, 5)
        self.assertTrue(any("Prism falhou" in s for s in stages))


class _FakeBridge:
    """Ponte Java falsa: sem PythonJavaClass, sem proxy."""

    spoken = []
    stopped = 0

    @staticmethod
    def init(activity):
        return True

    @staticmethod
    def isReady():
        return True

    @staticmethod
    def getInitStatus():
        return 0

    @staticmethod
    def getLanguageResult():
        return 0

    @staticmethod
    def getLastError():
        return ""

    @staticmethod
    def speak(text, flush):
        _FakeBridge.spoken.append((text, flush))
        return 0

    @staticmethod
    def stop():
        _FakeBridge.stopped += 1
        return 0


class _FakeActivity:
    mActivity = object()


def _fake_autoclass(name):
    return {
        "org.kivy.android.PythonActivity": _FakeActivity,
        "org.eternalcart.TtsBridge": _FakeBridge,
    }[name]


class TtsBridgeTest(unittest.TestCase):
    def test_tts_java_fala_sem_proxy(self):
        stages = []
        _FakeBridge.spoken = []
        tts = AndroidTtsFallback(
            autoclass=_fake_autoclass,
            on_stage=stages.append,
        )
        tts.speak("Eternal Cart", interrupt=True)
        tts.speak("Menu principal")
        self.assertEqual(
            _FakeBridge.spoken,
            [("Eternal Cart", True), ("Menu principal", False)],
        )
        self.assertTrue(any("TTS Android: pronto" in s for s in stages))
        self.assertTrue(any("fala aceita" in s for s in stages))

    def test_prewarm_thread_principal_thread_voz_sem_autoclass(self):
        # Log 01:23: autoclass na thread de voz = classloader do
        # sistema, ClassNotFound TtsBridge mesmo com a classe no dex.
        main_ident = threading.get_ident()
        _FakeBridge.spoken = []

        def autoclass_so_principal(name):
            if threading.get_ident() != main_ident:
                raise RuntimeError(
                    "ClassNotFoundException " + name
                )
            return _fake_autoclass(name)

        tts = AndroidTtsFallback(autoclass=autoclass_so_principal)
        self.assertTrue(tts.prewarm())
        errors = []

        def falar_na_thread_voz():
            try:
                tts.speak("Menu principal", interrupt=True)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        worker = threading.Thread(target=falar_na_thread_voz)
        worker.start(); worker.join(timeout=5)
        self.assertEqual(errors, [])
        self.assertEqual(_FakeBridge.spoken, [("Menu principal", True)])

    def test_sem_pythonjavaclass_no_caminho_tts(self):
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "eternal_android", "tts_fallback.py",
        )
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        # A docstring cita o erro; o codigo nao pode usar o proxy.
        code = source.split('"""', 2)[-1]
        self.assertNotIn("PythonJavaClass", code)
        self.assertNotIn("java_method", code)
        self.assertIn("org.eternalcart.TtsBridge", code)


class SpeechErrorSpamTest(unittest.TestCase):
    def test_erro_repetido_nao_spamma_log(self):
        stages = []

        def broken(text, interrupt=False):
            raise RuntimeError("ClassNotFoundException exemplo\nstack")

        speech = AndroidSpeech(
            fallback=broken,
            prism_module=FakePrismFail(),
            on_stage=stages.append,
        )
        speech.initialize()
        for i in range(4):
            speech.speak(f"anuncio {i}")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if sum("TTS fallback falhou" in s for s in stages) >= 1:
                break
            time.sleep(0.05)
        time.sleep(0.3)
        speech.shutdown(timeout=1)
        self.assertEqual(
            sum("TTS fallback falhou" in s for s in stages), 1
        )
        self.assertEqual(sum("Prism falhou" in s for s in stages), 1)
        self.assertTrue(all("\n" not in s for s in stages))


class FakePrismFail:
    class Context:
        def create_best(self):
            raise ImportError("EM_X86_64 instead of EM_AARCH64")


if __name__ == "__main__":
    unittest.main()
