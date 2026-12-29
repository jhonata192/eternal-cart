"""Receita local do pygame para o python-for-android (p4a).

Por que ela existe: a receita padrão do p4a fixava pygame 2.1.0, cujo
C pré-gerado inclui longintrepr.h, header removido dos headers
públicos do CPython desde o 3.12. Resultado: não compila no Python
3.14. Esta receita local sobrescreve a padrão:

- pygame 2.6.1 a partir do arquivo-fonte do GitHub (sem C pré-gerado,
  o Cython gera o C contra os headers do CPython alvo);
- Cython >= 3.1 no hostpython;
- remove _sprite.pyx e a linha dele do template Android, porque ele
  falha no Cython 3.1+ e pygame.sprite não importa _sprite;
- recoloca src_c/simd_blitters_sse2.c e src_c/simd_blitters_avx2.c na
  linha do módulo surface do template Android. Sem isso o build
  passa, mas o app falha ao abrir no aparelho (dlopen failed /
  símbolo faltando em surface.so).

Ambiente relatado funcionando com esta correção: p4a 2026.05.09,
Buildozer 1.5, NDK r28c, CPython 3.14. Python 3.15 fica como teste
separado, não como caminho de release. Build verde não prova nada:
validar instalando o APK e conferindo o logcat sem erro de dlopen.
"""

import os

from pythonforandroid.recipes.pygame import Pygame2Recipe


class Pygame261Recipe(Pygame2Recipe):
    version = "2.6.1"
    url = "https://github.com/pygame/pygame/archive/{version}.tar.gz"
    hostpython_prerequisites = ["setuptools", "cython>=3.1"]

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        build_dir = self.get_build_dir(arch.arch)
        self._remove_sprite_module(build_dir)
        self._patch_android_template(build_dir)

    @staticmethod
    def _remove_sprite_module(build_dir):
        for root, _dirs, files in os.walk(build_dir):
            for name in files:
                if name == "_sprite.pyx":
                    os.remove(os.path.join(root, name))

    @staticmethod
    def _patch_android_template(build_dir):
        template = os.path.join(
            build_dir, "buildconfig", "Setup.Android.SDL2.in"
        )
        if not os.path.exists(template):
            return
        with open(template, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        patched = []
        for line in lines:
            if "_sprite" in line:
                continue
            if line.strip().startswith("surface"):
                for source in (
                    "src_c/simd_blitters_sse2.c",
                    "src_c/simd_blitters_avx2.c",
                ):
                    if source not in line:
                        line = f"{line.rstrip()} {source}"
            patched.append(line)
        with open(template, "w", encoding="utf-8") as fh:
            fh.write("\n".join(patched) + "\n")


recipe = Pygame261Recipe()
