"""Servidor online do jogo de kart acessível (somente biblioteca padrão).

Protocolo (resumo; ver PROTOCOLO.md na raiz do projeto para o texto completo)
------------------------------------------------------------------------------
Transporte: TCP sobre **IPv4** (endereços IPv6 não são aceitos), mensagens
JSON delimitadas por newline (``\\n``), UTF-8. Porta padrão: 8765. Cada
linha é um objeto JSON com o campo ``"type"``.

Versão do protocolo: o cliente atualizado envia ``{"type":"hello",
"version":1}`` ao conectar e recebe ``{"type":"hello_ack","version":1}``;
``create_room``/``join_room`` também carregam ``"version"``. Versão
incompatível recebe ``error`` claro e a conexão é encerrada. Cliente antigo,
sem ``hello`` e sem ``version``, continua aceito (é a mesma versão 1, só sem
o campo). A dificuldade (``difficulty``) é guardada e mostrada na sala e vale
na física da corrida online (assistência lateral do fácil), igual ao
cue do cliente; não há pilotos do computador online.

Cliente -> servidor:
    {"type":"hello","version":1}
    {"type":"list_rooms","version":1}        (lista as salas públicas)
    {"type":"create_room","name":...,"room_name":...,"track_index":0,
     "difficulty":"normal","laps":3,"vehicle":"carro","version":1}
    {"type":"join_room","code":"ABCD","name":...,"vehicle":"moto",
     "version":1}
        (``vehicle`` é opcional, Etapa 5D: ausente = cliente antigo
         corre de carro; "carro"/"moto" válidos; outro valor é
         erro explícito sem criar/entrar em sala. O snapshot de
         cada jogador traz o veículo dele.)
        (espera/finished com vaga: jogador no lobby; corrida em
         andamento ou jogadores lotados: espectador na fila de
         promoção; role:"spectator" explícito = só assistir)
    {"type":"spectate","direction":"next"|"previous"}
    {"type":"spectate","target_id":...}       (troca o piloto assistido)
    {"type":"ready","ready":true|false}    (sem o campo = pronto)
    {"type":"start"}                       (somente o anfitrião)
    {"type":"input","steer":-1..1,"accelerate":bool,"drift":bool,
     "brake":bool,"use_item":bool}         (reenvie periodicamente: sem
                                             input novo por 2 s o comando
                                             volta ao neutro)
    {"type":"leave"}
    {"type":"resume","code":...,"player_id":...,"resume_token":...,
     "resume_id":<nonce do episódio>,
     "resume_proof_commit":<sha256 do segredo 0>,"version":1}
        (retomada idempotente; token anterior exige revelação de
         uso único via resume_challenge/resume_proof_reveal)
    {"type":"abandon_resume",...idem...}  (close() durante a retomada:
     libera a vaga na hora; resposta {"type":"left"}; "leave" também
     confirma com {"type":"left"})
    {"type":"ping"}

Servidor -> cliente:
    {"type":"hello_ack","version":1,"capabilities":[...],
     "public_server_placeholder":"servidor-eternal-cart.invalid:8765"}
    {"type":"room_list","rooms":[{code,name,state,joinable_as,...}]}
    {"type":"spectating","spectating_id":...,"target":{...},
     "snapshot":{...},"message":"Assistindo ..."}
    {"type":"role_changed","role":"player",...} (fila de promoção:
        espectador vira jogador quando abre vaga/fim da corrida)
    {"type":"room_closed","code":...,"message":...}
    {"type":"room_created","code":...,"player_id":...,"is_host":true,
     "version":1,"room":{...}}
    {"type":"joined","code":...,"player_id":...,"is_host":false,
     "version":1,"room":{...}}
    {"type":"room_update","room":{code,track_index,difficulty,laps,state,
                                   host_id,players:[{id,name,ready,is_host}]}}
    {"type":"race_started","snapshot":{...}}   (snapshot traz track_index,
        laps e difficulty da sala, para o convidado usar a pista certa)
    {"type":"state","snapshot":{...},"events":[...]}   (~20x/s na corrida;
        events contém só os eventos do jogador que recebe + os globais)
    {"type":"race_finished","results":[{id,name,position,time,dnf}],
     "snapshot":{...},"dnf":[ids]}
    {"type":"error","message":...}
    {"type":"pong"}

Regras: salas públicas aparecem em ``list_rooms`` (o código é só o
identificador interno que o cliente futuro envia ao escolher na lista;
o jogador não digita IP nem código). Sala privada (``private``) fica
fora da lista, tem código de 6 letras e privacidade ilegível é
recusada sem criar sala (fail-closed, nunca vira pública). Quem cria
a sala é o admin/anfitrião e só ele inicia. Sala em espera
(``lobby``) ou aguardando revanche (``finished``) com vaga: quem
entra vira jogador no lobby. Corrida em andamento (``racing``) ou
jogadores lotados: quem entra vira espectador NA FILA de promoção
(ordem de entrada; promovido ao abrir vaga/fim da corrida, antes de
qualquer recém-chegado — ninguém fura a fila; espectador offline em
graça é pulado por quem está online e promove ao retomar com vaga;
espectador voluntário explícito não é promovido; já
``role:"spectator"`` com ``wants_player:true`` e vaga de jogador
aberta no lobby/finished entra direto como jogador, sem ficar preso
na fila com vaga livre). Recebe os estados
e pode alternar o piloto assistido com ``spectate``. No máximo 8
jogadores e 16 espectadores por sala; treino solo online é
permitido. Se o admin sair/expirar, migra para o jogador ONLINE
mais antigo (nunca offline; sem online, o próximo online assume; ao
fim da corrida admin offline também migra, p/ a revanche não travar).
Sala sem jogadores fecha com aviso a quem assistia, salvo fila
offline em graça aguardando retomada — inclusive se o último jogador
sair no meio da corrida: a corrida abandonada volta p/ o lobby, a
vaga offline é preservada até retomar/expirar e quem está online na
fila promove a jogador/admin no lobby reaberto (quem não couber fica
na fila; ninguém é ejetado perdendo o lugar). A posição falada na
fila conta só quem está online à frente (offline é pulado). Depois
que o primeiro jogador
termina, os demais têm um prazo (60 s por padrão, ``dnf_timeout``) para
terminar; quem não terminar é classificado como DNF (``"dnf": true``,
``"time": null``) e a corrida é encerrada para todos, mesmo com jogador
parado/AFK. Inputs são validados/limitados e expiram; mensagens inválidas
geram ``error`` sem derrubar a conexão nem o servidor. Há limites
para uso na internet: conexões simultâneas (total e por IP), salas
(total e por IP responsável — criador enquanto estiver na sala;
se ele sair, a cota passa p/ o admin atual/participante mais antigo
que ficou, liberando o criador sem abrir brecha p/ ocupar salas),
TTL de sala sem atividade no lobby/
finished e duração máxima de corrida (um IP/sala não ocupa o
servidor para sempre), mensagens/ações por segundo, força bruta só
sobre código/token errado (falha legítima de sala cheia/corrida em
andamento não conta; lockout barra privada/inexistente, não sala
pública da lista), ociosidade e tempo de envio por cliente (cliente
lento é desconectado sem travar o broadcast da sala). Churn de
entrar/sair/criar não amplifica broadcast: entradas bem-sucedidas têm
teto por conexão e por IP, e ``room_update`` é coalescido por sala
(no máximo 2/s por participante, com atualização final garantida;
início/fim de corrida furam a coalescência). ``list_rooms`` também
não amplifica: teto por IP em janela deslizante (reconexão em
paralelo não zera o limite) + cache curto do resumo invalidado a
cada mudança de sala. O TTL de sala ociosa nunca expira sala com
vaga em graça antes de a graça acabar (piso = graça).

Arquitetura: uma thread de leitura e uma de envio por cliente conectado
(fila de saída limitada e buffer de envio pequeno: enviar nunca bloqueia
quem faz broadcast e quem para de ler é desconectado em poucos segundos)
e, durante a corrida, uma thread de tick por sala a 20 Hz com passo fixo
e recuperação de atraso (ticks atrasados rodam em seguida, até um teto,
para a taxa média do broadcast se manter em 20 Hz sob carga). O snapshot
é serializado uma única vez por tick para todos os jogadores. A
simulação em si fica em ``kart_acessivel.race.OnlineRace`` e as
pistas em ``kart_acessivel.track.get_tracks()``; este módulo só cuida de
rede e salas.
"""

from __future__ import annotations

import base64
import contextlib
import decimal
import errno
import fractions
import json
import logging
import math
import hashlib
import heapq
import hmac
import random
import secrets
import socket
import string
import threading
import time
import uuid
from collections import deque

try:  # Import relativo (uso normal, como pacote).
    from .race import OnlineRace
    from .track import get_tracks
    from .vehicles import VEHICLE_IDS
except ImportError:  # pragma: no cover - execução direta do arquivo.
    from race import OnlineRace  # type: ignore[no-redef]
    from track import get_tracks  # type: ignore[no-redef]
    from vehicles import VEHICLE_IDS  # type: ignore[no-redef]


def _parse_vehicle(message):
    """Veículo opcional de create/join (Etapa 5D, compatibilidade).

    Ausente (cliente antigo) -> ``"carro"``; ``"carro"``/``"moto"``
    (caixa/espaços tolerados) -> o veículo; qualquer outro valor ->
    ``None`` (erro explícito, sem criar/entrar em sala, como a
    dificuldade inválida).
    """
    if "vehicle" not in message:
        return "carro"
    raw = message.get("vehicle")
    if isinstance(raw, str):
        value = raw.strip().lower()
        if value in VEHICLE_IDS:
            return value
    return None

__all__ = [
    "KartServer", "DEFAULT_HOST", "DEFAULT_PORT", "MAX_PLAYERS",
    "PROTOCOL_VERSION", "DEFAULT_DNF_TIMEOUT", "DEFAULT_INPUT_TIMEOUT",
    "DEFAULT_IDLE_TIMEOUT", "DEFAULT_SEND_TIMEOUT", "MAX_CONNECTIONS",
    "MAX_ROOMS", "MAX_MESSAGES_PER_SECOND",
    "DEFAULT_RECONNECT_GRACE", "MAX_INPUTS_PER_SECOND",
    "LOBBY_SILENCE_TIMEOUT", "MAX_RECONNECT_GRACE",
    "MAX_RECONNECT_WINDOW", "MIN_IDLE_TIMEOUT", "MAX_SEND_TIMEOUT",
    "MAX_SPECTATORS", "PUBLIC_SERVER_PLACEHOLDER",
    "PUBLIC_SERVER_HOST_PLACEHOLDER", "SERVER_CAPABILITIES",
    "MAX_CONNECTIONS_PER_IP", "MAX_ROOMS_PER_IP",
    "DEFAULT_ROOM_IDLE_TIMEOUT", "DEFAULT_RACE_TIMEOUT",
    "ROOM_UPDATE_MIN_INTERVAL", "ROOM_ENTRY_LIMIT_PER_CONNECTION",
    "ROOM_ENTRY_LIMIT_PER_IP", "ROOM_ENTRY_WINDOW",
    "LIST_ROOMS_LIMIT_PER_IP", "LIST_ROOMS_WINDOW",
    "ROOM_LIST_CACHE_TTL",
]

log = logging.getLogger(__name__)

#: Versão atual do protocolo de rede (campo ``version`` do handshake).
PROTOCOL_VERSION = 1

DEFAULT_HOST = "0.0.0.0"  # IPv4: todas as redes locais.
DEFAULT_PORT = 8765
MAX_PLAYERS = 8
MAX_SPECTATORS = 16
# Placeholder do servidor fixo futuro: o cliente (etapa seguinte) vai
# trazer o endereço embutido e NÃO pedir IP/código ao jogador. O domínio
# ``.invalid`` é reservado e nunca resolve: é impossível conectar nele
# por engano antes de Jonathan subir o servidor e trocar pelo endereço
# real. Este servidor apenas anuncia o placeholder no hello_ack para o
# cliente futuro conferir a configuração; ele escuta em --host/--port.
PUBLIC_SERVER_HOST_PLACEHOLDER = "servidor-eternal-cart.invalid"
PUBLIC_SERVER_PLACEHOLDER = f"{PUBLIC_SERVER_HOST_PLACEHOLDER}:{8765}"
SERVER_CAPABILITIES = (
    "list_rooms", "public_rooms", "private_rooms", "lobby",
    "admin_start", "spectator", "spectate_switch",
    "spectator_promotion", "promotion_queue",
)
TICK_HZ = 20.0
MAX_CATCHUP_TICKS = 4  # Ticks de recuperação por acordada do loop de tick
                       # (atraso maior é descartado, sem "teleporte").
MAX_LINE_BYTES = 64 * 1024  # Tamanho máximo de uma mensagem do cliente.
MAX_NAME_LEN = 24
MIN_LAPS = 1
MAX_LAPS = 10

# Limites/tempos padrão (todos configuráveis no construtor de KartServer).
DEFAULT_DNF_TIMEOUT = 60.0   # s após o 1º terminar para encerrar com DNF.
DEFAULT_INPUT_TIMEOUT = 2.0  # s sem input novo -> comando neutro.
DEFAULT_IDLE_TIMEOUT = 30.0   # s sem nenhuma mensagem -> desconecta.
                              # O NetClient sonda com ping após ~4 s
                              # de silêncio, então 30 s não derruba quem
                              # espera na sala; 180 s fazia a janela de
                              # retomada (detecção + graça) durar 210 s.
DEFAULT_SEND_TIMEOUT = 2.0   # s para enviar a um cliente antes de cortá-lo.
MAX_CONNECTIONS = 64         # conexões TCP simultâneas.
MAX_CONNECTIONS_PER_IP = 24  # teto por IP: 1 endereço (mesmo atrás de
                             # NAT, cabe uma sala cheia de 8+16) não
                             # ocupa o servidor inteiro.
MAX_ROOMS = 32               # salas simultâneas.
MAX_ROOMS_PER_IP = 4         # salas vivas criadas pelo mesmo IP.
DEFAULT_ROOM_IDLE_TIMEOUT = 3600.0  # s sem atividade da sala (entrar,
                             # sair, ready, retomar, promover) no
                             # lobby/finished -> sala encerrada com
                             # aviso. Ping sozinho NÃO renova: sala
                             # abandonada não ocupa a lista para
                             # sempre. Corrida em andamento é isenta.
DEFAULT_RACE_TIMEOUT = 3600.0  # s de duração máxima de uma corrida:
                             # ninguém termina e ninguém sai -> DNF
                             # de quem não terminou e encerra (o tick
                             # de 20 Hz não roda para sempre).
MAX_MESSAGES_PER_SECOND = 120  # por conexão (input a 20 Hz cabe folgado).
ROOM_UPDATE_MIN_INTERVAL = 0.5  # s entre room_update da mesma sala:
                             # churn (entrar/sair/ready/retomar) é
                             # coalescido a no máximo 2/s por
                             # participante, com a atualização final
                             # entregue no fim do intervalo -- uma
                             # conexão não vira dezenas de broadcasts
                             # por segundo p/ a sala inteira (24).
                             # Início/fim de corrida são imediatos.
ROOM_ENTRY_LIMIT_PER_CONNECTION = 6   # entradas bem-sucedidas
ROOM_ENTRY_LIMIT_PER_IP = 36          # (create/join) na janela,
ROOM_ENTRY_WINDOW = 30.0              # por conexão e por IP: trocar
                             # de sala algumas vezes cabe folgado (e
                             # uma sala cheia atrás de NAT, 24, também),
                             # mas join/leave em loop p/ amplificar
                             # broadcast/snapshot é barrado com
                             # rate_limited. Falha legítima de estado
                             # não consome entrada; resume com token
                             # correto nunca é barrado nem consome.
LIST_ROOMS_LIMIT_PER_IP = 30  # list_rooms ACEITOS por IP na janela
LIST_ROOMS_WINDOW = 10.0      # deslizante: abrir "Jogar online" e
                             # atualizar de vez em quando (mesmo uma
                             # sala cheia atrás de NAT, 24, listando
                             # e atualizando) cabe folgado, mas
                             # reconectar em paralelo / listar em
                             # loop do mesmo IP não amplifica a
                             # resposta (a lista densa tem ~19 KiB):
                             # teto médio de 3 listas/s por IP, com
                             # rate_limited + espera falável. Só
                             # lista aceita consome; tentativa
                             # barrada não prorroga a espera. O
                             # limite por conexão (0,2 s) continua.
ROOM_LIST_CACHE_TTL = 0.25    # s de cache do room_list serializado:
                             # rajada de IPs distintos não reconstrói
                             # o resumo de todas as salas a cada
                             # pedido. Mudança de sala (broadcast)
                             # invalida na hora; o TTL é só o teto
                             # de idade se algo escapar da invalidação.
MAX_INPUTS_PER_SECOND = 60    # inputs/s por jogador (jogo envia a 20 Hz;
                               # excesso é descartado, sem erro falado).
DEFAULT_RECONNECT_GRACE = 30.0  # s que a vaga/kart ficam guardados após
                                # uma queda (não após saída proposital),
                                # para reconectar com o token de retomada.
# Envelope suportado da retomada (rodada 4): detecção de queda em
# sala é garantida em <=30 s (watchdog de lobby/finished; 15 s na
# corrida) mesmo com idle_timeout=None/600, a graça é limitada a
# 80 s e a janela total (detecção+graça) a 110 s. Assim o orçamento
# do cliente (janela+5 <= 115 s, teto absoluto 120 s) e a validade
# do token anterior (janela+5, com prova de episódio) sempre cobrem
# a retentativa -- configuração fora do envelope é limitada, nunca
# quebra a idempotência em silêncio (antes idle=600 gerava janela
# de 630 s, token anterior de 60 s e orçamento do cliente de 120 s).
MAX_RECONNECT_GRACE = 80.0
MAX_RECONNECT_WINDOW = 110.0
LOBBY_SILENCE_TIMEOUT = 30.0    # s sem mensagem em sala (lobby/
                                # finished) = queda p/ a graça, mesmo
                                # com idle_timeout=None ou gigante.
RESUME_IDEMPOTENCY_MARGIN = 5.0  # validade do token anterior =
                                # janela + esta margem (com prova).
LEGACY_PREV_TOKEN_WINDOW = 20.0  # cliente antigo sem prova de
                                # episódio: token anterior só cobre
                                # a retentativa imediata (~8 s).
RESUME_CHALLENGE_THROTTLE = 0.1  # s entre resume_challenge na
                                # mesma conexão (rodada 6: sem
                                # throttle, 60 pedidos sem prova
                                # geravam 60 respostas instantâneas
                                # na mesma conexão; repetidos são
                                # coalescidos numa resposta final
                                # atrasada no máximo este intervalo,
                                # então o legítimo nunca é barrado
                                # nem aprende prazo da vaga).
ACCEPT_RETRY_PAUSE = 0.05       # pausa curta antes de repetir o
                                # accept após erro transitório
                                # (ECONNABORTED/EMFILE/ECONNRESET:
                                # sem pausa, EMFILE persistente
                                # viraria loop ocupado).
DUPLICATE_RESUME_THROTTLE = 0.1  # s entre respostas a duplicados
                                # NA MESMA CONEXÃO (rodada 5: o
                                # throttle era por vaga e compartilhado
                                # -- flood sem prova roubava a resposta
                                # do legítimo; agora a prova vem antes
                                # e cada conexão tem o seu throttle,
                                # então a 1ª resposta do legítimo é
                                # garantida e flood não amplifica).
# Envelope de TODA a configuração numérica (rodada 5): valor fora
# do envelope é limitado (ou rejeitado limpo, no caso da porta) na
# construção -- nunca derruba a thread de accept em silêncio
# (send_timeout=1e12 estourava OverflowError no settimeout de cada
# cliente e max_connections=10**18 no listen()).
MAX_SEND_TIMEOUT = 30.0
MAX_DNF_TIMEOUT = 600.0
MAX_INPUT_TIMEOUT = 60.0
MIN_IDLE_TIMEOUT = 10.0   # piso: o NetClient sonda com ping após
                          # ~4 s de silêncio; idle menor derrubava
                          # cliente saudável em ciclo antes do ping.
MAX_IDLE_TIMEOUT = 3600.0
MAX_CONNECTIONS_CAP = 1024
MAX_ROOMS_CAP = 1024
MAX_MESSAGES_PER_SECOND_CAP = 10000
MAX_JOIN_FAILURE_LIMIT = 1000
MAX_JOIN_FAILURE_WINDOW = 3600.0
MAX_ROOM_IDLE_TIMEOUT = 86400.0  # tetos do envelope p/ os prazos
MAX_RACE_TIMEOUT = 86400.0       # do servidor multiplayer (main).
JOIN_FAILURE_LIMIT = 5       # códigos errados por conexão na janela...
JOIN_IP_FAILURE_LIMIT = 20   # ...e por IP (somando as conexões dele)...
JOIN_FAILURE_WINDOW = 60.0   # ...nesta janela, em segundos; depois, espera.
MAX_OUTBOX_MESSAGES = 64     # fila de saída por cliente (cliente lento cai:
                             # 64 mensagens ≈ 3,2 s de estados a 20 Hz).
RACE_SILENCE_TIMEOUT = 15.0  # s sem nenhuma mensagem durante a
                             # corrida (input vai a 20 Hz, ping a
                             # cada ~2 s) = par half-open/morto:
                             # derruba e entra a graça de retomada,
                             # sem esperar o idle_timeout.
SEND_BUFFER_BYTES = 16 * 1024  # SO_SNDBUF por cliente: buffer de kernel
                             # pequeno faz o cliente que não lê travar o
                             # envio em ~1 s (e cair pelo send_timeout/fila),
                             # em vez de absorver minutos de estados no
                             # buffer padrão do sistema operacional.

# Dificuldades aceitas (com/sem acento e em inglês), normalizadas.
_DIFFICULTIES = {
    "facil": "facil",
    "fácil": "facil",
    "easy": "facil",
    "normal": "normal",
    "medio": "normal",
    "médio": "normal",
    "medium": "normal",
    "dificil": "dificil",
    "difícil": "dificil",
    "hard": "dificil",
}

_NEUTRAL_INPUT = {
    "steer": 0.0,
    "accelerate": False,
    "brake": False,
    "use_item": False,
    "drift": False,
}


def _finite_positive(raw: object, cap: float | None = None,
                     floor: float | None = None) -> float | None:
    """Float finito > 0 (com piso/teto); inf/NaN/lixo viram None.

    Sem isto, ``reconnect_grace=inf`` passava no ``> 0``, ia para o
    JSON como ``Infinity`` (inválido) e virava Timer/orçamento
    infinito dos dois lados. Inteiro gigante (``10**400``) também
    não pode estourar o ``float()``: com teto, vira o teto.
    """
    if isinstance(raw, bool):
        return None
    try:
        value = float(raw)  # type: ignore[arg-type]
    except OverflowError:
        return cap if (cap is not None and isinstance(raw, int)
                       and raw > 0) else None
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    if cap is not None:
        value = min(value, cap)
    if floor is not None:
        value = max(value, floor)
    return value


def _clean_count(raw: object, default: int, cap: int) -> int:
    """Contagem de configuração limitada a [1, cap].

    ``max_connections=10**18`` estourava OverflowError no
    ``listen()`` e ``float('inf')`` no ``int()``; lixo vira o
    padrão. Zero/negativo também é lixo de configuração (rodada
    6): vira o padrão, não 1 -- ``max_connections=0`` não é um
    pedido de servidor de uma conexão só. Nunca levanta.
    """
    if isinstance(raw, bool):
        return default
    if isinstance(raw, int):
        return min(raw, cap) if raw > 0 else default
    if isinstance(raw, float) and math.isfinite(raw):
        value = int(raw)
        return min(value, cap) if value > 0 else default
    return default


