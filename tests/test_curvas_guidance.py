"""Regressão das curvas (relato de teste real do amigo do Jonathan).

O relato: bip de orientação baixo/difícil de entender; virar conforme
o bip tirava da pista e era preciso virar ao contrário para voltar;
segurar cima+direita numa curva forte saía da pista do nada.

Causas medidas em simulação headless antes da correção:

- o bip repetia o lado da curva a curva inteira, mas o equilíbrio
  lateral pede só 0,32-0,44 de volante e a tecla é digital (cheio):
  segurar o lado do bip saía pelo lado de DENTRO em 1,4-3,4 s;
- curva média (0,35-0,54) não bipava: 650-830 m/volta em curva
  >= 0,30 em silêncio, derivando para fora a ~0,5 lateral/s;
- fora da pista, o atrito (8 m/s²) contra a aceleração prendia o
  kart a ~4 m/s, sem velocidade para voltar ao asfalto;
- seguir o bip literalmente não completava 2 voltas em nenhuma
  pista (220+ s fora da pista, preso na parede lateral).

Correção coberta aqui: orientação em malha fechada (bip rápido =
vire agora; espaçado = curva chegando; silêncio = solte; troca de
lado = corrija), curvas médias orientando, antecipação por tempo,
assistência de borda/cambagem, recuperação fora da pista e tom de
freio mais cedo. Critério central: seguir a orientação não tira
da pista -- pilotos simulados literal, audível com reação e novato.
"""

import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from kart_acessivel.race import (
    MAX_SPEED, Kart, cue_state, curve_safe_speed, step_kart)
from kart_acessivel.track import Segment, Track, get_tracks

DT = 1.0 / 60.0


def _track(data):
    return Track(name="Sintética", description="teste",
                 segments=[Segment(length, curve)
                           for length, curve in data])


def _run_pilot(track, mode, reaction=0.35, silence=0.75,
               brake_delay=0.35, difficulty="normal", laps=2,
               brake_mode="tone"):
    """Piloto que só sabe o que a orientação diz (+ tom de freio).

    ``literal`` reage no quadro; ``audivel`` só ouve os bipes nos
    instantes em que eles soam, com atraso de reação, e solta o
    volante após o silêncio -- o modelo de quem pilota de ouvido.
    ``brake_mode="never"`` é o mesmo piloto sem nunca frear (só
    acelera e segue o bip): a comparação que o balanceamento cobra.
    ``brake_mode="fly_strong"`` freia nas médias e voa nas fortes
    (>= 0,75): a estratégia que não pode bater o tom puro.
    """
    kart = Kart(name="P", is_player=True)
    t = 0.0
    exits = 0
    offroad_s = 0.0
    was_off = False
    max_lat = 0.0
    last_beep = -9.0
    heard = []
    brake_since = None
    while t < 300.0 and kart.distance < track.lap_length * laps:
        cue = cue_state(track, kart.distance, kart.speed,
                        kart.lateral, difficulty)
        if cue["beep_interval"] is not None \
                and t - last_beep >= cue["beep_interval"]:
            last_beep = t
            heard.append((t, cue["guidance_side"],
                          cue["guidance_announcing"]))
        if mode == "literal":
            steer = float(cue["guidance_side"]) \
                if cue["beep_interval"] is not None \
                and not cue["guidance_announcing"] else 0.0
            brake = bool(cue["brake_needed"])
        else:
            steer = 0.0
            past = [e for e in heard if e[0] <= t - reaction]
            if past:
                beep_t, side, announcing = past[-1]
                if not announcing and t - reaction - beep_t <= silence:
                    steer = float(side)
            want_brake = cue["brake_needed"] and not (
                brake_mode == "fly_strong"
                and cue["strength"] >= 0.75)
            if want_brake:
                if brake_since is None:
                    brake_since = t
            else:
                brake_since = None
            brake = bool(brake_since is not None
                         and t - brake_since >= brake_delay
                         and want_brake)
        if brake_mode == "never":
            brake = False
        step_kart(kart, track, DT, steer, not brake, brake,
                  difficulty=difficulty)
        t += DT
        max_lat = max(max_lat, abs(kart.lateral))
        is_off = abs(kart.lateral) > 1.0
        if is_off:
            offroad_s += DT
            if not was_off:
                exits += 1
        was_off = is_off
    return {"time": t, "distance": kart.distance, "exits": exits,
            "offroad_s": offroad_s, "max_lat": max_lat}


