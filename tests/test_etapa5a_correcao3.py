"""Correção 3 da subetapa 5A: teste comportamental por defeito.

Headless, sem pygame: Farol (scrub residual do slide saturado,
comprimento), HUD (histerese por conteúdo em frames contínuos,
item desconhecido, zona de nomes, cobertura por configuração,
fallback de fonte), casco de perto (matriz 20/25/30/45 m com
reação de 1,2 s, som repetido no marco de 18 m, confirmação de
desvio), Tab/F3 x casco, nível de item de oponente, similaridade
residual, mapa semântico completo, tutorial essencial e motivos
do drift_fail.
"""
import math
import os
import shutil
import subprocess
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _game(ui_scale=1.0, large=False):
    from kart_acessivel import game as gm
    game = gm.Game.__new__(gm.Game)
    game.ui_scale = ui_scale
    game.large_font = large
    game.screen = types.SimpleNamespace(get_size=lambda: (1024, 720))
    return game


class FarolTest(unittest.TestCase):
    """A: scrub residual cobra de quem voa; Farol ~5% mais curto."""

    def test_farol_encurtado_cinco_por_cento(self):
        from kart_acessivel.track import get_tracks
        farol = get_tracks()[2]
        self.assertEqual(farol.lap_length, 2840.0)  # era 2990

    def test_slide_saturado_recupera_devagar_moderado_nao(self):
        from kart_acessivel.race import Kart, step_kart
        from kart_acessivel.track import Track, Segment
        track = Track("t", "", [Segment(500, 0.0)])
        # Saturado (assinatura de quem entrou voando): em 1 s de
        # reta o slide continua alto e o teto efetivo, baixo.
        kart = Kart("P", speed=20.0, slide=1.0)
        for _ in range(60):
            step_kart(kart, track, 1 / 60, 0.0, True, False)
        self.assertGreater(kart.slide, 0.65, kart.slide)
        # Moderado (erro pequeno de novato): recupera como sempre.
        kart = Kart("P", speed=20.0, slide=0.4)
        for _ in range(60):
            step_kart(kart, track, 1 / 60, 0.0, True, False)
        self.assertLess(kart.slide, 0.3, kart.slide)

    def test_solo_farol_frear_vence_nunca(self):
        # Piloto audível solo (sem itens/IA): frear+drift tem que
        # vencer nunca-frear no Farol por margem clara.
        from kart_acessivel.race import Kart, step_kart, cue_state
        from kart_acessivel.track import get_tracks
        track = get_tracks()[2]

        def run(brake_flag):
            kart = Kart("P")
            t = 0.0
            decision = (0.0, True, False, False)
            t_decide = 0.0
            while kart.distance < track.lap_length * 2 and t < 400:
                t_decide -= 1 / 60
                if t_decide <= 0:
                    t_decide = 0.22
                    state = cue_state(track, kart.distance, kart.speed,
                                      kart.lateral, "normal")
                    steer = (float(state["guidance_side"])
                             if state["beep_interval"] is not None
                             else 0.0)
                    brake = bool(brake_flag and state["brake_needed"])
                    drift = bool(state["in_curve"] and not brake
                                 and kart.speed >= 18.0)
                    decision = (steer, not brake, brake, drift)
                step_kart(kart, track, 1 / 60, decision[0],
                          decision[1], decision[2], drift=decision[3])
                t += 1 / 60
            return t

        self.assertGreater(run(False) - run(True), 2.0)


