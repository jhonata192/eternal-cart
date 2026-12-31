"""TTS do Android via ponte Java: voz de reserva real, sem proxy.

Teste em aparelho (29/12/2026), log completo em Documentos:

- Prism falhou: ``_prism_cffi.abi3.so is for EM_X86_64 instead of
  EM_AARCH64`` -- o bundle levava a wheel x86_64. Correcao: SDK
  Android oficial do release ethindp/prism (AAR arm64 + manifesto)
  e wheel prismatoid android_26_arm64_v8a da mesma versao.
- TTS via ``PythonJavaClass`` falhou:
  ``ClassNotFoundException org.jnius.NativeInvocationHandler`` com
  ``DexPathList[[directory "."]]``. A classe estava no dex; o erro e
  de classloader: o proxy criado na thread de voz nativa faz o
  FindClass do JNI cair no classloader do sistema.

Correcao do TTS: ``org.eternalcart.TtsBridge`` (Java, compilado no
dex) cria o ``TextToSpeech`` e o ``OnInitListener`` em Java, idioma
pt-BR, e o Python so chama metodos estaticos via pyjnius -- mesmo
caminho que ja funcionou no aparelho para PythonActivity e
MediaStore. Nenhum proxy PythonJavaClass neste caminho.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

log = logging.getLogger("eternal_android.tts")

SUCCESS = 0
ERROR = -1
_NOT_INIT = -2147483648


def short_error(exc: BaseException, limit: int = 220) -> str:
    """Erro curto de uma linha: nada de stacktrace repetido no log."""
    text = f"{type(exc).__name__}: {exc}".splitlines()[0].strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "..."
    return text


class AndroidTtsFallback:
    """Fala pelo TtsBridge Java; pronto = onInit SUCCESS em Java."""

    def __init__(
        self,
        autoclass: Optional[Callable] = None,
        init_timeout: float = 8.0,
        on_stage: Optional[Callable[[str], None]] = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._autoclass = autoclass
        self.init_timeout = init_timeout
        self.on_stage = on_stage
        self._sleep = sleep
        self._monotonic = monotonic
        self._bridge: Any = None
        self._activity: Any = None
        self._prewarmed = False
        self._ready = False
        self._stage_once_done: set = set()

    def _stage(self, message: str) -> None:
        if self.on_stage is not None:
            try:
                self.on_stage(message)
            except Exception:
                pass

    def _stage_once(self, key: str, message: str) -> None:
        if key not in self._stage_once_done:
            self._stage_once_done.add(key)
            self._stage(message)

    def _load_autoclass(self):
        if self._autoclass is None:
            from jnius import autoclass  # type: ignore

            self._autoclass = autoclass
        return self._autoclass

    def prewarm(self) -> bool:
        """Resolve classes Java na thread principal/SDL e retem.

        Log 01:23: autoclass("org.eternalcart.TtsBridge") na thread
        de voz nativa caiu no classloader do sistema
        (DexPathList directory ".") e nao achou a classe do dex.
        Aqui, na thread principal, PythonActivity e TtsBridge sao
        resolvidos e o TTS e criado; a thread de voz so chama
        metodos no objeto retido, sem FindClass novo.
        """
        if self._prewarmed and self._bridge is not None:
            return True
        try:
            autoclass = self._load_autoclass()
            activity = autoclass(
                "org.kivy.android.PythonActivity"
            ).mActivity
            bridge = autoclass("org.eternalcart.TtsBridge")
            self._stage_once(
                "criando",
                "TTS Android: ponte Java resolvida na thread principal",
            )
            if not bridge.init(activity):
                raise RuntimeError(
                    f"TtsBridge.init falhou: {bridge.getLastError()}"
                )
            self._activity = activity
            self._bridge = bridge
            self._prewarmed = True
            if getattr(self, "_volume", None) is not None:
                self.set_volume(self._volume)
            if getattr(self, "_rate", None) is not None:
                self.set_rate(int(self._rate * 180))
            return True
        except Exception as exc:
            self._stage_once(
                "prewarm-falhou",
                f"TTS Android: prewarm na thread principal falhou: "
                f"{short_error(exc)}",
            )
            return False

    def _ensure_ready(self) -> Any:
        if self._ready and self._bridge is not None:
            return self._bridge
        if self._bridge is None:
            # Sem prewarm (teste/desktop): caminho antigo. No
            # aparelho o entry sempre faz prewarm na principal.
            autoclass = self._load_autoclass()
            activity = autoclass(
                "org.kivy.android.PythonActivity"
            ).mActivity
            bridge = autoclass("org.eternalcart.TtsBridge")
            self._stage_once(
                "criando", "TTS Android: criando via ponte Java (sem proxy)"
            )
            if not bridge.init(activity):
                raise RuntimeError(
                    f"TtsBridge.init falhou: {bridge.getLastError()}"
                )
            self._activity = activity
            self._bridge = bridge
        bridge = self._bridge
        deadline = self._monotonic() + self.init_timeout
        while not bridge.isReady():
            status = bridge.getInitStatus()
            if status not in (None, SUCCESS, _NOT_INIT):
                raise RuntimeError(
                    f"TextToSpeech onInit status={status}: "
                    f"{bridge.getLastError()}"
                )
            if self._monotonic() >= deadline:
                raise TimeoutError(
                    "TextToSpeech nao ficou pronto em "
                    f"{self.init_timeout:.0f}s "
                    f"(status={bridge.getInitStatus()}, "
                    f"erro={bridge.getLastError()})"
                )
            self._sleep(0.05)
        self._bridge = bridge
        self._ready = True
        self._stage(
            "TTS Android: pronto "
            f"(idioma pt-BR resultado {bridge.getLanguageResult()})"
        )
        return bridge

    def speak(self, text: str, interrupt: bool = False) -> None:
        bridge = self._ensure_ready()
        result = bridge.speak(text, bool(interrupt))
        if result == ERROR:
            raise RuntimeError(
                f"TtsBridge.speak retornou ERROR: {bridge.getLastError()}"
            )
        self._stage(
            f"TTS Android: fala aceita ({len(text)} caracteres, "
            f"{'flush' if interrupt else 'fila'}, resultado {result})"
        )

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, float(volume)))
        if self._bridge is not None:
            try:
                self._bridge.setVolume(float(self._volume))
            except Exception:
                pass

    def set_rate(self, rate: int) -> None:
        # 180 palavras/min = velocidade normal (1.0) do TTS.
        self._rate = max(0.5, min(2.0, float(rate) / 180.0))
        if self._bridge is not None:
            try:
                self._bridge.setSpeechRate(float(self._rate))
            except Exception:
                pass

    def stop(self) -> None:
        if self._bridge is not None:
            self._bridge.stop()

    __call__ = speak
