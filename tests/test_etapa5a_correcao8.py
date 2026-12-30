"""Correção 8 cirúrgica da subetapa 5A: teste por defeito.

1 BLOQUEANTE: fusão mantinha a fuga do PRIMEIRO casco, não do
mais próximo (speak só recebia casco_id). Agora handler passa
distância/time_to_hit/marco e a base fundida é a do casco mais
próximo/urgente -- falando e pendente, centro<->lateral nas duas
ordens, perto->longe sem flip, dois/três/vários, marco do mesmo
projétil não conta, sem id não inventa "dois", ids antigos
gigantes fundem. Contextos Tab/F3/countdown com fila <=0,6 s.
2 Fusão apagava pendente não-casco (raio/volta/fora da pista):
fila segura preserva sem atrasar o casco.
3 Reset de corrida não limpava o estado do casco falando:
primeiro casco da corrida nova fundia com o da anterior.
4 Menores: id string longo vira hash (prefixo igual não funde),
id float integral seguro aceito, grade de fuga em curva de
1344 casos reproduzível em tools/grade_fuga_curva.py, cama
8/60 s e drift sob a cama documentados sem asset novo.
Sem commit; escuta NVDA/Orca e penhasco seguem decisão de
Jonathan, drift payoff segue residual da 5B.
"""
import os
import sys
import types
import unittest
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _speech_game(clock, spoken):
    from kart_acessivel import game as gm

    class Speech:
        available = True

        def speak(self, text, interrupt=False, force=False,
                  priority=None, key=None, ttl=None):
            spoken.append((clock[0] - 1000.0, text))

    game = gm.Game.__new__(gm.Game)
    game.accessibility_enabled = True
    game.state = gm.ST_RACE
    game.speech = Speech()
    game._speech_pending = None
    game._speech_busy_until = 0.0
    game._speech_floor_until = 0.0
    game._speech_current_rank = 0
    game._speech_started_at = 0.0
    game._speech_current_key = None
    game._speech_last_by_key = {}
    game.settings = types.SimpleNamespace(speech_rate=180, laps=2)
    game.race = None
    game._online_snapshot = None
    game.net = None
    game.played = []
    game.play = lambda name, **kw: game.played.append(name)
    game.play_positional = (
        lambda name, *a, **kw: game.played.append(name))
    return game


def _run_speech(fn):
    from kart_acessivel import game as gm
    clock = [1000.0]
    spoken = []
    game = _speech_game(clock, spoken)
    original = gm.time
    gm.time = types.SimpleNamespace(monotonic=lambda: clock[0])
    try:
        fn(game, clock, spoken)
    finally:
        gm.time = original
    return spoken


def _casco(uid_marker, escape, mark=35.0, distance=None,
           time_to_hit=None):
    distance = mark if distance is None else distance
    data = {"distance": distance, "mark": mark, "lateral": 0.0,
            "escape_side": escape, "sound_only": False,
            "time_to_hit": (distance / 17.0
                            if time_to_hit is None
                            else time_to_hit)}
    if uid_marker is not ...:
        data["projectile_id"] = uid_marker
    return ("casco_incoming", data)


def _flush_until(game, clock, at):
    while clock[0] < 1000.0 + at:
        clock[0] = min(1000.0 + at, clock[0] + 0.05)
        game._flush_pending_speech()


