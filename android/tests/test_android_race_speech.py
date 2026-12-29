import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from eternal_android.gestures import Gesture
from eternal_android.race_control import RaceControlConfig, RaceController
from eternal_android.speech import AndroidSpeech


class RaceControlTest(unittest.TestCase):
    def test_hold_to_accelerate(self):
        race = RaceController()
        race.handle_gesture(Gesture.TOUCH_DOWN)
        self.assertTrue(race.accelerating)
        race.handle_gesture(Gesture.TAP)  # soltou o dedo
        self.assertFalse(race.accelerating)

    def test_toggle_mode_is_configurable(self):
        race = RaceController(RaceControlConfig(accelerate_mode="toggle"))
        race.handle_gesture(Gesture.TAP)
        self.assertTrue(race.accelerating)
        race.handle_gesture(Gesture.TAP)
        self.assertFalse(race.accelerating)

    def test_invalid_mode_rejected(self):
        with self.assertRaises(ValueError):
            RaceController(RaceControlConfig(accelerate_mode="turbo"))

    def test_tilt_deadzone_and_direction(self):
        race = RaceController(
            RaceControlConfig(tilt_deadzone_degrees=4.0, tilt_smoothing=1.0)
        )
        race.calibrate(10.0)
        self.assertEqual(race.update_tilt(12.0), 0.0)  # dentro da zona morta
        self.assertGreater(race.update_tilt(30.0), 0.5)  # direita
        self.assertLess(race.update_tilt(-10.0), -0.5)  # esquerda
        self.assertLessEqual(abs(race.update_tilt(90.0)), 1.0)  # teto


class SpeechTest(unittest.TestCase):
    def test_fallback_without_prism(self):
        spoken = []
        speech = AndroidSpeech(fallback=spoken.append, init_timeout=1.0)
        # Sem prismatoid instalado neste ambiente, cai para o fallback
        # sem lançar exceção. Se um dia estiver instalado, o backend
        # pode inicializar; o contrato é nunca quebrar.
        speech.initialize()
        result = speech.speak("Menu principal")
        if speech.backend is None:
            self.assertFalse(result)
            self.assertEqual(spoken, ["Menu principal"])
        self.assertFalse(speech.speak(""))


if __name__ == "__main__":
    unittest.main()
