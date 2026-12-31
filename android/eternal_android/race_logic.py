"""Lógica original do jogo ligada no Android (Especialista 2).

O núcleo desktop (``kart_acessivel.race.Race``) já simula tudo:
contagem, grid, física/aceleração, IA dos oponentes, itens/poderes,
colisões, fora da pista, drift, vácuo, cascos, óleo, posição/voltas
e classificação. O que faltava no Android era o CLIENTE ouvir todos
os eventos e cues contínuos que o desktop (``game.py``) ouve: vários
códigos caíam no vazio (oponente usando item, vácuo, casco
acertando/errando, oponente rodando...) e cues contínuos não
existiam (ronco fora da pista repetindo, zebra, pulso dentro da
curva, ping da caixa alinhado/desalinhado, vento do vácuo, drift
carregando/falhando com motivo, pneu cantando, tom de freio
contínuo, whoosh de passagem, bip de ré).

Este módulo é puro (sem pygame/Android): textos de status/resultados,
adaptação do tutorial para gestos, motivo do drift que não engata e
o escalonador de cues contínuos. ``app_loop`` só executa as ações
(som/fala) que ele devolve. Limites declarados: sons de oponente
usam o mesmo arquivo do jogador em volume menor (pygame Sound não
muda pitch; o desktop sintetiza 0,75x). O pitch do motor do jogador
sobe por crossfade das bandas lenta/media/alta do desktop
(game_audio.engine_band_weights), sem reamostrar PCM.
"""

from __future__ import annotations

import math
import re
from typing import Any, Optional

ITEM_LABELS = {
    "turbo": "turbo", "escudo": "escudo", "oleo": "óleo",
    "óleo": "óleo", "casco": "casco", "recuperacao": "recuperação",
    "recuperação": "recuperação", "raio": "raio",
}
ITEM_DESCRIPTIONS = {
    "turbo": "acelera forte por alguns segundos; guarde para a reta",
    "escudo": "protege de óleo, casco, raio e colisão por alguns segundos",
    "óleo": "deixe atrás de você para quem passar por ele rodar",
    "casco": "lança um casco à frente; quem vai na frente pode desviar",
    "recuperação": "recupera o controle, zera a derrapagem e retoma a velocidade",
    "raio": "deixa quem está à frente mais lento por alguns segundos",
}
ITEM_SOUNDS = {
    "turbo": "turbo", "escudo": "shield", "óleo": "oil",
    "casco": "casco", "raio": "raio", "recuperação": "recuperacao",
}
OPPONENT_ITEM_SOUNDS = {
    "turbo": "opponent_turbo", "escudo": "opponent_shield",
    "casco": "opponent_casco", "recuperação": "opponent_recuperacao",
    "raio": "opponent_raio",
}


def item_label(item: Any) -> Optional[str]:
    return ITEM_LABELS.get(item) if isinstance(item, str) else None


def format_time(seconds: Any) -> str:
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        return "--:--"
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


def spoken_time(seconds: Any) -> str:
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        return "tempo indisponível"
    minutes, secs = divmod(total, 60)
    if minutes:
        return f"{minutes} minutos e {secs} segundos"
    return f"{secs} segundos"


def vehicle_label_of(kart: Any) -> str:
    """Nome falavel do veiculo do kart (ficha unica do nucleo)."""
    value = getattr(kart, "vehicle", None)
    try:
        from kart_acessivel.vehicles import vehicle_label

        return vehicle_label(value)
    except Exception:
        return ("Moto Vento Falcão"
                if str(value).strip().lower() == "moto"
                else "Carro Lume Kart S")


def _vehicle_kind(kart: Any) -> str:
    return ("de moto" if str(getattr(kart, "vehicle", ""))
            .strip().lower() == "moto" else "de carro")


