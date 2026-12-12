# -*- coding: utf-8 -*-
"""
Голосовой ввод для Windows — режим «рации».
  - зажали клавишу рации (по умолчанию ЛЕВЫЙ CTRL) и держите ~0.5 сек
    (звуковой сигнал) -> идёт запись
  - говорите по-русски, не отпуская клавишу
  - отпустили -> речь уходит в Groq Whisper, распознанный текст
    вставляется в то поле, где стоит курсор (чат Kimi, код и т.д.)
  - Esc во время записи -> отмена

Клавиша рации выбирается галочкой в меню трей-иконки
(правый клик по микрофону): Shift / Ctrl / Caps Lock.

Защита от случайного срабатывания: если вместе с клавишей рации нажимают
другие клавиши (горячие комбинации), запись НЕ начинается.

Настройки лежат в файле voice_config.json рядом со скриптом.
Лог: voice_typing.log рядом со скриптом.

Запуск без окна: pythonw voice_typing.py
Самопроверка:    python voice_typing.py --self-test
"""
import ctypes
import json
import os
import sys
import time
import uuid
import wave
import winsound
from ctypes import wintypes

FROZEN = getattr(sys, "frozen", False)  # собрано PyInstaller (VoiceTyping.exe)
if FROZEN:
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTALL_DIR = os.path.join(os.environ.get("LOCALAPPDATA", BASE_DIR), "VoiceTyping")
INSTALLED_EXE = os.path.join(INSTALL_DIR, "VoiceTyping.exe")
CONFIG_PATH = os.path.join(BASE_DIR, "voice_config.json")
LOG_PATH = os.path.join(BASE_DIR, "voice_typing.log")
TMP_WAV = os.path.join(BASE_DIR, "_last_recording.wav")

DEFAULT_CONFIG = {
    "groq_api_key": "",          # ключ вида gsk_...
    "model": "whisper-large-v3-turbo",
    "language": "ru",
    "sample_rate": 16000,
    "max_duration_sec": 300,     # авто-остановка записи
    "min_duration_sec": 0.4,     # слишком короткие фразы игнорируем
    "paste_trailing_space": True, # добавлять пробел после текста
    "ptt_key": "LCtrl",            # клавиша рации: зажали - говорите, отпустили - отправка
    "hold_to_start_sec": 0.45    # задержка, чтобы не ловить набор заглавных букв
}

# ------------------------------------------------------------------ утилиты

def log(msg):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg + "\n")
    except Exception:
        pass

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception as e:
        log("config read error: %s; using defaults" % e)
    return cfg

def beep(freq=880, dur=120):
    if MUTED["on"]:
        return
    try:
        winsound.Beep(freq, dur)
    except Exception:
        pass

# Глобальный флажок беззвучного режима: писки не мешают, диктовка работает.
# Переключается пунктом «Отключить звук» в меню трея, запоминается в конфиге.
MUTED = {"on": False}

def beep_ok():
    # ОДИН короткий писк вниз = диктовка вставлена успешно
    beep(500, 90)

def beep_cancel():
    # ДВА писка = запись отменена (Esc или слишком короткая)
    beep(600, 80)
    time.sleep(0.10)
    beep(600, 80)

def beep_err():
    # ТРИ коротких писка = что-то пошло не так (нет сети / Groq недоступен /
    # не распозналось). Один низкий «бульк» больше не используется —
    # его невозможно отличить от обычных сигналов.
    for _ in range(3):
        beep(420, 110)
        time.sleep(0.13)

# ------------------------------------------------------------- микрофон (winmm)

winmm = ctypes.windll.winmm

WAVE_MAPPER = 0xFFFFFFFF
CALLBACK_NULL = 0
WHDR_DONE = 0x00000001

class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]

class WAVEHDR(ctypes.Structure):
    pass

DWORD_PTR = ctypes.c_size_t  # wintypes.DWORD_PTR отсутствует в Python 3.12

WAVEHDR._fields_ = [
    ("lpData", wintypes.LPVOID),
    ("dwBufferLength", wintypes.DWORD),
    ("dwBytesRecorded", wintypes.DWORD),
    ("dwUser", DWORD_PTR),
    ("dwFlags", wintypes.DWORD),
    ("dwLoops", wintypes.DWORD),
    ("lpNext", wintypes.LPVOID),
    ("reserved", DWORD_PTR),
]

NUM_BUFFERS = 4
BUFFER_SIZE = 32000  # байт = 1 секунда при 16 кГц 16 бит моно

