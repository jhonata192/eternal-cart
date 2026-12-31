"""Etapa 5C -- pista/espacamento/posicao dos oponentes (ponto 3 do Juan).

Ponto coberto (28/12/2026), sem cliente online e sem veiculos
(ponto 7 fica para depois):

3) pista pequena para acomodar os carros, carros muito perto e
   som que nao indica claramente onde os oponentes estao.

Diagnostico medido (ver ETAPA5C_PISTA.md): a pista ja tem 14 m de
largura (escala fisica unica em track.py, a mesma do render 3D);
o que parecia pequeno era o corredor util percebido -- banda de
orientacao estreita, faixas da IA comprimidas no centro, grid de
7 m, caixa de colisao de 5 m longitudinais -- e o pan posicional
que ignorava a distancia longitudinal (longe parecia lado, lado
parecia centro). Estes testes travam a correcao: escala unica,
grid/faixas/colisao espacados, pan por rumo fisico, frente/atras
mais discriminavel sem desfazer a hierarquia da 5B (oponente
colado abaixo do jogador), zebra de borda e pan do motor proprio
como referencia lateral.

Rodada dos juizes (codigo 93, acessibilidade 95 teto de escuta):
slots visuais da contagem = slots fisicos (render importando
race._grid_slot), comportamento da IA (linha ideal reta/curva,
caixa deslocada pela faixa, teto de desvio +-0,6 com 3 vizinhos,
gate lateral do desvio, emergencia 10 m/0,35, colisao pelo
Race.update), fator de pan do motor no jogo (lateral*0,75, banda
~0,21 efetivo), zebra no banco (throttle/categoria/sidechain/
prioridade de pool), largura total com rodas (2,12 m) e empurrao
de colisao com clamp de borda.
"""

import math
import os
import sys
import unittest
from unittest import mock

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from kart_acessivel import audio, race, render3d, track  # noqa: E402
from kart_acessivel.audio import (  # noqa: E402
    SOUND_DESCRIPTIONS, SOUND_FILES, SOUND_PRIORITY,
    SOUND_SEMANTIC_MAP, SOUND_TARGET_RMS_DB, SoundBank,
    positional_gain, positional_level)
from kart_acessivel.game import Game  # noqa: E402
from kart_acessivel.race import Kart, Race, _collide, _grid_slot  # noqa: E402
from kart_acessivel.track import get_tracks  # noqa: E402


def _headless_bank():
    with mock.patch.dict(sys.modules, {"pygame": None}):
        return SoundBank(volume=1.0)


class PhysicalScaleTest(unittest.TestCase):
    """Uma escala so: fisica, grafico e audio leem os mesmos metros."""

    def test_track_is_14m_wide_everywhere(self):
        self.assertEqual(track.TRACK_HALF_WIDTH_M, 7.0)
        self.assertEqual(track.TRACK_WIDTH_M, 14.0)
        self.assertEqual(render3d.ROAD_HALF_WIDTH,
                         track.TRACK_HALF_WIDTH_M)
        self.assertEqual(audio.TRACK_HALF_WIDTH_M,
                         track.TRACK_HALF_WIDTH_M)
        # ~6,6 larguras TOTAIS de kart (com rodas traseiras,
        # 2,12 m) de asfalto: nao e pista estreita. A primeira
        # versao dizia 8,5 usando so a carroceria (1,64 m) --
        # juiz de acessibilidade: ignorava as rodas e
        # superestimava a folga.
        self.assertAlmostEqual(track.KART_WIDTH_M, 2.12)
        self.assertAlmostEqual(track.KART_BODY_WIDTH_M, 1.64)
        self.assertGreater(
            track.TRACK_WIDTH_M / track.KART_WIDTH_M, 6.5)
        self.assertLess(
            track.TRACK_WIDTH_M / track.KART_WIDTH_M, 7.0)
        # Largura total confere com o layout de rodas do render:
        # traseira em +-0,86 com 0,40 de largura.
        rear = [w for w in render3d.WHEEL_LAYOUT if not w[5]]
        overall = 2.0 * max(abs(w[0]) + w[4] / 2.0 for w in rear)
        self.assertAlmostEqual(overall, track.KART_WIDTH_M)


