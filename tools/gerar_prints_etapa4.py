"""Prints de avaliacao da Etapa 4 (grafico/HUD, plano gamers 27/12).

Mesmas cenas deterministicas antes/depois: Vale/Serra/Farol em
medium (qualidade do orcamento da Etapa 2) e high (SSAA), item,
contagem, caixas, cinza e 50%. Uso:
  SDL_VIDEODRIVER=dummy python3 tools/gerar_prints_etapa4.py [sufixo]
Gera prints-etapa4/*-<sufixo>.png (padrao: etapa4).
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from kart_acessivel import game as gm  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "prints-etapa4")
SUFFIX = sys.argv[1] if len(sys.argv) > 1 else "etapa4"


def save(game, name, size=None, gray=False):
    game._draw()
    surf = game.screen
    if gray:
        surf = surf.copy()
        for y in range(surf.get_height()):
            for x in range(surf.get_width()):
                r, g, b = surf.get_at((x, y))[:3]
                v = int(0.299 * r + 0.587 * g + 0.114 * b)
                surf.set_at((x, y), (v, v, v))
    if size:
        surf = pygame.transform.smoothscale(surf, size)
    pygame.image.save(surf, os.path.join(OUT, f"{name}-{SUFFIX}.png"))
    print(name, surf.get_size())


def race(game, track=0, seconds=14, item=None, quality="medium"):
    import random
    random.seed(15015)
    game.render3d_quality = quality
    game.selected_track_index = track
    game._start_offline_race()
    for _ in range(int(60 * seconds)):
        steer = 0.0
        if track == 1:
            player = game.race.player
            curve = game.race.track.curve_at(player.distance + 25)
            steer = max(-1.0, min(1.0,
                                  -player.lateral * 0.9 + curve * 0.9))
        game.race.update(1 / 60, steer, True, False, False)
    if item:
        game.race.player.item = item


def stage(game, spots):
    player = game.race.player
    for opponent in game.race.opponents:
        rel, lat = spots[opponent.name]
        opponent.distance = player.distance + rel
        opponent.lateral = lat


def main():
    os.makedirs(OUT, exist_ok=True)
    game = gm.Game(smoke=True)
    game.speak = lambda *a, **k: None
    try:
        game._set_accessibility(True, save=False)
        for quality in ("medium", "high"):
            race(game, seconds=14, quality=quality)
            save(game, f"corrida-vale-{quality}")
            race(game, track=1, seconds=14, quality=quality)
            stage(game, {"Luna": (34.0, -0.5), "Theo": (28.0, 0.5),
                         "Ivy": (10.0, 0.85), "Mia": (7.5, -0.80),
                         "Rafa": (-16.0, -0.9), "Bia": (-21.0, 0.9),
                         "Nico": (-27.0, 0.0)})
            save(game, f"corrida-serra-{quality}")
            race(game, track=2, seconds=14, quality=quality)
            save(game, f"corrida-farol-{quality}")
        race(game, seconds=1)
        save(game, "corrida-contagem-medium")
        race(game, seconds=14, item="turbo")
        save(game, "corrida-item-medium")
        save(game, "corrida-item-cinza", gray=True)
        save(game, "corrida-item-50pct", size=(512, 360))
        race(game, seconds=14)
        game.race.player.distance = 381.0
        game.race.player.lateral = 0.0
        stage(game, {"Mia": (5.0, -0.85), "Ivy": (8.0, 0.85),
                     "Luna": (30.0, -0.5), "Theo": (31.0, 0.5),
                     "Rafa": (-14.0, -0.9), "Bia": (-20.0, 0.9),
                     "Nico": (-27.0, 0.0)})
        save(game, "corrida-caixas-medium")
        race(game, seconds=14)
        save(game, "corrida-vale-cinza", gray=True)
        save(game, "corrida-vale-50pct", size=(512, 360))
    finally:
        game._shutdown()


if __name__ == "__main__":
    main()
