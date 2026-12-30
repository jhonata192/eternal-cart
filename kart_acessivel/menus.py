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
    from .vehicles import VEHICLE_IDS, get_vehicle, vehicle_ficha
except ImportError:  # Execução/teste do arquivo isolado.
    try:
        from config import DIFFICULTIES, DIFFICULTY_LABELS  # type: ignore
        from vehicles import VEHICLE_IDS, get_vehicle, vehicle_ficha  # type: ignore
    except ImportError:
        DIFFICULTIES = ["facil", "normal", "dificil"]  # type: ignore
        DIFFICULTY_LABELS = {  # type: ignore
            "facil": "Fácil",
            "normal": "Normal",
            "dificil": "Difícil",
        }
        VEHICLE_IDS = ["carro", "moto"]  # type: ignore

        def get_vehicle(value):  # type: ignore
            class _Spec:
                label = "Moto Vento Falcão" if value == "moto" \
                    else "Carro Lume Kart S"
            return _Spec()

        def vehicle_ficha(value):  # type: ignore
            return get_vehicle(value).label + "."

__all__ = [
    "MenuItem",
    "Menu",
    "accessibility_menu",
    "main_menu",
    "track_menu",
    "vehicle_menu",
    "difficulty_menu",
    "pause_menu",
    "online_menu",
    "settings_menu",
    "TUTORIAL_PAGES",
    "TUTORIAL_DETAIL_PAGES",
    "TUTORIAL_TEXT",
]


