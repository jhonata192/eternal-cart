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

Ordem importa (correção da avaliação da PR #2): o prebuild_arch pai
gera o arquivo Setup a partir do template. Corrigir o template
DEPOIS do pai, como a primeira versão fazia, pode deixar o Setup já
nascido com _sprite e sem os simd_blitters. Por isso aqui o template
é corrigido ANTES de chamar o pai, e depois do pai o Setup gerado é
conferido: se ainda tiver _sprite ou faltar simd_blitter, a receita
falha alto em vez de gerar APK quebrado em silêncio.

Ambiente relatado funcionando com esta correção: p4a 2026.05.09,
Buildozer 1.5, NDK r28c, CPython 3.14. Python 3.15 fica como teste
separado, não como caminho de release. Build verde não prova nada:
validar instalando o APK e conferindo o logcat sem erro de dlopen.
"""

import os

from pythonforandroid.recipes.pygame import Pygame2Recipe

SIMD_SOURCES = (
    "src_c/simd_blitters_sse2.c",
    "src_c/simd_blitters_avx2.c",
)
TEMPLATE_REL = os.path.join("buildconfig", "Setup.Android.SDL2.in")


def patch_setup_text(text):
    """Corrige o texto do template/Setup. Puro, testável sem p4a.

    Remove qualquer linha do módulo _sprite e garante os dois
    simd_blitters na linha do módulo surface. Levanta ValueError se
    não houver linha surface (template mudou: falhar alto, não gerar
    APK quebrado).
    """
    patched = []
    found_surface = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("_sprite") or " _sprite" in line:
            continue
        if stripped.startswith("surface"):
            found_surface = True
            for source in SIMD_SOURCES:
                if source not in line:
                    line = f"{line.rstrip()} {source}"
        patched.append(line)
    if not found_surface:
        raise ValueError(
            "template do pygame sem linha 'surface': "
            "Setup.Android.SDL2.in mudou, revisar a receita local"
        )
    return "\n".join(patched) + "\n"


def verify_setup_text(text, origin):
    """Confere o Setup gerado; levanta se a correção não pegou."""
    if "_sprite" in text:
        raise RuntimeError(
            f"{origin} ainda contém _sprite após a correção da receita"
        )
    surface_lines = [
        line for line in text.splitlines() if line.strip().startswith("surface")
    ]
    if not surface_lines:
        raise RuntimeError(f"{origin} sem linha 'surface'")
    for source in SIMD_SOURCES:
        if not any(source in line for line in surface_lines):
            raise RuntimeError(
                f"{origin} sem {source} na linha surface: "
                "o APK abriria com dlopen failed"
            )


class Pygame261Recipe(Pygame2Recipe):
    version = "2.6.1"
    url = "https://github.com/pygame/pygame/archive/{version}.tar.gz"
    # Cython fixado numa faixa conhecida: >=3.1 é o que compila o
    # pygame 2.6.1 no CPython 3.14; teto evita surpresa de major nova.
    hostpython_prerequisites = ["setuptools", "cython>=3.1,<4"]

    def prebuild_arch(self, arch):
        build_dir = self.get_build_dir(arch.arch)
        # 1) Corrige o template ANTES do pai gerar o Setup a partir dele.
        self._patch_file(os.path.join(build_dir, TEMPLATE_REL), required=True)
        self._remove_sprite_module(build_dir)
        # 2) Pai gera o Setup já a partir do template corrigido.
        super().prebuild_arch(arch)
        # 3) Confere o que nasceu; se o pai regenerou algo errado,
        # corrige o Setup gerado e confere de novo, ou falha alto.
        for setup in self._generated_setup_files(build_dir):
            with open(setup, encoding="utf-8") as fh:
                text = fh.read()
            try:
                verify_setup_text(text, setup)
            except RuntimeError:
                with open(setup, "w", encoding="utf-8") as fh:
                    fh.write(patch_setup_text(text))
                with open(setup, encoding="utf-8") as fh:
                    verify_setup_text(fh.read(), setup)
        self._remove_sprite_module(build_dir)

    @staticmethod
    def _patch_file(path, required=False):
        if not os.path.exists(path):
            if required:
                raise RuntimeError(
                    f"template esperado não existe: {path} "
                    "(fonte do pygame mudou? revisar a receita local)"
                )
            return
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        patched = patch_setup_text(text)
        verify_setup_text(patched, path)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(patched)

    @staticmethod
    def _generated_setup_files(build_dir):
        found = []
        for root, _dirs, files in os.walk(build_dir):
            for name in files:
                if name == "Setup" or (
                    name.startswith("Setup.") and not name.endswith(".in")
                ):
                    found.append(os.path.join(root, name))
        return sorted(found)

    @staticmethod
    def _remove_sprite_module(build_dir):
        for root, _dirs, files in os.walk(build_dir):
            for name in files:
                if name == "_sprite.pyx":
                    os.remove(os.path.join(root, name))


recipe = Pygame261Recipe()
