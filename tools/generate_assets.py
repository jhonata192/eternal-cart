#!/usr/bin/env python3
"""Gera os PNGs de divulgação do Eternal Cart a partir de kart_acessivel/art.py.

Uso (na raiz do projeto, Windows ou Linux):

    python tools/generate_assets.py

Roda sem janela (SDL dummy): não precisa de tela aberta. Os PNGs vão para
a pasta ``assets/`` e são todos desenhados por código — nenhum asset de
terceiros — então podem ser redistribuídos junto com o jogo.

Importante: o jogo NÃO depende destes arquivos. A arte de verdade é o
desenho procedural de ``kart_acessivel/art.py``; os PNGs servem para
divulgação, ícone do executável/atalho e prévia rápida da identidade.
"""

from __future__ import annotations

import os
import sys

# Headless antes de importar o pygame: gerar asset nunca abre janela.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from kart_acessivel import art  # noqa: E402

ASSETS = os.path.join(ROOT, "assets")


def _save(surface, name, generated):
    path = os.path.join(ASSETS, name)
    pygame.image.save(surface, path)
    size = os.path.getsize(path)
    generated.append((name, surface.get_width(), surface.get_height(), size))
    return path


def _transparent(width, height):
    return pygame.Surface((width, height), pygame.SRCALPHA)


def main():
    pygame.init()
    pygame.font.init()
    os.makedirs(ASSETS, exist_ok=True)
    generated = []

    # Sistema de lockups (ver IDENTIDADE_VISUAL.md): principal com
    # painel embutido (usável sobre qualquer fundo), compacto
    # horizontal, símbolo isolado e variantes clara/mono/reversa.
    logo = _transparent(1200, 520)
    art.draw_logo(logo, (20, 16, 1160, 488))
    _save(logo, "logo.png", generated)

    compact = _transparent(1160, 316)
    art.draw_logo_compact(compact, (10, 10, 1140, 296))
    _save(compact, "logo-compacto.png", generated)

    symbol = _transparent(800, 464)
    art.draw_symbol(symbol, (40, 40, 720, 384))
    _save(symbol, "logo-simbolo.png", generated)

    light = _transparent(1160, 316)
    art.draw_logo_compact(light, (10, 10, 1140, 296), variant="light")
    _save(light, "logo-claro.png", generated)

    mono = _transparent(1160, 316)
    art.draw_logo_compact(mono, (10, 10, 1140, 296), variant="mono")
    _save(mono, "logo-mono.png", generated)

    reversed_logo = pygame.Surface((1160, 316))
    reversed_logo.fill(art.COLORS["navy"])
    art.draw_logo_compact(reversed_logo, (10, 10, 1140, 296),
                          variant="reversed", panel=False)
    _save(reversed_logo, "logo-reverso.png", generated)

    # Ícone do jogo em todas as escalas de uso: 512 (loja/divulgação)
    # até 16 (favicon/barra de título), com versão simplificada
    # desenhada de verdade em 48/32/16 (não é só redução do 512).
    for icon_size in (512, 256, 128, 64, 48, 32, 16):
        icon = _transparent(icon_size, icon_size)
        art.draw_icon(icon, (0, 0, icon_size, icon_size))
        name = "icone.png" if icon_size == 512 else f"icone-{icon_size}.png"
        _save(icon, name, generated)

    # Um kart de cada cor, fundo transparente.
    for color, name in zip(art.KART_COLORS, art.KART_COLOR_NAMES):
        kart = _transparent(440, 360)
        art.draw_kart(kart, 220, 338, 1.55, color)
        _save(kart, f"kart-{name}.png", generated)

    # Kart do jogador com turbo e com escudo (prévia dos estados).
    # Canvas alto: as chamas do turbo se estendem bem abaixo do chão.
    turbo = _transparent(440, 580)
    art.draw_kart(turbo, 220, 320, 1.55, art.COLORS["cyan"], turbo=True)
    _save(turbo, "kart-azul-turbo.png", generated)
    shield = _transparent(480, 400)
    art.draw_kart(shield, 240, 368, 1.55, art.COLORS["cyan"], shield=True)
    _save(shield, "kart-azul-escudo.png", generated)

    # Ícones de item e a caixa de item, fundo transparente.
    for item in art.ITEM_NAMES:
        icon_item = _transparent(256, 256)
        art.draw_item_icon(icon_item, (8, 8, 240, 240), item)
        _save(icon_item, f"item-{item}.png", generated)
    box = _transparent(256, 256)
    art.draw_item_box(box, 122, 132, 168)
    _save(box, "caixa-de-item.png", generated)

    # Fundo do menu principal: pista do Vale do Eco + logo + karts.
    menu = pygame.Surface((1024, 720))
    art.draw_background(menu, art.TRACK_THEMES[0], offset=140)
    # Estrada simples em perspectiva até o horizonte.
    horizon = int(720 * 0.37)
    pygame.draw.polygon(menu, art.TRACK_THEMES[0]["asphalt"][0],
                        [(392, horizon), (632, horizon),
                         (1024, 720), (0, 720)])
    for i in range(6):  # faixa central tracejada
        t0, t1 = i / 6, (i + 0.55) / 6
        y0 = horizon + (720 - horizon) * t0 ** 1.6
        y1 = horizon + (720 - horizon) * t1 ** 1.6
        w0, w1 = 3 + 16 * t0, 3 + 16 * t1
        pygame.draw.polygon(menu, art.COLORS["line"],
                            [(512 - w0, y0), (512 + w0, y0),
                             (512 + w1, y1), (512 - w1, y1)])
    art.draw_logo(menu, (112, 26, 800, 330))
    art.draw_kart(menu, 512, 598, 0.95, art.KART_COLORS[0], turbo=True)
    art.draw_kart(menu, 238, 648, 0.62, art.KART_COLORS[1])
    art.draw_kart(menu, 786, 648, 0.62, art.KART_COLORS[3])
    _save(menu, "fundo-menu.png", generated)

    # Fundo de cada pista (céu, cenário e chão, sem a estrada).
    file_names = ["fundo-vale-do-eco.png", "fundo-serra-da-neblina.png",
                  "fundo-circuito-do-farol.png"]
    for theme, name in zip(art.TRACK_THEMES, file_names):
        background = pygame.Surface((1024, 720))
        art.draw_background(background, theme, offset=260)
        _save(background, name, generated)

    total = sum(item[3] for item in generated)
    print(f"Assets gerados em {ASSETS}:")
    for name, width, height, size in generated:
        print(f"  {name}: {width}x{height}, {size / 1024:.1f} KB")
    print(f"Total: {len(generated)} arquivos, {total / 1024:.1f} KB "
          f"({total / 1024 / 1024:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