class GridAndSpacingTest(unittest.TestCase):
    """Grid espacado e faixas da IA usando a largura da pista."""

    def test_grid_rows_10m_and_wide_laterals(self):
        slots = [_grid_slot(i) for i in range(8)]
        # Fileiras de 10 m (antes 7 m), escalonamento de 3,5 m.
        self.assertEqual(slots[0], (0.0, -0.58))
        self.assertEqual(slots[1], (-3.5, 0.58))
        self.assertEqual(slots[2][0], -10.0)
        self.assertEqual(slots[7][0], -33.5)
        # Separacao lateral da fileira: 1,16 de lateral = 8,1 m,
        # com a carroceria ainda longe da borda.
        separation_m = (slots[1][1] - slots[0][1]) \
            * track.TRACK_HALF_WIDTH_M
        self.assertGreater(separation_m, 8.0)
        # Folga da RODA traseira ate a borda: ~1,9 m (a primeira
        # versao dizia 2,1 m usando so a carroceria).
        edge_clearance = track.TRACK_HALF_WIDTH_M \
            - abs(slots[0][1]) * track.TRACK_HALF_WIDTH_M \
            - track.KART_WIDTH_M / 2.0
        self.assertAlmostEqual(edge_clearance, 1.88, delta=0.05)
        self.assertGreater(edge_clearance, 1.8)
        # Slots vizinhos nunca coincidem em distancia+lateral.
        self.assertEqual(len(set(slots)), 8)

    def test_ai_lanes_spread_over_usable_width(self):
        for seed in range(5):
            corrida = Race(get_tracks()[0], difficulty="normal",
                           laps=2, num_opponents=7, seed=seed)
            lanes = sorted(ai["lane"] for ai in corrida._ai)
            # 7 faixas distintas de -0,72 a +0,72 (antes 5 faixas
            # repetindo, comprimidas para +-0,27 na reta).
            self.assertEqual(len(set(lanes)), 7)
            self.assertAlmostEqual(lanes[0], -0.72)
            self.assertAlmostEqual(lanes[-1], 0.72)
            for a, b in zip(lanes, lanes[1:]):
                self.assertAlmostEqual(b - a, 0.24, places=6)

    def test_player_still_starts_center_midfield(self):
        corrida = Race(get_tracks()[0], difficulty="normal",
                       laps=2, num_opponents=7, seed=0)
        self.assertEqual(corrida.player.lateral, 0.0)
        self.assertEqual(corrida.position, 4)


class CollisionBoxTest(unittest.TestCase):
    """Colisao com dimensoes reais: contato e contato, sem fantasma."""

    def test_box_matches_kart_dimensions(self):
        # Longitudinal ~ comprimento do kart + margem (antes 5 m,
        # quase dois karts de folga = colisao fantasma).
        self.assertGreaterEqual(race._COLLISION_DISTANCE,
                                track.KART_LENGTH_M)
        self.assertLess(race._COLLISION_DISTANCE,
                        track.KART_LENGTH_M + 1.0)
        # Lateral ~ largura da CARROCERIA em unidades de lateral
        # (nao a total com rodas, 2,12 m: caixa nas rodas faria o
        # lado a lado limpo a 0,30 virar batida -- declarado).
        lateral_m = race._COLLISION_LATERAL \
            * track.TRACK_HALF_WIDTH_M
        self.assertAlmostEqual(lateral_m, track.KART_BODY_WIDTH_M,
                               delta=0.15)
        self.assertLess(lateral_m, track.KART_WIDTH_M)

    def test_side_by_side_at_030_is_clean_racing(self):
        # 0,30 de lateral = 2,1 m entre centros: lado a lado sem
        # batida (a caixa lateral e 0,24).
        self.assertGreater(0.30, race._COLLISION_LATERAL)
        # E 4 m atras alinhado nao bate mais (antes batia a 5 m).
        self.assertGreater(4.0, race._COLLISION_DISTANCE)

    def test_push_separates_without_teleport(self):
        a = Kart(name="a", lateral=0.0, speed=30.0)
        b = Kart(name="b", lateral=0.1, speed=30.0)
        _collide(a, b)
        # Separacao final fora da caixa, sem jogar ninguem longe.
        self.assertGreater(b.lateral - a.lateral,
                           race._COLLISION_LATERAL)
        self.assertLess(abs(a.lateral), 0.25)
        self.assertLess(abs(b.lateral - 0.1), 0.25)
        self.assertAlmostEqual(a.speed, 25.5)  # penalidade igual

    def test_push_at_edge_never_throws_anyone_off_track(self):
        # Ressalva do juiz de acessibilidade: batida encostada na
        # borda jogava quem estava dentro para fora (a=0,95 ->
        # 1,13). Agora para na borda e o outro compensa p/ dentro,
        # mantendo a separacao fora da caixa.
        for a_lat, b_lat in ((0.95, 0.85), (-0.95, -0.85),
                             (0.99, 0.90), (-0.99, -0.90)):
            a = Kart(name="a", lateral=a_lat, speed=30.0)
            b = Kart(name="b", lateral=b_lat, speed=30.0)
            _collide(a, b)
            self.assertLessEqual(abs(a.lateral), 1.0, (a_lat, b_lat))
            self.assertLessEqual(abs(b.lateral), 1.0, (a_lat, b_lat))
            self.assertGreater(abs(a.lateral - b.lateral),
                               race._COLLISION_LATERAL)

    def test_push_at_edge_swapped_and_equal_order_epsilon(self):
        # Correcao da 5C (juiz de codigo): o deslocamento cheio
        # pode computar 0,179999... < 0,18 (ex.: -1 + 0,18) e
        # disparava o ramo de compensacao errado, deixando a
        # separacao <= 0,24 (caixa de colisao) em pares de borda
        # com ordenacao trocada/igual. Com a tolerancia de 1e-9
        # todos separam para fora da caixa sem sair da pista.
        for a_lat, b_lat in ((0.85, 0.95), (-0.85, -0.95),
                             (1.0, 1.0), (-1.0, -1.0)):
            a = Kart(name="a", lateral=a_lat, speed=30.0)
            b = Kart(name="b", lateral=b_lat, speed=30.0)
            _collide(a, b)
            self.assertLessEqual(abs(a.lateral), 1.0, (a_lat, b_lat))
            self.assertLessEqual(abs(b.lateral), 1.0, (a_lat, b_lat))
            self.assertGreater(abs(a.lateral - b.lateral),
                               race._COLLISION_LATERAL,
                               (a_lat, b_lat, a.lateral, b.lateral))

    def test_push_already_off_track_never_worsens_outside(self):
        # Ja fora da pista: empurrao nao piora o fora de ninguem.
        a = Kart(name="a", lateral=1.30, speed=30.0)
        b = Kart(name="b", lateral=1.20, speed=30.0)
        _collide(a, b)
        self.assertLessEqual(a.lateral, 1.30)
        self.assertLess(b.lateral, 1.20)  # compensa p/ dentro
        self.assertGreater(a.lateral - b.lateral,
                           race._COLLISION_LATERAL)


