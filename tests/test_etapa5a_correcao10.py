"""Correção 10 cirúrgica da subetapa 5A: teste por defeito.

Bloqueantes do código (re-julgamento da correção 9):
(1) anti-starvation derrotado pelo overflow da fila (teto 6):
item pendente pulado 2x por raio/volta era evictado pela
colisão que enchia a fila e o countdown evictava a posição --
normal envelhecido/pulado>=2 agora é protegido como
raio/óleo/menu, urgente genérico novo não evicta normal nem
urgente anterior (FIFO entre urgentes; quem não cabe é o
novo) e posto alto (countdown) evicta só o menor posto
não-protegido. Sequência exata com chaves reais do handler,
casco falando, + spam de chaves distintas.
(2) spam de casco silenciava a fala pelo SOM: cada
casco_incoming tocava play_positional antes da fusão (500
eventos = 4 falas e 500 reinícios do alarme de 1 voz
mascarando a frase). Som coalescido com a fala fundida
(evento fundido em silêncio não toca) + cooldown de 0,55 s
amarrado a marco/distância (só marco estritamente mais perto
redispara dentro do alarme); legítimo novo/colado/marco
audível sem atrasar. Contagem de disparos em spam 500/50k
e casos reais dois/três/marco.
(3) assert do fácil: comentário dizia "sem ser último" mas
4-6 aceitava 6º -- piloto determinístico termina em 5º,
assert apertado para 4-5 em test_track_race, medição
970000 reproduzível (tools/medicao_5a_correcao10.py +
artefato JSON) conferida aqui. Sem maquiar balanceamento.
(4) id numérico com padding longo (>64) hasheava sem
normalizar e inventava um segundo projétil -- normalização
antes do hash, qualquer padding; id hostil gigante seguro.

Menores: toggle longo expira raio velho (pausa por tipo,
menu defensável), distância negativa é desconhecida (não
colado), spam de status/menu/repeat não faz o normal
expirar (anti-starvation forte), fora da pista tem teto de
atualidade por tipo sem perder o triple, escalada de cascos
em rajada coalesce na frase final, snapshot com asserts
incondicionais/revanche real (correção 9 fortalecida).
Sem commit; escuta NVDA/Orca e penhasco seguem decisão de
Jonathan, sem cliente online novo nem assets Top Speed.
"""
import json
import os
import sys
import time
import types
import unittest
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from tests.test_etapa5a_correcao9 import (  # noqa: E402
    _casco, _flush_until, _run_speech, _speech_game)


def _handler_game(clock, spoken):
    """Game mínimo com os atributos que o handler real usa."""
    game = _speech_game(clock, spoken)
    game._items_announced = {"casco"}
    game._last_position = 3
    game._track_announced_at = 0.0
    game._countdown_value = None
    game._last_speech_text = ""
    game._race_total_laps = lambda: 2
    game._total_karts = lambda: 6
    game._race_view = lambda: {}
    game._opponent_relative = lambda name=None: None
    return game


def _run_handler(fn):
    from kart_acessivel import game as gm
    clock = [1000.0]
    spoken = []
    game = _handler_game(clock, spoken)
    original = gm.time
    gm.time = types.SimpleNamespace(monotonic=lambda: clock[0])
    try:
        fn(game, clock, spoken)
    finally:
        gm.time = original
    return spoken


def _keys(game):
    return [item.get("key") for item in game._speech_queue_items()]


