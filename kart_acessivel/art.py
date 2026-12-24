"""Identidade visual e desenho procedural do Eternal Cart.

Tudo aqui é desenhado por código com formas do pygame: nenhum arquivo
externo, nenhuma imagem de terceiros e nenhum asset proprietário. O jogo
funciona sem a pasta ``assets/``; os PNGs gerados por
``tools/generate_assets.py`` são apenas um subproduto desta arte (logo para
divulgação, ícone, prévia dos karts e dos itens).

Regras de acessibilidade que este módulo respeita:

* O gráfico nunca é o único canal de informação. Cada função desenha algo
  que o jogo também anuncia por voz/leitor de tela e por som posicional
  (posição, volta, velocidade, item guardado, turbo/escudo/óleo).
* Contraste alto: texto branco ou dourado sobre azul-marinho quase preto,
  contornos escuros grossos em volta de karts, itens e logo.
* Cor nunca sozinha: cada item tem forma própria (raio, escudo, poça) e
  cada kart pode mostrar o nome do piloto acima dele.

O pygame é importado de forma preguiçosa (só dentro das funções de
desenho), então importar este módulo — e ler ``COLORS``, ``KART_COLORS`` e
``TRACK_THEMES`` — funciona sem pygame instalado e sem janela aberta.
As funções de desenho são testáveis headless: basta inicializar o pygame
com ``SDL_VIDEODRIVER=dummy`` e desenhar numa ``pygame.Surface`` qualquer.

Guia completo de uso, paleta e integração tela a tela: IDENTIDADE_VISUAL.md
na raiz do projeto.
"""

from __future__ import annotations

import math

__all__ = [
    "COLORS",
    "KART_COLORS",
    "KART_COLOR_NAMES",
    "TRACK_THEMES",
    "ITEM_NAMES",
    "shade",
    "lerp_color",
    "get_font",
    "draw_logo",
    "draw_kart",
    "draw_item_box",
    "draw_item_icon",
    "draw_hud_panel",
    "draw_background",
    "draw_checkered_strip",
    "theme_for",
]

# ---------------------------------------------------------------------------
# Paleta oficial (ver IDENTIDADE_VISUAL.md para os códigos hexadecimais)
# ---------------------------------------------------------------------------

#: Cores oficiais da interface. Fundo azul-marinho profundo, texto branco,
#: destaque dourado (vitória/bandeira) e ciano (o kart do jogador).
COLORS = {
    "navy": (10, 14, 36),          # fundo de painéis e menus  #0A0E24
    "navy_light": (22, 30, 66),    # painel elevado            #161E42
    "ink": (8, 10, 22),            # contorno/outline          #080A16
    "white": (255, 255, 255),      # texto principal           #FFFFFF
    "text_soft": (205, 218, 240),  # texto secundário          #CDDAF0
    "gold": (255, 196, 0),         # destaque, CART, caixa     #FFC400
    "gold_dark": (196, 128, 0),    # sombra do dourado         #C48000
    "cyan": (0, 186, 255),         # jogador / escudo          #00BAFF
    "cyan_light": (150, 230, 255), # brilho do escudo          #96E6FF
    "red": (235, 55, 55),          # alerta / zebra            #EB3737
    "green": (46, 204, 113),       # confirmação / largada     #2ECC71
    "orange": (255, 122, 26),      # chama do turbo            #FF7A1A
    "purple": (124, 92, 220),      # brilho do óleo            #7C5CDC
    "oil": (26, 22, 48),           # poça de óleo              #1A1630
    "asphalt": (58, 60, 70),       # asfalto claro (faixa)     #3A3C46
    "asphalt_dark": (46, 48, 58),  # asfalto escuro (faixa)    #2E303A
    "line": (250, 232, 140),       # faixa central da pista    #FAE88C
}

#: Cor da carroceria de cada kart (índice 0 = jogador; demais, oponentes).
#: Mesma ordem já usada pelo cliente, para a integração ser direta.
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

#: Nome em português de cada cor de kart, na mesma ordem de KART_COLORS.
#: Serve para nomear arquivos (kart-azul.png) e para a voz anunciar a cor.
KART_COLOR_NAMES = [
    "azul", "vermelho", "laranja", "roxo", "verde",
    "rosa", "amarelo", "turquesa", "branco", "verde-limao",
]

#: Itens do jogo, nos nomes internos usados pela lógica da corrida.
ITEM_NAMES = ("turbo", "escudo", "oleo")

_ITEM_ALIASES = {
    "turbo": "turbo", "boost": "turbo", "cogumelo": "turbo",
    "escudo": "escudo", "shield": "escudo", "estrela": "escudo",
    "oleo": "oleo", "óleo": "oleo", "oil": "oleo", "banana": "oleo",
}

# ---------------------------------------------------------------------------
# Temas das três pistas
# ---------------------------------------------------------------------------
# As chaves sky_top/sky_bottom/sun/sun_y/mountain/hill/grass/dirt/scenery/sea
# são as mesmas que o cliente já consome. As chaves novas (name, asphalt,
# rumble, accent, fog) completam o tema: asfalto e zebra em duas faixas
# alternadas, cor de destaque da pista e névoa do horizonte.