class HudTest(unittest.TestCase):
    """B: histerese por conteúdo, item inválido, zona, cobertura."""

    def test_histerese_frames_continuos_item_ativo(self):
        game = _game()
        # 1 s de drift+item a 60 fps, depois 10 s só com item:
        # linhas e barra expiram 2,5 s após o conteúdo sumir,
        # mesmo com o item ativo segurando o painel.
        state = None
        for i in range(60):
            state = game._hud_panel_state(
                {"item": "turbo", "drifting": True, "drift_tier": 1},
                now=i / 60)
        self.assertEqual(state["rows"], 1)
        self.assertTrue(state["bar"])
        for i in range(60, 60 + 60 * 10):
            state = game._hud_panel_state({"item": "turbo"},
                                          now=i / 60)
        self.assertTrue(state["visible"])  # painel pelo item
        self.assertEqual(state["rows"], 0)
        self.assertFalse(state["bar"])

    def test_histerese_anti_piscada_menor_que_25(self):
        game = _game()
        busy = {"item": "turbo", "shield": 1, "boost": 1,
                "boost_source": "drift", "drifting": True}
        state = game._hud_panel_state(busy, now=100.0)
        rows = state["rows"]
        # Conteúdo some por 1 s com item ativo: altura segura.
        state = game._hud_panel_state({"item": "turbo"}, now=101.0)
        self.assertEqual(state["rows"], rows)
        self.assertTrue(state["bar"])
        # E expira depois da janela, mesmo com item.
        state = game._hud_panel_state({"item": "turbo"}, now=103.0)
        self.assertEqual(state["rows"], 0)
        self.assertFalse(state["bar"])
        self.assertTrue(state["visible"])

    def test_item_desconhecido_normaliza_sem_excecao(self):
        from kart_acessivel.render3d import _kart_entry, _normalize_view
        self.assertIsNone(_kart_entry({"item": "banana"}, 0)["item"])
        self.assertIsNone(_kart_entry({"item": 42}, 0)["item"])
        self.assertEqual(_kart_entry({"item": "casco"}, 0)["item"],
                         "casco")
        view = {"players": [{"id": 1, "item": "banana"},
                            {"id": 2, "item": "raio"}],
                "track_index": 0}
        state = _normalize_view(view, None, None, 0, 1)
        self.assertIsNone(state["player"]["item"])
        self.assertEqual(state["opponents"][0]["item"], "raio")

    def test_zona_nomes_deriva_do_painel_real(self):
        from kart_acessivel import game as gm
        from kart_acessivel.render3d import (
            _hud_panel_zone, _HUD_PANEL_W, _HUD_HEADER_H,
            _HUD_STATUS_ROW_H, _HUD_DRIFT_BAR_H)
        # Espelho de medidas confere com o Game (não apodrece).
        self.assertEqual(_HUD_PANEL_W, gm.Game._HUD_PANEL_W)
        self.assertEqual(_HUD_HEADER_H, gm.Game._HUD_HEADER_H)
        self.assertEqual(_HUD_STATUS_ROW_H,
                         gm.Game._HUD_STATUS_ROW_H)
        self.assertEqual(_HUD_DRIFT_BAR_H, gm.Game._HUD_DRIFT_BAR_H)
        player = {"item": "turbo", "shield": 1, "boost": 1,
                  "grip": 1, "slow": 1, "slipstream": True,
                  "drifting": True}
        for scale in (1.0, 1.15, 1.3, 1.45):
            zone = _hud_panel_zone(1024, 720, player, None, scale)
            panel_w, panel_h = gm.Game._hud_panel_size(
                6, drifting=True, scale=scale)
            self.assertGreaterEqual(zone[2], panel_w, scale)
            self.assertGreaterEqual(zone[3], panel_h, scale)
            self.assertLessEqual(zone[0], 1024 - 16 - panel_w + 1)
        # Retângulo real vindo do game.py manda.
        zone = _hud_panel_zone(1024, 720, player,
                               (562, 20, 446, 287), 1.45)
        self.assertEqual(zone, (562.0, 20.0, 446.0, 287.0))

    def test_cobertura_por_configuracao(self):
        # Tetos declarados do pior caso (6 estados + barra).
        ceilings = {(1.0, False): 18.6, (1.0, True): 21.2,
                    (1.15, False): 23.4, (1.15, True): 26.9,
                    (1.3, False): 29.0, (1.3, True): 32.4}
        for (ui_scale, large), ceiling in ceilings.items():
            game = _game(ui_scale, large)
            rects = game._hud_rects(True, status_count=6,
                                    drifting=True)
            coverage = sum(w * h for _x, _y, w, h in rects.values()) \
                / (1024 * 720) * 100
            self.assertLessEqual(coverage, ceiling + 0.15,
                                 (ui_scale, large, coverage))
            self.assertGreaterEqual(coverage, ceiling - 0.15,
                                    (ui_scale, large, coverage))

    def test_fallback_fonte_mesmo_fator(self):
        # Sem fonte da pilha, o fallback usa o mesmo 0,68x: o
        # código não pode pedir o tamanho nominal cheio.
        import inspect
        from kart_acessivel import art
        source = inspect.getsource(art.get_font)
        self.assertNotIn("SysFont(\n                None, size", source)
        self.assertIn("None, real", source)


