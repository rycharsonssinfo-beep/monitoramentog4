@echo off
title Teste da API do TCE - SIM
chcp 65001 >nul
cd /d "%~dp0"
if not exist "sim_api_tce.py" goto extrair
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 (
    py -3 sim_api_tce.py
    goto fim
)
python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 (
    python sim_api_tce.py
    goto fim
)
echo Python nao encontrado neste computador. Use o computador do robo, que ja tem o Python.
goto fim
:extrair
echo Extraia todos os arquivos do ZIP antes de abrir este.
:fim
echo.
pause
