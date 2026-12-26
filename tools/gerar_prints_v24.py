"""Prints de avaliacao v24 (correcoes do juiz 92/100 da v23).

Uso: SDL_VIDEODRIVER=dummy python3 tools/gerar_prints_v24.py
Gera prints-v24/*.png a partir de Game(smoke=True) — nunca de
menu vazio (o print v13 sem SIM/NÃO foi erro de captura).
"""
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from kart_acessivel import game as gm  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "prints-v24")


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


def race(game, track=0, seconds=14, item=None, drive=False):
    import random
    random.seed(15015)  # grade/IA deterministicas no print
    game.render3d_quality = "high"  # SSAA v24 na avaliacao
    game.selected_track_index = track
    game._start_offline_race()
    for _ in range(int(60 * seconds)):
        steer = 0.0
        if drive:
            # Piloto simples p/ a Serra: fica na pista (o print
            # v21 era FORA DA PISTA a 18 km/h, sem oponentes).
            player = game.race.player
            curve = game.race.track.curve_at(player.distance + 25)
            steer = max(-1.0, min(1.0,
                                  -player.lateral * 0.9 + curve * 0.9))
        game.race.update(1 / 60, steer, True, False, False)
    if item:
        game.race.player.item = item


def crop(game, name, rect, scale=3):
    """Ampliacao de um trecho do print (conferencia do juiz)."""
    game._draw()
    sub = game.screen.subsurface(rect).copy()
    big = pygame.transform.scale(
        sub, (sub.get_width() * scale, sub.get_height() * scale))
    pygame.image.save(big, os.path.join(OUT, name))
    print(name, big.get_size())


