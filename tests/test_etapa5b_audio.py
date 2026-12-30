"""Etapa 5B -- audio/curvas/poderes/fim de corrida (teste do Juan).

Pontos cobertos (28/12/2026), sem cliente online:

1) curva completa com sinal sonoro claro (curve_end em toda
   saida, sem depender da voz nem de reta longa a frente);
2) motores de oponentes mais baixos, com hierarquia por posto
   (orientacao > jogador > oponente perto > demais > musica);
4) beep continuo direcional dentro da curva (curve_hold do lado
   dela), com correcao/anuncio tendo precedencia; Prism continua
   o primeiro backend de fala (sem trocar de biblioteca);
5) ping de poder brilhante/audivel e som proprio de alinhamento
   com a caixa (item_aligned, centrado e mais agudo);
6) fim de corrida para motores/loops e a musica principal volta
   ao menu (guarda de resultado/pausa nao absorve a transicao
   explicita; update depois do evento finished nao religa motor).
"""

import math
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from kart_acessivel import audio  # noqa: E402
from kart_acessivel.audio import (  # noqa: E402
    SOUND_DESCRIPTIONS, SOUND_FILES, SOUND_PRIORITY,
    SOUND_SEMANTIC_MAP, SOUND_TARGET_RMS_DB, SoundBank,
    positional_gain, positional_level)
from kart_acessivel.game import Game, ST_FINISHED, ST_RACE  # noqa: E402


def _headless_bank():
    with mock.patch.dict(sys.modules, {"pygame": None}):
        return SoundBank(volume=1.0)


def _guidance_game():
    game = object.__new__(Game)
    game.played = []
    game.spoken = []
    game.play = lambda name, **kw: game.played.append((name, kw))
    game.speak = lambda text, **kw: game.spoken.append(text)
    game.speak_throttled = lambda key, text, *a, **kw: \
        game.spoken.append(text)
    game._was_offroad = False
    game._offroad_beep_last = 0.0
    game._last_offroad_speech = 0.0
    game._was_in_curve = False
    game._curve_beep_last = 0.0
    game._curve_beep_side = 0
    game._curve_hold_last = 0.0
    game._curve_hold_side = 0
    game._in_curve_since = None
    game._curve_end_last = 0.0
    return game


def _view(speed=30.0, lateral=0.0):
    return {"race_state": "racing", "lateral": lateral,
            "speed": speed, "track": None, "distance": 0.0}


class CurveHoldTest(unittest.TestCase):
    """Ponto 4: beep continuo direcional durante a curva."""

    def test_hold_pulses_on_curve_side_while_in_curve(self):
        game = _guidance_game()
        game._cue_state = lambda view: {
            "beep_interval": None, "in_curve": True,
            "current_curve": -0.65, "curve": -0.65,
            "distance": 0.0, "guidance_announcing": False}
        for now in (100.0, 100.35, 100.70, 101.40, 102.10):
            game._update_guidance_audio(_view(), now)
        holds = [kw for name, kw in game.played
                 if name == "curve_hold"]
        # Entrada + ritmo de 0,70 s (fora da faixa da correcao,
        # 0,34-0,55 s), sem bip no meio do intervalo.
        self.assertEqual(len(holds), 4)
        for kw in holds:
            self.assertLess(kw["pan"], -0.6)  # lado da curva
            # Volume de fundo, abaixo do pedido da correcao.
            self.assertGreater(kw["volume"], 0.6)
            self.assertLess(kw["volume"], 0.75)

    def test_correction_has_precedence_over_hold(self):
        game = _guidance_game()
        cue = {"beep_interval": 0.34, "in_curve": True,
               "current_curve": 0.8, "curve": 0.8, "distance": 0.0,
               "guidance_announcing": False, "guidance_side": -1,
               "guidance_magnitude": 0.9, "guidance_proximity": 1.0}
        game._cue_state = lambda view: cue
        game._update_guidance_audio(_view(), 100.0)
        self.assertEqual([n for n, _ in game.played], ["curve"])
        # Correcao feita: o pulso so volta no ritmo dele, 0,70 s
        # depois (sem bip dobrado correcao+pulso).
        cue = dict(cue, beep_interval=None)
        game._cue_state = lambda view: cue
        game._update_guidance_audio(_view(), 100.45)
        self.assertEqual([n for n, _ in game.played], ["curve"])
        game._update_guidance_audio(_view(), 100.70)
        self.assertEqual([n for n, _ in game.played],
                         ["curve", "curve_hold"])
        # Pulso do lado da curva (direita), correcao era p/ esquerda.
        self.assertGreater(game.played[-1][1]["pan"], 0.6)

    def test_hold_silent_on_straight_and_stopped(self):
        game = _guidance_game()
        game._cue_state = lambda view: {
            "beep_interval": None, "in_curve": False,
            "current_curve": 0.0, "curve": 0.0, "distance": 200.0,
            "guidance_announcing": False}
        game._update_guidance_audio(_view(), 100.0)
        game._cue_state = lambda view: {
            "beep_interval": None, "in_curve": True,
            "current_curve": 0.8, "curve": 0.8, "distance": 0.0,
            "guidance_announcing": False}
        game._update_guidance_audio(_view(speed=0.0), 101.0)
        self.assertEqual(game.played, [])


