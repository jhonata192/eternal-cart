"""Correção Juan 4: latência de fala nos menus + caminho do Prism.

Setas rápidas ouvem só o rótulo de cada item, na hora, sem fila
de descrições velhas; a descrição fala se o foco descansar.
Casco falando continua protegido. Criação do Prism tem backoff.
"""
import time
import unittest
from types import SimpleNamespace

from kart_acessivel import game as game_module
from kart_acessivel.audio import Speech


class FakeSpeech:
    available = True

    def __init__(self):
        self.spoken = []

    def speak(self, text, interrupt=False, force=False,
              priority=None, key=None, ttl=None):
        self.spoken.append((text, interrupt, priority, key))
        return True


def make_game():
    game = object.__new__(game_module.Game)
    game.accessibility_enabled = True
    game.settings = SimpleNamespace(speech_rate=180)
    game.speech = FakeSpeech()
    game.state = game_module.ST_MAIN
    game._speech_pending = None
    game._speech_pending_queue = []
    game._speech_busy_until = 0.0
    game._speech_floor_until = 0.0
    game._speech_current_rank = 0
    game._speech_current_key = None
    game._speech_current_text = ""
    game._speech_started_at = 0.0
    game._speech_last_by_key = {}
    game._speech_paused_at = None
    game._last_speech_text = ""
    game._menu_description_pending = None
    game.play = lambda *a, **k: None
    items = [
        SimpleNamespace(label=f"Item {i}", action=f"item{i}",
                        description=f"Descrição longa do item {i} "
                                    "que não pode atrasar a seta.")
        for i in range(6)]
    game.menu = SimpleNamespace(
        items=items, index=0,
        current=items[0],
        move=lambda delta: setattr(
            game.menu, "index",
            (game.menu.index + delta) % len(items)) or setattr(
            game.menu, "current", items[game.menu.index]))
    return game


class MenuLatencyTest(unittest.TestCase):
    def test_rapid_arrows_speak_labels_immediately(self):
        game = make_game()
        started = time.monotonic()
        for _ in range(5):
            game._menu_move(1)
        elapsed = time.monotonic() - started
        labels = [text for text, *_ in game.speech.spoken]
        self.assertEqual(labels, [f"Item {i}" for i in range(1, 6)])
        self.assertTrue(all(key == "menu"
                            for *_x, key in game.speech.spoken))
        self.assertLess(elapsed, 0.15)
        # Nenhuma descrição velha na fila; só a do item final,
        # aguardando o foco descansar.
        self.assertEqual(game._speech_queue_items(), [])
        self.assertIn("item 5",
                      game._menu_description_pending["text"])

    def test_description_speaks_after_focus_rests(self):
        game = make_game()
        game._menu_move(1)
        game._update_menu_description(time.monotonic() + 0.1)
        self.assertEqual(len(game.speech.spoken), 1)
        game._speech_busy_until = 0.0
        game._update_menu_description(time.monotonic() + 1.0)
        game._flush_pending_speech()
        self.assertIn("Descrição longa do item 1",
                      game.speech.spoken[-1][0])

    def test_stale_description_does_not_speak(self):
        game = make_game()
        game._menu_move(1)
        pending = game._menu_description_pending
        game._menu_move(1)
        game._menu_description_pending = pending
        game._update_menu_description(time.monotonic() + 1.0)
        self.assertNotIn("item 1",
                         " ".join(t for t, *_ in game.speech.spoken))

    def test_description_does_not_leak_outside_menu(self):
        game = make_game()
        game._menu_move(1)
        game.state = game_module.ST_RACE
        game._speech_busy_until = 0.0
        game._update_menu_description(time.monotonic() + 1.0)
        game._flush_pending_speech()
        self.assertNotIn("Descrição longa",
                         " ".join(t for t, *_ in game.speech.spoken))

    def test_queued_description_does_not_leak_to_race(self):
        game = make_game()
        game._queue_speech_pending({
            "text": "Descrição longa do item 1",
            "priority": "normal", "key": "menu_description",
            "at": time.monotonic(), "force": False,
            "max_age": 30.0, "rank": 50})
        game.state = game_module.ST_RACE
        game._speech_busy_until = 0.0
        game._flush_pending_speech()
        self.assertEqual(game.speech.spoken, [])
        self.assertEqual(game._speech_queue_items(), [])

    def test_description_waits_instead_of_queueing(self):
        game = make_game()
        game._menu_move(1)
        game._speech_busy_until = time.monotonic() + 5.0
        game._update_menu_description(time.monotonic() + 1.0)
        self.assertIsNotNone(game._menu_description_pending)
        self.assertEqual(game._speech_queue_items(), [])

    def test_menu_does_not_cut_casco_speaking(self):
        game = make_game()
        now = time.monotonic()
        game._speech_current_key = "casco_incoming"
        game._speech_current_rank = 78
        game._speech_started_at = now
        game._speech_busy_until = now + 2.0
        game._speech_floor_until = now + 1.0
        game._menu_move(1)
        self.assertEqual(game.speech.spoken, [])
        queued = game._speech_queue_items()
        self.assertEqual([item["key"] for item in queued], ["menu"])
        self.assertEqual(queued[0]["text"], "Item 1")


class PrismBackoffTest(unittest.TestCase):
    def _speech(self):
        speech = object.__new__(Speech)
        speech._prism_backend = None
        speech._prism_creation_failed = False
        speech._prism_creation_failed_at = 0.0
        speech._prism_creation_failures = 0
        speech._last_voice_error = ""
        return speech

    def test_creation_failure_backs_off(self):
        speech = self._speech()
        speech._prism_creation_failed_at = time.monotonic()
        speech._prism_creation_failures = 2
        calls = []
        speech._create_prism_backend = lambda: calls.append(1)
        self.assertFalse(speech._say_prism("Item 1"))
        self.assertEqual(calls, [])
        self.assertTrue(speech._prism_creation_failed)

    def test_creation_retries_after_backoff(self):
        speech = self._speech()
        speech._prism_creation_failed_at = time.monotonic() - 6.0
        speech._prism_creation_failures = 2
        backend = SimpleNamespace(
            output=lambda text, interrupt=False: True)
        speech._create_prism_backend = lambda: backend
        speech._apply_prism_settings = lambda b: None
        speech._prism_engine_volume_zero = lambda b: False
        speech._prism_silent_detected = lambda *a: False
        speech._prism_stop_seq = 0
        self.assertTrue(speech._say_prism("Item 1"))
        self.assertEqual(speech._prism_creation_failed_at, 0.0)


if __name__ == "__main__":
    unittest.main()
