@echo off
REM Voice typing: hold LEFT Shift to dictate, release to insert text.
REM Голосовой ввод: зажмите левый Shift и говорите, отпустите - текст вставится.
set "HERE=%~dp0"
set "PYW="
for /f "delims=" %%i in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%i"
if not defined PYW if exist "%LOCALAPPDATA%\Programs\Python" (
  for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python*") do (
    if not defined PYW if exist "%%d\pythonw.exe" set "PYW=%%d\pythonw.exe"
  )
)
if not defined PYW (
  echo [VoiceTyping] Python not found / Python не найден.
  echo Install Python 3.10+ from https://python.org ^(check "Add python.exe to PATH"^).
  echo Установите Python 3.10+ с https://python.org ^(отметьте "Add python.exe to PATH"^).
  pause
  exit /b 1
)
start "" "%PYW%" "%HERE%voice_typing.py"
