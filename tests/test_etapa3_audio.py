"""Etapa 3 -- audio/sonoplastia (plano 27/12, secao 8).

Medicoes no PCM real: mapa semantico completo, anuncio de curva
com timbre distinto da correcao, bip de correcao fora da banda
forte do motor, taper anti-fadiga sem atenuar informacao nova.
"""

import array
import math
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel.audio import (  # noqa: E402
    OPPONENT_PITCHES,
    SOUND_DESCRIPTIONS,
    SOUND_FILES,
    SOUND_SEMANTIC_MAP,
    SoundBank,
)

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "assets" / "audio"
SR = 44100


def _centroid_and_bands(pcm):
    samples = array.array("h")
    samples.frombytes(pcm[:len(pcm) - (len(pcm) % 4)])
    mono = [(samples[i] + samples[i + 1]) / 2.0
            for i in range(0, len(samples), 2)]
    # DFT grosseira por bandas (Goertzel em grade log) -- suficiente
    # para centroide/banda sem numpy no CI.
    total = 0.0
    weighted = 0.0
    bands = {"low": 0.0, "mid": 0.0, "high": 0.0}
    freq = 80.0
    while freq < 12000:
        re = im = 0.0
        step = 2 * math.pi * freq / SR
        for n, value in enumerate(mono):
            re += value * math.cos(step * n)
            im -= value * math.sin(step * n)
        power = re * re + im * im
        total += power
        weighted += freq * power
        if freq < 800:
            bands["low"] += power
        elif freq < 2000:
            bands["mid"] += power
        else:
            bands["high"] += power
        freq *= 1.12
    return weighted / total, {k: v / total for k, v in bands.items()}


class Etapa3AAnuncioCorrecaoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        cls.pygame = pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(44100, -16, 2, 512)
        cls.bank = SoundBank(volume=1.0, audio_dir=str(AUDIO_DIR))

    def test_mapa_semantico_completo_e_consistente(self):
        for name, entry in SOUND_SEMANTIC_MAP.items():
            self.assertIn(name, SOUND_FILES)
            self.assertIn(name, SOUND_DESCRIPTIONS)
            self.assertTrue(entry["significado"])
            self.assertIn(entry["urgencia"], (1, 2, 3))
            for other in entry["distinguir_de"]:
                self.assertIn(other, SOUND_FILES)
                if SOUND_FILES[name] == SOUND_FILES[other]:
                    # Família intencional da 5A: item de oponente
                    # é o MESMO arquivo do item próprio com tom
                    # deslocado (identidade medida nos dois
                    # métodos de similaridade) -- só vale com
                    # pitch de oponente declarado e != 1.
                    pitch = OPPONENT_PITCHES.get(name, 1.0)
                    self.assertTrue(
                        name.startswith("opponent_")
                        and pitch != 1.0,
                        f"{name} e {other} compartilham arquivo "
                        "sem pitch de oponente")
        # Escudo e oleo: significados opostos, arquivos distintos.
        self.assertIn("oil", SOUND_SEMANTIC_MAP["shield"]
                      ["distinguir_de"])
        self.assertIn("curve", SOUND_SEMANTIC_MAP["curve_announce"]
                      ["distinguir_de"])

    def test_anuncio_distinto_da_correcao(self):
        announce = self.bank._effect_pcm("curve_announce")
        correction = self.bank._effect_pcm("curve")
        self.assertTrue(announce and correction)
        # Envelope: anuncio duplo e mais longo; correcao curta.
        self.assertGreater(len(announce), len(correction) * 1.8)
        cent_a, bands_a = _centroid_and_bands(announce)
        cent_c, bands_c = _centroid_and_bands(correction)
        # Timbres separados: correcao bem mais brilhante que o
        # anuncio suave (centroide e energia acima de 2 kHz).
        self.assertGreater(cent_c, cent_a)
        self.assertGreater(bands_c["high"], bands_a["high"] * 2)
        # Correcao fora da banda forte do motor (<800 Hz): a maior
        # parte da energia esta acima de 800 Hz.
        self.assertLess(bands_c["low"], 0.20)
        self.assertGreater(cent_c, 1600.0)

    def test_fadiga_recua_repetido_mas_nao_informacao_nova(self):
        with mock.patch.dict(sys.modules, {"pygame": None}):
            bank = SoundBank(volume=1.0)
        factor = 1.0
        for i in range(14):
            factor = bank._fatigue_factor(
                "curve", 0.8, 0.7, 100.0 + i * 0.34)
        # Repeticao estavel recua ate o piso de -2,5 dB.
        self.assertLessEqual(factor, 0.80)
        self.assertGreaterEqual(factor, 0.75)
        # Troca de lado: bip cheio na hora.
        self.assertEqual(
            bank._fatigue_factor("curve", -0.8, 0.7, 105.0), 1.0)
        # Correcao forte nunca recua abaixo de -1,1 dB.
        for i in range(14):
            factor = bank._fatigue_factor(
                "curve", -0.9, 0.95, 110.0 + i * 0.34)
        self.assertGreaterEqual(factor, 0.88)


