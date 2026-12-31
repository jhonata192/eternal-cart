"""Testes de acessibilidade do Eternal Cart.

Cobrem as exigências novas:

- ``Settings.accessibility_enabled``: ``None`` na primeira vez (nunca
  perguntado), ``True``/``False`` depois da escolha, persistido em JSON;
  arquivo antigo sem o campo carrega ``None`` e valores estranhos são
  tratados sem exceção.
- ``menus.accessibility_menu()`` (sim/não) e o item
  ``settings_accessibility`` em ``menus.settings_menu()``.
- ``audio.Speech``: ``backend_name``, ``set_enabled`` e
  ``speak(..., force=True)`` falando mesmo com a acessibilidade desligada
  (a pergunta da primeira abertura), sem lançar exceção quando não há
  leitor de tela/TTS real.
- ``audio.positional_gain(rel_distance, rel_lateral)`` e
  ``SoundBank.play_positional``: panorâmica pelo lado, volume pela
  distância, atrás mais baixo que na frente, tudo limitado.
- Ré em ``race.step_kart``: segurar o freio parado anda para trás com
  velocidade negativa limitada, acelerar sai da ré e a corrida offline
  continua terminando.

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -v

Tudo headless, sem pygame: os backends de voz/áudio são simulados como
ausentes (o caminho de degradação graciosa), então nenhum teste fala de
verdade nem precisa de placa de som ou leitor de tela instalado.
"""

import json
import math
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# Permite rodar a suíte de qualquer diretório, não só da raiz do projeto.
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel import audio, menus
from kart_acessivel.audio import SoundBank, Speech
from kart_acessivel.config import Settings
from kart_acessivel.race import MAX_SPEED, Kart, Race, step_kart
from kart_acessivel.track import Segment, Track, get_tracks

DT = 0.05  # passo de simulação (20 passos por segundo de corrida)

# Nomes de backend de voz que o jogo pode anunciar em Speech.backend_name.
KNOWN_BACKENDS = {
    "none", "silent", "silencioso", "fallback", "sem_voz", "sem-voz",
    "pyttsx3", "espeak", "espeak-ng", "spd-say", "say", "powershell",
    "sapi", "nvda", "jaws", "orca", "narrator", "voiceover", "talkback",
    "speech-dispatcher", "speech_dispatcher", "accessible_output2",
    "system", "command", "tts", "prism", "screen_reader", "screen-reader",
    "leitor_de_tela", "leitor-de-tela",
}


def make_silent_speech():
    """Speech sem nenhum backend real (pyttsx3, comandos e leitor de tela).

    É exatamente o cenário "sem leitor de tela real": construir, ligar,
    desligar e falar não podem lançar exceção nem produzir som.
    """
    with mock.patch.dict(
        sys.modules,
        {"prism": None, "pyttsx3": None,
         "accessible_output2": None, "speechd": None},
    ), mock.patch("kart_acessivel.audio.shutil.which", return_value=None):
        return Speech(rate=180, volume=0.8)


