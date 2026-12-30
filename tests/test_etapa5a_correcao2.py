"""Correção 2 da subetapa 5A: teste comportamental por defeito.

Headless, sem pygame: render 3D de itens/casco no batch real,
HUD (barra, fonte real, cobertura, histerese), faces/LOD, vento
do vácuo no throttle do mixer, matriz de desvio do casco, uma
frase só no lançamento perto, fala urgente com relógio falso,
similaridade espectral (método dos juízes), identidade de
oponente, drift_fail (espectro + motivos), líder com casco,
recuperação saudável, tutorial essencial/detalhado e SHA-256
dos áudios contra CREDITOS_AUDIO.md.
"""
import hashlib
import math
import os
import shutil
import re
import subprocess
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = ("turbo", "escudo", "oleo", "casco", "recuperacao", "raio")


def _render_scene():
    from kart_acessivel import render3d
    from kart_acessivel.track import get_tracks
    renderer = render3d.Renderer3D()
    track = get_tracks()[0]
    centerline = render3d._Centerline(
        track, 1000.0, [float(x) for x in range(-20, 161, 10)])
    camera = render3d.Camera.look_at(
        (0.0, 3.0, -8.0), (0.0, 1.0, 30.0), (1024, 720))
    batch = render3d._FaceBatch(camera, (1024, 720), (20, 30, 60),
                                160.0)
    return renderer, centerline, batch


def _kart_dict(distance=1010.0, **extra):
    kart = {"distance": distance, "lateral": 0.0, "speed": 35.0,
            "is_player": False, "color_index": 1, "spin": 0.0,
            "boost": 0.0, "shield": 0.0}
    kart.update(extra)
    return kart


class RenderItensTest(unittest.TestCase):
    """A/C: casco em voo e item guardado desenham, com LOD."""

    def test_projeteis_5_20_60m_sem_excecao_e_lod(self):
        renderer, centerline, _batch = _render_scene()
        for rel, expected_lod in ((5.0, 0), (20.0, 1), (60.0, 2)):
            _r, _c, batch = _render_scene()
            drawn = renderer._add_projectiles(
                batch, centerline,
                [{"distance": 1000.0 + rel, "lateral": 0.0}],
                1000.0, now=1.0)
            self.assertEqual(drawn, [expected_lod], rel)
            self.assertGreater(batch.faces_processed, 0, rel)
            self.assertGreater(len(batch.faces), 0, rel)

    def test_seis_itens_guardados_em_states(self):
        renderer, centerline, _batch = _render_scene()
        quality = {"kart_detail": 60.0}
        for item in ITEMS:
            _r, _c, batch = _render_scene()
            placed = renderer._add_kart(
                batch, centerline, _kart_dict(item=item), 1000.0,
                now=1.0, quality=quality)
            self.assertIn(f"item:{item}", placed["states"], item)
            self.assertGreater(len(batch.faces), 0, item)

    def test_estados_contam_poligonos_e_anel_anular(self):
        renderer, centerline, _batch = _render_scene()
        quality = {"kart_detail": 60.0}
        counts = {}
        for label, extra in (
                ("base", {}), ("grip", {"grip": 1.0}),
                ("raio", {"slow": 1.0}),
                ("vacuo", {"slipstream": True}),
                ("drift", {"drifting": True})):
            _r, _c, batch = _render_scene()
            placed = renderer._add_kart(
                batch, centerline, _kart_dict(**extra), 1000.0,
                now=1.0, quality=quality)
            counts[label] = batch.faces_processed
            if label != "base":
                self.assertIn(
                    {"grip": "recuperacao", "raio": "raio",
                     "vacuo": "vacuo", "drift": "drift"}[label],
                    placed["states"])
        # Anel de verdade: 16 quads anulares (não um disco).
        self.assertGreaterEqual(counts["grip"] - counts["base"], 16)
        self.assertGreaterEqual(counts["vacuo"] - counts["base"], 16)
        self.assertGreater(counts["raio"], counts["base"])
        self.assertGreater(counts["drift"], counts["base"])

    def test_orcamento_faces_itens_e_cena(self):
        from kart_acessivel.models3d import build_item
        faces = {}
        for item in ITEMS:
            faces[item] = [
                len(build_item(item, lod=lod).parts["item"].faces)
                for lod in (0, 1, 2)]
            self.assertLessEqual(faces[item][2], 140, item)  # held
        self.assertLessEqual(faces["casco"][0], 600)
        self.assertLessEqual(faces["casco"][2], 200)
        self.assertLess(faces["raio"][2], faces["raio"][0])
        # Cena teto: 8 karts com raio guardado + 3 cascos em LODs
        # distintos; faces processadas sob teto declarado.
        renderer, centerline, batch = _render_scene()
        quality = {"kart_detail": 60.0}
        for i in range(8):
            renderer._add_kart(
                batch, centerline,
                _kart_dict(1006.0 + 9.0 * i, item="raio",
                           lateral=-0.7 + 0.2 * i),
                1000.0, now=1.0, quality=quality)
        drawn = renderer._add_projectiles(
            batch, centerline,
            [{"distance": 1005.0, "lateral": 0.0},
             {"distance": 1020.0, "lateral": 0.3},
             {"distance": 1060.0, "lateral": -0.3}],
            1000.0, now=1.0)
        self.assertEqual(drawn, [0, 1, 2])
        self.assertLess(batch.faces_processed, 6000,
                        batch.faces_processed)


