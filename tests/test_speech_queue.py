"""Testes da fila de fala e da saturação de áudio posicional.

Cobrem a API nova de ``audio.Speech`` (prioridade, validade/TTL, chave de
coalescência, teto de pendentes e ducking) e o teto de motores
posicionais de ``audio.SoundBank`` -- os dois pontos da reprovação de
áudio da rodada 1 (saturação/fila): um aviso urgente não pode ficar
atrás de uma fila infinita de anúncios velhos, e oponentes demais não
podem roubar todos os canais do mixer.

Tudo headless e silencioso: o backend de voz é substituído por um
gravador falso (``_say``) que pode ser bloqueado num ``threading.Event``
para a fila acumular de forma determinística, e o ``SoundBank`` é
criado sem pygame (só o estado lógico dos motores posicionais).

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -p "test_speech_queue.py" -v
"""

import os
import sys
import threading
import time
import unittest
from unittest import mock

# Permite rodar a suíte de qualquer diretório, não só da raiz do projeto.
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.audio import SoundBank, Speech

BLOCKER = "fala que bloqueia a fila"


def make_silent_speech():
    """Speech sem nenhum backend real (nem leitor de tela, nem TTS)."""
    with mock.patch.dict(
        sys.modules,
        {"pyttsx3": None, "accessible_output2": None, "speechd": None},
    ), mock.patch("kart_acessivel.audio.shutil.which", return_value=None):
        return Speech(rate=180, volume=0.8)


