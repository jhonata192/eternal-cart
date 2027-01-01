import math
import os
import sys
import threading
import time
import unittest
from types import SimpleNamespace

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from eternal_android.gestures import Gesture
from eternal_android.race_control import (
    RaceControlConfig,
    RaceController,
    wrap_degrees,
)
from eternal_android.sensor import PlyerAccelerometer, roll_from_acceleration
from eternal_android.speech import AndroidSpeech


class RaceControlTest(unittest.TestCase):
    def test_hold_to_accelerate_and_cancel_stops(self):
        race = RaceController()
        race.handle_gesture(Gesture.TOUCH_DOWN)
        race.handle_gesture(Gesture.SECOND_TOUCH_DOWN)
        self.assertTrue(race.accelerating)
        self.assertTrue(race.braking)
        race.handle_gesture(Gesture.CANCELLED)
        self.assertFalse(race.accelerating)
        self.assertFalse(race.braking)

    def test_toggle_mode_is_configurable(self):
        race = RaceController(RaceControlConfig(accelerate_mode="toggle"))
        race.handle_gesture(Gesture.TAP)
        self.assertTrue(race.accelerating)
        race.handle_gesture(Gesture.TAP)
        self.assertFalse(race.accelerating)

    def test_proposed_controls(self):
        race = RaceController()
        race.handle_gesture(Gesture.SWIPE_UP)
        self.assertTrue(race.consume_item_request())
        self.assertFalse(race.consume_item_request())
        race.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertTrue(race.consume_status_request())
        race.handle_gesture(Gesture.SWIPE_DOWN)
        self.assertTrue(race.paused)
        race.handle_gesture(Gesture.SWIPE_DOWN)
        self.assertFalse(race.paused)

    def test_invalid_config_rejected(self):
        for kwargs in (
            {"accelerate_mode": "turbo"},
            {"orientation": "portrait"},
            {"tilt_deadzone_degrees": 30.0, "tilt_max_degrees": 28.0},
            {"tilt_smoothing_tau": 0},
            {"tilt_max_degrees": math.nan},
            {"drift_threshold": 2.0},
        ):
            with self.assertRaises(ValueError, msg=str(kwargs)):
                RaceControlConfig(**kwargs)

    def test_tilt_deadzone_direction_and_ceiling(self):
        race = RaceController(
            RaceControlConfig(tilt_deadzone_degrees=4.0, tilt_smoothing_tau=0.001)
        )
        race.calibrate(10.0)
        self.assertEqual(race.update_tilt(12.0, dt=1.0), 0.0)
        self.assertGreater(race.update_tilt(30.0, dt=1.0), 0.5)
        self.assertLess(race.update_tilt(-10.0, dt=1.0), -0.5)
        self.assertLessEqual(abs(race.update_tilt(90.0, dt=1.0)), 1.0)

    def test_tilt_wrap_180(self):
        self.assertEqual(wrap_degrees(358.0), -2.0)
        race = RaceController(RaceControlConfig(tilt_smoothing_tau=0.001))
        race.calibrate(179.0)
        # -177 está a +4 graus de 179 (volta), não a -356.
        self.assertEqual(race.update_tilt(-177.0, dt=1.0), 0.0)
        self.assertGreater(race.update_tilt(-160.0, dt=1.0), 0.3)

    def test_reverse_landscape_flips_sign(self):
        normal = RaceController(RaceControlConfig(tilt_smoothing_tau=0.001))
        reverse = RaceController(
            RaceControlConfig(
                tilt_smoothing_tau=0.001, orientation="reverse_landscape"
            )
        )
        self.assertGreater(normal.update_tilt(20.0, dt=1.0), 0)
        self.assertLess(reverse.update_tilt(20.0, dt=1.0), 0)

    def test_smoothing_depends_on_time_not_frame_count(self):
        def run(steps, dt):
            race = RaceController(RaceControlConfig(tilt_smoothing_tau=0.12))
            for _ in range(steps):
                race.update_tilt(28.0, dt=dt)
            return race.steering

        # Mesmo tempo total (0,5 s) em taxas diferentes, mesmo resultado.
        self.assertAlmostEqual(run(15, 0.5 / 15), run(60, 0.5 / 60), places=6)

    def test_nan_tilt_ignored_and_counted(self):
        race = RaceController()
        before = race.update_tilt(20.0, dt=0.1)
        self.assertEqual(race.update_tilt(math.nan, dt=0.1), before)
        self.assertEqual(race.invalid_tilt_samples, 1)
        self.assertFalse(race.calibrate(math.inf))


class SensorTest(unittest.TestCase):
    def test_roll_from_acceleration(self):
        self.assertAlmostEqual(roll_from_acceleration(0.0, 9.8, 0.0), 90.0)
        self.assertAlmostEqual(roll_from_acceleration(9.8, 0.0, 0.0), 0.0)
        self.assertIsNone(roll_from_acceleration(0.0, 0.0, 9.8))
        self.assertIsNone(roll_from_acceleration(math.nan, 1.0, 0.0))

    def test_plyer_wrapper_with_fake(self):
        class FakeAccel:
            acceleration = (0.0, 9.8, 0.0)

            def enable(self):
                pass

            def disable(self):
                pass

        sensor = PlyerAccelerometer(accelerometer=FakeAccel())
        self.assertIsNone(sensor.read_roll())  # desligado
        self.assertTrue(sensor.enable())
        self.assertAlmostEqual(sensor.read_roll(), 90.0)
        sensor.disable()
        self.assertFalse(sensor.enabled)


