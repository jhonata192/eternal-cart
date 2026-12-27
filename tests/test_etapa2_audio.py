"""Etapa 2B (audio/GIL): warmup e geracao nao roubam o quadro.

Plano gamers 27/12/2026, secao 7.2. Diagnostico medido: caminho
quente barato (update_engine ~0,02 ms); quem cortava FPS era o
warmup (~8,8 s de CPU em thread de fundo com o GIL; render
medium ~13 ms -> ~50 ms enquanto ele rodava) e a geracao de
composto longe durante a corrida.
"""

import collections
import threading
import time
import unittest

from kart_acessivel.audio import SoundBank


def _bank():
    bank = SoundBank.__new__(SoundBank)
    bank._race_active = False
    bank._warmup_essential_done = threading.Event()
    bank._warmup_done = threading.Event()
    bank._cache_lock = threading.RLock()
    bank._engine_gen_queue = collections.deque()
    bank._engine_pcm_pending = set()
    bank._engine_gen_worker = None
    bank._engine_gen_priority_worker = None
    bank._engine_gen_discarded = 0
    bank._engine_wanted = {}
    bank._pinned_engine_keys = set()
    bank._engine_pcm_cache = collections.OrderedDict()
    return bank


class TestEtapa2AudioGil(unittest.TestCase):
    def test_warmup_pauses_during_race_after_essential(self):
        bank = _bank()
        bank._warmup_essential_done.set()
        bank.set_race_active(True)
        done = threading.Event()

        def pause():
            bank._warm_pause_if_race()
            done.set()

        thread = threading.Thread(target=pause, daemon=True)
        thread.start()
        self.assertFalse(done.wait(0.25),
                         "warmup nao-essencial rodou na corrida")
        bank.set_race_active(False)
        self.assertTrue(done.wait(2.0), "warmup nao retomou no menu")
        thread.join(2.0)

    def test_essential_warmup_never_pauses(self):
        # Curva/countdown/menu terminam mesmo se a corrida comecar
        # logo na abertura: acessibilidade nao espera o menu.
        bank = _bank()
        bank.set_race_active(True)
        started = time.monotonic()
        bank._warm_pause_if_race()  # essencial nao pronto: nao pausa
        self.assertLess(time.monotonic() - started, 0.5)

    def test_far_generation_defers_during_race(self):
        bank = _bank()
        far_key = ("engine_real_loop.ogg", 2.10, 65, 0)
        bank._engine_gen_queue.append(far_key)
        bank._engine_pcm_pending.add(far_key)
        bank._engine_wanted['opp'] = far_key
        bank.set_race_active(True)
        generated = []
        bank._generate_engine_pcm = (
            lambda key, fast=False: generated.append(key))
        bank._derive_engine_pcm = lambda key: None
        worker = threading.Thread(
            target=bank._engine_gen_worker_run, daemon=True)
        bank._engine_gen_worker = worker
        worker.start()
        time.sleep(0.25)
        self.assertEqual(generated, [],
                         "composto longe gerou durante a corrida")
        self.assertIn(far_key, bank._engine_gen_queue)
        bank.set_race_active(False)
        worker.join(3.0)
        self.assertFalse(worker.is_alive())
        # Fora da corrida a fila anda (gera ou descarta obsoleto).
        self.assertNotIn(far_key, bank._engine_gen_queue)

    def test_priority_generation_runs_during_race(self):
        bank = _bank()
        near_key = ("engine_real_loop.ogg", 1.70, 12, 0)
        bank._engine_gen_queue.append(near_key)
        bank._engine_pcm_pending.add(near_key)
        bank._pinned_engine_keys.add(near_key)
        bank.set_race_active(True)
        generated = []
        bank._generate_engine_pcm = (
            lambda key, fast=False: generated.append(key))
        worker = threading.Thread(
            target=bank._engine_gen_worker_run, daemon=True)
        bank._engine_gen_worker = worker
        worker.start()
        worker.join(3.0)
        self.assertEqual(generated, [near_key])


if __name__ == "__main__":
    unittest.main()
