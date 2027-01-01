"""Áudio do jogo no Android: música, efeitos e sons da corrida.

Usa os assets reais (``assets/audio/*.ogg``) via pygame.mixer, com
volumes separados e tetos moderados (issue #4: sons muito altos sem
controle). Categorias:

- ``music``: música do menu, da corrida e dos resultados
  (``pygame.mixer.music``);
- ``fx``: navegação/confirmação de menu, itens, colisões, poderes;
- ``race``: motor do jogador e do oponente próximo, beep direcional
  de curva (issue #3), sucesso/erro de curva, fora da pista;
- fala é do TTS/Prism, volume próprio nas configurações.

O beep de curva é gerado (seno curto) e panoramizado para o lado da
curva, repetindo no intervalo que o ``cue_state`` da corrida manda:
contínuo e direcional, além da voz, como o Juan pediu. Sucesso de
curva (pluck duplo, asset ``curve_end``) e erro (asset ``error`` /
derrapagem) têm sons próprios.

Tudo degrada sem derrubar o jogo: asset que não carrega entra uma
vez no log de etapas e o resto continua.
"""

from __future__ import annotations

import array
import logging
import math
import os
from typing import Any, Callable, Optional

log = logging.getLogger("eternal_android.audio")

# Nome lógico -> arquivo em assets/audio. Mesmos nomes do desktop.
SOUND_FILES = {
    "menu_move": "menu_move.ogg",
    "menu_select": "menu_select.ogg",
    "menu_back": "menu_back.ogg",
    "error": "error.ogg",
    "pause": "pause.ogg",
    "countdown": "countdown.ogg",
    "go": "go.ogg",
    "finish": "finish.ogg",
    "lap": "lap.ogg",
    "position_up": "position_up.ogg",
    "position_down": "position_down.ogg",
    "collision": "collision.ogg",
    "curve": "curve.ogg",
    "curve_end": "curve_end.ogg",
    "curve_announce": "curve_announce.ogg",
    "brake_warning": "brake_warning.ogg",
    "offroad": "offroad.ogg",
    "back_on_track": "back_on_track.ogg",
    "skid": "skid.ogg",
    "drift_charge": "drift_charge.ogg",
    "drift_boost": "drift_boost.ogg",
    "drift_fail": "drift_fail.ogg",
    "item_box": "item_box.ogg",
    "item_near": "item_near.ogg",
    "item_used": "item_used.ogg",
    "turbo": "turbo.ogg",
    "shield": "shield.ogg",
    "oil": "oil.ogg",
    "casco": "casco.ogg",
    "casco_hit": "casco_hit.ogg",
    "casco_incoming": "casco_incoming.ogg",
    "raio": "raio.ogg",
    "recuperacao": "recuperacao.ogg",
    "slipstream": "slipstream.ogg",
    "slipstream_boost": "slipstream_boost.ogg",
    "opponent_pass": "opponent_pass.ogg",
    "engine": "engine_kart_loop.ogg",
    # Bandas de RPM reais do desktop (lenta ~108 Hz, media ~180,
    # alta ~200+harmonicos): cruzadas por volume, dao o pitch do
    # motor subindo com a velocidade sem reamostrar PCM no mixer.
    "engine_idle": "engine_idle_loop.ogg",
    "engine_mid": "engine_mid_loop.ogg",
    "engine_high": "engine_high_loop.ogg",
    "engine_opponent": "engine_real_loop.ogg",
    # Cues contínuos do desktop: curve_hold/edge_rumble/item_aligned
    # são o mesmo asset com outro ritmo/pan/volume no desktop
    # (audio.py), sem arquivo próprio.
    "curve_hold": "curve.ogg",
    "edge_rumble": "offroad.ogg",
    "item_aligned": "item_near.ogg",
    "drift_charge2": "drift_charge2.ogg",
    "drift_charging": "drift_charging.ogg",
    "drift_lost": "drift_lost.ogg",
    "casco_pass": "casco_pass.ogg",
    "reverse_beep": "reverse_beep.ogg",
    # Item de oponente: mesmo arquivo em volume menor. Limite
    # declarado: pygame Sound não muda pitch; o desktop sintetiza
    # a versão grave (0,75x) que aqui não existe.
    "opponent_turbo": "turbo.ogg",
    "opponent_shield": "shield.ogg",
    "opponent_casco": "casco.ogg",
    "opponent_recuperacao": "recuperacao.ogg",
    "opponent_raio": "raio.ogg",
    "opponent_oil": "oil.ogg",
    "opponent_drift_boost": "drift_boost.ogg",
}
MUSIC_FILES = {
    "menu": "music_race_2.ogg",
    "intro": "music_intro.ogg",
    "race": "music_race_1.ogg",
    "race_alt": "music_race_3.ogg",
    "results": "music_results.ogg",
}
# Tetos por categoria antes do volume do jogador: nada estoura.
# Etapa 5E (teste do Juan: motor moto/carro muito alto, beep de
# curva inaudivel): a cama (motor proprio/oponentes/musica) desce
# e a orientacao ganha piso+ganho proprio com teto final, sempre
# multiplicada pelo volume separado que o jogador escolheu --
# race_volume=0 continua silenciando a orientacao, e nenhum canal
# passa de _CHANNEL_CEILING.
_CATEGORY_CAP = {"fx": 0.8, "race": 0.85, "guidance": 0.85,
                 "music": 0.55}