class BearingPanTest(unittest.TestCase):
    """Pan por rumo: lado colado soa lado, frente longe soa frente."""

    def test_side_by_side_is_strongly_lateral(self):
        # Colado ao lado a 0,3 de lateral (2,1 m): antes pan 0,30
        # (quase centro); agora bem lateral.
        pan, _ = positional_gain(0.0, 0.3)
        self.assertGreater(pan, 0.85)
        pan_left, _ = positional_gain(0.0, -0.3)
        self.assertLess(pan_left, -0.85)

    def test_far_ahead_displaced_is_mostly_front(self):
        # 40 m a frente deslocado 0,5 (3,5 m): antes pan 0,50
        # (parecia ao lado); agora quase frente.
        pan, _ = positional_gain(40.0, 0.5)
        self.assertGreater(pan, 0.0)
        self.assertLess(pan, 0.20)
        # A mesma lateral perto soa muito mais lateral.
        pan_near, _ = positional_gain(5.0, 0.5)
        self.assertGreater(pan_near, 0.65)

    def test_pan_sweeps_continuously_through_overtake(self):
        # Ultrapassagem a 0,4 de lateral: o pan cresce de tras
        # para o lado e volta para a frente, sem degrau.
        pans = [positional_gain(d, 0.4)[0]
                for d in (-30, -15, -5, 0, 5, 15, 30)]
        self.assertEqual(pans[3], max(pans))  # ao lado = maximo
        self.assertLess(pans[0], pans[2])
        self.assertLess(pans[-1], pans[-3])
        for a, b in zip(pans, pans[1:]):
            self.assertLess(abs(b - a), 0.45)  # sem salto

    def test_volume_uses_euclidean_distance(self):
        # A 7 m de lado (lateral 1,0) nao soa como sobre o jogador.
        _, side = positional_gain(0.0, 1.0)
        _, on_top = positional_gain(0.0, 0.0)
        self.assertLess(side, on_top)
        # E a mesma distancia euclidiana a frente soa parecido
        # (frente um pouco acima: fator atras no cruzamento).
        _, front7 = positional_gain(7.0, 0.0)
        self.assertGreater(front7, side)

    def test_item_ping_keeps_guidance_pan(self):
        # Ping da caixa e ordem de direcao, nao fonte fisica: o
        # pan continua a lateral cheia mesmo a 80 m (senao o lado
        # para onde virar sumia no pan por rumo).
        pan, _ = positional_level("item_near", 80.0, 0.55)
        self.assertAlmostEqual(pan, 0.55)
        pan, _ = positional_level("item_near", 80.0, -0.55)
        self.assertAlmostEqual(pan, -0.55)
        # Objeto fisico na mesma posicao: pan por rumo, bem menor.
        pan_phys, _ = positional_level("opponent_pass", 80.0, 0.55)
        self.assertLess(abs(pan_phys), 0.15)


class FrontBackLevelTest(unittest.TestCase):
    """Frente/atras mais discriminavel, hierarquia da 5B intacta."""

    def _level(self, distance, lateral=0.0):
        _pan, gain = positional_gain(distance, lateral)
        return audio._positional_engine_level(
            gain, rel_distance=distance)

    def test_front_back_separation_above_5b_residual(self):
        # Residual da 5B: ~2,1 dB a +-15/25 m. Agora >= 2,5 dB.
        for distance in (15.0, 25.0):
            front = self._level(distance)
            behind = self._level(-distance)
            separation = 20.0 * math.log10(front / behind)
            self.assertGreaterEqual(separation, 2.5,
                                    f"{distance} m: {separation:.2f}")
            # Atras continua presente (nao foi enterrado).
            self.assertGreater(behind, 0.20)

    def test_far_behind_level_monotonic_and_present(self):
        # Regressao do CI da 5C (commit 3231301): com a rampa
        # do piso atras comecando aos 45 m, o atras a -45 m
        # (3o posto, corrida cheia) ficou 0,07 dB abaixo da
        # margem sobre a musica no studio
        # (test_behind_far_audible_full_race), com folga de so
        # +0,14 dB a -35 m e plato nao-monotonico entre 45 e
        # 60 m. A rampa antecipada (30->60 m) mantem o atras
        # distante presente e caindo com a distancia, sem
        # apagar a separacao frente/atras (o resto vai no
        # timbre escuro dos baldes -35/-65).
        levels = [self._level(-distance, lateral=0.4)
                  for distance in (30.0, 35.0, 40.0, 45.0,
                                   50.0, 55.0, 60.0)]
        for nearer, farther in zip(levels, levels[1:]):
            self.assertGreater(nearer, farther)
        # Nivel atras na zona do teste do studio: era
        # 0,226/0,196 a -35/-45 m; agora acima disso com
        # folga, ainda bem abaixo da frente na mesma
        # distancia e do canal do jogador (~0,50).
        self.assertGreater(self._level(-35.0, lateral=0.4), 0.23)
        self.assertGreater(self._level(-45.0, lateral=0.4), 0.21)
        for distance, minimum in ((35.0, 2.0), (45.0, 1.5)):
            front = self._level(distance, lateral=0.4)
            behind = self._level(-distance, lateral=0.4)
            separation = 20.0 * math.log10(front / behind)
            self.assertGreaterEqual(
                separation, minimum,
                f"{distance} m: {separation:.2f} dB")
            self.assertLess(behind, front)
            self.assertLess(behind, 0.25)

    def test_close_opponent_still_below_player(self):
        # Hierarquia da 5B: oponente colado ao lado abaixo do
        # canal do jogador em velocidade maxima (~0,50), teto do
        # canal forte 0,46 intacto.
        bank = _headless_bank()
        pan, gain = positional_gain(2.0, 0.9)
        entry = {"gain": gain, "pan": pan, "behind": False,
                 "rel_distance": 2.0, "ratio": 1.0}
        bank._positional_engines = {"opp": entry}
        opponent = max(bank._positional_levels_raw(entry))
        self.assertLessEqual(opponent, 0.46)
        bank._engine_running = True
        bank._engine_ratio = 1.0
        bank._engine_load = 0.0
        bank._engine_pan = 0.0
        player = max(bank._engine_levels_raw())
        self.assertLess(opponent, player)

    def test_no_step_crossing_sideways(self):
        # Cruzar ao lado nao tem degrau de nivel (transicao
        # continua frente/atras, como na 5B).
        previous = None
        for step in range(-40, 41):
            distance = step / 4.0
            level = self._level(distance, lateral=0.4)
            if previous is not None:
                step_db = abs(20.0 * math.log10(level / previous))
                self.assertLess(step_db, 0.35, f"{distance} m")
            previous = level


