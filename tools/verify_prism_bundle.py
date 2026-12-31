#!/usr/bin/env python3
"""Fail a PC build when Prism is absent from the bundled game."""

from __future__ import annotations

import sys
from pathlib import Path


def prism_payload(root: Path) -> tuple[bool, bool]:
    """Return whether the Prism package and native bridge are present."""
    package_files = tuple(
        path for path in root.rglob("*")
        if path.is_file()
        and path.parent.name == "prism"
        and path.name.startswith("__init__.")
    )
    native_files = tuple(
        path for path in root.rglob("*")
        if path.is_file()
        and path.parent.name == "_native"
        and (path.name.startswith("_prism_cffi")
             or path.name == "prism.dll")
        and path.suffix.lower() in (".so", ".pyd", ".dll", ".dylib")
    )
    return bool(package_files), bool(native_files)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Uso: verify_prism_bundle.py PASTA_DO_BUNDLE", file=sys.stderr)
        return 2
    root = Path(args[0])
    if not root.is_dir():
        print(f"Erro: bundle ausente: {root}", file=sys.stderr)
        return 1
    package, native = prism_payload(root)
    if not package or not native:
        missing = []
        if not package:
            missing.append("pacote Python prism")
        if not native:
            missing.append("ponte nativa do Prism")
        print("Erro: Prism incompleto no bundle (faltam "
              + " e ".join(missing) + ").", file=sys.stderr)
        return 1
    print(f"Prism e ponte nativa encontrados em {root}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
