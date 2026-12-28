#!/usr/bin/env python3
"""Medição da correção 5A: matriz pareada em paralelo + curvas isoladas.

Uso: python3 tools/medicao_5a.py --sementes 100,101,... [--celulas normal:treinado,...]
Cada célula: 3 pistas x sementes. Pareado treinado x nunca-frear por
(pista, semente): mesma seed de corrida e de piloto.
"""
import argparse, json, math, os, statistics, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.balance_etapa1 import run_race

def _job(args):
    track, difficulty, profile, seed = args
    return run_race(track, difficulty, profile, seed)

def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z*z/n
    c = (p + z*z/(2*n)) / d
    m = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return (max(0.0, c-m), min(1.0, c+m))

def curvas_isoladas():
    """Trecho de curvas sem itens: frear até a segura x nunca-frear."""
    from kart_acessivel.race import Kart, step_kart, curve_safe_speed, MAX_SPEED
    from kart_acessivel.track import Track, Segment
    # sequência tipo volta: retas curtas + curvas 0,5..0,9 alternando lado
    segs = []
    for curve in (0.5, -0.65, 0.8, -0.9, 0.65, -0.8, 0.9, -0.55):
        segs += [Segment(260, 0.0), Segment(220, curve)]
    segs.append(Segment(400, 0.0))
    track = Track("isolado", "", segs)
    starts, acc = [], 0.0
    for seg in segs:
        starts.append((acc, acc + seg.length, seg.curve)); acc += seg.length
    def run(brake, drift=True):
        k = Kart("P", speed=MAX_SPEED); t = 0.0; boosts = 0
        while k.distance < acc - 50 and t < 300:
            cur = track.curve_at(k.distance)
            nxt = next(((a, c) for a, b, c in starts
                        if a > k.distance and abs(c) >= 0.45), None)
            br = False
            if brake and nxt:
                safe = curve_safe_speed(nxt[1])
                if k.speed > safe and (k.speed**2 - safe**2) / 40.0 >= nxt[0] - k.distance:
                    br = True
            ev = step_kart(k, track, 1/60, cur if abs(cur) >= 0.3 else 0.0,
                           not br, br,
                           drift=drift and abs(cur) >= 0.35)
            boosts += sum(1 for c, _ in ev if c == "drift_boost")
            t += 1/60
        return round(t, 2), boosts
    return {"frear": run(True), "frear_sem_drift": run(True, False),
            "nunca_frear": run(False)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sementes", required=True)
    ap.add_argument("--celulas", default="facil:novato,facil:treinado,normal:novato,normal:treinado,normal:especialista,normal:nunca,dificil:novato,dificil:treinado,dificil:especialista,dificil:nunca")
    ap.add_argument("--saida", default="")
    args = ap.parse_args()
    seeds = [int(x) for x in args.sementes.split(",") if x.strip()]
    cells = [tuple(c.split(":")) for c in args.celulas.split(",")]
    jobs = [(t, d, p, s) for d, p in cells for t in range(3) for s in seeds]
    with Pool(4) as pool:
        rows = pool.map(_job, jobs)
    out = {"sementes": seeds, "celulas": {}, "curvas_isoladas": curvas_isoladas()}
    by = {}
    for r in rows: by.setdefault((r["difficulty"], r["profile"]), []).append(r)
    for (d, p), cell in sorted(by.items()):
        n = len(cell)
        win = sum(r["position"] == 1 for r in cell)
        pod = sum(r["position"] <= 3 for r in cell)
        last = sum(r["position"] == 8 for r in cell)
        lo, hi = wilson(win, n)
        leader_items = {}
        for r in cell:
            for k, v in r["leader_items"].items():
                leader_items[k] = leader_items.get(k, 0) + v
        lt = sum(r["leader_time_s"] for r in cell)
        ls = sum(r["leader_shield_s"] for r in cell)
        out["celulas"][f"{d}/{p}"] = {
            "n": n, "vitoria": f"{win}/{n} ({win/n:.0%}, IC95 {lo:.0%}-{hi:.0%})",
            "podio": f"{pod}/{n} ({pod/n:.0%})", "ultimo": f"{last}/{n} ({last/n:.0%})",
            "tempo_mediano_s": statistics.median(r["time_s"] for r in cell),
            "itens_media": round(statistics.mean(r["items"] for r in cell), 2),
            "drift_boosts_media": round(statistics.mean(r["drift_boosts"] for r in cell), 2),
            "vacuo_boosts": sorted(r["slipstream_boosts"] for r in cell),
            "vacuo_media": round(statistics.mean(r["slipstream_boosts"] for r in cell), 2),
            "leader_items": leader_items,
            "leader_shield_uptime": round(ls/lt, 3) if lt else None,
            "opponent_items_media": round(statistics.mean(r["opponent_items"] for r in cell), 1),
            "posicao_mediana": statistics.median(
                r["position"] for r in cell),
            "posicoes": sorted(r["position"] for r in cell)}
    for d in ("facil", "normal", "dificil"):
        a = {(r["track"], r["seed"]): r for r in by.get((d, "treinado"), [])}
        b = {(r["track"], r["seed"]): r for r in by.get((d, "nunca"), [])}
        keys = sorted(set(a) & set(b))
        if keys:
            diffs = [b[k]["time_s"] - a[k]["time_s"] for k in keys]
            out.setdefault("pareado", {})[d] = {
                "n": len(keys),
                "mediana_nunca_menos_treinado_s": round(statistics.median(diffs), 2),
                "nunca_mais_rapido": f"{sum(x < 0 for x in diffs)}/{len(keys)}",
                "vitoria_treinado": sum(a[k]["position"] == 1 for k in keys),
                "vitoria_nunca": sum(b[k]["position"] == 1 for k in keys),
                "podio_treinado": sum(a[k]["position"] <= 3 for k in keys),
                "podio_nunca": sum(b[k]["position"] <= 3 for k in keys)}
    # Pareado por pista (Farol é a pista 2): meta da correção 2.
    for d in ("facil", "normal", "dificil"):
        a = {(r["track"], r["seed"]): r for r in by.get((d, "treinado"), [])}
        b = {(r["track"], r["seed"]): r for r in by.get((d, "nunca"), [])}
        from kart_acessivel.track import get_tracks
        for track, track_obj in enumerate(get_tracks()):
            keys = sorted(k for k in set(a) & set(b)
                          if k[0] == track_obj.name)
            if keys:
                diffs = [b[k]["time_s"] - a[k]["time_s"] for k in keys]
                out.setdefault("pareado_por_pista", {})[f"{d}/pista{track}"] = {
                    "n": len(keys),
                    "mediana_nunca_menos_treinado_s": round(
                        statistics.median(diffs), 2),
                    "vitoria_treinado": sum(
                        a[k]["position"] == 1 for k in keys),
                    "vitoria_nunca": sum(
                        b[k]["position"] == 1 for k in keys)}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if args.saida:
        open(args.saida, "w").write(text + "\n")

if __name__ == "__main__":
    main()
