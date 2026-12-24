"""Eternal Cart — corrida de kart para videntes e para pessoas cegas.

Para quem enxerga, é um jogo gráfico de verdade, desenhado só com
formas e cores do pygame (sem nenhum asset externo): corrida pseudo-3D
em perspectiva com céu, cenário, pista que curva de verdade, zebras,
grama/terra, karts desenhados com piloto e cores próprias, caixas de
item, poças de óleo, HUD completo, minimapa de progresso, menus,
tutorial, lobby e tela de resultado com fundo gráfico.

Para quem não enxerga, continua 100% jogável só por áudio e teclado:
menus falados (leitor de tela/voz), motor contínuo, bipes de curva com
panorâmica, áudio posicional 3D de oponentes/itens/colisões e avisos
de posição/volta. Na primeira abertura o jogo pergunta — com a fala
forçada ativa, para a pessoa cega ouvir — se ela quer as opções de
acessibilidade; a escolha fica salva e pode ser mudada nas
Configurações. Desligada, somem a voz e os bipes posicionais, mas
ficam os gráficos e os sons básicos do jogo (motor e efeitos).

Programado contra as interfaces de ``track``, ``race``, ``audio``,
``config``, ``menus`` e ``net_client``. Se algum desses módulos ainda
não existir (ou falhar ao importar), usa-se uma implementação interna
mínima equivalente, para o jogo nunca quebrar na abertura.

A identidade visual vem de ``art`` (logo, karts, itens, painéis, fundo
das pistas e bandeira quadriculada; ver IDENTIDADE_VISUAL.md), sempre
com cache de superfícies para não redesenhar arte cara a cada quadro.
O desenho nunca é o único canal: tudo que aparece na tela também é
falado ou indicado por som posicional. Se ``art`` faltar, o cliente
volta ao desenho interno equivalente.
"""

from __future__ import annotations

import inspect
import math
import os
import random
import time

try:
    import pygame
except ImportError:  # main.py trata a mensagem amigável
    pygame = None

GAME_NAME = "Eternal Cart"
WINDOW_SIZE = (1024, 720)
FPS = 60

# ---------------------------------------------------------------------------
# Importação defensiva dos módulos irmãos
# ---------------------------------------------------------------------------


def _import_sibling(name):
    try:
        from importlib import import_module

        return import_module(f".{name}", __package__)
    except Exception:
        try:
            from importlib import import_module

            return import_module(f"kart_acessivel.{name}")
        except Exception:
            return None


_track_mod = _import_sibling("track")
_race_mod = _import_sibling("race")
_audio_mod = _import_sibling("audio")
_config_mod = _import_sibling("config")
_menus_mod = _import_sibling("menus")
_net_mod = _import_sibling("net_client")
_art_mod = _import_sibling("art")
#: Módulo de arte do designer (ou ``None``: desenho interno de reserva).
art = _art_mod

MAX_SPEED = getattr(_race_mod, "MAX_SPEED", 42.0) if _race_mod else 42.0

# ---------------------------------------------------------------------------
# Fallbacks mínimos (só usados se o módulo real não existir)
# ---------------------------------------------------------------------------


class _FbTrack:
    def __init__(self, name, description, lap_length, curves):
        self.name = name
        self.description = description
        self.lap_length = lap_length
        self._curves = curves  # lista de (início, fim, força -1..1)

    def curve_at(self, distance):
        d = distance % self.lap_length
        for start, end, strength in self._curves:
            if start <= d < end:
                return strength
        return 0.0


def _fb_get_tracks():
    return [
        _FbTrack(
            "Circuito do Parque",
            "Pista curta e amigável, com curvas suaves entre as árvores.",
            1200.0,
            [(300, 450, 0.5), (700, 850, -0.6), (1000, 1100, 0.4)],
        ),
        _FbTrack(
            "Serra Nebulosa",
            "Subidas e curvas fechadas na montanha. Exige atenção aos bipes.",
            1800.0,
            [(200, 400, -0.8), (600, 750, 0.9), (1100, 1300, -0.7), (1500, 1650, 0.8)],
        ),
        _FbTrack(
            "Praia do Farol",
            "Retas longas à beira-mar e duas curvas fortes perto do farol.",
            1500.0,
            [(500, 650, 0.85), (1150, 1300, -0.85)],
        ),
    ]


class _FbKart:
    def __init__(self, name, distance=0.0, lateral=0.0):
        self.name = name
        self.distance = distance
        self.lateral = lateral
        self.speed = 0.0
        self.item = None
        self.finished = False