class HudTest(unittest.TestCase):
    """B: barra em linha própria, fonte real, cobertura, histerese."""

    def _game(self, ui_scale=1.0, large=False):
        from kart_acessivel import game as gm
        game = gm.Game.__new__(gm.Game)
        game.ui_scale = ui_scale
        game.large_font = large
        game.screen = types.SimpleNamespace(
            get_size=lambda: (1024, 720))
        return game

    def test_barra_abaixo_da_ultima_linha(self):
        game = self._game()
        view = {"item": "turbo", "shield": 1, "boost": 1,
                "boost_source": "drift", "grip": 1, "slow": 1,
                "slipstream": True, "drifting": True,
                "drift_tier": 2}
        layout = game._hud_item_layout(view)
        status = layout["status"]
        self.assertTrue(status)
        last_bottom = max(y + h for _x, y, _w, h in status)
        bar = layout["drift_bar"]
        self.assertIsNotNone(bar)
        self.assertGreaterEqual(bar[1], last_bottom + 4)
        panel = layout["panel"]
        self.assertGreaterEqual(panel[1] + panel[3],
                                bar[1] + bar[3] + 4)
        # Painel cresce >= 18 px quando drifting (linha própria).
        plain = game._hud_panel_size(len(status), False, 1.0)
        drifting = game._hud_panel_size(len(status), True, 1.0)
        self.assertGreaterEqual(drifting[1] - plain[1], 18)

    def test_rotulos_cabem_na_fonte_real(self):
        # Correção 4 da 5A: mede com a fonte REAL do pygame
        # (art.get_font: pilha do sistema no tamanho 0,68x, ou o
        # fallback embutido no mesmo tamanho) -- é a fonte que o
        # HUD desenha, em Linux E Windows. Antes media com PIL +
        # caminhos DejaVu/Liberation só-Linux e fazia fail em CI
        # sem Pillow, mas a CI (ci.yml/release.yml) instala só
        # requirements.txt (pygame): CI vermelha garantida na
        # matriz Windows/Linux. Agora a medição é provisionada
        # onde o pygame está (toda a CI); fail em CI só se o
        # pygame sumir, skip declarado fora de CI sem pygame.
        # A asserção de largura é a mesma (não enfraquecida).
        try:
            import pygame
        except ImportError:
            if os.environ.get("CI"):
                self.fail("pygame ausente em CI: fonte não medida")
            self.skipTest("pygame ausente (limitação declarada)")
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        if not pygame.font.get_init():
            pygame.font.init()
        from kart_acessivel import art, game as gm
        view = {"item": "recuperacao", "shield": 1, "boost": 1,
                "boost_source": "drift", "grip": 1, "slow": 1,
                "slipstream": True, "drifting": True,
                "drift_tier": 2}
        labels = [t for t, _c in gm.Game._hud_status_lines(view)]
        labels += ["DRIFT: CARGA", "IMPULSO", "TURBO", "ADERÊNCIA"]
        for ui_scale in (1.0, 1.15, 1.3):
            for large in (False, True):
                game = self._game(ui_scale, large)
                layout = game._hud_item_layout(view)
                column = layout["status"][0][2]
                # _font(25) do HUD: nominal escalado com piso 25;
                # art.get_font aplica o 0,68x real da pilha.
                nominal = game._scaled_font_size(25)
                font = art.get_font(nominal, bold=True)
                for label in labels:
                    width = font.size(label)[0]
                    self.assertLessEqual(
                        width, column,
                        (label, ui_scale, large, width, column))

    def test_cobertura_hud(self):
        game = self._game()
        worst = {"item": "recuperacao", "shield": 1, "boost": 1,
                 "boost_source": "drift", "grip": 1, "slow": 1,
                 "slipstream": True, "drifting": True,
                 "drift_tier": 2}
        layout = game._hud_item_layout(worst)
        panel = layout["panel"]
        coverage = panel[2] * panel[3] / (1024 * 720)
        self.assertLess(coverage, 0.20, coverage)
        rects = game._hud_rects(True, status_count=6, drifting=True)
        self.assertEqual(rects["item"][2:], panel[2:])

    def test_histerese_nao_pisca(self):
        game = self._game()
        busy = {"item": "turbo", "shield": 1, "drifting": True}
        state = game._hud_panel_state(busy, now=100.0)
        self.assertTrue(state["visible"])
        rows = state["rows"]
        # Estado some por 1 s: painel continua, mesma altura.
        state = game._hud_panel_state({"item": None}, now=101.0)
        self.assertTrue(state["visible"])
        self.assertEqual(state["rows"], rows)
        self.assertTrue(state["bar"])
        # Depois da janela de 2,5 s, some de verdade.
        state = game._hud_panel_state({"item": None}, now=103.0)
        self.assertFalse(state["visible"])
        # Reaparece na hora com item novo.
        state = game._hud_panel_state({"item": "oleo"}, now=103.1)
        self.assertTrue(state["visible"])


