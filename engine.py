"""Local PP-OCRv4 inference. OpenVINO must use the requested hardware."""

import os
import time
from importlib.util import find_spec
from pathlib import Path

os.environ.setdefault("OPENVINO_TELEMETRY_OPTOUT", "1")

import cv2
import numpy as np
import openvino as ov
from rapidocr_onnxruntime.ch_ppocr_det.utils import DBPostProcess
from rapidocr_onnxruntime.ch_ppocr_rec.utils import CTCLabelDecode

MODELS = Path(find_spec("rapidocr_onnxruntime").origin).parent / "models"
SIDE = 960
WIDTHS = (640, 1536)


class Engine:
    def __init__(self):
        core = ov.Core()
        if "NPU" not in core.available_devices:
            raise RuntimeError("未发现 Intel NPU，请检查 Intel AI Boost 驱动。")
        self.device = core.get_property("NPU", "FULL_DEVICE_NAME")
        self.devices = {}

        def compile_net(kind, height, width):
            model = core.read_model(MODELS / f"ch_PP-OCRv4_{kind}_infer.onnx")
            if kind == "rec":
                keys = model.get_rt_info(["framework", "character"]).value.splitlines()
                self.decode = CTCLabelDecode(character=keys)
            # The NPU compiler needs fixed input shapes.
            model.reshape([1, 3, height, width])
            net = core.compile_model(model, "NPU")
            devices = net.get_property("EXECUTION_DEVICES")
            if isinstance(devices, str):
                devices = [devices]
            self.devices[f"{kind}_{width}"] = list(devices)
            if not devices or any(d.split(".")[0] != "NPU" for d in devices):
                raise RuntimeError(f"模型运行设备异常 {devices}")
            return net.create_infer_request()

        self.det = compile_net("det", SIDE, SIDE)
        self.rec = {width: compile_net("rec", 48, width) for width in WIDTHS}
        self.boxes = DBPostProcess(box_thresh=0.48, unclip_ratio=1.6, use_dilation=True)

    @staticmethod
    def infer(request, bgr, width, height):
        # Keep buffers owned by OpenVINO throughout the request.
        tensor = request.get_input_tensor().data
        tensor.fill(0)
        h, w = bgr.shape[:2]
        tensor[0, :, :h, :w] = bgr.transpose(2, 0, 1).astype(np.float32) / 127.5 - 1
        request.infer()
        return request.get_output_tensor().data.copy()

    def detect(self, image):
        h, w = image.shape[:2]
        scale = min(3.0, SIDE / max(h, w))
        sw, sh = max(1, round(w * scale)), max(1, round(h * scale))
        resized = cv2.resize(image, (sw, sh), interpolation=cv2.INTER_LINEAR)
        output = self.infer(self.det, resized, SIDE, SIDE)
        boxes, _ = self.boxes(output[:, :, :sh, :sw], (h, w))
        # Screenshots generally have horizontal text. Align nearby fragments by row.
        spans = []
        for box in boxes:
            left, top = box.min(axis=0)
            right, bottom = box.max(axis=0)
            if right - left >= 3 and bottom - top >= 4:
                spans.append(tuple(map(int, (left, top, right, bottom))))
        rows = []
        for span in sorted(spans, key=lambda b: b[1] + b[3]):
            _, y, _, end = span
            if rows:
                _, y0, _, end0 = rows[-1][0]
                if abs(y + end - y0 - end0) < min(end - y, end0 - y0):
                    rows[-1].append(span)
                    continue
            rows.append([span])
        return [sorted(row) for row in rows]

    def line(self, crop):
        h, w = crop.shape[:2]
        target = min(WIDTHS[-1], max(1, round(w * 48 / h)))
        width = next(n for n in WIDTHS if n >= target)
        resized = cv2.resize(crop, (target, 48), interpolation=cv2.INTER_CUBIC)
        pred = self.infer(self.rec[width], resized, width, 48)
        text, score = self.decode(pred)[0][:2]
        return text.strip() if score >= 0.45 else ""

    def read(self, bgr):
        start = time.perf_counter()
        # A small margin helps the detector when the selection hugs the text.
        bg = np.median(bgr[[0, -1], :, :], axis=(0, 1))
        if bg.mean() < 105:
            bgr, bg = 255 - bgr, 255 - bg
        padded = cv2.copyMakeBorder(
            bgr, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=bg.tolist()
        )
        rows = self.detect(padded)
        lines = []
        for row in rows:
            parts = [self.line(padded[t:b, l:r]) for l, t, r, b in row]
            text = " ".join(filter(None, parts))
            if text:
                lines.append(text)
        return "\n".join(lines), round((time.perf_counter() - start) * 1000)
