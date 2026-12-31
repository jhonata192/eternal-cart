# Eternal Cart - constroi os pacotes de Windows.
#
# Uso (PowerShell, a partir de qualquer pasta):
#   powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1 `
#       -Version 2026.12.24.42 -OutputDir dist
#
# Gera exatamente tres arquivos na pasta de saida:
#   1. eternal-cart-<versao>-windows-x64-portable.zip
#      Jogo portatil: pasta do PyInstaller (one-folder) zipada.
#      Descompactar e executar eternal-cart.exe, sem instalar nada.
#   2. eternal-cart-<versao>-windows-x64-setup.exe
#      Instalador unico (Inno Setup) com o mesmo jogo compilado
#      dentro: atalhos no Menu Iniciar (e opcional na Area de
#      Trabalho) e desinstalador.
#   3. eternal-cart-server-<versao>-windows-x64.exe
#      Servidor compilado, arquivo unico, janela de console.
#      Uso: eternal-cart-server-...exe [--host ENDERECO] [--port PORTA]
#
# Decisoes (detalhes em RELEASE.md):
# - Cliente em PyInstaller one-folder, nao one-file: abre mais rapido,
#   nao descompacta em pasta temporaria a cada abertura e as DLLs de
#   audio/fala e as licencas ficam visiveis na pasta _internal.
# - Cliente com --windowed (sem console): quem joga com NVDA nao fica
#   com uma janela de console disputando o foco do leitor de tela.
#   Erros inesperados nao somem em silencio: o PyInstaller mostra a
#   caixa de dialogo padrao do Windows com a mensagem, que o NVDA le.
#   Em compensacao, --help/--smoke nao imprimem texto nessa build.
# - Servidor em one-file com console, excecao ao one-folder: ele usa
#   so a biblioteca padrao (sem pygame nem DLL de fala), entao um
#   unico .exe pequeno e o formato mais pratico para copiar para
#   outro computador e rodar com argumentos. A saida no console e
#   justamente o que o operador precisa ouvir/ler.
# - Voz: Prism primeiro (prismatoid, modulo prism: NVDA/JAWS ou
#   SAPI), com accessible-output2/pyttsx3 de reserva. Tenta instalar
#   e embutir com --collect-all (inclui as DLLs do NVDA/SAPI e a
#   extensao nativa do Prism em prism/_native). Se a instalacao de
#   algum opcional falhar, o build continua sem ele e o jogo usa os
#   fallbacks ja previstos no codigo -- mas o prismatoid e tentado
#   em etapa propria, para uma falha dos outros nao derrubar o
#   caminho principal de voz do pacote.

[CmdletBinding()]
param(
    [string]$Version = "0.1.0.0",
    [string]$OutputDir = "dist",
    [string]$Python = "python",
    [switch]$SkipDependencyInstall
)

$ErrorActionPreference = "Stop"

if ($Version -notmatch '^\d+\.\d+\.\d+\.\d+$') {
    throw "Versao invalida: '$Version'. Use quatro numeros, ex.: 2026.12.24.42"
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
Set-Location $RootDir

foreach ($required in @("main.py", "run_server.py", "kart_acessivel")) {
    if (-not (Test-Path $required)) {
        throw "'$required' nao encontrado em $RootDir. Rode a partir do repositorio completo."
    }
}

if (-not [System.IO.Path]::IsPathRooted($OutputDir)) {
    $OutputDir = Join-Path $RootDir $OutputDir
}
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

$BuildDir = Join-Path $RootDir "build\windows"
$PyInstallerDist = Join-Path $BuildDir "pyinstaller"
$ClientDir = Join-Path $PyInstallerDist "eternal-cart"
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null

function Invoke-Checked {
    param([string]$Description, [string]$FilePath, [string[]]$Arguments)
    Write-Host ""
    Write-Host "=== $Description ==="
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Description falhou (codigo $LASTEXITCODE)."
    }
}

# ------------------------------------------------------- dependencias
if (-not $SkipDependencyInstall) {
    Invoke-Checked "Instalando pygame (requirements.txt)" $Python @(
        "-m", "pip", "install", "-r", "requirements.txt")
    Invoke-Checked "Instalando PyInstaller e Pillow (ferramentas de build)" $Python @(
        "-m", "pip", "install", "pyinstaller>=6,<7", "pillow")

    # Prism e requisito do artefato PC: sem ele nao existe voz
    # acessivel verificavel pelo leitor de tela.
    Write-Host ""
    Write-Host "=== Tentando instalar o Prism (prismatoid, voz principal) ==="
    & $Python -m pip install "prismatoid"
    if ($LASTEXITCODE -ne 0) {
        throw "Prism (prismatoid) nao foi instalado; build PC cancelado."
    }
    # Voz opcional de reserva: nao pode quebrar o build.
    Write-Host ""
    Write-Host "=== Tentando instalar a voz de reserva (accessible-output2, pyttsx3) ==="
    & $Python -m pip install "accessible-output2>=0.17" "pyttsx3"
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Voz de reserva nao instalada; o jogo sera empacotado sem ela e usara os fallbacks do codigo."
    }
}