class EdgeRumbleTest(unittest.TestCase):
    """Zebra de borda: referencia antes de sair da pista."""

    def _game(self):
        game = object.__new__(Game)
        game.played = []
        game.play = lambda name, **kw: game.played.append((name, kw))
        game.speak = lambda text, **kw: None
        game.speak_throttled = lambda key, text, *a, **kw: None
        game._was_offroad = False
        game._offroad_beep_last = 0.0
        game._edge_rumble_last = 0.0
        game._last_offroad_speech = 0.0
        game._was_in_curve = False
        game._curve_beep_last = 0.0
        game._curve_beep_side = 0
        game._curve_hold_last = 0.0
        game._curve_hold_side = 0
        game._in_curve_since = None
        game._curve_end_last = 0.0
        game._cue_state = lambda view: {
            "beep_interval": None, "in_curve": False,
            "current_curve": 0.0, "curve": 0.0, "distance": 200.0,
            "guidance_announcing": False}
        return game

    def _view(self, lateral, speed=30.0):
        return {"race_state": "racing", "lateral": lateral,
                "speed": speed, "track": None, "distance": 0.0}

    def test_rumble_on_edge_side_inside_track(self):
        game = self._game()
        game._update_guidance_audio(self._view(0.90), 100.0)
        rumbles = [kw for name, kw in game.played
                   if name == "edge_rumble"]
        self.assertEqual(len(rumbles), 1)
        # Pan do lado da borda (direita), volume de fundo.
        self.assertGreater(rumbles[0]["pan"], 0.6)
        self.assertLess(rumbles[0]["volume"], 0.8)
        # Ritmo: nao repete antes de 0,55 s.
        game._update_guidance_audio(self._view(0.90), 100.30)
        self.assertEqual(
            len([n for n, _ in game.played if n == "edge_rumble"]), 1)
        game._update_guidance_audio(self._view(-0.95), 100.60)
        rumbles = [kw for name, kw in game.played
                   if name == "edge_rumble"]
        self.assertEqual(len(rumbles), 2)
        self.assertLess(rumbles[1]["pan"], -0.8)  # borda esquerda

    def test_no_rumble_center_stopped_or_offroad(self):
        game = self._game()
        game._update_guidance_audio(self._view(0.50), 100.0)
        game._update_guidance_audio(self._view(0.90, speed=0.0), 101.0)
        game._update_guidance_audio(self._view(1.20), 102.0)
        names = [name for name, _ in game.played]
        self.assertNotIn("edge_rumble", names)
        # Fora da pista quem soa e o offroad (lado de voltar).
        offroad = [kw for name, kw in game.played
                   if name == "offroad"]
        self.assertEqual(len(offroad), 1)
        self.assertLess(offroad[0]["pan"], 0.0)  # voltar p/ esquerda

    def test_edge_rumble_identity_registered(self):
        # Mesmo arquivo do offroad, identidade propria em todos
        # os mapas (sem asset novo, como curve_hold da 5B).
        self.assertEqual(SOUND_FILES["edge_rumble"],
                         SOUND_FILES["offroad"])
        self.assertIn("edge_rumble", SOUND_DESCRIPTIONS)
        self.assertIn("edge_rumble", SOUND_SEMANTIC_MAP)
        self.assertIn("edge_rumble", SOUND_TARGET_RMS_DB)
        # Abaixo do fora-da-pista na hierarquia e no alvo.
        self.assertLess(SOUND_PRIORITY["edge_rumble"],
                        SOUND_PRIORITY["offroad"])
        self.assertLess(SOUND_TARGET_RMS_DB["edge_rumble"],
                        SOUND_TARGET_RMS_DB["offroad"])
        self.assertEqual(audio._identity_pitch("edge_rumble"), 1.30)