def wait_until(predicate, timeout=3.0):
    """Espera (poll curto) até ``predicate()`` ser verdade."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class SpeechQueueTest(unittest.TestCase):
    """Fila de fala: teto, prioridade, chave, TTL e interrupt."""

    def setUp(self):
        self.speech = make_silent_speech()
        self.spoken = []
        self.gate = threading.Event()
        self.gate.set()  # por padrão o backend falso não bloqueia

        def fake_say(text, interrupt=False):
            self.spoken.append(text)
            if text == BLOCKER:
                # Segura a thread de voz até o teste liberar, para os
                # anúncios seguintes acumularem na fila.
                self.gate.wait(timeout=5.0)
            return True

        self.speech._say = fake_say

    def tearDown(self):
        self.gate.set()
        self.speech.shutdown()

    def block_queue(self):
        """Ocupa a thread de voz; o que vier depois fica pendente."""
        self.gate.clear()
        self.assertTrue(self.speech.speak(BLOCKER))
        self.assertTrue(
            wait_until(lambda: self.spoken == [BLOCKER]),
            "a fala bloqueante não chegou ao backend",
        )

    def drain(self):
        """Libera a fila e espera ela esvaziar por completo."""
        self.gate.set()
        self.assertTrue(
            wait_until(lambda: self.speech.pending_count == 0),
            f"fila não esvaziou: {self.speech.pending_count} pendentes",
        )
        # A última fala pode ainda estar no backend falso.
        self.assertTrue(wait_until(lambda: not self.speech.is_speaking))

    def test_queue_is_capped_and_oldest_low_priority_falls(self):
        # Saturação: 40 anúncios com a voz ocupada não podem virar 40
        # falas atrasadas -- a fila tem teto (MAX_PENDING).
        self.block_queue()
        for i in range(40):
            self.speech.speak(f"aviso {i}")
        self.assertLessEqual(self.speech.pending_count,
                             Speech.MAX_PENDING)
        self.assertEqual(self.speech.pending_count, Speech.MAX_PENDING)

        # Fila cheia de anúncios normais: um de prioridade baixa é
        # recusado em vez de atrasar os demais...
        self.assertFalse(self.speech.speak("aviso fraco", priority="low"))
        self.assertEqual(self.speech.pending_count, Speech.MAX_PENDING)
        # ...mas um urgente entra, derrubando o pendente mais antigo.
        self.assertTrue(self.speech.speak("curva fechada!",
                                          priority="urgent"))
        self.assertEqual(self.speech.pending_count, Speech.MAX_PENDING)

        self.drain()
        # Só os mais novos sobrevivem; os velhos foram descartados.
        self.assertNotIn("aviso 0", self.spoken)
        self.assertNotIn("aviso 27", self.spoken)
        self.assertIn("aviso 39", self.spoken)
        self.assertIn("curva fechada!", self.spoken)
        self.assertLessEqual(len(self.spoken), Speech.MAX_PENDING + 2)

    def test_priority_order_urgent_first(self):
        self.block_queue()
        self.speech.speak("baixa", priority="low")
        self.speech.speak("normal", priority="normal")
        self.speech.speak("alta", priority="high")
        self.speech.speak("urgente", priority="urgent")
        self.assertEqual(self.speech.pending_count, 4)
        self.drain()
        self.assertEqual(
            self.spoken,
            [BLOCKER, "urgente", "alta", "normal", "baixa"],
        )

    def test_same_key_replaces_pending_announcement(self):
        # Só a posição mais nova importa: a pendente com a mesma chave
        # é substituída, não enfileirada atrás da velha.
        self.block_queue()
        self.speech.speak("Posição 5", key="posicao")
        self.speech.speak("Posição 3", key="posicao")
        self.speech.speak("Volta 2", key="volta")
        self.assertEqual(self.speech.pending_count, 2)
        self.drain()
        self.assertIn("Posição 3", self.spoken)
        self.assertNotIn("Posição 5", self.spoken)
        self.assertIn("Volta 2", self.spoken)

    def test_identical_pending_announcements_coalesce(self):
        self.block_queue()
        for _ in range(3):
            self.assertTrue(self.speech.speak("Fora da pista!"))
        self.assertEqual(self.speech.pending_count, 1)
        self.drain()
        self.assertEqual(self.spoken.count("Fora da pista!"), 1)

    def test_expired_announcement_is_dropped_without_speaking(self):
        # Anúncio velho de corrida só atrapalha: vencido na fila, cai
        # sem falar. expires=0 já nasce vencido e nem enfileira.
        self.assertFalse(self.speech.speak("já vencido", expires=0))
        self.block_queue()
        self.assertTrue(self.speech.speak("curva antiga", ttl=0.05))
        time.sleep(0.2)  # vence enquanto a voz está ocupada
        self.drain()
        self.assertNotIn("curva antiga", self.spoken)
        self.assertNotIn("já vencido", self.spoken)

    def test_interrupt_discards_lower_priority_pending(self):
        self.block_queue()
        self.speech.speak("fraco", priority="low")
        self.speech.speak("comum", priority="normal")
        self.assertEqual(self.speech.pending_count, 2)
        self.assertTrue(self.speech.speak("Óleo na pista!",
                                          interrupt=True,
                                          priority="urgent"))
        # O interrupt descartou os pendentes de prioridade menor.
        self.assertEqual(self.speech.pending_count, 1)
        self.drain()
        self.assertEqual(self.spoken, [BLOCKER, "Óleo na pista!"])

    def test_stop_and_disable_clear_the_queue(self):
        self.block_queue()
        self.speech.speak("pendente um")
        self.speech.speak("pendente dois")
        self.assertEqual(self.speech.pending_count, 2)
        self.speech.stop()
        self.assertEqual(self.speech.pending_count, 0)
        self.drain()
        self.assertEqual(self.spoken, [BLOCKER])

        self.block_queue()
        self.speech.speak("pendente três")
        self.assertEqual(self.speech.pending_count, 1)
        self.speech.set_enabled(False)
        self.assertEqual(self.speech.pending_count, 0)
        self.drain()
        self.assertNotIn("pendente três", self.spoken)


class DuckingTest(unittest.TestCase):
    """Ducking: motor/efeitos baixam enquanto a voz fala."""

    def test_attach_ducking_ducks_during_speech(self):
        speech = make_silent_speech()
        spoken = []
        speech._say = lambda text, interrupt=False: spoken.append(text)
        calls = []

        class FakeBank:
            def duck(self):
                calls.append("duck")

            def unduck(self):
                calls.append("unduck")

        try:
            speech.attach_ducking(FakeBank())
            self.assertTrue(speech.speak("Curva para a direita"))
            self.assertTrue(wait_until(lambda: spoken))
            self.assertTrue(
                wait_until(lambda: calls and calls[-1] == "unduck"),
                f"ducking não restaurou: {calls}",
            )
            self.assertEqual(calls[0], "duck")
        finally:
            speech.shutdown()

    def test_sound_bank_duck_unduck_headless(self):
        with mock.patch.dict(sys.modules, {"pygame": None}):
            bank = SoundBank(volume=0.8)
        self.assertFalse(bank.available)
        self.assertFalse(bank.ducked)
        factor = bank.duck()
        self.assertTrue(bank.ducked)
        self.assertGreater(factor, 0.0)
        self.assertLess(factor, 1.0)
        bank.duck()  # idempotente
        self.assertTrue(bank.ducked)
        self.assertEqual(bank.unduck(), 1.0)
        self.assertFalse(bank.ducked)
        bank.unduck()  # idempotente também ao restaurar
        self.assertFalse(bank.ducked)


class PositionalEngineSaturationTest(unittest.TestCase):
    """Motores posicionais: teto de canais e roubo só do mais distante."""

    def setUp(self):
        with mock.patch.dict(sys.modules, {"pygame": None}):
            self.bank = SoundBank(volume=0.8)
        self.assertFalse(self.bank.available)

    def tearDown(self):
        self.bank.stop_all()

    def test_positional_engines_are_capped(self):
        cap = SoundBank.MAX_POSITIONAL_ENGINES
        for i, distance in enumerate((5.0, 10.0, 20.0, 40.0)):
            self.assertTrue(self.bank.update_positional_engine(
                f"op{i}", 0.8, distance, 0.3))
        self.assertEqual(len(self.bank.positional_engine_keys), cap)

        # Um quinto oponente mais longe que todos não rouba canal de
        # quem está perto (e soando mais alto).
        self.assertFalse(self.bank.update_positional_engine(
            "longe", 0.8, 60.0, -0.3))
        self.assertNotIn("longe", self.bank.positional_engine_keys)
        self.assertEqual(len(self.bank.positional_engine_keys), cap)

        # Um oponente bem perto rouba o canal do mais distante (op3,
        # a 40 m), nunca o de um próximo.
        self.assertTrue(self.bank.update_positional_engine(
            "perto", 0.9, 3.0, -0.5))
        keys = set(self.bank.positional_engine_keys)
        self.assertIn("perto", keys)
        self.assertNotIn("op3", keys)
        self.assertIn("op0", keys)
        self.assertEqual(len(keys), cap)

    def test_far_opponent_releases_channel(self):
        self.assertTrue(self.bank.update_positional_engine(
            "op", 0.8, 10.0, 0.0))
        self.assertIn("op", self.bank.positional_engine_keys)
        # Longe demais (inaudível): desliga e libera o canal.
        self.assertFalse(self.bank.update_positional_engine(
            "op", 0.8, 500.0, 0.0))
        self.assertNotIn("op", self.bank.positional_engine_keys)
        self.assertFalse(self.bank.stop_positional_engine("op"))

    def test_stop_all_releases_every_positional_engine(self):
        for i in range(3):
            self.bank.update_positional_engine(f"op{i}", 0.5, 8.0, 0.1)
        self.assertEqual(len(self.bank.positional_engine_keys), 3)
        self.bank.stop_all()
        self.assertEqual(self.bank.positional_engine_keys, ())


if __name__ == "__main__":
    unittest.main()
