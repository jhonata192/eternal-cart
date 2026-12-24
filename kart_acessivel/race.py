"""Motor de corrida: física dos karts, IA, itens, óleo e modo online.

Lógica pura, sem pygame: o cliente traduz os eventos retornados em sons e
falas, e o servidor usa :class:`OnlineRace` com a mesma física. Eventos são
tuplas ``(codigo, dados)`` em que ``dados`` é um dicionário simples,
serializável em JSON.
"""

import math
import random
from dataclasses import dataclass
from typing import Optional

from .track import Track

MAX_SPEED = 42.0  # velocidade máxima normal, em m/s (cerca de 151 km/h)
ITEMS = ["turbo", "escudo", "oleo"]

# Ajustes de física/gameplay.
_OFFROAD_MAX_SPEED = 14.0
_REVERSE_MAX_SPEED = 8.0  # velocidade máxima de ré, em m/s
_OFFROAD_REVERSE_MAX_SPEED = 4.0  # ré fora da pista é mais lenta ainda
_REVERSE_ACCELERATION = 12.0  # m/s² ao engatar e acelerar a ré
_MIN_DISTANCE = -50.0  # pode voltar um pouco atrás da largada, mas não além
_BOOST_FACTOR = 1.45
_BOOST_TIME = 3.0
_SHIELD_TIME = 8.0
_SPIN_TIME = 1.8
_ITEM_BOX_INTERVAL = 400.0  # uma caixa de item a cada 400 metros
_CURVE_WARNING_DISTANCE = 120.0
_CURVE_WARNING_STRENGTH = 0.45
_COLLISION_DISTANCE = 6.0
_COLLISION_LATERAL = 0.25
_COLLISION_COOLDOWN = 2.5

_OPPONENT_NAMES = ["Luna", "Theo", "Mia", "Rafa", "Ivy", "Nico", "Bia", "Otto"]

# Velocidade-alvo dos oponentes como fração de MAX_SPEED, por dificuldade.
_DIFFICULTY_SPEED = {
    "facil": (0.78, 0.86),
    "normal": (0.90, 0.97),
    "dificil": (0.97, 1.03),
}
# Quanto a IA reduz o ritmo diante de curva forte, por dificuldade.
_DIFFICULTY_CURVE_CAUTION = {"facil": 0.25, "normal": 0.15, "dificil": 0.07}
_DIFFICULTY_ALIASES = {
    "facil": "facil", "fácil": "facil", "easy": "facil",
    "normal": "normal", "medio": "normal", "médio": "normal", "medium": "normal",
    "dificil": "dificil", "difícil": "dificil", "hard": "dificil",
}


@dataclass
class Kart:
    """Estado de um kart na corrida."""

    name: str
    distance: float = 0.0  # metros percorridos desde a largada
    lateral: float = 0.0  # -1..1 dentro da pista; fora disso, fora da pista
    speed: float = 0.0  # m/s; negativo = ré
    item: Optional[str] = None
    shield_time: float = 0.0
    boost_time: float = 0.0
    spin_time: float = 0.0
    finished: bool = False
    finish_time: Optional[float] = None
    is_player: bool = False


@dataclass
class _OilPool:
    """Poça de óleo deixada na pista (distância absoluta da corrida)."""

    distance: float
    lateral: float
    owner: object  # nome (corrida solo) ou id (online) de quem deixou