class _FbRace:
    """Corrida simples de reserva, seguindo a mesma interface de race.Race."""

    def __init__(self, track, difficulty="normal", laps=3, num_opponents=7, seed=None):
        self.track = track
        self.difficulty = difficulty
        self.laps = laps
        self.rng = random.Random(seed)
        self.player = _FbKart("Você")
        names = ["Luna", "Theo", "Maya", "Ravi", "Iris", "Caio", "Nina", "Enzo"]
        self.opponents = [
            _FbKart(names[i % len(names)], distance=-4.0 * (i + 1),
                    lateral=self.rng.uniform(-0.6, 0.6))
            for i in range(num_opponents)
        ]
        self._opp_skill = [self.rng.uniform(0.72, 0.95) for _ in self.opponents]
        self.lap = 1
        self.position = num_opponents + 1
        self.state = "countdown"
        self.countdown = 3.0
        self.time = 0.0
        self._last_count = 4
        self._boost = 0.0
        self._next_item_box = 350.0
        self._curve_warned_at = -999.0
        self._was_offroad = False

    def update(self, dt, steer, accelerate, brake, use_item):
        events = []
        if self.state == "countdown":
            self.countdown -= dt
            value = int(self.countdown) + 1
            if self.countdown > 0 and value != self._last_count:
                self._last_count = value
                events.append(("countdown", {"value": value}))
            if self.countdown <= 0:
                self.state = "racing"
                events.append(("go", {}))
            return events
        if self.state == "finished":
            return events
        self.time += dt
        p = self.player
        top = MAX_SPEED * (1.35 if self._boost > 0 else 1.0)
        self._boost = max(0.0, self._boost - dt)
        if accelerate:
            p.speed = min(top, p.speed + 14.0 * dt)
        elif brake:
            p.speed = max(0.0, p.speed - 26.0 * dt)
        else:
            p.speed = max(0.0, p.speed - 4.0 * dt)
        curve = self.track.curve_at(p.distance + p.speed * 1.2)
        if abs(curve) > 0.35 and p.distance - self._curve_warned_at > 120:
            self._curve_warned_at = p.distance
            events.append(("curve_warning", {
                "direction": "right" if curve > 0 else "left",
                "strength": abs(curve)}))
        p.lateral += steer * dt * 1.6
        p.lateral -= self.track.curve_at(p.distance) * dt * (p.speed / MAX_SPEED) * 0.9
        p.lateral = max(-1.6, min(1.6, p.lateral))
        offroad = abs(p.lateral) > 1.0
        if offroad:
            p.speed = max(0.0, p.speed - 10.0 * dt)
            if not self._was_offroad:
                events.append(("offroad", {}))
        self._was_offroad = offroad
        p.distance += p.speed * dt
        if p.distance >= self._next_item_box:
            self._next_item_box += 400.0
            if p.item is None:
                p.item = self.rng.choice(["turbo", "cogumelo", "estrela", "banana"])
                events.append(("item_box", {"item": p.item}))
        if use_item and p.item:
            item, p.item = p.item, None
            if item in ("turbo", "cogumelo", "estrela"):
                self._boost = 2.5
            events.append(("item_used", {"item": item}))
        for opp, skill in zip(self.opponents, self._opp_skill):
            opp.speed = MAX_SPEED * skill
            opp.distance += opp.speed * dt
            if abs(opp.distance - p.distance) < 3.0 and abs(opp.lateral - p.lateral) < 0.25:
                if p.speed > opp.speed:
                    p.speed = opp.speed * 0.7
                    events.append(("collision", {"name": opp.name}))
                    opp.lateral += 0.5 if opp.lateral >= p.lateral else -0.5
        total = self.track.lap_length * self.laps
        new_lap = int(p.distance // self.track.lap_length) + 1
        if new_lap > self.lap and p.distance < total:
            self.lap = new_lap
            events.append(("lap", {"lap": self.lap}))
        ranking = sorted([p] + self.opponents, key=lambda k: -k.distance)
        new_pos = ranking.index(p) + 1
        if new_pos != self.position:
            self.position = new_pos
            events.append(("position", {"position": new_pos}))
        if p.distance >= total and not p.finished:
            p.finished = True
            self.state = "finished"
            events.append(("finished", {"position": self.position, "time": self.time}))
        return events


class _FbSpeech:
    available = False
    backend_name = "none"
    settings_controlled_by_reader = False
    rate_volume_applies = True

    def __init__(self, rate=180, volume=1.0):
        self.rate, self.volume = rate, volume
        self.enabled = True
        self.last_text = ""

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        return self.enabled

    def speak(self, text, interrupt=False, force=False):
        self.last_text = str(text)
        if not self.enabled and not force:
            return False
        print(f"[voz] {text}", flush=True)
        return True

    def set_rate(self, rate):
        self.rate = rate

    def set_volume(self, volume):
        self.volume = volume

    def stop(self):
        pass

    def attach_ducking(self, sound_bank):
        return sound_bank


class _FbSoundBank:
    def __init__(self, volume=1.0):
        self.volume = volume

    def play(self, name, pan=0.0, volume=1.0):
        pass

    def play_positional(self, name, rel_distance=0.0, rel_lateral=0.0,
                        volume=1.0):
        pan = max(-1.0, min(1.0, float(rel_lateral or 0.0)))
        level = float(volume or 0.0) / (1.0 + abs(float(rel_distance or 0.0)) / 18.0)
        self.play(name, pan=pan, volume=max(0.0, min(1.0, level)))

    def start_engine(self):
        pass

    def update_engine(self, speed_ratio, pan=0.0):
        pass

    def stop_engine(self):
        pass

    def stop_all(self):
        pass

    def set_volume(self, volume):
        self.volume = volume

    def duck(self, factor=None):
        pass

    def unduck(self):
        pass


class _FbSettings:
    def __init__(self, voice_volume=1.0, fx_volume=1.0, speech_rate=180, laps=3,
                 difficulty="normal", track_index=0, keys=None,
                 server_address="127.0.0.1", server_port=8765, player_name="Jogador",
                 accessibility_enabled=None):
        self.voice_volume = voice_volume
        self.fx_volume = fx_volume
        self.speech_rate = speech_rate
        self.laps = laps
        self.difficulty = difficulty
        self.track_index = track_index
        self.keys = keys or dict(_FB_DEFAULT_KEYS)
        self.server_address = server_address
        self.server_port = server_port
        self.player_name = player_name
        self.accessibility_enabled = accessibility_enabled

    def validate(self):
        self.laps = max(1, min(10, int(self.laps)))
        return self

    def save(self):
        pass

    @classmethod
    def load(cls):
        return cls()


_FB_DEFAULT_KEYS = {
    "accelerate": "up", "brake": "down", "steer_left": "left",
    "steer_right": "right", "use_item": "space", "pause": "p",
    "restart": "r", "confirm": "return", "back": "escape",
    "menu_up": "up", "menu_down": "down", "speak_status": "tab",
    "speak_item": "i", "repeat_speech": "f3", "silence_speech": "f4",
}
_FB_DIFFICULTIES = ["easy", "normal", "hard"]
_FB_DIFFICULTY_LABELS = {"easy": "Fácil", "normal": "Normal", "hard": "Difícil"}


class _FbMenuItem:
    def __init__(self, label, action=None, value=None, description=""):
        self.label, self.action, self.value, self.description = label, action, value, description


class _FbMenu:
    def __init__(self, title, items):
        self.title, self.items, self.index = title, list(items), 0

    @property
    def current(self):
        return self.items[self.index] if self.items else None

    def move(self, delta):
        if self.items:
            self.index = (self.index + delta) % len(self.items)
        return self.current

    def announcement(self):
        item = self.current
        if item is None:
            return self.title
        text = f"{self.title}. {item.label}"
        if item.description:
            text += f". {item.description}"
        return text


def _fb_accessibility_menu():
    return _FbMenu(
        "Você quer ativar as opções de acessibilidade, com leitor de "
        "tela, voz e áudio posicional?",
        [
            _FbMenuItem(
                "Sim, ativar acessibilidade", "accessibility_on", True,
                "Ativa o leitor de tela, a voz do jogo e o áudio "
                "posicional 3D. A escolha fica salva."),
            _FbMenuItem(
                "Não, desativar acessibilidade", "accessibility_off", False,
                "Joga sem leitor de tela, sem voz e sem áudio posicional. "
                "A escolha fica salva."),
        ])


def _fb_main_menu():
    return _FbMenu("Menu principal", [
        _FbMenuItem("Jogar offline", "play_offline", description="Corrida contra o computador"),
        _FbMenuItem("Jogar online", "play_online", description="Criar ou entrar em uma sala"),
        _FbMenuItem("Tutorial", "tutorial", description="Aprenda os comandos"),
        _FbMenuItem("Configurações", "settings", description="Voz, sons e corrida"),
        _FbMenuItem("Sair", "quit"),
    ])


def _fb_track_menu(tracks):
    return _FbMenu("Escolha a pista", [
        _FbMenuItem(t.name, "track", i, t.description) for i, t in enumerate(tracks)])


def _fb_difficulty_menu():
    return _FbMenu("Escolha a dificuldade", [
        _FbMenuItem(_FB_DIFFICULTY_LABELS[d], "difficulty", d) for d in _FB_DIFFICULTIES])


def _fb_pause_menu():
    return _FbMenu("Pausa", [
        _FbMenuItem("Continuar", "resume"),
        _FbMenuItem("Reiniciar corrida", "restart"),
        _FbMenuItem("Menu principal", "main_menu"),
        _FbMenuItem("Sair do jogo", "quit"),
    ])


def _fb_online_menu():
    return _FbMenu("Jogar online", [
        _FbMenuItem("Criar sala", "create_room", description="Você recebe um código para passar aos amigos"),
        _FbMenuItem("Entrar em sala", "join_room", description="Digite o código de 4 letras"),
        _FbMenuItem("Voltar", "back"),
    ])


def _fb_settings_menu(settings):
    accessibility = getattr(settings, "accessibility_enabled", None)
    accessibility_label = ("ativada" if accessibility is True else
                           "desativada" if accessibility is False else
                           "ainda não definida")
    return _FbMenu("Configurações", [
        _FbMenuItem(f"Acessibilidade: {accessibility_label}",
                    "settings_accessibility", accessibility,
                    "Liga ou desliga o leitor de tela, a voz e o áudio "
                    "posicional. Enter ou setas laterais alternam."),
        _FbMenuItem(f"Volume da voz: {int(settings.voice_volume * 100)}%", "settings_voice_volume"),
        _FbMenuItem(f"Volume dos efeitos: {int(settings.fx_volume * 100)}%", "settings_fx_volume"),
        _FbMenuItem(f"Velocidade da fala: {settings.speech_rate}", "settings_speech_rate"),
        _FbMenuItem(f"Voltas: {settings.laps}", "settings_laps"),
        _FbMenuItem(f"Dificuldade: {_FB_DIFFICULTY_LABELS.get(settings.difficulty, settings.difficulty)}",
                    "settings_difficulty"),
        _FbMenuItem("Voltar", "settings_back"),
    ])


_FB_TUTORIAL_PAGES = [
    "Bem-vindo ao Eternal Cart. Use as setas para cima e para baixo, ou W e S, "
    "para navegar nos menus. Enter confirma e Escape volta.",
    "Na corrida, seta para cima ou W acelera, seta para baixo ou S freia, e as "
    "setas laterais, ou A e D, viram o kart.",
    "Você ouve o motor o tempo todo: quanto mais agudo, mais rápido. Um bip à "
    "esquerda ou à direita avisa uma curva para aquele lado; vire para o lado do bip.",
    "Espaço usa o item que você pegou nas caixas de item. Tab fala sua posição, "
    "volta e velocidade. A tecla I fala qual item você tem. F3 repete a "
    "última fala e F4 cala a fala.",
    "P pausa a corrida, R reinicia e Escape pausa ou volta. Boa corrida!",
]


class _FbNetError(Exception):
    pass


class _FbNetClient:
    def __init__(self):
        self.connected = False
        self.player_id = None
        self.room_code = None
        self.is_host = False
        self.room = None
        self.snapshot = None
        self.results = None

    def connect(self, host, port):
        raise _FbNetError("Módulo de rede indisponível nesta instalação.")

    def create_room(self, *a):
        raise _FbNetError("Módulo de rede indisponível nesta instalação.")

    def join_room(self, *a):
        raise _FbNetError("Módulo de rede indisponível nesta instalação.")

    def send_ready(self):
        pass

    def send_start(self):
        pass

    def send_input(self, *a):
        pass

    def leave(self):
        pass

    def close(self):
        pass

    def poll(self):
        return []

    def wait_for(self, types, timeout):
        return None


# ---------------------------------------------------------------------------
# Resolução das implementações reais ou de reserva
# ---------------------------------------------------------------------------

get_tracks = getattr(_track_mod, "get_tracks", None) or _fb_get_tracks
Race = getattr(_race_mod, "Race", None) or _FbRace
Speech = getattr(_audio_mod, "Speech", None) or _FbSpeech
SoundBank = getattr(_audio_mod, "SoundBank", None) or _FbSoundBank
Settings = getattr(_config_mod, "Settings", None) or _FbSettings
DEFAULT_KEYS = getattr(_config_mod, "DEFAULT_KEYS", None) or _FB_DEFAULT_KEYS
DIFFICULTIES = getattr(_config_mod, "DIFFICULTIES", None) or _FB_DIFFICULTIES
DIFFICULTY_LABELS = getattr(_config_mod, "DIFFICULTY_LABELS", None) or _FB_DIFFICULTY_LABELS
Menu = getattr(_menus_mod, "Menu", None) or _FbMenu
MenuItem = getattr(_menus_mod, "MenuItem", None) or _FbMenuItem
accessibility_menu = getattr(_menus_mod, "accessibility_menu", None) \
    or _fb_accessibility_menu
main_menu = getattr(_menus_mod, "main_menu", None) or _fb_main_menu
track_menu = getattr(_menus_mod, "track_menu", None) or _fb_track_menu
difficulty_menu = getattr(_menus_mod, "difficulty_menu", None) or _fb_difficulty_menu
pause_menu = getattr(_menus_mod, "pause_menu", None) or _fb_pause_menu
online_menu = getattr(_menus_mod, "online_menu", None) or _fb_online_menu
settings_menu = getattr(_menus_mod, "settings_menu", None) or _fb_settings_menu
TUTORIAL_PAGES = getattr(_menus_mod, "TUTORIAL_PAGES", None) or _FB_TUTORIAL_PAGES
NetClient = getattr(_net_mod, "NetClient", None) or _FbNetClient
NetError = getattr(_net_mod, "NetError", None) or _FbNetError

ITEM_NAMES = {
    "turbo": "turbo", "boost": "turbo", "mushroom": "cogumelo",
    "cogumelo": "cogumelo", "banana": "banana", "shell": "casco",
    "casco": "casco", "star": "estrela", "estrela": "estrela",
    "bomb": "bomba", "bomba": "bomba", "lightning": "raio", "raio": "raio",
    "coin": "moeda", "moeda": "moeda", "ghost": "fantasma",
    "escudo": "escudo", "oleo": "óleo", "óleo": "óleo",
}


def item_name(item):
    if not item:
        return None
    key = str(item).strip().lower()
    return ITEM_NAMES.get(key, key.replace("_", " "))


def _get(obj, key, default=None):
    """Lê ``key`` de dict ou objeto, sem levantar exceção."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _load_settings():
    try:
        loader = getattr(_config_mod, "load", None)
        if callable(loader):
            settings = loader()
            if settings is not None:
                return settings
    except Exception:
        pass
    try:
        loader = getattr(Settings, "load", None)
        if callable(loader):
            settings = loader()
            if settings is not None:
                return settings
    except Exception:
        pass
    try:
        return Settings()
    except Exception:
        return _FbSettings()


def _save_settings(settings):
    try:
        saver = getattr(settings, "save", None)
        if callable(saver):
            saver()
            return
    except TypeError:
        pass
    except Exception:
        return
    try:
        saver = getattr(_config_mod, "save", None)
        if callable(saver):
            saver(settings)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Mapeamento de teclas
# ---------------------------------------------------------------------------

_KEY_ALIASES = {
    "esc": "ESCAPE", "escape": "ESCAPE", "enter": "RETURN", "return": "RETURN",
    "space": "SPACE", "espaco": "SPACE", "espaço": "SPACE", "tab": "TAB",
    "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT",
    "backspace": "BACKSPACE", "shift": "LSHIFT", "ctrl": "LCTRL",
    "control": "LCTRL", "alt": "LALT",
}


def pygame_key(name):
    """Converte um nome de tecla das configurações para constante do pygame."""
    if pygame is None or name is None:
        return None
    if isinstance(name, int):
        return name
    text = str(name).strip().lower()
    if not text:
        return None
    const = _KEY_ALIASES.get(text, text.upper())
    key = getattr(pygame, "K_" + const, None)
    if key is None and len(text) == 1:
        key = getattr(pygame, "K_" + text, None)  # letras: K_a..K_z
    return key


def _normalize_accessibility(value):
    """Normaliza a escolha de acessibilidade para True/False/None.

    ``None`` = nunca perguntado (primeira abertura: perguntar). Aceita
    booleanos e as strings que ``config`` aceita, por robustez.
    """
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("sim", "true", "on", "1"):
            return True
        if text in ("nao", "não", "false", "off", "0"):
            return False
    return None


# Estados da máquina de telas
ST_ACCESSIBILITY = "accessibility"
ST_MAIN = "main"
ST_TRACK = "track"
ST_DIFFICULTY = "difficulty"
ST_TUTORIAL = "tutorial"
ST_SETTINGS = "settings"
ST_SETTINGS_TEXT = "settings_text"
ST_ONLINE = "online"
ST_JOIN_CODE = "join_code"
ST_LOBBY = "lobby"
ST_RACE = "race"
ST_PAUSE = "pause"
ST_FINISHED = "finished"
ST_ONLINE_RACE = "online_race"
ST_ONLINE_FINISHED = "online_finished"


# ---------------------------------------------------------------------------
# Gráficos (tudo desenhado por código, sem assets externos)
# ---------------------------------------------------------------------------

#: Cor da carroceria de cada kart (índice 0 = jogador; demais, oponentes).
KART_COLORS = [
    (0, 170, 255),    # jogador: azul-ciano
    (235, 55, 55),    # vermelho
    (255, 140, 0),    # laranja
    (155, 80, 230),   # roxo
    (40, 200, 90),    # verde
    (255, 90, 180),   # rosa
    (250, 210, 40),   # amarelo
    (0, 200, 190),    # turquesa
    (240, 240, 240),  # branco
    (120, 200, 60),   # verde-limão
]

#: Tema visual por pista: céu, cenário, grama/terra e tipo de enfeite.
TRACK_THEMES = [
    {  # Vale do Eco: dia verde entre colinas
        "sky_top": (52, 130, 215), "sky_bottom": (175, 225, 250),
        "sun": (255, 235, 130), "sun_y": 86,
        "mountain": (86, 135, 110), "hill": (58, 150, 76),
        "grass": ((76, 172, 76), (60, 150, 64)),
        "dirt": ((152, 112, 72), (138, 100, 64)),
        "scenery": "tree", "sea": None,
    },
    {  # Serra da Neblina: entardecer roxo na montanha
        "sky_top": (48, 44, 105), "sky_bottom": (225, 145, 105),
        "sun": (255, 170, 90), "sun_y": 205,
        "mountain": (78, 66, 110), "hill": (52, 82, 68),
        "grass": ((64, 124, 74), (52, 106, 62)),
        "dirt": ((128, 104, 84), (112, 90, 72)),
        "scenery": "pine", "sea": None,
    },
    {  # Circuito do Farol: pôr do sol à beira-mar
        "sky_top": (38, 115, 200), "sky_bottom": (255, 195, 125),
        "sun": (255, 190, 95), "sun_y": 190,
        "mountain": (96, 118, 148), "hill": (214, 186, 128),
        "grass": ((228, 200, 142), (212, 182, 122)),
        "dirt": ((192, 156, 106), (176, 140, 94)),
        "scenery": "palm", "sea": (38, 140, 190),
    },
]


if _art_mod is not None:
    # Paleta/temas oficiais do designer (mesma ordem de cores e pistas;
    # os temas trazem também asphalt/rumble/accent/fog/name).
    try:
        KART_COLORS = [tuple(color) for color in _art_mod.KART_COLORS]
        TRACK_THEMES = list(_art_mod.TRACK_THEMES)
    except Exception:
        pass


def _reset_art_font_cache():
    """Limpa o cache de fontes do art.py (contorno, sem editar art.py).

    O ``_FONT_CACHE`` do art.py guarda objetos ``pygame.font.Font``
    entre sessões: depois de um ``pygame.quit()`` e um novo
    ``pygame.init()`` no mesmo processo (testes, reabrir o jogo),
    reutilizar a fonte velha derruba o processo (segfault confirmado
    headless). Limpar o cache na abertura e no fechamento do cliente
    força fontes novas da sessão atual.
    """
    if _art_mod is not None:
        cache = getattr(_art_mod, "_FONT_CACHE", None)
        if isinstance(cache, dict):
            cache.clear()


def _shade(color, factor):
    """Clareia (factor>1) ou escurece (factor<1) uma cor RGB."""
    return tuple(max(0, min(255, int(channel * factor))) for channel in color)


class Game:
    """Jogo completo: gráficos pseudo-3D, menus falados, corrida
    offline e online — jogável com os olhos ou só com os ouvidos."""

    def __init__(self, smoke=False):
        if pygame is None:
            raise RuntimeError("pygame não está instalado")
        self.smoke = smoke or os.environ.get("ETERNAL_CART_SMOKE") == "1"
        self.smoke_frames = int(os.environ.get("ETERNAL_CART_SMOKE_FRAMES", "150"))
        self.settings = _load_settings()
        try:
            self.settings.validate()
        except Exception:
            pass
        self.tracks = list(get_tracks()) or _fb_get_tracks()

        pygame.init()
        _reset_art_font_cache()
        try:
            pygame.mixer.init()
        except Exception:
            pass
        # Janela redimensionável + tela cheia (F11): tudo é desenhado num
        # quadro lógico fixo de 1024x720 e escalado com letterbox para a
        # janela real, então nenhum layout quebra ao redimensionar.
        self.fullscreen = bool(os.environ.get("ETERNAL_CART_FULLSCREEN"))
        flags = pygame.FULLSCREEN if self.fullscreen else pygame.RESIZABLE
        self.display = pygame.display.set_mode(WINDOW_SIZE, flags)
        self.screen = pygame.Surface(WINDOW_SIZE)
        self._window_size = WINDOW_SIZE
        self._click_rects = []  # (rect lógico, ação) registrados ao desenhar
        pygame.display.set_caption(GAME_NAME)
        self.clock = pygame.time.Clock()
        self.font_huge = pygame.font.SysFont(None, 190, bold=True)
        self.font_title = pygame.font.SysFont(None, 84, bold=True)
        self.font_big = pygame.font.SysFont(None, 64, bold=True)
        self.font = pygame.font.SysFont(None, 44)
        self.font_medium = pygame.font.SysFont(None, 36, bold=True)
        self.font_small = pygame.font.SysFont(None, 32)
        self.font_tiny = pygame.font.SysFont(None, 25, bold=True)

        self.speech = self._make_speech()
        self.sounds = self._make_sounds()
        # Ducking: motor/efeitos baixam sozinhos enquanto a voz fala.
        self._attach_ducking()
        self.keymap = self._build_keymap()
        # Cache de superfícies da arte (logo, karts, painéis, fundo):
        # redesenhar o logo grande a cada quadro custaria dezenas de ms.
        self._art_cache = {}
        self._bg_cache = {}
        self._last_speech_text = ""

        # Acessibilidade: True/False = escolha salva; None = primeira
        # abertura (a primeira tela pergunta, com a fala forçada).
        self.accessibility_enabled = _normalize_accessibility(
            getattr(self.settings, "accessibility_enabled", None))
        self._apply_speech_enabled()
        # Estado só visual (gráficos para videntes).
        self._notice_text = ""
        self._notice_until = 0.0
        self._result_lines = []
        self._result_position = None
        self._steer_visual = 0.0
        self._go_flash_until = 0.0
        self._countdown_value = None
        # Áudio posicional: último bip por oponente e distância anterior
        # (para detectar a passagem ao lado).
        self._positional_last = {}
        self._positional_prev = {}
        self._item_near_last = 0.0
        self._item_near_box = None       # caixa já anunciada por voz
        self._whoosh_last = 0.0          # teto global do opponent_pass
        self._engine_keys_on = set()     # motores posicionais ligados
        # Orientação contínua (curva/fora da pista/óleo).
        self._curve_beep_last = 0.0
        self._curve_beep_side = 0
        self._was_in_curve = False
        self._offroad_beep_last = 0.0
        self._was_offroad = False
        self._oil_warn_last = 0.0
        self._oil_warn_key = None
        # Escalonador de fala do cliente: urgentes interrompem, o resto
        # coalesce num único pendente (o mais novo) e fala velha é
        # descartada em vez de atrasar avisos importantes.
        self._speech_busy_until = 0.0
        self._speech_pending = None      # dict(text, priority, key, at, force)
        self._speech_last_by_key = {}
        self._items_announced = set()    # item já explicado uma vez
        self._track_announced_at = 0.0   # p/ não cortar o anúncio da pista
        self._countdown_spoken = set()

        self.state = ST_MAIN
        self.menu = None
        self.running = True
        self.frame = 0

        # Corrida offline
        self.race = None
        self.selected_track_index = self._clamp_track(
            getattr(self.settings, "track_index", 0))
        self.selected_difficulty = getattr(self.settings, "difficulty", "normal")
        self._use_item_pressed = False
        self._last_position = None
        self._last_curve_speech = 0.0
        self._last_offroad_speech = 0.0
        self._last_collision_speech = 0.0
        self._last_position_speech = 0.0

        # Tutorial
        self.tutorial_page = 0

        # Online
        self.net = None
        self.join_code = ""
        self._lobby_players = []         # nomes exibidos (desambiguados)
        self._lobby_state = {}           # id -> {name, ready, is_host}
        self._lobby_confirmed = False    # servidor confirmou a entrada?
        self._lobby_track_index = None   # pista da sala (não a offline)
        self._lobby_laps = None          # voltas da sala
        self._my_ready = False
        self._host_start_armed = False
        self._was_host = False
        self._lobby_announced_code = None
        self._online_snapshot = None
        self._online_last_position = None
        self._online_last_lap = None
        self._online_last_countdown = None
        self._input_timer = 0.0
        self._engine_on = False

    # -- construção de áudio -------------------------------------------------
    def _make_speech(self):
        rate = getattr(self.settings, "speech_rate", 180)
        volume = getattr(self.settings, "voice_volume", 1.0)
        for args in ((rate, volume), (rate,), ()):
            try:
                return Speech(*args)
            except Exception:
                continue
        return _FbSpeech(rate if isinstance(rate, (int, float)) else 180, volume)

    def _make_sounds(self):
        volume = getattr(self.settings, "fx_volume", 1.0)
        for args in ((volume,), ()):
            try:
                return SoundBank(*args)
            except Exception:
                continue
        return _FbSoundBank(volume)

    def _attach_ducking(self):
        """Liga ``speech.attach_ducking(sounds)`` se a API existir."""
        attach = getattr(self.speech, "attach_ducking", None)
        if callable(attach):
            try:
                attach(self.sounds)
            except Exception:
                pass

    def _reader_controls_speech(self):
        """True se volume/velocidade da fala são do leitor de tela.

        Nesse caso (NVDA via accessible_output2) os ajustes do jogo não
        mudam a fala, e as Configurações precisam avisar isso em vez de
        fingir que valem.
        """
        try:
            controlled = getattr(self.speech,
                                 "settings_controlled_by_reader", None)
            if controlled is not None:
                return bool(controlled)
            applies = getattr(self.speech, "rate_volume_applies", None)
            if applies is not None:
                return not bool(applies)
        except Exception:
            pass
        return False

    def _speech_available(self):
        """True se algum backend de fala (leitor/TTS) foi encontrado."""
        try:
            return bool(getattr(self.speech, "available", True))
        except Exception:
            return True

    def _build_keymap(self):
        """Ação -> conjunto de teclas pygame (configuração + padrões)."""
        configured = getattr(self.settings, "keys", None) or {}
        defaults = {
            "accelerate": ["up", "w"], "brake": ["down", "s"],
            "steer_left": ["left", "a"], "steer_right": ["right", "d"],
            "use_item": ["space"], "pause": ["p"], "restart": ["r"],
            "confirm": ["return"], "back": ["escape"],
            "menu_up": ["up", "w"], "menu_down": ["down", "s"],
            "speak_status": ["tab"], "speak_item": ["i"],
            "repeat_speech": ["f3"], "silence_speech": ["f4"],
        }
        keymap = {}
        for action, names in defaults.items():
            keys = {pygame_key(n) for n in names}
            extra = configured.get(action) if isinstance(configured, dict) else None
            if extra is not None:
                for name in (extra if isinstance(extra, (list, tuple)) else [extra]):
                    keys.add(pygame_key(name))
            keymap[action] = {k for k in keys if k is not None}
        return keymap

    def _clamp_track(self, index):
        try:
            return max(0, min(len(self.tracks) - 1, int(index)))
        except (TypeError, ValueError):
            return 0

    # -- acessibilidade ------------------------------------------------------
    @property
    def accessibility_on(self):
        """True se a voz/áudio posicional devem estar ativos agora.

        Na primeira abertura (escolha ainda ``None``) a tela da pergunta
        fala com ``force=True``; aqui, ``None`` conta como ligado para a
        pergunta nunca ficar muda.
        """
        return self.accessibility_enabled is not False

    def _apply_speech_enabled(self):
        """Espelha a escolha em ``Speech.set_enabled`` (defensivo)."""
        enabled = self.accessibility_on
        setter = getattr(self.speech, "set_enabled", None)
        if callable(setter):
            try:
                setter(enabled)
                return
            except Exception:
                pass
        try:
            self.speech.enabled = enabled
        except Exception:
            pass

    def _set_accessibility(self, enabled, save=True):
        """Grava a escolha (settings + disco) e aplica na fala."""
        self.accessibility_enabled = bool(enabled)
        try:
            self.settings.accessibility_enabled = bool(enabled)
        except Exception:
            pass
        if save:
            _save_settings(self.settings)
        self._apply_speech_enabled()
        if not enabled:
            self._speech_pending = None
            self._stop_positional_engines()

    def _make_settings_menu(self):
        """Menu de configurações garantindo o item de acessibilidade."""
        menu = settings_menu(self.settings)
        items = self._menu_items(menu)
        if not any(getattr(item, "action", "") == "settings_accessibility"
                   for item in items):
            value = self.accessibility_enabled
            label = ("ativada" if value is True else
                     "desativada" if value is False else "ainda não definida")
            item = MenuItem(
                f"Acessibilidade: {label}", "settings_accessibility", value,
                "Liga ou desliga o leitor de tela, a voz e o áudio "
                "posicional. Enter ou setas laterais alternam; a escolha "
                "fica salva.")
            try:
                menu.items = [item] + items
            except Exception:
                pass
            items = self._menu_items(menu)
        if self._reader_controls_speech():
            # A fala sai pelo leitor do jogador: volume/velocidade daqui
            # não valem. Avisa na descrição (falada e escrita) dos dois
            # ajustes, sem duplicar se o menu for reconstruído.
            warning = (" Atenção: agora quem controla o volume e a "
                       "velocidade da fala é o seu leitor de tela; este "
                       "ajuste do jogo não muda a fala.")
            for item in items:
                if getattr(item, "action", "") in (
                        "settings_voice_volume", "settings_speech_rate"):
                    description = str(getattr(item, "description", "") or "")
                    if "quem controla o volume" not in description:
                        try:
                            item.description = description + warning
                        except Exception:
                            pass
        return menu

    # -- fala e sons ---------------------------------------------------------
    def _speech_estimate(self, text):
        """Segundos estimados da fala (p/ não enfileirar aviso velho)."""
        rate = getattr(self.settings, "speech_rate", 180)
        chars_per_second = 15.0
        if isinstance(rate, (int, float)) and rate > 20:
            chars_per_second = max(7.0, min(34.0, rate / 60.0 * 5.2))
        return 0.25 + len(str(text)) / chars_per_second

    def _speech_is_busy(self, now):
        checker = getattr(self.speech, "is_speaking", None)
        if callable(checker):
            try:
                if checker():
                    return True
                # Backend diz que calou: a estimativa não manda mais.
                if now >= self._speech_busy_until - 1.5:
                    return False
            except Exception:
                pass
        return now < self._speech_busy_until

    def _speak_now(self, text, interrupt, force, priority=None,
                   key=None, max_age=None):
        # Última fala de verdade (para a tecla F3 repetir): pendentes
        # descartados pelo escalonador não entram aqui.
        self._last_speech_text = str(text)
        available = getattr(self.speech, "available", True)
        if not available:
            print(f"[voz] {text}", flush=True)
        speak_fn = self.speech.speak
        try:
            params = inspect.signature(speak_fn).parameters
        except (TypeError, ValueError):
            params = {}
        kwargs = {}
        if "interrupt" in params or not params:
            kwargs["interrupt"] = interrupt
        if "force" in params:
            kwargs["force"] = force
        if priority is not None and "priority" in params:
            kwargs["priority"] = priority
        if key is not None and "key" in params:
            kwargs["key"] = key
        if max_age is not None and "ttl" in params:
            kwargs["ttl"] = max_age
        try:
            speak_fn(text, **kwargs)
        except TypeError:
            try:
                speak_fn(text)
            except Exception:
                print(f"[voz] {text}", flush=True)
        except Exception:
            print(f"[voz] {text}", flush=True)
        self._speech_busy_until = time.monotonic() \
            + self._speech_estimate(text)

    def speak(self, text, interrupt=True, force=False, priority=None,
              key=None, max_age=4.0):
        """Fala ``text`` respeitando a escolha de acessibilidade.

        Prioridades (o cliente coalesce/descarta fala velha mesmo se o
        backend só tiver fila simples):
        - ``urgent`` (ou ``interrupt=True``, padrão dos menus): fala já,
          interrompendo e descartando qualquer pendente;
        - ``normal``: se a voz está ocupada, guarda só o pendente mais
          novo (avisos do mesmo ``key`` substituem o anterior) e fala
          quando liberar, se ainda estiver fresco (``max_age``);
        - ``low``: só fala se a voz estiver livre; senão vira pendente
          descartável, que qualquer aviso normal/urgente substitui.
        Desligada: nenhum anúncio, exceto com ``force=True``.
        """
        if not text:
            return
        text = str(text)
        if getattr(self, "state", None) == ST_ACCESSIBILITY:
            force = True
        if not force and not self.accessibility_on:
            return
        if priority is None:
            priority = "urgent" if interrupt else "normal"
        now = time.monotonic()
        if priority == "urgent" or force:
            self._speech_pending = None
            self._speak_now(text, interrupt=True, force=force,
                            priority=priority, key=key)
            return
        if not self._speech_is_busy(now) and self._speech_pending is None:
            self._speak_now(text, interrupt=False, force=force,
                            priority=priority, key=key, max_age=max_age)
            return
        pending = self._speech_pending
        if pending is not None and pending["priority"] == "normal" \
                and priority == "low":
            return  # não deixa aviso fraco atropelar um normal
        self._speech_pending = {"text": text, "priority": priority,
                                "key": key, "at": now, "force": force,
                                "max_age": max_age}

    def speak_throttled(self, key, text, interval, priority="normal",
                        max_age=4.0):
        """Fala no máximo uma vez por ``interval`` segundos por chave."""
        now = time.monotonic()
        if now - self._speech_last_by_key.get(key, -1e9) < interval:
            # Mesmo throttlado, um aviso normal atualiza o pendente da
            # mesma chave (vale o valor mais novo, ex.: posição).
            pending = self._speech_pending
            if pending is not None and pending.get("key") == key:
                pending["text"] = str(text)
                pending["at"] = now
            return False
        self._speech_last_by_key[key] = now
        self.speak(text, interrupt=(priority == "urgent"),
                   priority=priority, key=key, max_age=max_age)
        return True

    def _flush_pending_speech(self):
        """Fala o pendente quando a voz libera; descarta se envelheceu."""
        pending = self._speech_pending
        if pending is None:
            return
        now = time.monotonic()
        if now - pending["at"] > pending.get("max_age", 4.0):
            self._speech_pending = None
            return
        if self._speech_is_busy(now):
            return
        self._speech_pending = None
        if not pending["force"] and not self.accessibility_on:
            return
        self._speak_now(pending["text"], interrupt=False,
                        force=pending["force"],
                        priority=pending["priority"],
                        key=pending.get("key"),
                        max_age=pending.get("max_age"))

    def _repeat_last_speech(self):
        """F3: repete a última fala (consulta barata, padrão audiogame).

        Na primeira tela a fala é forçada (dá para reouvir a pergunta);
        com a acessibilidade desligada, respeita o silêncio escolhido
        (F2 religa). Tab continua sendo a consulta de posição/volta.
        """
        text = getattr(self, "_last_speech_text", "")
        if text:
            self.speak(text, priority="urgent", key="repeat")
        else:
            self.speak("Nada para repetir ainda. F3 repete a última "
                       "fala e F4 cala a fala.", priority="urgent")

    def _silence_speech(self):
        """F4: cala a fala atual e descarta o pendente do cliente.

        Não apaga a última fala: F3 continua podendo repeti-la. O aviso
        visual confirma para quem enxerga; quem não enxerga ouve a fala
        parar, que é a própria confirmação.
        """
        self._speech_pending = None
        self._speech_busy_until = 0.0
        stop = getattr(self.speech, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                pass
        self._notice_text = "Fala calada. F3 repete a última fala."
        self._notice_until = time.monotonic() + 2.5

    def play(self, name, pan=0.0, volume=1.0):
        try:
            return self.sounds.play(name, pan=pan, volume=volume)
        except TypeError:
            try:
                return self.sounds.play(name)
            except Exception:
                return False
        except Exception:
            return False

    def play_positional(self, name, rel_distance=0.0, rel_lateral=0.0,
                        volume=1.0):
        """Toca ``name`` posicionado (áudio 3D) em relação ao jogador.

        ``rel_distance``: metros à frente (positivo) ou atrás
        (negativo); ``rel_lateral``: lateral do outro menos a do
        jogador (negativo = à esquerda). Usa
        ``SoundBank.play_positional`` adaptando-se à assinatura real;
        se o método não existir, cai para ``play(name, pan=...)`` com
        volume atenuado pela distância. Com a acessibilidade desligada
        vira efeito básico centrado, sem posicionamento.
        """
        try:
            rel_distance = float(rel_distance or 0.0)
        except (TypeError, ValueError):
            rel_distance = 0.0
        try:
            rel_lateral = float(rel_lateral or 0.0)
        except (TypeError, ValueError):
            rel_lateral = 0.0
        # Contrato do áudio posicional: lateral relativa em -1..1.
        rel_lateral = max(-1.0, min(1.0, rel_lateral))
        if not self.accessibility_on:
            return self.play(name, pan=0.0, volume=volume)
        method = getattr(self.sounds, "play_positional", None)
        if callable(method):
            values = {
                "name": name, "sound": name, "sound_name": name,
                "effect": name,
                "rel_distance": rel_distance,
                "relative_distance": rel_distance,
                "distance": rel_distance, "distance_ahead": rel_distance,
                "ahead": rel_distance, "dz": rel_distance,
                "forward": rel_distance, "z": rel_distance,
                "depth": rel_distance,
                "rel_lateral": rel_lateral,
                "relative_lateral": rel_lateral,
                "lateral": rel_lateral, "side": rel_lateral,
                "dx": rel_lateral, "x": rel_lateral,
                "pan": max(-1.0, min(1.0, rel_lateral * 0.8)),
                "volume": volume, "gain": volume, "level": volume,
            }
            try:
                params = inspect.signature(method).parameters
            except (TypeError, ValueError):
                params = {}
            kwargs = {key: values[key] for key in params if key in values}
            required = [key for key, param in params.items()
                        if param.default is inspect.Parameter.empty
                        and param.kind in (param.POSITIONAL_ONLY,
                                           param.POSITIONAL_OR_KEYWORD,
                                           param.KEYWORD_ONLY)]
            try:
                if params and all(key in kwargs for key in required):
                    return method(**kwargs)
                return method(name, rel_distance, rel_lateral)
            except TypeError:
                try:
                    return method(name, rel_distance, rel_lateral)
                except Exception:
                    pass
            except Exception:
                pass
        # Fallback defensivo: panorâmica + atenuação pela distância.
        pan = max(-1.0, min(1.0, rel_lateral * 0.8))
        level = volume / (1.0 + abs(rel_distance) / 18.0)
        if rel_distance < 0:
            level *= 0.6
        return self.play(name, pan=pan, volume=max(0.0, min(1.0, level)))

    def _opponent_relative(self, name):
        """(distância, lateral) relativos do oponente ``name``, ou None."""
        view = self._race_view()
        if not view:
            return None
        for opponent in view["opponents"]:
            if opponent["name"] == name:
                return (opponent["distance"] - view["distance"],
                        opponent["lateral"] - view["lateral"])
        return None

    def _next_curve(self, view):
        """Próxima curva relevante: (distância até começar, força com sinal).

        Varre a pista à frente (inclusive curvas leves, a partir de 0,18)
        usando só ``curve_at``; se já está numa curva que continua por
        mais de 25 m, orienta por ela; perto do fim dela, já aponta a
        próxima (curva em S). Distância 0 = já está na curva.
        """
        track = view["track"]
        distance = view["distance"]

        def curve_at(offset):
            try:
                return float(track.curve_at(distance + offset))
            except Exception:
                return 0.0

        current = curve_at(0.0)
        if abs(current) >= 0.18:
            # Quanto falta para esta curva acabar (mesmo sinal)?
            remaining = 0.0
            while remaining < 160.0:
                value = curve_at(remaining + 10.0)
                if abs(value) < 0.15 or (value < 0) != (current < 0):
                    break
                remaining += 10.0
            if remaining >= 25.0:
                strength = max((abs(curve_at(o)) for o in (0, 20, 40)),
                               default=abs(current))
                return 0.0, (strength if current > 0 else -strength)
        offset = 10.0
        while offset <= 150.0:
            value = curve_at(offset)
            if abs(value) >= 0.18:
                strength = max(abs(value), abs(curve_at(offset + 30.0)),
                               abs(curve_at(offset + 60.0)))
                return offset, (strength if value > 0 else -strength)
            offset += 10.0
        return None, 0.0

    def _update_guidance_audio(self, view, now):
        """Orientação contínua: curva por proximidade e fora da pista.

        Bip de curva repetido, com pan proporcional à força e ritmo que
        acelera ao aproximar (curvas leves também bipam, mais baixas e
        mais centradas); fim de curva anunciado; fora da pista com som
        contínuo panoramizado para o lado de voltar e voz dizendo o
        lado. Só com acessibilidade ligada.
        """
        if view.get("race_state") != "racing":
            return
        lateral = view["lateral"]
        offroad = abs(lateral) > 1.0
        if offroad:
            return_side = -1.0 if lateral > 0 else 1.0  # lado do asfalto
            if now - self._offroad_beep_last >= 0.45:
                self._offroad_beep_last = now
                excess = min(1.0, (abs(lateral) - 1.0) / 0.6)
                self.play("offroad", pan=return_side * (0.45 + 0.45 * excess),
                          volume=0.65 + 0.35 * excess)
            side_word = "esquerda" if return_side < 0 else "direita"
            if not self._was_offroad:
                self._last_offroad_speech = now
                self.speak(f"Fora da pista! Vire para a {side_word} "
                           "para voltar!", priority="urgent")
            elif now - self._last_offroad_speech >= 4.0:
                self._last_offroad_speech = now
                self.speak(f"Vire para a {side_word}!", priority="urgent")
        elif self._was_offroad:
            self.play("lap", volume=0.5)
            self.speak_throttled("back_on_track", "De volta à pista.",
                                 6.0, priority="low")
        self._was_offroad = offroad

        ahead, strength = self._next_curve(view)
        in_curve = ahead == 0.0
        if self._was_in_curve and not in_curve and (ahead is None
                                                    or ahead > 70.0):
            self.play("curve", pan=0.0, volume=0.35)
            self.speak_throttled("curve_end", "Fim da curva, reta à frente.",
                                 8.0, priority="low")
        self._was_in_curve = in_curve
        if ahead is None or offroad:
            return
        if view["speed"] < 2.0:
            interval = 1.6
        elif ahead <= 0:
            interval = 0.34
        elif ahead <= 20:
            interval = 0.40
        elif ahead <= 40:
            interval = 0.55
        elif ahead <= 70:
            interval = 0.80
        elif ahead <= 110:
            interval = 1.10
        else:
            interval = 1.50
        side = 1 if strength > 0 else -1
        if now - self._curve_beep_last < interval \
                and side == self._curve_beep_side:
            return
        self._curve_beep_last = now
        self._curve_beep_side = side
        magnitude = min(1.0, abs(strength))
        pan = side * (0.25 + 0.70 * magnitude)
        proximity = 1.0 if ahead <= 20 else 0.8 if ahead <= 60 else 0.6
        self.play("curve", pan=pan,
                  volume=(0.45 + 0.55 * magnitude) * proximity)

    def _update_positional_audio(self):
        """Áudio posicional com teto global (sem parede de ruído).

        ``opponent_pass``: no máximo um whoosh por intervalo global, só
        do oponente mais próximo (passagem ao lado tem prioridade, mas
        também respeita um intervalo mínimo). Motores posicionais: só
        os 3 oponentes mais próximos. Caixa de item: ping com o lado da
        caixa mais perto da sua lateral, ritmo pela proximidade. Óleo
        no caminho à frente é avisado por voz uma vez por poça.
        """
        if not self.accessibility_on:
            return
        if self.state not in (ST_RACE, ST_ONLINE_RACE):
            return
        view = self._race_view()
        if not view or view.get("race_state") == "countdown":
            return
        now = time.monotonic()
        self._update_guidance_audio(view, now)

        # --- whoosh: um só, o mais relevante, com teto global ---
        candidates = []
        for opponent in view["opponents"]:
            rel_distance = opponent["distance"] - view["distance"]
            rel_lateral = opponent["lateral"] - view["lateral"]
            key = opponent.get("id") or opponent["name"]
            previous = self._positional_prev.get(key)
            self._positional_prev[key] = rel_distance
            passing = (previous is not None and previous != 0
                       and (previous < 0) != (rel_distance < 0)
                       and abs(rel_distance) < 12.0)
            if passing or abs(rel_distance) <= 38.0:
                candidates.append((0 if passing else 1,
                                   abs(rel_distance), opponent,
                                   rel_distance, rel_lateral, passing))
        if candidates:
            candidates.sort(key=lambda entry: (entry[0], entry[1]))
            _rank, nearest, opponent, rel_distance, rel_lateral, passing = \
                candidates[0]
            interval = 0.45 if passing else \
                0.9 if nearest < 15.0 else \
                1.4 if nearest < 28.0 else 2.0
            if now - self._whoosh_last >= interval:
                self._whoosh_last = now
                result = self.play_positional(
                    "opponent_pass", rel_distance, rel_lateral,
                    volume=1.0 if passing else 0.7)
                if result is False and getattr(self.sounds, "available",
                                               True):
                    self.play_positional("turbo", rel_distance, rel_lateral,
                                         volume=0.3)

        # --- motores posicionais: só os 3 mais próximos (até 60 m) ---
        method = getattr(self.sounds, "update_positional_engine", None)
        if callable(method):
            nearby = sorted(
                view["opponents"],
                key=lambda o: abs(o["distance"] - view["distance"]))[:3]
            active = set()
            for opponent in nearby:
                rel_distance = opponent["distance"] - view["distance"]
                if abs(rel_distance) > 60.0:
                    continue
                rel_lateral = max(-1.0, min(
                    1.0, opponent["lateral"] - view["lateral"]))
                # Negativo = ré (timbre próprio no audio.py); acima de
                # 1 = turbo. Não cortar o sinal: a ré precisa soar ré.
                ratio = max(-0.6, min(1.3, (opponent.get("speed") or 0.0)
                                      / MAX_SPEED)) if MAX_SPEED else 0.0
                key = opponent.get("id") or opponent["name"]
                active.add(key)
                values = {
                    "key": key, "opponent_id": key, "name": key,
                    "speed_ratio": ratio, "ratio": ratio, "speed": ratio,
                    "rel_distance": rel_distance,
                    "relative_distance": rel_distance,
                    "distance": rel_distance,
                    "rel_lateral": rel_lateral,
                    "relative_lateral": rel_lateral,
                    "lateral": rel_lateral, "pan": rel_lateral,
                }
                try:
                    params = inspect.signature(method).parameters
                    kwargs = {k: values[k] for k in params if k in values}
                    required = [k for k, param in params.items()
                                if param.default is inspect.Parameter.empty]
                    if params and all(k in kwargs for k in required):
                        method(**kwargs)
                    else:
                        method(key, ratio, rel_distance, rel_lateral)
                except Exception:
                    pass
            stop_one = getattr(self.sounds, "stop_positional_engine", None)
            if callable(stop_one):
                for key in self._engine_keys_on - active:
                    try:
                        stop_one(key)
                    except Exception:
                        pass
            self._engine_keys_on = active

        # --- ping da caixa de item, com lado e ritmo por proximidade ---
        if not view.get("item") and view.get("race_state") == "racing":
            next_box = (int(view["distance"] // 400.0) + 1) * 400.0
            ahead = next_box - view["distance"]
            if 0 < ahead <= 90.0:
                box_lateral = min((-0.55, 0.0, 0.55),
                                  key=lambda lat: abs(lat - view["lateral"]))
                rel_lateral = box_lateral - view["lateral"]
                interval = 0.55 if ahead <= 25 else \
                    0.9 if ahead <= 55 else 1.4
                if now - self._item_near_last >= interval:
                    self._item_near_last = now
                    result = self.play_positional(
                        "item_near", ahead, rel_lateral,
                        volume=0.95 if ahead <= 25 else 0.75)
                    if result is False and getattr(self.sounds, "available",
                                                   True):
                        self.play_positional("item_box", ahead, rel_lateral,
                                             volume=0.4)
                if ahead <= 30.0 and abs(rel_lateral) > 0.35 \
                        and self._item_near_box != next_box:
                    self._item_near_box = next_box
                    side_word = "esquerda" if rel_lateral < 0 else "direita"
                    self.speak_throttled(
                        "item_side",
                        f"Caixa de item à {side_word}!", 5.0,
                        priority="low")

        # --- óleo no caminho à frente: aviso único por poça ---
        if view.get("race_state") == "racing":
            for pool in view.get("pools") or []:
                ahead = pool["distance"] - view["distance"]
                rel_lateral = pool["lateral"] - view["lateral"]
                if 8.0 < ahead <= 55.0 and abs(rel_lateral) < 0.45:
                    key = round(pool["distance"])
                    if key != self._oil_warn_key \
                            and now - self._oil_warn_last >= 5.0:
                        self._oil_warn_key = key
                        self._oil_warn_last = now
                        if rel_lateral < -0.15:
                            where = "à esquerda"
                        elif rel_lateral > 0.15:
                            where = "à direita"
                        else:
                            where = "bem à frente"
                        self.speak(f"Óleo {where}, cuidado!",
                                   priority="normal", key="oil_ahead")
                    break

    def _engine_start(self):
        if not self._engine_on:
            try:
                self.sounds.start_engine()
            except Exception:
                pass
            self._engine_on = True

    def _stop_positional_engines(self):
        method = getattr(self.sounds, "stop_positional_engines", None)
        if callable(method):
            try:
                method()
            except Exception:
                pass

    def _engine_stop(self):
        self._stop_positional_engines()
        if self._engine_on:
            try:
                self.sounds.stop_engine()
            except Exception:
                pass
            self._engine_on = False

    def _engine_update(self, speed, lateral=0.0):
        # Razão com sinal: negativa na ré (o audio.py tem timbre de
        # engrenagem de ré até -0,6), acima de 1 no turbo.
        ratio = max(-0.6, min(1.3, (speed or 0.0) / MAX_SPEED)) if MAX_SPEED else 0.0
        # O motor é som básico do jogo (fica sempre); a panorâmica pela
        # lateral é ajuda de acessibilidade e some com ela desligada.
        pan = max(-0.8, min(0.8, (lateral or 0.0) * 0.6)) \
            if self.accessibility_on else 0.0
        try:
            self.sounds.update_engine(ratio, pan)
        except TypeError:
            try:
                self.sounds.update_engine(ratio)
            except Exception:
                pass
        except Exception:
            pass

    # -- menus ---------------------------------------------------------------
    def _set_menu(self, state, menu, announce=True):
        self.state = state
        self.menu = menu
        if announce and menu is not None:
            self.speak(self._menu_announcement(menu))

    def _menu_announcement(self, menu):
        try:
            text = menu.announcement()
            if text:
                return str(text)
        except Exception:
            pass
        item = getattr(menu, "current", None)
        title = getattr(menu, "title", "")
        if item is None:
            return title
        text = f"{title}. {getattr(item, 'label', '')}"
        description = getattr(item, "description", "")
        if description:
            text += f". {description}"
        return text

    def _menu_move(self, delta):
        if self.menu is None:
            return
        try:
            self.menu.move(delta)
        except Exception:
            pass
        self.play("menu_move")
        item = getattr(self.menu, "current", None)
        label = getattr(item, "label", "")
        description = getattr(item, "description", "")
        self.speak(f"{label}. {description}" if description else label)

    def _menu_items(self, menu):
        items = getattr(menu, "items", None)
        return list(items) if items else []

    # -- primeira abertura: pergunta de acessibilidade -------------------------
    def _show_accessibility_question(self):
        """Primeira tela da primeira abertura, com a fala forçada."""
        self._set_menu(ST_ACCESSIBILITY, accessibility_menu(), announce=False)
        self.speak(
            f"Bem-vindo ao {GAME_NAME}! Antes de começar: "
            f"{self._menu_announcement(self.menu)} "
            "Use as setas para cima e para baixo e Enter, ou aperte S "
            "para sim e N para não.",
            force=True)

    def _choose_accessibility(self, enabled, save=True):
        """Registra a resposta da primeira tela e vai ao menu principal."""
        self.play("menu_select")
        if enabled:
            self._set_accessibility(True, save=save)
            self._set_menu(ST_MAIN, main_menu(), announce=False)
            self.speak(
                "Acessibilidade ativada! Você vai ouvir o leitor de tela, "
                "a voz do jogo e o áudio posicional. "
                f"Bem-vindo ao {GAME_NAME}! Corrida de kart feita para você "
                f"jogar só ouvindo. {self._menu_announcement(self.menu)}")
        else:
            self._set_accessibility(False, save=save)
            # Confirmação ainda na primeira tela (fala forçada, depois de
            # desligar para a fila não ser apagada); depois disso,
            # silêncio de voz até religar nas Configurações.
            self.speak(
                "Acessibilidade desativada. Sem voz e sem áudio "
                "posicional. " + self._RECOVERY_PATH,
                force=True, priority="urgent")
            self._set_menu(ST_MAIN, main_menu(), announce=False)

    # -- laço principal --------------------------------------------------------
    def run(self):
        if self.accessibility_enabled is None:
            self._show_accessibility_question()
        else:
            self._set_menu(ST_MAIN, main_menu(), announce=False)
            self.speak(
                f"Bem-vindo ao {GAME_NAME}! Corrida de kart feita para você "
                f"jogar só ouvindo. {self._menu_announcement(self.menu)}")
        while self.running:
            dt = min(0.05, self.clock.tick(FPS) / 1000.0)
            if self.smoke:
                dt = 1.0 / FPS
                self._smoke_hook()
                if self.frame >= self.smoke_frames:
                    break
            self._handle_events()
            self._update(dt)
            self._draw()
            self._present()
            self.frame += 1
        self._shutdown()
        if self.smoke:
            print("SMOKE OK: Eternal Cart rodou sem erros.", flush=True)
        return 0

    def _smoke_hook(self):
        """Exercita o fluxo no teste headless: inicia corrida e acelera.

        Se cair na pergunta da primeira abertura, responde "sim" só em
        memória (sem salvar), para o smoke nunca gravar uma escolha que
        o jogador não fez — a pergunta continua aparecendo na abertura
        de verdade.
        """
        if self.frame == 5 and self.state == ST_ACCESSIBILITY:
            self._choose_accessibility(True, save=False)
        if self.frame == 10 and self.state == ST_MAIN:
            self._start_offline_race()

    def _shutdown(self):
        self._engine_stop()
        try:
            self.sounds.stop_all()
        except Exception:
            pass
        try:
            self.speech.stop()
        except Exception:
            pass
        self._close_net()
        pygame.quit()
        _reset_art_font_cache()

    # -- entrada ---------------------------------------------------------------
    def _action_pressed(self, pressed, action):
        return any(pressed[k] for k in self.keymap.get(action, ()))

    def _key_action(self, key):
        """Ação da tecla na tela atual (a mesma tecla pode servir a
        dirigir e a navegar no menu; a tela decide a prioridade)."""
        candidates = [a for a, keys in self.keymap.items() if key in keys]
        if not candidates:
            return None
        if self.state in (ST_RACE, ST_ONLINE_RACE):
            priority = ["repeat_speech", "silence_speech", "use_item",
                        "pause", "back", "restart",
                        "speak_status", "speak_item"]
        elif self.state in (ST_LOBBY, ST_JOIN_CODE, ST_SETTINGS_TEXT):
            priority = ["repeat_speech", "silence_speech",
                        "confirm", "back", "speak_status"]
        else:  # menus, tutorial, configurações
            priority = ["repeat_speech", "silence_speech",
                        "menu_up", "menu_down", "confirm", "back",
                        "steer_left", "steer_right", "speak_status", "speak_item"]
        for action in priority:
            if action in candidates:
                return action
        return candidates[0]

    # -- janela escalável, tela cheia e mouse --------------------------------
    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        try:
            if self.fullscreen:
                self.display = pygame.display.set_mode(
                    (0, 0), pygame.FULLSCREEN)
            else:
                self.display = pygame.display.set_mode(
                    self._window_size, pygame.RESIZABLE)
        except Exception:
            self.fullscreen = False
            self.display = pygame.display.set_mode(
                WINDOW_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption(GAME_NAME)

    def _present(self):
        """Escala o quadro lógico 1024x720 para a janela (letterbox)."""
        width, height = self.display.get_size()
        scale = min(width / WINDOW_SIZE[0], height / WINDOW_SIZE[1])
        scaled = (max(1, int(WINDOW_SIZE[0] * scale)),
                  max(1, int(WINDOW_SIZE[1] * scale)))
        self._present_scale = scale
        self._present_offset = ((width - scaled[0]) // 2,
                                (height - scaled[1]) // 2)
        self.display.fill((5, 8, 20))
        if scaled == WINDOW_SIZE:
            self.display.blit(self.screen, self._present_offset)
        else:
            self.display.blit(
                pygame.transform.smoothscale(self.screen, scaled),
                self._present_offset)
        pygame.display.flip()

    def _to_logical(self, pos):
        scale = getattr(self, "_present_scale", 1.0) or 1.0
        offset = getattr(self, "_present_offset", (0, 0))
        return ((pos[0] - offset[0]) / scale,
                (pos[1] - offset[1]) / scale)

    def _click_target(self, pos):
        x, y = self._to_logical(pos)
        for rect, action in reversed(self._click_rects):
            if rect[0] <= x <= rect[0] + rect[2] \
                    and rect[1] <= y <= rect[1] + rect[3]:
                return action
        return None

    def _on_mouse_motion(self, event):
        target = self._click_target(event.pos)
        if not target or target[0] != "menu_item" or self.menu is None:
            return
        index = target[1]
        if index != self._menu_index():
            items = self._menu_items(self.menu)
            if 0 <= index < len(items):
                try:
                    self.menu.index = index
                except Exception:
                    return
                self.play("menu_move")
                item = items[index]
                label = getattr(item, "label", "")
                description = getattr(item, "description", "")
                self.speak(f"{label}. {description}" if description
                           else label)

    def _on_mouse_click(self, event):
        if event.button != 1:
            return
        target = self._click_target(event.pos)
        if not target:
            return
        kind = target[0]
        if kind == "menu_item" and self.menu is not None:
            items = self._menu_items(self.menu)
            if 0 <= target[1] < len(items):
                try:
                    self.menu.index = target[1]
                except Exception:
                    pass
                # Reusa exatamente o caminho do Enter no teclado.
                self._on_key_down(pygame.event.Event(
                    pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r"))
        elif kind == "accessibility":
            self._choose_accessibility(bool(target[1]))
        elif kind == "tutorial":
            self._tutorial_move(int(target[1]))
        elif kind == "lobby_confirm":
            self._lobby_confirm()

    def _handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self._on_key_down(event)
            elif event.type == pygame.VIDEORESIZE:
                self._window_size = (max(640, event.w), max(450, event.h))
                if not self.fullscreen:
                    self.display = pygame.display.set_mode(
                        self._window_size, pygame.RESIZABLE)
            elif event.type == pygame.MOUSEMOTION:
                self._on_mouse_motion(event)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                self._on_mouse_click(event)

    # Caminho contável para religar a acessibilidade sem enxergar.
    _RECOVERY_PATH = (
        "Para religar sem enxergar: aperte F2 a qualquer momento, ou, "
        "no menu principal, desça três vezes até Configurações, aperte "
        "Enter e aperte Enter de novo no primeiro item, Acessibilidade.")

    def _toggle_accessibility_shortcut(self):
        enabled = self.accessibility_enabled is not True
        self._set_accessibility(enabled, save=True)
        self.play("menu_select")
        if enabled:
            self.speak("Acessibilidade ativada. Leitor de tela, voz e "
                       "áudio posicional ligados.", force=True,
                       priority="urgent")
        else:
            self.speak("Acessibilidade desativada. "
                       + self._RECOVERY_PATH,
                       force=True, priority="urgent")
        if self.state == ST_SETTINGS:
            index = self._menu_index()
            self.menu = self._make_settings_menu()
            items = self._menu_items(self.menu)
            if items:
                try:
                    self.menu.index = min(index, len(items) - 1)
                except Exception:
                    pass

    def _on_key_down(self, event):
        key = event.key
        # Atalhos globais: F2 acessibilidade, F11 tela cheia.
        if key == pygame.K_F2 and self.state != ST_ACCESSIBILITY:
            self._toggle_accessibility_shortcut()
            return
        if key == pygame.K_F11:
            self._toggle_fullscreen()
            return
        # F3 repete a última fala, F4 cala a fala: valem em qualquer
        # tela (inclusive a primeira, para reouvir a pergunta). Fora
        # das teclas de função, não roubam letras das telas de digitar.
        typing = self.state in (ST_SETTINGS_TEXT, ST_JOIN_CODE)
        if key in self.keymap.get("repeat_speech", ()) \
                and not (typing and key not in (pygame.K_F3, pygame.K_F4)):
            self._repeat_last_speech()
            return
        if key in self.keymap.get("silence_speech", ()) \
                and not (typing and key not in (pygame.K_F3, pygame.K_F4)):
            self._silence_speech()
            return
        action = self._key_action(key)
        state = self.state

        if state == ST_ACCESSIBILITY:
            # S = sim e N = não têm prioridade (S também é "menu para
            # baixo" no resto do jogo); setas + Enter também funcionam.
            if key == pygame.K_s:
                self._choose_accessibility(True)
            elif key == pygame.K_n:
                self._choose_accessibility(False)
            elif key in (pygame.K_UP, pygame.K_w):
                self._menu_move(-1)
            elif key == pygame.K_DOWN:
                self._menu_move(1)
            elif key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a,
                         pygame.K_d):
                self._menu_move(1 if key in (pygame.K_RIGHT, pygame.K_d)
                                else -1)
            elif action == "confirm" or key in (pygame.K_RETURN,
                                                pygame.K_KP_ENTER):
                item = getattr(self.menu, "current", None)
                enabled = getattr(item, "value", None)
                if enabled is None:
                    enabled = getattr(item, "action", "") != "accessibility_off"
                self._choose_accessibility(bool(enabled))
            elif action == "back":
                self.speak("Até logo! Obrigado por jogar Eternal Cart.",
                           force=True)
                self.running = False
            return

        if state in (ST_MAIN, ST_ONLINE, ST_PAUSE, ST_FINISHED, ST_ONLINE_FINISHED):
            if action == "menu_up":
                self._menu_move(-1)
            elif action == "menu_down":
                self._menu_move(1)
            elif action == "confirm":
                self.play("menu_select")
                self._activate_menu_item()
            elif action == "back":
                self._menu_back()
            return

        if state == ST_TRACK:
            if action == "menu_up":
                self._menu_move(-1)
            elif action == "menu_down":
                self._menu_move(1)
            elif action == "confirm":
                self.play("menu_select")
                item = getattr(self.menu, "current", None)
                value = getattr(item, "value", None)
                self.selected_track_index = self._clamp_track(
                    value if isinstance(value, int) else self._menu_index())
                track = self.tracks[self.selected_track_index]
                self.speak(f"Pista escolhida: {track.name}.")
                self._set_menu(ST_DIFFICULTY, difficulty_menu(), announce=False)
                self.speak(self._menu_announcement(self.menu), interrupt=False)
            elif action == "back":
                self.play("menu_back")
                self._set_menu(ST_MAIN, main_menu())
            return

        if state == ST_DIFFICULTY:
            if action == "menu_up":
                self._menu_move(-1)
            elif action == "menu_down":
                self._menu_move(1)
            elif action == "confirm":
                self.play("menu_select")
                item = getattr(self.menu, "current", None)
                value = getattr(item, "value", None)
                if value is not None:
                    self.selected_difficulty = value
                label = DIFFICULTY_LABELS.get(
                    self.selected_difficulty, str(self.selected_difficulty)) \
                    if isinstance(DIFFICULTY_LABELS, dict) else str(self.selected_difficulty)
                self._start_offline_race(
                    announce_prefix=f"Dificuldade {label}. ")
            elif action == "back":
                self.play("menu_back")
                self._set_menu(ST_TRACK, track_menu(self.tracks))
            return

        if state == ST_TUTORIAL:
            if action in ("menu_down", "steer_right", "confirm") or key == pygame.K_RIGHT:
                self._tutorial_move(1)
            elif action in ("menu_up", "steer_left") or key == pygame.K_LEFT:
                self._tutorial_move(-1)
            elif action == "back":
                self.play("menu_back")
                self._set_menu(ST_MAIN, main_menu())
            return

        if state == ST_SETTINGS:
            if action == "menu_up":
                self._menu_move(-1)
            elif action == "menu_down":
                self._menu_move(1)
            elif key in (pygame.K_LEFT, pygame.K_a) or action == "steer_left":
                self._adjust_setting(-1)
            elif key in (pygame.K_RIGHT, pygame.K_d) or action == "steer_right":
                self._adjust_setting(1)
            elif action == "confirm":
                item = getattr(self.menu, "current", None)
                if getattr(item, "action", "") in ("settings_back", "back"):
                    self._leave_settings()
                else:
                    self._adjust_setting(1, from_confirm=True)
            elif action == "back":
                self._leave_settings()
            return

        if state == ST_SETTINGS_TEXT:
            self._settings_text_key(event, action)
            return

        if state == ST_JOIN_CODE:
            self._join_code_key(event, action)
            return

        if state == ST_LOBBY:
            if action == "confirm":
                self._lobby_confirm()
            elif action == "back":
                self.play("menu_back")
                self.speak("Saindo da sala.")
                self._close_net()
                self._set_menu(ST_ONLINE, online_menu())
            elif action == "speak_status":
                self._speak_lobby_status()
            return

        if state in (ST_RACE, ST_ONLINE_RACE):
            if action == "use_item":
                self._use_item_pressed = True
            elif action in ("pause", "back"):
                if state == ST_RACE:
                    self._pause_race()
                else:
                    self.speak("Corrida online não pode ser pausada. "
                               "Aperte Escape de novo para sair da corrida.")
                    if getattr(self, "_online_escape_armed", False):
                        self._online_escape_armed = False
                        self._leave_online_to_menu("Você saiu da corrida online.")
                    else:
                        self._online_escape_armed = True
            elif action == "restart" and state == ST_RACE:
                self._start_offline_race(announce_prefix="Reiniciando. ")
            elif action == "speak_status":
                self._speak_status()
            elif action == "speak_item":
                self._speak_item()
            return

    def _menu_index(self):
        items = self._menu_items(self.menu)
        current = getattr(self.menu, "current", None)
        for i, item in enumerate(items):
            if item is current:
                return i
        return getattr(self.menu, "index", 0) or 0

    def _menu_back(self):
        self.play("menu_back")
        if self.state == ST_MAIN:
            self.speak("Até logo! Obrigado por jogar Eternal Cart.")
            self.running = False
        elif self.state == ST_ONLINE:
            self._set_menu(ST_MAIN, main_menu())
        elif self.state == ST_PAUSE:
            self._resume_race()
        elif self.state in (ST_FINISHED, ST_ONLINE_FINISHED):
            self._close_net()
            self._set_menu(ST_MAIN, main_menu())

    def _activate_menu_item(self):
        item = getattr(self.menu, "current", None)
        action = getattr(item, "action", None)
        if self.state == ST_MAIN:
            if action == "play_offline":
                self._set_menu(ST_TRACK, track_menu(self.tracks))
            elif action == "play_online":
                self._set_menu(ST_ONLINE, online_menu())
            elif action == "tutorial":
                self.tutorial_page = 0
                self.state = ST_TUTORIAL
                self._speak_tutorial_page()
            elif action == "settings":
                self._set_menu(ST_SETTINGS, self._make_settings_menu())
                hint = ("Use esquerda e direita para ajustar cada opção. "
                        "Escape salva e volta.")
                if self._reader_controls_speech():
                    hint += (" Atenção: o volume e a velocidade da fala "
                             "são controlados pelo seu leitor de tela; "
                             "os ajustes daqui não mudam a fala.")
                self.speak(hint, interrupt=False)
            elif action == "quit":
                self.speak("Até logo! Obrigado por jogar Eternal Cart.")
                self.running = False
        elif self.state == ST_ONLINE:
            if action == "create_room":
                self._create_room()
            elif action == "join_room":
                self.join_code = ""
                self.state = ST_JOIN_CODE
                self.speak("Digite o código da sala, 4 letras. "
                           "Backspace apaga, Enter confirma, Escape volta.")
            elif action == "back":
                self._set_menu(ST_MAIN, main_menu())
        elif self.state == ST_PAUSE:
            if action == "resume":
                self._resume_race()
            elif action == "restart":
                self._start_offline_race(announce_prefix="Reiniciando. ")
            elif action in ("main_menu", "back_to_menu"):
                self._engine_stop()
                self.race = None
                self._set_menu(ST_MAIN, main_menu())
            elif action == "quit":
                self.speak("Até logo!")
                self.running = False
        elif self.state == ST_FINISHED:
            if action == "restart":
                self._start_offline_race(
                    announce_prefix="Correndo de novo. ")
            elif action in ("main_menu", "back_to_menu"):
                self._set_menu(ST_MAIN, main_menu())
            elif action == "quit":
                self.speak("Até logo!")
                self.running = False
        elif self.state == ST_ONLINE_FINISHED:
            if action == "rematch":
                self._rematch()
            elif action == "play_online":
                self._close_net()
                self._set_menu(ST_ONLINE, online_menu())
            elif action in ("main_menu", "back_to_menu"):
                self._close_net()
                self._set_menu(ST_MAIN, main_menu())
            elif action == "quit":
                self.speak("Até logo!")
                self.running = False

    # -- tutorial ---------------------------------------------------------------
    def _tutorial_page_text(self, page):
        pages = list(TUTORIAL_PAGES) or _FB_TUTORIAL_PAGES
        page = max(0, min(len(pages) - 1, page))
        text = str(pages[page])
        if page == 1:
            text += (" Se desligar a acessibilidade por engano, não se "
                     "preocupe: aperte F2 em qualquer tela para religar, "
                     "ou, no menu principal, desça três vezes até "
                     "Configurações, aperte Enter e Enter de novo no "
                     "primeiro item.")
        if page == len(pages) - 1:
            text += (" A tecla F11 alterna a tela cheia, F2 liga e "
                     "desliga a acessibilidade, F3 repete a última fala, "
                     "F4 cala a fala, e o mouse também navega "
                     "nos menus.")
        return text

    def _speak_tutorial_page(self):
        pages = list(TUTORIAL_PAGES) or _FB_TUTORIAL_PAGES
        self.tutorial_page = max(0, min(len(pages) - 1, self.tutorial_page))
        self.speak(f"Tutorial, página {self.tutorial_page + 1} de {len(pages)}. "
                   f"{self._tutorial_page_text(self.tutorial_page)} "
                   "Seta para direita avança, esquerda volta, Escape sai.")

    def _tutorial_move(self, delta):
        pages = list(TUTORIAL_PAGES) or _FB_TUTORIAL_PAGES
        new = self.tutorial_page + delta
        if new < 0:
            self.play("error")
            self.speak("Você já está na primeira página.")
            return
        if new >= len(pages):
            self.play("menu_select")
            self.speak("Fim do tutorial. Boa corrida!")
            self._set_menu(ST_MAIN, main_menu(), announce=False)
            self.speak(self._menu_announcement(self.menu), interrupt=False)
            return
        self.tutorial_page = new
        self.play("menu_move")
        self._speak_tutorial_page()

    # -- configurações ------------------------------------------------------------
    def _settings_text_key(self, event, action):
        if action == "back":
            self.play("menu_back")
            self.speak("Edição cancelada.")
            self.state = ST_SETTINGS
            return
        if event.key == pygame.K_BACKSPACE:
            if self._edit_value:
                removed = self._edit_value[-1]
                self._edit_value = self._edit_value[:-1]
                self.play("menu_back")
                self.speak(f"Apaguei {removed!r}. Agora: {self._edit_value or 'vazio'}.")
            return
        if action == "confirm":
            value = self._edit_value.strip()
            if not value:
                self.play("error")
                self.speak("O valor não pode ficar vazio. Continue digitando "
                           "ou aperte Escape para cancelar.")
                return
            setattr(self.settings, self._edit_field, value)
            self.play("menu_select")
            index = self._menu_index()
            self.menu = self._make_settings_menu()
            items = self._menu_items(self.menu)
            if items and index:
                try:
                    self.menu.index = min(index, len(items) - 1)
                except Exception:
                    pass
            self.state = ST_SETTINGS
            self.speak(f"Pronto! {self._edit_label.capitalize()}: {value}.")
            return
        char = event.unicode or ""
        if char and char.isprintable() and len(char) == 1 and len(self._edit_value) < 60:
            self._edit_value += char
            self.play("menu_move")
            self.speak(char if char != " " else "espaço")

    def _leave_settings(self):
        _save_settings(self.settings)
        self.play("menu_back")
        self.speak("Configurações salvas.")
        self._set_menu(ST_MAIN, main_menu(), announce=False)
        self.speak(self._menu_announcement(self.menu), interrupt=False)

    def _adjust_setting(self, delta, from_confirm=False):
        item = getattr(self.menu, "current", None)
        if item is None:
            return
        action = str(getattr(item, "action", "") or "").lower()
        label = str(getattr(item, "label", "") or "").lower()
        hint = action + " " + label
        s = self.settings
        changed = None

        def cycle(values, current):
            values = list(values)
            try:
                idx = values.index(current)
            except ValueError:
                idx = 0
            return values[(idx + delta) % len(values)]

        if "back" in action or "voltar" in label:
            self._leave_settings()
            return
        if action == "settings_accessibility" or "acessibilidade" in label:
            # Esquerda, direita ou Enter alternam; salva na hora.
            enabled = self.accessibility_enabled is not True
            index = self._menu_index()
            if enabled:
                self._set_accessibility(True, save=True)
                self.menu = self._make_settings_menu()
                items = self._menu_items(self.menu)
                if items:
                    try:
                        self.menu.index = min(index, len(items) - 1)
                    except Exception:
                        pass
                self.play("menu_select")
                # Religando: fala forçada, pois a voz estava desligada.
                self.speak("Acessibilidade ativada. Leitor de tela, voz e "
                           "áudio posicional ligados.", force=True)
            else:
                self._set_accessibility(False, save=True)
                # Fala o novo estado com force (desligar apaga a fila da
                # voz, então falar antes poderia ser cortado).
                self.speak("Acessibilidade desativada. Sem leitor de tela, "
                           "sem voz e sem áudio posicional. "
                           + self._RECOVERY_PATH,
                           force=True, priority="urgent")
                self.menu = self._make_settings_menu()
                items = self._menu_items(self.menu)
                if items:
                    try:
                        self.menu.index = min(index, len(items) - 1)
                    except Exception:
                        pass
                self.play("menu_select")
            return
        if any(k in hint for k in ("voice_volume", "volume da voz", "volume_voz")):
            s.voice_volume = round(max(0.0, min(1.0, float(s.voice_volume) + 0.1 * delta)), 2)
            try:
                self.speech.set_volume(s.voice_volume)
            except Exception:
                pass
            changed = f"Volume da voz: {int(round(s.voice_volume * 100))} por cento."
            if self._reader_controls_speech():
                changed += (" Mas atenção: quem controla o volume da fala "
                            "é o seu leitor de tela; este ajuste não muda "
                            "a fala.")
        elif any(k in hint for k in ("fx_volume", "efeitos", "volume dos sons", "volume_fx")):
            s.fx_volume = round(max(0.0, min(1.0, float(s.fx_volume) + 0.1 * delta)), 2)
            try:
                self.sounds.set_volume(s.fx_volume)
            except Exception:
                pass
            self.play("menu_move")
            changed = f"Volume dos efeitos: {int(round(s.fx_volume * 100))} por cento."
        elif any(k in hint for k in ("speech_rate", "velocidade da fala", "fala")):
            rate = s.speech_rate
            if isinstance(rate, float) and rate <= 3.0:
                rate = round(max(0.5, min(2.0, rate + 0.1 * delta)), 2)
            else:
                rate = int(max(80, min(400, int(rate) + 10 * delta)))
            s.speech_rate = rate
            try:
                self.speech.set_rate(rate)
            except Exception:
                pass
            changed = f"Velocidade da fala: {rate}."
            if self._reader_controls_speech():
                changed += (" Mas atenção: quem controla a velocidade da "
                            "fala é o seu leitor de tela; este ajuste não "
                            "muda a fala.")
        elif any(k in hint for k in ("laps", "voltas", "volta")):
            s.laps = int(max(1, min(10, int(s.laps) + delta)))
            changed = f"Voltas por corrida: {s.laps}."
        elif any(k in hint for k in ("difficulty", "dificuldade")):
            s.difficulty = cycle(DIFFICULTIES, s.difficulty)
            self.selected_difficulty = s.difficulty
            label_d = DIFFICULTY_LABELS.get(s.difficulty, s.difficulty) \
                if isinstance(DIFFICULTY_LABELS, dict) else s.difficulty
            changed = f"Dificuldade: {label_d}."
        elif any(k in hint for k in ("track", "pista")):
            s.track_index = (self._clamp_track(s.track_index) + delta) % len(self.tracks)
            self.selected_track_index = s.track_index
            changed = f"Pista padrão: {self.tracks[s.track_index].name}."
        elif "server_port" in action or "porta" in label:
            s.server_port = int(max(1, min(65535, int(s.server_port) + delta)))
            changed = f"Porta do servidor: {s.server_port}."
        elif "player_name" in action or "server_address" in action or \
                "seu nome" in label or "endereço do servidor" in label:
            field = "player_name" if ("player_name" in action or "nome" in label) \
                else "server_address"
            field_label = "seu nome" if field == "player_name" else "o endereço do servidor"
            if not from_confirm:
                self.speak(f"Aperte Enter para digitar {field_label}. "
                           f"Valor atual: {getattr(s, field)}.")
                return
            self._edit_field = field
            self._edit_label = field_label
            self._edit_value = str(getattr(s, field) or "")
            self.state = ST_SETTINGS_TEXT
            self.speak(f"Digite {field_label}. Valor atual: {self._edit_value}. "
                       "Backspace apaga, Enter confirma, Escape cancela.")
            return
        else:
            self.play("error")
            self.speak("Esta opção não pode ser ajustada com as setas.")
            return

        # Reconstrói o menu para atualizar os rótulos, mantendo a posição.
        index = self._menu_index()
        self.menu = self._make_settings_menu()
        items = self._menu_items(self.menu)
        if items and index:
            try:
                self.menu.index = min(index, len(items) - 1)
            except Exception:
                for _ in range(min(index, len(items) - 1)):
                    self.menu.move(1)
        self.play("menu_move")
        self.speak(changed)

    # -- corrida offline ------------------------------------------------------------
    def _reset_race_audio_state(self):
        self._positional_last = {}
        self._positional_prev = {}
        self._whoosh_last = 0.0
        self._engine_keys_on = set()
        self._curve_beep_last = 0.0
        self._curve_beep_side = 0
        self._was_in_curve = False
        self._was_offroad = False
        self._item_near_last = 0.0
        self._item_near_box = None
        self._oil_warn_key = None
        self._speech_pending = None
        self._speech_last_by_key = {}

    def _announce_race_start(self, track_name, laps, prefix=""):
        """Anuncia pista/voltas sem a contagem cortar (voz entra no 2)."""
        self._track_announced_at = time.monotonic()
        self.speak(f"{prefix}{track_name}, {laps} "
                   f"{'volta' if laps == 1 else 'voltas'}. Prepare-se!",
                   priority="urgent")

    def _start_offline_race(self, announce_prefix=""):
        track = self.tracks[self.selected_track_index]
        laps = int(getattr(self.settings, "laps", 3) or 3)
        try:
            self.race = Race(track, self.selected_difficulty, laps, 7,
                             random.randrange(1 << 30))
        except TypeError:
            self.race = Race(track, self.selected_difficulty, laps, 7)
        self.state = ST_RACE
        self._last_position = getattr(self.race, "position", None)
        self._use_item_pressed = False
        self._reset_race_audio_state()
        self._countdown_value = 3
        self._result_lines = []
        self._engine_start()
        self._announce_race_start(track.name, laps, announce_prefix)

    def _pause_race(self):
        self._engine_stop()
        self.play("pause")
        self._set_menu(ST_PAUSE, pause_menu())

    def _resume_race(self):
        self.state = ST_RACE
        self._engine_start()
        self.speak("Corrida retomada!")

    def _read_driving_input(self):
        if self.smoke:
            self._steer_visual = 0.0
            return 0.0, True, False, False
        pressed = pygame.key.get_pressed()
        steer = 0.0
        if self._action_pressed(pressed, "steer_left"):
            steer -= 1.0
        if self._action_pressed(pressed, "steer_right"):
            steer += 1.0
        self._steer_visual = steer
        accelerate = self._action_pressed(pressed, "accelerate")
        brake = self._action_pressed(pressed, "brake")
        use_item = self._use_item_pressed
        self._use_item_pressed = False
        return steer, accelerate, brake, use_item

    def _update(self, dt):
        self._flush_pending_speech()
        if self.state == ST_RACE and self.race is not None:
            steer, accelerate, brake, use_item = self._read_driving_input()
            try:
                events = self.race.update(dt, steer, accelerate, brake, use_item) or []
            except Exception:
                events = []
            for event in events:
                self._handle_race_event(event)
            player = getattr(self.race, "player", None)
            if player is not None:
                self._engine_update(getattr(player, "speed", 0.0),
                                    getattr(player, "lateral", 0.0))
            self._update_positional_audio()
        elif self.state == ST_LOBBY:
            self._poll_net()
            self._check_lobby()
        elif self.state == ST_ONLINE_RACE:
            self._update_online_race(dt)
        elif self.state == ST_ONLINE_FINISHED and self.net is not None:
            # Mantém o lobby da revanche vivo (entradas/saídas/anfitrião)
            # mesmo na tela de resultado.
            self._poll_net()

    def _race_total_laps(self):
        view = self._race_view() if self.state in (
            ST_RACE, ST_ONLINE_RACE, ST_ONLINE_FINISHED) else None
        if view and view.get("total_laps"):
            return int(view["total_laps"])
        if self._lobby_laps:
            return int(self._lobby_laps)
        return int(getattr(self.settings, "laps", 3) or 3)

    def _handle_race_event(self, event):
        """Trata um evento (código, dados) da corrida, offline ou online.

        Urgentes (contagem, vai, curva forte, colisão, posição, volta,
        giro) interrompem a fala; o resto coalesce/descarta no
        escalonador, para nenhum aviso velho atrasar o importante.
        """
        try:
            code, data = event[0], (event[1] if len(event) > 1 else {})
        except (TypeError, IndexError):
            return
        if not isinstance(data, dict):
            data = {}
        now = time.monotonic()
        total_laps = self._race_total_laps()
        total_karts = self._total_karts()

        if code == "countdown":
            value = data.get("value")
            self._countdown_value = value
            self.play("countdown")
            # O primeiro número não corta o anúncio da pista/voltas que
            # acabou de ser falado: o bip marca o 3, a voz entra no 2.
            just_announced = now - self._track_announced_at < 1.2
            if value is not None and not (just_announced
                                          and int(value) >= 3):
                self.speak(str(value), priority="urgent", key="countdown")
        elif code == "go":
            self._countdown_value = None
            self._go_flash_until = now + 1.2
            self.play("go")
            self.speak("Vai!", priority="urgent", key="countdown")
        elif code == "curve_warning":
            # Bipes contínuos por proximidade ficam na orientação
            # (_update_guidance_audio); aqui, a voz nomeia a curva.
            if not self.accessibility_on:
                return
            direction = str(data.get("direction", "")).lower()
            left = "left" in direction or "esq" in direction
            side_word = "esquerda" if left else "direita"
            strength = data.get("strength", 0.5)
            magnitude = strength if isinstance(strength, (int, float)) \
                else 0.8 if strength in ("strong", "forte", "high") else 0.5
            if magnitude >= 0.65:
                self.speak_throttled(
                    "curve_speech",
                    f"Curva forte para a {side_word} à frente!",
                    6.0, priority="urgent")
            elif magnitude >= 0.45:
                self.speak_throttled(
                    "curve_speech",
                    f"Curva para a {side_word} à frente.",
                    10.0, priority="normal")
        elif code == "item_box":
            self.play_positional("item_box", 0.0, 0.0)
            name = item_name(data.get("item"))
            if name and name not in self._items_announced:
                self._items_announced.add(name)
                text = f"Você pegou: {name}! Aperte espaço para usar."
            elif name:
                text = f"{name.capitalize()}!"
            else:
                text = "Item!"
            self.speak(text, priority="normal", key="item")
        elif code == "item_used":
            name = item_name(data.get("item"))
            self.play_positional(
                "turbo" if name in ("turbo", "cogumelo", "estrela")
                else "item_used", 0.0, 0.0)
            if name:
                self.speak_throttled("item_used", f"{name.capitalize()}!",
                                     1.5, priority="low")
        elif code == "collision":
            relative = self._opponent_relative(data.get("name"))
            if relative is not None:
                self.play_positional("collision", relative[0], relative[1])
            else:
                self.play_positional("collision", 0.0, 0.0)
            name = data.get("name")
            self.speak_throttled(
                "collision",
                f"Colisão com {name}!" if name else "Colisão!",
                2.5, priority="urgent")
        elif code == "offroad":
            # Com acessibilidade, a orientação contínua fala o lado de
            # voltar e repete enquanto estiver fora; sem, só o som.
            if not self.accessibility_on:
                self.play("offroad")
        elif code == "position":
            position = data.get("position")
            if position is not None:
                previous = self._last_position
                if self.accessibility_on and previous is not None \
                        and position < previous:
                    self.play("position_up")
                elif self.accessibility_on and previous is not None \
                        and position > previous:
                    self.play("position_down")
                self._last_position = position
                # Urgente, mas com teto: na largada as posições mudam a
                # cada instante e só a mais nova importa.
                self.speak_throttled(
                    "position", f"Posição {position} de {total_karts}.",
                    2.0, priority="urgent")
        elif code == "lap":
            lap = data.get("lap")
            self.play("lap")
            if lap is not None:
                if lap >= total_laps:
                    self.speak("Última volta! Acelera!", priority="urgent")
                else:
                    self.speak(f"Volta {lap} de {total_laps}.",
                               priority="urgent")
        elif code == "spin":
            self.play_positional("collision", 0.0, 0.0)
            self.speak("Você escorregou no óleo e rodou!",
                       priority="urgent")
        elif code == "shield_block":
            self.play_positional("item_used", 0.0, 0.0)
            self.speak("Escudo te protegeu!", priority="normal",
                       key="shield")
        elif code == "opponent_spin":
            name = data.get("name")
            relative = self._opponent_relative(name)
            if relative is not None and abs(relative[0]) <= 60.0:
                self.play_positional("collision", relative[0], relative[1],
                                     volume=0.8)
                if name:
                    where = "à frente" if relative[0] > 5 else \
                        "atrás" if relative[0] < -5 else "ao seu lado"
                    self.speak_throttled(
                        "opponent_spin", f"{name} rodou {where}!",
                        6.0, priority="low")
        elif code == "opponent_oil":
            name = data.get("name")
            relative = self._opponent_relative(name)
            if relative is not None and 0 < relative[0] <= 70.0:
                self.play_positional("item_used", relative[0], relative[1],
                                     volume=0.7)
                side_word = "esquerda" if relative[1] < -0.15 else \
                    "direita" if relative[1] > 0.15 else "frente"
                self.speak_throttled(
                    "opponent_oil",
                    f"{name} deixou óleo à {side_word}. Cuidado!"
                    if name else "Óleo à frente. Cuidado!",
                    6.0, priority="normal")
        elif code == "player_finished":
            name, position = data.get("name"), data.get("position")
            my_id = getattr(self.net, "player_id", None) if self.net else None
            if name and str(data.get("id")) != str(my_id):
                self.speak_throttled(
                    "player_finished", f"{name} terminou em {position}º.",
                    4.0, priority="low")
        elif code == "finished":
            if self.state == ST_ONLINE_RACE:
                position = data.get("position")
                if position is not None and not getattr(self, "_online_i_finished", False):
                    self._online_i_finished = True
                    self.play("finish")
                    self.speak(f"Você terminou em {position}º! "
                               "Aguardando os outros jogadores...",
                               priority="urgent")
                # o resultado final vem na mensagem race_finished
            else:
                self._finish_offline(data)

    def _total_karts(self):
        if self.state == ST_ONLINE_RACE or self._online_snapshot is not None \
                and self.state == ST_ONLINE_FINISHED:
            players = _get(self._online_snapshot, "players") or \
                _get(self._online_snapshot, "karts") or []
            if players:
                return len(players)
        if self.race is not None:
            return 1 + len(getattr(self.race, "opponents", []) or [])
        return 8

    @staticmethod
    def _format_time(seconds):
        minutes, secs = divmod(int(seconds), 60)
        return f"{minutes}:{secs:02d}"

    def _finish_offline(self, data):
        self._engine_stop()
        self.play("finish")
        position = data.get("position", getattr(self.race, "position", None))
        race_time = data.get("time", getattr(self.race, "time", None))
        text = "Fim da corrida!"
        if position is not None:
            text += f" Você terminou em {position}º de {self._total_karts()}."
            if position == 1:
                text += " Vitória! Parabéns, campeão!"
            elif position <= 3:
                text += " Pódio! Muito bem!"
        if isinstance(race_time, (int, float)) and race_time > 0:
            minutes, seconds = divmod(int(race_time), 60)
            text += f" Seu tempo: {minutes} minutos e {seconds} segundos."
        self._result_position = position
        self._result_lines = []
        spoken = []
        view = self._race_view()
        if view:
            everyone = [dict(view, name="Você", is_player=True)] + \
                view["opponents"]
            everyone.sort(key=lambda k: (
                0 if k.get("finished") else 1,
                k.get("finish_time") if k.get("finished")
                and k.get("finish_time") is not None else 0.0,
                -k["distance"]))
            for index, kart in enumerate(everyone, start=1):
                suffix = " (você)" if kart.get("is_player") else ""
                finish_time = kart.get("finish_time")
                if kart.get("is_player") and isinstance(
                        race_time, (int, float)) and race_time > 0:
                    finish_time = race_time
                line = f"{index}º  {kart['name']}{suffix}"
                if isinstance(finish_time, (int, float)) and finish_time > 0:
                    line += f"  —  {self._format_time(finish_time)}"
                elif not kart.get("finished"):
                    line += "  —  ainda na pista"
                self._result_lines.append(line)
                spoken.append(f"{index}º, {kart['name']}"
                              + (" (você)" if kart.get("is_player") else "")
                              + (f", {self._format_time(finish_time)}"
                                 if isinstance(finish_time, (int, float))
                                 and finish_time > 0 else ""))
        if isinstance(race_time, (int, float)) and race_time > 0:
            self._result_lines.append(
                f"Seu tempo: {self._format_time(race_time)}")
        menu = Menu("O que você quer fazer?", [
            MenuItem("Correr de novo", "restart"),
            MenuItem("Menu principal", "main_menu"),
            MenuItem("Sair do jogo", "quit"),
        ])
        self._set_menu(ST_FINISHED, menu, announce=False)
        if spoken:
            text += " Classificação final: " + "; ".join(spoken) + "."
        self.speak(text, priority="urgent")
        self.speak(self._menu_announcement(menu), priority="normal",
                   key="menu", max_age=30.0)

    def _current_player_state(self):
        """(posição, volta, velocidade, item) do jogador, offline ou online."""
        if self.state == ST_ONLINE_RACE:
            me = self._online_me()
            if me is not None:
                return (_get(me, "position"), _get(me, "lap"),
                        _get(me, "speed", 0.0), _get(me, "item"))
            snap = self._online_snapshot
            return (_get(snap, "position"), _get(snap, "lap"),
                    _get(snap, "speed", 0.0), _get(snap, "item"))
        race = self.race
        player = getattr(race, "player", None) if race else None
        return (getattr(race, "position", None), getattr(race, "lap", None),
                getattr(player, "speed", 0.0), getattr(player, "item", None))

    def _speak_status(self):
        position, lap, speed, item = self._current_player_state()
        total_laps = self._race_total_laps()
        kmh = int(round(abs(speed or 0.0) * 3.6))
        parts = []
        if position is not None:
            parts.append(f"Posição {position} de {self._total_karts()}")
        if lap is not None:
            parts.append(f"volta {min(lap, total_laps)} de {total_laps}")
        parts.append(f"velocidade {kmh} quilômetros por hora"
                     + (" de ré" if (speed or 0.0) < -0.5 else ""))
        view = self._race_view()
        if view:
            if view.get("time") is not None:
                minutes, seconds = divmod(int(view["time"]), 60)
                parts.append(f"tempo {minutes} minutos e {seconds} segundos")
            ahead = [o for o in view["opponents"]
                     if o["distance"] > view["distance"] + 1]
            behind = [o for o in view["opponents"]
                      if o["distance"] < view["distance"] - 1]
            if ahead:
                nearest = min(ahead, key=lambda o: o["distance"])
                gap = int(round(nearest["distance"] - view["distance"]))
                parts.append(f"{nearest['name']} {gap} metros à frente")
            if behind:
                nearest = max(behind, key=lambda o: o["distance"])
                gap = int(round(view["distance"] - nearest["distance"]))
                parts.append(f"{nearest['name']} {gap} metros atrás")
            remaining = view.get("total_distance", 0) - view["distance"]
            if remaining > 0:
                parts.append(f"faltam {int(round(remaining))} metros")
        name = item_name(item)
        parts.append(f"item: {name}" if name else "sem item")
        self.speak(", ".join(parts) + ".", priority="urgent",
                   key="status")

    def _speak_item(self):
        _pos, _lap, _speed, item = self._current_player_state()
        name = item_name(item)
        self.speak(f"Você tem: {name}. Aperte espaço para usar."
                   if name else "Sem item no momento.",
                   priority="urgent", key="item_query")

    # -- online -------------------------------------------------------------------
    def _close_net(self):
        if self.net is not None:
            for method in ("leave", "close"):
                try:
                    getattr(self.net, method)()
                except Exception:
                    pass
            self.net = None
        self._online_snapshot = None
        self._lobby_players = []
        self._lobby_state = {}
        self._lobby_confirmed = False
        self._lobby_track_index = None
        self._lobby_laps = None
        self._my_ready = False
        self._host_start_armed = False
        self._was_host = False
        self._lobby_announced_code = None

    def _connect_net(self):
        host = getattr(self.settings, "server_address", "127.0.0.1")
        port = getattr(self.settings, "server_port", 8765)
        self._close_net()
        self.net = NetClient()
        self.speak(f"Conectando ao servidor {host}, porta {port}...",
                   priority="urgent")
        self.net.connect(host, port)  # pode levantar NetError/OSError

    def _online_error(self, exc, context):
        self.play("error")
        message = str(exc).strip() or "erro desconhecido"
        # Aviso visual também (essencial com a acessibilidade desligada).
        self._notice_text = f"{context}: {message}"
        self._notice_until = time.monotonic() + 8.0
        self.speak(f"{context}: {message}. "
                   "Confira o endereço do servidor nas configurações e tente de novo.",
                   priority="urgent")
        self._close_net()
        self._set_menu(ST_ONLINE, online_menu(), announce=False)
        self.speak(self._menu_announcement(self.menu), priority="normal",
                   key="menu", max_age=30.0)

    def _enter_lobby_waiting(self):
        self.state = ST_LOBBY
        self._lobby_players = []
        self._lobby_state = {}
        self._lobby_confirmed = False
        self._my_ready = False
        self._host_start_armed = False
        self._was_host = False

    def _create_room(self):
        try:
            self._connect_net()
            result = self.net.create_room(
                getattr(self.settings, "player_name", "Jogador"),
                self.selected_track_index,
                getattr(self.settings, "difficulty", "normal"),
                int(getattr(self.settings, "laps", 3) or 3))
        except Exception as exc:  # NetError, OSError, etc.
            self._online_error(exc, "Não foi possível criar a sala")
            return
        self._lobby_track_index = self.selected_track_index
        self._lobby_laps = int(getattr(self.settings, "laps", 3) or 3)
        self._enter_lobby_waiting()
        code = result if isinstance(result, str) else _get(result, "code") or \
            getattr(self.net, "room_code", None)
        if code:
            self._lobby_confirmed = True
            self._was_host = True
            self._announce_room_code(str(code))
            self.speak(self._lobby_instructions(), priority="normal",
                       key="lobby", max_age=30.0)
        else:
            # Honesto: ainda não confirmou; o código chega por mensagem.
            self.speak("Criando a sala, aguardando o servidor confirmar...",
                       priority="urgent")

    def _announce_room_code(self, code):
        self._lobby_announced_code = code
        spelled = ", ".join(code.upper())
        track = self.tracks[self._clamp_track(
            self._lobby_track_index if self._lobby_track_index is not None
            else self.selected_track_index)]
        laps = self._lobby_laps or int(getattr(self.settings, "laps", 3) or 3)
        self.speak(f"Sala criada! O código é: {spelled}. Repito: {spelled}. "
                   f"Pista {track.name}, {laps} "
                   f"{'volta' if laps == 1 else 'voltas'}.",
                   priority="urgent")

    def _lobby_instructions(self):
        if self._is_host():
            return ("Você é o anfitrião. Passe o código aos amigos; "
                    "quando todos estiverem prontos, aperte Enter para "
                    "começar. Tab ouve a sala, Escape sai.")
        return ("Aperte Enter para dizer que está pronto, Enter de novo "
                "para desmarcar. Tab ouve a sala, Escape sai.")

    def _join_code_key(self, event, action):
        if action == "back":
            self.play("menu_back")
            self._set_menu(ST_ONLINE, online_menu())
            return
        if event.key == pygame.K_BACKSPACE:
            if self.join_code:
                removed = self.join_code[-1]
                self.join_code = self.join_code[:-1]
                self.play("menu_back")
                self.speak(f"Apaguei o {removed}. Código agora: "
                           f"{', '.join(self.join_code) if self.join_code else 'vazio'}.")
            return
        if action == "confirm":
            if len(self.join_code) < 4:
                self.play("error")
                self.speak(f"O código tem 4 letras e você digitou "
                           f"{len(self.join_code)}. Continue digitando.")
                return
            self._join_room(self.join_code)
            return
        char = (event.unicode or "").upper()
        if char.isalpha() and len(char) == 1:
            if len(self.join_code) >= 4:
                self.play("error")
                self.speak("O código já tem 4 letras. Aperte Enter para entrar "
                           "ou Backspace para corrigir.")
                return
            self.join_code += char
            self.play("menu_move")
            self.speak(f"{char}. {len(self.join_code)} de 4 letras"
                       + (". Aperte Enter para entrar." if len(self.join_code) == 4 else "."))

    def _join_room(self, code):
        try:
            self._connect_net()
            self.net.join_room(code, getattr(self.settings, "player_name", "Jogador"))
        except Exception as exc:
            self._online_error(exc, f"Não foi possível entrar na sala {code}")
            return
        self._enter_lobby_waiting()
        self._lobby_announced_code = code
        # Honesto: só anuncia "você entrou" quando o servidor confirmar
        # (mensagem joined/room_update com você na lista).
        self.speak(f"Entrando na sala {', '.join(code)}, "
                   "aguardando o servidor confirmar...",
                   priority="urgent")

    def _is_host(self):
        """Anfitrião segundo o cliente de rede e/ou a lista da sala."""
        if self.net is None:
            return False
        if getattr(self.net, "is_host", False):
            return True
        my_id = getattr(self.net, "player_id", None)
        if my_id is not None:
            entry = self._lobby_state.get(str(my_id))
            if entry and entry.get("is_host"):
                return True
        return False

    def _send_ready(self, value):
        """Marca/desmarca pronto usando a API que o cliente tiver."""
        method = getattr(self.net, "send_ready", None)
        if callable(method):
            try:
                params = inspect.signature(method).parameters
            except (TypeError, ValueError):
                params = {}
            if params:
                method(bool(value))
                return True
            if value:
                method()
                return True
        for name in ("send_unready", "send_not_ready"):
            method = getattr(self.net, name, None)
            if callable(method) and not value:
                method()
                return True
        sender = getattr(self.net, "send_message", None) or \
            getattr(self.net, "send", None)
        if callable(sender):
            sender({"type": "ready", "ready": bool(value)})
            return True
        return False

    def _lobby_confirm(self):
        if self.net is None:
            return
        room = getattr(self.net, "room", None)
        if isinstance(room, dict) and room:
            self._sync_lobby(room)
        if not self._lobby_confirmed:
            self.speak("Ainda aguardando o servidor confirmar a sala.",
                       priority="normal", key="lobby")
            return
        try:
            if self._is_host():
                players = list(self._lobby_state.values())
                my_id = str(getattr(self.net, "player_id", ""))
                not_ready = [p for p in players
                             if not p.get("ready") and not p.get("is_host")
                             and p["id"] != my_id]
                if not_ready and not self._host_start_armed:
                    self._host_start_armed = True
                    self.play("error")
                    names = ", ".join(p["display"] for p in not_ready)
                    self.speak(f"Ainda não estão prontos: {names}. "
                               "Aperte Enter de novo para começar mesmo "
                               "assim, ou aguarde.", priority="urgent")
                    return
                self._host_start_armed = False
                self.play("menu_select")
                self.speak("Começando a corrida para todos!",
                           priority="urgent")
                self.net.send_start()
            else:
                target = not self._my_ready
                if not self._send_ready(target):
                    self.play("error")
                    self.speak("Não foi possível "
                               + ("marcar" if target else "desmarcar")
                               + " pronto nesta versão do cliente.",
                               priority="urgent")
                    return
                self.play("menu_select")
                # A confirmação falada vem do room_update do servidor.
                self.speak("Marcando pronto..." if target
                           else "Desmarcando pronto...",
                           priority="normal", key="lobby")
        except Exception as exc:
            self._online_error(exc, "Erro na sala")

    def _room_players(self):
        """Nomes exibidos da sala (duplicados ganham número)."""
        if self._lobby_state:
            return [entry["display"]
                    for entry in self._lobby_state.values()]
        room = getattr(self.net, "room", None) if self.net else None
        players = _get(room, "players") or _get(room, "members") or []
        names = []
        for player in players:
            name = player if isinstance(player, str) else _get(player, "name")
            if name:
                names.append(str(name))
        return names

    def _lobby_track_laps_text(self):
        if self._lobby_track_index is None and self._lobby_laps is None:
            return ""
        track = self.tracks[self._clamp_track(
            self._lobby_track_index if self._lobby_track_index is not None
            else self.selected_track_index)]
        laps = self._lobby_laps or int(getattr(self.settings, "laps", 3) or 3)
        return (f"Pista {track.name}, {laps} "
                f"{'volta' if laps == 1 else 'voltas'}. ")

    def _speak_lobby_status(self):
        code = getattr(self.net, "room_code", None) or self._lobby_announced_code
        text = f"Sala {', '.join(str(code).upper())}. " if code else ""
        text += self._lobby_track_laps_text()
        entries = list(self._lobby_state.values())
        if entries:
            my_id = str(getattr(self.net, "player_id", "")) if self.net else ""
            described = []
            for entry in entries:
                label = entry["display"]
                marks = []
                if entry.get("is_host"):
                    marks.append("anfitrião")
                if entry["id"] == my_id:
                    marks.append("você")
                marks.append("pronto" if entry.get("ready")
                             or entry.get("is_host") else "não pronto")
                described.append(f"{label} ({', '.join(marks)})")
            ready_count = sum(1 for e in entries
                              if e.get("ready") or e.get("is_host"))
            text += (f"{len(entries)} jogador"
                     f"{'es' if len(entries) != 1 else ''}, "
                     f"{ready_count} pronto"
                     f"{'s' if ready_count != 1 else ''}: "
                     + "; ".join(described) + ". ")
        elif self._lobby_players:
            text += "Na sala: " + ", ".join(self._lobby_players) + ". "
        else:
            text += "Ainda não sei quem entrou na sala. "
        text += self._lobby_instructions()
        self.speak(text, priority="urgent")

    def _sync_lobby(self, room, announce=True):
        """Atualiza o estado da sala e anuncia o que mudou.

        Entradas/saídas, prontos, migração de anfitrião e pista/voltas
        da sala — tudo por id (nomes duplicados são desambiguados).
        """
        if not isinstance(room, dict):
            room = {}
        # Pista/voltas da sala mandam no convidado (visão, HUD e fala).
        track_index = _get(room, "track_index")
        laps = _get(room, "laps")
        track_changed = False
        if isinstance(track_index, int) and not isinstance(track_index, bool):
            if self._lobby_track_index != track_index:
                track_changed = self._lobby_confirmed
            self._lobby_track_index = self._clamp_track(track_index)
        if isinstance(laps, int) and not isinstance(laps, bool) and laps > 0:
            if self._lobby_laps != laps:
                track_changed = track_changed or self._lobby_confirmed
            self._lobby_laps = laps

        players = _get(room, "players") or _get(room, "members") or []
        new_state = {}
        seen_names = {}
        for player in players:
            if isinstance(player, str):
                pid, name, ready, is_host = player, player, False, False
            else:
                pid = _get(player, "id")
                if pid is None:
                    pid = _get(player, "player_id")
                name = str(_get(player, "name") or "Piloto")
                ready = bool(_get(player, "ready", False))
                is_host = bool(_get(player, "is_host", False)
                               or _get(player, "host", False))
            pid = str(pid if pid is not None else name)
            seen_names[name] = seen_names.get(name, 0) + 1
            display = name if seen_names[name] == 1 \
                else f"{name} ({seen_names[name]})"
            new_state[pid] = {"id": pid, "name": name, "display": display,
                              "ready": ready, "is_host": is_host}
        if not new_state:
            return
        old_state = self._lobby_state
        first_sync = not old_state
        my_id = str(getattr(self.net, "player_id", "")) if self.net else ""
        self._lobby_state = new_state
        self._lobby_players = [e["display"] for e in new_state.values()]
        if my_id in new_state:
            self._my_ready = bool(new_state[my_id]["ready"])
        am_host = self._is_host()

        if not self._lobby_confirmed and (my_id in new_state or first_sync):
            self._lobby_confirmed = True
            self._was_host = am_host
            code = getattr(self.net, "room_code", None) \
                or self._lobby_announced_code
            host_entry = next((e for e in new_state.values()
                               if e["is_host"]), None)
            text = "Você entrou na sala"
            if code:
                text += f" {', '.join(str(code).upper())}"
            text += ". " + self._lobby_track_laps_text()
            if am_host:
                text += "Você é o anfitrião. "
            elif host_entry:
                text += f"Anfitrião: {host_entry['display']}. "
            text += (f"{len(new_state)} jogador"
                     f"{'es' if len(new_state) != 1 else ''} na sala. ")
            text += self._lobby_instructions()
            if announce:
                self.play("item_box")
                self.speak(text, priority="urgent")
            return
        if not announce or first_sync:
            self._was_host = am_host
            return

        # Migração de anfitrião.
        if am_host and not self._was_host:
            self.play("lap")
            self.speak("Você virou anfitrião! Quando todos estiverem "
                       "prontos, aperte Enter para começar a corrida.",
                       priority="urgent")
        else:
            old_host = next((e for e in old_state.values()
                             if e["is_host"]), None)
            new_host = next((e for e in new_state.values()
                             if e["is_host"]), None)
            if new_host and (old_host is None
                             or old_host["id"] != new_host["id"]) \
                    and new_host["id"] != my_id:
                self.speak(f"{new_host['display']} virou anfitrião.",
                           priority="normal", key="lobby")
        self._was_host = am_host

        for pid, entry in new_state.items():
            if pid not in old_state:
                if pid != my_id:
                    self.play("item_box")
                    self.speak(f"{entry['display']} entrou na sala. "
                               f"Agora são {len(new_state)} jogadores.",
                               priority="normal", key="lobby")
            elif entry["ready"] != old_state[pid]["ready"] \
                    and not entry["is_host"]:
                if pid == my_id:
                    self.speak("Você está pronto. Aguardando o anfitrião "
                               "começar." if entry["ready"] else
                               "Pronto desmarcado.",
                               priority="normal", key="lobby")
                else:
                    self.speak(f"{entry['display']} "
                               + ("está pronto." if entry["ready"]
                                  else "não está mais pronto."),
                               priority="normal", key="lobby")
        for pid, entry in old_state.items():
            if pid not in new_state and pid != my_id:
                self.speak(f"{entry['display']} saiu da sala. "
                           f"Agora são {len(new_state)} jogadores.",
                           priority="normal", key="lobby")
        if track_changed:
            self.speak("A sala mudou: " + self._lobby_track_laps_text(),
                       priority="normal", key="lobby")
        ready_entries = [e for e in new_state.values()
                         if e["ready"] or e["is_host"]]
        if am_host and len(new_state) > 1 \
                and len(ready_entries) == len(new_state):
            self.speak_throttled(
                "all_ready",
                "Todos prontos! Aperte Enter para começar.",
                15.0, priority="normal")

    def _check_lobby(self):
        if self.net is None:
            return
        code = getattr(self.net, "room_code", None)
        if code and str(code) != str(self._lobby_announced_code) \
                and self._is_host():
            self._lobby_confirmed = True
            self._was_host = True
            self._announce_room_code(str(code))
            self.speak(self._lobby_instructions(), priority="normal",
                       key="lobby", max_age=30.0)
        room = getattr(self.net, "room", None)
        if isinstance(room, dict) and room:
            self._sync_lobby(room)
        # A corrida pode começar por snapshot sem mensagem explícita.
        snapshot = getattr(self.net, "snapshot", None)
        if snapshot is not None and _get(snapshot, "state") in (
                "countdown", "racing", "running"):
            self._start_online_race()

    def _poll_net(self):
        if self.net is None:
            return
        try:
            messages = self.net.poll() or []
        except Exception as exc:
            self._online_error(exc, "Conexão perdida")
            return
        for message in messages:
            self._handle_net_message(message)

    def _handle_net_message(self, message):
        if not isinstance(message, dict):
            return
        mtype = str(message.get("type") or message.get("event") or "").lower()
        if mtype in ("error", "erro"):
            self.play("error")
            self.speak("Erro do servidor: " +
                       str(message.get("message") or message.get("error") or "desconhecido"),
                       priority="urgent")
            if self.state == ST_LOBBY and not self._lobby_confirmed:
                self._close_net()
                self._set_menu(ST_ONLINE, online_menu())
        elif mtype in ("room_created", "created"):
            room = message.get("room")
            if isinstance(room, dict):
                self._sync_lobby(room, announce=False)
            code = message.get("code") or message.get("room_code") \
                or getattr(self.net, "room_code", None)
            if code and str(code) != str(self._lobby_announced_code):
                self._lobby_confirmed = True
                self._was_host = True
                self._announce_room_code(str(code))
                self.speak(self._lobby_instructions(), priority="normal",
                           key="lobby", max_age=30.0)
            elif code:
                self._lobby_confirmed = True
                self._was_host = True
        elif mtype in ("joined", "room_update", "room_state"):
            room = message.get("room")
            if not isinstance(room, dict):
                room = getattr(self.net, "room", None)
            if isinstance(room, dict) and room:
                self._sync_lobby(room)
            elif mtype == "joined" and not self._lobby_confirmed:
                self._lobby_confirmed = True
                self.speak("Você entrou na sala. "
                           + self._lobby_track_laps_text()
                           + self._lobby_instructions(),
                           priority="urgent")
        elif mtype in ("player_joined", "player_entered"):
            room = getattr(self.net, "room", None)
            if isinstance(room, dict) and room:
                self._sync_lobby(room)
            else:
                name = message.get("name") or _get(message.get("player"), "name")
                if name:
                    self.play("item_box")
                    self.speak(f"{name} entrou na sala.",
                               priority="normal", key="lobby")
        elif mtype in ("player_left", "left"):
            room = getattr(self.net, "room", None)
            if isinstance(room, dict) and room:
                self._sync_lobby(room)
            else:
                name = message.get("name") or _get(message.get("player"), "name")
                if name:
                    self.speak(f"{name} saiu da sala.",
                               priority="normal", key="lobby")
        elif mtype in ("countdown",):
            value = message.get("value")
            if value is not None and value != self._online_last_countdown:
                self._online_last_countdown = value
                self._handle_race_event(("countdown", {"value": value}))
        elif mtype in ("go", "started", "start"):
            if self.state == ST_LOBBY:
                self._start_online_race()
            self._handle_race_event(("go", {}))
        elif mtype in ("snapshot", "state", "race_state", "race_started"):
            snapshot = message.get("snapshot") or message
            if mtype == "race_started" and self.state == ST_LOBBY:
                self._start_online_race()
            self._apply_snapshot(snapshot, message.get("events") or [])
        elif mtype in ("finished", "results", "race_finished", "result"):
            results = message.get("results") or message.get("ranking") or \
                getattr(self.net, "results", None)
            self._finish_online(results)
        elif mtype in ("disconnected", "closed", "kicked"):
            self._leave_online_to_menu("A conexão com o servidor foi encerrada.")

    def _start_online_race(self):
        if self.state == ST_ONLINE_RACE:
            return
        self.state = ST_ONLINE_RACE
        self._online_last_position = None
        self._online_last_lap = None
        self._online_last_countdown = None
        self._online_escape_armed = False
        self._online_i_finished = False
        self._input_timer = 0.0
        self._reset_race_audio_state()
        self._countdown_value = 3
        self._result_lines = []
        self._engine_start()
        # Pista/voltas da sala (o convidado corre o que o anfitrião
        # escolheu), anunciadas sem a contagem cortar.
        track_index = self._lobby_track_index
        snapshot = self._online_snapshot
        snap_track = _get(snapshot, "track_index")
        if isinstance(snap_track, int):
            track_index = snap_track
        laps = self._lobby_laps
        snap_laps = _get(snapshot, "laps")
        if isinstance(snap_laps, int) and snap_laps > 0:
            laps = snap_laps
        track = self.tracks[self._clamp_track(
            track_index if track_index is not None
            else self.selected_track_index)]
        self._announce_race_start(
            track.name,
            laps or int(getattr(self.settings, "laps", 3) or 3))

    def _leave_online_to_menu(self, text):
        self._engine_stop()
        self.speak(text, priority="urgent")
        self._close_net()
        self._set_menu(ST_MAIN, main_menu(), announce=False)
        self.speak(self._menu_announcement(self.menu), priority="normal",
                   key="menu", max_age=30.0)

    def _online_me(self):
        snap = self._online_snapshot
        players = _get(snap, "players") or _get(snap, "karts") or []
        my_id = getattr(self.net, "player_id", None) if self.net else None
        for player in players:
            if _get(player, "is_you") or _get(player, "you"):
                return player
            pid = _get(player, "id")
            if pid is None:
                pid = _get(player, "player_id")
            if my_id is not None and pid is not None and str(pid) == str(my_id):
                return player
        return _get(snap, "player") or _get(snap, "you")

    def _apply_snapshot(self, snapshot, external_events=None):
        if snapshot is None:
            return
        self._online_snapshot = snapshot
        # Snapshot também pode trazer pista/voltas da sala.
        snap_track = _get(snapshot, "track_index")
        if isinstance(snap_track, int) and not isinstance(snap_track, bool):
            self._lobby_track_index = self._clamp_track(snap_track)
        snap_laps = _get(snapshot, "laps")
        if isinstance(snap_laps, int) and snap_laps > 0:
            self._lobby_laps = snap_laps
        state = _get(snapshot, "state")
        if self.state == ST_LOBBY and state in ("countdown", "racing", "running"):
            self._start_online_race()
        if self.state != ST_ONLINE_RACE:
            return
        countdown = _get(snapshot, "countdown")
        if countdown is not None and state == "countdown":
            value = int(countdown) + 1 if isinstance(countdown, float) else countdown
            self._countdown_value = value
            if value != self._online_last_countdown and isinstance(value, int) and value > 0:
                self._online_last_countdown = value
                self._handle_race_event(("countdown", {"value": value}))
        events = list(external_events or []) + list(_get(snapshot, "events") or [])
        for event in events:
            if isinstance(event, dict):
                code = event.get("code") or event.get("type")
                self._handle_race_event((code, event))
            elif isinstance(event, (list, tuple)) and event:
                self._handle_race_event(event)
        me = self._online_me()
        if me is not None:
            position, lap = _get(me, "position"), _get(me, "lap")
            if position is not None and self._online_last_position is not None \
                    and position != self._online_last_position \
                    and not events:
                self._handle_race_event(("position", {"position": position}))
            if lap is not None and self._online_last_lap is not None \
                    and lap > self._online_last_lap and not events:
                self._handle_race_event(("lap", {"lap": lap}))
            self._online_last_position = position
            self._online_last_lap = lap
            self._engine_update(_get(me, "speed", 0.0), _get(me, "lateral", 0.0))
            self._update_positional_audio()
        if state == "finished":
            results = _get(snapshot, "results") or getattr(self.net, "results", None)
            if results:  # sem resultados, aguarda a mensagem race_finished
                self._finish_online(results)

    def _update_online_race(self, dt):
        if self.net is None:
            self._leave_online_to_menu("Conexão perdida.")
            return
        self._poll_net()
        if self.state != ST_ONLINE_RACE:
            return
        snapshot = getattr(self.net, "snapshot", None)
        if snapshot is not None and snapshot is not self._online_snapshot:
            self._apply_snapshot(snapshot)
        results = getattr(self.net, "results", None)
        if results and self.state == ST_ONLINE_RACE and \
                _get(self._online_snapshot, "state") == "finished":
            self._finish_online(results)
            return
        self._input_timer -= dt
        if self._input_timer <= 0:
            self._input_timer = 1.0 / 20.0  # envia input a 20 Hz
            steer, accelerate, brake, use_item = self._read_driving_input()
            try:
                self.net.send_input(steer, accelerate, brake, use_item)
            except Exception as exc:
                self._online_error(exc, "Conexão perdida durante a corrida")

    def _finish_online(self, results):
        if self.state == ST_ONLINE_FINISHED:
            return
        self._engine_stop()
        self.play("finish")
        ranking = results if isinstance(results, (list, tuple)) else \
            _get(results, "ranking") or _get(results, "players") or []
        my_id = getattr(self.net, "player_id", None) if self.net else None
        entries = []
        for i, entry in enumerate(ranking, start=1):
            name = entry if isinstance(entry, str) else _get(entry, "name")
            if not name:
                continue
            position = _get(entry, "position") or i
            race_time = _get(entry, "time")
            pid = _get(entry, "id") or _get(entry, "player_id")
            is_me = my_id is not None and pid is not None \
                and str(pid) == str(my_id)
            entries.append((int(position), str(name), race_time, is_me))
        entries.sort(key=lambda entry: entry[0])
        self._result_lines = []
        spoken = []
        my_position = None
        for position, name, race_time, is_me in entries:
            line = f"{position}º  {name}" + (" (você)" if is_me else "")
            if isinstance(race_time, (int, float)) and race_time > 0:
                line += f"  —  {self._format_time(race_time)}"
            self._result_lines.append(line)
            spoken.append(f"{position}º, {name}"
                          + (" (você)" if is_me else "")
                          + (f", {self._format_time(race_time)}"
                             if isinstance(race_time, (int, float))
                             and race_time > 0 else ""))
            if is_me:
                my_position = position
        if my_position is None:
            position, _lap, _speed, _item = self._current_player_state()
            my_position = position
        self._result_position = my_position
        text = "Fim da corrida online!"
        if my_position is not None:
            text += f" Você terminou em {my_position}º de {self._total_karts()}."
            if my_position == 1:
                text += " Vitória! Parabéns, campeão!"
            elif my_position <= 3:
                text += " Pódio! Muito bem!"
        if spoken:
            text += " Classificação final: " + "; ".join(spoken) + "."
        items = []
        if self.net is not None:
            items.append(MenuItem(
                "Revanche na mesma sala", "rematch",
                description="Volta ao lobby da mesma sala para correr de novo"))
        items.append(MenuItem("Jogar online de novo", "play_online"))
        items.append(MenuItem("Menu principal", "main_menu"))
        items.append(MenuItem("Sair do jogo", "quit"))
        menu = Menu("O que você quer fazer?", items)
        self._set_menu(ST_ONLINE_FINISHED, menu, announce=False)
        self.speak(text, priority="urgent")
        self.speak(self._menu_announcement(menu), priority="normal",
                   key="menu", max_age=30.0)

    def _rematch(self):
        """Revanche: volta ao lobby da mesma sala (servidor permite:
        após race_finished a sala aceita ready/start de novo)."""
        if self.net is None:
            self._set_menu(ST_ONLINE, online_menu())
            return
        self._online_snapshot = None
        self._my_ready = False
        self._host_start_armed = False
        for entry in self._lobby_state.values():
            entry["ready"] = False
        self.state = ST_LOBBY
        self._lobby_confirmed = True
        self._was_host = self._is_host()
        self.speak("Revanche! De volta à sala. "
                   + self._lobby_track_laps_text()
                   + self._lobby_instructions(), priority="urgent")
        # Pede o estado atual ao servidor via poll do próximo frame;
        # room_update pós-corrida também sincroniza prontos/anfitrião.
        self._poll_net()
        self._check_lobby()

    # -- visão unificada da corrida (offline e online) -------------------------
    def _race_view(self):
        """Estado da corrida num formato só, para desenhar e posicionar sons.

        Offline lê ``self.race``; online lê o snapshot do servidor.
        Devolve ``None`` fora de corrida.
        """
        total_laps = int(getattr(self.settings, "laps", 3) or 3)
        if self.state in (ST_ONLINE_RACE, ST_ONLINE_FINISHED) \
                and self._online_snapshot is not None:
            snapshot = self._online_snapshot
            me = self._online_me() or {}
            players = _get(snapshot, "players") or _get(snapshot, "karts") or []
            snap_track = _get(snapshot, "track_index")
            if not isinstance(snap_track, int) \
                    or isinstance(snap_track, bool):
                snap_track = self._lobby_track_index
            track_index = self._clamp_track(
                snap_track if snap_track is not None
                else self.selected_track_index)
            track = self.tracks[track_index]
            snap_laps = _get(snapshot, "laps")
            if not isinstance(snap_laps, int) or snap_laps <= 0:
                snap_laps = self._lobby_laps
            laps = int(snap_laps or total_laps)
            opponents = []
            for index, player in enumerate(players):
                if player is me:
                    continue
                opponents.append({
                    "id": _get(player, "id") or _get(player, "player_id")
                          or _get(player, "name"),
                    "name": str(_get(player, "name") or "Piloto"),
                    "distance": float(_get(player, "distance", 0.0) or 0.0),
                    "lateral": float(_get(player, "lateral", 0.0) or 0.0),
                    "speed": float(_get(player, "speed", 0.0) or 0.0),
                    "item": _get(player, "item"),
                    "position": _get(player, "position"),
                    "lap": _get(player, "lap"),
                    "shield": float(_get(player, "shield_time", 0.0) or 0.0),
                    "boost": float(_get(player, "boost_time", 0.0) or 0.0),
                    "spin": float(_get(player, "spin_time", 0.0) or 0.0),
                    "finished": bool(_get(player, "finished", False)),
                    "finish_time": _get(player, "finish_time"),
                    "color_index": index + 1,
                })
            pools = []
            for pool in (_get(snapshot, "oil_pools") or _get(snapshot, "pools")
                         or _get(snapshot, "oil") or []):
                pools.append({
                    "distance": float(_get(pool, "distance", 0.0) or 0.0),
                    "lateral": float(_get(pool, "lateral", 0.0) or 0.0),
                })
            return {
                "track": track, "track_index": track_index,
                "distance": float(_get(me, "distance", 0.0) or 0.0),
                "lateral": float(_get(me, "lateral", 0.0) or 0.0),
                "speed": float(_get(me, "speed", 0.0) or 0.0),
                "item": _get(me, "item"),
                "position": _get(me, "position"),
                "lap": _get(me, "lap"),
                "time": float(_get(snapshot, "time", 0.0) or 0.0),
                "countdown": _get(snapshot, "countdown"),
                "race_state": _get(snapshot, "state") or "racing",
                "total_laps": laps,
                "total_distance": track.lap_length * laps,
                "shield": float(_get(me, "shield_time", 0.0) or 0.0),
                "boost": float(_get(me, "boost_time", 0.0) or 0.0),
                "spin": float(_get(me, "spin_time", 0.0) or 0.0),
                "finished": bool(_get(me, "finished", False)),
                "finish_time": _get(me, "finish_time"),
                "opponents": opponents, "pools": pools,
            }
        race = self.race
        if race is None:
            return None
        player = getattr(race, "player", None)
        if player is None:
            return None
        track = getattr(race, "track", None) or \
            self.tracks[self.selected_track_index]
        laps = int(getattr(race, "laps", total_laps) or total_laps)
        opponents = []
        for index, opponent in enumerate(getattr(race, "opponents", []) or []):
            opponents.append({
                "id": getattr(opponent, "name", index),
                "name": str(getattr(opponent, "name", "Piloto")),
                "distance": float(getattr(opponent, "distance", 0.0) or 0.0),
                "lateral": float(getattr(opponent, "lateral", 0.0) or 0.0),
                "speed": float(getattr(opponent, "speed", 0.0) or 0.0),
                "item": getattr(opponent, "item", None),
                "position": None,
                "lap": None,
                "shield": float(getattr(opponent, "shield_time", 0.0) or 0.0),
                "boost": float(getattr(opponent, "boost_time", 0.0) or 0.0),
                "spin": float(getattr(opponent, "spin_time", 0.0) or 0.0),
                "finished": bool(getattr(opponent, "finished", False)),
                "finish_time": getattr(opponent, "finish_time", None),
                "color_index": index + 1,
            })
        # Posições dos oponentes pela distância (quem terminou, pelo tempo).
        ranked = sorted(
            [{"name": "__player__",
                          "distance": float(getattr(player, "distance", 0.0) or 0.0),
                          "finished": bool(getattr(player, "finished", False)),
                          "finish_time": getattr(player, "finish_time", None)}]
            + opponents,
            key=lambda k: (0 if k["finished"] else 1,
                           k["finish_time"] if k["finished"]
                           and k["finish_time"] is not None else 0.0,
                           -k["distance"]))
        for index, kart in enumerate(ranked, start=1):
            if kart["name"] != "__player__":
                kart["position"] = index
        pools = []
        for pool in (getattr(race, "_pools", None)
                     or getattr(race, "pools", None)
                     or getattr(race, "oil_pools", None) or []):
            pools.append({
                "distance": float(_get(pool, "distance", 0.0) or 0.0),
                "lateral": float(_get(pool, "lateral", 0.0) or 0.0),
            })
        return {
            "track": track, "track_index": self.selected_track_index,
            "distance": float(getattr(player, "distance", 0.0) or 0.0),
            "lateral": float(getattr(player, "lateral", 0.0) or 0.0),
            "speed": float(getattr(player, "speed", 0.0) or 0.0),
            "item": getattr(player, "item", None),
            "position": getattr(race, "position", None),
            "lap": getattr(race, "lap", None),
            "time": float(getattr(race, "time", 0.0) or 0.0),
            "countdown": getattr(race, "countdown", None),
            "race_state": getattr(race, "state", "racing"),
            "total_laps": laps,
            "total_distance": track.lap_length * laps,
            "shield": float(getattr(player, "shield_time", 0.0) or 0.0),
            "boost": float(getattr(player, "boost_time", 0.0) or 0.0),
            "spin": float(getattr(player, "spin_time", 0.0) or 0.0),
            "finished": bool(getattr(player, "finished", False)),
            "finish_time": getattr(player, "finish_time", None),
            "opponents": opponents, "pools": pools,
        }

    # -- desenho: utilidades -----------------------------------------------------
    def _font(self, size, bold=True):
        if _art_mod is not None:
            try:
                return _art_mod.get_font(size, bold=bold)
            except Exception:
                pass
        cache = getattr(self, "_font_cache", None)
        if cache is None:
            cache = self._font_cache = {}
        key = (size, bold)
        if key not in cache:
            cache[key] = pygame.font.SysFont(None, size, bold=bold)
        return cache[key]

    def _draw_text(self, text, y, font, color=(255, 255, 255), x=60):
        surface = font.render(str(text)[:110], True, color)
        self.screen.blit(surface, (x, y))
        return surface.get_width()

    def _text_center(self, text, y, font, color=(255, 255, 255), x=None,
                     shadow=True):
        if x is None:
            x = WINDOW_SIZE[0] // 2
        surface = font.render(str(text), True, color)
        rect = surface.get_rect(midtop=(x, y))
        if shadow:
            dark = font.render(str(text), True, (10, 10, 25))
            self.screen.blit(dark, rect.move(3, 3))
        self.screen.blit(surface, rect)
        return rect

    def _wrap_lines(self, text, font, width):
        lines, line = [], ""
        for word in str(text).split():
            candidate = f"{line} {word}".strip()
            if font.size(candidate)[0] > width and line:
                lines.append(line)
                line = word
            else:
                line = candidate
        if line:
            lines.append(line)
        return lines

    def _draw_wrapped(self, text, y, font, color=(255, 255, 255), width=900,
                      x=60, max_lines=None):
        lines = self._wrap_lines(text, font, width)
        if max_lines:
            lines = lines[:max_lines]
        for line in lines:
            self._draw_text(line, y, font, color, x=x)
            y += font.get_linesize()
        return y

    def _art_surface(self, key, size, draw, cache_attr="_art_cache",
                     cap=192):
        """Superfície da arte desenhada uma vez e reutilizada (cache).

        Logo, karts, ícones, painéis e fundo são caros de redesenhar a
        cada quadro (o logo grande passa de 30 ms); aqui cada variante
        é desenhada uma vez e depois só sofre ``blit``. O cache tem
        teto e é limpo inteiro ao estourar, para não crescer sem fim
        com escalas/inclinações dos oponentes.
        """
        cache = getattr(self, cache_attr, None)
        if cache is None:
            cache = {}
            setattr(self, cache_attr, cache)
        surface = cache.get(key)
        if surface is None:
            if len(cache) >= cap:
                cache.clear()
            surface = pygame.Surface(
                (max(1, int(size[0])), max(1, int(size[1]))),
                pygame.SRCALPHA)
            draw(surface)
            cache[key] = surface
        return surface

    def _draw_logo(self, rect, subtitle=True):
        """Logo oficial (art.draw_logo) com cache; False sem art.py."""
        if _art_mod is None:
            return False
        x, y, width, height = (int(value) for value in rect)
        surface = self._art_surface(
            ("logo", width, height, bool(subtitle)), (width, height),
            lambda surf: _art_mod.draw_logo(
                surf, (0, 0, width, height), subtitle=subtitle))
        self.screen.blit(surface, (x, y))
        return True

    def _checkered_strip(self, rect, rows=2):
        """Faixa quadriculada (art.draw_checkered_strip) com cache."""
        x, y, width, height = (int(value) for value in rect)
        if _art_mod is not None:
            surface = self._art_surface(
                ("strip", width, height, int(rows)), (width, height),
                lambda surf: _art_mod.draw_checkered_strip(
                    surf, (0, 0, width, height), rows=rows))
            self.screen.blit(surface, (x, y))
            return
        square = max(4, height // max(1, rows))
        for row in range(rows):
            for col in range(width // square + 1):
                color = (245, 245, 245) if (row + col) % 2 == 0 \
                    else (18, 18, 22)
                pygame.draw.rect(
                    self.screen, color,
                    (x + col * square, y + row * square, square, square))

    def _panel(self, rect, alpha=205, color=(12, 16, 38), radius=22,
               border=(255, 210, 60)):
        if _art_mod is not None and tuple(color) == (12, 16, 38):
            # Painel oficial do HUD/menus (art.draw_hud_panel), em cache.
            # border=None continua sem borda visível (borda azul-marinho),
            # em vez da borda dourada padrão do art.py.
            width, height = int(rect[2]), int(rect[3])
            effective_border = tuple(border) if border else (10, 14, 36)
            surface = self._art_surface(
                ("panel", width, height, int(alpha), effective_border),
                (width, height),
                lambda surf: _art_mod.draw_hud_panel(
                    surf, (0, 0, width, height), alpha=int(alpha),
                    border=effective_border))
            self.screen.blit(surface, (int(rect[0]), int(rect[1])))
            return
        surface = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        pygame.draw.rect(surface, color + (alpha,),
                         (0, 0, rect[2], rect[3]), border_radius=radius)
        if border:
            pygame.draw.rect(surface, border + (255,),
                             (0, 0, rect[2], rect[3]), width=3,
                             border_radius=radius)
        self.screen.blit(surface, (rect[0], rect[1]))

    def _checkered_banner(self, y=0, height=26, square=26):
        self._checkered_strip((0, y, WINDOW_SIZE[0], height), rows=2)

    # -- desenho: cenário ----------------------------------------------------------
    def _theme(self, track_index=None):
        if track_index is None:
            track_index = self.selected_track_index
        if _art_mod is not None:
            try:
                return _art_mod.theme_for(track_index)
            except Exception:
                pass
        return TRACK_THEMES[int(track_index or 0) % len(TRACK_THEMES)]

    def _draw_sky(self, theme, horizon=268, parallax=0.0, scroll=0.0):
        if _art_mod is not None:
            # Fundo oficial da pista (céu, sol, nuvens, montanhas, mar e
            # cenário no horizonte), com paralaxe pela curva/distância.
            # Cache por faixa de deslocamento: o fundo inteiro é uma
            # superfície grande, então só guardamos poucas variantes.
            offset = parallax * 0.45 + scroll * 28.0
            bucket = int(offset // 4) * 4
            surface = self._art_surface(
                ("bg", theme.get("name", id(theme)), int(horizon), bucket),
                WINDOW_SIZE,
                lambda surf: _art_mod.draw_background(
                    surf, theme, offset=float(bucket),
                    horizon=int(horizon)),
                cache_attr="_bg_cache", cap=4)
            self.screen.blit(surface, (0, 0))
            return
        width, height = WINDOW_SIZE
        top, bottom = theme["sky_top"], theme["sky_bottom"]
        bands = 28
        for i in range(bands):
            ratio = i / max(1, bands - 1)
            color = tuple(int(top[c] + (bottom[c] - top[c]) * ratio)
                          for c in range(3))
            y0 = int(horizon * i / bands)
            y1 = int(horizon * (i + 1) / bands) + 1
            pygame.draw.rect(self.screen, color, (0, y0, width, y1 - y0))
        # Sol com brilho.
        sun_x = int(width * 0.78 - parallax * 0.25)
        sun_y = theme["sun_y"]
        for radius, alpha in ((74, 36), (54, 60), (38, 255)):
            glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, theme["sun"] + (alpha,),
                               (radius, radius), radius)
            self.screen.blit(glow, (sun_x - radius, sun_y - radius))
        # Nuvens (posições determinísticas, com parallax).
        cloud_rng = random.Random(1234)
        for _ in range(9):
            base_x = cloud_rng.uniform(0, width + 240)
            cloud_y = cloud_rng.uniform(112, max(126, horizon - 84))
            scale = cloud_rng.uniform(0.6, 1.5)
            drift = (scroll * 2.0) % (width + 240)
            x = (base_x - drift - parallax * 0.45) % (width + 240) - 120
            puff = (255, 255, 255) if theme["sun_y"] < 150 else (255, 225, 205)
            for dx, dy, radius in ((0, 0, 30), (34, 6, 24), (-34, 8, 22),
                                   (12, -12, 24)):
                pygame.draw.ellipse(
                    self.screen, puff,
                    (x + dx * scale - radius * scale, cloud_y + dy * scale,
                     radius * 2 * scale, radius * 1.15 * scale))
        if theme.get("sea"):
            pygame.draw.rect(self.screen, theme["sea"],
                             (0, horizon - 26, width, 30))
            for i in range(26):  # brilhos na água
                x = (i * 173 + int(scroll * 30)) % width
                pygame.draw.line(self.screen, (190, 235, 255),
                                 (x, horizon - 18 + (i % 4) * 6),
                                 (x + 26, horizon - 18 + (i % 4) * 6), 2)
        # Montanhas e colinas em silhueta.
        for color, base, amp, freq, phase, shift in (
                (theme["mountain"], horizon - 6, 92, 0.0045, 1.7, 0.55),
                (theme["hill"], horizon + 4, 46, 0.0075, 4.2, 0.8)):
            points = [(0, horizon + 8)]
            for x in range(0, width + 40, 40):
                wave = math.sin((x + parallax * shift) * freq + phase) \
                    + 0.55 * math.sin((x + parallax * shift) * freq * 2.7
                                      + phase * 2.0)
                points.append((x, base - amp * (0.55 + 0.45 * wave)))
            points.append((width, horizon + 8))
            pygame.draw.polygon(self.screen, color, points)
        pygame.draw.rect(self.screen, theme["grass"][1],
                         (0, horizon, width, height - horizon))

    def _draw_scenery_item(self, kind, x, y_bottom, size, variant):
        """Árvore/pinheiro/palmeira/placa/luminária desenhados por formas."""
        if size < 6:
            return
        trunk = (105, 72, 42)
        if kind == "pine":
            pygame.draw.rect(self.screen, trunk,
                             (x - size * 0.05, y_bottom - size * 0.28,
                              size * 0.1, size * 0.28))
            for i, (w_ratio, y_ratio) in enumerate(
                    ((0.62, 0.18), (0.48, 0.48), (0.32, 0.76))):
                green = _shade((34, 110, 58), 1.0 + i * 0.14)
                pygame.draw.polygon(self.screen, green, [
                    (x - size * w_ratio / 2, y_bottom - size * y_ratio),
                    (x + size * w_ratio / 2, y_bottom - size * y_ratio),
                    (x, y_bottom - size * (y_ratio + 0.42))])
        elif kind == "palm":
            lean = size * 0.16 if variant % 2 else -size * 0.1
            pygame.draw.line(self.screen, trunk, (x, y_bottom),
                             (x + lean, y_bottom - size * 0.82),
                             max(2, int(size * 0.07)))
            top = (x + lean, y_bottom - size * 0.82)
            for angle in (-2.7, -2.1, -1.5, -0.9, -0.35):
                end = (top[0] + math.cos(angle) * size * 0.52,
                       top[1] + math.sin(angle) * size * 0.34 + size * 0.12)
                pygame.draw.line(self.screen, (42, 160, 78), top, end,
                                 max(2, int(size * 0.055)))
            pygame.draw.circle(self.screen, (130, 90, 45),
                               (int(top[0]), int(top[1] + size * 0.05)),
                               max(2, int(size * 0.07)))
        elif kind == "sign":
            pygame.draw.rect(self.screen, (90, 90, 95),
                             (x - size * 0.04, y_bottom - size * 0.72,
                              size * 0.08, size * 0.72))
            board = pygame.Rect(x - size * 0.34, y_bottom - size * 1.02,
                                size * 0.68, size * 0.36)
            pygame.draw.rect(self.screen, (245, 200, 40), board,
                             border_radius=max(2, int(size * 0.05)))
            pygame.draw.rect(self.screen, (30, 30, 30), board,
                             width=max(1, int(size * 0.035)),
                             border_radius=max(2, int(size * 0.05)))
            direction = 1 if variant % 2 else -1
            cy = board.centery
            pygame.draw.polygon(self.screen, (25, 25, 25), [
                (x - direction * size * 0.2, cy - size * 0.07),
                (x + direction * size * 0.08, cy - size * 0.07),
                (x + direction * size * 0.08, cy - size * 0.14),
                (x + direction * size * 0.24, cy),
                (x + direction * size * 0.08, cy + size * 0.14),
                (x + direction * size * 0.08, cy + size * 0.07),
                (x - direction * size * 0.2, cy + size * 0.07)])
        elif kind == "lamp":
            pygame.draw.rect(self.screen, (70, 74, 84),
                             (x - size * 0.035, y_bottom - size * 0.95,
                              size * 0.07, size * 0.95))
            pygame.draw.circle(self.screen, (255, 240, 170),
                               (int(x), int(y_bottom - size * 1.0)),
                               max(2, int(size * 0.11)))
            pygame.draw.circle(self.screen, (70, 74, 84),
                               (int(x), int(y_bottom - size * 1.0)),
                               max(2, int(size * 0.13)),
                               width=max(1, int(size * 0.03)))
        else:  # tree
            pygame.draw.rect(self.screen, trunk,
                             (x - size * 0.055, y_bottom - size * 0.42,
                              size * 0.11, size * 0.42))
            greens = [(44, 140, 62), (56, 162, 72), (38, 124, 56)]
            for dx, dy, radius in ((0, -0.78, 0.34), (-0.24, -0.58, 0.26),
                                   (0.24, -0.58, 0.26), (0, -0.5, 0.3)):
                pygame.draw.circle(
                    self.screen, greens[variant % len(greens)],
                    (int(x + dx * size), int(y_bottom + dy * size)),
                    max(3, int(radius * size)))
            if variant % 3 == 0 and size > 26:  # frutinhas
                for dx, dy in ((-0.16, -0.66), (0.14, -0.8), (0.02, -0.52)):
                    pygame.draw.circle(
                        self.screen, (235, 70, 70),
                        (int(x + dx * size), int(y_bottom + dy * size)),
                        max(2, int(size * 0.045)))

    # -- desenho: kart -------------------------------------------------------------
    def _draw_kart(self, cx, bottom, width, color, name=None,
                   is_player=False, tilt=0.0, spin=0.0, shield=False,
                   boost=False, bounce=0.0):
        """Kart do designer (art.draw_kart), em cache por variante.

        ``tilt`` segue a convenção do cliente (-1..1, como o volante);
        aqui vira graus para o art.py. Turbo acende as chamas, escudo
        desenha a bolha e o giro do óleo oscila — os mesmos estados que
        a voz e os sons anunciam. Sem art.py, usa o desenho interno.
        """
        if _art_mod is None or width < 8:
            self._draw_kart_fallback(
                cx, bottom, width, color, name=name, is_player=is_player,
                tilt=tilt, spin=spin, shield=shield, boost=boost,
                bounce=bounce)
            return
        scale = max(0.05, float(width) / 200.0)
        qscale = max(0.05, round(scale / 0.01) * 0.01)
        tilt_deg = max(-30.0, min(30.0, float(tilt or 0.0) * 16.0))
        qtilt = int(round(tilt_deg / 4.0) * 4)
        spin_deg = math.sin(time.monotonic() * 16.0) * 26.0 \
            if spin and spin > 0 else 0.0
        qspin = int(round(spin_deg / 8.0) * 8)
        label = None
        if name and width >= 64:
            label = ("Você" if is_player else str(name))[:18]
        surf_w = int(340 * qscale) + 32
        surf_h = int(320 * qscale) + 72
        ground_y = surf_h - 36
        surface = self._art_surface(
            ("kart", tuple(color), round(qscale, 3), bool(boost),
             bool(shield), qtilt, qspin, label),
            (surf_w, surf_h),
            lambda surf: _art_mod.draw_kart(
                surf, surf_w // 2, ground_y, qscale, tuple(color),
                name=label, tilt=qtilt, turbo=bool(boost),
                shield=bool(shield), spin=qspin if qspin else False))
        self.screen.blit(surface, (int(cx - surf_w / 2),
                                   int(bottom + bounce - ground_y)))

    def _draw_item_icon(self, item, cx, cy, size):
        """Ícone de item do designer (art.draw_item_icon), em cache.

        Item vazio/None vira o espaço com "?" do HUD; o nome do item
        continua escrito embaixo e falado pela tecla I.
        """
        if _art_mod is None:
            self._draw_item_icon_fallback(item, cx, cy, size)
            return
        qsize = max(16, int(round(size)))
        surface = self._art_surface(
            ("item_icon", str(item).strip().lower() if item else "",
             qsize),
            (qsize, qsize),
            lambda surf: _art_mod.draw_item_icon(
                surf, (0, 0, qsize, qsize), item, panel=True))
        self.screen.blit(surface, (int(cx - qsize / 2),
                                   int(cy - qsize / 2)))

    def _draw_item_box(self, cx, cy, size):
        """Caixa de item do designer (art.draw_item_box), em cache.

        O brilho pulsante entra em degraus no cache; a caixa também é
        indicada por pings posicionais e pela voz, nunca só pelo desenho.
        """
        if _art_mod is None or size < 7:
            self._draw_item_box_fallback(cx, cy, size)
            return
        now = time.monotonic()
        bob = math.sin(now * 3.2 + cx * 0.05) * size * 0.08
        qsize = max(8, int(round(size / 2.0) * 2))
        pulse = (round((now % 1.0) / 0.25) * 0.25) % 1.0
        surf_size = int(qsize * 1.9) + 8
        surface = self._art_surface(
            ("item_box", qsize, pulse), (surf_size, surf_size),
            lambda surf: _art_mod.draw_item_box(
                surf, surf_size // 2, surf_size // 2, qsize, pulse=pulse))
        self.screen.blit(surface, (int(cx - surf_size / 2),
                                   int(cy + bob - surf_size / 2)))

    def _draw_kart_fallback(self, cx, bottom, width, color, name=None, is_player=False,
                   tilt=0.0, spin=0.0, shield=False, boost=False, bounce=0.0):
        """Kart visto de trás: rodas, carroceria, aerofólio e piloto."""
        if width < 8:
            return
        now = time.monotonic()
        if spin > 0:
            tilt += math.sin(now * 16.0) * 0.9
        lean = tilt * width * 0.07
        height = width * 0.80
        bottom = bottom + bounce
        dark = _shade(color, 0.62)
        light = _shade(color, 1.28)
        # Sombra no chão.
        shadow = pygame.Surface((int(width * 1.24), int(width * 0.24)),
                                pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 105), shadow.get_rect())
        self.screen.blit(shadow, (cx - width * 0.62, bottom - width * 0.13))
        # Chamas do turbo, atrás dos escapamentos.
        if boost:
            flicker = 0.75 + 0.35 * math.sin(now * 42.0 + cx)
            for side in (-1, 1):
                ex = cx + side * width * 0.17
                ey = bottom - height * 0.20
                length = width * 0.42 * flicker
                pygame.draw.polygon(self.screen, (255, 120, 25), [
                    (ex - width * 0.055, ey), (ex + width * 0.055, ey),
                    (ex, ey + length)])
                pygame.draw.polygon(self.screen, (255, 215, 80), [
                    (ex - width * 0.03, ey), (ex + width * 0.03, ey),
                    (ex, ey + length * 0.62)])
        # Rodas traseiras (grandes) e dianteiras (menores, mais altas).
        for side in (-1, 1):
            wheel_w, wheel_h = width * 0.235, height * 0.46
            wx = cx + side * width * 0.40 - wheel_w / 2
            wy = bottom - wheel_h
            pygame.draw.rect(self.screen, (22, 22, 26), (wx, wy, wheel_w, wheel_h),
                             border_radius=int(wheel_w * 0.32))
            pygame.draw.rect(self.screen, (52, 52, 58),
                             (wx + wheel_w * 0.16, wy + wheel_h * 0.1,
                              wheel_w * 0.68, wheel_h * 0.8),
                             border_radius=int(wheel_w * 0.26))
            pygame.draw.circle(self.screen, (185, 190, 198),
                               (int(wx + wheel_w / 2), int(wy + wheel_h / 2)),
                               max(2, int(wheel_w * 0.21)))
            pygame.draw.circle(self.screen, color,
                               (int(wx + wheel_w / 2), int(wy + wheel_h / 2)),
                               max(1, int(wheel_w * 0.1)))
            front_w, front_h = width * 0.16, height * 0.32
            fx = cx + side * width * 0.47 - front_w / 2
            fy = bottom - height * 0.30 - front_h
            pygame.draw.rect(self.screen, (22, 22, 26), (fx, fy, front_w, front_h),
                             border_radius=int(front_w * 0.32))
        # Carroceria: laterais, traseira e bico.
        body_top = bottom - height * 0.52
        pygame.draw.polygon(self.screen, dark, [
            (cx - width * 0.46 + lean * 0.4, bottom - height * 0.10),
            (cx - width * 0.38 + lean, body_top),
            (cx + width * 0.38 + lean, body_top),
            (cx + width * 0.46 + lean * 0.4, bottom - height * 0.10)])
        pygame.draw.polygon(self.screen, color, [
            (cx - width * 0.40 + lean * 0.5, bottom - height * 0.16),
            (cx - width * 0.33 + lean, body_top + height * 0.05),
            (cx + width * 0.33 + lean, body_top + height * 0.05),
            (cx + width * 0.40 + lean * 0.5, bottom - height * 0.16)])
        pygame.draw.polygon(self.screen, light, [  # brilho central
            (cx - width * 0.13 + lean, body_top + height * 0.06),
            (cx + width * 0.13 + lean, body_top + height * 0.06),
            (cx + width * 0.17 + lean * 0.6, bottom - height * 0.17),
            (cx - width * 0.17 + lean * 0.6, bottom - height * 0.17)])
        for side in (-1, 1):  # escapamentos
            ex = cx + side * width * 0.17
            pygame.draw.circle(self.screen, (70, 72, 78),
                               (int(ex), int(bottom - height * 0.20)),
                               max(2, int(width * 0.045)))
            pygame.draw.circle(self.screen, (28, 28, 32),
                               (int(ex), int(bottom - height * 0.20)),
                               max(1, int(width * 0.026)))
        # Aerofólio traseiro sobre suportes.
        wing_y = bottom - height * 0.66
        for side in (-1, 1):
            pygame.draw.line(self.screen, dark,
                             (cx + side * width * 0.22 + lean * 0.7,
                              bottom - height * 0.42),
                             (cx + side * width * 0.26 + lean, wing_y),
                             max(2, int(width * 0.045)))
        pygame.draw.rect(self.screen, dark,
                         (cx - width * 0.44 + lean, wing_y - height * 0.075,
                          width * 0.88, height * 0.11),
                         border_radius=max(2, int(width * 0.03)))
        pygame.draw.rect(self.screen, color,
                         (cx - width * 0.44 + lean, wing_y - height * 0.075,
                          width * 0.88, height * 0.05),
                         border_radius=max(2, int(width * 0.03)))
        # Piloto: tronco, braços, volante e capacete.
        torso_w, torso_h = width * 0.34, height * 0.34
        torso_x = cx - torso_w / 2 + lean * 1.15
        torso_y = bottom - height * 0.86
        suit = _shade(color, 0.78)
        pygame.draw.rect(self.screen, (30, 30, 38),  # banco
                         (torso_x - width * 0.05, torso_y - height * 0.04,
                          torso_w + width * 0.1, torso_h + height * 0.16),
                         border_radius=int(width * 0.07))
        pygame.draw.rect(self.screen, suit, (torso_x, torso_y, torso_w, torso_h),
                         border_radius=int(width * 0.09))
        pygame.draw.rect(self.screen, light,
                         (cx - width * 0.045 + lean * 1.15, torso_y,
                          width * 0.09, torso_h))
        wheel_cx = cx + lean * 1.3 + tilt * width * 0.05
        wheel_cy = torso_y + torso_h * 0.52
        for side in (-1, 1):  # braços até o volante
            pygame.draw.line(
                self.screen, suit,
                (cx + side * torso_w * 0.48 + lean * 1.15,
                 torso_y + torso_h * 0.22),
                (wheel_cx + side * width * 0.13, wheel_cy),
                max(2, int(width * 0.075)))
            pygame.draw.circle(  # luvas
                self.screen, (245, 245, 245),
                (int(wheel_cx + side * width * 0.13), int(wheel_cy)),
                max(2, int(width * 0.045)))
        pygame.draw.ellipse(self.screen, (24, 24, 30),
                            (wheel_cx - width * 0.16, wheel_cy - height * 0.075,
                             width * 0.32, height * 0.15),
                            width=max(2, int(width * 0.035)))
        helmet_r = width * 0.185
        helmet_cx = cx + lean * 1.35
        helmet_cy = torso_y - helmet_r * 0.72
        pygame.draw.circle(self.screen, color,
                           (int(helmet_cx), int(helmet_cy)), int(helmet_r))
        pygame.draw.arc(self.screen, light,
                        (helmet_cx - helmet_r, helmet_cy - helmet_r,
                         helmet_r * 2, helmet_r * 2),
                        math.radians(35), math.radians(150),
                        max(2, int(width * 0.05)))  # faixa do capacete
        pygame.draw.rect(self.screen, (245, 245, 245),  # faixa central
                         (helmet_cx - width * 0.035, helmet_cy - helmet_r,
                          width * 0.07, helmet_r * 0.95))
        pygame.draw.rect(self.screen, (30, 42, 64),  # viseira (de costas, a nuca)
                         (helmet_cx - helmet_r * 0.72,
                          helmet_cy + helmet_r * 0.18,
                          helmet_r * 1.44, helmet_r * 0.34),
                         border_radius=int(helmet_r * 0.16))
        if shield:  # bolha do escudo
            bubble = pygame.Surface((int(width * 1.5), int(height * 1.55)),
                                    pygame.SRCALPHA)
            pygame.draw.ellipse(bubble, (90, 220, 255, 52), bubble.get_rect())
            pygame.draw.ellipse(bubble, (140, 235, 255, 190), bubble.get_rect(),
                                width=max(2, int(width * 0.025)))
            self.screen.blit(bubble, (cx - width * 0.75,
                                      bottom - height * 1.5))
        if name and width >= 36:  # nome acima do kart quando perto
            font = self._font(25 if width > 80 else 21)
            label = ("Você" if is_player else str(name))[:16]
            text = font.render(label, True, (255, 255, 255))
            rect = text.get_rect(midbottom=(cx, helmet_cy - helmet_r - 8))
            pill = rect.inflate(18, 8)
            surface = pygame.Surface(pill.size, pygame.SRCALPHA)
            pygame.draw.rect(surface, (8, 10, 26, 205), surface.get_rect(),
                             border_radius=pill.height // 2)
            pygame.draw.rect(surface, color + (255,), surface.get_rect(),
                             width=2, border_radius=pill.height // 2)
            self.screen.blit(surface, pill.topleft)
            self.screen.blit(text, rect)

    def _draw_item_icon_fallback(self, item, cx, cy, size):
        """Ícone do item (turbo/escudo/óleo) desenhado por formas."""
        name = item_name(item)
        if name in ("turbo", "cogumelo", "estrela"):
            pygame.draw.polygon(self.screen, (255, 205, 40), [
                (cx + size * 0.12, cy - size * 0.5),
                (cx - size * 0.34, cy + size * 0.08),
                (cx - size * 0.02, cy + size * 0.08),
                (cx - size * 0.14, cy + size * 0.5),
                (cx + size * 0.36, cy - size * 0.1),
                (cx + size * 0.03, cy - size * 0.1)])
        elif name == "escudo":
            pygame.draw.polygon(self.screen, (80, 200, 255), [
                (cx, cy - size * 0.5), (cx + size * 0.4, cy - size * 0.3),
                (cx + size * 0.34, cy + size * 0.22), (cx, cy + size * 0.52),
                (cx - size * 0.34, cy + size * 0.22),
                (cx - size * 0.4, cy - size * 0.3)])
            pygame.draw.polygon(self.screen, (200, 240, 255), [
                (cx, cy - size * 0.34), (cx + size * 0.24, cy - size * 0.2),
                (cx + size * 0.2, cy + size * 0.16), (cx, cy + size * 0.36),
                (cx - size * 0.2, cy + size * 0.16),
                (cx - size * 0.24, cy - size * 0.2)])
        elif name in ("óleo", "banana"):
            drop = [(cx, cy - size * 0.52), (cx + size * 0.3, cy + size * 0.05),
                    (cx + size * 0.34, cy + size * 0.3), (cx, cy + size * 0.5),
                    (cx - size * 0.34, cy + size * 0.3),
                    (cx - size * 0.3, cy + size * 0.05)]
            pygame.draw.polygon(self.screen, (150, 130, 255), drop)
            pygame.draw.polygon(self.screen, (245, 240, 255), drop,
                                width=max(2, int(size * 0.05)))
            pygame.draw.ellipse(self.screen, (230, 225, 255),
                                (cx - size * 0.17, cy - size * 0.02,
                                 size * 0.17, size * 0.32))
            pygame.draw.ellipse(self.screen, (90, 70, 190),
                                (cx + size * 0.05, cy + size * 0.16,
                                 size * 0.16, size * 0.2))
        else:
            self._text_center("?", cy - size * 0.42, self._font(int(size)),
                              (255, 220, 80), x=cx)

    def _draw_item_box_fallback(self, cx, cy, size):
        """Caixa de item flutuante com brilho e interrogação."""
        if size < 7:
            return
        bob = math.sin(time.monotonic() * 3.2 + cx * 0.05) * size * 0.08
        cy += bob
        glow = pygame.Surface((int(size * 2.1), int(size * 2.1)),
                              pygame.SRCALPHA)
        pygame.draw.circle(glow, (255, 215, 90, 70),
                           (int(size * 1.05), int(size * 1.05)),
                           int(size * 1.0))
        self.screen.blit(glow, (cx - size * 1.05, cy - size * 1.05))
        half = size / 2
        depth = size * 0.22
        pygame.draw.polygon(self.screen, (255, 170, 40), [  # topo
            (cx - half, cy - half), (cx - half + depth, cy - half - depth),
            (cx + half + depth, cy - half - depth), (cx + half, cy - half)])
        pygame.draw.polygon(self.screen, (225, 120, 30), [  # lado
            (cx + half, cy - half), (cx + half + depth, cy - half - depth),
            (cx + half + depth, cy + half - depth), (cx + half, cy + half)])
        pygame.draw.rect(self.screen, (255, 196, 55),
                         (cx - half, cy - half, size, size),
                         border_radius=max(2, int(size * 0.12)))
        pygame.draw.rect(self.screen, (160, 85, 15),
                         (cx - half, cy - half, size, size),
                         width=max(1, int(size * 0.06)),
                         border_radius=max(2, int(size * 0.12)))
        if size >= 20:
            self._text_center("?", cy - size * 0.42,
                              self._font(int(size * 0.95), bold=True),
                              (255, 255, 255), x=cx)

    # -- desenho: corrida pseudo-3D --------------------------------------------------
    _HORIZON = 268
    _DRAW_DISTANCE = 252.0
    _STRIP = 4.0

    def _project_factor(self, rel_distance):
        return 16.0 / (max(-6.0, rel_distance) + 16.0)

    def _road_strips(self, view):
        """Faixas da pista em perspectiva, curvando com a curva real.

        Cada faixa: distância relativa, y/centro/largura nas duas bordas.
        O centro acumula a curvatura dos segmentos à frente (a pista
        dobra para o lado da curva) e desloca contra a lateral do
        jogador (a câmera acompanha o kart).
        """
        track = view["track"]
        horizon = self._HORIZON
        strips = []
        slope = bend = 0.0
        z = -6.0
        while z < self._DRAW_DISTANCE:
            z_next = z + self._STRIP
            center_z = max(0.0, z + self._STRIP / 2)
            try:
                curve = float(track.curve_at(view["distance"] + center_z))
            except Exception:
                curve = 0.0
            slope += curve * self._STRIP * 0.02
            bend += slope * self._STRIP * math.sqrt(
                self._project_factor(center_z))
            points = []
            for zz, bb in ((z, bend), (z_next, bend + slope * self._STRIP
                            * math.sqrt(self._project_factor(z_next)))):
                factor = self._project_factor(zz)
                y = horizon + (WINDOW_SIZE[1] - horizon) * factor ** 0.92
                half = 470.0 * factor ** 0.78
                center = WINDOW_SIZE[0] / 2 + bb \
                    - view["lateral"] * half * 0.55
                points.append((y, center, half, factor))
            strips.append({
                "z": z, "z_next": z_next, "bend": bend,
                "y0": points[0][0], "center0": points[0][1],
                "half0": points[0][2], "factor0": points[0][3],
                "y1": points[1][0], "center1": points[1][1],
                "half1": points[1][2], "factor1": points[1][3],
                "world": view["distance"] + z,
            })
            z = z_next
        return strips

    def _project(self, strips, rel_distance, lateral):
        """(x, y, fator) de um ponto da pista a ``rel_distance`` metros."""
        strip = strips[0]
        for candidate in strips:
            if candidate["z"] <= rel_distance < candidate["z_next"]:
                strip = candidate
                break
            if rel_distance >= candidate["z_next"]:
                strip = candidate
        span = max(0.001, strip["z_next"] - strip["z"])
        ratio = max(0.0, min(1.0, (rel_distance - strip["z"]) / span))
        y = strip["y0"] + (strip["y1"] - strip["y0"]) * ratio
        center = strip["center0"] + (strip["center1"] - strip["center0"]) * ratio
        half = strip["half0"] + (strip["half1"] - strip["half0"]) * ratio
        factor = strip["factor0"] + (strip["factor1"] - strip["factor0"]) * ratio
        return center + lateral * half * 0.82, y, factor, half

    def _draw_race(self):
        view = self._race_view()
        if view is None:
            self._draw_background()
            self._text_center("Preparando a corrida...", 300, self.font_big,
                              (255, 255, 255))
            return
        theme = self._theme(view["track_index"])
        strips = self._road_strips(view)
        far_bend = strips[-1]["bend"] if strips else 0.0
        self._draw_sky(theme, horizon=self._HORIZON, parallax=far_bend,
                       scroll=view["distance"] * 0.01)
        track = view["track"]
        lap_length = track.lap_length or 1.0
        # Faixas do fundo para a frente: grama, terra, zebra, asfalto.
        for strip in reversed(strips):
            phase = int((strip["world"]) // 12) % 2
            grass = theme["grass"][phase]
            dirt = theme["dirt"][phase]
            pygame.draw.rect(self.screen, grass,
                             (0, strip["y1"], WINDOW_SIZE[0],
                              strip["y0"] - strip["y1"] + 1))
            rumble = theme.get("rumble",
                               ((228, 48, 48), (245, 245, 245)))[phase]
            asphalt = theme.get("asphalt",
                                ((86, 88, 96), (76, 78, 86)))[phase]
            for scale, color in ((1.24, dirt), (1.10, rumble),
                                 (1.0, asphalt)):
                pygame.draw.polygon(self.screen, color, [
                    (strip["center1"] - strip["half1"] * scale, strip["y1"]),
                    (strip["center1"] + strip["half1"] * scale, strip["y1"]),
                    (strip["center0"] + strip["half0"] * scale, strip["y0"]),
                    (strip["center0"] - strip["half0"] * scale, strip["y0"])])
            # Linhas de borda e faixas tracejadas centrais.
            for lateral, color, width_ratio in (
                    (-0.97, (245, 245, 245), 0.035),
                    (0.97, (245, 245, 245), 0.035)):
                pygame.draw.polygon(self.screen, color, [
                    (strip["center1"] + (lateral - width_ratio) * strip["half1"],
                     strip["y1"]),
                    (strip["center1"] + (lateral + width_ratio) * strip["half1"],
                     strip["y1"]),
                    (strip["center0"] + (lateral + width_ratio) * strip["half0"],
                     strip["y0"]),
                    (strip["center0"] + (lateral - width_ratio) * strip["half0"],
                     strip["y0"])])
            if int(strip["world"] // 8) % 2 == 0:
                for lateral in (-0.45, 0.0, 0.45):
                    w = 0.028
                    pygame.draw.polygon(self.screen, (250, 230, 120), [
                        (strip["center1"] + (lateral - w) * strip["half1"],
                         strip["y1"]),
                        (strip["center1"] + (lateral + w) * strip["half1"],
                         strip["y1"]),
                        (strip["center0"] + (lateral + w) * strip["half0"],
                         strip["y0"]),
                        (strip["center0"] + (lateral - w) * strip["half0"],
                         strip["y0"])])
            # Linha de largada/chegada quadriculada ao cruzar a volta.
            lap_before = int(strip["world"] // lap_length)
            lap_after = int((strip["world"] + self._STRIP) // lap_length)
            if lap_after > lap_before and strip["world"] > 1.0:
                squares = 10
                for i in range(squares):
                    left = -1.0 + 2.0 * i / squares
                    right = -1.0 + 2.0 * (i + 1) / squares
                    color = (20, 20, 24) if i % 2 == 0 else (245, 245, 245)
                    pygame.draw.polygon(self.screen, color, [
                        (strip["center1"] + left * strip["half1"], strip["y1"]),
                        (strip["center1"] + right * strip["half1"], strip["y1"]),
                        (strip["center0"] + right * strip["half0"], strip["y0"]),
                        (strip["center0"] + left * strip["half0"], strip["y0"])])
        # Objetos da pista, do mais longe para o mais perto.
        palette = _art_mod.COLORS if _art_mod is not None else {}
        oil_edge = palette.get("purple", (150, 130, 255))
        oil_body = palette.get("oil", (30, 26, 70))
        oil_shine = palette.get("cyan_light", (170, 160, 235))
        drawables = []
        # Enfeites de beira de pista a cada ~24 m, alternando os lados.
        first_scenery = int(view["distance"] // 24) * 24
        for offset in range(0, int(self._DRAW_DISTANCE) + 48, 24):
            world = first_scenery + offset
            rel = world - view["distance"]
            if rel < -4 or rel > self._DRAW_DISTANCE:
                continue
            variant = int(world // 24)
            side = 1 if variant % 2 else -1
            kind = theme["scenery"] if variant % 4 else \
                ("sign" if variant % 8 == 4 else "lamp")
            drawables.append((rel, "scenery",
                              (kind, side * (1.45 + (variant % 3) * 0.22),
                               variant)))
            drawables.append((rel + 12, "scenery",
                              (theme["scenery"], -side * 1.6, variant + 7)))
        # Caixas de item a cada 400 m (três, como nos kart games).
        first_box = (int(view["distance"] // 400) + 1) * 400.0
        for box_distance in (first_box, first_box + 400.0):
            rel = box_distance - view["distance"]
            if 0 < rel <= self._DRAW_DISTANCE:
                for lateral in (-0.55, 0.0, 0.55):
                    drawables.append((rel, "item_box", lateral))
        # Poças de óleo reais da corrida.
        for pool in view["pools"]:
            rel = pool["distance"] - view["distance"]
            if -4 < rel <= self._DRAW_DISTANCE:
                drawables.append((rel, "oil", pool["lateral"]))
        # Oponentes (perto demais, no máximo 4: sem parede de karts
        # tapando a pista na largada).
        near_karts = 0
        for opponent in sorted(
                view["opponents"],
                key=lambda o: abs(o["distance"] - view["distance"])):
            rel = opponent["distance"] - view["distance"]
            if -3 < rel <= self._DRAW_DISTANCE:
                if abs(rel) < 14.0:
                    near_karts += 1
                    if near_karts > 4:
                        continue
                drawables.append((rel, "kart", opponent))
        for rel, kind, data in sorted(drawables, key=lambda d: -d[0]):
            if kind == "scenery":
                item_kind, lateral, variant = data
                x, y, factor, _half = self._project(strips, rel, lateral)
                self._draw_scenery_item(item_kind, x, y,
                                        190.0 * factor ** 0.78, variant)
            elif kind == "item_box":
                x, y, factor, _half = self._project(strips, rel, data)
                size = 74.0 * factor ** 0.78
                self._draw_item_box(x, y - size * 0.75, size)
            elif kind == "oil":
                x, y, factor, half = self._project(strips, rel, data)
                w = half * 0.62
                h = max(3.0, w * 0.24)
                pygame.draw.ellipse(self.screen, oil_edge,
                                    (x - w / 2 - 3, y - h / 2 - 3,
                                     w + 6, h + 6))
                pygame.draw.ellipse(self.screen, oil_body,
                                    (x - w / 2, y - h / 2, w, h))
                pygame.draw.ellipse(self.screen, oil_shine,
                                    (x - w * 0.3, y - h * 0.32,
                                     w * 0.42, h * 0.4))
            elif kind == "kart":
                opponent = data
                x, y, factor, _half = self._project(
                    strips, rel, opponent["lateral"])
                width = 172.0 * factor ** 0.78
                color = KART_COLORS[opponent["color_index"] % len(KART_COLORS)]
                try:
                    opponent_tilt = float(
                        track.curve_at(opponent["distance"]))
                except Exception:
                    opponent_tilt = 0.0
                self._draw_kart(
                    x, y, width, color,
                    name=opponent["name"] if rel < 75 else None,
                    tilt=opponent_tilt, spin=opponent.get("spin", 0.0),
                    shield=opponent.get("shield", 0.0) > 0,
                    boost=opponent.get("boost", 0.0) > 0)
        # Kart do jogador, grande, embaixo no centro.
        speed_ratio = min(1.3, view["speed"] / MAX_SPEED) if MAX_SPEED else 0.0
        bounce = math.sin(time.monotonic() * 26.0) * 2.2 * speed_ratio \
            if abs(view["lateral"]) > 1.0 else \
            math.sin(time.monotonic() * 18.0) * 1.1 * speed_ratio
        player_x = WINDOW_SIZE[0] / 2 + view["lateral"] * 155.0
        if abs(view["lateral"]) > 1.0 and view["speed"] > 3.0:
            # Poeira/terra levantada: fora da pista se vê fora da pista.
            for index in range(10):
                rng = random.Random(index * 13 + int(time.monotonic() * 9))
                dx = rng.uniform(-95, 95)
                dy = rng.uniform(-6, 26)
                radius = rng.uniform(5, 15)
                pygame.draw.circle(
                    self.screen, theme["dirt"][index % 2],
                    (int(player_x + dx), int(WINDOW_SIZE[1] - 58 + dy)),
                    int(radius))
        boost = view.get("boost", 0.0) > 0
        player_bottom = WINDOW_SIZE[1] - (86 if boost else 42)
        self._draw_kart(player_x, player_bottom, 188, KART_COLORS[0],
                        name=None, is_player=True, tilt=self._steer_visual,
                        spin=view.get("spin", 0.0),
                        shield=view.get("shield", 0.0) > 0,
                        boost=boost, bounce=bounce)
        self._draw_hud(view)
        self._draw_race_banners(view)

    def _draw_hud(self, view):
        width = WINDOW_SIZE[0]
        total_laps = view["total_laps"]
        lap = min(view["lap"] or 1, total_laps)
        position = view["position"]
        total_karts = 1 + len(view["opponents"])
        kmh = int(round(view["speed"] * 3.6))
        bar = pygame.Surface((width, 96), pygame.SRCALPHA)
        bar.fill((8, 10, 28, 205))
        self.screen.blit(bar, (0, 0))
        pygame.draw.line(self.screen, (255, 210, 60), (0, 96), (width, 96), 3)
        # Posição e volta.
        self._draw_text(f"{position or '-'}º", 6, self.font_title,
                        (255, 220, 70), x=26)
        self._draw_text(f"de {total_karts}", 58, self.font_small,
                        (220, 225, 240), x=118)
        self._draw_text(f"Volta {lap}/{total_laps}", 16, self.font_medium,
                        (255, 255, 255), x=196)
        last_lap = lap >= total_laps and view["race_state"] == "racing"
        self._draw_text("ÚLTIMA VOLTA!" if last_lap else
                        str(view["track"].name)[:26],
                        54, self.font_tiny,
                        (255, 120, 90) if last_lap else (170, 200, 230), x=196)
        # Tempo no centro.
        minutes, seconds = divmod(int(view["time"]), 60)
        tenths = int((view["time"] - int(view["time"])) * 10)
        self._text_center(f"{minutes}:{seconds:02d}.{tenths}", 18,
                          self.font_big, (255, 255, 255))
        self._text_center("TEMPO", 72, self.font_tiny, (170, 200, 230))
        # Velocidade à direita, com barrinha.
        speed_text = f"{kmh}"
        surface = self.font_title.render(speed_text, True, (255, 255, 255))
        self.screen.blit(surface, (width - 205 - surface.get_width(), 2))
        self._draw_text("km/h", 52, self.font_small, (220, 225, 240),
                        x=width - 190)
        ratio = max(0.0, min(1.0, view["speed"] / (MAX_SPEED * 1.45)))
        pygame.draw.rect(self.screen, (45, 50, 70),
                         (width - 330, 76, 300, 12), border_radius=6)
        pygame.draw.rect(self.screen,
                         (80, 220, 110) if ratio < 0.75 else (255, 170, 50),
                         (width - 330, 76, int(300 * ratio), 12),
                         border_radius=6)
        # Barra de progresso da corrida (minimapa linear) com os karts.
        bar_x, bar_y, bar_w = 26, 108, width - 52
        self._panel((bar_x - 8, bar_y - 6, bar_w + 16, 34), alpha=175,
                    radius=14, border=None)
        pygame.draw.rect(self.screen, (45, 50, 70), (bar_x, bar_y, bar_w, 14),
                         border_radius=7)
        for lap_index in range(1, total_laps):  # marcas de volta
            x = bar_x + bar_w * lap_index / total_laps
            pygame.draw.line(self.screen, (200, 205, 220), (x, bar_y - 3),
                             (x, bar_y + 17), 2)
        pygame.draw.rect(self.screen, (245, 245, 245),
                         (bar_x + bar_w - 4, bar_y - 3, 4, 20))
        total_distance = max(1.0, view["total_distance"])
        for opponent in view["opponents"]:
            ratio = max(0.0, min(1.0, opponent["distance"] / total_distance))
            color = KART_COLORS[opponent["color_index"] % len(KART_COLORS)]
            pygame.draw.circle(self.screen, color,
                               (int(bar_x + bar_w * ratio), bar_y + 7), 7)
            pygame.draw.circle(self.screen, (15, 15, 22),
                               (int(bar_x + bar_w * ratio), bar_y + 7), 7, 2)
        ratio = max(0.0, min(1.0, view["distance"] / total_distance))
        px = int(bar_x + bar_w * ratio)
        pygame.draw.polygon(self.screen, (255, 220, 70), [
            (px, bar_y - 8), (px - 8, bar_y - 20), (px + 8, bar_y - 20)])
        pygame.draw.circle(self.screen, KART_COLORS[0], (px, bar_y + 7), 10)
        pygame.draw.circle(self.screen, (255, 255, 255), (px, bar_y + 7), 10, 3)
        # Classificação ao vivo (esquerda) e item (direita).
        standings = [(position or total_karts, "Você", 0, True)]
        for opponent in view["opponents"]:
            standings.append((opponent.get("position") or 99,
                              opponent["name"], opponent["color_index"],
                              False))
        standings.sort(key=lambda entry: entry[0])
        panel_h = 34 + 27 * min(len(standings), 8)
        self._panel((16, 152, 196, panel_h), alpha=175, radius=16, border=None)
        self._draw_text("CLASSIFICAÇÃO", 160, self.font_tiny,
                        (255, 220, 120), x=30)
        y = 186
        for pos, name, color_index, is_player in standings[:8]:
            color = KART_COLORS[color_index % len(KART_COLORS)]
            pygame.draw.circle(self.screen, color, (36, y + 11), 8)
            pygame.draw.circle(self.screen, (15, 15, 22), (36, y + 11), 8, 2)
            self._draw_text(f"{pos}º {name}"[:17], y, self.font_tiny,
                            (255, 235, 150) if is_player else (235, 238, 248),
                            x=52)
            y += 27
        self._panel((width - 152, 152, 136, 132), alpha=190, radius=18,
                    border=(255, 210, 60) if view.get("item") else None)
        self._text_center("ITEM", 160, self.font_tiny, (255, 220, 120),
                          x=width - 84)
        self._draw_item_icon(view.get("item"), width - 84, 216, 62)
        if view.get("item"):
            self._text_center(str(item_name(view["item"])).capitalize(), 248,
                              self.font_tiny, (255, 255, 255), x=width - 84)
        else:
            self._text_center("sem item", 248, self.font_tiny,
                              (170, 178, 198), x=width - 84)
        if view.get("shield", 0.0) > 0:
            self._text_center("ESCUDO ATIVO", 292, self.font_tiny,
                              (140, 235, 255), x=width - 84)
        elif view.get("boost", 0.0) > 0:
            self._text_center("TURBO!", 292, self.font_tiny,
                              (255, 190, 80), x=width - 84)

    def _draw_race_banners(self, view):
        """Contagem regressiva grande, VAI!, curva e fora da pista."""
        now = time.monotonic()
        width = WINDOW_SIZE[0]
        if view["race_state"] == "countdown":
            value = self._countdown_value
            if value is None and isinstance(view.get("countdown"),
                                            (int, float)):
                value = int(view["countdown"]) + 1
            if value:
                fraction = 0.0
                if isinstance(view.get("countdown"), (int, float)):
                    fraction = float(view["countdown"]) % 1.0
                size = int(230 - 70 * fraction)
                font = self._font(max(120, size))
                self._text_center(str(int(value)), 205, font, (255, 220, 70))
                self._text_center("PREPARE-SE!", 455, self.font_big,
                                  (255, 255, 255))
            return
        if now < self._go_flash_until:
            self._text_center("VAI!", 225, self._font(210), (90, 255, 130))
            return
        if abs(view["lateral"]) > 1.0 and int(now * 3) % 2 == 0:
            self._panel((width // 2 - 190, 152, 380, 54), alpha=215,
                        color=(120, 22, 22), radius=16, border=(255, 120, 90))
            self._text_center("FORA DA PISTA!", 162, self.font_medium,
                              (255, 255, 255))
        # Placa de curva à frente, do lado para onde a pista vira.
        try:
            curve = float(view["track"].curve_at(view["distance"] + 75.0))
        except Exception:
            curve = 0.0
        if abs(curve) >= 0.45 and view["race_state"] == "racing":
            direction = 1 if curve > 0 else -1
            cx = width // 2 + direction * 300
            cy = 205
            pygame.draw.polygon(self.screen, (250, 205, 45), [
                (cx, cy - 52), (cx + 52, cy), (cx, cy + 52), (cx - 52, cy)])
            pygame.draw.polygon(self.screen, (30, 30, 30), [
                (cx, cy - 52), (cx + 52, cy), (cx, cy + 52), (cx - 52, cy)],
                width=4)
            pygame.draw.polygon(self.screen, (25, 25, 25), [
                (cx - direction * 26, cy - 10), (cx + direction * 8, cy - 10),
                (cx + direction * 8, cy - 22), (cx + direction * 30, cy),
                (cx + direction * 8, cy + 22), (cx + direction * 8, cy + 10),
                (cx - direction * 26, cy + 10)])

    # -- desenho: telas de menu ------------------------------------------------------
    def _draw_background(self, scroll=None, theme_index=None):
        """Fundo gráfico das telas: céu, colinas, pista decorativa e karts."""
        if scroll is None:
            scroll = time.monotonic() * 14.0
        theme = self._theme(theme_index)
        horizon = 300
        self._draw_sky(theme, horizon=horizon,
                       parallax=math.sin(time.monotonic() * 0.24) * 60,
                       scroll=scroll * 0.02)
        # Pista decorativa em perspectiva, com faixas rolando.
        width, height = WINDOW_SIZE
        bend = math.sin(time.monotonic() * 0.24) * 130
        strips = []
        z = -6.0
        while z < 252:
            factor = self._project_factor(z)
            y = horizon + (height - horizon) * factor ** 0.92
            half = 470.0 * factor ** 0.78
            center = width / 2 + bend * (1.0 - min(1.0, factor)) ** 1.6
            strips.append((z, y, center, half))
            z += 6.0
        for i in range(len(strips) - 2, -1, -1):
            z0, y0, center0, half0 = strips[i]
            _z1, y1, center1, half1 = strips[i + 1]
            phase = int((scroll + z0) // 12) % 2
            if _art_mod is None:
                # Sem art.py, a grama das faixas cobre o chão; com ele,
                # as faixas de grama/areia do fundo oficial aparecem.
                pygame.draw.rect(self.screen, theme["grass"][phase],
                                 (0, y1, width, y0 - y1 + 1))
            rumble = theme.get("rumble",
                               ((228, 48, 48), (245, 245, 245)))[phase]
            asphalt = theme.get("asphalt",
                                ((84, 86, 94), (74, 76, 84)))[phase]
            for scale, color in ((1.22, theme["dirt"][phase]),
                                 (1.10, rumble), (1.0, asphalt)):
                pygame.draw.polygon(self.screen, color, [
                    (center1 - half1 * scale, y1), (center1 + half1 * scale, y1),
                    (center0 + half0 * scale, y0), (center0 - half0 * scale, y0)])
            if int((scroll + z0) // 8) % 2 == 0:
                pygame.draw.polygon(self.screen, (250, 230, 120), [
                    (center1 - half1 * 0.03, y1), (center1 + half1 * 0.03, y1),
                    (center0 + half0 * 0.03, y0), (center0 - half0 * 0.03, y0)])
        # Enfeites e karts decorativos nas laterais.
        for variant, (rel, lateral) in enumerate(
                ((26, -1.7), (58, 1.75), (105, -1.8), (150, 1.85))):
            factor = self._project_factor(rel)
            y = horizon + (height - horizon) * factor ** 0.92
            half = 470.0 * factor ** 0.78
            center = width / 2 + bend * (1.0 - min(1.0, factor)) ** 1.6
            self._draw_scenery_item(theme["scenery"],
                                    center + lateral * half * 0.82, y,
                                    190.0 * factor ** 0.78, variant + 2)
        for rel, lateral, color_index in ((34, -0.62, 1), (64, 0.55, 4),
                                          (118, -0.3, 3)):
            factor = self._project_factor(rel)
            y = horizon + (height - horizon) * factor ** 0.92
            half = 470.0 * factor ** 0.78
            center = width / 2 + bend * (1.0 - min(1.0, factor)) ** 1.6
            self._draw_kart(center + lateral * half * 0.82, y,
                            172.0 * factor ** 0.78,
                            KART_COLORS[color_index % len(KART_COLORS)])
        self._checkered_banner()

    def _draw_title(self, subtitle=None):
        self._text_center(GAME_NAME.upper(), 34, self.font_title,
                          (255, 220, 70))
        if subtitle:
            surface = self.font_medium.render(str(subtitle), True,
                                              (255, 255, 255))
            rect = surface.get_rect(midtop=(WINDOW_SIZE[0] // 2, 118))
            pill = rect.inflate(44, 16)
            bg = pygame.Surface(pill.size, pygame.SRCALPHA)
            pygame.draw.rect(bg, (8, 10, 28, 215), bg.get_rect(),
                             border_radius=pill.height // 2)
            pygame.draw.rect(bg, (255, 210, 60, 255), bg.get_rect(),
                             width=2, border_radius=pill.height // 2)
            self.screen.blit(bg, pill.topleft)
            self.screen.blit(surface, rect)

    def _draw_hint(self, text, y=None):
        """Dica de rodapé sempre legível (pílula escura atrás)."""
        if y is None:
            y = WINDOW_SIZE[1] - 66
        font = self.font_small
        size = 32
        while font.size(str(text))[0] > 940 and size > 19:
            size -= 2
            font = self._font(size, bold=False)
        surface = font.render(str(text), True, (255, 255, 255))
        rect = surface.get_rect(midtop=(WINDOW_SIZE[0] // 2, y))
        pill = rect.inflate(40, 14)
        bg = pygame.Surface(pill.size, pygame.SRCALPHA)
        pygame.draw.rect(bg, (8, 10, 28, 210), bg.get_rect(),
                         border_radius=pill.height // 2)
        self.screen.blit(bg, pill.topleft)
        self.screen.blit(surface, rect)

    def _draw_accessibility_badge(self):
        enabled = self.accessibility_enabled
        label = ("Acessibilidade: LIGADA" if enabled is True else
                 "Acessibilidade: DESLIGADA" if enabled is False else
                 "Acessibilidade: a definir")
        color = (90, 255, 150) if enabled is True else (255, 170, 110)
        if not self._speech_available():
            label += " (sem voz!)"
            color = (255, 170, 110)
        surface = self.font_tiny.render(label, True, color)
        rect = surface.get_rect(topright=(WINDOW_SIZE[0] - 22, 36))
        pill = rect.inflate(34, 14)
        bg = pygame.Surface(pill.size, pygame.SRCALPHA)
        pygame.draw.rect(bg, (8, 10, 28, 205), bg.get_rect(),
                         border_radius=pill.height // 2)
        pygame.draw.rect(bg, color + (255,), bg.get_rect(), width=2,
                         border_radius=pill.height // 2)
        self.screen.blit(bg, pill.topleft)
        # Alto-falante desenhado.
        sx, sy = pill.x + 10, pill.centery
        pygame.draw.polygon(self.screen, color, [
            (sx, sy - 4), (sx + 6, sy - 4), (sx + 13, sy - 10),
            (sx + 13, sy + 10), (sx + 6, sy + 4), (sx, sy + 4)])
        if enabled is True:
            for radius in (7, 12):
                pygame.draw.arc(self.screen, color,
                                (sx + 10, sy - radius, radius * 1.4, radius * 2),
                                math.radians(-55), math.radians(55), 3)
        else:
            pygame.draw.line(self.screen, (255, 90, 90),
                             (sx + 16, sy - 9), (sx + 28, sy + 9), 4)
            pygame.draw.line(self.screen, (255, 90, 90),
                             (sx + 28, sy - 9), (sx + 16, sy + 9), 4)
        self.screen.blit(surface, rect.move(14, 0))

    def _draw_notice(self):
        if self._notice_text and time.monotonic() < self._notice_until:
            lines = self._wrap_lines(self._notice_text, self.font_small, 820)
            height = 24 + 36 * len(lines)
            self._panel((72, WINDOW_SIZE[1] - height - 58, 880, height),
                        alpha=228, color=(110, 26, 26), radius=16,
                        border=(255, 130, 100))
            y = WINDOW_SIZE[1] - height - 44
            for line in lines:
                self._text_center(line, y, self.font_small, (255, 240, 235))
                y += 36

    def _draw_menu_items(self, menu, panel_rect, row_height=None):
        """Itens do menu dentro do painel, com destaque visual do foco."""
        items = self._menu_items(menu)
        if not items:
            return
        current = getattr(menu, "current", None)
        x, y, w, h = panel_rect
        if row_height is None:
            row_height = max(40, min(62, (h - 24) // max(1, len(items))))
        item_y = y + 14
        for item_index, item in enumerate(items):
            self._click_rects.append(
                ((x + 18, item_y, w - 36, row_height - 8),
                 ("menu_item", item_index)))
            selected = item is current
            if selected:
                pygame.draw.rect(self.screen, (255, 196, 45),
                                 (x + 18, item_y, w - 36, row_height - 8),
                                 border_radius=16)
                pygame.draw.rect(self.screen, (255, 235, 170),
                                 (x + 18, item_y, w - 36, (row_height - 8) // 2),
                                 border_radius=16)
                # Bandeirinha quadriculada no item focado.
                for row in range(2):
                    for col in range(2):
                        color = (20, 20, 24) if (row + col) % 2 == 0 else \
                            (250, 250, 250)
                        pygame.draw.rect(
                            self.screen, color,
                            (x + 34 + col * 13,
                             item_y + (row_height - 8) // 2 - 13 + row * 13,
                             13, 13))
                pygame.draw.polygon(self.screen, (30, 30, 40), [
                    (x + 72, item_y + (row_height - 8) // 2 - 11),
                    (x + 72, item_y + (row_height - 8) // 2 + 11),
                    (x + 90, item_y + (row_height - 8) // 2)])
            font = self.font_medium if row_height >= 52 else self.font_small
            label = str(getattr(item, "label", ""))
            size = 36 if row_height >= 52 else 32
            while font.size(label)[0] > w - 150 and size > 19:
                size -= 2
                font = self._font(size)
            self._draw_text(label, item_y + (row_height - 8) // 2
                            - font.get_height() // 2 + 2,
                            font,
                            (24, 24, 36) if selected else (242, 245, 252),
                            x=x + 104)
            item_y += row_height

    def _draw_menu_screen(self):
        # Na escolha de pista, o fundo já é o tema da pista destacada.
        theme_index = self._menu_index() if self.state == ST_TRACK \
            else self.selected_track_index
        self._draw_background(theme_index=theme_index)
        menu = self.menu
        title = getattr(menu, "title", "") if menu else ""
        if self.state == ST_MAIN and self._draw_logo(
                (222, 6, 580, 158), subtitle=True):
            pass  # logo oficial no menu principal (nome também falado)
        else:
            self._draw_title(title if self.state != ST_MAIN else
                             "Corrida de kart para todos")
        self._draw_accessibility_badge()
        items = self._menu_items(menu) if menu else []
        current = getattr(menu, "current", None) if menu else None
        description = getattr(current, "description", "") if current else ""
        desc_lines = self._wrap_lines(str(description), self.font_tiny,
                                      650) if description else []
        desc_h = 20 + 26 * len(desc_lines) if desc_lines else 0
        panel_h = max(300, min(430, 44 + 60 * len(items)))
        if desc_h:
            # Encolhe o painel (linhas mais baixas) para a descrição
            # caber abaixo dele sem cobrir o último item (Configurações).
            panel_h = max(24 + 34 * len(items),
                          min(panel_h, 640 - 12 - desc_h - 168))
        panel = (212, 168, 600, panel_h)
        self._panel(panel, alpha=212)
        if menu is not None:
            self._draw_menu_items(menu, panel)
            if desc_lines:
                lines = desc_lines
                desc_y = panel[1] + panel_h + 12
                self._panel((162, desc_y, 700, desc_h), alpha=205,
                            radius=16, border=None)
                y = desc_y + 10
                for line in lines:
                    self._text_center(line, y, self.font_tiny,
                                      (238, 242, 252), shadow=False)
                    y += 26
        hint = ("Setas/W-S ou mouse navegam • Enter confirma • Escape "
                "volta • F3 repete a fala • F4 cala"
                if self.state != ST_SETTINGS else
                "Setas navegam • Esquerda/Direita ajustam • Escape salva "
                "e volta • F3 repete a fala • F4 cala")
        self._draw_hint(hint)
        self._draw_notice()

    def _draw_accessibility_screen(self):
        self._draw_background()
        if not self._draw_logo((262, 4, 500, 154), subtitle=True):
            self._draw_title("Bem-vindo!")
        panel = (112, 164, 800, 392)
        self._panel(panel, alpha=222)
        question = ("Você quer ativar as opções de acessibilidade, com "
                    "leitor de tela, voz e áudio posicional?")
        y = 188
        for line in self._wrap_lines(question, self.font_medium, 720):
            self._text_center(line, y, self.font_medium, (255, 255, 255))
            y += 44
        items = self._menu_items(self.menu)
        current = getattr(self.menu, "current", None)
        card_y = y + 18
        for index, item in enumerate(items[:2]):
            selected = item is current
            card_x = 162 + index * 372
            card = (card_x, card_y, 348, 168)
            self._click_rects.append(
                (card, ("accessibility",
                        getattr(item, "action", "") == "accessibility_on")))
            enabled = getattr(item, "action", "") == "accessibility_on"
            pygame.draw.rect(
                self.screen,
                (255, 196, 45) if selected else (32, 40, 74),
                card, border_radius=22)
            pygame.draw.rect(
                self.screen,
                (255, 255, 255) if selected else (120, 135, 180),
                card, width=4 if selected else 2, border_radius=22)
            # Ícone: alto-falante com ondas (sim) ou cortado (não).
            cx, cy = card_x + 174, card_y + 52
            icon = (30, 90, 40) if enabled else (150, 160, 185)
            if selected and not enabled:
                icon = (120, 60, 30)
            pygame.draw.polygon(self.screen, icon, [
                (cx - 34, cy - 12), (cx - 16, cy - 12), (cx + 6, cy - 30),
                (cx + 6, cy + 30), (cx - 16, cy + 12), (cx - 34, cy + 12)])
            if enabled:
                for radius in (20, 32):
                    pygame.draw.arc(self.screen, icon,
                                    (cx + 2, cy - radius, radius * 1.35,
                                     radius * 2),
                                    math.radians(-55), math.radians(55), 6)
            else:
                pygame.draw.line(self.screen, (225, 60, 60),
                                 (cx + 16, cy - 26), (cx + 48, cy + 26), 9)
                pygame.draw.line(self.screen, (225, 60, 60),
                                 (cx + 48, cy - 26), (cx + 16, cy + 26), 9)
            label = "SIM" if enabled else "NÃO"
            self._text_center(label, card_y + 92, self.font_big,
                              (24, 24, 36) if selected else (245, 248, 255),
                              x=cx, shadow=not selected)
            detail = "leitor de tela + voz + áudio 3D" if enabled else \
                "só gráficos e sons do jogo"
            self._text_center(detail, card_y + 138, self.font_tiny,
                              (60, 55, 40) if selected else (190, 200, 225),
                              x=cx, shadow=False)
        if not self._speech_available():
            # Sem backend nenhum a primeira tela fica silenciosa: o
            # aviso precisa estar escrito, bem visível, dentro do painel.
            warning = ("Atenção: nenhum leitor de tela ou voz foi "
                       "encontrado neste computador — o jogo está sem "
                       "fala. Ative o NVDA (Windows) ou o Orca (Linux), "
                       "ou instale uma voz do sistema, e abra o jogo "
                       "de novo.")
            warn_font = self._font(23, bold=False)
            warn_lines = self._wrap_lines(warning, warn_font, 700)
            warn_h = 18 + len(warn_lines) * warn_font.get_linesize()
            warn_y = min(card_y + 180, panel[1] + panel[3] - warn_h - 10)
            self._panel((142, warn_y, 740, warn_h), alpha=235,
                        color=(110, 26, 26), radius=16,
                        border=(255, 130, 100))
            line_y = warn_y + 9
            for line in warn_lines:
                self._text_center(line, line_y, warn_font,
                                  (255, 240, 235), shadow=False)
                line_y += warn_font.get_linesize()
        self._draw_hint(
            "Setas + Enter, clique, ou aperte S para sim e N para não.",
            y=panel[1] + panel[3] + 14)
        self._draw_hint(
            "A escolha fica salva (Configurações/F2). "
            "F3 repete a fala, F4 cala.",
            y=panel[1] + panel[3] + 58)

    def _draw_tutorial_screen(self):
        self._draw_background()
        pages = list(TUTORIAL_PAGES) or _FB_TUTORIAL_PAGES
        page = max(0, min(len(pages) - 1, self.tutorial_page))
        self._draw_title(f"Tutorial — página {page + 1} de {len(pages)}")
        self._draw_accessibility_badge()
        panel = (72, 168, 880, 404)
        self._panel(panel, alpha=218)
        # Fonte que cabe: nenhuma página é truncada (a pág. 2 é longa).
        text = self._tutorial_page_text(page)
        font = self.font_small
        lines = self._wrap_lines(text, font, 812)
        for size in (32, 29, 26, 23, 21, 19):
            font = self._font(size, bold=False)
            lines = self._wrap_lines(text, font, 812)
            if len(lines) * font.get_linesize() <= 356:
                break
        y = 192
        for line in lines:
            self._draw_text(line, y, font, (242, 246, 255), x=106)
            y += font.get_linesize()
        for index in range(len(pages)):
            cx = WINDOW_SIZE[0] // 2 + (index - (len(pages) - 1) / 2) * 30
            pygame.draw.circle(self.screen,
                               (255, 210, 70) if index == page else
                               (120, 135, 175),
                               (int(cx), 600), 9 if index == page else 6)
        self._click_rects.append(((0, 168, 300, 404), ("tutorial", -1)))
        self._click_rects.append(((724, 168, 300, 404), ("tutorial", 1)))
        self._draw_hint("Direita/clique avança • Esquerda volta • Escape sai")

    def _draw_lobby_screen(self):
        track_index = self._lobby_track_index
        self._draw_background(theme_index=track_index)
        self._draw_title("Sala online")
        self._draw_accessibility_badge()
        code = str(getattr(self.net, "room_code", None)
                   or self._lobby_announced_code or "....")
        panel = (132, 158, 760, 452)
        self._panel(panel, alpha=218)
        self._text_center("CÓDIGO DA SALA", 172, self.font_small,
                          (255, 220, 120))
        box_w, gap = 80, 16
        start_x = WINDOW_SIZE[0] // 2 - (box_w * 4 + gap * 3) // 2
        for index, char in enumerate(code.upper()[:4].ljust(4, "•")):
            x = start_x + index * (box_w + gap)
            pygame.draw.rect(self.screen, (245, 248, 255),
                             (x, 204, box_w, 88), border_radius=16)
            pygame.draw.rect(self.screen, (255, 196, 45),
                             (x, 204, box_w, 88), width=4, border_radius=16)
            self._text_center(char, 218, self.font_title, (24, 28, 48),
                              x=x + box_w // 2, shadow=False)
        track_text = self._lobby_track_laps_text().strip()
        if track_text:
            self._text_center(track_text, 302, self.font_medium,
                              (255, 235, 170))
        entries = list(self._lobby_state.values())
        names = self._room_players() or self._lobby_players
        ready_count = sum(1 for e in entries
                          if e.get("ready") or e.get("is_host"))
        self._text_center(
            f"Jogadores na sala ({len(names)}/8)"
            + (f" — {ready_count} pronto{'s' if ready_count != 1 else ''}"
               if entries else ""),
            340, self.font_medium, (255, 255, 255))
        my_id = str(getattr(self.net, "player_id", "")) if self.net else ""
        # Todos os 8, em duas colunas de 4, com anfitrião/pronto/você.
        for index in range(8):
            column, row = divmod(index, 4)
            x = 196 + column * 356
            y = 384 + row * 48
            if index < len(entries):
                entry = entries[index]
                color = KART_COLORS[(index + 1) % len(KART_COLORS)]
                if _art_mod is not None:
                    self._draw_kart(x + 4, y + 38, 34, color)
                else:
                    pygame.draw.circle(self.screen, color, (x, y + 14), 11)
                    pygame.draw.circle(self.screen, (15, 15, 22),
                                       (x, y + 14), 11, 2)
                marks = []
                if entry.get("is_host"):
                    marks.append("anfitrião")
                if entry["id"] == my_id:
                    marks.append("você")
                label = entry["display"]
                if marks:
                    label += f" ({', '.join(marks)})"
                font = self.font_small
                size = 32
                while font.size(label)[0] > 214 and size > 19:
                    size -= 2
                    font = self._font(size, bold=False)
                self._draw_text(label, y, font,
                                (255, 235, 150) if entry["id"] == my_id
                                else (242, 246, 255), x=x + 30)
                ready = entry.get("ready") or entry.get("is_host")
                badge = "PRONTO" if ready else "aguardando"
                badge_color = (90, 230, 130) if ready else (170, 178, 198)
                surface = self.font_tiny.render(badge, True, badge_color)
                self.screen.blit(
                    surface,
                    (min(x + 252, 880 - surface.get_width()), y + 4))
            elif index < len(names):
                self._draw_text(names[index], y, self.font_small,
                                (242, 246, 255), x=x + 24)
            else:
                pygame.draw.circle(self.screen, (70, 78, 100),
                                   (x, y + 14), 11, 2)
                self._draw_text("vaga livre", y, self.font_small,
                                (130, 140, 165), x=x + 24)
        if not self._lobby_confirmed:
            self._text_center("Aguardando o servidor confirmar...",
                              578, self.font_small, (255, 220, 150))
        if self._is_host():
            hint = "Enter/clique: começar a corrida • Tab: sala • Escape: sair"
        elif self._my_ready:
            hint = "Você está pronto! Enter desmarca • Tab: sala • Escape: sair"
        else:
            hint = "Enter/clique: estou pronto • Tab: sala • Escape: sair"
        self._click_rects.append(
            ((212, WINDOW_SIZE[1] - 80, 600, 52), ("lobby_confirm",)))
        self._draw_hint(hint)
        self._draw_notice()

    def _draw_code_screen(self, title, value, hint):
        self._draw_background()
        self._draw_title(title)
        self._draw_accessibility_badge()
        panel = (212, 206, 600, 300)
        self._panel(panel, alpha=218)
        if self.state == ST_JOIN_CODE:
            box_w, gap = 92, 18
            start_x = WINDOW_SIZE[0] // 2 - (box_w * 4 + gap * 3) // 2
            for index in range(4):
                x = start_x + index * (box_w + gap)
                filled = index < len(value)
                pygame.draw.rect(self.screen,
                                 (245, 248, 255) if filled else (34, 42, 76),
                                 (x, 268, box_w, 104), border_radius=16)
                pygame.draw.rect(self.screen,
                                 (255, 196, 45) if index == len(value) else
                                 (120, 135, 180),
                                 (x, 268, box_w, 104), width=4,
                                 border_radius=16)
                if filled:
                    self._text_center(value[index], 286, self.font_title,
                                      (24, 28, 48), x=x + box_w // 2,
                                      shadow=False)
        else:
            pygame.draw.rect(self.screen, (245, 248, 255),
                             (262, 292, 500, 76), border_radius=14)
            pygame.draw.rect(self.screen, (255, 196, 45),
                             (262, 292, 500, 76), width=4, border_radius=14)
            cursor = "_" if int(time.monotonic() * 2) % 2 == 0 else " "
            self._text_center(f"{value}{cursor}"[:34], 308, self.font,
                              (24, 28, 48), shadow=False)
        self._draw_hint(hint)
        self._draw_notice()

    def _draw_result_screen(self):
        self._draw_background()
        position = self._result_position
        if position == 1:
            headline = "VITÓRIA!"
        elif position is not None and position <= 3:
            headline = f"{position}º LUGAR — PÓDIO!"
        elif position is not None:
            headline = f"Você terminou em {position}º"
        else:
            headline = "Fim da corrida!"
        self._draw_title(headline)
        if position is not None and position <= 3:
            now = time.monotonic()
            for index in range(90):
                rng = random.Random(index * 37 + 11)
                x = (rng.uniform(0, WINDOW_SIZE[0])
                     + math.sin(now * 2 + index) * 18) % WINDOW_SIZE[0]
                y = (rng.uniform(0, WINDOW_SIZE[1]) + now * rng.uniform(45, 110)) \
                    % WINDOW_SIZE[1]
                confetti = KART_COLORS[index % len(KART_COLORS)]
                pygame.draw.rect(self.screen, confetti, (x, y, 9, 15))
            # Troféu ao lado do painel, sem cobrir a classificação.
            cx, cy = 128, 300
            pygame.draw.polygon(self.screen, (255, 205, 55), [
                (cx - 44, cy - 50), (cx + 44, cy - 50), (cx + 32, cy + 6),
                (cx - 32, cy + 6)])
            for side in (-1, 1):
                pygame.draw.arc(self.screen, (255, 205, 55),
                                (cx + side * 44 - 22, cy - 44, 44, 44),
                                math.radians(-80 if side > 0 else 100),
                                math.radians(80 if side > 0 else 260), 8)
            pygame.draw.rect(self.screen, (230, 175, 40),
                             (cx - 10, cy + 6, 20, 30))
            pygame.draw.rect(self.screen, (160, 110, 35),
                             (cx - 38, cy + 36, 76, 16), border_radius=5)
            self._text_center("1" if position == 1 else str(position),
                              cy - 44, self.font_big, (140, 95, 15),
                              x=cx, shadow=False)
        # Classificação inteira: 8 karts + seu tempo, nada cortado.
        lines = self._result_lines
        panel_h = 70 + 32 * max(1, len(lines))
        panel = (212, 158, 600, panel_h)
        self._panel(panel, alpha=222)
        self._checkered_strip((228, 166, 568, 14), rows=2)
        self._text_center("RESULTADO", 186, self.font_small,
                          (255, 220, 120))
        y = 214
        for line in lines:
            is_player = "(você)" in line or line.startswith("Você") \
                or line.startswith("Seu tempo")
            font = self.font_small
            size = 32
            while font.size(line)[0] > 540 and size > 19:
                size -= 2
                font = self._font(size, bold=False)
            self._text_center(line, y, font,
                              (255, 235, 150) if is_player else
                              (242, 246, 255))
            y += 32
        if self.menu is not None:
            menu_y = 158 + panel_h + 14
            items = self._menu_items(self.menu)
            row_height = 40 if len(items) > 3 else 44
            menu_panel = (212, menu_y, 600,
                          24 + row_height * max(1, len(items)))
            self._panel(menu_panel, alpha=222)
            self._draw_menu_items(self.menu, menu_panel,
                                  row_height=row_height)
        # Kart do jogador em destaque (turbo na vitória, escudo no
        # pódio); a posição final já foi falada por voz.
        self._draw_kart(918, 566, 150, KART_COLORS[0], is_player=True,
                        boost=(position == 1),
                        shield=(position is not None
                                and 1 < position <= 3))

    def _draw_menu_overlay(self):
        overlay = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        overlay.fill((5, 8, 24, 178))
        self.screen.blit(overlay, (0, 0))
        self._text_center("PAUSA", 92, self.font_title, (255, 220, 70))
        panel = (262, 196, 500, 300)
        self._panel(panel, alpha=228)
        self._checkered_strip((262, 196, 500, 14), rows=2)
        if self.menu is not None:
            self._draw_menu_items(self.menu, panel)
            current = getattr(self.menu, "current", None)
            if current is not None and getattr(current, "description", ""):
                lines = self._wrap_lines(str(current.description),
                                         self.font_small, 760)
                y = 516
                for line in lines:
                    self._text_center(line, y, self.font_small,
                                      (238, 242, 252))
                    y += 36
        self._draw_hint("Setas/mouse navegam • Enter confirma • Escape continua")

    # -- desenho: despacho por tela ----------------------------------------------------
    def _draw(self):
        self._click_rects = []
        if self.state == ST_ACCESSIBILITY:
            self._draw_accessibility_screen()
        elif self.state in (ST_RACE, ST_ONLINE_RACE):
            self._draw_race()
        elif self.state == ST_PAUSE:
            self._draw_race()
            self._draw_menu_overlay()
        elif self.state in (ST_FINISHED, ST_ONLINE_FINISHED):
            self._draw_result_screen()
        elif self.state == ST_TUTORIAL:
            self._draw_tutorial_screen()
        elif self.state == ST_LOBBY:
            self._draw_lobby_screen()
        elif self.state == ST_JOIN_CODE:
            self._draw_code_screen(
                "Entrar em sala", self.join_code,
                "Digite as 4 letras • Backspace apaga • Enter entra • "
                "Escape volta")
        elif self.state == ST_SETTINGS_TEXT:
            self._draw_code_screen(
                f"Digite {getattr(self, '_edit_label', 'o valor')}",
                getattr(self, "_edit_value", ""),
                "Backspace apaga • Enter confirma • Escape cancela")
        else:
            self._draw_menu_screen()
        if self.state not in (ST_RACE, ST_ONLINE_RACE, ST_PAUSE):
            self._checkered_banner(y=WINDOW_SIZE[1] - 26)


def run(smoke=False):
    """Ponto de entrada do jogo. Retorna código de saída."""
    if pygame is None:
        print("O pygame não está instalado. Instale com:\n"
              "    pip install pygame\n"
              "e rode o Eternal Cart de novo.")
        return 2
    game = Game(smoke=smoke)
    return game.run()


if __name__ == "__main__":
    raise SystemExit(run())
