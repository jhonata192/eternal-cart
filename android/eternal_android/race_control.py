"""Controle de corrida por toque e inclinação, puro e testável.

Definição do Juan: um toque na tela acelera e virar o celular para um
lado e para o outro muda a direção do carro, como um volante.

Correções da avaliação da PR #2 atendidas aqui:

- suavização da direção por tempo decorrido (constante de tempo em
  segundos), não por chamada: 30 fps e 120 fps respondem igual;
- volta de ângulo ±180°: calibrar em 179° e inclinar para -179° é
  delta de +2°, não de -358°;
- paisagem reversa (celular virado para o outro lado) inverte o sinal
  de forma explícita e configurável;
- NaN/inf de sensor e configuração inválida são rejeitados/ignorados
  sem travar a direção;
- cancelamento de toque desliga aceleração e freio na hora.

Propostas de controle ainda NÃO decididas pelo Juan/Jhonata, só como
padrão configurável aguardando decisão e teste no aparelho:

- acelerar segurando o dedo ('hold', padrão provisório) ou toque
  único que liga/desliga ('toggle');
- freio/ré: segurar o segundo dedo na tela;
- item/poder: deslizar para cima;
- pausa: deslizar para baixo;
- status falado (posição/volta/velocidade): toque duplo;
- drift: direção no teto (|steering| >= drift_threshold) acelerando.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .gestures import Gesture


def wrap_degrees(delta: float) -> float:
    """Normaliza um delta de ângulo para (-180, 180]."""
    wrapped = (delta + 180.0) % 360.0 - 180.0
    return 180.0 if wrapped == -180.0 else wrapped


@dataclass(frozen=True)
class RaceControlConfig:
    accelerate_mode: str = "hold"  # 'hold' ou 'toggle' (pendente)
    tilt_deadzone_degrees: float = 4.0
    tilt_max_degrees: float = 28.0
    # Constante de tempo da suavização: em ~tau segundos a direção
    # percorre ~63% do caminho até o alvo, em qualquer taxa de quadros.
    tilt_smoothing_tau: float = 0.12
    # 'landscape' (padrão) ou 'reverse_landscape' (celular virado).
    # So use 'reverse_landscape' com fonte cujo roll diminui ao
    # inclinar para a direita na paisagem reversa:
    # PlyerAccelerometer.read_roll ja devolve o angulo no
    # referencial da tela (delta positivo = inclinar para a
    # direita nas duas paisagens), entao combinar os dois
    # inverteria a direcao justamente na paisagem reversa.
    orientation: str = "landscape"
    drift_threshold: float = 0.85

    def __post_init__(self) -> None:
        if self.accelerate_mode not in ("hold", "toggle"):
            raise ValueError("accelerate_mode deve ser 'hold' ou 'toggle'")
        if self.orientation not in ("landscape", "reverse_landscape"):
            raise ValueError(
                "orientation deve ser 'landscape' ou 'reverse_landscape'"
            )
        for name in (
            "tilt_deadzone_degrees",
            "tilt_max_degrees",
            "tilt_smoothing_tau",
            "drift_threshold",
        ):
            value = getattr(self, name)
            if not math.isfinite(value):
                raise ValueError(f"{name} deve ser finito: {value!r}")
        if self.tilt_deadzone_degrees < 0:
            raise ValueError("tilt_deadzone_degrees não pode ser negativo")
        if self.tilt_max_degrees <= self.tilt_deadzone_degrees:
            raise ValueError(
                "tilt_max_degrees deve ser maior que a zona morta"
            )
        if self.tilt_smoothing_tau <= 0:
            raise ValueError("tilt_smoothing_tau deve ser positivo")
        if not 0 < self.drift_threshold <= 1:
            raise ValueError("drift_threshold deve estar em (0, 1]")


class RaceController:
    def __init__(self, config: Optional[RaceControlConfig] = None) -> None:
        self.config = config or RaceControlConfig()
        self.accelerating = False
        self.braking = False
        self.paused = False
        self._tilt_steering = 0.0
        self._fallback_steer = 0.0  # deslize/arrasto sem sensor
        self.fallback_steer_until = 0.0
        self.invalid_tilt_samples = 0
        self._neutral_roll = 0.0
        self._item_requested = False
        self._status_requested = False

    @property
    def steering(self) -> float:
        """Direcao total -1..1: inclinacao + reserva por toque."""
        return max(-1.0, min(1.0,
                             self._tilt_steering + self._fallback_steer))

    @steering.setter
    def steering(self, value: float) -> None:
        self._tilt_steering = max(-1.0, min(1.0, float(value)))

    def set_fallback_steer(self, value: float, now: float = 0.0,
                           hold_seconds: float = 1.2) -> None:
        """Direcao por deslize/arrasto (sensor indisponivel).

        ``hold_seconds=None`` segura enquanto o dedo arrastado
        estiver na tela (quem chama limpa ao soltar); numero segura
        por esse tempo a partir de ``now`` -- o relogio de quem
        chama, nunca um zero fixo, senao o prazo ja nasce vencido
        no meio da corrida e a direcao some na hora.
        """
        if math.isfinite(value):
            self._fallback_steer = max(-1.0, min(1.0, float(value)))
            self.fallback_steer_until = (
                math.inf if hold_seconds is None
                else now + hold_seconds)

    def clear_fallback_steer(self) -> None:
        self._fallback_steer = 0.0
        self.fallback_steer_until = 0.0

    @property
    def fallback_steering(self) -> float:
        return self._fallback_steer

    def update_fallback(self, now: float, dt: float) -> None:
        if now >= self.fallback_steer_until and self._fallback_steer:
            decay = max(0.0, 1.0 - dt * 3.0)
            self._fallback_steer *= decay
            if abs(self._fallback_steer) < 0.02:
                self._fallback_steer = 0.0

    # -- gestos ------------------------------------------------------

    def handle_gesture(self, gesture: Gesture,
                       now: float = 0.0) -> None:
        if gesture is Gesture.CANCELLED:
            # Sistema tomou o toque: nada pode ficar ligado sem dedo.
            self.accelerating = False
            self.braking = False
            self.clear_fallback_steer()
            return
        if gesture is Gesture.SECOND_TOUCH_DOWN:
            self.braking = True
            return
        if gesture is Gesture.SECOND_TOUCH_UP:
            self.braking = False
            return
        if gesture is Gesture.SWIPE_UP:
            self._item_requested = True
            self._release_accelerate()
            self.clear_fallback_steer()
            return
        if gesture is Gesture.SWIPE_DOWN:
            self.paused = not self.paused
            self._release_accelerate()
            self.clear_fallback_steer()
            return
        if gesture is Gesture.DOUBLE_TAP:
            self._status_requested = True
            self._release_accelerate()
            self.clear_fallback_steer()
            return
        if gesture is Gesture.SWIPE_LEFT:
            self.set_fallback_steer(-1.0, now=now)
        elif gesture is Gesture.SWIPE_RIGHT:
            self.set_fallback_steer(1.0, now=now)
        elif gesture in (Gesture.TOUCH_UP, Gesture.TAP):
            # Soltou sem deslizar: direcao de arrasto nao fica presa.
            # (Deslize esquerda/direita mantem o prazo proprio para
            # dar tempo de segurar de novo e acelerar virando.)
            self.clear_fallback_steer()
        if self.config.accelerate_mode == "hold":
            if gesture is Gesture.TOUCH_DOWN:
                self.accelerating = True
            elif gesture in (
                Gesture.TOUCH_UP,
                Gesture.TAP,
                Gesture.SWIPE_LEFT,
                Gesture.SWIPE_RIGHT,
            ):
                self.accelerating = False
        else:  # toggle
            if gesture is Gesture.TAP:
                self.accelerating = not self.accelerating

    def _release_accelerate(self) -> None:
        if self.config.accelerate_mode == "hold":
            self.accelerating = False
        self.braking = False

    def consume_item_request(self) -> bool:
        requested, self._item_requested = self._item_requested, False
        return requested

    def consume_status_request(self) -> bool:
        requested, self._status_requested = self._status_requested, False
        return requested

    @property
    def drifting(self) -> bool:
        return (
            self.accelerating
            and not self.braking
            and abs(self.steering) >= self.config.drift_threshold
        )

    # -- inclinação --------------------------------------------------

    def calibrate(self, roll_degrees: float) -> bool:
        """Fixa a posição neutra do celular (início da corrida)."""
        if not math.isfinite(roll_degrees):
            self.invalid_tilt_samples += 1
            return False
        self._neutral_roll = wrap_degrees(roll_degrees)
        self._tilt_steering = 0.0
        return True

    def update_tilt(self, roll_degrees: float, dt: float = 1.0 / 60.0) -> float:
        """Inclinação lateral -> direção -1..1, suavizada por tempo.

        ``dt`` é o tempo desde a última amostra, em segundos. Amostra
        não finita é ignorada (mantém a direção) e contada; dt
        inválido não move a direção.
        """
        if not math.isfinite(roll_degrees):
            self.invalid_tilt_samples += 1
            return self.steering
        if not math.isfinite(dt) or dt <= 0:
            return self.steering
        cfg = self.config
        delta = wrap_degrees(roll_degrees - self._neutral_roll)
        if cfg.orientation == "reverse_landscape":
            delta = -delta
        if abs(delta) <= cfg.tilt_deadzone_degrees:
            target = 0.0
        else:
            span = cfg.tilt_max_degrees - cfg.tilt_deadzone_degrees
            magnitude = (abs(delta) - cfg.tilt_deadzone_degrees) / span
            target = max(-1.0, min(1.0, magnitude)) * (
                1.0 if delta > 0 else -1.0
            )
        alpha = 1.0 - math.exp(-dt / cfg.tilt_smoothing_tau)
        self._tilt_steering += (target - self._tilt_steering) * alpha
        if abs(self._tilt_steering) < 0.001:
            self._tilt_steering = 0.0
        return self.steering

    def snapshot(self) -> dict:
        return {
            "accelerating": self.accelerating,
            "braking": self.braking,
            "paused": self.paused,
            "drifting": self.drifting,
            "steering": self.steering,
        }
