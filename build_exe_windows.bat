@echo off
setlocal
cd /d "%~dp0"

set "PY=.venv-build\Scripts\python.exe"

rem Reuse libraries that are already installed, so nothing is downloaded.
if exist "%PY%" (
    "%PY%" -c "import openpyxl, ezdxf, PIL, PyInstaller" 2>nul
    if not errorlevel 1 goto :build
)

if not exist .venv-build (
    py -m venv .venv-build
)
set "PY=.venv-build\Scripts\python.exe"
if not exist "%PY%" goto :fail

"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

:build
"%PY%" -m PyInstaller --noconfirm --clean SurveyRawDataPro.spec
if errorlevel 1 goto :fail

if not exist dist\SurveyRawDataPro\SurveyRawDataPro.exe goto :fail_missing

echo.
echo Build completed successfully.
echo EXE path: %cd%\dist\SurveyRawDataPro\SurveyRawDataPro.exe
pause
endlocal
exit /b 0

:fail_missing
echo.
echo Build did not produce the EXE file.
pause
endlocal
exit /b 1

:fail
echo.
echo Build failed. Review the messages above.
pause
endlocal
exit /b 1
