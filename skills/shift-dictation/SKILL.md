# Shift Dictation — установка русского голосового ввода (Windows)

Этот навык устанавливает и настраивает на компьютере пользователя Windows программу
**Shift Dictation**: диктовку «как рация» — зажать левый Shift, говорить по-русски,
отпустить Shift — текст вставляется в активное поле (чат Kimi, код, любая программа).
Распознавание: Whisper large-v3-turbo через бесплатный API Groq.

## Когда использовать

Пользователь говорит, что:
- встроенный микрофон Kimi не понимает русскую речь;
- хочет диктовать текст голосом в Kimi / код / документы;
- просит установить «плагин голосового ввода» / «русификатор диктовки».

## Что делает установка

1. Копирует файлы программы в `%LOCALAPPDATA%\VoiceTyping\`.
2. Просит у пользователя бесплатный ключ Groq (`gsk_...`) — с https://console.groq.com/keys.
   НИКОГДА не выдумывайте ключ и не подставляйте свой. Без ключа установка невозможна.
3. Прописывает автозапуск (папка Startup) — программа стартует с Windows.
4. Запускает самопроверку записи с микрофона.
5. Сообщает пользователю, как пользоваться: левый Shift ~0.5 с (писк) → говорить →
   отпустить Shift → текст в поле. Esc отменяет запись. Правый клик по значку в трее → «Выход».

## Пошагово (выполняйте в Bash/PowerShell на машине пользователя)

Репозиторий плагина уже на диске — путь к нему в `${KIMI_SKILL_DIR}` (поднимитесь на 2 уровня).
Если установка производится из релиз-архива, сначала скачайте и распакуйте его.

```bat
install.bat
```

или вручную (без диалога):

```bat
install.bat gsk_ключ_пользователя
```

Для не-интерактивной установки вместо install.bat выполните:

1. `mkdir %LOCALAPPDATA%\VoiceTyping` и скопируйте туда `voice_typing.py`, `groq_upload.ps1`, `mic.ico`, `start-voice-typing.bat`, `stop-voice-typing.bat`.
2. Создайте `%LOCALAPPDATA%\VoiceTyping\voice_config.json` с ключом пользователя (шаблон — `voice_config.example.json` в репозитории).
3. Скопируйте `start-voice-typing.bat` в `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\VoiceTyping.bat`.
4. Запустите `python %LOCALAPPDATA%\VoiceTyping\voice_typing.py --self-test` — должно записать 3 с и распознать.

## Проверка после установки

- Процесс жив: `Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object CommandLine -match voice_typing`
- Лог: `%LOCALAPPDATA%\VoiceTyping\voice_typing.log` — последние строки должны содержать
  `daemon started` без `tray error`/`record error`/`transcribe error`.
- Функционально: попросите пользователя зажать левый Shift, сказать фразу, отпустить —
  текст должен появиться в поле ввода.

## Типичные проблемы (и ответы)

| Проблема | Решение |
|---|---|
| `Python not found` | Python 3.10+ не в PATH → установите с python.org, галочка «Add to PATH», или пропишите полный путь к `pythonw.exe` в `start-voice-typing.bat` |
| 403 от Groq | Ключ неверный/отозван; Python/curl напрямую получают 403 по TLS-отпечатку — программа шлёт через PowerShell/.NET (Schannel), это уже учтено |
| Shift не реагирует | Проверьте, что демон запущен (pid-файл `voice_typing.pid`); увеличьте `hold_to_start_sec` до 0.6 |
| Вставка не проходит в elevated-приложение | Ограничение UIPI Windows — одинаковые права у обеих программ |

## Ограничения (честно сообщайте пользователю)

- Windows only (winmm/Win32 API).
- Аудио уходит в облако Groq — не диктовать секреты.
- Поля паролей не принимают вставку (защита Windows).
- Это НЕ модификация кнопки микрофона Kimi изнутри (технически невозможно) — рядовая
  программа-диктовщик, вставляющая текст в любое поле, включая чат Kimi.

## Файлы

- `voice_typing.py` — демон: запись (winmm), клавиша (GetAsyncKeyState), трей, буфер обмена, вставка.
- `groq_upload.ps1` — загрузка аудио в Groq через .NET (Schannel).
- `install.bat`, `start-voice-typing.bat`, `stop-voice-typing.bat` — установка и управление.
- `VoiceTyping.cs` — опциональный лаунчер с иконкой (компилируется csc, если есть .NET Framework).
