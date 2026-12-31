"""Controles da corrida ligados: segurar acelera, inclinar dirige.

Regressao do relato do Juan (29/12): "ao segurar na tela nao acelera
e virar o celular nao faz nada". Causas cobertas aqui:

- o SDL Android entrega FINGERDOWN + MOUSEBUTTONDOWN do mesmo toque;
  o segundo virava "segundo dedo" = freio, e o freio tem precedencia
  sobre o acelerador na fisica;
- roll do acelerometro sem converter os eixos naturais pela
  rotacao da tela invertia uma das paisagens;
- prazo da direcao por deslize contava de zero, ja vencido no meio
  da corrida;
- sensor que para de entregar leitura congelava a direcao.
"""

import math
import os
import sys
import tempfile
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from eternal_android.app_loop import AndroidApp, _event_touch
from eternal_android.gestures import (
    Gesture,
    GestureRecognizer,
    TouchEvent,
)
from eternal_android.race_control import RaceControlConfig, RaceController
from eternal_android.sensor import PlyerAccelerometer, roll_from_acceleration
from eternal_android.settings_android import AndroidSettings


def feed(rec, control, event, now=0.0):
    gesture = rec.feed(event)
    if gesture is not None:
        control.handle_gesture(gesture, now=now)
    return gesture


class SegurarAceleraTest(unittest.TestCase):
    def test_dedo_e_mouse_do_mesmo_toque_nao_freiam(self):
        for first, second in (
            (TouchEvent("down", 500, 300, 0.0, 7, source="finger"),
             TouchEvent("down", 502, 301, 0.01, 0, source="mouse")),
            (TouchEvent("down", 500, 300, 0.0, 0, source="mouse"),
             TouchEvent("down", 501, 300, 0.01, 7, source="finger")),
        ):
            rec, control = GestureRecognizer(), RaceController()
            feed(rec, control, first)
            feed(rec, control, second)
            self.assertTrue(control.accelerating)
            self.assertFalse(control.braking)
            # Soltar (nas duas fontes) desacelera.
            feed(rec, control, TouchEvent(
                "up", first.x, first.y, 2.0, first.finger_id,
                source=first.source))
            feed(rec, control, TouchEvent(
                "up", second.x, second.y, 2.01, second.finger_id,
                source=second.source))
            self.assertFalse(control.accelerating)
            self.assertFalse(control.braking)
            self.assertFalse(rec.touching)

    def test_segundo_dedo_de_verdade_freia_e_solta(self):
        rec, control = GestureRecognizer(), RaceController()
        feed(rec, control, TouchEvent("down", 500, 300, 0.0, 0,
                                      source="finger"))
        # Perto e rapido, mas mesma fonte: e segundo dedo, nao mouse.
        gesture = feed(rec, control, TouchEvent(
            "down", 540, 300, 0.05, 1, source="finger"))
        self.assertIs(gesture, Gesture.SECOND_TOUCH_DOWN)
        self.assertTrue(control.accelerating)
        self.assertTrue(control.braking)
        # Mouse emulado do segundo dedo nao solta o principal.
        self.assertIsNone(feed(rec, control, TouchEvent(
            "down", 541, 300, 0.06, 0, source="mouse")))
        self.assertIsNone(feed(rec, control, TouchEvent(
            "up", 541, 300, 0.5, 0, source="mouse")))
        self.assertTrue(control.accelerating)
        self.assertTrue(control.braking)
        feed(rec, control, TouchEvent("up", 540, 300, 0.6, 1,
                                      source="finger"))
        self.assertFalse(control.braking)
        self.assertTrue(control.accelerating)

    def test_up_perdido_da_duplicata_nao_come_proximo_toque(self):
        rec = GestureRecognizer()
        rec.feed(TouchEvent("down", 100, 100, 0.0, 7, source="finger"))
        rec.feed(TouchEvent("down", 100, 100, 0.01, 0, source="mouse"))
        rec.feed(TouchEvent("up", 100, 100, 0.1, 7, source="finger"))
        # Up do mouse se perdeu; toque duplo seguinte funciona.
        self.assertIs(rec.feed(TouchEvent(
            "down", 100, 100, 0.2, 0, source="mouse")), Gesture.TOUCH_DOWN)
        self.assertIs(rec.feed(TouchEvent(
            "up", 100, 100, 0.3, 0, source="mouse")), Gesture.DOUBLE_TAP)


