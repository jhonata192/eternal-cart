#!/usr/bin/env python3
"""Monta a árvore que entra no APK, por lista de permissão.

Por que existe (correções 2 e 8 da avaliação da PR #2):

- o python-for-android executa ``main.py`` da raiz da fonte. Com a
  fonte na raiz do repositório, o APK executaria o ``main.py``
  desktop. Aqui a raiz da fonte é uma árvore montada cujo
  ``main.py`` é a entrada Android (``android/main.py``);
- empacotar a raiz inteira levava testes, receitas, documentos,
  prints e ``run_server.py`` para dentro do APK. Aqui só entra o que
  está na lista abaixo; qualquer arquivo fora dela fica fora, e a
  conferência (``--check``/testes) falha se algo proibido aparecer.

Uso:
    python3 android/stage_app.py           # monta android/staging/app
    python3 android/stage_app.py --list    # só lista o que entraria
    python3 android/stage_app.py --check   # lista + valida proibidos

Depois, na pasta android/: buildozer android debug
(o buildozer.spec aponta source.dir para staging/app.)
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tarfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
STAGING_DIR = os.path.join(_HERE, "staging", "app")

# (origem relativa à raiz do repo, destino relativa à raiz do APK)
# Diretórios entram recursivamente, só com extensões permitidas.
ALLOWLIST = [
    ("android/main.py", "main.py"),
    ("android/eternal_android", "eternal_android"),
    ("kart_acessivel", "kart_acessivel"),
    ("assets", "assets"),
]
ALLOWED_EXTS = {
    ".py", ".png", ".jpg", ".jpeg", ".ogg", ".wav", ".mp3",
    ".json", ".txt", ".ttf", ".otf", ".glb", ".obj",
}
# Nunca no APK, mesmo que um dia caiam dentro de uma pasta permitida.
FORBIDDEN_NAMES = {"run_server.py", "buildozer.spec", "stage_app.py"}
FORBIDDEN_PARTS = {"tests", "p4a-recipes", "__pycache__", "prints"}


def iter_staged_files(repo_root=_REPO_ROOT):
    """(origem_abs, destino_rel) de tudo que entraria no APK."""
    staged = []
    for src_rel, dst_rel in ALLOWLIST:
        src = os.path.join(repo_root, src_rel)
        if os.path.isfile(src):
            staged.append((src, dst_rel))
            continue
        if not os.path.isdir(src):
            raise FileNotFoundError(f"origem do APK não existe: {src_rel}")
        for root, dirs, files in os.walk(src):
            dirs[:] = sorted(
                d for d in dirs if d not in FORBIDDEN_PARTS
            )
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() not in ALLOWED_EXTS:
                    continue
                full = os.path.join(root, name)
                rel_inside = os.path.relpath(full, src)
                staged.append((full, os.path.join(dst_rel, rel_inside)))
    return staged


def validate(staged):
    """Falha alto se algo proibido ou a entrada errada entrar."""
    problems = []
    destinations = [dst.replace(os.sep, "/") for _src, dst in staged]
    if "main.py" not in destinations:
        problems.append("main.py (entrada Android) fora da árvore do APK")
    for dst in destinations:
        parts = dst.split("/")
        if parts[-1] in FORBIDDEN_NAMES:
            problems.append(f"arquivo proibido no APK: {dst}")
        if any(part in FORBIDDEN_PARTS for part in parts):
            problems.append(f"pasta proibida no APK: {dst}")
        if dst.endswith(".md"):
            problems.append(f"documento no APK: {dst}")
    # A entrada tem que ser a Android, nunca o main.py desktop da raiz.
    for src, dst in staged:
        if dst.replace(os.sep, "/") == "main.py" and os.path.basename(
            os.path.dirname(src)
        ) != "android":
            problems.append(f"main.py do APK não é o Android: {src}")
    return problems


def stage(repo_root=_REPO_ROOT, staging_dir=STAGING_DIR):
    staged = iter_staged_files(repo_root)
    problems = validate(staged)
    if problems:
        raise SystemExit("árvore do APK inválida:\n- " + "\n- ".join(problems))
    if os.path.isdir(staging_dir):
        shutil.rmtree(staging_dir)
    for src, dst in staged:
        target = os.path.join(staging_dir, dst)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(src, target)
    return staged


def write_private_tar(staging_dir, out_path):
    """private.tar do APK: tar GZIP, obrigatoriamente.

    O extrator Java do p4a (org.renpy.android.AssetExtract) abre
    assets/private.tar com GZIPInputStream + TarInputStream. Tar
    POSIX sem gzip faz o app falar "could not extract private
    data" e fechar antes de o Python rodar (teste de 29/12/2026).
    """
    with tarfile.open(out_path, "w:gz") as tar:
        tar.add(staging_dir, arcname=".")
    verify_private_tar(out_path)
    return out_path


def verify_private_tar(path):
    """Falha alto se private.tar não for gzip tar válido/completo."""
    with open(path, "rb") as handle:
        magic = handle.read(2)
    if magic != b"\x1f\x8b":
        raise ValueError(
            "private.tar não é gzip: AssetExtract usa GZIPInputStream "
            "e o app fecha com 'could not extract private data'"
        )
    with tarfile.open(path, "r:gz") as tar:
        names = {name.lstrip("./") for name in tar.getnames()}
    for required in ("main.py", "eternal_android/entry.py",
                     "eternal_android/error_log.py"):
        if required not in names:
            raise ValueError(f"private.tar sem {required}")
    if not any(name.startswith("kart_acessivel/") for name in names):
        raise ValueError("private.tar sem kart_acessivel/")
    if not any(name.startswith("assets/") for name in names):
        raise ValueError("private.tar sem assets/")
    return sorted(names)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="stage_app")
    parser.add_argument("--list", action="store_true", help="só lista")
    parser.add_argument("--check", action="store_true", help="lista e valida")
    parser.add_argument("--private-tar", metavar="PATH",
                        help="monta a árvore e grava private.tar gzip")
    args = parser.parse_args(argv)
    staged = iter_staged_files()
    if args.list or args.check:
        for _src, dst in staged:
            print(dst.replace(os.sep, "/"))
        print(f"{len(staged)} arquivos entrariam no APK")
    if args.check:
        problems = validate(staged)
        if problems:
            print("INVÁLIDO:\n- " + "\n- ".join(problems), file=sys.stderr)
            return 1
        print("árvore do APK válida: sem testes/receitas/docs/run_server.py")
        return 0
    if args.list:
        return 0
    staged = stage()
    print(f"{len(staged)} arquivos montados em {STAGING_DIR}")
    if args.private_tar:
        write_private_tar(STAGING_DIR, args.private_tar)
        print(f"private.tar gzip válido em {args.private_tar}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
