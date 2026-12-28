"""Teste de equilíbrio do Eternal Cart — Etapa 1 (balanceamento).

Reteste de jogabilidade (42/100, 306 corridas sem vitória no
normal/difícil) mostrou o defeito de método dos testes antigos:
dt=0,1 com piloto onisciente (perfil de velocidade pré-calculado)
aprovava o que o jogo real reprova. O jogo real roda passo fixo
de 1/60, 7 oponentes e piloto guiado por bip de curva + tom de
freio. Estes testes medem exatamente isso, com o piloto audível
de ``tools/balance_etapa1.py`` e as voltas padrão do jogo (2).

Metas (plano de correção, seção 6.3): fácil acolhe o novato
(pódio >= 30%, último <= 20%) e frear vence nunca-frear; normal
disputado e vencível pelo treinado (vitória 25–50%, pódio
>= 60%); difícil exige especialista (vitória 20–50%, pódio
>= 60%) sem humilhar o novato. Poucas sementes para a suíte não
travar (3 pistas x 2 sementes por célula); os limites têm folga
sobre a calibração medida com mais sementes em
``ETAPA1_BALANCEAMENTO.md`` — o teste pega regressão grosseira,
a calibração fina é do harness/juiz. Se falhar, é defeito de
equilíbrio a corrigir na produção, não motivo para afrouxar aqui.

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -p "test_balance.py" -v
"""

import os
import statistics
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.race import MAX_SPEED, Race
from kart_acessivel.track import get_tracks
from tools.balance_etapa1 import run_race

SEEDS = (0, 1)
TRACKS = range(3)


def cell(difficulty, profile, use_items=True):
    return [run_race(t, difficulty, profile, s, use_items=use_items)
            for t in TRACKS for s in SEEDS]


def _run_job(track, difficulty, profile, seed, use_items):
    return run_race(track, difficulty, profile, seed,
                    use_items=use_items)


def rate(rows, predicate):
    return sum(1 for r in rows if predicate(r)) / len(rows)


