@echo off
rem Sobe o servidor online do jogo de kart acessivel (Windows).
rem Uso: run_server.bat [--host ENDERECO] [--port PORTA]
rem Pare com Ctrl+C. Prefere o Python do ambiente virtual (.venv).
cd /d "%~dp0"
echo Iniciando o servidor do jogo de kart acessivel...
if exist ".venv\Scripts\python.exe" goto venv
where python >nul 2>nul
if not errorlevel 1 goto python
goto py
:venv
".venv\Scripts\python.exe" run_server.py %*
goto done
:python
python run_server.py %*
goto done
:py
py run_server.py %*
:done
if errorlevel 1 (
    echo.
    echo O servidor encerrou com erro. Verifique se o Python esta instalado
    echo e se a porta nao esta em uso por outro programa.
    pause
)