def wait_until(predicate, timeout=2.0):
    """Espera (poll curto) até ``predicate()`` ser verdade; devolve o resultado."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class AccessibilitySettingsTest(unittest.TestCase):
    def test_first_time_is_none(self):
        settings = Settings()
        self.assertIsNone(settings.accessibility_enabled)
        # O campo vai para o dicionário/JSON como null (nunca perguntado),
        # para a pergunta da primeira abertura acontecer de novo se o jogo
        # fechar antes da escolha.
        self.assertIn("accessibility_enabled", settings.to_dict())
        self.assertIsNone(settings.to_dict()["accessibility_enabled"])
        self.assertIsNone(Settings.from_dict({}).accessibility_enabled)
        self.assertIsNone(
            Settings.from_dict({"player_name": "Ana"}).accessibility_enabled
        )

    def test_true_and_false_survive_save_and_load(self):
        for choice in (True, False, None):
            with self.subTest(choice=choice):
                original = Settings(accessibility_enabled=choice,
                                    player_name="Ana")
                self.assertIs(original.accessibility_enabled, choice)
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "config.json"
                    original.save(path)
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    self.assertIn("accessibility_enabled", payload)
                    self.assertIs(payload["accessibility_enabled"], choice)

                    loaded = Settings.load(path)
                    self.assertIs(loaded.accessibility_enabled, choice)
                    self.assertEqual(loaded.player_name, "Ana")
                    self.assertEqual(loaded, original)

    def test_old_file_without_the_field_loads_none(self):
        # Arquivo de uma versão anterior do jogo: sem o campo novo, o
        # restante carrega normalmente e a acessibilidade volta a ser
        # "nunca perguntado" (None), para a pergunta ser feita.
        old_payload = Settings(player_name="Ana", laps=5).to_dict()
        del old_payload["accessibility_enabled"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(old_payload), encoding="utf-8")
            loaded = Settings.load(path)
            self.assertIsNone(loaded.accessibility_enabled)
            self.assertEqual(loaded.player_name, "Ana")
            self.assertEqual(loaded.laps, 5)

            path.write_text("{}", encoding="utf-8")
            self.assertIsNone(Settings.load(path).accessibility_enabled)

    def test_strange_values_are_treated(self):
        # Strings reconhecíveis viram a escolha correspondente...
        for raw, expected in (
            ("sim", True),
            (" TRUE ", True),
            ("não", False),
            ("nao", False),
            ("false", False),
        ):
            with self.subTest(raw=raw):
                settings = Settings.from_dict(
                    {"accessibility_enabled": raw})
                self.assertIs(settings.accessibility_enabled, expected)

        # ...e qualquer outra coisa volta a None (perguntar de novo),
        # nunca passa adiante como valor estranho nem lança exceção.
        for raw in ("lixo", "", "talvez", 1, 0, 2.5, [], {}, ["sim"]):
            with self.subTest(raw=raw):
                settings = Settings.from_dict(
                    {"accessibility_enabled": raw})
                self.assertIsNone(settings.accessibility_enabled)
                json.dumps(settings.to_dict())  # segue serializável

        # O mesmo vale para construção direta e para validate() depois
        # de mexer no atributo.
        self.assertIsNone(
            Settings(accessibility_enabled="lixo").accessibility_enabled)
        self.assertIs(
            Settings(accessibility_enabled=True).accessibility_enabled,
            True)
        settings = Settings(accessibility_enabled=True)
        settings.accessibility_enabled = "quem sabe"
        settings.validate()
        self.assertIsNone(settings.accessibility_enabled)

    def test_strange_value_in_json_file_loads_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                json.dumps({"accessibility_enabled": "lixo",
                            "player_name": "Ana"}),
                encoding="utf-8",
            )
            loaded = Settings.load(path)
            self.assertIsNone(loaded.accessibility_enabled)
            self.assertEqual(loaded.player_name, "Ana")


class AccessibilityMenuTest(unittest.TestCase):
    def test_accessibility_menu_yes_and_no_actions(self):
        menu = menus.accessibility_menu()
        self.assertIn("acessibilidade", menu.title.lower())
        self.assertEqual(
            [item.action for item in menu.items],
            ["accessibility_on", "accessibility_off"],
        )
        yes, no = menu.items
        self.assertIn("sim", yes.label.lower())
        self.assertIs(yes.value, True)
        self.assertIn("não", no.label.lower())
        self.assertIs(no.value, False)
        for item in menu.items:
            self.assertTrue(item.label.strip())
            self.assertTrue(item.description.strip())

        # Navegação/anúncio funcionam como nos outros menus falados.
        announcement = menu.announcement()
        self.assertIn(menu.title, announcement)
        self.assertIn(yes.label, announcement)
        self.assertIs(menu.move(1), no)
        self.assertIs(menu.move(1), yes)  # circular
        self.assertIs(menu.move(-1), no)

    def test_settings_menu_contains_accessibility_item_reflecting_state(self):
        cases = (
            (True, "ativada"),
            (False, "desativada"),
            (None, "não definida"),
        )
        for state, label_part in cases:
            with self.subTest(state=state):
                menu = menus.settings_menu(
                    Settings(accessibility_enabled=state))
                matches = [item for item in menu.items
                           if item.action == "settings_accessibility"]
                self.assertEqual(len(matches), 1)
                item = matches[0]
                self.assertIs(item.value, state)
                self.assertIn("acessibilidade", item.label.lower())
                self.assertIn(label_part, item.label.lower())

    def test_settings_menu_with_old_settings_object_without_field(self):
        # Objeto antigo, sem o atributo: o item aparece como não definido.
        menu = menus.settings_menu(SimpleNamespace())
        matches = [item for item in menu.items
                   if item.action == "settings_accessibility"]
        self.assertEqual(len(matches), 1)
        self.assertIsNone(matches[0].value)


class SpeechAccessibilityTest(unittest.TestCase):
    def test_backend_name_is_a_known_string(self):
        speech = make_silent_speech()
        try:
            self.assertIsInstance(speech.backend_name, str)
            name = speech.backend_name.strip().lower()
            self.assertTrue(name)
            self.assertTrue(
                name in KNOWN_BACKENDS
                or any(known in name for known in KNOWN_BACKENDS),
                f"backend_name desconhecido: {speech.backend_name!r}",
            )
            # Sem nenhum backend real, o escolhido é o silencioso.
            self.assertEqual(speech.backend_name, "none")
            self.assertFalse(speech.available)
        finally:
            speech.shutdown()

    def test_no_real_screen_reader_never_raises(self):
        # Sem backend nenhum: construir, falar, forçar, ligar/desligar e
        # encerrar é tudo seguro (degradação graciosa).
        speech = make_silent_speech()
        try:
            speech.speak("Curva para a esquerda")
            speech.set_enabled(False)
            speech.speak("Não deve falar")
            speech.speak("Pergunta da primeira abertura", force=True)
            speech.set_enabled(True)
            speech.speak("Voltou a falar")
            speech.stop()
        finally:
            speech.shutdown()

        # E construir na máquina de verdade (haja ou não TTS/leitor de
        # tela instalado) também não lança; só não falamos nada aqui
        # para a suíte ficar silenciosa.
        real = Speech()
        try:
            self.assertIsInstance(real.backend_name, str)
            self.assertTrue(real.backend_name.strip())
        finally:
            real.shutdown()

    def test_disabled_speech_stays_silent_but_force_speaks(self):
        speech = make_silent_speech()
        spoken = []  # backend falso: registra o que seria falado
        if hasattr(speech, "_say"):
            speech._say = lambda text, interrupt=False: spoken.append(text)
        try:
            # Ligado: fala (chega ao backend) normalmente.
            self.assertTrue(speech.enabled)
            self.assertTrue(speech.speak("antes de desligar"))
            self.assertEqual(speech.last_text, "antes de desligar")
            self.assertTrue(
                wait_until(lambda: "antes de desligar" in spoken))

            # Desligado: speak comum não fala -- retorna False e nada
            # chega ao backend (last_text ainda guarda o texto, como
            # documentado, para depuração/testes).
            self.assertFalse(speech.set_enabled(False))
            self.assertFalse(speech.enabled)
            self.assertFalse(speech.speak("não deve falar"))
            time.sleep(0.25)  # dá tempo de um eventual worker errar
            self.assertEqual(speech.last_text, "não deve falar")
            self.assertNotIn("não deve falar", spoken)

            # force=True fala mesmo desligado (pergunta da 1ª abertura):
            # retorna True, registra em last_text e chega ao backend.
            self.assertTrue(speech.speak(
                "Você quer ativar a acessibilidade?", force=True))
            self.assertEqual(
                speech.last_text, "Você quer ativar a acessibilidade?")
            self.assertTrue(
                wait_until(
                    lambda: "Você quer ativar a acessibilidade?" in spoken),
                "force=True não falou com a fala desligada",
            )

            # O force não religa a fala: o próximo speak comum segue mudo.
            self.assertFalse(speech.enabled)
            self.assertFalse(speech.speak("também não deve falar"))
            time.sleep(0.25)
            self.assertNotIn("também não deve falar", spoken)

            # Religar volta a falar normalmente.
            self.assertTrue(speech.set_enabled(True))
            self.assertTrue(speech.enabled)
            self.assertTrue(speech.speak("acessibilidade ligada"))
            self.assertEqual(speech.last_text, "acessibilidade ligada")
            self.assertTrue(
                wait_until(lambda: "acessibilidade ligada" in spoken))
        finally:
            speech.shutdown()


class PositionalGainTest(unittest.TestCase):
    def gain(self, rel_distance, rel_lateral):
        positional_gain = getattr(audio, "positional_gain", None)
        self.assertIsNotNone(
            positional_gain, "audio.positional_gain não existe")
        pan, volume = positional_gain(rel_distance, rel_lateral)
        return float(pan), float(volume)

    def test_pan_follows_the_side(self):
        pan_right, _ = self.gain(20.0, 0.8)
        pan_left, _ = self.gain(20.0, -0.8)
        pan_center, _ = self.gain(20.0, 0.0)
        self.assertGreater(pan_right, 0.0)   # direita: pan positivo
        self.assertLess(pan_left, 0.0)       # esquerda: pan negativo
        self.assertAlmostEqual(pan_center, 0.0, delta=0.05)
        self.assertLess(pan_left, pan_center)
        self.assertLess(pan_center, pan_right)

        # Quanto mais para o lado, mais lateral o som (sem inverter).
        pan_slight, _ = self.gain(20.0, 0.2)
        pan_far_side, _ = self.gain(20.0, 1.0)
        self.assertGreaterEqual(pan_far_side, pan_slight)
        self.assertGreater(pan_slight, 0.0)

        # Atrás, o lado continua sendo o mesmo lado.
        pan_behind_right, _ = self.gain(-20.0, 0.8)
        pan_behind_left, _ = self.gain(-20.0, -0.8)
        self.assertGreater(pan_behind_right, 0.0)
        self.assertLess(pan_behind_left, 0.0)

    def test_volume_falls_with_distance(self):
        _, near = self.gain(5.0, 0.0)
        _, middle = self.gain(30.0, 0.0)
        _, far = self.gain(60.0, 0.0)
        self.assertGreater(near, middle)
        self.assertGreater(middle, far)
        self.assertGreater(far, 0.0)

    def test_behind_is_quieter_than_in_front_at_same_distance(self):
        _, front = self.gain(20.0, 0.0)
        _, behind = self.gain(-20.0, 0.0)
        self.assertLess(behind, front)
        self.assertGreater(behind, 0.0)  # mais baixo, mas ainda audível

        _, front_side = self.gain(20.0, 0.5)
        _, behind_side = self.gain(-20.0, 0.5)
        self.assertLess(behind_side, front_side)

    def test_pan_and_volume_are_limited(self):
        extremes = [
            (0.0, 0.0), (0.0, 1000.0), (0.0, -1000.0),
            (1000.0, 1000.0), (-1000.0, -1000.0),
            (1e9, 1e9), (-1e9, -1e9), (1e9, -1e9),
        ]
        for rel_distance, rel_lateral in extremes:
            with self.subTest(rel_distance=rel_distance,
                              rel_lateral=rel_lateral):
                pan, volume = self.gain(rel_distance, rel_lateral)
                self.assertTrue(math.isfinite(pan))
                self.assertTrue(math.isfinite(volume))
                self.assertGreaterEqual(pan, -1.0)
                self.assertLessEqual(pan, 1.0)
                self.assertGreaterEqual(volume, 0.0)
                self.assertLessEqual(volume, 1.0)

        # Nos extremos laterais o pan satura para o lado certo.
        pan, _ = self.gain(10.0, 1000.0)
        self.assertGreater(pan, 0.5)
        pan, _ = self.gain(10.0, -1000.0)
        self.assertLess(pan, -0.5)

        # Longe demais fica inaudível, e entrada inválida não lança.
        _, volume = self.gain(500.0, 0.0)
        self.assertEqual(volume, 0.0)
        self.assertEqual(self.gain(None, "direita"), (0.0, 0.0))
        pan, volume = self.gain(float("nan"), float("nan"))
        self.assertEqual(volume, 0.0)
        self.assertTrue(math.isfinite(pan))


class PlayPositionalHeadlessTest(unittest.TestCase):
    def test_play_positional_without_pygame_is_safe_no_op(self):
        with mock.patch.dict(sys.modules, {"pygame": None}):
            bank = SoundBank(volume=0.8)
        self.assertFalse(bank.available)
        # Sem áudio: não toca (False), mas também não lança, nem com
        # valores extremos ou som desconhecido. O cálculo posicional
        # fica guardado em last_positional, conferível headless.
        self.assertFalse(bank.play_positional("curve", 20.0, 0.8))
        name, pan, volume = bank.last_positional
        self.assertEqual(name, "curve")
        self.assertGreater(pan, 0.0)  # objeto à direita soa à direita
        self.assertEqual((pan, volume), audio.positional_gain(20.0, 0.8))

        self.assertFalse(bank.play_positional("curve", 20.0, -0.8))
        self.assertLess(bank.last_positional[1], 0.0)  # esquerda

        self.assertFalse(bank.play_positional("collision", 20.0, 0.0))
        front_volume = bank.last_positional[2]
        self.assertFalse(bank.play_positional("collision", -20.0, 0.0))
        self.assertLess(bank.last_positional[2], front_volume)  # atrás

        self.assertFalse(bank.play_positional("curve", 1e9, -1e9))
        self.assertFalse(bank.play_positional("som_que_nao_existe", 0.0, 0.0))


class ReverseTest(unittest.TestCase):
    def setUp(self):
        self.track = Track(
            name="Reta",
            description="só reta, para isolar a física da ré",
            segments=[Segment(length=5000.0, curve=0.0)],
        )

    def hold(self, kart, seconds, accelerate=False, brake=False):
        for _ in range(int(round(seconds / DT))):
            step_kart(kart, self.track, DT, steer=0.0,
                      accelerate=accelerate, brake=brake)

    def test_holding_brake_from_standstill_reverses_with_a_limit(self):
        kart = Kart(name="Você", distance=100.0, speed=0.0, is_player=True)
        self.hold(kart, 2.0, brake=True)
        self.assertLess(kart.speed, 0.0)       # engatou a ré
        self.assertLess(kart.distance, 100.0)  # andou para trás

        # Segurando o freio, a velocidade negativa satura num limite
        # (bem abaixo da velocidade máxima para a frente) em vez de
        # crescer sem parar, e o kart continua andando para trás.
        self.hold(kart, 4.0, brake=True)
        speed_at_6s = kart.speed
        distance_at_6s = kart.distance
        self.hold(kart, 6.0, brake=True)
        self.assertLess(kart.speed, 0.0)
        self.assertGreater(kart.speed, -MAX_SPEED)
        self.assertAlmostEqual(kart.speed, speed_at_6s, delta=0.5)
        self.assertLess(kart.distance, distance_at_6s)

    def test_holding_brake_from_speed_crosses_into_reverse(self):
        kart = Kart(name="Você", distance=200.0, speed=15.0, is_player=True)
        self.hold(kart, 0.25, brake=True)
        self.assertLess(kart.speed, 15.0)  # primeiro freia
        self.assertGreater(kart.speed, 0.0)
        self.hold(kart, 3.0, brake=True)   # segurando, passa do zero
        self.assertLess(kart.speed, 0.0)

    def test_accelerating_exits_reverse_and_goes_forward(self):
        kart = Kart(name="Você", distance=100.0, speed=0.0, is_player=True)
        self.hold(kart, 2.0, brake=True)
        self.assertLess(kart.speed, 0.0)
        lowest_distance = kart.distance

        # Acelerando, a velocidade sobe, cruza o zero e o kart volta a
        # andar para a frente, recuperando a distância perdida na ré.
        speeds = []
        for _ in range(int(round(5.0 / DT))):
            step_kart(kart, self.track, DT, steer=0.0,
                      accelerate=True, brake=False)
            speeds.append(kart.speed)
            lowest_distance = min(lowest_distance, kart.distance)
        self.assertTrue(any(speed > 0.0 for speed in speeds))
        self.assertGreater(kart.speed, 5.0)
        self.assertGreater(kart.distance, lowest_distance)
        self.assertGreater(kart.distance, 100.0)

    def test_offline_race_still_finishes_after_reversing(self):
        race = Race(get_tracks()[0], difficulty="facil", laps=1,
                    num_opponents=3, seed=7)
        for _ in range(3):  # contagem regressiva (3 s)
            race.update(1.0, accelerate=True)
        self.assertEqual(race.state, "racing")

        # Ré logo na largada, segurando o freio parado...
        for _ in range(int(round(1.0 / DT))):
            race.update(DT, brake=True)
        self.assertLess(race.player.speed, 0.0)

        # ...e depois acelera até o fim: a corrida offline termina,
        # com o evento de chegada uma única vez.
        finished_events = 0
        steps = 0
        while race.state != "finished" and steps < 20000:
            player = race.player
            curve_ahead = race.track.curve_at(player.distance + 30.0)
            steer = 0.6 * curve_ahead * (player.speed / MAX_SPEED) \
                - 1.2 * player.lateral
            steer = max(-1.0, min(1.0, steer))
            events = race.update(
                DT, steer=steer, accelerate=True, brake=False,
                use_item=player.item is not None and steps % 50 == 0,
            )
            finished_events += sum(
                1 for code, _ in events if code == "finished")
            steps += 1

        self.assertEqual(race.state, "finished")
        self.assertTrue(race.player.finished)
        self.assertEqual(finished_events, 1)


if __name__ == "__main__":
    unittest.main()