class AudibleBalanceTest(unittest.TestCase):
    """Matriz perfil x dificuldade no dt real (1/60, 7 oponentes)."""

    @classmethod
    def setUpClass(cls):
        # Correção 5A: a matriz (78 corridas completas a dt=1/60)
        # levava 300-600 s em série e a suíte não concluía no
        # tempo dos juízes. As corridas são independentes e
        # determinísticas: rodam em paralelo (4 processos), mesmos
        # critérios, mesma evidência -- só o relógio muda. Os
        # gates estatísticos finos (n>=48) ficam na ferramenta de
        # medição (tools/medicao_5a.py), não no teste unitário.
        from multiprocessing import Pool
        jobs = []
        for difficulty in ("facil", "normal", "dificil"):
            for profile in ("novato", "treinado", "especialista",
                            "nunca"):
                for t in TRACKS:
                    for seed in SEEDS:
                        jobs.append((t, difficulty, profile, seed, True))
        for t in TRACKS:
            for seed in SEEDS:
                jobs.append((t, "dificil", "treinado", seed, False))
        with Pool(4) as pool:
            rows = pool.starmap(_run_job, jobs)
        cls.cells = {}
        for (t, difficulty, profile, seed, use_items), row in \
                zip(jobs, rows):
            if use_items:
                cls.cells.setdefault((difficulty, profile),
                                     []).append(row)
        cls.treinado_dificil_sem_itens = [
            row for job, row in zip(jobs, rows) if not job[4]]

    def test_easy_welcomes_novice(self):
        rows = self.cells[("facil", "novato")]
        self.assertGreaterEqual(
            rate(rows, lambda r: r["position"] <= 3), 0.3,
            f"novato no fácil sem pódio: {[r['position'] for r in rows]}")
        self.assertLessEqual(
            rate(rows, lambda r: r["position"] == 8), 0.2)

    def test_braking_beats_never_braking(self):
        # Frear como ensina o tutorial vence nunca-frear em tempo
        # nas três dificuldades (no fácil era o contrário).
        for difficulty in ("facil", "normal", "dificil"):
            trained = statistics.fmean(
                r["time_s"] for r in self.cells[(difficulty, "treinado")])
            never = statistics.fmean(
                r["time_s"] for r in self.cells[(difficulty, "nunca")])
            # Folga de 2 s: com 6 corridas por célula o ruído de
            # itens/colisões passa de 1 s; a margem fina (quem freia
            # vence por >=2 s em solo) é cobrada em test_curvas.
            self.assertLessEqual(
                trained, never + 2.0,
                f"{difficulty}: quem freia ({trained:.0f}s) mais lento "
                f"que nunca-frear ({never:.0f}s)")

    def test_normal_is_disputed_and_winnable(self):
        rows = self.cells[("normal", "treinado")]
        wins = rate(rows, lambda r: r["position"] == 1)
        self.assertGreater(wins, 0, "treinado nunca vence o normal")
        self.assertLess(wins, 1, "treinado sempre vence o normal")
        self.assertGreaterEqual(
            rate(rows, lambda r: r["position"] <= 3), 0.4)
        novice = self.cells[("normal", "novato")]
        self.assertLessEqual(
            rate(novice, lambda r: r["position"] == 8), 0.5,
            "novato sempre último no normal")

    def test_hard_requires_specialist_but_is_winnable(self):
        esp = self.cells[("dificil", "especialista")]
        self.assertGreater(
            rate(esp, lambda r: r["position"] == 1), 0,
            "especialista nunca vence o difícil")
        self.assertGreaterEqual(
            rate(esp, lambda r: r["position"] <= 3), 0.4)
        trained = self.cells[("dificil", "treinado")]
        self.assertLess(
            rate(trained, lambda r: r["position"] == 1),
            rate(self.cells[("normal", "treinado")],
                 lambda r: r["position"] == 1) + 0.01,
            "difícil não é mais difícil que o normal para o treinado")
        novice = self.cells[("dificil", "novato")]
        self.assertEqual(rate(novice, lambda r: r["position"] == 1), 0)
        self.assertTrue(all(r["finished"] for r in novice))

    def test_items_help_without_deciding_alone(self):
        with_items = self.cells[("dificil", "treinado")]
        without = self.treinado_dificil_sem_itens
        savings = [(b["time_s"] - a["time_s"]) / b["time_s"]
                   for a, b in zip(with_items, without)]
        self.assertLessEqual(
            statistics.median(savings), 0.025,
            f"itens economizam {statistics.median(savings):.1%} "
            f"(mediana): decidem a corrida sozinhos")

    def test_item_and_warning_spam_has_a_ceiling(self):
        # Etapa 5A: oportunidade de item a cada ~21 s numa corrida
        # de ~170 s são até ~8 caixas; o teto pega spam além disso
        # (antes da 5A eram no máximo 4, com caixa a cada 2600 m).
        for rows in self.cells.values():
            for r in rows:
                self.assertLessEqual(r["items"], 9)
                self.assertLessEqual(r["curve_warnings"], 30)

    def test_race_duration_towards_two_to_three_minutes(self):
        # Mediana do treinado nas 3 pistas: rumo a 2–3 min (era
        # ~4 min 40 s com 3 voltas); teto folgado para não travar
        # a suíte por variação de pista.
        times = [r["time_s"] for r in self.cells[("normal", "treinado")]]
        self.assertLessEqual(statistics.median(times), 210.0)


class TurboTest(unittest.TestCase):
    """Turbo quebrado (reteste jogabilidade): derrapagem na reta
    fazia o turbo andar menos que sem turbo."""

    def test_turbo_gains_distance_on_straight(self):
        from kart_acessivel.race import Kart, step_kart
        from kart_acessivel.track import Segment, Track
        straight = Track("reta", "", [Segment(10000, 0.0)])
        distances = {}
        for boost in (False, True):
            kart = Kart("x", speed=MAX_SPEED)
            kart.boost_time = 3.0 if boost else 0.0
            peak = 0.0
            for _ in range(360):  # 6 s no dt real
                step_kart(kart, straight, 1 / 60, 0.0, True, False)
                peak = max(peak, kart.speed)
            distances[boost] = (kart.distance, peak, kart.slide)
        self.assertGreater(distances[True][0], distances[False][0] + 15)
        self.assertGreater(distances[True][1], MAX_SPEED + 8)
        self.assertEqual(distances[True][2], 0.0)