class _StubTrack:
    """Pista reta/curva constante p/ isolar a linha ideal da IA."""

    def __init__(self, curve=0.0):
        self._curve = curve
        self.lap_length = 3000.0

    def curve_at(self, distance):
        return self._curve


def _ai_race(curve=0.0):
    """Corrida com um oponente isolado; vizinhos longe por padrao."""
    corrida = Race(get_tracks()[0], difficulty="normal", laps=2,
                   num_opponents=7, seed=0)
    corrida.track = _StubTrack(curve)
    corrida.time = 0.0
    corrida.player.distance = -5000.0
    corrida.player.lateral = 0.0
    corrida.player.speed = 30.0
    for index, kart in enumerate(corrida.opponents):
        kart.distance = 5000.0 + index * 500.0
        kart.lateral = 0.0
        kart.speed = 30.0
        kart.item = "escudo"
    for ai in corrida._ai:
        ai["offset"] = 0.0
        ai["phase"] = 0.0  # sin(0)=0: sem balanco no passo medido
        ai["item_delay"] = 999.0
    kart = corrida.opponents[0]
    kart.distance = 1000.0
    return corrida, kart, corrida._ai[0]


def _ai_steer(corrida, kart, ai):
    """Volante que a IA pede num passo (step_kart capturado)."""
    captured = {}

    def fake_step(k, track, dt, steer, **kwargs):
        captured["steer"] = steer
        return []

    with mock.patch.object(race, "step_kart", fake_step):
        corrida._step_opponent(kart, ai, 1.0 / 60.0, [])
    return captured["steer"]


def _ai_ideal(corrida, kart, ai, curve=0.0):
    """Linha ideal deduzida do volante: steer = comp. de curva
    + (ideal - lateral) * 2 (formula de _step_opponent)."""
    steer = _ai_steer(corrida, kart, ai)
    comp = 0.72 * curve * kart.speed / race.MAX_SPEED
    return kart.lateral + (steer - comp) / 2.0


class AiLineTest(unittest.TestCase):
    """Linha ideal: faixa inteira na reta, cede na curva (5C)."""

    def test_lane_rules_the_straight(self):
        # Na reta a faixa manda INTEIRA (antes 0,45*faixa
        # comprimia +-0,72 para +-0,32 e o pelotao andava no
        # corredor central).
        for lane in (-0.72, -0.24, 0.24, 0.72):
            corrida, kart, ai = _ai_race(curve=0.0)
            ai["lane"] = lane
            kart.lateral = lane - 0.22
            self.assertAlmostEqual(
                _ai_ideal(corrida, kart, ai), lane, places=6,
                msg=f"faixa {lane}")

    def test_lane_yields_to_curve_line(self):
        # Curva forte p/ direita (0,8): quem esta na faixa de
        # fora (-0,72) cede para a linha interna; ideal entre a
        # faixa e o lado interno, nunca alem dele.
        corrida, kart, ai = _ai_race(curve=0.8)
        ai["lane"] = -0.72
        kart.lateral = -0.14
        ideal = _ai_ideal(corrida, kart, ai, curve=0.8)
        self.assertAlmostEqual(ideal, -0.1392, places=4)
        self.assertGreater(ideal, -0.72)  # saiu da faixa externa
        self.assertLess(ideal, 0.48)  # sem passar da linha interna
        # Espelho: curva p/ esquerda, faixa de fora a direita.
        corrida, kart, ai = _ai_race(curve=-0.8)
        ai["lane"] = 0.72
        kart.lateral = 0.14
        ideal = _ai_ideal(corrida, kart, ai, curve=-0.8)
        self.assertAlmostEqual(ideal, 0.1392, places=4)

    def test_item_box_approach_offset_by_lane(self):
        # Caixa aos 400 m no lateral 0: cada um busca deslocado
        # pela propria faixa (0,35*faixa), sem funil num ponto
        # so -- e ainda dentro da tolerancia de coleta (0,65).
        ideals = {}
        for lane in (-0.72, 0.0, 0.72):
            corrida, kart, ai = _ai_race(curve=0.0)
            ai["lane"] = lane
            kart.distance = 350.0  # caixa a 50 m
            kart.lateral = 0.0
            kart.item = None
            ideals[lane] = _ai_ideal(corrida, kart, ai)
            self.assertAlmostEqual(ideals[lane], 0.35 * lane,
                                   places=6)
            self.assertLess(abs(ideals[lane] - 0.0), 0.65)
        # Faixas opostas miram pontos distintos da mesma caixa.
        self.assertGreater(ideals[0.72] - ideals[-0.72], 0.4)