def status_text(race: Any) -> str:
    """Status completo, como o Tab do desktop."""
    player = race.player
    total_karts = len(race.opponents) + 1
    speed = float(getattr(player, "speed", 0.0) or 0.0)
    kmh = int(round(abs(speed) * 3.6))
    parts = [
        f"Você está de {vehicle_label_of(player)}",
        f"Posição {race.position} de {total_karts}",
        f"Volta {min(int(race.lap), int(race.laps))} de {race.laps}",
        f"Velocidade {kmh} quilômetros por hora"
        + (" de ré" if speed < -0.5 else ""),
    ]
    race_time = getattr(race, "time", None)
    if race_time:
        parts.append(f"Tempo {spoken_time(race_time)}")
    ahead = [o for o in race.opponents
             if o.distance > player.distance + 1]
    behind = [o for o in race.opponents
              if o.distance < player.distance - 1]
    if ahead:
        nearest = min(ahead, key=lambda o: o.distance)
        gap = int(round(nearest.distance - player.distance))
        parts.append(f"{nearest.name}, {_vehicle_kind(nearest)}, "
                     f"{gap} metros à frente")
    if behind:
        nearest = max(behind, key=lambda o: o.distance)
        gap = int(round(player.distance - nearest.distance))
        parts.append(f"{nearest.name}, {_vehicle_kind(nearest)}, "
                     f"{gap} metros atrás")
    total_distance = getattr(race, "total_distance", 0) or 0
    remaining = total_distance - player.distance
    if remaining > 0:
        parts.append(f"faltam {int(round(remaining))} metros")
    if getattr(player, "shield_time", 0) > 0:
        parts.append("escudo ativo")
    if getattr(player, "boost_time", 0) > 0:
        source = {"turbo": "turbo", "drift": "drift",
                  "vacuo": "vácuo"}.get(
                      str(getattr(player, "boost_source", "") or ""),
                      "impulso")
        parts.append(f"impulso de {source} ativo")
    if getattr(player, "slipstream_factor", 1.0) > 1.02:
        parts.append("no vácuo de outro kart")
    if getattr(player, "drifting", False):
        parts.append(
            f"carregando drift, nível {getattr(player, 'drift_tier', 0)}")
    if getattr(player, "grip_time", 0) > 0:
        parts.append("recuperação ativa")
    if getattr(player, "slow_time", 0) > 0:
        parts.append("efeito do raio, mais lento")
    if abs(getattr(player, "lateral", 0.0)) > 1.0:
        parts.append("fora da pista")
    label = item_label(getattr(player, "item", None))
    parts.append(f"Item: {label}" if label else "Sem item")
    head = ". ".join(parts[:3]) + "."
    middle = parts[3:-1]
    text = head
    if middle:
        text += " " + ", ".join(middle) + "."
    return text + " " + parts[-1] + "."


def results_speech(results: list, position: Any, total_karts: int,
                   race_time: Any = None) -> tuple:
    """(fala, linhas visuais) da classificação, com tempos honestos."""
    lines = []
    spoken = []
    for entry in results or []:
        if not isinstance(entry, dict):
            continue
        pos = entry.get("position")
        name = entry.get("name")
        suffix = " (você)" if entry.get("is_player") else ""
        dnf = " (não terminou)" if entry.get("dnf") else ""
        when = entry.get("time")
        if when:
            label = (f"tempo estimado {format_time(when)}"
                     if entry.get("estimated") else format_time(when))
        else:
            label = "sem tempo"
        lines.append(f"{pos}º  {name}{suffix}  —  {label}{dnf}")
        spoken.append(f"{pos}º, {name}{suffix}, {label}{dnf}")
    text = "Fim da corrida!"
    if position:
        text += (f" Você terminou em {position}º lugar "
                 f"de {total_karts}.")
        if position == 1:
            text += " Vitória! Parabéns, campeão!"
        elif position <= 3:
            text += " Pódio! Muito bem!"
    if race_time:
        text += f" Seu tempo: {spoken_time(race_time)}."
    if spoken:
        text += " Classificação final: " + "; ".join(spoken) + "."
    return text, lines


def casco_warning_text(data: dict, view_lateral: float = 0.0) -> str:
    """Frase de fuga do casco (mesma regra do desktop)."""
    mark = data.get("mark") or data.get("distance")
    try:
        mark = float(mark)
        if mark < 0:
            mark = 40.0
    except (TypeError, ValueError):
        mark = 40.0
    escape = data.get("escape_side")
    if escape == "centro":
        if mark <= 18.0:
            return "Segure a linha e acelere! Casco colado!"
        return "Segure a linha e acelere! Casco atrás!"
    if escape not in ("esquerda", "direita"):
        side = str(data.get("side") or "centro")
        if abs(view_lateral) >= 0.65:
            escape = "esquerda" if view_lateral > 0 else "direita"
        elif side == "direita":
            escape = "esquerda"
        elif side == "esquerda":
            escape = "direita"
        else:
            escape = "direita" if view_lateral <= 0 else "esquerda"
    if mark <= 18.0:
        return f"Fuja para a {escape} agora! Casco colado!"
    if mark <= 35.0:
        return f"Fuja para a {escape}! Casco atrás!"
    return f"Fuja para a {escape}! Casco vindo atrás!"