class FusaoMaisProximoTest(unittest.TestCase):
    def test_longe_perto_falando_base_do_perto(self):
        # Probe do juiz: longe 55 m fuga esquerda falando +
        # colado 18 m fuga direita 0,2 s depois.
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 55.0))
            clock[0] += 0.2
            game._handle_race_event(_casco(2, "direita", 18.0))
            texts = [t for _a, t in spoken]
            self.assertEqual(
                texts[1],
                "Dois cascos atrás! Fuja para a direita agora! "
                "Casco colado!")
        _run_speech(scenario)

    def test_perto_longe_sem_flip(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "direita", 18.0))
            clock[0] += 0.2
            game._handle_race_event(_casco(2, "esquerda", 55.0))
            texts = [t for _a, t in spoken]
            self.assertIn("Dois cascos atrás! Fuja para a direita "
                          "agora! Casco colado!", texts[1])
            self.assertNotIn("esquerda", texts[1])
            self.assertNotIn("vindo", texts[1])
        _run_speech(scenario)

    def test_longe_perto_pendente_atras_curva(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            arrival = clock[0]
            game._handle_race_event(_casco(1, "esquerda", 55.0))
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            _flush_until(game, clock, 1.0)
            casco = [(at, t) for at, t in spoken if "cascos" in t]
            self.assertEqual(len(casco), 1, spoken)
            self.assertLessEqual(casco[0][0] - (arrival - 1000.0),
                                 0.6)
            self.assertIn("Fuja para a direita agora! Casco colado!",
                          casco[0][1])
            self.assertNotIn("esquerda", casco[0][1])
        _run_speech(scenario)

    def test_centro_lateral_ambas_ordens_falando(self):
        cases = [
            # longe centro "segure a linha" não silencia o perto
            # lateral; e vice-versa.
            (("centro", 55.0), ("direita", 18.0),
             "Dois cascos atrás! Fuja para a direita agora!"),
            (("esquerda", 55.0), ("centro", 18.0),
             "Dois cascos atrás! Segure a linha e acelere! "
             "Casco colado!"),
            # perto primeiro: sem flip para o longe.
            (("centro", 18.0), ("direita", 55.0),
             "Dois cascos atrás! Segure a linha e acelere! "
             "Casco colado!"),
            (("direita", 18.0), ("centro", 55.0),
             "Dois cascos atrás! Fuja para a direita agora!"),
        ]
        for first, second, expected in cases:
            def scenario(game, clock, spoken, first=first,
                         second=second, expected=expected):
                game._handle_race_event(_casco(1, *first))
                clock[0] += 0.2
                game._handle_race_event(_casco(2, *second))
                self.assertIn(expected, spoken[1][1],
                              (first, second, spoken))
            _run_speech(scenario)

    def test_centro_lateral_pendente(self):
        for first, second, expected in (
                (("centro", 55.0), ("esquerda", 18.0),
                 "Fuja para a esquerda agora! Casco colado!"),
                (("direita", 55.0), ("centro", 18.0),
                 "Segure a linha e acelere! Casco colado!")):
            def scenario(game, clock, spoken, first=first,
                         second=second, expected=expected):
                game.speak("Curva forte para a direita!",
                           priority="urgent", key="curve_speech")
                clock[0] += 0.1
                game._handle_race_event(_casco(1, *first))
                clock[0] += 0.1
                game._handle_race_event(_casco(2, *second))
                _flush_until(game, clock, 1.0)
                texts = " ".join(t for _a, t in spoken)
                self.assertIn("Dois cascos atrás! " + expected,
                              texts)
            _run_speech(scenario)

    def test_tres_varios_base_do_mais_proximo(self):
        def scenario(game, clock, spoken):
            # Cada novo é o mais próximo até o terceiro; o quarto
            # é mais longe e não inverte a base.
            for uid, escape, mark in (
                    (1, "esquerda", 55.0), (2, "direita", 35.0),
                    (3, "centro", 18.0), (4, "esquerda", 25.0)):
                game._handle_race_event(_casco(uid, escape, mark))
                clock[0] += 0.2
            texts = [t for _a, t in spoken]
            self.assertIn("Dois cascos atrás! Fuja para a direita!",
                          texts[1])
            self.assertIn("Três cascos atrás! Segure a linha",
                          texts[2])
            self.assertIn("Vários cascos atrás! Segure a linha",
                          texts[3])
            self.assertNotIn("esquerda", texts[3])
        _run_speech(scenario)

    def test_marco_mesmo_projetil_nao_conta(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(7, "direita", 18.0))
            clock[0] += 0.2
            # Mesmo marco do mesmo projétil: silêncio, sem "dois".
            game._handle_race_event(_casco(7, "esquerda", 18.0))
            self.assertEqual(len(spoken), 1, spoken)
            # Mesmo projétil estritamente mais perto: atualiza a
            # fuga sem inventar contagem.
            game._handle_race_event(_casco(7, "esquerda", 10.0))
            self.assertEqual(len(spoken), 2, spoken)
            self.assertIn("Fuja para a esquerda agora!",
                          spoken[1][1])
            self.assertNotIn("Dois", spoken[1][1])
        _run_speech(scenario)

    def test_sem_id_nao_inventa_dois_mas_atualiza_fuga(self):
        for first_uid, second_uid in ((..., ...), (1, ...),
                                      (..., 2)):
            def scenario(game, clock, spoken,
                         first_uid=first_uid,
                         second_uid=second_uid):
                game._handle_race_event(
                    _casco(first_uid, "esquerda", 55.0))
                clock[0] += 0.2
                game._handle_race_event(
                    _casco(second_uid, "direita", 18.0))
                texts = [t for _a, t in spoken]
                self.assertEqual(len(texts), 2, texts)
                self.assertIn("Fuja para a direita agora! "
                              "Casco colado!", texts[1])
                self.assertNotIn("Dois", texts[1])
            _run_speech(scenario)

    def test_sem_urgencia_comparavel_repete_sem_dois(self):
        # Chamada direta antiga (sem id/distância): segundo aviso
        # repete após 0,55 s sem inventar contagem (correção 3).
        def scenario(game, clock, spoken):
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming")
            clock[0] += 0.1
            arrival = clock[0]
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming")
            _flush_until(game, clock, 1.0)
            self.assertEqual(len(spoken), 2, spoken)
            self.assertLessEqual(spoken[1][0]
                                 - (arrival - 1000.0), 0.6)
            self.assertNotIn("Dois", spoken[1][1])
        _run_speech(scenario)

    def test_ids_antigos_gigantes_fundem_base_do_perto(self):
        def scenario(game, clock, spoken):
            base = 135000000000000
            game._handle_race_event(
                _casco(base + 1, "esquerda", 55.0))
            clock[0] += 0.2
            game._handle_race_event(
                _casco(base + 2, "direita", 18.0))
            self.assertIn("Dois cascos atrás! Fuja para a direita "
                          "agora!", spoken[1][1])
        _run_speech(scenario)

    def test_tempo_desempata_distancia_igual(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(
                1, "esquerda", 35.0, time_to_hit=3.0))
            clock[0] += 0.2
            game._handle_race_event(_casco(
                2, "direita", 35.0, time_to_hit=1.0))
            self.assertIn("Dois cascos atrás! Fuja para a direita!",
                          spoken[1][1])
        _run_speech(scenario)

    def test_urgencia_hostil_nao_quebra_nem_inverte(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.2
            data = {"distance": [18], "mark": "perto",
                    "lateral": 0.0, "escape_side": "direita",
                    "projectile_id": 2,
                    "time_to_hit": float("inf")}
            game._handle_race_event(("casco_incoming", data))
            self.assertIn("Dois cascos", spoken[1][1])
            self.assertIn("esquerda", spoken[1][1])
        _run_speech(scenario)


class ContextosFilaTest(unittest.TestCase):
    def test_casco_interrompe_tab_f3_countdown_em_06(self):
        for key, force, text in (
                ("status", False, "Posição três, volta dois."),
                ("repeat", True, "Última fala repetida aqui."),
                ("countdown", False, "2")):
            def scenario(game, clock, spoken, key=key,
                         force=force, text=text):
                game.speak(text, priority="urgent", key=key,
                           force=force)
                clock[0] += 0.1
                arrival = clock[0]
                game._handle_race_event(_casco(1, "esquerda", 55.0))
                _flush_until(game, clock, 1.0)
                casco = [at for at, t in spoken if "Fuja" in t]
                self.assertTrue(casco, (key, spoken))
                self.assertLessEqual(
                    casco[0] - (arrival - 1000.0), 0.6,
                    (key, spoken))
                # E o segundo, colado, funde com a base dele.
                game._handle_race_event(_casco(2, "direita", 18.0))
                self.assertIn("Dois cascos atrás! Fuja para a "
                              "direita agora!", spoken[-1][1])
            _run_speech(scenario)

    def test_tab_f3_countdown_nao_apagam_casco_pendente(self):
        for key, force, text in (
                ("status", False, "Posição três, volta dois."),
                ("repeat", True, "Última fala repetida aqui."),
                ("countdown", False, "2")):
            def scenario(game, clock, spoken, key=key,
                         force=force, text=text):
                game.speak("Curva forte para a direita!",
                           priority="urgent", key="curve_speech")
                clock[0] += 0.1
                game._handle_race_event(_casco(1, "esquerda", 55.0))
                clock[0] += 0.1
                game.speak(text, priority="urgent", key=key,
                           force=force)
                # Casco pendente fala já; o pedido espera na fila.
                self.assertIn("Fuja para a esquerda",
                              spoken[-1][1], (key, spoken))
                clock[0] += 0.1
                game._handle_race_event(_casco(2, "direita", 18.0))
                self.assertIn("Dois cascos atrás! Fuja para a "
                              "direita agora!", spoken[-1][1])
                _flush_until(game, clock, 5.0)
                if key == "countdown":
                    # Correção 9: o "2" atrás do casco fundido
                    # falaria ~2 s velho; countdown pendente
                    # expira em <=0,9 s em vez de falar número
                    # velho. Status/F3 seguem falando depois.
                    self.assertNotIn(text, [t for _a, t in spoken],
                                     (key, spoken))
                else:
                    self.assertIn(text, [t for _a, t in spoken],
                                  (key, spoken))
            _run_speech(scenario)


class PendentePreservadoTest(unittest.TestCase):
    def test_raio_pendente_sobrevive_fusao(self):
        # Probe do juiz: casco falando + raio pendente + segundo
        # casco apagava o raio (pendente None, nunca falado).
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            self.assertIsNotNone(game._speech_pending)
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            # Casco fundido sem atraso, base do colado.
            self.assertAlmostEqual(spoken[-1][0], 0.2, places=6)
            self.assertIn("Dois cascos atrás! Fuja para a direita "
                          "agora!", spoken[-1][1])
            self.assertIsNotNone(game._speech_pending)
            _flush_until(game, clock, 5.0)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Raio de Ana" in t for t in texts),
                            texts)
            self.assertLess(
                next(i for i, t in enumerate(texts)
                     if "Dois cascos" in t),
                next(i for i, t in enumerate(texts)
                     if "Raio de Ana" in t))
            self.assertIsNone(game._speech_pending)
        _run_speech(scenario)

    def test_volta_e_fora_da_pista_preservados(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("lap", {"lap": 2}))
            clock[0] += 0.1
            game.speak("Fora da pista! Vire para a direita!",
                       priority="urgent", key="offroad")
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            self.assertIn("Dois cascos", spoken[-1][1])
            _flush_until(game, clock, 8.0)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Última volta" in t
                                for t in texts), texts)
            self.assertTrue(any("Fora da pista" in t
                                for t in texts), texts)
        _run_speech(scenario)

    def test_pendente_normal_preservado_na_fusao(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game.speak("De volta à pista.", priority="normal",
                       key="back_on_track")
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            _flush_until(game, clock, 6.0)
            self.assertIn("De volta à pista.",
                          [t for _a, t in spoken])
        _run_speech(scenario)

    def test_primeiro_casco_preserva_raio_pendente(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            arrival = clock[0]
            game._handle_race_event(_casco(1, "direita", 18.0))
            _flush_until(game, clock, 6.0)
            casco = [at for at, t in spoken if "Fuja" in t]
            self.assertTrue(casco, spoken)
            self.assertLessEqual(casco[0] - (arrival - 1000.0),
                                 0.6, spoken)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Raio de Ana" in t for t in texts),
                            texts)
        _run_speech(scenario)

    def test_fila_ordem_e_dedupe(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game.speak("Posição três.", priority="urgent",
                       key="status")
            clock[0] += 0.1
            game.speak("Posição dois.", priority="urgent",
                       key="status")
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            _flush_until(game, clock, 6.0)
            texts = [t for _a, t in spoken]
            self.assertIn("Posição dois.", texts)
            self.assertNotIn("Posição três.", texts)
        _run_speech(scenario)


class ResetCorridaTest(unittest.TestCase):
    def test_reset_falando_sem_fusao_falsa(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game._reset_race_audio_state()
            self.assertIsNone(game._speech_pending)
            self.assertEqual(game._speech_pending_queue, [])
            self.assertIsNone(game._speech_current_key)
            self.assertEqual(game._speech_casco_count, 0)
            self.assertEqual(game._speech_casco_ids, ())
            self.assertIsNone(game._speech_casco_base)
            self.assertIsNone(game._speech_casco_urgency)
            self.assertEqual(game._speech_busy_until, 0.0)
            self.assertEqual(game._speech_floor_until, 0.0)
            game._handle_race_event(_casco(2, "direita", 35.0))
            self.assertEqual(spoken[-1][1],
                             "Fuja para a direita! Casco atrás!")
            _flush_until(game, clock, 5.0)
            self.assertFalse(any("Raio" in t
                                 for _a, t in spoken), spoken)
        _run_speech(scenario)

    def test_reset_pendente_e_contagem(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            game._reset_race_audio_state()
            # Countdown e menu da corrida nova falam do zero.
            game.speak("3", priority="urgent", key="countdown")
            self.assertEqual(spoken[-1][1], "3")
            clock[0] += 1.0
            game._handle_race_event(_casco(3, "direita", 35.0))
            self.assertEqual(spoken[-1][1],
                             "Fuja para a direita! Casco atrás!")
            self.assertFalse(any("Dois cascos" in t
                                 or "Três cascos" in t
                                 for _a, t in spoken), spoken)
        _run_speech(scenario)

    def test_reset_apos_dois_nao_vira_tres(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.2
            game._handle_race_event(_casco(2, "direita", 18.0))
            self.assertIn("Dois cascos", spoken[-1][1])
            game._reset_race_audio_state()
            game.speak("Menu principal.", priority="urgent",
                       key="menu")
            self.assertEqual(spoken[-1][1], "Menu principal.")
            clock[0] += 1.0
            game._handle_race_event(_casco(3, "esquerda", 35.0))
            self.assertEqual(spoken[-1][1],
                             "Fuja para a esquerda! Casco atrás!")
        _run_speech(scenario)


class MenoresTest(unittest.TestCase):
    def test_id_string_longo_hash_sem_fundir_prefixo(self):
        from kart_acessivel.game import _safe_projectile_id
        a = _safe_projectile_id("a" * 64 + "1")
        b = _safe_projectile_id("a" * 64 + "2")
        self.assertNotEqual(a, b)
        self.assertLessEqual(len(a), 64)
        self.assertEqual(a, _safe_projectile_id("a" * 64 + "1"))
        # Correção 9: namespace s: (anti-colisão com hash h:).
        self.assertEqual(_safe_projectile_id("abc"), "s:abc")
        self.assertIsNone(_safe_projectile_id("   "))

        def scenario(game, clock, spoken):
            game._handle_race_event(
                _casco("a" * 64 + "1", "esquerda", 55.0))
            clock[0] += 0.2
            game._handle_race_event(
                _casco("a" * 64 + "2", "direita", 18.0))
            self.assertIn("Dois cascos atrás! Fuja para a direita "
                          "agora!", spoken[1][1])
        _run_speech(scenario)

    def test_id_float_integral_seguro(self):
        from kart_acessivel.game import _safe_projectile_id
        a = _safe_projectile_id(135000000000001.0)
        b = _safe_projectile_id(135000000000002.0)
        self.assertNotEqual(a, b)
        self.assertEqual(_safe_projectile_id(7.0), 7)
        self.assertIsNone(_safe_projectile_id(7.5))
        self.assertIsNone(_safe_projectile_id(float("inf")))
        self.assertIsNone(_safe_projectile_id(float("nan")))
        self.assertIsNone(_safe_projectile_id(float(2 ** 54)))
        self.assertIsNone(_safe_projectile_id(True))

        def scenario(game, clock, spoken):
            game._handle_race_event(
                _casco(135000000000001.0, "esquerda", 55.0))
            clock[0] += 0.2
            game._handle_race_event(
                _casco(135000000000002.0, "direita", 18.0))
            self.assertIn("Dois cascos atrás! Fuja para a direita "
                          "agora!", spoken[1][1])
        _run_speech(scenario)

    def test_grade_fuga_curva_1344_reproduzivel(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import grade_fuga_curva as grade
        self.assertEqual(len(list(grade.grid_cases())), 1344)
        result = grade.run_grid()
        self.assertEqual(result["cases"], 1344)
        self.assertEqual(result["hits"], 0, result)
        # Correção Juan 1b: fechamento próximo mais gentil zera
        # também as saídas (antes 48 raspavam |lateral| 1,003).
        self.assertEqual(result["off_track"], 0, result)

    def test_cama_satura_documentado_sem_asset_novo(self):
        from kart_acessivel import game as gm
        self.assertEqual(gm._WHOOSH_WINDOW_CAP, 8)
        self.assertEqual(gm._WHOOSH_WINDOW_CAP_NEAR, 5)
        self.assertEqual(gm._WHOOSH_WINDOW_S, 60.0)
        with open(os.path.join(ROOT, "ETAPA5A_ITENS.md"),
                  encoding="utf-8") as fh:
            doc = fh.read()
        self.assertIn("Correção 8 cirúrgica", doc)
        self.assertIn("tools/grade_fuga_curva.py", doc)
        self.assertIn("satura", doc)
        self.assertIn("drift sob a cama", doc)


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        unittest.main()