class Recorder:
    def __init__(self, sample_rate=16000):
        self.sample_rate = sample_rate
        self.hwi = wintypes.HANDLE()
        fmt = WAVEFORMATEX()
        fmt.wFormatTag = 1  # PCM
        fmt.nChannels = 1
        fmt.nSamplesPerSec = sample_rate
        fmt.wBitsPerSample = 16
        fmt.nBlockAlign = fmt.nChannels * fmt.wBitsPerSample // 8
        fmt.nAvgBytesPerSec = fmt.nSamplesPerSec * fmt.nBlockAlign
        fmt.cbSize = 0
        r = winmm.waveInOpen(ctypes.byref(self.hwi), WAVE_MAPPER, ctypes.byref(fmt),
                             0, 0, CALLBACK_NULL)
        if r != 0:
            raise RuntimeError("waveInOpen failed, code %d (микрофон занят?)" % r)
        self._keep = []
        self.headers = []
        for _ in range(NUM_BUFFERS):
            buf = ctypes.create_string_buffer(BUFFER_SIZE)
            hdr = WAVEHDR()
            hdr.lpData = ctypes.cast(buf, wintypes.LPVOID)
            hdr.dwBufferLength = BUFFER_SIZE
            hdr.dwBytesRecorded = 0
            hdr.dwFlags = 0
            self._keep.append((buf, hdr))
            r = winmm.waveInPrepareHeader(self.hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
            if r != 0:
                raise RuntimeError("waveInPrepareHeader failed, code %d" % r)
            r = winmm.waveInAddBuffer(self.hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
            if r != 0:
                raise RuntimeError("waveInAddBuffer failed, code %d" % r)
            self.headers.append(hdr)

    def start(self):
        r = winmm.waveInStart(self.hwi)
        if r != 0:
            raise RuntimeError("waveInStart failed, code %d" % r)

    def poll_done(self):
        """Забирает готовые буферы, возвращает байты и переставляет буферы в очередь."""
        data = b""
        for buf, hdr in list(self._keep):
            if hdr.dwFlags & WHDR_DONE:
                n = hdr.dwBytesRecorded
                if n:
                    data += ctypes.string_at(hdr.lpData, n)
                winmm.waveInUnprepareHeader(self.hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                hdr.dwBytesRecorded = 0
                hdr.dwFlags = 0
                winmm.waveInPrepareHeader(self.hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                winmm.waveInAddBuffer(self.hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
        return data

    def stop(self):
        winmm.waveInStop(self.hwi)
        winmm.waveInReset(self.hwi)
        final = b""
        for buf, hdr in list(self._keep):
            if hdr.dwBytesRecorded:
                final += ctypes.string_at(hdr.lpData, hdr.dwBytesRecorded)
            winmm.waveInUnprepareHeader(self.hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
        winmm.waveInClose(self.hwi)
        return final

# ------------------------------------------------------------- клавиатура

user32 = ctypes.windll.user32
VK_ESCAPE = 0x1B

# кандидаты на клавишу рации: не печатают символы и почти не задействованы
# в комбинациях; выбирается галочкой в меню трея
PTT_KEYS = {
    "LShift": 0xA0,    # левый Shift
    "LCtrl": 0xA2,     # левый Ctrl
    "CapsLock": 0x14,  # Caps Lock - классика раций (Discord и т.п.)
}
KEY_LABELS = {
    "LShift": "Левый Shift",
    "LCtrl": "Левый Ctrl",
    "CapsLock": "Caps Lock",
}
DEFAULT_PTT = "LCtrl"

def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)

# клавиши, которые означают «набор текста» (если нажаты с Shift - это не диктовка)
COMMON_VKS = ([0x08, 0x09, 0x0D, 0x20,          # Backspace Tab Enter Space
               0x21, 0x22, 0x23, 0x24,          # PgUp PgDn Home End
               0x25, 0x26, 0x27, 0x28,          # стрелки
               0x2D, 0x2E,                      # Ins Del
               0xBA, 0xBB, 0xBC, 0xBD, 0xBE,    # ; : , . /
               0xBF, 0xC0,                      # ? `
               0xDB, 0xDC, 0xDD, 0xDE]          # [ \ ] '
            + list(range(0x30, 0x3A))           # цифры ряда
            + list(range(0x41, 0x5B))           # A-Z
            + list(range(0x60, 0x6A)))          # цифры нумпада

def other_key_down():
    return any(key_down(v) for v in COMMON_VKS)

# ------------------------------------------------------------- буфер обмена и вставка

kernel32 = ctypes.windll.kernel32
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

# важно: без явных подписей 64-битные указатели обрезаются до int -> краш
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]

# окно «Книги жалоб» (чтобы диктовать прямо в него)
FEEDBACK_ROOT = None
FEEDBACK_TEXT = None
FEEDBACK_QUEUE = []  # поток диктовки кладёт, поток окна забирает (опрос each 100ms)
BOOK_HAS_FOCUS = False  # обновляется потоком окна, читается потоком диктовки

def paste_text(text):
    """Вставляет текст в активное окно. Если «Книга жалоб» открыта и в её поле
    стоит курсор (пользователь кликнул в неё) — вставляем напрямую, минуя буфер
    обмена: синтетический Ctrl+V в собственное tkinter-окно не доходит."""
    try:
        if FEEDBACK_ROOT is not None and FEEDBACK_TEXT is not None:
            log("paste: book open, has_focus=%s" % BOOK_HAS_FOCUS)
            if BOOK_HAS_FOCUS:
                FEEDBACK_QUEUE.append(text)
                return "direct"
        else:
            log("paste: book closed (root=%s text=%s)" % (FEEDBACK_ROOT is not None, FEEDBACK_TEXT is not None))
    except Exception as e:
        log("paste direct-check error: %s" % e)
    set_clipboard_text(text)
    time.sleep(0.1)
    press_ctrl_v()
    return "clipboard"

def set_clipboard_text(text):
    data = text.encode("utf-16-le") + b"\x00\x00"
    if not user32.OpenClipboard(None):
        raise RuntimeError("OpenClipboard failed")
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            raise RuntimeError("GlobalAlloc failed")
        p = kernel32.GlobalLock(h)
        if not p:
            kernel32.GlobalFree(h)
            raise RuntimeError("GlobalLock failed")
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            raise RuntimeError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()

KEYEVENTF_KEYUP = 0x0002

def press_ctrl_v():
    VK_CONTROL = 0x11
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(0x56, 0, 0, 0)          # V
    time.sleep(0.03)
    user32.keybd_event(0x56, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.03)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

# ------------------------------------------------------------- трей

from ctypes import WINFUNCTYPE

shell32 = ctypes.windll.shell32

NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04
NIF_SHOWTIP = 0x80
NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
WM_TRAY = 0x8001           # WM_USER + 1
WM_QUIT_ = 0x0012
TIP_TEXT = "Голосовой ввод: зажмите клавишу рации и говорите"

class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", wintypes.LPVOID),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]

class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]

WNDPROC = WINFUNCTYPE(wintypes.LPARAM, wintypes.HWND, wintypes.UINT,
                      wintypes.WPARAM, wintypes.LPARAM)

user32.PeekMessageW.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND,
                                wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DefWindowProcW.restype = wintypes.LPARAM
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [wintypes.HMODULE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HANDLE,
                                   wintypes.HMODULE, wintypes.LPVOID]
user32.RegisterWindowMessageW.restype = wintypes.UINT
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
user32.CreatePopupMenu.restype = wintypes.HANDLE
user32.AppendMenuW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.UINT, wintypes.LPCWSTR]
user32.CheckMenuItem.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.UINT]
user32.TrackPopupMenu.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, wintypes.LPVOID]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.DestroyWindow.argtypes = [wintypes.HWND]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]

