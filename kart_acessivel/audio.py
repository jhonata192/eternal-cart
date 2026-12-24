"""Áudio acessível do jogo de kart: voz (TTS) e sons procedurais posicionais.

Este módulo é a única camada de áudio do jogo e foi pensado para jogadores
cegos: tudo que importa é comunicado por voz e por sons curtos, distintos e
com panorâmica estéreo (esquerda/direita), de modo que a direção de uma curva
ou de um objeto possa ser percebida só pelo ouvido.

Nenhum asset de terceiros é usado: todos os efeitos são sintetizados aqui,
amostra a amostra, a partir de ondas senoidais, quadradas, dente-de-serra e
ruído.

Degradação graciosa (headless): se não houver pygame, placa de som ou nenhum
sintetizador de voz instalado, nada aqui lança exceção nem trava o jogo --
``SoundBank`` vira um no-op seguro e ``Speech`` apenas guarda ``last_text``.

Voz e leitores de tela: ``Speech`` tenta, nesta ordem, (1)
``accessible_output2`` -- no Windows ele fala pelo NVDA quando o NVDA está
rodando (e cai para a SAPI quando não está); (2) speech-dispatcher no Linux
(módulo ``speechd`` ou comando ``spd-say``), que é o serviço de voz que o
Orca usa; (3) ``pyttsx3``; (4) ``espeak-ng``/``espeak``; (5) SAPI via
PowerShell no Windows; e (6) silêncio. ``Speech.backend_name`` diz qual
backend foi escolhido. A acessibilidade pode ser desligada com
``Speech.set_enabled(False)``; ``speak(..., force=True)`` fala mesmo assim,
para a primeira tela poder perguntar se o jogador quer acessibilidade.

Áudio posicional (3D simplificado de audiogame): :func:`positional_gain`
converte distância à frente/atrás e posição lateral em panorâmica e volume;
``SoundBank.play_positional`` e ``SoundBank.update_positional_engine`` usam
essa função para itens, ultrapassagens e motores de oponentes próximos.

Sons procedurais disponíveis em :class:`SoundBank` (ver também
``SOUND_DESCRIPTIONS``):

- ``"menu_move"``: bip curto e agudo que sobe de tom -- mover o foco no menu.
- ``"menu_select"``: dois bips ascendentes -- confirmar uma opção do menu.
- ``"menu_back"``: dois bips descendentes -- voltar atrás no menu.
- ``"countdown"``: bip grave e quadrado -- cada número da contagem regressiva.
- ``"go"``: acorde agudo e longo -- largada ("já!").
- ``"curve"``: bip senoidal curto cuja panorâmica indica o lado da curva
  (pan -1 = curva para a esquerda, pan +1 = curva para a direita).
- ``"item_box"``: arpejo brilhante de três notas -- pegou uma caixa de item.
- ``"item_used"``: varredura ascendente com ruído -- item foi usado.
- ``"turbo"``: varredura longa e grave-aguda com ruído -- turbo ativado.
- ``"collision"``: estrondo de ruído com batida grave -- bateu em algo.
- ``"offroad"``: ruído grave tremulante -- kart fora da pista (terra/grama).
- ``"lap"``: carrilhão de duas notas -- completou uma volta.
- ``"finish"``: fanfarra de quatro notas -- cruzou a linha de chegada.
- ``"position_up"``: três notas rápidas ascendentes -- ganhou posição.
- ``"position_down"``: três notas rápidas descendentes -- perdeu posição.
- ``"pause"``: dois bips quadrados médios -- jogo pausado/retomado.
- ``"error"``: zumbido grave quadrado -- ação inválida.
- ``"opponent_pass"``: whoosh de ruído que cresce e some -- um oponente
  passando ao lado (use com ``play_positional`` para indicar o lado).
- ``"item_near"``: dois pings agudos curtos -- há um item/caixa por perto
  (use com ``play_positional``: o lado e o volume dizem onde).
"""

from __future__ import annotations

import array
import math
import queue
import random
import shutil
import subprocess
import sys
import threading
import time

__all__ = [
    "generate_tone",
    "pan_pcm",
    "positional_gain",
    "Speech",
    "SoundBank",
    "SOUND_DESCRIPTIONS",
]

_SAMPLE_RATE = 44100
_MAX_SAMPLE = 32767

#: Descrição de cada som procedural, em português, para tutorial/README.
SOUND_DESCRIPTIONS = {
    "menu_move": "Bip curto que sobe de tom: mover o foco no menu.",
    "menu_select": "Dois bips ascendentes: confirmar uma opção do menu.",
    "menu_back": "Dois bips descendentes: voltar atrás no menu.",
    "countdown": "Bip grave: cada número da contagem regressiva da largada.",
    "go": "Acorde agudo e longo: largada, pode acelerar!",
    "curve": (
        "Bip curto com panorâmica: se soa à esquerda, a curva é para a "
        "esquerda; se soa à direita, a curva é para a direita. Quanto mais "
        "lateral o som, mais fechada a curva."
    ),
    "item_box": "Arpejo brilhante de três notas: pegou uma caixa de item.",
    "item_used": "Varredura ascendente com ruído: o item foi usado.",
    "turbo": "Varredura longa subindo de tom com ruído: turbo ativado.",
    "collision": "Estrondo de ruído com batida grave: colisão.",
    "offroad": "Ruído grave e tremulante: kart fora da pista.",
    "lap": "Carrilhão de duas notas: volta completada.",
    "finish": "Fanfarra de quatro notas: fim da corrida.",
    "position_up": "Três notas rápidas subindo: ganhou uma posição.",
    "position_down": "Três notas rápidas descendo: perdeu uma posição.",
    "pause": "Dois bips médios: jogo pausado ou retomado.",
    "error": "Zumbido grave: ação inválida.",
    "opponent_pass": (
        "Whoosh de vento que cresce e some: um oponente passando ao "
        "lado. Com áudio posicional, o lado do som é o lado da passagem "
        "e o volume diz a distância."
    ),
    "item_near": (
        "Dois pings agudos curtos: há um item ou caixa de item por "
        "perto. Com áudio posicional, o lado do som indica a direção "
        "e o volume, a distância."
    ),
}


def _clamp(value, low, high):
    return low if value < low else high if value > high else value


# ---------------------------------------------------------------------------
# Geração de PCM
# ---------------------------------------------------------------------------

def _pcm_to_array(pcm_bytes):
    """Converte bytes PCM 16-bit little-endian em ``array('h')``."""
    samples = array.array("h")
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable > 0:
        samples.frombytes(bytes(pcm_bytes[:usable]))
        if sys.byteorder != "little":
            samples.byteswap()
    return samples


def _array_to_pcm(samples):
    """Converte ``array('h')`` em bytes PCM 16-bit little-endian."""
    if sys.byteorder != "little":
        samples = array.array("h", samples)
        samples.byteswap()
    return samples.tobytes()


