@echo off
rem Sets up and runs ReliefNet on Windows. Options are in scripts\start.py.
setlocal
cd /d "%~dp0"

set "UV_VERSION=0.14.0"
set "RELIEFNET_UV=%CD%\.tools\uv-%UV_VERSION%\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%CD%\.tools\python"
set "UV_PYTHON_PREFERENCE=system"
set "UV_NO_CONFIG=1"
set "VIRTUAL_ENV="
set "PYTHONHOME="
set "PYTHONPATH="

rem Look for uv first: a missing program in a pipe would end this script.
set "UV_FOUND="
for %%U in (uv.exe) do set "UV_FOUND=%%~$PATH:U"
if not defined UV_FOUND goto own_uv
uv pip install --help 2>nul | findstr /c:"--torch-backend" >nul
if errorlevel 1 goto own_uv
set "RELIEFNET_UV=%UV_FOUND%"
goto run

:own_uv
if exist "%RELIEFNET_UV%" goto run
echo Getting ready. The first run can take a few minutes.
set "UV_INSTALL_DIR=%CD%\.tools\uv-%UV_VERSION%"
set "UV_NO_MODIFY_PATH=1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; Invoke-RestMethod https://astral.sh/uv/%UV_VERSION%/install.ps1 | Invoke-Expression"
if not exist "%RELIEFNET_UV%" (
  echo Could not download the setup tool. Check your internet connection, then run this again.
  if not defined CI pause
  exit /b 1
)

:run
"%RELIEFNET_UV%" run --quiet --no-project --python ">=3.12,<3.15" scripts\start.py %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" if not defined CI pause
exit /b %RESULT%
