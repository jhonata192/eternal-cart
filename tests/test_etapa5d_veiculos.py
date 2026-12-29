"""Etapa 5D (ponto 7 do Juan): carro x moto escolhíveis.

Comportamento e simulação, não só constantes: ficha falável,
persistência, física por veículo (reta/curva/desvio/offroad/
colisão/caixa), pelotão com variedade determinística, online só
compatibilidade, motor distinto no PCM, malhas 3D distintas e o
fluxo pista -> veículo -> dificuldade no jogo headless.
"""

import math
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel import menus, race as race_mod  # noqa: E402
from kart_acessivel.config import Settings  # noqa: E402
from kart_acessivel.race import Kart, OnlineRace, Race, step_kart  # noqa: E402
from kart_acessivel.track import get_tracks  # noqa: E402
from kart_acessivel.vehicles import (  # noqa: E402
    VEHICLE_IDS, get_vehicle, normalize_vehicle, vehicle_ficha,
)


class _StraightTrack:
    lap_length = 100000.0
    name = "Reta de teste"

    def curve_at(self, distance):
        return 0.0


def _run_steps(kart, track, steps, steer=0.0, accelerate=True,
               brake=False, dt=1.0 / 60.0):
    for _ in range(steps):
        step_kart(kart, track, dt, steer, accelerate, brake)
    return kart


class CatalogoFichaTest(unittest.TestCase):
    def test_marcas_ficticias_e_ficha_falavel(self):
        self.assertEqual(VEHICLE_IDS, ["carro", "moto"])
        carro, moto = get_vehicle("carro"), get_vehicle("moto")
        self.assertEqual(carro.label, "Carro Lume Kart S")
        self.assertEqual(moto.label, "Moto Vento Falcão")
        for spec in (carro, moto):
            ficha = vehicle_ficha(spec.id)
            self.assertIn(spec.label, ficha)
            self.assertIn("marca fictícia " + spec.brand, ficha)
            self.assertIn(f"{spec.top_kmh} quilômetros por hora", ficha)
            self.assertIn("Pontos fortes:", ficha)
            self.assertIn("Pontos fracos:", ficha)
        # Nível declarado na ficha falada: moto é de especialista
        # (difícil/novato pune), carro é o recomendado.
        self.assertIn("especialista", vehicle_ficha("moto"))
        self.assertIn("difícil", vehicle_ficha("moto"))
        self.assertIn("Recomendado para começar",
                      vehicle_ficha("carro"))

    def test_moto_vantagem_com_compensacao(self):
        carro, moto = get_vehicle("carro"), get_vehicle("moto")
        # Vantagem pedida: reta, desvio e curva.
        self.assertGreater(moto.max_speed, carro.max_speed)
        self.assertGreater(moto.steer_gain, carro.steer_gain)
        self.assertGreater(moto.curve_safe_factor,
                           carro.curve_safe_factor)
        # Compensação: fragilidade em contato/erro e impulsos.
        self.assertLess(moto.collision_keep, carro.collision_keep)
        self.assertGreater(moto.collision_push, carro.collision_push)
        self.assertGreater(moto.spin_factor, carro.spin_factor)
        self.assertLess(moto.offroad_max, carro.offroad_max)
        self.assertLess(moto.turbo_factor, carro.turbo_factor)
        self.assertLess(moto.drift_boost[1][0], carro.drift_boost[1][0])
        self.assertLess(moto.slipstream_factor, carro.slipstream_factor)
        self.assertLess(moto.accel_factor, carro.accel_factor)
        # Caixa mais estreita/curta: passa onde o carro não passa.
        self.assertLess(moto.half_width, carro.half_width)
        self.assertLess(moto.half_length, carro.half_length)

    def test_normalize_degrada_para_carro(self):
        for value in (None, "", "lixo", 42, object()):
            self.assertEqual(normalize_vehicle(value), "carro")
        self.assertEqual(normalize_vehicle(" MOTO "), "moto")
        self.assertEqual(normalize_vehicle("motocicleta"), "moto")


