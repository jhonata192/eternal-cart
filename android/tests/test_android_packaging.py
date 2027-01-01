"""Receita p4a, árvore do APK e spec: correções 1, 2 e 8 da PR #2."""

import configparser
import subprocess
import importlib.util
import os
import sys
import tarfile
import tempfile
import types
import unittest

_ANDROID_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REPO_ROOT = os.path.dirname(_ANDROID_DIR)
sys.path.insert(0, _ANDROID_DIR)

import stage_app  # noqa: E402


def load_recipe(parent_prebuild):
    """Carrega a receita com um pai falso que registra o template.

    O pai falso imita o prebuild real: gera o Setup a partir do
    template que existir NA HORA em que ele é chamado. Se a receita
    corrigir depois do pai (erro da primeira versão), o Setup nasce
    com _sprite e sem simd_blitters e o teste pega.
    """
    fake_pygame = types.ModuleType("pythonforandroid.recipes.pygame")

    class FakeParent:
        def get_build_dir(self, arch):
            return self._build_dir

        def prebuild_arch(self, arch):
            parent_prebuild(self._build_dir)

    fake_pygame.Pygame2Recipe = FakeParent
    fake_pkg = types.ModuleType("pythonforandroid")
    fake_recipes = types.ModuleType("pythonforandroid.recipes")
    saved = {
        name: sys.modules.get(name)
        for name in (
            "pythonforandroid",
            "pythonforandroid.recipes",
            "pythonforandroid.recipes.pygame",
        )
    }
    sys.modules["pythonforandroid"] = fake_pkg
    sys.modules["pythonforandroid.recipes"] = fake_recipes
    sys.modules["pythonforandroid.recipes.pygame"] = fake_pygame
    try:
        path = os.path.join(_ANDROID_DIR, "p4a-recipes", "pygame", "__init__.py")
        spec = importlib.util.spec_from_file_location("pygame_recipe", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for name, value in saved.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


TEMPLATE = """\
surface src_c/surface.c
_sprite src_c/_sprite.c
image src_c/image.c
"""


class RecipeTest(unittest.TestCase):
    def test_patch_setup_text(self):
        module = load_recipe(lambda build_dir: None)
        patched = module.patch_setup_text(TEMPLATE)
        self.assertNotIn("_sprite", patched)
        self.assertIn("simd_blitters_sse2.c", patched)
        self.assertIn("simd_blitters_avx2.c", patched)
        # Idempotente: corrigir de novo não duplica fontes.
        self.assertEqual(module.patch_setup_text(patched), patched)
        with self.assertRaises(ValueError):
            module.patch_setup_text("image src_c/image.c\n")

    def test_template_patched_before_parent_generates_setup(self):
        seen = {}

        def parent_prebuild(build_dir):
            template = os.path.join(
                build_dir, "buildconfig", "Setup.Android.SDL2.in"
            )
            with open(template, encoding="utf-8") as fh:
                seen["template_at_parent"] = fh.read()
            # Pai gera o Setup a partir do template do momento.
            setup = os.path.join(build_dir, "Setup")
            with open(setup, "w", encoding="utf-8") as fh:
                fh.write(seen["template_at_parent"])

        module = load_recipe(parent_prebuild)
        with tempfile.TemporaryDirectory() as build_dir:
            os.makedirs(os.path.join(build_dir, "buildconfig"))
            os.makedirs(os.path.join(build_dir, "src_c"))
            with open(
                os.path.join(build_dir, "buildconfig", "Setup.Android.SDL2.in"),
                "w",
                encoding="utf-8",
            ) as fh:
                fh.write(TEMPLATE)
            sprite = os.path.join(build_dir, "src_c", "_sprite.pyx")
            with open(sprite, "w", encoding="utf-8") as fh:
                fh.write("# sprite\n")
            recipe = module.Pygame261Recipe()
            recipe._build_dir = build_dir
            recipe.prebuild_arch(types.SimpleNamespace(arch="arm64-v8a"))
            # Na hora do pai, o template já estava corrigido.
            self.assertNotIn("_sprite", seen["template_at_parent"])
            self.assertIn("simd_blitters_sse2.c", seen["template_at_parent"])
            with open(os.path.join(build_dir, "Setup"), encoding="utf-8") as fh:
                module.verify_setup_text(fh.read(), "Setup")
            self.assertFalse(os.path.exists(sprite))

    def test_missing_template_fails_loud(self):
        module = load_recipe(lambda build_dir: None)
        with tempfile.TemporaryDirectory() as build_dir:
            recipe = module.Pygame261Recipe()
            recipe._build_dir = build_dir
            with self.assertRaises(RuntimeError):
                recipe.prebuild_arch(types.SimpleNamespace(arch="arm64-v8a"))


class PackagingTest(unittest.TestCase):
    def test_staged_tree_excludes_forbidden(self):
        # Sem a árvore do repo (CI parcial), este teste exige o repo.
        if not os.path.isdir(os.path.join(_REPO_ROOT, "kart_acessivel")):
            self.fail("kart_acessivel/ ausente: árvore do APK não conferível")
        staged = stage_app.iter_staged_files(_REPO_ROOT)
        problems = stage_app.validate(staged)
        self.assertEqual(problems, [])
        destinations = [dst.replace(os.sep, "/") for _s, dst in staged]
        self.assertIn("main.py", destinations)
        self.assertTrue(
            any(d.startswith("eternal_android/") for d in destinations)
        )
        self.assertTrue(any(d.startswith("kart_acessivel/") for d in destinations))
        for forbidden in ("run_server.py", "tests/", "p4a-recipes/", ".md"):
            self.assertFalse(
                any(forbidden in d for d in destinations),
                f"{forbidden} entrou na árvore do APK",
            )

    def test_private_tar_is_gzip_tar(self):
        # AssetExtract.java abre private.tar com GZIPInputStream:
        # tar puro = "could not extract private data" no aparelho.
        with tempfile.TemporaryDirectory() as folder:
            staging = os.path.join(folder, "app")
            stage_app.stage(_REPO_ROOT, staging)
            out = os.path.join(folder, "private.tar")
            stage_app.write_private_tar(staging, out)
            with open(out, "rb") as handle:
                self.assertEqual(handle.read(2), b"\x1f\x8b")
            names = stage_app.verify_private_tar(out)
            self.assertIn("main.py", names)
            self.assertTrue(
                any(n.startswith("eternal_android/") for n in names)
            )
            self.assertTrue(
                any(n.startswith("kart_acessivel/") for n in names)
            )
            self.assertTrue(any(n.startswith("assets/") for n in names))
            # Tar sem gzip tem que falhar na verificação.
            plain = os.path.join(folder, "plain.tar")
            with tarfile.open(plain, "w") as tar:
                tar.add(staging, arcname=".")
            with self.assertRaises(ValueError):
                stage_app.verify_private_tar(plain)

    def test_spec_entry_versions_and_api(self):
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read(os.path.join(_ANDROID_DIR, "buildozer.spec"), encoding="utf-8")
        app = parser["app"]
        # Correção 2: entrypoint é classe Java; a chave não pode
        # apontar para módulo Python.
        self.assertNotIn("android.entrypoint", app)
        self.assertEqual(app["source.dir"], "staging/app")
        requirements = app["requirements"]
        for pinned in (
            "python3==3.14.2",
            "prismatoid @ https://files.pythonhosted.org/",
            "plyer==2.1.0",
            "pygame",
        ):
            self.assertIn(pinned, requirements)
        self.assertEqual(app["android.minapi"], "26")
        self.assertEqual(app["android.api"], "34")
        self.assertEqual(app["android.archs"], "arm64-v8a")
        self.assertEqual(app["orientation"], "landscape")
        # SDK Android oficial do Prism + ponte Java do TTS.
        self.assertEqual(app["android.add_aars"], "libs/prism-release.aar")
        self.assertEqual(app["android.add_src"], "java")
        self.assertTrue(os.path.isfile(os.path.join(
            _ANDROID_DIR, "prepare_prism.py")))
        checked = subprocess.run(
            [sys.executable, os.path.join(_ANDROID_DIR, "prepare_prism.py"),
             "--check"], capture_output=True, text=True, check=False)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertIn("SHA-256/arquitetura conferidos", checked.stdout)
        self.assertTrue(os.path.isfile(os.path.join(
            _ANDROID_DIR, "java", "org", "eternalcart",
            "TtsBridge.java")))


if __name__ == "__main__":
    unittest.main()
