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
    k = 0.38 if simplified else 0.26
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
        if width >= 200:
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
    """Kart de perfil sobre a volta infinita — vetor final, poucas peças.

    Cinco formas apenas, todas grossas e conectadas: asa+suporte,
    banco/tronco numa silhueta só, capacete com viseira em cunha,
    carroceria baixa de nariz longo e duas rodas grandes com cubo.
    Sem braço articulado, sem peças soltas: a 16/32 px lê-se
    "piloto de kart" pela silhueta, não pelo detalhe. Mono/reverso
    seguem em tinta única com cubos vazados.
    """
    ink, white = COLORS["ink"], COLORS["white"]
    palettes = {
        "color": (white, ink, COLORS["gold"], (16, 42, 96), ink, white),
        "light": (COLORS["navy"], COLORS["navy"], COLORS["amber_dark"],
                  COLORS["cyan_dark"], ink, white),
        "mono": (ink, ink, ink, ink, ink, white),
        "reversed": (white, white, white, white, white, COLORS["navy"]),
    }
    body, outline, helmet, seat, wheel, hub = palettes.get(
        variant_key, palettes["color"])
    u = a
    ground = cy + u * 0.42
    line = max(2, int(u * (0.06 if simplified else 0.045)))

    def pt(dx, dy):
        return (cx + u * dx, cy + u * dy)

    def shape(points, color):
        pygame.draw.polygon(surf, color, [pt(*q) for q in points])
        pygame.draw.polygon(surf, outline, [pt(*q) for q in points], line)

    # Asa traseira ligada ao banco por um suporte único e grosso.
    pygame.draw.line(surf, outline, pt(-0.66, -0.26), pt(-0.50, 0.14),
                     max(3, int(u * 0.13)))
    pygame.draw.line(surf, seat, pt(-0.66, -0.26), pt(-0.50, 0.14),
                     max(2, int(u * 0.08)))
    shape([(-0.94, -0.34), (-0.46, -0.42), (-0.42, -0.26),
           (-0.90, -0.18)], seat)
    # Banco + tronco: uma silhueta só, inclinada para a frente.
    shape([(-0.54, 0.26), (-0.40, -0.32), (-0.06, -0.36),
           (0.12, 0.02), (0.20, 0.26)], seat)
    # Carroceria baixa, nariz longo à direita (sentido da corrida).
    shape([(-0.74, 0.20), (-0.56, -0.02), (0.26, -0.02),
           (0.84, 0.16), (0.88, 0.30), (0.30, 0.40), (-0.44, 0.40)], body)
    if not simplified:
        pygame.draw.line(surf, seat, pt(-0.36, 0.18), pt(0.56, 0.22),
                         max(2, int(u * 0.08)))
    # Volante: aro grosso encostado na carroceria, mão implícita.
    pygame.draw.ellipse(surf, outline,
                        (cx + u * 0.30, cy - u * 0.20, u * 0.26, u * 0.34),
                        max(2, int(u * 0.07)))
    # Capacete: círculo grande com viseira em cunha apontando p/ frente.
    helmet_c = pt(-0.16, -0.50)
    helmet_r = u * 0.27
    pygame.draw.circle(surf, helmet, helmet_c, int(helmet_r))
    visor = [(-0.04, -0.64), (0.13, -0.55), (0.12, -0.40), (-0.03, -0.42)]
    pygame.draw.polygon(surf, ink if variant_key != "reversed"
                        else COLORS["navy"], [pt(*q) for q in visor])
    pygame.draw.circle(surf, outline, helmet_c, int(helmet_r), line)
    # Rodas grandes (traseira maior), cubo vazado bem visível.
    for dx, radius in ((-0.52, 0.29), (0.58, 0.23)):
        center = (cx + u * dx, ground - u * radius)
        pygame.draw.circle(surf, wheel, center, int(u * radius))
        pygame.draw.circle(surf, hub, center, max(2, int(u * radius * 0.44)))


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
    symbol_w = int(min(inner.width * 0.40, inner.height * 2.0))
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
# só em texto, faixas e cubos). Sem verde/vermelho semânticos e sem
# sol: é corrida noturna sob refletores, do céu ao kart.