class CurveCompleteTest(unittest.TestCase):
    """Ponto 1: sinal sonoro claro de curva completa."""

    def _run(self, game, cue, now):
        game._cue_state = lambda view: cue
        game._update_guidance_audio(_view(), now)

    def test_curve_end_even_with_next_curve_chained(self):
        game = _guidance_game()
        inside = {"beep_interval": None, "in_curve": True,
                  "current_curve": 0.7, "curve": 0.7,
                  "distance": 0.0, "guidance_announcing": False}
        self._run(game, inside, 100.0)
        self._run(game, inside, 101.5)
        game.played.clear()
        # Saiu, mas ja anuncia a proxima a 30 m: antes o fim
        # nunca soava; agora o pluck toca e a frase (falsa aqui)
        # e que nao sai.
        self._run(game, {"beep_interval": 0.80, "in_curve": False,
                         "current_curve": 0.1, "curve": -0.8,
                         "distance": 30.0,
                         "guidance_announcing": True,
                         "guidance_side": -1,
                         "guidance_magnitude": 0.8,
                         "guidance_proximity": 0.8}, 102.0)
        self.assertIn("curve_end", [n for n, _ in game.played])
        self.assertNotIn("Fim da curva, reta à frente.", game.spoken)

    def test_curve_end_anti_flicker_and_voice_on_straight(self):
        game = _guidance_game()
        inside = {"beep_interval": None, "in_curve": True,
                  "current_curve": 0.7, "curve": 0.7,
                  "distance": 0.0, "guidance_announcing": False}
        outside = {"beep_interval": None, "in_curve": False,
                   "current_curve": 0.0, "curve": 0.0,
                   "distance": 200.0, "guidance_announcing": False}
        self._run(game, inside, 100.0)
        self._run(game, outside, 100.3)  # flicker de borda
        self.assertNotIn("curve_end", [n for n, _ in game.played])
        self._run(game, inside, 101.0)
        self._run(game, outside, 103.0)
        self.assertIn("curve_end", [n for n, _ in game.played])
        self.assertIn("Fim da curva, reta à frente.", game.spoken)

    def test_curve_end_audible_target(self):
        # Antes -17,0 dB RMS (enterrado); agora acima da correcao.
        self.assertGreater(SOUND_TARGET_RMS_DB["curve_end"],
                           SOUND_TARGET_RMS_DB["curve"])
        self.assertGreater(SOUND_PRIORITY["curve_end"],
                           SOUND_PRIORITY["curve"])


class OpponentHierarchyTest(unittest.TestCase):
    """Ponto 2: oponentes mais baixos, hierarquia por posto."""

    def test_near_opponent_below_player_engine(self):
        bank = _headless_bank()
        bank._engine_running = True
        bank._engine_ratio = 1.0
        bank._engine_load = 0.0
        bank._engine_pan = 0.0
        player = max(bank._engine_levels_raw())
        _pan, gain = positional_gain(2.0, 0.9)
        entry = {"gain": gain, "pan": 0.9, "behind": False,
                 "rel_distance": 2.0, "ratio": 1.0}
        bank._positional_engines = {"opp": entry}
        opponent = max(bank._positional_levels_raw(entry))
        # Colado ao lado fica abaixo do jogador (antes o teto
        # de canal 0,70 punha o oponente acima do motor proprio
        # no canal forte).
        self.assertLess(opponent, player)

    def test_rank_share_orders_opponents(self):
        bank = _headless_bank()
        _pan, gain = positional_gain(35.0, 0.4)
        entries = []
        for index, extra in enumerate((0.0, 0.01, 0.02)):
            entry = {"gain": gain + extra, "pan": 0.4,
                     "behind": False, "rel_distance": 35.0,
                     "ratio": 1.0}
            entries.append(entry)
            bank._positional_engines = {
                str(i): e for i, e in enumerate(entries)}
        levels = [max(bank._positional_levels_raw(e))
                  for e in entries]
        # Mesmo ganho posicional: posto decide (2o e 3o abaixo).
        self.assertGreater(levels[2], levels[1])
        self.assertGreater(levels[1], levels[0])
        self.assertLess(levels[0], levels[2] * 0.92)

    def test_far_opponent_still_above_music_gain(self):
        # Longe nao some: nivel de canal a 60 m a frente segue
        # acima do ganho da cama musical de corrida.
        level = audio._positional_engine_level(
            positional_gain(60.0, 0.0)[1], False, 60.0)
        self.assertGreater(level, audio.MUSIC_GAIN["race"] * 0.6)


