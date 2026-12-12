"""在 PyInstaller 的 Qt 启动钩子之前，禁止命令行模式加载可选的 PySide6。"""

import sys

# PyInstaller 默认导入 QtCore 探测 qt.conf。以无界面模式运行时保持依赖不可用，
# 该钩子按无 QtCore 的正常分支返回。窗口由独立的 --window 进程启动。
if {"--headless", "--once", "--stop", "-h", "--help"}.intersection(sys.argv[1:]):
    sys.modules["PySide6"] = None
