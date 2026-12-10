@echo off
REM Stops the voice typing daemon / Останавливает голосовой ввод.
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -match 'voice_typing' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