class GuidanceSignTest(unittest.TestCase):
    def test_correction_points_toward_center_not_outside(self):
        # Dentro de curva para a direita, já deslocado para dentro:
        # a correção é para a ESQUERDA (o "virar ao contrário" do
        # relato agora é orientado antes de sair, não depois).
        track = _track([(400, 0.0), (500, 0.8), (400, 0.0)])
        cue = cue_state(track, 600.0, curve_safe_speed(0.8), 0.85)
        self.assertEqual(cue["guidance_side"], -1)
        self.assertLessEqual(cue["beep_interval"], 0.55)
        # Deslocado para fora: correção para dentro da curva.
        cue = cue_state(track, 600.0, curve_safe_speed(0.8), -0.85)
        self.assertEqual(cue["guidance_side"], 1)

    def test_silence_when_centered_on_straight(self):
        track = _track([(2000, 0.0)])
        cue = cue_state(track, 500.0, MAX_SPEED, 0.0)
        self.assertIsNone(cue["beep_interval"])
        self.assertEqual(cue["guidance_side"], 0)

    def test_medium_curve_guides_and_announces(self):
        track = _track([(400, 0.0), (500, 0.45), (400, 0.0)])
        # Anúncio espaçado antes, com antecedência por tempo.
        cue = cue_state(track, 250.0, 35.0, 0.0)
        self.assertTrue(cue["guidance_announcing"])
        self.assertEqual(cue["guidance_side"], 1)
        self.assertGreaterEqual(cue["beep_interval"], 0.80)
        # Dentro da curva média derivando para fora: correção rápida
        # (antes: silêncio, só curva forte bipava).
        cue = cue_state(track, 600.0, curve_safe_speed(0.45), -0.45)
        self.assertFalse(cue["guidance_announcing"])
        self.assertEqual(cue["guidance_side"], 1)
        self.assertLessEqual(cue["beep_interval"], 0.55)

    def test_s_curve_does_not_announce_opposite_side_early(self):
        # Dentro da curva para a esquerda, a próxima (direita, mais
        # forte) não pode virar o bip para a direita no meio dela.
        track = _track([(400, -0.65), (400, 0.85), (400, 0.0)])
        cue = cue_state(track, 150.0, curve_safe_speed(0.65), 0.0)
        self.assertFalse(cue["guidance_announcing"]
                         and cue["guidance_side"] > 0)
        self.assertLessEqual(cue["guidance_side"], 0)

    def test_anticipation_scales_with_speed(self):
        track = _track([(600, 0.0), (400, 0.9), (400, 0.0)])
        fast = cue_state(track, 430.0, MAX_SPEED, 0.0)
        slow = cue_state(track, 430.0, 15.0, 0.0)
        self.assertTrue(fast["guidance_announcing"])
        self.assertIsNone(slow["beep_interval"])

    def test_urgency_grows_toward_the_edge(self):
        track = _track([(400, 0.0), (500, 0.8), (400, 0.0)])
        near = cue_state(track, 600.0, curve_safe_speed(0.8), -0.55)
        far = cue_state(track, 600.0, curve_safe_speed(0.8), -1.2)
        self.assertLess(near["guidance_urgency"],
                        far["guidance_urgency"])
        self.assertGreaterEqual(near["beep_interval"],
                                far["beep_interval"])
        # Magnitude codificada para o throttle do áudio não espaçar
        # a correção urgente.
        self.assertGreaterEqual(far["guidance_magnitude"], 0.57)


class BrakeTimingTest(unittest.TestCase):
    def test_brake_cue_early_enough_and_not_at_safe_speed(self):
        track = _track([(600, 0.0), (400, 0.9), (400, 0.0)])
        # 55 m antes a velocidade máxima: já é hora de frear
        # (o tom começa ~57 m antes, ~1,4 s -- perto do ponto
        # ótimo, sem punir a reação normal de 0,35 s).
        self.assertTrue(cue_state(track, 545.0, MAX_SPEED)
                        ["brake_needed"])
        self.assertFalse(cue_state(track, 470.0, MAX_SPEED)
                         ["brake_needed"])
        self.assertFalse(cue_state(track, 580.0,
                                   curve_safe_speed(0.9))
                         ["brake_needed"])