& $Python -c "import prism; assert callable(prism.Context)"
if ($LASTEXITCODE -ne 0) {
    throw "Prism nao esta importavel no Python de build; build PC cancelado."
}

# Quais pacotes opcionais estao realmente importaveis agora?
$CollectArgs = @()
foreach ($optional in @("prism", "cffi", "accessible_output2", "pyttsx3")) {
    & $Python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$optional') else 1)"
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Pacote opcional incluido no build: $optional"
        $CollectArgs += @("--collect-all", $optional)
    } else {
        Write-Warning "Pacote opcional ausente, build segue sem ele: $optional"
    }
}

# Extensao nativa do Prism: o --collect-all prism sozinho pode nao
# alcancar prism/_native/_prism_cffi*.pyd nem prism.dll (mesmo
# problema ja visto no .deb Linux); adiciona explicitamente quando
# o prismatoid esta no Python de build.
$PrismNativeArgs = @()
$prismNativeDir = & $Python -c "import os, prism; print(os.path.join(os.path.dirname(prism.__file__), '_native'))" 2>$null
if ($LASTEXITCODE -eq 0 -and $prismNativeDir -and (Test-Path $prismNativeDir)) {
    foreach ($native in Get-ChildItem $prismNativeDir -File |
             Where-Object { $_.Name -like "_prism_cffi*.pyd" -or $_.Name -eq "prism.dll" }) {
        Write-Host "Binario nativo do Prism incluido: $($native.Name)"
        $PrismNativeArgs += @("--add-binary", "$($native.FullName);prism/_native")
    }
} else {
    throw "Prism nao encontrado no Python de build; build PC cancelado."
}

# ---------------------------------------------------------------- icone
# O PyInstaller e o Inno Setup pedem .ico no Windows; geramos a partir
# de assets/icone.png com o Pillow. Se falhar, build sem icone proprio.
$IconPath = Join-Path $BuildDir "eternal-cart.ico"
$IconArgs = @()
if (Test-Path "assets\icone.png") {
    $iconScript = @"
from PIL import Image
img = Image.open(r'assets\icone.png').convert('RGBA')
sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
img.save(r'$IconPath', format='ICO', sizes=sizes)
print('Icone gerado:', r'$IconPath')
"@
    & $Python -c $iconScript
    if (($LASTEXITCODE -eq 0) -and (Test-Path $IconPath)) {
        $IconArgs = @("--icon", $IconPath)
    } else {
        Write-Warning "Nao foi possivel gerar o .ico; seguindo com o icone padrao."
        $IconPath = $null
    }
} else {
    $IconPath = $null
}

# ------------------------------------------------- jogo (one-folder)
$ClientArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean",
    "--onedir", "--windowed",
    "--name", "eternal-cart",
    "--distpath", $PyInstallerDist,
    "--workpath", (Join-Path $BuildDir "pyinstaller-work-client"),
    "--specpath", $BuildDir
)
if (Test-Path "assets") {
    # assets vai para dentro do pacote mesmo que o codigo desenhe a
    # arte por conta propria hoje.
    $ClientArgs += @("--add-data", "$RootDir\assets;assets")
}
$ClientArgs += $IconArgs
$ClientArgs += $CollectArgs
$ClientArgs += $PrismNativeArgs
$ClientArgs += @(Join-Path $RootDir "main.py")
Invoke-Checked "Compilando o jogo com PyInstaller (one-folder, sem console)" $Python $ClientArgs

if (-not (Test-Path (Join-Path $ClientDir "eternal-cart.exe"))) {
    throw "PyInstaller nao gerou eternal-cart.exe em $ClientDir."
}
Invoke-Checked "Verificando Prism embutido no cliente" $Python @(
    "tools/verify_prism_bundle.py", $ClientDir)

# Licencas das bibliotecas embutidas, na pasta licenses do jogo.
$LicensesDir = Join-Path $ClientDir "licenses"
New-Item -ItemType Directory -Force -Path $LicensesDir | Out-Null
$licenseScript = @"
import glob, os, shutil, sys, sysconfig

dest = r'$LicensesDir'
site = sysconfig.get_paths()['purelib']
copied = []
# Licenca do proprio Python embutido.
for candidate in [os.path.join(sys.base_prefix, 'LICENSE.txt'),
                  os.path.join(sys.base_prefix, 'LICENSE')]:
    if os.path.isfile(candidate):
        shutil.copy(candidate, os.path.join(dest, 'Python-LICENSE.txt'))
        copied.append('Python')
        break
