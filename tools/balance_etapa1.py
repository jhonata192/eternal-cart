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
             seed=0, laps=None, use_items=True, vehicle="carro"):
    """Uma corrida completa do piloto audível; registro determinístico."""
    if laps is None:
        laps = Settings().laps
    params = PROFILES[profile]
    track = get_tracks()[track_index]
    race = Race(track, difficulty=difficulty, laps=laps,
                num_opponents=NUM_OPPONENTS, seed=seed, vehicle=vehicle)
    rng = random.Random(20000 + seed)
    decision = (0.0, True, False, False)
    t_decide = 0.0
    steps = 0
    offroad_steps = 0
    brake_steps = 0
    items = 0
    item_types = {}
    leader_items = {}
    leader_time_s = 0.0
    leader_shield_s = 0.0
    opponent_items = 0
    # Correção 5: TODOS os opponent_* audíveis contados com as
    # mesmas regras do game.py (teto compartilhado: cooldown por
    # oponente+categoria e 2,5 s global entre categorias).
    # opponent_pass (whoosh posicional contínuo) é simulado à
    # parte e somado no total geral, mas reportado separado do
    # total de eventos para não esconder spam de evento atrás
    # do whoosh nem o contrário.
    opponent_by = {"item": 0, "drift_boost": 0, "oil": 0,
                   "spin": 0, "shield_block": 0, "collision": 0}
    opponent_pass = 0
    opponent_pass_times = []
    drift_cues = 0
    drift_cues_under_pass = 0
    drift_cue_last = -1e9
    opponent_cooldowns = {}
    opponent_last = -1e9
    positional_prev = {}
    whoosh_last = -1e9
    whoosh_by_key = {}
    whoosh_times = []  # orçamento/janela 60 s (correção 7, = game.py)

    def opponent_allowed(key, now_s, interval=6.0):
        nonlocal opponent_last
        if now_s - opponent_cooldowns.get(key, -1e9) >= interval \
                and now_s - opponent_last >= 2.5:
            opponent_cooldowns[key] = now_s
            opponent_last = now_s
            return True
        return False

    def opponent_distance(name):
        for opp in race.opponents:
            if opp.name == name:
                return opp.distance - race.player.distance
        return None
    drift_boosts = 0
    slipstream_boosts = 0
    warnings = 0
    while race.state != "finished" and steps < 60 * 900:
        player = race.player
        t_decide -= DT
        if t_decide <= 0:
            t_decide = params["react"]
            state = cue_state(track, player.distance, player.speed,
                              player.lateral, difficulty, vehicle)
            steer = (float(state["guidance_side"])
                     if state["beep_interval"] is not None else 0.0)
            if steer and rng.random() < params["steer_error"]:
                steer = -steer
            brake = bool(params["brake"] and state["brake_needed"])
            # Drift (Etapa 5A): segurar em curva média/forte, como
            # o tutorial ensina; soltar na saída dispara o boost.
            drift = bool(state["in_curve"] and not brake
                         and player.speed >= 18.0)
            decision = (steer, not brake, brake, drift)
        use = False
        if use_items and player.item is not None:
            if player.item == "turbo":
                use = abs(track.curve_at(player.distance + 40.0)) < 0.35
            elif player.item == "casco":
                use = any(12.0 < o.distance - player.distance < 130.0
                          for o in race.opponents)
            elif player.item == "recuperacao":
                # Tutorial: saudável vira mini-aderência útil, não
                # bloqueia a caixa -- usa antes de curva média/forte
                # (aderência + mini-impulso) ou em emergência.
                use = (player.slide > 0.25 or abs(player.lateral) > 0.9
                       or player.spin_time > 0
                       or player.speed < 18.0
                       or abs(track.curve_at(
                           player.distance + 60.0)) >= 0.45)
            elif player.item == "escudo":
                # Quem aprendeu guarda o escudo para quando há
                # rival perto (casco/raio/óleo a caminho), em vez de
                # gastar os 6 s sozinho na frente.
                use = any(abs(o.distance - player.distance) < 70.0
                          for o in race.opponents)
            elif player.item == "oleo":
                use = any(-45.0 < o.distance - player.distance < -6.0
                          for o in race.opponents)
            elif player.item == "raio":
                use = sum(1 for o in race.opponents
                          if o.distance > player.distance) >= 2
            else:
                use = True
        for code, _data in race.update(
                DT, steer=decision[0], accelerate=decision[1],
                brake=decision[2], use_item=use, drift=decision[3]):
            if code == "item_box":
                items += 1
                item_types[_data["item"]] = \
                    item_types.get(_data["item"], 0) + 1
                if race.position == 1:
                    leader_items[_data["item"]] = \
                        leader_items.get(_data["item"], 0) + 1
            elif code == "opponent_item":
                opponent_items += 1
                # Óleo fora daqui: opponent_oil é o único som do
                # óleo de oponente (antes duplicava item+poça).
                item = _data.get("item")
                if item == "oleo" or item not in (
                        "turbo", "escudo", "casco", "recuperacao",
                        "raio"):
                    continue
                dist = _data.get("distance")
                gate = 70.0 if item in ("casco", "raio") else 45.0
                if isinstance(dist, (int, float)) \
                        and abs(dist) <= gate and opponent_allowed(
                            (_data.get("name"), item), steps * DT):
                    opponent_by["item"] += 1
            elif code == "opponent_drift_boost":
                dist = opponent_distance(_data.get("name"))
                if dist is not None and abs(dist) <= 45.0 \
                        and opponent_allowed(
                            (_data.get("name"), "drift_boost"),
                            steps * DT, interval=8.0):
                    opponent_by["drift_boost"] += 1
            elif code == "opponent_oil":
                dist = _data.get("distance")
                if isinstance(dist, (int, float)) \
                        and -20.0 < dist <= 70.0 \
                        and opponent_allowed(
                            (_data.get("name"), "oleo"), steps * DT):
                    opponent_by["oil"] += 1
            elif code in ("opponent_spin", "opponent_shield_block",
                          "opponent_collision"):
                category = {"opponent_spin": "spin",
                            "opponent_shield_block": "shield_block",
                            "opponent_collision": "collision"}[code]
                dist = opponent_distance(_data.get("name"))
                if dist is not None and abs(dist) <= 60.0 \
                        and opponent_allowed(
                            (_data.get("name"), category),
                            steps * DT):
                    opponent_by[category] += 1
            elif code == "drift_boost":
                drift_boosts += 1
            elif code == "slipstream_boost":
                slipstream_boosts += 1
            elif code == "curve_warning":
                warnings += 1
        # opponent_pass: mesma regra do _update_positional_audio
        # (correção 6: gate 22 m, intervalos 1,0/2,4/4,0 s;
        # correção 7: orçamento 8/60 s, presença perto 5/60 s).
        if race.state == "racing":
            candidates = []
            for opp in race.opponents:
                rel = opp.distance - player.distance
                previous = positional_prev.get(opp.name)
                positional_prev[opp.name] = rel
                passing = (previous is not None and previous != 0
                           and (previous < 0) != (rel < 0)
                           and abs(rel) < 12.0)
                if passing or abs(rel) <= 22.0:
                    candidates.append(
                        (0 if passing else 1, abs(rel), passing,
                         opp.name))
            if candidates:
                candidates.sort()
                _rank, nearest, passing, whoosh_key = candidates[0]
                interval = 1.0 if passing else \
                    2.4 if nearest < 12.0 else 4.0
                now_s = steps * DT
                while whoosh_times and \
                        whoosh_times[0] <= now_s - 60.0:
                    whoosh_times.pop(0)
                cap = 8 if passing else 5
                if now_s - whoosh_last >= interval and (
                        passing or now_s - whoosh_by_key.get(
                            whoosh_key, -1e9) >= 8.0) \
                        and len(whoosh_times) < cap:
                    whoosh_last = now_s
                    whoosh_by_key[whoosh_key] = now_s
                    whoosh_times.append(now_s)
                    opponent_pass += 1
                    opponent_pass_times.append(now_s)
            # drift_charging: cue a cada 0,45 s carregando
            # (game.py); "sob a cama" = pass nos 0,95 s anteriores
            # (duração REAL do arquivo opponent_pass.ogg; a janela
            # de 0,45 s subcontava pela metade -- correção 7).
            if getattr(player, "drifting", False):
                now_s = steps * DT
                if now_s - drift_cue_last >= 0.45:
                    drift_cue_last = now_s
                    drift_cues += 1
                    if opponent_pass_times and \
                            now_s - opponent_pass_times[-1] < 0.95:
                        drift_cues_under_pass += 1
        if steps % 10 == 0 and race.state == "racing" \
                and race.position == 1:
            leader_time_s += 10 * DT
            if player.shield_time > 0:
                leader_shield_s += 10 * DT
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
        "items": items, "item_types": item_types,
        "leader_items": leader_items,
        "leader_time_s": round(leader_time_s, 1),
        "leader_shield_s": round(leader_shield_s, 1),
        "opponent_items": opponent_items,
        "opponent_audible": sum(opponent_by.values()),
        "opponent_audible_by": dict(opponent_by),
        "opponent_pass_audible": opponent_pass,
        "opponent_pass_gap_med": round(statistics.median(
            [b - a for a, b in zip(opponent_pass_times,
                                   opponent_pass_times[1:])])
            if len(opponent_pass_times) > 1 else 0.0, 2),
        "drift_cues": drift_cues,
        "drift_cues_under_pass": drift_cues_under_pass,
        # Cauda da cama (correção 7): pior janela de 60 s e
        # fração da corrida sob o whoosh de 0,95 s.
        "opponent_pass_max_60s": max(
            (sum(1 for u in opponent_pass_times
                 if t - 60.0 < u <= t)
             for t in opponent_pass_times), default=0),
        "opponent_pass_bed_frac": round(
            opponent_pass * 0.95 / max(1.0, race.time), 3),
        "opponent_total_audible": sum(opponent_by.values())
        + opponent_pass,
        "drift_boosts": drift_boosts,
        "slipstream_boosts": slipstream_boosts,
        "curve_warnings": warnings, "offroad_s": round(offroad_steps * DT, 1),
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
