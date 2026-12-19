import numpy as np
from PIL import Image, ImageDraw, ImageFont

from engine import Engine


def sample(size=24, dark=False):
    img = Image.new("RGB", (size * 24, size * 5), "#181d25" if dark else "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)
    for i, s in enumerate(
        ["截图识别测试 12345", "Hello World 2026", "快捷键 Ctrl + Shift + S"]
    ):
        draw.text(
            (size // 2, size // 4 + i * size * 3 // 2),
            s,
            font=font,
            fill="white" if dark else "#192331",
        )
    return np.array(img)[:, :, ::-1].copy()


if __name__ == "__main__":
    engine = Engine()
    print(engine.device, engine.devices)
    for size, dark in [(24, False), (15, True), (32, False)]:
        result, cost = engine.read(sample(size, dark))
        print(size, dark, cost, result, sep="\n")
    print("blank", engine.read(np.full((200, 300, 3), 255, np.uint8)))