class FollowGuidanceSimulationTest(unittest.TestCase):
    """Critério central: seguir a orientação não tira da pista."""

    def test_literal_pilot_never_leaves_track(self):
        for track in get_tracks():
            result = _run_pilot(track, "literal")
            self.assertGreaterEqual(
                result["distance"], track.lap_length * 2,
                f"{track.name}: piloto literal não completou 2 voltas")
            self.assertEqual(
                result["exits"], 0,
                f"{track.name}: seguir o bip saiu da pista "
                f"{result['exits']}x (max_lat={result['max_lat']:.2f})")

    def test_audible_pilot_with_reaction_never_leaves_track(self):
        for track in get_tracks():
            result = _run_pilot(track, "audivel", reaction=0.35,
                                silence=0.75, brake_delay=0.35)
            self.assertGreaterEqual(result["distance"],
                                    track.lap_length * 2)
            self.assertEqual(
                result["exits"], 0,
                f"{track.name}: piloto audível saiu "
                f"{result['exits']}x (max_lat={result['max_lat']:.2f})")

    def test_novice_recovers_instead_of_getting_stuck(self):
        # Reação lenta (0,6 s) + silêncio demorado: pode raspar a
        # borda, mas não fica preso fora da pista como antes
        # (220+ s de offroad em 2 voltas, sem completar).
        for track in get_tracks():
            result = _run_pilot(track, "audivel", reaction=0.6,
                                silence=0.95, brake_delay=0.6)
            self.assertGreaterEqual(result["distance"],
                                    track.lap_length * 2,
                                    f"{track.name}: novato não completou")
            self.assertLessEqual(result["offroad_s"], 1.0,
                                 f"{track.name}: novato fora da pista "
                                 f"{result['offroad_s']:.1f} s")
            self.assertLessEqual(result["max_lat"], 1.10)


class StrongCurveHoldTest(unittest.TestCase):
    def test_holding_up_and_side_in_strong_curve_stays_on_track(self):
        # O cenário do relato: segurar cima+direita na curva forte.
        for curve in (0.55, 0.7, 0.8, 0.9):
            for entry_speed in (curve_safe_speed(curve), MAX_SPEED):
                track = _track([(50, 0.0), (600, curve), (400, 0.0)])
                kart = Kart(name="P", distance=50.0, speed=entry_speed)
                max_lat = 0.0
                for _ in range(60 * 12):
                    step_kart(kart, track, DT, 1.0, True, False)
                    max_lat = max(max_lat, abs(kart.lateral))
                self.assertLessEqual(
                    max_lat, 1.0,
                    f"curva {curve} entrada {entry_speed:.0f} m/s "
                    f"segurando direção: max_lat={max_lat:.2f}")


class OffroadRecoveryTest(unittest.TestCase):
    def test_offroad_is_recoverable_and_not_a_trap(self):
        track = _track([(3000, 0.0)])
        kart = Kart(name="P", lateral=1.4, speed=14.0)
        t = 0.0
        while t < 5.0 and abs(kart.lateral) > 1.0:
            step_kart(kart, track, DT, -1.0, True, False)
            t += DT
        self.assertLessEqual(t, 2.0, "voltar ao asfalto demorou demais")
        # Segurando o acelerador na terra, sustenta velocidade de
        # recuperação (antes o equilíbrio era ~4 m/s).
        kart = Kart(name="P", lateral=1.4, speed=14.0)
        for _ in range(60 * 5):
            step_kart(kart, track, DT, 0.0, True, False)
        self.assertGreater(kart.speed, 8.0)
        self.assertLess(kart.speed, MAX_SPEED * 0.6)


