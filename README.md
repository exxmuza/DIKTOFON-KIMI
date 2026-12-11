# Shift Dictation — русский голосовой ввод для Kimi и любых программ Windows

**Не можете нормально диктовать Kimi на русском? Встроенный микрофон Kimi не понимает русскую речь?**
Это известная проблема: кнопка микрофона Kimi использует браузерный механизм распознавания (Web Speech API), который с русским работает плохо или не работает вовсе. Готовых плагинов для русского голосового ввода в Kimi не существует.

**Вот проверенное решение. Работает.**

Зажимаете **клавишу рации** (по умолчанию **левый Ctrl**, выбирается галочкой в меню трея) — говорите по-русски — отпускаете — распознанный текст **вставляется туда, где стоит курсор**: в чат Kimi, в код, в любую программу Windows. Распознавание — модель **Whisper (whisper-large-v3-turbo) через бесплатный API Groq**: дословно понимает русскую речь, 2–8 секунд на фразу, работает со сложными техническими текстами.

Проверено в бою: диктовка технических заданий в Kimi часы напролёт.

## Как это выглядит

```
Курсор в поле чата Kimi
   ↓  зажать КЛАВИШУ РАЦИИ — по умолчанию ЛЕВЫЙ CTRL (~0.5 с, писк)
говорите: «создай скрипт, который чистит временные файлы»
   ↓  отпустить клавишу
В поле появляется: создай скрипт, который чистит временные файлы 
```

**Клавиша рации выбирается без перезапуска**: правый клик по значку микрофона в трее → галочкой отмечаете одну из трёх:
левый **Shift**, левый **Ctrl**, **Caps Lock**.
Выбор сохраняется в конфиг сразу.

## Возможности

- 🎙 **Push-to-talk «как рация»**: клавишу зажали — записываете, отпустили — текст вставлен. Одна кнопка, никаких окон. Клавиша выбирается в меню трея: Shift, Ctrl или Caps Lock.
- 🇷🇺 **Отличный русский из коробки** (Whisper large-v3-turbo, язык задаётся в конфиге — подойдёт любой из 99 языков).
- 🪟 **Работает в ЛЮБОЙ программе Windows**: Kimi, браузеры, Telegram, Word, VS Code, PyCharm, блокнот, формы на сайтах.
- 🚀 **Автозапуск с Windows**, значок в системном трее (правый клик → «Выход»).
- 📖 **Книга жалоб и предложений**: правый клик по значку в трее → напишите, что не так или какую кнопку добавить → текст зашифруется и уйдёт разработчику.
- 🔒 Ключ API хранится только локально, в вашем конфиге. Аудио отправляется в Groq (см. раздел «Приватность»).
- 🧠 Защита от случайного срабатывания: если вместе с клавишей рации нажимают другие клавиши (горячие комбинации, набор текста), запись не начинается.
- ⛔ Esc во время записи — отмена.

## Требования

