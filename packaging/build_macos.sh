#!/usr/bin/env bash
# Eternal Cart - constroi os dois pacotes de macOS (jogo e servidor).
#
# Uso (num Mac com Apple Silicon, a partir de qualquer pasta):
#   packaging/build_macos.sh
#   packaging/build_macos.sh 2026.12.26.90 dist
#
# Gera exatamente dois arquivos na pasta de saida:
#   1. eternal-cart-<versao>-macos-arm64.zip
#      Jogo em aplicativo macOS (eternal-cart.app, PyInstaller
#      one-folder com --windowed), zipado com ditto. Descompactar e
#      abrir o .app (ou arrastar para Aplicativos), sem instalar
#      Python nem pygame.
#   2. eternal-cart-server-<versao>-macos-arm64.zip
#      Servidor compilado (PyInstaller one-file, console) dentro de
#      uma pasta com a documentacao. Descompactar e executar
#      eternal-cart-server no Terminal.
# Sem .dmg nesta etapa (decisao registrada em RELEASE.md).
#
# Decisoes de empacotamento (detalhes em RELEASE.md):
# - SO Apple Silicon (arm64), sem universal2: o runner do GitHub
#   Actions e macos-15 (ARM64) e o binario gerado e arm64 puro.
#   Mac com Intel NAO roda este pacote. O script recusa rodar fora
#   de arm64 para nunca gerar um zip chamado arm64 com binario de
#   outra arquitetura. Universal2 so entra se um dia for provado
#   com Python/pygame/prismatoid universais de verdade.
# - Assinatura AD-HOC (codesign --sign -), sem notarizacao: nao ha
#   conta paga de desenvolvedor Apple, entao nao existe assinatura
#   Developer ID nem notarizacao. A ad-hoc e o minimo que o macOS
#   exige para executar binario arm64 e sela o conteudo do .app,
#   mas o Gatekeeper pode bloquear a primeira abertura de um app
#   baixado da internet (clique direito > Abrir; veja RELEASE.md).
#   A assinatura e refeita DEPOIS de copiar licencas/documentacao
#   para dentro do .app, e conferida com codesign --verify
#   --deep --strict. O servidor recebe o mesmo tratamento.
# - Zip com ditto -c -k --keepParent (nao zip comum): preserva a
#   estrutura do .app, permissoes, links simbolicos e a assinatura.
# - Voz: o Prism (prismatoid) e tentado pelo workflow em etapa
#   propria e, se estiver importavel no Python de build, vai
#   embutido igual ao Windows/Linux (--collect-all prism/cffi +
#   extensao nativa prism/_native explicita). Se nao estiver (ex.:
#   sem wheel macOS arm64 para a versao), o build continua SEM
#   Prism, com aviso bem visivel no log e nas notas da release --
#   nunca em silencio -- e a voz usa o fallback ja previsto no
#   codigo do jogo para macOS (o comando `say` do sistema). Nao
#   prometemos VoiceOver via Prism no Mac sem teste num Mac real.
# - Cliente --windowed (sem Terminal), igual ao Windows: quem joga
#   com VoiceOver nao fica com um Terminal disputando o foco. O
#   binario interno do .app continua aceitando --smoke quando
#   chamado pelo caminho Contents/MacOS/eternal-cart (e assim que
#   o smoke do CI prova o pacote).
# - Servidor one-file com console, igual ao Windows: ele usa so a
#   biblioteca padrao, entao um executavel unico e o formato mais
#   pratico para copiar e rodar com argumentos no Terminal.
#
# Para compilar, este script precisa de Python 3.12 (arm64) com
# pygame e PyInstaller instalados -- e o que o job build-macos do
# release.yml faz antes de chamar o script. Localmente:
#   python3 -m pip install -r requirements.txt "pyinstaller>=6,<7"
#   python3 -m pip install prismatoid   # opcional, voz principal
# A variavel PYTHON escolhe o interpretador do build (padrao:
# python3).

set -euo pipefail

VERSION="${1:-0.1.0.0}"
OUT_DIR="${2:-dist}"
PYTHON="${PYTHON:-python3}"

