#!/usr/bin/env python3
"""Medição da correção 7 cirúrgica da 5A (cama opponent_pass).

Sementes FRESCAS declaradas ANTES de rodar, fora de todas as já
usadas (correção 6: fresco 540000+, ajuste 520000+): normal
560000-560031 (32/pista/perfil, n=96/perfil), fácil/difícil
560000-560015 (n=48/perfil). Perfis treinado/novato/nunca,
3 pistas. Reporta contagens/gaps/cauda da cama por perfil e
pista, pior janela de 60 s, fração da corrida sob o whoosh de
0,95 s e cues de drift sob a cama na janela real de 0,95 s
(antes a métrica usava 0,45 s e subcontava).

Uso: python3 tools/medicao_5a_correcao7.py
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

PROFILES = ("treinado", "novato", "nunca")


def _job(args):
    track, difficulty, profile, seed = args
    return run_race(track, difficulty, profile, seed)


def collect(difficulty, seeds):
    jobs = [(t, difficulty, p, s) for t in range(3)
            for p in PROFILES for s in seeds]
    with ProcessPoolExecutor(max_workers=4) as pool:
        return list(pool.map(_job, jobs))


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
            passes = [r["opponent_pass_audible"] for r in rows_p]
            print(
                f"{profile:9s} n={n} "
                f"win={sum(r['position'] == 1 for r in rows_p) / n:.0%} "
                f"pod={sum(r['position'] <= 3 for r in rows_p) / n:.0%} "
                f"t_med={statistics.median(r['time_s'] for r in rows_p):.1f}s "
                f"opp_pass_med={statistics.mean(passes):.1f} "
                f"opp_pass_max={max(passes)} "
                f"pass_gap_med={statistics.median([r.get('opponent_pass_gap_med', 0) for r in rows_p]):.1f}s "
                f"max60={max(r.get('opponent_pass_max_60s', 0) for r in rows_p)} "
                f"cama_frac={statistics.mean(r.get('opponent_pass_bed_frac', 0) for r in rows_p):.1%} "
                f"cama_frac_max={max(r.get('opponent_pass_bed_frac', 0) for r in rows_p):.1%} "
                f"drift_cues={statistics.mean(r.get('drift_cues', 0) for r in rows_p):.0f} "
                f"drift_sob_cama095={statistics.mean(r.get('drift_cues_under_pass', 0) for r in rows_p):.1f} "
                f"opp_eventos={statistics.mean(r['opponent_audible'] for r in rows_p):.1f}")


def main():
    plan = (("normal", list(range(560000, 560032))),
            ("facil", list(range(560000, 560016))),
            ("dificil", list(range(560000, 560016))))
    out = {}
    for difficulty, seeds in plan:
        rows = collect(difficulty, seeds)
        out[difficulty] = rows
        report(rows, difficulty)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "medicao_5a_correcao7_fresco.json")
    with open(path, "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("\nJSON:", path)


if __name__ == "__main__":
    main()
