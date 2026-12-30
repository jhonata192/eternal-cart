#!/usr/bin/env bash
# Eternal Cart - constroi os dois pacotes .deb (jogo e servidor).
#
# Uso:
#   packaging/build_deb.sh [VERSAO_DEBIAN] [PASTA_DE_SAIDA] [PASTA_DO_BUNDLE]
#
# Exemplos:
#   packaging/build_deb.sh                              # versao local de teste
#   packaging/build_deb.sh 2026.12.24.42+abc1234 dist   # como no GitHub Actions
#   packaging/build_deb.sh 2026.12.24.42+abc1234 dist /tmp/bundle/eternal-cart
#
# A versao segue o formato do Debian (comeca com digito; letras, digitos
# e os sinais . + - ~ sao aceitos). No pipeline de release ela e derivada
# do commit: AAAA.MM.DD.<numero-do-run>+<sha-curto>. Veja RELEASE.md.
#
# Decisoes de empacotamento (documentadas em RELEASE.md):
# - JOGO AUTOSSUFICIENTE (correcao de 24/12/2026): o .deb do jogo NAO
#   depende mais de python3 nem de python3-pygame da distribuicao.
#   Motivo: `dpkg -i` nao resolve dependencias (a instalacao quebrava
#   com "eternal-cart depende de python3-pygame, nao instalado") e nem
#   toda distribuicao tem python3-pygame >= 2.5.2. Em vez disso, o
#   jogo e compilado com PyInstaller (one-folder, igual ao Windows):
#   Python, pygame e o SDL vao embutidos em /usr/lib/eternal-cart/ e
#   /usr/bin/eternal-cart e so um atalho para o executavel de la.
#   Instala com `sudo apt install ./arquivo.deb` (o apt resolve as
#   dependencias de voz abaixo; `dpkg -i` sozinho nao resolve).
# - Como o bundle e binario compilado, o .deb do jogo e da arquitetura
#   da maquina de build (amd64 no GitHub Actions e no PC do jogador):
#   eternal-cart_<versao>_amd64.deb, Architecture: amd64. O nome do
#   pacote e o versionamento nao mudam; so o sufixo de arquitetura,
#   que antes era _all porque era so codigo Python.
# - Depends do jogo = minimo honesto, calculado do bundle com readelf:
#   libc6 (versao minima = maior simbolo GLIBC_ que o bundle usa; no
#   Actions o build roda em ubuntu-22.04, entao o piso fica em
#   glibc 2.35, compativel com Ubuntu 22.04+ e Debian 12+) e libxcb1
#   (a libX11 embutida precisa dela; existe em qualquer desktop
#   X11/Wayland). SDL, ALSA/PulseAudio, Python e pygame vao dentro do
#   pacote. speech-dispatcher e espeak-ng sao Depends (nao Recommends):
#   sao a voz do jogo (spd-say/espeak-ng do sistema) e, para o jogador
#   cego, voz nao e opcional. Como Recommends, eles nao eram
#   instalados por `dpkg -i` (nem com --no-install-recommends) e o
#   jogo abria mudo: so o titulo da janela era ouvido pelo leitor de
#   tela (bug de 24/12/2026). Como Depends, `apt install
#   ./arquivo.deb` resolve e instala os dois; `dpkg -i` sozinho lista
#   o que falta, como com qualquer dependencia. Se o prismatoid
#   (Prism) estiver no Python de build, ele tambem vai embutido no
#   bundle e e a voz PRINCIPAL tambem no Linux (26/12/2026): Orca
#   ou, sem Orca, Speech Dispatcher. O fallback spd-say -w /
#   espeak-ng direto (ambos garantidos pelos Depends) so assume se
#   o Prism estiver indisponivel, falhar ou o silencio for
#   detectado (backend mudo, is_supported_at_runtime falso, volume
#   zero do motor, motor com supports_is_speaking que nunca entra
#   em fala) -- foi o silencio sem deteccao que causou a segunda
#   ocorrencia do jogo mudo no Ubuntu/Orca (24/12/2026).
#   Diagnostico: eternal-cart --diagnostico-voz (teste 1 Prism,
#   2 spd-say, 3 espeak-ng, 4 pyttsx3) e ~/.kart_acessivel/voz.log.
# - SERVIDOR continua como antes, de proposito: ele usa so a
#   biblioteca padrao, entao o .deb dele segue Architecture: all com
#   Depends: python3 (>= 3.10) - roda em qualquer arquitetura/VPS e
#   python3 existe em toda distribuicao. Embutir um Python nele so
#   aumentaria o pacote e prenderia o servidor a amd64 sem ganho.
# - Jogo e servidor ficam em pastas separadas
#   (/usr/lib/eternal-cart e /usr/share/eternal-cart-server) para os
#   dois .deb poderem ser instalados juntos, sem um sobrescrever
#   arquivos do outro. Cada um tem seu comando em /usr/bin.
#
# Para compilar o bundle, este script precisa de Python 3.11/3.12 com
# pygame e PyInstaller instalados (e o que o job build-linux do
# release.yml faz). Quem ja tem um bundle pronto pode passar a pasta
# dele como terceiro argumento (ou na variavel
# ETERNAL_CART_BUNDLE_DIR) e o script so empacota. A variavel PYTHON
# escolhe o interpretador do build (padrao: python3).

