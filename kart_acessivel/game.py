"""Eternal Cart — corrida de kart para videntes e para pessoas cegas.

Para quem enxerga, é um jogo gráfico de verdade, desenhado só com
formas e cores do pygame (sem nenhum asset externo): corrida 3D de
verdade (geometria, câmera perspectiva atrás do kart, iluminação e
névoa; ver render3d.py), com o desenho pseudo-3D antigo de reserva
se o 3D estiver desligado nas Configurações ou falhar. Céu, cenário,
pista que curva de verdade, zebras,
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

import gc
import hashlib
import inspect
import json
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
_vehicles_mod = _import_sibling("vehicles")
_net_mod = _import_sibling("net_client")
_art_mod = _import_sibling("art")
#: Módulo de arte do designer (ou ``None``: desenho interno de reserva).
art = _art_mod
#: Renderizador 3D real (ou ``None``/falha: desenho pseudo-3D antigo).
#: Nunca é caminho de acessibilidade: se ele faltar ou quebrar, a
#: corrida continua igual por áudio, menus e HUD.
_render3d_mod = _import_sibling("render3d")

MAX_SPEED = getattr(_race_mod, "MAX_SPEED", 42.0) if _race_mod else 42.0


def _normalize_vehicle(value):
    fn = getattr(_vehicles_mod, "normalize_vehicle", None)
    if callable(fn):
        try:
            return fn(value)
        except Exception:
            pass
    return "moto" if str(value or "").strip().lower() in (
        "moto", "motocicleta", "bike", "motorcycle") else "carro"


def _vehicle_spec(value):
    fn = getattr(_vehicles_mod, "get_vehicle", None)
    if callable(fn):
        try:
            return fn(value)
        except Exception:
            pass
    return None


def _vehicle_label(value):
    spec = _vehicle_spec(value)
    if spec is not None:
        return str(getattr(spec, "label", "") or _normalize_vehicle(value))
    return ("Moto Vento Falcão" if _normalize_vehicle(value) == "moto"
            else "Carro Lume Kart S")


def _vehicle_top_speed(value):
    spec = _vehicle_spec(value)
    top = getattr(spec, "max_speed", None)
    if isinstance(top, (int, float)) and top > 0:
        return float(top)
    return 45.1 if _normalize_vehicle(value) == "moto" else MAX_SPEED


def _vehicle_turbo_factor(value):
    spec = _vehicle_spec(value)
    factor = getattr(spec, "turbo_factor", None)
    if isinstance(factor, (int, float)) and factor > 1.0:
        return float(factor)
    return 1.22 if _normalize_vehicle(value) == "moto" else 1.35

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
    def __init__(self, name, distance=0.0, lateral=0.0, vehicle="carro"):
        self.name = name
        self.vehicle = _normalize_vehicle(vehicle)
        self.distance = distance
        self.lateral = lateral
        self.speed = 0.0
        self.item = None
        self.finished = False


class _FbRace:
    """Corrida simples de reserva, seguindo a mesma interface de race.Race."""

    def __init__(self, track, difficulty="normal", laps=3, num_opponents=7,
                 seed=None, vehicle="carro", opponent_vehicles=None):
        self.track = track
        self.difficulty = difficulty
        self.laps = laps
        self.vehicle = _normalize_vehicle(vehicle)
        self.rng = random.Random(seed)
        self.player = _FbKart("Você", vehicle=self.vehicle)
        names = ["Luna", "Theo", "Maya", "Ravi", "Iris", "Caio", "Nina", "Enzo"]
        opp_vehicles = list(opponent_vehicles or [])
        self.opponents = [
            _FbKart(names[i % len(names)], distance=-4.0 * (i + 1),
                    lateral=self.rng.uniform(-0.6, 0.6),
                    vehicle=(opp_vehicles[i] if i < len(opp_vehicles)
                             else ("moto" if i % 3 == 2 else "carro")))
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
    def __init__(self, volume=1.0, fx_volume=1.0,
                 guidance_volume=1.0, race_volume=1.0,
                 music_volume=1.0):
        self.volume = volume
        self.fx_volume = fx_volume
        self.guidance_volume = guidance_volume
        self.race_volume = race_volume
        self.music_volume = music_volume
        self.current_music = None
        self.last_played = None
        self.engine_level = 0.0
        self.music_level = 0.0

    def _category_factor(self, name):
        if name in ("curve", "curve_announce", "curve_hold",
                    "item_near", "item_aligned", "brake_warning",
                    "curve_end", "back_on_track", "casco_incoming"):
            return self.guidance_volume
        if name in ("slipstream", "slipstream_boost",
                    "opponent_pass", "turbo", "drift_charging",
                    "drift_charge", "drift_charge2", "drift_boost",
                    "skid", "offroad", "edge_rumble",
                    "opponent_turbo", "opponent_shield",
                    "opponent_oil", "opponent_casco",
                    "opponent_recuperacao", "opponent_raio",
                    "opponent_drift_boost"):
            return self.race_volume
        return self.fx_volume

    def play(self, name, pan=0.0, volume=1.0):
        level = (self.volume * self._category_factor(name)
                 * max(0.0, min(1.0, float(volume or 0.0))))
        self.last_played = (name, pan, level)
        return level > 0.0

    def play_positional(self, name, rel_distance=0.0, rel_lateral=0.0,
                        volume=1.0, rel_velocity=0.0):
        pan = max(-1.0, min(1.0, float(rel_lateral or 0.0)))
        level = float(volume or 0.0) / (1.0 + abs(float(rel_distance or 0.0)) / 18.0)
        self.play(name, pan=pan, volume=max(0.0, min(1.0, level)))

    def start_engine(self, vehicle=None):
        self.engine_vehicle = _normalize_vehicle(vehicle)

    def update_engine(self, speed_ratio, pan=0.0, vehicle=None):
        if vehicle is not None:
            self.engine_vehicle = _normalize_vehicle(vehicle)
        self.engine_level = self.volume * self.race_volume

    def stop_engine(self):
        pass

    def stop_all(self):
        pass

    def play_music(self, name, fade_ms=800):
        self.current_music = name
        self.music_level = self.volume * self.music_volume
        return True

    def stop_music(self, fade_ms=600):
        self.current_music = None
        return True

    def set_volume(self, volume):
        self.volume = volume

    def set_category_volumes(self, fx_volume=None,
                             guidance_volume=None, race_volume=None,
                             music_volume=None):
        if fx_volume is not None:
            self.fx_volume = fx_volume
        if guidance_volume is not None:
            self.guidance_volume = guidance_volume
        if race_volume is not None:
            self.race_volume = race_volume
        if music_volume is not None:
            self.music_volume = music_volume

    def duck(self, factor=None):
        pass

    def unduck(self):
        pass


class _FbSettings:
    def __init__(self, voice_volume=1.0, fx_volume=1.0,
                 guidance_volume=1.0, race_volume=1.0,
                 music_volume=1.0, speech_rate=180, laps=2,
                 difficulty="normal", track_index=0, keys=None,
                 server_address="127.0.0.1", server_port=8765, player_name="Jogador",
                 accessibility_enabled=None, vehicle="carro"):
        self.voice_volume = voice_volume
        self.fx_volume = fx_volume
        self.guidance_volume = guidance_volume
        self.race_volume = race_volume
        self.music_volume = music_volume
        self.speech_rate = speech_rate
        self.laps = laps
        self.difficulty = difficulty
        self.track_index = track_index
        self.keys = keys or dict(_FB_DEFAULT_KEYS)
        self.server_address = server_address
        self.server_port = server_port
        self.player_name = player_name
        self.accessibility_enabled = accessibility_enabled
        self.vehicle = _normalize_vehicle(vehicle)

    def validate(self):
        self.vehicle = _normalize_vehicle(getattr(self, "vehicle", "carro"))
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
        _FbMenuItem("Tutorial", "tutorial", description="O essencial antes da primeira corrida"),
        _FbMenuItem("Tutorial detalhado", "tutorial_detalhado", description="Todos os sons, modos e configurações"),
        _FbMenuItem("Configurações", "settings", description="Voz, sons e corrida"),
        _FbMenuItem("Sair", "quit"),
    ])


def _fb_track_menu(tracks):
    return _FbMenu("Escolha a pista", [
        _FbMenuItem(t.name, "track", i, t.description) for i, t in enumerate(tracks)])


def _fb_vehicle_menu():
    return _FbMenu("Escolha o veículo", [
        _FbMenuItem(
            "Carro Lume Kart S", "vehicle", "carro",
            "Carro Lume Kart S, marca fictícia Lume. Velocidade "
            "máxima de 158 quilômetros por hora. Pontos fortes: "
            "aguenta melhor colisão, óleo e casco, anda melhor fora "
            "da pista e o turbo e o drift rendem mais. Pontos "
            "fracos: é mais lento de reta e desvia mais devagar. "
            "Recomendado para começar e para o difícil. Ao focar, "
            "você ouve o nome, depois o motor sem fala por cima e "
            "em seguida a ficha; a tecla I repete a ficha. Enter "
            "confirma e vai para a dificuldade."),
        _FbMenuItem(
            "Moto Vento Falcão", "vehicle", "moto",
            "Moto Vento Falcão, marca fictícia Vento. Velocidade "
            "máxima de 162 quilômetros por hora. Pontos fortes: é "
            "mais rápida de reta, desvia e faz curva mais rápido, "
            "passa em espaços mais apertados e o freio é bem forte. "
            "Pontos fracos: colisão, óleo e casco custam bem mais, "
            "fora da pista ela perde muita velocidade, a retomada "
            "é um pouco mais lenta, o freio forte exige dosar e o "
            "turbo e o drift rendem menos. Veículo de especialista: "
            "no difícil e para quem está começando, ela pune "
            "muito mais o erro que o carro. Ao focar, você ouve o "
            "nome, depois o motor sem fala por cima e em seguida a "
            "ficha; a tecla I repete a ficha. Enter confirma e vai "
            "para a dificuldade."),
    ])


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
        _FbMenuItem(f"Volume da orientação: {int(getattr(settings, 'guidance_volume', 1.0) * 100)}%", "settings_guidance_volume"),
        _FbMenuItem(f"Volume da corrida: {int(getattr(settings, 'race_volume', 1.0) * 100)}%", "settings_race_volume"),
        _FbMenuItem(f"Volume da música: {int(getattr(settings, 'music_volume', 1.0) * 100)}%", "settings_music_volume"),
        _FbMenuItem(f"Velocidade da fala: {settings.speech_rate}", "settings_speech_rate"),
        _FbMenuItem(f"Voltas: {settings.laps}", "settings_laps"),
        _FbMenuItem(f"Dificuldade: {_FB_DIFFICULTY_LABELS.get(settings.difficulty, settings.difficulty)}",
                    "settings_difficulty"),
        _FbMenuItem(f"Veículo: {_vehicle_label(getattr(settings, 'vehicle', 'carro'))}",
                    "settings_vehicle",
                    _normalize_vehicle(getattr(settings, "vehicle", "carro")),
                    "Carro é estável e resistente; moto é mais rápida "
                    "e ágil, mas frágil. Enter ou setas laterais "
                    "alternam e a escolha fica salva."),
        _FbMenuItem("Voltar", "settings_back"),
    ])


_FB_TUTORIAL_PAGES = [
    "Bem-vindo ao Eternal Cart. Use as setas para cima e para baixo, ou W e S, "
    "para navegar nos menus. Enter confirma e Escape volta.",
    "Na corrida, seta para cima ou W acelera, seta para baixo ou S freia, e as "
    "setas laterais, ou A e D, viram o kart.",
    "Você ouve o motor o tempo todo: quanto mais agudo, mais rápido. Bip "
    "espaçado avisa curva chegando daquele lado; dentro da curva, um pulso "
    "grave contínuo do lado dela marca o sentido da curva; bip rápido quer "
    "dizer vire para o lado do bip agora; se ele trocar de lado, corrija "
    "para o outro lado. Não segure a seta a curva inteira. No fim da curva, "
    "um pluck duplo no centro avisa que ela acabou.",
    "Ao jogar offline, escolha a pista, depois o veículo e depois a "
    "dificuldade. O carro é estável e resistente; a moto é mais rápida "
    "e ágil, mas frágil em colisão, óleo e fora da pista. Ao focar em "
    "cada veículo, você ouve o nome, depois o motor sem fala por cima e "
    "em seguida a ficha; a tecla I repete a ficha e a escolha fica salva. "
    "A moto é o veículo de especialista.",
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
vehicle_menu = getattr(_menus_mod, "vehicle_menu", None) or _fb_vehicle_menu
difficulty_menu = getattr(_menus_mod, "difficulty_menu", None) or _fb_difficulty_menu
pause_menu = getattr(_menus_mod, "pause_menu", None) or _fb_pause_menu
online_menu = getattr(_menus_mod, "online_menu", None) or _fb_online_menu
settings_menu = getattr(_menus_mod, "settings_menu", None) or _fb_settings_menu
TUTORIAL_PAGES = getattr(_menus_mod, "TUTORIAL_PAGES", None) or _FB_TUTORIAL_PAGES
TUTORIAL_DETAIL_PAGES = (getattr(_menus_mod, "TUTORIAL_DETAIL_PAGES", None)
                         or TUTORIAL_PAGES)
NetClient = getattr(_net_mod, "NetClient", None) or _FbNetClient
NetError = getattr(_net_mod, "NetError", None) or _FbNetError

ITEM_NAMES = {
    "turbo": "turbo", "boost": "turbo", "mushroom": "cogumelo",
    "cogumelo": "cogumelo", "banana": "banana", "shell": "casco",
    "casco": "casco", "star": "estrela", "estrela": "estrela",
    "bomb": "bomba", "bomba": "bomba", "lightning": "raio", "raio": "raio",
    "coin": "moeda", "moeda": "moeda", "ghost": "fantasma",
    "escudo": "escudo", "oleo": "óleo", "óleo": "óleo",
    "casco": "casco", "recuperacao": "recuperação",
    "recuperação": "recuperação",
}

#: Explicação falada na primeira vez que cada item é pego (Etapa 5A:
#: seis itens, cada um com função clara ensinada na hora).
ITEM_DESCRIPTIONS = {
    "turbo": "acelera forte por alguns segundos; guarde para a reta",
    "escudo": "protege de óleo, casco, raio e colisão por alguns segundos",
    "óleo": "deixe atrás de você para quem passar por ele rodar",
    "casco": "lança um casco à frente; quem vai na frente pode desviar",
    "recuperação": "recupera o controle, zera a derrapagem e retoma a velocidade",
    "raio": "deixa quem está à frente mais lento por alguns segundos",
}


def item_name(item):
    if not item:
        return None
    key = str(item).strip().lower()
    return ITEM_NAMES.get(key, key.replace("_", " "))


#: Os seis itens da 5A. Item fora desta lista (snapshot de versão
#: nova, dado corrompido, tipo não-hashável) é "sem item" em TODO
#: lugar -- HUD, ícone, held 3D e fala (correção 4 da 5A: antes o
#: painel dizia "Banana" com tecla Espaço, o ícone caía no alias
#: de óleo e o held 3D sumia: três respostas para o mesmo dado).
KNOWN_ITEMS = frozenset(
    ("turbo", "escudo", "oleo", "casco", "recuperacao", "raio"))


def known_item(item):
    """Item válido dos seis, ou None (nunca levanta)."""
    return item if isinstance(item, str) and item in KNOWN_ITEMS \
        else None


def _get(obj, key, default=None):
    """Lê ``key`` de dict ou objeto, sem levantar exceção."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


# -- fronteira snapshot (correção 5 da 5A) --------------------------------
# Snapshot/evento online é dado externo: tipo errado NÃO pode
# derrubar o jogo nem desligar o 3D. Antes, distance=[10]/"rapido",
# players=123, pools=123 e time=[1] levantavam TypeError/ValueError
# em _race_view FORA do try do render (derrubava o jogo, não só o
# 3D), events=123 e lap="dois" após volta numérica levantavam em
# _apply_snapshot, e inteiro gigante (10**400) levantava
# OverflowError no float() de _finite/num/_race_view. Toda leitura
# de snapshot/evento passa por estes ajudantes: float seguro com
# OverflowError, lista/dict seguros, int seguro p/ lap/countdown/
# posição e item só via known_item. Nunca levantam.

def _safe_float(value, default=0.0, lo=None, hi=None):
    """Float finito de dado externo, ou ``default`` (nunca levanta).

    Bool não é número aqui (JSON distingue); string numérica é
    aceita, "rapido" não; inteiro gigante/inf/NaN viram default.
    ``lo``/``hi`` limitam a faixa física do campo.
    """
    if isinstance(value, bool) or value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(number):
        return default
    if lo is not None:
        number = max(lo, number)
    if hi is not None:
        number = min(hi, number)
    return number


def _safe_int(value, default=None, lo=None, hi=None):
    """Int de dado externo (lap/countdown/posição), ou default.

    Float finito vira int truncado; string numérica inteira é
    aceita; "dois", lista, dict, bool e gigante viram default
    (ou o teto, se ``hi`` limita e o valor é int gigante positivo).
    """
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not math.isfinite(value):
            return default
        number = int(value)
    elif isinstance(value, str):
        try:
            number = int(value.strip())
        except ValueError:
            return default
    else:
        return default
    if lo is not None and number < lo:
        return default if hi is None else max(lo, min(hi, number))
    if hi is not None and number > hi:
        return hi
    return number


# Correção 6 da 5A (escala/fronteira): tetos físicos de toda
# fronteira externa, no tamanho real de uma corrida (8 karts,
# itens a cada ~21 s). Snapshot/lobby/eventos hostis com dezenas
# de milhares de players/pools/projéteis/eventos não podem virar
# trabalho quadrático nem fala/render sem fim: corta-se no teto
# ANTES de iterar, e strings de id/nome/estado são truncadas.
_MAX_PLAYERS = 32
_MAX_OPPONENTS = 31
_MAX_POOLS = 64
_MAX_PROJECTILES = 64
_MAX_EVENTS = 64
_MAX_LOBBY_PLAYERS = 32

# Correção 7 da 5A (cama opponent_pass): orçamento por janela
# além do intervalo global. A cauda (novato/nunca disputando o
# pelotão) chegava a ~50 whoosh/corrida, gap mediano 2,42 s,
# arquivo de 0,95 s em nível cheio = ~24% da corrida sob a
# cama. Janela móvel de 60 s: no máximo 8 no total, e quem
# NÃO está passando de verdade só usa 5 -- 3 vagas ficam
# reservadas para passagem real (orientação de quem cruza a
# linha do jogador). Motores posicionais dos 3 mais próximos
# (até 60 m) não são afetados: presença perto segue audível.
_WHOOSH_WINDOW_S = 60.0
_WHOOSH_WINDOW_CAP = 8
_WHOOSH_WINDOW_CAP_NEAR = 5


def _safe_list(value, cap=None):
    """Lista/tupla de snapshot (cortada em ``cap``), ou []."""
    if not isinstance(value, (list, tuple)):
        return []
    return list(value[:cap]) if cap is not None else list(value)


def _safe_text(value, cap=120, default=""):
    """Texto externo truncado (nunca str() de lista/dict gigante)."""
    if isinstance(value, str):
        return value.strip()[:cap]
    return default


def _safe_name(value, default="Piloto"):
    """Nome de piloto de snapshot: só string não-vazia, truncada."""
    if isinstance(value, str) and value.strip():
        return value.strip()[:40]
    return default


def _safe_projectile_id(value):
    """Id de projétil preservando DISTINÇÃO (correções 7/8/9 da 5A).

    Servidor novo manda uid sequencial pequeno (int, escopo da
    corrida/sala -- correção 9). Servidor antigo mandava
    id(proj) ~1,35e14: clampá-lo a 1e12 fundia todos os cascos
    num id só e o 2º/3º sumia como escalada. Int de até 63 bits
    vira a própria string decimal (distinta, <=19 chars, hash
    O(1)); gigante hostil (>63 bits) vira None -- nunca str()
    de 10**400 nem clamp que funde identidades. Float integral
    seguro (<=2**53, ex.: id antigo 1,35e14 que atravessou
    JSON/JS como float) vira o int exato: valores float
    distintos seguem distintos; distinção já perdida na
    serialização float não é inventada.

    Correção 9: string numérica inteira normaliza para o MESMO
    id do int (``5``, ``"5"``, ``"005"`` e ``5.0`` são o mesmo
    projétil -- servidor que serializa o uid como string não
    inventa um segundo casco). String não numérica ganha o
    prefixo de namespace ``s:`` e string longa vira hash
    ``h:`` + SHA-256 truncado: um id literal ``"h:<digest>"``
    vira ``"s:h:<digest>"`` e nunca colide com o hash de um id
    longo (correção 8: truncar em 64 fundia ids com o mesmo
    prefixo de 64).

    Correção 10: a normalização numérica vem ANTES do hash e
    sem teto de comprimento do padding -- ``"000...005"`` com
    100 (ou 10000) zeros é o mesmo projétil 5, não um segundo
    casco hasheado. Os zeros à esquerda saem antes de qualquer
    ``int()`` (sem conversão gigante hostil); numérico com
    mais de 19 dígitos significativos hasheia a forma canônica
    (sinal + dígitos sem padding, ``-0`` == ``0``), então
    variantes de padding do mesmo gigante coincidem e
    gigantes distintos seguem distintos.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        sign = ""
        digits = text
        if text[:1] in ("+", "-"):
            sign, digits = text[0], text[1:]
        if digits and digits.isascii() and digits.isdigit():
            significant = digits.lstrip("0") or "0"
            if significant == "0":
                return 0
            if len(significant) <= 19:
                value = int(sign + significant)
            else:
                canonical = ("-" if sign == "-" else "") + significant
                digest = hashlib.sha256(
                    ("num:" + canonical).encode("ascii")).hexdigest()
                return "h:" + digest[:40]
        elif len(text) <= 64:
            return "s:" + text
        else:
            digest = hashlib.sha256(
                text.encode("utf-8", "surrogatepass")).hexdigest()
            return "h:" + digest[:40]
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer() \
                or abs(value) > 2 ** 53:
            return None
        value = int(value)
    if isinstance(value, int):
        if value.bit_length() <= 63:
            return value if abs(value) <= 10 ** 12 else str(value)
        return None
    return None


# Correção 9 da 5A (spam/memória da fala): tetos duros da fila
# do cliente. Texto de fala capado em caracteres E bytes (nome
# hostil/texto gigante não vira fila nem estimativa sem fim);
# fila com no máximo 6 pendentes; ids de casco fundidos só os
# últimos 8 (busca O(1) prático, contagem "vários" preservada);
# chaves de throttle no máximo 64 (a mais antiga sai).
_SPEECH_TEXT_MAX_CHARS = 1200
_SPEECH_TEXT_MAX_BYTES = 2400
_SPEECH_QUEUE_CAP = 6
_SPEECH_LAST_KEY_CAP = 64
_CASCO_IDS_CAP = 8
_CASCO_COUNT_CAP = 99
# Renovação máxima de max_age por espera atrás de fala/fila
# (correção 9): a idade não corre enquanto o pendente está
# bloqueado, mas a cauda é capada -- spam de urgentes não
# mantém um aviso vivo para sempre.
_SPEECH_MAX_AGE_RENEWAL_CAP = 12.0
# Pausa da fila ao desligar a acessibilidade (correção 9):
# pendente não-casco (raio) sobrevive ao toggle off->on, com a
# idade pausada por no máximo isto; desligado por mais tempo,
# o aviso envelhece e expira em vez de falar velho ao religar.
_SPEECH_PAUSE_CAP = 10.0
# Correção 10 (atualidade por tipo): idade ABSOLUTA máxima de
# um pendente, contada da chegada, que a renovação por espera
# atrás de fala/fila (e a pausa do toggle) NÃO estende. Aviso
# direcional velho (fora da pista/curva/óleo) pode mandar para
# o lado errado: teto de 6 s preserva o triple da correção 9
# (fora da pista falando a 5,05 s de idade, atrás de
# casco+raio+volta) e expira o que esperou mais que isso.
# Raio/volta/posição envelhecem um pouco mais devagar; menu/
# lobby não têm teto absoluto (anúncio de tela, defensável
# após toggle longo) e countdown já expira em <=1,2 s.
_SPEECH_ABSOLUTE_MAX_AGE = {
    "offroad": 6.0, "curve_speech": 6.0, "collision": 6.0,
    "spin": 6.0, "oil_ahead": 6.0, "opponent_oil": 6.0,
    "position": 8.0, "raio_hit": 8.0, "lap": 10.0,
    "item": 10.0,
}
# Correção 10 (toggle longo): pausa da idade ao desligar a
# acessibilidade, por tipo. Raio pendente preservado num
# toggle rápido (off->on em ~1 s) continua falando; desligado
# por 14-15 s, o raio (efeito já passado) expira em vez de
# anunciar velho ao religar. Menu/lobby pausam por muito mais
# (a tela continua lá); o resto usa _SPEECH_PAUSE_CAP.
_SPEECH_PAUSE_CAP_BY_KEY = {
    "raio_hit": 3.0, "offroad": 2.0, "curve_speech": 2.0,
    "collision": 2.0, "spin": 2.0, "oil_ahead": 3.0,
    "position": 3.0, "lap": 5.0, "item": 5.0,
    "menu": 60.0, "lobby": 60.0,
}
# Correção 10 (som do casco): casco_incoming.ogg dura 0,55 s
# com teto de 1 voz no mixer -- cada disparo REINICIA o alarme
# e mascara a fala. O som coalesce com a fusão: evento que a
# fala fundiu em silêncio não toca, e dentro da duração do
# alarme só um marco estritamente mais perto (colado) ou fuga
# para o outro lado (pan novo) redispara.
_CASCO_SOUND_COOLDOWN_S = 0.55
# Etapa 5B (residual do re-julgamento): one-shots de oponente
# vindos no snapshot. Depois que EU terminei (aguardando os
# outros) ou com a corrida encerrada no servidor (finished,
# com ou sem resultados), eles não têm mais significado para
# quem joga de ouvido -- silêncio, coerente com o ponto 6
# (motores/posicional já param; faltava o evento avulso).
# player_finished (fala de quem terminou) e o meu finished
# continuam: são a informação da espera.
_OPPONENT_ONESHOT_CODES = frozenset({
    "opponent_spin", "opponent_oil", "opponent_shield_block",
    "opponent_collision", "opponent_item",
    "opponent_drift_boost"})


def _cap_speech_text(text):
    """Texto de fala capado em chars/bytes, sem quebrar UTF-8."""
    text = str(text)
    if len(text) > _SPEECH_TEXT_MAX_CHARS:
        text = text[:_SPEECH_TEXT_MAX_CHARS - 1].rstrip() + "…"
    encoded = text.encode("utf-8", "surrogatepass")
    if len(encoded) > _SPEECH_TEXT_MAX_BYTES:
        text = encoded[:_SPEECH_TEXT_MAX_BYTES - 3].decode(
            "utf-8", "ignore").rstrip() + "…"
    return text


def _safe_id(value):
    """Id/dono de snapshot: str truncada/int seguro, ou None.

    Correção 6: id string gigante vira chave de cache/dict com
    hash O(n) a cada frame; truncar em 64 mantém o custo O(1)
    prático e int gigante é limitado à faixa de id plausível.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        return value.strip()[:64] or None
    if isinstance(value, int):
        return max(-10 ** 12, min(10 ** 12, value))
    return None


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


#: Opções de baixa visão do cliente (B6). Ficam no mesmo config.json,
#: em chaves próprias: ``config.Settings`` ainda não as conhece, então
#: o cliente lê/grava essas chaves por cima, sem apagar as demais.
VISUAL_SETTING_KEYS = ("ui_scale", "large_font", "high_contrast",
                       "reduce_motion")
_UI_SCALES = (1.0, 1.15, 1.3)

#: Qualidade dos gráficos 3D (render3d.py): ligada por padrão no modo
#: automático (adapta o detalhe ao desempenho da máquina); "off" volta
#: ao desenho pseudo-3D antigo. Fica no config.json, como a baixa
#: visão, sem depender de config.Settings conhecer a chave.
RENDER3D_QUALITIES = ("auto", "high", "medium", "low", "off")
RENDER3D_QUALITY_LABELS = {
    "auto": "Automática", "high": "Alta", "medium": "Média",
    "low": "Baixa", "off": "Desligado",
}
_RENDER3D_ALIASES = {
    "auto": "auto", "automatica": "auto", "automática": "auto",
    "high": "high", "alta": "high", "alto": "high", "on": "high",
    "ligado": "high", "ligada": "high", "true": "high", "1": "high",
    "medium": "medium", "media": "medium", "média": "medium",
    "medio": "medium", "médio": "medium",
    "low": "low", "baixa": "low", "baixo": "low",
    "off": "off", "desligado": "off", "desligada": "off",
    "false": "off", "0": "off", "pseudo": "off",
}


def _normalize_render3d_quality(value, default="auto"):
    if isinstance(value, bool):
        return "auto" if value else "off"
    if value is None:
        return default
    return _RENDER3D_ALIASES.get(str(value).strip().lower(), default)


def _config_file_path():
    getter = getattr(_config_mod, "default_config_path", None)
    if callable(getter):
        try:
            return str(getter())
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), ".kart_acessivel",
                        "config.json")


def _coerce_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "sim", "on", "ligada", "ligado"):
            return True
        if text in ("0", "false", "nao", "não", "off", "desligada",
                    "desligado"):
            return False
    return default


def _normalize_visual_settings(raw):
    raw = raw if isinstance(raw, dict) else {}
    try:
        scale = float(raw.get("ui_scale", 1.0))
    except (TypeError, ValueError):
        scale = 1.0
    scale = min(_UI_SCALES, key=lambda candidate: abs(candidate - scale))
    return {
        "ui_scale": scale,
        "large_font": _coerce_bool(raw.get("large_font")),
        "high_contrast": _coerce_bool(raw.get("high_contrast")),
        "reduce_motion": _coerce_bool(raw.get("reduce_motion")),
    }


def _load_visual_settings(settings):
    """Baixa visão salva: atributo do settings, config.json ou ambiente."""
    raw = {}
    for key in VISUAL_SETTING_KEYS:
        value = getattr(settings, key, None)
        if value is not None:
            raw[key] = value
    if len(raw) < len(VISUAL_SETTING_KEYS):
        try:
            with open(_config_file_path(), encoding="utf-8") as handle:
                stored = json.load(handle)
            if isinstance(stored, dict):
                for key in VISUAL_SETTING_KEYS:
                    raw.setdefault(key, stored.get(key))
        except Exception:
            pass
    render3d = getattr(settings, "render3d_quality", None)
    if render3d is None:
        try:
            with open(_config_file_path(), encoding="utf-8") as handle:
                stored = json.load(handle)
            if isinstance(stored, dict):
                render3d = stored.get("render3d_quality")
        except Exception:
            pass
    env_render3d = os.environ.get("ETERNAL_CART_RENDER3D_QUALITY") or \
        os.environ.get("ETERNAL_CART_RENDER3D")
    if env_render3d:
        render3d = env_render3d
    try:
        settings.render3d_quality = _normalize_render3d_quality(render3d)
    except Exception:
        pass
    env = {
        "ui_scale": os.environ.get("ETERNAL_CART_UI_SCALE"),
        "large_font": os.environ.get("ETERNAL_CART_LARGE_FONT"),
        "high_contrast": os.environ.get("ETERNAL_CART_HIGH_CONTRAST"),
        "reduce_motion": os.environ.get("ETERNAL_CART_REDUCE_MOTION"),
    }
    for key, value in env.items():
        if value not in (None, ""):
            raw[key] = value
    return _normalize_visual_settings(raw)


def _persist_visual_settings(settings):
    """Mescla as chaves de baixa visão no config.json (sem apagar o resto)."""
    values = {key: getattr(settings, key, None)
              for key in VISUAL_SETTING_KEYS}
    render3d = getattr(settings, "render3d_quality", None)
    if all(value is None for value in values.values()) and render3d is None:
        return
    values = _normalize_visual_settings(values)
    if render3d is not None:
        values["render3d_quality"] = _normalize_render3d_quality(render3d)
    path = _config_file_path()
    try:
        with open(path, encoding="utf-8") as handle:
            stored = json.load(handle)
        if not isinstance(stored, dict):
            stored = {}
    except Exception:
        stored = {}
    stored.update(values)
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(stored, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except Exception:
        pass


def _save_settings(settings):
    saved = False
    try:
        saver = getattr(settings, "save", None)
        if callable(saver):
            saver()
            saved = True
    except TypeError:
        pass
    except Exception:
        return
    if not saved:
        try:
            saver = getattr(_config_mod, "save", None)
            if callable(saver):
                saver(settings)
        except Exception:
            pass
    # config.Settings.to_dict() não conhece as chaves de baixa visão e
    # a gravação acima as apagaria: remescla por cima, sempre.
    _persist_visual_settings(settings)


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
ST_VEHICLE = "vehicle"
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


def _blend(color, target, ratio):
    """Mistura ``color`` em direção a ``target`` (névoa de profundidade)."""
    ratio = max(0.0, min(1.0, float(ratio)))
    return tuple(int(color[i] + (target[i] - color[i]) * ratio)
                 for i in range(3))


def _surface_has_pixels(surface):
    try:
        width, height = surface.get_size()
        for y in range(0, height, max(1, height // 16)):
            for x in range(0, width, max(1, width // 16)):
                if surface.get_at((x, y))[3] > 0:
                    return True
    except Exception:
        return False
    return False


def _art_icon_surface(size=256):
    """Ícone do art.py, se o designer expuser um (qualquer nome usual).

    Aceita função que devolve uma Surface (``make_icon(256)``) ou que
    desenha numa superfície (``draw_icon(surface, rect)``). Ignora o
    ícone de item (``draw_item_icon``), que não é o ícone do jogo.
    """
    if _art_mod is None or pygame is None:
        return None
    names = [
        "make_icon", "get_icon", "icon_surface", "make_app_icon",
        "get_app_icon", "app_icon_surface", "draw_icon", "draw_app_icon",
        "draw_game_icon", "make_game_icon", "icon", "app_icon",
    ]
    for name in dir(_art_mod):
        lowered = name.lower()
        if "icon" in lowered and "item" not in lowered \
                and name not in names:
            names.append(name)
    for name in names:
        fn = getattr(_art_mod, name, None)
        if not callable(fn):
            continue
        attempts = []
        try:
            params = [p for p in inspect.signature(fn).parameters.values()
                      if p.kind in (p.POSITIONAL_ONLY,
                                    p.POSITIONAL_OR_KEYWORD)]
        except (TypeError, ValueError):
            params = []
        first = params[0].name.lower() if params else ""
        if first in ("surface", "surf", "tela", "screen", "dest"):
            attempts = ["draw_rect", "draw_size", "draw_xy"]
        elif first in ("size", "width", "w", "lado"):
            attempts = ["size", "tuple", "none"]
        elif first in ("rect", "box"):
            attempts = ["rect_only", "size", "none"]
        else:
            attempts = ["size", "tuple", "none", "draw_rect"]
        for attempt in attempts:
            try:
                if attempt == "size":
                    result = fn(size)
                elif attempt == "tuple":
                    result = fn((size, size))
                elif attempt == "rect_only":
                    result = fn((0, 0, size, size))
                elif attempt == "none":
                    result = fn()
                else:
                    surface = pygame.Surface((size, size), pygame.SRCALPHA)
                    if attempt == "draw_rect":
                        result = fn(surface, (0, 0, size, size))
                    elif attempt == "draw_size":
                        result = fn(surface, size)
                    else:
                        result = fn(surface, 0, 0, size)
                    if isinstance(result, pygame.Surface):
                        surface = result
                    result = surface
            except Exception:
                continue
            if isinstance(result, pygame.Surface) \
                    and result.get_width() > 0 \
                    and _surface_has_pixels(result):
                return result
    return None


def _asset_icon_surface():
    """Ícone de ``assets/`` (icone.png e afins), se o arquivo existir."""
    if pygame is None:
        return None
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for relative in (("assets", "icone.png"), ("assets", "icon.png"),
                     ("assets", "icone.ico"), ("assets", "icon.ico"),
                     ("icone.png",), ("icon.png",)):
        path = os.path.join(root, *relative)
        if not os.path.isfile(path):
            continue
        try:
            surface = pygame.image.load(path)
        except Exception:
            continue
        if surface.get_width() > 0 and _surface_has_pixels(surface):
            return surface
    return None


def _fallback_icon_surface(size=256):
    """Ícone interno simples, para set_icon nunca ficar sem chamada."""
    surface = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(surface, (10, 14, 36, 255), (0, 0, size, size),
                     border_radius=size // 8)
    pygame.draw.rect(surface, (255, 196, 0, 255), (0, 0, size, size),
                     width=max(4, size // 32), border_radius=size // 8)
    cell = size // 8
    for row in range(2):
        for col in range(8):
            color = (255, 255, 255) if (row + col) % 2 == 0 else (8, 10, 22)
            pygame.draw.rect(surface, color,
                             (col * cell, size // 10 + row * cell,
                              cell, cell))
    # Kart ciano visto de trás, bem simplificado.
    cx, ground = size // 2, int(size * 0.86)
    for side in (-1, 1):
        pygame.draw.rect(surface, (18, 18, 24),
                         (cx + side * int(size * 0.30) - size // 12,
                          ground - int(size * 0.24),
                          size // 6, int(size * 0.24)),
                         border_radius=size // 24)
    pygame.draw.rect(surface, (0, 170, 255),
                     (cx - int(size * 0.30), ground - int(size * 0.30),
                      int(size * 0.60), int(size * 0.20)),
                     border_radius=size // 20)
    pygame.draw.circle(surface, (0, 170, 255),
                       (cx, ground - int(size * 0.42)), size // 7)
    pygame.draw.rect(surface, (255, 255, 255),
                     (cx - size // 28, ground - int(size * 0.56),
                      size // 14, int(size * 0.44)))
    return surface


def _make_window_icon():
    """(superfície, origem) do ícone: art.py, assets/ ou interno."""
    for source, maker in (("art", _art_icon_surface),
                          ("assets", _asset_icon_surface)):
        try:
            surface = maker()
        except Exception:
            surface = None
        if surface is not None:
            return surface, source
    return _fallback_icon_surface(), "interno"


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
        # Baixa visão (B6): escala da interface/HUD, fonte grande, alto
        # contraste e reduzir movimento/piscar — salvos no config.json.
        visual = _load_visual_settings(self.settings)
        self.ui_scale = visual["ui_scale"]
        self.large_font = visual["large_font"]
        self.high_contrast = visual["high_contrast"]
        self.reduce_motion = visual["reduce_motion"]
        for key, value in visual.items():
            try:
                setattr(self.settings, key, value)
            except Exception:
                pass
        # Gráficos 3D reais (render3d.py), ligados por padrão no
        # automático; qualquer falha desliga só nesta sessão e o
        # desenho pseudo-3D antigo assume, sem tocar no áudio/menus.
        self.render3d_quality = _normalize_render3d_quality(
            getattr(self.settings, "render3d_quality", None))
        self._render3d_failed = False
        self._render3d_stats = None
        self._font_cache = {}
        self._text_surface_cache = {}
        self.tracks = list(get_tracks()) or _fb_get_tracks()

        pygame.init()
        _reset_art_font_cache()
        try:
            pygame.mixer.init()
        except Exception:
            pass
        # Ícone da janela ANTES de abrir a janela (várias plataformas só
        # aceitam assim): art.py, assets/icone.png ou desenho interno,
        # sempre com fallback silencioso — nunca quebra a abertura.
        self._window_icon_source = None
        try:
            icon, self._window_icon_source = _make_window_icon()
            if icon.get_width() > 256 or icon.get_height() > 256:
                icon = pygame.transform.smoothscale(icon, (256, 256))
            pygame.display.set_icon(icon)
        except Exception:
            self._window_icon_source = None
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
        if self._window_icon_source is None:
            # Segunda tentativa já com a janela aberta (fallback).
            try:
                icon, self._window_icon_source = _make_window_icon()
                pygame.display.set_icon(icon)
            except Exception:
                pass
        self.clock = pygame.time.Clock()
        self._refresh_fonts()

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
        self._result_rows = []   # (posição, nome, tempo, é_jogador, estimado)
        self._result_position = None
        self._menu_scroll = 0    # janela rolável das listas longas (B1)
        # Identidade visual fixa (v15): id/nome -> color_index, nunca
        # muda com posicao ou ordem do snapshot online.
        self._stable_color_by_key = {}
        self._seen_lap = None
        self._last_lap_banner_until = 0.0
        self._steer_visual = 0.0
        self._go_flash_until = 0.0
        self._countdown_value = None
        # Áudio posicional: último bip por oponente e distância anterior
        # (para detectar a passagem ao lado).
        self._positional_last = {}
        self._positional_prev = {}
        self._item_near_last = 0.0
        self._item_near_box = None       # caixa já anunciada por voz
        # Histerese do alinhamento com a caixa (Etapa 5B): entra
        # alinhado a <=0,16 e só sai a >0,24 -- sem ela o ping
        # alternava alinhado/desalinhado a cada quadro na borda
        # do limiar 0,20 e a identidade sonora piscava.
        self._item_aligned_state = False
        self._item_aligned_box = None
        # Identidade do ÚLTIMO ping da caixa (gate de antecipação
        # da troca alinhado/desalinhado, como o lado do último
        # pulso no curve_hold): sem ela a antecipação subtraía do
        # relógio a cada troca e acumulava na oscilação.
        self._item_ping_aligned = False
        self._whoosh_last = 0.0          # teto global do opponent_pass
        self._whoosh_times = []          # orçamento/janela (corr. 7)
        self._engine_keys_on = set()     # motores posicionais ligados
        # Orientação contínua (curva/fora da pista/óleo).
        self._curve_beep_last = 0.0
        self._curve_beep_side = 0
        self._was_in_curve = False
        # Etapa 5B: pulso contínuo dentro da curva + curva
        # completa (tempo dentro dela e último sinal de saída).
        self._curve_hold_last = 0.0
        self._curve_hold_side = 0
        self._last_guidance_beep_last = -1e9
        self._curve_announce_not_before = 0.0
        self._in_curve_since = None
        self._curve_end_last = 0.0
        self._offroad_beep_last = 0.0
        self._edge_rumble_last = 0.0  # zebra/borda (Etapa 5C)
        self._was_offroad = False
        # Acumulador do passo fixo da simulação offline (1/60):
        # a calibração do gameplay vale nesse dt; o dt variável
        # do quadro (até 0,05) não entra mais direto no race.update.
        self._race_accumulator = 0.0
        # Derrapagem (skid.ogg): último disparo, força do evento slide
        # e até quando repetir sem estado de slide no snapshot online.
        self._skid_last = 0.0
        self._skid_strength = 0.0
        self._skid_until = 0.0
        # Escalonador de fala do cliente: urgentes interrompem, o resto
        # coalesce num único pendente (o mais novo) e fala velha é
        # descartada em vez de atrasar avisos importantes.
        self._speech_busy_until = 0.0
        self._speech_pending = None      # dict(text, priority, key, at, force)
        # Correção 8 da 5A: fila segura atrás do pendente -- a
        # fusão de cascos (e interrupções urgentes) não apaga
        # mais um pendente não-casco (raio/volta/fora da pista).
        self._speech_pending_queue = []
        self._speech_last_by_key = {}
        # Piso/hierarquia entre urgentes: nenhum urgente é cortado em
        # fragmentos; quem perde a hierarquia espera o piso e fala depois.
        self._speech_started_at = 0.0
        self._speech_floor_until = 0.0
        self._speech_current_rank = 0
        self._speech_current_key = None
        self._speech_current_text = ""
        # Estado do casco falando (contagem/base/ids/urgência da
        # base), limpo por inteiro no reset de corrida.
        self._speech_casco_count = 0
        self._speech_casco_base = None
        self._speech_casco_ids = ()
        self._speech_casco_urgency = None
        # Correção 9: instante em que a acessibilidade desligou
        # com pendente não-casco preservado (idade pausada).
        self._speech_paused_at = None
        # Correção 10: último alarme de casco tocado (instante,
        # lado de fuga, marco) para coalescer o som com a fala
        # fundida -- spam de casco_incoming não reinicia o
        # alarme de 1 voz por cima da frase.
        self._casco_sound_last_at = None
        self._casco_sound_escape = None
        self._casco_sound_mark = None
        self._items_announced = set()    # item já explicado uma vez
        self._track_announced_at = 0.0   # p/ não cortar o anúncio da pista
        self._countdown_spoken = set()

        self.state = ST_MAIN
        self.menu = None
        # Música de abertura/logo: segura o tema de intro por alguns
        # segundos na abertura (ou até a pergunta de acessibilidade
        # ser respondida) antes de trocar pelo loop do menu.
        self._intro_music_until = 0.0
        self.running = True
        self.frame = 0

        # Corrida offline
        self.race = None
        self.selected_track_index = self._clamp_track(
            getattr(self.settings, "track_index", 0))
        self.selected_difficulty = getattr(self.settings, "difficulty", "normal")
        self.selected_vehicle = _normalize_vehicle(
            getattr(self.settings, "vehicle", "carro"))
        self._vehicle_preview_until = 0.0
        self._vehicle_preview_vehicle = None
        # Sequência nome curto -> preview sem fala -> ficha (só na
        # primeira vez por veículo na sessão; refoco é curto e a
        # tecla I repete a ficha completa).
        self._vehicle_preview_pending = None
        self._vehicle_ficha_heard = set()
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
        self._online_i_finished = False
        self._input_timer = 0.0
        self._engine_on = False

    # -- baixa visão (B6) ------------------------------------------------------
    def _font_scale(self):
        scale = float(getattr(self, "ui_scale", 1.0) or 1.0)
        if getattr(self, "large_font", False):
            scale *= 1.15
        return max(1.0, min(1.45, scale))

    def _scaled_font_size(self, size, cap=230):
        """Tamanho de fonte escalado, com piso de 25 (nunca abaixo)."""
        return max(25, min(cap, int(round(float(size) * self._font_scale()))))

    def _refresh_fonts(self):
        # Superficies de texto cacheadas usam as fontes antigas.
        self._text_surface_cache = {}
        # v19: mesma pilha tipografica do art.get_font em TODOS os
        # tamanhos base (antes SysFont(None) aqui e art la: duas
        # fontes na mesma tela). Regular de verdade nos secundarios.
        self._font_cache = {}

        def make(size, cap, bold=True):
            nominal = self._scaled_font_size(size, cap=cap)
            if _art_mod is not None:
                try:
                    return _art_mod.get_font(nominal, bold=bold)
                except Exception:
                    pass
            # Correção 4 da 5A: sem art, o fallback usa o MESMO
            # tamanho real 0,68x do nominal (art._FONT_SCALE) --
            # o nominal cheio vazava dos painéis calibrados.
            scale = getattr(_art_mod, "_FONT_SCALE", 0.68) \
                if _art_mod is not None else 0.68
            return pygame.font.SysFont(
                None, max(9, int(round(nominal * scale))),
                bold=bold)

        self.font_huge = make(190, 220)
        self.font_title = make(84, 96)
        self.font_big = make(64, 80)
        self.font = make(44, 56, bold=False)
        self.font_medium = make(36, 46)
        self.font_small = make(32, 42, bold=False)
        self.font_tiny = make(25, 36)

    def _hc(self):
        return bool(getattr(self, "high_contrast", False))

    def _reduce_motion(self):
        return bool(getattr(self, "reduce_motion", False))

    def _panel_alpha(self, alpha, floor=242):
        """Painel opaco (B4) por padrao; a classificacao pede
        translucidez leve (v23, juiz 93/100: o alpha 206 era
        clampado p/ opaco e nao se confirmava no print) com
        piso proprio — fundo marinho escuro mantem o contraste
        do texto e o alto contraste continua 255."""
        return 255 if self._hc() else max(floor, min(255, int(alpha)))

    def _apply_visual_settings(self, save=True):
        visual = _normalize_visual_settings({
            key: getattr(self, key, None) for key in VISUAL_SETTING_KEYS})
        for key, value in visual.items():
            setattr(self, key, value)
            try:
                setattr(self.settings, key, value)
            except Exception:
                pass
        self._refresh_fonts()
        # Painéis/logo em cache foram desenhados com o contraste antigo.
        self._art_cache = {}
        self._bg_cache = {}
        if save:
            _save_settings(self.settings)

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

    def _volume_categories(self):
        s = self.settings
        return {
            "fx_volume": getattr(s, "fx_volume", 1.0),
            "guidance_volume": getattr(s, "guidance_volume", 1.0),
            "race_volume": getattr(s, "race_volume", 1.0),
            "music_volume": getattr(s, "music_volume", 1.0),
        }

    def _apply_volume_categories(self, bank=None):
        bank = self.sounds if bank is None else bank
        categories = self._volume_categories()
        setter = getattr(bank, "set_category_volumes", None)
        if callable(setter):
            try:
                setter(**categories)
                # Mestre do jogo é 1,0: se um construtor de reserva
                # nasceu com master=fx, sem isto o efeito pagaria
                # fx ao quadrado (mestre x categoria).
                try:
                    bank.set_volume(1.0)
                except Exception:
                    pass
                return
            except Exception:
                pass
        # Reserva sem categorias: guarda os valores no banco e usa
        # o fx salvo como volume geral -- nunca volta a 1,0 calado.
        for field, value in categories.items():
            try:
                setattr(bank, field, value)
                setattr(bank, "_" + field, value)
            except Exception:
                pass
        try:
            bank.set_volume(categories["fx_volume"])
        except Exception:
            pass

    def _make_sounds(self):
        categories = self._volume_categories()
        bank = None
        try:
            bank = SoundBank(1.0, **categories)
        except Exception:
            try:
                bank = SoundBank(categories["fx_volume"])
            except Exception:
                bank = _FbSoundBank(1.0, **categories)
        # Aplica de novo após construir: volume salvo (inclusive o
        # fx antigo) vale desde a abertura, mesmo se um construtor
        # de reserva ignorar os kwargs de categoria ou nem tiver
        # set_category_volumes (aí o fx vira o volume geral).
        self._apply_volume_categories(bank)
        return bank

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
            "use_item": ["space"], "drift": ["lshift", "rshift", "c"],
            "pause": ["p"], "restart": ["r"],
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

    def _clear_speech_current_state(self):
        """Limpa a fala ATUAL (busy/piso/chave/casco falando).

        Correção 9: o mesmo estado que F4 e o reset de corrida
        limpam. Sem isto, desligar e religar a acessibilidade
        (F2 off->on) mantinha contagem/base/ids do casco que
        estava falando e o primeiro casco novo fundia falso
        ("Dois cascos" de uma corrida que já silenciou).
        """
        self._speech_busy_until = 0.0
        self._speech_floor_until = 0.0
        self._speech_started_at = 0.0
        self._speech_current_rank = 0
        self._speech_current_key = None
        self._speech_current_text = ""
        self._speech_casco_count = 0
        self._speech_casco_base = None
        self._speech_casco_ids = ()
        self._speech_casco_urgency = None
        # Correção 10: o alarme coalescido também reseta --
        # casco novo após F4/toggle/reset soa sem esperar o
        # cooldown do episódio anterior.
        self._casco_sound_last_at = None
        self._casco_sound_escape = None
        self._casco_sound_mark = None

    def _set_accessibility(self, enabled, save=True):
        """Grava a escolha (settings + disco) e aplica na fala.

        Correção 9: desligar limpa o estado do casco FALANDO
        (como F4/reset) e descarta casco/countdown PENDENTES
        (ameaça/contagem de um instante que já passou não fala
        ao religar), mas PRESERVA os demais pendentes (raio,
        volta, menu...): toggle F2 off->on rápido não perde o
        raio que esperava atrás do casco. A idade dos
        preservados pausa enquanto desligado (teto
        ``_SPEECH_PAUSE_CAP``); desligado por muito tempo, eles
        expiram em vez de falar velhos.
        """
        self.accessibility_enabled = bool(enabled)
        try:
            self.settings.accessibility_enabled = bool(enabled)
        except Exception:
            pass
        if save:
            _save_settings(self.settings)
        self._apply_speech_enabled()
        if not enabled:
            self._clear_speech_current_state()
            keep = [item for item in self._speech_queue_items()
                    if item.get("key") not in (
                        "casco_incoming", "countdown")]
            self._speech_queue_store(keep)
            if getattr(self, "_speech_paused_at", None) is None:
                self._speech_paused_at = time.monotonic()
            self._stop_positional_engines()
        else:
            paused_at = getattr(self, "_speech_paused_at", None)
            self._speech_paused_at = None
            if paused_at is not None:
                elapsed = max(0.0, time.monotonic() - paused_at)
                for item in self._speech_queue_items():
                    if item.get("force"):
                        continue
                    # Correção 10: pausa por tipo -- raio só
                    # pausa 3 s (toggle longo expira o aviso
                    # velho), menu pausa 60 s (tela continua).
                    cap = _SPEECH_PAUSE_CAP_BY_KEY.get(
                        item.get("key"), _SPEECH_PAUSE_CAP)
                    item["at"] = item.get("at", 0.0) + min(cap, elapsed)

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
        # Baixa visão (B6): o cliente acrescenta as opções que
        # menus.py/config.py ainda não têm, antes do Voltar.
        visual_actions = {getattr(item, "action", "") for item in items}
        on_off = lambda value: "ligada" if value else "desligada"  # noqa: E731
        visual_items = [
            MenuItem(
                f"Escala da interface: {int(round(self.ui_scale * 100))}%",
                "settings_ui_scale", self.ui_scale,
                "Tamanho dos menus e do HUD: 100, 115 ou 130 por cento. "
                "Use as setas para a esquerda e para a direita."),
            MenuItem(
                f"Fonte grande: {on_off(self.large_font)}",
                "settings_large_font", self.large_font,
                "Aumenta todas as fontes do jogo. Nenhuma fonte fica "
                "abaixo de 25. Enter ou setas laterais alternam."),
            MenuItem(
                f"Alto contraste: {on_off(self.high_contrast)}",
                "settings_high_contrast", self.high_contrast,
                "Painéis totalmente opacos, fundo escurecido e texto "
                "branco e amarelo bem fortes. Enter ou setas alternam."),
            MenuItem(
                f"Reduzir movimento: {on_off(self.reduce_motion)}",
                "settings_reduce_motion", self.reduce_motion,
                "Para animações e piscadas dos menus e avisos: fundo "
                "parado, sem confete e sem banner piscando."),
            MenuItem(
                "Gráficos 3D: "
                + RENDER3D_QUALITY_LABELS[self.render3d_quality],
                "settings_render3d_quality", self.render3d_quality,
                "Corrida em 3D de verdade, com câmera atrás do kart. "
                "Automática adapta o detalhe ao desempenho do "
                "computador; Alta, Média e Baixa fixam o detalhe; "
                "Desligado volta ao desenho antigo. Não muda o áudio, "
                "a voz nem os menus. Setas laterais mudam; fica salvo."),
        ]
        missing = [item for item in visual_items
                   if item.action not in visual_actions]
        if missing:
            back_at = next(
                (i for i, item in enumerate(items)
                 if getattr(item, "action", "") in ("settings_back", "back")),
                len(items))
            try:
                menu.items = items[:back_at] + missing + items[back_at:]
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
        """Segundos estimados da fala (p/ não enfileirar aviso velho).

        Correção 5 da 5A: a estimativa antiga superestimava ~70%
        ("Fuja para a esquerda! Casco atrás!", 34 caracteres:
        2,43 s estimados contra ~1,4 s reais a 180 ppm) e, sem
        backend que reporte o fim da fala (Prism/leitor sem
        is_speaking), o Tab/status esperava a estimativa inteira
        depois da frase do casco. Calibrado para ~24 caracteres/s
        a 180 ppm (0,15 + len/24 = 1,57 s na frase do casco, com
        margem sobre o real sem atrasar o pedido seguinte).
        """
        rate = getattr(self.settings, "speech_rate", 180)
        chars_per_second = 24.0
        if isinstance(rate, (int, float)) \
                and not isinstance(rate, bool) and rate > 20:
            chars_per_second = max(8.0, min(44.0, rate / 60.0 * 8.0))
        return 0.15 + len(str(text)) / chars_per_second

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

    #: Hierarquia entre urgentes (maior interrompe menor, após o piso).
    _URGENT_RANKS = {
        "countdown": 90, "finished": 88, "repeat": 85, "status": 85,
        "item_query": 85, "menu": 82,
        # Correção 5A: casco vindo e raio são urgentes de verdade
        # (posto >= 70): antes caíam no padrão 50 e esperavam
        # atrás de curva/fora-da-pista/volta, comendo a janela
        # de desvio de ~2 s.
        "casco_incoming": 78, "raio_hit": 76,
        "lap": 72, "spin": 68,
        "offroad": 64, "collision": 62, "curve_speech": 58,
        "position": 40,
    }

    #: Pedidos que NUNCA descartam um casco pendente nem cortam
    #: o casco falando (correções 4/8 da 5A): status/item_query
    #: (Tab/I), repeat (F3), menu e countdown. Antes, Tab 0,2 s
    #: depois do casco pendente (posto 85 > 78) apagava o
    #: pendente e a frase nunca saía; countdown (90) fazia o
    #: mesmo. O casco fala primeiro e o pedido espera na fila.
    _CASCO_PROTECTED_FROM = frozenset(
        ("status", "item_query", "repeat", "menu", "countdown"))

    def _urgent_rank(self, key, force=False):
        if force:
            return 100
        return self._URGENT_RANKS.get(str(key or ""), 50)

    @staticmethod
    def _casco_base_text(text):
        """Frase de fuga sem o prefixo de contagem (dois/três/...)."""
        text = str(text or "")
        for prefix in ("Dois cascos atrás! ", "Três cascos atrás! ",
                       "Vários cascos atrás! "):
            if text.startswith(prefix):
                return text[len(prefix):]
        return text

    @classmethod
    def _casco_merged_text(cls, count, base):
        base = cls._casco_base_text(base)
        if count >= 4:
            return f"Vários cascos atrás! {base}"
        if count == 3:
            return f"Três cascos atrás! {base}"
        if count == 2:
            return f"Dois cascos atrás! {base}"
        return base

    @staticmethod
    def _casco_urgency(distance=None, time_to_hit=None, mark=None):
        """Urgência comparável do casco: (distância, tempo até
        acertar, marco), cada um float seguro ou None.

        Correção 8 da 5A: speak() só recebia casco_id e a fusão
        mantinha a fuga do PRIMEIRO casco, não do mais próximo
        (longe 55 m fuga esquerda falando + colado 18 m fuga
        direita virava "Dois cascos! Fuja para a esquerda!
        Casco vindo atrás!" -- direção e urgência erradas).
        Agora o handler passa distância/time_to_hit/marco e a
        base fundida é a do casco mais próximo (distância manda;
        tempo até acertar desempata distâncias iguais -- um
        casco colado fechando devagar pelo cap dinâmico segue
        sendo a ameaça nomeada, como na correção 7). Sem nenhum
        campo válido (chamada direta antiga), devolve None e a
        fusão mantém a primeira base, como antes.
        """
        # Correção 10: valor negativo é DESCONHECIDO (None),
        # não 0 clampado -- distância -5 de servidor hostil/
        # snapshot velho não é "casco colado" nem vence a base
        # conhecida na fusão.
        def _nonnegative(value, hi):
            number = _safe_float(value, None, hi=hi)
            return number if number is not None and number >= 0 \
                else None

        values = (
            _nonnegative(distance, 1e6),
            _nonnegative(time_to_hit, 3600.0),
            _nonnegative(mark, 1e6))
        if all(value is None for value in values):
            return None
        return values

    @staticmethod
    def _casco_more_urgent(new, old):
        """True se ``new`` acerta antes que ``old`` (estrito).

        Compara distância, depois tempo até acertar, depois
        marco -- o primeiro campo presente nos dois decide.
        Empate ou campo incomparável mantém a base atual (sem
        flip quando o primeiro já é o mais próximo).
        """
        if not new or not old:
            return False
        for new_value, old_value in zip(new, old):
            if new_value is None or old_value is None:
                continue
            if new_value < old_value - 1e-9:
                return True
            if new_value > old_value + 1e-9:
                return False
        return False

    @classmethod
    def _merge_casco(cls, count, base, ids, urgency, text,
                     casco_id, new_urgency):
        """Funde um casco novo no estado (pendente ou falando).

        Devolve (count, base, ids, urgency) ou None se nada deve
        ser falado/atualizado. Projétil distinto conhecido conta
        (dois/três/vários) e a base passa a ser a do mais
        urgente; marco do mesmo projétil ou id desconhecido
        NUNCA inventa contagem, mas se for estritamente mais
        urgente que a base atual, atualiza fuga/urgência sem
        contar (a direção certa importa mais que o número).
        """
        count = max(1, min(_CASCO_COUNT_CAP, int(count or 1)))
        # Correção 9: só os últimos ids ficam guardados (teto
        # _CASCO_IDS_CAP, busca O(1) prático). Servidor hostil
        # mandando milhares de ids distintos não faz a tupla --
        # nem a busca nela -- crescer sem fim; a contagem
        # "vários" (>=4) e a base mais urgente se preservam.
        # Marco antigo fora da janela pode contar de novo, mas
        # a frase "Vários..." idêntica não é repetida (speak()).
        ids = tuple(ids or ())[-_CASCO_IDS_CAP:]
        base = base or cls._casco_base_text(text)
        # Correção 9: urgência CONHECIDA vence desconhecida;
        # desconhecida nunca vence conhecida (handler sem
        # distância não inventa 40 m e não inverte a base).
        more_urgent = new_urgency is not None and (
            urgency is None
            or cls._casco_more_urgent(new_urgency, urgency))
        if casco_id is None or None in ids or casco_id in ids:
            if not more_urgent:
                return None
            return (count, cls._casco_base_text(text), ids,
                    new_urgency)
        if more_urgent:
            base = cls._casco_base_text(text)
            urgency = new_urgency
        return (min(_CASCO_COUNT_CAP, count + 1), base,
                (ids + (casco_id,))[-_CASCO_IDS_CAP:], urgency)

    # -- fila segura de pendentes (correções 8/9 da 5A) --------------
    #: Chaves que o overflow genérico nunca descarta se houver
    #: qualquer outro candidato (correção 9): ameaça (casco),
    #: raio, rastro de óleo à frente e o anúncio do menu.
    _SPEECH_PROTECTED_KEYS = frozenset(
        ("casco_incoming", "raio_hit", "oil_ahead",
         "opponent_oil", "menu"))

    def _speech_queue_items(self):
        """[pendente] + fila, sem os None (invariante da fila)."""
        items = []
        pending = getattr(self, "_speech_pending", None)
        if pending is not None:
            items.append(pending)
        queue = getattr(self, "_speech_pending_queue", None)
        if isinstance(queue, list):
            items.extend(item for item in queue
                         if isinstance(item, dict))
        return items

    def _speech_queue_store(self, items):
        self._speech_pending = items[0] if items else None
        self._speech_pending_queue = list(items[1:])

    def _renew_speech_queue(self, seconds):
        """Pausa a idade de quem espera atrás da fala atual.

        Correção 9: ``max_age`` de urgente/normal não corre
        enquanto o pendente está bloqueado atrás do casco ou
        da fila (triple casco+raio+volta+fora da pista: os três
        falam, em ordem, sem o último expirar esperando os
        anteriores). Cada fala que começa renova quem espera
        pela estimativa dela, com teto acumulado
        ``_SPEECH_MAX_AGE_RENEWAL_CAP`` -- spam não mantém
        aviso vivo para sempre. Countdown nunca renova:
        número velho expira (não fala "2" após 1,9 s). Low
        também não: é descartável por desenho.
        """
        seconds = _safe_float(seconds, 0.0, lo=0.0, hi=60.0)
        if seconds <= 0:
            return
        for item in self._speech_queue_items():
            if item.get("key") == "countdown" \
                    or item.get("priority") == "low":
                continue
            renewed = _safe_float(item.get("_renewed"), 0.0,
                                  lo=0.0, hi=3600.0)
            add = min(seconds,
                      max(0.0, _SPEECH_MAX_AGE_RENEWAL_CAP - renewed))
            if add > 0:
                item["max_age"] = _safe_float(
                    item.get("max_age"), 4.0, lo=0.0, hi=3600.0) + add
                item["_renewed"] = renewed + add

    def _queue_speech_pending(self, item, front=False):
        """Guarda ``item`` na fila sem apagar quem já espera.

        Ordem (correção 9): casco na frente dos não-cascos;
        urgente à frente de normal/low FRESCOS (raio não espera
        frase de item), atrás dos urgentes que já esperam
        (FIFO entre urgentes); normal atrás de urgente/normal,
        à frente de low; low na cauda. Anti-starvation: normal
        que já foi pulado 2 vezes (ou espera há >=3 s) não é
        pulado de novo por urgente não-casco -- ele fala antes
        do próximo urgente, então spam de urgentes não o
        apaga nem o adia sem fim. Mesmo key (exceto casco)
        substitui o antigo (status/posição/menu novos valem).

        Teto de 6 itens (correção 10): o overflow NÃO derrota
        o anti-starvation. Normal envelhecido (pulado >=2 vezes
        ou esperando >=3 s) é protegido como casco/raio/óleo/
        menu -- antes, item pendente pulado por raio+volta era
        evictado pela colisão que enchia a fila, e o countdown
        seguinte evictava a posição. Urgente genérico novo
        (colisão/curva/spin/posição/spam de chaves distintas)
        não evicta normal (fresco ou envelhecido) nem urgente
        que já espera: entre urgentes vale FIFO, e quem não
        cabe é o novo. Só sai candidato ``low`` para dar lugar
        a normal/urgente. Item novo de posto alto/protegido
        (casco/raio/menu/countdown/finished/status/repeat/
        force) pode evictar o não-protegido de menor
        prioridade/posto (posição velha sai para o countdown,
        nunca o item envelhecido nem raio/óleo/menu). Texto
        capado em chars/bytes e ``max_age`` estendido pela
        espera estimada atrás da fala atual + fila (idade não
        corre bloqueado; teto de renovação em
        _renew_speech_queue). Devolve True se o item ficou
        na fila.
        """
        item = dict(item)
        item["text"] = _cap_speech_text(item.get("text", ""))
        if item.get("key") is not None:
            item["key"] = str(item["key"])[:64]
        now = time.monotonic()
        item.setdefault("at", now)
        items = self._speech_queue_items()
        key = item.get("key")
        if key and key != "casco_incoming":
            items = [existing for existing in items
                     if existing.get("key") != key]
        # Espera estimada: resto da fala atual + frases à frente.
        if key != "countdown" and item.get("priority") != "low":
            wait = max(0.0, getattr(self, "_speech_busy_until", 0.0)
                       - now)
            wait += sum(self._speech_estimate(existing.get("text", ""))
                        for existing in items
                        if existing.get("priority") == "urgent")
            add = min(wait, _SPEECH_MAX_AGE_RENEWAL_CAP)
            if add > 0:
                item["max_age"] = _safe_float(
                    item.get("max_age"), 4.0, lo=0.0,
                    hi=3600.0) + add
                item["_renewed"] = add
        priority = item.get("priority")
        if front or key == "casco_incoming":
            index = 0
            if key == "casco_incoming" and not front:
                # Atrás de casco que já espera (repeat), à frente
                # de todo o resto: ameaça primeiro.
                while index < len(items) and items[index].get(
                        "key") == "casco_incoming":
                    index += 1
        elif priority == "urgent":
            index = len(items)
            for pos, existing in enumerate(items):
                if existing.get("priority") == "urgent":
                    continue
                aged = (
                    existing.get("priority") == "normal"
                    and (existing.get("_bypassed", 0) >= 2
                         or now - existing.get("at", now) >= 3.0))
                if aged:
                    continue  # não pula de novo: anti-starvation
                index = pos
                break
            for existing in items[index:]:
                if existing.get("priority") in ("normal", "low"):
                    existing["_bypassed"] = \
                        existing.get("_bypassed", 0) + 1
        elif priority == "normal":
            index = len(items)
            for pos, existing in enumerate(items):
                if existing.get("priority") == "low":
                    index = pos
                    break
        else:  # low: cauda
            index = len(items)
        items.insert(index, item)
        while len(items) > _SPEECH_QUEUE_CAP:
            order = {"low": 0, "normal": 1, "urgent": 2}

            def _aged_normal(existing):
                return (
                    existing.get("priority") == "normal"
                    and (existing.get("_bypassed", 0) >= 2
                         or now - existing.get("at", now) >= 3.0))

            def _protected(existing):
                return (
                    existing.get("key")
                    in self._SPEECH_PROTECTED_KEYS
                    or _aged_normal(existing))

            # Correção 10: posto alto/protegido novo (countdown,
            # raio, casco, menu, status/repeat do jogador,
            # force) pode evictar o não-protegido de menor
            # prioridade/posto. Genérico novo (urgente comum,
            # normal, low, spam de chaves distintas) só evicta
            # ``low`` que já espera -- nunca normal (o
            # anti-starvation não morre no overflow) nem
            # urgente anterior (FIFO entre urgentes); se não há
            # low para sair, quem não entra é o novo.
            high = (
                key in self._SPEECH_PROTECTED_KEYS
                or key in ("countdown", "finished", "status",
                           "item_query", "repeat")
                or item.get("force")
                or (item.get("rank", 0) or 0) >= 82)
            candidates = [
                pos for pos, existing in enumerate(items)
                if existing is not item
                and not _protected(existing)
                and (high
                     or (priority != "low"
                         and existing.get("priority") == "low"))]
            if not candidates:
                # Só protegidos/envelhecidos: o novo protegido
                # ainda pode evictar óleo/menu mais velho;
                # casco, raio e normal envelhecido nunca saem
                # por overflow.
                if key in self._SPEECH_PROTECTED_KEYS:
                    candidates = [
                        pos for pos, existing in enumerate(items)
                        if existing is not item
                        and existing.get("key") in (
                            "oil_ahead", "opponent_oil", "menu")]
                if not candidates:
                    items.remove(item)
                    self._speech_queue_store(items)
                    return False
            drop = min(
                candidates,
                key=lambda pos: (
                    order.get(items[pos].get("priority"), 1),
                    items[pos].get("rank", 0),
                    items[pos].get("at", 0.0)))
            items.pop(drop)
        self._speech_queue_store(items)
        return True

    def _take_speech_pending(self):
        """Remove e devolve o pendente da frente, promovendo a fila."""
        items = self._speech_queue_items()
        if not items:
            self._speech_queue_store([])
            return None
        head, rest = items[0], items[1:]
        self._speech_queue_store(rest)
        return head

    def _speak_now(self, text, interrupt, force, priority=None,
                   key=None, max_age=None, rank=None,
                   casco_count=1, casco_base=None, casco_ids=(),
                   casco_urgency=None):
        text = _cap_speech_text(text)
        if key is not None:
            key = str(key)[:64]
        # Última fala de verdade (para a tecla F3 repetir): pendentes
        # descartados pelo escalonador não entram aqui.
        self._last_speech_text = text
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
        now = time.monotonic()
        estimate = self._speech_estimate(text)
        self._speech_busy_until = now + estimate
        self._speech_started_at = now
        # Piso mínimo audível: nenhum urgente corta outro antes disto
        # (fragmentos de 0,35 s não dizem nada a quem joga ouvindo).
        self._speech_floor_until = now + min(1.5, max(0.9, estimate * 0.55))
        self._speech_current_rank = rank if rank is not None else \
            self._urgent_rank(key, force)
        self._speech_current_key = key
        self._speech_current_text = text
        # Correções 6/8: contagem/base/urgência do casco FALANDO,
        # para o segundo/terceiro fundir mantendo a fuga do mais
        # urgente (não simplesmente a do primeiro, correção 8).
        self._speech_casco_count = (
            max(1, min(_CASCO_COUNT_CAP, int(casco_count or 1)))
            if key == "casco_incoming" else 0)
        self._speech_casco_base = (
            casco_base or self._casco_base_text(text)
            if key == "casco_incoming" else None)
        self._speech_casco_ids = (
            tuple(casco_ids or ())[-_CASCO_IDS_CAP:]
            if key == "casco_incoming" else ())
        self._speech_casco_urgency = casco_urgency if key == \
            "casco_incoming" else None
        # Correção 9: quem espera atrás desta fala não envelhece
        # enquanto ela dura (renovação capada; countdown fora).
        self._renew_speech_queue(estimate)

    def speak(self, text, interrupt=True, force=False, priority=None,
              key=None, max_age=4.0, casco_id=None,
              casco_distance=None, casco_time_to_hit=None,
              casco_mark=None):
        """Fala ``text`` respeitando a escolha de acessibilidade.

        Prioridades (o cliente coalesce/descarta fala velha mesmo se o
        backend só tiver fila simples):
        - ``urgent`` (ou ``interrupt=True``, padrão dos menus): fala já,
          mas respeitando o piso mínimo e a hierarquia entre urgentes
          (contagem/chegada > volta > fora da pista/colisão/curva >
          posição): quem chega durante o piso de um urgente de posto
          igual ou maior espera na fila segura e fala logo depois, em
          vez de cortar o anterior em fragmentos ou apagar quem já
          esperava (correção 8 da 5A);
        - ``normal``: se a voz está ocupada, espera na fila segura
          atrás dos urgentes (correção 9: urgente pendente não
          apaga normal -- menu/item falam depois; mesmo ``key``
          substitui o anterior) e fala se ainda estiver fresco;
        - ``low``: só fala já se a voz estiver livre e a fila
          vazia; senão vira pendente descartável na cauda.
        Urgente passa à frente de normal fresco (raio não espera
        frase de item), sem starvation: normal pulado 2 vezes
        (ou esperando >=3 s) fala antes do próximo urgente
        não-casco. ``max_age`` não corre atrás de fala/fila
        (renovação capada), exceto countdown, que expira em
        <=1,2 s para nunca falar número velho.
        Desligada: nenhum anúncio, exceto com ``force=True``.
        ``casco_distance``/``casco_time_to_hit``/``casco_mark``
        dizem a urgência do casco para a fusão manter a fuga do
        mais próximo, não a do primeiro (correção 8 da 5A);
        urgência desconhecida nunca vence a conhecida.

        Correção 10: devolve ``True`` se algo audível foi
        falado/enfileirado/atualizado, ``False`` se fundiu em
        silêncio (``Vários...`` idêntico, marco do mesmo
        projétil, overflow descartou) e ``"coalesced"`` se a
        escalada de cascos foi coalescida para a frase final.
        O handler do casco amarra o som a este retorno: evento
        fundido em silêncio não reinicia o alarme.
        """
        if not text:
            return False
        text = _cap_speech_text(text)
        if key is not None:
            key = str(key)[:64]
        if getattr(self, "state", None) == ST_ACCESSIBILITY:
            force = True
        if not force and not self.accessibility_on:
            return False
        if priority is None:
            priority = "urgent" if interrupt else "normal"
        now = time.monotonic()
        max_age = _safe_float(max_age, 4.0, lo=0.0, hi=3600.0)
        if key == "countdown":
            # Correção 9: número de contagem velho não fala.
            # Pendente atrás do casco expira em <=1,2 s (o piso
            # de 3 s dos urgentes não vale aqui) e o número novo
            # substitui o velho na fila (mesmo key). "Vai!"
            # tolera um pouco mais, mas também não envelhece.
            max_age = min(max_age,
                          1.5 if text == "Vai!" else 1.2)
        urgent_max_age = max_age if key == "countdown" \
            else max(max_age, 3.0)
        urgency = self._casco_urgency(
            casco_distance, casco_time_to_hit, casco_mark) \
            if key == "casco_incoming" else None
        if priority == "urgent" or force:
            rank = self._urgent_rank(key, force)
            floor_until = getattr(self, "_speech_floor_until", 0.0)
            current_rank = getattr(self, "_speech_current_rank", 0)
            started = getattr(self, "_speech_started_at", 0.0)
            # Correção 3 da 5A: Tab/F3 (status/item_query, posto
            # 85) atrasava o aviso de casco (78) em 1,42 s. Casco
            # interrompe status/item_query/repeat/menu/countdown
            # (correção 8: countdown também) após 0,55 s do início
            # deles: começa a <=0,6 s da chegada.
            casco_urgent = (
                key == "casco_incoming"
                and getattr(self, "_speech_current_key", None)
                in ("status", "item_query", "repeat", "menu",
                    "countdown", "finished", "casco_incoming")
                and now - started >= 0.55)
            may_interrupt = (
                force or rank >= 82 or now >= floor_until
                or casco_urgent
                or (rank > current_rank and now - started >= 0.55)
                or not self._speech_is_busy(now))
            items = self._speech_queue_items()
            casco_pending = next(
                (item for item in items
                 if item.get("key") == "casco_incoming"
                 and not item.get("casco_repeat")), None)
            # Correções 4/8 da 5A: casco PENDENTE nunca é apagado
            # por outro urgente (Tab/F3/menu/countdown/raio/volta
            # -- antes só Tab/F3/menu eram protegidos e countdown
            # ou volta após o piso apagavam o casco). O casco fala
            # já e o pedido novo espera na fila segura.
            if key != "casco_incoming" \
                    and casco_pending is not None \
                    and (self.accessibility_on
                         or casco_pending.get("force")):
                items.remove(casco_pending)
                self._speech_queue_store(items)
                self._speak_now(
                    casco_pending["text"], interrupt=True,
                    force=casco_pending.get("force", False),
                    priority="urgent", key="casco_incoming",
                    rank=casco_pending.get("rank", 78),
                    casco_count=casco_pending.get("casco_count", 1),
                    casco_base=casco_pending.get("casco_base"),
                    casco_ids=casco_pending.get("casco_ids", ()),
                    casco_urgency=casco_pending.get("casco_urgency"))
                self._queue_speech_pending({
                    "text": text, "priority": "urgent", "key": key,
                    "at": now, "force": force, "rank": rank,
                    "max_age": urgent_max_age})
                return True
            # Casco FALANDO não é cortado por pedido protegido nem
            # por urgente de posto menor (raio/volta/fora da
            # pista): eles esperam a frase terminar na fila, sem
            # apagar quem já esperava (correção 8).
            if key != "casco_incoming" \
                    and getattr(self, "_speech_current_key", None) \
                    == "casco_incoming" \
                    and self._speech_is_busy(now) \
                    and (key in self._CASCO_PROTECTED_FROM
                         or (rank < 78 and not force)):
                return self._queue_speech_pending({
                    "text": text, "priority": "urgent", "key": key,
                    "at": now, "force": force, "rank": rank,
                    "max_age": urgent_max_age})
            # Correção 9 (anti-starvation): normal pulado 2x ou
            # esperando >=3 s fala antes do próximo urgente
            # não-casco -- spam de urgentes não o adia sem fim.
            # Casco/countdown/force são exceção sempre (ameaça,
            # tempo real que expira sozinho em <=1,2 s, pedido
            # explícito da tela de acessibilidade). Correção
            # 10: menu/status/item_query/repeat só são exceção
            # até o normal ser pulado 4x ou esperar >=6 s --
            # spam de Tab/F3/menu não faz o item expirar sem
            # falar; o pedido do jogador espera atrás dele e
            # fala logo depois (garantia, não só documento).
            aged_normal = any(
                item.get("priority") == "normal"
                and (item.get("_bypassed", 0) >= 2
                     or now - item.get("at", now) >= 3.0)
                for item in items)
            strong_normal = any(
                item.get("priority") == "normal"
                and (item.get("_bypassed", 0) >= 4
                     or now - item.get("at", now) >= 6.0)
                for item in items)
            if key not in ("casco_incoming", "countdown") \
                    and not force and (
                        strong_normal
                        or (aged_normal and key not in (
                            "menu", "status", "item_query",
                            "repeat"))):
                return self._queue_speech_pending({
                    "text": text, "priority": "urgent", "key": key,
                    "at": now, "force": force, "rank": rank,
                    "max_age": urgent_max_age})
            # Correções 5/6/8 da 5A: segundo casco NÃO substitui o
            # primeiro (pendente OU falando) em silêncio. Funde
            # numa frase ("Dois/Três/Vários cascos atrás! Fuja...")
            # mantendo a fuga/urgência do casco MAIS URGENTE
            # (correção 8: antes era sempre a do primeiro, mesmo
            # com o segundo colado do outro lado). Marco do mesmo
            # projétil/sem id não conta, mas atualiza a base se
            # for estritamente mais urgente.
            if key == "casco_incoming" \
                    and casco_pending is not None:
                merged_state = self._merge_casco(
                    casco_pending.get("casco_count", 1),
                    casco_pending.get("casco_base")
                    or self._casco_base_text(
                        casco_pending.get("text")),
                    casco_pending.get("casco_ids", ()),
                    casco_pending.get("casco_urgency"),
                    text, casco_id, urgency)
                if merged_state is None:
                    # Correção 9: sem id e/ou sem urgência
                    # comparável no PENDENTE, não dá para provar
                    # que é o mesmo casco: repete a frase após
                    # 0,55 s (not_before), sem inventar "dois" --
                    # como já fazia o casco falando. Um repeat
                    # só: spam sem id não enfileira repetições.
                    if urgency is None or casco_pending.get(
                            "casco_urgency") is None:
                        if not any(item.get("casco_repeat")
                                   for item in items):
                            return self._queue_speech_pending({
                                "text": casco_pending["text"],
                                "priority": "urgent", "key": key,
                                "at": now, "force": force,
                                "rank": rank,
                                "max_age": urgent_max_age,
                                "not_before": now + 0.55,
                                "casco_repeat": True,
                                "casco_count": casco_pending.get(
                                    "casco_count", 1),
                                "casco_base": casco_pending.get(
                                    "casco_base"),
                                "casco_ids": tuple(
                                    casco_pending.get(
                                        "casco_ids", ())),
                                "casco_urgency": casco_pending.get(
                                    "casco_urgency")})
                    return False
                count, base, ids, merged_urgency = merged_state
                merged = self._casco_merged_text(count, base)
                if merged == casco_pending.get("text") \
                        and count >= 4:
                    # Correção 9: casco extra longe com a frase
                    # "Vários..." idêntica (contagem/fuga sem
                    # mudar) atualiza o estado em silêncio, sem
                    # repetir a frase nem renovar a idade.
                    casco_pending["casco_count"] = count
                    casco_pending["casco_base"] = base
                    casco_pending["casco_ids"] = ids
                    casco_pending["casco_urgency"] = merged_urgency
                    return False
                # Correção 10 (escalada coalescida): pendente
                # adiado de uma rajada de cascos com a MESMA
                # base só atualiza o texto -- a frase final
                # fala uma vez, sem gaguejar 1/dois/três/vários
                # reiniciando. Base nova (outra fuga ou colado)
                # cancela o adiamento e fala já.
                deferred = (
                    _safe_float(casco_pending.get("not_before"),
                                0.0, lo=0.0, hi=1e12) > now
                    and getattr(self, "_speech_current_key", None)
                    == "casco_incoming"
                    and self._speech_is_busy(now))
                if deferred and base == casco_pending.get(
                        "casco_base"):
                    casco_pending["text"] = merged
                    casco_pending["casco_count"] = count
                    casco_pending["casco_ids"] = ids
                    casco_pending["casco_urgency"] = merged_urgency
                    return "coalesced"
                if may_interrupt or deferred:
                    items = [item for item in items
                             if item is not casco_pending
                             and not item.get("casco_repeat")]
                    self._speech_queue_store(items)
                    self._speak_now(
                        merged, interrupt=True, force=force,
                        priority=priority, key=key, rank=rank,
                        casco_count=count, casco_base=base,
                        casco_ids=ids,
                        casco_urgency=merged_urgency)
                else:
                    casco_pending["text"] = merged
                    casco_pending["casco_count"] = count
                    casco_pending["casco_base"] = base
                    casco_pending["casco_ids"] = ids
                    casco_pending["casco_urgency"] = merged_urgency
                    casco_pending["at"] = now
                return True
            if key == "casco_incoming" \
                    and getattr(self, "_speech_current_key", None) \
                    == "casco_incoming" \
                    and self._speech_is_busy(now):
                current_count = getattr(
                    self, "_speech_casco_count", 1) or 1
                current_base = getattr(
                    self, "_speech_casco_base", None) \
                    or self._casco_base_text(
                        getattr(self, "_speech_current_text", text))
                current_ids = getattr(self, "_speech_casco_ids", ())
                current_urgency = getattr(
                    self, "_speech_casco_urgency", None)
                merged_state = self._merge_casco(
                    current_count, current_base, current_ids,
                    current_urgency, text, casco_id, urgency)
                if merged_state is None:
                    if (urgency is None or current_urgency is None) \
                            and not any(
                                item.get("casco_repeat")
                                for item in items):
                        # Sem urgência comparável (chamada direta
                        # antiga/sem distância): não dá para provar
                        # que é o mesmo casco, então repete o aviso
                        # após 0,55 s (flush), sem inventar "dois"
                        # (correção 3: segundo casco simultâneo
                        # começa a <=0,6 s). Com distância dos dois
                        # lados e empate/menos urgente, silencia.
                        return self._queue_speech_pending({
                            "text": self._casco_merged_text(
                                current_count, current_base),
                            "priority": "urgent", "key": key,
                            "at": now, "force": force, "rank": rank,
                            "max_age": urgent_max_age,
                            "casco_count": current_count,
                            "casco_base": current_base,
                            "casco_ids": tuple(current_ids),
                            "casco_urgency": current_urgency,
                            # 0,55 s do INÍCIO da frase falando
                            # (começa a <=0,6 s da chegada).
                            "not_before": started + 0.55,
                            "casco_repeat": True},
                            front=True)
                    return False
                count, base, ids, merged_urgency = merged_state
                merged = self._casco_merged_text(count, base)
                if merged == getattr(
                        self, "_speech_current_text", None) \
                        and count >= 4:
                    # Correção 9: "Vários..." idêntico não repete;
                    # estado (contagem/ids capados) atualiza só.
                    self._speech_casco_count = count
                    self._speech_casco_base = base
                    self._speech_casco_ids = ids
                    self._speech_casco_urgency = merged_urgency
                    return False
                # Correção 10 (escalada coalescida): rajada de
                # cascos com a MESMA base a <0,12 s do início da
                # frase não reinicia a fala a cada contagem --
                # a frase final fundida entra pendente para
                # 0,55 s do início e os seguintes só atualizam
                # o texto dela. Base nova (outra fuga/colado)
                # ou chegada mais espaçada fala já, como antes.
                if base == current_base and now - started < 0.12:
                    queued = self._queue_speech_pending({
                        "text": merged, "priority": "urgent",
                        "key": key, "at": now, "force": force,
                        "rank": rank, "max_age": urgent_max_age,
                        "not_before": started + 0.55,
                        "casco_count": count, "casco_base": base,
                        "casco_ids": ids,
                        "casco_urgency": merged_urgency},
                        front=True)
                    if queued:
                        return "coalesced"
                # Repeat pendente ficou obsoleto: a frase fundida
                # nova já diz a ameaça atualizada.
                self._speech_queue_store([
                    item for item in self._speech_queue_items()
                    if not item.get("casco_repeat")])
                # Correção 8: NÃO apagar o pendente não-casco
                # (raio/volta/fora da pista esperando atrás do
                # casco falando): ele segue na fila e fala depois
                # da frase fundida, sem atrasar o casco.
                self._speak_now(
                    merged, interrupt=True, force=force,
                    priority=priority, key=key, rank=rank,
                    casco_count=count, casco_base=base,
                    casco_ids=ids, casco_urgency=merged_urgency)
                return True
            if may_interrupt:
                # Correção 9: interromper não apaga quem espera
                # (normal/low inclusive -- menu/item não somem
                # porque um urgente falou); mesmo key é
                # substituído e repeat de casco obsoleto sai.
                # Normal pulado conta o salto (anti-starvation).
                keep = []
                for item in items:
                    if item.get("key") == key \
                            or (item.get("casco_repeat")
                                and key == "casco_incoming"):
                        continue
                    if item.get("priority") in ("normal", "low"):
                        item["_bypassed"] = \
                            item.get("_bypassed", 0) + 1
                    keep.append(item)
                self._speech_queue_store(keep)
                self._speak_now(
                    text, interrupt=True, force=force,
                    priority=priority, key=key, rank=rank,
                    casco_count=1,
                    casco_base=self._casco_base_text(text),
                    casco_ids=(casco_id,),
                    casco_urgency=urgency)
                return True
            # Não pode interromper: espera na fila segura. Casco
            # passa na frente dos não-cascos (ameaça primeiro);
            # os demais entram atrás, sem apagar ninguém.
            return self._queue_speech_pending({
                "text": text, "priority": "urgent", "key": key,
                "at": now, "force": force, "rank": rank,
                "max_age": urgent_max_age,
                "casco_count": 1,
                "casco_base": self._casco_base_text(text),
                "casco_ids": (casco_id,),
                "casco_urgency": urgency},
                front=(key == "casco_incoming"))
        if not self._speech_is_busy(now) \
                and not self._speech_queue_items():
            self._speak_now(text, interrupt=False, force=force,
                            priority=priority, key=key, max_age=max_age)
            return True
        # Correção 9: normal/low esperam atrás de urgente
        # pendente em vez de serem descartados (menu principal
        # após sair do online com casco pendente, item atrás do
        # raio). A fila ordena e o overflow protege o essencial;
        # max_age não corre atrás da fila (renovação capada).
        return self._queue_speech_pending({
            "text": text, "priority": priority, "key": key,
            "at": now, "force": force, "max_age": max_age,
            "rank": self._urgent_rank(key, force)})


    def speak_throttled(self, key, text, interval, priority="normal",
                        max_age=4.0):
        """Fala no máximo uma vez por ``interval`` segundos por chave.

        Correção 9 (spam/memória): chave capada em 64 chars e o
        mapa de últimas falas tem teto de 64 chaves (a mais
        antiga sai) -- spam de chaves distintas não cresce sem
        fim. Atualizar o pendente throttlado renova a idade só
        até 2 s após a primeira chegada (cauda capada): texto
        novo vale, mas o aviso não fica vivo para sempre
        empurrando o próprio ``max_age`` a cada chamada.
        """
        key = str(key)[:64]
        interval = _safe_float(interval, 0.0, lo=0.0, hi=3600.0)
        now = time.monotonic()
        last_by_key = getattr(self, "_speech_last_by_key", None)
        if not isinstance(last_by_key, dict):
            last_by_key = self._speech_last_by_key = {}
        if now - last_by_key.get(key, -1e9) < interval:
            # Mesmo throttlado, um aviso normal atualiza o pendente da
            # mesma chave (vale o valor mais novo, ex.: posição),
            # esteja ele na frente ou atrás na fila segura.
            for pending in self._speech_queue_items():
                if pending.get("key") == key:
                    pending["text"] = _cap_speech_text(text)
                    first_at = pending.get(
                        "_first_at", pending.get("at", now))
                    pending["_first_at"] = first_at
                    pending["at"] = min(now, first_at + 2.0)
                    break
            return False
        last_by_key[key] = now
        while len(last_by_key) > _SPEECH_LAST_KEY_CAP:
            oldest = min(last_by_key, key=last_by_key.get)
            del last_by_key[oldest]
        self.speak(text, interrupt=(priority == "urgent"),
                   priority=priority, key=key, max_age=max_age)
        return True

    def _flush_pending_speech(self):
        """Fala o pendente quando a voz libera; descarta se envelheceu.

        Correção 8 da 5A: a fila segura atrás do pendente é
        promovida item a item (pendente expirado não bloqueia o
        próximo) e nenhum pendente corta a frase do casco
        falando antes dela terminar -- o piso de 55% cortaria
        justamente a palavra da direção na frase fundida longa.

        Correção 9: expiração varre a fila inteira (countdown
        velho atrás de outro pendente também sai, sem falar
        número velho); ``max_age`` de urgente/normal já vem
        renovado pelo tempo bloqueado atrás de fala/fila
        (teto de renovação), então triple casco+raio+volta+
        fora da pista fala inteiro em ordem; repeat sem id
        respeita ``not_before`` (0,55 s); pendente preservado
        com a acessibilidade desligada pausa (não é descartado
        no flush) e só expira após o teto de pausa -- pedido
        ``force`` atrás dele (F3) ainda fala.
        """
        now = time.monotonic()
        items = self._speech_queue_items()
        if not items:
            self._speech_queue_store([])
            return
        paused = (not self.accessibility_on
                  and getattr(self, "_speech_paused_at", None)
                  is not None)
        fresh = []
        for item in items:
            if item.get("key") == "menu_description" and \
                    getattr(self, "state", None) in (
                        ST_RACE, ST_ONLINE_RACE, ST_FINISHED,
                        ST_ONLINE_FINISHED, ST_LOBBY):
                continue  # descrição de menu nunca fala na corrida
            age = now - item.get("at", now)
            max_age = _safe_float(item.get("max_age"), 4.0,
                                  lo=0.0, hi=3600.0)
            # Correção 10: teto absoluto por tipo -- renovação
            # por espera e pausa do toggle não mantêm aviso
            # direcional/raio velho vivo (fora da pista a
            # 5,05 s do triple passa; a >6 s expira). Pausa do
            # toggle também é por tipo (raio 3 s, menu 60 s).
            absolute = _SPEECH_ABSOLUTE_MAX_AGE.get(item.get("key"))
            if absolute is not None and age > absolute and not (
                    paused and not item.get("force")
                    and age <= absolute + _SPEECH_PAUSE_CAP_BY_KEY.get(
                        item.get("key"), _SPEECH_PAUSE_CAP)):
                continue
            if age > max_age and not (
                    paused and not item.get("force")
                    and item.get("key") != "countdown"
                    and age <= max_age
                    + _SPEECH_PAUSE_CAP_BY_KEY.get(
                        item.get("key"), _SPEECH_PAUSE_CAP)):
                continue  # expirado: sai sem bloquear os demais
            fresh.append(item)
        items = fresh
        self._speech_queue_store(items)
        if not items:
            return
        # Cabeça da fila; com a acessibilidade desligada e fila
        # pausada, só pedido force fala (os demais esperam o
        # religar ou expirar pelo teto de pausa).
        pending = None
        for item in items:
            if paused and not item.get("force"):
                continue
            pending = item
            break
        if pending is None:
            return
        if now < _safe_float(pending.get("not_before"), 0.0,
                             lo=0.0, hi=1e12):
            return  # repeat sem id: ainda não deu 0,55 s
        if pending.get("priority") == "urgent":
            # Esperou o piso do urgente anterior: agora interrompe,
            # mesmo que a estimativa da fala anterior ainda não acabou.
            # Correção 2 da 5A: posto MAIOR interrompe após 0,55 s
            # do início da fala atual também no flush -- antes o
            # flush só olhava o piso (0,9-1,5 s) e o aviso de casco
            # chegando durante fala de curva/fora-da-pista só
            # começava a ~1,0 s, com o acerto a 1,1 s.
            started = getattr(self, "_speech_started_at", 0.0)
            higher_rank_ready = (
                pending.get("rank", 0)
                > getattr(self, "_speech_current_rank", 0)
                and now - started >= 0.55)
            # Correções 3/8 da 5A: casco pendente também interrompe
            # status/item_query/repeat/menu/countdown/finished e
            # um segundo casco após 0,55 s, no flush e não só na
            # chegada (começa a <=0,6 s da chegada).
            if (pending.get("key") == "casco_incoming"
                    and getattr(self, "_speech_current_key", None)
                    in ("status", "item_query", "repeat", "menu",
                        "countdown", "finished", "casco_incoming")
                    and now - started >= 0.55):
                higher_rank_ready = True
            # Pendente NÃO corta o casco falando: protegido
            # (Tab/F3/menu/countdown) e posto menor (raio/volta/
            # fora da pista preservados pela correção 8) esperam
            # a frase do casco terminar (estimativa de fala).
            if (getattr(self, "_speech_current_key", None)
                    == "casco_incoming"
                    and pending.get("key") != "casco_incoming"
                    and self._speech_is_busy(now)
                    and (pending.get("key")
                         in self._CASCO_PROTECTED_FROM
                         or (pending.get("rank", 0) < 78
                             and not pending.get("force")))):
                return
            if not higher_rank_ready \
                    and now < getattr(self, "_speech_floor_until", 0.0) \
                    and self._speech_is_busy(now):
                return
        elif self._speech_is_busy(now):
            return
        items = [item for item in self._speech_queue_items()
                 if item is not pending]
        self._speech_queue_store(items)
        if not pending.get("force") and not self.accessibility_on:
            # Sem pausa registrada (desligou por outro caminho):
            # pendente velho não fala; com pausa, já retornamos
            # acima sem descartar.
            return
        self._speak_now(pending["text"], interrupt=True,
                        force=pending.get("force", False),
                        priority=pending.get("priority"),
                        key=pending.get("key"),
                        max_age=pending.get("max_age"),
                        rank=pending.get("rank"),
                        casco_count=pending.get("casco_count", 1),
                        casco_base=pending.get("casco_base"),
                        casco_ids=pending.get("casco_ids", ()),
                        casco_urgency=pending.get("casco_urgency"))

    def _repeat_last_speech(self):
        """F3: repete a última fala (consulta barata, padrão audiogame).

        Com a acessibilidade desligada vai com ``force=True``:
        dá para reouvir a última fala — em especial o anúncio de
        desligamento com o caminho de recuperação (F2 religa).
        Ligada, sem force (correção 10): spam de F3 não derrota
        o anti-starvation do normal envelhecido. É um pedido
        explícito do jogador, não um anúncio automático.
        Tab continua sendo a consulta de posição/volta.
        """
        force = not self.accessibility_on
        text = getattr(self, "_last_speech_text", "")
        if text:
            self.speak(text, priority="urgent", key="repeat",
                       force=force)
        else:
            self.speak("Nada para repetir ainda. F3 repete a última "
                       "fala e F4 cala a fala. F2 liga e desliga a "
                       "acessibilidade.", priority="urgent",
                       key="repeat", force=force)

    def _silence_speech(self):
        """F4: cala a fala atual e descarta o pendente do cliente.

        Não apaga a última fala: F3 continua podendo repeti-la. O aviso
        visual confirma para quem enxerga; quem não enxerga ouve a fala
        parar, que é a própria confirmação.
        """
        self._speech_pending = None
        self._speech_pending_queue = []
        self._speech_paused_at = None
        self._clear_speech_current_state()
        stop = getattr(self.speech, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                pass
        self._notice_text = "Fala calada. F3 repete a última fala."
        self._notice_until = time.monotonic() + 2.5

    @staticmethod
    def _casco_warning_text(data, view_lateral=0.0):
        """Frase do casco com a DIREÇÃO DE FUGA (correção 4).

        Antes: "Mude de lado! Casco atrás, à direita!" -- quem
        fugia para o lado do casco acertava. Agora a ação nomeia
        o lado certo: "Fuja para a esquerda! Casco atrás!"
        (escape_side vem do race.py; sem ele, deriva do lado do
        casco; no centro, o lado com mais pista).
        """
        data = data if isinstance(data, dict) else {}
        # Correção 10: marco/distância negativos são
        # desconhecidos (reserva de 40 m, "vindo atrás"), nunca
        # clampados a 0 = "colado".
        mark = _safe_float(data.get("mark")
                           or data.get("distance"), None, hi=1e6)
        if mark is None or mark < 0:
            mark = 40.0
        escape = data.get("escape_side")
        if escape == "centro":
            # Sem lado seguro (correção 5 da 5A): frase honesta,
            # nunca mandar para a borda sem saída. Frear não
            # ajuda (o cap dinâmico acompanha); acelerar e
            # segurar a linha é a melhor chance, escudo bloqueia.
            if mark <= 18.0:
                return "Segure a linha e acelere! Casco colado!"
            return "Segure a linha e acelere! Casco atrás!"
        if escape not in ("esquerda", "direita"):
            lateral = _safe_float(view_lateral, 0.0)
            side = str(data.get("side") or "centro")
            if abs(lateral) >= 0.65:
                # Perto da borda, a fuga é para o centro mesmo
                # sem escape_side do servidor (snapshot antigo).
                escape = "esquerda" if lateral > 0 else "direita"
            elif side == "direita":
                escape = "esquerda"
            elif side == "esquerda":
                escape = "direita"
            else:
                escape = "direita" if lateral <= 0 else "esquerda"
        if mark <= 18.0:
            return f"Fuja para a {escape} agora! Casco colado!"
        if mark <= 35.0:
            return f"Fuja para a {escape}! Casco atrás!"
        return f"Fuja para a {escape}! Casco vindo atrás!"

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

    def _music(self, name, force=False):
        """Música real de abertura/menu (baixa, com ducking sob a voz).

        Só a chamada: ganho, ducking, volume/mudo (``fx_volume``) e
        fade são do ``SoundBank.play_music`` em audio.py.
        ``force=True`` é a transição explícita (menu principal
        depois de resultado/pausa): sem ele o guarda do audio.py
        absorvia o pedido e a música principal nunca voltava
        (Etapa 5B). Banco antigo sem ``force`` recebe a chamada
        duas vezes -- a segunda consome o guarda.
        """
        method = getattr(self.sounds, "play_music", None)
        if callable(method):
            try:
                if force:
                    try:
                        return method(name, force=True)
                    except TypeError:
                        method(name)
                        return method(name)
                return method(name)
            except Exception:
                return False
        return False

    def _music_stop(self):
        method = getattr(self.sounds, "stop_music", None)
        if callable(method):
            try:
                return method()
            except Exception:
                return False
        return False

    def play_positional(self, name, rel_distance=0.0, rel_lateral=0.0,
                        volume=1.0, rel_velocity=None, object_id=None):
        """Toca ``name`` posicionado (áudio 3D) em relação ao jogador.

        ``rel_distance``: metros à frente (positivo) ou atrás
        (negativo); ``rel_lateral``: lateral do outro menos a do
        jogador (negativo = à esquerda); ``rel_velocity``: velocidade
        radial em m/s, positiva aproximando (Doppler); ``object_id``
        identifica o objeto para o rastreio por objeto do audio.py.
        Usa
        ``SoundBank.play_positional`` adaptando-se à assinatura real;
        se o método não existir, cai para ``play(name, pan=...)`` com
        volume atenuado pela distância. Com a acessibilidade desligada
        vira efeito básico centrado, sem posicionamento.
        """
        rel_distance = _safe_float(rel_distance, 0.0,
                                   lo=-1e6, hi=1e6)
        rel_lateral = _safe_float(rel_lateral, 0.0)
        # Contrato do áudio posicional (Etapa 5C): diferença de
        # lateral da física, até ~+-2 (bordas opostas) -- o pan por
        # rumo do audio.py converte para metros; limitar a +-1
        # aqui apagava metade da separação real entre os karts.
        rel_lateral = max(-2.0, min(2.0, rel_lateral))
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
                "rel_velocity": rel_velocity,
                "relative_velocity": rel_velocity,
                "velocity": rel_velocity,
                "object_id": object_id, "object": object_id,
                "id": object_id,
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

    def _opponent_sound_allowed(self, key, per_key_interval=6.0,
                                global_interval=2.5):
        """Teto compartilhado dos sons de oponente (correção 5).

        Antes só ``opponent_item`` tinha cooldown: o drift-boost
        de oponente soava 9-23x/corrida sem cooldown (gate de
        70 m fora da conta declarada), o óleo de oponente soava
        duas vezes no mesmo frame (item + poça) e spin/shield de
        oponente somavam sem teto -- total audível 2-4x o
        declarado (14-27/corrida nos gamers). Agora TODOS os
        opponent_* de evento passam por este teto: cooldown por
        (oponente, categoria) e cooldown global compartilhado
        entre categorias. O harness (tools/balance_etapa1.py)
        conta todos com as mesmas regras.
        """
        now = time.monotonic()
        cooldowns = getattr(self, "_opponent_sound_cooldowns", None)
        if cooldowns is None:
            cooldowns = self._opponent_sound_cooldowns = {}
        if len(cooldowns) > 256:
            cooldowns.clear()  # chave hostil não acumula sem fim
        if isinstance(key, tuple):
            key = tuple(str(part)[:64] for part in key)
        if now - cooldowns.get(key, -1e9) < per_key_interval:
            return False
        if now - getattr(self, "_opponent_sound_last",
                         -1e9) < global_interval:
            return False
        cooldowns[key] = now
        self._opponent_sound_last = now
        return True

    def _whoosh_budget_allowed(self, now, passing):
        """Orçamento da cama: janela móvel de 60 s (correção 7).

        Não registra o disparo (quem chama registra em
        ``_whoosh_times`` ao tocar); só poda a janela e decide.
        Passagem real pode usar a reserva (teto 8); presença
        perto sem cruzar para no teto 5 da janela.
        """
        times = getattr(self, "_whoosh_times", None)
        if times is None:
            times = self._whoosh_times = []
        cutoff = now - _WHOOSH_WINDOW_S
        while times and times[0] <= cutoff:
            times.pop(0)
        cap = _WHOOSH_WINDOW_CAP if passing \
            else _WHOOSH_WINDOW_CAP_NEAR
        return len(times) < cap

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

    def _curve_hold_due(self, cue, now):
        """Pulso de permanência vencido nesta curva (Juan 2).

        Ritmo de 0,70 s, troca de lado antecipa com piso de
        0,29 s e nenhum pulso nasce colado em outro bip de
        orientação. Correção/anúncio não apagam mais o relógio:
        em curva encadeada o pulso continua existindo.
        """
        current = cue.get("current_curve")
        if not isinstance(current, (int, float)) or current == 0:
            current = cue.get("curve") or 0.0
        if not current:
            return False
        side = 1 if current > 0 else -1
        since_hold = now - getattr(self, "_curve_hold_last", 0.0)
        hold_side = getattr(self, "_curve_hold_side", 0)
        due = since_hold >= 0.69 or (
            hold_side and side != hold_side and since_hold >= 0.29)
        separated = now - getattr(
            self, "_last_guidance_beep_last", -1e9) >= 0.29
        return bool(due and separated)

    def _play_curve_hold(self, cue, now):
        current = cue.get("current_curve")
        if not isinstance(current, (int, float)) or current == 0:
            current = cue.get("curve") or 0.0
        side = 1 if current > 0 else -1
        strength = max(0.0, min(1.0, abs(float(current))))
        self._curve_hold_last = now
        self._curve_hold_side = side
        self._last_guidance_beep_last = now
        self.play(
            "curve_hold",
            pan=side * (0.45 + 0.45 * strength),
            volume=0.50 + 0.30 * strength)

    def _update_guidance_audio(self, view, now):
        """Orientação contínua: curva por proximidade e fora da pista.

        Hierarquia de bipes (Etapa 5B, teste do Juan), do mais
        urgente ao fundo: bip rápido de correção = vire agora
        para o lado do bip; bip espaçado = curva chegando,
        prepare-se; dentro da curva e na linha, pulso grave
        contínuo (curve_hold, a cada 0,70 s -- ritmo fora da
        faixa da correção, 0,34-0,55 s, e ~40% menos pulsos
        por volta que os 0,45 s originais) do lado da curva =
        você está nela e esse é o sentido dela, sem depender só
        da voz; pluck duplo centrado (curve_end) em toda saída =
        curva completa. Troca de lado do bip rápido = corrija;
        curvas médias também orientam. Fora da pista com som
        contínuo panoramizado para o lado de voltar e voz dizendo
        o lado. Só com acessibilidade ligada.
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
            # Reentrada também tem throttle: sair/entrar/sair na borda
            # do asfalto não pode virar uma metralhadora de urgentes.
            if not self._was_offroad \
                    and now - self._last_offroad_speech >= 3.5:
                self._last_offroad_speech = now
                self.speak(f"Fora da pista! Vire para a {side_word} "
                           "para voltar!", priority="urgent",
                           key="offroad")
            elif self._was_offroad \
                    and now - self._last_offroad_speech >= 4.0:
                self._last_offroad_speech = now
                self.speak(f"Vire para a {side_word}!", priority="urgent",
                           key="offroad")
        elif self._was_offroad:
            self.play("back_on_track")
            self.speak_throttled("back_on_track", "De volta à pista.",
                                 6.0, priority="low")
        self._was_offroad = offroad

        # Zebra/borda (Etapa 5C, ponto 3 do Juan; lição do Top
        # Speed: vibração nos 5% extremos): nos últimos metros do
        # asfalto (|lateral| 0,80..1,0, ainda DENTRO), ronco agudo
        # e baixo do lado da borda a cada 0,55 s, crescendo com a
        # penetração. É a referência de borda que faltava: centro
        # = silêncio de zebra + motor centrado, perto da borda =
        # zebra daquele lado, fora = ronco grave panoramizado para
        # o lado de VOLTAR. Sem ela, a pista parecia pequena
        # porque a borda só existia no som depois de já ter saído.
        if not offroad and abs(lateral) >= 0.80 \
                and abs(view.get("speed") or 0.0) > 8.0:
            if now - getattr(self, "_edge_rumble_last", 0.0) >= 0.55:
                self._edge_rumble_last = now
                penetration = min(1.0, (abs(lateral) - 0.80) / 0.20)
                edge_side = 1.0 if lateral > 0 else -1.0
                self.play(
                    "edge_rumble",
                    pan=edge_side * (0.55 + 0.35 * penetration),
                    volume=0.35 + 0.40 * penetration)

        # Bipes de orientação vêm do cue_state da simulação, em
        # malha fechada: bip rápido (<= 0,55 s) de um lado = vire
        # para esse lado agora; bip espaçado = curva chegando
        # daquele lado, prepare-se; beep_interval None = silêncio,
        # solte o volante (está na linha); lado trocou = corrija.
        # Antes o bip repetia o lado da curva a curva inteira e
        # segurar a tecla jogava o kart para fora pelo lado de
        # dentro (relato de teste real). Fim de curva pelo in_curve
        # do mesmo estado (curva atual de verdade, média ou forte).
        cue = self._cue_state(view)
        if cue is None:
            return
        in_curve = bool(cue.get("in_curve"))
        ahead = cue.get("distance")
        # Curva completa (Etapa 5B): o sinal sonoro toca em TODA
        # saída de curva média/forte de verdade (>= 0,8 s dentro
        # dela, anti-flicker de borda; teto de um a cada 0,8 s --
        # o teto original de 2 s engolia a segunda saída de uma
        # chicane rápida, e o anti-flicker de 0,8 s dentro da
        # curva já impede o sinal dobrado na mesma borda).
        # Antes ele exigia também sem anúncio e próxima curva a
        # >70 m -- em curva encadeada o fim nunca soava e o
        # jogador dependia só da voz. A FRASE "reta à frente" é
        # que continua condicionada: com curva logo à frente ela
        # seria falsa, mas o pluck de "curva completa" não é.
        if in_curve and not self._was_in_curve:
            self._in_curve_since = now
            # Entrada na curva: sem correção/anúncio pendentes o
            # primeiro pulso sai já; com bip pendente, o pulso
            # entra no ritmo de 0,70 s sem dobrar com ele.
            self._curve_hold_last = 0.0 \
                if cue.get("beep_interval") is None else now
        if self._was_in_curve and not in_curve:
            since = getattr(self, "_in_curve_since", None)
            self._in_curve_since = None
            if since is not None and now - since >= 0.5 \
                    and now - getattr(self, "_curve_end_last",
                                      0.0) >= 0.5:
                self._curve_end_last = now
                self.play("curve_end", volume=1.0)
                if not cue.get("guidance_announcing") \
                        and (ahead is None or ahead > 70.0):
                    self.speak_throttled(
                        "curve_end", "Fim da curva, reta à frente.",
                        8.0, priority="low")
        self._was_in_curve = in_curve
        interval = cue.get("beep_interval")
        if interval is None or offroad:
            if in_curve and not offroad \
                    and (view.get("speed") or 0.0) > 3.0 \
                    and self._curve_hold_due(cue, now):
                self._play_curve_hold(cue, now)
            return
        # Lado/magnitude/proximidade da orientação; magnitude agora
        # é urgência da correção (não força da curva). A codificação
        # pan/volume é a mesma que o throttle do áudio decodifica --
        # integração com a mixagem: não mudar a fórmula sem o dev de
        # áudio, senão o ritmo audível deixa de ser monotônico.
        side = cue.get("guidance_side")
        if side not in (-1, 1):
            strength = cue.get("curve") or 0.0
            side = 1 if strength > 0 else -1
        correction_due = not (
            now - self._curve_beep_last < interval
            and side == self._curve_beep_side)
        if cue.get("guidance_announcing") and now < getattr(
                self, "_curve_announce_not_before", 0.0):
            correction_due = False
        hold_due = bool(
            in_curve and not offroad
            and (view.get("speed") or 0.0) > 3.0
            and self._curve_hold_due(cue, now))
        if hold_due and cue.get("guidance_announcing"):
            # Curva encadeada: o pulso da curva atual não some
            # atrás do anúncio da próxima. O anúncio (prepare-se,
            # não ordem) volta 0,30 s depois, sem dobrar os bipes.
            self._play_curve_hold(cue, now)
            self._curve_announce_not_before = now + 0.30
            self._curve_beep_side = side
            return
        if hold_due and not correction_due:
            self._play_curve_hold(cue, now)
            return
        if not correction_due:
            return
        self._curve_beep_last = now
        self._curve_beep_side = side
        magnitude = cue.get("guidance_magnitude")
        if not isinstance(magnitude, (int, float)):
            magnitude = min(1.0, abs(cue.get("curve") or 0.0))
        magnitude = max(0.0, min(1.0, float(magnitude)))
        proximity = cue.get("guidance_proximity")
        if not isinstance(proximity, (int, float)):
            proximity = 1.0 if (ahead or 0) <= 20 else \
                0.8 if (ahead or 0) <= 60 else 0.6
        pan = side * (0.25 + 0.70 * magnitude)
        # Anúncio (prepare-se) e correção (vire agora) têm timbres
        # distintos (Etapa 3A): pluck duplo suave espaçado contra
        # bip único agudo fora da banda do motor.
        self.play("curve_announce" if cue.get("guidance_announcing")
                  else "curve", pan=pan,
                  volume=(0.45 + 0.55 * magnitude)
                  * max(0.0, min(1.0, float(proximity))))
        self._last_guidance_beep_last = now
        if hold_due:
            # Correção urgente e pulso vencido no mesmo quadro:
            # os dois existem (2,6 kHz da ordem, 2,1 kHz da
            # permanência, lados próprios). Antes a correção
            # reiniciava o relógio e, repetindo, apagava o pulso
            # a curva inteira -- o "beep não acontece" do Juan.
            self._play_curve_hold(cue, now)

    def _online_difficulty(self):
        """Dificuldade da sala online (para a orientação por bipes).

        A sala guarda a dificuldade no servidor e o cliente a recebe
        em ``net.room_difficulty``; sem ela (ainda conectando), vale
        a das Configurações. Sem passar a dificuldade, o cue_state
        online orientava sempre como "normal" -- no fácil online a
        deriva prevista era a do normal e o bip corrigia cedo demais.
        """
        net = getattr(self, "net", None)
        difficulty = getattr(net, "room_difficulty", None) \
            if net is not None else None
        if isinstance(difficulty, str) and difficulty:
            return difficulty
        settings = getattr(self, "settings", None)
        return getattr(settings, "difficulty", None) \
            or getattr(self, "selected_difficulty", None) or "normal"

    def _view_vehicle(self, view):
        """Veículo do jogador nesta view (online: o do snapshot).

        A view online já traz o veículo autoritativo do servidor;
        sem ele (snapshot antigo), vale ``_current_vehicle()``
        (escolha salva). Nunca o padrão cego: a orientação online
        de moto tem que usar a segura/freio/direção da moto.
        """
        vehicle = view.get("vehicle") if isinstance(view, dict) else None
        if vehicle is None:
            vehicle = self._current_vehicle()
        return _normalize_vehicle(vehicle)

    def _cue_state(self, view):
        """cue_state da simulação (offline) ou função pura (online)."""
        race = getattr(self, "race", None)
        method = getattr(race, "cue_state", None) \
            if race is not None else None
        try:
            if callable(method):
                return method()
            if _race_mod is not None and hasattr(_race_mod, "cue_state"):
                return _race_mod.cue_state(
                    view["track"], view["distance"], view["speed"],
                    view["lateral"], self._online_difficulty(),
                    vehicle=self._view_vehicle(view))
        except Exception:
            return None
        return None

    #: Intervalo entre repetições do pneu cantando enquanto derrapa.
    #: O skid.ogg tem 1,2 s; repetir a cada 0,9 s mantém o som
    #: contínuo com uma leve sobreposição, sem empilhar canais.
    _SKID_REPEAT_S = 0.9
    #: Janela de repetição online após o evento ``slide``: o snapshot
    #: do servidor não traz o estado ``slide`` do kart, só o evento de
    #: início, então repete por esta janela (offline quem manda é o
    #: ``slide`` real do jogador, quadro a quadro).
    _SKID_ONLINE_WINDOW_S = 2.7

    def _update_skid_audio(self, view, now):
        """Pneu cantando (skid.ogg) repetido enquanto o kart derrapa.

        Offline, ``view["slide"]`` é o estado real da física: repete
        enquanto ele passar do limiar de derrapagem (0,25, o mesmo do
        evento ``slide`` da corrida) e para assim que a aderência
        volta. Online o snapshot não traz ``slide`` (``None``): repete
        dentro da janela aberta pelo evento ``slide``. Volume segue a
        força da derrapagem; o pan (só com acessibilidade) aponta para
        o lado da curva. É som básico do jogo: toca também com a
        acessibilidade desligada, como o motor e a colisão.
        """
        if not view or view.get("race_state") != "racing":
            return
        slide = view.get("slide")
        if slide is not None:
            try:
                slide = float(slide)
            except (TypeError, ValueError):
                slide = 0.0
            if slide <= 0.25:
                return
            strength = min(1.0, slide)
        elif now < getattr(self, "_skid_until", 0.0):
            strength = min(1.0, getattr(self, "_skid_strength", 0.0)
                           or 0.6)
        else:
            return
        if now - getattr(self, "_skid_last", 0.0) < self._SKID_REPEAT_S:
            return
        self._skid_last = now
        pan = 0.0
        if self.accessibility_on:
            try:
                curve = float(view["track"].curve_at(view["distance"]))
            except Exception:
                curve = 0.0
            pan = max(-0.6, min(0.6, curve * 0.6))
        self.play("skid", pan=pan, volume=0.55 + 0.45 * strength)

    def _update_brake_warning(self, view):
        """Tom de freio enquanto acima da segura da curva forte.

        Usa o helper do gameplay (``Race.brake_warning_cue`` offline
        ou ``race.brake_warning_cue(track, ...)`` online) quando ele
        existir; sem helper, silêncio — nunca inventa velocidade
        segura aqui. Pode chamar todo quadro: o mixer coalesce.
        """
        if view.get("race_state") != "racing":
            return
        cue = None
        race = getattr(self, "race", None)
        method = getattr(race, "brake_warning_cue", None) \
            if race is not None else None
        try:
            if callable(method):
                cue = method()
            elif _race_mod is not None and hasattr(
                    _race_mod, "brake_warning_cue"):
                cue = _race_mod.brake_warning_cue(
                    view["track"], view["distance"], view["speed"],
                    view["lateral"], self._online_difficulty(),
                    vehicle=self._view_vehicle(view))
        except Exception:
            cue = None
        if not cue:
            return
        brake = getattr(self.sounds, "brake_warning", None)
        if callable(brake):
            try:
                brake(pan=cue.get("pan", 0.0),
                      urgency=cue.get("urgency", 1.0))
            except Exception:
                pass

    def _update_positional_audio(self):
        """Áudio posicional com teto global (sem parede de ruído).

        ``opponent_pass``: no máximo um whoosh por intervalo global, só
        do oponente mais próximo (passagem ao lado tem prioridade, mas
        também respeita um intervalo mínimo). Motores posicionais: só
        os 3 oponentes mais próximos. Caixa de item: ping na
        lateral real da próxima caixa (cue_state), ritmo pela
        proximidade. Óleo à frente é avisado só pelo evento
        oil_ahead da simulação, nunca por polling aqui.
        """
        if self.state not in (ST_RACE, ST_ONLINE_RACE):
            return
        # Etapa 5B: já terminei online (aguardando os outros) --
        # nenhum som de carro pode renascer pelo polling; o fim
        # da MINHA corrida para motores/pings na hora.
        if getattr(self, "_online_i_finished", False):
            return
        view = self._race_view()
        if not view or view.get("race_state") == "countdown":
            return
        if view.get("race_state") == "finished":
            # Estado final sem evento tratado (snapshot/evento
            # perdido): para os motores posicionais em vez de
            # continuar atualizando oponente em tela de fim.
            self._stop_positional_engines()
            self._engine_keys_on = set()
            return
        now = time.monotonic()
        # Derrapagem é som básico (fica sem acessibilidade); o resto
        # desta função é orientação posicional de acessibilidade.
        self._update_skid_audio(view, now)
        if not self.accessibility_on:
            return
        self._update_brake_warning(view)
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
            # Correção 6 da 5A (cama): opponent_pass soava
            # 83-127x/corrida (gate 38 m, intervalo 0,45-2,0 s) e
            # mascarava o drift_charging. Gate 22 m (perto/
            # passando; motores posicionais até 60 m seguem dando
            # presença longe) e intervalos 1,0/2,4/4,0 s abaixo.
            if passing or abs(rel_distance) <= 22.0:
                candidates.append((0 if passing else 1,
                                   abs(rel_distance), opponent,
                                   rel_distance, rel_lateral, passing,
                                   str(key)[:64]))
        if candidates:
            candidates.sort(key=lambda entry: (entry[0], entry[1]))
            (_rank, nearest, opponent, rel_distance, rel_lateral,
             passing, whoosh_key) = candidates[0]
            interval = 1.0 if passing else \
                2.4 if nearest < 12.0 else 4.0
            # Cooldown por oponente (8 s): quem anda ao lado por
            # meia volta não vira metrônomo; passagem de verdade
            # (cruzou a linha do jogador) sempre soa.
            by_key = getattr(self, "_whoosh_by_key", None)
            if by_key is None:
                by_key = self._whoosh_by_key = {}
            if len(by_key) > 64:
                by_key.clear()
            if now - self._whoosh_last >= interval and (
                    passing
                    or now - by_key.get(whoosh_key, -1e9) >= 8.0) \
                    and self._whoosh_budget_allowed(now, passing):
                self._whoosh_last = now
                by_key[whoosh_key] = now
                self._whoosh_times.append(now)
                # Velocidade radial: positiva aproximando. À frente,
                # fecha se o jogador é mais rápido; atrás, fecha se
                # o oponente é mais rápido.
                speed_diff = (opponent.get("speed") or 0.0) \
                    - (view.get("speed") or 0.0)
                closing = -speed_diff if rel_distance >= 0 else speed_diff
                self.play_positional(
                    "opponent_pass", rel_distance, rel_lateral,
                    volume=1.0 if passing else 0.7,
                    rel_velocity=closing,
                    object_id=opponent.get("id") or opponent["name"])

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
                # Diferença de lateral real (até ~+-2 nas bordas
                # opostas): o pan por rumo do audio.py precisa da
                # separação em metros, não do valor saturado em 1.
                rel_lateral = max(-2.0, min(
                    2.0, opponent["lateral"] - view["lateral"]))
                # Negativo = ré (timbre próprio no audio.py); acima de
                # 1 = turbo. Não cortar o sinal: a ré precisa soar ré.
                opp_vehicle = _normalize_vehicle(opponent.get("vehicle"))
                opp_top = _vehicle_top_speed(opp_vehicle)
                ratio = max(-0.6, min(1.3, (opponent.get("speed") or 0.0)
                                      / opp_top)) if opp_top else 0.0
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
                    "vehicle": opp_vehicle,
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
        # A caixa real vem do cue_state da simulação
        # (next_item_box: índice, distância à frente e lateral da
        # caixa de verdade). A conta antiga (caixa a cada 400 m,
        # lateral -0,55/0/0,55) mentia na maioria das aproximações.
        # Sem cue, silêncio: nunca inventar caixa.
        cue = self._cue_state(view)
        box = cue.get("next_item_box") if cue else None
        if box and not view.get("item") \
                and view.get("race_state") == "racing":
            ahead = float(box.get("distance") or 0.0)
            if 0 < ahead <= 90.0:
                rel_lateral = float(box.get("lateral") or 0.0) \
                    - view["lateral"]
                # Etapa 5B (Juan: beep de poder baixo e sem dizer
                # a centralização): alinhado com a caixa o ping
                # é outro som, mais agudo/brilhante e centrado
                # (item_aligned) e mais rápido -- "siga em frente
                # que pega". Desalinhado, o ping comum soa do
                # lado para onde virar. Volume cheio em toda a
                # faixa (antes 0,75 longe somava com a lei de
                # distância e o ping sumia sob os motores).
                # Histerese em torno do limiar 0,20 (bem dentro
                # da tolerância de coleta de 0,65): entra
                # alinhado a <=0,16, só sai a >0,24, e troca de
                # caixa reavalia do zero -- na borda exata o ping
                # não alterna de identidade a cada quadro.
                if getattr(self, "_item_aligned_box", None) \
                        != box.get("index"):
                    self._item_aligned_box = box.get("index")
                    self._item_aligned_state = False
                    # Caixa nova alinhada antecipa como antes (o
                    # gate abaixo compara com esta identidade).
                    self._item_ping_aligned = False
                was_aligned = getattr(
                    self, "_item_aligned_state", False)
                if was_aligned:
                    aligned = abs(rel_lateral) <= 0.24
                else:
                    aligned = abs(rel_lateral) <= 0.16
                self._item_aligned_state = aligned
                if aligned:
                    interval = 0.40 if ahead <= 25 else \
                        0.65 if ahead <= 55 else 1.0
                else:
                    interval = 0.50 if ahead <= 25 else \
                        0.80 if ahead <= 55 else 1.15
                # Troca de identidade é informação nova (residual
                # do re-julgamento da 5B): com o relógio
                # compartilhado, alinhar logo depois de um ping
                # desalinhado longe esperava até ~1,0-1,15 s para
                # o primeiro item_aligned -- a 30 m/s a caixa já
                # passou. Gate como o curve_hold: compara com a
                # identidade do ÚLTIMO ping (não com o quadro
                # anterior) e faz clamp do vencimento em
                # último_ping + 0,30 s (piso anti-dobra). A forma
                # anterior subtraía intervalo-0,30 do relógio a
                # cada troca, sem clamp: oscilação sustentada na
                # histerese (troca a cada 0,20 s a 80 m) acumulava
                # a subtração, gerava item_aligned a cada ~0,40 s
                # e o desalinhado nunca soava. Com o gate, voltar
                # à identidade do último ping cancela a
                # antecipação e a oscilação alterna os dois pings
                # sem furar o piso de 0,30 s -- e sem rearmar o
                # vencimento para now+0,30 a cada troca, o que
                # calaria os dois enquanto ela durasse.
                if aligned != getattr(
                        self, "_item_ping_aligned", False):
                    interval = min(interval, 0.30)
                if now - self._item_near_last >= interval:
                    self._item_near_last = now
                    self._item_ping_aligned = aligned
                    self.play_positional(
                        "item_aligned" if aligned else "item_near",
                        # Alinhado soa no centro exato (a promessa
                        # do sinal), não no pan residual da
                        # lateral pequena que ainda está na faixa.
                        ahead, 0.0 if aligned else rel_lateral,
                        volume=1.0,
                        rel_velocity=view.get("speed") or 0.0,
                        object_id=f"item_box:{box.get('index')}")
                if ahead <= 30.0 and abs(rel_lateral) > 0.35 \
                        and self._item_near_box != box.get("index"):
                    self._item_near_box = box.get("index")
                    side_word = "esquerda" if rel_lateral < 0 else "direita"
                    self.speak_throttled(
                        "item_side",
                        f"Caixa de item à {side_word}!", 5.0,
                        priority="low")

        # --- vácuo: vento repetindo e subindo até o impulso ---
        if view.get("slipstream"):
            if now - getattr(self, "_slip_wind_last", 0.0) >= 1.2:
                self._slip_wind_last = now
                rise = min(1.0, float(view.get("slipstream_time")
                                      or 0.0) / 2.0)
                self.play_positional("slipstream", 10.0, 0.0,
                                     volume=0.35 + 0.30 * rise)
        # --- drift: cue periódico de carga + falha ao segurar ---
        if view.get("drifting"):
            if now - getattr(self, "_drift_cue_last", 0.0) >= 0.45:
                self._drift_cue_last = now
                charge = min(1.0, float(view.get("drift_charge")
                                        or 0.0) / 1.90)
                # Nível honesto (correção 4): RMS alvo -14,5 dB
                # a volume cheio. Correção 6: piso 0,55 -> 0,75
                # (presença sob a cama já reduzida; prioridade
                # segue abaixo do bip), até 1,0 com a carga.
                self.play("drift_charging",
                          volume=0.75 + 0.25 * charge)
        elif getattr(self, "_drift_held", False) \
                and view.get("race_state") == "racing":
            # Segurando Shift sem engatar: som curto + motivo
            # falado com throttle (sem spam).
            if now - getattr(self, "_drift_fail_last", 0.0) >= 1.4:
                self._drift_fail_last = now
                self.play("drift_fail", volume=0.9)
                reason = self._drift_fail_reason(
                    view, self._cue_state(view) or {},
                    brake=getattr(self, "_brake_held", False),
                    accelerate=getattr(self, "_accelerate_held", True),
                    steer=getattr(self, "_steer_held", 0.0))
                self.speak_throttled("drift_fail", reason, 7.0,
                                     priority="normal")

        # Óleo à frente: fonte única é o evento oil_ahead da
        # simulação (handler em _handle_race_event). O polling de
        # pools que existia aqui avisava a mesma poça uma segunda
        # vez, com outra frase: removido (v12).

    @staticmethod
    def _drift_fail_reason(view, cue, brake=False, accelerate=True,
                           steer=0.0):
        """Motivo VERDADEIRO do drift não engatar (correção 2 da 5A).

        Antes cooldown/freio/fora-da-pista/rodando/volante contra
        caíam todos em "rápido demais" -- motivo falado falso.
        Ordem: a causa que de fato bloqueia ``want_drift`` na
        física (race.step_kart), da mais impeditiva à mais fina.
        """
        if float(view.get("spin") or 0.0) > 0:
            return "Drift não engata rodando: recupere o controle."
        if abs(float(view.get("lateral") or 0.0)) > 1.0:
            return "Drift não engata fora da pista: volte ao asfalto."
        if float(view.get("drift_cooldown") or 0.0) > 0:
            return ("Drift recarregando: espere o impulso anterior "
                    "passar.")
        if brake:
            return "Drift não engata freando: solte o freio na curva."
        if not accelerate:
            return "Drift não engata sem acelerar: acelere na curva."
        if (view.get("speed") or 0.0) < 16.0:
            return "Drift não engata: devagar demais."
        if not cue.get("in_curve"):
            return "Drift não engata na reta: segure na curva."
        curve = float(cue.get("current_curve") or 0.0)
        # Correção 3 da 5A: faixa 0,30-0,35 orienta como curva
        # (in_curve) mas não carrega drift (mínimo 0,35 da
        # física) -- antes caía em "rápido demais", falso.
        if abs(curve) < 0.35:
            return ("Drift não engata: curva leve demais, segure "
                    "numa curva média ou forte.")
        # Trava da curva: entrou rápido/derrapando e a trava vale
        # a curva inteira, mesmo com a derrapagem já recuperada.
        if view.get("drift_locked") or cue.get("drift_locked"):
            return ("Drift travado nesta curva: você entrou "
                    "rápido demais; freie antes da próxima.")
        if float(view.get("slide") or 0.0) >= 0.15:
            return "Drift não engata derrapando: freie antes."
        if steer * curve < -0.5:
            return ("Drift não engata virando contra a curva: vire "
                    "para dentro dela.")
        return ("Drift não engata: rápido demais para a curva, "
                "freie antes de entrar.")

    def _current_vehicle(self):
        view_vehicle = None
        try:
            view = self._race_view()
            if view:
                view_vehicle = view.get("vehicle")
        except Exception:
            view_vehicle = None
        if view_vehicle is None:
            race = getattr(self, "race", None)
            player = getattr(race, "player", None)
            view_vehicle = getattr(player, "vehicle", None)
        if view_vehicle is None:
            view_vehicle = getattr(self, "selected_vehicle", None) \
                or getattr(getattr(self, "settings", None), "vehicle", None)
        return _normalize_vehicle(view_vehicle)

    def _engine_start(self):
        if not self._engine_on:
            vehicle = self._current_vehicle()
            try:
                self.sounds.start_engine(vehicle=vehicle)
            except TypeError:
                try:
                    self.sounds.start_engine()
                except Exception:
                    pass
            except Exception:
                pass
            self._engine_on = True

    def _stop_positional_engines(self):
        method = getattr(getattr(self, "sounds", None),
                         "stop_positional_engines", None)
        if callable(method):
            try:
                method()
            except Exception:
                pass

    def _engine_stop(self):
        self._stop_positional_engines()
        self._engine_keys_on = set()
        # Loops de estado (skid/offroad) param junto (Etapa 5B):
        # fim de corrida/pausa não deixa som de carro vazando
        # para resultado/menu esperando o watchdog.
        stop_loops = getattr(getattr(self, "sounds", None),
                             "stop_state_loops", None)
        if callable(stop_loops):
            try:
                stop_loops()
            except Exception:
                pass
        if getattr(self, "_engine_on", False):
            try:
                self.sounds.stop_engine()
            except Exception:
                pass
            self._engine_on = False

    def _engine_update(self, speed, lateral=0.0):
        # Defesa em profundidade: já terminei online e aguardo
        # os outros -- nenhum caminho (snapshot, polling) religa
        # o motor. O escopo é só online: a flag é resetada a
        # cada largada e nunca pode calar a corrida offline.
        if self.state == ST_ONLINE_RACE \
                and getattr(self, "_online_i_finished", False):
            return
        # Razão com sinal: negativa na ré (o audio.py tem timbre de
        # engrenagem de ré até -0,6), acima de 1 no turbo.
        vehicle = self._current_vehicle()
        top_speed = _vehicle_top_speed(vehicle)
        ratio = max(-0.6, min(1.3, (speed or 0.0) / top_speed)) \
            if top_speed else 0.0
        # O motor é som básico do jogo (fica sempre); a panorâmica pela
        # lateral é ajuda de acessibilidade e some com ela desligada.
        # Etapa 5C: lateral*0,75 (era 0,6) com o fator 0,55 do
        # audio.py -- referência lateral contínua legível (centro
        # 0, borda da banda de orientação 0,50 -> pan efetivo
        # 0,50*0,75*0,55 ~0,21, borda da pista ~0,41; correção do
        # juiz de acessibilidade: a primeira versão dizia 0,26,
        # que seria a banda em 0,62), sem sumir num ouvido só.
        pan = max(-0.85, min(0.85, (lateral or 0.0) * 0.75)) \
            if self.accessibility_on else 0.0
        try:
            self.sounds.update_engine(ratio, pan, vehicle=vehicle)
        except TypeError:
            try:
                self.sounds.update_engine(ratio, pan)
            except TypeError:
                try:
                    self.sounds.update_engine(ratio)
                except Exception:
                    pass
            except Exception:
                pass
        except Exception:
            pass

    # -- menus ---------------------------------------------------------------
    def _set_menu(self, state, menu, announce=True):
        self.state = state
        self.menu = menu
        # Música por tela: intro/logo na pergunta de acessibilidade da
        # primeira abertura (até ela ser respondida); loop discreto e
        # mais baixo do menu nas demais telas de menu/pausa/resultado.
        # Na abertura de quem já respondeu, o intro segura alguns
        # segundos (ver run/_update) antes de virar música de menu.
        if state == ST_ACCESSIBILITY:
            self._music("intro")
        elif state in (ST_PAUSE, ST_FINISHED, ST_ONLINE_FINISHED):
            # Pausa mantém o tema da corrida e resultado tem o seu:
            # não pedir música de menu por cima (máquina de estados
            # do audio.py absorveria, mas o pedido nem sai daqui).
            pass
        elif time.monotonic() >= self._intro_music_until:
            # Menu principal/online é transição explícita: força
            # a música principal mesmo vindo de resultado/pausa
            # (o guarda do audio.py absorvia e ela nunca voltava).
            self._music("menu",
                        force=state in (ST_MAIN, ST_ONLINE))
        self._menu_description_pending = None
        if announce and menu is not None:
            # key="menu": posto 82 interrompe já e substitui o
            # anúncio de menu pendente (correção Juan 4: sem a
            # chave, cada seta enfileirava atrás da anterior e o
            # item final começava segundos depois).
            self.speak(self._menu_announcement(menu), key="menu")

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

    def _preview_vehicle_engine(self, vehicle):
        """Toca ~1,1 s do motor do veículo focado (Etapa 5D).

        Só no menu de veículo e sem ligar o motor da corrida: o
        prazo é conferido em ``_update_vehicle_preview`` e qualquer
        saída da tela para o som, para o loop nunca vazar para a
        dificuldade, o menu ou a corrida. Quem chama garante que
        não há fala por cima (ver ``_focus_vehicle_item``): preview
        sob a ficha longa, duckado pela voz, era inaudível.
        """
        vehicle = _normalize_vehicle(vehicle)
        try:
            self.sounds.start_engine(vehicle=vehicle)
        except TypeError:
            try:
                self.sounds.start_engine()
            except Exception:
                return False
        except Exception:
            return False
        try:
            self.sounds.update_engine(0.55, 0.0, vehicle=vehicle)
        except TypeError:
            try:
                self.sounds.update_engine(0.55, 0.0)
            except Exception:
                pass
        except Exception:
            pass
        self._vehicle_preview_vehicle = vehicle
        self._vehicle_preview_until = time.monotonic() + 1.1
        return True

    def _stop_vehicle_preview(self):
        """Cancela sequência pendente e para o preview se tocando."""
        self._vehicle_preview_pending = None
        if getattr(self, "_vehicle_preview_until", 0.0):
            self._vehicle_preview_until = 0.0
            self._vehicle_preview_vehicle = None
            if not getattr(self, "_engine_on", False):
                try:
                    self.sounds.stop_engine()
                except Exception:
                    pass

    def _focus_vehicle_item(self, item, title=False, interrupt=True):
        """Foco num veículo: nome curto -> motor -> ficha (1ª vez).

        Correção dos juízes da 5D: antes a ficha longa falava e o
        preview começava junto, enterrado sob a fala/duck. Agora o
        nome curto fala primeiro, o preview só entra quando a fala
        cala (``_update_vehicle_preview``) e a ficha completa vem
        DEPOIS do motor, só na primeira vez que o veículo é focado
        na sessão. Refoco anuncia só nome/salvo + como repetir
        (tecla I), sem repetir a ficha inteira. Mover/confirmar/
        voltar cancela o que estiver pendente ou tocando.
        """
        self._stop_vehicle_preview()
        vehicle = _normalize_vehicle(getattr(item, "value", None))
        label = getattr(item, "label", "") or _vehicle_label(vehicle)
        description = str(getattr(item, "description", "") or "")
        saved = "veículo salvo" in description.lower()
        heard = vehicle in getattr(self, "_vehicle_ficha_heard", set())
        short = f"{label}."
        if saved:
            short += " Veículo salvo."
        if title:
            short = f"Escolha o veículo. {short}"
        if heard:
            short += " Aperte I para ouvir a ficha completa."
        self.speak(short, interrupt=interrupt, key="menu")
        self._vehicle_preview_pending = {
            "vehicle": vehicle,
            # Ficha só depois do preview e só na primeira vez.
            "ficha": None if heard else (description or label),
            "phase": "wait_speech",
            # Piso: mesmo se o backend disser que calou cedo, o
            # nome curto termina antes do motor entrar.
            "at": time.monotonic() + min(
                2.5, self._speech_estimate(short)),
        }

    def _repeat_vehicle_ficha(self):
        """Tecla I no menu de veículo: ficha completa e depois motor."""
        item = getattr(self.menu, "current", None)
        if item is None:
            return
        self._stop_vehicle_preview()
        vehicle = _normalize_vehicle(getattr(item, "value", None))
        description = str(getattr(item, "description", "") or "")
        label = getattr(item, "label", "") or _vehicle_label(vehicle)
        text = description or label
        self.speak(text, key="menu")
        heard = getattr(self, "_vehicle_ficha_heard", None)
        if heard is None:
            heard = self._vehicle_ficha_heard = set()
        heard.add(vehicle)
        self._vehicle_preview_pending = {
            "vehicle": vehicle, "ficha": None, "phase": "wait_speech",
            "at": time.monotonic() + min(
                12.0, self._speech_estimate(text)),
        }

    def _update_vehicle_preview(self, now):
        """Avança a sequência do preview; chamado todo quadro."""
        if self.state != ST_VEHICLE:
            if getattr(self, "_vehicle_preview_pending", None) \
                    or getattr(self, "_vehicle_preview_until", 0.0):
                self._stop_vehicle_preview()
            return
        pending = getattr(self, "_vehicle_preview_pending", None)
        if pending is None:
            if getattr(self, "_vehicle_preview_until", 0.0) \
                    and now >= self._vehicle_preview_until:
                self._stop_vehicle_preview()
            return
        if pending["phase"] == "wait_speech":
            # Sem acessibilidade não há fala para enterrar o motor:
            # preview imediato. Com fala, espera calar de verdade
            # (backend/estimativa) -- é o que tira o duck de cima.
            if self.accessibility_on and (
                    now < pending["at"] or self._speech_is_busy(now)):
                return
            if self._preview_vehicle_engine(pending["vehicle"]):
                pending["phase"] = "playing"
            else:
                pending["phase"] = "playing"
                self._vehicle_preview_until = now
            return
        # phase == "playing": motor soando sozinho; ao expirar,
        # para e só então a ficha fala (nunca os dois juntos).
        if now < getattr(self, "_vehicle_preview_until", 0.0):
            return
        ficha = pending.get("ficha")
        vehicle = pending["vehicle"]
        self._vehicle_preview_pending = None
        self._vehicle_preview_until = 0.0
        self._vehicle_preview_vehicle = None
        if not getattr(self, "_engine_on", False):
            try:
                self.sounds.stop_engine()
            except Exception:
                pass
        if ficha:
            heard = getattr(self, "_vehicle_ficha_heard", None)
            if heard is None:
                heard = self._vehicle_ficha_heard = set()
            heard.add(vehicle)
            self.speak(ficha, key="menu")

    def _speak_menu_item(self, item):
        """Rótulo já, descrição só se o foco descansar (Juan 4).

        Navegar rápido ouve só os rótulos, cada um interrompendo
        o anterior (key="menu"); parar ~0,7 s num item fala a
        descrição dele. Antes rótulo+descrição longa iam juntos
        sem chave e acumulavam na fila a cada seta.
        """
        label = getattr(item, "label", "") or ""
        description = str(getattr(item, "description", "") or "")
        self.speak(label, key="menu")
        self._menu_description_pending = (
            {"text": description,
             "at": time.monotonic() + 0.7,
             "label": label,
             "state": getattr(self, "state", None),
             "action": getattr(item, "action", None)}
            if description else None)

    def _update_menu_description(self, now):
        pending = getattr(self, "_menu_description_pending", None)
        if not pending or now < pending["at"]:
            return
        self._menu_description_pending = None
        # Descrição adiada nunca vaza para fora do menu onde o
        # foco descansou (juiz 93: confirmar e entrar na corrida
        # ouvia a descrição do item no meio da largada).
        if getattr(self, "state", None) != pending.get("state"):
            return
        if getattr(self, "state", None) in (
                ST_RACE, ST_ONLINE_RACE, ST_FINISHED,
                ST_ONLINE_FINISHED, ST_LOBBY):
            return
        item = getattr(getattr(self, "menu", None), "current", None)
        if item is None:
            return
        if getattr(item, "label", "") != pending["label"] or \
                getattr(item, "action", None) != pending["action"]:
            return  # foco já saiu: descrição velha não fala
        if self._speech_is_busy(now):
            # Não enfileira: descrição na fila vazava para a
            # corrida se o estado mudasse antes do flush (juiz
            # 94). Espera o foco continuar descansando e a voz
            # liberar; se sair do menu, o pending morre acima.
            pending["at"] = now + 0.2
            self._menu_description_pending = pending
            return
        self.speak(pending["text"], interrupt=False,
                   key="menu_description")

    def _menu_move(self, delta):
        if self.menu is None:
            return
        try:
            self.menu.move(delta)
        except Exception:
            pass
        self.play("menu_move")
        item = getattr(self.menu, "current", None)
        if self.state == ST_VEHICLE:
            self._focus_vehicle_item(item)
            return
        self._speak_menu_item(item)

    def _preselected_track_menu(self):
        """Menu de pistas já focado na pista salva (B8)."""
        menu = track_menu(self.tracks)
        saved = self._clamp_track(
            getattr(self.settings, "track_index",
                    self.selected_track_index))
        self.selected_track_index = saved
        items = self._menu_items(menu)
        for index, item in enumerate(items):
            if getattr(item, "value", index) == saved:
                try:
                    menu.index = index
                except Exception:
                    pass
                description = str(getattr(item, "description", "") or "")
                if "salva" not in description.lower():
                    try:
                        item.description = ("Pista salva. " + description).strip()
                    except Exception:
                        pass
                break
        self._menu_scroll = 0
        return menu

    def _preselected_vehicle_menu(self):
        """Menu de veículo já focado no veículo salvo (Etapa 5D)."""
        menu = vehicle_menu()
        saved = _normalize_vehicle(
            getattr(self.settings, "vehicle", None)
            or getattr(self, "selected_vehicle", "carro"))
        self.selected_vehicle = saved
        for index, item in enumerate(self._menu_items(menu)):
            if _normalize_vehicle(getattr(item, "value", None)) == saved:
                try:
                    menu.index = index
                except Exception:
                    pass
                description = str(getattr(item, "description", "") or "")
                if "veículo salvo" not in description.lower():
                    try:
                        item.description = (
                            "Veículo salvo. " + description).strip()
                    except Exception:
                        pass
                break
        self._menu_scroll = 0
        return menu

    def _preselected_difficulty_menu(self):
        """Menu de dificuldade já focado na dificuldade salva (B8)."""
        menu = difficulty_menu()
        saved = getattr(self.settings, "difficulty", None) \
            or self.selected_difficulty
        self.selected_difficulty = saved
        for index, item in enumerate(self._menu_items(menu)):
            if getattr(item, "value", None) == saved:
                try:
                    menu.index = index
                except Exception:
                    pass
                description = str(getattr(item, "description", "") or "")
                if "salva" not in description.lower():
                    try:
                        item.description = (
                            "Dificuldade salva. " + description).strip()
                    except Exception:
                        pass
                break
        self._menu_scroll = 0
        return menu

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
        # Musiquinha real de abertura/logo desde o início; na primeira
        # abertura ela fica (baixa, duckada sob a fala) até a pergunta
        # de acessibilidade ser respondida, e aí troca pelo loop do
        # menu. Quem já respondeu ouve o intro por ~7 s no menu
        # principal e depois o loop do menu.
        self._music("intro")
        if self.accessibility_enabled is None:
            self._show_accessibility_question()
        else:
            self._intro_music_until = time.monotonic() + 7.0
            self._set_menu(ST_MAIN, main_menu(), announce=False)
            self.speak(
                f"Bem-vindo ao {GAME_NAME}! Corrida de kart feita para você "
                f"jogar só ouvindo. {self._menu_announcement(self.menu)}")
        # Etapa 2A: coleta geracional com limiar padrao cai no
        # meio do quadro e vira pico de p95; limiar alto + freeze
        # dos objetos de abertura empurra a coleta para fora da
        # corrida sem desligar o GC (memoria continua bounded).
        _gc_thresholds = gc.get_threshold()
        gc.set_threshold(5000, 25, 25)
        try:
            gc.freeze()
        except Exception:
            pass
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
        gc.set_threshold(*_gc_thresholds)
        try:
            gc.unfreeze()
        except Exception:
            pass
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
        self._text_surface_cache = {}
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
                if self.state == ST_VEHICLE:
                    self._focus_vehicle_item(item)
                else:
                    self._speak_menu_item(item)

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
        elif kind == "track_card" and self.state == ST_MAIN:
            menu = track_menu(self.tracks)
            try:
                menu.index = int(target[1])
            except Exception:
                pass
            self._set_menu(ST_TRACK, menu)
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
        "no menu principal, desça quatro vezes até Configurações, aperte "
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
            if action == "menu_up" or key in (pygame.K_LEFT, pygame.K_a):
                self._menu_move(-1)
            elif action == "menu_down" or key in (pygame.K_RIGHT, pygame.K_d):
                self._menu_move(1)
            elif action == "confirm":
                self.play("menu_select")
                item = getattr(self.menu, "current", None)
                value = getattr(item, "value", None)
                self.selected_track_index = self._clamp_track(
                    value if isinstance(value, int) else self._menu_index())
                try:
                    self.settings.track_index = self.selected_track_index
                except Exception:
                    pass
                _save_settings(self.settings)
                track = self.tracks[self.selected_track_index]
                self.speak(f"Pista escolhida: {track.name}.")
                self._set_menu(ST_VEHICLE,
                               self._preselected_vehicle_menu(),
                               announce=False)
                # Nome curto (atrás do "Pista escolhida") -> motor
                # sem fala -> ficha na primeira vez.
                self._focus_vehicle_item(
                    getattr(self.menu, "current", None), title=True,
                    interrupt=False)
            elif action == "back":
                self.play("menu_back")
                self._set_menu(ST_MAIN, main_menu())
            return

        if state == ST_VEHICLE:
            if action == "speak_item" or key == pygame.K_i:
                self._repeat_vehicle_ficha()
            elif action == "menu_up" or key in (pygame.K_LEFT, pygame.K_a):
                self._menu_move(-1)
            elif action == "menu_down" or key in (pygame.K_RIGHT, pygame.K_d):
                self._menu_move(1)
            elif action == "confirm":
                self._stop_vehicle_preview()
                self.play("menu_select")
                item = getattr(self.menu, "current", None)
                self.selected_vehicle = _normalize_vehicle(
                    getattr(item, "value", self.selected_vehicle))
                try:
                    self.settings.vehicle = self.selected_vehicle
                except Exception:
                    pass
                _save_settings(self.settings)
                self.speak(
                    f"Veículo escolhido: "
                    f"{_vehicle_label(self.selected_vehicle)}.")
                self._set_menu(ST_DIFFICULTY,
                               self._preselected_difficulty_menu(),
                               announce=False)
                self.speak(self._menu_announcement(self.menu),
                           interrupt=False)
            elif action == "back":
                self._stop_vehicle_preview()
                self.play("menu_back")
                self._set_menu(ST_TRACK, self._preselected_track_menu())
            return

        if state == ST_DIFFICULTY:
            if action == "menu_up" or key in (pygame.K_LEFT, pygame.K_a):
                self._menu_move(-1)
            elif action == "menu_down" or key in (pygame.K_RIGHT, pygame.K_d):
                self._menu_move(1)
            elif action == "confirm":
                self.play("menu_select")
                item = getattr(self.menu, "current", None)
                value = getattr(item, "value", None)
                if value is not None:
                    self.selected_difficulty = value
                    try:
                        self.settings.difficulty = value
                    except Exception:
                        pass
                    _save_settings(self.settings)
                label = DIFFICULTY_LABELS.get(
                    self.selected_difficulty, str(self.selected_difficulty)) \
                    if isinstance(DIFFICULTY_LABELS, dict) else str(self.selected_difficulty)
                self._start_offline_race(
                    announce_prefix=(
                        f"{_vehicle_label(self.selected_vehicle)}. "
                        f"Dificuldade {label}. "))
            elif action == "back":
                self.play("menu_back")
                self._set_menu(ST_VEHICLE,
                               self._preselected_vehicle_menu(),
                               announce=False)
                self._focus_vehicle_item(
                    getattr(self.menu, "current", None), title=True)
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
                self._set_menu(ST_TRACK, self._preselected_track_menu())
            elif action == "play_online":
                self._set_menu(ST_ONLINE, online_menu())
            elif action in ("tutorial", "tutorial_detalhado"):
                # Essencial (6 páginas) por padrão; detalhe completo
                # só sob demanda (correção 2 da 5A).
                self._tutorial_pages = (
                    list(TUTORIAL_DETAIL_PAGES)
                    if action == "tutorial_detalhado"
                    else list(TUTORIAL_PAGES))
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
    def _active_tutorial_pages(self):
        return (getattr(self, "_tutorial_pages", None)
                or list(TUTORIAL_PAGES) or _FB_TUTORIAL_PAGES)

    def _tutorial_page_text(self, page):
        pages = self._active_tutorial_pages()
        page = max(0, min(len(pages) - 1, page))
        text = str(pages[page])
        if page == 1 and "F2" not in text:
            # Só o atalho que falta — o caminho contável já está no
            # texto da página e não é repetido (B7, parágrafo duplicado).
            text += " A tecla F2 também religa em qualquer tela."
        if page == len(pages) - 1:
            text += (" A tecla F11 alterna a tela cheia, F2 liga e "
                     "desliga a acessibilidade, F3 repete a última fala, "
                     "F4 cala a fala, e o mouse também navega "
                     "nos menus.")
        return text

    def _speak_tutorial_page(self):
        pages = self._active_tutorial_pages()
        self.tutorial_page = max(0, min(len(pages) - 1, self.tutorial_page))
        self.speak(f"Tutorial, página {self.tutorial_page + 1} de {len(pages)}. "
                   f"{self._tutorial_page_text(self.tutorial_page)} "
                   "Seta para direita avança, esquerda volta, Escape sai.")

    def _tutorial_move(self, delta):
        pages = self._active_tutorial_pages()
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
        self.speak("Configurações salvas.", key="menu")
        self._set_menu(ST_MAIN, main_menu(), announce=False)
        self.speak(self._menu_announcement(self.menu),
                   interrupt=False, key="menu")

    def _adjust_setting(self, delta, from_confirm=False):
        self._menu_description_pending = None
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
        if action == "settings_render3d_quality":
            # Qualidade 3D: aplica e salva na hora, mantendo o foco.
            self.render3d_quality = cycle(list(RENDER3D_QUALITIES),
                                          self.render3d_quality)
            self._render3d_failed = False
            try:
                self.settings.render3d_quality = self.render3d_quality
            except Exception:
                pass
            _save_settings(self.settings)
            index = self._menu_index()
            self.menu = self._make_settings_menu()
            items = self._menu_items(self.menu)
            if items:
                try:
                    self.menu.index = min(index, len(items) - 1)
                except Exception:
                    pass
            self.play("menu_move")
            label = RENDER3D_QUALITY_LABELS[self.render3d_quality]
            if self.render3d_quality == "off":
                self.speak("Gráficos 3D: desligado. A corrida volta ao "
                           "desenho antigo. O áudio não muda.")
            else:
                self.speak(f"Gráficos 3D: {label}. A corrida usa o "
                           "renderizador 3D. O áudio não muda.")
            return
        if action in ("settings_ui_scale", "settings_large_font",
                      "settings_high_contrast", "settings_reduce_motion"):
            # Baixa visão: aplica e salva na hora, mantendo o foco.
            if action == "settings_ui_scale":
                self.ui_scale = cycle(list(_UI_SCALES), self.ui_scale)
                changed = (f"Escala da interface: "
                           f"{int(round(self.ui_scale * 100))} por cento.")
            else:
                field = action.replace("settings_", "")
                setattr(self, field, not getattr(self, field))
                names = {"large_font": "Fonte grande",
                         "high_contrast": "Alto contraste",
                         "reduce_motion": "Reduzir movimento"}
                changed = (f"{names[field]}: "
                           f"{'ligada' if getattr(self, field) else 'desligada'}.")
            self._apply_visual_settings(save=True)
            index = self._menu_index()
            self.menu = self._make_settings_menu()
            items = self._menu_items(self.menu)
            if items:
                try:
                    self.menu.index = min(index, len(items) - 1)
                except Exception:
                    pass
            self.play("menu_move")
            self.speak(changed, key="menu")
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
        elif action in ("settings_guidance_volume",
                        "settings_race_volume",
                        "settings_music_volume"):
            field, label = {
                "settings_guidance_volume": (
                    "guidance_volume", "Volume da orientação"),
                "settings_race_volume": (
                    "race_volume", "Volume da corrida"),
                "settings_music_volume": (
                    "music_volume", "Volume da música"),
            }[action]
            default = 1.0 if field == "guidance_volume" else \
                1.0
            value = round(max(0.0, min(1.0, float(
                getattr(s, field, default)) + 0.1 * delta)), 2)
            setattr(s, field, value)
            self._apply_volume_categories()
            self.play("menu_move")
            changed = f"{label}: {int(round(value * 100))} por cento."
        elif any(k in hint for k in ("fx_volume", "efeitos", "volume dos sons", "volume_fx")):
            s.fx_volume = round(max(0.0, min(1.0, float(s.fx_volume) + 0.1 * delta)), 2)
            self._apply_volume_categories()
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
        elif action == "settings_vehicle" or "veículo" in label \
                or "veiculo" in hint:
            current = _normalize_vehicle(
                getattr(s, "vehicle", None)
                or getattr(self, "selected_vehicle", "carro"))
            order = ["carro", "moto"]
            chosen = order[(order.index(current) + delta) % len(order)]
            try:
                s.vehicle = chosen
            except Exception:
                pass
            self.selected_vehicle = chosen
            # Salva NA HORA (como o doc/menu promete): antes só
            # gravava ao sair das Configurações e fechar o jogo
            # dali perdia a troca.
            _save_settings(s)
            changed = (f"Veículo: {_vehicle_label(chosen)}. "
                       + ("Estável e resistente."
                          if chosen == "carro" else
                          "Mais rápida e ágil, mas frágil em colisão, "
                          "óleo e fora da pista."))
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

        # Issue #4: ajuste de volume/fala salva na hora, não só ao
        # sair das Configurações (fechar dali não perde o ajuste).
        if action.startswith("settings_") and (
                "volume" in action or action == "settings_speech_rate"):
            _save_settings(s)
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
        self.speak(changed, key="menu")

    # -- corrida offline ------------------------------------------------------------
    def _reset_race_audio_state(self):
        # "Já terminei online" é estado DAQUELA corrida: sem
        # resetar aqui, a flag velha matava o áudio posicional
        # (e o motor, pelo guarda do snapshot) da corrida
        # seguinte -- inclusive offline, que nem online é
        # (bloqueante do re-julgamento da 5B). Toda largada
        # (offline e online) passa por este reset.
        self._online_i_finished = False
        self._positional_last = {}
        self._positional_prev = {}
        self._whoosh_last = 0.0
        self._whoosh_times = []
        self._whoosh_by_key = {}
        self._engine_keys_on = set()
        self._curve_beep_last = 0.0
        self._curve_beep_side = 0
        self._was_in_curve = False
        self._curve_hold_last = 0.0
        self._curve_hold_side = 0
        self._last_guidance_beep_last = -1e9
        self._curve_announce_not_before = 0.0
        self._in_curve_since = None
        self._curve_end_last = 0.0
        self._was_offroad = False
        self._item_near_last = 0.0
        self._item_near_box = None
        self._item_aligned_state = False
        self._item_aligned_box = None
        self._item_ping_aligned = False
        self._oil_warn_key = None
        self._skid_last = 0.0
        self._skid_strength = 0.0
        self._skid_until = 0.0
        # Correção 8 da 5A: estado de fala INTEIRO da corrida
        # anterior sai no reset -- antes só pendente/throttle
        # saíam e o primeiro casco da corrida nova fundia com o
        # casco falando da anterior ("Dois cascos" falso dentro
        # da janela de fala; exposto em online/reconexão para
        # sala nova). Countdown/menu seguintes falam do zero:
        # o anúncio da pista é a primeira fala após o reset.
        self._menu_description_pending = None
        self._speech_pending = None
        self._speech_pending_queue = []
        self._speech_last_by_key = {}
        self._speech_paused_at = None
        self._clear_speech_current_state()
        self._last_speech_text = ""

    def _announce_race_start(self, track_name, laps, prefix=""):
        """Anuncia pista/voltas sem a contagem cortar (voz entra no 2)."""
        self._track_announced_at = time.monotonic()
        self.speak(f"{prefix}{track_name}, {laps} "
                   f"{'volta' if laps == 1 else 'voltas'}. Prepare-se!",
                   priority="urgent")

    def _start_offline_race(self, announce_prefix=""):
        track = self.tracks[self.selected_track_index]
        laps = int(getattr(self.settings, "laps", 3) or 3)
        self._stop_vehicle_preview()
        vehicle = _normalize_vehicle(
            getattr(self, "selected_vehicle", None)
            or getattr(self.settings, "vehicle", "carro"))
        self.selected_vehicle = vehicle
        seed = random.randrange(1 << 30)
        try:
            self.race = Race(track, self.selected_difficulty, laps, 7,
                             seed, vehicle=vehicle)
        except TypeError:
            try:
                self.race = Race(track, self.selected_difficulty, laps, 7,
                                 seed)
            except TypeError:
                self.race = Race(track, self.selected_difficulty, laps, 7)
        self.state = ST_RACE
        self._intro_music_until = 0.0
        self._music("race")  # trilha de corrida (ducking sob a voz)
        self._last_position = getattr(self.race, "position", None)
        self._use_item_pressed = False
        self._race_accumulator = 0.0
        self._reset_race_audio_state()
        self._countdown_value = 3
        self._result_lines = []
        self._result_rows = []
        self._seen_lap = None
        self._last_lap_banner_until = 0.0
        self._engine_start()
        self._announce_race_start(track.name, laps, announce_prefix)

    def _pause_race(self):
        self._engine_stop()
        self.play("pause")
        self._set_menu(ST_PAUSE, pause_menu())

    def _resume_race(self):
        self._race_accumulator = 0.0
        self.state = ST_RACE
        self._music("race")
        self._engine_start()
        self.speak("Corrida retomada!")

    def _read_driving_input(self):
        if self.smoke:
            self._steer_visual = 0.0
            return 0.0, True, False, False, False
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
        drift = self._action_pressed(pressed, "drift")
        # Estado do input p/ o motivo falado do drift_fail ser
        # verdade (freio/sem acelerar/volante contra a curva).
        self._brake_held = bool(brake)
        self._accelerate_held = bool(accelerate)
        self._steer_held = steer
        return steer, accelerate, brake, use_item, drift

    def _update(self, dt):
        # Etapa 2B: warmup/geracao de audio nao competem com a
        # corrida pelo GIL (ver SoundBank.set_race_active).
        try:
            self.sounds.set_race_active(
                self.state in (ST_RACE, ST_ONLINE_RACE))
        except Exception:
            pass
        self._flush_pending_speech()
        self._update_menu_description(time.monotonic())
        self._update_vehicle_preview(time.monotonic())
        if (self._intro_music_until
                and time.monotonic() >= self._intro_music_until
                and self.state not in (ST_RACE, ST_ONLINE_RACE,
                                       ST_ACCESSIBILITY)):
            self._intro_music_until = 0.0
            self._music("menu")
        if self.state == ST_RACE and self.race is not None:
            steer, accelerate, brake, use_item, drift = \
                self._read_driving_input()
            self._drift_held = bool(drift)
            # Passo fixo 1/60 com acumulador: a simulação é
            # calibrada nesse dt (re-julgamento gameplay), então o
            # dt variável do quadro só alimenta o acumulador.
            # Teto de 5 passos por quadro evita espiral da morte
            # após engasgo; o excedente é descartado. Online não
            # passa por aqui (servidor manda) e o render segue no
            # ritmo do quadro.
            step = 1.0 / 60.0
            self._race_accumulator = min(
                getattr(self, "_race_accumulator", 0.0) + dt,
                5 * step)
            events = []
            while self._race_accumulator >= step:
                self._race_accumulator -= step
                try:
                    try:
                        events.extend(self.race.update(
                            step, steer, accelerate, brake,
                            use_item, drift=drift) or [])
                    except TypeError as exc:
                        # Corrida de reserva sem drift: repete sem o
                        # parâmetro. TypeError interno não repete o
                        # passo (dobraria a simulação).
                        if "drift" not in str(exc):
                            raise
                        events.extend(self.race.update(
                            step, steer, accelerate, brake,
                            use_item) or [])
                except Exception:
                    pass
                use_item = False  # item é consumido no 1o passo
            for event in events:
                self._handle_race_event(event)
            # Etapa 5B: se um evento encerrou a corrida neste
            # quadro (finished -> resultado), NÃO atualizar motor
            # nem áudio posicional depois: update_engine religa o
            # loop do jogador e o som do carro vazava para a tela
            # de resultado (teste do Juan).
            if self.state == ST_RACE:
                player = getattr(self.race, "player", None)
                if player is not None:
                    self._engine_update(
                        getattr(player, "speed", 0.0),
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
        # Correção 6: NÃO reconstrói a view inteira por evento
        # (era O(players+pools) a cada evento, inclusive em rajada
        # hostil). Voltas vêm da corrida/snapshot/lobby/settings,
        # sempre safe_int com teto de 10.
        race = getattr(self, "race", None)
        if race is not None:
            laps = _safe_int(getattr(race, "laps", None), None,
                             lo=1, hi=10)
            if laps is not None:
                return laps
        snapshot = getattr(self, "_online_snapshot", None)
        laps = _safe_int(_get(snapshot, "laps"), None, lo=1, hi=10)
        if laps is not None:
            return laps
        laps = _safe_int(getattr(self, "_lobby_laps", None), None,
                         lo=1, hi=10)
        if laps is not None:
            return laps
        return _safe_int(getattr(self.settings, "laps", 3), 3,
                         lo=1, hi=10)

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
            value = _safe_int(data.get("value"), None, lo=0, hi=99)
            self._countdown_value = value
            self.play("countdown")
            # O primeiro número não corta o anúncio da pista/voltas que
            # acabou de ser falado: o bip marca o 3, a voz entra no 2.
            just_announced = now - self._track_announced_at < 1.2
            if value is not None and not (just_announced
                                          and value >= 3):
                self.speak(str(value), priority="urgent", key="countdown")
        elif code == "go":
            self._countdown_value = None
            self._go_flash_until = now + 1.2
            self.play("go")
            self.speak("Vai!", priority="urgent", key="countdown")
        elif code == "brake_warning":
            # Tom de freio do evento (uma vez por aproximação); a
            # repetição por quadro fica em _update_brake_warning,
            # enquanto acima da velocidade segura. O mixer coalesce.
            if not self.accessibility_on:
                return
            brake = getattr(self.sounds, "brake_warning", None)
            if callable(brake):
                try:
                    brake(pan=data.get("pan", 0.0),
                          urgency=data.get("urgency", 1.0))
                except Exception:
                    pass
        elif code == "curve_warning":
            # Bipes contínuos por proximidade ficam na orientação
            # (_update_guidance_audio); aqui, a voz nomeia a curva.
            if not self.accessibility_on:
                return
            direction = str(data.get("direction", "")).lower()
            left = "left" in direction or "esq" in direction
            side_word = "esquerda" if left else "direita"
            # A simulação só emite curve_warning em curva forte
            # (|curve| >= 0,55), nos marcos de 130/55 m: cada
            # evento é falado, com a distância quando ela vem.
            distance = _safe_float(data.get("distance"), None,
                                   lo=0.0, hi=1e6)
            where = f" a {int(round(distance))} metros" \
                if distance is not None else " à frente"
            self.speak(
                f"Curva forte para a {side_word}{where}!",
                priority="urgent", key="curve_speech")
        elif code == "item_box":
            self.play_positional("item_box", 0.0, 0.0)
            # Só os seis itens são anunciados (correção 5): item
            # desconhecido/não-hashável vira "Item!", nunca
            # "['casco']!"/"Banana!"/"123!" na fala.
            name = item_name(known_item(data.get("item")))
            if name and name not in self._items_announced:
                self._items_announced.add(name)
                desc = ITEM_DESCRIPTIONS.get(name)
                text = (f"Você pegou: {name}! {desc}. "
                        "Aperte espaço para usar." if desc else
                        f"Você pegou: {name}! Aperte espaço para usar.")
            elif name:
                text = f"{name.capitalize()}!"
            else:
                text = "Item!"
            self.speak(text, priority="normal", key="item")
        elif code == "item_used":
            name = item_name(known_item(data.get("item")))
            # Timbre próprio por item: escudo e óleo não soam como o
            # item genérico -- quem joga de ouvido sabe o que ativou
            # sem esperar a voz.
            self.play_positional(
                "turbo" if name in ("turbo", "cogumelo")
                else "shield" if name == "escudo"
                else "oil" if name in ("óleo", "oleo")
                else "casco" if name == "casco"
                else "recuperacao" if name == "recuperação"
                else "raio" if name == "raio"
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
            name = _safe_name(data.get("name"), "") or None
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
            position = _safe_int(data.get("position"), None,
                                 lo=1, hi=99)
            if position is not None:
                previous = self._last_position
                if self.accessibility_on and previous is not None \
                        and position < previous:
                    self.play("position_up")
                elif self.accessibility_on and previous is not None \
                        and position > previous:
                    self.play("position_down")
                self._last_position = position
                # Sem throttle no cliente: a simulação já emite
                # position no máximo a cada 5 s, sempre com a mais
                # nova (Tab consulta na hora).
                if self.accessibility_on:
                    self.speak(
                        f"Posição {position} de {total_karts}.",
                        priority="urgent", key="position")
        elif code == "lap":
            lap = _safe_int(data.get("lap"), None, lo=1, hi=99)
            self.play("lap")
            if lap is not None:
                if lap >= total_laps:
                    self.speak("Última volta! Acelera!", priority="urgent",
                               key="lap")
                else:
                    self.speak(f"Volta {lap} de {total_laps}.",
                               priority="urgent", key="lap")
        elif code == "slide":
            # Início da derrapagem: pneu cantando já, sem esperar o
            # próximo quadro; a repetição enquanto derrapar fica em
            # _update_skid_audio (estado slide offline, janela online).
            strength = _safe_float(data.get("strength"), 0.6,
                                   lo=0.0, hi=1.0)
            self._skid_strength = max(0.0, min(1.0, strength))
            self._skid_until = now + self._SKID_ONLINE_WINDOW_S
            self._skid_last = now
            pan = 0.0
            if self.accessibility_on:
                view = self._race_view()
                if view:
                    try:
                        curve = float(view["track"].curve_at(
                            view["distance"]))
                        pan = max(-0.6, min(0.6, curve * 0.6))
                    except Exception:
                        pan = 0.0
            self.play("skid", pan=pan,
                      volume=0.55 + 0.45 * self._skid_strength)
        elif code == "spin":
            # Rodou no óleo: respingo viscoso (oil.ogg), não o estrondo
            # de colisão -- são situações diferentes e soam diferente.
            if data.get("cause") == "casco":
                self.play_positional("casco_hit", 0.0, 0.0)
                self.speak("O casco te acertou e você rodou!",
                           priority="urgent", key="spin")
            else:
                self.play_positional("oil", 0.0, 0.0)
                self.speak("Você escorregou no óleo e rodou!",
                           priority="urgent", key="spin")
        elif code == "shield_block":
            # Bloqueio do escudo: campo de força (shield.ogg), não o
            # item genérico.
            self.play_positional("shield", 0.0, 0.0)
            self.speak("Escudo te protegeu!", priority="normal",
                       key="shield")
        elif code == "opponent_spin":
            name = _safe_name(data.get("name"), "") or None
            relative = self._opponent_relative(name)
            if relative is not None and abs(relative[0]) <= 60.0 \
                    and self._opponent_sound_allowed(
                        (str(name or ""), "spin")):
                self.play_positional(
                    "casco_hit" if data.get("cause") == "casco"
                    else "oil", relative[0], relative[1], volume=0.8)
                if name:
                    where = "à frente" if relative[0] > 5 else \
                        "atrás" if relative[0] < -5 else "ao seu lado"
                    self.speak_throttled(
                        "opponent_spin", f"{name} rodou {where}!",
                        6.0, priority="low")
        elif code == "oil_ahead":
            # Poça à frente no caminho (uma vez por poça, da
            # simulação): som posicional no lado/distância do
            # evento e fala com lado e distância para desviar.
            if not self.accessibility_on:
                return
            distance = _safe_float(data.get("distance"), None,
                                   lo=0.0, hi=1e6)
            rel_lateral = _safe_float(data.get("lateral"), 0.0) - \
                (self._race_view() or {}).get("lateral", 0.0)
            self.play_positional(
                "oil", distance or 0.0, rel_lateral, volume=0.8)
            side = data.get("side")
            side = side if side in ("esquerda", "direita") \
                else "centro"
            where = "bem à frente" if side == "centro" \
                else f"à {side}"
            meters = f", a {int(round(distance))} metros" \
                if distance is not None else ""
            self.speak(f"Óleo {where}{meters}. Cuidado!",
                       priority="normal", key="oil_ahead")
        elif code == "item_box_ahead":
            # Próxima caixa (uma vez por caixa): ping posicional e
            # fala com lado/distância; o ping contínuo de proximidade
            # segue em _update_positional_audio.
            if not self.accessibility_on:
                return
            distance = _safe_float(data.get("distance"), None,
                                   lo=0.0, hi=1e6)
            rel_lateral = _safe_float(data.get("lateral"), 0.0) - \
                (self._race_view() or {}).get("lateral", 0.0)
            self.play_positional(
                "item_near", distance or 0.0, rel_lateral, volume=0.85)
            side = data.get("side")
            side = side if side in ("esquerda", "direita") \
                else "centro"
            where = "bem à frente" if side == "centro" \
                else f"à {side}"
            meters = f", a {int(round(distance))} metros" \
                if distance is not None else ""
            self.speak(f"Caixa de item {where}{meters}.",
                       priority="low", key="item_box_ahead")
        elif code == "opponent_oil":
            # Campos do evento mandam (side/distance/lateral da
            # simulação); _opponent_relative é só reserva.
            if not self.accessibility_on:
                return
            name = _safe_name(data.get("name"), "") or None
            distance = data.get("distance")
            if not isinstance(distance, (int, float)) \
                    or isinstance(distance, bool):
                relative = self._opponent_relative(name)
                distance = relative[0] if relative else None
            distance = _safe_float(distance, None)
            # Correção 5: este é o ÚNICO som do óleo de oponente
            # (opponent_item não toca oleo de novo) e entra no
            # teto compartilhado; gate de 70 m (antes 120 m).
            if distance is None or not -20.0 < distance <= 70.0:
                return
            if not self._opponent_sound_allowed(
                    (str(name or ""), "oleo")):
                return
            rel_lateral = _safe_float(data.get("lateral"), 0.0) - \
                (self._race_view() or {}).get("lateral", 0.0)
            self.play_positional("opponent_oil", distance,
                                 rel_lateral, volume=0.7)
            side = data.get("side")
            side = side if side in ("esquerda", "direita") \
                else "centro"
            where = "bem à frente" if side == "centro" \
                else f"à {side}"
            meters = f", a {int(round(distance))} metros" \
                if distance > 0 else ""
            self.speak_throttled(
                "opponent_oil",
                f"{name} deixou óleo {where}{meters}. Cuidado!"
                if name else f"Óleo {where}{meters}. Cuidado!",
                6.0, priority="normal")
        elif code == "opponent_shield_block":
            name = _safe_name(data.get("name"), "") or None
            relative = self._opponent_relative(name)
            if relative is not None and abs(relative[0]) <= 60.0 \
                    and self._opponent_sound_allowed(
                        (str(name or ""), "shield_block")):
                self.play_positional("opponent_shield", relative[0],
                                     relative[1], volume=0.8)
                if name:
                    where = "à frente" if relative[0] > 5 else \
                        "atrás" if relative[0] < -5 else "ao seu lado"
                    self.speak_throttled(
                        "opponent_shield_block",
                        f"Escudo de {name} bloqueou {where}!",
                        6.0, priority="low")
        elif code == "opponent_collision":
            # Correção 5: a simulação emitia opponent_collision
            # sem handler (silêncio e fora da conta de spam).
            # Agora soa como colisão posicional perto, no teto
            # compartilhado de sons de oponente, sem fala.
            if not self.accessibility_on:
                return
            name = _safe_name(data.get("name"), "") or None
            relative = self._opponent_relative(name)
            if relative is not None and abs(relative[0]) <= 60.0 \
                    and self._opponent_sound_allowed(
                        (str(name or ""), "collision")):
                self.play_positional("collision", relative[0],
                                     relative[1], volume=0.7)
        elif code == "drift_charge":
            # Nível de carga pronto, sem fala (o ouvido aprende o
            # nível; fala só no tutorial). Correção 5A: nível 2 tem
            # TIMBRE próprio (drift_charge2, três plucks + brilho),
            # não o mesmo arquivo 1,9 dB mais alto.
            if self.accessibility_on:
                self.play("drift_charge2" if data.get("tier") == 2
                          else "drift_charge", volume=1.0)
        elif code == "drift_boost":
            self.play_positional("drift_boost", 0.0, 0.0)
            if self.accessibility_on:
                self.speak_throttled(
                    "drift_boost",
                    "Impulso de drift!" if data.get("tier") == 2
                    else "Mini impulso de drift!",
                    4.0, priority="low")
        elif code == "drift_lost":
            if self.accessibility_on:
                # Som próprio da perda de carga (antes reusava o
                # "error" genérico, fora do mapa semântico).
                self.play("drift_lost", volume=0.9)
                self.speak_throttled("drift_lost",
                                     "Você perdeu a carga do drift.",
                                     4.0, priority="low")
        elif code == "slipstream_start":
            if self.accessibility_on:
                # Vento perto e audível (antes a 18 m, -9 dB, uma
                # vez só) + fala normal não-descartável; o vento
                # repete subindo em _update_positional_audio.
                # Volume de entrada = primeiro degrau da rampa
                # repetida (0,55): antes entrava a 1,0, caía para
                # ~0,55 e subia -- vento não-monotônico
                # (0,517 -> 0,389 -> 0,494 medido pelo juiz).
                self.play_positional("slipstream", 10.0, 0.0,
                                     volume=0.35)
                name = _safe_name(data.get("name"), "") or None
                self.speak_throttled(
                    "slipstream",
                    f"Você está no vácuo de {name}!" if name
                    else "Você está no vácuo!",
                    8.0, priority="normal")
        elif code == "slipstream_boost":
            # Som próprio do impulso do vácuo (antes reusava o
            # drift_boost, fora do mapa semântico).
            self.play_positional("slipstream_boost", 0.0, 0.0)
            if self.accessibility_on:
                self.speak_throttled("slipstream_boost",
                                     "Impulso do vácuo! Ultrapassa!",
                                     6.0, priority="normal")
        elif code == "casco_incoming":
            if not self.accessibility_on:
                return
            # Correção 5A: som PRÓPRIO de aproximação (não o do
            # lançamento), audível nos marcos 55/35/18 m com
            # volume escalando (o posicional a -55 m nascia a
            # -26 dB sob o motor); frase curta com a AÇÃO na
            # frente, repetida/escalada a cada marco.
            # Correção 9: distância/marco ausentes são
            # DESCONHECIDOS (None), não 40 m inventados -- o
            # padrão antigo fazia um casco sem distância
            # "vencer" a base conhecida de 55 m e inverter a
            # fuga na fusão. Só o som usa reserva local.
            # Correção 10: distância/marco negativos também são
            # desconhecidos, nunca 0 = colado.
            def _nonnegative(value):
                number = _safe_float(value, None, hi=1e6)
                return number if number is not None \
                    and number >= 0 else None

            distance = _nonnegative(data.get("distance"))
            mark = _nonnegative(data.get("mark"))
            sound_mark = mark if mark is not None else (
                distance if distance is not None else 40.0)
            sound_distance = distance if distance is not None \
                else sound_mark
            rel_lateral = _safe_float(data.get("lateral"), 0.0) - \
                (self._race_view() or {}).get("lateral", 0.0)
            volume = (0.75 if sound_mark > 40
                      else 0.95 if sound_mark > 25 else 1.0)
            bucket = (18.0 if sound_mark <= 18.0
                      else 35.0 if sound_mark <= 35.0 else 55.0)

            def _alarm():
                # Correção 10: som coalescido com a fusão. O
                # alarme dura 0,55 s com teto de 1 voz: dentro
                # dele, só marco estritamente mais perto que o
                # melhor já ouvido no episódio (colado/marco
                # novo) redispara sem atrasar; spam de ids
                # distintos/lados alternados/marcos em ciclo
                # não reinicia o alarme por cima da fala.
                # Passado o cooldown, um disparo novo é
                # legítimo (episódio novo ou marco seguinte).
                now = time.monotonic()
                last_at = getattr(
                    self, "_casco_sound_last_at", None)
                best = getattr(self, "_casco_sound_mark", None)
                if last_at is not None and now - last_at >= 2.0:
                    best = None  # episódio novo
                if last_at is not None \
                        and now - last_at < _CASCO_SOUND_COOLDOWN_S \
                        and (best is None or bucket >= best):
                    return
                self._casco_sound_last_at = now
                self._casco_sound_mark = (
                    bucket if best is None else min(best, bucket))
                self._casco_sound_escape = data.get("escape_side")
                self.play_positional(
                    "casco_incoming", -min(sound_distance, 30.0),
                    rel_lateral, volume=volume)

            if data.get("sound_only"):
                # Marco de 18 m: repete só o SOM de proximidade,
                # sem frase nova por cima da anterior -- mas
                # coalescido como acima (spam sound_only de
                # servidor hostil não vira metralhadora).
                _alarm()
                return
            text = self._casco_warning_text(
                data, (self._race_view() or {}).get("lateral", 0.0))
            # Correção 8 da 5A: distância/time_to_hit/marco vão
            # junto para a fusão manter a fuga do casco mais
            # urgente, não a do primeiro que falou.
            # Correção 10: o som só toca se a fala foi audível
            # (falou/enfileirou/atualizou). Evento fundido em
            # silêncio (Vários idêntico, marco do mesmo
            # projétil, escalada coalescida) não toca: 500
            # eventos de spam = 4 falas e no máximo 4 alarmes,
            # não 500 reinícios mascarando a frase.
            spoken = self.speak(
                text, priority="urgent", key="casco_incoming",
                casco_id=_safe_projectile_id(
                    data.get("projectile_id")),
                casco_distance=distance,
                casco_time_to_hit=data.get("time_to_hit"),
                casco_mark=mark)
            # ``None`` (stub/override legado de speak sem o
            # contrato novo) conta como audível; o speak real
            # sempre devolve True/False/"coalesced".
            if spoken is not False and spoken != "coalesced":
                _alarm()
        elif code == "casco_hit":
            self.play_positional("casco_hit", 25.0, 0.0)
            name = _safe_name(data.get("name"), "") or None
            self.speak_throttled(
                "casco_hit",
                f"Seu casco acertou {name}!" if name
                else "Seu casco acertou!",
                3.0, priority="normal")
        elif code == "casco_blocked":
            self.play_positional("shield", 25.0, 0.0)
            name = _safe_name(data.get("name"), "") or None
            self.speak_throttled(
                "casco_blocked",
                f"O escudo de {name} bloqueou seu casco!" if name
                else "O escudo bloqueou seu casco!",
                3.0, priority="normal")
        elif code == "casco_dodged":
            # Confirmação do desvio: passagem curta do lado em
            # que o casco cruzou, sem frase (o alarme já passou).
            if self.accessibility_on:
                rel_lateral = _safe_float(
                    data.get("lateral"), 0.0) - \
                    (self._race_view() or {}).get("lateral", 0.0)
                self.play_positional("casco_pass", 0.0, rel_lateral,
                                     volume=0.95)
        elif code == "casco_miss":
            if self.accessibility_on:
                if data.get("reason") == "desviou":
                    name = _safe_name(data.get("name"), "") or None
                    text = (f"{name} desviou do seu casco!" if name
                            else "Desviaram do seu casco!")
                else:
                    text = "Seu casco não acertou ninguém."
                self.speak_throttled("casco_miss", text,
                                     3.0, priority="low")
        elif code == "raio_hit":
            self.play_positional("raio", 0.0, 0.0)
            name = _safe_name(data.get("name"), "") or None
            self.speak(
                f"Raio de {name}! Você está mais lento por alguns segundos."
                if name else
                "Raio! Você está mais lento por alguns segundos.",
                priority="urgent", key="raio_hit")
        elif code == "casco_no_effect":
            if self.accessibility_on:
                self.speak_throttled(
                    "casco_no_effect",
                    "Seu casco pegou quem já estava rodando: sem efeito.",
                    3.0, priority="low")
        elif code == "opponent_item":
            # IA usando item perto: som posicional da CATEGORIA do
            # item (turbo/escudo/óleo/casco/recuperação/raio têm
            # sons próprios), só perto e com cooldown por
            # oponente+item -- antes era silêncio total (41
            # ocorrências/corrida sem handler).
            if not self.accessibility_on:
                return
            distance = _safe_float(data.get("distance"), None,
                                   lo=-1e6, hi=1e6)
            if distance is None:
                relative = self._opponent_relative(data.get("name"))
                distance = relative[0] if relative else None
            item = known_item(data.get("item")) or ""
            # Correção 4 da 5A (spam): gate por categoria --
            # ameaça (casco/raio) avisa até 70 m; o resto só
            # até 45 m. Antes tudo a 70 m rendia 16-19,7 sons
            # de oponente por corrida em algumas células.
            gate = 70.0 if item in ("casco", "raio") else 45.0
            if distance is None or abs(distance) > gate:
                return
            # Identidade de "outro": categoria reconhecível em tom
            # 0,80x (opponent_* no mapa semântico), não o som
            # idêntico ao item do próprio jogador.
            # Óleo fora daqui (correção 5): o evento opponent_oil
            # (poça) é o único som do óleo de oponente -- antes
            # item+poça tocavam opponent_oil duas vezes no mesmo
            # frame. Item desconhecido também não soa.
            sound = {"turbo": "opponent_turbo",
                     "escudo": "opponent_shield",
                     "casco": "opponent_casco",
                     "recuperacao": "opponent_recuperacao",
                     "raio": "opponent_raio"}.get(
                         known_item(item) or "")
            if sound is None:
                return
            if not self._opponent_sound_allowed(
                    (str(data.get("name") or ""), item)):
                return
            lateral = data.get("lateral")
            if not isinstance(lateral, (int, float)) \
                    or isinstance(lateral, bool):
                relative = self._opponent_relative(data.get("name"))
                lateral = relative[1] if relative else 0.0
            # Sem dupla atenuação (correção 3 da 5A): o volume
            # por distância daqui multiplicava a lei posicional
            # do mixer e o item de oponente sumia além de ~35 m
            # (-26 dB a 50 m). A lei comprimida do mixer
            # (opponent_*) é a única atenuação agora.
            self.play_positional(sound, _safe_float(distance),
                                 _safe_float(lateral), volume=1.0)
        elif code == "opponent_drift_boost":
            # Correção 5: gate de 45 m (antes 70 m, fora da conta)
            # + cooldown de 8 s por oponente no teto compartilhado
            # (antes 9-23 sons/corrida sem cooldown nenhum).
            relative = self._opponent_relative(data.get("name"))
            if relative is not None and abs(relative[0]) <= 45.0 \
                    and self._opponent_sound_allowed(
                        (str(data.get("name") or ""), "drift_boost"),
                        per_key_interval=8.0):
                # Tom grave de oponente (0,80x), como os itens:
                # antes era o drift_boost idêntico ao do jogador.
                self.play_positional("opponent_drift_boost",
                                     relative[0], relative[1],
                                     volume=0.85)
        elif code == "player_finished":
            # Correção 6: nome/posição hostis não viram fala
            # gigante nem "['x'] terminou em {...}º".
            name = _safe_name(data.get("name"), "") or None
            position = _safe_int(data.get("position"), None,
                                 lo=1, hi=99)
            my_id = getattr(self.net, "player_id", None) if self.net else None
            if name and position is not None and \
                    str(_safe_id(data.get("id"))) != str(my_id):
                self.speak_throttled(
                    "player_finished", f"{name} terminou em {position}º.",
                    4.0, priority="low")
        elif code == "finished":
            if self.state == ST_ONLINE_RACE:
                position = _safe_int(data.get("position"), None,
                                     lo=1, hi=99)
                if position is not None and not getattr(self, "_online_i_finished", False):
                    self._online_i_finished = True
                    # Minha corrida acabou: motores/loops param já,
                    # mesmo aguardando os outros (Etapa 5B). O
                    # polling posicional e o snapshot (motor +
                    # posicional) são bloqueados por
                    # _online_i_finished até a próxima largada
                    # resetar a flag (_reset_race_audio_state).
                    self._engine_stop()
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
            players = _safe_list(
                _get(self._online_snapshot, "players"), _MAX_PLAYERS) \
                or _safe_list(_get(self._online_snapshot, "karts"),
                              _MAX_PLAYERS)
            if players:
                return len(players)
        if self.race is not None:
            return 1 + len(_safe_list(
                getattr(self.race, "opponents", []), _MAX_OPPONENTS))
        return 8

    @staticmethod
    def _format_time(seconds):
        minutes, secs = divmod(
            int(_safe_float(seconds, 0.0, lo=0.0, hi=1e7)), 60)
        return f"{minutes}:{secs:02d}"

    def _finish_offline(self, data):
        if self.state == ST_FINISHED:
            return  # evento repetido não re-dispara fim/música
        self._engine_stop()
        self.play("finish")
        self._music("results")
        # Correção 7 da 5A (fronteira offline): data hostil/
        # corrompido (position lista/string/gigante, time inf/
        # gigante) não vira fala gigante nem OverflowError no
        # int() -- mesma faixa do caminho online.
        if not isinstance(data, dict):
            data = {}
        position = _safe_int(
            data.get("position", getattr(self.race, "position", None)),
            None, lo=1, hi=99)
        race_time = _safe_float(
            data.get("time", getattr(self.race, "time", None)),
            None, lo=0.0, hi=1e7)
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
        self._result_rows = []
        spoken = []
        view = self._race_view()
        if view:
            everyone = [dict(view, name="Você", is_player=True)] + \
                view["opponents"]
            # Mesma fonte única de posição do HUD (B3).
            self._assign_positions(everyone[0], everyone[1:])
            everyone.sort(key=lambda k: k["position"])
            for kart in everyone:
                index = kart["position"]
                suffix = " (você)" if kart.get("is_player") else ""
                finish_time = kart.get("finish_time")
                if kart.get("is_player") and isinstance(
                        race_time, (int, float)) and race_time > 0:
                    finish_time = race_time
                # Quem não terminou de verdade tem tempo ESTIMADO, e é
                # dito assim na tela e na voz — nunca como tempo real.
                estimated = bool(kart.get("estimated")) or (
                    not kart.get("finished") and not kart.get("is_player"))
                if estimated and not (
                        isinstance(finish_time, (int, float))
                        and finish_time > 0):
                    remaining = max(0.0, view["total_distance"]
                                    - kart["distance"])
                    pace = max(16.0, min(MAX_SPEED,
                                         kart.get("speed") or 24.0))
                    base = race_time if isinstance(
                        race_time, (int, float)) else view["time"]
                    finish_time = base + remaining / pace
                if isinstance(finish_time, (int, float)) and finish_time > 0:
                    time_label = (f"tempo estimado "
                                  f"{self._format_time(finish_time)}"
                                  if estimated else
                                  self._format_time(finish_time))
                else:
                    time_label = "tempo estimado indisponível"
                    estimated = True
                line = f"{index}º  {kart['name']}{suffix}  —  {time_label}"
                self._result_lines.append(line)
                self._result_rows.append(
                    (index, kart["name"], time_label,
                     bool(kart.get("is_player")), estimated))
                spoken.append(f"{index}º, {kart['name']}"
                              + (" (você)" if kart.get("is_player") else "")
                              + f", {time_label}")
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
        """(posição, volta, velocidade, item) do jogador, offline ou online.

        A posição vem da mesma fonte única do HUD (_race_view), para a
        voz nunca dizer um número e a tela mostrar outro.
        """
        view = self._race_view() if self.state in (
            ST_RACE, ST_ONLINE_RACE) else None
        if view is not None:
            lap = _safe_int(view.get("lap"), None, lo=1, hi=99)
            if lap is None and self.race is not None:
                lap = _safe_int(getattr(self.race, "lap", None),
                                None, lo=1, hi=99)
            return (_safe_int(view.get("position"), None,
                              lo=1, hi=99),
                    lap,
                    _safe_float(view.get("speed"), 0.0,
                                lo=-20.0, hi=80.0),
                    known_item(view.get("item")))
        if self.state == ST_ONLINE_RACE:
            me = self._online_me()
            src = me if me is not None else self._online_snapshot
            return (_safe_int(_get(src, "position"), None,
                              lo=1, hi=99),
                    _safe_int(_get(src, "lap"), None, lo=1, hi=99),
                    _safe_float(_get(src, "speed"), 0.0,
                                lo=-20.0, hi=80.0),
                    known_item(_get(src, "item")))
        race = self.race
        player = getattr(race, "player", None) if race else None
        return (_safe_int(getattr(race, "position", None), None,
                          lo=1, hi=99),
                _safe_int(getattr(race, "lap", None), None,
                          lo=1, hi=99),
                _safe_float(getattr(player, "speed", 0.0), 0.0,
                            lo=-20.0, hi=80.0),
                known_item(getattr(player, "item", None)))

    def _speak_status(self):
        position, lap, speed, item = self._current_player_state()
        total_laps = self._race_total_laps()
        speed = _safe_float(speed, 0.0, lo=-20.0, hi=80.0)
        kmh = int(round(abs(speed) * 3.6))
        parts = []
        if position is not None:
            parts.append(f"Posição {position} de {self._total_karts()}")
        if lap is not None:
            parts.append(f"volta {min(lap, total_laps)} de {total_laps}")
        parts.append(f"velocidade {kmh} quilômetros por hora"
                     + (" de ré" if speed < -0.5 else ""))
        parts.append(_vehicle_label(self._current_vehicle()))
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
        if view:
            if view.get("shield", 0.0) > 0:
                parts.append("escudo ativo")
            if view.get("boost", 0.0) > 0:
                source = {"turbo": "turbo", "drift": "drift",
                          "vacuo": "vácuo"}.get(
                              str(view.get("boost_source") or ""),
                              "impulso")
                parts.append(f"impulso de {source} ativo")
            if view.get("slipstream"):
                parts.append("no vácuo de outro kart")
            if view.get("drifting"):
                parts.append(
                    f"carregando drift, nível {view.get('drift_tier', 0)}")
            if view.get("grip", 0.0) > 0:
                parts.append("recuperação ativa")
            if view.get("slow", 0.0) > 0:
                parts.append("efeito do raio, mais lento")
        name = item_name(known_item(item))
        parts.append(f"item: {name}" if name else "sem item")
        self.speak(", ".join(parts) + ".", priority="urgent",
                   key="status")

    def _speak_item(self):
        _pos, _lap, _speed, item = self._current_player_state()
        name = item_name(known_item(item))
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
            # Só o campo opcional com a escolha já salva (5D):
            # nenhum fluxo online novo nem endereço novo.
            vehicle = _normalize_vehicle(
                getattr(self.settings, "vehicle", None)
                or getattr(self, "selected_vehicle", "carro"))
            try:
                result = self.net.create_room(
                    getattr(self.settings, "player_name", "Jogador"),
                    self.selected_track_index,
                    getattr(self.settings, "difficulty", "normal"),
                    int(getattr(self.settings, "laps", 3) or 3),
                    vehicle=vehicle)
            except TypeError:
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
            vehicle = _normalize_vehicle(
                getattr(self.settings, "vehicle", None)
                or getattr(self, "selected_vehicle", "carro"))
            try:
                self.net.join_room(
                    code,
                    getattr(self.settings, "player_name", "Jogador"),
                    vehicle=vehicle)
            except TypeError:
                self.net.join_room(
                    code,
                    getattr(self.settings, "player_name", "Jogador"))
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
        """Nomes exibidos da sala (duplicados ganham número).

        Correção 7 da 5A: mesmo teto do _sync_lobby (32) e nome
        seguro truncado -- sala hostil com dezenas de milhares
        de players/nomes gigantes não vira lista/fala sem fim
        nem str() de objeto hostil.
        """
        if self._lobby_state:
            return [_safe_name(entry.get("display"), "")
                    for entry in list(self._lobby_state.values())
                    [:_MAX_LOBBY_PLAYERS] if isinstance(entry, dict)]
        room = getattr(self.net, "room", None) if self.net else None
        players = _safe_list(_get(room, "players"),
                             _MAX_LOBBY_PLAYERS) \
            or _safe_list(_get(room, "members"), _MAX_LOBBY_PLAYERS)
        names = []
        for player in players:
            raw = player if isinstance(player, str) \
                else _get(player, "name")
            name = _safe_name(raw, "")
            if name:
                names.append(name)
        return names

    def _lobby_track_laps_text(self):
        if self._lobby_track_index is None and self._lobby_laps is None:
            return ""
        track = self.tracks[self._clamp_track(
            self._lobby_track_index if self._lobby_track_index is not None
            else self.selected_track_index)]
        # Correção 6: anúncio de voltas limitado (safe_int hi=10;
        # laps hostil gigante não vira fala de mil dígitos).
        laps = _safe_int(self._lobby_laps, None, lo=1, hi=10) \
            or _safe_int(getattr(self.settings, "laps", 3), 3,
                         lo=1, hi=10)
        return (f"Pista {_safe_name(track.name)}, {laps} "
                f"{'volta' if laps == 1 else 'voltas'}. ")

    def _speak_lobby_status(self):
        code = getattr(self.net, "room_code", None) or self._lobby_announced_code
        text = f"Sala {', '.join(str(code).upper()[:12])}. " if code else ""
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
        # Correção 6: lobby hostil -- safe_list com teto,
        # safe_name/safe_id truncados, laps safe_int hi=10,
        # track_index int seguro (gigante não quebra o clamp).
        track_index = _safe_int(_get(room, "track_index"), None,
                                lo=-1000, hi=1000)
        laps = _safe_int(_get(room, "laps"), None, lo=1, hi=10)
        track_changed = False
        if track_index is not None:
            clamped = self._clamp_track(track_index)
            if self._lobby_track_index != clamped:
                track_changed = self._lobby_confirmed
            self._lobby_track_index = clamped
        if laps is not None:
            if self._lobby_laps != laps:
                track_changed = track_changed or self._lobby_confirmed
            self._lobby_laps = laps

        players = _safe_list(_get(room, "players"),
                             _MAX_LOBBY_PLAYERS) \
            or _safe_list(_get(room, "members"), _MAX_LOBBY_PLAYERS)
        new_state = {}
        seen_names = {}
        for player in players:
            if isinstance(player, str):
                name = _safe_name(player)
                pid, ready, is_host = name, False, False
                connected = True
            else:
                pid = _safe_id(_get(player, "id"))
                if pid is None:
                    pid = _safe_id(_get(player, "player_id"))
                name = _safe_name(_get(player, "name"))
                ready = bool(_get(player, "ready", False))
                is_host = bool(_get(player, "is_host", False)
                               or _get(player, "host", False))
                connected = _get(player, "connected", True) is not False
            pid = str(pid if pid is not None else name)[:64]
            seen_names[name] = seen_names.get(name, 0) + 1
            display = name if seen_names[name] == 1 \
                else f"{name} ({seen_names[name]})"
            new_state[pid] = {"id": pid, "name": name, "display": display,
                              "ready": ready, "is_host": is_host,
                              "connected": connected}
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
                text += f" {', '.join(str(code).upper()[:12])}"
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
            elif entry.get("connected", True) != old_state[pid].get(
                    "connected", True) and pid != my_id:
                self.speak(
                    f"{entry['display']} "
                    + ("reconectou." if entry.get("connected", True)
                       else "caiu da conexão; a vaga fica guardada "
                            "por alguns segundos para reconectar."),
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
        for message in _safe_list(messages, 256):
            self._handle_net_message(message)

    def _handle_net_message(self, message):
        if not isinstance(message, dict):
            return
        # Correção 6: tipo/texto/nome externos truncados antes
        # de qualquer fala ou comparação.
        mtype = _safe_text(message.get("type")
                           or message.get("event"), 40).lower()
        if mtype in ("error", "erro"):
            self.play("error")
            self.speak("Erro do servidor: " +
                       (_safe_text(message.get("message"), 200)
                        or _safe_text(message.get("error"), 200)
                        or "desconhecido"),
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
                name = _safe_name(message.get("name"), "") \
                    or _safe_name(_get(message.get("player"), "name"), "")
                if name:
                    self.play("item_box")
                    self.speak(f"{name} entrou na sala.",
                               priority="normal", key="lobby")
        elif mtype in ("player_left", "left"):
            room = getattr(self.net, "room", None)
            if isinstance(room, dict) and room:
                self._sync_lobby(room)
            else:
                name = _safe_name(message.get("name"), "") \
                    or _safe_name(_get(message.get("player"), "name"), "")
                if name:
                    self.speak(f"{name} saiu da sala.",
                               priority="normal", key="lobby")
        elif mtype in ("countdown",):
            value = _safe_int(message.get("value"), None, lo=0, hi=99)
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
        elif mtype == "reconnecting":
            # Queda com vaga guardada no servidor: avisa e espera a
            # retomada automática, sem sair da corrida/sala.
            self.play("error")
            self.speak("Conexão caiu. Tentando reconectar e retomar "
                       "sua vaga...", priority="urgent")
        elif mtype == "reconnected":
            if self.state == ST_ONLINE_FINISHED:
                return  # resultados já anunciados; não fala por cima
            self.play("lap")
            latency = _safe_float(message.get("latency_ms"), None,
                                  lo=0.0, hi=10000.0)
            extra = (f" Latência de {round(latency)} milissegundos."
                     if latency is not None else "")
            self.speak("Reconectado! Você voltou para a sala." + extra,
                       priority="urgent")
        elif mtype in ("disconnected", "closed", "kicked"):
            self._leave_online_to_menu(
                "A conexão com o servidor foi encerrada e não foi "
                "possível reconectar.")

    def _start_online_race(self):
        if self.state == ST_ONLINE_RACE:
            return
        self.state = ST_ONLINE_RACE
        self._intro_music_until = 0.0
        self._music("race")
        self._online_last_position = None
        self._online_last_lap = None
        self._online_last_countdown = None
        self._online_escape_armed = False
        self._online_i_finished = False
        self._input_timer = 0.0
        self._reset_race_audio_state()
        self._countdown_value = 3
        self._result_lines = []
        self._result_rows = []
        self._seen_lap = None
        self._last_lap_banner_until = 0.0
        self._engine_start()
        # Pista/voltas da sala (o convidado corre o que o anfitrião
        # escolheu), anunciadas sem a contagem cortar.
        track_index = _safe_int(self._lobby_track_index, None,
                                lo=-1000, hi=1000)
        snapshot = self._online_snapshot
        snap_track = _safe_int(_get(snapshot, "track_index"), None,
                               lo=-1000, hi=1000)
        if snap_track is not None:
            track_index = snap_track
        laps = _safe_int(self._lobby_laps, None, lo=1, hi=10)
        snap_laps = _safe_int(_get(snapshot, "laps"), None,
                              lo=1, hi=10)
        if snap_laps is not None:
            laps = snap_laps
        track = self.tracks[self._clamp_track(
            track_index if track_index is not None
            else self.selected_track_index)]
        self._announce_race_start(
            _safe_name(track.name),
            laps or _safe_int(getattr(self.settings, "laps", 3), 3,
                              lo=1, hi=10))

    def _leave_online_to_menu(self, text):
        self._engine_stop()
        self.speak(text, priority="urgent")
        self._close_net()
        self._set_menu(ST_MAIN, main_menu(), announce=False)
        self.speak(self._menu_announcement(self.menu), priority="normal",
                   key="menu", max_age=30.0)

    def _online_me(self):
        snap = self._online_snapshot
        players = _safe_list(_get(snap, "players"), _MAX_PLAYERS) \
            or _safe_list(_get(snap, "karts"), _MAX_PLAYERS)
        my_id = getattr(self.net, "player_id", None) if self.net else None
        for player in players:
            if _get(player, "is_you") or _get(player, "you"):
                return player
            pid = _safe_id(_get(player, "id"))
            if pid is None:
                pid = _safe_id(_get(player, "player_id"))
            if my_id is not None and pid is not None and \
                    str(pid) == str(my_id)[:64]:
                return player
        me = _get(snap, "player") or _get(snap, "you")
        return me if isinstance(me, dict) else None

    def _apply_snapshot(self, snapshot, external_events=None):
        if snapshot is None:
            return
        self._online_snapshot = snapshot
        # Snapshot também pode trazer pista/voltas da sala.
        snap_track = _safe_int(_get(snapshot, "track_index"), None,
                               lo=-1000, hi=1000)
        if snap_track is not None:
            self._lobby_track_index = self._clamp_track(snap_track)
        snap_laps = _safe_int(_get(snapshot, "laps"), None,
                              lo=1, hi=10)
        if snap_laps is not None:
            self._lobby_laps = snap_laps
        state = _get(snapshot, "state")
        if self.state == ST_LOBBY and state in ("countdown", "racing", "running"):
            self._start_online_race()
        if self.state != ST_ONLINE_RACE:
            return
        countdown = _get(snapshot, "countdown")
        if countdown is not None and state == "countdown":
            # Contagem segura: float vira int+1 (protocolo), int
            # vale como está, qualquer outro tipo é ignorado --
            # countdown=[1]/"dois"/gigante não derruba o jogo.
            if isinstance(countdown, float) \
                    and countdown == countdown \
                    and abs(countdown) != float("inf"):
                # Clamp ANTES do int (correção 7): float gigante
                # finito (1e308) não vira int de 309 dígitos nem
                # fala/display absurdos; faixa física 0..98+1.
                value = int(max(0.0, min(98.0, countdown))) + 1
            else:
                value = _safe_int(countdown, None, lo=0, hi=99)
            if value is not None:
                self._countdown_value = value
                if value != self._online_last_countdown and value > 0:
                    self._online_last_countdown = value
                    self._handle_race_event(
                        ("countdown", {"value": value}))
        # events=123 (ou dict/string) é ignorado, não iterado.
        events = (_safe_list(external_events, _MAX_EVENTS)
                  + _safe_list(_get(snapshot, "events"),
                               _MAX_EVENTS))[:_MAX_EVENTS]
        for event in events:
            if isinstance(event, dict):
                code = event.get("code") or event.get("type")
                normalized = (code, event)
            elif isinstance(event, (list, tuple)) and event:
                code = event[0]
                normalized = event
            else:
                continue
            # Residual 5B: one-shot de oponente não soa depois
            # do meu fim (aguardando) nem em snapshot finished
            # (com ou sem resultados) -- a flag é relida a cada
            # evento, então opponent_* DEPOIS do meu finished no
            # mesmo lote também cala. O resto (meu finished,
            # player_finished, resultado) segue tratado.
            if code in _OPPONENT_ONESHOT_CODES and (
                    state == "finished"
                    or getattr(self, "_online_i_finished", False)):
                continue
            self._handle_race_event(normalized)
        # Etapa 5B: evento/snapshot de fim tratado acima pode ter
        # encerrado a corrida -- nada de engine_update/posicional
        # depois (religava o motor na tela de resultado).
        if self.state != ST_ONLINE_RACE:
            return
        if state == "finished":
            results = _get(snapshot, "results") or getattr(self.net, "results", None)
            if results:
                self._finish_online(results)
                return
            # Corrida encerrada no servidor, resultados ainda a
            # caminho: nada de motor/posicional a partir deste
            # snapshot -- o _engine_update incondicional daqui
            # religava o loop do jogador enquanto ele aguardava
            # (bloqueante do re-julgamento da 5B). Para os
            # motores e aguarda a mensagem de resultados.
            self._engine_stop()
            return
        if getattr(self, "_online_i_finished", False):
            # Já terminei e aguardo os outros: posição/volta do
            # snapshot não religam motor nem áudio posicional.
            # (Os eventos acima já foram tratados; o resultado
            # final chega por race_finished/snapshot finished.)
            return
        me = self._online_me()
        if me is not None:
            # lap="dois" após volta numérica levantava no >;
            # posição/volta só entram como int seguro ou None.
            position = _safe_int(_get(me, "position"), None,
                                 lo=1, hi=99)
            lap = _safe_int(_get(me, "lap"), None, lo=1, hi=99)
            if position is not None and self._online_last_position is not None \
                    and position != self._online_last_position \
                    and not events:
                self._handle_race_event(("position", {"position": position}))
            if lap is not None and self._online_last_lap is not None \
                    and lap > self._online_last_lap and not events:
                self._handle_race_event(("lap", {"lap": lap}))
            self._online_last_position = position
            self._online_last_lap = lap
            self._engine_update(
                _safe_float(_get(me, "speed"), 0.0,
                            lo=-20.0, hi=80.0),
                _safe_float(_get(me, "lateral"), 0.0,
                            lo=-1.6, hi=1.6))
            self._update_positional_audio()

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
            steer, accelerate, brake, use_item, drift = \
                self._read_driving_input()
            self._drift_held = bool(drift)
            try:
                self.net.send_input(steer, accelerate, brake, use_item,
                                    drift=drift)
            except Exception as exc:
                self._online_error(exc, "Conexão perdida durante a corrida")

    def _finish_online(self, results):
        if self.state == ST_ONLINE_FINISHED:
            return
        self._engine_stop()
        self.play("finish")
        self._music("results")
        ranking = _safe_list(results, _MAX_PLAYERS) \
            or _safe_list(_get(results, "ranking"), _MAX_PLAYERS) \
            or _safe_list(_get(results, "players"), _MAX_PLAYERS)
        my_id = getattr(self.net, "player_id", None) if self.net else None
        entries = []
        for i, entry in enumerate(ranking, start=1):
            name = _safe_name(
                entry if isinstance(entry, str)
                else _get(entry, "name"), "")
            if not name:
                continue
            position = _safe_int(_get(entry, "position"), i,
                                 lo=1, hi=99)
            race_time = _safe_float(_get(entry, "time"), None,
                                    lo=0.0, hi=1e7)
            pid = _safe_id(_get(entry, "id")) \
                or _safe_id(_get(entry, "player_id"))
            is_me = my_id is not None and pid is not None \
                and str(pid) == str(my_id)[:64]
            estimated = bool(_get(entry, "estimated", False)
                             or _get(entry, "estimated_finish", False)
                             or _get(entry, "finished", None) is False)
            entries.append((position, name, race_time, is_me,
                            estimated))
        # Posições únicas 1..N mesmo se o servidor mandar duplicadas.
        entries.sort(key=lambda entry: entry[0])
        entries = [(index, name, race_time, is_me, estimated)
                   for index, (_pos, name, race_time, is_me, estimated)
                   in enumerate(entries, start=1)]
        self._result_lines = []
        self._result_rows = []
        spoken = []
        my_position = None
        for position, name, race_time, is_me, estimated in entries:
            if isinstance(race_time, (int, float)) and race_time > 0:
                time_label = (f"tempo estimado "
                              f"{self._format_time(race_time)}"
                              if estimated else
                              self._format_time(race_time))
            else:
                time_label = "tempo estimado indisponível"
                estimated = True
            line = (f"{position}º  {name}"
                    + (" (você)" if is_me else "")
                    + f"  —  {time_label}")
            self._result_lines.append(line)
            self._result_rows.append(
                (position, name, time_label, is_me, estimated))
            spoken.append(f"{position}º, {name}"
                          + (" (você)" if is_me else "")
                          + f", {time_label}")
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
        self._music("menu", force=True)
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
    @staticmethod
    def _assign_positions(player_entry, opponents):
        """Fonte única de posição (B3): 1..N sem duplicar nem pular.

        Jogador e oponentes são ranqueados juntos (terminou primeiro,
        pelo tempo; depois, pela distância). Empate de distância — a
        largada, com todos em 0 — desempata pela dica de grid/servidor
        (``position_hint``), nunca gerando dois 4º sem 1º.
        """
        everyone = [player_entry] + list(opponents)

        def sort_key(entry):
            # Fronteira snapshot (correção 5): distance/hint/
            # finish_time de tipo errado ou gigante não levantam.
            hint = _safe_int(entry.get("position_hint"), 999,
                             lo=1, hi=999)
            finish_time = _safe_float(entry.get("finish_time"), 0.0,
                                      lo=0.0, hi=1e7)
            return (
                0 if entry.get("finished") else 1,
                finish_time if entry.get("finished") else 0.0,
                -_safe_float(entry.get("distance"), 0.0,
                             lo=-1e6, hi=1e7),
                hint,
            )

        for index, entry in enumerate(sorted(everyone, key=sort_key),
                                      start=1):
            entry["position"] = index
        return player_entry["position"]

    def _stable_color_index(self, key, name=None):
        """Cor fixa do piloto (v15): tabela por nome, senao memoria.

        Offline, Luna e sempre vermelha, Theo laranja etc. Online,
        a primeira vez que um id aparece ele ganha a menor cor livre
        e guarda para sempre na sessao — snapshot reordenado por
        posicao ou alguem saindo nao troca a cor de ninguem.
        """
        if _art_mod is not None and hasattr(_art_mod, "pilot_identity"):
            identity = _art_mod.pilot_identity(_safe_text(name, 64))
            if identity is not None and identity["color_index"]:
                return identity["color_index"]
        cache = getattr(self, "_stable_color_by_key", None)
        if cache is None:
            cache = self._stable_color_by_key = {}
        if len(cache) > 128:
            cache.clear()
        # Correção 6: chave truncada -- id/nome gigante não vira
        # hash O(n) por frame nem entrada eterna no cache.
        key = _safe_text(key, 64) or _safe_text(name, 64) or "piloto"
        if key not in cache:
            used = set(cache.values())
            cache[key] = next(
                (i for i in range(1, len(KART_COLORS)) if i not in used),
                1 + len(cache) % max(1, len(KART_COLORS) - 1))
        return cache[key]

    @staticmethod
    def _kart_state_fields(src):
        """Estados ativos de um kart (dict do snapshot ou objeto).

        Fonte única p/ HUD/Tab/render: escudo, boost (+origem),
        rotação, recuperação (grip), raio (slow), drift
        (carregando/carga/nível), vácuo e derrapagem. Snapshot
        antigo sem os campos novos degrada para zero/False.
        """
        def num(*names):
            for name in names:
                value = _get(src, name)
                if isinstance(value, (int, float)) \
                        and not isinstance(value, bool):
                    # OverflowError de inteiro gigante (10**400)
                    # vira 0 via _safe_float, sem desligar o 3D.
                    return _safe_float(value, 0.0, lo=-100.0, hi=100.0)
            return 0.0
        # Correção 6: estados em faixas físicas (tempo de efeito
        # não é 1e308) e boost_source só dos conhecidos/truncado.
        def clamped(lo, hi, *names):
            return max(lo, min(hi, num(*names)))
        slip_factor = clamped(1.0, 1.2, "slipstream_factor") \
            if num("slipstream_factor") else 1.0
        raw_source = _safe_text(_get(src, "boost_source"), 24)
        return {
            "vehicle": _normalize_vehicle(_get(src, "vehicle")),
            "shield": clamped(0.0, 10.0, "shield_time", "shield"),
            "boost": clamped(0.0, 10.0, "boost_time", "boost"),
            "boost_factor": clamped(0.5, 2.0, "boost_factor")
            if num("boost_factor") else 1.35,
            "boost_source": raw_source if raw_source in (
                "turbo", "drift", "vacuo", "recuperacao") else "",
            "spin": clamped(0.0, 5.0, "spin_time", "spin"),
            "grip": clamped(0.0, 10.0, "grip_time", "grip"),
            "slow": clamped(0.0, 10.0, "slow_time", "slow"),
            "drifting": bool(_get(src, "drifting", False)),
            "drift_charge": clamped(0.0, 3.0, "drift_charge"),
            "drift_tier": max(0, min(2, int(num("drift_tier")))),
            "drift_cooldown": clamped(0.0, 10.0, "drift_cooldown"),
            "drift_locked": bool(_get(src, "drift_locked", False)),
            "slipstream": bool(_get(src, "slipstream", False))
            or slip_factor > 1.02,
            "slipstream_factor": slip_factor,
            "slipstream_time": clamped(0.0, 10.0,
                                       "slipstream_time"),
            "slide": _safe_float(_get(src, "slide"), 0.0,
                                 lo=0.0, hi=1.0),
        }

    def _race_view(self):
        """Estado da corrida num formato só, para desenhar e posicionar sons.

        Offline lê ``self.race``; online lê o snapshot do servidor.
        Devolve ``None`` fora de corrida.
        """
        total_laps = _safe_int(getattr(self.settings, "laps", 3),
                               3, lo=1, hi=10)
        if self.state in (ST_ONLINE_RACE, ST_ONLINE_FINISHED) \
                and self._online_snapshot is not None:
            snapshot = self._online_snapshot
            me = self._online_me() or {}
            players = _safe_list(_get(snapshot, "players"),
                                 _MAX_PLAYERS) \
                or _safe_list(_get(snapshot, "karts"), _MAX_PLAYERS)
            snap_track = _safe_int(_get(snapshot, "track_index"),
                                   None, lo=-1000, hi=1000)
            if snap_track is None:
                snap_track = _safe_int(self._lobby_track_index, None,
                                       lo=-1000, hi=1000)
            track_index = self._clamp_track(
                snap_track if snap_track is not None
                else self.selected_track_index)
            track = self.tracks[track_index]
            snap_laps = _safe_int(_get(snapshot, "laps"), None,
                                  lo=1, hi=10)
            if snap_laps is None:
                snap_laps = _safe_int(self._lobby_laps, None,
                                      lo=1, hi=10)
            laps = snap_laps or total_laps
            opponents = []
            for index, player in enumerate(players):
                if player is me or len(opponents) >= _MAX_OPPONENTS:
                    continue
                opponents.append({
                    "id": _safe_id(_get(player, "id"))
                          or _safe_id(_get(player, "player_id"))
                          or _safe_name(_get(player, "name")),
                    "name": _safe_name(_get(player, "name")),
                    "distance": _safe_float(
                        _get(player, "distance"), 0.0,
                        lo=-1e6, hi=1e7),
                    "lateral": _safe_float(
                        _get(player, "lateral"), 0.0,
                        lo=-1.6, hi=1.6),
                    "speed": _safe_float(
                        _get(player, "speed"), 0.0,
                        lo=-20.0, hi=80.0),
                    "item": known_item(_get(player, "item")),
                    "position": None,
                    "position_hint": _safe_int(
                        _get(player, "position"), None,
                        lo=1, hi=99),
                    "lap": _safe_int(_get(player, "lap"), None,
                                     lo=1, hi=99),
                    **self._kart_state_fields(player),
                    "finished": bool(_get(player, "finished", False)),
                    "finish_time": _safe_float(
                        _get(player, "finish_time"), None,
                        lo=0.0, hi=1e7),
                    "estimated": bool(_get(player, "estimated", False)
                                      or _get(player, "estimated_finish",
                                              False)),
                    # Cor fixa por id/nome (v15), nunca pela ordem
                    # do snapshot (que muda com a posicao).
                    "color_index": self._stable_color_index(
                        _safe_id(_get(player, "id"))
                        or _safe_id(_get(player, "player_id"))
                        or _safe_name(_get(player, "name")),
                        _safe_name(_get(player, "name"))),
                })
            me_entry = {
                "distance": _safe_float(_get(me, "distance"), 0.0,
                                        lo=-1e6, hi=1e7),
                "finished": bool(_get(me, "finished", False)),
                "finish_time": _safe_float(
                    _get(me, "finish_time"), None, lo=0.0, hi=1e7),
                "position_hint": _safe_int(_get(me, "position"),
                                           None, lo=1, hi=99),
            }
            my_position = self._assign_positions(me_entry, opponents)
            pools = []
            for pool in (_safe_list(_get(snapshot, "oil_pools"),
                                    _MAX_POOLS)
                         or _safe_list(_get(snapshot, "pools"),
                                       _MAX_POOLS)
                         or _safe_list(_get(snapshot, "oil"),
                                       _MAX_POOLS)):
                pools.append({
                    "distance": _safe_float(
                        _get(pool, "distance"), 0.0,
                        lo=-1e6, hi=1e7),
                    "lateral": _safe_float(
                        _get(pool, "lateral"), 0.0,
                        lo=-1.6, hi=1.6),
                    "owner": _safe_id(_get(pool, "owner")),
                })
            projectiles = [{
                "id": _safe_projectile_id(
                    _get(proj, "projectile_id"))
                    or _safe_projectile_id(_get(proj, "id"))
                    or _safe_projectile_id(_get(proj, "uid")),
                "distance": _safe_float(
                    _get(proj, "distance"), 0.0, lo=-1e6, hi=1e7),
                "lateral": _safe_float(
                    _get(proj, "lateral"), 0.0, lo=-1.6, hi=1.6),
                "owner": _safe_id(_get(proj, "owner")),
            } for proj in _safe_list(_get(snapshot, "projectiles"),
                                     _MAX_PROJECTILES)]
            raw_state = _safe_text(_get(snapshot, "state"), 24)
            return {
                "track": track, "track_index": track_index,
                "distance": _safe_float(_get(me, "distance"), 0.0,
                                        lo=-1e6, hi=1e7),
                "lateral": _safe_float(_get(me, "lateral"), 0.0,
                                       lo=-1.6, hi=1.6),
                "speed": _safe_float(_get(me, "speed"), 0.0,
                                     lo=-20.0, hi=80.0),
                "item": known_item(_get(me, "item")),
                "position": my_position,
                "lap": _safe_int(_get(me, "lap"), None,
                                 lo=1, hi=99),
                "time": _safe_float(_get(snapshot, "time"), 0.0,
                                    lo=0.0, hi=1e7),
                "countdown": _safe_int(
                    _get(snapshot, "countdown"), None, lo=0, hi=99),
                "race_state": raw_state if raw_state in (
                    "countdown", "racing", "running", "finished",
                    "lobby") else "racing",
                "total_laps": laps,
                "total_distance": track.lap_length * laps,
                **self._kart_state_fields(me),
                "finished": bool(_get(me, "finished", False)),
                "finish_time": _safe_float(
                    _get(me, "finish_time"), None, lo=0.0, hi=1e7),
                "estimated": bool(_get(me, "estimated", False)
                                  or _get(me, "estimated_finish", False)),
                "opponents": opponents, "pools": pools,
                "projectiles": projectiles,
            }
        race = self.race
        if race is None:
            return None
        player = getattr(race, "player", None)
        if player is None:
            return None
        track = getattr(race, "track", None) or \
            self.tracks[self.selected_track_index]
        laps = _safe_int(getattr(race, "laps", total_laps),
                         total_laps, lo=1, hi=10)
        opponents = []
        for index, opponent in enumerate(_safe_list(
                getattr(race, "opponents", []), _MAX_OPPONENTS)):
            opponents.append({
                "id": _safe_id(getattr(opponent, "name", index))
                or index,
                "name": _safe_name(getattr(opponent, "name", "Piloto")),
                "distance": _safe_float(getattr(opponent, "distance", 0.0), 0.0, lo=-1e6, hi=1e7),
                "lateral": _safe_float(getattr(opponent, "lateral", 0.0), 0.0, lo=-1.6, hi=1.6),
                "speed": _safe_float(getattr(opponent, "speed", 0.0), 0.0, lo=-20.0, hi=80.0),
                "item": known_item(getattr(opponent, "item", None)),
                "position": None,
                "lap": None,
                **self._kart_state_fields(opponent),
                "finished": bool(getattr(opponent, "finished", False)),
                "finish_time": _safe_float(getattr(opponent, "finish_time", None), None, lo=0.0, hi=1e7),
                "estimated": bool(
                    getattr(opponent, "estimated_finish", False)
                    or getattr(opponent, "estimated", False)),
                "color_index": self._stable_color_index(
                    getattr(opponent, "name", index),
                    getattr(opponent, "name", None)),
            })
        # Fonte única de posição (B3): jogador e oponentes ranqueados
        # juntos. Na contagem todos estão em distância 0 e o desempate
        # é o grid: jogador no slot dele, oponentes nos demais slots.
        grid_position = getattr(race, "position", None)
        if not isinstance(grid_position, int) \
                or not 1 <= grid_position <= len(opponents) + 1:
            grid_position = len(opponents) // 2 + 1
        for index, opponent in enumerate(opponents):
            slot = index + 1
            opponent["position_hint"] = slot if slot < grid_position \
                else slot + 1
        player_entry = {
            "distance": _safe_float(getattr(player, "distance", 0.0), 0.0, lo=-1e6, hi=1e7),
            "finished": bool(getattr(player, "finished", False)),
            "finish_time": _safe_float(getattr(player, "finish_time", None), None, lo=0.0, hi=1e7),
            "position_hint": grid_position,
        }
        my_position = self._assign_positions(player_entry, opponents)
        pools = []
        for pool in (_safe_list(getattr(race, "_pools", None),
                                _MAX_POOLS)
                     or _safe_list(getattr(race, "pools", None),
                                   _MAX_POOLS)
                     or _safe_list(getattr(race, "oil_pools", None),
                                   _MAX_POOLS)):
            pools.append({
                "distance": _safe_float(
                    _get(pool, "distance"), 0.0, lo=-1e6, hi=1e7),
                "lateral": _safe_float(
                    _get(pool, "lateral"), 0.0, lo=-1.6, hi=1.6),
                "owner": _safe_id(_get(pool, "owner")),
            })
        projectiles = [{
            "id": _safe_projectile_id(_get(proj, "uid")),
            "distance": _safe_float(
                _get(proj, "distance"), 0.0, lo=-1e6, hi=1e7),
            "lateral": _safe_float(
                _get(proj, "lateral"), 0.0, lo=-1.6, hi=1.6),
            "owner": _safe_id(_get(proj, "owner")),
        } for proj in _safe_list(getattr(race, "_projectiles", None),
                                 _MAX_PROJECTILES)]
        return {
            "track": track,
            "track_index": self._clamp_track(
                _safe_int(self.selected_track_index, 0,
                          lo=-1000, hi=1000)),
            "distance": _safe_float(getattr(player, "distance", 0.0), 0.0, lo=-1e6, hi=1e7),
            "lateral": _safe_float(getattr(player, "lateral", 0.0), 0.0, lo=-1.6, hi=1.6),
            "speed": _safe_float(getattr(player, "speed", 0.0), 0.0, lo=-20.0, hi=80.0),
            "item": known_item(getattr(player, "item", None)),
            "position": my_position,
            "lap": _safe_int(getattr(race, "lap", None), None, lo=1, hi=99),
            "time": _safe_float(getattr(race, "time", 0.0), 0.0, lo=0.0, hi=1e7),
            "countdown": _safe_int(getattr(race, "countdown", None), None, lo=0, hi=99),
            "race_state": _safe_text(getattr(race, "state", None), 24)
            if _safe_text(getattr(race, "state", None), 24) in (
                "countdown", "racing", "running", "finished",
                "lobby") else "racing",
            "total_laps": laps,
            "total_distance": track.lap_length * laps,
            **self._kart_state_fields(player),
            "finished": bool(getattr(player, "finished", False)),
            "finish_time": _safe_float(getattr(player, "finish_time", None), None, lo=0.0, hi=1e7),
            "estimated": bool(getattr(player, "estimated_finish", False)
                              or getattr(player, "estimated", False)),
            "opponents": opponents, "pools": pools,
            "projectiles": projectiles,
        }

    # -- desenho: utilidades -----------------------------------------------------
    def _font(self, size, bold=True):
        # Piso de 25 e escala de baixa visão em TODA fonte do cliente:
        # nada de auto-shrink abaixo de 25 para caber (B6) — quem não
        # cabe é truncado, quebrado em linhas ou rolado.
        size = self._scaled_font_size(size)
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
            # Mesmo 0,68x do art.get_font (ver _refresh_fonts).
            scale = getattr(_art_mod, "_FONT_SCALE", 0.68) \
                if _art_mod is not None else 0.68
            cache[key] = pygame.font.SysFont(
                None, max(9, int(round(size * scale))), bold=bold)
        return cache[key]

    def _fit_text(self, text, font, max_width):
        """Trunca com reticências sem reduzir a fonte abaixo de 25."""
        text = str(text)[:500]  # correção 6: sem loop quadrático
        if font.size(text)[0] <= max_width:
            return text
        while text and font.size(text + "…")[0] > max_width:
            text = text[:-1]
        return text + "…" if text else "…"

    def _text_surface(self, text, font, color):
        """Superficie de texto em cache (Etapa 2A).

        O HUD redesenhava ~15 textos com ``font.render`` a cada
        quadro (rotulos fixos inclusive); render de fonte e o
        item mais caro do HUD. Cache por (fonte, texto, cor) com
        teto; limpo ao trocar fontes/escala e no encerramento
        (superficie de sessao encerrada nao pode reusar).
        """
        cache = getattr(self, "_text_surface_cache", None)
        if cache is None:
            cache = self._text_surface_cache = {}
        # Correção 6: chave/render truncados (texto hostil gigante
        # não vira superfície nem hash O(n) por frame).
        text = str(text)[:300]
        try:
            color_key = tuple(max(0, min(255, int(c)))
                              for c in list(color)[:4])
        except (TypeError, ValueError, OverflowError):
            color_key = (255, 255, 255)
        color = color_key
        key = (id(font), text, color_key)
        surface = cache.get(key)
        if surface is None:
            if len(cache) > 512:
                cache.clear()
            surface = font.render(text, True, color)
            cache[key] = surface
        return surface

    def _draw_text(self, text, y, font, color=(255, 255, 255), x=60):
        surface = self._text_surface(str(text)[:110], font, color)
        self.screen.blit(surface, (x, y))
        return surface.get_width()

    def _text_center(self, text, y, font, color=(255, 255, 255), x=None,
                     shadow=True):
        if x is None:
            x = WINDOW_SIZE[0] // 2
        surface = self._text_surface(str(text), font, color)
        rect = surface.get_rect(midtop=(x, y))
        if shadow:
            dark = self._text_surface(str(text), font, (10, 10, 25))
            self.screen.blit(dark, rect.move(3, 3))
        self.screen.blit(surface, rect)
        return rect

    def _wrap_lines(self, text, font, width):
        lines, line = [], ""
        for word in str(text)[:4000].split()[:400]:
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

    #: Proporção desenhada do logo completo (assets/logo.png: 1200x520).
    _LOGO_ASPECT = 1200.0 / 520.0
    _SLOGAN = "CORRIDA ACESSÍVEL PARA TODOS"

    def _compact_logo_fn(self):
        """Lockup compacto do art.py, se o designer já o expôs."""
        if _art_mod is None:
            return None
        names = ["draw_logo_compact", "draw_compact_logo",
                 "draw_lockup_compact", "draw_compact_lockup",
                 "draw_logo_lockup", "make_logo_compact",
                 "make_compact_logo", "logo_compact_surface",
                 "compact_logo_surface"]
        for name in dir(_art_mod):
            lowered = name.lower()
            if ("compact" in lowered or "lockup" in lowered) \
                    and ("logo" in lowered or "lockup" in lowered) \
                    and name not in names:
                names.append(name)
        for name in names:
            fn = getattr(_art_mod, name, None)
            if callable(fn):
                return fn
        return None

    def _compact_logo_aspect(self):
        for name in ("LOGO_COMPACT_ASPECT", "COMPACT_LOGO_ASPECT",
                     "LOGO_LOCKUP_ASPECT", "LOCKUP_ASPECT",
                     "LOGO_COMPACT_RATIO", "COMPACT_LOGO_RATIO"):
            value = getattr(_art_mod, name, None) if _art_mod else None
            if isinstance(value, (int, float)) and value > 0.5:
                return float(value)
            if isinstance(value, (tuple, list)) and len(value) == 2 \
                    and value[1]:
                return float(value[0]) / float(value[1])
        for name in ("LOGO_COMPACT_SIZE", "COMPACT_LOGO_SIZE",
                     "LOGO_LOCKUP_SIZE"):
            value = getattr(_art_mod, name, None) if _art_mod else None
            if isinstance(value, (tuple, list)) and len(value) == 2 \
                    and value[1]:
                return float(value[0]) / float(value[1])
        return None

    def _call_compact_logo(self, fn, width, height):
        """Chama o lockup compacto em qualquer assinatura usual."""
        surface = pygame.Surface((width, height), pygame.SRCALPHA)
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            params = {}
        attempts = []
        if "subtitle" in params:
            attempts.append(lambda: fn(surface, (0, 0, width, height),
                                       subtitle=True))
        attempts += [
            lambda: fn(surface, (0, 0, width, height)),
            lambda: fn(surface, 0, 0, width, height),
            lambda: fn(width, height),
            lambda: fn((width, height)),
        ]
        for attempt in attempts:
            try:
                result = attempt()
            except Exception:
                continue
            candidate = result if isinstance(result, pygame.Surface) \
                else surface
            if candidate.get_width() > 0 and _surface_has_pixels(candidate):
                if candidate.get_size() != (width, height):
                    candidate = pygame.transform.smoothscale(
                        candidate, (width, height))
                return candidate
            surface.fill((0, 0, 0, 0))
        return None

    def _draw_logo(self, rect, subtitle=True):
        """Logo oficial com cache; False sem art.py.

        Sem lockup compacto, o logo completo entra em letterbox na
        proporção desenhada (1200x520) dentro de ``rect`` — nunca
        espremido em 580x158/680x124 — e sem o slogan embutido (que
        cairia para ~13 px): o slogan é desenhado pelo cliente a
        25 px ou mais, ou omitido se não couber.
        """
        if _art_mod is None:
            return False
        x, y, width, height = (int(value) for value in rect)
        compact = self._compact_logo_fn()
        if compact is not None:
            surface = self._art_surface(
                ("logo_compact", width, height), (width, height),
                lambda surf: surf.blit(
                    self._call_compact_logo(compact, width, height)
                    or pygame.Surface((width, height), pygame.SRCALPHA),
                    (0, 0)))
            if _surface_has_pixels(surface):
                self.screen.blit(surface, (x, y))
                return True
        draw_logo = getattr(_art_mod, "draw_logo", None)
        if not callable(draw_logo):
            return False
        logo_w = min(width, int(height * self._LOGO_ASPECT))
        logo_h = int(logo_w / self._LOGO_ASPECT)
        if logo_h > height:
            logo_h = height
            logo_w = int(logo_h * self._LOGO_ASPECT)
        surface = self._art_surface(
            ("logo", logo_w, logo_h, False), (logo_w, logo_h),
            lambda surf: draw_logo(surf, (0, 0, logo_w, logo_h),
                                   subtitle=False))
        self.screen.blit(surface, (x + (width - logo_w) // 2,
                                   y + (height - logo_h) // 2))
        return True

    def _draw_logo_panel(self, top=18, subtitle=True, logo_w=540,
                         logo_h=150, x=30):
        """Logo direto sobre o céu da cena hero, sem caixa empilhada.

        A cena de fundo já é azul-marinho no topo, então o lockup
        compacto entra sem painel (``panel=False``), alinhado à
        esquerda, e o kart hero ocupa a direita da composição.
        Devolve o y abaixo do logo. Sem art.py, devolve None (o
        cliente desenha título). Na tela inicial o logo entra maior e
        sem slogan (``subtitle=False``): o símbolo/kart fica legível
        e some o microtexto do slogan, que a pergunta já contextualiza.
        """
        if _art_mod is None:
            return None
        draw_compact = getattr(_art_mod, "draw_logo_compact", None)
        if callable(draw_compact):
            surface = self._art_surface(
                ("logo_hero", logo_w, logo_h, bool(subtitle)),
                (logo_w, logo_h),
                lambda surf: draw_compact(
                    surf, (0, 0, logo_w, logo_h), subtitle=subtitle,
                    panel=False))
            self.screen.blit(surface, (x, top))
            return top + logo_h
        if self._draw_logo((x, top, logo_w, logo_h),
                           subtitle=subtitle):
            return top + logo_h
        return None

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

    def _panel(self, rect, alpha=248, color=(12, 16, 38), radius=22,
               border=(72, 122, 172), alpha_floor=242):
        # B4: painel atrás de texto é opaco (alpha >= 242; 255 no alto
        # contraste), salvo translucidez leve pedida com piso.
        alpha = self._panel_alpha(alpha, floor=alpha_floor)
        if self._hc():
            color = (0, 0, 0) if tuple(color) == (12, 16, 38) else color
            if border:
                border = (255, 255, 255)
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
        glow = pygame.Surface((150, 150), pygame.SRCALPHA)
        pygame.draw.circle(glow, theme["sun"] + (52,), (75, 75), 72)
        self.screen.blit(glow, (sun_x - 75, sun_y - 75))
        pygame.draw.circle(self.screen, theme["sun"], (sun_x, sun_y), 30)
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

    def _draw_scenery_item(self, kind, x, y_bottom, size, variant,
                           direction=None):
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
            # Direção vem da curva real (curve_at), nunca do variant.
            if direction not in (-1, 1):
                return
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
                   boost=False, bounce=0.0, vehicle="carro"):
        """Kart do designer (art.draw_kart), em cache por variante.

        ``tilt`` segue a convenção do cliente (-1..1, como o volante);
        aqui vira graus para o art.py. Turbo acende as chamas, escudo
        desenha a bolha e o giro do óleo oscila — os mesmos estados que
        a voz e os sons anunciam. Sem art.py, usa o desenho interno.
        A moto (Etapa 5D) tem silhueta própria estreita no desenho
        interno -- o art.py só desenha kart, e reusá-lo para a moto
        apagaria a distinção que o cartão e o 3D mostram.
        """
        if _normalize_vehicle(vehicle) == "moto" or _art_mod is None \
                or width < 8:
            self._draw_kart_fallback(
                cx, bottom, width, color, name=name, is_player=is_player,
                tilt=tilt, spin=spin, shield=shield, boost=boost,
                bounce=bounce, vehicle=vehicle)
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
                surf, (0, 0, qsize, qsize), item, panel=False))
        self.screen.blit(surface, (int(cx - qsize / 2),
                                   int(cy - qsize / 2)))

    def _draw_item_box(self, cx, cy, size):
        """Caixa de item do designer (art.draw_item_box), em cache.

        O brilho pulsante entra em degraus no cache; a caixa também é
        indicada por pings posicionais e pela voz, nunca só pelo desenho.
        """
        # Sombra no chão: a caixa flutua, mas ancorada na pista.
        shadow = pygame.Surface((int(size * 1.15), max(4, int(size * 0.3))),
                                pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 120), shadow.get_rect())
        self.screen.blit(shadow, (cx - size * 0.575, cy + size * 0.62))
        if _art_mod is None or size < 7:
            self._draw_item_box_fallback(cx, cy, size)
            return
        now = time.monotonic()
        bob = 0.0 if self._reduce_motion() else \
            math.sin(now * 3.2 + cx * 0.05) * size * 0.08
        qsize = max(8, int(round(size / 2.0) * 2))
        pulse = 0.5 if self._reduce_motion() else \
            (round((now % 1.0) / 0.25) * 0.25) % 1.0
        surf_size = int(qsize * 1.9) + 8
        surface = self._art_surface(
            ("item_box", qsize, pulse), (surf_size, surf_size),
            lambda surf: _art_mod.draw_item_box(
                surf, surf_size // 2, surf_size // 2, qsize, pulse=pulse))
        self.screen.blit(surface, (int(cx - surf_size / 2),
                                   int(cy + bob - surf_size / 2)))

    def _draw_moto_fallback(self, cx, bottom, width, color, name=None,
                            is_player=False, tilt=0.0, spin=0.0,
                            shield=False, boost=False, bounce=0.0):
        """Moto vista de trás (pseudo-3D, Etapa 5D).

        Silhueta estreita e alta, inconfundível com o kart largo:
        uma roda traseira central, rabeta alta, escapamento lateral
        único, guidão largo com manoplas, pernas dobradas e piloto
        inclinado sobre o tanque. Inclina com o volante/curva.
        """
        if width < 8:
            return
        now = time.monotonic()
        if spin > 0:
            tilt += math.sin(now * 16.0) * 0.9
        lean = tilt * width * 0.16
        height = width * 1.05
        bottom = bottom + bounce
        dark = _shade(color, 0.62)
        light = _shade(color, 1.28)
        # Sombra estreita no chão.
        shadow = pygame.Surface((int(width * 0.72), int(width * 0.22)),
                                pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 105), shadow.get_rect())
        self.screen.blit(shadow, (cx - width * 0.36, bottom - width * 0.12))
        # Chama única do turbo, no escapamento lateral direito.
        if boost:
            flicker = 0.75 + 0.35 * math.sin(now * 42.0 + cx)
            ex = cx + width * 0.20 + lean * 0.3
            ey = bottom - height * 0.24
            length = width * 0.46 * flicker
            pygame.draw.polygon(self.screen, (255, 120, 25), [
                (ex - width * 0.05, ey), (ex + width * 0.05, ey),
                (ex, ey + length)])
            pygame.draw.polygon(self.screen, (255, 215, 80), [
                (ex - width * 0.027, ey), (ex + width * 0.027, ey),
                (ex, ey + length * 0.62)])
        # Roda traseira central (estreita e alta) + roda dianteira
        # menor aparecendo acima, em linha.
        wheel_w, wheel_h = width * 0.20, height * 0.52
        wx = cx - wheel_w / 2 + lean * 0.2
        wy = bottom - wheel_h
        pygame.draw.rect(self.screen, (22, 22, 26),
                         (wx, wy, wheel_w, wheel_h),
                         border_radius=int(wheel_w * 0.42))
        pygame.draw.rect(self.screen, (52, 52, 58),
                         (wx + wheel_w * 0.18, wy + wheel_h * 0.08,
                          wheel_w * 0.64, wheel_h * 0.84),
                         border_radius=int(wheel_w * 0.3))
        pygame.draw.circle(self.screen, (185, 190, 198),
                           (int(cx + lean * 0.2),
                            int(bottom - wheel_h * 0.42)),
                           max(2, int(width * 0.045)))
        front_w, front_h = width * 0.13, height * 0.34
        pygame.draw.rect(
            self.screen, (22, 22, 26),
            (cx - front_w / 2 + lean * 0.7,
             bottom - height * 0.42 - front_h, front_w, front_h),
            border_radius=int(front_w * 0.42))
        # Rabeta alta e tanque estreitos.
        pygame.draw.polygon(self.screen, dark, [
            (cx - width * 0.16 + lean * 0.4, bottom - height * 0.30),
            (cx - width * 0.10 + lean, bottom - height * 0.62),
            (cx + width * 0.10 + lean, bottom - height * 0.62),
            (cx + width * 0.16 + lean * 0.4, bottom - height * 0.30)])
        pygame.draw.polygon(self.screen, color, [
            (cx - width * 0.13 + lean * 0.5, bottom - height * 0.34),
            (cx - width * 0.07 + lean, bottom - height * 0.60),
            (cx + width * 0.07 + lean, bottom - height * 0.60),
            (cx + width * 0.13 + lean * 0.5, bottom - height * 0.34)])
        pygame.draw.polygon(self.screen, light, [
            (cx - width * 0.04 + lean * 0.6, bottom - height * 0.36),
            (cx + width * 0.04 + lean * 0.6, bottom - height * 0.36),
            (cx + width * 0.03 + lean, bottom - height * 0.58),
            (cx - width * 0.03 + lean, bottom - height * 0.58)])
        # Lanterna e placa traseira.
        pygame.draw.rect(
            self.screen, (235, 45, 45),
            (cx - width * 0.07 + lean * 0.55, bottom - height * 0.40,
             width * 0.14, max(3, height * 0.045)), border_radius=3)
        pygame.draw.rect(
            self.screen, (245, 245, 250),
            (cx - width * 0.09 + lean * 0.45, bottom - height * 0.33,
             width * 0.18, max(4, height * 0.09)), border_radius=2)
        # Escapamento lateral único.
        pygame.draw.circle(
            self.screen, (150, 155, 165),
            (int(cx + width * 0.20 + lean * 0.3),
             int(bottom - height * 0.24)), max(2, int(width * 0.05)))
        pygame.draw.circle(
            self.screen, (28, 28, 32),
            (int(cx + width * 0.20 + lean * 0.3),
             int(bottom - height * 0.24)), max(1, int(width * 0.028)))
        # Pernas dobradas e botas dos dois lados do tanque.
        for side in (-1, 1):
            knee = (cx + side * width * 0.24 + lean * 0.8,
                    bottom - height * 0.46)
            hip = (cx + side * width * 0.10 + lean,
                   bottom - height * 0.62)
            boot = (cx + side * width * 0.22 + lean * 0.5,
                    bottom - height * 0.26)
            pygame.draw.lines(self.screen, (38, 42, 66), False,
                              [hip, knee, boot],
                              max(3, int(width * 0.09)))
            pygame.draw.circle(self.screen, (24, 24, 30),
                               (int(boot[0]), int(boot[1])),
                               max(2, int(width * 0.055)))
        # Tronco inclinado sobre o tanque + braços ao guidão.
        shoulder_y = bottom - height * 0.82
        pygame.draw.polygon(self.screen, (38, 42, 66), [
            (cx - width * 0.15 + lean, bottom - height * 0.60),
            (cx - width * 0.17 + lean * 1.2, shoulder_y),
            (cx + width * 0.17 + lean * 1.2, shoulder_y),
            (cx + width * 0.15 + lean, bottom - height * 0.60)])
        pygame.draw.polygon(self.screen, color, [
            (cx - width * 0.09 + lean * 1.05, bottom - height * 0.62),
            (cx - width * 0.10 + lean * 1.2, shoulder_y + height * 0.03),
            (cx + width * 0.10 + lean * 1.2, shoulder_y + height * 0.03),
            (cx + width * 0.09 + lean * 1.05, bottom - height * 0.62)])
        bar_y = bottom - height * 0.72
        for side in (-1, 1):
            hand = (cx + side * width * 0.34 + lean * 1.25, bar_y)
            pygame.draw.line(
                self.screen, (38, 42, 66),
                (cx + side * width * 0.15 + lean * 1.2, shoulder_y),
                hand, max(3, int(width * 0.075)))
            pygame.draw.circle(self.screen, (24, 24, 30),
                               (int(hand[0]), int(hand[1])),
                               max(2, int(width * 0.05)))
        pygame.draw.line(
            self.screen, (70, 72, 78),
            (cx - width * 0.34 + lean * 1.25, bar_y),
            (cx + width * 0.34 + lean * 1.25, bar_y),
            max(2, int(width * 0.035)))
        # Capacete com viseira.
        helmet_r = max(4, int(width * 0.17))
        helmet_c = (int(cx + lean * 1.3), int(bottom - height * 0.93))
        pygame.draw.circle(self.screen, color, helmet_c, helmet_r)
        pygame.draw.arc(
            self.screen, light,
            (helmet_c[0] - helmet_r, helmet_c[1] - helmet_r,
             helmet_r * 2, helmet_r * 2), 0.4, 2.4,
            max(2, int(width * 0.03)))
        pygame.draw.rect(
            self.screen, (18, 24, 40),
            (helmet_c[0] - helmet_r * 0.8, helmet_c[1] - helmet_r * 0.25,
             helmet_r * 1.6, max(3, helmet_r * 0.42)),
            border_radius=3)
        if shield:
            pygame.draw.circle(
                self.screen, (120, 220, 255),
                (int(cx + lean), int(bottom - height * 0.55)),
                max(6, int(width * 0.52)), max(2, int(width * 0.03)))
        if name and width >= 64:
            label = ("Você" if is_player else str(name))[:18]
            font = self._font(25)
            surface = font.render(label, True, (255, 255, 255))
            plate = pygame.Rect(
                int(cx - surface.get_width() / 2 - 8),
                int(bottom - height - surface.get_height() - 8),
                surface.get_width() + 16, surface.get_height() + 6)
            pygame.draw.rect(self.screen, (10, 14, 36), plate,
                             border_radius=8)
            self.screen.blit(surface, (plate.x + 8, plate.y + 3))

    def _draw_kart_fallback(self, cx, bottom, width, color, name=None, is_player=False,
                   tilt=0.0, spin=0.0, shield=False, boost=False, bounce=0.0,
                   vehicle="carro"):
        """Kart visto de trás: rodas, carroceria, aerofólio e piloto."""
        if _normalize_vehicle(vehicle) == "moto":
            self._draw_moto_fallback(
                cx, bottom, width, color, name=name, is_player=is_player,
                tilt=tilt, spin=spin, shield=shield, boost=boost,
                bounce=bounce)
            return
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
        if name and width >= 64:  # nome acima do kart quando perto
            font = self._font(25)
            label = ("Você" if is_player else str(name))[:16]
            text = font.render(label, True, (255, 255, 255))
            rect = text.get_rect(midbottom=(cx, helmet_cy - helmet_r - 8))
            pill = rect.inflate(18, 8)
            surface = pygame.Surface(pill.size, pygame.SRCALPHA)
            pygame.draw.rect(surface, (8, 10, 26, 248), surface.get_rect(),
                             border_radius=pill.height // 2)
            pygame.draw.rect(surface, color + (255,), surface.get_rect(),
                             width=2, border_radius=pill.height // 2)
            self.screen.blit(surface, pill.topleft)
            self.screen.blit(text, rect)

    def _draw_item_icon_fallback(self, item, cx, cy, size):
        """Ícone dos seis itens desenhado por formas (sem art.py)."""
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
        elif name == "casco":
            # Casco verde com anéis brancos (espiral) + barriga.
            pygame.draw.circle(self.screen, (46, 204, 113), (cx, cy),
                               int(size * 0.36))
            pygame.draw.ellipse(self.screen, (245, 240, 210),
                                (cx - size * 0.30, cy + size * 0.10,
                                 size * 0.60, size * 0.28))
            for r in (0.26, 0.16, 0.07):
                pygame.draw.circle(self.screen, (255, 255, 255),
                                   (cx, cy - int(size * 0.06)),
                                   int(size * r),
                                   max(2, int(size * 0.045)))
        elif name in ("recuperacao", "recuperação"):
            # Círculo branco com cruz rosa de reparo.
            pygame.draw.circle(self.screen, (255, 255, 255), (cx, cy),
                               int(size * 0.36))
            arm = max(4, int(size * 0.13))
            pygame.draw.rect(self.screen, (255, 90, 180),
                             (cx - arm // 2, cy - int(size * 0.25),
                              arm, int(size * 0.50)))
            pygame.draw.rect(self.screen, (255, 90, 180),
                             (cx - int(size * 0.25), cy - arm // 2,
                              int(size * 0.50), arm))
        elif name == "raio":
            # Nuvem cinza com raio amarelo.
            for dx, r in ((-0.18, 0.20), (0.02, 0.27), (0.22, 0.18)):
                pygame.draw.circle(
                    self.screen, (205, 218, 240),
                    (int(cx + size * dx), int(cy - size * 0.18)),
                    int(size * r))
            pygame.draw.polygon(self.screen, (250, 210, 40), [
                (cx + size * 0.08, cy - size * 0.02),
                (cx - size * 0.14, cy + size * 0.24),
                (cx, cy + size * 0.24),
                (cx - size * 0.08, cy + size * 0.46),
                (cx + size * 0.24, cy + size * 0.10),
                (cx + size * 0.10, cy + size * 0.10)])
        else:
            self._text_center("?", cy - size * 0.42, self._font(int(size)),
                              (255, 220, 80), x=cx)

    def _draw_item_box_fallback(self, cx, cy, size):
        """Caixa de item flutuante com brilho e interrogação."""
        if size < 7:
            return
        bob = 0.0 if self._reduce_motion() else \
            math.sin(time.monotonic() * 3.2 + cx * 0.05) * size * 0.08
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
        if size >= 34:  # "?" só quando cabe a 25 px ou mais
            self._text_center("?", cy - size * 0.42,
                              self._font(max(25, int(size * 0.8)),
                                         bold=True),
                              (255, 255, 255), x=cx, shadow=False)

    # -- desenho: corrida pseudo-3D --------------------------------------------------
    _HORIZON = 268
    _DRAW_DISTANCE = 340.0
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

    def _draw_race(self, show_hud=True):
        """Corrida 3D real (render3d.py) com HUD 2D por cima.

        Qualidade desligada, módulo ausente ou qualquer exceção do
        renderizador caem no desenho pseudo-3D antigo
        (``_draw_race_pseudo``), que redesenha a tela inteira — o
        gráfico nunca derruba a corrida, o áudio nem os menus.
        """
        view = self._race_view()
        if (view is not None and _render3d_mod is not None
                and not self._render3d_failed
                and self.render3d_quality != "off"):
            try:
                render = getattr(_render3d_mod, "render_race_3d", None)
                if not callable(render):
                    raise RuntimeError("render3d sem render_race_3d")
                kwargs = {
                    "quality": self.render3d_quality,
                    "steer": self._steer_visual,
                    "high_contrast": self._hc(),
                    "reduce_motion": self._reduce_motion(),
                    "theme": self._theme(view["track_index"]),
                    "kart_colors": KART_COLORS,
                }
                # Só passa o que a assinatura aceita (o módulo pode
                # evoluir sem quebrar esta integração).
                try:
                    params = inspect.signature(render).parameters
                    if not any(p.kind == inspect.Parameter.VAR_KEYWORD
                               for p in params.values()):
                        kwargs = {k: v for k, v in kwargs.items()
                                  if k in params}
                except (TypeError, ValueError):
                    pass
                # Correção 3 da 5A: a zona anti-sobreposição de
                # nomes do render3d deriva do retângulo REAL do
                # painel de item (escala/fonte grande/histerese),
                # não de uma caixa fixa menor que o painel.
                panel_state = self._hud_panel_state(view)
                if panel_state["visible"]:
                    view = dict(view)
                    view["hud_panel_rect"] = self._hud_rects(
                        True, panel_state["rows"] * 2,
                        drifting=panel_state["bar"])["item"]
                    view["hud_scale"] = max(
                        float(getattr(self, "ui_scale", 1.0) or 1.0),
                        self._font_scale())
                result = render(self.screen, view, **kwargs)
                # Contrato do render3d: dict de estatísticas com
                # "drawn" (False = não desenhou: qualidade off, sem
                # superfície...). Checar só `is False` deixava um
                # quadro recusado passar como sucesso, sem fallback.
                if result is False or (
                        isinstance(result, dict)
                        and not result.get("drawn", True)):
                    raise RuntimeError("render3d recusou o quadro")
                self._render3d_stats = result
                if show_hud:
                    self._draw_hud(view)
                    self._draw_race_banners(view)
                return
            except Exception:
                # Desliga só nesta sessão; o pseudo redesenha tudo.
                self._render3d_failed = True
        self._draw_race_pseudo(show_hud=show_hud)

    def _draw_race_pseudo(self, show_hud=True):
        view = self._race_view()
        if view is None:
            self._draw_background()
            self._panel((262, 292, 500, 84), alpha=248)
            self._text_center("Preparando a corrida...", 308, self.font_big,
                              (255, 255, 255), shadow=False)
            return
        theme = self._theme(view["track_index"])
        strips = self._road_strips(view)
        far_bend = strips[-1]["bend"] if strips else 0.0
        self._draw_sky(theme, horizon=self._HORIZON, parallax=far_bend,
                       scroll=view["distance"] * 0.01)
        track = view["track"]
        lap_length = track.lap_length or 1.0
        # Faixas do fundo para a frente: grama, terra, zebra, asfalto.
        fog_color = theme.get("fog", theme["sky_bottom"])
        for strip in reversed(strips):
            phase = int((strip["world"]) // 12) % 2
            # Névoa de profundidade: longe mistura com o horizonte,
            # sem pop-in seco na borda da distância de desenho.
            fog_ratio = max(0.0, min(0.82,
                                     (max(0.0, strip["z"]) / self._DRAW_DISTANCE)
                                     ** 1.6 * 0.95))
            grass = _blend(theme["grass"][phase], fog_color, fog_ratio)
            dirt = _blend(theme["dirt"][phase], fog_color, fog_ratio)
            pygame.draw.rect(self.screen, grass,
                             (0, strip["y1"], WINDOW_SIZE[0],
                              strip["y0"] - strip["y1"] + 1))
            rumble = _blend(theme.get("rumble",
                                      ((228, 48, 48),
                                       (245, 245, 245)))[phase],
                            fog_color, fog_ratio)
            asphalt = _blend(theme.get("asphalt",
                                       ((86, 88, 96),
                                        (76, 78, 86)))[phase],
                             fog_color, fog_ratio)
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
        # Placa de curva NÃO é enfeite aleatório: só aparece antes de
        # uma curva de verdade, apontando para o lado dela (curve_at).
        def curve_at(distance):
            try:
                return float(track.curve_at(distance))
            except Exception:
                return 0.0

        first_scenery = int(view["distance"] // 24) * 24
        for offset in range(0, int(self._DRAW_DISTANCE) + 48, 24):
            world = first_scenery + offset
            rel = world - view["distance"]
            if rel < -4 or rel > self._DRAW_DISTANCE:
                continue
            variant = int(world // 24)
            side = 1 if variant % 2 else -1
            kind = theme["scenery"] if variant % 4 else "lamp"
            drawables.append((rel, "scenery",
                              (kind, side * (1.45 + (variant % 3) * 0.22),
                               variant, None)))
            drawables.append((rel + 12, "scenery",
                              (theme["scenery"], -side * 1.6, variant + 7,
                               None)))
            # Curva forte começando 35-85 m depois da placa, e a placa
            # ainda na reta (ou na curva contrária): placa no lado de
            # fora da curva, seta para o lado para onde a pista vira.
            ahead_curve = curve_at(world + 60)
            if abs(ahead_curve) >= 0.35 \
                    and abs(curve_at(world + 36)) < 0.35 \
                    and abs(curve_at(world)) < 0.35:
                direction = 1 if ahead_curve > 0 else -1
                drawables.append((rel, "scenery",
                                  ("sign", -direction * 1.5, variant,
                                   direction)))
        # Caixas de item nas posições reais da física: 400 m e
        # depois a cada 700 m (Etapa 5A), três por fileira.
        if view["distance"] < 400.0:
            first_box = 400.0
        else:
            first_box = 400.0 + 700.0 * (
                int((view["distance"] - 400.0) // 700) + 1)
        for box_distance in (first_box, first_box + 700.0):
            rel = box_distance - view["distance"]
            if 0 < rel <= self._DRAW_DISTANCE:
                for lateral in (-0.55, 0.0, 0.55):
                    drawables.append((rel, "item_box", lateral))
        # Cascos voando (Etapa 5A): ícone do casco na pista.
        for proj in view.get("projectiles") or []:
            rel = proj["distance"] - view["distance"]
            if -4 < rel <= self._DRAW_DISTANCE:
                drawables.append((rel, "casco", proj["lateral"]))
        # Poças de óleo reais da corrida.
        for pool in view["pools"]:
            rel = pool["distance"] - view["distance"]
            if -4 < rel <= self._DRAW_DISTANCE:
                drawables.append((rel, "oil", (pool["lateral"],
                                              pool["distance"])))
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
                item_kind, lateral, variant, direction = data
                x, y, factor, _half = self._project(strips, rel, lateral)
                self._draw_scenery_item(
                    item_kind, x, y, 190.0 * factor ** 0.78, variant,
                    direction=direction)
            elif kind == "item_box":
                x, y, factor, _half = self._project(strips, rel, data)
                size = 84.0 * factor ** 0.78
                self._draw_item_box(x, y - size * 0.75, size)
            elif kind == "casco":
                x, y, factor, _half = self._project(strips, rel, data)
                size = 72.0 * factor ** 0.78
                self._draw_item_icon("casco", x, y - size * 0.5, size)
            elif kind == "oil":
                lateral, pool_distance = data
                x, y, factor, half = self._project(strips, rel, lateral)
                w = half * 0.66
                h = max(3.0, w * 0.26)
                # Poça irregular e estável (forma daquela poça, não
                # tremendo a cada quadro): polígono com raios variados.
                rng = random.Random(int(pool_distance * 10) + 77)
                points = []
                for step in range(14):
                    angle = step / 14 * math.pi * 2
                    radius = rng.uniform(0.68, 1.12)
                    points.append((x + math.cos(angle) * w / 2 * radius,
                                   y + math.sin(angle) * h / 2 * radius))
                pygame.draw.polygon(self.screen, oil_edge, points)
                inner = [(x + (px - x) * 0.86, y + (py - y) * 0.82)
                         for px, py in points]
                pygame.draw.polygon(self.screen, oil_body, inner)
                for shine_x, shine_y, shine_w in (
                        (-0.22, -0.14, 0.34), (0.16, 0.08, 0.2)):
                    pygame.draw.ellipse(
                        self.screen, oil_shine,
                        (x + shine_x * w - shine_w * w / 2,
                         y + shine_y * h - h * 0.14,
                         shine_w * w, h * 0.28))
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
                    boost=opponent.get("boost", 0.0) > 0,
                    vehicle=opponent.get("vehicle", "carro"))
        # Véu de névoa no horizonte, sobre objetos distantes.
        for band in range(6):
            fog_alpha = int(120 * (1 - band / 6))
            veil = pygame.Surface((WINDOW_SIZE[0], 16), pygame.SRCALPHA)
            veil.fill(fog_color + (fog_alpha,))
            self.screen.blit(veil, (0, self._HORIZON - 8 + band * 14))
        # Kart do jogador, grande, embaixo no centro.
        speed_ratio = min(1.3, view["speed"] / MAX_SPEED) if MAX_SPEED else 0.0
        bounce = 0.0 if self._reduce_motion() else (
            math.sin(time.monotonic() * 26.0) * 2.2 * speed_ratio
            if abs(view["lateral"]) > 1.0 else
            math.sin(time.monotonic() * 18.0) * 1.1 * speed_ratio)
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
                        boost=boost, bounce=bounce,
                        vehicle=view.get("vehicle", "carro"))
        if show_hud:
            self._draw_hud(view)
            self._draw_race_banners(view)

    @staticmethod
    def _turbo_zone_state(speed, vehicle="carro"):
        """Estado da zona turbo (v17): rotulo so acende dentro dela.

        Na v16 "zona turbo" aparecia dourado com o kart parado
        (0 km/h na contagem, 18 km/h fora da pista) — o rotulo
        mentia. Agora: parado/lento mostra a meta em cinza-azulado,
        perto mostra a meta em amarelo, dentro acende "ZONA TURBO!".
        Etapa 5D: a meta é o teto do VEÍCULO (carro 158, moto
        162 km/h) -- com o teto do carro, a moto acendia "zona
        turbo" ainda em velocidade normal de reta.
        """
        kmh = abs(float(speed or 0.0)) * 3.6
        threshold = int(round(_vehicle_top_speed(vehicle) * 3.6))
        if kmh >= threshold:
            return "active", "ZONA TURBO!"
        if kmh >= threshold - 25:
            return "near", f"zona turbo: {threshold}+"
        return "off", f"zona turbo: {threshold}+"

    def _speed_cluster_layout(self, width, bar_h, speed_text):
        """Retangulos do velocimetro (Etapa 4C), sem colisao.

        Cluster compacto do canto inferior direito: legenda da
        zona turbo em cima a esquerda, numero grande + km/h a
        direita, barra na base. Sem rotulo VELOCIDADE (o numero
        com km/h se explica) — era um dos rotulos que poluiam o
        HUD antigo. Retangulos disjuntos ate com 4 digitos e
        dentro da altura do cluster, como o teste v16 confere.
        """
        tag_font = self._font(25, bold=False)
        speed_font = self._font(60)
        cluster_x = width - 284
        unit_w = self.font_small.size("km/h")[0]
        number_w = speed_font.size(speed_text)[0]
        number_x = width - 24 - unit_w - 8 - number_w
        tag_w = max(tag_font.size("ZONA TURBO!")[0],
                    tag_font.size("zona turbo: 151+")[0])
        return {
            "label": (cluster_x, 0, tag_w, tag_font.get_height()),
            "tag": (cluster_x + 18, 0, tag_w, tag_font.get_height()),
            "number": (number_x, 20, number_w,
                       speed_font.get_height()),
            "unit": (width - 24 - unit_w, 44, unit_w,
                     self.font_small.get_height()),
            "bar": (cluster_x, bar_h - 12, 260, 11),
        }

    @staticmethod
    def _progress_marker_xs(ratios, bar_x, bar_w, min_gap=16):
        """X dos marcadores de rival com separacao minima (v20).

        Ordena por distancia, empurra cada marcador para pelo
        menos ``min_gap`` px do anterior e recolhe o bloco se
        estourar a direita — o aglomerado da largada abre sem
        inverter a ordem real dos rivais.
        """
        order = sorted(range(len(ratios)), key=lambda i: ratios[i])
        xs = [0] * len(ratios)
        prev = None
        for i in order:
            x = int(max(bar_x + 10,
                        min(bar_x + bar_w - 10,
                            bar_x + bar_w * ratios[i])))
            if prev is not None and x < prev + min_gap:
                x = prev + min_gap
            xs[i] = x
            prev = x
        overflow = (prev or 0) - (bar_x + bar_w - 10)
        if overflow > 0:
            xs = [x - overflow for x in xs]
        return xs

    @staticmethod
    def _hud_status_lines(view):
        """Estados ativos p/ o HUD: (texto, cor) por estado.

        Correção 2 da 5A: rótulos CURTOS medidos na fonte real
        (``_font(25)`` = nominal 25 x 0,68 da pilha do art.py;
        "RAIO: VOCÊ ESTÁ LENTO" media 213 px Liberation / 233 px
        DejaVu e vazava dos 206 px úteis). Cada rótulo cabe na
        coluna de status de 141 px (x escala) nas escalas
        1,0/1,15/1,3 e com fonte grande -- provado com métrica
        real de fonte em teste, não com largura inventada. O
        significado completo vai na fala/Tab; o HUD é leitura
        rápida. Boost rotulado por ORIGEM, nunca "TURBO" p/ tudo.
        """
        lines = []
        if view.get("shield", 0.0) > 0:
            lines.append(("ESCUDO", (140, 235, 255)))
        if view.get("boost", 0.0) > 0:
            source = str(view.get("boost_source") or "")
            label = {"turbo": "TURBO", "drift": "DRIFT",
                     "vacuo": "VÁCUO",
                     "recuperacao": "ADERÊNCIA"}.get(
                         source, "IMPULSO")
            lines.append((label, (255, 205, 90)))
        if view.get("grip", 0.0) > 0 \
                and view.get("boost_source") != "recuperacao":
            lines.append(("ADERÊNCIA", (150, 255, 190)))
        if view.get("slow", 0.0) > 0:
            lines.append(("RAIO: LENTO", (255, 170, 120)))
        if view.get("slipstream") and view.get("boost_source") != "vacuo":
            lines.append(("VÁCUO", (170, 220, 255)))
        if view.get("drifting") or view.get("drift_tier", 0) > 0:
            tier = int(view.get("drift_tier", 0) or 0)
            lines.append((f"DRIFT NÍVEL {tier}" if tier
                          else "DRIFT: CARGA", (255, 220, 150)))
        return lines

    # Painel de item/estados compacto (correção 2 da 5A): cabeçalho
    # de 100 px + estados em DUAS colunas (antes uma coluna de
    # 28 px por estado: 5-6 estados = painel de 292 px e HUD de
    # 21-22,5% da tela). Pior caso (6 estados + barra de drift):
    # 308x198, HUD total 18,6%; caso típico (item + 0-2 estados):
    # 308x100-126, HUD de 14,5-15,6% (medido em teste).
    _HUD_PANEL_W = 308
    _HUD_HEADER_H = 100
    _HUD_STATUS_ROW_H = 26
    _HUD_STATUS_COL_W = 141  # 10 + 141 + 6 + 141 + 10 = 308
    _HUD_DRIFT_BAR_H = 20  # linha própria da barra (não sobrepõe)

    @classmethod
    def _hud_panel_size(cls, status_count, drifting=False, scale=1.0):
        rows = (max(0, int(status_count)) + 1) // 2
        height = (cls._HUD_HEADER_H + rows * cls._HUD_STATUS_ROW_H
                  + (cls._HUD_DRIFT_BAR_H if drifting else 0))
        return int(cls._HUD_PANEL_W * scale), int(height * scale)

    def _hud_panel_state(self, view, now=None):
        """Visibilidade/altura do painel com HISTERESE (anti-piscada).

        Correção 2 da 5A: o painel de 308 px aparecia/sumia conforme
        drift/status ligava e desligava (inclusive "sem item"
        piscando durante o drift). Agora: aparece na hora quando há
        item/estado, mas só some 2,5 s depois do último estado, e a
        altura (linhas de status + linha da barra) também segura o
        máximo por 2,5 s após o último frame em que AQUELE conteúdo
        existiu (correção 3: item ativo não renova linhas/barra
        vazias) -- transições curtas não piscam nem encolhem o
        painel. ``now`` injetável p/ teste com relógio falso.
        """
        if now is None:
            now = time.monotonic()
        status = self._hud_status_lines(view)
        rows = (len(status) + 1) // 2
        bar = bool(view.get("drifting")
                   or view.get("drift_tier", 0) > 0)
        active = bool(known_item(view.get("item"))) or bool(status)
        if active:
            self._hud_panel_until = now + 2.5
        # Correção 3 da 5A (bloqueante): a histerese antiga renovava
        # _hud_rows_until/_hud_bar_until em TODO frame com qualquer
        # item/estado ativo -- com item guardado por 10 s, linhas e
        # barra vazias nunca expiravam (painel nunca encolhia, barra
        # zerada enganosa). Agora cada CONTEÚDO tem o seu relógio:
        # o nível de linhas r só é segurado até 2,5 s depois do
        # último frame em que r linhas existiram de verdade, e a
        # barra até 2,5 s depois do último frame com barra. Item
        # ativo segura só o painel, não linhas/barra vazias.
        seen = getattr(self, "_hud_rows_seen", None)
        if seen is None:
            seen = self._hud_rows_seen = {}
        if rows > 0:
            seen[rows] = now
        # Limpa níveis expirados e acha o maior ainda na janela.
        held_rows = rows
        for level in list(seen):
            if now - seen[level] < 2.5:
                held_rows = max(held_rows, level)
            else:
                del seen[level]
        if bar:
            self._hud_bar_seen = now
        held_bar = bool(bar or now - getattr(
            self, "_hud_bar_seen", -1e9) < 2.5)
        visible = active or now < getattr(self, "_hud_panel_until", 0.0)
        return {"visible": visible, "status": status,
                "rows": held_rows if visible else rows,
                "bar": held_bar if visible else bar}

    def _hud_item_layout(self, view, name_width=None, key_width=110,
                         rows=None, show_bar=None):
        """Layout do painel de item/estados (métricas p/ teste).

        Nome, tecla e estados em linhas próprias; estados em duas
        colunas de 136 px; barra de drift em LINHA PRÓPRIA abaixo
        da última linha de status (antes a barra ficava em
        ``panel_h-14`` e cruzava os glifos de "DRIFT NÍVEL n").
        ``rows``/``show_bar`` vêm da histerese de
        ``_hud_panel_state`` para a altura não piscar.
        """
        width, _height = WINDOW_SIZE
        # O painel escala com a FONTE (ui_scale e fonte grande):
        # com fonte grande e painel parado, o rótulo vazava.
        scale = max(float(getattr(self, "ui_scale", 1.0) or 1.0),
                    self._font_scale())
        status = self._hud_status_lines(view)
        if rows is None:
            rows = (len(status) + 1) // 2
        if show_bar is None:
            show_bar = bool(view.get("drifting")
                            or view.get("drift_tier", 0) > 0)
        panel_w, panel_h = self._hud_panel_size(
            rows * 2, drifting=show_bar, scale=scale)
        panel = (width - 16 - panel_w, 20, panel_w, panel_h)
        text_x = panel[0] + int(88 * scale)
        if name_width is None:
            held = known_item(view.get("item"))
            name = (str(item_name(held)).capitalize()
                    if held else "sem item")
            name_width = int(len(name) * 19 * scale)
        header_h = int(self._HUD_HEADER_H * scale)
        row_h = int(self._HUD_STATUS_ROW_H * scale)
        col_w = int(self._HUD_STATUS_COL_W * scale)
        status_rects = []
        for i in range(len(status)):
            row, col = divmod(i, 2)
            status_rects.append((
                panel[0] + int(10 * scale)
                + col * (col_w + int(6 * scale)),
                panel[1] + header_h + row * row_h,
                col_w, int(24 * scale)))
        bar = None
        if show_bar:
            bar_y = panel[1] + header_h + rows * row_h \
                + int(4 * scale)
            bar = (panel[0] + int(10 * scale), bar_y,
                   panel_w - int(20 * scale), int(8 * scale))
        layout = {
            "panel": panel,
            "icon": (panel[0] + int(44 * scale),
                     panel[1] + int(50 * scale)),
            "label": (text_x, panel[1] + int(6 * scale),
                      int(80 * scale), int(24 * scale)),
            "name": (text_x, panel[1] + int(30 * scale),
                     name_width, int(36 * scale)),
            "keycap": (text_x, panel[1] + int(68 * scale),
                       key_width, int(28 * scale))
            if known_item(view.get("item")) else None,
            "status": status_rects,
            "status_texts": [text for text, _color in status],
            "drift_bar": bar,
        }
        return layout

    def _hud_rects(self, has_item, status_count=0, drifting=False):
        """Retangulos do HUD limpo (Etapa 4C), p/ teste de area.

        Cobertura medida em 1024x720 (correção 2 da 5A): sem item
        10,3%; item só 14,5%; item + 2 estados 15,6%; pior caso
        simultâneo (6 estados + barra de drift, transitório)
        18,6% -- antes 21-22,5% com 5-6 estados. Correção 3:
        cobertura do pior caso POR CONFIGURAÇÃO (declarada, com
        teto testado): padrão 18,6%; fonte grande 21,2%; escala
        1,15 23,4% (26,9% com fonte grande); escala 1,3 29,0%
        (32,4% com fonte grande). Escala/fonte grande são escolha
        de baixa visão do jogador: o teto é por configuração, não
        um número único escondendo as maiores.
        """
        width, height = WINDOW_SIZE
        scale = float(getattr(self, "ui_scale", 1.0) or 1.0)
        rects = {
            "rail": (0, 0, width, 12),
            "position": (16, 20, int(240 * scale), int(80 * scale)),
            "standings": (16, height - 16 - int(96 * scale),
                          int(224 * scale), int(96 * scale)),
            "speed": (width - 292, height - 16 - int(84 * scale),
                      276, int(84 * scale)),
        }
        if has_item:
            panel_w, panel_h = self._hud_panel_size(
                status_count, drifting=drifting,
                scale=max(scale, self._font_scale()))
            rects["item"] = (width - 16 - panel_w, 20,
                             panel_w, panel_h)
        return rects

    def _draw_hud(self, view):
        width, height = WINDOW_SIZE
        total_laps = view["total_laps"]
        lap = min(view["lap"] or 1, total_laps)
        position = view["position"]
        total_karts = 1 + len(view["opponents"])
        kmh = int(round(abs(view["speed"]) * 3.6))
        scale = float(getattr(self, "ui_scale", 1.0) or 1.0)
        panel_state = self._hud_panel_state(view)
        status_lines = panel_state["status"]
        has_item = panel_state["visible"]
        rects = self._hud_rects(has_item, panel_state["rows"] * 2,
                                drifting=panel_state["bar"])
        label_font = self._font(25)
        label_color = (150, 175, 215)

        # Trilho de progresso: so marcadores (losango = voce,
        # pontos = rivais, tracos = voltas). Sem LARGADA/CHEGADA,
        # legenda nem percentual — nao muda decisao e a volta ja
        # esta no chip; quem joga pelo audio ouve posicao/volta.
        total_distance = max(1.0, view["total_distance"])
        player_ratio = max(0.0, min(1.0,
                                    view["distance"] / total_distance))
        rail_x, rail_w = 16, width - 32
        pygame.draw.rect(self.screen, (10, 14, 36),
                         (0, 0, width, 12))
        pygame.draw.line(self.screen, (72, 122, 172),
                         (rail_x, 6), (rail_x + rail_w, 6), 3)
        for lap_index in range(1, total_laps):
            x = int(rail_x + rail_w * lap_index / total_laps)
            pygame.draw.line(self.screen, (220, 228, 245),
                             (x, 1), (x, 11), 2)
        rival_xs = self._progress_marker_xs(
            [max(0.0, min(1.0, o["distance"] / total_distance))
             for o in view["opponents"]], rail_x, rail_w,
            min_gap=14)
        for idx, opponent in enumerate(view["opponents"]):
            color = KART_COLORS[opponent["color_index"]
                                % len(KART_COLORS)]
            pygame.draw.circle(self.screen, color,
                               (rival_xs[idx], 6), 5)
            pygame.draw.circle(self.screen, (245, 248, 255),
                               (rival_xs[idx], 6), 5, 1)
        px = int(max(rail_x + 8,
                     min(rail_x + rail_w - 8,
                         rail_x + rail_w * player_ratio)))
        pygame.draw.polygon(self.screen, (255, 220, 70), [
            (px, 0), (px + 8, 6), (px, 12), (px - 8, 6)])
        pygame.draw.polygon(self.screen, (10, 14, 36), [
            (px, 0), (px + 8, 6), (px, 12), (px - 8, 6)], 1)

        # Chip posicao/volta/tempo: os tres numeros que mudam
        # decisao, grandes, num canto so.
        chip = rects["position"]
        self._panel(chip, alpha=210, radius=16,
                    border=(72, 122, 172), alpha_floor=210)
        pos_font = self._font(64)
        pos_text = f"{position or '-'}º"
        self._draw_text(pos_text, chip[1] + 2, pos_font,
                        (255, 255, 0) if self._hc()
                        else (255, 220, 70), x=chip[0] + 14)
        pos_w = pos_font.size(pos_text)[0]
        self._draw_text(f"de {total_karts}", chip[1] + 24,
                        self.font_small, (255, 255, 255),
                        x=chip[0] + 22 + pos_w)
        minutes, seconds = divmod(int(view["time"]), 60)
        tenths = int((view["time"] - int(view["time"])) * 10)
        last_lap = lap >= total_laps \
            and view["race_state"] == "racing"
        # Segunda linha inteira: volta + tempo sem colidir com
        # o "de N" da posicao (colidia na primeira versao 4C).
        lap_text = "ÚLTIMA VOLTA" if last_lap \
            else f"VOLTA {lap}/{total_laps}"
        self._draw_text(lap_text, chip[1] + 50, label_font,
                        (255, 150, 110) if last_lap else label_color,
                        x=chip[0] + 14)
        time_text = f"{minutes}:{seconds:02d}.{tenths}"
        self._draw_text(
            time_text, chip[1] + 46, self.font_medium,
            (205, 218, 240),
            x=chip[0] + chip[2] - 14
            - self.font_medium.size(time_text)[0])

        # Classificacao compacta: quem esta a frente, voce, quem
        # vem atras, sem cabecalho nem nota de recorte — a
        # posicao grande ja diz o resto.
        standings = [(position or total_karts, "Você", 0, True)]
        for opponent in view["opponents"]:
            standings.append((opponent.get("position") or 99,
                              opponent["name"],
                              opponent["color_index"], False))
        standings.sort(key=lambda entry: entry[0])
        player_idx = next((i for i, e in enumerate(standings)
                           if e[3]), 0)
        start = max(0, min(player_idx - 1, len(standings) - 3))
        window = standings[start:start + 3]
        panel = rects["standings"]
        self._panel(panel, alpha=176, radius=16,
                    border=(72, 122, 172), alpha_floor=176)
        row_h = self.font_tiny.get_height() + 6
        y = panel[1] + 8
        for pos, name, color_index, is_player in window:
            if is_player:
                pygame.draw.rect(
                    self.screen, (74, 58, 14),
                    (panel[0] + 8, y - 3, panel[2] - 16, row_h - 2),
                    border_radius=8)
                pygame.draw.rect(
                    self.screen, (255, 220, 70),
                    (panel[0] + 8, y - 3, 5, row_h - 2),
                    border_radius=2)
            color = KART_COLORS[color_index % len(KART_COLORS)]
            pygame.draw.rect(self.screen, color,
                             (panel[0] + 16, y + 3, 24, 24),
                             border_radius=6)
            pygame.draw.rect(self.screen, (245, 248, 255),
                             (panel[0] + 16, y + 3, 24, 24),
                             width=2, border_radius=6)
            chip_text = "★" if is_player \
                else str(color_index % 10 + 1)
            chip_font = self._font(22)
            surf = chip_font.render(chip_text, True, (10, 14, 36))
            self.screen.blit(
                surf, (panel[0] + 28 - surf.get_width() // 2,
                       y + 15 - surf.get_height() // 2))
            label = self._fit_text(f"{pos}º {name}", self.font_tiny,
                                   panel[2] - 58)
            self._draw_text(label, y, self.font_tiny,
                            (255, 235, 150) if is_player
                            else (255, 255, 255), x=panel[0] + 50)
            y += row_h

        # Velocimetro no canto inferior direito, sobre painel
        # translucido; legenda turbo so quando importa (perto ou
        # dentro da zona), nunca rotulo permanente.
        speed_rect = rects["speed"]
        self._panel(speed_rect, alpha=176, radius=16,
                    border=(72, 122, 172), alpha_floor=176)
        layout = self._speed_cluster_layout(width, 84, f"{kmh}")
        oy = speed_rect[1]
        turbo_state, turbo_label = self._turbo_zone_state(
            view["speed"], view.get("vehicle", "carro"))
        if turbo_state != "off" or view["speed"] < -0.5:
            tag_color = {"active": (255, 190, 60),
                         "near": (255, 220, 130),
                         "off": (160, 190, 235)}[turbo_state]
            text = "RÉ" if view["speed"] < -0.5 else turbo_label
            bolt_x = layout["label"][0]
            bolt_y = oy + layout["tag"][1] + 2
            pygame.draw.polygon(self.screen, tag_color, [
                (bolt_x + 8, bolt_y), (bolt_x, bolt_y + 13),
                (bolt_x + 5, bolt_y + 13), (bolt_x + 3, bolt_y + 22),
                (bolt_x + 13, bolt_y + 9), (bolt_x + 7, bolt_y + 9)])
            self._draw_text(text, oy + layout["tag"][1],
                            self._font(25, bold=False), tag_color,
                            x=layout["tag"][0])
        speed_font = self._font(60)
        surface = speed_font.render(f"{kmh}", True,
                                    (255, 255, 255))
        self.screen.blit(surface, (layout["number"][0],
                                   oy + layout["number"][1]))
        self._draw_text("km/h", oy + layout["unit"][1],
                        self.font_small, (255, 255, 255),
                        x=layout["unit"][0])
        # Escala da barra pelo veículo: teto x (turbo + 0,10 de
        # folga). Carro reproduz o 1,45 histórico; moto (turbo
        # 1,22x) não mostra faixa turbo que ela nunca alcança.
        _veh = view.get("vehicle", "carro")
        _bar_scale = _vehicle_top_speed(_veh) * (
            _vehicle_turbo_factor(_veh) + 0.10)
        ratio = max(0.0, min(1.0, abs(view["speed"]) / _bar_scale))
        bar = layout["bar"]
        bar_rect = (bar[0], oy + bar[1], bar[2], bar[3])
        pygame.draw.rect(self.screen, (45, 50, 70), bar_rect,
                         border_radius=5)
        turbo_x = bar_rect[0] + int(
            bar_rect[2] * _vehicle_top_speed(_veh) / _bar_scale)
        pygame.draw.rect(self.screen, (120, 84, 20),
                         (turbo_x, bar_rect[1],
                          bar_rect[0] + bar_rect[2] - turbo_x,
                          bar_rect[3]), border_radius=5)
        fill_w = int(bar_rect[2] * ratio)
        if fill_w > 0:
            pygame.draw.rect(
                self.screen,
                (255, 170, 50) if turbo_state == "active"
                else (80, 220, 110),
                (bar_rect[0], bar_rect[1], fill_w, bar_rect[3]),
                border_radius=5)
        # Hachuras: preenchimento diagonal, zona turbo em X —
        # forma e texto, nao so cor (le em cinza/daltonismo).
        for hx in range(bar_rect[0] + 4,
                        bar_rect[0] + fill_w - 2, 12):
            pygame.draw.line(self.screen, (240, 255, 240),
                             (hx, bar_rect[1] + 9),
                             (hx + 6, bar_rect[1] + 2), 2)
        for hx in range(turbo_x + 4,
                        bar_rect[0] + bar_rect[2] - 8, 13):
            pygame.draw.line(self.screen, (255, 240, 200),
                             (hx, bar_rect[1] + 2),
                             (hx + 7, bar_rect[1] + 9), 2)
            pygame.draw.line(self.screen, (255, 240, 200),
                             (hx, bar_rect[1] + 9),
                             (hx + 7, bar_rect[1] + 2), 2)
        pygame.draw.line(self.screen, (255, 255, 255),
                         (turbo_x, bar_rect[1] - 3),
                         (turbo_x, bar_rect[1] + bar_rect[3] + 1), 2)

        # Item/estados: painel com histerese (não pisca em
        # transições curtas de drift/status); nome, tecla e
        # estados em linhas próprias, estados em duas colunas e
        # barra de drift em linha própria (layout medido em
        # _hud_item_layout, sem sobreposição).
        if not has_item:
            return
        held = known_item(view.get("item"))
        name = (str(item_name(held)).capitalize()
                if held else "sem item")
        key_font = self._font(27)
        key_w = max(34, key_font.size("Espaço")[0] + 20)
        layout = self._hud_item_layout(
            view, name_width=self.font_medium.size(name)[0],
            key_width=key_w, rows=panel_state["rows"],
            show_bar=panel_state["bar"])
        item_rect = layout["panel"]
        self._panel(item_rect, alpha=248, radius=16,
                    border=(255, 210, 60))
        layout_scale = item_rect[2] / self._HUD_PANEL_W
        icon_size = int(64 * layout_scale)
        self._draw_item_icon(held, layout["icon"][0],
                             layout["icon"][1], icon_size)
        text_x = layout["label"][0]
        self._draw_text("ITEM", layout["label"][1], label_font,
                        (255, 220, 120), x=text_x)
        self._draw_text(name, layout["name"][1], self.font_medium,
                        (255, 255, 255), x=text_x)
        if layout["keycap"] is not None:
            drawn_w = self._draw_keycap(
                text_x, layout["keycap"][1], "Espaço",
                height=int(28 * layout_scale))
            self._draw_text("usar", layout["keycap"][1] + 4,
                            label_font, (255, 235, 150),
                            x=text_x + drawn_w + 10)
        for (text, color), rect in zip(status_lines,
                                       layout["status"]):
            self._draw_text(text, rect[1], label_font, color,
                            x=rect[0])
        # Barra de carga do drift em linha própria, abaixo da
        # última linha de status (forma + texto, não só cor).
        if layout["drift_bar"] is not None:
            charge = max(0.0, min(1.0,
                                  float(view.get("drift_charge")
                                        or 0.0) / 1.90))
            bar = layout["drift_bar"]
            pygame.draw.rect(self.screen, (45, 50, 70), bar,
                             border_radius=4)
            if charge > 0:
                pygame.draw.rect(
                    self.screen, (255, 205, 90),
                    (bar[0], bar[1], int(bar[2] * charge), bar[3]),
                    border_radius=4)

    def _banner_pill(self, text, y, font, color, bg=(12, 16, 38),
                     border=(255, 210, 60)):
        """Banner central sobre painel opaco (nunca texto solto)."""
        surface = font.render(text, True, color)
        pill_w = surface.get_width() + 64
        pill_h = surface.get_height() + 26
        pill = (512 - pill_w // 2, y, pill_w, pill_h)
        self._panel(pill, alpha=248, color=bg, radius=20, border=border)
        self.screen.blit(surface, (512 - surface.get_width() // 2, y + 13))
        return pill

    @staticmethod
    def _countdown_rect():
        """Pilula da contagem (v19): 432x82 entre os paineis do HUD.

        Comeca abaixo do progresso (termina em y=154) e termina em
        y=240, acima da grade; na horizontal fica entre a
        classificacao (termina x=280) e o item (comeca x=744) —
        nenhum painel encosta nela.
        """
        return (520 - 216, 158, 432, 82)  # v20: fora da classificacao

    def _countdown_parts(self, value):
        """Retangulos da contagem, medidos e disjuntos (v19).

        Na v18 o numero era centrado na tela e "PREPARE-SE!"
        centrado num ponto fixo: os dois se encavalavam
        ("3PREPARE-SE!") e o texto encostava na borda. Aqui os
        tres blocos (semaforo, numero, texto) sao medidos, somados
        com respiros fixos e centrados como um conjunto — colisao
        impossivel por construcao, em qualquer fonte/escala.
        """
        pill = self._countdown_rect()
        num_font = self._font(88)
        text_font = self._font(32)
        lamps_w = 3 * 34 + 2 * 12
        num_w = num_font.size(str(value))[0]
        text_w = text_font.size("PREPARE-SE!")[0]
        gap = 22
        total = lamps_w + gap + num_w + gap + text_w
        x = pill[0] + (pill[2] - total) // 2
        cy = pill[1] + pill[3] // 2
        parts = {
            "pill": pill,
            "lamps": (x, cy - 17, lamps_w, 34),
            "number": (x + lamps_w + gap,
                       cy - num_font.get_height() // 2,
                       num_w, num_font.get_height()),
            "text": (x + lamps_w + gap + num_w + gap,
                     cy - text_font.get_height() // 2,
                     text_w, text_font.get_height()),
        }
        return parts

    def _draw_race_banners(self, view):
        """Contagem, VAI!, última volta, fora da pista, curva e ré."""
        now = time.monotonic()
        width = WINDOW_SIZE[0]
        if view["race_state"] == "countdown":
            value = self._countdown_value
            if value is None and isinstance(view.get("countdown"),
                                            (int, float)) \
                    and not isinstance(view.get("countdown"), bool):
                raw_cd = _safe_float(view["countdown"], None,
                                     lo=0.0, hi=98.0)
                value = int(raw_cd) + 1 if raw_cd is not None else None
            if value:
                value = max(1, min(3, int(value)))
                parts = self._countdown_parts(value)
                pill = parts["pill"]
                self._panel(pill, alpha=248, radius=16,
                            border=(72, 122, 172))
                cy = pill[1] + pill[3] // 2
                for lamp in range(3):
                    lx = parts["lamps"][0] + 17 + lamp * 46
                    lit = lamp < (4 - value)
                    pygame.draw.circle(
                        self.screen,
                        (255, 64, 54) if lit else (70, 40, 48),
                        (lx, cy), 16)
                    pygame.draw.circle(self.screen, (255, 255, 255),
                                       (lx, cy), 16, 3)
                    if lit:
                        pygame.draw.circle(self.screen, (255, 205, 185),
                                           (lx - 5, cy - 5), 5)
                font = self._font(88)
                number = str(value)
                nx, num_y = parts["number"][0], parts["number"][1]
                for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
                    self._draw_text(number, num_y + dy, font,
                                    (8, 10, 24), x=nx + dx)
                self._draw_text(number, num_y, font, (255, 220, 70),
                                x=nx)
                self._draw_text("PREPARE-SE!", parts["text"][1],
                                self._font(32), (255, 255, 255),
                                x=parts["text"][0])
            return
        if now < self._go_flash_until:
            self._banner_pill("VAI!", 168, self._font(104),
                              (90, 255, 130))
            return
        # Última volta: banner ao entrar nela (e selo no HUD o tempo todo).
        lap = view.get("lap") or 1
        if lap != getattr(self, "_seen_lap", None):
            if lap >= view["total_laps"] \
                    and view["race_state"] == "racing" \
                    and getattr(self, "_seen_lap", None) is not None:
                self._last_lap_banner_until = now + 3.5
            self._seen_lap = lap
        banner_y = 168
        if now < getattr(self, "_last_lap_banner_until", 0.0):
            pill = self._banner_pill("ÚLTIMA VOLTA!", banner_y,
                                     self.font_big, (255, 220, 70),
                                     bg=(90, 30, 10),
                                     border=(255, 150, 80))
            banner_y += pill[3] + 12
        # Fora da pista: banner contínuo enquanto estiver fora, sem
        # piscar (piscar some justamente quando precisa ser lido).
        if abs(view["lateral"]) > 1.0:
            pill = self._banner_pill("FORA DA PISTA!", banner_y,
                                     self.font_medium, (255, 255, 255),
                                     bg=(120, 22, 22),
                                     border=(255, 120, 90))
            banner_y += pill[3] + 12
        if view["speed"] < -0.5:
            self._banner_pill("RÉ", WINDOW_SIZE[1] - 238, self.font_big,
                              (255, 255, 255), bg=(150, 25, 25),
                              border=(255, 255, 255))
        # Aviso de curva: chip de HUD discreto (a placa 3D na
        # pista ja mostra a curva; o losango 2D gigante duplicava
        # a placa e tapava painel/pista — residuo da v17).
        try:
            curve = float(view["track"].curve_at(view["distance"] + 75.0))
        except Exception:
            curve = 0.0
        if abs(curve) >= 0.45 and view["race_state"] == "racing":
            direction = 1 if curve > 0 else -1
            label = "CURVA" + (" FORTE" if abs(curve) >= 0.7 else "")
            font = self._font(22)
            chip_w = font.size(label)[0] + 62
            chip_x = width - 16 - chip_w
            chip_y = 252
            self._panel((chip_x, chip_y, chip_w, 40), alpha=235,
                        radius=12, border=(255, 210, 60))
            cx, cy = chip_x + 24, chip_y + 20
            pygame.draw.polygon(self.screen, (250, 205, 45), [
                (cx - direction * 8, cy - 3),
                (cx + direction * 2, cy - 3),
                (cx + direction * 2, cy - 7),
                (cx + direction * 9, cy),
                (cx + direction * 2, cy + 7),
                (cx + direction * 2, cy + 3),
                (cx - direction * 8, cy + 3)])
            self._draw_text(label, chip_y + 5, font, (255, 235, 170),
                            x=chip_x + 46)

    # -- desenho: telas de menu ------------------------------------------------------
    def _draw_background(self, scroll=None, theme_index=None,
                         variant="menu"):
        """Cena hero das telas de menu: a corrida integrada ao layout.

        Com art.py, desenha ``art.draw_hero_scene`` (pista, pórtico,
        três karts de costas na grade, o azul grande em primeiro
        plano atrás dos adversários) em cache, sem faixa
        quadriculada por cima: a interface ocupa a coluna esquerda
        e o terço inferior que a composição reserva. No modo
        normal não há véu sobre a cena; no alto contraste a cena
        ganha prateleira preta e um véu preto em degradê no topo.
        Sem art.py, cai para o fundo decorativo interno.
        """
        if variant == "choice":
            # Fundo proprio da escolha (v17 corrigida): a cena hero
            # vazava entre os cartoes (fragmento de kart, refletor
            # cortado, faixa de pista) e a metade de baixo ficava
            # vazia. Aqui: ceu marinho, aneis do eco discretos,
            # horizonte baixo e quadriculado no pe — composto para
            # cartoes, sem fragmento de outra tela.
            def _paint(surf):
                width, height = surf.get_size()
                top = (0, 0, 0) if self._hc() else (5, 11, 36)
                bottom = (0, 0, 0) if self._hc() else (18, 52, 88)
                for i in range(48):
                    ratio = i / 47
                    col = tuple(int(top[c] + (bottom[c] - top[c])
                                    * ratio) for c in range(3))
                    pygame.draw.rect(
                        surf, col,
                        (0, height * i // 48, width,
                         height // 48 + 1))
                if not self._hc():
                    for cx, cy, r in ((512, 700, 170),):
                        for radius, col in ((r, (0, 120, 180)),
                                            (int(r * 0.68),
                                             (150, 110, 20))):
                            pygame.draw.circle(surf, col, (cx, cy),
                                               radius, 3)
                    pygame.draw.ellipse(
                        surf, (12, 40, 66),
                        (-200, height - 190, width + 400, 260))
                    pygame.draw.ellipse(
                        surf, (10, 34, 58),
                        (-320, height - 130, width + 640, 220))
                # v20: quadriculado INTEIRO no pe (2 fileiras de
                # quadrados 12x12, sem fileira cortada pela metade).
                for col in range(86):
                    for row in range(2):
                        pygame.draw.rect(
                            surf,
                            (210, 218, 232) if (col + row) % 2 == 0
                            else (14, 16, 28),
                            (col * 12, height - 24 + row * 12, 12, 12))
            surface = self._art_surface(
                ("choice-bg", self._hc()), WINDOW_SIZE, _paint,
                cache_attr="_bg_cache", cap=4)
            self.screen.blit(surface, (0, 0))
            return
        if _art_mod is not None and hasattr(_art_mod, "draw_hero_scene"):
            surface = self._art_surface(
                ("hero", self._hc(), variant), WINDOW_SIZE,
                lambda surf: _art_mod.draw_hero_scene(
                    surf, high_contrast=self._hc(), variant=variant),
                cache_attr="_bg_cache", cap=4)
            self.screen.blit(surface, (0, 0))
            return
        if scroll is None:
            scroll = 0.0 if self._reduce_motion() else time.monotonic() * 14.0
        theme = self._theme(theme_index)
        horizon = 300
        sway = 0.0 if self._reduce_motion() else \
            math.sin(time.monotonic() * 0.24)
        self._draw_sky(theme, horizon=horizon,
                       parallax=sway * 60,
                       scroll=scroll * 0.02)
        width, height = WINDOW_SIZE
        bend = sway * 130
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
            pygame.draw.rect(self.screen, theme["grass"][phase],
                             (0, y1, width, y0 - y1 + 1))
            rumble = ((0, 186, 255), (245, 245, 245))[phase]
            asphalt = theme.get("asphalt",
                                ((84, 86, 94), (74, 76, 84)))[phase]
            for scale, color in ((1.10, rumble), (1.0, asphalt)):
                pygame.draw.polygon(self.screen, color, [
                    (center1 - half1 * scale, y1), (center1 + half1 * scale, y1),
                    (center0 + half0 * scale, y0), (center0 - half0 * scale, y0)])
            if int((scroll + z0) // 8) % 2 == 0:
                pygame.draw.polygon(self.screen, (250, 230, 120), [
                    (center1 - half1 * 0.03, y1), (center1 + half1 * 0.03, y1),
                    (center0 + half0 * 0.03, y0), (center0 - half0 * 0.03, y0)])
        for rel, lateral, color_index in ((34, -0.62, 1), (64, 0.55, 4),
                                          (118, -0.3, 3)):
            factor = self._project_factor(rel)
            y = horizon + (height - horizon) * factor ** 0.92
            half = 470.0 * factor ** 0.78
            center = width / 2 + bend * (1.0 - min(1.0, factor)) ** 1.6
            self._draw_kart(center + lateral * half * 0.82, y,
                            172.0 * factor ** 0.78,
                            KART_COLORS[color_index % len(KART_COLORS)])

    def _header_center_x(self, panel_w):
        """Centro do cabeçalho sem invadir o badge de acessibilidade."""
        font = self.font_tiny
        badge_w = 56 + max(font.size("ACESSIBILIDADE")[0],
                           font.size("ainda não escolhida")[0]) + 28
        badge_left = WINDOW_SIZE[0] - 24 - badge_w
        return min(512, badge_left - 16 - panel_w // 2)

    def _draw_title(self, subtitle=None, top=26):
        """Título direto sobre o céu azul-marinho da cena, sem caixa."""
        title_font = self.font_title
        center_x = self._header_center_x(640)
        # Mesma linguagem do logo do menu (v17): ETERNAL branco,
        # CART dourado, filete dourado embaixo — nao um titulo
        # amarelo generico nas telas internas.
        left, right = "ETERNAL ", "CART"
        total_w = title_font.size(left + right)[0]
        start_x = center_x - total_w // 2
        self._draw_text(left, top, title_font, (255, 255, 255),
                        x=start_x)
        self._draw_text(right, top, title_font,
                        (255, 255, 0) if self._hc() else (255, 196, 0),
                        x=start_x + title_font.size(left)[0])
        pygame.draw.rect(
            self.screen, (255, 196, 0),
            (start_x, top + title_font.get_height() - 6, total_w, 5),
            border_radius=2)
        y = top + title_font.get_linesize()
        if subtitle:
            sub_font = self._font(32)
            self._text_center(
                self._fit_text(str(subtitle), sub_font, 620), y, sub_font,
                (255, 255, 255), x=center_x)
            y += sub_font.get_linesize()
        return y + 8

    def _draw_keycap(self, x, y, label, accent=False, height=42,
                     font_size=None):
        """Tecla desenhada (keycap) com o atalho; devolve a largura.

        F2/F3/F4 e S/N entram como teclas de verdade na interface,
        não como texto miúdo no rodapé — a letra cresce com a tecla
        e dispensa rótulo solto tipo "tecla" embaixo. ``accent``
        (dourado) destaca as teclas de acessibilidade nas telas de
        menu; na tela inicial todas as teclas têm o mesmo estilo.
        Antialiasing: corpo desenhado em superamostragem 3x e
        reduzido com ``smoothscale``.
        """
        font = self._font(font_size or max(27, int(height * 0.80)))
        text_w = font.size(str(label))[0]
        width = max(height, text_w + 20)
        if str(label) == "← →":
            width = max(width, 92)  # setas com respiro dentro da cápsula
        ss = 3
        cap = pygame.Surface((width * ss, height * ss), pygame.SRCALPHA)
        rect = cap.get_rect()
        radius = max(8, height // 3)
        pygame.draw.rect(cap, (255, 196, 0) if accent else (16, 28, 64),
                         rect, border_radius=radius * ss)
        # Face superior mais clara (volume de tecla de verdade).
        pygame.draw.rect(cap, (255, 220, 90) if accent else (28, 44, 92),
                         (3 * ss, 3 * ss, rect.width - 6 * ss,
                          rect.height - 11 * ss),
                         border_radius=max(6, radius - 3) * ss)
        pygame.draw.rect(cap, (255, 255, 255) if accent
                         else (0, 186, 255), rect, width=3 * ss,
                         border_radius=radius * ss)
        pygame.draw.line(cap, (0, 0, 0) if accent else (0, 105, 168),
                         (6 * ss, rect.bottom - 5 * ss),
                         (rect.right - 6 * ss, rect.bottom - 5 * ss),
                         3 * ss)
        cap = pygame.transform.smoothscale(cap, (width, height))
        self.screen.blit(cap, (int(x), int(y)))
        if str(label) == "← →":
            cy = int(y) + height // 2
            for direction in (-1, 1):
                cx = int(x) + width // 2 + direction * 20
                pygame.draw.polygon(self.screen, (255, 255, 255), [
                    (cx + direction * 13, cy),
                    (cx - direction * 5, cy - 10),
                    (cx - direction * 5, cy + 10)])
                pygame.draw.rect(self.screen, (255, 255, 255),
                                 (min(cx - direction * 5,
                                      cx - direction * 15),
                                  cy - 4, 10, 8))
            return width
        surface = font.render(str(label), True,
                              (10, 14, 36) if accent else (255, 255, 255))
        self.screen.blit(surface,
                         (int(x) + width // 2 - surface.get_width() // 2,
                          int(y) + height // 2 - surface.get_height() // 2))
        return width

    def _draw_command_bar(self, commands, y=None, uniform=False,
                          slim=False, label_size=28, key_height=None,
                          label_bold=True):
        """Barra de comandos do rodapé: teclas + rótulos grandes.

        ``commands`` é uma lista de (tecla, rótulo, destaque).
        ``uniform=True`` (tela inicial) deixa todas as teclas no
        mesmo estilo ciano/branco — nada de mistura dourado/ciano
        competindo com o foco. Na tela inicial, ``label_size=50`` e
        ``key_height=64`` dão rótulos e letras de tecla com 25 px
        reais de caixa-alta, sem barra de fundo competindo com os
        cartões; nas demais telas vale o tamanho padrão. Fundo (quando
        há) em superamostragem 3x. A barra fica dentro da tela, sem
        sobrepor painéis/cartões.
        """
        if key_height is None:
            key_height = 40 if slim else 42
        # v19: se nao couber em 928, o rotulo desce de tamanho e o
        # vao aperta — nunca vaza da tela nem encavala no vizinho
        # (a fonte nova estourou a barra do menu e da 1a tela).
        while True:
            label_font = self._font(label_size, bold=label_bold)
            key_font = self._font(max(27, int(key_height * 0.80)))
            gap_key = 12
            gap_cmd = 44 if label_size >= 50 else (30 if slim else 34)
            widths = []
            for key, label, _accent in commands:
                key_w = max(key_height, key_font.size(str(key))[0] + 20)
                if str(key) == "← →":
                    key_w = max(key_w, 92)
                widths.append(key_w + gap_key
                              + label_font.size(label)[0])
            total = sum(widths) + gap_cmd * (len(commands) - 1)
            if total <= 928 or label_size <= 25:
                break
            label_size -= 4
        gaps = None
        if uniform and len(commands) > 1:
            rest = 952 - sum(widths)
            gap_cmd = max(24, rest // (len(commands) - 1))
            gaps = [gap_cmd] * (len(commands) - 1)
            gaps[-1] += rest - gap_cmd * (len(commands) - 1)
            total = sum(widths) + sum(gaps)
        elif total > 928:
            gap_cmd = max(14, (928 - sum(widths))
                          // max(1, len(commands) - 1))
            total = sum(widths) + gap_cmd * (len(commands) - 1)
        bar_h = key_height if label_size >= 50 else (60 if slim else 62)
        if y is None:
            y = WINDOW_SIZE[1] - 24 - bar_h
        # Grade uniforme comeca exatamente na margem da tela (36),
        # sem depender da paridade das larguras (v14: "Setas").
        bar = pygame.Rect(36 if uniform else 512 - total // 2,
                          y, total, bar_h)
        if label_size < 50:
            ss = 3
            bg = pygame.Surface(((total + 56) * ss, bar_h * ss),
                                pygame.SRCALPHA)
            pygame.draw.rect(bg, (6, 10, 30, 252),
                             bg.get_rect(), border_radius=18 * ss)
            pygame.draw.rect(bg, (72, 122, 172, 255), bg.get_rect(),
                             width=2 * ss, border_radius=18 * ss)
            self.screen.blit(
                pygame.transform.smoothscale(bg, (total + 56, bar_h)),
                (bar.x - 28, y))
        x = bar.x
        for index, ((key, label, accent), width) in enumerate(
                zip(commands, widths)):
            key_w = self._draw_keycap(
                x, y + (bar_h - key_height) // 2, key,
                accent=accent and not uniform, height=key_height)
            label_y = y + bar_h // 2 - label_font.get_height() // 2
            self._draw_text(label, label_y, label_font,
                            (255, 255, 255), x=x + key_w + gap_key)
            x += width + (gaps[index] if gaps and index < len(gaps)
                          else gap_cmd)
        return bar

    def _draw_hint(self, text, y=None):
        """Dica de rodapé legível, sem sobrepor o conteúdo da tela.

        Fonte de 28 px; se não cabe numa linha, quebra em duas em
        vez de encolher. Borda ciano discreta (sem dourado genérico)
        e margem inferior própria, acima da borda da janela.
        """
        font = self._font(28, bold=False)
        lines = self._wrap_lines(str(text), font, 920)[:2]
        line_h = font.get_linesize()
        height = line_h * len(lines) + 18
        if y is None:
            y = WINDOW_SIZE[1] - 22 - height
        width = max(font.size(line)[0] for line in lines) + 52
        pill = (512 - width // 2, y, width, height)
        bg = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(bg, (0, 0, 0, 255) if self._hc()
                         else (6, 10, 30, 246), bg.get_rect(),
                         border_radius=min(20, height // 2))
        pygame.draw.rect(bg, (255, 255, 255, 255) if self._hc()
                         else (72, 122, 172, 255), bg.get_rect(), width=2,
                         border_radius=min(20, height // 2))
        self.screen.blit(bg, pill[:2])
        line_y = y + 9
        for line in lines:
            self._text_center(line, line_y, font, (255, 255, 255),
                              shadow=False)
            line_y += line_h
        return y + height

    def _draw_accessibility_badge(self):
        """Estado da acessibilidade em linguagem comum, no canto.

        "Ainda não escolhida" (primeira abertura), "ativada" ou
        "desligada" — sem jargão de bastidor, sem faixa de erro e
        sem depender de verde/vermelho: o ícone muda de forma
        (ondas sonoras x alto-falante cortado) e o texto diz o
        estado. A falta de voz neste computador é avisada à parte,
        como informação secundária na própria tela inicial.
        """
        enabled = self.accessibility_enabled
        state = ("ativada" if enabled is True else
                 "desligada" if enabled is False else
                 "ainda não escolhida")
        font = self.font_tiny
        line1 = font.render("ACESSIBILIDADE", True, (150, 230, 255))
        line2 = font.render(state, True, (255, 255, 255))
        text_w = max(line1.get_width(), line2.get_width())
        icon_w = 52
        pill_w = icon_w + text_w + 30
        pill_h = line1.get_height() + line2.get_height() + 18
        pill = pygame.Rect(WINDOW_SIZE[0] - 24 - pill_w, 24,
                           pill_w, pill_h)
        bg = pygame.Surface(pill.size, pygame.SRCALPHA)
        pygame.draw.rect(bg, (0, 0, 0, 255) if self._hc()
                         else (6, 10, 30, 242), bg.get_rect(),
                         border_radius=16)
        pygame.draw.rect(bg, (72, 122, 172, 255), bg.get_rect(), width=2,
                         border_radius=16)
        self.screen.blit(bg, pill.topleft)
        sx, sy = pill.x + 14, pill.centery
        pygame.draw.polygon(self.screen, (255, 255, 255), [
            (sx, sy - 6), (sx + 8, sy - 6), (sx + 17, sy - 14),
            (sx + 17, sy + 14), (sx + 8, sy + 6), (sx, sy + 6)])
        if enabled is False:
            pygame.draw.line(self.screen, (255, 196, 0),
                             (sx + 22, sy - 11), (sx + 36, sy + 11), 5)
        else:
            for radius in (9, 15):
                pygame.draw.arc(
                    self.screen, (0, 186, 255),
                    (sx + 13, sy - radius, radius * 1.4, radius * 2),
                    math.radians(-55), math.radians(55), 4)
        text_x = pill.x + icon_w + 6
        self.screen.blit(line1, (text_x, pill.y + 7))
        self.screen.blit(line2, (text_x, pill.y + 9 + line1.get_height()))
        return pill

    def _draw_notice(self):
        if self._notice_text and time.monotonic() < self._notice_until:
            lines = self._wrap_lines(self._notice_text, self.font_small, 820)
            line_h = self.font_small.get_linesize()
            height = 24 + line_h * len(lines)
            self._panel((72, WINDOW_SIZE[1] - height - 104, 880, height),
                        alpha=248, color=(22, 30, 66), radius=16,
                        border=(255, 196, 0))
            y = WINDOW_SIZE[1] - height - 92
            for line in lines:
                self._text_center(line, y, self.font_small, (255, 255, 255),
                                  shadow=False)
                y += line_h

    def _draw_menu_icon(self, action, cx, cy, selected, size=38):
        """Icone por acao do menu (v17 corrigida, superamostrado 3x).

        Silhuetas grandes e inequivocas a 36 px: bandeira
        quadriculada ondulada = offline, globo com duas pessoas
        = online, livro aberto com paginas e volante = tutorial,
        engrenagem de dentes retos = configuracoes, porta
        entreaberta com seta saindo = sair. Sempre visivel; a
        seta de foco fica na direita da linha.
        """
        gold = (255, 196, 0)
        cyan = (0, 186, 255)
        soft = (175, 200, 235)
        ink = (12, 16, 38)
        color = gold if selected else soft
        accent = cyan if selected else soft
        action = str(action or "")
        ss = 3
        # v21: icone menor que a pilula de selecao (o mastro da
        # bandeira atravessava as bordas em todas as resolucoes).
        size = max(30, min(36, int(size)))
        icon = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
        ox, oy = size * ss // 2, size * ss // 2

        k = size / 48.0  # desenho em referencial 48, escalado

        def P(x, y):
            return (ox + x * k * ss, oy + y * k * ss)

        def line(a, b, col, w=3):
            pygame.draw.line(icon, col, P(*a), P(*b),
                             max(1, int(w * k * ss)))

        def rect(x, y, w, h, col, width=0, radius=0):
            pygame.draw.rect(
                icon, col,
                (ox + x * k * ss, oy + y * k * ss,
                 w * k * ss, h * k * ss),
                int(width * k * ss),
                border_radius=int(radius * k * ss))

        def circle(x, y, r, col, width=0):
            pygame.draw.circle(icon, col, P(x, y), r * k * ss,
                               int(width * k * ss))

        def poly(points, col, width=0):
            pygame.draw.polygon(icon, col, [P(x, y) for x, y in points],
                                int(width * k * ss))

        if action == "play_offline":  # bandeira quadriculada no mastro
            line((-14, -16), (-14, 16), color, 3)
            circle(-14, -17, 3, color)
            for row in range(3):
                for col in range(4):
                    wave = 2 if col % 2 else 0
                    cell = ((248, 248, 250) if (row + col) % 2 == 0
                            else ink)
                    rect(-12 + col * 7, -15 + row * 7 + wave, 7, 7, cell)
            poly([(-12, -15), (16, -13), (16, 8), (-12, 6)], color, 2)
        elif action == "play_online":  # globo atras + duas pessoas
            circle(0, -8, 14, color, 3)
            line((-14, -8), (14, -8), color, 2)
            for dx in (-12, 12):
                circle(dx, 7, 7, accent)
                poly([(dx - 10, 20), (dx - 8, 13), (dx + 8, 13),
                      (dx + 10, 20)], accent)
        elif action == "tutorial":  # volante (aprender a dirigir)
            circle(0, 0, 16, color, 6)
            line((-16, 0), (16, 0), color, 5)
            line((0, 0), (0, 15), color, 5)
            circle(0, 0, 5, gold if selected else cyan)
        elif action == "settings":  # engrenagem de dentes retos
            for step in range(8):
                angle = step * math.pi / 4
                tx, ty = math.cos(angle) * 13, math.sin(angle) * 13
                # dente retangular orientado pelo raio
                px, py = -math.sin(angle) * 4, math.cos(angle) * 4
                rx, ry = math.cos(angle) * 4, math.sin(angle) * 4
                poly([(tx - px - rx, ty - py - ry),
                      (tx + px - rx, ty + py - ry),
                      (tx + px + rx, ty + py + ry),
                      (tx - px + rx, ty - py + ry)], color)
            circle(0, 0, 12, color)
            circle(0, 0, 6, ink)
            circle(0, 0, 3, color)
        elif action == "quit":  # porta entreaberta, seta saindo
            rect(-16, -16, 20, 32, color, width=3, radius=2)
            poly([(-13, -13), (1, -9), (1, 13), (-13, 13)], accent)
            circle(-4, 1, 2, ink)  # macaneta
            poly([(3, -4), (11, -4), (11, -10), (18, 0), (11, 10),
                  (11, 4), (3, 4)], gold if selected else cyan)
        else:
            circle(0, 0, 7, color)
        icon = pygame.transform.smoothscale(icon, (size, size))
        self.screen.blit(icon, (int(cx - size // 2), int(cy - size // 2)))

    def _draw_track_card_scene(self, index, strip, theme):
        """Mini-cena da pista (v17 corrigida: escala uniforme).

        Referencial 264x120 desenhado com escala UNIFORME (cover,
        com corte centrado): a versao anterior escalava x e y
        separados e esticava lua/arvores/farol no cartao grande.
        A mesma cena no mini cartao do menu e no cartao de
        escolha, com estrada em perspectiva integrada e
        identidade forte: aneis do eco + arquibancada no Vale,
        picos nevados + neblina + zigue-zague na Serra, farol
        com feixe sobre o mar + boias no Farol.
        """
        screen = self.screen
        old_clip = screen.get_clip()
        screen.set_clip(strip)
        scale = max(strip.width / 264.0, strip.height / 120.0)
        ox = strip.x + (strip.width - 264 * scale) / 2
        oy = strip.y + (strip.height - 120 * scale) / 2

        def X(v):
            return ox + v * scale

        def Y(v):
            return oy + v * scale

        def R(v):
            return max(1, int(round(v * scale)))

        def poly(points, col):
            pygame.draw.polygon(
                screen, col, [(X(x), Y(y)) for x, y in points])

        def circle(x, y, r, col, width=0):
            pygame.draw.circle(screen, col, (int(X(x)), int(Y(y))),
                               R(r), width)

        def line(a, b, col, w=2):
            pygame.draw.line(screen, col, (X(a[0]), Y(a[1])),
                             (X(b[0]), Y(b[1])), max(1, R(w)))

        try:
            # Ceu em duas faixas + horizonte.
            pygame.draw.rect(screen, theme["sky_top"], strip)
            pygame.draw.rect(screen, theme["sky_bottom"],
                             (strip.x, int(Y(58)), strip.width,
                              strip.bottom - int(Y(58))))
            ground = 92  # linha do chao no referencial
            if index == 1:  # Serra: lua, picos nevados, pinheiros
                circle(42, 30, 17, (238, 243, 255))
                circle(36, 36, 4, (206, 216, 238))
                for peak_x, peak_h, col in (
                        (78, 62, theme["mountain"]),
                        (140, 78, theme["mountain"]),
                        (205, 56, theme["hill"]),
                        (248, 68, theme["mountain"])):
                    poly([(peak_x - 52, ground), (peak_x, ground - peak_h),
                          (peak_x + 52, ground)], col)
                    poly([(peak_x - 13, ground - peak_h + 15),
                          (peak_x, ground - peak_h),
                          (peak_x + 13, ground - peak_h + 15)],
                         (232, 238, 250))
                for pine_x, pine_h in ((24, 44), (104, 36), (176, 42),
                                       (238, 34)):
                    poly([(pine_x - 13, ground), (pine_x, ground - pine_h),
                          (pine_x + 13, ground)], (14, 48, 44))
                    poly([(pine_x - 4, ground - pine_h + 9),
                          (pine_x, ground - pine_h),
                          (pine_x + 4, ground - pine_h + 9)],
                         (232, 238, 250))
            elif index == 2:  # Farol: mar, torre, feixe, boias
                sea = theme.get("sea") or (14, 64, 96)
                pygame.draw.rect(screen, sea,
                                 (strip.x, int(Y(70)), strip.width,
                                  int(Y(ground)) - int(Y(70))))
                circle(232, 26, 13, (238, 243, 255))
                for dash in range(4):  # reflexo da lua no mar
                    yy = 76 + dash * 4
                    line((220 + dash * 2, yy), (244 - dash * 2, yy),
                         (150, 190, 225), 2)
                # Feixe sobre o mar (termina na agua, nao na lua).
                beam = pygame.Surface(strip.size, pygame.SRCALPHA)
                for alpha, top, bottom in ((22, 40, 96), (38, 50, 86),
                                           (60, 58, 78)):
                    pygame.draw.polygon(beam, (255, 236, 170, alpha), [
                        ((X(58) - strip.x), (Y(22) - strip.y)),
                        ((X(196) - strip.x), (Y(top) - strip.y)),
                        ((X(196) - strip.x), (Y(bottom) - strip.y))])
                screen.blit(beam, strip.topleft)
                lx = 52
                for i, col in enumerate(
                        ((238, 240, 244), (214, 52, 52)) * 2):
                    y1 = ground - i * 17
                    poly([(lx - (15 - i * 2), y1), (lx + (15 - i * 2), y1),
                          (lx + (13 - i * 2), y1 - 17),
                          (lx - (13 - i * 2), y1 - 17)], col)
                pygame.draw.rect(screen, (255, 240, 170),
                                 (X(lx - 8), Y(16), R(16), R(9)))
                poly([(lx - 12, 16), (lx + 12, 16), (lx, 4)],
                     (200, 45, 45))
                pygame.draw.ellipse(screen, (24, 30, 44),
                                    (X(lx - 30), Y(ground - 6),
                                     R(60), R(14)))
                for buoy_x in (150, 206):  # boias listradas
                    poly([(buoy_x - 7, 88), (buoy_x + 7, 88),
                          (buoy_x, 74)], (214, 52, 52))
                    line((buoy_x - 4, 82), (buoy_x + 4, 82),
                         (240, 240, 244), 3)
                    circle(buoy_x, 72, 3, (255, 240, 170))
                for palm_x in (238,):
                    line((palm_x, ground), (palm_x + 8, ground - 42),
                         (110, 82, 50), 4)
                    for ang in (-1.1, -0.55, 0.0, 0.55, 1.1):
                        line((palm_x + 8, ground - 42),
                             (palm_x + 8 + math.sin(ang) * 26,
                              ground - 52 + abs(ang) * 12),
                             (30, 124, 76), 4)
            else:  # Vale: colinas, arquibancada, aneis do eco
                poly([(0, ground), (70, 34), (150, ground)],
                     theme["hill"])
                poly([(110, ground), (196, 26), (264, ground)],
                     theme["mountain"])
                # Arquibancada com cobertura e publico.
                for row in range(3):
                    pygame.draw.rect(
                        screen, (44, 56, 88),
                        (X(14), Y(72 - row * 9), R(64), R(9)))
                    for dot in range(8):
                        circle(20 + dot * 8, 70 - row * 9, 2.4,
                               ((235, 55, 55), (255, 196, 0),
                                (0, 186, 255), (240, 240, 240))[
                                   (dot + row) % 4])
                poly([(8, 46), (84, 40), (84, 48), (8, 54)],
                     (18, 28, 58))
                line((8, 54), (84, 48), (0, 186, 255), 3)
                for tree_x, tree_r in ((104, 15), (132, 11), (226, 13)):
                    pygame.draw.rect(screen, (52, 38, 28),
                                     (X(tree_x - 3), Y(ground - 16),
                                      R(6), R(16)))
                    circle(tree_x, ground - 26, tree_r, (30, 110, 72))
                    circle(tree_x - tree_r // 2, ground - 18,
                           tree_r * 2 // 3, (38, 128, 82))
                # Eco como ondas de som (v21): fonte no poste e
                # arcos abertos para a direita, nao alvo abstrato.
                line((158, ground), (158, 54), (52, 60, 78), 4)
                pygame.draw.rect(screen, (18, 26, 52),
                                 (X(146), Y(34), R(24), R(24)),
                                 border_radius=R(4))
                circle(158, 46, 7, (220, 232, 248))
                for radius, col in ((20, (0, 220, 255)),
                                    (34, (245, 248, 255)),
                                    (48, (255, 196, 0))):
                    pygame.draw.arc(
                        screen, col,
                        (X(164 - radius), Y(46 - radius),
                         R(radius * 2), R(radius * 2)),
                        -1.05, 1.05, max(3, R(4)))
                for fx, fy in ((96, 30), (150, 18), (214, 44),
                               (244, 24), (60, 22)):  # vaga-lumes
                    circle(fx, fy, 2, (255, 240, 170))
            if index == 1:  # neblina sobre os picos (sem lavar tudo)
                fog = pygame.Surface(strip.size, pygame.SRCALPHA)
                for fy, alpha in ((52, 84), (74, 104)):
                    pygame.draw.ellipse(
                        fog, (205, 198, 235, alpha),
                        (-20, Y(fy) - strip.y, strip.width + 40, R(20)))
                screen.blit(fog, strip.topleft)
            # Chao + estrada em perspectiva integrada a cena.
            pygame.draw.rect(screen, theme["grass"][0],
                             (strip.x, int(Y(ground)), strip.width,
                              strip.bottom - int(Y(ground))))
            if index == 2:
                pygame.draw.rect(screen, theme["dirt"][0],
                                 (strip.x, int(Y(ground)), strip.width,
                                  R(7)))
            poly([(58, 120), (118, ground), (146, ground), (206, 120)],
                 theme.get("asphalt", ((46, 50, 64),))[0])
            edge = theme.get("edge_light", (0, 186, 255))
            line((58, 120), (118, ground), edge, 3)
            line((206, 120), (146, ground), edge, 3)
            for dash in range(3):
                dy = ground + 5 + dash * 9
                dw = 2 + dash * 2
                pygame.draw.rect(screen, (255, 220, 120),
                                 (X(132 - dw / 2), Y(dy), R(dw), R(5)))
            if index == 1:  # zigue-zague da serra no chao
                line((16, 112), (52, 98), (255, 170, 90), 3)
                line((52, 98), (86, 112), (255, 170, 90), 3)
        finally:
            screen.set_clip(old_clip)

    def _draw_track_mini_icon(self, index, strip, theme):
        """Pictograma da pista p/ o mini cartao (v19).

        A cena completa (264x120) recortada numa faixa de 46 px
        virava uma fatia ilegivel do meio. Aqui cada pista e um
        simbolo grande e unico: aneis do eco, picos com lua,
        farol com feixe — le a 50% e em cinza pela forma.
        """
        screen = self.screen
        old_clip = screen.get_clip()
        screen.set_clip(strip)
        try:
            pygame.draw.rect(screen, theme["sky_top"], strip)
            pygame.draw.rect(
                screen, theme["sky_bottom"],
                (strip.x, strip.y + strip.height // 2,
                 strip.width, strip.height // 2))
            ground_y = strip.bottom - 9
            pygame.draw.rect(screen, theme["grass"][0],
                             (strip.x, ground_y, strip.width, 9))
            # Estrada em perspectiva no centro, igual nas tres.
            cx = strip.centerx
            pygame.draw.polygon(screen, (46, 50, 64), [
                (cx - 34, strip.bottom), (cx - 7, ground_y),
                (cx + 7, ground_y), (cx + 34, strip.bottom)])
            pygame.draw.line(screen, (255, 220, 120),
                             (cx, ground_y + 1), (cx, strip.bottom), 3)
            if index == 1:  # Serra: lua + picos nevados (v20 grandes)
                pygame.draw.circle(screen, (238, 243, 255),
                                   (strip.x + 32, strip.y + 16), 12)
                for peak_x, peak_h in ((72, 38), (122, 48), (170, 34)):
                    px = strip.x + peak_x
                    pygame.draw.polygon(screen, theme["mountain"], [
                        (px - 30, ground_y), (px, ground_y - peak_h),
                        (px + 30, ground_y)])
                    pygame.draw.polygon(screen, (232, 238, 250), [
                        (px - 8, ground_y - peak_h + 9),
                        (px, ground_y - peak_h),
                        (px + 8, ground_y - peak_h + 9)])
            elif index == 2:  # Farol: torre listrada + feixe
                lx = strip.x + 44
                beam = pygame.Surface(strip.size, pygame.SRCALPHA)
                for alpha, half in ((26, 15), (44, 9), (70, 4)):
                    pygame.draw.polygon(beam, (255, 236, 170, alpha), [
                        (lx - strip.x + 6, 10),
                        (strip.width - 20, 26 - half),
                        (strip.width - 20, 26 + half)])
                screen.blit(beam, strip.topleft)
                for i, col in enumerate(
                        ((238, 240, 244), (214, 52, 52)) * 2):
                    y1 = ground_y - i * 11
                    pygame.draw.polygon(screen, col, [
                        (lx - 14 + i, y1), (lx + 14 - i, y1),
                        (lx + 11 - i, y1 - 11), (lx - 11 + i, y1 - 11)])
                pygame.draw.rect(screen, (255, 240, 170),
                                 (lx - 7, strip.y + 4, 14, 8))
                pygame.draw.polygon(screen, (200, 45, 45), [
                    (lx - 11, strip.y + 5), (lx + 11, strip.y + 5),
                    (lx, strip.y - 5)])
                pygame.draw.circle(screen, (238, 243, 255),
                                   (strip.right - 26, strip.y + 14), 10)
            else:  # Vale: eco como ondas de som + arquibancada
                # v21: arcos abertos saindo de uma fonte (som que
                # volta = eco), nao alvo concentrico abstrato.
                src = (strip.x + 34, strip.y + 30)
                pygame.draw.circle(screen, (255, 240, 170), src, 6)
                pygame.draw.circle(screen, (10, 14, 36), src, 6, 2)
                for radius, col in ((16, (0, 220, 255)),
                                    (28, (245, 248, 255)),
                                    (40, (255, 196, 0))):
                    pygame.draw.arc(
                        screen, col,
                        (src[0] - radius, src[1] - radius,
                         radius * 2, radius * 2),
                        -1.05, 1.05, 5)
                # Arquibancada em degraus com publico a direita.
                gx = strip.x + 128
                for row in range(3):
                    pygame.draw.rect(
                        screen, (86, 108, 152),
                        (gx, ground_y - 12 - row * 11, 62, 11))
                    for dot in range(6):
                        pygame.draw.circle(
                            screen,
                            ((235, 55, 55), (255, 196, 0),
                             (248, 248, 248))[(dot + row) % 3],
                            (gx + 7 + dot * 10,
                             ground_y - 7 - row * 11), 3)
                pygame.draw.line(screen, (120, 235, 255),
                                 (gx - 4, ground_y - 38),
                                 (gx + 66, ground_y - 38), 4)
                for tree_x in (104,):
                    tx = strip.x + tree_x
                    pygame.draw.rect(screen, (52, 38, 28),
                                     (tx - 3, ground_y - 13, 6, 13))
                    pygame.draw.circle(screen, (30, 128, 80),
                                       (tx, ground_y - 21), 13)
        finally:
            screen.set_clip(old_clip)

    def _draw_menu_track_cards(self, x, y, width):
        """Mini cartoes das pistas (v19).

        Cena maior (46 px, era faixa de 34 ilegivel), nome inteiro
        e estado sem ambiguidade: a pista salva ganha pilula
        dourada "✓ SALVA" (mesmo selo da tela de escolha) e o
        cabecalho diz "PISTA SALVA"; as outras mostram so o clima,
        em regular apagado. Borda igual nos tres — dourado e so o
        selo de salva, nunca foco (aqui nao ha foco: clicar abre a
        escolha, como diz o "trocar >").
        """
        tracks = list(getattr(self, "tracks", []) or [])[:3]
        if not tracks:
            return y
        self._draw_text("PISTA SALVA", y, self._font(25),
                        (255, 220, 120), x=x)
        # v20: "trocar" como botao de verdade (pilula azul com
        # borda ciano e texto branco), nao texto fraco solto.
        trocar = "trocar pista >"
        trocar_font = self._font(25)
        trocar_w = trocar_font.size(trocar)[0] + 28
        trocar_rect = pygame.Rect(x + width - trocar_w, y - 3,
                                  trocar_w, 30)
        pygame.draw.rect(self.screen, (22, 52, 104), trocar_rect,
                         border_radius=15)
        pygame.draw.rect(self.screen, (0, 186, 255), trocar_rect,
                         width=2, border_radius=15)
        self._draw_text(trocar, y, trocar_font, (255, 255, 255),
                        x=trocar_rect.x + 14)
        y += 32
        gap = 12
        card_w = (width - gap * (len(tracks) - 1)) // len(tracks)
        card_h = 112
        saved = self._clamp_track(getattr(
            self.settings, "track_index", self.selected_track_index))
        moods = ("eco e refletores", "lua e neblina", "mar e farol")
        for index, track in enumerate(tracks):
            cx = x + index * (card_w + gap)
            theme = self._theme(index)
            self._click_rects.append(
                ((cx, y, card_w, card_h), ("track_card", index)))
            self._panel((cx, y, card_w, card_h), alpha=248, radius=14,
                        border=(72, 122, 172))
            # v20: pictograma maior (faixa de 60 px, era 52) e
            # nome/subtitulo em fonte cheia e clara.
            strip = pygame.Rect(cx + 6, y + 5, card_w - 12, 60)
            self._draw_track_mini_icon(index, strip, theme)
            pygame.draw.rect(self.screen, (72, 122, 172), strip,
                             width=2, border_radius=6)
            name = str(getattr(track, "name", f"Pista {index + 1}"))
            self._text_center(name, y + 68, self._font(27),
                              (255, 255, 255),
                              x=cx + card_w // 2, shadow=False)
            # Subtitulo em TODOS os cartoes (paralelismo v21: o
            # Vale salvo nao tinha subtitulo); SALVA vira selo no
            # canto do pictograma, sem substituir o subtitulo.
            self._text_center(moods[index], y + 90,
                              self._font(25),
                              (205, 222, 248),
                              x=cx + card_w // 2, shadow=False)
            if index == saved:
                badge = "SALVA"
                badge_font = self._font(22)
                pill_w = badge_font.size(badge)[0] + 34
                # Na borda do cartao (metade fora), nunca sobre
                # o pictograma (v22).
                pill = pygame.Rect(cx + card_w - pill_w - 10,
                                   y - 11, pill_w, 22)
                pygame.draw.rect(self.screen, (255, 196, 0), pill,
                                 border_radius=11)
                pygame.draw.rect(self.screen, (10, 14, 36), pill,
                                 width=2, border_radius=11)
                check_x, check_y = pill.x + 9, pill.centery
                pygame.draw.lines(
                    self.screen, (10, 14, 36), False,
                    [(check_x, check_y), (check_x + 4, check_y + 5),
                     (check_x + 11, check_y - 6)], 3)
                self._draw_text(badge, pill.y + 2, badge_font,
                                (10, 14, 36), x=pill.x + 23)
        return y + card_h

    def _draw_vehicle_card_scene(self, vehicle, strip):
        """Cena do cartão de veículo: silhuetas inconfundíveis.

        Carro largo de quatro rodas contra moto estreita de duas
        rodas em linha com piloto inclinado -- a mesma distinção
        do 3D e do pseudo-3D, legível sem depender de cor.
        """
        pygame.draw.rect(self.screen, (10, 20, 52), strip,
                         border_radius=8)
        pygame.draw.rect(self.screen, (16, 44, 84),
                         (strip.x, strip.y + strip.height // 2,
                          strip.width, strip.height // 2),
                         border_radius=8)
        pygame.draw.polygon(self.screen, (37, 41, 55), [
            (strip.x + 26, strip.bottom),
            (strip.centerx - 26, strip.bottom - 34),
            (strip.centerx + 26, strip.bottom - 34),
            (strip.right - 26, strip.bottom)])
        for dash in range(3):
            dy = strip.bottom - 28 + dash * 10
            dw = 3 + dash * 2
            pygame.draw.rect(self.screen, (255, 220, 120),
                             (strip.centerx - dw // 2, dy, dw, 6))
        bottom = strip.bottom - 8
        if vehicle == "moto":
            self._draw_kart(strip.centerx, bottom, 118,
                            KART_COLORS[2], vehicle="moto")
        else:
            self._draw_kart(strip.centerx, bottom, 150,
                            KART_COLORS[0], vehicle="carro")

    @staticmethod
    def _choice_card_lines(state, index):
        """Resumo visual curto do cartao de escolha (v17).

        A descricao completa (falada pelo leitor) nao cabe no
        cartao: na v16 ela era cortada no meio da frase ("...e
        uma") com metade do cartao vazia. O cartao mostra 3 linhas
        curtas que cabem inteiras; a descricao longa continua no
        audio e no item do menu.
        """
        if state == ST_TRACK:
            return (
                ("Equilibrada", "curvas dos dois lados",
                 "boa para aprender"),
                ("Técnica de montanha", "curvas fechadas",
                 "freie nas fortes"),
                ("Rápida à beira-mar", "retas para o turbo",
                 "curvas largas"),
            )[index % 3]
        if state == ST_VEHICLE:
            return (
                ("Estável e resistente", "158 km/h de reta",
                 "recomendado p/ começar"),
                ("Rápida e ágil, mas frágil", "162 km/h de reta",
                 "colisão custa caro"),
            )[index % 2]
        return (
            ("Adversários lentos", "cautelosos nas curvas",
             "bom para começar"),
            ("No seu ritmo", "o desafio padrão", "para todo piloto"),
            ("Rápidos e agressivos", "para experientes", "sem margem para erro"),
        )[index % 3]

    def _draw_menu_items(self, menu, panel_rect, row_height=None):
        """Itens do menu dentro do painel, sem nunca estourar (B1).

        Lista longa (Configurações) vira janela rolável: só cabem os
        itens que o painel comporta, o focado está sempre visível e
        setas indicam que há mais acima/abaixo. Fonte nunca abaixo de
        25: rótulo longo é truncado com reticências, não encolhido.
        """
        items = self._menu_items(menu)
        if not items:
            return
        current = getattr(menu, "current", None)
        current_index = next(
            (i for i, item in enumerate(items) if item is current), 0)
        x, y, w, h = (int(v) for v in panel_rect)
        font = self.font_medium
        if row_height is None:
            row_height = max(44, font.get_height() + 16)
        row_height = int(row_height)
        visible = max(1, (h - 20) // row_height)
        visible = min(visible, len(items))
        scroll = int(getattr(self, "_menu_scroll", 0) or 0)
        if current_index < scroll:
            scroll = current_index
        elif current_index >= scroll + visible:
            scroll = current_index - visible + 1
        scroll = max(0, min(scroll, len(items) - visible))
        self._menu_scroll = scroll
        item_y = y + 10
        for item_index in range(scroll, scroll + visible):
            item = items[item_index]
            self._click_rects.append(
                ((x + 18, item_y, w - 36, row_height - 8),
                 ("menu_item", item_index)))
            selected = item_index == current_index
            if selected:
                # Foco inequívoco sem depender só de cor: fundo elevado,
                # anel branco grosso, barra ciano à esquerda e seta.
                row_rect = pygame.Rect(x + 18, item_y, w - 36,
                                       row_height - 8)
                pygame.draw.rect(self.screen, (34, 52, 104), row_rect,
                                 border_radius=16)
                pygame.draw.rect(self.screen, (255, 255, 255), row_rect,
                                 width=4, border_radius=16)
                # v20: barra de foco fina e recuada — a de 10 px
                # encostava/cortava a borda do icone da bandeira.
                pygame.draw.rect(self.screen, (0, 186, 255),
                                 (row_rect.x + 3, row_rect.y + 8, 6,
                                  row_rect.height - 16),
                                 border_radius=3)
                cy = row_rect.centery
                # Seta de foco na direita: nao apaga o icone (v17).
                pygame.draw.polygon(self.screen, (255, 196, 0), [
                    (row_rect.right - 34, cy - 12),
                    (row_rect.right - 34, cy + 12),
                    (row_rect.right - 14, cy)])
                pygame.draw.polygon(self.screen, (10, 14, 36), [
                    (row_rect.right - 34, cy - 12),
                    (row_rect.right - 34, cy + 12),
                    (row_rect.right - 14, cy)], 2)
            # v20: icone com respiro da borda da pilula (centro
            # x+64, rotulo x+98) — nada cortado a esquerda.
            self._draw_menu_icon(getattr(item, "action", ""),
                                 x + 64,
                                 item_y + (row_height - 8) // 2,
                                 selected,
                                 size=row_height - 12)
            label = self._fit_text(str(getattr(item, "label", "")),
                                   font, w - 144)
            self._draw_text(
                label,
                item_y + (row_height - 8) // 2 - font.get_height() // 2 + 2,
                font,
                (255, 255, 255) if selected else (205, 218, 240),
                x=x + 98)
            item_y += row_height
        # Indicadores de rolagem (há mais itens fora da janela).
        if scroll > 0:
            pygame.draw.polygon(self.screen, (0, 186, 255), [
                (x + w - 34, y + 12), (x + w - 18, y + 26),
                (x + w - 50, y + 26)])
        if scroll + visible < len(items):
            pygame.draw.polygon(self.screen, (0, 186, 255), [
                (x + w - 34, y + h - 12), (x + w - 18, y + h - 26),
                (x + w - 50, y + h - 26)])
        if len(items) > visible:
            counter = f"{current_index + 1} de {len(items)}"
            surface = self.font_tiny.render(counter, True,
                                            (255, 220, 120))
            self.screen.blit(
                surface,
                (x + w - 58 - surface.get_width(), y + h - 34))

    def _draw_choice_cards(self, menu, header_bottom):
        """Pista/dificuldade em cartoes (v17 corrigida).

        Cartao alto que ocupa a tela (sem metade vazia), cena em
        escala uniforme, selo SALVA numa linha propria
        (nunca sobre a cena nem sobre os chevrons), resumo curto
        inteiro, barras de caracteristica rotuladas e barra de
        acao dizendo o que o Enter faz.
        """
        items = self._menu_items(menu)
        current = getattr(menu, "current", None)
        count = max(1, len(items))
        gap = 22
        card_w = min(304, (1024 - 96 - gap * (count - 1)) // count)
        total_w = card_w * count + gap * (count - 1)
        start_x = 512 - total_w // 2
        card_y = header_bottom + 26
        card_h = 394
        saved_track = self._clamp_track(
            getattr(self.settings, "track_index",
                    self.selected_track_index))
        saved_difficulty = getattr(self.settings, "difficulty", None) \
            or self.selected_difficulty
        saved_vehicle = _normalize_vehicle(
            getattr(self.settings, "vehicle", None)
            or getattr(self, "selected_vehicle", "carro"))
        vehicle_stats = ((("Velocidade", 2), ("Curva", 2),
                          ("Resistência", 3)),
                         (("Velocidade", 3), ("Curva", 3),
                          ("Resistência", 1)))
        track_stats = ((("Curvas", 2), ("Retas", 2)),
                       (("Curvas", 3), ("Retas", 1)),
                       (("Curvas", 1), ("Retas", 3)))
        diff_stats = ((("Velocidade", 1), ("Agressividade", 1)),
                      (("Velocidade", 2), ("Agressividade", 2)),
                      (("Velocidade", 3), ("Agressividade", 3)))
        for index, item in enumerate(items):
            x = start_x + index * (card_w + gap)
            selected = item is current
            self._click_rects.append(
                ((x, card_y, card_w, card_h), ("menu_item", index)))
            self._panel((x, card_y, card_w, card_h), alpha=248, radius=16,
                        border=(72, 122, 172))
            if selected:
                # v19 estados: FOCADO = anel branco + pilula branca
                # "FOCADO" (onde o Enter age); SALVA = pilula
                # dourada com visto (o que esta gravado). Cores e
                # lugares diferentes, sem depender de adivinhar.
                pygame.draw.rect(self.screen, (255, 255, 255),
                                 (x - 5, card_y - 5, card_w + 10,
                                  card_h + 10), width=5, border_radius=20)
                focus_font = self._font(25)
                focus_w = focus_font.size("FOCADO")[0] + 44
                focus = pygame.Rect(x + 14, card_y - 15, focus_w, 28)
                pygame.draw.rect(self.screen, (255, 255, 255), focus,
                                 border_radius=14)
                pygame.draw.polygon(self.screen, (10, 14, 36), [
                    (focus.x + 14, focus.y + 7),
                    (focus.x + 14, focus.y + 21),
                    (focus.x + 26, focus.centery)])
                self._draw_text("FOCADO", focus.y + 3, focus_font,
                                (10, 14, 36), x=focus.x + 32)
            value = getattr(item, "value", index)
            strip = pygame.Rect(x + 14, card_y + 14, card_w - 28, 112)
            if self.state == ST_TRACK:
                self._draw_track_card_scene(index, strip,
                                            self._theme(index))
                is_saved = value == saved_track
                chip = f"PISTA {index + 1} DE {count}"
                stats = track_stats[index % 3]
            elif self.state == ST_VEHICLE:
                self._draw_vehicle_card_scene(
                    _normalize_vehicle(value), strip)
                is_saved = _normalize_vehicle(value) == saved_vehicle
                chip = f"VEÍCULO {index + 1} DE {count}"
                stats = vehicle_stats[index % 2]
            else:
                level = index + 1
                pygame.draw.rect(self.screen, (10, 20, 52), strip,
                                 border_radius=8)
                pygame.draw.rect(self.screen, (16, 44, 84),
                                 (strip.x, strip.y + strip.height // 2,
                                  strip.width, strip.height // 2),
                                 border_radius=8)
                # Estrada no pe + chevrons grandes sobre ela.
                pygame.draw.polygon(self.screen, (37, 41, 55), [
                    (strip.x + 30, strip.bottom),
                    (strip.centerx - 22, strip.bottom - 34),
                    (strip.centerx + 22, strip.bottom - 34),
                    (strip.right - 30, strip.bottom)])
                for dash in range(3):
                    dy = strip.bottom - 28 + dash * 10
                    dw = 3 + dash * 2
                    pygame.draw.rect(
                        self.screen, (255, 220, 120),
                        (strip.centerx - dw // 2, dy, dw, 6))
                # v20: chevrons apontando p/ a DIREITA (>>> =
                # velocidade). Apontando p/ cima liam como
                # tendas/montanhas sobre a estrada.
                for chevron in range(3):
                    cx = strip.centerx + (chevron - 1) * 64
                    cy = strip.y + 44
                    color = ((255, 220, 70) if chevron < level
                             else (70, 80, 110))
                    pygame.draw.polygon(self.screen, color, [
                        (cx - 18, cy - 26), (cx + 14, cy),
                        (cx - 18, cy + 26), (cx - 18, cy + 10),
                        (cx - 2, cy), (cx - 18, cy - 10)])
                is_saved = value == saved_difficulty
                chip = f"NÍVEL {level} DE {count}"
                stats = diff_stats[index % 3]
            pygame.draw.rect(self.screen, (72, 122, 172), strip,
                             width=2, border_radius=8)
            # Linha do selo: chip de posicao a esquerda, SALVA
            # a direita — fora da cena, sem cobrir desenho nenhum.
            row_y = card_y + 136
            chip_font = self._font(20)
            chip_w = chip_font.size(chip)[0] + 24
            pygame.draw.rect(self.screen, (22, 36, 78),
                             (x + 14, row_y, chip_w, 30),
                             border_radius=15)
            pygame.draw.rect(self.screen, (72, 122, 172),
                             (x + 14, row_y, chip_w, 30), width=2,
                             border_radius=15)
            self._text_center(chip, row_y + 1, chip_font,
                              (160, 200, 240), x=x + 14 + chip_w // 2,
                              shadow=False)
            if is_saved:
                badge = "SALVA"  # v19: um nome so p/ o gravado
                surface = chip_font.render(badge, True, (10, 14, 36))
                pill = pygame.Rect(x + card_w - surface.get_width() - 44,
                                   row_y, surface.get_width() + 30, 30)
                pygame.draw.rect(self.screen, (255, 196, 0), pill,
                                 border_radius=15)
                check_x, check_y = pill.x + 9, pill.centery
                pygame.draw.lines(
                    self.screen, (10, 14, 36), False,
                    [(check_x, check_y), (check_x + 4, check_y + 5),
                     (check_x + 11, check_y - 6)], 3)
                self.screen.blit(surface, (pill.x + 24, pill.y + 1))
            label = self._fit_text(str(getattr(item, "label", "")),
                                   self.font_medium, card_w - 32)
            self._text_center(label, card_y + 172, self.font_medium,
                              (255, 255, 255),
                              x=x + card_w // 2, shadow=False)
            text_y = card_y + 216
            for line in self._choice_card_lines(self.state, index):
                if line:
                    self._text_center(
                        self._fit_text(line, self.font_tiny, card_w - 36),
                        text_y, self.font_tiny, (225, 232, 248),
                        x=x + card_w // 2, shadow=False)
                text_y += self.font_tiny.get_linesize()
            # Barras de caracteristica: rotulo + 3 segmentos.
            stat_y = card_y + (292 if len(stats) > 2 else 308)
            for stat_label, stat_value in stats:
                self._draw_text(stat_label, stat_y - 4, chip_font,
                                (160, 190, 225), x=x + 18)
                for seg in range(3):
                    seg_x = x + card_w - 104 + seg * 34
                    pygame.draw.rect(
                        self.screen,
                        (255, 196, 0) if seg < stat_value
                        else (52, 64, 96),
                        (seg_x, stat_y, 28, 12), border_radius=6)
                stat_y += 26
            action_y = card_y + card_h - 42
            # v20: barra de acao em TODOS os cartoes — o focado
            # diz o que o Enter faz; os outros, como focar. Sem
            # vazio inferior nos cartoes nao focados.
            if selected:
                pygame.draw.rect(self.screen, (34, 52, 104),
                                 (x + 14, action_y, card_w - 28, 34),
                                 border_radius=10)
                pygame.draw.rect(self.screen, (255, 255, 255),
                                 (x + 14, action_y, card_w - 28, 34),
                                 width=2, border_radius=10)
                action = ("Enter: correr aqui"
                          if self.state == ST_TRACK
                          else "Enter: usar este"
                          if self.state == ST_VEHICLE
                          else "Enter: usar esta")
                self._text_center(action, action_y + 5, self._font(25),
                                  (255, 255, 255), x=x + card_w // 2,
                                  shadow=False)
            else:
                pygame.draw.rect(self.screen, (14, 24, 52),
                                 (x + 14, action_y, card_w - 28, 34),
                                 border_radius=10)
                pygame.draw.rect(self.screen, (72, 122, 172),
                                 (x + 14, action_y, card_w - 28, 34),
                                 width=2, border_radius=10)
                self._text_center("Setas: focar aqui", action_y + 5,
                                  self._font(25), (175, 200, 235),
                                  x=x + card_w // 2, shadow=False)
        return card_y + card_h

    def _draw_menu_screen(self):
        self._draw_background(
            variant="choice" if self.state in (
                ST_TRACK, ST_VEHICLE, ST_DIFFICULTY) else "menu")
        menu = self.menu
        title = getattr(menu, "title", "") if menu else ""
        if self.state == ST_MAIN:
            header_bottom = self._draw_logo_panel(
                top=14, logo_w=540, logo_h=112)  # v19: sem vazio
            if header_bottom is None:
                header_bottom = self._draw_title(
                    "Corrida de kart para todos", top=18)
        else:
            header_bottom = self._draw_title(title, top=18)
        self._draw_accessibility_badge()
        items = self._menu_items(menu) if menu else []
        current = getattr(menu, "current", None) if menu else None
        description = getattr(current, "description", "") if current else ""
        if self.state in (ST_TRACK, ST_VEHICLE, ST_DIFFICULTY):
            cards_bottom = self._draw_choice_cards(menu, header_bottom)
            self._draw_command_bar([
                ("Setas", "Escolher", False), ("Enter", "Confirmar", False),
                ("Esc", "Voltar", False), ("F3", "Repetir", False),
                ("F4", "Calar", False)],
                y=max(cards_bottom + 26, WINDOW_SIZE[1] - 88))
            self._draw_notice()
            return
        desc_font = self._font(28, bold=False)
        # 470 (v12): o painel termina em x 518 e não engole mais
        # o kart 2 nem o poste esquerdo do pórtico (x 527-545,
        # base 513-559): capacete, banco e roda dianteira do
        # kart 2 (centro 572) e os karts 1 e 3 ficam visíveis à
        # direita do painel. Só a vaga pintada do kart 2 e a
        # borda esquerda da base do pórtico passam atrás dele.
        panel_w = 760 if self.state == ST_SETTINGS else 470
        panel_x = 512 - panel_w // 2 if self.state == ST_SETTINGS else 48
        desc_w = 648 if self.state == ST_MAIN else panel_w
        desc_lines = self._wrap_lines(str(description), desc_font,
                                      desc_w - 44)[:2] \
            if description else []
        desc_h = 20 + desc_font.get_linesize() * len(desc_lines) \
            if desc_lines else 0
        panel_y = header_bottom + 16
        # Rodapé reservado: descrição + barra de comandos nunca são
        # cobertas pelo painel (sem sobreposição).
        available = WINDOW_SIZE[1] - 104 - panel_y - \
            (desc_h + 12 if desc_h else 0) - \
            (140 if self.state == ST_MAIN else 0)  # mini cartoes v19
        row_height = max(46, self.font_medium.get_height() + 14)
        needed = 20 + row_height * max(1, len(items))
        panel_h = max(28 + row_height, min(needed, available))
        panel = (panel_x, panel_y, panel_w, panel_h)
        self._panel(panel, alpha=248)
        if menu is not None:
            self._draw_menu_items(menu, panel, row_height=row_height)
            if desc_lines:
                desc_y = panel_y + panel_h + 12
                self._panel((panel_x, desc_y, desc_w, desc_h), alpha=248,
                            radius=16, border=None)
                y = desc_y + 10
                for line in desc_lines:
                    self._text_center(line, y, desc_font, (255, 255, 255),
                                      x=panel_x + desc_w // 2,
                                      shadow=False)
                    y += desc_font.get_linesize()
        if self.state == ST_MAIN:
            cards_y = panel_y + panel_h + (desc_h + 18 if desc_h else 12)
            if cards_y + 140 <= WINDOW_SIZE[1] - 96:
                self._draw_menu_track_cards(panel_x, cards_y, 648)
        if self.state == ST_SETTINGS:
            commands = [("Setas", "Ajustar", False),
                        ("Esc", "Salvar e voltar", False),
                        ("F2", "Acessibilidade", False),
                        ("F3", "Repetir", False), ("F4", "Calar", False)]
        else:
            commands = [("Setas", "Navegar", False),
                        ("Enter", "Confirmar", False),
                        ("F2", "Acessibilidade", False),
                        ("F3", "Repetir", False), ("F4", "Calar", False)]
        self._draw_command_bar(commands)
        self._draw_notice()

    def _draw_focus_ring(self, rect):
        """Anel de foco único e grosso.

        Um anel dourado de 8 px ao redor do cartão de geometria fixa,
        com separação escura fina para definir a borda em cinza.
        Junto com o selo FOCADO acima do cartão e o cartão mais
        claro, o foco se lê sem depender de cor, em cinza e a
        50%/25%. Sem ponteiro. Superamostragem 4x (antialiasing).
        """
        ss = 4
        pad = 16
        layer = pygame.Surface(((rect.width + pad * 2) * ss,
                                (rect.height + pad * 2) * ss),
                               pygame.SRCALPHA)
        ring = pygame.Rect((pad - 10) * ss, (pad - 10) * ss,
                           (rect.width + 20) * ss,
                           (rect.height + 20) * ss)
        pygame.draw.rect(layer, (8, 12, 30, 255), ring,
                         width=12 * ss, border_radius=32 * ss)
        pygame.draw.rect(layer, (255, 255, 255, 255), ring,
                         width=8 * ss, border_radius=32 * ss)
        layer = pygame.transform.smoothscale(
            layer, (rect.width + pad * 2, rect.height + pad * 2))
        self.screen.blit(layer, (rect.x - pad, rect.y - pad))

    def _draw_accessibility_screen(self):
        """Primeira tela (v10): geometria fixa e hierarquia honesta.

        Cartões SEMPRE 460x144 nas mesmas posições (x 36 e 528,
        y 492), focado ou não. Foco: um anel dourado grosso único,
        selo FOCADO inteiro acima do cartão e do anel (selo
        em y 440-476, anel a partir de 482: 6 px de folga) e
        cartão focado mais claro com contraste ainda alto
        (descrição focada 11,1:1, não focada 12,1:1 — medido).
        Ícones dos dois cartões na mesma base óptica; o não
        focado tem fundo e textos próprios mais claros, sem véu
        por cima. Nota secundária de estado sempre presente na
        coluna esquerda (com ou sem voz), com ícone de
        informação (não alerta), linha de contexto menor e
        solução em negrito maior. Sem ponteiro.
        """
        margin = 36
        # Hero proprio da primeira tela (v14): amanhecer e luzes
        # verdes, nao o hero noturno do menu reaproveitado.
        self._draw_background(variant="primeira")
        header_bottom = self._draw_logo_panel(
            top=6, subtitle=False, logo_w=680, logo_h=124, x=margin)
        if header_bottom is None:
            header_bottom = self._draw_title("Bem-vindo!", top=12)

        # Pergunta: maior texto da coluna esquerda depois do logo.
        question_lines = ["Você quer ativar as opções",
                          "de acessibilidade?"]
        headline_font = self._font(58)
        y = max(header_bottom + 6, 136)
        for line in question_lines:
            self._draw_text(line, y + 3, headline_font, (4, 8, 24),
                            x=margin + 3)
            self._draw_text(line, y, headline_font, (255, 255, 255),
                            x=margin)
            y += headline_font.get_linesize()

        # Nota secundária de estado, SEMPRE presente para a coluna
        # esquerda não ficar vazia quando há voz: com backend de
        # fala detectado ela confirma; sem, orienta para o leitor
        # de tela. Mesmo painel contido na coluna esquerda nos dois
        # estados (432x108, borda direita em x 468, sem invadir a
        # pista), ícone de informação (não alerta), peso regular —
        # nunca competindo com a pergunta.
        note_w, note_h = 432, 108
        note_y = y + 16
        ss = 3
        pill = pygame.Surface((note_w * ss, note_h * ss),
                              pygame.SRCALPHA)
        pygame.draw.rect(pill, (0, 0, 0, 255) if self._hc()
                         else (14, 22, 50, 255), pill.get_rect(),
                         border_radius=18 * ss)
        pygame.draw.rect(pill, (72, 122, 172, 255), pill.get_rect(),
                         width=2 * ss, border_radius=18 * ss)
        self.screen.blit(
            pygame.transform.smoothscale(pill, (note_w, note_h)),
            (margin, note_y))
        # Ícone de informação (círculo com "i"), não alerta:
        # a nota orienta, não adverte.
        tx, ty = margin + 32, note_y + 34
        pygame.draw.circle(self.screen, (0, 186, 255), (tx, ty), 17)
        pygame.draw.circle(self.screen, (235, 245, 255), (tx, ty),
                           17, 3)
        pygame.draw.circle(self.screen, (10, 20, 48), (tx, ty - 8), 3)
        pygame.draw.rect(self.screen, (10, 20, 48),
                         (tx - 2, ty - 2, 5, 12), border_radius=2)
        note_x = margin + 60
        small_font = self._font(38, bold=False)
        note_font = self._font(44)
        if self._speech_available():
            context = "A voz do jogo lê esta tela."
            solution = ("Com SIM, menus e", "corrida são falados.")
        else:
            # Coerente (v15): sem voz sintetizada, quem le esta
            # tela e o leitor do jogador; a voz do jogo so entra
            # nas proximas telas se ele escolher SIM.
            context = "Seu leitor lê esta tela."
            solution = ("Com SIM, a voz do jogo",
                        "entra nas próximas telas.")
        self._draw_text(self._fit_text(context, small_font,
                                       note_w - 76),
                        note_y + 10, small_font, (168, 190, 224),
                        x=note_x)
        line_y = note_y + 40
        # v14: encolhe a fonte ate caber no painel (antes "leitor"
        # vazava pela borda direita; truncar com reticencias
        # esconderia justamente a orientacao do leitor de tela).
        fit_size = 44
        while fit_size > 30 and any(
                self._font(fit_size).size(line)[0] > note_w - 76
                for line in solution):
            fit_size -= 2
        note_font = self._font(fit_size)
        for line in solution:
            self._draw_text(line, line_y, note_font,
                            (240, 248, 255), x=note_x)
            line_y += note_font.get_linesize()

        # Cartões SIM/NÃO: geometria fixa nos dois estados de foco.
        items = self._menu_items(self.menu)
        current = getattr(self.menu, "current", None)
        if len(items) < 2:
            # v14 (bloqueante v13): sem menu montado a tela saia
            # SEM SIM/NÃO e 40% vazia. Os cartoes sao a pergunta:
            # sintetiza os dois itens e o foco no SIM, sempre.
            from types import SimpleNamespace
            items = [SimpleNamespace(action="accessibility_on",
                                     shortcut="S"),
                     SimpleNamespace(action="accessibility_off",
                                     shortcut="N")]
            current = items[0]
        card_y, card_w, card_h, gap = 492, 460, 144, 32
        details = {
            True: ("SIM", "voice", "Leitor + voz do jogo",
                   "Recomendado", "star"),
            False: ("NÃO", "screen", "Sem voz: tela e sons",
                    "Muda depois (F2)", "return"),
        }
        for index, item in enumerate(items[:2]):
            enabled = getattr(item, "action", "") == "accessibility_on"
            label, icon_kind, detail, tag, tag_icon = details[enabled]
            selected = item is current
            card = pygame.Rect(margin + index * (card_w + gap), card_y,
                               card_w, card_h)
            self._click_rects.append(
                (tuple(card), ("accessibility", enabled)))
            ss = 4
            body = pygame.Surface(((card.width + 16) * ss,
                                   (card.height + 16) * ss),
                                  pygame.SRCALPHA)
            inner = pygame.Rect(8 * ss, 4 * ss,
                                card.width * ss, card.height * ss)
            pygame.draw.rect(body, (0, 0, 0, 130), inner.move(0, 8 * ss),
                             border_radius=24 * ss)
            if self._hc():
                fill = (0, 0, 0, 255)
                border = (255, 255, 255, 255)
            elif selected:
                fill = (30, 52, 110, 255)      # focado: mais claro, contraste alto
                border = (150, 205, 245, 255)
            else:
                # Não focado legível de verdade (v8): fundo e textos
                # mais claros, sem parecer desabilitado.
                fill = (22, 32, 68, 255)
                border = (110, 140, 185, 255)
            pygame.draw.rect(body, fill, inner, border_radius=24 * ss)
            pygame.draw.rect(body, border, inner, width=2 * ss,
                             border_radius=24 * ss)
            body = pygame.transform.smoothscale(
                body, (card.width + 16, card.height + 16))
            self.screen.blit(body, (card.x - 8, card.y - 4))
            # Ícone no círculo; o não focado usa anel mais claro,
            # sem véu por cima do ícone.
            icon_c = (card.x + 56, card.y + 60)
            icon_r = 40
            ring = pygame.Surface(((icon_r + 4) * 2 * ss,
                                   (icon_r + 4) * 2 * ss),
                                  pygame.SRCALPHA)
            pygame.draw.circle(ring, (10, 24, 58, 255),
                               (ring.get_width() // 2,
                                ring.get_height() // 2), icon_r * ss)
            pygame.draw.circle(
                ring,
                (0, 186, 255, 255) if selected else (96, 140, 190, 255),
                (ring.get_width() // 2, ring.get_height() // 2),
                icon_r * ss, 3 * ss)
            ring = pygame.transform.smoothscale(
                ring, ((icon_r + 4) * 2, (icon_r + 4) * 2))
            self.screen.blit(ring, (icon_c[0] - icon_r - 4,
                                    icon_c[1] - icon_r - 4))
            if _art_mod is not None and \
                    hasattr(_art_mod, "draw_choice_icon"):
                _art_mod.draw_choice_icon(
                    self.screen,
                    (icon_c[0] - 34, icon_c[1] - 34, 68, 68), icon_kind)
            # Texto: título bold, descrição e etiqueta regulares
            # maiores que na v7, contraste alto nos dois estados.
            text_x = card.x + 104
            title_font = self._font(64)
            self._draw_text(
                label, card.y + 14, title_font,
                (255, 255, 255) if selected else (232, 240, 252),
                x=text_x)
            detail_font = self._font(46, bold=False)
            self._draw_text(
                detail, card.y + 64, detail_font,
                (240, 248, 255) if selected else (212, 226, 248),
                x=text_x)
            tag_font = self._font(44, bold=False)
            tag_y = card.y + 104
            tag_color = (160, 232, 255) if selected else (170, 212, 242)
            glyph = pygame.Surface((28 * ss, 28 * ss), pygame.SRCALPHA)
            gx = gy = 14 * ss
            if tag_icon == "star":
                star = []
                for step in range(10):
                    radius = (13 if step % 2 == 0 else 5.5) * ss
                    angle = -math.pi / 2 + step * math.pi / 5
                    star.append((gx + radius * math.cos(angle),
                                 gy + radius * math.sin(angle)))
                pygame.draw.polygon(glyph, tag_color + (255,), star)
                pygame.draw.polygon(glyph, (10, 24, 58, 255), star,
                                    2 * ss)
            else:
                pygame.draw.arc(glyph, tag_color + (255,),
                                (gx - 11 * ss, gy - 11 * ss,
                                 22 * ss, 22 * ss),
                                math.radians(40), math.radians(330),
                                5 * ss)
                pygame.draw.polygon(glyph, tag_color + (255,), [
                    (gx + 11 * ss, gy - 12 * ss),
                    (gx + 3 * ss, gy - 1 * ss),
                    (gx + 14 * ss, gy + 2 * ss)])
            glyph = pygame.transform.smoothscale(glyph, (28, 28))
            self.screen.blit(glyph, (text_x, tag_y + 5))
            self._draw_text(tag, tag_y, tag_font, tag_color,
                            x=text_x + 36)
            # Tecla S/N: mesma posição/tamanho nos dois cartões.
            shortcut = getattr(item, "shortcut", "") or \
                ("S" if enabled else "N")
            self._draw_keycap(card.right - 70, card.y + 16,
                              shortcut, accent=False, height=52,
                              font_size=44)
            if selected:
                self._draw_focus_ring(card)
                # Selo inteiro ACIMA do cartão e do anel de foco: o
                # anel começa em card.y-10 (482) e o selo termina em
                # 476, com 6 px de folga — na v9 ele sobrepunha o
                # anel em 4 px. Sem encostar no título nem na tecla
                # S/N dentro do cartão.
                seal_font = self._font(44)
                seal_text = "FOCADO"
                seal_w = seal_font.size(seal_text)[0] + 62
                seal = pygame.Rect(card.right - seal_w - 18,
                                   card.y - 52, seal_w, 36)
                pill = pygame.Surface((seal.width * ss, seal.height * ss),
                                      pygame.SRCALPHA)
                pygame.draw.rect(pill, (255, 255, 255, 255),
                                 pill.get_rect(),
                                 border_radius=18 * ss)
                pygame.draw.rect(pill, (10, 14, 36, 255),
                                 pill.get_rect(), width=3 * ss,
                                 border_radius=18 * ss)
                self.screen.blit(
                    pygame.transform.smoothscale(
                        pill, (seal.width, seal.height)), seal.topleft)
                pygame.draw.polygon(self.screen, (10, 14, 36), [
                    (seal.x + 16, seal.y + 8),
                    (seal.x + 16, seal.y + 28),
                    (seal.x + 32, seal.centery)])
                self._draw_text(seal_text, seal.y + 3, seal_font,
                                (10, 14, 36), x=seal.x + 50)
        # Rodapé em grade uniforme: margens de 36 e espaçamentos
        # iguais entre os três comandos, setas dentro da cápsula.
        self._draw_command_bar([
            ("Setas", "Escolher", False), ("Enter", "Confirmar", False),
            ("F3", "Ouvir de novo", False)],
            y=652, uniform=True, label_size=54, key_height=56,
            label_bold=False)
        self._draw_notice()

    def _draw_tutorial_screen(self):
        self._draw_background()
        pages = list(TUTORIAL_PAGES) or _FB_TUTORIAL_PAGES
        page = max(0, min(len(pages) - 1, self.tutorial_page))
        header_bottom = self._draw_title(
            f"Tutorial — página {page + 1} de {len(pages)}")
        self._draw_accessibility_badge()
        panel_y = header_bottom + 14
        panel_h = WINDOW_SIZE[1] - 110 - panel_y
        panel = (72, panel_y, 880, panel_h)
        self._panel(panel, alpha=248)
        # Resumo visual em tópicos (B7): nada de parede de texto. O
        # texto completo da página continua sendo falado por voz.
        text = self._tutorial_page_text(page)
        sentences = [part.strip() for part in text.replace("! ", ". ")
                     .split(". ") if part.strip()]
        heading = sentences[0] if sentences else "Tutorial"
        y = panel_y + 20
        for line in self._wrap_lines(heading, self.font_medium, 800)[:2]:
            self._text_center(line, y, self.font_medium, (255, 235, 150),
                              shadow=False)
            y += self.font_medium.get_linesize()
        y += 10
        bullet_font = self._font(28, bold=False)
        bullets = sentences[1:5]
        for sentence in bullets:
            if y + bullet_font.get_linesize() * 2 > panel_y + panel_h - 52:
                break
            pygame.draw.circle(self.screen, (255, 220, 70),
                               (116, y + 14), 7)
            lines = self._wrap_lines(sentence.rstrip(".") + ".",
                                     bullet_font, 760)
            for line_index, line in enumerate(lines[:2]):
                if line_index == 1 and len(lines) > 2:
                    line = self._fit_text(line + "…", bullet_font, 760)
                self._draw_text(line, y, bullet_font, (255, 255, 255),
                                x=140)
                y += bullet_font.get_linesize()
            y += 12
        self._text_center(
            "O texto completo desta página é falado por voz.",
            panel_y + panel_h - 42, self.font_tiny, (205, 218, 240),
            shadow=False)
        for index in range(len(pages)):
            cx = WINDOW_SIZE[0] // 2 + (index - (len(pages) - 1) / 2) * 30
            pygame.draw.circle(
                self.screen,
                (255, 210, 70) if index == page else (150, 165, 200),
                (int(cx), panel_y + panel_h + 24),
                9 if index == page else 6)
        self._click_rects.append(((0, panel_y, 300, panel_h),
                                  ("tutorial", -1)))
        self._click_rects.append(((724, panel_y, 300, panel_h),
                                  ("tutorial", 1)))
        self._draw_hint("Direita/clique avança • Esquerda volta • Escape sai")

    def _draw_lobby_screen(self):
        track_index = self._lobby_track_index
        self._draw_background(theme_index=track_index)
        header_bottom = self._draw_title("Sala online")
        self._draw_accessibility_badge()
        code = str(getattr(self.net, "room_code", None)
                   or self._lobby_announced_code or "....")
        panel_y = header_bottom + 12
        panel = (132, panel_y, 760, 438)
        self._panel(panel, alpha=248)
        y = panel_y + 12
        self._text_center("CÓDIGO DA SALA", y, self.font_small,
                          (255, 220, 120), shadow=False)
        y += self.font_small.get_linesize() + 4
        box_w, gap, box_h = 76, 16, 76
        start_x = WINDOW_SIZE[0] // 2 - (box_w * 4 + gap * 3) // 2
        for index, char in enumerate(code.upper()[:4].ljust(4, "•")):
            x = start_x + index * (box_w + gap)
            pygame.draw.rect(self.screen, (245, 248, 255),
                             (x, y, box_w, box_h), border_radius=16)
            pygame.draw.rect(self.screen, (255, 196, 45),
                             (x, y, box_w, box_h), width=4, border_radius=16)
            self._text_center(char, y + 8, self.font_title, (24, 28, 48),
                              x=x + box_w // 2, shadow=False)
        y += box_h + 8
        track_text = self._lobby_track_laps_text().strip()
        if track_text:
            self._text_center(
                self._fit_text(track_text, self.font_medium, 700), y,
                self.font_medium, (255, 235, 170), shadow=False)
            y += self.font_medium.get_linesize() + 2
        entries = list(self._lobby_state.values())
        names = self._room_players() or self._lobby_players
        ready_count = sum(1 for e in entries
                          if e.get("ready") or e.get("is_host"))
        self._text_center(
            f"Jogadores na sala ({len(names)}/8)"
            + (f" — {ready_count} pronto{'s' if ready_count != 1 else ''}"
               if entries else ""),
            y, self.font_medium, (255, 255, 255), shadow=False)
        y += self.font_medium.get_linesize() + 8
        my_id = str(getattr(self.net, "player_id", "")) if self.net else ""
        # Cor do jogador é sempre o ciano; os demais pegam as outras
        # cores em sequência. Colunas alinhadas: kart, nome, estado.
        entry_colors = []
        for entry in entries:
            if entry.get("id") == my_id:
                entry_colors.append(KART_COLORS[0])
            else:
                entry_colors.append(KART_COLORS[
                    self._stable_color_index(
                        entry.get("id") or entry.get("display"),
                        entry.get("display")) % len(KART_COLORS)])
        row_h = 44
        for index in range(8):
            column, row = divmod(index, 4)
            x = 168 + column * 368
            row_y = y + row * row_h
            if index < len(entries):
                entry = entries[index]
                color = entry_colors[index]
                self._draw_kart(x + 26, row_y + 42, 54, color,
                                is_player=entry.get("id") == my_id)
                marks = []
                if entry.get("is_host"):
                    marks.append("anfitrião")
                if entry.get("id") == my_id and \
                        str(entry.get("display", "")).lower() != "você":
                    marks.append("você")
                label = str(entry.get("display", "Piloto"))
                if marks:
                    label += f" ({', '.join(marks)})"
                font = self._font(28, bold=False)
                self._draw_text(
                    self._fit_text(label, font, 196), row_y + 4, font,
                    (255, 235, 150) if entry.get("id") == my_id
                    else (255, 255, 255), x=x + 56)
                ready = entry.get("ready") or entry.get("is_host")
                badge = "PRONTO" if ready else "aguardando"
                badge_color = (90, 255, 150) if ready else (205, 218, 240)
                surface = self.font_tiny.render(badge, True, badge_color)
                self.screen.blit(
                    surface, (x + 344 - surface.get_width(), row_y + 6))
            elif index < len(names):
                font = self._font(28, bold=False)
                self._draw_text(self._fit_text(names[index], font, 260),
                                row_y + 4, font, (255, 255, 255),
                                x=x + 56)
            else:
                pygame.draw.circle(self.screen, (120, 135, 170),
                                   (x + 24, row_y + 20), 11, 2)
                font = self._font(28, bold=False)
                self._draw_text("vaga livre", row_y + 4, font,
                                (170, 185, 215), x=x + 56)
        if not self._lobby_confirmed:
            self._text_center("Aguardando o servidor confirmar...",
                              panel_y + panel[3] - 38, self.font_small,
                              (255, 220, 150), shadow=False)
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
        header_bottom = self._draw_title(title)
        self._draw_accessibility_badge()
        panel_y = header_bottom + 18
        panel = (212, panel_y, 600, 280)
        self._panel(panel, alpha=248)
        if self.state == ST_JOIN_CODE:
            box_w, gap = 92, 18
            start_x = WINDOW_SIZE[0] // 2 - (box_w * 4 + gap * 3) // 2
            for index in range(4):
                x = start_x + index * (box_w + gap)
                filled = index < len(value)
                pygame.draw.rect(self.screen,
                                 (245, 248, 255) if filled else (34, 42, 76),
                                 (x, panel_y + 72, box_w, 104),
                                 border_radius=16)
                pygame.draw.rect(self.screen,
                                 (255, 196, 45) if index == len(value) else
                                 (120, 135, 180),
                                 (x, panel_y + 72, box_w, 104), width=4,
                                 border_radius=16)
                if filled:
                    self._text_center(value[index], panel_y + 90,
                                      self.font_title, (24, 28, 48),
                                      x=x + box_w // 2, shadow=False)
        else:
            pygame.draw.rect(self.screen, (245, 248, 255),
                             (262, panel_y + 92, 500, 76), border_radius=14)
            pygame.draw.rect(self.screen, (255, 196, 45),
                             (262, panel_y + 92, 500, 76), width=4,
                             border_radius=14)
            cursor = "_" if self._reduce_motion() or \
                int(time.monotonic() * 2) % 2 == 0 else " "
            self._text_center(
                self._fit_text(f"{value}{cursor}", self.font, 470),
                panel_y + 108, self.font, (24, 28, 48), shadow=False)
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
        header_bottom = self._draw_title(headline)
        self._draw_accessibility_badge()
        if position is not None and position <= 3 \
                and not self._reduce_motion():
            now = time.monotonic()
            for index in range(90):
                rng = random.Random(index * 37 + 11)
                x = (rng.uniform(0, WINDOW_SIZE[0])
                     + math.sin(now * 2 + index) * 18) % WINDOW_SIZE[0]
                y = (rng.uniform(0, WINDOW_SIZE[1])
                     + now * rng.uniform(45, 110)) % WINDOW_SIZE[1]
                confetti = KART_COLORS[index % len(KART_COLORS)]
                pygame.draw.rect(self.screen, confetti, (x, y, 9, 15))
        # Tabela de resultados: posição, piloto e tempo alinhados em
        # colunas; tempo de quem não terminou vem como estimado.
        rows = list(getattr(self, "_result_rows", []) or [])
        if not rows:
            rows = [(index + 1, line, "", "(você)" in line, False)
                    for index, line in enumerate(self._result_lines)]
        panel_y = header_bottom + 12
        row_h = 36
        panel_h = 76 + row_h * max(1, len(rows))
        panel = (142, panel_y, 740, panel_h)
        self._panel(panel, alpha=248)
        self._checkered_strip((158, panel_y + 10, 708, 14), rows=2)
        header_font = self.font_tiny
        y = panel_y + 32
        self._draw_text("POS.", y, header_font, (255, 220, 120), x=176)
        self._draw_text("PILOTO", y, header_font, (255, 220, 120), x=252)
        self._draw_text("TEMPO", y, header_font, (255, 220, 120), x=596)
        y += 40
        font = self._font(28, bold=False)
        for pos, name, time_label, is_player, estimated in rows:
            if is_player:
                pygame.draw.rect(self.screen, (52, 64, 110),
                                 (158, y - 3, 708, row_h - 2),
                                 border_radius=10)
            color = (255, 235, 150) if is_player else (255, 255, 255)
            self._draw_text(f"{pos}º", y, font, color, x=176)
            label = str(name) + (" (você)" if is_player else "")
            self._draw_text(self._fit_text(label, font, 320), y, font,
                            color, x=252)
            self._draw_text(
                self._fit_text(str(time_label), font, 262), y, font,
                (255, 205, 130) if estimated else color, x=596)
            y += row_h
        if self.menu is not None:
            items = self._menu_items(self.menu)
            menu_y = panel_y + panel_h + 14
            # Opções em botões lado a lado, sem empurrar a tabela.
            count = max(1, len(items))
            gap = 16
            button_w = min(300, (880 - gap * (count - 1)) // count)
            total_w = button_w * count + gap * (count - 1)
            start_x = 512 - total_w // 2
            current = getattr(self.menu, "current", None)
            for index, item in enumerate(items):
                x = start_x + index * (button_w + gap)
                selected = item is current
                self._click_rects.append(
                    ((x, menu_y, button_w, 58), ("menu_item", index)))
                pygame.draw.rect(
                    self.screen,
                    (255, 255, 255) if self._hc() and selected else
                    (255, 196, 45) if selected else (12, 16, 38),
                    (x, menu_y, button_w, 58), border_radius=16)
                pygame.draw.rect(
                    self.screen,
                    (255, 255, 255) if selected else (120, 135, 180),
                    (x, menu_y, button_w, 58), width=3, border_radius=16)
                label_font = self.font_medium
                self._text_center(
                    self._fit_text(str(getattr(item, "label", "")),
                                   label_font, button_w - 28),
                    menu_y + 10, label_font,
                    (0, 0, 0) if selected else (255, 255, 255),
                    x=x + button_w // 2, shadow=False)
        # Kart do jogador (ciano) ao lado da tabela.
        self._draw_kart(942, panel_y + panel_h, 132, KART_COLORS[0],
                        is_player=True, boost=(position == 1),
                        shield=(position is not None
                                and 1 < position <= 3))

    def _draw_menu_overlay(self):
        """Pausa sem colisão com o HUD: cena escurecida, sem HUD atrás."""
        overlay = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        overlay.fill((3, 5, 16, 226 if self._hc() else 205))
        self.screen.blit(overlay, (0, 0))
        # Título PAUSA sobre painel próprio, longe da faixa do HUD.
        title_panel = (512 - 210, 64, 420, self.font_title.get_height() + 28)
        self._panel(title_panel, alpha=248)
        self._text_center("PAUSA", 78, self.font_title,
                          (255, 255, 0) if self._hc() else (255, 220, 70),
                          shadow=False)
        panel_y = title_panel[1] + title_panel[3] + 22
        items = self._menu_items(self.menu) if self.menu else []
        row_height = max(48, self.font_medium.get_height() + 18)
        panel_h = 44 + row_height * max(1, len(items))
        panel = (262, panel_y, 500, panel_h)
        self._panel(panel, alpha=248)
        self._checkered_strip((262, panel_y, 500, 14), rows=2)
        # Itens abaixo da faixa quadriculada, dentro do painel.
        inner = (262, panel_y + 16, 500, panel_h - 16)
        if self.menu is not None:
            self._draw_menu_items(self.menu, inner, row_height=row_height)
            current = getattr(self.menu, "current", None)
            if current is not None and getattr(current, "description", ""):
                # Descrição sobre painel opaco (B5), nunca solta na pista.
                lines = self._wrap_lines(str(current.description),
                                         self.font_tiny, 640)[:2]
                desc_h = 16 + len(lines) * self.font_tiny.get_linesize()
                desc_y = panel_y + panel_h + 14
                self._panel((512 - 350, desc_y, 700, desc_h), alpha=248,
                            radius=16, border=None)
                y = desc_y + 8
                for line in lines:
                    self._text_center(line, y, self.font_tiny,
                                      (255, 255, 255), shadow=False)
                    y += self.font_tiny.get_linesize()
        self._draw_hint("Setas/mouse navegam • Enter confirma • Escape continua")

    # -- desenho: despacho por tela ----------------------------------------------------
    def _draw(self):
        self._click_rects = []
        if self.state == ST_ACCESSIBILITY:
            self._draw_accessibility_screen()
        elif self.state in (ST_RACE, ST_ONLINE_RACE):
            self._draw_race()
        elif self.state == ST_PAUSE:
            self._draw_race(show_hud=False)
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
        # Sem faixa quadriculada genérica emoldurando as telas: a
        # cena hero e os cartões já carregam a identidade da corrida.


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