TRACK_THEMES = [
    {  # Vale do Eco: dia verde entre colinas
        "name": "Vale do Eco",
        "sky_top": (52, 130, 215), "sky_bottom": (175, 225, 250),
        "sun": (255, 235, 130), "sun_y": 86,
        "mountain": (86, 135, 110), "hill": (58, 150, 76),
        "grass": ((76, 172, 76), (60, 150, 64)),
        "dirt": ((152, 112, 72), (138, 100, 64)),
        "asphalt": ((62, 64, 74), (50, 52, 62)),
        "rumble": ((235, 55, 55), (245, 245, 245)),
        "accent": (255, 196, 0), "fog": (175, 225, 250),
        "scenery": "tree", "sea": None,
    },
    {  # Serra da Neblina: entardecer roxo na montanha
        "name": "Serra da Neblina",
        "sky_top": (48, 44, 105), "sky_bottom": (225, 145, 105),
        "sun": (255, 170, 90), "sun_y": 205,
        "mountain": (78, 66, 110), "hill": (52, 82, 68),
        "grass": ((64, 124, 74), (52, 106, 62)),
        "dirt": ((128, 104, 84), (112, 90, 72)),
        "asphalt": ((58, 56, 72), (46, 44, 60)),
        "rumble": ((235, 55, 55), (245, 245, 245)),
        "accent": (255, 170, 90), "fog": (200, 160, 170),
        "scenery": "pine", "sea": None,
    },
    {  # Circuito do Farol: pôr do sol à beira-mar
        "name": "Circuito do Farol",
        "sky_top": (38, 115, 200), "sky_bottom": (255, 195, 125),
        "sun": (255, 190, 95), "sun_y": 190,
        "mountain": (96, 118, 148), "hill": (214, 186, 128),
        "grass": ((228, 200, 142), (212, 182, 122)),
        "dirt": ((192, 156, 106), (176, 140, 94)),
        "asphalt": ((66, 66, 76), (54, 54, 64)),
        "rumble": ((0, 150, 220), (245, 245, 245)),
        "accent": (0, 186, 255), "fog": (255, 210, 160),
        "scenery": "palm", "sea": (38, 140, 190),
    },
]


def theme_for(theme):
    """Resolve um tema a partir de dict, índice (0-2) ou nome da pista."""
    if isinstance(theme, dict):
        return theme
    if isinstance(theme, str):
        for candidate in TRACK_THEMES:
            if candidate["name"].lower() == theme.strip().lower():
                return candidate
        return TRACK_THEMES[0]
    try:
        return TRACK_THEMES[int(theme) % len(TRACK_THEMES)]
    except (TypeError, ValueError):
        return TRACK_THEMES[0]


# ---------------------------------------------------------------------------
# Utilidades de cor e fonte
# ---------------------------------------------------------------------------

def shade(color, factor):
    """Clareia (factor > 1) ou escurece (factor < 1) uma cor RGB."""
    return tuple(max(0, min(255, int(channel * factor))) for channel in color[:3])


def lerp_color(first, second, ratio):
    """Mistura duas cores RGB; ratio 0 = first, 1 = second."""
    ratio = max(0.0, min(1.0, float(ratio)))
    return tuple(
        int(first[i] + (second[i] - first[i]) * ratio) for i in range(3)
    )


def _pg():
    """Importa o pygame sob demanda (import preguiçoso)."""
    import pygame

    if not pygame.get_init():
        pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    return pygame


_FONT_CACHE = {}


def get_font(size, bold=True):
    """Fonte do sistema, grande e legível, com cache.

    Usa a fonte padrão do pygame (``SysFont(None, ...)``), que existe no
    Windows e no Linux sem baixar nada: é a tipografia oficial do jogo.
    """
    pygame = _pg()
    size = max(8, int(size))
    key = (size, bool(bold))
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = pygame.font.SysFont(None, size, bold=bool(bold))
    return _FONT_CACHE[key]


def _rect(pygame, rect):
    """Aceita pygame.Rect ou tupla (x, y, largura, altura)."""
    if isinstance(rect, pygame.Rect):
        return rect
    return pygame.Rect(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))


def _outlined_text(pygame, text, font, color, outline=None, outline_width=3):
    """Renderiza texto com contorno escuro grosso (legível sobre qualquer fundo)."""
    outline = outline or COLORS["ink"]
    base = font.render(text, True, color)
    if outline_width <= 0:
        return base
    pad = outline_width
    surface = pygame.Surface(
        (base.get_width() + pad * 2, base.get_height() + pad * 2),
        pygame.SRCALPHA,
    )
    dark = font.render(text, True, outline)
    for dx in range(-pad, pad + 1):
        for dy in range(-pad, pad + 1):
            if dx or dy:
                surface.blit(dark, (pad + dx, pad + dy))
    surface.blit(base, (pad, pad))
    return surface


# ---------------------------------------------------------------------------
# Bandeira quadriculada e logo
# ---------------------------------------------------------------------------

