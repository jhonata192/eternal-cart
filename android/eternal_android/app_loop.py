"""Jogo Eternal Cart ligado no Android: menu, corrida, som e gráficos.

Marco provado no aparelho (29/12/2026, sessão 01:31): TTS e gestos
funcionando, menu falado navegável e sair encerrando normalmente.
O que faltava era o jogo: opções diziam "ainda não está ligado",
sem música, sem sons e sem gráfico. Este módulo liga tudo,
reaproveitando o núcleo desktop (``kart_acessivel``: menus, pistas,
corrida/física/IA/itens) e os assets reais que já vão no APK:

- menu principal completo pelos gestos do Juan (deslize
  esquerda/direita navega, toque duplo entra, arrastar para baixo
  volta): jogar offline (pista -> veiculo -> dificuldade ->
  corrida, Etapa 5D), jogar
  online (criar/entrar em sala; sem servidor configurado, fala o
  motivo real e volta), tutorial e tutorial detalhado página a
  página, configurações com volumes separados e sair;
- música do menu/corrida/resultados e sons reais via
  ``game_audio`` (navegação, confirmação, motor, beep direcional
  contínuo de curva, sucesso/erro de curva, poderes, colisões, fim
  de corrida e retorno da música do menu);
- gráficos 2D fiéis aos dados da corrida (``render2d``; limite
  declarado: não é a renderização 3D desktop);
- corrida jogável: segurar um dedo acelera, inclinar o celular
  vira o volante (calibração no início, sensibilidade e zona morta
  nas configurações), segundo dedo freia/ré, deslizar para cima usa
  o item, deslizar para baixo pausa, toque duplo fala o status.
"""

from __future__ import annotations

import logging
import math
import queue
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from .gestures import Gesture, GestureRecognizer, TouchEvent
from .menu_control import GestureMenuController
from .race_control import RaceControlConfig, RaceController
from .race_logic import (ITEM_DESCRIPTIONS, ITEM_LABELS,
                         ITEM_SOUNDS, OPPONENT_ITEM_SOUNDS,
                         ContinuousCues, adapt_tutorial_pages,
                         casco_warning_text, finite, format_time,
                         item_label, results_speech, safe_name,
                         status_text)
from .settings_android import AndroidSettings

log = logging.getLogger("eternal_android.loop")

FIRST_SCREEN_SPEECH = (
    "Eternal Cart. Para jogar com os gestos do jogo, suspenda o "
    "TalkBack pelo atalho de acessibilidade, por exemplo segurando "
    "os dois botões de volume. O jogo fala por conta própria. "
    "Para voltar ao TalkBack, use o mesmo atalho."
)
RACE_CONTROLS_SPEECH = (
    "Controles da corrida: segure um dedo na tela para acelerar e "
    "solte para desacelerar. Incline o celular para a esquerda e "
    "para a direita para virar, como um volante. Segundo dedo na "
    "tela freia e, parado, dá ré. Deslize para cima para usar o "
    "item, deslize para baixo para pausar e toque duas vezes para "
    "ouvir sua posição, volta e velocidade. O beep do lado da "
    "curva diz para onde virar."
)
# ITEM_LABELS vem de race_logic (mesmos seis itens do núcleo).


@dataclass
class _Item:
    label: str
    action: str
    value: Any = None
    description: str = ""


# -- veiculos (Etapa 5D) -------------------------------------------------
# A ficha unica e kart_acessivel.vehicles (a mesma do desktop
# 2026.12.29.113); aqui so leitura, com degradacao para o carro se o
# nucleo nao importar -- nenhum numero magico proprio no Android.
_VEHICLE_FALLBACK = {
    "carro": ("Carro Lume Kart S", "Estável e resistente", 44.0),
    "moto": ("Moto Vento Falcão", "Rápida e ágil, mas frágil", 45.1),
}


def vehicle_id(value: Any) -> str:
    try:
        from kart_acessivel.vehicles import normalize_vehicle

        return normalize_vehicle(value)
    except Exception:
        return "moto" if str(value).strip().lower() in (
            "moto", "motocicleta", "bike", "motorcycle") else "carro"


def vehicle_label(value: Any) -> str:
    try:
        from kart_acessivel.vehicles import vehicle_label as _label

        return _label(value)
    except Exception:
        return _VEHICLE_FALLBACK[vehicle_id(value)][0]


def vehicle_tagline(value: Any) -> str:
    try:
        from kart_acessivel.vehicles import get_vehicle

        return get_vehicle(value).tagline
    except Exception:
        return _VEHICLE_FALLBACK[vehicle_id(value)][1]


def vehicle_max_speed(value: Any) -> float:
    try:
        from kart_acessivel.vehicles import get_vehicle

        return float(get_vehicle(value).max_speed)
    except Exception:
        return _VEHICLE_FALLBACK[vehicle_id(value)][2]


def vehicle_ficha_text(value: Any) -> str:
    try:
        from kart_acessivel.vehicles import vehicle_ficha

        return vehicle_ficha(value)
    except Exception:
        label, tagline, _speed = _VEHICLE_FALLBACK[vehicle_id(value)]
        return f"{label}. {tagline}."


class FallbackMenu:
    """Menu mínimo se kart_acessivel não importar (não deve acontecer)."""

    def __init__(self) -> None:
        self.title = "Menu principal"
        self.items = [
            _Item("Jogar offline", "play_offline",
                  description="Corrida contra o computador."),
            _Item("Jogar online", "play_online",
                  description="Corrida contra outros jogadores."),
            _Item("Tutorial", "tutorial",
                  description="O essencial antes da primeira corrida."),
            _Item("Tutorial detalhado", "tutorial_detalhado",
                  description="Todos os sons e modos, página a página."),
            _Item("Configurações", "settings",
                  description="Volumes, voltas, dificuldade e servidor."),
            _Item("Sair", "quit", description="Fecha o jogo."),
        ]
        self.index = 0

    @property
    def current(self):
        return self.items[self.index % len(self.items)]

    def move(self, delta: int):
        self.index = (self.index + int(delta)) % len(self.items)
        return self.current

    def announcement(self) -> str:
        item = self.current
        return (f"{self.title}. Item {self.index + 1} de "
                f"{len(self.items)}: {item.label}. {item.description}")


def build_main_menu() -> Any:
    try:
        from kart_acessivel.menus import main_menu

        return main_menu()
    except Exception as exc:
        log.warning("menus do jogo não importaram (%s); menu mínimo", exc)
        return FallbackMenu()


class _SimpleMenu:
    """Menu Android próprio (configurações, pausa, texto) falável."""

    def __init__(self, title: str, items: list):
        self.title = title
        self.items = items
        self.index = 0

    @property
    def current(self):
        return self.items[self.index % len(self.items)] if self.items else None

    def move(self, delta: int):
        self.index = (self.index + int(delta)) % len(self.items)
        return self.current

    def announcement(self) -> str:
        item = self.current
        if item is None:
            return f"{self.title}. Nenhum item."
        text = (f"{self.title}. Item {self.index + 1} de "
                f"{len(self.items)}: {item.label}.")
        if item.description:
            text += f" {item.description}"
        return text


class _KartView:
    """Kart a partir de snapshot online (mesmos campos do offline)."""

    def __init__(self, data: dict):
        self.name = str(data.get("name") or "?")
        self.distance = float(data.get("distance") or 0.0)
        self.lateral = float(data.get("lateral") or 0.0)
        self.speed = float(data.get("speed") or 0.0)
        self.item = data.get("item")
        # Etapa 5D: snapshot novo traz vehicle; antigo degrada carro.
        self.vehicle = vehicle_id(data.get("vehicle"))
        self.finished = bool(data.get("finished"))
        for field in ("shield_time", "boost_time", "boost_factor",
                      "spin_time", "grip_time", "slow_time",
                      "drift_charge", "drift_cooldown",
                      "slipstream_factor", "slipstream_time",
                      "slide"):
            setattr(self, field, float(data.get(field) or 0.0)
                    if field != "slipstream_factor"
                    else float(data.get(field) or 1.0))
        self.boost_source = str(data.get("boost_source") or "")
        self.drift_tier = int(data.get("drift_tier") or 0)
        self.drifting = bool(data.get("drifting"))


class _OnlineRaceView:
    """Corrida online do servidor com a cara da corrida offline.

    Renderer, audio, status e beep de curva leem os mesmos campos;
    a fisica e a do servidor (OnlineRace do nucleo), nao simulacao
    local fingida.
    """

    def __init__(self, track, laps=3, difficulty="normal"):
        self.track = track
        self.laps = max(1, int(laps))
        self.difficulty = difficulty
        self.state = "countdown"
        self.countdown = 3.0
        self.time = 0.0
        self.player = _KartView({"name": "Voce"})
        self.vehicle = self.player.vehicle
        self.opponents: list = []
        self.position = 1
        self.lap = 1
        self.results = []
        self.pools: list = []
        self.projectiles: list = []

    @property
    def total_distance(self):
        lap_length = float(getattr(self.track, "lap_length", 0)
                           or getattr(self.track, "length", 0) or 0)
        return lap_length * self.laps

    def apply(self, snapshot: dict, my_id) -> None:
        self.state = str(snapshot.get("state") or self.state)
        try:
            self.countdown = float(snapshot.get("countdown") or 0.0)
        except (TypeError, ValueError):
            pass
        players = [pl for pl in snapshot.get("players") or []
                   if isinstance(pl, dict)]
        mine = None
        opponents = []
        for pl in players:
            if str(pl.get("id")) == str(my_id):
                mine = pl
            else:
                opponents.append(_KartView(pl))
        if mine is not None:
            self.player = _KartView(mine)
            self.vehicle = self.player.vehicle
            self.position = int(mine.get("position") or 1)
            self.lap = int(mine.get("lap") or 1)
        self.opponents = opponents
        self.time = float(snapshot.get("time") or self.time or 0.0)
        self.pools = [pool for pool in snapshot.get("pools") or []
                      if isinstance(pool, dict)]
        self.projectiles = [proj for proj
                            in snapshot.get("projectiles") or []
                            if isinstance(proj, dict)]

    def cue_state(self) -> dict:
        try:
            from kart_acessivel.race import cue_state

            return cue_state(self.track, self.player.distance,
                             self.player.speed, self.player.lateral,
                             self.difficulty, self.player.vehicle)
        except Exception:
            return {}

    def brake_warning_cue(self):
        try:
            from kart_acessivel.race import brake_warning_cue

            return brake_warning_cue(
                self.track, self.player.distance, self.player.speed,
                self.player.lateral, self.difficulty,
                self.player.vehicle)
        except Exception:
            return None


