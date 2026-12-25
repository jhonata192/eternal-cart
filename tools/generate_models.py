#!/usr/bin/env python3
"""Gera os arquivos 3D do Eternal Cart em ``assets/models/``.

Há duas fontes de modelos procedurais no projeto, e este script exporta
as duas (nenhum asset de terceiros; tudo é gerado por código e pode ser
redistribuído junto com o jogo):

* ``render3d.py`` — os modelos leves que o motor 3D por software
  desenha na corrida. Exportados em OBJ + MTL direto em
  ``assets/models/`` (``kart.obj``, ``farol.obj``...), convenção do
  renderizador: frente para ``+Z``.
* ``models3d.py`` — os modelos detalhados do designer 3D (kart com
  padrão/capacete/número por piloto, rodas móveis, itens, arquibancada,
  montanha...). Exportados em OBJ com cor de vértice em
  ``assets/models/detalhado/``, junto com ``manifest.json`` (peças,
  pivôs, triângulos, dimensões e bounding box de cada modelo).
  Convenção: metros, ``+X`` direita, ``+Y`` cima, frente para ``-Z``
  (ver MODELOS_3D.md).

O jogo NÃO depende destes arquivos: as fontes oficiais são os dois
módulos de código, que geram as malhas em memória. Os OBJ são um
subproduto para abrir num editor/visualizador 3D, conferir as malhas
ou usar numa futura versão com GPU. Rode de novo se algum modelo mudar,
igual ao ``tools/generate_assets.py`` dos PNGs. Não precisa de pygame
nem de tela; roda no Windows e no Linux.

Uso (na raiz do projeto)::

    python tools/generate_models.py                 # tudo, LOD 0
    python tools/generate_models.py --lod 1         # detalhado médio
    python tools/generate_models.py --source render3d
    python tools/generate_models.py --source models3d --only kart-azul,farol
    python tools/generate_models.py --output PASTA
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from kart_acessivel import models3d, render3d  # noqa: E402

OBJ_HEADER = """\
# Eternal Cart - modelo 3D detalhado gerado por codigo
# (kart_acessivel/models3d.py). Arte original do projeto, sem assets
# de terceiros; redistribuivel junto com o jogo. Unidade: metro.
# Eixos: +X direita, +Y cima, -Z frente. Cor por face via materiais
# MTL (arquivo .mtl ao lado); um objeto "o" por peca, em repouso.
"""


def generate(output_dir):
    """Grava os modelos do render3d em ``output_dir``; retorna a lista.

    Mantém o comportamento original deste script (OBJ + MTL planos na
    pasta de saída), para nada que já consuma esses arquivos quebrar.
    """
    os.makedirs(output_dir, exist_ok=True)
    generated = []
    for name, builder in sorted(render3d.MODEL_BUILDERS.items()):
        mesh = builder()
        obj_path = os.path.join(output_dir, name + ".obj")
        render3d.write_obj(mesh, obj_path, name=name)
        generated.append((name, len(mesh.vertices), mesh.polygon_count,
                          os.path.getsize(obj_path)))
    return generated


def detailed_models(lod):
    """Todos os modelos detalhados exportáveis, na ordem do catálogo."""
    models = [models3d.build_kart(index, lod=lod)
              for index in range(len(models3d.KART_COLORS))]
    models.append(models3d.build_item_box(lod=lod))
    models.extend(models3d.build_item(item, lod=lod)
                  for item in models3d.ITEM_NAMES)
    models.append(models3d.build_oil_puddle(lod=lod))
    for name in ("tree", "pine", "palm", "bush", "rock", "lighthouse",
                 "mountain", "grandstand", "cone", "tire-stack",
                 "barrier", "start-gantry", "lamp-post", "flag-pole"):
        models.append(models3d.build_model(name, lod=lod))
    for kind in ("curve_right", "curve_left", "straight"):
        models.append(models3d.build_sign(lod=lod, kind=kind))
    return models


def generate_detailed(output_dir, lod=0, only=None):
    """Grava os modelos do models3d + ``manifest.json``; retorna a lista."""
    os.makedirs(output_dir, exist_ok=True)
    manifest = {
        "generator": "tools/generate_models.py",
        "source": "kart_acessivel/models3d.py (modelos procedurais "
                  "detalhados, sem assets de terceiros)",
        "units": "metros",
        "axes": "+X direita, +Y cima, -Z frente",
        "lod": lod,
        "models": [],
    }
    generated = []
    for model in detailed_models(lod):
        if only and model.name not in only:
            continue
        filename = model.name + ".obj"
        path = os.path.join(output_dir, filename)
        obj_text, mtl_text = model.to_obj(
            mtl_filename=model.name + ".mtl")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(OBJ_HEADER)
            handle.write(f"# Modelo: {model.name} - "
                         f"{model.description}\n")
            handle.write(obj_text)
        mtl_path = os.path.join(output_dir, model.name + ".mtl")
        with open(mtl_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# Eternal Cart - materiais gerados por codigo\n")
            handle.write(mtl_text)
        low, high = model.bounding_box()
        manifest["models"].append({
            "name": model.name,
            "file": filename,
            "description": model.description,
            "parts": sorted(model.parts),
            "pivots": {key: [round(v, 4) for v in value]
                       for key, value in model.pivots.items()},
            "triangles": model.triangle_count,
            "dimensions_m": [round(v, 3) for v in model.dimensions()],
            "bounding_box_m": [[round(v, 3) for v in low],
                               [round(v, 3) for v in high]],
        })
        generated.append((model.name, model.triangle_count,
                          os.path.getsize(path)))
    manifest_path = os.path.join(output_dir, "manifest.json")
    if only and os.path.isfile(manifest_path):
        # Exportação parcial não apaga o manifesto inteiro: mescla as
        # entradas regeradas nas que já estavam lá.
        try:
            with open(manifest_path, encoding="utf-8") as handle:
                previous = json.load(handle)
            replaced = {entry["name"] for entry in manifest["models"]}
            kept = [entry for entry in previous.get("models", [])
                    if entry.get("name") not in replaced]
            manifest["models"] = kept + manifest["models"]
            manifest["models"].sort(key=lambda entry: entry["name"])
        except (OSError, ValueError):
            pass
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return generated


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Gera os modelos 3D OBJ do Eternal Cart "
                    "(render3d leve + models3d detalhado).")
    parser.add_argument(
        "--output", default=os.path.join(ROOT, "assets", "models"),
        help="pasta de saída (padrão: assets/models)")
    parser.add_argument(
        "--source", choices=("all", "render3d", "models3d"),
        default="all",
        help="qual fonte exportar (padrão: as duas)")
    parser.add_argument(
        "--lod", type=int, default=0, choices=(0, 1, 2),
        help="LOD dos modelos detalhados: 0 total, 1 médio, 2 leve")
    parser.add_argument(
        "--only", default="",
        help="só estes modelos detalhados, separados por vírgula "
             "(ex.: kart-azul,farol)")
    args = parser.parse_args(argv)

    if args.source in ("all", "render3d"):
        generated = generate(args.output)
        for name, vertices, polygons, size in generated:
            print("%-18s %5d vertices %5d poligonos %7d bytes"
                  % (name + ".obj", vertices, polygons, size))
        print("%d modelos do render3d gerados em %s"
              % (len(generated), args.output))

    if args.source in ("all", "models3d"):
        only = {name.strip() for name in args.only.split(",")
                if name.strip()} or None
        detailed_dir = os.path.join(args.output, "detalhado")
        generated = generate_detailed(detailed_dir, lod=args.lod,
                                      only=only)
        for name, triangles, size in generated:
            print("%-22s %6d triangulos %7d bytes"
                  % (name + ".obj", triangles, size))
        print("%d modelos detalhados (LOD %d) gerados em %s, "
              "com manifest.json"
              % (len(generated), args.lod, detailed_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
