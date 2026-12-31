"""Logica original ligada: toque acelera, inclinacao vira, corrida real.

Regressao do teste do Juan (29/12): "ao segurar na tela nao acelera
e virar o celular nao faz nada". Causas tratadas: duplicata
dedo+mouse do SDL ligando freio junto, dt capado deixando a
corrida em camera lenta, sensor plyer falhando em silencio.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from eternal_android.app_loop import AndroidApp
from eternal_android.gestures import Gesture, GestureRecognizer, TouchEvent
from eternal_android.settings_android import AndroidSettings


class FakeSpeech:
    def __init__(self):
        self.spoken = []

    def speak(self, text, interrupt=False):
        self.spoken.append(text)
        return True

    def set_volume(self, v):
        pass

    def set_rate(self, v):
        pass


class FakeAudio:
    def __init__(self):
        self.played = []
        self.music = []
        self.engine = []

    def play(self, name, category="fx", pan=0.0, volume=1.0,
             allow_load=True):
        self.played.append(name)
        return True

    def play_music(self, name):
        self.music.append(name)
        return True

    def update_engine(self, ratio, lateral, opponent_gap=None,
                      opponent_lateral=0.0, opponents=None,
                      vehicle="carro"):
        self.engine.append((ratio, opponent_gap))

    def curve_beep(self, pan, urgency=0.5):
        self.played.append("curve_beep")
        return True

    def stop_engine(self):
        pass

    def stop_beep(self):
        pass

    def stop_music(self):
        pass

    def shutdown(self):
        pass

    def apply_volumes(self):
        pass


class FakeSensor:
    def __init__(self, rolls=None, ok=True):
        self.rolls = list(rolls or [])
        self.ok = ok
        self.enabled = False
        self.last_error = None if ok else "sem sensor"
        self.backend_name = "fake"
        self.rotation = 1

    def enable(self):
        self.enabled = self.ok
        return self.ok

    def disable(self):
        self.enabled = False

    def read_roll(self):
        if not self.enabled or not self.rolls:
            return None
        return self.rolls.pop(0) if len(self.rolls) > 1 else self.rolls[0]


def make_app(sensor=None, difficulty="normal", track=1):
    tmp = tempfile.mkdtemp()
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    settings.difficulty = difficulty
    settings.track_index = track
    settings.laps = 2
    stages = []
    app = AndroidApp(FakeSpeech(), GestureRecognizer(),
                     settings=settings, sensor=sensor,
                     audio=FakeAudio(), on_stage=stages.append)
    app.stages = stages
    return app


def start_race(app):
    app.selected_track = app.settings.track_index
    app.selected_difficulty = app.settings.difficulty
    app._start_race()
    return app.race


class TouchDuplicateTest(unittest.TestCase):
    def test_finger_plus_mouse_duplicate_is_not_second_finger(self):
        rec = GestureRecognizer()
        self.assertIs(rec.feed(TouchEvent(
            "down", 500, 400, 1.0, 12345, source="finger")),
            Gesture.TOUCH_DOWN)
        # Emulacao de mouse do SDL: mesmo toque, nao e freio.
        self.assertIsNone(rec.feed(TouchEvent(
            "down", 502, 401, 1.01, 0, source="mouse")))
        self.assertIsNone(rec.feed(TouchEvent(
            "up", 502, 401, 3.0, 0, source="mouse")))
        self.assertTrue(rec.touching)
        self.assertIs(rec.feed(TouchEvent(
            "up", 500, 400, 3.0, 12345, source="finger")),
            Gesture.TOUCH_UP)

    def test_real_second_finger_still_brakes(self):
        rec = GestureRecognizer()
        rec.feed(TouchEvent("down", 500, 400, 1.0, 11, source="finger"))
        self.assertIs(rec.feed(TouchEvent(
            "down", 900, 400, 1.5, 22, source="finger")),
            Gesture.SECOND_TOUCH_DOWN)


class RaceLogicTest(unittest.TestCase):
    def test_hold_accelerates_release_decelerates(self):
        app = make_app(sensor=FakeSensor([0.0] * 10))
        race = start_race(app)
        # Contagem real do nucleo: 3,2,1,vai sem prender.
        for _ in range(80):
            app.update(0.05)
        self.assertEqual(race.state, "racing")
        spoken = " ".join(app.speech.spoken)
        self.assertIn("3", spoken)
        self.assertIn("Vai!", spoken)
        app.handle_touch(TouchEvent("down", 500, 400, 10.0, 7,
                                    source="finger"))
        # Duplicata mouse nao pode ligar o freio.
        app.handle_touch(TouchEvent("down", 501, 400, 10.01, 0,
                                    source="mouse"))
        self.assertTrue(app.race_controller.accelerating)
        self.assertFalse(app.race_controller.braking)
        for _ in range(100):
            app.update(0.05)
        self.assertGreater(race.player.speed, 5.0)
        self.assertGreater(race.player.distance, 20.0)
        speed_before = race.player.speed
        app.handle_touch(TouchEvent("up", 500, 400, 20.0, 7,
                                    source="finger"))
        self.assertFalse(app.race_controller.accelerating)
        for _ in range(100):
            app.update(0.05)
        self.assertLess(race.player.speed, speed_before)

    def test_slow_frames_still_run_real_time(self):
        app = make_app(sensor=FakeSensor([0.0] * 10))
        race = start_race(app)
        app.handle_gesture(Gesture.TOUCH_DOWN)
        # 20 frames de 0,25 s = 5 s reais: contagem acaba e anda.
        for _ in range(20):
            app.update(0.25)
        self.assertEqual(race.state, "racing")
        self.assertGreater(race.player.distance, 5.0)

    def test_tilt_steers_both_sides(self):
        sensor = FakeSensor([0.0])
        app = make_app(sensor=sensor)
        race = start_race(app)
        for _ in range(80):
            app.update(0.05)
        sensor.rolls = [25.0]
        for _ in range(20):
            app.update(0.05)
        self.assertGreater(app.race_controller.steering, 0.3)
        lateral_right = race.player.lateral
        sensor.rolls = [-25.0]
        for _ in range(40):
            app.update(0.05)
        self.assertLess(app.race_controller.steering, -0.3)
        self.assertTrue(any("primeira leitura" in s for s in app.stages))
        self.assertTrue(any("calibrada" in s for s in app.stages))

    def test_sensor_failure_speaks_fallback_and_swipe_steers(self):
        app = make_app(sensor=FakeSensor(ok=False))
        start_race(app)
        app.update(0.05)
        self.assertTrue(any("sensor de inclinacao nao respondeu" in s
                            for s in app.speech.spoken))
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertGreater(app.race_controller.steering, 0.5)
        app.handle_gesture(Gesture.SWIPE_LEFT)
        self.assertLess(app.race_controller.steering, -0.5)

    def test_track_difficulty_opponents_applied(self):
        app = make_app(sensor=FakeSensor([0.0] * 10),
                       difficulty="dificil", track=2)
        race = start_race(app)
        self.assertEqual(race.difficulty, "dificil")
        self.assertEqual(len(race.opponents), 7)
        self.assertTrue(any("Circuito do Farol" in s
                            and "dificuldade dificil" in s
                            and "7 oponentes" in s for s in app.stages))
        # Oponentes andam sozinhos depois da largada.
        for _ in range(200):
            app.update(0.05)
        self.assertTrue(any(o.distance > 50 for o in race.opponents))
        self.assertTrue(app.audio.engine)


class FakeNet:
    def __init__(self):
        self.player_id = 1
        self.room_code = "ABCD"
        self.is_host = True
        self.room = {"players": [
            {"id": 1, "name": "Juan", "ready": False, "is_host": True},
            {"id": 2, "name": "Amigo", "ready": True, "is_host": False}]}
        self.room_track_index = 1
        self.room_laps = 2
        self.room_difficulty = "normal"
        self.messages = []
        self.inputs = []
        self.ready_calls = []
        self.started = False

    def poll(self):
        messages, self.messages = self.messages, []
        return messages

    def send_ready(self, ready=True):
        self.ready_calls.append(ready)

    def send_start(self):
        self.started = True

    def send_input(self, steer, accelerate, brake, use_item, drift=False):
        self.inputs.append((steer, accelerate, brake, use_item))
        return True

    def leave(self):
        pass

    def close(self):
        pass


class OnlineTest(unittest.TestCase):
    def test_lobby_and_online_race_snapshot(self):
        app = make_app(sensor=FakeSensor([0.0] * 10))
        net = FakeNet()
        app._net = net
        app._enter_lobby("ABCD")
        app._lobby_status()
        self.assertTrue(any("Amigo" in s for s in app.speech.spoken))
        app._lobby_ready()
        self.assertEqual(net.ready_calls, [True])
        app._lobby_start()
        self.assertTrue(net.started)
        snapshot = {
            "state": "countdown", "countdown": 3.0,
            "players": [
                {"id": 1, "name": "Juan", "distance": 0, "lateral": 0,
                 "speed": 0, "lap": 1, "position": 2, "item": None},
                {"id": 2, "name": "Amigo", "distance": 5, "lateral": 0.5,
                 "speed": 10, "lap": 1, "position": 1, "item": "turbo"}]}
        net.messages = [{"type": "race_started", "snapshot": snapshot}]
        app.update(0.05)
        self.assertEqual(app.screen, "race")
        self.assertTrue(app._online)
        self.assertEqual(len(app.race.opponents), 1)
        app.handle_gesture(Gesture.TOUCH_DOWN)
        snapshot2 = dict(snapshot, state="racing", countdown=0.0)
        snapshot2["players"] = [
            dict(snapshot["players"][0], distance=120, speed=30,
                 position=1),
            dict(snapshot["players"][1], distance=100, speed=25,
                 position=2)]
        net.messages = [{"type": "state", "snapshot": snapshot2,
                         "events": [["position", {"position": 1}]]}]
        app.update(0.05)
        self.assertEqual(app.race.player.distance, 120)
        self.assertTrue(net.inputs)
        self.assertTrue(net.inputs[-1][1])  # acelerando enviado
        net.messages = [{"type": "race_finished", "results": [
            {"position": 1, "name": "Juan"},
            {"position": 2, "name": "Amigo"}]}]
        app.update(0.05)
        self.assertEqual(app.screen, "results")


if __name__ == "__main__":
    unittest.main()