class CascoTest(unittest.TestCase):
    """C1/C5: desvio com reação de 1,2 s, som no 18 m, confirmação."""

    def _sim(self, owner_speed, target_speed, gap, dodge=True,
             reaction=1.2):
        from kart_acessivel.race import (
            Kart, _step_projectiles, _use_item)
        owner = Kart("D", distance=0.0, speed=owner_speed,
                     item="casco")
        target = Kart("A", distance=gap, speed=target_speed)
        projs = []
        _use_item(owner, [], owner="D", karts=[owner, target],
                  projectiles=projs)
        rate = 1.6 * min(1.3, target_speed / 44.0)
        warnings = []
        dodged_at = None
        miss_events = []
        for i in range(60 * 12):
            t = i / 60
            owner.distance += owner_speed / 60
            target.distance += target_speed / 60
            if dodge and t >= reaction:
                target.lateral = min(0.95, target.lateral + rate / 60)
            for kart, code, data in _step_projectiles(
                    projs, [owner, target], {"D": owner}, 1 / 60):
                if code == "casco_incoming" and kart is target:
                    warnings.append((t, data))
                elif code == "casco_dodged" and kart is target:
                    dodged_at = t
                elif code == "casco_miss" and kart is owner:
                    miss_events.append((t, data))
                elif code == "spin":
                    return ("hit", t, warnings, dodged_at,
                            miss_events)
            if not projs:
                return ("gone", t, warnings, dodged_at, miss_events)
        return ("timeout", 12.0, warnings, dodged_at, miss_events)

    def test_matriz_desvio_reacao_12(self):
        for gap in (20.0, 25.0, 30.0, 45.0):
            for target_speed in (25.0, 35.0, 44.0):
                for bonus in (0.0, 7.0, 14.0):
                    result, _t, _w, dodged, _m = self._sim(
                        target_speed + bonus, target_speed, gap)
                    self.assertNotEqual(
                        result, "hit",
                        (gap, target_speed, bonus))
                    self.assertIsNotNone(
                        dodged, (gap, target_speed, bonus))
                    result, hit_t, _w, _d, _m = self._sim(
                        target_speed + bonus, target_speed, gap,
                        dodge=False)
                    self.assertEqual(
                        result, "hit", (gap, target_speed, bonus))
                    if gap == 30.0:
                        # Sem desvio acerta, mas com janela humana.
                        self.assertGreaterEqual(hit_t, 1.8)

    def test_som_repete_no_marco_18_sem_frase(self):
        _r, _t, warnings, _d, _m = self._sim(49.0, 35.0, 30.0)
        phrases = [w for w in warnings if not w[1].get("sound_only")]
        sounds = [w for w in warnings if w[1].get("sound_only")]
        self.assertEqual(len(phrases), 1, warnings)
        self.assertTrue(sounds, warnings)
        self.assertEqual(sounds[0][1]["mark"], 18.0)

    def test_dono_sabe_do_desvio_sem_esperar_alcance(self):
        _r, _t, _w, dodged, misses = self._sim(49.0, 35.0, 30.0)
        self.assertIsNotNone(dodged)
        self.assertEqual(len(misses), 1, misses)
        self.assertEqual(misses[0][1].get("reason"), "desviou")
        # Miss avisado no cruzamento, não no fim dos 330 m.
        self.assertLessEqual(abs(misses[0][0] - dodged), 0.1)


class FalaCascoTest(unittest.TestCase):
    """C2: casco interrompe Tab/F3 (status/item_query) após 0,55 s."""

    def _run(self, first_key, second_key="casco_incoming"):
        from kart_acessivel import game as gm
        clock = [1000.0]
        spoken = []

        class Speech:
            available = True

            def speak(self, text, interrupt=False, force=False,
                      priority=None, key=None, ttl=None):
                spoken.append((clock[0], text))

        game = gm.Game.__new__(gm.Game)
        game.accessibility_enabled = True
        game.state = "race"
        game.speech = Speech()
        game._speech_pending = None
        game._speech_busy_until = 0.0
        game._speech_floor_until = 0.0
        game._speech_current_rank = 0
        game._speech_started_at = 0.0
        game._speech_last_by_key = {}
        game.settings = types.SimpleNamespace(speech_rate=180)
        original_time = gm.time
        gm.time = types.SimpleNamespace(monotonic=lambda: clock[0])
        try:
            game.speak("Posição três, volta dois, item turbo.",
                       priority="urgent", key=first_key)
            clock[0] += 0.1
            arrival = clock[0]
            game.speak("Mude de lado! Casco atrás!",
                       priority="urgent", key=second_key)
            clock[0] = 1000.56
            game._flush_pending_speech()
        finally:
            gm.time = original_time
        return spoken, arrival

    def test_casco_interrompe_status_e_item_query(self):
        for key in ("status", "item_query"):
            spoken, arrival = self._run(key)
            self.assertEqual(len(spoken), 2, key)
            self.assertLessEqual(spoken[1][0] - arrival, 0.6, key)

    def test_segundo_casco_simultaneo(self):
        spoken, arrival = self._run("casco_incoming")
        self.assertEqual(len(spoken), 2)
        self.assertLessEqual(spoken[1][0] - arrival, 0.6)