def drift_fail_reason(player: Any, cue: dict, brake: bool = False,
                      accelerate: bool = True, steer: float = 0.0) -> str:
    """Motivo verdadeiro do drift não engatar (ordem da física)."""
    if float(getattr(player, "spin_time", 0) or 0) > 0:
        return "Drift não engata rodando: recupere o controle."
    if abs(float(getattr(player, "lateral", 0) or 0)) > 1.0:
        return "Drift não engata fora da pista: volte ao asfalto."
    if float(getattr(player, "drift_cooldown", 0) or 0) > 0:
        return ("Drift recarregando: espere o impulso anterior "
                "passar.")
    if brake:
        return "Drift não engata freando: solte o freio na curva."
    if not accelerate:
        return "Drift não engata sem acelerar: acelere na curva."
    if (getattr(player, "speed", 0) or 0) < 16.0:
        return "Drift não engata: devagar demais."
    if not cue.get("in_curve"):
        return "Drift não engata na reta: segure na curva."
    curve = float(cue.get("current_curve") or 0.0)
    if abs(curve) < 0.35:
        return ("Drift não engata: curva leve demais, segure "
                "numa curva média ou forte.")
    if cue.get("drift_locked"):
        return ("Drift travado nesta curva: você entrou "
                "rápido demais; freie antes da próxima.")
    if float(getattr(player, "slide", 0) or 0) >= 0.15:
        return "Drift não engata derrapando: freie antes."
    if steer * curve < -0.5:
        return ("Drift não engata virando contra a curva: vire "
                "para dentro dela.")
    return ("Drift não engata: rápido demais para a curva, "
            "freie antes de entrar.")


# ---------------------------------------------------------------------------
# Tutorial: o texto do núcleo fala de teclado; no Android os comandos
# são gestos/inclinação. Troca as frases de comando, mantém o resto
# (sons, itens, modos) que é o conteúdo do jogo.
# ---------------------------------------------------------------------------

