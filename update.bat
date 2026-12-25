@echo off
rem Aktualizacja DualSense bridge z GitHuba (git pull + nowe biblioteki). To samo robi przycisk "Aktualizuj" w oknie.
rem Python pelna sciezka, nigdy "python" z PATH / biezacego folderu: ten, ktory zapisal receiver uruchomiony jako
rem administrator (receiver\interpreter.txt, rx_config.INTERPRETER_FILE), a bez niego py.exe z folderu Windows.
setlocal
cd /d "%~dp0"
set "PY="
rem interpreter.txt jest w UTF-8: bez tej strony kodowej sciezka z polskimi literami bylaby nieczytelna
"%SystemRoot%\System32\chcp.com" 65001 >nul
if exist "receiver\interpreter.txt" set /p PY=<"receiver\interpreter.txt"
if defined PY if not exist "%PY%" set "PY="
if not defined PY set "PY=%SystemRoot%\py.exe"
if not exist "%PY%" (
  echo Nie znaleziono Pythona: uruchom raz receiver jako administrator albo zainstaluj Pythona dla wszystkich uzytkownikow.
  pause
  exit /b 1
)
"%PY%" -E -s receiver\rx_update.py
pause
