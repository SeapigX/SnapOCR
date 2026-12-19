"""Verify the packaged GUI executable handles binary OCR requests without a console."""

import json
import subprocess
import sys
from pathlib import Path

from test_engine import sample

exe = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/SnapOCR/SnapOCR.exe").resolve()
for mode in ("NPU", "CPU"):
    im = sample()
    h, w, _ = im.shape
    payload = (json.dumps([1, w, h, 3 * w]) + "\n").encode() + im.tobytes()
    out = subprocess.run(
        [str(exe), "--worker", mode],
        input=payload,
        capture_output=True,
        timeout=60,
        check=True,
    )
    print(mode, out.returncode, out.stdout[:350], out.stderr[:350])
    replies = [
        json.loads(s[5:]) for s in out.stdout.splitlines() if s.startswith(b"SNAP:")
    ]
    assert out.returncode == 0 and replies[0]["ready"] == mode
    assert "截图识别测试" in replies[-1]["text"]
