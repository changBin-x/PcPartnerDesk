"""在目标平台的独立 Python 环境中，生成原生 deb 或当前用户 Windows 安装包。"""

from __future__ import annotations

import argparse
import importlib.metadata
import os
import platform
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UI = ROOT / "pcpartnerdesk/ui"
VERSION = runpy.run_path(str(ROOT / "pcpartnerdesk/__init__.py"))["__version__"]
NAME = "pcpartnerdesk"


def target() -> str:
    """按实际解释器和平台判断架构，不能将 x64 冻结目录直接标注成 arm64。"""
    arch = platform.machine().lower()
    if sys.maxsize <= 2**32:
        raise SystemExit("请使用 64 位 Python。")
    if sys.platform == "win32" and arch in {"amd64", "x86_64"}:
        return "windows-x64"
    if sys.platform == "linux" and arch in {"aarch64", "arm64", "x86_64", "amd64"}:
        return "arm64" if arch in {"aarch64", "arm64"} else "amd64"
    raise SystemExit(f"当前平台尚未配置打包规则 {sys.platform}/{arch}")


def make_icon(path: Path) -> None:
    """用桌面应用的原始 SVG 生成 Windows 图标，无需额外图像处理依赖。"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    image = QImage(256, 256, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    renderer = QSvgRenderer(str(UI / "logo.svg"))
    renderer.render(painter)
    painter.end()
    if not renderer.isValid() or not image.save(str(path), "ICO"):
        raise SystemExit("无法从 logo.svg 生成 Windows 图标。")


def include_notices(bundle: Path) -> None:
    """附带实际依赖版本与安装环境提供的许可文本。"""
    dest = bundle / "notices"
    dest.mkdir()
    entries = [f"Python {sys.version.split()[0]}"]
    for name in (
        "psutil",
        "pyserial",
        "cryptography",
        "PySide6-Essentials",
        "shiboken6",
        "PyInstaller",
    ):
        dist = importlib.metadata.distribution(name)
        entries.append(f"{name} {dist.version}")
        for item in dist.files or ():
            if item.name.upper().startswith(("LICENSE", "COPYING")):
                shutil.copyfile(dist.locate_file(item), dest / f"{name}-{item.name}")
    if sys.platform == "linux":
        for license_name in ("LGPL-3", "GPL-3"):
            shutil.copyfile(
                Path("/usr/share/common-licenses") / license_name, dest / license_name
            )
        for name in (
            "python3-serial",
            f"python{sys.version_info.major}.{sys.version_info.minor}",
        ):
            notice = Path("/usr/share/doc") / name / "copyright"
            if notice.is_file():
                shutil.copyfile(notice, dest / f"{name}-copyright")
    (dest / "components.txt").write_text("\n".join(entries) + "\n", encoding="utf-8")


def freeze(work: Path, windows: bool) -> Path:
    """保留独立 Qt 共享库。目录模式启动时无需解压到临时目录。"""
    for resource in ("Main.qml", "Panel.js", "logo.svg", "almanac.gz", "moon.gz"):
        if not (UI / resource).is_file():
            raise SystemExit(f"缺少界面资源 {resource}")
    flags = ["--exclude-module", "serial.tools.list_ports_osx"]
    if not windows:
        flags += ["--exclude-module", "serial.tools.list_ports_windows"]
    if windows:
        make_icon(work / "logo.ico")
        flags += ["--windowed", "--icon", str(work / "logo.ico")]
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onedir",
            "--noupx",
            "--name",
            NAME,
            "--contents-directory",
            "runtime-v2",
            "--distpath",
            str(work / "dist"),
            "--workpath",
            str(work / "objects"),
            "--specpath",
            str(work),
            "--paths",
            str(ROOT),
            "--runtime-hook",
            str(HERE / "headless.py"),
            "--additional-hooks-dir",
            str(HERE / "hooks"),
            "--add-data",
            f"{UI}:pcpartnerdesk/ui",
            "--hidden-import",
            "PySide6.QtSvg",
            "--hidden-import",
            "PySide6.QtQuick",
            "--exclude-module",
            "tkinter",
            "--exclude-module",
            "pytest",
            "--exclude-module",
            "numpy",
            "--exclude-module",
            "matplotlib",
            *flags,
            str(HERE / "entry.py"),
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=True,
    )
    bundle = work / "dist" / NAME
    # Qt 提供了数十种翻译。保留中文和英文，应用内文案由自身提供。
    for translation in bundle.glob("runtime-v2/PySide6/**/translations/*.qm"):
        if "_zh" not in translation.stem and "_en" not in translation.stem:
            translation.unlink()
    include_notices(bundle)
    return bundle


def install_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    destination.chmod(0o644)


def deb_version(version: str) -> str:
    """Debian 按开发版、候选版、正式版的顺序升级。"""
    return re.sub(r"(?:\.dev|rc)(?=\d+$)", lambda m: "~" + m[0].lstrip("."), version)


def make_deb(bundle: Path, destination: Path, arch: str) -> Path:
    if subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip() != arch:
        raise SystemExit("dpkg 与 Python 运行架构不一致。请使用原生 Ubuntu 环境。")
    stage = bundle.parent.parent / "root"
    lib = stage / "usr/lib" / NAME
    lib.parent.mkdir(parents=True)
    bundle.rename(lib)
    (stage / "usr/bin").mkdir()
    (stage / "usr/bin" / NAME).symlink_to("../lib/pcpartnerdesk/pcpartnerdesk")
    install_file(
        HERE / "pcpartnerdesk.desktop", stage / "usr/share/applications/pcpartnerdesk.desktop"
    )
    install_file(
        UI / "logo.svg", stage / "usr/share/icons/hicolor/scalable/apps/pcpartnerdesk.svg"
    )
    docs = stage / "usr/share/doc" / NAME
    install_file(ROOT / "CHANGELOG.md", docs / "CHANGELOG.md")
    install_file(ROOT / "LICENSE", docs / "copyright")
    version = deb_version(VERSION)
    size = subprocess.check_output(["du", "-sk", str(stage)], text=True).split()[0]
    glibc = os.confstr("CS_GNU_LIBC_VERSION").split()[-1]
    control = stage / "DEBIAN/control"
    control.parent.mkdir(mode=0o755)
    control.write_text(
        f"""Package: {NAME}
