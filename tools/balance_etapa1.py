#!/usr/bin/env python3
"""Etapa 1 — balanceamento medido no jogo real.

Reteste de jogabilidade (42/100, 306 corridas sem vitória no
normal/difícil) mostrou o defeito de método: os testes antigos
mediam com dt=0,1 e piloto onisciente (perfil de velocidade
pré-calculado, curva conhecida a 160 m), enquanto o jogo real roda
passo fixo de 1/60, 7 oponentes e piloto cego guiado por bip de
curva + tom de freio. Este harness mede exatamente isso:

- dt = 1/60 (passo fixo de ``game.py``), 7 oponentes;
- piloto audível: vira para o lado do bip (``cue_state``), freia
  quando o tom de freio pede (``brake_needed``), com tempo de
  reação e erro de direção por perfil;
- voltas padrão do jogo (2 desde a Etapa 1).

Perfis: ``novato`` reage devagar e erra o lado às vezes;
``treinado`` reage como quem já aprendeu os sons; ``especialista``
reage rápido e quase não erra; ``nunca`` é o treinado sem nunca
frear (frear tem que vencer). Uso::

    python3 tools/balance_etapa1.py --sementes 0,1,2,3
"""

import argparse
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kart_acessivel.config import Settings
from kart_acessivel.race import Race, cue_state
from kart_acessivel.track import get_tracks

DT = 1.0 / 60.0
NUM_OPPONENTS = 7
DIFFICULTIES = ("facil", "normal", "dificil")
PROFILES = {
    "novato": dict(react=0.45, steer_error=0.15, brake=True),
    "treinado": dict(react=0.22, steer_error=0.03, brake=True),
    "especialista": dict(react=0.12, steer_error=0.0, brake=True),
    "nunca": dict(react=0.22, steer_error=0.03, brake=False),
}


def run_race(track_index=0, difficulty="normal", profile="treinado",
             seed=0, laps=None, use_items=True):
    """Uma corrida completa do piloto audível; registro determinístico."""
    if laps is None:
        laps = Settings().laps
    params = PROFILES[profile]
    track = get_tracks()[track_index]
    race = Race(track, difficulty=difficulty, laps=laps,
                num_opponents=NUM_OPPONENTS, seed=seed)
    rng = random.Random(20000 + seed)
    decision = (0.0, True, False)
    t_decide = 0.0
    steps = 0
    offroad_steps = 0
    brake_steps = 0
    items = 0
    warnings = 0
    while race.state != "finished" and steps < 60 * 900:
        player = race.player
        t_decide -= DT
        if t_decide <= 0:
            t_decide = params["react"]
            state = cue_state(track, player.distance, player.speed,
                              player.lateral, difficulty)
            steer = (float(state["guidance_side"])
                     if state["beep_interval"] is not None else 0.0)
            if steer and rng.random() < params["steer_error"]:
                steer = -steer
            brake = bool(params["brake"] and state["brake_needed"])
            decision = (steer, not brake, brake)
        use = bool(use_items and player.item is not None and (
            player.item != "turbo"
            or abs(track.curve_at(player.distance + 40.0)) < 0.35))
        for code, _data in race.update(
                DT, steer=decision[0], accelerate=decision[1],
                brake=decision[2], use_item=use):
            if code == "item_box":
                items += 1
            elif code == "curve_warning":
                warnings += 1
        if abs(player.lateral) > 1.0:
            offroad_steps += 1
        if decision[2]:
            brake_steps += 1
        steps += 1
    return {
        "track": track.name, "difficulty": difficulty,
        "profile": profile, "seed": seed, "laps": laps,
        "finished": race.state == "finished",
        "position": race.position, "time_s": round(race.time, 2),
        "items": items, "curve_warnings": warnings, "offroad_s": round(offroad_steps * DT, 1),
        "brake_s": round(brake_steps * DT, 1),
    }


def matrix(seeds=(0, 1, 2, 3), profiles=("novato", "treinado",
                                         "especialista")):
    rows = []
    for difficulty in DIFFICULTIES:
        for profile in profiles:
            cell = [run_race(t, difficulty, profile, s)
                    for t in range(len(get_tracks())) for s in seeds]
            rows.append((difficulty, profile, cell))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sementes", default="0,1,2,3")
    parser.add_argument("--perfis",
                        default="novato,treinado,especialista,nunca")
    args = parser.parse_args()
    seeds = [int(s) for s in args.sementes.split(",") if s.strip()]
    for difficulty, profile, cell in matrix(
            seeds, tuple(args.perfis.split(","))):
        n = len(cell)
        print(f"{difficulty:8s} {profile:13s} n={n} "
              f"win={sum(r['position'] == 1 for r in cell) / n:.0%} "
              f"pod={sum(r['position'] <= 3 for r in cell) / n:.0%} "
              f"last={sum(r['position'] == 8 for r in cell) / n:.0%} "
              f"t={statistics.median(r['time_s'] for r in cell):.0f}s "
              f"pos={sorted(r['position'] for r in cell)}", flush=True)


if __name__ == "__main__":
    main()
