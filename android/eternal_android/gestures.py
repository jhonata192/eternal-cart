"""Reconhecimento de gestos de toque, puro e testável sem aparelho.

Definição do Juan para o Android (paisagem): um dedo deslizando para
esquerda/direita navega nos menus, dois toques entram, arrastar para
baixo volta e um toque na tela acelera na corrida.

Este módulo não importa pygame nem Android: recebe eventos de toque
já normalizados (x, y em pixels, tempo em segundos) e devolve gestos.
Quem liga isso ao SDL/pygame é a camada de entrada do Android.

Pendente de teste com TalkBack ligado: o leitor de tela pode capturar
deslize e toque duplo antes do jogo. Isso precisa ser validado no
aparelho desde o primeiro protótipo; aqui só fica a lógica pura.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Gesture(Enum):
    TAP = "tap"
    DOUBLE_TAP = "double_tap"
    SWIPE_LEFT = "swipe_left"
    SWIPE_RIGHT = "swipe_right"
    SWIPE_DOWN = "swipe_down"
    TOUCH_DOWN = "touch_down"
    TOUCH_UP = "touch_up"


@dataclass(frozen=True)
class TouchEvent:
    """Evento de toque normalizado. phase: 'down', 'move' ou 'up'."""

    phase: str
    x: float
    y: float
    time: float
    finger_id: int = 0


@dataclass
class GestureConfig:
    swipe_min_distance: float = 48.0
    swipe_down_min_distance: float = 64.0
    tap_max_distance: float = 24.0
    tap_max_duration: float = 0.30
    double_tap_window: float = 0.35
    double_tap_max_distance: float = 64.0


class GestureRecognizer:
    """Transforma uma sequência de toques de um dedo em gestos.

    Só o primeiro dedo conta (finger_id do primeiro 'down'); toques de
    outros dedos são ignorados até o primeiro soltar. Isso evita que
    segurar o celular com a outra mão vire comando.
    """

    def __init__(self, config: Optional[GestureConfig] = None) -> None:
        self.config = config or GestureConfig()
        self._active_finger: Optional[int] = None
        self._start: Optional[TouchEvent] = None
        self._last_tap: Optional[TouchEvent] = None

    @property
    def touching(self) -> bool:
        return self._active_finger is not None

    def feed(self, event: TouchEvent) -> Optional[Gesture]:
        if event.phase == "down":
            if self._active_finger is not None:
                return None
            self._active_finger = event.finger_id
            self._start = event
            return Gesture.TOUCH_DOWN
        if self._active_finger is None or event.finger_id != self._active_finger:
            return None
        if event.phase == "move":
            return None
        if event.phase != "up" or self._start is None:
            return None
        start = self._start
        self._active_finger = None
        self._start = None
        return self._classify(start, event)

    def _classify(self, start: TouchEvent, end: TouchEvent) -> Gesture:
        cfg = self.config
        dx = end.x - start.x
        dy = end.y - start.y
        duration = end.time - start.time
        if dy >= cfg.swipe_down_min_distance and dy > abs(dx) * 1.5:
            self._last_tap = None
            return Gesture.SWIPE_DOWN
        if abs(dx) >= cfg.swipe_min_distance and abs(dx) > abs(dy) * 1.5:
            self._last_tap = None
            return Gesture.SWIPE_RIGHT if dx > 0 else Gesture.SWIPE_LEFT
        if (
            abs(dx) <= cfg.tap_max_distance
            and abs(dy) <= cfg.tap_max_distance
            and duration <= cfg.tap_max_duration
        ):
            last = self._last_tap
            self._last_tap = end
            if (
                last is not None
                and end.time - last.time <= cfg.double_tap_window
                and abs(end.x - last.x) <= cfg.double_tap_max_distance
                and abs(end.y - last.y) <= cfg.double_tap_max_distance
            ):
                self._last_tap = None
                return Gesture.DOUBLE_TAP
            return Gesture.TAP
        self._last_tap = None
        return Gesture.TOUCH_UP