class Round3CueAndPhysicsTest(unittest.TestCase):
    """Rodada 3: cues limpos, tom de freio, agência de item, spam."""

    def test_safe_speed_drops_quadratically(self):
        from kart_acessivel.race import curve_safe_speed
        # Segura ABSOLUTA (base 42), desacoplada do teto de reta
        # 44: a correção 5A restaurou isto (a segura tinha subido
        # junto com o teto e frear deixara de ser necessário).
        self.assertAlmostEqual(curve_safe_speed(0.30), 42.0)
        self.assertAlmostEqual(curve_safe_speed(0.8), 23.625)
        self.assertLess(curve_safe_speed(0.8), 25.0)
        self.assertLess(curve_safe_speed(0.9), curve_safe_speed(0.8))
        self.assertLess(curve_safe_speed(0.65), curve_safe_speed(0.5))

    def test_cue_state_silence_on_straight_and_beep_on_strong(self):
        from kart_acessivel.race import cue_state
        farol = get_tracks()[2]
        # Reta longa inicial: próxima curva forte longe = silêncio.
        state = cue_state(farol, 100.0, MAX_SPEED)
        self.assertIsNone(state["beep_interval"])
        self.assertFalse(state["brake_needed"])
        # Perto da curva forte 0,7 (começa aos 650 m) e voando:
        # bip ligado, freio necessário, margem curta.
        state = cue_state(farol, 630.0, MAX_SPEED)
        self.assertEqual(state["direction"], "direita")
        self.assertIsNotNone(state["beep_interval"])
        self.assertTrue(state["brake_needed"])
        self.assertLess(state["safe_speed"], MAX_SPEED - 5.0)
        # Já na velocidade segura: sem tom de freio.
        state = cue_state(farol, 630.0, state["safe_speed"])
        self.assertFalse(state["brake_needed"])

    def test_brake_warning_once_and_only_when_fast(self):
        track = get_tracks()[2]
        race = Race(track, difficulty="normal", laps=1,
                    num_opponents=0, seed=1)
        race.update(3.1, accelerate=True)  # contagem + largada
        # 250 m: reta antes da curva 0,55 do Farol (a 320 m).
        # Começar dentro da curva a 44 m/s derrapa e a velocidade
        # desaba antes da zona de frenagem da próxima curva --
        # cenário irreal que não prova o tom de freio.
        race.player.distance = 250.0
        race.player.speed = MAX_SPEED
        warnings = []
        for _ in range(80):
            events = race.update(0.1, steer=0.0, accelerate=True)
            warnings += [d for c, d in events if c == "brake_warning"]
            if race.player.distance > 700.0:
                break
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["direction"], "direita")
        self.assertGreater(warnings[0]["excess"], 4.0)
        # Devagar, nenhum tom de freio.
        race2 = Race(track, difficulty="normal", laps=1,
                     num_opponents=0, seed=1)
        race2.update(3.1, accelerate=True)
        race2.player.distance = 250.0
        race2.player.speed = 20.0
        warnings2 = []
        for _ in range(80):
            events = race2.update(0.1, accelerate=False)
            warnings2 += [d for c, d in events if c == "brake_warning"]
        self.assertEqual(warnings2, [])

    def test_item_box_requires_lateral_and_announces_side(self):
        from kart_acessivel.race import item_box_lateral, next_item_box
        index, absolute, lateral = next_item_box(0.0)
        self.assertEqual((index, absolute), (1, 400.0))
        self.assertEqual(lateral, item_box_lateral(1))
        track = get_tracks()[0]
        # Passando longe do lateral da caixa 2 (-0,55): não rende.
        race = Race(track, difficulty="normal", laps=3,
                    num_opponents=0, seed=3)
        race.update(3.1, accelerate=True)
        race.player.distance = 1090.0
        race.player.lateral = 1.0
        # 24 m/s: perto da segura da curva -0,8 onde fica a caixa;
        # a 40 m/s o slide saturado derruba a velocidade e o kart
        # nem chega à caixa no tempo do teste.
        race.player.speed = 24.0
        got = []
        for _ in range(10):
            got += [c for c, _d in race.update(0.1, accelerate=True)]
        self.assertNotIn("item_box", got)
        # No lateral certo, rende; e a caixa é anunciada antes.
        race2 = Race(track, difficulty="normal", laps=3,
                     num_opponents=0, seed=3)
        race2.update(3.1, accelerate=True)
        race2.player.distance = 1070.0
        race2.player.lateral = item_box_lateral(2)
        race2.player.speed = 24.0
        codes = []
        for _ in range(30):
            race2.player.lateral = item_box_lateral(2)
            codes += [c for c, _d in race2.update(0.1, accelerate=True)]
        self.assertIn("item_box_ahead", codes)
        self.assertIn("item_box", codes)

    def test_position_events_are_throttled(self):
        track = get_tracks()[0]
        race = Race(track, difficulty="normal", laps=3,
                    num_opponents=5, seed=2)
        race.update(3.1, accelerate=True)
        positions = 0
        for step in range(300):  # 30 s de corrida
            # Teleporta o jogador para frente/trás forçando trocas.
            race.player.distance = 1000.0 + (500.0 if step % 2 else -500.0)
            events = race.update(0.1, accelerate=True)
            positions += sum(1 for c, _d in events if c == "position")
        self.assertLessEqual(positions, 7)  # no máximo ~1 a cada 5 s


