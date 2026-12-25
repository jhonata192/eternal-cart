"""Identidade visual e desenho procedural do Eternal Cart.

Tudo aqui é desenhado por código com formas do pygame: nenhum arquivo
externo, nenhuma imagem de terceiros e nenhum asset proprietário. O jogo
funciona sem a pasta ``assets/``; os PNGs gerados por
``tools/generate_assets.py`` são apenas um subproduto desta arte (logo para
divulgação, ícone, prévia dos karts e dos itens).

Identidade (sistema de lockups, ver IDENTIDADE_VISUAL.md):

* Símbolo (v8): um kart de perfil em silhueta espessa (capacete
  conectado ao tronco inclinado, mão no volante, duas rodas separadas)
  sobre uma única trajetória curva, metade ciano e metade dourada.
  Sem argolas de infinito: a trajetória é o "eternal" e o kart se lê
  a 32/64/128 px.
* Nome: "ETERNAL" branco e "CART" dourado, mesmo tamanho, retos e
  alinhados pela mesma grade, com régua-base em dois trechos sob cada
  palavra (lettering desenhado por código sobre a fonte embutida do
  pygame), contorno suave e extrusão escura.
* Lockups: principal (símbolo sobre o nome), compacto horizontal
  (símbolo ao lado do nome, para faixas largas e baixas como o menu),
  símbolo isolado (ícone/avatar) e variantes monocromática, reversa e
  para fundo claro. ``draw_logo`` escolhe o lockup pela proporção do
  retângulo e nunca desenha o slogan abaixo de 25 px reais de caixa-alta
  (50 de fonte nominal): se não couber
  nesse tamanho, omite o slogan em vez de encolhê-lo.
* Sobre céu/fundo claro o logo leva um painel azul-marinho embutido
  (``panel=True``, padrão na variante colorida), para o branco nunca
  ficar sobre nuvem/sol sem contraste. Sem painel, use
  ``variant="light"`` (tinta escura sobre fundo claro).

Regras de acessibilidade que este módulo respeita:

* O gráfico nunca é o único canal de informação. Cada função desenha algo
  que o jogo também anuncia por voz/leitor de tela e por som posicional
  (posição, volta, velocidade, item guardado, turbo/escudo/óleo).
* Contraste alto: texto branco ou dourado sobre azul-marinho quase preto,
  contornos escuros grossos em volta de karts, itens e logo, painéis de
  HUD praticamente opacos (alfa mínimo de 242).
* Cor nunca sozinha: cada item tem forma própria (raio, escudo, poça) e
  cada piloto tem padrão de pintura, número e desenho de capacete
  próprios (não só a cor), para daltonismo não apagar quem é quem. O
  jogador ainda ganha um marcador dourado acima do capacete.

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
    "KART_PATTERNS",
    "TRACK_THEMES",
    "ITEM_NAMES",
    "LOGO_SLOGAN",
    "LOGO_MIN_SLOGAN_SIZE",
    "shade",
    "lerp_color",
    "get_font",
    "draw_logo",
    "draw_logo_compact",
    "draw_symbol",
    "draw_icon",
    "draw_kart",
    "draw_item_box",
    "draw_item_icon",
    "draw_oil_puddle",
    "draw_hud_panel",
    "draw_background",
    "draw_hero_scene",
    "draw_choice_icon",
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
    "cyan_dark": (0, 105, 168),    # ciano p/ fundo claro      #0069A8
    "amber_dark": (168, 92, 0),    # CART p/ fundo claro       #A85C00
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

#: Padrão de pintura + capacete de cada piloto, na ordem de KART_COLORS.
#: É o que separa os pilotos sem depender da cor (daltonismo): desenho da
#: carroceria, desenho do capacete e o número (índice + 1) na traseira.
#: O azul do jogador e o turquesa do índice 7, por exemplo, se distinguem
#: pelo padrão (faixa central com chevrons dourados x faixas horizontais),
#: pelo capacete e pelos números 1 e 8.
KART_PATTERNS = [
    "faixa-central",   # 0 jogador: faixa branca + chevrons dourados
    "diagonal",        # 1 faixa diagonal branca
    "quadriculado",    # 2 banda quadriculada
    "bolinhas",        # 3 bolinhas brancas
    "faixas-duplas",   # 4 duas faixas verticais
    "ziguezague",      # 5 ziguezague branco
    "metade",          # 6 metade clara / metade cor
    "faixas-horizontais",  # 7 três faixas horizontais
    "contorno",        # 8 branco com contorno e faixa escura
    "chamas",          # 9 chamas brancas na traseira
]

#: Itens do jogo, nos nomes internos usados pela lógica da corrida.
ITEM_NAMES = ("turbo", "escudo", "oleo")

_ITEM_ALIASES = {
    "turbo": "turbo", "boost": "turbo", "cogumelo": "turbo",
    "escudo": "escudo", "shield": "escudo", "estrela": "escudo",
    "oleo": "oleo", "óleo": "oleo", "oil": "oleo", "banana": "oleo",
}

#: Frase de assinatura do logo.
LOGO_SLOGAN = "CORRIDA ACESSÍVEL PARA TODOS"

#: Tamanho mínimo (fonte nominal) do slogan. A freesansbold embutida
#: rende caixa-alta de ~metade do nominal, então 50 nominal = 25 px
#: reais de caixa-alta medidos no desenho. Abaixo disso o slogan é
#: omitido, nunca encolhido: slogan ilegível é pior que ausente.
LOGO_MIN_SLOGAN_SIZE = 50

# ---------------------------------------------------------------------------
# Temas das três pistas
# ---------------------------------------------------------------------------
# As chaves sky_top/sky_bottom/sun/sun_y/mountain/hill/grass/dirt/scenery/sea
# são as mesmas que o cliente já consome. As chaves novas (name, asphalt,
# rumble, accent, fog) completam o tema: asfalto e zebra em duas faixas
# alternadas, cor de destaque da pista e névoa do horizonte (usada para
# dessaturar as silhuetas distantes e para a faixa de névoa).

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


_FONT_CACHE = {}
_QUIT_HOOK_REGISTERED = False


def _invalidate_font_cache():
    """Descarta as fontes em cache (chamado no ``pygame.quit()``).

    Objetos ``pygame.font.Font`` criados numa sessão do pygame derrubam o
    processo (segfault) se forem usados depois de ``pygame.quit()`` +
    ``pygame.init()`` no mesmo processo. Por isso o cache é limpo no
    fechamento, via ``pygame.register_quit``, e não só quando alguém
    lembra de limpar na mão.
    """
    global _QUIT_HOOK_REGISTERED
    _FONT_CACHE.clear()
    _QUIT_HOOK_REGISTERED = False


def _pg():
    """Importa o pygame sob demanda (import preguiçoso) e garante init.

    Também mantém o cache de fontes válido entre sessões: registra a
    limpeza do cache no ``pygame.quit()`` e, se o módulo de fontes foi
    encerrado por fora (``pygame.font.quit()``), descarta o cache antes
    de reinicializar.
    """
    global _QUIT_HOOK_REGISTERED
    import pygame

    if not pygame.font.get_init() and _FONT_CACHE:
        # Fontes de uma sessão encerrada: reutilizar daria segfault.
        _FONT_CACHE.clear()
    if not pygame.get_init():
        pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    if not _QUIT_HOOK_REGISTERED:
        try:
            pygame.register_quit(_invalidate_font_cache)
        except Exception:
            pass
        _QUIT_HOOK_REGISTERED = True
    return pygame


def get_font(size, bold=True):
    """Fonte oficial do jogo, grande e legível, com cache seguro.

    É a fonte embutida do próprio pygame (``freesansbold.ttf``, pedida com
    ``pygame.font.SysFont(None, ...)``) — NÃO é uma fonte do sistema
    operacional. Ela viaja com o pygame no Windows e no Linux, então o
    jogo não baixa nem embute fonte de terceiros e renderiza igual nas
    duas plataformas. O cache é invalidado automaticamente no
    ``pygame.quit()`` (ver ``_invalidate_font_cache``).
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
    """Renderiza texto com contorno escuro (legível sobre qualquer fundo).

    O carimbo do contorno é circular (não quadrado) para não criar
    cantos serrilhados nas diagonais das letras.
    """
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
            if (dx or dy) and dx * dx + dy * dy <= pad * pad + pad:
                surface.blit(dark, (pad + dx, pad + dy))
    surface.blit(base, (pad, pad))
    return surface


# ---------------------------------------------------------------------------
# Símbolo: kart sobre a trajetória (v8)
# ---------------------------------------------------------------------------
# Silhueta espessa de kart de perfil sobre um arco único sob as rodas
# (ciano à esquerda, dourado à direita), desenhado em superamostragem
# e reduzido com smoothscale. Dois elementos no máximo em qualquer
# lockup: símbolo + nome.

_LOGO_VARIANTS = {
    # variante: (ETERNAL, CART, símbolo esq., símbolo dir., slogan, contorno)
    "color": (COLORS["white"], COLORS["gold"], COLORS["cyan"],
              COLORS["gold"], COLORS["text_soft"], COLORS["ink"]),
    "light": (COLORS["navy"], COLORS["amber_dark"], COLORS["cyan_dark"],
              COLORS["amber_dark"], COLORS["navy"], None),
    "mono": (COLORS["ink"], COLORS["ink"], COLORS["ink"],
             COLORS["ink"], COLORS["ink"], None),
    "reversed": (COLORS["white"], COLORS["white"], COLORS["white"],
                 COLORS["white"], COLORS["white"], None),
}
_LOGO_VARIANT_ALIASES = {
    "color": "color", "colorida": "color", "padrao": "color",
    "padrão": "color", "dark": "color", "escura": "color",
    "light": "light", "clara": "light", "claro": "light",
    "mono": "mono", "monocromatica": "mono", "monocromática": "mono",
    "reversed": "reversed", "reversa": "reversed", "reverso": "reversed",
    "mono-reversed": "reversed", "branca": "reversed",
}


def _logo_variant(variant):
    key = _LOGO_VARIANT_ALIASES.get(str(variant or "color").strip().lower(),
                                    "color")
    return key, _LOGO_VARIANTS[key]