class ConfigMenuTest(unittest.TestCase):
    def test_persistencia_e_config_velha(self):
        self.assertEqual(Settings(vehicle="moto").to_dict()["vehicle"],
                         "moto")
        self.assertEqual(Settings.from_dict({"vehicle": "moto"}).vehicle,
                         "moto")
        self.assertEqual(Settings.from_dict({}).vehicle, "carro")
        self.assertEqual(
            Settings.from_dict({"vehicle": "foguete"}).vehicle, "carro")

    def test_menu_veiculo_anuncia_ficha_e_valor(self):
        menu = menus.vehicle_menu()
        self.assertEqual(menu.title, "Escolha o veículo")
        self.assertEqual([i.value for i in menu.items], ["carro", "moto"])
        self.assertTrue(all(i.action == "vehicle" for i in menu.items))
        announcement = menu.announcement()
        self.assertIn("Carro Lume Kart S", announcement)
        self.assertIn("158 quilômetros por hora", announcement)
        self.assertIn("motor", announcement)
        menu.move(1)
        announcement = menu.announcement()
        self.assertIn("Moto Vento Falcão", announcement)
        self.assertIn("162 quilômetros por hora", announcement)
        self.assertIn("dificuldade", announcement)

    def test_configuracoes_mostram_veiculo(self):
        menu = menus.settings_menu(Settings(vehicle="moto"))
        item = next(i for i in menu.items
                    if i.action == "settings_vehicle")
        self.assertIn("Moto Vento Falcão", item.label)
        self.assertEqual(item.value, "moto")


class FisicaTest(unittest.TestCase):
    def test_teto_de_reta_moto_maior(self):
        track = _StraightTrack()
        carro = _run_steps(Kart("C", vehicle="carro"), track, 60 * 20)
        moto = _run_steps(Kart("M", vehicle="moto"), track, 60 * 20)
        self.assertAlmostEqual(carro.speed, 44.0, delta=0.6)
        self.assertAlmostEqual(moto.speed, 45.1, delta=0.6)
        self.assertGreater(moto.distance, carro.distance)

    def test_desvio_lateral_moto_mais_rapido(self):
        track = _StraightTrack()
        results = {}
        for vehicle in ("carro", "moto"):
            kart = Kart("X", speed=30.0, vehicle=vehicle)
            _run_steps(kart, track, 30, steer=1.0)
            results[vehicle] = kart.lateral
        self.assertGreater(results["moto"], results["carro"] * 1.15)

    def test_curva_segura_moto_maior_e_cue_usa_veiculo(self):
        self.assertGreater(
            race_mod.curve_safe_speed(0.8, "normal", "moto"),
            race_mod.curve_safe_speed(0.8, "normal", "carro"))
        track = get_tracks()[0]
        cue_carro = race_mod.cue_state(track, 0.0, 30.0, vehicle="carro")
        cue_moto = race_mod.cue_state(track, 0.0, 30.0, vehicle="moto")
        self.assertIsInstance(cue_carro, dict)
        self.assertIsInstance(cue_moto, dict)

    def test_offroad_moto_perde_mais(self):
        track = _StraightTrack()
        speeds = {}
        for vehicle in ("carro", "moto"):
            kart = Kart("X", lateral=1.3, speed=40.0, vehicle=vehicle)
            _run_steps(kart, track, 120)
            speeds[vehicle] = kart.speed
        self.assertLess(speeds["moto"], speeds["carro"] - 2.0)

    def test_colisao_moto_perde_mais_e_empurrada_mais(self):
        outcomes = {}
        for vehicle in ("carro", "moto"):
            a = Kart("A", lateral=0.0, speed=40.0, vehicle=vehicle)
            b = Kart("B", lateral=0.1, speed=40.0, vehicle="carro")
            race_mod._collide(a, b)
            outcomes[vehicle] = (a.speed, abs(a.lateral))
        self.assertLess(outcomes["moto"][0], outcomes["carro"][0] - 5.0)
        self.assertGreater(outcomes["moto"][1], outcomes["carro"][1])

    def test_caixa_moto_passa_onde_carro_bate(self):
        carro_a = Kart("A", vehicle="carro")
        carro_b = Kart("B", vehicle="carro")
        moto = Kart("M", vehicle="moto")
        dist_cc, lat_cc = race_mod._collision_thresholds(carro_a, carro_b)
        dist_mc, lat_mc = race_mod._collision_thresholds(moto, carro_b)
        dist_mm, lat_mm = race_mod._collision_thresholds(moto, moto)
        self.assertAlmostEqual((dist_cc, lat_cc), (3.2, 0.24))
        self.assertLess(dist_mc, dist_cc)
        self.assertLess(lat_mc, lat_cc)
        self.assertLess(dist_mm, dist_mc)
        self.assertLess(lat_mm, lat_mc)

    def test_freio_moto_mais_forte_e_re_mais_curta(self):
        track = _StraightTrack()
        speeds = {}
        for vehicle in ("carro", "moto"):
            kart = Kart("X", speed=40.0, vehicle=vehicle)
            _run_steps(kart, track, 30, accelerate=False, brake=True)
            speeds[vehicle] = kart.speed
        self.assertLess(speeds["moto"], speeds["carro"])
        reverses = {}
        for vehicle in ("carro", "moto"):
            kart = Kart("X", speed=0.0, vehicle=vehicle)
            _run_steps(kart, track, 60 * 4, accelerate=False, brake=True)
            reverses[vehicle] = kart.speed
        self.assertLess(abs(reverses["moto"]), abs(reverses["carro"]))


