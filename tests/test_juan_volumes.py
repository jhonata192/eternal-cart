"""Issue #4 / teste do Juan: volumes separados nas configurações.

Efeitos, orientação (beeps), corrida (motores/oponentes/vento/
ambiente), música e fala: navegável por teclado/leitor, valor
anunciado, ajuste salvo entre sessões e nível real por categoria.
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from kart_acessivel import game as game_module
from kart_acessivel.audio import SoundBank
from kart_acessivel.config import Settings
from kart_acessivel.menus import settings_menu


class SettingsVolumesTest(unittest.TestCase):
    def test_race_default_is_lower_and_categories_remain_independent(self):
        s = Settings()
        self.assertEqual(s.guidance_volume, 1.0)
        self.assertEqual(s.race_volume, 0.7)
        self.assertEqual(s.music_volume, 1.0)
        self.assertEqual(s.fx_volume, 1.0)
        self.assertEqual(s.voice_volume, 1.0)

    def test_round_trip_and_clamp(self):
        original = Settings(guidance_volume=0.6, race_volume=0.3,
                            music_volume=0.0, fx_volume=0.5)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            original.save(path)
            loaded = Settings.load(path)
        self.assertEqual(loaded, original)
        clamped = Settings.from_dict({
            "guidance_volume": 5, "race_volume": -1,
            "music_volume": "alto"})
        self.assertEqual(clamped.guidance_volume, 1.0)
        self.assertEqual(clamped.race_volume, 0.0)
        self.assertEqual(clamped.music_volume, 1.0)

    def test_old_config_without_categories_gets_defaults(self):
        s = Settings.from_dict({"fx_volume": 0.4,
                                "voice_volume": 0.9})
        self.assertEqual(s.fx_volume, 0.4)
        self.assertEqual(s.guidance_volume, 1.0)
        self.assertEqual(s.race_volume, 0.7)
        self.assertEqual(s.music_volume, 1.0)


class MenuVolumesTest(unittest.TestCase):
    def test_menu_items_labels_values_actions(self):
        menu = settings_menu(Settings(guidance_volume=0.6,
                                      race_volume=0.3,
                                      music_volume=0.2))
        by_action = {item.action: item for item in menu.items}
        for action, label, value in (
                ("settings_voice_volume", "Volume da voz", 1.0),
                ("settings_fx_volume", "Volume dos efeitos", 1.0),
                ("settings_guidance_volume",
                 "Volume da orientação", 0.6),
                ("settings_race_volume", "Volume da corrida", 0.3),
                ("settings_music_volume", "Volume da música", 0.2)):
            self.assertIn(action, by_action)
            self.assertIn(label, by_action[action].label)
            self.assertIn("por cento", by_action[action].label)
            self.assertEqual(by_action[action].value, value)
            self.assertTrue(by_action[action].description)


class SoundBankCategoriesTest(unittest.TestCase):
    def _bank(self, **kwargs):
        bank = SoundBank(1.0, audio_dir="/nonexistent", **kwargs)
        bank._bus_gain_level = 1.0
        return bank

    def test_effect_categories_scale_independently(self):
        base = self._bank()
        low = self._bank(fx_volume=0.5, guidance_volume=0.25,
                         race_volume=0.1, music_volume=0.2)
        for name, factor in (("collision", 0.5), ("curve", 0.25),
                             ("casco_incoming", 0.25),
                             ("slipstream", 0.1), ("skid", 0.1)):
            before = max(base._effect_levels_raw(name, 0.5, 0.0))
            after = max(low._effect_levels_raw(name, 0.5, 0.0))
            self.assertAlmostEqual(after / before, factor,
                                   places=6, msg=name)

    def test_engine_opponent_music_scale_with_categories(self):
        base = self._bank()
        low = self._bank(race_volume=0.25, music_volume=0.5)
        for bank in (base, low):
            bank._engine_ratio = 0.8
            bank.current_music = "menu"
            bank._positional_engines = {
                "a": {"gain": 0.8, "pan": 0.0, "ratio": 0.8,
                      "behind": False, "rel_distance": 5.0}}
        entry_base = base._positional_engines["a"]
        entry_low = low._positional_engines["a"]
        self.assertAlmostEqual(
            max(low._engine_levels_raw())
            / max(base._engine_levels_raw()), 0.25, places=6)
        self.assertAlmostEqual(
            max(low._positional_levels_raw(entry_low))
            / max(base._positional_levels_raw(entry_base)),
            0.25, places=6)
        self.assertAlmostEqual(
            low._music_level_raw() / base._music_level_raw(),
            0.5, places=6)

    def test_set_category_volumes_clamps(self):
        bank = self._bank()
        bank.set_category_volumes(race_volume=2.0,
                                  music_volume=-1.0,
                                  guidance_volume="alto")
        self.assertEqual(bank._race_volume, 1.0)
        self.assertEqual(bank._music_volume, 0.0)
        self.assertEqual(bank._guidance_volume, 1.0)


class AdjustSettingTest(unittest.TestCase):
    def test_adjust_announces_applies_and_saves(self):
        game = object.__new__(game_module.Game)
        game.settings = Settings()
        spoken = []
        applied = []
        game.sounds = SimpleNamespace(
            set_category_volumes=lambda **kw: applied.append(kw),
            set_volume=lambda v: None)
        game.speech = SimpleNamespace(
            set_volume=lambda v: None, set_rate=lambda r: None)
        item = SimpleNamespace(
            action="settings_race_volume",
            label="Volume da corrida: 100 por cento")
        game.menu = SimpleNamespace(current=item, items=[item],
                                    index=0)
        game.play = lambda *a, **k: None
        game.speak = lambda text, *a, **k: spoken.append(text)
        game._menu_index = lambda: 0
        game._make_settings_menu = lambda: game.menu
        game._menu_items = lambda menu: menu.items
        game._reader_controls_speech = lambda: False
        with mock.patch.object(game_module, "_save_settings") as save:
            game._adjust_setting(-1)
        self.assertEqual(game.settings.race_volume, 0.6)
        self.assertIn("60 por cento", spoken[-1])
        self.assertEqual(applied[-1]["race_volume"], 0.6)
        save.assert_called_once_with(game.settings)



class MakeSoundsTest(unittest.TestCase):
    def test_saved_volumes_applied_at_startup(self):
        game = object.__new__(game_module.Game)
        game.settings = Settings(fx_volume=0.3, guidance_volume=0.4,
                                 race_volume=0.5, music_volume=0.6)
        bank = game._make_sounds()
        self.assertEqual(bank._fx_volume, 0.3)
        self.assertEqual(bank._guidance_volume, 0.4)
        self.assertEqual(bank._race_volume, 0.5)
        self.assertEqual(bank._music_volume, 0.6)

    def test_saved_fx_applied_with_old_constructor(self):
        class OldBank:
            def __init__(self, volume=1.0):
                self.volume = volume

            def set_volume(self, volume):
                self.volume = volume

        game = object.__new__(game_module.Game)
        game.settings = Settings(fx_volume=0.3, guidance_volume=0.4,
                                 race_volume=0.5, music_volume=0.6)
        with mock.patch.object(game_module, "SoundBank", OldBank):
            bank = game._make_sounds()
        self.assertEqual(bank.volume, 0.3)
        self.assertEqual(bank.fx_volume, 0.3)
        self.assertEqual(bank.guidance_volume, 0.4)
        self.assertEqual(bank.race_volume, 0.5)
        self.assertEqual(bank.music_volume, 0.6)

    def test_fallback_constructor_does_not_square_fx(self):
        class KwargsBank:
            def __init__(self, volume=1.0, **kwargs):
                if kwargs:
                    raise TypeError("sem categorias")
                self.volume = volume
                self.categories = {}

            def set_volume(self, volume):
                self.volume = volume

            def set_category_volumes(self, **kwargs):
                self.categories.update(kwargs)

        game = object.__new__(game_module.Game)
        game.settings = Settings(fx_volume=0.3, guidance_volume=0.4,
                                 race_volume=0.5, music_volume=0.6)
        with mock.patch.object(game_module, "SoundBank", KwargsBank):
            bank = game._make_sounds()
        self.assertEqual(bank.volume, 1.0)
        self.assertEqual(bank.categories["fx_volume"], 0.3)

    def test_fallback_bank_scales_by_category(self):
        bank = game_module._FbSoundBank(
            1.0, fx_volume=0.3, guidance_volume=0.4,
            race_volume=0.5, music_volume=0.6)
        bank.play("collision", volume=1.0)
        self.assertAlmostEqual(bank.last_played[2], 0.3)
        bank.play("curve", volume=1.0)
        self.assertAlmostEqual(bank.last_played[2], 0.4)
        bank.play("slipstream", volume=1.0)
        self.assertAlmostEqual(bank.last_played[2], 0.5)
        bank.update_engine(0.8)
        self.assertAlmostEqual(bank.engine_level, 0.5)
        bank.play_music("menu")
        self.assertAlmostEqual(bank.music_level, 0.6)


if __name__ == "__main__":
    unittest.main()
