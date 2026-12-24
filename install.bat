@echo off
rem Eternal Cart - instalador para Windows.
rem Cria um ambiente virtual .venv nesta pasta e instala as dependencias.
rem Nao apaga nem altera nada fora da pasta do jogo.
setlocal

cd /d "%~dp0"

echo === Eternal Cart: instalacao ===
echo.

echo Etapa 1 de 8: procurando o Python...
set "PYTHON="
where py >nul 2>nul && set "PYTHON=py"
if not defined PYTHON (
    where python >nul 2>nul && set "PYTHON=python"
)
if not defined PYTHON (
    echo Erro: Python nao encontrado.
    echo Instale o Python 3.10 ou mais novo de https://www.python.org
    echo marcando a opcao "Add python.exe to PATH" durante a instalacao.
    echo Depois rode este install.bat de novo.
    pause
    exit /b 1
)
"%PYTHON%" --version

echo.
echo Etapa 2 de 8: conferindo a versao do Python, minimo 3.10...
"%PYTHON%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo Erro: sua versao do Python e antiga demais. Instale a 3.10 ou mais nova.
    pause
    exit /b 1
)
echo Versao do Python aprovada.

echo.
echo Etapa 3 de 8: criando o ambiente virtual .venv...
if exist ".venv\Scripts\python.exe" (
    echo O ambiente .venv ja existe; ele sera reaproveitado, sem apagar nada.
) else (
    "%PYTHON%" -m venv .venv
    if errorlevel 1 (
        echo Erro ao criar o ambiente virtual.
        echo Reinstale o Python marcando todas as opcoes padrao e tente de novo.
        pause
        exit /b 1
    )
    echo Ambiente virtual criado.
)

echo.
echo Etapa 4 de 8: atualizando o pip dentro do ambiente virtual...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo Aviso: nao foi possivel atualizar o pip. Continuando mesmo assim...
)

echo.
echo Etapa 5 de 8: instalando as dependencias do jogo, pygame...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Erro ao instalar as dependencias.
    echo Confira sua conexao com a internet e rode o install.bat de novo.
    pause
    exit /b 1
)

echo.
echo Etapa 6 de 8: tentando instalar o Prism opcional, pacote prismatoid...
echo Ele e opcional: se estiver instalado, o jogo tenta falar por ele
echo primeiro, pelo NVDA ou JAWS aberto, ou pela voz SAPI do Windows.
echo Se falhar, a instalacao continua e valem os outros caminhos de
echo voz, sem abortar.
".venv\Scripts\python.exe" -m pip install prismatoid
if errorlevel 1 (
    echo Aviso: o prismatoid nao foi instalado. Isso nao impede o jogo
    echo de abrir; a voz pode vir do accessible-output2 ou do pyttsx3.
    echo Para tentar de novo depois:
    echo   .venv\Scripts\python.exe -m pip install prismatoid
) else (
    echo prismatoid instalado. Para desligar o Prism mesmo instalado,
    echo defina a variavel de ambiente ETERNAL_CART_DISABLE_PRISM=1.
)

echo.
echo Etapa 7 de 8: tentando instalar o leitor de tela opcional accessible-output2...
echo Ele permite falar pelo NVDA quando o NVDA esta aberto. E opcional:
echo se falhar, a instalacao continua e o jogo usa a voz de reserva.
".venv\Scripts\python.exe" -m pip install "accessible-output2>=0.17"
if errorlevel 1 (
    echo Aviso: o accessible-output2 nao foi instalado. Isso nao impede
    echo o jogo de abrir; sem ele, o jogo nao fala pelo NVDA e usa a
    echo voz pyttsx3/SAPI de reserva. Para tentar de novo depois:
    echo   .venv\Scripts\python.exe -m pip install accessible-output2
) else (
    echo accessible-output2 instalado. Para ouvir pelo NVDA, deixe o
    echo NVDA aberto antes de iniciar o jogo; este instalador nao
    echo instala o NVDA.
)

echo.
echo Etapa 8 de 8: instalando a voz opcional pyttsx3, reserva no Windows...
".venv\Scripts\python.exe" -m pip install "pyttsx3>=2.90"
if errorlevel 1 (
    echo Aviso: a voz pyttsx3 nao foi instalada. O jogo funciona sem ela,
    echo apenas sem essa voz de reserva. Voce pode tentar de novo depois com:
    echo   .venv\Scripts\python.exe -m pip install pyttsx3
) else (
    echo Voz pyttsx3 instalada.
)

echo.
echo === Instalacao concluida com sucesso! ===
echo Para jogar, rode: run.bat
echo.
pause
exit /b 0
