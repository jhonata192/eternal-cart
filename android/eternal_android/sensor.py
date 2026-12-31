"""Sensor de inclinação do Android (acelerômetro real).

Integração real: ponte Java própria (SensorBridge, listener no Java
e valores estáticos lidos na thread principal), com
``plyer.accelerometer`` de reserva, porque o pygame/SDL2 não expõe o
acelerômetro do celular como sensor. Sem sensor de verdade não há
direção por inclinação: enable()/read_roll() falham explícito em
``last_error`` e quem chama fala o fallback por deslize -- nunca
direção inventada nem falha silenciosa (virar o celular e nada
acontecer, sem aviso, foi o relato do Juan em 29/12).

Eixos: o acelerômetro Android mede nos eixos NATURAIS do aparelho
(x para a direita do retrato, y para o topo, z saindo da tela),
independentemente da rotação da tela. ``roll_from_acceleration``
converte para o referencial da TELA usando a rotação do display
(Surface.ROTATION_*: 0 retrato, 1 paisagem, 2 retrato reverso,
3 paisagem reversa): o ângulo devolvido é ~0 com a tela nivelada e
o delta é positivo inclinando para a direita (sentido horário
visto pelo jogador) e negativo para a esquerda, nas duas
paisagens. Sem essa conversão, uma das paisagens dirigia invertida
ou o neutro caía a 180 graus da calibração. A calibração do
RaceController fixa o neutro real de quem segura; sensibilidade e
zona morta vêm das configurações.

A lógica pura é testável sem aparelho; a leitura de verdade só se
prova no aparelho, com o celular na mão nas duas paisagens.
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any, Callable, Optional, Tuple

log = logging.getLogger("eternal_android.sensor")

# Surface.ROTATION_90: paisagem comum, padrão do app.
ROTATION_LANDSCAPE = 1
ROTATION_REVERSE_LANDSCAPE = 3


def roll_from_acceleration(
    ax: float, ay: float, az: float,
    rotation: int = ROTATION_LANDSCAPE,
) -> Optional[float]:
    """Ângulo de direção (graus) no referencial da tela.

    Componentes da aceleração (em repouso, aponta para cima) nos
    eixos da tela -- direita ``r`` e cima ``u`` -- por rotação:
    retrato r=ax,u=ay; paisagem r=-ay,u=ax; retrato reverso
    r=-ax,u=-ay; paisagem reversa r=ay,u=-ax. Inclinando para a
    direita de theta, r=-g.sen(theta) e u=g.cos(theta), logo
    atan2(-r, u) = theta nas quatro rotações.

    Retorna None para vetor não finito ou quase sem gravidade no
    plano da tela (queda livre / sensor sem leitura), nunca um
    ângulo inventado.
    """
    if not all(math.isfinite(v) for v in (ax, ay, az)):
        return None
    if math.hypot(ax, ay) < 1.0:  # sem gravidade no plano: sem direção
        return None
    if rotation == 0:
        right, up = ax, ay
    elif rotation == 2:
        right, up = -ax, -ay
    elif rotation == ROTATION_REVERSE_LANDSCAPE:
        right, up = ay, -ax
    else:  # paisagem (1) e qualquer valor inesperado: padrão do app
        right, up = -ay, ax
    return math.degrees(math.atan2(-right, up))


class PlyerAccelerometer:
    """Acelerômetro: ponte Java própria primeiro, plyer de reserva.

    A ponte Java (SensorBridge) mantem o listener no Java e o
    Python le valores estaticos na thread principal -- sem proxy
    PythonJavaClass, que ja falhou por classloader neste app.
    Falha sempre explicita em ``last_error``, nunca silenciosa:
    enable() retorna False e quem chama fala o fallback.
    """

    # Valor identico por mais que isto = listener morreu e o ultimo
    # valor ficou congelado (acelerometro vivo tem ruido, nunca
    # repete o trio exato por segundos): vira sem leitura, para o
    # fallback falado entrar em vez de direcao presa no ultimo giro.
    STALE_SECONDS = 2.5

    def __init__(self, accelerometer: Any = None,
                 bridge: Any = None, activity: Any = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._accelerometer = accelerometer  # injetável para teste
        self._bridge = bridge
        self._activity = activity
        self._clock = clock
        self._using_bridge = False
        self.enabled = False
        self.last_error: Optional[str] = None
        self.rotation: Optional[int] = None
        self.backend_name = ""
        self._last_values: Optional[Tuple[float, float, float]] = None
        self._last_change_at = 0.0
        self._reads_since_rotation = 0
        self._logged_error: Optional[str] = None

    def _load(self) -> Any:
        if self._accelerometer is None:
            from plyer import accelerometer  # type: ignore

            self._accelerometer = accelerometer
        return self._accelerometer

    def _load_bridge(self):
        if self._bridge is None:
            from jnius import autoclass  # type: ignore

            self._bridge = autoclass("org.eternalcart.SensorBridge")
            if self._activity is None:
                self._activity = autoclass(
                    "org.kivy.android.PythonActivity").mActivity
        return self._bridge

    def _refresh_rotation(self) -> None:
        """Rotacao atual da tela via ponte (1=paisagem, 3=reversa)."""
        try:
            bridge = self._load_bridge()
            rotation = int(bridge.rotation(self._activity))
        except Exception:
            return
        if rotation != self.rotation:
            if self.rotation is not None:
                log.info("sensor: rotacao da tela %s -> %s",
                         self.rotation, rotation)
            self.rotation = rotation

    def _note_error(self, message: str) -> None:
        self.last_error = message
        if message != self._logged_error:  # log sem spam por frame
            self._logged_error = message
            log.warning("sensor de inclinacao: %s", message)

    def enable(self) -> bool:
        self._last_values = None
        self._logged_error = None
        # Ponte Java primeiro (listener no Java, sem proxy Python).
        if self._accelerometer is None:
            try:
                bridge = self._load_bridge()
                if bridge.start(self._activity):
                    self._using_bridge = True
                    self.enabled = True
                    self.backend_name = "SensorBridge Java"
                    self.last_error = None
                    self._refresh_rotation()
                    log.info("sensor de inclinacao ligado "
                             "(SensorBridge Java, rotacao %s)",
                             self.rotation)
                    return True
                self.last_error = str(bridge.lastError() or
                                      "SensorBridge recusou")
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
            log.error("SensorBridge não ligou: %s; tentando plyer",
                      self.last_error)
        try:
            self._load().enable()
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.error("acelerômetro plyer não ligou: %s", self.last_error)
            self.enabled = False
            return False
        self.enabled = True
        self.backend_name = "plyer"
        # Plyer nao expoe a rotacao; a ponte Java expoe mesmo sem
        # ser a fonte dos valores. Sem rotacao, assume paisagem.
        if self._accelerometer is None or self._bridge is not None:
            self._refresh_rotation()
        log.info("sensor de inclinacao ligado (plyer, rotacao %s)",
                 self.rotation)
        return True

    def disable(self) -> None:
        if not self.enabled:
            return
        try:
            if self._using_bridge and self._bridge is not None:
                self._bridge.stop()
            else:
                self._load().disable()
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.warning("acelerômetro não desligou: %s", self.last_error)
        self.enabled = False
        self._using_bridge = False

    def _roll_from_values(
            self, values: Tuple[float, float, float]) -> Optional[float]:
        now = self._clock()
        if values != self._last_values:
            self._last_values = values
            self._last_change_at = now
        elif now - self._last_change_at > self.STALE_SECONDS:
            self._note_error(
                "leitura congelada ha mais de "
                f"{self.STALE_SECONDS:.1f} s (listener parado?)")
            return None
        rotation = (self.rotation if self.rotation is not None
                    else ROTATION_LANDSCAPE)
        return roll_from_acceleration(*values, rotation=rotation)

    def read_roll(self) -> Optional[float]:
        """Ângulo atual ou None (sem leitura válida/congelada)."""
        if not self.enabled:
            return None
        # Rotacao pode mudar no meio da corrida (virar o celular
        # para a outra paisagem): confere ~1x/s, nao a cada frame.
        self._reads_since_rotation += 1
        if self._reads_since_rotation >= 30 and (
                self._using_bridge or self._bridge is not None):
            self._reads_since_rotation = 0
            self._refresh_rotation()
        if self._using_bridge and self._bridge is not None:
            try:
                if not self._bridge.hasValue():
                    return None
                values = (float(self._bridge.getX()),
                          float(self._bridge.getY()),
                          float(self._bridge.getZ()))
            except Exception as exc:
                self._note_error(f"{type(exc).__name__}: {exc}")
                return None
            return self._roll_from_values(values)
        try:
            raw = self._load().acceleration
        except Exception as exc:
            self._note_error(f"{type(exc).__name__}: {exc}")
            return None
        if not raw or len(raw) != 3 or any(v is None for v in raw):
            return None
        return self._roll_from_values(
            (float(raw[0]), float(raw[1]), float(raw[2])))