def _clean_idle_timeout(raw: object) -> float | None:
    """``idle_timeout`` limpo: só ``None``/0 desligam de propósito.

    Negativo/bool/NaN/inf/lixo desligavam o idle fora de sala em
    silêncio (rodada 6): viram o padrão. Valor positivo válido
    mantém piso/teto do envelope.
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        return DEFAULT_IDLE_TIMEOUT
    if isinstance(raw, (int, float)) and raw == 0:
        return None
    return _finite_positive(
        raw, cap=MAX_IDLE_TIMEOUT,
        floor=MIN_IDLE_TIMEOUT) or DEFAULT_IDLE_TIMEOUT


def _clean_port(raw: object) -> int:
    """Porta válida (0 = efêmera, p/ testes) ou ValueError limpo.

    Conversão exata ou rejeição (rodada 6): ``Fraction(17531, 2)``
    e ``Decimal("8765.5")`` truncavam em silêncio no ``int()`` e
    o servidor ouvia noutra porta sem avisar ninguém.
    """
    if isinstance(raw, bool):
        raise ValueError(f"porta inválida: {raw!r}")
    if isinstance(raw, fractions.Fraction):
        if raw.denominator != 1:
            raise ValueError(f"porta inválida: {raw!r}")
        port = raw.numerator
    elif isinstance(raw, decimal.Decimal):
        if not raw.is_finite() or raw != raw.to_integral_value():
            raise ValueError(f"porta inválida: {raw!r}")
        port = int(raw)
    elif isinstance(raw, float):
        if not raw.is_integer():  # NaN/inf também caem aqui.
            raise ValueError(f"porta inválida: {raw!r}")
        port = int(raw)
    elif isinstance(raw, int):
        port = raw
    elif isinstance(raw, str):
        try:
            port = int(raw.strip(), 10)
        except ValueError:
            raise ValueError(f"porta inválida: {raw!r}") from None
    else:
        raise ValueError(f"porta inválida: {raw!r}")
    if not 0 <= port <= 65535:
        raise ValueError(
            f"porta fora do intervalo válido (0 a 65535): {raw!r}")
    return port


def _clean_resume_id(raw: object) -> str | None:
    """``resume_id`` do episódio de reconexão (nonce do cliente)."""
    if isinstance(raw, str) and 0 < len(raw) <= 64:
        return raw
    return None


def _token_match(player: "_Client", digest: str,
                 resume_id: str | None) -> str | None:
    """``"current"``/``"prev"`` se o token prova posse da vaga.

    O token anterior só vale junto do ``resume_id`` do episódio que
    o rodou e dentro da janela: é a retentativa idempotente de um
    ``resumed`` perdido, não um segundo token permanente.
    """
    if player.resume_token_hash is not None and hmac.compare_digest(
            digest, player.resume_token_hash):
        return "current"
    if (resume_id is not None
            and player.prev_resume_id is not None
            and hmac.compare_digest(resume_id, player.prev_resume_id)
            and player.prev_resume_token_hash is not None
            and hmac.compare_digest(digest,
                                    player.prev_resume_token_hash)
            and time.monotonic() < player.prev_resume_until):
        return "prev"
    return None


def _clean_proof_commit(raw: object) -> str | None:
    """Compromisso da prova de episódio: sha256 hex do segredo."""
    if (isinstance(raw, str) and len(raw) == 64
            and all(c in "0123456789abcdef" for c in raw)):
        return raw
    return None


def _proof_reveal_ok(player: "_Client", message: dict) -> bool:
    """True se a revelação confere com o compromisso guardado.

    Prova de episódio de uso único (rodada 4): o cliente guarda um
    segredo-mestre do episódio e revela ``secret_i`` (derivado por
    HMAC) só na retentativa com o token anterior; o servidor guarda
    apenas ``sha256(secret_i)``. Capturar o token anterior +
    resume_id não basta para takeover/abandono, e uma revelação
    capturada já foi consumida (o próximo índice é outro segredo).
    Sem compromisso guardado é cliente antigo (legado): aceito só
    dentro da janela curta LEGACY_PREV_TOKEN_WINDOW. Cadeia
    esgotada (re-commit da revelação consumida, rodada 6) nunca
    prova: uso único é imposto, replay não abandona nem retoma.
    """
    if player.prev_resume_proof_spent:
        return False
    commit = player.prev_resume_proof_commit
    if commit is None:
        return True
    reveal = message.get("resume_proof_reveal")
    if not isinstance(reveal, str) or not 0 < len(reveal) <= 128:
        return False
    digest = hashlib.sha256(reveal.encode("utf-8")).hexdigest()
    return hmac.compare_digest(digest, commit)


def _clean_name(raw: object) -> str:
    """Nome de jogador seguro: texto, sem controles, com tamanho limitado."""
    if not isinstance(raw, str):
        return "Jogador"
    name = "".join(ch for ch in raw if ch.isprintable()).strip()
    name = " ".join(name.split())[:MAX_NAME_LEN].strip()
    return name or "Jogador"


MAX_ROOM_NAME_LEN = 40


def _clean_room_name(raw: object, host_name: str) -> str:
    """Nome público da sala: texto limpo/limitado ou padrão pelo admin."""
    if isinstance(raw, str):
        cleaned = " ".join(raw.split())
        cleaned = "".join(ch for ch in cleaned if ch.isprintable())
        cleaned = cleaned.strip()[:MAX_ROOM_NAME_LEN].strip()
        if cleaned:
            return cleaned
    return f"Sala de {host_name}"[:MAX_ROOM_NAME_LEN]


_TRUE_WORDS = {"true", "sim", "yes", "on", "1", "private", "privada",
               "privado"}
_FALSE_WORDS = {"false", "nao", "não", "no", "off", "0", "public",
                "publica", "pública", "publico", "público"}


def _parse_bool(raw: object) -> bool | None:
    """Booleano reconhecido ou ``None`` se ambíguo/ilegível.

    Aceita bool, 0/1 e palavras usuais ("true"/"sim"/"false"/"não").
    Qualquer outra coisa é ``None`` para o chamador decidir — em campo
    de privacidade isso é erro e nenhuma sala é criada (fail-closed),
    nunca "não entendi, então é pública" (fail-open).
    """
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, int):
        return True if raw == 1 else False if raw == 0 else None
    if isinstance(raw, str):
        word = raw.strip().lower()
        if word in _TRUE_WORDS:
            return True
        if word in _FALSE_WORDS:
            return False
    return None


def _clean_bool(raw: object) -> bool:
    """Booleano p/ input de corrida: ilegível vira ``False`` (neutro)."""
    return _parse_bool(raw) is True


def _parse_private(message: dict) -> bool | None:
    """Privacidade pedida na criação: ``True``/``False``/``None``=erro.

    Reconhece ``private``/``is_private``, ``visibility``
    ("private"/"public") e ``public`` (invertido). Campo presente mas
    ilegível, ou campos conflitantes, devolvem ``None``: o servidor
    recusa a criação em vez de publicar uma sala que o jogador
    acreditava privada.
    """
    votes: list[bool] = []
    for key in ("private", "is_private"):
        if key in message:
            parsed = _parse_bool(message.get(key))
            if parsed is None:
                return None
            votes.append(parsed)
    if "public" in message:
        parsed = _parse_bool(message.get("public"))
        if parsed is None:
            return None
        votes.append(not parsed)
    if "visibility" in message:
        raw = message.get("visibility")
        parsed = _parse_bool(raw) if isinstance(raw, str) else None
        if parsed is None:
            return None
        votes.append(parsed)
    if not votes:
        return False
    if any(vote != votes[0] for vote in votes):
        return None
    return votes[0]


def _positive_int(raw: object, default: int,
                  allow_none: bool = False,
                  cap: int = MAX_CONNECTIONS_CAP) -> int | None:
    """Contagem de configuração com envelope (mesclagem rodada 6).

    ``None`` desliga o limite só com ``allow_none``; zero/negativo
    e lixo viram o padrão (não 1) e valor gigante é limitado ao
    teto -- mesma higiene de :func:`_clean_count` p/ os tetos por
    IP do servidor multiplayer.
    """
    if raw is None:
        return None if allow_none else default
    return _clean_count(raw, default, cap)


def _clean_steer(raw: object) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0.0
    value = float(raw)
    if not math.isfinite(value):  # NaN / infinito viram neutro.
        return 0.0
    return max(-1.0, min(1.0, value))


def _jsonable(value: object) -> object:
    """Versão serializável de ``value`` (só usada se o dumps direto falhar)."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _dumps(message: object) -> bytes:
    """Serializa uma mensagem (JSON + newline) uma única vez.

    Caminho rápido: ``json.dumps`` direto. Se a corrida devolver algo não
    serializável, sanitiza com :func:`_jsonable` e tenta de novo — sem
    pagar um dumps de teste a cada mensagem do broadcast.
    """
    try:
        text = json.dumps(message, ensure_ascii=False)
    except (TypeError, ValueError):
        text = json.dumps(_jsonable(message), ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def _version_ok(raw: object) -> bool:
    """``True`` se ``raw`` é exatamente a versão atual do protocolo."""
    return (isinstance(raw, int) and not isinstance(raw, bool)
            and raw == PROTOCOL_VERSION)


def _peer_window_closed(sock: socket.socket) -> bool:
    """``True`` se o cliente parou de ler e a janela TCP dele fechou.

    Só no Linux (``TCP_INFO``): janela de recepção zerada com dados
    ainda não enviados significa que o buffer do cliente encheu — ele
    está vários segundos atrasado nos estados e não vai se recuperar
    em tempo útil. Detectar isso corta o cliente lento na hora, sem
    esperar o ``send_timeout`` do envio bloqueado. Em outras
    plataformas devolve ``False`` e valem a fila limitada e o timeout.
    """
    tcp_info = getattr(socket, "TCP_INFO", None)
    if tcp_info is None:
        return False
    try:
        data = sock.getsockopt(socket.IPPROTO_TCP, tcp_info, 256)
    except OSError:
        return False
    if len(data) < 232:  # struct tcp_info antiga/curta demais
        return False
    # Offsets estáveis do struct tcp_info do kernel (só cresce no fim):
    # tcpi_notsent_bytes em 144, tcpi_snd_wnd em 228.
    notsent = int.from_bytes(data[144:148], "little")
    snd_wnd = int.from_bytes(data[228:232], "little")
    return snd_wnd == 0 and notsent > 0


def _peer_silent(sock: socket.socket) -> bool:
    """``True`` se o par parou de confirmar (ACK) dados enviados.

    Distingue half-open/morto (rede caiu, sem RST: nada é confirmado)
    de leitor lento (kernel do par confirma tudo, só a janela fecha).
    O primeiro merece graça de reconexão; o segundo é corte sem graça.
    Só no Linux (``TCP_INFO``); fora dele devolve ``False`` e vale o
    comportamento anterior (timeout de envio = corte).
    """
    tcp_info = getattr(socket, "TCP_INFO", None)
    if tcp_info is None:
        return False
    try:
        data = sock.getsockopt(socket.IPPROTO_TCP, tcp_info, 256)
    except OSError:
        return False
    if len(data) < 60:
        return False
    # tcpi_unacked em 24, tcpi_last_ack_recv (ms) em 56.
    unacked = int.from_bytes(data[24:28], "little")
    last_ack_recv = int.from_bytes(data[56:60], "little")
    return unacked > 0 and last_ack_recv > 1500


def _enable_keepalive(sock: socket.socket) -> None:
    """TCP keepalive: par que some sem FIN/RST é percebido pelo SO
    em ~20 s (lobby inclusive), em vez de segurar vaga/anfitrião
    até o idle_timeout. Nunca fatal."""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except OSError:
        return
    for name, value in (("TCP_KEEPIDLE", 10), ("TCP_KEEPINTVL", 3),
                        ("TCP_KEEPCNT", 3)):
        opt = getattr(socket, name, None)
        if opt is None:
            continue
        try:
            sock.setsockopt(socket.IPPROTO_TCP, opt, value)
        except OSError:
            pass


def _version_error(raw: object) -> str:
    return (f"Versão do protocolo incompatível: este servidor usa a "
            f"versão {PROTOCOL_VERSION} e o cliente informou {raw!r}. "
            "Atualize o jogo (ou o servidor) para a mesma versão e "
            "tente de novo.")


class _Client:
    """Uma conexão TCP de um jogador (pode estar fora de qualquer sala).

    O envio passa por uma fila limitada drenada por uma thread própria:
    :meth:`send` só enfileira e volta na hora, então um cliente lento ou
    travado nunca bloqueia o broadcast/tick da sala. Se a fila encher ou o
    envio estourar ``send_timeout``, o cliente é desconectado.
    """

    __slots__ = ("sock", "addr", "player_id", "name", "room", "ready",
                 "vehicle",
                 "role", "spectating_id", "_last_list_at",
                 "input", "alive", "protocol_version", "last_seen",
                 "last_input_at", "msg_times", "join_failures",
                 "flush_closing", "_outbox", "_out_cond", "_closed",
                 "_sender_thread", "_last_rate_error_at",
                 "_closed_window_ticks", "connected", "resume_token_hash",
                 "prev_resume_token_hash", "prev_resume_id",
                 "prev_resume_until", "prev_resume_proof_commit",
                 "prev_resume_proof_index", "prev_resume_proof_spent",
                 "last_duplicate_resume_at", "last_challenge_at",
                 "_challenge_lock", "_challenge_timer",
                 "_pending_challenge",
                 "last_input_seq", "input_times", "offline_since",
                 "resume_timer", "cut_by_server", "wants_player",
                 "counted_ip", "_action_times", "room_entry_times")

    def __init__(self, sock: socket.socket, addr,
                 send_timeout: float = DEFAULT_SEND_TIMEOUT) -> None:
        self.sock = sock
        self.addr = addr
        self.player_id: str | None = None
        self.name = "Jogador"
        self.room: _Room | None = None
        self.ready = False
        # Veículo escolhido (Etapa 5D); cliente antigo = carro.
        self.vehicle = "carro"
        # Papel na sala: "player" (joga), "spectator" (só assiste) ou
        # None fora de sala. Espectador nunca entra na simulação, não
        # marca ready, não inicia e o input dele é ignorado.
        self.role: str | None = None
        # Piloto que o espectador está assistindo (player_id) ou None.
        self.spectating_id: str | None = None
        self._last_list_at = 0.0  # anti-spam de list_rooms
        self.input = dict(_NEUTRAL_INPUT)
        self.alive = True
        self.protocol_version: int | None = None  # None = cliente antigo.
        now = time.monotonic()
        self.last_seen = now       # última mensagem/chunk recebido.
        self.last_input_at = now   # último input recebido.
        self.msg_times: deque[float] = deque()       # p/ limite de taxa.
        self.join_failures: deque[float] = deque()   # p/ limite de join.
        self.flush_closing = False  # fechar depois de enviar o erro final.
        self._outbox: deque[bytes | None] = deque()
        self._out_cond = threading.Condition()
        self._closed = False
        self._last_rate_error_at = 0.0
        self._closed_window_ticks = 0  # ticks seguidos com janela fechada
        self.connected = True       # False = caiu, vaga em período de graça
        self.resume_token_hash: str | None = None  # só o hash do token
        # Retomada idempotente: hash do token ANTERIOR + resume_id do
        # episódio que o rodou. Se o ``resumed`` se perder/atrasar, a
        # retentativa com o token antigo + mesmo resume_id retoma de
        # novo recebendo o MESMO token já emitido (derivado, sem
        # rodar de novo); token antigo sozinho (replay) é recusado e
        # duplicado com a sessão viva não derruba a sessão.
        self.prev_resume_token_hash: str | None = None
        self.prev_resume_id: str | None = None
        self.prev_resume_until: float = 0.0
        # Compromisso da prova de episódio (sha256 do próximo
        # segredo a revelar) + índice esperado. Ver _proof_reveal_ok.
        self.prev_resume_proof_commit: str | None = None
        self.prev_resume_proof_index: int = 0
        # True quando a revelação consumida foi re-comprometida
        # (commit == sha256(reveal) que acabou de ser usada): a
        # cadeia esgota e nenhuma revelação prova mais o token
        # anterior (rodada 6; ver _consume_proof_locked).
        self.prev_resume_proof_spent: bool = False
        self.last_duplicate_resume_at: float = 0.0
        # Throttle/coalescência do resume_challenge NESTA conexão
        # (rodada 6): repetidos dentro da janela viram uma única
        # resposta atrasada; ver _send_resume_challenge.
        self.last_challenge_at: float = 0.0
        self._challenge_lock = threading.Lock()
        self._challenge_timer: threading.Timer | None = None
        self._pending_challenge: dict | None = None
        self.last_input_seq: int | None = None     # anti-replay de input
        self.input_times: deque[float] = deque()   # limite de inputs/s
        self.offline_since: float | None = None
        self.resume_timer: threading.Timer | None = None
        self.cut_by_server = False  # lento demais: sem graça de retomada
        # Espectador na fila de promoção (entrou assistindo porque a
        # corrida já rolava ou os jogadores estavam lotados, e quer
        # jogar quando abrir vaga). Espectador voluntário
        # (role:"spectator" explícito) fica False: assiste e NÃO é
        # promovido sem pedir. Só quem está online é promovido;
        # offline em graça é pulado (quem está online atrás passa).
        self.wants_player = False
        self.counted_ip: str | None = None  # IP contado no teto por IP
        self._action_times: dict[str, deque[float]] = {}
        # Entradas bem-sucedidas em sala (create/join) na janela:
        # teto anti-churn por conexão (ver ROOM_ENTRY_*).
        self.room_entry_times: deque[float] = deque()
        try:
            # Vale para recv (acorda p/ checar ociosidade) e sendall
            # (cliente que não lê é cortado em vez de travar a sala).
            sock.settimeout(max(0.1, float(send_timeout)))
        except (OSError, ValueError, OverflowError):
            pass
        try:
            # Buffer de envio pequeno de propósito: com o buffer padrão
            # (megabytes), um cliente que para de ler absorve ~1 minuto
            # de estados no kernel antes de o sendall travar e o
            # send_timeout cortar a conexão. Com 16 KiB ele trava em
            # cerca de 1 s de estados e é desconectado logo em seguida
            # (timeout de envio ou fila de saída cheia). Para quem lê
            # normalmente, 16 KiB sobra: são ~1-2 KiB a 20 Hz.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                            SEND_BUFFER_BYTES)
        except OSError:
            pass
        self._sender_thread = threading.Thread(
            target=self._sender_loop, name=f"kart-send-{addr}", daemon=True)
        self._sender_thread.start()

    # -- envio -------------------------------------------------------------

    def send(self, message: dict) -> bool:
        """Enfileira a mensagem para envio; nunca bloqueia quem chama."""
        return self.send_bytes(_dumps(message))

    def send_bytes(self, data: bytes) -> bool:
        """Enfileira bytes já serializados (broadcast serializa 1 vez só).

        Nunca bloqueia quem chama: se a fila encher, o cliente é lento
        demais e é desconectado, sem travar a sala.
        """
        drop = False
        with self._out_cond:
            if self._closed or self.flush_closing or not self.alive:
                return False
            if len(self._outbox) >= MAX_OUTBOX_MESSAGES:
                # Cliente lento demais: corta ele, não a sala inteira.
                # Sem graça se ele confirma mas não lê (janela
                # fechada); se parou de confirmar (half-open/rede
                # caiu), é queda e a vaga entra na graça de retomada.
                self.cut_by_server = not _peer_silent(self.sock)
                self._closed = True
                self.alive = False
                self._out_cond.notify_all()
                drop = True
            else:
                self._outbox.append(data)
                self._out_cond.notify()
                return True
        if drop:
            log.info("Cliente %s desconectado: lento demais para receber.",
                     self.addr)
            self._shutdown_socket()
        return False

    def send_error(self, text: str, code: str | None = None,
                   retry_after_seconds: float | None = None) -> bool:
        message = {"type": "error", "message": text}
        if code:
            # Código estável p/ o cliente decidir sem depender do
            # texto (ex.: parar de tentar retomar vs. aguardar).
            message["code"] = code
        if retry_after_seconds is not None:
            # Espera p/ o cliente agendar a retentativa sem adivinhar
            # do texto falável (que também diz os segundos).
            message["retry_after_seconds"] = retry_after_seconds
        return self.send(message)

    def send_and_close(self, message: dict) -> bool:
        """Envia uma última mensagem (ex.: erro de versão) e fecha depois.

        A thread de envio fecha o socket ao esvaziar a fila, então o erro
        chega ao cliente antes da desconexão.
        """
        data = _dumps(message)
        with self._out_cond:
            if self._closed:
                return False
            if len(self._outbox) >= MAX_OUTBOX_MESSAGES:
                self._closed = True
                self.alive = False
                self._out_cond.notify_all()
                drop = True
            else:
                self._outbox.append(data)
                self._outbox.append(None)  # sentinela: fechar após enviar.
                self.flush_closing = True
                self._out_cond.notify()
                return True
        if drop:
            self._shutdown_socket()
        return False

    def _sender_loop(self) -> None:
        try:
            while True:
                with self._out_cond:
                    while not self._outbox and not self._closed:
                        self._out_cond.wait()
                    if self._closed:
                        return
                    item = self._outbox.popleft()
                if item is None:  # fim do send_and_close
                    return
                try:
                    self.sock.sendall(item)
                except (socket.timeout, TimeoutError):
                    # Timeout de envio: leitor lento (confirma, janela
                    # fechada; caminho do Windows sem TCP_INFO) é
                    # corte sem graça. Par que parou de confirmar é
                    # half-open/queda de rede: graça de retomada,
                    # senão a reconexão do cliente encontra a vaga
                    # já removida e o disconnected vira definitivo.
                    self.cut_by_server = not _peer_silent(self.sock)
                    return
                except OSError:
                    return  # queda: corta só este cliente.
        finally:
            with self._out_cond:
                self._closed = True
                self.alive = False
                self._out_cond.notify_all()
            self._shutdown_socket()  # acorda a thread de leitura.

    def _shutdown_socket(self) -> None:
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def close(self, force: bool = False) -> None:
        """Fecha a conexão. Sem ``force``, respeita um erro final pendente
        de envio (``send_and_close``); com ``force``, fecha já."""
        with self._out_cond:
            if self.flush_closing and not force:
                self._out_cond.notify_all()
                return  # a thread de envio fecha após entregar o erro.
            self._closed = True
            self.alive = False
            self._out_cond.notify_all()
        self._shutdown_socket()


class _Room:
    """Sala de espera/corrida. ``lock`` protege todos os campos mutáveis."""

    __slots__ = ("code", "name", "private", "track_index", "track_name",
                 "difficulty", "laps", "state", "players", "spectators",
                 "host_id", "race", "lock", "tick_thread", "closed",
                 "created_at", "finish_times", "finish_deadline", "dnf_ids",
                 "finished_entries", "dnf_entries", "snapshot_seq",
                 "last_results", "last_snapshot", "last_dnf",
                 "creator_ip", "creator_id", "last_activity_at",
                 "idle_timer", "race_started_at", "race_generation",
                 "last_room_broadcast_at", "room_broadcast_timer",
                 "reserved")

    def __init__(self, code: str, track_index: int, difficulty: str,
                 laps: int, name: str = "", private: bool = False,
                 track_name: str = "", creator_ip: str = "") -> None:
        self.code = code
        self.name = name
        self.private = bool(private)
        self.track_index = track_index
        self.track_name = track_name
        self.difficulty = difficulty
        self.laps = laps
        self.state = "lobby"  # lobby -> racing -> finished (-> racing...)
        self.players: list[_Client] = []      # ordem de entrada
        self.spectators: list[_Client] = []   # ordem de entrada
        self.host_id: str | None = None       # admin/dono da sala
        self.race: OnlineRace | None = None
        self.lock = threading.Lock()
        self.tick_thread: threading.Thread | None = None
        self.closed = False
        # True só entre a reserva atômica da criação (já em _rooms,
        # ainda closed p/ lista/join não verem sala vazia) e o
        # criador entrar: sala reservada CONTA na cota por IP, senão
        # creates concorrentes do mesmo IP furavam o teto enquanto
        # as reservas ainda estavam "closed". Sala fechada de
        # verdade (morta) não é reservada e não conta.
        self.reserved = False
        self.created_at = time.time()
        # player_id -> tempo de chegada (o snapshot não traz esse dado).
        self.finish_times: dict[str, float] = {}
        # Prazo (monotonic) p/ os restantes terminarem após o 1º chegar.
        self.finish_deadline: float | None = None
        self.dnf_ids: set[str] = set()  # quem foi cortado pelo prazo.
        # player_id -> resultado de quem já terminou. Guardado à parte
        # para quem termina e desconecta continuar nos resultados (e o
        # prazo dos demais continuar valendo sem ele na corrida).
        self.finished_entries: dict[str, dict] = {}
        # player_id -> resultado DNF de quem saiu/caiu sem terminar
        # durante a corrida (graça expirada, leave, corte por
        # lentidão): sem isto ele sumia dos resultados finais.
        self.dnf_entries: dict[str, dict] = {}
        self.snapshot_seq = 0  # sequência dos snapshots (latência/ordem)
        # Resultado da última corrida encerrada, guardado para quem
        # estava offline em graça quando ela terminou retomar e
        # receber race_finished (antes: resumed sem snapshot nem
        # resultados e o jogo ficava preso na corrida encerrada).
        self.last_results: list[dict] | None = None
        self.last_snapshot: dict | None = None
        self.last_dnf: list[str] = []
        # Teto de salas por IP (não exposto): a sala conta contra o
        # IP do responsável atual (creator_id). Quem cria é o
        # responsável enquanto estiver na sala; se sair/expirar, a
        # responsabilidade passa p/ o admin atual (ou participante
        # mais antigo que ficou) -- o criador não fica punido por
        # uma sala que não é mais dele, e quem ficou com a sala
        # (mesmo IP ou não) é quem passa a contar no teto.
        self.creator_ip = creator_ip
        self.creator_id: str | None = None
        self.last_activity_at = time.monotonic()  # TTL de sala ociosa
        self.idle_timer: threading.Timer | None = None
        self.race_started_at: float | None = None  # teto de duração
        # Geração da corrida: tick de uma corrida abandonada não
        # pode acordar e simular a corrida seguinte da mesma sala
        # (duplicaria a taxa de tick/broadcast).
        self.race_generation = 0
        # Coalescência de room_update (anti-amplificação por churn).
        self.last_room_broadcast_at = 0.0
        self.room_broadcast_timer: threading.Timer | None = None

    def participants(self) -> list[_Client]:
        """Jogadores + espectadores (chamar com ``lock`` adquirido)."""
        return [*self.players, *self.spectators]

    def queued_spectators(self) -> list[_Client]:
        """Fila de promoção, em ordem de entrada (com ``lock``)."""
        return [s for s in self.spectators if s.wants_player]

    def queue_position(self, client: _Client) -> int | None:
        """Posição 1-based HONESTA na fila, ou None fora dela.

        Só conta quem está ONLINE à frente: espectador offline em
        graça é pulado na promoção, então dizer "posição 2" p/ quem
        na prática é o próximo a promover (atrás só de offline) é
        posição falada errada. Se o offline retomar antes da vaga,
        ele volta a contar (senioridade de entrada) e as posições
        seguintes sobem no próximo aviso. ``queue_count`` continua
        contando a fila inteira.
        """
        if not client.wants_player:
            return None
        position = 1
        for spectator in self.spectators:
            if spectator is client:
                return position
            if (spectator.wants_player and spectator.connected
                    and spectator.alive and not spectator._closed):
                position += 1
        return None

    def joinable_as(self) -> str | None:
        """Papel de quem entrar agora, ou None se não couber.

        Corrida em andamento: espectador (na fila de promoção).
        Espera/revanche com vaga de jogador livre E sem espectador
        online na fila à frente: jogador. Jogadores lotados (ou fila
        online esperando a vaga): espectador na fila, se houver lugar
        de espectador — ninguém fura a fila entrando direto.
        Espectador offline em graça não segura vaga de quem está
        online: ele é pulado na promoção e não bloqueia a entrada.
        """
        if self.closed:
            return None
        if self.state == "racing":
            return ("spectator" if len(self.spectators) < MAX_SPECTATORS
                    else None)
        online_queued = sum(
            1 for s in self.spectators
            if s.wants_player and s.connected and s.alive)
        if len(self.players) + online_queued < MAX_PLAYERS:
            return "player"
        return ("spectator" if len(self.spectators) < MAX_SPECTATORS
                else None)

    def info(self) -> dict:
        """Dicionário público da sala (chamar com ``lock`` adquirido)."""
        host = next((p for p in self.players
                     if p.player_id == self.host_id), None)
        joinable = self.joinable_as()
        return {
            "code": self.code,
            "name": self.name,
            "private": self.private,
            "track_index": self.track_index,
            "track_name": self.track_name,
            "difficulty": self.difficulty,
            "laps": self.laps,
            "state": self.state,
            "status": self.state,
            "host_id": self.host_id,
            "admin_id": self.host_id,
            "host_name": host.name if host else None,
            "admin_name": host.name if host else None,
            "admin_connected": bool(host and host.connected
                                    and host.alive),
            "player_count": len(self.players),
            "max_players": MAX_PLAYERS,
            "spectator_count": len(self.spectators),
            "max_spectators": MAX_SPECTATORS,
            "queue_count": len(self.queued_spectators()),
            "joinable_as": joinable,
            "can_join": joinable is not None,
            "players": [
                {
                    "id": p.player_id,
                    "name": p.name,
                    "role": "player",
                    "ready": p.ready,
                    "vehicle": getattr(p, "vehicle", "carro"),
                    "connected": p.connected,
                    "is_host": p.player_id == self.host_id,
                    "is_admin": p.player_id == self.host_id,
                }
                for p in self.players
            ],
            "spectators": [
                {
                    "id": p.player_id,
                    "name": p.name,
                    "role": "spectator",
                    "vehicle": getattr(p, "vehicle", "carro"),
                    "connected": p.connected,
                    "spectating_id": p.spectating_id,
                    "wants_player": p.wants_player,
                    "queue_position": self.queue_position(p),
                }
                for p in self.spectators
            ],
        }

    def summary(self) -> dict:
        """Resumo p/ ``list_rooms`` (chamar com ``lock`` adquirido).

        Inclui ``label`` pronto para leitura em voz alta pelo cliente
        futuro (Prism/leitor de tela): estado, pista, voltas, lotação
        e o que acontece ao entrar, sem o jogador precisar ver a tela
        nem digitar código.
        """
        info = self.info()
        state_text = {
            "lobby": "aguardando o admin iniciar",
            "racing": "corrida em andamento, entra como espectador",
            "finished": "corrida encerrada, aguardando revanche no lobby",
        }.get(self.state, self.state)
        track = self.track_name or f"pista {self.track_index + 1}"
        label = (
            f"{self.name}, {state_text}. Pista {track}, "
            f"{self.laps} {'volta' if self.laps == 1 else 'voltas'}. "
            f"{len(self.players)} de {MAX_PLAYERS} jogadores"
        )
        if self.spectators:
            label += f", {len(self.spectators)} assistindo"
        queue = len(self.queued_spectators())
        if queue:
            label += (f", {queue} na fila para jogar"
                      if queue > 1 else ", 1 na fila para jogar")
        label += "."
        if info["joinable_as"] is None:
            label += " Sala cheia."
        elif (self.state != "racing"
                and info["joinable_as"] == "spectator"):
            label += (" Jogadores lotados: você entra assistindo, "
                      "na fila para jogar quando abrir vaga.")
        if self.host_id is not None and not info["admin_connected"]:
            label += " Admin reconectando."
        info["label"] = label
        info["announcement"] = label
        info["created_at"] = round(self.created_at, 3)
        return info


class KartServer:
    """Servidor TCP (IPv4) de salas/corridas. ``start()`` não bloqueia.

    Exemplo (testes podem usar ``port=0`` e ler a porta real em ``.port``)::

        server = KartServer(host="127.0.0.1", port=0)
        server.start()
        print(server.host, server.port)
        ...
        server.stop()

    Limites e prazos (palavras-chave, todos opcionais): ``dnf_timeout``
    (segundos após o primeiro terminar até encerrar com DNF dos restantes;
    ``None``/0 desliga), ``input_timeout`` (segundos sem input novo até o
    comando virar neutro), ``idle_timeout`` (segundos sem nenhuma mensagem
    até desconectar; ``None``/0 desliga fora de sala -- em sala o
    watchdog de silêncio de 30 s/15 s garante a detecção da queda),
    ``send_timeout`` (segundos para
    enviar a um cliente antes de cortá-lo), ``max_connections``,
    ``max_connections_per_ip``/``max_rooms_per_ip`` (um IP não ocupa o
    servidor inteiro; ``None`` desliga), ``max_rooms``,
    ``room_idle_timeout`` (TTL de sala sem atividade no lobby/finished;
    ``None``/0 desliga), ``race_timeout`` (duração máxima da corrida;
    ``None``/0 desliga), ``max_messages_per_second`` (por conexão),
    ``join_failure_limit``/``join_ip_failure_limit`` (tentativas de entrar
    com código errado por conexão/IP) e ``join_failure_window`` (janela,
    em segundos, dessas tentativas; estourado o limite, é preciso esperar
    a janela passar). Toda a configuração numérica tem envelope:
    valor fora dele é limitado na construção (``send_timeout`` até
    30 s, ``max_connections``/``max_rooms`` até 1024,
    ``idle_timeout`` com piso de 10 s -- acima do ping de
    manutenção de ~4 s -- e teto de 3600 s, graça até 80 s etc.) e
    porta fora de 0–65535 é rejeitada com ``ValueError`` limpo:
    configuração extrema nunca derruba o accept em silêncio.
    """

    def __init__(self, host: str = DEFAULT_HOST,
                 port: int = DEFAULT_PORT, *,
                 dnf_timeout: float | None = DEFAULT_DNF_TIMEOUT,
                 input_timeout: float | None = DEFAULT_INPUT_TIMEOUT,
                 idle_timeout: float | None = DEFAULT_IDLE_TIMEOUT,
                 send_timeout: float = DEFAULT_SEND_TIMEOUT,
                 max_connections: int = MAX_CONNECTIONS,
                 max_connections_per_ip: int | None = (
                     MAX_CONNECTIONS_PER_IP),
                 max_rooms: int = MAX_ROOMS,
                 max_rooms_per_ip: int | None = MAX_ROOMS_PER_IP,
                 room_idle_timeout: float | None = (
                     DEFAULT_ROOM_IDLE_TIMEOUT),
                 race_timeout: float | None = DEFAULT_RACE_TIMEOUT,
                 max_messages_per_second: int = MAX_MESSAGES_PER_SECOND,
                 join_failure_limit: int = JOIN_FAILURE_LIMIT,
                 join_ip_failure_limit: int = JOIN_IP_FAILURE_LIMIT,
                 join_failure_window: float | None = JOIN_FAILURE_WINDOW,
                 reconnect_grace: float | None = DEFAULT_RECONNECT_GRACE
                 ) -> None:
        self.host = host
        self.port = _clean_port(port)
        # Envelope de toda a configuração numérica (rodada 5):
        # prazos sempre finitos e limitados -- inf/NaN desligam o
        # prazo opcional (None) em vez de virar Timer/orçamento
        # infinito ou JSON inválido (``Infinity``) para o cliente,
        # e valor gigante é limitado ao teto em vez de estourar
        # OverflowError no settimeout/listen e matar o accept.
        self.dnf_timeout = _finite_positive(
            dnf_timeout, cap=MAX_DNF_TIMEOUT)
        self.input_timeout = _finite_positive(
            input_timeout, cap=MAX_INPUT_TIMEOUT)
        # Piso do idle: abaixo do ping de manutenção do NetClient
        # (~4 s de silêncio) ele derrubava cliente saudável em
        # ciclo; 0/None continua desligando fora de sala, mas
        # negativo/bool/NaN/lixo viram o padrão (rodada 6: antes
        # desligavam o idle em silêncio).
        self.idle_timeout = _clean_idle_timeout(idle_timeout)
        self.send_timeout = _finite_positive(
            send_timeout, cap=MAX_SEND_TIMEOUT, floor=0.1) \
            or DEFAULT_SEND_TIMEOUT
        self.max_connections = _clean_count(
            max_connections, MAX_CONNECTIONS, MAX_CONNECTIONS_CAP)
        # Tetos por IP do multiplayer (main), mesma higiene:
        # None desliga de propósito; 0/negativo/lixo vira padrão.
        self.max_connections_per_ip = _positive_int(
            max_connections_per_ip, MAX_CONNECTIONS_PER_IP,
            allow_none=True, cap=MAX_CONNECTIONS_CAP)
        self.max_rooms = _clean_count(
            max_rooms, MAX_ROOMS, MAX_ROOMS_CAP)
        self.max_rooms_per_ip = _positive_int(
            max_rooms_per_ip, MAX_ROOMS_PER_IP,
            allow_none=True, cap=MAX_ROOMS_CAP)
        self.room_idle_timeout = _finite_positive(
            room_idle_timeout, cap=MAX_ROOM_IDLE_TIMEOUT)
        self.race_timeout = _finite_positive(
            race_timeout, cap=MAX_RACE_TIMEOUT)
        self.max_messages_per_second = _clean_count(
            max_messages_per_second, MAX_MESSAGES_PER_SECOND,
            MAX_MESSAGES_PER_SECOND_CAP)
        self.join_failure_limit = _clean_count(
            join_failure_limit, JOIN_FAILURE_LIMIT,
            MAX_JOIN_FAILURE_LIMIT)
        self.join_ip_failure_limit = _clean_count(
            join_ip_failure_limit, JOIN_IP_FAILURE_LIMIT,
            MAX_JOIN_FAILURE_LIMIT)
        self.join_failure_window = _finite_positive(
            join_failure_window, cap=MAX_JOIN_FAILURE_WINDOW,
            floor=0.1) or JOIN_FAILURE_WINDOW
        self.reconnect_grace = _finite_positive(
            reconnect_grace, cap=MAX_RECONNECT_GRACE)
        self._listen_sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._lock = threading.Lock()  # protege _rooms/_clients/falhas IP
        self._rooms: dict[str, _Room] = {}
        self._clients: set[_Client] = set()
        self._connections_by_ip: dict[str, int] = {}
        self._join_failures_by_ip: dict[str, deque[float]] = {}
        # Entradas bem-sucedidas em sala por IP (anti-churn).
        self._room_entries_by_ip: dict[str, deque[float]] = {}
        # list_rooms aceitos por IP (janela deslizante, anti-
        # amplificação por reconexão/paralelismo do mesmo IP).
        self._list_rooms_by_ip: dict[str, deque[float]] = {}
        # Cache curto do room_list serializado (ver
        # ROOM_LIST_CACHE_TTL): (expira_em, geração, bytes).
        # Geração sobe a cada mudança de sala (broadcast), então
        # lista velha não sobrevive a criar/entrar/sair/ready.
        self._room_list_cache_lock = threading.Lock()
        self._room_list_cache: tuple[float, int, bytes] | None = None
        self._room_list_generation = 0
        # Vagas abandonadas de propósito (abandon_resume): hashes dos
        # tokens + prazo. Um resume em voo que chegue depois do
        # abandono não ressuscita a vaga liberada pelo close().
        self._abandoned: dict[tuple[str, str],
                              tuple[set[str], float]] = {}
        # Heap de expiração dos tombstones (rodada 5): a limpeza
        # olha só o topo vencido, sem varrer os 4096 sob o lock
        # global a cada resume/abandon (amplificação sob flood).
        self._abandoned_heap: list[tuple[float, int,
                                         tuple[str, str]]] = []
        self._abandoned_seq = 0
        # Serializa resume x abandon_resume POR VAGA (rodada 4):
        # antes um lock global fazia flood de duplicados de uma
        # vaga serializar a retomada de todas as outras. Agora cada
        # (sala, jogador) tem o seu lock, criado só após o token
        # conferir (tentativa inválida não cria lock nem bloqueia o
        # dono) e removido quando o último usuário sai. Quem chega
        # primeiro na vaga vence por inteiro: abandonou, o resume é
        # barrado pelo tombstone; retomou, o abandono acha a vaga
        # nova pelo token anterior+episódio+prova e libera ela.
        self._slot_locks: dict[tuple[str, str],
                               list] = {}  # chave -> [lock, refs]
        self._slot_locks_guard = threading.Lock()
        self._watchdog_thread: threading.Thread | None = None
        # Segredo p/ derivar o token de cada episódio de retomada:
        # duplicado do mesmo episódio (mesmo token apresentado +
        # mesmo resume_id) deriva o MESMO token emitido, então a
        # idempotência é real -- rodar a cada duplicado invalidava o
        # token que o cliente já guardava e matava a sessão.
        self._token_secret = secrets.token_bytes(32)
        self._rng = random.SystemRandom()

    @property
    def reconnect_window(self) -> float | None:
        """Janela total em que retomar ainda pode dar certo (s).

        A graça só começa quando o SERVIDOR percebe a queda, o que
        pode ser bem depois de o cliente perceber (silêncio de
        corrida/idle). O cliente usa esta janela (detecção + graça)
        como orçamento de retentativas; com graça+2 ele desistia
        antes de a graça do servidor sequer terminar.
        """
        if self.reconnect_grace is None:
            return None
        return min(self.reconnect_grace + self.detection_timeout,
                   MAX_RECONNECT_WINDOW)

    @property
    def detection_timeout(self) -> float:
        """Pior tempo p/ o servidor perceber uma queda em sala (s).

        O watchdog de silêncio em sala (30 s lobby/finished, 15 s
        corrida) vale mesmo com ``idle_timeout=None`` ou gigante:
        a detecção nunca passa de 30 s, então a janela informada
        ao cliente é sempre alcançável pelo orçamento dele.
        ``idle_timeout`` menor só encurta a detecção.
        """
        idle = self.idle_timeout or LOBBY_SILENCE_TIMEOUT
        return min(LOBBY_SILENCE_TIMEOUT, idle)

    # -- ciclo de vida -----------------------------------------------------

    @property
    def address(self) -> tuple[str, int]:
        """Endereço real (host, porta) após ``start()``."""
        return (self.host, self.port)

    @property
    def server_address(self) -> tuple[str, int]:
        return self.address

    def start(self) -> "KartServer":
        """Abre a porta e passa a aceitar conexões em thread própria."""
        if self._listen_sock is not None:
            return self
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(max(64, self.max_connections))
        sock.settimeout(0.5)  # para o accept perceber o stop()
        self._listen_sock = sock
        # Porta real (relevante quando port=0 nos testes).
        self.host, self.port = sock.getsockname()[:2]
        self._stopping.clear()
        self._accept_thread = threading.Thread(
            target=self._accept_loop, name="kart-accept", daemon=True)
        self._accept_thread.start()
        self._watchdog_thread = threading.Thread(
            target=self._silence_watchdog_loop, name="kart-watchdog",
            daemon=True)
        self._watchdog_thread.start()
        log.info("Servidor de kart ouvindo em %s:%s", self.host, self.port)
        return self

    def stop(self) -> None:
        """Encerra o servidor: fecha a porta, os clientes e os ticks."""
        if self._stopping.is_set():
            return  # já encerrado; stop() pode ser chamado mais de uma vez
        self._stopping.set()
        if self._listen_sock is not None:
            try:
                self._listen_sock.close()
            except OSError:
                pass
            self._listen_sock = None
        current = threading.current_thread()
        # Espera o accept sair ANTES do retrato de clientes: senão
        # uma conexão aceita no meio do stop escapava do fechamento
        # (ou entrava em _clients depois da limpeza).
        if (self._accept_thread is not None
                and self._accept_thread.ident is not None
                and self._accept_thread is not current):
            self._accept_thread.join(timeout=2.0)
        self._accept_thread = None
        if (self._watchdog_thread is not None
                and self._watchdog_thread.ident is not None
                and self._watchdog_thread is not current):
            self._watchdog_thread.join(timeout=1.0)
        self._watchdog_thread = None
        with self._lock:
            clients = list(self._clients)
            self._clients.clear()
            rooms = list(self._rooms.values())
            self._rooms.clear()
            self._join_failures_by_ip.clear()
            self._connections_by_ip.clear()
            self._room_entries_by_ip.clear()
            self._list_rooms_by_ip.clear()
            self._abandoned.clear()
            self._abandoned_heap.clear()
        self._invalidate_room_list_cache()
        for room in rooms:
            with room.lock:
                room.closed = True
                if room.idle_timer is not None:
                    room.idle_timer.cancel()
                    room.idle_timer = None
                if room.room_broadcast_timer is not None:
                    room.room_broadcast_timer.cancel()
                    room.room_broadcast_timer = None
                for player in room.participants():
                    if player.resume_timer is not None:
                        player.resume_timer.cancel()
                        player.resume_timer = None
        for client in clients:
            if isinstance(client, socket.socket):
                # Placeholder do accept (vaga reservada, _Client
                # ainda não criado): socket cru não tem
                # close(force=...) -- era o crash do stop().
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    client.close()
                except OSError:
                    pass
            else:
                client.close(force=True)
        for room in rooms:
            thread = room.tick_thread
            # tick_thread é atribuída antes dos broadcasts de
            # largada e só recebe start() depois deles: stop()
            # nessa janela encontrava thread criada e não
            # iniciada, e join() nela levanta RuntimeError
            # (CI Windows/Python 3.11, tearDown do multiplayer).
            # Sem ident, nunca começou: nada a esperar -- e se
            # o start() vier depois do stop, o _tick_loop sai
            # na primeira checagem de _stopping.
            if (thread is not None and thread.ident is not None
                    and thread is not current):
                thread.join(timeout=2.0)
        log.info("Servidor de kart encerrado.")

    def serve_forever(self) -> None:
        """Bloqueia até ``stop()`` ser chamado (ou Ctrl+C no chamador)."""
        if self._listen_sock is None:
            self.start()
        try:
            while not self._stopping.wait(0.5):
                pass
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def __enter__(self) -> "KartServer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- aceitação e leitura ----------------------------------------------

    @contextlib.contextmanager
    def _slot_lock(self, code: str, player_id: str):
        """Lock de resume/abandon de UMA vaga (ver __init__)."""
        key = (code, player_id)
        with self._slot_locks_guard:
            entry = self._slot_locks.get(key)
            if entry is None:
                entry = [threading.Lock(), 0]
                self._slot_locks[key] = entry
            entry[1] += 1
            lock = entry[0]
        lock.acquire()
        try:
            yield
        finally:
            lock.release()
            with self._slot_locks_guard:
                entry[1] -= 1
                if entry[1] <= 0:
                    self._slot_locks.pop(key, None)

    def _silence_threshold(self, client: _Client) -> float:
        """Segundos de silêncio que declaram a queda deste cliente."""
        room = client.room
        if room is not None and room.state == "racing":
            threshold = RACE_SILENCE_TIMEOUT
        elif room is not None:
            threshold = LOBBY_SILENCE_TIMEOUT
        else:
            threshold = float("inf")
        if self.idle_timeout is not None:
            threshold = min(threshold, self.idle_timeout)
        return threshold

    def _silence_watchdog_loop(self) -> None:
        """Detecção garantida de queda em sala (rodada 4).

        Varre os clientes a cada 0,25 s: quem está em sala e ficou
        em silêncio além do limiar (30 s lobby/finished, 15 s
        corrida, ou idle_timeout menor) é derrubado para a graça
        de retomada -- mesmo com idle_timeout=None/gigante e mesmo
        se o recv dele estiver bloqueado num send_timeout enorme.
        Fora de sala vale só o idle_timeout (None = sem prazo).
        O NetClient sonda com ping após ~4 s de silêncio, então
        quem espera na sala nunca cai por este watchdog.
        """
        while not self._stopping.wait(0.25):
            now = time.monotonic()
            with self._lock:
                clients = [c for c in self._clients
                           if isinstance(c, _Client)]
            for client in clients:
                if not client.connected or not client.alive:
                    continue
                threshold = self._silence_threshold(client)
                if now - client.last_seen > threshold:
                    log.info("Cliente %s derrubado: silêncio de %.0fs "
                             "(limiar %.0fs, half-open?).",
                             client.addr, now - client.last_seen,
                             threshold)
                    if self.idle_timeout is not None \
                            and threshold >= self.idle_timeout:
                        # O limiar que estourou é o idle configurado:
                        # preserva o erro de ociosidade de sempre.
                        client.send_and_close({
                            "type": "error",
                            "message": "Conexão encerrada por "
                                       "ociosidade: nenhuma mensagem "
                                       "recebida por muito tempo."})
                    else:
                        client.close(force=True)

    def _accept_loop(self) -> None:
        assert self._listen_sock is not None
        last_error_log_at = 0.0
        while not self._stopping.is_set():
            try:
                sock, addr = self._listen_sock.accept()
            except socket.timeout:
                continue
            except OSError as exc:
                # Erro transitório de accept NÃO mata o servidor
                # (rodada 6): ECONNABORTED (connect+RST antes do
                # accept), ECONNRESET e EMFILE/ENFILE (descritores
                # esgotados por um instante) derrubavam a thread
                # em silêncio e o servidor ficava surdo para
                # sempre, com as salas vivas. Só para se o stop()
                # pediu ou o socket de escuta morreu de verdade
                # (EBADF/EINVAL); o resto registra e repete após
                # pausa curta (EMFILE persistente não vira loop
                # ocupado nem enxurrada de log).
                if self._stopping.is_set() or exc.errno in (
                        errno.EBADF, errno.EINVAL):
                    if not self._stopping.is_set():
                        log.error("Accept encerrado: socket de "
                                  "escuta inválido (%s).", exc)
                    break
                now = time.monotonic()
                if now - last_error_log_at >= 5.0:
                    last_error_log_at = now
                    log.warning("Erro transitório no accept (%s); "
                                "continuando a aceitar conexões.",
                                exc)
                self._stopping.wait(ACCEPT_RETRY_PAUSE)
                continue
            ip = str(addr[0]) if isinstance(addr, tuple) and addr \
                else str(addr)
            with self._lock:
                # stop() no meio do accept: não reserva nem serve
                # conexão nova depois do encerramento.
                stopping = self._stopping.is_set()
                full = len(self._clients) >= self.max_connections
                ip_full = (
                    self.max_connections_per_ip is not None
                    and self._connections_by_ip.get(ip, 0)
                    >= self.max_connections_per_ip)
                if not full and not ip_full and not stopping:
                    # Reserva a vaga já sob o lock: conferir e só
                    # adicionar depois deixava uma rajada de conexões
                    # passar do limite (total e por IP).
                    self._clients.add(sock)  # placeholder, trocado abaixo
                    self._connections_by_ip[ip] = (
                        self._connections_by_ip.get(ip, 0) + 1)
            if stopping:
                try:
                    sock.close()
                except OSError:
                    pass
                break
            if full or ip_full:
                # Recusa com explicação, sem criar thread nem sala.
                # Um IP só não ocupa todas as conexões do servidor.
                message = (
                    "Muitas conexões deste endereço ao mesmo tempo. "
                    "Feche alguma e tente de novo."
                    if ip_full and not full else
                    "Servidor lotado: número máximo de conexões "
                    "atingido. Tente de novo em alguns instantes.")
                try:
                    sock.settimeout(1.0)
                    sock.sendall((json.dumps(
                        {"type": "error",
                         "code": ("too_many_connections" if ip_full
                                  and not full else "server_full"),
                         "message": message},
                        ensure_ascii=False) + "\n").encode("utf-8"))
                except OSError:
                    pass
                try:
                    sock.close()
                except OSError:
                    pass
                continue
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            _enable_keepalive(sock)
            client = None
            try:
                client = _Client(sock, addr,
                                 send_timeout=self.send_timeout)
                client.counted_ip = ip
                with self._lock:
                    self._clients.discard(sock)
                    self._clients.add(client)
                threading.Thread(
                    target=self._client_loop, args=(client,),
                    name=f"kart-client-{addr}", daemon=True).start()
            except Exception:
                # Uma conexão patológica nunca mata o accept em
                # silêncio: fecha ela, libera a reserva (total e
                # por IP) e segue aceitando as próximas.
                log.exception("Falha ao iniciar cliente %s", addr)
                with self._lock:
                    self._clients.discard(sock)
                    if client is not None:
                        self._clients.discard(client)
                    self._release_ip_locked(ip)
                if client is not None:
                    client.counted_ip = None
                    client.close(force=True)
                try:
                    sock.close()
                except OSError:
                    pass
                continue

    def _release_ip_locked(self, ip: str | None) -> None:
        """Devolve uma vaga do teto por IP (chamar com ``_lock``)."""
        if not ip:
            return
        remaining = self._connections_by_ip.get(ip, 0) - 1
        if remaining > 0:
            self._connections_by_ip[ip] = remaining
        else:
            self._connections_by_ip.pop(ip, None)

    def _release_client_ip(self, client: _Client) -> None:
        ip, client.counted_ip = client.counted_ip, None
        if ip:
            with self._lock:
                self._release_ip_locked(ip)

    def _client_loop(self, client: _Client) -> None:
        buffer = b""
        discarding = False  # descartando o resto de uma linha gigante.
        try:
            while client.alive and not self._stopping.is_set():
                try:
                    chunk = client.sock.recv(65536)
                except socket.timeout:
                    if (self.idle_timeout is not None
                            and time.monotonic() - client.last_seen
                            > self.idle_timeout):
                        client.send_and_close({
                            "type": "error",
                            "message": "Conexão encerrada por ociosidade: "
                                       "nenhuma mensagem recebida por "
                                       "muito tempo."})
                        break
                    continue
                except OSError:
                    break
                if not chunk:
                    break  # desconexão limpa
                buffer += chunk
                while True:
                    if discarding:
                        # Ressincroniza na próxima quebra de linha: uma
                        # linha gigante gera um único erro, não um por
                        # pedaço recebido.
                        idx = buffer.find(b"\n")
                        if idx == -1:
                            buffer = b""
                            break
                        buffer = buffer[idx + 1:]
                        discarding = False
                        continue
                    idx = buffer.find(b"\n")
                    if idx == -1:
                        if len(buffer) > MAX_LINE_BYTES:
                            client.send_error(
                                "Mensagem muito grande (limite de "
                                "64 KiB); ela foi descartada.")
                            discarding = True
                            buffer = b""
                        break
                    line, buffer = buffer[:idx], buffer[idx + 1:]
                    if len(line) > MAX_LINE_BYTES:
                        client.send_error(
                            "Mensagem muito grande (limite de 64 KiB); "
                            "ela foi descartada.")
                        continue
                    if not line.strip():
                        continue  # linhas vazias não contam como atividade
                    # Só linha completa conta para a ociosidade: gotejar
                    # bytes sem fechar a linha não segura a conexão.
                    client.last_seen = time.monotonic()
                    if not self._rate_ok(client):
                        continue  # excesso descartado (erro já avisado).
                    self._handle_line(client, line)
                    if client.flush_closing or not client.alive:
                        buffer = b""
                        break
                if client.flush_closing or not client.alive:
                    break
        finally:
            self._disconnect(client)

    def _rate_ok(self, client: _Client) -> bool:
        """Limite de mensagens por segundo por conexão (janela de 1 s)."""
        now = time.monotonic()
        times = client.msg_times
        while times and times[0] <= now - 1.0:
            times.popleft()
        if len(times) >= self.max_messages_per_second:
            if now - client._last_rate_error_at >= 5.0:
                client._last_rate_error_at = now
                client.send_error(
                    "Muitas mensagens por segundo; o excesso foi "
                    "descartado. Envie comandos no ritmo do jogo.")
            return False
        times.append(now)
        return True

    @staticmethod
    def _action_ok(client: _Client, action: str,
                   limit: int = 20, window: float = 1.0) -> bool:
        """Teto por ação com broadcast/snapshot (ready, spectate...).

        O limite geral de mensagens (120/s) ainda permitiria 120
        broadcasts de sala ou snapshots de espectador por segundo de
        uma conexão só; aqui cada ação cara tem teto próprio, com
        folga para apertar a tecla rápido de verdade.
        """
        now = time.monotonic()
        times = client._action_times.setdefault(action, deque())
        while times and times[0] <= now - window:
            times.popleft()
        if len(times) >= limit:
            return False
        times.append(now)
        return True

    def _handle_line(self, client: _Client, line: bytes) -> None:
        line = line.strip()
        if not line:
            return  # linhas vazias são ignoradas (keep-alive)
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError,
                RecursionError):
            # JSON profundo ([[[...]]]) levanta RecursionError:
            # linha inválida, erro ao cliente e a thread da
            # conexão segue viva para a próxima mensagem.
            client.send_error("Mensagem inválida: envie um JSON por linha.")
            return
        if not isinstance(message, dict) or not isinstance(
                message.get("type"), str):
            client.send_error(
                'Mensagem inválida: esperado objeto JSON com campo "type".')
            return
        # Handshake de versão: quem informa a versão precisa estar na
        # mesma do servidor; quem não informa é cliente antigo da mesma
        # versão 1 e continua aceito.
        if message["type"] in ("list_rooms", "create_room", "join_room",
                               "spectate", "resume", "abandon_resume") \
                and "version" in message \
                and not _version_ok(message.get("version")):
            client.send_and_close(
                {"type": "error", "code": "version_mismatch",
                 "message": _version_error(message.get("version"))})
            return
        handler = {
            "hello": self._on_hello,
            "list_rooms": self._on_list_rooms,
            "create_room": self._on_create_room,
            "join_room": self._on_join_room,
            "spectate": self._on_spectate,
            "ready": self._on_ready,
            "start": self._on_start,
            "input": self._on_input,
            "leave": self._on_leave,
            "ping": self._on_ping,
            "resume": self._on_resume,
            "abandon_resume": self._on_abandon_resume,
        }.get(message["type"])
        if handler is None:
            client.send_error(f"Tipo de mensagem desconhecido: "
                              f"{message['type'][:40]!r}.")
            return
        try:
            handler(client, message)
        except Exception:  # uma mensagem ruim nunca derruba o servidor
            log.exception("Erro ao tratar mensagem %r", message.get("type"))
            client.send_error("Erro interno ao tratar sua mensagem.")

    def _on_hello(self, client: _Client, message: dict) -> None:
        if not _version_ok(message.get("version")):
            client.send_and_close(
                {"type": "error", "code": "version_mismatch",
                 "message": _version_error(message.get("version"))})
            return
        client.protocol_version = PROTOCOL_VERSION
        client.send({
            "type": "hello_ack",
            "version": PROTOCOL_VERSION,
            "capabilities": list(SERVER_CAPABILITIES),
            "public_server_placeholder": PUBLIC_SERVER_PLACEHOLDER,
            "max_players": MAX_PLAYERS,
            "max_spectators": MAX_SPECTATORS,
            "room_idle_timeout": self.room_idle_timeout,
            "race_timeout": self.race_timeout,
        })

    def _invalidate_room_list_cache(self) -> None:
        """Mudança de sala: o próximo list_rooms reconstrói o resumo."""
        with self._room_list_cache_lock:
            self._room_list_generation += 1
            self._room_list_cache = None

    def _reserve_list_rooms(self, client: _Client) -> float:
        """Reserva um list_rooms no teto por IP; 0 = aceito.

        Janela deslizante como a de entradas em sala, atômica sob
        ``_lock``: reconexão em paralelo do mesmo IP (cada conexão
        nova zerava o limite de 0,2 s por conexão) e 24 conexões
        listando juntas esbarram no mesmo teto. Só lista aceita
        consome a janela — tentativa barrada devolve a espera
        (segundos até a aceita mais antiga sair da janela) sem
        prorrogá-la.
        """
        now = time.monotonic()
        cutoff = now - LIST_ROOMS_WINDOW
        ip = self._client_ip(client)
        with self._lock:
            if len(self._list_rooms_by_ip) > 1024:
                for key in list(self._list_rooms_by_ip):
                    queue = self._list_rooms_by_ip[key]
                    while queue and queue[0] <= cutoff:
                        queue.popleft()
                    if not queue:
                        del self._list_rooms_by_ip[key]
            queue = self._list_rooms_by_ip.setdefault(ip, deque())
            while queue and queue[0] <= cutoff:
                queue.popleft()
            if len(queue) >= LIST_ROOMS_LIMIT_PER_IP:
                return queue[0] + LIST_ROOMS_WINDOW - now
            queue.append(now)
            return 0.0

    def _on_list_rooms(self, client: _Client, message: dict) -> None:
        """Lista as salas públicas p/ o cliente mostrar/falar as opções.

        O ``code`` de cada sala é só o identificador interno que o
        cliente devolve em ``join_room`` ao escolher um item da lista;
        o jogador não digita IP nem código. Salas privadas
        (``private: true`` na criação) ficam fora da lista. Ordem:
        lobby (para jogar), finished (revanche), racing (assistir);
        dentro de cada grupo, a mais antiga primeiro.

        Anti-amplificação: além do respiro de 0,2 s por conexão, há
        teto por IP em janela deslizante (``LIST_ROOMS_*``) — sem
        ele, reconectar em paralelo do mesmo IP rendia ~150
        listas/s (~2,9 MiB/s com 8 salas densas), cada uma
        reconstruindo o resumo de todas as salas. O resumo
        serializado ainda fica em cache curto
        (``ROOM_LIST_CACHE_TTL``), invalidado a cada mudança de
        sala, p/ rajada de IPs distintos também não reconstruir
        tudo a cada pedido. Uso legítimo (abrir "Jogar online",
        atualizar de vez em quando) fica muito abaixo do teto.
        """
        now = time.monotonic()
        if now - client._last_list_at < 0.2:
            client.send_error("Lista de partidas pedida rápido demais; "
                              "aguarde um instante e atualize de novo.",
                              code="rate_limited")
            return
        wait = self._reserve_list_rooms(client)
        if wait > 0:
            wait_seconds = max(1, math.ceil(wait))
            client.send_error(
                "Lista de partidas pedida muitas vezes neste "
                f"endereço; aguarde {wait_seconds} "
                f"{'segundo' if wait_seconds == 1 else 'segundos'} "
                "e atualize de novo.", code="rate_limited",
                retry_after_seconds=wait_seconds)
            return
        client._last_list_at = now
        with self._room_list_cache_lock:
            cache = self._room_list_cache
            generation = self._room_list_generation
            cached = (cache[2] if cache is not None
                      and cache[1] == generation and now < cache[0]
                      else None)
        if cached is not None:
            client.send_bytes(cached)
            return
        with self._lock:
            rooms = list(self._rooms.values())
        summaries = []
        for room in rooms:
            with room.lock:
                # Privada nunca entra na lista (checagem sob o lock
                # da sala, junto do resumo que seria exposto).
                if not room.closed and not room.private:
                    summaries.append(room.summary())
        order = {"lobby": 0, "finished": 1, "racing": 2}
        # Dentro do estado: quem dá para entrar como jogador primeiro,
        # depois fila/espectador, por último a cheia; antiga primeiro.
        join_order = {"player": 0, "spectator": 1, None: 2}
        summaries.sort(key=lambda r: (
            order.get(r["state"], 3),
            join_order.get(r["joinable_as"], 2),
            r["created_at"], r["code"]))
        data = _dumps({
            "type": "room_list",
            "rooms": summaries,
            "count": len(summaries),
            "server_time_ms": round(time.time() * 1000),
            "public_server_placeholder": PUBLIC_SERVER_PLACEHOLDER,
            "capabilities": list(SERVER_CAPABILITIES),
            "version": PROTOCOL_VERSION,
        })
        with self._room_list_cache_lock:
            # Só guarda se nenhuma sala mudou durante a construção;
            # senão o cache nasceria velho (a próxima lista, com a
            # geração nova, reconstrói).
            if generation == self._room_list_generation:
                self._room_list_cache = (
                    time.monotonic() + ROOM_LIST_CACHE_TTL,
                    generation, data)
        client.send_bytes(data)

    # -- salas -------------------------------------------------------------

    def _new_code_locked(self, length: int = 4) -> str:
        """Código único de letras maiúsculas (chamar com ``_lock``).

        Pública: 4 letras (identificador interno da lista). Privada:
        6 letras — é a única credencial de entrada, então tem mais
        entropia contra força bruta distribuída.
        """
        alphabet = string.ascii_uppercase
        while True:
            code = "".join(self._rng.choice(alphabet)
                           for _ in range(length))
            if code not in self._rooms:
                return code

    @staticmethod
    def _new_player_id(room: _Room) -> str:
        taken = {p.player_id for p in room.participants()}
        while True:
            player_id = uuid.uuid4().hex[:8]
            if player_id not in taken:
                return player_id

    @staticmethod
    def _unique_name(room: _Room, name: str) -> str:
        """Nome único na sala (dois "Ana" confundem a narração por voz)."""
        taken = {p.name.casefold() for p in room.participants()}
        if name.casefold() not in taken:
            return name
        for suffix in range(2, MAX_PLAYERS + MAX_SPECTATORS + 2):
            candidate = f"{name[:MAX_NAME_LEN - 4]} ({suffix})"
            if candidate.casefold() not in taken:
                return candidate
        return name

    def _issue_resume_token(self, client: _Client,
                            code: str | None = None,
                            episode: str | None = None,
                            presented_digest: str | None = None) -> str:
        """Token de retomada; o servidor guarda só o hash dele.

        Na retomada com episódio, o token é derivado por HMAC do
        segredo do servidor sobre (sala, jogador, episódio, hash do
        token apresentado): a retentativa/duplicado do mesmo
        episódio recebe exatamente o mesmo token, sem rodar de novo
        e sem o servidor guardar o token em claro. Episódio novo (ou
        entrada na sala) gera token diferente/aleatório.
        """
        if episode and presented_digest and code:
            mac = hmac.new(
                self._token_secret,
                f"resume\0{code}\0{client.player_id}\0{episode}"
                f"\0{presented_digest}".encode("utf-8"),
                hashlib.sha256).digest()
            token = base64.urlsafe_b64encode(mac).decode(
                "ascii").rstrip("=")[:32]
        else:
            token = secrets.token_urlsafe(24)
        client.resume_token_hash = hashlib.sha256(
            token.encode("utf-8")).hexdigest()
        return token

    def _idempotency_deadline(self, with_proof: bool = True) -> float:
        """Validade do token anterior a partir de agora.

        Com prova de episódio, cobre a janela inteira + margem
        (a retentativa pode só pousar perto do fim do orçamento
        do cliente); sem prova (cliente antigo), só a retentativa
        imediata -- token anterior capturado não vira credencial
        plena por minutos.
        """
        if not with_proof:
            return time.monotonic() + LEGACY_PREV_TOKEN_WINDOW
        window = self.reconnect_window or (
            LOBBY_SILENCE_TIMEOUT + DEFAULT_RECONNECT_GRACE)
        return time.monotonic() + window + RESUME_IDEMPOTENCY_MARGIN

    def _add_tombstone(self, code: str, player_id: str,
                       hashes: set[str]) -> None:
        """Registra vaga liberada de propósito (resume não ressuscita).

        Também torna o abandon idempotente: abandon depois de um
        leave já processado (confirmação perdida) responde left.
        """
        if not hashes:
            return
        now = time.monotonic()
        until = self._idempotency_deadline()
        with self._lock:
            # Limpeza pelo heap de expiração: só o topo vencido é
            # olhado (entradas velhas de chave reescrita são
            # reconhecidas pelo prazo que não confere mais).
            heap = self._abandoned_heap
            while heap and heap[0][0] <= now:
                expired_until, _seq, key = heapq.heappop(heap)
                entry = self._abandoned.get(key)
                if entry is not None and entry[1] == expired_until:
                    del self._abandoned[key]
            while len(self._abandoned) >= 4096 and heap:
                oldest_until, _seq, key = heapq.heappop(heap)
                entry = self._abandoned.get(key)
                if entry is not None and entry[1] == oldest_until:
                    del self._abandoned[key]
            self._abandoned[(code, player_id)] = (set(hashes), until)
            self._abandoned_seq += 1
            heapq.heappush(heap, (until, self._abandoned_seq,
                                  (code, player_id)))
            if len(heap) > 8192 and len(heap) > 4 * len(self._abandoned):
                # Compacta o heap de entradas velhas (reescritas).
                self._abandoned_heap = [
                    (entry_until, index, key)
                    for index, (key, (_h, entry_until))
                    in enumerate(self._abandoned.items())]
                heapq.heapify(self._abandoned_heap)
                self._abandoned_seq = len(self._abandoned_heap)

    def _broadcast_room(self, room: _Room, force: bool = False) -> None:
        """``room_update`` p/ a sala, coalescido contra churn.

        Entrar/sair/ready/retomar em loop gerava um broadcast p/
        todos os participantes (até 24) por ação de uma conexão só
        -- amplificação clássica. Agora a mesma sala emite no
        máximo um ``room_update`` a cada
        ``ROOM_UPDATE_MIN_INTERVAL``: pedidos dentro do intervalo
        são fundidos num único envio ao fim dele, já com o estado
        final (nada se perde, só atrasa até 0,5 s). ``force`` fura
        a coalescência no início/fim de corrida, onde a ordem em
        relação a ``race_started``/``race_finished`` importa.
        """
        # Toda mudança de sala que gera room_update também muda o
        # resumo da lista: invalida o cache já, mesmo se o
        # room_update em si for coalescido p/ daqui a 0,5 s.
        self._invalidate_room_list_cache()
        with room.lock:
            if room.closed:
                if room.room_broadcast_timer is not None:
                    room.room_broadcast_timer.cancel()
                    room.room_broadcast_timer = None
                return
            now = time.monotonic()
            elapsed = now - room.last_room_broadcast_at
            if not force and elapsed < ROOM_UPDATE_MIN_INTERVAL:
                if room.room_broadcast_timer is None:
                    timer = threading.Timer(
                        ROOM_UPDATE_MIN_INTERVAL - elapsed,
                        self._flush_room_broadcast, args=(room,))
                    timer.daemon = True
                    room.room_broadcast_timer = timer
                    timer.start()
                return
            if room.room_broadcast_timer is not None:
                room.room_broadcast_timer.cancel()
                room.room_broadcast_timer = None
            room.last_room_broadcast_at = now
            message = {"type": "room_update", "room": room.info()}
            players = room.participants()
        data = _dumps(message)  # serializa uma vez para todos
        for player in players:
            player.send_bytes(data)

    def _flush_room_broadcast(self, room: _Room) -> None:
        """Envio final da coalescência (estado mais recente)."""
        with room.lock:
            room.room_broadcast_timer = None
        if not self._stopping.is_set():
            self._broadcast_room(room)

    # -- teto de entradas em sala (anti-churn) ---------------------------

    def _reserve_room_entry(self, client: _Client) -> float | None:
        """Reserva uma entrada em sala; devolve o carimbo ou None.

        ``None`` = teto estourado (por conexão ou por IP) e a
        entrada deve ser recusada com ``rate_limited``. A reserva é
        feita antes de processar p/ rajada concorrente do mesmo IP
        não passar toda pelo teto; quem falhar por motivo legítimo
        (sala cheia, servidor lotado, código errado) devolve a
        reserva com :meth:`_refund_room_entry` -- só entrada
        bem-sucedida consome o teto.
        """
        now = time.monotonic()
        cutoff = now - ROOM_ENTRY_WINDOW
        times = client.room_entry_times
        while times and times[0] <= cutoff:
            times.popleft()
        if len(times) >= ROOM_ENTRY_LIMIT_PER_CONNECTION:
            return None
        ip = self._client_ip(client)
        with self._lock:
            if len(self._room_entries_by_ip) > 1024:
                for key in list(self._room_entries_by_ip):
                    queue = self._room_entries_by_ip[key]
                    while queue and queue[0] <= cutoff:
                        queue.popleft()
                    if not queue:
                        del self._room_entries_by_ip[key]
            queue = self._room_entries_by_ip.setdefault(ip, deque())
            while queue and queue[0] <= cutoff:
                queue.popleft()
            if len(queue) >= ROOM_ENTRY_LIMIT_PER_IP:
                if not queue:
                    del self._room_entries_by_ip[ip]
                return None
            queue.append(now)
        times.append(now)
        return now

    def _refund_room_entry(self, client: _Client,
                           stamp: float | None) -> None:
        """Devolve a reserva de uma entrada que não aconteceu."""
        if stamp is None:
            return
        try:
            client.room_entry_times.remove(stamp)
        except ValueError:
            pass
        ip = self._client_ip(client)
        with self._lock:
            queue = self._room_entries_by_ip.get(ip)
            if queue is not None:
                try:
                    queue.remove(stamp)
                except ValueError:
                    pass
                if not queue:
                    del self._room_entries_by_ip[ip]

    def _room_entry_error(self, client: _Client) -> None:
        now = time.monotonic()
        waits = []
        times = client.room_entry_times
        if len(times) >= ROOM_ENTRY_LIMIT_PER_CONNECTION and times:
            waits.append(times[0] + ROOM_ENTRY_WINDOW - now)
        with self._lock:
            queue = self._room_entries_by_ip.get(self._client_ip(client))
            if (queue is not None and queue
                    and len(queue) >= ROOM_ENTRY_LIMIT_PER_IP):
                waits.append(queue[0] + ROOM_ENTRY_WINDOW - now)
        wait = max(1, math.ceil(max(waits))) if waits else 1
        client.send_error(
            "Entradas em sala rápidas demais; aguarde "
            f"{wait} {'segundo' if wait == 1 else 'segundos'} "
            "e tente de novo.", code="rate_limited")

    # -- fila de promoção / admin / TTL da sala ---------------------------

    @staticmethod
    def _is_online(client: _Client) -> bool:
        return client.connected and client.alive and not client._closed

    def _promote_queued_locked(self, room: _Room) -> list[_Client]:
        """Promove a fila p/ jogador (chamar com ``room.lock``).

        Vale sempre que há vaga fora de corrida (fim da corrida,
        saída/expiração de jogador, retomada, entrada de outro,
        início): a fila é atendida ANTES de qualquer recém-chegado,
        então ninguém fura a fila. Ordem de entrada entre quem está
        online; espectador offline em graça é PULADO (quem está
        online atrás dele promove na frente) e continua na fila —
        se retomar com vaga livre, promove na retomada. Espectador
        voluntário (``wants_player`` falso) nunca é promovido.
        Durante ``racing`` ninguém entra de kart no meio.
        """
        promoted: list[_Client] = []
        if room.closed or room.state == "racing":
            return promoted
        while len(room.players) < MAX_PLAYERS:
            candidate = next(
                (s for s in room.spectators
                 if s.wants_player and self._is_online(s)), None)
            if candidate is None:
                break
            room.spectators.remove(candidate)
            candidate.role = "player"
            candidate.wants_player = False
            candidate.ready = False
            candidate.spectating_id = None
            candidate.input = dict(_NEUTRAL_INPUT)
            candidate.last_input_at = time.monotonic()
            room.players.append(candidate)
            promoted.append(candidate)
        return promoted

    def _ensure_admin_locked(self, room: _Room,
                             migrate_offline: bool = False) -> None:
        """Admin é sempre um jogador ONLINE (com ``room.lock``).

        Sem admin (saiu/expirou) ou admin inválido: assume o jogador
        online mais antigo — nunca um offline em graça, senão a sala
        fica sem quem inicie. Admin que só caiu (graça) mantém o
        cargo até retomar/expirar, EXCETO com ``migrate_offline``
        (fim da corrida: a revanche não fica refém de admin offline;
        se ele retomar depois, volta como jogador comum). Sem nenhum
        jogador online, ``host_id`` fica ``None`` e o próximo jogador
        online a entrar/retomar/promover assume.
        """
        current = next((p for p in room.players
                        if p.player_id == room.host_id), None)
        if current is not None and (self._is_online(current)
                                    or not migrate_offline):
            return
        candidate = next((p for p in room.players
                          if self._is_online(p)), None)
        room.host_id = candidate.player_id if candidate else None

    def _announce_promotions(self, room: _Room,
                             promoted: list[_Client],
                             broadcast: bool = True) -> None:
        """Avisa promovidos (``role_changed`` falável) e a sala."""
        for spectator in promoted:
            spectator.send({
                "type": "role_changed", "code": room.code,
                "role": "player", "is_spectator": False,
                "is_host": spectator.player_id == room.host_id,
                "is_admin": spectator.player_id == room.host_id,
                "queue_position": None,
                "message": ("Abriu vaga e você saiu da fila: agora "
                            "você está no lobby como jogador. "
                            "Aguarde o admin iniciar.")})
        if promoted and broadcast:
            self._broadcast_room(room)

    def _promote_and_announce(self, room: _Room) -> list[_Client]:
        """Atende a fila agora e avisa (fora de ``room.lock``)."""
        with room.lock:
            promoted = self._promote_queued_locked(room)
            if promoted:
                self._ensure_admin_locked(room)
                self._touch_room_locked(room)
        self._announce_promotions(room, promoted)
        return promoted

    def _touch_room(self, room: _Room) -> None:
        """Atividade da sala: renova o TTL de ociosidade."""
        with room.lock:
            self._touch_room_locked(room)

    def _grace_remaining_locked(self, room: _Room,
                                now: float) -> float:
        """Segundos até a maior graça de retomada da sala acabar.

        0 se ninguém está offline em graça (com ``room.lock``).
        """
        if self.reconnect_grace is None:
            return 0.0
        remaining = 0.0
        for participant in room.participants():
            if not participant.connected:
                since = participant.offline_since
                left = (self.reconnect_grace if since is None
                        else since + self.reconnect_grace - now)
                remaining = max(remaining, left)
        return remaining

    def _touch_room_locked(self, room: _Room) -> None:
        """Idem, com ``room.lock`` já adquirido (sem janela p/ o TTL
        fechar a sala entre a atividade e a renovação).

        Só atividade de sala conta (entrar/sair/ready/retomar/
        promover/fim de corrida); ping de manutenção não renova.
        Em corrida o timer é cancelado (vale o teto de duração).
        Piso = graça: com vaga offline em graça na sala, o TTL
        nunca dispara antes de a graça acabar — ``room_idle_timeout``
        menor que ``reconnect_grace`` não expira a sala preservada
        antes de o jogador poder retomar.
        """
        now = time.monotonic()
        room.last_activity_at = now
        if room.idle_timer is not None:
            room.idle_timer.cancel()
            room.idle_timer = None
        if (self.room_idle_timeout is None or room.closed
                or room.state == "racing"
                or self._stopping.is_set()):
            return
        grace_left = self._grace_remaining_locked(room, now)
        # +0,25 s: a expiração da graça (remover/tocar/apagar a
        # sala) vence o TTL no mesmo instante, sem corrida.
        delay = max(self.room_idle_timeout,
                    grace_left + 0.25 if grace_left > 0 else 0.0)
        timer = threading.Timer(delay, self._expire_idle_room,
                                args=(room,))
        timer.daemon = True
        room.idle_timer = timer
        timer.start()

    def _expire_idle_room(self, room: _Room) -> None:
        """TTL estourou: encerra sala ociosa e avisa todo mundo."""
        if self._stopping.is_set() or self.room_idle_timeout is None:
            return
        with room.lock:
            if room.closed or room.state == "racing":
                return
            now = time.monotonic()
            # Quem caiu DEPOIS do último touch não renovou o TTL:
            # mesmo assim a sala preservada não expira antes da
            # graça dele acabar (piso = graça). Adia p/ depois do
            # fim da graça; a expiração da graça/retomada toca ou
            # apaga a sala antes disso.
            grace_left = self._grace_remaining_locked(room, now)
            idle_for = now - room.last_activity_at
            if grace_left > 0 or idle_for < self.room_idle_timeout:
                remaining = max(self.room_idle_timeout - idle_for,
                                grace_left + 0.25)
                timer = threading.Timer(remaining,
                                        self._expire_idle_room,
                                        args=(room,))
                timer.daemon = True
                room.idle_timer = timer
                timer.start()
                return
            room.closed = True
            room.idle_timer = None
            if room.room_broadcast_timer is not None:
                room.room_broadcast_timer.cancel()
                room.room_broadcast_timer = None
            participants = room.participants()
            room.players.clear()
            room.spectators.clear()
            room.host_id = None
        with self._lock:
            if self._rooms.get(room.code) is room:
                del self._rooms[room.code]
        self._invalidate_room_list_cache()
        for participant in participants:
            if participant.resume_timer is not None:
                participant.resume_timer.cancel()
                participant.resume_timer = None
            participant.room = None
            participant.player_id = None
            participant.ready = False
            participant.role = None
            participant.wants_player = False
            participant.spectating_id = None
            participant.resume_token_hash = None
            participant.prev_resume_token_hash = None
            participant.prev_resume_id = None
            participant.prev_resume_until = 0.0
            participant.send({
                "type": "room_closed", "code": room.code,
                "reason": "idle_timeout",
                "message": ("A sala ficou muito tempo sem atividade "
                            "e foi encerrada. Volte à lista de "
                            "partidas ou crie outra sala.")})
        log.info("Sala %s encerrada por ociosidade (TTL)", room.code)

    def _on_create_room(self, client: _Client, message: dict) -> None:
        if client.room is not None:
            client.send_error("Você já está em uma sala; saia dela antes "
                              "de criar outra.", code="already_in_room")
            return
        tracks = get_tracks()
        track_index = message.get("track_index", 0)
        if isinstance(track_index, bool) or not isinstance(track_index, int):
            client.send_error("track_index deve ser um número inteiro.")
            return
        if not tracks or not 0 <= track_index < len(tracks):
            client.send_error("Pista inválida: track_index fora do intervalo "
                              f"(0 a {max(len(tracks) - 1, 0)}).")
            return
        difficulty_raw = message.get("difficulty", "normal")
        difficulty = (_DIFFICULTIES.get(difficulty_raw.strip().lower())
                      if isinstance(difficulty_raw, str) else None)
        if difficulty is None:
            client.send_error("Dificuldade inválida: use 'facil', 'normal' "
                              "ou 'dificil'.")
            return
        vehicle = _parse_vehicle(message)
        if vehicle is None:
            client.send_error("Veículo inválido: use 'carro' ou 'moto'.",
                              code="invalid_vehicle")
            return
        laps = message.get("laps", 3)
        if isinstance(laps, bool) or not isinstance(laps, int):
            client.send_error("laps deve ser um número inteiro de voltas.")
            return
        laps = max(MIN_LAPS, min(MAX_LAPS, laps))
        private = _parse_private(message)
        if private is None:
            # Fail-closed: privacidade ilegível/conflitante NÃO vira
            # sala pública; nenhuma sala é criada.
            client.send_error(
                "Não entendi se a sala é privada. Use "
                '"private": true para sala privada (fora da lista) '
                "ou false para pública, e tente de novo.",
                code="invalid_private")
            return
        host_name = _clean_name(message.get("name"))
        room_name = _clean_room_name(message.get("room_name"), host_name)
        creator_ip = self._client_ip(client)
        entry_stamp = self._reserve_room_entry(client)
        if entry_stamp is None:
            self._room_entry_error(client)
            return

        error = None
        with self._lock:
            if len(self._rooms) >= self.max_rooms:
                room = None
                code = ""
                error = ("Servidor lotado: número máximo de salas "
                         "atingido. Tente de novo em alguns instantes.",
                         "server_full")
            elif (self.max_rooms_per_ip is not None
                    and sum(1 for r in self._rooms.values()
                            if r.creator_ip == creator_ip
                            and (not r.closed or r.reserved))
                    >= self.max_rooms_per_ip):
                # Reservada conta: a reserva nasce closed=True (p/
                # lista/join não verem sala vazia) e ignorar closed
                # furava a cota sob creates concorrentes do mesmo
                # IP — rajada de 24 criava 5 salas com teto 4,
                # porque as reservas em voo não contavam. Contagem
                # e reserva são atômicas sob o mesmo _lock.
                # Um IP não cria/ocupa todas as salas do servidor.
                # creator_ip é o IP do responsável ATUAL da sala:
                # se o criador já saiu, a sala conta contra quem
                # ficou de admin, não contra ele (ver _Room).
                room = None
                code = ""
                error = ("Você já tem o máximo de salas abertas neste "
                         "endereço. Encerre uma delas e tente de novo.",
                         "too_many_rooms")
            else:
                code = self._new_code_locked(6 if private else 4)
                room = _Room(code, track_index, difficulty, laps,
                             name=room_name, private=private,
                             track_name=tracks[track_index].name,
                             creator_ip=creator_ip)
                # Reservada mas fechada até o criador entrar: lista/
                # join concorrente não vê sala vazia nem entra antes
                # do admin. reserved=True faz a reserva contar na
                # cota por IP já neste instante (ver acima).
                room.closed = True
                room.reserved = True
                self._rooms[code] = room
        if room is None:
            self._refund_room_entry(client, entry_stamp)
            client.send_error(error[0], code=error[1])
            return
        try:
            with room.lock:
                client.player_id = self._new_player_id(room)
                room.creator_id = client.player_id
                client.name = self._unique_name(room, host_name)
                client.ready = False
                client.vehicle = vehicle
                client.role = "player"
                client.wants_player = False
                client.spectating_id = None
                client.input = dict(_NEUTRAL_INPUT)
                client.last_input_at = time.monotonic()
                client.room = room
                room.players.append(client)
                room.host_id = client.player_id
                room.closed = False
                room.reserved = False
                token = self._issue_resume_token(client)
                info = room.info()
                self._touch_room_locked(room)
        except Exception:
            # Reserva não pode vazar contando na cota p/ sempre se
            # a entrada do criador falhar no meio.
            with room.lock:
                room.closed = True
                room.reserved = False
                if client in room.players:
                    room.players.remove(client)
                client.room = None
            with self._lock:
                if self._rooms.get(code) is room:
                    del self._rooms[code]
            self._refund_room_entry(client, entry_stamp)
            raise
        log.info("Sala %s criada por %s", code, client.name)
        client.send({"type": "room_created", "code": code,
                     "player_id": client.player_id, "is_host": True,
                     "is_admin": True, "role": "player",
                     "is_spectator": False, "private": private,
                     "name": client.name, "resume_token": token,
                     "reconnect_grace": self.reconnect_grace,
                     "reconnect_window": self.reconnect_window,
                     "room_idle_timeout": self.room_idle_timeout,
                     "version": PROTOCOL_VERSION, "room": info})
        self._broadcast_room(room)

    # -- limite de tentativas de entrada (código de 4 letras) --------------

    @staticmethod
    def _client_ip(client: _Client) -> str:
        addr = client.addr
        return str(addr[0]) if isinstance(addr, tuple) and addr else str(addr)

    def _join_lockout_wait(self, client: _Client) -> float:
        """Segundos que faltam para poder tentar entrar de novo (0 = pode).

        Conta as tentativas que falharam nesta conexão e neste IP dentro
        da janela; estourado qualquer limite, só volta a tentar quando a
        tentativa mais antiga sair da janela (a espera não se prorroga
        com novas tentativas recusadas).
        """
        now = time.monotonic()
        cutoff = now - self.join_failure_window
        waits = []
        failures = client.join_failures
        while failures and failures[0] <= cutoff:
            failures.popleft()
        if len(failures) >= self.join_failure_limit:
            waits.append(failures[0] + self.join_failure_window - now)
        ip = self._client_ip(client)
        with self._lock:
            ip_failures = self._join_failures_by_ip.get(ip)
            if ip_failures is not None:
                while ip_failures and ip_failures[0] <= cutoff:
                    ip_failures.popleft()
                if not ip_failures:
                    del self._join_failures_by_ip[ip]
                    ip_failures = None
            if (ip_failures is not None
                    and len(ip_failures) >= self.join_ip_failure_limit):
                waits.append(ip_failures[0] + self.join_failure_window - now)
        return max(0.0, max(waits)) if waits else 0.0

    def _record_join_failure(self, client: _Client) -> None:
        """Registra falha de ADIVINHAÇÃO (código/token errado).

        Falha legítima de estado (sala cheia, corrida em andamento,
        papel inválido, sala encerrada) NÃO passa por aqui: quem
        tentou entrar numa sala lotada da lista não é força bruta e
        não pode ficar travado fora das outras salas. As filas são
        podadas pela janela e têm teto no limite: rajada concorrente
        de um IP só não faz a fila crescer sem fim na memória.
        """
        now = time.monotonic()
        cutoff = now - self.join_failure_window
        failures = client.join_failures
        while failures and failures[0] <= cutoff:
            failures.popleft()
        if len(failures) < self.join_failure_limit:
            failures.append(now)
        ip = self._client_ip(client)
        with self._lock:
            if len(self._join_failures_by_ip) > 1024:
                # Faxina ocasional para o dicionário não crescer sem fim.
                for key in list(self._join_failures_by_ip):
                    queue = self._join_failures_by_ip[key]
                    while queue and queue[0] <= cutoff:
                        queue.popleft()
                    if not queue:
                        del self._join_failures_by_ip[key]
            queue = self._join_failures_by_ip.setdefault(ip, deque())
            while queue and queue[0] <= cutoff:
                queue.popleft()
            if len(queue) < self.join_ip_failure_limit:
                queue.append(now)
            if not queue:
                del self._join_failures_by_ip[ip]

    def _on_join_room(self, client: _Client, message: dict) -> None:
        """Entra numa sala escolhida da lista (``code`` interno).

        O papel é decidido pelo estado da sala, sem o jogador digitar
        nada: ``lobby``/``finished`` com vaga -> jogador aguardando o
        admin iniciar (ou a revanche); ``racing`` ou jogadores
        lotados -> espectador NA FILA de promoção (ordem de entrada,
        promovido quando abrir vaga/fim da corrida, sem fura-fila de
        recém-chegado). ``role: "spectator"`` explícito é espectador
        voluntário: assiste e não entra na fila, salvo
        ``wants_player: true`` — e, com vaga de jogador aberta fora
        de corrida, ``wants_player: true`` entra direto como jogador
        (não fica na fila com vaga livre esperando um evento futuro
        promover). ``role: "player"`` durante a corrida
        é recusado com ``race_in_progress`` e com jogadores lotados
        com ``room_full`` — erro legítimo de estado NÃO conta como
        força bruta. Só código inexistente conta; e o lockout só
        barra sala privada/inexistente: código de sala pública vem
        da lista, então quem errou código antes (ou divide o IP com
        quem errou) ainda entra na pública.
        """
        if client.room is not None:
            client.send_error("Você já está em uma sala; saia dela antes "
                              "de entrar em outra.", code="already_in_room")
            return
        vehicle = _parse_vehicle(message)
        if vehicle is None:
            client.send_error("Veículo inválido: use 'carro' ou 'moto'.",
                              code="invalid_vehicle")
            return
        requested = message.get("role")
        if requested is not None and requested not in ("player",
                                                        "spectator"):
            client.send_error('Papel inválido: use "player" ou '
                              '"spectator".', code="invalid_role")
            return
        if "as_spectator" in message:
            as_spectator = _parse_bool(message.get("as_spectator"))
            if as_spectator is None or (as_spectator
                                        and requested == "player"):
                client.send_error('Papel inválido: use "player" ou '
                                  '"spectator".', code="invalid_role")
                return
            if as_spectator:
                requested = "spectator"
        wants_player = None
        for key in ("wants_player", "queue_for_player"):
            if key in message:
                parsed = _parse_bool(message.get(key))
                if parsed is None or (wants_player is not None
                                      and parsed != wants_player):
                    client.send_error(
                        'wants_player inválido: use true ou false.',
                        code="invalid_role")
                    return
                wants_player = parsed
        if requested == "player" and wants_player is False:
            client.send_error('Papel inválido: jogador não pode '
                              'recusar a vaga de jogador.',
                              code="invalid_role")
            return
        # Teto anti-churn de entradas (join/leave em loop): reserva
        # agora, devolve se a entrada não acontecer por qualquer
        # motivo legítimo/errado abaixo.
        entry_stamp = self._reserve_room_entry(client)
        if entry_stamp is None:
            self._room_entry_error(client)
            return
        code_raw = message.get("code")
        code = code_raw.strip().upper() if isinstance(code_raw, str) else ""
        with self._lock:
            room = self._rooms.get(code)
        if room is None or room.private:
            # Lockout anti-adivinhação: mesma resposta p/ privada e
            # inexistente (sem oráculo de existência da privada).
            wait = self._join_lockout_wait(client)
            if wait > 0:
                self._refund_room_entry(client, entry_stamp)
                client.send_error(
                    "Muitas tentativas de entrar em sala com código "
                    f"errado. Aguarde {math.ceil(wait)} segundos e "
                    "tente de novo.", code="rate_limited")
                return
        if room is None:
            self._refund_room_entry(client, entry_stamp)
            self._record_join_failure(client)
            client.send_error("Sala não encontrada. Atualize a lista de "
                              "partidas e tente de novo.",
                              code="room_not_found")
            return
        error = None
        error_code = None
        snapshot = None
        promoted: list[_Client] = []
        with room.lock:
            if room.closed:
                error, error_code = ("Esta sala já foi encerrada.",
                                     "room_closed")
            elif requested == "player" and room.state == "racing":
                error, error_code = (
                    "A corrida já começou; você pode entrar como "
                    "espectador e assistir.", "race_in_progress")
            else:
                # A fila online é atendida antes do recém-chegado:
                # vaga livre vai para quem já esperava, nunca para
                # quem acabou de chegar furando a fila.
                promoted = self._promote_queued_locked(room)
                if promoted:
                    self._ensure_admin_locked(room)
                    self._touch_room_locked(room)
                if requested == "player":
                    role = ("player" if len(room.players) < MAX_PLAYERS
                            else None)
                    if role is None:
                        error, error_code = (
                            f"A sala está cheia (máximo de "
                            f"{MAX_PLAYERS} jogadores). Entre como "
                            "espectador para ficar na fila, ou escolha "
                            "outra partida na lista.", "room_full")
                elif requested == "spectator":
                    if (wants_player is True
                            and room.state != "racing"
                            and len(room.players) < MAX_PLAYERS):
                        # Quer jogar e há vaga aberta: entra como
                        # jogador já. Antes ele ficava espectador na
                        # fila com vaga livre até algum evento futuro
                        # (outro join/leave/start) promover -- e nem
                        # cabia se os espectadores estivessem lotados.
                        # A fila online já foi atendida acima, então
                        # ninguém é furado.
                        role = "player"
                    else:
                        role = ("spectator"
                                if len(room.spectators) < MAX_SPECTATORS
                                else None)
                    if role is None:
                        error, error_code = (
                            "Esta sala já tem o máximo de "
                            f"espectadores ({MAX_SPECTATORS}). "
                            "Escolha outra partida.",
                            "spectator_full")
                else:
                    role = room.joinable_as()
                    if role is None:
                        if len(room.spectators) >= MAX_SPECTATORS:
                            error, error_code = (
                                "Esta sala já tem o máximo de "
                                f"espectadores ({MAX_SPECTATORS}). "
                                "Escolha outra partida.",
                                "spectator_full")
                        else:
                            error, error_code = (
                                "Esta sala está cheia. Escolha outra "
                                "partida na lista.", "room_full")
            if error is None:
                client.player_id = self._new_player_id(room)
                client.name = self._unique_name(
                    room, _clean_name(message.get("name")))
                client.ready = False
                client.vehicle = vehicle
                client.role = role
                # Fila: quem caiu de espectador por estado/lotação
                # quer jogar; voluntário explícito só se pedir.
                client.wants_player = bool(
                    role == "spectator" and (
                        wants_player if wants_player is not None
                        else requested is None))
                client.spectating_id = None
                client.input = dict(_NEUTRAL_INPUT)
                client.last_input_at = time.monotonic()
                client.room = room
                if role == "spectator":
                    room.spectators.append(client)
                    client.spectating_id = self._default_target_locked(room)
                    if room.state == "racing" and room.race is not None:
                        try:
                            snapshot = self._enrich_snapshot(
                                room, room.race.snapshot())
                        except Exception:
                            log.exception("Snapshot do espectador falhou")
                            snapshot = None
                else:
                    room.players.append(client)
                    # Sem admin online (todos offline/saíram): quem
                    # entra online assume, nunca um offline.
                    self._ensure_admin_locked(room)
                token = self._issue_resume_token(client, code=code)
                info = room.info()
                is_host = client.player_id == room.host_id
                spectating_id = client.spectating_id
                queue_position = room.queue_position(client)
                self._touch_room_locked(room)
        # Promovidos da fila são avisados mesmo se este join falhar
        # depois da promoção (a vaga era deles de qualquer jeito).
        self._announce_promotions(room, promoted, broadcast=False)
        if error is not None:
            # Erro legítimo de estado: NÃO conta como força bruta
            # nem consome o teto anti-churn de entradas.
            self._refund_room_entry(client, entry_stamp)
            if promoted:
                self._broadcast_room(room)
            client.send_error(error, code=error_code)
            return
        client.join_failures.clear()  # entrou: zera o contador da conexão.
        log.info("%s entrou na sala %s como %s", client.name, code, role)
        joined_message = None
        if role == "spectator" and queue_position is not None:
            joined_message = (
                f"Você entrou assistindo e está na posição "
                f"{queue_position} da fila para jogar. Quando abrir "
                "vaga, você entra no lobby como jogador.")
        elif role == "spectator":
            joined_message = "Você entrou assistindo à partida."
        client.send({"type": "joined", "code": code,
                     "player_id": client.player_id, "is_host": is_host,
                     "is_admin": is_host, "role": role,
                     "is_spectator": role == "spectator",
                     "wants_player": client.wants_player,
                     "queue_position": queue_position,
                     "message": joined_message,
                     "spectating_id": spectating_id,
                     "snapshot": snapshot,
                     "name": client.name, "resume_token": token,
                     "reconnect_grace": self.reconnect_grace,
                     "reconnect_window": self.reconnect_window,
                     "room_idle_timeout": self.room_idle_timeout,
                     "version": PROTOCOL_VERSION, "room": info})
        if role == "spectator":
            self._send_spectating(client, room, reason="joined")
        self._broadcast_room(room)

    # -- espectador ---------------------------------------------------------

    @staticmethod
    def _ordered_targets_locked(room: _Room) -> list[_Client]:
        """Pilotos na ordem da corrida (posição) ou de entrada no lobby."""
        players = list(room.players)
        if room.state == "racing" and room.race is not None:
            try:
                snap = room.race.snapshot()
                position = {
                    e.get("id"): e.get("position")
                    for e in snap.get("players") or []
                    if isinstance(e, dict)}
                players.sort(key=lambda p: (
                    position.get(p.player_id) is None,
                    position.get(p.player_id) or 0))
            except Exception:
                pass
        return players

    def _default_target_locked(self, room: _Room) -> str | None:
        targets = self._ordered_targets_locked(room)
        return targets[0].player_id if targets else None

    def _spectating_message_locked(self, client: _Client, room: _Room,
                                   reason: str) -> dict | None:
        """Mensagem ``spectating`` (chamar com ``room.lock`` adquirido)."""
        targets = self._ordered_targets_locked(room)
        if not targets:
            return None
        ids = [p.player_id for p in targets]
        if client.spectating_id not in ids:
            client.spectating_id = ids[0]
        index = ids.index(client.spectating_id)
        target_client = targets[index]
        snapshot = None
        entry = None
        if room.state == "racing" and room.race is not None:
            try:
                snapshot = self._enrich_snapshot(room, room.race.snapshot())
                entry = next((e for e in snapshot.get("players") or []
                              if isinstance(e, dict)
                              and e.get("id") == client.spectating_id), None)
            except Exception:
                log.exception("Snapshot do espectador falhou")
                snapshot = None
        target = {
            "id": target_client.player_id,
            "name": target_client.name,
            "position": entry.get("position") if entry else index + 1,
            "lap": entry.get("lap") if entry else None,
            "speed": entry.get("speed") if entry else None,
            "distance": entry.get("distance") if entry else None,
            "finished": bool(entry.get("finished")) if entry else False,
            "connected": target_client.connected,
        }
        message_text = f"Assistindo {target['name']}"
        if target["position"] is not None:
            message_text += f", posição {target['position']} de {len(targets)}"
        if target["lap"] is not None:
            message_text += f", volta {target['lap']} de {room.laps}"
        message_text += "."
        queue_position = room.queue_position(client)
        if queue_position is not None:
            message_text += (f" Você está na posição {queue_position} "
                             "da fila para jogar.")
        return {
            "type": "spectating",
            "code": room.code,
            "role": "spectator",
            "wants_player": client.wants_player,
            "queue_position": queue_position,
            "spectating_id": client.spectating_id,
            "target": target,
            "target_index": index,
            "target_number": index + 1,
            "target_count": len(targets),
            "snapshot": snapshot,
            "reason": reason,
            "message": message_text,
            "label": message_text,
        }

    def _send_spectating(self, client: _Client, room: _Room,
                         reason: str) -> bool:
        with room.lock:
            message = self._spectating_message_locked(client, room, reason)
        if message is None:
            return False
        client.send(message)
        return True

    def _on_spectate(self, client: _Client, message: dict) -> None:
        """Alterna o piloto assistido: ``direction`` ou ``target_id``.

        Sem campos, só confirma quem está sendo assistido. A resposta
        ``spectating`` traz alvo, posição/volta, snapshot atual e um
        texto pronto para falar (acessibilidade no cliente futuro).
        """
        room = client.room
        if room is None or client.role != "spectator":
            client.send_error("Você não está assistindo a uma corrida.",
                              code="not_spectator")
            return
        direction = message.get("direction", message.get("action"))
        target_id = message.get("target_id", message.get("player_id"))
        if direction is not None and direction not in ("next", "previous",
                                                       "prev"):
            client.send_error('Direção inválida: use "next" ou '
                              '"previous".', code="invalid_direction")
            return
        if not self._action_ok(client, "spectate", limit=10):
            client.send_error("Troca de piloto rápida demais; aguarde "
                              "um instante.", code="rate_limited")
            return
        previous_target = client.spectating_id
        with room.lock:
            targets = self._ordered_targets_locked(room)
            if not targets:
                error = ("Não há piloto para assistir nesta sala.",
                         "no_players")
                reply = None
            elif target_id is not None:
                ids = [p.player_id for p in targets]
                if target_id not in ids:
                    error = ("Esse piloto não está nesta corrida.",
                             "target_not_found")
                    reply = None
                else:
                    client.spectating_id = target_id
                    error = None
                    reply = self._spectating_message_locked(
                        client, room, reason="selected")
            else:
                ids = [p.player_id for p in targets]
                current = (ids.index(client.spectating_id)
                           if client.spectating_id in ids else 0)
                if direction == "next":
                    current = (current + 1) % len(ids)
                elif direction in ("previous", "prev"):
                    current = (current - 1) % len(ids)
                client.spectating_id = ids[current]
                error = None
                reply = self._spectating_message_locked(
                    client, room, reason="switched" if direction
                    else "current")
        if error is not None:
            client.send_error(error[0], code=error[1])
            return
        if client.spectating_id != previous_target:
            self._touch_room(room)
        client.send(reply)

    def _on_ready(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None:
            client.send_error("Você não está em uma sala.",
                              code="not_in_room")
            return
        if client.role == "spectator":
            client.send_error(
                "Espectador não marca pronto; "
                + ("você está na fila e entra no lobby como jogador "
                   "quando abrir vaga."
                   if client.wants_player else
                   "você entrou só para assistir e não está na fila "
                   "para jogar."),
                code="spectator_cannot_ready")
            return
        if "ready" in message:
            ready = _parse_bool(message.get("ready"))
            if ready is None:
                client.send_error('ready inválido: use true ou false.',
                                  code="invalid_ready")
                return
        else:
            ready = True
        # Alternar ready gera broadcast p/ a sala: 10 em 10 s é
        # folga p/ apertar de verdade, sem churn de broadcast
        # (que ainda é coalescido em _broadcast_room).
        if not self._action_ok(client, "ready", limit=10, window=10.0):
            client.send_error("Pronto alternado rápido demais; "
                              "aguarde um instante.",
                              code="rate_limited")
            return
        with room.lock:
            changed = client.ready != ready
            client.ready = ready
            info = room.info() if not changed else None
        if changed:
            self._touch_room(room)
            self._broadcast_room(room)
        else:
            # Sem mudança: confirma só para quem pediu, sem
            # broadcast p/ a sala inteira a cada repetição.
            client.send({"type": "room_update", "room": info})

    def _on_leave(self, client: _Client, message: dict) -> None:
        # Confirma com {"type":"left"} (rodada 4): o close() do
        # NetClient só assume a vaga liberada com esta confirmação;
        # sem ela, ele parte para o abandon_resume autenticado em
        # vez de presumir que o leave pousou. A conexão continua
        # aberta e o jogador pode criar/entrar em outra sala.
        room = client.room
        if room is not None and client.player_id is not None:
            hashes = {h for h in (client.resume_token_hash,
                                  client.prev_resume_token_hash) if h}
            code, player_id = room.code, client.player_id
            self._remove_from_room(client)
            # Tombstone: abandon/resume em voo com esses tokens não
            # ressuscita a vaga; abandon repetido responde left.
            self._add_tombstone(code, player_id, hashes)
        else:
            self._remove_from_room(client)
        client.send({"type": "left"})

    def _on_ping(self, client: _Client, message: dict) -> None:
        # Devolve o carimbo do cliente (ele mede o RTT/latência) e o
        # relógio do servidor (diagnóstico de relógios dessincronizados).
        pong = {"type": "pong"}
        stamp = message.get("t")
        if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) \
                and math.isfinite(float(stamp)):
            pong["t"] = stamp
            pong["server_time_ms"] = round(time.time() * 1000)
        client.send(pong)

    def _on_input(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None or client.role == "spectator":
            return  # fora de sala/espectador: ignorado, sem spam de erro
        now = time.monotonic()
        times = client.input_times
        while times and times[0] <= now - 1.0:
            times.popleft()
        if len(times) >= MAX_INPUTS_PER_SECOND:
            return  # flood de input: excesso descartado em silêncio
        seq = message.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool):
            if (client.last_input_seq is not None
                    and seq <= client.last_input_seq):
                return  # input repetido/replay: não reaplica comando
            client.last_input_seq = seq
        times.append(now)
        cleaned = {
            "steer": _clean_steer(message.get("steer", 0.0)),
            "accelerate": _clean_bool(message.get("accelerate", False)),
            "brake": _clean_bool(message.get("brake", False)),
            "use_item": _clean_bool(message.get("use_item", False)),
            "drift": _clean_bool(message.get("drift", False)),
        }
        with room.lock:
            # use_item é "apertou o botão": fica pendente até o próximo tick
            # mesmo que um input seguinte (sem item) chegue antes dele.
            cleaned["use_item"] = (cleaned["use_item"]
                                   or client.input["use_item"])
            client.input = cleaned
            client.last_input_at = time.monotonic()

    # -- corrida -----------------------------------------------------------

    def _enrich_snapshot(self, room: _Room, snapshot: object,
                         now: float | None = None,
                         finished: bool = False) -> dict:
        """Snapshot da corrida + dados da sala que o convidado precisa.

        Acrescenta ``track_index``/``laps``/``difficulty`` (a pista e as
        voltas escolhidas pelo anfitrião), o prazo de DNF restante e a
        marca ``dnf`` de cada jogador. Não altera o dicionário original.
        Chamar com ``room.lock`` adquirido (lê ``dnf_ids``/prazo).
        """
        if not isinstance(snapshot, dict):
            snapshot = {"state": "finished", "countdown": 0,
                        "time": 0, "players": []}
        enriched = dict(snapshot)
        # Floats arredondados: snapshot menor no fio (e mais barato de
        # serializar a 20 Hz) sem perder precisão útil para o cliente.
        for key in ("time", "countdown"):
            if isinstance(enriched.get(key), float):
                enriched[key] = round(enriched[key], 3)
        enriched["seq"] = room.snapshot_seq
        enriched["server_time_ms"] = round(time.time() * 1000)
        enriched["track_index"] = room.track_index
        enriched["laps"] = room.laps
        enriched["difficulty"] = room.difficulty
        enriched["code"] = room.code
        enriched["dnf_timeout"] = self.dnf_timeout
        if finished or room.finish_deadline is None:
            enriched["finish_deadline_in"] = None
        else:
            moment = time.monotonic() if now is None else now
            enriched["finish_deadline_in"] = round(max(
                0.0, room.finish_deadline - moment), 3)
        players = []
        for entry in snapshot.get("players") or []:
            if isinstance(entry, dict):
                entry = dict(entry)
                entry["dnf"] = entry.get("id") in room.dnf_ids
                for key in ("distance", "lateral", "speed"):
                    if isinstance(entry.get(key), float):
                        entry[key] = round(entry[key], 3)
            players.append(entry)
        enriched["players"] = players
        pools = []
        for entry in snapshot.get("pools") or []:
            if isinstance(entry, dict):
                entry = dict(entry)
                for key in ("distance", "lateral", "age"):
                    if isinstance(entry.get(key), float):
                        entry[key] = round(entry[key], 3)
            pools.append(entry)
        enriched["pools"] = pools
        return enriched

    def _on_start(self, client: _Client, message: dict) -> None:
        room = client.room
        if room is None:
            client.send_error("Você não está em uma sala.",
                              code="not_in_room")
            return
        promoted: list[_Client] = []
        with room.lock:
            # Fila online primeiro: se há vaga, quem esperava entra
            # de jogador nesta corrida, não fica assistindo com vaga
            # livre. Admin inválido/ausente é reparado p/ o jogador
            # online mais antigo (nunca offline).
            if room.state != "racing":
                promoted = self._promote_queued_locked(room)
                self._ensure_admin_locked(room)
            if client.role == "spectator":
                error = ("Espectador não inicia a corrida; só o admin "
                         "da sala inicia.", "spectator_cannot_start")
            elif client.player_id != room.host_id:
                error = ("Somente o admin da sala pode iniciar a "
                         "corrida.", "not_admin")
            elif room.state == "racing":
                error = ("A corrida já está em andamento.",
                         "race_in_progress")
            elif not room.players:
                error = ("É preciso pelo menos 1 jogador para iniciar.",
                         "no_players")
            else:
                error = None
            if error is None:
                tracks = get_tracks()
                if not 0 <= room.track_index < len(tracks):
                    error = ("A pista desta sala não está mais "
                             "disponível.", "track_unavailable")
            if error is not None:
                tick = None
                players = spectators = []
                queue_positions = {}
                snapshot = None
            else:
                race = OnlineRace(tracks[room.track_index],
                                  laps=room.laps,
                                  difficulty=room.difficulty)
                now = time.monotonic()
                for player in room.players:
                    race.add_player(
                        player.player_id, player.name,
                        getattr(player, "vehicle", "carro"))
                    player.input = dict(_NEUTRAL_INPUT)
                    player.last_input_at = now
                race.start()
                room.race = race
                room.state = "racing"
                room.closed = False
                room.race_started_at = now
                room.finish_times = {}
                room.finish_deadline = None
                room.dnf_ids = set()
                room.finished_entries = {}
                room.dnf_entries = {}
                room.last_results = None
                room.last_snapshot = None
                room.last_dnf = []
                room.snapshot_seq = 0
                snapshot = self._enrich_snapshot(
                    room, race.snapshot(), now=now)
                players = list(room.players)
                spectators = list(room.spectators)
                queue_positions = {
                    id(s): room.queue_position(s) for s in spectators}
                for spectator in spectators:
                    if spectator.spectating_id not in {
                            p.player_id for p in players}:
                        spectator.spectating_id = (
                            self._default_target_locked(room))
                room.race_generation += 1
                tick = threading.Thread(
                    target=self._tick_loop,
                    args=(room, room.race_generation),
                    name=f"kart-tick-{room.code}", daemon=True)
                room.tick_thread = tick
                self._touch_room_locked(room)  # racing: cancela o TTL
            if promoted and error is not None:
                self._touch_room_locked(room)
        self._announce_promotions(room, promoted, broadcast=False)
        if error is not None:
            if promoted:
                self._broadcast_room(room)
            client.send_error(error[0], code=error[1])
            return
        log.info("Corrida iniciada na sala %s com %d jogador(es)",
                 room.code, len(players))
        # Imediato (sem coalescer): room_update racing vem antes do
        # race_started, como o protocolo anuncia.
        self._broadcast_room(room, force=True)
        started = _dumps({"type": "race_started", "snapshot": snapshot})
        for player in players:
            player.send_bytes(started)
        for spectator in spectators:
            spectator.send({
                "type": "race_started", "snapshot": snapshot,
                "role": "spectator",
                "wants_player": spectator.wants_player,
                "queue_position": queue_positions.get(id(spectator)),
                "spectating_id": spectator.spectating_id})
            self._send_spectating(spectator, room, reason="race_started")
        tick.start()

    def _tick_loop(self, room: _Room, generation: int) -> None:
        """Tick a 20 Hz com passo fixo e recuperação de atraso.

        O tempo decorrido entra num acumulador e cada tick consome um
        período (``dt`` fixo de 1/20 s). Se o ``sleep`` acordar tarde —
        sistema carregado, escalonador com granularidade grossa, pausa
        da VM — os ticks atrasados são executados em seguida (até
        ``MAX_CATCHUP_TICKS`` por vez), então a taxa média do broadcast
        continua 20 Hz em vez de cair para a taxa de acordada do sleep.
        Atraso maior que o teto é descartado (a simulação atrasa um
        pouco em relação ao relógio, sem "teleportar" nem entrar em
        espiral de recuperação).
        """
        period = 1.0 / TICK_HZ
        last = time.monotonic()
        accumulator = period  # primeiro tick imediato, como antes
        while not self._stopping.is_set():
            now = time.monotonic()
            accumulator += min(max(now - last, 0.0),
                               period * MAX_CATCHUP_TICKS)
            last = now
            steps = 0
            while accumulator >= period and steps < MAX_CATCHUP_TICKS:
                if not self._tick_once(room, period, generation):
                    return  # corrida terminou/abandonada ou sala fechada
                accumulator -= period
                steps += 1
            if accumulator >= period:
                accumulator = 0.0  # atraso excessivo: ressincroniza
            wait = period - accumulator
            if wait > 0:
                time.sleep(wait)

    def _tick_once(self, room: _Room, dt: float,
                   generation: int) -> bool:
        """Um passo da simulação + broadcast. False = parar a thread."""
        deadline_event = False
        dnf_forced = False
        race_timed_out = False
        # Sala sem jogadores com fila offline em graça (o tick
        # enxergou antes de _remove_from_room tratar): reabre o
        # lobby preservando a vaga offline E promovendo/mantendo
        # quem está online na fila — ninguém é ejetado perdendo o
        # lugar. Tratado fora do lock principal p/ poder anunciar.
        empty_promoted: list[_Client] | None = None
        empty_retargeted: list[_Client] = []
        with room.lock:
            if (not room.closed and room.state == "racing"
                    and room.race is not None
                    and generation == room.race_generation
                    and not room.players
                    and any(s.wants_player and not self._is_online(s)
                            for s in room.spectators)):
                self._abandon_race_locked(room)
                empty_promoted = self._promote_queued_locked(room)
                self._ensure_admin_locked(room)
                valid_ids = {p.player_id for p in room.players}
                for spectator in room.spectators:
                    if spectator.spectating_id not in valid_ids:
                        spectator.spectating_id = (
                            self._default_target_locked(room))
                        if (spectator.spectating_id is not None
                                and self._is_online(spectator)):
                            empty_retargeted.append(spectator)
                self._transfer_room_quota_locked(room)
                self._touch_room_locked(room)
        if empty_promoted is not None:
            self._announce_promotions(room, empty_promoted,
                                      broadcast=False)
            self._broadcast_room(room)
            for spectator in empty_retargeted:
                self._send_spectating(spectator, room,
                                      reason="target_left")
            return False
        with room.lock:
            if (room.closed or room.state != "racing"
                    or room.race is None
                    or generation != room.race_generation):
                return False
            race = room.race
            players = list(room.players)
            spectators = list(room.spectators)
            promoted: list[_Client] = []
            queue_positions: dict[int, int | None] = {
                id(s): room.queue_position(s) for s in spectators}
            retargeted: list[_Client] = []
            if not players:
                # Normalmente _remove_from_room já tratou a saída do
                # último jogador; se o tick enxergar a sala vazia,
                # fila offline em graça preserva a sala no lobby
                # (nunca fecha por baixo da vaga offline).
                if any(s.wants_player and not self._is_online(s)
                       for s in spectators):
                    self._abandon_race_locked(room)
                    self._touch_room_locked(room)
                else:
                    room.closed = True
                return False
            now = time.monotonic()
            inputs = {}
            for player in players:
                if not player.connected:
                    player.input = dict(_NEUTRAL_INPUT)  # caiu: kart neutro
                if (self.input_timeout is not None
                        and now - player.last_input_at > self.input_timeout):
                    # Parou de enviar comando: volta ao neutro em vez de
                    # repetir o último input para sempre.
                    player.input = dict(_NEUTRAL_INPUT)
                inputs[player.player_id] = dict(player.input)
                player.input["use_item"] = False  # consumido neste tick
            try:
                # Física em passo fixo de 1/60 s (rodada 4): o tick de
                # broadcast é 20 Hz (dt=0,05), mas OnlineRace.update
                # decompõe em subpassos de <= 1/60 por dentro -- mesma
                # física do solo a 60 FPS e dos testes.
                events_by_player = race.update(dt, inputs) or {}
                snapshot = race.snapshot()
            except Exception:
                log.exception("Erro na simulação da sala %s", room.code)
                snapshot = {"state": "finished", "countdown": 0,
                            "time": 0, "players": []}
                events_by_player = {}
            if isinstance(events_by_player, dict):
                self._record_finish_times(room, events_by_player, snapshot)
            room.snapshot_seq += 1
            snap_players = (snapshot.get("players")
                            if isinstance(snapshot, dict) else None) or []
            finished_all = self._is_finished(snapshot)
            any_finished = any(isinstance(p, dict) and p.get("finished")
                               for p in snap_players)
            # Retém o resultado de quem terminou: se ele desconectar,
            # continua nos resultados finais mesmo fora da corrida.
            for entry in snap_players:
                if (isinstance(entry, dict) and entry.get("finished")
                        and entry.get("id") is not None):
                    room.finished_entries.setdefault(entry["id"], {
                        "id": entry["id"],
                        "name": entry.get("name") or "Jogador",
                        "position": entry.get("position"),
                        "time": room.finish_times.get(entry["id"]),
                        "dnf": False,
                    })
            if not finished_all and self.dnf_timeout is not None:
                if room.finish_deadline is None and any_finished:
                    # Primeiro chegou: começa o prazo dos restantes.
                    room.finish_deadline = now + self.dnf_timeout
                    deadline_event = True
                elif (room.finish_deadline is not None
                        and now >= room.finish_deadline):
                    # Vale mesmo se quem terminou já desconectou: o
                    # prazo não depende de ele continuar na corrida.
                    dnf_forced = True
            if (not finished_all and not dnf_forced
                    and self.race_timeout is not None
                    and room.race_started_at is not None
                    and now - room.race_started_at
                    >= self.race_timeout):
                # Duração máxima: corrida que ninguém termina (AFK,
                # kart parado) não segura sala/tick para sempre.
                dnf_forced = True
                race_timed_out = True
            if dnf_forced:
                room.dnf_ids = {p.get("id") for p in snap_players
                                if isinstance(p, dict)
                                and not p.get("finished")}
                snapshot = dict(snapshot)
                snapshot["state"] = "finished"
            finished = finished_all or dnf_forced
            if finished:
                room.state = "finished"
                room.race_started_at = None
                for player in players:
                    player.ready = False  # revanche pede ready de novo.
                # Fila de promoção: online em ordem de entrada,
                # offline pulado, voluntário fica assistindo. Quem
                # não couber segue na fila da próxima vaga/corrida.
                promoted = self._promote_queued_locked(room)
                # Revanche não fica refém de admin offline: migra
                # para o jogador online mais antigo (promovido pode
                # assumir se for o único online).
                self._ensure_admin_locked(room, migrate_offline=True)
                queue_positions = {
                    id(s): room.queue_position(s) for s in spectators}
                self._touch_room_locked(room)  # finished: TTL volta
            else:
                # Alvo saiu da corrida: troca p/ o líder e avisa.
                valid_ids = {p.player_id for p in players}
                for spectator in spectators:
                    if spectator.spectating_id not in valid_ids:
                        spectator.spectating_id = (
                            self._default_target_locked(room))
                        retargeted.append(spectator)
            snapshot = self._enrich_snapshot(room, snapshot, now=now,
                                             finished=finished)
            finish_times = dict(room.finish_times)
            dnf_ids = set(room.dnf_ids)
            finished_entries = dict(room.finished_entries)
            dnf_entries = dict(room.dnf_entries)
            results = None
            if finished:
                # Calcula e guarda já dentro do lock: uma retomada
                # (resume) entre o fim e o broadcast encontra os
                # resultados prontos, nunca um "finished" vazio.
                results = self._results(snapshot, players, finish_times,
                                        dnf_ids, finished_entries,
                                        dnf_entries)
                room.last_results = results
                room.last_snapshot = snapshot
                room.last_dnf = sorted(
                    {r["id"] for r in results if r.get("dnf")})
        if generation != room.race_generation:
            # Corrida abandonada (último jogador saiu com fila
            # offline) enquanto este tick enviava: não entrega
            # state obsoleto nem simula a corrida seguinte.
            return False
        if not isinstance(events_by_player, dict):
            events_by_player = {}
        global_events = events_by_player.get("_global") or []
        if not isinstance(global_events, list):
            global_events = [global_events]
        global_events = list(global_events)
        if deadline_event:
            global_events.append(
                ["finish_deadline", {"seconds": self.dnf_timeout}])
        if dnf_forced:
            global_events.append(
                ["dnf_timeout", {"dnf": sorted(dnf_ids),
                                 "seconds": (self.race_timeout
                                             if race_timed_out
                                             else self.dnf_timeout),
                                 "reason": ("race_timeout"
                                            if race_timed_out
                                            else "finish_deadline")}])
        positions = {p.get("id"): p.get("position")
                     for p in snapshot.get("players") or []
                     if isinstance(p, dict)}
        # O snapshot é o mesmo para todos: serializa uma vez e monta a
        # mensagem de cada jogador só com os eventos dele. Antes, cada
        # jogador pagava dois dumps completos do snapshot por tick.
        snapshot_json = _dumps(snapshot)[:-1]  # sem o newline final
        for player in players:
            own = events_by_player.get(player.player_id) or []
            if not isinstance(own, list):
                own = [own]
            own = list(own)
            if dnf_forced and player.player_id in dnf_ids:
                own.append(["dnf", {
                    "position": positions.get(player.player_id),
                    "reason": ("race_timeout" if race_timed_out
                               else "timeout")}])
            events_json = _dumps(own + global_events)[:-1]
            player.send_bytes(
                b'{"type": "state", "snapshot": ' + snapshot_json
                + b', "events": ' + events_json + b"}\n")
        for spectator in spectators:
            # Eventos do piloto assistido + globais: é o que o cliente
            # futuro narra (curva/item/posição daquele piloto).
            own = events_by_player.get(spectator.spectating_id) or []
            if not isinstance(own, list):
                own = [own]
            events_json = _dumps(list(own) + global_events)[:-1]
            spectator.send_bytes(
                b'{"type": "state", "role": "spectator", '
                b'"wants_player": '
                + _dumps(spectator.wants_player)[:-1]
                + b', "queue_position": '
                + _dumps(queue_positions.get(id(spectator)))[:-1]
                + b', "spectating_id": '
                + _dumps(spectator.spectating_id)[:-1]
                + b', "snapshot": ' + snapshot_json
                + b', "events": ' + events_json + b"}\n")
        for spectator in retargeted:
            self._send_spectating(spectator, room, reason="target_left")
        if not finished:
            # Watchdog half-open na corrida: quem some sem fechar o
            # socket para de mandar input/ping; 15 s de silêncio
            # derruba a conexão e a vaga entra na graça (retomada
            # com token), sem esperar o idle_timeout com o
            # kart neutro segurando a corrida/sala.
            for player in players + spectators:
                if (player.connected
                        and now - player.last_seen
                        > RACE_SILENCE_TIMEOUT):
                    log.info("Cliente %s derrubado: silêncio de %.0fs "
                             "durante a corrida (half-open?).",
                             player.addr, now - player.last_seen)
                    player.close(force=True)
            # Cliente que parou de ler: a janela TCP dele fecha e os
            # estados param de sair. Corta logo (janela fechada por
            # ~0,25 s), sem esperar o send_timeout do envio bloqueado;
            # a remoção da sala e o room_update acontecem na thread de
            # leitura dele, como numa desconexão comum.
            for player in players + spectators:
                if _peer_window_closed(player.sock):
                    player._closed_window_ticks += 1
                    if player._closed_window_ticks >= 5:
                        log.info("Cliente %s desconectado: parou de ler "
                                 "(janela TCP fechada).", player.addr)
                        player.cut_by_server = True
                        player.close(force=True)
                else:
                    player._closed_window_ticks = 0
        if finished:
            log.info("Corrida encerrada na sala %s%s", room.code,
                     " (DNF por prazo)" if dnf_forced else "")
            finished_msg = _dumps({"type": "race_finished",
                                   "results": results,
                                   "snapshot": snapshot,
                                   "dnf": sorted(
                                       {r["id"] for r in results
                                        if r.get("dnf")})})
            for player in players:
                player.send_bytes(finished_msg)
            for spectator in spectators:
                spectator.send({
                    "type": "race_finished", "results": results,
                    "snapshot": snapshot,
                    "dnf": sorted({r["id"] for r in results
                                   if r.get("dnf")}),
                    "wants_player": spectator.wants_player,
                    "queue_position": queue_positions.get(id(spectator)),
                    "role": ("player" if spectator in promoted
                             else "spectator")})
            for spectator in promoted:
                spectator.send({
                    "type": "role_changed", "code": room.code,
                    "role": "player", "is_spectator": False,
                    "is_host": spectator.player_id == room.host_id,
                    "is_admin": spectator.player_id == room.host_id,
                    "queue_position": None,
                    "message": ("A corrida acabou e você entrou no "
                                "lobby como jogador. Aguarde o admin "
                                "iniciar a revanche.")})
            # Imediato: lobby da revanche logo após race_finished.
            self._broadcast_room(room, force=True)
            return False
        return True

    @staticmethod
    def _is_finished(snapshot: object) -> bool:
        if not isinstance(snapshot, dict):
            return False
        if snapshot.get("state") == "finished":
            return True
        players = snapshot.get("players")
        return (isinstance(players, list) and bool(players)
                and all(isinstance(p, dict) and p.get("finished")
                        for p in players))

    @staticmethod
    def _record_finish_times(room: _Room, events_by_player: dict,
                             snapshot: object) -> None:
        """Guarda o tempo de chegada de cada jogador (chamar com o lock).

        A corrida avisa a chegada com o evento ``("finished",
        {"position": ..., "time": ...})`` para o próprio jogador; o
        snapshot só diz ``finished: true``, sem o tempo.
        """
        for player_id, events in events_by_player.items():
            if player_id == "_global" or not isinstance(events, list):
                continue
            for event in events:
                if (isinstance(event, (list, tuple)) and len(event) >= 2
                        and event[0] == "finished"
                        and isinstance(event[1], dict)
                        and isinstance(event[1].get("time"), (int, float))):
                    room.finish_times.setdefault(player_id,
                                                 float(event[1]["time"]))
        # Reserva: jogador marcado como finished no snapshot sem evento
        # aproveitável fica com o tempo atual da corrida.
        if isinstance(snapshot, dict) and isinstance(
                snapshot.get("time"), (int, float)):
            for entry in snapshot.get("players") or []:
                if (isinstance(entry, dict) and entry.get("finished")
                        and entry.get("id") is not None):
                    room.finish_times.setdefault(entry["id"],
                                                 float(snapshot["time"]))

    @staticmethod
    def _results(snapshot: object, players: list[_Client],
                 finish_times: dict | None = None,
                 dnf_ids: set | frozenset = frozenset(),
                 finished_entries: dict | None = None,
                 dnf_entries: dict | None = None) -> list[dict]:
        finish_times = finish_times or {}
        names = {p.player_id: p.name for p in players}
        entries = []
        snap_players = (snapshot.get("players")
                        if isinstance(snapshot, dict) else None)
        if isinstance(snap_players, list):
            for entry in snap_players:
                if not isinstance(entry, dict):
                    continue
                dnf = bool(entry.get("dnf")) or entry.get("id") in dnf_ids
                finish_time = finish_times.get(entry.get("id"))
                for key in ("finish_time", "time", "total_time"):
                    if finish_time is not None:
                        break
                    if isinstance(entry.get(key), (int, float)):
                        finish_time = float(entry[key])
                        break
                if finish_time is None and isinstance(
                        snapshot.get("time"), (int, float)):
                    finish_time = float(snapshot["time"])
                entries.append({
                    "id": entry.get("id"),
                    "name": entry.get("name") or names.get(entry.get("id"),
                                                           "Jogador"),
                    "position": entry.get("position"),
                    # DNF não terminou: sem tempo de chegada.
                    "time": (None if dnf or finish_time is None
                             else round(finish_time, 3)),
                    "dnf": dnf,
                    "_distance": entry.get("distance"),
                })
        # Quem terminou e desconectou não está mais no snapshot, mas
        # continua nos resultados com a posição/tempo da chegada.
        seen = {e["id"] for e in entries}
        retained_all = dict(dnf_entries or {})
        retained_all.update(finished_entries or {})
        for player_id, retained in retained_all.items():
            if player_id not in seen:
                entry = dict(retained)
                if isinstance(entry.get("time"), (int, float)):
                    entry["time"] = round(float(entry["time"]), 3)
                entry["_distance"] = entry.pop("distance", None)
                entries.append(entry)
        if not entries:  # snapshot inesperado: usa a ordem da sala
            entries = [{"id": p.player_id, "name": p.name,
                        "position": i + 1, "time": None, "dnf": False,
                        "_distance": None}
                       for i, p in enumerate(players)]
        # Quem terminou vem antes, ordenado pelo tempo de chegada (a
        # posição no snapshot muda quando alguém sai da corrida); entre
        # DNF, vale a posição na pista no momento do corte.
        def order(entry: dict) -> tuple:
            if entry["dnf"]:
                # Entre DNF vale quem foi mais longe na pista (quem
                # saiu no meio guarda a distância da saída); posição
                # do snapshot só desempata quem não tem distância.
                distance = entry.get("_distance")
                if isinstance(distance, (int, float)):
                    return (True, 0, -float(distance))
                return (True, 1, float(entry["position"] or 0))
            if entry["time"] is not None:
                return (False, 0, float(entry["time"]))
            return (False, 1, float(entry["position"] or 0))
        entries.sort(key=order)
        for index, entry in enumerate(entries):
            entry["position"] = index + 1
            entry.pop("_distance", None)
        return entries

    # -- saída / desconexão ------------------------------------------------

    @staticmethod
    def _abandon_race_locked(room: _Room) -> None:
        """Corrida sem jogadores volta p/ o lobby (com ``room.lock``).

        Usado quando o último jogador sai no meio da corrida mas a
        fila offline em graça preserva a sala: não há corrida p/
        assistir nem resultado p/ entregar a quem estava na fila,
        então a sala reabre como lobby limpo e quem retomar promove
        a jogador/admin. A thread de tick percebe ``state`` fora de
        ``racing`` e para sozinha.
        """
        room.state = "lobby"
        room.race = None
        room.race_started_at = None
        room.finish_deadline = None
        room.finish_times = {}
        room.dnf_ids = set()
        room.finished_entries = {}
        room.dnf_entries = {}
        room.last_results = None
        room.last_snapshot = None
        room.last_dnf = []
        room.host_id = None
        room.race_generation += 1  # invalida o tick da corrida morta

    def _transfer_room_quota_locked(self, room: _Room) -> None:
        """Cota ``max_rooms_per_ip`` segue quem ficou (com o lock).

        Se o responsável atual (criador ou herdeiro anterior) não
        está mais na sala, a sala passa a contar contra o admin
        atual — ou, sem admin, o jogador/espectador mais antigo que
        restou. Sem isto, o criador que saiu continuava bloqueado
        por uma sala dos outros; só limpar a cota, por outro lado,
        abriria brecha p/ um IP criar salas, entregar p/ uma
        segunda conexão e criar mais.
        """
        participants = room.participants()
        if not participants:
            return
        if any(p.player_id == room.creator_id for p in participants):
            return  # responsável continua na sala: cota é dele
        target = next(
            (p for p in room.players if p.player_id == room.host_id),
            None)
        if target is None:
            target = (room.players or room.spectators)[0]
        room.creator_id = target.player_id
        room.creator_ip = self._client_ip(target)

    def _remove_from_room(self, client: _Client,
                          broadcast: bool = True) -> tuple | None:
        """Remove da sala (leave, graça expirada, corte, abandono).

        Depois da remoção, fora de corrida, a fila de promoção é
        atendida na hora (online em ordem, offline pulado) — vaga
        aberta não fica esperando recém-chegado furar a fila — e o
        admin, se saiu, migra para o jogador ONLINE mais antigo
        (nunca offline; sem online, fica vago p/ próximo online).
        Sem jogadores: se a fila online promove alguém (lobby/
        finished), a sala sobrevive com o promovido de admin; se
        resta fila offline em graça, a sala espera a graça
        (retomada ainda pode promover) — inclusive no meio da
        corrida, que é abandonada de volta ao lobby em vez de a
        vaga offline perder a sala sem aviso, e a fila online
        promove/mantém o lugar no lobby reaberto; senão fecha e avisa
        quem assistia (room_closed falável). Se quem saiu era o
        responsável pela cota de salas por IP, ela passa p/ quem
        ficou de admin/participante mais antigo. Com
        ``broadcast=False`` devolve (sala, promovidos,
        retargeted, órfãos, restou_alguém) p/ quem chamou
        anunciar depois de soltar os locks que segura (o
        abandon fazia o broadcast dentro do lock da vaga:
        envio/shutdown de cliente lento segurava a vaga).
        """
        room = client.room
        if room is None:
            return None
        client.room = None
        delete_room = False
        orphaned_spectators: list[_Client] = []
        retargeted: list[_Client] = []
        promoted: list[_Client] = []
        remaining: list[_Client] = []
        with room.lock:
            was_spectator = client in room.spectators
            was_player = client in room.players
            if was_spectator:
                room.spectators.remove(client)
            elif was_player:
                room.players.remove(client)
                if (room.race is not None and room.state == "racing"
                        and client.player_id is not None):
                    # Retém o resultado de quem sai no meio: terminou ->
                    # posição/tempo; não terminou (graça expirada, leave,
                    # corte) -> DNF com a distância alcançada. Sem isto
                    # ele simplesmente sumia dos resultados finais.
                    try:
                        snap = room.race.snapshot()
                        mine = next(
                            (e for e in snap.get("players") or []
                             if isinstance(e, dict)
                             and e.get("id") == client.player_id), None)
                    except Exception:
                        mine = None
                    if mine is not None and mine.get("finished"):
                        room.finished_entries.setdefault(client.player_id, {
                            "id": client.player_id, "name": client.name,
                            "position": mine.get("position"),
                            "time": room.finish_times.get(
                                client.player_id,
                                getattr(room.race, "time", None)),
                            "dnf": False})
                    elif mine is not None:
                        room.dnf_entries.setdefault(client.player_id, {
                            "id": client.player_id, "name": client.name,
                            "position": mine.get("position"),
                            "time": None, "dnf": True,
                            "distance": mine.get("distance")})
                    try:
                        room.race.remove_player(client.player_id)
                    except Exception:
                        log.exception("Erro ao remover jogador da corrida")
                if room.host_id == client.player_id:
                    room.host_id = None  # _ensure_admin escolhe online
            else:
                # Conexão antiga já substituída por uma retomada (ou
                # remoção repetida): não mexe em kart/admin da vaga
                # atual. Sem esta guarda, o timer de graça disparando
                # logo após um resume removia o kart de quem acabou
                # de reconectar e migrava o admin.
                return None
            # Fila primeiro (fora de corrida), depois admin online.
            promoted = self._promote_queued_locked(room)
            self._ensure_admin_locked(room)
            # Quem assistia quem saiu (ou alvo que virou inválido)
            # passa a assistir o líder/promovido.
            valid_ids = {p.player_id for p in room.players}
            for spectator in room.spectators:
                if spectator.spectating_id not in valid_ids:
                    spectator.spectating_id = (
                        self._default_target_locked(room))
                    if spectator.spectating_id is not None:
                        retargeted.append(spectator)
            remaining = room.participants()
            if not room.players and not room.spectators:
                room.closed = True
                delete_room = True
                remaining = []
            elif not room.players:
                if any(s.wants_player and not self._is_online(s)
                       for s in room.spectators):
                    # Fila offline em graça: sala espera a graça/TTL
                    # (quem retomar promove). Vale também no meio
                    # da corrida: a corrida abandonada volta p/ o
                    # lobby e a vaga offline é preservada. Quem
                    # está ONLINE na fila não é mais ejetado com
                    # room_closed perdendo o lugar: no lobby
                    # reaberto ele promove a jogador/admin na ordem
                    # da fila (offline pulado, como sempre) e quem
                    # não couber — ou é espectador voluntário —
                    # fica na sala assistindo/na fila, sem perder
                    # a vez p/ recém-chegado.
                    if room.state == "racing":
                        self._abandon_race_locked(room)
                    promoted.extend(self._promote_queued_locked(room))
                    self._ensure_admin_locked(room)
                    valid_ids = {p.player_id for p in room.players}
                    for spectator in room.spectators:
                        if spectator.spectating_id not in valid_ids:
                            spectator.spectating_id = (
                                self._default_target_locked(room))
                            if (spectator.spectating_id is not None
                                    and self._is_online(spectator)
                                    and spectator not in retargeted):
                                retargeted.append(spectator)
                    remaining = room.participants()
                else:
                    # Sem jogador e sem fila offline p/ preservar
                    # (só espectador online/voluntário): fecha e
                    # devolve quem assistia para a lista.
                    room.closed = True
                    delete_room = True
                    orphaned_spectators = list(room.spectators)
                    room.spectators.clear()
                    room.host_id = None
                    remaining = []
            if delete_room:
                if room.idle_timer is not None:
                    room.idle_timer.cancel()
                    room.idle_timer = None
                if room.room_broadcast_timer is not None:
                    room.room_broadcast_timer.cancel()
                    room.room_broadcast_timer = None
            else:
                # Criador/responsável saiu: cota passa p/ quem ficou.
                self._transfer_room_quota_locked(room)
                self._touch_room_locked(room)
        if client.resume_timer is not None:
            client.resume_timer.cancel()
            client.resume_timer = None
        client.player_id = None
        client.ready = False
        client.role = None
        client.wants_player = False
        client.spectating_id = None
        client.resume_token_hash = None
        client.prev_resume_token_hash = None
        client.prev_resume_id = None
        client.prev_resume_until = 0.0
        client.prev_resume_proof_commit = None
        client.prev_resume_proof_index = 0
        client.prev_resume_proof_spent = False
        client.last_input_seq = None
        client.input = dict(_NEUTRAL_INPUT)
        for spectator in orphaned_spectators:
            if spectator.resume_timer is not None:
                spectator.resume_timer.cancel()
                spectator.resume_timer = None
            spectator.room = None
            spectator.player_id = None
            spectator.role = None
            spectator.wants_player = False
            spectator.spectating_id = None
            spectator.resume_token_hash = None
            spectator.prev_resume_token_hash = None
            spectator.prev_resume_id = None
            spectator.prev_resume_until = 0.0
            spectator.prev_resume_proof_commit = None
            spectator.prev_resume_proof_index = 0
            spectator.prev_resume_proof_spent = False
        if delete_room:
            with self._lock:
                if self._rooms.get(room.code) is room:
                    del self._rooms[room.code]
            self._invalidate_room_list_cache()
            log.info("Sala %s apagada (ficou sem jogadores)", room.code)
        if not broadcast:
            # Anúncios fora dos locks de quem chamou (abandon).
            return (room, promoted, retargeted,
                    orphaned_spectators, bool(remaining))
        self._announce_removal(room, promoted, retargeted,
                               orphaned_spectators, bool(remaining))
        return None

    def _announce_removal(self, room: _Room, promoted: list[_Client],
                          retargeted: list[_Client],
                          orphaned_spectators: list[_Client],
                          remaining: bool) -> None:
        """Avisos pós-remoção: órfãos, promovidos, sala, alvo."""
        for spectator in orphaned_spectators:
            if self._is_online(spectator):
                spectator.send({
                    "type": "room_closed", "code": room.code,
                    "reason": "players_left",
                    "message": ("Todos os jogadores saíram e a sala "
                                "foi encerrada. Volte à lista de "
                                "partidas.")})
        if room.closed:
            return
        self._announce_promotions(room, promoted, broadcast=False)
        if remaining:
            self._broadcast_room(room)
            for spectator in retargeted:
                self._send_spectating(spectator, room,
                                      reason="target_left")

    def _resume_fields(self, message: dict):
        code_raw = message.get("code")
        code = code_raw.strip().upper() if isinstance(code_raw, str) else ""
        player_id = message.get("player_id")
        token_raw = message.get("resume_token")
        resume_id = _clean_resume_id(message.get("resume_id"))
        digest = None
        if isinstance(token_raw, str) and token_raw:
            digest = hashlib.sha256(token_raw.encode("utf-8")).hexdigest()
        if not isinstance(player_id, str):
            player_id = None
        return code, player_id, digest, resume_id

    def _lookup_slot(self, code: str, player_id: str | None,
                     digest: str | None, resume_id: str | None):
        """(room, player, kind) se o token confere; só leitura.

        Fase 1 do resume/abandon, sem lock de vaga: tentativa com
        token inválido (flood) não cria nem espera lock nenhum, e
        duplicado com sessão viva responde sem serializar as
        outras vagas. A mutação revalida tudo sob o lock da vaga.
        """
        if player_id is None or digest is None:
            return None, None, None
        with self._lock:
            room = self._rooms.get(code)
        if room is None:
            return None, None, None
        with room.lock:
            for player in room.participants():
                if player.player_id != player_id:
                    continue
                kind = _token_match(player, digest, resume_id)
                if kind is not None:
                    return room, player, kind
                return room, None, None
        return room, None, None

    def _send_resume_challenge(self, client: _Client,
                               player: _Client) -> None:
        """Pede a revelação da prova de episódio (token anterior).

        Não conta como falha: o cliente legítimo responde na mesma
        conexão com ``resume_proof_reveal`` do índice esperado;
        quem só capturou token anterior + resume_id fica aqui.
        Sem prazo/estado da vaga (rodada 5): o
        ``resume_deadline_in`` só vai para quem já provou (no
        ``resume_in_progress``), não para quem está desafiado.
        Throttle por conexão com coalescência (rodada 6): sem ele
        60 pedidos sem prova geravam 60 respostas instantâneas na
        mesma conexão. A primeira sai na hora; repetidos dentro
        de RESUME_CHALLENGE_THROTTLE viram UMA resposta atrasada
        (a mais recente) ao fim da janela -- o legítimo que errou
        o índice recebe o challenge certo com atraso máximo da
        janela, nunca é barrado, e flood não amplifica.
        """
        message = {
            "type": "error", "code": "resume_challenge",
            "message": "Confirme a prova do episódio de retomada.",
            "proof_index": player.prev_resume_proof_index,
            "retry_after": 0.0,
        }
        now = time.monotonic()
        with client._challenge_lock:
            wait = RESUME_CHALLENGE_THROTTLE - (
                now - client.last_challenge_at)
            if wait <= 0 and client._pending_challenge is None:
                client.last_challenge_at = now
                send_now = True
            else:
                client._pending_challenge = message
                send_now = False
                if client._challenge_timer is None:
                    timer = threading.Timer(
                        max(wait, 0.01),
                        self._flush_pending_challenge,
                        args=(client,))
                    timer.daemon = True
                    client._challenge_timer = timer
                    timer.start()
        if send_now:
            client.send(message)

    @staticmethod
    def _flush_pending_challenge(client: _Client) -> None:
        """Entrega o challenge coalescido ao fim da janela."""
        with client._challenge_lock:
            message = client._pending_challenge
            client._pending_challenge = None
            client._challenge_timer = None
            if message is not None:
                client.last_challenge_at = time.monotonic()
        if message is not None:
            client.send(message)

    def _send_resume_in_progress(self, client: _Client, room: _Room,
                                 player: _Client,
                                 proven: bool = False) -> None:
        """Duplicado com sessão viva: retentável, com prazo (rodada 4).

        ``retry_after`` estima quando a sessão viva seria declarada
        morta se for uma tentativa abandonada half-open (silêncio
        restante até o limiar); ``resume_deadline_in`` é a validade
        restante do token anterior. O cliente honra o retry_after
        e estende o orçamento até esse prazo (teto absoluto), em
        vez de desistir no orçamento original. Só chega aqui quem
        provou o episódio (ou cliente legado, sem prova): flood
        sem prova para no challenge e não rouba esta resposta. O
        throttle é POR CONEXÃO (rodada 5), não por vaga: a primeira
        resposta de cada conexão é garantida e flood numa conexão
        não silencia o legítimo em outra. Duplicado PROVADO nem
        passa pelo throttle: cada resposta consome uma revelação
        de uso único, que só o dono gera -- resposta garantida.
        """
        now = time.monotonic()
        if not proven and now - client.last_duplicate_resume_at \
                < DUPLICATE_RESUME_THROTTLE:
            return
        client.last_duplicate_resume_at = now
        with room.lock:
            threshold = self._silence_threshold(player)
            retry_after = max(0.5, min(
                threshold - (now - player.last_seen), 35.0))
            deadline_in = max(0.0, player.prev_resume_until - now)
        client.send({
            "type": "error", "code": "resume_in_progress",
            "message": "Sua vaga já foi retomada neste episódio; "
                       "tentando de novo.",
            "retry_after": round(retry_after, 3),
            "resume_deadline_in": round(deadline_in, 3),
        })

    def _resume_failure(self, client: _Client, text: str) -> None:
        # Token correto nunca é bloqueado pelo lockout (um impostor
        # no mesmo IP não pode travar o dono fora da própria vaga
        # até a graça expirar); tentativa errada continua
        # contando/limitada como no join.
        wait = self._join_lockout_wait(client)
        if wait > 0:
            client.send({
                "type": "error", "code": "rate_limited",
                "message": "Muitas tentativas inválidas. "
                           f"Aguarde {math.ceil(wait)} segundos e "
                           "tente de novo.",
                "retry_after": round(wait, 3),
                # Horizonte de retentativa (espera + margem p/ a
                # tentativa pousar): sem ele o cliente não estendia
                # o orçamento e desistia antes de poder retentar.
                # Não é a validade da vaga -- nada da vaga vaza
                # para quem não provou o token.
                "resume_deadline_in": round(wait + 5.0, 3)})
            return
        self._record_join_failure(client)
        client.send_error(text, code="resume_expired")

    @staticmethod
    def _consume_proof_locked(player: _Client,
                              commit: str | None) -> None:
        """Consome a revelação provada e rotaciona o compromisso.

        Chamar com ``room.lock`` e revelação já conferida. Com o
        compromisso do próximo índice, a prova continua valendo a
        janela longa; sem compromisso válido (omitido/lixo), o
        invariante é imposto na hora (rodada 5, downgrade): a
        validade do token anterior encolhe para a janela legada
        de 20 s -- nunca fica janela longa sem prova guardada,
        senão quem só tem token anterior + resume_id retomava e
        abandonava sem provar nada. Re-commit (rodada 6): commit
        igual ao anterior, isto é, igual a sha256 da revelação
        recém-consumida, é inválido -- aceitá-lo ressuscitava a
        revelação de uso único e o replay dela em abandon_resume
        derrubava a sessão viva do dono. Encolhe para os mesmos
        20 s do downgrade E esgota a cadeia (spent): nem a
        revelação consumida nem o caminho legado sem prova
        voltam a valer para este token anterior; só um episódio
        novo com o token atual abre cadeia nova.
        """
        if commit is not None and commit == \
                player.prev_resume_proof_commit:
            player.prev_resume_until = min(
                player.prev_resume_until,
                time.monotonic() + LEGACY_PREV_TOKEN_WINDOW)
            player.prev_resume_proof_spent = True
        elif commit is None:
            player.prev_resume_until = min(
                player.prev_resume_until,
                time.monotonic() + LEGACY_PREV_TOKEN_WINDOW)
            player.prev_resume_proof_commit = None
            player.prev_resume_proof_index = 0
            player.prev_resume_proof_spent = False
        else:
            if player.prev_resume_proof_commit:
                player.prev_resume_proof_index += 1
            else:
                player.prev_resume_proof_index = 0
            player.prev_resume_proof_commit = commit
            player.prev_resume_proof_spent = False

    def _on_resume(self, client: _Client, message: dict) -> None:
        """Retoma a vaga após uma queda, com o token emitido na entrada.

        Exige código da sala + player_id + token (comparado pelo
        hash, em tempo constante). Retoma a vaga em graça e também
        faz *takeover* de uma conexão antiga ainda "conectada" no
        servidor (half-open) com o token ATUAL. O token roda a
        cada episódio novo, com idempotência real dentro do
        episódio: se o ``resumed`` se perder/atrasar, a retentativa
        com o token anterior + mesmo ``resume_id`` + revelação da
        prova de episódio (uso único; ver ``_proof_reveal_ok``)
        retoma recebendo o MESMO token já emitido (derivado por
        HMAC), sem rodar de novo. Token anterior capturado, sem a
        prova, não faz takeover nem abandona a vaga. Duplicado do
        episódio com a sessão viva não derruba nem roda o token:
        a prova vem ANTES da resposta (challenge + revelação
        consumida/rotacionada, como na retomada) e só então
        responde ``resume_in_progress`` com ``retry_after`` e
        ``resume_deadline_in`` -- flood sem prova não rouba a
        resposta do legítimo nem aprende o prazo da vaga. Sem o
        compromisso do próximo índice, a validade encolhe para a
        janela legada de 20 s (sem downgrade silencioso). Token
        anterior sem ``resume_id``
        (replay) é recusado. A atomicidade contra abandon é por
        vaga (lock da vaga), e a resposta/broadcast saem fora do
        lock: flood numa vaga não serializa as outras.
        """
        if client.room is not None:
            client.send_error("Você já está em uma sala.")
            return
        code, player_id, digest, resume_id = self._resume_fields(message)
        if (player_id is not None and digest is not None
                and self._is_abandoned(code, player_id, digest)):
            room = player = kind = None  # liberada: não ressuscita
        else:
            room, player, kind = self._lookup_slot(
                code, player_id, digest, resume_id)
        if player is None or kind is None or room is None:
            self._resume_failure(
                client,
                "Não foi possível retomar sua vaga: ela pode ter "
                "expirado ou o código/token não conferem. Entre na "
                "sala de novo com o código.")
            return
        assert player_id is not None and digest is not None
        # Prova ANTES de qualquer resposta de duplicado (rodada 5):
        # o caminho rápido antigo respondia resume_in_progress (com
        # prazo) antes de conferir a prova e o throttle por vaga,
        # compartilhado, deixava flood sem prova roubar todas as
        # respostas do legítimo.
        if kind == "prev" and not _proof_reveal_ok(player, message):
            self._send_resume_challenge(client, player)
            return
        if kind == "prev" and player.connected and player.alive \
                and not player._closed \
                and player.prev_resume_proof_commit is None:
            # Legado sem prova: nada a consumir/rotacionar, caminho
            # rápido com throttle por conexão.
            self._send_resume_in_progress(client, room, player)
            return
        commit = _clean_proof_commit(message.get("resume_proof_commit"))
        response = None
        old = None
        challenge_player = None
        duplicate = None
        promoted: list[_Client] = []
        queue_position = None
        with self._slot_lock(code, player_id):
            # Revalida sob o lock da vaga: abandon/resume concorrente
            # pode ter vencido entre a fase 1 e aqui.
            if self._is_abandoned(code, player_id, digest):
                room2 = player2 = kind2 = None
            else:
                room2, player2, kind2 = self._lookup_slot(
                    code, player_id, digest, resume_id)
            if player2 is not None and kind2 == "prev" \
                    and not _proof_reveal_ok(player2, message):
                challenge_player = player2
            elif player2 is not None and kind2 == "prev" \
                    and player2.connected and player2.alive \
                    and not player2._closed:
                # Duplicado provado com sessão viva: consome a
                # revelação e rotaciona o compromisso sob o lock
                # da vaga (revelação capturada não serve de novo
                # p/ takeover/abandono); sem compromisso do
                # próximo índice, encolhe p/ a janela legada.
                assert room2 is not None
                with room2.lock:
                    proven = \
                        player2.prev_resume_proof_commit is not None
                    self._consume_proof_locked(player2, commit)
                duplicate = (room2, player2, proven)
            elif player2 is not None and kind2 is not None \
                    and room2 is not None:
                old = player2
                matched_prev = kind2 == "prev"
                with room2.lock:
                    if old.resume_timer is not None:
                        old.resume_timer.cancel()
                        old.resume_timer = None
                    # A nova conexão assume a vaga no mesmo lugar da
                    # lista; o kart na corrida nem percebe (mesmo id).
                    client.player_id = old.player_id
                    client.name = old.name
                    client.ready = old.ready
                    client.role = old.role
                    client.wants_player = old.wants_player
                    client.spectating_id = old.spectating_id
                    # Sessão nova autenticada: zera o anti-replay,
                    # senão cliente reiniciado (seq do 1) teria os
                    # inputs ignorados até passar do seq antigo.
                    client.last_input_seq = None
                    client.input = dict(_NEUTRAL_INPUT)
                    client.last_input_at = time.monotonic()
                    client.room = room2
                    slot_list = (room2.spectators
                                 if old.role == "spectator"
                                 else room2.players)
                    slot_list[slot_list.index(old)] = client
                    if room2.creator_id == client.player_id:
                        # Responsável retomou de outro IP: a cota
                        # de salas acompanha o endereço atual.
                        room2.creator_ip = self._client_ip(client)
                    old.room = None
                    old.connected = False
                    new_token = self._issue_resume_token(
                        client, code=code, episode=resume_id,
                        presented_digest=digest)
                    # Idempotência: o token apresentado vira o
                    # "anterior" deste episódio. Com prova, vale a
                    # janela inteira + margem; sem prova (legado),
                    # só a retentativa imediata. Na retentativa o
                    # prazo original é mantido, não renovado.
                    client.prev_resume_token_hash = digest
                    client.prev_resume_id = resume_id
                    if matched_prev:
                        client.prev_resume_until = old.prev_resume_until
                        client.prev_resume_proof_commit = \
                            old.prev_resume_proof_commit
                        client.prev_resume_proof_index = \
                            old.prev_resume_proof_index
                        client.prev_resume_proof_spent = \
                            old.prev_resume_proof_spent
                        # Revelação consumida: o próximo índice tem
                        # outro compromisso (captura da revelação
                        # antiga não serve de novo). Sem compromisso
                        # válido, _consume_proof_locked encolhe a
                        # validade p/ 20 s legados (downgrade da
                        # rodada 5: antes gravava commit=None e
                        # mantinha a janela longa sem prova).
                        self._consume_proof_locked(client, commit)
                    elif commit is not None and commit == \
                            old.prev_resume_proof_commit:
                        # Episódio novo re-comprometendo o commit
                        # do episódio anterior (rodada 6): inválido
                        # como o re-commit da revelação consumida
                        # -- encolhe p/ 20 s e esgota a cadeia, em
                        # vez de abrir janela longa com segredo
                        # já comprometido antes.
                        client.prev_resume_until = \
                            time.monotonic() \
                            + LEGACY_PREV_TOKEN_WINDOW
                        client.prev_resume_proof_commit = commit
                        client.prev_resume_proof_index = \
                            old.prev_resume_proof_index
                        client.prev_resume_proof_spent = True
                    else:
                        client.prev_resume_until = \
                            self._idempotency_deadline(
                                with_proof=commit is not None)
                        client.prev_resume_proof_commit = commit
                        client.prev_resume_proof_index = 0
                        client.prev_resume_proof_spent = False
                    # Retomou online: fila atendida (ele mesmo pode
                    # promover; quem estava online à frente, antes)
                    # e admin vago p/ jogador online (main).
                    promoted = self._promote_queued_locked(room2)
                    self._ensure_admin_locked(room2)
                    queue_position = room2.queue_position(client)
                    self._touch_room_locked(room2)
                    info = room2.info()
                    is_host = client.player_id == room2.host_id
                    snapshot = None
                    results = None
                    dnf_list: list[str] = []
                    if room2.state == "finished":
                        snapshot = room2.last_snapshot
                        results = room2.last_results
                        dnf_list = list(room2.last_dnf)
                    elif room2.state == "racing" \
                            and room2.race is not None:
                        try:
                            snapshot = self._enrich_snapshot(
                                room2, room2.race.snapshot())
                        except Exception:
                            log.exception("Snapshot da retomada falhou")
                            snapshot = None
                    response = {
                        "type": "resumed", "code": code,
                        "player_id": client.player_id,
                        "is_host": is_host, "is_admin": is_host,
                        "role": client.role,
                        "is_spectator": client.role == "spectator",
                        "wants_player": client.wants_player,
                        "queue_position": queue_position,
                        "promoted": client in promoted,
                        "spectating_id": client.spectating_id,
                        "name": client.name,
                        "resume_token": new_token,
                        "reconnect_grace": self.reconnect_grace,
                        "reconnect_window": self.reconnect_window,
                        "version": PROTOCOL_VERSION, "room": info,
                        "state": room2.state, "snapshot": snapshot,
                        "results": results, "dnf": dnf_list}
                    room = room2
        if duplicate is not None:
            self._send_resume_in_progress(client, duplicate[0],
                                          duplicate[1],
                                          proven=duplicate[2])
            return
        if challenge_player is not None:
            self._send_resume_challenge(client, challenge_player)
            return
        if response is None or old is None:
            self._resume_failure(
                client,
                "Não foi possível retomar sua vaga: ela pode ter "
                "expirado ou o código/token não conferem. Entre na "
                "sala de novo com o código.")
            return
        old.close(force=True)  # derruba a conexão substituída
        with self._lock:
            self._clients.discard(old)
        client.join_failures.clear()
        log.info("%s reconectou na sala %s", client.name, code)
        client.send(response)
        # Outros promovidos na retomada dele recebem role_changed;
        # ele mesmo já sabe pelo resumed (role/promoted).
        self._announce_promotions(
            room, [p for p in promoted if p is not client],
            broadcast=False)
        if client.role == "spectator" and room.state == "racing":
            self._send_spectating(client, room, reason="resumed")
        self._broadcast_room(room)

    def _is_abandoned(self, code: str, player_id: str,
                      digest: str) -> bool:
        """True se esta vaga/token foi abandonada de propósito.

        O(1): consulta só a chave pedida (a varredura de todos os
        tombstones sob o lock global a cada resume/abandon era
        amplificação sob flood); vencido, remove só ele.
        """
        now = time.monotonic()
        with self._lock:
            entry = self._abandoned.get((code, player_id))
            if entry is None:
                return False
            if entry[1] <= now:
                del self._abandoned[(code, player_id)]
                return False
            return digest in entry[0]

    def _on_abandon_resume(self, client: _Client,
                           message: dict) -> None:
        """Libera a vaga de propósito a partir de outra conexão.

        É o ``close()`` durante a retomada: a conexão original
        caiu (vaga em graça) ou o ``resumed`` atrasou (token já
        rodado) e um ``leave`` comum não alcança a vaga. Exige o
        token atual, ou o anterior + ``resume_id`` + prova do
        episódio (token anterior capturado não derruba a sessão
        viva). Responde ``left``; repetir o abandon (ou abandonar
        depois de um leave já processado) também responde
        ``left`` -- idempotente, sem contar como falha.
        """
        if client.room is not None:
            self._on_leave(client, message)
            return
        code, player_id, digest, resume_id = self._resume_fields(message)
        if (player_id is not None and digest is not None
                and self._is_abandoned(code, player_id, digest)):
            client.send({"type": "left", "code": code})
            return
        room, player, kind = self._lookup_slot(
            code, player_id, digest, resume_id)
        if player is None or kind is None or room is None:
            self._resume_failure(
                client,
                "Não foi possível liberar sua vaga: código/token "
                "não conferem.")
            return
        assert player_id is not None and digest is not None
        if kind == "prev" and not _proof_reveal_ok(player, message):
            self._send_resume_challenge(client, player)
            return
        slot = None
        challenge_player = None
        already_left = False
        pending_broadcast = None
        with self._slot_lock(code, player_id):
            if self._is_abandoned(code, player_id, digest):
                already_left = True
            else:
                room2, player2, kind2 = self._lookup_slot(
                    code, player_id, digest, resume_id)
                if player2 is not None and kind2 == "prev" \
                        and not _proof_reveal_ok(player2, message):
                    challenge_player = player2
                elif player2 is not None and kind2 is not None:
                    slot = player2
                    hashes = {h for h in (
                        player2.resume_token_hash,
                        player2.prev_resume_token_hash) if h}
                    # Tombstone antes de remover: resume em voo com
                    # qualquer um dos tokens não ressuscita a vaga.
                    self._add_tombstone(code, player_id, hashes)
                    # Broadcast fora do lock da vaga (rodada 5).
                    pending_broadcast = self._remove_from_room(
                        slot, broadcast=False)
        if already_left:
            client.send({"type": "left", "code": code})
            return
        if challenge_player is not None:
            self._send_resume_challenge(client, challenge_player)
            return
        if slot is None:
            # Perdeu a corrida p/ outro abandon/leave: se o
            # tombstone confere, já está liberada (left).
            if self._is_abandoned(code, player_id, digest):
                client.send({"type": "left", "code": code})
                return
            self._resume_failure(
                client,
                "Não foi possível liberar sua vaga: código/token "
                "não conferem.")
            return
        slot.close(force=True)
        with self._lock:
            self._clients.discard(slot)
        client.join_failures.clear()
        log.info("%s liberou a vaga na sala %s (close na retomada)",
                 slot.name, code)
        if pending_broadcast is not None:
            self._announce_removal(*pending_broadcast)
        client.send({"type": "left", "code": code})

    def _expire_resume(self, room: _Room, client: _Client) -> None:
        """Graça acabou sem reconexão: remove de verdade (e migra host)."""
        with room.lock:
            still = (client in room.participants()
                     and not client.connected
                     and client.room is room)
        if still and not self._stopping.is_set():
            log.info("Vaga de %s na sala %s expirou sem reconexão",
                     client.name, room.code)
            hashes = {h for h in (client.resume_token_hash,
                                  client.prev_resume_token_hash) if h}
            player_id = client.player_id
            self._remove_from_room(client)
            if player_id is not None:
                # Abandon tardio do close() responde left (idempotente)
                # em vez de contar como tentativa inválida.
                self._add_tombstone(room.code, player_id, hashes)

    def _disconnect(self, client: _Client) -> None:
        room = client.room
        if (room is not None and client.player_id is not None
                and not client.cut_by_server
                and self.reconnect_grace is not None
                and not self._stopping.is_set()):
            # Queda (não saída proposital: "leave" já removeu da sala):
            # guarda vaga, kart e anfitrião pelo período de graça.
            with room.lock:
                held = client in room.participants()
                if held:
                    client.connected = False
                    client.offline_since = time.monotonic()
                    client.input = dict(_NEUTRAL_INPUT)
                    timer = threading.Timer(
                        self.reconnect_grace, self._expire_resume,
                        args=(room, client))
                    timer.daemon = True
                    client.resume_timer = timer
                    timer.start()
            if held:
                with self._lock:
                    self._clients.discard(client)
                self._release_client_ip(client)
                client.close()
                log.info("%s caiu da sala %s; vaga guardada por %.0fs",
                         client.name, room.code, self.reconnect_grace)
                self._broadcast_room(room)
                # Se quem caiu era da fila e há vaga, o próximo
                # online promove já (offline não segura a vez).
                self._promote_and_announce(room)
                return
        self._remove_from_room(client)
        with self._lock:
            self._clients.discard(client)
        self._release_client_ip(client)
        # Sem force: se há um erro final a caminho (versão/ociosidade),
        # a thread de envio entrega e fecha o socket em seguida.
        client.close()
