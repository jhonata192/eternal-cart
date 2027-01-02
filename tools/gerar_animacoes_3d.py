#!/usr/bin/env python3
"""Gera GLBs animados do Eternal Cart: carros, pista e céu.

Usa só a biblioteca padrão e os modelos procedurais de
``kart_acessivel.models3d`` (nenhum asset de terceiros). Cada GLB traz
nós nomeados e animações glTF de translação/rotação/escala, prontas
para Blender, Godot, Unity ou um visualizador glTF.

Uso, na raiz do repositório:

    python3 tools/gerar_animacoes_3d.py --saida assets/animacoes

Convenções (as mesmas de MODELOS_3D.md): metro, +Y para cima,
frente do kart para -Z, chão em Y=0.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kart_acessivel import models3d as m3  # noqa: E402

TAU = math.tau


# ------------------------------------------------------------------ math
def quat(axis, angle):
    s = math.sin(angle / 2.0)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(angle / 2.0))


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def euler(rx=0.0, ry=0.0, rz=0.0):
    return qmul(quat((0, 1, 0), ry), qmul(quat((1, 0, 0), rx), quat((0, 0, 1), rz)))


def keys(duration, fn, fps=20):
    n = max(2, int(round(duration * fps)) + 1)
    times = [duration * i / (n - 1) for i in range(n)]
    return times, [fn(t / duration) for t in times]


# ------------------------------------------------------------------ cena
class Scene:
    def __init__(self, name):
        self.name = name
        self.nodes = []        # dicts glTF + "_mesh" opcional
        self.meshes = []       # Mesh do models3d
        self.animations = []   # (nome, [(nó, caminho, tempos, valores)])

    def node(self, name, mesh=None, translation=(0, 0, 0), rotation=(0, 0, 0, 1),
             scale=(1, 1, 1), parent=None):
        idx = len(self.nodes)
        node = {"name": name, "translation": list(translation),
                "rotation": list(rotation), "scale": list(scale)}
        if mesh is not None:
            node["_mesh"] = len(self.meshes)
            self.meshes.append(mesh)
        self.nodes.append(node)
        if parent is not None:
            self.nodes[parent].setdefault("children", []).append(idx)
        return idx

    def model(self, name, model, translation=(0, 0, 0), rotation=(0, 0, 0, 1),
              scale=(1, 1, 1), parent=None):
        """Insere um Model do models3d; devolve (raiz, {peça: nó})."""
        root = self.node(name, None, translation, rotation, scale, parent)
        parts = {}
        for part_name, mesh in model.parts.items():
            pivot = model.pivots.get(part_name, (0, 0, 0))
            parts[part_name] = self.node(f"{name}_{part_name}", mesh, pivot, parent=root)
        return root, parts

    def animate(self, name, channels):
        self.animations.append((name, channels))


# ------------------------------------------------------------- malhas extra
def box_mesh(name, center, size, color):
    b = m3.MeshBuilder(name)
    b.box(center, size, color)
    return b.build()


def sphere_mesh(name, radius, color, lat=10, lon=16):
    b = m3.MeshBuilder(name)
    b.sphere((0, 0, 0), (radius, radius, radius), color,
             lat_segments=lat, lon_segments=lon)
    return b.build()


def cloud_mesh(name, seed=0):
    b = m3.MeshBuilder(name)
    puffs = [(-1.1, 0, 0, 0.75), (-0.35, 0.28, 0.1, 1.0), (0.45, 0.18, -0.1, 0.9),
             (1.15, -0.05, 0.05, 0.65), (0.05, -0.25, 0.25, 0.8)]
    for i, (x, y, z, r) in enumerate(puffs):
        b.sphere((x, y, z), (r, r * 0.62, r * 0.8), (248, 250, 255),
                 lat_segments=8, lon_segments=12)
    return b.build()


def sky_dome_mesh(name="ceu", radius=90.0):
    """Cúpula com degradê: horizonte claro, topo azul (ou entardecer)."""
    b = m3.MeshBuilder(name)
    lat_steps, lon_steps = 10, 24
    horizon, zenith = (196, 228, 248), (52, 118, 205)
    for i in range(lat_steps):
        phi0 = (i / lat_steps) * math.pi / 2
        phi1 = ((i + 1) / lat_steps) * math.pi / 2
        f = i / max(1, lat_steps - 1)
        color = tuple(int(horizon[c] + (zenith[c] - horizon[c]) * f) for c in range(3))
        for j in range(lon_steps):
            th0, th1 = j / lon_steps * TAU, (j + 1) / lon_steps * TAU
            def p(phi, th):
                return (radius * math.cos(phi) * math.cos(th),
                        radius * math.sin(phi),
                        radius * math.cos(phi) * math.sin(th))
            b.quad(p(phi0, th0), p(phi0, th1), p(phi1, th1), p(phi1, th0), color)
    return b.build()


def rainbow_mesh(name="arco_iris"):
    b = m3.MeshBuilder(name)
    colors = [(235, 60, 50), (245, 140, 40), (250, 215, 60),
              (70, 190, 90), (60, 130, 230), (140, 90, 200)]
    for k, color in enumerate(colors):
        r = 26.0 - k * 0.85
        pts = [(r * math.cos(a), r * math.sin(a), 0)
               for a in [i / 24 * math.pi for i in range(25)]]
        b.tube(pts, 0.42, color, segments=6)
    return b.build()


def bird_mesh(name="passaro"):
    b = m3.MeshBuilder(name)
    b.sphere((0, 0, 0), (0.16, 0.13, 0.34), (60, 70, 95), lat_segments=6, lon_segments=10)
    b.sphere((0, 0.08, -0.36), (0.11, 0.11, 0.11), (80, 95, 125), lat_segments=6, lon_segments=10)
    return b.build()


def wing_mesh(name, side):
    b = m3.MeshBuilder(name)
    b.box((side * 0.42, 0, 0), (0.84, 0.04, 0.30), (75, 88, 115))
    return b.build()


def track_mesh(name="pista"):
    """Trecho reto: grama, asfalto, zebras, faixas e linha de largada."""
    b = m3.MeshBuilder(name)
    for i in range(15):                                            # segmentos
        z = -42 + i * 6.0
        b.box((0, -0.06, z), (70, 0.1, 6.0), (74, 160, 74))       # grama
        b.box((0, 0.0, z), (9.0, 0.08, 6.0), (52, 54, 60))        # asfalto
    for i in range(30):                                            # zebras
        z = -43.5 + i * 3.0
        color = (215, 45, 45) if i % 2 == 0 else (245, 245, 245)
        b.box((-4.85, 0.02, z), (0.7, 0.1, 3.0), color)
        b.box((4.85, 0.02, z), (0.7, 0.1, 3.0), color)
    for i in range(15):                                            # faixa central
        b.box((0, 0.05, -42 + i * 6.0), (0.28, 0.03, 2.6), (250, 250, 240))
    for ix in range(9):                                            # largada xadrez
        for iz in range(2):
            color = (20, 20, 20) if (ix + iz) % 2 == 0 else (250, 250, 250)
            b.box((-4 + ix, 0.05, 6.0 + iz), (1.0, 0.03, 1.0), color)
    return b.build()


def beam_mesh(name="feixe_farol"):
    b = m3.MeshBuilder(name)
    b.cylinder((0, 0, 0), (16, -1.5, 0), 0.35, 2.6, (255, 240, 170, 110), segments=12)
    return b.build()


# ------------------------------------------------------------------ carros
def add_kart(scene, pilot, name, translation=(0, 0, 0), lod=1):
    root, parts = scene.model(name, m3.build_kart(pilot, lod=lod), translation)
    return root, parts


def kart_channels(root, parts, duration, body_fn, wheel_speed=0.0, steer=0.0,
                  base=(0, 0, 0)):
    """body_fn(u) -> (translação extra, (rx, ry, rz)); rodas giram/esterçam."""
    chans = []
    t, vals = keys(duration, lambda u: tuple(base[i] + body_fn(u)[0][i] for i in range(3)))
    chans.append((root, "translation", t, vals))
    t, vals = keys(duration, lambda u: euler(*body_fn(u)[1]))
    chans.append((root, "rotation", t, vals))
    for part, node in parts.items():
        if not part.startswith("wheel"):
            continue
        front = part in ("wheel_fl", "wheel_fr")
        def wheel_rot(u, front=front):
            spin = -wheel_speed * duration * u
            yaw = steer(u) if callable(steer) else (steer if front else 0.0)
            return qmul(quat((0, 1, 0), yaw if front else 0.0), quat((1, 0, 0), spin))
        t, vals = keys(duration, wheel_rot, fps=30)
        chans.append((node, "rotation", t, vals))
    return chans


def build_carros():
    s = Scene("eternal-cart-carros")
    s.node("chao_pista", track_mesh())
    karts = []
    for pilot, x in ((0, 0.0), (3, -2.6), (6, 2.6)):
        karts.append(add_kart(s, pilot, f"kart{pilot}", (x, 0, 0)))
    root, parts = karts[0]
    zero = lambda u: ((0, 0, 0), (0, 0, 0))  # noqa: E731

    s.animate("parado_motor", kart_channels(root, parts, 1.6,
              lambda u: ((0, 0.012 * abs(math.sin(u * TAU * 3)), 0),
                         (0.01 * math.sin(u * TAU * 3), 0, 0))))
    s.animate("acelerar", kart_channels(root, parts, 1.8,
              lambda u: ((0, 0.01 * math.sin(u * TAU * 5), -2.2 * u * u),
                         (0.06 * math.sin(min(1, u * 2) * math.pi), 0, 0)),
              wheel_speed=14.0))
    s.animate("frear", kart_channels(root, parts, 1.6,
              lambda u: ((0, 0.015 * math.sin(u * TAU * 4), -1.4 * (1 - (1 - u) ** 2)),
                         (-0.09 * math.sin(min(1, u * 1.6) * math.pi), 0, 0)),
              wheel_speed=5.0))
    for nome, lado in (("curva_esquerda", 1), ("curva_direita", -1)):
        s.animate(nome, kart_channels(root, parts, 2.0,
                  lambda u, lado=lado: ((lado * -0.7 * math.sin(u * math.pi), 0,
                                         -1.6 * u),
                                        (0, lado * 0.35 * math.sin(u * math.pi),
                                         lado * 0.13 * math.sin(u * math.pi))),
                  wheel_speed=9.0,
                  steer=lambda u, lado=lado: lado * 0.5 * math.sin(u * math.pi)))
    s.animate("drift", kart_channels(root, parts, 2.0,
              lambda u: ((-0.9 * math.sin(u * math.pi), 0.01 * math.sin(u * TAU * 6),
                          -1.8 * u),
                         (0, 0.65 * math.sin(u * math.pi),
                          0.10 * math.sin(u * math.pi))),
              wheel_speed=11.0, steer=lambda u: -0.55 * math.sin(u * math.pi)))
    s.animate("turbo", kart_channels(root, parts, 1.6,
              lambda u: ((0.02 * math.sin(u * TAU * 14), 0.02 * abs(math.sin(u * TAU * 7)),
                          -3.4 * u * u),
                         (0.10 * math.sin(min(1, u * 2.5) * math.pi), 0,
                          0.02 * math.sin(u * TAU * 9))),
              wheel_speed=22.0))
    s.animate("colisao_giro", kart_channels(root, parts, 1.8,
              lambda u: ((0.5 * math.sin(u * math.pi), 0.22 * math.sin(u * math.pi), 0),
                         (0.12 * math.sin(u * TAU), TAU * u * u, 0.15 * math.sin(u * TAU))),
              wheel_speed=3.0))
    s.animate("vitoria_pulo", kart_channels(root, parts, 1.8,
              lambda u: ((0, 0.42 * abs(math.sin(u * math.pi * 3)), 0),
                         (0, 0.5 * math.sin(u * TAU), 0.08 * math.sin(u * TAU * 3)))))
    chans = []
    for i, (r, p) in enumerate(karts):
        base = (-2.6, 0, 0) if i == 1 else ((2.6, 0, 0) if i == 2 else (0, 0, 0))
        phase = (0.0, 0.7, 1.4)[i]
        chans += kart_channels(r, p, 2.4,
                    lambda u, phase=phase: ((0.35 * math.sin(u * TAU + phase), 0,
                                             -3.0 * u + 1.1 * math.sin(u * TAU + phase)),
                                            (0, 0.08 * math.sin(u * TAU + phase),
                                             0.05 * math.sin(u * TAU + phase))),
                    wheel_speed=13.0, base=base)
    s.animate("corrida_tres_karts", chans)
    return s


# ------------------------------------------------------------------ pista
def build_pista():
    s = Scene("eternal-cart-pista")
    s.node("chao_pista", track_mesh())
    s.model("portico", m3.build_start_gantry(lod=1), (0, 0, 7.5))
    lights = []
    for i, color in enumerate(((230, 50, 45), (245, 190, 50), (60, 205, 90))):
        lights.append(s.node(f"semaforo_{i}", sphere_mesh(f"luz{i}", 0.30, color),
                             (-1.1 + i * 1.1, 5.35, 7.0)))
    boxes = []
    for i, (x, z) in enumerate(((-2.4, -6), (0, -6), (2.4, -6), (-1.2, -16), (1.2, -16))):
        root, parts = s.model(f"caixa_item_{i}", m3.build_item_box(lod=1), (x, 0, z))
        boxes.append(parts["box"])
    items = []
    for i, nome in enumerate(("turbo", "escudo", "oleo")):
        root, parts = s.model(f"item_{nome}", m3.build_item(nome, lod=1),
                              (-2.4 + i * 2.4, 0, 2.5))
        items.append(parts["item"])
    flags = []
    for i, (x, z) in enumerate(((-6.2, 7.5), (6.2, 7.5), (-6.2, -12), (6.2, -12))):
        root, _ = s.model(f"bandeira_{i}", m3.build_flag_pole(lod=1), (x, 0, z))
        flags.append(root)
    trees = []
    for i, (x, z) in enumerate(((-9, -4), (9.5, -9), (-10, -18), (10, 2))):
        root, _ = s.model(f"arvore_{i}", m3.build_tree(lod=1, seed=i + 1), (x, 0, z))
        trees.append(root)
    for i, (x, z) in enumerate(((-12, 10), (12, -20))):
        root, _ = s.model(f"pinheiro_{i}", m3.build_pine(lod=1, seed=i + 3), (x, 0, z))
        trees.append(root)
    for i, (x, z) in enumerate(((-10, -26), (10.5, -30))):
        root, _ = s.model(f"palmeira_{i}", m3.build_palm(lod=1, seed=i + 5), (x, 0, z))
        trees.append(root)
    s.model("arquibancada", m3.build_grandstand(lod=1), (-17, 0, -2),
            rotation=euler(ry=math.pi / 2))
    s.model("farol", m3.build_lighthouse(lod=1), (17, 0, -22))
    beam = s.node("feixe_farol", beam_mesh(), (17, 11.4, -22))
    for i, (x, z, h) in enumerate(((-24, -34, 24), (0, -42, 30), (26, -34, 22))):
        s.model(f"montanha_{i}", m3.build_mountain(lod=1, seed=i + 2, height=h), (x, 0, z))
    for i, (x, z) in enumerate(((-5.6, -2), (5.6, -2), (-5.6, -11), (5.6, -11))):
        s.model(f"cone_{i}", m3.build_cone(lod=1), (x, 0, z))
        s.model(f"pneus_{i}", m3.build_tire_stack(lod=1), (x * 1.25, 0, z - 3))
    s.model("placa_curva", m3.build_sign(lod=1, kind="curve_right"), (6.4, 0, -20))
    s.model("poste_0", m3.build_lamp_post(lod=1), (-6.4, 0, -8))
    s.model("poste_1", m3.build_lamp_post(lod=1), (6.4, 0, 4),
            rotation=euler(ry=math.pi))

    chans = []
    for i, node in enumerate(lights):
        def light_scale(u, i=i):
            on = 1.0 if u >= i / 3 else 0.25
            pulse = 1.0 + (0.35 * math.sin((u - i / 3) * TAU * 2)
                           if u >= i / 3 else 0.0)
            v = on * pulse
            return (v, v, v)
        t, vals = keys(2.4, light_scale)
        chans.append((node, "scale", t, vals))
    s.animate("largada_semaforo", chans)

    chans = []
    for i, node in enumerate(boxes + items):
        t, vals = keys(2.0, lambda u, i=i: euler(ry=TAU * u + i))
        chans.append((node, "rotation", t, vals))
        base_y = 0.85 if i < len(boxes) else 0.70
        t, vals = keys(2.0, lambda u, i=i, base_y=base_y:
                       (0, base_y + 0.16 * math.sin(u * TAU * 2 + i), 0))
        chans.append((node, "translation", t, vals))
    s.animate("caixas_e_itens_girando", chans)

    chans = []
    for i, node in enumerate(flags):
        t, vals = keys(2.0, lambda u, i=i: euler(
            rz=0.06 * math.sin(u * TAU * 3 + i), ry=0.18 * math.sin(u * TAU * 2 + i)))
        chans.append((node, "rotation", t, vals))
    s.animate("bandeiras_ondulando", chans)

    chans = []
    for i, node in enumerate(trees):
        t, vals = keys(2.4, lambda u, i=i: euler(
            rz=0.025 * math.sin(u * TAU * 2 + i * 1.3),
            rx=0.015 * math.sin(u * TAU * 3 + i)))
        chans.append((node, "rotation", t, vals))
    s.animate("vento_nas_arvores", chans)

    t, vals = keys(3.2, lambda u: euler(ry=TAU * u))
    s.animate("farol_girando", [(beam, "rotation", t, vals)])
    return s


# ------------------------------------------------------------------ céu
def build_ceu():
    s = Scene("eternal-cart-ceu")
    s.node("cupula_ceu", sky_dome_mesh())
    s.node("chao_pista", track_mesh())
    sun = s.node("sol", sphere_mesh("sol", 3.2, (255, 214, 80)), (-38, 26, -70))
    moon = s.node("lua", sphere_mesh("lua", 2.0, (232, 236, 245)), (42, 34, -68))
    clouds = []
    for i, (x, y, z, sc) in enumerate(((-26, 24, -58, 2.2), (-6, 30, -66, 3.0),
                                       (16, 25, -60, 2.4), (34, 32, -70, 3.4),
                                       (-40, 33, -72, 2.8))):
        clouds.append((s.node(f"nuvem_{i}", cloud_mesh(f"nuvem{i}", i),
                              (x, y, z), scale=(sc, sc, sc)), x, y, z))
    star_b = m3.MeshBuilder("estrelas")
    for i in range(90):
        a = i * 2.39996
        y = 18 + (i * 37 % 46)
        r = 78
        star_b.sphere((r * math.cos(a) * 0.8, y, -abs(r * math.sin(a)) - 8),
                      (0.35, 0.35, 0.35), (255, 252, 220), lat_segments=4, lon_segments=6)
    stars = s.node("estrelas", star_b.build(), scale=(0.01, 0.01, 0.01))
    rainbow = s.node("arco_iris", rainbow_mesh(), (0, 0, -62), scale=(0.01, 0.01, 0.01))
    birds = []
    for i in range(5):
        root = s.node(f"passaro_{i}", bird_mesh(f"passaro{i}"),
                      (-24 + i * 3.2, 17 + (i % 3), -44 - i * 2))
        wl = s.node(f"asa_esq_{i}", wing_mesh(f"asa_e{i}", -1), (-0.12, 0.08, 0), parent=root)
        wr = s.node(f"asa_dir_{i}", wing_mesh(f"asa_d{i}", 1), (0.12, 0.08, 0), parent=root)
        birds.append((root, wl, wr, -24 + i * 3.2, 17 + (i % 3), -44 - i * 2))

    chans = []
    for i, (node, x, y, z) in enumerate(clouds):
        t, vals = keys(3.2, lambda u, x=x, y=y, z=z, i=i:
                       (x + 14 * u, y + 0.8 * math.sin(u * TAU + i), z))
        chans.append((node, "translation", t, vals))
    s.animate("nuvens_passando", chans)

    t, vals = keys(3.2, lambda u: (-44 + 30 * u, 4 + 30 * math.sin(u * math.pi / 2), -70))
    t2, vals2 = keys(3.2, lambda u: (1, 1, 1) if u < 0.15 else (0.01, 0.01, 0.01))
    s.animate("sol_nascendo", [(sun, "translation", t, vals),
                               (stars, "scale", t2, vals2)])
    t, vals = keys(3.2, lambda u: (-14 + 34 * u, 34 - 31 * u * u, -70))
    t2, vals2 = keys(3.2, lambda u: (0.01, 0.01, 0.01) if u < 0.55 else (1, 1, 1))
    s.animate("por_do_sol", [(sun, "translation", t, vals),
                             (stars, "scale", t2, vals2),
                             (moon, "translation",
                              *keys(3.2, lambda u: (42, 12 + 24 * u, -68)))])
    chans = [(sun, "scale", *keys(2.4, lambda u: (0.01, 0.01, 0.01))),
             (stars, "scale", *keys(2.4, lambda u: (1 + 0.06 * math.sin(u * TAU * 4),) * 3)),
             (moon, "translation", *keys(2.4, lambda u: (42 - 6 * u, 34 + 2 * math.sin(u * math.pi), -68)))]
    s.animate("noite_estrelas", chans)

    chans = []
    for i, (root, wl, wr, x, y, z) in enumerate(birds):
        chans.append((root, "translation", *keys(
            3.2, lambda u, x=x, y=y, z=z, i=i:
            (x + 46 * u, y + 1.6 * math.sin(u * TAU * 2 + i), z + 6 * u))))
        flap = lambda u, i=i: euler(rz=0.75 * math.sin(u * TAU * 9 + i))  # noqa: E731
        chans.append((wl, "rotation", *keys(3.2, flap, fps=30)))
        chans.append((wr, "rotation", *keys(
            3.2, lambda u, i=i: euler(rz=-0.75 * math.sin(u * TAU * 9 + i)), fps=30)))
    s.animate("passaros_voando", chans)

    s.animate("arco_iris", [(rainbow, "scale", *keys(
        2.4, lambda u: (max(0.01, math.sin(min(1, u * 1.4) * math.pi / 2)),) * 3))])
    return s


# ------------------------------------------------------------- cena completa
def build_completa():
    """Pista + céu + três karts, com a corrida inteira animada."""
    pista, ceu, carros = build_pista(), build_ceu(), build_carros()
    s = Scene("eternal-cart-cena-completa")
    offset = {}
    for src in (ceu, pista):
        base = len(s.nodes)
        mesh_base = len(s.meshes)
        s.meshes.extend(src.meshes)
        for node in src.nodes:
            node = dict(node)
            if "_mesh" in node:
                node["_mesh"] += mesh_base
            if "children" in node:
                node["children"] = [c + base for c in node["children"]]
            s.nodes.append(node)
        offset[id(src)] = base
    karts = []
    for pilot, x, z in ((0, 0, 10), (3, -2.6, 13), (6, 2.6, 13)):
        karts.append((add_kart(s, pilot, f"kart{pilot}", (x, 0, z)), x, z))

    # reaproveita canais da pista/céu que interessam, com índices deslocados
    wanted = {"caixas_e_itens_girando", "bandeiras_ondulando",
              "vento_nas_arvores", "nuvens_passando", "passaros_voando"}
    chans = []
    for src in (ceu, pista):
        for nome, channels in src.animations:
            if nome in wanted:
                chans += [(n + offset[id(src)], p, t, v) for n, p, t, v in channels]
    for i, ((root, parts), x, z) in enumerate(karts):
        phase = i * 0.9
        chans += kart_channels(root, parts, 3.2,
                    lambda u, phase=phase: ((0.4 * math.sin(u * TAU + phase), 0,
                                             -19 * u + 1.4 * math.sin(u * TAU + phase)),
                                            (0, 0.07 * math.sin(u * TAU + phase),
                                             0.05 * math.sin(u * TAU + phase))),
                    wheel_speed=16.0, base=(x, 0, z))
    # canais reaproveitados têm durações próprias; normaliza tudo p/ 3,2 s
    fixed = []
    for node, path, times, values in chans:
        if times[-1] != 3.2:
            scale = 3.2 / times[-1]
            times = [t * scale for t in times]
        fixed.append((node, path, times, values))
    s.animate("corrida_completa", fixed)
    s.animate("largada", [(n + offset[id(pista)], p, t, v)
                          for nome, channels in pista.animations
                          if nome == "largada_semaforo"
                          for n, p, t, v in channels])
    return s


# ------------------------------------------------------------------ GLB
def write_glb(scene, out_path):
    blob = bytearray()
    views, accessors = [], []

    def add_accessor(data, comp_type, acc_type, count, minmax=None, normalized=False):
        while len(blob) % 4:
            blob.append(0)
        offset = len(blob)
        blob.extend(data)
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data)})
        acc = {"bufferView": len(views) - 1, "componentType": comp_type,
               "count": count, "type": acc_type}
        if minmax:
            acc["min"], acc["max"] = minmax
        if normalized:
            acc["normalized"] = True
        accessors.append(acc)
        return len(accessors) - 1

    gltf_meshes = []
    for mesh in scene.meshes:
        pos, nor, col = [], [], []
        normals = mesh.normals
        for fi, face in enumerate(mesh.faces):
            rgba = mesh.colors[fi]
            for vi in face:
                pos.extend(mesh.vertices[vi])
                nor.extend(normals[fi])
                col.extend(rgba)
        mins = [min(pos[i::3]) for i in range(3)]
        maxs = [max(pos[i::3]) for i in range(3)]
        gltf_meshes.append({"name": mesh.name, "primitives": [{
            "attributes": {
                "POSITION": add_accessor(struct.pack(f"<{len(pos)}f", *pos),
                                         5126, "VEC3", len(pos) // 3, (mins, maxs)),
                "NORMAL": add_accessor(struct.pack(f"<{len(nor)}f", *nor),
                                       5126, "VEC3", len(nor) // 3),
                "COLOR_0": add_accessor(bytes(col), 5121, "VEC4",
                                        len(col) // 4, normalized=True)},
            "material": 0}]})

    animations = []
    for nome, channels in scene.animations:
        samplers, chans = [], []
        for node, path, times, values in channels:
            flat = [c for v in values for c in v]
            acc_type = "VEC4" if path == "rotation" else "VEC3"
            samplers.append({
                "input": add_accessor(struct.pack(f"<{len(times)}f", *times),
                                      5126, "SCALAR", len(times),
                                      ([min(times)], [max(times)])),
                "output": add_accessor(struct.pack(f"<{len(flat)}f", *flat),
                                       5126, acc_type, len(values)),
                "interpolation": "LINEAR"})
            chans.append({"sampler": len(samplers) - 1,
                          "target": {"node": node, "path": path}})
        animations.append({"name": nome, "samplers": samplers, "channels": chans})

    nodes = []
    for node in scene.nodes:
        node = dict(node)
        if "_mesh" in node:
            node["mesh"] = node.pop("_mesh")
        nodes.append(node)
    roots = [i for i in range(len(nodes))
             if not any(i in n.get("children", []) for n in nodes)]
    gltf = {"asset": {"version": "2.0", "generator": "Eternal Cart gerar_animacoes_3d"},
            "scene": 0, "scenes": [{"name": scene.name, "nodes": roots}],
            "nodes": nodes, "meshes": gltf_meshes,
            "materials": [{"name": "cor_por_vertice", "doubleSided": True,
                           "pbrMetallicRoughness": {
                               "baseColorFactor": [1, 1, 1, 1],
                               "metallicFactor": 0.0, "roughnessFactor": 0.85}}],
            "animations": animations,
            "buffers": [{"byteLength": len(blob)}],
            "bufferViews": views, "accessors": accessors}
    js = json.dumps(gltf, ensure_ascii=False).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(out_path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total))
        fh.write(struct.pack("<II", len(js), 0x4E4F534A))
        fh.write(js)
        fh.write(struct.pack("<II", len(blob), 0x004E4942))
        fh.write(blob)
    return out_path


BUILDERS = {
    "eternal-cart-carros-animacoes.glb": build_carros,
    "eternal-cart-pista-animacoes.glb": build_pista,
    "eternal-cart-ceu-animacoes.glb": build_ceu,
    "eternal-cart-cena-completa.glb": build_completa,
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--saida", default="assets/animacoes",
                    help="pasta onde gravar os GLBs")
    args = ap.parse_args(argv)
    out = Path(args.saida)
    out.mkdir(parents=True, exist_ok=True)
    for filename, builder in BUILDERS.items():
        scene = builder()
        path = write_glb(scene, out / filename)
        print(f"{path}: {len(scene.nodes)} nós, "
              f"{sum(m.triangle_count for m in scene.meshes)} triângulos, "
              f"{len(scene.animations)} animações: "
              + ", ".join(nome for nome, _ in scene.animations))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
