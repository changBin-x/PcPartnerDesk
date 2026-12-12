"""打包 ET700 历法结果，Desk 运行时无需编译器或联机访问。"""

import datetime as dt
import gzip
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = Path(sys.argv[1]) / "device/src"
start = dt.date(2024, 12, 25)
end = dt.date(2036, 1, 8)
query = "".join(f"{start + dt.timedelta(days=i)}\n" for i in range((end - start).days))
with tempfile.TemporaryDirectory() as directory:
    exe = Path(directory) / "calendar"
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-I",
            src,
            root / "tools/calendar.c",
            src / "core/calendar_engine.c",
            "-o",
            exe,
        ],
        check=True,
    )
    rows = subprocess.run([exe], input=query.encode(), capture_output=True, check=True).stdout
    assert len(rows.splitlines()) == (end - start).days
    (root / "pcpartnerdesk/ui/almanac.gz").write_bytes(gzip.compress(rows, mtime=0))