if __name__ == "__main__":
    unittest.main()


class Etapa3BHierarquiaTest(unittest.TestCase):
    def test_item_mais_alto_e_musica_fora_do_enterrado(self):
        import math
        from kart_acessivel.audio import MUSIC_GAIN, SOUND_TARGET_RMS_DB
        # Item +1..1,5 dB sobre a base ef80256.
        self.assertGreaterEqual(SOUND_TARGET_RMS_DB["item_used"], -13.1)
        self.assertGreaterEqual(SOUND_TARGET_RMS_DB["item_box"], -13.4)
        self.assertGreaterEqual(SOUND_TARGET_RMS_DB["item_near"], -12.9)
        # Countdown/re nao mais graves demais no alvo.
        self.assertGreaterEqual(SOUND_TARGET_RMS_DB["countdown"], -14.0)
        self.assertGreaterEqual(SOUND_TARGET_RMS_DB["reverse_beep"], -15.0)
        # Musica de corrida: arquivo -16,6..-16,1 LUFS integrado
        # (ffmpeg loudnorm) x ganho => canal acima de -27 LUFS,
        # fora dos ~-30 enterrados, abaixo do motor (~-17,5).
        for file_lufs in (-16.57, -16.13, -16.19):
            channel = file_lufs + 20 * math.log10(MUSIC_GAIN["race"])
            self.assertGreater(channel, -29.0)  # fora dos ~-30 enterrados
            self.assertLess(channel, -23.0)
        # Duck de voz mais fundo compensa a cama mais presente.
        self.assertLessEqual(SoundBank.DUCK_FACTOR_MUSIC, 0.22)


class Etapa3CIdentidadeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Etapa3AAnuncioCorrecaoTest.setUpClass.__func__(cls)

    def test_escudo_e_oleo_timbres_opostos(self):
        shield = self.bank._effect_pcm("shield")
        oil = self.bank._effect_pcm("oil")
        cent_s, bands_s = _centroid_and_bands(shield)
        cent_o, bands_o = _centroid_and_bands(oil)
        # Clang metalico brilhante contra respingo escuro.
        self.assertGreater(cent_s, cent_o * 1.5)
        self.assertGreater(bands_s["high"], bands_o["high"] * 3)

    def test_menu_loop_longo_e_motor_de_kart(self):
        from kart_acessivel.audio import (
            MUSIC_FILES, MUSIC_RACE_FILES, _ENGINE_KART_LAYER_GAIN,
            _engine_target_hz)
        self.assertNotEqual(MUSIC_FILES["menu"], MUSIC_FILES["intro"])
        self.assertNotIn(MUSIC_FILES["menu"], MUSIC_RACE_FILES)
        info = self.pygame.mixer.Sound(
            str(AUDIO_DIR / MUSIC_FILES["menu"]))
        self.assertGreater(info.get_length(), 60.0)
        # Escala de kart: lenta alta, maxima aguda, monotona.
        self.assertAlmostEqual(_engine_target_hz(0.0), 120.0, delta=1)
        self.assertAlmostEqual(_engine_target_hz(1.0), 300.0, delta=1)
        self.assertGreaterEqual(_engine_target_hz(1.3), 360.0)
        self.assertGreaterEqual(_ENGINE_KART_LAYER_GAIN, 0.40)
