"""Etapa 5E Android: beep de curva audivel, motor mais baixo.

Causa raiz medida: o beep gerado era seno de 90 ms com envelope
linear ate zero e pico 9000/32767 (RMS ~-19 dBFS no PCM), tocado
a ~0,41 de canal = ~-27 dBFS, sob motor proprio+oponente+musica
a ~-20 dBFS. curve_hold/anuncio (assets crus, sem ganho proprio)
nasciam no mesmo buraco. Motor proprio a 0,35+0,55*ratio com
camada de kart por cima e oponente a ate 0,75 eram a cama alta
que o Juan relatou (moto e carro).

Estes testes provam disparo, lado, continuidade durante a curva,
sucesso (curve_end), erro (sair da pista), duck da cama, canal
reservado e os volumes antes/depois respeitando os volumes
separados (musica/efeitos/corrida).
"""

import array
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from eternal_android.game_audio import (  # noqa: E402
    GameAudio,
    _BEEP_PEAK,
    _BEEP_SECONDS,
    _CATEGORY_CAP,
    _CHANNEL_CEILING,
    _DUCK_FACTOR,
    _ENGINE_MOTO_FACTOR,
    _ENGINE_OPPONENT_BASE,
    _ENGINE_OPPONENT_SPAN,
    _ENGINE_OWN_BASE,
    _ENGINE_OWN_SPAN,
    _GUIDANCE_GAIN,
    _SPEECH_DUCK_FACTOR,
)
from eternal_android.race_logic import ContinuousCues  # noqa: E402
from eternal_android.settings_android import AndroidSettings  # noqa: E402


class FakeChannel:
    def __init__(self):
        self.volumes = []
        self.played = []
        self.stopped = False

    def set_volume(self, *args):
        self.volumes.append(args)

    def get_busy(self):
        return not self.stopped

    def stop(self):
        self.stopped = True

    def play(self, sound, loops=0):
        self.played.append(sound)
        return self


class FakeSound:
    def __init__(self, path=None, buffer=None):
        self.path = path
        self.buffer = buffer

    def play(self, loops=0):
        channel = FakeChannel()
        channel.played.append(self)
        return channel


class FakeMusic:
    def __init__(self):
        self.volume = None
        self.playing = False

    def load(self, path):
        pass

    def set_volume(self, volume):
        self.volume = volume

    def play(self, loops=0, fade_ms=0):
        self.playing = True

    def fadeout(self, ms):
        self.playing = False

    def get_busy(self):
        return self.playing


class FakeMixer:
    def __init__(self):
        self.music = FakeMusic()
        self.Sound = FakeSound
        self.channels = {}
        self.reserved = None

    def get_init(self):
        return (44100, -16, 2)

    def init(self, **kw):
        pass

    def set_num_channels(self, n):
        pass

    def set_reserved(self, n):
        self.reserved = n

    def get_num_channels(self):
        return 24

    def Channel(self, index):
        return self.channels.setdefault(index, FakeChannel())


class FakePygame:
    def __init__(self):
        self.mixer = FakeMixer()


def make_audio(settings=None):
    audio = GameAudio(FakePygame(), settings or AndroidSettings(),
                      assets_dir="/tmp")
    assert audio.init()
    return audio


