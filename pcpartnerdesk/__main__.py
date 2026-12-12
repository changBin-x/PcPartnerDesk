"""托盘、后台、窗口和一次性诊断共用同一安装入口。"""

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import time

from . import ipc, startup
from .config import Config, home


def run(options):
    from .service import Service

    config = Config()
    service = Service(config)
    if (
        not options.headless
        and config.data.get("imported")
        and not config.data.get("startup_migrated")
    ):
        try:
            startup.autostart(config.data["autostart"])
            config.data["startup_migrated"] = True
            config.save()
        except OSError:
            service.net.issues.append("自启动迁移未完成，请在设置中重新选择")
    service.start()
    signal.signal(signal.SIGTERM, lambda *_: service.stop.set())
    signal.signal(signal.SIGINT, lambda *_: service.stop.set())
    window = None
    if not options.tray and not options.headless:
        service.show.set()

    def tick():
        nonlocal window
        if window and window.poll() is not None:
            if not service.config.data["background"] and window.returncode == 0:
                service.stop.set()
            window = None
        if service.show.is_set() and not service.stop.is_set():
            service.show.clear()
            if window is None:
                try:
                    window = subprocess.Popen(
                        startup.launch_args("--window"),
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except OSError:
                    service.net.issues.append("无法启动窗口，请检查桌面安装")

    try:
        if options.headless:
            while not service.stop.wait(0.5):
                tick()
            return 0
        from .desktop import tray

        return tray(service, tick)
    finally:
        if window and window.poll() is None:
            window.terminate()
            window.wait(timeout=5)
        service.close()


def main():
    parser = argparse.ArgumentParser(description="电脑桌面伴侣")
    group = parser.add_mutually_exclusive_group()
    for name, help_text in (
        ("tray", "登录后只驻留托盘"),
        ("headless", "无头采集，不加载 Qt"),
        ("once", "输出一份本机指标"),
        ("window", argparse.SUPPRESS),
        ("stop", "退出当前用户后台"),
    ):
        group.add_argument("--" + name, action="store_true", help=help_text)
    opts = parser.parse_args()
    if opts.window:
        from .desktop import window

        return window()
    if opts.stop:
        try:
            return 0 if ipc.ask({"op": "stop"})["ok"] else 1
        except (OSError, ValueError):
            return 1
    if opts.once:
        from .metrics import Sampler

        try:
            metrics = ipc.ask({"op": "snapshot"})["value"]["metrics"]
        except (OSError, ValueError):
            metrics = Sampler().collect({})
        print(json.dumps(metrics, ensure_ascii=False))
        return 0
    if not opts.headless:
        import importlib.util

        if not importlib.util.find_spec("PySide6") or (
            sys.platform.startswith("linux")
            and not any(
                os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")
            )
        ):
            print("当前没有可用的桌面环境，请使用 pcpartnerdesk --headless", file=sys.stderr)
            return 2
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(ipc.lock(home()))
        except OSError:
            for _ in range(25):
                try:
                    op = "snapshot" if opts.headless or opts.tray else "show"
                    return 0 if ipc.ask({"op": op})["ok"] else 1
                except (OSError, ValueError):
                    time.sleep(0.1)
            return 1
        return run(opts)


if __name__ == "__main__":
    raise SystemExit(main())
