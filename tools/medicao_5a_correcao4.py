#!/usr/bin/env python3
"""Medição final da correção 4 da 5A em sementes FRESCAS declaradas.

Sementes declaradas ANTES do aceite, sem ajuste nelas:
21000-21023 (normal, n=24/pista, n=72/célula, pareado n=72) e fácil
21000-21007 (n=8/pista, n=24/célula). Ajuste foi feito
nas sementes antigas 500-515. Pareado treinado x nunca-frear por
(pista, semente), IC95 da mediana por bootstrap (4000 reamostras,
semente fixa) e IC95 de Wilson para vitória.
Uso: python3 tools/medicao_5a_correcao4.py [--saida rows.json]
"""
import argparse
import json
import math
import os
import random
import statistics
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
from tools.balance_etapa1 import run_race  # noqa: E402


def _job(args):
    return run_race(*args)


def _wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - m), min(1.0, c + m))


def _boot_median_ci(diffs, seed=7):
    rng = random.Random(seed)
    n = len(diffs)
    meds = sorted(
        statistics.median(diffs[rng.randrange(n)] for _ in range(n))
        for _ in range(4000))
    return (round(meds[int(0.025 * len(meds))], 2),
            round(meds[int(0.975 * len(meds))], 2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--saida", default="")
    args = parser.parse_args()
    jobs = []
    for track in range(3):
        for seed in range(21000, 21024):
            for profile in ("treinado", "nunca", "novato"):
                jobs.append((track, "normal", profile, seed))
        for seed in range(21000, 21008):
            for profile in ("treinado", "nunca", "novato"):
                jobs.append((track, "facil", profile, seed))
    print("corridas", len(jobs), flush=True)
    rows = []
    if args.saida and os.path.exists(args.saida):
        with open(args.saida) as fh:
            rows = json.load(fh)
        done = {(r["track"], r["difficulty"], r["profile"],
                 r["seed"]) for r in rows}
        from kart_acessivel.track import get_tracks
        names = [t.name for t in get_tracks()]
        jobs = [j for j in jobs
                if (names[j[0]], j[1], j[2], j[3]) not in done]
        print("retomando:", len(rows), "prontas,",
              len(jobs), "restantes", flush=True)
    with Pool(4) as pool:
        for i, row in enumerate(
                pool.imap_unordered(_job, jobs, chunksize=2), 1):
            rows.append(row)
            if i % 48 == 0:
                print(i, "/", len(jobs), flush=True)
                if args.saida:
                    with open(args.saida, "w") as fh:
                        fh.write(json.dumps(rows))
    if args.saida:
        with open(args.saida, "w") as fh:
            fh.write(json.dumps(rows))

    by = {}
    for row in rows:
        by.setdefault((row["track"], row["difficulty"],
                       row["profile"]), []).append(row)
    print("\n== CELULAS (por pista) ==")
    for key, cell in sorted(by.items()):
        n = len(cell)
        win = sum(r["position"] == 1 for r in cell)
        lo, hi = _wilson(win, n)
        print(key, "n", n,
              f"win {win} ({win / n:.0%} IC{lo:.0%}-{hi:.0%})",
              "pod", sum(r["position"] <= 3 for r in cell),
              "last", sum(r["position"] == 8 for r in cell),
              "posmed", statistics.median(r["position"] for r in cell),
              "tmed", round(statistics.median(
                  r["time_s"] for r in cell), 1),
              "drift", round(statistics.mean(
                  r["drift_boosts"] for r in cell), 2),
              "vacuo", round(statistics.mean(
                  r["slipstream_boosts"] for r in cell), 2),
              "itens", round(statistics.mean(
                  r["items"] for r in cell), 2),
              "opp_aud", round(statistics.mean(
                  r.get("opponent_audible", 0) for r in cell), 1))
    print("\n== CELULAS (geral, 3 pistas) ==")
    for difficulty in ("facil", "normal", "dificil"):
        for profile in ("novato", "treinado", "nunca"):
            cell = [r for (t, d, p), v in by.items()
                    if d == difficulty and p == profile for r in v]
            if not cell:
                continue
            n = len(cell)
            win = sum(r["position"] == 1 for r in cell)
            lo, hi = _wilson(win, n)
            pod = sum(r["position"] <= 3 for r in cell)
            print(difficulty, profile, "n", n,
                  f"win {win} ({win / n:.0%} IC{lo:.0%}-{hi:.0%})",
                  "pod", f"{pod} ({pod / n:.0%})",
                  "last", sum(r["position"] == 8 for r in cell),
                  "posmed", statistics.median(
                      r["position"] for r in cell),
                  "tmed", round(statistics.median(
                      r["time_s"] for r in cell), 1))
    print("\n== PAREADO (nunca - perfil) ==")
    for base_profile in ("treinado", "novato"):
        for difficulty in ("facil", "normal", "dificil"):
            for track in ("Vale do Eco", "Serra da Neblina",
                          "Circuito do Farol", None):
                a = {(r["track"], r["seed"]): r
                     for (t, d, pr), v in by.items()
                     if d == difficulty and pr == base_profile
                     for r in v if track is None or t == track}
                b = {(r["track"], r["seed"]): r
                     for (t, d, pr), v in by.items()
                     if d == difficulty and pr == "nunca"
                     for r in v if track is None or t == track}
                keys = sorted(set(a) & set(b))
                if not keys:
                    continue
                diffs = [b[k]["time_s"] - a[k]["time_s"] for k in keys]
                print(base_profile, difficulty, track or "GERAL",
                      "n", len(keys),
                      "mediana", round(statistics.median(diffs), 2),
                      "IC95boot", _boot_median_ci(diffs),
                      "media", round(statistics.mean(diffs), 2),
                      "nunca_rapido", sum(x < 0 for x in diffs),
                      "win_base/nunca",
                      sum(a[k]["position"] == 1 for k in keys),
                      sum(b[k]["position"] == 1 for k in keys),
                      "pod_base/nunca",
                      sum(a[k]["position"] <= 3 for k in keys),
                      sum(b[k]["position"] <= 3 for k in keys))


if __name__ == "__main__":
    main()
