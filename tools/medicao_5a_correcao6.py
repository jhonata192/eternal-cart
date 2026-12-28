#!/usr/bin/env python3
"""Medição da correção 6 da 5A (Farol/topo/cauda/cama).

Sementes de AJUSTE (não são aceite): 520000+ (normal
520000-520015, fácil/difícil 520000-520007).
Sementes FRESCAS de aceite, declaradas ANTES de rodar e fora de
todas as já usadas (incl. 47000+, 610001+, 730000+, 880000+,
21000-21023, 31000+, 99001+, solo 1-8, ajuste 42000/43000+):
normal 540000-540031 (32 por pista/perfil, n=96/perfil),
fácil e difícil 540000-540015 (16 por pista/perfil,
n=48/perfil). Perfis treinado/novato/nunca, 3 pistas.

Uso: python3 tools/medicao_5a_correcao6.py ajuste|fresco
(requer pygame via config; sem numpy.)
"""
import json
import math
import os
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
from tools.balance_etapa1 import run_race  # noqa: E402
from kart_acessivel.track import get_tracks  # noqa: E402

PROFILES = ("treinado", "novato", "nunca")


def _job(args):
    track, difficulty, profile, seed = args
    return run_race(track, difficulty, profile, seed)


def collect(difficulty, seeds):
    jobs = [(t, difficulty, p, s) for t in range(3)
            for p in PROFILES for s in seeds]
    with ProcessPoolExecutor(max_workers=4) as pool:
        return list(pool.map(_job, jobs))


def wilson(k, n):
    if not n:
        return (0.0, 0.0)
    z = 1.96
    phat = k / n
    den = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / den
    half = z * math.sqrt(phat * (1 - phat) / n
                         + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def bootstrap_median_ci(diffs, seed=12345, reps=4000):
    if not diffs:
        return (0.0, 0.0)
    rng = random.Random(seed)
    medians = []
    n = len(diffs)
    for _ in range(reps):
        medians.append(statistics.median(
            diffs[rng.randrange(n)] for _ in range(n)))
    medians.sort()
    return (medians[int(0.025 * reps)], medians[int(0.975 * reps)])


def cell(rows, track_name, profile):
    return [r for r in rows if r["track"] == track_name
            and r["profile"] == profile]


def report(rows, difficulty):
    tracks = [t.name for t in get_tracks()]
    print(f"\n== {difficulty} ==")
    for track_name in tracks + ["GERAL"]:
        print(f"-- {track_name}")
        for profile in PROFILES:
            rows_p = [r for r in rows if r["profile"] == profile
                      and (track_name == "GERAL"
                           or r["track"] == track_name)]
            n = len(rows_p)
            wins = sum(r["position"] == 1 for r in rows_p)
            lo, hi = wilson(wins, n)
            podium = sum(r["position"] <= 3 for r in rows_p) / n
            last = sum(r["position"] == 8 for r in rows_p) / n
            items = {}
            for r in rows_p:
                for k, v in r["item_types"].items():
                    items[k] = items.get(k, 0) + v
            by = {}
            for r in rows_p:
                for k, v in r["opponent_audible_by"].items():
                    by[k] = by.get(k, 0) + v / n
            print(
                f"{profile:9s} n={n} win={wins/n:.0%} "
                f"IC[{lo:.0%},{hi:.0%}] podio={podium:.0%} "
                f"ultimo={last:.0%} pos_med="
                f"{statistics.median(r['position'] for r in rows_p)} "
                f"t_med={statistics.median(r['time_s'] for r in rows_p):.1f}s "
                f"itens={items} drift="
                f"{statistics.mean(r['drift_boosts'] for r in rows_p):.1f} "
                f"slip={statistics.mean(r['slipstream_boosts'] for r in rows_p):.1f} "
                f"opp_eventos={statistics.mean(r['opponent_audible'] for r in rows_p):.1f} "
                f"opp_by={ {k: round(v,1) for k,v in by.items()} } "
                f"opp_pass={statistics.mean(r['opponent_pass_audible'] for r in rows_p):.0f} "
                f"pass_gap_med={statistics.median([r.get('opponent_pass_gap_med',0) for r in rows_p]):.1f}s "
                f"drift_cues={statistics.mean(r.get('drift_cues',0) for r in rows_p):.0f} "
                f"drift_sob_cama={statistics.mean(r.get('drift_cues_under_pass',0) for r in rows_p):.1f} "
                f"lider_tempo={statistics.mean(r['leader_time_s']/max(1.0,r['time_s']) for r in rows_p):.0%} "
                f"raio={items.get('raio',0)}/{sum(items.values())}="
                f"{items.get('raio',0)/max(1,sum(items.values())):.1%} "
                f"opp_total={statistics.mean(r['opponent_total_audible'] for r in rows_p):.0f}")
        # pareado por (pista, semente)
        for a, b in (("nunca", "treinado"), ("nunca", "novato")):
            diffs = []
            faster = 0
            for track_name2 in tracks:
                if track_name != "GERAL" and track_name2 != track_name:
                    continue
                ra = {r["seed"]: r for r in cell(rows, track_name2, a)}
                rb = {r["seed"]: r for r in cell(rows, track_name2, b)}
                for seed in sorted(set(ra) & set(rb)):
                    d = ra[seed]["time_s"] - rb[seed]["time_s"]
                    diffs.append(d)
                    faster += d < 0
            lo, hi = bootstrap_median_ci(diffs)
            print(f"  pareado {a}-{b}: mediana="
                  f"{statistics.median(diffs):+.2f}s "
                  f"IC95[{lo:+.2f},{hi:+.2f}] "
                  f"{a} mais rapido {faster}/{len(diffs)}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "ajuste"
    if mode == "fresco":
        plan = (("normal", list(range(540000, 540032))),
                ("facil", list(range(540000, 540016))),
                ("dificil", list(range(540000, 540016))))
    elif mode == "ajuste-normal":
        plan = (("normal", list(range(520000, 520016))),)
    else:
        plan = (("normal", list(range(520000, 520016))),
                ("facil", list(range(520000, 520008))),
                ("dificil", list(range(520000, 520008))))
    out = {}
    for difficulty, seeds in plan:
        rows = collect(difficulty, seeds)
        out[difficulty] = rows
        report(rows, difficulty)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        f"medicao_5a_correcao6_{mode}.json")
    with open(path, "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("\nJSON:", path)


if __name__ == "__main__":
    main()
