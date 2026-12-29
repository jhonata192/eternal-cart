"""Correção 9 cirúrgica da subetapa 5A: teste por defeito.

A Acessibilidade/fila: (1) _set_accessibility(False) limpa o
estado do casco falando como F4/reset -- toggle F2 off->on não
funde falso nem perde o raio pendente; (2) triple pendente
casco+raio+volta+fora da pista com fusão: max_age não corre
atrás do casco/fila, os três falam em ordem sem atrasar o
casco; (3) urgente passa à frente de normal fresco (raio não
espera item), sem starvation sob spam; (4) sair do online com
casco pendente não perde o anúncio do menu principal;
(5) menores: repeat pendente sem id/urgência a 0,55 s sem
"dois", handler sem distância não inventa 40 m nem inverte a
base de 55 m, spam de chaves com teto e cauda de max_age
capada, "Vários..." idêntico não repete, countdown velho
expira/substitui (não fala "2" após 1,9 s), overflow genérico
preserva raio e rastro de óleo.
B Código/determinismo: (6) uid de projétil (e óleo) é contador
POR Race/sala começando em 1 -- mesma seed, mesmos
eventos/snapshot mesmo com outra corrida no meio; salas
simultâneas repetem ids entre si (escopo da sala, cliente só
numa sala); (7) fácil: expectativa <=3 do piloto que nunca
freia era da Etapa 1 -- evidência fresca registrada em
test_track_race (novato pódio 83%, nunca mediana 5,5º);
(8) ids fundidos capados nos últimos 8, int 5 == "5", hash sem
colisão com literal, texto da fila capado em chars/bytes.
Sem commit; escuta NVDA/Orca e penhasco seguem decisão de
Jonathan, sem cliente online novo nem assets Top Speed.
"""
import os
import sys
import time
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

        def set_enabled(self, enabled):
            self.enabled = enabled

        def stop(self):
            pass

    game = gm.Game.__new__(gm.Game)
    game.accessibility_enabled = True
    game.state = gm.ST_RACE
    game.speech = Speech()
    game.sounds = types.SimpleNamespace(
        stop_positional_engines=lambda: None)
    game._speech_pending = None
    game._speech_pending_queue = []
    game._speech_busy_until = 0.0
    game._speech_floor_until = 0.0
    game._speech_current_rank = 0
    game._speech_started_at = 0.0
    game._speech_current_key = None
    game._speech_current_text = ""
    game._speech_casco_count = 0
    game._speech_casco_base = None
    game._speech_casco_ids = ()
    game._speech_casco_urgency = None
    game._speech_paused_at = None
    game._speech_last_by_key = {}
    game.settings = types.SimpleNamespace(
        speech_rate=180, laps=2, accessibility_enabled=True)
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


class ToggleAcessibilidadeTest(unittest.TestCase):
    def test_off_on_nao_funde_falso_nem_perde_raio(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            self.assertIsNotNone(game._speech_pending)
            clock[0] += 0.1
            game._set_accessibility(False, save=False)
            # Mesmo estado falante que F4/reset limpam.
            self.assertIsNone(game._speech_current_key)
            self.assertEqual(game._speech_casco_count, 0)
            self.assertEqual(game._speech_casco_ids, ())
            self.assertIsNone(game._speech_casco_base)
            self.assertIsNone(game._speech_casco_urgency)
            self.assertEqual(game._speech_busy_until, 0.0)
            self.assertEqual(game._speech_floor_until, 0.0)
            # Raio pendente preservado (pausado), não apagado.
            keys = [i.get("key")
                    for i in game._speech_queue_items()]
            self.assertEqual(keys, ["raio_hit"], keys)
            clock[0] += 0.5
            game._flush_pending_speech()
            self.assertFalse(any("Raio" in t for _a, t in spoken))
            game._set_accessibility(True, save=False)
            clock[0] += 0.1
            game._handle_race_event(_casco(2, "direita", 35.0))
            # Casco novo fala sozinho: nada de "Dois cascos".
            self.assertEqual(spoken[-1][1],
                             "Fuja para a direita! Casco atrás!")
            _flush_until(game, clock, 8.0)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Raio de Ana" in t for t in texts),
                            texts)
            self.assertLess(
                next(i for i, t in enumerate(texts)
                     if "Fuja para a direita" in t),
                next(i for i, t in enumerate(texts)
                     if "Raio de Ana" in t))
            self.assertFalse(any("Dois cascos" in t for t in texts))
        _run_speech(scenario)

    def test_off_descarta_casco_pendente_preserva_raio(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            game._set_accessibility(False, save=False)
            keys = [i.get("key")
                    for i in game._speech_queue_items()]
            self.assertNotIn("casco_incoming", keys)
            self.assertIn("raio_hit", keys)
            clock[0] += 0.2
            game._set_accessibility(True, save=False)
            _flush_until(game, clock, 8.0)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Raio de Ana" in t for t in texts),
                            texts)
            self.assertFalse(any("Fuja" in t for t in texts), texts)
        _run_speech(scenario)


