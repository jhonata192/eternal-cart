"""Configurações do jogo de kart acessível.

Este módulo não depende de pygame (nem de nenhuma biblioteca externa),
para poder ser importado e testado isoladamente. Os nomes de teclas são
strings no estilo do pygame (por exemplo ``"up"``, ``"return"``,
``"space"``), que a camada de entrada traduz para os códigos reais.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Union

try:  # Catálogo de veículos (Etapa 5D); arquivo isolado degrada.
    from .vehicles import DEFAULT_VEHICLE, VEHICLE_IDS, normalize_vehicle
except ImportError:  # pragma: no cover - execução isolada
    try:
        from vehicles import DEFAULT_VEHICLE, VEHICLE_IDS, normalize_vehicle  # type: ignore
    except ImportError:
        VEHICLE_IDS = ["carro", "moto"]  # type: ignore
        DEFAULT_VEHICLE = "carro"  # type: ignore

        def normalize_vehicle(value):  # type: ignore
            return value if value in VEHICLE_IDS else DEFAULT_VEHICLE


__all__ = [
    "DEFAULT_KEYS",
    "VEHICLE_IDS",
    "DIFFICULTIES",
    "DIFFICULTY_LABELS",
    "Settings",
    "default_config_path",
]

#: Mapeamento padrão ação -> nome da tecla (estilo pygame).
DEFAULT_KEYS: dict[str, str] = {
    "accelerate": "up",
    "brake": "down",
    "steer_left": "left",
    "steer_right": "right",
    "use_item": "space",
    "drift": "c",  # Etapa 5A: segurar na curva carrega o drift-boost
    "pause": "p",
    "restart": "r",
    "confirm": "return",
    "back": "escape",
    "menu_up": "up",
    "menu_down": "down",
    "speak_status": "tab",
    "speak_item": "i",
}

#: Dificuldades aceitas (identificadores internos, sem acento).
DIFFICULTIES: list[str] = ["facil", "normal", "dificil"]

#: Rótulos faláveis/exibíveis de cada dificuldade.
DIFFICULTY_LABELS: dict[str, str] = {
    "facil": "Fácil",
    "normal": "Normal",
    "dificil": "Difícil",
}

# Faixas válidas usadas por Settings.validate().
_MIN_VOLUME = 0.0
_MAX_VOLUME = 1.0
_MIN_SPEECH_RATE = 80
_MAX_SPEECH_RATE = 400
_MIN_LAPS = 1
_MAX_LAPS = 20
_MIN_PORT = 1
_MAX_PORT = 65535
_MAX_TRACK_INDEX = 999
_MAX_PLAYER_NAME = 32
_MAX_SERVER_ADDRESS = 255


def default_config_path() -> Path:
    """Caminho padrão do arquivo de configuração do usuário.

    Multiplataforma: ``~/.kart_acessivel/config.json`` (no Windows,
    ``~`` é a pasta do usuário, ex.: ``C:\\Users\\nome``).
    """
    return Path.home() / ".kart_acessivel" / "config.json"


def _coerce_accessibility(value: Any) -> Optional[bool]:
    """Normaliza ``accessibility_enabled`` para ``True``/``False``/``None``.

    ``None`` significa "nunca perguntado" (primeira abertura): o jogo
    deve perguntar, com o leitor de tela ativo, se o jogador quer as
    opções de acessibilidade, e salvar a escolha. Booleanos são
    preservados; as strings ``"sim"``/``"true"`` viram ``True`` e
    ``"nao"``/``"não"``/``"false"`` viram ``False`` (sem diferenciar
    maiúsculas nem espaços nas pontas); qualquer outro valor volta a
    ``None``, para a pergunta ser feita de novo na próxima abertura.
    """
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("sim", "true"):
            return True
        if normalized in ("nao", "não", "false"):
            return False
    return None


def _clamp_number(value: Any, minimum: float, maximum: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    # NaN não é comparável; trata como inválido.
    if number != number:  # noqa: PLR0124 - verificação de NaN
        return fallback
    return max(minimum, min(maximum, number))


@dataclass
class Settings:
    """Configurações persistentes do jogo.

    Todos os valores são corrigidos para faixas válidas por
    :meth:`validate`, chamada automaticamente na criação, em
    :meth:`from_dict`, :meth:`load` e :meth:`save`.
    """

    voice_volume: float = 1.0
    fx_volume: float = 1.0
    # Issue #4/Juan 29/12: volumes separados, todos cheios por
    # padrão para não recalibrar a hierarquia já julgada; o
    # jogador abaixa a categoria que incomoda e fica salvo.
    # Quem já salvou fx/voice mantém os seus.
    guidance_volume: float = 1.0
    race_volume: float = 1.0
    music_volume: float = 1.0
    speech_rate: int = 180
    # Etapa 1: padrao de 2 voltas (corrida rumo a 2-3 min; com 3
    # voltas a corrida mediana passava de 4 min 30 s). Quem ja
    # salvou outra preferencia mantem a sua; o menu continua
    # permitindo ajustar de 1 a 10 voltas.
    laps: int = 2
    difficulty: str = "normal"
    # Etapa 5D: veículo escolhido (carro/moto), salvo entre sessões.
    vehicle: str = DEFAULT_VEHICLE
    track_index: int = 0
    keys: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_KEYS))
    server_address: str = "127.0.0.1"
    server_port: int = 8765
    player_name: str = "Jogador"
    # None = nunca perguntado (primeira abertura: perguntar com o
    # leitor de tela ativo); True/False = escolha já salva.
    accessibility_enabled: bool | None = None

    def __post_init__(self) -> None:
        self.validate()

    # ------------------------------------------------------------------
    # Validação
    # ------------------------------------------------------------------
    def validate(self) -> "Settings":
        """Corrige valores fora da faixa/inválidos e devolve ``self``."""
        self.voice_volume = _clamp_number(
            self.voice_volume, _MIN_VOLUME, _MAX_VOLUME, 1.0
        )
        self.fx_volume = _clamp_number(self.fx_volume, _MIN_VOLUME, _MAX_VOLUME, 1.0)
        self.guidance_volume = _clamp_number(
            getattr(self, "guidance_volume", 1.0),
            _MIN_VOLUME, _MAX_VOLUME, 1.0)
        self.race_volume = _clamp_number(
            getattr(self, "race_volume", 1.0),
            _MIN_VOLUME, _MAX_VOLUME, 1.0)
        self.music_volume = _clamp_number(
            getattr(self, "music_volume", 1.0),
            _MIN_VOLUME, _MAX_VOLUME, 1.0)
        self.speech_rate = int(
            round(
                _clamp_number(
                    self.speech_rate, _MIN_SPEECH_RATE, _MAX_SPEECH_RATE, 180
                )
            )
        )
        self.laps = int(round(_clamp_number(self.laps, _MIN_LAPS, _MAX_LAPS, 2)))

        difficulty = str(self.difficulty).strip().lower() if self.difficulty else ""
        self.difficulty = difficulty if difficulty in DIFFICULTIES else "normal"

        self.vehicle = normalize_vehicle(self.vehicle)

        self.track_index = int(
            round(_clamp_number(self.track_index, 0, _MAX_TRACK_INDEX, 0))
        )

        # Teclas: parte dos padrões e aceita apenas ações conhecidas com
        # nomes de tecla não vazios (normalizados para minúsculas).
        merged = dict(DEFAULT_KEYS)
        if isinstance(self.keys, Mapping):
            for action, key_name in self.keys.items():
                if action in DEFAULT_KEYS and isinstance(key_name, str):
                    cleaned = key_name.strip().lower()
                    if cleaned:
                        merged[action] = cleaned
        self.keys = merged

        address = str(self.server_address).strip() if self.server_address else ""
        self.server_address = (address or "127.0.0.1")[:_MAX_SERVER_ADDRESS]

        self.server_port = int(
            round(_clamp_number(self.server_port, _MIN_PORT, _MAX_PORT, 8765))
        )

        name = str(self.player_name).strip() if self.player_name else ""
        self.player_name = (name or "Jogador")[:_MAX_PLAYER_NAME]

        self.accessibility_enabled = _coerce_accessibility(
            self.accessibility_enabled
        )

        return self

    def clamp(self) -> "Settings":
        """Alias de :meth:`validate` (corrige valores fora da faixa)."""
        return self.validate()

    # ------------------------------------------------------------------
    # Serialização
    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Devolve as configurações como dicionário JSON-serializável."""
        self.validate()
        return {
            "voice_volume": self.voice_volume,
            "fx_volume": self.fx_volume,
            "guidance_volume": self.guidance_volume,
            "race_volume": self.race_volume,
            "music_volume": self.music_volume,
            "speech_rate": self.speech_rate,
            "laps": self.laps,
            "difficulty": self.difficulty,
            "vehicle": self.vehicle,
            "track_index": self.track_index,
            "keys": dict(self.keys),
            "server_address": self.server_address,
            "server_port": self.server_port,
            "player_name": self.player_name,
            "accessibility_enabled": self.accessibility_enabled,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Settings":
        """Cria ``Settings`` a partir de um dicionário.

        Tolerante a dados ausentes, de tipos errados ou com chaves
        desconhecidas: o que não for aproveitável volta ao padrão.
        """
        if not isinstance(data, Mapping):
            return cls()
        known = {
            "voice_volume",
            "fx_volume",
            "guidance_volume",
            "race_volume",
            "music_volume",
            "speech_rate",
            "laps",
            "difficulty",
            "vehicle",
            "track_index",
            "keys",
            "server_address",
            "server_port",
            "player_name",
            "accessibility_enabled",
        }
        values = {key: data[key] for key in known if key in data}
        try:
            return cls(**values)
        except (TypeError, ValueError):
            return cls()

    # ------------------------------------------------------------------
    # Persistência em disco
    # ------------------------------------------------------------------
    def save(self, path: Optional[Union[str, os.PathLike]] = None) -> Path:
        """Salva em JSON (criando as pastas) e devolve o caminho usado."""
        target = Path(path) if path is not None else default_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        target.write_text(payload + "\n", encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: Optional[Union[str, os.PathLike]] = None) -> "Settings":
        """Carrega de JSON; arquivo ausente/corrompido devolve os padrões."""
        target = Path(path) if path is not None else default_config_path()
        try:
            raw = target.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, ValueError):
            return cls()
        return cls.from_dict(data)