def _symbol_surface(pygame, width, height, variant="color",
                    simplified=False):
    """Superfície transparente com o símbolo em ``width``x``height`` (v8).

    O símbolo é UM kart de perfil em silhueta espessa — capacete
    conectado ao tronco inclinado para a frente, braço até o volante,
    banco, chassi baixo e duas rodas separadas por um vão livre —
    sobre uma única trajetória curva sob as rodas (ciano à esquerda,
    dourada à direita). Não há mais volta infinita em argolas: a v7
    lia como bola amarela flutuando sobre óculos e sumia a 32 px.
    A trajetória é o "eternal" (a volta que continua) sem competir
    com o kart, que ocupa ~82% da altura e se lê a 32/64/128 px.
    """
    width, height = max(8, int(width)), max(6, int(height))
    variant_key, (_, _, left_color, right_color, _, _) = \
        _logo_variant(variant)
    ss = 6 if max(width, height) <= 72 else 4
    big_w, big_h = width * ss, height * ss
    surf = pygame.Surface((big_w, big_h), pygame.SRCALPHA)
    # Trajetória: arco único e grosso sob as rodas, pontas subindo
    # atrás e à frente do kart. Duas metades, sem cruzamento.
    arc_w = max(3, int(big_h * (0.105 if simplified else 0.085)))
    arc_box = pygame.Rect(big_w * 0.05, big_h * 0.66,
                          big_w * 0.90, big_h * 0.34)
    for start, end, color in ((178, 270, left_color),
                              (270, 362, right_color)):
        pygame.draw.arc(surf, color, arc_box,
                        math.radians(start), math.radians(end), arc_w)
    for angle, color in ((178, left_color), (362, right_color)):
        ex = arc_box.centerx + arc_box.width / 2 * math.cos(
            math.radians(angle))
        ey = arc_box.centery - arc_box.height / 2 * math.sin(
            math.radians(angle))
        pygame.draw.circle(surf, color, (int(ex), int(ey)), arc_w // 2)
    _draw_symbol_kart(pygame, surf, big_w, big_h, variant_key, simplified)
    return pygame.transform.smoothscale(surf, (width, height))


def _draw_symbol_kart(pygame, surf, big_w, big_h, variant_key, simplified):
    """Kart de perfil do símbolo: silhueta única e espessa (v8).

    Peças claras sobre o fundo escuro (nada de tronco azul-marinho
    invisível): carroceria ciano, macacão azul vivo, banco azul
    profundo com filete ciano, capacete branco de faixa dourada
    ESTREITA e viseira escura, rodas pretas com aro claro e cubo
    branco separadas por vão livre. Tronco inclinado para a frente,
    pescoço ligando capacete e ombro, braço grosso até a mão no
    volante. A 32 px restam capacete, tronco, chassi e duas rodas.
    """
    ink, white = COLORS["ink"], COLORS["white"]
    palettes = {
        # carroceria, contorno, capacete, banco, macacão, roda, aro, faixa
        "color": ((0, 170, 255), ink, white, (18, 52, 128),
                  (70, 140, 235), (10, 12, 20), (190, 215, 240),
                  COLORS["gold"]),
        "light": (COLORS["cyan_dark"], COLORS["navy"], COLORS["navy"],
                  COLORS["navy"], (36, 96, 210), ink, white,
                  COLORS["amber_dark"]),
        "mono": (ink, ink, ink, ink, ink, ink, white, white),
        "reversed": (white, white, white, white, white, white,
                     COLORS["navy"], COLORS["navy"]),
    }
    body, outline, helmet, seat, suit, wheel, rim, stripe = palettes.get(
        variant_key, palettes["color"])
    cx, ground = big_w / 2.0, big_h * 0.845
    ux, uy = big_h * 1.24, big_h * 0.64
    line = max(2, int(big_h * (0.045 if simplified else 0.036)))

    def pt(dx, dy):
        return (cx + ux * dx, ground + uy * dy)

    def shape(points, color, outline_w=None):
        pts = [pt(*q) for q in points]
        pygame.draw.polygon(surf, color, pts)
        if outline != color:
            pygame.draw.polygon(surf, outline, pts,
                                outline_w or line)

    # Banco alto atrás do tronco, base mergulhando no chassi.
    shape([(-0.56, -0.04), (-0.54, -0.62), (-0.44, -0.74),
           (-0.30, -0.70), (-0.24, -0.54), (-0.22, -0.04)], seat)
    if variant_key == "color":
        pygame.draw.line(surf, COLORS["cyan"], pt(-0.50, -0.58),
                         pt(-0.39, -0.69), max(2, int(big_h * 0.03)))
    # Tronco inclinado para a frente (ombro à frente do quadril).
    shape([(-0.38, -0.06), (-0.24, -0.58), (0.08, -0.68),
           (0.26, -0.42), (0.26, -0.06)], suit)
    if variant_key == "color" and not simplified:
        # Faixa do macacão separando tronco, banco e braço.
        pygame.draw.line(surf, white, pt(-0.20, -0.52), pt(0.16, -0.16),
                         max(2, int(big_h * 0.035)))
    # Pescoço/gola: capacete nunca flutua.
    shape([(-0.16, -0.54), (0.08, -0.56), (0.10, -0.74),
           (-0.12, -0.74)], suit)
    # Chassi baixo com nariz sobre a roda dianteira.
    shape([(-0.62, -0.20), (-0.48, -0.35), (0.14, -0.35),
           (0.44, -0.30), (0.64, -0.16), (0.66, -0.06),
           (0.24, -0.015), (-0.42, -0.015)], body)
    if not simplified and variant_key == "color":
        # Faixa superior clara do chassi (luz de cima), sem listras.
        shape([(-0.48, -0.35), (0.14, -0.35), (0.44, -0.30),
               (0.38, -0.24), (-0.40, -0.27)], (120, 220, 255),
              outline_w=1)
    # Braço grosso: ombro -> cotovelo -> mão no volante.
    arm_w = max(3, int(big_h * (0.135 if simplified else 0.115)))
    for p1, p2 in (((0.06, -0.54), (0.27, -0.37)),
                   ((0.27, -0.37), (0.45, -0.335))):
        pygame.draw.line(surf, outline, pt(*p1), pt(*p2), arm_w + line * 2)
        pygame.draw.line(surf, suit, pt(*p1), pt(*p2), arm_w)
        pygame.draw.circle(surf, suit, pt(*p2), arm_w // 2)
    # Volante: aro escuro com filete claro + coluna até o chassi.
    pygame.draw.line(surf, outline, pt(0.57, -0.10), pt(0.48, -0.32),
                     max(2, int(big_h * 0.06)))
    wheel_r = max(3, int(big_h * (0.095 if simplified else 0.085)))
    pygame.draw.circle(surf, outline, pt(0.48, -0.335), wheel_r)
    pygame.draw.circle(surf, rim, pt(0.48, -0.335), wheel_r,
                       max(2, int(big_h * 0.028)))
    pygame.draw.circle(surf, white if variant_key == 'color' else suit, pt(0.45, -0.335),
                       max(2, int(big_h * 0.05)))
    # Capacete grande, faixa estreita e viseira recortadas no círculo.
    helmet_c = pt(0.0, -0.86)
    helmet_r = big_h * (0.20 if simplified else 0.185)
    pygame.draw.circle(surf, helmet, helmet_c, int(helmet_r))
    hlayer = pygame.Surface((int(helmet_r * 2) + 2, int(helmet_r * 2) + 2),
                            pygame.SRCALPHA)
    hcx = hlayer.get_width() / 2.0

    def hpt(dx, dy):
        px, py = pt(dx, dy)
        return (px - helmet_c[0] + hcx, py - helmet_c[1] + hcx)

    pygame.draw.polygon(hlayer, stripe, [hpt(*q) for q in (
        (-0.045, -1.20), (-0.005, -1.20), (0.0, -0.52),
        (-0.04, -0.52))])
    visor_color = white if variant_key == "mono" else (
        COLORS["navy"] if variant_key == "reversed" else (38, 58, 92))
    pygame.draw.polygon(hlayer, visor_color, [hpt(*q) for q in (
        (0.045, -1.06), (0.18, -0.94), (0.18, -0.68),
        (0.045, -0.63))])
    mask = pygame.Surface(hlayer.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (hcx, hcx),
                       int(helmet_r))
    hlayer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surf.blit(hlayer, (helmet_c[0] - hcx, helmet_c[1] - hcx))
    if outline != helmet:
        # Contorno claro no fundo escuro: a viseira não apaga metade
        # do capacete (a "bola cortada" da v7).
        rim_color = (170, 200, 235) if variant_key == "color" else outline
        pygame.draw.circle(surf, rim_color, helmet_c, int(helmet_r), line)
    # Rodas separadas por vão livre, mesma linha de chão, aro claro
    # separando o pneu preto do fundo escuro em qualquer tamanho.
    for dx, radius in ((-0.42, 0.19 if simplified else 0.175),
                       (0.47, 0.16 if simplified else 0.145)):
        center = (cx + ux * dx, ground - big_h * radius)
        pygame.draw.circle(surf, wheel, center, int(big_h * radius))
        pygame.draw.circle(surf, rim, center, int(big_h * radius),
                           max(2, int(big_h * 0.032)))
        pygame.draw.circle(surf, rim, center,
                           max(2, int(big_h * radius * 0.42)))
        if outline != wheel:
            pygame.draw.circle(surf, outline, center,
                               int(big_h * radius * 0.42), line)


def draw_symbol(surface, rect, variant="color", simplified=None):
    """Desenha só o símbolo (kart sobre a trajetória) em ``rect``.

    É o lockup de símbolo isolado: ícone, avatar, favicon, marca d'água.
    ``variant`` é "color" (padrão), "light" (fundo claro), "mono" (tinta
    única escura) ou "reversed" (tinta única branca, para fundo escuro).
    ``simplified=None`` escolhe sozinho: até 64 px de largura usa a
    versão simplificada (traço mais grosso, menos detalhe),
    que continua legível a 32 e 16 px. O símbolo mantém a proporção
    2:1 e é centralizado no retângulo; deixe respiro de pelo menos 12%
    da largura em volta (ver IDENTIDADE_VISUAL.md).
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    width = rect.width
    height = min(rect.height, int(width * 0.62))
    if height < rect.height and rect.height < width * 0.62:
        height = rect.height
        width = int(height / 0.62)
    if simplified is None:
        simplified = width <= 64
    symbol = _symbol_surface(pygame, width, height, variant, simplified)
    surface.blit(symbol, (rect.centerx - width // 2,
                          rect.centery - height // 2))
    return pygame.Rect(rect.centerx - width // 2, rect.centery - height // 2,
                       width, height)


# ---------------------------------------------------------------------------
# Lettering do nome
# ---------------------------------------------------------------------------
# Sobre a freesansbold embutida do pygame, o lettering ganha dinâmica por
# código: inclinação para a frente (cisalhamento), extrusão escura
# deslocada, contorno suave em superamostragem e um corte de velocidade
# (paralelogramo ciano/dourado) sublinhando o nome como parte do próprio
# lettering. ETERNAL e CART têm exatamente o mesmo tamanho: o branco não
# some e o dourado não domina.

def _wordmark_surface(pygame, size, variant="color", stacked=False):
    """Superfície transparente com "ETERNAL CART" no tamanho ``size``.

    ``size`` é o tamanho nominal da fonte. Com ``stacked=True`` as duas
    palavras ficam uma sobre a outra (lockup quadrado). A largura real
    pode ser lida com ``get_width()`` para ajustar o layout.
    """
    _, (eternal_color, cart_color, left_color, right_color, _slogan,
        outline_color) = _logo_variant(variant)
    ss = 4
    font = get_font(int(size) * ss, bold=True)
    eternal = font.render("ETERNAL", True, eternal_color)
    cart = font.render("CART", True, cart_color)
    gap = int(size * ss * 0.20)
    pad = int(size * ss * 0.18)
    if stacked:
        content_w = max(eternal.get_width(), cart.get_width())
        content_h = eternal.get_height() + cart.get_height() \
            + int(size * ss * 0.06)
    else:
        content_w = eternal.get_width() + gap + cart.get_width()
        content_h = eternal.get_height()
    underline_h = max(3, int(size * ss * 0.07))
    big_w = content_w + pad * 2
    big_h = content_h + pad * 2 + underline_h * (2 if stacked else 1) \
        + int(size * ss * (0.13 if stacked else 0.08))
    surf = pygame.Surface((big_w, big_h), pygame.SRCALPHA)
    ink = outline_color if outline_color is not None else eternal_color
    extrusion = int(size * ss * 0.055)
    outline = int(size * ss * 0.045) if outline_color is not None else 0

    def place(word_surf, word_text, x, y, color):
        # ETERNAL e CART com o MESMO contorno e extrusão (v8): o halo
        # branco só no dourado fazia o nome parecer duas fontes/pesos
        # e sujava as bordas do CART.
        if outline or extrusion:
            dark = font.render(word_text, True, ink)
            # 16 carimbos em circulo bastam apos a reducao da
            # superamostragem (grade completa custava segundos).
            for step in range(16):
                angle = step * math.pi / 8
                surf.blit(dark, (x + int(math.cos(angle) * outline),
                                 y + extrusion
                                 + int(math.sin(angle) * outline)))
            surf.blit(dark, (x, y + extrusion))
        surf.blit(word_surf, (x, y))

    if stacked:
        place(eternal, "ETERNAL",
              pad + (content_w - eternal.get_width()) // 2, pad,
              eternal_color)
        place(cart, "CART", pad + (content_w - cart.get_width()) // 2,
              pad + eternal.get_height() + int(size * ss * 0.06), cart_color)
    else:
        place(eternal, "ETERNAL", pad, pad, eternal_color)
        place(cart, "CART", pad + eternal.get_width() + gap, pad, cart_color)
    # Régua-base da marca (v5): dois trechos retos, na mesma linha,
    # cada um exatamente sob a sua palavra (ciano sob ETERNAL, dourado
    # sob CART), com as pontas alinhadas às bordas do texto. Sem
    # inclinação do lettering e sem sublinhado solto: símbolo, nome e
    # régua formam um conjunto só, alinhado pela mesma grade.
    uy = pad + content_h + int(size * ss * 0.08)
    if stacked:
        ex = pad + (content_w - eternal.get_width()) // 2
        cx0 = pad + (content_w - cart.get_width()) // 2
        pygame.draw.rect(surf, left_color,
                         (ex, uy, eternal.get_width(), underline_h))
        pygame.draw.rect(surf, right_color,
                         (cx0, uy + underline_h + int(size * ss * 0.05),
                          cart.get_width(), underline_h))
    else:
        pygame.draw.rect(surf, left_color,
                         (pad, uy, eternal.get_width(), underline_h))
        pygame.draw.rect(surf, right_color,
                         (pad + eternal.get_width() + gap, uy,
                          cart.get_width(), underline_h))
    return pygame.transform.smoothscale(
        surf, (surf.get_width() // ss, surf.get_height() // ss))

def _fit_wordmark(pygame, max_width, max_size, variant, stacked=False):
    """Maior tamanho de fonte (até ``max_size``) cujo nome cabe na largura.

    O tamanho é escolhido pelas métricas da fonte (barato) e o nome é
    renderizado uma única vez, já no tamanho final.
    """
    size = max(14, int(max_size))
    while size > 14:
        font = get_font(size, bold=True)
        if stacked:
            content = max(font.size("ETERNAL")[0], font.size("CART")[0])
        else:
            content = font.size("ETERNAL")[0] + font.size("CART")[0] \
                + int(size * 0.20)
        # respiro lateral + inclinacao do lettering
        if content + int(size * 0.55) <= max_width:
            break
        size = int(size * max_width / (content + size * 0.55)) - 1
    return size, _wordmark_surface(pygame, size, variant, stacked)


def _slogan_surface(pygame, max_width, max_size, variant):
    """Slogan no maior tamanho que couber, ou ``None`` se for < 50 nominal (25 px reais).

    Regra dura da identidade: slogan nunca abaixo de
    ``LOGO_MIN_SLOGAN_SIZE`` e nunca reduzido por escala depois de
    renderizado. Se não couber legível, não entra.
    """
    _, (_e, _c, _l, _r, slogan_color, outline_color) = _logo_variant(variant)
    size = int(max_size)
    while size >= LOGO_MIN_SLOGAN_SIZE:
        font = get_font(size, bold=True)
        pad = 4 if outline_color is not None else 0
        if font.size(LOGO_SLOGAN)[0] + pad <= max_width:
            return _outlined_text(
                pygame, LOGO_SLOGAN, font, slogan_color,
                outline=outline_color,
                outline_width=2 if outline_color is not None else 0)
        size -= 1
    return None


def _logo_panel(pygame, surface, rect, variant_key):
    """Painel azul-marinho embutido atrás do logo (contraste sobre céu)."""
    radius = max(8, min(26, rect.height // 6))
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(panel, COLORS["navy"] + (248,), panel.get_rect(),
                     border_radius=radius)
    pygame.draw.rect(panel, (72, 122, 172) + (255,), panel.get_rect(), 2,
                     border_radius=radius)
    surface.blit(panel, rect.topleft)


def _resolve_panel(variant_key, panel):
    """``panel=None``: painel nas variantes p/ fundo escuro, sem nas claras."""
    if panel is not None:
        return bool(panel)
    return variant_key in ("color", "reversed")


def draw_logo_compact(surface, rect, subtitle=True, variant="color",
                      panel=None):
    """Lockup compacto horizontal: símbolo à esquerda, nome à direita.

    É o lockup das faixas largas e baixas — o menu principal
    (580x158) e a primeira abertura (500x154) na janela de 1024x720.
    Só símbolo + nome (dois elementos); o slogan entra embaixo do nome
    apenas se couber com caixa-alta de pelo menos 25 px reais
    (50 nominal), senão é omitido.
    ``panel=None`` (padrão) desenha o painel azul-marinho embutido nas
    variantes para fundo escuro, então o logo pode ir direto sobre o
    céu/nuvem/sol do fundo sem perder contraste; passe ``panel=False``
    sobre fundo já escuro, ou ``variant="light"`` sem painel sobre
    fundo claro. Tamanho mínimo recomendado: 300x84.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    variant_key, _ = _logo_variant(variant)
    if _resolve_panel(variant_key, panel):
        _logo_panel(pygame, surface, rect, variant_key)
    pad = max(4, int(min(rect.width, rect.height) * 0.04))
    inner = rect.inflate(-pad * 2, -pad * 2)
    symbol_w = int(min(inner.width * 0.36, inner.height / 0.62))
    symbol_w = max(36, symbol_w)
    gap = max(10, int(inner.height * 0.10))
    text_w = inner.width - symbol_w - gap
    # Nome dimensionado pela largura da coluna de texto e pela altura:
    # caixa-alta real medida ~38 px no lockup da primeira tela
    # (660x126), acima dos 28 px da pergunta — o logo domina.
    size, wordmark = _fit_wordmark(
        pygame, text_w, max(20, int(inner.height * 0.94)), variant)
    slogan = None
    if subtitle:
        slogan = _slogan_surface(
            pygame, text_w,
            min(64, max(LOGO_MIN_SLOGAN_SIZE, int(size * 0.48))), variant)
        # Só mantém o slogan se nome + slogan couberem na altura.
        if slogan is not None and \
                wordmark.get_height() + slogan.get_height() + 4 > inner.height:
            slogan = None
    text_x = inner.x + symbol_w + gap
    block_h = wordmark.get_height() + \
        (slogan.get_height() + 2 if slogan is not None else 0)
    text_y = inner.centery - block_h // 2
    # Base do símbolo alinhada à base do nome (régua/sublinhados):
    # um conjunto só, sem símbolo flutuando acima da linha do texto.
    symbol_h = int(symbol_w * 0.62)
    draw_symbol(surface, (inner.x, text_y + block_h - symbol_h,
                          symbol_w, symbol_h), variant=variant)
    surface.blit(wordmark, (text_x, text_y))
    if slogan is not None:
        surface.blit(slogan, (text_x + 4,
                              text_y + wordmark.get_height() + 2))
    return rect


def draw_logo(surface, rect, subtitle=True, variant="color", panel=None):
    """Desenha o logo do Eternal Cart dentro de ``rect``, adaptativo.

    Escolhe o lockup pela proporção do retângulo, para o logo nunca
    desmoronar no tamanho real de uso:

    * faixa larga e baixa (proporção >= 2,6 — menu 580x158, primeira
      tela 500x154): lockup compacto horizontal, símbolo ao lado do
      nome;
    * proporção intermediária (divulgação 1200x520, menu ilustrado
      800x330): lockup principal, símbolo sobre o nome;
    * quase quadrado (proporção < 1,25): símbolo sobre o nome em duas
      linhas (ETERNAL / CART).

    ``subtitle=True`` pede o slogan "CORRIDA ACESSÍVEL PARA TODOS", que
    só é desenhado se couber com caixa-alta de 25 px reais — abaixo
    disso ele é omitido, nunca encolhido. ``variant``: "color" (padrão),
    "light" (fundo claro, sem painel), "mono" (tinta escura única) e
    "reversed" (tinta branca única, fundo escuro). ``panel=None``
    (padrão) embute o painel azul-marinho nas variantes de fundo
    escuro, garantindo contraste sobre céu, nuvem e sol; o nome do
    jogo também é falado na abertura, então o logo nunca é a única
    apresentação do título. Tamanhos mínimos e respiro:
    IDENTIDADE_VISUAL.md, seção do sistema de lockups.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    variant_key, _ = _logo_variant(variant)
    aspect = rect.width / max(1, rect.height)
    if aspect >= 2.6:
        return draw_logo_compact(surface, rect, subtitle=subtitle,
                                 variant=variant, panel=panel)
    if _resolve_panel(variant_key, panel):
        _logo_panel(pygame, surface, rect, variant_key)
    pad = max(10, int(min(rect.width, rect.height) * 0.07))
    inner = rect.inflate(-pad * 2, -pad * 2)
    stacked = aspect < 1.25
    # Reserva vertical: símbolo ~34%, nome ~40%, slogan o resto.
    slogan = None
    if subtitle:
        slogan = _slogan_surface(
            pygame, inner.width, min(72, int(inner.height * 0.16)), variant)
    slogan_h = slogan.get_height() + int(inner.height * 0.03) \
        if slogan is not None else 0
    symbol_h = int((inner.height - slogan_h) * (0.36 if stacked else 0.50))
    symbol_w = int(min(inner.width * 0.46, symbol_h / 0.62))
    name_max_h = inner.height - slogan_h - symbol_h
    size_cap = int(name_max_h * (0.52 if stacked else 0.95))
    size, wordmark = _fit_wordmark(pygame, inner.width, size_cap, variant,
                                   stacked=stacked)
    if wordmark.get_height() > name_max_h and size > 16:
        size, wordmark = _fit_wordmark(
            pygame, int(inner.width * name_max_h / wordmark.get_height()),
            size, variant, stacked=stacked)
    block_h = symbol_h + wordmark.get_height() + slogan_h
    y = inner.centery - block_h // 2
    draw_symbol(surface, (inner.centerx - symbol_w // 2, y,
                          symbol_w, symbol_h), variant=variant)
    y += symbol_h
    surface.blit(wordmark, (inner.centerx - wordmark.get_width() // 2, y))
    y += wordmark.get_height()
    if slogan is not None:
        surface.blit(slogan, (inner.centerx - slogan.get_width() // 2,
                              y + int(inner.height * 0.03)))
    return rect


def draw_icon(surface, rect, simplified=None):
    """Ícone quadrado do jogo: kart + trajetória ocupando o quadro.

    Fundo azul-marinho de ponta a ponta, símbolo inclinado ocupando
    ~88% da largura (sem o vazio central do ícone antigo), moldura
    dourada e, a partir de 96 px, faixa quadriculada na base como
    assinatura de chegada. ``simplified=None`` usa a versão
    simplificada (símbolo mais grosso, sem régua nem moldura
    fina) em 48 px ou menos, para o ícone continuar legível a 32 e
    16 px. Para a janela do jogo, o cliente deve chamar
    ``pygame.display.set_icon`` com uma superfície desenhada aqui
    (ou com ``assets/icone-48.png``); ver IDENTIDADE_VISUAL.md.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    size = min(rect.width, rect.height)
    box = pygame.Rect(rect.centerx - size // 2, rect.centery - size // 2,
                      size, size)
    if simplified is None:
        simplified = size <= 48
    radius = max(2, int(size * 0.18)) if size >= 24 else 2
    pygame.draw.rect(surface, COLORS["navy"], box, border_radius=radius)
    # Símbolo ocupando o quadro (kart sobre a trajetória).
    symbol_w = int(size * 0.98)
    symbol = _symbol_surface(pygame, symbol_w * 3, int(symbol_w * 0.62) * 3,
                             "color", simplified)
    symbol = pygame.transform.smoothscale(
        symbol, (symbol.get_width() // 3, symbol.get_height() // 3))
    center_y = box.y + int(size * 0.44)
    surface.blit(symbol, (box.centerx - symbol.get_width() // 2,
                          center_y - symbol.get_height() // 2))
    if size >= 48:
        # Régua ciano/dourada na base (v8): o quadriculado fica só na
        # pista/linha de chegada, sem competir fora dela.
        rule_h = max(3, int(size * 0.045))
        inset = max(3, int(size * 0.09))
        rule_y = box.bottom - int(size * 0.10)
        pygame.draw.rect(surface, COLORS["cyan"],
                         (box.x + inset, rule_y,
                          (size - inset * 2) // 2, rule_h))
        pygame.draw.rect(surface, COLORS["gold"],
                         (box.centerx, rule_y,
                          (size - inset * 2) // 2, rule_h))
    if size >= 64:
        # Moldura fina ciano (sem quadriculado genérico nem dourado).
        pygame.draw.rect(surface, (72, 122, 172), box,
                         max(2, size // 64), border_radius=radius)
    return box


def draw_checkered_strip(surface, rect, rows=2, wave=0.0):
    """Faixa de bandeira quadriculada (preto e branco) dentro de ``rect``.

    ``wave`` (em pixels) ondula a faixa como bandeira ao vento; 0 = reta,
    ideal para a linha de chegada e para a base do ícone. A faixa é só
    enfeite: a chegada também é anunciada por voz e fanfarra.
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


# ---------------------------------------------------------------------------
# Kart (vista traseira, como na corrida pseudo-3D)
# ---------------------------------------------------------------------------
# Pilotos não são clones só de cor: cada índice de KART_COLORS tem padrão
# de pintura da carroceria, desenho de capacete e número traseiro
# próprios (KART_PATTERNS), então daltonismo não apaga quem é quem — o
# azul do jogador (faixa central, nº 1, marcador dourado) não se confunde
# com o turquesa (faixas horizontais, nº 8). O índice é inferido da cor
# quando ela é uma das oficiais; ``pilot_index``/``number``/``is_player``
# permitem forçar.

def _clip_layer(pygame, size, shape_points):
    """Camada transparente recortada por um polígono (padrões de pintura)."""
    mask = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), shape_points)
    return mask


def _apply_clip(pygame, layer, mask):
    layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return layer


def _paint_body_pattern(pygame, layer, index, color, box):
    """Padrão de pintura da carroceria de cada piloto (ver KART_PATTERNS)."""
    x0, y0, x1, y1 = box
    cx, w, h = (x0 + x1) // 2, x1 - x0, y1 - y0
    white, ink, gold = COLORS["white"], COLORS["ink"], COLORS["gold"]
    if index == 0:      # faixa central branca + chevrons dourados
        pygame.draw.rect(layer, white, (cx - w // 10, y0, w // 5, h))
        for i in range(2):
            yy = y0 + int(h * (0.16 + i * 0.72))
            pygame.draw.polygon(layer, gold, [
                (cx - w // 6, yy), (cx, yy - h // 7), (cx + w // 6, yy),
                (cx + w // 6, yy + h // 10), (cx, yy - h // 22),
                (cx - w // 6, yy + h // 10)])
    elif index == 1:    # faixa diagonal
        pygame.draw.polygon(layer, white, [
            (x0, y1), (x0 + w // 3, y1), (x1, y0), (x1 - w // 3, y0)])
    elif index == 2:    # banda quadriculada
        cell = max(4, w // 8)
        for row in range(2):
            for col in range(9):
                if (row + col) % 2 == 0:
                    pygame.draw.rect(layer, white,
                                     (x0 + col * cell,
                                      y0 + int(h * 0.34) + row * cell,
                                      cell, cell))
                else:
                    pygame.draw.rect(layer, ink,
                                     (x0 + col * cell,
                                      y0 + int(h * 0.34) + row * cell,
                                      cell, cell))
    elif index == 3:    # bolinhas
        r = max(3, w // 16)
        for row in range(3):
            for col in range(4):
                pygame.draw.circle(
                    layer, white,
                    (x0 + int(w * (0.16 + col * 0.23)) + (r if row % 2 else 0),
                     y0 + int(h * (0.24 + row * 0.28))), r)
    elif index == 4:    # faixas verticais duplas
        for frac in (0.30, 0.58):
            pygame.draw.rect(layer, white,
                             (x0 + int(w * frac), y0, w // 9, h))
    elif index == 5:    # ziguezague
        points = [(x0 + int(w * i / 6),
                   y0 + int(h * (0.30 if i % 2 else 0.58)))
                  for i in range(7)]
        pygame.draw.lines(layer, white, False, points, max(3, h // 6))
    elif index == 6:    # metade clara
        pygame.draw.rect(layer, white, (cx, y0, x1 - cx, h))
        pygame.draw.rect(layer, shade(color, 0.55), (x0, y0, cx - x0, h))
    elif index == 7:    # faixas horizontais
        for i in range(3):
            pygame.draw.rect(layer, white,
                             (x0, y0 + int(h * (0.16 + i * 0.30)), w,
                              max(3, h // 9)))
    elif index == 8:    # branco com faixa e contorno escuros
        pygame.draw.rect(layer, ink, (x0, y0 + int(h * 0.40), w, h // 5))
        pygame.draw.rect(layer, COLORS["red"],
                         (x0, y0 + int(h * 0.62), w, max(3, h // 10)))
    elif index == 9:    # chamas brancas subindo da traseira
        for i in range(5):
            fx = x0 + int(w * (0.10 + i * 0.20))
            pygame.draw.polygon(layer, white, [
                (fx - w // 14, y1), (fx, y0 + int(h * (0.18 + (i % 2) * 0.22))),
                (fx + w // 14, y1)])
    else:               # cor fora da paleta: faixa central simples
        pygame.draw.rect(layer, white, (cx - w // 12, y0, w // 6, h))


def _paint_helmet_pattern(pygame, layer, index, color, center, radius):
    """Desenho do capacete (vista de trás) de cada piloto."""
    cx, cy, r = center[0], center[1], radius
    white, ink, gold = COLORS["white"], COLORS["ink"], COLORS["gold"]
    if index == 0:
        pygame.draw.rect(layer, white, (cx - r // 4, cy - r, r // 2, r * 2))
        pygame.draw.rect(layer, gold, (cx - r, cy + r // 3, r * 2, r // 4))
    elif index == 1:
        pygame.draw.polygon(layer, white, [
            (cx - r, cy + r), (cx - r // 3, cy + r),
            (cx + r, cy - r), (cx + r // 3, cy - r)])
    elif index == 2:
        cell = max(3, r // 3)
        for row in range(2):
            for col in range(7):
                c = white if (row + col) % 2 == 0 else ink
                pygame.draw.rect(layer, c,
                                 (cx - r + col * cell,
                                  cy - cell // 2 + row * cell, cell, cell))
    elif index == 3:
        for dx, dy in ((-0.5, -0.4), (0.1, -0.65), (0.55, -0.1),
                       (-0.25, 0.25), (0.4, 0.5), (-0.6, 0.55)):
            pygame.draw.circle(layer, white,
                               (cx + int(r * dx), cy + int(r * dy)),
                               max(2, r // 6))
    elif index == 4:
        for frac in (-0.45, 0.18):
            pygame.draw.rect(layer, white,
                             (cx + int(r * frac), cy - r, r // 3, r * 2))
    elif index == 5:
        points = [(cx - r + int(2 * r * i / 6),
                   cy + int(r * (0.35 if i % 2 else -0.25)))
                  for i in range(7)]
        pygame.draw.lines(layer, white, False, points, max(3, r // 4))
    elif index == 6:
        pygame.draw.rect(layer, white, (cx, cy - r, r, r * 2))
    elif index == 7:
        for frac in (-0.55, 0.0, 0.55):
            pygame.draw.rect(layer, white,
                             (cx - r, cy + int(r * frac), r * 2, r // 4))
    elif index == 8:
        pygame.draw.rect(layer, ink, (cx - r // 4, cy - r, r // 2, r * 2))
        pygame.draw.rect(layer, COLORS["red"], (cx - r, cy + r // 2, r * 2,
                                                r // 4))
    elif index == 9:
        for i in range(4):
            fx = cx - r + int(2 * r * (i + 0.5) / 4)
            pygame.draw.polygon(layer, white, [
                (fx - r // 4, cy + r), (fx, cy - r // 3),
                (fx + r // 4, cy + r)])
    else:
        pygame.draw.rect(layer, white, (cx - r // 5, cy - r, r // 3, r * 2))
    # Respiros da nuca: dois pontinhos escuros, sem "faixa-boca".
    for side in (-1, 1):
        pygame.draw.circle(layer, ink, (cx + side * r // 2, cy + r * 2 // 3),
                           max(1, r // 9))


def draw_kart(surface, x, y, scale, color, name=None, tilt=0,
              turbo=False, shield=False, spin=False,
              pilot_index=None, number=None, is_player=None):
    """Desenha um kart em vista traseira 3/4, com piloto completo.

    ``x`` é o centro horizontal e ``y`` é o chão (base das rodas
    traseiras). ``scale=1.0`` desenha um kart de cerca de 205x175
    pixels; o kart do jogador usa ~1.0 e os oponentes encolhem com a
    distância. ``color`` é a cor da carroceria (ver ``KART_COLORS``).

    Anatomia legível (não é adesivo chapado): assento bucket alto com
    apoios laterais atrás do tronco, cinto sobre o macacão, braços
    articulados (ombro-cotovelo-mão) com as luvas agarrando o aro do
    volante — volante elíptico com raios, cubo, coluna e marcador
    superior —, capacete com viseira envolvente, pivôs laterais e
    queixeira, aerofólio ligado aos endplates e apoiado em suportes,
    rodas com volume (banda de rodagem, flanco, cubo com parafusos e
    brilho) e sombra de contato escura sob cada pneu traseiro. A luz
    vem de cima/direita (refletores do circuito): brilhos no topo e
    na direita, sombra embaixo e na esquerda, igual na cena hero.

    Identidade do piloto: se ``color`` for uma das cores oficiais (ou se
    ``pilot_index`` for passado), o kart ganha o padrão de pintura, o
    desenho de capacete e o número traseiro daquele piloto
    (``KART_PATTERNS``) — ninguém é identificado só pela cor. O jogador
    (índice 0, ou ``is_player=True``) ganha ainda um marcador dourado
    (seta para baixo) acima do capacete/plaquinha. ``number`` força o
    número exibido.

    ``tilt`` inclina o kart nas curvas (graus, -30 a 30; positivo =
    virando para a direita) sem girar a sombra no chão. ``turbo=True``
    acende chamas longas saindo dos escapamentos por cima do
    para-choque, sem oclusão; elas se estendem bem abaixo da linha do
    chão ``y``, então quem desenha numa superfície em cache precisa de
    margem inferior generosa (ver IDENTIDADE_VISUAL.md).
    ``shield=True`` desenha a bolha do escudo e ``spin`` gira o kart
    (``True`` ou o ângulo em graus) quando ele roda no óleo. ``name``
    mostra a plaquinha do piloto ancorada 8 px acima do capacete (não
    gira junto: continua legível).

    Antialiasing: o kart é desenhado em superamostragem (3x, ou 2x nos
    oponentes pequenos) e reduzido com ``smoothscale`` — inclusive a
    rotação de tilt/spin acontece na resolução alta, antes da redução.

    Todos esses estados também são anunciados por voz/som pelo jogo; o
    desenho é só a versão visual da mesma informação.
    """
    pygame = _pg()
    scale = max(0.05, float(scale))
    color = tuple(int(c) for c in color[:3])
    if pilot_index is None and color in KART_COLORS:
        pilot_index = KART_COLORS.index(color)
    if is_player is None:
        is_player = pilot_index == 0
    if number is None and pilot_index is not None:
        number = pilot_index + 1
    dark = shade(color, 0.55)
    mid_dark = shade(color, 0.78)
    light = shade(color, 1.32)
    ink = COLORS["ink"]
    # Superamostragem proporcional ao tamanho final: kart pequeno
    # ganha 3x; kart já grande (ex.: dentro da cena hero 2x) não
    # precisa de outra camada — a redução externa já suaviza.
    ss = 3 if scale < 0.9 else 2 if scale < 1.6 else 1
    s = scale * ss

    # Sombra de contato no chão: desenhada na superfície final, NUNCA
    # gira com o kart. Camadas: penumbra larga, núcleo sob a
    # carroceria e contato quase preto sob cada pneu traseiro — é o
    # que ancora o kart no asfalto em vez de flutuar como adesivo.
    shadow_w, shadow_h = int(248 * scale), int(46 * scale)
    shadow = pygame.Surface((shadow_w * ss, shadow_h * ss),
                            pygame.SRCALPHA)
    sw, sh = shadow.get_size()
    pygame.draw.ellipse(shadow, (0, 0, 0, 62), (0, sh * 0.18, sw, sh * 0.72))
    pygame.draw.ellipse(shadow, (0, 0, 0, 105),
                        (sw * 0.10, sh * 0.30, sw * 0.80, sh * 0.62))
    for side in (-1, 1):
        cxp = sw / 2 + side * 82 * s
        pygame.draw.ellipse(shadow, (0, 0, 0, 175),
                            (cxp - 30 * s, sh * 0.52, 60 * s, sh * 0.42))
    shadow = pygame.transform.smoothscale(shadow, (shadow_w, shadow_h))
    surface.blit(shadow, (int(x - shadow_w / 2), int(y - shadow_h * 0.58)))

    # Superfície temporária superamostrada para poder girar (spin/tilt)
    # sem serrilhar. Com turbo ganha margem inferior p/ as chamas.
    flame_len = 140 if turbo else 0
    pad_x, pad_top = 26, 30
    pad_bottom = flame_len + 10
    logical_w = int((196 + pad_x * 2) * scale)
    logical_h = int((196 + pad_top + pad_bottom) * scale)
    temp = pygame.Surface((logical_w * ss, logical_h * ss),
                          pygame.SRCALPHA)
    cx = temp.get_width() / 2.0
    ground = (196 + pad_top) * s

    def pt(dx, dy):
        return (cx + dx * s, ground + dy * s)

    def rect(dx, dy, w, h):
        return (cx + dx * s, ground + dy * s, w * s, h * s)

    def line(p1, p2, col, w):
        pygame.draw.line(temp, col, pt(*p1), pt(*p2),
                         max(1, int(w * s)))

    def poly(points, col, outline_w=0):
        pts = [pt(*p) for p in points]
        pygame.draw.polygon(temp, col, pts)
        if outline_w:
            pygame.draw.polygon(temp, ink, pts, max(1, int(outline_w * s)))

    def rrect(dx, dy, w, h, col, radius=6, outline_w=0):
        r = rect(dx, dy, w, h)
        pygame.draw.rect(temp, col, r,
                         border_radius=max(1, int(radius * s)))
        if outline_w:
            pygame.draw.rect(temp, ink, r, max(1, int(outline_w * s)),
                             border_radius=max(1, int(radius * s)))
        return r

    def circle(dx, dy, r, col, outline_w=0):
        pygame.draw.circle(temp, col, pt(dx, dy), max(1.0, r * s))
        if outline_w:
            pygame.draw.circle(temp, ink, pt(dx, dy), max(1.0, r * s),
                               max(1, int(outline_w * s)))

    # --- rodas dianteiras: menores, mais altas, dentro das traseiras,
    # parcialmente atrás dos sidepods (profundidade da vista 3/4).
    for side in (-1, 1):
        fx = side * 58
        rrect(fx - 13, -58, 26, 48, (20, 20, 27), radius=9, outline_w=3)
        rrect(fx - 8, -52, 16, 36, (38, 39, 48), radius=7)
        line((fx - 9, -56), (fx + 9, -56), (105, 110, 122), 3)
        circle(fx, -34, 6, (165, 170, 180), outline_w=2)
        circle(fx, -34, 2.6, ink)

    # --- convés dianteiro entre as rodas da frente (nariz do kart
    # aparecendo além do piloto, ligando volante e carroceria).
    poly([(-44, -36), (44, -36), (32, -60), (-32, -60)], mid_dark, 3)
    line((-30, -57), (30, -57), light, 3)

    # --- aerofólio: suportes saindo da carroceria, plano horizontal e
    # endplates verticais LIGADOS ao plano (nada flutuando solto). O
    # centro do plano fica atrás do assento/capacete, desenhados depois.
    for side in (-1, 1):
        line((side * 44, -60), (side * 68, -104), ink, 9)
        line((side * 44, -60), (side * 68, -104), (52, 56, 70), 5)
    rrect(-88, -124, 176, 17, dark, radius=6, outline_w=3)
    rrect(-88, -124, 176, 7, color, radius=4)
    line((-84, -122), (84, -122), light, 3)
    for side in (-1, 1):
        ex = side * 87 - (7 if side > 0 else -7)
        rrect(ex - 7, -137, 14, 50, color, radius=4, outline_w=3)
        rrect(ex - 7, -137, 14, 12, light, radius=4)
        rrect(ex - 3, -118, 6, 20, COLORS["white"], radius=3)

    # --- sidepods com boca de admissão escura e brilho no topo.
    for side in (-1, 1):
        pod = [(side * 28, -68), (side * 78, -56), (side * 82, -26),
               (side * 34, -18)]
        poly(pod, mid_dark, 3)
        poly([(side * 28, -68), (side * 78, -56), (side * 79, -46),
              (side * 32, -54)], color)
        line((side * 34, -64), (side * 74, -54), light, 3)
        rrect(side * 58 - 13, -48, 26, 17, (14, 16, 26), radius=6,
              outline_w=2)

    # --- rodas traseiras com volume: pneu, banda de rodagem com
    # sulcos, flanco interno deslocado (perspectiva), cubo com
    # parafusos, brilho de refletor no topo/direita e sombra embaixo.
    for side in (-1, 1):
        wx = side * 82
        rrect(wx - 23, -76, 46, 76, (15, 15, 21), radius=13, outline_w=3)
        # Flanco voltado ao centro, mais claro que a banda.
        rrect(wx - 17 - side * 3, -68, 34, 60, (34, 35, 44), radius=11)
        rrect(wx - 12 - side * 3, -62, 24, 48, (44, 45, 56), radius=9)
        # Sulcos diagonais da banda de rodagem.
        for i in range(5):
            ty = -70 + i * 14
            line((wx - 20, ty), (wx + 20, ty + 6), (58, 58, 68), 3)
        # Brilho no ombro do pneu (luz de cima/direita) e base escura.
        line((wx - 16, -73), (wx + 17, -73), (150, 158, 172), 4)
        line((wx + side * 20, -66), (wx + side * 20, -14),
             (92, 98, 112) if side > 0 else (30, 30, 38), 4)
        line((wx - 18, -5), (wx + 18, -5), (5, 5, 9), 6)
        # Cubo metálico com parafusos e centro na cor do kart.
        hub_x = wx - side * 3
        circle(hub_x, -38, 13, (198, 203, 213), outline_w=2)
        circle(hub_x, -38, 9, (140, 146, 158))
        for ang in range(0, 360, 72):
            circle(hub_x + 6.5 * math.cos(math.radians(ang)),
                   -38 + 6.5 * math.sin(math.radians(ang)), 1.8, ink)
        circle(hub_x, -38, 4.5, color, outline_w=1.5)

    # --- carroceria traseira com o padrão de pintura do piloto.
    body = [(-62, -14), (62, -14), (50, -80), (-50, -80)]
    poly(body, color)
    if scale >= 0.22:
        layer = pygame.Surface(temp.get_size(), pygame.SRCALPHA)
        _paint_body_pattern(pygame, layer, pilot_index, color,
                            (int(cx - 62 * s), int(ground - 80 * s),
                             int(cx + 62 * s), int(ground - 14 * s)))
        _apply_clip(pygame, layer,
                    _clip_layer(pygame, temp.get_size(),
                                [pt(*p) for p in body]))
        temp.blit(layer, (0, 0))
    # Sombreamento de volume: esquerda em sombra, direita iluminada.
    shade_layer = pygame.Surface(temp.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(shade_layer, (0, 0, 0, 58),
                        [pt(-62, -14), pt(-18, -14), pt(-24, -80),
                         pt(-50, -80)])
    pygame.draw.polygon(shade_layer, (255, 255, 255, 42),
                        [pt(24, -80), pt(50, -80), pt(62, -14),
                         pt(30, -14)])
    _apply_clip(pygame, shade_layer,
                _clip_layer(pygame, temp.get_size(),
                            [pt(*p) for p in body]))
    temp.blit(shade_layer, (0, 0))
    pygame.draw.polygon(temp, ink, [pt(*p) for p in body],
                        max(1, int(4 * s)))
    line((-46, -77), (46, -77), light, 4)

    # Difusor inferior com aletas e para-choque.
    poly([(-56, -8), (56, -8), (50, -28), (-50, -28)], (22, 24, 34), 3)
    for fx in (-36, -18, 0, 18, 36):
        line((fx, -26), (fx, -10), (70, 76, 92), 3)
    rrect(-80, -34, 160, 12, dark, radius=6, outline_w=3)
    line((-74, -32), (74, -32), light, 3)

    # Escapamentos metálicos dos dois lados da placa.
    exhausts = []
    for side in (-1, 1):
        ex, ey = side * 44, -44
        exhausts.append((ex, ey, side))
        circle(ex, ey, 11, (96, 99, 110), outline_w=2)
        circle(ex, ey, 7.5, (52, 54, 64))
        circle(ex, ey, 4.5, (12, 12, 18))
        line((ex - 7, ey - 8), (ex + 5, ey - 9), (205, 212, 222), 3)

    # Placa de número traseira (identidade sem depender da cor).
    circle(0, -48, 19, COLORS["white"],
           outline_w=4 if is_player else 3)
    if is_player:
        pygame.draw.circle(temp, COLORS["gold"], pt(0, -48),
                           max(1.0, 19 * s), max(1, int(4 * s)))
    if number is not None and scale >= 0.34:
        font = get_font(max(12, int(38 * min(scale, 1.2) * ss)), bold=True)
        label = font.render(str(number), True, ink)
        temp.blit(label, (cx - label.get_width() / 2,
                          ground - 48 * s - label.get_height() / 2))

    # --- assento bucket: casco alto atrás do tronco, apoios laterais
    # de cabeça/ombro e almofada interna. É o assento que separa o
    # piloto da carroceria (antes o tronco flutuava sobre o kart).
    rrect(-39, -130, 78, 66, (22, 26, 42), radius=16, outline_w=3)
    rrect(-32, -124, 64, 54, (34, 40, 62), radius=13)
    for side in (-1, 1):  # apoios laterais (headrest wings)
        rrect(side * 36 - 8, -136, 16, 34, (28, 33, 54), radius=8,
              outline_w=3)
        line((side * 42, -132), (side * 42, -106),
             (110, 150, 190) if side > 0 else (16, 19, 32), 3)
    line((-34, -127), (34, -127), (96, 130, 170), 3)

    # --- tronco do piloto (macacão na cor do kart, volume lateral).
    suit = shade(color, 0.60)
    rrect(-27, -118, 54, 50, suit, radius=15, outline_w=3)
    rrect(8, -118, 19, 50, shade(color, 1.05), radius=12)
    rrect(-27, -118, 15, 50, shade(color, 0.62), radius=12)
    rrect(-6, -118, 12, 44, COLORS["white"], radius=5)
    # Cinto de segurança: alças dos ombros à fivela central.
    for side in (-1, 1):
        line((side * 17, -114), (side * 4, -80), ink, 9)
        line((side * 17, -114), (side * 4, -80), (30, 34, 52), 6)
    rrect(-7, -86, 14, 11, (170, 176, 188), radius=3, outline_w=2)
    circle(0, -80.5, 2.6, COLORS["gold"], outline_w=1)

    # --- coluna e volante: aro elíptico à frente do tronco, raios,
    # cubo e marcador dourado no topo do aro.
    line((0, -68), (0, -90), ink, 10)
    line((0, -68), (0, -90), (70, 76, 90), 6)
    wheel_rect = rect(-38, -112, 76, 42)
    pygame.draw.ellipse(temp, ink, wheel_rect, max(1, int(9 * s)))
    pygame.draw.ellipse(temp, (38, 42, 56), wheel_rect,
                         max(1, int(6 * s)))
    pygame.draw.arc(temp, (150, 170, 195), wheel_rect,
                    math.radians(25), math.radians(155),
                    max(1, int(3 * s)))
    line((-31, -91), (31, -91), (38, 42, 56), 7)
    line((0, -91), (0, -74), (38, 42, 56), 7)
    circle(0, -91, 8.5, (52, 57, 72), outline_w=2)
    circle(0, -91, 3.5, COLORS["gold"], outline_w=1)
    rrect(-4, -115, 8, 9, COLORS["gold"], radius=3, outline_w=1.5)

    # --- braços articulados até as mãos NO aro do volante: ombro ->
    # cotovelo para fora -> antebraço -> luva agarrando o aro às
    # 9h/3h. Contorno escuro por baixo, manga do macacão por cima,
    # punho branco e luva com dedos sobre o aro.
    for side in (-1, 1):
        shoulder = (side * 22, -108)
        elbow = (side * 45, -99)
        hand = (side * 35, -91)
        for p1, p2 in ((shoulder, elbow), (elbow, hand)):
            line(p1, p2, ink, 17)
        for p1, p2 in ((shoulder, elbow), (elbow, hand)):
            line(p1, p2, suit, 12)
        line((side * 40, -95), hand, COLORS["white"], 11)  # punho
        circle(elbow[0], elbow[1], 7.5, shade(color, 0.72),
               outline_w=2)
        circle(hand[0], hand[1], 10, COLORS["white"], outline_w=2.5)
        for f in (-5, 0, 5):  # dedos fechados sobre o aro
            line((hand[0] + f * 0.7, hand[1] - 8),
                 (hand[0] + f * 0.7, hand[1] - 1), (150, 160, 178), 2.5)

    # --- capacete com viseira envolvente, pivôs, queixeira e brilho.
    helmet_r = 30
    helmet_c = (0, -144)
    circle(helmet_c[0], helmet_c[1], helmet_r, color)
    if scale >= 0.22:
        layer = pygame.Surface(temp.get_size(), pygame.SRCALPHA)
        _paint_helmet_pattern(
            pygame, layer, pilot_index, color,
            (int(pt(*helmet_c)[0]), int(pt(*helmet_c)[1])),
            int(helmet_r * s))
        mask = pygame.Surface(temp.get_size(), pygame.SRCALPHA)
        pygame.draw.circle(mask, (255, 255, 255, 255), pt(*helmet_c),
                           helmet_r * s)
        _apply_clip(pygame, layer, mask)
        temp.blit(layer, (0, 0))
    # Volume: sombra embaixo/esquerda, luz de refletor em cima/direita.
    vol = pygame.Surface(temp.get_size(), pygame.SRCALPHA)
    pygame.draw.ellipse(vol, (0, 0, 0, 66),
                        rect(-30, -132, 42, 34))
    pygame.draw.ellipse(vol, (255, 255, 255, 52),
                        rect(2, -172, 34, 30))
    mask = pygame.Surface(temp.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), pt(*helmet_c),
                       helmet_r * s)
    _apply_clip(pygame, vol, mask)
    temp.blit(vol, (0, 0))
    # Viseira: faixa escura curva abraçando a frente do capacete, com
    # reflexo ciano diagonal — lê "piloto" mesmo de costas 3/4.
    visor = [(-29, -150), (-14, -156), (14, -156), (29, -150),
             (27, -136), (12, -132), (-12, -132), (-27, -136)]
    poly(visor, (16, 24, 44), outline_w=2.5)
    poly([(-20, -152), (-6, -154), (-14, -136), (-24, -138)],
         (90, 190, 235))
    line((-26, -149), (26, -149), (190, 230, 250), 2.5)
    for side in (-1, 1):  # pivôs laterais da viseira
        circle(side * 28, -143, 4.5, (60, 66, 82), outline_w=1.5)
        circle(side * 28, -143, 1.8, COLORS["gold"])
    # Queixeira e borda inferior do capacete.
    pygame.draw.arc(temp, shade(color, 0.6),
                    rect(-28, -146, 56, 44),
                    math.radians(205), math.radians(335),
                    max(1, int(7 * s)))
    pygame.draw.circle(temp, ink, pt(*helmet_c), helmet_r * s,
                       max(1, int(3 * s)))
    pygame.draw.arc(temp, light, rect(-30, -174, 60, 60),
                    math.radians(30), math.radians(120),
                    max(1, int(4 * s)))

    # Bolha do escudo em volta do kart (as chamas vêm depois, por cima).
    if shield:
        bubble = pygame.Surface((int(248 * s), int(210 * s)),
                                pygame.SRCALPHA)
        pygame.draw.ellipse(bubble, COLORS["cyan"] + (40,),
                            bubble.get_rect())
        pygame.draw.ellipse(bubble, COLORS["cyan_light"] + (205,),
                            bubble.get_rect(), max(1, int(4 * s)))
        pygame.draw.arc(bubble, (255, 255, 255, 220),
                        bubble.get_rect().inflate(-int(28 * s),
                                                  -int(28 * s)),
                        math.radians(40), math.radians(130),
                        max(1, int(5 * s)))
        temp.blit(bubble, pt(-124, -196))

    # Chamas do turbo: longas, largas, em camadas, desenhadas por
    # último a partir dos escapamentos — nada as oclui.
    if turbo:
        for ex, ey, side in exhausts:
            tip_x = ex + side * 26
            for frac, flame_color in ((1.0, COLORS["orange"]),
                                      (0.68, COLORS["gold"]),
                                      (0.40, (255, 246, 195))):
                half_w = 19 * frac
                length = flame_len * (0.72 + 0.28 * frac)
                poly([(ex - half_w, ey + 4),
                      (ex - half_w * 0.55, ey + length * 0.45),
                      (ex - half_w * 0.85, ey + length * 0.62),
                      (tip_x, ey + length),
                      (ex + half_w * 0.85, ey + length * 0.62),
                      (ex + half_w * 0.55, ey + length * 0.45),
                      (ex + half_w, ey + 4)], flame_color)

    # Giro (óleo) e inclinação (curva): gira só o kart, não a sombra.
    # A rotação é na resolução superamostrada; só depois reduz.
    spin_angle = 0.0
    if spin is True:
        spin_angle = 28.0
    elif spin:
        spin_angle = float(spin)
    angle = spin_angle + max(-30.0, min(30.0, float(tilt))) * 0.45
    helmet_top_temp = (cx, ground - 174 * s)
    if angle:
        rotated = pygame.transform.rotate(temp, angle)
        rotated = pygame.transform.smoothscale(
            rotated, (max(1, rotated.get_width() // ss),
                      max(1, rotated.get_height() // ss)))
        center = (int(x), int(y - ((196 + pad_top) * scale
                                   - logical_h / 2)))
        dest = rotated.get_rect(center=center)
        surface.blit(rotated, dest)
        rad = math.radians(angle)
        dx = (helmet_top_temp[0] - temp.get_width() / 2) / ss
        dy = (helmet_top_temp[1] - temp.get_height() / 2) / ss
        helmet_top = (center[0] + dx * math.cos(rad) + dy * math.sin(rad),
                      center[1] - dx * math.sin(rad) + dy * math.cos(rad))
        hdx = (cx - temp.get_width() / 2) / ss
        hdy = (ground - 144 * s - temp.get_height() / 2) / ss
        helmet_x = center[0] + hdx * math.cos(rad) + hdy * math.sin(rad)
    else:
        small = pygame.transform.smoothscale(temp, (logical_w, logical_h))
        surface.blit(small, (int(x - logical_w / 2),
                             int(y - (196 + pad_top) * scale)))
        helmet_top = (x, y - 174 * scale)
        helmet_x = x

    # Plaquinha com o nome, ancorada 8 px acima do capacete.
    plate_top = helmet_top[1]
    if name and scale >= 0.32:
        font = get_font(max(13, int(24 * min(scale, 1.15))), bold=True)
        label = _outlined_text(pygame, str(name)[:18], font,
                               COLORS["white"], outline_width=2)
        plate_w = label.get_width() + 16
        plate_h = label.get_height() + 8
        plate = pygame.Surface((plate_w * 2, plate_h * 2),
                               pygame.SRCALPHA)
        pygame.draw.rect(plate, COLORS["navy"] + (242,), plate.get_rect(),
                         border_radius=16)
        pygame.draw.rect(plate,
                         COLORS["gold"] if is_player else color,
                         plate.get_rect(), 6 if is_player else 4,
                         border_radius=16)
        plate = pygame.transform.smoothscale(plate, (plate_w, plate_h))
        plate.blit(label, (8, 4))
        plate_y = int(helmet_top[1] - 8 - plate_h)
        surface.blit(plate, (int(helmet_x - plate_w / 2), plate_y))
        plate_top = plate_y

    # Marcador do jogador: seta dourada apontando para o capacete,
    # desenhada superamostrada p/ não serrilhar.
    if is_player and scale >= 0.30:
        marker_w = max(10, int(30 * scale))
        marker_h = max(8, int(20 * scale))
        marker_y = int(plate_top - 6 - marker_h)
        marker = pygame.Surface((marker_w * 3, marker_h * 3),
                                pygame.SRCALPHA)
        points = [(2, 2), (marker_w * 3 - 2, 2),
                  (marker_w * 1.5, marker_h * 3 - 2)]
        pygame.draw.polygon(marker, COLORS["gold"], points)
        pygame.draw.polygon(marker, ink, points, max(2, int(3 * scale * 3)))
        marker = pygame.transform.smoothscale(marker, (marker_w, marker_h))
        surface.blit(marker, (int(helmet_x - marker_w / 2), marker_y))



# ---------------------------------------------------------------------------
# Itens: caixa, ícones (turbo / escudo / óleo) e poça de óleo
# ---------------------------------------------------------------------------

def _blob_points(cx, cy, rx, ry, seed=0, lobes=9):
    """Contorno irregular de poça (nunca uma elipse perfeita de OVNI)."""
    points = []
    for i in range(lobes * 3):
        angle = 2 * math.pi * i / (lobes * 3)
        wobble = 1.0 + 0.20 * math.sin(angle * 3 + seed * 1.7) \
            + 0.13 * math.sin(angle * 5 + seed * 0.6) \
            + 0.07 * math.cos(angle * 8 + seed)
        points.append((cx + math.cos(angle) * rx * wobble,
                       cy + math.sin(angle) * ry * wobble))
    return points


def draw_oil_puddle(surface, rect, seed=0):
    """Poça de óleo irregular dentro de ``rect`` (a que fica na pista).

    Contorno com lobos (nada de elipse perfeita), corpo escuro com
    borda roxa, brilho oleoso em arco e bolhinhas. ``seed`` varia o
    formato entre poças. A poça também é avisada por voz e som
    posicional; o desenho é só a versão visual. O cliente deve usar
    esta função em vez de desenhar elipses próprias.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    cx, cy = rect.centerx, rect.centery
    rx, ry = rect.width * 0.42, rect.height * 0.40
    points = _blob_points(cx, cy, rx, ry, seed)
    pygame.draw.polygon(surface, COLORS["purple"], points)
    inner = _blob_points(cx, cy, rx * 0.90, ry * 0.84, seed)
    pygame.draw.polygon(surface, COLORS["oil"], inner)
    # Brilho oleoso: arco claro deslocado, seguindo o contorno.
    shine = _blob_points(cx - rx * 0.18, cy - ry * 0.22,
                         rx * 0.55, ry * 0.42, seed + 2)
    pygame.draw.polygon(surface, (86, 70, 150), shine)
    core = _blob_points(cx - rx * 0.30, cy - ry * 0.34,
                        rx * 0.30, ry * 0.22, seed + 4)
    pygame.draw.polygon(surface, COLORS["cyan_light"], core)
    for dx, dy, r in ((0.45, 0.25, 0.07), (-0.55, 0.35, 0.055),
                      (0.15, -0.45, 0.045)):
        pygame.draw.circle(surface, COLORS["cyan_light"],
                           (cx + int(rx * dx), cy + int(ry * dy)),
                           max(1, int(rx * r)))
    return rect


def draw_item_box(surface, x, y=None, size=None, pulse=0.0):
    """Desenha a caixa de item dourada com "?" (a que fica na pista).

    Chamada usual: ``draw_item_box(surface, centro_x, centro_y, tamanho)``.
    Também aceita ``draw_item_box(surface, rect)``. A caixa ocupa quase
    todo o ``size`` (bem maior que a antiga em relação ao espaço), com
    sombra no chão e halo suave em degradê (sem o disco chapado).
    ``pulse`` (0 a 1) anima o halo; passe ``(tempo % 1)`` para pulsar.
    """
    pygame = _pg()
    if y is None and size is None:  # rect
        rect = _rect(pygame, x)
        cx, cy, size = rect.centerx, rect.centery, min(rect.width, rect.height)
    else:
        cx, cy = int(x), int(y)
        size = int(size or 56)
    size = max(12, size)
    ink = COLORS["ink"]

    # Halo suave: círculos concêntricos de alfa decrescente.
    glow_r = int(size * (0.78 + 0.10 * math.sin(float(pulse) * math.pi * 2)))
    glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
    for i in range(16, 0, -1):
        radius = int(glow_r * i / 16)
        alpha = int(4 + (16 - i) * 4)
        pygame.draw.circle(glow, COLORS["gold"] + (alpha,),
                           (glow_r, glow_r), radius)
    surface.blit(glow, (cx - glow_r, cy - glow_r))

    # Sombra no chão sob a caixa.
    shadow = pygame.Surface((int(size * 1.05), max(4, int(size * 0.24))),
                            pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 120), shadow.get_rect())
    surface.blit(shadow, (cx - shadow.get_width() // 2,
                          cy + int(size * 0.40)))

    # Cubo pseudo-3D grande: frente ocupa ~86% do size.
    front_size = int(size * 0.86)
    depth = max(3, int(size * 0.16))
    front = pygame.Rect(cx - front_size // 2 - depth // 2,
                        cy - front_size // 2 + depth // 2,
                        front_size, front_size)
    top = [(front.left, front.top), (front.left + depth, front.top - depth),
           (front.right + depth, front.top - depth), (front.right, front.top)]
    side = [(front.right, front.top),
            (front.right + depth, front.top - depth),
            (front.right + depth, front.bottom - depth),
            (front.right, front.bottom)]
    pygame.draw.polygon(surface, (255, 220, 105), top)
    pygame.draw.polygon(surface, COLORS["gold_dark"], side)
    pygame.draw.rect(surface, COLORS["gold"], front,
                     border_radius=max(2, size // 10))
    # Brilho diagonal na frente.
    pygame.draw.polygon(surface, (255, 224, 130), [
        (front.left, front.bottom), (front.left + front_size // 3, front.top),
        (front.left + front_size // 2, front.top),
        (front.left + front_size // 5, front.bottom)])
    for shape in (top, side):
        pygame.draw.polygon(surface, ink, shape, max(2, size // 24))
    pygame.draw.rect(surface, ink, front, max(2, size // 20),
                     border_radius=max(2, size // 10))
    # Fita vermelha cruzada e o "?" bem grande.
    ribbon_w = max(4, size // 7)
    pygame.draw.rect(surface, COLORS["red"],
                     (front.centerx - ribbon_w // 2, front.top,
                      ribbon_w, front.height))
    pygame.draw.rect(surface, COLORS["red"],
                     (front.left, front.centery - ribbon_w // 2,
                      front.width, ribbon_w))
    font = get_font(max(12, int(size * 0.80)), bold=True)
    mark = _outlined_text(pygame, "?", font, COLORS["white"],
                          outline_width=max(2, size // 24))
    surface.blit(mark, (front.centerx - mark.get_width() // 2,
                        front.centery - mark.get_height() // 2))


def draw_item_icon(surface, rect, item, panel=True):
    """Desenha o ícone de um item dentro de ``rect``.

    ``item`` é "turbo", "escudo" ou "oleo" (apelidos "boost", "shield" e
    "oil" também funcionam). ``None`` ou texto desconhecido desenha o
    espaço vazio com "?". Cada item tem forma e cor próprias — raio
    dourado, escudo ciano, poça irregular roxa escura — para não
    depender só da cor. Com ``panel=True`` (padrão) entra o fundo
    azul-marinho opaco de alto contraste do espaço de item do HUD.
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
        # Poça irregular com respingos — sem gota-pin, sem elipse-OVNI.
        draw_oil_puddle(surface,
                        (cx - int(size * 0.46), cy - int(size * 0.20),
                         int(size * 0.92), int(size * 0.72)), seed=3)
        for dx, dy, r in ((-0.34, -0.30, 0.055), (0.30, -0.36, 0.07),
                          (0.02, -0.42, 0.045)):
            pygame.draw.circle(surface, COLORS["purple"],
                               (cx + int(size * dx), cy + int(size * dy)),
                               max(2, int(size * r)))
            pygame.draw.circle(surface, COLORS["cyan_light"],
                               (cx + int(size * dx) - 2,
                                cy + int(size * dy) - 2),
                               max(1, int(size * r * 0.4)))
    else:
        font = get_font(max(14, int(size * 0.62)), bold=True)
        mark = _outlined_text(pygame, "?", font, COLORS["text_soft"],
                              outline_width=2)
        surface.blit(mark, (cx - mark.get_width() // 2,
                            cy - mark.get_height() // 2))


# ---------------------------------------------------------------------------
# Painel do HUD
# ---------------------------------------------------------------------------

def draw_hud_panel(surface, rect, title=None, alpha=248, border=None):
    """Painel do HUD/menus: azul-marinho opaco, borda ciano discreta.

    O painel é praticamente opaco por regra de contraste: ``alpha`` é
    limitado ao mínimo de 242, mesmo se o cliente pedir menos — texto
    de HUD/menu nunca fica sobre céu/grama vazando pelo painel.
    ``title`` opcional entra em caixa alta no topo do painel. O texto de
    verdade (posição, volta, velocidade, item) o cliente desenha por
    cima com ``get_font`` — e o mesmo conteúdo é falado pela voz.
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    alpha = 255  # painel opaco: nada vaza atrás de texto (v5)
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    radius = max(6, min(22, rect.height // 5))
    pygame.draw.rect(panel, COLORS["navy"] + (alpha,),
                     panel.get_rect(), border_radius=radius)
    pygame.draw.rect(panel, (border or (72, 122, 172)) + (255,),
                     panel.get_rect(), 3, border_radius=radius)
    surface.blit(panel, rect.topleft)
    if title:
        font = get_font(max(14, min(30, rect.height // 3)), bold=True)
        text = _outlined_text(pygame, str(title).upper(), font,
                              COLORS["gold"], outline_width=2)
        surface.blit(text, (rect.centerx - text.get_width() // 2,
                            rect.y + 6))
    return rect


# ---------------------------------------------------------------------------
# Fundo das pistas
# ---------------------------------------------------------------------------
# Horizonte baixo e dessaturado (silhuetas misturadas à névoa do tema),
# céu em degradê linha a linha sem banding, e cada pista com sua
# assinatura: Vale do Eco com árvores variadas e arbustos, Serra da
# Neblina com picos e faixas de neblina, Circuito do Farol com farol de
# verdade (torre listrada, luz e feixe) e mar com costa de areia.
# Nenhuma placa fixa de seta: direção de curva é informação da corrida
# (voz/som), não enfeite permanente apontando sempre para o mesmo lado.

def _draw_scenery(surface, kind, x, ground_y, size, color, variant=0):
    """Silhueta de cenário: árvore, pinheiro, palmeira, arbusto ou pedra."""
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
        lean = 1 if variant % 2 else -1
        top = (x + lean * size // 5, ground_y - size)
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
    elif kind == "bush":
        for dx, dy, r in ((0, -0.22, 0.30), (-0.30, -0.12, 0.22),
                          (0.30, -0.12, 0.22)):
            pygame.draw.circle(surface, shade(color, 1.08),
                               (x + int(size * dx), ground_y + int(size * dy)),
                               max(3, int(size * r)))
    elif kind == "rock":
        pygame.draw.polygon(surface, (120, 122, 130), [
            (x - size // 2, ground_y), (x - size // 4, ground_y - size // 2),
            (x + size // 5, ground_y - int(size * 0.62)),
            (x + size // 2, ground_y)])
        pygame.draw.polygon(surface, (150, 152, 160), [
            (x - size // 4, ground_y - size // 2),
            (x + size // 5, ground_y - int(size * 0.62)),
            (x + size // 8, ground_y - size // 4)])
    else:  # tree: copa varia com a variante (redonda, alta, dupla)
        pygame.draw.rect(surface, trunk,
                         (x - size // 13, ground_y - size // 3,
                          max(2, size // 7), size // 3))
        if variant % 3 == 1:
            blobs = ((0, -0.85, 0.30), (-0.22, -0.58, 0.26),
                      (0.22, -0.58, 0.26), (0, -0.45, 0.30))
        elif variant % 3 == 2:
            blobs = ((-0.30, -0.62, 0.30), (0.30, -0.72, 0.34),
                     (0, -0.42, 0.28))
        else:
            blobs = ((0, -0.72, 0.36), (-0.28, -0.52, 0.27),
                      (0.28, -0.52, 0.27))
        for dx, dy, r in blobs:
            pygame.draw.circle(surface, color,
                               (x + int(size * dx), ground_y + int(size * dy)),
                               max(3, int(size * r)))
        pygame.draw.circle(surface, shade(color, 1.18),
                           (x - size // 8, ground_y - int(size * 0.78)),
                           max(2, int(size * 0.16)))


def _draw_lighthouse(surface, x, ground_y, height, offset):
    """Farol de verdade: torre listrada, galeria, luz acesa e feixe."""
    pygame = _pg()
    h = max(40, int(height))
    w = max(14, int(h * 0.20))
    # Feixe de luz varrendo devagar com o offset (paralaxe da corrida).
    beam_angle = math.sin(offset * 0.004) * 0.35
    lamp = (x, ground_y - h)
    for spread, alpha in ((0.16, 34), (0.09, 52)):
        length = h * 2.6
        points = [lamp,
                  (lamp[0] + math.cos(math.pi + beam_angle - spread) * length,
                   lamp[1] + math.sin(math.pi + beam_angle - spread) * length),
                  (lamp[0] + math.cos(math.pi + beam_angle + spread) * length,
                   lamp[1] + math.sin(math.pi + beam_angle + spread) * length)]
        beam = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        pygame.draw.polygon(beam, (255, 240, 180, alpha), points)
        surface.blit(beam, (0, 0))
    # Torre afunilada com listras vermelhas e brancas.
    stripes = 5
    for i in range(stripes):
        y0 = ground_y - int(h * 0.82 * i / stripes)
        y1 = ground_y - int(h * 0.82 * (i + 1) / stripes)
        w0 = w * (1.0 - 0.35 * i / stripes)
        w1 = w * (1.0 - 0.35 * (i + 1) / stripes)
        color = COLORS["red"] if i % 2 == 0 else COLORS["white"]
        pygame.draw.polygon(surface, color, [
            (x - w0 / 2, y0), (x + w0 / 2, y0),
            (x + w1 / 2, y1), (x - w1 / 2, y1)])
    pygame.draw.polygon(surface, COLORS["ink"], [
        (x - w / 2, ground_y), (x + w / 2, ground_y),
        (x + w * 0.325, ground_y - int(h * 0.82)),
        (x - w * 0.325, ground_y - int(h * 0.82))], 2)
    # Janelinhas e porta.
    pygame.draw.rect(surface, COLORS["ink"],
                     (x - w // 8, ground_y - int(h * 0.16), w // 4,
                      int(h * 0.16)), border_radius=3)
    for frac in (0.38, 0.62):
        pygame.draw.rect(surface, (40, 50, 80),
                         (x - w // 10, ground_y - int(h * frac),
                          max(3, w // 5), max(4, int(h * 0.07))))
    # Galeria, lanterna acesa e telhado.
    gallery_y = ground_y - int(h * 0.82)
    pygame.draw.rect(surface, COLORS["ink"],
                     (x - w // 2, gallery_y - int(h * 0.035), w,
                      max(3, int(h * 0.035))))
    lamp_h = int(h * 0.11)
    pygame.draw.rect(surface, (255, 236, 150),
                     (x - w // 4, gallery_y - lamp_h, w // 2, lamp_h))
    pygame.draw.rect(surface, COLORS["ink"],
                     (x - w // 4, gallery_y - lamp_h, w // 2, lamp_h), 2)
    pygame.draw.polygon(surface, COLORS["red"], [
        (x - w // 2, gallery_y - lamp_h), (x + w // 2, gallery_y - lamp_h),
        (x, gallery_y - lamp_h - int(h * 0.09))])
    glow = pygame.Surface((int(h * 0.55), int(h * 0.55)), pygame.SRCALPHA)
    pygame.draw.circle(glow, (255, 240, 180, 46),
                       (glow.get_width() // 2, glow.get_height() // 2),
                       glow.get_width() // 2)
    surface.blit(glow, (lamp[0] - glow.get_width() // 2,
                        gallery_y - lamp_h // 2 - glow.get_height() // 2))


def draw_background(surface, theme, offset=0.0, horizon=None):
    """Fundo completo da pista: céu, sol, nuvens, horizonte e chão.

    ``theme`` é um dict de ``TRACK_THEMES`` (ou índice 0-2, ou o nome da
    pista). ``offset`` desloca nuvens, silhuetas e as faixas do chão em
    paralaxe — passe a distância percorrida (ou o tempo, nos menus) para
    o fundo se mover. ``horizon`` é a linha do horizonte em pixels; o
    padrão é 37% da altura. As silhuetas do horizonte são baixas e
    dessaturadas pela névoa (``fog``) do tema, para não competirem com
    a pista. A pista em si (asfalto, zebra, karts) o cliente desenha por
    cima, a partir do horizonte.
    """
    pygame = _pg()
    theme = theme_for(theme)
    width, height = surface.get_size()
    if horizon is None:
        horizon = int(height * 0.37)
    horizon = max(40, min(height - 40, int(horizon)))
    offset = float(offset or 0.0)
    fog = theme.get("fog", theme["sky_bottom"])
    is_serra = theme.get("scenery") == "pine"
    is_farol = bool(theme.get("sea"))

    # Céu em degradê linha a linha: sem banding visível.
    for y in range(horizon):
        color = lerp_color(theme["sky_top"], theme["sky_bottom"],
                           y / max(1, horizon - 1))
        pygame.draw.line(surface, color, (0, y), (width, y))

    # Sol com brilho suave, do lado direito.
    sun_x = int(width * 0.80)
    sun_y = min(horizon - 30, int(theme.get("sun_y", 90)
                                  * height / 720.0) + 20)
    glow = pygame.Surface((220, 220), pygame.SRCALPHA)
    for radius, alpha in ((110, 30), (76, 46), (48, 70)):
        pygame.draw.circle(glow, theme["sun"] + (alpha,), (110, 110), radius)
    surface.blit(glow, (sun_x - 110, sun_y - 110))
    # Disco quente único (sem anéis concêntricos de "alvo").
    pygame.draw.circle(surface, theme["sun"], (sun_x, sun_y), 30)
    pygame.draw.circle(surface, lerp_color(theme["sun"], COLORS["white"], 0.35),
                       (sun_x - 7, sun_y - 8), 11)

    # Nuvens macias (alfa), andando devagar com o offset.
    puff = (255, 255, 255) if theme.get("sun_y", 90) < 150 else (255, 225, 205)
    cloud_layer = pygame.Surface((width, horizon), pygame.SRCALPHA)
    for i in range(7):
        speed = 0.6 + (i % 3) * 0.35
        span = width + 320
        cx = int((i * 263 + 90 - offset * speed) % span) - 160
        cy = 34 + (i * 53) % max(40, horizon - 110)
        scale = 0.75 + (i % 4) * 0.22
        for dx, dy, r in ((0, 0, 30), (-34, 8, 22), (34, 8, 24), (0, 12, 26)):
            pygame.draw.ellipse(
                cloud_layer, puff + (225,),
                (cx + int(dx * scale) - int(r * scale),
                 cy + int(dy * scale) - int(r * 0.55 * scale),
                 int(r * 2 * scale), int(r * 1.1 * scale)))
    surface.blit(cloud_layer, (0, 0))

    # Silhuetas do horizonte: baixas e dessaturadas pela névoa do tema.
    mountain = lerp_color(theme["mountain"], fog, 0.38)
    hill = lerp_color(theme["hill"], fog, 0.22)
    if is_serra:
        # Picos de verdade: crista triangular irregular.
        points = []
        step = 46
        for i, px_ in enumerate(range(-step, width + step, step)):
            u = (px_ + offset * 0.35) / 210.0
            tri = 1.0 - abs((u % 2.0) - 1.0)
            u2 = (px_ + offset * 0.35) / 97.0
            tri2 = 1.0 - abs((u2 % 2.0) - 1.0)
            peak = tri ** 1.25 * 0.85 + tri2 * 0.30
            points.append((px_, horizon - 6 - int(peak * height * 0.105)))
        points += [(width, horizon + 2), (0, horizon + 2)]
        pygame.draw.polygon(surface, mountain, points)
    else:
        points = []
        for px_ in range(0, width + 24, 24):
            y = horizon - 4 - int(abs(math.sin((px_ + offset * 0.35) * 0.0045
                                               + 1.7)) * height * 0.085)
            points.append((px_, y))
        points += [(width, horizon + 2), (0, horizon + 2)]
        pygame.draw.polygon(surface, mountain, points)
    points = []
    for px_ in range(0, width + 24, 24):
        y = horizon + 2 - int(abs(math.sin((px_ + offset * 0.7) * 0.0075
                                           + 4.2)) * height * 0.042)
        points.append((px_, y))
    points += [(width, horizon + 2), (0, horizon + 2)]
    pygame.draw.polygon(surface, hill, points)

    # Mar com costa (Circuito do Farol): água, espuma e areia da margem.
    if is_farol:
        sea_h = max(16, int(height * 0.055))
        sea_w = int(width * 0.66)
        pygame.draw.rect(surface, theme["sea"],
                         (0, horizon - sea_h, sea_w, sea_h))
        pygame.draw.rect(surface, lerp_color(theme["sea"], fog, 0.45),
                         (0, horizon - sea_h, sea_w, max(3, sea_h // 4)))
        for i in range(11):  # marolas
            lx = int((i * 149 - offset * 1.4) % sea_w)
            pygame.draw.line(surface, (205, 240, 255),
                             (lx, horizon - sea_h + 5 + (i % 3) * 6),
                             (lx + 36, horizon - sea_h + 5 + (i % 3) * 6), 2)
        # Costa: faixa de areia com espuma na beira da água.
        coast = [(0, horizon), (sea_w, horizon),
                 (sea_w + int(width * 0.10), horizon + int(height * 0.05)),
                 (0, horizon + int(height * 0.05))]
        pygame.draw.polygon(surface, theme["grass"][0], coast)
        pygame.draw.line(surface, (255, 252, 240), (0, horizon),
                         (sea_w, horizon), 4)
        pygame.draw.line(surface, (255, 252, 240),
                         (sea_w, horizon),
                         (sea_w + int(width * 0.10),
                          horizon + int(height * 0.05)), 4)

    # Faixa de névoa sobre o horizonte (usa o fog do tema).
    fog_h = max(18, int(height * 0.07))
    fog_layer = pygame.Surface((width, fog_h), pygame.SRCALPHA)
    for i in range(fog_h):
        alpha = int(120 * math.sin(math.pi * i / max(1, fog_h - 1)))
        pygame.draw.line(fog_layer, fog + (alpha,), (0, i), (width, i))
    surface.blit(fog_layer, (0, horizon - fog_h + 6))
    if is_serra:
        # Neblina em camadas atravessando a serra.
        for band, (frac, alpha) in enumerate(((0.60, 34), (0.74, 52),
                                              (0.88, 74))):
            band_y = int(horizon * frac)
            layer = pygame.Surface((width, 26), pygame.SRCALPHA)
            for i in range(26):
                a = int(alpha * math.sin(math.pi * i / 25))
                pygame.draw.line(layer, fog + (a,), (0, i), (width, i))
            shift = int(offset * (0.5 + band * 0.3)) % 180
            surface.blit(layer, (-shift, band_y))
            surface.blit(layer, (width - shift, band_y))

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

    # Farol sobre a costa, à direita (passa devagar com a paralaxe).
    lighthouse_x = None
    if is_farol:
        span = width * 3
        lighthouse_x = int(width * 0.86 - (offset * 0.25) % span)
        if lighthouse_x < -80:
            lighthouse_x += span
        if -80 < lighthouse_x < width + 80:
            _draw_lighthouse(surface, lighthouse_x, horizon + 8,
                             int(height * 0.30), offset)

    # Cenário no horizonte, com variação (sem placa fixa de seta).
    kind = theme.get("scenery", "tree")
    spacing = 175
    shift = int(offset * 1.6) % spacing
    for i, base_x in enumerate(range(-spacing, width + spacing, spacing)):
        x = base_x - shift + (37 if i % 2 else 0)
        variant = (i * 7 + int(offset * 1.6) // spacing) % 5
        if variant == 3:
            item_kind = "bush"
        elif variant == 4 and is_serra:
            item_kind = "rock"
        else:
            item_kind = kind
        if lighthouse_x is not None and abs(x - lighthouse_x) < 90:
            continue  # nada de palmeira na frente do farol
        size = 42 + ((i * 29) % 4) * 10
        scenery_color = (52, 140, 80) if is_farol else shade(theme["hill"], 0.82)
        _draw_scenery(surface, item_kind, x, horizon + 6, size,
                      scenery_color, variant=variant)


# ---------------------------------------------------------------------------
# Cena principal (tela inicial / menus) e ícones de escolha
# ---------------------------------------------------------------------------
# Composição pensada para a janela lógica de 1024x720 com a interface
# por cima: céu azul-marinho no topo (logo e pergunta à esquerda,
# estado à direita), horizonte com pórtico de largada e arquibancada
# em silhueta, pista em perspectiva varrendo a metade inferior e o
# kart do jogador grande à direita, com adversários à frente na
# pista. Nada de véu escuro por cima nem caixas empilhadas cobrindo
# a cena: a arte É o fundo e a interface ocupa o terço inferior.
# Paleta disciplinada: azul-marinho, ciano e amarelo/dourado (branco
# só em texto, faixas e cubos). Sem verde/vermelho semânticos e sem
# sol: é corrida noturna sob refletores, do céu ao kart.

def draw_choice_icon(surface, rect, kind):
    """Ícone das escolhas da primeira tela, um sistema só (v6).

    ``kind="voice"``: alto-falante com duas ondas sonoras (leitor de
    tela/voz). ``kind="screen"``: controle de videogame (só gráficos
    e sons). Os dois dividem a mesma caixa óptica (92x76), o mesmo
    peso de traço, a mesma silhueta branca com acento ciano e o
    mesmo centro óptico — nenhum usa dourado (reservado ao foco e à
    marca) e nenhum parece desabilitado. A distinção é pela forma,
    não pela cor. Superamostragem 4x (antialiasing).
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    ss = 4
    big = pygame.Surface((rect.width * ss, rect.height * ss),
                         pygame.SRCALPHA)
    _draw_choice_icon_impl(big, big.get_rect(), kind)
    surface.blit(pygame.transform.smoothscale(
        big, (rect.width, rect.height)), rect.topleft)
    return rect


def _draw_choice_icon_impl(surface, rect, kind):
    pygame = _pg()
    cx, cy = rect.centerx, rect.centery
    u = min(rect.width, rect.height) / 100.0
    cyan, light, white = (COLORS["cyan"], COLORS["cyan_light"],
                          COLORS["white"])
    navy = (18, 30, 70)
    stroke = max(2, int(8 * u))
    if kind == "screen":
        # Controle: corpo arredondado, pegadas descendo para fora,
        # direcional em cruz vazado e dois botões ciano/branco.
        for side in (-1, 1):
            grip = [(cx + side * 18 * u, cy + 4 * u),
                    (cx + side * 44 * u, cy - 4 * u),
                    (cx + side * 46 * u, cy + 24 * u),
                    (cx + side * 33 * u, cy + 38 * u),
                    (cx + side * 17 * u, cy + 24 * u)]
            pygame.draw.polygon(surface, white, grip)
            pygame.draw.circle(surface, white,
                               (cx + side * 38 * u, cy + 30 * u),
                               max(2, int(10 * u)))
        body = pygame.Rect(cx - 46 * u, cy - 38 * u, 92 * u, 60 * u)
        pygame.draw.rect(surface, white, body,
                         border_radius=max(3, int(20 * u)))
        dx, dy = cx - 25 * u, cy - 8 * u
        arm, thick = 14 * u, 10 * u
        pygame.draw.rect(surface, navy,
                         (dx - thick / 2, dy - arm, thick, arm * 2),
                         border_radius=max(2, int(3 * u)))
        pygame.draw.rect(surface, navy,
                         (dx - arm, dy - thick / 2, arm * 2, thick),
                         border_radius=max(2, int(3 * u)))
        pygame.draw.circle(surface, cyan, (cx + 29 * u, cy - 20 * u),
                           max(2, int(9 * u)))
        pygame.draw.circle(surface, navy, (cx + 13 * u, cy - 2 * u),
                           max(2, int(9 * u)))
        pygame.draw.circle(surface, light, (cx + 13 * u, cy - 2 * u),
                           max(2, int(9 * u)), stroke // 2)
        pygame.draw.line(surface, navy, (cx - 6 * u, cy + 12 * u),
                         (cx + 8 * u, cy + 12 * u), stroke)
        return rect
    # voice: alto-falante branco + duas ondas ciano, mesma caixa
    # óptica do controle (x de -46 a +46, y de -38 a +38).
    speaker = [(cx - 46 * u, cy - 15 * u), (cx - 26 * u, cy - 15 * u),
               (cx - 4 * u, cy - 38 * u), (cx - 4 * u, cy + 38 * u),
               (cx - 26 * u, cy + 15 * u), (cx - 46 * u, cy + 15 * u)]
    pygame.draw.polygon(surface, white, speaker)
    for radius, color in ((24, cyan), (37, light)):
        pygame.draw.arc(
            surface, color,
            (cx - 12 * u, cy - radius * u, radius * 1.5 * u,
             radius * 2 * u),
            math.radians(-52), math.radians(52), stroke)
    return rect


# ---------------------------------------------------------------------------
# Cena hero da tela inicial (v6)
# ---------------------------------------------------------------------------
# Uma grade de perspectiva só, com ponto de fuga único no horizonte
# (720, 286) da janela lógica 1024x720: bordas da pista, zebra,
# tracejado, boxes de largada, pilhas de pneus, árvores, pórtico e
# posição/escala/sombra dos karts saem todos de _hero_track_at.
# A prateleira opaca da interface começa em 448; o kart do jogador
# termina as rodas em 414, com margem de pista à frente — nada é
# truncado pelos cartões. Luz de uma fonte só (refletor à direita +
# lâmpadas do pórtico): cone translúcido, poça no chão, luz de borda
# nos capacetes e sombra de contato suave sob cada objeto plantado.

_HERO_HORIZON = 286
_HERO_SHELF = 448


def _hero_track_at(y, sx, sy):
    """Centro, meia-largura e profundidade da pista na altura ``y``.

    Ponto de fuga único (720, 286): a pista nasce estreita no
    horizonte (centro 720, meia-largura 60) e abre até a prateleira
    (centro 620, meia-largura 400). ``frac`` é a profundidade
    normalizada (0 horizonte, 1 prateleira) da qual saem escala dos
    karts, tamanho das pilhas de pneus e largura das faixas.
    """
    horizon, shelf = _HERO_HORIZON * sy, _HERO_SHELF * sy
    frac = max(0.0, min(1.0, (y - horizon) / max(1.0, shelf - horizon)))
    center = (720 - 100 * frac) * sx
    half = (60 + 340 * frac) * sx
    return center, half, frac


def _hero_scale(frac):
    """Escala de um objeto plantado na profundidade ``frac``."""
    return 0.22 + 0.72 * frac ** 1.15


def _hero_soft_glow(surface, cx, cy, radius, color, max_alpha):
    """Brilho radial suave (sem arestas retas)."""
    pygame = _pg()
    radius = max(4, int(radius))
    glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    steps = 18
    for i in range(steps, 0, -1):
        alpha = int(max_alpha * (1 - i / steps) ** 1.6)
        if alpha > 0:
            pygame.draw.circle(glow, color + (alpha,), (radius, radius),
                               int(radius * i / steps))
    surface.blit(glow, (cx - radius, cy - radius))


def _hero_soft_pool(surface, cx, cy, rx, ry, color, max_alpha):
    """Poça de luz elíptica com borda dissolvida sobre o chão."""
    pygame = _pg()
    rx, ry = max(6, int(rx)), max(3, int(ry))
    pool = pygame.Surface((rx * 2, ry * 2), pygame.SRCALPHA)
    steps = 14
    for i in range(steps, 0, -1):
        alpha = int(max_alpha * (1 - i / steps) ** 1.5)
        if alpha > 0:
            pygame.draw.ellipse(
                pool, color + (alpha,),
                (rx - rx * i / steps, ry - ry * i / steps,
                 2 * rx * i / steps, 2 * ry * i / steps))
    surface.blit(pool, (cx - rx, cy - ry))


def _hero_contact_shadow(surface, cx, ground_y, rx, ry, alpha=150):
    """Sombra de contato suave: penumbra dissolvida + núcleo sob o objeto.

    Nunca uma elipse preta deslocada: o núcleo fica exatamente sob a
    base e a penumbra se dissolve para fora, deslocada só alguns
    pixels para a esquerda (a luz vem da direita).
    """
    pygame = _pg()
    rx, ry = max(6, int(rx)), max(3, int(ry))
    shadow = pygame.Surface((rx * 2, ry * 2), pygame.SRCALPHA)
    steps = 12
    for i in range(steps, 0, -1):
        a = int(alpha * (1 - i / steps) ** 1.5)
        if a > 0:
            pygame.draw.ellipse(
                shadow, (2, 4, 12, a),
                (rx - rx * i / steps, ry - ry * i / steps,
                 2 * rx * i / steps, 2 * ry * i / steps))
    surface.blit(shadow, (cx - rx - rx // 12, ground_y - ry))


def _hero_light_cone(surface, apex, base_cx, base_y, base_rx, color,
                     max_alpha=46):
    """Cone de luz translúcido do refletor até a poça no chão.

    Gradiente vertical em faixas: forte perto da luminária,
    dissolvendo até o chão — luz de verdade, sem triângulo chapado.
    """
    pygame = _pg()
    ax, ay = apex
    height = max(10, int(base_y - ay))
    cone = pygame.Surface((int(base_rx * 2), height), pygame.SRCALPHA)
    steps = 24
    for i in range(steps):
        t0, t1 = i / steps, (i + 1) / steps
        alpha = int(max_alpha * (1 - t0) ** 1.4)
        if alpha <= 0:
            continue
        cx0 = ax + (base_cx - ax) * t0 - (base_cx - base_rx)
        cx1 = ax + (base_cx - ax) * t1 - (base_cx - base_rx)
        hw0 = 6 + (base_rx - 6) * t0 ** 1.2
        hw1 = 6 + (base_rx - 6) * t1 ** 1.2
        pygame.draw.polygon(cone, color + (alpha,), [
            (cx0 - hw0, height * t0), (cx0 + hw0, height * t0),
            (cx1 + hw1, height * t1), (cx1 - hw1, height * t1)])
    surface.blit(cone, (base_cx - base_rx, ay))


def _hero_tree(surface, x, ground_y, size, kind, color):
    """Árvore da cena hero na mesma linguagem dos karts (v6).

    Silhueta com contorno de tinta, sombra de contato suave, tronco
    com luz de borda e copa em camadas com o lado direito mais claro
    (a luz vem da direita) — nada de triângulo chapado de outro
    estilo colado no fundo.
    """
    pygame = _pg()
    size = int(size)
    ink = COLORS["ink"]
    _hero_contact_shadow(surface, x, ground_y, size * 0.42, size * 0.07,
                         alpha=130)
    trunk = (46, 36, 32)
    trunk_pts = [(x - max(2, size // 16), ground_y),
                 (x + max(2, size // 16), ground_y),
                 (x + max(1, size // 34), ground_y - size // 3),
                 (x - max(1, size // 34), ground_y - size // 3)]
    pygame.draw.polygon(surface, trunk, trunk_pts)
    pygame.draw.polygon(surface, ink, trunk_pts, max(2, size // 48))
    pygame.draw.line(surface, (120, 96, 78),
                     (x + max(1, size // 30), ground_y - 2),
                     (x + max(1, size // 40), ground_y - size // 3),
                     max(1, size // 44))
    rim = shade(color, 1.9)
    if kind == "pine":
        for i, (base_frac, half_frac) in enumerate(
                ((0.14, 0.46), (0.38, 0.37), (0.60, 0.27), (0.80, 0.16))):
            base_y = ground_y - int(size * base_frac)
            tip_y = ground_y - int(size * (base_frac + 0.36))
            half = int(size * half_frac)
            points = [(x - half, base_y), (x - half // 2, base_y - size // 14),
                      (x, tip_y), (x + half // 2, base_y - size // 14),
                      (x + half, base_y), (x, base_y + size // 16)]
            pygame.draw.polygon(surface, shade(color, 0.82 + i * 0.10),
                                points)
            pygame.draw.polygon(surface, ink, points,
                                max(2, size // 52))
            pygame.draw.line(surface, rim, (x, tip_y), (x + half, base_y),
                             max(2, size // 40))
    elif kind == "bush":
        for dx, dy, r in ((0, -0.20, 0.30), (-0.30, -0.12, 0.22),
                          (0.30, -0.13, 0.24), (0.08, -0.34, 0.20)):
            center = (x + int(size * dx), ground_y + int(size * dy))
            pygame.draw.circle(surface, shade(color, 0.88 + r), center,
                               max(3, int(size * r)))
            pygame.draw.circle(surface, ink, center,
                               max(3, int(size * r)), max(2, size // 56))
        pygame.draw.arc(surface, rim,
                        (x - int(size * 0.34), ground_y - int(size * 0.58),
                         int(size * 0.72), int(size * 0.52)),
                        math.radians(10), math.radians(105),
                        max(2, size // 40))
    else:
        for dx, dy, r in ((0, -0.78, 0.34), (-0.30, -0.58, 0.25),
                          (0.31, -0.62, 0.27), (-0.12, -0.42, 0.24),
                          (0.16, -0.40, 0.22)):
            center = (x + int(size * dx), ground_y + int(size * dy))
            pygame.draw.circle(surface, shade(color, 0.82 + r * 0.7),
                               center, max(3, int(size * r)))
        pygame.draw.arc(surface, rim,
                        (x - int(size * 0.30), ground_y - int(size * 1.08),
                         int(size * 0.72), int(size * 0.72)),
                        math.radians(12), math.radians(112),
                        max(2, size // 36))


def _hero_floodlight(surface, x, top_y, base_y, head_w, sx, sy):
    """Refletor de circuito plantado, com cone e poça de luz (v6).

    Poste com base e sombra de contato no chão, três luminárias com
    halo, cone translúcido até a poça elíptica — a fonte de luz que
    modela karts, árvores e pneus da cena.
    """
    pygame = _pg()
    pool_cx = x - int(150 * sx)
    _hero_light_cone(surface, (x, top_y + int(8 * sy)), pool_cx,
                     base_y - int(18 * sy), int(165 * sx),
                     (255, 236, 190), max_alpha=50)
    _hero_soft_pool(surface, pool_cx, base_y - int(18 * sy),
                    int(165 * sx), int(24 * sy), (255, 232, 175), 70)
    _hero_contact_shadow(surface, x, base_y + int(4 * sy),
                         int(44 * sx), int(9 * sy), alpha=150)
    pole_w = max(3, int(7 * sx))
    pole = [(x - pole_w, base_y), (x + pole_w, base_y),
            (x + pole_w // 3, top_y), (x - pole_w // 3, top_y)]
    pygame.draw.polygon(surface, (14, 24, 48), pole)
    pygame.draw.polygon(surface, COLORS["ink"], pole, 2)
    pygame.draw.line(surface, (130, 170, 205),
                     (x + pole_w // 2, base_y), (x + pole_w // 4, top_y),
                     max(1, int(2 * sx)))
    pygame.draw.rect(surface, (24, 38, 68),
                     (x - int(17 * sx), base_y - int(9 * sy),
                      int(34 * sx), int(10 * sy)),
                     border_radius=max(2, int(3 * sy)))
    pygame.draw.rect(surface, COLORS["ink"],
                     (x - int(17 * sx), base_y - int(9 * sy),
                      int(34 * sx), int(10 * sy)), 2,
                     border_radius=max(2, int(3 * sy)))
    _hero_soft_glow(surface, x, top_y + int(4 * sy), int(head_w * 0.95),
                    (255, 230, 170), 84)
    bar = pygame.Rect(x - head_w // 2, top_y - int(10 * sy),
                      head_w, int(10 * sy))
    pygame.draw.rect(surface, (14, 24, 48), bar,
                     border_radius=max(2, int(4 * sy)))
    pygame.draw.rect(surface, COLORS["ink"], bar, 2,
                     border_radius=max(2, int(4 * sy)))
    for i in range(3):
        lx = x + int((i - 1) * head_w * 0.34)
        ly = top_y + int(6 * sy)
        housing = [(lx - int(13 * sx), ly - int(9 * sy)),
                   (lx + int(13 * sx), ly - int(9 * sy)),
                   (lx + int(10 * sx), ly + int(8 * sy)),
                   (lx - int(10 * sx), ly + int(8 * sy))]
        pygame.draw.polygon(surface, (24, 36, 62), housing)
        pygame.draw.polygon(surface, COLORS["ink"], housing, 2)
        pygame.draw.ellipse(surface, (255, 246, 210),
                            (lx - int(8 * sx), ly - int(4 * sy),
                             int(16 * sx), int(9 * sy)))


def _draw_hero_kart(surface, x, y, scale, color, detail=True, number=1,
                    helmet_color=None, stripe_color=None, suit_color=None,
                    light=1.0):
    """Kart em vista traseira 3/4 com anatomia assentada (v8).

    Câmera atrás e à direita: o topo do kart desloca levemente para
    a esquerda (cisalhamento de perspectiva), o flanco direito da
    carroceria liga o pneu traseiro ao dianteiro — menor e mais
    alto, porque está longe — e o motor aparece à direita do banco
    com aletas e escapamento. O piloto está SENTADO: banco com
    encosto, abas e apoio de cabeça atrás do tronco, ombros dentro
    do banco, braços dobrados com cotovelo para fora e mãos de luva
    NO aro do volante, que fica na frente do tronco e se vê inteiro.
    Uma luz só: o refletor à direita — brilho no topo do capacete,
    luz de borda quente à direita, sombra elíptica de contato
    esticada para a esquerda sob os pneus. ``light`` < 1 apaga o
    kart com a distância (mesma fonte, menos spill).
    """
    pygame = _pg()
    s = float(scale)
    ink = COLORS["ink"]
    dark, mid, light_c = shade(color, 0.48), shade(color, 0.78), \
        shade(color, 1.28)
    suit = suit_color if suit_color is not None else shade(color, 0.42)
    suit_light = shade(suit, 1.5)
    helmet = helmet_color if helmet_color is not None else color
    stripe = stripe_color if stripe_color is not None else COLORS["white"]
    tire = (15, 16, 23)
    tire_light = (58, 62, 76)
    metal = (118, 130, 150)
    warm = lerp_color((90, 84, 70), (255, 238, 200), light)

    def pt(dx, dy):
        # Cisalhamento 3/4: quanto mais alto/longe, mais à esquerda.
        return (x + (dx + dy * 0.055) * s, y + dy * s)

    def poly(points, col, outline_w=0):
        pts = [pt(*q) for q in points]
        pygame.draw.polygon(surface, col, pts)
        if outline_w:
            pygame.draw.polygon(surface, ink, pts,
                                max(1, int(outline_w * s)))

    def rect(cx, top, w, h, col, radius=6, outline_w=0):
        ccx, _ = pt(cx, top)
        box = pygame.Rect(ccx - w * s / 2, y + top * s, w * s, h * s)
        pygame.draw.rect(surface, col, box,
                         border_radius=max(1, int(radius * s)))
        if outline_w:
            pygame.draw.rect(surface, ink, box,
                             width=max(1, int(outline_w * s)),
                             border_radius=max(1, int(radius * s)))
        return box

    def line(p1, p2, col, w):
        pygame.draw.line(surface, col, pt(*p1), pt(*p2),
                         max(1, int(w * s)))

    def limb(p1, p2, col, w, joints=True):
        line(p1, p2, ink, w + 5)
        line(p1, p2, col, w)
        for p in ((p1, p2) if joints else ()):
            pygame.draw.circle(surface, ink, pt(*p),
                               max(2, int((w + 5) * s / 2)))
            pygame.draw.circle(surface, col, pt(*p),
                               max(1, int(w * s / 2)))

    # Sombra de contato direcional: elipse sob o kart esticada para
    # a esquerda (luz à direita) + núcleo escuro sob cada pneu.
    _hero_contact_shadow(surface, x - 20 * s, y + 4 * s,
                         148 * s, 17 * s, alpha=int(215 * light) + 30)
    for side in (-1, 1):
        _hero_contact_shadow(surface, x + side * 98 * s - 10 * s,
                             y + 4 * s, 40 * s, 9 * s, alpha=240)
        pygame.draw.ellipse(
            surface, (3, 5, 14),
            (x + side * 98 * s - 38 * s, y - 3 * s, 64 * s, 11 * s))

    # Rodas dianteiras longe: menores, mais altas e para dentro,
    # ligadas ao corpo pelo flanco — profundidade, não colagem.
    for side in (-1, 1):
        rect(side * 84, -104, 30, 58, shade(tire, 1.35), radius=10,
             outline_w=3)
        if detail:
            for i in range(3):
                line((side * 84 - 11, -90 + i * 14),
                     (side * 84 + 11, -90 + i * 14), tire_light, 4)
    # Flancos: face lateral inclinada do pneu traseiro ao dianteiro;
    # o direito (lado da câmera/luz) é maior e mais claro.
    poly([(58, -84), (104, -70), (98, -46), (56, -34)], light_c, 3)
    poly([(-58, -84), (-100, -72), (-96, -48), (-56, -34)], mid, 3)
    # Assoalho/chassi entre os pneus.
    poly([(-78, -4), (-70, -38), (70, -38), (78, -4)], (18, 21, 34), 3)
    # Sidepods com face superior clara e faixa branca.
    for side in (-1, 1):
        poly([(side * 48, -84), (side * 108, -70), (side * 112, -24),
              (side * 52, -16)], color, 3.5)
        poly([(side * 48, -84), (side * 108, -70), (side * 104, -56),
              (side * 50, -68)], light_c)
        if detail:
            line((side * 56, -46), (side * 106, -50),
                 COLORS["white"], 5)
    # Reflexo lateral quente no flanco direito (spill do refletor).
    line((108, -66), (110, -28), warm, 4)

    # Motor à direita do banco: bloco metálico com aletas, tampa e
    # escapamento prateado saindo para trás. Caixa de ar à esquerda.
    rect(84, -148, 44, 56, (74, 86, 108), radius=7, outline_w=3)
    rect(84, -148, 44, 13, metal, radius=6, outline_w=2)
    if detail:
        for i in range(3):
            line((74 + i * 11, -130), (74 + i * 11, -100),
                 (36, 42, 58), 4)
    limb((96, -116), (106, -98), metal, 11)
    rect(104, -104, 32, 17, shade(metal, 1.12), radius=8, outline_w=3)
    pygame.draw.ellipse(surface, ink,
                        (x + 112 * s, y - 101 * s, 12 * s, 10 * s))
    rect(-80, -132, 36, 42, (24, 30, 48), radius=9, outline_w=3)
    pygame.draw.ellipse(surface, (10, 14, 26),
                        (x - 92 * s, y - 124 * s, 24 * s, 15 * s))
    pygame.draw.ellipse(surface, (80, 92, 112),
                        (x - 92 * s, y - 124 * s, 24 * s, 15 * s),
                        max(1, int(2.5 * s)))

    # Banco legível: encosto mais largo que o tronco, almofada
    # interna, abas laterais na cor e apoio de cabeça atrás do
    # capacete — o piloto está dentro dele, não colado na frente.
    poly([(-64, -48), (-58, -128), (-40, -140), (40, -140),
          (58, -128), (64, -48)], (15, 20, 38), 3.5)
    rect(0, -148, 56, 22, dark, radius=10, outline_w=3)
    poly([(-47, -56), (-42, -122), (42, -122), (47, -56)], (36, 46, 74))
    for side in (-1, 1):
        poly([(side * 54, -132), (side * 62, -50), (side * 52, -50),
              (side * 45, -126)], mid)
        line((side * 54, -130), (side * 60, -54), light_c, 3)

    # Pescoço e gola entre capacete e ombros.
    poly([(-13, -148), (13, -148), (16, -124), (-16, -124)],
         (196, 138, 96), 3)
    poly([(-20, -132), (20, -132), (24, -118), (-24, -118)], suit, 3)

    # Tronco/ombros dentro do banco, painel das costas na cor.
    poly([(-45, -56), (-45, -112), (-26, -136), (26, -136),
          (45, -112), (45, -56)], suit, 3.5)
    poly([(18, -136), (26, -136), (45, -112), (45, -56), (18, -56)],
         suit_light)
    poly([(-12, -126), (12, -126), (15, -60), (-15, -60)], color)
    poly([(-12, -126), (0, -126), (0, -60), (-15, -60)], light_c)
    line((45, -110), (45, -62), warm, 4)

    # Volante NA FRENTE do tronco, aro inteiro visível, com raios e
    # coluna descendo para o chassi entre as pernas do piloto.
    wheel_c = pt(0, -100)
    wheel_box = pygame.Rect(wheel_c[0] - 62 * s, wheel_c[1] - 21 * s,
                            124 * s, 42 * s)
    line((0, -92), (0, -58), shade(metal, 0.8), 8)
    pygame.draw.ellipse(surface, ink, wheel_box, max(2, int(12 * s)))
    pygame.draw.ellipse(surface, (96, 108, 132), wheel_box,
                         max(1, int(7 * s)))
    line((-56, -100), (56, -100), shade(metal, 0.85), 5)
    pygame.draw.circle(surface, ink, wheel_c, max(2, int(11 * s)))
    pygame.draw.circle(surface, metal, wheel_c, max(1, int(7 * s)))

    # Braços dobrados: ombro no banco, cotovelo para fora, antebraço
    # até a luva NO aro (mãos dentro da largura do kart).
    for side in (-1, 1):
        limb((side * 36, -118), (side * 66, -92), suit, 18, joints=False)
        limb((side * 66, -92), (side * 54, -100), suit, 14, joints=False)
        pygame.draw.circle(surface, COLORS["white"], pt(side * 58, -100),
                           max(2, int(7 * s)))
        pygame.draw.circle(surface, ink, pt(side * 53, -100),
                           max(2, int(10 * s)))
        pygame.draw.circle(surface, (28, 32, 46), pt(side * 53, -100),
                           max(1, int(7 * s)))

    # Painel traseiro entre os pneus, sob o banco.
    poly([(-74, -14), (-68, -78), (68, -78), (74, -14)], color, 3.5)
    poly([(-68, -78), (68, -78), (62, -63), (-62, -63)], light_c)
    poly([(-74, -14), (74, -14), (72, -28), (-72, -28)], dark)

    # Pneus traseiros largos com parede lateral externa (3/4),
    # banda de rodagem com sulcos e fio de luz à direita.
    for side in (-1, 1):
        rect(side * 98, -92, 54, 92, tire, radius=16, outline_w=3)
        rect(side * 98, -92, 54, 15, tire_light, radius=8)
        # Parede lateral: elipse na face externa, com aro parcial.
        wall = pygame.Rect(x + (side * 98 + (14 if side > 0 else -30)) * s,
                           y - 84 * s, 16 * s, 76 * s)
        pygame.draw.ellipse(surface, (34, 37, 50), wall)
        pygame.draw.ellipse(surface, warm if side > 0 else (80, 86, 104),
                            wall, max(1, int(3 * s)))
        if detail:
            for i in range(4):
                gy = -64 + i * 17
                line((side * 98 - 20, gy), (side * 98, gy + 6),
                     (66, 70, 86), 5)
                line((side * 98, gy + 6), (side * 98 + 20, gy),
                     (66, 70, 86), 5)

    # Eixo traseiro ligando os pneus, com cubos.
    line((-98, -20), (98, -20), shade(metal, 0.95), 9)
    line((-98, -23), (98, -23), shade(metal, 1.35), 3)
    for side in (-1, 1):
        pygame.draw.circle(surface, ink, pt(side * 98, -20),
                           max(2, int(10 * s)))
        pygame.draw.circle(surface, metal, pt(side * 98, -20),
                           max(1, int(6 * s)))

    # Para-choque tubular e placa de número montada nele.
    for side in (-1, 1):
        limb((side * 110, -40), (side * 66, -20), shade(metal, 0.8), 8)
    rect(0, -38, 234, 15, shade(metal, 0.72), radius=7, outline_w=3)
    line((-108, -34), (108, -34), shade(metal, 1.3), 3.5)
    if number is not None:
        rect(0, -82, 68, 56, COLORS["white"], radius=9, outline_w=4)
        rect(0, -82, 68, 12, color, radius=6)
        for bx, by in ((-28, -50), (28, -50), (-28, -31), (28, -31)):
            pygame.draw.circle(surface, metal, pt(bx, by),
                               max(1, int(3.5 * s)))
        font = get_font(max(14, int(56 * s)), bold=True)
        label = font.render(str(number), True, ink)
        label_c = pt(0, -48)
        surface.blit(label, (label_c[0] - label.get_width() / 2,
                             label_c[1] - label.get_height() / 2))

    # Capacete: sombra lateral esquerda, faixa recortada, brilho no
    # topo e luz de borda quente à direita — a mesma fonte única.
    hc, hr = (0, -174), 38
    center = pt(*hc)
    pygame.draw.circle(surface, helmet, center, max(3, int(hr * s)))
    shade_layer = pygame.Surface((int(hr * 2 * s), int(hr * 2 * s)),
                                 pygame.SRCALPHA)
    pygame.draw.circle(shade_layer, shade(helmet, 0.58) + (255,),
                       (hr * s, hr * s), int(hr * s))
    cutter = pygame.Surface(shade_layer.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(cutter, (255, 255, 255, 255),
                       (hr * 0.70 * s, hr * 0.88 * s), int(hr * 0.95 * s))
    shade_layer.blit(cutter, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
    surface.blit(shade_layer, (center[0] - hr * s, center[1] - hr * s))
    poly([(-10, hc[1] - 36.5), (10, hc[1] - 36.5), (10, hc[1] + 36.5),
          (-10, hc[1] + 36.5)], stripe)
    pygame.draw.circle(surface, ink, center, max(3, int(hr * s)),
                       max(1, int(3.5 * s)))
    if detail:
        glow = pygame.Surface((int(26 * s), int(14 * s)), pygame.SRCALPHA)
        pygame.draw.ellipse(
            glow, (255, 250, 230, int(150 * light)), glow.get_rect())
        surface.blit(glow, (center[0] - 6 * s, center[1] - 34 * s))
    rim_box = pygame.Rect(center[0] - (hr - 2) * s,
                          center[1] - (hr - 2) * s,
                          (hr - 2) * 2 * s, (hr - 2) * 2 * s)
    pygame.draw.arc(surface, warm, rim_box,
                    math.radians(-62), math.radians(42),
                    max(2, int(5 * s)))
    line((-32, hc[1] + 26), (32, hc[1] + 26), ink, 9)
    line((-32, hc[1] + 26), (32, hc[1] + 26), shade(helmet, 0.55), 4.5)


def draw_hero_scene(surface, offset=0.0, high_contrast=False):
    """Arte principal da tela inicial/menus: corrida noturna (v6).

    Composição julgada do zero, uma linguagem só do céu à
    prateleira: céu com gradiente e névoa no horizonte, colinas em
    silhueta com contorno, árvores com sombra de contato e luz de
    borda, pista em perspectiva de ponto de fuga único com zebra,
    tracejado e boxes de largada na mesma grade, pórtico íntegro
    (dois suportes com base no chão, painel sólido sem hachura,
    cinco lâmpadas), refletor à direita com cone e poça de luz e
    três karts de costas em ordem de largada plausível — 1 à
    frente, 2 atrás à esquerda, 3 atrás no centro — distribuídos
    pela largura da pista, com escala e sombra da mesma grade e
    margem de pista à frente do kart do jogador.

    Abaixo de 448 px (janela lógica 720) fica a prateleira opaca da
    interface. Antialiasing: superamostragem 3x + ``smoothscale``.
    """
    pygame = _pg()
    width, height = surface.get_size()
    ss = 3
    big = pygame.Surface((width * ss, height * ss), pygame.SRCALPHA)
    _draw_hero_scene_impl(big, offset=offset,
                          high_contrast=high_contrast)
    surface.blit(pygame.transform.smoothscale(big, (width, height)),
                 (0, 0))
    return surface


def _draw_hero_scene_impl(surface, offset=0.0, high_contrast=False):
    pygame = _pg()
    width, height = surface.get_size()
    sx, sy = width / 1024.0, height / 720.0
    horizon, shelf = int(_HERO_HORIZON * sy), int(_HERO_SHELF * sy)
    navy, cyan = COLORS["navy"], COLORS["cyan"]
    ink = COLORS["ink"]

    # Céu noturno com gradiente e brilho de horizonte (transição
    # atmosférica, sem banda chapada): azul-marinho no topo,
    # clareando para o horizonte onde a luz do circuito rebate.
    sky = pygame.Surface((4, 200))
    for yy in range(200):
        ratio = yy / 199
        if ratio < 0.55:
            color = lerp_color((4, 7, 24), (11, 32, 74), ratio / 0.55)
        elif ratio < 0.85:
            color = lerp_color((11, 32, 74), (26, 74, 116),
                               (ratio - 0.55) / 0.30)
        else:
            color = lerp_color((26, 74, 116), (64, 128, 152),
                               (ratio - 0.85) / 0.15)
        pygame.draw.line(sky, color, (0, yy), (4, yy))
    surface.blit(pygame.transform.smoothscale(sky, (width, horizon + 2)),
                 (0, 0))
    # Poucas estrelas discretas: a decisão binária não compete com
    # céu pontilhado.
    for i in range(22):
        star_x = (i * 211 + 61) % width
        star_y = int(((i * 53) % 150 + 8) * sy)
        fade = 1.0 - star_y / max(1.0, 190 * sy)
        tone = int(105 + 95 * fade)
        pygame.draw.circle(surface, (tone, tone + 16, 235),
                           (star_x, star_y),
                           max(1, int((1.0 if i % 3 else 1.7) * sx)))
    # Colinas: duas silhuetas com contorno, a distante dissolvida na
    # névoa do horizonte.
    for amp, base, color in ((46, 12, (36, 82, 118)),
                             (26, 3, (19, 56, 86))):
        hill = [(0, horizon + 4)]
        for hx in range(0, width + 32, 32):
            hill.append((hx, horizon - int(
                (base + amp * (0.5 + 0.5 * math.sin(
                    hx * 0.0038 / sx + amp))) * sy)))
        hill += [(width, horizon + 4)]
        pygame.draw.polygon(surface, color, hill)
    # Névoa do horizonte: véu em gradiente sobre a base das colinas.
    haze = pygame.Surface((width, int(46 * sy)), pygame.SRCALPHA)
    for yy in range(haze.get_height()):
        alpha = int(88 * (yy / max(1, haze.get_height())) ** 1.6)
        pygame.draw.line(haze, (96, 150, 176, alpha), (0, yy), (width, yy))
    surface.blit(haze, (0, horizon - int(42 * sy)))

    # Área de escape azul-cinza escura em faixas da mesma grade de
    # perspectiva (v8: sem faixa verde vazia à esquerda; o chão é
    # asfalto de circuito noturno, longe dissolvido na névoa).
    band_ys = [horizon + int((shelf - horizon) * (i / 14) ** 1.55)
               for i in range(15)]
    for i in range(14):
        frac = i / 13
        grass = lerp_color((26, 40, 64), (10, 16, 34), frac ** 0.8)
        if i % 2:
            grass = shade(grass, 1.08)
        pygame.draw.rect(surface, grass,
                         (0, band_ys[i], width,
                          band_ys[i + 1] - band_ys[i] + 1))

    # Pista: asfalto, zebra e tracejado da mesma grade (band_ys).
    for i in range(14):
        y0, y1 = band_ys[i], band_ys[i + 1]
        c0, h0, _f0 = _hero_track_at(y0, sx, sy)
        c1, h1, _f1 = _hero_track_at(y1, sx, sy)
        phase = (i + int(offset / 30.0)) % 2
        for side in (-1, 1):
            pygame.draw.polygon(
                surface, cyan if phase else COLORS["white"], [
                    (c1 + side * h1, y1),
                    (c1 + side * h1 * 1.05, y1),
                    (c0 + side * h0 * 1.05, y0),
                    (c0 + side * h0, y0)])
        asphalt = lerp_color((52, 58, 80), (34, 40, 60), i / 13)
        if phase:
            asphalt = shade(asphalt, 1.12)
        pygame.draw.polygon(surface, asphalt, [
            (c1 - h1, y1), (c1 + h1, y1), (c0 + h0, y0), (c0 - h0, y0)])
        if phase == 0:
            inset = (y1 - y0) * 0.22
            ya, yb = y0 + inset, y1 - inset
            ca, ha, _fa = _hero_track_at(ya, sx, sy)
            cb, hb, _fb = _hero_track_at(yb, sx, sy)
            for lane in (-0.34, 0.34):
                pygame.draw.polygon(surface, (214, 228, 242), [
                    (cb + hb * (lane - 0.018), yb),
                    (cb + hb * (lane + 0.018), yb),
                    (ca + ha * (lane + 0.018), ya),
                    (ca + ha * (lane - 0.018), ya)])
    # Vagas de largada pintadas, uma sob cada kart na grade
    # desencontrada (1 à frente à direita, 2 atrás à esquerda, 3
    # atrás no vão entre os dois): só laterais e linha traseira —
    # nenhuma linha cruza na frente das rodas, e o kart desenhado
    # depois cobre o miolo da vaga (linhas somem sob os pneus).
    for ground_y, lane, kscale in ((408, 0.42, 0.70), (380, -0.44, 0.57),
                                   (340, -0.08, 0.38)):
        cc, hh, _ff = _hero_track_at(ground_y * sy, sx, sy)
        cxk = cc + lane * hh
        half_w = 138 * kscale * sx
        rear_y = (ground_y + 10) * sy
        front_y = (ground_y - 46 * kscale) * sy
        shrink = 0.86
        for side in (-1, 1):
            pygame.draw.line(
                surface, (148, 168, 198),
                (cxk + side * half_w, rear_y),
                (cxk + side * half_w * shrink, front_y),
                max(2, int(4 * sy)))
        pygame.draw.line(surface, (148, 168, 198),
                         (cxk - half_w, rear_y), (cxk + half_w, rear_y),
                         max(2, int(4 * sy)))

    # Linha de chegada quadriculada À FRENTE da grade (nenhum kart
    # sobre ela: o 1 para antes, com asfalto entre rodas e linha),
    # só dentro da pista, células amortecidas para não competir.
    for row, (ya, yb) in enumerate(((421, 429), (429, 437))):
        ca, ha, _fa = _hero_track_at(ya * sy, sx, sy)
        cb, hb, _fb = _hero_track_at(yb * sy, sx, sy)
        cells = 12
        for col in range(cells):
            xa0 = ca - ha + 2 * ha * col / cells
            xa1 = ca - ha + 2 * ha * (col + 1) / cells
            xb0 = cb - hb + 2 * hb * col / cells
            xb1 = cb - hb + 2 * hb * (col + 1) / cells
            cell_color = (214, 224, 236) if (row + col) % 2 == 0 \
                else (22, 26, 40)
            pygame.draw.polygon(surface, cell_color, [
                (xb0, yb * sy), (xb1, yb * sy),
                (xa1, ya * sy), (xa0, ya * sy)])

    # Spill da fonte única (refletor à direita) sobre a pista: poça
    # quente onde o cone termina, sob os karts da frente. O pórtico
    # não ilumina — suas luzes vermelhas são só sinal de largada.
    _hero_soft_pool(surface, 760 * sx, 402 * sy, 210 * sx, 30 * sy,
                    (255, 236, 195), 54)
    _hero_soft_pool(surface, 640 * sx, 356 * sy, 150 * sx, 20 * sy,
                    (255, 236, 195), 26)

    # Sem pinheiros infantis (v8): cerca de circuito em silhueta no
    # horizonte direito e pilhas de pneus com volume — topo elíptico,
    # flanco claro do lado do refletor, sombra para a esquerda.
    # As pilhas ficam à direita, longe do poste do refletor (x 962)
    # e sem encostar no kart 1; à esquerda quem equilibra é a coluna
    # logo/pergunta/aviso da interface.
    fence_y = int(306 * sy)
    pygame.draw.line(surface, (16, 28, 54), (838 * sx, fence_y),
                     (width, fence_y - int(6 * sy)), max(2, int(3 * sy)))
    pygame.draw.line(surface, (16, 28, 54), (838 * sx, fence_y + int(12 * sy)),
                     (width, fence_y + int(6 * sy)), max(2, int(3 * sy)))
    for fx in range(848, 1024, 28):
        pygame.draw.line(surface, (16, 28, 54),
                         (fx * sx, fence_y - int(8 * sy)),
                         (fx * sx, fence_y + int(16 * sy)),
                         max(2, int(3 * sx)))
    for stack_x, stack_y, tw in ((898, 344, 58), (912, 392, 72)):
        th = tw * 0.30
        _hero_contact_shadow(surface, stack_x * sx - 8 * sx,
                             stack_y * sy + 3 * sy,
                             tw * 0.62 * sx, th * 0.36 * sy, alpha=175)
        for level in range(3):
            ty = (stack_y - th * (level + 1)) * sy
            box = pygame.Rect((stack_x - tw / 2) * sx, ty,
                              tw * sx, th * 0.96 * sy)
            pygame.draw.rect(
                surface, (20, 23, 32) if level % 2 else (34, 38, 52),
                box, border_radius=max(2, int(th * 0.36 * sy)))
            pygame.draw.rect(surface, ink, box, max(2, int(2.5 * sy)),
                             border_radius=max(2, int(th * 0.36 * sy)))
            # Topo elíptico do pneu (volume) + luz de borda à direita.
            pygame.draw.ellipse(
                surface, (52, 58, 76),
                (box.x + 4 * sx, box.y - th * 0.16 * sy,
                 box.width - 8 * sx, th * 0.34 * sy))
            pygame.draw.line(
                surface, (170, 185, 210),
                (box.right - 5 * sx, box.y + 3 * sy),
                (box.right - 5 * sx, box.bottom - 3 * sy),
                max(1, int(2.5 * sx)))
            if level == 1:
                pygame.draw.rect(
                    surface, cyan,
                    (box.x + 4 * sx, box.y + th * 0.42 * sy,
                     box.width - 8 * sx, th * 0.16 * sy))

    # Pórtico de largada como estrutura ÚNICA (v8): dois suportes
    # simétricos com base plantada e peso, viga em treliça aberta
    # (cordas + diagonais, sem laje preta duplicada nem quadriculado
    # vazando) e painel central de luzes de largada — três vermelhas
    # acesas e duas apagadas: contagem em andamento, karts parados
    # na grade atrás da linha. As luzes são sinal, não iluminação.
    foot_y = int(312 * sy)
    beam_top, beam_bot = int(184 * sy), int(228 * sy)
    post_xs = [int(592 * sx), int(818 * sx)]
    for px in post_xs:
        _hero_contact_shadow(surface, px - int(6 * sx), foot_y + int(3 * sy),
                             int(44 * sx), int(8 * sy), alpha=175)
        post = [(px - 10 * sx, foot_y), (px + 10 * sx, foot_y),
                (px + 8 * sx, beam_top), (px - 8 * sx, beam_top)]
        pygame.draw.polygon(surface, (15, 26, 54), post)
        pygame.draw.polygon(surface, ink, post, 2)
        pygame.draw.line(surface, (140, 180, 215),
                         (px + 6 * sx, foot_y - 4 * sy),
                         (px + 5 * sx, beam_top + 4 * sy),
                         max(2, int(3 * sx)))
        base = pygame.Rect(px - 24 * sx, foot_y - 10 * sy,
                           48 * sx, 12 * sy)
        pygame.draw.rect(surface, (30, 44, 78), base,
                         border_radius=max(2, int(3 * sy)))
        pygame.draw.rect(surface, ink, base, 2,
                         border_radius=max(2, int(3 * sy)))
    # Treliça aberta entre os suportes.
    truss = pygame.Rect(int(578 * sx), beam_top, int(254 * sx),
                        beam_bot - beam_top)
    for yy in (beam_top, beam_bot):
        pygame.draw.line(surface, (20, 34, 66), (truss.x, yy),
                         (truss.right, yy), max(3, int(7 * sy)))
        pygame.draw.line(surface, (120, 165, 205), (truss.x, yy - int(3 * sy)),
                         (truss.right, yy - int(3 * sy)), max(1, int(2 * sy)))
    for i in range(7):
        x0 = truss.x + int(i * truss.width / 6)
        pygame.draw.line(surface, (44, 74, 118), (x0, beam_bot),
                         (x0 + int(truss.width / 12), beam_top),
                         max(1, int(3 * sx)))
        pygame.draw.line(surface, (44, 74, 118), (x0, beam_top),
                         (x0, beam_bot), max(1, int(2 * sx)))
    # Painel de luzes central, pendurado na treliça.
    panel = pygame.Rect(int(618 * sx), int(190 * sy),
                        int(174 * sx), int(34 * sy))
    pygame.draw.rect(surface, (10, 16, 38), panel,
                     border_radius=max(3, int(8 * sy)))
    pygame.draw.rect(surface, (96, 150, 200), panel, 2,
                     border_radius=max(3, int(8 * sy)))
    for lamp in range(5):
        lx = panel.centerx + int((lamp - 2) * 32 * sx)
        ly = panel.centery
        lit = lamp < 3
        if lit:
            _hero_soft_glow(surface, lx, ly, int(24 * sx),
                            (255, 70, 60), 90)
        pygame.draw.circle(surface, (255, 64, 54) if lit else (52, 30, 36),
                           (lx, ly), max(2, int(10 * sx)))
        if lit:
            pygame.draw.circle(surface, (255, 190, 170),
                               (lx - int(3 * sx), ly - int(3 * sy)),
                               max(1, int(3.5 * sx)))
        pygame.draw.circle(surface, ink, (lx, ly),
                           max(2, int(10 * sx)), 2)

    # Refletor: a fonte única, poste afastado das pilhas de pneus,
    # cone terminando na poça de luz sobre a pista.
    _hero_floodlight(surface, int(962 * sx), int(142 * sy),
                     int(430 * sy), int(80 * sx), sx, sy)

    # Grade desencontrada, do fundo para a frente: 3 inteiro no vão
    # entre 1 e 2 (nunca fragmento atrás do 1), 2 atrás à esquerda,
    # 1 (jogador) à frente à direita, antes da linha de chegada.
    # Longe = mais escuro/dessaturado e menos spill da mesma fonte.
    for ground_y, lane, kscale, kcolor, number, helmet, stripe, suit, \
            light in (
            (340, -0.08, 0.38, lerp_color(KART_COLORS[6], (30, 42, 80), 0.38),
             3, lerp_color(COLORS["white"], (90, 110, 150), 0.35), KART_COLORS[6], (110, 96, 52), 0.45),
            (380, -0.44, 0.57, lerp_color(KART_COLORS[1], (30, 42, 80), 0.16),
             2, COLORS["white"], KART_COLORS[1], (148, 54, 66), 0.75),
            (408, 0.42, 0.70, KART_COLORS[0],
             1, COLORS["white"], KART_COLORS[0], (40, 102, 216), 1.0)):
        center, half, _frac = _hero_track_at(ground_y * sy, sx, sy)
        _draw_hero_kart(surface, center + lane * half, ground_y * sy,
                        kscale * sx, kcolor, detail=True, number=number,
                        helmet_color=helmet, stripe_color=stripe,
                        suit_color=suit, light=light)

    # Prateleira opaca da interface abaixo de 448: a pista termina
    # nela, com margem de asfalto à frente do kart do jogador.
    if high_contrast:
        pygame.draw.rect(surface, (0, 0, 0),
                         (0, shelf, width, height - shelf))
    else:
        for row in range(height - shelf):
            frac = row / max(1, height - shelf - 1)
            pygame.draw.line(
                surface, lerp_color((12, 18, 44), (5, 8, 24), frac),
                (0, shelf + row), (width, shelf + row))
    pygame.draw.line(surface, cyan, (0, shelf), (width, shelf),
                     max(2, int(3 * sy)))
    pygame.draw.line(surface, (0, 90, 130), (0, shelf + int(3 * sy)),
                     (width, shelf + int(3 * sy)), max(1, int(2 * sy)))

    if high_contrast:
        veil = pygame.Surface((width, int(320 * sy)), pygame.SRCALPHA)
        for yy in range(veil.get_height()):
            alpha = int(150 * (1 - yy / max(1, veil.get_height())))
            pygame.draw.line(veil, (0, 0, 0, alpha), (0, yy), (width, yy))
        surface.blit(veil, (0, 0))
    return surface