Version: {version}
Architecture: {arch}
Homepage: https://github.com/changBin-x/PcPartnerDesk
Section: utils
Priority: optional
Installed-Size: {size}
Maintainer: PcPartnerDesk <bin_chang@qq.com>
Depends: libc6 (>= {glibc}), libgcc-s1, libstdc++6, libgl1, libegl1, libfontconfig1, libx11-6, libxcb1, libxcb-cursor0, libxkbcommon0, libxkbcommon-x11-0, libdbus-1-3
Recommends: fonts-noto-cjk, network-manager, libgl1-mesa-dri
Description: 电脑桌面伴侣
 Manage ET700 and Pico W terminals from a desktop or via the headless
 metrics collector. The Python and Qt runtimes are included.
""",
        encoding="utf-8",
    )
    artifact = destination / f"{NAME}_{version}_{arch}.deb"
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "-Zxz", "-z5", "--build", str(stage), str(artifact)],
        check=True,
    )
    return artifact


def windows_docs(bundle: Path) -> None:
    """将版本记录和平台许可一并装入当前用户的程序目录。"""
    for name in ("CHANGELOG.md", "LICENSE"):
        shutil.copyfile(ROOT / name, bundle / name)
    notices = bundle / "notices"
    for notice in (HERE / "licenses").glob("*.txt"):
        shutil.copyfile(notice, notices / notice.name)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        shutil.copyfile(python_license, notices / "Python-LICENSE.txt")


def make_windows(bundle: Path, destination: Path, iscc: str | None) -> Path:
    windows_docs(bundle)
    compiler = iscc or shutil.which("ISCC.exe")
    if not compiler:
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            folder = Path(os.environ.get(base, ""))
            if base == "LOCALAPPDATA":
                folder /= "Programs"
            path = folder / "Inno Setup 6/ISCC.exe"
            if path.is_file():
                compiler = str(path)
                break
    if not compiler:
        raise SystemExit("找不到 Inno Setup 6，请用 --iscc 指定 ISCC.exe。")
    release = re.sub(r"rc(\d+)$", r"-rc.\1", VERSION)
    subprocess.run(
        [
            compiler,
            f"/DVersion={VERSION}",
            f"/DRelease={release}",
            f"/DBundle={bundle}",
            f"/DDestination={destination}",
            f"/DIconPath={bundle.parent.parent / 'logo.ico'}",
            str(HERE / "pcpartnerdesk.iss"),
        ],
        check=True,
    )
    return destination / f"{NAME}-{release}-windows-x64-setup.exe"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="仓库外的安装包输出目录")
    parser.add_argument("--arch", choices=["amd64", "arm64", "windows-x64"])
    parser.add_argument("--iscc", help="Windows 上 ISCC.exe 的完整路径")
    args = parser.parse_args()
    arch = target()
    if args.arch and args.arch != arch:
        raise SystemExit(f"当前环境为 {arch}。请在 {args.arch} 原生环境构建。")
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    # 只在打包成功后替换成品，避免并行验收读到半个安装包。
    with tempfile.TemporaryDirectory(prefix=".pcpartnerdesk-", dir=destination) as temp:
        work = Path(temp)
        bundle = freeze(work, arch == "windows-x64")
        if arch == "windows-x64":
            package = make_windows(bundle, work, args.iscc)
        else:
            package = make_deb(bundle, work, arch)
        if not package.is_file():
            raise SystemExit("打包器未写出预期文件。")
        final = destination / package.name
        package.replace(final)
        print(final)


if __name__ == "__main__":
    main()
