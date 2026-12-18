@echo off
REM Gera o KIRA.exe na raiz do projeto.
setlocal
cd /d "%~dp0.."
set ROOT=%CD%

echo [1/3] Compilando o frontend...
pushd frontend
call npm ci || goto :error
call npm run build || goto :error
popd

echo [2/3] Instalando dependencias Python...
python -m pip install -r backend\requirements-dev.txt || goto :error

echo [3/3] Gerando o executavel...
python -m PyInstaller ^
  --noconfirm ^
  --onefile ^
  --windowed ^
  --name KIRA ^
  --distpath "%ROOT%" ^
  --workpath "%ROOT%\build" ^
  --specpath "%ROOT%\build" ^
  --paths "%ROOT%\backend" ^
  --icon "%ROOT%\backend\assets\icon.ico" ^
  --add-data "%ROOT%\backend\assets\icon.ico;assets" ^
  --add-data "%ROOT%\frontend\dist;frontend\dist" ^
  --collect-submodules mutagen ^
  --collect-submodules winrt ^
  --collect-submodules comtypes ^
  --collect-submodules pycaw ^
  --hidden-import websocket ^
  --hidden-import pystray._win32 ^
  "%ROOT%\backend\main.py" || goto :error

echo.
echo Pronto: KIRA.exe
exit /b 0

:error
echo.
echo Falha no build.
exit /b 1
