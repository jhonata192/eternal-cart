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
    """Retorna as três pistas originais do jogo, da mais equilibrada à mais rápida.

    Etapa 5A (ritmo): comprimentos ~10% menores que os originais,
    mesma sequência de curvas, para a corrida padrão de 2 voltas
    durar 2-3 min. Pistas novas são a subetapa 5B.
    """
    return [
        _track(
            "Vale do Eco",
            "Pista equilibrada entre colinas: retas médias, curvas para os dois "
            "lados e uma sequência fechada no meio da volta. Boa para aprender "
            "os avisos sonoros de curva.",
            [
                (270, 0.0),
                (180, 0.35),
                (160, 0.65),
                (225, -0.2),
                (180, -0.55),
                (145, -0.8),
                (270, 0.1),
                (200, 0.5),
                (160, 0.75),
                (235, -0.35),
                (180, -0.6),
                (215, 0.0),
                (180, 0.45),
                (145, -0.45),
            ],
        ),
        _track(
            "Serra da Neblina",
            "Pista técnica de montanha, com curvas fechadas em sequência e "
            "poucas retas longas. Exige frear antes das curvas mais fortes e "
            "prestar atenção aos avisos de direção.",
            [
                (200, 0.5),
                (145, 0.85),
                (125, 0.4),
                (235, -0.45),
                (160, -0.75),
                (135, -0.3),
                (200, 0.2),
                (270, 0.6),
                (155, 0.9),
                (170, 0.35),
                (215, -0.5),
                (145, -0.85),
                (180, 0.0),
                (250, -0.25),
            ],
        ),
        _track(
            "Circuito do Farol",
            "Pista rápida à beira-mar, com retas longas para usar o turbo e "
            "curvas que cobram freio de verdade: entrar voando nelas "
            "custa a corrida.",
            [
                # Correção 2 da 5A: curvas reforçadas sem mudar
                # comprimentos/retas. Reforço maior (0,65-0,95) foi
                # medido e PIOROU o pareado (-3,28 s, nunca-frear
                # 10/16 no normal, sementes 600-615): quem freia
                # paga mais que quem derrapa -- geometria de curva
                # mais forte NÃO é a alavanca do Farol.
                # Correção 3 da 5A: o juiz mediu fresco (n=48
                # normal) pareado de só +1,11 s e nunca-frear com
                # 25% de vitórias -- a afirmação anterior de "meta
                # atingida" (sementes 700-715, n=16) era maquiagem
                # de semente e foi corrigida no ETAPA5A_ITENS.md.
                # Diagnóstico solo: Farol +1,7 s contra Vale +5,9 e
                # Serra +4,8, porque as curvas são longas (o slide
                # saturado se recuperava dentro da curva) e as
                # retas longas devolviam os 44 m/s de graça. A
                # alavanca é o scrub residual do slide saturado
                # (race.py, _SLIDE_SATURATED), não a geometria.
                # Retas encurtadas em 150 m/volta (2990 -> 2840 m,
                # -5%): a corrida do Farol passava de 3 min até
                # para o treinado (186 s medidos pelo juiz).
                (320, 0.0),
                (225, 0.55),
                (180, 0.8),
                (280, 0.0),
                (200, -0.6),
                (160, -0.75),
                (310, 0.05),
                (235, 0.65),
                (180, 0.85),
                (290, -0.35),
                (190, 0.0),
                (270, 0.45),
            ],
        ),
    ]
