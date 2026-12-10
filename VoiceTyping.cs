using System;
using System.Diagnostics;
using System.IO;

// Лаунчер голосового ввода (необязательный компонент):
// если демон уже работает - ничего не делает, иначе запускает voice_typing.py через pythonw.
// Компиляция (необязательно, нужен .NET Framework):
//   C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe -nologo -target:exe -platform:anycpu -win32icon:mic.ico -out:VoiceTyping.exe VoiceTyping.cs
class VoiceTypingLauncher {
    static string FindPythonW() {
        try {
            ProcessStartInfo psi = new ProcessStartInfo("where.exe", "pythonw") {
                RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true
            };
            using (Process where = Process.Start(psi)) {
                string line = where.StandardOutput.ReadLine();
                where.WaitForExit();
                if (!string.IsNullOrEmpty(line) && File.Exists(line.Trim()))
                    return line.Trim();
            }
        } catch { }
        try {
            string root = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs", "Python");
            if (Directory.Exists(root)) {
                foreach (string d in Directory.GetDirectories(root, "Python*")) {
                    string p = Path.Combine(d, "pythonw.exe");
                    if (File.Exists(p)) return p;
                }
            }
        } catch { }
        return "pythonw"; // надеемся, что pythonw в PATH
    }

    static void Main() {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string pidFile = Path.Combine(dir, "voice_typing.pid");
        if (File.Exists(pidFile)) {
            int pid;
            if (int.TryParse(File.ReadAllText(pidFile).Trim(), out pid)) {
                try {
                    Process p = Process.GetProcessById(pid);
                    if (p.ProcessName.ToLowerInvariant().StartsWith("python")) {
                        return; // уже работает - выходим
                    }
                } catch { }
            }
            try { File.Delete(pidFile); } catch { }
        }
        string pyw = FindPythonW();
        if (File.Exists(pyw)) {
            Process.Start(new ProcessStartInfo {
                FileName = pyw,
                Arguments = "\"" + Path.Combine(dir, "voice_typing.py") + "\"",
                WorkingDirectory = dir,
                UseShellExecute = false,
                CreateNoWindow = true
            });
        } else {
            Process.Start(new ProcessStartInfo {
                FileName = "pythonw",
                Arguments = "\"" + Path.Combine(dir, "voice_typing.py") + "\"",
                WorkingDirectory = dir,
                UseShellExecute = true
            });
        }
    }
}