_CHANNEL_CEILING = 0.92
# Ganho/piso dos sinais que o jogador cego precisa ouvir acima da
# cama. Os assets crus medem RMS -16,7 (curve) a -19,0 (error) dBFS
# contra motor -13,2..-16,0 e musica -16,6: sem ganho proprio eles
# nasciam 7-10 dB abaixo da soma motor+oponente+musica.
_GUIDANCE_GAIN = {
    "curve": 1.5, "curve_hold": 1.6, "curve_announce": 1.7,
    "curve_end": 1.5, "error": 1.6, "brake_warning": 1.3,
    "back_on_track": 1.3, "drift_fail": 1.3,
}
_GUIDANCE_FLOOR = {
    "curve": 0.9, "curve_hold": 0.85, "curve_announce": 0.9,
    "curve_end": 1.0, "error": 1.0, "brake_warning": 0.9,
    "back_on_track": 0.9, "drift_fail": 0.9,
}
# Motor proprio: nivel por velocidade (antes 0,35+0,55*ratio, com
# camada de kart a 0,45 por cima). Moto um fio abaixo do carro: a
# banda alta/aguda soa mais alto na mesma amplitude.
_ENGINE_OWN_BASE = 0.22
_ENGINE_OWN_SPAN = 0.33
_ENGINE_KART_LAYER = 0.30
_ENGINE_MOTO_FACTOR = 0.85
# Oponente mais perto colado (antes 0,15+0,60*proximidade).
_ENGINE_OPPONENT_BASE = 0.08
_ENGINE_OPPONENT_SPAN = 0.34
_ENGINE_OPPONENT_MOTO_FACTOR = 0.80
# Duck da cama enquanto o beep/orientacao soa: fator sobre
# motor+musica por ~0,3 s (18 quadros do loop de corrida).
_DUCK_FACTOR = 0.45
_DUCK_FRAMES = 18
# Ducking de fala: manter orientação e efeitos em primeiro plano sob o
# TTS. A rampa evita degrau audível; o loop SDL chama update_ducking().
_SPEECH_DUCK_FACTOR = 0.42
_SPEECH_DUCK_RAMP_SECONDS = 0.12
# Beep de curva gerado: antes seno de 90 ms com envelope linear
# ate zero e pico 9000/32767 -- RMS ~-19 dBFS antes do canal, que
# ainda atenuava: nascia ~-27 dBFS sob uma cama a ~-20. Agora
# 140 ms sustentado (ataque 5 ms, queda nos ultimos 30 ms), pico
# 15000 com harmonico de presenca: RMS ~-10,8 dBFS no PCM.
_BEEP_PEAK = 15000
_BEEP_SECONDS = 0.14
_BEEP_HZ = 1320.0


