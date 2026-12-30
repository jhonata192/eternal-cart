"""Teste do Juan 29/12/2026 (release 113): curvas estranhas/erradas,
jogador saindo da pista toda hora.

Causas: direção lateral instantânea de 1,6/s (dois toques de 0,2 s
cruzavam meia pista) e centrífuga de 1,5 empurrando para fora sem
rampa de volante. Correção no modelo de comportamento do Top
Speed (deriva conhecida e corrigível): volante com rampa
(6,0/s de resposta inicial, 2,7/s no fundo, cheio em ~0,267 s),
autoridade lateral 1,12/s e centrífuga 1,35. Prova por
simulação abaixo.
"""

import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.race import (Kart, OnlineRace, _casco_escape,
                                 cue_state, curve_safe_speed, step_kart)
from kart_acessivel.track import Segment, Track

DT = 1.0 / 60.0


def _track(curve):
    return Track(name="Sintética", description="teste",
                 segments=[Segment(100000, curve)])


class TestJuanCurvas(unittest.TestCase):
    def test_dois_toques_nao_cruzam_meia_pista(self):
        kart = Kart(name="P", is_player=True)
        kart.speed = 44.0
        for i in range(60):
            steer = 1.0 if i < 12 or 24 <= i < 36 else 0.0
            step_kart(kart, _track(0.0), DT, steer, True, False)
            kart.speed = 44.0
        self.assertLess(abs(kart.lateral), 0.35)

    def test_volante_tem_rampa(self):
        kart = Kart(name="P", is_player=True)
        kart.speed = 40.0
        step_kart(kart, _track(0.0), DT, 1.0, True, False)
        # Um quadro de tecla não é volante cheio.
        self.assertLess(kart.steer_current, 0.2)
        for _ in range(30):
            step_kart(kart, _track(0.0), DT, 1.0, True, False)
            kart.speed = 40.0
        self.assertGreater(kart.steer_current, 0.95)

    def test_sustentar_curva_seguindo_orientacao_fica_na_pista(self):
        for curve in (0.5, 0.9):
            kart = Kart(name="P", is_player=True)
            safe = curve_safe_speed(curve, "normal", "carro")
            kart.speed = safe
            max_lat = 0.0
            for _ in range(60 * 20):
                cue = cue_state(_track(curve), kart.distance,
                                kart.speed, kart.lateral, "normal")
                steer = float(cue["guidance_side"]) \
                    if cue["beep_interval"] else 0.0
                step_kart(kart, _track(curve), DT, steer, True, False)
                kart.speed = safe
                max_lat = max(max_lat, abs(kart.lateral))
            self.assertLess(max_lat, 1.0, f"curva {curve} saiu da pista")

    def test_segurar_para_dentro_nao_joga_para_fora(self):
        kart = Kart(name="P", is_player=True)
        safe = curve_safe_speed(0.9, "normal", "carro")
        kart.speed = safe
        for _ in range(180):  # 3 s segurando para dentro
            step_kart(kart, _track(0.9), DT, 1.0, True, False)
            kart.speed = safe
        self.assertLess(abs(kart.lateral), 1.0)

    def test_dois_toques_moto_tem_limite_de_especialista(self):
        # Moto (steer_gain 1,35) desvia mais: limite explícito para
        # a autoridade não afrouxar sem ninguém ver (juiz 29/12).
        kart = Kart(name="P", is_player=True, vehicle="moto")
        kart.speed = 44.0
        for i in range(60):
            steer = 1.0 if i < 12 or 24 <= i < 36 else 0.0
            step_kart(kart, _track(0.0), DT, steer, True, False)
            kart.speed = 44.0
        self.assertLess(abs(kart.lateral), 0.50)

    def test_volante_decai_no_spin_e_zera_na_revanche(self):
        kart = Kart(name="P", is_player=True)
        kart.speed = 40.0
        kart.steer_current = 1.0
        kart.spin_time = 2.0
        for _ in range(30):  # 0,5 s girando sem tocar a tecla
            step_kart(kart, _track(0.0), DT, 0.0, False, False)
        self.assertAlmostEqual(kart.steer_current, 0.0, places=6)
        race = OnlineRace(_track(0.0), laps=1, seed=1)
        online_kart = race.add_player("p1", "P")
        online_kart.steer_current = 1.0
        race.start()
        self.assertEqual(online_kart.steer_current, 0.0)

    def test_fuga_do_casco_nao_promete_separacao_inexistente(self):
        # Caso limítrofe do juiz: tth 1,5 s, reação 1,2 s, sobram
        # 0,3 s de fuga; a física real desloca ~0,22 e a separação
        # fica abaixo do raio de acerto -- a frase honesta é
        # "centro", não mandar fugir. (O modelo antigo, 1,6/s
        # instantâneo, presumia 0,55 e prometia fuga segura.)
        side, safe = _casco_escape(0.0, 0.0, 0.45, 1.5, 44.0)
        self.assertEqual((side, safe), ("centro", False))
        # Com tempo de sobra, a fuga volta a ser segura.
        side, safe = _casco_escape(0.0, 0.0, 0.45, 3.0, 44.0)
        self.assertTrue(safe)
        self.assertIn(side, ("esquerda", "direita"))


if __name__ == "__main__":
    unittest.main()
