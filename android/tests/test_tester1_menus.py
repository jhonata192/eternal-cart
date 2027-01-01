"""Testador 1: menus e telas do Eternal Cart Android.

Cobre o que os testes existentes nao provavam pagina a pagina /
item a item: menu principal por gestos (e por toques reais) sem
fechar, offline com escolha de pista/veiculo/dificuldade e voltas, online
sem servidor (criar E entrar) falando o motivo e voltando, tutorial
e tutorial detalhado inteiros, configuracoes com os 4 volumes
separados anunciando/persistindo, velocidade da fala, sensibilidade
e zona morta, limites, e Sair encerrando.

Os 3 defeitos encontrados (codigo de sala invalido, acessibilidade
que prendia no silencio e deslize para cima nas configuracoes)
foram corrigidos em 29/12 e os testes deles agora passam sem
marcador, reforcados com o caminho de volta falado.
"""

import os
import re
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ANDROID = os.path.dirname(_HERE)
_ROOT = os.path.dirname(_ANDROID)
for _path in (_ANDROID, _ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)
# Layout local dividido (source/android + repo/kart_acessivel lado a
# lado); no repositorio normal kart_acessivel ja esta em _ROOT e este
# candidato simplesmente nao existe.
_LOCAL_REPO = os.path.join(os.path.dirname(_ROOT), "repo")
if os.path.isdir(os.path.join(_LOCAL_REPO, "kart_acessivel")):
    sys.path.insert(0, _LOCAL_REPO)

from eternal_android.app_loop import AndroidApp  # noqa: E402
from eternal_android.gestures import (  # noqa: E402
    Gesture,
    GestureRecognizer,
    TouchEvent,
)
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
    """Registra o que o app pede; volumes lidos das settings reais."""

    def __init__(self, settings):
        self.settings = settings
        self.played = []
        self.music = []
        self.applied_volumes = []
        self.shutdown_called = False

    def play(self, name, category="fx", pan=0.0, volume=1.0,
             allow_load=True):
        self.played.append((name, category))
        return True

    def play_music(self, name):
        self.music.append(name)
        return True

    def apply_volumes(self):
        s = self.settings
        self.applied_volumes.append(
            (s.voice_volume, s.fx_volume, s.music_volume,
             s.race_volume))

    def stop_engine(self):
        pass

    def stop_beep(self):
        pass

    def stop_music(self):
        pass

    def shutdown(self):
        self.shutdown_called = True


def make_app(tmp):
    speech = FakeSpeech()
    settings = AndroidSettings.load(os.path.join(tmp, "config.json"))
    audio = FakeAudio(settings)
    app = AndroidApp(speech, GestureRecognizer(), settings=settings,
                     audio=audio)
    app.start()
    speech.spoken.clear()
    return app, speech, settings, audio


def goto(app, action):
    for _ in range(80):
        if app.menu.current is not None \
                and app.menu.current.action == action:
            return
        app.handle_gesture(Gesture.SWIPE_RIGHT)
    raise AssertionError(
        f"nao achei {action}; estou em "
        f"{getattr(app.menu.current, 'action', None)}")


def reload_settings(tmp):
    return AndroidSettings.load(os.path.join(tmp, "config.json"))