def _pan_gains(pan: float) -> tuple:
    pan = max(-1.0, min(1.0, float(pan)))
    angle = (pan + 1.0) * math.pi / 4.0
    return math.cos(angle), math.sin(angle)


def engine_band_weights(speed_ratio: float) -> tuple:
    """Pesos (lenta, media, alta) do motor, como o desktop.

    Mesma curva de ``kart_acessivel/audio.py``: combustao alvo
    120 Hz parado -> 300 Hz na velocidade maxima (turbo continua
    subindo) e janelas trapezoidais sobrepostas; quem mistura
    normaliza equal-power. E o pitch do motor por crossfade das
    gravacoes reais de cada faixa, sem tocar no mixer provado:
    so canais em loop e volume, o caminho ja provado no aparelho.
    """
    ratio = max(0.0, min(1.5, abs(float(speed_ratio))))
    if ratio <= 1.0:
        target_hz = 120.0 + 180.0 * ratio ** 1.1
    else:
        target_hz = 300.0 + 200.0 * (ratio - 1.0)

    def ramp(x, lo, hi):
        return max(0.0, min(1.0, (x - lo) / (hi - lo)))

    idle = 1.0 - ramp(target_hz, 120.0, 190.0)
    mid = ramp(target_hz, 120.0, 180.0) * (1.0 - ramp(target_hz, 230.0, 300.0))
    high = ramp(target_hz, 190.0, 260.0)
    norm = math.sqrt(idle * idle + mid * mid + high * high) or 1.0
    return idle / norm, mid / norm, high / norm