set -euo pipefail

VERSION="${1:-0.1.0+local}"
OUT_DIR="${2:-dist}"
BUNDLE_DIR="${3:-${ETERNAL_CART_BUNDLE_DIR:-}}"
PYTHON="${PYTHON:-python3}"

# Raiz do projeto = pasta pai da pasta packaging/, nao importa de onde
# o script foi chamado.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

if ! printf '%s' "$VERSION" | grep -Eq '^[0-9][A-Za-z0-9.+~-]*$'; then
    echo "Erro: versao invalida para pacote Debian: '$VERSION'" >&2
    echo "Use algo como 2026.12.24.42+abc1234 (comeca com digito)." >&2
    exit 1
fi

if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "Erro: dpkg-deb nao encontrado." >&2
    echo "No Debian/Ubuntu: sudo apt install dpkg" >&2
    exit 1
fi

for required in main.py run_server.py kart_acessivel; do
    if [ ! -e "$required" ]; then
        echo "Erro: '$required' nao encontrado em $ROOT_DIR." >&2
        echo "Rode o script a partir do repositorio completo do Eternal Cart." >&2
        exit 1
    fi
done

# Arquitetura do .deb do jogo = arquitetura do bundle compilado.
if command -v dpkg >/dev/null 2>&1; then
    ARCH="$(dpkg --print-architecture)"
else
    case "$(uname -m)" in
        x86_64) ARCH="amd64" ;;
        aarch64) ARCH="arm64" ;;
        *) ARCH="$(uname -m)" ;;
    esac
fi

mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

