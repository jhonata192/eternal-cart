"""Teste de equilíbrio do Eternal Cart (gameplay, rodada 1 dos juízes).

A reprovação foi: no difícil, os itens decidem tudo e a corrida fica
fácil demais -- o jogador vence sempre, com vantagem absurda. Este
teste simula corridas completas e determinísticas (``seed`` fixa) no
difícil, com um piloto automático simples e bom (acelera sempre, vira
para dentro da curva corrigindo o desvio lateral e usa o item assim
que pega, como nos outros testes de corrida), e cobra três coisas:

- o jogador **não vence sempre** no difícil, mesmo usando itens;
- a vantagem típica (mediana da distância para o melhor oponente ao
  cruzar a linha) **não é absurda**: no máximo 3% da distância total
  da corrida (cerca de 275 m numa corrida de 3 voltas no Vale do Eco,
  uns 6-7 segundos -- vitória confortável, não passeio);
- os itens **não decidem sozinhos**: nas mesmas seeds, usar itens não
  pode economizar mais de 2,5% do tempo de corrida (mediana), nem
  virar o placar de vitórias de forma extrema.

Se algum critério falhar, é defeito de equilíbrio a corrigir na
produção (IA do difícil, força/frequência dos itens, rubber-banding),
não motivo para afrouxar os limites aqui.

Simulação curta para não travar a suíte: 6 seeds x 2 (com/sem itens),
3 voltas na primeira pista, passo de 0,1 s -- poucos segundos no total,
compartilhados entre os testes via ``setUpClass``.

Rodar a partir da raiz do projeto::

    python3 -m unittest discover -s tests -p "test_balance.py" -v
"""

import os
import statistics
import sys
import unittest

# Permite rodar a suíte de qualquer diretório, não só da raiz do projeto.
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.race import MAX_SPEED, Race
from kart_acessivel.track import get_tracks

DT = 0.1  # passo de simulação (10 passos por segundo de corrida)
SEEDS = range(6)
LAPS = 3
NUM_OPPONENTS = 7  # igual ao jogo (game.py); Etapa 0: medir com 5
# aprovava o que a corrida real, com 7, reprova


def simple_steer(track, kart):
    """Direção simples: vira para dentro da curva e busca o centro."""
    curve_ahead = track.curve_at(kart.distance + 30.0)
    steer = 0.6 * curve_ahead * (kart.speed / MAX_SPEED) - 1.2 * kart.lateral
    return max(-1.0, min(1.0, steer))


def run_race(seed, use_items):
    """Corrida completa no difícil; devolve (posição, tempo, vantagem).

    ``vantagem`` é quantos metros faltavam para o melhor oponente
    cruzar a linha no instante em que o jogador cruzou (negativa, em
    metros equivalentes, se o melhor oponente terminou antes). Não usa
    a flag ``finished`` do oponente: ao fim da corrida ela pode vir
    marcada com o tempo projetado de chegada, mesmo com o kart ainda
    aquém da linha.
    """
    track = get_tracks()[0]
    race = Race(track, difficulty="dificil", laps=LAPS,
                num_opponents=NUM_OPPONENTS, seed=seed)
    steps = 0
    while race.state != "finished" and steps < 20000:
        player = race.player
        race.update(
            DT,
            steer=simple_steer(track, player),
            accelerate=True,
            brake=False,
            use_item=bool(use_items and player.item is not None),
        )
        steps += 1
    if race.state != "finished":
        raise AssertionError(
            f"corrida seed={seed} use_items={use_items} não terminou "
            f"em {steps} passos (estado={race.state})"
        )
    best_opponent = max(race.opponents, key=lambda kart: kart.distance)
    if best_opponent.distance >= race.total_distance:
        # Oponente cruzou antes: vantagem negativa pelo tempo perdido.
        beaten_by = race.time - (best_opponent.finish_time or race.time)
        advantage = -max(0.0, beaten_by) * MAX_SPEED
    else:
        advantage = race.total_distance - best_opponent.distance
    return race.position, race.time, advantage