_TUTORIAL_REPLACEMENTS = [
    (r"seta para a direita avança de página, esquerda volta e "
     r"Escape sai",
     "deslizar para a direita avança de página, para a esquerda "
     "volta e arrastar para baixo sai"),
    (r"seta para a direita ou para baixo avança de página, seta "
     r"para a esquerda ou para cima volta e a tecla Escape sai",
     "deslizar para a direita avança de página, para a esquerda "
     "volta e arrastar para baixo sai"),
    (r"Controles\. Seta para cima ou W acelera; para baixo ou S "
     r"freia e, parado, engata a ré\. Esquerda e direita, ou A e "
     r"D, viram o volante\. Espaço usa o item\. Shift ou C, "
     r"segurado na curva, carrega o drift\. Tab fala sua "
     r"situação, I lembra o item, P pausa no offline, R "
     r"reinicia a corrida offline e Escape abre a pausa\.",
     "Controles. Segurar um dedo na tela acelera e soltar "
     "desacelera. Inclinar o celular para a esquerda e para a "
     "direita vira o volante, como um volante de verdade; "
     "deslizar o dedo para o lado também vira. Segundo dedo na "
     "tela freia e, parado, engata a ré. Deslizar para cima usa "
     "o item. Virar tudo, com o volante no teto acelerando na "
     "curva, carrega o drift. Toque duplo fala sua situação "
     "completa, arrastar para baixo pausa no offline."),
    (r"Controles da corrida\. Seta para cima, ou W, acelera\. "
     r"Seta para baixo, ou S, freia e, com o kart parado, engata "
     r"a ré\. Setas para a esquerda e para a direita, ou A e D, "
     r"viram o volante\. Barra de espaço usa o item que você "
     r"estiver carregando\. Segurar Shift, ou a tecla C, durante "
     r"uma curva carrega o drift: solte na saída da curva para "
     r"ganhar um impulso\. Drift não salva quem entra voando: "
     r"freie antes da curva\. Na corrida offline, P pausa, R "
     r"reinicia e Escape abre a pausa; na corrida online não há "
     r"pausa e o Escape avisa uma vez e sai da corrida se "
     r"apertado de novo\. Nos menus, setas para cima e para "
     r"baixo, ou W e S, navegam, Enter confirma e Escape volta\. "
     r"A única exceção é a primeira tela de acessibilidade, onde "
     r"S responde sim\. Em qualquer tela depois da primeira, F2 "
     r"liga e desliga a acessibilidade, F3 repete a última fala "
     r"e F4 cala a fala atual, sem apagar o que o F3 pode "
     r"repetir\.",
     "Controles da corrida. Segurar um dedo na tela acelera e "
     "soltar desacelera. Segundo dedo na tela freia e, com o "
     "kart parado, engata a ré. Inclinar o celular para a "
     "esquerda e para a direita vira o volante; deslizar o dedo "
     "para o lado também vira, se o sensor não responder. "
     "Deslizar para cima usa o item que você estiver "
     "carregando. Virar tudo acelerando durante uma curva "
     "carrega o drift: endireite na saída da curva para ganhar "
     "um impulso. Drift não salva quem entra voando: freie "
     "antes da curva. Na corrida offline, arrastar para baixo "
     "pausa; na corrida online não há pausa e arrastar para "
     "baixo avisa uma vez e sai da sala se repetir. Nos menus, "
     "deslizar para a esquerda e para a direita navega, toque "
     "duplo confirma e arrastar para baixo volta."),
    (r"aperte Tab para ouvir tudo de uma vez",
     "toque duas vezes para ouvir tudo de uma vez"),
    (r"Aperte I para ouvir qual item você está carregando, ou se "
     r"está sem item\.",
     "O toque duplo também diz qual item você está carregando, "
     "ou se está sem item."),
    (r"então use o Tab quando quiser saber a posição",
     "então use o toque duplo quando quiser saber a posição"),
    (r"Aperte a barra de espaço para usar o item e a tecla I "
     r"para lembrar qual item você tem\.",
     "Deslize para cima para usar o item e toque duas vezes "
     "para lembrar qual item você tem."),
    (r"segure Shift seguindo os bipes e solte na saída",
     "vire tudo seguindo os bipes e endireite na saída"),
    (r"segure Shift, ou a tecla C, e continue seguindo os bipes "
     r"de direção normalmente, sem segurar a seta a curva inteira",
     "vire tudo e continue seguindo os bipes de direção "
     "normalmente, sem segurar o volante no teto a curva inteira"),
    (r"Solte o Shift na saída da curva",
     "Endireite o volante na saída da curva"),
    (r"Não segure a seta a curva inteira: segurar demais joga o "
     r"kart para fora pelo lado de dentro\.",
     "Não segure o volante virado a curva inteira: segurar "
     "demais joga o kart para fora pelo lado de dentro."),
    (r"Segurar cima e lado estacionado na zebra",
     "Segurar o acelerador e o volante estacionado na zebra"),
    (r"segure a seta para baixo para dar ré, vire o volante",
     "segure o segundo dedo para dar ré, vire o volante"),
    (r"No lobby, a sala de espera, Tab fala quem já entrou, "
     r"quem entrou aperta Enter para dizer que está pronto e "
     r"quem criou a sala aperta Enter para começar a corrida\.",
     "No lobby, a sala de espera, o item Ouvir quem está na "
     "sala fala quem já entrou, quem entrou marca Estou pronto "
     "e quem criou a sala escolhe Começar corrida."),
    (r"digite só o código de 4 letras|você digita só o código "
     r"de 4 letras",
     "escolha o código de 4 letras letra por letra"),
    (r"Em Entrar em sala, você digita só o código de 4 letras "
     r"que recebeu, sem digitar endereço nem porta\.",
     "Em Entrar em sala, você escolhe letra por letra o código "
     "de 4 letras que recebeu, sem endereço nem porta."),
    (r"Na primeira abertura o jogo pergunta se quer "
     r"acessibilidade, com leitor de tela já falando; a escolha "
     r"fica salva e F2 liga e desliga a qualquer hora\.",
     "A acessibilidade liga e desliga nas Configurações, "
     "primeiro item, e a escolha fica salva."),
    (r"Acessibilidade e primeira abertura\. Na primeira vez que "
     r"você abre o jogo, a primeira tela pergunta se você quer "
     r"ativar as opções de acessibilidade; nessa primeira vez o "
     r"leitor de tela fica ativo para você ouvir a pergunta\. "
     r"Responda com as setas para cima e para baixo e Enter, ou "
     r"direto no teclado: S responde sim e N responde não\. "
     r"Atenção: nessa tela o S não navega, ele já responde sim\. "
     r"A sua escolha fica salva e a pergunta não aparece de "
     r"novo\. Com a acessibilidade ativada, o jogo fala pelo "
     r"leitor de tela, como o NVDA no Windows e o Orca no Linux, "
     r"e posiciona os sons em estéreo, o áudio posicional\. Se "
     r"desligar a acessibilidade por engano e ficar sem voz, "
     r"aperte F2 em qualquer tela depois desta: ele liga e "
     r"desliga a acessibilidade e a voz volta confirmando\. Sem "
     r"o F2, o caminho contável é: feche e abra o jogo, no menu "
     r"principal aperte a seta para baixo quatro vezes, Enter e "
     r"Enter de novo, e o segundo Enter religa a acessibilidade, "
     r"primeiro item das Configurações\.",
     "Acessibilidade e primeira abertura. Na primeira tela o "
     "jogo ensina a suspender o TalkBack pelo atalho de "
     "acessibilidade, por exemplo segurando os dois botões de "
     "volume, porque os gestos do jogo são próprios e o jogo "
     "fala por conta própria. Para voltar ao TalkBack, use o "
     "mesmo atalho. Com a acessibilidade ativada, nas "
     "Configurações, o jogo fala e posiciona os sons em "
     "estéreo, o áudio posicional. Desligar a acessibilidade "
     "desliga os anúncios da corrida, mas os menus continuam "
     "falados sempre: para religar, volte ao primeiro item das "
     "Configurações e toque duas vezes. A escolha fica salva."),
    (r"com leitor de tela NVDA ou Orca, voz e áudio posicional",
     "com voz e áudio posicional"),
    (r"Falando pelo leitor de tela, NVDA, JAWS ou Orca, o "
     r"volume e a velocidade são os do próprio leitor: zerar "
     r"o volume da voz aqui não silencia o leitor\. Esses "
     r"ajustes valem para as vozes de reserva e para o motor de "
     r"fala do sistema\.",
     "Volume da fala, dos efeitos, da música e da corrida são "
     "separados, e a velocidade da fala também ajusta aqui."),
    (r"o volume e a velocidade da voz de reserva,",
     "os volumes separados e a velocidade da fala,"),
    (r", como explica o arquivo README", ""),
    # "espacos" (lugares) nao e a tecla Espaco; troca para o tutorial
    # falado nao parecer comando de teclado.
    (r"passa em espaços apertados", "passa em lugares apertados"),
    # Etapa 5D (menus.py novo): F2/tecla I/Enter/Escape do desktop
    # viram gestos; a ficha e o deslize para cima.
    (r"a escolha fica salva e F2 liga e desliga\.",
     "a escolha fica salva; a acessibilidade liga e desliga nas "
     "Configurações."),
    (r"Ao focar num veículo, ouve o nome, o motor sem fala por "
     r"cima e a ficha; I repete a ficha e a escolha fica salva\.",
     "Deslizar no menu de veículo anuncia nome e resumo, com um "
     "trecho do motor; deslizar para cima ouve a ficha completa, "
     "toque duplo escolhe e a escolha fica salva."),
    (r"No menu de veículo, ao focar você ouve o nome, depois um "
     r"trecho do motor sem fala por cima e em seguida a ficha "
     r"completa; a tecla I repete a ficha, Enter confirma, Escape "
     r"volta para a pista, e a escolha fica salva também nas "
     r"Configurações\.",
     "No menu de veículo, deslizar anuncia o nome e o resumo, com "
     "um trecho do motor; deslizar para cima ouve a ficha "
     "completa, toque duplo confirma e salva, arrastar para baixo "
     "volta para a pista, e a escolha fica salva também nas "
     "Configurações."),
    (r"seu nome de jogador e o endereço e a porta do servidor\.",
     "seu nome de jogador, o endereço e a porta do servidor, a "
     "sensibilidade e a zona morta da inclinação e as opções "
     "visuais."),
]


