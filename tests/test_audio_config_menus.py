"""Testes de áudio, configurações e menus do Eternal Cart.

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -v

Tudo headless: nenhum teste precisa de placa de som, sintetizador de voz,
pygame ou interface gráfica. Para garantir silêncio mesmo numa máquina com
TTS/pygame instalados, os testes de ``Speech``/``SoundBank`` simulam a
ausência desses backends (é exatamente o caminho de degradação graciosa
que o jogo usa sem áudio).
"""

import array
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Permite rodar a suíte de qualquer diretório, não só da raiz do projeto.
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel import menus
from kart_acessivel.audio import (
    SOUND_DESCRIPTIONS,
    SoundBank,
    Speech,
    generate_tone,
    pan_pcm,
)
from kart_acessivel.config import DEFAULT_KEYS, Settings, default_config_path
from kart_acessivel.menus import Menu, MenuItem, TUTORIAL_PAGES
from kart_acessivel.track import get_tracks


def stereo_samples(pcm):
    """Desempacota PCM 16-bit estéreo em duas listas (esquerda, direita)."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if sys.byteorder != "little":
        samples.byteswap()
    return list(samples[0::2]), list(samples[1::2])


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def zero_crossings(values):
    return sum(
        1 for a, b in zip(values, values[1:]) if (a < 0) != (b < 0)
    )


class GenerateToneTest(unittest.TestCase):
    def test_size_and_format(self):
        pcm = generate_tone(440, 0.1)
        self.assertIsInstance(pcm, bytes)
        # 0,1 s a 44100 Hz = 4410 quadros estéreo de 16 bits (4 bytes cada).
        self.assertEqual(len(pcm), round(0.1 * 44100) * 4)
        left, right = stereo_samples(pcm)
        self.assertEqual(len(left), 4410)
        self.assertEqual(len(right), 4410)
        # O mesmo sinal vai para os dois canais (pan é aplicado depois).
        self.assertEqual(left, right)
        # Volume padrão 0.5: audível, sem estourar o teto de 16 bits.
        peak = max(abs(v) for v in left)
        self.assertGreater(peak, 10000)
        self.assertLessEqual(peak, 32767)
        self.assertGreater(rms(left), 1000)

    def test_duration_and_sample_rate_scale_size(self):
        short = generate_tone(440, 0.1)
        long = generate_tone(440, 0.2)
        self.assertEqual(len(long), 2 * len(short))
        half_rate = generate_tone(440, 0.1, sample_rate=22050)
        self.assertEqual(len(half_rate), len(short) // 2)
        self.assertEqual(generate_tone(440, 0), b"")
        self.assertEqual(generate_tone(440, -1.0), b"")

    def test_frequency_changes_the_waveform(self):
        low, _ = stereo_samples(generate_tone(220, 0.2))
        high, _ = stereo_samples(generate_tone(880, 0.2))
        # 220 Hz em 0,2 s ≈ 88 cruzamentos de zero; 880 Hz, o quádruplo.
        self.assertTrue(70 <= zero_crossings(low) <= 110,
                        zero_crossings(low))
        self.assertGreater(zero_crossings(high), 3 * zero_crossings(low))
        self.assertNotEqual(generate_tone(220, 0.1), generate_tone(880, 0.1))

    def test_volume_controls_amplitude(self):
        silent, _ = stereo_samples(generate_tone(440, 0.05, volume=0.0))
        self.assertTrue(all(v == 0 for v in silent))
        quiet, _ = stereo_samples(generate_tone(440, 0.05, volume=0.25))
        loud, _ = stereo_samples(generate_tone(440, 0.05, volume=1.0))
        self.assertGreater(max(abs(v) for v in loud),
                           3 * max(abs(v) for v in quiet))

    def test_waveforms_slide_and_determinism(self):
        sine = generate_tone(440, 0.1)
        self.assertEqual(sine, generate_tone(440, 0.1))
        for wave in ("square", "saw", "noise"):
            with self.subTest(wave=wave):
                pcm = generate_tone(440, 0.1, wave=wave)
                self.assertEqual(len(pcm), len(sine))
                left, _ = stereo_samples(pcm)
                self.assertGreater(rms(left), 1000)
        sliding = generate_tone(300, 0.2, slide_to=900)
        self.assertEqual(len(sliding), len(generate_tone(300, 0.2)))
        self.assertNotEqual(sliding, generate_tone(300, 0.2))


class PanPcmTest(unittest.TestCase):
    def setUp(self):
        self.pcm = generate_tone(440, 0.1, volume=0.8)
        self.left, self.right = stereo_samples(self.pcm)

    def test_center_keeps_signal_unchanged(self):
        self.assertEqual(pan_pcm(self.pcm, 0.0), self.pcm)

    def test_full_left_silences_right_channel(self):
        left, right = stereo_samples(pan_pcm(self.pcm, -1.0))
        self.assertEqual(left, self.left)  # canal esquerdo intacto
        self.assertTrue(all(v == 0 for v in right))
        self.assertGreater(rms(left), 0)
        self.assertEqual(rms(right), 0.0)

    def test_full_right_silences_left_channel(self):
        left, right = stereo_samples(pan_pcm(self.pcm, 1.0))
        self.assertEqual(right, self.right)  # canal direito intacto
        self.assertTrue(all(v == 0 for v in left))
        self.assertGreater(rms(right), 0)
        self.assertEqual(rms(left), 0.0)

    def test_partial_pan_attenuates_opposite_channel(self):
        left, right = stereo_samples(pan_pcm(self.pcm, -0.5))
        self.assertAlmostEqual(rms(right), rms(self.right) / 2.0, delta=2.0)
        self.assertAlmostEqual(rms(left), rms(self.left), delta=2.0)
        left, right = stereo_samples(pan_pcm(self.pcm, 0.5))
        self.assertAlmostEqual(rms(left), rms(self.left) / 2.0, delta=2.0)
        self.assertAlmostEqual(rms(right), rms(self.right), delta=2.0)

    def test_pan_is_clamped_and_size_preserved(self):
        self.assertEqual(pan_pcm(self.pcm, 5.0), pan_pcm(self.pcm, 1.0))
        self.assertEqual(pan_pcm(self.pcm, -5.0), pan_pcm(self.pcm, -1.0))
        for pan in (-1.0, -0.3, 0.0, 0.3, 1.0):
            self.assertEqual(len(pan_pcm(self.pcm, pan)), len(self.pcm))
        self.assertEqual(pan_pcm(b"", 0.5), b"")
        # Byte/quadro incompleto no fim é descartado, sem exceção.
        self.assertEqual(len(pan_pcm(self.pcm + b"\x01\x02", 0.5)),
                         len(self.pcm))


class SpeechHeadlessTest(unittest.TestCase):
    def make_silent_speech(self):
        """Speech sem nenhum backend de TTS (pyttsx3 e comandos ausentes)."""
        with mock.patch.dict(sys.modules, {"pyttsx3": None}), \
                mock.patch("kart_acessivel.audio.shutil.which",
                           return_value=None):
            return Speech(rate=180, volume=0.8)

    def test_speech_without_backend_never_raises(self):
        speech = self.make_silent_speech()
        try:
            self.assertFalse(speech.available)
            self.assertTrue(speech.speak("Curva para a esquerda"))
            self.assertEqual(speech.last_text, "Curva para a esquerda")
            self.assertTrue(speech.speak("Nova fala", interrupt=True))
            self.assertEqual(speech.last_text, "Nova fala")
            self.assertFalse(speech.speak(""))
            self.assertFalse(speech.speak(None))
            speech.set_rate(250)
            speech.set_rate("rápido demais")  # inválido: mantém um valor são
            speech.set_volume(2.0)  # fora da faixa: limitado, sem exceção
            speech.set_volume("alto")
            speech.stop()
            self.assertFalse(speech.is_speaking)
        finally:
            speech.shutdown()

    def test_speech_construction_is_safe_on_this_machine(self):
        # Sem falar nada: só construir/encerrar não pode travar nem lançar,
        # haja ou não TTS instalado.
        speech = Speech()
        try:
            self.assertIsInstance(speech.available, bool)
        finally:
            speech.shutdown()


class SoundBankHeadlessTest(unittest.TestCase):
    def make_silent_bank(self):
        """SoundBank sem pygame (o caminho headless do jogo)."""
        with mock.patch.dict(sys.modules, {"pygame": None}):
            return SoundBank(volume=0.8)

    def test_sound_bank_without_pygame_is_safe_no_op(self):
        bank = self.make_silent_bank()
        self.assertFalse(bank.available)
        for name in SOUND_DESCRIPTIONS:
            self.assertFalse(bank.play(name), name)
        self.assertFalse(bank.play("som_que_nao_existe"))
        self.assertFalse(bank.play("curve", pan=-1.0))
        self.assertFalse(bank.play("curve", pan=1.0, volume=0.5))
        bank.set_volume(0.5)
        bank.set_volume("alto")
        bank.start_engine()
        bank.update_engine(0.0)
        bank.update_engine(1.0, pan=0.5)
        bank.update_engine("rápido")
        bank.stop_engine()
        bank.stop_all()

    # Nota: não construímos um SoundBank "de verdade" aqui de propósito --
    # numa máquina com pygame isso importaria o pygame e tentaria abrir o
    # dispositivo de som, e esta suíte deve rodar sem pygame e em silêncio.
    # O caminho sem pygame acima é o comportamento headless esperado.

    def test_sound_descriptions_cover_the_game_events(self):
        expected = {
            "menu_move", "menu_select", "menu_back", "countdown", "go",
            "curve", "item_box", "item_used", "collision", "offroad",
            "lap", "finish", "error",
        }
        self.assertTrue(expected.issubset(SOUND_DESCRIPTIONS),
                        expected - set(SOUND_DESCRIPTIONS))
        for name, description in SOUND_DESCRIPTIONS.items():
            with self.subTest(sound=name):
                self.assertTrue(description.strip())


class SettingsTest(unittest.TestCase):
    def test_defaults_are_valid(self):
        settings = Settings()
        self.assertEqual(settings.difficulty, "normal")
        self.assertGreaterEqual(settings.laps, 1)
        self.assertTrue(0.0 <= settings.voice_volume <= 1.0)
        self.assertTrue(0.0 <= settings.fx_volume <= 1.0)
        self.assertEqual(settings.keys, DEFAULT_KEYS)
        self.assertIsNot(settings.keys, DEFAULT_KEYS)

    def test_validate_clamps_out_of_range_values(self):
        settings = Settings(
            voice_volume=5.0,
            fx_volume=-1.0,
            speech_rate=9999,
            laps=0,
            difficulty="impossível",
            track_index=-3,
            server_port=70000,
            player_name="  Ana  ",
        )
        self.assertEqual(settings.voice_volume, 1.0)
        self.assertEqual(settings.fx_volume, 0.0)
        self.assertEqual(settings.speech_rate, 400)
        self.assertEqual(settings.laps, 1)
        self.assertEqual(settings.difficulty, "normal")
        self.assertEqual(settings.track_index, 0)
        self.assertEqual(settings.server_port, 65535)
        self.assertEqual(settings.player_name, "Ana")

        # validate() também corrige valores alterados depois da criação.
        settings.voice_volume = -2.0
        settings.laps = 999
        settings.difficulty = "dificil"
        self.assertIs(settings.validate(), settings)
        self.assertEqual(settings.voice_volume, 0.0)
        self.assertEqual(settings.laps, 20)
        self.assertEqual(settings.difficulty, "dificil")

    def test_validate_tolerates_wrong_types(self):
        settings = Settings.from_dict({
            "voice_volume": "alto",
            "speech_rate": None,
            "laps": "três",
            "difficulty": 42,
            "keys": "não é um dicionário",
            "chave_desconhecida": True,
        })
        self.assertEqual(settings.voice_volume, 1.0)
        self.assertEqual(settings.speech_rate, 180)
        self.assertEqual(settings.laps, 3)
        self.assertEqual(settings.difficulty, "normal")
        self.assertEqual(settings.keys, DEFAULT_KEYS)
        self.assertEqual(Settings.from_dict(None), Settings())
        self.assertEqual(Settings.from_dict("lixo"), Settings())

    def test_keys_merge_with_defaults(self):
        settings = Settings(keys={"accelerate": "W", "voar": "f",
                                  "brake": "  "})
        self.assertEqual(settings.keys["accelerate"], "w")
        self.assertNotIn("voar", settings.keys)
        self.assertEqual(settings.keys["brake"], DEFAULT_KEYS["brake"])
        self.assertEqual(set(settings.keys), set(DEFAULT_KEYS))

    def test_save_and_load_round_trip(self):
        original = Settings(
            voice_volume=0.4,
            fx_volume=0.7,
            speech_rate=220,
            laps=5,
            difficulty="dificil",
            track_index=2,
            keys={"accelerate": "w", "use_item": "e"},
            server_address="192.168.0.10",
            server_port=9000,
            player_name="Ana",
        )
        with tempfile.TemporaryDirectory() as tmp:
            # save cria as pastas que faltam.
            path = Path(tmp) / "pasta" / "config.json"
            saved_to = original.save(path)
            self.assertEqual(saved_to, path)
            self.assertTrue(path.is_file())
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["player_name"], "Ana")
            self.assertEqual(payload["difficulty"], "dificil")
            self.assertEqual(payload["keys"]["accelerate"], "w")

            loaded = Settings.load(path)
            self.assertEqual(loaded, original)
            self.assertEqual(loaded.to_dict(), original.to_dict())
            # O dicionário é serializável em JSON sem truques.
            json.dumps(loaded.to_dict())

    def test_load_missing_or_corrupt_file_returns_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nao-existe.json"
            self.assertEqual(Settings.load(missing), Settings())
            corrupt = Path(tmp) / "config.json"
            corrupt.write_text("{isto não é json", encoding="utf-8")
            self.assertEqual(Settings.load(corrupt), Settings())
            corrupt.write_text('["lista", "não", "objeto"]', encoding="utf-8")
            self.assertEqual(Settings.load(corrupt), Settings())

    def test_default_config_path(self):
        path = default_config_path()
        self.assertEqual(path.name, "config.json")
        self.assertEqual(path.parent.name, ".kart_acessivel")


class MenuTest(unittest.TestCase):
    def make_menu(self):
        return Menu("Teste", [
            MenuItem("Primeiro", "one", description="O primeiro item."),
            MenuItem("Segundo", "two"),
            MenuItem("Terceiro", "three"),
        ])

    def test_navigation_is_circular(self):
        menu = self.make_menu()
        self.assertEqual(len(menu), 3)
        self.assertEqual(menu.index, 0)
        self.assertEqual(menu.current.label, "Primeiro")

        self.assertEqual(menu.move(1).label, "Segundo")
        self.assertEqual(menu.move(1).label, "Terceiro")
        self.assertEqual(menu.move(1).label, "Primeiro")  # dá a volta
        self.assertEqual(menu.move(-1).label, "Terceiro")  # volta pelo fim
        self.assertEqual(menu.move(-1).label, "Segundo")
        self.assertEqual(menu.move(0).label, "Segundo")
        self.assertEqual(menu.move(3).label, "Segundo")  # volta completa
        self.assertEqual(menu.move(-4).label, "Primeiro")

    def test_announcement_says_title_position_and_label(self):
        menu = self.make_menu()
        announcement = menu.announcement()
        self.assertIn("Teste", announcement)
        self.assertIn("Item 1 de 3", announcement)
        self.assertIn("Primeiro", announcement)
        self.assertIn("O primeiro item.", announcement)

        menu.move(1)
        announcement = menu.announcement()
        self.assertIn("Item 2 de 3", announcement)
        self.assertIn("Segundo", announcement)

        menu.move(-1)
        menu.move(-1)  # circular: cai no último
        announcement = menu.announcement()
        self.assertIn("Item 3 de 3", announcement)
        self.assertIn("Terceiro", announcement)

    def test_empty_menu_and_set_items(self):
        menu = Menu("Vazio", [])
        self.assertEqual(len(menu), 0)
        self.assertIsNone(menu.current)
        self.assertIsNone(menu.move(1))
        self.assertIn("Vazio", menu.announcement())

        menu = self.make_menu()
        menu.move(2)
        menu.set_items([MenuItem("Único", "only")])
        self.assertEqual(menu.index, 0)
        self.assertEqual(menu.current.label, "Único")
        menu.set_items([])
        self.assertIsNone(menu.current)
        self.assertEqual(menu.index, 0)


class MenuConstructorsTest(unittest.TestCase):
    def assert_usable_menu(self, menu, min_items=3):
        self.assertIsInstance(menu, Menu)
        self.assertGreaterEqual(len(menu), min_items)
        self.assertTrue(menu.title.strip())
        labels = [item.label for item in menu.items]
        self.assertTrue(all(label.strip() for label in labels))
        self.assertEqual(len(labels), len(set(labels)))
        announcement = menu.announcement()
        self.assertIn(menu.title, announcement)
        self.assertIn(labels[0], announcement)
        # Navegar a volta inteira retorna ao primeiro item.
        for _ in range(len(menu)):
            menu.move(1)
        self.assertEqual(menu.current.label, labels[0])
        return menu

    def test_main_menu(self):
        menu = self.assert_usable_menu(menus.main_menu())
        actions = [item.action for item in menu.items]
        for expected in ("play_offline", "play_online", "tutorial",
                         "settings", "quit"):
            self.assertIn(expected, actions)

    def test_track_menu_lists_every_track(self):
        tracks = get_tracks()
        menu = self.assert_usable_menu(menus.track_menu(tracks),
                                       min_items=len(tracks))
        self.assertEqual([item.label for item in menu.items],
                         [track.name for track in tracks])
        self.assertEqual([item.value for item in menu.items],
                         list(range(len(tracks))))
        for item, track in zip(menu.items, tracks):
            self.assertEqual(item.description, track.description)

    def test_difficulty_menu(self):
        menu = self.assert_usable_menu(menus.difficulty_menu())
        self.assertEqual([item.value for item in menu.items],
                         ["facil", "normal", "dificil"])

    def test_pause_and_online_menus(self):
        pause = self.assert_usable_menu(menus.pause_menu())
        self.assertIn("resume", [item.action for item in pause.items])
        online = self.assert_usable_menu(menus.online_menu())
        actions = [item.action for item in online.items]
        self.assertIn("create_room", actions)
        self.assertIn("join_room", actions)

    def test_settings_menu_reflects_current_values(self):
        settings = Settings(voice_volume=0.5, laps=7, difficulty="facil",
                            player_name="Ana", server_port=9000)
        menu = self.assert_usable_menu(menus.settings_menu(settings))
        labels = " | ".join(item.label for item in menu.items)
        self.assertIn("50 por cento", labels)
        self.assertIn("7", labels)
        self.assertIn("Fácil", labels)
        self.assertIn("Ana", labels)
        self.assertIn("9000", labels)
        self.assertTrue(
            all(item.action.startswith("settings_") for item in menu.items)
        )


class TutorialTest(unittest.TestCase):
    def test_tutorial_pages_are_not_empty(self):
        self.assertGreaterEqual(len(TUTORIAL_PAGES), 5)
        for page in TUTORIAL_PAGES:
            self.assertIsInstance(page, str)
            self.assertGreater(len(page.strip()), 50)

    def test_tutorial_covers_controls_and_gameplay(self):
        text = " ".join(TUTORIAL_PAGES).lower()
        for topic in ("acelera", "freia", "esquerda", "direita", "item",
                      "curva", "volta", "online", "menu"):
            with self.subTest(topic=topic):
                self.assertIn(topic, text)
        # O texto completo junta as páginas sem perder nenhuma.
        self.assertIn(TUTORIAL_PAGES[0], menus.TUTORIAL_TEXT)
        self.assertIn(TUTORIAL_PAGES[-1], menus.TUTORIAL_TEXT)


if __name__ == "__main__":
    unittest.main()