class GestosCorridaTest(unittest.TestCase):
    def test_item_pausa_status(self):
        control = RaceController()
        control.handle_gesture(Gesture.TOUCH_DOWN)
        control.handle_gesture(Gesture.SWIPE_UP)
        self.assertTrue(control.consume_item_request())
        self.assertFalse(control.accelerating)
        control.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertTrue(control.consume_status_request())
        control.handle_gesture(Gesture.SWIPE_DOWN)
        self.assertTrue(control.paused)

    def test_deslize_dirige_com_prazo_do_agora(self):
        control = RaceController()
        control.handle_gesture(Gesture.SWIPE_RIGHT, now=100.0)
        self.assertEqual(control.steering, 1.0)
        control.update_fallback(now=100.5, dt=0.05)
        self.assertEqual(control.steering, 1.0)  # dentro do prazo
        for step in range(40):
            control.update_fallback(now=102.0 + step * 0.05, dt=0.05)
        self.assertEqual(control.steering, 0.0)  # decaiu ate o centro
        control.handle_gesture(Gesture.SWIPE_LEFT, now=200.0)
        self.assertEqual(control.steering, -1.0)

    def test_arrasto_segurado_nao_decai_e_soltar_limpa(self):
        control = RaceController()
        control.set_fallback_steer(0.8, now=10.0, hold_seconds=None)
        control.update_fallback(now=999.0, dt=0.05)
        self.assertEqual(control.steering, 0.8)
        control.handle_gesture(Gesture.TOUCH_UP, now=1000.0)
        self.assertEqual(control.steering, 0.0)


def accel_for_tilt(degrees, rotation):
    """Vetor (eixos naturais) inclinando `degrees` p/ direita da tela."""
    theta = math.radians(degrees)
    right, up = -9.8 * math.sin(theta), 9.8 * math.cos(theta)
    if rotation == 0:
        return right, up, 0.0
    if rotation == 2:
        return -right, -up, 0.0
    if rotation == 3:
        return -up, right, 0.0
    return up, -right, 0.0  # paisagem comum


class SensorEixosTest(unittest.TestCase):
    def test_sinal_certo_nas_duas_paisagens(self):
        for rotation in (1, 3):
            for degrees in (-25.0, 0.0, 25.0):
                roll = roll_from_acceleration(
                    *accel_for_tilt(degrees, rotation),
                    rotation=rotation)
                self.assertAlmostEqual(roll, degrees, places=5,
                                       msg=f"rotacao {rotation}")

    def test_inclinar_dirige_com_configuracoes(self):
        for rotation in (1, 3):
            control = RaceController(RaceControlConfig(
                tilt_deadzone_degrees=4.0, tilt_max_degrees=28.0,
                tilt_smoothing_tau=0.001))
            neutral = roll_from_acceleration(
                *accel_for_tilt(0.0, rotation), rotation=rotation)
            self.assertTrue(control.calibrate(neutral))
            right = roll_from_acceleration(
                *accel_for_tilt(20.0, rotation), rotation=rotation)
            self.assertGreater(control.update_tilt(right, dt=1.0), 0.5)
            left = roll_from_acceleration(
                *accel_for_tilt(-20.0, rotation), rotation=rotation)
            self.assertLess(control.update_tilt(left, dt=1.0), -0.5)
            dead = roll_from_acceleration(
                *accel_for_tilt(2.0, rotation), rotation=rotation)
            self.assertEqual(control.update_tilt(dead, dt=1.0), 0.0)


