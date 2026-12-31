"""Renderização 2D do Android: menu visual e corrida em paisagem.

Limite declarado: a renderização 3D desktop (``render3d.py``,
modelos GLB) não coube nesta frente Android; aqui a cena é 2D fiel
aos dados reais da corrida -- pista desenhada a partir da curva dos
segmentos à frente, karts com os sprites reais de ``assets/``,
oponentes na posição/lateral reais, HUD com posição, volta,
velocidade e item. Nada de tela vazia e nada fingindo 3D.
"""

from __future__ import annotations

import logging
import math
import os
from typing import Any, Optional

log = logging.getLogger("eternal_android.render")

KART_SPRITES = [
    "kart-vermelho.png", "kart-azul.png", "kart-amarelo.png",
    "kart-verde.png", "kart-rosa.png", "kart-roxo.png",
    "kart-laranja.png", "kart-turquesa.png", "kart-branco.png",
    "kart-verde-limao.png",
]
TRACK_BG = {
    "Vale do Eco": "fundo-vale-do-eco.png",
    "Serra da Neblina": "fundo-serra-da-neblina.png",
    "Circuito do Farol": "fundo-circuito-do-farol.png",
}


class Renderer2D:
    def __init__(self, pygame: Any, assets_dir: Optional[str] = None):
        self.pygame = pygame
        here = os.path.dirname(os.path.abspath(__file__))
        self.assets_dir = assets_dir or os.path.join(
            os.path.dirname(here), "assets")
        self._images: dict = {}
        self._scaled: dict = {}
        self._fonts: dict = {}
        self.drawn: list = []  # cenas desenhadas, p/ teste
        self.settings = None  # opções visuais (baixa visão)

    def _scale(self) -> float:
        scale = float(getattr(self.settings, "ui_scale", 1.0) or 1.0)
        if getattr(self.settings, "large_font", False):
            scale *= 1.2
        return max(1.0, min(1.6, scale))

    # -- recursos ------------------------------------------------------

    def _image(self, name: str):
        if name in self._images:
            return self._images[name]
        path = os.path.join(self.assets_dir, name)
        image = None
        try:
            image = self.pygame.image.load(path).convert_alpha()
        except Exception as exc:
            log.warning("imagem %s não carregou: %s", name, exc)
        self._images[name] = image
        return image

    def _font(self, size: int):
        if size not in self._fonts:
            try:
                self._fonts[size] = self.pygame.font.SysFont(None, size)
            except Exception:
                self._fonts[size] = None
        return self._fonts[size]

    def _text(self, screen, text: str, x: int, y: int, size: int = 42,
              color=(255, 255, 255), center: bool = False) -> int:
        size = int(size * self._scale())
        if getattr(self.settings, "high_contrast", False):
            color = (255, 255, 0) if color == (255, 220, 90) \
                else (255, 255, 255)
        font = self._font(size)
        if font is None:
            return y + size
        surface = font.render(str(text)[:90], True, color)
        rect = surface.get_rect()
        if center:
            rect.centerx = x
        else:
            rect.x = x
        rect.y = y
        screen.blit(surface, rect)
        return y + rect.height + 6

    def _scaled_image(self, name: str, size: tuple):
        # Cache: smoothscale de fundo 2093x990 a cada frame em
        # renderizacao por software derrubava o FPS a ponto de os
        # passos adiados por frames nunca rodarem (jogo mudo,
        # log 29/12 09:47). Escala uma vez por tamanho.
        key = (name, size)
        if key not in self._scaled:
            image = self._image(name)
            scaled = None
            if image is not None:
                try:
                    scaled = self.pygame.transform.smoothscale(
                        image, size)
                except Exception:
                    scaled = None
            self._scaled[key] = scaled
        return self._scaled[key]

    def _background(self, screen, name: str, fallback=(12, 18, 48)):
        width, height = screen.get_size()
        scaled = self._scaled_image(name, (width, height))
        if scaled is None:
            screen.fill(fallback)
            return
        try:
            screen.blit(scaled, (0, 0))
            veil_key = ("__veil__", (width, height),
                        bool(getattr(self.settings,
                                     "high_contrast", False)))
            veil = self._scaled.get(veil_key)
            if veil is None:
                veil = self.pygame.Surface((width, height))
                veil.set_alpha(190 if veil_key[2] else 110)
                self._scaled[veil_key] = veil
                veil.fill((0, 0, 20))
            screen.blit(veil, (0, 0))
        except Exception:
            screen.fill(fallback)

    # -- menu / telas de texto ------------------------------------------

    def draw_menu(self, screen, title: str, items: list,
                  selected: int, footer: str = "") -> None:
        self.drawn = (self.drawn + [f"menu:{title}"])[-20:]
        width, height = screen.get_size()
        self._background(screen, "fundo-menu.png")
        logo = self._image("logo.png")
        y = int(height * 0.04)
        if logo is not None:
            try:
                lw = int(width * 0.34)
                lh = int(lw * logo.get_height() / max(1, logo.get_width()))
                scaled_logo = self._scaled_image("logo.png", (lw, lh))
                if scaled_logo is not None:
                    screen.blit(scaled_logo, ((width - lw) // 2, y))
                y += lh + 8
            except Exception:
                pass
        y = self._text(screen, title, width // 2, y, 54,
                       (255, 220, 90), center=True)
        y += 6
        # Janela de itens visível ao redor do selecionado.
        visible = 6
        start = max(0, min(selected - 2, max(0, len(items) - visible)))
        for index in range(start, min(len(items), start + visible)):
            label = items[index]
            is_selected = index == selected
            row_h = int(height * 0.085)
            x = int(width * 0.22)
            w = int(width * 0.56)
            if is_selected:
                self.pygame.draw.rect(
                    screen, (30, 110, 220), (x, y, w, row_h),
                    border_radius=14)
                self.pygame.draw.rect(
                    screen, (255, 255, 255), (x, y, w, row_h), 3,
                    border_radius=14)
            self._text(screen, ("> " if is_selected else "  ") + label,
                       x + 24, y + row_h // 5, 44,
                       (255, 255, 255) if is_selected else (210, 220, 240))
            y += row_h + 8
        if footer:
            self._text(screen, footer, width // 2, height - 56, 32,
                       (200, 210, 230), center=True)

    def draw_text_page(self, screen, title: str, body: str,
                       footer: str = "") -> None:
        self.drawn = (self.drawn + [f"texto:{title}"])[-20:]
        width, height = screen.get_size()
        self._background(screen, "fundo-menu.png")
        y = self._text(screen, title, width // 2, int(height * 0.06), 54,
                       (255, 220, 90), center=True)
        # Quebra simples por palavras para caber na largura.
        max_chars = max(30, width // 22)
        lines, line = [], ""
        for word in str(body).split():
            if len(line) + len(word) + 1 > max_chars:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            lines.append(line)
        for text in lines[:12]:
            y = self._text(screen, text, int(width * 0.08), y, 36)
        if footer:
            self._text(screen, footer, width // 2, height - 56, 32,
                       (200, 210, 230), center=True)

    def draw_results(self, screen, title: str, lines: list,
                     items: list, selected: int) -> None:
        """Classificação final visível + menu de resultados."""
        self.drawn = (self.drawn + [f"resultados:{title}"])[-20:]
        width, height = screen.get_size()
        self._background(screen, "fundo-menu.png")
        y = self._text(screen, title, width // 2,
                       int(height * 0.05), 54, (255, 220, 90),
                       center=True)
        for line in lines[:10]:
            y = self._text(screen, line, int(width * 0.30), y, 40)
        y += 10
        for index, label in enumerate(items):
            is_selected = index == selected
            if is_selected:
                self.pygame.draw.rect(
                    screen, (30, 110, 220),
                    (int(width * 0.30), y, int(width * 0.40),
                     int(52 * self._scale())), border_radius=12)
            y = self._text(
                screen, ("> " if is_selected else "  ") + label,
                int(width * 0.30) + 16, y + 4, 40)

    # -- corrida ----------------------------------------------------------

    def draw_race(self, screen, race: Any, paused: bool = False) -> None:
        """Pista pseudo-3D 2D a partir da curva real à frente."""
        self.drawn = (self.drawn + ["corrida"])[-20:]
        width, height = screen.get_size()
        track = race.track
        player = race.player
        bg_name = TRACK_BG.get(getattr(track, "name", ""), "fundo-menu.png")
        self._background(screen, bg_name, fallback=(70, 130, 200))
        horizon = int(height * 0.34)
        # Estrada em faixas: cada faixa é um trecho à frente; o centro
        # desloca pela curva acumulada e pela lateral do jogador.
        bands = 26
        center_x = width / 2.0
        curve_acc = 0.0
        for band in range(bands, 0, -1):
            ahead = band * 14.0
            curve = track.curve_at(player.distance + ahead)
            curve_acc += curve
            depth = band / bands
            y_top = horizon + int((height - horizon) * (1 - depth) ** 2.2)
            y_bottom = horizon + int(
                (height - horizon) * (1 - (band - 1) / bands) ** 2.2)
            if y_bottom <= y_top:
                y_bottom = y_top + 2
            road_half = width * (0.06 + 0.46 * (1 - depth) ** 1.6)
            offset = (-curve_acc * width * 0.012 * depth
                      - player.lateral * road_half * 0.9 * (1 - depth))
            cx = center_x + offset
            grass = (46, 140, 62) if band % 2 else (40, 128, 56)
            self.pygame.draw.rect(screen, grass, (0, y_top, width,
                                                  y_bottom - y_top))
            asphalt = (58, 58, 66) if band % 2 else (66, 66, 74)
            self.pygame.draw.polygon(screen, asphalt, [
                (cx - road_half, y_bottom), (cx + road_half, y_bottom),
                (cx + road_half * 0.92, y_top),
                (cx - road_half * 0.92, y_top)])
            # Zebras laterais.
            zebra = (220, 40, 40) if band % 2 else (240, 240, 240)
            zw = max(2.0, road_half * 0.07)
            self.pygame.draw.polygon(screen, zebra, [
                (cx - road_half - zw, y_bottom), (cx - road_half, y_bottom),
                (cx - road_half * 0.92, y_top),
                (cx - road_half * 0.92 - zw * 0.7, y_top)])
            self.pygame.draw.polygon(screen, zebra, [
                (cx + road_half, y_bottom), (cx + road_half + zw, y_bottom),
                (cx + road_half * 0.92 + zw * 0.7, y_top),
                (cx + road_half * 0.92, y_top)])
        # Oponentes por distância relativa (longe primeiro).
        opponents = sorted(race.opponents,
                           key=lambda k: -(k.distance - player.distance))
        for index, kart in enumerate(opponents):
            gap = kart.distance - player.distance
            if gap < -12 or gap > 320:
                continue
            depth = max(0.0, min(1.0, 1.0 - max(0.0, gap) / 320.0))
            y = horizon + int((height - horizon) * depth ** 2.0)
            road_half = width * (0.06 + 0.46 * depth ** 1.6)
            x = center_x + (kart.lateral - player.lateral) * road_half
            size = int(28 + 190 * depth ** 1.7)
            self._draw_kart(screen, index + 1, x, y, size,
                            vehicle=getattr(kart, "vehicle", "carro"))
        # Caixa de item, óleo e cascos reais da corrida.
        self._draw_track_objects(screen, race, horizon)
        # Kart do jogador, embaixo, deslocado pela lateral.
        player_x = center_x + player.lateral * width * 0.10
        self._draw_kart(screen, 0, player_x, height - int(height * 0.06),
                        int(width * 0.17),
                        vehicle=getattr(player, "vehicle", "carro"))
        # HUD.
        speed_kmh = int(round(abs(player.speed) * 3.6))
        item = {"oleo": "óleo", "recuperacao": "recuperação"}.get(
            player.item, player.item) or "sem item"
        race_time = float(getattr(race, "time", 0.0) or 0.0)
        minutes, secs = divmod(int(race_time), 60)
        vehicle_word = ("Moto" if str(getattr(player, "vehicle", ""))
                        .strip().lower() == "moto" else "Carro")
        hud = (f"{vehicle_word}   "
               f"Posição {race.position} de {len(race.opponents) + 1}   "
               f"Volta {race.lap} de {race.laps}   {speed_kmh} km/h   "
               f"{minutes}:{secs:02d}   Item: {item}")
        effects = []
        if getattr(player, "shield_time", 0) > 0:
            effects.append("ESCUDO")
        if getattr(player, "boost_time", 0) > 0:
            effects.append("IMPULSO")
        if getattr(player, "drifting", False):
            effects.append(
                f"DRIFT N{getattr(player, 'drift_tier', 0)}")
        if getattr(player, "slipstream_factor", 1.0) > 1.02:
            effects.append("VÁCUO")
        if abs(player.lateral) > 1.0:
            effects.append("FORA DA PISTA")
        if effects:
            self._text(screen, "  ".join(effects), width // 2, 62,
                       34, (255, 220, 90), center=True)
        self.pygame.draw.rect(screen, (0, 0, 0), (0, 0, width, 58))
        self._text(screen, hud, width // 2, 8, 40, (255, 255, 255),
                   center=True)
        if race.state == "countdown":
            count = int(math.ceil(race.countdown))
            label = str(count) if count > 0 else "Vai!"
            self._text(screen, label, width // 2, int(height * 0.38),
                       160, (255, 220, 90), center=True)
        if paused:
            self._text(screen, "PAUSADO", width // 2, int(height * 0.42),
                       90, (255, 255, 255), center=True)

    def _draw_track_objects(self, screen, race, horizon: int) -> None:
        width, height = screen.get_size()
        player = race.player

        def project(distance, lateral):
            gap = distance - player.distance
            if gap < -12 or gap > 320:
                return None
            depth = max(0.0, min(1.0, 1.0 - max(0.0, gap) / 320.0))
            y = horizon + int((height - horizon) * depth ** 2.0)
            road_half = width * (0.06 + 0.46 * depth ** 1.6)
            x = width / 2.0 + (lateral - player.lateral) * road_half
            return x, y, depth

        # Próxima caixa de item (cue do núcleo).
        try:
            box = (race.cue_state() or {}).get("next_item_box") or {}
        except Exception:
            box = {}
        if box and not player.item:
            spot = project(player.distance
                           + float(box.get("distance") or 0.0),
                           float(box.get("lateral") or 0.0))
            if spot is not None:
                x, y, depth = spot
                size = int(20 + 90 * depth ** 1.7)
                image = self._image("caixa-de-item.png")
                if image is not None:
                    scaled = self._scaled_image(
                        "caixa-de-item.png", (size, size))
                    if scaled is not None:
                        screen.blit(scaled,
                                    (int(x - size / 2), int(y - size)))
                else:
                    self.pygame.draw.rect(
                        screen, (255, 200, 40),
                        (int(x - size / 2), int(y - size), size, size),
                        border_radius=6)
        pools = getattr(race, "pools", None) or getattr(
            race, "_pools", []) or []
        for pool in pools:
            distance = (pool.get("distance") if isinstance(pool, dict)
                        else getattr(pool, "distance", None))
            lateral = (pool.get("lateral") if isinstance(pool, dict)
                       else getattr(pool, "lateral", None))
            if distance is None or lateral is None:
                continue
            spot = project(float(distance), float(lateral))
            if spot is None:
                continue
            x, y, depth = spot
            radius = int(8 + 60 * depth ** 1.7)
            self.pygame.draw.ellipse(
                screen, (20, 20, 30),
                (int(x - radius), int(y - radius // 3),
                 radius * 2, max(4, radius * 2 // 3)))
        projectiles = getattr(race, "projectiles", None) or getattr(
            race, "_projectiles", []) or []
        for proj in projectiles:
            distance = (proj.get("distance")
                        if isinstance(proj, dict)
                        else getattr(proj, "distance", None))
            lateral = (proj.get("lateral") if isinstance(proj, dict)
                       else getattr(proj, "lateral", None))
            if distance is None or lateral is None:
                continue
            spot = project(float(distance), float(lateral))
            if spot is None:
                continue
            x, y, depth = spot
            radius = max(4, int(6 + 34 * depth ** 1.7))
            self.pygame.draw.circle(
                screen, (60, 200, 90), (int(x), int(y - radius)),
                radius)

    def _draw_kart(self, screen, index: int, cx: float, bottom: float,
                   size: int, vehicle: str = "carro") -> None:
        # Silhueta da Etapa 5D sem asset novo de moto (limite
        # declarado): a moto desenha bem mais estreita e um pouco
        # mais alta que o carro, como a caixa de colisao da ficha
        # (meia-largura 0,075 contra 0,12).
        moto = str(vehicle).strip().lower() == "moto"
        sprite = self._image(KART_SPRITES[index % len(KART_SPRITES)])
        size = max(18, int(size))
        width = max(10, int(size * 0.55)) if moto else size
        if sprite is None:
            height = int(size * (0.85 if moto else 0.6))
            self.pygame.draw.rect(
                screen, (220, 60, 60),
                (int(cx - width / 2), int(bottom - height),
                 width, height), border_radius=8)
            return
        try:
            h = int(size * sprite.get_height() / max(1, sprite.get_width()))
            if moto:
                h = int(h * 1.15)
            scaled = self._scaled_image(
                KART_SPRITES[index % len(KART_SPRITES)], (width, h))
            if scaled is not None:
                screen.blit(scaled, (int(cx - width / 2), int(bottom - h)))
        except Exception:
            pass