class AiAvoidanceTest(unittest.TestCase):
    """Desvio com teto +-0,6 e gate lateral (correcao da 5C)."""

    def _crowded(self, sign):
        corrida, kart, ai = _ai_race(curve=0.0)
        ai["lane"] = 0.0
        kart.lateral = 0.30 * sign
        # Tres vizinhos do mesmo lado: jogador a 12 m (desvio
        # 0,55, sem emergencia) + dois oponentes (0,5 cada).
        # Soma crua 1,55; com teto o deslocamento e 0,6.
        corrida.player.distance = kart.distance + 12.0
        corrida.player.lateral = 0.0
        corrida.opponents[1].distance = kart.distance + 5.0
        corrida.opponents[1].lateral = 0.10 * sign
        corrida.opponents[2].distance = kart.distance - 5.0
        corrida.opponents[2].lateral = 0.20 * sign
        return corrida, kart, ai

    def test_avoidance_capped_at_060_with_three_neighbors(self):
        for sign in (1, -1):
            corrida, kart, ai = self._crowded(sign)
            ideal = _ai_ideal(corrida, kart, ai)
            self.assertAlmostEqual(ideal, 0.6 * sign, places=6,
                                   msg=f"sinal {sign}")
            # Sem teto o ideal saturava no clamp 0,85 (atravessar
            # a pista); com teto fica em 0,6.
            self.assertLess(abs(ideal), 0.85)

    def test_avoidance_lateral_gate(self):
        # Vizinhos perto no longitudinal mas na OUTRA borda nao
        # deslocam a linha (sem gate: -0,6 e deriva p/ a zebra
        # sem ninguem por perto).
        corrida, kart, ai = _ai_race(curve=0.0)
        ai["lane"] = -0.72
        kart.lateral = -0.72
        corrida.player.distance = kart.distance + 12.0
        corrida.player.lateral = 0.72
        corrida.opponents[1].distance = kart.distance + 5.0
        corrida.opponents[1].lateral = 0.60
        corrida.opponents[2].distance = kart.distance - 5.0
        corrida.opponents[2].lateral = 0.48
        self.assertAlmostEqual(_ai_ideal(corrida, kart, ai), -0.72,
                               places=6)
        # Dentro do gate (diferenca 0,89 < 0,90) o desvio volta:
        # vizinho a 6,2 m de lateral ainda e manobra de pelotao
        # e empurra a linha p/ fora da faixa.
        corrida.player.lateral = 0.17
        corrida.opponents[1].distance = 9000.0
        corrida.opponents[2].distance = 9500.0
        self.assertLess(_ai_ideal(corrida, kart, ai), -0.80)
        # Logo fora do gate (0,91) nao desloca mais.
        corrida.player.lateral = 0.19
        self.assertAlmostEqual(_ai_ideal(corrida, kart, ai), -0.72,
                               places=6)


class AiEmergencySteerTest(unittest.TestCase):
    """Volante cheio so no contato iminente: 10 m / 0,35."""

    def _setup(self, player_distance, player_lateral):
        corrida, kart, ai = _ai_race(curve=0.0)
        ai["lane"] = -0.55  # linha ideal neutra com o desvio
        kart.lateral = 0.0
        corrida.player.distance = kart.distance + player_distance
        corrida.player.lateral = player_lateral
        return corrida, kart, ai

    def test_full_lock_inside_10m_and_035(self):
        corrida, kart, ai = self._setup(9.0, -0.30)
        self.assertEqual(_ai_steer(corrida, kart, ai), 1.0)
        corrida, kart, ai = self._setup(-9.0, 0.30)
        ai["lane"] = 0.55
        self.assertEqual(_ai_steer(corrida, kart, ai), -1.0)

    def test_no_full_lock_outside_window(self):
        # 11 m: desvio normal, sem volante cheio (janela antiga
        # de 18 m fazia atravessar a frente do jogador longe).
        corrida, kart, ai = self._setup(11.0, -0.30)
        self.assertAlmostEqual(_ai_steer(corrida, kart, ai), 0.0,
                               places=6)
        # Lateral 0,40 (> 0,35) a 5 m: tambem nao.
        corrida, kart, ai = self._setup(5.0, -0.40)
        self.assertAlmostEqual(_ai_steer(corrida, kart, ai), 0.0,
                               places=6)
        # Nas bordas exatas (10 m / 0,35) a condicao e estrita.
        corrida, kart, ai = self._setup(10.0, -0.30)
        self.assertAlmostEqual(_ai_steer(corrida, kart, ai), 0.0,
                               places=6)
        corrida, kart, ai = self._setup(5.0, -0.35)
        self.assertAlmostEqual(_ai_steer(corrida, kart, ai), 0.0,
                               places=6)


class RaceUpdateCollisionTest(unittest.TestCase):
    """Colisao pelo Race.update inteiro, nao so constantes."""

    def _race_side_by_side(self, opponent_lateral):
        corrida = Race(get_tracks()[0], difficulty="normal",
                       laps=2, num_opponents=7, seed=0)
        corrida.state = "racing"
        corrida._grid_applied = True
        corrida._collision_cooldowns = {
            k.name: 0.0 for k in corrida.opponents}
        corrida.player.distance = 1000.0
        corrida.player.lateral = 0.0
        corrida.player.speed = 30.0
        corrida.player.item = "escudo"
        opponent = corrida.opponents[0]
        opponent.distance = 1000.0
        opponent.lateral = opponent_lateral
        opponent.speed = 30.0
        opponent.item = "escudo"
        for index, kart in enumerate(corrida.opponents[1:], 1):
            kart.distance = 3000.0 + index * 200.0
            kart.speed = 30.0
            kart.item = "escudo"
        for ai in corrida._ai:
            ai["item_delay"] = 999.0
        events = corrida.update(1.0 / 60.0, steer=0.0,
                                accelerate=True)
        return corrida, opponent, [code for code, _ in events]

    def test_side_by_side_030_no_collision_in_update(self):
        corrida, opponent, codes = self._race_side_by_side(0.30)
        self.assertNotIn("collision", codes)
        # Sem penalidade: os dois seguem acelerando de 30 m/s.
        self.assertGreater(corrida.player.speed, 29.0)
        self.assertGreater(opponent.speed, 29.0)

    def test_side_by_side_020_collides_in_update(self):
        corrida, opponent, codes = self._race_side_by_side(0.20)
        self.assertIn("collision", codes)
        self.assertLess(corrida.player.speed, 27.0)  # penalidade
        self.assertLess(opponent.speed, 27.0)
        # Empurrao separou para fora da caixa.
        self.assertGreater(
            opponent.lateral - corrida.player.lateral,
            race._COLLISION_LATERAL)


