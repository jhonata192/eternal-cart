"""Testador 2: corrida simulada completa do Eternal Cart Android.

Cobre, de ponta a ponta (menu -> pista -> veiculo -> dificuldade ->
contagem ->
corrida -> resultados), o que o Juan relatou não funcionar no
aparelho: segurar na tela não acelerava e virar o celular não fazia
nada. Aqui os toques são eventos reais alimentando o
GestureRecognizer (incluindo a duplicata dedo+mouse do SDL Android)
e a inclinação vem de um sensor falso com ângulo controlável, sobre
a física real de ``kart_acessivel.race.Race``.

Não prova o aparelho: sinal/eixos do acelerômetro real, TalkBack
suspenso e o SDL entregando os toques só se provam com o celular
na mão.
"""

import os
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ANDROID = os.path.dirname(_HERE)
_SOURCE = os.path.dirname(_ANDROID)
sys.path.insert(0, _ANDROID)
# Layout do repo (kart_acessivel/ ao lado de android/) e layout desta
# bancada (repo/ ao lado de source/).
for _candidate in (_SOURCE, os.path.join(os.path.dirname(_SOURCE), "repo")):
    if os.path.isdir(os.path.join(_candidate, "kart_acessivel")):
        sys.path.insert(0, _candidate)

from eternal_android.app_loop import AndroidApp
from eternal_android.gestures import Gesture, GestureRecognizer, TouchEvent
from eternal_android.settings_android import AndroidSettings


class FakeSpeech:
    def __init__(self):
        self.spoken = []

    def speak(self, text, interrupt=False):
        self.spoken.append(text)
        return True

    def set_volume(self, volume):
        pass

    def set_rate(self, rate):
        pass


class FakeSensor:
    """Sensor de inclinação controlável: roll em graus, como o real."""

    def __init__(self, roll=0.0):
        self.roll = roll
        self.enabled = False
        self.backend_name = "fake"
        self.rotation = 1
        self.last_error = None

    def enable(self):
        self.enabled = True
        return True

    def disable(self):
        self.enabled = False

    def read_roll(self):
        return self.roll


class DeadSensor(FakeSensor):
    def read_roll(self):
        return None


def make_app(tmp, laps=2, sensor=None):
    speech = FakeSpeech()
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    settings.laps = laps
    settings.save()
    app = AndroidApp(speech, GestureRecognizer(), settings=settings,
                     sensor=sensor if sensor is not None else FakeSensor())
    app.start()
    return app, speech, settings


def goto(app, action, value=None):
    for _ in range(15):
        current = app.menu.current
        if current.action == action and (value is None
                                         or current.value == value):
            return current
        app.handle_gesture(Gesture.SWIPE_RIGHT)
    raise AssertionError(
        f"não achei {action}/{value}; atual={app.menu.current}")


def start_race(app, track_index=0, difficulty="normal"):
    goto(app, "play_offline")
    app.handle_gesture(Gesture.DOUBLE_TAP)
    goto(app, "track", track_index)
    app.handle_gesture(Gesture.DOUBLE_TAP)
    goto(app, "vehicle")  # Etapa 5D: veiculo entre pista e dificuldade
    app.handle_gesture(Gesture.DOUBLE_TAP)
    goto(app, "difficulty", difficulty)
    app.handle_gesture(Gesture.DOUBLE_TAP)
    assert app.screen == "race", app.screen
    assert app.race is not None
    return app.race


def run(app, seconds, dt=1.0 / 60.0):
    for _ in range(int(round(seconds / dt))):
        app.update(dt)


def run_until_racing(app, dt=1.0 / 60.0, max_steps=10000):
    steps = 0
    while app.race.state != "racing" and steps < max_steps:
        app.update(dt)
        steps += 1
    return steps


def touch(app, phase, x, y, time, finger_id=1, source="finger"):
    app.handle_touch(TouchEvent(phase, x, y, time, finger_id,
                                source=source))


def swipe(app, x0, y0, x1, y1, time):
    touch(app, "down", x0, y0, time)
    touch(app, "up", x1, y1, time + 0.2)


