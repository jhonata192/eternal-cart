"""Prism primeiro no Windows e no Linux (26/12/2026).

Regra coberta, tudo headless com fakes (nenhum leitor/TTS real):

- ordem: Prism é o primeiro backend nos dois sistemas; atrás dele,
  no Linux, spd-say -> espeak -> pyttsx3; no Windows,
  accessible-output2 -> pyttsx3 -> espeak;
- Prism leitor de tela (NVDA/JAWS/Orca) que reporta sucesso fala
  sozinho: nenhum fallback é acionado para o mesmo texto (nunca voz
  dobrada), mesmo sem ``speaking`` para confirmar;
- Prism motor do sistema que entra em fala (``speaking=True``) é
  confirmado e também fala sozinho;
- fallback só com Prism indisponível (``create_best`` falha, backend
  mudo, ``is_supported_at_runtime`` falso), falha ao falar (exceção)
  ou silêncio detectado (motor com ``supports_is_speaking`` que
  nunca entra em fala, volume do motor em zero);
- falha só de criação não descarta o Prism: ele é tentado de novo no
  próximo anúncio (leitor aberto depois do jogo passa a ser usado);
- a pergunta de abertura continua saindo com ``force=True`` pelo
  Prism mesmo com a acessibilidade ainda desligada (a escolha salva
  em si é coberta por test_game_smoke/test_accessibility).
"""

import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.audio import Speech

LONG_TEXT = (
    "Bem-vindo ao Eternal Cart! Antes de comecar: voce quer ativar as "
    "opcoes de acessibilidade, com leitor de tela, voz e audio "
    "posicional? Use as setas para cima e para baixo e Enter."
)


class FakeFeatures:
    def __init__(self, reader=True, engine=False, speaking=False,
                 runtime=True):
        self.is_screen_reader = reader
        self.is_speech_engine = engine
        self.supports_speak = True
        self.supports_output = True
        self.supports_is_speaking = speaking
        self.is_supported_at_runtime = runtime


class FakeBackend:
    def __init__(self, record, name="NVDA", features=None,
                 speaking=False, volume=0.5, fail=False):
        self.record = record
        self.name = name
        self.features = features or FakeFeatures()
        self.speaking = speaking
        self.volume = volume
        self.rate = 0.5
        self.fail = fail

    def output(self, text, interrupt=False):
        self.record.append(("prism-output", text))
        if self.fail:
            raise RuntimeError("leitor fechou no meio")
        return None

    def speak(self, text, interrupt=False):
        self.record.append(("prism-speak", text))
        return None

    def stop(self):
        self.record.append(("prism-stop", ""))


class FakePrismModule:
    """Context.create_best devolve os backends da fila, um por chamada.

    Item ``None``/exceção simula Prism indisponível naquela tentativa.
    """

    def __init__(self, backends):
        self.backends = list(backends)

    def Context(self):
        outer = self

        class _Context:
            def create_best(self):
                item = outer.backends.pop(0) if outer.backends else None
                if isinstance(item, Exception):
                    raise item
                if item is None:
                    raise ValueError("nenhum backend utilizavel")
                return item

        return _Context()


class FakePyttsx3:
    def __init__(self, record):
        self.record = record

    def init(self):
        record = self.record

        class _Engine:
            def setProperty(self, name, value):
                pass

            def getProperty(self, name):
                return []

            def say(self, text):
                record.append(("pyttsx3", text))

            def runAndWait(self):
                pass

        return _Engine()