class CountdownGridVisualTest(unittest.TestCase):
    """Slots visuais da contagem = slots fisicos (bloqueante 1)."""

    def test_visual_slots_equal_physics_slots(self):
        corrida = Race(get_tracks()[0], difficulty="normal",
                       laps=2, num_opponents=7, seed=0)
        # View como o game monta na contagem: todos em distancia
        # 0, posicao = slot do grid, lateral ainda nao aplicada.
        opponents = []
        for index, kart in enumerate(corrida.opponents):
            slot = index + 1
            if slot >= corrida.position:
                slot += 1
            opponents.append({
                "name": kart.name, "distance": 0.0, "lateral": 0.0,
                "speed": 0.0, "position": slot})
        view = {"distance": 0.0, "lateral": 0.0, "speed": 0.0,
                "position": corrida.position,
                "race_state": "countdown", "opponents": opponents,
                "track": get_tracks()[0]}
        normalized = render3d._normalize_view(
            view, None, get_tracks()[0], 0, None)
        # Distancia visual = distancia que a fisica aplica no
        # "vai" (corrida._grid) e lateral visual = lateral do
        # slot fisico -- sem salto visual no vai.
        physics = {id(kart): dist for kart, dist in corrida._grid}
        for kart, visual in zip(corrida.opponents,
                                normalized["opponents"]):
            self.assertAlmostEqual(visual["distance"],
                                   physics[id(kart)], places=6,
                                   msg=kart.name)
            self.assertAlmostEqual(visual["lateral"], kart.lateral,
                                   places=6, msg=kart.name)
        # Jogador no centro lateral/distancia 0, como na fisica.
        self.assertEqual(normalized["player"]["distance"], 0.0)
        self.assertEqual(normalized["player"]["lateral"], 0.0)
        # E o espelho antigo (7 m/2,5 m) nao esta mais la: a
        # fileira da frente esta a 13,5 m, nao a 9,5 m.
        front = max(o["distance"]
                    for o in normalized["opponents"])
        self.assertAlmostEqual(front, 13.5, places=6)