class VentoVacuoTest(unittest.TestCase):
    """D1: vento baixo, espaçado e crescente passa no throttle."""

    def test_tres_ventos_antes_do_impulso(self):
        from kart_acessivel.audio import SoundBank
        bank = SoundBank.__new__(SoundBank)
        bank._last_play = {}
        bank._last_brake_at = -1e9
        volumes = [0.16, 0.268, 0.28]
        for now, volume in zip((0.0, 1.8, 3.6), volumes):
            self.assertFalse(
                bank._throttled("slipstream", 0.0, volume, now),
                now)
        self.assertEqual(volumes, sorted(volumes))


class CascoDesvioTest(unittest.TestCase):
    """D2/D3: matriz de desvio, time_to_hit, uma frase só."""

    def _sim(self, owner_speed, target_speed, gap, dodge=True,
             reaction=0.9):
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
        for i in range(60 * 10):
            t = i / 60
            owner.distance += owner_speed / 60
            target.distance += target_speed / 60
            if dodge and t >= reaction:
                target.lateral = min(0.95,
                                     target.lateral + rate / 60)
            for kart, code, data in _step_projectiles(
                    projs, [owner, target], {"D": owner}, 1 / 60):
                if code == "casco_incoming" and kart is target:
                    warnings.append((t, data))
                if code == "spin":
                    return "hit", t, warnings
                if code in ("casco_miss", "casco_blocked"):
                    return code, t, warnings
            if not projs:
                return "gone", t, warnings
        return "timeout", 10.0, warnings

    def test_matriz_desvio_30m(self):
        for target_speed in (25.0, 35.0, 44.0):
            for bonus in (0.0, 7.0, 14.0):
                result, _t, _w = self._sim(
                    target_speed + bonus, target_speed, 30.0)
                self.assertNotEqual(
                    result, "hit", (target_speed, bonus))
                result, _t, _w = self._sim(
                    target_speed + bonus, target_speed, 30.0,
                    dodge=False)
                self.assertEqual(
                    result, "hit", (target_speed, bonus))

    def test_casco_util_45m_mais(self):
        for target_speed in (25.0, 35.0, 44.0):
            for bonus in (0.0, 14.0):
                result, _t, _w = self._sim(
                    target_speed + bonus, target_speed, 45.0,
                    dodge=False)
                self.assertEqual(
                    result, "hit", (target_speed, bonus, result))

    def test_time_to_hit_integra_rampa(self):
        from kart_acessivel.race import _casco_time_to_hit
        # Fechamento instantâneo zero (lançamento = alvo) ainda
        # tem tempo finito e honesto pela aceleração.
        t = _casco_time_to_hit(30.0, 35.0, 52.0, 35.0)
        self.assertTrue(math.isfinite(t))
        self.assertGreater(t, 1.6)
        self.assertEqual(
            _casco_time_to_hit(30.0, 35.0, 35.0, 35.0), math.inf)

    def test_lancamento_dentro_55_uma_frase(self):
        # Correção 3 da 5A: UMA frase, mas o marco de 18 m repete
        # o SOM (sound_only) -- cue único sem proximidade era o
        # defeito. Frases continuam uma só.
        for args in ((44.0, 30.0, 30.0), (35.0, 35.0, 50.0)):
            _r, _t, warnings = self._sim(*args, dodge=False)
            phrases = [w for w in warnings
                       if not w[1].get("sound_only")]
            self.assertEqual(len(phrases), 1, warnings)
            sounds = [w for w in warnings if w[1].get("sound_only")]
            self.assertTrue(
                all(w[1]["mark"] == 18.0 for w in sounds), warnings)

    def test_escalada_vindo_de_fora(self):
        _r, _t, warnings = self._sim(35.0, 35.0, 90.0,
                                     dodge=False)
        marks = [data["mark"] for _t2, data in warnings]
        self.assertEqual(marks, [55.0, 35.0, 18.0])