# ------------------------------------------------- bundle do jogo
# Compila o cliente com PyInstaller (one-folder, com console: no Linux
# --help/--smoke imprimem no terminal e o atalho do menu usa
# Terminal=false, entao nao abre console para quem clica no icone).
# numpy/yaml/tkinter ficam de fora: o jogo nao os usa (o pygame so os
# puxaria como opcionais) e eles inchariam o pacote em ~20 MB.
build_bundle() {
    local dest="$1"
    if ! "$PYTHON" -c "import pygame" >/dev/null 2>&1; then
        echo "Erro: pygame nao encontrado no Python de build ($PYTHON)." >&2
        echo "Instale com: $PYTHON -m pip install -r requirements.txt" >&2
        exit 1
    fi
    if ! "$PYTHON" -c "import PyInstaller" >/dev/null 2>&1; then
        echo "Erro: PyInstaller nao encontrado no Python de build ($PYTHON)." >&2
        echo "Instale com: $PYTHON -m pip install \"pyinstaller>=6,<7\"" >&2
        echo "Ou passe um bundle ja compilado como terceiro argumento." >&2
        exit 1
    fi
    if ! "$PYTHON" -c "import prism; assert callable(prism.Context)" \
            >/dev/null 2>&1; then
        echo "Erro: Prism (prismatoid) nao encontrado no Python de build ($PYTHON)." >&2
        echo "Instale com: $PYTHON -m pip install prismatoid" >&2
        exit 1
    fi
    local args=(
        -m PyInstaller
        --noconfirm --clean
        --onedir --console
        --name eternal-cart
        --distpath "$STAGE_ROOT/bundle-dist"
        --workpath "$STAGE_ROOT/bundle-work"
        --specpath "$STAGE_ROOT"
        --exclude-module numpy
        --exclude-module yaml
        --exclude-module tkinter
    )
    if [ -d "$ROOT_DIR/assets" ]; then
        # Caminho absoluto: o --add-data relativo e resolvido a partir
        # da pasta do .spec, nao da pasta atual.
        args+=(--add-data "$ROOT_DIR/assets:assets")
    fi
    # Prism (prismatoid) embutido, se estiver no Python de build: e o
    # caminho leitor-do-jogador (Orca) -> speech-dispatcher. O wheel
    # manylinux traz as bibliotecas nativas (prismatoid.libs) e so
    # pede libstdc++/glibc do sistema (o mapa de sonames abaixo declara
    # libstdc++6). O --collect-all prism sozinho NAO basta: a extensao
    # cffi fica em prism/_native/_prism_cffi*.so, fora do alcance da
    # analise do PyInstaller, e o bundle quebrava com "No module named
    # prism._prism_cffi" (conferido localmente em 24/12/2026); por isso
    # o --add-binary dela e o --collect-all cffi. Prism e requisito
    # do artefato; a verificacao do bundle roda depois do PyInstaller.
    if "$PYTHON" -c "import prism; assert callable(prism.Context)" \
            >/dev/null 2>&1; then
        local prism_native
        prism_native="$("$PYTHON" -c \
            "import glob, os, prism; print(' '.join(sorted(glob.glob(os.path.join(os.path.dirname(prism.__file__), '_native', '_prism_cffi*.so')))))")"
        args+=(--collect-all prism --collect-all cffi)
        local native_ext
        for native_ext in $prism_native; do
            args+=(--add-binary "$native_ext:prism/_native")
        done
        echo "Prism (prismatoid) encontrado: embutindo no bundle."
    else
        echo "Erro: Prism ausente; build PC cancelado." >&2
        exit 1
    fi
    args+=("$ROOT_DIR/main.py")
    echo "Compilando o jogo com PyInstaller (one-folder)..."
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$PYTHON" "${args[@]}"
    cp -a "$STAGE_ROOT/bundle-dist/eternal-cart" "$dest"

    # Licencas do Python/pygame embutidos, dentro do bundle.
    mkdir -p "$dest/licenses"
    "$PYTHON" - "$dest/licenses" <<'PYEOF' || \
        echo "Aviso: nao foi possivel copiar as licencas das bibliotecas." >&2
import glob, os, shutil, sys, sysconfig

dest = sys.argv[1]
# Onde os pacotes estao de verdade (venv, dist-packages etc.): a pasta
# do proprio pygame e o purelib do interpretador.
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

if [ -n "$BUNDLE_DIR" ]; then
    if [ ! -x "$BUNDLE_DIR/eternal-cart" ] || [ ! -d "$BUNDLE_DIR/_internal" ]; then
        echo "Erro: '$BUNDLE_DIR' nao parece um bundle one-folder do jogo" >&2
        echo "(faltam o executavel eternal-cart e/ou a pasta _internal)." >&2
        exit 1
    fi
    BUNDLE_DIR="$(cd "$BUNDLE_DIR" && pwd)"
    echo "Usando bundle ja compilado: $BUNDLE_DIR"
else
    BUNDLE_DIR="$STAGE_ROOT/bundle"
    build_bundle "$BUNDLE_DIR"
fi

"$PYTHON" tools/verify_prism_bundle.py "$BUNDLE_DIR"

# Depends minimo honesto do jogo, lido do proprio bundle: a maior
# versao de glibc referenciada vira o piso do libc6, e bibliotecas de
# sistema conhecidas que o bundle nao embute (hoje: libxcb, pedida
# pela libX11 embutida) entram pelo nome do pacote Debian. SDL,
# ALSA/PulseAudio e o resto ja vao dentro do pacote (pygame wheel +
# PyInstaller), conferido com readelf/ldd na validacao local.
compute_client_depends() {
    local bundle="$1"
    local glibc_min="" depends="libc6"
    if command -v readelf >/dev/null 2>&1; then
        glibc_min="$(find "$bundle" -type f -exec readelf -V {} + 2>/dev/null \
            | grep -oE 'GLIBC_[0-9]+(\.[0-9]+)*' \
            | sed 's/^GLIBC_//' | sort -V | tail -n 1 || true)"
        if [ -n "$glibc_min" ]; then
            depends="libc6 (>= $glibc_min)"
        fi
        # Sonames pedidos (NEEDED) que nao existem dentro do bundle.
        local needed bundled soname
        needed="$(find "$bundle" -type f -exec readelf -d {} + 2>/dev/null \
            | grep '(NEEDED)' | sed -E 's/.*\[(.*)\].*/\1/' | sort -u || true)"
        bundled="$(find "$bundle" -type f -printf '%f\n' | sort -u)"
        for soname in $needed; do
            if printf '%s\n' "$bundled" | grep -qx "$soname"; then
                continue
            fi
            case "$soname" in
                # Familia da glibc: tudo vem do pacote libc6.
                libc.so.6|libm.so.6|libdl.so.2|libpthread.so.0|\
                librt.so.1|libresolv.so.2|ld-linux-*.so.*) ;;
                libxcb.so.1) depends="$depends, libxcb1" ;;
                libasound.so.2) depends="$depends, libasound2t64 | libasound2" ;;
                # Prism embutido: o wheel traz dbus/glib proprios e so
                # pede libstdc++/libgcc do sistema; os demais sao
                # reserva se alguma versao do wheel nao os trouxer.
                libstdc++.so.6) depends="$depends, libstdc++6" ;;
                libgcc_s.so.1) depends="$depends, libgcc-s1" ;;
                libdbus-1.so.3) depends="$depends, libdbus-1-3" ;;
                libglib-2.0.so.0|libgobject-2.0.so.0|libgio-2.0.so.0) \
                    depends="$depends, libglib2.0-0t64 | libglib2.0-0" ;;
                libspeechd.so.2) depends="$depends, speech-dispatcher" ;;
                *)
                    echo "Aviso: o bundle pede $soname, que nao vai dentro" >&2
                    echo "do pacote nem esta no mapa de Depends. Confira se" >&2
                    echo "ele existe na maquina do jogador ou declare o" >&2
                    echo "pacote correspondente em packaging/build_deb.sh." >&2
                    ;;
            esac
        done
    else
        echo "Aviso: readelf nao encontrado; Depends do jogo sem piso" >&2
        echo "de glibc e sem libxcb1. Instale binutils para o calculo" >&2
        echo "completo (o GitHub Actions ja tem)." >&2
    fi
    printf '%s' "$depends"
}