class PrismFirstTest(unittest.TestCase):
    def make_speech(self, scripts=None, prism=None, pyttsx3_record=None,
                    platform=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        log = os.path.join(tmp.name, "commands.log")
        for name, body in (scripts or {}).items():
            path = os.path.join(tmp.name, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\n"
                             + body.replace("@LOG@", log) + "\n")
            os.chmod(path, 0o755)
        env = {"PATH": tmp.name,
               "ETERNAL_CART_VOICE_LOG_PATH":
                   os.path.join(tmp.name, "voz.log")}
        patches = [
            mock.patch.dict(os.environ, env),
            mock.patch.object(Speech, "_import_prism",
                              return_value=prism),
            mock.patch.object(Speech, "_import_accessible_output2",
                              return_value=None),
            mock.patch.object(
                Speech, "_import_pyttsx3",
                return_value=(FakePyttsx3(pyttsx3_record)
                              if pyttsx3_record is not None else None)),
            mock.patch.object(Speech, "_import_optional",
                              return_value=None),
        ]
        if platform:
            patches.append(mock.patch.object(sys, "platform", platform))
            # shutil.which do Linux quebra com platform=win32; no
            # Windows de verdade ele acha espeak-ng.exe/powershell.
            from kart_acessivel import audio as audio_module
            patches.append(mock.patch.object(
                audio_module.shutil, "which",
                side_effect=lambda name, path=None: (
                    os.path.join(tmp.name, name)
                    if name in (scripts or {}) else None)))
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        speech = Speech()
        self.addCleanup(speech.shutdown)
        return speech, log

    def read(self, path):
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def wait_for(self, predicate, timeout=6.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return predicate()

    def fallback_spoke(self, log, tts, needle="espeak-ng"):
        # Linux: comando falso grava no log. Windows: script .sh nao
        # executa e o fallback que fala e o pyttsx3 falso (ordem
        # prism -> accessible-output2 -> pyttsx3 -> espeak).
        return needle in self.read(log) or bool(tts)

    def speak_opening(self, speech):
        # Primeira abertura: acessibilidade desligada, pergunta forçada.
        speech.set_enabled(False)
        self.assertTrue(speech.speak(LONG_TEXT, force=True,
                                     priority="urgent",
                                     interrupt=True))

    @unittest.skipIf(not sys.platform.startswith("linux"),
                     "ordem do Linux")
    def test_linux_order_prism_spd_espeak_pyttsx3(self):
        record, tts = [], []
        speech, _log = self.make_speech(
            {"spd-say": "exit 0", "espeak-ng": "exit 0"},
            prism=FakePrismModule([FakeBackend(record)]),
            pyttsx3_record=tts)
        self.assertEqual(
            speech._backends,
            ["prism", "speech-dispatcher", "espeak", "pyttsx3"])
        self.assertEqual(speech.backend_name, "prism")

    def test_windows_order_prism_first(self):
        record, tts = [], []
        speech, _log = self.make_speech(
            {"espeak-ng": "exit 0"},
            prism=FakePrismModule([FakeBackend(record)]),
            pyttsx3_record=tts, platform="win32")
        self.assertEqual(speech._backends[0], "prism")
        self.assertLess(speech._backends.index("pyttsx3"),
                        speech._backends.index("espeak"))

    def test_reader_prism_speaks_alone_no_fallback(self):
        record, tts = [], []
        speech, log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; sleep 2; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism=FakePrismModule([FakeBackend(record, name="Orca")]),
            pyttsx3_record=tts)
        self.speak_opening(speech)
        self.assertTrue(self.wait_for(lambda: bool(record)))
        time.sleep(0.4)
        self.assertEqual([k for k, _ in record], ["prism-output"])
        self.assertEqual(self.read(log), "")  # fallback nem acionado
        self.assertEqual(tts, [])
        self.assertEqual(speech.backend_name, "prism")
        self.assertTrue(speech.prism_is_screen_reader)

    def test_engine_prism_speaking_confirmed_no_fallback(self):
        record, tts = [], []
        backend = FakeBackend(
            record, name="Speech Dispatcher",
            features=FakeFeatures(reader=False, engine=True,
                                  speaking=True),
            speaking=True)
        speech, log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism=FakePrismModule([backend]), pyttsx3_record=tts)
        self.speak_opening(speech)
        self.assertTrue(self.wait_for(lambda: speech._prism_verified))
        self.assertEqual(self.read(log), "")
        self.assertEqual(tts, [])
        self.assertEqual(speech.backend_name, "prism")

    def test_unavailable_prism_falls_back_same_utterance(self):
        tts = []
        speech, log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; sleep 2; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism=FakePrismModule([ValueError("sem backend")]),
            pyttsx3_record=tts)
        self.speak_opening(speech)
        self.assertTrue(self.wait_for(
            lambda: self.fallback_spoke(log, tts, "spd-say")))
        self.assertNotIn("espeak-ng", self.read(log))

    def test_mute_and_runtime_false_prism_fall_back(self):
        for backend in (
                FakeBackend([], name="Clipboard",
                            features=FakeFeatures(reader=False,
                                                  engine=False)),
                FakeBackend([], name="Orca",
                            features=FakeFeatures(runtime=False))):
            tts = []
            speech, log = self.make_speech(
                {"espeak-ng":
                 'echo "espeak-ng $@" >> @LOG@; exit 0'},
                prism=FakePrismModule([backend]),
                pyttsx3_record=tts)
            self.speak_opening(speech)
            self.assertTrue(self.wait_for(
                lambda: self.fallback_spoke(log, tts)))
            speech.shutdown()

    def test_prism_speak_failure_falls_back_and_is_dropped(self):
        record, tts = [], []
        speech, log = self.make_speech(
            {"espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism=FakePrismModule(
                [FakeBackend(record, fail=True)]),
            pyttsx3_record=tts)
        self.speak_opening(speech)
        self.assertTrue(self.wait_for(
            lambda: self.fallback_spoke(log, tts)))
        self.assertNotIn("prism", speech._backends)

    def test_engine_volume_zero_is_detected_silence(self):
        record, tts = [], []

        class ZeroVolumeBackend(FakeBackend):
            @property
            def volume(self):
                return 0.0

            @volume.setter
            def volume(self, value):
                pass  # motor ignora o ajuste: continua mudo

        backend = ZeroVolumeBackend(
            record, name="SAPI",
            features=FakeFeatures(reader=False, engine=True,
                                  speaking=True),
            speaking=True)
        speech, log = self.make_speech(
            {"espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism=FakePrismModule([backend]), pyttsx3_record=tts)
        self.speak_opening(speech)
        self.assertTrue(self.wait_for(
            lambda: self.fallback_spoke(log, tts)))
        self.assertEqual(record, [])  # nem tentou falar mudo

    def test_creation_failure_retries_prism_next_utterance(self):
        record, tts = [], []
        speech, log = self.make_speech(
            {"espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism=FakePrismModule(
                [ValueError("leitor fechado"),
                 FakeBackend(record, name="NVDA")]),
            pyttsx3_record=tts)
        self.speak_opening(speech)
        self.assertTrue(self.wait_for(
            lambda: self.fallback_spoke(log, tts)))
        self.assertIn("prism", speech._backends)  # não descartado
        speech.set_enabled(True)
        speech.speak(LONG_TEXT, priority="urgent", interrupt=True)
        self.assertTrue(self.wait_for(lambda: bool(record)))
        self.assertEqual(speech.backend_name, "prism")


if __name__ == "__main__":
    unittest.main()