class FalaUrgenteTest(unittest.TestCase):
    """D3: casco começa <= 0,6 s mesmo durante fala de curva."""

    def test_casco_interrompe_curva_apos_055(self):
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
        gm.time = types.SimpleNamespace(
            monotonic=lambda: clock[0])
        try:
            game.speak("Curva forte para a esquerda, freie.",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            arrival = clock[0]
            game.speak("Casco vindo pela esquerda, mude de lado!",
                       priority="urgent", key="casco_incoming")
            clock[0] += 0.4
            game._flush_pending_speech()
            self.assertEqual(len(spoken), 1)  # ainda no piso curto
            clock[0] = 1000.56
            game._flush_pending_speech()
        finally:
            gm.time = original_time
        self.assertEqual(len(spoken), 2)
        self.assertLessEqual(spoken[1][0] - arrival, 0.6)
        self.assertIn("Casco", spoken[1][1])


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


def _load_audio(name):
    import numpy as np
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i",
         os.path.join(ROOT, "assets", "audio", name + ".ogg"),
         "-f", "f32le", "-ac", "1", "-ar", "44100", "-"],
        capture_output=True, check=True)
    return np.frombuffer(proc.stdout, dtype=np.float32).astype(float)


def _cosine(a, b):
    import numpy as np
    return float(a @ b / np.linalg.norm(a) / np.linalg.norm(b))


@unittest.skipUnless(
    shutil.which("ffmpeg"),
    "ffmpeg ausente")
class SimilaridadeTest(unittest.TestCase):
    """D4/D5/D6: pares críticos, oponente, drift_fail."""

    @classmethod
    def setUpClass(cls):
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("numpy ausente")
        cls.vectors = {}
        for name in ("curve", "casco_incoming", "drift_boost",
                     "recuperacao", "drift_lost",
                     "slipstream_boost", "turbo", "drift_fail",
                     "drift_charge", "drift_charge2", "casco",
                     "shield", "oil", "raio"):
            cls.vectors[name] = _band_vector(_load_audio(name))

    def test_pares_criticos(self):
        v = self.vectors
        self.assertLessEqual(
            _cosine(v["casco_incoming"], v["curve"]), 0.75)
        self.assertLessEqual(
            _cosine(v["drift_boost"], v["recuperacao"]), 0.80)
        self.assertLessEqual(
            _cosine(v["drift_lost"], v["slipstream_boost"]), 0.80)
        self.assertLessEqual(
            _cosine(v["drift_charge"], v["drift_charge2"]), 0.75)

    def test_identidade_oponente(self):
        import numpy as np
        from kart_acessivel.audio import OPPONENT_PITCH
        for item in ("turbo", "shield", "oil", "casco",
                     "recuperacao", "raio"):
            own = _load_audio(item)
            n = int(len(own) / OPPONENT_PITCH)
            opponent = _band_vector(np.interp(
                np.arange(n) * OPPONENT_PITCH,
                np.arange(len(own)), own))
            # Categoria reconhecível, mas não idêntica; longe do
            # bip de curva.
            self.assertLess(
                _cosine(self.vectors[item], opponent), 0.97, item)
            self.assertLess(
                _cosine(opponent, self.vectors["curve"]), 0.75,
                item)

    def test_drift_fail_fora_da_banda_do_motor(self):
        import numpy as np
        x = _load_audio("drift_fail")
        spec = np.abs(np.fft.rfft(x)) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / 44100)
        above = spec[freqs > 400].sum() / spec.sum()
        self.assertGreater(above, 0.5, above)
        rms_fail = 20 * math.log10(
            float(np.sqrt(np.mean(x * x))) or 1e-9)
        lost = _load_audio("drift_lost")
        rms_lost = 20 * math.log10(
            float(np.sqrt(np.mean(lost * lost))) or 1e-9)
        self.assertGreaterEqual(rms_fail, rms_lost - 3.0)