class MenuPrincipalTest(unittest.TestCase):
    def test_itens_e_anuncio_inicial(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            self.assertEqual(app.screen, "main")
            self.assertTrue(app.running)
            self.assertEqual(
                [i.action for i in app.menu.items],
                ["play_offline", "play_online", "tutorial",
                 "tutorial_detalhado", "settings", "quit"])

    def test_deslizes_circulares_anunciando_sem_fechar(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            app.handle_gesture(Gesture.SWIPE_LEFT)  # circular p/ tras
            self.assertEqual(app.menu.current.action, "quit")
            self.assertIn("Item 6 de 6: Sair", speech.spoken[-1])
            app.handle_gesture(Gesture.SWIPE_RIGHT)  # circular p/ frente
            self.assertEqual(app.menu.current.action, "play_offline")
            for _ in range(6):
                app.handle_gesture(Gesture.SWIPE_RIGHT)
                self.assertTrue(app.running)
                self.assertEqual(app.screen, "main")
            self.assertEqual(app.menu.current.action, "play_offline")

    def test_deslize_cima_repete_e_baixo_no_principal_nao_fecha(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            speech.spoken.clear()
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(app.menu.current.action, "play_online")
            self.assertIn("Jogar online", speech.spoken[-1])
            speech.spoken.clear()
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            self.assertTrue(app.running)
            self.assertTrue(any("menu principal" in t
                                for t in speech.spoken))

    def test_gestos_inertes_nao_movem_nem_fecham(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            for gesture in (Gesture.TAP, Gesture.CANCELLED,
                            Gesture.TOUCH_DOWN, Gesture.TOUCH_UP,
                            Gesture.SECOND_TOUCH_DOWN,
                            Gesture.SECOND_TOUCH_UP):
                speech.spoken.clear()
                app.handle_gesture(gesture)
                self.assertEqual(app.menu.current.action, "play_offline",
                                 gesture)
                self.assertEqual(app.screen, "main", gesture)
                self.assertTrue(app.running, gesture)
                self.assertEqual(speech.spoken, [], gesture)

    def test_toques_reais_navegam_entram_e_cancelam(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)

            def touch(x0, y0, x1, y1, t0, dur=0.15):
                app.handle_touch(TouchEvent("down", x0, y0, t0, 1))
                app.handle_touch(TouchEvent("up", x1, y1, t0 + dur, 1))

            touch(100, 100, 220, 100, 0.0)      # deslize direita
            self.assertEqual(app.menu.current.action, "play_online")
            touch(220, 100, 100, 100, 1.0)      # deslize esquerda
            self.assertEqual(app.menu.current.action, "play_offline")
            touch(100, 100, 100, 240, 2.0)      # arrastar p/ baixo
            self.assertEqual((app.screen, app.running), ("main", True))
            touch(100, 240, 100, 100, 3.0)      # deslize cima: repete
            self.assertIn("Jogar offline", speech.spoken[-1])
            touch(100, 100, 102, 100, 4.0, 0.08)   # um toque: nada
            self.assertEqual(app.screen, "main")
            touch(100, 100, 102, 100, 4.20, 0.08)  # segundo: entra
            self.assertEqual(app.screen, "track")
            app.handle_touch(TouchEvent("down", 100, 100, 5.0, 1))
            app.handle_touch(TouchEvent("cancel", 100, 100, 5.1, 1))
            self.assertEqual((app.screen, app.running), ("track", True))


class OfflineTest(unittest.TestCase):
    def test_escolha_pista_e_dificuldade_persiste_e_corre(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            goto(app, "play_offline")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "track")
            self.assertEqual(len(app.menu.items), 3)
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            track_label = app.menu.current.label
            self.assertEqual(app.menu.current.value, 2)
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "vehicle")
            self.assertEqual([i.value for i in app.menu.items],
                             ["carro", "moto"])
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "difficulty")
            self.assertEqual([i.value for i in app.menu.items],
                             ["facil", "normal", "dificil"])
            goto(app, "difficulty")  # ja esta; garante item valido
            while app.menu.current.value != "dificil":
                app.handle_gesture(Gesture.SWIPE_RIGHT)
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "race")
            self.assertIsNotNone(app.race)
            self.assertEqual(app.selected_track, 2)
            self.assertEqual(app.selected_difficulty, "dificil")
            self.assertTrue(any(track_label in t
                                for t in speech.spoken))
            reloaded = reload_settings(tmp)
            self.assertEqual(reloaded.track_index, 2)
            self.assertEqual(reloaded.difficulty, "dificil")

    def test_voltas_pista_e_dificuldade(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, _s, _a = make_app(tmp)
            goto(app, "play_offline")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            app.handle_gesture(Gesture.SWIPE_RIGHT)  # pista 2
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "vehicle")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "difficulty")
            app.handle_gesture(Gesture.SWIPE_DOWN)   # volta p/ veiculo
            self.assertEqual(app.screen, "vehicle")
            app.handle_gesture(Gesture.SWIPE_DOWN)   # volta p/ pistas
            self.assertEqual(app.screen, "track")
            self.assertEqual(app.menu.current.value, 1)
            app.handle_gesture(Gesture.SWIPE_DOWN)   # volta p/ principal
            self.assertEqual(app.screen, "main")
            self.assertEqual(app.menu.current.action, "play_offline")
            self.assertTrue(app.running)