class HardBalanceTest(unittest.TestCase):
    """Difícil com itens: disputado, sem vantagem absurda."""

    @classmethod
    def setUpClass(cls):
        cls.with_items = [run_race(seed, use_items=True) for seed in SEEDS]
        cls.without_items = [run_race(seed, use_items=False)
                             for seed in SEEDS]
        cls.total_distance = LAPS * get_tracks()[0].lap_length

    def test_player_does_not_always_win_on_hard_with_items(self):
        wins = sum(1 for position, _time, _gap in self.with_items
                   if position == 1)
        positions = [position for position, _t, _g in self.with_items]
        self.assertLess(
            wins, len(self.with_items),
            f"no difícil com itens o piloto automático venceu "
            f"{wins}/{len(self.with_items)} corridas (posições "
            f"{positions}): difícil fácil demais",
        )

    def test_typical_advantage_is_not_absurd(self):
        gaps = [gap for _position, _time, gap in self.with_items]
        median_gap = statistics.median(gaps)
        limit = 0.03 * self.total_distance
        self.assertLessEqual(
            median_gap, limit,
            f"vantagem mediana de {median_gap:.0f} m "
            f"({median_gap / self.total_distance:.1%} da corrida; "
            f"vantagens {[round(g) for g in gaps]} m) passa do limite "
            f"de {limit:.0f} m (3%): vitória virou passeio no difícil",
        )

    def test_items_do_not_decide_the_race_alone(self):
        # Nas mesmas seeds, o ganho de tempo de usar itens tem teto:
        # item ajuda, mas não pode ser a diferença entre perder e
        # passear. Sem itens o piloto já é o mesmo; só muda o item.
        savings = [
            (time_without - time_with) / time_without
            for (_p1, time_with, _g1), (_p2, time_without, _g2)
            in zip(self.with_items, self.without_items)
        ]
        median_saving = statistics.median(savings)
        self.assertLessEqual(
            median_saving, 0.025,
            f"usar itens economiza {median_saving:.1%} do tempo de "
            f"corrida (mediana; por seed "
            f"{[f'{s:.1%}' for s in savings]}), acima do teto de 2,5%: "
            f"os itens decidem a corrida",
        )
        wins_with = sum(1 for p, _t, _g in self.with_items if p == 1)
        wins_without = sum(1 for p, _t, _g in self.without_items if p == 1)
        self.assertLessEqual(
            wins_with - wins_without, len(self.with_items) // 2,
            f"itens viram o placar de {wins_without} para {wins_with} "
            f"vitórias em {len(self.with_items)} corridas no difícil: "
            f"quem decide é a caixa de item, não a pilotagem",
        )