class AndroidApp:
    """Estado do jogo Android: telas, corrida, som e fala."""

    def __init__(
        self,
        speech: Any,
        recognizer: GestureRecognizer,
        menu: Any = None,
        log_notice: str = "",
        on_stage: Optional[Callable[[str], None]] = None,
        settings: Optional[AndroidSettings] = None,
        race_controller: Optional[RaceController] = None,
        sensor: Any = None,
        audio: Any = None,
        renderer: Any = None,
    ) -> None:
        self.speech = speech
        self.recognizer = recognizer
        self.log_notice = log_notice
        self.on_stage = on_stage
        self._stage("antes de carregar configuracoes")
        self.settings = settings or AndroidSettings.load()
        self._stage("configuracoes carregadas")
        self.audio = audio
        self.renderer = renderer
        self.sensor = sensor
        self.race_controller = race_controller or RaceController(
            RaceControlConfig(
                tilt_max_degrees=self.settings.tilt_max_degrees,
                tilt_deadzone_degrees=self.settings.tilt_deadzone_degrees))
        self.running = True
        self.activated: list = []
        self.screen = "main"
        self.menu = menu if menu is not None else build_main_menu()
        self.controller = GestureMenuController(
            self.menu, speak=self._speak)
        self._menu_stack: list = []
        self.tracks: list = []
        self.selected_track = self.settings.track_index
        self.selected_difficulty = self.settings.difficulty
        self.selected_vehicle = vehicle_id(
            getattr(self.settings, "vehicle", "carro"))
        self.tutorial_pages: list = []
        self.tutorial_index = 0
        self.tutorial_title = "Tutorial"
        self.race: Any = None
        self.paused = False
        self._beep_next = 0.0
        self._elapsed = 0.0
        self._tilt_calibrated = False
        self._keyboard = {"steer": 0.0, "accelerate": False,
                          "brake": False, "item": False}
        self._text_entry: Optional[dict] = None
        self._net: Any = None
        self._announced_controls = False
        self._curve_active = False
        self._last_offroad = False
        self._draw_failed = False
        # run_loop registra aqui o passo que sobe mixer/musica na
        # hora (primeiro gesto / entrada na corrida), sem depender
        # de contagem de frames: com draw lento os frames adiados
        # nunca chegavam e o jogo ficava mudo (log 29/12 09:47).
        self.ensure_audio = None
        self._in_gesture = False
        self._pending_music = None
        self._pending_sensor = False
        self._audio_missing_logged = False
        self._speech_audio_state = queue.SimpleQueue()
        self._last_position_spoken = None
        self._last_position_spoken_at = -1e9
        self._sensor_ok = False
        self._sensor_wait_since = None
        self._sensor_fallback_announced = False
        self._sensor_first_roll_logged = False
        self._sensor_last_roll_at = None
        self._steer_logged_value = 0.0
        self._steer_logged_at = -1e9
        self._race_touch_down_at = None
        self._race_touch_start_x = None
        self._online = False
        self._online_ready = False
        self._online_code = None
        self._last_countdown_spoken = None
        # Lógica original: cues contínuos, throttles de fala de
        # evento, itens já descritos e linhas de resultado.
        self._cues = ContinuousCues()
        self._event_speech_last: dict = {}
        self._items_announced: set = set()
        self._last_position_seen = None
        self._result_lines: list = []
        self._result_title = "Resultados"
        self._apply_speech_settings()

    # -- utilidades ------------------------------------------------------

    def _stage(self, message: str) -> None:
        if self.on_stage is not None:
            try:
                self.on_stage(message)
            except Exception:
                pass

    def _speak(self, text: str, interrupt: bool = True,
               force: bool = False) -> None:
        if not text:
            return
        # Acessibilidade desligada silencia os anuncios da CORRIDA,
        # nunca os menus: sem F2 no Android, menu mudo prendia o
        # jogador cego no silencio, sem caminho falado de volta ao
        # item que religa (defeito 29/12). Navegacao, configuracoes,
        # tutorial, pausa e resultados falam sempre; ``force`` e a
        # confirmacao do proprio ligar/desligar.
        if (not force
                and self.settings.accessibility_enabled is False
                and self.screen == "race"):
            return
        try:
            self.speech.speak(text, interrupt=interrupt)
        except TypeError:
            try:
                self.speech.speak(text)
            except Exception as exc:
                self._stage(f"fala falhou: {type(exc).__name__}: {exc}")
        except Exception as exc:
            self._stage(f"fala falhou: {type(exc).__name__}: {exc}")

    def _apply_speech_settings(self) -> None:
        for name, value in (("set_volume", self.settings.voice_volume),
                            ("set_rate", self.settings.speech_rate)):
            setter = getattr(self.speech, name, None)
            if callable(setter):
                try:
                    setter(value)
                except Exception:
                    pass

    def _ensure_audio(self) -> None:
        # Gesto nunca sobe mixer/musica/Prism: inicializacao pesada
        # fica nos passos adiados por tempo, fora do caminho do
        # toque (29/12: musica e fala na abertura, gesto fechava).
        if self._in_gesture:
            return
        if self.audio is None and callable(self.ensure_audio):
            try:
                self.ensure_audio()
            except Exception as exc:
                self._stage(
                    f"audio sob demanda falhou: {type(exc).__name__}: {exc}")
        if self.audio is None and not self._audio_missing_logged:
            self._audio_missing_logged = True
            self._stage("audio indisponivel; jogo falado continua sem "
                        "musica/sons (motivo logado na abertura)")

    def speech_audio_state(self, speaking: bool) -> None:
        """Callback thread-safe da voz; pygame é tocado só pelo loop SDL."""
        self._speech_audio_state.put(bool(speaking))

    def _apply_speech_audio_state(self) -> None:
        latest = None
        while True:
            try:
                latest = self._speech_audio_state.get_nowait()
            except queue.Empty:
                break
        if latest is None or self.audio is None:
            return
        method = getattr(self.audio, "duck" if latest else "unduck", None)
        if callable(method):
            try:
                method()
            except Exception as exc:
                self._stage(f"ducking de fala falhou: {type(exc).__name__}")

    def _play(self, name: str, category: str = "fx", pan: float = 0.0,
              volume: float = 1.0) -> None:
        self._ensure_audio()
        if self.audio is not None:
            try:
                self.audio.play(name, category=category, pan=pan,
                                volume=volume,
                                allow_load=not self._in_gesture)
            except TypeError:
                try:
                    self.audio.play(name, category=category, pan=pan,
                                    volume=volume)
                except Exception as exc:
                    self._stage(f"som {name} falhou: {type(exc).__name__}")
            except Exception as exc:
                self._stage(f"som {name} falhou: {type(exc).__name__}")

    def _music(self, name: str) -> None:
        if self._in_gesture:
            # Carregar/trocar musica e decode nativo: fora do gesto,
            # no proximo update do loop.
            self._pending_music = name
            self._stage(f"musica {name} adiada para fora do gesto")
            return
        self._ensure_audio()
        if self.audio is not None:
            try:
                self.audio.play_music(name)
            except Exception:
                pass

    def _set_menu(self, menu: Any, screen: str, announce: bool = True):
        self.menu = menu
        self.screen = screen
        self.controller = GestureMenuController(menu, speak=self._speak)
        if announce:
            self.controller.announce(interrupt=True)

    def _push_menu(self, menu: Any, screen: str):
        self._menu_stack.append((self.menu, self.screen))
        self._set_menu(menu, screen)

    def _pop_menu(self) -> bool:
        if not self._menu_stack:
            return False
        menu, screen = self._menu_stack.pop()
        self._set_menu(menu, screen)
        return True

    # -- abertura ----------------------------------------------------------

    def start(self) -> None:
        # Abertura segura: nenhuma musica/mixer/Prism/grafico antes
        # do menu falado estar de pe (crash 29/12 09:xx sem log).
        self._stage("antes de enfileirar primeira tela falada")
        self._speak(FIRST_SCREEN_SPEECH, interrupt=True)
        if self.log_notice:
            self._speak(self.log_notice, interrupt=False)
        self._stage("primeira tela enfileirada para fala")
        self.controller.announce(interrupt=False)
        self._stage("menu principal anunciado")

    def start_deferred_music(self) -> bool:
        name = "race" if self.screen == "race" else "menu"
        self._stage(f"antes de iniciar musica adiada: {name}")
        if self.audio is None:
            self._stage("musica adiada sem audio; menu falado continua")
            return False
        try:
            ok = bool(self.audio.play_music(name))
        except Exception as exc:
            ok = False
            self._stage(f"musica adiada falhou: {type(exc).__name__}: {exc}")
        self._stage(f"musica adiada {'tocando' if ok else 'nao iniciou'}: {name}")
        if not ok:
            self._speak("A musica nao iniciou, mas o menu falado continua.", interrupt=False)
        return ok

    # -- gestos --------------------------------------------------------------

    def _is_primary_touch(self, event: TouchEvent) -> bool:
        primary = getattr(self.recognizer, "primary_touch", None)
        if primary is None:
            return False
        if event.finger_id != primary.finger_id:
            return False
        return (not event.source or not primary.source
                or event.source == primary.source)

    def handle_touch(self, event: TouchEvent) -> None:
        # Na corrida arrastar dirige/acelera; swipe so no soltar.
        self.recognizer.early_swipe = not (
            self.screen == "race" and not self.paused)
        gesture = self.recognizer.feed(event)
        if self.screen == "race" and not self.paused:
            # Toque segurado acelera NA HORA, sem esperar classificar
            # gesto; arrastar o dedo segurado tambem dirige (reserva
            # se o sensor de inclinacao falhar).
            if gesture is Gesture.TOUCH_DOWN:
                self._race_touch_start_x = event.x
                self._stage("corrida: dedo na tela, acelerando")
            elif (event.phase == "move"
                    and self._race_touch_start_x is not None
                    and not self._sensor_ok
                    and self._is_primary_touch(event)):
                # So sem sensor: com inclinacao viva, arrastar nao
                # soma direcao por cima do volante. So o dedo
                # principal: o segundo dedo e freio, nao volante, e
                # o mouse emulado do mesmo dedo nao conta duas vezes.
                dx = event.x - self._race_touch_start_x
                full = self.recognizer.config.px(96.0)
                self.race_controller.set_fallback_steer(
                    max(-1.0, min(1.0, dx / full)),
                    now=self._elapsed, hold_seconds=None)
            elif gesture in (Gesture.TOUCH_UP, Gesture.TAP,
                             Gesture.SWIPE_LEFT, Gesture.SWIPE_RIGHT,
                             Gesture.CANCELLED):
                self._race_touch_start_x = None
                self._stage("corrida: dedo saiu, desacelerando")
        if gesture is not None:
            self.handle_gesture(gesture)

    def handle_gesture(self, gesture: Gesture) -> None:
        # Gesto nunca fecha o app: log antes/depois (flush no
        # arquivo), nenhuma inicializacao pesada aqui dentro e
        # qualquer falha Python vira log + fala, jogo continua.
        self._stage(f"gesto recebido: {gesture.value} na tela {self.screen}")
        self._in_gesture = True
        try:
            if self.screen == "race":
                self._race_gesture(gesture)
            elif self.screen == "tutorial":
                self._tutorial_gesture(gesture)
            elif self.screen == "text_entry":
                self._text_entry_gesture(gesture)
            elif self.screen == "settings":
                self._settings_gesture(gesture)
            elif self.screen == "vehicle":
                self._vehicle_gesture(gesture)
            else:
                action = self.controller.handle(gesture)
                if action.kind == "move":
                    self._play("menu_move")
                    self._stage(
                        f"menu {self.screen}: {getattr(action.item, 'label', '')}")
                elif action.kind == "activate":
                    self._play("menu_select")
                    self._activate(action.item)
                elif action.kind == "back":
                    self._play("menu_back")
                    self._back()
        except Exception as exc:
            self._stage(f"gesto {gesture.value} falhou e foi isolado: "
                        f"{type(exc).__name__}: {exc}")
            self._speak("Esse gesto falhou, mas o jogo continua aberto.")
        finally:
            self._in_gesture = False
        self._stage(f"gesto concluido: {gesture.value} na tela {self.screen}")

    def _back(self) -> None:
        if self.screen == "main":
            self._speak("Você já está no menu principal.")
            self.controller.announce(interrupt=False)
            return
        if not self._pop_menu():
            self._set_menu(build_main_menu(), "main")
        self._music("menu")

    def _activate(self, item: Any) -> None:
        action = getattr(item, "action", None)
        self.activated.append(action)
        self._stage(f"menu acionado: {self.screen}/{action}")
        handler = {
            "play_offline": self._open_track_menu,
            "play_online": self._open_online_menu,
            "tutorial": lambda: self._open_tutorial(False),
            "tutorial_detalhado": lambda: self._open_tutorial(True),
            "settings": self._open_settings,
            "quit": self._quit,
            "track": lambda: self._choose_track(item),
            "vehicle": lambda: self._choose_vehicle(item),
            "difficulty": lambda: self._choose_difficulty(item),
            "create_room": self._create_room,
            "join_room": self._join_room_prompt,
            "lobby_ready": self._lobby_ready,
            "lobby_start": self._lobby_start,
            "lobby_status": self._lobby_status,
            "lobby_leave": self._leave_online,
            "online_rematch": self._lobby_ready,
            "back": self._back,
            "resume": self._resume_race,
            "restart": self._restart_race,
            "back_to_menu": self._leave_race,
        }.get(action)
        if handler is not None:
            handler()
        else:
            self._speak("Opção desconhecida. Você continua no menu.")
            self.controller.announce(interrupt=False)

    def _quit(self) -> None:
        self._speak("Saindo do Eternal Cart.")
        self._stage("menu acionado: sair")
        if self.audio is not None:
            try:
                self.audio.shutdown()
            except Exception:
                pass
        self.running = False

    # -- offline: pista -> veiculo -> dificuldade -> corrida ------------

    def _load_tracks(self) -> list:
        if not self.tracks:
            from kart_acessivel.track import get_tracks

            self.tracks = get_tracks()
        return self.tracks

    def _open_track_menu(self) -> None:
        try:
            tracks = self._load_tracks()
            from kart_acessivel.menus import track_menu

            menu = track_menu(tracks)
            menu.index = max(0, min(self.selected_track, len(tracks) - 1))
            self._push_menu(menu, "track")
        except Exception as exc:
            self._stage(f"pistas falharam: {type(exc).__name__}: {exc}")
            self._speak("Não consegui carregar as pistas. "
                        "Você continua no menu principal.")
            self.controller.announce(interrupt=False)

    def _choose_track(self, item: Any) -> None:
        self.selected_track = int(getattr(item, "value", 0) or 0)
        self.settings.track_index = self.selected_track
        self.settings.save()
        self._open_vehicle_menu()

    def _open_vehicle_menu(self) -> None:
        """Etapa 5D: menu de veiculo entre pista e dificuldade.

        Abre focado no veiculo salvo. Adaptacao Android declarada
        (desktop: focar anuncia nome, preview do motor e ficha
        completa na primeira vez, I repete a ficha): aqui deslizar
        anuncia nome + resumo (tagline) + se e o salvo, com preview
        curto do motor por baixo da fala; deslizar para cima ouve a
        ficha completa; toque duplo escolhe, salva e vai para a
        dificuldade; arrastar para baixo volta uma tela (pista).
        """
        try:
            from kart_acessivel.menus import vehicle_menu

            menu = vehicle_menu()
        except Exception:
            menu = _SimpleMenu("Escolha o veículo", [
                _Item(vehicle_label(vid), "vehicle", value=vid,
                      description=vehicle_tagline(vid))
                for vid in ("carro", "moto")])
        saved = vehicle_id(getattr(self.settings, "vehicle", "carro"))
        self.selected_vehicle = saved
        for index, entry in enumerate(menu.items):
            if vehicle_id(getattr(entry, "value", None)) == saved:
                menu.index = index
        # Empilha sem o anuncio generico (que leria a ficha inteira
        # do item desktop): o anuncio Android e nome+resumo+salvo.
        self._menu_stack.append((self.menu, self.screen))
        self.menu = menu
        self.screen = "vehicle"
        self.controller = GestureMenuController(menu, speak=self._speak)
        self._stage(f"menu de veiculo aberto focado no salvo: {saved}")
        self._announce_vehicle(first=True)

    def _announce_vehicle(self, first: bool = False) -> None:
        item = self.menu.current
        vid = vehicle_id(getattr(item, "value", None))
        saved = vehicle_id(getattr(self.settings, "vehicle", "carro"))
        # Preview do motor: banda media (carro) ou alta/aguda (moto),
        # os loops reais pre-carregados; curto, por baixo da fala --
        # sem sequenciamento nome->motor->ficha do desktop, limite
        # declarado da adaptacao.
        self._play("engine_high" if vid == "moto" else "engine_mid",
                   category="race", volume=0.45)
        index = getattr(self.menu, "index", 0)
        total = len(getattr(self.menu, "items", []) or [1])
        text = (f"Escolha o veículo. Item {index + 1} de {total}: "
                f"{vehicle_label(vid)}. {vehicle_tagline(vid)}. ")
        if vid == saved:
            text += "Este é o veículo salvo. "
        if first:
            text += ("Deslize para trocar, toque duas vezes para "
                     "escolher e salvar, deslize para cima para "
                     "ouvir a ficha completa, arraste para baixo "
                     "para voltar à pista.")
        else:
            text += ("Deslize para cima para ouvir a ficha "
                     "completa; toque duas vezes para escolher.")
        self._speak(text)

    def _vehicle_gesture(self, gesture: Gesture) -> None:
        if gesture is Gesture.SWIPE_RIGHT:
            self.menu.move(1)
            self._announce_vehicle()
        elif gesture is Gesture.SWIPE_LEFT:
            self.menu.move(-1)
            self._announce_vehicle()
        elif gesture is Gesture.SWIPE_UP:
            # Equivalente Android da tecla I do desktop: ficha
            # completa falavel do veiculo focado (vehicles.py).
            item = self.menu.current
            vid = vehicle_id(getattr(item, "value", None))
            self._play("menu_select")
            self._stage(f"ficha do veiculo ouvida: {vid}")
            self._speak(vehicle_ficha_text(vid) + " Toque duas vezes "
                        "para escolher este veículo, ou deslize "
                        "para trocar.")
        elif gesture is Gesture.DOUBLE_TAP:
            self._play("menu_select")
            self._choose_vehicle(self.menu.current)
        elif gesture is Gesture.SWIPE_DOWN:
            self._play("menu_back")
            self._back()

    def _choose_vehicle(self, item: Any) -> None:
        self.selected_vehicle = vehicle_id(getattr(item, "value", None))
        self.settings.vehicle = self.selected_vehicle
        self.settings.save()
        self.activated.append("vehicle")
        self._stage(f"veiculo escolhido e salvo: "
                    f"{self.selected_vehicle}")
        self._open_difficulty_menu()

    def _open_difficulty_menu(self) -> None:
        from kart_acessivel.menus import difficulty_menu

        menu = difficulty_menu()
        for index, entry in enumerate(menu.items):
            if entry.value == self.selected_difficulty:
                menu.index = index
        self._push_menu(menu, "difficulty")

    def _choose_difficulty(self, item: Any) -> None:
        self.selected_difficulty = str(getattr(item, "value", "normal"))
        self.settings.difficulty = self.selected_difficulty
        self.settings.save()
        self._start_race()

    def _start_race(self) -> None:
        from kart_acessivel.race import Race

        tracks = self._load_tracks()
        track = tracks[max(0, min(self.selected_track, len(tracks) - 1))]
        # 7 oponentes, como o desktop (game.py: Race(..., 7));
        # o nucleo ja tem 7 faixas laterais e nomes para isso.
        # Etapa 5D: veiculo do jogador entra na fisica do nucleo
        # (velocidade, desvio, freio, re, fora da pista, colisao,
        # turbo/drift/vacuo da ficha) e o pelotao vem misto do
        # nucleo: 3 motos em 7 oponentes, com parametros de IA da
        # ficha de cada um.
        self.selected_vehicle = vehicle_id(
            getattr(self.settings, "vehicle", self.selected_vehicle))
        self.race = Race(track, difficulty=self.selected_difficulty,
                         laps=self.settings.laps, num_opponents=7,
                         vehicle=self.selected_vehicle)
        self.screen = "race"
        self.paused = False
        self._menu_stack.clear()
        self._tilt_calibrated = False
        self._curve_active = False
        self._last_offroad = False
        self.race_controller = RaceController(RaceControlConfig(
            tilt_max_degrees=self.settings.tilt_max_degrees,
            tilt_deadzone_degrees=self.settings.tilt_deadzone_degrees))
        self._pending_sensor = self.sensor is not None
        self._music("race")
        self._online = False
        self._sensor_ok = False
        self._sensor_wait_since = None
        self._sensor_fallback_announced = False
        self._sensor_first_roll_logged = False
        self._last_countdown_spoken = None
        self._reset_race_logic()
        total = getattr(self.race, "total_distance", 0)
        self._stage(
            f"corrida iniciada: pista {track.name} "
            f"({getattr(track, 'lap_length', '?')} m/volta, "
            f"{len(getattr(track, 'segments', []))} trechos), "
            f"dificuldade {self.selected_difficulty}, "
            f"veiculo {self.selected_vehicle}, "
            f"voltas {self.settings.laps}, total {total:.0f} m, "
            f"{len(self.race.opponents)} oponentes: "
            + ", ".join(
                f"{k.name} ({vehicle_id(getattr(k, 'vehicle', None))})"
                for k in self.race.opponents))
        best = self.settings.best_time(
            track.name, self.selected_difficulty, self.settings.laps)
        motos = sum(1 for k in self.race.opponents
                    if vehicle_id(getattr(k, "vehicle", None)) == "moto")
        self._speak(
            f"Corrida em {track.name}, de "
            f"{vehicle_label(self.selected_vehicle)}, "
            f"{self.settings.laps} "
            f"{'volta' if self.settings.laps == 1 else 'voltas'}, "
            f"dificuldade {self.selected_difficulty}, contra "
            f"{len(self.race.opponents)} oponentes, {motos} de moto "
            f"e {len(self.race.opponents) - motos} de carro. "
            + (f"Seu melhor tempo aqui: {format_time(best)}. "
               if best else "")
            + "Prepare-se para a contagem.")
        if not self.settings.first_race_done or not self._announced_controls:
            self._speak(RACE_CONTROLS_SPEECH, interrupt=False)
            self._announced_controls = True
            self.settings.first_race_done = True
            self.settings.save()

    def _reset_race_logic(self) -> None:
        # Estado de cues/fala da corrida anterior não vaza para a
        # nova (mesma regra do reset de áudio do desktop).
        self._cues.reset()
        self._event_speech_last = {}
        self._items_announced = set()
        self._last_position_seen = None
        self._last_position_spoken = None
        self._last_position_spoken_at = -1e9
        self._result_lines = []

    def _restart_race(self) -> None:
        self._play("menu_select")
        self._start_race()

    def _resume_race(self) -> None:
        self.screen = "race"
        self.paused = False
        self._music("race")
        self._speak("Corrida retomada.")

    def _leave_race(self) -> None:
        self.race = None
        self.paused = False
        if self.audio is not None:
            self.audio.stop_engine()
            self.audio.stop_beep()
        if self.sensor is not None:
            try:
                self.sensor.disable()
            except Exception:
                pass
        self._menu_stack.clear()
        self._set_menu(build_main_menu(), "main")
        self._music("menu")
        self._stage("corrida abandonada; menu principal")

    # -- tutorial ------------------------------------------------------------

    def _open_tutorial(self, detailed: bool) -> None:
        try:
            from kart_acessivel.menus import (TUTORIAL_DETAIL_PAGES,
                                              TUTORIAL_PAGES)

            pages = TUTORIAL_DETAIL_PAGES if detailed else TUTORIAL_PAGES
        except Exception:
            pages = [RACE_CONTROLS_SPEECH]
        # Tutorial Android: páginas do núcleo com os comandos de
        # teclado trocados pelos gestos/inclinação, sem apagar o
        # conteúdo do jogo (sons, itens, modos).
        self.tutorial_pages = adapt_tutorial_pages(list(pages))
        self.tutorial_index = 0
        self.tutorial_title = ("Tutorial detalhado" if detailed
                               else "Tutorial")
        self._menu_stack.append((self.menu, self.screen))
        self.screen = "tutorial"
        self._stage(f"tutorial aberto: {self.tutorial_title}, "
                    f"{len(self.tutorial_pages)} páginas")
        self._announce_tutorial_page(first=True)

    def _announce_tutorial_page(self, first: bool = False) -> None:
        page = self.tutorial_pages[self.tutorial_index]
        intro = ""
        if first:
            intro = ("Deslize para a direita para a próxima página, "
                     "para a esquerda para voltar e arraste para "
                     "baixo para sair do tutorial. ")
        self._speak(
            f"{self.tutorial_title}, página {self.tutorial_index + 1} "
            f"de {len(self.tutorial_pages)}. {intro}{page}")

    def _tutorial_gesture(self, gesture: Gesture) -> None:
        if gesture in (Gesture.SWIPE_RIGHT, Gesture.DOUBLE_TAP):
            if self.tutorial_index < len(self.tutorial_pages) - 1:
                self.tutorial_index += 1
                self._play("menu_move")
                self._announce_tutorial_page()
            else:
                self._play("menu_back")
                self._speak("Fim do tutorial. Voltando ao menu.")
                self._pop_menu()
        elif gesture is Gesture.SWIPE_LEFT:
            if self.tutorial_index > 0:
                self.tutorial_index -= 1
                self._play("menu_move")
            self._announce_tutorial_page()
        elif gesture is Gesture.SWIPE_DOWN:
            self._play("menu_back")
            self._pop_menu()
        elif gesture is Gesture.SWIPE_UP:
            self._announce_tutorial_page()

    # -- configurações ---------------------------------------------------------

    def _settings_items(self) -> list:
        s = self.settings
        pct = lambda v: f"{round(v * 100)} por cento"  # noqa: E731
        adjust = ("Toque duas vezes para aumentar ou avançar, "
                  "deslize para cima para diminuir ou voltar.")
        return [
            _Item(f"Acessibilidade: "
                  f"{'ativada' if s.accessibility_enabled else 'desativada'}",
                  "settings_accessibility",
                  description="Toque duas vezes para ligar ou desligar "
                              "os anúncios da corrida. Os menus "
                              "continuam falados sempre, para você "
                              "voltar aqui e religar."),
            _Item(f"Volume da fala: {pct(s.voice_volume)}",
                  "settings_voice_volume", description=adjust),
            _Item(f"Volume dos efeitos: {pct(s.fx_volume)}",
                  "settings_fx_volume", description=adjust),
            _Item(f"Volume da orientação: {pct(s.guidance_volume)}",
                  "settings_guidance_volume",
                  description="Beep direcional, correção de curva e alertas. "
                              + adjust),
            _Item(f"Volume da música: {pct(s.music_volume)}",
                  "settings_music_volume", description=adjust),
            _Item(f"Volume da corrida: {pct(s.race_volume)}",
                  "settings_race_volume",
                  description="Motor, beeps de curva e sons da "
                              "corrida. " + adjust),
            _Item(f"Velocidade da fala: {s.speech_rate}",
                  "settings_speech_rate", description=adjust),
            _Item(f"Número de voltas: {s.laps}", "settings_laps",
                  description=adjust),
            _Item(f"Dificuldade: {s.difficulty}", "settings_difficulty",
                  description=adjust),
            _Item(f"Veículo: {vehicle_label(getattr(s, 'vehicle', 'carro'))}",
                  "settings_vehicle",
                  description="Toque duas vezes ou deslize para cima "
                              "para alternar entre carro e moto; a "
                              "escolha fica salva e abre focada no "
                              "menu de veículo. Carro é estável e "
                              "resistente; moto é mais rápida e "
                              "ágil, mas frágil em colisão, óleo e "
                              "fora da pista."),
            _Item(f"Sensibilidade da inclinação: "
                  f"{int(s.tilt_max_degrees)} graus",
                  "settings_tilt_max",
                  description="Graus de inclinação para virar tudo. "
                              "Menor é mais sensível. " + adjust),
            _Item(f"Zona morta da inclinação: "
                  f"{int(s.tilt_deadzone_degrees)} graus",
                  "settings_tilt_deadzone", description=adjust),
            _Item(f"Nome do jogador: {s.player_name}",
                  "settings_player_name",
                  description="Toque duas vezes para editar por letras."),
            _Item(f"Endereço do servidor: {s.server_address}",
                  "settings_server_address",
                  description="Toque duas vezes para editar por letras."),
            _Item(f"Porta do servidor: {s.server_port}",
                  "settings_server_port", description=adjust),
            _Item(f"Escala da interface: {int(round(s.ui_scale * 100))}%",
                  "settings_ui_scale",
                  description="Tamanho dos menus e do HUD: 100, "
                              "115 ou 130 por cento. " + adjust),
            _Item(f"Fonte grande: {'ligada' if s.large_font else 'desligada'}",
                  "settings_large_font",
                  description="Aumenta todas as fontes do jogo. "
                              "Toque duas vezes para ligar ou desligar."),
            _Item(f"Alto contraste: "
                  f"{'ligado' if s.high_contrast else 'desligado'}",
                  "settings_high_contrast",
                  description="Fundo escurecido e texto bem forte. "
                              "Toque duas vezes para ligar ou desligar."),
            _Item(f"Reduzir movimento: "
                  f"{'ligado' if s.reduce_motion else 'desligado'}",
                  "settings_reduce_motion",
                  description="Para animações dos menus e avisos. "
                              "Toque duas vezes para ligar ou desligar."),
            _Item("Voltar", "settings_back",
                  description="Volta ao menu principal salvando."),
        ]

    def _open_settings(self) -> None:
        menu = _SimpleMenu("Configurações", self._settings_items())
        self._push_menu(menu, "settings")
        self._stage("configurações abertas")

    def _refresh_settings_menu(self, announce: bool = True) -> None:
        index = self.menu.index
        self.menu = _SimpleMenu("Configurações", self._settings_items())
        self.menu.index = max(0, min(index, len(self.menu.items) - 1))
        self.controller = GestureMenuController(
            self.menu, speak=self._speak)
        if announce:
            self.controller.announce(interrupt=True)

    def _settings_gesture(self, gesture: Gesture) -> None:
        if gesture is Gesture.SWIPE_RIGHT:
            self.menu.move(1)
            self._play("menu_move")
            self.controller.announce()
        elif gesture is Gesture.SWIPE_LEFT:
            self.menu.move(-1)
            self._play("menu_move")
            self.controller.announce()
        elif gesture is Gesture.DOUBLE_TAP:
            self._adjust_setting(+1)
        elif gesture is Gesture.SWIPE_UP:
            self._adjust_setting(-1)
        elif gesture is Gesture.SWIPE_DOWN:
            self._play("menu_back")
            self.settings.save()
            self._stage("configurações salvas; voltando")
            self._pop_menu()

    def _adjust_setting(self, direction: int) -> None:
        item = self.menu.current
        action = getattr(item, "action", "")
        s = self.settings
        # Deslize para cima (direction=-1) so diminui/volta: nunca
        # alterna liga/desliga, nunca abre editor de letras e nunca
        # volta de tela (defeito 29/12: cima em Acessibilidade
        # desligava a voz e em Nome/Servidor abria o editor, embora
        # a descricao diga "toque duas vezes"). Reanuncia o item
        # para o jogador ouvir o caminho certo.
        if direction < 0 and action in (
                "settings_accessibility", "settings_large_font",
                "settings_high_contrast", "settings_reduce_motion",
                "settings_player_name", "settings_server_address",
                "settings_back"):
            self._play("menu_move")
            self.controller.announce()
            return
        self._play("menu_select")
        volumes = {
            "settings_voice_volume": "voice_volume",
            "settings_fx_volume": "fx_volume",
            "settings_guidance_volume": "guidance_volume",
            "settings_music_volume": "music_volume",
            "settings_race_volume": "race_volume",
        }
        if action in volumes:
            value = s.adjust_volume(volumes[action], 0.1 * direction)
            if self.audio is not None:
                self.audio.apply_volumes()
            if action == "settings_voice_volume":
                self._apply_speech_settings()
            if action == "settings_fx_volume":
                self._play("menu_move")
            self._stage(f"configuração {action}: {round(value * 100)}%")
            self._refresh_settings_menu()
            return
        if action == "settings_accessibility":
            s.accessibility_enabled = not bool(s.accessibility_enabled)
            s.save()
            if s.accessibility_enabled:
                self._speak("Acessibilidade ativada.", force=True)
            else:
                # Confirmacao falada ANTES de qualquer silencio e
                # caminho de volta nomeado: os menus continuam
                # falados, entao religar e so toque duplo aqui.
                self._speak(
                    "Acessibilidade desativada. Os anuncios da "
                    "corrida ficam desligados, mas os menus "
                    "continuam falados: para religar, volte a este "
                    "item, o primeiro das Configurações, e toque "
                    "duas vezes.", force=True)
            self._refresh_settings_menu(announce=True)
            return
        if action == "settings_speech_rate":
            s.speech_rate = max(80, min(400, s.speech_rate + 20 * direction))
        elif action == "settings_laps":
            s.laps = max(1, min(10, s.laps + direction))
        elif action == "settings_difficulty":
            order = ["facil", "normal", "dificil"]
            idx = order.index(s.difficulty) if s.difficulty in order else 1
            s.difficulty = order[(idx + direction) % len(order)]
            self.selected_difficulty = s.difficulty
        elif action == "settings_vehicle":
            # Alterna carro/moto e salva; vale para offline e online.
            s.vehicle = ("moto" if vehicle_id(
                getattr(s, "vehicle", "carro")) == "carro" else "carro")
            self.selected_vehicle = s.vehicle
            self._stage(f"configuração veículo: {s.vehicle}")
        elif action == "settings_tilt_max":
            s.tilt_max_degrees = max(
                12.0, min(45.0, s.tilt_max_degrees + 2 * direction))
        elif action == "settings_tilt_deadzone":
            s.tilt_deadzone_degrees = max(
                0.0, min(15.0, s.tilt_deadzone_degrees + direction))
        elif action == "settings_server_port":
            s.server_port = max(1, min(65535, s.server_port + direction))
        elif action == "settings_ui_scale":
            options = [1.0, 1.15, 1.3]
            idx = options.index(s.ui_scale) if s.ui_scale in options else 0
            s.ui_scale = options[(idx + direction) % len(options)]
        elif action in ("settings_large_font",
                        "settings_high_contrast",
                        "settings_reduce_motion"):
            field = action.replace("settings_", "")
            setattr(s, field, not bool(getattr(s, field)))
        elif action == "settings_player_name":
            self._open_text_entry("Nome do jogador", s.player_name,
                                  self._save_player_name)
            return
        elif action == "settings_server_address":
            self._open_text_entry("Endereço do servidor", s.server_address,
                                  self._save_server_address,
                                  charset="abcdefghijklmnopqrstuvwxyz"
                                          "0123456789.-")
            return
        elif action == "settings_back":
            s.save()
            self._pop_menu()
            return
        else:
            return
        s.validate()
        s.save()
        self._apply_speech_settings()
        self._stage(f"configuração ajustada: {action}")
        self._refresh_settings_menu()

    def _save_player_name(self, text: str) -> None:
        self.settings.player_name = text or "Jogador"
        self.settings.save()
        self.screen = "settings"
        self._refresh_settings_menu()

    def _save_server_address(self, text: str) -> None:
        self.settings.server_address = text or "127.0.0.1"
        self.settings.save()
        self.screen = "settings"
        self._refresh_settings_menu()

    # -- entrada de texto por letras -----------------------------------------

    def _open_text_entry(self, title: str, initial: str, on_done,
                         charset: Optional[str] = None) -> None:
        chars = charset or "abcdefghijklmnopqrstuvwxyz0123456789 "
        items = [_Item(ch if ch != " " else "espaço", "char", value=ch)
                 for ch in chars]
        items += [
            _Item("Apagar última letra", "backspace"),
            _Item("Confirmar", "confirm"),
            _Item("Cancelar", "cancel"),
        ]
        self._text_entry = {"title": title, "text": initial or "",
                            "on_done": on_done, "return_screen": self.screen}
        self._menu_stack.append((self.menu, self.screen))
        self._set_menu(_SimpleMenu(
            f"{title}. Texto atual: {initial or 'vazio'}", items),
            "text_entry")
        self._speak("Deslize para escolher a letra, toque duas vezes "
                    "para acrescentar. No fim da lista ficam apagar, "
                    "confirmar e cancelar.", interrupt=False)

    def _text_entry_gesture(self, gesture: Gesture) -> None:
        if gesture is Gesture.SWIPE_RIGHT:
            self.menu.move(1)
            self._play("menu_move")
            self.controller.announce()
        elif gesture is Gesture.SWIPE_LEFT:
            self.menu.move(-1)
            self._play("menu_move")
            self.controller.announce()
        elif gesture is Gesture.SWIPE_DOWN:
            self._play("menu_back")
            self._text_entry = None
            self._pop_menu()
        elif gesture is Gesture.DOUBLE_TAP:
            item = self.menu.current
            entry = self._text_entry or {}
            if item.action == "char":
                entry["text"] = entry.get("text", "") + str(item.value)
                self._play("menu_select")
                self._speak(f"Texto: {entry['text']}")
            elif item.action == "backspace":
                entry["text"] = entry.get("text", "")[:-1]
                self._play("menu_back")
                self._speak(f"Texto: {entry['text'] or 'vazio'}")
            elif item.action == "confirm":
                on_done = entry.get("on_done")
                text = entry.get("text", "")
                self._text_entry = None
                self._menu_stack.pop() if self._menu_stack else None
                if on_done is not None:
                    on_done(text)
            elif item.action == "cancel":
                self._text_entry = None
                self._pop_menu()

    # -- online ----------------------------------------------------------------

    def _online_menu(self):
        try:
            from kart_acessivel.menus import online_menu

            return online_menu()
        except Exception:
            return _SimpleMenu("Jogar online", [
                _Item("Criar sala", "create_room"),
                _Item("Entrar em sala", "join_room"),
                _Item("Voltar", "back"),
            ])

    def _open_online_menu(self) -> None:
        self._push_menu(self._online_menu(), "online")

    def _restore_online_menu(self) -> None:
        # Confirmar no editor de letras consome a entrada do menu
        # online da pilha; so trocar ``screen`` deixava o menu das
        # letras no lugar (defeito 29/12: dizia "voltando ao menu
        # online" e deslizar andava nas letras). Restaura o menu
        # online de verdade, sem empilhar de novo: a pilha ja tem
        # o menu principal embaixo.
        self._set_menu(self._online_menu(), "online", announce=False)

    def _server_unconfigured(self) -> bool:
        address = (self.settings.server_address or "").strip()
        return address in ("", "127.0.0.1", "localhost")

    def _online_unavailable(self) -> None:
        self._play("error", category="fx")
        self._stage("online: servidor não configurado "
                    f"({self.settings.server_address}:"
                    f"{self.settings.server_port})")
        self._speak(
            "O modo online precisa de um servidor rodando e "
            "configurado. O endereço atual é "
            f"{self.settings.server_address}, porta "
            f"{self.settings.server_port}, que é o próprio celular, "
            "e nenhum servidor está rodando aqui. Configure o "
            "endereço do servidor nas Configurações e tente de novo. "
            "Voltando ao menu online.")
        self.controller.announce(interrupt=False)

    def _connect_net(self):
        from kart_acessivel.net_client import NetClient

        client = NetClient()
        client.connect(self.settings.server_address,
                       self.settings.server_port, timeout=6.0)
        return client

    def _enter_lobby(self, code=None) -> None:
        self._online = True
        self._online_ready = False
        self._online_code = code
        self._menu_stack.clear()
        self._set_menu(_SimpleMenu("Sala online", [
            _Item("Estou pronto", "lobby_ready",
                  description="Marca pronto para a corrida."),
            _Item("Comecar corrida (anfitriao)", "lobby_start",
                  description="So o anfitriao comeca, com todos prontos."),
            _Item("Ouvir quem esta na sala", "lobby_status"),
            _Item("Sair da sala", "lobby_leave"),
        ]), "lobby", announce=False)
        self._music("menu")

    def _lobby_status(self) -> None:
        net = self._net
        room = getattr(net, "room", None) or {}
        players = room.get("players") or []
        names = []
        for pl in players:
            if isinstance(pl, dict):
                marks = []
                if pl.get("is_host"):
                    marks.append("anfitriao")
                if str(pl.get("id")) == str(getattr(net, "player_id", "")):
                    marks.append("voce")
                if pl.get("vehicle"):
                    marks.append(vehicle_id(pl.get("vehicle")))
                marks.append("pronto" if pl.get("ready") or pl.get("is_host")
                             else "nao pronto")
                names.append(f"{pl.get('name', '?')} ({', '.join(marks)})")
        code = getattr(net, "room_code", None) or self._online_code
        track_name = ""
        idx = getattr(net, "room_track_index", None)
        if idx is not None:
            tracks = self._load_tracks()
            track_name = tracks[max(0, min(idx, len(tracks) - 1))].name
        self._speak(
            f"Sala {', '.join(str(code).upper()) if code else 'aguardando codigo'}. "
            + (f"Pista {track_name}. " if track_name else "")
            + (f"{len(names)} jogadores: " + "; ".join(names) + ". "
               if names else "Ainda nao sei quem entrou. ")
            + ("Voce e o anfitriao: comece quando todos estiverem prontos."
               if getattr(net, "is_host", False)
               else "Marque pronto e aguarde o anfitriao comecar."))

    def _lobby_ready(self) -> None:
        if self._net is None:
            return
        try:
            self._online_ready = not self._online_ready
            self._net.send_ready(self._online_ready)
            self._speak("Pronto marcado. Aguardando o anfitriao comecar."
                        if self._online_ready else "Pronto desmarcado.")
            if self.screen == "results":
                self._enter_lobby(self._online_code)
        except Exception as exc:
            self._stage(f"online pronto falhou: {type(exc).__name__}: {exc}")
            self._speak("Nao consegui marcar pronto. Confira a conexao.")

    def _lobby_start(self) -> None:
        if self._net is None:
            return
        if not getattr(self._net, "is_host", False):
            self._speak("So o anfitriao pode comecar a corrida. "
                        "Marque pronto e aguarde.")
            return
        try:
            self._net.send_start()
            self._speak("Comecando a corrida para todos!")
            self._stage("online: anfitriao pediu inicio")
        except Exception as exc:
            self._stage(f"online inicio falhou: {type(exc).__name__}: {exc}")
            self._speak("Nao consegui comecar a corrida online.")

    def _leave_online(self) -> None:
        net, self._net = self._net, None
        self._online = False
        self.race = None
        if net is not None:
            for method in ("leave", "close"):
                try:
                    getattr(net, method)()
                except Exception:
                    pass
        if self.sensor is not None:
            try:
                self.sensor.disable()
            except Exception:
                pass
        self._menu_stack.clear()
        self._set_menu(build_main_menu(), "main")
        self._music("menu")
        self._stage("online: saiu da sala")

    def _create_room(self) -> None:
        if self._server_unconfigured():
            self._online_unavailable()
            return
        self._speak("Conectando ao servidor para criar a sala.")
        try:
            self._net = self._connect_net()
            self._net.create_room(
                self.settings.player_name,
                track_index=self.selected_track,
                difficulty=self.selected_difficulty,
                laps=self.settings.laps,
                vehicle=vehicle_id(
                    getattr(self.settings, "vehicle", "carro")))
            self._stage("online: sala pedida, aguardando servidor")
            self._enter_lobby()
            self._speak("Criando a sala, aguardando o servidor confirmar "
                        "e mandar o codigo de 4 letras.", interrupt=False)
        except Exception as exc:
            self._stage(f"online criar sala falhou: "
                        f"{type(exc).__name__}: {exc}")
            self._play("error")
            self._speak("Não consegui criar a sala. O servidor não "
                        "respondeu no endereço configurado. Confira "
                        "endereço e porta nas Configurações.")
            self.controller.announce(interrupt=False)

    def _join_room_prompt(self) -> None:
        if self._server_unconfigured():
            self._online_unavailable()
            return
        self._open_text_entry("Código da sala, 4 letras", "",
                              self._join_room,
                              charset="abcdefghijklmnopqrstuvwxyz")

    def _join_room(self, code: str) -> None:
        code = (code or "").strip().upper()
        if len(code) != 4:
            self._restore_online_menu()
            self._play("error")
            self._speak("O código da sala tem 4 letras. "
                        "Voltando ao menu online.")
            self.controller.announce(interrupt=False)
            return
        self._speak(f"Conectando ao servidor para entrar na sala {code}.")
        try:
            self._net = self._connect_net()
            self._net.join_room(
                code, self.settings.player_name,
                vehicle=vehicle_id(
                    getattr(self.settings, "vehicle", "carro")))
            self._stage(f"online: entrada pedida na sala {code}")
            self._enter_lobby(code)
            self._speak(f"Entrando na sala {', '.join(code)}, "
                        "aguardando o servidor confirmar.",
                        interrupt=False)
        except Exception as exc:
            self._stage(f"online entrar falhou: "
                        f"{type(exc).__name__}: {exc}")
            self._play("error")
            self._restore_online_menu()
            self._speak("Não consegui entrar na sala. Confira o "
                        "código e se o servidor está rodando.")
            self.controller.announce(interrupt=False)

    # -- online: mensagens, snapshot, corrida -------------------------

    def _poll_online(self) -> None:
        net = self._net
        if net is None:
            return
        try:
            messages = net.poll()
        except Exception as exc:
            self._stage(f"online poll falhou: {type(exc).__name__}")
            return
        for message in messages or []:
            if not isinstance(message, dict):
                continue
            kind = message.get("type")
            if kind in ("room_created", "joined"):
                code = getattr(net, "room_code", None) or message.get("code")
                self._online_code = code
                spelled = ", ".join(str(code).upper()) if code else ""
                self._stage(f"online: sala confirmada {code}, "
                            f"anfitriao={getattr(net, 'is_host', False)}")
                self._play("item_box", category="fx")
                self._speak(
                    ("Sala criada! O codigo e: " + spelled + ". Repito: "
                     + spelled + ". " if kind == "room_created"
                     else f"Voce entrou na sala {spelled}. ")
                    + ("Voce e o anfitriao. Passe o codigo aos amigos e "
                       "comece quando todos estiverem prontos."
                       if getattr(net, "is_host", False)
                       else "Marque pronto e aguarde o anfitriao comecar."))
                if self.screen != "race":
                    self._lobby_status()
            elif kind == "room_update":
                if self.screen == "lobby":
                    self._stage("online: sala atualizada")
            elif kind == "race_started":
                self._start_online_race(message.get("snapshot"))
            elif kind == "state":
                if self.screen == "race" and self._online:
                    self._apply_online_snapshot(message.get("snapshot"))
                    for event in message.get("events") or []:
                        if isinstance(event, (list, tuple)) and len(event) >= 1:
                            data = event[1] if len(event) > 1 and isinstance(event[1], dict) else {}
                            self._race_event(str(event[0]), data)
            elif kind == "race_finished":
                self._finish_online_race(message.get("results"))
            elif kind == "error":
                text = str(message.get("message") or "erro do servidor")
                self._stage(f"online: servidor respondeu erro: {text}")
                self._play("error")
                self._speak(f"O servidor respondeu: {text}")
            elif kind == "disconnected":
                self._stage("online: conexao caiu")
                self._speak("A conexao com o servidor caiu. "
                            "Voltando ao menu principal.")
                self._leave_online()

    def _start_online_race(self, snapshot) -> None:
        net = self._net
        idx = getattr(net, "room_track_index", None)
        if idx is None:
            idx = self.selected_track
        tracks = self._load_tracks()
        track = tracks[max(0, min(int(idx), len(tracks) - 1))]
        laps = getattr(net, "room_laps", None) or self.settings.laps
        difficulty = getattr(net, "room_difficulty", None) or self.selected_difficulty
        self.race = _OnlineRaceView(track, laps=int(laps),
                                    difficulty=str(difficulty))
        self.screen = "race"
        self.paused = False
        self._online = True
        self._online_leave_armed = False
        self._tilt_calibrated = False
        self._sensor_ok = False
        self._sensor_wait_since = None
        self._sensor_fallback_announced = False
        self._sensor_first_roll_logged = False
        self._last_countdown_spoken = None
        self._reset_race_logic()
        self.race_controller = RaceController(RaceControlConfig(
            tilt_max_degrees=self.settings.tilt_max_degrees,
            tilt_deadzone_degrees=self.settings.tilt_deadzone_degrees))
        self._pending_sensor = self.sensor is not None
        self._apply_online_snapshot(snapshot)
        self._music("race")
        online_vehicle = vehicle_id(
            getattr(self.race.player, "vehicle", None)
            or getattr(self.settings, "vehicle", "carro"))
        self._stage(f"online: corrida iniciada pista {track.name}, "
                    f"dificuldade {difficulty}, voltas {laps}, "
                    f"veiculo {online_vehicle}")
        self._speak(f"Corrida online em {track.name}, de "
                    f"{vehicle_label(online_vehicle)}, dificuldade "
                    f"{difficulty}. Prepare-se para a contagem.")

    def _apply_online_snapshot(self, snapshot) -> None:
        if isinstance(snapshot, dict) and isinstance(self.race, _OnlineRaceView):
            self.race.apply(snapshot, getattr(self._net, "player_id", None))
            if self.race.state == "countdown":
                count = int(math.ceil(self.race.countdown or 0))
                if count > 0 and count != self._last_countdown_spoken:
                    self._last_countdown_spoken = count
                    self._play("countdown", category="race")
                    self._speak(str(count))
            elif self.race.state == "racing" and self._last_countdown_spoken:
                self._last_countdown_spoken = None
                self._play("go", category="race")
                self._speak("Vai!")


    def _finish_online_race(self, results) -> None:
        if self.audio is not None:
            self.audio.stop_engine()
            self.audio.stop_beep()
        self._play("finish", category="fx")
        self._music("results")
        entries = [entry for entry in results or []
                   if isinstance(entry, dict)]
        my_name = self.settings.player_name
        position = None
        race_time = None
        for entry in entries:
            if entry.get("name") == my_name or entry.get("is_player"):
                entry["is_player"] = True
                position = entry.get("position")
                race_time = entry.get("time")
        text, lines = results_speech(
            entries, position, max(len(entries), 1), race_time)
        self._result_lines = lines
        self._result_title = "Resultados online"
        self._stage("online: corrida terminada, resultados recebidos")
        self.screen = "results"
        self._set_menu(_SimpleMenu("Resultados online", [
            _Item("Marcar pronto para revanche", "online_rematch"),
            _Item("Sair da sala", "lobby_leave"),
            _Item("Sair do jogo", "quit"),
        ]), "results", announce=False)
        self._speak("Fim da corrida online! " + text)
        self.controller.announce(interrupt=False)

    def _race_gesture(self, gesture: Gesture) -> None:
        if gesture is Gesture.SWIPE_DOWN and not self.paused:
            if self._online:
                self._speak("Corrida online nao pode ser pausada. "
                            "Arraste para baixo de novo para sair da sala.")
                if getattr(self, "_online_leave_armed", False):
                    self._leave_online()
                self._online_leave_armed = True
                return
            self._pause_race()
            return
        if gesture in (Gesture.SWIPE_LEFT, Gesture.SWIPE_RIGHT):
            self._stage("corrida: direcao por deslize "
                        + ("esquerda" if gesture is Gesture.SWIPE_LEFT
                           else "direita"))
        # now no relogio da corrida: o prazo da direcao por deslize
        # conta daqui, nao de um zero que ja venceu no meio da prova.
        self.race_controller.handle_gesture(gesture, now=self._elapsed)
        if self.race_controller.consume_status_request():
            self._speak_status()
        if self.race_controller.consume_item_request():
            self._keyboard["item"] = True

    def _pause_race(self) -> None:
        self.paused = True
        self._play("pause", category="fx")
        if self.audio is not None:
            self.audio.stop_engine()
            self.audio.stop_beep()
            self.audio.stop_music()
        try:
            from kart_acessivel.menus import pause_menu

            menu = pause_menu()
        except Exception:
            menu = _SimpleMenu("Pausa", [
                _Item("Continuar", "resume"),
                _Item("Reiniciar", "restart"),
                _Item("Voltar ao menu", "back_to_menu"),
                _Item("Sair", "quit"),
            ])
        self._set_menu(menu, "pause")
        self._stage("corrida pausada")


    def _speak_status(self) -> None:
        if self.race is None:
            return
        self._speak(status_text(self.race))

    def update(self, dt: float) -> None:
        """Avança a corrida um passo; menus não precisam de update."""
        self._apply_speech_audio_state()
        if self.audio is not None:
            advance_duck = getattr(self.audio, "update_ducking", None)
            if callable(advance_duck):
                try:
                    advance_duck(dt)
                except Exception as exc:
                    self._stage(f"rampa de audio falhou: {type(exc).__name__}")
        self._elapsed += dt
        if self._pending_music is not None and not self._in_gesture:
            pending, self._pending_music = self._pending_music, None
            self._stage(f"antes de trocar musica adiada: {pending}")
            self._music(pending)
            self._stage(f"musica adiada processada: {pending}")
        self._poll_online()
        if self._pending_sensor and self.sensor is not None:
            self._pending_sensor = False
            self._stage("antes de ligar sensor de inclinacao")
            try:
                ok = bool(self.sensor.enable())
            except Exception as exc:
                ok = False
                self._stage(f"sensor falhou: {type(exc).__name__}: {exc}")
            if ok:
                backend = getattr(self.sensor, "backend_name", "") or "sensor"
                rotation = getattr(self.sensor, "rotation", None)
                self._stage(f"sensor de inclinacao ligado ({backend}, "
                            f"rotacao da tela {rotation})")
                # Paisagem reversa (rotacao 3) NAO inverte aqui:
                # read_roll ja converte os eixos naturais para o
                # referencial da tela, delta positivo = direita nas
                # duas paisagens. Inverter de novo dirigia ao
                # contrario; e recriar o controlador aqui apagava
                # um acelerador ja segurado durante a contagem.
                if rotation == 3:
                    self._stage("paisagem reversa: sinal ja normalizado "
                                "pelo sensor")
                self._sensor_wait_since = self._elapsed
            else:
                reason = getattr(self.sensor, "last_error", None) or "sem motivo"
                self._stage(f"sensor de inclinacao NAO ligou: {reason}")
                self._announce_sensor_fallback()
        if self.screen != "race" or self.race is None or self.paused:
            return
        race = self.race
        control = self.race_controller
        # Inclinação real do sensor, calibrada no primeiro uso.
        if self.sensor is not None:
            try:
                roll = self.sensor.read_roll()
            except Exception:
                roll = None
            if roll is not None:
                self._sensor_last_roll_at = self._elapsed
                if not self._sensor_first_roll_logged:
                    self._sensor_first_roll_logged = True
                    self._sensor_ok = True
                    self._stage(f"sensor: primeira leitura valida, "
                                f"angulo {roll:.1f} graus")
                    # Volante assumiu: direcao de arrasto da espera
                    # nao fica somada por baixo da inclinacao.
                    control.clear_fallback_steer()
                if not self._tilt_calibrated:
                    if control.calibrate(roll):
                        self._tilt_calibrated = True
                        self._stage("inclinação calibrada no neutro "
                                    f"({roll:.1f} graus)")
                else:
                    control.update_tilt(roll, dt)
            elif (self._sensor_wait_since is not None
                    and not self._sensor_ok
                    and self._elapsed - self._sensor_wait_since > 2.5):
                self._sensor_wait_since = None
                reason = getattr(self.sensor, "last_error", None) or \
                    "sem leitura valida"
                self._stage(f"sensor sem leitura valida: {reason}")
                self._announce_sensor_fallback()
            elif self._sensor_ok and self._sensor_last_roll_at is not None:
                # Sensor morreu no meio da corrida: a direcao nao
                # fica presa no ultimo giro -- volta ao centro e o
                # fallback por deslize e anunciado uma vez.
                silent = self._elapsed - self._sensor_last_roll_at
                if silent > 1.0:
                    control.steering *= max(0.0, 1.0 - dt * 4.0)
                if silent > 2.5:
                    self._sensor_ok = False
                    self._sensor_wait_since = None
                    reason = getattr(self.sensor, "last_error", None) or \
                        "sem leitura valida"
                    self._stage(f"sensor parou no meio da corrida: {reason}")
                    self._announce_sensor_fallback()
        control.update_fallback(self._elapsed, dt)
        # Direcao aplicada no log sem spam: so mudanca relevante e
        # no maximo uma linha a cada 2 s.
        if (abs(control.steering - self._steer_logged_value) >= 0.25
                and self._elapsed - self._steer_logged_at >= 2.0):
            self._steer_logged_value = control.steering
            self._steer_logged_at = self._elapsed
            self._stage(f"corrida: direcao aplicada "
                        f"{control.steering:+.2f} "
                        f"({'sensor' if self._sensor_ok else 'deslize'})")
        steer = control.steering + self._keyboard["steer"]
        steer = max(-1.0, min(1.0, steer))
        accelerate = control.accelerating or self._keyboard["accelerate"]
        brake = control.braking or self._keyboard["brake"]
        use_item = self._keyboard["item"]
        self._keyboard["item"] = False
        if use_item and race.state == "racing" \
                and not getattr(race.player, "item", None):
            self._speak_throttled(
                "no_item",
                "Sem item. Passe por uma caixa de item para pegar um.",
                4.0, interrupt=False)
            use_item = False
        if self._online:
            # Fisica no servidor (OnlineRace do nucleo): manda o
            # comando real deste instante, snapshot volta no poll.
            if self._net is not None:
                try:
                    self._net.send_input(steer, accelerate, brake,
                                         use_item,
                                         drift=control.drifting)
                except Exception:
                    pass
            self._race_audio(dt)
            return
        # Subpassos com dt REAL: se o aparelho desenha a 5 fps, a
        # corrida anda 0,2 s por frame em passos de 1/30, nao em
        # camera lenta (contagem repetida apos 18 s no log 09:47).
        remaining = max(0.0, min(0.30, dt))
        while remaining > 0:
            # 1/60: passo em que a física do núcleo é calibrada
            # (desktop usa acumulador 1/60); tempo real preservado
            # pelos subpassos, sem câmera lenta em frame lento.
            step = min(remaining, 1.0 / 60.0)
            remaining -= step
            events = race.update(step, steer=steer,
                                 accelerate=accelerate, brake=brake,
                                 use_item=use_item,
                                 drift=control.drifting)
            for code, data in events:
                self._race_event(code, data or {})
            if race.state == "finished":
                break
        self._race_audio(dt)
        if race.state == "finished":
            self._finish_race()

    def _announce_sensor_fallback(self) -> None:
        if self._sensor_fallback_announced:
            return
        self._sensor_fallback_announced = True
        self._speak("O sensor de inclinacao nao respondeu. "
                    "Dirija deslizando o dedo para a esquerda e "
                    "para a direita, ou arrastando o dedo segurado "
                    "para o lado que quer virar.")


    def _speak_throttled(self, key: str, text: str,
                         interval: float,
                         interrupt: bool = True) -> bool:
        last = self._event_speech_last.get(key, -1e9)
        if self._elapsed - last < interval:
            return False
        self._event_speech_last[key] = self._elapsed
        self._speak(text, interrupt=interrupt)
        return True

    def _play_positional(self, name: str, rel_distance: float,
                         rel_lateral: float,
                         volume: float = 1.0) -> None:
        self._ensure_audio()
        if self.audio is None:
            return
        method = getattr(self.audio, "play_positional", None)
        if callable(method):
            try:
                method(name, rel_distance, rel_lateral,
                       volume=volume)
                return
            except Exception:
                pass
        from .race_logic import positional_pan_volume

        pan, level = positional_pan_volume(
            rel_distance, rel_lateral, volume)
        self._play(name, category="race", pan=pan, volume=level)

    def _opponent_relative(self, name: Any):
        race = self.race
        if race is None or not name:
            return None
        for kart in race.opponents:
            if kart.name == name:
                return (kart.distance - race.player.distance,
                        kart.lateral - race.player.lateral)
        return None

    def _race_audio(self, dt: float) -> None:
        race = self.race
        if race is None or self.audio is None:
            return
        player = race.player
        nearby = sorted(
            race.opponents,
            key=lambda kart: abs(kart.distance - player.distance))[:3]
        opponents = [(kart.distance - player.distance,
                      kart.lateral - player.lateral,
                      vehicle_id(getattr(kart, "vehicle", None)))
                     for kart in nearby]
        player_vehicle = vehicle_id(getattr(player, "vehicle", None))
        ratio = abs(player.speed) / vehicle_max_speed(player_vehicle)
        try:
            self.audio.update_engine(
                ratio, player.lateral,
                opponent_gap=opponents[0][0] if opponents else None,
                opponent_lateral=opponents[0][1] if opponents else 0.0,
                opponents=opponents, vehicle=player_vehicle)
        except TypeError:
            self.audio.update_engine(
                ratio, player.lateral,
                opponent_gap=opponents[0][0] if opponents else None,
                opponent_lateral=opponents[0][1] if opponents else 0.0)
        # Cues contínuos do jogo original (race_logic): curva
        # correção/anúncio/pulso/fim, fora da pista, zebra, tom de
        # freio, ping da caixa, vácuo, drift, skid, ré, whoosh.
        try:
            cue = race.cue_state()
        except Exception:
            cue = {}
        control = self.race_controller
        actions = self._cues.update(
            self._elapsed, race, cue,
            drift_held=bool(getattr(control, "drifting", False)),
            brake=bool(getattr(control, "braking", False)
                       or self._keyboard["brake"]),
            accelerate=bool(getattr(control, "accelerating", False)
                            or self._keyboard["accelerate"]),
            steer=float(getattr(control, "steering", 0.0) or 0.0))
        for action in actions:
            if action[0] == "sound":
                _kind, name, pan, volume = action
                self._play(name, category="race", pan=pan,
                           volume=volume)
            elif action[0] == "beep":
                _kind, pan, urgency = action
                self.audio.curve_beep(pan, urgency=urgency)
            elif action[0] == "speak":
                _kind, text, interrupt = action
                self._speak(text, interrupt=interrupt)


    def _race_event(self, code: str, data: dict) -> None:
        """Todos os eventos do núcleo, como o cliente desktop ouve."""
        self._stage(f"corrida evento: {code}")
        race = self.race
        player = getattr(race, "player", None)
        if code == "countdown":
            self._play("countdown", category="race")
            value = data.get("value", data.get("count"))
            if value:
                # O 3 não corta o anúncio da pista (desktop idem).
                self._speak(str(int(value)),
                            interrupt=int(value) < 3)
        elif code == "go":
            self._play("go", category="race")
            self._speak("Vai!")
        elif code == "curve_warning":
            direction = data.get("direction", "direita")
            distance = finite(data.get("distance"))
            where = (f" a {int(round(distance))} metros"
                     if distance is not None else " à frente")
            self._speak(f"Curva forte para a {direction}{where}!")
        elif code == "brake_warning":
            self._play("brake_warning", category="race",
                       pan=float(data.get("pan") or 0.0),
                       volume=0.55 + 0.45 * float(
                           data.get("urgency") or 0.5))
        elif code == "collision":
            name = safe_name(data.get("name"))
            relative = self._opponent_relative(data.get("name"))
            if relative is not None:
                self._play_positional("collision", relative[0],
                                      relative[1])
            else:
                self._play("collision", category="race")
            self._speak_throttled(
                "collision", f"Colisão com {name}!", 2.5)
        elif code == "item_box":
            label = item_label(data.get("item"))
            self._play("item_box", category="fx")
            if label and label not in self._items_announced:
                self._items_announced.add(label)
                self._speak(
                    f"Você pegou: {label}! "
                    f"{ITEM_DESCRIPTIONS.get(label, '')}. "
                    "Deslize para cima para usar.")
            elif label:
                self._speak(f"{label.capitalize()}!")
            else:
                self._speak("Item!")
        elif code == "item_box_ahead":
            side = data.get("side", "centro")
            distance = finite(data.get("distance"))
            rel = (finite(data.get("lateral"), 0.0)
                   - (player.lateral if player else 0.0))
            self._play_positional("item_near", distance or 0.0,
                                  rel, volume=0.85)
            where = ("bem à frente" if side == "centro"
                     else f"à {side}")
            meters = (f", a {int(round(distance))} metros"
                      if distance is not None else "")
            self._speak_throttled(
                "item_box_ahead",
                f"Caixa de item {where}{meters}.", 5.0,
                interrupt=False)
        elif code == "item_used":
            label = item_label(data.get("item"))
            self._play(ITEM_SOUNDS.get(label, "item_used"),
                       category="fx")
            if label == "raio" and data.get("affected"):
                names = ", ".join(str(n) for n in data["affected"])
                self._speak(f"Raio! {names} ficou lento.")
            elif label == "recuperação" \
                    and data.get("mode") == "aderencia":
                self._speak("Recuperação: mini-aderência ativa.")
            elif label:
                self._speak_throttled(
                    "item_used", f"Item usado: {label}.", 1.5,
                    interrupt=False)
        elif code == "lap":
            self._play("lap", category="fx")
            lap = data.get("lap")
            if race is not None and lap is not None \
                    and lap >= race.laps:
                self._speak("Última volta!")
            elif lap is not None and race is not None:
                self._speak(f"Volta {lap} de {race.laps}.")
        elif code == "position":
            position = data.get("position")
            previous = self._last_position_seen
            self._last_position_seen = position
            if previous is not None and position is not None:
                if position < previous:
                    self._play("position_up", category="fx",
                               volume=0.8)
                elif position > previous:
                    self._play("position_down", category="fx",
                               volume=0.8)
            # Fala no máximo a cada 8 s e só quando muda (pedido do
            # Juan); status completo continua no toque duplo.
            if (position != self._last_position_spoken
                    and self._elapsed
                    - self._last_position_spoken_at >= 8.0):
                self._last_position_spoken = position
                self._last_position_spoken_at = self._elapsed
                self._speak(f"Posição {position}.",
                            interrupt=False)
        elif code == "spin":
            if data.get("cause") == "casco":
                self._play("casco_hit", category="race")
                self._speak("O casco te acertou e você rodou!")
            else:
                self._play("oil", category="race")
                self._speak("Você escorregou no óleo e rodou!")
        elif code == "slide":
            strength = finite(data.get("strength"), 0.6) or 0.6
            self._play("skid", category="race",
                       volume=0.55 + 0.45 * min(1.0, strength))
            self._speak_throttled(
                "slide", "Derrapando! Freie e vire para a curva.",
                6.0, interrupt=False)
        elif code == "drift_charge":
            self._play("drift_charge2" if data.get("tier") == 2
                       else "drift_charge", category="race")
        elif code == "drift_boost":
            self._play("drift_boost", category="race")
            self._speak_throttled(
                "drift_boost",
                "Impulso de drift!" if data.get("tier") == 2
                else "Mini impulso de drift!", 4.0,
                interrupt=False)
        elif code == "drift_lost":
            self._play("drift_lost", category="race", volume=0.9)
            self._speak_throttled(
                "drift_lost", "Você perdeu a carga do drift.", 4.0,
                interrupt=False)
        elif code == "drift_fail":
            self._play("drift_fail", category="race", volume=0.9)
        elif code == "slipstream_start":
            self._play("slipstream", category="race", volume=0.55)
            name = safe_name(data.get("name"), "")
            self._speak_throttled(
                "slipstream",
                f"Você está no vácuo de {name}!" if name
                else "Você está no vácuo!", 8.0, interrupt=False)
        elif code == "slipstream_boost":
            self._play("slipstream_boost", category="race")
            self._speak_throttled(
                "slipstream_boost", "Impulso do vácuo! Ultrapassa!",
                6.0, interrupt=False)
        elif code == "shield_block":
            self._play("shield", category="fx")
            self._speak("Escudo te protegeu!")
        elif code == "raio_hit":
            self._play("raio", category="fx")
            name = safe_name(data.get("name"), "")
            self._speak(
                f"Raio de {name}! Você está mais lento por "
                "alguns segundos." if name else
                "Raio! Você está mais lento por alguns segundos.")
        elif code == "casco_incoming":
            if data.get("sound_only"):
                self._play("casco_incoming", category="race",
                           volume=1.0)
                return
            mark = finite(data.get("mark") or data.get("distance"),
                          40.0) or 40.0
            rel = (finite(data.get("lateral"), 0.0)
                   - (player.lateral if player else 0.0))
            self._play_positional(
                "casco_incoming", -min(mark, 30.0), rel,
                volume=0.75 if mark > 40 else 0.95
                if mark > 25 else 1.0)
            self._speak(casco_warning_text(
                data, player.lateral if player else 0.0))
        elif code == "casco_hit":
            self._play_positional("casco_hit", 25.0, 0.0)
            name = safe_name(data.get("name"), "")
            self._speak_throttled(
                "casco_hit",
                f"Seu casco acertou {name}!" if name
                else "Seu casco acertou!", 3.0, interrupt=False)
        elif code == "casco_blocked":
            self._play_positional("shield", 25.0, 0.0)
            name = safe_name(data.get("name"), "")
            self._speak_throttled(
                "casco_blocked",
                f"O escudo de {name} bloqueou seu casco!" if name
                else "O escudo bloqueou seu casco!", 3.0,
                interrupt=False)
        elif code == "casco_dodged":
            rel = (finite(data.get("lateral"), 0.0)
                   - (player.lateral if player else 0.0))
            self._play_positional("casco_pass", 0.0, rel,
                                  volume=0.95)
        elif code == "casco_miss":
            if data.get("reason") == "desviou":
                name = safe_name(data.get("name"), "")
                text = (f"{name} desviou do seu casco!" if name
                        else "Desviaram do seu casco!")
            else:
                text = "Seu casco não acertou ninguém."
            self._speak_throttled("casco_miss", text, 3.0,
                                  interrupt=False)
        elif code == "casco_no_effect":
            self._speak_throttled(
                "casco_no_effect",
                "Seu casco pegou quem já estava rodando: "
                "sem efeito.", 3.0, interrupt=False)
        elif code == "oil_ahead":
            distance = finite(data.get("distance"))
            rel = (finite(data.get("lateral"), 0.0)
                   - (player.lateral if player else 0.0))
            self._play_positional("oil", distance or 0.0, rel,
                                  volume=0.8)
            side = data.get("side", "centro")
            where = ("bem à frente" if side == "centro"
                     else f"à {side}")
            meters = (f", a {int(round(distance))} metros"
                      if distance is not None else "")
            self._speak(f"Óleo {where}{meters}. Cuidado!")
        elif code == "offroad":
            # O ronco contínuo e a voz do lado de voltar vêm dos
            # cues contínuos; aqui só marca a entrada.
            self._play("offroad", category="race", volume=0.7)
        elif code == "opponent_item":
            label = item_label(data.get("item"))
            sound = OPPONENT_ITEM_SOUNDS.get(label)
            if sound is None:
                return  # óleo tem evento próprio (opponent_oil)
            distance = finite(data.get("distance"))
            if distance is None:
                relative = self._opponent_relative(data.get("name"))
                distance = relative[0] if relative else None
            gate = 70.0 if label in ("casco", "raio") else 45.0
            if distance is None or abs(distance) > gate:
                return
            if not self._opponent_sound_allowed(
                    f"{data.get('name')}:{label}"):
                return
            lateral = finite(data.get("lateral"))
            if lateral is None:
                relative = self._opponent_relative(data.get("name"))
                lateral = relative[1] if relative else 0.0
            self._play_positional(sound, distance, lateral,
                                  volume=0.75)
        elif code == "opponent_oil":
            distance = finite(data.get("distance"))
            if distance is None or not -20.0 < distance <= 70.0:
                return
            if not self._opponent_sound_allowed(
                    f"{data.get('name')}:oleo"):
                return
            rel = (finite(data.get("lateral"), 0.0)
                   - (player.lateral if player else 0.0))
            self._play_positional("opponent_oil", distance, rel,
                                  volume=0.7)
            name = safe_name(data.get("name"), "")
            side = data.get("side", "centro")
            where = ("bem à frente" if side == "centro"
                     else f"à {side}")
            meters = (f", a {int(round(distance))} metros"
                      if distance > 0 else "")
            self._speak_throttled(
                "opponent_oil",
                f"{name} deixou óleo {where}{meters}. Cuidado!"
                if name else f"Óleo {where}{meters}. Cuidado!",
                6.0, interrupt=False)
        elif code == "opponent_spin":
            name = safe_name(data.get("name"), "")
            relative = self._opponent_relative(data.get("name"))
            if relative is not None and abs(relative[0]) <= 60.0 \
                    and self._opponent_sound_allowed(
                        f"{name}:spin"):
                self._play_positional(
                    "casco_hit" if data.get("cause") == "casco"
                    else "oil", relative[0], relative[1],
                    volume=0.8)
                if name:
                    where = ("à frente" if relative[0] > 5 else
                             "atrás" if relative[0] < -5
                             else "ao seu lado")
                    self._speak_throttled(
                        "opponent_spin",
                        f"{name} rodou {where}!", 6.0,
                        interrupt=False)
        elif code == "opponent_shield_block":
            name = safe_name(data.get("name"), "")
            relative = self._opponent_relative(data.get("name"))
            if relative is not None and abs(relative[0]) <= 60.0 \
                    and self._opponent_sound_allowed(
                        f"{name}:shield_block"):
                self._play_positional("opponent_shield",
                                      relative[0], relative[1],
                                      volume=0.8)
                if name:
                    where = ("à frente" if relative[0] > 5 else
                             "atrás" if relative[0] < -5
                             else "ao seu lado")
                    self._speak_throttled(
                        "opponent_shield_block",
                        f"Escudo de {name} bloqueou {where}!", 6.0,
                        interrupt=False)
        elif code == "opponent_collision":
            relative = self._opponent_relative(data.get("name"))
            if relative is not None and abs(relative[0]) <= 60.0 \
                    and self._opponent_sound_allowed(
                        f"{data.get('name')}:collision"):
                self._play_positional("collision", relative[0],
                                      relative[1], volume=0.7)
        elif code == "opponent_drift_boost":
            relative = self._opponent_relative(data.get("name"))
            if relative is not None and abs(relative[0]) <= 45.0 \
                    and self._opponent_sound_allowed(
                        f"{data.get('name')}:drift_boost",
                        interval=8.0):
                self._play_positional("opponent_drift_boost",
                                      relative[0], relative[1],
                                      volume=0.85)
        elif code == "player_finished":
            name = safe_name(data.get("name"), "")
            position = data.get("position")
            if name and position:
                self._speak_throttled(
                    "player_finished",
                    f"{name} terminou em {position}º.", 4.0,
                    interrupt=False)
        elif code == "finished":
            if self._online:
                position = data.get("position")
                if self.audio is not None:
                    self.audio.stop_engine()
                    self.audio.stop_beep()
                self._play("finish", category="fx")
                self._speak(
                    f"Você terminou em {position}º! Aguardando "
                    "os outros jogadores..."
                    if position else
                    "Você terminou! Aguardando os outros "
                    "jogadores...")
            # Offline: _finish_race roda pelo estado da corrida.
        else:
            self._stage(f"corrida evento sem handler: {code}")

    def _opponent_sound_allowed(self, key: str,
                                interval: float = 6.0) -> bool:
        last = self._event_speech_last.get(f"snd:{key}", -1e9)
        if self._elapsed - last < interval:
            return False
        self._event_speech_last[f"snd:{key}"] = self._elapsed
        return True


    def _finish_race(self) -> None:
        race = self.race
        if self.audio is not None:
            self.audio.stop_engine()
            self.audio.stop_beep()
        self._play("finish", category="fx")
        self._music("results")
        results = race.results or []
        position = race.position
        race_time = getattr(race, "time", None)
        text, lines = results_speech(
            results, position, len(race.opponents) + 1, race_time)
        # Persistência: melhor tempo desta pista/dificuldade/voltas.
        record = False
        if race_time:
            record = self.settings.record_best_time(
                race.track.name, race.difficulty, race.laps,
                float(race_time))
        if record:
            text += " Novo recorde pessoal nesta pista!"
        self._result_lines = lines
        self._result_title = "Resultados"
        self._stage(f"corrida terminada: posição {position}, "
                    f"tempo {format_time(race_time)}")
        self.screen = "results"
        self._set_menu(_SimpleMenu("Resultados", [
            _Item("Correr de novo", "restart"),
            _Item("Voltar ao menu", "back_to_menu"),
            _Item("Sair", "quit"),
        ]), "results", announce=False)
        self._speak(text)
        self.controller.announce(interrupt=False)

    def draw(self, screen: Any) -> None:
        if self.renderer is None:
            screen.fill((10, 10, 30))
            return
        try:
            self._draw(screen)
        except Exception as exc:
            # Gráfico nunca derruba o jogo falado; desliga p/ nao repetir.
            if not self._draw_failed:
                self._draw_failed = True
                self._stage(f"graficos falharam e foram desligados: {type(exc).__name__}: {exc}")
                self._speak("Os graficos nao iniciaram, mas o menu falado continua.", interrupt=False)
            self.renderer = None
            try:
                screen.fill((10, 10, 30))
            except Exception:
                pass

    def _draw(self, screen: Any) -> None:
        try:
            self.renderer.settings = self.settings
        except Exception:
            pass
        if self.screen == "results" and self._result_lines:
            draw_results = getattr(self.renderer, "draw_results", None)
            if callable(draw_results):
                draw_results(
                    screen, self._result_title, self._result_lines,
                    [item.label for item in self.menu.items],
                    self.menu.index)
                return
        if self.screen in ("race", "pause") and self.race is not None:
            self.renderer.draw_race(screen, self.race,
                                    paused=self.paused)
            if self.screen == "pause":
                self.renderer.draw_menu(
                    screen, self.menu.title,
                    [item.label for item in self.menu.items],
                    self.menu.index)
            return
        if self.screen == "tutorial":
            self.renderer.draw_text_page(
                screen,
                f"{self.tutorial_title} "
                f"{self.tutorial_index + 1}/{len(self.tutorial_pages)}",
                self.tutorial_pages[self.tutorial_index],
                footer="Direita: próxima  Esquerda: voltar  "
                       "Baixo: sair")
            return
        footer = ("Deslize: navegar   Dois toques: entrar   "
                  "Baixo: voltar")
        if self.screen == "settings":
            footer = ("Deslize: navegar   Dois toques: aumentar   "
                      "Cima: diminuir   Baixo: voltar")
        self.renderer.draw_menu(
            screen, self.menu.title,
            [item.label for item in self.menu.items],
            self.menu.index, footer=footer)


