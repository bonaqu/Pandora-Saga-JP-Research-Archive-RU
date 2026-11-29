@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3.10+ is required. Install from https://www.python.org/downloads/windows/
    pause
    exit /b 1
  )
  set "PY=python"
) else (
  set "PY=py -3"
)
%PY% -c "import sys; assert sys.version_info >= (3,10)" || goto fail
if not exist ".venv-import\Scripts\python.exe" (
  %PY% -m venv .venv-import || goto fail
)
set "P=.venv-import\Scripts\python.exe"
"%P%" -m pip install -r scripts\requirements-import.txt || goto fail
echo.
echo 1. Download notice 6729 and prepare ZIP
echo 2. Download priority official portal pages
echo 3. Download fan sites (bounded batch)
echo 4. Download registry (bounded batch)
echo 5. Download a custom Wayback URL
echo 6. Upload an existing ZIP to a separate PRIVATE repo
echo 7. Recover downloaded files and create ZIP (NO network)
echo 0. Exit
set "MODE="
set /p "MODE=Select [1]: "
if "%MODE%"=="" set "MODE=1"
if "%MODE%"=="0" exit /b 0
if "%MODE%"=="1" "%P%" scripts\import_wayback.py notice
if "%MODE%"=="2" "%P%" scripts\import_wayback.py portal
if "%MODE%"=="3" "%P%" scripts\import_wayback.py fans
if "%MODE%"=="4" "%P%" scripts\import_wayback.py registry
if "%MODE%"=="5" goto custom
if "%MODE%"=="6" goto upload
if "%MODE%"=="7" "%P%" scripts\import_wayback.py recover
if errorlevel 1 goto fail
goto done
:custom
set "URL="
set /p "URL=Paste Wayback URL: "
if not defined URL goto fail
"%P%" scripts\import_wayback.py url "%URL%" || goto fail
goto done
:upload
set "ZIP="
for /f "delims=" %%F in ('dir /b /o-d "raw_import-*.zip" 2^>nul') do if not defined ZIP set "ZIP=%%F"
if not defined ZIP (
  echo No ZIP found. Run option 1 first.
  goto fail
)
echo Latest package: %ZIP%
where gh >nul 2>nul || (
  echo GitHub CLI required. Install from https://cli.github.com/
  goto fail
)
where git >nul 2>nul || (
  echo Git required. Install from https://git-scm.com/download/win
  goto fail
)
gh auth status >nul 2>nul || gh auth login --hostname github.com --web --git-protocol https || goto fail
"%P%" scripts\upload_private_import.py "%ZIP%" || goto fail
goto done
:done
echo.
echo Finished. For download options, attach raw_import-*.zip to ChatGPT.
explorer "%cd%"
pause
exit /b 0
:fail
echo.
echo Operation failed or cancelled. No automatic public upload.
pause
exit /b 1
