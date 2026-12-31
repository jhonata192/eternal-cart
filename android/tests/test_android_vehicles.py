"""Etapa 5D no Android: veiculos carro/moto fieis ao desktop.

Cobre o fluxo offline pista -> veiculo -> dificuldade -> corrida
(voltar uma tela por vez), menu de veiculo abrindo focado no salvo,
deslize anunciando nome+resumo com preview do motor, deslize para
cima ouvindo a ficha completa (adaptacao Android da tecla I),
escolha salva e reaberta focada, item Veiculo nas Configuracoes
alternando e salvando, largada e status falando o veiculo, fisica
da ficha afetando velocidade maxima/desvio/freio/re/fora da pista
em simulacao, pelotao misto de 3 motos em 7 oponentes e o campo
``vehicle`` enviado na criacao/entrada da sala online.
"""

import os
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ANDROID = os.path.dirname(_HERE)
_ROOT = os.path.dirname(_ANDROID)
for _path in (_ANDROID, _ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)
_LOCAL_REPO = os.path.join(os.path.dirname(_ROOT), "repo")
if os.path.isdir(os.path.join(_LOCAL_REPO, "kart_acessivel")):
    sys.path.insert(0, _LOCAL_REPO)

from eternal_android.app_loop import AndroidApp  # noqa: E402
from eternal_android.gestures import Gesture, GestureRecognizer  # noqa: E402
from eternal_android.race_logic import status_text  # noqa: E402
from eternal_android.settings_android import AndroidSettings  # noqa: E402


class FakeSpeech:
    def __init__(self):
        self.spoken = []
        self.volume = None
        self.rate = None

    def speak(self, text, interrupt=False):
        self.spoken.append(text)
        return True

    def set_volume(self, volume):
        self.volume = volume

    def set_rate(self, rate):
        self.rate = rate


class FakeAudio:
    def __init__(self, settings):
        self.settings = settings
        self.played = []
        self.music = []

    def play(self, name, category="fx", pan=0.0, volume=1.0,
             allow_load=True):
        self.played.append((name, category))
        return True

    def play_music(self, name):
        self.music.append(name)
        return True

    def apply_volumes(self):
        pass

    def update_engine(self, ratio, lateral, opponent_gap=None,
                      opponent_lateral=0.0, opponents=None,
                      vehicle="carro"):
        self.engine = (ratio, opponents, vehicle)

    def curve_beep(self, pan, urgency=0.5):
        return True

    def stop_engine(self):
        pass

    def stop_beep(self):
        pass

    def stop_music(self):
        pass

    def shutdown(self):
        pass


def make_app(tmp, vehicle=None):
    speech = FakeSpeech()
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    if vehicle is not None:
        settings.vehicle = vehicle
        settings.save()
    audio = FakeAudio(settings)
    stages = []
    app = AndroidApp(speech, GestureRecognizer(), settings=settings,
                     audio=audio, on_stage=stages.append)
    app.start()
    speech.spoken.clear()
    audio.played.clear()
    return app, speech, settings, audio, stages


def goto(app, action):
    for _ in range(80):
        if app.menu.current is not None \
                and app.menu.current.action == action:
            return
        app.handle_gesture(Gesture.SWIPE_RIGHT)
    raise AssertionError(f"nao achei {action}")


def open_vehicle_menu(app):
    goto(app, "play_offline")
    app.handle_gesture(Gesture.DOUBLE_TAP)
    assert app.screen == "track", app.screen
    app.handle_gesture(Gesture.DOUBLE_TAP)
    assert app.screen == "vehicle", app.screen


def reload_settings(tmp):
    return AndroidSettings.load(os.path.join(tmp, "config.json"))