class GameAudio:
    """Mixer do jogo; pygame e settings injetáveis para teste."""

    def __init__(self, pygame: Any, settings: Any,
                 assets_dir: Optional[str] = None,
                 on_stage: Optional[Callable[[str], None]] = None):
        self.pygame = pygame
        self.settings = settings
        self.assets_dir = assets_dir or self._find_assets()
        self.on_stage = on_stage
        self.ready = False
        self._cache: dict = {}
        self._failed: set = set()
        self._music_name: Optional[str] = None
        self._engine_channel = None
        self._engine_band_channels: list = [None, None, None]
        self._opponent_channel = None
        self._opponent_channels: list = []
        self._opponent_channel_names: list = []
        self._beep_sound = None
        self._beep_channel = None
        self._guidance_channel = None
        self._duck_frames = 0
        self._speech_duck = False
        self._speech_duck_level = 1.0
        self._speech_duck_target = 1.0
        self.played: list = []  # (nome, categoria) p/ teste/diagnóstico

    @staticmethod
    def _find_assets() -> str:
        here = os.path.dirname(os.path.abspath(__file__))
        for base in (os.path.dirname(here), here, os.getcwd()):
            candidate = os.path.join(base, "assets", "audio")
            if os.path.isdir(candidate):
                return candidate
        return os.path.join(os.path.dirname(here), "assets", "audio")

    def _stage(self, message: str) -> None:
        if self.on_stage is not None:
            try:
                self.on_stage(message)
            except Exception:
                pass

    def _stage_once(self, key: str, message: str) -> None:
        if key not in self._failed:
            self._failed.add(key)
            self._stage(message)

    # -- ciclo de vida -------------------------------------------------

    def init(self) -> bool:
        self._stage("audio: antes de inicializar mixer pygame")
        try:
            mixer = self.pygame.mixer
            if not mixer.get_init():
                mixer.init(frequency=44100, size=-16, channels=2,
                           buffer=512)
            try:
                mixer.set_num_channels(24)
            except Exception:
                pass
            # Canais 0/1 reservados: beep de curva e orientacao
            # nunca ficam sem canal nem sao roubados pelo motor/
            # efeitos (sound.play() automatico nao usa reservado).
            try:
                mixer.set_reserved(2)
            except Exception:
                pass
            # Diagnostico anti-silencio: get_init None = mixer
            # parado; logar formato/driver/canais em vez de mudo.
            init_info = mixer.get_init()
            if not init_info:
                self.ready = False
                self._stage_once(
                    "mixer-none",
                    "áudio: mixer.get_init() retornou None apos init; "
                    "mixer parado, sem som")
                return False
            driver = ""
            try:
                driver = self.pygame.mixer.get_driver() or ""
            except Exception:
                pass
            channels = ""
            try:
                channels = mixer.get_num_channels()
            except Exception:
                pass
            self.ready = True
            try:
                self._make_beep()  # pre-gera: 1o beep sem hitch
            except Exception:
                pass
            self._stage(
                f"áudio: mixer pronto get_init={init_info} "
                f"driver={driver or '?'} canais={channels} "
                f"volumes musica={getattr(self.settings,'music_volume','?')} "
                f"efeitos={getattr(self.settings,'fx_volume','?')} "
                f"corrida={getattr(self.settings,'race_volume','?')} "
                f"assets em {self.assets_dir}")
            return True
        except Exception as exc:
            self.ready = False
            self._stage_once(
                "mixer", f"áudio: mixer falhou: {type(exc).__name__}: {exc}")
            return False

    def shutdown(self) -> None:
        self.stop_music()
        self.stop_engine()
        self.stop_beep()

    # -- volumes ---------------------------------------------------------

    def _volume(self, category: str, volume: float = 1.0,
                name: str = "") -> float:
        setting = {
            "fx": getattr(self.settings, "fx_volume", 0.6),
            "race": getattr(self.settings, "race_volume", 0.6),
            "guidance": getattr(self.settings, "guidance_volume", 1.0),
            "music": getattr(self.settings, "music_volume", 0.4),
        }.get(category, 0.6)
        if name in _GUIDANCE_FLOOR:
            setting = getattr(self.settings, "guidance_volume", 1.0)
            category = "guidance"
        if name in _GUIDANCE_FLOOR:
            volume = max(float(volume), _GUIDANCE_FLOOR[name])
        level = max(0.0, min(1.0, float(setting))) * \
            _CATEGORY_CAP.get(category, 0.8) * \
            max(0.0, min(1.0, volume)) * _GUIDANCE_GAIN.get(name, 1.0)
        level *= self._speech_duck_level
        return min(_CHANNEL_CEILING, level)

    def duck(self, factor: Optional[float] = None) -> float:
        """Reduz cama/efeitos durante fala, sem atenuar o próprio cue."""
        target = _SPEECH_DUCK_FACTOR if factor is None else max(
            0.0, min(1.0, float(factor)))
        self._speech_duck = True
        self._speech_duck_target = target
        return target

    def unduck(self) -> float:
        self._speech_duck = False
        self._speech_duck_target = 1.0
        return 1.0

    def update_ducking(self, dt: float) -> None:
        """Avança rampa de ducking por tempo, independente do FPS."""
        step = max(0.0, min(1.0, float(dt) / _SPEECH_DUCK_RAMP_SECONDS))
        target = self._speech_duck_target
        self._speech_duck_level += (target - self._speech_duck_level) * step
        if abs(target - self._speech_duck_level) < 0.005:
            self._speech_duck_level = target
        if self.ready:
            self.apply_volumes()

    def _duck_bed(self) -> None:
        """Abaixa motor+musica por ~0,3 s sob o sinal de curva."""
        self._duck_frames = _DUCK_FRAMES
        try:
            self.pygame.mixer.music.set_volume(
                self._volume("music") * _DUCK_FACTOR)
        except Exception:
            pass

    def _bed_factor(self) -> float:
        return _DUCK_FACTOR if self._duck_frames > 0 else 1.0

    def apply_volumes(self) -> None:
        """Reaplica volumes ao vivo (configurações pelos gestos)."""
        if not self.ready:
            return
        try:
            music = self._volume("music")
            if self._duck_frames > 0:
                music *= _DUCK_FACTOR
            self.pygame.mixer.music.set_volume(music)
        except Exception:
            pass
        for channel, category in (
                (self._engine_channel, "race"),
                (self._opponent_channel, "race")):
            if channel is not None:
                try:
                    channel.set_volume(self._volume(category, 0.45)
                                       * self._bed_factor())
                except Exception:
                    pass

    # -- efeitos ---------------------------------------------------------

    def _load(self, name: str):
        if name in self._cache:
            return self._cache[name]
        filename = SOUND_FILES.get(name)
        if filename is None:
            return None
        path = os.path.join(self.assets_dir, filename)
        self._stage(f"audio: antes de carregar som {name} ({filename})")
        try:
            sound = self.pygame.mixer.Sound(path)
        except Exception as exc:
            self._stage_once(
                f"load-{name}",
                f"áudio: som {name} não carregou ({filename}): "
                f"{type(exc).__name__}")
            self._cache[name] = None
            return None
        self._cache[name] = sound
        return sound

    def preload(self, names) -> int:
        """Carrega e retem sons fora do gesto (passo adiado)."""
        if not self.ready and not self.init():
            return 0
        loaded = 0
        for name in names:
            if self._load(name) is not None:
                loaded += 1
        self._stage(f"audio: {loaded} sons pre-carregados: {list(names)}")
        return loaded

    def play(self, name: str, category: str = "fx", pan: float = 0.0,
             volume: float = 1.0, allow_load: bool = True) -> bool:
        if not self.ready:
            if not allow_load:
                return False
            if not self.init():
                return False
        if not allow_load and name not in self._cache:
            # No gesto nenhum Sound carrega pela primeira vez:
            # decode nativo fica no passo adiado/pre-carga.
            self._stage_once(
                f"not-preloaded-{name}",
                f"audio: som {name} nao pre-carregado; pulado no gesto")
            return False
        sound = self._load(name)
        if sound is None:
            return False
        try:
            channel = None
            if name in _GUIDANCE_GAIN:
                channel = self._reserved_channel(1, sound)
                self._guidance_channel = channel
            if channel is None:
                channel = sound.play()
            if channel is None:
                return False
            if name in _GUIDANCE_GAIN:
                self._duck_bed()
            level = self._volume(category, volume, name=name)
            left, right = _pan_gains(pan)
            channel.set_volume(level * left, level * right)
            self.played.append((name, category))
            return True
        except Exception as exc:
            self._stage_once(
                f"play-{name}",
                f"áudio: tocar {name} falhou: {type(exc).__name__}")
            return False

    def _reserved_channel(self, index: int, sound):
        """Toca ``sound`` no canal reservado ``index`` (ou None)."""
        channel_factory = getattr(self.pygame.mixer, "Channel", None)
        if channel_factory is None:
            return None
        try:
            channel = channel_factory(index)
            channel.play(sound)
            return channel
        except Exception:
            return None

    def play_positional(self, name: str, rel_distance: float = 0.0,
                        rel_lateral: float = 0.0,
                        volume: float = 1.0,
                        category: str = "race") -> bool:
        """Som onde o objeto está: pan pela lateral, volume cai
        com a distância (lei comprimida, como o cliente desktop)."""
        from .race_logic import positional_pan_volume

        pan, level = positional_pan_volume(
            rel_distance, rel_lateral, volume)
        return self.play(name, category=category, pan=pan,
                         volume=level)

    # -- música ------------------------------------------------------------

    def play_music(self, name: str) -> bool:
        if self._music_name == name:
            return True
        if not self.ready and not self.init():
            return False
        filename = MUSIC_FILES.get(name)
        if filename is None:
            return False
        path = os.path.join(self.assets_dir, filename)
        self._stage(f"audio: antes de carregar musica {name} ({filename})")
        try:
            self.pygame.mixer.music.load(path)
            self._stage(f"audio: antes de tocar musica {name}")
            volume = self._volume("music")
            self.pygame.mixer.music.set_volume(volume)
            self.pygame.mixer.music.play(loops=-1, fade_ms=600)
            busy = None
            try:
                busy = bool(self.pygame.mixer.music.get_busy())
            except Exception:
                pass
            self._music_name = name
            self.played.append((f"music:{name}", "music"))
            self._stage(
                f"áudio: música {name} tocando ({filename}) "
                f"volume={volume:.2f} get_busy={busy} "
                f"get_init={self.pygame.mixer.get_init()}")
            return True
        except Exception as exc:
            self._stage_once(
                f"music-{name}",
                f"áudio: música {name} falhou: {type(exc).__name__}: {exc}")
            return False

    def stop_music(self) -> None:
        self._music_name = None
        try:
            self.pygame.mixer.music.fadeout(400)
        except Exception:
            pass

    @property
    def music_name(self) -> Optional[str]:
        return self._music_name

    # -- motor / oponente --------------------------------------------------

    def _loop_channel(self, name: str, current):
        sound = self._load(name)
        if sound is None:
            return None
        if current is not None:
            try:
                if current.get_busy():
                    return current
            except Exception:
                pass
        try:
            return sound.play(loops=-1)
        except Exception:
            return None

    def update_engine(self, speed_ratio: float, lateral: float,
                      opponent_gap: Optional[float] = None,
                      opponent_lateral: float = 0.0,
                      opponents=None, vehicle: str = "carro") -> None:
        """Motor contínuo: pitch por bandas + volume/pan.

        ``opponents``: até 3 oponentes mais próximos, lista de
        (gap, lateral_relativa); sem ela, vale o oponente único
        dos parâmetros antigos. O tom sobe com a velocidade pelo
        crossfade das bandas lenta/media/alta (``engine_band_
        weights``, mesma curva do desktop); a camada de kart real
        continua por baixo. Se uma banda nao carregar, as outras e
        a camada de kart seguem -- nunca silencio."""
        if not self.ready and not self.init():
            return
        if self._duck_frames > 0:
            self._duck_frames -= 1
            if self._duck_frames == 0:
                try:
                    self.pygame.mixer.music.set_volume(
                        self._volume("music"))
                except Exception:
                    pass
        bed = self._bed_factor()
        ratio = max(0.0, min(1.2, abs(float(speed_ratio))))
        own = _ENGINE_OWN_BASE + _ENGINE_OWN_SPAN * min(1.0, ratio)
        if vehicle == "moto":
            own *= _ENGINE_MOTO_FACTOR
        level = self._volume("race", own) * bed
        left, right = _pan_gains(max(-0.8, min(0.8, lateral * 0.8)))
        # Etapa 5D: motor da moto mais agudo -- as bandas sobem mais
        # cedo na mesma fracao da velocidade maxima da ficha.
        band_ratio = ratio * 1.18 if vehicle == "moto" else ratio
        weights = engine_band_weights(band_ratio)
        for index, name in enumerate(
                ("engine_idle", "engine_mid", "engine_high")):
            channel = self._loop_channel(
                name, self._engine_band_channels[index])
            self._engine_band_channels[index] = channel
            if channel is not None:
                try:
                    band = level * weights[index]
                    channel.set_volume(band * left, band * right)
                except Exception:
                    pass
        self._engine_channel = self._loop_channel(
            "engine", self._engine_channel)
        if self._engine_channel is not None:
            try:
                layer = level * _ENGINE_KART_LAYER
                self._engine_channel.set_volume(layer * left,
                                                layer * right)
            except Exception:
                pass
        if opponents is None:
            opponents = ([(opponent_gap, opponent_lateral)]
                         if opponent_gap is not None else [])
        nearby = []
        for entry in list(opponents)[:3]:
            gap, lat = entry[0], entry[1]
            opp_vehicle = entry[2] if len(entry) > 2 else "carro"
            if gap is not None and abs(gap) <= 60.0:
                nearby.append((gap, lat, opp_vehicle))
        while len(self._opponent_channels) < len(nearby):
            self._opponent_channels.append(None)
            self._opponent_channel_names.append(None)
        for index in range(len(self._opponent_channels)):
            if index >= len(nearby):
                channel = self._opponent_channels[index]
                if channel is not None:
                    try:
                        channel.stop()
                    except Exception:
                        pass
                    self._opponent_channels[index] = None
                    self._opponent_channel_names[index] = None
                continue
            gap, rel_lateral, opp_vehicle = nearby[index]
            # Motor proprio por veiculo (5D): oponente de moto soa
            # na banda alta/aguda; de carro, no motor real de sempre.
            sound_name = ("engine_high" if opp_vehicle == "moto"
                          else "engine_opponent")
            current = self._opponent_channels[index]
            if (current is not None
                    and self._opponent_channel_names[index]
                    != sound_name):
                try:
                    current.stop()
                except Exception:
                    pass
                current = None
            channel = self._loop_channel(sound_name, current)
            self._opponent_channels[index] = channel
            self._opponent_channel_names[index] = (
                sound_name if channel is not None else None)
            if channel is not None:
                closeness = max(0.0, 1.0 - abs(gap) / 60.0)
                opp = (_ENGINE_OPPONENT_BASE
                       + _ENGINE_OPPONENT_SPAN * closeness) \
                    / (1.0 + 0.35 * index)
                if opp_vehicle == "moto":
                    opp *= _ENGINE_OPPONENT_MOTO_FACTOR
                level = self._volume("race", opp) * bed
                pan = max(-1.0, min(1.0, rel_lateral))
                left, right = _pan_gains(pan)
                try:
                    channel.set_volume(level * left, level * right)
                except Exception:
                    pass
        self._opponent_channel = (self._opponent_channels[0]
                                  if self._opponent_channels
                                  else None)

    def stop_engine(self) -> None:
        for index, channel in enumerate(self._engine_band_channels):
            if channel is not None:
                try:
                    channel.stop()
                except Exception:
                    pass
                self._engine_band_channels[index] = None
        for attr in ("_engine_channel", "_opponent_channel"):
            channel = getattr(self, attr)
            if channel is not None:
                try:
                    channel.stop()
                except Exception:
                    pass
                setattr(self, attr, None)
        for index, channel in enumerate(self._opponent_channels):
            if channel is not None:
                try:
                    channel.stop()
                except Exception:
                    pass
                self._opponent_channels[index] = None
        self._opponent_channel_names = [
            None] * len(self._opponent_channels)

    # -- beep direcional de curva (issue #3) -------------------------------

    def _make_beep(self):
        if self._beep_sound is not None:
            return self._beep_sound
        rate = 44100
        frames = int(rate * _BEEP_SECONDS)
        attack = max(1, int(rate * 0.005))
        release = max(1, int(rate * 0.030))
        samples = array.array("h")
        for i in range(frames):
            if i < attack:
                envelope = i / attack
            elif i > frames - release:
                envelope = (frames - i) / release
            else:
                envelope = 1.0
            phase = 2 * math.pi * _BEEP_HZ * i / rate
            # Fundamental + harmonico de presenca (separa do ronco
            # do motor), normalizado para o pico declarado.
            wave = (math.sin(phase)
                    + 0.35 * math.sin(2 * phase)) / 1.35
            value = int(_BEEP_PEAK * envelope * wave)
            samples.append(value)
            samples.append(value)  # estéreo
        self._beep_sound = self.pygame.mixer.Sound(
            buffer=samples.tobytes())
        return self._beep_sound

    def curve_beep(self, pan: float, urgency: float = 0.5) -> bool:
        """Um beep curto do lado da curva; o loop chama no intervalo."""
        if not self.ready and not self.init():
            return False
        try:
            sound = self._make_beep()
            channel = self._reserved_channel(0, sound)
            if channel is None:
                channel = sound.play()
            if channel is None:
                return False
            self._beep_channel = channel
            self._duck_bed()
            level = self._volume(
                "race", 0.8 + 0.2 * max(0.0, min(1.0, urgency)),
                name="curve")
            left, right = _pan_gains(pan)
            channel.set_volume(level * left, level * right)
            self.played.append(("curve_beep", "race"))
            return True
        except Exception as exc:
            self._stage_once(
                "beep", f"áudio: beep de curva falhou: {type(exc).__name__}")
            return False

    def stop_beep(self) -> None:
        if self._beep_channel is not None:
            try:
                self._beep_channel.stop()
            except Exception:
                pass
            self._beep_channel = None
