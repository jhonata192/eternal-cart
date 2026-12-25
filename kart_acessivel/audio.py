"""Áudio acessível do jogo de kart: voz (TTS) e sons reais posicionais.

Este módulo é a única camada de áudio do jogo e foi pensado para jogadores
cegos: tudo que importa é comunicado por voz e por sons curtos, distintos e
com panorâmica estéreo (esquerda/direita), de modo que a direção de uma curva
ou de um objeto possa ser percebida só pelo ouvido.

Nenhum efeito é sintetizado por código. Todos os sons são arquivos reais
baixados de bibliotecas públicas de assets de jogos com licença livre
verificada (CC0), guardados em ``assets/audio/`` e creditados um a um em
``CREDITOS_AUDIO.md`` na raiz do projeto: efeitos e jingles da Kenney
(kenney.nl -- Interface Sounds, UI Audio, Digital Audio, Sci-fi Sounds e
Music Jingles) e os loops de motor de corrida de domasx2 no OpenGameArt.
O código só carrega esses arquivos, aplica ganho de mixagem, panorâmica,
volume posicional e -- no motor -- troca de banda de loop e ajuste de
tom por reamostragem da gravação conforme a velocidade. Se um arquivo
faltar ou não decodificar, aquele som simplesmente não toca (fallback
gracioso, sem exceção e sem som substituto sintetizado); o restante do
jogo, inclusive a voz, continua funcionando.

Degradação graciosa (headless): se não houver pygame, placa de som ou nenhum
sintetizador de voz instalado, nada aqui lança exceção nem trava o jogo --
``SoundBank`` vira um no-op seguro e ``Speech`` apenas guarda ``last_text``.

Voz e leitores de tela: os backends são **exclusivos** -- cada anúncio sai
por um único backend, o primeiro que funcionar, nunca por dois ao mesmo
tempo. Se o pacote opcional ``prismatoid`` estiver instalado (módulo
``prism``), ele é tentado primeiro, em qualquer plataforma (leitor do
jogador -> motor de fala do sistema). Sem Prism, no **Windows** vem
``accessible_output2`` (NVDA, senão SAPI) e no **Linux** o
speech-dispatcher (o serviço que o Orca usa), com ``accessible_output2``
só como reserva; depois ``pyttsx3``, ``espeak-ng``/``espeak``, SAPI via
PowerShell / ``say`` e, por fim, silêncio. Detalhes completos na docstring
de :class:`Speech`. A acessibilidade pode ser desligada com
``Speech.set_enabled(False)``; ``speak(..., force=True)`` fala mesmo assim,
para a primeira tela poder perguntar se o jogador quer acessibilidade.

Headroom: nenhum som passa de ~0,95 do fundo de escala (``_PEAK_LIMIT``)
depois do ganho de mixagem; ganhos que passariam disso reescalam o som
inteiro para baixo em vez de clipar.

Fila de fala: ``Speech.speak`` aceita ``priority``, ``expires``/``ttl`` e
``key``; a fila é limitada, anúncios vencidos são descartados sem falar,
repetições são fundidas e ``interrupt=True`` descarta a fila de prioridade
menor -- um aviso urgente não fica atrás de anúncios velhos (detalhes em
:class:`Speech`).

Ducking: enquanto a voz fala, o motor não pode enterrar o TTS.
``SoundBank.duck()``/``unduck()`` baixam motor, motores posicionais e
efeitos -- inclusive efeitos que já estavam tocando -- para uma fração do
volume; ``Speech.attach_ducking(sound_bank)`` liga isso automaticamente
durante cada fala. Quando a fila esvazia, o ducking é sempre desfeito.

Volume/velocidade da voz e leitor de tela: os ajustes **não** valem quando
a fala sai por um leitor de tela (NVDA/JAWS/Orca) -- quem manda é a
configuração do próprio leitor do jogador. A interface deve avisar isso
quando ``Speech.settings_controlled_by_reader`` for ``True``.

Áudio posicional (3D simplificado de audiogame): :func:`positional_gain`
converte distância à frente/atrás e posição lateral em panorâmica e volume;
``SoundBank.play_positional`` e ``SoundBank.update_positional_engine`` usam
essa função para itens, ultrapassagens e motores de oponentes próximos.

Sons disponíveis em :class:`SoundBank` (arquivos em ``assets/audio/``;
ver também ``SOUND_DESCRIPTIONS`` e ``SOUND_FILES``):

- ``"menu_move"``: clique deslizante curto -- mover o foco no menu.
- ``"menu_select"``: confirmação de dois tons ascendentes -- confirmar.
- ``"menu_back"``: som curto de retorno -- voltar atrás no menu.
- ``"countdown"``: bong grave -- cada número da contagem regressiva.
- ``"go"``: subida aguda -- largada ("já!").
- ``"curve"``: nota dedilhada curta cuja panorâmica indica o lado da
  curva (pan -1 = esquerda, pan +1 = direita).
- ``"item_box"``: arpejo cintilante de power-up -- pegou uma caixa de item.
- ``"item_used"``: varredura ascendente -- item foi usado.
- ``"turbo"``: jato de propulsor (whoosh grave) -- turbo ativado.
- ``"collision"``: estrondo de impacto com destroços -- bateu em algo.
- ``"offroad"``: ronco grave e abafado -- kart fora da pista.
- ``"lap"``: jingle curto ascendente -- completou uma volta.
- ``"finish"``: fanfarra longa -- cruzou a linha de chegada.
- ``"position_up"``: jingle curto subindo -- ganhou posição.
- ``"position_down"``: jingle curto descendo -- perdeu posição.
- ``"pause"``: clique de interruptor -- jogo pausado/retomado.
- ``"error"``: zumbido descendente -- ação inválida.
- ``"opponent_pass"``: whoosh arejado de passagem (use com
  ``play_positional`` para indicar o lado).
- ``"item_near"``: ping agudo de vidro -- há um item/caixa por perto
  (use com ``play_positional``: o lado e o volume dizem onde).

Motor: seis loops reais de motor de corrida (``engine_loop_1.wav`` ..
``engine_loop_6.wav``, do mais grave ao mais agudo) cobrem marcha lenta
até velocidade máxima/turbo, com o tom ajustado por reamostragem entre
bandas; a ré usa um loop de zumbido mecânico próprio
(``engine_reverse.ogg``), mais baixo, para ser inconfundível de ouvido.
"""

from __future__ import annotations

import array
import math
import os
import shutil
import subprocess
import sys
import threading
import time

__all__ = [
    "pan_pcm",
    "positional_gain",
    "find_audio_dir",
    "Speech",
    "SoundBank",
    "SOUND_DESCRIPTIONS",
    "SOUND_FILES",
    "ENGINE_RATIO_MIN",
    "ENGINE_RATIO_MAX",
]

_SAMPLE_RATE = 44100
_MAX_SAMPLE = 32767

#: Teto de pico de qualquer som depois do ganho, como fração do fundo de
#: escala. Os ~5% de headroom evitam clipping (amostras achatadas em
#: 32767, com distorção) nas misturas -- a colisão e a ré do motor
#: clipavam antes desta regra -- e deixam margem para a soma de canais
#: no mixer quando vários sons tocam juntos.
_PEAK_LIMIT = 0.95
_PEAK_SAMPLE = int(_PEAK_LIMIT * _MAX_SAMPLE)

#: Descrição de cada som, em português, para tutorial/README.
SOUND_DESCRIPTIONS = {
    "menu_move": "Clique deslizante curto: mover o foco no menu.",
    "menu_select": "Confirmação de dois tons subindo: confirmar uma opção do menu.",
    "menu_back": "Som curto de retorno: voltar atrás no menu.",
    "countdown": "Bong grave: cada número da contagem regressiva da largada.",
    "go": "Subida aguda e longa: largada, pode acelerar!",
    "curve": (
        "Nota dedilhada curta com panorâmica: se soa à esquerda, a curva "
        "é para a esquerda; se soa à direita, a curva é para a direita. "
        "Quanto mais lateral o som, mais fechada a curva."
    ),
    "item_box": "Arpejo cintilante de power-up: pegou uma caixa de item.",
    "item_used": "Varredura ascendente: o item foi usado.",
    "turbo": "Jato de propulsor, whoosh grave: turbo ativado.",
    "collision": "Estrondo de impacto com destroços: colisão.",
    "offroad": "Ronco grave e abafado: kart fora da pista.",
    "lap": "Jingle curto subindo: volta completada.",
    "finish": "Fanfarra longa: fim da corrida.",
    "position_up": "Jingle curto subindo de tom: ganhou uma posição.",
    "position_down": "Jingle curto descendo de tom: perdeu uma posição.",
    "pause": "Clique de interruptor: jogo pausado ou retomado.",
    "error": "Zumbido descendente: ação inválida.",
    "opponent_pass": (
        "Whoosh arejado de passagem: um oponente passando ao lado. Com "
        "áudio posicional, o lado do som é o lado da passagem e o volume "
        "diz a distância."
    ),
    "item_near": (
        "Ping agudo de vidro: há um item ou caixa de item por perto. Com "
        "áudio posicional, o lado do som indica a direção e o volume, a "
        "distância."
    ),
}

#: Arquivo real (em ``assets/audio/``) de cada efeito. Fonte, autor e
#: licença de cada um estão em ``CREDITOS_AUDIO.md`` na raiz do projeto
#: (todos CC0). Arquivo ausente = aquele efeito não toca, sem exceção.
SOUND_FILES = {
    "menu_move": "menu_move.ogg",
    "menu_select": "menu_select.ogg",
    "menu_back": "menu_back.ogg",
    "countdown": "countdown.ogg",
    "go": "go.ogg",
    "curve": "curve.ogg",
    "item_box": "item_box.ogg",
    "item_used": "item_used.ogg",
    "turbo": "turbo.ogg",
    "collision": "collision.ogg",
    "offroad": "offroad.ogg",
    "lap": "lap.ogg",
    "finish": "finish.ogg",
    "position_up": "position_up.ogg",
    "position_down": "position_down.ogg",
    "pause": "pause.ogg",
    "error": "error.ogg",
    "opponent_pass": "opponent_pass.ogg",
    "item_near": "item_near.ogg",
}