class FakeBridge:
    def __init__(self, values, rotation=3):
        self.values = values
        self._rotation = rotation
        self.started = False

    def start(self, activity):
        self.started = True
        return True

    def stop(self):
        self.started = False

    def hasValue(self):
        return True

    def getX(self):
        return self.values[0]

    def getY(self):
        return self.values[1]

    def getZ(self):
        return self.values[2]

    def lastError(self):
        return ""

    def rotation(self, activity):
        return self._rotation


class SensorPonteTest(unittest.TestCase):
    def test_ponte_paisagem_reversa_sinal_e_rotacao(self):
        bridge = FakeBridge(accel_for_tilt(20.0, 3), rotation=3)
        sensor = PlyerAccelerometer(bridge=bridge, activity=object())
        self.assertTrue(sensor.enable())
        self.assertEqual(sensor.backend_name, "SensorBridge Java")
        self.assertEqual(sensor.rotation, 3)
        self.assertAlmostEqual(sensor.read_roll(), 20.0, places=5)
        sensor.disable()

    def test_leitura_congelada_vira_sem_leitura(self):
        now = [100.0]
        bridge = FakeBridge(accel_for_tilt(10.0, 1), rotation=1)
        sensor = PlyerAccelerometer(bridge=bridge, activity=object(),
                                    clock=lambda: now[0])
        self.assertTrue(sensor.enable())
        self.assertAlmostEqual(sensor.read_roll(), 10.0, places=5)
        now[0] += 3.0  # mesmo trio exato: listener parado
        self.assertIsNone(sensor.read_roll())
        self.assertIn("congelada", sensor.last_error)
        bridge.values = accel_for_tilt(12.0, 1)  # voltou a entregar
        self.assertAlmostEqual(sensor.read_roll(), 12.0, places=5)

    def test_ponte_recusa_e_plyer_falha_explicito(self):
        class DeadBridge(FakeBridge):
            def start(self, activity):
                return False

            def lastError(self):
                return "aparelho sem acelerometro"

        class DeadAccel:
            def enable(self):
                raise RuntimeError("sem sensor")

        sensor = PlyerAccelerometer(
            bridge=DeadBridge((0, 0, 0)), activity=object())
        sensor._accelerometer = DeadAccel()
        # Com acelerometro injetado a ponte e pulada; falha explicita.
        self.assertFalse(sensor.enable())
        self.assertIn("sem sensor", sensor.last_error)


class FakeSpeech:
    def __init__(self):
        self.spoken = []

    def speak(self, text, interrupt=False):
        self.spoken.append(text)
        return True

    def set_volume(self, value):
        pass

    def set_rate(self, value):
        pass


class FakeSensorApp:
    def __init__(self, rolls=(), ok=True):
        self.rolls = list(rolls)
        self.ok = ok
        self.enabled = False
        self.backend_name = "fake"
        self.rotation = 1
        self.last_error = None if ok else "sem acelerometro"

    def enable(self):
        self.enabled = self.ok
        return self.ok

    def disable(self):
        self.enabled = False

    def read_roll(self):
        return self.rolls.pop(0) if self.rolls else None


def race_app(tmp, sensor):
    speech = FakeSpeech()
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    stages = []
    app = AndroidApp(speech, GestureRecognizer(), settings=settings,
                     sensor=sensor, on_stage=stages.append)
    app.start()
    for _ in range(12):
        if app.menu.current.action == "play_offline":
            break
        app.handle_gesture(Gesture.SWIPE_RIGHT)
    app.handle_gesture(Gesture.DOUBLE_TAP)  # pista
    app.handle_gesture(Gesture.DOUBLE_TAP)  # veiculo (Etapa 5D)
    app.handle_gesture(Gesture.DOUBLE_TAP)  # dificuldade
    app.handle_gesture(Gesture.DOUBLE_TAP)  # corrida
    assert app.screen == "race"
    return app, speech, stages