class OnlineSemServidorTest(unittest.TestCase):
    def _open_online(self, app):
        goto(app, "play_online")
        app.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertEqual(app.screen, "online")
        self.assertEqual([i.action for i in app.menu.items],
                         ["create_room", "join_room", "back"])

    def test_criar_e_entrar_falam_motivo_e_ficam_no_online(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            self.assertEqual(settings.server_address, "127.0.0.1")
            self._open_online(app)
            for action in ("create_room", "join_room"):
                goto(app, action)
                speech.spoken.clear()
                app.handle_gesture(Gesture.DOUBLE_TAP)
                self.assertEqual(app.screen, "online", action)
                self.assertTrue(app.running, action)
                joined = " ".join(speech.spoken)
                self.assertIn("servidor", joined, action)
                self.assertIn("127.0.0.1", joined, action)
                self.assertIn("Configurações", joined, action)
                # Reanuncia o item do menu online p/ continuar navegando.
                self.assertIn("Jogar online", speech.spoken[-1], action)

    def test_voltar_item_e_deslize_baixo(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, _s, _a = make_app(tmp)
            self._open_online(app)
            goto(app, "back")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "main")
            self.assertEqual(app.menu.current.action, "play_online")
            self._open_online(app)
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            self.assertTrue(app.running)

    def test_defeito_codigo_invalido_volta_ao_menu_online_de_verdade(self):
        # Corrigido 29/12: confirmar codigo invalido restaura o
        # menu online de verdade (antes ficava o menu das letras).
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            settings.server_address = "192.0.2.10"
            settings.save()
            self._open_online(app)
            goto(app, "join_room")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "text_entry")
            goto(app, "confirm")
            app.handle_gesture(Gesture.DOUBLE_TAP)  # codigo vazio
            self.assertEqual(app.screen, "online")
            self.assertEqual([i.action for i in app.menu.items],
                             ["create_room", "join_room", "back"])
            self.assertTrue(any("4 letras" in x for x in speech.spoken))
            # Navega no menu online restaurado e volta ao principal.
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            self.assertEqual(app.menu.current.action, "join_room")
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            self.assertEqual(app.menu.current.action, "play_online")


class TutorialTest(unittest.TestCase):
    def _traverse(self, action, title, min_pages):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, _a = make_app(tmp)
            goto(app, action)
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "tutorial")
            self.assertEqual(app.tutorial_title, title)
            total = len(app.tutorial_pages)
            self.assertGreaterEqual(total, min_pages)
            # Esquerda na primeira pagina fica e reanuncia.
            speech.spoken.clear()
            app.handle_gesture(Gesture.SWIPE_LEFT)
            self.assertEqual(app.tutorial_index, 0)
            self.assertIn(f"página 1 de {total}", speech.spoken[-1])
            # Cima repete a pagina atual.
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(app.tutorial_index, 0)
            self.assertIn(f"página 1 de {total}", speech.spoken[-1])
            # Pagina a pagina ate o fim, anunciando X de N.
            for index in range(total):
                self.assertEqual(app.tutorial_index, index)
                self.assertTrue(
                    any(f"página {index + 1} de {total}" in t
                        for t in speech.spoken),
                    f"pagina {index + 1} nao anunciada")
                app.handle_gesture(Gesture.SWIPE_RIGHT)
            self.assertEqual(app.screen, "main")
            self.assertEqual(app.menu.current.action, action)
            self.assertTrue(any("Fim do tutorial" in t
                                for t in speech.spoken))
            self.assertTrue(app.running)

    def test_tutorial_pagina_a_pagina(self):
        self._traverse("tutorial", "Tutorial", 6)

    def test_tutorial_detalhado_pagina_a_pagina(self):
        self._traverse("tutorial_detalhado", "Tutorial detalhado", 13)

    def test_sair_no_meio_e_reabrir_do_comeco(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, _s, _a = make_app(tmp)
            goto(app, "tutorial")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            app.handle_gesture(Gesture.DOUBLE_TAP)  # duplo tambem avanca
            self.assertEqual(app.tutorial_index, 2)
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            goto(app, "tutorial")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.tutorial_index, 0)

    def test_tutorial_android_sem_comandos_de_teclado(self):
        # DEFEITO (29/12): as paginas sao o texto desktop sem troca:
        # tutorial 3/6 paginas e detalhado 9/13 falam seta/tecla/Tab/
        # Espaco/Shift no celular, contradizendo a intro por gestos.
        # app_loop._open_tutorial promete a troca no comentario e nao
        # faz. Esperado: nenhuma pagina falada ensina teclado.
        keyboard = re.compile(
            r"seta|tecla|\bTab\b|Espaço|Shift|Enter|\bEsc\b", re.I)
        for action in ("tutorial", "tutorial_detalhado"):
            with tempfile.TemporaryDirectory() as tmp:
                app, _sp, _s, _a = make_app(tmp)
                goto(app, action)
                app.handle_gesture(Gesture.DOUBLE_TAP)
                offenders = [i + 1 for i, page
                             in enumerate(app.tutorial_pages)
                             if keyboard.search(page)]
                self.assertEqual(offenders, [], action)