#: Ganho de mixagem de cada efeito (multiplicador sobre a gravação, com
#: teto de pico ``_PEAK_LIMIT``). As gravações originais têm níveis bem
#: diferentes entre si; estes ganhos igualam a percepção e mantêm a
#: hierarquia de acessibilidade: colisão/largada fortes, curva e item
#: por perto discretos (repetem muito), menu moderado.
_SOUND_GAIN = {
    "menu_move": 1.15,
    "menu_select": 0.85,
    "menu_back": 1.0,
    "countdown": 1.05,
    "go": 0.9,
    "curve": 1.6,
    "item_box": 1.3,
    "item_used": 1.45,
    "turbo": 2.6,
    "collision": 1.0,
    "offroad": 0.9,
    "lap": 1.15,
    "finish": 1.15,
    "position_up": 1.25,
    "position_down": 1.35,
    "pause": 0.95,
    "error": 1.05,
    "opponent_pass": 1.9,
    "item_near": 0.85,
}


def _clamp(value, low, high):
    return low if value < low else high if value > high else value


# ---------------------------------------------------------------------------
# PCM: conversão, ganho, reamostragem e panorâmica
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


def _limit_peak(pcm_bytes, peak=_PEAK_LIMIT):
    """Garante pico <= ``peak`` do fundo de escala, só atenuando.

    Rede de segurança final de todo som depois do ganho de mixagem: se
    algo passar do teto com headroom, o som inteiro desce na mesma
    proporção; abaixo do teto, o PCM volta intacto.
    """
    samples = _pcm_to_array(pcm_bytes)
    loudest = max((abs(v) for v in samples), default=0)
    ceiling = int(_clamp(float(peak), 0.0, 1.0) * _MAX_SAMPLE)
    if loudest <= ceiling or loudest == 0:
        return pcm_bytes
    gain = ceiling / loudest
    for i in range(len(samples)):
        samples[i] = int(samples[i] * gain)
    return _array_to_pcm(samples)


def _gain_pcm(pcm_bytes, gain):
    """Multiplica as amostras por ``gain`` (pode passar de 1.0).

    É mixagem sobre a gravação real, não síntese: o resultado é sempre
    limitado ao teto de pico com headroom (``_limit_peak``), então um
    ganho alto normaliza o pico em vez de clipar.
    """
    try:
        gain = float(gain)
    except (TypeError, ValueError):
        return pcm_bytes
    if gain == 1.0 or not pcm_bytes:
        return _limit_peak(pcm_bytes)
    samples = _pcm_to_array(pcm_bytes)
    for i in range(len(samples)):
        samples[i] = int(_clamp(samples[i] * gain,
                                -_MAX_SAMPLE, _MAX_SAMPLE))
    return _limit_peak(_array_to_pcm(samples))


def _resample_pcm(pcm_bytes, factor):
    """Reamostra PCM estéreo por ``factor`` (tom do motor).

    ``factor`` > 1 encurta o loop e sobe o tom (motor acelerando);
    < 1 alonga e desce. Interpolação linear sobre a gravação real --
    nenhum som novo é criado, só a velocidade de leitura do loop muda,
    como num sampler. A emenda do loop continua no mesmo ponto da
    gravação, então o loop segue sem clique. Fator inválido ou ~1.0
    devolve o PCM intacto.
    """
    try:
        factor = float(factor)
    except (TypeError, ValueError):
        return pcm_bytes
    if not pcm_bytes or factor <= 0 or abs(factor - 1.0) < 0.005:
        return pcm_bytes
    samples = _pcm_to_array(pcm_bytes)
    frames = len(samples) // 2
    if frames < 2:
        return pcm_bytes
    out_frames = max(1, int(round(frames / factor)))
    out = array.array("h", bytes(4 * out_frames))
    for i in range(out_frames):
        pos = i * factor
        index = int(pos)
        frac = pos - index
        nxt = index + 1 if index + 1 < frames else frames - 1
        for channel in (0, 1):
            a = samples[2 * index + channel]
            b = samples[2 * nxt + channel]
            out[2 * i + channel] = int(a + (b - a) * frac)
    return _array_to_pcm(out)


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
# Arquivos reais: localização, bandas do motor e tom por velocidade
# ---------------------------------------------------------------------------

def _audio_dir_candidates():
    """Pastas onde ``assets/audio/`` pode estar, em ordem de preferência.

    1. ``ETERNAL_CART_AUDIO_DIR`` (testes/instalação fora do padrão);
    2. ao lado do pacote, na raiz do projeto (``<raiz>/assets/audio``);
    3. dentro do bundle do PyInstaller (``sys._MEIPASS/assets/audio``);
    4. relativo ao diretório de trabalho atual.
    """
    candidates = []
    env_dir = os.environ.get("ETERNAL_CART_AUDIO_DIR")
    if env_dir:
        candidates.append(env_dir)
    package_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(os.path.dirname(package_dir),
                                   "assets", "audio"))
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "assets", "audio"))
    candidates.append(os.path.join(os.getcwd(), "assets", "audio"))
    return candidates


def find_audio_dir():
    """Primeira pasta de sons existente, ou ``None`` se nenhuma existir.

    Sem pasta, o :class:`SoundBank` fica sem efeitos/motor (silêncio
    gracioso), mas a voz continua -- nunca é erro fatal.
    """
    for candidate in _audio_dir_candidates():
        try:
            if os.path.isdir(candidate):
                return candidate
        except Exception:
            continue
    return None


#: Faixa aceita de ``speed_ratio`` do motor: negativo é ré, 1.0 é a
#: velocidade máxima normal e acima de 1.0 é turbo (o jogo manda até 1.3).
ENGINE_RATIO_MIN = -0.6
ENGINE_RATIO_MAX = 1.5


def _clamp_engine_ratio(speed_ratio):
    """Limita ``speed_ratio`` a -0,6..1,5 (ré .. turbo); inválido vira 0."""
    try:
        ratio = float(speed_ratio)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(ratio):
        return 0.0
    return _clamp(ratio, ENGINE_RATIO_MIN, ENGINE_RATIO_MAX)


#: Bandas do motor: (frequência fundamental medida do loop, arquivo).
#: São os seis loops reais de "racing car engine sound loops" (domasx2,
#: OpenGameArt, CC0), ordenados do mais grave ao mais agudo. A banda
#: mais próxima do tom alvo é escolhida e o restante do ajuste é feito
#: por reamostragem, então a troca de banda quase não muda o timbre.
ENGINE_BANDS = (
    (62.0, "engine_loop_1.wav"),
    (67.0, "engine_loop_2.wav"),
    (70.0, "engine_loop_3.wav"),
    (73.0, "engine_loop_4.wav"),
    (75.0, "engine_loop_5.wav"),
    (86.0, "engine_loop_6.wav"),
)

#: Loop da ré: zumbido mecânico contínuo (Kenney Sci-fi Sounds,
#: ``engineCircular_000.ogg``, CC0), timbre bem diferente do motor para
#: frente para a ré ser inconfundível só pelo ouvido.
ENGINE_REVERSE_FILE = "engine_reverse.ogg"

#: Ganho de mixagem dos loops do motor (a gravação é alta, RMS ~0,40;
#: sem atenuar, o motor enterraria a voz mesmo com ducking).
_ENGINE_GAIN = 0.55

#: Ganho do loop de ré (mais baixo que o motor para frente, como antes:
#: a ré não pode mascarar o TTS).
_REVERSE_ENGINE_GAIN = 0.75


def _engine_target_hz(ratio):
    """Tom alvo (Hz) do motor para ``speed_ratio`` >= 0.

    Marcha lenta ~54 Hz, velocidade máxima normal ~138 Hz e turbo
    continua subindo (até ~166 Hz em 1,5) em vez de saturar no teto --
    o jogador ouve que o turbo está empurrando além do normal.
    """
    ratio = _clamp(ratio, 0.0, ENGINE_RATIO_MAX)
    if ratio <= 1.0:
        return 54.0 + 84.0 * ratio
    return 138.0 + 55.0 * (ratio - 1.0)


def _engine_band_for(ratio):
    """``(arquivo, fator_de_reamostragem)`` do motor para ``ratio``.

    Ré (``ratio`` < 0) usa o loop de zumbido próprio, com o tom subindo
    com a velocidade de ré. Para frente, escolhe a banda cuja
    fundamental medida é a mais próxima (em escala logarítmica) do tom
    alvo e reamostra pelo restante; o fator fica entre 0,65 e 2,0 para
    a gravação não virar caricatura.
    """
    ratio = _clamp_engine_ratio(ratio)
    if ratio < 0:
        speed = min(1.0, -ratio / 0.6)
        return ENGINE_REVERSE_FILE, 0.75 + 0.55 * speed
    target = _engine_target_hz(ratio)
    band_hz, filename = min(
        ENGINE_BANDS, key=lambda band: abs(math.log(target / band[0]))
    )
    return filename, _clamp(target / band_hz, 0.65, 2.0)


# ---------------------------------------------------------------------------
# Voz (TTS)
# ---------------------------------------------------------------------------