class VolumesAntesDepoisTest(unittest.TestCase):
    def test_ducking_de_fala_atenua_e_restabelece_mix_por_tempo(self):
        audio = make_audio()
        full = audio._volume("race", 0.5)
        audio.duck()
        audio.update_ducking(0.06)
        self.assertLess(audio._speech_duck_level, 1.0)
        self.assertGreater(audio._speech_duck_level, _SPEECH_DUCK_FACTOR)
        self.assertLess(audio._volume("race", 0.5), full)
        audio.update_ducking(0.12)
        self.assertEqual(audio._speech_duck_level, _SPEECH_DUCK_FACTOR)
        audio.unduck()
        audio.update_ducking(0.12)
        self.assertEqual(audio._speech_duck_level, 1.0)
        self.assertAlmostEqual(audio._volume("race", 0.5), full)

    def test_motor_proprio_carro_e_moto_desceram(self):
        audio = make_audio()
        # Antes: 0,35+0,55*ratio (0,90 no maximo). Agora teto 0,55.
        self.assertAlmostEqual(_ENGINE_OWN_BASE + _ENGINE_OWN_SPAN, 0.55)
        audio.update_engine(1.0, 0.0, vehicle="carro")
        car = audio._engine_band_channels[2].volumes[-1][0]
        audio.update_engine(1.0, 0.0, vehicle="moto")
        moto = audio._engine_band_channels[2].volumes[-1][0]
        self.assertLess(moto, car)
        self.assertAlmostEqual(moto / car, _ENGINE_MOTO_FACTOR, places=6)
        # Canal do motor no padrao (race 0,6): bem abaixo do teto.
        self.assertLess(car, 0.30)

    def test_oponente_desceu(self):
        # Antes colado: 0,15+0,60=0,75. Agora 0,42 (moto menos).
        self.assertAlmostEqual(
            _ENGINE_OPPONENT_BASE + _ENGINE_OPPONENT_SPAN, 0.42)
        audio = make_audio()
        audio.update_engine(1.0, 0.0, opponents=[(0.0, 0.5, "carro")])
        opp_car = max(audio._opponent_channels[0].volumes[-1])
        audio.update_engine(1.0, 0.0, opponents=[(0.0, 0.5, "moto")])
        opp_moto = max(audio._opponent_channels[0].volumes[-1])
        self.assertLess(opp_moto, opp_car)
        self.assertLess(opp_car, 0.25)

    def test_musica_abaixo_do_motor_e_da_orientacao(self):
        settings = AndroidSettings()
        self.assertEqual(settings.music_volume, 0.4)  # antes 0,45
        self.assertEqual(_CATEGORY_CAP["music"], 0.55)  # antes 0,7
        audio = make_audio(settings)
        music = audio._volume("music")
        engine = audio._volume("race", _ENGINE_OWN_BASE
                               + _ENGINE_OWN_SPAN)
        beep = audio._volume("race", 1.0, name="curve")
        self.assertLess(music, engine)
        self.assertLess(engine, beep)
        self.assertLessEqual(beep, _CHANNEL_CEILING)

    def test_volumes_separados_respeitados(self):
        settings = AndroidSettings()
        settings.guidance_volume = 0.0
        audio = make_audio(settings)
        # Orientação zerada pelo jogador silencia beeps...
        self.assertEqual(audio._volume("race", 1.0, name="curve"), 0.0)
        # ...sem silenciar os motores, que têm seu controle próprio.
        self.assertGreater(audio._volume("race", 0.55), 0.0)
        settings.race_volume = 0.0
        self.assertEqual(audio._volume("race", 0.55), 0.0)
        settings.guidance_volume = 0.5
        self.assertGreater(audio._volume("race", 1.0, name="curve"), 0.0)
        # ...sem mexer na musica; e o teto final nunca estoura.
        self.assertGreater(audio._volume("music"), 0.0)
        settings.race_volume = 1.0
        for name in _GUIDANCE_GAIN:
            self.assertLessEqual(
                audio._volume("race", 1.0, name=name),
                _CHANNEL_CEILING, name)
        # Piso: pedido fraco de orientacao nasce audivel.
        settings.race_volume = 0.6
        self.assertGreater(
            audio._volume("race", 0.2, name="curve_hold"),
            audio._volume("race", 0.55))  # acima do motor no maximo


class BeepTest(unittest.TestCase):
    def test_pcm_sustentado_e_mais_alto(self):
        audio = make_audio()
        sound = audio._make_beep()
        samples = array.array("h")
        samples.frombytes(sound.buffer)
        left = samples[0::2]
        self.assertAlmostEqual(len(left) / 44100, _BEEP_SECONDS,
                               places=3)
        peak = max(abs(v) for v in left)
        self.assertLessEqual(peak, _BEEP_PEAK)
        self.assertGreater(peak, 9000)  # pico antigo
        rms_db = 20 * math.log10(
            math.sqrt(sum(v * v for v in left) / len(left)) / 32768)
        # Antes ~-19 dBFS (envelope linear); agora sustentado.
        self.assertGreater(rms_db, -13.0)

    def test_lado_certo_e_canal_reservado(self):
        audio = make_audio()
        self.assertEqual(audio.pygame.mixer.reserved, 2)
        self.assertTrue(audio.curve_beep(pan=0.9, urgency=0.9))
        channel = audio.pygame.mixer.channels[0]
        left, right = channel.volumes[-1]
        self.assertGreater(right, left * 2)  # curva a direita
        self.assertIs(audio._beep_channel, channel)
        self.assertTrue(audio.curve_beep(pan=-0.9, urgency=0.9))
        left, right = channel.volumes[-1]
        self.assertGreater(left, right * 2)  # curva a esquerda

    def test_duck_da_cama_e_restaura(self):
        audio = make_audio()
        audio.play_music("race")
        full = audio.pygame.mixer.music.volume
        self.assertTrue(audio.curve_beep(pan=0.5, urgency=0.5))
        self.assertAlmostEqual(
            audio.pygame.mixer.music.volume, full * _DUCK_FACTOR)
        # Motor tambem abaixa enquanto o duck dura...
        audio.update_engine(1.0, 0.0)
        ducked = audio._engine_band_channels[2].volumes[-1][0]
        for _ in range(30):
            audio.update_engine(1.0, 0.0)
        restored = audio._engine_band_channels[2].volumes[-1][0]
        self.assertLess(ducked, restored)
        self.assertAlmostEqual(
            audio.pygame.mixer.music.volume, full)