class FakeBackend:
    name = "fake-talkback"

    def __init__(self):
        self.calls = []
        self.thread_ids = set()

    def output(self, text, interrupt=False):
        self.calls.append((text, interrupt))
        self.thread_ids.add(threading.get_ident())
        return None


class FakePrism:
    def __init__(self, backend=None, fail=False):
        self.backend = backend or FakeBackend()
        self.fail = fail
        self.contexts = 0

    def Context(self):
        self.contexts += 1
        outer = self

        class Ctx:
            def create_best(self):
                if outer.fail:
                    raise ValueError("sem backend")
                return outer.backend

        return Ctx()


def wait_for(predicate, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class SpeechTest(unittest.TestCase):
    def test_prism_motor_recebe_volume_e_ritmo_do_jogo(self):
        backend = FakeBackend()
        backend.features = SimpleNamespace(
            is_screen_reader=False, is_speech_engine=True,
            supports_set_volume=True, supports_set_rate=True,
            is_supported_at_runtime=True)
        fallback = []
        speech = AndroidSpeech(fallback=fallback.append,
                               prism_module=FakePrism(backend=backend))
        speech.set_volume(0.7)
        speech.set_rate(180)
        speech.initialize()
        speech.speak("anúncio")
        self.assertTrue(wait_for(lambda: len(backend.calls) == 1))
        self.assertAlmostEqual(backend.volume, 0.7)
        self.assertAlmostEqual(backend.rate, 0.5)
        speech.shutdown()

    def test_prism_backend_sem_fala_cai_para_tts(self):
        class SilentBackend(FakeBackend):
            name = "no-speech"
        class SilentPrism(FakePrism):
            def Context(self):
                outer = self
                class Ctx:
                    def create_best(self):
                        outer.contexts += 1
                        return SilentBackend()
                return Ctx()
        fallback = []
        speech = AndroidSpeech(fallback=fallback.append,
                               prism_module=SilentPrism())
        speech.initialize()
        speech.speak("anúncio")
        self.assertTrue(wait_for(lambda: fallback == ["anúncio"]))
        self.assertEqual(speech.backend_name, "tts-android")
        speech.shutdown()

    def test_speaking_callback_cobre_duracao_estimativa(self):
        states = []
        speech = AndroidSpeech(
            fallback=lambda _text, **_kw: None,
            prism_module=FakePrism(fail=True),
            on_speaking=states.append,
        )
        speech.initialize()
        speech.speak("fala curta")
        self.assertTrue(wait_for(lambda: states == [True]))
        self.assertTrue(wait_for(lambda: states == [True, False], timeout=2.0))
        speech.shutdown()

    def test_prism_real_api_context_retained_single_thread(self):
        prism = FakePrism()
        fallback = []
        speech = AndroidSpeech(fallback=fallback.append, prism_module=prism)
        speech.initialize()
        speech.initialize()  # repetido: sem backend/thread duplicado
        speech.speak("Menu principal", interrupt=True)
        speech.speak("Jogar")
        self.assertTrue(wait_for(lambda: len(prism.backend.calls) == 2))
        self.assertEqual(
            prism.backend.calls,
            [("Menu principal", True), ("Jogar", False)],
        )
        self.assertEqual(prism.contexts, 1)  # contexto criado uma vez
        self.assertEqual(len(prism.backend.thread_ids), 1)  # thread única
        self.assertNotIn(threading.get_ident(), prism.backend.thread_ids)
        self.assertEqual(fallback, [])  # nunca fala dupla
        self.assertEqual(speech.backend_name, "prism:fake-talkback")
        speech.shutdown()

    def test_interrupt_and_stop(self):
        prism = FakePrism()
        speech = AndroidSpeech(prism_module=prism)
        speech.initialize()
        speech.speak("primeiro")
        self.assertTrue(wait_for(lambda: len(prism.backend.calls) == 1))
        speech.stop()
        self.assertTrue(wait_for(lambda: len(prism.backend.calls) == 2))
        self.assertEqual(prism.backend.calls[1], ("", True))
        speech.shutdown()

    def test_fallback_bounded_and_logged_after_create_limit(self):
        prism = FakePrism(fail=True)
        fallback = []
        speech = AndroidSpeech(
            fallback=fallback.append,
            prism_module=prism,
            max_create_attempts=2,
            fallback_history_max=3,
        )
        speech.initialize()
        with self.assertLogs("eternal_android.speech", level="WARNING"):
            for i in range(5):
                speech.speak(f"anúncio {i}")
            self.assertTrue(wait_for(lambda: len(fallback) == 5))
        self.assertEqual(prism.contexts, 1)  # falha mata o Prism na sessao, sem retry/spam
        self.assertLessEqual(len(speech.spoken_fallback), 3)  # histórico teto
        self.assertFalse(speech.speak(""))
        speech.shutdown()

    def test_queue_bounded(self):
        speech = AndroidSpeech(queue_max=2, prism_module=FakePrism(fail=True))
        # Sem initialize: speak sobe a thread; encher além do teto
        # descarta com log em vez de crescer sem limite.
        results = [speech.speak(f"x{i}") for i in range(10)]
        self.assertIn(False, results + [speech.dropped_count > 0])
        speech.shutdown()


if __name__ == "__main__":
    unittest.main()
