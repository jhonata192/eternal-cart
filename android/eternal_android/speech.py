"""Camada de fala do Android via Prism, thread única e fila limitada.

API real do Prism em Python (pacote ``prismatoid``, módulo ``prism``,
ethindp/prism), a mesma que o desktop já usa em
``kart_acessivel/audio.py``::

    context = prism.Context()
    backend = context.create_best()
    backend.output(text, interrupt=True)   # ou backend.speak(...)

No Android o backend escolhido é o leitor de tela em execução, como o
TalkBack, ou o TTS do Android; exige Android 8/API 26 ou superior e o
arquivo de biblioteca do Prism no APK com o manifesto mesclado
preservado (ver buildozer.spec/README).

Correções da avaliação da PR #2 atendidas aqui:

- contexto E backend são criados e retidos por uma única thread de
  voz dedicada (backend do Prism não é thread-safe; soltar o backend
  pode descartar a fala enfileirada nele). Nenhuma outra thread toca
  no backend -- nem para interromper;
- a criação nunca roda na thread principal: no Android ela espera um
  callback da thread principal e travaria o jogo até o timeout;
- ``speak(interrupt=True)`` limpa a fila e fala com interrupt no
  backend; ``stop()`` limpa a fila e interrompe a fala atual;
- nunca dois caminhos falando juntos: ou o Prism fala o texto, ou o
  fallback fala o mesmo texto -- nunca os dois, nunca repetido;
- fallback limitado e ruidoso: fila com teto, tentativas de criação
  do Prism com teto, e toda queda para fallback/descarte vai para o
  log (nada de fallback silencioso e ilimitado como antes);
- backend duplicado não nasce: ``initialize()`` repetido é no-op
  enquanto a thread de voz vive.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections import deque
from typing import Any, Callable, Optional

log = logging.getLogger("eternal_android.speech")

_STOP = object()


class AndroidSpeech:
    def __init__(
        self,
        fallback: Optional[Callable[[str], None]] = None,
        queue_max: int = 32,
        fallback_history_max: int = 20,
        max_create_attempts: int = 3,
        prism_module: Any = None,
        prism_timeout: float = 4.0,
        on_stage: Optional[Callable[[str], None]] = None,
        defer_prism: bool = False,
        on_speaking: Optional[Callable[[bool], None]] = None,
    ) -> None:
        if queue_max <= 0 or fallback_history_max <= 0 or max_create_attempts <= 0:
            raise ValueError("tetos de fila/fallback/tentativas devem ser > 0")
        self.fallback = fallback
        self.queue_max = queue_max
        self.max_create_attempts = max_create_attempts
        self._prism_module = prism_module  # injetável para teste
        self.prism_timeout = prism_timeout
        self.on_stage = on_stage
        self.on_speaking = on_speaking
        self.volume = 1.0
        self.rate = 180
        self.backend_name = "fallback"
        self.last_error: Optional[str] = None
        self.spoken_fallback: deque = deque(maxlen=fallback_history_max)
        self.dropped_count = 0
        self._queue: "queue.Queue" = queue.Queue(maxsize=queue_max)
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        # Contexto/backend vivem SÓ na thread de voz; estes atributos
        # são escritos por ela e lidos para diagnóstico.
        self._context: Any = None
        self._backend: Any = None
        self._create_attempts = 0
        self._prism_dead = False
        self._prism_deferred = bool(defer_prism)
        self._stage_error_seen: set = set()
        self._speech_interrupt = threading.Event()

    def _stage(self, message: str) -> None:
        if self.on_stage is not None:
            try:
                self.on_stage(message)
            except Exception:
                pass

    def _stage_error_once(self, message: str) -> None:
        # Mesmo erro nao vira dezenas de stacktraces no log do
        # jogador: primeira ocorrencia entra, repeticao e suprimida.
        short = message.splitlines()[0][:300]
        if short in self._stage_error_seen:
            return
        self._stage_error_seen.add(short)
        self._stage(short)

    # -- ciclo de vida ------------------------------------------------

    def prewarm_java_bridges(self) -> None:
        """Thread principal: resolve pontes Java e importa o Prism.

        FindClass na thread de voz nativa cai no classloader do
        sistema e nao acha classes do APK (log 01:23:
        org.eternalcart.TtsBridge). Resolver/reter aqui e importar
        o modulo nativo do Prism aqui evita FindClass novo na
        thread de voz; ela so chama metodos nos objetos retidos.
        """
        prewarm = getattr(self.fallback, "prewarm", None)
        if callable(prewarm):
            try:
                prewarm()
            except Exception as exc:
                self._stage_error_once(
                    f"fala: prewarm TTS falhou: "
                    f"{type(exc).__name__}: "
                    f"{str(exc).splitlines()[0][:180]}"
                )
        if self._prism_deferred:
            self._stage("fala: Prism adiado ate depois do menu falado; TTS assume a abertura")
            return
        self.enable_prism()

    def enable_prism(self, importer=None) -> bool:
        """Importa Prism/cffi so depois do menu falado, logando antes.

        Crash nativo no import nao e capturavel: a linha anterior no
        log em Documentos e o rastro. Falha Python desliga o Prism
        na sessao e o TTS continua.
        """
        self._prism_deferred = False
        if self._prism_dead:
            return False
        if self._prism_module is not None:
            self._stage("fala: Prism liberado depois do menu falado")
            return True
        self._stage("fala: antes de importar Prism/cffi")
        try:
            if importer is not None:
                self._prism_module = importer()
            else:
                import prism as prism_module  # type: ignore
                self._prism_module = prism_module
        except Exception as exc:
            self._prism_dead = True
            self.last_error = f"{type(exc).__name__}: {str(exc).splitlines()[0][:220]}"
            self._stage_error_once(f"fala: Prism falhou ({self.last_error}); TTS do Android assume")
            return False
        self._stage("fala: modulo Prism importado na thread principal")
        return True

    def initialize(self) -> bool:
        """Sobe a thread de voz (criação do Prism fora da principal).

        Retorna True se a thread está de pé; o backend em si nasce
        preguiçosamente na primeira fala, dentro da thread. Chamar de
        novo não cria outra thread nem outro backend.
        """
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            self._ready.clear()
            self._thread = threading.Thread(
                target=self._worker, name="eternal-android-speech", daemon=True
            )
            self._thread.start()
        return self._ready.wait(timeout=5.0)

    def shutdown(self, timeout: float = 2.0) -> None:
        thread = self._thread
        if thread is None:
            return
        self._speech_interrupt.set()
        try:
            self._queue.put_nowait(_STOP)
        except queue.Full:
            self._drain_queue()
            self._queue.put_nowait(_STOP)
        thread.join(timeout)
        with self._lock:
            if self._thread is thread and not thread.is_alive():
                self._thread = None

    # -- API de fala (qualquer thread; só enfileira) ------------------

    def speak(self, text: str, interrupt: bool = False) -> bool:
        """Enfileira fala. False = texto vazio ou fila cheia (logado)."""
        if not text or not text.strip():
            return False
        if self._thread is None or not self._thread.is_alive():
            self.initialize()
        if interrupt:
            self._speech_interrupt.set()
            self._drain_queue()
        try:
            self._queue.put_nowait((text, interrupt))
            return True
        except queue.Full:
            self.dropped_count += 1
            log.warning(
                "fila de fala cheia (%d); anúncio descartado: %r",
                self.queue_max,
                text,
            )
            return False

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        setter = getattr(self.fallback, "set_volume", None)
        if callable(setter):
            try:
                setter(self.volume)
            except Exception:
                pass

    def set_rate(self, rate: int) -> None:
        self.rate = int(rate)
        setter = getattr(self.fallback, "set_rate", None)
        if callable(setter):
            try:
                setter(self.rate)
            except Exception:
                pass

    def stop(self) -> None:
        """Para a fala atual e limpa a fila, via thread de voz."""
        self._speech_interrupt.set()
        self._drain_queue()
        if self._thread is not None and self._thread.is_alive():
            try:
                self._queue.put_nowait(("", True))
            except queue.Full:
                pass

    def _drain_queue(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                return

    # -- thread de voz (dona do contexto/backend) ---------------------

    def _worker(self) -> None:
        self._ready.set()
        while True:
            item = self._queue.get()
            if item is _STOP:
                return
            text, interrupt = item
            if not text:
                self._interrupt_backend()
                continue
            if self.on_speaking is not None:
                try:
                    self.on_speaking(True)
                except Exception:
                    pass
            if not self._say_prism(text, interrupt):
                self._say_fallback(text, interrupt)
            # Prism output() e Android TTS enfileiram e retornam antes
            # da voz terminar. Segure o ducking nessa janela estimada;
            # anúncio interruptivo acorda sem esperar a frase toda.
            if self.on_speaking is not None:
                self._speech_interrupt.clear()
                duration = max(0.25, len(text) / max(6.0, self.rate * 0.1))
                self._speech_interrupt.wait(min(12.0, duration))
                try:
                    self.on_speaking(False)
                except Exception:
                    pass

    def _interrupt_backend(self) -> None:
        backend = self._backend
        if backend is None:
            stop = getattr(self.fallback, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    pass
            return
        stop = getattr(backend, "stop", None)
        try:
            if callable(stop):
                stop()
            else:
                # Sem stop() na API: falar vazio com interrupt é o
                # caminho documentado de cortar a fala em curso.
                self._call_backend(backend, "", True)
        except Exception as exc:  # interrupção nunca derruba a thread
            self.last_error = f"interrupt: {type(exc).__name__}: {exc}"
            log.warning("falha ao interromper fala Prism: %s", self.last_error)

    def _say_prism(self, text: str, interrupt: bool) -> bool:
        if self._prism_dead or self._prism_deferred:
            return False
        backend = self._backend
        if backend is None:
            backend = self._create_backend()
            if backend is None:
                return False
        self._apply_prism_settings(backend)
        try:
            result = self._call_backend(backend, text, interrupt)
        except Exception as exc:
            self.last_error = (
                f"prism: {type(exc).__name__}: "
                f"{str(exc).splitlines()[0][:220]}"
            )
            log.warning(
                "Prism falhou falando (%s); fallback assume este texto "
                "e o Prism é descartado na sessão",
                self.last_error,
            )
            self._backend = None
            self._context = None
            self._prism_dead = True
            self.backend_name = "fallback"
            return False
        if result is False:
            self.last_error = "prism retornou False"
            log.warning("Prism retornou False; fallback assume este texto")
            return False
        return True

    @staticmethod
    def _call_backend(backend: Any, text: str, interrupt: bool) -> Any:
        # output() = fala + braille no leitor; speak() só fala. Mesma
        # preferência do desktop. Só cai para speak() se output() não
        # for implementado -- outra falha não repete o texto.
        output = getattr(backend, "output", None)
        if callable(output):
            try:
                return output(text, interrupt=interrupt)
            except TypeError:
                return output(text)
            except Exception as exc:
                if "notimplemented" not in type(exc).__name__.lower():
                    raise
        return backend.speak(text, interrupt=interrupt)

    def _create_backend(self) -> Any:
        if self._create_attempts >= self.max_create_attempts:
            if not self._prism_dead:
                self._prism_dead = True
                log.error(
                    "Prism não inicializou em %d tentativas (%s); "
                    "fallback limitado assume a sessão",
                    self.max_create_attempts,
                    self.last_error,
                )
            return None
        self._create_attempts += 1
        self._stage(
            f"fala: criando backend Prism (tentativa "
            f"{self._create_attempts}/{self.max_create_attempts}, "
            f"timeout {self.prism_timeout:.0f}s)"
        )
        try:
            result: dict = {}

            def _create() -> None:
                try:
                    prism = self._prism_module
                    if prism is None:
                        import prism as prism_module  # type: ignore

                        prism = prism_module
                    context = prism.Context()
                    backend = context.create_best()
                    if backend is None:
                        raise ValueError(
                            "create_best() retornou None (sem backend)"
                        )
                    result["context"] = context
                    result["backend"] = backend
                except BaseException as exc:  # noqa: BLE001
                    result["error"] = exc

            creator = threading.Thread(
                target=_create, name="eternal-prism-create", daemon=True
            )
            creator.start()
            creator.join(timeout=self.prism_timeout)
            if creator.is_alive():
                # create_best travado (ex.: esperando callback da
                # thread principal) não pode silenciar o jogo:
                # Prism é dado como morto e o TTS real assume.
                self._prism_dead = True
                raise TimeoutError(
                    f"Prism create_best não respondeu em "
                    f"{self.prism_timeout:.0f}s"
                )
            if "error" in result:
                raise result["error"]
            context = result["context"]
            backend = result["backend"]
        except Exception as exc:
            self.last_error = (
                f"{type(exc).__name__}: "
                f"{str(exc).splitlines()[0][:220]}"
            )
            # Falha de arquitetura/import nao se cura repetindo:
            # Prism morto na sessao, TTS assume sem spam.
            self._prism_dead = True
            log.warning(
                "criação do Prism falhou (tentativa %d/%d): %s",
                self._create_attempts,
                self.max_create_attempts,
                self.last_error,
            )
            self._stage_error_once(
                f"fala: Prism falhou ({self.last_error}); "
                "TTS do Android assume"
            )
            return None
        # Retidos juntos: soltar contexto/backend pode descartar a
        # fala enfileirada e o backend não é thread-safe.
        self._context = context
        self._backend = backend
        features = getattr(backend, "features", None)
        is_reader = getattr(features, "is_screen_reader", None)
        is_engine = getattr(features, "is_speech_engine", None)
        name_lower = str(getattr(backend, "name", "")).strip().lower()
        if (is_reader is False and is_engine is False) or name_lower in (
                "clipboard", "no speech", "no-speech", "nospeech"):
            self._context = None
            self._backend = None
            self._prism_dead = True
            self.last_error = "Prism selecionou backend sem fala"
            self._stage_error_once("fala: Prism sem backend falante; TTS assume")
            return None
        if getattr(features, "is_supported_at_runtime", None) is False:
            self._context = None
            self._backend = None
            self._prism_dead = True
            self.last_error = "backend Prism indisponível em runtime"
            self._stage_error_once("fala: backend Prism indisponível; TTS assume")
            return None
        self._apply_prism_settings(backend)
        name = getattr(backend, "name", "prism")
        self.backend_name = f"prism:{name}"
        log.info("fala via Prism, backend %s", name)
        self._stage(f"fala: backend Prism criado ({name})")
        return backend

    def _apply_prism_settings(self, backend: Any) -> None:
        """Aplica volume/ritmo apenas quando o backend Prism os expõe.

        Leitores de tela controlam a própria voz; Prism sinaliza a falta
        desses recursos lançando erro, que é ignorado intencionalmente.
        """
        features = getattr(backend, "features", None)
        if getattr(features, "is_screen_reader", None) is True:
            return
        volume = getattr(self, "volume", 1.0)
        rate = getattr(self, "rate", 180)
        try:
            if getattr(features, "supports_set_volume", True):
                backend.volume = float(volume)
        except Exception:
            pass
        try:
            if getattr(features, "supports_set_rate", True):
                # Mesmo mapeamento do desktop: 180 ppm = Prism 0.5.
                backend.rate = max(0.0, min(1.0, float(rate) / 360.0))
        except Exception:
            pass

    def _say_fallback(self, text: str, interrupt: bool = False) -> None:
        self.spoken_fallback.append(text)
        if self.fallback is not None:
            try:
                try:
                    self.fallback(text, interrupt=interrupt)
                except TypeError:
                    self.fallback(text)
                self.backend_name = "tts-android"
                return
            except Exception as exc:
                self.last_error = (
                    f"fallback: {type(exc).__name__}: "
                    f"{str(exc).splitlines()[0][:220]}"
                )
                log.error("fallback de fala falhou: %s", self.last_error)
                self._stage_error_once(
                    f"fala: TTS fallback falhou: {self.last_error}"
                )
                return
        log.error(
            "sem Prism e sem fallback de fala: anúncio só registrado: %r",
            text,
        )
