"""检查 Debian 安装包版本顺序及随包文档。"""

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
