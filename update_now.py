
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
    api = "https://api.github.com/repos/exxmuza/shift-dictation/releases/latest"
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