class _Player:
    lateral = 0.0
    speed = 30.0
    item = None
    drifting = False
    drift_charge = 0.0
    slide = 0.0
    slipstream_factor = 1.0


class _Race:
    state = "racing"
    opponents = []

    def __init__(self):
        self.player = _Player()


def curve_cue(side=1, interval=0.40, announcing=False, curve=1):
    return {
        "in_curve": True, "current_curve": 0.8 * curve,
        "beep_interval": interval, "guidance_side": side,
        "guidance_magnitude": 0.8, "guidance_urgency": 0.8,
        "guidance_proximity": 1.0, "guidance_announcing": announcing,
        "distance": 0.0, "next_item_box": {},
    }


class CuesContinuidadeTest(unittest.TestCase):
    def run_cues(self, seconds, cue_fn):
        cues = ContinuousCues()
        race = _Race()
        actions = []
        t = 0.0
        while t < seconds:
            for action in cues.update(t, race, cue_fn(t)):
                actions.append((t, action))
            t += 1.0 / 60.0
        return actions

    def test_pulso_continuo_durante_curva_com_correcao(self):
        # Correcao pedindo virar para a ESQUERDA (-1) dentro de
        # curva para a DIREITA (+0,8): o pulso continuo do lado da
        # curva nao pode sumir (antes so existia sem intervalo).
        cue = curve_cue(side=-1, curve=1)
        actions = self.run_cues(5.0, lambda t: dict(cue))
        beeps = [a for _t, a in actions if a[0] == "beep"]
        holds = [a for _t, a in actions
                 if a[0] == "sound" and a[1] == "curve_hold"]
        self.assertGreaterEqual(len(beeps), 10)   # correcao continua
        self.assertGreaterEqual(len(holds), 5)    # pulso continuo
        self.assertTrue(all(a[1] < 0 for a in beeps))   # lado de virar
        self.assertTrue(all(a[2] > 0 for a in holds))   # lado da curva
        # Sem bip dobrado: nenhum hold colado (<0,18 s) num beep.
        beep_times = [t for t, a in actions if a[0] == "beep"]
        for t, a in actions:
            if a[0] == "sound" and a[1] == "curve_hold":
                self.assertTrue(
                    all(abs(t - bt) >= 0.17 for bt in beep_times))

    def test_lado_troca_com_a_curva(self):
        actions = self.run_cues(
            6.0, lambda t: curve_cue(
                side=1 if t < 3.0 else -1, interval=None,
                curve=1 if t < 3.0 else -1))
        holds = [(t, a) for t, a in actions
                 if a[0] == "sound" and a[1] == "curve_hold"]
        self.assertTrue(any(a[2] > 0 for t, a in holds if t < 3.0))
        self.assertTrue(any(a[2] < 0 for t, a in holds if t >= 3.0))

    def test_sucesso_e_erro_audiveis(self):
        cues = ContinuousCues()
        race = _Race()
        # Entra na curva, fica 2 s, sai limpo: curve_end (sucesso).
        actions = []
        t = 0.0
        while t < 2.0:
            actions += cues.update(t, race, curve_cue(interval=None))
            t += 1.0 / 60.0
        out = dict(curve_cue(interval=None), in_curve=False,
                   current_curve=0.0, distance=200.0)
        actions += cues.update(t, race, out)
        success = [a for a in actions
                   if a[0] == "sound" and a[1] == "curve_end"]
        self.assertEqual(len(success), 1)
        self.assertEqual(success[0][3], 1.0)
        # Sair da pista: erro proprio na transicao, lado de voltar.
        race.player.lateral = 1.3
        actions = cues.update(t + 1.0, race, out)
        errors = [a for a in actions
                  if a[0] == "sound" and a[1] == "error"]
        self.assertEqual(len(errors), 1)
        self.assertLess(errors[0][2], 0)  # voltar para a esquerda
        self.assertEqual(errors[0][3], 1.0)
        race.player.lateral = 0.0


if __name__ == "__main__":
    unittest.main()
