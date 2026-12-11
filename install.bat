@echo off
REM Shift Dictation - installer / установщик.
REM Usage: install.bat [gsk_your_key]  (key is optional; you will be prompted)
setlocal
set "HERE=%~dp0"
set "DST=%LOCALAPPDATA%\VoiceTyping"
echo === Shift Dictation: install / установка ===
if not exist "%DST%" mkdir "%DST%" >nul
copy /y "%HERE%voice_typing.py" "%DST%\" >nul
copy /y "%HERE%groq_upload.ps1" "%DST%\" >nul
copy /y "%HERE%mic.ico" "%DST%\" >nul
copy /y "%HERE%start-voice-typing.bat" "%DST%\" >nul
copy /y "%HERE%stop-voice-typing.bat" "%DST%\" >nul
if exist "%HERE%VoiceTyping.exe" copy /y "%HERE%VoiceTyping.exe" "%DST%\" >nul

set "KEY=%~1"
if not defined KEY (
  echo.
  echo Get a FREE Groq API key at / Бесплатный ключ Groq: https://console.groq.com/keys
  set /p KEY="Paste your key (gsk_...) / Вставьте ключ (gsk_...): "
)
if not defined KEY (echo ERROR: key is required / ключ обязателен & pause & exit /b 1)
(
  echo {
  echo   "groq_api_key": "%KEY%",
  echo   "model": "whisper-large-v3-turbo",
  echo   "language": "ru",
  echo   "ptt_key": "LShift",
  echo   "hold_to_start_sec": 0.45,
  echo   "paste_trailing_space": true
  echo }
) > "%DST%\voice_config.json"

copy /y "%DST%\start-voice-typing.bat" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\VoiceTyping.bat" >nul

echo.
echo === Self-test / самопроверка ===
where python >nul 2>nul
if %errorlevel%==0 (
  python "%DST%\voice_typing.py" --self-test
) else (
  echo python not in PATH, skipping self-test / python не в PATH, пропуск самопроверки
)

echo.
echo === Done / Готово ===
echo Files: %DST%
echo The app starts with Windows / Автозапуск при входе в Windows настроен.
echo Usage: hold LEFT Shift ~0.5s - speak - release Shift.
echo Использование: зажмите левый Shift ~0.5 с - говорите - отпустите Shift.
pause