def _event_touch(event: Any, pygame: Any, size, now: float) -> Optional[TouchEvent]:
    width, height = size
    etype = getattr(event, "type", None)
    finger_types = {
        getattr(pygame, "FINGERDOWN", -1): "down",
        getattr(pygame, "FINGERUP", -2): "up",
        getattr(pygame, "FINGERMOTION", -7): "move",
    }
    if etype in finger_types:
        return TouchEvent(
            finger_types[etype],
            float(getattr(event, "x", 0.0)) * width,
            float(getattr(event, "y", 0.0)) * height,
            now,
            int(getattr(event, "finger_id", 0)),
            source="finger",
        )
    if etype == getattr(pygame, "MOUSEBUTTONDOWN", -3):
        if getattr(event, "button", 1) != 1:
            return None
        x, y = getattr(event, "pos", (0, 0))
        return TouchEvent("down", float(x), float(y), now, 0, source="mouse")
    if etype == getattr(pygame, "MOUSEMOTION", -8):
        buttons = getattr(event, "buttons", (0, 0, 0)) or (0,)
        if buttons[0]:
            x, y = getattr(event, "pos", (0, 0))
            return TouchEvent("move", float(x), float(y), now, 0,
                              source="mouse")
        return None
    if etype == getattr(pygame, "MOUSEBUTTONUP", -4):
        if getattr(event, "button", 1) != 1:
            return None
        x, y = getattr(event, "pos", (0, 0))
        return TouchEvent("up", float(x), float(y), now, 0, source="mouse")
    return None


