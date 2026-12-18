@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo == Tradutor de Legendas - instalacao ==

where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente Python...
    %PY% -m venv .venv || (echo ERRO: instale o Python 3.10+ em python.org & pause & exit /b 1)
)
echo Instalando/atualizando dependencias...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements.txt || (echo ERRO na instalacao & pause & exit /b 1)

echo.
choice /C SN /M "Criar atalho na area de trabalho"
if errorlevel 2 goto sem_atalho
".venv\Scripts\python.exe" tradutor.pyw --criar-atalho
:sem_atalho

echo.
echo Pronto! Abra o programa pelo atalho na area de trabalho ou com "iniciar.bat".
echo Na primeira vez ele oferece instalar o Ollama e baixar o modelo de traducao.
pause