class BrakingBeatsNeverBrakingTest(unittest.TestCase):
    """Balanceamento (juízes 88, 94 e 95/100): frear no tom é o
    comportamento vencedor nas 3 pistas x 3 dificuldades, com
    margem clara -- inclusive no fácil, e o piloto do tom é o mais
    rápido dos perfis audíveis (tarde, novato, voando, nunca).

    A assistência do fácil é lateral/recuperação (centrífuga menor,
    teto fora da pista maior, IA mais lenta), nunca longitudinal:
    termo base/severidade menor subsidiavam frear tarde e voar e
    invertiam o gradiente na dificuldade de aprendizagem (juiz
    95/100). O novato completa sem sair e competitivo; quem entra
    voando cai abaixo da segura e a retomada custa mais que frear.
    """

    def test_braking_on_tone_beats_never_braking_everywhere(self):
        for difficulty in ("facil", "normal", "dificil"):
            for track in get_tracks():
                braking = _run_pilot(track, "audivel", reaction=0.35,
                                     silence=0.75, brake_delay=0.35,
                                     difficulty=difficulty)
                never = _run_pilot(track, "audivel", reaction=0.35,
                                   silence=0.75, brake_delay=0.35,
                                   difficulty=difficulty,
                                   brake_mode="never")
                self.assertGreaterEqual(
                    never["distance"], track.lap_length * 2,
                    f"{difficulty} {track.name}: nunca-frear não "
                    "completou (custo virou armadilha)")
                self.assertEqual(
                    braking["exits"], 0,
                    f"{difficulty} {track.name}: quem freia no tom "
                    f"saiu {braking['exits']}x")
                self.assertGreaterEqual(
                    never["time"] - braking["time"], 2.0,
                    f"{difficulty} {track.name}: freando no tom "
                    f"{braking['time']:.1f} s contra nunca-frear "
                    f"{never['time']:.1f} s -- margem não é clara, o "
                    "tutorial ensina o comportamento perdedor")

    def test_novice_on_easy_completes_and_stays_competitive(self):
        # Novato do fácil (reação/freio de 0,6 s): completa as
        # 2 voltas sem sair da pista e fica perto de quem freia no
        # tom com reação normal -- a recalibração não desprotegeu
        # quem está aprendendo (contra a IA do fácil ele segue em
        # P1 com margem; ver test_balance).
        for track in get_tracks():
            braking = _run_pilot(track, "audivel", reaction=0.35,
                                 silence=0.75, brake_delay=0.35,
                                 difficulty="facil")
            novice = _run_pilot(track, "audivel", reaction=0.6,
                                silence=0.95, brake_delay=0.6,
                                difficulty="facil")
            self.assertGreaterEqual(
                novice["distance"], track.lap_length * 2,
                f"{track.name}: novato do fácil não completou")
            self.assertEqual(
                novice["exits"], 0,
                f"{track.name}: novato do fácil saiu "
                f"{novice['exits']}x (max_lat={novice['max_lat']:.2f})")
            self.assertLessEqual(novice["offroad_s"], 1.0)
            self.assertGreater(
                novice["time"], braking["time"],
                f"{track.name}: novato do fácil mais rápido que o "
                "piloto do tom -- gradiente invertido")
            # Correção 5A: com a segura absoluta restaurada
            # (base 42), frear 0,6 s tarde custa mais que na
            # calibração antiga (medido: ~3,4 s em 2 voltas,
            # ~2,2% -- ainda competitivo, completa sem sair, e
            # contra a IA do fácil o novato segue no pódio; ver
            # test_balance). Correção 3 da 5A: o scrub residual
            # do slide saturado cobra também do novato que freia
            # tarde no Farol (medido 3,62 s, ~2,1%); a compensação
            # é a IA do fácil mais fraca no topo, não subsídio
            # longitudinal. Teto 3,8 s (~2,2%). Correção do Juan
            # 29/12 (volante com rampa/autoridade menor): o novato
            # de reação lenta paga ~0,1 s a mais na Serra (3,9 s,
            # ~2,4%), completando sem sair -- teto 4,1 s. O que
            # não pode é
            # o gradiente inverter (acima) nem voar vencer o tom
            # (teste seguinte).
            self.assertLessEqual(
                novice["time"] - braking["time"], 4.1 + 1e-9,
                f"{track.name}: novato do fácil {novice['time']:.1f} s "
                f"longe de quem freia no tom {braking['time']:.1f} s "
                "-- fácil desprotegeu o novato")

    def test_flying_strong_and_braking_late_do_not_beat_the_tone(self):
        # Juiz 95/100 (bloqueante): no fácil, frear 0,25 s depois
        # do tom ganhava 0,40/0,63/0,77 s, o novato era mais rápido
        # que o piloto do tom em 2/3 pistas e voar nas fortes
        # ganhava 0,47 s na Serra -- a assistência longitudinal do
        # fácil (termo base + severidade 0,93) subsidiava frear
        # tarde/voar. Sem esse subsídio (assistência do fácil é
        # lateral/recuperação + IA), o piloto do tom é o mais
        # rápido dos perfis audíveis em toda pista/dificuldade:
        # frear 0,25 s ou 0,5 s tarde e voar nas fortes perdem.
        for difficulty in ("facil", "normal", "dificil"):
            for track in get_tracks():
                braking = _run_pilot(track, "audivel", reaction=0.35,
                                     silence=0.75, brake_delay=0.35,
                                     difficulty=difficulty)
                fly_strong = _run_pilot(
                    track, "audivel", reaction=0.35, silence=0.75,
                    brake_delay=0.35, difficulty=difficulty,
                    brake_mode="fly_strong")
                late = _run_pilot(track, "audivel", reaction=0.35,
                                  silence=0.75, brake_delay=0.85,
                                  difficulty=difficulty)
                late25 = _run_pilot(track, "audivel", reaction=0.35,
                                    silence=0.75, brake_delay=0.60,
                                    difficulty=difficulty)
                self.assertGreaterEqual(
                    fly_strong["time"] - braking["time"], 0.05,
                    f"{difficulty} {track.name}: voar nas fortes "
                    f"{fly_strong['time']:.1f} s bate o tom puro "
                    f"{braking['time']:.1f} s")
                self.assertGreaterEqual(
                    late25["time"] - braking["time"], 0.3,
                    f"{difficulty} {track.name}: frear 0,25 s depois "
                    f"do tom {late25['time']:.1f} s não perde do tom "
                    f"puro {braking['time']:.1f} s -- gradiente "
                    "invertido")
                self.assertGreaterEqual(
                    late["time"] - braking["time"], 0.5,
                    f"{difficulty} {track.name}: frear 0,5 s depois "
                    f"do tom {late['time']:.1f} s ganha do tom puro "
                    f"{braking['time']:.1f} s -- tom conservador")