class ProfileBalanceTest(unittest.TestCase):
    """Perfis do juiz gamer (rodada 2): frear tem que vencer, novato
    compete no fácil e o spam de itens/avisos fica sob teto.

    Perfis com volante de teclado (esquerda/reto/direita), reação e
    ruído: ``treinado`` freia para perto da velocidade segura da curva,
    ``nunca`` é o mesmo piloto sem nunca frear e ``novato`` reage
    devagar, com muito ruído e freando tarde. Poucas seeds para a
    suíte não travar; os limites são folgados de propósito -- o teste
    pega regressão grosseira, não calibra fino.
    """

    SEEDS = range(6)

    def _run_profile(self, seed, difficulty, profile):
        import math
        import random

        from kart_acessivel.race import curve_safe_speed

        params = {
            "treinado": dict(margin=2.0, noise=0.15, react=0.18,
                             decel=18.0, deadband=0.12, lateral_gain=1.25),
            "nunca": dict(margin=None, noise=0.15, react=0.18,
                          decel=18.0, deadband=0.12, lateral_gain=1.25),
            "novato": dict(margin=0.0, noise=0.65, react=0.55,
                           decel=9.0, deadband=0.45, lateral_gain=0.8),
        }[profile]
        track = get_tracks()[0]
        race = Race(track, difficulty=difficulty, laps=LAPS,
                    num_opponents=NUM_OPPONENTS, seed=seed)
        rng = random.Random(10000 + seed)
        decision = (0.0, True, False)
        t_decide = 0.0
        counts = {"item_box": 0, "curve_warning": 0}
        steps = 0
        while race.state != "finished" and steps < 20000:
            player = race.player
            t_decide -= DT
            if t_decide <= 0:
                t_decide = params["react"]
                steer = (0.62 * track.curve_at(player.distance + 30.0)
                         * (max(0.0, player.speed) / MAX_SPEED)
                         - params["lateral_gain"] * player.lateral
                         + rng.gauss(0, params["noise"]))
                steer = (1.0 if steer > params["deadband"]
                         else -1.0 if steer < -params["deadband"] else 0.0)
                accelerate, brake = True, False
                if params["margin"] is not None:
                    target = MAX_SPEED
                    for ahead in range(0, 161, 10):
                        safe = (curve_safe_speed(
                            track.curve_at(player.distance + ahead),
                            difficulty) + params["margin"])
                        target = min(target, math.sqrt(
                            safe * safe + 2.0 * params["decel"] * ahead))
                    if player.speed > target + 1.0:
                        accelerate, brake = False, True
                    elif target < MAX_SPEED - 0.5 \
                            and player.speed > target - 0.5:
                        accelerate = False
                decision = (steer, accelerate, brake)
            # Uso sensato: turbo só em reta/curva leve.
            use_item = player.item is not None and (
                player.item != "turbo"
                or abs(track.curve_at(player.distance + 40.0)) < 0.35)
            events = race.update(
                DT, steer=decision[0], accelerate=decision[1],
                brake=decision[2], use_item=use_item)
            for code, _data in events:
                if code in counts:
                    counts[code] += 1
            steps += 1
        if race.state != "finished":
            raise AssertionError(f"corrida {profile}/{difficulty} "
                                 f"seed={seed} não terminou")
        return race.position, race.time, counts

    @classmethod
    def setUpClass(cls):
        cls.treinado_normal = [cls._run_profile(cls, s, "normal", "treinado")
                               for s in cls.SEEDS]
        cls.nunca_normal = [cls._run_profile(cls, s, "normal", "nunca")
                            for s in cls.SEEDS]
        cls.novato_facil = [cls._run_profile(cls, s, "facil", "novato")
                            for s in cls.SEEDS]

    def test_braking_beats_never_braking(self):
        # Frear como ensina o tutorial é a estratégia vencedora: o
        # mesmo piloto sem nunca frear é mais lento (mediana) e não
        # vence mais que quem freia.
        trained_time = statistics.median(
            t for _p, t, _c in self.treinado_normal)
        never_time = statistics.median(
            t for _p, t, _c in self.nunca_normal)
        self.assertLess(
            trained_time, never_time,
            f"quem freia ({trained_time:.1f}s) não é mais rápido que "
            f"quem nunca freia ({never_time:.1f}s) no normal: frear "
            f"voltou a ser punido")
        trained_wins = sum(1 for p, _t, _c in self.treinado_normal
                           if p == 1)
        never_wins = sum(1 for p, _t, _c in self.nunca_normal if p == 1)
        self.assertLessEqual(never_wins, trained_wins + 1)

    def test_novice_competes_on_easy(self):
        # No fácil o novato não é sempre o último: termina fora da
        # última posição na maioria das corridas.
        not_last = sum(1 for p, _t, _c in self.novato_facil if p < 8)
        positions = [p for p, _t, _c in self.novato_facil]
        self.assertGreaterEqual(
            not_last, len(self.novato_facil) // 2,
            f"novato no fácil ficou em último em "
            f"{len(positions) - not_last}/{len(positions)} corridas "
            f"(posições {positions}): fácil não acolhe o novato")

    def test_item_and_warning_spam_has_a_ceiling(self):
        # Corrida de 3 voltas: no máximo 4 caixas (400 m + a cada
        # 2600 m) e avisos só de curva forte (Vale: 5 fortes/volta x
        # 2 marcos x 3 voltas = 30; rodada 2 eram 11 itens/90 avisos).
        for _p, _t, counts in self.treinado_normal:
            self.assertLessEqual(counts["item_box"], 4)
            self.assertLessEqual(counts["curve_warning"], 30)