class FluxoVeiculoTest(unittest.TestCase):
    def test_menu_veiculo_entre_pista_e_dificuldade_e_voltas(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, _s, _a, _st = make_app(tmp)
            open_vehicle_menu(app)
            self.assertEqual([i.value for i in app.menu.items],
                             ["carro", "moto"])
            self.assertEqual(app.menu.title, "Escolha o veículo")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "difficulty")
            # Voltar uma tela por vez: dificuldade -> veiculo ->
            # pista -> principal.
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "vehicle")
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "track")
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            self.assertTrue(app.running)

    def test_abre_focado_no_salvo_anuncia_nome_resumo_e_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, audio, _st = make_app(tmp, vehicle="moto")
            open_vehicle_menu(app)
            self.assertEqual(app.menu.current.value, "moto")
            opening = speech.spoken[-1]
            self.assertIn("Moto Vento Falcão", opening)
            self.assertIn("Rápida e ágil, mas frágil", opening)
            self.assertIn("veículo salvo", opening)
            self.assertIn("deslize para cima", opening.lower())
            self.assertIn(("engine_high", "race"), audio.played)
            # Deslize navega anunciando nome+resumo do outro veiculo.
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            self.assertEqual(app.menu.current.value, "carro")
            self.assertIn("Carro Lume Kart S", speech.spoken[-1])
            self.assertIn("Estável e resistente", speech.spoken[-1])
            self.assertIn(("engine_mid", "race"), audio.played)
            # Refoco na moto: nome, salvo e como ouvir a ficha.
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            self.assertEqual(app.menu.current.value, "moto")
            self.assertIn("veículo salvo", speech.spoken[-1])
            self.assertIn("ficha completa", speech.spoken[-1])

    def test_deslize_para_cima_ouve_ficha_completa(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a, _st = make_app(tmp)
            open_vehicle_menu(app)
            app.handle_gesture(Gesture.SWIPE_UP)  # carro focado
            ficha = speech.spoken[-1]
            self.assertIn("Carro Lume Kart S", ficha)
            self.assertIn("158 quilômetros por hora", ficha)
            self.assertIn("Pontos fortes", ficha)
            self.assertIn("Pontos fracos", ficha)
            self.assertEqual(app.screen, "vehicle")  # nao escolhe
            app.handle_gesture(Gesture.SWIPE_RIGHT)  # moto
            app.handle_gesture(Gesture.SWIPE_UP)
            ficha = speech.spoken[-1]
            self.assertIn("Moto Vento Falcão", ficha)
            self.assertIn("162 quilômetros por hora", ficha)
            self.assertIn("especialista", ficha)
            self.assertEqual(app.screen, "vehicle")

    def test_escolha_salva_e_reabre_focada(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, settings, _a, _st = make_app(tmp)
            open_vehicle_menu(app)
            app.handle_gesture(Gesture.SWIPE_RIGHT)  # moto
            app.handle_gesture(Gesture.DOUBLE_TAP)   # escolhe e salva
            self.assertEqual(app.screen, "difficulty")
            self.assertEqual(settings.vehicle, "moto")
            self.assertEqual(reload_settings(tmp).vehicle, "moto")
            # Nova sessao: menu abre focado na moto salva.
            app2, speech2, _s2, _a2, _st2 = make_app(tmp)
            open_vehicle_menu(app2)
            self.assertEqual(app2.menu.current.value, "moto")
            self.assertIn("veículo salvo", speech2.spoken[-1])

    def test_settings_lixo_degrada_para_carro(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = AndroidSettings.from_dict(
                {"vehicle": "foguete"},
                path=os.path.join(tmp, "config.json"))
            self.assertEqual(settings.vehicle, "carro")
            settings = AndroidSettings.from_dict({"vehicle": "MOTO"})
            self.assertEqual(settings.vehicle, "moto")


class ConfiguracoesVeiculoTest(unittest.TestCase):
    def test_item_veiculo_alterna_e_salva(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a, _st = make_app(tmp)
            goto(app, "settings")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "settings")
            goto(app, "settings_vehicle")
            self.assertIn("Veículo: Carro Lume Kart S",
                          app.menu.current.label)
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.vehicle, "moto")
            self.assertIn("Veículo: Moto Vento Falcão",
                          speech.spoken[-1])
            self.assertEqual(reload_settings(tmp).vehicle, "moto")
            # Deslize para cima tambem alterna (volta ao carro).
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.vehicle, "carro")
            self.assertIn("Veículo: Carro Lume Kart S",
                          speech.spoken[-1])
            self.assertEqual(reload_settings(tmp).vehicle, "carro")
            self.assertEqual(app.selected_vehicle, "carro")


class LargadaStatusPelotaoTest(unittest.TestCase):
    def _start_moto_race(self, tmp):
        app, speech, settings, audio, stages = make_app(
            tmp, vehicle="moto")
        open_vehicle_menu(app)
        app.handle_gesture(Gesture.DOUBLE_TAP)  # moto salva
        goto(app, "difficulty")
        while app.menu.current.value != "dificil":
            app.handle_gesture(Gesture.SWIPE_RIGHT)
        speech.spoken.clear()
        app.handle_gesture(Gesture.DOUBLE_TAP)  # largada
        self.assertEqual(app.screen, "race")
        return app, speech, settings, audio, stages

    def test_largada_anuncia_veiculo_e_dificuldade(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a, stages = self._start_moto_race(tmp)
            start = speech.spoken[0]
            self.assertIn("Moto Vento Falcão", start)
            self.assertIn("dificuldade dificil", start)
            self.assertIn("3 de moto e 4 de carro", start)
            self.assertEqual(app.race.player.vehicle, "moto")
            # Log nomeia o veiculo de cada oponente.
            log = "\n".join(stages)
            self.assertEqual(log.count("(moto)"), 3)
            self.assertEqual(log.count("(carro)"), 4)

    def test_status_fala_veiculo(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a, _st = self._start_moto_race(tmp)
            text = status_text(app.race)
            self.assertIn("Você está de Moto Vento Falcão", text)
            app._speak_status()
            self.assertIn("Moto Vento Falcão", speech.spoken[-1])

    def test_pelotao_tres_motos_em_sete(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, _s, _a, _st = self._start_moto_race(tmp)
            opponents = app.race.opponents
            self.assertEqual(len(opponents), 7)
            motos = [k for k in opponents if k.vehicle == "moto"]
            carros = [k for k in opponents if k.vehicle == "carro"]
            self.assertEqual(len(motos), 3)
            self.assertEqual(len(carros), 4)
            # Parametros de IA da ficha: moto de IA tem teto/ritmo
            # proprios, diferentes do carro.
            self.assertGreater(motos[0].spec.max_speed,
                               carros[0].spec.max_speed)
            self.assertLess(motos[0].spec.ai_pace_factor,
                            carros[0].spec.ai_pace_factor)


class FisicaVeiculoTest(unittest.TestCase):
    """Simulacao reta limpa com step_kart do nucleo atualizado."""

    def _sim(self, vehicle, setup, steer=0.0, accelerate=True,
             brake=False, seconds=10.0):
        from kart_acessivel.race import Kart, step_kart
        from kart_acessivel.track import Segment, Track

        track = Track(name="Reta", description="reta",
                      segments=[Segment(length=100000, curve=0.0)])
        kart = Kart(name="Teste", vehicle=vehicle)
        setup(kart)
        top = 0.0
        for _ in range(int(60 * seconds)):
            step_kart(kart, track, 1.0 / 60.0, steer, accelerate,
                      brake)
            top = max(top, kart.speed)
        return kart, top

    def test_moto_mais_rapida_e_desvia_mais_que_carro(self):
        _k, top_carro = self._sim("carro", lambda k: None, seconds=30)
        _k, top_moto = self._sim("moto", lambda k: None, seconds=30)
        self.assertAlmostEqual(top_carro, 44.0, places=1)
        self.assertAlmostEqual(top_moto, 45.1, places=1)
        self.assertGreater(top_moto, top_carro)
        carro, _ = self._sim(
            "carro", lambda k: setattr(k, "speed", 30.0),
            steer=1.0, seconds=0.5)
        moto, _ = self._sim(
            "moto", lambda k: setattr(k, "speed", 30.0),
            steer=1.0, seconds=0.5)
        # Desvio 1,35x da ficha: lateral bem maior no mesmo tempo.
        self.assertGreater(moto.lateral, carro.lateral * 1.2)

    def test_freio_re_e_fora_da_pista_da_ficha(self):
        carro, _ = self._sim(
            "carro", lambda k: setattr(k, "speed", 40.0),
            accelerate=False, brake=True, seconds=0.5)
        moto, _ = self._sim(
            "moto", lambda k: setattr(k, "speed", 40.0),
            accelerate=False, brake=True, seconds=0.5)
        self.assertLess(moto.speed, carro.speed)  # freio 31 > 28

        def parado(kart):
            kart.distance = 100.0

        carro, _ = self._sim("carro", parado, accelerate=False,
                             brake=True, seconds=4)
        moto, _ = self._sim("moto", parado, accelerate=False,
                            brake=True, seconds=4)
        self.assertAlmostEqual(carro.speed, -8.0, places=1)
        self.assertAlmostEqual(moto.speed, -5.0, places=1)

        def fora(kart):
            kart.speed = 30.0
            kart.lateral = 1.5

        carro, _ = self._sim("carro", fora, seconds=6)
        moto, _ = self._sim("moto", fora, seconds=6)
        self.assertAlmostEqual(carro.speed, 14.0, delta=0.2)
        self.assertAlmostEqual(moto.speed, 9.5, delta=0.2)


class OnlineVeiculoTest(unittest.TestCase):
    def test_criar_e_entrar_enviam_vehicle(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, settings, _a, _st = make_app(tmp, vehicle="moto")
            settings.server_address = "192.0.2.10"
            calls = {}

            class FakeNet:
                room_code = "ABCD"
                is_host = True
                player_id = 1
                room = {"players": []}

                def create_room(self, name, **kwargs):
                    calls["create"] = (name, kwargs)

                def join_room(self, code, name, **kwargs):
                    calls["join"] = (code, name, kwargs)

                def poll(self):
                    return []

            app._connect_net = lambda: FakeNet()
            app._create_room()
            self.assertEqual(calls["create"][1]["vehicle"], "moto")
            app._join_room("ABCD")
            self.assertEqual(calls["join"][2]["vehicle"], "moto")

    def test_net_client_monta_campo_vehicle(self):
        from kart_acessivel.net_client import NetClient

        client = NetClient.__new__(NetClient)
        sent = []
        client._send = lambda message, **kw: sent.append(message)
        client._clean_name = lambda name: name
        client.create_room("Juan", track_index=0, difficulty="normal",
                           laps=2, vehicle="moto")
        client.join_room("ABCD", "Juan", vehicle="moto")
        client.join_room("ABCD", "Juan", vehicle="lixo")
        self.assertEqual(sent[0]["vehicle"], "moto")
        self.assertEqual(sent[1]["vehicle"], "moto")
        self.assertEqual(sent[2]["vehicle"], "carro")


if __name__ == "__main__":
    unittest.main()
