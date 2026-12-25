"""Identidade visual e desenho procedural do Eternal Cart.

Tudo aqui é desenhado por código com formas do pygame: nenhum arquivo
externo, nenhuma imagem de terceiros e nenhum asset proprietário. O jogo
funciona sem a pasta ``assets/``; os PNGs gerados por
``tools/generate_assets.py`` são apenas um subproduto desta arte (logo para
divulgação, ícone, prévia dos karts e dos itens).

Identidade (sistema de lockups, ver IDENTIDADE_VISUAL.md):

* Símbolo: um kart de perfil (rodas grandes, banco alto, capacete do
  piloto, aerofólio) correndo sobre a "volta infinita" — uma fita de
  pista em forma de infinito (∞), metade ciano (o jogador) e metade
  dourada (a vitória). O kart torna o símbolo reconhecível como
  corrida mesmo a 32/16 px; a volta é o "eternal": sempre mais uma.
* Nome: "ETERNAL" branco e "CART" dourado, mesmo tamanho, inclinados
  para a frente (lettering desenhado por código sobre a fonte embutida
  do pygame), com contorno suave e extrusão escura.
* Lockups: principal (símbolo sobre o nome), compacto horizontal
  (símbolo ao lado do nome, para faixas largas e baixas como o menu),
  símbolo isolado (ícone/avatar) e variantes monocromática, reversa e
  para fundo claro. ``draw_logo`` escolhe o lockup pela proporção do
  retângulo e nunca desenha o slogan abaixo de 25 px: se não couber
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

#: Tamanho mínimo (fonte nominal) do slogan. Abaixo disso ele é omitido,
#: nunca encolhido: slogan ilegível é pior que slogan ausente.
LOGO_MIN_SLOGAN_SIZE = 25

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
# Símbolo: a volta infinita
# ---------------------------------------------------------------------------
# Uma fita de pista em forma de infinito (lemniscata): metade ciano (o
# jogador), metade dourada (a vitória), faixa central tracejada branca
# como a da pista. No cruzamento central uma metade passa por cima da
# outra, como um viaduto de circuito. Dois elementos no máximo em
# qualquer lockup: símbolo + nome. Nada de bandeira, linhas de velocidade
# e kart disputando o logo.
#
# A fita é um polígono (borda externa + borda interna a partir das
# normais da curva) desenhado em superamostragem e reduzido com
# smoothscale: contorno suave, sem carimbo serrilhado.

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
    """Superfície transparente com a volta infinita em ``width``x``height``."""
    width, height = max(8, int(width)), max(6, int(height))
    variant_key, (_, _, left_color, right_color, _, outline_color) = \
        _logo_variant(variant)
    ss = 6 if max(width, height) <= 72 else 4
    big_w, big_h = width * ss, height * ss
    surf = pygame.Surface((big_w, big_h), pygame.SRCALPHA)
    # Lemniscata de Bernoulli: largura 2a, altura a. A fita tem espessura
    # k*a (mais grossa na versão simplificada, para ler a 16/32 px).
    k = 0.40 if simplified else 0.30
    outline = 0.0 if (simplified or outline_color is None) else 0.045
    a = min(big_w * 0.98 / (2 + k + outline * 2),
            big_h * 0.98 / (1 + k + outline * 2))
    cx, cy = big_w / 2.0, big_h / 2.0
    steps = 220
    points = []
    for i in range(steps + 1):
        t = 2 * math.pi * i / steps
        denom = 1 + math.sin(t) ** 2
        points.append((cx + a * math.cos(t) / denom,
                       cy + a * math.sin(t) * math.cos(t) / denom, t))

    def ribbon(t_start, t_end, half_thickness, color):
        seg = [p for p in points if t_start - 1e-9 <= p[2] <= t_end + 1e-9]
        if len(seg) < 3:
            return
        outer, inner = [], []
        for i, (x, y, _t) in enumerate(seg):
            x0, y0, _ = seg[max(0, i - 1)]
            x1, y1, _ = seg[min(len(seg) - 1, i + 1)]
            dx, dy = x1 - x0, y1 - y0
            norm = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / norm, dx / norm
            outer.append((x + nx * half_thickness, y + ny * half_thickness))
            inner.append((x - nx * half_thickness, y - ny * half_thickness))
        pygame.draw.polygon(surf, color, outer + inner[::-1])
        # Pontas redondas nos extremos do trecho.
        for x, y, _t in (seg[0], seg[-1]):
            pygame.draw.circle(surf, color, (int(x), int(y)),
                               int(half_thickness))

    half = a * k / 2.0
    if outline:
        ribbon(0, 2 * math.pi, half + a * outline, outline_color)
    # Volta esquerda (ciano) e volta direita (dourada). Os trechos se
    # encontram no cruzamento central (t = pi/2 e t = 3pi/2).
    ribbon(math.pi / 2, 3 * math.pi / 2, half, left_color)
    ribbon(3 * math.pi / 2, 2 * math.pi, half, right_color)
    ribbon(0, math.pi / 2, half, right_color)
    if not simplified:
        # Viaduto: a volta dourada passa por cima no cruzamento, com uma
        # fresta de contorno separando as duas fitas.
        gap_half = half + a * max(outline, 0.03)
        if outline_color is not None:
            ribbon(math.pi * 0.44, math.pi * 0.56, gap_half, outline_color)
        ribbon(math.pi * 0.44, math.pi * 0.56, half, right_color)
        # Faixa central tracejada da pista (só quando há tamanho: em
        # ícone pequeno ela viraria sujeira, por isso o corte em 110 px).
        if width >= 150:
            dash_w = max(2, int(a * 0.055))
            for i in range(0, steps, 16):
                x, y, _t = points[i]
                x2, y2, _ = points[min(steps, i + 6)]
                if abs(x - cx) < a * 0.16 and abs(y - cy) < a * 0.16:
                    continue  # não risca o cruzamento
                pygame.draw.line(surf, COLORS["white"], (x, y), (x2, y2),
                                 dash_w)
    _draw_symbol_kart(pygame, surf, cx, cy, a, variant_key, simplified)
    return pygame.transform.smoothscale(surf, (width, height))


def _draw_symbol_kart(pygame, surf, cx, cy, a, variant_key, simplified):
    """Kart de perfil sobre a volta infinita: o símbolo lê "kart".

    Silhueta propositalmente grossa (rodas grandes, banco alto,
    capacete redondo, aerofólio traseiro e nariz baixo): continua
    reconhecível como kart/corrida no ícone de 32 e até 16 px, onde
    a fita infinita sozinha virava um "óculos" abstrato. As cores
    seguem a variante do logo; em mono/reverso é tinta única com
    cubos vazados, sem depender de cor para se identificar.
    """
    ink, white = COLORS["ink"], COLORS["white"]
    palettes = {
        # corpo, contorno, capacete, banco/asa, roda, cubo
        "color": (white, ink, COLORS["gold"], COLORS["cyan"], ink, white),
        "light": (COLORS["navy"], COLORS["navy"], COLORS["amber_dark"],
                  COLORS["cyan_dark"], ink, white),
        "mono": (ink, ink, ink, ink, ink, white),
        "reversed": (white, white, white, white, white, COLORS["navy"]),
    }
    body, outline, helmet, seat, wheel, hub = palettes.get(
        variant_key, palettes["color"])
    u = a
    ground = cy + u * 0.40
    line = max(2, int(u * (0.055 if simplified else 0.04)))

    def pt(dx, dy):
        return (cx + u * dx, cy + u * dy)

    # Aerofólio traseiro + suporte.
    wing = [pt(-0.86, -0.36), pt(-0.38, -0.42), pt(-0.36, -0.30),
            pt(-0.84, -0.24)]
    pygame.draw.rect(surf, seat, (cx - u * 0.88, cy - u * 0.42,
                                  max(2, int(u * 0.07)), int(u * 0.30)))
    pygame.draw.rect(surf, outline, (cx - u * 0.88, cy - u * 0.42,
                                     max(2, int(u * 0.07)), int(u * 0.30)),
                     line)
    pygame.draw.polygon(surf, seat, wing)
    pygame.draw.polygon(surf, outline, wing, line)
    pygame.draw.line(surf, outline, pt(-0.56, -0.26), pt(-0.52, 0.02),
                     max(2, int(u * 0.07)))
    # Banco alto do kart (encosto) e tronco do piloto.
    back = [pt(-0.46, 0.22), pt(-0.30, -0.34), pt(-0.10, -0.36),
            pt(-0.16, 0.22)]
    pygame.draw.polygon(surf, seat, back)
    pygame.draw.polygon(surf, outline, back, line)
    torso = [pt(-0.20, 0.20), pt(-0.14, -0.22), pt(0.08, -0.20),
             pt(0.16, 0.20)]
    pygame.draw.polygon(surf, seat, torso)
    pygame.draw.polygon(surf, outline, torso, line)
    # Braço até o volante.
    pygame.draw.line(surf, outline, pt(0.02, -0.10), pt(0.34, 0.02),
                     max(2, int(u * 0.09)))
    if not simplified:
        pygame.draw.circle(surf, outline, pt(0.38, 0.0),
                           max(2, int(u * 0.085)), max(2, int(u * 0.04)))
    # Capacete redondo com viseira (a forma que lê "piloto").
    helmet_c = pt(-0.10, -0.44)
    helmet_r = u * (0.23 if simplified else 0.21)
    pygame.draw.circle(surf, helmet, helmet_c, int(helmet_r))
    pygame.draw.circle(surf, outline, helmet_c, int(helmet_r), line)
    if not simplified:
        visor = [pt(0.03, -0.52), pt(0.13, -0.46), pt(0.12, -0.38),
                 pt(0.02, -0.40)]
        pygame.draw.polygon(surf, ink if variant_key != "reversed"
                            else COLORS["navy"], visor)
    # Carroceria baixa com nariz apontando p/ a direita (sentido da
    # corrida) e sidepod.
    shell = [pt(-0.66, 0.24), pt(-0.58, 0.00), pt(-0.10, -0.04),
             pt(0.30, 0.00), pt(0.74, 0.14), pt(0.78, 0.28),
             pt(0.38, 0.36), pt(-0.30, 0.36)]
    pygame.draw.polygon(surf, body, shell)
    pygame.draw.polygon(surf, outline, shell, line)
    if not simplified:
        pygame.draw.line(surf, seat, pt(-0.34, 0.16), pt(0.52, 0.20),
                         max(2, int(u * 0.07)))
    # Rodas: traseira maior que a dianteira, cubos vazados.
    for dx, radius in ((-0.50, 0.22), (0.56, 0.17)):
        center = (cx + u * dx, ground - u * radius)
        pygame.draw.circle(surf, wheel, center, int(u * radius))
        pygame.draw.circle(surf, hub, center, max(2, int(u * radius * 0.42)))
        if not simplified:
            pygame.draw.circle(surf, outline, center,
                               max(2, int(u * radius * 0.42)),
                               max(1, int(u * 0.025)))


def draw_symbol(surface, rect, variant="color", simplified=None):
    """Desenha só o símbolo (kart sobre a volta infinita) em ``rect``.

    É o lockup de símbolo isolado: ícone, avatar, favicon, marca d'água.
    ``variant`` é "color" (padrão), "light" (fundo claro), "mono" (tinta
    única escura) ou "reversed" (tinta única branca, para fundo escuro).
    ``simplified=None`` escolhe sozinho: até 64 px de largura usa a
    versão simplificada (fita mais grossa, sem tracejado nem viaduto),
    que continua legível a 32 e 16 px. O símbolo mantém a proporção
    2:1 e é centralizado no retângulo; deixe respiro de pelo menos 12%
    da largura em volta (ver IDENTIDADE_VISUAL.md).
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    width = rect.width
    height = min(rect.height, int(width * 0.58))
    if height < rect.height and rect.height < width * 0.58:
        height = rect.height
        width = int(height / 0.58)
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
    underline_h = max(3, int(size * ss * 0.085))
    big_w = content_w + pad * 2
    big_h = content_h + pad * 2 + underline_h + int(size * ss * 0.10)
    surf = pygame.Surface((big_w, big_h), pygame.SRCALPHA)
    ink = outline_color if outline_color is not None else eternal_color
    extrusion = int(size * ss * 0.055)
    outline = int(size * ss * 0.045) if outline_color is not None else 0

    def place(word_surf, word_text, x, y, color):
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
    # Corte de velocidade: sublinhado inclinado em dois trechos (ciano sob
    # ETERNAL, dourado sob CART), parte do lettering.
    uy = pad + content_h + int(size * ss * 0.10)
    slant = int(underline_h * 1.6)
    if stacked:
        split = pad + content_w // 2
    else:
        split = pad + eternal.get_width() + gap // 2
    pygame.draw.polygon(surf, left_color, [
        (pad + slant, uy), (split, uy),
        (split - slant, uy + underline_h), (pad, uy + underline_h)])
    pygame.draw.polygon(surf, right_color, [
        (split + int(size * ss * 0.05), uy), (pad + content_w, uy),
        (pad + content_w - slant, uy + underline_h),
        (split + int(size * ss * 0.05) - slant, uy + underline_h)])
    # Inclinação para a frente: cisalha linha a linha (topo adiantado).
    shear = 0.15
    sheared = pygame.Surface((big_w + int(big_h * shear), big_h),
                             pygame.SRCALPHA)
    for y in range(big_h):
        sheared.blit(surf, (int((big_h - y) * shear), y), (0, y, big_w, 1))
    return pygame.transform.smoothscale(
        sheared, (sheared.get_width() // ss, sheared.get_height() // ss))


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
    """Slogan no maior tamanho que couber, ou ``None`` se for < 25 px.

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
    apenas se couber com fonte de pelo menos 25 px, senão é omitido.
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
    pad = max(8, int(min(rect.width, rect.height) * 0.09))
    inner = rect.inflate(-pad * 2, -pad * 2)
    symbol_w = int(min(inner.width * 0.30, inner.height * 1.72))
    symbol_w = max(36, symbol_w)
    gap = max(10, int(inner.height * 0.12))
    text_w = inner.width - symbol_w - gap
    # Nome dimensionado pela largura da coluna de texto e pela altura.
    size, wordmark = _fit_wordmark(
        pygame, text_w, max(20, int(inner.height * 0.62)), variant)
    slogan = None
    if subtitle:
        slogan = _slogan_surface(
            pygame, text_w,
            min(34, max(LOGO_MIN_SLOGAN_SIZE, int(size * 0.48))), variant)
        # Só mantém o slogan se nome + slogan couberem na altura.
        if slogan is not None and \
                wordmark.get_height() + slogan.get_height() + 4 > inner.height:
            slogan = None
    draw_symbol(surface, (inner.x, inner.y, symbol_w, inner.height),
                variant=variant)
    text_x = inner.x + symbol_w + gap
    block_h = wordmark.get_height() + \
        (slogan.get_height() + 2 if slogan is not None else 0)
    text_y = inner.centery - block_h // 2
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
    só é desenhado se couber com fonte de pelo menos 25 px — abaixo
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
            pygame, inner.width, min(40, int(inner.height * 0.13)), variant)
    slogan_h = slogan.get_height() + int(inner.height * 0.03) \
        if slogan is not None else 0
    symbol_h = int((inner.height - slogan_h) * (0.36 if stacked else 0.50))
    symbol_w = int(min(inner.width * 0.46, symbol_h / 0.58))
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
    """Ícone quadrado do jogo: kart + volta infinita ocupando o quadro.

    Fundo azul-marinho de ponta a ponta, símbolo inclinado ocupando
    ~88% da largura (sem o vazio central do ícone antigo), moldura
    dourada e, a partir de 96 px, faixa quadriculada na base como
    assinatura de chegada. ``simplified=None`` usa a versão
    simplificada (símbolo mais grosso, sem quadriculado nem moldura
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
    # Símbolo grande e inclinado, desenhado em superamostragem e girado.
    symbol_w = int(size * (0.96 if simplified else 0.94))
    symbol = _symbol_surface(pygame, symbol_w * 3, int(symbol_w * 0.58) * 3,
                             "color", simplified)
    symbol = pygame.transform.smoothscale(
        symbol, (symbol.get_width() // 3, symbol.get_height() // 3))
    center_y = box.centery
    surface.blit(symbol, (box.centerx - symbol.get_width() // 2,
                          center_y - symbol.get_height() // 2))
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
    """Desenha um kart visto de trás.

    ``x`` é o centro horizontal e ``y`` é o chão (base das rodas
    traseiras). ``scale=1.0`` desenha um kart de cerca de 205x165
    pixels; o kart do jogador usa ~1.0 e os oponentes encolhem com a
    distância. ``color`` é a cor da carroceria (ver ``KART_COLORS``).

    Identidade do piloto: se ``color`` for uma das cores oficiais (ou se
    ``pilot_index`` for passado), o kart ganha o padrão de pintura, o
    desenho de capacete e o número traseiro daquele piloto
    (``KART_PATTERNS``) — ninguém é identificado só pela cor. O jogador
    (índice 0, ou ``is_player=True``) ganha ainda um marcador dourado
    (seta para baixo) acima do capacete/plaquinha. ``number`` força o
    número exibido.

    ``tilt`` inclina o kart nas curvas (graus, -30 a 30; positivo =
    virando para a direita) sem girar a sombra no chão. ``turbo=True``
    acende chamas longas (cerca de 2,6x as antigas) saindo dos
    escapamentos por cima do para-choque, sem oclusão; atenção: elas se
    estendem bem abaixo da linha do chão ``y``, então quem desenha numa
    superfície em cache precisa de margem inferior generosa (ver
    IDENTIDADE_VISUAL.md). ``shield=True`` desenha a bolha do escudo e
    ``spin`` gira o kart (``True`` ou o ângulo em graus) quando ele roda
    no óleo. ``name`` mostra a plaquinha do piloto ancorada 8 px acima
    do capacete (não gira junto: continua legível).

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
    dark = shade(color, 0.58)
    light = shade(color, 1.30)
    ink = COLORS["ink"]

    def px(value):
        return int(value * scale)

    # Sombra no chão: desenhada na superfície final, NUNCA gira com o
    # kart (tilt/spin giram só a carroceria).
    shadow_w, shadow_h = max(6, px(214)), max(3, px(34))
    shadow = pygame.Surface((shadow_w, shadow_h), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 115), shadow.get_rect())
    surface.blit(shadow, (int(x - shadow_w / 2), int(y - shadow_h * 0.62)))

    # Superfície temporária para poder girar (spin/tilt). Com turbo ela
    # ganha margem inferior para as chamas longas não serem cortadas.
    flame_len = px(140) if turbo else 0
    pad_x, pad_top = px(30) + 4, px(34) + 4
    pad_bottom = flame_len + px(8) + 4
    temp_w = px(212) + pad_x * 2
    temp_h = px(172) + pad_top + pad_bottom
    temp = pygame.Surface((temp_w, temp_h), pygame.SRCALPHA)
    cx = temp_w // 2
    ground = temp_h - pad_bottom

    # Rodas dianteiras DENTRO das traseiras (perspectiva traseira):
    # menores, mais altas e parcialmente atrás dos sidepods.
    for side in (-1, 1):
        fw, fh = px(27), px(46)
        fx = cx + side * px(61) - fw // 2
        fy = ground - px(12) - fh
        pygame.draw.rect(temp, (18, 18, 24), (fx, fy, fw, fh),
                         border_radius=max(2, px(8)))
        pygame.draw.rect(temp, ink, (fx, fy, fw, fh), max(1, px(3)),
                         border_radius=max(2, px(8)))
        pygame.draw.circle(temp, (150, 156, 166),
                           (fx + fw // 2, fy + fh // 2), max(2, px(6)))

    # Sidepods ligando a carroceria às rodas traseiras.
    for side in (-1, 1):
        pod = [(cx + side * px(30), ground - px(66)),
               (cx + side * px(80), ground - px(52)),
               (cx + side * px(82), ground - px(24)),
               (cx + side * px(34), ground - px(18))]
        pygame.draw.polygon(temp, dark, pod)
        pygame.draw.polygon(temp, ink, pod, max(2, px(3)))
        pygame.draw.line(temp, light,
                         (cx + side * px(36), ground - px(58)),
                         (cx + side * px(76), ground - px(46)),
                         max(1, px(4)))

    # Rodas traseiras expostas, grandes, com banda de rodagem e cubo.
    for side in (-1, 1):
        ww, wh = px(43), px(70)
        wx = cx + side * px(81) - ww // 2
        wy = ground - wh
        pygame.draw.rect(temp, (16, 16, 22), (wx, wy, ww, wh),
                         border_radius=max(2, px(11)))
        for i in range(4):  # sulcos da banda de rodagem
            ty = wy + px(9) + i * px(15)
            pygame.draw.line(temp, (52, 52, 62), (wx + px(4), ty),
                             (wx + ww - px(4), ty + px(5)), max(1, px(3)))
        pygame.draw.rect(temp, (40, 40, 50),
                         (wx + px(6), wy + px(6), ww - px(12), wh - px(12)),
                         border_radius=max(2, px(8)))
        hub = (wx + ww // 2, wy + wh // 2)
        pygame.draw.circle(temp, (195, 200, 210), hub, max(2, px(12)))
        pygame.draw.circle(temp, color, hub, max(1, px(7)))
        pygame.draw.circle(temp, ink, hub, max(2, px(12)), max(1, px(2)))
        pygame.draw.rect(temp, ink, (wx, wy, ww, wh), max(1, px(3)),
                         border_radius=max(2, px(11)))

    # Carroceria traseira com o padrão de pintura do piloto.
    body = [(cx - px(64), ground - px(16)), (cx + px(64), ground - px(16)),
            (cx + px(50), ground - px(80)), (cx - px(50), ground - px(80))]
    pygame.draw.polygon(temp, color, body)
    if scale >= 0.22:
        layer = pygame.Surface((temp_w, temp_h), pygame.SRCALPHA)
        _paint_body_pattern(pygame, layer, pilot_index, color,
                            (cx - px(64), ground - px(80),
                             cx + px(64), ground - px(16)))
        _apply_clip(pygame, layer, _clip_layer(pygame, (temp_w, temp_h),
                                               body))
        temp.blit(layer, (0, 0))
    pygame.draw.polygon(temp, ink, body, max(2, px(4)))
    # Brilho no topo da carroceria.
    pygame.draw.line(temp, light, (cx - px(46), ground - px(76)),
                     (cx + px(46), ground - px(76)), max(1, px(4)))

    # Para-choque e escapamentos.
    pygame.draw.rect(temp, dark, (cx - px(78), ground - px(20),
                                  px(156), px(13)),
                     border_radius=max(2, px(5)))
    pygame.draw.rect(temp, ink, (cx - px(78), ground - px(20),
                                 px(156), px(13)),
                     max(1, px(3)), border_radius=max(2, px(5)))
    exhausts = []
    for side in (-1, 1):
        ex, ey = cx + side * px(44), ground - px(27)
        exhausts.append((ex, ey, side))
        pygame.draw.circle(temp, (86, 88, 98), (ex, ey), max(2, px(11)))
        pygame.draw.circle(temp, (22, 22, 30), (ex, ey), max(1, px(7)))
        pygame.draw.circle(temp, ink, (ex, ey), max(2, px(11)),
                           max(1, px(2)))

    # Placa de número traseira (identidade sem depender da cor).
    plate_c = (cx, ground - px(54))
    plate_r = max(4, px(21))
    pygame.draw.circle(temp, COLORS["white"], plate_c, plate_r)
    pygame.draw.circle(temp, COLORS["gold"] if is_player else ink, plate_c,
                       plate_r, max(2, px(4 if is_player else 3)))
    if number is not None and scale >= 0.34:
        font = get_font(max(12, int(34 * min(scale, 1.2))), bold=True)
        label = font.render(str(number), True, ink)
        temp.blit(label, (plate_c[0] - label.get_width() // 2,
                          plate_c[1] - label.get_height() // 2))

    # Aerofólio com endplates (placas laterais verticais).
    for side in (-1, 1):
        pygame.draw.rect(temp, ink,
                         (cx + side * px(30) - px(4), ground - px(100),
                          px(8), px(28)))
    wing = (cx - px(80), ground - px(118), px(160), px(18))
    pygame.draw.rect(temp, dark, wing, border_radius=max(2, px(6)))
    pygame.draw.rect(temp, color, (wing[0], wing[1], wing[2], px(8)),
                     border_radius=max(2, px(4)))
    pygame.draw.rect(temp, ink, wing, max(1, px(3)),
                     border_radius=max(2, px(6)))
    for side in (-1, 1):
        plate = (cx + side * px(80) - (px(14) if side > 0 else 0),
                 ground - px(134), px(14), px(48))
        pygame.draw.rect(temp, color, plate, border_radius=max(1, px(3)))
        pygame.draw.rect(temp, ink, plate, max(1, px(3)),
                         border_radius=max(1, px(3)))
        pygame.draw.rect(temp, COLORS["white"],
                         (plate[0] + px(4), plate[1] + px(7),
                          max(2, px(6)), px(16)))

    # Piloto: encosto, tronco (macacão na cor), braços e luvas. Sem
    # elipse de volante: de trás, o aro não aparece assim.
    pygame.draw.rect(temp, (28, 28, 38),
                     (cx - px(32), ground - px(116), px(64), px(42)),
                     border_radius=max(2, px(10)))
    suit = shade(color, 0.82)
    torso = (cx - px(26), ground - px(112), px(52), px(46))
    pygame.draw.rect(temp, suit, torso, border_radius=max(2, px(12)))
    pygame.draw.rect(temp, ink, torso, max(1, px(3)),
                     border_radius=max(2, px(12)))
    pygame.draw.rect(temp, COLORS["white"],
                     (cx - px(6), ground - px(112), px(12), px(40)))
    for side in (-1, 1):
        shoulder = (cx + side * px(22), ground - px(102))
        hand = (cx + side * px(45), ground - px(80))
        pygame.draw.line(temp, suit, shoulder, hand, max(2, px(13)))
        pygame.draw.circle(temp, COLORS["white"], hand, max(2, px(9)))
        pygame.draw.circle(temp, ink, hand, max(2, px(9)), max(1, px(2)))

    # Capacete com o desenho do piloto (sem faixa na nuca).
    helmet_r = max(4, px(28))
    helmet_c = (cx, ground - px(134))
    pygame.draw.circle(temp, color, helmet_c, helmet_r)
    if scale >= 0.22:
        layer = pygame.Surface((temp_w, temp_h), pygame.SRCALPHA)
        _paint_helmet_pattern(pygame, layer, pilot_index, color, helmet_c,
                              helmet_r)
        mask = pygame.Surface((temp_w, temp_h), pygame.SRCALPHA)
        pygame.draw.circle(mask, (255, 255, 255, 255), helmet_c, helmet_r)
        _apply_clip(pygame, layer, mask)
        temp.blit(layer, (0, 0))
    pygame.draw.circle(temp, ink, helmet_c, helmet_r, max(2, px(3)))
    pygame.draw.arc(temp, light,
                    (helmet_c[0] - helmet_r, helmet_c[1] - helmet_r,
                     helmet_r * 2, helmet_r * 2),
                    math.radians(35), math.radians(145), max(2, px(5)))

    # Bolha do escudo em volta do kart (as chamas vêm depois, por cima).
    if shield:
        bubble = pygame.Surface((px(238), px(196)), pygame.SRCALPHA)
        pygame.draw.ellipse(bubble, COLORS["cyan"] + (44,),
                            bubble.get_rect())
        pygame.draw.ellipse(bubble, COLORS["cyan_light"] + (205,),
                            bubble.get_rect(), max(2, px(4)))
        pygame.draw.arc(bubble, (255, 255, 255, 220),
                        bubble.get_rect().inflate(-px(26), -px(26)),
                        math.radians(40), math.radians(130), max(2, px(5)))
        temp.blit(bubble, (cx - px(119), ground - px(188)))

    # Chamas do turbo: longas (~2,6x as antigas), largas, em camadas,
    # desenhadas por último a partir dos escapamentos — nada as oclui.
    if turbo:
        for ex, ey, side in exhausts:
            tip_x = ex + side * px(26)
            tip_y = ey + flame_len
            for frac, flame_color in ((1.0, COLORS["orange"]),
                                      (0.68, COLORS["gold"]),
                                      (0.40, (255, 246, 195))):
                half_w = px(19) * frac
                length = flame_len * (0.72 + 0.28 * frac)
                pygame.draw.polygon(temp, flame_color, [
                    (ex - half_w, ey + px(4)),
                    (ex - half_w * 0.55, ey + length * 0.45),
                    (ex - half_w * 0.85, ey + length * 0.62),
                    (tip_x, ey + length),
                    (ex + half_w * 0.85, ey + length * 0.62),
                    (ex + half_w * 0.55, ey + length * 0.45),
                    (ex + half_w, ey + px(4))])

    # Giro (óleo) e inclinação (curva): gira só o kart, não a sombra.
    spin_angle = 0.0
    if spin is True:
        spin_angle = 28.0
    elif spin:
        spin_angle = float(spin)
    angle = spin_angle + max(-30.0, min(30.0, float(tilt))) * 0.45
    # Âncora do capacete na superfície final (para plaquinha/marcador).
    helmet_top_temp = (helmet_c[0], helmet_c[1] - helmet_r)
    if angle:
        rotated = pygame.transform.rotate(temp, angle)
        center = (int(x), int(y - (ground - temp_h / 2)))
        dest = rotated.get_rect(center=center)
        surface.blit(rotated, dest)
        rad = math.radians(angle)
        dx = helmet_top_temp[0] - temp_w / 2
        dy = helmet_top_temp[1] - temp_h / 2
        helmet_top = (center[0] + dx * math.cos(rad) + dy * math.sin(rad),
                      center[1] - dx * math.sin(rad) + dy * math.cos(rad))
        helmet_x = center[0] + (helmet_c[0] - temp_w / 2) * math.cos(rad) \
            + (helmet_c[1] - temp_h / 2) * math.sin(rad)
    else:
        surface.blit(temp, (int(x - cx), int(y - ground)))
        helmet_top = (x, y - ground + helmet_top_temp[1])
        helmet_x = x

    # Plaquinha com o nome, ancorada 8 px acima do capacete.
    plate_top = helmet_top[1]
    if name and scale >= 0.32:
        font = get_font(max(13, int(24 * min(scale, 1.15))), bold=True)
        label = _outlined_text(pygame, str(name)[:18], font,
                               COLORS["white"], outline_width=2)
        plate_w = label.get_width() + 16
        plate_h = label.get_height() + 8
        plate = pygame.Surface((plate_w, plate_h), pygame.SRCALPHA)
        pygame.draw.rect(plate, COLORS["navy"] + (242,), plate.get_rect(),
                         border_radius=8)
        pygame.draw.rect(plate,
                         COLORS["gold"] if is_player else color,
                         plate.get_rect(), 3 if is_player else 2,
                         border_radius=8)
        plate.blit(label, (8, 4))
        plate_y = int(helmet_top[1] - 8 - plate_h)
        surface.blit(plate, (int(helmet_x - plate_w / 2), plate_y))
        plate_top = plate_y

    # Marcador do jogador: seta dourada apontando para o capacete.
    if is_player and scale >= 0.30:
        marker_w = max(10, px(30))
        marker_h = max(8, px(20))
        marker_y = int(plate_top - 6 - marker_h)
        points = [(helmet_x - marker_w / 2, marker_y),
                  (helmet_x + marker_w / 2, marker_y),
                  (helmet_x, marker_y + marker_h)]
        pygame.draw.polygon(surface, COLORS["gold"], points)
        pygame.draw.polygon(surface, ink, points, max(2, px(3)))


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
    alpha = max(242, min(255, int(alpha)))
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
# só em texto, faixas e cubos). Sem verde/vermelho semânticos, sem
# quadriculado genérico e sem sol de anéis concêntricos.

def draw_choice_icon(surface, rect, kind):
    """Ícone próprio das escolhas da primeira tela, desenhado por código.

    ``kind="voice"``: alto-falante com ondas sonoras e um tique de
    confirmação. ``kind="screen"``: monitor com um kart de perfil
    (só gráficos e sons do jogo) — forma positiva e completa, nunca
    um X vermelho nem um símbolo de erro/desabilitado. Os dois usam
    a mesma paleta ciano/branco/dourado e o mesmo peso visual, para
    a distinção ser pela forma, não por cor (daltonismo).
    """
    pygame = _pg()
    rect = _rect(pygame, rect)
    cx, cy = rect.centerx, rect.centery
    u = min(rect.width, rect.height) / 100.0
    cyan, light, gold, white = (COLORS["cyan"], COLORS["cyan_light"],
                                COLORS["gold"], COLORS["white"])
    if kind == "screen":
        # Monitor: moldura, tela azul-marinho, pé e base.
        screen = pygame.Rect(cx - 44 * u, cy - 36 * u, 88 * u, 62 * u)
        pygame.draw.rect(surface, COLORS["navy"], screen,
                         border_radius=max(3, int(8 * u)))
        pygame.draw.rect(surface, cyan, screen, max(2, int(5 * u)),
                         border_radius=max(3, int(8 * u)))
        pygame.draw.line(surface, cyan, (cx, screen.bottom),
                         (cx, cy + 38 * u), max(2, int(6 * u)))
        pygame.draw.line(surface, cyan, (cx - 24 * u, cy + 42 * u),
                         (cx + 24 * u, cy + 42 * u), max(2, int(6 * u)))
        # Kart de perfil dentro da tela (mesma silhueta do símbolo).
        gy = cy + 16 * u
        body = [(cx - 30 * u, gy - 6 * u), (cx - 8 * u, gy - 10 * u),
                (cx + 14 * u, gy - 8 * u), (cx + 32 * u, gy - 2 * u),
                (cx + 32 * u, gy + 3 * u), (cx - 28 * u, gy + 3 * u)]
        pygame.draw.polygon(surface, white, body)
        pygame.draw.circle(surface, gold, (cx - 6 * u, gy - 22 * u),
                           max(2, int(9 * u)))          # capacete
        pygame.draw.line(surface, cyan, (cx - 8 * u, gy - 14 * u),
                         (cx - 4 * u, gy - 6 * u), max(2, int(7 * u)))
        for dx, radius in ((-20, 9), (22, 7)):           # rodas
            pygame.draw.circle(surface, COLORS["ink"],
                               (cx + dx * u, gy + 4 * u),
                               max(2, int(radius * u)))
            pygame.draw.circle(surface, white,
                               (cx + dx * u, gy + 4 * u),
                               max(1, int(radius * u * 0.4)))
        # Linhas de velocidade na tela.
        for dy in (-18, -10):
            pygame.draw.line(surface, light, (cx - 38 * u, cy + dy * u),
                             (cx - 24 * u, cy + dy * u),
                             max(2, int(4 * u)))
        return rect
    # voice: alto-falante + ondas + tique dourado.
    speaker = [(cx - 42 * u, cy - 13 * u), (cx - 24 * u, cy - 13 * u),
               (cx - 4 * u, cy - 34 * u), (cx - 4 * u, cy + 34 * u),
               (cx - 24 * u, cy + 13 * u), (cx - 42 * u, cy + 13 * u)]
    pygame.draw.polygon(surface, white, speaker)
    pygame.draw.polygon(surface, COLORS["ink"], speaker,
                        max(2, int(4 * u)))
    for radius, color in ((24, cyan), (38, light)):
        pygame.draw.arc(
            surface, color,
            (cx - 6 * u, cy - radius * u, radius * 1.5 * u,
             radius * 2 * u),
            math.radians(-52), math.radians(52), max(2, int(7 * u)))
    # Tique de confirmação (forma, não cor verde).
    pygame.draw.lines(surface, gold, False,
                      [(cx + 8 * u, cy + 30 * u), (cx + 22 * u, cy + 44 * u),
                       (cx + 46 * u, cy + 8 * u)], max(2, int(9 * u)))
    return rect


def _hero_track_point(t, width, height, horizon):
    """Centro e meia-largura da pista hero em ``t`` (0=horizonte)."""
    y = horizon + (height - horizon) * t ** 1.35
    center = width * (0.60 - 0.16 * t) + math.sin(t * 2.4) * 26 * t
    half = 26 + (width * 0.62) * t ** 1.5
    return center, y, half


def draw_hero_scene(surface, offset=0.0, high_contrast=False):
    """Arte principal da tela inicial/menus: a corrida, integrada.

    Pista em perspectiva com zebra ciano/branca e faixa central,
    pórtico de largada com luzes, arquibancada e postes em silhueta,
    sol quente baixo no horizonte (disco único), karts adversários
    à frente e o kart do jogador (ciano, nº 1, piloto de capacete)
    grande à direita, inclinado na curva, com linhas de velocidade
    e poeira — sensação de corrida sem cobrir a cena com painéis.
    A interface (logo/pergunta/cartões) entra por cima nos espaços
    que a composição reserva: topo e terço inferior.
    """
    pygame = _pg()
    width, height = surface.get_size()
    sx, sy = width / 1024.0, height / 720.0
    horizon = int(338 * sy)
    navy, cyan, gold = COLORS["navy"], COLORS["cyan"], COLORS["gold"]

    # Céu: azul-marinho profundo -> ciano do horizonte, com um halo
    # quente onde o sol encosta nas colinas.
    sky = pygame.Surface((4, 128))
    for y in range(128):
        ratio = y / 127
        if ratio < 0.72:
            color = lerp_color((7, 10, 30), (14, 52, 104), ratio / 0.72)
        else:
            color = lerp_color((14, 52, 104), (64, 150, 196),
                               (ratio - 0.72) / 0.28)
        pygame.draw.line(sky, color, (0, y), (4, y))
    surface.blit(pygame.transform.smoothscale(sky, (width, horizon + 2)),
                 (0, 0))
    sun_x, sun_y = int(902 * sx), horizon - int(58 * sy)
    glow = pygame.Surface((64, 64), pygame.SRCALPHA)
    for gy in range(64):
        for gx in range(64):
            dist = math.hypot(gx - 32, gy - 32) / 32
            if dist < 1:
                glow.set_at((gx, gy), (255, 196, 80,
                                       int(88 * (1 - dist) ** 2)))
    glow = pygame.transform.smoothscale(
        glow, (int(240 * sx), int(240 * sy)))
    surface.blit(glow, (sun_x - glow.get_width() // 2,
                        sun_y - glow.get_height() // 2))
    pygame.draw.circle(surface, (255, 205, 92), (sun_x, sun_y),
                       max(6, int(34 * sx)))
    pygame.draw.circle(surface, (255, 226, 150),
                       (sun_x - int(9 * sx), sun_y - int(10 * sy)),
                       max(3, int(13 * sx)))

    # Céu limpo de corrida noturna: sem nuvens cinzentas competindo
    # com logo/pergunta; as estrelas discretas dão profundidade.
    for i in range(46):
        star_x = (i * 197 + 61) % width
        star_y = int(((i * 89) % 190 + 14) * sy)
        pygame.draw.circle(surface, (170, 215, 245), (star_x, star_y), 1 if i % 3 else 2)

    # Colinas e arquibancada em silhueta azul-marinho.
    hill = [(0, horizon + 4)]
    for x in range(0, width + 32, 32):
        hill.append((x, horizon - int(
            (26 + 30 * abs(math.sin(x * 0.004 + 1.2))) * sy)))
    hill += [(width, horizon + 4)]
    pygame.draw.polygon(surface, (16, 44, 82), hill)
    # Arquibancada à esquerda, com fileiras de pontinhos de torcida.
    stand = pygame.Rect(int(18 * sx), horizon - int(74 * sy),
                        int(238 * sx), int(74 * sy))
    pygame.draw.polygon(surface, (11, 26, 58), [
        (stand.x, stand.bottom), (stand.x + int(26 * sx), stand.y),
        (stand.right, stand.y + int(14 * sy)), (stand.right, stand.bottom)])
    pygame.draw.line(surface, cyan, (stand.x + int(26 * sx), stand.y),
                     (stand.right, stand.y + int(14 * sy)),
                     max(2, int(4 * sy)))
    for row in range(3):
        for col in range(13):
            px = stand.x + int((36 + col * 15 + (row % 2) * 7) * sx)
            py = stand.y + int((20 + row * 13) * sy)
            color = (110, 165, 205) if (row + col) % 3 else (205, 170, 95)
            pygame.draw.circle(surface, color, (px, py),
                               max(1, int(3 * sx)))
    # Postes de iluminação do circuito.
    for post_x in (300, 930):
        px = int(post_x * sx)
        top = horizon - int(118 * sy)
        pygame.draw.line(surface, (10, 22, 50), (px, horizon + 4),
                         (px, top), max(2, int(6 * sx)))
        for lamp in range(3):
            pygame.draw.circle(
                surface, (255, 232, 160),
                (px + int((lamp - 1) * 17 * sx), top), max(2, int(6 * sx)))

    # Chão: verde-azulado profundo em faixas (paleta, sem verde vivo).
    ground_h = height - horizon
    for i in range(10):
        y0 = horizon + int(ground_h * (i / 10) ** 1.4)
        y1 = horizon + int(ground_h * ((i + 1) / 10) ** 1.4) + 1
        pygame.draw.rect(surface, (13, 58, 66) if i % 2 else (16, 70, 76),
                         (0, y0, width, max(1, y1 - y0)))

    # Pista em perspectiva, do pórtico ao primeiro plano.
    steps = 42
    points = [_hero_track_point(i / steps, width, height, horizon)
              for i in range(steps + 1)]
    for i in range(steps - 1, -1, -1):
        center0, y0, half0 = points[i]
        center1, y1, half1 = points[i + 1]
        phase = int(i * 0.9 + offset / 26.0) % 2
        # Zebra ciano/branca (sem vermelho) e asfalto azulado.
        for scale, color in ((1.14, cyan if phase else COLORS["white"]),
                             (1.0, (44, 50, 72) if phase else (36, 42, 64))):
            pygame.draw.polygon(surface, color, [
                (center1 - half1 * scale, y1), (center1 + half1 * scale, y1),
                (center0 + half0 * scale, y0), (center0 - half0 * scale, y0)])
        if i % 3 == 0:  # faixa central tracejada amarelo-clara
            dash = max(1.5, half0 * 0.035)
            pygame.draw.polygon(surface, COLORS["line"], [
                (center1 - dash, y1), (center1 + dash, y1),
                (center0 + dash, y0), (center0 - dash, y0)])

    # Pórtico de largada sobre a pista, com luzes de largada.
    gantry_c, _gy, _gh = _hero_track_point(0.02, width, height, horizon)
    post_h = int(104 * sy)
    for side in (-1, 1):
        px = int(gantry_c + side * 118 * sx)
        pygame.draw.rect(surface, (10, 22, 50),
                         (px - int(7 * sx), horizon - post_h,
                          int(14 * sx), post_h + 6))
        pygame.draw.rect(surface, cyan,
                         (px - int(7 * sx), horizon - post_h,
                          int(14 * sx), int(10 * sy)))
    beam = pygame.Rect(int(gantry_c - 132 * sx), horizon - post_h - int(30 * sy),
                       int(264 * sx), int(34 * sy))
    pygame.draw.rect(surface, navy, beam, border_radius=max(3, int(8 * sy)))
    pygame.draw.rect(surface, (72, 122, 172), beam, 2,
                     border_radius=max(3, int(8 * sy)))
    for lamp in range(5):
        lx = beam.centerx + int((lamp - 2) * 34 * sx)
        pygame.draw.circle(surface, gold, (lx, beam.centery),
                           max(2, int(9 * sx)))
        pygame.draw.circle(surface, COLORS["ink"], (lx, beam.centery),
                           max(2, int(9 * sx)), 2)

    # Árvores em silhueta nas bordas do chão.
    for tree_x, tree_y, size in ((70, 452, 120), (150, 520, 150),
                                 (962, 470, 130), (40, 610, 170)):
        _draw_scenery(surface, "pine", int(tree_x * sx), int(tree_y * sy),
                      int(size * sy), (18, 82, 86), variant=tree_x % 3)

    # Adversários à frente, na pista (dourado e branco: paleta).
    draw_kart(surface, int(508 * sx), int(388 * sy), 0.52 * sx,
              KART_COLORS[6], tilt=5)
    draw_kart(surface, int(606 * sx), int(408 * sy), 0.64 * sx,
              KART_COLORS[8], tilt=-4)

    # Linhas de velocidade atrás do kart do jogador.
    streaks = pygame.Surface((width, height), pygame.SRCALPHA)
    for i, (y, length, alpha) in enumerate((
            (316, 150, 120), (352, 210, 150), (392, 170, 130),
            (428, 230, 160))):
        yy = int(y * sy)
        x1 = int(668 * sx)
        x0 = x1 - int(length * sx)
        thick = max(2, int(4 * sy))
        pygame.draw.polygon(streaks, (190, 235, 255, alpha), [
            (x0, yy + int(10 * sy)), (x1, yy - thick),
            (x1, yy + thick)])
    surface.blit(streaks, (0, 0))

    # Kart do jogador: grande, à direita, piloto e número legíveis.
    draw_kart(surface, int(796 * sx), int(464 * sy), 1.36 * sx,
              KART_COLORS[0], tilt=-7, is_player=True)

    if high_contrast:
        # Alto contraste: escurece só o topo p/ texto, sem véu total.
        veil = pygame.Surface((width, int(360 * sy)), pygame.SRCALPHA)
        for y in range(veil.get_height()):
            alpha = int(150 * (1 - y / max(1, veil.get_height())))
            pygame.draw.line(veil, (0, 0, 0, alpha), (0, y), (width, y))
        surface.blit(veil, (0, 0))
    return surface
