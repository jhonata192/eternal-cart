"""Definição das pistas do jogo de kart acessível.

Uma pista é uma sequência de segmentos retos ou curvos. A curva de cada
segmento varia de -1 (curva fechada para a esquerda) a 1 (curva fechada
para a direita); 0 significa reta. Este módulo é lógica pura: não importa
pygame nem nenhuma biblioteca gráfica, para poder ser testado isolado e
reutilizado pelo cliente (áudio) e pelo servidor online.
"""

import bisect
from dataclasses import dataclass, field


@dataclass
class Segment:
    """Um trecho de pista com comprimento em metros e curva constante."""

    length: float
    curve: float = 0.0  # -1..1; negativo = esquerda, positivo = direita

    def __post_init__(self) -> None:
        if self.length <= 0:
            raise ValueError("o comprimento do segmento deve ser positivo")
        # Mantém a curva sempre dentro do intervalo combinado na interface.
        self.curve = max(-1.0, min(1.0, float(self.curve)))
        self.length = float(self.length)


@dataclass
class Track:
    """Uma pista fechada, formada por segmentos em sequência."""

    name: str
    description: str
    segments: list[Segment] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.segments:
            raise ValueError("a pista precisa de pelo menos um segmento")
        # Cache do layout (segmentos são tratados como imutáveis após a
        # criação): lap_length/segment_index_at são chamados dezenas de
        # milhares de vezes por corrida pela física e pela IA.
        self._starts = []
        accumulated = 0.0
        for segment in self.segments:
            self._starts.append(accumulated)
            accumulated += segment.length
        self._lap_length = accumulated

    @property
    def lap_length(self) -> float:
        """Comprimento de uma volta, em metros."""
        return self._lap_length

    def segment_index_at(self, distance: float) -> int:
        """Índice do segmento numa distância qualquer (pode passar de uma volta)."""
        position = distance % self._lap_length
        index = bisect.bisect_right(self._starts, position) - 1
        return max(0, min(len(self.segments) - 1, index))

    def segment_at(self, distance: float) -> Segment:
        """Segmento em que o kart está, para qualquer distância percorrida."""
        return self.segments[self.segment_index_at(distance)]

    def curve_at(self, distance: float) -> float:
        """Curva (-1..1) no ponto indicado da pista."""
        return self.segment_at(distance).curve


def _track(name: str, description: str, data: list[tuple[float, float]]) -> Track:
    """Monta uma pista a partir de pares (comprimento, curva)."""
    return Track(
        name=name,
        description=description,
        segments=[Segment(length=length, curve=curve) for length, curve in data],
    )


def get_tracks() -> list[Track]:
    """Retorna as três pistas originais do jogo, da mais equilibrada à mais rápida."""
    return [
        _track(
            "Vale do Eco",
            "Pista equilibrada entre colinas: retas médias, curvas para os dois "
            "lados e uma sequência fechada no meio da volta. Boa para aprender "
            "os avisos sonoros de curva.",
            [
                (300, 0.0),
                (200, 0.35),
                (180, 0.65),
                (250, -0.2),
                (200, -0.55),
                (160, -0.8),
                (300, 0.1),
                (220, 0.5),
                (180, 0.75),
                (260, -0.35),
                (200, -0.6),
                (240, 0.0),
                (200, 0.45),
                (160, -0.45),
            ],
        ),
        _track(
            "Serra da Neblina",
            "Pista técnica de montanha, com curvas fechadas em sequência e "
            "poucas retas longas. Exige frear antes das curvas mais fortes e "
            "prestar atenção aos avisos de direção.",
            [
                (220, 0.5),
                (160, 0.85),
                (140, 0.4),
                (260, -0.45),
                (180, -0.75),
                (150, -0.3),
                (220, 0.2),
                (300, 0.6),
                (170, 0.9),
                (190, 0.35),
                (240, -0.5),
                (160, -0.85),
                (200, 0.0),
                (280, -0.25),
            ],
        ),
        _track(
            "Circuito do Farol",
            "Pista rápida à beira-mar, com retas longas para usar o turbo e "
            "curvas largas, mas com duas curvas fortes que punem quem entra "
            "rápido demais.",
            [
                (400, 0.0),
                (250, 0.45),
                (200, 0.7),
                (350, 0.0),
                (220, -0.5),
                (180, -0.65),
                (400, 0.05),
                (260, 0.55),
                (200, 0.8),
                (320, -0.3),
                (240, 0.0),
                (300, 0.35),
            ],
        ),
    ]