class CorridaOnlineTest(unittest.TestCase):
    def test_pelotao_variedade_deterministica(self):
        track = get_tracks()[0]
        race1 = Race(track, "normal", 2, 7, seed=42, vehicle="moto")
        race2 = Race(track, "normal", 2, 7, seed=42, vehicle="moto")
        vehicles1 = [k.vehicle for k in race1.opponents]
        self.assertEqual(race1.player.vehicle, "moto")
        self.assertEqual(vehicles1, [k.vehicle for k in race2.opponents])
        self.assertEqual(vehicles1.count("moto"), 3)
        self.assertEqual(vehicles1.count("carro"), 4)

    def test_online_cliente_antigo_e_moto_no_snapshot(self):
        online = OnlineRace(get_tracks()[0], laps=2, difficulty="normal")
        online.add_player("ana", "Ana", "moto")
        online.add_player("bia", "Bia")  # cliente antigo, sem campo
        online.add_player("caio", "Caio", "foguete")
        by_id = {p["id"]: p for p in online.snapshot()["players"]}
        self.assertEqual(by_id["ana"]["vehicle"], "moto")
        self.assertEqual(by_id["bia"]["vehicle"], "carro")
        self.assertEqual(by_id["caio"]["vehicle"], "carro")

    def test_servidor_parse_vehicle(self):
        from kart_acessivel.server import _parse_vehicle
        self.assertEqual(_parse_vehicle({}), "carro")
        self.assertEqual(_parse_vehicle({"vehicle": "moto"}), "moto")
        self.assertEqual(_parse_vehicle({"vehicle": " Carro "}), "carro")
        self.assertIsNone(_parse_vehicle({"vehicle": "foguete"}))
        self.assertIsNone(_parse_vehicle({"vehicle": 42}))
        self.assertIsNone(_parse_vehicle({"vehicle": None}))