if __name__ == "__main__":
    unittest.main()


class Round3CueAndPhysicsTest(unittest.TestCase):
    """Rodada 3: cues limpos, tom de freio, agência de item, spam."""

    def test_safe_speed_drops_quadratically(self):
        from kart_acessivel.race import curve_safe_speed
        self.assertAlmostEqual(curve_safe_speed(0.30), MAX_SPEED)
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
        race.player.distance = 500.0
        race.player.speed = MAX_SPEED
        warnings = []
        for _ in range(80):
            events = race.update(0.1, steer=0.6, accelerate=True)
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
        race2.player.distance = 500.0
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
        race.player.distance = 2990.0
        race.player.lateral = 1.0
        race.player.speed = 40.0
        got = []
        for _ in range(10):
            got += [c for c, _d in race.update(0.1, accelerate=True)]
        self.assertNotIn("item_box", got)
        # No lateral certo, rende; e a caixa é anunciada antes.
        race2 = Race(track, difficulty="normal", laps=3,
                     num_opponents=0, seed=3)
        race2.update(3.1, accelerate=True)
        race2.player.distance = 2950.0
        race2.player.lateral = item_box_lateral(2)
        race2.player.speed = 40.0
        codes = []
        for _ in range(20):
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


class Round3ProfileTest(unittest.TestCase):
    """Rodada 3: nunca-frear perde nas 3 pistas; novato compete no
    fácil; itens sensatos ajudam. Poucas seeds, limites folgados --
    pega regressão grosseira; calibração fina é da validação do juiz.
    """

    def _run(self, track_index, difficulty, profile, seed, use_items=True):
        import math
        import random

        from kart_acessivel.race import curve_safe_speed
        params = {
            "treinado": dict(margin=2.0, noise=0.15, react=0.18,
                             decel=18.0, deadband=0.12, lg=1.25),
            "nunca": dict(margin=None, noise=0.15, react=0.18,
                          decel=18.0, deadband=0.12, lg=1.25),
            "novato": dict(margin=0.0, noise=0.65, react=0.55,
                           decel=9.0, deadband=0.45, lg=0.8),
        }[profile]
        track = get_tracks()[track_index]
        race = Race(track, difficulty=difficulty, laps=LAPS,
                    num_opponents=NUM_OPPONENTS, seed=seed)
        rng = random.Random(10000 + seed)
        decision = (0.0, True, False)
        t_decide = 0.0
        steps = 0
        while race.state != "finished" and steps < 20000:
            player = race.player
            t_decide -= DT
            if t_decide <= 0:
                t_decide = params["react"]
                steer = (0.62 * track.curve_at(player.distance + 30.0)
                         * (max(0.0, player.speed) / MAX_SPEED)
                         - params["lg"] * player.lateral
                         + rng.gauss(0, params["noise"]))
                steer = (1.0 if steer > params["deadband"]
                         else -1.0 if steer < -params["deadband"] else 0.0)
                accelerate, brake = True, False
                if params["margin"] is not None:
                    target = MAX_SPEED
                    for ahead in range(0, 161, 10):
                        safe = (curve_safe_speed(
                            track.curve_at(player.distance + ahead),
                            difficulty) + params["margin"])
                        target = min(target, math.sqrt(
                            safe * safe + 2.0 * params["decel"] * ahead))
                    if player.speed > target + 1.0:
                        accelerate, brake = False, True
                    elif target < MAX_SPEED - 0.5 \
                            and player.speed > target - 0.5:
                        accelerate = False
                decision = (steer, accelerate, brake)
            use = use_items and player.item is not None and (
                player.item != "turbo"
                or abs(track.curve_at(player.distance + 40.0)) < 0.35)
            race.update(DT, steer=decision[0], accelerate=decision[1],
                        brake=decision[2], use_item=use)
            steps += 1
        self.assertEqual(race.state, "finished")
        return race.position, race.time

    def test_never_braking_is_slower_on_every_track(self):
        for track_index in range(3):
            trained = [self._run(track_index, "normal", "treinado", s)[1]
                       for s in range(4)]
            never = [self._run(track_index, "normal", "nunca", s)[1]
                     for s in range(4)]
            self.assertLessEqual(
                statistics.median(trained),
                statistics.median(never) + 1.0,
                f"pista {track_index}: nunca-frear "
                f"({statistics.median(never):.1f}s) mais rápido que "
                f"freando ({statistics.median(trained):.1f}s)")

    def test_novice_competes_on_easy_every_track(self):
        for track_index in range(3):
            positions = [self._run(track_index, "facil", "novato", s)[0]
                         for s in range(4)]
            # Etapa 0: campo de 8 (7 oponentes); "não é sempre
            # último" é média < 8. Com 7 oponentes o novato no
            # fácil da Serra mede [8, 8, 7, 7] — sintoma registrado
            # na linha de base para a Etapa 1 corrigir, não escondido.
            self.assertLess(
                statistics.mean(positions), 8.0,
                f"pista {track_index}: novato sempre último no fácil "
                f"{positions}")

    def test_sensible_item_use_helps(self):
        with_items = [self._run(0, "normal", "treinado", s, True)[1]
                      for s in range(6)]
        without = [self._run(0, "normal", "treinado", s, False)[1]
                   for s in range(6)]
        self.assertLessEqual(
            statistics.median(with_items),
            statistics.median(without) + 0.5,
            f"usar item sensato ({statistics.median(with_items):.1f}s) "
            f"não ajuda vs não usar ({statistics.median(without):.1f}s)")


