"""Prints de avaliacao v17 (noite de corrida): estados e resolucoes.

Uso: SDL_VIDEODRIVER=dummy python3 tools/gerar_prints_v17.py
Gera prints-v17/*.png a partir de Game(smoke=True) — nunca de
menu vazio (o print v13 sem SIM/NÃO foi erro de captura).
"""
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from kart_acessivel import game as gm  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "prints-v17")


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
    pygame.image.save(surf, os.path.join(OUT, name))
    print(name, surf.get_size())


def race(game, track=0, seconds=14, item=None):
    import random
    random.seed(15015)  # grade/IA deterministicas no print
    game.render3d_quality = "high"  # SSAA v17 na avaliacao
    game.selected_track_index = track
    game._start_offline_race()
    for _ in range(int(60 * seconds)):
        game.race.update(1 / 60, 0.0, True, False, False)
    if item:
        game.race.player.item = item


def main():
    os.makedirs(OUT, exist_ok=True)
    game = gm.Game(smoke=True)
    game.speak = lambda *a, **k: None
    try:
        # Primeira tela: SIM focado, NAO focado, com/sem voz.
        game._speech_available = lambda: False
        game._show_accessibility_question()
        save(game, "primeira-sim-sem-voz-v17.png")
        save(game, "primeira-sim-cinza-v17.png", gray=True)
        save(game, "primeira-sim-50pct-v17.png", size=(512, 360))
        save(game, "primeira-sim-800x600-v17.png", size=(800, 600))
        save(game, "primeira-sim-1280x900-v17.png", size=(1280, 900))
        game.menu.move(1)
        save(game, "primeira-nao-sem-voz-v17.png")
        game.menu.move(-1)
        game._speech_available = lambda: True
        save(game, "primeira-sim-com-voz-v17.png")
        # Menu principal (hero noturno, diferente da primeira).
        game._set_accessibility(True, save=False)
        game._set_menu(gm.ST_MAIN, gm.main_menu(), announce=False)
        save(game, "menu-v17.png")
        save(game, "menu-800x600-v17.png", size=(800, 600))
        save(game, "menu-1280x900-v17.png", size=(1280, 900))
        save(game, "menu-50pct-v17.png", size=(512, 360))
        # Escolha de pista/dificuldade (cartões v17).
        game._set_menu(gm.ST_TRACK, game._preselected_track_menu(),
                       announce=False)
        save(game, "escolha-pista-v17.png")
        from kart_acessivel.menus import difficulty_menu
        game._set_menu(gm.ST_DIFFICULTY, difficulty_menu(),
                       announce=False)
        save(game, "escolha-dificuldade-v17.png")
        # Corrida: contagem, HUD, item, outras pistas.
        race(game, seconds=1)
        save(game, "corrida-contagem-v17.png")
        save(game, "corrida-contagem-800x600-v17.png", size=(800, 600))
        race(game, seconds=14)
        save(game, "corrida-hud-v17.png")
        save(game, "corrida-hud-800x600-v17.png", size=(800, 600))
        save(game, "corrida-hud-50pct-v17.png", size=(512, 360))
        race(game, seconds=14, item="turbo")
        save(game, "corrida-item-v17.png")
        race(game, track=1, seconds=14)
        save(game, "corrida-serra-v17.png")
        save(game, "corrida-serra-800x600-v17.png", size=(800, 600))
        race(game, track=2, seconds=14)
        save(game, "corrida-farol-v17.png")
        save(game, "corrida-farol-800x600-v17.png", size=(800, 600))
    finally:
        game._shutdown()


if __name__ == "__main__":
    main()