def step_kart(kart, track, dt, steer, accelerate, brake, max_speed=MAX_SPEED,
              allow_reverse=True):
    """Avança a física de um kart por ``dt`` segundos e retorna eventos.

    ``steer`` vai de -1 (esquerda) a 1 (direita). A direção lateral é
    proporcional à velocidade e a força centrífuga empurra o kart para fora
    nas curvas, de modo que é preciso virar para dentro da curva para se
    manter na pista. Fora da pista (|lateral| > 1) a velocidade máxima cai e
    o atrito aumenta; o turbo eleva a velocidade máxima e, girando
    (``spin_time`` > 0), o kart não acelera nem vira.

    Ré: segurar o freio com o kart parado (ou já de ré) engata a ré, até
    ``-_REVERSE_MAX_SPEED`` m/s (menos fora da pista; o turbo não aumenta a
    ré). Frear andando para frente só para o kart neste passo -- a ré entra
    no passo seguinte, se o freio continuar segurado, como promete o
    tutorial. Acelerar de ré freia a ré até parar e só então acelera para
    frente. Como o deslocamento lateral é proporcional à velocidade (com
    sinal), virar o volante de ré inverte o deslocamento lateral, como num
    carro real. Girando, a velocidade só decai até zero: não engata ré.
    A distância nunca passa de ``_MIN_DISTANCE`` metros atrás da largada.
    ``allow_reverse=False`` (usado pela IA) faz o freio só parar o kart.
    """
    events = []
    if dt <= 0:
        return events
    steer = max(-1.0, min(1.0, float(steer)))

    offroad = abs(kart.lateral) > 1.0
    if offroad and not getattr(kart, "_was_offroad", False):
        events.append(("offroad", {}))
    kart._was_offroad = offroad

    # Velocidade máxima efetiva neste instante (frente e ré).
    effective_max = max_speed
    if kart.boost_time > 0:
        effective_max *= _BOOST_FACTOR
    if offroad:
        effective_max = min(effective_max, _OFFROAD_MAX_SPEED * (1.3 if kart.boost_time > 0 else 1.0))
    reverse_max = _OFFROAD_REVERSE_MAX_SPEED if offroad else _REVERSE_MAX_SPEED

    if offroad and kart.spin_time <= 0:
        # Atrito extra fora da pista, sempre em direção a zero, aplicado
        # antes do pedal: assim a ré na terra estabiliza no teto dela
        # (-4 m/s), só acelerando mais devagar até lá.
        if kart.speed > 0:
            kart.speed = max(0.0, kart.speed - 8.0 * dt)
        else:
            kart.speed = min(0.0, kart.speed + 8.0 * dt)

    # Aceleração, freio/ré e atrito. Velocidade negativa é ré.
    if kart.spin_time > 0:
        # Girando, só perde velocidade até parar, nos dois sentidos.
        if kart.speed > 0:
            kart.speed = max(0.0, kart.speed - 22.0 * dt)
        else:
            kart.speed = min(0.0, kart.speed + 22.0 * dt)
    elif brake:
        if kart.speed > 0:
            # Freando para frente: para em zero neste passo; a ré só engata
            # no passo seguinte, se o freio continuar segurado.
            kart.speed = max(0.0, kart.speed - 28.0 * dt)
        elif allow_reverse:
            # Parado ou já de ré: engata/acelera a ré até o teto. Se já
            # estiver acima do teto (entrou na terra de ré), o corte gradual
            # abaixo reduz, sem travar de uma vez.
            if kart.speed > -reverse_max:
                kart.speed = max(-reverse_max,
                                 kart.speed - _REVERSE_ACCELERATION * dt)
        else:
            # Sem ré (IA): o freio só traz a velocidade de volta a zero.
            kart.speed = min(0.0, kart.speed + 28.0 * dt)
    elif accelerate:
        if kart.speed < 0:
            # Acelerar de ré primeiro freia a ré até parar; a aceleração
            # para frente começa no passo seguinte.
            kart.speed = min(0.0, kart.speed + 28.0 * dt)
        else:
            # Acelera forte no início e mais devagar perto da velocidade máxima.
            headroom = max(0.0, 1.0 - kart.speed / effective_max) if effective_max > 0 else 0.0
            kart.speed += (6.0 + 14.0 * headroom) * dt
    else:
        # Sem acelerar, o atrito com o ar e o chão reduz a velocidade,
        # nos dois sentidos, até parar.
        friction = (3.0 + abs(kart.speed) * 0.08) * dt
        if kart.speed > 0:
            kart.speed = max(0.0, kart.speed - friction)
        else:
            kart.speed = min(0.0, kart.speed + friction)
    if kart.speed > effective_max:
        # Acima do teto (fim do turbo ou saída da pista), desacelera gradual.
        kart.speed = max(effective_max, kart.speed - 14.0 * dt)
    elif kart.speed < -reverse_max:
        # Ré acima do teto (saiu da pista de ré), desacelera gradual.
        kart.speed = min(-reverse_max, kart.speed + 14.0 * dt)

    # Movimento lateral: direção do piloto menos o empurrão centrífugo.
    # Com velocidade negativa (ré), o termo do volante inverte o sinal, como
    # num carro real; o centrífugo usa o quadrado e segue empurrando para
    # fora, mas na ré ele é pequeno (velocidade baixa).
    speed_ratio = kart.speed / MAX_SPEED
    if kart.spin_time <= 0:
        kart.lateral += steer * 1.6 * speed_ratio * dt
    curve = track.curve_at(kart.distance)
    kart.lateral -= curve * 0.9 * speed_ratio * speed_ratio * dt
    kart.lateral = max(-1.6, min(1.6, kart.lateral))

    kart.distance += kart.speed * dt
    if kart.distance < _MIN_DISTANCE:
        # Parede atrás da largada: volta um pouco, mas não some para trás.
        # Posição e volta seguem coerentes (volta é limitada a 1..laps).
        kart.distance = _MIN_DISTANCE
        kart.speed = max(0.0, kart.speed)

    # Temporizadores dos efeitos.
    kart.shield_time = max(0.0, kart.shield_time - dt)
    kart.boost_time = max(0.0, kart.boost_time - dt)
    kart.spin_time = max(0.0, kart.spin_time - dt)
    return events


