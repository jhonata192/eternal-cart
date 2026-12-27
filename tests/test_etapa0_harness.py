"""Etapa 0 (plano gamers 27/12/2026): guarda do harness de base.

Estes testes são rápidos de propósito: provam o instrumento, não
rodam a matriz inteira (isso é ``tools/harness_etapa0.py --modo
sim``). O que eles travam:

- a simulação usa **7 oponentes**, igual ao jogo — voltar a 5
  (defeito de método da linha de base antiga) falha aqui e no
  próprio harness;
- perfis novato/treinado/especialista e as 3 dificuldades existem;
- mesma semente duas vezes produz o mesmo registro;
- percentis de frame e o parser de LUFS do ffmpeg estão certos;
- decisões do beta forte e máquina de referência estão registradas.
"""

import importlib.util
import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_SPEC = importlib.util.spec_from_file_location(
    "harness_etapa0",
    os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "tools", "harness_etapa0.py"))
harness = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(harness)


class HarnessGuardTest(unittest.TestCase):
    def test_seven_opponents_like_the_game(self):
        self.assertEqual(harness.NUM_OPPONENTS, 7)
        with self.assertRaises(ValueError):
            harness.run_race(num_opponents=5)

    def test_profiles_and_difficulties(self):
        self.assertEqual(set(harness.PROFILES),
                         {"novato", "treinado", "especialista"})
        self.assertEqual(harness.DIFFICULTIES,
                         ("facil", "normal", "dificil"))

    def test_beta_decisions_and_reference_machine_recorded(self):
        self.assertIn("6 pistas", harness.DECISOES_BETA["conteudo_alvo"])
        self.assertIn("drift-boost", harness.DECISOES_BETA["mecanicas"])
        self.assertIn("2-3 min", harness.DECISOES_BETA["duracao_corrida"])
        self.assertIn("60 FPS", harness.MAQUINA_REFERENCIA["alvo"])
        self.assertEqual(harness.BASE_HEAD, "fd692f1")

    def test_event_map_covers_critical_sounds(self):
        for event in ("curve", "brake_warning", "item_box",
                      "item_used", "shield", "oil", "reverse_beep",
                      "countdown", "offroad", "finish"):
            self.assertIn(event, harness.MAPA_EVENTOS_AUDIO)
        # Escudo e óleo: significados diferentes, entradas diferentes.
        self.assertNotEqual(harness.MAPA_EVENTOS_AUDIO["shield"],
                            harness.MAPA_EVENTOS_AUDIO["oil"])


class DeterminismTest(unittest.TestCase):
    def test_same_seed_same_record(self):
        first = harness.run_race(0, "normal", "treinado", seed=7,
                                 laps=1)
        second = harness.run_race(0, "normal", "treinado", seed=7,
                                  laps=1)
        self.assertEqual(first, second)
        self.assertTrue(first["finished"])
        self.assertEqual(first["opponents"], 7)
        for field in ("position", "time_s", "items_obtained",
                      "items_used", "collisions", "offroad_events",
                      "offroad_s", "brake_s"):
            self.assertIn(field, first)


class FrameStatsTest(unittest.TestCase):
    def test_percentiles_and_fps(self):
        stats = harness.summarize_frames([10.0] * 90 + [20.0] * 10)
        self.assertEqual(stats["p50_ms"], 10.0)
        self.assertGreater(stats["p95_ms"], 10.0)
        self.assertEqual(stats["p99_ms"], 20.0)
        self.assertAlmostEqual(stats["mean_ms"], 11.0)
        self.assertAlmostEqual(stats["fps_sustained"], 90.9, places=1)

    def test_percentile_interpolation(self):
        self.assertAlmostEqual(
            harness.percentile([0.0, 10.0], 25), 2.5)


class AudioParserTest(unittest.TestCase):
    def test_parse_ebur128_summary(self):
        sample = (
            "[Parsed_ebur128_0] t: 0.1  M: -120.7 S: -120.7  "
            "I: -70.0 LUFS\n"
            "[Parsed_ebur128_0] t: 1.0  M: -20.1 S: -21.0\n"
            "[Parsed_ebur128_0] t: 2.0  M: -18.0 S: -19.5\n"
            "  Integrated loudness:\n"
            "    I:         -23.4 LUFS\n"
            "  True peak:\n"
            "    Peak:       -1.2 dBFS\n")
        parsed = harness.parse_ebur128(sample)
        self.assertEqual(parsed["lufs_integrated"], -23.4)
        self.assertEqual(parsed["true_peak_dbtp"], -1.2)
        self.assertEqual(parsed["lufs_shortterm_max"], -19.5)


if __name__ == "__main__":
    unittest.main()