# Raiz do projeto = pasta pai da pasta packaging/, nao importa de
# onde o script foi chamado.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

if ! printf '%s' "$VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$'; then
    echo "Erro: versao invalida: '$VERSION'" >&2
    echo "Use quatro numeros, ex.: 2026.12.26.90 (como nos pacotes de Windows)." >&2
    exit 1
fi

# Este pacote e arm64 honesto: so compila em Mac Apple Silicon.
if [ "$(uname -s)" != "Darwin" ]; then
    echo "Erro: build_macos.sh so roda no macOS (sistema atual: $(uname -s))." >&2
    echo "PyInstaller nao e compilador cruzado: o .app so nasce num Mac" >&2
    echo "(no pipeline, o runner macos-15 do GitHub Actions)." >&2
    exit 1
fi
if [ "$(uname -m)" != "arm64" ]; then
    echo "Erro: este pacote e so para Apple Silicon (arm64); esta" >&2
    echo "maquina e $(uname -m). Mac com Intel nao e suportado neste" >&2
    echo "pacote (sem universal2 nao provado; veja RELEASE.md)." >&2
    exit 1
fi

for required in main.py run_server.py kart_acessivel assets CREDITOS_AUDIO.md; do
    if [ ! -e "$required" ]; then
        echo "Erro: '$required' nao encontrado em $ROOT_DIR." >&2
        echo "Rode o script a partir do repositorio completo do Eternal Cart." >&2
        exit 1
    fi
done

if ! "$PYTHON" -c "import pygame" >/dev/null 2>&1; then
    echo "Erro: pygame nao encontrado no Python de build ($PYTHON)." >&2
    echo "Instale com: $PYTHON -m pip install -r requirements.txt" >&2
    exit 1
fi
if ! "$PYTHON" -c "import PyInstaller" >/dev/null 2>&1; then
    echo "Erro: PyInstaller nao encontrado no Python de build ($PYTHON)." >&2
    echo "Instale com: $PYTHON -m pip install \"pyinstaller>=6,<7\"" >&2
    exit 1
fi
for tool in codesign ditto; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Erro: '$tool' nao encontrado (vem com o macOS/Xcode CLT)." >&2
        exit 1
    fi
done

mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

STAGE_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/eternal-cart-macos.XXXXXX")"
trap 'rm -rf "$STAGE_ROOT"' EXIT

echo "Build macOS arm64: $(uname -m), Python $("$PYTHON" -c 'import platform; print(platform.python_version(), platform.machine())')"

# ------------------------------------------------------------ icone
# O PyInstaller pede .icns no macOS; geramos a partir de
# assets/icone.png com as ferramentas do proprio sistema (sips +
# iconutil), sem precisar de Pillow. Se falhar, build sem icone
# proprio, com aviso (nunca em silencio).
ICON_ARGS=()
if [ -f assets/icone.png ] && command -v sips >/dev/null 2>&1 \
        && command -v iconutil >/dev/null 2>&1; then
    ICONSET="$STAGE_ROOT/eternal-cart.iconset"
    mkdir -p "$ICONSET"
    icon_ok=1
    # Tamanhos padrao do iconset que o iconutil aceita.
    for size in 16 32 128 256 512; do
        sips -z "$size" "$size" assets/icone.png \
            --out "$ICONSET/icon_${size}x${size}.png" >/dev/null 2>&1 \
            || icon_ok=0
        double=$((size * 2))
        if [ "$double" -le 1024 ]; then
            sips -z "$double" "$double" assets/icone.png \
                --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null 2>&1 \
                || icon_ok=0
        fi
    done
    if [ "$icon_ok" -eq 1 ] && iconutil -c icns "$ICONSET" \
            -o "$STAGE_ROOT/eternal-cart.icns" 2>/dev/null \
            && [ -f "$STAGE_ROOT/eternal-cart.icns" ]; then
        ICON_ARGS=(--icon "$STAGE_ROOT/eternal-cart.icns")
        echo "Icone .icns gerado de assets/icone.png."
    else
        echo "Aviso: nao foi possivel gerar o .icns; seguindo com o icone padrao." >&2
    fi
else
    echo "Aviso: assets/icone.png, sips ou iconutil ausente; icone padrao." >&2
