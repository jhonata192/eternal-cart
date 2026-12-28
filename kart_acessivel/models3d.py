"""Modelos 3D reais do Eternal Cart, gerados 100% por código.

Este módulo substitui a arte pseudo-3D (sprites desenhados de trás) por
malhas tridimensionais de verdade: vértices, faces triangulares, cor por
face e normais, prontas para um renderizador OpenGL (VBO/VAO) ou para um
renderizador por software (painter's algorithm / z-buffer em Python).

Nenhum asset de terceiros: cada modelo é construído proceduralmente a
partir de primitivas (caixas chanfradas, cilindros, esferas, cones,
toros, extrusões, lofts e tubos) escritas neste arquivo. As malhas são
originais do projeto e redistribuíveis junto com o jogo. Não há nenhuma
dependência além da biblioteca padrão: importar este módulo não exige
pygame, numpy nem janela aberta, então ele roda igual no Windows e no
Linux e pode ser testado headless.

Convenções (vale para TODOS os modelos):

* Unidade: metro. Um kart tem ~1,90 m de comprimento.
* Eixos: ``+X`` para a direita, ``+Y`` para cima, ``-Z`` para a frente
  (convenção OpenGL: a câmera padrão olha para ``-Z``). O bico do kart
  fica em ``Z`` negativo e a traseira/aerofólio em ``Z`` positivo.
* Origem: centro do modelo no plano do chão (``Y = 0`` é o solo; nada
  fica abaixo de zero, exceto a poça de óleo, que é plana em ``Y ~ 0``).
* Faces: triângulos com vértices em sentido anti-horário vistos de
  fora (winding CCW), então ``glEnable(GL_CULL_FACE)`` com
  ``glFrontFace(GL_CCW)`` funciona sem inverter nada.
* Cor: RGBA de inteiros 0-255 por face (``Mesh.colors``). Para OpenGL,
  ``Mesh.to_arrays()`` devolve floats 0.0-1.0 já expandidos.
* Pivôs: peças móveis (rodas) são malhas separadas cuja origem local é
  o próprio pivô (centro do eixo da roda). A posição do pivô no espaço
  do modelo vem em ``Model.pivots``. Para animar: translade até o pivô,
  gire (esterço em ``Y``, giro da roda em ``X``) e desenhe a malha local.

API principal (detalhes e exemplos em MODELOS_3D.md):

* ``build_kart(pilot_index, lod=0)`` -> ``Model`` com as peças
  ``body``, ``wheel_fl``, ``wheel_fr``, ``wheel_rl``, ``wheel_rr``.
* ``build_item_box(lod)``, ``build_item("turbo"|"escudo"|"oleo", lod)``.
* Cenário: ``build_tree``, ``build_pine``, ``build_palm``,
  ``build_sign``, ``build_lighthouse``, ``build_mountain``,
  ``build_grandstand``, ``build_cone``, ``build_tire_stack``,
  ``build_barrier``, ``build_start_gantry``, ``build_lamp_post``,
  ``build_rock``, ``build_bush``, ``build_flag_pole``.
* ``build_model(name, **kwargs)`` / ``list_models()`` / ``catalog()``.
* ``lod``: 0 = detalhe total, 1 = médio, 2 = leve (longe da câmera).
* ``Mesh``: ``vertices``, ``faces``, ``colors``, ``normals`` (por face),
  ``vertex_normals``, ``triangle_count``, ``bounding_box()``,
  ``transformed(matrix)``, ``to_arrays()`` (OpenGL) e ``to_obj()``.
* Matrizes 4x4 em tuplas de 16 floats (column-major, como o OpenGL):
  ``mat_identity``, ``mat_translation``, ``mat_rotation_x/y/z``,
  ``mat_scale``, ``mat_mul``, ``mat_apply``.

Acessibilidade: como no ``art.py``, cor nunca é o único identificador.
Cada piloto tem cor, padrão de pintura em geometria (faixas, bolinhas,
quadriculado, chamas...), desenho de capacete e o número em relevo na
placa traseira (dígitos de sete segmentos modelados), então daltonismo
não apaga quem é quem também em 3D. O gráfico continua nunca sendo o
único canal: posição, item e estado são anunciados por voz/som.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

__all__ = [
    "Mesh", "Model", "MeshBuilder",
    "KART_COLORS", "KART_COLOR_NAMES", "KART_PATTERNS", "ITEM_NAMES",
    "build_kart", "build_wheel", "build_item_box", "build_item",
    "build_oil_puddle", "build_tree", "build_pine", "build_palm",
    "build_sign", "build_lighthouse", "build_mountain",
    "build_grandstand", "build_cone", "build_tire_stack",
    "build_barrier", "build_start_gantry", "build_lamp_post",
    "build_rock", "build_bush", "build_flag_pole",
    "build_model", "list_models", "catalog",
    "to_render3d_mesh", "kart_for_render3d", "lod_for_distance",
    "build_runtime_kart", "RUNTIME_KART_TRIANGLE_BUDGETS",
    "RENDER3D_KART_SCALE", "KART_WHEEL_PIVOTS",
    "mat_identity", "mat_translation", "mat_rotation_x",
    "mat_rotation_y", "mat_rotation_z", "mat_scale", "mat_mul",
    "mat_apply", "shade", "lerp_color",
]

# ---------------------------------------------------------------------------
# Paleta (mesma ordem de art.py: índice 0 = jogador)
# ---------------------------------------------------------------------------

KART_COLORS = [
    (0, 170, 255), (235, 55, 55), (255, 140, 0), (155, 80, 230),
    (40, 200, 90), (255, 90, 180), (250, 210, 40), (0, 200, 190),
    (240, 240, 240), (120, 200, 60),
]
KART_COLOR_NAMES = [
    "azul", "vermelho", "laranja", "roxo", "verde",
    "rosa", "amarelo", "turquesa", "branco", "verde-limao",
]
KART_PATTERNS = [
    "faixa-central", "diagonal", "quadriculado", "bolinhas",
    "faixas-duplas", "ziguezague", "metade", "faixas-horizontais",
    "contorno", "chamas",
]
ITEM_NAMES = ("turbo", "escudo", "oleo", "casco", "recuperacao", "raio")
_ITEM_ALIASES = {
    "turbo": "turbo", "boost": "turbo", "cogumelo": "turbo",
    "escudo": "escudo", "shield": "escudo", "estrela": "escudo",
    "oleo": "oleo", "óleo": "oleo", "oil": "oleo", "banana": "oleo",
    "casco": "casco", "shell": "casco",
    "recuperacao": "recuperacao", "recuperação": "recuperacao",
    "raio": "raio", "lightning": "raio",
}

_WHITE = (250, 250, 250)
_INK = (14, 16, 28)
_GOLD = (255, 196, 0)
_GOLD_DARK = (196, 128, 0)
_CYAN = (0, 186, 255)
_CYAN_LIGHT = (150, 230, 255)
_RED = (235, 55, 55)
_TIRE = (22, 22, 28)
_TIRE_SIDE = (34, 34, 42)
_METAL = (168, 174, 186)
_METAL_DARK = (92, 96, 108)
_CHROME = (205, 212, 222)
_SEAT = (26, 28, 44)
_SKIN = (238, 183, 140)
_TRUNK = (112, 76, 46)
_TRUNK_DARK = (88, 58, 36)


def shade(color, factor):
    """Clareia (factor > 1) ou escurece (factor < 1) uma cor RGB."""
    return tuple(max(0, min(255, int(c * factor))) for c in color[:3])


def lerp_color(first, second, ratio):
    """Mistura duas cores RGB; ratio 0 = first, 1 = second."""
    ratio = max(0.0, min(1.0, float(ratio)))
    return tuple(int(first[i] + (second[i] - first[i]) * ratio)
                 for i in range(3))


def _rgba(color):
    if len(color) == 4:
        return tuple(max(0, min(255, int(c))) for c in color)
    return (int(color[0]), int(color[1]), int(color[2]), 255)


# ---------------------------------------------------------------------------
# Matrizes 4x4 (column-major, como o OpenGL: m[coluna * 4 + linha])
# ---------------------------------------------------------------------------

def mat_identity():
    return (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


def mat_translation(x, y, z):
    return (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0, float(x), float(y), float(z), 1.0)


def mat_rotation_x(angle):
    """Rotação em torno de X (giro da roda), ângulo em radianos."""
    c, s = math.cos(angle), math.sin(angle)
    return (1.0, 0.0, 0.0, 0.0, 0.0, c, s, 0.0,
            0.0, -s, c, 0.0, 0.0, 0.0, 0.0, 1.0)


def mat_rotation_y(angle):
    """Rotação em torno de Y (esterço / direção do kart), radianos."""
    c, s = math.cos(angle), math.sin(angle)
    return (c, 0.0, -s, 0.0, 0.0, 1.0, 0.0, 0.0,
            s, 0.0, c, 0.0, 0.0, 0.0, 0.0, 1.0)


def mat_rotation_z(angle):
    """Rotação em torno de Z (inclinação lateral), radianos."""
    c, s = math.cos(angle), math.sin(angle)
    return (c, s, 0.0, 0.0, -s, c, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


def mat_scale(x, y=None, z=None):
    if y is None:
        y = x
    if z is None:
        z = x
    return (float(x), 0.0, 0.0, 0.0, 0.0, float(y), 0.0, 0.0,
            0.0, 0.0, float(z), 0.0, 0.0, 0.0, 0.0, 1.0)


def mat_mul(a, b):
    """``a * b``: aplica ``b`` primeiro, depois ``a`` (convenção OpenGL)."""
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(
                a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return tuple(out)


def mat_apply(matrix, point):
    """Aplica a matriz 4x4 a um ponto (x, y, z)."""
    x, y, z = point
    m = matrix
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def _mat_apply_dir(matrix, direction):
    x, y, z = direction
    m = matrix
    return (m[0] * x + m[4] * y + m[8] * z,
            m[1] * x + m[5] * y + m[9] * z,
            m[2] * x + m[6] * y + m[10] * z)


# ---------------------------------------------------------------------------
# Vetores (tuplas de 3 floats)
# ---------------------------------------------------------------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale_v(v, s):
    return (v[0] * s, v[1] * s, v[2] * s)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(v):
    length = math.sqrt(_dot(v, v))
    if length < 1e-12:
        return (0.0, 1.0, 0.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def _basis(axis):
    """Dois vetores unitários perpendiculares a ``axis`` (u, v)."""
    axis = _norm(axis)
    helper = (0.0, 1.0, 0.0) if abs(axis[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = _norm(_cross(helper, axis))
    v = _cross(axis, u)
    return u, v


# ---------------------------------------------------------------------------
# Mesh e Model
# ---------------------------------------------------------------------------

@dataclass
class Mesh:
    """Uma malha triangular com cor por face.

    ``vertices``: tupla de (x, y, z) em metros.
    ``faces``: tupla de (i, j, k) índices em ``vertices``, CCW de fora.
    ``colors``: tupla de RGBA (0-255), um por face, mesma ordem.
    ``normals``: normal unitária de cada face (flat shading).
    ``vertex_normals``: média das normais das faces de cada vértice
    (smooth shading), calculada sob demanda e guardada em cache.
    """

    name: str
    vertices: tuple
    faces: tuple
    colors: tuple
    _vertex_normals: tuple = field(default=None, repr=False)
    _normals: tuple = field(default=None, repr=False)

    @property
    def triangle_count(self):
        return len(self.faces)

    @property
    def vertex_count(self):
        return len(self.vertices)

    @property
    def normals(self):
        if self._normals is None:
            out = []
            for i, j, k in self.faces:
                a = self.vertices[i]
                b = self.vertices[j]
                c = self.vertices[k]
                ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
                vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
                nx = uy * vz - uz * vy
                ny = uz * vx - ux * vz
                nz = ux * vy - uy * vx
                length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                out.append((nx / length, ny / length, nz / length))
            self._normals = tuple(out)
        return self._normals

    @property
    def vertex_normals(self):
        if self._vertex_normals is None:
            acc = [[0.0, 0.0, 0.0] for _ in self.vertices]
            for (i, j, k), normal in zip(self.faces, self.normals):
                for idx in (i, j, k):
                    acc[idx][0] += normal[0]
                    acc[idx][1] += normal[1]
                    acc[idx][2] += normal[2]
            self._vertex_normals = tuple(
                _norm(tuple(v)) for v in acc)
        return self._vertex_normals

    def bounding_box(self):
        """((min_x, min_y, min_z), (max_x, max_y, max_z)) em metros."""
        xs = [v[0] for v in self.vertices]
        ys = [v[1] for v in self.vertices]
        zs = [v[2] for v in self.vertices]
        return ((min(xs), min(ys), min(zs)),
                (max(xs), max(ys), max(zs)))

    def dimensions(self):
        """(largura X, altura Y, comprimento Z) em metros."""
        low, high = self.bounding_box()
        return tuple(high[i] - low[i] for i in range(3))

    def transformed(self, matrix, name=None):
        """Nova malha com a matriz aplicada aos vértices."""
        return Mesh(name or self.name,
                    tuple(mat_apply(matrix, v) for v in self.vertices),
                    self.faces, self.colors)

    def translated(self, x, y, z, name=None):
        return self.transformed(mat_translation(x, y, z), name)

    def to_arrays(self, smooth=False):
        """Arrays planos prontos para OpenGL (listas de floats/ints).

        Devolve dict com ``positions`` (3 floats/vértice expandido),
        ``normals`` (3), ``colors`` (4 floats 0-1) e ``indices``
        (0..N-1, pois os vértices já vêm expandidos por face para a
        cor e a normal flat funcionarem sem atributo por face).
        Com ``smooth=True`` usa as normais médias por vértice.
        """
        positions, normals, colors = [], [], []
        face_normals = self.normals
        vertex_normals = self.vertex_normals if smooth else None
        for face_index, (i, j, k) in enumerate(self.faces):
            color = self.colors[face_index]
            rgba = [c / 255.0 for c in color]
            for idx in (i, j, k):
                positions.extend(self.vertices[idx])
                normal = (vertex_normals[idx] if smooth
                          else face_normals[face_index])
                normals.extend(normal)
                colors.extend(rgba)
        return {
            "positions": positions,
            "normals": normals,
            "colors": colors,
            "indices": list(range(len(self.faces) * 3)),
        }

    def to_obj(self, vertex_offset=0, object_name=None):
        """Texto Wavefront OBJ + MTL desta malha, com vértices soldados.

        Devolve ``(texto_obj, texto_mtl, novo_offset)`` para concatenar
        várias peças num arquivo só. A cor por face vira material MTL
        (um por cor distinta, nome ``cor-rrggbb``); normais não são
        exportadas (o visualizador calcula) — a fonte oficial de cor e
        normal continua sendo ``colors``/``normals``/``to_arrays()``.
        Soldar os vértices coincidentes deixa o arquivo ~6x menor que
        expandir um vértice por canto de triângulo.
        """
        welded = {}
        vertices = []
        remap = []
        for vertex in self.vertices:
            key = (round(vertex[0], 5), round(vertex[1], 5),
                   round(vertex[2], 5))
            index = welded.get(key)
            if index is None:
                index = len(vertices)
                welded[key] = index
                vertices.append(vertex)
            remap.append(index)
        lines = [f"o {object_name or self.name}"]
        for vertex in vertices:
            lines.append(f"v {vertex[0]:.5f} {vertex[1]:.5f} "
                         f"{vertex[2]:.5f}")
        materials = {}
        current = None
        for face, color in zip(self.faces, self.colors):
            material = "cor-%02x%02x%02x" % color[:3]
            materials.setdefault(material, color)
            if material != current:
                lines.append(f"usemtl {material}")
                current = material
            i, j, k = (vertex_offset + remap[idx] + 1 for idx in face)
            lines.append(f"f {i} {j} {k}")
        mtl_lines = []
        for material in sorted(materials):
            color = materials[material]
            mtl_lines.append(f"newmtl {material}")
            mtl_lines.append("Kd %.4f %.4f %.4f"
                             % tuple(c / 255.0 for c in color[:3]))
            mtl_lines.append("d %.3f" % (color[3] / 255.0))
            mtl_lines.append("")
        return ("\n".join(lines) + "\n", "\n".join(mtl_lines),
                vertex_offset + len(vertices))

@dataclass
class Model:
    """Um modelo completo: peças nomeadas + pivôs das peças móveis.

    ``parts``: dict nome -> ``Mesh`` em coordenadas LOCAIS da peça
    (a origem da peça é o seu pivô). ``pivots``: dict nome -> (x, y, z)
    onde a peça entra no espaço do modelo. Peças sem pivô já estão em
    coordenadas do modelo (pivô implícito na origem).
    """

    name: str
    parts: dict
    pivots: dict = field(default_factory=dict)
    description: str = ""

    @property
    def triangle_count(self):
        return sum(part.triangle_count for part in self.parts.values())

    def part_world(self, part_name):
        """Malha da peça já transladada para o espaço do modelo."""
        mesh = self.parts[part_name]
        pivot = self.pivots.get(part_name)
        if pivot is None:
            return mesh
        return mesh.translated(*pivot)

    def merged(self, name=None):
        """Todas as peças numa malha só, em coordenadas do modelo.

        Serve para render estático, exportação OBJ e bounding box.
        Para animar rodas, desenhe peça a peça com os pivôs.
        """
        vertices, faces, colors = [], [], []
        for part_name in self.parts:
            mesh = self.part_world(part_name)
            offset = len(vertices)
            vertices.extend(mesh.vertices)
            faces.extend(tuple(idx + offset for idx in face)
                         for face in mesh.faces)
            colors.extend(mesh.colors)
        return Mesh(name or self.name, tuple(vertices), tuple(faces),
                    tuple(colors))

    def bounding_box(self):
        return self.merged().bounding_box()

    def dimensions(self):
        return self.merged().dimensions()

    def to_obj(self, mtl_filename=None):
        """``(texto_obj, texto_mtl)`` com um objeto ``o`` por peça.

        As peças entram em posição de repouso (rodas nos pivôs, caixa
        flutuando). ``mtl_filename`` é o nome gravado na linha
        ``mtllib``; sem ele, a linha é omitida e quem grava decide.
        """
        chunks, materials, offset = [], {}, 0
        for part_name in self.parts:
            text, mtl, offset = self.part_world(part_name).to_obj(
                offset, object_name=part_name)
            chunks.append(text)
            for block in mtl.split("\n\n"):
                if block.strip():
                    materials[block.splitlines()[0]] = block
        header = f"mtllib {mtl_filename}\n" if mtl_filename else ""
        mtl_text = "\n\n".join(materials[key]
                                 for key in sorted(materials)) + "\n"
        return header + "".join(chunks), mtl_text

def _lod_segments(lod, high, medium, low):
    return (high, medium, low)[max(0, min(2, int(lod)))]


def _detail(lod):
    """True quando o LOD merece detalhe fino (parafusos, sulcos...)."""
    return int(lod) == 0


# ---------------------------------------------------------------------------
# MeshBuilder: primitivas procedurais
# ---------------------------------------------------------------------------

class MeshBuilder:
    """Acumula triângulos e fecha uma ``Mesh``.

    Todas as primitivas geram winding CCW visto de fora e aceitam cor
    RGB ou RGBA. Vértices coincidentes NÃO são soldados (cada primitiva
    traz os seus), o que mantém normais flat e cor por face exatas; o
    custo é pequeno nos tamanhos deste jogo.
    """

    _rgba_cache = {}

    def __init__(self, name="mesh"):
        self.name = name
        self._vertices = []
        self._faces = []
        self._colors = []

    @classmethod
    def _cached_rgba(cls, color):
        rgba = cls._rgba_cache.get(color)
        if rgba is None:
            rgba = _rgba(color)
            cls._rgba_cache[color] = rgba
        return rgba

    def tri(self, a, b, c, color):
        """Um triângulo; ordem anti-horária vista de fora."""
        base = len(self._vertices)
        self._vertices.extend((a, b, c))
        self._faces.append((base, base + 1, base + 2))
        self._colors.append(self._cached_rgba(color))
        return self

    def quad(self, a, b, c, d, color):
        """Quadrilátero a-b-c-d (anti-horário de fora) em 2 triângulos."""
        base = len(self._vertices)
        self._vertices.extend((a, b, c, a, c, d))
        self._faces.append((base, base + 1, base + 2))
        self._faces.append((base + 3, base + 4, base + 5))
        rgba = self._cached_rgba(color)
        self._colors.append(rgba)
        self._colors.append(rgba)
        return self

    def polygon(self, points, color):
        """Polígono convexo plano (leque a partir do primeiro ponto)."""
        for i in range(1, len(points) - 1):
            self.tri(points[0], points[i], points[i + 1], color)
        return self

    # -- caixas -----------------------------------------------------------

    def box(self, center, size, color, rotation=None):
        """Caixa alinhada aos eixos (``rotation`` = matriz 4x4 opcional).

        ``center`` e ``size`` em metros. Com ``rotation``, a caixa gira
        em torno do próprio centro (a translação da matriz é ignorada).
        """
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        corners = [(sx * hx, sy * hy, sz * hz)
                   for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        if rotation is not None:
            corners = [_mat_apply_dir(rotation, c) for c in corners]
        p = [_add(center, c) for c in corners]
        # índices: x*4 + y*2 + z, com -1 -> 0 e +1 -> 1
        faces = [
            (1, 3, 7, 5),  # +X
            (4, 6, 2, 0),  # -X
            (2, 6, 7, 3),  # +Y
            (0, 1, 5, 4),  # -Y
            (4, 5, 7, 6),  # +Z
            (0, 2, 3, 1),  # -Z
        ]
        for a, b, c, d in faces:
            self.quad(p[d], p[c], p[b], p[a], color)
        return self

    def chamfered_box(self, center, size, chamfer, color, top_color=None):
        """Caixa com cantos verticais chanfrados (carroceria, blocos).

        O chanfro corta os 4 cantos verticais, o que já tira o ar de
        "caixa de papelão" sem custar quase nada. ``top_color`` pinta a
        tampa de outra cor (teto, tampo de bloco).
        """
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        ch = min(chamfer, hx * 0.9, hz * 0.9)
        ring = [(-hx + ch, -hz), (hx - ch, -hz), (hx, -hz + ch),
                (hx, hz - ch), (hx - ch, hz), (-hx + ch, hz),
                (-hx, hz - ch), (-hx, -hz + ch)]
        bottom = [(center[0] + x, center[1] - hy, center[2] + z)
                  for x, z in ring]
        top = [(center[0] + x, center[1] + hy, center[2] + z)
               for x, z in ring]
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            self.quad(bottom[j], bottom[i], top[i], top[j], color)
        self.polygon(list(reversed(top)), top_color or color)
        self.polygon(bottom, shade(color, 0.7))
        return self

    def wedge(self, center, size, color, slope_axis="z", flip=False):
        """Cunha: prisma triangular (rampa, bico, telhado).

        Com ``slope_axis="z"`` a aresta alta fica em ``+Z`` (traseira) e
        a rampa desce para a frente (``-Z``); ``flip=True`` inverte.
        Com ``slope_axis="x"`` a aresta alta fica em ``-X``.
        """
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        cx, cy, cz = center
        if slope_axis == "z":
            high = -hz if flip else hz
            a = (cx - hx, cy - hy, cz - hz)
            b = (cx + hx, cy - hy, cz - hz)
            c = (cx + hx, cy - hy, cz + hz)
            d = (cx - hx, cy - hy, cz + hz)
            e = (cx - hx, cy + hy, cz + high)
            f = (cx + hx, cy + hy, cz + high)
            if flip:
                self.quad(d, a, b, c, shade(color, 0.7))
                self.quad(d, c, f, e, color)               # rampa
                self.quad(b, a, e, f, color)               # parede alta
                self.tri(d, e, a, shade(color, 0.88))
                self.tri(c, b, f, shade(color, 0.88))
            else:
                self.quad(b, c, d, a, shade(color, 0.7))   # base
                self.quad(e, f, b, a, color)               # rampa
                self.quad(f, e, d, c, color)               # parede alta
                self.tri(d, e, a, shade(color, 0.88))      # lado -X
                self.tri(f, c, b, shade(color, 0.88))      # lado +X
        else:
            high = hx if flip else -hx
            a = (cx - hx, cy - hy, cz - hz)
            b = (cx + hx, cy - hy, cz - hz)
            c = (cx + hx, cy - hy, cz + hz)
            d = (cx - hx, cy - hy, cz + hz)
            e = (cx + high, cy + hy, cz - hz)
            f = (cx + high, cy + hy, cz + hz)
            self.quad(b, c, d, a, shade(color, 0.7))
            self.quad(e, f, c, b, color) if flip else \
                self.quad(f, e, a, d, color)               # parede alta
            self.quad(f, e, b, c, color) if not flip else \
                self.quad(e, f, d, a, color)               # rampa
            self.tri(e, b, a, shade(color, 0.88))          # frente -Z
            self.tri(c, f, d, shade(color, 0.88))          # trás +Z
        return self

    # -- sólidos de revolução e tubos --------------------------------------

    def cylinder(self, start, end, radius_start, radius_end, color,
                 segments=14, cap_start=True, cap_end=True,
                 color_end=None):
        """Cilindro/cone truncado entre dois pontos (eixo livre).

        ``radius_end=0`` vira cone. ``color_end`` faz degradê por faixa
        (usado em troncos e montanhas). Tampas em leque.
        """
        axis = _sub(end, start)
        u, v = _basis(axis)
        cosines = [math.cos(2 * math.pi * i / segments)
                   for i in range(segments)]
        sines = [math.sin(2 * math.pi * i / segments)
                 for i in range(segments)]
        rings = []
        for center, radius in ((start, radius_start), (end, radius_end)):
            ring = []
            for i in range(segments):
                ring.append((
                    center[0] + (u[0] * cosines[i] + v[0] * sines[i]) * radius,
                    center[1] + (u[1] * cosines[i] + v[1] * sines[i]) * radius,
                    center[2] + (u[2] * cosines[i] + v[2] * sines[i]) * radius,
                ))
            rings.append(ring)
        for i in range(segments):
            j = (i + 1) % segments
            face_color = color
            if color_end is not None:
                face_color = lerp_color(color, color_end, 0.5)
            if radius_end <= 1e-9:
                self.tri(rings[0][i], rings[0][j], end, face_color)
            elif radius_start <= 1e-9:
                self.tri(start, rings[1][j], rings[1][i], face_color)
            else:
                self.quad(rings[0][i], rings[0][j], rings[1][j],
                          rings[1][i], face_color)
        if cap_start and radius_start > 1e-9:
            for i in range(segments):
                j = (i + 1) % segments
                self.tri(start, rings[0][j], rings[0][i],
                         shade(color, 0.82))
        if cap_end and radius_end > 1e-9:
            cap_color = shade(color_end or color, 1.08)
            for i in range(segments):
                j = (i + 1) % segments
                self.tri(end, rings[1][i], rings[1][j], cap_color)
        return self

    def tube(self, points, radius, color, segments=10, radius_end=None):
        """Tubo ao longo de uma polilinha (escapamento, galho, arco)."""
        for i in range(len(points) - 1):
            r0 = radius
            r1 = radius if radius_end is None else (
                radius + (radius_end - radius) * (i + 1) / (len(points) - 1))
            self.cylinder(points[i], points[i + 1], r0, r1, color,
                          segments=segments,
                          cap_start=(i == 0),
                          cap_end=(i == len(points) - 2))
        return self

    def sphere(self, center, radii, color, lat_segments=10,
               lon_segments=14, phi_start=0.0, phi_end=math.pi,
               theta_start=0.0, theta_end=2 * math.pi):
        """Esfera/elipsoide. ``radii`` = (rx, ry, rz) em metros.

        ``phi`` é o ângulo a partir do topo (+Y) e ``theta`` gira em
        torno de Y a partir de +X em direção a +Z; faixas parciais
        servem para viseira de capacete, cúpula do escudo e copas.
        """
        if isinstance(radii, (int, float)):
            radii = (radii, radii, radii)

        phis = [phi_start + (phi_end - phi_start) * i / lat_segments
                for i in range(lat_segments + 1)]
        thetas = [theta_start + (theta_end - theta_start) * j / lon_segments
                  for j in range(lon_segments + 1)]
        sin_phi = [math.sin(p) for p in phis]
        cos_phi = [math.cos(p) for p in phis]
        sin_theta = [math.sin(t) for t in thetas]
        cos_theta = [math.cos(t) for t in thetas]
        cx, cy, cz = center
        rx, ry, rz = radii
        grid = [[(cx + rx * sin_phi[i] * cos_theta[j],
                  cy + ry * cos_phi[i],
                  cz + rz * sin_phi[i] * sin_theta[j])
                 for j in range(lon_segments + 1)]
                for i in range(lat_segments + 1)]

        for i in range(lat_segments):
            for j in range(lon_segments):
                a = grid[i][j]
                b = grid[i][j + 1]
                c = grid[i + 1][j + 1]
                d = grid[i + 1][j]
                if i == 0 and phi_start == 0.0:
                    self.tri(a, c, d, color)
                elif i == lat_segments - 1 and phi_end >= math.pi - 1e-9:
                    self.tri(a, b, d, color)
                else:
                    self.quad(a, b, c, d, color)
        return self

    def torus(self, center, major_radius, minor_radius, color,
              major_segments=18, minor_segments=10, axis="x"):
        """Toro (pneu empilhado, volante). ``axis`` é o eixo do furo."""
        rotation = {"x": mat_rotation_z(math.pi / 2),
                    "y": mat_identity(),
                    "z": mat_rotation_x(math.pi / 2)}[axis]

        def point(i, j):
            theta = 2 * math.pi * i / major_segments
            phi = 2 * math.pi * j / minor_segments
            ring = major_radius + minor_radius * math.cos(phi)
            local = (ring * math.cos(theta), minor_radius * math.sin(phi),
                     ring * math.sin(theta))
            return _add(center, _mat_apply_dir(rotation, local))

        for i in range(major_segments):
            for j in range(minor_segments):
                a = point(i, j)
                b = point(i + 1, j)
                c = point(i + 1, j + 1)
                d = point(i, j + 1)
                self.quad(a, d, c, b, color)
        return self

    def lathe_x(self, profile, color, segments=24, color_fn=None):
        """Revolução em torno do eixo X (roda: perfil (x, raio)).

        ``color_fn(x, raio)`` pode trocar a cor por faixa do perfil
        (pneu x aro x cubo na mesma peça).
        """
        rings = []
        for x, radius in profile:
            ring = []
            for i in range(segments):
                angle = 2 * math.pi * i / segments
                ring.append((x, radius * math.cos(angle),
                             radius * math.sin(angle)))
            rings.append(ring)
        for s in range(len(profile) - 1):
            face_color = color
            if color_fn is not None:
                face_color = color_fn(
                    (profile[s][0] + profile[s + 1][0]) / 2,
                    (profile[s][1] + profile[s + 1][1]) / 2)
            for i in range(segments):
                j = (i + 1) % segments
                self.quad(rings[s][i], rings[s][j], rings[s + 1][j],
                           rings[s + 1][i], face_color)
        return self

    def extrude(self, points, depth_vector, color, cap_color=None):
        """Extruda um polígono plano convexo ao longo de um vetor.

        ``points`` em ordem anti-horária vistos do lado para onde
        ``depth_vector`` aponta ao contrário... na prática: desenhe o
        contorno visto de frente (de onde a peça será vista) e extrude
        para trás. Usado em raio do turbo, escudo, placas e aerofólio.
        """
        front = list(points)
        back = [_add(p, depth_vector) for p in points]
        self.polygon(list(reversed(front)), cap_color or color)
        self.polygon(back, shade(cap_color or color, 0.85))
        for i in range(len(points)):
            j = (i + 1) % len(points)
            self.quad(front[i], front[j], back[j], back[i], color)
        return self

    def loft(self, sections, color, cap_start=True, cap_end=True,
             color_fn=None):
        """Liga anéis de pontos (mesma contagem) em sequência.

        É a primitiva da carroceria: cada seção é o contorno do kart
        numa posição Z, do bico à traseira. ``color_fn(indice)`` pinta
        cada faixa entre seções.
        """
        for s in range(len(sections) - 1):
            face_color = color_fn(s) if color_fn else color
            ring_a, ring_b = sections[s], sections[s + 1]
            for i in range(len(ring_a)):
                j = (i + 1) % len(ring_a)
                self.quad(ring_a[i], ring_a[j], ring_b[j], ring_b[i],
                           face_color)
        if cap_start:
            self.polygon(list(reversed(sections[0])), shade(color, 0.9))
        if cap_end:
            self.polygon(sections[-1], shade(color, 0.9))
        return self

    def disc(self, center, radius_x, radius_z, color, segments=20,
             wobble=0.0, seed=0):
        """Disco plano no chão (poça, sombra projetada, base)."""
        rng = random.Random(seed)
        points = []
        for i in range(segments):
            angle = 2 * math.pi * i / segments
            factor = 1.0 + (rng.uniform(-wobble, wobble) if wobble else 0.0)
            points.append((center[0] + radius_x * factor * math.cos(angle),
                           center[1],
                           center[2] + radius_z * factor * math.sin(angle)))
        for i in range(segments):
            j = (i + 1) % segments
            self.tri(center, points[j], points[i], color)
        return self

    def merge(self, mesh, matrix=None):
        """Incorpora outra malha (com transformação opcional)."""
        if matrix is not None:
            mesh = mesh.transformed(matrix)
        offset = len(self._vertices)
        self._vertices.extend(mesh.vertices)
        self._faces.extend(tuple(idx + offset for idx in face)
                           for face in mesh.faces)
        self._colors.extend(mesh.colors)
        return self

    def build(self):
        return Mesh(self.name, tuple(self._vertices), tuple(self._faces),
                    tuple(self._colors))


# ---------------------------------------------------------------------------
# Roda (peça móvel: origem local = centro do eixo, eixo ao longo de X)
# ---------------------------------------------------------------------------

def build_wheel(radius=0.20, width=0.19, color=(0, 170, 255), lod=0,
                name="wheel"):
    """Roda completa: pneu, banda de rodagem, aro, raios, cubo e freio.

    A origem local é o centro do eixo e o eixo é o ``X`` local: girar a
    roda é ``mat_rotation_x(angulo)`` e esterçar é compor
    ``mat_rotation_y(esterco)`` por fora (ver MODELOS_3D.md). A roda é
    simétrica dos dois lados, então a mesma malha serve para esquerda e
    direita sem espelhar (espelhar inverteria o winding).
    """
    segments = _lod_segments(lod, 24, 18, 12)
    tread_count = _lod_segments(lod, 18, 12, 0)
    b = MeshBuilder(name)
    hw = width / 2
    profile = [
        (-hw, radius * 0.16), (-hw, radius * 0.58),
        (-hw * 0.86, radius * 0.84), (-hw * 0.55, radius * 0.97),
        (0.0, radius), (hw * 0.55, radius * 0.97),
        (hw * 0.86, radius * 0.84), (hw, radius * 0.58),
        (hw, radius * 0.16),
    ]

    def profile_color(x, r):
        if r > radius * 0.80:
            return _TIRE
        if r > radius * 0.30:
            return _METAL
        return color

    b.lathe_x(profile, _TIRE, segments=segments, color_fn=profile_color)
    # Tampas do cubo (discos nos dois lados, na cor do piloto).
    for side in (-1, 1):
        b.cylinder((side * hw * 0.92, 0, 0), (side * (hw + 0.012), 0, 0),
                   radius * 0.30, radius * 0.30, color,
                   segments=_lod_segments(lod, 12, 10, 8))
        b.cylinder((side * (hw + 0.012), 0, 0),
                   (side * (hw + 0.030), 0, 0),
                   radius * 0.13, radius * 0.13, _METAL_DARK,
                   segments=10)
    # Raios do aro nos dois lados.
    spokes = _lod_segments(lod, 5, 5, 0)
    for side in (-1, 1):
        for i in range(spokes):
            angle = 2 * math.pi * i / spokes + 0.3
            center = (side * (hw + 0.004),
                      radius * 0.42 * math.cos(angle),
                      radius * 0.42 * math.sin(angle))
            b.box(center, (0.018, radius * 0.62, radius * 0.20),
                  _CHROME, rotation=mat_rotation_x(-angle))
        if _detail(lod):
            for i in range(4):  # porcas
                angle = 2 * math.pi * i / 4 + 0.4
                y = radius * 0.20 * math.cos(angle)
                z = radius * 0.20 * math.sin(angle)
                b.cylinder((side * hw, y, z),
                           (side * (hw + 0.026), y, z),
                           0.014, 0.014, _INK, segments=6)
    # Disco de freio (visível por dentro do aro).
    b.cylinder((-width * 0.18, 0, 0), (width * 0.18, 0, 0),
               radius * 0.52, radius * 0.52, shade(_METAL, 0.8),
               segments=segments, cap_start=False, cap_end=False)
    # Blocos da banda de rodagem: é o que mostra a roda girando.
    for i in range(tread_count):
        angle = 2 * math.pi * i / tread_count
        center = (0.0, (radius - 0.016) * math.cos(angle),
                  (radius - 0.016) * math.sin(angle))
        b.box(center, (width * 0.94, 0.020, radius * 0.22),
              _TIRE_SIDE, rotation=mat_rotation_x(-angle))
    return b.build()


# ---------------------------------------------------------------------------
# Número em relevo (sete segmentos modelados: identidade sem cor)
# ---------------------------------------------------------------------------

_SEGMENTS = {
    # a b c d e f g (clássico mostrador de sete segmentos)
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd",
    "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
    "8": "abcdefg", "9": "abfgcd",
}


def _digit(b, digit, center, width, height, depth, color, facing=1):
    """Um dígito de sete segmentos em relevo no plano XY (frente +Z).

    ``facing=-1`` espelha em X para a placa dianteira ser lida de
    frente (quem olha o kart vindo), sem inverter o winding.
    """
    t = width * 0.24  # espessura do segmento
    w, h = width, height
    # segmento: (dx, dy, largura, altura) relativos ao centro
    layout = {
        "a": (0, h / 2 - t / 2, w, t),
        "g": (0, 0, w, t),
        "d": (0, -h / 2 + t / 2, w, t),
        "f": (-w / 2 + t / 2, h / 4, t, h / 2),
        "b": (w / 2 - t / 2, h / 4, t, h / 2),
        "e": (-w / 2 + t / 2, -h / 4, t, h / 2),
        "c": (w / 2 - t / 2, -h / 4, t, h / 2),
    }
    for segment in _SEGMENTS[str(digit)]:
        dx, dy, sw, sh = layout[segment]
        b.box((center[0] + facing * dx, center[1] + dy, center[2]),
              (sw, sh, depth), color)


def _number_plate(b, number, center, radius, color, facing=1, lod=0):
    """Placa circular branca com o número em relevo (traseira/frente)."""
    depth = 0.028
    b.cylinder((center[0], center[1], center[2] - facing * depth / 2),
               (center[0], center[1], center[2] + facing * depth / 2),
               radius, radius, _WHITE,
               segments=_lod_segments(lod, 18, 14, 10))
    b.torus((center[0], center[1], center[2] + facing * depth / 2),
            radius * 0.94, radius * 0.07, color,
            major_segments=_lod_segments(lod, 18, 14, 10),
            minor_segments=5, axis="z")
    text = str(number)
    digit_w = radius * (0.62 if len(text) == 1 else 0.46)
    digit_h = radius * 1.05
    total = digit_w * len(text) + radius * 0.14 * (len(text) - 1)
    for i, digit in enumerate(text):
        x = center[0] - facing * (total / 2 - digit_w / 2
                                  - i * (digit_w + radius * 0.14))
        _digit(b, digit,
               (x, center[1], center[2] + facing * (depth / 2 + 0.008)),
               digit_w, digit_h, 0.016, _INK, facing=facing)


# ---------------------------------------------------------------------------
# Padrão de pintura do piloto (geometria, não textura)
# ---------------------------------------------------------------------------

def _paint_pattern(b, index, color, lod):
    """Decalques em relevo do piloto sobre bico, sidepods e traseira.

    Cada padrão de ``KART_PATTERNS`` vira geometria fina (5-10 mm acima
    da superfície, sem z-fighting): é o que separa os pilotos sem
    depender da cor, igual ao desenho 2D do ``art.py``.
    """
    white, ink, gold = _WHITE, _INK, _GOLD
    dark = shade(color, 0.55)
    # Superfícies de referência (devem casar com build_kart):
    #   bico: topo inclinado em torno de y=0.37, z de -0.95 a -0.55
    #   sidepod: face externa x=+-0.525, y 0.17-0.43, z -0.38 a 0.48
    #   traseira: painel em z=0.815, y 0.20-0.46, x -0.38 a 0.38
    nose_tilt = mat_rotation_x(-0.16)

    def nose_stripe(x, width, stripe_color, z=-0.74, length=0.42):
        b.box((x, 0.385, z), (width, 0.012, length), stripe_color,
              rotation=nose_tilt)

    def side_stripe(side, y, height, stripe_color, z=0.05, length=0.80,
                    tilt=0.0):
        b.box((side * 0.530, y, z), (0.012, height, length), stripe_color,
              rotation=mat_rotation_x(tilt) if tilt else None)

    def rear_stripe(y, height, stripe_color, x=0.0, width=0.72,
                    tilt=0.0):
        b.box((x, y, 0.822), (width, height, 0.012), stripe_color,
              rotation=mat_rotation_z(tilt) if tilt else None)

    if index == 0:      # faixa central + chevrons dourados
        nose_stripe(0.0, 0.16, white)
        for z in (-0.78, -0.60):
            for side in (-1, 1):
                b.box((side * 0.085, 0.398, z), (0.20, 0.014, 0.055),
                      gold, rotation=mat_mul(
                          nose_tilt, mat_rotation_y(side * 0.62)))
        for side in (-1, 1):
            side_stripe(side, 0.40, 0.07, gold)
        rear_stripe(0.40, 0.07, gold)
    elif index == 1:    # diagonal
        nose_stripe(0.0, 0.18, white)
        for side in (-1, 1):
            side_stripe(side, 0.30, 0.13, white, tilt=0.55)
        rear_stripe(0.33, 0.14, white, tilt=0.55)
    elif index == 2:    # quadriculado (placas finas, 2 tris/célula)
        cell = 0.085
        for row in range(2):
            for col in range(8):
                c = white if (row + col) % 2 == 0 else ink
                x0, y0 = -0.34 + col * cell, 0.26 + row * cell
                b.quad((x0, y0, 0.828), (x0 + cell, y0, 0.828),
                       (x0 + cell, y0 + cell, 0.828),
                       (x0, y0 + cell, 0.828), c)
        for side in (-1, 1):
            for row in range(2):
                for col in range(8):
                    c = white if (row + col) % 2 == 0 else ink
                    z0, y0 = -0.34 + col * cell, 0.22 + row * cell
                    x = side * 0.532
                    if side > 0:
                        b.quad((x, y0, z0 + cell), (x, y0, z0),
                               (x, y0 + cell, z0),
                               (x, y0 + cell, z0 + cell), c)
                    else:
                        b.quad((x, y0, z0), (x, y0, z0 + cell),
                               (x, y0 + cell, z0 + cell),
                               (x, y0 + cell, z0), c)
        nose_stripe(0.0, 0.30, ink, length=0.20)
    elif index == 3:    # bolinhas
        spots = [(-0.28, 0.34), (-0.05, 0.24), (0.18, 0.36),
                 (0.38, 0.25), (-0.16, 0.22), (0.30, 0.22)]
        for side in (-1, 1):
            for z, y in spots:
                b.sphere((side * 0.528, y, z), (0.012, 0.045, 0.045),
                         white, lat_segments=5, lon_segments=8)
        for x, z in ((-0.14, -0.82), (0.10, -0.70), (-0.05, -0.58)):
            b.sphere((x, 0.392, z), (0.05, 0.012, 0.05), white,
                     lat_segments=5, lon_segments=8)
        rear_stripe(0.42, 0.05, white)
    elif index == 4:    # faixas duplas
        nose_stripe(-0.11, 0.09, white)
        nose_stripe(0.11, 0.09, white)
        for side in (-1, 1):
            side_stripe(side, 0.36, 0.06, white)
            side_stripe(side, 0.25, 0.06, white)
        rear_stripe(0.38, 0.06, white)
        rear_stripe(0.27, 0.06, white)
    elif index == 5:    # ziguezague
        for side in (-1, 1):
            for i in range(6):
                y = 0.36 if i % 2 == 0 else 0.24
                side_stripe(side, y, 0.07, white, z=-0.32 + i * 0.15,
                            length=0.17, tilt=0.7 if i % 2 == 0 else -0.7)
        nose_stripe(0.0, 0.14, white)
        rear_stripe(0.40, 0.06, white)
    elif index == 6:    # metade clara
        nose_stripe(0.14, 0.28, white)
        side_stripe(1, 0.30, 0.26, white)
        side_stripe(-1, 0.30, 0.26, dark)
        rear_stripe(0.33, 0.26, white, x=0.19, width=0.38)
    elif index == 7:    # faixas horizontais
        for y in (0.39, 0.30, 0.21):
            for side in (-1, 1):
                side_stripe(side, y, 0.045, white)
            rear_stripe(y, 0.045, white)
        nose_stripe(0.0, 0.34, white, length=0.16)
    elif index == 8:    # branco com faixa escura e filete vermelho
        for side in (-1, 1):
            side_stripe(side, 0.33, 0.11, ink)
            side_stripe(side, 0.24, 0.045, _RED)
        rear_stripe(0.36, 0.11, ink)
        rear_stripe(0.27, 0.045, _RED)
        nose_stripe(0.0, 0.16, ink)
    elif index == 9:    # chamas brancas
        for side in (-1, 1):
            for i in range(4):
                z = -0.28 + i * 0.20
                b.wedge((side * 0.532, 0.30, z), (0.014, 0.24, 0.30),
                        white, slope_axis="z")
        for i in range(5):
            x = -0.28 + i * 0.14
            b.wedge((x, 0.32, 0.824), (0.11, 0.26, 0.014), white,
                    slope_axis="x")
        nose_stripe(0.0, 0.18, white)
    else:               # cor fora da paleta: faixa simples
        nose_stripe(0.0, 0.14, white)


def _helmet_pattern(b, index, color, center, radius, lod):
    """Desenho do capacete em geometria (faixas, bolinhas, chamas...)."""
    white, ink, gold = _WHITE, _INK, _GOLD
    lat = _lod_segments(lod, 6, 5, 4)
    lon = _lod_segments(lod, 14, 11, 8)
    shell = radius * 1.012

    def band(phi0, phi1, band_color, theta_start=0.0, theta_end=2 * math.pi):
        b.sphere(center, shell, band_color, lat_segments=lat,
                 lon_segments=lon, phi_start=phi0, phi_end=phi1,
                 theta_start=theta_start, theta_end=theta_end)

    if index == 0:
        # Faixa branca central (frente-trás) + banda dourada na base.
        band(0.0, math.pi * 0.34, white,
             theta_start=-math.pi / 2 - 0.30,
             theta_end=-math.pi / 2 + 0.30)
        band(0.0, math.pi * 0.72, white,
             theta_start=math.pi / 2 - 0.30,
             theta_end=math.pi / 2 + 0.30)
        band(math.pi * 0.62, math.pi * 0.78, gold)
    elif index == 1:
        band(math.pi * 0.30, math.pi * 0.52, white)
    elif index == 2:
        for i in range(8):
            theta0 = i * math.pi / 4
            band(math.pi * 0.42, math.pi * 0.62,
                 white if i % 2 == 0 else ink,
                 theta_start=theta0, theta_end=theta0 + math.pi / 4)
    elif index == 3:
        for theta, phi in ((0.6, 0.8), (1.8, 0.6), (3.0, 0.9),
                           (4.2, 0.7), (5.4, 1.0), (2.4, 1.3)):
            point = (center[0] + shell * math.sin(phi) * math.cos(theta),
                     center[1] + shell * math.cos(phi),
                     center[2] + shell * math.sin(phi) * math.sin(theta))
            b.sphere(point, radius * 0.16, white, lat_segments=5,
                     lon_segments=8)
    elif index == 4:
        for offset in (-0.55, 0.55):
            band(0.0, math.pi * 0.34, white,
                 theta_start=-math.pi / 2 + offset - 0.18,
                 theta_end=-math.pi / 2 + offset + 0.18)
            band(0.0, math.pi * 0.72, white,
                 theta_start=math.pi / 2 + offset - 0.18,
                 theta_end=math.pi / 2 + offset + 0.18)
    elif index == 5:
        band(math.pi * 0.34, math.pi * 0.50, white)
        band(math.pi * 0.58, math.pi * 0.68, white)
    elif index == 6:
        band(0.0, math.pi * 0.80, white,
             theta_start=-math.pi / 2, theta_end=math.pi / 2)
    elif index == 7:
        for phi0 in (0.22, 0.45, 0.68):
            band(math.pi * phi0, math.pi * (phi0 + 0.10), white)
    elif index == 8:
        band(0.0, math.pi * 0.34, ink,
             theta_start=-math.pi / 2 - 0.26,
             theta_end=-math.pi / 2 + 0.26)
        band(0.0, math.pi * 0.72, ink,
             theta_start=math.pi / 2 - 0.26,
             theta_end=math.pi / 2 + 0.26)
        band(math.pi * 0.62, math.pi * 0.74, _RED)
    elif index == 9:
        for i in range(6):
            theta = i * math.pi / 3 + 0.3
            point = (center[0] + shell * 0.92 * math.cos(theta),
                     center[1] - radius * 0.28,
                     center[2] + shell * 0.92 * math.sin(theta))
            b.wedge(point, (0.05, radius * 0.85, 0.05), white,
                    slope_axis="x")
    else:
        band(math.pi * 0.40, math.pi * 0.55, white)


# ---------------------------------------------------------------------------
# Kart completo (carroceria + piloto numa peça, rodas móveis separadas)
# ---------------------------------------------------------------------------

#: Posição dos pivôs das rodas no espaço do kart (metros).
KART_WHEEL_PIVOTS = {
    "wheel_fl": (-0.47, 0.165, -0.62),
    "wheel_fr": (0.47, 0.165, -0.62),
    "wheel_rl": (-0.50, 0.205, 0.58),
    "wheel_rr": (0.50, 0.205, 0.58),
}
KART_FRONT_WHEEL = (0.165, 0.13)   # (raio, largura) em metros
KART_REAR_WHEEL = (0.205, 0.19)


def _body_section(z, half_width, y_bottom, y_top):
    """Contorno octogonal da carroceria numa posição Z (loft)."""
    hw = half_width
    y_mid = (y_bottom + y_top) / 2
    return [
        (-hw * 0.72, y_top, z), (hw * 0.72, y_top, z),
        (hw, y_top - 0.05, z), (hw, y_mid, z),
        (hw * 0.82, y_bottom, z), (-hw * 0.82, y_bottom, z),
        (-hw, y_mid, z), (-hw, y_top - 0.05, z),
    ]


def build_kart(pilot_index=0, lod=0, color=None, number=None):
    """Kart 3D completo de um piloto, com rodas móveis separadas.

    ``pilot_index`` 0-9 escolhe cor, padrão de pintura, capacete e
    número (mesma ordem de ``art.KART_COLORS``; 0 é o jogador).
    ``color``/``number`` forçam cor/número fora da paleta. ``lod`` 0, 1
    ou 2 (detalhe total, médio, leve).

    Peças do ``Model``: ``body`` (carroceria, piloto, aerofólio,
    escapamentos, volante — tudo que não gira) e ``wheel_fl``,
    ``wheel_fr``, ``wheel_rl``, ``wheel_rr`` em coordenadas locais com
    origem no centro do eixo; os pivôs vêm em ``model.pivots``.
    Dimensões: ~1,25 m de largura (rodas), ~2,07 m de comprimento
    (para-choques), ~1,13 m de altura (topo do capacete). Frente para ``-Z``, chão
    em ``Y = 0``.
    """
    index = int(pilot_index) % len(KART_COLORS) \
        if pilot_index is not None else None
    if color is None:
        color = KART_COLORS[index if index is not None else 0]
    color = tuple(int(c) for c in color[:3])
    if number is None:
        number = (index + 1) if index is not None else 1
    dark = shade(color, 0.58)
    light = shade(color, 1.28)
    suit = shade(color, 0.78) if index != 8 else (52, 56, 72)
    seg = _lod_segments(lod, 12, 10, 8)
    sphere_lat = _lod_segments(lod, 9, 7, 5)
    sphere_lon = _lod_segments(lod, 14, 11, 8)

    b = MeshBuilder("body")

    # -- chassi e carroceria (loft do bico à traseira) --------------------
    sections = [
        _body_section(-0.98, 0.17, 0.17, 0.30),
        _body_section(-0.84, 0.31, 0.12, 0.365),
        _body_section(-0.58, 0.37, 0.10, 0.40),
        _body_section(-0.24, 0.39, 0.10, 0.375),
        _body_section(0.22, 0.42, 0.10, 0.39),
        _body_section(0.58, 0.44, 0.12, 0.44),
        _body_section(0.81, 0.40, 0.17, 0.45),
    ]
    b.loft(sections, color)
    # Assoalho e difusor traseiro.
    b.box((0, 0.085, -0.05), (0.72, 0.045, 1.55), _INK)
    for i in range(5 if _detail(lod) else 3):
        b.box((-0.24 + i * 0.12, 0.17, 0.80), (0.018, 0.09, 0.15),
              _METAL_DARK, rotation=mat_rotation_x(0.35))
    # Painel traseiro (recebe padrão e placa de número).
    b.box((0, 0.33, 0.812), (0.76, 0.27, 0.025), dark)
    # Sidepods com entrada de ar.
    for side in (-1, 1):
        b.chamfered_box((side * 0.415, 0.30, 0.05), (0.22, 0.27, 0.88),
                        0.05, color, top_color=light)
        b.box((side * 0.415, 0.32, -0.40), (0.17, 0.16, 0.03), _INK)
        b.box((side * 0.415, 0.32, -0.415), (0.13, 0.11, 0.012),
              _METAL_DARK)
    # Carenagem dianteira (fairing) e bico.
    b.chamfered_box((0, 0.34, -0.72), (0.56, 0.20, 0.34), 0.07, color,
                    top_color=light)
    b.wedge((0, 0.235, -0.94), (0.34, 0.15, 0.22), dark, slope_axis="z")
    # Para-choques tubulares dianteiro e traseiro.
    b.tube([(-0.42, 0.20, -0.80), (-0.44, 0.20, -0.97),
            (0.0, 0.20, -1.02), (0.44, 0.20, -0.97),
            (0.42, 0.20, -0.80)], 0.028, _METAL_DARK, segments=8)
    b.tube([(-0.46, 0.24, 0.66), (-0.50, 0.24, 0.86),
            (0.0, 0.24, 0.90), (0.50, 0.24, 0.86),
            (0.46, 0.24, 0.66)], 0.030, _METAL_DARK, segments=8)
    # Eixos e braços de suspensão.
    b.cylinder((-0.47, 0.165, -0.62), (0.47, 0.165, -0.62),
               0.022, 0.022, _METAL, segments=8)
    b.cylinder((-0.50, 0.205, 0.58), (0.50, 0.205, 0.58),
               0.026, 0.026, _METAL, segments=8)
    for side in (-1, 1):
        b.tube([(side * 0.20, 0.26, -0.78), (side * 0.45, 0.18, -0.63)],
               0.016, _METAL_DARK, segments=6)
        b.tube([(side * 0.20, 0.26, -0.46), (side * 0.45, 0.18, -0.61)],
               0.016, _METAL_DARK, segments=6)
        b.tube([(side * 0.22, 0.30, 0.40), (side * 0.48, 0.22, 0.57)],
               0.018, _METAL_DARK, segments=6)
        # Amortecedor com mola (cilindro colorido + hastes).
        b.cylinder((side * 0.24, 0.40, -0.55), (side * 0.42, 0.20, -0.60),
                   0.028, 0.028, _RED if index != 1 else _GOLD, segments=8)
        b.cylinder((side * 0.26, 0.44, 0.44), (side * 0.46, 0.24, 0.56),
                   0.030, 0.030, _RED if index != 1 else _GOLD, segments=8)

    # -- cockpit: banco, tanque, volante, pedais --------------------------
    b.box((0, 0.30, 0.16), (0.46, 0.09, 0.52), _SEAT,
          rotation=mat_rotation_x(0.10))
    b.box((0, 0.56, 0.40), (0.48, 0.58, 0.10), _SEAT,
          rotation=mat_rotation_x(-0.22))
    b.box((0, 0.86, 0.47), (0.30, 0.18, 0.09), shade(_SEAT, 1.35),
          rotation=mat_rotation_x(-0.22))
    for side in (-1, 1):
        b.box((side * 0.25, 0.44, 0.22), (0.09, 0.34, 0.55), _SEAT,
              rotation=mat_rotation_x(-0.12))
        b.box((side * 0.13, 0.20, -0.58), (0.11, 0.16, 0.03), _METAL,
              rotation=mat_rotation_x(-0.5))  # pedal
    # Tanque de combustível entre as pernas.
    b.cylinder((0, 0.34, -0.30), (0, 0.34, -0.06), 0.13, 0.13,
               light, segments=seg)
    b.cylinder((0, 0.475, -0.18), (0, 0.51, -0.18), 0.045, 0.045,
               _INK, segments=10)
    # Coluna e volante (aro, cubo e raios).
    b.tube([(0, 0.34, -0.42), (0, 0.60, -0.24)], 0.024, _METAL_DARK,
           segments=8)
    wheel_tilt = mat_mul(mat_translation(0, 0.64, -0.21),
                         mat_rotation_x(-0.55))
    rim = MeshBuilder("steering")
    rim.torus((0, 0, 0), 0.155, 0.022, _INK,
              major_segments=_lod_segments(lod, 18, 14, 10),
              minor_segments=6, axis="z")
    rim.cylinder((0, 0, -0.02), (0, 0, 0.035), 0.05, 0.05, color,
                 segments=12)
    for angle in (math.pi / 2, math.pi * 1.17, math.pi * 1.83):
        rim.box((0.085 * math.cos(angle), 0.085 * math.sin(angle), 0),
                (0.17, 0.035, 0.025), _METAL_DARK,
                rotation=mat_rotation_z(angle))
    b.merge(rim.build(), wheel_tilt)
    # Espelhos retrovisores.
    for side in (-1, 1):
        b.tube([(side * 0.34, 0.42, -0.40), (side * 0.46, 0.54, -0.42)],
               0.012, _INK, segments=6)
        b.chamfered_box((side * 0.48, 0.56, -0.42), (0.13, 0.09, 0.035),
                        0.02, color)
        b.box((side * 0.48, 0.56, -0.398), (0.105, 0.065, 0.008),
              _CYAN_LIGHT)

    # -- motor, escapamentos e aerofólio ----------------------------------
    b.chamfered_box((0, 0.52, 0.60), (0.44, 0.34, 0.34), 0.05,
                    _METAL_DARK, top_color=_METAL)
    for i in range(4 if _detail(lod) else 2):  # aletas de refrigeração
        b.box((0, 0.44 + i * 0.075, 0.60), (0.50, 0.018, 0.30), _INK)
    b.box((0, 0.74, 0.58), (0.30, 0.12, 0.26), color)       # tampa
    b.cylinder((-0.16, 0.70, 0.44), (-0.16, 0.82, 0.44), 0.055, 0.07,
               _INK, segments=10)                            # admissão
    for side in (-1, 1):
        b.tube([(side * 0.20, 0.46, 0.62), (side * 0.34, 0.42, 0.74),
                (side * 0.36, 0.44, 0.90)], 0.042, _CHROME, segments=10)
        b.cylinder((side * 0.36, 0.44, 0.88), (side * 0.36, 0.445, 0.97),
                   0.052, 0.060, _METAL_DARK, segments=12)
        b.cylinder((side * 0.36, 0.445, 0.968), (side * 0.36, 0.445, 0.975),
                   0.045, 0.045, (10, 10, 14), segments=12)
    # Aerofólio traseiro: perfil de asa extrudado + endplates.
    airfoil = [
        (-0.46, 0.795, 0.66), (-0.46, 0.845, 0.72), (-0.46, 0.855, 0.82),
        (-0.46, 0.825, 0.94), (-0.46, 0.785, 0.95), (-0.46, 0.775, 0.80),
    ]
    b.extrude(airfoil, (0.92, 0, 0), color, cap_color=dark)
    b.box((0, 0.858, 0.80), (0.92, 0.012, 0.10), _WHITE)
    for side in (-1, 1):
        b.chamfered_box((side * 0.475, 0.80, 0.80), (0.03, 0.27, 0.44),
                        0.04, dark, top_color=color)
        b.box((side * 0.475, 0.80, 0.80), (0.036, 0.07, 0.36), _WHITE)
        b.tube([(side * 0.18, 0.62, 0.66), (side * 0.20, 0.79, 0.78)],
               0.022, _INK, segments=8)

    # -- piloto -------------------------------------------------------------
    hips = (0, 0.42, 0.18)
    shoulders = (0, 0.74, 0.24)
    b.sphere(hips, (0.19, 0.15, 0.17), suit, lat_segments=sphere_lat,
             lon_segments=sphere_lon)
    b.cylinder(hips, shoulders, 0.175, 0.155, suit, segments=seg)
    b.sphere(shoulders, (0.21, 0.14, 0.15), suit,
             lat_segments=sphere_lat, lon_segments=sphere_lon)
    # Faixa do macacão e cinto.
    b.cylinder((0, 0.50, 0.195), (0, 0.56, 0.205), 0.183, 0.180,
               _WHITE, segments=seg, cap_start=False, cap_end=False)
    for side in (-1, 1):
        knee = (side * 0.15, 0.42, -0.26)
        foot = (side * 0.13, 0.24, -0.54)
        b.tube([(side * 0.11, 0.42, 0.14), knee], 0.085, suit,
               segments=10)
        b.tube([knee, foot], 0.065, suit, segments=10)
        b.sphere(knee, 0.085, suit, lat_segments=7, lon_segments=10)
        b.box((side * 0.13, 0.20, -0.60), (0.11, 0.08, 0.24), _WHITE,
              rotation=mat_rotation_x(-0.35))                # sapatilha
        b.box((side * 0.13, 0.235, -0.60), (0.115, 0.03, 0.24), color,
              rotation=mat_rotation_x(-0.35))
        shoulder = (side * 0.20, 0.72, 0.22)
        elbow = (side * 0.32, 0.56, 0.02)
        hand = (side * 0.145, 0.66, -0.175)
        b.tube([shoulder, elbow], 0.062, suit, segments=10)
        b.tube([elbow, hand], 0.052, suit, segments=10)
        b.sphere(elbow, 0.062, suit, lat_segments=7, lon_segments=10)
        b.sphere(hand, 0.058, _WHITE, lat_segments=7, lon_segments=10)
    # Pescoço e capacete com viseira.
    b.cylinder((0, 0.78, 0.24), (0, 0.88, 0.22), 0.065, 0.06, _SKIN,
               segments=10)
    helmet_center = (0, 0.95, 0.20)
    helmet_radius = 0.175
    b.sphere(helmet_center, helmet_radius, color,
             lat_segments=sphere_lat + 2, lon_segments=sphere_lon + 2)
    _helmet_pattern(b, index, color, helmet_center, helmet_radius, lod)
    # Viseira fumê voltada para a frente (-Z): theta em torno de -pi/2.
    b.sphere(helmet_center, helmet_radius * 1.02, (18, 24, 44),
             lat_segments=6, lon_segments=12,
             phi_start=math.pi * 0.34, phi_end=math.pi * 0.58,
             theta_start=-math.pi / 2 - 0.95,
             theta_end=-math.pi / 2 + 0.95)
    b.box((0, 0.845, 0.045), (0.20, 0.07, 0.10), dark,
          rotation=mat_rotation_x(0.25))                     # queixeira
    if _detail(lod):  # respiros do capacete
        for side in (-1, 1):
            b.cylinder((side * 0.10, 0.86, 0.345),
                       (side * 0.10, 0.86, 0.365), 0.018, 0.018, _INK,
                       segments=8)

    # -- identidade: padrão, placas de número -------------------------------
    _paint_pattern(b, index if index is not None else -1, color, lod)
    _number_plate(b, number, (0, 0.50, 0.845), 0.155, color, facing=1,
                  lod=lod)
    _number_plate(b, number, (0, 0.34, -0.925), 0.115, color, facing=-1,
                  lod=lod)

    parts = {"body": b.build()}
    front_radius, front_width = KART_FRONT_WHEEL
    rear_radius, rear_width = KART_REAR_WHEEL
    parts["wheel_fl"] = build_wheel(front_radius, front_width, color,
                                    lod, "wheel_fl")
    parts["wheel_fr"] = build_wheel(front_radius, front_width, color,
                                    lod, "wheel_fr")
    parts["wheel_rl"] = build_wheel(rear_radius, rear_width, color,
                                    lod, "wheel_rl")
    parts["wheel_rr"] = build_wheel(rear_radius, rear_width, color,
                                    lod, "wheel_rr")
    name = "kart-" + (KART_COLOR_NAMES[index] if index is not None
                      else "personalizado")
    return Model(
        name=name, parts=parts, pivots=dict(KART_WHEEL_PIVOTS),
        description=(f"Kart do piloto {number} "
                     f"({KART_PATTERNS[index] if index is not None else 'livre'}), "
                     f"LOD {lod}. Rodas móveis nos pivôs de model.pivots."))


# ---------------------------------------------------------------------------
# Caixa de item e itens (peça flutuante + sombra separada)
# ---------------------------------------------------------------------------

def _shadow_disc(radius, lod=0, alpha=72):
    b = MeshBuilder("shadow")
    b.disc((0, 0.012, 0), radius, radius, (8, 10, 22, alpha),
           segments=_lod_segments(lod, 24, 18, 12))
    return b.build()


def _extrude_facing(b, points_xy, z_front, depth, color, cap_color=None):
    """Extruda um contorno 2D (x, y) voltado para +Z (quem vem atrás).

    Os pontos são dados como vistos de frente (x para a direita, y para
    cima, sentido anti-horário); a peça cresce para -Z a partir de
    ``z_front``. É assim que raio, escudo e setas leem certo dos dois
    lados sem espelhar o desenho.
    """
    points = [(x, y, z_front) for x, y in reversed(points_xy)]
    b.extrude(points, (0, 0, -depth), color, cap_color=cap_color)


def build_item_box(lod=0, size=0.85):
    """Caixa de item dourada flutuante, com fita vermelha e "?" em relevo.

    Peças: ``box`` (origem no centro do cubo, pivô a 0,85 m do chão —
    o renderizador gira em ``Y`` e faz o sobe-e-desce no pivô) e
    ``shadow`` (disco no chão, não gira). O "?" é geometria nas quatro
    faces laterais, então lê de qualquer ângulo de aproximação.
    """
    half = size / 2
    b = MeshBuilder("box")
    b.chamfered_box((0, 0, 0), (size, size, size), 0.09, _GOLD,
                    top_color=shade(_GOLD, 1.12))
    # Fita vermelha cruzada nas três direções.
    band = size * 0.24
    for axis in range(3):
        dims = [size + 0.03, size + 0.03, size + 0.03]
        dims[axis] = band
        b.box((0, 0, 0), tuple(dims), _RED)
    # "?" em relevo branco nas 4 faces laterais (arco + haste + ponto).
    for turn in range(4):
        angle = turn * math.pi / 2
        facing = (math.sin(angle), 0, math.cos(angle))
        right = (math.cos(angle), 0, -math.sin(angle))

        def at(u, v, out=half + 0.035):
            return (right[0] * u + facing[0] * out, v,
                    right[2] * u + facing[2] * out)

        arc_points = []
        for i in range(9):
            t = math.pi * (0.95 - i * 0.16)
            arc_points.append(at(0.13 * math.cos(t),
                                 0.16 + 0.13 * math.sin(t)))
        arc_points.append(at(0.0, -0.02))
        b.tube(arc_points, 0.045, _WHITE,
               segments=_lod_segments(lod, 8, 7, 5))
        dot = at(0.0, -0.24)
        b.sphere(dot, 0.055, _WHITE, lat_segments=7, lon_segments=10)
    # Brilhos nos cantos (LOD alto): esferas douradas claras.
    if _detail(lod):
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    b.sphere((sx * half, sy * half, sz * half), 0.055,
                             (255, 230, 140), lat_segments=6,
                             lon_segments=8)
    return Model(
        name="caixa-de-item",
        parts={"box": b.build(), "shadow": _shadow_disc(0.55, lod)},
        pivots={"box": (0, 0.85, 0)},
        description="Caixa de item dourada flutuante; gire a peça box "
                    "em Y e oscile o pivô para o efeito de flutuação.")


def build_item(name, lod=0):
    """Item 3D flutuante: ``turbo`` (raio), ``escudo`` ou ``oleo``.

    Mesma estrutura da caixa: peça ``item`` com origem no centro e
    pivô a 0,70 m, mais ``shadow`` no chão. Cada item tem forma própria
    (não só cor), como nos ícones do ``art.py``. A poça de óleo que fica
    na pista é ``build_oil_puddle``; aqui o óleo é a lata do item.
    """
    key = _ITEM_ALIASES.get(str(name).strip().lower())
    if key is None:
        raise ValueError(f"item desconhecido: {name!r} "
                         f"(use {', '.join(ITEM_NAMES)})")
    b = MeshBuilder("item")
    if key == "turbo":
        bolt = [(0.10, 0.42), (-0.20, -0.02), (-0.03, -0.02),
                (-0.12, -0.42), (0.22, 0.08), (0.04, 0.08)]
        _extrude_facing(b, bolt, 0.07, 0.14, _GOLD_DARK, cap_color=_GOLD)
        for i, y in enumerate((0.22, 0.02, -0.18)):  # linhas de velocidade
            b.box((-0.34 - i * 0.02, y, 0), (0.26 - i * 0.05, 0.045, 0.05),
                  _CYAN)
        b.torus((0, 0, -0.10), 0.40, 0.035, _GOLD,
                major_segments=_lod_segments(lod, 16, 12, 9),
                minor_segments=_lod_segments(lod, 5, 4, 3), axis="z")
    elif key == "escudo":
        shield = [(-0.30, 0.34), (0.30, 0.34), (0.30, 0.02),
                  (0.18, -0.28), (0.0, -0.42), (-0.18, -0.28),
                  (-0.30, 0.02)]
        _extrude_facing(b, shield, 0.06, 0.12, shade(_CYAN, 0.7),
                        cap_color=_CYAN)
        inner = [(x * 0.72, y * 0.78 + 0.02) for x, y in shield]
        _extrude_facing(b, inner, 0.085, 0.03, _CYAN_LIGHT,
                        cap_color=_CYAN_LIGHT)
        b.box((0, 0.02, 0.10), (0.11, 0.42, 0.03), _WHITE)
        b.box((0, 0.10, 0.10), (0.34, 0.11, 0.03), _WHITE)
        b.torus((0, 0, -0.12), 0.44, 0.035, _CYAN,
                major_segments=_lod_segments(lod, 16, 12, 9),
                minor_segments=_lod_segments(lod, 5, 4, 3), axis="z")
    elif key == "casco":
        # Casco com VOLUME legível em voo: cúpula verde alta,
        # barriga creme, aro branco grosso na cintura e anel no
        # topo. Orçamento (correção 2 da 5A): LOD0 <= 600 faces
        # (antes 960, 1,6x o kart LOD0) e LOD2 <= 200 (antes
        # 504) -- a silhueta/rotação carregam a leitura, não a
        # tessellation de um objeto de ~20 px a 35 m.
        b.sphere((0, 0.04, 0), (0.38, 0.34, 0.38), (46, 204, 113),
                 lat_segments=_lod_segments(lod, 7, 5, 4),
                 lon_segments=_lod_segments(lod, 12, 9, 7))
        b.sphere((0, -0.14, 0), (0.34, 0.16, 0.34), (245, 240, 210),
                 lat_segments=_lod_segments(lod, 5, 4, 3),
                 lon_segments=_lod_segments(lod, 10, 8, 6))
        b.torus((0, -0.06, 0), 0.37, 0.055, _WHITE,
                major_segments=_lod_segments(lod, 12, 9, 7),
                minor_segments=_lod_segments(lod, 4, 3, 3), axis="y")
        # Um anel de topo basta (o segundo somava ~160 faces);
        # no LOD2 ele some e cintura+cúpula mantêm a leitura.
        if lod < 2:
            b.torus((0, 0.26, 0), 0.22, 0.04, _WHITE,
                    major_segments=_lod_segments(lod, 10, 8, 6),
                    minor_segments=3, axis="y")
    elif key == "recuperacao":
        # Esfera branca com cruz rosa em relevo (frente e atrás).
        b.sphere((0, 0, 0), (0.36, 0.36, 0.36), _WHITE,
                 lat_segments=_lod_segments(lod, 8, 6, 5),
                 lon_segments=_lod_segments(lod, 13, 10, 8))
        for z in (0.33, -0.33):
            b.box((0, 0, z), (0.14, 0.48, 0.06), (255, 90, 180))
            b.box((0, 0, z), (0.48, 0.14, 0.06), (255, 90, 180))
    elif key == "raio":
        # Nuvem cinza com raio amarelo em relevo. LOD de verdade
        # (antes 524/524/524; 8 karts com raio = 4.192 faces).
        for x, r in ((-0.20, 0.20), (0.0, 0.27), (0.22, 0.18)):
            b.sphere((x, 0.22, 0), (r, r * 0.8, r), (205, 218, 240),
                     lat_segments=_lod_segments(lod, 6, 5, 4),
                     lon_segments=_lod_segments(lod, 10, 8, 6))
        bolt = [(0.08, 0.10), (-0.14, -0.16), (0.0, -0.16),
                (-0.08, -0.44), (0.24, -0.02), (0.10, -0.02)]
        _extrude_facing(b, bolt, 0.07, 0.14, (196, 150, 0),
                        cap_color=(250, 210, 40))
    else:  # oleo: lata roxa com gota
        b.cylinder((0, -0.30, 0), (0, 0.26, 0), 0.24, 0.24,
                   (64, 48, 120), segments=_lod_segments(lod, 14, 11, 8))
        b.cylinder((0, 0.26, 0), (0, 0.34, 0), 0.24, 0.15,
                   _METAL_DARK, segments=_lod_segments(lod, 14, 11, 8))
        b.cylinder((0, 0.34, 0), (0, 0.42, 0), 0.09, 0.09, _RED,
                   segments=_lod_segments(lod, 10, 8, 7))
        b.cylinder((0, -0.08, 0), (0, 0.10, 0), 0.248, 0.248,
                   (124, 92, 220), segments=_lod_segments(lod, 14, 11, 8),
                   cap_start=False, cap_end=False)
        # Gota de óleo em relevo na frente e atrás.
        for facing in (1, -1):
            drop = [(0.0, 0.16), (0.10, -0.02), (0.07, -0.13),
                    (-0.07, -0.13), (-0.10, -0.02)]
            if facing > 0:
                _extrude_facing(b, drop, 0.255, 0.03, (26, 22, 48),
                                cap_color=(40, 32, 76))
            else:
                _extrude_facing(b, [(-x, y) for x, y in drop], -0.225,
                                0.03, (26, 22, 48), cap_color=(40, 32, 76))
    return Model(
        name=f"item-{key}",
        parts={"item": b.build(), "shadow": _shadow_disc(0.42, lod)},
        pivots={"item": (0, 0.70, 0)},
        description=f"Item {key} flutuante; gire a peça item em Y.")


def build_oil_puddle(lod=0, seed=0, radius=1.05):
    """Poça de óleo na pista: disco irregular escuro com brilho roxo.

    Plana no chão (``Y`` ~ 0,01-0,03 para não brigar com o asfalto),
    contorno com lobos variado por ``seed`` e respingos ao redor —
    a mesma forma irregular do ``draw_oil_puddle`` do ``art.py``.
    """
    rng = random.Random(seed)
    b = MeshBuilder("body")
    segments = _lod_segments(lod, 26, 20, 14)
    b.disc((0, 0.015, 0), radius, radius * 0.82, (26, 22, 48),
           segments=segments, wobble=0.22, seed=seed)
    b.disc((radius * 0.12, 0.028, -radius * 0.10), radius * 0.55,
           radius * 0.42, (44, 36, 84), segments=segments, wobble=0.25,
           seed=seed + 7)
    b.disc((-radius * 0.30, 0.040, radius * 0.18), radius * 0.28,
           radius * 0.18, (124, 92, 220), segments=16, wobble=0.3,
           seed=seed + 13)
    if _detail(lod):
        for _ in range(6):
            angle = rng.uniform(0, 2 * math.pi)
            dist = radius * rng.uniform(1.05, 1.35)
            b.disc((dist * math.cos(angle), 0.018,
                    dist * 0.85 * math.sin(angle)),
                   rng.uniform(0.06, 0.14), rng.uniform(0.05, 0.10),
                   (26, 22, 48), segments=10, wobble=0.3,
                   seed=rng.randrange(9999))
    return Model(name="poca-de-oleo", parts={"body": b.build()},
                 description="Poça de óleo plana; varie seed por poça.")


# ---------------------------------------------------------------------------
# Vegetação das três pistas
# ---------------------------------------------------------------------------

def build_tree(lod=0, seed=0, height=4.6):
    """Árvore redonda do Vale do Eco: tronco, galhos e copa em bolas."""
    rng = random.Random(seed)
    b = MeshBuilder("body")
    trunk_h = height * 0.42
    b.cylinder((0, 0, 0), (0.08, trunk_h, 0), 0.20, 0.11, _TRUNK,
               segments=_lod_segments(lod, 10, 8, 7),
               color_end=_TRUNK_DARK)
    b.cylinder((0, 0, 0), (0, 0.22, 0), 0.30, 0.20, _TRUNK_DARK,
               segments=10)
    greens = [(52, 150, 66), (64, 170, 76), (42, 130, 58), (84, 186, 88)]
    blobs = _lod_segments(lod, 7, 5, 3)
    for i in range(blobs):
        angle = i * 2.4 + rng.uniform(-0.3, 0.3)
        dist = height * (0.10 if i == 0 else rng.uniform(0.16, 0.30))
        radius = height * rng.uniform(0.20, 0.28)
        center_y = min(height - radius * 0.86,
                       trunk_h + height * rng.uniform(0.14, 0.36))
        center = (dist * math.cos(angle), center_y,
                  dist * math.sin(angle))
        if i > 0:
            b.tube([(0.05, trunk_h * 0.85, 0), center], 0.055, _TRUNK,
                   segments=6, radius_end=0.03)
        b.sphere(center, (radius, radius * 0.86, radius),
                 greens[i % len(greens)],
                 lat_segments=_lod_segments(lod, 9, 7, 5),
                 lon_segments=_lod_segments(lod, 13, 10, 8))
    return Model(name="arvore", parts={"body": b.build()},
                 description="Árvore do Vale do Eco; varie seed/height.")


def build_pine(lod=0, seed=0, height=6.2):
    """Pinheiro da Serra da Neblina: tronco alto e cones empilhados."""
    rng = random.Random(seed)
    b = MeshBuilder("body")
    b.cylinder((0, 0, 0), (0, height * 0.30, 0), 0.16, 0.10, _TRUNK_DARK,
               segments=9)
    layers = _lod_segments(lod, 5, 4, 3)  # topo final ~= height
    greens = [(34, 96, 58), (40, 112, 66), (28, 84, 50)]
    for i in range(layers):
        frac = i / max(1, layers - 1)
        y_base = height * (0.18 + 0.52 * frac)
        y_top = min(height * 0.97, y_base + height * 0.30)
        radius = height * 0.30 * (1 - 0.62 * frac) * rng.uniform(0.94, 1.06)
        b.cylinder((0, y_base, 0), (0, y_top, 0), radius, 0.02,
                   greens[i % len(greens)],
                   segments=_lod_segments(lod, 14, 11, 8),
                   cap_start=False)
    b.sphere((0, height * 0.97, 0), 0.09, greens[1], lat_segments=6,
             lon_segments=8)
    return Model(name="pinheiro", parts={"body": b.build()},
                 description="Pinheiro da Serra da Neblina.")


def build_palm(lod=0, seed=0, height=5.4, lean=0.35):
    """Palmeira do Circuito do Farol: tronco curvo e folhas em arco."""
    rng = random.Random(seed)
    b = MeshBuilder("body")
    points = []
    for i in range(6):
        frac = i / 5
        points.append((lean * height * 0.22 * frac * frac,
                       height * 0.90 * frac, 0.0))
    for i in range(len(points) - 1):
        b.cylinder(points[i], points[i + 1],
                   0.15 - 0.05 * i / 5, 0.15 - 0.05 * (i + 1) / 5,
                   (150, 116, 78) if i % 2 == 0 else (132, 100, 66),
                   segments=9)
    top = points[-1]
    fronds = _lod_segments(lod, 9, 7, 5)
    greens = [(46, 168, 84), (60, 188, 96), (36, 146, 72)]
    for i in range(fronds):
        angle = 2 * math.pi * i / fronds + rng.uniform(-0.15, 0.15)
        direction = (math.cos(angle), 0, math.sin(angle))
        length = height * rng.uniform(0.34, 0.44)
        mid = _add(top, _add(_scale_v(direction, length * 0.55),
                             (0, length * 0.22, 0)))
        tip = _add(top, _add(_scale_v(direction, length),
                             (0, -length * 0.12, 0)))
        # Folha como cunha fina em dois trechos (sobe, depois cai).
        for start, end, width in ((top, mid, 0.46), (mid, tip, 0.30)):
            side = _scale_v((-direction[2], 0, direction[0]), width / 2)
            drop = (0, -width * 0.22, 0)
            left_start = _add(_sub(start, side), drop)
            right_start = _add(_add(start, side), drop)
            left_end = _add(_sub(end, _scale_v(side, 0.25)),
                            _scale_v(drop, 0.25))
            right_end = _add(_add(end, _scale_v(side, 0.25)),
                             _scale_v(drop, 0.25))
            leaf = greens[i % len(greens)]
            b.quad(left_start, start, end, left_end, leaf)
            b.quad(start, right_start, right_end, end, leaf)
            b.quad(start, left_start, left_end, end, shade(leaf, 0.75))
            b.quad(right_start, start, end, right_end, shade(leaf, 0.75))
    for i in range(3):  # cocos
        angle = i * 2.1
        b.sphere(_add(top, (0.16 * math.cos(angle), -0.14,
                            0.16 * math.sin(angle))), 0.11,
                 (110, 82, 44), lat_segments=7, lon_segments=9)
    return Model(name="palmeira", parts={"body": b.build()},
                 description="Palmeira inclinada do Circuito do Farol.")


def build_bush(lod=0, seed=0, radius=0.65):
    """Arbusto: bolas verdes baixas (preenche a beira da pista)."""
    rng = random.Random(seed)
    b = MeshBuilder("body")
    greens = [(58, 156, 70), (72, 176, 82), (46, 136, 60)]
    for i in range(_lod_segments(lod, 5, 4, 2)):
        angle = i * 1.7 + rng.uniform(-0.4, 0.4)
        dist = radius * (0 if i == 0 else rng.uniform(0.45, 0.8))
        r = radius * rng.uniform(0.55, 0.85)
        b.sphere((dist * math.cos(angle), r * 0.78,
                   dist * math.sin(angle)), (r, r * 0.78, r),
                 greens[i % len(greens)],
                 lat_segments=_lod_segments(lod, 8, 6, 5),
                 lon_segments=_lod_segments(lod, 11, 9, 7))
    return Model(name="arbusto", parts={"body": b.build()},
                 description="Arbusto de beira de pista.")


def build_rock(lod=0, seed=0, radius=0.8):
    """Pedra facetada (esfera deslocada por ruído determinístico)."""
    rng = random.Random(seed)
    b = MeshBuilder("body")
    lat = _lod_segments(lod, 7, 6, 5)
    lon = _lod_segments(lod, 10, 8, 7)
    grays = [(128, 130, 140), (112, 114, 126), (144, 146, 154)]

    def point(i, j):
        phi = math.pi * i / lat
        theta = 2 * math.pi * j / lon
        noise = 1 + rng.uniform(-0.22, 0.22) if 0 < i < lat else 1.0
        y = radius * 0.72 * math.cos(phi) + radius * 0.60
        return (radius * noise * math.sin(phi) * math.cos(theta),
                max(0.02, y),
                radius * noise * math.sin(phi) * math.sin(theta))

    grid = [[point(i, j) for j in range(lon)] for i in range(lat + 1)]
    for i in range(lat):
        for j in range(lon):
            k = (j + 1) % lon
            color = grays[(i + j) % len(grays)]
            if i == 0:
                b.tri(grid[0][j], grid[1][k], grid[1][j], color)
            elif i == lat - 1:
                b.tri(grid[i][j], grid[i][k], grid[lat][j], color)
            else:
                b.quad(grid[i][j], grid[i][k], grid[i + 1][k],
                       grid[i + 1][j], color)
    return Model(name="pedra", parts={"body": b.build()},
                 description="Pedra facetada; varie seed/radius.")


# ---------------------------------------------------------------------------
# Objetos de pista e cenário grande
# ---------------------------------------------------------------------------

def build_sign(lod=0, kind="curve_right"):
    """Placa de sinalização: postes, placa azul e setas (chevrons).

    ``kind``: ``curve_right``, ``curve_left`` ou ``straight``. A placa
    encara ``+Z`` (quem vem atrás lê as setas apontando para o lado da
    curva). Direção de curva continua sendo anunciada por voz/som; a
    placa é a versão visual da mesma informação.
    """
    if kind not in ("curve_right", "curve_left", "straight"):
        raise ValueError(f"placa desconhecida: {kind!r}")
    b = MeshBuilder("body")
    for side in (-1, 1):
        b.cylinder((side * 0.85, 0, 0), (side * 0.85, 1.55, 0),
                   0.05, 0.05, _METAL_DARK, segments=8)
        b.cylinder((side * 0.85, 0, 0), (side * 0.85, 0.18, 0),
                   0.14, 0.10, (150, 150, 158), segments=10)
    b.chamfered_box((0, 1.95, 0), (2.3, 0.95, 0.09), 0.06,
                    (18, 84, 190), top_color=(28, 104, 220))
    b.box((0, 1.95, 0.055), (2.14, 0.79, 0.02), (240, 244, 250))
    b.box((0, 1.95, 0.07), (2.02, 0.67, 0.02), (18, 84, 190))
    if kind == "straight":
        arrow = [(-0.13, -0.26), (0.13, -0.26), (0.13, 0.02),
                 (0.30, 0.02), (0.0, 0.30), (-0.30, 0.02), (-0.13, 0.02)]
        _extrude_facing(b, [(x, y + 1.95) for x, y in arrow], 0.11, 0.03,
                        _WHITE, cap_color=_WHITE)
    else:
        direction = 1 if kind == "curve_right" else -1
        for i in range(3):
            cx = direction * (-0.62 + i * 0.62)
            chevron = [(-0.16, 0.26), (0.14, 0.0), (-0.16, -0.26),
                       (-0.02, -0.26), (0.28, 0.0), (-0.02, 0.26)]
            points = [(cx + direction * x, y + 1.95) for x, y in chevron]
            if direction < 0:
                points.reverse()
            _extrude_facing(b, points, 0.11, 0.03, _GOLD,
                            cap_color=_GOLD)
    return Model(name=f"placa-{kind}", parts={"body": b.build()},
                 description="Placa de curva; encara +Z.")


def build_lighthouse(lod=0, height=13.0):
    """Farol do Circuito do Farol: torre listrada, galeria e lanterna."""
    b = MeshBuilder("body")
    seg = _lod_segments(lod, 20, 16, 12)
    tower_h = height * 0.78
    stripes = 5
    for i in range(stripes):
        y0 = tower_h * i / stripes
        y1 = tower_h * (i + 1) / stripes
        r0 = 1.55 - 0.55 * i / stripes
        r1 = 1.55 - 0.55 * (i + 1) / stripes
        b.cylinder((0, y0, 0), (0, y1, 0), r0, r1,
                   _RED if i % 2 == 0 else _WHITE, segments=seg,
                   cap_start=(i == 0), cap_end=False)
    b.cylinder((0, 0, 0), (0, 0.5, 0), 1.95, 1.70, (140, 140, 150),
               segments=seg)
    # Porta e janelas voltadas para +Z.
    b.box((0, 0.85, 1.42), (0.62, 1.5, 0.18), (44, 36, 30))
    for y in (3.2, 5.6, 8.0):
        radius = 1.55 - 0.55 * y / tower_h
        b.box((0, y, radius - 0.04), (0.42, 0.62, 0.14), (30, 44, 72))
        b.box((0, y, radius + 0.04), (0.30, 0.48, 0.04), _CYAN_LIGHT)
    # Galeria com grade, lanterna acesa e telhado.
    b.cylinder((0, tower_h, 0), (0, tower_h + 0.28, 0), 1.35, 1.35,
               _METAL_DARK, segments=seg)
    if _detail(lod):
        for i in range(14):
            angle = 2 * math.pi * i / 14
            x, z = 1.28 * math.cos(angle), 1.28 * math.sin(angle)
            b.cylinder((x, tower_h + 0.28, z), (x, tower_h + 0.95, z),
                       0.028, 0.028, _INK, segments=5)
        b.torus((0, tower_h + 0.95, 0), 1.28, 0.035, _INK,
                major_segments=seg, minor_segments=6, axis="y")
    lamp_y = tower_h + 0.28
    b.cylinder((0, lamp_y, 0), (0, lamp_y + 1.15, 0), 0.82, 0.82,
               (255, 224, 130), segments=seg)
    for i in range(6):
        angle = 2 * math.pi * i / 6
        x, z = 0.84 * math.cos(angle), 0.84 * math.sin(angle)
        b.box((x, lamp_y + 0.57, z), (0.09, 1.15, 0.09), _INK,
              rotation=mat_rotation_y(-angle))
    b.sphere((0, lamp_y + 0.57, 0), 0.42, (255, 244, 190),
             lat_segments=8, lon_segments=12)
    b.cylinder((0, lamp_y + 1.15, 0), (0, height, 0), 1.05, 0.05,
               (36, 40, 58), segments=seg)
    b.sphere((0, height + 0.08, 0), 0.11, _GOLD, lat_segments=7,
             lon_segments=9)
    return Model(name="farol", parts={"body": b.build()},
                 description="Farol listrado com lanterna acesa.")


def build_mountain(lod=0, seed=0, height=26.0, radius=30.0,
                   snow=True):
    """Montanha facetada com neve no topo (fundo das pistas).

    Cone com anéis deslocados por ruído determinístico: cada ``seed``
    dá um pico diferente, e juntar vários em arco fecha o horizonte.
    """
    rng = random.Random(seed)
    b = MeshBuilder("body")
    rings = _lod_segments(lod, 6, 5, 4)
    segments = _lod_segments(lod, 18, 14, 10)
    rock = [(118, 126, 150), (104, 112, 136), (132, 140, 162)]
    green = [(70, 124, 84), (60, 112, 76), (82, 136, 92)]
    grid = []
    for ring in range(rings + 1):
        frac = ring / rings
        y = height * frac
        ring_radius = radius * (1 - frac) ** 1.15
        points = []
        for i in range(segments):
            angle = 2 * math.pi * i / segments
            noise = 1 + rng.uniform(-0.24, 0.24) * (1 - frac)
            points.append((ring_radius * noise * math.cos(angle), y,
                           ring_radius * noise * math.sin(angle)))
        grid.append(points)
    apex = (rng.uniform(-1, 1), height * 1.04, rng.uniform(-1, 1))
    for ring in range(rings):
        for i in range(segments):
            j = (i + 1) % segments
            frac = ring / rings
            if snow and frac > 0.66:
                color = (242, 246, 252)
            elif frac < 0.34:
                color = green[(ring + i) % len(green)]
            else:
                color = rock[(ring + i) % len(rock)]
            if ring == rings - 1:
                b.tri(grid[ring][i], grid[ring][j], apex, color)
            else:
                b.quad(grid[ring][i], grid[ring][j], grid[ring + 1][j],
                       grid[ring + 1][i], color)
    return Model(name="montanha", parts={"body": b.build()},
                 description="Montanha de fundo; varie seed/height.")


def build_grandstand(lod=0, width=26.0, rows=7, seed=0):
    """Arquibancada: degraus, torcida colorida, cobertura e faixa.

    Encara ``+Z`` (a torcida olha para quem passa na pista). A torcida
    é feita de bloquinhos de cores variadas — de longe lê como público
    sem custar quase nada; no LOD 2 ela some e ficam só os degraus.
    """
    rng = random.Random(seed)
    b = MeshBuilder("body")
    depth_step, height_step = 0.95, 0.62
    total_depth = rows * depth_step
    for row in range(rows):
        y = 0.8 + row * height_step
        z = -row * depth_step
        b.box((0, y / 2, z - depth_step / 2),
              (width, y, depth_step), (168, 172, 184)
              if row % 2 == 0 else (150, 154, 168))
        b.box((0, y + 0.06, z - depth_step + 0.18),
              (width, 0.12, 0.36), _CYAN if row % 2 == 0 else _GOLD)
    back_y = 0.8 + rows * height_step
    b.box((0, back_y / 2 + 0.4, -total_depth - 0.25),
          (width, back_y + 0.8, 0.5), (52, 60, 92))
    # Cobertura inclinada sobre pilares.
    roof_y = back_y + 2.6
    b.box((0, roof_y, -total_depth / 2 - 0.4),
          (width + 1.6, 0.22, total_depth + 2.6), (24, 34, 84),
          rotation=mat_rotation_x(0.13))
    b.box((0, roof_y + 0.16, -total_depth / 2 - 0.4),
          (width + 1.6, 0.10, 0.7), _GOLD, rotation=mat_rotation_x(0.13))
    for side in (-1, 1):
        for frac in (0.08, 0.5, 0.92):
            x = side * width * (0.5 - frac * 0.0) if frac == 0.08 else \
                (0 if frac == 0.5 else -side * width * 0.42)
            b.cylinder((x, 0, -total_depth - 0.2),
                       (x, roof_y - 0.4, -total_depth - 0.2),
                       0.14, 0.14, _METAL_DARK, segments=8)
    # Faixa da frente (volta infinita simplificada: ciano/dourado).
    b.box((0, 0.55, 0.06), (width, 0.9, 0.12), (10, 14, 36))
    b.box((-width / 4, 0.55, 0.14), (width / 2, 0.34, 0.06), _CYAN)
    b.box((width / 4, 0.55, 0.14), (width / 2, 0.34, 0.06), _GOLD)
    # Torcida.
    if lod < 2:
        palette = [(235, 55, 55), (0, 170, 255), (255, 196, 0),
                   (40, 200, 90), (255, 90, 180), (250, 250, 250),
                   (255, 140, 0), (155, 80, 230)]
        per_row = int(width / (1.05 if _detail(lod) else 1.6))
        for row in range(rows):
            y = 0.8 + row * height_step
            z = -row * depth_step - 0.45
            for i in range(per_row):
                if rng.random() < 0.22:
                    continue
                x = -width / 2 + 0.6 + i * (width - 1.2) / max(1, per_row - 1)
                color = palette[rng.randrange(len(palette))]
                b.box((x, y + 0.32, z), (0.42, 0.55, 0.34), color)
                b.box((x, y + 0.72, z), (0.26, 0.30, 0.26),
                      rng.choice([_SKIN, (196, 140, 100),
                                  (140, 96, 64), (240, 200, 170)]))
    return Model(name="arquibancada", parts={"body": b.build()},
                 description="Arquibancada com torcida; encara +Z.")


def build_cone(lod=0):
    """Cone de trânsito laranja com faixa branca e base quadrada."""
    b = MeshBuilder("body")
    seg = _lod_segments(lod, 16, 12, 10)
    b.box((0, 0.025, 0), (0.42, 0.05, 0.42), (214, 92, 20))
    b.cylinder((0, 0.04, 0), (0, 0.72, 0), 0.19, 0.045, (255, 122, 26),
               segments=seg)
    b.cylinder((0, 0.30, 0), (0, 0.47, 0), 0.132, 0.098, _WHITE,
               segments=seg, cap_start=False, cap_end=False)
    b.sphere((0, 0.72, 0), 0.045, (255, 122, 26), lat_segments=6,
             lon_segments=8)
    return Model(name="cone", parts={"body": b.build()},
                 description="Cone de trânsito.")


def build_tire_stack(lod=0, count=3, color=None):
    """Pilha de pneus de proteção (alternando cor e preto)."""
    b = MeshBuilder("body")
    major = _lod_segments(lod, 20, 16, 12)
    minor = _lod_segments(lod, 10, 8, 6)
    for i in range(count):
        tire_color = color if (color and i % 2 == 0) else _TIRE
        if color is None and i % 2 == 0:
            tire_color = _RED
        b.torus((0, 0.19 + i * 0.36, 0), 0.30, 0.185, tire_color,
                major_segments=major, minor_segments=minor, axis="y")
    return Model(name="pilha-de-pneus", parts={"body": b.build()},
                 description="Pilha de pneus de proteção de curva.")


def build_barrier(lod=0, length=3.0):
    """Barreira de blocos alternados vermelho/branco (zebra sólida)."""
    b = MeshBuilder("body")
    blocks = max(2, int(length / 0.75))
    block_w = length / blocks
    for i in range(blocks):
        x = -length / 2 + block_w * (i + 0.5)
        b.chamfered_box((x, 0.30, 0), (block_w - 0.03, 0.60, 0.55), 0.06,
                        _RED if i % 2 == 0 else _WHITE)
        b.box((x, 0.63, 0), (block_w - 0.10, 0.07, 0.40),
              _WHITE if i % 2 == 0 else _RED)
    return Model(name="barreira", parts={"body": b.build()},
                 description="Barreira de blocos vermelho/branco.")


def build_start_gantry(lod=0, width=13.0, height=6.2):
    """Pórtico de largada: treliça, faixa quadriculada e semáforo.

    Atravessa a pista no eixo X; a faixa e o semáforo encaram ``+Z``
    (quem está na largada). As luzes do semáforo são esferas coloridas;
    o renderizador pode trocar a cor por estado ou desenhar a sua.
    """
    b = MeshBuilder("body")
    half = width / 2
    for side in (-1, 1):
        for dz in (-0.35, 0.35):
            b.cylinder((side * half, 0, dz), (side * half, height, dz),
                       0.13, 0.13, _METAL_DARK, segments=9)
        diagonals = _lod_segments(lod, 6, 4, 3)
        for i in range(diagonals):
            y0 = height * i / diagonals
            y1 = height * (i + 1) / diagonals
            b.tube([(side * half, y0, -0.35), (side * half, y1, 0.35)],
                   0.045, _METAL, segments=6)
            b.tube([(side * half, y0, 0.35), (side * half, y1, -0.35)],
                   0.045, _METAL, segments=6)
        b.box((side * half, 0.25, 0), (0.9, 0.5, 1.2), (140, 140, 150))
    # Viga superior em treliça.
    for dy in (0.0, 0.85):
        for dz in (-0.35, 0.35):
            b.cylinder((-half, height + dy, dz), (half, height + dy, dz),
                       0.09, 0.09, _METAL_DARK, segments=8)
    steps = int(width / _lod_segments(lod, 1.1, 1.6, 2.6))
    for i in range(steps + 1):
        x = -half + width * i / steps
        b.tube([(x, height, 0.35), (x, height + 0.85, 0.35)], 0.04,
               _METAL, segments=6)
        if i < steps:
            x2 = -half + width * (i + 1) / steps
            b.tube([(x, height, 0.35), (x2, height + 0.85, 0.35)],
                   0.04, _METAL, segments=6)
    # Faixa quadriculada central.
    banner_w, banner_h = width * 0.62, 1.05
    b.box((0, height + 0.42, 0.30), (banner_w, banner_h, 0.10),
          (10, 14, 36))
    cols, rows = _lod_segments(lod, 16, 12, 8), 3
    cell_w, cell_h = banner_w / cols, banner_h / rows
    for row in range(rows):
        for col in range(cols):
            color = _WHITE if (row + col) % 2 == 0 else _INK
            b.box((-banner_w / 2 + cell_w * (col + 0.5),
                   height + 0.42 - banner_h / 2 + cell_h * (row + 0.5),
                   0.37), (cell_w - 0.015, cell_h - 0.015, 0.05), color)
    # Semáforo de largada pendurado no centro.
    b.box((0, height - 0.75, 0.35), (1.9, 0.62, 0.22), _INK)
    for i, light_color in enumerate([(235, 55, 55), (255, 196, 0),
                                     (46, 204, 113)]):
        x = -0.58 + i * 0.58
        b.cylinder((x, height - 0.75, 0.44), (x, height - 0.75, 0.52),
                   0.20, 0.20, _METAL_DARK, segments=14)
        b.sphere((x, height - 0.75, 0.53), 0.165, light_color,
                 lat_segments=8, lon_segments=12)
    return Model(name="portico-de-largada", parts={"body": b.build()},
                 description="Pórtico de largada com semáforo; encara +Z.")


def build_lamp_post(lod=0, height=5.2):
    """Poste de iluminação da pista, com braço e luminária acesa."""
    b = MeshBuilder("body")
    b.cylinder((0, 0, 0), (0, 0.4, 0), 0.26, 0.18, (140, 140, 150),
               segments=10)
    b.cylinder((0, 0, 0), (0, height, 0), 0.09, 0.06, _METAL_DARK,
               segments=9)
    b.tube([(0, height - 0.1, 0), (0.55, height + 0.28, 0),
            (1.35, height + 0.34, 0)], 0.05, _METAL_DARK, segments=8)
    b.chamfered_box((1.55, height + 0.30, 0), (0.62, 0.16, 0.34), 0.05,
                    _METAL_DARK)
    b.box((1.55, height + 0.20, 0), (0.50, 0.06, 0.26),
          (255, 240, 190))
    b.sphere((1.55, height + 0.14, 0), (0.30, 0.10, 0.18),
             (255, 240, 190, 70), lat_segments=7, lon_segments=10)
    return Model(name="poste", parts={"body": b.build()},
                 description="Poste de iluminação; braço para +X.")


def build_flag_pole(lod=0, height=6.0, color=None):
    """Mastro com bandeira quadriculada (chegada) ondulando em geometria."""
    b = MeshBuilder("body")
    b.cylinder((0, 0, 0), (0, height, 0), 0.045, 0.035, _CHROME,
               segments=9)
    b.sphere((0, height + 0.07, 0), 0.08, _GOLD, lat_segments=7,
             lon_segments=9)
    b.cylinder((0, 0, 0), (0, 0.3, 0), 0.24, 0.17, (140, 140, 150),
               segments=10)
    cols, rows = _lod_segments(lod, 6, 5, 4), _lod_segments(lod, 4, 3, 2)
    flag_w, flag_h = 1.7, 1.05
    for row in range(rows):
        for col in range(cols):
            x0 = flag_w * col / cols
            wave = math.sin(col / cols * math.pi * 1.6) * 0.10
            y = height - 0.25 - flag_h * (row + 0.5) / rows
            cell_color = (_WHITE if (row + col) % 2 == 0 else _INK) \
                if color is None else \
                (color if (row + col) % 2 == 0 else _WHITE)
            b.box((x0 + flag_w / cols / 2, y, wave),
                  (flag_w / cols - 0.01, flag_h / rows - 0.01, 0.025),
                  cell_color, rotation=mat_rotation_y(
                      math.cos(col / cols * math.pi * 1.6) * 0.35))
    return Model(name="mastro-bandeira", parts={"body": b.build()},
                 description="Mastro com bandeira quadriculada para +X.")


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------

_BUILDERS = {
    "kart": build_kart,
    "item-box": build_item_box,
    "item": build_item,
    "oil-puddle": build_oil_puddle,
    "tree": build_tree,
    "pine": build_pine,
    "palm": build_palm,
    "bush": build_bush,
    "rock": build_rock,
    "sign": build_sign,
    "lighthouse": build_lighthouse,
    "mountain": build_mountain,
    "grandstand": build_grandstand,
    "cone": build_cone,
    "tire-stack": build_tire_stack,
    "barrier": build_barrier,
    "start-gantry": build_start_gantry,
    "lamp-post": build_lamp_post,
    "flag-pole": build_flag_pole,
}

_ALIASES = {
    "caixa-de-item": "item-box", "caixa": "item-box",
    "poca-de-oleo": "oil-puddle", "oleo-poca": "oil-puddle",
    "arvore": "tree", "pinheiro": "pine", "palmeira": "palm",
    "arbusto": "bush", "pedra": "rock", "placa": "sign",
    "farol": "lighthouse", "montanha": "mountain",
    "arquibancada": "grandstand", "pilha-de-pneus": "tire-stack",
    "pneus": "tire-stack", "barreira": "barrier",
    "portico": "start-gantry", "portico-de-largada": "start-gantry",
    "poste": "lamp-post", "mastro": "flag-pole",
    "bandeira": "flag-pole",
}


def list_models():
    """Nomes canônicos de todos os modelos que ``build_model`` aceita."""
    return sorted(_BUILDERS)


def build_model(name, **kwargs):
    """Constrói um modelo pelo nome (inglês ou português).

    Exemplos: ``build_model("kart", pilot_index=3, lod=1)``,
    ``build_model("farol")``, ``build_model("item", name="turbo")``,
    ``build_model("placa", kind="curve_left")``. Os ``kwargs`` vão
    direto para a função construtora correspondente.
    """
    key = str(name).strip().lower().replace("_", "-")
    key = _ALIASES.get(key, key)
    builder = _BUILDERS.get(key)
    if builder is None:
        raise ValueError(f"modelo desconhecido: {name!r} "
                         f"(use um de {', '.join(list_models())})")
    return builder(**kwargs)


def catalog(lod=1):
    """Metadados de todos os modelos num LOD (para docs e ferramentas).

    Devolve lista de dicts com ``name``, ``description``, ``parts``,
    ``pivots``, ``triangles``, ``dimensions`` e ``bounding_box``.
    Inclui os 10 karts, a caixa, os 3 itens e todo o cenário.
    """
    entries = []

    def add(model):
        low, high = model.bounding_box()
        entries.append({
            "name": model.name,
            "description": model.description,
            "parts": sorted(model.parts),
            "pivots": {k: list(v) for k, v in model.pivots.items()},
            "triangles": model.triangle_count,
            "dimensions": [round(v, 3) for v in model.dimensions()],
            "bounding_box": [[round(v, 3) for v in low],
                             [round(v, 3) for v in high]],
        })

    for index in range(len(KART_COLORS)):
        add(build_kart(index, lod=lod))
    add(build_item_box(lod=lod))
    for item in ITEM_NAMES:
        add(build_item(item, lod=lod))
    add(build_oil_puddle(lod=lod))
    for name in ("tree", "pine", "palm", "bush", "rock", "lighthouse",
                 "mountain", "grandstand", "cone", "tire-stack",
                 "barrier", "start-gantry", "lamp-post", "flag-pole"):
        add(build_model(name, lod=lod))
    for kind in ("curve_right", "curve_left", "straight"):
        add(build_sign(lod=lod, kind=kind))
    return entries


# ---------------------------------------------------------------------------
# Ponte para o renderizador por software (kart_acessivel/render3d.py)
# ---------------------------------------------------------------------------
# O render3d.py do dev gráfico usa outra convenção: frente para +Z e
# kart maior (rodas traseiras de raio 0,42 m). As funções abaixo
# convertem estes modelos para o formato de malha dele (vértices +
# faces com cor/material) já girados e escalados, sem importar o
# render3d na importação deste módulo.

#: Escala que iguala o comprimento do kart ao do render3d (~2,9 m).
#: A roda daqui é proporcionalmente menor que a dele (raio traseiro
#: ~0,29 m escalado, contra 0,42 m), então use o ``wheel_layout``
#: devolvido por ``kart_for_render3d``, não o ``WHEEL_LAYOUT`` dele.
RENDER3D_KART_SCALE = 1.4


def lod_for_distance(distance_m):
    """LOD recomendado pela distância da câmera, em metros.

    0 até 18 m (kart do jogador e vizinhos), 1 até 45 m, 2 além disso.
    Num renderizador por software, some isso a descarte por distância:
    dez karts em LOD 0 são ~100 mil triângulos por quadro, demais para
    CPU; em LOD 2 com só os próximos detalhados, a cena cabe.
    """
    distance = abs(float(distance_m))
    if distance <= 18:
        return 0
    if distance <= 45:
        return 1
    return 2


def _render3d_classes():
    try:
        from . import render3d
        return render3d.Mesh, render3d.Face
    except Exception:
        try:
            from kart_acessivel import render3d
            return render3d.Mesh, render3d.Face
        except Exception:
            return None, None


def to_render3d_mesh(source, scale=1.0, flip_z=True, name=None,
                     material=None):
    """Converte ``Mesh``/``Model`` para a malha do ``render3d.py``.

    ``flip_z=True`` gira 180 graus em Y (frente ``-Z`` daqui vira
    frente ``+Z`` de lá, sem espelhar o desenho nem inverter o
    winding). ``scale`` multiplica as dimensões em metros — para o
    kart casar com o tamanho do render3d, use
    ``RENDER3D_KART_SCALE`` (1,4). Um ``Model`` entra fundido em
    posição de repouso; para rodas móveis, converta peça a peça.
    Faces translúcidas (sombra) viram cor opaca escura, pois o
    rasterizador por software não faz blending.
    """
    mesh = source.merged() if isinstance(source, Model) else source
    vertices = []
    for x, y, z in mesh.vertices:
        if flip_z:
            x, z = -x, -z
        vertices.append((x * scale, y * scale, z * scale))
    mesh_cls, face_cls = _render3d_classes()
    faces = []
    for indices, color in zip(mesh.faces, mesh.colors):
        rgb = tuple(color[:3])
        if face_cls is not None:
            faces.append(face_cls(tuple(indices), rgb,
                                  material or mesh.name))
        else:  # render3d ausente: objeto compatível por duck typing
            faces.append(type("Face", (), {
                "indices": tuple(indices), "color": rgb,
                "material": material or mesh.name})())
    if mesh_cls is not None:
        return mesh_cls(vertices=vertices, faces=faces,
                        name=name or mesh.name)
    return type("Mesh", (), {"vertices": vertices, "faces": faces,
                             "name": name or mesh.name,
                             "polygon_count": len(faces)})()


def kart_for_render3d(pilot_index=0, lod=1):
    """Kart detalhado pronto para o ``render3d.py``, peça a peça.

    Devolve dict com ``body`` (malha convertida e escalada), ``wheels``
    (dict ``wheel_fl``/``wheel_fr``/``wheel_rl``/``wheel_rr`` com a
    malha local de cada roda, origem no eixo) e ``wheel_layout``
    (tuplas ``(x, y, z, raio, largura, dianteira)`` no mesmo formato
    de ``render3d.WHEEL_LAYOUT``, já na convenção ``+Z`` e na escala
    do renderizador). O giro da roda continua sendo rotação em X e o
    esterço, rotação em Y por fora, como no modelo original.
    """
    model = build_kart(pilot_index, lod=lod)
    scale = RENDER3D_KART_SCALE
    wheels = {}
    layout = []
    for part_name in ("wheel_rl", "wheel_rr", "wheel_fl", "wheel_fr"):
        wheels[part_name] = to_render3d_mesh(
            model.parts[part_name], scale=scale, flip_z=True,
            name=part_name, material="roda")
        pivot = model.pivots[part_name]
        front = part_name in ("wheel_fl", "wheel_fr")
        radius, width = KART_FRONT_WHEEL if front else KART_REAR_WHEEL
        layout.append((-pivot[0] * scale, pivot[1] * scale,
                       -pivot[2] * scale, radius * scale,
                       width * scale, front))
    return {
        "body": to_render3d_mesh(model.parts["body"], scale=scale,
                                 flip_z=True, name=model.name,
                                 material="kart"),
        "wheels": wheels,
        "wheel_layout": tuple(layout),
        "scale": scale,
        "model": model,
    }


# ---------------------------------------------------------------------------
# Kart de runtime barato (orçamento fechado de triângulos)
# ---------------------------------------------------------------------------
# O kart detalhado acima é peça de catálogo/exportação: mesmo o LOD2
# tem 5536 triângulos e NÃO deve ser plugado no renderizador por
# software. Este construtor é a versão de runtime, com identidade
# (número de sete segmentos, padrão de pintura, desenho de capacete e
# contorno) em geometria barata e teto garantido por LOD:
# jogador <= 600, perto <= 350, longe <= 120 triângulos (corpo+rodas).
# O render3d.py tem o porte equivalente na convenção dele; este aqui
# mantém o models3d utilizável sem arrastar o modelo pesado.

RUNTIME_KART_TRIANGLE_BUDGETS = (600, 350, 120)


def _runtime_digit(b, digit, cx, cy, z, width, height, color):
    """Dígito de sete segmentos em quads planos encarando +Z."""
    t = width * 0.30
    layout = {
        "a": (0, height / 2 - t / 2, width, t),
        "g": (0, 0, width, t),
        "d": (0, -height / 2 + t / 2, width, t),
        "f": (-width / 2 + t / 2, height / 4, t, height / 2),
        "b": (width / 2 - t / 2, height / 4, t, height / 2),
        "e": (-width / 2 + t / 2, -height / 4, t, height / 2),
        "c": (width / 2 - t / 2, -height / 4, t, height / 2),
    }
    for segment in _SEGMENTS[str(digit)]:
        dx, dy, sw, sh = layout[segment]
        x0, x1 = cx + dx - sw / 2, cx + dx + sw / 2
        y0, y1 = cy + dy - sh / 2, cy + dy + sh / 2
        b.quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), color)


def build_runtime_kart(pilot_index=0, lod=0, color=None, number=None,
                       outline=None):
    """Kart barato p/ runtime, nas convenções deste módulo.

    Frente para -Z, origem no chão sob o centro, rodas móveis nos
    pivôs ``KART_WHEEL_PIVOTS``. ``lod`` 0=jogador, 1=perto, 2=longe;
    o total de triângulos respeita ``RUNTIME_KART_TRIANGLE_BUDGETS``.
    """
    lod = max(0, min(2, int(lod)))
    index = int(pilot_index) % len(KART_COLORS)
    body_color = tuple(color[:3]) if color else KART_COLORS[index]
    dark = shade(body_color, 0.62)
    accent = _GOLD if index == 0 else _WHITE
    suit = lerp_color(body_color, _WHITE, 0.25)
    outline = tuple(outline[:3]) if outline else _INK
    if number is None:
        number = index + 1
    b = MeshBuilder("kart-runtime-body")

    # Carroceria (frente -Z, traseira +Z).
    b.box((0, 0.17, 0), (0.8, 0.12, 1.6), outline)               # chassi/contorno
    b.wedge((0, 0.32, -0.55), (0.6, 0.3, 0.75), body_color)      # bico
    if lod == 0:
        b.box((0, 0.16, -0.92), (0.92, 0.08, 0.2), outline)      # spoiler diant.
    if lod < 2:
        for side in (-1, 1):
            b.box((side * 0.43, 0.32, 0.02), (0.32, 0.32, 0.95),
                  body_color)                                    # sidepod
            if lod == 0:
                b.box((side * 0.43, 0.5, 0.02), (0.34, 0.04, 0.98),
                      outline)                                   # contorno topo
            else:  # LOD1: contorno em quad, não caixa
                x0, x1 = side * 0.43 - 0.17, side * 0.43 + 0.17
                b.quad((x0, 0.49, -0.47), (x1, 0.49, -0.47),
                       (x1, 0.49, 0.51), (x0, 0.49, 0.51), outline)
        b.box((0, 0.38, 0.28), (0.62, 0.3, 0.8), _SEAT)          # cockpit
    else:
        b.box((0, 0.32, 0.3), (1.18, 0.32, 1.3), body_color)
    if lod == 0:
        b.box((0, 0.58, 0.58), (0.54, 0.56, 0.12), _INK,
              rotation=mat_rotation_x(0.24))                     # banco
    if lod < 2:
        b.box((0, 0.42, 0.78), (0.76, 0.4, 0.36), body_color)    # traseira
    # Placa de número: contorno atrás, placa branca, dígitos à frente.
    if lod == 2:
        b.quad((-0.23, 0.33, 0.965), (0.23, 0.33, 0.965),
               (0.23, 0.71, 0.965), (-0.23, 0.71, 0.965), outline)
        b.quad((-0.2, 0.36, 0.99), (0.2, 0.36, 0.99),
               (0.2, 0.68, 0.99), (-0.2, 0.68, 0.99), _WHITE)
    else:
        b.box((0, 0.52, 0.965), (0.46, 0.38, 0.03), outline)
        b.box((0, 0.52, 0.99), (0.4, 0.32, 0.03), _WHITE)
    text = str(number)
    if len(text) == 1:
        _runtime_digit(b, text, 0.0, 0.52, 1.012, 0.18, 0.26, _INK)
    else:
        _runtime_digit(b, text[0], -0.1, 0.52, 1.012, 0.14, 0.24, _INK)
        _runtime_digit(b, text[1], 0.1, 0.52, 1.012, 0.14, 0.24, _INK)
    # Aerofólio com endplates de contorno.
    if lod == 0:
        for side in (-1, 1):
            b.box((side * 0.52, 0.82, 0.86), (0.05, 0.28, 0.38),
                  outline)
    b.box((0, 0.9, 0.86), (1.08, 0.06, 0.34), body_color,
          rotation=mat_rotation_x(0.17))
    # Padrão de pintura em quads (assinatura do piloto).
    pattern_color = _GOLD if index == 0 else _WHITE
    if index == 8:
        pattern_color = _INK
    stripes = {0: [0.0], 4: [-0.11, 0.11], 6: [0.14]}.get(index, [0.0])
    for x in stripes:
        b.quad((x - 0.07, 0.478, -0.88), (x + 0.07, 0.478, -0.88),
               (x + 0.07, 0.478, -0.3), (x - 0.07, 0.478, -0.3),
               pattern_color)
    if lod < 2:
        for side in (-1, 1):
            x = side * 0.595
            quad = [(x, 0.4, -0.4), (x, 0.4, 0.42), (x, 0.5, 0.42),
                    (x, 0.5, -0.4)]
            if side < 0:
                quad.reverse()
            b.quad(*quad, pattern_color)
        b.quad((-0.4, 0.74, 0.965), (0.4, 0.74, 0.965),
               (0.4, 0.82, 0.965), (-0.4, 0.82, 0.965), pattern_color)
    # Piloto.
    b.box((0, 0.68, 0.36), (0.44, 0.5, 0.28), suit,
          rotation=mat_rotation_x(-0.17))                        # tronco
    if lod == 0:
        for side in (-1, 1):
            b.box((side * 0.17, 0.42, -0.08), (0.16, 0.14, 0.62),
                  shade(suit, 0.7))                              # perna
            b.box((side * 0.27, 0.72, 0.12), (0.13, 0.13, 0.5), suit,
                  rotation=mat_rotation_x(0.42))                 # braço
    helmet_center = (0, 1.02, 0.4)
    lat, lon = ((4, 8), (3, 6), (2, 6))[lod]
    b.sphere(helmet_center, (0.25, 0.27, 0.27), body_color,
             lat_segments=lat, lon_segments=lon)
    if lod == 0:
        b.box((0, 1.05, 0.15), (0.32, 0.13, 0.09), (14, 22, 40))  # viseira
    else:
        b.quad((-0.16, 0.99, 0.14), (0.16, 0.99, 0.14),
               (0.16, 1.12, 0.14), (-0.16, 1.12, 0.14), (14, 22, 40))
    # Desenho do capacete: banda traseira + faixa no topo.
    b.sphere(helmet_center, (0.258, 0.278, 0.278), pattern_color,
             lat_segments=1, lon_segments=(8, 6, 4)[lod],
             phi_start=math.pi * 0.42, phi_end=math.pi * 0.62,
             theta_start=math.pi * 0.15, theta_end=math.pi * 0.85)
    if lod == 0:
        b.box((0.1 if index == 6 else 0.0, 1.29, 0.4),
              (0.12, 0.05, 0.44), pattern_color)
    elif lod == 1:
        x = 0.1 if index == 6 else 0.0
        b.quad((x - 0.06, 1.295, 0.18), (x + 0.06, 1.295, 0.18),
               (x + 0.06, 1.295, 0.62), (x - 0.06, 1.295, 0.62),
               pattern_color)
    parts = {"body": b.build()}

    # Rodas baratas por LOD (origem no eixo, eixo X).
    pivots = dict(KART_WHEEL_PIVOTS)
    for name, pivot in pivots.items():
        front = name in ("wheel_fl", "wheel_fr")
        radius, width = KART_FRONT_WHEEL if front else KART_REAR_WHEEL
        wheel = MeshBuilder(name)
        if lod == 2:
            # Longe: cruz de quads (silhueta de trás e de lado).
            wheel.quad((-width / 2, -radius, 0), (width / 2, -radius, 0),
                       (width / 2, radius, 0), (-width / 2, radius, 0),
                       _TIRE)
            wheel.quad((0, -radius, -radius), (0, radius, -radius),
                       (0, radius, radius), (0, -radius, radius), _TIRE)
        else:
            segments = 10 if lod == 0 else 8
            wheel.cylinder((-width / 2, 0, 0), (width / 2, 0, 0),
                           radius, radius, _TIRE, segments=segments)
            if lod == 0:
                wheel.cylinder((-width / 2 - 0.012, 0, 0),
                               (width / 2 + 0.012, 0, 0),
                               radius * 0.52, radius * 0.52, accent,
                               segments=segments, cap_start=False,
                               cap_end=False)
        parts[name] = wheel.build()
    return Model(
        name="kart-runtime-%s-lod%d" % (KART_COLOR_NAMES[index], lod),
        parts=parts, pivots=pivots,
        description=("Kart de runtime barato (%s, numero %s, LOD %d); "
                     "orcamento %d triangulos."
                     % (KART_PATTERNS[index], number, lod,
                        RUNTIME_KART_TRIANGLE_BUDGETS[lod])))