class ItemPingTest(unittest.TestCase):
    """Ponto 5: ping brilhante/audivel + alinhamento."""

    def _positional_game(self, box_lateral, ahead=40.0):
        game = object.__new__(Game)
        game.state = ST_RACE
        game.accessibility_enabled = True
        game.sounds = SimpleNamespace()
        game.played = []
        game.play_positional = lambda name, d, lat, **kw: \
            game.played.append((name, d, lat, kw))
        game.speak_throttled = lambda *a, **kw: None
        game._race_view = lambda: {
            "race_state": "racing", "distance": 1000.0,
            "lateral": 0.1, "item": None, "opponents": [],
            "pools": [], "speed": 30.0, "track": None}
        game._update_skid_audio = lambda view, now: None
        game._update_brake_warning = lambda view: None
        game._update_guidance_audio = lambda view, now: None
        game._cue_state = lambda view: {"next_item_box": {
            "index": 7, "distance": ahead,
            "lateral": box_lateral, "side": "centro"}}
        game._positional_prev = {}
        game._whoosh_last = 0.0
        game._whoosh_times = []
        game._whoosh_by_key = {}
        game._engine_keys_on = set()
        game._item_near_last = 0.0
        game._item_near_box = None
        game._item_ping_aligned = False
        game._online_i_finished = False
        return game

    def test_aligned_box_plays_aligned_sound_centered(self):
        game = self._positional_game(box_lateral=0.2)  # rel +0,1
        game._update_positional_audio()
        self.assertEqual(len(game.played), 1)
        name, _ahead, rel_lateral, kw = game.played[0]
        self.assertEqual(name, "item_aligned")
        # Centro exato, nao o pan residual da lateral pequena.
        self.assertEqual(rel_lateral, 0.0)
        self.assertEqual(kw["volume"], 1.0)

    def test_misaligned_box_plays_side_ping_full_volume(self):
        game = self._positional_game(box_lateral=-0.8, ahead=80.0)
        game._update_positional_audio()
        name, _ahead, rel_lateral, kw = game.played[0]
        self.assertEqual(name, "item_near")
        self.assertAlmostEqual(rel_lateral, -0.9)
        # Longe nao nasce mais a 0,75 (somava com a distancia).
        self.assertEqual(kw["volume"], 1.0)

    def test_aligned_brighter_higher_and_louder(self):
        self.assertGreater(SOUND_TARGET_RMS_DB["item_aligned"],
                           SOUND_TARGET_RMS_DB["item_near"])
        self.assertGreater(SOUND_TARGET_RMS_DB["item_near"], -12.9)
        self.assertGreater(audio._SOUND_PRESENCE_SHELF["item_aligned"],
                           audio._SOUND_PRESENCE_SHELF["item_near"])
        self.assertGreater(audio._PITCH_STEPS["item_aligned"][0], 1.15)
        for distance in (25.0, 55.0, 90.0):
            self.assertGreater(
                positional_level("item_aligned", distance, 0.0)[1],
                positional_level("item_near", distance, 0.0)[1])

    def test_ping_level_after_compression_audible_far(self):
        bank = _headless_bank()
        captured = {}
        bank.play = lambda name, pan=0.0, volume=1.0, **kw: \
            captured.update(name=name, volume=volume) or True
        bank.play_positional("item_near", 90.0, 0.4, volume=1.0)
        far = captured["volume"]
        bank.play_positional("item_aligned", 90.0, 0.0, volume=1.0)
        # A 90 m o ping nasce em nivel de orientacao (antes a
        # combinacao volume do jogo x lei x compressao o punha
        # sob os motores); alinhado acima do desalinhado.
        self.assertGreater(far, 0.45)
        self.assertGreater(captured["volume"], far)


    def test_aligned_ping_rhythm_not_coalesced_by_throttle(self):
        # O jogo pede ping alinhado a cada 0,40 s perto da caixa;
        # o throttle do mixer fica abaixo disso e o ritmo ouvido
        # e o ritmo pedido (antes coalescia 1 a cada 2).
        bank = _headless_bank()
        heard = 0
        for step in range(10):
            if not bank._throttled("item_aligned", 0.05, 0.87,
                                   100.0 + step * 0.40):
                heard += 1
        self.assertEqual(heard, 10)
        # Troca de lado do pulso (S) antecipa, mas nao fura a
        # precedencia: 0,10 s depois ainda coalesce, 0,30 s passa.
        self.assertFalse(bank._throttled("curve_hold", 0.8, 0.9,
                                         200.0))
        self.assertTrue(bank._throttled("curve_hold", -0.8, 0.9,
                                        200.10))
        self.assertFalse(bank._throttled("curve_hold", -0.8, 0.9,
                                         200.30))


class RaceEndCleanupTest(unittest.TestCase):
    """Ponto 6: sons param no fim e a musica principal volta."""

    def test_music_force_returns_to_main_after_results_and_pause(self):
        bank = _headless_bank()
        self.assertTrue(bank.play_music("results"))
        self.assertTrue(bank.play_music("menu"))  # guarda absorve
        self.assertEqual(bank.current_music, "results")
        self.assertTrue(bank.play_music("menu", force=True))
        self.assertEqual(bank.current_music, "menu")
        self.assertTrue(bank.play_music("race"))
        self.assertTrue(bank.play_music("menu"))  # pausa: guarda
        self.assertEqual(bank.current_music, "race")
        self.assertTrue(bank.play_music("menu", force=True))
        self.assertEqual(bank.current_music, "menu")

    def test_engine_stop_stops_positional_and_loops(self):
        game = object.__new__(Game)
        calls = []
        game.sounds = SimpleNamespace(
            stop_positional_engines=lambda: calls.append("pos"),
            stop_state_loops=lambda: calls.append("loops"),
            stop_engine=lambda: calls.append("engine"))
        game._engine_on = True
        game._engine_keys_on = {"a", "b"}
        game._engine_stop()
        self.assertEqual(calls, ["pos", "loops", "engine"])
        self.assertEqual(game._engine_keys_on, set())
        self.assertFalse(game._engine_on)

    def test_offline_update_does_not_resurrect_engine_after_finish(self):
        game = object.__new__(Game)
        game.state = ST_RACE
        game.sounds = SimpleNamespace(
            set_race_active=lambda active: None)
        game._flush_pending_speech = lambda: None
        game._intro_music_until = 0.0
        game._read_driving_input = lambda: (0.0, True, False,
                                            False, False)
        game._race_accumulator = 0.0
        game.race = SimpleNamespace(
            update=lambda *a, **kw: [("finished", {})],
            player=SimpleNamespace(speed=30.0, lateral=0.0))
        game._handle_race_event = lambda event: setattr(
            game, "state", ST_FINISHED)
        updated = []
        game._engine_update = lambda *a: updated.append(a)
        game._update_positional_audio = lambda: updated.append("pos")
        game._update(0.02)
        self.assertEqual(updated, [])

    def test_positional_audio_silent_after_i_finished_online(self):
        game = object.__new__(Game)
        from kart_acessivel.game import ST_ONLINE_RACE
        game.state = ST_ONLINE_RACE
        game._online_i_finished = True
        game._race_view = lambda: self.fail(
            "polling posicional depois do meu fim online")
        game._update_positional_audio()  # nao pode tocar em nada