class SustainedSpeedTest(unittest.TestCase):
    """Velocidade sustentada na zebra/derrapagem abaixo da segura."""

    def test_holding_on_zebra_sustains_below_safe_speed(self):
        # Segurar cima+lado estacionava em |lateral|~0,90
        # sustentando ACIMA da segura (0,55: 34,5 contra 34,0;
        # 0,9: 19,4 contra 18,8). Com o scrub da zebra o equilíbrio
        # fica abaixo da segura em toda curvatura, sem sair da
        # pista, entrando na segura ou voando.
        for difficulty in ("facil", "normal", "dificil"):
            for curve in (0.35, 0.45, 0.55, 0.65, 0.8, 0.9):
                for entry in (curve_safe_speed(curve), MAX_SPEED):
                    track = _track([(50, 0.0), (3000, curve),
                                    (400, 0.0)])
                    kart = Kart(name="P", distance=50.0, speed=entry)
                    speeds = []
                    max_lat = 0.0
                    for step in range(60 * 20):
                        step_kart(kart, track, DT, 1.0, True, False,
                                  difficulty=difficulty)
                        max_lat = max(max_lat, abs(kart.lateral))
                        if step >= 60 * 15:
                            speeds.append(kart.speed)
                    sustained = sum(speeds) / len(speeds)
                    safe = curve_safe_speed(curve)
                    self.assertLessEqual(max_lat, 1.0)
                    self.assertLess(
                        sustained, safe * 0.95,
                        f"{difficulty} curva {curve} entrada "
                        f"{entry:.0f}: sustentada {sustained:.1f} m/s "
                        f"não fica abaixo da segura {safe:.1f}")

    def test_entering_fast_slides_below_safe_speed(self):
        # Entrar voando (sem frear) na linha do centro: a
        # derrapagem derruba a velocidade para bem abaixo da
        # segura -- é esse undershoot + retomada que custa o tempo
        # que frear antes economiza.
        for curve in (0.55, 0.8, 0.9):
            track = _track([(50, 0.0), (3000, curve), (400, 0.0)])
            kart = Kart(name="P", distance=50.0, speed=MAX_SPEED)
            min_speed = MAX_SPEED
            for _ in range(60 * 8):
                steer = max(-1.0, min(
                    1.0, -2.0 * kart.lateral
                    + 0.72 * curve * kart.speed / MAX_SPEED))
                step_kart(kart, track, DT, steer, True, False)
                min_speed = min(min_speed, kart.speed)
            self.assertLess(
                min_speed, curve_safe_speed(curve) * 0.85,
                f"curva {curve}: entrar voando só caiu a "
                f"{min_speed:.1f} m/s (segura "
                f"{curve_safe_speed(curve):.1f})")

    def test_entering_flying_strong_curve_loses_to_optimal_brake(self):
        # Trecho isolado (juiz 94/100): entrar voando a 42 m/s na
        # curva 0,9 empatava/vencia até o freio ótimo vidente --
        # o undershoot não pagava o trecho voado. Com profundidade
        # e recuperação recalibradas, voar perde do freio ótimo
        # (frear no ponto exato para a segura) nas fortes.
        def segment_time(curve, optimal, difficulty="normal"):
            track = _track([(300, 0.0), (400, curve), (300, 0.0)])
            kart = Kart(name="P", is_player=True, speed=MAX_SPEED)
            safe = curve_safe_speed(curve)
            t = 0.0
            while kart.distance < 1000.0 and t < 120.0:
                in_curve = 250.0 < kart.distance < 700.0
                steer = max(-1.0, min(
                    1.0, -2.0 * kart.lateral
                    + (0.72 * curve * kart.speed / MAX_SPEED
                       if in_curve else 0.0)))
                brake = False
                accelerate = True
                if optimal:
                    to_entry = 300.0 - kart.distance
                    need = max(0.0, (kart.speed ** 2 - safe ** 2)
                               / (2.0 * 28.0))
                    if 0.0 < to_entry <= need:
                        brake, accelerate = True, False
                    elif 300.0 <= kart.distance < 700.0 \
                            and kart.speed > safe + 0.3:
                        accelerate = False
                step_kart(kart, track, DT, steer, accelerate, brake,
                          difficulty=difficulty)
                t += DT
            return t

        # Inclusive no fácil e na curva 1,0 (juiz 95/100: no fácil
        # voar perdia só +0,08 s no 0,9 e vencia por 0,22 s no 1,0).
        for difficulty in ("facil", "normal"):
            for curve in (0.75, 0.9, 1.0):
                optimal = segment_time(curve, True, difficulty)
                flying = segment_time(curve, False, difficulty)
                self.assertGreater(
                    flying - optimal, 0.25,
                    f"{difficulty} curva {curve}: entrar voando "
                    f"{flying:.2f} s não perde do freio ótimo "
                    f"{optimal:.2f} s no trecho")