def draw_choice_icon(surface, rect, kind):
    """Ícone próprio das escolhas da primeira tela, desenhado por código.

    Simples e legível de longe, uma ideia por ícone, sem detalhe
    miúdo: ``kind="voice"`` é um alto-falante grande com duas ondas
    sonoras (leitor de tela/voz); ``kind="screen"`` é um controle de
    videogame grande — corpo, direcional em cruz e dois botões — (só
    o jogo, sem voz). Nada de tique, monitor com kartzinho nem linhas
    de velocidade competindo com a forma principal. Os dois usam a
    mesma paleta ciano/branco/dourado e o mesmo peso visual, para a
    distinção ser pela forma, não por cor (daltonismo).

    Antialiasing: desenhado em superamostragem 3x e reduzido com
    ``smoothscale``.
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
    """Dois ícones, um sistema só: silhueta branca preenchida, um
    acento ciano/dourado, mesmo peso de traço (8u), mesma caixa
    óptica (92x76u) e detalhes vazados em azul-marinho. Nada de um
    ícone preenchido e outro só contornado."""
    pygame = _pg()
    cx, cy = rect.centerx, rect.centery
    u = min(rect.width, rect.height) / 100.0
    cyan, light, gold, white = (COLORS["cyan"], COLORS["cyan_light"],
                                COLORS["gold"], COLORS["white"])
    navy = (18, 30, 70)
    stroke = max(2, int(8 * u))
    if kind == "screen":
        # Controle preenchido: corpo + pegadas numa forma só.
        for side in (-1, 1):
            grip = [(cx + side * 24 * u, cy + 8 * u),
                    (cx + side * 46 * u, cy + 2 * u),
                    (cx + side * 44 * u, cy + 38 * u),
                    (cx + side * 22 * u, cy + 34 * u)]
            pygame.draw.polygon(surface, white, grip)
        body = pygame.Rect(cx - 46 * u, cy - 38 * u, 92 * u, 62 * u)
        pygame.draw.rect(surface, white, body,
                         border_radius=max(3, int(24 * u)))
        # Cruz direcional vazada (azul-marinho sobre o branco).
        dx, dy = cx - 25 * u, cy - 7 * u
        arm, thick = 14 * u, 10 * u
        pygame.draw.rect(surface, navy,
                         (dx - thick / 2, dy - arm, thick, arm * 2),
                         border_radius=max(2, int(3 * u)))
        pygame.draw.rect(surface, navy,
                         (dx - arm, dy - thick / 2, arm * 2, thick),
                         border_radius=max(2, int(3 * u)))
        # Dois botões cheios, mesmo diâmetro do acento do alto-falante.
        pygame.draw.circle(surface, gold, (cx + 27 * u, cy - 18 * u),
                           max(2, int(9 * u)))
        pygame.draw.circle(surface, cyan, (cx + 12 * u, cy + 2 * u),
                           max(2, int(9 * u)))
        return rect
    # voice: alto-falante branco preenchido + duas ondas ciano.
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


def _hero_track_point(t, width, height, horizon):
    """Centro e meia-largura da pista hero em ``t`` (0=horizonte)."""
    y = horizon + (height - horizon) * t ** 1.35
    center = width * (0.60 - 0.16 * t) + math.sin(t * 2.4) * 26 * t
    half = 26 + (width * 0.62) * t ** 1.5
    return center, y, half


def _hero_tree(surface, x, ground_y, size, kind, color, lean=0):
    """Árvore da cena hero com variação real de forma e luz.

    Pinheiro de camadas irregulares, árvore de copa redonda em bolhas
    desiguais ou arbusto — nunca o mesmo triângulo repetido. Tronco
    afunilado, sombra de contato no chão e fio de luz de refletor no
    lado direito (a mesma luz que ilumina o kart).
    """
    pygame = _pg()
    size = int(size)
    shadow = pygame.Surface((size, max(6, size // 5)), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 110), shadow.get_rect())
    surface.blit(shadow, (x - size // 2, ground_y - size // 12))
    trunk = (58, 42, 34)
    top_x = x + lean
    pygame.draw.polygon(surface, trunk, [
        (x - max(2, size // 16), ground_y), (x + max(2, size // 16), ground_y),
        (top_x + max(1, size // 28), ground_y - size // 3),
        (top_x - max(1, size // 28), ground_y - size // 3)])
    rim = shade(color, 1.55)
    if kind == "pine":
        tiers = ((0.30, 0.52), (0.52, 0.42), (0.72, 0.32), (0.90, 0.20))
        for i, (height_frac, width_frac) in enumerate(tiers):
            base_y = ground_y - int(size * height_frac)
            tip_y = ground_y - int(size * (height_frac + 0.30))
            half = int(size * width_frac)
            cx_tier = x + int(lean * height_frac) + (size // 24 if i % 2 else -size // 30)
            jag = max(2, size // 18)
            points = [(cx_tier - half, base_y),
                      (cx_tier - half // 2, base_y - jag),
                      (cx_tier, tip_y),
                      (cx_tier + half // 2, base_y - jag),
                      (cx_tier + half, base_y),
                      (cx_tier + half // 3, base_y + jag // 2),
                      (cx_tier - half // 3, base_y + jag // 2)]
            pygame.draw.polygon(surface, shade(color, 0.82 + i * 0.10),
                                points)
            pygame.draw.line(surface, rim, (cx_tier, tip_y),
                             (cx_tier + half, base_y),
                             max(2, size // 40))
    elif kind == "bush":
        for dx, dy, r in ((0, -0.20, 0.30), (-0.30, -0.12, 0.22),
                          (0.30, -0.13, 0.24), (0.08, -0.34, 0.20)):
            pygame.draw.circle(
                surface, shade(color, 0.9 + r),
                (x + int(size * dx), ground_y + int(size * dy)),
                max(3, int(size * r)))
        pygame.draw.arc(surface, rim,
                        (x - size // 3, ground_y - int(size * 0.52),
                         int(size * 0.72), int(size * 0.44)),
                        math.radians(20), math.radians(110),
                        max(2, size // 36))
    else:  # copa redonda em bolhas desiguais
        blobs = ((0, -0.78, 0.34), (-0.30, -0.58, 0.25),
                 (0.31, -0.62, 0.27), (-0.12, -0.42, 0.24),
                 (0.16, -0.40, 0.22))
        for dx, dy, r in blobs:
            pygame.draw.circle(
                surface, shade(color, 0.85 + r * 0.7),
                (x + int(size * dx) + lean // 2,
                 ground_y + int(size * dy)),
                max(3, int(size * r)))
        pygame.draw.arc(surface, rim,
                        (x - int(size * 0.30), ground_y - int(size * 1.08),
                         int(size * 0.72), int(size * 0.72)),
                        math.radians(15), math.radians(115),
                        max(2, size // 34))


def _hero_floodlight(surface, x, top_y, base_y, head_w, sx, sy):
    """Refletor de circuito completo: poste, travessa, luminárias.

    Poste afunilado com base e sombra, travessa com três luminárias
    (carcaça + lente acesa + halo) apontadas para a pista. O cone de
    luz e a poça no chão são desenhados à parte, sobre a pista.
    """
    pygame = _pg()
    pole_w = max(3, int(9 * sx))
    # Sombra e base do poste (ancorado no chão, não flutuando).
    shadow = pygame.Surface((int(90 * sx), int(18 * sy)), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 120), shadow.get_rect())
    surface.blit(shadow, (x - shadow.get_width() // 2,
                          base_y - shadow.get_height() // 2))
    pygame.draw.polygon(surface, (16, 26, 48), [
        (x - pole_w, base_y), (x + pole_w, base_y),
        (x + pole_w // 3, top_y), (x - pole_w // 3, top_y)])
    pygame.draw.line(surface, (110, 150, 190),
                     (x + pole_w // 2, base_y), (x + pole_w // 4, top_y),
                     max(1, int(2 * sx)))
    pygame.draw.rect(surface, (22, 34, 60),
                     (x - int(16 * sx), base_y - int(8 * sy),
                      int(32 * sx), int(9 * sy)),
                     border_radius=max(2, int(3 * sy)))
    # Travessa e três luminárias com halo quente.
    bar = pygame.Rect(x - head_w // 2, top_y - int(10 * sy),
                      head_w, int(10 * sy))
    pygame.draw.rect(surface, (16, 26, 48), bar,
                     border_radius=max(2, int(4 * sy)))
    for i in range(3):
        lx = x + int((i - 1) * head_w * 0.34)
        ly = top_y + int(6 * sy)
        glow_r = int(head_w * 0.30)
        glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        for r in range(glow_r, 0, -4):
            alpha = int(52 * (1 - r / glow_r) ** 2)
            pygame.draw.circle(glow, (255, 224, 150, alpha),
                               (glow_r, glow_r), r)
        surface.blit(glow, (lx - glow_r, ly - glow_r))
        housing = [(lx - int(13 * sx), ly - int(9 * sy)),
                   (lx + int(13 * sx), ly - int(9 * sy)),
                   (lx + int(10 * sx), ly + int(8 * sy)),
                   (lx - int(10 * sx), ly + int(8 * sy))]
        pygame.draw.polygon(surface, (24, 34, 58), housing)
        pygame.draw.polygon(surface, (110, 150, 190), housing, 2)
        pygame.draw.ellipse(surface, (255, 240, 190),
                            (lx - int(8 * sx), ly - int(3 * sy),
                             int(16 * sx), int(9 * sy)))


def _draw_hero_kart(surface, x, y, scale, color, detail=True, number=1):
    """Kart da cena hero em 3/4 traseiro-lateral (nunca frontal).

    O nariz aponta para a direita e para longe: rodas do lado
    afastado menores e mais altas, rodas próximas grandes com
    flanco elíptico, sidepod longo ligando banco, volante e nariz,
    asa estreita com suporte único conectado à carroceria, piloto
    inclinado sobre o volante com luva em forma de mão (não círculo)
    e sombra de contato escura e larga ancorando os pneus no chão.
    Sem marcador triangular: quem é o jogador lê-se pelo tamanho e
    pela posição, não por uma seta flutuante. ``detail=False`` é a
    versão simplificada dos adversários ao fundo (silhueta e cor,
    sem listras, dedos nem placa).
    """
    pygame = _pg()
    s = float(scale)
    ink = COLORS["ink"]
    dark, mid, light = shade(color, 0.52), shade(color, 0.78), shade(color, 1.30)
    tire, tire_far = (17, 18, 25), (30, 31, 40)
    suit = shade(color, 0.60)

    def pt(dx, dy):
        return (x + dx * s, y + dy * s)

    def poly(points, col, outline_w=0):
        pts = [pt(*q) for q in points]
        pygame.draw.polygon(surface, col, pts)
        if outline_w:
            pygame.draw.polygon(surface, ink, pts,
                                max(1, int(outline_w * s)))

    def line(p1, p2, col, w):
        pygame.draw.line(surface, col, pt(*p1), pt(*p2),
                         max(1, int(w * s)))

    def ellipse(cx, cy, rx, ry, col, outline_w=0):
        rect = (x + (cx - rx) * s, y + (cy - ry) * s, rx * 2 * s, ry * 2 * s)
        pygame.draw.ellipse(surface, col, rect)
        if outline_w:
            pygame.draw.ellipse(surface, ink, rect,
                                max(1, int(outline_w * s)))
        return rect

    def wheel(cx, cy, rx, ry, far=False):
        # Pneu elíptico com flanco deslocado p/ o observador e cubo.
        ellipse(cx, cy, rx, ry, tire_far if far else tire, 3)
        ellipse(cx - rx * 0.16, cy, rx * 0.72, ry * 0.78,
                (44, 46, 58) if far else (52, 54, 66))
        if detail and not far:
            rect = (x + (cx - rx) * s, y + (cy - ry) * s,
                    rx * 2 * s, ry * 2 * s)
            pygame.draw.arc(surface, (120, 128, 142), rect,
                            math.radians(35), math.radians(140),
                            max(1, int(4 * s)))
        ellipse(cx - rx * 0.16, cy, rx * 0.34, ry * 0.34,
                (190, 196, 208), 2)
        ellipse(cx - rx * 0.16, cy, rx * 0.15, ry * 0.15, color)

    # Sombra de contato: penumbra larga + núcleo quase preto sob os
    # pneus próximos — o kart está plantado, não colado sobre a pista.
    shadow = pygame.Surface((int(252 * s), int(40 * s)), pygame.SRCALPHA)
    sw, sh = shadow.get_size()
    pygame.draw.ellipse(shadow, (0, 0, 0, 84), (0, sh * 0.16, sw, sh * 0.74))
    pygame.draw.ellipse(shadow, (0, 0, 0, 150),
                        (sw * 0.08, sh * 0.34, sw * 0.84, sh * 0.60))
    for fx in (0.24, 0.80):
        pygame.draw.ellipse(shadow, (0, 0, 0, 205),
                            (sw * fx - sw * 0.11, sh * 0.52,
                             sw * 0.22, sh * 0.44))
    surface.blit(shadow, (x - 126 * s, y - 17 * s))

    # Rodas afastadas (menores, mais altas, mais claras: profundidade).
    wheel(-92, -34, 23, 34, far=True)
    wheel(106, -38, 17, 25, far=True)

    # Asa estreita, suporte único grosso até a carroceria, endplate.
    poly([(-70, -64), (-59, -64), (-66, -116), (-77, -116)], dark, 3)
    poly([(-116, -124), (-58, -138), (-52, -126), (-108, -112)], mid, 3)
    poly([(-116, -124), (-108, -112), (-106, -96), (-114, -100)], light, 3)
    line((-110, -121), (-60, -133), light, 3)

    # Banco bucket alto atrás do piloto.
    poly([(-64, -58), (-57, -124), (-24, -133), (-6, -66)],
         (22, 26, 42), 3)
    poly([(-54, -68), (-49, -116), (-28, -122), (-17, -70)],
         (36, 43, 66))

    # Carroceria: sidepod longo + convés + nariz, superfícies com
    # luz distinta (topo claro, flanco médio, base em sombra).
    poly([(-86, -24), (-80, -62), (-22, -74), (56, -63),
          (104, -38), (106, -23), (38, -13), (-52, -13)], color, 3.5)
    poly([(-80, -62), (-22, -74), (56, -63), (44, -50),
          (-34, -56), (-70, -50)], light)
    poly([(44, -62), (92, -70), (118, -44), (104, -38), (56, -52)], mid, 3)
    line((52, -60), (108, -42), light, 3)
    poly([(-52, -13), (38, -13), (106, -23), (105, -27),
          (30, -19), (-58, -19)], dark)
    if detail:
        # Boca de admissão e listra do sidepod.
        poly([(-38, -50), (-6, -54), (-2, -36), (-34, -33)],
             (13, 15, 25), 2)
        line((-70, -34), (30, -28), COLORS["white"], 5)

    # Rodas próximas por cima da base da carroceria (lado do
    # observador), com arco de para-lama ligando ao sidepod.
    wheel(-66, -40, 32, 40)
    wheel(78, -32, 25, 32)
    rect = (x - 102 * s, y - 86 * s, 72 * s, 58 * s)
    pygame.draw.arc(surface, mid, rect, math.radians(18),
                    math.radians(162), max(2, int(7 * s)))

    if detail and number is not None:
        ellipse(10, -42, 17, 17, COLORS["white"], 3)
        pygame.draw.ellipse(surface, COLORS["gold"],
                            (x - 7 * s, y - 59 * s, 34 * s, 34 * s),
                            max(1, int(3.5 * s)))
        font = get_font(max(12, int(30 * s)), bold=True)
        label = font.render(str(number), True, ink)
        surface.blit(label, (x + 10 * s - label.get_width() / 2,
                             y - 42 * s - label.get_height() / 2))

    # Tronco inclinado para a frente + cinto.
    poly([(-40, -70), (-32, -116), (0, -112), (12, -70)], suit, 3)
    poly([(-14, -114), (0, -112), (12, -70), (0, -70)], shade(color, 0.82))
    if detail:
        line((-26, -110), (-8, -76), ink, 7)
        line((-26, -110), (-8, -76), (30, 34, 52), 4)

    # Braço afastado (sombra), coluna e volante elíptico inclinado.
    line((-6, -102), (16, -94), shade(suit, 0.62), 13)
    line((16, -94), (30, -98), shade(suit, 0.62), 11)
    line((34, -72), (42, -92), ink, 9)
    line((34, -72), (42, -92), (70, 76, 90), 5)
    wheel_rect = (x + 20 * s, y - 116 * s, 50 * s, 42 * s)
    pygame.draw.ellipse(surface, ink, wheel_rect, max(1, int(9 * s)))
    pygame.draw.ellipse(surface, (40, 45, 60), wheel_rect,
                         max(1, int(5.5 * s)))
    line((28, -95), (62, -95), (40, 45, 60), 6)
    ellipse(45, -95, 7, 7, (52, 57, 72), 2)

    # Braço próximo até a luva em forma de mão sobre o aro.
    line((-2, -104), (20, -90), ink, 17)
    line((-2, -104), (20, -90), suit, 12)
    line((20, -90), (36, -94), ink, 15)
    line((20, -90), (36, -94), suit, 10)
    line((29, -92), (36, -94), COLORS["white"], 10)  # punho
    glove = [(34, -104), (46, -106), (52, -98), (48, -88),
             (37, -86), (31, -94)]
    poly(glove, COLORS["white"], 2.5)
    ellipse(34, -88, 6, 5, COLORS["white"], 2)  # polegar
    if detail:
        for fx in (40, 45, 49):
            line((fx, -104), (fx - 1, -96), (150, 160, 178), 2.2)

    # Capacete com viseira voltada para a frente (direita).
    ellipse(-18, -138, 31, 30, color, 3)
    poly([(-28, -165), (-14, -167), (-12, -141), (-24, -139)],
         COLORS["white"] if detail else light)
    poly([(-2, -152), (16, -144), (14, -129), (-4, -128)],
         (16, 24, 44), 2.5)
    if detail:
        poly([(2, -150), (10, -146), (4, -132), (-1, -134)],
             (90, 190, 235))
    line((-44, -122), (8, -120), dark, 6)  # queixeira/base



def draw_hero_scene(surface, offset=0.0, high_contrast=False):
    """Arte principal da tela inicial/menus: corrida noturna iluminada.

    Noite coerente do começo ao fim — sem sol disputando com estrela:
    céu azul-marinho com estrelas e lua crescente, circuito aceso por
    refletores com poste, travessa, luminárias, cone de luz e poça de
    luz na pista (a mesma luz de cima/direita que modela o kart),
    pórtico de largada em treliça com os pés plantados nas margens da
    pista, arquibancada e colinas em camadas de profundidade, árvores
    variadas com sombra de contato, pista em perspectiva com zebra
    ciano/branca, linha de largada, marcas de pneu, adversários à
    frente e o kart do jogador grande à direita, com folga clara acima
    dos cartões da interface (as rodas nunca tangenciam o cartão).

    Antialiasing: a cena inteira é renderizada em superamostragem 3x
    e reduzida com ``smoothscale``. A interface (logo/pergunta/
    cartões) entra por cima nos espaços que a composição reserva:
    topo e terço inferior.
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
    horizon = int(338 * sy)
    navy, cyan, gold = COLORS["navy"], COLORS["cyan"], COLORS["gold"]

    # Céu noturno: azul-marinho profundo -> brilho teal do horizonte
    # (luz do circuito), estrelas só no alto e lua crescente. Sem sol.
    sky = pygame.Surface((4, 160))
    for y in range(160):
        ratio = y / 159
        if ratio < 0.68:
            color = lerp_color((5, 8, 26), (12, 40, 86), ratio / 0.68)
        else:
            color = lerp_color((12, 40, 86), (40, 108, 150),
                               (ratio - 0.68) / 0.32)
        pygame.draw.line(sky, color, (0, y), (4, y))
    surface.blit(pygame.transform.smoothscale(sky, (width, horizon + 2)),
                 (0, 0))
    for i in range(70):
        star_x = (i * 173 + 47) % width
        star_y = int(((i * 67) % 215 + 10) * sy)
        fade = 1.0 - star_y / max(1.0, 250 * sy)
        tone = int(120 + 110 * fade)
        pygame.draw.circle(surface, (tone, tone + 18, 245),
                           (star_x, star_y),
                           max(1, int((1.1 if i % 3 else 2.0) * sx)))
    # Lua crescente limpa: disco menos disco deslocado, via máscara
    # alfa (sem polígono irregular nem serrilhado na borda interna).
    moon_x, moon_y, moon_r = 764 * sx, 54 * sy, 20 * sx
    moon = pygame.Surface((int(moon_r * 2.4), int(moon_r * 2.4)),
                          pygame.SRCALPHA)
    mc = moon.get_width() / 2
    pygame.draw.circle(moon, (238, 242, 220, 255), (mc, mc), moon_r)
    cutter = pygame.Surface(moon.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(cutter, (255, 255, 255, 255),
                       (mc + moon_r * 0.52, mc - moon_r * 0.18),
                       moon_r * 0.86)
    moon.blit(cutter, (0, 0),
              special_flags=pygame.BLEND_RGBA_SUB)
    surface.blit(moon, (moon_x - mc, moon_y - mc))

    # Colinas em três camadas com perspectiva atmosférica: longe =
    # mais clara e azulada (névoa), perto = mais escura e saturada.
    for amp, base, color in ((66, 16, (42, 92, 134)),
                             (48, 8, (26, 66, 102)),
                             (30, 2, (15, 46, 76))):
        hill = [(0, horizon + 4)]
        for x in range(0, width + 32, 32):
            hill.append((x, horizon - int(
                (base + amp * abs(math.sin(x * 0.004 / sx + amp))) * sy)))
        hill += [(width, horizon + 4)]
        pygame.draw.polygon(surface, color, hill)

    # Prédio dos boxes ao fundo, inteiro dentro do quadro (nada
    # cortado na borda), desbotado pela distância: fachada, parede
    # lateral em perspectiva, telhado e janelas acesas discretas.
    bx, bw = int(322 * sx), int(168 * sx)
    btop, bbase = horizon - int(82 * sy), horizon + int(8 * sy)
    depth = int(26 * sx)
    pygame.draw.polygon(surface, (20, 44, 76), [  # parede lateral
        (bx + bw, btop + int(10 * sy)), (bx + bw + depth, btop),
        (bx + bw + depth, bbase - int(8 * sy)), (bx + bw, bbase)])
    pygame.draw.rect(surface, (27, 56, 94),
                     (bx, btop + int(10 * sy), bw, bbase - btop - int(10 * sy)))
    pygame.draw.polygon(surface, (16, 36, 68), [  # telhado
        (bx - int(8 * sx), btop + int(12 * sy)),
        (bx + int(14 * sx), btop), (bx + bw + depth, btop),
        (bx + bw + int(6 * sx), btop + int(12 * sy))])
    pygame.draw.line(surface, (86, 140, 190),
                     (bx - int(8 * sx), btop + int(12 * sy)),
                     (bx + bw + int(6 * sx), btop + int(12 * sy)),
                     max(2, int(3 * sy)))
    pygame.draw.rect(surface, (0, 140, 190),
                     (bx, btop + int(14 * sy), bw, int(5 * sy)))
    for row in range(3):
        for col in range(6):
            wx = bx + int((16 + col * 26) * sx)
            wy = btop + int((26 + row * 20) * sy)
            lit = (row * 6 + col) % 3 != 1
            pygame.draw.rect(
                surface, (214, 186, 118) if lit else (18, 40, 70),
                (wx, wy, int(13 * sx), int(9 * sy)),
                border_radius=max(1, int(2 * sy)))

    # Chão: verde-azulado profundo em faixas de corte em perspectiva.
    ground_h = height - horizon
    for i in range(10):
        y0 = horizon + int(ground_h * (i / 10) ** 1.4)
        y1 = horizon + int(ground_h * ((i + 1) / 10) ** 1.4) + 1
        pygame.draw.rect(surface, (12, 52, 58) if i % 2 else (16, 66, 68),
                         (0, y0, width, max(1, y1 - y0)))
    for i in range(7):  # listras de corte convergindo ao horizonte
        if i % 2:
            continue
        x_far = width * (0.08 + i * 0.14)
        x_near = width * (-0.25 + i * 0.25)
        pygame.draw.polygon(surface, (20, 78, 78), [
            (x_far, horizon), (x_far + width * 0.07, horizon),
            (x_near + width * 0.13, height), (x_near, height)])

    # Pista em perspectiva, do pórtico ao primeiro plano.
    steps = 42
    points = [_hero_track_point(i / steps, width, height, horizon)
              for i in range(steps + 1)]
    for i in range(steps - 1, -1, -1):
        center0, y0, half0 = points[i]
        center1, y1, half1 = points[i + 1]
        phase = int(i * 0.9 + offset / 26.0) % 2
        for scale_w, color in ((1.14, cyan if phase else COLORS["white"]),
                               (1.0, (46, 52, 74) if phase else (37, 43, 65))):
            pygame.draw.polygon(surface, color, [
                (center1 - half1 * scale_w, y1),
                (center1 + half1 * scale_w, y1),
                (center0 + half0 * scale_w, y0),
                (center0 - half0 * scale_w, y0)])
        if i % 3 == 0:  # faixa central tracejada amarelo-clara
            dash = max(1.5, half0 * 0.035)
            pygame.draw.polygon(surface, COLORS["line"], [
                (center1 - dash, y1), (center1 + dash, y1),
                (center0 + dash, y0), (center0 - dash, y0)])
    # Marcas de pneu seguindo a curva (duas trilhas escuras).
    marks = pygame.Surface((width, height), pygame.SRCALPHA)
    for lane in (-0.38, 0.30):
        for i in range(steps - 1):
            c0, y0, h0 = points[i]
            c1, y1, h1 = points[i + 1]
            w0, w1 = max(1.5, h0 * 0.055), max(1.5, h1 * 0.055)
            pygame.draw.polygon(marks, (8, 10, 18, 88), [
                (c1 + lane * h1 - w1, y1), (c1 + lane * h1 + w1, y1),
                (c0 + lane * h0 + w0, y0), (c0 + lane * h0 - w0, y0)])
    surface.blit(marks, (0, 0))
    # Linha de largada quadriculada sob o pórtico.
    c_a, y_a, h_a = _hero_track_point(0.055, width, height, horizon)
    c_b, y_b, h_b = _hero_track_point(0.095, width, height, horizon)
    cells = 10
    for cell in range(cells):
        f0, f1 = cell / cells, (cell + 1) / cells
        color = COLORS["white"] if cell % 2 else (18, 20, 30)
        pygame.draw.polygon(surface, color, [
            (c_b - h_b + 2 * h_b * f0, y_b),
            (c_b - h_b + 2 * h_b * f1, y_b),
            (c_a - h_a + 2 * h_a * f1, y_a),
            (c_a - h_a + 2 * h_a * f0, y_a)])

    # Cones e poças de luz dos refletores sobre a pista (antes dos
    # karts: a luz cai no asfalto e o kart entra nela).
    light_layer = pygame.Surface((width, height), pygame.SRCALPHA)
    for head, pool, alpha in (
            ((702 * sx, 168 * sy), (610 * sx, 404 * sy), 24),
            ((952 * sx, 126 * sy), (818 * sx, 436 * sy), 46)):
        pygame.draw.polygon(light_layer, (255, 226, 160, alpha), [
            head, (pool[0] - 150 * sx, pool[1]),
            (pool[0] + 150 * sx, pool[1])])
        pygame.draw.ellipse(light_layer, (255, 232, 175, alpha + 26),
                            (pool[0] - 170 * sx, pool[1] - 22 * sy,
                             340 * sx, 44 * sy))
    surface.blit(light_layer, (0, 0))

    # Refletores: um ao fundo (menor) e um próximo à direita (maior),
    # com poste plantado, base e sombra — profundidade e fonte de luz.
    _hero_floodlight(surface, int(702 * sx), int(160 * sy),
                     horizon + int(30 * sy), int(58 * sx), sx, sy)
    _hero_floodlight(surface, int(952 * sx), int(118 * sy),
                     int(430 * sy), int(86 * sx), sx, sy)

    # Pórtico de largada em treliça, pés plantados nas margens da
    # pista com base e sombra, luzes de largada com halo.
    gantry_c, _gy, _gh = _hero_track_point(0.02, width, height, horizon)
    beam_y = horizon - int(122 * sy)
    foot_y = horizon + int(54 * sy)
    for side in (-1, 1):
        px = gantry_c + side * 112 * sx
        shadow = pygame.Surface((int(84 * sx), int(16 * sy)),
                                pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 130), shadow.get_rect())
        surface.blit(shadow, (px - shadow.get_width() // 2,
                              foot_y - shadow.get_height() // 2))
        pygame.draw.polygon(surface, (14, 24, 50), [
            (px - 9 * sx, foot_y), (px + 9 * sx, foot_y),
            (px + 7 * sx, beam_y), (px - 7 * sx, beam_y)])
        pygame.draw.line(surface, cyan,
                         (px - side * 7 * sx, foot_y - 4 * sy),
                         (px - side * 6 * sx, beam_y + 6 * sy),
                         max(2, int(3 * sx)))
        pygame.draw.rect(surface, (24, 38, 68),
                         (px - 17 * sx, foot_y - 9 * sy,
                          34 * sx, 10 * sy),
                         border_radius=max(2, int(3 * sy)))
        # Escora diagonal do poste à viga.
        pygame.draw.line(surface, (14, 24, 50),
                         (px, foot_y - int(66 * sy)),
                         (gantry_c + side * 62 * sx, beam_y + int(34 * sy)),
                         max(2, int(6 * sx)))
    beam = pygame.Rect(int(gantry_c - 125 * sx), int(beam_y),
                       int(250 * sx), int(40 * sy))
    pygame.draw.rect(surface, navy, beam, border_radius=max(3, int(8 * sy)))
    # Treliça: cordas superior/inferior e diagonais.
    for frac in (0.08, 0.92):
        pygame.draw.line(surface, (86, 140, 190),
                         (beam.x + 6 * sx, beam.y + beam.height * frac),
                         (beam.right - 6 * sx, beam.y + beam.height * frac),
                         max(2, int(3 * sy)))
    for i in range(8):
        x0 = beam.x + beam.width * i / 8
        x1 = beam.x + beam.width * (i + 1) / 8
        pygame.draw.line(surface, (52, 92, 140),
                         (x0, beam.bottom - 4 * sy), (x1, beam.y + 4 * sy),
                         max(1, int(2.5 * sy)))
    pygame.draw.rect(surface, (86, 140, 190), beam, 2,
                     border_radius=max(3, int(8 * sy)))
    for lamp in range(5):
        lx = beam.centerx + int((lamp - 2) * 36 * sx)
        glow_r = int(26 * sx)
        glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        for r in range(glow_r, 0, -3):
            pygame.draw.circle(glow, (255, 205, 90,
                                      int(66 * (1 - r / glow_r) ** 2)),
                               (glow_r, glow_r), r)
        surface.blit(glow, (lx - glow_r, beam.centery - glow_r))
        pygame.draw.circle(surface, gold, (lx, beam.centery),
                           max(2, int(10 * sx)))
        pygame.draw.circle(surface, (255, 238, 180),
                           (lx - int(3 * sx), beam.centery - int(3 * sy)),
                           max(1, int(4 * sx)))
        pygame.draw.circle(surface, COLORS["ink"], (lx, beam.centery),
                           max(2, int(10 * sx)), 2)
    # Fita de luz sob a viga, caindo na linha de largada.
    pygame.draw.line(surface, cyan, (beam.x + 10 * sx, beam.bottom),
                     (beam.right - 10 * sx, beam.bottom),
                     max(2, int(4 * sy)))

    # Árvores variadas nas margens, com tamanho por profundidade.
    tree_color = (17, 74, 72)
    for tree_x, tree_y, size, kind, lean in (
            (70, 448, 104, "pine", -6), (168, 420, 76, "round", 4),
            (252, 440, 88, "pine", 8), (356, 412, 54, "bush", 0),
            (72, 540, 132, "pine", 6)):
        _hero_tree(surface, int(tree_x * sx), int(tree_y * sy),
                   int(size * sy), kind, tree_color, lean=int(lean * sx))


    # Adversários à frente: mesmo kart 3/4, simplificado e
    # desbotado pela distância (silhueta, sem detalhe miúdo).
    for kx, ky, kscale, kcolor in ((540, 402, 0.37, KART_COLORS[6]),
                                   (642, 418, 0.45, KART_COLORS[8])):
        muted = lerp_color(kcolor, (30, 52, 92), 0.34)
        _draw_hero_kart(surface, kx * sx, ky * sy, kscale * sx,
                        muted, detail=False, number=None)

    # Kart do jogador: 23% menor que na v3, à direita e abaixo do
    # pórtico (não o cobre), rodas com folga acima dos cartões.
    _draw_hero_kart(surface, 818 * sx, 432 * sy, 0.92 * sx,
                    KART_COLORS[0], detail=True, number=1)

    # Névoa do horizonte (profundidade, sem véu sobre a cena toda).
    fog_h = int(30 * sy)
    fog = pygame.Surface((width, fog_h), pygame.SRCALPHA)
    for y in range(fog_h):
        alpha = int(46 * math.sin(math.pi * y / max(1, fog_h - 1)))
        pygame.draw.line(fog, (120, 190, 215, alpha), (0, y), (width, y))
    surface.blit(fog, (0, horizon - fog_h // 2))

    if high_contrast:
        # Alto contraste: escurece só o topo p/ texto, sem véu total.
        veil = pygame.Surface((width, int(360 * sy)), pygame.SRCALPHA)
        for y in range(veil.get_height()):
            alpha = int(150 * (1 - y / max(1, veil.get_height())))
            pygame.draw.line(veil, (0, 0, 0, alpha), (0, y), (width, y))
        surface.blit(veil, (0, 0))
    return surface
