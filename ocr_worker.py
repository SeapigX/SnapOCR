"""Child process for local OCR. Only the parent process has access to the UI."""

import json
import sys
import time

import numpy as np


def reply(**data):
    print("SNAP:" + json.dumps(data, ensure_ascii=True), flush=True)


def main(mode=None):
    if mode is None:
        mode = sys.argv[1]
    if sys.stdin is None or sys.stdout is None:
        # The Windows GUI bootloader has no console. QProcess supplies pipe handles.
        import ctypes
        import msvcrt
        import os

        get_handle = ctypes.windll.kernel32.GetStdHandle
        get_handle.restype = ctypes.c_void_p
        sys.stdin = os.fdopen(
            msvcrt.open_osfhandle(get_handle(-10), os.O_RDONLY | os.O_BINARY),
            "r",
            encoding="utf-8",
        )
        sys.stdout = os.fdopen(
            msvcrt.open_osfhandle(get_handle(-11), os.O_WRONLY | os.O_BINARY),
            "w",
            encoding="utf-8",
        )
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - process lifetime

    if mode == "NPU":
        from engine import Engine

        engine = Engine()
        # Exercise the full inference path before declaring the worker ready.
        engine.read(np.full((55, 275, 3), 255, np.uint8))
        for width in engine.rec:
            engine.line(np.full((48, width, 3), 255, np.uint8))
    else:
        from rapidocr_onnxruntime import RapidOCR

        engine = RapidOCR(intra_op_num_threads=4, inter_op_num_threads=1, use_cls=False)
    reply(ready=mode)
    stream = sys.stdin.buffer
    while header := stream.readline():
        job, width, height, stride = json.loads(header)
        size = height * stride
        raw = stream.read(size)
        if len(raw) != size:
            return
        bgr = (
            np.frombuffer(raw, np.uint8)
            .reshape(height, stride)[:, : width * 3]
            .reshape(height, width, 3)
            .copy()
        )
        del raw
        if mode == "NPU":
            text, ms = engine.read(bgr)
        else:
            start = time.perf_counter()
            result, _ = engine(bgr, use_cls=False)
            text = "\n".join(item[1] for item in (result or []))
            ms = round((time.perf_counter() - start) * 1000)
            del result
        reply(job=job, text=text, ms=ms)
        del bgr, text


if __name__ == "__main__":
    main()
