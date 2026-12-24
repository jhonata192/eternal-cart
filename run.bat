@echo off
rem Eternal Cart - inicia o cliente no Windows.
rem Uso: run.bat [argumentos opcionais repassados ao main.py]
setlocal

rem Vai para a pasta deste script, para funcionar de qualquer diretorio.
cd /d "%~dp0"

rem Prefere o Python do ambiente virtual criado pelo install.bat.
set "PYTHON="
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
if not defined PYTHON (
    where py >nul 2>nul && set "PYTHON=py"
)
if not defined PYTHON (
    where python >nul 2>nul && set "PYTHON=python"
)
if not defined PYTHON (
    echo Erro: Python nao encontrado neste computador.
    echo Instale o Python 3.10 ou mais novo de https://www.python.org
    echo marcando a opcao "Add python.exe to PATH" durante a instalacao.
    echo Depois rode o install.bat e tente de novo.
    pause
    exit /b 1
)

rem Confere se o pygame esta disponivel antes de abrir o jogo.
"%PYTHON%" -c "import pygame" >nul 2>nul
if errorlevel 1 (
    echo Erro: a biblioteca pygame nao esta instalada.
    echo Rode o instalador primeiro: install.bat
    echo Depois inicie o jogo com: run.bat
    pause
    exit /b 1
)

if not exist "main.py" (
    echo Erro: arquivo main.py nao encontrado nesta pasta.
    echo Confira se voce esta na pasta completa do Eternal Cart.
    pause
    exit /b 1
)

echo Iniciando o Eternal Cart...
"%PYTHON%" main.py %*
set "CODIGO=%ERRORLEVEL%"

if not "%CODIGO%"=="0" (
    echo.
    echo O jogo terminou com erro, codigo %CODIGO%.
    echo Se o problema continuar, veja a secao "Solucao de problemas" do README.md.
    pause
)
exit /b %CODIGO%
