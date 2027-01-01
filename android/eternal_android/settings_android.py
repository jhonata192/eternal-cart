"""Configurações Android persistentes, com volumes separados.

Reaproveita ``kart_acessivel.config.Settings`` quando ele importa
(voltas, dificuldade, servidor, nome, acessibilidade, voz/efeitos) e
acrescenta o que o Android precisa e o desktop não separava:
volume da música, volume dos sons da corrida, sensibilidade e zona
morta da inclinação. Issue #4: efeitos, corrida, música e fala com
controles separados, anunciando o valor e persistindo entre sessões.

O arquivo fica na pasta do app (home do processo no Android), nunca
em Documentos: Documentos é para o log que o jogador consulta.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from typing import Any, Optional


def _clamp(value: Any, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(number):
        return fallback
    return max(low, min(high, number))


@dataclass
class AndroidSettings:
    # Volumes 0..1 separados (issue #4). Padrões moderados: o teste
    # do Juan achou os sons muito altos; nada nasce no teto.
    voice_volume: float = 0.9
    fx_volume: float = 0.6
    guidance_volume: float = 1.0
    music_volume: float = 0.4
    race_volume: float = 0.6
    speech_rate: int = 180
    laps: int = 2
    difficulty: str = "normal"
    # Etapa 5D: veiculo escolhido (carro/moto), salvo entre sessoes
    # como no desktop (config.Settings.vehicle).
    vehicle: str = "carro"
    track_index: int = 0
    player_name: str = "Jogador"
    server_address: str = "127.0.0.1"
    server_port: int = 8765
    accessibility_enabled: Optional[bool] = True
    # Inclinação: sensibilidade = graus para direção máxima.
    tilt_max_degrees: float = 28.0
    tilt_deadzone_degrees: float = 4.0
    first_race_done: bool = False
    # Opções visuais do desktop (baixa visão), ligadas no render2d.
    ui_scale: float = 1.0
    large_font: bool = False
    high_contrast: bool = False
    reduce_motion: bool = False
    # Melhor tempo por "pista|dificuldade|voltas" (persistência de
    # resultados; o desktop não guarda recorde, o Android anuncia).
    best_times: dict = field(default_factory=dict)
    _path: Optional[str] = field(default=None, repr=False)

    def validate(self) -> "AndroidSettings":
        self.voice_volume = _clamp(self.voice_volume, 0.0, 1.0, 0.9)
        self.fx_volume = _clamp(self.fx_volume, 0.0, 1.0, 0.6)
        self.guidance_volume = _clamp(self.guidance_volume, 0.0, 1.0, 1.0)
        self.music_volume = _clamp(self.music_volume, 0.0, 1.0, 0.4)
        self.race_volume = _clamp(self.race_volume, 0.0, 1.0, 0.6)
        self.speech_rate = int(_clamp(self.speech_rate, 80, 400, 180))
        self.laps = int(_clamp(self.laps, 1, 10, 2))
        if self.difficulty not in ("facil", "normal", "dificil"):
            self.difficulty = "normal"
        # Mesmos aliases de kart_acessivel.vehicles.normalize_vehicle;
        # qualquer lixo degrada para o carro, nunca quebra a corrida.
        self.vehicle = {
            "carro": "carro", "kart": "carro", "car": "carro",
            "moto": "moto", "motocicleta": "moto", "bike": "moto",
            "motorcycle": "moto",
        }.get(str(self.vehicle).strip().lower(), "carro")
        self.track_index = int(_clamp(self.track_index, 0, 99, 0))
        self.player_name = (str(self.player_name).strip() or "Jogador")[:32]
        self.server_address = (str(self.server_address).strip()
                               or "127.0.0.1")[:255]
        self.server_port = int(_clamp(self.server_port, 1, 65535, 8765))
        self.tilt_deadzone_degrees = _clamp(
            self.tilt_deadzone_degrees, 0.0, 15.0, 4.0)
        self.tilt_max_degrees = _clamp(self.tilt_max_degrees, 12.0, 45.0, 28.0)
        if self.tilt_max_degrees <= self.tilt_deadzone_degrees + 5:
            self.tilt_max_degrees = self.tilt_deadzone_degrees + 12.0
        scale = _clamp(self.ui_scale, 1.0, 1.3, 1.0)
        self.ui_scale = min((1.0, 1.15, 1.3),
                            key=lambda option: abs(option - scale))
        self.large_font = bool(self.large_font)
        self.high_contrast = bool(self.high_contrast)
        self.reduce_motion = bool(self.reduce_motion)
        clean_times = {}
        if isinstance(self.best_times, dict):
            for key, value in list(self.best_times.items())[:64]:
                seconds = _clamp(value, 0.0, 86400.0, 0.0)
                if isinstance(key, str) and seconds > 0:
                    clean_times[key[:80]] = seconds
        self.best_times = clean_times
        return self

    def record_best_time(self, track_name: str, difficulty: str,
                         laps: int, seconds: float) -> bool:
        """Guarda o melhor tempo; True se é recorde novo."""
        if not seconds or seconds <= 0:
            return False
        key = f"{track_name}|{difficulty}|{int(laps)}"
        previous = self.best_times.get(key)
        if previous is not None and previous <= seconds:
            return False
        self.best_times[key] = float(seconds)
        self.save()
        return previous is not None

    def best_time(self, track_name: str, difficulty: str,
                  laps: int):
        return self.best_times.get(
            f"{track_name}|{difficulty}|{int(laps)}")

    def to_dict(self) -> dict:
        self.validate()
        return {
            "voice_volume": self.voice_volume,
            "fx_volume": self.fx_volume,
            "guidance_volume": self.guidance_volume,
            "music_volume": self.music_volume,
            "race_volume": self.race_volume,
            "speech_rate": self.speech_rate,
            "laps": self.laps,
            "difficulty": self.difficulty,
            "vehicle": self.vehicle,
            "track_index": self.track_index,
            "player_name": self.player_name,
            "server_address": self.server_address,
            "server_port": self.server_port,
            "accessibility_enabled": self.accessibility_enabled,
            "tilt_max_degrees": self.tilt_max_degrees,
            "tilt_deadzone_degrees": self.tilt_deadzone_degrees,
            "first_race_done": bool(self.first_race_done),
            "ui_scale": self.ui_scale,
            "large_font": bool(self.large_font),
            "high_contrast": bool(self.high_contrast),
            "reduce_motion": bool(self.reduce_motion),
            "best_times": dict(self.best_times),
        }

    @classmethod
    def from_dict(cls, data: Any, path: Optional[str] = None):
        if not isinstance(data, dict):
            return cls(_path=path).validate()
        known = {k: v for k, v in data.items()
                 if k in cls.__dataclass_fields__ and not k.startswith("_")}
        try:
            return cls(_path=path, **known).validate()
        except (TypeError, ValueError):
            return cls(_path=path).validate()

    @staticmethod
    def default_path() -> str:
        return os.path.join(
            os.path.expanduser("~"), ".eternal_cart_android",
            "config.json")

    @classmethod
    def load(cls, path: Optional[str] = None) -> "AndroidSettings":
        target = path or cls.default_path()
        try:
            with open(target, encoding="utf-8") as handle:
                return cls.from_dict(json.load(handle), path=target)
        except (OSError, ValueError):
            return cls(_path=target).validate()

    def save(self, path: Optional[str] = None) -> Optional[str]:
        target = path or self._path or self.default_path()
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, ensure_ascii=False,
                          indent=2)
                handle.write("\n")
            self._path = target
            return target
        except OSError:
            return None

    def adjust_volume(self, name: str, delta: float) -> float:
        """Ajusta um volume em passos, persiste e devolve o valor."""
        if name not in ("voice_volume", "fx_volume", "guidance_volume", "music_volume",
                        "race_volume"):
            raise ValueError(f"volume desconhecido: {name}")
        # Passos de 10% a partir do valor atual arredondado, para o
        # anúncio ser exato (0,45 + 0,1 vira 0,5, não 0,6).
        current = round(getattr(self, name) * 10) / 10.0
        value = _clamp(current + delta, 0.0, 1.0, current)
        value = round(value * 10) / 10.0
        setattr(self, name, value)
        self.save()
        return value
