@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHON=.venv\Scripts\python.exe"
if exist "runtime\python.exe" (
    set "PYTHON=runtime\python.exe"
    set "MAAFW_BINARY_PATH=%CD%\maafw"
    set "PATH=%CD%\runtime;%CD%\maafw;%PATH%"
)
if not exist "%PYTHON%" (
    echo Use the Windows x64 package or install requirements.txt in .venv first.
    popd
    exit /b 1
)
"%PYTHON%" -X utf8 -u -m src %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