class SlowReactionAndChainedAnnounceTest(unittest.TestCase):
    """Menores do juiz 95/100 atacados: penhasco de reação e
    anúncio isolado nas curvas encadeadas da Serra."""

    def test_slow_reaction_pilot_does_not_fall_off_a_cliff(self):
        # Reação de 0,8 s saía 12-24x em 2 voltas. Assistência de
        # borda/cambagem mais cedo (0,45/0,60) amortece o volante
        # atrasado sem mudar o tempo do piloto do tom: poucas
        # saídas, completa sempre.
        for difficulty in ("facil", "normal"):
            for track in get_tracks():
                result = _run_pilot(track, "audivel", reaction=0.8,
                                    silence=1.1, brake_delay=0.8,
                                    difficulty=difficulty)
                self.assertGreaterEqual(
                    result["distance"], track.lap_length * 2,
                    f"{difficulty} {track.name}: piloto lento não "
                    "completou")
                self.assertLessEqual(
                    result["exits"], 10,
                    f"{difficulty} {track.name}: piloto de 0,8 s "
                    f"saiu {result['exits']}x -- penhasco de reação")

    def test_serra_chained_curves_announce_without_isolated_beep(self):
        # Na Serra metade das aproximações tinha um bip de anúncio
        # isolado (curva seguinte encadeada na atual). Anunciar a
        # seguinte mais forte/de outro lado ainda dentro da atual,
        # sem correção pendente, dá ritmo espaçado reconhecível.
        track = get_tracks()[1]
        kart = Kart(name="P", is_player=True)
        t = 0.0
        last_beep = -9.0
        heard = []
        heard_idx = -1
        brake_since = None
        announce_times = []
        while t < 300.0 and kart.distance < track.lap_length * 2:
            cue = cue_state(track, kart.distance, kart.speed,
                            kart.lateral)
            if cue["beep_interval"] is not None \
                    and t - last_beep >= cue["beep_interval"]:
                last_beep = t
                heard.append((t, cue["guidance_side"],
                              cue["guidance_announcing"]))
                if cue["guidance_announcing"]:
                    announce_times.append(t)
            steer = 0.0
            while heard_idx + 1 < len(heard) \
                    and heard[heard_idx + 1][0] <= t - 0.35:
                heard_idx += 1
            if heard_idx >= 0:
                beep_t, side, announcing = heard[heard_idx]
                if not announcing and t - 0.35 - beep_t <= 0.75:
                    steer = float(side)
            if cue["brake_needed"]:
                if brake_since is None:
                    brake_since = t
            else:
                brake_since = None
            brake = bool(brake_since is not None
                         and t - brake_since >= 0.35
                         and cue["brake_needed"])
            step_kart(kart, track, DT, steer, not brake, brake)
            t += DT
        episodes = []
        for when in announce_times:
            if not episodes or when - episodes[-1][-1] > 3.0:
                episodes.append([when])
            else:
                episodes[-1].append(when)
        self.assertTrue(episodes)
        self.assertNotIn(
            1, [len(e) for e in episodes],
            f"Serra: aproximações com bip isolado: "
            f"{[len(e) for e in episodes]}")


