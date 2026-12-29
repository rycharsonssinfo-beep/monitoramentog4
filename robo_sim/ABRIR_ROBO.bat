@echo off
rem Abre o robo do SIM. Se ele ja estiver ligado, so mostra a janela.
where pyw >nul 2>nul && (start "" pyw -3 "%~dp0robo.py" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0robo.py" & exit /b)
echo Python nao encontrado neste computador. Instale o Python 3 e tente de novo.
pause