class ContagemTest(unittest.TestCase):
    def test_contagem_3_2_1_vai_ate_largada_sem_travar(self):
        for dt in (1.0 / 120.0, 1.0 / 60.0, 1.0 / 30.0, 0.1, 0.25):
            with self.subTest(dt=dt), \
                    tempfile.TemporaryDirectory() as tmp:
                app, speech, _s = make_app(tmp)
                race = start_race(app)
                self.assertEqual(race.state, "countdown")
                # Juan segura o dedo já na contagem: tem que largar
                # acelerando, sem precisar tocar de novo.
                touch(app, "down", 500, 300, 0.0)
                steps = run_until_racing(app, dt=dt)
                self.assertEqual(race.state, "racing")
                # 3 s de contagem: nem trava nem pula a fala.
                self.assertAlmostEqual(steps * dt, 3.0, delta=2 * dt)
                spoken = [t for t in speech.spoken
                          if t in ("3", "2", "1", "Vai!")]
                self.assertEqual(spoken, ["3", "2", "1", "Vai!"])
                self.assertTrue(app.race_controller.accelerating)
                run(app, 3.0)
                self.assertGreater(race.player.speed, 15.0)
                self.assertGreater(race.player.distance, 20.0)


class ToqueAceleraTest(unittest.TestCase):
    def test_segurar_acelera_e_soltar_desacelera(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, _s = make_app(tmp)
            race = start_race(app)
            run_until_racing(app)
            touch(app, "down", 500, 300, 10.0)
            self.assertTrue(app.race_controller.accelerating)
            self.assertFalse(app.race_controller.braking)
            run(app, 5.0)
            held_speed = race.player.speed
            self.assertGreater(held_speed, 30.0)
            touch(app, "up", 500, 300, 15.0)
            self.assertFalse(app.race_controller.accelerating)
            run(app, 3.0)
            self.assertLess(race.player.speed, held_speed - 8.0)

    def test_duplicata_dedo_e_mouse_do_sdl_nao_liga_freio(self):
        # O SDL Android entrega FINGERDOWN e MOUSEBUTTONDOWN para o
        # mesmo toque físico; tratar o segundo como segundo dedo
        # ligava o freio junto e segurar não acelerava (relato do
        # Juan). Nas duas ordens de chegada, só acelera.
        for order in ("finger_first", "mouse_first"):
            with self.subTest(order=order), \
                    tempfile.TemporaryDirectory() as tmp:
                app, _speech, _s = make_app(tmp)
                race = start_race(app)
                run_until_racing(app)
                events = [("finger", 7), ("mouse", 0)]
                if order == "mouse_first":
                    events.reverse()
                for i, (source, finger_id) in enumerate(events):
                    touch(app, "down", 500, 300, 100.0 + 0.01 * i,
                          finger_id=finger_id, source=source)
                self.assertTrue(app.race_controller.accelerating)
                self.assertFalse(app.race_controller.braking)
                run(app, 3.0)
                self.assertGreater(race.player.speed, 20.0)
                for i, (source, finger_id) in enumerate(reversed(events)):
                    touch(app, "up", 500, 300, 103.0 + 0.01 * i,
                          finger_id=finger_id, source=source)
                self.assertFalse(app.race_controller.accelerating)
                self.assertFalse(app.race_controller.braking)

    def test_cancelamento_para_aceleracao_e_freio(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, _s = make_app(tmp)
            start_race(app)
            run_until_racing(app)
            touch(app, "down", 500, 300, 10.0)
            touch(app, "down", 900, 300, 10.5, finger_id=2)
            self.assertTrue(app.race_controller.accelerating)
            self.assertTrue(app.race_controller.braking)
            touch(app, "cancel", 500, 300, 11.0)
            self.assertFalse(app.race_controller.accelerating)
            self.assertFalse(app.race_controller.braking)


class InclinacaoTest(unittest.TestCase):
    def test_inclinar_dois_lados_muda_direcao_e_lateral(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Neutro em 90 graus: celular em paisagem, gravidade no
            # plano da tela; a calibração fixa esse neutro.
            sensor = FakeSensor(roll=90.0)
            app, _speech, _s = make_app(tmp, sensor=sensor)
            race = start_race(app)
            touch(app, "down", 500, 300, 0.0)
            run_until_racing(app)
            run(app, 5.0)
            self.assertAlmostEqual(app.race_controller.steering, 0.0,
                                   places=2)
            self.assertGreater(race.player.speed, 30.0)

            sensor.roll = 115.0  # +25 graus: virar para um lado
            lateral_before = race.player.lateral
            run(app, 2.0)
            self.assertGreater(app.race_controller.steering, 0.5)
            self.assertGreater(race.player.lateral,
                               lateral_before + 0.4)

            sensor.roll = 65.0  # -25 graus: virar para o outro
            lateral_before = race.player.lateral
            run(app, 2.0)
            self.assertLess(app.race_controller.steering, -0.5)
            self.assertLess(race.player.lateral, lateral_before - 0.4)

            sensor.roll = 92.0  # dentro da zona morta: endireita
            run(app, 2.0)
            self.assertAlmostEqual(app.race_controller.steering, 0.0,
                                   places=2)

    def test_arrastar_dedo_seguirado_tambem_dirige(self):
        # Reserva sem sensor: com inclinação viva o arrasto não soma
        # direção por cima do volante (decisão dos especialistas).
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, _s = make_app(tmp, sensor=DeadSensor())
            race = start_race(app)
            run_until_racing(app)
            touch(app, "down", 400, 300, 10.0)
            run(app, 4.0)
            touch(app, "move", 580, 300, 14.0)
            self.assertGreater(app.race_controller.steering, 0.5)
            touch(app, "move", 220, 300, 14.1)
            self.assertLess(app.race_controller.steering, -0.5)
            self.assertTrue(app.race_controller.accelerating)
            self.assertGreater(race.player.speed, 20.0)


class FreioItemPausaStatusTest(unittest.TestCase):
    def _racing_app(self, tmp):
        app, speech, settings = make_app(tmp)
        race = start_race(app)
        run_until_racing(app)
        return app, speech, race

    def test_segundo_dedo_freia_e_da_re(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, race = self._racing_app(tmp)
            touch(app, "down", 500, 300, 10.0)
            run(app, 5.0)
            self.assertGreater(race.player.speed, 30.0)
            # Segundo dedo longe e depois: freio, mesmo acelerando.
            touch(app, "down", 900, 300, 15.5, finger_id=2)
            self.assertTrue(app.race_controller.braking)
            run(app, 2.0)
            self.assertLess(race.player.speed, 5.0)
            # Continuando segurado parado, engata a ré.
            distance_before = race.player.distance
            run(app, 3.0)
            self.assertLess(race.player.speed, -3.0)
            self.assertLess(race.player.distance, distance_before)
            # Soltar o segundo dedo: volta a acelerar com o primeiro.
            touch(app, "up", 900, 300, 21.0, finger_id=2)
            self.assertFalse(app.race_controller.braking)
            self.assertTrue(app.race_controller.accelerating)
            run(app, 3.0)
            self.assertGreater(race.player.speed, 5.0)

    def test_deslizar_para_cima_usa_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, race = self._racing_app(tmp)
            race.player.item = "turbo"
            swipe(app, 500, 500, 500, 300, 10.0)
            app.update(1.0 / 60.0)
            self.assertIsNone(race.player.item)
            self.assertGreater(race.player.boost_time, 0.0)
            self.assertTrue(any("turbo" in t.lower() and "pegou" not in t
                                for t in speech.spoken), speech.spoken)
            # Sem item, deslizar para cima não quebra nem inventa item.
            swipe(app, 500, 500, 500, 300, 12.0)
            app.update(1.0 / 60.0)
            self.assertIsNone(race.player.item)

    def test_pausa_congela_e_retoma(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, race = self._racing_app(tmp)
            touch(app, "down", 500, 300, 10.0)
            run(app, 4.0)
            touch(app, "up", 500, 300, 14.0)
            swipe(app, 500, 300, 500, 520, 15.0)  # deslizar p/ baixo
            self.assertEqual(app.screen, "pause")
            self.assertTrue(app.paused)
            distance, race_time = race.player.distance, race.time
            run(app, 5.0)
            self.assertEqual(race.player.distance, distance)
            self.assertEqual(race.time, race_time)
            goto(app, "resume")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "race")
            self.assertFalse(app.paused)
            touch(app, "down", 500, 300, 25.0)
            run(app, 2.0)
            self.assertGreater(race.player.distance, distance)

    def test_pausa_durante_contagem_nao_perde_contagem(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s = make_app(tmp)
            race = start_race(app)
            run(app, 1.0)
            self.assertEqual(race.state, "countdown")
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "pause")
            run(app, 5.0)
            self.assertEqual(race.state, "countdown")
            goto(app, "resume")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            run_until_racing(app)
            spoken = [t for t in speech.spoken
                      if t in ("3", "2", "1", "Vai!")]
            self.assertEqual(spoken, ["3", "2", "1", "Vai!"])

    def test_toque_duplo_fala_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, race = self._racing_app(tmp)
            touch(app, "down", 500, 300, 10.0)
            run(app, 4.0)
            touch(app, "up", 500, 300, 14.0)
            race.player.item = "escudo"
            before = len(speech.spoken)
            for k in range(2):
                touch(app, "down", 500, 300, 20.0 + 0.2 * k)
                touch(app, "up", 500, 300, 20.1 + 0.2 * k)
            status = [t for t in speech.spoken[before:]
                      if t.startswith("Você está de")]
            self.assertEqual(len(status), 1, speech.spoken[before:])
            self.assertIn("Carro Lume Kart S", status[0])
            self.assertIn(f"Posição {race.position} de 8", status[0])
            self.assertIn(f"volta {race.lap} de {race.laps}",
                          status[0].lower())
            self.assertIn("quilômetros por hora", status[0])
            self.assertIn("escudo", status[0].lower())


class OponentesPistaDificuldadeTest(unittest.TestCase):
    def test_oponentes_andam_e_posicao_muda(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _speech, _s = make_app(tmp)
            race = start_race(app)
            self.assertEqual(len(race.opponents), 7)
            self.assertEqual(race.position, 4)  # meio do grid de 8
            run_until_racing(app)
            # Jogador parado: oponentes andam e ele cai para último.
            run(app, 10.0)
            self.assertTrue(all(k.distance > 100.0
                                for k in race.opponents))
            self.assertEqual(race.position, 8)

    def test_pista_e_dificuldade_escolhidas_sao_aplicadas(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s = make_app(tmp)
            race = start_race(app, track_index=2, difficulty="dificil")
            self.assertEqual(race.track.name, "Circuito do Farol")
            self.assertEqual(race.difficulty, "dificil")
            self.assertTrue(any("Corrida em Circuito do Farol" in t
                                for t in speech.spoken))
            reloaded = AndroidSettings.load(
                os.path.join(tmp, "config.json"))
            self.assertEqual(reloaded.track_index, 2)
            self.assertEqual(reloaded.difficulty, "dificil")

    def test_dificuldade_muda_ritmo_dos_oponentes(self):
        means = {}
        for difficulty in ("facil", "dificil"):
            with tempfile.TemporaryDirectory() as tmp:
                app, _speech, _s = make_app(tmp)
                race = start_race(app, difficulty=difficulty)
                run(app, 28.0)  # contagem + 25 s de corrida, parado
                means[difficulty] = (
                    sum(k.distance for k in race.opponents)
                    / len(race.opponents))
        self.assertGreater(means["dificil"], means["facil"] + 50.0,
                           means)


class SensorMortoTest(unittest.TestCase):
    def test_sem_leitura_fala_fallback_e_deslize_dirige(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s = make_app(tmp, sensor=DeadSensor())
            race = start_race(app)
            run(app, 7.0)
            self.assertEqual(race.state, "racing")
            self.assertTrue(any("sensor de inclinacao nao respondeu" in t
                                for t in speech.spoken), speech.spoken)
            swipe(app, 300, 300, 600, 300, 20.0)
            self.assertGreater(app.race_controller.steering, 0.9)
            # O deslize promete segurar a direção por 1,2 s
            # (hold_seconds em app_loop._race_gesture): meio segundo
            # depois ainda tem que estar virando.
            run(app, 0.5)
            self.assertGreater(app.race_controller.steering, 0.8,
                               "direção por deslize decaiu antes do "
                               "prazo de 1,2 s")


class CorridaCompletaTest(unittest.TestCase):
    def test_corrida_completa_voltas_itens_fim_e_resultados(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s = make_app(tmp, laps=2)
            race = start_race(app, track_index=0, difficulty="facil")
            self.assertEqual(race.laps, 2)
            total = race.total_distance
            touch(app, "down", 500, 300, 0.0)
            clock = 10.0
            positions, laps_seen, items_used = set(), set(), []
            steps = 0
            # Piloto automático pela inclinação: compensa a curva à
            # frente e recentra, como um jogador ouvindo o beep.
            while app.screen != "results" and steps < 30 * 400:
                curve = race.track.curve_at(race.player.distance + 30)
                desired = max(-1.0, min(
                    1.0, curve * 0.9 - race.player.lateral * 1.2))
                app.sensor.roll = (
                    (4.0 + abs(desired) * 24.0)
                    * (1 if desired >= 0 else -1)
                    if abs(desired) > 0.02 else 0.0)
                if race.player.item and race.state == "racing":
                    items_used.append(race.player.item)
                    touch(app, "up", 500, 300, clock)
                    clock += 1.0
                    swipe(app, 500, 500, 500, 300, clock)
                    clock += 1.0
                    app.update(1.0 / 30.0)
                    touch(app, "down", 500, 300, clock)
                    clock += 1.0
                app.update(1.0 / 30.0)
                positions.add(race.position)
                laps_seen.add(race.lap)
                steps += 1

            self.assertEqual(app.screen, "results",
                             f"não terminou: dist="
                             f"{race.player.distance:.0f}/{total:.0f}")
            self.assertEqual(race.state, "finished")
            self.assertGreaterEqual(race.player.distance, total)
            self.assertEqual(laps_seen, {1, 2})
            self.assertTrue(any(t.startswith("Última volta")
                                for t in speech.spoken))
            self.assertGreater(len(positions), 1, positions)
            self.assertTrue(items_used, "nenhum item pego/usado")
            self.assertTrue(any(t.startswith("Você pegou:")
                                for t in speech.spoken))
            self.assertTrue(any(t.startswith(
                ("Turbo", "Escudo", "Óleo", "Casco", "Recuperação",
                 "Raio", "Item usado")) for t in speech.spoken))
            self.assertTrue(all(k.distance > total * 0.8
                                for k in race.opponents))
            # Resultados completos e falados.
            self.assertEqual(len(race.results), 8)
            self.assertEqual([e["position"] for e in race.results],
                             [1, 2, 3, 4, 5, 6, 7, 8])
            player_entries = [e for e in race.results if e["is_player"]]
            self.assertEqual(len(player_entries), 1)
            self.assertEqual(player_entries[0]["position"], race.position)
            finish = [t for t in speech.spoken
                      if t.startswith("Fim da corrida!")]
            self.assertEqual(len(finish), 1)
            self.assertIn(f"{race.position}º", finish[0])
            # Correr de novo a partir dos resultados.
            goto(app, "restart")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "race")
            self.assertEqual(app.race.state, "countdown")
            self.assertEqual(app.race.track.name, "Vale do Eco")
            self.assertEqual(app.race.difficulty, "facil")
            self.assertEqual(app.race.laps, 2)


if __name__ == "__main__":
    unittest.main()
