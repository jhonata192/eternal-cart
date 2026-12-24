#!/usr/bin/env bash
# Eternal Cart - constroi os dois pacotes .deb (jogo e servidor).
#
# Uso:
#   packaging/build_deb.sh [VERSAO_DEBIAN] [PASTA_DE_SAIDA]
#
# Exemplos:
#   packaging/build_deb.sh                              # versao local de teste
#   packaging/build_deb.sh 2026.12.24.42+abc1234 dist   # como no GitHub Actions
#
# A versao segue o formato do Debian (comeca com digito; letras, digitos
# e os sinais . + - ~ sao aceitos). No pipeline de release ela e derivada
# do commit: AAAA.MM.DD.<numero-do-run>+<sha-curto>. Veja RELEASE.md.
#
# Decisoes de empacotamento (documentadas em RELEASE.md):
# - Architecture: all. O pacote leva o codigo Python (sem compilar) e
#   depende do Python e do pygame da distribuicao (python3-pygame), em
#   vez de baixar pacotes com pip durante a instalacao: assim a
#   instalacao funciona offline, o apt resolve tudo e nada e gravado
#   fora do controle do dpkg.
# - Jogo e servidor ficam em pastas separadas
#   (/usr/share/eternal-cart e /usr/share/eternal-cart-server) para os
#   dois .deb poderem ser instalados juntos, sem um sobrescrever
#   arquivos do outro. Cada um tem seu comando em /usr/bin.
# - O servidor usa so a biblioteca padrao: depende apenas de python3.

set -euo pipefail

VERSION="${1:-0.1.0+local}"
OUT_DIR="${2:-dist}"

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

mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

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
    for doc in README.md RELEASE.md PROTOCOLO.md CI.md; do
        if [ -f "$doc" ]; then
            cp "$doc" "$doc_dir/"
        fi
    done
    cat > "$doc_dir/copyright" <<'EOF'
Eternal Cart

O Eternal Cart e um projeto original: o codigo, os nomes, as pistas e
os sons foram criados para este jogo. A licenca de distribuicao ainda
sera definida pelo autor do projeto; ate la, considere o codigo como
material de estudo e uso pessoal, e peca autorizacao ao autor antes
de redistribuir ou vender copias (veja a secao "Licenca e
originalidade" do README.md).

As bibliotecas utilizadas (Python, pygame) pertencem aos respectivos
autores e seguem as licencas proprias delas; no Linux elas vem dos
pacotes da distribuicao (python3, python3-pygame), com as licencas em
/usr/share/doc/python3 e /usr/share/doc/python3-pygame.
EOF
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
    local stage="$1" pkg="$2" depends="$3" recommends="$4" description="$5"
    local installed_size
    installed_size="$(du -sk "$stage/usr" | cut -f1)"
    mkdir -p "$stage/DEBIAN"
    {
        echo "Package: $pkg"
        echo "Version: $VERSION"
        echo "Section: games"
        echo "Priority: optional"
        echo "Architecture: all"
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
    local stage="$1" pkg="$2"
    local deb="$OUT_DIR/${pkg}_${VERSION}_all.deb"
    # Normaliza permissoes: a pasta temporaria nasce 700 e os arquivos
    # copiados podem vir com permissoes restritas do repositorio; o
    # dpkg-deb exige DEBIAN entre 0755 e 0775 e o pacote instalado
    # precisa ser legivel por todos. Executaveis voltam a 755 depois.
    find "$stage" -type d -exec chmod 755 {} +
    find "$stage" -type f -exec chmod 644 {} +
    chmod 755 "$stage/usr/bin/"*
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
CLIENT_SHARE="$CLIENT_STAGE/usr/share/eternal-cart"
mkdir -p "$CLIENT_SHARE" "$CLIENT_STAGE/usr/bin"

cp main.py "$CLIENT_SHARE/"
copy_python_package "$CLIENT_SHARE"

# Assets (imagens) vao junto mesmo que o codigo desenhe por conta
# propria: o pacote fica completo para quando forem usados.
if [ -d assets ]; then
    mkdir -p "$CLIENT_SHARE/assets"
    cp assets/* "$CLIENT_SHARE/assets/" 2>/dev/null || true
fi

cat > "$CLIENT_STAGE/usr/bin/eternal-cart" <<'EOF'
#!/bin/sh
# Eternal Cart (jogo) - comando instalado pelo pacote .deb.
# Aceita os mesmos argumentos do main.py: --help, --smoke, --fullscreen.
exec python3 /usr/share/eternal-cart/main.py "$@"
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

write_control "$CLIENT_STAGE" "eternal-cart" \
    "python3 (>= 3.10), python3-pygame" \
    "speech-dispatcher, espeak-ng" \
    "Corrida de kart acessivel, jogavel por audio e teclado
 Jogo de kart pseudo-3D para Windows e Linux, desenhado por codigo e
 100% jogavel por audio posicional e teclado para pessoas cegas, com
 leitor de tela (Orca/speech-dispatcher), modo offline contra o
 computador e modo online com servidor separado.
 .
 Instala o comando eternal-cart. A configuracao do jogador fica em
 ~/.kart_acessivel/config.json e nao e apagada ao desinstalar.
 speech-dispatcher e espeak-ng sao recomendados para a voz do jogo;
 sem eles, os sons posicionais ainda permitem jogar."

build_package "$CLIENT_STAGE" "eternal-cart"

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

write_control "$SERVER_STAGE" "eternal-cart-server" \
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

build_package "$SERVER_STAGE" "eternal-cart-server"

echo
echo "Pacotes .deb da versao $VERSION em: $OUT_DIR"
ls -l "$OUT_DIR"/*.deb
