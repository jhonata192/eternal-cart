"""Menus falados do jogo de kart acessível.

Este módulo não depende de pygame: ele só modela os menus e gera os
textos que a camada de voz (TTS) vai falar. A navegação é circular e
cada anúncio informa título, posição do item e descrição, para o
jogador cego sempre saber onde está.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional

try:  # Importação normal como parte do pacote kart_acessivel.
    from .config import DIFFICULTIES, DIFFICULTY_LABELS
except ImportError:  # Execução/teste do arquivo isolado.
    try:
        from config import DIFFICULTIES, DIFFICULTY_LABELS  # type: ignore
    except ImportError:
        DIFFICULTIES = ["facil", "normal", "dificil"]  # type: ignore
        DIFFICULTY_LABELS = {  # type: ignore
            "facil": "Fácil",
            "normal": "Normal",
            "dificil": "Difícil",
        }

__all__ = [
    "MenuItem",
    "Menu",
    "accessibility_menu",
    "main_menu",
    "track_menu",
    "difficulty_menu",
    "pause_menu",
    "online_menu",
    "settings_menu",
    "TUTORIAL_PAGES",
    "TUTORIAL_TEXT",
]


@dataclass
class MenuItem:
    """Um item de menu: rótulo falável, ação interna e valor opcional."""

    label: str
    action: str
    value: Any = None
    description: str = ""


class Menu:
    """Menu navegável com movimento circular e anúncio falável."""

    def __init__(self, title: str, items: list[MenuItem]) -> None:
        self.title = title
        self.items: list[MenuItem] = list(items)
        self.index: int = 0

    def __len__(self) -> int:
        return len(self.items)

    @property
    def current(self) -> Optional[MenuItem]:
        """Item selecionado, ou ``None`` se o menu estiver vazio."""
        if not self.items:
            return None
        self.index %= len(self.items)
        return self.items[self.index]

    def move(self, delta: int) -> Optional[MenuItem]:
        """Move a seleção ``delta`` itens (circular) e devolve o novo item."""
        if not self.items:
            self.index = 0
            return None
        self.index = (self.index + int(delta)) % len(self.items)
        return self.items[self.index]

    def set_items(self, items: Iterable[MenuItem]) -> None:
        """Substitui os itens mantendo o índice dentro da faixa válida."""
        self.items = list(items)
        if not self.items:
            self.index = 0
        elif self.index >= len(self.items):
            self.index = len(self.items) - 1
        elif self.index < 0:
            self.index = 0

    def announcement(self) -> str:
        """Texto falável do estado atual do menu.

        Formato: ``"Título. Item X de N: rótulo. descrição"``
        (a descrição só entra se existir).
        """
        item = self.current
        # Título-pergunta (ex.: primeira tela de acessibilidade) já
        # termina em "?"; não duplicar a pontuação no anúncio falado.
        separator = "" if self.title.endswith((".", "!", "?")) else "."
        if item is None:
            return f"{self.title}{separator} Nenhum item."
        text = (
            f"{self.title}{separator} Item {self.index + 1} de "
            f"{len(self.items)}: {item.label}."
        )
        if item.description:
            text += f" {item.description}"
            if not text.endswith((".", "!", "?")):
                text += "."
        return text


# ----------------------------------------------------------------------
# Construtores de menus
# ----------------------------------------------------------------------
def accessibility_menu() -> Menu:
    """Primeira tela do jogo, só na primeira abertura.

    Pergunta (com o leitor de tela ativo nessa primeira vez) se o
    jogador quer as opções de acessibilidade. A escolha fica salva em
    ``Settings.accessibility_enabled`` e pode ser mudada depois nas
    Configurações. Use as setas para cima e para baixo e Enter.
    """
    return Menu(
        "Você quer ativar as opções de acessibilidade, com leitor de "
        "tela, voz e áudio posicional?",
        [
            MenuItem(
                "Sim, ativar acessibilidade",
                "accessibility_on",
                value=True,
                description=(
                    "Ativa o leitor de tela, como o NVDA no Windows e o "
                    "Orca no Linux, a voz do jogo e o áudio posicional "
                    "3D. A escolha fica salva e você pode desligar "
                    "depois nas Configurações."
                ),
            ),
            MenuItem(
                "Não, desativar acessibilidade",
                "accessibility_off",
                value=False,
                description=(
                    "Joga sem leitor de tela, sem a voz de acessibilidade "
                    "e sem áudio posicional. A escolha fica salva e você "
                    "pode ativar depois nas Configurações."
                ),
            ),
        ],
    )


def _accessibility_state(settings: Any) -> tuple[Optional[bool], str]:
    """Estado atual da acessibilidade: (valor normalizado, rótulo).

    Aceita também objetos antigos/sem o campo (``None``) e strings
    ``"sim"``/``"true"``/``"nao"``/``"não"``/``"false"``, como em
    ``config.Settings.validate``.
    """
    value = getattr(settings, "accessibility_enabled", None)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("sim", "true"):
            value = True
        elif normalized in ("nao", "não", "false"):
            value = False
        else:
            value = None
    if value is True:
        return True, "ativada"
    if value is False:
        return False, "desativada"
    return None, "ainda não definida"


def main_menu() -> Menu:
    """Menu principal do jogo."""
    return Menu(
        "Menu principal",
        [
            MenuItem(
                "Jogar offline",
                "play_offline",
                description="Corrida contra o computador, sem internet.",
            ),
            MenuItem(
                "Jogar online",
                "play_online",
                description="Corrida contra outros jogadores pela rede.",
            ),
            MenuItem(
                "Tutorial",
                "tutorial",
                description="Aprenda os controles, os sons e as regras do jogo.",
            ),
            MenuItem(
                "Configurações",
                "settings",
                description="Acessibilidade, volumes, velocidade da fala, voltas, dificuldade e servidor.",
            ),
            MenuItem("Sair", "quit", description="Fecha o jogo."),
        ],
    )


def track_menu(tracks: Iterable[Any]) -> Menu:
    """Menu de pistas a partir de objetos com ``name`` e ``description``.

    Cada item tem ação ``"track"`` e ``value`` igual ao índice da pista
    na lista recebida. Também aceita dicionários com as chaves
    ``name``/``description`` e textos simples, por robustez.
    """
    items: list[MenuItem] = []
    for position, track in enumerate(tracks):
        if isinstance(track, dict):
            name = track.get("name", f"Pista {position + 1}")
            description = track.get("description", "")
        elif isinstance(track, str):
            name, description = track, ""
        else:
            name = getattr(track, "name", f"Pista {position + 1}")
            description = getattr(track, "description", "")
        items.append(
            MenuItem(
                label=str(name),
                action="track",
                value=position,
                description=str(description or ""),
            )
        )
    return Menu("Escolha a pista", items)


def difficulty_menu() -> Menu:
    """Menu de dificuldade; ``value`` é o identificador (facil/normal/dificil)."""
    descriptions = {
        "facil": "Adversários mais lentos e curvas mais tranquilas. Bom para começar.",
        "normal": "Adversários no seu ritmo. O desafio padrão.",
        "dificil": "Adversários rápidos e agressivos. Para pilotos experientes.",
    }
    return Menu(
        "Escolha a dificuldade",
        [
            MenuItem(
                label=DIFFICULTY_LABELS.get(difficulty, difficulty),
                action="difficulty",
                value=difficulty,
                description=descriptions.get(difficulty, ""),
            )
            for difficulty in DIFFICULTIES
        ],
    )


def pause_menu() -> Menu:
    """Menu de pausa durante a corrida."""
    return Menu(
        "Pausa",
        [
            MenuItem("Continuar", "resume", description="Volta para a corrida."),
            MenuItem(
                "Reiniciar",
                "restart",
                description="Começa a corrida de novo, do zero.",
            ),
            MenuItem(
                "Voltar ao menu",
                "back_to_menu",
                description="Abandona a corrida e volta ao menu principal.",
            ),
            MenuItem("Sair", "quit", description="Fecha o jogo."),
        ],
    )


def online_menu() -> Menu:
    """Menu do modo online."""
    return Menu(
        "Jogar online",
        [
            MenuItem(
                "Criar sala",
                "create_room",
                description="Você hospeda a corrida e outros jogadores entram.",
            ),
            MenuItem(
                "Entrar em sala",
                "join_room",
                description="Conecta no servidor configurado para correr com outros jogadores.",
            ),
            MenuItem("Voltar", "back", description="Volta ao menu principal."),
        ],
    )


def _percent(volume: Any) -> str:
    try:
        value = float(volume)
    except (TypeError, ValueError):
        value = 1.0
    return f"{round(max(0.0, min(1.0, value)) * 100)} por cento"


def settings_menu(settings: Any) -> Menu:
    """Menu de configurações mostrando o valor atual de cada item.

    ``settings`` é um ``config.Settings`` (ou objeto com os mesmos
    atributos). Todas as ações começam com ``settings_`` e o ``value``
    de cada item é o valor atual da configuração.
    """
    difficulty = getattr(settings, "difficulty", "normal")
    difficulty_label = DIFFICULTY_LABELS.get(difficulty, str(difficulty))
    laps = getattr(settings, "laps", 3)
    accessibility_value, accessibility_label = _accessibility_state(settings)
    adjust = "Use as setas para a esquerda e para a direita para ajustar."
    return Menu(
        "Configurações",
        [
            MenuItem(
                f"Acessibilidade: {accessibility_label}",
                "settings_accessibility",
                value=accessibility_value,
                description=(
                    "Liga ou desliga o leitor de tela, a voz e o áudio "
                    "posicional. Pressione Enter para ligar ou desligar; "
                    "a escolha fica salva."
                ),
            ),
            MenuItem(
                f"Volume da voz: {_percent(getattr(settings, 'voice_volume', 1.0))}",
                "settings_voice_volume",
                value=getattr(settings, "voice_volume", 1.0),
                description=adjust,
            ),
            MenuItem(
                f"Volume dos efeitos: {_percent(getattr(settings, 'fx_volume', 1.0))}",
                "settings_fx_volume",
                value=getattr(settings, "fx_volume", 1.0),
                description=adjust,
            ),
            MenuItem(
                f"Velocidade da fala: {getattr(settings, 'speech_rate', 180)}",
                "settings_speech_rate",
                value=getattr(settings, "speech_rate", 180),
                description=adjust,
            ),
            MenuItem(
                f"Número de voltas: {laps}",
                "settings_laps",
                value=laps,
                description=f"Quantas voltas tem cada corrida. {adjust}",
            ),
            MenuItem(
                f"Dificuldade: {difficulty_label}",
                "settings_difficulty",
                value=difficulty,
                description=adjust,
            ),
            MenuItem(
                f"Nome do jogador: {getattr(settings, 'player_name', 'Jogador')}",
                "settings_player_name",
                value=getattr(settings, "player_name", "Jogador"),
                description="Nome anunciado nas corridas online. Pressione Enter para editar.",
            ),
            MenuItem(
                f"Endereço do servidor: {getattr(settings, 'server_address', '127.0.0.1')}",
                "settings_server_address",
                value=getattr(settings, "server_address", "127.0.0.1"),
                description="Endereço usado para entrar em sala online. Pressione Enter para editar.",
            ),
            MenuItem(
                f"Porta do servidor: {getattr(settings, 'server_port', 8765)}",
                "settings_server_port",
                value=getattr(settings, "server_port", 8765),
                description=f"Porta do servidor online. {adjust}",
            ),
            MenuItem(
                "Voltar",
                "settings_back",
                description="Volta ao menu principal, salvando as configurações.",
            ),
        ],
    )


# ----------------------------------------------------------------------
# Tutorial falado (página a página)
# ----------------------------------------------------------------------
TUTORIAL_PAGES: list[str] = [
    (
        "Bem-vindo ao jogo de kart acessível! "
        "Este tutorial é todo falado e você navega página a página com as "
        "setas para cima e para baixo, e sai com a tecla Escape. "
        "O objetivo do jogo é simples: complete todas as voltas da pista "
        "antes dos adversários e termine na melhor posição possível. "
        "Você não precisa enxergar a tela: o motor, os avisos de curva e "
        "a voz do jogo contam tudo o que está acontecendo."
    ),
    (
        "Acessibilidade e primeira abertura. "
        "Na primeira vez que você abre o jogo, a primeira tela pergunta "
        "se você quer ativar as opções de acessibilidade, com sim ou "
        "não; nessa primeira vez o leitor de tela fica ativo para você "
        "ouvir a pergunta e responder com as setas e o Enter. "
        "A sua escolha fica salva, então a pergunta não aparece de novo "
        "nas próximas aberturas. "
        "Com a acessibilidade ativada, o jogo fala pelo leitor de tela, "
        "como o NVDA no Windows e o Orca no Linux, usa a voz do jogo "
        "nos menus e avisos e posiciona os sons com áudio 3D, também "
        "chamado de áudio posicional. "
        "Se mudar de ideia, dá para ligar ou desligar a acessibilidade "
        "a qualquer momento nas Configurações, no primeiro item do "
        "menu de configurações."
    ),
    (
        "Controles da corrida. "
        "Seta para cima acelera e seta para baixo freia, e também serve "
        "para dar ré quando o kart está parado. "
        "Setas para a esquerda e para a direita viram o volante. "
        "Barra de espaço usa o item que você estiver carregando. "
        "A tecla P pausa o jogo, a tecla R reinicia a corrida e a tecla "
        "Escape volta ao menu. "
        "Nos menus, use as setas para cima e para baixo para navegar, "
        "Enter para confirmar e Escape para voltar."
    ),
    (
        "Informações durante a corrida. "
        "A qualquer momento, aperte a tecla Tab para ouvir sua posição, "
        "a volta atual e a sua velocidade. "
        "Aperte a tecla I para ouvir qual item você está carregando, ou "
        "se está sem item. "
        "A voz também avisa sozinha quando você completa uma volta, "
        "quando entra na última volta e quando cruza a linha de chegada."
    ),
    (
        "Sons do motor e das curvas. "
        "O som do motor fica mais agudo conforme o kart ganha velocidade "
        "e mais grave quando você freia, então dá para sentir a "
        "velocidade só pelo ouvido. "
        "Antes de cada curva, você ouve avisos sonoros e a voz diz para "
        "que lado a pista vira: curva para a esquerda ou curva para a "
        "direita, e se ela é leve ou fechada. "
        "Quanto mais perto da curva, mais rápidos ficam os avisos. "
        "Em curva fechada, solte o acelerador e freie um pouco antes de "
        "virar, para não bater na parede."
    ),
    (
        "Sons de posição na pista. "
        "Use fones de ouvido se puder: com a acessibilidade ativada, os "
        "sons usam áudio 3D, o áudio posicional, posicionados em "
        "estéreo conforme o lado de onde vêm. "
        "Se o barulho da parede ou dos adversários está mais forte no "
        "ouvido esquerdo, eles estão à sua esquerda; se está no direito, "
        "estão à sua direita. "
        "Quando o kart sai da pista e anda na grama ou na terra, o som "
        "das rodas muda e o kart perde velocidade: vire de volta para o "
        "asfalto guiando-se pelo som."
    ),
    (
        "Itens. "
        "Ao passar pelas caixas de item espalhadas pela pista, você ouve "
        "um som de prêmio e a voz anuncia o item que pegou. "
        "Os itens podem dar um turbo de velocidade, um escudo de "
        "proteção ou algo para atrapalhar os adversários. "
        "Aperte a barra de espaço para usar o item, e a tecla I para "
        "lembrar qual item você tem. "
        "Guarde o turbo para as retas e use a proteção quando ouvir um "
        "adversário colado atrás de você."
    ),
    (
        "Colisões. "
        "Se bater na parede ou em outro kart, você ouve um baque e o "
        "kart perde velocidade. "
        "Não se preocupe: solte o acelerador, vire para o lado contrário "
        "ao da batida e acelere de novo. "
        "Se ficar preso, segure a seta para baixo para dar ré, vire o "
        "volante e depois acelere. "
        "Bater de leve faz parte; o importante é voltar para a pista "
        "rápido e continuar a corrida."
    ),
    (
        "Modo offline. "
        "No menu principal, escolha Jogar offline para correr contra "
        "adversários controlados pelo computador, sem precisar de "
        "internet. "
        "Você escolhe a pista e a dificuldade: fácil, normal ou "
        "difícil. "
        "É o melhor modo para treinar as curvas e conhecer cada pista "
        "antes de enfrentar outros jogadores."
    ),
    (
        "Modo online. "
        "No menu principal, escolha Jogar online para correr contra "
        "outras pessoas pela rede. "
        "Em Criar sala, você hospeda a corrida no seu computador e os "
        "amigos se conectam a você. "
        "Em Entrar em sala, o jogo conecta no endereço e na porta do "
        "servidor definidos nas Configurações. "
        "Confira seu nome de jogador, o endereço e a porta antes de "
        "entrar, e espere a voz anunciar que a corrida vai começar."
    ),
    (
        "Configurações e dicas finais. "
        "Nas Configurações, o primeiro item liga ou desliga a "
        "acessibilidade, com leitor de tela NVDA ou Orca, voz e áudio "
        "posicional, e a escolha fica salva. "
        "Lá você também ajusta o volume da voz, o volume dos "
        "efeitos sonoros, a velocidade da fala, o número de voltas, a "
        "dificuldade, seu nome de jogador e os dados do servidor, tudo "
        "com as setas do teclado. "
        "Dica: comece na dificuldade fácil, ouça os avisos de curva com "
        "calma e freie antes das curvas fechadas. "
        "Com um pouco de prática, você vai decorar as pistas pelo som. "
        "Boa corrida, e que vença o melhor piloto!"
    ),
]

#: Tutorial completo em um único texto falável (páginas separadas por
#: linha em branco).
TUTORIAL_TEXT: str = "\n\n".join(TUTORIAL_PAGES)