class ConfiguracoesTest(unittest.TestCase):
    def _open_settings(self, app):
        goto(app, "settings")
        app.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertEqual(app.screen, "settings")

    def test_itens_completos(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, _s, _a = make_app(tmp)
            self._open_settings(app)
            actions = [i.action for i in app.menu.items]
            for expected in (
                    "settings_accessibility", "settings_voice_volume",
                    "settings_fx_volume", "settings_guidance_volume",
                    "settings_music_volume",
                    "settings_race_volume", "settings_speech_rate",
                    "settings_laps", "settings_difficulty",
                    "settings_tilt_max", "settings_tilt_deadzone",
                    "settings_player_name", "settings_server_address",
                    "settings_server_port", "settings_back"):
                self.assertIn(expected, actions)

    def test_cinco_volumes_separados_anunciam_e_persistem(self):
        cases = [
            ("settings_voice_volume", "voice_volume", "Volume da fala"),
            ("settings_fx_volume", "fx_volume", "Volume dos efeitos"),
            ("settings_guidance_volume", "guidance_volume",
             "Volume da orientação"),
            ("settings_music_volume", "music_volume",
             "Volume da música"),
            ("settings_race_volume", "race_volume",
             "Volume da corrida"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, audio = make_app(tmp)
            self._open_settings(app)
            for action, attr, label in cases:
                goto(app, action)
                others_before = {
                    a: getattr(settings, a) for _x, a, _l in cases
                    if a != attr}
                start = round(getattr(settings, attr) * 10) / 10.0
                speech.spoken.clear()
                app.handle_gesture(Gesture.DOUBLE_TAP)  # +10%
                raised = round(min(1.0, start + 0.1) * 10) / 10.0
                self.assertAlmostEqual(getattr(settings, attr), raised,
                                       msg=action)
                self.assertIn(
                    f"{label}: {round(raised * 100)} por cento",
                    speech.spoken[-1], action)
                # Independencia: mexer num nao mexe nos outros.
                for other, value in others_before.items():
                    self.assertAlmostEqual(getattr(settings, other),
                                           value, msg=f"{action}/{other}")
                app.handle_gesture(Gesture.SWIPE_UP)    # -10%
                app.handle_gesture(Gesture.SWIPE_UP)    # -10%
                lowered = round(max(0.0, raised - 0.2) * 10) / 10.0
                self.assertAlmostEqual(getattr(settings, attr), lowered,
                                       msg=action)
                self.assertIn(
                    f"{label}: {round(lowered * 100)} por cento",
                    speech.spoken[-1], action)
                # Persistiu no arquivo a cada ajuste.
                self.assertAlmostEqual(
                    getattr(reload_settings(tmp), attr), lowered,
                    msg=action)
            # Volume da fala aplicado na voz; demais reaplicados no audio.
            self.assertAlmostEqual(speech.volume, settings.voice_volume)
            self.assertTrue(audio.applied_volumes)
            self.assertAlmostEqual(audio.applied_volumes[-1][3],
                                   settings.race_volume)

    def test_velocidade_da_fala_anuncia_aplica_e_persiste(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            self._open_settings(app)
            goto(app, "settings_speech_rate")
            before = settings.speech_rate
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.speech_rate, before + 20)
            self.assertEqual(speech.rate, before + 20)
            self.assertIn(f"Velocidade da fala: {before + 20}",
                          speech.spoken[-1])
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.speech_rate, before)
            self.assertEqual(speech.rate, before)
            self.assertEqual(reload_settings(tmp).speech_rate, before)

    def test_sensibilidade_e_zona_morta_anunciam_e_persistem(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            self._open_settings(app)
            goto(app, "settings_tilt_max")
            before = settings.tilt_max_degrees
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.tilt_max_degrees, before + 2)
            self.assertIn(
                f"Sensibilidade da inclinação: {int(before + 2)} graus",
                speech.spoken[-1])
            app.handle_gesture(Gesture.SWIPE_UP)
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.tilt_max_degrees, before - 2)
            goto(app, "settings_tilt_deadzone")
            dead = settings.tilt_deadzone_degrees
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.tilt_deadzone_degrees, dead + 1)
            self.assertIn(
                f"Zona morta da inclinação: {int(dead + 1)} graus",
                speech.spoken[-1])
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.tilt_deadzone_degrees, dead)
            reloaded = reload_settings(tmp)
            self.assertEqual(reloaded.tilt_max_degrees, before - 2)
            self.assertEqual(reloaded.tilt_deadzone_degrees, dead)

    def test_limites_nao_estouram(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            settings.voice_volume = 1.0
            settings.fx_volume = 0.0
            settings.speech_rate = 400
            settings.tilt_max_degrees = 45.0
            settings.tilt_deadzone_degrees = 0.0
            settings.save()
            self._open_settings(app)
            goto(app, "settings_voice_volume")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.voice_volume, 1.0)
            self.assertIn("100 por cento", speech.spoken[-1])
            goto(app, "settings_fx_volume")
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.fx_volume, 0.0)
            self.assertIn("0 por cento", speech.spoken[-1])
            goto(app, "settings_speech_rate")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.speech_rate, 400)
            goto(app, "settings_tilt_max")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.tilt_max_degrees, 45.0)
            goto(app, "settings_tilt_deadzone")
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.tilt_deadzone_degrees, 0.0)

    def test_voltar_item_e_deslize_baixo_salvando(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, settings, _a = make_app(tmp)
            self._open_settings(app)
            goto(app, "settings_laps")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(settings.laps, 3)
            goto(app, "settings_back")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertEqual(app.screen, "main")
            self.assertEqual(app.menu.current.action, "settings")
            self.assertEqual(reload_settings(tmp).laps, 3)
            self._open_settings(app)
            app.handle_gesture(Gesture.SWIPE_DOWN)
            self.assertEqual(app.screen, "main")
            self.assertTrue(app.running)

    def test_defeito_desligar_acessibilidade_nao_prende_no_silencio(self):
        # Corrigido 29/12: desligar confirma falando, os menus
        # continuam falados (caminho de volta) e so os anuncios da
        # corrida silenciam.
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, settings, _a = make_app(tmp)
            self._open_settings(app)
            goto(app, "settings_accessibility")
            speech.spoken.clear()
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertFalse(settings.accessibility_enabled)
            self.assertTrue(any("desativada" in x and "religar" in x
                                for x in speech.spoken),
                            speech.spoken)
            speech.spoken.clear()
            app.handle_gesture(Gesture.SWIPE_RIGHT)
            self.assertTrue(speech.spoken,
                            "navegacao muda apos desligar acessibilidade")
            # Volta ao item e religa pelo caminho falado.
            goto(app, "settings_accessibility")
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertTrue(settings.accessibility_enabled)
            self.assertTrue(any("ativada" in x for x in speech.spoken))

    def test_defeito_deslize_cima_nao_alterna_nem_abre_editor(self):
        # Corrigido 29/12: deslize para cima so diminui/volta; nao
        # alterna liga/desliga nem abre editor de letras.
        with tempfile.TemporaryDirectory() as tmp:
            app, _sp, settings, _a = make_app(tmp)
            self._open_settings(app)
            goto(app, "settings_accessibility")
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertTrue(settings.accessibility_enabled)
            goto(app, "settings_player_name")
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(app.screen, "settings")
            goto(app, "settings_server_address")
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(app.screen, "settings")
            for action, attr in (
                    ("settings_large_font", "large_font"),
                    ("settings_high_contrast", "high_contrast"),
                    ("settings_reduce_motion", "reduce_motion")):
                goto(app, action)
                before = getattr(settings, attr)
                app.handle_gesture(Gesture.SWIPE_UP)
                self.assertEqual(getattr(settings, attr), before, action)
                self.assertEqual(app.screen, "settings", action)
            # E diminuir de verdade continua diminuindo.
            goto(app, "settings_laps")
            laps = settings.laps
            app.handle_gesture(Gesture.SWIPE_UP)
            self.assertEqual(settings.laps, max(1, laps - 1))


class SairTest(unittest.TestCase):
    def test_sair_fala_encerra_e_desliga_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, speech, _s, audio = make_app(tmp)
            goto(app, "quit")
            speech.spoken.clear()
            app.handle_gesture(Gesture.DOUBLE_TAP)
            self.assertFalse(app.running)
            self.assertIn("Saindo do Eternal Cart.", speech.spoken)
            self.assertTrue(audio.shutdown_called)


if __name__ == "__main__":
    unittest.main()