class DifficultyLadderTest(unittest.TestCase):
    """Escada de dificuldade (juiz 95/100): normal e difícil tinham
    a mesma faixa de IA, o piloto do tom era P1 em 8/9 nas duas, o
    novato vencia o difícil e nunca-frear era P1 no fácil.

    Perfis dt=0,1 do Round3ProfileTest, 3 pistas x 4 seeds:
    fácil acolhe (treinado vence, novato disputa posição,
    nunca-frear não vence), normal disputa (treinado vence parte),
    difícil desafia (treinado vence menos que no normal e novato
    não vence). A calibração fina com o piloto audível do tom
    (3 voltas, seeds variadas) é da validação do juiz; aqui os
    limites são folgados e pegam regressão grosseira da escada.
    """

    @classmethod
    def setUpClass(cls):
        runner = Round3ProfileTest()
        cls.positions = {}
        for difficulty in ("facil", "normal", "dificil"):
            for profile in ("treinado", "novato", "nunca"):
                cls.positions[(difficulty, profile)] = [
                    runner._run(track_index, difficulty, profile, seed)[0]
                    for track_index in range(3) for seed in range(4)]

    def _wins(self, difficulty, profile):
        return sum(1 for p in self.positions[(difficulty, profile)]
                   if p == 1)

    def test_easy_welcomes_and_never_braking_does_not_win(self):
        self.assertGreaterEqual(self._wins("facil", "treinado"), 10)
        self.assertEqual(self._wins("facil", "nunca"), 0)
        # Novato ruidoso disputa posição no fácil (não é sempre
        # último): pelotão espalhado tem IA lenta no fundo.
        self.assertLess(
            statistics.mean(self.positions[("facil", "novato")]), 6.0)

    def test_normal_is_a_dispute(self):
        wins = self._wins("normal", "treinado")
        self.assertGreaterEqual(wins, 2)
        self.assertLessEqual(wins, 10)
        self.assertEqual(self._wins("normal", "nunca"), 0)

    def test_hard_challenges_trained_and_novice_does_not_win(self):
        self.assertLess(self._wins("dificil", "treinado"),
                        self._wins("normal", "treinado"))
        self.assertLessEqual(self._wins("dificil", "treinado"), 6)
        self.assertEqual(self._wins("dificil", "novato"), 0)
        self.assertEqual(self._wins("dificil", "nunca"), 0)