class OponenteAudioTest(unittest.TestCase):
    """C3: nível a 50 m, drift de oponente em tom grave."""

    def test_nivel_oponente_50m(self):
        from kart_acessivel.audio import positional_level
        for distance in (50.0, -50.0, 70.0):
            _pan, gain = positional_level(
                "opponent_turbo", distance, 0.0)
            level_db = 20 * math.log10(gain)
            self.assertGreaterEqual(level_db, -18.0,
                                    (distance, level_db))

    def test_mapa_semantico_completo(self):
        from kart_acessivel.audio import (
            SOUND_FILES, SOUND_SEMANTIC_MAP, SOUND_DESCRIPTIONS,
            SOUND_PRIORITY)
        self.assertEqual(set(SOUND_FILES), set(SOUND_SEMANTIC_MAP))
        self.assertEqual(set(SOUND_FILES), set(SOUND_DESCRIPTIONS))
        self.assertIn("opponent_drift_boost", SOUND_PRIORITY)
        self.assertIn("casco_pass", SOUND_PRIORITY)


def _load_audio(name):
    import numpy as np
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i",
         os.path.join(ROOT, "assets", "audio", name + ".ogg"),
         "-f", "f32le", "-ac", "1", "-ar", "44100", "-"],
        capture_output=True, check=True)
    return np.frombuffer(proc.stdout, dtype=np.float32).astype(float)


def _band_vector(x):
    import numpy as np
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / 44100)
    edges = np.geomspace(100, 12000, 25)
    bands = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (freqs >= lo) & (freqs < hi)
        bands.append(spec[mask].sum())
    vector = np.log10(np.array(bands) + 1e-12)
    return vector - vector.mean()


def _cosine(a, b):
    import numpy as np
    return float(a @ b / np.linalg.norm(a) / np.linalg.norm(b))


@unittest.skipUnless(
    shutil.which("ffmpeg"),
    "ffmpeg ausente")
class SimilaridadeResidualTest(unittest.TestCase):
    """C4/C6: pares da correção 3 abaixo de 0,80, sem colisão nova."""

    @classmethod
    def setUpClass(cls):
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("numpy ausente")
        cls.vectors = {}
        for name in ("curve", "curve_announce", "casco_incoming",
                     "casco", "casco_pass", "raio", "drift_charging",
                     "drift_fail", "recuperacao", "oil", "turbo"):
            cls.vectors[name] = _band_vector(_load_audio(name))

    def test_pares_corrigidos(self):
        v = self.vectors
        for a, b in (("curve_announce", "casco_incoming"),
                     ("raio", "drift_charging"),
                     ("drift_charging", "drift_fail"),
                     ("casco_pass", "casco_incoming"),
                     ("casco_pass", "curve"),
                     ("curve_announce", "recuperacao")):
            self.assertLessEqual(_cosine(v[a], v[b]), 0.80, (a, b))

    def test_oponente_tom_por_item(self):
        import numpy as np
        from kart_acessivel.audio import (
            OPPONENT_PITCH, OPPONENT_PITCHES)
        for item in ("turbo", "oil", "recuperacao"):
            own = _load_audio(item)
            pitch = OPPONENT_PITCHES.get("opponent_" + item,
                                         OPPONENT_PITCH)
            n = int(len(own) / pitch)
            opponent = _band_vector(np.interp(
                np.arange(n) * pitch, np.arange(len(own)), own))
            self.assertLessEqual(
                _cosine(self.vectors[item], opponent), 0.80, item)
            self.assertLessEqual(
                _cosine(opponent, self.vectors["casco_incoming"]),
                0.80, item)

    def test_casco_lancamento_menos_grave(self):
        import numpy as np
        x = _load_audio("casco")
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / 44100)
        centroid = float((freqs * spec).sum() / spec.sum())
        low = float(spec[freqs <= 400].sum() / spec.sum())
        self.assertGreater(centroid, 900.0, centroid)
        self.assertLess(low, 0.5, low)


class TutorialMotivosTest(unittest.TestCase):
    """A/C6: tutorial essencial e motivos verdadeiros do drift."""

    def test_tutorial_essencial_seis_paginas(self):
        from kart_acessivel.menus import TUTORIAL_PAGES
        self.assertEqual(len(TUTORIAL_PAGES), 6)
        text = " ".join(TUTORIAL_PAGES).lower()
        for term in ("tom de freio", "ping", "ronco",
                     "lado do ronco", "r reinicia"):
            self.assertIn(term, text)
        self.assertLess(sum(len(p) for p in TUTORIAL_PAGES), 3200)

    def test_motivo_curva_leve_e_trava(self):
        from kart_acessivel import game as gm
        view = {"speed": 30.0, "lateral": 0.0, "slide": 0.0}
        cue = {"in_curve": True, "current_curve": 0.32}
        reason = gm.Game._drift_fail_reason(view, cue)
        self.assertIn("leve demais", reason)
        view = {"speed": 30.0, "lateral": 0.0, "slide": 0.0,
                "drift_locked": True}
        cue = {"in_curve": True, "current_curve": 0.6}
        reason = gm.Game._drift_fail_reason(view, cue)
        self.assertIn("travado", reason)


if __name__ == "__main__":
    unittest.main()
