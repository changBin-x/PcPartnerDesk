"""从同级 UsefulPanel 源码生成 Desk 离线月相资源。Windows 请在 x64 开发者终端运行。"""

import datetime as dt
import gzip
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = Path(sys.argv[1]).resolve() / "device/src"
sources = [root / "tools/moon_data.c", src / "core/moon_phase.c"]
zone = dt.timezone(dt.timedelta(hours=8))
start, end = [int(dt.datetime(year, 1, 1, tzinfo=zone).timestamp()) for year in (2025, 2036)]

with tempfile.TemporaryDirectory() as directory:
    exe = Path(directory) / ("moon.exe" if os.name == "nt" else "moon")
    data = Path(directory) / "moon.bin"
    if os.name == "nt":
        cmd = ["cl", "/nologo", "/utf-8", "/O2", "/std:c11", f"/I{src}", *sources, f"/Fe:{exe}"]
    else:
        cmd = ["cc", "-O2", "-std=c11", "-I", src, *sources, "-lm", "-o", exe]
    subprocess.run(cmd, cwd=directory, check=True)
    subprocess.run([exe, data, str(start), str(end)], check=True)
    if data.stat().st_size != (end - start) // 60 * 2:
        raise SystemExit("月相资源不完整")
    target = root / "pcpartnerdesk/ui/moon.gz"
    target.write_bytes(gzip.compress(data.read_bytes(), mtime=0))