@dataclass
class MenuItem:
    """Um item de menu: rótulo falável, ação interna e valor opcional.

    ``shortcut`` é a tecla de resposta direta mostrada no botão
    (ex.: "S"/"N" na primeira tela) e ``recommended`` marca a opção
    recomendada. São conceitos separados do foco/seleção atual
    (``Menu.index``): a interface desenha recomendação, atalho e
    foco com sinais visuais distintos, sem depender só de cor.
    """

    label: str
    action: str
    value: Any = None
    description: str = ""
    shortcut: str = ""
    recommended: bool = False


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
                shortcut="S",
                recommended=True,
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
                shortcut="N",
                description=(
                    "Joga sem leitor de tela, sem a voz de acessibilidade "
                    "e sem áudio posicional. A escolha fica salva. Se "
                    "desligar por engano e ficar sem voz, aperte F2 em "
                    "qualquer tela depois desta para religar, ou feche e "
                    "abra o jogo e, no menu principal, aperte a seta "
                    "para baixo quatro vezes, Enter e Enter de novo: isso "
                    "abre as Configurações e religa a acessibilidade, "
                    "que é o primeiro item de lá."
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
                description="O essencial antes da primeira corrida, em poucas páginas.",
            ),
            MenuItem(
                "Tutorial detalhado",
                "tutorial_detalhado",
                description="Todos os sons, modos e configurações, página a página.",
            ),
            MenuItem(
                "Configurações",
                "settings",
                description="Acessibilidade, volumes, velocidade da fala, voltas, dificuldade, veículo e servidor.",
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


def vehicle_menu() -> Menu:
    """Menu de veículo (Etapa 5D), antes da dificuldade.

    Cada item anuncia a ficha completa do veículo (marca fictícia,
    velocidade máxima, pontos fortes e fracos) -- a escolha é
    informada pelo ouvido, sem depender da tela. ``value`` é o
    identificador (carro/moto); o carro é o recomendado para
    começar e o padrão de quem nunca escolheu.
    """
    return Menu(
        "Escolha o veículo",
        [
            MenuItem(
                label=get_vehicle(vehicle).label,
                action="vehicle",
                value=vehicle,
                recommended=(vehicle == "carro"),
                description=(
                    vehicle_ficha(vehicle)
                    + " Ao focar, você ouve primeiro o nome, depois "
                    "o motor sem fala por cima e em seguida esta "
                    "ficha; a tecla I repete a ficha completa. "
                    "Enter confirma e vai para a dificuldade."
                ),
            )
            for vehicle in VEHICLE_IDS
        ],
    )


def difficulty_menu() -> Menu:
    """Menu de dificuldade; ``value`` é o identificador (facil/normal/dificil)."""
    descriptions = {
        "facil": "Adversários mais lentos e a pista segura mais o kart nas curvas. Bom para começar.",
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
                description=(
                    "Cria uma sala no servidor já configurado nas "
                    "Configurações e você recebe um código de 4 letras "
                    "para passar aos amigos. Atenção: isto não liga "
                    "nenhum servidor; o servidor precisa já estar "
                    "rodando no endereço configurado."
                ),
            ),
            MenuItem(
                "Entrar em sala",
                "join_room",
                description=(
                    "Digite só o código de 4 letras da sala. O jogo "
                    "conecta no endereço e na porta já configurados nas "
                    "Configurações; confira esses dados lá antes, se o "
                    "servidor for o de outra pessoa."
                ),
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
                description=(
                    f"{adjust} Vale para as vozes de reserva e para o "
                    "motor de fala do sistema, inclusive via Prism; "
                    "falando pelo leitor de tela, NVDA, JAWS ou Orca, "
                    "quem manda é o volume do próprio leitor, então "
                    "zerar aqui não silencia o leitor."
                ),
            ),
            MenuItem(
                f"Volume dos efeitos: {_percent(getattr(settings, 'fx_volume', 1.0))}",
                "settings_fx_volume",
                value=getattr(settings, "fx_volume", 1.0),
                description=(
                    f"{adjust} Itens, colisões, menus e demais "
                    "efeitos, sem mexer nos beeps de orientação."
                ),
            ),
            MenuItem(
                f"Volume da orientação: {_percent(getattr(settings, 'guidance_volume', 1.0))}",
                "settings_guidance_volume",
                value=getattr(settings, "guidance_volume", 1.0),
                description=(
                    f"{adjust} Beeps de curva, item perto e avisos "
                    "de direção. Separado dos efeitos para o beep "
                    "não sumir quando o resto abaixa."
                ),
            ),
            MenuItem(
                f"Volume da corrida: {_percent(getattr(settings, 'race_volume', 1.0))}",
                "settings_race_volume",
                value=getattr(settings, "race_volume", 0.8),
                description=(
                    f"{adjust} Seu motor, motores dos oponentes, "
                    "vento do vácuo, derrapagem e ambiente da "
                    "corrida."
                ),
            ),
            MenuItem(
                f"Volume da música: {_percent(getattr(settings, 'music_volume', 1.0))}",
                "settings_music_volume",
                value=getattr(settings, "music_volume", 0.7),
                description=f"{adjust} Só a música de fundo.",
            ),
            MenuItem(
                f"Velocidade da fala: {getattr(settings, 'speech_rate', 180)}",
                "settings_speech_rate",
                value=getattr(settings, "speech_rate", 180),
                description=(
                    f"{adjust} Vale para as vozes de reserva e para o "
                    "motor de fala do sistema, inclusive via Prism; "
                    "falando pelo leitor de tela, NVDA, JAWS ou Orca, "
                    "quem manda é a velocidade do próprio leitor."
                ),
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
                f"Veículo: {get_vehicle(getattr(settings, 'vehicle', 'carro')).label}",
                "settings_vehicle",
                value=getattr(settings, "vehicle", "carro"),
                description=(
                    f"{adjust} Carro é estável e resistente; moto é "
                    "mais rápida e ágil, mas frágil em colisão, óleo "
                    "e fora da pista. A escolha também aparece antes "
                    "da dificuldade ao jogar offline e fica salva."
                ),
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
                description="Endereço do servidor usado ao criar e ao entrar em sala online. Configure antes de jogar online; criar sala não liga servidor nenhum. Pressione Enter para editar.",
            ),
            MenuItem(
                f"Porta do servidor: {getattr(settings, 'server_port', 8765)}",
                "settings_server_port",
                value=getattr(settings, "server_port", 8765),
                description=f"Porta do servidor online, usada ao criar e ao entrar em sala. {adjust}",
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
# Essencial (correção 2 da 5A): o que é preciso antes da primeira
# corrida. O detalhe completo fica sob demanda em
# TUTORIAL_DETAIL_PAGES (menu "Tutorial detalhado") -- antes eram
# 13 páginas e ~10,5 mil caracteres falados antes de correr.
TUTORIAL_PAGES: list[str] = [
    (
        "Bem-vindo ao Eternal Cart! Este é o tutorial essencial: "
        "seta para a direita avança de página, esquerda volta e "
        "Escape sai. O objetivo é completar as voltas antes dos "
        "adversários. Você não precisa enxergar a tela: motor, "
        "bipes e voz contam tudo. Jogar offline é contra o "
        "computador; online, contra outros jogadores. O tutorial "
        "detalhado, no menu "
        "principal, explica cada som e modo quando você quiser."
    ),
    (
        "Controles. Seta para cima ou W acelera; para baixo ou S "
        "freia e, parado, engata a ré. Esquerda e direita, ou A e "
        "D, viram o volante. Espaço usa o item. Shift ou C, "
        "segurado na curva, carrega o drift. Tab fala sua "
        "situação, I lembra o item, P pausa no offline, R "
        "reinicia a corrida offline e Escape abre a pausa."
    ),
    (
        "Curva é freio mais drift, juntos. Bip espaçado de um "
        "lado: curva chegando, prepare-se. O tom de freio, um "
        "zumbido triplo descendo do lado da curva, quer dizer "
        "freie já: você está rápido demais para ela. Dentro da "
        "curva, um pulso grave contínuo do lado dela marca o "
        "sentido da curva. Bip rápido: vire para esse lado "
        "agora. Pluck duplo no centro: curva completa, acabou. "
        "Frear sem drift perde tempo, e drift sem "
        "frear não salva quem entra voando: freie antes, segure "
        "Shift seguindo os bipes e solte na saída para o "
        "impulso. Dois plucks de madeira subindo: nível 1 "
        "pronto. Vidro brilhante que desce e sobe: nível 2, "
        "impulso maior. Um buzz duplo descendo quer dizer que o "
        "drift não engatou, e a voz diz o motivo."
    ),
    (
        "Itens. Sem item, um ping agudo e brilhante anuncia a "
        "caixa se aproximando: o ping soa do lado onde a caixa "
        "está e acelera conforme você chega nela; vire para o "
        "lado do ping para pegá-la. Quando o ping ficar ainda "
        "mais agudo e no centro, você está alinhado com a "
        "caixa: é só seguir em frente para pegar. Caixa de "
        "item anuncia o que você "
        "pegou: turbo "
        "para a reta, escudo de proteção, óleo para deixar "
        "atrás, casco para lançar em quem vai à frente, "
        "recuperação e raio, que só vem para quem está atrás e "
        "deixa a frente lenta. Recuperação rodando ou derrapando "
        "devolve o controle; saudável, vira mini-aderência com "
        "mini-impulso, então use sem medo de bloquear a caixa. "
        "Item de oponente soa mais grave que o seu: é de outro "
        "kart. Se um casco vier atrás, alarme e voz dizem para "
        "que lado fugir: fuja para esse lado, ou use o escudo."
    ),
    (
        "Vácuo e pista. Atrás de outro kart, alinhado, um vento "
        "crescente avisa o vácuo: sustente atrás dele e o vento "
        "sobe até o impulso de ultrapassagem. Fora do asfalto "
        "começa um ronco grave de terra: ele soa do lado do "
        "asfalto, então vire para o lado do ronco, não contra "
        "ele, até o ronco parar e você estar de volta à pista. "
        "O motor no centro dos fones é o kart na linha certa."
    ),
    (
        "Para começar. Na primeira abertura o jogo pergunta se "
        "quer acessibilidade, com leitor de tela já falando; a "
        "escolha fica salva e F2 liga e desliga. Offline, você "
        "escolhe pista, veículo e dificuldade. O carro Lume "
        "Kart S é estável e resistente; a moto Vento Falcão é "
        "mais rápida e ágil, mas colisão, óleo e sair da pista "
        "custam bem mais: é de especialista. Ao focar num "
        "veículo, ouve o nome, o motor sem fala por cima e a "
        "ficha; I repete a ficha e a escolha fica salva. "
        "Comece no fácil, de carro, freie ao ouvir curva forte "
        "e faça freio e drift juntos. Boa corrida!"
    ),
]

#: Detalhe sob demanda: o tutorial completo de 13 páginas.
TUTORIAL_DETAIL_PAGES: list[str] = [
    (
        "Bem-vindo ao Eternal Cart! "
        "Este tutorial é todo falado: seta para a direita ou para baixo "
        "avança de página, seta para a esquerda ou para cima volta e a "
        "tecla Escape sai. "
        "O objetivo é completar todas as voltas da pista antes dos "
        "adversários e terminar na melhor posição possível. "
        "Você não precisa enxergar a tela: o som do motor, os avisos de "
        "curva e a voz do jogo contam o que está acontecendo."
    ),
    (
        "Acessibilidade e primeira abertura. "
        "Na primeira vez que você abre o jogo, a primeira tela pergunta "
        "se você quer ativar as opções de acessibilidade; nessa "
        "primeira vez o leitor de tela fica ativo para você ouvir a "
        "pergunta. Responda com as setas para cima e para baixo e "
        "Enter, ou direto no teclado: S responde sim e N responde não. "
        "Atenção: nessa tela o S não navega, ele já responde sim. "
        "A sua escolha fica salva e a pergunta não aparece de novo. "
        "Com a acessibilidade ativada, o jogo fala pelo leitor de tela, "
        "como o NVDA no Windows e o Orca no Linux, e posiciona os sons "
        "em estéreo, o áudio posicional. "
        "Se desligar a acessibilidade por engano e ficar sem voz, "
        "aperte F2 em qualquer tela depois desta: ele liga e desliga "
        "a acessibilidade e a voz volta confirmando. Sem o F2, o "
        "caminho contável é: feche e abra o jogo, no menu principal "
        "aperte a seta para baixo quatro vezes, Enter e Enter de novo, "
        "e o segundo Enter religa a acessibilidade, primeiro item "
        "das Configurações."
    ),
    (
        "Controles da corrida. "
        "Seta para cima, ou W, acelera. Seta para baixo, ou S, freia e, "
        "com o kart parado, engata a ré. "
        "Setas para a esquerda e para a direita, ou A e D, viram o "
        "volante. "
        "Barra de espaço usa o item que você estiver carregando. "
        "Segurar Shift, ou a tecla C, durante uma curva carrega o "
        "drift: solte na saída da curva para ganhar um impulso. "
        "Drift não salva quem entra voando: freie antes da curva. "
        "Na corrida offline, P pausa, R reinicia e Escape abre a "
        "pausa; na corrida online não há pausa e o Escape avisa uma "
        "vez e sai da corrida se apertado de novo. "
        "Nos menus, setas para cima e para baixo, ou W e S, navegam, "
        "Enter confirma e Escape volta. A única exceção é a primeira "
        "tela de acessibilidade, onde S responde sim. "
        "Em qualquer tela depois da primeira, F2 liga e desliga a "
        "acessibilidade, F3 repete a última fala e F4 cala a fala "
        "atual, sem apagar o que o F3 pode repetir."
    ),
    (
        "Informações durante a corrida. "
        "A qualquer momento, aperte Tab para ouvir tudo de uma vez: "
        "sua posição, a volta atual, a velocidade em quilômetros por "
        "hora, avisando se é de ré, o tempo de corrida, quem está "
        "logo à frente e quantos metros à frente, quem está logo "
        "atrás e quantos metros atrás, quantos metros faltam para "
        "terminar e qual item você tem, ou se está sem item. "
        "Aperte I para ouvir qual item você está carregando, ou se está "
        "sem item. "
        "Ao completar uma volta, a voz anuncia a nova volta, e na "
        "última volta avisa que é a última; ela não anuncia a posição "
        "nesse momento, então use o Tab quando quiser saber a posição. "
        "Mudanças de posição são anunciadas quando acontecem, e ao "
        "cruzar a linha de chegada a voz diz a sua posição final e a "
        "classificação. Atenção: na classificação final, o tempo de "
        "quem ainda não tinha terminado quando você terminou é um "
        "tempo estimado pelo ritmo dele, não um tempo medido."
    ),
    (
        "O motor conta a velocidade e a sua posição lateral. "
        "O som do motor fica mais agudo conforme o kart ganha "
        "velocidade e mais grave quando você freia. "
        "Com a acessibilidade ativada, o motor também muda de lado nos "
        "fones conforme a sua posição lateral na pista: motor mais no "
        "ouvido esquerdo quer dizer kart do lado esquerdo da pista, "
        "motor no direito quer dizer kart do lado direito e motor bem "
        "no centro quer dizer kart no meio da pista. "
        "Use isso para se guiar: se o motor está à esquerda, vire para "
        "a direita até ele centralizar; se está à direita, vire para a "
        "esquerda. Fones de ouvido ajudam muito a perceber esse lado. "
        "De ré o motor tem timbre próprio, um zumbido agudo de "
        "engrenagem de ré sobre um grave, que sobe com a velocidade "
        "de ré: é assim que você sabe que está andando para trás, e "
        "não devagar para a frente."
    ),
    (
        "Avisos de curva. "
        "O bip de curva é a sua direção, em tempo real. Bip espaçado "
        "de um lado quer dizer curva chegando daquele lado: "
        "prepare-se e, se estiver rápido, solte o acelerador e "
        "freie um pouco. Bip rápido de um lado quer dizer vire para "
        "esse lado agora, e continue virando enquanto ele bipar "
        "rápido. Dentro da curva, quando você está na linha, um "
        "pulso grave contínuo soa do lado da curva, marcando o "
        "sentido dela o tempo todo: ele não é ordem de segurar o "
        "volante, é a referência de direção. Se o bip rápido "
        "trocar de lado, corrija virando para o outro lado. Não "
        "segure a seta a curva inteira: segurar demais joga o "
        "kart para fora pelo lado de dentro. "
        "Frear ao ouvir o tom ganha tempo: entrar voando faz o kart "
        "derrapar, a velocidade cai para abaixo da segura da curva "
        "e a retomada demora mais do que a freada. Segurar cima e "
        "lado estacionado na zebra também perde velocidade: a zebra "
        "segura o kart na pista, mas cobra caro de quem fica nela. "
        "Curvas médias e fortes orientam assim; só trechos quase "
        "retos ficam em silêncio. Nas curvas fortes, a voz também "
        "avisa, dizendo curva forte para a esquerda ou para a "
        "direita, um tom de freio soa do lado da curva se você "
        "estiver acima da velocidade segura dela. No fim de toda "
        "curva média ou forte, um pluck duplo brilhante no centro "
        "avisa que a curva acabou, mesmo quando outra curva vem "
        "logo em seguida; a voz confirma a reta quando ela vem."
    ),
    (
        "Fora da pista e adversários por perto. "
        "Se o kart sair do asfalto para a grama ou a terra, começa "
        "um ronco grave e contínuo de terra sob as rodas, que repete "
        "enquanto você estiver fora da pista, e a voz avisa o lado "
        "de voltar. Atenção à direção: esse ronco soa panoramizado "
        "para o lado do asfalto, o lado para onde você deve virar. "
        "Vire para o lado do ronco, e não contra ele, até ele parar "
        "e a voz avisar que você está de volta à pista. Quanto mais "
        "longe do asfalto, mais lateral e mais alto o ronco, e o "
        "kart também perde velocidade fora da pista. "
        "Antes de sair, a zebra avisa: nos últimos metros do "
        "asfalto, ainda dentro da pista, um ronco mais agudo e "
        "baixo soa do lado da borda onde você está. Zebra à "
        "esquerda, borda à esquerda; o ronco grave panoramizado "
        "para o lado de voltar é só quando já saiu. Seu próprio "
        "motor também desloca para o lado onde você está na "
        "pista: motor no centro, você no centro; motor deslocado, "
        "você deslocado para aquele lado. "
        "Os adversários próximos soam onde estão de verdade: "
        "colado ao lado, o motor dele soa bem lateral, daquele "
        "lado; à frente, soa à frente, mais claro e mais alto; "
        "atrás, soa mais baixo e abafado. Na ultrapassagem o som "
        "varre de trás para o lado e para a frente, contando a "
        "passagem. Mais alto e mais lateral, mais perto e mais "
        "ao lado ele está."
    ),
    (
        "Itens. "
        "Ao passar por uma caixa de item, você ouve um som de prêmio e "
        "a voz anuncia o item que pegou. São seis itens, cada um com "
        "o seu som: turbo para acelerar forte na reta, escudo para se "
        "proteger de óleo, casco, raio e colisão, óleo para deixar "
        "atrás de você e fazer quem passar por ele rodar, casco para "
        "lançar à frente em quem vai na sua frente, recuperação para "
        "recuperar o controle depois de um erro e, saudável, virar "
        "mini-aderência com mini-impulso sem bloquear a caixa, e raio, que só aparece para quem está atrás e "
        "deixa quem está à frente mais lento por alguns segundos. "
        "Quem lidera recebe mais itens de defesa, e quem está atrás "
        "recebe mais ajuda para disputar. Se um casco vier atrás de "
        "você, a voz diz para que lado fugir: fuja para esse "
        "lado para desviar, ou use o escudo. "
        "Quando você está sem item e uma caixa se aproxima, pings "
        "agudos avisam que ela está chegando: o ping soa do lado "
        "onde a caixa está em relação a você, esquerda, centro ou "
        "direita, e o ritmo acelera e o volume sobe conforme você "
        "chega nela, então vire para o lado do ping para pegá-la. "
        "Se a caixa estiver bem deslocada para um lado, a voz também "
        "avisa, dizendo caixa de item à esquerda ou à direita. "
        "Item de oponente soa na mesma categoria, mas em tom mais "
        "grave: é de outro kart, não seu. "
        "Aperte a barra de espaço para usar o item e a tecla I para "
        "lembrar qual item você tem. "
        "Guarde o turbo para as retas e use o escudo quando ouvir um "
        "adversário colado atrás de você. As caixas aparecem com "
        "frequência, mais ou menos a cada vinte segundos de corrida: "
        "use o item e já fique de olho, ou melhor, de ouvido, na "
        "próxima caixa."
    ),
    (
        "Drift e vácuo. "
        "Drift é parte inseparável da curva, junto com o freio: "
        "frear sem drift perde tempo, e drift sem frear não salva "
        "quem entra voando. Ao entrar numa curva média ou forte, "
        "freie antes, segure Shift, ou a tecla C, e continue "
        "seguindo os bipes de direção normalmente, sem segurar a "
        "seta a curva inteira. Dois plucks de madeira subindo "
        "avisam que o primeiro nível de carga está pronto; um "
        "vidro brilhante que desce e sobe avisa o segundo nível. "
        "Um buzz duplo descendo avisa que o drift não engatou, e "
        "a voz diz o motivo: recarregando, freando, fora da pista "
        "ou outro. Solte o Shift na saída da curva para "
        "disparar o impulso: quanto maior o nível, maior o impulso. "
        "Enquanto carrega, o kart perde um pouquinho de velocidade, "
        "e se você sair da pista ou rodar, perde a carga. "
        "Vácuo é a técnica de reta: fique atrás de outro kart, "
        "alinhado com ele, ouvindo o motor dele bem à frente. Um "
        "vento crescente, subindo de volume, e a voz avisam que "
        "você entrou no vácuo: seu kart acelera mais e anda um "
        "pouco mais rápido. Sustente o vácuo por cerca de dois "
        "segundos, ouvindo o vento subir, para ganhar um "
        "impulso de saída e ultrapassar, mas cuidado para não "
        "bater em quem vai na frente. Sair do alinhamento perde o "
        "vácuo."
    ),
    (
        "Colisões. "
        "Se bater em outro kart, você ouve um baque, a voz avisa a "
        "colisão e o seu kart perde um pouco de velocidade e é "
        "empurrado para o lado. Não há parede para bater: o que "
        "acontece ao sair do asfalto é andar na grama ou na terra, "
        "como explicado antes. "
        "Se ficar preso ou virado para o lado errado, segure a seta "
        "para baixo para dar ré, vire o volante lembrando que de ré o "
        "lado inverte, e depois acelere de novo. "
        "Bater de leve faz parte; o importante é voltar para o centro "
        "da pista e continuar a corrida."
    ),
    (
        "Modo offline. "
        "No menu principal, escolha Jogar offline para correr contra "
        "adversários controlados pelo computador, sem precisar de "
        "internet. "
        "Você escolhe a pista, depois o veículo e depois a "
        "dificuldade: fácil, normal ou difícil, e o número de "
        "voltas vem das Configurações. O carro, Carro Lume Kart "
        "S, marca fictícia Lume, faz 158 quilômetros por hora, é "
        "estável e aguenta melhor colisão, óleo, casco e terra. "
        "A moto, Moto Vento Falcão, marca fictícia Vento, faz "
        "162 quilômetros por hora, desvia e faz curva mais "
        "rápido, passa em espaços apertados e tem motor de som "
        "mais agudo; em troca colisão, óleo e casco custam bem "
        "mais, fora da pista ela perde muita velocidade, a "
        "retomada é um pouco mais lenta e turbo e drift rendem "
        "menos: é o veículo de especialista, e no difícil ela "
        "pune muito mais o erro que o carro. No menu de veículo, "
        "ao focar você ouve o nome, depois um trecho do motor sem "
        "fala por cima e em seguida a ficha completa; a tecla I "
        "repete a ficha, Enter confirma, Escape "
        "volta para a pista, e a escolha fica salva também nas "
        "Configurações. Parte dos adversários do computador "
        "corre de moto, com som de motor próprio. "
        "É o melhor modo para treinar o lado do motor e os avisos de "
        "curva antes de enfrentar outros jogadores."
    ),
    (
        "Modo online. "
        "No menu principal, escolha Jogar online para correr contra "
        "outras pessoas pela rede. O jogo sempre conecta no endereço e "
        "na porta do servidor que estão nas Configurações, então "
        "confira esses dados lá antes de jogar. "
        "Em Criar sala, o jogo cria uma sala nesse servidor e anuncia "
        "um código de 4 letras para você passar aos amigos; atenção, "
        "criar sala não liga servidor nenhum, o servidor precisa já "
        "estar rodando, como explica o arquivo README. "
        "Em Entrar em sala, você digita só o código de 4 letras que "
        "recebeu, sem digitar endereço nem porta. "
        "No lobby, a sala de espera, Tab fala quem já entrou, quem "
        "entrou aperta Enter para dizer que está pronto e quem criou "
        "a sala aperta Enter para começar a corrida."
    ),
    (
        "Configurações e dicas finais. "
        "Nas Configurações, o primeiro item liga ou desliga a "
        "acessibilidade, com leitor de tela NVDA ou Orca, voz e áudio "
        "posicional, e a escolha fica salva. "
        "Lá você também ajusta o volume dos efeitos, o volume e a "
        "velocidade da voz de reserva, o número de voltas, a "
        "dificuldade, o veículo, seu nome de jogador e o endereço "
        "e a porta do "
        "servidor. Falando pelo leitor de tela, NVDA, JAWS ou Orca, "
        "o volume e a velocidade são os do próprio leitor: zerar o "
        "volume da voz aqui não silencia o leitor. Esses ajustes "
        "valem para as vozes de reserva e para o motor de fala do "
        "sistema. "
        "Dica: comece na dificuldade fácil, mantenha o motor no centro "
        "dos fones e freie ao ouvir o aviso de curva forte. "
        "Boa corrida, e que vença o melhor piloto!"
    ),
]

#: Tutorial completo em um único texto falável (páginas separadas por
#: linha em branco).
TUTORIAL_TEXT: str = "\n\n".join(TUTORIAL_PAGES)