def _stage(on_stage, message: str) -> None:
    if on_stage is not None:
        try:
            on_stage(message)
        except Exception:
            pass


def run_loop(
    pygame: Any,
    app: AndroidApp,
    max_frames: Optional[int] = None,
    now: Callable[[], float] = time.monotonic,
    on_stage: Optional[Callable[[str], None]] = None,
    on_first_flip: Optional[Callable[[], None]] = None,
    deferred_after_seconds=(0.4, 0.9, 1.6, 2.6),
) -> int:
    """Loop SDL: janela/flip antes da fala, jogo desenhado e atualizado."""
    _stage(on_stage, "pygame importado; inicializando display")
    pygame.display.init()
    _stage(on_stage, "pygame.display.init ok")
    try:
        pygame.font.init()
        _stage(on_stage, "pygame.font.init ok")
    except Exception as exc:
        _stage(on_stage, f"pygame.font.init falhou: {exc}")
    size = (0, 0)
    try:
        sizes = pygame.display.get_desktop_sizes()
        if sizes:
            size = tuple(sizes[0])
    except Exception:
        pass
    if not size or size[0] <= 0 or size[1] <= 0:
        try:
            info = pygame.display.Info()
            size = (int(info.current_w), int(info.current_h))
        except Exception:
            size = (0, 0)
    # Resolucao interna limitada: desenhar 2093x990 por software
    # derrubava o FPS e a corrida andava em camera lenta. O SDL
    # escala 1280x720 para a tela cheia no Android.
    if size[0] > 1280 or size[1] > 720:
        size = (1280, 720)
    _stage(on_stage, f"abrindo janela SDL tamanho {size[0]}x{size[1]}")
    try:
        screen = pygame.display.set_mode(size, pygame.FULLSCREEN)
    except Exception as exc:
        _stage(on_stage, f"set_mode fullscreen falhou ({exc}); 1280x720")
        screen = pygame.display.set_mode((1280, 720))
    pygame.display.set_caption("Eternal Cart")
    size = screen.get_size()
    _stage(on_stage, f"janela SDL aberta: {size[0]}x{size[1]}")
    clock = pygame.time.Clock()
    # Abertura segura: janela lisa e flip, TTS e menu falado primeiro.
    # Graficos, mixer, musica e Prism/cffi sobem depois, um de cada
    # vez, com log antes de cada passo nativo.
    _stage(on_stage, "abertura segura: sem audio/graficos/Prism antes do menu falado")
    try:
        screen.fill((10, 10, 30))
    except Exception:
        pass
    pygame.display.flip()
    _stage(on_stage, "primeiro flip feito (presplash deve sair)")
    if on_first_flip is not None:
        _stage(on_stage, "antes de inicializar fala TTS da abertura")
        on_first_flip()
        _stage(on_stage, "fala TTS da abertura inicializada")
    app.start()
    # Passos adiados por TEMPO, nao por frames: o draw 2D em tela
    # cheia derrubava o FPS e os frames 90/150/210 nunca chegavam
    # (log 29/12 09:47: graficos prontos, mixer/musica/Prism nunca
    # logaram, jogo mudo). Audio sobe antes dos graficos.
    deferred = list(deferred_after_seconds)
    def _deferred_graphics():
        if app.renderer is not None:
            _stage(on_stage, "graficos ja montados")
            return
        _stage(on_stage, "antes de montar graficos 2D")
        try:
            from .render2d import Renderer2D
            app.renderer = Renderer2D(pygame)
        except Exception as exc:
            app.renderer = None
            _stage(on_stage, f"graficos nao montaram: {type(exc).__name__}: {exc}")
            app._speak("Os graficos nao iniciaram, mas o menu falado continua.", interrupt=False)
            return
        _stage(on_stage, "graficos 2D prontos (menu e corrida)")
    def _deferred_audio():
        _stage(on_stage, "antes de montar/inicializar audio e mixer")
        try:
            if app.audio is None:
                from .game_audio import GameAudio
                app.audio = GameAudio(pygame, app.settings, on_stage=on_stage)
            ok = bool(app.audio.init())
        except Exception as exc:
            ok = False
            _stage(on_stage, f"audio/mixer falhou: {type(exc).__name__}: {exc}")
        if not ok:
            app.audio = None
            _stage(on_stage, "audio desligado; menu falado continua sem musica/sons")
            app._speak("Musica e sons nao iniciaram, mas o menu falado continua.", interrupt=False)
            return
        _stage(on_stage, "audio/mixer prontos")
        preload = getattr(app.audio, "preload", None)
        if callable(preload):
            _stage(on_stage, "antes de pre-carregar sons de menu")
            try:
                preload(["menu_move", "menu_select", "menu_back",
                         "error", "pause", "countdown", "go",
                         "engine", "engine_idle", "engine_mid",
                         "engine_high", "engine_opponent", "curve",
                         "curve_hold", "curve_end", "edge_rumble",
                         "collision", "item_box", "item_near",
                         "item_aligned", "item_used", "turbo",
                         "shield", "oil", "casco", "casco_hit",
                         "casco_incoming", "casco_pass", "raio",
                         "recuperacao", "lap", "finish", "offroad",
                         "back_on_track", "brake_warning",
                         "curve_announce", "position_up",
                         "position_down", "skid", "drift_charge",
                         "drift_charge2", "drift_charging",
                         "drift_boost", "drift_fail", "drift_lost",
                         "slipstream", "slipstream_boost",
                         "opponent_pass", "reverse_beep",
                         "opponent_turbo", "opponent_shield",
                         "opponent_casco", "opponent_recuperacao",
                         "opponent_raio", "opponent_oil",
                         "opponent_drift_boost"])
            except Exception as exc:
                _stage(on_stage, f"pre-carga de sons falhou: {type(exc).__name__}: {exc}")
            _stage(on_stage, "sons de menu pre-carregados e retidos")
        _stage(on_stage, "antes do som de confirmacao adiado")
        try:
            app.audio.play("menu_select", category="fx", volume=0.5)
            _stage(on_stage, "som de confirmacao tocado")
        except Exception as exc:
            _stage(on_stage, f"som de confirmacao falhou: {type(exc).__name__}")
    def _deferred_music():
        app.start_deferred_music()
    def _deferred_prism():
        # A abertura e o menu ja foram falados pelo TTS Java. Agora
        # carregamos a rota Prism real, fora do gesto e depois do
        # primeiro flip; falha Python fica no fallback e é logada.
        _stage(on_stage, "antes de liberar Prism apos menu falado")
        try:
            ok = bool(app.speech.enable_prism())
        except Exception as exc:
            ok = False
            _stage(on_stage, f"Prism falhou: {type(exc).__name__}: {exc}")
        _stage(on_stage, "Prism liberado; TTS Java permanece como reserva"
               if ok else "Prism indisponivel; TTS Java permanece ativo")
    deferred_steps = [_deferred_audio, _deferred_music,
                      _deferred_graphics, _deferred_prism]
    pending = list(zip(deferred, deferred_steps,
                       ("audio", "musica", "graficos", "prism")))
    loop_started = None  # definido com o relogio do loop
    def _run_pending(names=None, due_only=True, elapsed=0.0):
        for item in list(pending):
            delay, step, name = item
            if names is not None and name not in names:
                continue
            if due_only and elapsed < delay:
                continue
            pending.remove(item)
            step()
    # Primeiro gesto ou entrada na corrida sobem mixer+musica na
    # hora, mesmo navegando rapido antes dos prazos.
    app.ensure_audio = lambda: _run_pending(
        names=("audio", "musica"), due_only=False)
    frames = 0
    last = now()
    loop_started = last
    while app.running:
        current = now()
        dt = max(0.0, min(0.30, current - last)) or (1.0 / 30.0)
        last = current
        for event in pygame.event.get():
            etype = getattr(event, "type", None)
            if etype == pygame.QUIT:
                app.running = False
            elif etype == getattr(pygame, "KEYDOWN", -5):
                _key_down(pygame, app, event)
            elif etype == getattr(pygame, "KEYUP", -6):
                _key_up(pygame, app, event)
            else:
                touch = _event_touch(event, pygame, size, now())
                if touch is not None:
                    app.handle_touch(touch)
        _run_pending(elapsed=current - loop_started)
        app.update(dt)
        app.draw(screen)
        pygame.display.flip()
        clock.tick(60)
        frames += 1
        if max_frames is not None and frames >= max_frames:
            break
    return 0