class TrayIcon:
    ID_EXIT = 1000
    ID_UPDATE = 1001
    ID_FEEDBACK = 1002
    ID_MUTE = 1003
    ID_KEY_BASE = 2000   # ID клавиш рации = ID_KEY_BASE + индекс в PTT_KEYS

    def __init__(self, icon_path, tip, cfg=None, icon_off_path=None):
        self.want_exit = False
        self.want_update = False
        self.want_feedback = False
        self.tip = tip
        self.cfg = cfg
        MUTED["on"] = bool((cfg or {}).get("muted"))
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        self.hinst = kernel32.GetModuleHandleW(None)
        self._wndproc = WNDPROC(self._on_msg)   # держим ссылку!
        self.hicon = user32.LoadImageW(self.hinst, icon_path, 1, 0, 0, 0x10)
        if not self.hicon:
            raise RuntimeError("не удалось загрузить mic.ico")
        self.hicon_off = 0
        if icon_off_path and os.path.exists(icon_off_path):
            self.hicon_off = user32.LoadImageW(self.hinst, icon_off_path, 1, 0, 0, 0x10)
        class_name = "VoiceTypingTrayW1"
        wc = WNDCLASSW()
        wc.lpfnWndProc = ctypes.cast(self._wndproc, wintypes.LPVOID)
        wc.hInstance = self.hinst
        wc.lpszClassName = class_name
        if not user32.RegisterClassW(ctypes.byref(wc)):
            raise RuntimeError("RegisterClassW failed")
        self.hwnd = user32.CreateWindowExW(0, class_name, "VoiceTypingTray", 0,
                                           0, 0, 0, 0, None, None, self.hinst, None)
        if not self.hwnd:
            raise RuntimeError("CreateWindowExW failed")
        self.taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        self.key_names = list(PTT_KEYS.keys())
        self.menu = user32.CreatePopupMenu()
        user32.AppendMenuW(self.menu, 0x0001, 0, "Клавиша рации (диктовки):")
        cur = (cfg or {}).get("ptt_key", DEFAULT_PTT)
        for i, name in enumerate(self.key_names):
            flags = 0x0008 if name == cur else 0x0000   # MF_CHECKED
            user32.AppendMenuW(self.menu, flags, self.ID_KEY_BASE + i, KEY_LABELS[name])
        user32.AppendMenuW(self.menu, 0x0800, 0, None)          # разделитель
        mute_flags = 0x0008 if MUTED["on"] else 0x0000          # MF_CHECKED
        user32.AppendMenuW(self.menu, mute_flags, self.ID_MUTE, "Отключить звук")
        user32.AppendMenuW(self.menu, 0x0800, 0, None)          # разделитель
        user32.AppendMenuW(self.menu, 0x0000, self.ID_UPDATE, "Обновить программу")
        user32.AppendMenuW(self.menu, 0x0000, self.ID_FEEDBACK, "Книга жалоб и предложений")
        user32.AppendMenuW(self.menu, 0x0000, self.ID_EXIT, "Выход")
        self._add_icon()

    def _select_key(self, idx):
        """Поставить галочку на выбранной клавише и сохранить в конфиг."""
        name = self.key_names[idx]
        if self.cfg is not None:
            self.cfg["ptt_key"] = name
            try:
                with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.cfg, f, ensure_ascii=False, indent=2)
            except Exception as e:
                log("config write error: %s" % e)
        for i in range(len(self.key_names)):
            user32.CheckMenuItem(self.menu, self.ID_KEY_BASE + i,
                                 0x0008 if i == idx else 0x0000)
        log("ptt key set to %s" % name)

    def _toggle_mute(self):
        """Вкл/выкл всех звуков. Галочка + значок с перечёркнутым микрофоном."""
        MUTED["on"] = not MUTED["on"]
        if self.cfg is not None:
            self.cfg["muted"] = MUTED["on"]
            try:
                with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.cfg, f, ensure_ascii=False, indent=2)
            except Exception as e:
                log("config write error: %s" % e)
        user32.CheckMenuItem(self.menu, self.ID_MUTE, 0x0008 if MUTED["on"] else 0x0000)
        self._refresh_icon()
        log("sound %s" % ("off" if MUTED["on"] else "on"))

    def _refresh_icon(self):
        """Сменить значок/подсказку в трее (NIM_MODIFY)."""
        nid = self._nid()
        if MUTED["on"] and self.hicon_off:
            nid.hIcon = self.hicon_off
            nid.szTip = self.tip + " (звук выкл.)"
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def _nid(self):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.hicon
        nid.szTip = self.tip
        return nid

    def _add_icon(self):
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid()))
        if MUTED["on"]:
            self._refresh_icon()

    def remove(self):
        if self.hwnd:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid()))
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

    def _show_menu(self):
        pos = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pos))
        user32.SetForegroundWindow(self.hwnd)
        user32.TrackPopupMenu(self.menu, 0x0002, pos.x, pos.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, 0, 0, 0)

    def _on_msg(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                if lparam == 0x0205:        # WM_RBUTTONUP
                    self._show_menu()
                return 0
            if msg == getattr(self, "taskbar_created", -1):  # перезапуск Проводника
                self._add_icon()
                return 0
            if msg == 0x0111:                # WM_COMMAND
                cmd = wparam & 0xFFFF
                if cmd == self.ID_EXIT:
                    self.want_exit = True
                    return 0
                if cmd == self.ID_UPDATE:
                    self.want_update = True
                    return 0
                if cmd == self.ID_FEEDBACK:
                    self.want_feedback = True
                    return 0
                if cmd == self.ID_MUTE:
                    self._toggle_mute()
                    return 0
                base = self.ID_KEY_BASE
                if base <= cmd < base + len(self.key_names):
                    self._select_key(cmd - base)
                    return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

def pump_messages(tray):
    m = MSG()
    while user32.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
        if m.message == WM_QUIT_:
            tray.want_exit = True
        user32.TranslateMessage(ctypes.byref(m))
        user32.DispatchMessageW(ctypes.byref(m))

# ------------------------------------------------------------- Groq
# Важно: отправка идёт через PowerShell/.NET (Schannel), потому что
# Groq по TLS-отпечатку блокирует запросы из Python/curl (HTTP 403).

import subprocess

def transcribe(cfg, wav_path):
    ps1 = os.path.join(BASE_DIR, "groq_upload.ps1")
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1,
           "-Key", cfg["groq_api_key"], "-WavPath", wav_path,
           "-Model", cfg["model"], "-Lang", cfg["language"]]
    p = subprocess.run(cmd, capture_output=True, timeout=150,
                       creationflags=0x08000000)  # CREATE_NO_WINDOW: без чёрного окна
    out = p.stdout.decode("utf-8", "ignore").strip()
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", "ignore").strip()
        raise RuntimeError("groq upload failed: %s %s" % (out[:400], err[:200]))
    return out

