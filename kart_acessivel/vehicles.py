"""Catálogo de veículos do Eternal Cart (Etapa 5D, ponto 7 do Juan).

Dois veículos escolhíveis antes da dificuldade, no formato ficha
do Top Speed (marca/modelo fictícios, som próprio e parâmetros),
mas COM balanceamento -- lá é simulador sem compensação (Fiat 500
contra Aventador é perder de propósito); aqui a escolha é estilo:

- **Carro** (padrão, o kart atual): mais lento de reta, estável,
  aguenta colisão/óleo/casco e terra melhor.
- **Moto**: mais rápida de reta, desvia e faz curva mais rápido,
  passa em espaços apertados e freia bem forte (exige dosar); em
  troca é frágil -- colisão, óleo e casco custam mais, fora da
  pista ela afunda, a retomada é um pouco mais lenta e turbo,
  drift e vácuo rendem menos.

Módulo puro (sem pygame), como ``config``/``menus``: a física
(``race``), o menu falado, o áudio, o render e o servidor leem a
MESMA ficha -- ninguém tem número mágico próprio. Marcas são
fictícias, criadas para o jogo; nenhum veículo, nome ou parâmetro
foi copiado do Top Speed (só o formato ficha+som próprio).
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "VehicleSpec",
    "VEHICLES",
    "VEHICLE_IDS",
    "DEFAULT_VEHICLE",
    "normalize_vehicle",
    "get_vehicle",
    "vehicle_label",
    "vehicle_ficha",
]


@dataclass(frozen=True)
class VehicleSpec:
    """Ficha completa de um veículo (física + apresentação)."""

    id: str
    kind: str  # "carro" | "moto" (silhueta/som)
    brand: str  # marca fictícia
    model: str
    # -- desempenho -------------------------------------------------
    max_speed: float  # m/s de reta sem turbo
    accel_factor: float  # retomada (1.0 = carro atual)
    steer_gain: float  # autoridade lateral do volante/guidão
    curve_safe_factor: float  # velocidade segura de curva (x tabela)
    centrifugal_factor: float  # empurrão para fora da curva
    brake_decel: float  # m/s² de freio
    reverse_max: float  # m/s de ré
    # -- fragilidade / compensações ---------------------------------
    offroad_max: float  # teto fora da pista (normal/difícil)
    offroad_friction: float  # atrito na terra (m/s² rumo a zero)
    collision_keep: float  # fração da velocidade que resta na batida
    shield_collision_keep: float  # idem, de escudo
    collision_push: float  # empurrão lateral recebido na batida
    spin_factor: float  # duração de óleo/casco (x)
    slide_build_factor: float  # rapidez de acumular derrapagem
    slide_depth: float  # fração da segura perdida derrapando
    turbo_factor: float  # teto com item turbo (x)
    drift_boost: tuple  # ((fator, s) nível 1, (fator, s) nível 2)
    drift_charge_factor: float  # rapidez de carregar o drift
    slipstream_factor: float  # força do vácuo (x bônus/impulso)
    # -- dimensões da caixa de colisão (meia-largura em lateral
    #    normalizada da pista; meio-comprimento em metros) ---------
    half_width: float
    half_length: float
    # Ritmo da IA neste veículo: a habilidade continua sendo o
    # ritmo do pelotão; o veículo muda a FORMA (reta/curva/retomada),
    # não vira um segundo nível de dificuldade escondido.
    ai_pace_factor: float
    # -- apresentação -----------------------------------------------
    tagline: str  # resumo curto do cartão visual
    strengths: str  # falado na ficha
    weaknesses: str  # falado na ficha
    level: str = ""  # para quem é (falado na ficha, antes dos pontos)

    @property
    def label(self) -> str:
        """Nome falável/exibível: ``Moto Vento Falcão``."""
        kind = "Moto" if self.kind == "moto" else "Carro"
        return f"{kind} {self.brand} {self.model}"

    @property
    def top_kmh(self) -> int:
        return round(self.max_speed * 3.6)


#: Carro = o kart atual, número por número (nenhuma regressão de
#: balanceamento para quem não trocar de veículo).
_CARRO = VehicleSpec(
    id="carro",
    kind="carro",
    brand="Lume",
    model="Kart S",
    max_speed=44.0,
    accel_factor=1.0,
    steer_gain=1.0,
    curve_safe_factor=1.0,
    centrifugal_factor=1.0,
    brake_decel=28.0,
    reverse_max=8.0,
    offroad_max=14.0,
    offroad_friction=2.5,
    collision_keep=0.85,
    shield_collision_keep=0.95,
    collision_push=0.18,
    spin_factor=1.0,
    slide_build_factor=1.0,
    slide_depth=0.86,
    turbo_factor=1.35,
    drift_boost=((1.12, 0.8), (1.22, 1.4)),
    drift_charge_factor=1.0,
    slipstream_factor=1.0,
    half_width=0.12,
    half_length=1.6,
    ai_pace_factor=1.0,
    tagline="Estável e resistente",
    strengths=(
        "aguenta melhor colisão, óleo e casco, anda melhor fora "
        "da pista e o turbo e o drift rendem mais"
    ),
    weaknesses="é mais lento de reta e desvia mais devagar",
    level=(
        "Recomendado para começar e para a dificuldade difícil: "
        "perdoa o erro de quem ainda está aprendendo os sons"
    ),
)

#: Moto: vantagem real de reta/curva/desvio, compensada em toda
#: situação de contato e erro (ver ETAPA5D_VEICULOS.md, medição).
_MOTO = VehicleSpec(
    id="moto",
    kind="moto",
    brand="Vento",
    model="Falcão",
    max_speed=45.1,
    accel_factor=0.97,
    steer_gain=1.35,
    curve_safe_factor=1.02,
    centrifugal_factor=1.10,
    brake_decel=31.0,
    reverse_max=5.0,
    offroad_max=9.5,
    offroad_friction=4.0,
    collision_keep=0.66,
    shield_collision_keep=0.90,
    collision_push=0.30,
    spin_factor=1.4,
    slide_build_factor=1.30,
    slide_depth=0.92,
    turbo_factor=1.22,
    drift_boost=((1.04, 0.6), (1.09, 1.0)),
    drift_charge_factor=0.85,
    slipstream_factor=0.5,
    half_width=0.075,
    half_length=1.25,
    ai_pace_factor=0.975,
    tagline="Rápida e ágil, mas frágil",
    strengths=(
        "é mais rápida de reta, desvia e faz curva mais rápido, "
        "passa em espaços mais apertados e o freio é bem forte"
    ),
    weaknesses=(
        "colisão, óleo e casco custam bem mais, fora da pista "
        "ela perde muita velocidade, a retomada saindo da curva "
        "é um pouco mais lenta, o freio forte exige dosar para "
        "não perder velocidade demais e o turbo e o drift "
        "rendem menos"
    ),
    level=(
        "Veículo de especialista: no difícil e para quem está "
        "começando, ela pune muito mais o erro que o carro; "
        "quem está aprendendo ou quer vencer no difícil deve "
        "começar pelo carro"
    ),
)

VEHICLES: dict[str, VehicleSpec] = {_CARRO.id: _CARRO, _MOTO.id: _MOTO}
VEHICLE_IDS: list[str] = [_CARRO.id, _MOTO.id]
DEFAULT_VEHICLE = _CARRO.id

_ALIASES = {
    "carro": "carro", "kart": "carro", "car": "carro",
    "moto": "moto", "motocicleta": "moto", "bike": "moto",
    "motorcycle": "moto",
}


def normalize_vehicle(value) -> str:
    """Identificador válido do veículo; qualquer lixo vira o carro.

    Cliente antigo (sem o campo), config velha e snapshot sem
    veículo degradam para o padrão -- nunca quebram a corrida.
    """
    if isinstance(value, str):
        found = _ALIASES.get(value.strip().lower())
        if found:
            return found
    return DEFAULT_VEHICLE


def get_vehicle(value) -> VehicleSpec:
    """Ficha do veículo (padrão carro para valor desconhecido)."""
    return VEHICLES[normalize_vehicle(value)]


def vehicle_label(value) -> str:
    return get_vehicle(value).label


def vehicle_ficha(value) -> str:
    """Ficha falável completa, para o menu de escolha (Prism/voz)."""
    spec = get_vehicle(value)
    return (
        f"{spec.label}, marca fictícia {spec.brand}. "
        f"Velocidade máxima de {spec.top_kmh} quilômetros por hora. "
        + (f"{spec.level}. " if spec.level else "")
        + f"Pontos fortes: {spec.strengths}. "
        f"Pontos fracos: {spec.weaknesses}."
    )
