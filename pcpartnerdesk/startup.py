"""按用户注册桌面登录入口，不修改系统服务。"""

import os
import subprocess
import sys
from pathlib import Path


def launch_args(option):
    if getattr(sys, "frozen", False):
        return [sys.executable, option]
    return [sys.executable, "-m", "pcpartnerdesk", option]


def autostart(enabled):
    args = launch_args("--tray")
    if os.name == "nt":
        import winreg

        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as entry:
            if enabled:
                winreg.SetValueEx(
                    entry, "PcPartnerDesk", 0, winreg.REG_SZ, subprocess.list2cmdline(args)
                )
            else:
                try:
                    winreg.DeleteValue(entry, "PcPartnerDesk")
                except FileNotFoundError:
                    pass
        return
    root = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
    entry = root / "autostart/PcPartnerDesk.desktop"
    if not enabled:
        entry.unlink(missing_ok=True)
        return
    entry.parent.mkdir(exist_ok=True, parents=True)
    argline = " ".join(
        '"'
        + arg.replace("%", "%%")
        .replace("\\", "\\\\")
        .replace('"', r"\"")
        .replace("$", r"\$")
        .replace("`", r"\`")
        + '"'
        for arg in args
    )
    entry.write_text(
        "[Desktop Entry]\nType=Application\nName=电脑桌面伴侣\n"
        f"Exec={argline}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n",
        encoding="utf-8",
    )
