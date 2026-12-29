"""Controle de corrida por toque e inclinação, puro e testável.

Definição do Juan: um toque na tela acelera e virar o celular para um
lado e para o outro muda a direção do carro, como um volante.

Pendências NÃO decididas pelo Juan/Jhonata, aqui só como configuração:
- acelerar segurando o dedo ('hold', padrão provisório) ou toque
  único que liga/desliga a aceleração ('toggle');
- gesto de freio/ré, item/poder e pausa (ainda sem gesto);
- sensibilidade, zona morta e calibração da inclinação.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .gestures import Gesture


@dataclass
class RaceControlConfig:
    accelerate_mode: str = "hold"  # 'hold' ou 'toggle' (pendente)
    tilt_deadzone_degrees: float = 4.0
    tilt_max_degrees: float = 28.0
    tilt_smoothing: float = 0.35  # 0..1, maior = responde mais rápido


class RaceController:
    def __init__(self, config: Optional[RaceControlConfig] = None) -> None:
        self.config = config or RaceControlConfig()
        if self.config.accelerate_mode not in ("hold", "toggle"):
            raise ValueError("accelerate_mode deve ser 'hold' ou 'toggle'")
        self.accelerating = False
        self.steering = 0.0  # -1 esquerda .. 1 direita
        self._neutral_roll = 0.0

    def handle_gesture(self, gesture: Gesture) -> None:
        if self.config.accelerate_mode == "hold":
            if gesture is Gesture.TOUCH_DOWN:
                self.accelerating = True
            elif gesture in (
                Gesture.TOUCH_UP,
                Gesture.TAP,
                Gesture.DOUBLE_TAP,
                Gesture.SWIPE_LEFT,
                Gesture.SWIPE_RIGHT,
                Gesture.SWIPE_DOWN,
            ):
                # Qualquer gesto de soltar o dedo para de acelerar.
                self.accelerating = False
        else:  # toggle
            if gesture is Gesture.TAP:
                self.accelerating = not self.accelerating

    def calibrate(self, roll_degrees: float) -> None:
        """Fixa a posição neutra do celular (início da corrida)."""
        self._neutral_roll = roll_degrees
        self.steering = 0.0

    def update_tilt(self, roll_degrees: float) -> float:
        """Converte inclinação lateral em direção -1..1 com zona morta."""
        cfg = self.config
        delta = roll_degrees - self._neutral_roll
        if abs(delta) <= cfg.tilt_deadzone_degrees:
            target = 0.0
        else:
            span = max(cfg.tilt_max_degrees - cfg.tilt_deadzone_degrees, 1.0)
            magnitude = (abs(delta) - cfg.tilt_deadzone_degrees) / span
            target = max(-1.0, min(1.0, magnitude)) * (1.0 if delta > 0 else -1.0)
        alpha = max(0.0, min(1.0, cfg.tilt_smoothing))
        self.steering += (target - self.steering) * alpha
        if abs(self.steering) < 0.001:
            self.steering = 0.0
        return self.steering

    def snapshot(self) -> dict:
        return {
            "accelerating": self.accelerating,
            "steering": self.steering,
        }