class OrientacaoOnlineTest(unittest.TestCase):
    """Online orienta pelo veículo do snapshot, não pelo carro.

    Regressão dos juízes da 5D (código 94): ``_cue_state`` e
    ``_update_brake_warning`` online chamavam a função pura sem
    ``vehicle=`` e a moto ouvia segura/freio/direção do carro.
    """

    def _game(self, vehicle):
        from types import SimpleNamespace

        from kart_acessivel.game import Game
        game = object.__new__(Game)
        game.race = None
        game.settings = SimpleNamespace(difficulty="normal",
                                        vehicle=vehicle)
        game.selected_difficulty = "normal"
        game.selected_vehicle = vehicle
        game.net = SimpleNamespace(room_difficulty="normal")
        return game

    def _view(self, vehicle):
        # Vale do Eco, 410 m a 44 m/s: curva forte à frente, tom
        # de freio ativo nos dois veículos com valores distintos.
        return {"track": get_tracks()[0], "distance": 410.0,
                "speed": 44.0, "lateral": 0.0, "vehicle": vehicle,
                "race_state": "racing"}

    def test_cue_online_valores_da_moto(self):
        cues = {v: self._game(v)._cue_state(self._view(v))
                for v in ("carro", "moto")}
        # Segura da moto é 2% maior; urgência de freio menor e a
        # direção pedida menor (guidão mais autoritário).
        self.assertAlmostEqual(
            cues["moto"]["safe_speed"],
            cues["carro"]["safe_speed"] * 1.02, places=6)
        self.assertLess(cues["moto"]["brake_urgency"],
                        cues["carro"]["brake_urgency"])
        self.assertLess(abs(cues["moto"]["steer_needed"]),
                        abs(cues["carro"]["steer_needed"]))
        # E bate com a função pura chamada com o veículo certo.
        pure = race_mod.cue_state(
            get_tracks()[0], 410.0, 44.0, 0.0, "normal", "moto")
        self.assertEqual(cues["moto"]["safe_speed"],
                         pure["safe_speed"])

    def test_brake_warning_online_valores_da_moto(self):
        urgencies = {}
        for vehicle in ("carro", "moto"):
            game = self._game(vehicle)
            calls = []
            game.sounds = type("S", (), {
                "brake_warning": lambda self, pan, urgency:
                    calls.append((pan, urgency))})()
            game._update_brake_warning(self._view(vehicle))
            self.assertEqual(len(calls), 1, vehicle)
            urgencies[vehicle] = calls[0][1]
        self.assertLess(urgencies["moto"], urgencies["carro"])

    def test_snapshot_antigo_sem_veiculo_usa_escolha_salva(self):
        view = self._view("moto")
        del view["vehicle"]  # snapshot antigo
        cue = self._game("moto")._cue_state(view)
        pure = race_mod.cue_state(
            get_tracks()[0], 410.0, 44.0, 0.0, "normal", "moto")
        self.assertEqual(cue["safe_speed"], pure["safe_speed"])

    def test_hud_zona_turbo_por_veiculo(self):
        from kart_acessivel.game import Game
        # 44,5 m/s = 160 km/h: turbo no carro (teto 158), ainda
        # reta normal na moto (teto 162) -- não pode acender.
        self.assertEqual(Game._turbo_zone_state(44.5, "carro")[0],
                         "active")
        state, label = Game._turbo_zone_state(44.5, "moto")
        self.assertEqual(state, "near")
        self.assertIn("162+", label)
        self.assertEqual(Game._turbo_zone_state(45.1, "moto")[0],
                         "active")
        self.assertIn("158+", Game._turbo_zone_state(0, "carro")[1])