def _tone_pcm(freq, duration, sample_rate, volume, wave, slide_to, envelope):
    """Núcleo de :func:`generate_tone` (com opção de desligar o envelope)."""
    if duration <= 0 or sample_rate <= 0:
        return b""
    frames = int(round(duration * sample_rate))
    if frames <= 0:
        return b""
    volume = _clamp(float(volume), 0.0, 1.0)
    amplitude = volume * _MAX_SAMPLE

    # Envelope suave (ataque e liberação em cosseno elevado) anti-clique.
    attack = min(int(0.010 * sample_rate), frames // 4)
    release = min(int(0.025 * sample_rate), frames // 2)
    if not envelope:
        attack = release = 0

    start_freq = float(freq) if freq else 0.0
    end_freq = float(slide_to) if slide_to else start_freq
    # Deslize exponencial soa natural (oitavas em tempo igual).
    log_ratio = 0.0
    if start_freq > 0 and end_freq > 0 and end_freq != start_freq:
        log_ratio = math.log(end_freq / start_freq)

    # Ruído determinístico: o mesmo pedido gera sempre o mesmo som.
    rng = random.Random(0x4B415254 + int(start_freq * 10) + frames)

    samples = array.array("h", bytes(4 * frames))
    phase = 0.0
    two_pi = 2.0 * math.pi
    for i in range(frames):
        if log_ratio:
            current_freq = start_freq * math.exp(log_ratio * i / frames)
        else:
            current_freq = start_freq
        phase += two_pi * current_freq / sample_rate
        if phase >= two_pi:
            phase %= two_pi

        if wave == "square":
            value = 1.0 if phase < math.pi else -1.0
        elif wave == "saw":
            value = phase / math.pi - 1.0
        elif wave == "noise":
            value = rng.uniform(-1.0, 1.0)
        else:  # "sine" (e qualquer valor desconhecido cai aqui)
            value = math.sin(phase)

        gain = 1.0
        if attack and i < attack:
            gain = 0.5 - 0.5 * math.cos(math.pi * i / attack)
        elif release and i >= frames - release:
            gain = 0.5 + 0.5 * math.cos(
                math.pi * (i - (frames - release)) / release
            )

        sample = int(value * amplitude * gain)
        samples[2 * i] = sample
        samples[2 * i + 1] = sample
    return _array_to_pcm(samples)


def generate_tone(freq, duration, sample_rate=44100, volume=0.5,
                  wave="sine", slide_to=None):
    """Gera um tom procedural como PCM 16-bit estéreo (little-endian).

    O mesmo sinal vai para os dois canais; use :func:`pan_pcm` para
    posicioná-lo. Um envelope suave de ataque/liberação evita cliques.

    Args:
        freq: frequência inicial em Hz (ignorada para ``wave="noise"``).
        duration: duração em segundos.
        sample_rate: taxa de amostragem em Hz.
        volume: amplitude de 0.0 a 1.0.
        wave: ``"sine"``, ``"square"``, ``"saw"`` ou ``"noise"``.
        slide_to: se dado, a frequência desliza (exponencialmente) de
            ``freq`` até esse valor ao longo do tom -- útil para sirenes,
            turbos e bips de menu.

    Returns:
        ``bytes`` com ``round(duration * sample_rate)`` quadros estéreo,
        ou ``b""`` se a duração for nula/negativa.
    """
    return _tone_pcm(freq, duration, sample_rate, volume, wave, slide_to,
                     envelope=True)


def pan_pcm(pcm_bytes, pan):
    """Aplica panorâmica estéreo a PCM 16-bit estéreo.

    Args:
        pcm_bytes: áudio PCM 16-bit little-endian intercalado (L, R, L, R...).
        pan: -1.0 totalmente à esquerda, 0.0 centro (sinal inalterado),
            +1.0 totalmente à direita. Valores fora da faixa são limitados.

    Returns:
        Novos ``bytes`` com o mesmo comprimento (um eventual byte/quadro
        incompleto no fim é descartado). Lei linear: o canal do lado oposto
        é atenuado proporcionalmente, o que deixa a direção bem evidente
        para quem joga só pelo ouvido.
    """
    if not pcm_bytes:
        return b""
    pan = _clamp(float(pan), -1.0, 1.0)
    if pan == 0.0:
        usable = len(pcm_bytes) - (len(pcm_bytes) % 4)
        return bytes(pcm_bytes[:usable])
    left_gain = 1.0 if pan <= 0 else 1.0 - pan
    right_gain = 1.0 if pan >= 0 else 1.0 + pan
    samples = _pcm_to_array(pcm_bytes)
    frames = len(samples) // 2
    for i in range(frames):
        samples[2 * i] = int(samples[2 * i] * left_gain)
        samples[2 * i + 1] = int(samples[2 * i + 1] * right_gain)
    del samples[2 * frames:]
    return _array_to_pcm(samples)


#: Distância (metros) a partir da qual um som posicional fica inaudível.
POSITIONAL_MAX_DISTANCE = 80.0

#: Quanto um som atrás do jogador é atenuado em relação ao mesmo som à
#: frente, na mesma distância (atrás é mais baixo, mas ainda perceptível).
_POSITIONAL_BEHIND_FACTOR = 0.55


def positional_gain(rel_distance, rel_lateral):
    """Converte posição relativa em ``(pan, volume)`` -- áudio 3D simples.

    Função pura, sem estado nem áudio: é o coração do áudio posicional do
    jogo e pode ser testada headless.

    Args:
        rel_distance: distância em metros ao longo da pista, relativa ao
            jogador: positiva à frente, negativa atrás, 0 ao lado/na mesma
            posição longitudinal.
        rel_lateral: posição lateral relativa, de -1.0 (totalmente à
            esquerda do jogador) a +1.0 (totalmente à direita); valores
            fora da faixa são limitados.

    Returns:
        Tupla ``(pan, volume)`` com ``pan`` em -1.0..1.0 seguindo o lateral
        (esquerda soa à esquerda, direita soa à direita) e ``volume`` em
        0.0..1.0 caindo com a distância: 1.0 junto ao jogador, cerca de
        0,44 a 10 m, 0,25 a 20 m, 0,10 a 40 m e 0,0 a partir de ~80 m
        (inaudível). Na mesma distância, um som atrás soa mais baixo que
        um à frente (fator 0,55), para o jogador distinguir frente/atrás
        só pelo volume, já que fones estéreo não posicionam frente/atrás.
        Entradas inválidas (texto, ``None``, NaN) resultam em ``(0.0, 0.0)``
        ou são limitadas, nunca em exceção.
    """
    try:
        distance = float(rel_distance)
        lateral = float(rel_lateral)
    except (TypeError, ValueError):
        return (0.0, 0.0)
    if math.isnan(distance):
        return (0.0, 0.0)
    if math.isnan(lateral):
        lateral = 0.0
    pan = _clamp(lateral, -1.0, 1.0)
    magnitude = abs(distance)
    if magnitude >= POSITIONAL_MAX_DISTANCE:
        return (pan, 0.0)
    # Queda por distância (inverso suave) com afunilamento até zero em
    # 80 m, para não haver corte brusco de audível para silêncio.
    volume = (1.0 - magnitude / POSITIONAL_MAX_DISTANCE) / (
        1.0 + magnitude / 10.0
    )
    if distance < 0:
        volume *= _POSITIONAL_BEHIND_FACTOR
    return (pan, _clamp(volume, 0.0, 1.0))


# ---------------------------------------------------------------------------
# Construção dos efeitos (sequências, acordes e texturas)
# ---------------------------------------------------------------------------

def _sequence(*parts):
    """Concatena trechos de PCM (notas em sequência / silêncios)."""
    return b"".join(parts)


def _silence(duration, sample_rate=_SAMPLE_RATE):
    return bytes(4 * int(round(duration * sample_rate)))


def _mix(*parts):
    """Soma trechos de PCM alinhados ao início (acordes/texturas)."""
    if not parts:
        return b""
    arrays = [_pcm_to_array(part) for part in parts]
    length = max(len(a) for a in arrays)
    mixed = array.array("h", bytes(2 * length))
    for i in range(length):
        total = 0
        for a in arrays:
            if i < len(a):
                total += a[i]
        mixed[i] = _clamp(total, -_MAX_SAMPLE, _MAX_SAMPLE)
    return _array_to_pcm(mixed)


def _apply_decay(pcm_bytes, power=2.0):
    """Faz a amplitude cair ao longo do som (estrondo, batida)."""
    samples = _pcm_to_array(pcm_bytes)
    frames = len(samples) // 2
    if frames == 0:
        return pcm_bytes
    for i in range(frames):
        gain = (1.0 - i / frames) ** power
        samples[2 * i] = int(samples[2 * i] * gain)
        samples[2 * i + 1] = int(samples[2 * i + 1] * gain)
    return _array_to_pcm(samples)


def _apply_tremolo(pcm_bytes, rate_hz=13.0, depth=0.55):
    """Modula a amplitude (textura de terra/grama sob as rodas)."""
    samples = _pcm_to_array(pcm_bytes)
    frames = len(samples) // 2
    for i in range(frames):
        gain = 1.0 - depth * (
            0.5 + 0.5 * math.sin(2.0 * math.pi * rate_hz * i / _SAMPLE_RATE)
        )
        samples[2 * i] = int(samples[2 * i] * gain)
        samples[2 * i + 1] = int(samples[2 * i + 1] * gain)
    return _array_to_pcm(samples)


def _apply_swell(pcm_bytes):
    """Envelope de whoosh: cresce até o meio e some no fim (passagem)."""
    samples = _pcm_to_array(pcm_bytes)
    frames = len(samples) // 2
    if frames == 0:
        return pcm_bytes
    for i in range(frames):
        gain = math.sin(math.pi * i / frames) ** 1.5
        samples[2 * i] = int(samples[2 * i] * gain)
        samples[2 * i + 1] = int(samples[2 * i + 1] * gain)
    return _array_to_pcm(samples)


def _build_sound_bank():
    """Pré-gera o PCM de todos os efeitos (uma única vez por processo)."""
    sr = _SAMPLE_RATE
    tone = generate_tone
    sounds = {}

    # Menu: bips senoidais limpos, direção do deslize = direção da ação.
    sounds["menu_move"] = tone(660, 0.07, sr, 0.45, "sine", slide_to=880)
    sounds["menu_select"] = _sequence(
        tone(880, 0.08, sr, 0.5, "sine"),
        tone(1318, 0.14, sr, 0.5, "sine"),
    )
    sounds["menu_back"] = _sequence(
        tone(660, 0.08, sr, 0.5, "sine"),
        tone(440, 0.14, sr, 0.5, "sine"),
    )

    # Largada: bip grave quadrado x acorde agudo longo -- inconfundíveis.
    sounds["countdown"] = tone(440, 0.20, sr, 0.55, "square")
    sounds["go"] = _mix(
        tone(880, 0.50, sr, 0.45, "sine"),
        tone(1318, 0.50, sr, 0.30, "sine"),
        tone(880, 0.50, sr, 0.18, "square"),
    )

    # Curva: bip curto e puro; quem carrega a informação é a panorâmica.
    sounds["curve"] = tone(988, 0.13, sr, 0.55, "sine", slide_to=1244)

    # Itens: arpejo brilhante ao pegar; varredura com ruído ao usar.
    sounds["item_box"] = _sequence(
        tone(1046, 0.07, sr, 0.5, "sine"),
        tone(1318, 0.07, sr, 0.5, "sine"),
        tone(1568, 0.16, sr, 0.5, "sine"),
    )
    sounds["item_used"] = _mix(
        tone(300, 0.28, sr, 0.45, "saw", slide_to=900),
        tone(0, 0.28, sr, 0.15, "noise"),
    )
    sounds["turbo"] = _mix(
        tone(180, 0.65, sr, 0.5, "saw", slide_to=1250),
        tone(0, 0.65, sr, 0.18, "noise"),
    )

    # Impacto e terreno: ruído grave, com decaimento ou tremolo.
    sounds["collision"] = _apply_decay(_mix(
        tone(0, 0.35, sr, 0.7, "noise"),
        tone(85, 0.35, sr, 0.65, "sine", slide_to=45),
    ))
    sounds["offroad"] = _apply_tremolo(
        tone(0, 0.45, sr, 0.5, "noise"), rate_hz=13.0, depth=0.55
    )

    # Progresso da corrida.
    sounds["lap"] = _sequence(
        tone(784, 0.14, sr, 0.5, "sine"),
        tone(1046, 0.22, sr, 0.5, "sine"),
    )
    sounds["finish"] = _sequence(
        tone(523, 0.13, sr, 0.5, "square"),
        tone(659, 0.13, sr, 0.5, "square"),
        tone(784, 0.13, sr, 0.5, "square"),
        _mix(
            tone(1046, 0.45, sr, 0.45, "square"),
            tone(784, 0.45, sr, 0.25, "sine"),
            tone(523, 0.45, sr, 0.25, "sine"),
        ),
    )
    sounds["position_up"] = _sequence(
        tone(659, 0.07, sr, 0.5, "sine"),
        tone(880, 0.07, sr, 0.5, "sine"),
        tone(1174, 0.13, sr, 0.5, "sine"),
    )
    sounds["position_down"] = _sequence(
        tone(880, 0.07, sr, 0.5, "sine"),
        tone(659, 0.07, sr, 0.5, "sine"),
        tone(494, 0.13, sr, 0.5, "sine"),
    )

    # Sistema.
    sounds["pause"] = _sequence(
        tone(523, 0.10, sr, 0.45, "square"),
        _silence(0.06, sr),
        tone(523, 0.10, sr, 0.45, "square"),
    )
    sounds["error"] = _sequence(
        tone(165, 0.16, sr, 0.5, "square"),
        _silence(0.05, sr),
        tone(165, 0.20, sr, 0.5, "square"),
    )

    # Posicionais: quem carrega a informação é pan/volume (play_positional).
    # Oponente passando: whoosh de ruído com um deslize descendente leve
    # (efeito Doppler simplificado de algo que se afasta).
    sounds["opponent_pass"] = _apply_swell(_mix(
        tone(0, 0.55, sr, 0.55, "noise"),
        tone(700, 0.55, sr, 0.16, "saw", slide_to=320),
    ))
    # Item por perto: dois pings agudos e curtos, mais discretos que o
    # arpejo de pegar a caixa, para poder repetir como "radar".
    sounds["item_near"] = _sequence(
        tone(1568, 0.06, sr, 0.35, "sine"),
        _silence(0.05, sr),
        tone(1568, 0.09, sr, 0.35, "sine"),
    )
    return sounds


_SOUND_CACHE = None
_SOUND_CACHE_LOCK = threading.Lock()


def _sound_pcm():
    """Retorna o dicionário nome -> PCM, gerando-o na primeira chamada."""
    global _SOUND_CACHE
    if _SOUND_CACHE is None:
        with _SOUND_CACHE_LOCK:
            if _SOUND_CACHE is None:
                _SOUND_CACHE = _build_sound_bank()
    return _SOUND_CACHE


def _engine_loop_pcm(speed_ratio):
    """Loop contínuo do motor: fundamental grave + harmônico, sem envelope.

    A frequência sobe com ``speed_ratio`` (0 = marcha lenta, 1 = velocidade
    máxima). O loop tem um número inteiro de ciclos, então emenda sem clique.
    """
    ratio = _clamp(float(speed_ratio), 0.0, 1.0)
    freq = 52.0 + 185.0 * (ratio ** 1.15)
    cycles = max(4, int(round(freq * 0.25)))
    duration = cycles / freq
    return _mix(
        _tone_pcm(freq, duration, _SAMPLE_RATE, 0.42, "saw", None,
                  envelope=False),
        _tone_pcm(freq * 2, duration, _SAMPLE_RATE, 0.20, "square", None,
                  envelope=False),
        _tone_pcm(freq * 0.5, duration, _SAMPLE_RATE, 0.30, "sine", None,
                  envelope=False),
    )


# ---------------------------------------------------------------------------
# Voz (TTS)
# ---------------------------------------------------------------------------

class Speech:
    """Fala textos sem bloquear o jogo (fila + thread dedicada).

    Backends, nesta ordem (o primeiro disponível vence; se ele falhar ao
    falar, é descartado e o próximo assume, inclusive para o mesmo texto):

    1. ``accessible_output2`` (``backend_name == "accessible_output2"``),
       se o pacote estiver instalado. No Windows, a saída automática dele
       fala pelo **NVDA** quando o NVDA está rodando -- ou seja, com a voz,
       velocidade e volume que o jogador já configurou no leitor -- e cai
       para a SAPI do Windows quando o NVDA está fechado. Import preguiçoso
       e protegido: sem o pacote, este backend simplesmente não existe.
    2. **speech-dispatcher** no Linux (``"speech-dispatcher"``): módulo
       ``speechd`` se importável, senão o comando ``spd-say``. É o serviço
       de voz que o **Orca** usa, então a fala sai pelo sintetizador que o
       jogador já tem configurado no sistema (pedimos ``pt-BR``). Note que
       o texto não vai "para o Orca" em si: vai para o mesmo
       speech-dispatcher que o Orca usa, numa conexão própria do jogo.
    3. ``pyttsx3`` (``"pyttsx3"``): SAPI no Windows, espeak no Linux.
    4. ``espeak-ng``/``espeak`` (``"espeak"``), comando do sistema.
    5. SAPI via PowerShell no Windows (``"sapi"``); no macOS, ``say``.
    6. Fallback silencioso (``"none"``): só guarda :attr:`last_text`.

    Nenhum método lança exceção por falta de TTS/leitor nem bloqueia
    esperando a fala terminar. O que só dá para confirmar com os leitores
    reais, numa máquina de verdade: se o NVDA está rodando e aceita a fala
    do ``accessible_output2`` (DLL do NVDA, versão, voz configurada), se o
    speech-dispatcher está no ar com um sintetizador em português para o
    Orca, e como cada leitor trata ``interrupt``/fila (quem manda na fila
    é o leitor, não o jogo). Headless, só confirmamos a ordem de escolha,
    o fallback e que nada trava.

    Acessibilidade desligável: com :meth:`set_enabled` ``(False)``,
    :meth:`speak` não fala (mas guarda ``last_text``), exceto com
    ``force=True`` -- pensado para a primeira tela, que precisa falar
    mesmo com a acessibilidade desligada para perguntar se o jogador a
    quer ligada.

    Attributes:
        available: ``True`` se algum backend de voz foi encontrado.
        backend_name: nome do backend em uso (ver lista acima). É o
            candidato escolhido na criação; se ele falhar na primeira
            fala, ``backend_name`` passa a refletir o próximo backend.
        enabled: ``True`` se a fala de acessibilidade está ligada.
        last_text: último texto passado a :meth:`speak` (útil para testes e
            para depurar sem som).
    """

    def __init__(self, rate=180, volume=1.0):
        """Cria o falante. ``rate`` em palavras/minuto; ``volume`` 0.0-1.0.

        ``rate``/``volume`` valem para os backends que aceitam ajuste
        (speech-dispatcher, pyttsx3, espeak, SAPI). Com NVDA via
        ``accessible_output2``, quem manda é a configuração do próprio
        leitor de tela do jogador, como deve ser.
        """
        self._rate = self._valid_rate(rate)
        try:
            self._volume = _clamp(float(volume), 0.0, 1.0)
        except (TypeError, ValueError):
            self._volume = 1.0
        self.last_text = ""
        self._enabled = True
        self._queue = queue.Queue()
        self._lock = threading.Lock()
        self._current_proc = None
        self._engine = None
        # 1) accessible_output2 (NVDA/SAPI no Windows). Só importamos a
        # classe aqui; a saída em si nasce na thread de voz, no 1º uso.
        self._ao2_auto_class = self._import_accessible_output2()
        self._ao2_output = None
        # 2) speech-dispatcher (Orca) -- só faz sentido no Linux.
        on_linux = sys.platform.startswith("linux")
        self._speechd = self._import_optional("speechd") if on_linux else None
        self._speechd_client = None
        self._spd_say = shutil.which("spd-say") if on_linux else None
        # 3) pyttsx3.
        self._pyttsx3 = self._import_pyttsx3()
        self._pyttsx3_failed = False
        # 4) espeak-ng/espeak; 5) SAPI (Windows) / say (macOS).
        self._espeak_command = shutil.which("espeak-ng") or shutil.which(
            "espeak"
        )
        self._sapi_command = (
            shutil.which("powershell")
            if sys.platform.startswith("win") else None
        )
        self._say_command_name = (
            shutil.which("say") if sys.platform == "darwin" else None
        )
        self._backends = []
        if self._ao2_auto_class is not None:
            self._backends.append("accessible_output2")
        if self._speechd is not None or self._spd_say:
            self._backends.append("speech-dispatcher")
        if self._pyttsx3 is not None:
            self._backends.append("pyttsx3")
        if self._espeak_command:
            self._backends.append("espeak")
        if self._sapi_command:
            self._backends.append("sapi")
        if self._say_command_name:
            self._backends.append("say")
        self.backend_name = self._backends[0] if self._backends else "none"
        self.available = bool(self._backends)
        # Atributo legado: primeiro comando de sistema disponível.
        self._command = (
            self._spd_say or self._espeak_command
            or self._sapi_command or self._say_command_name
        )
        self._speaking = False
        self._thread = threading.Thread(
            target=self._worker, name="kart-speech", daemon=True
        )
        self._thread.start()

    # -- API pública -------------------------------------------------------

    @property
    def enabled(self):
        """``True`` se a fala de acessibilidade está ligada."""
        return self._enabled

    @enabled.setter
    def enabled(self, value):
        self.set_enabled(value)

    def set_enabled(self, enabled):
        """Liga/desliga a fala de acessibilidade; retorna o novo estado.

        Desligar também para a fala atual e esvazia a fila -- quem desligou
        a acessibilidade não quer ouvir o resto do que estava enfileirado.
        Mesmo desligado, :meth:`speak` com ``force=True`` continua falando
        (primeira tela de acessibilidade).
        """
        self._enabled = bool(enabled)
        if not self._enabled:
            self._clear_queue()
            self._interrupt_current()
        return self._enabled

    def speak(self, text, interrupt=False, force=False):
        """Enfileira ``text`` para ser falado; retorna imediatamente.

        Com ``interrupt=True``, descarta o que estava na fila e interrompe a
        fala atual -- ideal para avisos urgentes (curva, colisão, posição).

        Se a acessibilidade estiver desligada (:meth:`set_enabled`) e
        ``force`` for ``False``, não fala nada: guarda o texto em
        :attr:`last_text` e retorna ``False``. Com ``force=True`` fala
        mesmo desligado -- é assim que a primeira tela pergunta se o
        jogador quer a acessibilidade ligada. Retorna ``True`` quando o
        texto foi enfileirado para fala.
        """
        text = "" if text is None else str(text).strip()
        if not text:
            return False
        self.last_text = text
        if not self._enabled and not force:
            return False
        if interrupt:
            self._clear_queue()
            self._interrupt_current()
        self._queue.put((text, bool(interrupt), bool(force)))
        return True

    def set_rate(self, rate):
        """Define a velocidade da fala (palavras/minuto, 60-450)."""
        self._rate = self._valid_rate(rate)

    def set_volume(self, volume):
        """Define o volume da voz (0.0-1.0); vale da próxima fala em diante."""
        try:
            self._volume = _clamp(float(volume), 0.0, 1.0)
        except (TypeError, ValueError):
            pass

    def stop(self):
        """Para a fala atual e esvazia a fila (o falante segue utilizável)."""
        self._clear_queue()
        self._interrupt_current()

    def shutdown(self):
        """Encerra a thread de voz. Opcional: a thread é daemon."""
        self.stop()
        self._queue.put(None)

    @property
    def is_speaking(self):
        """``True`` enquanto uma fala está sendo produzida."""
        return self._speaking

    # -- detecção de backend ----------------------------------------------

    @staticmethod
    def _valid_rate(rate):
        try:
            return int(_clamp(float(rate), 60, 450))
        except (TypeError, ValueError):
            return 180

    @staticmethod
    def _import_optional(name):
        """Importa um módulo opcional; ``None`` se ausente/quebrado."""
        try:
            return __import__(name)
        except Exception:
            return None

    @staticmethod
    def _import_accessible_output2():
        """Classe ``Auto`` do accessible_output2, ou ``None``.

        Import preguiçoso e protegido: o pacote é opcional e, dependendo
        da plataforma, pode nem ter saída utilizável (sem NVDA/SAPI, a
        saída automática se declara inativa e caímos para o próximo
        backend na primeira fala).
        """
        try:
            from accessible_output2.outputs.auto import Auto
            return Auto
        except Exception:
            return None

    @staticmethod
    def _import_pyttsx3():
        try:
            import pyttsx3  # import preguiçoso: é opcional
            return pyttsx3
        except Exception:
            return None

    @staticmethod
    def _find_system_command():
        """Primeiro comando de voz do sistema, na ordem dos backends."""
        if sys.platform.startswith("win"):
            return "powershell" if shutil.which("powershell") else None
        for name in ("spd-say", "espeak-ng", "espeak", "say"):
            if shutil.which(name):
                return name
        return None

    # -- thread trabalhadora ----------------------------------------------

    def _clear_queue(self):
        try:
            while True:
                self._queue.get_nowait()
                self._queue.task_done()
        except queue.Empty:
            pass

    def _interrupt_current(self):
        with self._lock:
            proc = self._current_proc
            engine = self._engine
            ao2_output = self._ao2_output
            speechd_client = self._speechd_client
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass
        if ao2_output is not None:
            # NVDA/SAPI via accessible_output2: "silence" é o método de
            # calar a saída; algumas saídas só têm "stop".
            for method_name in ("silence", "stop"):
                method = getattr(ao2_output, method_name, None)
                if callable(method):
                    try:
                        method()
                    except Exception:
                        pass
                    break
        if speechd_client is not None:
            # Cancela também o que o speech-dispatcher (Orca) já enfileirou
            # do nosso lado; a fila do próprio Orca não é afetada.
            try:
                speechd_client.cancel()
            except Exception:
                pass

    def _worker(self):
        while True:
            item = self._queue.get()
            try:
                if item is None:  # sentinela de shutdown
                    return
                if isinstance(item, tuple):
                    text, interrupt, force = item
                else:  # compatibilidade: texto puro enfileirado
                    text, interrupt, force = item, False, False
                if not self._enabled and not force:
                    continue  # desligaram a acessibilidade com a fila cheia
                self._speaking = True
                try:
                    self._say(text, interrupt)
                except Exception:
                    # Backend quebrou: degrada para o próximo/silencioso,
                    # sem travar a thread nem o jogo.
                    self.available = bool(self._backends)
                    self.backend_name = (
                        self._backends[0] if self._backends else "none"
                    )
            finally:
                self._speaking = False
                self._queue.task_done()

    def _say(self, text, interrupt=False):
        """Fala ``text`` pelo primeiro backend que funcionar.

        Backend que falha é descartado para o resto da sessão e o próximo
        tenta o mesmo texto -- assim, por exemplo, um
        ``accessible_output2`` instalado mas sem NVDA/SAPI utilizável não
        deixa o jogador sem voz, e um speech-dispatcher fora do ar cai
        para pyttsx3/espeak. Atualiza :attr:`backend_name`/:attr:`available`.
        """
        while self._backends:
            backend = self._backends[0]
            self.backend_name = backend
            try:
                if backend == "accessible_output2":
                    ok = self._say_accessible_output2(text, interrupt)
                elif backend == "speech-dispatcher":
                    ok = self._say_speech_dispatcher(text, interrupt)
                elif backend == "pyttsx3":
                    ok = (
                        not self._pyttsx3_failed
                        and self._say_pyttsx3(text)
                    )
                    if not ok:
                        self._pyttsx3_failed = True
                elif backend == "espeak":
                    ok = self._say_command(text, self._espeak_command)
                elif backend == "sapi":
                    ok = self._say_command(text, self._sapi_command)
                elif backend == "say":
                    ok = self._say_command(text, self._say_command_name)
                else:
                    ok = False
            except Exception:
                ok = False
            if ok:
                self.available = True
                return True
            self._backends.pop(0)
            self._forget_backend(backend)
        # Sem backend: fallback silencioso (last_text já foi guardado).
        self.backend_name = "none"
        self.available = False
        return False

    def _forget_backend(self, backend):
        """Descarta os objetos de um backend que falhou (sem vazar conexão)."""
        if backend == "accessible_output2":
            with self._lock:
                self._ao2_output = None
        elif backend == "speech-dispatcher":
            with self._lock:
                client, self._speechd_client = self._speechd_client, None
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
        elif backend == "pyttsx3":
            with self._lock:
                self._engine = None

    def _say_accessible_output2(self, text, interrupt=False):
        """Fala pelo accessible_output2 (NVDA se rodando, senão SAPI).

        A saída nasce aqui, na thread de voz, no primeiro uso. Se ela se
        declarar inativa (``is_active()`` falso: nenhum leitor/SAPI
        utilizável nesta máquina), retorna ``False`` para o próximo
        backend assumir. Velocidade/volume são os do leitor do jogador.
        """
        try:
            if self._ao2_output is None:
                output = self._ao2_auto_class()
                is_active = getattr(output, "is_active", None)
                if callable(is_active) and not is_active():
                    return False
                with self._lock:
                    self._ao2_output = output
            try:
                result = self._ao2_output.speak(text, interrupt=interrupt)
            except TypeError:
                result = self._ao2_output.speak(text)
            # Algumas saídas retornam False em caso de falha; None/True é
            # sucesso (a fila, daí em diante, é do leitor de tela).
            return result is not False
        except Exception:
            return False

    def _say_speech_dispatcher(self, text, interrupt=False):
        """Fala pelo speech-dispatcher (o serviço de voz do Orca).

        Tenta o módulo ``speechd`` (conexão própria do jogo, pedindo
        pt-BR) e, se ele falhar, o comando ``spd-say``. A fala é
        enfileirada pelo próprio speech-dispatcher; ``interrupt`` cancela
        o que ele ainda tinha nosso na fila.
        """
        if self._speechd is not None:
            try:
                if self._speechd_client is None:
                    client = self._speechd.SSIPClient("Eternal Cart")
                    with self._lock:
                        self._speechd_client = client
                    try:
                        client.set_language("pt-BR")
                    except Exception:
                        pass
                client = self._speechd_client
                if interrupt:
                    try:
                        client.cancel()
                    except Exception:
                        pass
                # Ajustes na escala do speech-dispatcher (-100..100);
                # se o sintetizador não aceitar algum, fala mesmo assim.
                for setter, value in (
                    ("set_rate", int(_clamp((self._rate - 180) / 2,
                                            -100, 100))),
                    ("set_volume", int(self._volume * 200 - 100)),
                ):
                    try:
                        getattr(client, setter)(value)
                    except Exception:
                        pass
                client.speak(text)
                return True
            except Exception:
                with self._lock:
                    client, self._speechd_client = (
                        self._speechd_client, None
                    )
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
                # Cai para o spd-say abaixo, ainda neste backend.
        if self._spd_say:
            return self._say_command(text, self._spd_say)
        return False

    def _say_pyttsx3(self, text):
        try:
            if self._engine is None:
                # O engine nasce na thread de voz (pyttsx3 é sensível a isso).
                self._engine = self._pyttsx3.init()
                self._pick_portuguese_voice(self._engine)
            with self._lock:
                engine = self._engine
            engine.setProperty("rate", self._rate)
            engine.setProperty("volume", self._volume)
            engine.say(text)
            engine.runAndWait()
            return True
        except Exception:
            with self._lock:
                self._engine = None
            return False

    @staticmethod
    def _pick_portuguese_voice(engine):
        try:
            for voice in engine.getProperty("voices") or []:
                haystack = " ".join(
                    str(getattr(voice, attr, ""))
                    for attr in ("id", "name", "languages")
                ).lower()
                if any(tag in haystack for tag in
                       ("pt-br", "pt_br", "portugu", "brazil", "brasil")):
                    engine.setProperty("voice", voice.id)
                    return
        except Exception:
            pass

    def _command_args(self, text, portuguese=True, command=None):
        """Monta o comando do sistema para falar ``text``.

        Retorna ``(argv, stdin_text)``; o texto vai por stdin no Windows
        para não haver problema de aspas/injeção no PowerShell. ``command``
        pode ser nome ou caminho completo (``shutil.which`` devolve o
        caminho); a comparação é pelo nome do executável.
        """
        command = command or self._command
        name = (
            str(command).replace("\\", "/").rsplit("/", 1)[-1].lower()
        )
        if name.endswith(".exe"):
            name = name[:-4]
        safe_text = (" " + text) if text.startswith("-") else text
        rate, volume = self._rate, self._volume
        if name in ("espeak-ng", "espeak"):
            args = [command, "-s", str(rate),
                    "-a", str(int(volume * 200))]
            if portuguese:
                args += ["-v", "pt-br"]
            return args + [safe_text], None
        if name == "spd-say":
            args = [command,
                    "-r", str(int(_clamp((rate - 180) / 2, -100, 100))),
                    "-i", str(int(volume * 200 - 100))]
            if portuguese:
                args += ["-l", "pt-BR"]
            return args + [safe_text], None
        if name == "say":  # macOS
            args = [command, "-r", str(rate)]
            if portuguese:
                args += ["-v", "Luciana"]
            return args + [safe_text], None
        # Windows: SAPI via PowerShell, texto lido do stdin.
        sapi_rate = int(_clamp((rate - 180) / 30, -10, 10))
        script = (
            "$t=[Console]::In.ReadToEnd();"
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            "$s.Rate=%d;$s.Volume=%d;$s.Speak($t)"
            % (sapi_rate, int(volume * 100))
        )
        return ([command or "powershell", "-NoProfile", "-NonInteractive",
                 "-Command", script], text)

    def _say_command(self, text, command=None):
        """Fala via comando do sistema; ``True`` se falou (ou foi calado).

        Retorna ``False`` só em falha de verdade, para o próximo backend
        poder tentar o mesmo texto. Interrupção intencional (processo
        encerrado por sinal) conta como ``True``: repetir a fala por outro
        backend seria justamente o que o interrupt queria evitar.
        """
        command = command or self._command
        if not command:
            return False
        # Tenta voz em português; se ela não existir, repete com a padrão.
        for portuguese in (True, False):
            args, stdin_text = self._command_args(text, portuguese, command)
            try:
                proc = subprocess.Popen(
                    args,
                    stdin=subprocess.PIPE if stdin_text is not None
                    else subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                return False
            with self._lock:
                self._current_proc = proc
            try:
                proc.communicate(
                    input=stdin_text.encode("utf-8")
                    if stdin_text is not None else None
                )
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            finally:
                with self._lock:
                    if self._current_proc is proc:
                        self._current_proc = None
            if proc.returncode == 0:
                return True
            if proc.returncode is not None and proc.returncode < 0:
                # Encerrado por sinal: foi interrupção intencional, não
                # repete nem cai para outro backend.
                return True
            # Código != 0 com voz pt: tenta de novo sem especificar a voz;
            # falhando também, o próximo backend tenta o mesmo texto.
            if not portuguese:
                return False
        return False


# ---------------------------------------------------------------------------
# Efeitos sonoros posicionais
# ---------------------------------------------------------------------------

class SoundBank:
    """Toca os efeitos procedurais via ``pygame.mixer`` (se houver).

    O pygame é importado preguiçosamente dentro da classe; sem pygame ou sem
    placa de som, todos os métodos viram no-ops seguros e :attr:`available`
    fica ``False``. Os sons são pré-gerados uma única vez por processo.

    Áudio posicional: :meth:`play_positional` toca um efeito já com o
    pan/volume de :func:`positional_gain` (item perto, oponente passando),
    e :meth:`update_positional_engine` mantém o motor contínuo de até
    :attr:`MAX_POSITIONAL_ENGINES` oponentes próximos, cada um no seu
    canal reservado -- sem vazar canais: oponente longe demais ou parado
    com :meth:`stop_positional_engine` libera o canal, e um oponente novo
    só rouba canal de um mais distante (mais baixo), nunca de um próximo.

    Attributes:
        available: ``True`` se o mixer do pygame inicializou.
        last_positional: ``(nome, pan, volume)`` do último
            :meth:`play_positional` (útil para testes headless).
    """

    #: Máximo de motores de oponentes posicionais simultâneos (canais 1-4
    #: do mixer; o canal 0 é o motor do jogador).
    MAX_POSITIONAL_ENGINES = 4

    def __init__(self, volume=1.0):
        """Cria o banco de sons. ``volume`` é o volume mestre (0.0-1.0)."""
        self._volume = _clamp(float(volume), 0.0, 1.0) \
            if isinstance(volume, (int, float)) else 1.0
        self._sounds_pcm = _sound_pcm()
        self._pygame = None
        self._sound_cache = {}
        self._engine_channel = None
        self._engine_running = False
        self._engine_ratio = None
        self._engine_pan = 0.0
        self._engine_last_update = 0.0
        # key -> {channel, channel_index, ratio, pan, gain, last_update}
        self._positional_engines = {}
        self.last_positional = None
        self.available = self._init_mixer()

    # -- inicialização -----------------------------------------------------

    def _init_mixer(self):
        try:
            import pygame  # import preguiçoso: é opcional
        except Exception:
            return False
        try:
            current = pygame.mixer.get_init()
            if current is None:
                pygame.mixer.init(frequency=_SAMPLE_RATE, size=-16,
                                  channels=2, buffer=512)
            elif current[0] != _SAMPLE_RATE or current[2] != 2:
                # Nosso PCM é 44100 Hz estéreo; realinha o mixer a ele.
                pygame.mixer.quit()
                pygame.mixer.init(frequency=_SAMPLE_RATE, size=-16,
                                  channels=2, buffer=512)
            if pygame.mixer.get_init() is None:
                return False
            try:
                if pygame.mixer.get_num_channels() < 16:
                    pygame.mixer.set_num_channels(16)
                # Canal 0 = motor do jogador; 1-4 = motores posicionais
                # de oponentes. Reservados para os efeitos comuns (play)
                # nunca roubarem esses canais.
                pygame.mixer.reserve_channels(
                    1 + self.MAX_POSITIONAL_ENGINES
                )
            except Exception:
                pass
            self._pygame = pygame
            return True
        except Exception:
            self._pygame = None
            return False

    # -- API pública -------------------------------------------------------

    def play(self, name, pan=0.0, volume=1.0):
        """Toca o efeito ``name`` com panorâmica e volume próprios.

        ``pan`` -1.0 (esquerda) a +1.0 (direita) -- é assim que o som
        ``"curve"`` indica o lado da curva. Nome desconhecido ou ausência
        de áudio: no-op. Retorna ``True`` se o som foi disparado.
        """
        pcm = self._sounds_pcm.get(name)
        if pcm is None or not self.available:
            return False
        try:
            pan = _clamp(float(pan), -1.0, 1.0)
            level = self._volume * _clamp(float(volume), 0.0, 1.0)
            sound = self._get_sound(name, pcm, pan)
            if sound is None:
                return False
            channel = sound.play()
            if channel is not None:
                channel.set_volume(level)
            return True
        except Exception:
            return False

    def play_positional(self, name, rel_distance, rel_lateral, volume=1.0):
        """Toca ``name`` posicionado em relação ao jogador (áudio 3D).

        ``rel_distance`` em metros à frente (+) / atrás (-);
        ``rel_lateral`` de -1.0 (esquerda) a +1.0 (direita). Pan e volume
        vêm de :func:`positional_gain`: o lado do som é o lado do objeto,
        o volume cai com a distância, atrás soa mais baixo que à frente e
        a partir de ~80 m não toca (retorna ``False``). ``volume`` é um
        multiplicador extra (0.0-1.0) sobre o volume posicional. Exemplos:
        ``play_positional("item_near", 12, -0.6)`` -- item à frente, à
        esquerda; ``play_positional("opponent_pass", -2, 0.9)`` -- oponente
        passando pela direita, um pouco atrás. Sem áudio (headless),
        retorna ``False`` como :meth:`play`, mas guarda o cálculo em
        :attr:`last_positional`.
        """
        pan, gain = positional_gain(rel_distance, rel_lateral)
        self.last_positional = (name, pan, gain)
        if gain <= 0.0:
            return False
        try:
            level = _clamp(float(volume), 0.0, 1.0) * gain
        except (TypeError, ValueError):
            return False
        return self.play(name, pan=pan, volume=level)

    def set_volume(self, volume):
        """Define o volume mestre dos efeitos (0.0-1.0), inclusive o motor."""
        try:
            self._volume = _clamp(float(volume), 0.0, 1.0)
        except (TypeError, ValueError):
            return
        if self._engine_channel is not None:
            try:
                self._engine_channel.set_volume(self._volume * 0.8)
            except Exception:
                pass
        for entry in self._positional_engines.values():
            self._apply_positional_volume(entry)

    def start_engine(self):
        """Liga o som contínuo do motor (marcha lenta até o 1º update)."""
        if not self.available:
            self._engine_running = True  # estado lógico, mesmo sem áudio
            return
        self._engine_running = True
        self._engine_ratio = None  # força regenerar o loop
        self.update_engine(0.0, self._engine_pan)

    def update_engine(self, speed_ratio, pan=0.0):
        """Atualiza o motor: tom sobe com ``speed_ratio`` (0.0-1.0).

        ``pan`` posiciona o motor (ex.: levemente para o lado da curva).
        Se o motor ainda não foi ligado, liga. Chamadas repetidas com
        valores quase iguais são ignoradas para não picotar o loop.
        """
        try:
            ratio = _clamp(float(speed_ratio), 0.0, 1.0)
            pan = _clamp(float(pan), -1.0, 1.0)
        except (TypeError, ValueError):
            return
        self._engine_running = True
        if not self.available:
            self._engine_ratio, self._engine_pan = ratio, pan
            return
        now = time.monotonic()
        if (self._engine_ratio is not None
                and abs(ratio - self._engine_ratio) < 0.02
                and abs(pan - self._engine_pan) < 0.05
                and self._engine_channel is not None
                and self._engine_channel.get_busy()):
            return
        if (self._engine_ratio is not None
                and now - self._engine_last_update < 0.07):
            return  # regenerar no máximo ~14x/s: sem picote audível
        try:
            if self._engine_channel is None:
                self._engine_channel = self._pygame.mixer.Channel(0)
            pcm = pan_pcm(_engine_loop_pcm(ratio), pan)
            sound = self._pygame.mixer.Sound(buffer=pcm)
            self._engine_channel.set_volume(self._volume * 0.8)
            self._engine_channel.play(sound, loops=-1)
            self._engine_ratio, self._engine_pan = ratio, pan
            self._engine_last_update = now
        except Exception:
            pass

    def stop_engine(self):
        """Desliga o som do motor."""
        self._engine_running = False
        self._engine_ratio = None
        if self._engine_channel is not None:
            try:
                self._engine_channel.stop()
            except Exception:
                pass

    # -- motores posicionais de oponentes ----------------------------------

    @property
    def positional_engine_keys(self):
        """Chaves dos motores posicionais ativos (tupla, sem ordem fixa)."""
        return tuple(self._positional_engines)

    def update_positional_engine(self, key, speed_ratio, rel_distance,
                                 rel_lateral):
        """Mantém o motor contínuo de um oponente próximo, posicionado.

        Chame a cada quadro (ou algumas vezes por segundo) para cada
        oponente perto, com uma ``key`` estável por oponente (ex.: o id
        dele), ``speed_ratio`` 0.0-1.0 (tom do motor) e a posição relativa
        ao jogador (ver :func:`positional_gain`). Pan/volume são aplicados
        no canal estéreo a cada chamada, sem regenerar o loop; o loop só
        é regenerado quando o tom muda de verdade, com o mesmo limite de
        ~14x/s do motor do jogador.

        No máximo :attr:`MAX_POSITIONAL_ENGINES` oponentes soam ao mesmo
        tempo: um novo só entra roubando o canal do mais distante (volume
        posicional menor); se todos os atuais estiverem mais perto, ele
        não entra. Oponente a ~80 m ou mais é desligado e libera o canal.
        Retorna ``True`` se o motor ficou ativo (inclusive headless, onde
        só o estado lógico é mantido) e ``False`` se ficou inaudível, sem
        canal ou com entrada inválida.
        """
        try:
            hash(key)
            ratio = _clamp(float(speed_ratio), 0.0, 1.0)
        except (TypeError, ValueError):
            return False
        pan, gain = positional_gain(rel_distance, rel_lateral)
        if gain <= 0.001:
            self.stop_positional_engine(key)
            return False
        entry = self._positional_engines.get(key)
        if entry is None:
            if len(self._positional_engines) >= self.MAX_POSITIONAL_ENGINES:
                farthest_key = min(
                    self._positional_engines,
                    key=lambda k: self._positional_engines[k]["gain"],
                )
                if gain <= self._positional_engines[farthest_key]["gain"]:
                    return False  # os atuais estão mais perto: sem canal
                self.stop_positional_engine(farthest_key)
            used = {
                e["channel_index"]
                for e in self._positional_engines.values()
            }
            channel_index = next(
                i for i in range(1, self.MAX_POSITIONAL_ENGINES + 1)
                if i not in used
            )
            entry = {
                "channel": None,
                "channel_index": channel_index,
                "ratio": None,
                "pan": pan,
                "gain": gain,
                "last_update": 0.0,
            }
            self._positional_engines[key] = entry
        entry["pan"], entry["gain"] = pan, gain
        if not self.available:
            entry["ratio"] = ratio  # estado lógico, mesmo sem áudio
            return True
        now = time.monotonic()
        try:
            if entry["channel"] is None:
                entry["channel"] = self._pygame.mixer.Channel(
                    entry["channel_index"]
                )
            # Pan/volume no canal: barato, pode ir a cada quadro.
            self._apply_positional_volume(entry)
            channel_busy = entry["channel"].get_busy()
            if (entry["ratio"] is not None and channel_busy
                    and abs(ratio - entry["ratio"]) < 0.02):
                return True
            if (entry["ratio"] is not None and channel_busy
                    and now - entry["last_update"] < 0.07):
                return True  # tom atualiza na próxima chamada liberada
            sound = self._pygame.mixer.Sound(
                buffer=_engine_loop_pcm(ratio)
            )
            entry["channel"].play(sound, loops=-1)
            self._apply_positional_volume(entry)
            entry["ratio"] = ratio
            entry["last_update"] = now
            return True
        except Exception:
            # Mixer quebrou no meio: não deixa canal/estado vazando.
            self.stop_positional_engine(key)
            return False

    def stop_positional_engine(self, key):
        """Desliga o motor posicional de ``key`` e libera o canal.

        Retorna ``True`` se havia um motor ativo com essa chave.
        """
        try:
            entry = self._positional_engines.pop(key, None)
        except TypeError:  # chave não-hasheável
            return False
        if entry is None:
            return False
        channel = entry.get("channel")
        if channel is not None:
            try:
                channel.stop()
            except Exception:
                pass
        return True

    def stop_positional_engines(self):
        """Desliga todos os motores posicionais de oponentes."""
        for key in list(self._positional_engines):
            self.stop_positional_engine(key)

    def _apply_positional_volume(self, entry):
        """Aplica pan/volume posicionais no canal estéreo do oponente."""
        channel = entry.get("channel")
        if channel is None:
            return
        level = self._volume * 0.8 * entry["gain"]
        pan = entry["pan"]
        # Mesma lei linear de pan_pcm, via volume esquerdo/direito.
        left = level if pan <= 0 else level * (1.0 - pan)
        right = level if pan >= 0 else level * (1.0 + pan)
        try:
            channel.set_volume(left, right)
        except TypeError:
            try:
                channel.set_volume(level)
            except Exception:
                pass
        except Exception:
            pass

    def stop_all(self):
        """Para todos os efeitos, o motor e os motores posicionais."""
        self.stop_engine()
        self.stop_positional_engines()
        if self.available:
            try:
                self._pygame.mixer.stop()
            except Exception:
                pass

    # -- internos ----------------------------------------------------------

    def _get_sound(self, name, pcm, pan):
        """``pygame.mixer.Sound`` do efeito já com panorâmica (com cache)."""
        key = (name, round(pan, 1))
        sound = self._sound_cache.get(key)
        if sound is None:
            if len(self._sound_cache) > 128:
                self._sound_cache.clear()
            sound = self._pygame.mixer.Sound(buffer=pan_pcm(pcm, key[1]))
            self._sound_cache[key] = sound
        return sound
