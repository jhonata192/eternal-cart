; Eternal Cart - instalador do jogo para Windows (Inno Setup 6).
;
; Quem compila este script e packaging/build_exe.ps1, que primeiro gera
; a pasta do jogo com PyInstaller (one-folder) e depois chama o ISCC
; passando os valores abaixo com /D. Os valores padrao aqui servem so
; para compilar manualmente em teste.
;
;   ISCC.exe /DMyAppVersion=2026.12.24.42 ^
;            /DSourceDir=C:\...\dist\pyinstaller\eternal-cart ^
;            /DRepoDir=C:\...\eternal-cart ^
;            /DOutputDir=C:\...\dist ^
;            /DOutputBaseFilename=eternal-cart-2026.12.24.42-windows-x64-setup ^
;            packaging\windows\eternal-cart.iss
;
; Acessibilidade: o assistente padrao do Inno Setup e uma janela comum
; do Windows, navegavel por teclado (Tab, setas, Enter, Esc) e lida
; pelo NVDA. Por isso este script NAO usa paginas personalizadas,
; imagens com texto nem botoes fora do padrao: so as telas normais de
; boas-vindas, pasta, atalhos, instalacao e conclusao. Os passos
; falados estao documentados em RELEASE.md.

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\pyinstaller\eternal-cart"
#endif
#ifndef RepoDir
  #define RepoDir "..\.."
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif
#ifndef OutputBaseFilename
  #define OutputBaseFilename "eternal-cart-setup"
#endif

#define MyAppName "Eternal Cart"
#define MyAppPublisher "Jonathan (jhonata192)"
#define MyAppURL "https://github.com/jhonata192/eternal-cart"
#define MyAppExeName "eternal-cart.exe"

[Setup]
; AppId fixo: e ele que faz uma versao nova atualizar a instalacao
; anterior em vez de instalar uma segunda copia. Nao mudar.
AppId={{7E57A1C0-24EC-4B1A-9E2D-ECA270241224}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\Eternal Cart
DefaultGroupName=Eternal Cart
DisableProgramGroupPage=yes
; Instalacao para todos os usuarios ou so para o atual: o Inno
; pergunta na primeira tela quando PrivilegesRequired=lowest com
; dialogo. Isso evita exigir administrador de quem nao tem a senha.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseFilename}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Arquivo .ico gerado pelo build_exe.ps1 a partir de assets/icone.png.
; Se nao existir, o Inno usa o icone padrao (nao quebra a compilacao
; porque o define so entra quando o arquivo esta la).
#ifdef SetupIconFile
SetupIconFile={#SetupIconFile}
#endif
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=Instalador do Eternal Cart (jogo de kart acessivel)
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
; Sem assinatura de codigo por enquanto: o Windows SmartScreen pode
; mostrar um alerta ao abrir o instalador. O passo a passo acessivel
; para continuar esta em RELEASE.md.

[Languages]
; Portugues brasileiro. O arquivo de idioma vem com o Inno Setup 6.
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na Area de Trabalho"; GroupDescription: "Atalhos adicionais:"; Flags: unchecked

[Files]
; Pasta completa do PyInstaller one-folder: eternal-cart.exe, a pasta
; _internal com Python, pygame, DLLs de audio/fala e licencas, e a
; pasta assets. recursesubdirs + createallsubdirs mantem a estrutura.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Documentacao junto do jogo instalado.
Source: "{#RepoDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoDir}\RELEASE.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#RepoDir}\PROTOCOLO.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
; Creditos de audio obrigatorios no pacote (skid.ogg e CC-BY 3.0).
Source: "{#RepoDir}\CREDITOS_AUDIO.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoDir}\CREDITOS_SONS.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Eternal Cart"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Comment: "Corrida de kart acessivel, jogavel por audio e teclado"
Name: "{group}\Desinstalar o Eternal Cart"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Eternal Cart"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Comment: "Corrida de kart acessivel, jogavel por audio e teclado"; Tasks: desktopicon

[Run]
; Caixa marcada na tela final: "Executar o Eternal Cart". Com o NVDA,
; ela e alcancavel com Tab e alternavel com Espaco, como qualquer
; caixa de selecao padrao do Windows.
Filename: "{app}\{#MyAppExeName}"; Description: "Executar o Eternal Cart agora"; Flags: nowait postinstall skipifsilent