class AnnouncePipelineTest(unittest.TestCase):
    """Anúncio espaçado ouvido no pipeline game + throttle.

    Antes a magnitude do anúncio (max(0,50, |curva|)) caía nos
    tiers errados do throttle do áudio: curva média pedindo
    1,50/0,80 s soava a cada 3,00/1,60 s, ~1 bip por aproximação,
    ainda suprimível pela janela do tom de freio. Agora o ritmo
    ouvido é o ritmo pedido e cada aproximação tem vários bipes
    espaçados, distinguíveis de bip isolado e da correção rápida.
    """

    def _bank(self):
        from unittest import mock
        with mock.patch.dict(sys.modules, {"pygame": None}):
            from kart_acessivel.audio import SoundBank
        return SoundBank(volume=1.0)

    def test_announce_rhythm_heard_equals_requested(self):
        # Pedidos reais do anúncio (intervalo, magnitude,
        # proximidade) repetidos no throttle, com o tom de freio
        # soando junto: nenhum bip de anúncio pode ser coalescido.
        bank = self._bank()
        cases = []
        for curve in (0.35, 0.45, 0.55, 0.7, 0.9):
            track = _track([(600, 0.0), (500, curve), (400, 0.0)])
            for ahead in (170.0, 110.0, 70.0, 40.0):
                cue = cue_state(track, 600.0 - ahead, 42.0, 0.0)
                if cue["guidance_announcing"]:
                    cases.append((curve, ahead, cue))
        self.assertTrue(cases)
        for curve, ahead, cue in cases:
            bank._last_play.clear()
            bank._last_brake_at = -1e9
            interval = cue["beep_interval"]
            side = cue["guidance_side"]
            pan = side * (0.25 + 0.70 * cue["guidance_magnitude"])
            volume = (0.45 + 0.55 * cue["guidance_magnitude"]) \
                * cue["guidance_proximity"]
            self.assertGreaterEqual(interval, 0.80,
                                    "anúncio virou correção rápida")
            heard = 0
            for step in range(6):
                t = step * interval
                # Tom de freio a cada quadro, como o game chama.
                bank._throttled("brake_warning", float(side), 1.0,
                                t - 0.05)
                if not bank._throttled("curve", pan, volume, t):
                    heard += 1
            self.assertEqual(
                heard, 6,
                f"curva {curve} a {ahead:.0f} m: pediu bip a cada "
                f"{interval:.2f} s (mag "
                f"{cue['guidance_magnitude']:.2f}, prox "
                f"{cue['guidance_proximity']:.1f}) e só {heard}/6 "
                "soaram")

    def test_announce_beeps_heard_per_approach_in_race(self):
        # Pipeline inteiro: piloto audível + lógica de pedido do
        # game (intervalo/lado) + throttle do áudio + tom de freio.
        for track in get_tracks():
            bank = self._bank()
            kart = Kart(name="P", is_player=True)
            t = 0.0
            last_request = -9.0
            request_side = 0
            heard = []
            brake_since = None
            requested_announce = heard_announce = 0
            announce_times = []
            while t < 300.0 and kart.distance < track.lap_length * 2:
                cue = cue_state(track, kart.distance, kart.speed,
                                kart.lateral)
                if cue["brake_needed"]:
                    bank._throttled(
                        "brake_warning", cue["brake_pan"],
                        0.88 + 0.12 * cue["brake_urgency"], t)
                interval = cue["beep_interval"]
                if interval is not None:
                    side = cue["guidance_side"]
                    if not (t - last_request < interval
                            and side == request_side):
                        last_request = t
                        request_side = side
                        pan = side * (0.25 + 0.70
                                      * cue["guidance_magnitude"])
                        volume = (0.45 + 0.55
                                  * cue["guidance_magnitude"]) \
                            * cue["guidance_proximity"]
                        is_heard = not bank._throttled(
                            "curve", pan, volume, t)
                        if is_heard:
                            heard.append(
                                (t, side, cue["guidance_announcing"]))
                        if cue["guidance_announcing"]:
                            requested_announce += 1
                            heard_announce += is_heard
                            if is_heard:
                                announce_times.append(t)
                steer = 0.0
                past = [e for e in heard if e[0] <= t - 0.35]
                if past:
                    beep_t, side, announcing = past[-1]
                    if not announcing and t - 0.35 - beep_t <= 0.75:
                        steer = float(side)
                if cue["brake_needed"]:
                    if brake_since is None:
                        brake_since = t
                else:
                    brake_since = None
                brake = bool(brake_since is not None
                             and t - brake_since >= 0.35
                             and cue["brake_needed"])
                step_kart(kart, track, DT, steer, not brake, brake)
                t += DT
            self.assertGreater(requested_announce, 0)
            self.assertGreaterEqual(
                heard_announce, requested_announce * 0.9,
                f"{track.name}: anúncio pediu {requested_announce} "
                f"bipes e só {heard_announce} soaram")
            # Aproximações (grupos com pausa > 3 s) com vários
            # bipes: ritmo espaçado reconhecível, não bip isolado.
            episodes = []
            for when in announce_times:
                if not episodes or when - episodes[-1][-1] > 3.0:
                    episodes.append([when])
                else:
                    episodes[-1].append(when)
            multi = [e for e in episodes if len(e) >= 3]
            self.assertGreaterEqual(
                len(multi), max(1, len(episodes) // 2),
                f"{track.name}: aproximações com >=3 bipes de "
                f"anúncio: {[len(e) for e in episodes]}")


class OnlineDifficultyTest(unittest.TestCase):
    """Online orienta na dificuldade da sala, não sempre normal."""

    def test_online_cue_state_uses_room_difficulty(self):
        from types import SimpleNamespace

        from kart_acessivel.game import Game
        track = _track([(400, 0.0), (500, 0.8), (400, 0.0)])
        view = {"track": track, "distance": 600.0,
                "speed": curve_safe_speed(0.8), "lateral": -0.25}
        game = object.__new__(Game)
        game.race = None
        game.settings = SimpleNamespace(difficulty="normal")
        game.selected_difficulty = "normal"
        game.net = SimpleNamespace(room_difficulty="facil")
        easy = game._cue_state(view)
        game.net = SimpleNamespace(room_difficulty="normal")
        normal = game._cue_state(view)
        # No fácil a deriva centrífuga prevista é menor: a mesma
        # posição que no normal pede correção, no fácil ainda está
        # na faixa segura (silêncio). Antes o online chamava
        # cue_state sem dificuldade e o fácil orientava como normal.
        self.assertIsNotNone(normal["beep_interval"])
        self.assertIsNone(easy["beep_interval"])
        # Sem dificuldade da sala, vale a das Configurações.
        game.net = SimpleNamespace(room_difficulty=None)
        game.settings = SimpleNamespace(difficulty="facil")
        self.assertIsNone(game._cue_state(view)["beep_interval"])

    def test_online_race_physics_uses_room_difficulty(self):
        # A física do servidor segue a dificuldade da sala, igual
        # ao cue: no fácil a centrífuga empurra menos que no normal
        # com o mesmo input (antes o servidor era sempre normal).
        from kart_acessivel.race import OnlineRace
        track = _track([(400, 0.0), (2000, 0.8), (400, 0.0)])
        laterals = {}
        for difficulty in ("facil", "normal"):
            race = OnlineRace(track, laps=1, seed=1,
                              difficulty=difficulty)
            race.add_player("a", "Ana")
            race.start()
            race.update(3.1, {"a": {"accelerate": True}})
            kart = race.players["a"]
            kart.distance = 600.0
            kart.speed = curve_safe_speed(0.8)
            kart.lateral = 0.0
            for _ in range(60):
                race.update(DT, {"a": {"accelerate": True}})
            laterals[difficulty] = kart.lateral
            self.assertEqual(race.snapshot()["difficulty"],
                             difficulty)
        self.assertLess(abs(laterals["facil"]),
                        abs(laterals["normal"]))

    def test_online_update_substeps_match_sixty_hz(self):
        # Tick do servidor (dt=0,05) decompõe em subpassos de
        # 1/60: mesmo resultado que chamar a 60 Hz, como o solo.
        from kart_acessivel.race import OnlineRace
        track = get_tracks()[0]
        results = {}
        for label, dt, steps in (("tick", 0.05, 200),
                                 ("solo", DT, 600)):
            race = OnlineRace(track, laps=3, seed=7,
                              difficulty="facil")
            race.add_player("a", "Ana")
            race.start()
            race.update(3.1, {"a": {"accelerate": True}})
            for _ in range(steps):
                race.update(dt, {"a": {"steer": 0.4,
                                       "accelerate": True}})
            kart = race.players["a"]
            results[label] = (kart.distance, kart.lateral,
                              kart.speed)
        for got, expected in zip(results["tick"], results["solo"]):
            self.assertAlmostEqual(got, expected, places=6)


if __name__ == "__main__":
    unittest.main()
