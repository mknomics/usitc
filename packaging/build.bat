@echo off
rem Build EcoPlots: dist\EcoPlots\EcoPlots.exe, then the installer
rem dist\installer\EcoPlots-Setup-VERSION.exe if Inno Setup is installed.
rem   build.bat             build the exe and the installer
rem   build.bat installer   only the installer, from the exe already in dist\EcoPlots
rem Kept free of ( ) blocks on purpose: cmd mis-parses paths like "Program Files (x86)" in them.
setlocal
cd /d "%~dp0.."

rem Use the project's venv (EcoPlots\venv) if there is one, else whatever python is on PATH
set "PY=python"
if exist "..\venv\Scripts\python.exe" set "PY=..\venv\Scripts\python.exe"
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
echo Using %PY%

rem Version comes from ecoplots\__init__.py: bump it there before each release
set "VER="
"%PY%" -c "import ecoplots; print(ecoplots.__version__)" > "%TEMP%\ecoplots_version.txt" 2>nul
set /p VER=<"%TEMP%\ecoplots_version.txt"
if not defined VER echo Could not read the version from ecoplots\__init__.py & goto :error
echo EcoPlots version %VER%

if /i "%~1"=="installer" goto :installer

"%PY%" -m pip install -r requirements.txt -r packaging\requirements-build.txt || goto :error
"%PY%" -m PyInstaller --noconfirm --clean packaging\EcoPlots.spec || goto :error
echo.
echo Built: %CD%\dist\EcoPlots\EcoPlots.exe

:installer
if not exist "dist\EcoPlots\EcoPlots.exe" echo No dist\EcoPlots\EcoPlots.exe yet - run build.bat without "installer" first. & goto :error

rem Find Inno Setup's command-line compiler, ISCC.exe
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC for /f "delims=" %%i in ('where ISCC.exe 2^>nul') do set "ISCC=%%i"
if not defined ISCC goto :no_inno

echo.
echo Using %ISCC%
"%ISCC%" "/DAppVersion=%VER%" packaging\EcoPlots.iss || goto :error
echo.
echo Installer: %CD%\dist\installer\EcoPlots-Setup-%VER%.exe
goto :done

:no_inno
echo.
echo Inno Setup not found, so no installer was made.
echo Install it from https://jrsoftware.org/isdl.php then run:  packaging\build.bat installer
goto :done

:done
echo.
pause
exit /b 0

:error
echo.
echo Build failed - see the messages above.
pause
exit /b 1
