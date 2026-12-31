"""Reconhecimento de gestos de toque, puro e testável sem aparelho.

Definição do Juan para o Android (paisagem): um dedo deslizando para
esquerda/direita navega nos menus, dois toques entram, arrastar para
baixo volta e um toque na tela acelera na corrida.

Correções da avaliação da PR #2 atendidas aqui:

- limiares em dp (density-independent pixels), convertidos para pixels
  pela densidade real da tela -- pixel cru muda de significado entre
  aparelhos;
- duração máxima do deslize: arrastar devagar explorando a tela não
  vira comando;
- cancelamento de toque (``cancel``: o sistema/TalkBack tomou o toque,
  chamada entrou, gesto do sistema) encerra o reconhecedor e devolve
  ``CANCELLED``, para a aceleração nunca ficar ligada sem dedo;
- segundo dedo tem eventos próprios (freio proposto na corrida), sem
  quebrar o gesto do primeiro;
- coordenadas/tempos não finitos (NaN/inf) são ignorados, nunca
  classificam gesto.

Estratégia TalkBack (documentada em android/README.md): com o TalkBack
ligado, deslize e toque duplo são gestos do próprio TalkBack e podem
nunca chegar ao jogo -- o Android não oferece ao app um modo de toque
direto que contorne o leitor. Por isso o jogo usa gestos próprios com
o TalkBack suspenso durante o jogo e fala por conta própria via Prism
(TTS do Android quando o TalkBack está suspenso). Este módulo só
recebe os toques que o SDL entregar; a prova disso é no aparelho, com
TalkBack ligado e suspenso.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Gesture(Enum):
    TAP = "tap"
    DOUBLE_TAP = "double_tap"
    SWIPE_LEFT = "swipe_left"
    SWIPE_RIGHT = "swipe_right"
    SWIPE_DOWN = "swipe_down"
    SWIPE_UP = "swipe_up"
    TOUCH_DOWN = "touch_down"
    TOUCH_UP = "touch_up"
    CANCELLED = "cancelled"
    SECOND_TOUCH_DOWN = "second_touch_down"
    SECOND_TOUCH_UP = "second_touch_up"


@dataclass(frozen=True)
class TouchEvent:
    """Evento de toque normalizado.

    phase: 'down', 'move', 'up' ou 'cancel'. x/y em pixels da tela,
    time em segundos (relógio monotônico de quem alimenta).
    """

    phase: str
    x: float
    y: float
    time: float
    finger_id: int = 0
    # 'finger' (FINGERDOWN do SDL) ou 'mouse' (emulacao de mouse que
    # o SDL Android gera JUNTO com o dedo): sem distinguir, o mesmo
    # toque vira dedo principal + segundo dedo = freio ligado junto
    # com a aceleracao, e segurar na tela nao acelera (29/12).
    source: str = ""

    def is_finite(self) -> bool:
        return all(math.isfinite(v) for v in (self.x, self.y, self.time))


@dataclass(frozen=True)
class GestureConfig:
    """Limiares em dp; ``density`` é pixels por dp do aparelho.

    density=1.0 é a referência (160 dpi). Num aparelho de 420 dpi,
    density=2.625 e um deslize de 48 dp são 126 px -- o mesmo gesto
    físico em qualquer tela.
    """

    density: float = 1.0
    swipe_min_dp: float = 36.0
    swipe_down_min_dp: float = 48.0
    tap_max_dp: float = 56.0
    double_tap_max_dp: float = 180.0
    tap_max_duration: float = 0.45
    swipe_max_duration: float = 0.90
    double_tap_window: float = 0.65

    def __post_init__(self) -> None:
        for name in (
            "density",
            "swipe_min_dp",
            "swipe_down_min_dp",
            "tap_max_dp",
            "double_tap_max_dp",
            "tap_max_duration",
            "swipe_max_duration",
            "double_tap_window",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} deve ser finito e positivo: {value!r}")

    @classmethod
    def from_dpi(cls, dpi: float, **kwargs) -> "GestureConfig":
        """Config a partir do dpi real (160 dpi = density 1.0)."""
        if not math.isfinite(dpi) or dpi <= 0:
            raise ValueError(f"dpi inválido: {dpi!r}")
        return cls(density=dpi / 160.0, **kwargs)

    def px(self, dp: float) -> float:
        return dp * self.density


class GestureRecognizer:
    """Transforma toques em gestos, com cancelamento seguro.

    O primeiro dedo é o principal (menus/acelerar). Um segundo dedo
    gera SECOND_TOUCH_DOWN/UP (freio proposto) sem cancelar o
    primeiro. Dedos além do segundo são ignorados. ``cancel`` de
    qualquer dedo ativo limpa tudo e devolve CANCELLED uma única vez.
    """

    def __init__(self, config: Optional[GestureConfig] = None) -> None:
        self.config = config or GestureConfig()
        self._primary: Optional[TouchEvent] = None
        self._secondary: Optional[TouchEvent] = None
        self._last_tap: Optional[TouchEvent] = None
        # Duplicatas sinteticas (mouse emulado do mesmo dedo),
        # chaveadas por (source, finger_id): so finger_id colide
        # entre o mouse (0) e um dedo de verdade com id 0.
        self._ignored: set = set()
        self._swipe_emitted = False
        self.early_swipe = True

    @property
    def touching(self) -> bool:
        return self._primary is not None

    @property
    def second_touching(self) -> bool:
        return self._secondary is not None

    @property
    def primary_touch(self) -> Optional[TouchEvent]:
        """Toque principal ativo (para arrasto dirigir na corrida)."""
        return self._primary

    def reset(self) -> None:
        self._primary = None
        self._secondary = None
        self._last_tap = None
        self._ignored = set()
        self._swipe_emitted = False

    @staticmethod
    def _key(event: TouchEvent):
        return (event.source, event.finger_id)

    @staticmethod
    def _same_touch(event: TouchEvent, active: TouchEvent) -> bool:
        if event.finger_id != active.finger_id:
            return False
        return (not event.source or not active.source
                or event.source == active.source)

    def _is_synthetic_duplicate(self, event: TouchEvent,
                                  active: TouchEvent) -> bool:
        """Mesmo toque fisico entregue duas vezes (dedo + mouse).

        O SDL no Android entrega FINGERDOWN e MOUSEBUTTONDOWN quase
        juntos e no mesmo ponto. Isso NAO e segundo dedo -- tratar
        como segundo ligava o freio junto com o acelerador e, como
        o freio tem precedencia na fisica, segurar na tela nao
        acelerava (relato do Juan, 29/12). Com source conhecido dos
        dois lados, so fonte diferente e duplicata: segundo dedo de
        verdade, mesmo perto e rapido, continua sendo freio. Sem
        source (chamadas antigas), vale a heuristica do id 0.
        """
        near = (abs(event.x - active.x) <= self.config.px(48.0)
                and abs(event.y - active.y) <= self.config.px(48.0))
        simultaneous = abs(event.time - active.time) <= 0.12
        if not (near and simultaneous):
            return False
        if event.source and active.source:
            return event.source != active.source
        return event.finger_id == 0 or active.finger_id == 0

    def feed(self, event: TouchEvent) -> Optional[Gesture]:
        if not event.is_finite():
            return None
        if event.phase == "cancel":
            if self._primary is None and self._secondary is None:
                return None
            self.reset()
            return Gesture.CANCELLED
        if event.phase == "down":
            if self._primary is None:
                # Down depois de tudo solto nao e duplicata do toque
                # anterior, mesmo reusando (source, id): se o up da
                # duplicata se perdeu, ele nao pode comer o up deste
                # toque novo (toque duplo / acelerar travado).
                self._ignored.discard(self._key(event))
                self._primary = event
                self._swipe_emitted = False
                return Gesture.TOUCH_DOWN
            if self._key(event) in self._ignored:
                return None
            # Duplicata sintetica do primeiro OU do segundo dedo:
            # sem checar o segundo, o mouse emulado dele soltava o
            # toque principal (id 0) com o dedo ainda na tela.
            for active in (self._primary, self._secondary):
                if active is not None and self._is_synthetic_duplicate(
                        event, active):
                    self._ignored.add(self._key(event))
                    return None
            if (
                self._secondary is None
                and self._key(event) != self._key(self._primary)
            ):
                self._secondary = event
                return Gesture.SECOND_TOUCH_DOWN
            return None
        if event.phase == "move":
            if (self.early_swipe and self._primary is not None and not self._swipe_emitted
                    and self._same_touch(event, self._primary)):
                gesture = self._classify_swipe(self._primary, event)
                if gesture is not None:
                    self._swipe_emitted = True
                    self._last_tap = None
                    return gesture
            return None
        if event.phase != "up":
            return None
        if self._key(event) in self._ignored:
            self._ignored.discard(self._key(event))
            return None
        if (
            self._secondary is not None
            and self._same_touch(event, self._secondary)
        ):
            self._secondary = None
            return Gesture.SECOND_TOUCH_UP
        if self._primary is None or not self._same_touch(
                event, self._primary):
            return None
        start = self._primary
        emitted = self._swipe_emitted
        self._swipe_emitted = False
        self._primary = None
        # Soltar o dedo principal também encerra o secundário: sem
        # isso um SECOND_TOUCH_UP perdido travaria o freio proposto.
        self._secondary = None
        if emitted:
            return Gesture.TOUCH_UP
        return self._classify(start, event)

    def _classify_swipe(self, start: TouchEvent, end: TouchEvent):
        cfg = self.config
        dx = end.x - start.x
        dy = end.y - start.y
        duration = end.time - start.time
        if duration < 0 or duration > cfg.swipe_max_duration:
            return None
        if dy >= cfg.px(cfg.swipe_down_min_dp) and dy > abs(dx) * 1.2:
            return Gesture.SWIPE_DOWN
        if -dy >= cfg.px(cfg.swipe_down_min_dp) and -dy > abs(dx) * 1.2:
            return Gesture.SWIPE_UP
        if abs(dx) >= cfg.px(cfg.swipe_min_dp) and abs(dx) > abs(dy) * 1.2:
            return Gesture.SWIPE_RIGHT if dx > 0 else Gesture.SWIPE_LEFT
        return None

    def _classify(self, start: TouchEvent, end: TouchEvent) -> Gesture:
        cfg = self.config
        dx = end.x - start.x
        dy = end.y - start.y
        duration = end.time - start.time
        if duration < 0:
            self._last_tap = None
            return Gesture.TOUCH_UP
        swipe_in_time = duration <= cfg.swipe_max_duration
        if (
            swipe_in_time
            and dy >= cfg.px(cfg.swipe_down_min_dp)
            and dy > abs(dx) * 1.5
        ):
            self._last_tap = None
            return Gesture.SWIPE_DOWN
        if (
            swipe_in_time
            and -dy >= cfg.px(cfg.swipe_down_min_dp)
            and -dy > abs(dx) * 1.5
        ):
            self._last_tap = None
            return Gesture.SWIPE_UP
        if (
            swipe_in_time
            and abs(dx) >= cfg.px(cfg.swipe_min_dp)
            and abs(dx) > abs(dy) * 1.5
        ):
            self._last_tap = None
            return Gesture.SWIPE_RIGHT if dx > 0 else Gesture.SWIPE_LEFT
        if (
            abs(dx) <= cfg.px(cfg.tap_max_dp)
            and abs(dy) <= cfg.px(cfg.tap_max_dp)
            and duration <= cfg.tap_max_duration
        ):
            last = self._last_tap
            self._last_tap = end
            if (
                last is not None
                and 0 <= end.time - last.time <= cfg.double_tap_window
                and abs(end.x - last.x) <= cfg.px(cfg.double_tap_max_dp)
                and abs(end.y - last.y) <= cfg.px(cfg.double_tap_max_dp)
            ):
                self._last_tap = None
                return Gesture.DOUBLE_TAP
            return Gesture.TAP
        self._last_tap = None
        return Gesture.TOUCH_UP
