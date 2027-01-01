#!/usr/bin/env python3
"""Prepara artefatos oficiais e fixados do Prism para Android.

Baixa apenas a release 0.18.4, confere os SHA-256 publicados pelo GitHub
Release/PyPI e extrai o AAR de release. Os binários não são versionados;
este script recria os mesmos arquivos antes do build.

© 2026 Juan Mathews Rebello Santos - O Hacker Cego. Todos os direitos reservados.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import urllib.request
import zipfile

ANDROID_DIR = os.path.dirname(os.path.abspath(__file__))
AAR_URL = "https://github.com/ethindp/prism/releases/download/v0.18.4/prism-android.zip"
AAR_SHA256 = "0a11651e0960b93502034b49496b9eca26525fee1647d4993c550db1b0dfadb6"
AAR_CONTENT_SHA256 = "a924e77ed4fcf014aa172aaca6a5f01483b98b4fab3be8a11b08517db87ceb5c"
WHEEL_URL = (
    "https://files.pythonhosted.org/packages/85/3b/"
    "c1d90a604788a505a85f611b4079fb987887d7c457a676d30eed63b9477e/"
    "prismatoid-0.18.4-cp314-cp314-android_26_arm64_v8a.whl"
)
WHEEL_SHA256 = "3a5010a837214e7f519f1583c219c5db0e71da42737c0819a2bcbe2aec88b96c"
WHEEL_NAME = "prismatoid-0.18.4-cp314-cp314-android_26_arm64_v8a.whl"


def _download(url: str, expected: str, destination: str) -> None:
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, open(destination, "wb") as out:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
            out.write(block)
    actual = digest.hexdigest()
    if actual != expected:
        os.unlink(destination)
        raise ValueError(f"SHA-256 inválido para {os.path.basename(destination)}: {actual}")


def _require_arm64_elf(data: bytes, label: str) -> None:
    if len(data) < 20 or data[:4] != b"\x7fELF" or data[5] != 1:
        raise ValueError(f"{label}: ELF inválido ou endian inesperado")
    machine = int.from_bytes(data[18:20], "little")
    if machine != 183:
        raise ValueError(f"{label}: ELF machine {machine}; esperado AArch64 (183)")


def prepare(android_dir: str = ANDROID_DIR) -> tuple[str, str]:
    libs = os.path.join(android_dir, "libs")
    os.makedirs(libs, exist_ok=True)
    aar_path = os.path.join(libs, "prism-release.aar")
    wheel_path = os.path.join(libs, WHEEL_NAME)
    with tempfile.TemporaryDirectory(prefix="eternal-prism-") as temp:
        archive = os.path.join(temp, "prism-android.zip")
        _download(AAR_URL, AAR_SHA256, archive)
        with zipfile.ZipFile(archive) as prism_zip:
            member = "release/prism-release.aar"
            if member not in prism_zip.namelist():
                raise ValueError("release oficial sem release/prism-release.aar")
            data = prism_zip.read(member)
        if hashlib.sha256(data).hexdigest() != AAR_CONTENT_SHA256:
            raise ValueError("SHA-256 inválido para o AAR Prism extraído")
        temporary_aar = aar_path + ".tmp"
        with open(temporary_aar, "wb") as out:
            out.write(data)
        os.replace(temporary_aar, aar_path)
        _download(WHEEL_URL, WHEEL_SHA256, wheel_path)
    return aar_path, wheel_path


def validate(android_dir: str = ANDROID_DIR) -> tuple[str, str]:
    aar_path = os.path.join(android_dir, "libs", "prism-release.aar")
    wheel_path = os.path.join(android_dir, "libs", WHEEL_NAME)
    for path, digest in ((aar_path, AAR_CONTENT_SHA256),
                         (wheel_path, WHEEL_SHA256)):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"artefato Prism ausente: {path}")
        if digest:
            actual = hashlib.sha256(open(path, "rb").read()).hexdigest()
            if actual != digest:
                raise ValueError(f"SHA-256 inválido para {path}: {actual}")
    if not zipfile.is_zipfile(aar_path):
        raise ValueError("AAR Prism inválido")
    with zipfile.ZipFile(aar_path) as aar:
        names = set(aar.namelist())
        if "AndroidManifest.xml" not in names or "classes.jar" not in names:
            raise ValueError("AAR Prism sem manifesto ou classes Java")
        native = [n for n in names if n.startswith("jni/arm64-v8a/") and n.endswith(".so")]
        if not native:
            raise ValueError("AAR Prism sem bibliotecas arm64-v8a")
        for name in native:
            _require_arm64_elf(aar.read(name), name)
    with zipfile.ZipFile(wheel_path) as wheel:
        native = [n for n in wheel.namelist() if n.endswith(".so")]
        if not native:
            raise ValueError("wheel Prism arm64 sem bibliotecas nativas")
        if any("x86_64" in n for n in native):
            raise ValueError("wheel Prism contém biblioteca x86_64")
        for name in native:
            _require_arm64_elf(wheel.read(name), name)
    return aar_path, wheel_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="valida sem baixar")
    args = parser.parse_args(argv)
    paths = validate() if args.check else prepare()
    for path in paths:
        print(path)
    print("Prism Android 0.18.4: SHA-256/arquitetura conferidos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