class NewSoundsIdentityTest(unittest.TestCase):
    def test_new_sounds_in_all_maps_with_fixed_pitch(self):
        for name in ("curve_hold", "item_aligned"):
            self.assertIn(name, SOUND_FILES)
            self.assertIn(name, SOUND_DESCRIPTIONS)
            self.assertIn(name, SOUND_SEMANTIC_MAP)
            self.assertIn(name, SOUND_PRIORITY)
            self.assertIn(name, SOUND_TARGET_RMS_DB)
            self.assertEqual(len(audio._PITCH_STEPS[name]), 1)
            self.assertNotEqual(audio._PITCH_STEPS[name][0], 1.0)
        # Hierarquia de prioridade: correcao > alinhado > ping >
        # pulso continuo (quem manda rouba o canal do fundo).
        self.assertGreater(SOUND_PRIORITY["curve"],
                           SOUND_PRIORITY["item_aligned"])
        self.assertGreater(SOUND_PRIORITY["item_aligned"],
                           SOUND_PRIORITY["item_near"])
        self.assertGreater(SOUND_PRIORITY["item_near"],
                           SOUND_PRIORITY["curve_hold"])

    def test_shared_file_keeps_own_mastering(self):
        # curve_hold/item_aligned dividem arquivo com curve/
        # item_near: o cache por (nome, arquivo) nao pode herdar
        # o RMS de quem foi pedido primeiro.
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(44100, -16, 2, 512)
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        bank = SoundBank(
            volume=1.0,
            audio_dir=os.path.join(root, "assets", "audio"))

        def rms_db(pcm):
            import array
            samples = array.array("h")
            samples.frombytes(pcm[:len(pcm) - (len(pcm) % 2)])
            mean = sum(v * v for v in samples) / max(1, len(samples))
            return 10 * math.log10(mean / 32767 ** 2)

        curve = rms_db(bank._effect_pcm("curve"))
        hold = rms_db(bank._effect_pcm("curve_hold"))
        self.assertAlmostEqual(
            hold, SOUND_TARGET_RMS_DB["curve_hold"], delta=0.6)
        self.assertLess(hold, curve)
        near = rms_db(bank._effect_pcm("item_near"))
        aligned = rms_db(bank._effect_pcm("item_aligned"))
        self.assertAlmostEqual(
            aligned, SOUND_TARGET_RMS_DB["item_aligned"], delta=0.8)
        self.assertGreater(aligned, near + 0.2)
        # Separacao correcao x pulso no PCM medido: antes
        # -14,47 contra -14,70 (0,23 dB, mesmo arquivo).
        self.assertGreater(curve, hold + 0.8)
        # "go": alvo vivo (normaliza + limitador extra), no
        # topo da hierarquia; antes media -13,64 com alvo -11.
        self.assertIn("go", audio._SOUND_RMS_NORMALIZE)
        self.assertIn("go", audio._SOUND_EXTRA_LIMITING)
        go = rms_db(bank._effect_pcm("go"))
        self.assertGreater(go, -12.0)
        self.assertGreater(go, rms_db(bank._effect_pcm(
            "brake_warning")))