def main():
    os.makedirs(OUT, exist_ok=True)
    game = gm.Game(smoke=True)
    game.speak = lambda *a, **k: None
    try:
        # Primeira tela: SIM focado, NAO focado, com/sem voz.
        game._speech_available = lambda: False
        game._show_accessibility_question()
        save(game, "primeira-sim-sem-voz-v24.png")
        save(game, "primeira-sim-cinza-v24.png", gray=True)
        save(game, "primeira-sim-50pct-v24.png", size=(512, 360))
        save(game, "primeira-sim-800x600-v24.png", size=(800, 600))
        save(game, "primeira-sim-1280x900-v24.png", size=(1280, 900))
        game.menu.move(1)
        save(game, "primeira-nao-sem-voz-v24.png")
        game.menu.move(-1)
        game._speech_available = lambda: True
        save(game, "primeira-sim-com-voz-v24.png")
        # Menu principal (hero noturno, diferente da primeira).
        game._set_accessibility(True, save=False)
        game._set_menu(gm.ST_MAIN, gm.main_menu(), announce=False)
        save(game, "menu-v24.png")
        save(game, "menu-800x600-v24.png", size=(800, 600))
        save(game, "menu-1280x900-v24.png", size=(1280, 900))
        save(game, "menu-50pct-v24.png", size=(512, 360))
        # Escolha de pista/dificuldade (cartões v24).
        game._set_menu(gm.ST_TRACK, game._preselected_track_menu(),
                       announce=False)
        save(game, "escolha-pista-v24.png")
        from kart_acessivel.menus import difficulty_menu
        game._set_menu(gm.ST_DIFFICULTY, difficulty_menu(),
                       announce=False)
        save(game, "escolha-dificuldade-v24.png")
        # Corrida: contagem, HUD, item, outras pistas.
        race(game, seconds=1)
        save(game, "corrida-contagem-v24.png")
        save(game, "corrida-contagem-800x600-v24.png", size=(800, 600))
        race(game, seconds=14)
        save(game, "corrida-hud-v24.png")
        # v24: corrida em 1280x900 (faltava; so menu/primeira).
        save(game, "corrida-hud-1280x900-v24.png", size=(1280, 900))
        save(game, "corrida-hud-800x600-v24.png", size=(800, 600))
        save(game, "corrida-hud-50pct-v24.png", size=(512, 360))
        race(game, seconds=14, item="turbo")
        save(game, "corrida-item-v24.png")
        race(game, track=1, seconds=14, drive=True)
        save(game, "corrida-serra-v24.png")
        save(game, "corrida-serra-1280x900-v24.png", size=(1280, 900))
        save(game, "corrida-serra-800x600-v24.png", size=(800, 600))
        race(game, track=2, seconds=14)
        save(game, "corrida-farol-v24.png")
        save(game, "corrida-farol-1280x900-v24.png", size=(1280, 900))
        save(game, "corrida-farol-800x600-v24.png", size=(800, 600))
        game._set_menu(gm.ST_MAIN, gm.main_menu(), announce=False)
        crop(game, "ampliacao-hero-v24.png", (500, 170, 500, 300),
             scale=2)
        # Extras v24: cinza da corrida/menu e escolhas a 50%.
        race(game, seconds=14)
        save(game, "corrida-hud-cinza-v24.png", gray=True)
        game._set_menu(gm.ST_MAIN, gm.main_menu(), announce=False)
        save(game, "menu-cinza-v24.png", gray=True)
        game._set_menu(gm.ST_TRACK, game._preselected_track_menu(),
                       announce=False)
        save(game, "escolha-pista-50pct-v24.png", size=(512, 360))
        from kart_acessivel.menus import difficulty_menu as _dm
        game._set_menu(gm.ST_DIFFICULTY, _dm(), announce=False)
        save(game, "escolha-dificuldade-50pct-v24.png", size=(512, 360))
        # Extras v24: cinza por pista (identidade por forma) e item.
        race(game, track=1, seconds=14, drive=True)
        save(game, "corrida-serra-cinza-v24.png", gray=True)
        race(game, track=2, seconds=14)
        save(game, "corrida-farol-cinza-v24.png", gray=True)
        race(game, seconds=14, item="turbo")
        save(game, "corrida-item-cinza-v24.png", gray=True)
        # Extras v24: caixas perto + 4 etiquetas + ampliacoes.
        # Estado real da corrida posicionado p/ a camera ver a
        # fileira de caixas (400 m) com rivais atras dela.
        race(game, seconds=14)
        player = game.race.player
        player.distance = 381.0
        player.lateral = 0.0
        spots = {"Mia": (5.0, -0.85), "Ivy": (8.0, 0.85),
                 "Luna": (30.0, -0.5), "Theo": (31.0, 0.5),
                 "Rafa": (-14.0, -0.9), "Bia": (-20.0, 0.9),
                 "Nico": (-27.0, 0.0)}
        for opponent in game.race.opponents:
            rel, lat = spots[opponent.name]
            opponent.distance = player.distance + rel
            opponent.lateral = lat
        save(game, "corrida-caixas-etiquetas-v24.png")
        save(game, "corrida-caixas-etiquetas-1280x900-v24.png",
             size=(1280, 900))
        save(game, "corrida-caixas-etiquetas-cinza-v24.png", gray=True)
        crop(game, "ampliacao-piloto-v24.png", (300, 400, 260, 260))
        crop(game, "ampliacao-caixas-v24.png", (380, 260, 300, 200))
        race(game, seconds=14)
        crop(game, "ampliacao-mia-ivy-v24.png", (140, 300, 760, 240), scale=2)
        crop(game, "ampliacao-etiquetas-v24.png", (140, 280, 760, 220), scale=2)
        # Ampliacoes v24 dos itens do juiz: pneu sulcado, Serra
        # velada, feixe do Farol, arquibancada/portal do Vale.
        crop(game, "ampliacao-pneu-v24.png", (300, 430, 380, 250), scale=3)
        crop(game, "ampliacao-vale-horizonte-v24.png",
             (380, 180, 644, 170), scale=2)
        race(game, track=1, seconds=14, drive=True)
        crop(game, "ampliacao-serra-neblina-v24.png",
             (300, 150, 724, 220), scale=2)
        race(game, track=2, seconds=14)
        crop(game, "ampliacao-farol-feixe-v24.png",
             (300, 150, 724, 220), scale=2)
    finally:
        game._shutdown()


if __name__ == "__main__":
    main()