class AppControlesTest(unittest.TestCase):
    def test_segurar_acelera_e_soltar_desacelera_no_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, _stages = race_app(
                tmp, FakeSensorApp([0.0] * 1000))
            for _ in range(200):
                app.update(0.05)
                if app.race.state == "racing":
                    break
            app.handle_touch(TouchEvent("down", 500, 300, 0.0, 7,
                                        source="finger"))
            app.handle_touch(TouchEvent("down", 501, 300, 0.01, 0,
                                        source="mouse"))
            self.assertTrue(app.race_controller.accelerating)
            self.assertFalse(app.race_controller.braking)
            for _ in range(60):
                app.update(0.05)
            self.assertGreater(app.race.player.speed, 1.0)
            app.handle_touch(TouchEvent("up", 500, 300, 3.0, 7,
                                        source="finger"))
            app.handle_touch(TouchEvent("up", 501, 300, 3.01, 0,
                                        source="mouse"))
            self.assertFalse(app.race_controller.accelerating)

    def test_sensor_falha_fala_fallback_e_deslize_dirige(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, stages = race_app(tmp, FakeSensorApp(ok=False))
            app.update(0.05)  # liga (falha) o sensor fora do gesto
            self.assertTrue(any("sensor de inclinacao" in t
                                for t in speech.spoken), speech.spoken)
            self.assertTrue(any("NAO ligou" in s for s in stages))
            # Arrasto segurado dirige e acelera ao mesmo tempo.
            app.handle_touch(TouchEvent("down", 500, 300, 0.0, 7,
                                        source="finger"))
            app.handle_touch(TouchEvent("move", 620, 300, 0.1, 7,
                                        source="finger"))
            self.assertTrue(app.race_controller.accelerating)
            self.assertGreater(app.race_controller.steering, 0.5)
            app.handle_touch(TouchEvent("up", 620, 300, 1.0, 7,
                                        source="finger"))
            self.assertFalse(app.race_controller.accelerating)
            self.assertEqual(app.race_controller.steering, 0.0)

    def test_sensor_vivo_arrasto_nao_soma_direcao(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, stages = race_app(
                tmp, FakeSensorApp([0.0] * 10 + [25.0] * 100))
            for _ in range(30):
                app.update(0.05)
            self.assertTrue(app._sensor_ok)
            self.assertGreater(app.race_controller.steering, 0.3)
            self.assertTrue(any("sensor de inclinacao ligado" in s
                                for s in stages))
            self.assertTrue(any("direcao aplicada" in s for s in stages))
            before = app.race_controller.fallback_steering
            app.handle_touch(TouchEvent("down", 500, 300, 0.0, 7,
                                        source="finger"))
            app.handle_touch(TouchEvent("move", 300, 300, 0.1, 7,
                                        source="finger"))
            self.assertEqual(app.race_controller.fallback_steering, before)

    def test_event_touch_fontes_e_botao(self):
        class Ev:
            pass

        class Pg:
            FINGERDOWN, FINGERUP, FINGERMOTION = 1, 2, 3
            MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION = 4, 5, 6

        ev = Ev()
        ev.type, ev.x, ev.y, ev.finger_id = 1, 0.5, 0.5, 9
        touch = _event_touch(ev, Pg, (1000, 500), 1.0)
        self.assertEqual((touch.source, touch.finger_id, touch.x),
                         ("finger", 9, 500.0))
        ev = Ev()
        ev.type, ev.pos, ev.button = 4, (10, 20), 3  # botao direito
        self.assertIsNone(_event_touch(ev, Pg, (1000, 500), 1.0))
        ev.button = 1
        touch = _event_touch(ev, Pg, (1000, 500), 1.0)
        self.assertEqual(touch.source, "mouse")


if __name__ == "__main__":
    unittest.main()