class Speech:
    """Fala textos sem bloquear o jogo (fila com prioridade + thread).

    Backends **exclusivos** (o primeiro que funcionar fala; os demais
    nem são acionados para aquele anúncio -- nunca Prism +
    ``accessible_output2``, nem leitor + TTS, falando juntos). Se um
    backend falhar ao falar, ele é descartado e o próximo assume,
    inclusive para o mesmo texto. A ordem é leitor do jogador -> motor
    de fala do sistema -> TTS de reserva, para nunca preemptar o leitor:

    0. **Prism** (``"prism"``), se o pacote opcional ``prismatoid``
       estiver instalado (o módulo importado chama-se ``prism``; ele é
       opcional, comentado no ``requirements.txt``, e o jogo funciona
       sem ele). O ``Context.create_best()`` do Prism escolhe o melhor
       backend da máquina: no **Windows**, o leitor que estiver rodando
       (**NVDA**, **JAWS**, Narrator...) ou, sem leitor, a **SAPI**; no
       **Linux**, o **Orca** (49+) ou, sem Orca, o **Speech
       Dispatcher**. Usamos ``output()`` quando ele existe (fala +
       braille no leitor; só fala no motor do sistema), senão
       ``speak()``. Se o Prism não estiver instalado, não tiver backend
       utilizável (``create_best()`` falha: nada foi falado) ou falhar
       ao falar, caímos nos backends abaixo sem crash e sem repetir a
       fala. Falha só de criação não descarta o Prism para a sessão:
       ele é tentado de novo no próximo anúncio, para um leitor aberto
       depois do jogo ser aproveitado. ``ETERNAL_CART_DISABLE_PRISM=1``
       desliga o protótipo (útil para comparar com/sem Prism no mesmo
       computador).
    - **Windows** (sem Prism): 1. ``accessible_output2``
      (``"accessible_output2"``) -- fala pelo **NVDA** quando ele está
      rodando, com a voz, velocidade e volume que o jogador configurou
      no leitor, e cai para a SAPI quando o NVDA está fechado; 2.
      ``pyttsx3``; 3. ``espeak-ng``/``espeak``; 4. SAPI via PowerShell
      (``"sapi"``); 5. silêncio (``"none"``).
    - **Linux** (sem Prism): 1. **speech-dispatcher**
      (``"speech-dispatcher"``): módulo ``speechd`` se importável, senão
      o comando ``spd-say``. É o serviço de voz que o **Orca** usa,
      então a fala sai pelo sintetizador que o jogador já tem
      configurado (pedimos ``pt-BR``); o texto não vai "para o Orca" em
      si, vai para o mesmo speech-dispatcher, numa conexão própria do
      jogo. 2. ``accessible_output2``, só como reserva -- no Linux ele
      **não** pode vir primeiro, senão pode falar por fora do
      speech-dispatcher/Orca. 3. ``pyttsx3``; 4. ``espeak-ng``/``espeak``;
      5. silêncio.
    - **macOS** (sem Prism): ``accessible_output2``, ``pyttsx3``,
      ``espeak``, ``say``, silêncio.

    Fila de fala (ver :meth:`speak`): prioridade, expiração, coalescência
    de repetições e limite de tamanho, para um aviso urgente não ficar
    atrás de anúncios velhos. ``interrupt=True`` descarta os pendentes de
    prioridade menor que a do anúncio novo (pendentes urgentes sobrevivem)
    e interrompe a fala atual, salvo se ela for de prioridade maior.

    Ducking: :meth:`attach_ducking` liga um :class:`SoundBank` para o
    motor/efeitos baixarem de volume automaticamente enquanto há fala
    (inclusive durante a duração estimada de backends que só enfileiram
    no leitor, como NVDA/speech-dispatcher).

    Volume/velocidade e leitor de tela: ``rate``/``volume`` (e
    :meth:`set_rate`/:meth:`set_volume`) **não** têm efeito quando a fala
    sai por um leitor (NVDA/JAWS/Orca via Prism, NVDA via
    ``accessible_output2``) -- quem manda é a configuração do leitor do
    jogador. A interface deve avisar isso, ou desabilitar os ajustes,
    quando :attr:`settings_controlled_by_reader` for ``True``. Se o Prism
    escolher um motor do sistema (SAPI/Speech Dispatcher), os ajustes
    valem (convertidos para a escala 0.0-1.0 do Prism, com uma voz em
    português escolhida quando o motor oferece uma).

    Nenhum método lança exceção por falta de TTS/leitor nem bloqueia
    esperando a fala terminar. O que só dá para confirmar com os leitores
    reais, numa máquina de verdade: se o Prism enxerga o NVDA/JAWS
    rodando no Windows e o Orca 49+ no Linux (e qual backend o
    ``create_best()`` escolhe com/sem leitor), se o NVDA aceita a fala do
    ``accessible_output2`` (DLL do NVDA, versão, voz configurada), se o
    speech-dispatcher está no ar com um sintetizador em português para o
    Orca, e como cada leitor trata ``interrupt``/fila/braille (a fila
    interna do leitor é dele; a nossa fila, com prioridade/expiração, é
    a que decide o que chega até ele e quando). Headless, só confirmamos
    a ordem de escolha, o fallback, a exclusividade e que nada trava.
    Sem backend nenhum (``available == False``), a primeira tela fica
    silenciosa: cabe à interface avisar por escrito (``last_text`` guarda
    o que seria falado).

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
        prism_backend_name: quando o Prism criou um backend, o nome que
            ele reporta (ex.: ``"NVDA"``, ``"JAWS"``, ``"Orca"``,
            ``"SAPI"``, ``"Speech Dispatcher"``); ``""`` antes da
            primeira fala ou sem Prism. A criação é preguiçosa, na
            thread de voz, como a do ``accessible_output2``.
        prism_is_screen_reader: ``True`` se o backend do Prism é um
            leitor de tela, ``False`` se é um motor de fala do sistema,
            ``None`` se ainda não sabemos (antes da primeira fala, sem
            Prism, ou backend sem essa informação).
        enabled: ``True`` se a fala de acessibilidade está ligada.
        last_text: último texto passado a :meth:`speak` (útil para testes e
            para depurar sem som).
        pending_count: quantos anúncios aguardam na fila.
        settings_controlled_by_reader: ``True`` se volume/velocidade são
            do leitor de tela e os ajustes do jogo não valem.
    """

    #: Prioridades aceitas em ``speak(priority=...)`` (nome -> nível).
    PRIORITIES = {
        "low": -1, "baixa": -1,
        "normal": 0,
        "high": 1, "alta": 1,
        "urgent": 2, "urgente": 2,
    }

    #: Validade padrão (segundos na fila) por nível de prioridade, quando
    #: ``expires``/``ttl`` não é passado. ``None`` = nunca expira. Um
    #: anúncio de corrida que esperou demais já não descreve a corrida.
    _DEFAULT_TTL = {-1: 3.0, 0: 8.0, 1: 20.0, 2: None}

    #: Piso de validade (segundos) para prioridade normal/alta quando o
    #: ``ttl`` pedido é de 1 s ou mais. O jogo passa ``ttl=4`` (janela de
    #: frescor do escalonador dele) para item/óleo/escudo; atrás de um
    #: anúncio longo, cuja espera estimada num backend não-bloqueante
    #: passa de 4 s, esse anúncio expirava sem nunca falar. O piso --
    #: somado ao desconto da espera à frente (ver :meth:`speak`) --
    #: garante que ele sobreviva à fila. ``ttl`` abaixo de 1 s é "só se
    #: for imediato" e não ganha piso nem desconto: vence na fila mesmo.
    _MIN_TTL = {0: 10.0, 1: 20.0}

    #: Teto do desconto da espera estimada à frente na validade, para um
    #: anúncio atrás de uma fila enorme não ficar imortal (e velho).
    _MAX_QUEUE_AHEAD_DISCOUNT = 30.0

    #: Teto de anúncios pendentes; ao estourar, cai o mais antigo de
    #: menor prioridade (e um anúncio novo de prioridade baixa pode ser
    #: recusado se a fila estiver cheia de anúncios mais importantes).
    MAX_PENDING = 12

    #: Janela (segundos) em que repetir exatamente o último anúncio já
    #: falado, sem interrupt, é fundido numa fala só.
    _COALESCE_WINDOW = 1.2

    def __init__(self, rate=180, volume=1.0):
        """Cria o falante. ``rate`` em palavras/minuto; ``volume`` 0.0-1.0.

        ``rate``/``volume`` valem para os backends que aceitam ajuste
        (Prism com motor do sistema, speech-dispatcher, pyttsx3, espeak,
        SAPI, say). Com leitor de tela (Prism com NVDA/JAWS/Orca, NVDA
        via ``accessible_output2``) eles **não** valem: quem manda é a
        configuração do próprio leitor do jogador, como deve ser (ver
        :attr:`settings_controlled_by_reader`).
        """
        self._rate = self._valid_rate(rate)
        try:
            self._volume = _clamp(float(volume), 0.0, 1.0)
        except (TypeError, ValueError):
            self._volume = 1.0
        self.last_text = ""
        self._enabled = True
        # Fila de fala: lista de dicts ordenada por (-prioridade, ordem),
        # protegida por condição -- permite descartar por prioridade,
        # expirar, fundir repetições e substituir por chave, o que uma
        # queue.Queue comum não permite.
        self._pending = []
        self._pending_cond = threading.Condition()
        self._seq = 0
        self._shutdown = False
        self._wake = threading.Event()
        self._current_priority = None
        self._current_text = ""
        # Início e duração estimada da fala atual: permitem descontar da
        # validade de um anúncio novo o tempo que ele vai passar atrás
        # da fala que já está saindo (ver _queue_ahead_seconds).
        self._current_started_at = 0.0
        self._current_estimate = 0.0
        self._last_spoken_text = ""
        self._last_spoken_at = 0.0
        self._duck_bank = None
        self._lock = threading.Lock()
        self._current_proc = None
        # Processos encerrados de propósito (interrupt/stop): o código de
        # saída deles não é falha -- no Windows, terminate() devolve 1,
        # igual a uma falha de verdade, e sem esta marca a fala do SAPI
        # seria repetida pelo próximo backend/voz.
        self._interrupted_procs = set()
        self._engine = None
        self._last_say_blocking = True
        # Prism (pacote opcional prismatoid, módulo prism). Só importamos
        # aqui; contexto/backend nascem na thread de voz, no 1º uso --
        # um backend do Prism não é thread-safe e deve viver numa thread
        # só, e criar pode demorar (procurar leitor/motor na máquina).
        self._prism_module = self._import_prism()
        self._prism_context = None
        self._prism_backend = None
        self.prism_backend_name = ""
        self.prism_is_screen_reader = None
        # True quando a última falha do Prism foi só de criação (nenhum
        # backend utilizável, nada falado): nesse caso ele não é
        # descartado e é tentado de novo no próximo anúncio.
        self._prism_creation_failed = False
        # Pedidos de parar a fala do Prism (interrupt/stop). Quem executa
        # o stop() é a thread de voz (dona do backend), nunca a thread
        # do jogo chamando o backend ao mesmo tempo que ela fala.
        self._prism_stop_seq = 0
        self._prism_stop_done_seq = 0
        on_linux = sys.platform.startswith("linux")
        on_windows = sys.platform.startswith("win")
        # accessible_output2 (NVDA/SAPI no Windows). Só importamos a
        # classe aqui; a saída em si nasce na thread de voz, no 1º uso.
        self._ao2_auto_class = self._import_accessible_output2()
        self._ao2_output = None
        # speech-dispatcher (Orca) -- só faz sentido no Linux.
        self._speechd = self._import_optional("speechd") if on_linux else None
        self._speechd_client = None
        self._spd_say = shutil.which("spd-say") if on_linux else None
        # pyttsx3.
        self._pyttsx3 = self._import_pyttsx3()
        self._pyttsx3_failed = False
        # espeak-ng/espeak; SAPI (Windows) / say (macOS).
        self._espeak_command = shutil.which("espeak-ng") or shutil.which(
            "espeak"
        )
        self._sapi_command = (
            shutil.which("powershell") if on_windows else None
        )
        self._say_command_name = (
            shutil.which("say") if sys.platform == "darwin" else None
        )
        candidates = {}
        if self._prism_module is not None:
            candidates["prism"] = True
        if self._ao2_auto_class is not None:
            candidates["accessible_output2"] = True
        if self._speechd is not None or self._spd_say:
            candidates["speech-dispatcher"] = True
        if self._pyttsx3 is not None:
            candidates["pyttsx3"] = True
        if self._espeak_command:
            candidates["espeak"] = True
        if self._sapi_command:
            candidates["sapi"] = True
        if self._say_command_name:
            candidates["say"] = True
        # Prism primeiro em qualquer plataforma, quando instalado: o
        # create_best() dele já é "leitor do jogador -> motor do sistema"
        # (NVDA/JAWS -> SAPI no Windows; Orca -> Speech Dispatcher no
        # Linux). Os backends abaixo são a reserva exclusiva: só falam
        # se o Prism não existir ou falhar, nunca junto com ele.
        if on_linux:
            # Linux sem Prism: speech-dispatcher/Orca primeiro;
            # accessible_output2 só como reserva, para não preemptar o
            # leitor do jogador.
            order = ("prism", "speech-dispatcher", "accessible_output2",
                     "pyttsx3", "espeak", "sapi", "say")
        else:
            # Windows (NVDA via accessible_output2) e macOS, sem Prism.
            order = ("prism", "accessible_output2", "speech-dispatcher",
                     "pyttsx3", "espeak", "sapi", "say")
        self._backends = [name for name in order if name in candidates]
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

    @property
    def pending_count(self):
        """Quantos anúncios aguardam na fila de fala."""
        with self._pending_cond:
            return len(self._pending)

    @property
    def settings_controlled_by_reader(self):
        """``True`` se volume/velocidade da voz são do leitor de tela.

        É o caso do NVDA via ``accessible_output2`` e do Prism falando
        por um leitor (NVDA/JAWS/Orca): ``set_rate``/``set_volume`` não
        têm efeito e a interface deve avisar o jogador (ou desabilitar
        os ajustes) em vez de fingir que eles valem. Com o Prism ainda
        sem backend criado (antes da primeira fala) também é ``True``:
        não prometemos ajuste sem saber se quem vai falar é o leitor.
        Se o Prism escolher um motor do sistema (SAPI/Speech
        Dispatcher), passa a ``False`` e os ajustes valem.
        """
        if self.backend_name == "accessible_output2":
            return True
        if self.backend_name == "prism":
            return self.prism_is_screen_reader is not False
        return False

    @property
    def rate_volume_applies(self):
        """``True`` se ``set_rate``/``set_volume`` afetam a fala."""
        return not self.settings_controlled_by_reader

    def attach_ducking(self, sound_bank):
        """Liga o ducking automático: ``sound_bank.duck()`` durante a fala.

        A partir daqui, a thread de voz baixa o motor/efeitos do banco
        antes de falar e restaura quando a fila esvazia. ``None`` desliga.
        A interface também pode fazer isso manualmente com
        ``sound_bank.duck()``/``unduck()`` conforme :attr:`is_speaking`;
        os dois caminhos são idempotentes. Retorna o banco ligado.
        """
        self._duck_bank = sound_bank
        return sound_bank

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

    @classmethod
    def _valid_priority(cls, priority, interrupt=False):
        """Nível numérico de ``priority`` (nome ou número); padrão normal.

        Sem prioridade explícita, ``interrupt=True`` vale como ``"high"``:
        quem pede para interromper quer passar na frente da fila comum,
        mas não apagar um anúncio urgente já pendente.
        """
        if priority is None:
            return 1 if interrupt else 0
        if isinstance(priority, str):
            return cls.PRIORITIES.get(priority.strip().lower(), 0)
        try:
            return int(_clamp(float(priority), -1, 2))
        except (TypeError, ValueError):
            return 0

    def speak(self, text, interrupt=False, force=False, priority=None,
              expires=None, ttl=None, key=None):
        """Enfileira ``text`` para ser falado; retorna imediatamente.

        Compatível com a chamada antiga ``speak(text, interrupt, force)``;
        os parâmetros novos são opcionais:

        - ``priority``: ``"low"``/``"normal"``/``"high"``/``"urgent"``
          (ou -1..2). Entre os pendentes, maior prioridade fala primeiro
          (empate: ordem de chegada). Sem prioridade, o padrão é
          ``"normal"``, ou ``"high"`` se ``interrupt=True``.
        - ``expires``/``ttl``: segundos que o anúncio pode esperar na
          fila; vencido, é descartado sem falar (anúncio velho de corrida
          só atrapalha). Sem valor, vale o padrão da prioridade (low 3 s,
          normal 8 s, high 20 s, urgent nunca; ``force=True`` nunca
          expira). ``expires=0`` já nasce vencido e não é enfileirado.
          Para normal/alta com ``ttl`` de 1 s ou mais vale um piso de
          validade (normal 10 s, alta 20 s) e a espera estimada das
          falas à frente não consome o ``ttl``: ele conta a partir de
          quando a fila à frente libera. Sem isso, um item/óleo/escudo
          com ``ttl=4`` atrás de um anúncio longo (backend
          não-bloqueante segurando a fila pela duração estimada)
          expirava sem falar. ``ttl`` abaixo de 1 s é respeitado à
          risca ("só se for imediato"), sem piso nem desconto.
        - ``key``: anúncios pendentes com a mesma chave são substituídos
          por este (ex.: ``key="posicao"`` -- só a posição mais nova
          importa). Repetições idênticas já pendentes, em fala ou faladas
          há menos de ~1 s também são fundidas numa só, salvo com
          ``interrupt=True``/``force=True`` (repetir de propósito).

        Com ``interrupt=True``, descarta os pendentes de prioridade menor
        que a deste anúncio e interrompe a fala atual (se ela não for de
        prioridade maior) -- ideal para avisos urgentes (curva, colisão).

        Se a acessibilidade estiver desligada (:meth:`set_enabled`) e
        ``force`` for ``False``, não fala nada: guarda o texto em
        :attr:`last_text` e retorna ``False``. Com ``force=True`` fala
        mesmo desligado -- é assim que a primeira tela pergunta se o
        jogador quer a acessibilidade ligada. Retorna ``True`` quando o
        texto foi enfileirado (ou fundido com uma repetição idêntica) e
        ``False`` quando foi recusado (vazio, desligado, já vencido ou
        fila cheia de anúncios mais importantes).
        """
        text = "" if text is None else str(text).strip()
        if not text:
            return False
        self.last_text = text
        if not self._enabled and not force:
            return False
        level = self._valid_priority(priority, interrupt)
        validity = ttl if ttl is not None else expires
        if validity is None:
            validity = None if force else self._DEFAULT_TTL.get(level)
        try:
            validity = None if validity is None else float(validity)
        except (TypeError, ValueError):
            validity = None
        if validity is not None and validity <= 0:
            return False
        now = time.monotonic()
        # Coalescência com o que acabou de ser falado (sem interrupt/force:
        # quem interrompe ou força quer ouvir de novo, de propósito).
        if not interrupt and not force \
                and text == self._last_spoken_text \
                and now - self._last_spoken_at < self._COALESCE_WINDOW:
            return True
        if interrupt:
            self._clear_queue(below_priority=level)
            if self._current_priority is None \
                    or level >= self._current_priority:
                self._interrupt_current()
        with self._pending_cond:
            # Coalescência: mesma chave substitui o pendente; mesmo texto
            # pendente funde (mantém a maior prioridade e renova a validade).
            for item in list(self._pending):
                same_key = key is not None and item["key"] == key
                if same_key or item["text"] == text:
                    self._pending.remove(item)
                    if not same_key:
                        level = max(level, item["priority"])
            if text == self._current_text and not interrupt and not force:
                return True  # já está sendo falado agora
            if len(self._pending) >= self.MAX_PENDING:
                # Fila cheia: cai o pendente mais antigo de menor
                # prioridade; se todos forem mais importantes que este,
                # este é recusado em vez de atrasar os outros.
                victim = min(
                    self._pending,
                    key=lambda item: (item["priority"], item["seq"]),
                )
                if victim["priority"] > level:
                    return False
                self._pending.remove(victim)
            expires_at = None
            if validity is not None:
                effective = validity
                if level >= 0 and validity >= 1.0:
                    # Piso de validade + ttl contando só depois que a
                    # fila à frente libera (a espera estimada de quem
                    # já está falando/pendente à frente não pode comer
                    # a validade de item/óleo/escudo). Vale o maior dos
                    # dois prazos, nunca a soma dos dois.
                    ahead = 0.0 if interrupt else \
                        self._queue_ahead_seconds(level, now)
                    effective = max(
                        self._MIN_TTL.get(level, validity),
                        validity + ahead,
                    )
                expires_at = now + effective
            self._seq += 1
            self._pending.append({
                "text": text,
                "interrupt": bool(interrupt),
                "force": bool(force),
                "priority": level,
                "key": key,
                "seq": self._seq,
                "expires_at": expires_at,
            })
            self._pending.sort(
                key=lambda item: (-item["priority"], item["seq"])
            )
            self._pending_cond.notify()
        return True

    def set_rate(self, rate):
        """Define a velocidade da fala (palavras/minuto, 60-450).

        Não tem efeito falando por um leitor de tela (ver
        :attr:`settings_controlled_by_reader`): lá quem manda é a
        configuração do leitor do jogador.
        """
        self._rate = self._valid_rate(rate)

    def set_volume(self, volume):
        """Define o volume da voz (0.0-1.0); vale da próxima fala em diante.

        Não tem efeito falando por um leitor de tela (ver
        :attr:`settings_controlled_by_reader`): lá quem manda é a
        configuração do leitor do jogador.
        """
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
        with self._pending_cond:
            self._shutdown = True
            self._pending_cond.notify_all()
        self._wake.set()

    @property
    def is_speaking(self):
        """``True`` enquanto uma fala está sendo produzida.

        Nos backends que só enfileiram no leitor/motor (Prism, NVDA via
        ``accessible_output2``, speech-dispatcher), cobre também a
        duração estimada da fala -- é o sinal para o ducking manual.
        """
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
    def _import_prism():
        """Módulo ``prism`` (pacote ``prismatoid``), ou ``None``.

        O pacote chama-se ``prismatoid`` porque ``prism`` no PyPI é outro
        projeto, sem relação; o módulo importado é ``prism``. Por isso
        conferimos a cara da API (``Context`` chamável): um ``prism``
        estranho instalado no ambiente é tratado como ausência, não
        como backend. Import quebrado (biblioteca nativa incompatível,
        glibc antiga no Linux...) também vira ``None``: o jogo cai nos
        backends de sempre, sem crash. ``ETERNAL_CART_DISABLE_PRISM=1``
        desliga o protótipo mesmo com o pacote instalado.
        """
        if os.environ.get("ETERNAL_CART_DISABLE_PRISM", "").strip() \
                .lower() in ("1", "true", "sim", "yes"):
            return None
        try:
            import prism  # import preguiçoso: é opcional
        except Exception:
            return None
        if not callable(getattr(prism, "Context", None)):
            return None
        return prism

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

    def _clear_queue(self, below_priority=None):
        """Descarta pendentes (todos, ou só os abaixo de uma prioridade)."""
        with self._pending_cond:
            if below_priority is None:
                self._pending.clear()
            else:
                self._pending = [
                    item for item in self._pending
                    if item["priority"] >= below_priority
                ]
            self._pending_cond.notify_all()

    def _queue_ahead_seconds(self, level, now):
        """Espera estimada (s) até um anúncio de nível ``level`` falar.

        Soma o que resta da fala atual (duração estimada menos o já
        decorrido) com a duração estimada dos pendentes que falam antes
        dele (prioridade maior, ou igual e mais antigos). Chamado com
        ``_pending_cond`` travado, de dentro de :meth:`speak`, para a
        validade do anúncio novo não ser consumida por essa espera.
        Limitado a ``_MAX_QUEUE_AHEAD_DISCOUNT``.
        """
        ahead = 0.0
        if self._current_text:
            remaining = self._current_started_at \
                + self._current_estimate - now
            ahead += max(0.0, remaining)
        for item in self._pending:
            if item["priority"] >= level:
                ahead += self._estimated_speech_seconds(item["text"])
        return min(ahead, self._MAX_QUEUE_AHEAD_DISCOUNT)

    def _has_valid_pending(self, now=None):
        """``True`` se há pendente que ainda vai falar (não vencido).

        Pendente vencido ou comum com a acessibilidade desligada não
        conta: ele vai ser descartado em :meth:`_next_item` sem falar,
        então não pode segurar o ducking ligado.
        """
        if now is None:
            now = time.monotonic()
        with self._pending_cond:
            return any(
                (item["expires_at"] is None
                 or item["expires_at"] > now)
                and (self._enabled or item["force"])
                for item in self._pending
            )

    def _next_item(self):
        """Próximo anúncio válido da fila (bloqueia); ``None`` no shutdown.

        Anúncios vencidos são descartados aqui, sem falar, e anúncios
        comuns são pulados se a acessibilidade foi desligada com a fila
        cheia (``force=True`` continua falando). Sem anúncio pendente,
        um pedido de parar o Prism ainda não executado vira um item
        interno ``{"_stop_prism": True}``: é a thread de voz, dona do
        backend, quem chama ``stop()`` nele.

        Ao ficar sem nada válido para falar, desfaz o ducking antes de
        esperar: sem isso, uma fila que esvazia só por expiração (o
        ``finally`` do worker viu pendentes e não desduckou) deixava o
        motor preso a 30% do volume para sempre.
        """
        with self._pending_cond:
            while True:
                if self._shutdown:
                    return None
                now = time.monotonic()
                while self._pending:
                    item = self._pending[0]
                    if item["expires_at"] is not None \
                            and item["expires_at"] <= now:
                        self._pending.pop(0)  # vencido: não fala
                        continue
                    if not self._enabled and not item["force"]:
                        self._pending.pop(0)  # desligaram com fila cheia
                        continue
                    return self._pending.pop(0)
                if self._prism_stop_seq != self._prism_stop_done_seq:
                    return {"_stop_prism": True}
                # Nada falando nem pendente válido: voz calada, volume
                # cheio. Idempotente; o próximo anúncio re-ducka.
                self._set_ducking(False)
                self._pending_cond.wait()

    def _set_ducking(self, ducked):
        bank = self._duck_bank
        if bank is None:
            return
        try:
            bank.duck() if ducked else bank.unduck()
        except Exception:
            pass

    def _interrupt_current(self):
        # Acorda a espera pela duração estimada (backends que só
        # enfileiram no leitor), para o próximo anúncio sair já.
        self._wake.set()
        # Prism: não chamamos stop() daqui. Um backend do Prism não é
        # thread-safe e pertence à thread de voz; registramos o pedido
        # (e acordamos a thread) para ela parar a fala atual antes do
        # próximo anúncio. O próximo speak(interrupt=True) também
        # interrompe o que estiver falando no leitor/motor.
        with self._pending_cond:
            self._prism_stop_seq += 1
            self._pending_cond.notify_all()
        with self._lock:
            proc = self._current_proc
            engine = self._engine
            ao2_output = self._ao2_output
            speechd_client = self._speechd_client
            if proc is not None:
                # Marca ANTES de encerrar: no Windows terminate() sai com
                # código 1, igual a falha, e sem a marca _say_command
                # repetiria a fala (outra voz/backend) -- justamente o
                # que o interrupt queria evitar.
                self._interrupted_procs.add(id(proc))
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

    def _estimated_speech_seconds(self, text):
        """Duração estimada da fala (backends que só enfileiram no leitor).

        Prism/NVDA/speech-dispatcher não avisam (de forma portável)
        quando terminaram de falar; sem esta espera, nossa fila
        despejaria tudo de uma vez na fila do leitor
        (prioridade/expiração perderiam o sentido) e o ducking
        acabaria antes da voz. Estimativa pela velocidade configurada:
        palavra média do português tem ~5 caracteres mais o espaço,
        ou seja ~6 caracteres por palavra -- a conta antiga (5 com
        espaço) segurava a fila ~20% além da fala real a 180 ppm e
        ajudava anúncio normal a expirar atrás da espera. Mesmo assim
        ela é só uma estimativa (o leitor do jogador pode falar mais
        rápido ou mais devagar); quem protege a validade de quem está
        atrás é o piso/desconto de :meth:`speak`, não esta conta.
        Interrupt/stop acordam a espera.
        """
        chars_per_second = max(6.0, self._rate * 6.0 / 60.0)
        return _clamp(len(text) / chars_per_second, 0.3, 12.0)

    def _worker(self):
        while True:
            # Pedido de parar o Prism (interrupt/stop) é executado aqui,
            # na thread dona do backend, antes do próximo anúncio --
            # nunca pela thread do jogo ao mesmo tempo que falamos.
            if self._prism_stop_seq != self._prism_stop_done_seq:
                self._prism_stop_done_seq = self._prism_stop_seq
                self._stop_prism_backend()
            item = self._next_item()
            if item is None:  # shutdown
                self._set_ducking(False)
                self._forget_backend("prism")
                return
            if item.get("_stop_prism"):
                continue  # o topo do laço executa o stop pendente
            text = item["text"]
            self._current_priority = item["priority"]
            self._current_text = text
            self._current_started_at = time.monotonic()
            self._current_estimate = self._estimated_speech_seconds(text)
            self._speaking = True
            self._wake.clear()
            self._set_ducking(True)
            try:
                self._say(text, item["interrupt"])
                self._last_spoken_text = text
                self._last_spoken_at = time.monotonic()
                if not self._last_say_blocking and not self._shutdown:
                    # Backend enfileirou no leitor e já retornou: segura
                    # a fila (e o ducking) pela duração estimada.
                    self._wake.wait(
                        self._estimated_speech_seconds(text)
                    )
            except Exception:
                # Backend quebrou: degrada para o próximo/silencioso,
                # sem travar a thread nem o jogo.
                self.available = bool(self._backends)
                self.backend_name = (
                    self._backends[0] if self._backends else "none"
                )
            finally:
                self._speaking = False
                self._current_priority = None
                self._current_text = ""
                self._current_estimate = 0.0
                # Só mantém o ducking se ainda houver pendente que vai
                # falar de verdade. Pendente vencido (ou comum com a
                # acessibilidade desligada) será descartado sem falar:
                # contar ele aqui prendia o motor duckado para sempre,
                # porque _next_item descartava e ia esperar sem
                # desduckar (ele também desducka ao esvaziar, por
                # segurança -- os dois caminhos são idempotentes).
                if not self._has_valid_pending():
                    self._set_ducking(False)

    def _say(self, text, interrupt=False):
        """Fala ``text`` pelo primeiro backend que funcionar -- só um.

        Modos exclusivos: assim que um backend fala, retornamos; nenhum
        outro é acionado para o mesmo anúncio (nunca Prism +
        ``accessible_output2``, nem leitor + TTS, juntos). Backend que
        falha é descartado para o resto da sessão e o próximo tenta o
        mesmo texto -- assim, por exemplo, um ``accessible_output2``
        instalado mas sem NVDA/SAPI utilizável não deixa o jogador sem
        voz, e um speech-dispatcher fora do ar cai para pyttsx3/espeak.

        Exceção: falha do Prism só de criação (``create_best()`` sem
        backend utilizável; nada foi falado) não o descarta -- ele fica
        na frente da fila e é tentado de novo no próximo anúncio, para
        um leitor aberto depois do jogo passar a ser usado. Se ele
        falhar falando, é descartado como os demais. Atualiza
        :attr:`backend_name`/:attr:`available`.
        """
        index = 0
        while index < len(self._backends):
            backend = self._backends[index]
            self.backend_name = backend
            try:
                if backend == "prism":
                    ok = self._say_prism(text, interrupt)
                elif backend == "accessible_output2":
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
                # Prism/NVDA/speech-dispatcher só enfileiram no
                # leitor/motor e retornam já (o Prism pode bloquear em
                # alguns motores; a espera estimada cobre os dois casos
                # e interrupt a acorda); os demais bloqueiam até
                # terminar de falar. A thread usa isto para segurar
                # fila/ducking pela duração estimada só no primeiro caso.
                self._last_say_blocking = backend not in (
                    "prism", "accessible_output2", "speech-dispatcher"
                )
                return True
            if backend == "prism" and self._prism_creation_failed:
                # Nada foi falado e nenhum backend do Prism existia
                # agora; mantém o Prism para o próximo anúncio e segue
                # para a reserva neste texto.
                index += 1
                continue
            self._backends.pop(index)
            self._forget_backend(backend)
        # Sem backend que fale agora: fallback silencioso (last_text já
        # foi guardado). Se só restou o Prism aguardando um leitor/motor
        # aparecer, backend_name continua "prism" e ele é tentado de
        # novo no próximo anúncio.
        self.backend_name = self._backends[0] if self._backends else "none"
        self.available = False
        self._last_say_blocking = True
        return False

    def _forget_backend(self, backend):
        """Descarta os objetos de um backend que falhou (sem vazar conexão).

        Só é chamado da thread de voz (falha em :meth:`_say` ou
        shutdown do worker), que é a dona dos objetos do Prism.
        """
        if backend == "prism":
            # Soltar o backend pode descartar fala enfileirada nele --
            # aqui isso é o desejado (falhou ou estamos encerrando).
            # O contexto vai junto; um novo nasce se o Prism voltar a
            # ser tentado (falha só de criação não passa por aqui).
            self._prism_backend = None
            self._prism_context = None
            self.prism_backend_name = ""
            self.prism_is_screen_reader = None
        elif backend == "accessible_output2":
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

    def _say_prism(self, text, interrupt=False):
        """Fala pelo Prism (leitor do jogador, senão motor do sistema).

        Contexto e backend nascem aqui, na thread de voz, no primeiro
        uso, e ficam retidos: soltar o backend pode descartar a fala
        enfileirada nele, e ele não é thread-safe. ``create_best()``
        escolhe o melhor backend da máquina (Windows: NVDA/JAWS/outro
        leitor rodando, senão SAPI; Linux: Orca, senão Speech
        Dispatcher). Preferimos ``output()`` (fala + braille no leitor,
        só fala no motor) e caímos para ``speak()`` apenas se
        ``output()`` não for implementado -- qualquer outra falha
        retorna ``False`` para o próximo backend assumir o mesmo texto,
        sem repetir por outra via do próprio Prism.

        Falha de criação (``create_best()`` levanta, ex.: ``ValueError``
        sem nenhum backend utilizável, ou o backend escolhido é mudo --
        nem leitor nem motor, como clipboard/no-speech) marca
        ``_prism_creation_failed``: nada foi falado, o Prism fica para o
        próximo anúncio e a reserva fala este texto. Falha falando
        descarta o Prism para a sessão (ver :meth:`_say`).
        """
        self._prism_creation_failed = False
        backend = self._prism_backend
        if backend is None:
            backend = self._create_prism_backend()
            if backend is None:
                self._prism_creation_failed = True
                return False
        self._apply_prism_settings(backend)
        try:
            output = getattr(backend, "output", None)
            if callable(output):
                try:
                    result = output(text, interrupt=interrupt)
                except TypeError:
                    result = output(text)
                except Exception as exc:
                    if "notimplemented" not in type(exc).__name__.lower():
                        raise
                    result = self._prism_speak(backend, text, interrupt)
            else:
                result = self._prism_speak(backend, text, interrupt)
            # A API real retorna None e levanta em caso de falha;
            # False explícito também é tratado como falha.
            return result is not False
        except Exception:
            return False

    @staticmethod
    def _prism_speak(backend, text, interrupt):
        try:
            return backend.speak(text, interrupt=interrupt)
        except TypeError:
            return backend.speak(text)

    def _create_prism_backend(self):
        """Cria contexto+backend do Prism; ``None`` se indisponível.

        Roda na thread de voz. Qualquer exceção (sem backend, leitor
        fechado, biblioteca nativa quebrada) vira ``None`` -- nunca
        crash. Backend mudo (features sem ``is_screen_reader`` nem
        ``is_speech_engine``, como clipboard/no-speech, ou sem suporte
        a fala) é rejeitado: aceitar seria "falar" em silêncio e nunca
        cair para a reserva. Sem ``features`` (versão antiga/fake
        simples), aceitamos e deixamos o ``speak`` decidir.
        """
        try:
            if self._prism_context is None:
                self._prism_context = self._prism_module.Context()
            backend = self._prism_context.create_best()
            if backend is None:
                return None
            features = getattr(backend, "features", None)
            is_reader = getattr(features, "is_screen_reader", None)
            is_engine = getattr(features, "is_speech_engine", None)
            if is_reader is not None or is_engine is not None:
                if not is_reader and not is_engine:
                    return None  # mudo: clipboard/no-speech
                self.prism_is_screen_reader = bool(is_reader)
            if getattr(features, "supports_speak", None) is False and \
                    getattr(features, "supports_output", None) is False:
                self.prism_is_screen_reader = None
                return None
            name = getattr(backend, "name", "")
            self.prism_backend_name = str(name) if name else ""
            self._prism_backend = backend
            self._pick_prism_portuguese_voice(backend)
            return backend
        except Exception:
            # Contexto pode ter nascido quebrado; o próximo anúncio
            # tenta do zero.
            self._prism_context = None
            self._prism_backend = None
            self.prism_backend_name = ""
            self.prism_is_screen_reader = None
            return None

    def _pick_prism_portuguese_voice(self, backend):
        """Escolhe voz pt-BR do motor do sistema, se ele oferecer uma.

        Só para motor de fala (SAPI/Speech Dispatcher via Prism): sem
        isso, o português do jogo pode sair com a voz padrão de outro
        idioma. Leitor de tela não tem voz escolhível por aqui -- e nem
        deve: a voz é a que o jogador configurou nele. Tudo protegido:
        API ausente/erro aqui nunca impede a fala.
        """
        if self.prism_is_screen_reader:
            return
        try:
            count = int(backend.voices_count)
            best = None
            for index in range(max(0, count)):
                try:
                    language = str(
                        backend.get_voice_language(index) or ""
                    ).lower().replace("_", "-")
                except Exception:
                    continue
                if language.startswith("pt-br"):
                    best = index
                    break
                if best is None and language.startswith("pt"):
                    best = index
            if best is not None:
                backend.voice = best
        except Exception:
            pass

    def _apply_prism_settings(self, backend):
        """Aplica volume/velocidade ao motor do sistema via Prism.

        Escala do Prism: 0.0-1.0, com 0.5 = padrão do backend.
        Volume vai direto; velocidade converte de palavras/minuto com
        180 (nosso padrão) -> 0.5 e 360 -> 1.0. Leitor de tela rejeita
        esses ajustes (quem manda é a configuração dele) -- nem
        tentamos quando sabemos que é leitor, e qualquer recusa é
        ignorada: ajuste nenhum pode impedir a fala.
        """
        if self.prism_is_screen_reader:
            return
        for attribute, value in (
            ("volume", _clamp(self._volume, 0.0, 1.0)),
            ("rate", _clamp(self._rate / 360.0, 0.0, 1.0)),
        ):
            try:
                setattr(backend, attribute, value)
            except Exception:
                pass

    def _stop_prism_backend(self):
        """Para a fala atual do Prism (só da thread de voz).

        ``stop()`` pode não existir ou recusar quando nada está falando
        (ex.: erro de "não está falando"): ignoramos -- o próximo
        ``speak(interrupt=True)`` interrompe de qualquer forma, e parar
        nunca pode derrubar o backend nem a thread.
        """
        backend = self._prism_backend
        if backend is None:
            return
        stop = getattr(backend, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                pass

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
        poder tentar o mesmo texto. Interrupção intencional conta como
        ``True``: repetir a fala por outra voz/backend seria justamente o
        que o interrupt queria evitar. A marca é o processo registrado em
        ``_interrupted_procs`` por :meth:`_interrupt_current` -- no
        Windows, ``terminate()`` no PowerShell/SAPI sai com código 1,
        indistinguível de falha pelo código de saída, e era isso que fazia
        a fala interrompida repetir. Sinal (código negativo, Unix) também
        conta como interrupção.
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
                    interrupted = id(proc) in self._interrupted_procs
                    self._interrupted_procs.discard(id(proc))
            if interrupted:
                # Encerrado de propósito (interrupt/stop/desligar), seja
                # qual for o código de saída: não repete a fala nem cai
                # para outro backend.
                return True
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
    """Toca os sons reais de ``assets/audio/`` via ``pygame.mixer``.

    O pygame é importado preguiçosamente dentro da classe; sem pygame ou sem
    placa de som, todos os métodos viram no-ops seguros e :attr:`available`
    fica ``False``. Nenhum som é sintetizado: cada efeito é o arquivo real
    de :data:`SOUND_FILES` (CC0, ver ``CREDITOS_AUDIO.md``), decodificado
    preguiçosamente no primeiro uso com mixer disponível e guardado em
    cache como PCM 44100 Hz estéreo já com o ganho de mixagem. Arquivo
    ausente ou que não decodifica: aquele efeito (ou o motor) não toca e
    :meth:`play` retorna ``False`` -- fallback gracioso, sem exceção e
    sem som substituto. :attr:`missing_sounds` lista o que faltou.

    Ducking: :meth:`duck` baixa motor, motores posicionais e efeitos --
    inclusive um efeito que já estava tocando quando a voz começou --
    para uma fração do volume enquanto a voz fala, para o motor não
    enterrar o TTS; :meth:`unduck` restaura. ``Speech.attach_ducking``
    faz isso automaticamente, ou a interface pode chamar conforme
    ``Speech.is_speaking`` -- ambos idempotentes.

    Canais do mixer: 0 é o motor do jogador e 1-4 são os motores
    posicionais; esses 5 são reservados com ``pygame.mixer.set_reserved``
    (a API real do pygame -- ``reserve_channels`` não existe) e os
    efeitos comuns só usam canais a partir do 5, alocados
    explicitamente por :meth:`play`. Efeito sem canal livre não toca e
    :meth:`play` retorna ``False``, nunca ``True`` sem canal.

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
        ducked: ``True`` enquanto o ducking está ativo.
        reserved_channels: quantos canais iniciais do mixer foram
            reservados de verdade via ``set_reserved`` (5 com mixer:
            motor + posicionais; 0 headless ou se a reserva falhou --
            mesmo assim :meth:`play` nunca usa os canais 0-4).
        audio_dir: pasta dos arquivos de som em uso, ou ``None``.
        missing_sounds: tupla com os nomes de efeito (e ``"engine"`` /
            ``"engine_reverse"``) cujo arquivo não foi encontrado.
    """

    #: Fração do volume durante o ducking (voz falando por cima).
    DUCK_FACTOR = 0.3

    #: Máximo de motores de oponentes posicionais simultâneos (canais 1-4
    #: do mixer; o canal 0 é o motor do jogador).
    MAX_POSITIONAL_ENGINES = 4

    def __init__(self, volume=1.0, audio_dir=None):
        """Cria o banco de sons.

        ``volume`` é o volume mestre (0.0-1.0). ``audio_dir`` força a
        pasta dos arquivos reais; sem ele, vale :func:`find_audio_dir`
        (``ETERNAL_CART_AUDIO_DIR``, ``assets/audio`` do projeto, bundle
        do PyInstaller ou diretório atual).
        """
        self._volume = _clamp(float(volume), 0.0, 1.0) \
            if isinstance(volume, (int, float)) else 1.0
        self.audio_dir = audio_dir if audio_dir else find_audio_dir()
        # Caches de PCM decodificado dos arquivos reais, preenchidos
        # preguiçosamente no primeiro uso -- construir o banco não
        # decodifica nada, com ou sem mixer. Valor None = arquivo
        # ausente/ilegível (não tenta de novo a cada quadro).
        self._effect_pcm_cache = {}
        self._file_pcm_cache = {}
        self._engine_pcm_cache = {}
        self._cache_lock = threading.Lock()
        self._ducked = False
        self._duck_factor = 1.0
        self._pygame = None
        self._sound_cache = {}
        self._engine_channel = None
        self._engine_running = False
        self._engine_ratio = None
        self._engine_key = None
        self._engine_pan = 0.0
        self._engine_last_update = 0.0
        # key -> {channel, channel_index, ratio, engine_key, pan, gain,
        #         last_update}
        self._positional_engines = {}
        # Efeitos comuns tocando: índice do canal -> volume pedido em
        # play() (antes de mestre/ducking). É o que permite ao ducking
        # alcançar um efeito que já estava tocando, e ao set_volume
        # valer também para ele. Entrada sai quando o canal libera.
        self._effect_channels = {}
        self.reserved_channels = 0
        self.last_positional = None
        self.available = self._init_mixer()
        if self.available:
            # Com mixer, aquece o cache em segundo plano: construir o
            # banco não espera a decodificação dos arquivos e o primeiro
            # uso de cada efeito não trava um quadro do jogo. Headless,
            # nada é decodificado.
            threading.Thread(
                target=self._warm_sound_cache,
                name="kart-sound-warmup", daemon=True,
            ).start()

    def _warm_sound_cache(self):
        for name in SOUND_DESCRIPTIONS:
            try:
                self._effect_pcm(name)
            except Exception:
                pass
        for _hz, filename in ENGINE_BANDS:
            try:
                self._file_pcm(filename)
            except Exception:
                pass
        try:
            self._file_pcm(ENGINE_REVERSE_FILE)
        except Exception:
            pass

    @property
    def missing_sounds(self):
        """Nomes cujo arquivo real não existe na pasta de sons.

        Inclui ``"engine"`` se alguma banda do motor faltar e
        ``"engine_reverse"`` se faltar o loop da ré. Só confere a
        existência dos arquivos (não decodifica), então funciona também
        headless -- é o diagnóstico para a interface avisar que a pasta
        ``assets/audio/`` não veio na instalação.
        """
        missing = []
        for name, filename in SOUND_FILES.items():
            if not self._file_exists(filename):
                missing.append(name)
        if any(not self._file_exists(filename)
               for _hz, filename in ENGINE_BANDS):
            missing.append("engine")
        if not self._file_exists(ENGINE_REVERSE_FILE):
            missing.append("engine_reverse")
        return tuple(missing)

    def _file_exists(self, filename):
        if not self.audio_dir:
            return False
        try:
            return os.path.isfile(os.path.join(self.audio_dir, filename))
        except Exception:
            return False

    def _file_pcm(self, filename):
        """PCM estéreo 44100 Hz do arquivo real, ou ``None``.

        Decodifica com o próprio mixer (``pygame.mixer.Sound(arquivo)``
        já converte para o formato do mixer, que realinhamos para
        44100 Hz/16-bit/estéreo) e guarda em cache. Arquivo ausente,
        formato não suportado ou mixer indisponível: ``None``, sem
        exceção -- quem chama trata como silêncio daquele som.
        """
        if filename in self._file_pcm_cache:
            return self._file_pcm_cache[filename]
        pcm = None
        if self.available and self._file_exists(filename):
            try:
                sound = self._pygame.mixer.Sound(
                    os.path.join(self.audio_dir, filename)
                )
                raw = sound.get_raw()
                if raw and len(raw) >= 4:
                    pcm = bytes(raw[:len(raw) - (len(raw) % 4)])
            except Exception:
                pcm = None
        with self._cache_lock:
            self._file_pcm_cache[filename] = pcm
        return pcm

    def _effect_pcm(self, name):
        """PCM do efeito ``name`` já com ganho de mixagem, ou ``None``."""
        if name in self._effect_pcm_cache:
            return self._effect_pcm_cache[name]
        filename = SOUND_FILES.get(name)
        raw = self._file_pcm(filename) if filename else None
        pcm = _gain_pcm(raw, _SOUND_GAIN.get(name, 1.0)) if raw else None
        with self._cache_lock:
            self._effect_pcm_cache[name] = pcm
        return pcm

    def _engine_pcm(self, ratio):
        """``(chave, PCM)`` do loop do motor para ``ratio``, ou ``(None, None)``.

        A chave ``(arquivo, fator)`` identifica banda+tom: o loop só é
        reiniciado quando ela muda de verdade. O PCM é a gravação real
        reamostrada para o tom da velocidade, com o ganho do motor (ou
        o da ré, mais baixo). Banda ausente: ``(None, None)`` e o motor
        fica mudo, sem exceção.
        """
        filename, factor = _engine_band_for(ratio)
        key = (filename, round(factor, 2))
        if key in self._engine_pcm_cache:
            return key, self._engine_pcm_cache[key]
        raw = self._file_pcm(filename)
        if raw is None:
            pcm = None
        else:
            gain = (_REVERSE_ENGINE_GAIN
                    if filename == ENGINE_REVERSE_FILE else _ENGINE_GAIN)
            pcm = _gain_pcm(_resample_pcm(raw, key[1]), gain)
        with self._cache_lock:
            if len(self._engine_pcm_cache) > 96:
                self._engine_pcm_cache.clear()
            self._engine_pcm_cache[key] = pcm
        return (key if pcm is not None else None), pcm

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
            except Exception:
                pass
            # Canal 0 = motor do jogador; 1-4 = motores posicionais de
            # oponentes. Reservados para a alocação automática do mixer
            # (Sound.play) nunca roubar esses canais. A API do pygame é
            # set_reserved(count) -- reserve_channels não existe, e a
            # chamada antiga levantava AttributeError engolida pelo
            # except, deixando os canais sem reserva nenhuma. Guardamos
            # o retorno para a reserva ser verificável de verdade.
            # (play() ainda aloca explicitamente a partir do canal 5:
            # find_channel() do pygame ignora a reserva, então não
            # dependemos só dela.)
            try:
                self.reserved_channels = int(
                    pygame.mixer.set_reserved(
                        1 + self.MAX_POSITIONAL_ENGINES
                    )
                )
            except Exception:
                self.reserved_channels = 0
            self._pygame = pygame
            return True
        except Exception:
            self._pygame = None
            return False

    # -- API pública -------------------------------------------------------

    def play(self, name, pan=0.0, volume=1.0):
        """Toca o efeito ``name`` com panorâmica e volume próprios.

        ``pan`` -1.0 (esquerda) a +1.0 (direita) -- é assim que o som
        ``"curve"`` indica o lado da curva. Nome desconhecido, ausência
        de áudio ou arquivo do efeito ausente: no-op retornando
        ``False``. O arquivo real é decodificado preguiçosamente no
        primeiro uso e fica em cache.

        O canal é alocado explicitamente do pool de efeitos (a partir
        do canal 5; 0 é o motor e 1-4 os posicionais, reservados via
        ``set_reserved``): nem ``Sound.play()`` nem ``find_channel()``
        decidem por nós -- o segundo ignora a reserva no pygame. Sem
        canal livre no pool, retorna ``False`` sem tocar nada; retorna
        ``True`` só quando um canal de verdade foi alocado e o som
        disparado nele. O canal fica registrado para o ducking (e o
        volume mestre) alcançar o efeito mesmo já tocando.
        """
        if not self.available or name not in SOUND_DESCRIPTIONS:
            return False
        pcm = self._effect_pcm(name)
        if pcm is None:
            return False
        try:
            pan = _clamp(float(pan), -1.0, 1.0)
            effect_volume = _clamp(float(volume), 0.0, 1.0)
            level = self._volume * self._duck_factor * effect_volume
            sound = self._get_sound(name, pcm, pan)
            if sound is None:
                return False
            first_effect_channel = 1 + self.MAX_POSITIONAL_ENGINES
            num_channels = self._pygame.mixer.get_num_channels()
            for index in range(first_effect_channel, num_channels):
                channel = self._pygame.mixer.Channel(index)
                if channel.get_busy():
                    continue
                # Volume antes do play: sem um primeiro buffer no
                # volume que o canal tinha do efeito anterior.
                channel.set_volume(level)
                channel.play(sound)
                self._effect_channels[index] = effect_volume
                return True
            return False  # pool cheio: sem canal, sem som, sem fingir
        except Exception:
            return False

    def _apply_effect_volumes(self):
        """Reaplica mestre x ducking nos efeitos que já estão tocando.

        Canal que já liberou sai do registro (e não tem o volume
        mexido: ele pode ter sido reusado por fora do banco).
        """
        if not self.available:
            self._effect_channels.clear()
            return
        for index, effect_volume in list(self._effect_channels.items()):
            try:
                channel = self._pygame.mixer.Channel(index)
                if not channel.get_busy():
                    del self._effect_channels[index]
                    continue
                channel.set_volume(
                    self._volume * self._duck_factor * effect_volume
                )
            except Exception:
                self._effect_channels.pop(index, None)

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

    @property
    def ducked(self):
        """``True`` enquanto o ducking (voz por cima) está ativo."""
        return self._ducked

    def duck(self, factor=None):
        """Baixa motor/efeitos para ``factor`` do volume (padrão 0,3).

        Para chamar enquanto a voz fala -- ou deixar
        ``Speech.attach_ducking(self)`` chamar sozinho. Alcança o
        motor, os posicionais e os efeitos que já estão tocando.
        Idempotente: chamar de novo só atualiza o fator. Retorna o
        fator aplicado. Funciona também headless (só o estado
        lógico), sem exceção.
        """
        try:
            self._duck_factor = _clamp(
                float(self.DUCK_FACTOR if factor is None else factor),
                0.0, 1.0,
            )
        except (TypeError, ValueError):
            self._duck_factor = self.DUCK_FACTOR
        self._ducked = True
        self._apply_engine_volume()
        for entry in self._positional_engines.values():
            self._apply_positional_volume(entry)
        # Efeito que já estava tocando também baixa (não só os próximos).
        self._apply_effect_volumes()
        return self._duck_factor

    def unduck(self):
        """Restaura o volume cheio após o ducking. Idempotente."""
        self._ducked = False
        self._duck_factor = 1.0
        self._apply_engine_volume()
        for entry in self._positional_engines.values():
            self._apply_positional_volume(entry)
        self._apply_effect_volumes()
        return self._duck_factor

    def _apply_engine_volume(self):
        """Volume/pan do motor do jogador no canal (sem reiniciar o loop)."""
        if self._engine_channel is None:
            return
        level = self._volume * self._duck_factor * 0.8
        pan = self._engine_pan
        left = level if pan <= 0 else level * (1.0 - pan)
        right = level if pan >= 0 else level * (1.0 + pan)
        try:
            self._engine_channel.set_volume(left, right)
        except TypeError:
            try:
                self._engine_channel.set_volume(level)
            except Exception:
                pass
        except Exception:
            pass

    def set_volume(self, volume):
        """Define o volume mestre dos efeitos (0.0-1.0), inclusive o motor.

        Respeita o ducking ativo: o volume ouvido é mestre x fator de
        ducking, e ``unduck()`` volta ao mestre cheio.
        """
        try:
            self._volume = _clamp(float(volume), 0.0, 1.0)
        except (TypeError, ValueError):
            return
        self._apply_engine_volume()
        for entry in self._positional_engines.values():
            self._apply_positional_volume(entry)
        self._apply_effect_volumes()

    def start_engine(self):
        """Liga o som contínuo do motor (marcha lenta até o 1º update)."""
        if not self.available:
            self._engine_running = True  # estado lógico, mesmo sem áudio
            return
        self._engine_running = True
        self._engine_ratio = None  # força (re)iniciar o loop real
        self._engine_key = None
        self.update_engine(0.0, self._engine_pan)

    def update_engine(self, speed_ratio, pan=0.0):
        """Atualiza o motor real: banda e tom sobem com ``speed_ratio``.

        ``speed_ratio``: 0 = marcha lenta, 1 = velocidade máxima normal,
        até ~1,5 = turbo (o tom continua subindo além do normal; o jogo
        manda até 1,3) e negativo até -0,6 = ré, com loop de zumbido
        próprio e mais baixo. O som é sempre um dos loops reais de
        ``assets/audio/`` (ver ``ENGINE_BANDS``), reamostrado para o tom
        da velocidade; banda ausente = motor mudo, sem exceção. ``pan``
        posiciona o motor (ex.: levemente para o lado da curva) pelo
        volume esquerdo/direito do canal, sem reiniciar o loop. Se o
        motor ainda não foi ligado, liga. O loop só reinicia quando a
        banda muda ou o tom muda de verdade, com limite de ~11x/s, para
        não picotar a gravação durante a aceleração.
        """
        try:
            ratio = _clamp_engine_ratio(float(speed_ratio))
            pan = _clamp(float(pan), -1.0, 1.0)
        except (TypeError, ValueError):
            return
        self._engine_running = True
        self._engine_ratio, self._engine_pan = ratio, pan
        if not self.available:
            return
        # Pan/volume no canal: barato, pode ir a cada quadro.
        self._apply_engine_volume()
        key, pcm = self._engine_pcm(ratio)
        if pcm is None:
            return  # arquivo do motor ausente: silêncio gracioso
        channel_busy = (self._engine_channel is not None
                        and self._engine_channel.get_busy())
        if channel_busy and key == self._engine_key:
            return
        now = time.monotonic()
        if (channel_busy and self._engine_key is not None
                and key[0] == self._engine_key[0]
                and abs(key[1] - self._engine_key[1]) < 0.04):
            return  # mesmo loop, tom quase igual: não picota
        if (channel_busy
                and now - self._engine_last_update < 0.09):
            return  # reiniciar no máximo ~11x/s durante a aceleração
        try:
            if self._engine_channel is None:
                self._engine_channel = self._pygame.mixer.Channel(0)
            sound = self._pygame.mixer.Sound(buffer=pcm)
            self._apply_engine_volume()
            self._engine_channel.play(sound, loops=-1)
            self._engine_key = key
            self._engine_last_update = now
        except Exception:
            pass

    def stop_engine(self):
        """Desliga o som do motor."""
        self._engine_running = False
        self._engine_ratio = None
        self._engine_key = None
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
        dele), ``speed_ratio`` -0,6..1,5 (tom do motor; negativo é ré,
        acima de 1 é turbo) e a posição relativa
        ao jogador (ver :func:`positional_gain`). Pan/volume são aplicados
        no canal estéreo a cada chamada, sem reiniciar o loop real; o
        loop só reinicia quando a banda/tom muda de verdade, com o mesmo
        limite de ~11x/s do motor do jogador. Arquivo do motor ausente:
        o oponente fica mudo (retorna ``True``, estado lógico mantido).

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
            ratio = _clamp_engine_ratio(float(speed_ratio))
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
                "engine_key": None,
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
            entry["ratio"] = ratio
            engine_key, pcm = self._engine_pcm(ratio)
            if pcm is None:
                return True  # motor ausente: oponente mudo, sem erro
            channel_busy = entry["channel"].get_busy()
            if channel_busy and engine_key == entry["engine_key"]:
                return True
            if (channel_busy and entry["engine_key"] is not None
                    and engine_key[0] == entry["engine_key"][0]
                    and abs(engine_key[1] - entry["engine_key"][1]) < 0.04):
                return True  # mesmo loop, tom quase igual
            if channel_busy and now - entry["last_update"] < 0.09:
                return True  # tom atualiza na próxima chamada liberada
            sound = self._pygame.mixer.Sound(buffer=pcm)
            entry["channel"].play(sound, loops=-1)
            self._apply_positional_volume(entry)
            entry["engine_key"] = engine_key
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
        level = self._volume * self._duck_factor * 0.8 * entry["gain"]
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
        self._effect_channels.clear()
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