class EdgeRumbleBankTest(unittest.TestCase):
    """Zebra no banco: throttle, categoria, sidechain, pool."""

    def test_throttle_lets_game_rhythm_pass(self):
        bank = _headless_bank()
        # Jogo pede a cada 0,55 s: ritmo ouvido = ritmo pedido.
        heard = [not bank._throttled("edge_rumble", 0.8, 0.6,
                                     100.0 + step * 0.55)
                 for step in range(6)]
        self.assertEqual(heard, [True] * 6)
        # Repeticao estavel antes de 0,50 s coalesce.
        self.assertTrue(bank._throttled("edge_rumble", 0.8, 0.6,
                                        102.75 + 0.30))
        # Troca de lado e informacao nova: passa a 0,40 s
        # (intervalo de novidade 0,35), sem esperar o estavel.
        self.assertFalse(bank._throttled("edge_rumble", -0.8, 0.6,
                                         102.75 + 0.40))

    def test_sidechain_light_reference_not_order(self):
        bank = _headless_bank()
        ducks = []
        bank._trigger_sidechain = lambda target, duration, source=None: \
            ducks.append((target, duration))
        bank._trigger_priority_duck("edge_rumble")
        bank._trigger_priority_duck("curve")
        # Zebra: 0,88/0,15 s -- bem mais leve que a orientacao
        # (referencia continua nao bombeia a cama).
        self.assertEqual(ducks[0], (0.88, 0.15))
        self.assertGreater(ducks[0][0], ducks[1][0] + 0.2)
        self.assertLess(ducks[0][1], ducks[1][1])

    def _pool_bank(self, busy):
        """Banco com pool falso: busy = {indice: (nome, prio)}."""
        bank = _headless_bank()
        first = bank.FIRST_EFFECT_CHANNEL
        total = first + len(busy)
        faded = []

        class FakeChannel:
            def __init__(self, index):
                self.index = index

            def get_busy(self):
                return self.index in busy

            def fadeout(self, ms):
                faded.append(self.index)

            def stop(self):
                faded.append(self.index)

        class FakeMixer:
            @staticmethod
            def get_num_channels():
                return total

            @staticmethod
            def Channel(index):
                return FakeChannel(index)

        bank._pygame = type("P", (), {"mixer": FakeMixer})()
        bank._effect_channels = {
            index: {"name": name, "priority": priority,
                    "started": 100.0 + index, "volume": 1.0}
            for index, (name, priority) in busy.items()}
        return bank, first, faded

    def test_category_cap_replaces_own_voice_not_stack(self):
        # Categoria propria com teto 1: re-disparo substitui a
        # voz da zebra em vez de empilhar segunda.
        self.assertEqual(audio._SOUND_CATEGORY["edge_rumble"],
                         "edge")
        self.assertEqual(audio._CATEGORY_CAPS["edge"], 1)
        self.assertEqual(audio._EVENT_CAPS["edge_rumble"], 1)
        first = SoundBank.FIRST_EFFECT_CHANNEL
        bank, first, faded = self._pool_bank(
            {first: ("edge_rumble", 57)})
        # Mesmo com canal livre ao lado (pool de 1 aqui e so o
        # ocupado), alocar de novo rouba a propria voz antiga.
        self.assertEqual(
            bank._allocate_effect_channel("edge_rumble", 200.0),
            first)
        self.assertEqual(faded, [first])
        # Categoria separada do offroad: zebra tocando nao
        # bloqueia o fora-da-pista (e vice-versa).
        bank, first, _faded = self._pool_bank(
            {first: ("edge_rumble", 57),
             first + 1: ("menu_move", 40)})
        # Pool cheio: offroad (60) rouba a menor prioridade
        # (menu_move 40), nao a zebra.
        self.assertEqual(
            bank._allocate_effect_channel("offroad", 200.0),
            first + 1)

    def test_pool_priority_below_offroad_and_guidance(self):
        # Hierarquia: zebra (57) abaixo de offroad (60), skid
        # (58) e orientacao (curve 72); acima de fundo.
        self.assertLess(SOUND_PRIORITY["edge_rumble"],
                        SOUND_PRIORITY["offroad"])
        self.assertLess(SOUND_PRIORITY["edge_rumble"],
                        SOUND_PRIORITY["skid"])
        self.assertLess(SOUND_PRIORITY["edge_rumble"],
                        SOUND_PRIORITY["curve"])
        self.assertGreater(SOUND_PRIORITY["edge_rumble"],
                           SOUND_PRIORITY["opponent_pass"])
        # Pool cheio so de vozes acima dela: zebra nao rouba.
        first = SoundBank.FIRST_EFFECT_CHANNEL
        bank, first, faded = self._pool_bank({
            first: ("offroad", 60), first + 1: ("curve", 72),
            first + 2: ("skid", 58)})
        self.assertIsNone(
            bank._allocate_effect_channel("edge_rumble", 200.0))
        self.assertEqual(faded, [])
        # Pool cheio com fundo abaixo: rouba o fundo.
        bank, first, faded = self._pool_bank({
            first: ("offroad", 60), first + 1: ("menu_move", 40)})
        self.assertEqual(
            bank._allocate_effect_channel("edge_rumble", 200.0),
            first + 1)
        # E quem manda rouba a zebra: curve entra sobre ela.
        bank, first, faded = self._pool_bank({
            first: ("edge_rumble", 57),
            first + 1: ("offroad", 60)})
        self.assertEqual(
            bank._allocate_effect_channel("curve", 200.0),
            SoundBank.GUIDANCE_CHANNEL)


class OwnEnginePanTest(unittest.TestCase):
    """Motor proprio como referencia lateral continua legivel."""

    def test_engine_pan_reaches_edge_without_vanishing(self):
        bank = _headless_bank()
        bank._engine_running = True
        bank._engine_ratio = 1.0
        bank._engine_load = 0.0
        # Jogo manda lateral*0,75; audio aplica 0,55: borda da
        # pista (lateral 1,0) = pan efetivo ~0,41.
        bank._engine_pan = 0.75
        left, right = bank._engine_levels_raw()
        self.assertGreater(right, left * 1.5)  # deslocado de verdade
        self.assertGreater(left, 0.0)  # sem sumir num ouvido so
        bank._engine_pan = 0.0
        left, right = bank._engine_levels_raw()
        self.assertAlmostEqual(left, right, places=6)  # centro

    def test_game_sends_lateral_times_075(self):
        # Fator do JOGO (bloqueante 2): _engine_update manda
        # lateral*0,75 (clamp +-0,85), nao o 0,6 antigo; sem
        # acessibilidade o pan some (motor e som basico).
        game = object.__new__(Game)
        game.state = "racing"
        game.accessibility_enabled = True
        sent = []
        game.sounds = type("S", (), {
            "update_engine": lambda self, ratio, pan=0.0:
                sent.append((ratio, pan))})()
        for lateral in (0.0, 0.5, 1.0, -1.0, 1.4, -1.4):
            game._engine_update(30.0, lateral)
        pans = [pan for _ratio, pan in sent]
        self.assertEqual(pans, [0.0, 0.375, 0.75, -0.75,
                                0.85, -0.85])
        # Pan EFETIVO com o 0,55 do audio: borda da banda de
        # orientacao (lateral 0,50) ~0,21 -- nao 0,26, como a
        # primeira versao da doc dizia (seria banda em 0,62) --,
        # borda da pista ~0,41.
        self.assertAlmostEqual(0.375 * 0.55, 0.21, delta=0.01)
        self.assertAlmostEqual(0.75 * 0.55, 0.41, delta=0.01)
        game.accessibility_enabled = False
        game._engine_update(30.0, 1.0)
        self.assertEqual(sent[-1][1], 0.0)


if __name__ == "__main__":
    unittest.main()