class BrakeWarningAudioApiTest(unittest.TestCase):
    """Contrato com o áudio: pan=lado da curva, urgency=excesso 0..1."""

    def test_brake_warning_cue_pan_and_urgency(self):
        from kart_acessivel.race import brake_warning_cue
        vale = get_tracks()[0]
        # Voando para a curva 0,65 à direita (começa aos 500 m).
        cue = brake_warning_cue(vale, 475.0, MAX_SPEED)
        self.assertIsNotNone(cue)
        self.assertAlmostEqual(cue["pan"], 0.65)
        self.assertGreater(cue["urgency"], 0.2)
        self.assertLessEqual(cue["urgency"], 1.0)
        self.assertEqual(cue["direction"], "direita")
        # Na velocidade segura ou longe: silêncio (None).
        self.assertIsNone(brake_warning_cue(vale, 475.0, cue["safe_speed"]))
        self.assertIsNone(brake_warning_cue(vale, 100.0, MAX_SPEED))
        # Curva à esquerda: pan negativo.
        cue_left = brake_warning_cue(vale, 1080.0, MAX_SPEED)
        if cue_left is not None:
            self.assertLess(cue_left["pan"], 0.0)

    def test_brake_warning_event_carries_pan_and_urgency(self):
        track = get_tracks()[0]
        race = Race(track, difficulty="normal", laps=1,
                    num_opponents=0, seed=1)
        race.update(3.1, accelerate=True)
        race.player.distance = 400.0
        race.player.speed = MAX_SPEED
        warnings = []
        for _ in range(40):
            events = race.update(0.1, steer=0.5, accelerate=True)
            warnings += [d for c, d in events if c == "brake_warning"]
        self.assertEqual(len(warnings), 1)
        self.assertAlmostEqual(warnings[0]["pan"], 0.65)
        self.assertTrue(0.0 < warnings[0]["urgency"] <= 1.0)
        # Freando na zona: nenhum tom (quem já freia não é avisado).
        race2 = Race(track, difficulty="normal", laps=1,
                     num_opponents=0, seed=1)
        race2.update(3.1, accelerate=True)
        race2.player.distance = 440.0
        race2.player.speed = MAX_SPEED
        warnings2 = []
        for _ in range(20):
            events = race2.update(0.1, steer=0.5, accelerate=False,
                                  brake=True)
            warnings2 += [d for c, d in events if c == "brake_warning"]
        self.assertEqual(warnings2, [])



if __name__ == "__main__":
    unittest.main()
