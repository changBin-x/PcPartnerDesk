"""冻结应用的单一入口。无头模式由应用按需选择，不在这里导入 Qt。"""

from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    from pcpartnerdesk.__main__ import main

    raise SystemExit(main())