class DriftFailMotivosTest(unittest.TestCase):
    """D6: motivo falado verdadeiro por causa."""

    def test_motivos(self):
        from kart_acessivel import game as gm
        reason = gm.Game._drift_fail_reason
        cue = {"in_curve": True, "current_curve": 0.7}
        base = {"speed": 30.0, "lateral": 0.0, "slide": 0.0,
                "spin": 0.0, "drift_cooldown": 0.0}
        cases = [
            (dict(base, drift_cooldown=2.0), {}, "recarregando"),
            (base, {"brake": True}, "freando"),
            (dict(base, lateral=1.4), {}, "fora da pista"),
            (dict(base, spin=1.0), {}, "rodando"),
            (base, {"steer": -1.0}, "contra a curva"),
            (dict(base, speed=10.0), {}, "devagar"),
            (base, {}, "rápido demais"),
        ]
        for view, kwargs, expected in cases:
            self.assertIn(expected, reason(view, cue, **kwargs))
        self.assertIn("reta", reason(
            base, {"in_curve": False, "current_curve": 0.0}))


class GameplayTest(unittest.TestCase):
    """E: líder com casco, recuperação saudável, tutorial."""

    def test_lider_casco_5_a_10_por_cento(self):
        from kart_acessivel.race import ITEMS, _item_weights
        weights = _item_weights(1, 8)
        share = weights[ITEMS.index("casco")] / sum(weights)
        self.assertGreaterEqual(share, 0.05)
        self.assertLessEqual(share, 0.10)
        self.assertEqual(weights[ITEMS.index("raio")], 0.0)

    def test_recuperacao_saudavel_mini_aderencia(self):
        from kart_acessivel.race import Kart, _use_item
        kart = Kart("P", speed=30.0, item="recuperacao")
        event = _use_item(kart, [], owner="P", karts=[kart],
                          projectiles=[])
        self.assertGreater(kart.grip_time, 0)
        self.assertGreater(kart.boost_time, 0)
        self.assertEqual(kart.boost_source, "recuperacao")
        self.assertEqual(event[0], "item_used")
        self.assertEqual(event[1].get("mode"), "aderencia")
        spinning = Kart("P", speed=10.0, item="recuperacao",
                        spin_time=1.0, slide=0.8)
        event = _use_item(spinning, [], owner="P",
                          karts=[spinning], projectiles=[])
        self.assertEqual(spinning.spin_time, 0.0)
        self.assertEqual(event[1].get("mode"), "recuperacao")

    def test_tutorial_essencial_curto_e_detalhe(self):
        from kart_acessivel.menus import (
            TUTORIAL_DETAIL_PAGES, TUTORIAL_PAGES, main_menu)
        self.assertLessEqual(len(TUTORIAL_PAGES), 6)
        self.assertLess(
            sum(len(p) for p in TUTORIAL_PAGES), 3500)
        self.assertGreaterEqual(len(TUTORIAL_DETAIL_PAGES), 13)
        actions = [item.action for item in main_menu().items]
        self.assertIn("tutorial_detalhado", actions)
        essential = " ".join(TUTORIAL_PAGES)
        for term in ("drift", "vácuo", "casco", "freio"):
            self.assertIn(term, essential)
        detail = " ".join(TUTORIAL_DETAIL_PAGES)
        self.assertIn("vidro", detail)  # tier 2 como realmente soa
        self.assertNotIn("de novo, mais alto", detail)
        self.assertIn("inseparável", detail)


class CreditosTest(unittest.TestCase):
    """D7: SHA-256 de todos os áudios confere com os créditos."""

    def test_sha256_todos(self):
        with open(os.path.join(ROOT, "CREDITOS_AUDIO.md"),
                  encoding="utf-8") as fh:
            text = fh.read()
        entries = [(name, sha) for sha, name in re.findall(
            r"^([0-9a-f]{64})\s+([A-Za-z0-9_]+\.ogg)$", text,
            re.MULTILINE)]
        self.assertGreaterEqual(len(entries), 60, len(entries))
        audio_dir = os.path.join(ROOT, "assets", "audio")
        on_disk = {name for name in os.listdir(audio_dir)
                   if name.endswith(".ogg")}
        listed = {name for name, _sha in entries}
        self.assertEqual(on_disk, listed,
                         (sorted(on_disk - listed),
                          sorted(listed - on_disk)))
        for name, sha in entries:
            with open(os.path.join(audio_dir, name), "rb") as fh:
                actual = hashlib.sha256(fh.read()).hexdigest()
            self.assertEqual(actual, sha, name)


if __name__ == "__main__":
    unittest.main()
