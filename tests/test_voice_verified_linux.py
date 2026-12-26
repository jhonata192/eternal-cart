"""Prism primeiro no Linux, sem voltar o jogo mudo (24-26/12/2026).

Histórico: na 2ª ocorrência do jogo mudo no Ubuntu/Orca, o Prism
embutido no .deb vinha primeiro sem detecção de silêncio e
``output()`` retornava sucesso sem produzir som, bloqueando os
fallbacks. A correção temporária rebaixou o Prism no Linux. Regra
atual (26/12/2026): Prism primeiro no Windows e no Linux, e o
fallback só assume com Prism indisponível, falha ou silêncio
detectado. Coberto aqui, tudo headless com fakes:

- ordem no Linux: prism, spd-say -w, espeak-ng (depois pyttsx3);
- Prism (motor) silencioso detectado -- supports_is_speaking, nunca
  entra em fala -- NÃO bloqueia: spd-say fala a mesma frase e o
  espeak nem é acionado;
- spd-say descartando (sai 0 instantâneo) cai para espeak-ng na mesma
  fala, depois do Prism silencioso detectado;
- spd-say travado estoura o timeout curto de backend não confirmado
  e cai para espeak-ng na mesma fala (sem repetir o spd travado);
- sem spd-say e sem espeak-ng, o Prism é tentado (e o silêncio
  detectado sem fallback não trava nem finge sucesso);
- log de diagnóstico em arquivo registra ordem, tentativas e erros;
- ambiente de sessão (HOME/XDG_RUNTIME_DIR/DBUS) é reparado;
- --diagnostico-voz testa prism/spd/espeak separadamente, na ordem;
- o stop do Prism do interrupt que enfileirou um anúncio não corta
  esse anúncio depois.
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

from kart_acessivel import audio
from kart_acessivel.audio import Speech, diagnosticar_voz

LONG_TEXT = (
    "Bem-vindo ao Eternal Cart! Antes de comecar: voce quer ativar as "
    "opcoes de acessibilidade, com leitor de tela, voz e audio "
    "posicional? Use as setas para cima e para baixo e Enter."
)


class FakePrismBackend:
    """Motor do Prism que 'fala' em silêncio e reporta sucesso.

    supports_is_speaking=True e speaking sempre False: é o silêncio
    detectável que tem de derrubar o Prism para o fallback.
    """

    name = "Speech Dispatcher"
    speaking = False

    class features:
        is_screen_reader = False
        is_speech_engine = True
        supports_speak = True
        supports_output = True
        supports_is_speaking = True
        is_supported_at_runtime = True

    def __init__(self, record):
        self.record = record

    def output(self, text, interrupt=False):
        self.record.append(("prism-output", text))
        return None  # sucesso silencioso: o bug

    def speak(self, text, interrupt=False):
        self.record.append(("prism-speak", text))
        return None

    def stop(self):
        self.record.append(("prism-stop", ""))


class FakePrismModule:
    def __init__(self, record):
        self.record = record

    def Context(self):
        record = self.record

        class _Context:
            def create_best(self):
                return FakePrismBackend(record)

        return _Context()


@unittest.skipIf(not sys.platform.startswith("linux"), "ordem do Linux")
class VerifiedVoiceLinuxTest(unittest.TestCase):
    def make_speech(self, scripts, prism_record=None, extra_env=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        log = os.path.join(tmp.name, "commands.log")
        voice_log = os.path.join(tmp.name, "voz.log")
        for name, body in scripts.items():
            path = os.path.join(tmp.name, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\n" + body.replace("@LOG@", log)
                             + "\n")
            os.chmod(path, 0o755)
        env = {"PATH": tmp.name,
               "ETERNAL_CART_VOICE_LOG_PATH": voice_log}
        if extra_env:
            env.update(extra_env)
        prism = (FakePrismModule(prism_record)
                 if prism_record is not None else None)
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(Speech, "_import_prism",
                                  return_value=prism), \
                mock.patch.object(Speech, "_import_accessible_output2",
                                  return_value=None), \
                mock.patch.object(Speech, "_import_pyttsx3",
                                  return_value=None), \
                mock.patch.object(Speech, "_import_optional",
                                  return_value=None):
            speech = Speech()
        self.addCleanup(speech.shutdown)
        # O ambiente dos subprocessos continua com o PATH falso.
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        return speech, log, voice_log

    def wait_for(self, predicate, timeout=6.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return predicate()

    def read(self, path):
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def speak_forced(self, speech, text=LONG_TEXT):
        speech.set_enabled(False)
        self.assertTrue(speech.speak(text, force=True,
                                     priority="urgent",
                                     interrupt=True))

    def test_silent_prism_does_not_block_spd_say(self):
        record = []
        speech, log, voice_log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; sleep 2; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism_record=record)
        # Prism primeiro; fallback atrás, na ordem spd-say, espeak.
        self.assertEqual(speech._backends,
                         ["prism", "speech-dispatcher", "espeak"])
        self.speak_forced(speech)
        self.assertTrue(self.wait_for(
            lambda: "speech-dispatcher" in speech._verified_backends))
        self.assertIn("spd-say -w", self.read(log))
        self.assertNotIn("espeak-ng", self.read(log))
        # Prism foi tentado primeiro, o silêncio foi detectado e o
        # spd-say falou a mesma frase (exclusivo, sem dobrar).
        self.assertEqual([kind for kind, _ in record],
                         ["prism-output"])
        self.assertEqual(speech.backend_name, "speech-dispatcher")
        self.assertIn("backends=prism,speech-dispatcher,espeak",
                      self.read(voice_log))
        self.assertIn("prism silencioso detectado",
                      self.read(voice_log))

    def test_spd_discard_and_silent_prism_fall_to_espeak(self):
        record = []
        speech, log, voice_log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism_record=record)
        self.speak_forced(speech)
        self.assertTrue(self.wait_for(
            lambda: "espeak-ng" in self.read(log)))
        self.assertEqual([kind for kind, _ in record],
                         ["prism-output"])
        self.assertEqual(speech.backend_name, "espeak")
        self.assertIn("descartou", self.read(voice_log))

    def test_spd_hang_times_out_to_espeak_same_utterance(self):
        record = []
        speech, log, voice_log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; sleep 30; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism_record=record)
        # Coleira real de backend não confirmado é curta; no teste,
        # encurta para não esperar ~19 s.
        self.assertLess(speech._command_timeout(LONG_TEXT, "spd-say"),
                        speech._command_timeout(LONG_TEXT, "espeak-ng"))
        with mock.patch.object(Speech, "_command_timeout",
                               return_value=0.5):
            self.speak_forced(speech)
            self.assertTrue(self.wait_for(
                lambda: "espeak-ng" in self.read(log)))
        # O spd travado não é repetido sem voz pt antes do fallback.
        self.assertEqual(self.read(log).count("spd-say"), 1)
        self.assertEqual([kind for kind, _ in record],
                         ["prism-output"])
        self.assertIn("timeout", self.read(voice_log))

    def test_prism_tried_without_spd_and_espeak(self):
        record = []
        speech, log, voice_log = self.make_speech(
            {}, prism_record=record)
        self.assertEqual(speech._backends, ["prism"])
        self.speak_forced(speech)
        self.assertTrue(self.wait_for(lambda: bool(record)))
        self.assertEqual(record[0][0], "prism-output")
        # Silêncio detectado e nenhum fallback: não finge sucesso.
        self.assertTrue(self.wait_for(
            lambda: speech.backend_name == "none"))
        self.assertFalse(speech.available)

    def test_no_voice_packages_logs_install_hint(self):
        speech, log, voice_log = self.make_speech({})
        self.assertFalse(speech.available)
        self.assertIn("SEM BACKEND DE VOZ", self.read(voice_log))
        self.assertIn("apt install speech-dispatcher espeak-ng",
                      self.read(voice_log))

    def test_forced_backend_env_moves_espeak_first(self):
        record = []
        speech, log, voice_log = self.make_speech(
            {"spd-say": 'echo "spd-say $@" >> @LOG@; sleep 2; exit 0',
             "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0'},
            prism_record=record,
            extra_env={"ETERNAL_CART_VOICE_BACKEND": "espeak"})
        self.assertEqual(speech._backends[0], "espeak")

    def test_prism_stop_does_not_cut_own_utterance(self):
        record = []
        speech, log, voice_log = self.make_speech(
            {}, prism_record=record)
        self.speak_forced(speech, text="Menu principal.")
        self.assertTrue(self.wait_for(lambda: bool(record)))
        time.sleep(1.0)  # espera estimada + topo do laço do worker
        self.assertNotIn(("prism-stop", ""), record)

    def test_repair_session_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            bus = os.path.join(tmp, "bus")
            with open(bus, "w", encoding="utf-8") as handle:
                handle.write("")
            env = {"HOME": "/nao/existe"}
            notes = audio._repair_session_env(env, runtime_dir=tmp)
            self.assertTrue(os.path.isdir(env["HOME"]))
            self.assertEqual(env["XDG_RUNTIME_DIR"], tmp)
            self.assertEqual(env["DBUS_SESSION_BUS_ADDRESS"],
                             "unix:path=" + bus)
            self.assertTrue(notes)

    def test_subprocess_env_drops_bogus_voice_vars(self):
        with mock.patch.dict(os.environ, {
                "SPEECHD_ADDRESS": "unix_socket:/nao/existe.sock",
                "ESPEAK_DATA_PATH": "/nao/existe",
                "PATH": "/tmp"}):
            env = Speech._subprocess_env()
        self.assertNotIn("SPEECHD_ADDRESS", env)
        self.assertNotIn("ESPEAK_DATA_PATH", env)
        self.assertIn("/usr/bin", env["PATH"].split(os.pathsep))

    def test_diagnostic_reports_each_backend(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        log = os.path.join(tmp.name, "commands.log")
        for name, body in {
                "spd-say": 'echo "spd-say $@" >> @LOG@; exit 0',
                "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
        }.items():
            path = os.path.join(tmp.name, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\n" + body.replace("@LOG@", log)
                             + "\n")
            os.chmod(path, 0o755)
        env = {"PATH": tmp.name,
               "ETERNAL_CART_VOICE_LOG_PATH":
                   os.path.join(tmp.name, "voz.log")}
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(Speech, "_import_prism",
                                  return_value=None):
            lines, ok = diagnosticar_voz()
        text = "\n".join(lines)
        self.assertTrue(ok)  # espeak verificável funcionou
        self.assertIn("teste 1 (prism/leitor): NAO INSTALADO", text)
        self.assertIn("teste 2 (spd-say", text)
        self.assertIn("FALHOU", text)  # spd descartou instantâneo
        self.assertIn("teste 3 (espeak-ng direto): OK", text)
        self.assertIn("resultado: voz OK", text)


if __name__ == "__main__":
    unittest.main()