class AudioMotorTest(unittest.TestCase):
    def test_chaves_distintas_carro_moto_re(self):
        from kart_acessivel import audio
        carro = audio._engine_key_for(0.0, 0, "carro")
        moto = audio._engine_key_for(0.0, 0, "moto")
        moto_re = audio._engine_key_for(-0.3, 0, "moto")
        carro_re = audio._engine_key_for(-0.3, 0, "carro")
        self.assertNotEqual(carro, moto)
        self.assertEqual(moto[0], audio.ENGINE_MOTO_FILE)
        self.assertEqual(moto_re[0], audio.ENGINE_MOTO_REVERSE_FILE)
        self.assertNotEqual(carro_re, moto_re)
        self.assertGreater(moto[1], carro[1])

    def test_pcm_moto_distinto_e_mais_agudo(self):
        try:
            import pygame
        except Exception:
            self.skipTest("pygame indisponível")
        from kart_acessivel import audio
        if pygame.mixer.get_init() is None:
            pygame.mixer.init(frequency=44100, size=-16, channels=2,
                              buffer=512)
        with mock.patch.dict(sys.modules, {"pygame": None}):
            bank = audio.SoundBank(volume=1.0)
        bank.available = True
        bank._pygame = pygame

        def stats(pcm):
            samples = struct.unpack("<%dh" % (len(pcm) // 2), pcm)
            mono = [(samples[i] + samples[i + 1]) / 2.0
                    for i in range(0, len(samples) - 1, 2)]
            rms = math.sqrt(sum(v * v for v in mono) / len(mono))
            # Centroide grosseiro por cruzamentos de zero (proxy de
            # agudez): moto tem de cruzar bem mais que o carro.
            crossings = sum(1 for a, b in zip(mono, mono[1:])
                            if (a < 0) != (b < 0))
            seam = abs(mono[0] - mono[-1]) / 32768.0
            return rms, crossings, seam

        carro_pcm = bank._generate_engine_pcm(
            audio._engine_key_for(0.85, 0, "carro"))
        moto_pcm = bank._generate_engine_pcm(
            audio._engine_key_for(0.85, 0, "moto"))
        self.assertTrue(carro_pcm and moto_pcm)
        self.assertNotEqual(carro_pcm, moto_pcm)
        rms_c, cross_c, seam_c = stats(carro_pcm)
        rms_m, cross_m, seam_m = stats(moto_pcm)
        # Mesmo alvo de loudness (nem sumida nem estourando).
        self.assertGreater(rms_m, rms_c * 0.6)
        self.assertLess(rms_m, rms_c * 1.7)
        self.assertGreater(cross_m, cross_c * 1.1)
        self.assertLess(seam_c, 0.05)
        self.assertLess(seam_m, 0.05)


    def test_posicional_moto_deriva_da_ancora_sem_warmup(self):
        # Oponente de moto frio: sem balde aquecido, deriva da
        # âncora do jogador + EQ do balde (não espera composto).
        from kart_acessivel import audio
        with mock.patch.dict(sys.modules, {"pygame": None}):
            bank = audio.SoundBank(volume=1.0)
        anchor = struct.pack("<hh", 8000, 8000) * 22050
        bank._engine_pcm_cache[
            (audio.ENGINE_MOTO_FILE, 3.03, 0, 0)] = anchor
        for bucket in (12, -12, 35, -65):
            pcm = bank._derive_engine_pcm(
                (audio.ENGINE_MOTO_FILE, 3.05, bucket, 0))
            self.assertTrue(pcm, bucket)
            self.assertNotEqual(pcm, anchor, bucket)

    def test_ancoras_moto_cobrem_faixa_alcancavel(self):
        # Regressão do bloqueante do juiz de código (94): a grade
        # antiga aquecia essenciais (1,705/3,0275) e extremos mal
        # posicionados (1,42 inalcançável, abaixo da lenta, e
        # 4,83); a maior parte da faixa não derivava de âncora
        # nenhuma e o tom subia em escada esperando composto.
        # Agora: âncoras só em ratios alcançáveis (lenta ao turbo
        # da moto, 1,22), fatores espaçados <=0,60, e a varredura
        # inteira deriva SÓ do conjunto do warmup.
        from kart_acessivel import audio
        ratios = audio._ENGINE_MOTO_ANCHOR_RATIOS
        factors = [audio._engine_key_for(r, 0, "moto")[1]
                   for r in ratios]
        self.assertEqual(ratios[0], 0.0)
        self.assertEqual(ratios[-1], get_vehicle("moto").turbo_factor)
        self.assertNotIn(1.42, factors)
        self.assertNotIn(4.83, factors)
        for low, high in zip(factors, factors[1:]):
            self.assertLessEqual(high - low, 0.60, (low, high))
        self.assertTrue(set(audio._ENGINE_MOTO_ESSENTIAL_RATIOS)
                        .issubset(ratios))
        # Preview do menu (0,55) deriva da âncora essencial 0,45.
        preview = audio._engine_key_for(0.55, 0, "moto")[1]
        essential = [audio._engine_key_for(r, 0, "moto")[1]
                     for r in audio._ENGINE_MOTO_ESSENTIAL_RATIOS]
        self.assertLessEqual(min(abs(preview - f) for f in essential),
                             0.30)
        # Só o conjunto do warmup em cache (PCM sintético nas
        # âncoras, nada mais): jogador e oponente perto derivam
        # o passo exato em toda a faixa, sem gerar composto.
        with mock.patch.dict(sys.modules, {"pygame": None}):
            bank = audio.SoundBank(volume=1.0)
        anchor_pcm = struct.pack("<hh", 8000, 8000) * 8192
        anchor_keys = {audio._engine_key_for(r, 0, "moto")
                       for r in ratios}
        for key in anchor_keys:
            bank._engine_pcm_cache[key] = anchor_pcm
            bank._pinned_engine_keys.add(key)
        sweep = [i / 100 for i in range(123)]  # ratio 0 -> 1,22
        for ratio in sweep:
            key = audio._engine_key_for(ratio, 0, "moto")
            self.assertTrue(bank._derive_engine_pcm(key),
                            f"jogador sem derivação: {key}")
        # Oponente perto (+-12): fator quantizado em 0,05, como
        # update_positional_engine pede; deriva da âncora do
        # jogador + EQ do balde em toda a faixa.
        opponent_keys = set()
        for ratio in sweep:
            factor = audio._engine_key_for(ratio, 0, "moto")[1]
            factor = round(round(factor / 0.05) * 0.05, 2)
            for bucket in (12, -12):
                opponent_keys.add(
                    (audio.ENGINE_MOTO_FILE, factor, bucket, 0))
        for key in sorted(opponent_keys):
            self.assertTrue(bank._derive_engine_pcm(key),
                            f"oponente sem derivação: {key}")
        # A varredura não gerou composto nenhum: o cache continua
        # sendo só o conjunto do warmup.
        self.assertEqual(set(bank._engine_pcm_cache), anchor_keys)


class RenderTest(unittest.TestCase):
    def test_malhas_distintas_e_orcamentos(self):
        from kart_acessivel import render3d
        for lod in range(3):
            kart = render3d.build_kart_mesh(lod=lod, include_wheels=True)
            moto = render3d.build_moto_mesh(lod=lod, include_wheels=True)
            self.assertLessEqual(
                len(moto.faces), render3d.MOTO_LOD_FACE_BUDGETS[lod])
            self.assertLessEqual(
                len(kart.faces), render3d.KART_LOD_FACE_BUDGETS[lod]
                if hasattr(render3d, "KART_LOD_FACE_BUDGETS") else 10 ** 9)

        def width(mesh):
            xs = [v[0] for v in mesh.vertices]
            return max(xs) - min(xs)

        kart0 = render3d.build_kart_mesh(lod=0, include_wheels=True)
        moto0 = render3d.build_moto_mesh(lod=0, include_wheels=True)
        self.assertLess(width(moto0), width(kart0) * 0.65)
        # Duas rodas em linha (x=0), contra quatro do kart.
        self.assertEqual(len(render3d.MOTO_WHEEL_LAYOUT), 2)
        self.assertTrue(all(w[0] == 0 for w in render3d.MOTO_WHEEL_LAYOUT))
        self.assertEqual(len(render3d.WHEEL_LAYOUT), 4)
        self.assertIn("moto", render3d.MODEL_BUILDERS)

    def test_kart_entry_normaliza_veiculo(self):
        from kart_acessivel import render3d
        entry_moto = render3d._kart_entry(
            {"name": "Ana", "vehicle": "moto"}, False, 0)
        entry_old = render3d._kart_entry({"name": "Bia"}, False, 1)
        entry_bad = render3d._kart_entry(
            {"name": "Caio", "vehicle": "foguete"}, False, 2)
        self.assertEqual(entry_moto["vehicle"], "moto")
        self.assertEqual(entry_old["vehicle"], "carro")
        self.assertEqual(entry_bad["vehicle"], "carro")


class _FakeSpeech:
    instances = []

    def __init__(self, rate=180, volume=1.0):
        self.rate, self.volume = rate, volume
        self.available = True
        self.backend_name = "fake"
        self.enabled = True
        self.is_speaking = False
        self.spoken = []
        _FakeSpeech.instances.append(self)

    def speak(self, text, interrupt=False, force=False, priority=None,
              **kwargs):
        self.spoken.append(str(text))
        return True

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        return self.enabled

    def set_rate(self, rate):
        self.rate = rate

    def set_volume(self, volume):
        self.volume = volume

    def stop(self):
        pass

    def shutdown(self):
        pass


class _FakeSounds:
    instances = []

    def __init__(self, volume=1.0, **kwargs):
        self.volume = volume
        self.current_music = None
        self.engine_calls = []
        _FakeSounds.instances.append(self)

    def __getattr__(self, name):
        def _noop(*args, **kwargs):
            return True
        return _noop

    def play(self, name, pan=0.0, volume=1.0):
        return True

    def play_music(self, name, fade_ms=800):
        self.current_music = name
        return True

    def stop_music(self, fade_ms=600):
        self.current_music = None
        return True

    def start_engine(self, vehicle=None):
        self.engine_calls.append(("start", vehicle))

    def update_engine(self, ratio, pan=0.0, vehicle=None):
        self.engine_calls.append(("update", ratio, vehicle))

    def stop_engine(self):
        self.engine_calls.append(("stop",))


class FluxoJogoTest(unittest.TestCase):
    def setUp(self):
        try:
            import pygame
        except Exception:
            self.skipTest("pygame indisponível")
        self.pygame = pygame
        from kart_acessivel import game as game_module
        self.game_module = game_module
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # Path.home() no Windows lê USERPROFILE, não HOME: sem
        # isolar os dois, a config salva vazava para a pasta real
        # do runner e o veículo de um teste (moto) contaminava o
        # próximo (menu abrindo em moto, ficha de 162 no lugar da
        # de 158) -- mesmo isolamento do test_game_smoke.
        self._saved_home = {key: os.environ.get(key)
                            for key in ("HOME", "USERPROFILE")}
        os.environ["HOME"] = self._tmp.name
        os.environ["USERPROFILE"] = self._tmp.name
        self.addCleanup(self._restore_home)
        _FakeSpeech.instances.clear()
        _FakeSounds.instances.clear()
        for name, fake in (("Speech", _FakeSpeech),
                           ("SoundBank", _FakeSounds)):
            patcher = mock.patch.object(game_module, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self._quit)

    def _restore_home(self):
        for key, value in self._saved_home.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _quit(self):
        try:
            self.pygame.quit()
        except Exception:
            pass

    def _spoken(self, game):
        # A fala do cliente coalesce/enfileira: o que ainda não saiu
        # pelo backend está no pendente/fila segura, e conta como
        # anúncio feito (sai no próximo flush).
        texts = list(game.speech.spoken)
        pending = getattr(game, "_speech_pending", None)
        if isinstance(pending, dict):
            texts.append(str(pending.get("text", "")))
        for item in getattr(game, "_speech_pending_queue", []) or []:
            if isinstance(item, dict):
                texts.append(str(item.get("text", "")))
        texts.append(str(getattr(game, "_last_speech_text", "") or ""))
        return " ".join(texts)

    def _press(self, game, key):
        game._on_key_down(self.pygame.event.Event(
            self.pygame.KEYDOWN, key=key, unicode="", mod=0))

    def _advance_preview(self, game):
        """Fala cala -> motor toca; motor expira -> ficha fala."""
        import time as _time
        game._speech_pending = None
        game._speech_pending_queue = []
        game._speech_busy_until = 0.0
        pending = game._vehicle_preview_pending
        self.assertIsNotNone(pending)
        pending["at"] = 0.0
        game._update_vehicle_preview(_time.monotonic())
        self.assertGreater(game._vehicle_preview_until, 0)
        game._update_vehicle_preview(_time.monotonic() + 2.0)
        self.assertEqual(game._vehicle_preview_until, 0)
        self.assertIsNone(game._vehicle_preview_pending)

    def test_fluxo_pista_veiculo_dificuldade_corrida_moto(self):
        gm = self.game_module
        game = gm.Game(smoke=False)
        game._set_accessibility(True, save=False)
        game._set_menu(gm.ST_TRACK, game._preselected_track_menu())
        self._press(game, self.pygame.K_RETURN)
        self.assertEqual(game.state, gm.ST_VEHICLE)
        self.assertEqual(game.menu.current.value, "carro")
        # Focar a moto: nome curto primeiro, SEM ficha nem motor
        # por cima da fala (preview enterrado era o defeito).
        self._press(game, self.pygame.K_DOWN)
        self.assertEqual(game.menu.current.value, "moto")
        spoken = self._spoken(game)
        self.assertIn("Moto Vento Falcão", spoken)
        self.assertNotIn("162 quilômetros por hora", spoken)
        self.assertNotIn(("start", "moto"), game.sounds.engine_calls)
        # Fala cala: motor da moto toca sozinho; expira: ficha fala.
        self._advance_preview(game)
        self.assertIn(("start", "moto"), game.sounds.engine_calls)
        self.assertIn("162 quilômetros por hora", self._spoken(game))
        self.assertIn("especialista", self._spoken(game))
        # Confirmar: preview para, escolha persiste, vai p/ dificuldade.
        self._press(game, self.pygame.K_RETURN)
        self.assertEqual(game.state, gm.ST_DIFFICULTY)
        self.assertEqual(game._vehicle_preview_until, 0)
        self.assertIn(("stop",), game.sounds.engine_calls)
        self.assertEqual(game.selected_vehicle, "moto")
        self.assertEqual(game.settings.vehicle, "moto")
        config = Path(self._tmp.name) / ".kart_acessivel" / "config.json"
        self.assertIn('"moto"', config.read_text(encoding="utf-8"))
        # Voltar da dificuldade cai no veículo (salvo focado), e do
        # veículo volta para a pista.
        self._press(game, self.pygame.K_ESCAPE)
        self.assertEqual(game.state, gm.ST_VEHICLE)
        self.assertEqual(game.menu.current.value, "moto")
        self._press(game, self.pygame.K_ESCAPE)
        self.assertEqual(game.state, gm.ST_TRACK)
        self.assertEqual(game._vehicle_preview_until, 0)
        # De novo até a corrida: jogador nasce de moto.
        self._press(game, self.pygame.K_RETURN)
        self.assertEqual(game.state, gm.ST_VEHICLE)
        self._press(game, self.pygame.K_RETURN)
        self.assertEqual(game.state, gm.ST_DIFFICULTY)
        self._press(game, self.pygame.K_RETURN)
        self.assertEqual(game.state, gm.ST_RACE)
        self.assertEqual(game.race.player.vehicle, "moto")
        view = game._race_view()
        self.assertEqual(view["vehicle"], "moto")
        self.assertEqual(
            sorted(o["vehicle"] for o in view["opponents"]),
            ["carro"] * 4 + ["moto"] * 3)
        spoken = self._spoken(game)
        self.assertIn("Moto Vento Falcão", spoken)

    def test_refoco_curto_e_tecla_i_repete_ficha(self):
        gm = self.game_module
        game = gm.Game(smoke=False)
        game._set_accessibility(True, save=False)
        game._set_menu(gm.ST_VEHICLE, game._preselected_vehicle_menu(),
                       announce=False)
        game._focus_vehicle_item(game.menu.current, title=True)
        self._advance_preview(game)  # carro: ficha ouvida
        self.assertIn("158 quilômetros por hora", self._spoken(game))
        # Vai à moto e volta: refoco do carro é curto, sem ficha.
        self._press(game, self.pygame.K_DOWN)
        self._advance_preview(game)
        game.speech.spoken.clear()
        self._press(game, self.pygame.K_UP)
        spoken = self._spoken(game)
        self.assertIn("Carro Lume Kart S", spoken)
        self.assertIn("Aperte I", spoken)
        self.assertNotIn("158 quilômetros por hora", spoken)
        self._advance_preview(game)
        self.assertNotIn("158 quilômetros por hora",
                         self._spoken(game))
        # Tecla I repete a ficha completa e depois o motor.
        game.speech.spoken.clear()
        self._press(game, self.pygame.K_i)
        self.assertIn("158 quilômetros por hora", self._spoken(game))
        self._advance_preview(game)
        self.assertIn(("start", "carro"), game.sounds.engine_calls)

    def test_mover_cancela_preview_pendente(self):
        gm = self.game_module
        game = gm.Game(smoke=False)
        game._set_accessibility(True, save=False)
        game._set_menu(gm.ST_VEHICLE, game._preselected_vehicle_menu(),
                       announce=False)
        game._focus_vehicle_item(game.menu.current, title=True)
        self._press(game, self.pygame.K_DOWN)  # cancela o do carro
        pending = game._vehicle_preview_pending
        self.assertEqual(pending["vehicle"], "moto")
        self._press(game, self.pygame.K_RETURN)  # confirma: cancela
        self.assertIsNone(game._vehicle_preview_pending)
        self.assertEqual(game._vehicle_preview_until, 0)

    def test_configuracoes_alterna_veiculo(self):
        gm = self.game_module
        game = gm.Game(smoke=False)
        game._set_accessibility(True, save=False)
        game.menu = game._make_settings_menu()
        game.state = gm.ST_SETTINGS
        items = game._menu_items(game.menu)
        index = next(i for i, item in enumerate(items)
                     if item.action == "settings_vehicle")
        game.menu.index = index
        game._adjust_setting(1)
        self.assertEqual(game.settings.vehicle, "moto")
        self.assertEqual(game.selected_vehicle, "moto")
        spoken = self._spoken(game)
        self.assertIn("Moto Vento Falcão", spoken)
        # Salva NA HORA, sem precisar sair das Configurações.
        config = Path(self._tmp.name) / ".kart_acessivel" / "config.json"
        self.assertIn('"moto"', config.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
