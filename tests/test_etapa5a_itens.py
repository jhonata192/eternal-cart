"""Etapa 5A -- itens e ritmo, drift-boost e vácuo (plano seção 10.3).

Seis itens com função e som próprios, oportunidade de item a cada
15-30 s, pesos por posição (líder sem item que feche a corrida,
fundo com ajuda real), drift com custo/ganho e vácuo com ganho
medido. Balanceamento completo fica no harness
(tools/balance_etapa1.py); aqui ficam as invariantes rápidas.
"""

import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from kart_acessivel.audio import (  # noqa: E402
    SOUND_DESCRIPTIONS, SOUND_FILES, SOUND_SEMANTIC_MAP)
from kart_acessivel.race import (  # noqa: E402
    ITEMS, Kart, Race, _item_weights, _step_projectiles,
    _update_slipstream, _use_item, next_item_box, step_kart)
from kart_acessivel.track import Segment, Track, get_tracks  # noqa: E402

DT = 1.0 / 60.0
STRAIGHT = Track("reta", "reta", [Segment(6000, 0.0)])
CURVE = Track("curva", "curva", [Segment(400, 0.0),
                                 Segment(300, 0.65),
                                 Segment(3000, 0.0)])


class SeisItensTest(unittest.TestCase):
    def test_seis_itens_com_som_proprio(self):
        self.assertEqual(
            ITEMS, ["turbo", "escudo", "oleo", "casco",
                    "recuperacao", "raio"])
        sound_of = {"turbo": "turbo", "escudo": "shield",
                    "oleo": "oil", "casco": "casco",
                    "recuperacao": "recuperacao", "raio": "raio"}
        files = set()
        for item, sound in sound_of.items():
            self.assertIn(sound, SOUND_FILES)
            self.assertIn(sound, SOUND_DESCRIPTIONS)
            self.assertIn(sound, SOUND_SEMANTIC_MAP)
            files.add(SOUND_FILES[sound])
            path = os.path.join(os.path.dirname(__file__), "..",
                                "assets", "audio", SOUND_FILES[sound])
            self.assertTrue(os.path.exists(path), path)
        # Um significado, um arquivo: nenhum som compartilhado.
        self.assertEqual(len(files), 6)
        for sound in ("drift_charge", "drift_boost", "slipstream",
                      "casco_hit"):
            self.assertIn(sound, SOUND_SEMANTIC_MAP)
            self.assertNotIn(SOUND_FILES[sound], files)

    def test_pesos_por_posicao(self):
        leader = _item_weights(1, 8)
        last = _item_weights(8, 8)
        idx = {name: i for i, name in enumerate(ITEMS)}
        # Líder: casco raro 5-10% (correção 2), sem raio, defesa
        # lidera mas com variedade.
        share = leader[idx["casco"]] / sum(leader)
        self.assertGreaterEqual(share, 0.05)
        self.assertLessEqual(share, 0.10)
        self.assertEqual(leader[idx["raio"]], 0.0)
        self.assertGreater(leader[idx["escudo"]] + leader[idx["oleo"]],
                           sum(leader) * 0.55)
        self.assertLess(leader[idx["escudo"]] / sum(leader), 0.45)
        self.assertLess(leader[idx["turbo"]] / sum(leader), 0.20)
        # Último: ajuda real em todos os itens de recuperação.
        for name in ("turbo", "casco", "recuperacao", "raio"):
            self.assertGreater(last[idx[name]], leader[idx[name]])
        self.assertGreater(last[idx["raio"]] / sum(last), 0.08)
        # Raio da cauda (correção 5): líder/2º/3º sem raio, 4º
        # já entra com peso pequeno (antes limiar 0,55 deixava o
        # novato, posição mediana 4, com 1/218 coletas).
        for position in (1, 2, 3):
            self.assertEqual(
                _item_weights(position, 8)[idx["raio"]], 0.0)
        self.assertGreater(_item_weights(4, 8)[idx["raio"]], 0.0)
        self.assertGreater(_item_weights(6, 8)[idx["raio"]],
                           _item_weights(4, 8)[idx["raio"]])

    def test_oportunidade_de_item_15_a_30s(self):
        # Caixas a cada 700 m; no ritmo médio medido (~33 m/s)
        # são ~21 s entre oportunidades, dentro de 15-30 s.
        _i, first, _lat = next_item_box(0.0)
        _i, second, _lat = next_item_box(first + 1.0)
        interval = second - first
        self.assertEqual(interval, 700.0)
        self.assertTrue(15.0 <= interval / 33.0 <= 30.0)
        # Numa corrida padrão há oportunidades de sobra.
        for track in get_tracks():
            boxes = int((2 * track.lap_length - first) // interval) + 1
            self.assertGreaterEqual(boxes, 7, track.name)

    def test_cada_item_funciona(self):
        ahead = Kart("A", distance=160.0, speed=30.0)
        cases = {}
        for item in ITEMS:
            kart = Kart("P", distance=100.0, speed=10.0, item=item)
            pools, projs = [], []
            event = _use_item(kart, pools, "P",
                              karts=[kart, ahead], projectiles=projs)
            cases[item] = (kart, pools, projs, event)
            self.assertIsNone(kart.item)
        self.assertGreater(cases["turbo"][0].boost_time, 0)
        self.assertGreater(cases["escudo"][0].shield_time, 0)
        self.assertEqual(len(cases["oleo"][1]), 1)
        self.assertEqual(len(cases["casco"][2]), 1)
        rec = cases["recuperacao"][0]
        self.assertGreater(rec.grip_time, 0)
        self.assertEqual(rec.speed, 15.0)  # piso, não turbo
        self.assertGreater(ahead.slow_time, 0)  # raio pegou quem vai à frente
        self.assertEqual(cases["raio"][3][1]["affected"], ["A"])

    def test_raio_respeita_escudo_e_quem_esta_atras(self):
        user = Kart("P", distance=100.0, item="raio")
        shielded = Kart("S", distance=200.0, shield_time=3.0)
        behind = Kart("B", distance=50.0)
        event = _use_item(user, [], "P",
                          karts=[user, shielded, behind])
        self.assertEqual(event[1]["blocked"], ["S"])
        self.assertEqual(event[1]["affected"], [])
        self.assertEqual(shielded.slow_time, 0.0)
        self.assertEqual(behind.slow_time, 0.0)

    def test_recuperacao_limpa_rodada_e_derrapagem(self):
        kart = Kart("P", speed=4.0, item="recuperacao",
                    spin_time=1.0, slide=0.9)
        _use_item(kart, [], "P")
        self.assertEqual((kart.spin_time, kart.slide), (0.0, 0.0))
        self.assertEqual(kart.speed, 15.0)


class CascoTest(unittest.TestCase):
    def _launch(self, target_lateral=0.0, shield=0.0):
        owner = Kart("P", distance=100.0, speed=35.0, item="casco")
        target = Kart("A", distance=180.0, lateral=target_lateral,
                      speed=35.0, shield_time=shield)
        projs = []
        _use_item(owner, [], "P", karts=[owner, target],
                  projectiles=projs)
        events = []
        for _ in range(60 * 8):  # rampa suave: fecha 80 m em ~6 s
            if not projs:
                break
            target.distance += target.speed * DT
            events += _step_projectiles(
                projs, [owner, target], {"P": owner}, DT)
        return owner, target, events

    def test_casco_avisa_e_acerta(self):
        _owner, target, events = self._launch()
        codes = [code for _kart, code, _data in events]
        self.assertIn("casco_incoming", codes)
        self.assertIn("casco_hit", codes)
        self.assertGreater(target.spin_time, 0)

    def test_casco_desviavel_mudando_de_lado(self):
        owner = Kart("P", distance=100.0, speed=35.0, item="casco")
        target = Kart("A", distance=180.0, speed=35.0)
        projs = []
        _use_item(owner, [], "P", karts=[owner, target],
                  projectiles=projs)
        events = []
        # Desvio CEDO: o alvo sai da linha aos 0,5 s, com o
        # casco ainda a ~78 m -- antes do primeiro marco de
        # aviso (55 m), nenhum casco_incoming. O retorno não
        # pode depender do aviso: alvo engajado no homing que
        # desvia gera casco_dodged (alvo) e casco_miss com
        # reason="desviou" (dono) no cruzamento (~5,7 s), não
        # o miss genérico da expiração de alcance (~8,6 s).
        for step in range(60 * 12):
            if not projs:
                break
            target.distance += target.speed * DT
            if step > 30:  # mudou de lado antes do aviso
                target.lateral = min(0.95, target.lateral + 1.4 * DT)
            events += _step_projectiles(
                projs, [owner, target], {"P": owner}, DT)
        codes = [c for _k, c, _d in events]
        self.assertNotIn("casco_incoming", codes)
        self.assertIn("casco_dodged", codes)
        misses = [d for _k, c, d in events if c == "casco_miss"]
        self.assertEqual(len(misses), 1)
        self.assertEqual(misses[0].get("reason"), "desviou")
        self.assertEqual(target.spin_time, 0.0)

    def test_escudo_bloqueia_casco(self):
        _owner, target, events = self._launch(shield=5.0)
        codes = [code for _kart, code, _data in events]
        self.assertIn("casco_blocked", codes)
        self.assertEqual(target.spin_time, 0.0)


class DriftVacuoTest(unittest.TestCase):
    def _curve_run(self, drift):
        kart = Kart("P", distance=380.0, speed=30.0)
        events, t = [], 0.0
        while kart.distance < 1100.0 and t < 30.0:
            in_curve = 400.0 < kart.distance < 700.0
            steer = 0.8 if in_curve and (t % 0.8) < 0.35 else 0.0
            events += step_kart(kart, CURVE, DT, steer, True, False,
                                drift=drift and in_curve)
            t += DT
        return t, events

    def test_drift_carrega_e_dispara_com_ganho(self):
        plain_time, _ = self._curve_run(False)
        drift_time, events = self._curve_run(True)
        codes = [code for code, _data in events]
        self.assertIn("drift_charge", codes)
        self.assertIn("drift_boost", codes)
        self.assertLess(drift_time, plain_time)

    def test_drift_nao_salva_quem_entra_voando(self):
        # Frear tem que vencer nunca-frear: acima da segura + folga
        # o drift nem carrega (matriz 5A mediu a inversão).
        track = Track("c", "c", [Segment(3000, 0.8)])
        kart = Kart("P", distance=100.0, speed=44.0)
        events = []
        for _ in range(120):
            kart.speed = 44.0  # voando o tempo todo
            events.extend(step_kart(kart, track, DT, 0.8, True, False,
                                    drift=True))
        self.assertEqual(kart.drift_charge, 0.0)
        self.assertNotIn("drift_charge", [c for c, _ in events])

    def test_drift_em_reta_nao_carrega(self):
        kart = Kart("P", distance=100.0, speed=40.0)
        events = []
        for _ in range(180):
            events += step_kart(kart, STRAIGHT, DT, 0.0, True, False,
                                drift=True)
        self.assertNotIn("drift_charge", [c for c, _d in events])
        self.assertEqual(kart.drift_charge, 0.0)

    def test_vacuo_sobe_teto_e_dispara_impulso(self):
        ahead = Kart("A", distance=100.0, speed=40.0)
        behind = Kart("B", distance=80.0, speed=40.0)
        events = []
        for _ in range(240):
            events += _update_slipstream([ahead, behind], DT)
            step_kart(behind, STRAIGHT, DT, 0.0, True, False)
            ahead.distance += 40.0 * DT
            ahead.speed = 40.0
        codes = [code for _kart, code, _data in events]
        self.assertIn("slipstream_start", codes)
        self.assertIn("slipstream_boost", codes)
        # Quem estava 20 m atrás no mesmo ritmo alcançou/passou.
        self.assertLess(ahead.distance - behind.distance, 5.0)

    def test_sem_alinhamento_sem_vacuo(self):
        ahead = Kart("A", distance=100.0, lateral=-0.8, speed=40.0)
        behind = Kart("B", distance=80.0, lateral=0.8, speed=40.0)
        for _ in range(180):
            _update_slipstream([ahead, behind], DT)
        self.assertEqual(behind.slipstream_factor, 1.0)


class TutorialTest(unittest.TestCase):
    def test_tutorial_ensina_itens_drift_e_vacuo(self):
        from kart_acessivel.menus import TUTORIAL_TEXT
        text = TUTORIAL_TEXT.lower()
        for word in ("casco", "recuperação", "raio", "drift",
                     "vácuo", "shift"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