class TriplePendenteTest(unittest.TestCase):
    def test_casco_raio_volta_fora_fusao_todos_falam(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game._handle_race_event(("lap", {"lap": 2}))
            clock[0] += 0.1
            game.speak("Fora da pista! Vire para a direita!",
                       priority="urgent", key="offroad")
            clock[0] += 0.1
            arrival = clock[0] - 1000.0
            game._handle_race_event(_casco(2, "direita", 18.0))
            # Fusão sem atraso: casco fundido fala já.
            self.assertAlmostEqual(spoken[-1][0], arrival, places=6)
            self.assertIn("Dois cascos atrás! Fuja para a direita "
                          "agora!", spoken[-1][1])
            _flush_until(game, clock, 15.0)
            texts = [t for _a, t in spoken]
            order = [next(i for i, t in enumerate(texts)
                          if needle in t)
                     for needle in ("Dois cascos", "Raio de Ana",
                                    "Última volta", "Fora da pista")]
            self.assertEqual(order, sorted(order), texts)
            # O último esperou bem mais que o max_age cru de 3 s
            # atrás do casco/fila e mesmo assim falou: a idade
            # não corre bloqueado (renovação capada).
            fora_at = next(at for at, t in spoken
                           if "Fora da pista" in t)
            self.assertGreater(fora_at - 0.3, 3.0, spoken)
            self.assertIsNone(game._speech_pending)
        _run_speech(scenario)


class UrgenteFrenteNormalTest(unittest.TestCase):
    def test_raio_nao_espera_item_pendente(self):
        def scenario(game, clock, spoken):
            game.speak("Posição três, volta dois.",
                       priority="urgent", key="status")
            clock[0] += 0.1
            game.speak("Você pegou um casco!", priority="normal",
                       key="item")
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            keys = [i.get("key")
                    for i in game._speech_queue_items()]
            self.assertEqual(keys, ["raio_hit", "item"], keys)
            _flush_until(game, clock, 10.0)
            texts = [t for _a, t in spoken]
            self.assertLess(
                next(i for i, t in enumerate(texts)
                     if "Raio de Ana" in t),
                next(i for i, t in enumerate(texts)
                     if "pegou um casco" in t), texts)
        _run_speech(scenario)

    def test_spam_urgente_sem_starvation_do_normal(self):
        def scenario(game, clock, spoken):
            game.speak("Posição três, volta dois.",
                       priority="urgent", key="status")
            clock[0] += 0.1
            game.speak("Você pegou um casco!", priority="normal",
                       key="item")
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game._handle_race_event(("lap", {"lap": 2}))
            clock[0] += 0.1
            # Terceiro urgente não pula o item de novo.
            game.speak("Fora da pista! Vire para a direita!",
                       priority="urgent", key="offroad")
            keys = [i.get("key")
                    for i in game._speech_queue_items()]
            self.assertEqual(
                keys, ["raio_hit", "lap", "item", "offroad"], keys)
            _flush_until(game, clock, 15.0)
            texts = [t for _a, t in spoken]
            order = [next(i for i, t in enumerate(texts)
                          if needle in t)
                     for needle in ("Raio de Ana", "Última volta",
                                    "pegou um casco",
                                    "Fora da pista")]
            self.assertEqual(order, sorted(order), texts)
        _run_speech(scenario)

    def test_normal_atras_urgente_pendente_nao_some(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game.speak("Você pegou um turbo!", priority="normal",
                       key="item")
            _flush_until(game, clock, 10.0)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Raio de Ana" in t for t in texts))
            self.assertTrue(any("pegou um turbo" in t
                                for t in texts), texts)
        _run_speech(scenario)


class SairOnlineTest(unittest.TestCase):
    def _stub_leave(self, game):
        game._engine_stop = lambda: None
        game._close_net = lambda: None
        game.menu = object()
        game._set_menu = lambda state, menu, announce=True: setattr(
            game, "state", state)
        game._menu_announcement = (
            lambda menu: "Menu principal. Jogar.")

    def test_casco_pendente_menu_principal_nao_some(self):
        def scenario(game, clock, spoken):
            self._stub_leave(game)
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._leave_online_to_menu("Conexão perdida.")
            _flush_until(game, clock, 12.0)
            texts = [t for _a, t in spoken]
            order = [next(i for i, t in enumerate(texts)
                          if needle in t)
                     for needle in ("Fuja para a esquerda",
                                    "Conexão perdida",
                                    "Menu principal")]
            self.assertEqual(order, sorted(order), texts)
        _run_speech(scenario)

    def test_casco_falando_desconexao_menu_depois(self):
        def scenario(game, clock, spoken):
            self._stub_leave(game)
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._leave_online_to_menu(
                "A conexão com o servidor foi encerrada e não foi "
                "possível reconectar.")
            _flush_until(game, clock, 12.0)
            texts = [t for _a, t in spoken]
            order = [next(i for i, t in enumerate(texts)
                          if needle in t)
                     for needle in ("Fuja para a esquerda",
                                    "conexão com o servidor",
                                    "Menu principal")]
            self.assertEqual(order, sorted(order), texts)
        _run_speech(scenario)


class MenoresTest(unittest.TestCase):
    def test_repeat_pendente_sem_id_sem_urgencia(self):
        def scenario(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming")
            clock[0] += 0.1
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming")
            _flush_until(game, clock, 6.0)
            cascos = [(at, t) for at, t in spoken if "Fuja" in t]
            self.assertEqual(len(cascos), 2, spoken)
            self.assertFalse(any("Dois" in t for _a, t in cascos))
            # Repeat começa >=0,55 s após a primeira frase.
            self.assertGreaterEqual(cascos[1][0] - cascos[0][0],
                                    0.55 - 1e-9, cascos)
            # Terceiro sem id não enfileira outro repeat.
            game.speak("Fuja para a esquerda! Casco atrás!",
                       priority="urgent", key="casco_incoming")
            _flush_until(game, clock, 9.0)
            self.assertLessEqual(
                len([1 for _a, t in spoken if "Fuja" in t]), 3)
        _run_speech(scenario)

    def test_handler_sem_distancia_nao_inverte_base_55(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 55.0))
            clock[0] += 0.2
            # Sem distance/mark/time_to_hit: urgência
            # desconhecida não vence a base conhecida de 55 m
            # (antes o padrão inventado de 40 m invertia).
            game._handle_race_event(("casco_incoming", {
                "lateral": 0.0, "escape_side": "direita",
                "sound_only": False, "projectile_id": 2}))
            self.assertIn("Dois cascos atrás! Fuja para a "
                          "esquerda! Casco vindo atrás!",
                          spoken[-1][1])
            self.assertNotIn("direita", spoken[-1][1])
        _run_speech(scenario)

    def test_urgencia_conhecida_vence_desconhecida(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(("casco_incoming", {
                "lateral": 0.0, "escape_side": "esquerda",
                "sound_only": False, "projectile_id": 1}))
            clock[0] += 0.2
            game._handle_race_event(_casco(2, "direita", 18.0))
            self.assertIn("Dois cascos atrás! Fuja para a "
                          "direita agora! Casco colado!",
                          spoken[-1][1])
        _run_speech(scenario)

    def test_spam_chaves_teto_e_cauda_max_age(self):
        def scenario(game, clock, spoken):
            for i in range(200):
                game.speak_throttled(f"chave-{i}", "Aviso.",
                                     10.0, priority="normal")
                clock[0] += 0.001
            self.assertLessEqual(len(game._speech_last_by_key),
                                 64)
            self.assertLessEqual(
                len(game._speech_queue_items()), 6)
        _run_speech(scenario)

        def tail(game, clock, spoken):
            game.speak("Curva forte para a direita!",
                       priority="urgent", key="curve_speech")
            clock[0] += 0.1
            first = clock[0]
            game.speak_throttled("posicao", "Posição três.", 10.0,
                                 priority="normal")
            for step in (1.0, 2.0, 3.0, 4.0):
                clock[0] = first + step
                game.speak_throttled(
                    "posicao", f"Posição {step:.0f}.", 10.0,
                    priority="normal")
            pending = next(
                i for i in game._speech_queue_items()
                if i.get("key") == "posicao")
            # Texto novo vale; idade renova no máximo 2 s.
            self.assertEqual(pending["text"], "Posição 4.")
            self.assertLessEqual(pending["at"], first + 0.1 + 2.0)
        _run_speech(tail)

    def test_varios_identico_nao_repete(self):
        def scenario(game, clock, spoken):
            for uid in (1, 2, 3, 4):
                game._handle_race_event(
                    _casco(uid, "esquerda", 55.0 - uid))
                clock[0] += 0.2
            self.assertIn("Vários cascos atrás!",
                          spoken[-1][1])
            count_spoken = len(spoken)
            # Quinto, longe, mesma fuga: silêncio, estado anda.
            game._handle_race_event(_casco(5, "direita", 55.0))
            self.assertEqual(len(spoken), count_spoken, spoken)
            self.assertEqual(game._speech_casco_count, 5)
            # Sexto colado do outro lado: frase nova com a fuga
            # dele (contagem segue "vários").
            clock[0] += 0.2
            game._handle_race_event(_casco(6, "direita", 18.0))
            self.assertIn("Vários cascos atrás! Fuja para a "
                          "direita agora!", spoken[-1][1])
        _run_speech(scenario)

    def test_countdown_velho_expira_e_substitui(self):
        def expire(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game.speak("2", priority="urgent", key="countdown")
            _flush_until(game, clock, 2.0)  # 1,9 s depois
            self.assertNotIn("2", [t for _a, t in spoken], spoken)
            game.speak("1", priority="urgent", key="countdown")
            _flush_until(game, clock, 5.0)
            self.assertIn("1", [t for _a, t in spoken], spoken)
            self.assertNotIn("2", [t for _a, t in spoken], spoken)
        _run_speech(expire)

        def replace(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game.speak("2", priority="urgent", key="countdown")
            clock[0] += 0.4
            game.speak("1", priority="urgent", key="countdown")
            _flush_until(game, clock, 6.0)
            texts = [t for _a, t in spoken]
            self.assertEqual(texts.count("1"), 1, texts)
            self.assertNotIn("2", texts)
        _run_speech(replace)

    def test_overflow_generico_preserva_raio_e_oleo(self):
        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(1, "esquerda", 35.0))
            clock[0] += 0.1
            game._handle_race_event(("raio_hit", {"name": "Ana"}))
            clock[0] += 0.1
            game.speak("Óleo bem à frente, a 30 metros. Cuidado!",
                       priority="normal", key="oil_ahead")
            for i in range(30):
                clock[0] += 0.01
                game.speak(f"Aviso genérico {i}.",
                           priority="urgent", key=f"spam-{i}")
            keys = [i.get("key")
                    for i in game._speech_queue_items()]
            self.assertLessEqual(len(keys), 6, keys)
            self.assertIn("raio_hit", keys)
            self.assertIn("oil_ahead", keys)
            _flush_until(game, clock, 20.0)
            texts = [t for _a, t in spoken]
            self.assertTrue(any("Raio de Ana" in t for t in texts),
                            texts)
            self.assertTrue(any("Óleo bem à frente" in t
                                for t in texts), texts)
        _run_speech(scenario)


class UidPorCorridaTest(unittest.TestCase):
    def test_mesma_seed_mesmos_eventos_com_corrida_no_meio(self):
        from kart_acessivel.race import Race
        from kart_acessivel.track import get_tracks
        from tests.test_track_race import simple_steer

        def run(seed):
            track = get_tracks()[0]
            race = Race(track, difficulty="normal", laps=2,
                        num_opponents=5, seed=seed)
            events = []
            for step in range(800):
                if step == 300:
                    # Etapa 5D: o pelotão com motos mudou a
                    # trajetória da seed 2024 e nenhum casco
                    # natural mirava mais o jogador na janela
                    # (ids == [] no CI, com o determinismo
                    # intacto). Encenar o atirador garante o
                    # projétil sem depender da trajetória: um
                    # oponente 35 m atrás, na mesma linha, com
                    # casco e sem espera de IA; os demais saem
                    # da linha entre ele e o jogador.
                    shooter = race.opponents[0]
                    shooter.distance = race.player.distance - 35.0
                    shooter.lateral = race.player.lateral
                    shooter.speed = race.player.speed
                    shooter.item = "casco"
                    race._ai[0]["item_delay"] = 0.0
                    race._ai[0]["item_waited"] = 0.0
                    for other in race.opponents[1:]:
                        if (shooter.distance < other.distance
                                < race.player.distance + 5.0):
                            other.distance = (
                                race.player.distance + 80.0)
                events.extend(race.update(
                    0.05, steer=simple_steer(track, race.player),
                    accelerate=True,
                    use_item=(race.player.item is not None
                              and step % 40 == 0)))
            return events

        first = run(2024)
        run(999)  # outra corrida no meio não vaza contador
        second = run(2024)
        self.assertEqual(first, second)
        ids = [data["projectile_id"] for code, data in first
               if code == "casco_incoming"]
        self.assertTrue(ids)
        # Contador da corrida: ids pequenos a partir de 1 (o
        # projétil 1 pode acertar outro kart sem avisar o
        # jogador, então o primeiro aviso pode ser o 2).
        self.assertGreaterEqual(min(ids), 1)
        self.assertLessEqual(max(ids), 50)

    def test_salas_simultaneas_escopo_e_revanche(self):
        from kart_acessivel.race import OnlineRace
        from kart_acessivel.track import get_tracks
        track = get_tracks()[0]
        rooms = []
        for _ in range(2):
            room = OnlineRace(track, laps=1, seed=7)
            room.add_player("a", "Ana")
            room.add_player("b", "Beto")
            room.start()
            rooms.append(room)
        # Intercala as salas: ids repetem ENTRE salas (escopo
        # da sala) e distinguem DENTRO de cada uma.
        for room in rooms:
            room.players["a"].item = "casco"
            room.players["b"].item = "oleo"
        snapshots = []
        for room in rooms:
            for _ in range(70):  # countdown + uso do item
                room.update(0.05, {
                    "a": {"accelerate": True, "use_item": True},
                    "b": {"accelerate": True, "use_item": True}})
            snapshots.append(room.snapshot())
        self.assertEqual(snapshots[0]["projectiles"],
                         snapshots[1]["projectiles"])
        self.assertEqual(snapshots[0]["pools"],
                         snapshots[1]["pools"])
        # Correção 10: asserts INCONDICIONAIS -- o casco e a
        # poça existem de verdade no snapshot (70 passos =
        # countdown + uso), não é um ``if`` que passa vazio.
        self.assertEqual(len(snapshots[0]["projectiles"]), 1)
        self.assertEqual(
            snapshots[0]["projectiles"][0]["projectile_id"], 1)
        self.assertEqual(snapshots[0]["projectiles"][0]["id"], 1)
        self.assertEqual(len(snapshots[0]["pools"]), 1)
        self.assertEqual(snapshots[0]["pools"][0]["id"], 1)
        # Revanche de verdade (correção 10): nova corrida na
        # mesma sala, itens reais usados de novo -- os ids do
        # snapshot recomeçam em 1, não só o contador interno.
        rooms[0].start()
        rooms[0].players["a"].item = "casco"
        rooms[0].players["b"].item = "oleo"
        for _ in range(70):
            rooms[0].update(0.05, {
                "a": {"accelerate": True, "use_item": True},
                "b": {"accelerate": True, "use_item": True}})
        rematch = rooms[0].snapshot()
        self.assertEqual(len(rematch["projectiles"]), 1)
        self.assertEqual(
            rematch["projectiles"][0]["projectile_id"], 1)
        self.assertEqual(len(rematch["pools"]), 1)
        self.assertEqual(rematch["pools"][0]["id"], 1)
        self.assertEqual(rematch["projectiles"],
                         snapshots[0]["projectiles"])
        self.assertEqual(rematch["pools"], snapshots[0]["pools"])

    def test_doc_escopo_sala_no_protocolo(self):
        # Correção 10: não basta a palavra "escopo" existir --
        # o protocolo tem que dizer a semântica inteira que o
        # cliente depende: contador começa em 1, revanche
        # inclusive, repete entre salas, cliente numa sala só
        # e os campos do snapshot/evento.
        with open(os.path.join(ROOT, "PROTOCOLO.md"),
                  encoding="utf-8") as fh:
            doc = fh.read()
        for phrase in (
                "Escopo do id (correção 9): a corrida/sala",
                "contador começa em 1 em cada corrida",
                "revanche inclusive",
                "ids podem repetir entre salas simultâneas",
                "não é unicidade global",
                "cliente só está numa sala por vez",
                "projectiles",
                "projectile_id",
                "pools[].id",
                "casco_incoming"):
            self.assertIn(phrase, doc)


class SpamMemoriaTest(unittest.TestCase):
    def test_ids_fundidos_capados_spam_hostil(self):
        def scenario(game, clock, spoken):
            started = time.monotonic()
            for uid in range(1, 501):
                game._handle_race_event(
                    _casco(uid, "esquerda", 55.0))
                clock[0] += 0.001
            self.assertLess(time.monotonic() - started, 5.0)
            self.assertLessEqual(len(game._speech_casco_ids), 8)
            self.assertLessEqual(game._speech_casco_count, 99)
            # 1, Dois, Três, Vários -- e silêncio depois.
            self.assertLessEqual(len(spoken), 4, spoken)
        _run_speech(scenario)

    def test_id_int_string_float_mesmo_projetil(self):
        from kart_acessivel.game import _safe_projectile_id
        self.assertEqual(_safe_projectile_id(5),
                         _safe_projectile_id("5"))
        self.assertEqual(_safe_projectile_id(5),
                         _safe_projectile_id("005"))
        self.assertEqual(_safe_projectile_id(5),
                         _safe_projectile_id(5.0))
        self.assertEqual(_safe_projectile_id(135000000000001),
                         _safe_projectile_id("135000000000001"))

        def scenario(game, clock, spoken):
            game._handle_race_event(_casco(5, "esquerda", 55.0))
            clock[0] += 0.2
            # Mesmo projétil como string, mais perto: atualiza a
            # fuga sem inventar "dois".
            game._handle_race_event(_casco("005", "direita", 18.0))
            self.assertIn("Fuja para a direita agora!",
                          spoken[-1][1])
            self.assertNotIn("Dois", spoken[-1][1])
        _run_speech(scenario)

    def test_hash_sem_colisao_com_literal(self):
        import hashlib
        from kart_acessivel.game import _safe_projectile_id
        long_id = "a" * 100
        hashed = _safe_projectile_id(long_id)
        literal = "h:" + hashlib.sha256(
            long_id.encode()).hexdigest()[:40]
        self.assertEqual(hashed, literal)
        # O literal igual ao hash ganha namespace s: e não
        # colide com o id longo hasheado.
        self.assertNotEqual(_safe_projectile_id(literal), hashed)
        self.assertEqual(_safe_projectile_id(literal),
                         "s:" + literal)

    def test_texto_fila_capado_chars_bytes(self):
        def scenario(game, clock, spoken):
            game.speak("x" * 100000, priority="urgent",
                       key="status")
            self.assertLessEqual(len(spoken[-1][1]), 1200)
            self.assertLessEqual(
                len(spoken[-1][1].encode("utf-8")), 2400)
            clock[0] += 0.1
            game.speak("á" * 50000, priority="normal", key="item")
            pending = game._speech_queue_items()[-1]
            self.assertLessEqual(len(pending["text"]), 1200)
            self.assertLessEqual(
                len(pending["text"].encode("utf-8")), 2400)
        _run_speech(scenario)


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        unittest.main()
