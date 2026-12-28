"""Grade reproduzível de fuga de casco em curva (correção 8 da 5A).

A correção 7 declarou "1344 casos, 6 acertos" sem ferramenta nem
teste que reproduzisse o número. Esta ferramenta define a grade
explicitamente e roda os 1344 casos:

  8 curvas (±0,35/±0,50/±0,65/±0,80, velocidade segura da curva)
  × 7 laterais do alvo (-0,75..0,75 passo 0,25)
  × 6 gaps de lançamento (15/20/25/30/40/55 m)
  × 2 ganhos de volante seguindo a fuga (0,85/1,0)
  × 2 lados do dono (0,30 para dentro / 0,30 para fora do alvo)
  = 1344 casos

Piloto: reação de 1,2 s após o primeiro aviso com escape_side,
vira para o lado da fuga até separar 0,45 do casco, depois solta
para o centro. Conta acertos (spin), saídas de pista
(|lateral| > 1,0) e o desfecho de cada caso. Uso:

    python3 tools/grade_fuga_curva.py [--json]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

CURVES = (-0.8, -0.65, -0.5, -0.35, 0.35, 0.5, 0.65, 0.8)
TARGET_LATERALS = (-0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75)
GAPS = (15.0, 20.0, 25.0, 30.0, 40.0, 55.0)
GAINS = (0.85, 1.0)
OWNER_SIDES = ("dentro", "fora")


def grid_cases():
    """Todos os casos da grade, na ordem declarada (1344)."""
    for curve in CURVES:
        inside = 1 if curve > 0 else -1
        for tlat in TARGET_LATERALS:
            for gap in GAPS:
                for gain in GAINS:
                    for side in OWNER_SIDES:
                        offset = 0.3 * inside if side == "dentro" \
                            else -0.3 * inside
                        olat = max(-0.95, min(0.95, tlat + offset))
                        yield (curve, tlat, gap, gain, olat)


def sim_case(curve, tlat, gap, gain, olat):
    """Um caso: (desfecho, maior |lateral| do alvo)."""
    from kart_acessivel.race import Kart, _step_projectiles
    from kart_acessivel.race import _use_item, curve_safe_speed
    from kart_acessivel.race import step_kart
    from kart_acessivel.track import Segment, Track

    speed = curve_safe_speed(curve)
    track = Track("t", "", [Segment(8000, curve)])
    owner = Kart("D", distance=0.0, speed=speed + 9,
                 item="casco", lateral=olat)
    target = Kart("A", distance=gap, speed=speed,
                  lateral=tlat, is_player=True)
    projs = []
    _use_item(owner, [], owner="D", karts=[owner, target],
              projectiles=projs)
    escape = None
    maxlat = abs(tlat)
    for i in range(60 * 14):
        t = i / 60
        steer = 0.0
        if escape and t >= 1.2:
            proj = projs[0] if projs else None
            sep = escape * (target.lateral - proj.lateral) \
                if proj else 9.0
            if sep < 0.45 and escape * target.lateral < 0.85:
                steer = escape * gain
            else:
                steer = max(-1.0, min(1.0, -target.lateral * 1.5))
        prev = target.distance
        target.speed = speed
        step_kart(target, track, 1 / 60, steer,
                  accelerate=True, brake=False)
        target.distance = prev + speed / 60
        target.speed = speed
        owner.distance += owner.speed / 60
        maxlat = max(maxlat, abs(target.lateral))
        for kart, code, data in _step_projectiles(
                projs, [owner, target], {"D": owner},
                1 / 60, track=track):
            if code == "casco_incoming" and kart is target \
                    and escape is None and data.get(
                        "escape_side") in ("esquerda", "direita"):
                escape = -1 if data["escape_side"] == \
                    "esquerda" else 1
            if code == "spin" and kart is target:
                return "hit", maxlat
            if code in ("casco_miss", "casco_blocked"):
                return code, maxlat
        if not projs:
            return "gone", maxlat
    return "timeout", maxlat


def run_grid(cases=None):
    """Roda a grade e resume: casos, acertos, fora da pista."""
    outcomes = {}
    hits = []
    off_track = 0
    total = 0
    for case in (grid_cases() if cases is None else cases):
        total += 1
        outcome, maxlat = sim_case(*case)
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        if outcome == "hit":
            hits.append(case)
        if maxlat > 1.0:
            off_track += 1
    return {"cases": total, "hits": len(hits),
            "off_track": off_track, "outcomes": outcomes,
            "hit_cases": [list(case) for case in hits]}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    result = run_grid()
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"casos={result['cases']} acertos={result['hits']} "
              f"({result['hits'] / max(1, result['cases']):.1%}) "
              f"fora_da_pista={result['off_track']} "
              f"desfechos={result['outcomes']}")
        for case in result["hit_cases"]:
            print("  acerto curva=%s alvo_lat=%s gap=%s ganho=%s "
                  "dono_lat=%s" % tuple(case))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