fi

# ------------------------------------------------- Prism (opcional)
# Mesmo padrao do Windows/Linux: --collect-all prism sozinho NAO
# basta, a extensao cffi fica em prism/_native/ fora do alcance da
# analise do PyInstaller; por isso o --add-binary explicito de cada
# .so/.dylib de la e o --collect-all cffi (cada um so quando
# importavel). Sem prismatoid no Python de build, o pacote sai sem
# Prism, com aviso visivel, e a voz cai para o `say` do macOS.
PRISM_ARGS=()
if "$PYTHON" -c "import prism; assert callable(prism.Context)" \
        >/dev/null 2>&1; then
    PRISM_ARGS+=(--collect-all prism)
    if "$PYTHON" -c "import cffi" >/dev/null 2>&1; then
        PRISM_ARGS+=(--collect-all cffi)
    else
        echo "Aviso: prism importavel mas cffi nao; coletando so o prism." >&2
    fi
    prism_native_dir="$("$PYTHON" -c \
        "import os, prism; print(os.path.join(os.path.dirname(prism.__file__), '_native'))")"
    native_count=0
    if [ -d "$prism_native_dir" ]; then
        for native_ext in "$prism_native_dir"/*.so "$prism_native_dir"/*.dylib; do
            [ -e "$native_ext" ] || continue
            PRISM_ARGS+=(--add-binary "$native_ext:prism/_native")
            echo "Binario nativo do Prism incluido: $(basename "$native_ext")"
            native_count=$((native_count + 1))
        done
    fi
    if [ "$native_count" -eq 0 ]; then
        echo "Aviso: nenhum binario nativo em prism/_native; o Prism" >&2
        echo "embutido pode nao carregar e a voz cai para o fallback." >&2
    fi
    echo "Prism (prismatoid) encontrado: embutindo no .app."
else
    echo "==================================================================" >&2
    echo "AVISO: prismatoid NAO esta no Python de build." >&2
    echo "O pacote de macOS sai SEM Prism: a voz usa o fallback do" >&2
    echo "codigo para macOS (comando 'say' do sistema), sem promessa" >&2
    echo "de VoiceOver via Prism. Para embutir, instale antes:" >&2
    echo "  $PYTHON -m pip install prismatoid" >&2
    echo "==================================================================" >&2
    if [ -n "${GITHUB_ACTIONS:-}" ]; then
        echo "::warning::prismatoid ausente no build de macOS: pacote sem Prism, voz pelo fallback 'say' do sistema."
    fi
fi

# ---------------------------------------------- licencas embutidas
# Mesma copia do build_deb.sh: licencas do Python/pygame/Prism/cffi
# que vao dentro do pacote, na pasta de destino dada.
copy_licenses() {
    local dest="$1"
    mkdir -p "$dest"
    "$PYTHON" - "$dest" <<'PYEOF' || \
        echo "Aviso: nao foi possivel copiar as licencas das bibliotecas." >&2
import glob, os, shutil, sys, sysconfig

dest = sys.argv[1]
sites = {sysconfig.get_paths()["purelib"]}
try:
    import pygame
    sites.add(os.path.dirname(os.path.dirname(os.path.abspath(pygame.__file__))))
except Exception:
    pass
copied = []
for candidate in [os.path.join(sys.base_prefix, "LICENSE.txt"),
                  os.path.join(sys.base_prefix, "LICENSE"),
                  os.path.join(sysconfig.get_paths()["stdlib"], "LICENSE.txt"),
                  os.path.join(sysconfig.get_paths()["stdlib"], "LICENSE")]:
    if os.path.isfile(candidate):
        shutil.copy(candidate, os.path.join(dest, "Python-LICENSE.txt"))
        copied.append("Python")
        break
for package in ["pygame", "prismatoid", "cffi"]:
    patterns = []
    for site in sites:
        patterns += [
            os.path.join(site, package, "LICENSE*"),
            os.path.join(site, package, "COPYING*"),
            os.path.join(site, package, "docs", "LGPL.txt"),
            os.path.join(site, package + "-*.dist-info", "LICENSE*"),
            os.path.join(site, package + "-*.dist-info", "licenses", "*"),
        ]
    found = []
    for pattern in patterns:
        found.extend(p for p in glob.glob(pattern) if os.path.isfile(p))
    for path in sorted(set(found)):
        name = package + "-" + os.path.basename(path)
        shutil.copy(path, os.path.join(dest, name))
        copied.append(name)
    if not found:
        # O wheel do pygame nao traz arquivo de licenca; registra a
        # licenca declarada nos metadados do pacote instalado.
        for site in sites:
            for meta in glob.glob(os.path.join(
                    site, package + "-*.dist-info", "METADATA")):
                declared = ""
                with open(meta, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        if line.startswith("License:"):
                            declared = line.split(":", 1)[1].strip()
                            break
                if declared:
                    note = os.path.join(dest, package + "-LICENSE-note.txt")
                    with open(note, "w", encoding="utf-8") as fh:
                        fh.write(
                            "O pacote %s embutido neste jogo declara a "
                            "seguinte licenca nos metadados da "
                            "distribuicao instalada:\n\n%s\n\n"
                            "Texto completo e codigo-fonte: "
                            "https://www.pygame.org/\n" % (package, declared))
                    copied.append(package + "-LICENSE-note.txt")
                break
print("Licencas copiadas:", ", ".join(copied) if copied else "nenhuma encontrada")
PYEOF
}

# Documentacao que acompanha os pacotes. CREDITOS_AUDIO.md e
# obrigatorio no jogo: ha som CC-BY 3.0 (skid.ogg) cujo credito e
# exigido pela licenca.
DOCS="README.md RELEASE.md PROTOCOLO.md CI.md CREDITOS_AUDIO.md CREDITOS_SONS.md"
copy_docs() {
    local dest="$1"
    mkdir -p "$dest"
    local doc
    for doc in $DOCS; do
        if [ -f "$doc" ]; then
            cp "$doc" "$dest/"
        else
            echo "Aviso: documento $doc nao encontrado; pacote sem ele." >&2
        fi
    done
}

# ------------------------------------------------- jogo (.app)
# One-folder com --windowed: no macOS o PyInstaller gera o
# eternal-cart.app (Contents/MacOS/eternal-cart +
# Contents/Frameworks + Contents/Resources). numpy/yaml/tkinter
# ficam de fora, igual ao Linux: o jogo nao os usa e eles
# inchariam o pacote.
echo "Compilando o jogo com PyInstaller (one-folder, .app)..."
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$PYTHON" -m PyInstaller \
    --noconfirm --clean \
    --onedir --windowed \
    --name eternal-cart \
    --distpath "$STAGE_ROOT/dist" \
    --workpath "$STAGE_ROOT/work-client" \
    --specpath "$STAGE_ROOT" \
    --exclude-module numpy \
    --exclude-module yaml \
    --exclude-module tkinter \
    --add-data "$ROOT_DIR/assets:assets" \
    ${ICON_ARGS[@]+"${ICON_ARGS[@]}"} \
    ${PRISM_ARGS[@]+"${PRISM_ARGS[@]}"} \
    "$ROOT_DIR/main.py"

APP="$STAGE_ROOT/dist/eternal-cart.app"
if [ ! -d "$APP" ] || [ ! -x "$APP/Contents/MacOS/eternal-cart" ]; then
    echo "Erro: PyInstaller nao gerou eternal-cart.app em $STAGE_ROOT/dist." >&2
    ls -la "$STAGE_ROOT/dist" >&2 || true
    exit 1
fi

# Versao visivel no Finder (Obter Informacoes) e licencas/
# documentacao/creditos dentro do .app, em Contents/Resources --
# TUDO antes de assinar, para a assinatura selar o conteudo final.
PLIST="$APP/Contents/Info.plist"
if [ -f "$PLIST" ] && [ -x /usr/libexec/PlistBuddy ]; then
    /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" \
        "$PLIST" 2>/dev/null \
        || /usr/libexec/PlistBuddy -c \
            "Add :CFBundleShortVersionString string $VERSION" "$PLIST" \
        || echo "Aviso: nao foi possivel gravar a versao no Info.plist." >&2
    /usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" \
        "$PLIST" 2>/dev/null \
        || /usr/libexec/PlistBuddy -c \
            "Add :CFBundleVersion string $VERSION" "$PLIST" \
        || true
fi
copy_docs "$APP/Contents/Resources"
copy_licenses "$APP/Contents/Resources/licenses"
if [ ! -f "$APP/Contents/Resources/CREDITOS_AUDIO.md" ]; then
    echo "Erro: CREDITOS_AUDIO.md nao entrou no .app (credito CC-BY obrigatorio)." >&2
    exit 1
fi
if [ -z "$(find "$APP" -path '*assets*' -type f -print -quit)" ]; then
    echo "Erro: nenhum arquivo de assets dentro do .app." >&2
    exit 1
fi

# Assinatura ad-hoc do .app inteiro + verificacao estrita.
echo "Assinando o .app (ad-hoc, sem notarizacao)..."
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
echo "Arquitetura do jogo: $(file "$APP/Contents/MacOS/eternal-cart")"
if command -v lipo >/dev/null 2>&1; then
    echo "lipo: $(lipo -info "$APP/Contents/MacOS/eternal-cart")"
fi

GAME_ZIP="$OUT_DIR/eternal-cart-$VERSION-macos-arm64.zip"
rm -f "$GAME_ZIP"
echo "Gerando o zip do jogo com ditto..."
ditto -c -k --keepParent "$APP" "$GAME_ZIP"
echo "Gerado: $GAME_ZIP"

# --------------------------------------------- servidor (one-file)
echo "Compilando o servidor com PyInstaller (arquivo unico, console)..."
"$PYTHON" -m PyInstaller \
    --noconfirm --clean \
    --onefile --console \
    --name eternal-cart-server \
    --distpath "$STAGE_ROOT/server-dist" \
    --workpath "$STAGE_ROOT/work-server" \
    --specpath "$STAGE_ROOT" \
    ${ICON_ARGS[@]+"${ICON_ARGS[@]}"} \
    "$ROOT_DIR/run_server.py"

SERVER_BIN="$STAGE_ROOT/server-dist/eternal-cart-server"
if [ ! -x "$SERVER_BIN" ]; then
    echo "Erro: PyInstaller nao gerou o servidor em $STAGE_ROOT/server-dist." >&2
    exit 1
fi

# Pasta do servidor no zip: executavel + documentacao + licenca do
# Python embutido (o servidor usa so a biblioteca padrao).
SERVER_STAGE="$STAGE_ROOT/eternal-cart-server-$VERSION-macos-arm64"
mkdir -p "$SERVER_STAGE"
cp "$SERVER_BIN" "$SERVER_STAGE/eternal-cart-server"
chmod 755 "$SERVER_STAGE/eternal-cart-server"
copy_docs "$SERVER_STAGE"
mkdir -p "$SERVER_STAGE/licenses"
if [ -f "$APP/Contents/Resources/licenses/Python-LICENSE.txt" ]; then
    cp "$APP/Contents/Resources/licenses/Python-LICENSE.txt" \
        "$SERVER_STAGE/licenses/"
fi

echo "Assinando o servidor (ad-hoc, sem notarizacao)..."
codesign --force --sign - "$SERVER_STAGE/eternal-cart-server"
codesign --verify --strict --verbose=2 "$SERVER_STAGE/eternal-cart-server"
echo "Arquitetura do servidor: $(file "$SERVER_STAGE/eternal-cart-server")"
if command -v lipo >/dev/null 2>&1; then
    echo "lipo: $(lipo -info "$SERVER_STAGE/eternal-cart-server")"
fi

SERVER_ZIP="$OUT_DIR/eternal-cart-server-$VERSION-macos-arm64.zip"
rm -f "$SERVER_ZIP"
echo "Gerando o zip do servidor com ditto..."
ditto -c -k --keepParent "$SERVER_STAGE" "$SERVER_ZIP"
echo "Gerado: $SERVER_ZIP"

echo
echo "Pacotes de macOS (arm64) da versao $VERSION em: $OUT_DIR"
ls -lh "$GAME_ZIP" "$SERVER_ZIP"
