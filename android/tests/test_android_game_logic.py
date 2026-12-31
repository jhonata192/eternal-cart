"""Lógica original completa ligada no Android (Especialista 2).

Eventos do núcleo que caíam no vazio, cues contínuos, status,
resultados com tempos/recorde, tutorial em gestos, configurações
visuais e corrida inteira simulada com a física real.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from eternal_android.app_loop import AndroidApp, _OnlineRaceView
from eternal_android.game_audio import GameAudio, SOUND_FILES
from eternal_android.gestures import Gesture, GestureRecognizer
from eternal_android.race_logic import (ContinuousCues,
                                        adapt_tutorial_pages,
                                        drift_fail_reason, status_text)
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
        self.positional = []
        self.music = []
        self.engine = []

    def play(self, name, category="fx", pan=0.0, volume=1.0,
             allow_load=True):
        self.played.append(name)
        return True

    def play_positional(self, name, rel_distance=0.0,
                        rel_lateral=0.0, volume=1.0):
        self.positional.append(name)
        self.played.append(name)
        return True

    def play_music(self, name):
        self.music.append(name)
        return True

    def update_engine(self, ratio, lateral, opponent_gap=None,
                      opponent_lateral=0.0, opponents=None,
                      vehicle="carro"):
        self.engine.append((ratio, opponents))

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
    def __init__(self):
        self.enabled = False
        self.last_error = None
        self.backend_name = "fake"
        self.rotation = 1

    def enable(self):
        self.enabled = True
        return True

    def disable(self):
        self.enabled = False

    def read_roll(self):
        return 0.0 if self.enabled else None


def make_app(tmp, difficulty="normal", track=0, laps=1):
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    settings.difficulty = difficulty
    settings.track_index = track
    settings.laps = laps
    app = AndroidApp(FakeSpeech(), GestureRecognizer(),
                     settings=settings, sensor=FakeSensor(),
                     audio=FakeAudio())
    app.selected_track = track
    app.selected_difficulty = difficulty
    return app


def start_racing(app):
    app._start_race()
    for _ in range(200):
        app.update(0.05)
        if app.race.state == "racing":
            break
    assert app.race.state == "racing"
    return app.race


class EventosTest(unittest.TestCase):
    def test_todos_eventos_do_nucleo_tem_som_ou_fala(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            race = start_racing(app)
            opponent = race.opponents[0]
            opponent.distance = race.player.distance + 20
            opponent.lateral = 0.3
            events = [
                ("countdown", {"value": 2}),
                ("go", {}),
                ("curve_warning", {"direction": "direita",
                                   "distance": 130}),
                ("brake_warning", {"pan": 0.8, "urgency": 0.9}),
                ("collision", {"name": opponent.name}),
                ("item_box", {"item": "turbo"}),
                ("item_box_ahead", {"side": "esquerda",
                                    "distance": 80, "lateral": -0.5}),
                ("item_used", {"item": "escudo"}),
                ("lap", {"lap": 1}),
                ("position", {"position": 2}),
                ("spin", {"cause": "oleo"}),
                ("slide", {"strength": 0.8}),
                ("drift_charge", {"tier": 2}),
                ("drift_boost", {"tier": 2}),
                ("drift_lost", {"tier": 1}),
                ("slipstream_start", {"name": opponent.name}),
                ("slipstream_boost", {"name": opponent.name}),
                ("shield_block", {"name": "Você", "cause": "casco"}),
                ("raio_hit", {"name": opponent.name}),
                ("casco_incoming", {"distance": 35, "mark": 35,
                                    "lateral": 0.4,
                                    "escape_side": "esquerda"}),
                ("casco_hit", {"name": opponent.name}),
                ("casco_blocked", {"name": opponent.name}),
                ("casco_dodged", {"lateral": 0.5}),
                ("casco_miss", {"name": opponent.name,
                                "reason": "desviou"}),
                ("casco_no_effect", {}),
                ("oil_ahead", {"distance": 40, "lateral": 0.2,
                               "side": "direita"}),
                ("offroad", {}),
                ("opponent_item", {"name": opponent.name,
                                   "item": "turbo", "distance": 20,
                                   "lateral": 0.3}),
                ("opponent_oil", {"name": opponent.name,
                                  "distance": 10, "lateral": 0.2,
                                  "side": "direita"}),
                ("opponent_spin", {"name": opponent.name,
                                   "cause": "oleo"}),
                ("opponent_shield_block", {"name": opponent.name}),
                ("opponent_collision", {"name": opponent.name,
                                        "other": "Outro"}),
                ("opponent_drift_boost", {"name": opponent.name}),
                ("player_finished", {"name": opponent.name,
                                     "position": 1}),
            ]
            for code, data in events:
                app._elapsed += 10.0  # vence throttles
                before_sounds = len(app.audio.played)
                before_speech = len(app.speech.spoken)
                app._race_event(code, data)
                self.assertTrue(
                    len(app.audio.played) > before_sounds
                    or len(app.speech.spoken) > before_speech,
                    f"evento sem som/fala: {code}")
            spoken = " ".join(app.speech.spoken)
            self.assertIn("Fuja para a esquerda", spoken)
            self.assertIn("Você pegou: turbo", spoken)
            self.assertIn("vácuo", spoken)
            self.assertIn("drift_charge2", app.audio.played)
            self.assertIn("opponent_turbo", app.audio.played)

    def test_item_sem_item_fala_e_nao_usa(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            race = start_racing(app)
            race.player.item = None
            app._keyboard["item"] = True
            app.update(0.05)
            self.assertTrue(any("Sem item" in t
                                for t in app.speech.spoken))


class CuesContinuosTest(unittest.TestCase):
    def _race(self, tmp):
        app = make_app(tmp)
        return app, start_racing(app)

    def test_fora_da_pista_repete_e_diz_lado(self):
        with tempfile.TemporaryDirectory() as tmp:
            _app, race = self._race(tmp)
            race.player.lateral = 1.4
            race.player.speed = 20.0
            cues = ContinuousCues()
            first = cues.update(0.0, race, {})
            second = cues.update(0.5, race, {})
            sounds = [a for a in first + second if a[0] == "sound"]
            speech = [a for a in first if a[0] == "speak"]
            self.assertGreaterEqual(
                len([a for a in sounds if a[1] == "offroad"]), 2)
            self.assertTrue(any("esquerda" in a[1] for a in speech))
            race.player.lateral = 0.0
            back = cues.update(1.0, race, {})
            self.assertTrue(any(a[0] == "speak"
                                and "De volta" in a[1] for a in back))

    def test_zebra_pulso_curva_e_fim_de_curva(self):
        with tempfile.TemporaryDirectory() as tmp:
            _app, race = self._race(tmp)
            race.player.speed = 25.0
            race.player.lateral = 0.9
            cues = ContinuousCues()
            actions = cues.update(0.0, race, {"in_curve": True,
                                              "current_curve": 0.7})
            names = [a[1] for a in actions if a[0] == "sound"]
            self.assertIn("edge_rumble", names)
            self.assertIn("curve_hold", names)
            actions = cues.update(1.0, race, {"in_curve": False,
                                              "distance": 200})
            names = [a[1] for a in actions if a[0] == "sound"]
            self.assertIn("curve_end", names)

    def test_ping_caixa_alinhado_e_vacuo_e_re(self):
        with tempfile.TemporaryDirectory() as tmp:
            _app, race = self._race(tmp)
            race.player.item = None
            race.player.lateral = 0.0
            race.player.speed = 25.0
            race.player.slipstream_factor = 1.05
            race.player.slipstream_time = 1.0
            cue = {"next_item_box": {"index": 1, "distance": 40,
                                     "lateral": 0.05}}
            cues = ContinuousCues()
            actions = cues.update(0.0, race, cue)
            names = [a[1] for a in actions if a[0] == "sound"]
            self.assertIn("item_aligned", names)
            self.assertIn("slipstream", names)
            race.player.speed = -3.0
            actions = cues.update(2.0, race, {})
            names = [a[1] for a in actions if a[0] == "sound"]
            self.assertIn("reverse_beep", names)

    def test_drift_falha_com_motivo_e_skid(self):
        with tempfile.TemporaryDirectory() as tmp:
            _app, race = self._race(tmp)
            race.player.speed = 25.0
            race.player.slide = 0.6
            cues = ContinuousCues()
            actions = cues.update(
                0.0, race, {"in_curve": False}, drift_held=True,
                accelerate=True)
            names = [a[1] for a in actions if a[0] == "sound"]
            self.assertIn("drift_fail", names)
            self.assertIn("skid", names)
            speech = [a[1] for a in actions if a[0] == "speak"]
            self.assertTrue(any("na reta" in t for t in speech))
            reason = drift_fail_reason(
                race.player, {"in_curve": True,
                              "current_curve": 0.7}, brake=True)
            self.assertIn("freando", reason)


class StatusResultadosTest(unittest.TestCase):
    def test_status_completo(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            race = start_racing(app)
            race.player.speed = 30.0
            race.player.item = "casco"
            race.opponents[0].distance = race.player.distance + 42
            text = status_text(race)
            for expected in ("Posição", "Volta", "quilômetros",
                             "metros à frente", "faltam",
                             "Item: casco"):
                self.assertIn(expected, text)

    def test_fim_de_corrida_tempos_recorde_e_persistencia(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp, laps=1)
            race = start_racing(app)
            race.player.distance = race.total_distance - 5
            race.player.speed = 40.0
            app.handle_gesture(Gesture.TOUCH_DOWN)
            for _ in range(100):
                app.update(0.05)
                if app.screen == "results":
                    break
            self.assertEqual(app.screen, "results")
            self.assertTrue(app._result_lines)
            self.assertTrue(any("tempo" in line
                                or ":" in line
                                for line in app._result_lines))
            spoken = " ".join(app.speech.spoken)
            self.assertIn("Classificação final", spoken)
            self.assertIn("Seu tempo", spoken)
            best = app.settings.best_time(
                race.track.name, race.difficulty, race.laps)
            self.assertIsNotNone(best)
            reloaded = AndroidSettings.load(
                os.path.join(tmp, "config.json"))
            self.assertEqual(
                reloaded.best_time(race.track.name,
                                   race.difficulty, race.laps), best)

    def test_corrida_inteira_acelera_e_oponentes_andam(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp, difficulty="dificil", track=2)
            race = start_racing(app)
            self.assertEqual(len(race.opponents), 7)
            app.handle_gesture(Gesture.TOUCH_DOWN)
            for _ in range(400):
                app.update(0.05)
            self.assertGreater(race.player.speed, 5.0)
            self.assertGreater(race.player.distance, 100.0)
            self.assertTrue(any(o.distance > 100
                                for o in race.opponents))
            self.assertTrue(app.audio.engine)
            # Motores dos 3 oponentes mais próximos.
            self.assertTrue(any(
                opponents and len(opponents) == 3
                for _ratio, opponents in app.audio.engine))


class TutorialConfigTest(unittest.TestCase):
    def test_tutorial_sem_teclado(self):
        from kart_acessivel.menus import (TUTORIAL_DETAIL_PAGES,
                                          TUTORIAL_PAGES)
        for pages in (TUTORIAL_PAGES, TUTORIAL_DETAIL_PAGES):
            adapted = adapt_tutorial_pages(pages)
            text = " ".join(adapted)
            for forbidden in ("Seta para cima", "barra de espaço",
                              "Shift", "Tab fala", "F2", "NVDA"):
                self.assertNotIn(forbidden, text)
            self.assertIn("dedo", text)

    def test_configuracoes_visuais_persistem(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            app._open_settings()
            actions = [item.action for item in app.menu.items]
            for expected in ("settings_ui_scale",
                             "settings_large_font",
                             "settings_high_contrast",
                             "settings_reduce_motion"):
                self.assertIn(expected, actions)
            app.menu.index = actions.index("settings_large_font")
            app._adjust_setting(+1)
            self.assertTrue(app.settings.large_font)
            reloaded = AndroidSettings.load(
                os.path.join(tmp, "config.json"))
            self.assertTrue(reloaded.large_font)


class OnlineViewTest(unittest.TestCase):
    def test_snapshot_completo(self):
        from kart_acessivel.track import get_tracks

        track = get_tracks()[0]
        view = _OnlineRaceView(track, laps=2, difficulty="normal")
        self.assertEqual(view.total_distance, track.lap_length * 2)
        view.apply({
            "state": "racing", "countdown": 0, "time": 33.0,
            "players": [{"id": 1, "name": "Juan", "distance": 500,
                         "lateral": 0.1, "speed": 30, "lap": 1,
                         "position": 2, "item": "turbo",
                         "shield_time": 2.0, "slide": 0.4}],
            "pools": [{"distance": 520, "lateral": 0.2}],
            "projectiles": [{"distance": 480, "lateral": 0.0}],
        }, my_id=1)
        self.assertEqual(view.time, 33.0)
        self.assertEqual(view.player.shield_time, 2.0)
        self.assertEqual(len(view.pools), 1)
        self.assertEqual(len(view.projectiles), 1)
        self.assertIn("next_item_box", view.cue_state())


class AudioMapaTest(unittest.TestCase):
    def test_sons_dos_cues_existem_no_mapa(self):
        for name in ("curve_hold", "edge_rumble", "item_aligned",
                     "drift_charge2", "drift_charging", "drift_lost",
                     "slipstream_boost", "casco_pass", "reverse_beep",
                     "opponent_turbo", "opponent_oil"):
            self.assertIn(name, SOUND_FILES)


if __name__ == "__main__":
    unittest.main()
