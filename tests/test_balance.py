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
NUM_OPPONENTS = 5  # padrão da corrida offline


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


if __name__ == "__main__":
    unittest.main()
