"""Regressão do bug de 24/12/2026: jogo mudo no Linux (.deb).

O jogador cego instalou o .deb, abriu o jogo e só ouviu o título da
janela pelo leitor de tela: a pergunta de acessibilidade nunca foi
falada. Causas cobertas aqui, com comandos falsos no ``PATH``:

- ``spd-say`` falhando (código != 0) tem de cair para o ``espeak-ng``
  **na mesma fala**, sem silêncio;
- ``spd-say`` morrendo por sinal (crash, ex.: biblioteca do bundle do
  PyInstaller carregada pelo comando do sistema) também -- antes,
  sinal contava como "interrupção intencional" e nenhum fallback
  falava, para sempre;
- ``spd-say -w`` saindo com 0 rápido demais (speech-dispatcher aceitou
  e descartou a mensagem, sem sintetizador para o idioma) também cai
  para o ``espeak-ng`` -- antes, sem ``-w``, ele só enfileirava e
  saía com 0 mesmo descartando;
- sem ``spd-say``, o ``espeak-ng`` fala direto; sem nenhum dos dois,
  ``available`` é ``False`` e nada lança exceção;
- o subprocesso de voz recebe o ambiente sem o ``LD_LIBRARY_PATH`` do
  bundle do PyInstaller (restaurado de ``LD_LIBRARY_PATH_ORIG``);
- a fala forçada da primeira abertura (``force=True``) sai mesmo com a
  acessibilidade desligada, pelo backend que funcionar.

Tudo headless: nenhum comando real de voz é executado.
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


@unittest.skipIf(sys.platform.startswith("win"), "comandos Unix falsos")
class SpeechFallbackTest(unittest.TestCase):
    def make_speech(self, scripts, extra_env=None):
        """Speech só com os comandos falsos de ``scripts`` no PATH."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        log = os.path.join(tmp.name, "log.txt")
        for name, body in scripts.items():
            path = os.path.join(tmp.name, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\n" + body.replace("@LOG@", log) + "\n")
            os.chmod(path, 0o755)
        env = {"PATH": tmp.name}
        if extra_env:
            env.update(extra_env)
        # O PATH falso fica valendo o teste inteiro (addCleanup),
        # não só na construção: _refresh_system_commands reprocura
        # spd-say/espeak-ng a cada fala e, com o PATH real de
        # volta, um spd-say real da máquina entrava na frente do
        # espeak-ng falso (falha só onde há spd-say instalado e
        # não há espeak-ng -- ambiente, não código).
        for patcher in (
                mock.patch.dict(os.environ, env),
                mock.patch.object(Speech, "_import_prism",
                                  return_value=None),
                mock.patch.object(Speech, "_import_accessible_output2",
                                  return_value=None),
                mock.patch.object(Speech, "_import_pyttsx3",
                                  return_value=None),
                mock.patch.object(Speech, "_import_optional",
                                  return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        speech = Speech()
        self.addCleanup(speech.shutdown)
        return speech, log

    def wait_log(self, log, needle, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if os.path.exists(log):
                with open(log, encoding="utf-8") as handle:
                    content = handle.read()
                if needle in content:
                    return content
            time.sleep(0.02)
        if os.path.exists(log):
            with open(log, encoding="utf-8") as handle:
                return handle.read()
        return ""

    def speak_forced(self, speech):
        # Como a primeira abertura: acessibilidade ainda desligada e a
        # pergunta sai com force=True.
        speech.set_enabled(False)
        self.assertTrue(
            speech.speak(LONG_TEXT, force=True, priority="urgent"))

    def test_spd_say_failure_falls_back_to_espeak_same_utterance(self):
        speech, log = self.make_speech({
            "spd-say": 'echo "spd-say $@" >> @LOG@; exit 1',
            "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
        })
        self.assertEqual(speech.backend_name, "speech-dispatcher")
        self.speak_forced(speech)
        content = self.wait_log(log, "espeak-ng")
        self.assertIn("spd-say -w", content)
        self.assertIn("espeak-ng", content)
        self.assertIn(LONG_TEXT[:30], content)
        self.assertEqual(speech.backend_name, "espeak")
        self.assertTrue(speech.available)

    def test_spd_say_crash_signal_falls_back_to_espeak(self):
        speech, log = self.make_speech({
            "spd-say": 'echo "spd-say $@" >> @LOG@; kill -SEGV $$',
            "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
        })
        self.speak_forced(speech)
        content = self.wait_log(log, "espeak-ng")
        self.assertIn("espeak-ng", content)
        self.assertEqual(speech.backend_name, "espeak")

    def test_spd_say_silent_discard_falls_back_to_espeak(self):
        # Sai com 0 instantaneamente: enfileirou/descartou, nao falou
        # um texto longo. Tem de cair para o espeak-ng.
        speech, log = self.make_speech({
            "spd-say": 'echo "spd-say $@" >> @LOG@; exit 0',
            "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
        })
        self.speak_forced(speech)
        content = self.wait_log(log, "espeak-ng")
        self.assertIn("espeak-ng", content)

    def test_spd_say_speaking_does_not_also_use_espeak(self):
        # spd-say -w que demora o tempo plausivel da fala: sucesso, e
        # o espeak nao fala junto (backends exclusivos).
        speech, log = self.make_speech({
            "spd-say": 'echo "spd-say $@" >> @LOG@; sleep 2; exit 0',
            "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
        })
        self.speak_forced(speech)
        content = self.wait_log(log, "spd-say")
        time.sleep(2.5)
        with open(log, encoding="utf-8") as handle:
            content = handle.read()
        self.assertIn("spd-say -w", content)
        self.assertNotIn("espeak-ng", content)
        self.assertEqual(speech.backend_name, "speech-dispatcher")

    def test_no_spd_say_espeak_speaks_directly(self):
        speech, log = self.make_speech({
            "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
        })
        self.assertEqual(speech.backend_name, "espeak")
        self.speak_forced(speech)
        self.assertIn("espeak-ng", self.wait_log(log, "espeak-ng"))

    def test_no_backend_is_silent_but_safe(self):
        speech, log = self.make_speech({})
        self.assertFalse(speech.available)
        self.assertEqual(speech.backend_name, "none")
        self.speak_forced(speech)
        time.sleep(0.3)
        self.assertEqual(speech.last_text, LONG_TEXT)

    def test_subprocess_env_restores_ld_library_path(self):
        speech, log = self.make_speech(
            {
                "spd-say": 'echo "LD=[$LD_LIBRARY_PATH]" >> @LOG@; '
                           'sleep 2; exit 0',
                "espeak-ng": 'echo "espeak-ng $@" >> @LOG@; exit 0',
            },
            extra_env={
                "LD_LIBRARY_PATH": "/usr/lib/eternal-cart/_internal",
                "LD_LIBRARY_PATH_ORIG": "/original/do/sistema",
            },
        )
        # O ambiente do processo do jogo continua envenenado (bundle);
        # so o subprocesso de voz recebe o original restaurado.
        with mock.patch.dict(os.environ, {
                "LD_LIBRARY_PATH": "/usr/lib/eternal-cart/_internal",
                "LD_LIBRARY_PATH_ORIG": "/original/do/sistema"}):
            self.speak_forced(speech)
            content = self.wait_log(log, "LD=")
        self.assertIn("LD=[/original/do/sistema]", content)


if __name__ == "__main__":
    unittest.main()