- Windows 10 / 11 (64-bit)
- Микрофон
- Python 3.10+ — [python.org](https://python.org) (при установке отметьте **«Add python.exe to PATH»**)
- Бесплатный API-ключ Groq — [console.groq.com/keys](https://console.groq.com/keys) (регистрация 2 минуты, карта не нужна; бесплатного лимита хватает с огромным запасом)

## Установка

1. Скачайте и распакуйте архив (Code → Download ZIP).
2. Запустите **`install.bat`** → вставьте ключ `gsk_...` с [console.groq.com/keys](https://console.groq.com/keys).
3. Всё: программа установлена, настроен автозапуск, запущена самопроверка.

Ручной запуск без установщика: `start-voice-typing.bat`. Остановка: `stop-voice-typing.bat`.

## Настройка (`%LOCALAPPDATA%\VoiceTyping\voice_config.json`)

| Параметр | По умолчанию | Описание |
|---|---|---|
| `groq_api_key` | — | ваш ключ gsk_... |
| `model` | `whisper-large-v3-turbo` | `whisper-large-v3` — чуть точнее, медленнее |
| `language` | `ru` | код языка ISO 639-1 |
| `hold_to_start_sec` | `0.45` | сколько держать клавишу до начала записи |
| `ptt_key` | `LCtrl` | клавиша рации (удобнее менять галочкой в меню трея): `LShift`, `LCtrl`, `CapsLock` |
| `paste_trailing_space` | `true` | добавлять пробел после вставленного текста |

## Установка как плагин Kimi Work

Репозиторий содержит манифест Kimi-плагина. Попросите Kimi Work:

> «Установи плагин с GitHub: https://github.com/exxmuza/shift-dictation и настрой голосовой ввод»

— или зарегистрируйте вручную:

```
kimi-daimon kimi-plugin register-personal <папка репозитория> --share-dir "%APPDATA%\kimi-desktop\daimon-share"
```

Затем в клиенте Kimi: Плагины → вкладка «个人/Personal» → установить «shift-dictation».

## Удаление

1. Правый клик по значку в трее → «Выход» (или `stop-voice-typing.bat`).
2. Удалите файл автозапуска: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\VoiceTyping.bat`.
3. Удалите папку `%LOCALAPPDATA%\VoiceTyping`.

## Приватность и безопасность

- Аудио-фрагменты отправляются в API Groq для распознавания (как в любом облачном сервисе диктовки). Не диктуйте пароли и секреты.
- Ключ Groq хранится только в вашем локальном `voice_config.json` и никуда, кроме api.groq.com, не передаётся.
- Программа не собирает телеметрию, не имеет сетевых endpoints, весь код открыт — аудируйте.

## Устранение неполадок

| Симптом | Решение |
|---|---|
| Нет писка при зажатии клавиши | Убедитесь, что программа запущена (значок в трее). Увеличьте `hold_to_start_sec` до 0.6 |
| Писк есть, текста нет | Проверьте `voice_typing.log` в `%LOCALAPPDATA%\VoiceTyping` — там причина |
| «Python не найден» | Переустановите Python с галочкой «Add to PATH» или пропишите полный путь к pythonw в `start-voice-typing.bat` |
| Ошибки 403 от Groq | Ключ неверен или отозван; создайте новый на console.groq.com/keys |
| Вставка не проходит в программе «от администратора» | Ограничение безопасности Windows (UIPI) — запускайте обе программы с одинаковым уровнем прав |
| А под macOS / Linux? | Нет, только Windows 10/11 (64-bit). Программа сшита с внутренностями Windows: перехват клавиши рации, трей, буфер обмена, автозапуск. Порт под Mac — это отдельная переделка, не «скачать и запустить» |
| Срабатывает на набор заглавных букв | Не должно: запись начинается только при удержании клавиши одной, без других клавиш, ≥ 0.45 с. Если мешает — смените клавишу в меню трея (например, на левый Ctrl или Caps Lock) |

## Технические детали

- `voice_typing.py` — демон на чистом Python (stdlib + ctypes): запись через `winmm.waveIn`, горячая клавиша через `GetAsyncKeyState`, буфер обмена и вставка через Win32 API, значок трея через `Shell_NotifyIcon`. Без сторонних pip-зависимостей.
- `groq_upload.ps1` — отправка аудио через .NET/Schannel: обход блокировки Groq по TLS-отпечатку (Python-urllib/curl получают HTTP 403 с некоторых сетей).
- Whisper отлично справляется с русской речью, терминами и именами собственными.

---

## English

**Kimi's built-in microphone doesn't understand Russian?** Its speech recognition is the browser Web Speech API — weak/nonexistent Russian support, and no plugin fixes that. **Shift Dictation is a proven workaround.**

Hold the **push-to-talk key** (default **Left Ctrl**; pick any of 3 in the tray menu: Shift / Ctrl / Caps Lock) → speak Russian → release → the transcript is pasted at the cursor in **any Windows app** (Kimi chat, browsers, VS Code, Word, Telegram). Powered by **Whisper large-v3-turbo via Groq's free API** — 2–8 s per phrase, excellent Russian accuracy.

**Install:** install Python 3.10+ (check "Add to PATH") → get a free key at [console.groq.com/keys](https://console.groq.com/keys) → run `install.bat` → paste the key. Autostarts with Windows, tray icon included, any language configurable.

---

License: MIT · Issues и PR приветствуются
