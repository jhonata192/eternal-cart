@echo off
rem Sobe o servidor online do jogo de kart acessivel (Windows).
rem Uso: run_server.bat [--host ENDERECO] [--port PORTA]
rem Pare com Ctrl+C.
chcp 65001 >nul
cd /d "%~dp0"
echo Iniciando o servidor do jogo de kart acessível...
where python >nul 2>nul
if %errorlevel%==0 (
    python run_server.py %*
) else (
    py run_server.py %*
)
if %errorlevel% neq 0 (
    echo.
    echo O servidor encerrou com erro. Verifique se o Python esta instalado
    echo e se a porta nao esta em uso por outro programa.
    pause
)