# ------------------------------------------------------------- обновление
# Отдельный воркер: качает последний релиз с GitHub, заменяет файлы
# (конфиг с ключом НЕ трогает) и перезапускает демон. Запускается детачем,
# чтобы пережить остановку родительского демона.

UPDATE_WORKER = r"""
import json, os, subprocess, sys, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "voice_typing.log")

def log(m):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + m + "\n")
    except Exception:
        pass

def main():
    api = "https://api.github.com/repos/exxmuza/DIKTOFON-KIMI/releases/latest"
    try:
        # 1. остановить текущий демон (иначе заменим файлы под работающим процессом)
        pid_file = os.path.join(BASE, "voice_typing.pid")
        try:
            old_pid = int(open(pid_file).read().strip())
            subprocess.run(["taskkill", "/PID", str(old_pid), "/T", "/F"],
                           capture_output=True, creationflags=0x08000000)
            log("update: stopped old daemon pid=%d" % old_pid)
            time.sleep(1)
        except Exception:
            pass
        req = urllib.request.Request(api, headers={"User-Agent": "shift-dictation-updater",
                                                   "Accept": "application/vnd.github+json"})
        rel = json.load(urllib.request.urlopen(req, timeout=30))
        tag = rel.get("tag_name", "?")
        asset = next((a for a in rel.get("assets", []) if a["name"].endswith(".zip")), None)
        if not asset:
            log("update: no zip asset in release %s" % tag)
        else:
            log("update: found release %s, downloading %s" % (tag, asset["name"]))
            zip_path = os.path.join(os.environ["TEMP"], "sd_update.zip")
            req2 = urllib.request.Request(asset["browser_download_url"],
                                          headers={"User-Agent": "shift-dictation-updater"})
            with urllib.request.urlopen(req2, timeout=120) as r, open(zip_path, "wb") as f:
                f.write(r.read())
            import zipfile
            stage = os.path.join(os.environ["TEMP"], "sd_update_stage")
            if os.path.isdir(stage):
                import shutil; shutil.rmtree(stage)
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(stage)
            # папка внутри архива может называться как угодно — берём единственную
            entries = [e for e in os.listdir(stage)
                       if os.path.isdir(os.path.join(stage, e))]
            inner = os.path.join(stage, entries[0]) if entries else stage
            # не трогаем конфиг (ключ!), логи и сам воркер
            keep = {"voice_config.json", "voice_typing.log", "update_now.py"}
            for name in os.listdir(inner):
                if name in keep or name.endswith(".pyc"):
                    continue
                src = os.path.join(inner, name)
                dst = os.path.join(BASE, name)
                if os.path.isfile(src):
                    with open(src, "rb") as f1, open(dst, "wb") as f2:
                        f2.write(f1.read())
            log("update: files replaced, restarting daemon (%s)" % tag)
    except Exception as e:
        log("update failed: %s" % e)
    # перезапуск
    exe = os.path.join(BASE, "VoiceTyping.exe")
    if os.path.exists(exe):
        subprocess.Popen([exe], cwd=BASE, creationflags=0x08000000)

if __name__ == "__main__":
    main()
"""