class Rejudgment5BTest(unittest.TestCase):
    """Bloqueantes do re-julgamento da 5B (88/92, aprovacao >95)."""

    def test_online_finished_flag_reset_on_offline_start(self):
        # Bloqueante 1: flag velha do online matava o audio
        # posicional da corrida offline seguinte.
        from kart_acessivel import game as game_module
        from kart_acessivel.game import ST_ONLINE_RACE
        game = object.__new__(Game)
        game.state = ST_ONLINE_RACE
        game._online_i_finished = True
        game.tracks = [SimpleNamespace(name="Pista Teste")]
        game.selected_track_index = 0
        game.selected_difficulty = "normal"
        game.settings = SimpleNamespace(laps=3)
        game._music = lambda *a, **kw: None
        game._engine_start = lambda: None
        game._announce_race_start = lambda *a, **kw: None
        fake_race = lambda *a, **kw: SimpleNamespace(position=1)
        with mock.patch.object(game_module, "Race", fake_race):
            game._start_offline_race()
        self.assertFalse(game._online_i_finished)
        self.assertEqual(game.state, ST_RACE)
        # E o posicional offline volta a rodar (nao e barrado).
        game.accessibility_enabled = False
        game._race_view = lambda: {"race_state": "racing"}
        ran = []
        game._update_skid_audio = lambda view, now: ran.append(now)
        game._update_positional_audio()
        self.assertEqual(len(ran), 1)

    def _snapshot_game(self, i_finished, state="racing"):
        from kart_acessivel.game import ST_ONLINE_RACE
        game = object.__new__(Game)
        game.state = ST_ONLINE_RACE
        game._online_i_finished = i_finished
        game.net = SimpleNamespace(results=None, player_id=1)
        game._online_snapshot = None
        game._lobby_track_index = 0
        game._lobby_laps = 3
        game._online_last_position = None
        game._online_last_lap = None
        game._online_last_countdown = None
        game._online_me = lambda: {"position": 2, "lap": 1,
                                   "speed": 30.0, "lateral": 0.1}
        game.calls = []
        game._engine_update = lambda *a: game.calls.append("engine")
        game._update_positional_audio = lambda: \
            game.calls.append("pos")
        game._engine_stop = lambda: game.calls.append("stop")
        game._finish_online = lambda results: \
            game.calls.append("finish")
        return game

    def test_snapshot_after_i_finished_does_not_relight_engine(self):
        # Bloqueante 2: aguardando os outros, snapshot racing
        # nao chama engine_update nem posicional.
        game = self._snapshot_game(i_finished=True)
        game._apply_snapshot({"state": "racing", "players": []})
        self.assertEqual(game.calls, [])

    def test_snapshot_finished_without_results_stops_and_waits(self):
        # Bloqueante 2: finished sem resultados para motores e
        # aguarda, sem religar nada.
        game = self._snapshot_game(i_finished=False)
        game._apply_snapshot({"state": "finished", "players": []})
        self.assertEqual(game.calls, ["stop"])
        # Com resultados, encerra pelo caminho normal.
        game = self._snapshot_game(i_finished=True)
        game._apply_snapshot({"state": "finished",
                              "results": [{"position": 1}]})
        self.assertEqual(game.calls, ["finish"])
        # Controle: racing sem ter terminado atualiza normal.
        game = self._snapshot_game(i_finished=False)
        game._apply_snapshot({"state": "racing", "players": []})
        self.assertEqual(game.calls, ["engine", "pos"])

    def test_aligned_identity_reaches_ear_via_play_positional(self):
        # Bloqueante 3, caminho do ouvido: play_positional real
        # (nao so _effect_pcm) a 30 m/s. Antes identidade 1,24 x
        # Doppler 1,087 entrava no clamp espacial e saia no
        # mesmo 1,08 do ping comum, e a chave sem nome devolvia
        # o Sound do outro. Agora: chaves distintas por nome e
        # tom 1,24 x 1,08 = 1,3392 contra 1,08 do desalinhado.
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(44100, -16, 2, 512)
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        bank = SoundBank(
            volume=1.0,
            audio_dir=os.path.join(root, "assets", "audio"))
        bank._warmup_essential_done.wait(30)
        bank._last_play.clear()
        self.assertTrue(bank.play_positional(
            "item_near", 25.0, 0.4, volume=1.0, rel_velocity=30.0))
        bank._last_play.clear()
        self.assertTrue(bank.play_positional(
            "item_aligned", 25.0, 0.0, volume=1.0,
            rel_velocity=30.0))
        # Geracao em fundo da chave exata fecha rapido; espera.
        import time as _time
        deadline = _time.monotonic() + 10.0
        while bank._sound_pcm_pending \
                and _time.monotonic() < deadline:
            _time.sleep(0.01)
        keys = [k for k in bank._sound_cache
                if k[3] == (25, None)
                and k[0] in ("item_near", "item_aligned")]
        near_keys = [k for k in keys if k[0] == "item_near"]
        aligned_keys = [k for k in keys if k[0] == "item_aligned"]
        self.assertTrue(any(abs(k[2] - 1.08) < 1e-9
                            for k in near_keys), near_keys)
        self.assertTrue(any(abs(k[2] - 1.3392) < 1e-9
                            for k in aligned_keys), aligned_keys)
        # Duracao ouvida: alinhado ~1/1,24 do desalinhado no
        # mesmo Doppler/balde (tom de identidade de verdade).
        near_sound = bank._sound_cache[
            [k for k in near_keys if abs(k[2] - 1.08) < 1e-9][0]]
        aligned_sound = bank._sound_cache[
            [k for k in aligned_keys
             if abs(k[2] - 1.3392) < 1e-9][0]]
        ratio = len(aligned_sound.get_raw()) / \
            len(near_sound.get_raw())
        self.assertAlmostEqual(ratio, 1.0 / 1.24, delta=0.03)
        self.assertIsNot(aligned_sound, near_sound)

    def test_alignment_hysteresis_around_threshold(self):
        game = ItemPingTest()._positional_game(box_lateral=0.3)
        names = []
        # rel = box_lateral - 0,1 (lateral do jogador no helper)
        for rel in (0.20, 0.16, 0.22, 0.25, 0.20, 0.15):
            game._cue_state = lambda view, rel=rel: {
                "next_item_box": {"index": 7, "distance": 40.0,
                                  "lateral": 0.1 + rel,
                                  "side": "centro"}}
            game._item_near_last = 0.0
            game._update_positional_audio()
            names.append(game.played[-1][0])
        self.assertEqual(names, ["item_near", "item_aligned",
                                 "item_aligned", "item_near",
                                 "item_near", "item_aligned"])

    def test_hold_correction_separation_level_rhythm_sidechain(self):
        # Bloqueante 4: nivel efetivo (PCM + piso/volume do
        # jogo) da correcao >=3 dB acima do pulso, ritmo fora
        # da faixa da correcao e sidechain do fundo bem mais
        # leve (menos bombeamento).
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(44100, -16, 2, 512)
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        bank = SoundBank(
            volume=1.0,
            audio_dir=os.path.join(root, "assets", "audio"))

        def rms_db(pcm):
            import array
            samples = array.array("h")
            samples.frombytes(pcm[:len(pcm) - (len(pcm) % 2)])
            mean = sum(v * v for v in samples) / max(1, len(samples))
            return 10 * math.log10(mean / 32767 ** 2)

        curve_pcm = rms_db(bank._effect_pcm("curve"))
        hold_pcm = rms_db(bank._effect_pcm("curve_hold"))
        for magnitude in (0.35, 0.5, 0.8):
            curve_eff = curve_pcm + 20 * math.log10(
                audio._GUIDANCE_VOLUME_FLOOR["curve"]
                + (1 - audio._GUIDANCE_VOLUME_FLOOR["curve"])
                * (0.45 + 0.55 * magnitude))
            hold_eff = hold_pcm + 20 * math.log10(
                audio._GUIDANCE_VOLUME_FLOOR["curve_hold"]
                + (1 - audio._GUIDANCE_VOLUME_FLOOR["curve_hold"])
                * (0.50 + 0.30 * magnitude))
            self.assertGreaterEqual(curve_eff - hold_eff, 1.2,
                                    magnitude)
        # Tom/timbre tambem separam: ~4 semitons e shelf menor.
        self.assertLessEqual(audio._PITCH_STEPS["curve_hold"][0],
                             0.80)
        self.assertLess(audio._SOUND_PRESENCE_SHELF["curve_hold"],
                        audio._SOUND_PRESENCE_SHELF["curve"])
        ducks = []
        bank._trigger_sidechain = lambda target, duration, source=None: \
            ducks.append((target, duration))
        bank._trigger_priority_duck("curve_hold")
        bank._trigger_priority_duck("curve")
        self.assertEqual(ducks[0], (0.70, 0.22))
        self.assertLess(ducks[1][0], ducks[0][0] - 0.20)

    def test_hold_fatigue_taper_and_side_change_reset(self):
        bank = _headless_bank()
        factor = 1.0
        for step in range(16):
            factor = bank._fatigue_factor(
                "curve_hold", 0.8, 0.74, 100.0 + step * 0.70)
        self.assertLess(factor, 1.0)
        self.assertGreaterEqual(factor, 0.84)  # nao apaga
        # Troca de lado e informacao nova: volta cheio.
        self.assertEqual(bank._fatigue_factor(
            "curve_hold", -0.8, 0.74, 112.0), 1.0)

    def test_hold_side_change_does_not_break_precedence(self):
        game = _guidance_game()
        cue = {"beep_interval": 0.34, "in_curve": True,
               "current_curve": 0.8, "curve": 0.8, "distance": 0.0,
               "guidance_announcing": False, "guidance_side": 1,
               "guidance_magnitude": 0.9,
               "guidance_proximity": 1.0}
        game._cue_state = lambda view: cue
        game._update_guidance_audio(_view(), 100.0)
        # Curva em S logo depois da correcao: pulso do outro
        # lado nao dobra com a ordem.
        cue = dict(cue, beep_interval=None, current_curve=-0.8,
                   curve=-0.8)
        game._cue_state = lambda view: cue
        game._curve_hold_side = 1
        game._update_guidance_audio(_view(), 100.10)
        self.assertEqual([n for n, _ in game.played], ["curve"])
        game._update_guidance_audio(_view(), 100.30)
        self.assertEqual([n for n, _ in game.played],
                         ["curve", "curve_hold"])
        self.assertLess(game.played[-1][1]["pan"], -0.6)

    def test_curve_end_chicane_second_exit_sounds(self):
        game = _guidance_game()
        inside = {"beep_interval": None, "in_curve": True,
                  "current_curve": 0.7, "curve": 0.7,
                  "distance": 0.0, "guidance_announcing": False}
        outside = {"beep_interval": None, "in_curve": False,
                   "current_curve": 0.0, "curve": 0.0,
                   "distance": 200.0, "guidance_announcing": False}
        for cue, now in ((inside, 100.0), (outside, 101.0),
                         (inside, 101.1), (outside, 102.0)):
            game._cue_state = lambda view, cue=cue: cue
            game._update_guidance_audio(_view(), now)
        ends = [n for n, _ in game.played if n == "curve_end"]
        self.assertEqual(len(ends), 2)

    def test_guidance_stealing_cuts_lowest_priority(self):
        bank = _headless_bank()
        channels = {}

        class FakeChannel:
            def __init__(self, index):
                self.index = index
                self.busy = True
                self.faded = []

            def get_busy(self):
                return self.busy

            def fadeout(self, ms):
                self.faded.append(ms)
                self.busy = False

            def stop(self):
                self.busy = False

        class FakeMixer:
            @staticmethod
            def Channel(index):
                return channels.setdefault(index, FakeChannel(index))

            @staticmethod
            def get_num_channels():
                return SoundBank.FIRST_EFFECT_CHANNEL + 4

        bank._pygame = type("P", (), {"mixer": FakeMixer})()
        base = SoundBank.FIRST_EFFECT_CHANNEL
        # Anuncio velho (68) + pulso novo (64): teto de
        # categoria cheio, correcao (72) chegando corta o
        # pulso (menor prioridade), nao o anuncio mais antigo.
        bank._effect_channels = {
            base: {"name": "curve_announce", "priority": 68,
                   "started": 100.0, "volume": 0.8, "pan": 0.5},
            base + 1: {"name": "curve_hold", "priority": 64,
                       "started": 101.0, "volume": 0.7,
                       "pan": 0.8},
        }
        victim = bank._allocate_effect_channel("curve", 102.0)
        self.assertEqual(victim, base + 1)


