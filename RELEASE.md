# Releases do Eternal Cart: os cinco pacotes de cada commit

![Release](https://github.com/jhonata192/eternal-cart/actions/workflows/release.yml/badge.svg)

A cada commit que entra no branch `main`, o GitHub Actions roda os
testes e, se eles passarem, publica uma **release** nova com
**exatamente cinco pacotes** — só Windows e Linux:

| # | Arquivo | O que é |
| --- | --- | --- |
| 1 | `eternal-cart-<versão>-windows-x64-portable.zip` | Jogo **portátil** para Windows, já compilado. Descompactar e jogar, sem instalar. |
| 2 | `eternal-cart-<versão>-windows-x64-setup.exe` | **Instalador** do jogo para Windows, arquivo único, com atalhos e desinstalador. |
| 3 | `eternal-cart-server-<versão>-windows-x64.exe` | **Servidor** compilado para Windows, arquivo único, janela de console. |
| 4 | `eternal-cart_<versão-deb>_amd64.deb` | **Jogo** para Linux (Debian/Ubuntu e derivados, amd64), **autossuficiente**: Python, pygame e SDL embutidos, sem precisar de `python3-pygame`. |
| 5 | `eternal-cart-server_<versão-deb>_all.deb` | **Servidor** para Linux (Debian/Ubuntu e derivados, qualquer arquitetura). |

A configuração fica em
[`.github/workflows/release.yml`](.github/workflows/release.yml) e os
scripts de empacotamento em [`packaging/`](packaging/):
`build_exe.ps1` (Windows), `build_deb.sh` (Linux) e
`windows/eternal-cart.iss` (instalador Inno Setup). O CI de testes
continua separado, em [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
e no [`CI.md`](CI.md); o workflow de release roda a mesma bateria de
testes antes de publicar e **não publica nada se algum teste falhar**.

## Versionamento por commit

Cada commit da `main` gera uma versão única e crescente, derivada da
data do commit (UTC), do número da execução do pipeline e do SHA:

- **Versão:** `AAAA.MM.DD.<número-do-run>` — exemplo: `2026.12.24.42`
- **Tag da release:** `v<versão>-<sha-curto>` — exemplo:
  `v2026.12.24.42-abc1234`
- **Versão dos `.deb`:** `<versão>+<sha-curto>` — exemplo:
  `2026.12.24.42+abc1234`

As notas de cada release trazem o SHA completo, a mensagem do commit e
a lista dos cinco pacotes. Se o mesmo pipeline for reexecutado, a tag
é a mesma e os arquivos são reenviados por cima: não nasce release
duplicada para o mesmo commit, e o job não falha por isso.

## Como ver e baixar as releases

Na página do repositório
(<https://github.com/jhonata192/eternal-cart>), abra **Releases** (à
direita, ou direto em
<https://github.com/jhonata192/eternal-cart/releases>). A release mais
recente é a do commit mais novo da `main`; dentro dela, a seção
**Assets** lista os cinco arquivos para baixar. Para conferir o
andamento de uma publicação, abra a aba **Actions** e procure a
execução chamada **Release**.

## Os pacotes de Windows

Os três são compilados no runner `windows-latest` com Python 3.12 e
PyInstaller, então **não precisam de Python instalado** no computador
do jogador. O jogo usa PyInstaller *one-folder*: o executável fica
junto de uma pasta `_internal` com o Python, o pygame, as DLLs de
áudio/fala e as licenças das bibliotecas (pasta `licenses`). A pasta
`assets` (imagens) vai junto. Quando a instalação das bibliotecas
de voz funciona no runner, elas são embutidas com todas as DLLs: o
Prism (`prismatoid`, voz principal: NVDA/JAWS ou SAPI) e as reservas
`accessible-output2` (NVDA) e `pyttsx3`. Se alguma etapa falhar, o
build continua sem aquela biblioteca e o jogo usa os fallbacks já
previstos no código (SAPI etc.) -- o fallback só assume com o Prism
indisponível, falha ou silêncio detectado.

### 1. Jogo portátil (`.zip`)

1. Baixe `eternal-cart-<versão>-windows-x64-portable.zip`.
2. Descompacte em qualquer pasta (botão direito no arquivo, ou
   `Expand-Archive` no PowerShell). Dentro vem a pasta `eternal-cart`.
3. Execute `eternal-cart\eternal-cart.exe`.

Não instala nada, não cria atalho e não precisa de administrador.
Para remover, apague a pasta. A configuração do jogador continua em
`~/.kart_acessivel/config.json` (pasta do usuário), fora da pasta do
jogo, então trocar de versão não apaga as preferências.

### 2. Instalador do jogo (`.exe` único)

O instalador é feito com **Inno Setup** sobre a mesma pasta compilada
do portátil. Ele cria atalho no Menu Iniciar (grupo *Eternal Cart*,
com item de desinstalação), oferece atalho opcional na Área de
Trabalho e registra o desinstalador em *Aplicativos instalados*.
Instalar uma versão nova por cima atualiza a anterior, sem duplicar.

**Passos com NVDA (teclado):** o assistente é a janela padrão do Inno
Setup, sem telas personalizadas, e o NVDA lê os textos e botões
normalmente.

1. Execute o arquivo `...-setup.exe` baixado. Se aparecer o alerta do
   SmartScreen, veja a seção própria abaixo antes de continuar.
2. Na primeira tela, o instalador pode perguntar se é para todos os
   usuários ou só para você. Só para você **não** pede senha de
   administrador. Escolha com as setas e confirme com Enter.
3. Tela de boas-vindas: Enter (botão *Avançar*).
4. Pasta de destino: já vem preenchida; Enter para aceitar.
5. Atalhos adicionais: a caixa *Criar um atalho na Área de Trabalho*
   vem desmarcada. Use Tab até ela e Espaço para marcar, se quiser.
   Depois Enter.
6. Tela *Pronto para instalar*: Enter (botão *Instalar*) e aguarde a
   barra de progresso terminar; o NVDA anuncia o andamento.
7. Tela final: a caixa *Executar o Eternal Cart agora* vem marcada.
   Enter (botão *Concluir*) fecha o instalador e abre o jogo. Para
   não abrir na hora, desmarque a caixa com Tab + Espaço antes.
8. Na primeira abertura, o jogo pergunta — já com a fala ativa — se
   você quer ativar a acessibilidade (leitor de tela, voz e áudio
   posicional). A escolha fica salva.

Para desinstalar: *Configurações → Aplicativos → Eternal Cart →
Desinstalar*, ou o item *Desinstalar o Eternal Cart* no Menu Iniciar.
A configuração em `~/.kart_acessivel` não é apagada.

### 3. Servidor (`.exe` de console)

Arquivo único compilado com PyInstaller (*one-file* — exceção ao
one-folder, porque o servidor usa só a biblioteca padrão, sem pygame
nem DLL de fala, e um `.exe` só é o formato mais prático para copiar
para outro computador). Ele abre uma **janela de console** e imprime
as instruções de uso; é essa saída que o operador lê/ouve.

```powershell
.\eternal-cart-server-<versão>-windows-x64.exe            # porta 8765
.\eternal-cart-server-<versão>-windows-x64.exe --port 9000
.\eternal-cart-server-<versão>-windows-x64.exe --help
```

Pare com Ctrl+C. Na primeira execução o firewall do Windows pode
perguntar se permite conexões na rede; para jogar na rede local ou
pela internet, permita. O formato das mensagens está no
[`PROTOCOLO.md`](PROTOCOLO.md).

### Jogo sem janela de console

O `eternal-cart.exe` (portátil e instalado) é compilado com
`--windowed`, **sem janela de console**: quem joga com NVDA não fica
com um console disputando o foco do leitor de tela, e a fala sai pelo
próprio jogo (Prism primeiro: NVDA/JAWS ou SAPI; depois
`accessible-output2`/`pyttsx3` de reserva). Erro
inesperado não some em silêncio: o PyInstaller mostra a caixa de
diálogo padrão do Windows com a mensagem, que o NVDA lê. Em
compensação, `--help` e `--smoke` não imprimem texto nessa build —
são opções de desenvolvimento, para rodar do código-fonte.

### Alerta do SmartScreen (sem assinatura de código)

Os executáveis ainda **não têm assinatura de código**, então o
Windows SmartScreen pode mostrar *"O Windows protegeu seu
computador"* ao abrir o instalador, o jogo portátil ou o servidor.
Isso é o comportamento normal para programa novo sem assinatura, não
significa que o arquivo esteja infectado — mas só continue se o
arquivo veio da página oficial de releases do projeto.

Com NVDA e teclado:

1. Na tela do SmartScreen, pressione Tab até o link **Mais
   informações** e aperte Enter.
2. Aparece o botão **Executar mesmo assim**. Tab até ele e Enter.
3. O instalador (ou o jogo/servidor) abre normalmente. O Windows
   costuma lembrar a escolha para aquele arquivo.

Antivírus também podem estranhar executável novo compilado com
PyInstaller, em especial o servidor *one-file*. Se acontecer, confira
se o download veio da release oficial antes de liberar no antivírus.

## Os pacotes de Linux (`.deb`)

> **Correção de 24/12/2026:** antes, o `.deb` do jogo dependia do
> `python3-pygame` da distribuição — e `dpkg -i` não resolve
> dependências, então a instalação quebrava com *"eternal-cart
> depende de python3-pygame, não instalado"* (além de nem toda
> distribuição ter pygame `>= 2.5.2`). Agora o jogo é
> **autossuficiente**, igual aos pacotes de Windows.

- **Jogo (`_amd64.deb`):** compilado com PyInstaller (*one-folder*),
  com **Python, pygame e SDL embutidos** em `/usr/lib/eternal-cart`.
  **Não depende de `python3` nem de `python3-pygame`** — instala
  offline, com `dpkg -i` ou `apt install ./arquivo.deb`, sem baixar
  nada. O `Depends` é só o mínimo de sistema que o bundle não
  embute, calculado do próprio binário no build: `libc6` (piso de
  glibc do build — o pipeline compila em Ubuntu 22.04, então roda em
  Ubuntu 22.04+ e Debian 12+) e `libxcb1` (presente em qualquer
  desktop X11/Wayland). `speech-dispatcher` e `espeak-ng` são só
  `Recommends` (voz do jogo e caminho do Orca; sem eles, os sons
  posicionais ainda permitem jogar). Como é binário compilado, a
  arquitetura é `amd64` — o nome do pacote e o versionamento não
  mudaram, só o sufixo que antes era `_all`.
- **Servidor (`_all.deb`):** continua código Python com
  `Depends: python3 (>= 3.10)`, de propósito: ele usa só a
  biblioteca padrão, `python3` existe em toda distribuição e assim
  ele roda em qualquer arquitetura/VPS modesto, sem pygame e sem
  interface gráfica. Embutir um Python nele só aumentaria o pacote
  e o prenderia a amd64 sem ganho.

### 4. Jogo (`.deb`)

```sh
sudo dpkg -i eternal-cart_<versão>_amd64.deb
# ou, equivalente (o apt também traz os Recommends de voz):
sudo apt install ./eternal-cart_<versão>_amd64.deb
eternal-cart            # abre o jogo
eternal-cart --help
```

Nenhum dos dois comandos precisa baixar `python3-pygame` (nem
`python3`): está tudo dentro do pacote. Instala o comando
`eternal-cart`, o jogo em `/usr/lib/eternal-cart` (executável,
`_internal` com Python/pygame/SDL/`assets` e as licenças das
bibliotecas), atalho no menu de aplicativos e ícone. A configuração
fica em `~/.kart_acessivel/config.json` e não é apagada ao
desinstalar (`sudo apt remove eternal-cart`).

### 5. Servidor (`.deb`)

```sh
sudo apt install ./eternal-cart-server_<versão>_all.deb
eternal-cart-server                 # porta 8765, todas as redes (IPv4)
eternal-cart-server --port 9000
eternal-cart-server --help
```

Instala o comando `eternal-cart-server` e os arquivos em
`/usr/share/eternal-cart-server`. Pare com Ctrl+C. Os dois `.deb`
podem ser instalados juntos no mesmo computador: ficam em pastas
separadas e não sobrescrevem arquivos um do outro.

> Observação: o pygame embutido no `.deb` do jogo é o mesmo dos
> testes (`>= 2.5.2`, via `pip` no build), não o `python3-pygame` da
> distribuição — então a versão do pygame do sistema, antiga ou
> ausente, não afeta o jogo instalado.

## Como o pipeline funciona

A cada push na `main` (e também pelo botão manual *Run workflow* na
aba Actions, só a partir da `main`):

1. **Versão** — calcula versão, tag e versão do `.deb` a partir do
   commit, como descrito acima.
2. **Testes** — a mesma bateria do `ci.yml`: Linux e Windows × Python
   3.11 e 3.12, sintaxe, testes automatizados e smoke test sem janela
   nem som. Se falhar, nada é empacotado nem publicado.
3. **Windows** — `packaging/build_exe.ps1` compila jogo e servidor
   com PyInstaller, gera o `.zip` portátil e o instalador com Inno
   Setup (já presente nos runners `windows-latest`; se faltar, o
   script tenta o Chocolatey).
4. **Linux** — em `ubuntu-22.04` (piso de glibc baixo, ver acima),
   instala Python 3.12, pygame e PyInstaller; `packaging/build_deb.sh`
   compila o jogo (*one-folder*) e gera os dois `.deb` com
   `dpkg-deb`. O workflow confere o conteúdo de cada um, garante que
   o `Depends` do jogo **não** menciona `python3` e roda o smoke
   test do executável extraído do `.deb` do jogo (sem janela nem
   som), provando que o pacote abre sozinho.
5. **Publicar** — junta os arquivos, confere que são **exatamente
   cinco** e cria a release com o `gh` CLI usando o `GITHUB_TOKEN`
   (só este job tem `contents: write`). Se a release da tag já
   existir, reenvia os arquivos por cima (`--clobber`).

Não há cancelamento de execuções antigas de propósito: cada commit da
`main` merece a sua release, então um push novo não cancela a release
do commit anterior. As tags são únicas por commit e execuções em
paralelo não colidem.

## Como gerar os pacotes na sua máquina

Linux (`.deb`) — precisa de `dpkg-deb` e de Python 3.11/3.12 com
pygame e PyInstaller (o script compila o bundle do jogo; quem já tem
um bundle *one-folder* pronto pode passá-lo como terceiro argumento):

```sh
python3 -m pip install -r requirements.txt "pyinstaller>=6,<7"
packaging/build_deb.sh 2026.12.24.1+teste dist
dpkg-deb --info dist/eternal-cart_2026.12.24.1+teste_amd64.deb
dpkg-deb --contents dist/eternal-cart_2026.12.24.1+teste_amd64.deb
```

Windows (`.zip`, instalador e servidor) — precisa de Python 3.12 e do
Inno Setup 6 (ou Chocolatey, para o script instalar):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1 `
    -Version 2026.12.24.1 -OutputDir dist
```

## Limitações e o que só o primeiro push confirma

- **Sem assinatura de código** nos executáveis de Windows: SmartScreen
  e antivírus podem alertar, como explicado acima. Assinar exige um
  certificado pago e fica para depois.
- **O build de Windows não roda fora do Windows.** PyInstaller não é
  compilador cruzado: `.exe` e instalador só são gerados no runner
  `windows-latest` (ou num Windows de verdade). Da mesma forma, o
  GitHub Actions não roda localmente. O que dá para validar antes do
  push é a sintaxe dos YAML, a sintaxe dos scripts shell e a geração
  e o conteúdo dos dois `.deb` — o restante só se confirma na
  primeira execução do workflow após o push, olhando a aba Actions.
- **Acessibilidade real não é testada no pipeline.** Não há NVDA no
  runner de Windows nem Orca no de Linux: se a fala sai pelo NVDA na
  build compilada, se o instalador é confortável com o leitor e se o
  alerta do SmartScreen aparece, só o teste manual num Windows de
  verdade confirma. Idem para o `.deb` instalado numa distribuição
  real com Orca.
- **Só x64/amd64 no jogo (Windows e Linux).** Não há build para
  Windows ARM nem `.deb` do jogo para ARM: o bundle embutido é
  binário da arquitetura de build. O `.deb` do **servidor** continua
  `Architecture: all` (código Python, só biblioteca padrão) e roda
  em qualquer arquitetura com `python3 >= 3.10`. O `.deb` do jogo
  também pede o piso de glibc do build (Ubuntu 22.04+ / Debian 12+,
  declarado no `Depends: libc6 (>= ...)`); distribuições mais
  antigas que isso não instalam — a alternativa nelas é rodar do
  código-fonte com o `install.sh`.
- **Uma release por commit enche a lista de releases.** É o
  comportamento pedido; se um dia incomodar, dá para apagar releases
  antigas manualmente ou mudar o gatilho — o pipeline não apaga nada
  sozinho.