CLIENT_DEPENDS="$(compute_client_depends "$BUNDLE_DIR")"
# Voz do jogo como Depends (ver cabecalho): speech-dispatcher fornece
# o spd-say (servico que o Orca usa) e espeak-ng sao o fallback direto
# quando o speech-dispatcher falha/descarta a fala. Sem os dois
# garantidos na instalacao, o jogador cego abre o jogo em silencio.
for voice_pkg in speech-dispatcher espeak-ng; do
    case ", $CLIENT_DEPENDS," in
        *", $voice_pkg,"*) ;;
        *) CLIENT_DEPENDS="$CLIENT_DEPENDS, $voice_pkg" ;;
    esac
done
echo "Depends do jogo (bundle + voz): $CLIENT_DEPENDS"

# Copia somente os modulos .py do pacote (sem __pycache__ nem .pyc).
copy_python_package() {
    local dest="$1"
    mkdir -p "$dest/kart_acessivel"
    local module
    for module in kart_acessivel/*.py; do
        cp "$module" "$dest/kart_acessivel/"
    done
}

# Documentacao e aviso de licenca em /usr/share/doc/<pacote>/.
copy_docs() {
    local pkg="$1" stage="$2"
    local doc_dir="$stage/usr/share/doc/$pkg"
    mkdir -p "$doc_dir"
    local doc
    # CREDITOS_AUDIO.md e obrigatorio no pacote: ha som CC-BY 3.0
    # (skid.ogg) cujo credito e exigido pela licenca.
    for doc in README.md RELEASE.md PROTOCOLO.md CI.md CREDITOS_AUDIO.md CREDITOS_SONS.md; do
        if [ -f "$doc" ]; then
            cp "$doc" "$doc_dir/"
        fi
    done
    if [ "$pkg" = "eternal-cart" ]; then
        cat > "$doc_dir/copyright" <<'EOF'
Eternal Cart

O codigo, os nomes e as pistas do Eternal Cart sao originais do
projeto. Os sons e as musicas NAO sao: sao arquivos reais de
terceiros, baixados de bibliotecas publicas de assets de jogos com
licenca livre verificada (CC0, e a derrapagem skid.ogg em CC-BY 3.0,
de audible-edge/Tom Haigh via OpenGameArt, com credito obrigatorio).
Fonte, autor, licenca e hash de cada arquivo estao em
CREDITOS_AUDIO.md, neste mesmo diretorio de documentacao
(/usr/share/doc/eternal-cart/). A licenca de distribuicao do codigo
ainda sera definida pelo autor do projeto; ate la, considere o
codigo como material de estudo e uso pessoal, e peca autorizacao ao
autor antes de redistribuir ou vender copias (veja a secao "Licenca
e originalidade" do README.md).

Este pacote e autossuficiente: o Python, o pygame e o SDL embutidos
em /usr/lib/eternal-cart pertencem aos respectivos autores e seguem
as licencas proprias deles, copiadas em
/usr/lib/eternal-cart/licenses/.
EOF
    else
        cat > "$doc_dir/copyright" <<'EOF'
Eternal Cart

O codigo, os nomes e as pistas do Eternal Cart sao originais do
projeto. Os sons e as musicas do jogo (que nao vao neste pacote do
servidor) sao arquivos reais de terceiros com licenca livre
verificada (CC0 e um CC-BY 3.0 creditado); os creditos completos
estao em CREDITOS_AUDIO.md, neste diretorio de documentacao. A
licenca de distribuicao do codigo ainda sera definida pelo autor do
projeto; ate la, considere o codigo como material de estudo e uso
pessoal, e peca autorizacao ao autor antes de redistribuir ou
vender copias (veja a secao "Licenca e originalidade" do README.md).

O servidor usa somente a biblioteca padrao do Python da distribuicao
(pacote python3), cuja licenca fica em /usr/share/doc/python3.
EOF
    fi
    # Registro simples da versao empacotada (nao e um changelog Debian
    # completo, e so para o usuario saber o que instalou).
    cat > "$doc_dir/changelog" <<EOF
$pkg ($VERSION) unstable; urgency=low

  * Pacote gerado automaticamente a partir do commit correspondente
    a versao $VERSION. Veja as notas da release no GitHub:
    https://github.com/jhonata192/eternal-cart/releases

EOF
    gzip -9 -n "$doc_dir/changelog"
}

write_control() {
    local stage="$1" pkg="$2" arch="$3" depends="$4" recommends="$5" description="$6"
    local installed_size
    installed_size="$(du -sk "$stage/usr" | cut -f1)"
    mkdir -p "$stage/DEBIAN"
    {
        echo "Package: $pkg"
        echo "Version: $VERSION"
        echo "Section: games"
        echo "Priority: optional"
        echo "Architecture: $arch"
        echo "Maintainer: Jonathan (jhonata192)"
        echo "Installed-Size: $installed_size"
        echo "Depends: $depends"
        if [ -n "$recommends" ]; then
            echo "Recommends: $recommends"
        fi
        echo "Homepage: https://github.com/jhonata192/eternal-cart"
        echo "Description: $description"
    } > "$stage/DEBIAN/control"
}

build_package() {
    local stage="$1" pkg="$2" arch="$3"
    local deb="$OUT_DIR/${pkg}_${VERSION}_${arch}.deb"
    # Normaliza permissoes: a pasta temporaria nasce 700 e os arquivos
    # copiados podem vir com permissoes restritas do repositorio; o
    # dpkg-deb exige DEBIAN entre 0755 e 0775 e o pacote instalado
    # precisa ser legivel por todos. Quem ja era executavel (o binario
    # do jogo, as bibliotecas .so do bundle, os comandos em /usr/bin)
    # continua executavel; o resto vira 644.
    find "$stage" -type d -exec chmod 755 {} +
    find "$stage" -type f -perm /111 -exec chmod 755 {} +
    find "$stage" -type f ! -perm /111 -exec chmod 644 {} +
    local maintainer_script
    for maintainer_script in "$stage/DEBIAN/postinst" "$stage/DEBIAN/postrm" \
                             "$stage/DEBIAN/preinst" "$stage/DEBIAN/prerm"; do
        if [ -f "$maintainer_script" ]; then
            chmod 755 "$maintainer_script"
        fi
    done
    # --root-owner-group: arquivos pertencem a root:root mesmo quando o
    # build roda como usuario comum (no CI e localmente).
    dpkg-deb --root-owner-group --build "$stage" "$deb" >/dev/null
    echo "Gerado: $deb"
}

# ---------------------------------------------------------------- jogo
CLIENT_STAGE="$STAGE_ROOT/eternal-cart"
mkdir -p "$CLIENT_STAGE/usr/lib" "$CLIENT_STAGE/usr/bin"

# O bundle inteiro (executavel + _internal com Python, pygame, SDL e
# assets) vai para /usr/lib/eternal-cart, igual a pasta do jogo no
# Windows. Nao precisa de python3 nem de python3-pygame instalados.
cp -a "$BUNDLE_DIR" "$CLIENT_STAGE/usr/lib/eternal-cart"

cat > "$CLIENT_STAGE/usr/bin/eternal-cart" <<'EOF'
#!/bin/sh
# Eternal Cart (jogo) - comando instalado pelo pacote .deb.
# O jogo e autossuficiente: Python, pygame e SDL vao embutidos em
# /usr/lib/eternal-cart, sem depender do python3 da distribuicao.
# Aceita os mesmos argumentos do main.py: --help, --smoke,
# --fullscreen, --diagnostico-voz, --voz espeak|spd|prism.
#
# Ambiente de sessao: lancamento por menu grafico pode vir com PATH
# minimo e sem XDG_RUNTIME_DIR/DBUS_SESSION_BUS_ADDRESS. Sem isso o
# spd-say nao acha o speech-dispatcher do Orca (e pode autoiniciar um
# servidor proprio mudo) e o espeak-ng instalado "some" do PATH --
# o jogador cego ouve so o titulo da janela. Repara so o que falta;
# o audio.py faz o mesmo reparo por dentro, isto e a primeira linha.
case ":$PATH:" in
    *:/usr/bin:*) ;;
    *) PATH="${PATH:+$PATH:}/usr/local/bin:/usr/bin:/bin" ;;
esac
export PATH
if [ -z "$XDG_RUNTIME_DIR" ] || [ ! -d "$XDG_RUNTIME_DIR" ]; then
    if [ -d "/run/user/$(id -u)" ]; then
        XDG_RUNTIME_DIR="/run/user/$(id -u)"
        export XDG_RUNTIME_DIR
    fi
fi
if [ -z "$DBUS_SESSION_BUS_ADDRESS" ] && [ -n "$XDG_RUNTIME_DIR" ] \
        && [ -S "$XDG_RUNTIME_DIR/bus" ]; then
    DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
    export DBUS_SESSION_BUS_ADDRESS
fi
# Voz e Depends do pacote, mas `dpkg -i` sozinho nao instala
# dependencias: se speech-dispatcher/espeak-ng faltarem, avisa em
# texto (terminal/leitor) com o comando de conserto, em vez de o
# jogo abrir mudo sem explicacao. Nao bloqueia a abertura.
if ! command -v spd-say >/dev/null 2>&1 \
        && ! command -v espeak-ng >/dev/null 2>&1 \
        && ! command -v espeak >/dev/null 2>&1; then
    echo "Eternal Cart: faltam os pacotes de voz (speech-dispatcher" >&2
    echo "e espeak-ng); o jogo pode abrir sem falar. Instale com:" >&2
    echo "  sudo apt install speech-dispatcher espeak-ng" >&2
    echo "ou reinstale resolvendo as dependencias:" >&2
    echo "  sudo apt install ./eternal-cart_*.deb" >&2
    echo "Diagnostico falado: eternal-cart --diagnostico-voz" >&2
fi
exec /usr/lib/eternal-cart/eternal-cart "$@"
EOF
chmod 755 "$CLIENT_STAGE/usr/bin/eternal-cart"

# Atalho no menu de aplicativos + icone, para quem usa interface grafica.
mkdir -p "$CLIENT_STAGE/usr/share/applications" \
         "$CLIENT_STAGE/usr/share/icons/hicolor/512x512/apps"
cat > "$CLIENT_STAGE/usr/share/applications/eternal-cart.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Eternal Cart
Comment=Corrida de kart grafica e 100% jogavel por audio e teclado
Exec=eternal-cart
Icon=eternal-cart
Terminal=false
Categories=Game;ArcadeGame;
Keywords=kart;corrida;acessibilidade;audio;
EOF
if [ -f assets/icone.png ]; then
    cp assets/icone.png \
        "$CLIENT_STAGE/usr/share/icons/hicolor/512x512/apps/eternal-cart.png"
fi

copy_docs "eternal-cart" "$CLIENT_STAGE"

# Atualiza os caches de menu/icone apos instalar/remover, se as
# ferramentas existirem. Nunca falha a instalacao por causa disso.
mkdir -p "$CLIENT_STAGE/DEBIAN"
for script in postinst postrm; do
    cat > "$CLIENT_STAGE/DEBIAN/$script" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
    chmod 755 "$CLIENT_STAGE/DEBIAN/$script"
done

write_control "$CLIENT_STAGE" "eternal-cart" "$ARCH" \
    "$CLIENT_DEPENDS" \
    "" \
    "Corrida de kart acessivel, jogavel por audio e teclado
 Jogo de kart pseudo-3D para Windows e Linux, desenhado por codigo e
 100% jogavel por audio posicional e teclado para pessoas cegas, com
 leitor de tela (Orca/speech-dispatcher), modo offline contra o
 computador e modo online com servidor separado.
 .
 Pacote autossuficiente: Python, pygame e SDL vao embutidos em
 /usr/lib/eternal-cart. Nao precisa de python3 nem de python3-pygame
 instalados. Instale com apt install ./arquivo.deb para o apt
 resolver as dependencias de voz (speech-dispatcher e espeak-ng,
 que sao a voz do jogo e por isso sao dependencias, nao
 recomendacoes: sem elas o jogo abriria sem falar nada).
 Instala o comando eternal-cart. A configuracao do jogador fica em
 ~/.kart_acessivel/config.json e nao e apagada ao desinstalar. Se a
 voz nao sair, rode eternal-cart --diagnostico-voz (testa Prism,
 spd-say e espeak-ng falando uma frase numerada por caminho) e veja
 ~/.kart_acessivel/voz.log."

build_package "$CLIENT_STAGE" "eternal-cart" "$ARCH"

# ------------------------------------------------------------ servidor
SERVER_STAGE="$STAGE_ROOT/eternal-cart-server"
SERVER_SHARE="$SERVER_STAGE/usr/share/eternal-cart-server"
mkdir -p "$SERVER_SHARE" "$SERVER_STAGE/usr/bin"

cp run_server.py "$SERVER_SHARE/"
copy_python_package "$SERVER_SHARE"

cat > "$SERVER_STAGE/usr/bin/eternal-cart-server" <<'EOF'
#!/bin/sh
# Eternal Cart (servidor online) - comando instalado pelo pacote .deb.
# Uso: eternal-cart-server [--host ENDERECO] [--port PORTA]
# Porta padrao: 8765. Pare com Ctrl+C. Veja PROTOCOLO.md.
exec python3 /usr/share/eternal-cart-server/run_server.py "$@"
EOF
chmod 755 "$SERVER_STAGE/usr/bin/eternal-cart-server"

copy_docs "eternal-cart-server" "$SERVER_STAGE"

write_control "$SERVER_STAGE" "eternal-cart-server" "all" \
    "python3 (>= 3.10)" \
    "" \
    "Servidor online do Eternal Cart
 Servidor das partidas online do Eternal Cart (corrida de kart
 acessivel). Usa somente a biblioteca padrao do Python: nao precisa
 de pygame nem de interface grafica, e pode rodar num computador ou
 VPS modesto.
 .
 Instala o comando eternal-cart-server. Por padrao escuta na porta
 TCP 8765, em todas as redes (IPv4); use --host e --port para mudar.
 Pare com Ctrl+C."

build_package "$SERVER_STAGE" "eternal-cart-server" "all"

echo
echo "Pacotes .deb da versao $VERSION em: $OUT_DIR"
ls -l "$OUT_DIR/eternal-cart_${VERSION}_${ARCH}.deb" \
      "$OUT_DIR/eternal-cart-server_${VERSION}_all.deb"