# ---------------------------------------------------------------------------
# Ajudantes compartilhados entre a corrida solo e a online
# ---------------------------------------------------------------------------

def _lap_of(kart, track, laps):
    return max(1, min(laps, int(kart.distance // track.lap_length) + 1))


def _ranking(karts):
    """Karts ordenados da melhor para a pior posição.

    Quem terminou vem antes, na ordem do tempo de chegada; os demais, pela
    distância percorrida.
    """
    return sorted(
        karts,
        key=lambda k: (
            0 if k.finished else 1,
            k.finish_time if k.finished and k.finish_time is not None else 0.0,
            -k.distance,
        ),
    )


def _position_of(kart, karts):
    return _ranking(karts).index(kart) + 1


def _use_item(kart, pools, owner):
    """Aplica o item guardado pelo kart; retorna o evento ou None."""
    if not kart.item:
        return None
    item = kart.item
    kart.item = None
    if item == "turbo":
        kart.boost_time = _BOOST_TIME
    elif item == "escudo":
        kart.shield_time = _SHIELD_TIME
    elif item == "oleo":
        pools.append(_OilPool(distance=max(0.0, kart.distance - 8.0),
                               lateral=kart.lateral, owner=owner))
    return ("item_used", {"item": item})


def _check_oil(kart, previous_distance, pools, owner):
    """Verifica se o kart passou por uma poça de óleo; retorna eventos."""
    events = []
    for pool in list(pools):
        # Vale nos dois sentidos: passar de ré sobre o óleo também gira.
        crossed = (previous_distance < pool.distance <= kart.distance
                   or kart.distance < pool.distance <= previous_distance)
        if not crossed or pool.owner == owner:
            continue
        if abs(kart.lateral - pool.lateral) > 0.3:
            continue
        pools.remove(pool)
        if kart.shield_time > 0:
            events.append(("shield_block", {"name": kart.name}))
        elif kart.spin_time <= 0:
            kart.spin_time = _SPIN_TIME
            kart.speed *= 0.35
            events.append(("spin", {"name": kart.name}))
    return events


def _curve_warnings(kart, track, warned):
    """Avisa uma vez por segmento quando uma curva forte se aproxima.

    ``warned`` é o conjunto (por kart) de pares (volta, índice do segmento)
    já avisados, atualizado no local.
    """
    events = []
    lap_length = track.lap_length
    current_lap = int(kart.distance // lap_length)
    # Examina os segmentos da volta atual e da seguinte (perto da linha).
    for lap_index in (current_lap, current_lap + 1):
        accumulated = 0.0
        for index, segment in enumerate(track.segments):
            start = lap_index * lap_length + accumulated
            accumulated += segment.length
            if abs(segment.curve) < _CURVE_WARNING_STRENGTH:
                continue
            if kart.distance < start <= kart.distance + _CURVE_WARNING_DISTANCE:
                key = (lap_index, index)
                if key not in warned:
                    warned.add(key)
                    events.append(("curve_warning", {
                        "direction": "direita" if segment.curve > 0 else "esquerda",
                        "strength": abs(segment.curve),
                    }))
    return events


def _crossed_item_box(kart, previous_distance, distance):
    """True se o kart cruzou uma caixa de item (a cada 400 m) neste passo.

    Só conta a primeira passagem por cada caixa: com a ré, voltar e cruzar
    a mesma caixa de novo não rende outro item. O maior índice de caixa já
    alcançado fica guardado no kart e é atualizado mesmo se ele já tiver
    item (nesse caso a caixa é consumida sem render nada, como antes).
    """
    index = int(distance // _ITEM_BOX_INTERVAL)
    highest = getattr(kart, "_item_box_index", 0)
    crossed = (int(previous_distance // _ITEM_BOX_INTERVAL) < index
               and index > highest)
    if index > highest:
        kart._item_box_index = index
    return crossed


class _Countdown:
    """Contagem regressiva de largada compartilhada (3, 2, 1, vai!)."""

    def __init__(self):
        self.value = 3.0
        self._announced = None

    def reset(self):
        self.value = 3.0
        self._announced = None

    def advance(self, dt):
        """Decrementa a contagem; retorna (eventos, tempo_restante_do_passo)."""
        events = []
        if self._announced is None:
            self._announced = 3
            events.append(("countdown", {"value": 3}))
        self.value -= dt
        if self.value <= 0:
            leftover = -self.value
            self.value = 0.0
            # Anuncia os segundos pulados num passo grande, antes do "vai".
            for second in range(self._announced - 1, 0, -1):
                events.append(("countdown", {"value": second}))
            self._announced = 0
            events.append(("go", {}))
            return events, leftover
        current = math.ceil(self.value)
        if current != self._announced:
            self._announced = current
            events.append(("countdown", {"value": current}))
        return events, 0.0


# ---------------------------------------------------------------------------
# Corrida solo contra a IA
# ---------------------------------------------------------------------------

class Race:
    """Corrida do jogador contra oponentes controlados pela IA."""

    def __init__(self, track, difficulty="normal", laps=3, num_opponents=5, seed=None):
        self.track = track
        self.difficulty = _DIFFICULTY_ALIASES.get(str(difficulty).lower(), "normal")
        self.laps = max(1, int(laps))
        self._rng = random.Random(seed)
        self.player = Kart(name="Você", is_player=True)
        low, high = _DIFFICULTY_SPEED[self.difficulty]
        self.opponents = []
        self._ai = []  # estado interno de cada oponente, na mesma ordem
        for i in range(max(0, int(num_opponents))):
            name = _OPPONENT_NAMES[i % len(_OPPONENT_NAMES)]
            if i >= len(_OPPONENT_NAMES):
                name = f"{name} {i // len(_OPPONENT_NAMES) + 1}"
            # Espalha os oponentes pela largura da pista na largada,
            # sem ninguém colado no jogador (que larga no centro).
            slots = [-0.8, -0.4, 0.4, 0.8, -0.6, 0.6, -0.2, 0.2]
            lateral = slots[i % len(slots)]
            self.opponents.append(Kart(name=name, lateral=lateral))
            self._ai.append({
                "skill": self._rng.uniform(low, high),  # fração de MAX_SPEED
                "phase": self._rng.uniform(0, math.tau),
                "offset": self._rng.uniform(-0.35, 0.35),  # lado preferido da pista
                "item_timer": self._rng.uniform(15.0, 30.0),
            })
        self.time = 0.0
        self._countdown = _Countdown()
        self.state = "countdown"  # "countdown" | "racing" | "finished"
        self._pools = []
        self._warned = set()
        self._collision_cooldowns = {kart.name: 1.0 for kart in self.opponents}
        self._last_position = self.position
        self._last_lap = 1

    @property
    def countdown(self):
        return self._countdown.value

    @countdown.setter
    def countdown(self, value):
        self._countdown.value = float(value)

    @property
    def total_distance(self):
        return self.laps * self.track.lap_length

    @property
    def lap(self):
        """Volta atual do jogador (1..laps)."""
        return _lap_of(self.player, self.track, self.laps)

    @property
    def position(self):
        """Posição atual do jogador (1 = primeiro), pela distância total."""
        return _position_of(self.player, [self.player] + self.opponents)

    # -- IA -----------------------------------------------------------------

    def _step_opponent(self, kart, ai, dt, events):
        if kart.finished:
            kart.speed = max(0.0, kart.speed - 10.0 * dt)
            return
        previous = kart.distance
        # Rubber-banding leve: quem está longe atrás ganha um pouco de ritmo,
        # quem abriu muita vantagem perde um pouco, para manter a disputa.
        gap = kart.distance - self.player.distance
        rubber = max(-0.08, min(0.08, -gap / 1500.0))
        # Reduz o ritmo diante de curva forte, como um piloto cauteloso.
        curve_ahead = self.track.curve_at(kart.distance + 60.0)
        curve_factor = 1.0 - _DIFFICULTY_CURVE_CAUTION[self.difficulty] * abs(curve_ahead)
        target_max = MAX_SPEED * max(0.5, min(1.02, ai["skill"] + rubber)) * curve_factor

        # Linha ideal simples: busca o lado interno da curva à frente, com um
        # balanço senoidal individual para não andarem todos colados.
        ideal = max(-0.8, min(0.8, curve_ahead * 0.6))
        ideal += ai["offset"] + math.sin(self.time * 0.5 + ai["phase"]) * 0.15
        # Desvia do jogador quando estão lado a lado, para não ficar batendo.
        if abs(kart.distance - self.player.distance) < 18.0:
            ideal += 0.55 if kart.lateral >= self.player.lateral else -0.55
        ideal = max(-0.85, min(0.85, ideal))
        steer = max(-1.0, min(1.0, (ideal - kart.lateral) * 2.0))
        # Perto demais do jogador, vira forte para o lado oposto.
        if (abs(kart.distance - self.player.distance) < 18.0
                and abs(kart.lateral - self.player.lateral) < 0.5):
            steer = 1.0 if kart.lateral >= self.player.lateral else -1.0
        brake = abs(curve_ahead) >= 0.75 and kart.speed > target_max * 1.05
        # allow_reverse=False: a IA freia para a curva, mas nunca dá ré.
        step_kart(kart, self.track, dt, steer, accelerate=not brake, brake=brake,
                  max_speed=target_max, allow_reverse=False)

        # Itens da IA: de tempos em tempos usa turbo, escudo ou solta óleo.
        ai["item_timer"] -= dt
        if ai["item_timer"] <= 0 and kart.spin_time <= 0:
            ai["item_timer"] = self._rng.uniform(18.0, 35.0)
            kart.item = self._rng.choices(ITEMS, weights=[4, 3, 2])[0]
            used = _use_item(kart, self._pools, owner=kart.name)
            if used and used[1]["item"] == "oleo" and abs(kart.distance - self.player.distance) < 120.0:
                events.append(("opponent_oil", {"name": kart.name}))

        for event in _check_oil(kart, previous, self._pools, owner=kart.name):
            if event[0] == "spin":
                events.append(("opponent_spin", {"name": kart.name}))

        if kart.distance >= self.total_distance and not kart.finished:
            kart.distance = self.total_distance
            kart.finished = True
            kart.finish_time = self.time

    # -- passo principal ------------------------------------------------------

    def update(self, dt, steer=0.0, accelerate=False, brake=False, use_item=False):
        """Avança a corrida e retorna a lista de eventos deste passo."""
        events = []
        if dt <= 0 or self.state == "finished":
            return events

        if self.state == "countdown":
            countdown_events, leftover = self._countdown.advance(dt)
            events.extend(countdown_events)
            if self._countdown.value > 0:
                return events
            self.state = "racing"
            if leftover <= 0:
                return events
            dt = leftover  # o resto do passo já é corrida

        self.time += dt
        player = self.player
        previous_distance = player.distance

        if use_item:
            used = _use_item(player, self._pools, owner=player.name)
            if used:
                events.append(used)

        events.extend(step_kart(player, self.track, dt, steer, accelerate, brake))

        # Caixa de item a cada 400 metros, se o jogador estiver sem item.
        # A chamada é incondicional para registrar a caixa mesmo com item.
        if _crossed_item_box(player, previous_distance, player.distance) \
                and player.item is None:
            player.item = self._rng.choice(ITEMS)
            events.append(("item_box", {"item": player.item}))

        events.extend(
            event for event in _check_oil(player, previous_distance, self._pools, owner=player.name)
        )

        for kart, ai in zip(self.opponents, self._ai):
            self._step_opponent(kart, ai, dt, events)

        # Colisões jogador x oponente, com tempo de espera entre repetições.
        for kart in self.opponents:
            cooldown = self._collision_cooldowns.get(kart.name, 0.0) - dt
            self._collision_cooldowns[kart.name] = max(0.0, cooldown)
            if (cooldown <= 0 and not kart.finished
                    and abs(kart.distance - player.distance) < _COLLISION_DISTANCE
                    and abs(kart.lateral - player.lateral) < _COLLISION_LATERAL):
                player.speed *= 0.75
                kart.speed *= 0.85
                # Empurra os dois para lados opostos para se separarem.
                push = 0.3 if player.lateral >= kart.lateral else -0.3
                player.lateral = max(-1.6, min(1.6, player.lateral + push))
                kart.lateral = max(-1.6, min(1.6, kart.lateral - push))
                self._collision_cooldowns[kart.name] = _COLLISION_COOLDOWN
                events.append(("collision", {"name": kart.name}))

        # Limpa poças que todos já passaram.
        everyone = [player] + self.opponents
        self._pools = [p for p in self._pools
                       if any(k.distance <= p.distance + 50.0 for k in everyone)]

        events.extend(_curve_warnings(player, self.track, self._warned))

        # Mudança de posição e de volta do jogador.
        current_position = self.position
        if current_position != self._last_position:
            self._last_position = current_position
            events.append(("position", {"position": current_position}))
        current_lap = self.lap
        if current_lap != self._last_lap and player.distance < self.total_distance:
            self._last_lap = current_lap
            events.append(("lap", {"lap": current_lap}))

        # Fim da corrida para o jogador.
        if player.distance >= self.total_distance and not player.finished:
            player.finished = True
            player.finish_time = self.time
            self.state = "finished"
            events.append(("finished", {"position": self.position, "time": self.time}))
        return events


# ---------------------------------------------------------------------------
# Corrida online (usada pelo servidor)
# ---------------------------------------------------------------------------

class OnlineRace:
    """Corrida multiplayer autoritativa, reutilizando a mesma física.

    O servidor chama :meth:`update` com as entradas de cada jogador e envia
    de volta os eventos por jogador (mais os globais, na chave ``"_global"``)
    e o :meth:`snapshot` serializável em JSON.
    """

    def __init__(self, track, laps=3, seed=None):
        self.track = track
        self.laps = max(1, int(laps))
        self._rng = random.Random(seed)
        self.players = {}  # player_id -> Kart, na ordem de entrada
        self.time = 0.0
        self._countdown = _Countdown()
        self.state = "waiting"  # "waiting" | "countdown" | "racing" | "finished"
        self._pools = []
        self._warned = {}  # player_id -> conjunto de segmentos avisados
        self._last_position = {}
        self._last_lap = {}
        self._collision_cooldowns = {}  # (id_a, id_b) ordenado -> segundos

    @property
    def countdown(self):
        return self._countdown.value

    @property
    def total_distance(self):
        return self.laps * self.track.lap_length

    def add_player(self, player_id, name):
        """Adiciona um jogador (ou retorna o existente, se o id repetir)."""
        if player_id in self.players:
            return self.players[player_id]
        kart = Kart(name=name, is_player=True)
        # Espalha os karts pela largura da pista na largada.
        kart.lateral = -0.75 + 0.3 * (len(self.players) % 6)
        self.players[player_id] = kart
        self._warned[player_id] = set()
        self._last_position[player_id] = len(self.players)
        self._last_lap[player_id] = 1
        return kart

    def remove_player(self, player_id):
        """Remove um jogador; retorna True se ele estava na corrida."""
        if player_id not in self.players:
            return False
        del self.players[player_id]
        self._warned.pop(player_id, None)
        self._last_position.pop(player_id, None)
        self._last_lap.pop(player_id, None)
        return True

    def start(self):
        """(Re)inicia a corrida: zera os karts e começa a contagem regressiva."""
        self.time = 0.0
        self._pools = []
        self._collision_cooldowns = {}
        for index, (player_id, kart) in enumerate(self.players.items()):
            kart.distance = 0.0
            kart.lateral = -0.75 + 0.3 * (index % 6)
            kart.speed = 0.0
            kart.item = None
            kart.shield_time = kart.boost_time = kart.spin_time = 0.0
            kart.finished = False
            kart.finish_time = None
            kart._was_offroad = False
            kart._item_box_index = 0
            self._warned[player_id] = set()
            self._last_position[player_id] = index + 1
            self._last_lap[player_id] = 1
        self._countdown.reset()
        self.state = "countdown"

    def _positions(self):
        ranked = _ranking(list(self.players.values()))
        return {player_id: ranked.index(kart) + 1
                for player_id, kart in self.players.items()}

    def update(self, dt, inputs=None):
        """Avança a corrida com as entradas dos jogadores.

        ``inputs`` mapeia player_id para um dicionário com ``steer``,
        ``accelerate``, ``brake`` e ``use_item``. Retorna um dicionário de
        eventos por jogador, com os eventos globais em ``"_global"`` quando
        houver algum.
        """
        result = {player_id: [] for player_id in self.players}
        global_events = []
        if dt <= 0 or self.state in ("waiting", "finished"):
            return result

        if self.state == "countdown":
            countdown_events, leftover = self._countdown.advance(dt)
            global_events.extend(countdown_events)
            if self._countdown.value > 0:
                if global_events:
                    result["_global"] = global_events
                return result
            self.state = "racing"
            if leftover <= 0:
                result["_global"] = global_events
                return result
            dt = leftover

        inputs = inputs or {}
        self.time += dt
        previous = {pid: kart.distance for pid, kart in self.players.items()}

        for player_id, kart in self.players.items():
            if kart.finished:
                kart.speed = max(0.0, kart.speed - 10.0 * dt)
                continue
            command = inputs.get(player_id) or {}
            if command.get("use_item"):
                used = _use_item(kart, self._pools, owner=player_id)
                if used:
                    result[player_id].append(used)
            result[player_id].extend(step_kart(
                kart, self.track, dt,
                steer=command.get("steer", 0.0),
                accelerate=bool(command.get("accelerate", False)),
                brake=bool(command.get("brake", False)),
            ))
            if _crossed_item_box(kart, previous[player_id], kart.distance) \
                    and kart.item is None:
                kart.item = self._rng.choice(ITEMS)
                result[player_id].append(("item_box", {"item": kart.item}))
            result[player_id].extend(
                _check_oil(kart, previous[player_id], self._pools, owner=player_id))
            result[player_id].extend(
                _curve_warnings(kart, self.track, self._warned[player_id]))

        # Colisões entre jogadores, com tempo de espera por par.
        ids = list(self.players)
        for i, id_a in enumerate(ids):
            for id_b in ids[i + 1:]:
                key = (id_a, id_b)
                cooldown = self._collision_cooldowns.get(key, 1.0) - dt
                self._collision_cooldowns[key] = max(0.0, cooldown)
                a, b = self.players[id_a], self.players[id_b]
                if (cooldown <= 0 and not a.finished and not b.finished
                        and abs(a.distance - b.distance) < _COLLISION_DISTANCE
                        and abs(a.lateral - b.lateral) < _COLLISION_LATERAL):
                    a.speed *= 0.8
                    b.speed *= 0.8
                    push = 0.2 if a.lateral >= b.lateral else -0.2
                    a.lateral = max(-1.6, min(1.6, a.lateral + push))
                    b.lateral = max(-1.6, min(1.6, b.lateral - push))
                    self._collision_cooldowns[key] = _COLLISION_COOLDOWN
                    result[id_a].append(("collision", {"name": b.name}))
                    result[id_b].append(("collision", {"name": a.name}))

        if self.players:
            self._pools = [p for p in self._pools
                           if any(k.distance <= p.distance + 50.0
                                  for k in self.players.values())]

        # Posição, volta e chegada de cada jogador.
        positions = self._positions()
        for player_id, kart in self.players.items():
            if positions[player_id] != self._last_position.get(player_id):
                self._last_position[player_id] = positions[player_id]
                result[player_id].append(("position", {"position": positions[player_id]}))
            lap = _lap_of(kart, self.track, self.laps)
            if lap != self._last_lap.get(player_id) and kart.distance < self.total_distance:
                self._last_lap[player_id] = lap
                result[player_id].append(("lap", {"lap": lap}))
            if kart.distance >= self.total_distance and not kart.finished:
                kart.finished = True
                kart.finish_time = self.time
                final_position = self._positions()[player_id]
                result[player_id].append(
                    ("finished", {"position": final_position, "time": self.time}))
                global_events.append(("player_finished", {
                    "id": player_id, "name": kart.name, "position": final_position}))

        if self.players and all(kart.finished for kart in self.players.values()):
            self.state = "finished"
            global_events.append(("finished", {"time": self.time}))

        if global_events:
            result["_global"] = global_events
        return result

    def snapshot(self):
        """Estado atual da corrida, serializável em JSON, ordenado por posição."""
        positions = self._positions()
        players = [{
            "id": player_id,
            "name": kart.name,
            "distance": kart.distance,
            "lateral": kart.lateral,
            "speed": kart.speed,
            "lap": _lap_of(kart, self.track, self.laps),
            "position": positions[player_id],
            "item": kart.item,
            "finished": kart.finished,
        } for player_id, kart in self.players.items()]
        players.sort(key=lambda p: p["position"])
        return {
            "state": self.state,
            "countdown": self._countdown.value,
            "time": self.time,
            "players": players,
        }