def _key_down(pygame: Any, app: AndroidApp, event: Any) -> None:
    key = getattr(event, "key", None)
    if app.screen == "race":
        if key in (getattr(pygame, "K_UP", -1), getattr(pygame, "K_w", -2)):
            app._keyboard["accelerate"] = True
        elif key in (getattr(pygame, "K_DOWN", -3),
                     getattr(pygame, "K_s", -4)):
            app._keyboard["brake"] = True
        elif key in (getattr(pygame, "K_LEFT", -5),
                     getattr(pygame, "K_a", -6)):
            app._keyboard["steer"] = -1.0
        elif key in (getattr(pygame, "K_RIGHT", -7),
                     getattr(pygame, "K_d", -8)):
            app._keyboard["steer"] = 1.0
        elif key == getattr(pygame, "K_SPACE", -9):
            app._keyboard["item"] = True
        elif key in (getattr(pygame, "K_ESCAPE", -10),
                     getattr(pygame, "K_p", -11)):
            app._pause_race()
        elif key == getattr(pygame, "K_TAB", -12):
            app._speak_status()
        return
    if app.screen == "vehicle" and key in (
            getattr(pygame, "K_i", -16), getattr(pygame, "K_UP", -1)):
        app.handle_gesture(Gesture.SWIPE_UP)
    elif key == getattr(pygame, "K_ESCAPE", -10):
        app.handle_gesture(Gesture.SWIPE_DOWN)
    elif key in (getattr(pygame, "K_RIGHT", -7),
                 getattr(pygame, "K_DOWN", -3)):
        app.handle_gesture(Gesture.SWIPE_RIGHT)
    elif key in (getattr(pygame, "K_LEFT", -5),
                 getattr(pygame, "K_UP", -1)):
        app.handle_gesture(Gesture.SWIPE_LEFT)
    elif key in (getattr(pygame, "K_RETURN", -13),
                 getattr(pygame, "K_KP_ENTER", -14)):
        app.handle_gesture(Gesture.DOUBLE_TAP)
    elif key == getattr(pygame, "K_BACKSPACE", -15):
        app.handle_gesture(Gesture.SWIPE_DOWN)


def _key_up(pygame: Any, app: AndroidApp, event: Any) -> None:
    key = getattr(event, "key", None)
    if key in (getattr(pygame, "K_UP", -1), getattr(pygame, "K_w", -2)):
        app._keyboard["accelerate"] = False
    elif key in (getattr(pygame, "K_DOWN", -3),
                 getattr(pygame, "K_s", -4)):
        app._keyboard["brake"] = False
    elif key in (getattr(pygame, "K_LEFT", -5), getattr(pygame, "K_a", -6),
                 getattr(pygame, "K_RIGHT", -7),
                 getattr(pygame, "K_d", -8)):
        app._keyboard["steer"] = 0.0
