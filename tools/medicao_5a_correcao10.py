#!/usr/bin/env python3
"""Medição da correção 10 cirúrgica da 5A (fácil/nunca-frear).

Registra de forma reproduzível a evidência citada na correção
9 para o assert do fácil em ``tests/test_track_race.py``:
sementes 970000-970003 x 3 pistas, piloto audível do harness
(``tools/balance_etapa1.run_race``), dificuldade fácil,
perfis ``novato`` (freia) e ``nunca`` (nunca freia), n=12 por
perfil, pareado por (pista, semente).

Uso (a partir da raiz do projeto)::

    python3 tools/medicao_5a_correcao10.py

Escreve ``tools/medicao_5a_correcao10_970000.json`` com o
comando, o resumo por perfil, o pareado e uma linha por
corrida (pista/semente/perfil/posição/tempo). Nenhum
balanceamento é mexido por esta medição: ela só mede.
"""
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
from tools.balance_etapa1 import run_race  # noqa: E402
from kart_acessivel.track import get_tracks  # noqa: E402

SEEDS = list(range(970000, 970004))
PROFILES = ("novato", "nunca")
COMMAND = "python3 tools/medicao_5a_correcao10.py"


def _job(args):
    track, profile, seed = args
    row = run_race(track, "facil", profile, seed)
    return {
        "track": row["track"], "track_index": track,
        "seed": seed, "profile": profile,
        "position": row["position"], "time_s": row["time_s"],
    }


def summarize(rows):
    summary = {}
    for profile in PROFILES:
        mine = [r for r in rows if r["profile"] == profile]
        n = len(mine)
        summary[profile] = {
            "n": n,
            "wins": sum(r["position"] == 1 for r in mine),
            "podiums": sum(r["position"] <= 3 for r in mine),
            "podium_rate": sum(
                r["position"] <= 3 for r in mine) / n,
            "median_position": statistics.median(
                r["position"] for r in mine),
            "median_time_s": statistics.median(
                r["time_s"] for r in mine),
            "positions": sorted(r["position"] for r in mine),
        }
    paired = []
    for track in range(3):
        for seed in SEEDS:
            by_profile = {
                r["profile"]: r for r in rows
                if r["track_index"] == track and r["seed"] == seed}
            paired.append(
                by_profile["nunca"]["time_s"]
                - by_profile["novato"]["time_s"])
    summary["paired_nunca_minus_novato_s"] = {
        "n": len(paired),
        "median": statistics.median(paired),
        "mean": statistics.mean(paired),
        "nunca_faster": sum(delta < 0 for delta in paired),
        "deltas": paired,
    }
    return summary


def main():
    jobs = [(track, profile, seed)
            for track in range(3)
            for profile in PROFILES for seed in SEEDS]
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(_job, jobs))
    rows.sort(key=lambda r: (r["track_index"], r["seed"],
                             r["profile"]))
    summary = summarize(rows)
    artifact = {
        "command": COMMAND,
        "difficulty": "facil",
        "seeds": SEEDS,
        "tracks": [t.name for t in get_tracks()],
        "profiles": list(PROFILES),
        "pilot": "tools/balance_etapa1.run_race (audível, "
                 "dt=1/60, 7 oponentes, 2 voltas)",
        "summary": summary,
        "rows": rows,
    }
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "medicao_5a_correcao10_970000.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, ensure_ascii=False, indent=1)
    for profile in PROFILES:
        s = summary[profile]
        print(
            f"{profile}: n={s['n']} vitória {s['wins']}/{s['n']} "
            f"pódio {s['podiums']}/{s['n']} "
            f"({s['podium_rate']:.0%}) "
            f"mediana {s['median_position']}º "
            f"tempo mediano {s['median_time_s']:.1f} s "
            f"posições {s['positions']}")
    paired = summary["paired_nunca_minus_novato_s"]
    print(
        f"pareado nunca-novato: mediana {paired['median']:+.2f} s "
        f"média {paired['mean']:+.2f} s "
        f"nunca mais rápido em {paired['nunca_faster']}/"
        f"{paired['n']}")
    print("JSON:", path)


if __name__ == "__main__":
    main()
