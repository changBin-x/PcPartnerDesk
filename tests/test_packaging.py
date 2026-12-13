"""检查候选版本、Windows 安装文件和 Debian 随包文档。"""

import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pcpartnerdesk import __version__

ROOT = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(ROOT / "packaging/build.py"))


def test_release_version():
    assert build["VERSION"] == __version__
    assert build["deb_version"]("2.0.0.dev4") == "2.0.0~dev4"
    assert build["deb_version"]("2.0.0rc1") == "2.0.0~rc1"
    assert build["deb_version"]("2.0.0") == "2.0.0"


@pytest.mark.skipif(
    sys.platform != "linux" or not shutil.which("dpkg-deb"),
    reason="需要 Debian 打包工具",
)
def test_deb_documentation(tmp_path):
    bundle = tmp_path / "dist/pcpartnerdesk"
    bundle.mkdir(parents=True)
    binary = bundle / "pcpartnerdesk"
    binary.touch(mode=0o755)
    arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
    package = build["make_deb"](bundle, tmp_path, arch)
    root = tmp_path / "extracted"
    subprocess.run(["dpkg-deb", "-x", package, root], check=True)
    docs = root / "usr/share/doc/pcpartnerdesk"
    assert (docs / "CHANGELOG.md").read_bytes() == (ROOT / "CHANGELOG.md").read_bytes()
    assert (docs / "copyright").read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert (root / "usr/bin/pcpartnerdesk").is_file()


def test_windows_package(tmp_path, monkeypatch):
    bundle = tmp_path / "dist" / "pcpartnerdesk"
    (bundle / "notices").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, check: calls.append(cmd))
    monkeypatch.setitem(build["make_windows"].__globals__, "VERSION", "2.0.0rc2")
    target = build["make_windows"](bundle, tmp_path, "ISCC.exe")
    assert target.name == "pcpartnerdesk-2.0.0-rc.2-windows-x64-setup.exe"
    assert "/DRelease=2.0.0-rc.2" in calls[0]
    assert "/DVersion=2.0.0rc2" in calls[0]
    for name in ("CHANGELOG.md", "LICENSE"):
        assert (bundle / name).read_bytes() == (ROOT / name).read_bytes()
    assert (bundle / "notices/LGPL-3.0.txt").is_file()
    assert (bundle / "notices/pyserial-LICENSE.txt").is_file()