for package in ['pygame', 'prismatoid', 'cffi', 'accessible_output2', 'pyttsx3', 'comtypes']:
    patterns = [
        os.path.join(site, package, 'LICENSE*'),
        os.path.join(site, package, 'COPYING*'),
        os.path.join(site, package + '-*.dist-info', 'LICENSE*'),
        os.path.join(site, package + '-*.dist-info', 'licenses', '*'),
    ]
    found = []
    for pattern in patterns:
        found.extend(p for p in glob.glob(pattern) if os.path.isfile(p))
    for path in sorted(set(found)):
        name = package + '-' + os.path.basename(path)
        shutil.copy(path, os.path.join(dest, name))
        copied.append(name)
print('Licencas copiadas:', ', '.join(copied) if copied else 'nenhuma encontrada')
"@
& $Python -c $licenseScript
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Nao foi possivel copiar as licencas das bibliotecas."
}

# Documentacao dentro da pasta do jogo (vale para o portatil e, via
# instalador, para a pasta instalada).
# CREDITOS_AUDIO.md e obrigatorio: ha som CC-BY 3.0 (skid.ogg) cujo
# credito e exigido pela licenca; vai no zip portatil e no instalador.
foreach ($doc in @("README.md", "RELEASE.md", "PROTOCOLO.md", "CREDITOS_AUDIO.md", "CREDITOS_SONS.md")) {
    if (Test-Path $doc) {
        Copy-Item $doc -Destination $ClientDir -Force
    }
}

# --------------------------------------------- servidor (one-file)
$ServerDist = Join-Path $BuildDir "server-dist"
$ServerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean",
    "--onefile", "--console",
    "--name", "eternal-cart-server",
    "--distpath", $ServerDist,
    "--workpath", (Join-Path $BuildDir "pyinstaller-work-server"),
    "--specpath", $BuildDir
)
$ServerArgs += $IconArgs
$ServerArgs += @(Join-Path $RootDir "run_server.py")
Invoke-Checked "Compilando o servidor com PyInstaller (arquivo unico, console)" $Python $ServerArgs

$ServerExe = Join-Path $OutputDir "eternal-cart-server-$Version-windows-x64.exe"
Copy-Item (Join-Path $ServerDist "eternal-cart-server.exe") -Destination $ServerExe -Force
Write-Host "Gerado: $ServerExe"

# ------------------------------------------------------- zip portatil
$PortableZip = Join-Path $OutputDir "eternal-cart-$Version-windows-x64-portable.zip"
if (Test-Path $PortableZip) { Remove-Item $PortableZip -Force }
Write-Host ""
Write-Host "=== Gerando o jogo portatil (.zip) ==="
Compress-Archive -Path $ClientDir -DestinationPath $PortableZip -CompressionLevel Optimal
Write-Host "Gerado: $PortableZip"

# ---------------------------------------------------------- instalador
function Find-InnoSetup {
    $command = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 5\ISCC.exe"
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) { return $candidate }
    }
    return $null
}

$Iscc = Find-InnoSetup
if (-not $Iscc) {
    # Os runners windows-latest do GitHub ja trazem o Inno Setup; num
    # computador comum, tenta instalar pelo Chocolatey se ele existir.
    $choco = Get-Command "choco" -ErrorAction SilentlyContinue
    if ($choco) {
        Write-Host "Inno Setup nao encontrado; instalando com o Chocolatey..."
        & choco install innosetup -y --no-progress
        $Iscc = Find-InnoSetup
    }
}
if (-not $Iscc) {
    throw "Inno Setup (ISCC.exe) nao encontrado. Instale em https://jrsoftware.org/isinfo.php ou com: choco install innosetup"
}

$SetupBaseName = "eternal-cart-$Version-windows-x64-setup"
# O VersionInfoVersion do Windows quer numeros sem zero a esquerda
# (2026.1.5.42, nao 2026.01.05.42); o nome dos arquivos mantem a
# versao com zeros, que ordena melhor na lista de downloads.
$InnoVersion = ($Version.Split('.') | ForEach-Object { [int]$_ }) -join '.'
$InnoArgs = @(
    "/DMyAppVersion=$InnoVersion",
    "/DSourceDir=$ClientDir",
    "/DRepoDir=$RootDir",
    "/DOutputDir=$OutputDir",
    "/DOutputBaseFilename=$SetupBaseName"
)
if ($IconPath) {
    $InnoArgs += "/DSetupIconFile=$IconPath"
}
$InnoArgs += (Join-Path $RootDir "packaging\windows\eternal-cart.iss")
Invoke-Checked "Gerando o instalador com Inno Setup" $Iscc $InnoArgs

$SetupExe = Join-Path $OutputDir "$SetupBaseName.exe"
foreach ($expected in @($PortableZip, $SetupExe, $ServerExe)) {
    if (-not (Test-Path $expected)) {
        throw "Arquivo esperado nao foi gerado: $expected"
    }
}

Write-Host ""
Write-Host "Pacotes de Windows da versao $Version em: $OutputDir"
Get-ChildItem $PortableZip, $SetupExe, $ServerExe |
    ForEach-Object { Write-Host ("  {0} ({1:N1} MB)" -f $_.Name, ($_.Length / 1MB)) }
