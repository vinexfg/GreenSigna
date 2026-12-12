@echo off
setlocal
cd /d "%~dp0"

set "PY=%~dp0.venv\Scripts\python.exe"

if not exist "%PY%" (
  echo O Python do projeto nao foi encontrado.
  echo Crie o ambiente com: py -m venv .venv
  pause
  exit /b 1
)

echo Abrindo o Green Signal. Tres janelas vao aparecer.
echo Painel, Worker e API de demo. Nao feche as janelas durante a apresentacao.

start "Green Signal - Painel" cmd /k "%PY% manage.py runserver 127.0.0.1:8000"
start "Green Signal - Worker" cmd /k "%PY% manage.py run_monitor_worker"
start "Green Signal - API de demo" cmd /k "%PY% manage.py run_demo_service"

timeout /t 5 /nobreak >nul
start "" http://127.0.0.1:8000/entrar/

echo.
echo Se o navegador nao abrir, digite: http://127.0.0.1:8000/entrar/
echo Codigo de acesso: o PIN do usuario demo, definido em Configuracoes.
echo Para encerrar tudo, feche as tres janelas pretas.
timeout /t 8 /nobreak >nul
endlocal