# ------------------------------------------------------------- книга жалоб
# Окно обратной связи: текст шифруется (Fernet) и уходит в приватный
# репозиторий issue'ом; без токена — складывается в локальную
# зашифрованную «почтовую ящик» feedback_box.json рядом с конфигом.
# Никакой присланный текст никогда не исполняется — это просто текст.

FEEDBACK_REPO = "exxmuza/sd-feedback"
FEEDBACK_TOKEN = ""  # вшивается только в zip релиза при сборке (fine-grained PAT, issues в sd-feedback)

FEEDBACK_KEY = b"C8_YMUNVM9cyJjTncfxR8oQy1DZfn8uzXnqJLkVeHRs="

def sanitize_feedback(text):
    # только обычный текст: выкидываем управляющие символы, ограничиваем длину
    text = "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32)
    return text.strip()[:3000]

def submit_feedback(text):
    from cryptography.fernet import Fernet
    blob = Fernet(FEEDBACK_KEY).encrypt(text.encode("utf-8")).decode("ascii")
    # локальная зашифрованная копия — всегда
    box = os.path.join(BASE_DIR, "feedback_box.json")
    try:
        try:
            items = json.load(open(box, encoding="utf-8"))
        except Exception:
            items = []
        items.append({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "blob": blob})
        with open(box, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
    except Exception as e:
        log("feedback local save error: %s" % e)
    if not FEEDBACK_TOKEN:
        return ("local", None)
    try:
        import urllib.request
        req = urllib.request.Request(
            "https://api.github.com/repos/%s/issues" % FEEDBACK_REPO,
            data=json.dumps({"title": "Жалоба/предложение %s" % time.strftime("%Y-%m-%d %H:%M"),
                             "body": blob, "labels": ["feedback"]}).encode("utf-8"),
            headers={"Authorization": "Bearer %s" % FEEDBACK_TOKEN,
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json",
                     "User-Agent": "shift-dictation-feedback"})
        with urllib.request.urlopen(req, timeout=30) as r:
            issue = json.load(r)
        num = issue.get("number")
        # «ответ разработчика» прямо в книге: человек видит, что сообщение точно дошло
        try:
            req_c = urllib.request.Request(
                "https://api.github.com/repos/%s/issues/%s/comments" % (FEEDBACK_REPO, num),
                data=json.dumps({"body": "🎤 **Принято, спасибо!** Сообщение дошло до разработчика. "
                                         "Ответим здесь или в следующей версии программы."}).encode("utf-8"),
                headers={"Authorization": "Bearer %s" % FEEDBACK_TOKEN,
                         "Accept": "application/vnd.github+json",
                         "Content-Type": "application/json",
                         "User-Agent": "shift-dictation-feedback"})
            with urllib.request.urlopen(req_c, timeout=30) as r:
                r.read()
        except Exception as e:
            log("feedback reply error: %s" % e)
        return ("sent", num)
    except Exception as e:
        log("feedback post error: %s" % e)
        return ("local", None)

def open_feedback_window():
    try:
        import tkinter as tk
        from tkinter import messagebox
    except Exception as e:
        log("feedback window error: %s" % e)
        return
    try:
        root = tk.Tk()
        root.title("Книга жалоб и предложений")
        root.geometry("480x340")
        # окно должно появляться поверх всех, а не прятаться за ними
        root.lift()
        root.attributes("-topmost", True)
        root.after(400, lambda: root.attributes("-topmost", False))
        try:
            root.focus_force()
        except Exception:
            pass
        tk.Label(root, text="Напишите, что не так, чего не хватает или какую кнопку добавить.\n"
                            "Текст зашифруется и попадёт напрямую разработчику.",
                 justify="left", anchor="w").pack(fill="x", padx=10, pady=8)
        # height=8 ОБЯЗАТЕЛЕН: у tk.Text дефолт 24 строки, оно съедает окно
        # и спрессовывает кнопки в 1px
        txt = tk.Text(root, wrap="word", font=("Segoe UI", 10), height=8)
        txt.pack(fill="both", expand=True, padx=10)
        txt.focus_set()
        global FEEDBACK_ROOT, FEEDBACK_TEXT
        FEEDBACK_ROOT, FEEDBACK_TEXT = root, txt
        def _fb_poll():
            global BOOK_HAS_FOCUS
            while FEEDBACK_QUEUE:
                FEEDBACK_TEXT.insert("insert", FEEDBACK_QUEUE.pop(0))
            try:
                BOOK_HAS_FOCUS = root.focus_get() is not None
            except Exception:
                BOOK_HAS_FOCUS = False
            if FEEDBACK_ROOT is not None:
                FEEDBACK_ROOT.after(100, _fb_poll)
        root.after(100, _fb_poll)

        def _fb_on_close():
            global FEEDBACK_ROOT, FEEDBACK_TEXT
            FEEDBACK_QUEUE.clear()
            FEEDBACK_ROOT, FEEDBACK_TEXT = None, None
            root.destroy()
        root.protocol("WM_DELETE_WINDOW", _fb_on_close)

        def send():
            text = sanitize_feedback(txt.get("1.0", "end"))
            if not text:
                messagebox.showinfo("Книга жалоб", "Пусто — напишите хоть пару слов.")
                return
            try:
                mode, num = submit_feedback(text)
                log("feedback %s (#%s): %d chars" % (mode, num, len(text)))
                if mode == "sent":
                    messagebox.showinfo("Книга жалоб",
                                        "🎤 Принято, спасибо!\nВаше сообщение у разработчика, запись №%s." % num)
                else:
                    messagebox.showinfo("Книга жалоб",
                                        "Спасибо! Записано в зашифрованную книгу — разработчик прочитает.")
                root.destroy()
            except Exception as e:
                log("feedback send error: %s" % e)
                messagebox.showerror("Книга жалоб", "Не получилось записать: %s" % e)

        btns = tk.Frame(root)
        btns.pack(fill="x", padx=10, pady=8)
        tk.Button(btns, text="Отправить", command=send, width=14).pack(side="right")
        tk.Button(btns, text="Отмена", command=root.destroy, width=10).pack(side="right", padx=6)
        root.mainloop()
    except Exception as e:
        log("feedback window error: %s" % e)

# ------------------------------------------------------------- exe-режим (PyInstaller)

def ensure_resources():
    """Рядом с exe должны лежать groq_upload.ps1 и mic.ico. В frozen-режиме
    они спрятаны внутри exe — вытаскиваем при первом запуске."""
    if not FROZEN:
        return
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return
    for name in ("groq_upload.ps1", "mic.ico", "mic_off.ico"):
        dst = os.path.join(BASE_DIR, name)
        src_f = os.path.join(meipass, name)
        if not os.path.exists(dst) and os.path.exists(src_f):
            try:
                import shutil
                shutil.copy(src_f, dst)
            except Exception as e:
                log("resource extract error %s: %s" % (name, e))

def installed_here():
    return (FROZEN
            and os.path.normcase(os.path.abspath(sys.executable))
                == os.path.normcase(os.path.abspath(INSTALLED_EXE)))

def ask_key_dialog():
    """Диалог первого запуска: просим ключ Groq. None — пользователь отказался."""
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.title("Shift Dictation — установка")
    root.geometry("470x200")
    root.lift()
    root.attributes("-topmost", True)
    tk.Label(root, text="Нужен бесплатный ключ Groq (распознавание речи):\n"
                        "1. Откройте console.groq.com/keys и войдите\n"
                        "2. Создайте ключ и вставьте его сюда",
             justify="left", anchor="w").pack(fill="x", padx=12, pady=10)
    ent = tk.Entry(root, width=58)
    ent.pack(padx=12)
    ent.focus_set()
    result = {"key": None}
    def ok():
        k = ent.get().strip()
        if not k.startswith("gsk_"):
            messagebox.showwarning("Ключ", "Ключ должен начинаться с gsk_")
            return
        result["key"] = k
        root.destroy()
    def cancel():
        root.destroy()
    row = tk.Frame(root)
    row.pack(fill="x", padx=12, pady=12)
    tk.Button(row, text="Готово", command=ok, width=12).pack(side="right")
    tk.Button(row, text="Отмена", command=cancel, width=10).pack(side="right", padx=8)
    try:
        ent.bind("<Return>", lambda e: ok())
    except Exception:
        pass
    root.mainloop()
    return result["key"]

def write_config(path, key):
    cfg = dict(DEFAULT_CONFIG)
    cfg["groq_api_key"] = key
    cfg["ptt_key"] = "LCtrl"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

def make_startup_shortcut():
    """Ярлык на exe в папке Автозагрузка; старый bat-автозапуск убираем."""
    startup = os.path.join(os.environ.get("APPDATA", ""),
                           "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    if not os.path.isdir(startup):
        return
    old_bat = os.path.join(startup, "VoiceTyping.bat")
    if os.path.exists(old_bat):
        try:
            os.remove(old_bat)
        except Exception:
            pass
    ps = ("$ws=New-Object -ComObject WScript.Shell; "
          "$s=$ws.CreateShortcut('{lnk}'); "
          "$s.TargetPath='{exe}'; $s.WorkingDirectory='{wd}'; $s.Save()").format(
          lnk=os.path.join(startup, "VoiceTyping.lnk"),
          exe=INSTALLED_EXE, wd=INSTALL_DIR)
    import subprocess as sp
    sp.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
           capture_output=True, creationflags=0x08000000)

def self_install():
    """Первый запуск скачанного exe: копируем себя в LocalAppData/VoiceTyping,
    спрашиваем ключ (если конфига ещё нет), ставим автозапуск, стартуем демона."""
    import shutil, subprocess as sp
    try:
        os.makedirs(INSTALL_DIR, exist_ok=True)
        # ВСЕГДА перезаписываем: старый лаунчер/C#-обёртка не должна пережить установку
        shutil.copy(sys.executable, INSTALLED_EXE)
        cfg_path = os.path.join(INSTALL_DIR, "voice_config.json")
        if not os.path.exists(cfg_path):
            key = ask_key_dialog()
            if not key:
                log("install cancelled: no key")
                return
            write_config(cfg_path, key)
        make_startup_shortcut()
        log("self-install done, starting daemon")
        sp.Popen([INSTALLED_EXE], cwd=INSTALL_DIR, close_fds=True,
                 creationflags=0x00000008 | 0x00000200 | 0x08000000)
    except Exception as e:
        log("self-install error: %s" % e)

def do_update_files():
    """Скачать последний релиз и заменить файлы рядом с exe. Конфиг не трогаем."""
    import urllib.request
    api = "https://api.github.com/repos/exxmuza/DIKTOFON-KIMI/releases/latest"
    req = urllib.request.Request(api, headers={"User-Agent": "shift-dictation-updater",
                                               "Accept": "application/vnd.github+json"})
    rel = json.load(urllib.request.urlopen(req, timeout=30))
    tag = rel.get("tag_name", "?")
    asset = next((a for a in rel.get("assets", []) if a["name"].endswith(".zip")), None)
    if not asset:
        raise RuntimeError("no zip asset in release %s" % tag)
    log("update: found release %s, downloading %s" % (tag, asset["name"]))
    zip_path = os.path.join(os.environ["TEMP"], "sd_update.zip")
    req2 = urllib.request.Request(asset["browser_download_url"],
                                  headers={"User-Agent": "shift-dictation-updater"})
    with urllib.request.urlopen(req2, timeout=180) as r, open(zip_path, "wb") as f:
        f.write(r.read())
    import zipfile, shutil
    stage = os.path.join(os.environ["TEMP"], "sd_update_stage")
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(stage)
    entries = [e for e in os.listdir(stage) if os.path.isdir(os.path.join(stage, e))]
    inner = os.path.join(stage, entries[0]) if entries else stage
    keep = {"voice_config.json", "voice_typing.log", "feedback_box.json", "update_now.py"}
    for name in os.listdir(inner):
        if name in keep or name.endswith(".pyc"):
            continue
        src_f = os.path.join(inner, name)
        dst_f = os.path.join(BASE_DIR, name)
        if os.path.isfile(src_f):
            with open(src_f, "rb") as f1, open(dst_f, "wb") as f2:
                f2.write(f1.read())
    log("update: files replaced (%s)" % tag)
    return tag

def update_worker_main():
    """Точка входа --update-worker: запущены из устанавливаемого exe
    (файл заблокирован). Копируем себя в TEMP, перезапускаем оттуда и выходим."""
    import shutil, subprocess as sp
    temp_exe = os.path.join(os.environ["TEMP"], "sd_updater.exe")
    try:
        if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(temp_exe):
            shutil.copy(sys.executable, temp_exe)
            sp.Popen([temp_exe, "--update-do"], cwd=BASE_DIR, close_fds=True,
                     creationflags=0x00000008 | 0x00000200 | 0x08000000)
            return
        # мы — копия из TEMP (--update-do): убиваем работающего демона,
        # иначе его exe занят и замена файлов упадёт с PermissionError
        try:
            pid_file = os.path.join(INSTALL_DIR, "voice_typing.pid")
            old_pid = int(open(pid_file).read().strip())
            subprocess.run(["taskkill", "/PID", str(old_pid), "/T", "/F"],
                           capture_output=True, creationflags=0x08000000)
            log("update: stopped daemon pid=%d" % old_pid)
        except Exception as e:
            log("update: stop daemon skipped: %s" % e)
        time.sleep(2)
        tag = do_update_files()
        sp.Popen([os.path.join(INSTALL_DIR, "VoiceTyping.exe")],
                 cwd=INSTALL_DIR, close_fds=True,
                 creationflags=0x00000008 | 0x00000200 | 0x08000000)
        log("update: daemon restarted (%s)" % tag)
    except Exception as e:
        log("update failed: %s" % e)
        try:
            sp.Popen([os.path.join(INSTALL_DIR, "VoiceTyping.exe")], cwd=INSTALL_DIR,
                     close_fds=True, creationflags=0x00000008 | 0x00000200 | 0x08000000)
        except Exception:
            pass
    # самоудаление временной копии
    try:
        sp.Popen('cmd /c ping 127.0.0.1 -n 4 >nul & del /q "{}"'.format(temp_exe),
                 shell=True, creationflags=0x08000000)
    except Exception:
        pass

def launch_update():
    """Запустить воркера детачем (он обновит файлы и перезапустит демон,
    включая ту копию, которая сейчас работает)."""
    log("update requested")
    if FROZEN:
        subprocess.Popen([sys.executable, "--update-worker"],
                         cwd=BASE_DIR, close_fds=True,
                         creationflags=0x00000008 | 0x00000200 | 0x08000000)
    else:
        worker = os.path.join(BASE_DIR, "update_now.py")
        with open(worker, "w", encoding="utf-8") as f:
            f.write(UPDATE_WORKER)
        subprocess.Popen([sys.executable, worker],
                         cwd=BASE_DIR, close_fds=True,
                         creationflags=0x00000008 | 0x00000200 | 0x08000000)
    beep(1000, 80); time.sleep(0.08); beep(1400, 120)

# ------------------------------------------------------------- запись одной фразы

def ptt_vk(cfg):
    """Виртуальный код клавиши рации из конфига."""
    return PTT_KEYS.get(cfg.get("ptt_key", "LCtrl"), 0xA2)

def record_while_shift_held(cfg):
    """Записывает, пока клавиша рации зажата. Отпускание -> стоп. Esc -> отмена.
    Возвращает путь к WAV или None."""
    vk = ptt_vk(cfg)
    rec = Recorder(cfg["sample_rate"])
    chunks = []
    prev_esc = False
    t0 = time.time()
    cancelled = False
    try:
        rec.start()
        while True:
            chunks.append(rec.poll_done())
            time.sleep(0.05)
            esc = key_down(VK_ESCAPE)
            if esc and not prev_esc:          # Esc -> отмена
                cancelled = True
                break
            prev_esc = esc
            if not key_down(vk):              # отпустили клавишу -> стоп
                break
            if time.time() - t0 > cfg["max_duration_sec"]:
                break
        chunks.append(rec.poll_done())
    finally:
        chunks.append(rec.stop())
    if cancelled:
        return None
    data = b"".join(chunks)
    if len(data) < int(cfg["sample_rate"] * 2 * cfg["min_duration_sec"]):
        return None
    with wave.open(TMP_WAV, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(cfg["sample_rate"])
        w.writeframes(data)
    return TMP_WAV

# ------------------------------------------------------------- основной цикл

def main_loop():
    # страж единственного экземпляра: именованный мьютекс.
    # Второй запуск (двойной клик, гонка автозапуска) молча выходит —
    # иначе две копии диктуют и вставляют текст дважды.
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    mutex = kernel32.CreateMutexW(None, True, "Local\\VoiceTypingSingleInstance")
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        log("another daemon already running, exiting")
        return
    cfg = load_config()
    if not cfg["groq_api_key"]:
        log("groq_api_key не задан в voice_config.json")
        beep_err()
        return
    # файл с PID — нужен переключателю VoiceTyping.exe (taskkill /T убивает всё дерево)
    pid_path = os.path.join(BASE_DIR, "voice_typing.pid")
    with open(pid_path, "w") as f:
        f.write(str(os.getpid()))
    tray = None
    try:
        tray = TrayIcon(os.path.join(BASE_DIR, "mic.ico"), TIP_TEXT, cfg,
                        icon_off_path=os.path.join(BASE_DIR, "mic_off.ico"))
    except Exception as e:
        log("tray error: %s" % e)
    log("daemon started, push-to-talk=%s (hold %.2fs to arm)" % (cfg["ptt_key"], cfg["hold_to_start_sec"]))
    beep(880, 100)  # сигнал «я запущен»
    prev_shift = False
    armed_since = None   # когда Shift зажали (возможное начало диктовки)
    last_other = 0.0     # когда в последний раз нажимали другие клавиши
    try:
        while True:
            time.sleep(0.03)
            if tray is not None:
                pump_messages(tray)
                if tray.want_exit:
                    break
                if tray.want_update:
                    launch_update()
                    break
                if tray.want_feedback:
                    tray.want_feedback = False
                    import threading
                    threading.Thread(target=open_feedback_window, daemon=True).start()
            now = time.time()
            shift = key_down(ptt_vk(cfg))
            other = other_key_down()
            if other:
                last_other = now
            # только что зажали Shift
            if shift and not prev_shift and now - last_other > 0.25:
                armed_since = now
            # режим ожидания: Shift держат, но запись ещё не началась
            if armed_since is not None:
                if not shift or other:
                    armed_since = None          # отпустили быстро или печатают -> отбой
                elif now - armed_since > cfg["hold_to_start_sec"]:
                    armed_since = None
                    beep(1200, 90)              # запись пошла
                    log("recording started")
                    try:
                        wav = record_while_shift_held(cfg)
                    except Exception as e:
                        log("record error: %s" % e)
                        beep_err()
                        wav = None
                    if wav is None:
                        log("recording cancelled/too short")
                        beep_cancel()
                    else:
                        beep(700, 90)           # отправка
                        text = None
                        try:
                            t0 = time.time()
                            text = transcribe(cfg, wav)
                            log("transcribed in %.1fs: %s" % (time.time() - t0, text[:200]))
                        except Exception as e:
                            log("transcribe error: %s" % e)
                        if not text:
                            beep_err()          # три писка: сеть/Groq/пустой результат
                        else:
                            if cfg["paste_trailing_space"]:
                                text += " "
                            try:
                                time.sleep(0.15)
                                how = paste_text(text)
                                beep_ok()
                                log("pasted via %s" % how)
                            except Exception as e:
                                log("paste error: %s" % e)
                                beep_err()
            prev_shift = shift
    finally:
        if tray is not None:
            tray.remove()
        if os.path.exists(pid_path):
            os.remove(pid_path)
        log("daemon stopped")

def self_test():
    cfg = load_config()
    print("config:", {k: (v[:12] + "..." if k == "groq_api_key" and v else v) for k, v in cfg.items()})
    print("recording 3 seconds...")
    rec = Recorder(cfg["sample_rate"])
    chunks = []
    rec.start()
    t0 = time.time()
    while time.time() - t0 < 3.0:
        chunks.append(rec.poll_done())
        time.sleep(0.05)
    chunks.append(rec.stop())
    data = b"".join(chunks)
    print("recorded bytes:", len(data))
    if len(data) < 30000:
        print("WARNING: очень тихо или микрофон не тот")
    with wave.open(TMP_WAV, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(cfg["sample_rate"]); w.writeframes(data)
    if cfg["groq_api_key"]:
        print("sending to Groq...")
        try:
            text = transcribe(cfg, TMP_WAV)
            print("RECOGNIZED:", text)
        except Exception as e:
            print("transcribe error:", e)
    else:
        print("groq_api_key не задан, пропускаю распознавание")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif FROZEN and ("--update-worker" in sys.argv or "--update-do" in sys.argv):
        if "--update-do" in sys.argv:
            # временная копия (TEMP\sd_updater.exe) обновляет УСТАНОВЛЕННУЮ папку
            BASE_DIR = INSTALL_DIR
            CONFIG_PATH = os.path.join(BASE_DIR, "voice_config.json")
            LOG_PATH = os.path.join(BASE_DIR, "voice_typing.log")
        update_worker_main()
    elif FROZEN and not installed_here():
        self_install()
    else:
        if FROZEN:
            ensure_resources()
        main_loop()