class OverflowAntiStarvationTest(unittest.TestCase):
    def test_sequencia_exata_handler_casco_falando(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            sequence = [
                ("item_box", {"item": "casco"}),
                ("raio_hit", {"name": "Ana"}),
                ("lap", {"lap": 2}),
                ("position", {"position": 3}),
                ("spin", {}),
                ("curve_warning",
                 {"direction": "direita", "distance": 55}),
            ]
            for event in sequence:
                clock[0] += 0.1
                game._handle_race_event(event)
            self.assertEqual(
                _keys(game),
                ["raio_hit", "lap", "item", "position", "spin",
                 "curve_speech"])
            item = next(i for i in game._speech_queue_items()
                        if i.get("key") == "item")
            self.assertEqual(item.get("_bypassed"), 2)
            # Colisão (urgente genérico) enche além do teto:
            # NÃO evicta o item pulado 2x nem urgente anterior
            # (FIFO) -- quem não entra é a colisão.
            clock[0] += 0.1
            game._handle_race_event(
                ("collision", {"name": "Beto"}))
            self.assertEqual(
                _keys(game),
                ["raio_hit", "lap", "item", "position", "spin",
                 "curve_speech"])
            # Countdown (posto alto, tempo real) entra evictando
            # só o menor posto não-protegido (posição, 40) --
            # nunca o item envelhecido nem raio/volta.
            clock[0] += 0.1
            game._handle_race_event(
                ("countdown", {"value": 2}))
            self.assertEqual(
                _keys(game),
                ["raio_hit", "lap", "item", "spin",
                 "curve_speech", "countdown"])
            _flush_until(game, clock, 20.0)
            texts = [t for _at, t in spoken]
            for needle in ("Raio de Ana", "Última volta",
                           "Casco!", "rodou", "Curva forte"):
                self.assertTrue(
                    any(needle in t for t in texts), texts)
            self.assertFalse(
                any("Posição 3" in t for t in texts), texts)
            self.assertFalse(
                any("Colisão" in t for t in texts), texts)
            order = [next(i for i, t in enumerate(texts)
                          if needle in t)
                     for needle in ("Raio de Ana", "Última volta",
                                    "Casco!", "rodou",
                                    "Curva forte")]
            self.assertEqual(order, sorted(order), texts)
        _run_handler(scenario)

    def test_spam_chaves_distintas_preserva_item_e_fifo(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(
                ("item_box", {"item": "casco"}))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game._handle_race_event(("lap", {"lap": 2}))
            for i in range(100):
                clock[0] += 0.001
                game.speak(f"Aviso genérico {i}.",
                           priority="urgent", key=f"spam-{i}")
            # Teto 6, item pulado 2x preservado, primeiros
            # genéricos em FIFO e o resto descartado.
            self.assertEqual(
                _keys(game),
                ["raio_hit", "lap", "item", "spam-0", "spam-1",
                 "spam-2"])
            _flush_until(game, clock, 20.0)
            texts = [t for _at, t in spoken]
            self.assertTrue(any("Casco!" in t for t in texts),
                            texts)
            self.assertTrue(
                any("Aviso genérico 0" in t for t in texts), texts)
            self.assertFalse(
                any("Aviso genérico 50" in t for t in texts), texts)
        _run_handler(scenario)

    def test_item_fresco_nao_evictado_por_spam_generico(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(
                ("item_box", {"item": "casco"}))
            for i in range(30):
                clock[0] += 0.01
                game.speak(f"Genérico {i}.", priority="urgent",
                           key=f"gen-{i}")
            self.assertIn("item", _keys(game))
            self.assertLessEqual(len(_keys(game)), 6)
            _flush_until(game, clock, 20.0)
            self.assertTrue(
                any("Casco!" in t for _at, t in spoken), spoken)
        _run_handler(scenario)


class SomCascoCoalescidoTest(unittest.TestCase):
    def _sounds(self, game):
        return game.played.count("casco_incoming")

    def test_spam_500_quatro_falas_orcamento_som(self):
        def scenario(game, clock, spoken):
            for uid in range(1, 501):
                game._handle_race_event(
                    _casco(uid, "esquerda", 55.0))
                clock[0] += 0.001
            # 1/Dois/Três/Vários e silêncio -- e o som segue a
            # fala: no máximo 4 alarmes, nunca 500 reinícios.
            self.assertLessEqual(len(spoken), 4, spoken)
            self.assertLessEqual(self._sounds(game), 4,
                                 game.played)
            self.assertGreaterEqual(self._sounds(game), 1)
        _run_handler(scenario)

    def test_spam_50k_orcamento_e_tempo(self):
        def scenario(game, clock, spoken):
            started = time.monotonic()
            for uid in range(1, 50001):
                game._handle_race_event(
                    _casco(uid, "esquerda", 55.0))
                clock[0] += 0.00001
            elapsed = time.monotonic() - started
            self.assertLess(elapsed, 10.0)
            self.assertLessEqual(len(spoken), 4, spoken)
            self.assertLessEqual(self._sounds(game), 4,
                                 game.played)
            self.assertLessEqual(len(game._speech_casco_ids), 8)
        _run_handler(scenario)

    def test_spam_sound_only_lados_e_marcos_em_ciclo(self):
        def scenario(game, clock, spoken):
            for i in range(200):
                escape = "esquerda" if i % 2 else "direita"
                mark = (55.0, 35.0, 18.0)[i % 3]
                event = _casco(i + 1, escape, mark)
                event[1]["sound_only"] = True
                game._handle_race_event(event)
                clock[0] += 0.001
            # Lado alternado/marco em ciclo não derrota o
            # cooldown: só a progressão 55->35->18 soa.
            self.assertLessEqual(self._sounds(game), 3,
                                 game.played)
            self.assertEqual(spoken, [])
        _run_handler(scenario)

    def test_dois_tres_legitimos_fala_e_som(self):
        def scenario(game, clock, spoken):
            for uid in (1, 2, 3):
                game._handle_race_event(
                    _casco(uid, "esquerda", 35.0))
                clock[0] += 0.2
            texts = [t for _at, t in spoken]
            self.assertEqual(len(texts), 3, texts)
            self.assertIn("Dois cascos", texts[1])
            self.assertIn("Três cascos", texts[2])
            # Alarme ainda tocando não reinicia por cima da
            # frase; pelo menos o primeiro soa.
            self.assertGreaterEqual(self._sounds(game), 1)
            self.assertLessEqual(self._sounds(game), 3)
        _run_handler(scenario)

    def test_colado_e_marco_soam_sem_atrasar(self):
        def colado(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 55.0))
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            self.assertIn("Dois cascos atrás! Fuja para a "
                          "direita agora! Casco colado!",
                          spoken[-1][1])
            # Marco estritamente mais perto redispara já,
            # mesmo dentro do cooldown do alarme.
            self.assertEqual(self._sounds(game), 2)
        _run_handler(colado)

        def marcos(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 55.0))
            clock[0] += 0.2
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.2
            event = _casco(1, "esquerda", 18.0)
            event[1]["sound_only"] = True
            game._handle_race_event(event)
            # 55 fala, 35 fala (mesmo projétil, mais urgente),
            # 18 só som: três alarmes, duas frases.
            self.assertEqual(len(spoken), 2, spoken)
            self.assertEqual(self._sounds(game), 3)
        _run_handler(marcos)

    def test_novo_episodio_soa_de_novo(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            _flush_until(game, clock, 4.0)
            clock[0] += 1.0
            game._handle_race_event(_casco(2, "direita", 35.0))
            self.assertEqual(
                spoken[-1][1],
                "Fuja para a direita! Casco atrás!")
            self.assertEqual(self._sounds(game), 2)
        _run_handler(scenario)

    def test_escalada_rajada_coalesce_frase_final(self):
        def scenario(game, clock, spoken):
            for uid in (1, 2, 3, 4):
                game._handle_race_event(
                    _casco(uid, "esquerda", 35.0))
                clock[0] += 0.01
            # Rajada com a mesma base: só a primeira frase sai
            # já; a final fundida espera 0,55 s do início.
            self.assertEqual(len(spoken), 1, spoken)
            _flush_until(game, clock, 2.0)
            texts = [t for _at, t in spoken]
            self.assertEqual(len(texts), 2, texts)
            self.assertIn("Vários cascos atrás!", texts[1])
            self.assertGreaterEqual(spoken[1][0], 0.55 - 1e-9)
            self.assertEqual(self._sounds(game), 1)
        _run_handler(scenario)

    def test_rajada_colado_outro_lado_fala_ja(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.01
            game._handle_race_event(_casco(2, "esquerda", 35.0))
            clock[0] += 0.01
            # Base nova (colado, outra fuga) cancela o
            # adiamento da coalescência e fala na hora.
            game._handle_race_event(_casco(3, "direita", 18.0))
            self.assertIn("Fuja para a direita agora!",
                          spoken[-1][1])
            self.assertIn("casco colado", spoken[-1][1].lower())
        _run_handler(scenario)


class FacilMedicaoTest(unittest.TestCase):
    def test_artefato_970000_reproduzivel(self):
        path = os.path.join(
            ROOT, "tools", "medicao_5a_correcao10_970000.json")
        with open(path, encoding="utf-8") as fh:
            artifact = json.load(fh)
        self.assertEqual(
            artifact["command"],
            "python3 tools/medicao_5a_correcao10.py")
        self.assertEqual(artifact["seeds"],
                         [970000, 970001, 970002, 970003])
        self.assertEqual(len(artifact["rows"]), 24)
        summary = artifact["summary"]
        self.assertEqual(summary["novato"]["podiums"], 10)
        self.assertEqual(summary["novato"]["wins"], 3)
        self.assertEqual(summary["novato"]["median_position"], 2)
        self.assertEqual(summary["nunca"]["podiums"], 1)
        self.assertEqual(summary["nunca"]["wins"], 0)
        self.assertEqual(summary["nunca"]["median_position"], 5.5)
        paired = summary["paired_nunca_minus_novato_s"]
        self.assertAlmostEqual(paired["median"], 19.27, places=2)
        self.assertEqual(paired["nunca_faster"], 0)


class IdPaddingTest(unittest.TestCase):
    def test_padding_longo_normaliza_antes_do_hash(self):
        from kart_acessivel.game import _safe_projectile_id
        self.assertEqual(_safe_projectile_id("0" * 100 + "5"), 5)
        self.assertEqual(_safe_projectile_id("0" * 10000 + "5"), 5)
        self.assertEqual(_safe_projectile_id("+" + "0" * 100 + "5"),
                         5)
        self.assertEqual(_safe_projectile_id("-" + "0" * 100 + "5"),
                         -5)
        self.assertEqual(_safe_projectile_id("-" + "0" * 100), 0)
        self.assertEqual(_safe_projectile_id("0" * 100), 0)

    def test_gigante_padding_variantes_e_distincao(self):
        from kart_acessivel.game import _safe_projectile_id
        giant = "123456789012345678901234567890"
        self.assertEqual(
            _safe_projectile_id("0" * 100 + giant),
            _safe_projectile_id(giant))
        self.assertNotEqual(
            _safe_projectile_id(giant),
            _safe_projectile_id(giant[:-1] + "1"))
        self.assertNotEqual(
            _safe_projectile_id(giant),
            _safe_projectile_id("-" + giant))
        # Literal igual ao hash não colide (namespace s:).
        hashed = _safe_projectile_id(giant)
        self.assertNotEqual(_safe_projectile_id(hashed), hashed)

    def test_handler_padding_mesmo_projetil_sem_dois(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(5, "esquerda", 55.0))
            clock[0] += 0.2
            game._handle_race_event(
                _casco("0" * 100 + "5", "direita", 18.0))
            self.assertIn("Fuja para a direita agora!",
                          spoken[-1][1])
            self.assertNotIn("Dois", spoken[-1][1])
        _run_handler(scenario)


class MenoresTest(unittest.TestCase):
    def test_toggle_longo_raio_expira_menu_sobrevive(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game.speak("Menu principal. Jogar.",
                       priority="urgent", key="menu", max_age=30.0)
            self.assertEqual(_keys(game), ["raio_hit", "menu"])
            game._set_accessibility(False, save=False)
            clock[0] += 14.0
            game._flush_pending_speech()
            game._set_accessibility(True, save=False)
            _flush_until(game, clock, 25.0)
            texts = [t for _at, t in spoken]
            self.assertFalse(any("Raio" in t for t in texts),
                             texts)
            self.assertTrue(
                any("Menu principal" in t for t in texts), texts)
        _run_handler(scenario)

    def test_toggle_rapido_raio_preservado(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            game._set_accessibility(False, save=False)
            clock[0] += 0.7
            game._set_accessibility(True, save=False)
            _flush_until(game, clock, 8.0)
            self.assertTrue(
                any("Raio de Ana" in t for _at, t in spoken),
                spoken)
        _run_handler(scenario)

    def test_distancia_negativa_desconhecida_nao_colado(self):
        from kart_acessivel.game import Game
        self.assertIsNone(Game._casco_urgency(-5.0, -1.0, -5.0))
        self.assertEqual(
            Game._casco_urgency(-5.0, 2.0, -5.0),
            (None, 2.0, None))

        def scenario(game, clock, spoken):
            game._handle_race_event(("casco_incoming", {
                "distance": -5.0, "mark": -5.0,
                "time_to_hit": -1.0, "lateral": 0.0,
                "escape_side": "esquerda", "sound_only": False,
                "projectile_id": 1}))
            self.assertIn("Casco vindo atrás!", spoken[-1][1])
            self.assertNotIn("colado", spoken[-1][1])
            clock[0] += 0.2
            # Conhecido de 55 m vence o desconhecido negativo.
            game._handle_race_event(_casco(2, "direita", 55.0))
            self.assertIn("Dois cascos atrás! Fuja para a "
                          "direita! Casco vindo atrás!",
                          spoken[-1][1])
        _run_handler(scenario)

    def test_spam_status_nao_faz_item_expirar(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game.speak("Você pegou um casco!", priority="normal",
                       key="item")
            for _ in range(8):
                clock[0] += 0.1
                game.speak("Posição três, volta dois.",
                           priority="urgent", key="status")
            # Anti-starvation forte: o status novo espera
            # atrás do item em vez de pulá-lo até expirar.
            self.assertEqual(_keys(game), ["item", "status"])
            _flush_until(game, clock, 15.0)
            texts = [t for _at, t in spoken]
            self.assertLess(
                next(i for i, t in enumerate(texts)
                     if "pegou um casco" in t),
                len(texts) - 1 - next(
                    i for i, t in enumerate(reversed(texts))
                    if "Posição três" in t), texts)
        _run_handler(scenario)

    def test_spam_menu_repeat_item_fala_antes(self):
        for key in ("menu", "repeat", "item_query"):
            def scenario(game, clock, spoken, key=key):
                game.speak("Curva forte para a direita!",
                           priority="urgent", key="curve_speech")
                clock[0] += 0.1
                game.speak("Você pegou um turbo!",
                           priority="normal", key="item")
                for _ in range(8):
                    clock[0] += 0.1
                    game.speak("Pedido do jogador.",
                               priority="urgent", key=key,
                               max_age=30.0)
                self.assertEqual(_keys(game), ["item", key],
                                 (key, _keys(game)))
                _flush_until(game, clock, 15.0)
                texts = [t for _at, t in spoken]
                self.assertTrue(
                    any("pegou um turbo" in t for t in texts),
                    (key, texts))
            _run_handler(scenario)

    def test_fora_da_pista_teto_atualidade_sem_perder_triple(self):
        # Triple da correção 9 segue falando (idade 5,05 s).
        def triple(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game._handle_race_event(("lap", {"lap": 2}))
            clock[0] += 0.1
            game.speak("Fora da pista! Vire para a direita!",
                       priority="urgent", key="offroad")
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 18.0))
            _flush_until(game, clock, 15.0)
            fora = next(at for at, t in spoken
                        if "Fora da pista" in t)
            self.assertAlmostEqual(fora - 0.3, 5.05, places=2)
        _run_handler(triple)

        # Esperando bem mais que o teto de 6 s atrás de uma
        # fila longa, a direção velha expira sem falar.
        def stale(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            # Fila longa de frases compridas à frente: o fora
            # da pista só falaria bem depois do teto de 6 s.
            for text, key in (
                    ("Posição três de seis, volta dois de duas, "
                     "faltam trezentos metros para a linha de "
                     "chegada da corrida.", "status"),
                    ("Menu principal da corrida com todas as "
                     "opções de jogar, configurações, ajuda e "
                     "sair do jogo agora.", "menu")):
                clock[0] += 0.1
                game.speak(text, priority="urgent", key=key,
                           max_age=30.0)
            for code, data in (
                    ("raio_hit", {"name": "Ana"}),
                    ("lap", {"lap": 2}),
                    ("curve_warning",
                     {"direction": "direita", "distance": 55})):
                clock[0] += 0.1
                game._handle_race_event((code, data))
            clock[0] += 0.1
            game.speak("Fora da pista! Vire para a direita!",
                       priority="urgent", key="offroad")
            _flush_until(game, clock, 25.0)
            texts = [t for _at, t in spoken]
            self.assertFalse(
                any("Fora da pista" in t for t in texts), texts)
            self.assertTrue(
                any("Raio de Ana" in t for t in texts), texts)
        _run_handler(stale)


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        unittest.main()