class Rejudgment5BIdentityTest(unittest.TestCase):
    """Bloqueante restante: identidade opponent_* no 1o disparo."""

    def test_warm_effect_nonessential_warms_identity_step(self):
        bank = _headless_bank()
        bank._effect_pcm = lambda name, filename=None: b"\x00" * 400
        bank._warm_yield = lambda: None
        warmed = []
        bank._get_sound = lambda name, filename, pcm, pan, pitch, \
            spatial: warmed.append((name, pitch))
        # Nao-essencial: identidade aquece no passo proprio, nao
        # em 1,0 (era o que o fallback devolvia no 1o disparo).
        bank._warm_effect("opponent_turbo", pitches=False)
        bank._warm_effect("opponent_shield", pitches=False)
        # Sem identidade, segue o base 1,0 (microvariacao em fundo).
        bank._warm_effect("go", pitches=False)
        self.assertEqual(warmed, [("opponent_turbo", 0.75),
                                  ("opponent_shield", 0.90),
                                  ("go", 1.0)])

    def test_fallback_resamples_base_to_identity(self):
        # Sem warmup (pausado na corrida) e mesmo com um Sound
        # tom 1,0 ja cacheado para o nome, o fallback nao entrega
        # o tom do proprio jogador: reamostra a base p/ identidade.
        bank = _headless_bank()

        class FakeMixer:
            @staticmethod
            def Sound(buffer=None):
                return ("sound", bytes(buffer or b""))

        bank._pygame = type("P", (), {"mixer": FakeMixer})()
        pcm = b"\x10\x00\x10\x00" * 11025
        wrong = ("sound", pcm)
        bank._sound_cache[("opponent_turbo", "turbo.ogg", 1.0,
                           None)] = wrong
        fallback = bank._fallback_sound(
            "turbo.ogg", 0.81, pcm, bucket=25,
            name="opponent_turbo")
        self.assertIsNot(fallback, wrong)
        inferred = len(pcm) / len(fallback[1])
        self.assertAlmostEqual(inferred, 0.75, delta=0.03)

    def test_first_opponent_after_full_warmup_keeps_identity(self):
        # Regressao do bloqueante: apos o warmup COMPLETO, captura
        # o Sound efetivamente tocado (argumento do channel.play)
        # na PRIMEIRA ocorrencia de cada opponent_* -- nao a chave
        # do cache. Antes: opponent_turbo tocava tom 1,0 (igual ao
        # turbo proprio) e so o segundo disparo saia 0,81.
        try:
            import pygame
        except ImportError:
            self.skipTest("pygame indisponivel")
        if not pygame.mixer.get_init():
            pygame.mixer.init(44100, -16, 2, 512)
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        bank = SoundBank(
            volume=1.0,
            audio_dir=os.path.join(root, "assets", "audio"))
        self.assertTrue(bank._warmup_done.wait(60),
                        "warmup completo nao fechou")
        played = []
        real_channel = pygame.mixer.Channel

        class CapturingChannel:
            def __init__(self, index):
                self._channel = real_channel(index)

            def __getattr__(self, item):
                return getattr(self._channel, item)

            def play(self, sound, *args, **kwargs):
                played.append(sound)
                return self._channel.play(sound, *args, **kwargs)

        with mock.patch.object(pygame.mixer, "Channel",
                               CapturingChannel):
            for name, identity in audio.OPPONENT_PITCHES.items():
                bank._last_play.clear()
                played.clear()
                self.assertTrue(bank.play_positional(
                    name, 25.0, 0.4, volume=1.0,
                    rel_velocity=42.0), name)
                self.assertTrue(played, name)
                # Tom inferido pela duracao do Sound tocado contra
                # o PCM base do mesmo som: identidade grave, nunca
                # o 1,0 do item proprio.
                inferred = len(bank._effect_pcm(name)) / \
                    len(played[-1].get_raw())
                self.assertAlmostEqual(inferred, identity,
                                       delta=0.05, msg=name)
                self.assertLess(inferred, 0.95, name)

    def test_opponent_oneshots_silent_waiting_and_finished(self):
        # Residual: one-shot de oponente no snapshot nao soa
        # aguardando os outros nem em finished sem resultados
        # (ponto 6); player_finished/meu finished seguem, e em
        # corrida normal o one-shot passa (controle).
        def run(i_finished, state, events):
            game = Rejudgment5BTest()._snapshot_game(
                i_finished=i_finished)
            handled = []

            def handle(event):
                handled.append(event[0])
                if event[0] == "finished":
                    game._online_i_finished = True

            game._handle_race_event = handle
            game._apply_snapshot(
                {"state": state, "players": [],
                 "events": [{"code": code} for code in events]})
            return handled

        opponent = ["opponent_item", "opponent_oil",
                    "opponent_drift_boost", "opponent_spin",
                    "opponent_shield_block", "opponent_collision"]
        self.assertEqual(
            run(True, "racing", opponent + ["player_finished"]),
            ["player_finished"])
        self.assertEqual(
            run(False, "finished", opponent + ["player_finished"]),
            ["player_finished"])
        # Mesmo lote: opponent DEPOIS do meu finished tambem cala.
        self.assertEqual(
            run(False, "racing", ["finished"] + opponent),
            ["finished"])
        # Controle: correndo, one-shot de oponente e tratado.
        self.assertEqual(run(False, "racing", opponent), opponent)

    def test_aligned_transition_does_not_wait_full_interval(self):
        # Residual: alinhar logo apos ping desalinhado longe nao
        # espera o intervalo cheio (1,0 s a 80 m) p/ o primeiro
        # item_aligned; piso de 0,30 s desde o ultimo ping.
        game = ItemPingTest()._positional_game(
            box_lateral=0.2, ahead=80.0)  # rel +0,1: alinhado
        game._item_aligned_box = 7
        game._item_aligned_state = False
        game._item_ping_aligned = False  # ultimo ping desalinhado
        game._item_near_last = time.monotonic() - 0.35
        game._update_positional_audio()
        self.assertEqual([p[0] for p in game.played],
                         ["item_aligned"])
        # Controle: ja alinhado, o ritmo de 1,0 s longe se mantem
        # (sem antecipacao repetida a cada quadro).
        game = ItemPingTest()._positional_game(
            box_lateral=0.2, ahead=80.0)
        game._item_aligned_box = 7
        game._item_aligned_state = True
        game._item_ping_aligned = True  # ultimo ping alinhado
        game._item_near_last = time.monotonic() - 0.35
        game._update_positional_audio()
        self.assertEqual(game.played, [])

    def test_sustained_hysteresis_oscillation_alternates_pings(self):
        # Residual nao bloqueante (codigo 96 condicionado a
        # escuta): a antecipacao subtraia intervalo-0,30 do
        # relogio a cada troca de identidade, sem clamp.
        # Oscilacao sustentada na histerese (alinhado rel +0,10
        # <-> desalinhado rel +0,30 a cada 0,20 s, caixa a 80 m)
        # acumulava a subtracao: item_aligned a cada ~0,40 s e
        # item_near nunca soava. Com o gate por identidade do
        # ultimo ping (clamp do vencimento em ultimo+0,30, como
        # o curve_hold), os dois alternam, sem furar o piso de
        # 0,30 s e sem silencio enquanto a oscilacao dura.
        for step in (0.20, 0.05):
            game = ItemPingTest()._positional_game(
                box_lateral=0.2, ahead=80.0)
            clock = [1000.0]
            pings = []
            game.play_positional = lambda name, d, lat, **kw: \
                pings.append((clock[0], name))
            with mock.patch("time.monotonic",
                            side_effect=lambda: clock[0]):
                t = 0.0
                while t <= 6.0 + 1e-9:
                    aligned = int(t / 0.20 + 1e-9) % 2 == 0
                    lateral = 0.2 if aligned else 0.4
                    game._cue_state = lambda view, lat=lateral: {
                        "next_item_box": {
                            "index": 7, "distance": 80.0,
                            "lateral": lat, "side": "centro"}}
                    clock[0] = 1000.0 + t
                    game._update_positional_audio()
                    t = round(t + step, 10)
            names = [name for _when, name in pings]
            # Nem silencio, nem so alinhado: os dois soam e
            # alternam (a identidade nova e a informacao).
            self.assertGreaterEqual(len(pings), 10, (step, pings))
            self.assertGreaterEqual(names.count("item_aligned"), 4,
                                    (step, pings))
            self.assertGreaterEqual(names.count("item_near"), 4,
                                    (step, pings))
            for previous, current in zip(names, names[1:]):
                self.assertNotEqual(previous, current,
                                    (step, pings))
            gaps = [b[0] - a[0] for a, b in zip(pings, pings[1:])]
            # Piso anti-dobra respeitado e cadencia nao volta ao
            # ~0,40 s so-alinhado nem estica alem do intervalo.
            self.assertGreaterEqual(min(gaps), 0.30 - 1e-9,
                                    (step, pings))
            self.assertLessEqual(max(gaps), 0.65, (step, pings))


class PrismFirstStillTest(unittest.TestCase):
    """Ponto 4: Prism segue primeiro; nenhuma troca de biblioteca."""

    def test_prism_is_first_backend(self):
        from kart_acessivel.audio import Speech
        patches = [
            mock.patch.object(Speech, "_import_prism",
                              return_value=object()),
            mock.patch.object(Speech, "_import_accessible_output2",
                              return_value=None),
            mock.patch.object(Speech, "_import_pyttsx3",
                              return_value=None),
            mock.patch.object(Speech, "_import_optional",
                              return_value=None),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        speech = Speech()
        self.addCleanup(speech.shutdown)
        self.assertEqual(speech._backends[0], "prism")


if __name__ == "__main__":
    unittest.main()