def adapt_tutorial_pages(pages: list) -> list:
    """Páginas do núcleo com comandos de gestos, não de teclado."""
    adapted = []
    for page in pages:
        text = str(page)
        for pattern, replacement in _TUTORIAL_REPLACEMENTS:
            text = re.sub(pattern, replacement, text)
        adapted.append(text)
    return adapted


# ---------------------------------------------------------------------------
# Cues contínuos (por quadro), espelhando game.py do desktop.
# Ação: ("sound", nome, pan, volume) | ("beep", pan, urgência) |
#       ("speak", texto, interromper)
# ---------------------------------------------------------------------------

class ContinuousCues:
    """Estado e ritmo dos sons contínuos da corrida."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._offroad_last = -1e9
        self._offroad_speech_last = -1e9
        self._was_offroad = False
        self._edge_last = -1e9
        self._beep_next = 0.0
        self._beep_side = 0
        self._hold_last = -1e9
        self._guidance_last = -1e9
        self._hold_side = 0
        self._in_curve_since = None
        self._was_in_curve = False
        self._curve_end_last = -1e9
        self._brake_last = -1e9
        self._item_ping_last = -1e9
        self._item_aligned = False
        self._item_aligned_box = None
        self._item_side_box = None
        self._slip_last = -1e9
        self._drift_cue_last = -1e9
        self._drift_fail_last = -1e9
        self._drift_fail_speech_last = -1e9
        self._skid_last = -1e9
        self._reverse_last = -1e9
        self._whoosh_last = -1e9
        self._whoosh_by_key: dict = {}
        self._prev_gaps: dict = {}

    def update(self, now: float, race: Any, cue: dict,
               drift_held: bool = False, brake: bool = False,
               accelerate: bool = True, steer: float = 0.0) -> list:
        actions: list = []
        if getattr(race, "state", None) != "racing":
            return actions
        player = race.player
        lateral = float(getattr(player, "lateral", 0.0) or 0.0)
        speed = float(getattr(player, "speed", 0.0) or 0.0)
        offroad = abs(lateral) > 1.0

        # Fora da pista: ronco contínuo do lado de voltar + voz.
        if offroad:
            return_side = -1.0 if lateral > 0 else 1.0
            if now - self._offroad_last >= 0.45:
                self._offroad_last = now
                excess = min(1.0, (abs(lateral) - 1.0) / 0.6)
                actions.append((
                    "sound", "offroad",
                    return_side * (0.45 + 0.45 * excess),
                    0.65 + 0.35 * excess))
            side_word = "esquerda" if return_side < 0 else "direita"
            if not self._was_offroad:
                # Erro de curva audivel na transicao (sucesso e o
                # curve_end na saida limpa): som proprio, do lado
                # de voltar, acima da cama (ganho em game_audio).
                actions.append((
                    "sound", "error", return_side * 0.6, 1.0))
            if not self._was_offroad \
                    and now - self._offroad_speech_last >= 3.5:
                self._offroad_speech_last = now
                actions.append((
                    "speak",
                    f"Fora da pista! Vire para a {side_word} "
                    "para voltar!", True))
            elif self._was_offroad \
                    and now - self._offroad_speech_last >= 4.0:
                self._offroad_speech_last = now
                actions.append((
                    "speak", f"Vire para a {side_word}!", True))
        elif self._was_offroad:
            actions.append(("sound", "back_on_track", 0.0, 0.9))
            actions.append(("speak", "De volta à pista.", False))
        self._was_offroad = offroad

        # Zebra/borda: ronco agudo do lado da borda, ainda dentro.
        if not offroad and abs(lateral) >= 0.80 and abs(speed) > 8.0:
            if now - self._edge_last >= 0.55:
                self._edge_last = now
                penetration = min(1.0, (abs(lateral) - 0.80) / 0.20)
                edge_side = 1.0 if lateral > 0 else -1.0
                actions.append((
                    "sound", "edge_rumble",
                    edge_side * (0.55 + 0.35 * penetration),
                    0.35 + 0.40 * penetration))

        # Curva: correção/anúncio do cue_state + pulso dentro dela
        # + pluck de curva completa na saída.
        in_curve = bool(cue.get("in_curve"))
        if in_curve and not self._was_in_curve:
            self._in_curve_since = now
            self._hold_last = -1e9
        if self._was_in_curve and not in_curve:
            since = self._in_curve_since
            self._in_curve_since = None
            if since is not None and now - since >= 0.8 \
                    and now - self._curve_end_last >= 0.8:
                self._curve_end_last = now
                actions.append(("sound", "curve_end", 0.0, 1.0))
                ahead = cue.get("distance")
                if not cue.get("guidance_announcing") and (
                        ahead is None or ahead > 70.0):
                    actions.append((
                        "speak", "Fim da curva, reta à frente.",
                        False))
        self._was_in_curve = in_curve

        interval = cue.get("beep_interval")
        side = cue.get("guidance_side") or 0
        guidance_fired = False
        if interval and side and not offroad:
            if now >= self._beep_next or side != self._beep_side:
                magnitude = cue.get("guidance_magnitude")
                if not isinstance(magnitude, (int, float)):
                    magnitude = 0.6
                magnitude = max(0.0, min(1.0, float(magnitude)))
                pan = side * (0.25 + 0.70 * magnitude)
                if cue.get("guidance_announcing"):
                    proximity = cue.get("guidance_proximity")
                    if not isinstance(proximity, (int, float)):
                        proximity = 0.8
                    actions.append((
                        "sound", "curve_announce", pan,
                        (0.45 + 0.55 * magnitude)
                        * max(0.0, min(1.0, float(proximity)))))
                else:
                    actions.append((
                        "beep", pan,
                        float(cue.get("guidance_urgency") or 0.5)))
                self._beep_next = now + float(interval)
                self._beep_side = side
                guidance_fired = True
                self._guidance_last = now
        if in_curve and not offroad and speed > 3.0 \
                and not guidance_fired:
            current = cue.get("current_curve")
            if not isinstance(current, (int, float)) or current == 0:
                current = cue.get("curve") or 0.0
            hold_side = 1 if current > 0 else -1
            strength = max(0.0, min(1.0, abs(float(current))))
            since_hold = now - self._hold_last
            # Nunca colado num beep de correcao/anuncio: o pulso
            # de fundo espera 0,18 s para nao virar bip dobrado.
            if now - self._guidance_last < 0.18:
                pass
            elif since_hold >= 0.69 or (
                    self._hold_side and hold_side != self._hold_side
                    and since_hold >= 0.29):
                self._hold_last = now
                self._hold_side = hold_side
                actions.append((
                    "sound", "curve_hold",
                    hold_side * (0.55 + 0.40 * strength),
                    0.65 + 0.35 * strength))

        # Tom de freio contínuo enquanto acima da segura.
        brake_cue = None
        method = getattr(race, "brake_warning_cue", None)
        if callable(method):
            try:
                brake_cue = method()
            except Exception:
                brake_cue = None
        if brake_cue and not brake and now - self._brake_last >= 1.0:
            self._brake_last = now
            actions.append((
                "sound", "brake_warning",
                float(brake_cue.get("pan") or 0.0),
                0.55 + 0.45 * float(brake_cue.get("urgency") or 0.5)))

        # Ping da caixa de item: lado, ritmo e alinhamento.
        box = cue.get("next_item_box") or {}
        if box and not getattr(player, "item", None):
            ahead = float(box.get("distance") or 0.0)
            if 0 < ahead <= 90.0:
                rel = float(box.get("lateral") or 0.0) - lateral
                if self._item_aligned_box != box.get("index"):
                    self._item_aligned_box = box.get("index")
                    self._item_aligned = False
                aligned = abs(rel) <= (0.24 if self._item_aligned
                                       else 0.16)
                self._item_aligned = aligned
                if aligned:
                    ping_interval = 0.40 if ahead <= 25 else \
                        0.65 if ahead <= 55 else 1.0
                else:
                    ping_interval = 0.50 if ahead <= 25 else \
                        0.80 if ahead <= 55 else 1.15
                if now - self._item_ping_last >= ping_interval:
                    self._item_ping_last = now
                    pan = 0.0 if aligned else max(
                        -0.9, min(0.9, rel))
                    actions.append((
                        "sound",
                        "item_aligned" if aligned else "item_near",
                        pan, 0.95))
                if ahead <= 30.0 and abs(rel) > 0.35 \
                        and self._item_side_box != box.get("index"):
                    self._item_side_box = box.get("index")
                    side_word = "esquerda" if rel < 0 else "direita"
                    actions.append((
                        "speak",
                        f"Caixa de item à {side_word}!", False))

        # Vácuo: vento repetindo e subindo.
        if getattr(player, "slipstream_factor", 1.0) > 1.02:
            if now - self._slip_last >= 0.9:
                self._slip_last = now
                rise = min(1.0, float(
                    getattr(player, "slipstream_time", 0.0) or 0.0)
                    / 2.0)
                actions.append((
                    "sound", "slipstream", 0.0, 0.55 + 0.45 * rise))

        # Drift carregando / segurando sem engatar (com motivo).
        if getattr(player, "drifting", False):
            if now - self._drift_cue_last >= 0.45:
                self._drift_cue_last = now
                charge = min(1.0, float(
                    getattr(player, "drift_charge", 0.0) or 0.0)
                    / 1.90)
                actions.append((
                    "sound", "drift_charging", 0.0,
                    0.75 + 0.25 * charge))
        elif drift_held:
            if now - self._drift_fail_last >= 1.4:
                self._drift_fail_last = now
                actions.append(("sound", "drift_fail", 0.0, 0.9))
                if now - self._drift_fail_speech_last >= 7.0:
                    self._drift_fail_speech_last = now
                    actions.append((
                        "speak",
                        drift_fail_reason(
                            player, cue, brake=brake,
                            accelerate=accelerate, steer=steer),
                        False))

        # Pneu cantando enquanto derrapa.
        slide = float(getattr(player, "slide", 0.0) or 0.0)
        if slide > 0.25 and now - self._skid_last >= 0.9:
            self._skid_last = now
            curve = float(cue.get("current_curve") or 0.0)
            actions.append((
                "sound", "skid",
                max(-0.6, min(0.6, curve * 0.6)),
                0.55 + 0.45 * min(1.0, slide)))

        # Ré: bip próprio repetindo.
        if speed < -0.5 and now - self._reverse_last >= 1.1:
            self._reverse_last = now
            actions.append(("sound", "reverse_beep", 0.0, 0.8))

        # Whoosh de passagem/perto, um só, com teto.
        candidates = []
        for opponent in race.opponents:
            gap = opponent.distance - player.distance
            rel_lat = opponent.lateral - lateral
            previous = self._prev_gaps.get(opponent.name)
            self._prev_gaps[opponent.name] = gap
            passing = (previous is not None and previous != 0
                       and (previous < 0) != (gap < 0)
                       and abs(gap) < 12.0)
            if passing or abs(gap) <= 22.0:
                candidates.append((0 if passing else 1, abs(gap),
                                   opponent, gap, rel_lat, passing))
        if candidates:
            candidates.sort(key=lambda entry: (entry[0], entry[1]))
            _rank, nearest, opponent, gap, rel_lat, passing = \
                candidates[0]
            whoosh_interval = 1.0 if passing else \
                2.4 if nearest < 12.0 else 4.0
            if now - self._whoosh_last >= whoosh_interval and (
                    passing or now - self._whoosh_by_key.get(
                        opponent.name, -1e9) >= 8.0):
                self._whoosh_last = now
                self._whoosh_by_key[opponent.name] = now
                actions.append((
                    "sound", "opponent_pass",
                    max(-1.0, min(1.0, rel_lat)),
                    1.0 if passing else 0.7))
        return actions


def positional_pan_volume(rel_distance: float,
                          rel_lateral: float,
                          volume: float = 1.0) -> tuple:
    """Pan/volume comprimidos por distância (lei do cliente)."""
    pan = max(-1.0, min(1.0, float(rel_lateral)))
    distance = abs(float(rel_distance))
    attenuation = 1.0 / (1.0 + distance / 45.0)
    return pan, max(0.05, min(1.0, volume * attenuation))


def safe_name(value: Any, fallback: str = "oponente") -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()[:40]
    return fallback


def finite(value: Any, fallback: Optional[float] = None
           ) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return number if math.isfinite(number) else fallback