def draw_checkered_strip(surface, rect, rows=2, wave=0.0):
    """Faixa de bandeira quadriculada (preto e branco) dentro de ``rect``.

    ``wave`` (em pixels) ondula a faixa como bandeira ao vento; 0 = reta,
    ideal para a linha de chegada. A faixa é só enfeite: a chegada também é
    anunciada por voz e fanfarra.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    rows = max(1, int(rows))
    cell = max(4, rect.height // rows)
    previous_clip = surface.get_clip()
    surface.set_clip(rect.inflate(0, int(abs(wave)) * 2 + 2))
    cols = max(1, rect.width // cell + 1)
    for row in range(rows):
        for col in range(cols):
            color = COLORS["white"] if (row + col) % 2 == 0 else COLORS["ink"]
            x = rect.x + col * cell
            y = rect.y + row * cell
            if wave:
                y += int(math.sin((col / max(1, cols)) * math.pi * 2.2) * wave)
            pygame.draw.rect(surface, color, (x, y, cell, cell))
    surface.set_clip(previous_clip)
    pygame.draw.rect(surface, COLORS["ink"], rect, max(2, cell // 6))


def draw_logo(surface, rect, subtitle=True):
    """Desenha o logo oficial do Eternal Cart dentro de ``rect``.

    Composição: bandeira quadriculada ondulando no topo, "ETERNAL" em
    branco e "CART" em dourado (com contorno escuro e sombra), linhas de
    velocidade e um kart pequeno embaixo. Com ``subtitle=True`` entra a
    frase "CORRIDA ACESSÍVEL PARA TODOS" — o nome do jogo também é falado
    na abertura, então o logo nunca é a única apresentação do título.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    w, h = rect.width, rect.height

    # Bandeira quadriculada no topo.
    flag_h = max(14, int(h * 0.13))
    flag = pygame.Rect(rect.x + int(w * 0.06), rect.y,
                       int(w * 0.88), flag_h)
    draw_checkered_strip(surface, flag, rows=2, wave=max(2, flag_h * 0.16))

    # Título: encolhe a fonte até "ETERNAL CART" caber na largura.
    title_y = rect.y + flag_h + int(h * 0.04)
    available_h = h - (title_y - rect.y)
    size = int(available_h * (0.52 if subtitle else 0.66))
    while size > 12:
        font = get_font(size, bold=True)
        total = font.size("ETERNAL ")[0] + font.size("CART")[0]
        if total <= w * 0.96:
            break
        size = int(size * 0.92)
    font = get_font(size, bold=True)
    outline = max(2, min(5, size // 30))
    eternal = _outlined_text(pygame, "ETERNAL ", font, COLORS["white"],
                             outline_width=outline)
    cart = _outlined_text(pygame, "CART", font, COLORS["gold"],
                          outline_width=outline)
    total_w = eternal.get_width() + cart.get_width() - outline * 2
    x = rect.centerx - total_w // 2
    # Sombra deslocada, para o título "saltar" do fundo.
    shadow = _outlined_text(pygame, "ETERNAL CART", font, COLORS["ink"],
                            outline=COLORS["ink"], outline_width=outline)
    surface.blit(shadow, (x + 4, title_y + 5))
    surface.blit(eternal, (x, title_y))
    surface.blit(cart, (x + eternal.get_width() - outline * 2, title_y))
    title_bottom = title_y + eternal.get_height()

    # Linhas de velocidade sob o título.
    line_y = title_bottom + int(h * 0.015)
    for i, (frac, color) in enumerate(
            ((0.62, COLORS["cyan"]), (0.46, COLORS["gold"]),
             (0.30, COLORS["red"]))):
        lw = int(w * frac)
        lx = rect.centerx - lw // 2 + (int(w * 0.05) if i % 2 else 0)
        pygame.draw.rect(surface, color,
                         (lx, line_y + i * max(4, int(h * 0.028)),
                          lw, max(3, int(h * 0.018))),
                         border_radius=max(2, int(h * 0.01)))

    bottom = rect.bottom
    if subtitle:
        sub_font = get_font(max(12, int(h * 0.085)), bold=True)
        text = _outlined_text(pygame, "CORRIDA ACESSÍVEL PARA TODOS",
                              sub_font, COLORS["text_soft"], outline_width=2)
        if text.get_width() > w:
            text = pygame.transform.smoothscale(
                text, (w, int(text.get_height() * w / text.get_width())))
        surface.blit(text, (rect.centerx - text.get_width() // 2,
                            bottom - text.get_height()))
        bottom -= text.get_height() + int(h * 0.01)

    # Kart pequeno entre as linhas de velocidade e o subtítulo.
    kart_space = bottom - (line_y + int(h * 0.10))
    if kart_space > 36:
        scale = min(kart_space / 150.0, w / 620.0)
        if scale > 0.18:
            draw_kart(surface, rect.centerx, bottom, scale, COLORS["cyan"])


# ---------------------------------------------------------------------------
# Kart (vista traseira, como na corrida pseudo-3D)
# ---------------------------------------------------------------------------

def draw_kart(surface, x, y, scale, color, name=None, tilt=0,
              turbo=False, shield=False, spin=False):
    """Desenha um kart visto de trás.

    ``x`` é o centro horizontal e ``y`` é o chão (base das rodas).
    ``scale=1.0`` desenha um kart de cerca de 200x155 pixels; o kart do
    jogador usa ~1.0 e os oponentes encolhem com a distância.
    ``color`` é a cor da carroceria (ver ``KART_COLORS``).

    ``tilt`` inclina o kart nas curvas (graus, -30 a 30; positivo = virando
    para a direita). ``turbo=True`` acende as chamas dos escapamentos,
    ``shield=True`` desenha a bolha do escudo e ``spin`` gira o kart
    (``True`` ou o ângulo em graus) quando ele roda no óleo. ``name``
    mostra o nome do piloto numa plaquinha acima do capacete.

    Todos esses estados também são anunciados por voz/som pelo jogo; o
    desenho é só a versão visual da mesma informação.
    """
    pygame = _pg()
    scale = max(0.05, float(scale))
    color = tuple(int(c) for c in color[:3])
    dark = shade(color, 0.58)
    light = shade(color, 1.30)
    ink = COLORS["ink"]

    # Desenha numa superfície temporária para poder girar (spin/tilt).
    pad_x, pad_top = int(46 * scale) + 4, int(30 * scale) + 4
    temp_w = int(200 * scale) + pad_x * 2
    temp_h = int(168 * scale) + pad_top
    temp = pygame.Surface((temp_w, temp_h), pygame.SRCALPHA)
    cx = temp_w // 2
    ground = temp_h - int(6 * scale) - 2

    def px(value):
        return int(value * scale)

    # Sombra no chão.
    shadow = pygame.Surface((px(196), max(4, px(30))), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 110), shadow.get_rect())
    temp.blit(shadow, (cx - px(98), ground - px(16)))

    # Chamas do turbo atrás dos escapamentos.
    if turbo:
        for side in (-1, 1):
            ex = cx + side * px(52)
            ey = ground - px(26)
            pygame.draw.polygon(temp, COLORS["orange"], [
                (ex - px(13), ey), (ex + px(13), ey),
                (ex + side * px(6), ey + px(52))])
            pygame.draw.polygon(temp, COLORS["gold"], [
                (ex - px(8), ey), (ex + px(8), ey),
                (ex + side * px(4), ey + px(36))])
            pygame.draw.polygon(temp, (255, 245, 190), [
                (ex - px(4), ey), (ex + px(4), ey), (ex, ey + px(20))])

    # Rodas traseiras (grandes) e dianteiras (menores, mais para dentro).
    for side in (-1, 1):
        fw, fh = px(26), px(40)
        fx = cx + side * px(94) - fw // 2
        fy = ground - fh - px(24)
        pygame.draw.rect(temp, (22, 22, 28), (fx, fy, fw, fh),
                         border_radius=max(2, px(7)))
        pygame.draw.rect(temp, ink, (fx, fy, fw, fh),
                         max(1, px(3)), border_radius=max(2, px(7)))
    for side in (-1, 1):
        ww, wh = px(38), px(62)
        wx = cx + side * px(80) - ww // 2
        wy = ground - wh
        pygame.draw.rect(temp, (20, 20, 26), (wx, wy, ww, wh),
                         border_radius=max(2, px(10)))
        pygame.draw.rect(temp, (54, 54, 62),
                         (wx + px(5), wy + px(5), ww - px(10), wh - px(10)),
                         border_radius=max(2, px(8)))
        hub = (wx + ww // 2, wy + wh // 2)
        pygame.draw.circle(temp, (190, 196, 205), hub, max(2, px(11)))
        pygame.draw.circle(temp, color, hub, max(1, px(6)))
        pygame.draw.circle(temp, ink, hub, max(1, px(11)), max(1, px(2)))

    # Carroceria: trapézio largo embaixo, estreito em cima, com contorno.
    body = [(cx - px(86), ground - px(14)), (cx + px(86), ground - px(14)),
            (cx + px(58), ground - px(72)), (cx - px(58), ground - px(72))]
    pygame.draw.polygon(temp, color, body)
    pygame.draw.polygon(temp, ink, body, max(2, px(4)))
    # Brilho central e faixa decorativa.
    pygame.draw.polygon(temp, light, [
        (cx - px(26), ground - px(18)), (cx + px(26), ground - px(18)),
        (cx + px(18), ground - px(68)), (cx - px(18), ground - px(68))])
    pygame.draw.polygon(temp, COLORS["white"], [
        (cx - px(9), ground - px(18)), (cx + px(9), ground - px(18)),
        (cx + px(7), ground - px(68)), (cx - px(7), ground - px(68))])
    # Para-choque traseiro e escapamentos.
    pygame.draw.rect(temp, dark, (cx - px(88), ground - px(24),
                                  px(176), px(13)),
                     border_radius=max(2, px(5)))
    pygame.draw.rect(temp, ink, (cx - px(88), ground - px(24),
                                 px(176), px(13)),
                     max(1, px(3)), border_radius=max(2, px(5)))
    for side in (-1, 1):
        ex = cx + side * px(52)
        pygame.draw.circle(temp, (70, 72, 80), (ex, ground - px(28)),
                           max(2, px(10)))
        pygame.draw.circle(temp, (24, 24, 30), (ex, ground - px(28)),
                           max(1, px(6)))
        pygame.draw.circle(temp, ink, (ex, ground - px(28)),
                           max(2, px(10)), max(1, px(2)))

    # Aerofólio traseiro sobre dois suportes.
    for side in (-1, 1):
        pygame.draw.rect(temp, ink,
                         (cx + side * px(42) - px(4), ground - px(92),
                          px(8), px(26)))
    wing = (cx - px(74), ground - px(104), px(148), px(15))
    pygame.draw.rect(temp, dark, wing, border_radius=max(2, px(6)))
    pygame.draw.rect(temp, color, (wing[0], wing[1], wing[2], px(8)),
                     border_radius=max(2, px(4)))
    pygame.draw.rect(temp, ink, wing, max(1, px(3)),
                     border_radius=max(2, px(6)))

    # Piloto: banco, tronco (macacão na cor do kart), braços e luvas.
    pygame.draw.rect(temp, (30, 30, 40),
                     (cx - px(34), ground - px(104), px(68), px(44)),
                     border_radius=max(2, px(10)))
    suit = shade(color, 0.80)
    torso = (cx - px(27), ground - px(112), px(54), px(48))
    pygame.draw.rect(temp, suit, torso, border_radius=max(2, px(12)))
    pygame.draw.rect(temp, ink, torso, max(1, px(3)),
                     border_radius=max(2, px(12)))
    pygame.draw.rect(temp, COLORS["white"],
                     (cx - px(7), ground - px(112), px(14), px(44)))
    for side in (-1, 1):
        shoulder = (cx + side * px(24), ground - px(102))
        hand = (cx + side * px(46), ground - px(78))
        pygame.draw.line(temp, suit, shoulder, hand, max(2, px(13)))
        pygame.draw.line(temp, ink, shoulder, hand, max(1, px(2)))
        pygame.draw.circle(temp, COLORS["white"], hand, max(2, px(9)))
        pygame.draw.circle(temp, ink, hand, max(2, px(9)), max(1, px(2)))
    # Volante visto de trás: só a parte de cima do aro, atrás das luvas.
    pygame.draw.arc(temp, (24, 24, 32),
                    (cx - px(26), ground - px(96), px(52), px(26)),
                    math.radians(15), math.radians(165), max(2, px(5)))

    # Capacete na cor do kart, faixa branca e viseira (nuca, vista de trás).
    helmet_r = max(4, px(27))
    helmet_c = (cx, ground - px(132))
    pygame.draw.circle(temp, color, helmet_c, helmet_r)
    pygame.draw.circle(temp, ink, helmet_c, helmet_r, max(2, px(3)))
    pygame.draw.rect(temp, COLORS["white"],
                     (cx - px(7), helmet_c[1] - helmet_r + px(3),
                      px(14), helmet_r * 2 - px(6)))
    pygame.draw.circle(temp, ink, helmet_c, helmet_r, max(2, px(3)))
    pygame.draw.arc(temp, light,
                    (helmet_c[0] - helmet_r, helmet_c[1] - helmet_r,
                     helmet_r * 2, helmet_r * 2),
                    math.radians(35), math.radians(145), max(2, px(5)))
    pygame.draw.rect(temp, (30, 42, 70),
                     (cx - px(20), helmet_c[1] + px(8), px(40), px(11)),
                     border_radius=max(1, px(4)))

    # Bolha do escudo por cima de tudo.
    if shield:
        bubble = pygame.Surface((px(224), px(190)), pygame.SRCALPHA)
        pygame.draw.ellipse(bubble, COLORS["cyan"] + (46,),
                            bubble.get_rect())
        pygame.draw.ellipse(bubble, COLORS["cyan_light"] + (200,),
                            bubble.get_rect(), max(2, px(4)))
        pygame.draw.arc(bubble, (255, 255, 255, 220),
                        bubble.get_rect().inflate(-px(26), -px(26)),
                        math.radians(40), math.radians(130), max(2, px(5)))
        temp.blit(bubble, (cx - px(112), ground - px(182)))

    # Giro (óleo) e inclinação (curva): rotaciona a superfície inteira.
    spin_angle = 0.0
    if spin is True:
        spin_angle = 28.0
    elif spin:
        spin_angle = float(spin)
    angle = spin_angle + max(-30.0, min(30.0, float(tilt))) * 0.45
    if angle:
        rotated = pygame.transform.rotate(temp, angle)
        # Mantém o centro do kart sobre (x, y - altura/2) ao girar.
        dest = rotated.get_rect(center=(int(x), int(y - temp_h / 2)))
        surface.blit(rotated, dest)
        top_y = dest.top
    else:
        surface.blit(temp, (int(x - cx), int(y - ground)))
        top_y = int(y - ground)

    # Plaquinha com o nome do piloto (não gira junto: continua legível).
    if name and scale >= 0.32:
        font = get_font(max(13, int(24 * min(scale, 1.15))), bold=True)
        label = _outlined_text(pygame, str(name)[:18], font,
                               COLORS["white"], outline_width=2)
        plate_w = label.get_width() + 16
        plate_h = label.get_height() + 8
        plate = pygame.Surface((plate_w, plate_h), pygame.SRCALPHA)
        pygame.draw.rect(plate, COLORS["navy"] + (215,), plate.get_rect(),
                         border_radius=8)
        pygame.draw.rect(plate, color + (255,), plate.get_rect(), 2,
                         border_radius=8)
        plate.blit(label, (8, 4))
        surface.blit(plate, (int(x - plate_w / 2),
                             int(top_y - plate_h - 2)))


# ---------------------------------------------------------------------------
# Itens: caixa e ícones (turbo / escudo / óleo)
# ---------------------------------------------------------------------------

def draw_item_box(surface, x, y=None, size=None, pulse=0.0):
    """Desenha a caixa de item dourada com "?" (a que fica na pista).

    Chamada usual: ``draw_item_box(surface, centro_x, centro_y, tamanho)``.
    Também aceita ``draw_item_box(surface, rect)``. ``pulse`` (0 a 1)
    anima um brilho ao redor; passe ``(tempo % 1)`` para pulsar.
    """
    pygame = _pg()
    if y is None and size is None:  # rect
        rect = _rect(pygame, x)
        cx, cy, size = rect.centerx, rect.centery, min(rect.width, rect.height)
    else:
        cx, cy = int(x), int(y)
        size = int(size or 56)
    size = max(12, size)
    half = size // 2
    ink = COLORS["ink"]

    # Brilho pulsante atrás da caixa.
    glow_r = int(half * (1.25 + 0.18 * math.sin(float(pulse) * math.pi * 2)))
    glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
    pygame.draw.circle(glow, COLORS["gold"] + (70,), (glow_r, glow_r), glow_r)
    surface.blit(glow, (cx - glow_r, cy - glow_r))

    # Cubo pseudo-3D: topo claro, frente dourada, lado escuro.
    depth = max(3, size // 6)
    front = pygame.Rect(cx - half, cy - half + depth // 2, size, size - depth)
    top = [(front.left, front.top), (front.left + depth, front.top - depth),
           (front.right + depth, front.top - depth), (front.right, front.top)]
    side = [(front.right, front.top),
            (front.right + depth, front.top - depth),
            (front.right + depth, front.bottom - depth),
            (front.right, front.bottom)]
    pygame.draw.polygon(surface, (255, 214, 90), top)
    pygame.draw.polygon(surface, COLORS["gold_dark"], side)
    pygame.draw.rect(surface, COLORS["gold"], front,
                     border_radius=max(2, size // 10))
    for shape in (top, side):
        pygame.draw.polygon(surface, ink, shape, max(2, size // 24))
    pygame.draw.rect(surface, ink, front, max(2, size // 20),
                     border_radius=max(2, size // 10))
    # Faixas da caixa (fita) e o "?" bem grande.
    pygame.draw.rect(surface, COLORS["red"],
                     (front.centerx - max(2, size // 14), front.top,
                      max(4, size // 7), front.height))
    font = get_font(max(12, int(size * 0.72)), bold=True)
    mark = _outlined_text(pygame, "?", font, COLORS["white"],
                          outline_width=max(2, size // 28))
    surface.blit(mark, (front.centerx - mark.get_width() // 2,
                        front.centery - mark.get_height() // 2))


def draw_item_icon(surface, rect, item, panel=True):
    """Desenha o ícone de um item dentro de ``rect``.

    ``item`` é "turbo", "escudo" ou "oleo" (apelidos "boost", "shield" e
    "oil" também funcionam). ``None`` ou texto desconhecido desenha o
    espaço vazio com "?". Cada item tem forma e cor próprias — raio
    dourado, escudo ciano, poça roxa escura — para não depender só da cor.
    Com ``panel=True`` (padrão) entra o fundo azul-marinho de alto
    contraste do espaço de item do HUD.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    name = _ITEM_ALIASES.get(str(item).strip().lower()) if item else None
    cx, cy = rect.centerx, rect.centery
    size = min(rect.width, rect.height)
    ink = COLORS["ink"]

    if panel:
        pygame.draw.rect(surface, COLORS["navy"], rect,
                         border_radius=max(4, size // 7))
        border = {"turbo": COLORS["gold"], "escudo": COLORS["cyan"],
                  "oleo": COLORS["purple"]}.get(name, COLORS["text_soft"])
        pygame.draw.rect(surface, border, rect, max(2, size // 26),
                         border_radius=max(4, size // 7))

    if name == "turbo":
        # Linhas de velocidade + raio dourado com contorno.
        for i, frac in enumerate((0.30, 0.22, 0.14)):
            ly = cy - int(size * 0.22) + i * int(size * 0.20)
            pygame.draw.rect(surface, COLORS["cyan"],
                             (cx - int(size * 0.42), ly,
                              int(size * frac), max(3, size // 16)),
                             border_radius=3)
        bolt = [(cx + int(size * 0.10), cy - int(size * 0.40)),
                (cx - int(size * 0.16), cy + int(size * 0.06)),
                (cx + int(size * 0.01), cy + int(size * 0.06)),
                (cx - int(size * 0.10), cy + int(size * 0.40)),
                (cx + int(size * 0.30), cy - int(size * 0.10)),
                (cx + int(size * 0.12), cy - int(size * 0.10))]
        pygame.draw.polygon(surface, COLORS["gold"], bolt)
        pygame.draw.polygon(surface, ink, bolt, max(2, size // 26))
    elif name == "escudo":
        w, h = int(size * 0.56), int(size * 0.68)
        shield = [(cx - w // 2, cy - h // 2), (cx + w // 2, cy - h // 2),
                  (cx + w // 2, cy + int(h * 0.08)),
                  (cx, cy + h // 2), (cx - w // 2, cy + int(h * 0.08))]
        pygame.draw.polygon(surface, COLORS["cyan"], shield)
        pygame.draw.polygon(surface, ink, shield, max(2, size // 26))
        inner = [(cx - int(w * 0.32), cy - int(h * 0.34)),
                 (cx + int(w * 0.32), cy - int(h * 0.34)),
                 (cx + int(w * 0.32), cy + int(h * 0.04)),
                 (cx, cy + int(h * 0.32)),
                 (cx - int(w * 0.32), cy + int(h * 0.04))]
        pygame.draw.polygon(surface, COLORS["cyan_light"], inner)
        # Cruz branca: sinal universal de proteção, visível de longe.
        arm = max(3, size // 13)
        pygame.draw.rect(surface, COLORS["white"],
                         (cx - arm // 2, cy - int(size * 0.24),
                          arm, int(size * 0.44)))
        pygame.draw.rect(surface, COLORS["white"],
                         (cx - int(size * 0.17), cy - int(size * 0.10),
                          int(size * 0.34), arm))
    elif name == "oleo":
        # Gota caindo + poça escura com brilho roxo e bolhas.
        drop = [(cx, cy - int(size * 0.42)),
                (cx + int(size * 0.13), cy - int(size * 0.14)),
                (cx - int(size * 0.13), cy - int(size * 0.14))]
        pygame.draw.polygon(surface, COLORS["purple"], drop)
        pygame.draw.circle(surface, COLORS["purple"],
                           (cx, cy - int(size * 0.13)), max(3, int(size * 0.13)))
        pygame.draw.circle(surface, ink, (cx, cy - int(size * 0.13)),
                           max(3, int(size * 0.13)), max(2, size // 30))
        puddle = pygame.Rect(cx - int(size * 0.40), cy + int(size * 0.02),
                             int(size * 0.80), int(size * 0.38))
        pygame.draw.ellipse(surface, COLORS["oil"], puddle)
        pygame.draw.ellipse(surface, COLORS["purple"], puddle,
                            max(2, size // 26))
        pygame.draw.ellipse(surface, COLORS["purple"],
                            (cx - int(size * 0.26), cy + int(size * 0.10),
                             int(size * 0.34), int(size * 0.13)))
        for dx, dy, r in ((-0.30, 0.30, 0.045), (0.24, 0.26, 0.055),
                          (0.05, 0.34, 0.04)):
            pygame.draw.circle(surface, COLORS["cyan_light"],
                               (cx + int(size * dx), cy + int(size * dy)),
                               max(2, int(size * r)))
    else:
        font = get_font(max(14, int(size * 0.62)), bold=True)
        mark = _outlined_text(pygame, "?", font, COLORS["text_soft"],
                              outline_width=2)
        surface.blit(mark, (cx - mark.get_width() // 2,
                            cy - mark.get_height() // 2))


# ---------------------------------------------------------------------------
# Painel do HUD e fundo das pistas
# ---------------------------------------------------------------------------

def draw_hud_panel(surface, rect, title=None, alpha=215, border=None):
    """Painel do HUD/menus: azul-marinho translúcido, borda dourada.

    ``title`` opcional entra em caixa alta no topo do painel. O texto de
    verdade (posição, volta, velocidade, item) o cliente desenha por cima
    com ``get_font`` — e o mesmo conteúdo é falado pela voz (tecla Tab).
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    radius = max(6, min(22, rect.height // 5))
    pygame.draw.rect(panel, COLORS["navy"] + (int(alpha),),
                     panel.get_rect(), border_radius=radius)
    pygame.draw.rect(panel, (border or COLORS["gold"]) + (255,),
                     panel.get_rect(), 3, border_radius=radius)
    surface.blit(panel, rect.topleft)
    if title:
        font = get_font(max(14, min(30, rect.height // 3)), bold=True)
        text = _outlined_text(pygame, str(title).upper(), font,
                              COLORS["gold"], outline_width=2)
        surface.blit(text, (rect.centerx - text.get_width() // 2,
                            rect.y + 6))
    return rect


def _draw_scenery(surface, kind, x, ground_y, size, color):
    """Silhueta simples de cenário: árvore, pinheiro, palmeira ou placa."""
    pygame = _pg()
    size = max(8, int(size))
    trunk = (92, 62, 38)
    if kind == "pine":
        pygame.draw.rect(surface, trunk,
                         (x - size // 14, ground_y - size // 5,
                          max(2, size // 7), size // 5))
        for i in range(3):
            w = int(size * (0.72 - i * 0.18))
            top = ground_y - int(size * (0.45 + i * 0.26))
            pygame.draw.polygon(surface, shade(color, 0.85 + i * 0.12), [
                (x - w // 2, top + int(size * 0.34)),
                (x + w // 2, top + int(size * 0.34)), (x, top)])
    elif kind == "palm":
        top = (x + size // 5, ground_y - size)
        pygame.draw.line(surface, trunk, (x, ground_y), top,
                         max(2, size // 12))
        for angle in (200, 235, 270, 305, 340):
            rad = math.radians(angle)
            end = (top[0] + int(math.cos(rad) * size * 0.55),
                   top[1] - int(abs(math.sin(rad)) * size * 0.30)
                   + int(size * 0.12))
            pygame.draw.line(surface, (42, 160, 78), top, end,
                             max(2, size // 14))
        pygame.draw.circle(surface, (130, 90, 45),
                           (top[0] - size // 10, top[1] + size // 12),
                           max(2, size // 11))
    elif kind == "sign":
        pygame.draw.rect(surface, (90, 90, 95),
                         (x - size // 16, ground_y - size // 2,
                          max(2, size // 8), size // 2))
        board = (x - size // 2, ground_y - size, size, int(size * 0.52))
        pygame.draw.rect(surface, COLORS["gold"], board,
                         border_radius=max(2, size // 12))
        pygame.draw.rect(surface, COLORS["ink"], board, max(2, size // 20),
                         border_radius=max(2, size // 12))
        pygame.draw.polygon(surface, COLORS["ink"], [
            (x - size // 5, ground_y - int(size * 0.86)),
            (x + size // 6, ground_y - int(size * 0.86)),
            (x + size // 6, ground_y - int(size * 0.96)),
            (x + int(size * 0.36), ground_y - int(size * 0.74)),
            (x + size // 6, ground_y - int(size * 0.52)),
            (x + size // 6, ground_y - int(size * 0.62)),
            (x - size // 5, ground_y - int(size * 0.62))])
    else:  # tree
        pygame.draw.rect(surface, trunk,
                         (x - size // 13, ground_y - size // 3,
                          max(2, size // 7), size // 3))
        for dx, dy, r in ((0, -0.72, 0.36), (-0.28, -0.52, 0.27),
                          (0.28, -0.52, 0.27)):
            pygame.draw.circle(surface, color,
                               (x + int(size * dx), ground_y + int(size * dy)),
                               max(3, int(size * r)))


def draw_background(surface, theme, offset=0.0, horizon=None):
    """Fundo completo da pista: céu, sol, nuvens, montanhas e chão.

    ``theme`` é um dict de ``TRACK_THEMES`` (ou índice 0-2, ou o nome da
    pista). ``offset`` desloca nuvens, montanhas e as faixas do chão em
    paralaxe — passe a distância percorrida (ou o tempo, nos menus) para o
    fundo se mover. ``horizon`` é a linha do horizonte em pixels; o padrão
    é 37% da altura. A pista em si (asfalto, zebra, karts) o cliente
    desenha por cima, a partir do horizonte.
    """
    pygame = _pg()
    theme = theme_for(theme)
    width, height = surface.get_size()
    if horizon is None:
        horizon = int(height * 0.37)
    horizon = max(40, min(height - 40, int(horizon)))
    offset = float(offset or 0.0)

    # Céu em degradê.
    steps = 24
    for i in range(steps):
        y0 = int(horizon * i / steps)
        y1 = int(horizon * (i + 1) / steps) + 1
        color = lerp_color(theme["sky_top"], theme["sky_bottom"],
                           i / max(1, steps - 1))
        pygame.draw.rect(surface, color, (0, y0, width, y1 - y0))

    # Sol com brilho, do lado direito.
    sun_x = int(width * 0.80)
    sun_y = min(horizon - 30, int(theme.get("sun_y", 90)
                                  * height / 720.0) + 20)
    glow = pygame.Surface((220, 220), pygame.SRCALPHA)
    for radius, alpha in ((110, 36), (76, 54), (48, 80)):
        pygame.draw.circle(glow, theme["sun"] + (alpha,), (110, 110), radius)
    surface.blit(glow, (sun_x - 110, sun_y - 110))
    pygame.draw.circle(surface, theme["sun"], (sun_x, sun_y), 34)
    pygame.draw.circle(surface, COLORS["white"], (sun_x, sun_y), 26)

    # Nuvens determinísticas, andando devagar com o offset.
    puff = (255, 255, 255) if theme.get("sun_y", 90) < 150 else (255, 225, 205)
    for i in range(7):
        speed = 0.6 + (i % 3) * 0.35
        span = width + 320
        cx = int((i * 263 + 90 - offset * speed) % span) - 160
        cy = 34 + (i * 53) % max(40, horizon - 110)
        scale = 0.75 + (i % 4) * 0.22
        for dx, dy, r in ((0, 0, 30), (-34, 8, 22), (34, 8, 24), (0, 12, 26)):
            pygame.draw.ellipse(
                surface, puff,
                (cx + int(dx * scale) - int(r * scale),
                 cy + int(dy * scale) - int(r * 0.55 * scale),
                 int(r * 2 * scale), int(r * 1.1 * scale)))


    # Montanhas e colinas em silhueta, com paralaxe.
    for color, base, amp, freq, phase, speed in (
            (theme["mountain"], horizon - 4, int(height * 0.13),
             0.0045, 1.7, 0.35),
            (theme["hill"], horizon + 2, int(height * 0.065),
             0.0075, 4.2, 0.7)):
        points = []
        for px_ in range(0, width + 24, 24):
            y = base - int(abs(math.sin((px_ + offset * speed) * freq
                                        + phase)) * amp)
            points.append((px_, y))
        points += [(width, horizon + 2), (0, horizon + 2)]
        pygame.draw.polygon(surface, color, points)

    # Mar (Circuito do Farol) encostado no horizonte, à esquerda.
    if theme.get("sea"):
        sea_h = max(14, int(height * 0.045))
        pygame.draw.rect(surface, theme["sea"],
                         (0, horizon - sea_h, int(width * 0.62), sea_h))
        for i in range(9):
            lx = int((i * 149 - offset * 1.4) % (width * 0.62))
            pygame.draw.line(surface, (190, 235, 255),
                             (lx, horizon - sea_h + 4 + (i % 3) * 5),
                             (lx + 34, horizon - sea_h + 4 + (i % 3) * 5), 2)

    # Chão: faixas alternadas de grama/areia rolando com o offset.
    ground_h = height - horizon
    bands = 9
    phase = (offset / 46.0) % 1.0
    for i in range(bands + 1):
        t0 = (i - phase) / bands
        t1 = (i + 1 - phase) / bands
        if t1 <= 0:
            continue
        y0 = horizon + int(ground_h * max(0.0, t0) ** 1.55)
        y1 = horizon + int(ground_h * min(1.0, t1) ** 1.55) + 1
        color = theme["grass"][i % 2]
        pygame.draw.rect(surface, color, (0, y0, width, max(1, y1 - y0)))

    # Cenário no horizonte (árvores/pinheiros/palmeiras e placas).
    kind = theme.get("scenery", "tree")
    spacing = 190
    shift = int(offset * 1.6) % spacing
    for i, base_x in enumerate(range(-spacing, width + spacing, spacing)):
        x = base_x - shift + (37 if i % 2 else 0)
        item_kind = "sign" if i % 4 == 3 else kind
        size = 64 + (i % 3) * 16
        _draw_scenery(surface, item_kind, x, horizon + 6, size,
                      shade(theme["hill"], 0.8))
